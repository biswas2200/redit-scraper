# audit/

This folder contains living documents produced by the **Agent 2 (mail)** audit cycle.

## Dual-copy convention

Every document in this folder has **two copies**:

| Copy | Location | Purpose |
|------|----------|---------|
| **In-memory artifact** | `~/.gemini/antigravity-cli/brain/<conversation-id>/` | Agent working memory — always the canonical version |
| **Project copy** | `audit/<filename>` (this folder) | Persisted in the repository so the team can review and version-control it |

Both copies must be kept in sync. When the agent updates the in-memory artifact, it must also update the project copy here.

## Files

| File | Description |
|------|-------------|
| [architecture_plan.md](./architecture_plan.md) | Living Architecture Plan v2.0 — synthesises HLD, LLD, roadmap, tech-stack + audit findings. Contains ADRs, known debt tracker, upgrade roadmap, test coverage map, and file ownership policy. |
| [codebase_audit.md](./codebase_audit.md) | Comprehensive audit of all production modules and test suite. Contains the 23-issue registry, severity tiers, and fix recommendations. |
| [security_audit.md](./security_audit.md) | Security audit containing STRIDE/DREAD threat modeling and secret scanning results, with actionable mitigations. |

## Access control

Documents in this folder may only be modified by **Agent 2 (mail)**. See [`.agents/AGENTS.md`](../.agents/AGENTS.md) for the project-wide access rules.
