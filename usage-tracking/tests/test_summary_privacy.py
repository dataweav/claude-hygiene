"""Canary test: nothing from a transcript may reach any event, file, log or output except validated counts."""
import json
import os
import shutil
import unittest

from helpers import FIXTURES, Sandbox, fixture
import common  # noqa: E402

CANARIES = ("CANARY_PROMPT", "CANARY_ARGS", "CANARY_PATH", "CANARY_MODEL", "CANARY_ID", "CANARY_server",
            "123456789012", "canary_tool", "secret.txt", "-CANARY_PATH-proj")


class SummaryPrivacy(unittest.TestCase):
    def run_session(self, mode):
        sb = Sandbox(user_config={"identity": "hashed_email"})
        self.addCleanup(sb.close)
        proj = os.path.join(sb.home, ".claude", "projects", "-CANARY_PATH-proj")
        os.makedirs(proj)
        path = os.path.join(proj, "sess-0001.jsonl")
        shutil.copy(os.path.join(FIXTURES, "transcript_canary.jsonl"), path)
        extra = {"USAGE_DRY_RUN": "1"} if mode == "dry" else {}
        start = fixture("session_start_startup")
        start["transcript_path"] = path
        outs = [sb.run("", stdin=json.dumps(start), USAGE_DEBUG="1", USAGE_STABLE_MS="0", **extra)]
        end = fixture("session_end")
        end["transcript_path"] = path
        end["cwd"] = "/tmp/CANARY_PATH/proj"
        outs.append(sb.run("", stdin=json.dumps(end), USAGE_DEBUG="1", USAGE_STABLE_MS="0", **extra))
        return sb, outs

    def blob(self, sb, outs):
        parts = [o[1] + o[2] for o in outs] + [r["raw"].decode() for r in sb.requests]
        for f in sb.all_files():
            if os.path.basename(f) not in ("notice.json", "config.json"):
                with open(f, errors="replace") as fh:
                    parts.append(fh.read())
        return "\n".join(parts)

    def check(self, mode):
        sb, outs = self.run_session(mode)
        evs = sb.bodies() if mode == "send" else sb.dry_events()
        names = [e["event"] for e in evs]
        self.assertIn("session_summary", names)  # the canary transcript was really parsed
        (s,) = [e for e in evs if e["event"] == "session_summary"]
        p = s["properties"]
        self.assertTrue(common.validate_summary(p))
        self.assertEqual((p["tool_calls"], p["commits"], p["lines_added"], p["lines_removed"]), (4, 1, 3, 2))
        self.assertEqual(p["tools"], {"Bash": 1, "other": 1, "Edit": 1, "mcp": 1})
        self.assertEqual(sorted(m["model"] for m in p["models"]), ["claude-sonnet-4-6", "other"])
        text = self.blob(sb, outs)
        for c in CANARIES:
            self.assertNotIn(c.lower(), text.lower(), (mode, c))
        with open(os.path.join(sb.udir, "my-usage.jsonl")) as fh:
            self.assertIn("session_summary", fh.read())
        (cf,) = os.listdir(os.path.join(sb.data, "cursors"))
        self.assertEqual(cf, "sess-0001.json")
        self.assertTrue(os.path.exists(os.path.join(sb.data, "debug.log")))

    def test_send_mode(self):
        self.check("send")

    def test_dry_run_mode(self):
        self.check("dry")


if __name__ == "__main__":
    unittest.main()
