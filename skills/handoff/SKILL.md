---
name: handoff
description: Turn automatic handoff to a fresh Claude Code Remote Control session on or off, try it once, or read its local report. Use when the user mentions remote handoff, moving a long or cold session to a new one, or a handoff that did not arrive.
---

# Remote handoff

The hook does the work by itself. This skill only runs its command:

```sh
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handoff.py" <command>
```

| The user wants | Command |
|---|---|
| to see it work now | `try`, then ask them to send any message in this session |
| it to work by itself | `on` |
| only a note, no new sessions | `observe` |
| to stop it | `off` |
| to know the mode or a conflict | `status` |
| other limits | `on --idle 90 --tokens 200000` |
| no moves in the middle of work | `on --no-warm` |
| the new session to ask for permission again | `on --permission default` |
| a new session with a handoff you write now | `open NAME --from "$CLAUDE_CODE_SESSION_ID"`, with the handoff on stdin |
| the counts | `report`, or `report --usage` |

- Run `on` or `try` only when the user asked for it: both open a new session that uses their normal quota.
- If `on` reports a conflict, show it. Don't add `--alongside` or edit their settings unless they ask.
- Before you turn it on, say that the new session keeps the permission mode of the old one.
- `on` prints a line for the user's `CLAUDE.md`. Show it. Add it only if they ask.
- If a handoff has no clear result, look at the session list first. Never send the message again on your own.
- Don't promise a fixed saving. It depends on session size and whether the cache has expired. `report --usage` counts observed tokens, not billing.
