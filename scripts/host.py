# Copyright (C) 2026-2027 weitsenyuu
# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Commercial
"""Keep a terminal open for the new session so a phone can keep using it.

Started by core.launch(); don't run it by hand. The argument is a JSON job with
argv, cwd and sid. After 24 quiet hours the session closes and frees its memory.

Unless forwarding is off, later messages wait in <sid>.queue/, one file each, and are
pasted only while the new session is idle. The suffix is the state: .msg waiting,
.claimed being written, .failed certainly not sent, .unknown no proof either way.
A message is never written twice. <sid>.host stays locked while the terminal lives.
"""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import signal
import struct
import sys
import termios
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import log

STATE = Path.home() / ".local/state/claude-remote-control-handoff"
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
SESSIONS, PROJECTS = CLAUDE / "sessions", CLAUDE / "projects"
IDLE_CLOSE = 24 * 3600
RECEIPT, TYPING = 45, 20  # seconds to wait for proof, and to finish writing


def info(sid):
    """What Claude Code itself reports about a running session."""
    for p in SESSIONS.glob("*.json"):
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if d.get("sessionId") == sid:
            return d
    return {}


@contextmanager
def locked(state):
    """Short lock around queue renames and small writes."""
    fd = os.open(state, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def host_state(state, sid):
    """none: no terminal of ours. up: still open. down: closed, or takes nothing more."""
    try:
        fd = os.open(state / (sid + ".host"), os.O_RDONLY)
    except OSError:
        return "none"
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return "down"
    except BlockingIOError:
        return "up"
    finally:
        os.close(fd)


def enqueue(state, sid, text, src="", parent="", what="user", name=""):
    """Queue a message and return its event ID, or None if the terminal is gone."""
    with locked(state):
        if host_state(state, sid) != "up":
            return
        box = state / (sid + ".queue")
        box.mkdir(mode=0o700, exist_ok=True)
        eid = uuid.uuid4().hex[:12]
        last = max((int(p.name.split("-")[0]) for p in box.iterdir() if p.name[0].isdigit()), default=0)
        n = max(time.time_ns(), last + 1)
        log.replace(box / f"{n:020d}-{eid}.msg", json.dumps(dict(id=eid, text=text, what=what, name=name)))
        log.write(state, "fwd_queued", eid, src=src, dst=sid, parent=parent, what=what)
    return eid


def claim(state, sid):
    """Take the oldest message. Renamed before writing, so a crash can't send it twice."""
    with locked(state):
        for p in sorted((state / (sid + ".queue")).glob("*.msg")):
            os.utime(p)  # when writing began, to rule out an older message with the same text
            return p.rename(p.with_suffix(".claimed"))


def flat(s):
    return s.replace("\r\n", "\n").strip()


def receipt(sid, p, item):
    """Proof that Claude Code took the message: our hook saw it, or its transcript holds it."""
    if item.get("what") == "rename":
        return "name" if info(sid).get("name") == item["name"] else ""
    if p.with_suffix(".ack").exists():
        return "hook"
    since, want = p.stat().st_mtime, flat(item["text"])
    for t in PROJECTS.glob("*/" + sid + ".jsonl"):
        with open(t, "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 3_000_000))
            lines = f.read().splitlines()
        for raw in lines:
            try:
                d = json.loads(raw)
                if log.when(d["timestamp"]).timestamp() < since - 0.001:
                    continue
                if d["type"] == "user" and not d.get("isMeta"):
                    c = d["message"]["content"]
                    got = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c if x.get("type") == "text")
                elif d["type"] == "queue-operation" and d.get("operation") == "enqueue":
                    got = d.get("content") or ""
                else:
                    continue
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if flat(got) == want:
                return "transcript"
    return ""


def ack(state, sid, prompt):
    """Called by the new session's own hook when a forwarded message arrives."""
    for p in (state / (sid + ".queue")).glob("*.claimed"):
        if flat(json.loads(p.read_text())["text"]) == flat(prompt):
            os.close(os.open(p.with_suffix(".ack"), os.O_WRONLY | os.O_CREAT, 0o600))


def done(state, sid, p, item, result, **k):
    log.write(state, "fwd_" + result, item["id"], dst=sid, **k)
    if result == "received":
        p.unlink()
    else:
        p.rename(p.with_suffix("." + result))
    p.with_suffix(".ack").unlink(missing_ok=True)


def settle(state, sid):
    """After the terminal closed: untouched means not sent; half written needs proof."""
    with locked(state):
        if host_state(state, sid) != "down":
            return
        for p in sorted((state / (sid + ".queue")).glob("*")):
            if p.suffix not in (".msg", ".claimed"):
                continue
            item = json.loads(p.read_text())
            if p.suffix == ".msg":
                done(state, sid, p, item, "failed", err="host_closed")
                continue
            via = receipt(sid, p, item)
            if via:
                done(state, sid, p, item, "received", via=via)
            else:
                done(state, sid, p, item, "unknown", err="interrupted")


def tidy(state, days):
    old = lambda p: time.time() - p.stat().st_mtime > days * 86400
    for box in state.glob("*.queue"):
        settle(state, box.stem)
        with locked(state):
            for p in box.iterdir():
                if p.suffix not in (".msg", ".claimed") and old(p):
                    p.unlink()
            if host_state(state, box.stem) != "up" and not any(box.iterdir()):
                box.rmdir()
    for p in state.glob("*.host"):
        if old(p) and host_state(state, p.stem) == "down":
            p.unlink()


def push(fd, data):
    """Write to the terminal while draining its output, so neither side blocks. Returns bytes written."""
    n, end = 0, time.time() + TYPING
    try:
        while n < len(data) and time.time() < end:
            r, w, _ = select.select([fd], [fd], [], 1)
            if r and not os.read(fd, 65536):
                break
            if w:
                try:
                    n += os.write(fd, data[n:n + 1024])
                except BlockingIOError:
                    time.sleep(0.02)
    except OSError:
        pass
    return n


def enter(fd, text, command=False):
    """Paste and press Enter. Returns None when fully written, else (result, reason)."""
    if any(ord(c) < 32 and c not in "\n\r\t" for c in text) or not command and text.lstrip().startswith(("/", "!")):
        return "failed", "unsafe_input"
    data = b"\x1b[200~" + text.encode() + b"\x1b[201~"
    n = push(fd, data)
    if n < len(data):
        return ("unknown", "partial_write") if n else ("failed", "pty_write")
    time.sleep(0.5)
    return None if push(fd, b"\r") else ("unknown", "enter_failed")


def main():
    job = Path(sys.argv[1])
    d = json.loads(job.read_text())
    job.unlink()
    if os.fork():
        os._exit(0)
    os.setsid()
    if os.fork():
        os._exit(0)
    null = os.open(os.devnull, os.O_RDWR)
    for n in (0, 1, 2):
        os.dup2(null, n)
    sid = d["sid"]
    tmp = STATE / ("." + uuid.uuid4().hex + ".tmp")
    hold = os.open(tmp, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    fcntl.flock(hold, fcntl.LOCK_EX)
    os.rename(tmp, STATE / (sid + ".host"))
    pid, fd = pty.fork()
    if pid == 0:
        try:
            start(d)
        finally:
            os._exit(127)  # a failed start must never fall through to serve()
    os.set_blocking(fd, False)
    serve(sid, pid, fd, hold)


def start(d):
    fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))
    # Drop the old session's identity so the new one is independent.
    mine = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION", "CLAUDE_CODE_MESSAGING",
            "CLAUDE_ENV_FILE", "CLAUDE_PLUGIN_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(mine)}
    env["TERM"] = "xterm-256color"
    os.chdir(d["cwd"])
    os.execvpe(d["argv"][0], d["argv"], env)


def forward_enabled():
    try:
        return json.loads((STATE / "config.json").read_text()).get("forward", True) is True
    except (OSError, ValueError):
        return False


def serve(sid, pid, fd, hold):
    touched, look, why = time.time(), 0, "cli_exited"
    wait = None  # the message written and still waiting for proof: (file, item, deadline, written at)
    while True:
        if select.select([fd], [], [], 2)[0]:
            try:
                if not os.read(fd, 65536):
                    break
            except BlockingIOError:
                pass
            except OSError:
                break
        if time.time() - look < 2:
            continue
        look = time.time()
        now = info(sid)
        if now.get("status") == "busy":
            touched = look
        touched = max(touched, (now.get("statusUpdatedAt") or 0) / 1000)
        try:
            if wait:
                p, item, end, at = wait
                via = receipt(sid, p, item)
                if via or look > end:
                    wait = None
                    ms = round((time.time() - at) * 1000)
                    if via:
                        done(STATE, sid, p, item, "received", ms=ms, via=via)
                    else:
                        done(STATE, sid, p, item, "unknown", ms=ms, err="no_receipt")
            elif now.get("status") == "idle" and hold is not None and forward_enabled():
                p = claim(STATE, sid)
                if p:
                    touched, item, at = look, json.loads(p.read_text()), time.time()
                    bad = enter(fd, item["text"], item.get("what") == "rename")
                    if bad:
                        done(STATE, sid, p, item, bad[0], err=bad[1])
                        if bad[1] != "unsafe_input":
                            # Half a message may sit in the input box; another paste would
                            # join it. This terminal takes no more forwarded messages.
                            os.close(hold)
                            hold = None
                            settle(STATE, sid)
                    else:
                        log.write(STATE, "fwd_written", item["id"], dst=sid, ms=round((time.time() - at) * 1000))
                        wait = (p, item, time.time() + RECEIPT, time.time())
        except Exception:
            pass  # a forwarding problem must not take the session down; settle() cleans up
        if look - touched > IDLE_CLOSE:
            why = "idle"
            os.kill(pid, signal.SIGTERM)
            break
    if hold is not None:
        os.close(hold)
    try:
        log.write(STATE, "host_closed", dst=sid, why=why)
        settle(STATE, sid)
    except Exception:
        pass
    os.waitpid(pid, 0)


if __name__ == "__main__":
    main()
