"""
Tests for the dedup module — duplicate detection via reddit_id and perceptual hashing.

Covers:
- DedupChecker.is_duplicate (exact id match, phash similarity at various thresholds)
- compute_phash (consistency and distinctness for generated images)
- hamming_distance (known hex values with pre-calculated results)
"""

import io

import pytest
from PIL import Image

from app.dedup import DedupChecker, compute_phash, hamming_distance
from app.repository import MemeRepository


# ---------------------------------------------------------------------------
# Helpers — small in-memory test images
# ---------------------------------------------------------------------------

from PIL import ImageDraw

def _make_image_bytes(color: tuple[int, int, int], size: tuple[int, int] = (64, 64), draw_line: bool = False) -> bytes:
    """Generate raw PNG bytes for a solid-colour image, optionally with a line for structure."""
    img = Image.new("RGB", size, color)
    if draw_line:
        draw = ImageDraw.Draw(img)
        draw.line((0, 0, 64, 64), fill=(255, 255, 255), width=5)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# Pre-built image bytes used across multiple tests
RED_IMAGE_BYTES = _make_image_bytes((255, 0, 0))
BLUE_IMAGE_BYTES = _make_image_bytes((0, 0, 255), draw_line=True)


# ---------------------------------------------------------------------------
# Hex phash pairs with known Hamming distances
# ---------------------------------------------------------------------------
# Each hex digit is 4 bits. 'f' vs '0' differs in 4 bits.
# 'ff' vs '00' = 8 bits differ.
PHASH_ALL_ZERO = "0000000000000000"  # 64 zero bits
PHASH_ALL_ONE = "ffffffffffffffff"   # 64 one bits
PHASH_FF_PREFIX = "ff00000000000000"  # top 8 bits set  → distance from all-zero = 8

# Two hashes with Hamming distance exactly 5.
# 0x1f = 0b00011111 → 5 bits set; rest zeros.
PHASH_DIST_5_A = "0000000000000000"
PHASH_DIST_5_B = "000000000000001f"  # 5 bits differ

# Two hashes with Hamming distance exactly 30.
# 0xffffffff = 32 bits set → but we want exactly 30.
# 0x3fffffff = 0b00_111111_11111111_11111111_11111111 → 30 bits set.
PHASH_DIST_30_A = "0000000000000000"
PHASH_DIST_30_B = "000000003fffffff"  # 30 bits differ


# ---------------------------------------------------------------------------
# DedupChecker tests — integration with MemeRepository and DB
# ---------------------------------------------------------------------------

class TestDedupCheckerIsDuplicate:
    """Tests for DedupChecker.is_duplicate behaviour."""

    def _seed_meme(self, db_session, meme_factory, *, reddit_id, phash):
        """Insert one meme into the DB and return it."""
        meme = meme_factory(reddit_id=reddit_id, phash=phash)
        db_session.add(meme)
        db_session.commit()
        return meme

    # 1 — exact reddit_id match ------------------------------------------------
    def test_exact_reddit_id_match_is_duplicate(self, db_session, meme_factory):
        self._seed_meme(db_session, meme_factory, reddit_id="dup001", phash=PHASH_ALL_ZERO)
        repo = MemeRepository(db_session)
        checker = DedupChecker(repo)

        assert checker.is_duplicate("dup001", PHASH_ALL_ONE) is True

    # 2 — unknown reddit_id (proceeds to phash check) --------------------------
    def test_new_reddit_id_not_duplicate_by_id(self, db_session, meme_factory):
        """An unseen reddit_id with a completely different phash is not a duplicate."""
        self._seed_meme(db_session, meme_factory, reddit_id="existing", phash=PHASH_ALL_ZERO)
        repo = MemeRepository(db_session)
        checker = DedupChecker(repo)

        # phash is all-ones → distance 64 from the stored all-zeros → not duplicate
        assert checker.is_duplicate("brand_new", PHASH_ALL_ONE) is False

    # 3 — identical phash -------------------------------------------------------
    def test_identical_phash_is_duplicate(self, db_session, meme_factory):
        self._seed_meme(db_session, meme_factory, reddit_id="img1", phash=PHASH_ALL_ZERO)
        repo = MemeRepository(db_session)
        checker = DedupChecker(repo)

        assert checker.is_duplicate("new_post", PHASH_ALL_ZERO) is True

    # 4 — phash within threshold (distance 5, threshold 10) --------------------
    def test_slightly_different_phash_within_threshold_is_duplicate(
        self, db_session, meme_factory
    ):
        self._seed_meme(db_session, meme_factory, reddit_id="img2", phash=PHASH_DIST_5_A)
        repo = MemeRepository(db_session)
        checker = DedupChecker(repo)

        assert checker.is_duplicate("new_post", PHASH_DIST_5_B, threshold=10) is True

    # 5 — phash beyond threshold (distance 30, threshold 10) -------------------
    def test_very_different_phash_beyond_threshold_is_not_duplicate(
        self, db_session, meme_factory
    ):
        self._seed_meme(db_session, meme_factory, reddit_id="img3", phash=PHASH_DIST_30_A)
        repo = MemeRepository(db_session)
        checker = DedupChecker(repo)

        assert checker.is_duplicate("new_post", PHASH_DIST_30_B, threshold=10) is False

    # 6 — phash at exact boundary (distance == threshold) → duplicate ----------
    def test_phash_at_exact_threshold_boundary_is_duplicate(
        self, db_session, meme_factory
    ):
        self._seed_meme(db_session, meme_factory, reddit_id="img4", phash=PHASH_DIST_5_A)
        repo = MemeRepository(db_session)
        checker = DedupChecker(repo)

        # distance is 5, threshold is 5 → still duplicate
        assert checker.is_duplicate("new_post", PHASH_DIST_5_B, threshold=5) is True

    # 7 — phash one above threshold → not duplicate ----------------------------
    def test_phash_one_above_threshold_is_not_duplicate(
        self, db_session, meme_factory
    ):
        self._seed_meme(db_session, meme_factory, reddit_id="img5", phash=PHASH_DIST_5_A)
        repo = MemeRepository(db_session)
        checker = DedupChecker(repo)

        # distance is 5, threshold is 4 → not duplicate
        assert checker.is_duplicate("new_post", PHASH_DIST_5_B, threshold=4) is False

    # 8 — empty DB → always new ------------------------------------------------
    def test_dedup_against_empty_db_always_new(self, db_session):
        repo = MemeRepository(db_session)
        checker = DedupChecker(repo)

        assert checker.is_duplicate("anything", PHASH_ALL_ZERO) is False

    # 9 — check order: id first, then phash ------------------------------------
    def test_dedup_check_order_id_first_then_phash(self, db_session, meme_factory):
        """When reddit_id matches, result is True regardless of phash distance."""
        self._seed_meme(db_session, meme_factory, reddit_id="match_id", phash=PHASH_ALL_ZERO)
        repo = MemeRepository(db_session)
        checker = DedupChecker(repo)

        # phash is completely different (distance 64) but reddit_id already matches
        assert checker.is_duplicate("match_id", PHASH_ALL_ONE, threshold=0) is True


# ---------------------------------------------------------------------------
# compute_phash tests — consistency & distinctness
# ---------------------------------------------------------------------------

class TestComputePhash:

    # 10 — same bytes → same hash ----------------------------------------------
    def test_compute_phash_produces_consistent_hash_for_same_image(self):
        hash1 = compute_phash(RED_IMAGE_BYTES)
        hash2 = compute_phash(RED_IMAGE_BYTES)

        assert isinstance(hash1, str)
        assert hash1 == hash2

    # 11 — different images → different hashes ----------------------------------
    def test_compute_phash_different_for_unrelated_images(self):
        red_hash = compute_phash(RED_IMAGE_BYTES)
        blue_hash = compute_phash(BLUE_IMAGE_BYTES)

        assert red_hash != blue_hash


# ---------------------------------------------------------------------------
# hamming_distance tests — pure function with known hex inputs
# ---------------------------------------------------------------------------

class TestHammingDistance:

    # 12 — identical hashes → 0 ------------------------------------------------
    def test_hamming_distance_identical_hashes(self):
        assert hamming_distance("abcdef1234567890", "abcdef1234567890") == 0

    # 13 — known value: all-zero vs ff-prefix = 8 ------------------------------
    def test_hamming_distance_known_values(self):
        assert hamming_distance("0000000000000000", "ff00000000000000") == 8

    # 14 — all bits different → 64 ---------------------------------------------
    def test_hamming_distance_all_different(self):
        assert hamming_distance("0000000000000000", "ffffffffffffffff") == 64

    # 15 — invalid hex input → max distance sentinel (64) ---------------------
    def test_hamming_distance_invalid_hex_returns_max(self):
        """Non-hex input returns 64 (maximum distance sentinel) without raising."""
        assert hamming_distance("NOT_HEX", "0000000000000000") == 64
        assert hamming_distance("0000000000000000", "ZZZZZZZZ") == 64
