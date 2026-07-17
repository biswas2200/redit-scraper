"""
Tests for the MemeRepository CRUD layer.

Covers: save, get_batch, exists_by_reddit_id, find_similar_phash.
All tests operate through the public repository interface.
Database is an in-memory SQLite provided by the ``db_session`` fixture.
"""

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Meme
from app.repository import MemeRepository


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _hamming_distance_hex(a: str, b: str) -> int:
    """Return Hamming distance between two hex-encoded 64-bit phash strings."""
    return bin(int(a, 16) ^ int(b, 16)).count("1")


# ---------------------------------------------------------------------------
# Save / persistence
# ---------------------------------------------------------------------------

class TestSaveMeme:
    """MemeRepository.save() persistence behaviour."""

    def test_save_meme_persists_and_is_retrievable(self, db_session, meme_factory):
        repo = MemeRepository(db_session)
        meme = meme_factory(reddit_id="save_test_001", title="Persist me")

        saved = repo.save(meme)

        assert saved.id is not None
        assert saved.id > 0
        assert saved.reddit_id == "save_test_001"
        assert saved.title == "Persist me"

        # Re-query via a fresh get to prove it hit the database
        found = db_session.get(Meme, saved.id)
        assert found is not None
        assert found.reddit_id == "save_test_001"

    def test_save_duplicate_reddit_id_raises_integrity_error(
        self, db_session, meme_factory
    ):
        repo = MemeRepository(db_session)
        repo.save(meme_factory(reddit_id="dup_001"))

        with pytest.raises(IntegrityError):
            repo.save(meme_factory(reddit_id="dup_001"))

    def test_save_meme_with_null_author_allowed(self, db_session, meme_factory):
        repo = MemeRepository(db_session)
        meme = meme_factory(reddit_id="null_author_001", author=None)

        saved = repo.save(meme)

        assert saved.id is not None
        assert saved.author is None

    def test_concurrent_saves_maintain_id_ordering(self, db_session, meme_factory):
        """Bulk-inserted memes should have monotonically increasing IDs."""
        repo = MemeRepository(db_session)
        memes = [meme_factory(reddit_id=f"bulk_{i:03d}") for i in range(10)]

        saved = [repo.save(m) for m in memes]
        ids = [m.id for m in saved]

        # IDs are monotonically increasing
        assert ids == sorted(ids)
        # All IDs are unique
        assert len(set(ids)) == 10


# ---------------------------------------------------------------------------
# get_batch — ordering, limit, cursor pagination
# ---------------------------------------------------------------------------

class TestGetBatch:
    """MemeRepository.get_batch() cursor-paginated listing."""

    def test_get_batch_returns_newest_first(self, db_session, meme_factory):
        repo = MemeRepository(db_session)
        m1 = repo.save(meme_factory(reddit_id="order_a"))
        m2 = repo.save(meme_factory(reddit_id="order_b"))
        m3 = repo.save(meme_factory(reddit_id="order_c"))

        batch = repo.get_batch(limit=10)

        # Newest (highest id) comes first
        assert [m.id for m in batch] == [m3.id, m2.id, m1.id]

    def test_get_batch_respects_limit(self, db_session, meme_factory):
        repo = MemeRepository(db_session)
        for i in range(12):
            repo.save(meme_factory(reddit_id=f"limit_{i:03d}"))

        batch = repo.get_batch(limit=5)

        assert len(batch) == 5

    def test_get_batch_cursor_pagination_with_after_id(
        self, db_session, meme_factory
    ):
        repo = MemeRepository(db_session)
        saved = [
            repo.save(meme_factory(reddit_id=f"cursor_{i:03d}"))
            for i in range(10)
        ]
        # Pick a pivot id — take the 5th saved meme (index 4)
        pivot_id = saved[4].id

        batch = repo.get_batch(limit=20, after_id=pivot_id)

        # Should only contain memes with id < pivot_id (the first 4)
        returned_ids = [m.id for m in batch]
        assert all(mid < pivot_id for mid in returned_ids)
        # Exactly 4 memes should precede the pivot
        assert len(returned_ids) == 4
        # Still ordered newest-first within the page
        assert returned_ids == sorted(returned_ids, reverse=True)

    def test_get_batch_cursor_pagination_exhaustion(
        self, db_session, meme_factory
    ):
        repo = MemeRepository(db_session)
        saved = [
            repo.save(meme_factory(reddit_id=f"exhaust_{i:03d}"))
            for i in range(3)
        ]
        # Use the smallest id as after_id → nothing before it
        min_id = min(m.id for m in saved)

        batch = repo.get_batch(limit=20, after_id=min_id)

        assert batch == []

    def test_get_batch_with_zero_memes_returns_empty(self, db_session):
        repo = MemeRepository(db_session)

        batch = repo.get_batch(limit=20)

        assert batch == []


# ---------------------------------------------------------------------------
# exists_by_reddit_id
# ---------------------------------------------------------------------------

class TestExistsByRedditId:
    """MemeRepository.exists_by_reddit_id() lookup."""

    def test_exists_by_reddit_id_true_when_present(
        self, db_session, meme_factory
    ):
        repo = MemeRepository(db_session)
        repo.save(meme_factory(reddit_id="present_001"))

        assert repo.exists_by_reddit_id("present_001") is True

    def test_exists_by_reddit_id_false_when_absent(self, db_session):
        repo = MemeRepository(db_session)

        assert repo.exists_by_reddit_id("nonexistent_999") is False



