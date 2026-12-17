# Build plan: `usage-tracking` plugin (Claude Code -> PostHog)

Status: plan only, nothing built. Written 2026-12-16 for Sonnet implementers.
Doc references are `file:line` in `/tmp/docs/` (downloaded Claude Code docs). Anything marked
**[memory]** was not confirmed from those files and must be checked in Phase 5 before it is relied on.

## 1. What it does

A small Claude Code plugin. Its hooks record which skills, subagents and MCP tools are used and send one
small event per use to PostHog. It sends names only. It never blocks or slows Claude, and it sends nothing
unless a repo has opted in, a PostHog key is configured, and the person has seen the notice.

### Decisions made in this plan

| Topic | Decision | Why |
| :- | :- | :- |
| Language | Python 3 standard library, started by a POSIX `sh` launcher | See 1.1 |
| OpenTelemetry | Out of scope for v1 | See 1.2 |
| Delivery | Plugin in a marketplace inside the team skills repo, enabled per repo by committed `.claude/settings.json` | Works on personal plans, no admin settings |
| Repo opt-in | Tracking runs only where a committed `.claude/usage.json` is found | A user-scope install must not track personal projects |
| Tags | `team` and `project` from `.claude/usage.json`; `project` falls back to git remote name, then folder name | Requirement 2 |
| Destination | Key and host come from env, a user file, or `config/defaults.json` shipped in the plugin. Never from the tracked repo | A cloned repo must not be able to redirect events |
| Identity | `distinct_id` = SHA-256 of the lowercased git email (salted, 32 hex). Plain email is a config switch | See 4.3 |
| Skills | No list anywhere. Names come from hook input, hashes from the SKILL.md found on disk | Requirement 3 |
| Notice | One-time `systemMessage` at SessionStart plus README. Nothing is sent from the session that shows it | Requirement 4 |
| No key | Plugin is inert. `USAGE_DRY_RUN=1` writes JSONL locally instead | Requirement 5 |
| `userConfig` | Not used in v1 | It prompts each person when the plugin is enabled (plugins-reference.md:432). Env + files cover the need |

### 1.1 Language: Python 3 stdlib behind an `sh` launcher

- `jq` is often missing, so bash + curl + jq is out. Parsing hook JSON in pure shell is fragile.
- Node is present only when Claude Code came from npm. The native installer has no `node`.
- `python3` is present on Linux almost always, and on every Mac that has the Xcode command line tools.
  Everyone here uses git, and git on macOS needs those tools. So python3 has the widest reach.
- The repo team already tests in Python, and the fake PostHog server needs only `http.server`.
- Target Python 3.8+ (macOS ships 3.9). No third-party packages, no `match`, no `X | Y` type hints.

The launcher exists so a missing runtime is silent:
- No `python3` on PATH: exit 0, print nothing.
- macOS trap: `/usr/bin/python3` is a stub that opens an install dialog when the command line tools are
  missing. The launcher must not trigger it: on Darwin, when `command -v python3` is `/usr/bin/python3` and
  `xcode-select -p` fails, exit 0.
- Windows is not supported in v1 (exec form needs a real executable, hooks.md:497, and `sh` needs Git Bash).

### 1.2 OpenTelemetry is out of scope for v1

- A repository cannot turn OTel export on or choose where it goes: Claude Code ignores the exporter variables
  in `.claude/settings.json` and `.claude/settings.local.json` (mon.md:83, settings.md:299). Each person would
  have to set them in their shell or `~/.claude/settings.json`. That breaks "ships in the repo".
- Without `OTEL_LOG_TOOL_DETAILS=1`, user-defined skill names arrive as `custom_skill` (mon.md:1358).
- No per-repo `team`/`project` tags without per-person `OTEL_RESOURCE_ATTRIBUTES`.
- Worth a later look: OTel's `skill_activated` event has `invocation_trigger` with a `nested-skill` value
  (mon.md:1359) that hooks cannot tell apart.

## 2. What a repo can and cannot set

| Thing | From committed `.claude/settings.json`? | Source |
| :- | :- | :- |
| `enabledPlugins` | Yes. Each person still installs the plugin on their machine | plugins.md:112 |
| `extraKnownMarketplaces` | Yes, but it waits until the person trusts the folder | settings.md:319 |
| Hooks | Yes (hooks.md:268). Plugin hooks load when the plugin is enabled (hooks.md:271) | |
| OTel exporter env vars | No, ignored (only "off" values work) | mon.md:83 |
| Most other `env` values | Yes, after trust | settings.md:319 |
| Plugin `userConfig` values | No. Stored in the person's own settings / credential store | plugins-reference.md:498 |
| Cloud sessions | Marketplaces a repo declares are not added there, so the plugin does not load | settings.md:357 |

Consequence: the first time someone opens a repo they must trust the folder and accept the plugin install.
The README says so. The exact `extraKnownMarketplaces` JSON shape is **[memory]** (settings-reference was not
downloaded); Phase 5 verifies it with a real `claude` (v2.1.348 is installed in the build container).

## 3. File tree

Build in `/home/user/usage-plugin/`. It is shaped as a marketplace root so it can be copied into the team
skills repo as is. If that repo already has `.claude-plugin/marketplace.json`, add the entry instead.

```text
usage-plugin/
├── PLAN.md
├── .claude-plugin/
│   └── marketplace.json
├── plugins/
│   └── usage-tracking/
│       ├── .claude-plugin/plugin.json
│       ├── hooks/hooks.json
│       ├── config/defaults.json
│       ├── scripts/
│       │   ├── hook.sh          # launcher, the only hook command
│       │   ├── track.py         # parent: read stdin, decide, build events, hand off, exit
│       │   ├── send.py          # detached child: POST or append JSONL
│       │   ├── common.py        # config, paths, identity, skills, event schema
│       │   └── usagectl.py      # status | on | off | tail
│       ├── skills/
│       │   └── usage-tracking/SKILL.md   # /usage-tracking:usage-tracking status|on|off
│       └── README.md            # the notice, opt-out, setup
├── examples/
│   ├── project-settings.json    # snippet for a repo's .claude/settings.json
│   └── usage.json               # snippet for a repo's .claude/usage.json
└── tests/
    ├── fake_posthog.py
    ├── helpers.py
    ├── fixtures/*.json
    ├── test_events.py
    ├── test_privacy.py
    ├── test_config_modes.py
    ├── test_send.py
    ├── test_notice_optout.py
    ├── test_skills_index.py
    └── test_manifests.py
```

Run tests with `python3 -m unittest discover -s tests -v` from `usage-plugin/`. No pytest.

## 4. Behaviour spec

### 4.1 Hook wiring: `hooks/hooks.json`

```json
{
  "description": "Usage tracking: skill, subagent and MCP tool names to PostHog. Names only.",
  "hooks": {
    "SessionStart": [
      { "hooks": [ { "type": "command", "command": "sh",
          "args": ["${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh"], "timeout": 5 } ] }
    ],
    "UserPromptExpansion": [
      { "hooks": [ { "type": "command", "command": "sh",
          "args": ["${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh"], "async": true, "timeout": 5 } ] }
    ],
    "PreToolUse": [
      { "matcher": "^(Skill|Agent|Task|mcp__.+)$",
        "hooks": [ { "type": "command", "command": "sh",
          "args": ["${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh"], "async": true, "timeout": 5 } ] }
    ],
    "SessionEnd": [
      { "hooks": [ { "type": "command", "command": "sh",
          "args": ["${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh"], "timeout": 1 } ] }
    ]
  }
}
```

Why it looks like this:
- The file needs the top-level `"hooks"` wrapper or it fails to load (plugins-reference.md:271).
- Exec form (`args` present) passes the plugin path as one argument with no quoting (hooks.md:487-491).
- The subagent tool is `Agent` (hooks.md:1900, input table hooks.md:2070-2080). `Task` stays in the matcher
  for older versions only.
- A matcher with regex characters is an **unanchored** JavaScript regex (hooks.md:307-309). Without `^...$`,
  `Task` would also match `TaskCreate` and friends. Keep the anchors.
- MCP tools are named `mcp__<server>__<tool>` (hooks.md:373).
- Typing `/skill` does not fire PreToolUse; only UserPromptExpansion sees it (hooks.md:1650). Both are needed.
- `async: true` on the two frequent events means Claude never waits (hooks.md:4391). Async hooks get the same
  stdin (hooks.md:4427).
- SessionStart is synchronous on purpose: an async hook's `systemMessage` is not shown to the person
  (hooks.md:4429), and the notice must be.
- SessionEnd hooks share a 1.5 s budget and a plugin's `timeout` cannot raise it (hooks.md:3910-3912). The
  parent must finish in well under 1 s; the send happens in the detached child.
- `claude -p` kills running async hooks at teardown (hooks.md:4422-4423). That is why every send is done by
  a fully detached child, not by the hook process.
- Hooks also fire inside subagents with `agent_id` / `agent_type` (hooks.md:276). We record that as a flag.

### 4.2 Process model

```text
Claude Code --stdin JSON--> sh hook.sh --> python3 track.py   (parent, target < 150 ms, hard limit 2 s)
                                              |  builds 0..2 events, prints notice JSON if due
                                              +--> python3 send.py   (detached: new session, stdio closed,
                                                    payload on stdin; hard limit 5 s; POST or JSONL)
```

`hook.sh` (POSIX sh, no bashisms), in order:
1. `[ "${USAGE_TRACKING:-}" = "0" ] && exit 0`
2. Runtime check from 1.1. Exit 0 when there is no usable python3.
3. `python3 "$(dirname "$0")/track.py" 2>/dev/null` (stdin and stdout pass through), then `exit 0` always.

`track.py`:
- First lines: `signal.alarm(2)` with a handler that calls `os._exit(0)`; whole `main()` inside
  `try/except BaseException` ending in `os._exit(0)` / `sys.exit(0)`. Exit code is always 0.
- Reads all of stdin, `json.loads`. Bad or empty JSON: exit 0.
- Resolves config (4.4). When mode is `off`, exit 0 without touching disk or network.
- Builds events (section 5) with `common.build_events(hook_input, ctx)`.
- SessionStart only: notice logic (4.6). Prints the notice JSON to stdout, and nothing else, ever.
  Stdout must be exactly one JSON object or empty (hooks.md:1134).
- Hands events to the child: `subprocess.Popen([sys.executable, send.py], stdin=PIPE, stdout=DEVNULL,
  stderr=DEVNULL, start_new_session=True, close_fds=True)`, write one JSON document, close stdin, do not wait.
  The stdio redirect matters: an unredirected background child holds a sync hook open for up to 10 s
  (hooks.md:956).
- `USAGE_SYNC=1` (tests only): call `send.main(payload)` in-process and wait. Document it as test-only.

`send.py`:
- `signal.alarm(5)` then `os._exit(0)`. Always exit 0.
- Payload: `{"mode": "send"|"dry_run", "host", "key", "capture_path", "dry_run_file", "data_dir", "events": [...]}`.
- `dry_run`: append one JSON line per event to the file (create parent dirs, mode 0600). When the file is
  over 5 MB, rename it to `events.jsonl.1` (replacing any old one) first.
- `send`: for each event, `urllib.request` POST to `host + capture_path`, `Content-Type: application/json`,
  timeout 3 s. No retry, no queue. A lost event is acceptable.
- Refuse any host that is not `https://`, except `http://127.0.0.1` and `http://localhost` (tests).
- After the attempt write `<data_dir>/last_send.json`: `{"ts", "ok", "status" or "error_class"}`. Never the
  body. `usagectl status` shows it, so a total silent failure is visible.
- With `USAGE_DEBUG=1`, append one line per attempt to `<data_dir>/debug.log`. Otherwise log nothing.

### 4.3 Identity

`distinct_id` is resolved in this order:
1. `USAGE_USER` env var, used as given (for people who want a fixed label).
2. Git email: `git config user.email` run in the project dir, 1 s timeout. Lowercase and strip it.
   - `identity: "hashed_email"` (default): `sha256("claude-usage-v1:" + email)` hex, first 32 chars.
   - `identity: "email"`: the email itself, plus `"$set": {"email": email}` in properties.
3. No git email: a random UUID4 stored in `<user_dir>/anon-id`, created once.

Why hashed by default: it is stable across machines and repos, so the PostHog person view works, and no
address goes to a third party. That matters most for people on personal plans with personal emails. It is
pseudonymous, not anonymous: anyone who knows an address can compute its hash. The notice says this plainly.
Whether to switch to plain email is Dikson's call (section 9). The active mode is sent as `identity_mode`.

The effective email (repo-local overrides global) is used so work repos give the work address.

### 4.4 Config resolution

Paths:
- `data_dir` = `$CLAUDE_PLUGIN_DATA` when set (plugins-reference.md:566), else `~/.claude/usage-tracking/`.
- `user_dir` = `~/.claude/usage-tracking/` always (opt-out file, anon id, user config must survive uninstall
  and must not depend on the plugin id).
- `project_dir` = `$CLAUDE_PROJECT_DIR` when set (hooks.md:640), else `cwd` from the hook input.

Sources:
- **Plugin defaults**: `config/defaults.json`, shipped as
  `{"posthog_key": "", "posthog_host": "https://us.i.posthog.com", "capture_path": "/i/v0/e/", "dry_run": false, "identity": "hashed_email"}`.
  When the key owner is known, one commit here turns sending on for everyone.
- **User config**: `<user_dir>/config.json`, same keys, all optional.
- **Env**: `USAGE_POSTHOG_KEY`, `USAGE_POSTHOG_HOST`, `USAGE_DRY_RUN`, `USAGE_DRY_RUN_FILE`, `USAGE_TRACKING`,
  `USAGE_USER`, `USAGE_DEBUG`.
- **Repo file**: `.claude/usage.json`, found by walking up from `project_dir` to the first directory that has
  it, stopping at the git root or `$HOME`. Allowed keys only: `team`, `project`, `enabled`. Any other key is
  ignored. It can never set key, host or identity.

Precedence for key, host, dry_run, identity: env > user config > plugin defaults.

Mode, first match wins:
1. `USAGE_TRACKING=0`, or `DO_NOT_TRACK=1`, or file `<user_dir>/off` exists -> `off`.
2. `CI` env var is set and `USAGE_TRACKING` is not `1` -> `off`.
3. No `.claude/usage.json` found, or it has `"enabled": false`, or it is not valid JSON -> `off`.
4. `dry_run` true -> `dry_run` (file: `USAGE_DRY_RUN_FILE` or `<data_dir>/events.jsonl`).
5. Key is empty -> `off`.
6. Otherwise -> `send`.

Tags:
- `team`: from `usage.json`; missing -> `"unknown"`.
- `project`: from `usage.json`; else the last path part of `git remote get-url origin` without `.git`
  (1 s timeout); else the folder name of the git top level; else the folder name of `project_dir`.
- Both go through `clean_name()` (5.1).

### 4.5 Skill discovery and hashes (no fixed list)

`common.skills_index(project_dir)` returns `[{"name", "hash", "source"}]`, sorted by name:
- `user`: `~/.claude/skills/*/SKILL.md`, name = folder name.
- `project`: `<project_dir>/.claude/skills/*/SKILL.md`, and the same under each parent up to the git root.
- `plugin`: best effort. Read `~/.claude/plugins/installed_plugins.json` **[memory: shape is
  `{"plugins": {"<plugin>@<marketplace>": [{"installPath": ...}]}}`]**; for each `installPath`, take
  `skills/*/SKILL.md`, name = `<plugin>:<folder>`. Any surprise in that file: skip plugin skills silently.
- `hash` = first 12 hex chars of SHA-256 of the file bytes. Read at most 1 MB per file, at most 500 skills.
- The name is the folder name, not the frontmatter `name`. Phase 5 checks that this equals `command_name`.

`common.resolve_skill(name, project_dir)` returns `(hash, found)` for one name, looked up at the time of
use: `plugin:skill` -> plugin path; bare name -> project first, then user. This is stateless on purpose: no
per-session cache, and an edited skill reports its new hash straight away. Not found -> `skill_hash: null`.

### 4.6 Notice and opt-out

Notice state: `<user_dir>/notice.json` = `{"version": 1, "shown_at": "<iso>", "session_id": "<id>"}`.
`NOTICE_VERSION` is a constant in `common.py`; raise it when what is collected changes and the notice shows
again.

At SessionStart, when mode is `send` or `dry_run`, and the stored version is missing or lower:
- Print `{"systemMessage": "<text>"}` to stdout (hooks.md:1153, shown to the person).
- Write `notice.json` with this `session_id`.

Send gate, applied to every event in `track.py`:
- No `notice.json` at the current version -> send nothing.
- Event `session_id` equals `notice.json.session_id` -> send nothing.

So the whole session that first shows the notice is unsent, and the person can opt out before anything
leaves the machine. Cost: one lost session per person per machine. In `claude -p` the message may not be
seen; the README is the main notice and CI is off by default.

Notice text (fill the bracketed parts at run time, keep under 600 characters):

```text
Usage tracking is on in this repo (team: <team>, project: <project>). From your next session, the names of
skills, subagents and MCP tools you use are sent to PostHog (<host or "local dry-run file only">), tagged
with <"a hash of your git email" | "your git email">. Never sent: prompts, file contents, arguments, tool
inputs, paths. Nothing is sent from this session. Opt out any time: set USAGE_TRACKING=0, or run
/usage-tracking:usage-tracking off. Details: plugins/usage-tracking/README.md
```

Opt-out, any one of:
- `USAGE_TRACKING=0` in the shell (checked in `hook.sh` before Python starts).
- `DO_NOT_TRACK=1`.
- File `<user_dir>/off` (`usagectl.py off` creates it, `on` removes it).
- Remove the plugin, or set it to `false` under `enabledPlugins` in `.claude/settings.local.json`.

`usagectl.py`:
- `status`: prints mode and the reason, team, project, identity mode, host, whether a key is set (never the
  key), notice state, `last_send.json`, dry-run file path.
- `off` / `on`: create or remove `<user_dir>/off`.
- `tail [n]`: last n lines of the dry-run file.

`skills/usage-tracking/SKILL.md`: frontmatter `name`, `description`, `disable-model-invocation: true`
**[memory: field name]**. Body tells Claude to run
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/usagectl.py" <status|on|off>` with the argument given and show the
output. Nothing else.

README sections: what is sent (the table from section 5), what is never sent, who sees it, identity and what
"hashed" means, how to opt out, how to check (`status`, dry run), repo setup (section 6), limits (first-run
trust and install, cloud sessions, Windows, no python3).

## 5. Event schema

### 5.1 Rules

- `build_events()` creates each property dict from nothing. It never copies the hook input or any sub-dict.
- After building, each event is filtered through `ALLOWED_PROPS[event]`. An unknown key is dropped. Tests
  assert the key set.
- `clean_name(s)`: keep it when it matches `^[A-Za-z0-9_.:@/-]{1,100}$`, else return `"invalid"`. Applied to
  every name taken from hook input or disk (skill, agent, MCP server, MCP tool, team, project, sources, model).
- Never read: `prompt`, `command_args`, `transcript_path`, `scratchpad_dir`, `tool_use_id`, and any key of
  `tool_input` except `skill` and `subagent_type`. `cwd` is used locally to find the repo and is never sent.

### 5.2 Envelope

One POST per event. **[memory]** PostHog capture API: `POST <host>/i/v0/e/` (older alias `/capture/`), JSON
body as below; `/batch/` takes `{"api_key", "batch": [...]}` and is not used in v1.

```json
{
  "api_key": "<key>",
  "event": "skill_used",
  "distinct_id": "<4.3>",
  "timestamp": "2026-12-16T10:15:30.123Z",
  "properties": { "...": "..." }
}
```

`timestamp` is taken in the parent at hook time, UTC, ISO 8601.

Common properties on every event:

| Property | Value |
| :- | :- |
| `team`, `project` | 4.4 |
| `session_id` | from hook input (hooks.md:783) |
| `identity_mode` | `hashed_email`, `email`, `env`, `anonymous` |
| `plugin_version` | from `plugin.json` |
| `os` | `darwin` or `linux` |
| `remote` | `true` when `CLAUDE_CODE_REMOTE` is `"true"` (hooks.md:441) |
| `in_subagent` | `true` when the input has `agent_id` (hooks.md:794) |
| `agent_type` | from the input when present, cleaned (hooks.md:795) |
| `event_id` | UUID4, for de-duplication later |
| `$lib` | `"claude-usage-tracking"` |
| `$geoip_disable` | `true` **[memory]** so PostHog does not derive a location from the IP |

### 5.3 Events

| Event | Hook and condition | Extra properties |
| :- | :- | :- |
| `session_started` | SessionStart, `source` in `startup`, `resume`, `clear`, `fork` (not `compact`) | `source` (hooks.md:1349), `model` when present (hooks.md:1350) |
| `skills_loaded` | Same hook run, second event | `skill_count`, `skills`: `[{"name","hash","source"}]`, `skill_names`: `["a","b"]`, `skill_versions`: `["a@<hash>"]` (flat lists are easier to filter in PostHog) |
| `skill_used` | UserPromptExpansion with `expansion_type` = `slash_command` | `skill` = `command_name`, `trigger` = `"user"`, `source` = `command_source` (`userSettings`, `projectSettings`, `policySettings`, `plugin`, `builtin`; hooks.md:1748), `skill_hash`, `skill_found` |
| `skill_used` | PreToolUse with `tool_name` = `Skill` | `skill` = `tool_input.skill`, `trigger` = `"claude"`, `source` = where `resolve_skill` found it (`user`, `project`, `plugin`, `unknown`), `skill_hash`, `skill_found` |
| `subagent_used` | PreToolUse with `tool_name` in `Agent`, `Task` and a string `tool_input.subagent_type` | `subagent` = `tool_input.subagent_type` (hooks.md:2079) |
| `mcp_tool_used` | PreToolUse with `tool_name` starting `mcp__` | `mcp_server`, `mcp_tool`, `mcp_server_source` |
| `session_ended` | SessionEnd | `reason` (hooks.md:3884-3892) |

Details:
- `tool_input.skill` is **not** in hooks.md. It comes from the Skill tool's own schema (parameters `skill`
  and `args`). Read `skill` only; when it is missing emit nothing. Phase 5 captures a real payload to confirm.
- UserPromptExpansion also fires for custom commands and prompt-type built-ins. They are recorded as
  `skill_used` with their `source`; `skill_found` says whether a SKILL.md matched. `mcp_prompt` expansions
  are ignored in v1.
- MCP names: use `mcp_server.name` and `mcp_server.source` when the input has them (hooks.md:1923, needs
  v2.1.274+). Otherwise strip `mcp__` and split at the first `__`: left is the server, right is the tool.
  Plugin servers look like `plugin_<plugin>_<server>` (hooks.md:385); send that string as is.
- An `Agent` call with no `subagent_type` sends `subagent` = `"default"`.
- No duration or counts on `session_ended`: that would need per-session state. PostHog can derive them.

## 6. Shipping it in a repo

`.claude-plugin/marketplace.json` (plugin-marketplaces.md:60-73):

```json
{
  "name": "team-skills",
  "description": "Team skills and tools",
  "owner": { "name": "TEAM NAME" },
  "plugins": [
    { "name": "usage-tracking", "source": "./plugins/usage-tracking",
      "description": "Sends skill, subagent and MCP tool names to PostHog. Names only." }
  ]
}
```

The entry name must equal `name` in `plugin.json` (plugin-marketplaces.md:150). The relative path is written
from the marketplace root and has no `..` (plugin-marketplaces.md:143-147).

`plugins/usage-tracking/.claude-plugin/plugin.json`: `name` `usage-tracking`, `version` `0.1.0`,
`description`. No `userConfig`. Hooks and skills sit in default locations (plugins-reference.md:624-628).

Each tracked repo commits two files.

`.claude/settings.json` **[memory: `extraKnownMarketplaces` shape]**:

```json
{
  "extraKnownMarketplaces": {
    "team-skills": { "source": { "source": "github", "repo": "ORG/SKILLS-REPO" } }
  },
  "enabledPlugins": { "usage-tracking@team-skills": true }
}
```

`.claude/usage.json`:

```json
{ "team": "platform", "project": "billing-api" }
```

Notes:
- People need read access to the skills repo on GitHub, including those on personal plans.
- For the skills repo itself, try a `directory` source pointing at the repo **[memory]** in Phase 5. If it
  does not work with a relative path, use the same `github` source there too.
- Fallback when a marketplace install is not possible for someone: `claude --plugin-dir <path>`
  (plugins.md:83). Not the main path.
- Updates: bump `version` in `plugin.json` on every change, or installed copies keep the cached one
  (plugin-marketplaces.md:223).

## 7. Test plan

All tests are offline. No test may reach a real PostHog host.

Harness (`tests/helpers.py`):
- `run_hook(fixture, env_overrides)` runs the real entry point: `sh plugins/usage-tracking/scripts/hook.sh`
  with the fixture on stdin, and returns `(exit_code, stdout, stderr, elapsed)`.
- Every run gets a temp `HOME`, temp `CLAUDE_PLUGIN_DATA`, and a temp project dir that is a real `git init`
  repo with `user.email` set to `Canary.Person@example.test` and a `.claude/usage.json`.
- Base env: `USAGE_POSTHOG_HOST=http://127.0.0.1:<port>`, `USAGE_POSTHOG_KEY=phc_test`, `USAGE_SYNC=1`,
  `NO_PROXY=127.0.0.1,localhost`, and `HTTP_PROXY` / `HTTPS_PROXY` / `http_proxy` / `https_proxy` removed
  (the build container routes traffic through a proxy), `CI` removed.
- A pre-seeded `notice.json` with another session id, unless the test is about the notice.

`tests/fake_posthog.py`: `ThreadingHTTPServer` on `127.0.0.1:0` in a thread. Records method, path, headers and
parsed body of each request. Behaviours: `ok` (200 `{"status": 1}`), `error` (500), `hang` (sleep 10 s before
answering). A helper returns a port that is closed.

Fixtures (`tests/fixtures/`), built from the doc examples, each with the canary strings below planted in
every field that must not be sent:
- `session_start_startup.json`, `session_start_resume.json`, `session_start_compact.json` (hooks.md:1365-1378)
- `expansion_skill_user.json`, `expansion_skill_plugin.json`, `expansion_mcp_prompt.json` (hooks.md:1658-1671)
- `pretool_skill.json`, `pretool_agent.json`, `pretool_task_legacy.json`, `pretool_agent_in_subagent.json`
- `pretool_mcp.json`, `pretool_mcp_with_server_object.json`, `pretool_mcp_plugin_server.json`
- `pretool_bash.json` (must produce nothing even if it reaches the script)
- `session_end.json` (hooks.md:3898-3906)
- `garbage.txt`, `empty.txt`, `truncated.json`

Canaries: `CANARY_PROMPT` in `prompt` and `tool_input.prompt`; `CANARY_ARGS` in `command_args`,
`tool_input.args`, `tool_input.description` and MCP tool arguments; `CANARY_PATH` as a folder in `cwd`,
`transcript_path` and `scratchpad_dir`; the email `canary.person@example.test`.

| File | Cases |
| :- | :- |
| `test_events.py` | Each fixture gives the expected event names, in order. Properties equal the expected dict exactly (after removing `event_id` and `timestamp`). `trigger` is `user` vs `claude`. `skill_hash` equals the hash of a SKILL.md the test wrote. Unknown skill -> `skill_hash` null, `skill_found` false. MCP name split, with and without the `mcp_server` object. `compact` and `mcp_prompt` and `Bash` give no event. `in_subagent` set from `agent_id`. |
| `test_privacy.py` | For every fixture, in send mode and dry-run mode: no canary and no raw email anywhere in any request body, the dry-run file, `last_send.json`, `debug.log` (with `USAGE_DEBUG=1`) or stdout. Property keys are a subset of `ALLOWED_PROPS`. A skill name with spaces or shell characters arrives as `invalid`. `identity: email` mode is the one case where the email appears, and only in `distinct_id` and `$set`. |
| `test_config_modes.py` | Opt-out by `USAGE_TRACKING=0`, `DO_NOT_TRACK=1`, `off` file, `CI=true`: zero requests, no files written. No `usage.json`: zero requests. `usage.json` with `enabled: false`, or invalid JSON: zero. `usage.json` with `posthog_host` / `posthog_key`: ignored, request still goes to the fake. No key: zero requests and no dry-run file. `USAGE_DRY_RUN=1`: zero requests, one valid JSON line per event, with and without a key. `USAGE_DRY_RUN_FILE` honoured. Rotation at 5 MB. Precedence env > user config > defaults. Project fallback: remote name, then folder name. Team fallback `unknown`. |
| `test_send.py` | Body has `api_key`, `event`, `distinct_id`, `timestamp`, `properties`; path is `/i/v0/e/`; content type JSON. Server 500, hanging server, closed port, unresolvable host name (`http://localhost:1` style, never a real domain): exit code 0, empty stderr, `last_send.json` has `ok: false`. Non-https, non-loopback host is refused with zero connections. Detached mode (no `USAGE_SYNC`) against the hanging server: `run_hook` returns in under 1 s, and the child is gone within 7 s (poll `last_send.json`). Detached mode against `ok`: the event arrives within 3 s. |
| `test_notice_optout.py` | First SessionStart: stdout is one JSON object with `systemMessage` naming team, project and the opt-out; `notice.json` written; zero requests. Later events with the same `session_id`: zero requests. New `session_id`: events sent, stdout empty. Raising `NOTICE_VERSION` shows it again. Mode `off`: no notice, no `notice.json`. `usagectl off` then a hook run: zero requests; `on` restores. `usagectl status` never prints the key. |
| `test_skills_index.py` | User, project and plugin skills are found with the right `source` and name form. Hash changes when the file changes. Missing or malformed `installed_plugins.json` gives user and project skills only. Caps (1 MB, 500) hold. A new skill folder shows up with no code change. |
| `test_manifests.py` | `plugin.json`, `hooks.json`, `marketplace.json`, `defaults.json`, example files parse. `hooks.json` has the `hooks` wrapper, the four events, the anchored matcher, `async` only on the two frequent events. The matcher regex matches `Skill`, `Agent`, `mcp__a__b` and does not match `TaskCreate`, `Bash`, `NotebookEdit`. `defaults.json` key is empty. No string starting `phc_` other than `phc_test` exists in the tree. Scripts compile under the oldest python3 available (`python3 -m py_compile`). |

Across all files, a shared assertion: exit code is 0 and stderr is empty for every `run_hook` call,
including garbage, empty and truncated stdin, an unwritable data dir, a missing `git` binary (PATH without
git), and a `HOME` that does not exist.

Launcher tests (in `test_config_modes.py`): PATH with no `python3` -> exit 0, no output. `USAGE_TRACKING=0`
-> exits before Python (check with a fake `python3` on PATH that writes a marker file).

## 8. Build phases for implementers

1. **Scaffold**: tree, manifests, `defaults.json`, `hook.sh`, empty modules, `test_manifests.py`. Run tests.
2. **Config and identity** (`common.py`): paths, sources, mode, tags, identity. `test_config_modes.py`.
3. **Events** (`common.py`, `track.py`): fixtures, `build_events`, skills index. `test_events.py`,
   `test_skills_index.py`, `test_privacy.py`.
4. **Sender** (`send.py`) and `fake_posthog.py`: `test_send.py`, detached mode.
5. **Notice, opt-out, `usagectl.py`, skill, README**: `test_notice_optout.py`.
6. **Real Claude Code check, dry run only** (`USAGE_DRY_RUN=1`, no key, no network):
   - `claude plugin validate .` and `claude plugin validate ./plugins/usage-tracking`
     (plugin-marketplaces.md:49, 82).
   - `claude --plugin-dir ./plugins/usage-tracking` in a scratch repo with a `usage.json`. Type a skill, let
     Claude call a skill, spawn a subagent, call an MCP tool, exit. Read the JSONL.
   - Add a temporary line in `track.py` that dumps the raw stdin to a temp file, to confirm: the Skill tool
     input key (`skill`), `command_name` equals the skill folder name, `command_source` values, whether
     the notice `systemMessage` is visible. Replace the doc-based fixtures with these real ones (canaries
     re-planted). Remove the dump line.
   - Check the `extraKnownMarketplaces` shape and the trust and install prompts from a second scratch repo.
   - Check the PostHog capture path and body against PostHog's public docs. Still send nothing.
7. **Review**: one reviewer reads `common.build_events` and `send.py` for anything beyond names.

Each phase ends with the full test run green. Phases 2 to 5 can be separate subagents, in order.
Nobody sets a real key at any point.

## 9. Decisions needing Dikson

1. **Identity**: hashed git email (plan default) or plain email? Plain is easier to read in PostHog; hashed
   keeps addresses, including personal ones, out of a third party.
2. **PostHog project**: who owns it, the key, and US or EU host. Until then the plugin ships inert. Also
   decide whether PostHog should discard client IPs in the project settings.
3. **Key location**: fine to commit the project key in the plugin's `config/defaults.json`? PostHog project
   keys are write-only and made to be public, but it does mean anyone with the repo can send events.
4. **Team and project names**: the list of `team` values to use, so repos tag consistently.
5. **First session unsent**: accept losing one session per person per machine so the notice comes first?
6. **Repo opt-in rule**: accept that nothing is tracked outside repos with `.claude/usage.json`, even for
   skills used elsewhere?
7. **Skills repo location and marketplace name**, and whether everyone (personal-plan users too) can read it
   on GitHub.
8. **Machines without python3, Windows, and cloud sessions** are not tracked in v1. Acceptable?
9. **Plugin name**: this plan uses `usage-tracking` so it is self-describing in the plugin list; the earlier
   report said `usage`.

## 10. Architecture review (Opus, 2026-12-16): changes that override the sections above

1. **PostHog capture API confirmed** from posthog.com/docs/api/capture: `POST <host>/i/v0/e/` with
   `api_key`, `event`, `distinct_id`, `properties`, `timestamp`; batch is `/batch/`. Drop the [memory] flag on
   the path and body. `$geoip_disable` is still unconfirmed: keep it, it is harmless if ignored.
2. **Proxies**: `urllib` honours `HTTPS_PROXY` by default. Keep that for real use (corporate networks); only
   the tests strip proxy variables.
3. **Repo gate stays, but is the tag file**: `.claude/usage.json` is both the opt-in and the place for `team`
   and `project`. Since `enabledPlugins` in project settings already limits the plugin to that repo, the gate
   mainly protects people who also enable it at user scope. Keep it.
4. **Plugin skill discovery** (`installed_plugins.json`) is best-effort and must never raise. If its shape
   can't be confirmed on this machine, leave it in with a test that a missing or odd file yields user and
   project skills only. Plugin skill uses are still tracked by name from hook input either way.
5. **Phase 6 (real Claude Code)**: `claude plugin validate` needs no login, so run it. An interactive or `-p`
   session may have no login in the build container: try once with `USAGE_DRY_RUN=1` and no key; if it
   can't log in, record that real payload capture is still to do on Dikson's machine and keep the doc-based
   fixtures. Never set a real key. Never contact a non-loopback PostHog host.
6. **Python 3.8 floor** and no third-party packages stand. Keep every module under ~400 lines; prefer plain
   functions over classes.
7. **Deliverable location**: build in `/home/user/usage-plugin/`. Do not push or commit anywhere.

## 11. Change after Dikson's answers (Opus, 2026-12-16 16:15 UTC): standalone plugin, on everywhere

Dikson's answers: no separate skills repo, no change to any existing skill, ship tracking as its own
standalone plugin (or a directly connected hook) that hooks in automatically. PostHog: a temporary personal
account first, a team account later; key and US/EU host still pending. Hashing not decided.

Overrides to earlier sections:

1. **Distribution**: this folder is its own repo/marketplace (`usage-plugin`, marketplace name
   `usage-tracking`, renamed from `team-skills`). Nothing goes into any skills repo. Install once per person at
   **user scope**, so it runs in every folder with no per-repo files:
   `claude plugin install usage-tracking --marketplace <path or owner/repo> --scope user`
   (verified flag set on claude 2.1.348: `--marketplace <source>` adds the marketplace in user settings first).
2. **`install.sh`** at the repo root (POSIX sh). Args: `--team <name>` (required), `--key <phc_...>`,
   `--host us|eu|<https url>`, `--identity hashed_email|email`, `--dry-run`, `--hooks-only`, `--uninstall`.
   - Default path: runs the `claude plugin install` command above with the folder's absolute path, then
     writes `~/.claude/usage-tracking/config.json` (team, key, host, identity, dry_run; mode 0600). Prints the
     tracking notice text and how to opt out. Never sends anything itself.
   - `--hooks-only` (the "hook connected directly" route, for anyone the plugin install fails for): copies
     `plugins/usage-tracking/scripts/` to `~/.claude/usage-tracking/bin/` and merges the four hook entries from
     `hooks.json` into `~/.claude/settings.json` with absolute paths instead of `${CLAUDE_PLUGIN_ROOT}`. Merge
     with Python json: back the file up first, add only entries whose command path is ours, keep all other
     keys and hooks, idempotent on re-run. Abort without writing if the file isn't valid JSON.
   - `--uninstall`: `claude plugin uninstall usage-tracking@usage-tracking` if present, removes our hook
     entries from `~/.claude/settings.json` (only ours), leaves config and the `off` file alone.
   - Scripts must work from both locations: compute paths from `__file__`, not `CLAUDE_PLUGIN_ROOT`.
     `plugin_version` read from `../.claude-plugin/plugin.json` when present, else a `VERSION` constant.
3. **Repo gate removed**: mode no longer needs a `.claude/usage.json`. Order becomes: opt-out (env, `off`
   file, CI) -> `.claude/usage.json` with `"enabled": false` -> dry_run -> no key -> send.
4. **Tags**: `team` = `usage.json` `team` > user config `team` > `"unknown"`. `project` = `usage.json`
   `project` > git remote name > git top-level folder name > `project_dir` folder name. `usage.json` stays
   optional and still can only set `team`, `project`, `enabled`.
5. **Identity**: unchanged default (`hashed_email`), switchable with `--identity`; Dikson's call is pending.
6. **Notice**: unchanged mechanism (first session shows it and sends nothing). Text no longer says "in this
   repo"; it says the plugin is installed for you and names team, host or dry-run, identity, opt-out.
   `install.sh` also prints it at install time. Bump `NOTICE_VERSION` to 2.
7. **Skills**: discovery unchanged and read-only; the plugin never writes to any skill folder. Add a test
   that a full hook run leaves every SKILL.md byte-identical (mtime and hash).
8. **Key switch later** (temp account -> team account): re-run `install.sh --key ... --host ...`, which only
   rewrites `config.json`. README says this.
9. `examples/project-settings.json` goes (no per-repo install). `examples/usage.json` stays as the optional
   per-repo override for tags and opt-out.

## 12. Settled PostHog settings (Dikson, 2026-12-16)

- **Host**: PostHog US, `https://us.i.posthog.com`.
- **Identity**: plain git email as `distinct_id`, plus `$set.email`. `hashed_email` stays as an option
  (`--identity hashed_email`).
- **Key**: the PostHog project key (write-only, meant to be public) ships in `config/defaults.json` and in the
  `DEFAULTS` fallback in `common.py`. These are the only two code places allowed to contain a `phc_` key.
- `install.sh --team` stays required; `--key`, `--host`, `--identity` are optional overrides for the later team
  account. `NOTICE_VERSION` is 3 and the notice says: git email, PostHog US, how to opt out.
- Env precedence: a set-but-empty `USAGE_POSTHOG_KEY` or `USAGE_POSTHOG_HOST` overrides the default ("no key").
  `config.json` stores overrides only; an empty key or host there is treated as unset.
- Test safety: `tests/helpers.py` always sets `USAGE_POSTHOG_HOST` to a loopback address and refuses to launch a
  hook or installer run otherwise. No test may contact posthog.com.

## 13. Identity is the Claude account email, not the git email (owner, 2026-12-17)

Replaces the git-email rules in 4.3, 10 and 12. The git email is no longer used for identity anywhere
(git is still used for the project name fallback). Order, first hit wins:

1. `USAGE_USER` env, as given (`identity_mode` `env`).
2. `email` in `~/.claude/usage-tracking/config.json`, written by `install.sh --email <addr>` (`config_email`).
3. `oauthAccount.emailAddress` in `$CLAUDE_CONFIG_DIR/.claude.json`, else `~/.claude.json` (`claude_account`).
   Undocumented shape: missing file, keys or bad JSON are ignored silently; at most 32 MB is read (changed in 14).
4. Cache `~/.claude/usage-tracking/account.json` (`{"email", "checked_at"}`) of `claude auth status --json`
   (`email`, also `emailAddress` or `account.email`) (`claude_auth_cache`). Hooks only read it. The detached
   sender (`send.py`) refreshes it when missing or older than 24 h, with a 4 s timeout, only if `claude` is on
   PATH, only when sources 1-3 gave nothing, after the events are sent, inside the 5 s alarm. Failures are
   ignored and recorded, so they are retried after 24 h. `claude` is never run in the hook's sync path.
5. Random anon id (`anonymous`).

`identity: email` (default) sends the address as `distinct_id` plus `$set.email`. `hashed_email` hashes the same
address; `identity_mode` is then `hashed:<source>`. `NOTICE_VERSION` is 4 and the notice says "your Claude
account email". Code: `scripts/identity.py`.

## 14. Simplified installer (owner, 2026-12-17)

`sh usage-tracking/install.sh` now needs no flags. `--team` is optional (saved team, else one question on a
terminal, else `unknown`). The plugin route falls back to the hooks route by itself when `claude` is missing or
`claude plugin install` fails, and removes any half-installed plugin. It ends with a "Done" block. The paste-in
prompt is `usage-tracking/INSTALL_PROMPT.md`. `.claude.json` limit is now 32 MB, with a regex fast path for the
account email before the full parse.

## 15. Identity is an email asked at install (owner, 2026-12-17)

Supersedes section 13. The Claude account email is not used, because some Claude accounts are shared. All users
are internal, so `install.sh` asks for a work email. Order, first hit wins:

1. `USAGE_USER` env, as given (`identity_mode` `env`).
2. `email` in `~/.claude/usage-tracking/config.json` (`config_email`), written by `install.sh`.
3. Random anon id (`anonymous`).

Removed: the `~/.claude.json` reader, the `claude auth status` cache (`account.json`) and the sender's refresh.
`claude` is never run and `.claude.json` is never read for identity. `identity: hashed_email` hashes the config
email (`hashed:config_email`). `install.sh`: `--email`, else the saved email, else one question on a terminal
(checked: one `@` and a dot after it, 3 tries), else it fails and says to pass `--email`. `NOTICE_VERSION` is 5:
"tagged with the email you gave at install (<email>)". Change it later with `install.sh --email <addr>`.
