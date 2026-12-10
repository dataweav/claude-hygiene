"""Tests for the bash edition (hygiene.sh) and the golden set it is held to (tests/golden).

The golden set is the recorded output of hygiene_check.py for 20 fixture setups. Three things are pinned here:
the Python edition still produces it byte for byte, the bash edition gives the same outcome for every check
and the same JSON apart from the "found", "change" and "reason" wording, and the text the bash edition
embeds is the text Python prints with --data.
"""
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import hc

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "hygiene.sh"
PYTHON_SCRIPT = ROOT / "hygiene_check.py"
GOLDEN = ROOT / "tests" / "golden"
BASH = "/bin/bash" if os.path.exists("/bin/bash") else shutil.which("bash")

# The only programs hygiene.sh may call. The tests run it with a PATH that holds nothing else.
ALLOWED_TOOLS = ("cat", "sed", "awk", "tr", "find", "ls", "od", "wc", "grep", "cut", "cksum", "dirname", "basename")

needs_bash = unittest.skipUnless(BASH and os.path.isdir("/tmp"), "needs bash and a real /tmp")


def data_block(text):
    match = re.search(r"cat <<'DATA_EOF'\n(.*?)DATA_EOF\n", text, re.S)
    return match.group(1) if match else None


def run_compare(*args, command):
    """Run golden/compare.sh with a stage outside any real home or project, and return (code, output)."""
    stage = os.path.realpath(tempfile.mkdtemp(dir="/tmp", prefix="hygiene_golden_"))
    try:
        env = dict(os.environ, GOLDEN_STAGE=stage + "/stage")
        done = subprocess.run(
            [BASH, str(GOLDEN / "compare.sh")] + list(args) + ["--"] + command,
            capture_output=True,
            text=True,
            env=env,
        )
        return done.returncode, done.stdout + done.stderr
    finally:
        shutil.rmtree(stage, ignore_errors=True)


class DataTests(unittest.TestCase):
    def test_python_data_has_thirteen_plain_rows(self):
        rows = hc.render_data().splitlines()
        self.assertEqual(len(rows), 13)
        for number, row in enumerate(rows, 1):
            fields = row.split("\t")
            self.assertEqual(len(fields), 4, row)
            self.assertEqual(fields[0], str(number))
            self.assertTrue(all(fields[1:]), row)
        self.assertTrue(hc.render_data().isascii())

    def test_the_command_prints_the_same_rows(self):
        done = subprocess.run([sys.executable, str(PYTHON_SCRIPT), "--data"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stdout, hc.render_data())

    def test_the_bash_edition_embeds_the_current_text(self):
        embedded = data_block(SCRIPT.read_text(encoding="utf-8"))
        self.assertIsNotNone(embedded, "hygiene.sh has no generated data block")
        self.assertEqual(
            embedded,
            hc.render_data(),
            "hygiene.sh is out of date: replace the rows between <<'DATA_EOF' and DATA_EOF with `python3 hygiene_check.py --data`",
        )


class ScriptShapeTests(unittest.TestCase):
    def test_it_is_plain_ascii_with_unix_line_endings(self):
        raw = SCRIPT.read_bytes()
        self.assertTrue(raw.isascii())
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.startswith(b"#!/bin/bash\n"))

    def test_it_is_executable(self):
        self.assertTrue(SCRIPT.stat().st_mode & stat.S_IXUSR)

    def test_it_uses_none_of_the_runtimes_it_exists_to_avoid(self):
        for line in SCRIPT.read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith("#"):
                continue
            for word in ("jq", "python", "python3", "perl", "ruby", "curl", "wget", "mktemp", "tee"):
                self.assertIsNone(re.search(r"(^|[|;(`$ ])%s( |$|\))" % re.escape(word), line), line)


@needs_bash
class GoldenTests(unittest.TestCase):
    def test_the_python_edition_still_gives_the_recorded_json(self):
        code, text = run_compare("--json-only", command=[sys.executable, str(PYTHON_SCRIPT)])
        self.assertEqual(code, 0, text)
        self.assertIn("20 of 20 fixture(s) match", text)

    def test_the_bash_edition_gives_every_check_the_same_outcome(self):
        code, text = run_compare("--checks", "1 2 3 4 5 6 7 8 9 10 11 12 13", command=[BASH, str(SCRIPT)])
        self.assertEqual(code, 0, text)
        self.assertIn("20 of 20 fixture(s) match", text)

    def test_the_bash_edition_matches_the_json_except_the_found_and_change_wording(self):
        code, text = run_compare("--json-only", "--no-wording", command=[BASH, str(SCRIPT)])
        self.assertEqual(code, 0, text)
        self.assertIn("20 of 20 fixture(s) match", text)

    def test_the_bash_edition_runs_with_only_the_listed_tools_on_the_path(self):
        bin_dir = tempfile.mkdtemp(prefix="hygiene_path_")
        try:
            for tool in ALLOWED_TOOLS:
                found = shutil.which(tool)
                self.assertIsNotNone(found, tool)
                os.symlink(found, os.path.join(bin_dir, tool))
            env_tool = shutil.which("env")
            code, text = run_compare(
                "--checks",
                "1 2 3 4 5 6 7 8 9 10 11 12 13",
                command=[env_tool, "PATH=" + bin_dir, BASH, str(SCRIPT)],
            )
        finally:
            shutil.rmtree(bin_dir, ignore_errors=True)
        self.assertEqual(code, 0, text)
        self.assertIn("20 of 20 fixture(s) match", text)


@needs_bash
class BehaviourTests(unittest.TestCase):
    def stage(self, name):
        base = os.path.realpath(tempfile.mkdtemp(dir="/tmp", prefix="hygiene_run_"))
        self.addCleanup(shutil.rmtree, base, True)
        shutil.copytree(GOLDEN / "fixtures" / name / "home", base + "/home")
        shutil.copytree(GOLDEN / "fixtures" / name / "work", base + "/work")
        os.makedirs(base + "/work/proj", exist_ok=True)
        return base

    def snapshot(self, base):
        seen = []
        for folder, _dirs, files in os.walk(base):
            for name in files:
                path = os.path.join(folder, name)
                info = os.lstat(path)
                seen.append((path, info.st_size, info.st_mtime_ns))
        return sorted(seen)

    def test_it_changes_and_creates_no_file(self):
        base = self.stage("healthy")
        before = self.snapshot(base)
        done = subprocess.run(
            [BASH, str(SCRIPT), base + "/work/proj"], capture_output=True, text=True, env=dict(os.environ, HOME=base + "/home")
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.snapshot(base), before)
        self.assertEqual(sorted(os.listdir(base)), ["home", "work"])

    def test_it_prints_a_score_line_in_text_mode(self):
        base = self.stage("healthy")
        done = subprocess.run(
            [BASH, str(SCRIPT), base + "/work/proj"], capture_output=True, text=True, env=dict(os.environ, HOME=base + "/home")
        )
        # This ad-hoc stage has no memory folder under the staged name, so check 12 is not counted: 12 of 12.
        self.assertIn("Score: 12 of 12 checks passed", done.stdout)
        self.assertIn("Check 12. The memory file is within the size that loads: 200 lines or 25KB: not_counted", done.stdout)
        self.assertIn("Check 8. The sandbox is on for shell commands: passed", done.stdout)

    def test_it_says_the_pdf_options_belong_to_the_python_edition(self):
        for option in ("--pdf", "--advice", "--evidence", "--data"):
            with self.subTest(option=option):
                done = subprocess.run([BASH, str(SCRIPT), option], capture_output=True, text=True)
                self.assertEqual(done.returncode, 2)
                self.assertIn("only in the Python edition", done.stderr)

    def test_a_missing_folder_exits_2(self):
        done = subprocess.run([BASH, str(SCRIPT), "/no/such/folder/anywhere"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertIn("Not a folder", done.stderr)


if __name__ == "__main__":
    unittest.main()
