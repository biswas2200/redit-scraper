"""
Database repository layer for the redit-scraper application.

This module provides the `MemeRepository` class, which acts as an abstraction
layer over direct SQLAlchemy session calls. It encapsulates all CRUD operations
and database queries required by the collector and API.
"""

from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Meme


class MemeRepository:
    """
    Repository pattern implementation for the Meme model.
    Provides encapsulated database access for saving and querying memes.
    """

    def __init__(self, session: Session):
        """
        Initialize the repository with a database session.
        
        Args:
            session (Session): The SQLAlchemy active session to use for queries.
        """
        self.session = session

    def save(self, meme: Meme) -> Meme:
        """
        Persist a new Meme object to the database.
        
        Args:
            meme (Meme): The Meme instance to save.
            
        Returns:
            Meme: The saved Meme instance, refreshed with database-assigned fields (e.g. ID).
        """
        self.session.add(meme)
        self.session.commit()
        self.session.refresh(meme)
        return meme

    def get_batch(self, limit: int = 20, after_id: Optional[int] = None) -> List[Meme]:
        """
        Retrieve a batch of memes using cursor-based pagination.
        Memes are ordered chronologically by ID descending (newest first).
        
        Args:
            limit (int): The maximum number of records to return.
            after_id (Optional[int]): The cursor ID. If provided, only returns records with ID < after_id.
            
        Returns:
            List[Meme]: A list of Meme instances.
        """
        stmt = select(Meme)
        if after_id is not None:
            # Cursor pagination: fetch items older than the provided ID
            stmt = stmt.where(Meme.id < after_id)
            
        stmt = stmt.order_by(Meme.id.desc()).limit(limit)
        return list(self.session.scalars(stmt))

    def exists_by_reddit_id(self, reddit_id: str) -> bool:
        """
        Check if a meme with the given Reddit ID already exists in the database.
        
        Args:
            reddit_id (str): The unique Reddit submission ID to check.
            
        Returns:
            bool: True if it exists, False otherwise.
        """
        stmt = select(Meme.id).where(Meme.reddit_id == reddit_id)
        return self.session.scalar(stmt) is not None

    def get_all_phashes(self) -> dict[str, str]:
        """
        Fetch all non-null perceptual hashes from the database for in-memory deduplication.
        This is an optimization to avoid an O(N) database scan per incoming image.
        
        Returns:
            dict[str, str]: A dictionary mapping reddit_ids to their respective hex phash strings.
        """
        stmt = select(Meme.reddit_id, Meme.phash).where(Meme.phash.is_not(None))
        result = self.session.execute(stmt)
        return {row.reddit_id: row.phash for row in result}
