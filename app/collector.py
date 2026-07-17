"""
Collector module for the redit-scraper.

This module orchestrates the entire scraping pipeline: authenticating with Reddit,
fetching new posts, filtering out noise, downloading media, computing perceptual
hashes for deduplication, and saving the final models to the database.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List

import httpx

from app.config import Settings
from app.dedup import DedupChecker, compute_phash
from app.filters import filter_posts
from app.models import Meme
from app.repository import MemeRepository
from app.storage import download_media


@dataclass
class CollectionResult:
    """
    Data transfer object summarizing the results of a single scraping run.
    """
    new_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0
    errors: List[str] = field(default_factory=list)


def _compute_phash_from_path(path: Path) -> str:
    """
    Compute perceptual hash from a file path.
    Designed to run in a separate thread to avoid blocking the asyncio event loop.
    
    Args:
        path (Path): Local file path to the image.
        
    Returns:
        str: The 64-bit hex perceptual hash.
    """
    with open(path, "rb") as f:
        return compute_phash(f.read())


class Collector:
    """
    The main scraping orchestrator.
    Handles subreddit iteration, post filtering, media downloading, deduplication,
    and database insertion.
    """

    def __init__(
        self, repository: MemeRepository, settings: Settings, http_client: httpx.AsyncClient
    ):
        """
        Initialize the Collector.
        
        Args:
            repository (MemeRepository): Database repository for CRUD operations.
            settings (Settings): Application configuration.
            http_client (httpx.AsyncClient): Shared HTTP client for downloading media.
        """
        self.repository = repository
        self.settings = settings
        self.http_client = http_client
        self.dedup = DedupChecker(repository)
        self.logger = logging.getLogger(__name__)

    async def collect_once(self, reddit_client: Any) -> CollectionResult:
        """
        Perform a single pass over all configured subreddits.
        
        Args:
            reddit_client (Any): An authenticated PRAW Reddit instance.
            
        Returns:
            CollectionResult: Summary statistics of the run.
        """
        result = CollectionResult()

        for sub_name in self.settings.subreddits:
            try:
                # Fetch hot posts from the subreddit
                subreddit = reddit_client.subreddit(sub_name)
                raw_posts = list(subreddit.hot(limit=self.settings.fetch_limit))

                # Filter out irrelevant posts (text, stickies, deleted, etc.)
                valid_posts = filter_posts(raw_posts, allow_nsfw=self.settings.allow_nsfw)

                for p in valid_posts:
                    media_path = None
                    try:
                        # 1. Quick ID check — avoids downloading already-known posts
                        if self.repository.exists_by_reddit_id(p["reddit_id"]):
                            result.skipped_count += 1
                            continue

                        # 2. Download media to the local disk
                        media_path = await download_media(
                            url=p["media_url"],
                            dest_dir=self.settings.media_dir,
                            client=self.http_client,
                        )

                        phash = None
                        # 3. Deduplication (Images only, videos/gifs cannot be perceptual-hashed yet)
                        if p["media_type"] == "image":
                            # Compute phash off the event loop thread to prevent blocking
                            phash = await asyncio.to_thread(
                                _compute_phash_from_path, media_path
                            )

                            # Full dedup check using the generated perceptual hash
                            if self.dedup.is_duplicate(
                                reddit_id=p["reddit_id"],
                                phash=phash,
                                threshold=self.settings.phash_threshold,
                            ):
                                result.skipped_count += 1
                                # Ensure we don't leak files for duplicate images
                                media_path.unlink(missing_ok=True)
                                continue

                        # 4. Save to Database
                        meme = Meme(
                            reddit_id=p["reddit_id"],
                            subreddit=p["subreddit"],
                            title=p["title"],
                            author=p["author"],
                            permalink=p["permalink"],
                            media_url=p["media_url"],
                            media_path=str(media_path),
                            media_type=p["media_type"],
                            phash=phash,
                            score=p["score"],
                            nsfw=p["nsfw"],
                            # Ensure the UTC timestamp is properly tz-aware
                            created_utc=datetime.fromtimestamp(
                                p["created_utc"], tz=timezone.utc
                            ),
                        )
                        self.repository.save(meme)
                        result.new_count += 1

                    except Exception as e:
                        # Ensure we clean up any partial or unhashable media files if an error occurs
                        if media_path:
                            media_path.unlink(missing_ok=True)
                        self.logger.error(
                            f"Error processing post {p.get('reddit_id')}: {e}"
                        )
                        result.failed_count += 1
                        result.errors.append(str(e))

            except Exception as e:
                self.logger.error(f"Error processing subreddit {sub_name}: {e}")
                result.failed_count += 1
                result.errors.append(f"Subreddit {sub_name} error: {str(e)}")

        return result
