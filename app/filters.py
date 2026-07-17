"""
Filtering logic for incoming Reddit posts.

This module sanitizes and parses the raw JSON objects returned by PRAW (Python Reddit API Wrapper),
applying business rules to exclude unwanted posts (e.g. self-posts, stickied posts, galleries).
"""

from typing import Any, Dict, List, Optional
from urllib.parse import urlparse


def detect_media_type(url: str) -> Optional[str]:
    """
    Detect the type of media from a given URL based on file extension or domain.
    
    Args:
        url (str): The URL of the media file.
        
    Returns:
        Optional[str]: 'image', 'video', 'gif', or None if it cannot be determined.
    """
    parsed = urlparse(url)
    path = parsed.path.lower()
    
    # Check for Reddit's native video host domain
    if "v.redd.it" in parsed.netloc:
        return "video"
        
    if path.endswith((".jpg", ".jpeg", ".png")):
        return "image"
    elif path.endswith(".gif"):
        return "gif"
    elif path.endswith(".mp4"):
        return "video"
        
    return None


def filter_posts(posts: List[Any], allow_nsfw: bool = True) -> List[Dict[str, Any]]:
    """
    Filter raw Reddit post objects and extract a standardized dictionary of fields.
    
    This function applies the following exclusions:
    - Text-only posts (is_self=True)
    - Stickied announcements
    - Multi-image galleries (currently unsupported)
    - Posts that have been deleted/removed
    - NSFW posts (if allow_nsfw is False)
    - Posts without valid media URLs
    
    Args:
        posts (List[Any]): List of raw PRAW submission objects.
        allow_nsfw (bool): Whether to include NSFW tagged posts.
        
    Returns:
        List[Dict[str, Any]]: A sanitized list of dictionaries containing strictly the fields required by the app.
    """
    filtered = []
    
    for post in posts:
        # Reject self posts (text only)
        if getattr(post, "is_self", False):
            continue
            
        # Reject pinned/stickied posts
        if getattr(post, "stickied", False):
            continue
            
        # Reject galleries (for now, phase 1)
        if getattr(post, "is_gallery", False):
            continue
            
        # Reject deleted/removed posts
        if getattr(post, "removed_by_category", None) is not None:
            continue
            
        # Check NSFW flag
        is_nsfw = getattr(post, "over_18", False)
        if is_nsfw and not allow_nsfw:
            continue
            
        # Attempt to get the media URL
        media_url = getattr(post, "url", "")
        
        # For Reddit videos, the primary 'url' field often points to the comments page.
        # We need to extract the raw .mp4 fallback URL.
        if getattr(post, "is_video", False) and hasattr(post, "media"):
            media_info = getattr(post, "media", {}) or {}
            reddit_video = media_info.get("reddit_video", {})
            media_url = reddit_video.get("fallback_url", media_url)
            
        if not media_url:
            continue
            
        # Detect the media type (image, gif, video)
        media_type = detect_media_type(media_url)
        if not media_type:
            continue
            
        # Extract author name safely (PRAW sometimes returns None for deleted users)
        author = getattr(post, "author", None)
        author_name = author.name if author else None
        
        # Extract subreddit display name safely
        subreddit = getattr(post, "subreddit", None)
        subreddit_name = subreddit.display_name if subreddit else ""
        
        # Construct the sanitized dictionary
        filtered.append({
            "reddit_id": getattr(post, "id", ""),
            "subreddit": subreddit_name,
            "title": getattr(post, "title", ""),
            "author": author_name,
            "permalink": getattr(post, "permalink", ""),
            "media_url": media_url,
            "media_type": media_type,
            "score": getattr(post, "score", 0),
            "nsfw": is_nsfw,
            "created_utc": getattr(post, "created_utc", 0.0),
        })
        
    return filtered
