---
title: The new rules of context engineering for Claude 5 generation models
url: https://claude.dev/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models/
author: Thariq Shihipar
published: 2026-07-24
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
An Engineering article arguing that context-engineering habits built for older Claude models (heavy rules, many examples, everything stated upfront) now overconstrain newer ones. Anthropic reports removing over 80% of Claude Code's system prompt for Claude Opus 5 and Claude Fable 5 with no measurable loss on coding evals. The recommended replacements are judgement over rules, interfaces over examples, progressive disclosure, short tool descriptions, auto-memory, and rich references. It ends by advising readers to simplify system prompts, skills and CLAUDE.md, using `/doctor`.

## Key points
- Run `/doctor` in Claude Code (also called `claude doctor` in the page) to rightsize skills and CLAUDE.md files.
- Anthropic removed over 80% of the Claude Code system prompt for Opus 5 and Fable 5, with no measurable coding-eval loss.
- The TodoWrite tool description went from about 9,100 characters to a short one; status enum is `pending`, `in_progress`, `completed`, with one rule: only one task `in_progress` at a time.
- Keep CLAUDE.md lightweight; spend its tokens on codebase gotchas, not facts Claude can see in the repo. Briefly say what the repo is for.
- Split long skills into multiple files and load them with progressive disclosure; reference verification skills from CLAUDE.md.
- Use `@` mentions for specs, HTML mockups and codebases; prefer code-based references over prose or screenshots.
- Auto-memory replaces the older `#` hotkey memory writes.
- Other named items: ToolSearch (deferred tool loading), HTML artifacts, rubrics with verifier agents, dynamic workflows.

## Relevant to us
### Hygiene checks
- Measure CLAUDE.md size and flag files that are long on facts Claude can read from the repo.
- Measure SKILL.md and skill file sizes; flag skills that are not split into referenced files.
- Check for a CLAUDE.md reference to any verification skill that does not exist.

### Usage tracking
- Track token size of the system prompt, CLAUDE.md and skill loads per session.
- Track whether deferred tool loading (ToolSearch) is used or whether tools are loaded eagerly.

### Agent building
- Prefer judgement-based instructions over strict rules; keep hard rules for high-stakes areas only.
- Keep tool descriptions short; use progressive disclosure for references.
