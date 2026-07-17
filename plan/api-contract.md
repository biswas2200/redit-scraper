# API Contract

This page describes the web API that the meme voting arena app (or anything else) will use to pull memes from this project. It is served by [FastAPI](https://fastapi.tiangolo.com/); once the code exists, FastAPI also auto-generates a live, interactive version of this same documentation at `/docs`.

This is the only door into the project. Nothing outside this project ever reads the database or the media folder directly.

## `GET /health`

A simple check used to confirm the service is running. Returns `200 OK` with a small JSON body if everything is fine. Useful for monitoring and for automated deployment checks later.

## `GET /memes`

Returns a batch of memes, newest-first, for the calling app to show to users for voting.

**Query parameters:**

| Parameter | Required? | Meaning |
|---|---|---|
| `limit` | No (default: 20) | How many memes to return in this batch. |
| `after_id` | No | Only return memes with an internal `id` (see [Data Model](data-model.md)) less than this value. Used for paging through results without seeing the same meme twice. |

**Example request:**

```
GET /memes?limit=10&after_id=482
```

**Example response:**

```json
{
  "items": [
    {
      "id": 481,
      "subreddit": "memes",
      "title": "when the code finally compiles",
      "media_url": "https://i.redd.it/example.jpg",
      "media_type": "image",
      "score": 4213,
      "permalink": "https://www.reddit.com/r/memes/comments/example",
      "created_utc": "2026-07-10T14:32:00Z"
    }
  ],
  "next_after_id": 460
}
```

Notes on the fields returned:
- `media_url` in the response points at this project's own web address for the downloaded file (served from the local `media/` folder), not the original Reddit link, so the calling app doesn't depend on Reddit's servers staying available.
- `next_after_id` is what the calling app should pass as `after_id` on its next request to keep paging forward. It is left out (or set to nothing) once there are no more memes to page through.
- Internal database fields not useful to a consumer — like `phash` or `reddit_id` — are intentionally left out of the response. If the voting arena app turns out to need one of them, this page is updated first before it is added.

## What is deliberately not in this API yet

- **Any endpoint related to voting or scores from the arena app** — that data belongs to the voting arena app's own storage, not here (see [Data Model](data-model.md#why-there-is-no-votes-table-here)).
- **Authentication** — this project is expected to run privately, reachable only by the voting arena app, not exposed publicly. If that changes, this page is updated first with the chosen approach before anything is implemented.
