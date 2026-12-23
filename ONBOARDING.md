# Onboarding: find your level, then take one step

Anthropic's Academy has free lessons. Nobody here has to read all of it. This page points each level at one or two items. Academy is Anthropic's, it is free, and it is not ours. The links below were read on 2026-12-17.

## Find your level

It is a ladder, not a box. Everyone starts somewhere, and you can stop on any step. Nobody needs L4 to get value.

### L1: Claude chat only
- You can tell: you type a question into Claude chat and copy the answer out.
- Next step: pick one task you do every week and do it in chat today, with the file or text pasted in.
- Academy:
  - [Getting started with Claude](https://academy.claude.com/tutorials/getting-started-with-claude) (tutorial, 5 min)
  - [Explore what Claude can do for you](https://academy.claude.com/use-cases/explore-what-claude-can-do-for-you) (use case, 15 min)

### L2: chat with projects and files
- You can tell: you keep a project or a folder in Claude and upload files to it.
- Next step: write the three lines you keep retyping (who you write for, your format, what to avoid) into the project instructions.
- Academy:
  - [Intro to Projects](https://academy.claude.com/tutorials/intro-to-projects) (tutorial, 7 min)
  - [Build and share tools in Claude with custom artifacts](https://academy.claude.com/tutorials/build-custom-artifacts-with-claude) (tutorial, 9 min)

### L3: you use skills
- You can tell: you have a skill, or you have asked Claude to follow the same steps again and again.
- Next step: turn your best repeated task into one skill with the first tutorial below, then try it on a real case.
- Academy:
  - [Creating your first skill](https://academy.claude.com/tutorials/creating-your-first-skill) (tutorial, 4 min)
  - [Getting started with connectors](https://academy.claude.com/tutorials/getting-started-with-connectors) (tutorial, 4 min)

### L4: power user (Claude Code, agents)
- You can tell: you work in Claude Code, or you run several steps with little help from you.
- Next step: before you build, ask whether the job is one request, a workflow or an agent. Then use `rolepack/START.md`.
- Keep it lean: newer Claude models need fewer and plainer rules. If your CLAUDE.md or skills were written for older models, run `/doctor` in Claude Code and read "Also worth a look" in the hygiene report. Why: `references/NOTES.md`.
- Academy:
  - [One request, a workflow, or an agent](https://academy.claude.com/tutorials/one-request-a-workflow-or-an-agent) (tutorial, 10 min)
  - [Claude Code 101](https://academy.claude.com/courses/claude-code-101) (course, 1.5 hr)

## Your weekly plan (one person or a small team)

Start here. You need no team and no owner.

1. Once a week, run `python3 hygiene_check.py --weekly --name <name> --weekly-dir <shared folder>`. Leave out `--weekly-dir` if you want the snapshot to stay on your machine.
2. The report opens with "Your plan this week": your 3 gaps, each with a paste-in fix. Paste the fix into Claude to make it.
3. Nobody marks anything done. Next week's run shows each of the 3 as "Closed", "Still open" or "Can't tell".
4. To see your own use of Claude, run `python3 usage-tracking/report.py --events <file> --me <email>`. It shows only your rows and your signals, each with a next step. `python3 usage-tracking/report.py --local` shows your own numbers from your own machine, with no PostHog access.

The snapshot holds check results and your plan as check ids, with no file text and no settings values. It leaves your machine only if you save it to a shared folder.

## When you are 3 or more: the optional owner view

The owner keeps the team's setup healthy. The owner is often a user too, so find your own level above first. The team view is optional and starts at about 3 people. Under 3, it prints only a note, and each person's weekly run is their plan.

1. The owner runs `python3 hygiene_check.py --team <shared folder>`. It shows team totals, the top 3 gaps, a ready nudge to paste into team chat, and who can help with each gap.
2. For usage, the owner runs `python3 usage-tracking/report.py --events <file>`. It shows team totals, the top 3 signals, and a next step for each. Read `usage-tracking/REPORT.md` for how to read it.
3. Next week the setup view shows how many people closed each gap. The usage view shows each of last week's top 3 as closed or still open.

Nothing sends nudges by itself yet. The owner or the person pastes them. The wording is help, not ranking: the setup view names a person only as someone who can help. The usage view can also name a person for two signals, accepting nearly every change and cost per active day, worded as a check-in.

## Who sees what

| | Each person sees | The owner sees | Nobody sees |
|---|---|---|---|
| Setup checks | Everything about their own setup | Team totals per area, the top 3 gaps and how many people have each | File text, paths, settings values, prompts |
| Usage | Their own rows, signals, personal skill names and session numbers (tools, lines, commits, tokens) | Shared-skill usage, Claude's own adoption numbers, personal skills as a count only, session numbers as team totals and medians | Prompts, commands and paths |
| Nudges | The one meant for them | The ready text to paste | Nothing is sent for you |

Academy for owners:
- [The 4 Ds of AI Fluency - Behavioral Indicators](https://academy.claude.com/tutorials/the-4-ds-of-ai-fluency-behavioral-indicators) (tutorial, 5 min). The 4 Ds are Delegation, Description, Discernment and Diligence. A very high accept rate is a Diligence signal: people may not be checking what Claude gives them.
- [Building effective human-agent teams (beta)](https://academy.claude.com/courses/building-effective-human-agent-teams) (course, 45 min)

## Build your first agent

1. Open `rolepack/START.md` and paste its block into Claude Code.
2. Add one sentence, such as "I want an agent that prepares my Monday status report from last week's tickets".
3. Claude first says whether you need an agent at all. If you do, it drafts a plan and asks at most 3 questions.
4. To add a sub-agent next to the agents you have, use `rolepack/ADD.md`.

The web app has all of these as guides at `/guides`, with a copy button for each prompt.
