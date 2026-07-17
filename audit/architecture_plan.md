# Architecture Plan — redit-scraper
**Version:** 2.0  
**Date:** 2026-07-17  
**Status:** Living document — updated after every audit cycle  
**Author:** Senior Engineer + Senior Architect review (Agent 2 / mail)

> **This file is the project copy.**  
> The canonical in-memory artifact lives at:  
> `~/.gemini/antigravity-cli/brain/d1aefa37-6f98-4762-8ba3-47f6c04d1787/architecture_plan.md`  
> Both copies must be kept in sync on every update.

---

## 1. Purpose

This document is the single source of architectural truth for `redit-scraper`. It:

- Synthesises all `plan/` docs (HLD, LLD, roadmap, tech-stack) into one place.
- Records decisions made *and the reasons behind them*.
- Tracks known architectural debt mapped directly to audit findings.
- Defines the upgrade path across three phases.

> **Rule:** Before adding any new feature or changing any module boundary, update this document first. Code follows the plan, not the other way around.

---

## 2. Current Architecture (Post-Audit v2.0)

### 2.1 System Overview

```
┌────────────────────────────────────────────────────────────────────┐
│                        redit-scraper (single process)              │
│                                                                    │
│  ┌─────────────┐      ┌─────────────────────────────────────────┐ │
│  │  Scheduler  │─────▶│          Collector Pipeline              │ │
│  │ (APScheduler│      │                                         │ │
│  │  every N min│      │  fetch → filter → id-dedup → download   │ │
│  └─────────────┘      │        → phash (thread) → phash-dedup   │ │
│                        │        → save                           │ │
│                        └──────────────┬──────────────────────────┘ │
│                                       │                            │
│               ┌───────────────────────┼───────────────────────┐   │
│               ▼                       ▼                       ▼   │
│          ┌─────────┐           ┌─────────────┐        ┌──────────┐ │
│          │  SQLite │           │  media/     │        │ FastAPI  │ │
│          │   DB    │           │  (disk)     │        │   API    │ │
│          └─────────┘           └─────────────┘        └──────────┘ │
│                                                             │      │
└─────────────────────────────────────────────────────────────┼──────┘
                                                              │
                                               HTTP GET /memes│
                                                              ▼
                                               Meme Voting Arena App
```

### 2.2 Data Flow (Collector)

```mermaid
sequenceDiagram
    participant Sched as Scheduler
    participant Col as Collector
    participant PRAW as Reddit (PRAW)
    participant Filt as filters.py
    participant Repo as MemeRepository
    participant DL as storage.download_media
    participant Thread as asyncio.to_thread
    participant Dedup as DedupChecker
    participant DB as SQLite

    Sched->>Col: collect_once(reddit_client)
    loop each subreddit
        Col->>PRAW: subreddit.hot(limit=N)
        PRAW-->>Col: raw posts
        Col->>Filt: filter_posts(raw_posts)
        Filt-->>Col: eligible posts only

        loop each eligible post
            Col->>Repo: exists_by_reddit_id?
            alt already known
                Repo-->>Col: True → skip
            else new post
                Col->>DL: download_media(url)
                DL-->>Col: local Path
                Col->>Thread: compute_phash(path) [non-blocking]
                Thread-->>Col: phash hex string
                Col->>Dedup: is_duplicate(reddit_id, phash)
                Dedup->>Repo: find_similar_phash(phash, threshold)
                alt visual duplicate
                    Dedup-->>Col: True → delete file, skip
                else unique
                    Col->>Repo: save(Meme)
                    Repo->>DB: INSERT
                end
            end
        end
    end
    Col-->>Sched: CollectionResult
```

### 2.3 Data Flow (API)

```mermaid
sequenceDiagram
    participant Client as Voting Arena App
    participant API as FastAPI /memes
    participant Repo as MemeRepository
    participant DB as SQLite
    participant Disk as media/ folder

    Client->>API: GET /memes?limit=20&after_id=X
    API->>Repo: get_batch(limit=21, after_id=X)
    Repo->>DB: SELECT … WHERE id < X ORDER BY id DESC LIMIT 21
    DB-->>Repo: rows
    Repo-->>API: List[Meme]
    API->>API: trim to 20, has_more = len(raw) > 20
    API->>API: rewrite media_path → /media/{filename}
    API-->>Client: { items: [...], next_after_id: id | null }
    Client->>Disk: GET /media/{filename}  (StaticFiles)
```

### 2.4 Module Map

| Module | Layer | Responsibility |
|--------|-------|---------------|
| `app/config.py` | Config | Pydantic-settings; env/`.env` → `Settings` object |
| `app/models.py` | Domain | SQLAlchemy ORM — `Meme` table, indexes, tz-aware datetimes |
| `app/repository.py` | Data | Repository pattern; all SQL in one place |
| `app/filters.py` | Domain | Stateless post filtering + media-type detection |
| `app/dedup.py` | Domain | `DedupChecker`, `compute_phash`, `hamming_distance` |
| `app/storage.py` | Infra | Async streaming download; `StorageError` |
| `app/collector.py` | App | Orchestration pipeline; `CollectionResult` |
| `app/api.py` | Delivery | FastAPI routes, Pydantic response models, `get_db` DI |

---

## 3. Architecture Decision Records (ADRs)

### ADR-001 — SQLite as primary database (Phase 1)
**Status:** Accepted  
**Context:** Single-machine deployment, single writer (collector), single reader (API). No concurrency requirement beyond this.  
**Decision:** Use SQLite via SQLAlchemy with `check_same_thread=False` and a `SessionLocal` factory.  
**Consequence:** Simple, zero-config setup. **Must migrate to PostgreSQL if** any of these occur: (a) multi-process deployment, (b) concurrent writers, (c) full-text search on titles, (d) phash similarity offloaded to DB (requires `bit_count()`).  
**Linked issues:** ISSUE-04 (O(N) phash scan — unsolvable in SQLite without extensions), ISSUE-07 (thread safety caveat).

---

### ADR-002 — Single process: collector + API in same program
**Status:** Accepted (Phase 1 only)  
**Context:** Simplest possible deployment — one `uvicorn` process, one program to monitor.  
**Decision:** APScheduler runs the collector loop as a background job inside the same event loop that serves HTTP requests.  
**Consequence:** A long-running collection job (e.g. downloading 50 large videos) competes with API request latency. Acceptable now because the API is not user-facing yet.  
**Trigger to split:** When the Voting Arena app goes live and API p95 latency exceeds 200ms during collection runs.  
**Linked issues:** ISSUE-08 (phash now off-loaded to thread — partial mitigation).

---

### ADR-003 — Perceptual hash dedup in Python (not DB)
**Status:** Accepted (Phase 1, reviewed at 10k memes)  
**Context:** SQLite has no native Hamming distance function. Implementing it as a DB extension is complex.  
**Decision:** Load all phash values from DB into Python, compute XOR + popcount in memory per post.  
**Consequence:** O(N) per new post. At 10k memes: ~10ms. At 100k memes: ~100ms per post, ~5s per collection run. **Review at 50k memes.**  
**Upgrade path (Phase 3):** PostgreSQL + `bit_count(a # b)` or pgvector. Alternatively, cache all hashes at process startup in a set and compare in-memory.  
**Linked issues:** ISSUE-04.

---

### ADR-004 — Cursor pagination via `id < after_id`
**Status:** Accepted  
**Context:** Simple, stable cursor. `id` is monotonically increasing and indexed.  
**Decision:** `GET /memes?after_id=X&limit=N` → `SELECT … WHERE id < X ORDER BY id DESC LIMIT N+1`. Fetch `N+1` rows to detect `has_more` without a separate `COUNT` query.  
**Consequence:** Eliminates pagination false-positive (ISSUE-03). Cost: one extra row fetched per page.  
**Note:** Offset-based pagination (`OFFSET N`) was explicitly rejected — it degrades to O(N) on large tables and produces wrong results if rows are inserted between pages.

---

### ADR-005 — Media stored on local disk, served by StaticFiles
**Status:** Accepted (Phase 1)  
**Context:** Simplest possible media serving. No CDN, no S3, no presigned URLs needed yet.  
**Decision:** `download_media()` streams to `media/` directory. FastAPI mounts `StaticFiles` at `/media`.  
**Consequence:** Media files are not replicated. Server restart does not lose them (they're on disk). **Must move to object storage if** the service is containerised and the container's disk is ephemeral.  
**Trigger to change:** Docker/K8s deployment.

---

### ADR-006 — Pydantic V2 + pydantic-settings
**Status:** Accepted  
**Context:** Pydantic V1's inner `Config` class is deprecated in V2. `model_validator` / `field_validator` are the V2 idioms.  
**Decision:** All models and settings use `ConfigDict`, `@field_validator`, `model_config` (V2 API).  
**Consequence:** Eliminates the `PydanticDeprecatedSince20` warning. Locks Python ≥ 3.11 (already required).

---

## 4. Known Architectural Debt

Mapped directly from the audit. Items marked ✅ are fixed in v2.0.

| ID | Severity | Description | Status |
|----|----------|-------------|--------|
| ISSUE-01 | 🔴 CRITICAL | Naive `datetime.utcnow` on `fetched_at` | ✅ Fixed |
| ISSUE-02 | 🔴 CRITICAL | Empty `phash=""` sentinel silent-skipped phash check | ✅ Fixed |
| ISSUE-03 | 🔴 CRITICAL | Pagination false-positive (`count == limit`) | ✅ Fixed |
| ISSUE-04 | 🔴 CRITICAL | O(N) full table scan on every phash dedup call | ⏳ ADR-003 (Phase 3 target) |
| ISSUE-05 | 🟠 HIGH | Nested try/except/finally fragile structure in `storage.py` | ✅ Fixed |
| ISSUE-06 | 🟠 HIGH | Module-level `Settings()` + `create_engine()` at import | ⏳ Phase 2 (lifespan DI) |
| ISSUE-07 | 🟠 HIGH | `check_same_thread=False` without pool config | ⏳ ADR-001 (Phase 3, move to PG) |
| ISSUE-08 | 🟠 HIGH | Blocking phash I/O on event loop thread | ✅ Fixed (`asyncio.to_thread`) |
| ISSUE-09 | 🟡 MEDIUM | Hamming distance logic duplicated | ⏳ Phase 2 refactor |
| ISSUE-10 | 🟡 MEDIUM | Business logic (URL rewrite) in route handler | ⏳ Phase 2 refactor |
| ISSUE-11 | 🟡 MEDIUM | `fetch_limit=0` silently accepted | ✅ Fixed |
| ISSUE-13 | 🟡 MEDIUM | Missing DB indexes (`subreddit`, `created_utc`) | ✅ Fixed |
| ISSUE-14 | 🟡 MEDIUM | `datetime.fromtimestamp()` used local timezone | ✅ Fixed |
| ISSUE-15–23 | 🔵 LOW | Test gaps | ✅ Fixed (6 new tests added) |

---

## 5. Upgrade Roadmap

### Phase 1 — Current (Standalone scraper)
**Goal:** Working meme pipeline on one machine, zero external dependencies.

- [x] Collector pipeline: fetch → filter → dedup → download → save
- [x] Web API: `/health`, `/memes` with cursor pagination
- [x] Full test suite (102 tests, 0 failures)
- [x] Audit v2.0 fixes applied
- [ ] Manual "collect once" CLI script (PRAW session, no scheduler)
- [ ] Scheduler smoke test

### Phase 2 — Integration with Voting Arena
**Goal:** Connect the scraper API to the Voting Arena app.

- [ ] Confirm network reachability (same host? VPN? public internet?)
- [ ] Add API key / bearer token auth (decide with Voting Arena team)
- [ ] Move `Settings()` + `create_engine()` into FastAPI `lifespan` (ISSUE-06)
- [ ] Deduplicate `hamming_distance` into `app/utils.py` (ISSUE-09)
- [ ] Move URL-rewrite logic into a `MemeResponse` factory method (ISSUE-10)
- [ ] Add `subreddit` filter query param to `/memes` (likely needed by Voting Arena)

### Phase 3 — Scale (when warranted)
**Triggers:** >50k memes, multi-machine deploy, or containerisation.

- [ ] Migrate from SQLite → PostgreSQL
  - Unlock: native `bit_count(phash_a # phash_b)` for O(log N) phash dedup
  - Unlock: concurrent writers (if collector and API split into separate processes)
- [ ] Split collector into a separate worker process / container
- [ ] Move `media/` to S3-compatible object storage
- [ ] Add an in-memory phash cache (interim solution before PostgreSQL)
- [ ] Containerise with Docker + docker-compose

---

## 6. Test Coverage Map

| Module | Unit | Integration | E2E |
|--------|------|-------------|-----|
| `config.py` | ✅ 12 tests | — | — |
| `models.py` / `repository.py` | ✅ 13 tests | — | — |
| `filters.py` | ✅ 15 tests | — | — |
| `dedup.py` | ✅ 12 tests | — | — |
| `storage.py` | ✅ 10 tests | — | — |
| `collector.py` | — | ✅ 8 tests | — |
| `api.py` | — | ✅ 14 tests | — |
| Scheduler wiring | ❌ missing | ❌ missing | — |

**Next gap to close:** Scheduler smoke test (ISSUE-23).

---

## 7. File Ownership & Change Policy

| File | Who may change | Review needed |
|------|---------------|---------------|
| `plan/` docs | Architect | Yes — update this doc first |
| `audit/` docs | Agent 2 (mail) only | Yes — on every audit cycle |
| `app/models.py` | Any engineer | Yes — schema migrations are irreversible |
| `app/api.py` | Any engineer | Yes — public contract |
| `app/collector.py` | Any engineer | No (internal) |
| `app/repository.py` | Any engineer | No (internal) |
| `tests/` | Any engineer | No — just keep green |

---

## 8. Glossary

| Term | Definition |
|------|-----------|
| phash | Perceptual hash — a 64-bit hex string fingerprinting an image's visual content |
| Hamming distance | Number of bits that differ between two phash values; 0 = identical, 64 = completely different |
| Cursor pagination | Using the last returned `id` as the next page's starting point; avoids costly `OFFSET` |
| `CollectionResult` | Dataclass returned by `collect_once()` — counts of new / skipped / failed posts |
| ADR | Architecture Decision Record — a short doc capturing a decision, its context, and its consequences |
