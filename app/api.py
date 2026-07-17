"""
FastAPI web server module for the redit-scraper.

This module provides the REST API endpoints to serve the scraped memes and their media.
It manages database connections, static file serving, and response validation.
"""

import contextlib
from datetime import datetime
from pathlib import Path
from typing import Any, List, Optional

from fastapi import Depends, FastAPI, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, model_validator
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import Settings
from app.repository import MemeRepository


class MemeResponse(BaseModel):
    """
    Pydantic schema for outbound Meme data.
    
    This ensures that internal database fields (like primary keys or absolute file paths)
    are filtered or transformed before reaching the client.
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    subreddit: str
    title: str
    media_url: str
    media_type: str
    score: int
    permalink: str
    created_utc: datetime

    @model_validator(mode="before")
    @classmethod
    def rewrite_media_url(cls, data: Any) -> Any:
        """
        Validator to transform the absolute file path into a relative URL that can be
        served by the FastAPI StaticFiles mount.
        
        Args:
            data (Any): The incoming data, which may be a SQLAlchemy ORM object or a dict.
            
        Returns:
            dict: A dictionary containing the rewritten `media_url` to avoid mutating the ORM object.
        """
        if hasattr(data, "__dict__"):
            # Avoid mutating the ORM object by extracting its attributes to a dictionary.
            # SQLAlchemy objects might have state tracking; just grab what we need.
            # Using getattr instead of __dict__ ensures we get mapped properties.
            data_dict = {
                "id": getattr(data, "id", None),
                "subreddit": getattr(data, "subreddit", None),
                "title": getattr(data, "title", None),
                "media_url": getattr(data, "media_url", None),
                "media_type": getattr(data, "media_type", None),
                "score": getattr(data, "score", None),
                "permalink": getattr(data, "permalink", None),
                "created_utc": getattr(data, "created_utc", None),
            }
            if hasattr(data, "media_path") and data.media_path:
                filename = Path(data.media_path).name
                # Rewrite to point to the local static mount
                data_dict["media_url"] = f"/media/{filename}"
            return data_dict
            
        elif isinstance(data, dict):
            # If it's already a dictionary, we can copy and mutate the copy safely
            data = data.copy()
            if "media_path" in data and data["media_path"]:
                filename = Path(data["media_path"]).name
                data["media_url"] = f"/media/{filename}"
            return data
            
        return data


class MemesListResponse(BaseModel):
    """
    Paginated response schema for a list of memes.
    """
    items: List[MemeResponse]
    next_after_id: Optional[int]


# Globals initialized during FastAPI lifespan
_engine = None
_SessionLocal = None
settings = None


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan manager.
    Handles startup tasks (initializing the DB engine, creating static mounts)
    and teardown tasks (closing the DB engine).
    """
    global _engine, _SessionLocal, settings
    settings = Settings()
    
    # Use NullPool when check_same_thread=False to prevent SQLite concurrency deadlocks
    _engine = create_engine(
        settings.database_url, 
        connect_args={"check_same_thread": False},
        poolclass=NullPool
    )
    _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    
    # Ensure media directory exists before mounting
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")
    
    yield
    
    _engine.dispose()


app = FastAPI(title="redit-scraper API", lifespan=lifespan)


def get_db():
    """
    Dependency function to provide a database session for a single request.
    Automatically closes the session after the request finishes.
    """
    if _SessionLocal is None:
        raise RuntimeError("Database not initialized")
    db = _SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
def health_check():
    """
    Simple health check endpoint to verify API availability.
    """
    return {"status": "ok"}


@app.get("/memes", response_model=MemesListResponse)
def get_memes(
    limit: int = Query(20, ge=1, description="Number of items to return"),
    after_id: Optional[int] = Query(None, description="Cursor for pagination (Meme ID)"),
    db: Session = Depends(get_db),
):
    """
    Retrieve a paginated list of downloaded memes.
    Uses cursor-based pagination (after_id) to ensure stable lists even as new memes are added.
    """
    limit = min(limit, 100)
    repo = MemeRepository(db)

    # Fetch limit + 1 items to correctly detect whether more pages exist without issuing a COUNT()
    raw = repo.get_batch(limit=limit + 1, after_id=after_id)
    has_more = len(raw) > limit
    memes = raw[:limit]

    # Validate and transform items via Pydantic model
    items = [MemeResponse.model_validate(meme) for meme in memes]
    
    # Set the cursor for the next page if there are more items
    next_after_id = items[-1].id if has_more else None

    return MemesListResponse(items=items, next_after_id=next_after_id)
