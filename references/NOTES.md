# What the references say, and where this repo uses it

Our own short digest, written 2026-12-18, so nobody has to re-read the sources to see why a check or a
prompt says what it says. Each point names its source. Full page text is fetched with
`fetch_references.py` and stays on the machine that ran it (`references/<source>/pages/`, not committed);
`references/<source>/index.json` lists every page with its URL and fetch time.

## Sources

| Short name | Page | Date |
|---|---|---|
| Context rules | Anthropic (Thariq Shihipar), [The new rules of context engineering for Claude 5 generation models](https://claude.dev/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models/) | 2026-07-24 |
| Skills post | Anthropic (Thariq Shihipar), [Lessons from building Claude Code: How we use skills](https://claude.dev/blog/lessons-from-building-claude-code-how-we-use-skills/) | 2026-06-03 |
| Prompting doc | Anthropic, [Prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices) | no date shown, read 2026-12-18 |
| Opus 5 doc | Anthropic, [Prompting Claude Opus 5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5) | read 2026-12-18 |
| Academy | [Claude Academy](https://academy.claude.com/all), 324 resources listed, about 800 pages in its sitemap | read 2026-12-18 |

The full list of guidance URLs is `sources/model-guidance.txt`.

## Instructions (CLAUDE.md, rules, system prompts)

- Anthropic removed over 80% of Claude Code's system prompt for Claude 5 generation models with no
  measurable loss on its coding evaluations. Old rules overconstrained the model and clashed with each
  other, for example "leave documentation as appropriate" against "DO NOT add comments". (Context rules)
- Rules become judgement: "Write code that reads like the surrounding code" replaced a block of
  "Never ..." lines. (Context rules)
- Keep CLAUDE.md light: say briefly what the repo is for, spend most of it on gotchas, and leave out what
  Claude can see in the files. Move a process such as verification into a skill and point to it.
  (Context rules)
- Shouting is no longer needed: where you wrote "CRITICAL: You MUST use this tool when...", write "Use this
  tool when...". Give the reason instead of a bare NEVER. (Prompting doc)
- Remove over-prompting: lines such as "If in doubt, use [tool]" now cause overuse. (Prompting doc)
- Opus 5 checks its own work well; carried-over lines such as "double-check your answer" or "use a
  subagent to verify" cause over-verification, so remove them rather than reword them. (Opus 5 doc)
- `/doctor` in Claude Code rightsizes skills and CLAUDE.md files. (Context rules)

Used in: `hygiene_check.py` advisory items `a-shouting` and `a-overprompt` (not scored).

## Skills

- A skill is a folder, not just a Markdown file. SKILL.md is a hub that says which other files exist and
  when to read them. (Skills post; Context rules)
- Don't state the obvious; the gotchas section is the highest-signal part. Start with a few lines and
  one gotcha, and grow it from real failures. (Skills post)
- State the goal and the constraints, not every step. (Skills post)
- The description is for the model: say when to use the skill and include trigger phrases. (Skills post)
- Verification skills have had the most measurable effect on output quality. (Skills post)
- A PreToolUse hook can log skill use to find popular and under-triggering skills. (Skills post)

Used in: `rolepack/START.md` and `rolepack/INTERVIEW.md` (how a skill is drafted),
`usage-tracking/REPORT.md` (reading an unused skill as a description problem first).

## Tools and agents

- Teach tool use through the tool's interface (clear parameters and enums), not long examples, which
  narrow the model's exploration. (Context rules)
- Load context when it is needed: deferred tools found via ToolSearch, skills called when relevant.
  (Context rules)
- Newer models delegate to subagents readily. Delegate only large, independent, parallel work, never to
  re-check your own work. (Prompting doc; Opus 5 doc)
- For a narrow task, say so: "Deliver what was asked, at the scope intended." (Opus 5 doc)

Used in: `rolepack/START.md` (one agent first, subagents only for independent work).
