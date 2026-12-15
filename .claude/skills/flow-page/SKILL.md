---
name: flow-page
description: Use when a role pack (role-pack.json) or a described agent workflow must be shown as a flow page, a one-file HTML picture with the lanes "You", "Automated" and "What it reads", that a person who does not write code can review and change. Also use to review or improve an existing role-flow.html for layout, reading ease and accessibility.
---

# Flow page

A flow page is the review surface of an agent. The reader is a person who knows the job and does not write code. The page must let that person answer three questions in one look: what do I do, what does the agent do, and what does the agent read.

The style reference is `rolepack/examples/sample.role-flow.html`. Copy its `<style>` block. Do not design a new look for each page.

## Before you write

1. Read the whole pack. Do not draw from the step names only.
2. If the output file exists, show its path and ask before you replace it.
3. Write the page next to the pack, with the same name and the ending `.role-flow.html`.

## Content rules

- Put on the page only what the pack says. Copy the one job and the Never lines word for word.
- If a fact comes from another file, such as an onboarding guide, say on the page where it comes from.
- Put no secret, no person's name and no absolute path on the page.
- The page has one headline: the one job. Below it, one line says how many steps the person does and how many steps a skill does.

## Layout rules

- One HTML file. All styles are inside it. No script, and no link to a font, an image or any other file. Use system fonts.
- "The flow" is a grid: one column per step in step order, one more column for the Output box, and three rows named "You", "Automated" and "What it reads".
- A step with `"skill": null` goes in the "You" row. Every other step goes in the "Automated" row and names its skill.
- Steps that do not feed each other are a branch. Stack them in one column. Under each stacked box, say which step it uses when that is not the step before it.
- Draw one arrow from each column to the next: → in the same row, ↘ or ↗ to the other row. The last step points to the Output box.
- If a step produces something the person keeps, mark it with a small dark chip that names it.
- "What it reads" holds one gray box for each thing that no earlier step produces, in the column of the first step that uses it.
- After the flow, in this order: "What it never does", "What it needs", "After version 0", and the line that tells the person how to ask for a change.
- "What it needs" lists `agent.env_requires`: one line per source, with the step numbers that use it and "reads it" (`access: read`) or "you paste it in" (`access: paste`). If that list is empty, write "Nothing to connect yet. The agent reads only what you give it in the chat." Then, for each routine in `always_on.routines`, one line that starts with "When it runs:" and says the days and times (or how often it checks, between which hours, and for what), the time zone, the steps it runs and its data refresh (`prepare`), and that the result goes to the inbox with nothing saved or sent.

## Reading and accessibility rules

- Never use color alone to carry meaning. Each box has a text tag ("You", "Skill", "Result") as well as its color.
- Body text is dark on a light background with a contrast of at least 4.5 to 1. Do not put gray text on a colored box below 12 px.
- Use real headings: one `h1`, an `h2` per section and an `h3` per box. Set `lang` on the `html` element.
- A box holds at most one name, one sentence and one skill name. Cut the sentence. Do not shrink the text.
- A box takes the height of its own text. Do not stretch boxes to the height of the tallest column.
- The grid must fit a 1280 px window with no box cut off. With more than 7 columns, let the grid scroll sideways inside its own frame. The page itself must not scroll sideways.
- The page must still read in order with styles off: the HTML order is the step order.

## Check your work

1. Render the page and look at the picture. With Chrome installed, run it headless with `--screenshot` and a window 1400 px wide.
2. Make sure that no box is cut off, that each arrow points at the next step, and that the Output box is in view.
3. Make sure that each step, each Never line and each source of the pack is on the page, and that nothing else is.
4. Search the file for `<script`, `<link`, `<img`, `http` and `url(`. None may be there.

## When the person asks for a change

The person names a step number and the change. Change the pack first, then draw the page again from the pack. Never change the page alone, because then the page and the pack disagree.

## Tools you can add, and when

The static page is the default because it needs no install and sends nothing. Two tools help when a person wants to move boxes by hand. Offer them. Do not switch without a yes.

| Tool | Use it when | Cost |
|---|---|---|
| draw.io, with its Claude Code plugin from `jgraph/drawio-mcp` | The person wants to drag steps between lanes and save a file that Claude can read back | An install. The hosted server sends the diagram out, so use the local file mode |
| Excalidraw, with its MCP server | A fast sketch in a workshop | Shapes have no lane meaning, so check the lanes after each edit |

For a general look and feel pass on any other page, Anthropic's `frontend-design` skill is the common choice. Its advice can suggest web fonts. On a flow page, the rules above win.
