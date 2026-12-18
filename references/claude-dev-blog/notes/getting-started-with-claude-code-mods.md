---
title: Getting started with Claude Code mods
url: https://claude.dev/blog/getting-started-with-claude-code-mods/
author: Addy Osmani
published: 2026-10-01
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
A mod is a small JavaScript or TypeScript hook that lives inside a Claude Code plugin. It runs in the session, can observe, rewrite or answer events, and can draw custom UI in the terminal or desktop app. The article builds a roughly 80-line mod called Token Weather, which shows a context-window forecast above the prompt, and then tours two larger mods, Blast Radius and Replay Theater. It also stresses that mods run with Claude Code's own access and are written by their publishers, not Anthropic.

## Key points
- Requires Claude Code 2.1.287 or later (check with `claude --version`). Mods are on by default.
- Plugin layout: `.claude-plugin/plugin.json` (add `"types": "./types/index.d.ts"` when declaring state), `hooks/hooks.json` listing modules under `"modules"`, `hooks/token-weather.mjs` for the code, `types/index.d.ts` for the state contract, `tests/token-weather.test.ts`, and `.claude-plugin/marketplace.json` only for sharing through a marketplace. Claude Code writes `.claude-plugin/types/` itself.
- Commands: `claude --plugin-dir ./token-weather` loads a local folder; `claude --debug` logs invalid hook trees; `claude plugin validate ./token-weather` checks manifest and module; `claude plugin test ./token-weather` runs the `*.test.ts` files; `claude plugin install token-weather@my-mods --scope user` installs. In session, `/reload-plugins` reloads, and a restart fixes a mod that does not appear.
- Hook shape is `on(event, matcher?, hook)`, with `next(e)` passing the event along. Each dispatch has a 10 second limit, and time spent inside `$` calls does not count.
- Use `$.state.get` and `$.state.set` for data that must survive hot reloads. Module-level variables do not.
- `$.session.usage()` returns `context.tokens`, `context.window` and `context.percent`, which Token Weather uses for its forecast bands: under 25% Clear, 25 to 49% Cloudy, 50 to 74% Showers, 75 to 89% Storm, 90% and above Compact soon. It keeps 12 readings.
- Blast Radius shows what a command would change before it runs, with `1` to proceed and `2` to cancel. It reads only the command text, so `$(...)`, aliases and scripts can get past it. Use permission rules for hard blocks.
- Replay Theater opens with `/replay` (or `r`) and steps through the last turn's edits.
- Read a mod's repo before installing it, and install only from trusted people. Finished examples are in `anthropics/claude-code-playground` under `claude-code/mods/`. Plugins are submitted at `claude.ai/directory/manage`.

## Relevant to us
### Hygiene checks (things a script could detect in a Claude Code setup: CLAUDE.md, settings.json permissions, hooks, skills, agents, REVIEW.md, CI)
- For each plugin, check that `plugin.json` parses, that every module in `hooks.json` exists, and that a `types` field is present when state is declared.
- Run `claude plugin validate` and `claude plugin test` in CI for any in-house plugin.
- Flag third-party plugins or hooks installed at user scope, since they run with full Claude Code access.

### Usage tracking (what to measure about skill/tool/agent use, cost, effort, review)
- Hook dispatch time against the 10 second limit, to catch slow hooks before they fail.

### Agent building (how to design agents, skills, subagents, interviews, routines, evals)
- Do not treat a command preview as a security boundary. Use permission rules for anything that must be blocked.
