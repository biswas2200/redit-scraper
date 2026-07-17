"""
Configuration module for the redit-scraper application.

This module uses Pydantic Settings to load and validate environment variables
and provide a strongly-typed configuration object used throughout the app.
"""

from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application configuration settings.
    
    Values are automatically loaded from a `.env` file or from system environment variables.
    Pydantic guarantees type conversion and validation.
    """
    
    # Reddit API Credentials
    reddit_client_id: str
    reddit_client_secret: str
    reddit_user_agent: str
    reddit_username: str
    reddit_password: str

    # Scraper settings
    subreddits: str | List[str] = Field(
        default=["memes", "dankmemes", "me_irl"],
        description="List of subreddits to scrape, or a comma-separated string."
    )
    fetch_limit: int = Field(
        default=50,
        description="Number of hot posts to fetch per subreddit per run."
    )
    check_interval_minutes: int = Field(
        default=15,
        description="How often the daemon scraper runs."
    )
    phash_threshold: int = Field(
        default=10,
        description="Max Hamming distance (0-64) for images to be considered identical."
    )
    allow_nsfw: bool = Field(
        default=True,
        description="Whether to allow scraping Not Safe For Work posts."
    )
    
    # Storage settings
    media_dir: Path = Field(
        default=Path("./media"),
        description="Local directory where downloaded media will be stored."
    )
    database_url: str = Field(
        default="sqlite:///./data/memes.db",
        description="SQLAlchemy database connection string."
    )

    # Automatically load from a .env file located in the execution directory
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @field_validator("subreddits", mode="before")
    @classmethod
    def parse_subreddits(cls, v: str | List[str]) -> List[str]:
        """Convert a comma-separated string of subreddits into a sanitized list."""
        if isinstance(v, str):
            return [s.strip() for s in v.split(",") if s.strip()]
        return v

    @field_validator("fetch_limit")
    @classmethod
    def validate_fetch_limit(cls, v: int) -> int:
        """Ensure the fetch limit is strictly positive."""
        if v <= 0:
            raise ValueError("fetch_limit must be positive")
        return v

    @field_validator("check_interval_minutes")
    @classmethod
    def validate_interval(cls, v: int) -> int:
        """Ensure the background daemon interval is strictly positive."""
        if v <= 0:
            raise ValueError("check_interval_minutes must be positive")
        return v

    @field_validator("phash_threshold")
    @classmethod
    def validate_threshold(cls, v: int) -> int:
        """Ensure the perceptual hash threshold is within the valid 64-bit Hamming range."""
        if not (0 <= v <= 64):
            raise ValueError("phash_threshold must be between 0 and 64")
        return v
