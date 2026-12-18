---
title: Automating eval design and hillclimbing with Claude
url: https://claude.dev/blog/automating-eval-design-and-hillclimbing/
author: Lance Martin
published: 2026-09-28
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The article describes additions to the claude-api skill for designing evals and then improving an app against them without fooling yourself. `/claude-api build-eval` builds an eval inside your codebase, and `/claude-api hillclimb` makes one change at a time to improve the app, checking a held-out split to catch overfitting. The worked examples cover cutting cost while holding accuracy, and raising accuracy on a skill eval. It is a playbook for eval-driven iteration rather than a settings guide.

## Key points
- Eval tasks should mirror production. Stronger models and higher effort should score higher; if they do not, suspect ambiguous tasks or a miscalibrated grader. The best model at top effort should sit well below 100%.
- `/claude-api build-eval` takes inputs in this priority order: production transcripts (after asking about retention and sensitive data), bug reports and tickets, 5 to 10 hand-written cases, then cases synthesized from the codebase. It shows a review page and waits for confirmation.
- Graders are either programmatic (exact match, fixed label set, JSON schema, passing tests) or an LLM judge for open-ended output. The judge must not be the model under test. Rubrics are checkable claims, not 1-to-5 scales.
- Diagnostics: run the grader twice on the same output for consistency, check for timeouts and cut-off answers, and warn if the baseline is about 95% or higher.
- Outputs are the cases, grader, runner, one JSON line and one transcript per case, and a results page that loads nothing from the network.
- `/claude-api hillclimb` asks for the goal first and splits cases at random into train and test. The user picks what may change: system prompt, skills, tool descriptions, model, effort, or harness code. Each round makes one patch aimed at a root cause.
- A patch is kept only if both train and test improve. It is reverted if only train improves (overfitting) or if either score drops. After 2 or 3 stalled rounds, remaining train failures are sorted by cause.
- Before round one, the skill checks that eval noise is smaller than the smallest improvement worth acting on.
- Cost example: 44 tickets (30 train, 14 held out). Opus 4.8 at high effort scored 74.4% at 4.6 cents per ticket. The final setup scored 90.5% on held-out tickets against 78.6% for the original, at about a fifth of the cost.
- Performance example: a claude-api skill eval went from 66.1% to about 87.9% through added sections, table fixes and a reflection step that found outdated API shapes.
- Start with `claude update` (the skill ships with Claude Code), then run `/claude-api build-eval` or `/claude-api hillclimb`.

## Relevant to us
### Hygiene checks (things a script could detect in a Claude Code setup: CLAUDE.md, settings.json permissions, hooks, skills, agents, REVIEW.md, CI)
- Check whether an eval set exists in the repo with a recorded train/test split.
- Flag eval runs with a baseline at about 95% or higher, which leave little room to measure gains.
- Check that the grader model differs from the model under test.

### Usage tracking (what to measure about skill/tool/agent use, cost, effort, review)
- Pass rate and cost per case for each model and effort setting, with the per-case transcripts kept.
- Run-to-run noise on the same case, so a change is only counted when it exceeds that noise.
- Train and test scores tracked separately across hillclimb rounds.

### Agent building (how to design agents, skills, subagents, interviews, routines, evals)
- Keep a held-out test split and never paste failure content into the prompt.
- Choose surfaces that are cheap to change and revert, such as prompts and skills, and keep score changes attributable to one edit.
- Use a cost objective when the eval is saturated, holding accuracy at parity.
- Keep answers out of the model's reach so the agent cannot reward-hack the grader.
