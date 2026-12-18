---
title: How the Claude Code team does code review
url: https://claude.dev/blog/solving-code-review-at-anthropic/
author: Addy Osmani, Morgan Westlee Lunt, Qing Wang
published: 2026-10-15
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The Claude Code team kept human review but moved most of the reading to automated checks, aiming for the least human time that does not raise reverts or incidents. Risk tiers decide how many humans must approve a change: low risk needs none once automated checks pass, and sensitive paths and CI workflow files always need a person. Review is capped at three rounds, and the reviewer is scored daily against an eval set built from past incidents. From June to September, merged PRs more than doubled while the revert share fell by over 40%.

## Key points
- Keep CLAUDE.md short, with stack, conventions and goals. Write REVIEW.md to say what failure looks like in the repo, cap nits, list paths to skip, and require file and line evidence.
- Run `/code-review` and `/security-review` locally. An open-source security review GitHub Action is also available.
- Set each repo's review depth in Code Review to Quick, Standard or Deep. Use Deep where a missed bug is expensive.
- Risk tiers: low risk (docs, copy, flagged additive changes) needs no human once checks pass. Medium needs one person. High needs two. Sensitive paths and CI workflow files always need a person. Only trusted authors get the lighter paths.
- Use CODEOWNERS and branch protection, and dismiss approvals on new commits. A bot's approval never counts as a human's.
- Cap review at three rounds, then ask the author to reconsider the approach. After the first few passes, re-review only the new diff, flag the whole class of bug, and do not repeat findings already posted.
- Use a merge queue, feature flags (turned off without a deploy), internal use first, and the `latest` channel before `stable`.
- Turn past incidents and reverts into an eval set, and score the reviewer against it daily whenever its prompts, tools or model change.
- Key numbers: monorepo changes per day rose from about 2,500 in May to over 30,000 in September. Passing after one review-and-fix round rose from 65% to 78%. Needing five or more rounds fell from 8.9% to 1.5%.

## Relevant to us
### Hygiene checks
- Check CLAUDE.md length and that it states stack, conventions and goals.
- Check REVIEW.md for a nit cap, skip paths, and a requirement for file and line evidence.
- Check for CODEOWNERS, branch protection, and whether approvals are dismissed on new commits.
- Check whether `/security-review` runs in CI for the repo.

### Usage tracking
- Track human approvals per PR (median and 95th percentile), human comments, and wait time, with reverts and incidents as the guardrail.
- Track review rounds to pass and the share of PRs passing after one round.
- Track the share of flagged issues that were already in the code before the change.

### Agent building
- Build an eval set from past incidents and reverts, and score the reviewer on it whenever its prompt, tools or model change.
- Stop automated review after a fixed number of rounds and escalate the design question to a human.
