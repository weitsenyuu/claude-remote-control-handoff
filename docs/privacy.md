# Privacy

The plugin sends nothing to its author and has no analytics. It opens a normal Claude Code session, so the handoff goes to Anthropic the same way your other messages do.

Files are in `~/.local/state/claude-remote-control-handoff`, readable only by you.

| File | Holds | Kept |
|---|---|---|
| `<session>.md`, `.done` | The handoff: quotes from your session and your message | Removed after 7 days, the next time a handoff is saved |
| `<session>.moved`, `.attempt` | Link to the new session and whether a try was made | Same |
| `<session>.queue/` | Forwarded messages. None with `--no-forward` | Deleted when received, others after 7 days |
| `<session>.warm` | Folder, permission mode and model of a session that got a notice | Same |
| `<session>.host`, `.lock` | Empty files that show which session is open | Same |
| `events.jsonl` | Times, counts, token numbers, fixed codes and aliases. No text, paths, links or session IDs | 90 days, then daily counts for 2 years |
| `alias.key` | Local key that makes the aliases | Until you delete the folder |
| `config.json`, `try.json` | Your settings | Until you change them |

Handoffs hold parts of your conversation. Don't attach them to an issue. `report --json` has only counts.

To remove everything, uninstall the plugin and delete the folder.
