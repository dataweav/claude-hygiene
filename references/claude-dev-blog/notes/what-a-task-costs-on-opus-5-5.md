---
title: What a task costs on Opus 5.5
url: https://claude.dev/blog/what-a-task-costs-on-opus-5-5/
author: Addy Osmani
published: 2026-09-25
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The article argues that the cost of a task depends on how many turns it takes, how often the cache hits, and how much output (including thinking) it produces, not just the per-token price. Opus 5.5 is cheaper per token than Opus 5, and the author estimates about 40% less per task on typical work, though that varies. It gives session habits (effort, model choice, compaction, subagent models) and tells readers to measure their own tasks with `/usage` and `/cost`.

## Key points
- List prices per million tokens: Opus 5.5 $4 input and $20 output, cache reads $0.20. Opus 5 is $5 and $25. Fable 5.1 is $10 and $50. Fast mode on Opus 5.5 is $8 and $40. Cache writes cost 1.25 times input (5 minute) or 2 times (1 hour). Batch is half price.
- Effort: `/effort medium` for well-scoped daily work, `/effort high` when medium stalls, `/effort low` for mechanical edits. Keep `xhigh` and `max` for work where a gain was measured. `/effort status` shows the current level.
- Changing effort mid-session keeps the cache on an API key or subscription, but clears it on Bedrock, Google Cloud or a gateway.
- Switch models with `/model`, which also saves the choice as the default. If xhigh fails twice on the same problem, move to Fable 5.1 after running `/compact`, then move back.
- Subagents for search and log reading can use `model: haiku` or `model: sonnet` in their definition. `CLAUDE_CODE_SUBAGENT_MODEL` applies one model to all subagents, but a model named in the definition overrides it. `opusplan` uses Opus in plan mode and Sonnet to carry out the plan; the author says to measure this first.
- Run `/claude-api prompt-audit` to find prompting anti-patterns in skills and CLAUDE.md. In one 44-ticket benchmark the model change cut cost about 18% and the audit cut a further 9%.
- Use `/usage` or `/cost` at the end of a task to check cache share, output versus input, and total input.
- Use `/clear` between unrelated tasks. Use `/compact` at a natural break with a note on what to keep. `/autocompact` sets when auto-compaction runs. `/rewind` returns to an earlier cached turn.
- Use `/mcp` to see connected servers and turn off unused ones. Keep CLAUDE.md under about 200 lines, since it loads every session.
- Cache lifetime is one hour on a subscription and five minutes on an API key or cloud provider. Example: at a 90% cache hit rate, a 40-turn run's input costs about $1.62 instead of $11.20 without cache.
- Agent teams use about 7 times the tokens of a standard session in plan mode.
- Run `claude update` for Opus 5.5 support (Claude Code v2.1.280 or later). Use `/feedback` if limits do not stretch as far as on Opus 5.

## Relevant to us
### Hygiene checks (things a script could detect in a Claude Code setup: CLAUDE.md, settings.json permissions, hooks, skills, agents, REVIEW.md, CI)
- Check CLAUDE.md line count against the roughly 200 line guide.
- Check subagent definitions for a `model` field, and flag subagents that run search or log work on the largest model.
- Check the MCP server list for servers that are configured but unused.

### Usage tracking (what to measure about skill/tool/agent use, cost, effort, review)
- Turns per task, cache hit rate, and output versus input tokens, taken from `/usage` output.
- Effort level and model per task, so cost and quality can be compared.
- Cost per task before and after prompt audits.

### Agent building (how to design agents, skills, subagents, interviews, routines, evals)
- Assign cheaper models to search and log-reading subagents.
- Clear context between unrelated tasks and compact at breaks with an explicit note on what to keep.
- Raise effort before changing models, and measure any model change on your own tasks first.
