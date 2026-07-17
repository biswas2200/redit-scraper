"""
Storage abstraction module.

This module provides utility functions for asynchronously downloading remote
media files (images, videos) to the local filesystem using httpx streaming.
"""

import uuid
from pathlib import Path
from urllib.parse import urlparse

import httpx


class StorageError(Exception):
    """Custom exception raised for media download failures."""
    pass


async def download_media(
    url: str, dest_dir: Path, client: httpx.AsyncClient | None = None
) -> Path:
    """
    Download a media file asynchronously to a destination directory.
    
    This function uses chunked streaming (8192 bytes per chunk) to avoid loading
    large files (like HD videos) entirely into system memory. If the download
    fails midway, it automatically cleans up the partial file.
    
    Args:
        url (str): The absolute remote URL of the media file.
        dest_dir (Path): The local directory path where the file should be saved.
        client (httpx.AsyncClient | None): An optional existing httpx client for connection pooling.
        
    Returns:
        Path: The absolute path to the successfully downloaded file on disk.
        
    Raises:
        StorageError: If the HTTP request fails, times out, or if the server returns a non-200 status code.
    """
    # Ensure the target directory exists
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Extract the file extension from the URL to preserve the original format
    parsed = urlparse(url)
    ext = Path(parsed.path).suffix
    if not ext:
        # Fallback if no extension is found; filters generally prevent this for known types.
        ext = ".jpg"

    # Generate a collision-free UUID filename
    filename = f"{uuid.uuid4().hex}{ext}"
    file_path = dest_dir / filename

    # Manage httpx client lifecycle if one was not provided
    own_client = client is None
    async_client = httpx.AsyncClient() if own_client else client

    try:
        # Stream the response to avoid memory bloat
        async with async_client.stream("GET", url) as response:
            response.raise_for_status()
            with open(file_path, "wb") as f:
                async for chunk in response.aiter_bytes(chunk_size=8192):
                    f.write(chunk)
                    
    except httpx.HTTPStatusError as e:
        # Clean up the file if the server responded with an error
        file_path.unlink(missing_ok=True)
        raise StorageError(f"HTTP error {e.response.status_code}") from e
        
    except (httpx.TimeoutException, httpx.RequestError) as e:
        # Clean up the file if the connection dropped or timed out
        file_path.unlink(missing_ok=True)
        raise StorageError(str(e)) from e
        
    finally:
        # Close the client only if we instantiated it locally
        if own_client:
            await async_client.aclose()

    return file_path
