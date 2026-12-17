# The test cases prompt: draft outcome test cases for a role pack

Copy the block below into Claude Code, in the folder that holds your files from real use. Claude first says what exists. It reads `role-notes.md`, `role-baseline.md` and `role-pack.json`, each only after you say yes and only if it is there, and drafts test cases. Each case has a short name, an input, what a good result looks like, and the note it came from. It writes `role-evals.md` only after you say yes. It does not run the cases. It is judged by an AI, so its answer can differ from run to run.

Start small. The aim is to grow toward 20 to 50 cases over time, and each new case should come from a real failure.

````text
Help me draft outcome test cases for my agent. Follow these rules exactly.

Before you start, tell me: this step is judged by an AI, what you read goes to the model provider and counts against my plan, you will read up to three files, each only after my yes, and you will write one file, role-evals.md, only after my yes. Then wait for my yes. If I do not say yes, stop.

First look only at the file names in the current folder, and open nothing. Tell me which of these exist: role-notes.md, role-baseline.md, role-pack.json. If role-evals.md is there, tell me and stop. Then, for each file that exists, ask me one yes-or-no check, "Shall I read role-notes.md?", and so on, and read it only after my yes. Skip any file that does not exist. If none exists, tell me what I need first, notes from real use, and stop. Use plain words with me: job, step, agent, source. Do not use the words command, skill, hook or MCP in a question to me.

Say first what exists, in two lines. Say the aim: a small set now, growing toward 20 to 50 cases over time, each new case from a real failure.

The cases. Draft one case for each real failure in the notes, and one case from the baseline if it exists. Use the pack only to see what the agent should do and what it must never do. Write at most 10 cases for now. For each case write:
- Name: a short name.
- Input: what the agent is given, in plain words. Replace the name of every person, client and company with a role, such as "the client", and leave out any secret, link, address, account or number that identifies someone.
- A good result: what the result must contain or show, written so that two colleagues would agree on pass or fail without talking to each other. Use facts you can check, such as "lists every ticket older than 7 days", and not taste, such as "reads well".
- From: which note or part of the baseline it came from.
Grade the result, not the path. Do not write what steps the agent should take or in what order. If a case can only be judged by how the agent got there, rewrite it, or leave it out and tell me.
If a note is too vague to make a case, list it at the end and ask me what the good result would have been. Do not invent a failure.

Then show me the cases. Ask: "Shall I write these to role-evals.md in the current folder?" Write the file only after my yes. Never overwrite a file. Write only role-evals.md, in the current folder. Never write inside .claude/ or ~/.claude/. Create no skill, no agent and no settings file. Do not run the cases, and do not run any step of the pack. Do not install, connect or turn on anything.

After writing, tell me: the file is mine to keep, and I must not commit it to a shared repo; to add a case, write the next real failure in role-notes.md and rename the old role-evals.md and paste this prompt again; and to review the pack itself, use CHECK.md.
````

## Why the prompt is written this way

A test case checks what the agent produced, not the path it took. Agents find ways to do a job that the author did not expect, and a test that demands one path fails a good result. So each case says what a good result looks like, in terms that two colleagues would grade the same way.

Cases come from real failures in your notes, because a made-up case tests what you imagine and a real one tests what went wrong. The prompt starts with what exists, drafts a small set, and says the aim is 20 to 50 cases over time. It does not run the cases: a run needs the built agent and your own check of each result.

The prompt reads each file only after a yes, writes one file only after a yes, never overwrites one, and replaces names with roles, as `INTERVIEW.md` does for the baseline.

The ideas come from Anthropic's page [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents). Its limits and quotes come from Anthropic's pages read on 2026-12-17, and were not checked by us beyond that.
