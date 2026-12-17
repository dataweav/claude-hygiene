# The prompt to install usage tracking

Copy the block below into Claude Code. It installs the usage tracking plugin for you. Python 3 and git must be installed.

```text
Install the Claude usage tracking plugin from dataweav/claude-hygiene for me.

1. Ask me two questions: "What is your team name (for example platform, scraping, qa)?" and "What is the work email to tag your usage with?" Wait for both answers before you run anything.
2. Find the repository. If a folder named claude-hygiene exists in the current folder or in my home folder and holds usage-tracking/install.sh, use it: run `git checkout main` and `git pull` there. If there is none, run `git clone https://github.com/dataweav/claude-hygiene.git` in my home folder and use that.
3. From the repository's top folder, run this one command, with my team name in place of <team> and my email in place of <email>:

   sh usage-tracking/install.sh --team <team> --email <email>

4. Show me the tracking notice from the output exactly as printed, and the "Done" block after it. Do not shorten or reword them.
5. Tell me to start a new Claude Code session. The first session shows the notice again and sends nothing.

Do not edit any file yourself. The script does the install. Do not run it twice. If any step fails, show me the error and stop.
```

## Why the prompt is written this way

The installer is one script that sends nothing itself, so Claude only fetches the repository and runs it. It asks for the team name and email first because the script cannot ask when Claude runs it (it stops without an email). The notice is shown unchanged so you see what will be sent before you start a session. The script falls back to the hooks route when the plugin install does not work, so Claude does not need to choose a route.
