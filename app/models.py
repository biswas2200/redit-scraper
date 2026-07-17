"""
Database models and schema definitions for the redit-scraper application.

This module defines the SQLAlchemy declarative base and the primary `Meme` model
which represents a scraped Reddit post. It utilizes SQLAlchemy 2.0 mapping features.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """
    Base class for all SQLAlchemy declarative models in this application.
    Provides the underlying MetaData mapping.
    """
    pass


class Meme(Base):
    """
    Represents a collected Meme from a Reddit submission.

    Attributes:
        id: Primary key, auto-incremented integer.
        reddit_id: The unique identifier assigned by Reddit (e.g., 't3_abc123').
        subreddit: The display name of the subreddit where the post originated.
        title: The title of the Reddit post.
        author: The username of the Reddit user who authored the post, if available.
        permalink: The relative URL path to the post on Reddit.
        media_url: The original source URL of the image, video, or GIF.
        media_path: The local absolute or relative file path where the media is stored.
        media_type: The type of media, such as 'image', 'video', or 'gif'.
        phash: The perceptual hash of the image, used for deduplication. Nullable for videos.
        score: The upvote score of the post at the time it was scraped.
        nsfw: Boolean flag indicating if the post is marked Not Safe For Work.
        created_utc: The UTC datetime when the post was created on Reddit.
        fetched_at: The UTC datetime when the scraper recorded this entry.
    """
    __tablename__ = "memes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reddit_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    subreddit: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(Text)
    author: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    permalink: Mapped[str] = mapped_column(String)
    media_url: Mapped[str] = mapped_column(String)
    media_path: Mapped[str] = mapped_column(String)
    media_type: Mapped[str] = mapped_column(String)
    
    # phash is nullable because videos/gifs currently do not generate perceptual hashes
    phash: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    score: Mapped[int] = mapped_column(Integer)
    nsfw: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Store datetime natively as UTC to avoid timezone naivety issues
    created_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        # Composite index to optimize future querying/sorting by highly scored posts per subreddit
        Index("ix_memes_subreddit_score", "subreddit", "score"),
        # Index for chronological sorting when paginating or searching recent memes
        Index("ix_memes_created_utc", "created_utc"),
    )
