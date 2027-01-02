# Copyright (C) 2026-2027 weitsenyuu
# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Commercial
"""Full path through the hook with a fake claude. No model, network or real session is used."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/handoff.py"


class Base(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve()
        (self.home / "bin").mkdir()
        shutil.copy(ROOT / "tests/fake_claude.py", self.home / "bin/claude").chmod(0o755)
        self.work = self.home / "work"
        self.work.mkdir()
        self.state = self.home / ".local/state/claude-remote-control-handoff"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        self.env.update(HOME=str(self.home), PATH=f"{self.home / 'bin'}:{self.env['PATH']}")

    def tearDown(self):
        (self.home / "quit").touch()
        time.sleep(0.5)
        shutil.rmtree(self.home, ignore_errors=True)

    def cli(self, *a, code=0):
        r = subprocess.run([sys.executable, "-IB", CLI, *a], env=self.env, cwd=self.work, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, code, r.stderr)
        return r.stdout + r.stderr

    def session(self, idle=120, tokens=200_000, entry="cli", turns=1, sid=None, mode="default"):
        sid = sid or str(uuid.uuid4())
        p = self.home / ".claude/projects/old" / (sid + ".jsonl")
        p.parent.mkdir(parents=True, exist_ok=True)
        at = (datetime.now(timezone.utc) - timedelta(minutes=idle)).isoformat()
        rows = [dict(type="user", entrypoint=entry, timestamp=at, message=dict(content="Build the parser SECRET-A"))]
        rows += [dict(type="assistant", timestamp=at, message=dict(id=f"m{i}", model="claude-test", content=[dict(type="text", text="Parser done, tests next")],
                      usage=dict(input_tokens=tokens))) for i in range(turns)]
        p.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return dict(session_id=sid, transcript_path=str(p), cwd=str(self.work), permission_mode=mode, hook_event_name="UserPromptSubmit")

    def hook(self, data, prompt, **k):
        r = subprocess.run([sys.executable, "-IB", CLI, "hook"], input=json.dumps({**data, "prompt": prompt, **k}), env=self.env,
                           cwd=self.work, capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout else {}

    def launches(self):
        p = self.home / "launches"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def counts(self):
        return json.loads(self.cli("report", "--json"))["periods"]["all"]


class Move(Base):
    def test_default_only_observes(self):
        r = self.hook(self.session(), "go on")
        self.assertIn("would have moved", r["systemMessage"])
        self.assertEqual(self.launches(), [])

    def test_cold_message_moves_with_everything(self):
        self.cli("on")
        d = self.session()
        r = self.hook(d, "now add tests\n- café too")
        self.assertEqual(r["decision"], "block")
        self.assertIn("https://claude.ai/code/session_fake", r["reason"])
        self.assertIn("It has your message", r["reason"])
        argv, = self.launches()
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "default")
        # Only its own handoff may be read without asking, or it would wait for someone to approve that.
        self.assertTrue(argv[-1].startswith("now add tests\n- café too\n\n(This message was moved here"))
        note = self.state / (d["session_id"] + ".done")
        self.assertEqual([x for x in argv if "allowedTools" in x], [f"--allowedTools=Read(/{note})"])
        self.assertIn("--remote-control", argv)
        self.assertIn("--no-chrome", argv)
        note = (self.state / (d["session_id"] + ".done")).read_text()
        for x in ("now add tests\n- café too", "Build the parser SECRET-A", "Parser done, tests next", d["transcript_path"]):
            self.assertIn(x, note)
        self.assertEqual((self.state / (d["session_id"] + ".done")).stat().st_mode & 0o777, 0o600)
        c = self.counts()
        self.assertEqual((c["launch.ok"], c["initial.received"]), (1, 1))

    def test_small_or_recent_carries_on(self):
        self.cli("on")
        self.assertEqual(self.hook(self.session(tokens=9000), "hi"), {})
        self.assertEqual(self.hook(self.session(idle=5, tokens=160_000), "hi"), {})
        self.assertEqual(self.launches(), [])

    def test_things_that_never_move(self):
        self.cli("on")
        for prompt in ("stay here and go on", "/compact", "!ls", "<task-notification>x</task-notification>", ""):
            self.assertEqual(self.hook(self.session(), prompt), {}, prompt)
        self.assertIn("could not be found", self.hook(self.session(), "go", attachments=[{"type": "image", "file_path": "/gone.png"}])["systemMessage"])
        self.assertIn("could not be found", self.hook(self.session(), "go", attachments=[{"type": "image"}])["systemMessage"])
        self.assertEqual(self.hook(self.session(entry="sdk-py"), "go"), {})
        self.assertEqual(self.launches(), [])

    def test_off_and_limits(self):
        self.cli("on", "--idle", "10", "--tokens", "5000")
        self.assertEqual(self.hook(self.session(idle=11, tokens=6000), "go")["decision"], "block")
        self.cli("off")
        self.assertEqual(self.hook(self.session(), "go"), {})
        self.cli("on", "--idle", "0", code=1)

    def test_bad_input_is_ignored(self):
        self.cli("on")
        d = self.session()
        for bad in ({"session_id": "../x"}, {"transcript_path": "/etc/passwd"}, {"session_id": str(uuid.uuid4())}):
            self.assertEqual(self.hook({**d, **bad}, "go"), {})
        r = subprocess.run([sys.executable, "-IB", CLI, "hook"], input="not json", env=self.env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_warm_note_once_per_step(self):
        d = self.session(idle=1, tokens=260_000)
        self.assertIn("about 260,000", self.hook(d, "a")["systemMessage"])
        self.assertEqual(self.hook(d, "b"), {})


class Try(Base):
    def test_moves_once_whatever_the_size(self):
        self.cli("try")
        d = self.session(idle=0, tokens=900)
        self.assertEqual(self.hook(d, "demo")["decision"], "block")
        self.assertEqual(self.hook(self.session(idle=0, tokens=900), "next"), {})
        self.assertEqual(len(self.launches()), 1)

    def test_only_in_that_folder_and_expires(self):
        self.cli("try")
        d = self.session(idle=0, tokens=900)
        self.assertEqual(self.hook({**d, "cwd": str(self.home)}, "x"), {})
        p = self.state / "try.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "until": 1}))
        self.assertEqual(self.hook(d, "x"), {})
        self.assertFalse(p.exists())


class Failure(Base):
    def test_cli_exits_so_message_carries_on(self):
        self.cli("on")
        self.env["FAKE_MODE"] = "exit"
        r = self.hook(self.session(), "go")
        self.assertNotIn("decision", r)
        self.assertIn("continues here", r["systemMessage"])

    def unclear(self, mode):
        self.cli("on")
        self.env["FAKE_MODE"] = mode
        d = self.session()
        self.assertIn("did not confirm", self.hook(d, "first")["reason"])
        self.assertIn("no clear result", self.hook(d, "second")["reason"])
        note = (self.state / (d["session_id"] + ".md")).read_text()
        self.assertLess(note.index("first"), note.index("second"))
        self.assertEqual(len(self.launches()), 1)
        self.assertEqual(self.counts()["launch.unknown"], 1)

    def test_no_session_never_retries(self):
        self.unclear("nosession")

    def test_no_link_never_retries(self):
        self.unclear("nobridge")

    def test_unconfirmed_message_is_said_to_be_unconfirmed(self):
        self.cli("on")
        self.env["FAKE_MODE"] = "mute"
        self.assertIn("not confirmed your message", self.hook(self.session(), "go")["reason"])
        self.assertEqual(self.counts()["initial.unknown"], 1)


class Later(Base):
    def test_saved_when_forwarding_is_off(self):
        self.cli("on", "--no-forward")
        d = self.session()
        self.hook(d, "one")
        r = self.hook(d, "two")
        self.assertIn("was not sent there", r["reason"])
        self.assertIn("two", (self.state / (d["session_id"] + ".md")).read_text())
        self.assertEqual(len(self.launches()), 1)

    def test_forwarded_in_order_once(self):
        self.cli("on")
        d = self.session()
        self.hook(d, "one")
        self.assertIn("Sent to the new session", self.hook(d, "two\nlines")["reason"])
        self.hook(d, "三 three")
        end = time.time() + 30
        while time.time() < end and self.counts().get("forward.received", 0) < 2:
            time.sleep(1)
        self.assertEqual(self.counts()["forward.received"], 2)
        t, = (self.home / ".claude/projects/new").glob("*.jsonl")
        self.assertEqual([json.loads(x)["message"]["content"] for x in t.read_text().splitlines()][1:], ["two\nlines", "三 three"])
        self.assertEqual(len(self.launches()), 1)

    def test_two_first_messages_open_one_session(self):
        self.cli("on")
        d = self.session()
        with ThreadPoolExecutor(2) as pool:
            r = list(pool.map(lambda p: self.hook(d, p), ("left", "right")))
        self.assertEqual([x["decision"] for x in r], ["block", "block"])
        self.assertEqual(len(self.launches()), 1)
        kept = self.launches()[0][-1] + "".join(p.read_text() for p in self.state.rglob("*") if p.is_file() and p.suffix in (".md", ".done", ".msg", ".claimed")) \
            + "".join(p.read_text() for p in (self.home / ".claude/projects/new").glob("*.jsonl"))
        self.assertTrue("left" in kept and "right" in kept)


class Same(Base):
    """What a day of real use needs: pictures, permissions, names, languages and picking up."""

    def test_pictures_travel(self):
        self.cli("on")
        pic, odd = self.work / "shot.png", self.work / "a b(1).png"
        pic.touch(), odd.touch()
        d = self.session()
        self.assertEqual(self.hook(d, "", attachments=[{"file_path": str(pic)}, {"file_path": str(odd)}])["decision"], "block")
        argv, = self.launches()
        self.assertIn(f"(only an attachment)\nAttached file, open it with Read: {pic}\nAttached file, open it with Read: {odd}", argv[-1])
        # A name that could be read as another rule is not allowed in advance. Claude Code asks for it instead.
        allowed, = [x for x in argv if "allowedTools" in x]
        self.assertTrue(allowed.endswith(f",Read(/{pic})"))

    def test_permissions_stay_the_same_unless_told(self):
        self.cli("on")
        for i, (mode, want) in enumerate((("plan", "plan"), ("acceptEdits", "acceptEdits"), ("made-up", "default"))):
            self.hook(self.session(mode=mode), "go")
            argv = self.launches()[i]
            self.assertEqual(argv[argv.index("--permission-mode") + 1], want)
        self.cli("on", "--permission", "default")
        self.hook(self.session(mode="acceptEdits"), "go")
        argv = self.launches()[3]
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "default")
        self.assertIn("plan mode", self.hook(self.session(mode="plan"), "go")["systemMessage"])

    def test_notes_follow_the_language(self):
        self.cli("on")
        r = self.hook(self.session(), "接著寫測試")
        self.assertIn("已換到新對話「接續：", r["reason"])
        self.assertEqual(self.hook(self.session(), "留在這裡 繼續"), {})
        self.cli("on", "--language", "en")
        self.assertIn("Moved to a fresh session", self.hook(self.session(), "接著寫測試")["reason"])

    def test_old_title_says_where_it_went_and_names_count_up(self):
        self.cli("on")
        self.hook(self.session(), "one")
        a, = self.launches()
        sid = a[a.index("--session-id") + 1]
        self.hook(self.session(sid=sid), "next day")
        b = self.launches()[1]
        self.assertEqual(b[b.index("-n") + 1], a[a.index("-n") + 1] + " 2")
        end, names = time.time() + 20, []
        while time.time() < end and not any(n.startswith("Moved to → ") for n in names):
            time.sleep(0.5)
            names = [json.loads(p.read_text())["name"] for p in (self.home / ".claude/sessions").glob("*.json")]
        self.assertIn("Moved to → " + b[b.index("-n") + 1], names)
        end = time.time() + 10
        while time.time() < end and not self.counts().get("rename.received"):
            time.sleep(0.5)
        self.assertEqual(self.counts()["rename.received"], 1)

    def test_continue_picks_up_a_held_message(self):
        self.cli("on")
        self.env["FAKE_MODE"] = "nobridge"
        d = self.session()
        self.assertIn('say "continue"', self.hook(d, "first")["reason"])
        new = self.session(idle=0, tokens=900)
        r = self.hook(new, "continue")["hookSpecificOutput"]
        self.assertEqual(r["hookEventName"], "UserPromptSubmit")
        self.assertIn(str(self.state / (d["session_id"] + ".done")), r["additionalContext"])
        self.assertEqual(self.hook(new, "continue"), {})
        self.assertEqual(self.counts()["takeover"], 1)

    def test_two_held_messages_need_a_code(self):
        self.state.mkdir(parents=True)
        for x in ("aaaa", "bbbb"):
            (self.state / (x + str(uuid.uuid4())[4:] + ".md")).write_text("x")
        new = self.session(idle=0, tokens=900)
        r = self.hook(new, "接著做")["hookSpecificOutput"]["additionalContext"]
        self.assertTrue("aaaa" in r and "bbbb" in r)
        self.assertIn("aaaa", self.hook(new, "接著做 aaaa")["hookSpecificOutput"]["additionalContext"])


class Working(Base):
    def tool(self, d, **k):
        return self.hook(d, "", hook_event_name="PostToolUse", tool_name="Bash", **k)

    def test_mentions_only_until_it_is_on(self):
        d = self.session(idle=0, tokens=260_000)
        self.assertIn("about 260,000", self.tool(d)["systemMessage"])
        self.assertEqual(self.tool(d), {})
        self.cli("off")
        self.assertEqual(self.tool(self.session(idle=0, tokens=260_000)), {})

    def test_small_young_or_subagent_is_left_alone(self):
        self.cli("on")
        self.assertEqual(self.tool(self.session(idle=0, tokens=160_000, turns=30)), {})
        self.assertEqual(self.tool(self.session(idle=0, tokens=180_000, turns=5)), {})
        self.assertEqual(self.tool(self.session(idle=0, tokens=260_000), agent_id="a1"), {})
        self.cli("on", "--no-warm")
        self.assertEqual(self.tool(self.session(idle=0, tokens=260_000)), {})

    def test_claude_hands_over_in_the_middle_of_work(self):
        self.cli("on")
        d = self.session(idle=0, tokens=180_000, turns=30, mode="acceptEdits")
        r = self.tool(d)["hookSpecificOutput"]
        self.assertEqual(r["hookEventName"], "PostToolUse")
        self.assertIn(f"open --from {d['session_id']}", r["additionalContext"])
        self.assertEqual(self.tool(d), {})
        # Run the very command Claude is given.
        command = r["additionalContext"].split("\n\n")[1].replace("python3 -IB", f"{sys.executable} -IB")
        out = subprocess.run(["sh", "-c", command], env=self.env, cwd=self.home, capture_output=True, text=True, timeout=60)
        self.assertIn("https://claude.ai/code/session_fake", out.stdout, out.stderr)
        argv, = self.launches()
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "acceptEdits")
        self.assertIn("claude-test", argv)
        self.assertEqual(self.counts()["launch.why.warm"], 1)
        # A second one is refused, and a later message goes to the session that is already open.
        self.assertIn("already moved", self.cli("open", "again", str(ROOT / "LICENSE"), "--from", d["session_id"], code=1))
        self.assertIn("Sent to the new session", self.hook(self.session(sid=d["session_id"]), "one more")["reason"])
        self.assertEqual(len(self.launches()), 1)

    def test_open_by_hand(self):
        p = self.work / "notes.md"
        p.write_text("goal and next step")
        self.assertIn("https://claude.ai/code/session_fake", self.cli("open", "my work", str(p)))
        p.write_text(" ")
        self.cli("open", "my work", str(p), code=2)
        self.cli("open", "x", str(ROOT / "LICENSE"), "--from", "../x", code=2)
        self.env["FAKE_MODE"] = "exit"
        self.assertIn("Stay in this one", self.cli("open", "x", str(ROOT / "LICENSE"), code=1))
        self.assertEqual(self.counts()["launch.why.manual"], 2)


class Local(Base):
    def test_log_never_holds_text_or_ids(self):
        self.cli("on")
        d = self.session()
        self.hook(d, "SECRET-B")
        body = (self.state / "events.jsonl").read_text() + self.cli("report") + self.cli("report", "--json", "--usage")
        for x in ("SECRET", "session_fake", d["session_id"], str(self.home)):
            self.assertNotIn(x, body)

    def test_conflict_blocks_on(self):
        (self.home / ".claude").mkdir(exist_ok=True)
        s = self.home / ".claude/settings.json"
        before = json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"command": "python3 session_switch.py"}]}]}})
        s.write_text(before)
        self.assertIn("Another handoff tool", self.cli("on", code=1))
        self.assertIn("Mode: observe", self.cli("status"))
        self.cli("on", "--alongside")
        self.assertEqual(s.read_text(), before)


if __name__ == "__main__":
    unittest.main()
