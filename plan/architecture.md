# Architecture

This page explains how the pieces of `redit-scraper` fit together and why they are separated the way they are.

## The big picture

The project has two halves that run inside the same program but do different jobs:

1. **The collector half** — wakes up on a timer, asks Reddit for new posts, throws away anything that isn't a usable meme, checks whether it has seen this meme before (even under a different link), downloads the media file, and saves a record of it.
2. **The serving half** — a small web API that the separate "meme voting arena" app can call to fetch a batch of memes it hasn't shown to users yet.

These two halves share the same database and the same folder of downloaded media files, but neither one needs to know how the other works internally. This separation matters because the voting arena app is a different project with its own stack (not decided yet) — it should only ever need to speak plain HTTP to this project, never share Python code or database internals directly.

## Diagram

```mermaid
flowchart TB
    subgraph reddit_side [Reddit]
        RedditAPI["Reddit API<br/>(official, via OAuth)"]
    end

    subgraph scraper_side ["redit-scraper (this project)"]
        Scheduler["Scheduler<br/>(APScheduler timer)"]
        Fetcher["Fetcher<br/>(PRAW client)"]
        Filters["Filters<br/>(is this a usable meme?)"]
        Storage["Storage<br/>(download file to media/)"]
        Dedup["Dedup<br/>(perceptual hash check)"]
        DB[("SQLite database<br/>meme records")]
        MediaFolder[["media/ folder<br/>actual image/gif/video files"]]
        API["Web API<br/>(FastAPI: /health, /memes)"]

        Scheduler -->|"every N minutes"| Fetcher
        Fetcher -->|"raw posts"| Filters
        Filters -->|"eligible posts only"| Storage
        Storage --> MediaFolder
        Storage --> Dedup
        Dedup -->|"new and not a repost"| DB
        API --> DB
        API --> MediaFolder
    end

    subgraph outside ["Other project (stack not decided yet)"]
        VotingApp["Meme Voting Arena app"]
    end

    Fetcher <-->|"OAuth script-app credentials"| RedditAPI
    VotingApp -->|"plain HTTP requests"| API
```

## Why each step exists

- **Scheduler** — nothing runs unless something starts it. This keeps the "check for new memes" job running automatically without a person or a separate cron system.
- **Fetcher** — the only part of the project that talks to Reddit directly. If Reddit's API ever changes, this is the one file that needs updating.
- **Filters** — Reddit's subreddit feeds contain a lot of noise: text discussion posts, moderator announcements pinned to the top, and self-posts with no media. Filtering happens immediately so nothing downstream wastes time on posts that were never going to be memes.
- **Storage** — media files (the actual pictures/gifs/videos) are kept separately from the database. Databases are bad at storing large binary files efficiently; a plain folder on disk is simpler and faster for this project's size.
- **Dedup** — the same meme gets reposted across many subreddits, often re-uploaded so it has a brand-new Reddit link. Comparing the actual image content (via a "perceptual hash," a short fingerprint of what the image looks like) catches these repeats even when the link is different. See [Data Model](data-model.md) for how this is stored.
- **Database** — one single, small SQLite file holding the list of memes collected so far, their sources, and their fingerprints.
- **Web API** — the one and only door into this project from the outside. The voting arena app never touches the database or the media folder directly; it only ever calls the API.

## Why the collector and the API live in the same running program (for now)

Running the timer-based collector and the web API in one process is the simplest possible setup: one program to start, one program to keep running. As usage grows, these could be split into two separate processes (see [Roadmap](roadmap.md)) — for instance, if the collector needs to run on a stricter schedule than the web server's lifecycle allows. That split is not needed yet, so it is deferred.
