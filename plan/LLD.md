# Low-Level Design (LLD)

This document outlines the Low-Level Design of the `redit-scraper` application, detailing the class structures and their relationships.

## Class Diagram

```mermaid
classDiagram
    %% Models
    class Meme {
        +int id
        +str reddit_id
        +str subreddit
        +str title
        +Optional[str] author
        +str permalink
        +str media_url
        +str media_path
        +str media_type
        +Optional[str] phash
        +int score
        +bool nsfw
        +datetime created_utc
        +datetime fetched_at
        +Index ix_memes_subreddit_score
        +Index ix_memes_created_utc
    }

    class Settings {
        +str database_url
        +str reddit_client_id
        +str reddit_client_secret
        +str reddit_user_agent
        +str reddit_username
        +str reddit_password
        +List[str] subreddits
        +int fetch_limit
        +Path media_dir
        +bool allow_nsfw
        +int phash_threshold
    }

    class CollectionResult {
        +int new_count
        +int skipped_count
        +int failed_count
        +List[str] errors
    }

    %% Repository
    class MemeRepository {
        -Session session
        +save(Meme meme) Meme
        +get_batch(int limit, int after_id) List[Meme]
        +exists_by_reddit_id(str reddit_id) bool
        +get_all_phashes() dict
    }

    %% Services
    class Collector {
        -MemeRepository repository
        -Settings settings
        -AsyncClient http_client
        -DedupChecker dedup
        -Logger logger
        +collect_once(Any reddit_client) CollectionResult
    }

    class DedupChecker {
        -MemeRepository repository
        -dict _phash_cache
        +is_duplicate(str reddit_id, str phash, int threshold) bool
    }

    %% Relationships
    Collector --> MemeRepository : Uses
    Collector --> DedupChecker : Uses
    Collector --> Settings : Uses
    Collector --> CollectionResult : Returns
    DedupChecker --> MemeRepository : Uses
    MemeRepository --> Meme : Manages
```

## Module Responsibilities

1. **`app.models`**: Defines the SQLAlchemy ORM definitions (`Meme`). `phash` and `author` are nullable — videos/gifs don't have a perceptual image hash, and deleted accounts have no author.
2. **`app.repository`**: Encapsulates DB queries. `MemeRepository` handles fetching and saving `Meme` entities. `get_all_phashes()` bulk-loads all phashes for the in-memory dedup cache.
3. **`app.dedup`**: Contains `DedupChecker` which loads all phashes into `_phash_cache` on init (O(1) subsequent lookups), `compute_phash()` and `hamming_distance()` helpers.
4. **`app.collector`**: Orchestrates the pipeline. Phash is only computed for `media_type == "image"`. On any error mid-processing, the partially-downloaded file is deleted before propagating.
5. **`app.storage`**: Provides `download_media()` for streaming downloads. Uses flat try/except/finally for correct partial-file cleanup.
6. **`app.filters`**: Stateless functions `filter_posts()` and `detect_media_type()` that reject invalid post types (text, gallery, stickied, deleted, NSFW if disallowed).
7. **`app.api`**: FastAPI app using `lifespan` for database initialisation. `MemeResponse` uses a `@model_validator` that copies ORM attributes to a dict (never mutates the live ORM object). Cursor pagination fetches `limit + 1` to detect the next page without a false-positive.
