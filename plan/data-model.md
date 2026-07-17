# Data Model

This page describes what gets saved in the database and why. The database is a single [SQLite](https://www.sqlite.org/) file, managed through [SQLAlchemy](https://www.sqlalchemy.org/) so it can be swapped for a bigger database later without changing this design.

## Table: `memes`

One row is created per meme that passes the filtering and duplicate checks described in [Architecture](architecture.md).

| Column | Type | Meaning |
|---|---|---|
| `id` | integer, primary key | This project's own internal ID for the meme. This is what the voting arena app will reference when asking for "more memes after this one." |
| `reddit_id` | text, unique | Reddit's own ID for the post it came from. Used to instantly recognize "I have already saved this exact post" without needing to re-download or re-check it. |
| `subreddit` | text | Which subreddit it was collected from, e.g. `memes`. |
| `title` | text | The post's title on Reddit. |
| `author` | text | The Reddit username that posted it (may be blank if the account was deleted). |
| `permalink` | text | The full Reddit URL for the original post, kept for attribution and so a person could go look at the original discussion/comments if curious. |
| `media_url` | text | The original link Reddit gave for the image/gif/video. |
| `media_path` | text | Where the downloaded file lives inside the local `media/` folder. |
| `media_type` | text | One of `image`, `gif`, or `video`. |
| `phash` | text, **nullable** | The perceptual hash "fingerprint" of the image, used to catch reposts that have a different `reddit_id` and `media_url` but are visually the same meme. Only computed for `media_type = "image"`. Videos and GIFs have `NULL` here because `PIL` cannot compute a phash for video files. See [Architecture](architecture.md#why-each-step-exists). |
| `score` | integer | The post's upvote count on Reddit at the moment it was collected. Not a live number — just a snapshot, useful for sorting a batch by "was already popular on Reddit." |
| `nsfw` | boolean | Whether Reddit flagged the post as NSFW. Whether these are collected at all is controlled by a setting (`ALLOW_NSFW`); the flag is kept either way so the voting arena app can decide what to do with it. |
| `created_utc` | datetime | When the post was originally made on Reddit. |
| `fetched_at` | datetime | When this project collected it. |

## Why there is no "votes" table here

Voting is a concern of the meme voting arena app, not this project. This project's only job is to hand over a clean, deduplicated list of memes. Keeping votes out of this database means the voting arena app is free to use whatever database and vote-counting design fits its own needs, without this project needing to change. If that turns out to be wrong once the voting arena app's design is settled, this page gets updated first, and a `votes` table (or a "served" tracking table) gets added deliberately — not as an afterthought.

## Duplicate detection in practice

Two checks happen, in this order, before a meme is saved:

1. **Exact match on `reddit_id`** — cheapest check, catches "I already have this exact post."
2. **Closeness of `phash` to existing rows** — catches "this is a re-upload of a meme I already have, under a new post." Two images are considered the same meme if their fingerprints differ by only a small number of bits (a "Hamming distance" below a threshold). The exact threshold is a tunable constant, documented next to the code once it is written, not duplicated here to avoid the two going out of sync.
