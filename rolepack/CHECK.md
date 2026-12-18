# The check prompt: review a role pack

Copy the block below into Claude Code, in the folder that holds your `role-pack.json`. Claude reads that one file, only after you say yes, and prints a short table: 8 rules, each marked "Pass" or "Improve", with one next step for every "Improve". Then it names the one change to make first. It changes nothing and writes no file. It is judged by an AI, so its answer can differ from run to run.

To make the changes, write them down as notes in `role-notes.md` and use `NEXT.md`, which drafts the next version from your notes.

````text
Review the role pack in this folder against Anthropic's guidance. Follow these rules exactly.

Before you start, tell me: this step is judged by an AI, what you read goes to the model provider and counts against my plan, and you will read one file, role-pack.json, only after my yes. You change nothing and write no file. Then wait for my yes. If I do not say yes, stop.

After my yes, look at the file names in the current folder. If role-pack.json is not there, tell me and stop. Otherwise read role-pack.json and nothing else. If it is not valid JSON, tell me what is wrong in one line and stop. Use plain words with me: job, step, agent, source. Ask me nothing, except the yes above.

Print one table with at most 8 rows and these columns: Rule, Result, Next step. The Result is "Pass" or "Improve". A "Pass" row has an empty Next step. An "Improve" row has exactly one next step: one short sentence that says what to change, in the pack's own words. The rules, in this order:
1. Simplest thing that works. Could one request or one skill do this job, so that it needs no agent? Improve if yes.
2. One clear job per skill. Each skill does one thing. Improve if a skill name or its steps cover two jobs.
3. Description. Each skill description says what the skill does and when to use it, and has at most 1,024 characters. Improve if one is missing a part or is too long. Do not mark "Improve" for the word "you": a description such as "Use when you ..." is normal.
4. Stop rule. role.anti_jobs holds a line that says to stop and ask when a source is missing or a step fails. Improve if there is none.
5. Review checkpoint. If the result goes to someone other than the person, the step before it leaves is a step the person does, with skill null. Pass if the result stays with the person. Improve if it leaves without such a step.
6. Clear steps. Every skill step is a full sentence that a new colleague could follow, and no skill has side effects without a step the person does after it. Improve if a step is a fragment or too vague to follow, or if a skill with side effects has no such step after it.
7. Not over-specified. Skill steps give the goal and the limits of each step, and spend their words on traps the agent could not guess, not on what any capable colleague already knows. Improve if a skill reads like a click-by-click script, repeats general knowledge, or writes rules in capitals such as MUST or NEVER where plain words would do.
8. Checkable result. The output of the last step says what a good result looks like, specific enough that the person could tell a right result from a wrong one, such as what it must contain or which numbers must match a source. Improve if it only names the result, such as "a report" or "a summary". Then, under the table, say once that EVALS.md drafts outcome test cases from my notes.

Judge only what is in the file. If a rule cannot be judged from it, write "Improve" and say in the next step what is missing. Never quote a value that looks like a key, and write no name of a person.

Then write one line that starts with "Change this first:" and names the single most useful change, with the reason in one sentence. Then write one line: "To make changes from your notes, use NEXT.md." Do not make any change yourself, and offer none.
````

## Why the prompt is written this way

It reads one file, after a yes, so the person knows what goes to the model provider. It changes nothing, because a review is easier to trust when it cannot edit the pack. It prints a table with one next step per row, so the person is not given a list of advice to sort out. The single "change this first" line keeps the result from overwhelming a busy person.

The rules come from Anthropic's pages. These limits and quotes come from Anthropic's pages read on 2026-12-17 and were not checked by us beyond that.

- Simplest thing that works, a stop or checkpoint for a person, and one clear job per step: [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents). It says to find the simplest solution and to pause for human feedback at checkpoints or when the agent meets a blocker.
- Description that says what the skill does and when, in the third person, at most 1,024 characters: [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices).
- A helper agent keeps a side task out of the main chat: [Subagents](https://code.claude.com/docs/en/sub-agents).
- Test cases that grade the result: [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents).
- Goal and limits instead of every step, a section for traps, and plain rules instead of capitals (rule 7): Anthropic's posts [Lessons from building Claude Code: How we use skills](https://claude.dev/blog/lessons-from-building-claude-code-how-we-use-skills/) and [The new rules of context engineering for Claude 5 generation models](https://claude.dev/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models/), read on 2026-12-18. Newer models follow instructions closely, so over-specified skills make them worse, not better.
- A result the agent can be checked against (rule 8): Anthropic's posts [Rethinking Claude Code best practices](https://claude.dev/blog/rethinking-claude-code-best-practices/) (2026-12-16) and [How the Claude Code team thinks about verification](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/) (2026-11-16), read on 2026-12-18. Both say the strongest lever is a check the work must pass, defined before the work.
- Whether a job needs an agent at all: the Academy tutorial [One request, a workflow, or an agent](https://academy.claude.com/tutorials/one-request-a-workflow-or-an-agent) (10 min). Academy is Anthropic's, not ours.
