---
title: Getting the most out of Opus 5.5 in Claude and Claude Code
url: https://claude.dev/blog/getting-the-most-out-of-opus-5-5/
author: Addy Osmani
published: 2026-09-22
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
A Playbooks guide to working with Opus 5.5 in the Claude apps and Claude Code. The main advice is to state the whole task with a clear finish line, drop "think hard" style phrasing because the model already decides how much to think, and write rules into CLAUDE.md about when to keep going and when to stop. It also covers steering long runs with a TASKS.md checklist, splitting large audits across subagents, and asking the model to flag what it could not confirm. The last section explains safeguard flags, which can move a chat to an older model, and how to switch back.

## Key points
- Add a "keep going vs. stop" rule to CLAUDE.md: keep going when a step needs no input; stop only when blocked on the user or before anything destructive (deleting data, force-pushing, changing things outside the repo).
- End every run with three headings: "Blocked on me", "Changed", "Found".
- Keep a checklist in TASKS.md for long runs.
- Split big audits into subagents rather than one long pass.
- Ask for unverified items to be marked, with where the model looked, e.g. "Mark anything you couldn't confirm, and say where you looked."
- For reviews, ask for "only problems you'd block the merge for."
- Claude Code commands named: `/model` (switch back to an older model), `/config` (the "Switch models when a message is flagged" setting), `/feedback` (report a wrong flag), `/fast` (fast mode; needs extra usage and costs more per token), and Esc twice to edit the last message.
- In the Claude apps, to be asked before a model switch: Settings > Capabilities, turn off "Switch models when a message is flagged."
- Keep permission prompts on for destructive commands.
- No performance numbers are given; reading time is 9 minutes.

## Relevant to us
### Hygiene checks
- Script can check that CLAUDE.md contains a stop/continue rule and the three report headings.
- Script can check settings.json permissions still prompt for destructive commands (e.g., force-push, rm).
- Confirm the "Switch models when a message is flagged" setting is set as intended.

### Usage tracking
- Count how often long runs stop to ask the user, and what they were blocked on.
- Track how many reported items are marked "could not confirm" per review.
- Track /fast usage, since it costs more per token.

### Agent building
- Use a TASKS.md checklist as the state file for long multi-step runs.
- Split large audits into parallel subagents with separate outputs.
