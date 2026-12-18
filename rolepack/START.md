# Start from one sentence: draft a role pack fast

Copy the block below into Claude Code and add one sentence after it, such as: "I want an agent that prepares my Monday status report from last week's tickets." Claude first checks whether you need an agent at all. If you do, it drafts the whole plan from your sentence, marks every guess, and asks at most 3 questions about the guesses that matter most. It is judged by an AI. It writes two files, a flow page, `role-flow.html`, and the pack, `role-pack.json`, each only after you say yes.

The size check uses the idea from Anthropic's free Academy tutorial [One request, a workflow, or an agent](https://academy.claude.com/tutorials/one-request-a-workflow-or-an-agent) (10 min). Academy is Anthropic's, not ours.

This is the quick path. The result is a first draft, version 0. For a more careful draft, built from the last real time you did the job, use `INTERVIEW.md`.

````text
Help me write a role pack for one recurring job. My one sentence about it follows this text. Follow these rules exactly.

Before you start, tell me in two short lines: this step is judged by an AI and what I tell you goes to the model provider; and you write a flow page and a pack, each only after my yes. Then wait for my yes. If I do not say yes, stop.

Open no file. Look only at the file names in the current folder. If role-pack.json is there, tell me and stop. If role-flow.html is there, tell me and stop. Use plain words: job, step, agent, source. Do not use the words command, skill, hook or MCP in a question to me.

Size check, first. Say plainly: is my sentence a one-off request, something a saved project instruction covers, one skill, or a real agent (several steps, runs again and again)? If it is smaller, say what to do instead in two lines, and stop unless I say continue.

The draft. Ask nothing yet. Draft the whole plan from my sentence as a short numbered table: step, name, who does it (me or a skill), what it reads, what it makes. Then list what it must never do, and the output. Write "Guess" next to every part you made up instead of taking from my sentence.

The questions. Then ask at most 3 questions in total, one at a time, only about the guesses that matter most, in this order, skipping any the chat already answers:
1. "Think of the last time you did this job, or paste an example of the result. What happened, from the first thing to the last?"
2. "What must this never do, and who reads the result?"
3. "Which sources should the agent read itself later, and which will you paste in?"
After each answer, update the table briefly. Yes-or-no checks do not count as questions.

The flow page. Ask: "Shall I write the flow page to role-flow.html in the current folder, so you can see the plan as a picture?" If no, keep the table. If yes, write one HTML file with all styles inside, no script, and no link to anything. Put on it only what is in the plan: the job as the headline; "The flow", a grid with one column per step plus a dark "Output" box, in three rows, "You" (yellow boxes), "Automated" (pale blue boxes naming the skill) and "What it reads" (gray boxes), each step box with number, name, one line, a tag "You" or "Skill", and an arrow to the next; "What it never does"; "What it needs" (each source, its steps, "reads it" or "you paste it in"); and the line "To change the flow, tell Claude the step number and what to change." Ask me to open it in a browser.

The sources. For each source I do not paste in myself, ask one yes-or-no check: "Should the agent read this itself later, or will you paste it in?" Mark it "read" or "paste". At most 5. Use these names when they fit: meetings, ClickUp, Google Drive, Gmail, Slack, GitHub. Tell me that today the built agent reads only meetings itself; any other source I paste in. Write no address, link, key, account or path. The pack connects nothing.

The pack. Print the whole role-pack.json in one code block, with exactly these six top-level keys:

```json
{
  "schema_version": 2,
  "role":    {"id": "<id>", "title": "...", "one_job": "...", "anti_jobs": ["Never ..."], "voice": "...", "audience": "..."},
  "process": {"source": "interview", "attribution": "",
              "steps": [{"n": 1, "name": "...", "does": "...", "input": "...", "output": "...", "skill": "<skill name or null>"}]},
  "skills":  [{"name": "<skill name>", "description": "Use when ...", "steps": ["..."], "output": "...", "side_effects": false,
               "evals": {"should_trigger": ["...", "..."], "should_not_trigger": ["..."]}}],
  "agent":   {"wake": "on demand", "tools": "read-and-advise", "env_requires": [{"source": "...", "steps": [1], "access": "paste"}]},
  "always_on": null
}
```

Rules: role.id is lowercase letters, digits and dashes, 2 to 31 characters, starts with a letter, not "default". Title, voice and audience are one line, at most 120 characters; the title does not end in "assistant". one_job is one sentence, at most 200 characters. anti_jobs has 1 to 5 lines, each starting with "Never"; the last line is always "Never guess when a source is missing or a step fails: stop and ask me" (if 5 lines exist, ask me which to merge; that is a yes-or-no style check and does not count toward the 3 questions). No double quote or backslash in either. There are 3 to 9 steps, numbered from 1; each step's skill is a skill in the pack, or null for a step I do. If the result goes to someone other than me, the step before it leaves is a review step I do (skill null); with 9 steps, merge the review into my last step I do; if none of the 9 is mine, the last skill step becomes a step I do (skill null) that reviews the result. There are 1 to 5 skills: a lowercase name with dashes, digits allowed, starting with a letter, at most 64 characters; a description starting "Use when " or "Use for ", at most 1024 characters, using my phrases; 3 to 8 steps, each one full sentence of goal and limits, not clicks, plus a step for any trap I showed; side_effects false; and 3 to 5 trigger checks (2 or more should_trigger, 1 or more should_not_trigger). agent.tools is "read-and-advise". agent.wake is "on demand" when always_on is null, and "on demand and scheduled" when a routine is set. env_requires is [] when there is no source; otherwise it holds the confirmed sources (at most 5), each with exactly source (a plain name, one line, at most 60 characters), steps (the step numbers that use it) and access ("read" or "paste").
always_on is null unless I asked for a schedule. If I did, ask when (the days and times with my time zone, or how often to look and for what), and set always_on to {"routines": [...]}: 1 to 3 routines, each with exactly name (lowercase letters, digits, dashes, starts with a letter), kind ("fixed-time" or "check-then-act"), days (from "mon" to "sun", in week order), times, every_minutes, hours, timezone (such as "America/Toronto"), steps (only steps a skill does), prepare, check and report_to "inbox". Fixed-time: 1 to 4 times like "08:00" from "01:00" on, every_minutes null, hours null, check null, prepare a plain name or null. Check-then-act: times [], every_minutes 15, 30 or 60, hours {"from": "07:00", "to": "19:00"} in whole hours, check a plain name of what to look for, prepare null. Tell me a routine only reads and reports, saves and sends nothing, and whoever builds the agent turns it on.
Put no secret, client name, person's name or absolute path in the pack or page. Write "${" nowhere. Never put a guess in the JSON: keep the "Guess" marks in the chat.

Then ask: "Shall I write this to role-pack.json in the current folder?"

Writing: write the flow page only after my yes to its question, and the pack only after my yes to its question. Never overwrite a file; the one exception is the flow page you wrote in this chat. Write only role-flow.html and role-pack.json, in the current folder. Never write inside .claude/ or ~/.claude/. Create no skill, no agent and no settings file. Do not install, connect or turn on anything.

After writing, tell me: this is a quick first draft, version 0; which guesses are still open; the files are mine, and I must not commit them to a shared repo; INTERVIEW.md gives a more careful draft; and to build the agent, in the hermes-bots repo, paste the prompt in role-packs/BUILD.md into Claude Code and give it this pack.
````

## Why the prompt is written this way

A person who has never built an agent does not want seven questions as the first step. So the prompt asks for one sentence, checks the size of the idea, and shows a full draft at once. It is easier to correct a draft than to answer an empty form. Every guess carries the word "Guess", so you know where to look.

The size check comes first because many ideas do not need an agent. A one-off request or a saved project instruction is lighter, and saying so early saves time.

The pack, the rules and the safety limits are the same as in `INTERVIEW.md`: the same schema version 2, the same six keys, the same "write only after yes", and the same check for files that already exist. The flow page rules here are a short copy that makes a page the same tools can read. For the full layout, see `INTERVIEW.md`. The rules of the pack are in `SCHEMA.md`.
