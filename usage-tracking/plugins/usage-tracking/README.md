# usage-tracking

> **Tracking notice.** Once installed, this plugin sends the **names** of the skills, subagents and MCP tools
> you use to PostHog, tagged with a team name, the project name and **the email you give at install, unhashed** (as the user ID). Events go to
> **PostHog US** (`us.i.posthog.com`).
> **New in 0.3.0:** at the end of a session the plugin reads that session's transcript on your machine to count
> tool calls, lines changed, commits, PRs and tokens per model. It sends those counts and keeps a copy for you in
> `~/.claude/usage-tracking/my-usage.jsonl`. It never sends or stores the text, commands or paths.
> It never sends prompts, file contents, arguments, tool inputs or paths. Your first session after install or
> after an update shows this notice and sends nothing. Turn off only the counts: `USAGE_SUMMARY=0`. Opt out of
> everything: set `USAGE_TRACKING=0` in your shell, or run `/usage-tracking:usage-tracking off`. Details below.

It is standalone: nothing goes into any skills repo, no skill is changed, and no per-repo files are needed.
It runs in every folder you open.

## Install

One command, from the repository's top folder (needs `python3`; Claude Code for the plugin route):

```
sh usage-tracking/install.sh
```

It asks for your team name once (blank = `unknown`) and for your work email once, installs, prints the notice and a short "Done" block (route
used, team, where events go, the email that will be used, how to opt out and uninstall). Then start a new Claude
Code session. It works from any folder if you give the path to `install.sh`. The installer sends nothing.

Or let Claude do it: paste the prompt in [`INSTALL_PROMPT.md`](../../INSTALL_PROMPT.md) into Claude Code.

| Option | What it does |
| :- | :- |
| `--team <name>` | Skip the question. Without it: the team already saved in `config.json`, else the question on a terminal, else `unknown`. |
| `--hooks-only` | Use the hooks route instead of the plugin route. |
| `--email <addr>` | Skip the question. Without it: the email already saved in `config.json`, else the question on a terminal (3 tries), else the install stops and asks you to pass `--email`. Run it again with a new `--email` to change it. |
| `--identity hashed_email\|email` | Send a salted hash instead of the email (default `email`). |
| `--key phc_...`, `--host us\|eu\|<https url>` | Send to another PostHog project. The shipped defaults work with no flags. |
| `--company-marketplace <name>` | Count skills from this marketplace (or plugin) as `company` skills. Repeat it for more names. Saved in `config.json` as `company_marketplaces`. `USAGE_COMPANY_MARKETPLACES` (comma separated) overrides it. Default: none. |
| `--dry-run` | Write events to a local file and send nothing. |
| `--uninstall` | Remove it (see Uninstall). |

The key in `config/defaults.json` is a PostHog **project key**. It can only write events, never read them, and
is meant to be public, so it is committed in this repo.

### How it installs

- Plugin route (default): runs `claude plugin install usage-tracking --marketplace <this repo's usage-tracking folder> --scope user`,
  writes `~/.claude/usage-tracking/config.json` (mode 0600) and prints the notice.
- Hooks route: used when you pass `--hooks-only`, or automatically when `claude` is missing or the plugin
  install fails (the installer says so in one line and removes any half-installed plugin). It copies the
  scripts to `~/.claude/usage-tracking/bin/` and adds four hook entries to `~/.claude/settings.json`. It backs
  the file up first (`settings.json.bak-<time>`), keeps every other key and hook, can be run again safely,
  and refuses to touch a file that is not valid JSON.
- Only one route is ever used, so events are not sent twice.

## Switching the key later

To move to the team's own PostHog account later, run `install.sh` again with `--team`, `--key phc_...` and
`--host us|eu|<url>` (and `--identity` if it should change). Only `config.json` changes; other settings you set
before are kept. Without those flags you stay on the shipped defaults.

## Opt out

Any one of: `USAGE_TRACKING=0`; `DO_NOT_TRACK=1`; the file `~/.claude/usage-tracking/off`
(`/usage-tracking:usage-tracking off` creates it, `on` removes it; or `touch` it yourself on the hooks route);
a repo's `.claude/usage.json` with `"enabled": false`. `CI` environments are off unless `USAGE_TRACKING=1`.
With the key unset (`USAGE_POSTHOG_KEY=` empty) and no dry run, nothing is sent.

## Uninstall

`sh install.sh --uninstall` runs `claude plugin uninstall usage-tracking@usage-tracking`, removes only our
hook entries from `~/.claude/settings.json` (with a backup) and deletes `~/.claude/usage-tracking/bin/`.
It leaves `config.json` and the `off` file alone.

## What is sent

One small event per use. Every event also carries: `team`, `project`, `session_id`, `identity_mode`,
`plugin_version`, `os`, `remote`, `in_subagent`, `agent_type` (when present), `event_id`, `$lib`,
`$geoip_disable`, and `distinct_id` (see Identity).

| Event | When | Extra properties |
| :- | :- | :- |
| `session_started` | session starts (not after compaction) | `source`, `model` |
| `skills_loaded` | same moment | `skill_count`, `skills` (name, 12-char content hash, source, skill_origin), `skill_names`, `skill_versions` |
| `skill_used` | you type `/skill`, or Claude calls the Skill tool | `skill`, `trigger` (`user` or `claude`), `source`, `skill_hash`, `skill_found`, `skill_origin` |
| `subagent_used` | Claude starts a subagent | `subagent` |
| `mcp_tool_used` | Claude calls an MCP tool | `mcp_server`, `mcp_tool`, `mcp_server_source` |
| `session_ended` | session ends | `reason` |
| `session_summary` | session ends (see below) | `parse_version`, `parse_ok`, `parse_error`, `span_s` (first to last time in the part, idle time included), `prompts`, `assistant_turns`, `tool_calls`, `tools` (count per tool name; MCP tools count as `mcp`), `subagent_calls`, `plan_mode_uses`, `permission_mode`, `lines_added`, `lines_removed`, `commits`, `prs`, `models` (input, output, cache read and cache write tokens per model, at most 5), `subagent_tokens` |

Skills are only read (name and a content hash); the plugin never writes to any skill folder.

`skill_origin` is a label, not new personal data. It says whose skill it is: `personal` (your own `~/.claude/skills`),
`company` (shared in the repo, or from a plugin whose marketplace or name is in your company list), `third_party`
(any other plugin) or `unknown` (the skill was not found). The `source` property is unchanged. To read the
data as a weekly report, see [`REPORT.md`](../../REPORT.md).

### The session summary

When a session ends, a background process reads that session's transcript file on your machine and counts.
Only numbers and checked names leave it. Tool names must look like `Read` or `Edit`; anything else counts as
`other`. Model names must look like `claude-...`; anything else is `other`. A commit or PR counts only when its
command ran without an error; the command itself is looked at on your machine and never kept. Only the part of
the session since it started (and since the last summary) is counted, so nothing is counted twice.
The same line is added to `~/.claude/usage-tracking/my-usage.jsonl` (mode 0600, rotated at 2 MB) so you can see
your own numbers with no PostHog access. It is not written when tracking is off.

Turn off only the summary: set `USAGE_SUMMARY=0`, or `"session_summary": false` in `~/.claude/usage-tracking/config.json`.
`session_ended` and the name events are still sent. Every other opt-out turns everything off.

## What is never sent

Prompts, command arguments, file contents, tool inputs or outputs (other than the skill and subagent name),
the transcript itself (it is read on your machine and only counts are sent), the text of any command, working directory or any path, and, only if you choose `--identity hashed_email`, the raw email address (the default `email` identity does send it). Every name
is checked against a strict pattern; anything else is sent as `invalid`.

## Who sees it

Whoever has access to the PostHog US project the key belongs to. They can see the email you gave at install next to the
skill, subagent and MCP tool names you use, and, per session, the counts above (tool calls, lines, commits, PRs, tokens). It cannot be used to read what you wrote. Your own copy is in `my-usage.jsonl`.

## Tags

`team`: the repo's `.claude/usage.json` `team`, else the `team` in your `config.json`, else `unknown`.
`project`: `usage.json` `project`, else the git remote name, else the git top-level folder name, else the
folder name. `usage.json` is optional (see `examples/usage.json`), and can only set `team`, `project` and
`enabled`. Key and host can never come from a repo.

## Identity

By default `distinct_id` is the **plain email you gave at install** (lowercased), also sent as `$set.email`, so it
is visible to everyone with access to the PostHog project. Install asks for it because some Claude accounts are
shared, so the Claude account email would not name one person. The Claude account and the git email are never
used: `~/.claude.json` is never read and `claude` is never run. The first source that gives a value wins, and
`identity_mode` on every event names it:

1. `USAGE_USER` env: a fixed label, sent as is (`identity_mode` `env`).
2. `email` in `~/.claude/usage-tracking/config.json`, written by `install.sh` (`config_email`). To change it,
   run `install.sh --email <addr>` again.
3. Otherwise a random ID in `~/.claude/usage-tracking/anon-id` (`anonymous`).

`--identity hashed_email` sends the first 32 hex characters of a salted SHA-256 of the same address instead
(no `$set.email`), with `identity_mode` `hashed:config_email`. That is
pseudonymous, not anonymous: someone who knows your address can compute the same hash.

To opt out of the email entirely, set `USAGE_TRACKING=0` (see Opt out), or set `USAGE_USER` to a label.

## Check it

- `/usage-tracking:usage-tracking status` shows mode and why, team, project, host, whether a key is set (never
  the key), notice state, whether the session summary is on and where your local copy is, and the last send result (on the hooks route:
  `python3 ~/.claude/usage-tracking/bin/usagectl.py status`).
- Dry run: `--dry-run` at install, or `USAGE_DRY_RUN=1`, writes events to `events.jsonl` (in
  `~/.claude/usage-tracking/`, or the plugin data folder; `USAGE_DRY_RUN_FILE` overrides).

`USAGE_SYNC=1` sends in-process; it is for tests only.

## Limits

- Cloud sessions do not load user-scope plugins from your machine, so they are not tracked.
- Windows is not supported (the launcher is POSIX `sh`). Machines without `python3` are silently skipped.
- Events can be lost: there is no retry or queue.
- The transcript format is internal to Claude Code and may change. If the token data goes missing, the summary
  says `parse_ok: false` (`parse_error: bad_lines`) and sends no counts. If the timestamp is renamed, no summary
  is sent at all, and the report's coverage line shows it. A session that ends without a `SessionEnd` (a crash,
  a closed terminal) sends no summary.
- A session file over 50 MB sends no counts for that session from then on (`parse_error: too_big`).
- The numbers are approximate: lines, commits, PRs, prompts, plan-mode uses and time span are counted from the
  file, not from Claude's own totals. Cost is not sent; a report can estimate it from tokens.
- Not yet checked on a real machine. Before relying on it, run once with `USAGE_DRY_RUN=1` and compare the
  tokens in `events.jsonl` with `/cost`.
