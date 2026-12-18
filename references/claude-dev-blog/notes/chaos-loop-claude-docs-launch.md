---
title: Using a "chaos loop" to harden the Claude Docs launch: 60 server errors across billions of requests
url: https://claude.dev/blog/chaos-loop-claude-docs-launch/
author: Vivek Nair
published: 2026-11-17
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The team hardened the Claude Docs service before launch with a "chaos loop": Claude generated load scripts that sent about 10x real traffic at a staging copy and broke things on purpose, then Claude fixed what failed. Claude was connected to telemetry through an MCP server such as Datadog, and the team chose a stack Claude could measure easily. Hard-to-undo changes such as schema changes went through human approval with options and a recommendation. The launch saw 2 billion requests, 60 server errors and no rollbacks. The post names no config files or settings.

## Key points
- Connect Claude to your observability tool. Most providers offer an MCP server.
- Have Claude write a load script that sends about 10x real traffic at staging and breaks things on purpose: kill an instance, stall the database, deploy during a traffic spike.
- Choose a stack Claude can measure easily. The author chose Rust with as few dependencies as possible.
- Write down the key technical invariants before starting. Examples given: docs must open almost instantly, and an acknowledged edit must still be present afterward.
- Require approval for hard-to-undo changes. Claude stops and offers a few options with a recommendation.
- Key numbers: 4.6M+ docs created by September 22; about 50 memory-optimized pods, down from an estimated 500+; one doc's memory cut from about 3 GB to about 180 MB; 629 production rollouts in September; 11 to 30 concurrent sub-agents.
- Cost: roughly $125,000 in inference for the launch, and an estimated $3,000 to $10,000 for a smaller two-week push.

## Relevant to us
### Hygiene checks
- Check whether CLAUDE.md lists the project's key invariants, so agents see them.
- Check whether an MCP server for telemetry is configured in settings, if the team uses one.
- Nothing else direct: the post names no settings, hooks or files.

### Usage tracking
- Track concurrent sub-agent count and total inference cost per run.
- Track server or test failures found by load or chaos runs, and whether any change required rollback.

### Agent building
- Gate hard-to-undo changes (schema, storage) behind human approval with options and a recommendation.
- Use chaos or load scripts as a repeatable test that the agent can run and iterate against.
