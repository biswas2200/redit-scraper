"""
Tests for app.collector — Collector Pipeline seam.

Verifies the orchestration pipeline that:
  1. Fetches hot posts from configured subreddits via a Reddit client.
  2. Filters posts to eligible memes.
  3. Checks for duplicates (exact reddit_id and perceptual hash).
  4. Downloads media via httpx.
  5. Saves new Meme records to the database.

Mocks are placed only at system boundaries:
  - reddit_client (PRAW) — subreddit().hot() returns FakeRedditPost lists.
  - httpx.AsyncClient — returns canned download responses.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.collector import Collector, CollectionResult
from app.config import Settings
from app.models import Meme
from app.repository import MemeRepository
from sqlalchemy import func, select

from tests.conftest import FakeRedditPost, make_image_post, make_video_post


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_settings(media_dir: Path, subreddits: list[str] | None = None) -> Settings:
    """Build a Settings object pointing at the test media directory."""
    return Settings(
        reddit_client_id="test_id",
        reddit_client_secret="test_secret",
        reddit_user_agent="test-agent/0.1",
        reddit_username="test_user",
        reddit_password="test_pass",
        subreddits=subreddits or ["memes"],
        fetch_limit=10,
        media_dir=media_dir,
        allow_nsfw=True,
        phash_threshold=10,
    )


def _fake_reddit_client(subreddit_posts: dict[str, list[FakeRedditPost]]):
    """
    Build a mock Reddit client where ``client.subreddit(name).hot(limit=N)``
    returns the list of FakeRedditPost objects for the given subreddit name.

    Args:
        subreddit_posts: mapping of subreddit display name → list of fake posts.
    """
    client = MagicMock()

    def _subreddit(name: str):
        sub_mock = MagicMock()
        sub_mock.display_name = name
        posts = subreddit_posts.get(name, [])
        sub_mock.hot.return_value = iter(posts)
        return sub_mock

    client.subreddit.side_effect = _subreddit
    return client


# 1×1 red pixel JPEG — small valid image for download mocking and phash.
_TINY_JPEG = (
    b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
    b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
    b"\x1f\x1e\x1d\x1a\x1c\x1c $.\' \",#\x1c\x1c(7),01444\x1f\'9=82<.342"
    b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00"
    b"\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b"
    b"\xff\xc4\x00\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05"
    b"\x04\x04\x00\x00\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06"
    b"\x13Qa\x07\"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1\xf0$3br"
    b"\x82\t\n\x16\x17\x18\x19\x1a%&\'()*456789:CDEFGHIJSTUVWXYZcde"
    b"fghijstuvwxyz\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95"
    b"\x96\x97\x98\x99\x9a\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2"
    b"\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2\xc3\xc4\xc5\xc6\xc7\xc8"
    b"\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda\xe1\xe2\xe3\xe4"
    b"\xe5\xe6\xe7\xe8\xe9\xea\xf1\xf2\xf3\xf4\xf5\xf6\xf7\xf8\xf9\xfa"
    b"\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xfb\xd2\x8a(\x03\xff\xd9"
)

# A second tiny image that is visually identical (same bytes) — used for
# perceptual-duplicate tests where the reddit_id differs but content matches.
_TINY_JPEG_DUPLICATE = _TINY_JPEG

# A distinctly different image (all-white pixel) — produces a different phash.
_TINY_JPEG_DIFFERENT = (
    b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    b"\xff\xdb\x00C\x00\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01"
    b"\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01"
    b"\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01"
    b"\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01"
    b"\x01\x01\x01\x01\x01\x01\x01"
    b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00"
    b"\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b"
    b"\xff\xc4\x00\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05"
    b"\x04\x04\x00\x00\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06"
    b"\x13Qa\x07\"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1\xf0$3br"
    b"\x82\t\n\x16\x17\x18\x19\x1a%&\'()*456789:CDEFGHIJSTUVWXYZcde"
    b"fghijstuvwxyz\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95"
    b"\x96\x97\x98\x99\x9a\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2"
    b"\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2\xc3\xc4\xc5\xc6\xc7\xc8"
    b"\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda\xe1\xe2\xe3\xe4"
    b"\xe5\xe6\xe7\xe8\xe9\xea\xf1\xf2\xf3\xf4\xf5\xf6\xf7\xf8\xf9\xfa"
    b"\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xfb\xd5\xab(\x03\xff\xd9"
)


from contextlib import asynccontextmanager

def _mock_http_client(
    *,
    fail_urls: set[str] | None = None,
    image_bytes: bytes | None = None,
):
    """
    Return an ``AsyncMock`` standing in for ``httpx.AsyncClient``.
    """
    fail_urls = fail_urls or set()
    client = AsyncMock(spec=httpx.AsyncClient)

    from PIL import ImageDraw, Image
    import io

    @asynccontextmanager
    async def _stream(method, url, **kwargs):
        if url in fail_urls:
            response = httpx.Response(status_code=500, request=httpx.Request("GET", url))
            raise httpx.HTTPStatusError(
                message=f"Server error for {url}",
                request=response.request,
                response=response,
            )
        resp = MagicMock(spec=httpx.Response)
        resp.status_code = 200
        resp.headers = {"content-type": "image/jpeg"}
        resp.raise_for_status = MagicMock()
        
        async def _aiter_bytes(*args, **kwargs):
            if image_bytes is not None:
                yield image_bytes
            else:
                # Generate a unique image per URL so phash differs
                import hashlib
                h = hashlib.md5(url.encode()).digest()
                img = Image.new("RGB", (64, 64), (255, 255, 255))
                draw = ImageDraw.Draw(img)
                # Draw a rectangle to ensure structural differences for phash
                x0, y0 = h[0] % 32, h[1] % 32
                x1, y1 = 32 + (h[2] % 32), 32 + (h[3] % 32)
                draw.rectangle((x0, y0, x1, y1), fill=(h[4], h[5], h[6]))
                buf = io.BytesIO()
                img.save(buf, format="JPEG")
                yield buf.getvalue()
            
        resp.aiter_bytes = _aiter_bytes
        yield resp

    client.stream = _stream
    return client


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCollectOnceSavesNewMemes:
    """collect_once persists eligible posts as Meme rows in the database."""

    async def test_collect_once_saves_new_memes_to_db(self, db_session, media_dir):
        """Three valid image posts → three new Meme rows in the database."""
        posts = [
            make_image_post(id="post_1", title="Meme A", url="https://i.redd.it/a.jpg"),
            make_image_post(id="post_2", title="Meme B", url="https://i.redd.it/b.jpg"),
            make_image_post(id="post_3", title="Meme C", url="https://i.redd.it/c.jpg"),
        ]
        settings = _make_settings(media_dir)
        repo = MemeRepository(db_session)
        http_client = _mock_http_client()
        reddit = _fake_reddit_client({"memes": posts})

        collector = Collector(repository=repo, settings=settings, http_client=http_client)
        result = await collector.collect_once(reddit)

        saved = list(db_session.scalars(select(Meme)))
        assert len(saved) == 3
        saved_reddit_ids = {m.reddit_id for m in saved}
        assert saved_reddit_ids == {"post_1", "post_2", "post_3"}
        assert result.new_count == 3


class TestCollectOnceSkipsAlreadyFetched:
    """collect_once skips posts whose reddit_id is already in the database."""

    async def test_collect_once_skips_already_fetched_reddit_ids(
        self, db_session, media_dir, meme_factory
    ):
        """Re-running with the same posts produces zero new rows."""
        posts = [
            make_image_post(id="dup_1", title="Old meme", url="https://i.redd.it/dup.jpg"),
        ]
        settings = _make_settings(media_dir)
        repo = MemeRepository(db_session)
        http_client = _mock_http_client()
        reddit = _fake_reddit_client({"memes": posts})

        collector = Collector(repository=repo, settings=settings, http_client=http_client)

        # First run — should save.
        first = await collector.collect_once(reddit)
        assert first.new_count == 1

        # Rebuild the reddit mock (iterators are consumed).
        reddit = _fake_reddit_client({"memes": posts})
        second = await collector.collect_once(reddit)

        assert second.new_count == 0
        assert second.skipped_count >= 1
        total_rows = db_session.scalar(select(func.count()).select_from(Meme))
        assert total_rows == 1


class TestCollectOnceSkipsPerceptualDuplicates:
    """collect_once skips posts whose image content matches an existing meme."""

    async def test_collect_once_skips_perceptual_duplicates(
        self, db_session, media_dir
    ):
        """
        Two posts with different reddit_ids but the same image bytes should
        result in only one saved Meme — the second is a perceptual duplicate.
        """
        original = make_image_post(
            id="orig_1",
            title="Original",
            url="https://i.redd.it/original.jpg",
        )
        duplicate = make_image_post(
            id="repost_1",
            title="Totally not a repost",
            url="https://i.redd.it/repost.jpg",
        )

        settings = _make_settings(media_dir)
        repo = MemeRepository(db_session)
        # Both URLs return identical image bytes → same phash.
        http_client = _mock_http_client(image_bytes=_TINY_JPEG_DUPLICATE)
        reddit = _fake_reddit_client({"memes": [original, duplicate]})

        collector = Collector(repository=repo, settings=settings, http_client=http_client)
        result = await collector.collect_once(reddit)

        assert result.new_count == 1
        assert result.skipped_count >= 1
        assert db_session.scalar(select(func.count()).select_from(Meme)) == 1
        saved = db_session.scalars(select(Meme)).first()
        assert saved.reddit_id == "orig_1"


class TestCollectOnceDownloadsMedia:
    """collect_once downloads media files into the configured media directory."""

    async def test_collect_once_downloads_media_files(self, db_session, media_dir):
        """After collection, media files exist on disk in media_dir."""
        posts = [
            make_image_post(id="dl_1", title="Download me", url="https://i.redd.it/dl1.jpg"),
            make_image_post(id="dl_2", title="Me too", url="https://i.redd.it/dl2.jpg"),
        ]
        settings = _make_settings(media_dir)
        repo = MemeRepository(db_session)
        http_client = _mock_http_client()
        reddit = _fake_reddit_client({"memes": posts})

        collector = Collector(repository=repo, settings=settings, http_client=http_client)
        await collector.collect_once(reddit)

        # Each saved meme should reference a file that actually exists.
        saved = list(db_session.scalars(select(Meme)))
        assert len(saved) == 2
        for meme in saved:
            media_file = Path(meme.media_path)
            # media_path might be relative to media_dir or absolute.
            if not media_file.is_absolute():
                media_file = media_dir / media_file
            assert media_file.exists(), f"Expected media file at {media_file}"
            assert media_file.stat().st_size > 0


class TestCollectOnceHandlesPartialFailure:
    """collect_once continues processing after individual post failures."""

    async def test_collect_once_handles_partial_failure_gracefully(
        self, db_session, media_dir
    ):
        """
        If one of three downloads fails (HTTP 500), the other two are saved
        and the failure is recorded in result.errors.
        """
        good_url_1 = "https://i.redd.it/good1.jpg"
        bad_url = "https://i.redd.it/bad.jpg"
        good_url_2 = "https://i.redd.it/good2.jpg"

        posts = [
            make_image_post(id="ok_1", title="Good 1", url=good_url_1),
            make_image_post(id="fail_1", title="Bad one", url=bad_url),
            make_image_post(id="ok_2", title="Good 2", url=good_url_2),
        ]
        settings = _make_settings(media_dir)
        repo = MemeRepository(db_session)
        http_client = _mock_http_client(fail_urls={bad_url})
        reddit = _fake_reddit_client({"memes": posts})

        collector = Collector(repository=repo, settings=settings, http_client=http_client)
        result = await collector.collect_once(reddit)

        assert result.new_count == 2
        assert result.failed_count == 1
        assert len(result.errors) == 1
        assert db_session.scalar(select(func.count()).select_from(Meme)) == 2

        saved_ids = {m.reddit_id for m in db_session.scalars(select(Meme))}
        assert "ok_1" in saved_ids
        assert "ok_2" in saved_ids
        assert "fail_1" not in saved_ids


class TestCollectOnceReturnsSummary:
    """collect_once returns an accurate CollectionResult summary."""

    async def test_collect_once_returns_summary(
        self, db_session, media_dir, meme_factory
    ):
        """
        Mix of new, duplicate, and failing posts → summary counts match.
        """
        # Pre-seed a meme that will cause an exact-ID skip.
        existing = meme_factory(reddit_id="already_here")
        db_session.add(existing)
        db_session.commit()

        good_url = "https://i.redd.it/new_one.jpg"
        bad_url = "https://i.redd.it/broken.jpg"

        posts = [
            # This one is already in DB → skipped.
            make_image_post(id="already_here", title="Old", url="https://i.redd.it/old.jpg"),
            # This one downloads fine → new.
            make_image_post(id="fresh_1", title="Fresh", url=good_url),
            # This one fails to download → failed.
            make_image_post(id="broken_1", title="Broken", url=bad_url),
        ]
        settings = _make_settings(media_dir)
        repo = MemeRepository(db_session)
        http_client = _mock_http_client(fail_urls={bad_url})
        reddit = _fake_reddit_client({"memes": posts})

        collector = Collector(repository=repo, settings=settings, http_client=http_client)
        result = await collector.collect_once(reddit)

        assert result.new_count == 1
        assert result.skipped_count >= 1
        assert result.failed_count == 1
        assert len(result.errors) == 1


class TestCollectOnceEmptySubreddit:
    """collect_once handles empty subreddit feeds gracefully."""

    async def test_collect_once_empty_subreddit_returns_zero(
        self, db_session, media_dir
    ):
        """A subreddit with no posts → zero counts, no errors."""
        settings = _make_settings(media_dir, subreddits=["empty_sub"])
        repo = MemeRepository(db_session)
        http_client = _mock_http_client()
        reddit = _fake_reddit_client({"empty_sub": []})

        collector = Collector(repository=repo, settings=settings, http_client=http_client)
        result = await collector.collect_once(reddit)

        assert result.new_count == 0
        assert result.skipped_count == 0
        assert result.failed_count == 0
        assert result.errors == []
        assert db_session.scalar(select(func.count()).select_from(Meme)) == 0


class TestCollectOnceMultipleSubreddits:
    """collect_once iterates over all configured subreddits and dedup works across them."""

    async def test_collect_once_multiple_subreddits(self, db_session, media_dir):
        """
        Three subreddits, each with one unique post and one cross-posted
        duplicate. Result should have 3 new (one per sub) and the cross-posted
        duplicates skipped.
        """
        # Unique posts per subreddit.
        memes_posts = [
            make_image_post(
                id="m1", subreddit="memes", title="From memes",
                url="https://i.redd.it/m1.jpg",
            ),
            # Cross-post: same reddit_id as dankmemes post below — should be
            # skipped if dankmemes is processed first, or vice-versa.
            make_image_post(
                id="cross_1", subreddit="memes", title="Crosspost in memes",
                url="https://i.redd.it/cross.jpg",
            ),
        ]
        dankmemes_posts = [
            make_image_post(
                id="d1", subreddit="dankmemes", title="From dankmemes",
                url="https://i.redd.it/d1.jpg",
            ),
            make_image_post(
                id="cross_1", subreddit="dankmemes", title="Crosspost in dankmemes",
                url="https://i.redd.it/cross.jpg",
            ),
        ]
        me_irl_posts = [
            make_image_post(
                id="i1", subreddit="me_irl", title="From me_irl",
                url="https://i.redd.it/i1.jpg",
            ),
        ]

        settings = _make_settings(
            media_dir, subreddits=["memes", "dankmemes", "me_irl"]
        )
        repo = MemeRepository(db_session)
        http_client = _mock_http_client()
        reddit = _fake_reddit_client(
            {
                "memes": memes_posts,
                "dankmemes": dankmemes_posts,
                "me_irl": me_irl_posts,
            }
        )

        collector = Collector(repository=repo, settings=settings, http_client=http_client)
        result = await collector.collect_once(reddit)

        # 5 total posts submitted, but cross_1 appears twice → 4 unique IDs,
        # so we expect 4 new and 1 skipped.
        assert result.new_count == 4
        assert result.skipped_count == 1
        assert result.failed_count == 0

        saved_ids = {m.reddit_id for m in db_session.scalars(select(Meme))}
        assert saved_ids == {"m1", "cross_1", "d1", "i1"}
