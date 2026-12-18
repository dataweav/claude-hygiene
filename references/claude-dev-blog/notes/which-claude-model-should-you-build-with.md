---
title: Which Claude model should you build with? Fable, Opus, Sonnet, or Haiku
url: https://claude.dev/blog/which-claude-model-should-you-build-with/
author: Addy Osmani
published: 2026-11-09
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The post offers a task-by-task guide to choosing among Fable 5.2, Opus 5.5, Sonnet 5.5 and Haiku 5.5. It recommends Opus 5.5 at `medium` effort as the default and tells readers to raise effort before moving up a model. It gives per-million-token prices and a subagent file example. It also lists API compatibility changes to check before migrating, and says to measure cost per completed task on your own work.

## Key points
- Default start: Opus 5.5 at `medium` effort, which is the Claude Code default. Haiku 5.5 suits classification, routing, tagging, high-volume extraction and some subagents. Sonnet 5.5 suits well-scoped coding (start at `medium`, then `high`). Fable 5.2 suits major refactors, architecture, deep research and quantitative work.
- Prices per million input/output tokens: Haiku $0.10/$0.50 up to 100K prompt tokens, Sonnet $2/$10, Opus $4/$20, Fable $8/$40.
- Effort before model: verify with tests or scripts, raise effort one level, then move up a model.
- On a SWE-bench Pro subset, Opus 5.5 at `low` with failures re-run at `high` passed about 97% for roughly $0.17 per task. Running everything at `high` passed 95.3% for $0.29.
- Subagent file: `.claude/agents/log-reader.md` with frontmatter `name: log-reader`, `tools: Read, Grep, Glob, Bash` and `model: haiku`.
- Settings: `CLAUDE_CODE_SUBAGENT_MODEL` sets the default subagent model. `ANTHROPIC_DEFAULT_HAIKU_MODEL` pins the haiku alias. Define your own `Explore` subagent with `model: haiku` to keep it cheap.
- Commands: `/effort status`, `/model`, `/compact` before a switch, and `/usage` for cost.
- `tool_choice` set to `any` or `tool` returns a 400 error on Sonnet 5.5, Opus 5.5 and Fable 5.2. Use `auto` with `strict: true`.
- Replace `budget_tokens` with an effort level when moving from Haiku 4.5 to 5.5. Drop non-default `temperature`, `top_p` and `top_k`.
- Haiku alias: with Claude Code v2.1.293 or later it resolves to Haiku 5.5 on the Anthropic API, but still resolves to Haiku 4.5 on Bedrock, Google Cloud, Microsoft Foundry and Claude Platform on AWS.

## Relevant to us
### Hygiene checks
- Check `.claude/agents/*.md` frontmatter: model, tools list, and a description that says when to use it.
- Check settings for `CLAUDE_CODE_SUBAGENT_MODEL` and `ANTHROPIC_DEFAULT_HAIKU_MODEL`, and whether a custom `Explore` agent exists.
- Check the Claude Code version against v2.1.293 if the haiku alias matters.
- Scan API code for `tool_choice` set to `any` or `tool` on the 5.5 models, and for `budget_tokens`.

### Usage tracking
- Track cost per completed task, not per call, and the effort level used per task type.
- Track which model each subagent uses, and cache-write cost after a model switch.
- Use `/usage` output to track spend by model over time.

### Agent building
- Start each task at the lowest effort that passes checks, then raise effort, then the model.
- Re-run only failed cases at higher effort rather than running everything at high.
- Compare each candidate at two or three effort levels, and keep a multi-model setup only if it beats every single-model option.
