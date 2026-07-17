# 🔒 PRIVATE SKILLS — ONLY AGENT 2 (MAIL)

> [!CAUTION]
> **These skills are EXCLUSIVELY reserved for Agent 2 (mail).**
> No other agent should load, use, or reference the skills in this directory.

## Access Policy

| Property        | Value                    |
|-----------------|--------------------------|
| **Owner**       | Agent 2 (mail)           |
| **Access**      | Restricted — private     |
| **Other agents**| ❌ NOT ALLOWED            |

## Skills in This Folder

| Skill              | Source                                      | Purpose                                                     |
|--------------------|---------------------------------------------|-------------------------------------------------------------|
| `senior-backend`   | alirezarezvani/claude-skills                | REST API design, DB optimization, microservices, auth, code review |
| `senior-architect` | alirezarezvani/claude-skills                | System design, architectural patterns, TCO analysis, dependency analysis |

## Why Isolated?

These skills are placed in `.agents/private-skills/agent-2-mail/` (not in the shared `.agents/skills/` directory) so that:

1. **Only Agent 2 (mail)** can pick them up via the `skills.json` registration.
2. Other project agents do not automatically discover or load them.
3. There is a clear audit trail of who owns these capabilities.

## Rules

- **DO NOT** move or symlink these skill files to `.agents/skills/` or any global skills root.
- **DO NOT** reference these skill names in shared `AGENTS.md` files.
- Only Agent 2 (mail) should invoke `senior-backend` or `senior-architect` skill triggers.
