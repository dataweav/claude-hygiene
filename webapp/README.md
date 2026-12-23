# Claude Hygiene web app

One place for a team to see its Claude Code setup checks and usage.

- Each person pastes one prompt into Claude Code. The prompt runs the 13 hygiene checks, connects the machine and turns on usage tracking.
- The first session of each day in a project checks again and reports. If something fails, Claude offers to fix it in that session.
- Members see their own numbers. Managers see each person in their team. Admins see all teams.

## Start

1. Open the first-admin link that the deploy printed, and make your account.
2. On the People page, add your teams.
3. Invite people. The page makes a link for each person, and you send it to them yourself. The app sends no email.
4. Each person opens Set up, copies the prompt, and pastes it into Claude Code in one of their projects.

The setup needs Python 3.9 or later on macOS or Linux. Windows does not work yet.

## What it collects

| Collected | Never sent |
|---|---|
| Which checks pass or fail, per project name | Prompts or any other text |
| Names of skills, subagents, tools and MCP tools | Commands |
| Counts per session: prompts, turns, tool calls, lines, commits, pull requests, open time | File contents, file names or paths |
| Tokens for each model | |

The cost is an estimate from the API list prices in `hygieneweb/pricing.py`. It is not a bill.

If a person moves to the web app, their usage goes there and no longer goes to PostHog. The setup removes the older usage-tracking plugin, so that nothing is counted twice.

To stop all reporting from a machine, run `touch ~/.claude/usage-tracking/off`. To remove the setup, download `/setup.py` from the web app and run it with `--uninstall`. An admin can delete all data of a person on the People page.

Counts arrive while a session runs, at most once a minute, and again when it ends. Nothing is counted twice.

## Whose skills

Each skill in a report has one of these kinds:

| Kind | What it means |
|---|---|
| Company | A skill in a project's `.claude` folder, or one that the admin listed under "Company skills" on the People page |
| Personal | A skill in the person's own `~/.claude` folder, also when somebody else wrote it |
| Third-party plugin | A skill from an installed plugin |
| Built in or other | Part of Claude Code, or not found on the machine |

## Guides

`/guides` holds step by step guides for people who do not write code. They open without an account and show no data. The text is in `hygieneweb/guides.py`. The prompts come from the files in `rolepack/`, so there is one copy of each.

## Libraries

The pages use Tabler (layout), Chart.js (charts) and sortable-tablesort (tables). The files are in `hygieneweb/static/`, with their licenses in `LICENSES.txt`, so the browser loads nothing from another site.

## Deploy

The app is one AWS Lambda function with a public address and one DynamoDB table. The app does its own sign-in.

```bash
pip install 'boto3[crt]'
python3 webapp/deploy.py
```

The command uses your AWS sign-in and its default region. Run it again to update the code: the data stays. To try a change first, deploy a separate copy with `--name claude-hygiene-test`.

If no admin exists and the first-admin link is lost, run it with `--new-admin-link`.

To use your own domain, point it at the function (for example with CloudFront), then deploy with `--base-url https://your-domain`. After that change, each person must run the setup again.

## Run it on your computer

```bash
cd webapp
python3 -m unittest discover -s tests
python3 -m hygieneweb.local
```

The Python that comes with macOS cannot run the server, because it has no `scrypt`. Use Python from python.org or Homebrew. The setup on each person's machine does work with it.

To run the store test on a real table, set `HYGIENE_TEST_TABLE` to the name of a test copy's table.
