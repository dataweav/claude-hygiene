import hashlib
import io
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from support import SetupCase, hc
from test_report import pdf_text

REPO = Path(__file__).resolve().parent.parent


def entry_text(entry):
    parts = [entry["standing"], entry["unknown"]]
    parts += [claim + " " + source for _, claim, source in entry["items"]]
    parts += entry.get("ours", [])
    return " ".join(parts)


class EvidenceContent(unittest.TestCase):
    def test_every_check_has_evidence_and_nothing_else_does(self):
        self.assertEqual(sorted(hc.EVIDENCE), list(range(1, len(hc.CHECKS) + 1)))

    def test_each_entry_says_how_strong_the_support_is_and_what_is_not_shown(self):
        for number, entry in hc.EVIDENCE.items():
            with self.subTest(check=number):
                self.assertTrue(entry["standing"].strip())
                self.assertTrue(entry["unknown"].strip())
                self.assertTrue(entry["items"])

    def test_each_item_has_a_known_kind_a_claim_and_a_dated_source_with_a_link(self):
        for number, entry in hc.EVIDENCE.items():
            for kind, claim, source in entry["items"]:
                with self.subTest(check=number, claim=claim[:40]):
                    self.assertIn(kind, hc.EVIDENCE_KINDS)
                    self.assertTrue(claim.strip())
                    self.assertIn("https://", source)
                    self.assertRegex(source, r"read 20\d\d-\d\d-\d\d")

    def test_a_measured_item_comes_from_a_study(self):
        for number, entry in hc.EVIDENCE.items():
            for kind, claim, source in entry["items"]:
                if kind == "measured":
                    with self.subTest(check=number, claim=claim[:40]):
                        self.assertIn("arXiv", source)

    def test_an_item_that_is_only_opinion_is_never_called_measured_or_stated(self):
        # A check whose every item is opinion must say so in its standing line.
        for number, entry in hc.EVIDENCE.items():
            if all(kind == "opinion" for kind, _, _ in entry["items"]):
                with self.subTest(check=number):
                    self.assertIn("opinion", entry["standing"].lower())

    def test_the_text_is_plain_so_the_pdf_font_shows_it_as_written(self):
        for number, entry in hc.EVIDENCE.items():
            with self.subTest(check=number):
                entry_text(entry).encode("ascii")

    def test_nothing_in_it_names_a_person_a_company_of_ours_or_a_local_path(self):
        # The names are held as hashes so that this public file does not spell them out.
        hashes = {
            "4320472dca0d474b698d34e00ea152eae7c4fe91290b6745c78ed67b4b0551b4",
            "70fa5c262a530e45fc0e987b723f832aa08aa2a0a3bca95e137d3693d8e8d662",
            "345b37d0fcfcded20df73c4dfcb678c89422c921a91b17c3022ad0fa054731e6",
            "3848e9eff8d31953e3762251e377bb08f78099d2f2193740cd0523738da8b1a5",
            "265719f4e7ee032fe4a0c5ed5735a0530545e4f35c8648155dc5450330327e2a",
            "eabcc103521f954d9f2d75f3a6c7ac7db88f60065f26505a315d1b7d1d906048",
            "d0793bf682ad6f4825e742e3465b6208b5a54e238d26340b0d11aa5996bec826",
            "b5270bcbac59b94fe615fbc6324141afe42b945788ed4cfdb48b88dfb87b59e7",
            "76592e8a99940c952f826f0b1c6b2a937bc9e1ddc3eac9e8890555930e43422e",
            "d26a1d4891d441dca9b8f29b15282bed029aaa53640f7afeef2a495892af91bb",
        }
        for number, entry in hc.EVIDENCE.items():
            text = entry_text(entry).lower()
            with self.subTest(check=number):
                words = re.findall(r"[a-z]+", text)
                self.assertEqual([w for w in words if hashlib.sha256(w.encode()).hexdigest() in hashes], [])
                self.assertNotRegex(text, r"/users/|/home/|@[a-z0-9-]+\.[a-z]")

    def test_the_limits_it_quotes_are_the_limits_the_script_uses(self):
        self.assertIn(str(hc.LINE_LIMIT), entry_text(hc.EVIDENCE[3]))
        self.assertIn(str(hc.LINE_LIMIT), entry_text(hc.EVIDENCE[12]))
        self.assertIn("25KB", entry_text(hc.EVIDENCE[12]))
        self.assertEqual((hc.LINE_LIMIT, hc.MEMORY_BYTE_LIMIT), (200, 25000))

    def test_the_line_limit_says_plainly_that_no_study_tests_it(self):
        text = entry_text(hc.EVIDENCE[3]).lower()
        self.assertIn("no study", text)
        self.assertIn("no clear dependency", text)


class EvidenceInTheReport(SetupCase):
    def run_text(self, *extra):
        out = io.StringIO()
        code = hc.main([str(self.project), "--pdf", str(self.root / "r.pdf")] + list(extra), home=self.home, out=out)
        self.assertEqual(code, 0)
        return out.getvalue()

    def test_the_text_report_ends_with_the_evidence_just_before_the_pdf_line(self):
        text = self.run_text()
        start = text.index("Evidence behind each check")
        self.assertGreater(start, text.index("Score:"))
        self.assertTrue(text.splitlines()[-1].startswith("PDF report saved: "))
        section = text[start:]
        position = 0
        for number, (title, *_rest) in enumerate(hc.CHECKS, 1):
            heading = "Check %d. %s" % (number, title)
            position = section.index(heading, position)
        for entry in hc.EVIDENCE.values():
            self.assertIn(entry["standing"], section)

    def test_the_evidence_is_the_same_whatever_the_setup(self):
        empty = self.run_text()
        self.write(self.project / "CLAUDE.md", self.lines(300))
        self.write(self.project / ".claude" / "settings.json", "{broken")
        busy = self.run_text()
        marker = "Evidence behind each check"
        self.assertEqual(empty[empty.index(marker):], busy[busy.index(marker):])
        self.assertNotEqual(empty, busy)

    def test_the_evidence_does_not_change_the_score_or_the_json(self):
        out = io.StringIO()
        hc.main([str(self.project), "--json"], home=self.home, out=out)
        data = json.loads(out.getvalue())
        self.assertEqual(sorted(data), ["checks", "folders", "score"])
        self.assertNotIn("Evidence", out.getvalue())

    def test_the_pdf_has_the_evidence_for_every_check(self):
        data = hc.render_pdf(["/x"], hc.run_checks(self.found()), "2026-12-09")
        shown = re.sub(r"Claude Code setup check Page \d+ of \d+", " ", pdf_text(data))
        shown = " ".join(shown.split())
        self.assertIn("Evidence behind each check", shown)
        for number, entry in hc.EVIDENCE.items():
            self.assertIn(" ".join(entry["standing"].split()), shown)
            for _, claim, _ in entry["items"]:
                self.assertIn(" ".join(claim.split()), shown)
            self.assertIn(" ".join(entry["unknown"].split()), shown)

    def test_our_own_experiments_are_listed_when_there_are_some_and_said_to_be_none_when_not(self):
        text = self.run_text()
        self.assertIn("Our own experiments: none yet", text)
        entry = dict(hc.EVIDENCE[3], ours=["Run 12 on 5 repositories: shown here."])
        with mock.patch.dict(hc.EVIDENCE, {3: entry}):
            shown = self.run_text()
            self.assertIn("Run 12 on 5 repositories: shown here.", shown)
            self.assertNotIn("none yet", shown)
            self.assertNotIn("none yet", hc.render_evidence_markdown())
            self.assertIn("Run 12 on 5 repositories: shown here.", hc.render_evidence_markdown())


class EvidenceList(SetupCase):
    def test_the_evidence_flag_prints_the_list_and_saves_nothing(self):
        out = io.StringIO()
        code = hc.main(["--evidence"], home=self.home, out=out)
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), hc.render_evidence_markdown())
        self.assertEqual(list(self.home.iterdir()), [])

    def test_the_list_in_the_repository_is_the_one_the_script_prints(self):
        self.assertEqual((REPO / "EVIDENCE.md").read_text(encoding="utf-8"), hc.render_evidence_markdown())

    def test_the_list_names_every_check_and_tells_how_to_add_to_it(self):
        text = hc.render_evidence_markdown()
        for number, (title, *_rest) in enumerate(hc.CHECKS, 1):
            self.assertIn("## Check %d. %s" % (number, title), text)
        self.assertIn("--evidence", text)
        self.assertEqual(len(re.findall(r"^## Check ", text, re.M)), len(hc.CHECKS))


if __name__ == "__main__":
    unittest.main()
