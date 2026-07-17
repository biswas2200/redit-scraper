# Tech Stack

This page lists every major tool the project uses, in plain English, with a link to its official documentation. If a tool is swapped later, this page is updated first.

## Language and runtime

- **[Python](https://www.python.org/) 3.11 or newer.** Chosen because Reddit's most reliable API library is written for Python, and Python has strong, mature tools for image comparison, which this project needs for finding repost memes.

## Talking to Reddit

- **[PRAW (Python Reddit API Wrapper)](https://praw.readthedocs.io/)** — the standard library for reading Reddit through its official API instead of scraping web pages by hand. It handles logging in, rate limits (how many requests per minute are allowed), and pagination automatically.
- **[Reddit's official API](https://www.reddit.com/dev/api/)** — the underlying service PRAW talks to. Reddit requires an app to be registered before it will allow API access; see the [Reddit app preferences page](https://www.reddit.com/prefs/apps) where a "script" type app is created to get the credentials this project needs.

Scraping Reddit's HTML pages directly is deliberately avoided. Reddit blocks that kind of traffic and it breaks their terms of service. The official API is the only supported way in.

## Web API layer

- **[FastAPI](https://fastapi.tiangolo.com/)** — the web framework that exposes the `/memes` endpoint (and others) to the voting arena app. Chosen for being lightweight, fast to build with, and for automatically generating interactive API documentation.
- **[Uvicorn](https://www.uvicorn.org/)** — the server process that actually runs the FastAPI application.

## Storage

- **[SQLite](https://www.sqlite.org/)** — the database used to store meme details (title, subreddit, links, vote-readiness, etc). It is a single file on disk, so nothing needs to be installed or configured to get started.
- **[SQLAlchemy](https://www.sqlalchemy.org/)** — the library used to define the database structure and read/write from it in Python. It is a deliberate choice because it does not lock the project into SQLite forever: moving to a bigger database like PostgreSQL later is a one-line configuration change, not a rewrite.
- **Local disk folder (`media/`)** — where the actual meme images/GIFs/videos are saved. No cloud storage service is used at this stage; see [Roadmap](roadmap.md) for when that might change.

## Settings

- **[Pydantic Settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)** — reads configuration (Reddit credentials, which subreddits to follow, how often to check) from a `.env` file instead of hard-coding it into the program.

## Finding duplicate memes

- **[Pillow](https://pillow.readthedocs.io/)** — the standard Python library for opening and processing image files.
- **[ImageHash](https://github.com/JohannesBuchner/imagehash)** — turns an image into a short fingerprint (a "perceptual hash") that stays similar even if the image was resized, re-compressed, or re-uploaded somewhere else. This is how the project recognizes "this is the same meme I already have," even when the file itself isn't byte-for-byte identical.

## Scheduling

- **[APScheduler](https://apscheduler.readthedocs.io/)** — runs the "check Reddit for new memes" job automatically on a timer (for example, every 15 minutes), inside the same running program as the web API. This avoids needing a separate cron job or worker process for the first version of this project.

## Downloading media files

- **[httpx](https://www.python-httpx.org/)** — used to download the actual image/video files from the URLs Reddit provides.

## Testing

- **[pytest](https://docs.pytest.org/)** — runs the automated tests that check the filtering and duplicate-detection logic without needing a live internet connection.

## Deliberately not used (for now)

- **Docker** — not needed yet since everything runs as a single local Python program with a file-based database. Revisit in [Roadmap](roadmap.md) if this needs to be deployed to a server.
- **Cloud storage (S3 or similar)** — local disk is enough while the project is small; see [Roadmap](roadmap.md).
- **PostgreSQL or another server database** — SQLite is enough for one machine; SQLAlchemy makes switching later straightforward.
