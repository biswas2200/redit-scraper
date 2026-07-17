# Plan: redit-scraper

This folder is the design source of truth for `redit-scraper`. It is written in plain English so anyone can read it without needing to open the code first.

**Rule for this project: the plan is written or updated here before any code is written or changed.** If a decision changes while building the project, this folder gets edited first, and the code follows afterward.

## What this project is

`redit-scraper` is a small background service that:

1. Regularly checks a list of meme subreddits on Reddit.
2. Keeps only real memes (pictures, GIFs, videos) and throws away text posts, pinned posts, and reposts.
3. Saves the meme files and their details in a small local database.
4. Offers a simple web API so another application — the "meme voting arena" app — can ask for a batch of memes to show to people for voting.

The voting arena app itself is a separate project. Its language and database are not decided yet, so this project is built to stand on its own and talk to any future app over a plain web API.

## Documents in this folder

- [Tech Stack](tech-stack.md) — every tool used, and why, with links to the official docs for each.
- [Architecture](architecture.md) — how the pieces fit together, with a diagram.
- [Data Model](data-model.md) — what gets stored in the database and why.
- [API Contract](api-contract.md) — the web endpoints the voting arena app will call.
- [Roadmap](roadmap.md) — what is being built now versus what is deferred until later.

## Current status

Planning stage. No application code has been written yet. See [Roadmap](roadmap.md) for the build order.
