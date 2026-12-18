# claude.dev blog: our notes

Every article on Anthropic's [claude.dev blog](https://claude.dev/blog/) as of 2026-12-18: 24 articles, listed from
[the sitemap](https://claude.dev/sitemap.xml) (the blog page shows 10 and loads the rest by script).

**What is here.** One notes file per article in `notes/`: title, link, author, date, a summary, the concrete
advice, and what it means for our hygiene checks, usage tracking and agent building. They were written on
2026-12-18 from WebFetch answers, which are model summaries of each page, not the page text, so treat a detail
as a pointer and check it on the page before you rely on it. Quotes are short and come from those summaries.
The notes for the Dec 16 best-practices post were checked in three passes; the others in one.

**Full text.** This cloud container cannot reach claude.dev, so no full page is committed (Anthropic's text stays
on their site). Once PR 7's fetcher is on main, fetch the full pages on a Mac with:

```sh
cp references/claude-dev-blog/urls.txt references/sources/claude-dev-blog.txt
python3 references/fetch_references.py claude-dev-blog
```

Pages land in `references/claude-dev-blog/pages/` (ignored by git) and `index.json` (committed) lists each URL
with its fetch time. We did not run the setup prompt at the end of the best-practices post.

**Used in:** `hygiene_check.py` (the `PRACTICE_INFO` advisory items), `usage-tracking/report.py` (cache hit
rate, bypass-mode signal), and `AGENT_KIT_FINDINGS.md` (suggested changes to the agent kit).

| Published | Article | Author | Notes |
| :- | :- | :- | :- |
| 2026-12-16 | [Rethinking Claude Code best practices](https://claude.dev/blog/rethinking-claude-code-best-practices/) | Lydia Hallie | [notes](notes/rethinking-claude-code-best-practices.md) |
| 2026-12-08 | [Unhobbling agent harnesses](https://claude.dev/blog/unhobbling-agent-harnesses/) | Lance Martin | [notes](notes/unhobbling-agent-harnesses.md) |
| 2026-12-08 | [Our PRs doubled every 45 days. Here's how code review kept up.](https://claude.dev/blog/our-prs-doubled-every-45-days/) | Mohamed Hegazy | [notes](notes/our-prs-doubled-every-45-days.md) |
| 2026-11-24 | [A practical guide to shipping with Claude Code](https://claude.dev/blog/the-work-after-you-open-a-pr/) | Addy Osmani | [notes](notes/the-work-after-you-open-a-pr.md) |
| 2026-11-17 | [Using a "chaos loop" to harden the Claude Docs launch: 60 server errors across billions of requests](https://claude.dev/blog/chaos-loop-claude-docs-launch/) | Vivek Nair | [notes](notes/chaos-loop-claude-docs-launch.md) |
| 2026-11-16 | [How the Claude Code team thinks about verification](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/) | Addy Osmani | [notes](notes/how-the-claude-code-team-thinks-about-verification.md) |
| 2026-11-09 | [Which Claude model should you build with? Fable, Opus, Sonnet, or Haiku](https://claude.dev/blog/which-claude-model-should-you-build-with/) | Addy Osmani | [notes](notes/which-claude-model-should-you-build-with.md) |
| 2026-11-09 | [Safely scaling multi-agent teams with Claude Fable 5.2](https://claude.dev/blog/safely-scaling-multi-agent-teams-with-fable-5-2/) | Barry Zhang, Tianyi Peng, Elle Najt, Keller Scholl, Lance Martin | [notes](notes/safely-scaling-multi-agent-teams-with-fable-5-2.md) |
| 2026-10-15 | [How the Claude Code team does code review](https://claude.dev/blog/solving-code-review-at-anthropic/) | Addy Osmani, Morgan Westlee Lunt, Qing Wang | [notes](notes/solving-code-review-at-anthropic.md) |
| 2026-10-08 | [Building effective agent automations](https://claude.dev/blog/building-effective-agent-automations/) | Lance Martin and CJ Avilla | [notes](notes/building-effective-agent-automations.md) |
| 2026-10-06 | [Claude Code in the cloud: a field guide to cloud sessions](https://claude.dev/blog/claude-code-in-the-cloud/) | Addy Osmani | [notes](notes/claude-code-in-the-cloud.md) |
| 2026-10-01 | [Getting started with Claude Code mods](https://claude.dev/blog/getting-started-with-claude-code-mods/) | Addy Osmani | [notes](notes/getting-started-with-claude-code-mods.md) |
| 2026-09-28 | [Building with Claude Sonnet 5.5](https://claude.dev/blog/building-with-claude-sonnet-5-5/) | Addy Osmani | [notes](notes/building-with-claude-sonnet-5-5.md) |
| 2026-09-28 | [Automating eval design and hillclimbing with Claude](https://claude.dev/blog/automating-eval-design-and-hillclimbing/) | Lance Martin | [notes](notes/automating-eval-design-and-hillclimbing.md) |
| 2026-09-25 | [What a task costs on Opus 5.5](https://claude.dev/blog/what-a-task-costs-on-opus-5-5/) | Addy Osmani | [notes](notes/what-a-task-costs-on-opus-5-5.md) |
| 2026-09-25 | [Using Claude Code: Spending your effort](https://claude.dev/blog/spending-your-effort/) | Thariq Shihipar | [notes](notes/spending-your-effort.md) |
| 2026-09-23 | [How we made claude.ai 3x faster in two weeks](https://claude.dev/blog/how-we-made-claude-ai-faster/) | Raymond Wang, Sam Attard and Issac G. | [notes](notes/how-we-made-claude-ai-faster.md) |
| 2026-09-22 | [Getting the most out of Opus 5.5 in Claude and Claude Code](https://claude.dev/blog/getting-the-most-out-of-opus-5-5/) | Addy Osmani | [notes](notes/getting-the-most-out-of-opus-5-5.md) |
| 2026-07-24 | [The new rules of context engineering for Claude 5 generation models](https://claude.dev/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models/) | Thariq Shihipar | [notes](notes/the-new-rules-of-context-engineering-for-claude-5-generation-models.md) |
| 2026-06-03 | [Lessons from building Claude Code: How we use skills](https://claude.dev/blog/lessons-from-building-claude-code-how-we-use-skills/) | Thariq Shihipar | [notes](notes/lessons-from-building-claude-code-how-we-use-skills.md) |
| 2026-06-02 | [A harness for every task: dynamic workflows in Claude Code](https://claude.dev/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code/) | Thariq Shihipar and Sid Bidasaria | [notes](notes/a-harness-for-every-task-dynamic-workflows-in-claude-code.md) |
| 2026-05-20 | [Using Claude Code: The unreasonable effectiveness of HTML](https://claude.dev/blog/using-claude-code-the-unreasonable-effectiveness-of-html/) | Thariq Shihipar | [notes](notes/using-claude-code-the-unreasonable-effectiveness-of-html.md) |
| 2026-04-30 | [Lessons from building Claude Code: Prompt caching is everything](https://claude.dev/blog/lessons-from-building-claude-code-prompt-caching-is-everything/) | Thariq Shihipar | [notes](notes/lessons-from-building-claude-code-prompt-caching-is-everything.md) |
| 2026-04-10 | [Seeing like an agent: how we design tools in Claude Code](https://claude.dev/blog/seeing-like-an-agent/) | Thariq Shihipar | [notes](notes/seeing-like-an-agent.md) |
