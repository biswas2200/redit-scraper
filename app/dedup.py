"""
Deduplication logic for the redit-scraper application.

This module provides tools for computing perceptual hashes (phash) from images
and determining if incoming posts are duplicates of existing posts using
Hamming distance algorithms.
"""

import io

import imagehash
from PIL import Image

from app.repository import MemeRepository


def compute_phash(image_bytes: bytes) -> str:
    """
    Compute the perceptual hash (phash) of an image.
    This hash allows for fuzzy matching of images that have been slightly
    altered, resized, or compressed.
    
    Args:
        image_bytes (bytes): The raw byte content of the image.
        
    Returns:
        str: A 16-character hexadecimal string representing the 64-bit hash.
    """
    with Image.open(io.BytesIO(image_bytes)) as img:
        return str(imagehash.phash(img))


def hamming_distance(hash1: str, hash2: str) -> int:
    """
    Compute the Hamming distance between two hex hash strings.
    The Hamming distance is the number of bits that differ between two hashes.
    
    Args:
        hash1 (str): The first hex hash string.
        hash2 (str): The second hex hash string.
        
    Returns:
        int: The number of differing bits. Returns 64 (maximum distance) if inputs are invalid.
    """
    try:
        val1 = int(hash1, 16)
        val2 = int(hash2, 16)
    except ValueError:
        # Fallback to maximum possible distance if parsing fails
        return 64
        
    # XOR the values; identical bits become 0, differing bits become 1
    xor = val1 ^ val2
    # Count the number of 1s to get the Hamming distance
    return bin(xor).count("1")


class DedupChecker:
    """
    Handles deduplication logic for incoming Reddit posts by comparing
    their perceptual hashes against a pre-loaded in-memory cache of
    existing hashes in the database.
    """

    def __init__(self, repository: MemeRepository):
        """
        Initialize the DedupChecker and load the initial cache.
        
        Args:
            repository (MemeRepository): The database repository to load hashes from.
        """
        self.repository = repository
        # Pre-load all non-null phashes from the database into memory.
        # This prevents an O(N) full table scan for every single incoming post.
        self._phash_cache = self.repository.get_all_phashes()
        
    def is_duplicate(self, reddit_id: str, phash: str, threshold: int = 10) -> bool:
        """
        Check if an incoming post is a duplicate.
        
        A post is considered a duplicate if:
        1. An exact reddit_id match is found (handled prior to this method in collector usually, but re-checked).
        2. The perceptual hash similarity (Hamming distance) is less than or equal to the threshold.
        
        Args:
            reddit_id (str): The Reddit ID of the incoming post.
            phash (str): The perceptual hash of the incoming post's media.
            threshold (int): The maximum acceptable Hamming distance for two images to be considered identical.
            
        Returns:
            bool: True if a duplicate is found, False otherwise.
        """
        # Quick exact match check via database
        if self.repository.exists_by_reddit_id(reddit_id):
            return True
            
        # Fuzzy match check via in-memory cache
        # Note: If the cache grows extremely large (>1M records), this O(N) loop
        # may need to be replaced by a specialized vector/BK-tree database.
        for cached_id, cached_phash in self._phash_cache.items():
            if hamming_distance(phash, cached_phash) <= threshold:
                return True
                
        # If not a duplicate, update the cache so subsequent checks in the same
        # runtime run are aware of this newly processed hash.
        self._phash_cache[reddit_id] = phash
        return False
