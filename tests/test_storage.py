"""
Tests for app.storage — Media download seam.

Mocks httpx at the system boundary using respx.
Uses tmp_path for filesystem isolation.
"""

import httpx
import pytest
import respx

from app.storage import StorageError, download_media


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
IMAGE_URL = "https://i.redd.it/abc123.jpg"
PNG_URL = "https://i.redd.it/xyz789.png"
GIF_URL = "https://i.redd.it/funny.gif"
FAKE_IMAGE_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 100  # minimal JPEG-ish blob


# ---------------------------------------------------------------------------
# Success-path tests
# ---------------------------------------------------------------------------
class TestDownloadMediaSuccess:
    """download_media saves files correctly on a healthy response."""

    @respx.mock
    async def test_download_image_saves_to_correct_path(self, tmp_path):
        """A mocked 200 response is written to a file inside dest_dir."""
        respx.get(IMAGE_URL).mock(
            return_value=httpx.Response(200, content=FAKE_IMAGE_BYTES)
        )

        result = await download_media(IMAGE_URL, tmp_path)

        assert result.parent == tmp_path
        assert result.exists()
        assert result.read_bytes() == FAKE_IMAGE_BYTES

    @respx.mock
    async def test_download_generates_unique_filenames(self, tmp_path):
        """Two downloads of the same URL produce different local filenames."""
        respx.get(IMAGE_URL).mock(
            return_value=httpx.Response(200, content=FAKE_IMAGE_BYTES)
        )

        path_a = await download_media(IMAGE_URL, tmp_path)
        path_b = await download_media(IMAGE_URL, tmp_path)

        assert path_a.name != path_b.name
        assert path_a.exists() and path_b.exists()

    @respx.mock
    @pytest.mark.parametrize(
        "url, expected_ext",
        [
            (IMAGE_URL, ".jpg"),
            (PNG_URL, ".png"),
            (GIF_URL, ".gif"),
        ],
        ids=["jpg", "png", "gif"],
    )
    async def test_download_preserves_file_extension(
        self, tmp_path, url, expected_ext
    ):
        """The saved file keeps the extension from the source URL."""
        respx.get(url).mock(
            return_value=httpx.Response(200, content=FAKE_IMAGE_BYTES)
        )

        result = await download_media(url, tmp_path)

        assert result.suffix == expected_ext

    @respx.mock
    async def test_download_creates_media_directory_if_missing(self, tmp_path):
        """dest_dir is created automatically when it doesn't exist yet."""
        nested = tmp_path / "sub" / "deep"
        assert not nested.exists()

        respx.get(IMAGE_URL).mock(
            return_value=httpx.Response(200, content=FAKE_IMAGE_BYTES)
        )

        result = await download_media(IMAGE_URL, nested)

        assert nested.is_dir()
        assert result.exists()


# ---------------------------------------------------------------------------
# Error-path tests
# ---------------------------------------------------------------------------
class TestDownloadMediaErrors:
    """download_media raises StorageError on failures at the HTTP boundary."""

    @respx.mock
    async def test_download_http_error_raises_storage_error(self, tmp_path):
        """A 404 response raises StorageError."""
        respx.get(IMAGE_URL).mock(
            return_value=httpx.Response(404)
        )

        with pytest.raises(StorageError):
            await download_media(IMAGE_URL, tmp_path)

    @respx.mock
    async def test_download_server_error_raises_storage_error(self, tmp_path):
        """A 500 response raises StorageError."""
        respx.get(IMAGE_URL).mock(
            return_value=httpx.Response(500)
        )

        with pytest.raises(StorageError):
            await download_media(IMAGE_URL, tmp_path)

    @respx.mock
    async def test_download_network_timeout_raises_storage_error(
        self, tmp_path
    ):
        """A network timeout raises StorageError."""
        respx.get(IMAGE_URL).mock(
            side_effect=httpx.ConnectTimeout("connection timed out")
        )

        with pytest.raises(StorageError):
            await download_media(IMAGE_URL, tmp_path)

    @respx.mock
    async def test_download_corrupted_response_handled(self, tmp_path):
        """An incomplete/corrupted stream raises StorageError and leaves no partial file."""
        respx.get(IMAGE_URL).mock(
            side_effect=httpx.ReadError("connection reset mid-stream")
        )

        with pytest.raises(StorageError):
            await download_media(IMAGE_URL, tmp_path)

        # No partial files should remain in dest_dir
        leftover = list(tmp_path.iterdir())
        assert leftover == [], f"Partial files left behind: {leftover}"

    @respx.mock
    async def test_download_partial_write_leaves_no_file(self, tmp_path):
        """If the stream dies mid-transfer, no partial file is left behind."""
        async def _broken_stream(*args, **kwargs):
            yield b"partial content"
            raise httpx.ReadError("connection reset")

        respx.get(IMAGE_URL).mock(
            return_value=httpx.Response(200, stream=_broken_stream())
        )
        with pytest.raises((StorageError, Exception)):
            await download_media(IMAGE_URL, tmp_path)

        assert list(tmp_path.iterdir()) == []
