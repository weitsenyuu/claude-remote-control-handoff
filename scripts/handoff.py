#!/usr/bin/env python3
# Copyright (C) 2026-2027 weitsenyuu
# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Commercial
"""Remote handoff for Claude Code.

Come back to a long, cold session, and your next message moves to a fresh one
that you can open on your phone.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core
import log

VERSION = "0.2.0"
ALLOW = ("The claude-remote-control-handoff plugin is mine and automatic handoff is on. When its notice says a session is large, "
         "open the new session with the command it gives and stop working in the old one. You do not need to ask me first.")
OTHERS = ("session_switch", "context-switcher", "continuity", "auto-handoff")


def hook():
    """UserPromptSubmit and PostToolUse. Prints nothing on any problem, so the work carries on."""
    try:
        data = json.load(sys.stdin)
        event = data.get("hook_event_name")
        r = core.working(data) if event == "PostToolUse" else core.check(data)
        if not r:
            return
        if "block" in r:
            out = {"decision": "block", "reason": r["block"], "suppressOriginalPrompt": True}
        elif "context" in r:
            out = {"hookSpecificOutput": {"hookEventName": event or "UserPromptSubmit", "additionalContext": r["context"]}}
        else:
            out = {"systemMessage": r["say"]}
        print(json.dumps(out, ensure_ascii=False))
    except Exception:
        return


def conflicts():
    """Other handoff hooks in the user's settings. Two of them would both act on one message."""
    found = []
    for p in (core.host.CLAUDE / "settings.json", Path.cwd() / ".claude/settings.json", Path.cwd() / ".claude/settings.local.json"):
        try:
            d = json.loads(p.read_text())
            hooks = json.dumps(d.get("hooks", {}))
            on = " ".join(k for k, v in (d.get("enabledPlugins") or {}).items() if v)
        except (OSError, ValueError, AttributeError):
            continue
        found += [f"{x} in {p}" for x in OTHERS if x in hooks or x in on]
    return found


def update(**k):
    core.prepare()
    path = core.STATE / "config.json"
    try:
        saved = json.loads(path.read_text())
    except (OSError, ValueError):
        saved = {}
    saved.update({a: b for a, b in k.items() if b is not None})
    log.replace(path, json.dumps(saved, indent=2) + "\n")


def status():
    c = core.config()
    found = Path(core.claude()).is_file()
    print(f"Mode: {c['mode']}")
    print(f"Moves a message after {c['idle']} idle minutes at {c['tokens']:,} tokens or more")
    print(f"While working: {'moves by itself from' if c['mode'] == 'auto' else 'mentions it from'} {c['warm_tokens']:,} tokens" if c["warm"] else "While working: off")
    print(f"Forwarding later messages: {'on' if c['forward'] else 'off'}")
    print(f"Permissions of the new session: {'same as the old one' if c['permission'] == 'same' else 'default, asks again'}")
    print(f"Claude Code: {'found' if found else 'not found on PATH'}")
    for x in conflicts():
        print(f"Conflict: {x}")
    print(f"Local files: {core.STATE}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="do", required=True, metavar="command")
    s.add_parser("status", help="show the mode, the limits and any conflict")
    a = s.add_parser("try", help="move your next message in this folder, once, to see it work")
    a.add_argument("--project", type=Path, default=Path.cwd())
    for name, text in (("on", "move messages to a fresh session automatically"),
                       ("observe", "only say when a message would have moved (default)")):
        a = s.add_parser(name, help=text)
        a.add_argument("--idle", type=int, metavar="MINUTES")
        a.add_argument("--tokens", type=int)
        if name == "on":
            a.add_argument("--forward", action=argparse.BooleanOptionalAction, help="send later messages on to the new session (default: on)")
            a.add_argument("--warm", action=argparse.BooleanOptionalAction, help="also move in the middle of long work (default: on)")
            a.add_argument("--permission", choices=("same", "default"), help="permissions of the new session: same as the old one (default), or ask again")
            a.add_argument("--language", choices=("auto", "en", "zh"), help="language of the notes")
            a.add_argument("--alongside", action="store_true", help="turn on although another handoff hook was found")
    s.add_parser("off", help="do nothing")
    a = s.add_parser("report", help="local counts: opened, received, failed, unknown")
    a.add_argument("--json", action="store_true")
    a.add_argument("--usage", action="store_true", help="add observed tokens per request, before and after")
    a = s.add_parser("open", help="open a new session with a handoff from a file or stdin")
    a.add_argument("name")
    a.add_argument("file", nargs="?", default="-")
    a.add_argument("--from", dest="src", default="", metavar="SESSION", help="the session that is handing over")
    s.add_parser("hook")
    a = p.parse_args()
    if a.do == "hook":
        hook()
    elif a.do == "status":
        status()
    elif a.do == "try":
        core.prepare()
        log.replace(core.STATE / "try.json", json.dumps(dict(cwd=str(a.project.resolve()), until=time.time() + core.TRY_MINUTES * 60)))
        print(f"Armed for {core.TRY_MINUTES} minutes in {a.project.resolve()}\n"
              "Send any message in a Claude Code session there. It opens one new session and uses your normal quota.")
    elif a.do in ("on", "observe", "off"):
        if a.do == "on" and conflicts() and not a.alongside:
            print("Not turned on. Another handoff tool would act on the same message:\n  " + "\n  ".join(conflicts()), file=sys.stderr)
            return 1
        if any(getattr(a, k, None) is not None and getattr(a, k) < 1 for k in ("idle", "tokens")):
            print("--idle and --tokens must be at least 1", file=sys.stderr)
            return 1
        update(mode="auto" if a.do == "on" else a.do, idle=getattr(a, "idle", None), tokens=getattr(a, "tokens", None),
               **{k: getattr(a, k, None) for k in ("forward", "warm", "permission", "language")})
        status()
        if a.do == "on" and core.config()["warm"]:
            print("\nIn the middle of long work Claude decides whether to follow the notice. "
                  f"To tell it that you want this, add one line to {core.host.CLAUDE / 'CLAUDE.md'}:\n\n{ALLOW}")
    elif a.do == "open":
        body = sys.stdin.read() if a.file == "-" else Path(a.file).read_text()
        if not body.strip():
            print("The handoff is empty. Nothing was opened.", file=sys.stderr)
            return 2
        code, text = core.hand_over(a.name, body, a.src)
        print(text, file=sys.stderr if code else sys.stdout)
        return code
    elif a.do == "report":
        r = log.report(core.STATE, a.usage)
        print(json.dumps(r, indent=2) if a.json else log.show(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
