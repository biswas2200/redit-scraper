# Roadmap

This page separates what is being built right now from what is intentionally being left for later. Nothing in the "later" section should be built early just because it seems easy — building it now would mean guessing at requirements the voting arena app hasn't defined yet.

## Phase 1 — this project, standalone (current focus)

The goal of this phase is a working scraper and API that can run on one machine with almost no setup.

- [ ] Register a Reddit "script" app at the [Reddit app preferences page](https://www.reddit.com/prefs/apps) to get API credentials (manual step, done by the project owner, not automatable).
- [ ] Build the collector: fetch → filter → dedup → store, as described in [Architecture](architecture.md).
- [ ] Build the web API described in [API Contract](api-contract.md).
- [ ] Automated tests for filtering and duplicate-detection logic, since those are the parts most likely to have subtle bugs.
- [ ] A manual "run once" script to test collection without waiting for the timer, useful while developing.

Once Phase 1 is working end-to-end (memes visibly flowing from Reddit into the local database and out through the API), this project is considered functionally complete on its own.

## Phase 2 — connecting to the meme voting arena app

This phase starts once the voting arena app's own stack and hosting plan are decided. Until then, this section stays intentionally vague:

- Confirm the voting arena app can reach this project's API (same machine? same network? does this need to be deployed somewhere reachable over the internet?).
- Revisit [API Contract](api-contract.md) together with however the voting arena app's data needs are shaped, and adjust the contract there first before changing code.
- Decide whether any authentication is needed between the two apps.

## Phase 3 — possible later upgrades (not started, not scheduled)

These are only listed so they aren't forgotten, not because they are expected to be needed soon:

- **Move from SQLite to a server database** (e.g. PostgreSQL) if more than one machine needs to read/write the database at once. SQLAlchemy was chosen specifically to make this an easy switch when it becomes necessary — see [Tech Stack](tech-stack.md).
- **Move media files to cloud storage** (e.g. S3-compatible storage) if this project is deployed somewhere without reliable persistent disk space.
- **Split the collector and the web API into two separate running programs**, if the timer-based collection job ever needs a different deployment schedule or resource allocation than the web API.
- **Containerize with Docker** once there's an actual deployment target to containerize for.

## How to use this roadmap

When starting work on anything, check this list first. If a task isn't listed under the current phase, it's out of scope until the earlier phase is done — flag it back to the project owner rather than building ahead of plan.
