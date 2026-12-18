"""The reference fetcher turns pages into Markdown and lists sources without the network."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "references"))
import fetch_references as fr  # noqa: E402

PAGE = """<html><head><title>Intro to Projects | Claude Academy</title><script>x=1</script></head>
<body><nav>Menu <a href="/all">All</a></nav><main><h1>Intro to Projects</h1>
<p>Projects keep <b>context</b> across chats. See <a href="/tutorials/memory">memory</a>.</p>
<ul><li>Upload files</li><li>Write instructions</li></ul><pre>line 1
  line 2</pre><footer>Legal</footer></main></body></html>"""


class ExtractTest(unittest.TestCase):
    def test_markdown(self):
        title, text = fr.html_to_markdown(PAGE, "https://academy.claude.com/tutorials/intro-to-projects")
        self.assertEqual(title, "Intro to Projects | Claude Academy")
        self.assertIn("# Intro to Projects", text)
        self.assertIn("[memory](https://academy.claude.com/tutorials/memory)", text)
        self.assertIn("- Upload files", text)
        self.assertIn("line 1\n  line 2", text)
        for gone in ("Menu", "Legal", "x=1"):
            self.assertNotIn(gone, text)

    def test_kind_and_slug(self):
        self.assertEqual(fr.kind_for("https://academy.claude.com/courses/claude-code-101/subagents"), "lesson")
        self.assertEqual(fr.kind_for("https://academy.claude.com/courses/claude-code-101"), "course")
        self.assertEqual(fr.kind_for("https://academy.claude.com/use-cases/build-financial-models"), "use-case")
        self.assertEqual(fr.slug_for("https://academy.claude.com/courses/a/b"), "courses__a__b")
        self.assertTrue(fr.slug_for("https://claude.dev/blog/x/").startswith("claude.dev__"))

    def test_source_lists(self):
        guidance = fr.read_source("model-guidance")
        self.assertGreaterEqual(len(guidance), 10)
        self.assertTrue(all(url.startswith("https://") for url in guidance))
        text = (ROOT / "references" / "sources" / "academy.txt").read_text(encoding="utf-8")
        self.assertIn("sitemap: https://academy.claude.com/sitemap.xml", text)

    def test_transcript(self):
        page = '<head><link rel="modulepreload" crossorigin href="/assets/c/transcripts/x.md-ab.js"></head>'
        self.assertEqual(fr.transcript_links(page, "https://academy.claude.com/courses/a/x"),
                         ["https://academy.claude.com/assets/c/transcripts/x.md-ab.js"])
        module = 'var e=`# X\n\nSay \\`hi\\` and pay \\${5}.\n`;export{e as default};'
        self.assertEqual(fr.transcript_text(module), "# X\n\nSay `hi` and pay ${5}.")
        self.assertEqual(fr.transcript_text("export{}"), "")
        lesson = 'var n=t(),r=`# Hi\n\nWelcome.\n`;f(c,{youtubeId:"x",transcript:r,children:`body`});f(c,{transcript:n})'
        self.assertEqual(fr.lesson_transcripts(lesson), ["# Hi\n\nWelcome."])
        both = '<link rel="modulepreload" href="/a/lessons/01-x/index-1.js"><link rel="modulepreload" href="/a/b.js">'
        self.assertEqual(fr.transcript_links(both, "https://academy.claude.com/x"),
                         ["https://academy.claude.com/a/lessons/01-x/index-1.js"])

    def test_exclude_translations(self):
        academy = (ROOT / "references" / "sources" / "academy.txt").read_text(encoding="utf-8")
        pattern = re.compile(academy.split("exclude:", 1)[1].splitlines()[0].strip())
        self.assertTrue(pattern.search("https://academy.claude.com/zh-CN/courses/a"))
        self.assertTrue(pattern.search("https://academy.claude.com/de"))
        self.assertFalse(pattern.search("https://academy.claude.com/courses/design-basics"))

    def test_pages_not_committed(self):
        self.assertIn("*/pages/", (ROOT / "references" / ".gitignore").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
