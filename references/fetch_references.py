#!/usr/bin/env python3
"""Download reference pages (Claude Academy, Anthropic guidance) as Markdown for later reuse.

Usage:
    python3 references/fetch_references.py academy            # every page in the Academy sitemap
    python3 references/fetch_references.py model-guidance     # the URLs in sources/model-guidance.txt
    python3 references/fetch_references.py academy --limit 5  # try a few first
    python3 references/fetch_references.py academy --skip-existing

Each source is a list in references/sources/<name>.txt: one URL per line, or a line
"sitemap: <url>" that expands to every <loc> in that sitemap. A line "exclude: <regex>"
drops every URL that the regex matches (for example the translated copies of each page).
'#' starts a comment.

Academy lessons load their video transcript from JavaScript: either a module of its own (a
<link rel="modulepreload"> under /transcripts/) or a string inside the lesson module (under
/lessons/) that the video takes as transcript=. The fetcher adds that text under "## Transcript".

Writes, next to this script:
    <name>/pages/<slug>.md   full text with a header (url, title, fetched_at, sha256). Not committed.
    <name>/index.json        one row per URL: url, title, kind, file, fetched_at, sha256, chars, status.

Standard library only. It honours robots.txt, waits between requests (--delay, default 1 s)
and sends a plain client name. Pages are someone else's content: they stay on this machine.
"""

import argparse
import datetime
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
USER_AGENT = "claude-hygiene-reference-fetch/1.0"
THIN_CHARS = 400

_SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "button", "iframe", "template"}
_BLOCK = {"p", "div", "section", "article", "main", "ul", "ol", "table", "tr", "blockquote", "figure", "dl"}
_HEAD = {"h1": "#", "h2": "##", "h3": "###", "h4": "####", "h5": "#####", "h6": "######"}


class _Extract(HTMLParser):
    """HTML to plain Markdown. Keeps headings, paragraphs, list items, links and code blocks."""

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.out = []
        self.skip = 0
        self.pre = 0
        self.title = ""
        self.in_title = False
        self.href = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in _SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = True
        elif tag in _HEAD:
            self.out.append("\n\n%s " % _HEAD[tag])
        elif tag == "li":
            self.out.append("\n- ")
        elif tag == "br":
            self.out.append("\n")
        elif tag == "pre":
            self.pre += 1
            self.out.append("\n\n```\n")
        elif tag == "code" and not self.pre:
            self.out.append("`")
        elif tag == "a":
            href = attrs.get("href") or ""
            self.href.append(urllib.parse.urljoin(self.base, href) if href and not href.startswith("#") else "")
            if self.href[-1]:
                self.out.append("[")
        elif tag in ("td", "th"):
            self.out.append(" | ")
        elif tag in _BLOCK:
            self.out.append("\n\n")

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = False
        elif tag in _HEAD:
            self.out.append("\n\n")
        elif tag == "pre":
            self.pre = max(0, self.pre - 1)
            self.out.append("\n```\n\n")
        elif tag == "code" and not self.pre:
            self.out.append("`")
        elif tag == "a" and self.href:
            href = self.href.pop()
            if href:
                self.out.append("](%s)" % href)
        elif tag in _BLOCK:
            self.out.append("\n\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.skip:
            return
        self.out.append(data if self.pre else re.sub(r"\s+", " ", data))

    def text(self):
        raw = "".join(self.out)
        lines = [line.rstrip() for line in raw.splitlines()]
        lines = [line for line in lines if not re.fullmatch(r"\s*(#{1,6}|-|\|)\s*", line)]
        text = "\n".join(lines)
        text = re.sub(r"\[\s*\]\([^)]*\)", "", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()


def _main_part(page):
    """The <main> or <article> part of a page when it has one, else the <body>, else the page."""
    for tag in ("main", "article", "body"):
        match = re.search(r"<%s\b[^>]*>(.*)</%s>" % (tag, tag), page, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1)
    return page


def html_to_markdown(page, url):
    """(title, markdown) for one HTML page."""
    head = _Extract(url)
    head.feed(page[: page.lower().find("</head>") + 7] if "</head>" in page.lower() else "")
    title = html.unescape(head.title).strip()
    body = _Extract(url)
    body.feed(_main_part(page))
    text = body.text()
    if not title:
        match = re.search(r"^# (.+)$", text, re.MULTILINE)
        title = match.group(1).strip() if match else ""
    return title, text


def slug_for(url):
    parts = urllib.parse.urlsplit(url)
    path = parts.path.strip("/") or "index"
    slug = re.sub(r"[^A-Za-z0-9._-]+", "__", path)
    if parts.netloc and not parts.netloc.endswith("academy.claude.com"):
        slug = re.sub(r"[^A-Za-z0-9.-]+", "-", parts.netloc) + "__" + slug
    return slug[:180]


def kind_for(url):
    path = urllib.parse.urlsplit(url).path.strip("/").split("/")
    if not path or not path[0]:
        return "home"
    if path[0] == "courses":
        return "lesson" if len(path) > 2 else "course"
    return {"tutorials": "tutorial", "use-cases": "use-case", "collections": "collection", "products": "product",
            "blog": "blog", "docs": "docs", "engineering": "engineering", "resources": "article"}.get(path[0], path[0])


_TRANSCRIPT_LINK = re.compile(r'<link\b[^>]*rel="modulepreload"[^>]*href="([^"]*/(?:transcripts|lessons)/[^"]*\.js)"',
                              re.IGNORECASE)
_TEMPLATE = r"=\s*`((?:[^`\\]|\\.)*)`"


def transcript_links(page, url):
    """Absolute URLs of the transcript and lesson modules that a lesson page preloads."""
    return [urllib.parse.urljoin(url, html.unescape(href)) for href in _TRANSCRIPT_LINK.findall(page)]


def _unescape_js(text):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text, flags=re.DOTALL).strip()


def transcript_text(module):
    """The Markdown string that a transcript module exports, or "" when it has none."""
    match = re.search(_TEMPLATE, module, re.DOTALL)
    return _unescape_js(match.group(1)) if match else ""


def lesson_transcripts(module):
    """The transcript strings defined inside a lesson module (a video's transcript:<name> argument)."""
    texts = []
    for name in dict.fromkeys(re.findall(r"\btranscript:([A-Za-z_$][\w$]*)", module)):
        match = re.search(r"(?<![\w$.])%s%s" % (re.escape(name), _TEMPLATE), module, re.DOTALL)
        if match:
            texts.append(_unescape_js(match.group(1)))
    return texts


def get(url, timeout=30):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xml"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.geturl(), response.read().decode(charset, errors="replace")


def sitemap_urls(url):
    _final, body = get(url)
    root = ET.fromstring(body.encode("utf-8"))
    urls = [el.text.strip() for el in root.iter() if el.tag.endswith("loc") and el.text]
    if root.tag.endswith("sitemapindex"):
        nested = []
        for child in urls:
            nested += sitemap_urls(child)
        return nested
    return urls


def read_source(name):
    path = HERE / "sources" / ("%s.txt" % name)
    if not path.is_file():
        raise SystemExit("No source list %s" % path)
    urls, excludes = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        line = stripped if stripped.startswith(("sitemap:", "exclude:")) else line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("exclude:"):
            excludes.append(re.compile(line.split(":", 1)[1].strip()))
        elif line.startswith("sitemap:"):
            urls += sitemap_urls(line.split(":", 1)[1].strip())
        else:
            urls.append(line)
    seen, unique = set(), []
    for url in urls:
        if any(pattern.search(url) for pattern in excludes):
            continue
        if url not in seen:
            seen.add(url)
            unique.append(url)
    return unique


_ROBOTS = {}


def allowed(url):
    parts = urllib.parse.urlsplit(url)
    root = "%s://%s" % (parts.scheme, parts.netloc)
    if root not in _ROBOTS:
        parser = urllib.robotparser.RobotFileParser(root + "/robots.txt")
        try:
            _final, body = get(root + "/robots.txt")
            parser.parse(body.splitlines())
        except urllib.error.HTTPError as error:
            parser = None if error.code >= 404 or error.code == 403 else parser
        except (OSError, ValueError):
            parser = None
        _ROBOTS[root] = parser
    parser = _ROBOTS[root]
    return True if parser is None else parser.can_fetch(USER_AGENT, url)


def fetch_one(url, out_dir, now):
    row = {"url": url, "kind": kind_for(url), "fetched_at": now}
    if not allowed(url):
        row["status"] = "robots-disallowed"
        return row
    try:
        final, page = get(url)
    except urllib.error.HTTPError as error:
        row["status"] = "http-%d" % error.code
        return row
    except (urllib.error.URLError, OSError, ValueError) as error:
        row["status"] = "error: %s" % str(error)[:120]
        return row
    title, text = html_to_markdown(page, final)
    for link in transcript_links(page, final):
        if not allowed(link):
            continue
        try:
            module = get(link)[1]
        except (urllib.error.URLError, OSError, ValueError):
            continue
        found = lesson_transcripts(module) if "/lessons/" in link else [transcript_text(module)]
        for extra in filter(None, found):
            row["transcripts"] = row.get("transcripts", 0) + 1
            text += "\n\n## Transcript\n\n" + re.sub(r"^# .*\n+", "", extra)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    slug = slug_for(url)
    file = out_dir / "pages" / (slug + ".md")
    file.parent.mkdir(parents=True, exist_ok=True)
    header = "---\ntitle: %s\nurl: %s\nfinal_url: %s\nfetched_at: %s\nsha256: %s\n---\n\n" % (
        json.dumps(title), url, final, now, digest)
    file.write_text(header + text + "\n", encoding="utf-8")
    row.update({"title": title, "file": "pages/%s.md" % slug, "sha256": digest, "chars": len(text),
                "status": "thin" if len(text) < THIN_CHARS else "ok"})
    if final != url:
        row["final_url"] = final
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", help="name of a list in references/sources/, e.g. academy or model-guidance")
    parser.add_argument("--limit", type=int, default=0, help="fetch only the first N URLs")
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between requests (default 1)")
    parser.add_argument("--skip-existing", action="store_true", help="keep pages already in the index with status ok")
    parser.add_argument("--out", default="", help="folder to write to (default references/<source>)")
    args = parser.parse_args(argv)

    out_dir = Path(args.out) if args.out else HERE / args.source
    out_dir.mkdir(parents=True, exist_ok=True)
    index_path = out_dir / "index.json"
    old = {}
    if index_path.is_file():
        try:
            old = {row["url"]: row for row in json.loads(index_path.read_text(encoding="utf-8"))["pages"]}
        except (ValueError, KeyError, TypeError):
            old = {}
    urls = read_source(args.source)
    if args.limit:
        urls = urls[: args.limit]
    rows = []
    for number, url in enumerate(urls, 1):
        kept = old.get(url)
        if args.skip_existing and kept and kept.get("status") == "ok" and (out_dir / kept.get("file", "")).is_file():
            rows.append(kept)
            continue
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        row = fetch_one(url, out_dir, now)
        rows.append(row)
        print("[%d/%d] %s %s" % (number, len(urls), row["status"], url), flush=True)
        time.sleep(args.delay)
    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    index = {"source": args.source, "generated_at": rows[-1]["fetched_at"] if rows else "", "counts": counts,
             "pages": sorted(rows, key=lambda row: row["url"])}
    index_path.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(counts))
    return 0 if rows and counts.get("ok", 0) else 1


if __name__ == "__main__":
    sys.exit(main())
