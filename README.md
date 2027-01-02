# claude-remote-control-handoff

**Gone an hour? Your next message carries on in a fresh Claude Code session you can open on your phone.**

[**See how it works**](https://weitsenyuu.github.io/claude-remote-control-handoff/?lang=en) · [繁體中文](README.zh-TW.md)

[![An ember cools over two hours away. Then one message wakes the work: it is held in the old session, moves to a new one with a few excerpts, and counts as received once it is found there.](docs/demo.gif)](https://weitsenyuu.github.io/claude-remote-control-handoff/?lang=en)

You leave a long Claude Code session. Two hours later you type one line from your phone. That line may make Claude read the whole old session again.

With this plugin, the line is held before the old session starts on it. A new Remote Control session opens with a short handoff and your exact message, and you get the link.

## Install

```sh
claude plugin install remote-control-handoff --marketplace weitsenyuu/claude-remote-control-handoff
```

Start a new Claude Code session, then try it once. No need to wait an hour:

```
/remote-control-handoff:handoff try
```

Send any message. It moves to a new session, and the old one shows the link. If you like it, turn it on:

```
/remote-control-handoff:handoff on
```

Until you do, it only tells you when a message would have moved.

Needs macOS or Linux, Python 3.9 or later, Claude Code signed in to a claude.ai account with [Remote Control](https://code.claude.com/docs/en/remote-control), and a folder you have already trusted.

Everything the author's own daily copy does is in here. Only names, paths and links to other private tools were removed.

## When it moves

**You come back.** Both must be true:

- 60 minutes since Claude's last reply
- The last request was 150,000 tokens or more

Change them with `on --idle 90 --tokens 200000`.

**Long work, no break.** From 170,000 tokens, or 250,000 in a session with few requests, Claude gets a notice. It finishes the small step in hand, writes the handoff itself, opens the new session and stops in the old one. Claude decides whether to follow the notice. `on` prints one line you can add to your `CLAUDE.md` to tell it that you want this. Turn it off with `on --no-warm`.

To stay in the old session, start your message with `stay here` or `留在這裡`. Commands and sessions run by a script never move. A message stays if one of its attachments can't be found.

## What goes along

A script quotes your first request, recent requests, Claude's own compact summary if there is one, and the last reply. Your new message goes in full, with its pictures and files. No model is asked to write a summary. The new session can search the old transcript for a missing detail.

**The new session keeps the permission mode of the old one.** If the old one could edit files without asking, so can the new one. Use `on --permission default` to have it ask again. It also keeps the model and effort. It starts without Claude in Chrome.

Write in the old session again and the message is passed on, in order, with a receipt for each. The old session's title shows where the work went. Notes are in English or Chinese, whichever you write in.

## What happened in real use

**Coming back to a cold session is expensive.** On the author's Mac, over 30 days, there were 38 returns to a session of 150,000 tokens or more after at least an hour away. In 30 of them, Claude processed at least 80% of the session again instead of reading it from cache. Across all 38, the median was 225,739 tokens not read from cache, for one message.

**After a move, each request reads much less.** Five moves during the author's own work, eight requests before and after each. Average tokens per request:

| Before: from cache | Before: new | After: from cache | After: new |
|---|---|---|---|
| 204,832 | 2,121 | 66,275 | 9,131 |
| 223,236 | 6,707 | 88,408 | 15,611 |
| 275,072 | 1,923 | 96,788 | 21,798 |
| 260,414 | 3,227 | 94,043 | 19,030 |
| 252,899 | 2,942 | 63,856 | 7,851 |

On average 247,000 in total before, 97,000 after. New tokens went up, because the new session has to build its own context. The new session also grows again as you work. These are counts from local session files, not a bill or a share of your plan's limit.

**It does not always work.** In the author's log up to 2 January 2027:

| | Count |
|---|---|
| Tried to open a new session by itself | 8 |
| Opened | 5, in 1.7 seconds on average |
| Did not open | 3 |
| Notices during long work | 41 |
| Sessions that moved after one | 16 |

When no session opens, your message carries on in the old one, or is saved if the result is unclear.

**This version** was run with real sessions on 1 and 2 January 2027. With lowered limits, all three idle sessions moved by themselves and all later messages arrived. In the middle of long work, Sonnet moved and the new session finished the job. Haiku was given the notice three times and stayed each time. [Details](TESTING.md)

## If something goes wrong

| What happened | What you see |
|---|---|
| Claude Code did not start | Your message carries on in the old session |
| A session started but did not confirm | It asks you to check your session list. Your message is saved, and nothing is sent again |
| You write in the old session again | You get the link to the new one, and the message is saved |

"Received" means your message was found in the new session's own transcript. It does not mean the work is done.

Later messages are pasted into the new session through a local terminal. Turn that off with `on --no-forward`, and they are saved instead.

If a move has no clear result, open a new session and say `continue`. It picks up the saved handoff.

In a terminal, Claude Code puts a held message back in the input box. Clear it before you type the next one. The phone app does not do this.

## Commands

| Command | What it does |
|---|---|
| `try` | Moves your next message in this folder, once |
| `on` / `observe` / `off` | Moves by itself / only tells you / does nothing |
| `open NAME` | Opens a new session with a handoff you write yourself, from a file or stdin |
| `status` | Shows the mode, the limits and any conflict |
| `report` | Counts opened, received, failed and unknown |
| `report --usage` | Adds observed tokens per request, before and after |

Turn off any other tool that moves sessions first, or both may act on the same message. `on` checks your settings for a few of them.

## What it does not promise

- **A fixed saving.** It depends on how long your session is and whether its cache has expired. If the cache is still warm, moving can cost more than staying. Use `report --usage` to see your own numbers.
- **Every detail.** The handoff is quotes, not the whole session.
- **A stable link to Claude Code.** It reads local session files that a Claude Code update can change. If that happens, your message carries on or is saved.

Handoff files and counts stay on your computer in `~/.local/state/claude-remote-control-handoff`. See [privacy](docs/privacy.md) and [testing](TESTING.md).

## Also for Codex

[codex-context-switcher](https://github.com/weitsenyuu/codex-context-switcher) does the same job for Codex. The two are separate programs and do not share settings.

| | Claude Code | Codex |
|---|---|---|
| Moves by default when | 60 idle minutes and 150,000 tokens, or 170,000 tokens during long work | 80% of the window is used, or 60 idle minutes and 100,000 tokens |
| During long work | Claude moves by itself | A reminder. The next message moves |
| Permissions in the new one | Same as the old one | Same as the old one |
| Pictures from the phone | Go along | Go along if they can be verified |
| Later messages to the old one | Forwarded | Forwarded |
| Turned on for | All sessions | All threads, or one |

## Similar tools

- [claude-auto-handoff](https://github.com/alexknowshtml/claude-auto-handoff) hands off when the context is nearly full.
- [auto-handoff](https://github.com/obie/auto-handoff) writes a handoff before the cache goes cold.
- [cache-tax](https://github.com/karanb192/cache-tax) shows what a cold session costs.

This one is for the moment you come back, often on a phone.

## Uninstall

```sh
claude plugin uninstall remote-control-handoff
```

## License

[AGPL-3.0](LICENSE), or a [commercial license](COMMERCIAL-LICENSE.md) if the AGPL does not fit. Copyright (C) 2026-2027 weitsenyuu. A personal project, not affiliated with Anthropic.
