# Copyright (C) 2026-2027 weitsenyuu
# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Commercial
"""Local event log and report.

Rows hold aliases, numbers and fixed codes. Never message text, URLs, paths or
session IDs. Files are 0600 and stay on this machine. Details are kept for 90
days, then folded into daily counts in daily.json.
"""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import time
import uuid

KEEP, KEEP_DAILY = 90, 730
PROJECTS = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
SAFE = re.compile(r"[A-Za-z0-9_.:/-]{1,80}")


def replace(path, body):
    """Write a private file atomically."""
    tmp = path.with_name("." + uuid.uuid4().hex + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(body.encode() if isinstance(body, str) else body)
    os.replace(tmp, path)


@lru_cache(None)
def key(state):
    p = state / "alias.key"
    if not p.exists():
        tmp = state / ("." + uuid.uuid4().hex + ".tmp")
        replace(tmp, os.urandom(32))
        try:
            os.link(tmp, p)
        except FileExistsError:
            pass
        tmp.unlink()
    return p.read_bytes()


def alias(state, sid):
    """The same session always gets the same alias; useless without the local key."""
    return "s-" + hmac.new(key(state), sid.encode(), hashlib.sha256).hexdigest()[:10]


@contextmanager
def guard(state):
    fd = os.open(state / "events.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        for _ in range(50):
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                yield True
                return
            except BlockingIOError:
                time.sleep(0.02)
        yield False
    finally:
        os.close(fd)


def write(state, ev, eid="", src="", dst="", **k):
    """Append one event and return its ID. A failed write never affects a handoff."""
    eid = eid or uuid.uuid4().hex[:12]
    try:
        row = dict(at=datetime.now(timezone.utc).isoformat(timespec="milliseconds"), id=eid, ev=ev)
        if src:
            row["src"] = alias(state, src)
        if dst:
            row["dst"] = alias(state, dst)
        for a, b in k.items():
            if isinstance(b, (int, float)) or isinstance(b, str) and SAFE.fullmatch(b):
                row[a] = b
        with guard(state) as alone:
            if not alone:
                return eid
            fd = os.open(state / "events.jsonl", os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                n = os.fstat(fd).st_size
                cut = n and os.pread(fd, 1, n - 1) != b"\n"  # an earlier write was interrupted
                os.write(fd, (b"\n" if cut else b"") + json.dumps(row).encode() + b"\n")
            finally:
                os.close(fd)
            if time.time() - mtime(state / "daily.json") > 86400:
                compact(state)
    except Exception:
        pass
    return eid


def mtime(p):
    try:
        return p.stat().st_mtime
    except OSError:
        return 0


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def day(at):
    return when(at).astimezone().date().isoformat()


def parse(raw):
    try:
        d = json.loads(raw)
        day(d["at"])
        return d if d["ev"] and d["id"] else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def load(state):
    try:
        return [d for d in map(parse, (state / "events.jsonl").read_bytes().splitlines()) if d]
    except OSError:
        return []


def groups(rows):
    out = {}
    for d in rows:
        out.setdefault(d["id"], []).append(d)
    return out


def tally(g, now=None):
    """Turn all rows of one event into counts. No result means no result; never guess."""
    c, by = Counter(), {d["ev"]: d for d in g}
    first = g[0]
    if "launch_try" in by:
        c["launch.try"] = c["launch.why." + by["launch_try"].get("why", "other")] = 1
        if "launch_ok" in by:
            c["launch.ok"] = 1
            c["launch.ms_sum"] = by["launch_ok"].get("ms", 0)
            c["initial.received" if "initial_received" in by else "initial.unknown"] = 1
        elif "launch_failed" in by:
            c["launch.failed"] = c["launch.err." + by["launch_failed"].get("err", "other")] = 1
        elif "launch_unknown" in by:
            c["launch.unknown"] = c["launch.err." + by["launch_unknown"].get("err", "other")] = 1
        elif now and (now - when(first["at"])).total_seconds() < 60:
            c["launch.pending"] = 1
        else:
            c["launch.unknown"] = 1
    elif "fwd_queued" in by:
        w = "rename." if by["fwd_queued"].get("what") == "rename" else "forward."
        c[w + "queued"] = 1
        if "fwd_written" in by:
            c[w + "written"] = 1
        end = next((x for x in ("received", "unknown", "failed") if "fwd_" + x in by), "pending" if now else "unknown")
        c[w + end] = 1
        if end in ("unknown", "failed"):
            c[w + "err." + by.get("fwd_" + end, {}).get("err", "no_result")] = 1
    elif "trigger" in by:
        c["trigger." + by["trigger"].get("why", "other")] = 1
    else:
        c[first["ev"]] = 1
    return c


def daily(state):
    try:
        d = json.loads((state / "daily.json").read_text())
        return dict(through=d["through"], days=d["days"], older=d.get("older", {}))
    except (OSError, ValueError, KeyError):
        return dict(through="", days={}, older={})


def compact(state, today=None):
    """Fold expired rows into daily counts.

    Counts are written before rows are removed, and `through` stops a crash in
    between from counting anything twice. Call with guard() held.
    """
    today = today or datetime.now().astimezone().date()
    p = state / "daily.json"
    if p.exists():
        json.loads(p.read_text())  # stop here if the file is damaged; never replace it with an empty one
    old = daily(state)
    limit = max((today - timedelta(days=KEEP)).isoformat(), old["through"])
    try:
        lines = (state / "events.jsonl").read_bytes().splitlines()
    except OSError:
        lines = []
    g = groups(filter(None, map(parse, lines)))
    gone = {i for i, x in g.items() if day(x[0]["at"]) <= limit}
    for i in gone:
        d = day(g[i][0]["at"])
        if d > old["through"]:
            old["days"][d] = dict(Counter(old["days"].get(d, {})) + tally(g[i]))
    edge = (today - timedelta(days=KEEP_DAILY)).isoformat()
    for d in [x for x in old["days"] if x < edge]:
        old["older"] = dict(Counter(old["older"]) + Counter(old["days"].pop(d)))
    replace(p, json.dumps(dict(through=limit, days=old["days"], older=old["older"])))
    if gone:
        replace(state / "events.jsonl", b"".join(x + b"\n" for x in lines if (parse(x) or {}).get("id") not in gone))


def requests(path):
    """(time, new input, cache read, output, model) for each model request in a transcript."""
    seen = {}
    with open(path, "rb") as f:
        for raw in f:
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("isSidechain") or d.get("type") != "assistant":
                continue
            m = d.get("message") or {}
            u = m.get("usage")
            if u and d.get("timestamp"):
                n = lambda *k: sum(u.get(x) or 0 for x in k)
                seen[m.get("id") or d.get("uuid")] = (
                    when(d["timestamp"]), n("input_tokens", "cache_creation_input_tokens"),
                    n("cache_read_input_tokens"), n("output_tokens"), m.get("model") or "")
    return [x for x in seen.values() if sum(x[1:4])]


def usage(state, n=8):
    """Observed tokens per request, n requests before and after each handoff.

    Only pairs with the same known model and n requests on both sides count.
    This is not a bill, and not proof that quota was saved.
    """
    pairs = [(d.get("src"), d.get("dst"), when(d["at"])) for d in load(state) if d["ev"] == "launch_ok"]
    want, found = {x for p in pairs for x in p[:2] if x}, {}
    if want and (state / "alias.key").is_file():
        for p in [*PROJECTS.glob("*/*.jsonl"), *PROJECTS.glob("*/*/remote-control/*.jsonl")]:
            a = alias(state, p.stem)
            if a in want and (a not in found or p.stat().st_size > found[a].stat().st_size):
                found[a] = p
    good = []
    for a, b, at in pairs:
        if a in found and b in found:
            before = [x for x in requests(found[a]) if x[0] <= at][-n:]
            after = [x for x in requests(found[b]) if x[0] >= at][:n]
            models = {x[4] for x in before + after}
            if len(before) == len(after) == n and len(models) == 1 and "" not in models:
                good.append((before, after))
    mean = lambda side: {k: round(sum(x[i] for g in good for x in g[side]) / (len(good) * n))
                         for i, k in ((1, "new_input"), (2, "cache_read"), (3, "output"))} if good else None
    return dict(handoffs=len(pairs), comparable=len(good), before=mean(0), after=mean(1))


def report(state, with_usage=False):
    """Read-only counts for today, the last 7 days and all time. No aliases or timestamps."""
    now = datetime.now(timezone.utc)
    today = now.astimezone().date()
    old = daily(state)
    span = {"today": today.isoformat(), "last7": (today - timedelta(days=6)).isoformat(), "all": ""}
    out = {k: Counter() for k in span}
    for g in groups(load(state)).values():
        d = day(g[0]["at"])
        if d <= old["through"]:
            continue
        c = tally(g, now)
        for k, s in span.items():
            if d >= s:
                out[k] += c
    for c in [*old["days"].values(), old["older"]]:
        out["all"] += Counter(c)
    r = dict(schema=1, periods={k: dict(sorted(v.items())) for k, v in out.items()})
    if with_usage:
        r["observed_tokens"] = usage(state)
    return r


ROWS = (("New sessions tried", "launch.try"), ("  connected", "launch.ok"), ("  handoff received", "initial.received"),
        ("  failed", "launch.failed"), ("  unknown", "launch.unknown"),
        ("  why: cold", "launch.why.cold"), ("  why: while working", "launch.why.warm"), ("  why: by hand", "launch.why.manual"),
        ("  why: try", "launch.why.try"),
        ("Messages forwarded", "forward.queued"), ("  received", "forward.received"), ("  failed", "forward.failed"),
        ("  unknown", "forward.unknown"), ("  waiting", "forward.pending"),
        ("Reminders while working", "trigger.warm"),
        ("Stayed in the old session", "stay"), ("Picked up with \"continue\"", "takeover"))


def show(r):
    p = r["periods"]
    out = [f"{'':28}{'today':>8}{'7 days':>8}{'all':>8}"]
    out += [f"{n:28}" + "".join(f"{p[c].get(k, 0):>8}" for c in ("today", "last7", "all")) for n, k in ROWS]
    if p["all"].get("launch.ok"):
        out.append(f"Average time to connect: {p['all'].get('launch.ms_sum', 0) / p['all']['launch.ok'] / 1000:.1f} s")
    why = {k.split(".err.")[1]: v for k, v in p["all"].items() if ".err." in k}
    if why:
        out.append("Reasons for failed or unknown: " + ", ".join(f"{a} {b}" for a, b in sorted(why.items())))
    u = r.get("observed_tokens")
    if u:
        out.append(f"Observed tokens per request: {u['comparable']} of {u['handoffs']} handoffs comparable")
        if u["before"]:
            out += [f"  {k}: {u['before'][k]:,} before, {u['after'][k]:,} after" for k in u["before"]]
        out.append("  Not a bill, and not proof of saved quota.")
    return "\n".join(out)
