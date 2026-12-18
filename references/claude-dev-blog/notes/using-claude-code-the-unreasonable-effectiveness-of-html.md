---
title: Using Claude Code: The unreasonable effectiveness of HTML
url: https://claude.dev/blog/using-claude-code-the-unreasonable-effectiveness-of-html/
author: Thariq Shihipar
published: 2026-05-20
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
A Playbooks piece in which Thariq Shihipar explains why he and colleagues now prefer HTML over Markdown for agent output. He argues HTML carries more information (tables, SVG, interactivity), is easier to read at length, and is easier to share as a link. Use cases include specs and planning, code review, design prototypes, reports, and throwaway editors that export changes back into prompts. The article notes the extra token cost is small with a 1M context window.

## Key points
- Start by asking for "an HTML file" or "an HTML artifact"; consider a skill for recurring patterns later.
- Starter templates: thariqs.github.io/html-effectiveness; gallery: github.com/anthropics/html-effectiveness.
- Context sources Claude Code can pull in: MCP servers (Slack, Linear), the browser via Claude in Chrome, and git history.
- For specs, ask for several options in one file, e.g. "Generate 6 distinctly different approaches" laid out in a grid.
- For code review, render the actual diff with inline margin annotations, color-coded by severity.
- For design, add sliders or knobs plus a "copy as prompt" button.
- For reports, use SVG for diagrams and optimize explainers for "someone reading it once".
- End every custom editor with an export: "copy as JSON", "copy as prompt" or "copy diff".
- Author rarely reads Markdown files over about 100 lines; the example spec was 240 lines of Markdown.
- Extra HTML token cost is "not really noticeable" with the 1M context window in Opus 4.7.

## Relevant to us
### Hygiene checks
- Check whether any review or spec output is written as very long Markdown that should be an HTML artifact.
- Check that MCP servers referenced in the setup are actually connected before relying on them as context.

### Usage tracking
- Track how often HTML artifacts are produced per task type, and review turnaround for them.
- Track token cost per output format if output size becomes an issue.

### Agent building
- Give review and spec agents an HTML output template with severity colors and an export button.
- Make throwaway editors export back to a prompt so human edits flow into the next agent run.
