---
title: Lessons from building Claude Code: Prompt caching is everything
url: https://claude.dev/blog/lessons-from-building-claude-code-prompt-caching-is-everything/
author: Thariq Shihipar
published: 2026-04-30
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
An Engineering article on how Claude Code is built around prompt caching, which cuts cost and latency and supports rate limits. Caching is prefix-based, so static content goes first and dynamic content last. Changes to the system prompt, tool set or model invalidate the cache, so the article recommends putting updates in messages, keeping tools fixed (using plan-mode and tool-search deferral), using subagents for model switches, and using cache-safe forking for compaction. It closes with five lessons, including monitoring cache hit rate like uptime.

## Key points
- Order the prompt static-first: system prompt and tools (globally cached), then CLAUDE.md (cached per project), then session context (cached per session), then conversation messages.
- Pass updated info in messages, not by editing the system prompt; Claude Code wraps it in a `<system-reminder>` tag.
- Don't switch models mid-session; for a cheaper model use a subagent. Explore agents use Haiku.
- Keep the tool set fixed: model plan mode with `EnterPlanMode` and `ExitPlanMode`; defer MCP tools with `defer_loading: true` stubs instead of removing them.
- For compaction, reuse the parent's exact system prompt, context and tool definitions, then append the compaction prompt; reserve a compaction buffer in the window.
- Alert on prompt cache hit rate and treat cache breaks as incidents; a few points of miss rate can significantly change cost and latency.
- Example figure: a cache-hit compaction call costs one tenth the price and returns a summary of about 20k tokens (100k-token Opus conversation).

## Relevant to us
### Hygiene checks
- Check that CLAUDE.md and session-level content are not edited mid-session in ways that alter the static prefix.
- Check that MCP servers are declared with deferred loading rather than changing the tool list per session.
- Flag settings that switch models mid-session in long-running setups.

### Usage tracking
- Track prompt cache hit rate per session and per agent; alert on drops.
- Track cost per session, and the share of cost from compaction calls.

### Agent building
- Put stable instructions and tool definitions first in any custom agent prompt; put per-turn data last.
- Use a subagent (not a model switch) for cheaper sub-tasks.
- Design state transitions as tools rather than adding or removing tools mid-run.
