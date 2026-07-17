# Project Agent Rules

## 🔒 Private Skills — Agent 2 (Mail) Only

The skills `senior-backend` and `senior-architect` (installed from `alirezarezvani/claude-skills`) are stored in:

```
.agents/private-skills/agent-2-mail/
```

**Rule**: No agent other than **Agent 2 (mail)** is permitted to load, invoke, or reference the `senior-backend` or `senior-architect` skills. These are NOT available in the shared `.agents/skills/` directory by design.

If you are not Agent 2 (mail), do not attempt to read or use those skill files.
