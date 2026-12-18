---
title: How the Claude Code team thinks about verification
url: https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/
author: Addy Osmani
published: 2026-11-16
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The post describes how the Claude Code team verifies changes: run the change itself, gate merges on checks, and let a reviewer work from rules that cannot be edited by the change under review. It recommends three kinds of test to invest in: end-to-end, property and differential tests. It describes a reliability checklist of 39 items that triggers on the diff, and a commit gate with off, observe and enforce modes. About 90% of Claude Code's code is written and reviewed by Claude, according to the post.

## Key points
- If you can pick only one test type, pick end-to-end tests of real user flows. Give the agent a `verify` skill in `.claude/skills/` that boots, drives and inspects the app.
- Use property tests (fast-check, Hypothesis or proptest) for round-trip encoding, invariants, idempotency and optimized-versus-naive equivalence.
- Use differential tests for migrations: run old and new systems on random or sampled traffic, normalize irrelevant differences, and keep a list of approved changes.
- Do not let agents game flaky tests. Forbid skips, sleeps and retries. If the root cause cannot be found, delete the test and record why.
- Read REVIEW.md from the base or default branch, never from the PR, so a change cannot alter its own judge. Review only current commits.
- Stamp commits with their verification, using "none" as a value, so unverified commits can be queried.
- Use a commit gate with `off`, `observe` or `enforce`. It can block commits whose session lacks `/code-review` or `/verify`. After two blocks in a session, the next commit is allowed.
- Escalate to a human after three failed fix rounds.
- Claude usually checks only the 3 to 10 of the 39 checklist items whose diff-readable triggers match.
- A pattern must appear in at least two PRs and be identifiable from a diff, then three agents try to disprove it before a human approves the rule.
- Prune test suites, verification steps and .md rule files regularly, since they only grow otherwise.

## Relevant to us
### Hygiene checks
- Check for a `.claude/skills/verify` skill, and for a hook that runs tests when Claude finishes.
- Check REVIEW.md exists and that the review reads it from the base branch.
- Scan test files for skip, sleep or retry patterns that hide flakiness.
- Check for a commit gate setting and its current mode.

### Usage tracking
- Track reverts, maintainer rejections, and findings tagged Important, Nit or Pre-existing.
- Track commit-gate blocks and false positives in observe mode.
- Grade the reviewer against a size-matched set of clean changes.

### Agent building
- Start new verification gates in observe mode to find false positives before enforcing.
- Keep the review checklist keyed to diff triggers so only relevant items run.
- Replay past bug-finding agents on incident PRs to check whether a miss is detectable.
