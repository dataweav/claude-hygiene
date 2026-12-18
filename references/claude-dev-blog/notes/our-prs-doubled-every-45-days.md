---
title: Our PRs doubled every 45 days. Here's how code review kept up.
url: https://claude.dev/blog/our-prs-doubled-every-45-days/
author: Mohamed Hegazy
published: 2026-12-08
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The Claude team's pull request volume roughly doubled every 45 days, so they changed code review from uniform human approval to risk-tuned automation. Approval policy became fine-grained, risk classification became a simple model judgement, and the reviewer was tuned to comment less. Evals are built from real outcomes such as incidents, reverts and blocked canaries rather than review comments. The post reports falling revert rates and shorter approval and release times. It names no config files, settings or commands.

## Key points
- Make approval policy fine-grained: classify what kinds of change a file allows, not just whether the file is sensitive. Reapprove only when a PR's intent or shape changes.
- Build evals from outcomes (incidents, public issues, reverts, fix-forwards, blocked canary promotions), not from review comments.
- Keep the risk classifier simple: describe the product, its risks and where fixes are costly, then have a model classify each change. The team's multi-factor decision tree was too strict.
- Tune the reviewer: skip drafts, comment on patterns rather than every instance, focus on important issues over nits, and have later rounds review only new changes.
- Use a default top-level policy with nested policy files per folder or product, so teams can tune risk classes.
- Keep an outer loop: check outcomes and eval baselines daily, and update classifiers when metrics slip.
- Automate the path to merge, but keep it non-approving. PR Steward fixes merge conflicts and failing tests but never approves or merges. When main breaks, it waits for the fix before updating other branches.
- Tie the CLI startup path to the smallest set of components needed to start, so other code cannot crash startup.
- Reverts per 1,000 changes fell from 4.9 in June to 1.6 in October. About 96% of changes had one human or fewer by early November.

## Relevant to us
### Hygiene checks
- Check for nested policy or review files per folder, with a top-level default, so folder owners can tune rules.
- Check that sensitive paths have an explicit rule that does not depend on a diff's size.
- Check whether review settings skip drafts and cap nit comments.

### Usage tracking
- Track reverts per 1,000 changes, and the share of changes that needed zero or one human approval.
- Track median wait time from PR open to approval and to production.
- Compare automated review's catch rate on real incidents against an eval set.

### Agent building
- Keep classifier prompts short and describe risks in plain language rather than a rule tree.
- Make automation that prepares a PR for merge (conflicts, failing tests) separate from anything that approves it.
