"""
Shared test fixtures, factories, and helpers for redit-scraper tests.

All fixtures here are available to every test module automatically.
Database fixtures use in-memory SQLite for speed and isolation.
"""

import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import factory
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# ---------------------------------------------------------------------------
# Ensure test settings are loaded before any app import
# ---------------------------------------------------------------------------
os.environ.setdefault("REDDIT_CLIENT_ID", "test_client_id")
os.environ.setdefault("REDDIT_CLIENT_SECRET", "test_client_secret")
os.environ.setdefault("REDDIT_USER_AGENT", "test-agent/0.1")
os.environ.setdefault("REDDIT_USERNAME", "test_user")
os.environ.setdefault("REDDIT_PASSWORD", "test_pass")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("ALLOW_NSFW", "true")

from app.models import Base, Meme  # noqa: E402


# ---------------------------------------------------------------------------
# Database fixtures
# ---------------------------------------------------------------------------
@pytest.fixture()
def engine():
    """In-memory SQLite engine with WAL-mode-like behavior for tests."""
    eng = create_engine("sqlite:///:memory:", echo=False)

    # Enable foreign key enforcement in SQLite
    @event.listens_for(eng, "connect")
    def _set_sqlite_pragma(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def db_session(engine):
    """Provide a transactional database session that rolls back after test."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()


# ---------------------------------------------------------------------------
# Temporary media directory
# ---------------------------------------------------------------------------
@pytest.fixture()
def media_dir(tmp_path):
    """Provide a temporary media directory for download tests."""
    media = tmp_path / "media"
    media.mkdir()
    return media


# ---------------------------------------------------------------------------
# Fake Reddit Post (simulates PRAW Submission attributes)
# ---------------------------------------------------------------------------
class _FakeAuthor:
    def __init__(self, name):
        self.name = name

class FakeRedditPost:
    """Mimics a praw.models.Submission with only the attributes we use."""

    def __init__(self, **kwargs):
        self.id = kwargs.get("id", "abc123")
        self.subreddit = MagicMock()
        self.subreddit.display_name = kwargs.get("subreddit", "memes")
        self.title = kwargs.get("title", "funny meme title")
        author_name = kwargs.get("author", "testuser")
        self.author = _FakeAuthor(author_name) if author_name is not None else None
        self.permalink = kwargs.get(
            "permalink", f"/r/memes/comments/{self.id}/test/"
        )
        self.url = kwargs.get("url", "https://i.redd.it/example.jpg")
        self.is_self = kwargs.get("is_self", False)
        self.stickied = kwargs.get("stickied", False)
        self.over_18 = kwargs.get("over_18", False)
        self.score = kwargs.get("score", 1000)
        self.created_utc = kwargs.get(
            "created_utc",
            datetime(2026, 7, 10, 14, 32, 0, tzinfo=timezone.utc).timestamp(),
        )
        self.is_video = kwargs.get("is_video", False)
        self.is_gallery = kwargs.get("is_gallery", False)
        self.is_reddit_media_domain = kwargs.get(
            "is_reddit_media_domain", True
        )
        self.removed_by_category = kwargs.get("removed_by_category", None)
        # For video posts
        self.media = kwargs.get("media", None)

    def __repr__(self):
        return f"<FakeRedditPost id={self.id} title='{self.title}'>"


# ---------------------------------------------------------------------------
# Factory for building Meme ORM objects
# ---------------------------------------------------------------------------
class MemeFactory(factory.Factory):
    """Factory for creating Meme ORM instances for testing."""

    class Meta:
        model = Meme

    reddit_id = factory.Sequence(lambda n: f"reddit_{n:04d}")
    subreddit = "memes"
    title = factory.Sequence(lambda n: f"Test meme #{n}")
    author = "test_author"
    permalink = factory.LazyAttribute(
        lambda o: f"https://reddit.com/r/{o.subreddit}/comments/{o.reddit_id}"
    )
    media_url = factory.Sequence(
        lambda n: f"https://i.redd.it/test_{n:04d}.jpg"
    )
    media_path = factory.Sequence(lambda n: f"media/test_{n:04d}.jpg")
    media_type = "image"
    phash = factory.Sequence(lambda n: format(n, "016x"))  # 16 hex chars = 64 bits
    score = factory.Sequence(lambda n: 100 + n * 10)
    nsfw = False
    created_utc = factory.LazyFunction(
        lambda: datetime(2026, 7, 10, 14, 32, 0, tzinfo=timezone.utc)
    )
    fetched_at = factory.LazyFunction(
        lambda: datetime.now(timezone.utc)
    )


@pytest.fixture()
def meme_factory():
    """Provide the MemeFactory for test methods."""
    return MemeFactory


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def make_image_post(**overrides):
    """Shortcut: create a FakeRedditPost that looks like a valid image meme."""
    defaults = {
        "url": "https://i.redd.it/example.jpg",
        "is_self": False,
        "stickied": False,
    }
    defaults.update(overrides)
    return FakeRedditPost(**defaults)


def make_video_post(**overrides):
    """Shortcut: create a FakeRedditPost that looks like a Reddit video."""
    defaults = {
        "url": "https://v.redd.it/abcdef/DASH_720.mp4",
        "is_self": False,
        "stickied": False,
        "is_video": True,
        "media": {
            "reddit_video": {
                "fallback_url": "https://v.redd.it/abcdef/DASH_720.mp4"
            }
        },
    }
    defaults.update(overrides)
    return FakeRedditPost(**defaults)


def make_text_post(**overrides):
    """Shortcut: create a FakeRedditPost that is a self/text post."""
    defaults = {
        "url": "https://www.reddit.com/r/memes/comments/abc123/test/",
        "is_self": True,
        "stickied": False,
    }
    defaults.update(overrides)
    return FakeRedditPost(**defaults)
