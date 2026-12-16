"""Standalone behaviour: scripts copied to ~/.claude/usage-tracking/bin/, and no writes to skill folders."""
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import unittest

from helpers import PLUGIN, SCRIPTS, Sandbox
import common


def snapshot(paths):
    out = {}
    for p in paths:
        st = os.stat(p)
        with open(p, "rb") as f:
            out[p] = (hashlib.sha256(f.read()).hexdigest(), st.st_mtime_ns, st.st_size)
    return out


class Standalone(unittest.TestCase):
    def sb(self, **kw):
        sb = Sandbox(**kw)
        self.addCleanup(sb.close)
        return sb

    def copy_bin(self, sb):
        b = os.path.join(sb.udir, "bin")
        os.makedirs(b)
        for f in os.listdir(SCRIPTS):
            if f.endswith(".py") or f == "hook.sh":
                shutil.copy(os.path.join(SCRIPTS, f), b)
        sb.hook = os.path.join(b, "hook.sh")
        return b

    def test_hook_runs_from_copied_bin(self):
        sb = self.sb(usage=False)
        b = self.copy_bin(sb)
        self.assertFalse(os.path.exists(os.path.join(sb.udir, "config", "defaults.json")))
        sb.run("session_start_startup")  # CLAUDE_PLUGIN_ROOT is not set anywhere
        sb.run("pretool_skill")
        self.assertEqual([b["event"] for b in sb.bodies()], ["session_started", "skills_loaded", "skill_used"])
        p = sb.bodies()[-1]["properties"]
        self.assertEqual(p["plugin_version"], common.VERSION)
        self.assertEqual(p["team"], "unknown")
        self.assertTrue(os.path.isdir(b))

    def test_copied_bin_uses_builtin_defaults(self):
        sb = self.sb(usage=False)
        b = self.copy_bin(sb)
        # resolve_config only reads; nothing is sent
        code = ("import common, os; c = common.resolve_config({'HOME': %r}); "
                "print(c['host'], c['capture_path'], c['identity'], c['mode'], common.plugin_version())") % sb.home
        r = subprocess.run([sys.executable, "-c", code], cwd=b, env={"PATH": os.environ["PATH"]},
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        self.assertEqual(r.stderr, b"")
        self.assertEqual(r.stdout.decode().split(),
                         ["https://us.i.posthog.com", "/i/v0/e/", "email", "send", common.VERSION])

    def test_usagectl_from_copied_bin(self):
        sb = self.sb(usage=False)
        b = self.copy_bin(sb)
        r = sb.run_py([os.path.join(b, "usagectl.py"), "status"])
        self.assertEqual(r.stderr, b"")
        self.assertIn("mode: send", r.stdout.decode())

    def test_hook_run_leaves_skills_byte_identical(self):
        sb = self.sb()
        paths = [sb.write_skill("user", "alpha", "# alpha\n"), sb.write_skill("project", "beta", "# beta\n"),
                 os.path.join(PLUGIN, "skills", "usage-tracking", "SKILL.md")]
        paths += glob.glob(os.path.join(sb.home, ".claude", "**", "SKILL.md"), recursive=True)
        paths = sorted(set(paths))
        dirs = sorted({os.path.dirname(p) for p in paths})
        before, listing = snapshot(paths), {d: sorted(os.listdir(d)) for d in dirs}
        for f in ("session_start_startup", "expansion_skill_user", "pretool_skill", "pretool_agent",
                  "pretool_mcp", "session_end"):
            sb.run(f)
        sb.run("session_start_startup", USAGE_DRY_RUN="1")
        self.assertGreaterEqual(len(sb.requests), 4)
        self.assertEqual(snapshot(paths), before)
        self.assertEqual({d: sorted(os.listdir(d)) for d in dirs}, listing)


if __name__ == "__main__":
    unittest.main()
