---
title: A harness for every task: dynamic workflows in Claude Code
url: https://claude.dev/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code/
author: Thariq Shihipar and Sid Bidasaria
published: 2026-06-02
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
Announces dynamic workflows in Claude Code, where Claude writes a custom multi-agent harness for a task as a JavaScript script that spawns subagents, each with its own context window. The authors say this helps with agentic laziness, self-preferential bias and goal drift. The article describes six composable patterns (classify-and-act, fan-out-and-synthesize, adversarial verification, generate-and-filter, tournament, loop until done) and many use cases. It also gives token-budget and saving/sharing tips, and warns that workflows often use more tokens and suit only complex, high-value tasks.

## Key points
- Script API: `agent(prompt, opts)`, where `prompt` is the only required input. Options: `schema` (validated JSON), `model` (opus, sonnet, haiku), `isolation` (worktree or remote), `agentType` (subagent).
- Helpers: `parallel()` fans out and waits for all; `pipeline()` streams each item through every stage.
- Trigger word: `ultracode`.
- Commands and keys: `/deep-research`, `/loop`, `/goal`, the AskUserQuestion tool, and `s` in the workflow menu to save a run.
- Paths: `~/.claude/workflows`, `~/.claude/skills/deep-verify/` (with `SKILL.md`, `verify-claims.workflow.js`, `rubric.md`).
- Token budget example given in plain words: "use 10k tokens".
- Sample run stats: review-changes (14 agents, 482k tokens, 6m 12s); deep-research (22 agents, 1.1M tokens, 11m 3s).
- Use-case examples include migrations, deep verification, triage at scale and evals; not recommended for simple tasks.

## Relevant to us
### Hygiene checks
- Check for `~/.claude/workflows` or project workflow files that run without a token budget.
- Check that workflow scripts that spawn agents with `isolation` set are reviewed before running.

### Usage tracking
- Measure agents spawned, total tokens and wall time per workflow run (the article's stats show what to record).
- Compare token cost of dynamic workflows against single-agent runs for the same task.
- Track which workflow patterns (verification, tournament, fan-out) are reused.

### Agent building
- Use the adversarial-verification and rubric-plus-verifier pattern for review and claim checking.
- Use `schema`-validated outputs so results can be filtered and synthesized by script.
- Save reusable workflows and share them, rather than rebuilding them per task.
