"""The real installer and hooks in a throwaway home folder, against the real server on this computer."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import helpers
from pathlib import Path

from hygieneweb import accounts as ac
from hygieneweb import analytics as an
from hygieneweb.app import App
from hygieneweb.local import serve
from hygieneweb.store import SqliteStore

SETUP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "client", "setup.py")


class Client(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="hygieneclient-"))
        self.home, self.proj = os.path.join(self.tmp, "home"), os.path.join(self.tmp, "home", "shop")
        os.makedirs(os.path.join(self.home, ".claude"))
        os.makedirs(self.proj)
        self.settings = os.path.join(self.home, ".claude", "settings.json")
        self.mine = {"model": "opus", "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "mine"}]}]}}
        with open(self.settings, "w") as f:
            json.dump(self.mine, f)
        self.store = SqliteStore()
        self.server = serve(App(self.store, "http://127.0.0.1:0"), 0)
        self.port = self.server.server_address[1]
        self.base = "http://127.0.0.1:%d" % self.port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        team = ac.add_team(self.store, "Red Team")
        self.u = ac.create_user(self.store, "rob@example.test", "Rob", "member", team, helpers.PW)
        self.udir = os.path.join(self.home, ".claude", "usage-tracking")
        self.daily = os.path.join(self.udir, "bin", "daily.py")

    def tearDown(self):
        self.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def env(self, **kw):
        return dict({"PATH": "/usr/bin:/bin:" + os.path.dirname(sys.executable), "HOME": self.home,
                     "CLAUDE_PROJECT_DIR": self.proj, "CLAUDE_CODE_ENTRYPOINT": "cli", "USAGE_STABLE_MS": "10"}, **kw)

    def run_(self, *args, **env):
        return subprocess.run([sys.executable] + list(args), cwd=self.proj, env=self.env(**env), text=True,
                              capture_output=True, timeout=60)

    def install(self):
        code = ac.make_once(self.store, "CODES", 60, uid=self.u["id"])
        r = self.run_(SETUP, "--server", self.base, "--code", code)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def hooks(self, event, **over):
        """Run what settings.json says for this event, as Claude Code does. Returns the parsed outputs."""
        with open(self.settings) as f:
            groups = json.load(f)["hooks"].get(event, [])
        hi = dict({"hook_event_name": event, "session_id": "sess-1", "cwd": self.proj}, **over.pop("hi", {}))
        out = []
        for g in groups:
            for h in g["hooks"]:
                if h["command"] == "mine":
                    continue
                r = subprocess.run([h["command"]] + h["args"], input=json.dumps(hi), cwd=self.proj, text=True,
                                   env=self.env(**over), capture_output=True, timeout=30)
                self.assertEqual((r.returncode, r.stderr), (0, ""))
                out += [json.loads(r.stdout)] if r.stdout else []
        return out

    def wait(self, fn):
        end = time.time() + 15
        while time.time() < end:
            if fn():
                return fn()
            time.sleep(0.1)
        self.fail("nothing arrived")

    def days(self):
        return an.load_days(self.store, self.u["id"], an.date_range(7))

    def reports(self):
        return self.store.query("HYG#" + self.u["id"])

    def next_day(self):
        p = os.path.join(self.udir, "daily.json")
        with open(p) as f:
            s = json.load(f)
        s["days"] = {k: "2099-01-01" for k in s["days"]}
        with open(p, "w") as f:
            json.dump(s, f)

    def test_setup_reports_and_keeps_other_settings(self):
        out = self.install()
        self.assertIn("Connected as Rob", out)
        self.assertIn("FAIL   1.", out)
        self.assertIn("Reported to", out)
        r = self.reports()[0]
        self.assertEqual((r["project"], r["last"]["kind"]), ("shop", "setup"))
        tok = os.path.join(self.udir, "webapp-token")
        self.assertEqual(os.stat(tok).st_mode & 0o777, 0o600)
        with open(self.settings) as f:
            s = json.load(f)
        self.assertEqual(s["model"], "opus")
        self.assertIn(self.mine["hooks"]["SessionStart"][0], s["hooks"]["SessionStart"])
        self.assertNotIn(self.tmp, str(self.store.db.execute("SELECT * FROM items").fetchall()))
        n = str(s).count("hook.sh")
        self.install()  # again: hooks are replaced, not doubled
        with open(self.settings) as f:
            self.assertEqual(str(json.load(f)).count("hook.sh"), n)

    def test_daily_check_offers_fixes_once_a_day_then_recheck(self):
        self.install()
        self.assertEqual(self.hooks("SessionStart", hi={"source": "startup"}), [])  # setup already checked today
        self.next_day()
        out = self.hooks("SessionStart", hi={"source": "startup"})
        self.assertEqual(len(out), 1)
        self.assertIn("checks pass today", out[0]["systemMessage"])
        ctx = out[0]["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Check 1:", ctx)
        self.assertIn("recheck", ctx)
        self.assertLess(len(ctx), 10000)
        self.wait(lambda: self.reports()[0]["last"]["kind"] == "daily")
        self.assertEqual(self.hooks("SessionStart", hi={"source": "startup"}), [])
        with open(os.path.join(self.proj, "CLAUDE.md"), "w") as f:
            f.write("# Shop\n\nRun the tests with `npm test`.\n")
        r = self.run_(self.daily, "recheck")
        self.assertIn("PASS   1.", r.stdout)
        h = an.person_hygiene(self.reports())
        self.assertNotIn(1, h["open"])
        self.assertGreaterEqual(h["fixed"], 1)

    def test_skip_stops_the_offer_and_keeps_the_score(self):
        self.install()
        for n in range(1, 14):
            self.run_(self.daily, "skip", str(n))
        self.next_day()
        out = self.hooks("SessionStart", hi={"source": "startup"})
        self.assertNotIn("hookSpecificOutput", out[0])
        self.assertEqual(self.run_(self.daily, "skip", "99").returncode, 1)

    def test_no_offer_in_scripts_home_folder_or_when_off(self):
        self.install()
        self.next_day()
        start = {"source": "startup"}
        self.assertEqual(self.hooks("SessionStart", hi=start, CLAUDE_CODE_ENTRYPOINT="sdk-cli"), [])
        self.assertEqual(self.hooks("SessionStart", hi=start, CLAUDE_PROJECT_DIR=self.home), [])
        self.assertEqual(self.hooks("SessionStart", hi=start, CLAUDE_PROJECT_DIR="/"), [])
        self.assertEqual(self.hooks("SessionStart", hi=start, USAGE_TRACKING="0"), [])
        open(os.path.join(self.udir, "off"), "w").close()
        self.assertEqual(self.hooks("SessionStart", hi=start), [])

    def session(self, sid="sess-1"):
        """One whole session, with a transcript on disk."""
        self.hooks("SessionStart", hi={"source": "startup", "session_id": sid})
        d = os.path.join(self.home, ".claude", "projects", "p")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, sid + ".jsonl")
        ts = helpers.now(1 / 30)  # two seconds on: helpers.now() drops the fraction, and setup was just now
        lines = [{"type": "user", "timestamp": ts, "message": {"content": "SECRET PROMPT"}},
                 {"type": "assistant", "timestamp": ts, "message": {
                     "id": "m1", "model": "claude-opus-5-5", "content": [
                         {"type": "tool_use", "id": "t1", "name": "Bash",
                          "input": {"command": "git -c a=b -c c=d commit -m SECRET"}}],
                     "usage": {"input_tokens": 10, "output_tokens": 20}}},
                 {"type": "user", "timestamp": ts, "message": {"content": [
                     {"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}}]
        with open(path, "w") as f:
            f.write("\n".join(json.dumps(x) for x in lines) + "\n")
        self.hooks("UserPromptExpansion", hi={"expansion_type": "slash_command", "command_name": "commit",
                                              "command_source": "user", "session_id": sid})
        self.hooks("SessionEnd", hi={"reason": "exit", "transcript_path": path, "session_id": sid})

    def test_usage_of_a_session_arrives_without_text(self):
        self.install()
        self.session()
        self.wait(lambda: an.total(self.days())["summaries"])
        self.wait(lambda: an.total(self.days())["skills"])
        t = an.total(self.days())
        self.assertEqual((t["prompts"], t["commits"], t["tokens"], t["sessions"], t["skills"]),
                         (1, 1, 30, 1, {"commit": 1}))
        self.assertNotIn("SECRET", str(self.store.db.execute("SELECT * FROM items").fetchall()))

    def test_a_running_session_reports_once_a_minute_and_counts_once(self):
        self.install()
        self.hooks("SessionStart", hi={"source": "startup"})
        path = os.path.join(self.home, ".claude", "projects", "p", "sess-1.jsonl")
        os.makedirs(os.path.dirname(path))

        def say(n):
            ts = helpers.now(1 / 30)
            with open(path, "a") as f:
                f.write(json.dumps({"type": "user", "timestamp": ts, "message": {"content": "SECRET"}}) + "\n")
                f.write(json.dumps({"type": "assistant", "timestamp": ts, "message": {
                    "id": "m%d" % n, "model": "claude-opus-5-5", "content": [
                        {"type": "tool_use", "id": "t%d" % n, "name": "Read", "input": {}}],
                    "usage": {"input_tokens": 10, "output_tokens": 20}}}) + "\n")
        stop = lambda: self.hooks("Stop", hi={"transcript_path": path})  # noqa: E731
        total = lambda: an.total(self.days())  # noqa: E731
        say(1)
        stop()
        self.wait(lambda: total()["summaries"] == 1)
        time.sleep(2.5)  # helpers.now(1 / 30) is two seconds ahead
        say(2)
        stop()  # within a minute: nothing goes out
        time.sleep(1.5)
        self.assertEqual(total()["summaries"], 1)
        self.hooks("SessionEnd", hi={"reason": "exit", "transcript_path": path})
        self.wait(lambda: total()["summaries"] == 2)
        t = total()
        self.assertEqual((t["prompts"], t["tools"], t["tokens"], t["sessions"]), (2, {"Read": 2}, 60, 1))

    def test_a_session_open_during_setup_counts_from_setup_on(self):
        d = os.path.join(self.home, ".claude", "projects", "p")
        os.makedirs(d)
        path, idle = os.path.join(d, "sess-1.jsonl"), os.path.join(d, "idle.jsonl")

        def say(ts):
            with open(path, "a") as f:
                f.write(json.dumps({"type": "user", "timestamp": ts, "message": {"content": "SECRET"}}) + "\n")
        say(helpers.now(-60))
        Path(idle).write_text("{}\n")
        os.utime(idle, (1, 1))
        self.install()
        self.assertEqual(os.listdir(os.path.join(self.udir, "cursors")), ["sess-1.json"])
        say(helpers.now(1 / 30))
        self.hooks("Stop", hi={"transcript_path": path})  # this session never had a SessionStart hook
        self.wait(lambda: an.total(self.days())["summaries"] == 1)
        self.assertEqual(an.total(self.days())["prompts"], 1)  # the prompt before setup is not counted

    def test_offline_session_is_sent_later_and_counted_once(self):
        self.install()
        app = self.server.RequestHandlerClass
        self.stop()
        self.session("sess-off")
        box = os.path.join(self.udir, "outbox.jsonl")
        self.wait(lambda: os.path.exists(box) and "session_summary" in Path(box).read_text())
        from http.server import ThreadingHTTPServer
        ThreadingHTTPServer.allow_reuse_address = True
        self.server = ThreadingHTTPServer(("127.0.0.1", self.port), app)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.session("sess-on")
        self.wait(lambda: an.total(self.days())["summaries"] == 2)
        self.wait(lambda: not os.path.exists(box))
        self.assertEqual(an.total(self.days())["prompts"], 2)

    def test_uninstall_restores_the_settings(self):
        self.install()
        r = self.run_(SETUP, "--uninstall")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.settings) as f:
            self.assertEqual(json.load(f), self.mine)
        self.assertFalse(os.path.exists(os.path.join(self.udir, "webapp-token")))
        self.assertFalse(os.path.exists(os.path.join(self.udir, "bin")))

    def test_refuses_bad_code_bad_server_and_broken_settings(self):
        r = self.run_(SETUP, "--server", self.base, "--code", "nope")
        self.assertEqual(r.returncode, 1)
        self.assertIn("used or expired", r.stderr)
        self.assertFalse(os.path.exists(self.udir))
        self.assertIn("https", self.run_(SETUP, "--server", "http://evil.test", "--code", "x").stderr)
        with open(self.settings, "w") as f:
            f.write("{broken")
        code = ac.make_once(self.store, "CODES", 60, uid=self.u["id"])
        self.assertEqual(self.run_(SETUP, "--server", self.base, "--code", code).returncode, 1)
        self.assertIsNotNone(ac.peek_once(self.store, "CODES", code))  # the code still works after the repair
        with open(self.settings) as f:
            self.assertEqual(f.read(), "{broken")


if __name__ == "__main__":
    unittest.main()
