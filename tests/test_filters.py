"""
Tests for app.filters — post filtering and media-type detection.

Verifies that filter_posts() correctly keeps / rejects posts based on
media URL, stickied flag, NSFW setting, gallery status, and deletion,
and that detect_media_type() classifies URLs by extension / domain.
"""

from datetime import datetime, timezone

import pytest

from app.filters import detect_media_type, filter_posts

# Re-use helpers from the shared conftest
from tests.conftest import (
    FakeRedditPost,
    make_image_post,
    make_text_post,
    make_video_post,
)


# ---------------------------------------------------------------------------
# Helpers local to this module
# ---------------------------------------------------------------------------
def _reddit_ids(results: list[dict]) -> list[str]:
    """Extract reddit_id values from filter_posts output for easy assertions."""
    return [r["reddit_id"] for r in results]


# ===================================================================
# Tests: posts that SHOULD pass the filter
# ===================================================================
class TestFilterPostsAccepted:
    """Posts with valid media that meet all criteria are kept."""

    def test_image_post_passes_filter(self):
        """A standard .jpg image post is kept and correctly mapped."""
        post = make_image_post(id="img001", score=500, over_18=False)
        results = filter_posts([post])

        assert len(results) == 1
        r = results[0]
        assert r["reddit_id"] == "img001"
        assert r["subreddit"] == "memes"
        assert r["title"] == "funny meme title"
        assert r["media_url"] == "https://i.redd.it/example.jpg"
        assert r["media_type"] == "image"
        assert r["score"] == 500
        assert r["nsfw"] is False

    def test_gif_post_passes_filter(self):
        """A .gif URL is kept and typed as 'gif'."""
        post = make_image_post(
            id="gif001", url="https://i.redd.it/funny.gif"
        )
        results = filter_posts([post])

        assert len(results) == 1
        assert results[0]["reddit_id"] == "gif001"
        assert results[0]["media_url"] == "https://i.redd.it/funny.gif"
        assert results[0]["media_type"] == "gif"

    def test_video_post_passes_filter(self):
        """A v.redd.it video post is kept and typed as 'video'."""
        post = make_video_post(id="vid001")
        results = filter_posts([post])

        assert len(results) == 1
        assert results[0]["reddit_id"] == "vid001"
        assert results[0]["media_type"] == "video"

    def test_nsfw_post_passes_when_allowed(self):
        """NSFW post is kept when allow_nsfw=True."""
        post = make_image_post(id="nsfw_ok", over_18=True)
        results = filter_posts([post], allow_nsfw=True)

        assert len(results) == 1
        assert results[0]["reddit_id"] == "nsfw_ok"
        assert results[0]["nsfw"] is True

    def test_crosspost_with_media_passes(self):
        """A crossposted post with a valid media URL still passes."""
        post = make_image_post(
            id="cross001",
            url="https://i.redd.it/crossposted.png",
            is_reddit_media_domain=False,  # crosspost origin
        )
        results = filter_posts([post])

        assert len(results) == 1
        assert results[0]["reddit_id"] == "cross001"
        assert results[0]["media_url"] == "https://i.redd.it/crossposted.png"
        assert results[0]["media_type"] == "image"


# ===================================================================
# Tests: posts that SHOULD be rejected
# ===================================================================
class TestFilterPostsRejected:
    """Posts that fail any eligibility check are excluded."""

    def test_text_only_post_rejected(self):
        """Self/text posts have no media and must be filtered out."""
        post = make_text_post(id="txt001")
        results = filter_posts([post])

        assert results == []

    def test_pinned_post_rejected(self):
        """Stickied / pinned posts are filtered out."""
        post = make_image_post(id="pin001", stickied=True)
        results = filter_posts([post])

        assert results == []

    def test_post_without_media_url_rejected(self):
        """A URL without a recognised media extension is filtered out."""
        post = FakeRedditPost(
            id="noext001",
            url="https://www.reddit.com/r/memes/comments/xyz/title/",
            is_self=False,
        )
        results = filter_posts([post])

        assert results == []

    def test_nsfw_post_rejected_when_disallowed(self):
        """NSFW post is excluded when allow_nsfw=False."""
        post = make_image_post(id="nsfw_no", over_18=True)
        results = filter_posts([post], allow_nsfw=False)

        assert results == []

    def test_gallery_post_rejected(self):
        """Gallery posts are filtered out (unsupported media type)."""
        post = FakeRedditPost(
            id="gal001",
            url="https://www.reddit.com/gallery/gal001",
            is_self=False,
            is_gallery=True,
        )
        results = filter_posts([post])

        assert results == []

    def test_deleted_post_rejected(self):
        """Posts with removed_by_category set are filtered out."""
        post = make_image_post(id="del001", removed_by_category="moderator")
        results = filter_posts([post])

        assert results == []


# ===================================================================
# Tests: batch / ordering behaviour
# ===================================================================
class TestFilterPostsBatch:
    """Behaviour when processing lists of mixed posts."""

    def test_filter_empty_list_returns_empty(self):
        """An empty input list yields an empty output list."""
        assert filter_posts([]) == []

    def test_filter_preserves_order(self):
        """Output order matches the input order of eligible posts."""
        posts = [
            make_image_post(id="first"),
            make_image_post(id="second"),
            make_image_post(id="third"),
        ]
        results = filter_posts(posts)

        assert _reddit_ids(results) == ["first", "second", "third"]

    @pytest.mark.parametrize(
        "batch, expected_ids",
        [
            pytest.param(
                [
                    make_image_post(id="ok_img"),          # keep
                    make_text_post(id="skip_txt"),          # reject: self
                    make_video_post(id="ok_vid"),           # keep
                    make_image_post(id="skip_pin",
                                   stickied=True),         # reject: pinned
                    make_image_post(id="skip_nsfw",
                                   over_18=True),          # reject: nsfw
                    make_image_post(id="ok_gif",
                                   url="https://i.redd.it/a.gif"),  # keep
                    FakeRedditPost(id="skip_gallery",
                                  is_gallery=True,
                                  is_self=False),          # reject: gallery
                    make_image_post(id="skip_del",
                                   removed_by_category="deleted"),  # reject
                    FakeRedditPost(id="skip_noext",
                                  url="https://example.com/page",
                                  is_self=False),          # reject: no media
                    make_image_post(id="ok_png",
                                   url="https://i.redd.it/b.png"),  # keep
                ],
                ["ok_img", "ok_vid", "ok_gif", "ok_png"],
                id="mixed-10-posts",
            ),
        ],
    )
    def test_filter_mixed_batch_returns_only_eligible(
        self, batch, expected_ids
    ):
        """From a mixed batch of 10 posts only the valid ones survive."""
        results = filter_posts(batch, allow_nsfw=False)
        assert _reddit_ids(results) == expected_ids


# ===================================================================
# Tests: detect_media_type
# ===================================================================
class TestDetectMediaType:
    """Unit tests for the URL → media-type classifier."""

    @pytest.mark.parametrize(
        "url, expected",
        [
            pytest.param(
                "https://i.redd.it/photo.jpg",
                "image",
                id="jpg",
            ),
            pytest.param(
                "https://i.redd.it/photo.png",
                "image",
                id="png",
            ),
            pytest.param(
                "https://i.redd.it/anim.gif",
                "gif",
                id="gif",
            ),
            pytest.param(
                "https://i.redd.it/clip.mp4",
                "video",
                id="mp4",
            ),
            pytest.param(
                "https://v.redd.it/abcdef/DASH_720.mp4",
                "video",
                id="v.redd.it",
            ),
        ],
    )
    def test_media_type_detection(self, url: str, expected: str):
        """detect_media_type returns the correct type for known URLs."""
        assert detect_media_type(url) == expected

    def test_unrecognised_url_returns_none(self):
        """A URL with no media extension or domain returns None."""
        assert detect_media_type("https://www.reddit.com/r/memes/") is None

    def test_url_with_query_params_still_detected(self):
        """Media extension is detected even with trailing query params."""
        url = "https://i.redd.it/photo.jpg?width=640&format=pjpg"
        assert detect_media_type(url) == "image"
