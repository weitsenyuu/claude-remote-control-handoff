#!/usr/bin/env python3
# Copyright (C) 2026-2027 weitsenyuu
# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Commercial
"""Stands in for the claude command. FAKE_MODE: ok, exit, nosession, nobridge, mute."""
import json, os, re, select, sys, time, tty
from datetime import datetime, timezone
from pathlib import Path

mode, a = os.environ.get("FAKE_MODE", "ok"), sys.argv
home = Path.home() / ".claude"
with open(Path.home() / "launches", "a") as f:
    f.write(json.dumps(a[1:]) + "\n")
if mode == "exit":
    sys.exit(1)
if mode == "nosession":
    time.sleep(30); sys.exit()
sid, ask = a[a.index("--session-id") + 1], a[-1]
tty.setraw(0)
d = dict(sessionId=sid, name=a[a.index("-n") + 1], status="idle", version="fake", statusUpdatedAt=time.time() * 1000)
if mode != "nobridge":
    d["bridgeSessionId"] = "session_fake"
log = home / "projects/new" / (sid + ".jsonl")
log.parent.mkdir(parents=True, exist_ok=True)

def said(s):
    if mode == "mute":
        return
    with open(log, "a") as f:
        f.write(json.dumps(dict(type="user", timestamp=datetime.now(timezone.utc).isoformat(), message=dict(content=s))) + "\n")

said(ask)
(home / "sessions").mkdir(exist_ok=True)
tmp = home / "sessions" / f"{os.getpid()}.tmp"
tmp.write_text(json.dumps(d)); tmp.rename(tmp.with_suffix(".json"))
buf, end = b"", time.time() + 60
while time.time() < end and not (Path.home() / "quit").exists():
    if select.select([0], [], [], 0.2)[0]:
        buf += os.read(0, 65536)
        for m in re.findall(rb"\x1b\[200~(.*?)\x1b\[201~\r", buf, re.S):
            if m.startswith(b"/rename "):
                d["name"] = m.decode()[8:]
                tmp.write_text(json.dumps(d)); tmp.rename(tmp.with_suffix(".json"))
            else:
                said(m.decode())
            buf = b""
