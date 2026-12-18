---
title: Building effective agent automations
url: https://claude.dev/blog/building-effective-agent-automations/
author: Lance Martin and CJ Avilla (fetch summary; the metadata line lists CJ Avilla)
published: 2026-10-08
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The article walks through a reference "daily brief" agent built on Claude Managed Agents (beta). A scheduled agent reads Slack channels and GitHub pull requests, works out what is new since its last run, and posts a short brief to Slack. Its main lessons are to track progress with per-source bookmarks instead of fixed time windows, to report a failed read as a failure rather than a quiet day, to confirm a post before updating records, and to keep credentials, permissions and spending tightly limited.

## Key points
- The agent definition lives in agent.md and pins `model: claude-sonnet-5-5`. Built-in `web_search` and `web_fetch` are disabled, and the GitHub MCP server (`https://api.githubcopilot.com/mcp/`) is used with a read-only token and `permission_policy: type: always_allow`.
- deployment.md sets a cron schedule `"32 7 * * 1-5"` in `America/New_York`, a preferences memory store mounted read-only, and a state store mounted read-write.
- Budget is a `type: limit` with `max_list_cost` of `"500"` (cents, so $5.00). The advice is to start at 3 to 5 times a normal run's cost and then tighten. A run that hits the cap stops with `budget_reached`.
- Per-source bookmarks live in bookmarks.json (for example `"slack": "2026-09-14T13:02:11Z"`). The ledger of reported items is in ledger.md, and each run writes runs/<date>.md.
- If a source fails, keep its bookmark, write the brief from the other sources, and say so in the brief (for example "pull requests unavailable this run").
- A Slack post counts as sent only when the response has `"ok": true` and a message ts. Run records use the states "posting", then "posted" or "maybe posted". Bookmarks and ledger are updated only after confirmation.
- Before posting, check whether today's title is already in the channel, and re-check each item's live status. Keep the brief short and drop closed items.
- The Slack app is created from slack/manifest.yaml with bot scopes `channels:history` and `chat:write`. The vault credential `SLACK_BOT_TOKEN` is limited to `slack.com`.
- Test a deployment with `ant beta:deployments run --deployment-id <id>` instead of waiting for the schedule. Seed preferences with `scripts/seed-preferences.sh` before the first run.
- Preferences are re-read at the start of each run. If they cannot be read, the agent stops and says so.

## Relevant to us
### Hygiene checks (things a script could detect in a Claude Code setup: CLAUDE.md, settings.json permissions, hooks, skills, agents, REVIEW.md, CI)
- For any scheduled or unattended agent definition, check that a spend cap exists and is not unlimited.
- Flag MCP or tool permission policies set to always_allow on write-capable servers, and check that tokens used for read-only work are read-only.
- Check that agent definitions disable web tools they do not need.
- Check that memory or preference files the agent reads are not writable by the agent.

### Usage tracking (what to measure about skill/tool/agent use, cost, effort, review)
- Cost per scheduled run against the budget cap, and how often runs stop with `budget_reached`.
- Count of source reads that failed, separately from runs that found nothing new.
- Posts attempted versus posts confirmed by the destination.

### Agent building (how to design agents, skills, subagents, interviews, routines, evals)
- Use a bookmark or cursor per source instead of a fixed "last 24 hours" window.
- Make a failed read visible in the output rather than letting it look like an empty result.
- Update the agent's own state only after the side effect is confirmed.
- Re-read the user's preferences on every run, from a place the agent cannot edit.
