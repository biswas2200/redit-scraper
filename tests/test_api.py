"""
Tests for app.api — FastAPI endpoints seam.

Uses an in-memory SQLite DB with dependency override for isolation.
Tests the public HTTP contract: status codes, response shapes, pagination.
"""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.models import Base, Meme
from tests.conftest import MemeFactory


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture()
def _api_engine():
    """Dedicated in-memory SQLite engine for API tests."""
    from sqlalchemy.pool import StaticPool
    eng = create_engine("sqlite:///:memory:", echo=False, connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(eng, "connect")
    def _set_sqlite_pragma(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def _api_session(_api_engine):
    """Transactional session bound to the API test engine."""
    connection = _api_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def app_client(_api_engine, _api_session):
    """
    FastAPI TestClient with the DB dependency overridden to use our
    in-memory test database.
    """
    from app.api import app, get_db

    def _override_get_db():
        try:
            yield _api_session
        finally:
            pass  # session lifecycle managed by _api_session fixture

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def _seed_memes(session: Session, count: int, **overrides) -> list[Meme]:
    """Insert `count` memes into the DB and return them."""
    memes = []
    for _ in range(count):
        meme = MemeFactory(**overrides)
        session.add(meme)
        memes.append(meme)
    session.commit()
    for m in memes:
        session.refresh(m)
    return memes


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------
class TestHealthEndpoint:
    """GET /health returns service liveness."""

    def test_health_returns_200_with_status_ok(self, app_client):
        resp = app_client.get("/health")

        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# GET /memes — basic listing
# ---------------------------------------------------------------------------
class TestGetMemesListing:
    """GET /memes returns memes with correct shape and defaults."""

    def test_get_memes_returns_list_of_memes(self, app_client, _api_session):
        _seed_memes(_api_session, 3)

        resp = app_client.get("/memes")

        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert len(body["items"]) == 3

    def test_get_memes_empty_db_returns_empty_items(self, app_client):
        resp = app_client.get("/memes")

        assert resp.status_code == 200
        body = resp.json()
        assert body["items"] == []
        assert body["next_after_id"] is None

    def test_get_memes_newest_first_ordering(self, app_client, _api_session):
        """Items are returned in descending order of internal id (newest first)."""
        _seed_memes(_api_session, 5)

        resp = app_client.get("/memes")
        ids = [item["id"] for item in resp.json()["items"]]

        # Newest (highest id) first
        assert ids == sorted(ids, reverse=True)


# ---------------------------------------------------------------------------
# GET /memes — limit parameter
# ---------------------------------------------------------------------------
class TestGetMemesLimit:
    """Limit controls batch size with validation."""

    def test_get_memes_default_limit_is_20(self, app_client, _api_session):
        _seed_memes(_api_session, 25)

        resp = app_client.get("/memes")

        assert len(resp.json()["items"]) == 20

    def test_get_memes_custom_limit(self, app_client, _api_session):
        _seed_memes(_api_session, 10)

        resp = app_client.get("/memes", params={"limit": 5})

        assert len(resp.json()["items"]) == 5

    def test_get_memes_limit_capped_at_maximum(self, app_client, _api_session):
        """Requesting limit=9999 is silently capped to 100."""
        _seed_memes(_api_session, 105)

        resp = app_client.get("/memes", params={"limit": 9999})

        assert resp.status_code == 200
        assert len(resp.json()["items"]) <= 100

    @pytest.mark.parametrize(
        "bad_limit",
        [0, -1, -100],
        ids=["zero", "negative-one", "very-negative"],
    )
    def test_get_memes_limit_zero_or_negative_rejected(
        self, app_client, bad_limit
    ):
        """Zero or negative limit returns 422 validation error."""
        resp = app_client.get("/memes", params={"limit": bad_limit})

        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /memes — cursor pagination
# ---------------------------------------------------------------------------
class TestGetMemesPagination:
    """Cursor-based pagination via after_id."""

    def test_get_memes_cursor_pagination(self, app_client, _api_session):
        """Only memes with id < after_id are returned."""
        memes = _seed_memes(_api_session, 10)
        all_ids = sorted([m.id for m in memes], reverse=True)
        # Use the 5th highest id as cursor
        cursor = all_ids[4]

        resp = app_client.get("/memes", params={"after_id": cursor})

        returned_ids = [item["id"] for item in resp.json()["items"]]
        assert all(rid < cursor for rid in returned_ids)
        assert len(returned_ids) > 0

    def test_get_memes_pagination_returns_next_after_id(
        self, app_client, _api_session
    ):
        """When more pages exist, next_after_id is the id of the last item."""
        _seed_memes(_api_session, 10)

        resp = app_client.get("/memes", params={"limit": 3})
        body = resp.json()

        assert body["next_after_id"] is not None
        assert isinstance(body["next_after_id"], int)
        # next_after_id should equal the smallest id in this batch
        last_id = body["items"][-1]["id"]
        assert body["next_after_id"] == last_id

    def test_get_memes_pagination_no_next_when_exhausted(
        self, app_client, _api_session
    ):
        """When all memes fit in the response, next_after_id is null."""
        _seed_memes(_api_session, 3)

        resp = app_client.get("/memes", params={"limit": 10})
        body = resp.json()

        assert body["next_after_id"] is None

    def test_get_memes_invalid_after_id_rejected(self, app_client):
        """Non-integer after_id returns 422 validation error."""
        resp = app_client.get("/memes", params={"after_id": "abc"})

        assert resp.status_code == 422

    def test_get_memes_no_next_when_count_equals_limit(
        self, app_client, _api_session
    ):
        """When DB has exactly `limit` memes, next_after_id must be None (no false-positive cursor)."""
        _seed_memes(_api_session, 5)

        resp = app_client.get("/memes", params={"limit": 5})
        body = resp.json()

        assert body["next_after_id"] is None

    def test_get_memes_after_id_at_minimum_returns_empty(
        self, app_client, _api_session
    ):
        """Using the smallest DB id as cursor yields empty items and null cursor."""
        memes = _seed_memes(_api_session, 3)
        min_id = min(m.id for m in memes)

        resp = app_client.get("/memes", params={"after_id": min_id})
        body = resp.json()

        assert body["items"] == []
        assert body["next_after_id"] is None


# ---------------------------------------------------------------------------
# GET /memes — response shape
# ---------------------------------------------------------------------------
class TestGetMemesResponseShape:
    """Response items have the correct public fields and exclude internals."""

    def test_get_memes_excludes_internal_fields(
        self, app_client, _api_session
    ):
        """phash, reddit_id, and media_path are NOT exposed in the API."""
        _seed_memes(_api_session, 1)

        resp = app_client.get("/memes")
        item = resp.json()["items"][0]

        assert "phash" not in item
        assert "reddit_id" not in item
        assert "media_path" not in item

    def test_get_memes_media_url_points_to_local_served_path(
        self, app_client, _api_session
    ):
        """
        media_url in the response should point to this service's own
        /media/{filename} route, not the original Reddit URL.
        """
        _seed_memes(
            _api_session, 1, media_path="media/some_image.jpg"
        )

        resp = app_client.get("/memes")
        item = resp.json()["items"][0]

        assert "/media/" in item["media_url"]
        # Should NOT be the original reddit URL
        assert not item["media_url"].startswith("https://i.redd.it")

    def test_get_memes_item_has_expected_public_fields(
        self, app_client, _api_session
    ):
        """Each item contains all documented public fields."""
        _seed_memes(_api_session, 1)

        resp = app_client.get("/memes")
        item = resp.json()["items"][0]

        expected_fields = {
            "id",
            "subreddit",
            "title",
            "media_url",
            "media_type",
            "score",
            "permalink",
            "created_utc",
        }
        assert expected_fields.issubset(item.keys())
