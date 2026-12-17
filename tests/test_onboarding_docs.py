import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAGES = [REPO / "ONBOARDING.md", REPO / "rolepack" / "START.md"]

# Copied from the Academy list that was read on 2026-12-17. Add a link here only after you have opened it.
ALLOWED = {
    "https://academy.claude.com/tutorials/getting-started-with-claude",
    "https://academy.claude.com/use-cases/explore-what-claude-can-do-for-you",
    "https://academy.claude.com/courses/claude-101",
    "https://academy.claude.com/tutorials/intro-to-projects",
    "https://academy.claude.com/tutorials/build-custom-artifacts-with-claude",
    "https://academy.claude.com/tutorials/teach-claude-your-way-of-working-using-skills",
    "https://academy.claude.com/tutorials/creating-your-first-skill",
    "https://academy.claude.com/tutorials/getting-started-with-connectors",
    "https://academy.claude.com/courses/introduction-to-agent-skills",
    "https://academy.claude.com/courses/claude-code-101",
    "https://academy.claude.com/courses/introduction-to-subagents",
    "https://academy.claude.com/tutorials/one-request-a-workflow-or-an-agent",
    "https://academy.claude.com/courses/building-effective-human-agent-teams",
    "https://academy.claude.com/courses/ai-fluency-framework-foundations",
    "https://academy.claude.com/tutorials/the-4-ds-of-ai-fluency-behavioral-indicators",
    "https://academy.claude.com/tutorials/writing-an-ai-diligence-statement",
}
URL = re.compile(r"https?://academy\.claude\.com[^\s)\]>\"'`]*")
LEVELS = ["L1", "L2", "L3", "L4"]


def text(path):
    return path.read_text(encoding="utf-8")


def level_blocks(source):
    parts = re.split(r"^### ", source, flags=re.M)[1:]
    return {p[:2]: p.split("\n## ", 1)[0] for p in parts}


class OnboardingDocsTest(unittest.TestCase):
    def test_every_academy_link_is_on_the_allowlist(self):
        for path in PAGES:
            urls = URL.findall(text(path))
            with self.subTest(file=path.name):
                self.assertTrue(urls)
                for url in urls:
                    self.assertIn(url.rstrip(".,;"), ALLOWED)

    def test_the_four_levels_are_present_in_order(self):
        source = text(REPO / "ONBOARDING.md")
        blocks = level_blocks(source)
        self.assertEqual(list(blocks), LEVELS)
        positions = [source.index("### " + level) for level in LEVELS]
        self.assertEqual(positions, sorted(positions))

    def test_each_level_has_at_most_two_academy_links_and_the_three_parts(self):
        for level, block in level_blocks(text(REPO / "ONBOARDING.md")).items():
            with self.subTest(level=level):
                self.assertLessEqual(len(URL.findall(block)), 2)
                self.assertGreaterEqual(len(URL.findall(block)), 1)
                for part in ("You can tell:", "Next step:", "Academy:"):
                    self.assertIn(part, block)

    def test_the_page_is_short(self):
        self.assertLess(len(text(REPO / "ONBOARDING.md").splitlines()), 130)

    def test_it_says_what_it_must_say_once(self):
        source = text(REPO / "ONBOARDING.md")
        self.assertEqual(source.count("2026-12-17"), 1)
        self.assertIn("ladder", source)
        self.assertIn("Nobody needs L4", source)
        self.assertIn("not ours", source)
        for part in ("--weekly --name <name> --weekly-dir <shared folder>", "--team <shared folder>",
                     "usage-tracking/report.py", "usage-tracking/REPORT.md", "rolepack/START.md",
                     "Delegation, Description, Discernment and Diligence", "Diligence signal"):
            self.assertIn(part, source)
        self.assertNotIn("69", source)
        self.assertNotIn("\u2014", source)


if __name__ == "__main__":
    unittest.main()
