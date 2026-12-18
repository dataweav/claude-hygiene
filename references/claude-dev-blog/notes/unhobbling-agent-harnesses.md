---
title: Unhobbling agent harnesses
url: https://claude.dev/blog/unhobbling-agent-harnesses/
author: Lance Martin
published: 2026-12-08
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The post argues that agent harnesses need to balance adding structure against getting out of the model's way. Scaffolding that helped an older model can over-constrain a newer one. It lists patterns to remove: verification rituals, redundant review steps, prescribed reasoning steps, narrow single-purpose tools, fixed sub-agent roles, undersized token budgets, and emphasis boosters. It recommends running prompt and harness audits, then testing each change with evals that compare score and cost.

## Key points
- In Claude Code, run `claude update`, then `claude`, then `/doctor prompt-audit` to audit files such as CLAUDE.md and skills.
- For custom harnesses on the Claude Platform, use `/claude-api prompt-audit` for prompts, tool descriptions and skills, and `/claude-api harness-audit` for harness code.
- Remove emphasis words such as IMPORTANT, MUST and CRITICAL. Control effort with the `effort` parameter rather than adding "be extra careful" boosters.
- A reviewer that checks every tool call raised cost about 89% with no accuracy gain. Use a final completion check instead, such as `/goal` in Claude Code.
- A ritual telling Claude to re-look up an order raised cost about 23% with no accuracy gain.
- A mandate to delegate fact-finding raised cost about 55%. Explain when delegation is worthwhile instead.
- A 6,000-token budget resolved 41% of late-shift tickets, versus 100% at 40,000 tokens. Show Claude the real time and token limits, and keep hard limits only as backstops.
- Claude Code removed over 80% of its system prompt for Opus 5 and Fable 5 with no measurable loss on coding evals.
- Prefer general tools with simple interfaces, such as shell or SQL, over overlapping single-purpose tools. Keep narrow tools that enforce a boundary.
- Give the goal, the reasons and completion criteria. Prescribe steps only when order or completeness matters.

## Relevant to us
### Hygiene checks
- Scan CLAUDE.md, skills and agent files for emphasis boosters (IMPORTANT, MUST, CRITICAL) and for scripted step-by-step reasoning.
- Flag rules with no stated reason or applicability condition, and rules that look outdated.
- Check that a prompt-audit pass has been run recently after a Claude Code update.

### Usage tracking
- Track cost per completed task and accuracy, before and after any prompt or harness change.
- Count reviewer or verification calls per tool call, since per-call review was costly with no gain.
- Record the token and time budgets given to agents, and whether runs hit them.

### Agent building
- Give agents goals and completion criteria, not fixed process steps, unless order matters.
- Avoid sub-agent roles that copy an org chart. Explain when to delegate instead of requiring it.
- Prefer a shell or SQL tool over several overlapping narrow tools.
