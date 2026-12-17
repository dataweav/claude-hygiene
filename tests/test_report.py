import ast
import io
import json
import os
import re
import unittest
from pathlib import Path

from support import SetupCase, hc


def pdf_text(data):
    """The words a PDF made by the script shows, in order, with line breaks as spaces."""
    parts = re.findall(rb"\((.*?)(?<!\\)\) Tj", data)
    text = b" ".join(parts).replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
    return text.decode("cp1252")


def pdf_objects_are_where_the_index_says(data):
    start = int(re.search(rb"startxref\s+(\d+)\s+%%EOF\s*$", data).group(1))
    lines = data[start:].split(b"\n")
    count = int(lines[1].split()[1])
    for number in range(1, count):
        offset = int(lines[2 + number].split()[0])
        if not data[offset:].startswith(b"%d 0 obj" % number):
            return False
    return lines[0] == b"xref"


def result(number, outcome):
    return {
        "number": number,
        "title": "Check title %d" % number,
        "short": "short %d" % number,
        "outcome": outcome,
        "found": ["found %d" % number] if outcome != "not_counted" else [],
        "change": ["change %d" % number] if outcome == "failed" else [],
        "reason": "reason %d" % number if outcome == "not_counted" else "",
        "source": "source %d" % number,
    }


class RenderTests(unittest.TestCase):
    def test_score_counts_passed_over_passed_plus_failed(self):
        outcomes = ["passed"] * 7 + ["failed"] * 2 + ["not_counted"]
        results = [result(n, outcome) for n, outcome in enumerate(outcomes, 1)]
        text = hc.render_text(["/x"], results)
        self.assertIn("Score: 7 of 9 checks passed", text)
        self.assertLess(text.index("Score: 7 of 9"), text.index("Check title 8"))

    def test_no_score_when_every_check_is_not_counted(self):
        results = [result(n, "not_counted") for n in range(1, 11)]
        text = hc.render_text(["/x"], results)
        self.assertIn("No score can be given", text)
        self.assertNotIn("Score:", text)

    def test_each_failed_check_shows_what_was_found_what_to_change_and_the_source(self):
        text = hc.render_text(["/x"], [result(1, "passed"), result(2, "failed")])
        for part in ("Check title 2", "found 2", "change 2", "source 2"):
            self.assertIn(part, text)
        self.assertNotIn("found 1", text)

    def test_not_counted_checks_show_their_reason(self):
        text = hc.render_text(["/x"], [result(1, "passed"), result(2, "not_counted")])
        self.assertIn("reason 2", text)


class PdfTests(unittest.TestCase):
    def test_a_long_report_runs_over_several_pages_and_loses_nothing(self):
        long = result(1, "failed")
        long["found"] = ["finding number %d in /a/rather/long/path/to/some/CLAUDE.md" % n for n in range(300)]
        data = hc.render_pdf(["/x"], [long, result(2, "passed")], "2026-12-08")
        pages = int(re.search(rb"/Type /Pages[^>]*?/Count (\d+)", data).group(1))
        self.assertGreater(pages, 3)
        shown = pdf_text(data)
        # Twice: once under "Start here" and once in the full list.
        self.assertEqual(len(re.findall(r"finding number \d+ in", shown)), 600)
        self.assertIn("Page %d of %d" % (pages, pages), shown)
        self.assertTrue(pdf_objects_are_where_the_index_says(data))

    def test_a_long_line_is_broken_to_fit_the_page(self):
        long = result(1, "failed")
        long["found"] = ["/" + "segment/" * 60 + "CLAUDE.md is not loaded"]
        data = hc.render_pdf(["/x"], [long], "2026-12-08")
        longest = max(len(part) for part in re.findall(rb"\((.*?)(?<!\\)\) Tj", data))
        self.assertLess(longest, 130)
        self.assertIn("isnotloaded", pdf_text(data).replace(" ", ""))

    def test_every_check_appears_with_its_outcome(self):
        outcomes = ["passed", "failed", "not_counted"]
        data = hc.render_pdf(["/x"], [result(n, outcomes[n % 3]) for n in range(1, 11)], "2026-12-08")
        shown = pdf_text(data)
        for number in range(1, 11):
            word = {"passed": "Passed", "failed": "To improve", "not_counted": "Not counted"}[outcomes[number % 3]]
            self.assertIn("%s %d. Check title %d" % (word, number, number), shown)
        self.assertIn("Score: 3 of 7 checks passed", shown)  # 3 passed, 4 failed, 3 not counted
        self.assertIn("reason 2", shown)

    def test_a_long_word_with_no_slash_is_broken_too(self):
        long = result(1, "failed")
        long["found"] = ["x" * 300]
        data = hc.render_pdf(["/x"], [long], "2026-12-08")
        longest = max(len(part) for part in re.findall(rb"\((.*?)(?<!\\)\) Tj", data))
        self.assertLess(longest, 130)
        # Under "Start here" and in the full list. A page break may cut one of the two, so count the letters.
        runs = re.findall(r"x{20,}", pdf_text(data).replace(" ", ""))
        self.assertEqual(sum(len(run) for run in runs), 600)

    def test_a_clean_result_says_there_is_nothing_to_improve(self):
        data = hc.render_pdf(["/x"], [result(1, "passed"), result(2, "not_counted")], "2026-12-08")
        self.assertIn("Nothing to improve", pdf_text(data))

    def test_no_score_line_when_nothing_was_counted(self):
        data = hc.render_pdf(["/x"], [result(n, "not_counted") for n in range(1, 11)], "2026-12-08")
        self.assertIn("No score can be given", pdf_text(data))


class RunTests(SetupCase):
    def run_check(self, *args):
        out, err = io.StringIO(), io.StringIO()
        code = hc.main(list(args), home=self.home, out=out, err=err, today="2026-12-08")
        return code, out.getvalue(), err.getvalue()

    def long_setup(self):
        self.write(self.project / "CLAUDE.md", self.lines(600))
        name = hc.memory_folder_name(self.project)
        self.write(self.home / ".claude" / "projects" / name / "memory" / "MEMORY.md", self.lines(300))
        self.write(
            self.home / ".claude" / "settings.json",
            json.dumps({"env": {"API_KEY": "sk-made-up-123"}, "permissions": {"deny": ["Read(./.env)"]}}),
        )

    def listing(self):
        entries = []
        for current, _dirs, names in os.walk(self.root):
            for name in names:
                path = Path(current) / name
                info = path.stat()
                entries.append((str(path), info.st_size, info.st_mtime_ns))
        return sorted(entries)

    def test_an_empty_setup_scores_three_of_six(self):
        # Checks 1, 5 and 8 fail, 2, 6 and 7 pass, and the other seven have nothing to look at.
        code, text, _ = self.run_check(str(self.project))
        self.assertEqual(code, 0)
        self.assertIn("Score: 3 of 6 checks passed", text)

    def test_failed_checks_print_in_their_fixed_order(self):
        self.long_setup()
        _, text, _ = self.run_check(str(self.project))
        third = text.index("Each instructions file is under 200 lines")
        ninth = text.index("The memory file is within the size that loads")
        self.assertLess(third, ninth)
        self.assertLess(text.index("Score:"), third)

    def test_two_runs_on_the_same_setup_are_identical(self):
        self.long_setup()
        first = self.run_check(str(self.project))
        second = self.run_check(str(self.project))
        self.assertEqual(first, second)
        self.assertEqual(self.run_check("--json", str(self.project)), self.run_check("--json", str(self.project)))

    def test_a_run_changes_no_file(self):
        self.long_setup()
        self.write(self.project / ".claude" / "skills" / "deploy" / "SKILL.md", "---\ndescription: x\n---\n")
        before = self.listing()
        self.run_check(str(self.project))
        self.run_check("--json", str(self.project))
        report = str(self.home / "claude-setup-report.pdf")
        self.assertEqual([entry for entry in self.listing() if entry[0] != report], before)

    def test_the_script_imports_no_networking_module(self):
        tree = ast.parse(Path(hc.__file__).read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        # Every module here is in the standard library and opens no connection.
        self.assertLessEqual(imported, {"__future__", "argparse", "datetime", "hashlib", "json", "os", "re", "sys", "pathlib", "textwrap"})

    def test_the_current_folder_is_checked_when_none_is_named(self):
        self.write(self.project / "CLAUDE.md")
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.project)
        _, text, _ = self.run_check()
        self.assertIn(str(self.project), text)
        self.assertEqual(json.loads(self.run_check("--json")[1])["folders"], [str(self.project)])

    def test_a_folder_that_does_not_exist_gives_one_line_and_a_failing_exit_code(self):
        gone = self.root / "nowhere"
        code, text, err = self.run_check(str(gone))
        self.assertNotEqual(code, 0)
        self.assertEqual(text, "")
        self.assertIn(str(gone), err)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_json_carries_the_same_score_and_outcomes_as_the_text(self):
        self.long_setup()
        _, text, _ = self.run_check(str(self.project))
        data = json.loads(self.run_check("--json", str(self.project))[1])
        text = text.split("Evidence behind each check")[0]  # the evidence part names every check
        score = re.search(r"Score: (\d+) of (\d+)", text)
        self.assertEqual((data["score"]["passed"], data["score"]["counted"]), (int(score.group(1)), int(score.group(2))))
        self.assertEqual([check["number"] for check in data["checks"]], list(range(1, 14)))
        for check in data["checks"]:
            heading = "Check %d. %s" % (check["number"], check["title"])
            if check["outcome"] == "failed":
                self.assertLess(text.index("What to improve"), text.index(heading))
            elif check["outcome"] == "not_counted":
                self.assertGreater(text.index(heading), text.index("Not counted"))
            else:
                self.assertNotIn(heading, text)
        outcomes = [check["outcome"] for check in data["checks"]]
        self.assertEqual(outcomes.count("passed"), data["score"]["passed"])
        self.assertEqual(outcomes.count("passed") + outcomes.count("failed"), data["score"]["counted"])

    def test_a_key_in_settings_never_reaches_the_output(self):
        self.long_setup()
        for args in ([str(self.project)], ["--json", str(self.project)]):
            _, text, _ = self.run_check(*args)
            self.assertNotIn("sk-made-up-123", text)
            self.assertNotIn("API_KEY", text)

    def test_control_characters_in_a_quoted_line_are_shown_not_sent(self):
        self.write(self.project / "docs" / "kept.md")
        self.write(self.project / "CLAUDE.md", "Follow `docs/gone.md` \x1b[31mnow\x07\n")
        _, text, _ = self.run_check(str(self.project))
        self.assertIn("docs/gone.md", text)
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\x07", text)
        self.assertIn("\\x1b[31mnow", text)

    def test_a_run_saves_the_same_result_as_a_pdf_and_says_where(self):
        self.long_setup()
        report = self.home / "claude-setup-report.pdf"
        code, text, _ = self.run_check(str(self.project))
        self.assertEqual(code, 0)
        self.assertEqual(text.splitlines()[-1], "PDF report saved: %s" % report)
        data = report.read_bytes()
        self.assertTrue(data.startswith(b"%PDF-1."))
        shown = pdf_text(data)
        score = re.search(r"Score: \d+ of \d+ checks passed", text).group(0)
        self.assertIn(score, shown)
        self.assertIn("Report date: 2026-12-08", shown)
        self.assertIn(str(self.project), shown.replace(" ", ""))
        for part in ("Check 3. Each instructions file is under 200 lines", "has 600 lines", "What to improve", "Source:"):
            self.assertIn(part, shown)

    def test_the_pdf_path_can_be_chosen(self):
        target = self.root / "out" / "mine.pdf"
        target.parent.mkdir()
        _, text, _ = self.run_check("--pdf", str(target), str(self.project))
        self.assertTrue(target.read_bytes().startswith(b"%PDF-1."))
        self.assertIn(str(target), text)
        self.assertFalse((self.home / "claude-setup-report.pdf").exists())

    def test_advice_is_added_to_the_pdf_under_its_own_heading(self):
        advice = self.write(self.root / "advice.txt", "Add a CLAUDE.md with /init.\n\nThen cut long files.\n")
        code, text, _ = self.run_check("--advice", str(advice), str(self.project))
        self.assertEqual(code, 0)
        shown = pdf_text((self.home / "claude-setup-report.pdf").read_bytes())
        self.assertIn("Claude's advice", shown)
        self.assertIn("Add a CLAUDE.md with /init.", shown)
        self.assertIn("not Claude's", shown)
        self.assertNotIn("Add a CLAUDE.md with /init.", text)

    def test_a_run_without_advice_has_no_advice_heading(self):
        self.run_check(str(self.project))
        shown = pdf_text((self.home / "claude-setup-report.pdf").read_bytes())
        self.assertNotIn("Claude's advice", shown)

    def test_an_advice_file_that_is_missing_too_big_or_a_link_is_refused(self):
        big = self.write(self.root / "big.txt", "x" * (hc.ADVICE_MAX_BYTES + 1))
        link = self.root / "link.txt"
        link.symlink_to(self.write(self.root / "real.txt", "ok"))
        for target in (self.root / "none.txt", big, link):
            with self.subTest(target=target.name):
                code, _, err = self.run_check("--advice", str(target), str(self.project))
                self.assertEqual(code, 2)
                self.assertIn("advice file", err)
        self.assertFalse((self.home / "claude-setup-report.pdf").exists())

    def test_the_pdf_never_replaces_a_file_that_is_not_a_pdf(self):
        claude_md = self.write(self.project / "CLAUDE.md", "Keep me.\n")
        code, text, err = self.run_check("--pdf", str(claude_md), str(self.project))
        self.assertNotEqual(code, 0)
        self.assertEqual(text, "")
        self.assertIn(".pdf", err)
        self.assertEqual(claude_md.read_text(), "Keep me.\n")

    def test_the_pdf_is_not_written_through_a_link(self):
        claude_md = self.write(self.project / "CLAUDE.md", "Keep me.\n")
        link = self.root / "report.pdf"
        os.symlink(claude_md, link)
        code, text, err = self.run_check("--pdf", str(link), str(self.project))
        self.assertNotEqual(code, 0)
        self.assertEqual(text, "")
        self.assertIn(str(link), err)
        self.assertEqual(claude_md.read_text(), "Keep me.\n")

    def test_a_key_in_settings_never_reaches_the_pdf(self):
        self.long_setup()
        self.run_check(str(self.project))
        data = (self.home / "claude-setup-report.pdf").read_bytes()
        self.assertNotIn(b"sk-made-up-123", data)
        self.assertNotIn(b"API_KEY", data)

    def test_a_pdf_that_cannot_be_saved_still_leaves_the_result(self):
        target = self.root / "no-such-folder" / "report.pdf"
        code, text, _ = self.run_check("--pdf", str(target), str(self.project))
        self.assertEqual(code, 0)
        self.assertIn("Score: 3 of 6 checks passed", text)
        self.assertIn("could not be saved", text.splitlines()[-1])

    def test_json_output_saves_no_pdf(self):
        self.run_check("--json", str(self.project))
        self.assertFalse((self.home / "claude-setup-report.pdf").exists())

    def test_two_runs_save_the_same_pdf(self):
        self.long_setup()
        report = self.home / "claude-setup-report.pdf"
        self.run_check(str(self.project))
        first = report.read_bytes()
        self.run_check(str(self.project))
        self.assertEqual(report.read_bytes(), first)

    def test_the_pdf_is_well_formed(self):
        self.long_setup()
        self.run_check(str(self.project))
        data = (self.home / "claude-setup-report.pdf").read_bytes()
        self.assertTrue(pdf_objects_are_where_the_index_says(data))
        pages = int(re.search(rb"/Type /Pages[^>]*?/Count (\d+)", data).group(1))
        self.assertEqual(len(re.findall(rb"/Type /Page\b", data)), pages)

    def test_text_outside_the_pdf_alphabet_does_not_stop_the_report(self):
        self.write(self.project / "docs" / "kept.md")
        self.write(self.project / "CLAUDE.md", "Follow `docs/gone.md` \u65e5\u672c \u2014 (see) \\ end\n", )
        code, _, _ = self.run_check(str(self.project))
        self.assertEqual(code, 0)
        shown = pdf_text((self.home / "claude-setup-report.pdf").read_bytes())
        self.assertIn("docs/gone.md", shown)
        self.assertIn("(see) \\ end", shown)
        data = (self.home / "claude-setup-report.pdf").read_bytes()
        self.assertIn(b"\\(see\\) \\\\ end", data)  # brackets and backslashes are escaped inside the file

    def test_two_folders_are_both_checked(self):
        other = self.root / "elsewhere" / "tool"
        self.write(other / "CLAUDE.md")
        _, text, _ = self.run_check(str(self.project), str(other))
        self.assertIn(str(other), text)
        self.assertIn("%s has no instructions file" % self.project, text)


if __name__ == "__main__":
    unittest.main()
