# Weekly usage report (for the owner, and for each person)

This turns the usage events in PostHog, and optionally Claude's own numbers, into one short page: the top 3 things
to do this week, whether last week's top 3 got fixed, who used which skill, and a skills table. It shows names and
counts only.

**Status.** The report script was tested with sample files and a stubbed fetch. The session numbers were tested with made-up events only. **It has not been tried against a
live PostHog project, and not against Anthropic's Analytics API.** Treat the first real run as a trial and compare
it with what you see in PostHog.

## 0. Who sees what

Two views, one script. A third way in, `--local`, is the personal view from your own machine.

- **Personal view, first.** `--me you@example.com` shows only that person's rows and signals, with their own
  skill names (including personal skills). It is for the person. They keep it or share it as they choose.
  It always works, even for one person.
- **`--local`.** `python3 usage-tracking/report.py --local` reads only `~/.claude/usage-tracking/my-usage.jsonl`, the
  file the plugin writes on your machine after each session ends, and shows the personal view for the person in it.
  It needs no `--me`. The file belongs to one machine, so if it holds several ids (for example an anonymous id and
  an email), they are all shown as one person, "you". If the file is not there
  yet, it says so in one line. `--local-file FILE` reads another file. No PostHog access is needed.
- **Owner view (the default).** It shows counts, shared skills and Claude's own numbers. Personal skills show only
  as a count per person ("Personal skill uses"), never by name, also in the tables, the signals and the
  "last week" lines. It needs at least 3 active people (`--team-min N` changes that; default 3). Below that it
  prints a short note and the exact `--me` command, nothing else.
- In the owner view, a person who used no shared skill has no row in the pivot (a row of zeros would name them).
  Personal uses alone do not keep a row.
- Skills with origin `unknown` are treated like personal skills: named only to their own person.
- The owner view does not name a person for a weakness. "Sessions dropped" and "active but used no skill" show a
  count and one message for everyone. Accept rate and cost per active day may name the person, worded as help
  ("check with them", "check model choice").
- A person counts as active when they have an event in the window, or an analytics email with sessions.

## 1. Get the events (pick one)

**A. A file.** In PostHog, export events as JSON, or run a query in the SQL editor and save the result as JSON.
The plugin's own dry-run file (`events.jsonl`) also works. Then:

```
python3 usage-tracking/report.py --events events.json --me you@example.com      # personal view
python3 usage-tracking/report.py --events events.json                           # owner view
```

**B. Straight from PostHog.** Make a personal API key in PostHog (Settings, Personal API keys) that can read
queries. Keep it out of files and chat.

```
export POSTHOG_PERSONAL_API_KEY=...        # your key
python3 usage-tracking/report.py --posthog --project-id 12345 --team platform
```

`--host` defaults to `https://us.posthog.com` (use `https://eu.posthog.com` for EU). The script only accepts
`https://` addresses, or `http://` for `localhost`, `127.0.0.1` and `::1` (for testing). Anything else is refused
before a request is made. The script sends one query to `/api/projects/<id>/query/` (it asks for 2 x `--days`, so
it can compare with the week before) and never prints the key. **Not tried against a live project.** If it
fails, use way A.

Anyone can send events to a public PostHog project key, so the script treats names as untrusted. It drops any event
whose skill name, person id or team has odd characters (skills and teams: letters, digits and `_ . : @ / -`, up to
100; person ids: letters, digits and `_ . + @ -`, up to 200). An origin that is not one of the four known values
counts as `unknown`. Dropped events are counted in the "could not be read" note at the end of the report. In CSV
output, a cell that starts with `=`, `+`, `-` or `@` gets a `'` in front so a spreadsheet will not run it.

Options: `--days N` (default 7), `--team NAME`, `--format md|csv` (default md), `--out FILE`, `--me EMAIL`,
`--team-min N`, `--local`, `--local-file FILE`, `--prices FILE`. Give the events for at least 2 x `--days`, so the "last week" lines have data.

**Hashed identities.** If the plugin was installed with `--identity hashed_email`, the events hold a 32 character
hash instead of an email. The script computes that hash for every email in the analytics file and for `--me`, and
joins them. If an id matches nothing, it shows as "person 1 (hashed id)", never as a name. With `--team`, if nothing
matches, the report says so and leaves out the numbers from the analytics file.

## 2. Claude's own numbers (optional)

`--claude-analytics FILE` reads a file saved from Anthropic's Claude Code Analytics API. (`--accept-rates` is the old
name and still works.) The script **only reads the file. It does not call Anthropic.** You need an Admin API key
(an organization admin makes it in the Claude Console). The endpoint gives one day per call:

```
curl "https://api.anthropic.com/v1/organizations/usage_report/claude_code?starting_at=2026-12-10&limit=1000" \
  --header "anthropic-version: 2023-06-01" \
  --header "x-api-key: $ANTHROPIC_ADMIN_KEY"
```

Do this for each day of the last 2 x `--days` and put all the answers into one file. Save them the way that is
easiest for you. All of these work: one `{"data": [...]}` answer, a JSON list of records, a JSON list of
several `{"data": [...]}` answers, or JSON lines (one record or one answer per line). Several records per person per day are fine; the script adds them up and splits them by their
`date`. Options: `--accept-threshold` (default 0.98) and `--accept-min` (default 20 decisions, 1 or more).

It reads `actor.email_address`, `core_metrics.num_sessions`, `tool_actions.*.accepted` and `.rejected`, and
`model_breakdown[].estimated_cost.amount`.

**From Anthropic's docs, not checked by us:** these field names, that the cost amount is in cents, that records
from API keys (`api_actor`, no email) are skipped, the "$30 per active day" figure, and whether the Analytics API
is on your plan. **None of this was checked against a live answer.** The script skips records it cannot read and
says how many.

## 3. Session numbers (from the plugin's `session_summary` event)

When the events hold `session_summary` events, the report adds a numbers section. The plugin sends one summary at the
end of a session: counts only (tools, lines, commits, tokens), never text. See `METRICS.md` for what each number is,
how exact it is, and what a hook cannot see.

**Your week in numbers (personal view).** Sessions, active days, prompts, time span of sessions, tool calls, tool calls
per prompt, lines added and removed, commits, pull requests, plan mode uses, subagent calls, tokens, cache hit rate, then your top tools,
tokens by model, the share of each permission mode, and your own MCP servers and subagents. Every number has last
week's value next to it ("n/a" when there was no data). A team median appears next to it only when 5 or more people
have summaries, and no other person is named. With `--local`, sessions are counted by distinct session id, so a
resumed session counts once. Permission mode shares appear in this view only.

**Team numbers (owner view, 3 or more people with summaries).** Team totals, and the median per person only when 5 or more people have summaries (with 3 or 4 people a median
would be one person's own number), sessions per
weekday, active people per day, top tools, top MCP servers and subagent types, tokens by model, the estimated cost
total with `--prices`, and the largest share of spend held by one person (a percent, no name; with fewer than 5 people it is rounded to
the nearest 10 percent, and the check-in signal rounds the same way with exactly 3 people). There is no
per-person table of these numbers. An MCP server or subagent type is named only if it comes from a plugin, project or
managed source, or 2 or more people use it. The rest show as a count.

**Tokens** are shown as input + output, and cache tokens separately. There is never one grand total.

**Cost needs `--prices FILE`.** The file holds dollars per million tokens per model name prefix:

```
{"models": {"<model name prefix>": {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}},
 "as_of": "YYYY-MM-DD", "source": "where you got the prices"}
```

The longest matching prefix wins, so `claude-opus` prices `claude-opus-5-5`. A model with no price is listed as "no price given" and left out of the cost. If no model in a view has a price, the cost shows "n/a (no price given for these models)" and not $0.00. If any model the team used has no price, the spend shares use input and output tokens instead of cost, and the report says so in one line.
No price is built into the script. `usage-tracking/examples/prices.example.json` has made-up placeholder numbers:
replace them from Anthropic's pricing page. Cost is always worded "API list-price equivalent, not your bill (Team
seats are a flat price)". Without `--prices` the report shows tokens only.

**Checks on every summary.** The PostHog key is public, so the script checks each summary key by key, as the plugin
builds it: whole numbers within a cap, tool names that match a pattern, model names that start with `claude-`, a
known permission mode. One wrong value drops the whole event, and it is counted in the "could not be read" note. The report is more relaxed than the plugin on purpose (see "How the report checks events" in `METRICS.md`): a
missing count is read as 0, keys that start with `$` are PostHog's own and are ignored, and `tools` and `models` may be JSON text. The same event twice (same
`event_id`) counts once. A summary with `parse_ok` false is left out of every sum.

**Coverage.** One line shows summaries divided by sessions started, for example "Coverage: 18 of 20 sessions started
have a summary (90%)". A session that ends without a normal end sends no summary, and nothing catches up later. A session file over 50 MB sends no counts. If Claude Code changes its session file format, token numbers stop (the event says so) or no summary arrives, and this line shows it.

**Commits and PRs** are counted from commands that ran, including chained forms such as `git add . && git commit`. A dry run is not counted.

**Footer.** Whenever summaries are present, the report says these numbers come from Claude Code's session files,
whose format Anthropic calls internal, that lines, commits, PRs, prompts, plan-mode uses and time span are
approximate, that cost is an estimate, and that this is not yet checked on a real machine. Before rollout, run once
with `USAGE_DRY_RUN=1` on a real machine and compare the tokens with `/cost`.

## 4. What each signal means: what happened, next step

Each signal prints **What happened** and **Next step**. The next step is a message ready to paste (to everyone,
or to the person) and exactly one link or pointer: one Anthropic Academy lesson, a costs page, or "Can help: name".
The report shows the top 3 and says how many more there are.

| Signal | What happened | Next step |
| :- | :- | :- |
| Accepts almost everything | Accept rate at or above 98% over at least 20 decisions. Auto-accept modes give this number too. | Message to the person. Lesson: "The 4 Ds of AI Fluency - Behavioral Indicators" (5 min). |
| Cost per active day above $30 | Estimated cost divided by the days with sessions. | Message to the person: check model choice. Pointer: https://code.claude.com/docs/en/costs |
| Sessions dropped | A person had half or fewer sessions than the week before (and at least 4 before). Owner view: a count. | Message to everyone. Lesson: "Explore what Claude can do for you" (15 min). |
| Active but used no skill | Started Claude Code, used no skill. Owner view: a count. | Message to everyone. Lesson: "Creating your first skill" (4 min). Can help: a person who used a shared skill (never a hashed id; if there is no named person, the line is left out). |
| Shared skill, one user | A company skill that only one person used, with at least 2 people active. A third-party skill counts only when at least 2 people have it loaded. | Message to that person: show it to the team, or move it to personal skills. Can help: that person. |
| Loaded, never used | A company skill loaded for 2 or more people, used by nobody. | Message to everyone that asks what people type when they want it, before anyone removes it: Claude picks a skill by its description, so an unused skill often has a description in the wrong words. Lesson: "Teach Claude your way of working using skills" (10 min). Source: Anthropic, [How we use skills](https://claude.dev/blog/lessons-from-building-claude-code-how-we-use-skills/) (2026-06-03), which uses this same kind of log to find skills that undertrigger. |
| Plan mode never used (personal view only) | 5 or more sessions with summaries in the week and no plan mode call or plan permission mode. Approximate. | Message to the person. Pointer: https://code.claude.com/docs/en/permission-modes |
| Skips permission checks | 2 or more sessions in the week that ended in bypass permissions mode. Approximate: the mode at the end of each session. Owner view: a count, no names. | Message: try auto mode, which runs everyday commands without asking and still stops risky ones, and add deny rules for what cannot be undone. Pointer: Anthropic, [Rethinking Claude Code best practices](https://claude.dev/blog/rethinking-claude-code-best-practices/) (2026-12-16). |
| One person holds 40% or more of spend (owner view) | With 3 or more people with summaries, one person has 40% or more of the team's estimated spend (input + output tokens when there is no `--prices`). May name the person, worded as a check-in. | Message to that person about model choice and long sessions. Pointer: https://code.claude.com/docs/en/costs |
| Personal skill worth sharing (personal view only) | One person used their own skill 5 or more times. | Message to the owner. Lesson: "Teach Claude your way of working using skills" (10 min). |

"Loaded" counts come from all of each person's `skills_loaded` events in the last 30 days (each event lists the
project skills of one repo, so they are added together). Origin labels: `personal` = the person's own skills,
`company` = shared in the repo or from a marketplace listed with `--company-marketplace` at install,
`third_party` = any other plugin, `unknown` = not found. Events from before version 0.2.0 have no label and show
as `unknown`.

Both new signals are part of the same top 3 and last-week check. The plan mode one is "Closed" when plan mode shows
up this week. The spend one is "Closed" when the person is under 40% this week. The permission-check one is "Closed"
when the person has sessions this week and fewer than 2 of them end in bypass permissions mode.

**Cache hit rate** is cache reads divided by all input tokens (input + cache reads + cache writes). Anthropic's
posts [What a task costs on Opus 5.5](https://claude.dev/blog/what-a-task-costs-on-opus-5-5/) and
[Prompt caching is everything](https://claude.dev/blog/lessons-from-building-claude-code-prompt-caching-is-everything/)
say cost follows turns, cache hits and output more than the token price, and that the hit rate is worth watching.
A low rate often means long breaks inside a session (the cache expires) or switching models mid-session. It is
approximate, like every token number here.

**Last week's top 3.** The script works out the same signals for the week before, from the same files, takes
that week's top 3, and shows each as **Closed**, **Still open** or **Can't tell** (for example, not enough data
this week to say). If there is no data for the week before, it says so in one line. "Sessions dropped" is worked
out for last week too, so it can appear in last week's top 3. It simply does not fire when there is no data
for the week before that. Records in the analytics file without a date count in this week only, never in
last week, and the report says so in a note.

## 5. Three queries for PostHog's SQL editor

**Not tried against a live project.** If a column comes back empty, check the property names in PostHog first.

Who used which skill, last 7 days:

```sql
SELECT distinct_id AS person, properties.skill AS skill, count() AS uses
FROM events
WHERE event = 'skill_used' AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY person, skill
ORDER BY person, uses DESC
```

Shared skills with one user:

```sql
SELECT properties.skill AS skill, properties.skill_origin AS origin,
       count(DISTINCT distinct_id) AS people, count() AS uses, min(distinct_id) AS the_one_person
FROM events
WHERE event = 'skill_used' AND timestamp >= now() - INTERVAL 7 DAY
  AND properties.skill_origin IN ('company', 'third_party')
GROUP BY skill, origin
HAVING people = 1
ORDER BY uses DESC
```

Skill counts by origin:

```sql
SELECT properties.skill_origin AS origin, count() AS uses,
       count(DISTINCT properties.skill) AS skills, count(DISTINCT distinct_id) AS people
FROM events
WHERE event = 'skill_used' AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY origin
ORDER BY uses DESC
```

These queries are for looking around by hand. They do not hide personal skill names, so keep their output with
the owner only if that is what your team agreed. The second one does not check that at least 2 people were
active, or that a third-party skill is loaded for at least 2 people. The report does.
