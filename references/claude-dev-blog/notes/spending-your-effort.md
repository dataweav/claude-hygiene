---
title: "Using Claude Code: Spending your effort"
url: https://claude.dev/blog/spending-your-effort/
author: Thariq Shihipar
published: 2026-09-25
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
The article explains effort as roughly how much compute and independent judgment Claude spends on a task. Higher effort means more verification, more edge-case testing and more of Claude's own decisions, at the cost of time and tokens. It pays most on tasks with hidden edge cases, such as security, hardware and ML work, and gives a feature-development loop that uses low effort for drafting and high effort for verification. The results come from internal benchmark runs and are described with caveats.

## Key points
- `/effort` changes effort in Claude Code, even mid-conversation. Levels are low, medium, high and max, with xhigh also appearing in the benchmarks.
- Rule of thumb: low for brainstorming, sketching and easy changes; medium for regular feature work; high for verification-heavy work and bugs in brownfield code; max for autonomous work on hard problems such as end-to-end builds or finding security vulnerabilities.
- Feature loop: give Claude a spec and have it interview you about gaps; implement on low; review and iterate on low; verify and test on high.
- Build times from the fitness-app example: underspecified spec took 1.5 minutes at low, 11 minutes at high and 67 minutes at max. A detailed spec took 16 minutes at low and 33 minutes at high.
- Terminal-Bench 3.0 (70 tasks, 5 attempts each): Fable 5.1 passed 140 of 370 attempts at low and 214 at max. Median tokens per attempt were 73k at low and 222k at max.
- Pass rates for Fable 5.1 from low to top effort: Security 64% to 87%, Hardware 34% to 75%, ML 54% to 73%, Science 41% to 61%, Software 43% to 56%, Media 18% to 30%, Operations 12% to 22%.
- Caveats in the footnote: runs were internal with production safety interventions off, and security tasks ran with no internet access.

## Relevant to us
### Hygiene checks (things a script could detect in a Claude Code setup: CLAUDE.md, settings.json permissions, hooks, skills, agents, REVIEW.md, CI)
- Nothing direct.

### Usage tracking (what to measure about skill/tool/agent use, cost, effort, review)
- Effort level used per task, paired with pass or fail and tokens used, to see whether higher effort is paying off on a given task type.
- Time to finish at each effort level for the same task.

### Agent building (how to design agents, skills, subagents, interviews, routines, evals)
- Use a spec interview step before building, so missing details come up first.
- Build at low effort, then verify at high effort, rather than using one level throughout.
- Reserve max for autonomous runs on hard problems, since the token and time cost is large.
