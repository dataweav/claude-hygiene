---
title: Claude Code in the cloud: a field guide to cloud sessions
url: https://claude.dev/blog/claude-code-in-the-cloud/
author: Addy Osmani
published: 2026-10-06
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
Cloud sessions run Claude Code on a fresh virtual machine for each task, with the repository cloned onto a new branch. That lets several tasks run in parallel without interfering, and each one ends as a branch that can become a pull request. The guide covers when cloud beats local, seven workflows, how to connect GitHub, how to set up environments so Claude can check its own work, and common questions. It is organized as a playbook with copy-paste commands.

## Key points
- Start a task with `claude --cloud "<task>"`. Use `claude --permission-mode plan` for plan-first work, `claude --teleport` (or `/teleport`, `/tp`) to pull a cloud session down, and `claude -p "<prompt>" --cloud <session-id>` to continue one.
- Push your commits before `claude --cloud`, because the VM clones from GitHub. Commit often on long tasks, since idle VMs are reclaimed.
- Each VM has about 4 vCPUs, 16 GB RAM and 30 GB disk. Setup scripts should finish in about 5 minutes and must exit 0. The environment cache rebuilds when the setup script or allowed hosts change, and about every 7 days.
- Put test and run commands in CLAUDE.md. Put SessionStart hooks such as `npm install` in `.claude/settings.json`. `CLAUDE_CODE_REMOTE` tells a SessionStart hook it is running in the cloud.
- Commit `.claude/` (skills and commands) and `.mcp.json` so they reach the cloud. Personal `~/.claude` config does not.
- Network access levels are None, Trusted (the default), Custom and Full. Changes reach running sessions within about 1 minute.
- Foreground commands time out after 2 minutes by default and 10 minutes at most, then continue in the background for up to 30 more minutes. `BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS` change those defaults.
- Environment variables are in .env format and visible to anyone using that environment, so keep secrets out of them.
- Commits from cloud sessions carry a `Claude-Session` trailer that links to the transcript.
- Parallel sessions draw on plan limits in parallel, so five sessions use limits about five times as fast. Routines run at most hourly on a schedule. A project can start up to 200 new threads per day.
- Cloud sessions are not available for Zero Data Retention organizations.

## Relevant to us
### Hygiene checks (things a script could detect in a Claude Code setup: CLAUDE.md, settings.json permissions, hooks, skills, agents, REVIEW.md, CI)
- Check that `.claude/settings.json` SessionStart hooks exist and are expected to exit 0 quickly.
- Check that CLAUDE.md states the test and run commands.
- Check that `.claude/` skills, commands and `.mcp.json` are committed to the repo and not only in a personal config directory.
- Scan environment variable definitions for secret-looking names, since they are visible to every user of the environment.

### Usage tracking (what to measure about skill/tool/agent use, cost, effort, review)
- Count cloud sessions per day and how many end in failure or timeout.
- Count commits carrying the `Claude-Session` trailer, to link code back to its session.
- Watch plan-limit consumption when several sessions run at once.

### Agent building (how to design agents, skills, subagents, interviews, routines, evals)
- Ask for proof of a result in the prompt, such as running the test suite a fixed number of times.
- Nothing else direct.
