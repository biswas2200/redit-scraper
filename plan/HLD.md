# High-Level Design (HLD)

This document outlines the High-Level Design of the `redit-scraper` application.

## System Architecture

The application is built to run autonomously, fetching Reddit posts on a schedule, filtering and deduplicating them, and storing the memes for consumption by a separate front-end application via a REST API.

### Component Diagram

```mermaid
flowchart TD
    %% External Systems
    Reddit["Reddit API"]
    ClientApp["Meme Voting Arena (Client)"]

    %% Internal Components
    subgraph redit-scraper ["redit-scraper Application"]
        Scheduler["Scheduler Task"]
        Collector["Collector Pipeline"]
        Dedup["Deduplication Engine"]
        Storage["Storage Interface"]
        API["FastAPI Web Server"]
        Repository["Data Repository"]
    end

    %% Data Stores
    DB[(SQLite Database)]
    Disk[[Local File System (media/)]]

    %% Relationships
    Scheduler -->|Triggers| Collector
    Collector -->|Fetches posts| Reddit
    Collector -->|Downloads media| Storage
    Collector -->|Checks duplicates| Dedup
    Collector -->|Persists records| Repository

    Storage -->|Writes files| Disk
    Dedup -->|Queries existing| Repository
    Repository -->|Reads/Writes| DB

    ClientApp -->|HTTP GET /memes| API
    API -->|Fetches records| Repository
    API -->|Serves files| Disk
```

## Component Details

- **Collector Pipeline**: The main orchestration component. It coordinates fetching from Reddit, filtering valid memes, downloading media, checking for duplicates, and saving to the database.
- **Deduplication Engine**: Uses Perceptual Hashing (phash) and Hamming distance to detect visually identical images even if the Reddit ID or file URL differs.
- **Storage Interface**: Handles streaming downloads from Reddit media servers to the local disk, ensuring large files do not exhaust memory.
- **Data Repository**: An abstraction layer (Repository Pattern) over SQLAlchemy that encapsulates all database operations.
- **FastAPI Web Server**: Exposes the curated memes via a paginated REST API, separating the scraping logic from the serving logic.
