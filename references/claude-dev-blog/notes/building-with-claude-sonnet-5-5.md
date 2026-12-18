---
title: Building with Claude Sonnet 5.5
url: https://claude.dev/blog/building-with-claude-sonnet-5-5/
author: Addy Osmani
published: 2026-09-28
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
Sonnet 5.5 is a faster, more token-efficient upgrade over Sonnet 5. Its per-token price is unchanged, but it usually needs fewer tokens, so most work costs up to 30% less. The article suggests it for well-scoped everyday coding, document and slide work, and repeated agent tasks, and Opus 5.5 for complex, long-horizon judgment work. Most of the page is a migration checklist of API parameters that now fail or change.

## Key points
- Model ID is `claude-sonnet-5-5`. Pricing is $2 input, $10 output per million tokens, cache read $0.20, cache write $2.50 (5 minute) or $4 (1 hour). US-only inference (`inference_geo: "us"`) costs 1.1 times as much.
- Thinking is on by default, so read the reply by block type (`if block.type == "text"`) rather than `content[0].text`.
- Effort levels are low, medium, high, xhigh and max. The API defaults to `high` and Claude Code to `medium`. Set it with `output_config={"effort": "medium"}`.
- Output is up to 128k tokens (300k in Message Batches with the `output-300k-2026-03-24` beta header). Thinking counts toward `max_tokens`.
- `thinking={"type": "disabled"}` now returns 400. Use `thinking={"type": "between_tools"}`, which works only at low, medium and high effort.
- `tool_choice` of `any` or `tool` returns 400. Use `tool_choice={"type": "auto"}` with `"strict": true` on each tool and `additionalProperties: False` on every object.
- `computer_20251124` returns 400 on the Claude API and Google Cloud. Use `computer_toolset_20260801`, drop the `computer-use-2025-11-24` beta header, and set `eager_input_streaming: true` on each tool.
- Sonnet 5.5 as executor accepts only Opus 5.5, Opus 5 and Sonnet 5.5 as advisors.
- Refusals return HTTP 200 with `stop_reason: "refusal"`, with `stop_details` categories `cyber`, `bio`, `frontier_llm`, `reasoning_extraction` and `general_harms`.
- Suggested system-prompt text asks the model to run a real check (tests, type-checker, build, or the changed command) before reporting code as done, and to say which check it could not run.
- In Claude Code from v2.1.284, the `sonnet` alias resolves to Sonnet 5.5. Switch with `/model sonnet`. Migrate a project with `/claude-api migrate this project to claude-sonnet-5-5`.
- Re-run the effort sweep and remove Sonnet 5 workarounds (refusal steering, retry shims, "do not be lazy" text) before relying on the new model.

## Relevant to us
### Hygiene checks (things a script could detect in a Claude Code setup: CLAUDE.md, settings.json permissions, hooks, skills, agents, REVIEW.md, CI)
- Scan skills, agents and CLAUDE.md for old workaround text such as "do not be lazy" or refusal-steering lines left over from Sonnet 5.
- Scan code and config for `content[0].text`, `tool_choice` set to `any` or `tool`, `thinking` set to `disabled`, and the old computer-use beta header.
- Check that the model alias or ID in agent and skill definitions matches the intended model.

### Usage tracking (what to measure about skill/tool/agent use, cost, effort, review)
- Effort level used per call or per agent, and tokens used per task before and after the switch.
- Cache hit rate, since changing top-level effort between requests invalidates the cache.
- Refusal counts broken down by `stop_details` category.

### Agent building (how to design agents, skills, subagents, interviews, routines, evals)
- Run an effort sweep against an eval before picking a default effort.
- Put a "run a real check before reporting done" instruction in agent system prompts, especially at low effort.
- Use strict tool schemas with `additionalProperties: False` so tool inputs are validated.
