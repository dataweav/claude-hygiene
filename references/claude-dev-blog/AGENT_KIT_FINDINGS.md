# Suggested changes to the agent creation kit, from the claude.dev blog

Written 2026-12-18. The agent creation kit lives in the personal-agents repo, which this change does not edit
(this session could not open it). These are suggestions to apply there, plus two for `rolepack/` in this repo that
wait until PR 7 is merged, because PR 7 edits the same files. Each point names its source in `notes/`.

## Change first

1. **Every agent gets a way to check its own result, and the result is checked by something else.**
   The best-practices post and the verification post both say the single biggest lever is a check that Claude
   must pass: acceptance tests written before the work, a `verify` skill that runs the thing for real, and a
   reviewer that did not do the work. For the kit: add a required "How do we know it worked?" question to the
   interview, store the answer as an outcome check in the pack (next to the trigger checks), and make the dry run
   grade the output against it. Keep the person's review step before anything leaves.
   (rethinking-claude-code-best-practices, how-the-claude-code-team-thinks-about-verification,
   building-with-claude-sonnet-5-5)

2. **Goals and limits, not click-by-click steps.** Newer models do worse with step scripts and shouted rules.
   Skills should state the goal, the limits and the traps the agent cannot guess, then grow a gotchas section
   from real failures. For the kit: in the interview, ask for the trap in the last real case ("what went wrong
   or almost did?") and write it as a gotcha; drop any generated step that only restates general knowledge.
   (the-new-rules-of-context-engineering, lessons-from-building-claude-code-how-we-use-skills,
   unhobbling-agent-harnesses). PR 7 already starts this in `rolepack/INTERVIEW.md` and `START.md`.

3. **Stop rule with a try limit.** The post's Stop hook gives up after three tries; the code-review posts stop
   automated review after three rounds and hand the question to a human. For the kit: change the fixed anti-job
   "Never guess when a source is missing or a step fails: stop and ask me" to also say "after two failed tries at
   the same step, stop and report what you tried". (rethinking-claude-code-best-practices,
   solving-code-review-at-anthropic, how-the-claude-code-team-thinks-about-verification)

4. **A failed read is a failure, not an empty result.** Scheduled agents should keep a bookmark per source
   instead of "the last 24 hours", say plainly when a source could not be read, and update their own state only
   after a side effect is confirmed. For the kit: add these three lines to every routine's report template, and
   a `last_read` cursor to each `env_requires` source in a later schema. (building-effective-agent-automations)

## Worth adding

5. **Model and effort per step, measured.** Start at the lowest effort that passes the outcome check, raise
   effort before changing model, and give search or reading sub-steps a cheaper model. Matches Dikson's
   Haiku-reads / Sonnet-builds / Opus-reviews routing. For the kit: an optional `model` and `effort` per skill,
   left empty by default, filled only after a dry run shows a need. (which-claude-model-should-you-build-with,
   what-a-task-costs-on-opus-5-5, spending-your-effort)

6. **At most three parallel threads, never two on the same files; reports, not steps.** For multi-agent packs:
   one coordinator, one coordination channel (a shared file or table), each worker writes only its own output.
   (rethinking-claude-code-best-practices, safely-scaling-multi-agent-teams-with-fable-5-2,
   unhobbling-agent-harnesses: don't copy an org chart into sub-agent roles)

7. **Turn repeated feedback into rules only after it repeats.** A note in `role-notes.md` becomes a pack change
   once it shows up in two runs, and a person approves it. This fits the existing "every change cites a note"
   rule in `rolepack/NEXT.md`. (the-work-after-you-open-a-pr, how-the-claude-code-team-thinks-about-verification)

8. **New gates start in observe mode.** Any check the kit adds to a running agent (for example a commit or send
   gate) should log what it would block for a week before it blocks. (how-the-claude-code-team-thinks-about-verification)

9. **HTML for anything a person reviews.** The flow page is already HTML; review outputs over about 100 lines
   should be too, with an export back to a prompt so edits feed the next version.
   (using-claude-code-the-unreasonable-effectiveness-of-html)

10. **Evals that can't be gamed.** When the kit grows real evals: keep a held-out split, build cases from real
    failures (incidents, reverts, notes), and keep answers out of the agent's reach.
    (automating-eval-design-and-hillclimbing, solving-code-review-at-anthropic)

## For this repo (done Dec 18, after PR 7)

- `rolepack/CHECK.md`: rule 8, "Checkable result": the last step's output says what a good result looks like,
  specific enough to tell right from wrong (point 1). This fits schema 2, so it needs no new field.
- `rolepack/INTERVIEW.md`: question 5 also asks "How would you tell a good result from a bad one?" and writes the
  answer into the last step's output. It stays inside the 7-question budget.
- Not done: the try limit (point 3). The stop line is a fixed string that the build and the schema tests depend on,
  so changing it belongs together with the personal-agents kit.
