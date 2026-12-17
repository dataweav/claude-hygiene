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
- Academy:
  - [One request, a workflow, or an agent](https://academy.claude.com/tutorials/one-request-a-workflow-or-an-agent) (tutorial, 10 min)
  - [Claude Code 101](https://academy.claude.com/courses/claude-code-101) (course, 1.5 hr)

## If you look after a team

You keep the team's setup healthy. You are often a user too, so find your own level above first. The weekly loop:

1. Each person runs the check once a week: `python3 hygiene_check.py --weekly --name <name> --weekly-dir <shared folder>`.
2. You run `python3 hygiene_check.py --team <shared folder>`. It gives the team view and a ready nudge with the top 3 fixes, to paste into team chat.
3. Each fix comes with a prompt that people paste into Claude to make it.
4. Nobody marks anything done. Next week's run sees it.
5. Each person's own weekly run shows their progress from week 1 to week 4. The team view shows who improved since their previous snapshot.

For usage, run `usage-tracking/report.py`. It shows a per-person skill pivot, shared skills that only one person uses, and people who accept nearly every change. Read `usage-tracking/REPORT.md` for how to read it.

Academy for managers:
- [The 4 Ds of AI Fluency - Behavioral Indicators](https://academy.claude.com/tutorials/the-4-ds-of-ai-fluency-behavioral-indicators) (tutorial, 5 min). The 4 Ds are Delegation, Description, Discernment and Diligence. A very high accept rate is a Diligence signal: people may not be checking what Claude gives them.
- [Building effective human-agent teams (beta)](https://academy.claude.com/courses/building-effective-human-agent-teams) (course, 45 min)

## Build your first agent

1. Open `rolepack/START.md` and paste its block into Claude Code.
2. Add one sentence, such as "I want an agent that prepares my Monday status report from last week's tickets".
3. Claude first says whether you need an agent at all. If you do, it drafts a plan and asks at most 3 questions.
