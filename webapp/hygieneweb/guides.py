"""Step by step guides for people who do not write code. They open without an account and hold no data."""
from . import vendor, views
from .vendor import CHECK_COUNT
from .views import Raw, j, t

APP = "https://code.claude.com/docs/en/desktop-quickstart"
OPEN = ("Open Claude Code in the folder of your project.",
        "In the Claude desktop app, select the Code tab, choose Local, then choose the folder. In a terminal, go to the "
        "folder and type claude.")
YES = "Claude asks before it reads or writes. Read what it wants to do, then say yes or no. No is always safe."

# slug: title, one line, time, what you need, steps, how you know it worked, when it goes wrong.
# A step is text, or (text, more), or (text, more, prompt file), or (text, more, prompt file, words to add).
GUIDES = (
    ("Start here", (
        ("open-claude-code", "Open Claude Code for the first time", "Install the app and open a folder in it.", "10 min",
         "A computer and a paid Claude plan (Pro, Max, Ultra, Team or Enterprise).",
         (("Install the Claude desktop app and sign in.", Raw('Follow <a href="%s">Anthropic\'s quickstart</a>. It has '
                                                              'the download for your computer.' % APP)),
          ("Select the Code tab.", "It is at the top of the sidebar. If you see a message to upgrade, your plan does not "
                                   "include Claude Code."),
          ("Under the prompt box, choose Local, then open a folder.", "Pick a folder with work you know well. Claude "
                                                                      "works in that folder."),
          ("Look at the mode under the prompt box.", "Choose Manual if you want to say yes to each change yourself."),
          ("Type a small question.", 'For example: "What is in this folder? Change nothing."')),
         "Claude answers with the names of your own files.",
         (("The Code tab asks you to upgrade.", "Ask the person who manages your Claude plan."),)),
        ("set-up", "Connect your computer", "One prompt runs the %d setup checks, offers fixes and turns on the daily "
         "report." % CHECK_COUNT, "15 min", "An account here, and a Mac or Linux computer. Windows does not work yet.",
         (("Open the Set up page and make your prompt.", Raw('<a href="/setup">Open Set up</a>. The page also says what '
                                                             'is reported, and what never is.')),
          OPEN, ("Paste the prompt and press Enter.", "It works once, for one hour. If it is too old, make a new one."),
          ("Say yes or no to each fix.", "Claude shows the change first."),
          ("Open My usage.", "Your first check result shows at once. Usage shows about a minute after your next prompt.")),
         "The Hygiene tab of My usage shows your project and a score.",
         (("Claude says that python3 is not found.", "On a Mac, open the Terminal app, type xcode-select --install, press "
                                                     "Enter, and wait until it ends. Then paste the prompt again."),
          ("You want to stop the reports.", "The Set up page has the one line that switches them off."))),
        ("fix-a-check", "Fix a failed check", "Turn a red check into a green one.", "5 min each", "A connected computer.",
         (("Open My usage, then the Hygiene tab.", "The list To fix shows what failed, and in which project."),
          ("Open a check and copy its text.", "Each text has a Copy button."), OPEN,
          ("Paste the text and read the change that Claude shows.", "Say yes if it is right. If you do not understand "
                                                                    'it, type: "Explain this in one sentence."'),
          ("Do the next one.", "You can also wait: Claude offers the open fixes in the first session of each day.")),
         "After the next daily check, the item is gone from To fix.",
         (("The check does not fit your project.", "Say no. A check is advice, and some projects have a good reason to "
                                                   "fail one."),)))),
    ("Build a helper", (
        ("find-repeated-work", "Find the work you repeat", "Claude looks at your past sessions and lists jobs worth "
         "handing over.", "10 min", "A few weeks of work in Claude Code.",
         (OPEN, ("Paste this prompt.", "It changes nothing and writes no file.", "SWEEP.md"),
          ("Say yes or no to each source.", YES),
          ("Pick one row of the table.", "Take a job you do every week. The column Lightest fit says what is enough: a "
                                         "rule, a skill, an agent or scheduled work.")),
         "You have one job to use in the next guide.",
         (("The table is empty.", "Claude found no repeats. Think of a job you did twice this month, and use that."),)),
        ("first-agent", "Plan your first agent", "Give one sentence and get a plan that you can see as a picture.",
         "20 min", "One job that you do again and again, and the last result you made by hand.",
         (("Make an empty folder and open Claude Code in it.", OPEN[1]),
          ("Paste this prompt and add one sentence at the end.", "The sentence says which job you want help with.",
           "START.md", "I want an agent that prepares my Monday status report from last week's tickets."),
          ("Read what Claude says about size.", "If something smaller than an agent is enough, stop there. That is a good "
                                                "result."),
          ("Correct the plan.", 'Look for the word "Guess". Tell Claude the step number and what to change.'),
          ("Say yes to the two files.", "role-flow.html is the picture: open it in your browser. role-pack.json is the "
                                        "plan that a computer can read."),
          ("Make it real.", Raw('For a helper inside Claude Code, use <a href="/guides/add-sub-agent">Add a sub-agent</a> '
                                'and give it your role-pack.json. For a Hermes bot, ask the person who builds your bots '
                                'to run the build with your file.'))),
         "The picture shows the job the way you really do it.",
         (("The picture is wrong.", Raw('Use <a href="/guides/careful-plan">the careful plan</a>. It starts from the last '
                                        'time you did the job.')),
          ("Claude says that the file is there already.", "Use a new, empty folder for each plan."))),
        ("careful-plan", "Plan an agent with care", "An interview about the last real time you did the job.", "45 min",
         "One real example of the job, and the result you made.",
         (("Make an empty folder and open Claude Code in it.", OPEN[1]),
          ("Paste this prompt and answer the questions.", "There are at most 7, one at a time.", "INTERVIEW.md"),
          ("Check the picture.", "Tell Claude the step number and what to change."),
          ("Let Claude try the plan on your example.", "Compare its result with yours."),
          ("Say yes to the files, also to role-baseline.md.", "It keeps your example for the real test."),
          ("Ask for a review of the plan.", "Paste this second prompt. It lists what to improve and changes nothing.",
           "CHECK.md")),
         "The trial result is close to what you made by hand.",
         (("You never did this job before.", "That is fine. Tell Claude what you do by hand today instead."),)),
        ("add-sub-agent", "Add a sub-agent to the setup you have", "One more helper, next to the agents and skills you "
         "use already.", "20 min", "One sentence about the job, or the role-pack.json from an earlier guide.",
         (("Open Claude Code in the project where the helper must work.", OPEN[1]),
          ("Paste this prompt and add one sentence at the end.", "Or add the path to your role-pack.json.", "ADD.md",
           "I want a helper that reads my draft report and lists every number that has no source."),
          ("Let Claude look at the helpers you have.", "It reads only their names and descriptions."),
          ("Read where the job belongs.", "Claude picks the smallest thing that works: a helper you have, one rule, a "
                                          "change to an agent, a skill, or a new sub-agent."),
          ("Read the draft and say yes to the file.", "Check two lines: the tools, and what it never does. A helper that "
                                                      "only reads must not have Write, Edit or Bash."),
          ("Say where it fits in your work.", "Claude can pick it by itself, or run it at a fixed point, such as after "
                                              "every change."),
          ("Do the three tests with Claude.", "Call it by name, call it without its name, and try one request that must "
                                              "not wake it.")),
         "The helper wakes for the right request and stays quiet for the wrong one. Its name shows under Subagents on My "
         "usage.",
         (("Claude Code cannot find the helper.", "Close Claude Code and open it again."),
          ("Two helpers wake for the same request.", "Ask Claude to make the description of the new one narrower."),
          ("You want it gone.", "Delete its file. Claude tells you the folder at the end of the prompt."),
          ("Your agent is a Hermes bot.", "Is it the same user with the same limits? Then write the missing job as a note "
                                          "and use the guide Improve an agent. Otherwise plan a second bot. The person "
                                          "who builds your bots runs the build in both cases."))),
        ("improve-agent", "Improve an agent after real use", "Your notes become the next version.", "20 min",
         "A role-pack.json that you used on real work at least three times.",
         (("After each use, write down what was wrong.", "Use a text file named role-notes.md next to your role-pack.json. "
                                                         "For each note: the step, what the agent gave, and what it should "
                                                         "have been."),
          ("Open Claude Code in that folder.", OPEN[1]),
          ("Paste this prompt.", "Every change must come from one of your notes.", "NEXT.md"),
          ("Read the change plan and the new picture.", "Changed steps have a mark."),
          ("Say yes to the new files.", "Your old files stay, so you can go back."),
          ("Turn your notes into tests.", "Paste this second prompt. It writes one file, role-evals.md.", "EVALS.md")),
         "The new version gives the right result on the case that went wrong.",
         (("Claude says that there are no notes.", "That is on purpose. Use the agent on real work first."),)))),
    ("Run a team", (
        ("run-a-team", "Set up and follow a team", "For managers and admins.", "10 min, then 5 min a week",
         "A manager or admin account here.",
         (("Add your team on the People page.", "Only an admin can add a team."),
          ("Invite each person.", "The page makes a link for each one. You send it yourself: this app sends no email."),
          ("Tell people what you can see.", "You see their usage and checks by name. You never see their prompts, files "
                                            "or commands."),
          ("Once a week, open your team page and read Needs attention.", "It names people with no data, people who "
                                                                         "stopped, and checks to fix."),
          ("Open Hygiene and look at What fails most.", "One fix that helps many people is worth a message to all."),
          ("Look at Skills.", "A personal skill that works well for one person can become a company skill. An admin lists "
                              "company plugins on the People page.")),
         "Each person shows a date under Last active.",
         (("A person has no data.", "Ask them to follow the guide Connect your computer."),
          ("You want to compare people by numbers.", "Do not. The numbers show how much a person uses Claude Code, not "
                                                     "how good the work is."))),)),
)
BY_SLUG = {g[0]: g for _, group in GUIDES for g in group}


def page(slug, me, csrf):
    """The list for "", one guide for its slug, or None."""
    if not slug:
        return _index(me, csrf)
    g = BY_SLUG.get(slug)
    return g and _guide(g, me, csrf)


def _index(me, csrf):
    groups = [t('<h2 class="mt-4 mb-2">{}</h2><div class="row row-cards">{}</div>', name, j(*[
        t('<div class="col-md-6 col-lg-4"><a class="card card-link h-100" href="/guides/{}"><div class="card-body"><h3 '
          'class="card-title mb-1">{}</h3><p class="mb-2">{}</p><div class="text-secondary">{}</div></div></a></div>',
          g[0], g[1], g[2], g[3]) for g in group])) for name, group in GUIDES]
    return views.page("Guides", j(t(
        '<h1 class="page-title">Guides</h1><p class="text-secondary mb-0">You do not need to write code. Each guide has the '
        'text to copy, and says how you know that it worked.</p>'), *groups), me, csrf, active="/guides")


def _step(s):
    s = (s,) if isinstance(s, str) else s
    more = t('<p class="mb-0">{}</p>', s[1]) if len(s) > 1 else ""
    box = ""
    if len(s) > 2:
        example = t('<p class="mt-2 mb-0">Example of a sentence to add: <b>{}</b></p>', s[3]) if len(s) > 3 else ""
        box = t('<pre class="copy prompt mt-2" data-copy tabindex="0">{}</pre>{}', vendor.prompt(s[2]), example)
    return t('<li class="mb-3"><b>{}</b>{}{}</li>', s[0], more, box)


def _guide(g, me, csrf):
    slug, title, intro, time, need, steps, works, wrong = g
    return views.page(title, t(
        '<div class="narrow wide"><p><a href="/guides">All guides</a></p><div class="card card-md"><div '
        'class="card-body"><h1>{}</h1><p>{}</p><p class="text-secondary mb-1">Time: {}</p><p class="text-secondary">You '
        'need: {}</p><ol class="steps-list ps-3">{}</ol><h2>How you know that it worked</h2><p>{}</p><h2>If something goes '
        'wrong</h2><dl class="mb-0">{}</dl></div></div></div>', title, intro, time, need, j(*[_step(s) for s in steps]),
        works, j(*[t('<dt>{}</dt><dd class="mb-3">{}</dd>', a, b) for a, b in wrong])), me, csrf, active="/guides")
