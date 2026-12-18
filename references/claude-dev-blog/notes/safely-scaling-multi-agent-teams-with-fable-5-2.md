---
title: Safely scaling multi-agent teams with Claude Fable 5.2
url: https://claude.dev/blog/safely-scaling-multi-agent-teams-with-fable-5-2/
author: Barry Zhang, Tianyi Peng, Elle Najt, Keller Scholl, Lance Martin
published: 2026-11-09
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The post reports a toy experiment in which one lead agent and 999 helper agents reproduced a formal Lean proof of Fermat's Last Theorem in 28.7 hours, using general tools and no specialized platform. The safety design is the main lesson: each agent ran in its own sandboxed VM with no network except a gateway, no API keys, and no messaging tools, coordinating only through Git and a shared database. Monitors checked every tool call, and the run had no blocked calls over more than one million. The authors present these as practices rather than formal recommendations.

## Key points
- Each agent gets its own lightweight VM with no network access. The only outbound path is a pipe to a gateway. Sandboxes hold no API keys or credentials.
- Agents coordinate only through Git and a shared Postgres database, not by messaging.
- Agents push only to their own branch and open merge requests into `main`. A separate merge job refuses only on conflicts or faults such as unrelated history.
- The database runs under a shared unprivileged role. Each SQL statement has a 5-second limit, and writes above 256 MiB are refused. Five tables are used: `announce`, `assign`, `notes`, `subtasks` and `landed`.
- The gateway tags each request with the agent's identity from outside the sandbox.
- Agents run as an unprivileged user with sudo removed, and their tools cannot read or change the agent loop.
- A prompted LLM classifier, fail-closed and blocking, checks every tool call. A block on the lead would stop the run; a block on a helper removes only that helper.
- Offline monitoring reviews the team's actions afterward against the same threat models.
- A single shared machine hit limits at about 100 agents, so each agent got its own VM.
- The lead split work into crews of 16 to 17 helpers per statement and reassigned helpers as statements were proved.

## Relevant to us
### Hygiene checks
- Check that agent or sub-agent environments hold no API keys or credentials, and that network access is limited.
- Check permission deny rules in settings.json that protect the agent loop, hooks and own config files from being edited.
- Check that any monitoring hook fails closed when it cannot decide.

### Usage tracking
- Track total tool calls, blocked calls and near-blocks, as the post does.
- Track output tokens per completed task and how often a helper gives up early.
- Record reminders sent to a lead agent about elapsed time.

### Agent building
- Give agents one coordination channel, such as Git plus a shared table, and no messaging tools.
- Limit each agent's writes to its own branch, and use a separate job to merge.
- Set time and size limits on shared database statements to bound damage from a bad query.
