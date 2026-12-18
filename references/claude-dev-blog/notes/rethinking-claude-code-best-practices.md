---
title: Rethinking Claude Code best practices
url: https://claude.dev/blog/rethinking-claude-code-best-practices/
author: Lydia Hallie
published: 2026-12-16
fetched: 2026-12-18 (WebFetch summaries of the page, three passes; not full text)
---
## Summary
Best practices have moved from writing prompts to setting up the environment. Models now run for hours, so the work
is making long sessions safe (auto mode, deny rules, sandbox, cloud sessions) and making sure the result passes your
own checks (acceptance tests, a Stop hook, the same CI on every PR, a fresh reviewer). A main session can start
threads for each task. The post ends with a long setup prompt that audits a repo on ten points. We did not run it.

## Key points
- CLAUDE.md: keep only what Claude cannot see in the code, such as the exact test command or a legacy service that
  nothing references. Remove descriptions of the code and folder layout ("your description gets out of date"),
  "think hard" or "be thorough" (the effort level sets that now), all-caps IMPORTANT/MUST, step-by-step procedures
  (a real procedure such as a release fits a skill), old fixes, and anything a linter or hook can enforce. Hard
  rules become deny rules, hooks or CI. `/doctor prompt-audit` checks CLAUDE.md and skills against the current
  model; rerun it after a model change. `/context` shows how much space CLAUDE.md takes. No line limit is given.
- Auto mode is the default permission mode. It ignores the broadest allow rules (`Bash(*)`, `Bash(python*)`) but
  specific ones still count, and `Bash(git push *)` also matches `git push --force`. Remove old allow rules with
  `/permissions`. Tell the classifier what you trust with `autoMode` keys `environment`, `allow`, `soft_deny`,
  `hard_deny` (keep `"$defaults"`); also `autoMode.classifyAllShell`. Auto mode is not a guarantee: in a study of
  1,053 testers about 14% caught a planted dangerous command, auto mode blocked 89%.
- Deny rules run before the classifier. Example list: `Read(/.env)`, `Read(/.env.local)`, `Bash(git * --hard*)`,
  `Bash(git checkout -- *)`, `Bash(git stash drop *)`, `Bash(git clean *)`, `Bash(git restore *)`,
  `Bash(gh pr merge *)`, `Bash(gh api *merge*)`.
- Sandbox (`/sandbox`): deny rules only match command text, the sandbox limits files and hosts for everything a
  command starts. Example turns on `sandbox.enabled` and `failIfUnavailable`, sets `allowUnsandboxedCommands` and
  `autoAllowBashIfSandboxed` to false, lists token variables under `credentials.envVars`, and
  `sandbox.network.strictAllowlist`. Don't put the test runner in `excludedCommands`. Not a security boundary.
- Cloud sessions (`claude --cloud "..."`): fresh clone, no local `.env`, SSH keys or token; network None, Limited or
  Full; setup script; smallest key scope. Cloud threads don't read the repo's `.claude/settings.json`, so CI and
  review must catch what deny rules and hooks would have.
- Write acceptance tests first and review them; prefer end-to-end, property and differential tests. Deny
  `Edit(/tests/acceptance/**)` so Claude cannot edit the tests to pass.
- A `verify` skill (`.claude/skills/verify/SKILL.md`) says how to run and check the project from a fresh clone,
  without a screen, with test data; for each change try the changed part, try something that should fail, show
  output. `/verify` creates one if missing. It is still an instruction, so Claude can skip it.
- Stop hook: run `scripts/check.sh`; exit 0 lets Claude stop, exit 2 sends it back with stderr, exit 1 or anything
  else means the hook is broken. Give up after about three tries (a counter file). Hooks time out after ten minutes
  (`timeout` sets it). Settings shape: `hooks.Stop[].hooks[] = {type: "command", command: "bash", args: [...]}`.
- CI runs the same `scripts/check.sh` on every PR. CODEOWNERS protects `/.github/`, `/.claude/`, `scripts/check.sh`,
  `tests/acceptance/` and build config; it only blocks merges once branch rules require review.
- Review: a fresh session that did not write the code. REVIEW.md, written by whoever owns the code, is read by Code
  Review and `/code-review` (not the GitHub Action) from the default branch, so a PR cannot change its own rules.
  Example content: what counts as Important, a file and line as evidence for every claim, skip lockfiles and
  generated code, at most five nits. Review tiers: docs need no human once checks are green, normal changes one
  reviewer, risky paths two (set by CODEOWNERS, not the author).
- Every few weeks, mine review comments and reverts on the last 50 merged PRs; for each problem seen in at least two,
  propose a test, lint rule or REVIEW.md line.
- Orchestration: one main session starts a thread per task and sees reports, not every step. Run at most three at a
  time, never two that touch the same files. Scheduled tasks can start a session from a timer, a PR or an API call.

## Relevant to us
### Hygiene checks
- Added as advisory items (not scored): `a-codebase-description`, `a-think-hard`, `a-procedure-in-instructions`,
  `a-broad-allow`, `a-stop-hook-exit-one`, `a-no-verify-skill`, `a-no-review-md`.
- All-caps rules: covered by `a-shouting` from the Academy/model-guidance pass (PR 7).
- Not added yet: a missing deny list for irreversible git and gh commands, sandbox off is already scored (check 7),
  CODEOWNERS over `.claude/`, an `Edit` deny on acceptance tests.
### Usage tracking
- Permission mode at session end is already sent; the report now nudges people who end sessions in bypass mode
  toward auto mode.
### Agent building
- Fresh reviewer, at most three parallel threads, reports not steps, acceptance tests before code, and a stop
  rule with a try limit. See `AGENT_KIT_FINDINGS.md`.
