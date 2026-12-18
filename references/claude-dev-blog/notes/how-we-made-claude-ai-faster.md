---
title: How we made claude.ai 3x faster in two weeks
url: https://claude.dev/blog/how-we-made-claude-ai-faster/
author: Raymond Wang, Sam Attard and Issac G.
published: 2026-09-23
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
Over a two-week sprint in August 2026, a team used Claude in one Slack channel to make claude.ai and the Claude desktop app about 3 times faster. Claude found bottlenecks, built benchmarks, shipped fixes and watched deploys, while humans set goals and approved each change. The team merged more than 3,000 changes with no customer-facing incidents or rollbacks. The main lesson is that once something can be measured, Claude can optimize it, so finding new things to measure became the priority.

## Key points
- A channel-level standing brief covered deploy regression monitoring, telemetry accuracy, dashboards and proposing projects. The page does not name a settings file for it.
- The Datadog MCP server was used to analyze usage and pick high-impact user journeys. Each journey runs from a user interaction to the rendered result, with client and server work separated.
- Benchmarks were used as CI ratchets: each benchmark's number may only go down, PRs that raise it fail, and a daily job lowers the ceiling when the number drops. Benchmarks that do not correlate with wall-clock time were removed.
- Instruction counts were measured under Valgrind with `node --predictable` against a checked-in baseline. Browser metrics included React commits, V8 function call counts, layout and style recalculations, and DOM mutations.
- Feature flags were classified as kill switches or ramps and retired once safe. The team introduced nearly 200 and cleaned up more than half.
- Rollout order was employees first, then 1% of users, then everyone.
- Layout shift was found with the Layout Instability API. Average CLS per shift was about 0.008, well under the 0.1 "good" threshold, so existing monitoring missed it, yet 31% of page loads moved something after the page was usable.
- Results: fresh claude.ai load (p75) went from 3.1 s to 0.55 s, a new Claude Code session from 0.8 s to 0.3 s, and the geometric mean across 13 measurements was 3.1x.
- Specific findings included 6,900 hooks and 900 store subscriptions re-rendering on every keystroke, and a leftover `location.reload()` causing about half a million hidden reloads a day.

## Relevant to us
### Hygiene checks (things a script could detect in a Claude Code setup: CLAUDE.md, settings.json permissions, hooks, skills, agents, REVIEW.md, CI)
- Inventory feature flags in the repo and flag any kill-switch or ramp flag with no retirement plan.
- Check that CI benchmark or metric gates exist for performance-sensitive code and that a metric is tied to wall-clock or user-visible time.

### Usage tracking (what to measure about skill/tool/agent use, cost, effort, review)
- Track whether a metric agrees with what users experience, since a good-looking score can hide a real problem.
- Track how many changes land per day and whether any were rolled back.

### Agent building (how to design agents, skills, subagents, interviews, routines, evals)
- Give an agent a standing brief in its channel covering what to watch and what to propose.
- Set a measurable objective per task and let humans approve each change.
- Roll changes out in stages (employees, then a small slice, then everyone).
