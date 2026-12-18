---
title: A practical guide to shipping with Claude Code (browser title; the slug is "the work after you open a PR")
url: https://claude.dev/blog/the-work-after-you-open-a-pr/
author: Addy Osmani
published: 2026-11-24
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The post covers what to do after a pull request is opened, in three stages: solo use, repo files, and team rollout. Solo, you run `/code-review` before pushing and use `/ship` to commit, push, open the PR and watch it. Repeated review feedback should be captured in repo files such as CLAUDE.md, REVIEW.md and skill files, with a pattern appearing in at least two PRs before it becomes a rule. Team rollout needs admins to protect the default branch and configure a `.claude/approvals.yml` in observe mode first. The post warns that the watch runs test scripts with the user's credentials.

## Key points
- Run `/code-review` on your branch before pushing. Levels run from low to max, e.g. `/code-review high 1234`. Options include `--fix` and `--comment 1234`.
- Run `git status` before `/ship`, since it commits pending changes with something like `git add -A`. Esc aborts.
- `/ship` options include `/ship high`, `/ship 41`, `/ship stop` and `/ship terms`. It watches the PR for up to seven days. It will not commit secret-like files or rule files (CLAUDE.md, REVIEW.md, .claude/, .github/), and it will not commit in public repos.
- Run `gh auth login` first. The watch needs the laptop awake and the session open, uses quota, and does not run in bypass-permissions mode.
- Claude escalates redesigns and unresolved security issues, and stops after three pushes per issue.
- CLAUDE.md is read by Claude Code, local `/code-review`, Code Review and PR Steward. REVIEW.md is read by Code Review but not by local `/code-review`.
- A pattern should repeat on at least two PRs before it becomes a rule in `.claude/skills/steward/SKILL.md` or `.claude/skills/verify/SKILL.md`. Keep a human approval on rule changes.
- Team setup: protect the default branch, require approval on the latest push, and keep the Claude GitHub App off the bypass list. Start `.claude/approvals.yml` with `mode: observe` and `seats: 2`. Keep the `advisory: [claude/code_review]` line.
- Add a no-override rule for sensitive paths such as `src/auth/**`, `src/billing/**` and `.github/**`, with at least one human seat.
- Override rules and custom classifiers in `.claude/classifiers/<name>/def.yml` are billed, even in observe mode.

## Relevant to us
### Hygiene checks
- Check that CLAUDE.md, REVIEW.md, `.claude/skills/verify/SKILL.md` and `.claude/skills/steward/SKILL.md` exist and are not stale.
- Check for `.claude/approvals.yml`, its mode (observe or enforced), and a no-override rule for sensitive paths.
- Check that the default branch is protected and the Claude Approvals check is required.

### Usage tracking
- Track how often observe-mode decisions disagree with human reviewers before enforcement.
- Track billed override rules and classifiers, plus watch quota use.
- Track how many `/ship` watches stop at the three-push limit or escalate.

### Agent building
- Capture repeated review feedback as rules only after it recurs on at least two PRs, and keep a human on rule changes.
- Do not run the watch on repos where the people able to merge are not trusted, since test scripts run with the user's credentials.
