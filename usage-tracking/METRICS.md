# Which numbers Claude shows, and which ones we collect ourselves

Claude's Team admin pages show how a team uses Claude and Claude Code. This page lists each number, where Claude shows it, and whether our own hook and report can give you the same number from your own machines, so you do not have to wait for someone to share a screen.

The sources were read on 2026-12-17 and 18. They are Anthropic's pages and may change. We did not check them against a live Team account.

- https://code.claude.com/docs/en/analytics
- https://support.claude.com/en/articles/12883420-view-usage-analytics-for-team-and-enterprise-plans
- https://platform.claude.com/docs/en/manage-claude/claude-code-analytics-api
- https://code.claude.com/docs/en/monitoring-usage
- https://code.claude.com/docs/en/costs

**How exact is it?** Exact means we count it as recorded. Approximate means we count it from Claude Code's session files, whose format Anthropic calls internal, so it can be off. Estimate means we multiply by prices you give us. Not possible means a Claude Code hook cannot see it.

**Not yet checked on a real machine.** The session numbers have been tested with made-up files only. Before you rely on them, run the plugin once with `USAGE_DRY_RUN=1` on a real machine and compare the tokens with `/cost`.

## The table

| Claude's number | Where Claude shows it | Do we have it? | How we get it | How exact |
| :- | :- | :- | :- | :- |
| Sessions, daily active users, adoption | Claude Code tab; API field num_sessions | Yes | `session_started` events | Exact for sessions that start with the plugin on |
| Top skills, people using skills | Claude Code tab, Usage | Yes | `skill_used`, `skills_loaded` events | Exact |
| Top MCP servers | Claude Code tab, Usage | Yes | `mcp_tool_used` events | Exact |
| Sessions by agent (subagent) type | Claude Code tab, Usage | Yes | `subagent_used` events | Exact |
| Tool usage, by tool | Claude Code tab, Usage | Yes, new | `session_summary` event: a count per tool name | Approximate |
| Feature adoption (plan mode) | Claude Code tab, Usage | Plan mode only, new | `session_summary`: plan mode calls, and the permission mode at the end | Approximate. Plan mode left by hand records no call |
| Lines of code accepted | Productivity; API lines_of_code | Yes, new | `session_summary`: lines in edits that ran | Approximate. An edit that ran is not always an edit you kept |
| Commits and pull requests by Claude Code | Productivity; API | Yes, new | `session_summary`: count of `git commit` and `gh pr create` commands that ran, including chained forms such as `git add . && git commit`. A dry run is not counted | Approximate |
| Tokens per person and model | Value; API model_breakdown | Yes, new | `session_summary`: tokens per model | Exact as recorded in the session file, if the file is read correctly |
| Cache hit rate | Not shown by Claude; `/usage` and `/cost` show cache tokens per session | Yes, new | The report divides cache reads by all input tokens from `session_summary` | Approximate, like the tokens it comes from |
| Cost per person and model, top spenders, spend concentration | Value; API model_breakdown, spend CSV | Yes, new | The report multiplies tokens by a price file you give it (`--prices`) | Estimate. API list-price equivalent, not your bill (Team seats are a flat price) |
| Session length, prompts per session | Not shown by Claude | Yes, new | `session_summary`: time span and prompt count | Approximate. Time span includes idle time, so it is not active time |
| "How agentic" or automation leverage | Value, no definition given | Plain numbers only | Tool calls per prompt, subagent calls per session. No score | Approximate |
| Suggestion accept rate | Productivity; API tool_actions | Only from Claude's own file | `--claude-analytics FILE` | See the next section |
| Adoption level, estimated productivity lift, time recovered, calibrations | Value | No | Anthropic gives no formula, so we cannot rebuild them | Not possible |
| Pull requests and lines merged "with Claude Code" | Productivity | No | Needs GitHub data, which a hook cannot see | Not possible |
| Chats, projects, artifacts per person | Claude Chat tab | No | A Claude Code hook cannot see claude.ai | Not possible |

We do not show cost per commit or per pull request, and we do not make a "how agentic" score. Both are easy to game and hard to read.

## How the report checks events

The plugin is strict when it builds an event: it requires every count key, and it allows only the `$` keys `$lib`, `$geoip_disable` and `$set`. The report is more relaxed on purpose, because it reads events back from PostHog. A missing count reads as 0. Other `$` keys that PostHog adds are ignored. The lists `tools` and `models` may arrive as JSON text from a PostHog export. A wrong value still drops the whole event, and the report says how many it dropped.

## When numbers are missing

- A session file over 50 MB sends no counts for that session.
- If Claude Code changes its session file format, token numbers stop (the event says so) or no summary arrives at all. The coverage line in the report shows it.
- Commits and pull requests are counted from commands that ran. A dry run (for example `git commit --dry-run`) is not counted.

## What a Claude Code hook cannot see

- **claude.ai chat, projects and artifacts.** The hook runs inside Claude Code only. Anything a person does in the claude.ai website or app is invisible to it.
- **Whether you accepted or rejected an edit by hand.** Claude Code has no documented hook for a manual accept or reject. We do not guess it. So the accept rate comes only from Claude's own file, with `--claude-analytics`.
- **Which pull requests were merged, and whether Claude wrote them.** That needs GitHub. We count the commands that ran, not what was merged.

## The documented alternative

Anthropic's documented source for these numbers is OpenTelemetry, which Claude Code can export. It covers tokens, cost, lines, commits, pull requests, edit decisions (the metric `claude_code.code_edit_tool.decision` records accept and reject) and active time. It needs the setting `CLAUDE_CODE_ENABLE_TELEMETRY` on each machine and a collector to receive the data. That is a later step, not part of this plugin.

The accept rate stays with `--claude-analytics` until then. The plugin reads the session file because it needs no collector. We use it for now, and we label it approximate. We do not use the status line.
