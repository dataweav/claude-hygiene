---
title: Seeing like an agent: how we design tools in Claude Code
url: https://claude.dev/blog/seeing-like-an-agent/
author: Thariq Shihipar
published: 2026-04-10
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
An Agents article on how the Claude Code team designs and revises tools by reasoning from the model's point of view. It walks through three attempts at a question-asking tool, ending with AskUserQuestion, and how the todo list was replaced by a Task tool as models improved. It describes moving from RAG to a Grep tool and skills-based progressive disclosure so Claude can find its own context. It argues tool design is more art than science and recommends experimenting and reading outputs.

## Key points
- Add a tool only when the bar is met; each new tool is one more option the model must weigh.
- Revisit old tools as models improve: TodoWrite (system reminders every 5 turns) was replaced by a Task tool.
- Question-asking evolved: editing ExitPlanTool, then changing output format, then the AskUserQuestion tool.
- Prefer progressive disclosure (docs or skills loaded on demand) over adding tools.
- Use a Grep tool for context finding, rather than RAG-style pre-retrieval.
- Claude Code has about 20 tools, per the article.
- Named subagent: the Claude Code Guide agent, which loads docs on demand.
- Experiment often and read the outputs.

## Relevant to us
### Hygiene checks
- Count tools exposed in a Claude Code setup (MCP plus built-in) and flag sprawl against the roughly 20-tool baseline.
- Check for old todo-style reminder hooks that duplicate the Task tool.

### Usage tracking
- Track which tools are actually called per session; flag tools with zero use over a period.
- Track AskUserQuestion use versus free-form questions.

### Agent building
- Before adding a tool, check whether a skill or reference doc with progressive disclosure would do.
- Give agents a structured question tool (multiple choice) rather than free-form prompts for elicitation.
- Read raw tool outputs during evals; the article treats this as the main design feedback loop.
