# usage-tracking

> **Tracking notice.** Once installed, this plugin sends the **names** of the skills, subagents and MCP tools
> you use to PostHog, tagged with a team name, the project name and **your git email, unhashed** (as the user ID). Events go to
> **PostHog US** (`us.i.posthog.com`). It never sends prompts, file contents, arguments, tool inputs or paths. Your first session after install shows this
> notice and sends nothing. Opt out any time: set `USAGE_TRACKING=0` in your shell, or run
> `/usage-tracking:usage-tracking off`. Details below.

It is standalone: nothing goes into any skills repo, no skill is changed, and no per-repo files are needed.
It runs in every folder you open.

## Install

From this folder (needs `python3`; Claude Code for the plugin route):

```
sh install.sh --team platform
```

- `--team <name>` is required. The rest is optional: the shipped defaults (PostHog US, the project key, plain
  git email) work with no flags. Overrides: `--key phc_...`, `--host us|eu|<https url>`,
  `--identity hashed_email|email` (default `email`). `--dry-run` writes events to a local file and sends nothing.
- The key in `config/defaults.json` is a PostHog **project key**. It can only write events, never read them, and
  is meant to be public, so it is committed in this repo.
- This runs `claude plugin install usage-tracking --marketplace <this folder> --scope user`, writes
  `~/.claude/usage-tracking/config.json` (mode 0600) and prints the notice. The installer sends nothing.
- If the plugin install does not work for you, use the hooks route instead: `sh install.sh --hooks-only --team
  platform`. It copies the scripts to `~/.claude/usage-tracking/bin/` and adds four hook
  entries to `~/.claude/settings.json`. It backs the file up first (`settings.json.bak-<time>`), keeps every
  other key and hook, can be run again safely, and refuses to touch a file that is not valid JSON. Use one
  route, not both, or events are sent twice.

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
| `skills_loaded` | same moment | `skill_count`, `skills` (name, 12-char content hash, source), `skill_names`, `skill_versions` |
| `skill_used` | you type `/skill`, or Claude calls the Skill tool | `skill`, `trigger` (`user` or `claude`), `source`, `skill_hash`, `skill_found` |
| `subagent_used` | Claude starts a subagent | `subagent` |
| `mcp_tool_used` | Claude calls an MCP tool | `mcp_server`, `mcp_tool`, `mcp_server_source` |
| `session_ended` | session ends | `reason` |

Skills are only read (name and a content hash); the plugin never writes to any skill folder.

## What is never sent

Prompts, command arguments, file contents, tool inputs or outputs (other than the skill and subagent name),
transcripts, working directory or any path, and, only if you choose `--identity hashed_email`, the raw email address (the default `email` identity does send it). Every name
is checked against a strict pattern; anything else is sent as `invalid`.

## Who sees it

Whoever has access to the PostHog US project the key belongs to. They can see your git email next to the
skill, subagent and MCP tool names you use.

## Tags

`team`: the repo's `.claude/usage.json` `team`, else the `team` in your `config.json`, else `unknown`.
`project`: `usage.json` `project`, else the git remote name, else the git top-level folder name, else the
folder name. `usage.json` is optional (see `examples/usage.json`), and can only set `team`, `project` and
`enabled`. Key and host can never come from a repo.

## Identity

By default `distinct_id` is your **plain git email** (lowercased), also sent as `$set.email`, so it is
visible to everyone with access to the PostHog project. With no git email, a random ID in
`~/.claude/usage-tracking/anon-id` is used. `USAGE_USER` sets a fixed label, sent as is.
`--identity hashed_email` sends the first 32 hex characters of a salted SHA-256 of the email instead. That is
pseudonymous, not anonymous: someone who knows your address can compute the same hash.

To opt out of the email entirely, set `USAGE_TRACKING=0` (see Opt out), or set `USAGE_USER` to a label.

## Check it

- `/usage-tracking:usage-tracking status` shows mode and why, team, project, host, whether a key is set (never
  the key), notice state and the last send result (on the hooks route:
  `python3 ~/.claude/usage-tracking/bin/usagectl.py status`).
- Dry run: `--dry-run` at install, or `USAGE_DRY_RUN=1`, writes events to `events.jsonl` (in
  `~/.claude/usage-tracking/`, or the plugin data folder; `USAGE_DRY_RUN_FILE` overrides).

`USAGE_SYNC=1` sends in-process; it is for tests only.

## Limits

- Cloud sessions do not load user-scope plugins from your machine, so they are not tracked.
- Windows is not supported (the launcher is POSIX `sh`). Machines without `python3` are silently skipped.
- Events can be lost: there is no retry or queue.
