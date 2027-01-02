# Testing

```sh
python3 -m unittest discover -s tests
claude plugin validate .
```

The tests run the real hook command in a temporary home folder. `tests/fake_claude.py` stands in for `claude`, so no model, network or real session is used.

Covered: moving with the full message, limits, messages that must stay, `try`, two first messages at once, a CLI that exits, a session with no link, an unconfirmed message, forwarding in order, pictures and files, a permission mode that stays the same, moving in the middle of work, picking up a saved handoff, Chinese and English notes, conflicts, reading only its own handoff without asking, and a log without text or IDs.

## Version 0.2.0 with real sessions

2 January 2027, macOS, Claude Code 2.1.358, in a test folder. Limits were lowered to 1 idle minute and 1,000 tokens.

| Check | Model | Result |
|---|---|---|
| An idle session moves by itself | Haiku | 2 of 2, connected in 2.0 seconds on average |
| The handoff arrives, and the new session knows a code word from the old one | Haiku | 2 of 2 |
| A later message to the old session is forwarded | Haiku | 2 of 2 received |
| Moves in the middle of a six-step job | Haiku | 0 of 3. It finished the job in the old session each time and said so. In the third run the line for `CLAUDE.md` was in place |
| The same, with the line for `CLAUDE.md` | Sonnet | 1 of 1. It moved after the first step. The new session did the other five and did not repeat the first |

The notice comes from a hook, and a model can treat it as advice. Small models seem to do so more often, but these are too few runs to be sure.

## The author's own log

The author runs the private copy this plugin comes from. Counts up to 2 January 2027, from its current log format:

| | Count |
|---|---|
| Tried to open a session by itself | 8: 1 after idle time, 7 during long work |
| Opened and received the handoff | 5 |
| No session appeared | 3 |
| Average time to connect | 1.7 seconds |
| Notices during long work | 41, and 16 sessions moved after one |

An older log format has more entries, but it can't tell these cases apart, so they are left out.

## Version 0.1 with real sessions

1 January 2027, macOS, Claude Code 2.1.358, Haiku, in a test folder.

| Check | Result |
|---|---|
| `try` | 2 of 2 moved, one before and one after the fixes below |
| `on`, limits lowered to 1 idle minute and 1,000 tokens | 1 of 1 moved by itself |
| `on --forward` | 1 later message forwarded and found in the new session |
| The new session knows the old one | All three answered with a code word given only in the old session |
| Opens on a phone | Yes, opened by the author |

An earlier first try did not move. The test script had typed before the old session had written any history, so there was nothing to hand off.

These runs found two problems, both fixed in 0.1.1:

- The new session asked for approval to read its own handoff file, and waited about 12 seconds until someone tapped it on the phone. That one file is now allowed in advance. In the next run it was read in 0.1 seconds with no question.
- Claude Code's first question about Chrome could wait in a terminal nobody sees. New sessions now start with `--no-chrome`, so they cannot use Claude in Chrome.

## Real use of the original

This plugin is a rewrite of a script the author uses on a Mac. That original has:

- moved a session with an attached picture to a new one, which answered about the picture (26 December 2026; the idle hour was simulated)
- moved a working session by itself after 276 idle minutes, then forwarded three later messages (28 December 2026). Its log at the time did not confirm each forwarded message
- failed to open a new session in three other attempts

## Where the token numbers come from

The cold returns were counted on 1 January 2027 from the `usage` fields in one Mac's local session files, over the 30 days before. "Not read from cache" is `input_tokens` plus `cache_creation_input_tokens`. A return is a request at least 60 minutes after the previous one, when that one was 150,000 tokens or more. Subagents are left out.

The table of five moves was counted on 2 January 2027 with `report --usage`: the average of up to eight requests right before and right after each move. "New" is `input_tokens` plus `cache_creation_input_tokens`.

First four requests of the session moved on 28 December: 31,863, 9,632, 5,110 and 12,123 tokens not read from cache.

## Still to check

- [x] `try` on macOS: the link opens on a phone, and the new session has the message
- [x] `--forward` with a real session (one message)
- [x] A move in the middle of long work
- [ ] A real move with `on` after a full idle hour. The original has done it, after 276 minutes
- [ ] Linux with a real session. Only the automated tests have run there
- [ ] Observed tokens before and after on enough real handoffs

## Website

Run `node tests/site.cjs` with Playwright and its Chromium and WebKit engines installed. It opens every page of the site in both languages at 12 sizes, including the height Safari leaves on an iPhone, and checks that nothing overlaps, leaves the screen or moves by itself. It also covers the controls, copying, rotation and a slow stylesheet. Pass a URL to check a published copy. A physical iPhone is not part of this test.
