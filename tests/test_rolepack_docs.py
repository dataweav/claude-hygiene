import copy
import hashlib
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FOLDER = REPO / "rolepack"
SAMPLE = FOLDER / "examples" / "sample.role-pack.json"

TOP_KEYS = ["schema_version", "role", "process", "skills", "agent", "always_on"]
V0_AGENT = {"wake": "on demand", "tools": "read-and-advise", "env_requires": []}
SOURCE_KEYS = ["access", "source", "steps"]
ROUTINE_KEYS = sorted(["name", "kind", "days", "times", "every_minutes", "hours", "timezone", "steps", "prepare",
                       "check", "report_to"])
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
# Split into parts so that the push guard's secret grep does not flag this file itself.
SECRET_SHAPED = re.compile("|".join([
    r"sk-[A-Za-z0-9]", "gh" + "p_", r"xox[abprs]-", r"AKIA[0-9A-Z]", "AI" + "za", "PRIVATE" + " KEY",
]))
ABSOLUTE_PATH = re.compile(r"(^|[\s\"'(])(/[A-Za-z]|~/|[A-Za-z]:\\)")


def read(name):
    return (FOLDER / name).read_text(encoding="utf-8")


def text_blocks(source):
    # A fence of three or more backticks opens a text block; the same fence closes it.
    return re.findall(r"^(`{3,})text\n(.*?)^\1$", source, flags=re.M | re.S)


def prompt(name):
    blocks = text_blocks(read(name))
    return blocks[0][1] if len(blocks) == 1 else ""


def flat(text):
    return " ".join(text.split())


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def plain_name(value):
    return isinstance(value, str) and value and len(value) <= 60 and "\n" not in value and not re.search(r"[/\\:@]", value)


def routine_errors(always_on, steps):
    """The rules of always_on, as SCHEMA.md writes them. steps: the pack's process steps."""
    if always_on is None:
        return []
    if not isinstance(always_on, dict) or sorted(always_on) != ["routines"]:
        return ["always_on"]
    routines = always_on["routines"]
    if not isinstance(routines, list) or not 1 <= len(routines) <= 3:
        return ["always_on.routines"]
    by_skill = {s.get("n"): s.get("skill") for s in steps} if isinstance(steps, list) else {}
    errors, names = [], []
    for r in routines:
        if not isinstance(r, dict) or sorted(r) != ROUTINE_KEYS:
            errors.append("always_on.routines[] keys")
            continue
        if not isinstance(r["name"], str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,40}", r["name"]) or r["name"] in names:
            errors.append("always_on.routines[].name")
        names.append(r["name"])
        days = r["days"]
        if not isinstance(days, list) or not days or any(d not in DAYS for d in days) or days != sorted(set(days), key=DAYS.index):
            errors.append("always_on.routines[].days")
        if not isinstance(r["timezone"], str) or not re.fullmatch(r"[A-Za-z_]+(/[A-Za-z0-9_+-]+){1,2}|UTC", r["timezone"]):
            errors.append("always_on.routines[].timezone")
        if not isinstance(r["steps"], list) or not r["steps"] or r["steps"] != sorted(set(r["steps"])) or any(
            not by_skill.get(n) for n in r["steps"]
        ):
            errors.append("always_on.routines[].steps")
        if r["report_to"] != "inbox":
            errors.append("always_on.routines[].report_to")
        times = r["times"]
        if r["kind"] == "fixed-time":
            if not isinstance(times, list) or not 1 <= len(times) <= 4 or len(set(times)) != len(times) or any(
                not isinstance(t, str) or not re.fullmatch(r"(0[1-9]|1\d|2[0-3]):[0-5]\d", t) for t in times
            ):
                errors.append("always_on.routines[].times")
            if r["every_minutes"] is not None or r["hours"] is not None or r["check"] is not None:
                errors.append("always_on.routines[].kind")
            if r["prepare"] is not None and not plain_name(r["prepare"]):
                errors.append("always_on.routines[].prepare")
        elif r["kind"] == "check-then-act":
            if times != []:
                errors.append("always_on.routines[].times")
            if r["every_minutes"] not in (15, 30, 60) or isinstance(r["every_minutes"], bool):
                errors.append("always_on.routines[].every_minutes")
            hours = r["hours"]
            if not isinstance(hours, dict) or sorted(hours) != ["from", "to"] or any(
                not isinstance(hours[k], str) or not re.fullmatch(r"([01]\d|2[0-3]):00", hours[k]) for k in hours
            ) or hours["from"] >= hours["to"]:
                errors.append("always_on.routines[].hours")
            if r["prepare"] is not None:
                errors.append("always_on.routines[].prepare")
            if not plain_name(r["check"]):
                errors.append("always_on.routines[].check")
        else:
            errors.append("always_on.routines[].kind")
    return errors


def pack_errors(pack):
    """The rules of role-pack.json, as SCHEMA.md writes them."""
    errors = []
    if not isinstance(pack, dict) or sorted(pack) != sorted(TOP_KEYS):
        return ["top-level keys"]
    if pack["schema_version"] not in (1, 2) or isinstance(pack["schema_version"], bool):
        errors.append("schema_version")
    elif pack["schema_version"] == 1 and pack["always_on"] is not None:
        errors.append("schema_version: 1 has no routines")
    wake = "on demand" if pack["always_on"] is None else "on demand and scheduled"

    role = pack["role"]
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}", role.get("id", "")) or role["id"] == "default":
        errors.append("role.id")
    for key in ("title", "voice", "audience"):
        value = role.get(key)
        if not isinstance(value, str) or not value or len(value) > 120 or "\n" in value:
            errors.append("role." + key)
    if isinstance(role.get("title"), str) and re.search(r"\bassistant\W*$", role["title"], re.I):
        errors.append("role.title")
    one_job = role.get("one_job")
    if not isinstance(one_job, str) or not one_job or len(one_job) > 200 or re.search(r'["\\\n]', one_job):
        errors.append("role.one_job")
    anti = role.get("anti_jobs")
    if not isinstance(anti, list) or not 1 <= len(anti) <= 5:
        errors.append("role.anti_jobs")
    else:
        for line in anti:
            if not isinstance(line, str) or not line.startswith("Never") or re.search(r'["\\\n]', line):
                errors.append("role.anti_jobs")

    skills = pack["skills"]
    names = []
    if not isinstance(skills, list) or not 1 <= len(skills) <= 5:
        errors.append("skills")
        skills = []
    for skill in skills:
        if sorted(skill) != sorted(["name", "description", "steps", "output", "side_effects", "evals"]):
            errors.append("skills[] keys")
            continue
        names.append(skill["name"])
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,63}", skill["name"]):
            errors.append("skills[].name")
        description = skill["description"]
        if len(description) > 1024 or not description.startswith(("Use when ", "Use for ")):
            errors.append("skills[].description")
        if skill["side_effects"] is not False:
            errors.append("skills[].side_effects")
        evals = skill["evals"]
        yes, no = evals.get("should_trigger", []), evals.get("should_not_trigger", [])
        if len(yes) < 2 or len(no) < 1 or not 3 <= len(yes) + len(no) <= 5:
            errors.append("skills[].evals")

    process = pack["process"]
    if process.get("source") not in ("interview", "sweep", "library", "hand"):
        errors.append("process.source")
    if not isinstance(process.get("attribution"), str) or (
        process.get("source") == "library" and not process["attribution"].strip()
    ):
        errors.append("process.attribution")
    steps = process.get("steps")
    if not isinstance(steps, list) or not 3 <= len(steps) <= 9:
        errors.append("process.steps")
    else:
        for step in steps:
            if sorted(step) != sorted(["n", "name", "does", "input", "output", "skill"]):
                errors.append("process.steps[] keys")
            elif step["skill"] is not None and step["skill"] not in names:
                errors.append("process.steps[].skill")

    agent = pack["agent"]
    if not isinstance(agent, dict) or sorted(agent) != sorted(V0_AGENT) or agent["tools"] != "read-and-advise" or (
        agent["wake"] != wake
    ):
        errors.append("agent")
    else:
        sources = agent["env_requires"]
        numbers = {step.get("n") for step in steps} if isinstance(steps, list) else set()
        if not isinstance(sources, list) or len(sources) > 5:
            errors.append("agent.env_requires")
            sources = []
        for item in sources:
            if not isinstance(item, dict) or sorted(item) != SOURCE_KEYS:
                errors.append("agent.env_requires[] keys")
                continue
            name = item["source"]
            if not plain_name(name):
                errors.append("agent.env_requires[].source")
            if not isinstance(item["steps"], list) or not item["steps"] or any(n not in numbers for n in item["steps"]):
                errors.append("agent.env_requires[].steps")
            if item["access"] not in ("read", "paste"):
                errors.append("agent.env_requires[].access")
    errors += routine_errors(pack["always_on"], steps)

    for value in strings(pack):
        if SECRET_SHAPED.search(value) or ABSOLUTE_PATH.search(value) or "${" in value:
            errors.append("string: " + value[:40])
        elif re.search(r"[\x00-\x1f\x7f]", value):
            errors.append("string: control character")
    return errors


class PromptShapeTest(unittest.TestCase):
    def test_each_prompt_file_has_exactly_one_text_block(self):
        for name in ("SWEEP.md", "INTERVIEW.md", "START.md", "CHECK.md", "EVALS.md", "ADD.md"):
            with self.subTest(file=name):
                self.assertEqual(len(text_blocks(read(name))), 1)


class AddPromptTest(unittest.TestCase):
    def setUp(self):
        self.block = flat(prompt("ADD.md"))

    def test_it_looks_at_the_setup_and_picks_the_smallest_change_first(self):
        order = [self.block.index(x) for x in (
            "Then wait for my yes. If I do not say yes, stop.", "Shall I read the names and descriptions",
            "use that one. Stop.", "add one line to the project's instructions", "change that agent", "make a skill. Stop.",
            "Make a new sub-agent. Go on.", "Draft the file.", "Check that it fits with the rest.", "Shall I write this to",
            "Shall I add this line?", "Test it with me")]
        self.assertEqual(order, sorted(order))

    def test_it_writes_one_file_after_a_yes_and_opens_no_secrets(self):
        self.assertIn("Open no settings file and no .env file.", self.block)
        self.assertIn("Write it only after my yes. Never overwrite a file", self.block)
        self.assertIn('tools is "Read, Grep, Glob"', self.block)
        self.assertIn("how to undo it", self.block)

    def test_the_readme_and_the_onboarding_page_name_it(self):
        self.assertIn("`ADD.md`", read("README.md"))
        self.assertIn("rolepack/ADD.md", (REPO / "ONBOARDING.md").read_text(encoding="utf-8"))


class SweepPromptTest(unittest.TestCase):
    def setUp(self):
        self.block = flat(prompt("SWEEP.md"))

    def test_it_says_the_three_things_and_waits_for_a_yes_first(self):
        start = self.block.index("Step 2.")
        first = self.block[:start]
        self.assertIn("judged by an AI", first)
        self.assertIn("What you read goes to the model provider and counts against my plan.", first)
        self.assertIn("History files are plain text and can hold secrets", first)
        self.assertIn("wait for my yes", first)

    def test_it_changes_no_file(self):
        self.assertIn("Do not change, create or delete any file.", self.block)

    def test_it_asks_before_each_source_and_reads_them_in_order(self):
        self.assertIn("Before each one, tell me the path you want to read and ask for my yes.", self.block)
        order = [self.block.index(p) for p in (
            "~/.claude/usage-data/report.html", "~/.claude/history.jsonl", "~/.claude/projects/")]
        self.assertEqual(order, sorted(order))
        self.assertIn("At most 20", self.block)
        self.assertIn("Read nothing else.", self.block)

    def test_it_names_insights_and_limits_the_table_to_10_rows(self):
        self.assertIn("/insights", self.block)
        self.assertIn("at most 10 rows", self.block)
        for column in ("Task", "Sessions", "Lightest fit", "Why", "Named by /insights"):
            self.assertIn(column, self.block)

    def test_it_never_tells_claude_to_open_a_settings_or_env_file(self):
        self.assertIn("Do not open any settings file or any .env file.", self.block)
        for sentence in re.split(r"(?<=[.:])\s", self.block):
            if "settings" in sentence.lower() or ".env" in sentence:
                with self.subTest(sentence=sentence):
                    self.assertRegex(sentence, r"\b(not|never|Never|no)\b")

    def test_it_hides_secrets_stops_on_an_odd_format_and_switches_nothing_on(self):
        self.assertIn("Never quote a line that looks like a key", self.block)
        self.assertIn("[hidden]", self.block)
        self.assertIn("tell me which one and stop. Do not guess.", self.block)
        self.assertIn("Do not create or turn on any skill, agent, hook or scheduled task.", self.block)
        self.assertIn("Ignore the normal loop of edit, build and test.", self.block)


class InterviewPromptTest(unittest.TestCase):
    def setUp(self):
        self.block = flat(prompt("INTERVIEW.md"))

    def test_it_asks_at_most_7_questions_from_a_real_case(self):
        self.assertIn("Ask at most 7 questions in total, one at a time.", self.block)
        self.assertIn("ask only what is still unclear", self.block)
        self.assertIn("Think of the last time you did it.", self.block)
        self.assertIn("Build the steps from this real case, not from how the job should go.", self.block)
        self.assertIn("Can you paste what you produced that time", self.block)
        self.assertIn("If the job has never run", self.block)
        self.assertIn("What would a good result look like?", self.block)
        self.assertIn("Do not use the words command, skill, hook or MCP in a question to me.", self.block)

    def test_it_confirms_before_writing_and_never_overwrites(self):
        self.assertIn("Write the flow page only after my yes to the flow page question.", self.block)
        self.assertIn("Write the pack only after my yes to the pack question.", self.block)
        self.assertIn("Never overwrite a file.", self.block)
        self.assertIn("was in the current folder before this chat, do not touch it", self.block)
        early = self.block[:self.block.index("Ask at most 7 questions in total")]
        self.assertIn("If role-pack.json is there, tell me and stop.", early)
        self.assertIn("If role-flow.html is there, tell me and stop.", early)
        self.assertIn("Never write inside .claude/ or ~/.claude/.", self.block)
        self.assertIn("Write only these new files, in the current folder: role-flow.html, role-pack.json, and "
                      "role-baseline.md if I said yes to it.", self.block)
        self.assertIn("Do not open any file to do this.", self.block)
        # The confirmation question comes after the pack is printed and before the write rules.
        self.assertLess(self.block.index("Print the whole role-pack.json"),
                        self.block.index("Shall I write this to role-pack.json"))
        self.assertLess(self.block.index("Shall I write this to role-pack.json"),
                        self.block.index("Writing the files:"))

    def test_it_keeps_the_baseline_and_points_to_the_build(self):
        ask = self.block.index("Shall I also save your real case and your output as role-baseline.md")
        self.assertLess(self.block.index("Shall I write this to role-pack.json"), ask)
        self.assertLess(ask, self.block.index("Writing the files:"))
        self.assertIn("replace the name of every person, client and company with a role", self.block)
        self.assertIn("After writing, tell me six things:", self.block)
        self.assertIn("paste the prompt in role-packs/BUILD.md into Claude Code", self.block)
        self.assertIn("must write its refresh or check once before it can run", self.block)

    def test_it_asks_for_procedure_steps_known_sources_and_a_plain_title(self):
        self.assertIn("Write each step as one full sentence of procedure", self.block)
        self.assertIn("traps are what the agent cannot guess", self.block)
        self.assertIn("phrases I would really say", self.block)
        self.assertIn("does not end in \"assistant\"", self.block)
        self.assertIn("meetings, ClickUp, Google Drive, Gmail, Slack, GitHub", self.block)
        self.assertIn('so "read" is a wish for later', self.block)

    def test_it_offers_the_flow_page_before_the_pack_and_only_after_a_yes(self):
        ask = self.block.index("Shall I write the flow page to role-flow.html")
        self.assertLess(self.block.index("The flow page. After question 6"), ask)
        self.assertLess(ask, self.block.index("The sources. After I confirm the picture"))
        self.assertLess(self.block.index("The sources. After I confirm the picture"), self.block.index("The pack. Print"))
        self.assertIn("each only after my yes", self.block)
        self.assertIn("If I say no, show the plan as a table", self.block)
        self.assertIn("A change round is not a new question.", self.block)
        self.assertIn("must match the plan I confirmed", self.block)

    def test_it_tests_the_draft_on_the_real_case_before_writing(self):
        test = self.block.index("Shall I do a dry run of this plan on the real case you gave me?")
        self.assertLess(self.block.index("Print the whole role-pack.json"), test)
        self.assertLess(test, self.block.index("Shall I write this to role-pack.json"))
        self.assertIn("using only what is in this chat", self.block)
        self.assertIn("A dry-run round is not a new question.", self.block)
        self.assertIn("this checks the plan, not the agent", self.block)
        self.assertIn("After the agent is built, run the real test", self.block)

    def test_the_sources_step_connects_nothing(self):
        self.assertIn("This pack does not connect anything.", self.block)
        self.assertIn("Write no address, link, key, account or path, only the plain name.", self.block)
        self.assertIn("Do not install, connect or turn on anything.", self.block)

    def test_the_flow_page_loads_nothing_and_names_its_parts(self):
        self.assertIn("works with no network", self.block)
        self.assertIn("no script and no link to a font, an image or any other file", self.block)
        self.assertIn("Put on it only what is in the plan and in my answers.", self.block)
        for part in ('"You"', '"Automated"', '"What it reads"', '"What it never does"', '"New"',
                     '"What it needs"', '"After version 0"', '"Output"'):
            self.assertIn(part, self.block)
        self.assertIn("in the pack or on the flow page", self.block)

    def test_the_flow_page_shows_a_branch_and_each_kept_output(self):
        self.assertIn("do not use each other's output are a branch: stack them in one column", self.block)
        self.assertIn("If an earlier step produces something I keep", self.block)
        self.assertIn("A box takes the height of its own text.", self.block)

    def test_it_lists_the_types_it_does_not_create(self):
        self.assertIn("It will not create MCP servers, hooks, scripts or scheduled jobs.", self.block)
        self.assertIn("Create no skill, no agent and no settings file.", self.block)
        self.assertIn("always_on is null, unless I said yes to a routine.", self.block)
        self.assertIn("Do not add a routine I did not ask for.", self.block)

    def test_it_asks_about_a_routine_only_when_the_job_seems_to_need_one(self):
        self.assertIn("Only if my answers show that the job runs on a rhythm", self.block)
        self.assertIn("If it does not seem relevant, do not ask, and set always_on to null.", self.block)
        self.assertIn("A routine runs only steps a skill does, never a step I do myself.", self.block)
        self.assertIn("A routine only reads and reports. It saves nothing, sends nothing", self.block)
        self.assertLess(self.block.index("The sources. After I confirm the picture"),
                        self.block.index("The routine. Only if"))
        self.assertLess(self.block.index("The routine. Only if"), self.block.index("The pack. Print"))
        self.assertIn('"When it runs:"', self.block)

    def test_it_says_the_file_is_private_and_a_first_draft(self):
        self.assertIn("Do not commit them to a shared repo.", self.block)
        self.assertIn("first default to improve, not a proven process", self.block)

    def test_its_json_skeleton_parses_and_has_the_six_keys(self):
        found = re.findall(r"^```json\n(.*?)^```$", prompt("INTERVIEW.md"), flags=re.M | re.S)
        self.assertEqual(len(found), 1)
        skeleton = json.loads(found[0])
        self.assertEqual(list(skeleton), TOP_KEYS)
        self.assertEqual(skeleton["schema_version"], 2)
        self.assertEqual(sorted(skeleton["agent"]), sorted(V0_AGENT))
        self.assertEqual(skeleton["agent"]["tools"], "read-and-advise")
        self.assertEqual(sorted(skeleton["agent"]["env_requires"][0]), SOURCE_KEYS)
        self.assertIsNone(skeleton["always_on"])


class StartPromptTest(unittest.TestCase):
    def setUp(self):
        self.raw = prompt("START.md")
        self.block = flat(self.raw)

    def test_it_gives_the_start_notice_and_waits_for_a_yes(self):
        first = self.block[:self.block.index("Size check")]
        self.assertIn("judged by an AI", first)
        self.assertIn("goes to the model provider", first)
        self.assertIn("each only after my yes", first)
        self.assertIn("Then wait for my yes. If I do not say yes, stop.", first)

    def test_it_checks_the_size_before_it_drafts(self):
        size = self.block.index("Size check, first.")
        self.assertLess(size, self.block.index("The draft."))
        for part in ("one-off request", "saved project instruction", "one skill", "real agent",
                     "stop unless I say continue"):
            self.assertIn(part, self.block[size:self.block.index("The draft.")])

    def test_it_marks_guesses_and_asks_at_most_3_questions_in_order(self):
        self.assertIn('Write "Guess" next to every part you made up', self.block)
        self.assertIn("ask at most 3 questions in total, one at a time", self.block.replace("Then ask", "ask"))
        questions = re.findall(r'^\d\. "(.*?)"$', self.raw, flags=re.M)
        self.assertEqual(len(questions), 3)
        self.assertIn("last time you did this job", questions[0])
        self.assertIn("never do", questions[1])
        self.assertIn("read itself", questions[2])
        self.assertLess(self.block.index("The draft."), self.block.index("The questions."))
        self.assertIn("skipping any the chat already answers", self.block)

    def test_no_question_uses_the_banned_words(self):
        self.assertIn("Do not use the words command, skill, hook or MCP in a question to me.", self.block)
        for question in re.findall(r'^\d\. "(.*?)"$', self.raw, flags=re.M):
            self.assertNotRegex(question.lower(), r"\b(command|skill|hook|mcp)\b")
        for question in re.findall(r'"(Shall I[^"]*|Should the agent[^"]*)"', self.raw):
            self.assertNotRegex(question.lower(), r"\b(command|skill|hook|mcp)\b")

    def test_it_writes_only_after_a_yes_and_never_overwrites(self):
        self.assertIn("write the flow page only after my yes to its question, and the pack only after my yes", self.block)
        self.assertIn("Never overwrite a file", self.block)
        early = self.block[:self.block.index("Size check")]
        self.assertIn("If role-pack.json is there, tell me and stop.", early)
        self.assertIn("If role-flow.html is there, tell me and stop.", early)
        self.assertIn("Never write inside .claude/ or ~/.claude/.", self.block)
        self.assertIn("Write only role-flow.html and role-pack.json", self.block)
        self.assertIn("Open no file.", self.block)
        self.assertIn("Do not install, connect or turn on anything.", self.block)
        self.assertLess(self.block.index("Print the whole role-pack.json"),
                        self.block.index("Shall I write this to role-pack.json"))
        self.assertLess(self.block.index("Shall I write this to role-pack.json"), self.block.index("Writing:"))

    def test_it_keeps_the_pack_rules_of_the_interview(self):
        found = re.findall(r"^```json\n(.*?)^```$", self.raw, flags=re.M | re.S)
        self.assertEqual(len(found), 1)
        skeleton = json.loads(found[0])
        self.assertEqual(list(skeleton), TOP_KEYS)
        self.assertEqual(skeleton["schema_version"], 2)
        self.assertEqual(sorted(skeleton["agent"]), sorted(V0_AGENT))
        self.assertEqual(skeleton["agent"]["tools"], "read-and-advise")
        self.assertEqual(sorted(skeleton["agent"]["env_requires"][0]), SOURCE_KEYS)
        self.assertIsNone(skeleton["always_on"])
        self.assertIn("always_on is null unless I asked for a schedule", self.block)
        self.assertIn("side_effects false", self.block)
        self.assertIn("meetings, ClickUp, Google Drive, Gmail, Slack, GitHub", self.block)
        self.assertIn("Write no address, link, key, account or path.", self.block)
        self.assertIn("Put no secret, client name, person's name or absolute path in the pack or page.", self.block)
        self.assertIn("Never put a guess in the JSON", self.block)
        self.assertIn("no script, and no link to anything", self.block)

    def test_it_closes_with_version_0_and_the_build_hand_off(self):
        end = self.block[self.block.index("After writing, tell me:"):]
        self.assertIn("quick first draft, version 0", end)
        self.assertIn("INTERVIEW.md gives a more careful draft", end)
        self.assertIn("paste the prompt in role-packs/BUILD.md into Claude Code", end)
        self.assertIn("must not commit them to a shared repo", end)

    def test_the_block_is_short(self):
        # The JSON skeleton is about 150 words of the total.
        # 1050 before the build rules of SCHEMA.md were written into the block; 1200 is 150 words more.
        # 1260 after the stop rule and the review step were added (1247 words).
        self.assertLess(len(self.raw.split()), 1300)  # 1300 after the 9-step rule and the merge check were stated (1285 words)

    def test_it_states_the_build_rules_inline_and_does_not_send_claude_to_a_file(self):
        self.assertNotIn("follow SCHEMA.md", self.block)
        self.assertNotIn("SCHEMA.md", self.block)
        for part in (
            '"on demand" when always_on is null',
            '"on demand and scheduled" when a routine is set',
            "env_requires is [] when there is no source",
            "numbered from 1",
            "at most 60 characters",
            '"read" or "paste"',
            "1 to 3 routines",
            '"fixed-time" or "check-then-act"',
            "15, 30 or 60",
            'report_to "inbox"',
            "only steps a skill does",
            "at most 64 characters",
            "at most 1024 characters",
        ):
            self.assertIn(part, self.block)


STOP_RULE = 'Never guess when a source is missing or a step fails: stop and ask me'
SOURCES = {
    "https://www.anthropic.com/engineering/building-effective-agents",
    "https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents",
    "https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices",
    "https://code.claude.com/docs/en/sub-agents",
    "https://academy.claude.com/tutorials/one-request-a-workflow-or-an-agent",
    "https://claude.dev/blog/lessons-from-building-claude-code-how-we-use-skills/",
    "https://claude.dev/blog/rethinking-claude-code-best-practices/",
    "https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/",
    "https://claude.dev/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models/",
}
BANNED = r"\b(command|skill|hook|mcp)\b"


class StopRuleAndCheckpointTest(unittest.TestCase):
    def test_both_prompts_end_anti_jobs_with_the_stop_rule(self):
        for name in ("START.md", "INTERVIEW.md"):
            with self.subTest(file=name):
                block = flat(prompt(name))
                self.assertIn('the last line is always "%s"' % STOP_RULE if name == "START.md"
                              else 'The last line is always "%s"' % STOP_RULE, block)
                self.assertIn("ask me which to merge", block)

    def test_both_prompts_make_the_step_before_it_leaves_a_review_step_of_the_person(self):
        for name in ("START.md", "INTERVIEW.md"):
            with self.subTest(file=name):
                block = flat(prompt(name))
                self.assertIn("someone other than me, the step before it leaves is a review step I do", block)
                self.assertIn("skill null", block)
                self.assertIn("merge the review into", block)
                self.assertIn("if none of the 9 is mine, the last skill step becomes a step I do", block)
                self.assertIn("yes-or-no style check and does not count", block)

    def test_the_stop_rule_fits_the_schema_limits(self):
        line = STOP_RULE
        self.assertTrue(line.startswith("Never"))
        self.assertLessEqual(len(line), 120)
        self.assertEqual(pack_errors(self.pack_with(line)), [])

    def pack_with(self, line):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        pack["role"]["anti_jobs"] = pack["role"]["anti_jobs"][:4] + [line]
        return pack


class CheckAndEvalsPromptTest(unittest.TestCase):
    def setUp(self):
        self.raw = {name: prompt(name) for name in ("CHECK.md", "EVALS.md")}
        self.block = {name: flat(raw) for name, raw in self.raw.items()}

    def each(self):
        for name, block in self.block.items():
            with self.subTest(file=name):
                yield name, block

    def test_each_gives_the_start_notice_and_waits_for_a_yes(self):
        for name, block in self.each():
            first = block[:block.index("Then wait for my yes.")]
            self.assertIn("judged by an AI", first)
            self.assertIn("goes to the model provider", first)
            self.assertIn("Then wait for my yes. If I do not say yes, stop.", block)

    def test_each_reads_only_after_a_yes_and_never_overwrites(self):
        for name, block in self.each():
            if name == "CHECK.md":
                self.assertIn("read one file, role-pack.json, only after my yes", block)
                self.assertIn("read role-pack.json and nothing else", block)
                self.assertIn("You change nothing and write no file.", block)
                self.assertNotIn("Shall I write", block)
            else:
                self.assertIn("each only after my yes", block)
                self.assertIn("and read it only after my yes", block)
                self.assertIn("Skip any file that does not exist.", block)
                for note in ("role-notes.md", "role-baseline.md", "role-pack.json"):
                    self.assertIn(note, block)
                self.assertIn('"Shall I write these to role-evals.md in the current folder?"', block)
                self.assertLess(block.index("Shall I write these to role-evals.md"),
                                block.index("Write the file only after my yes."))
                self.assertIn("Never overwrite a file.", block)
                self.assertIn("If role-evals.md is there, tell me and stop.", block)
                self.assertIn("Write only role-evals.md", block)
                self.assertIn("Never write inside .claude/ or ~/.claude/.", block)

    def test_each_uses_plain_words_and_no_banned_word_in_a_question(self):
        for name, block in self.each():
            self.assertIn("Use plain words with me", block)
            for question in re.findall(r'"(Shall I[^"]*|Should the agent[^"]*)"', self.raw[name]):
                self.assertNotRegex(question.lower(), BANNED)
        self.assertIn("Do not use the words command, skill, hook or MCP in a question to me.",
                      self.block["EVALS.md"])
        self.assertIn("Ask me nothing, except the yes above.", self.block["CHECK.md"])

    def test_check_prints_a_short_table_with_one_next_step_per_improve_row(self):
        block = self.block["CHECK.md"]
        self.assertIn("at most 8 rows", block)
        self.assertIn('The Result is "Pass" or "Improve".', block)
        self.assertIn('An "Improve" row has exactly one next step', block)
        rules = re.findall(r"(?:^|\s)(\d)\. [A-Z]", block[block.index("The rules, in this order:"):
                                                          block.index("Judge only")])
        self.assertLessEqual(len(rules), 8)
        self.assertEqual(rules, [str(n) for n in range(1, len(rules) + 1)])
        for part in ("Simplest thing", "1,024 characters", "Stop rule", "Review checkpoint", "Clear steps"):
            self.assertIn(part, block)
        self.assertEqual(len(rules), 8)
        self.assertIn("8 rules", read("CHECK.md").split("````")[0])
        self.assertIn("Checkable result.", block)
        self.assertIn("Not over-specified.", block)
        self.assertNotIn('speaks as "I" or "you"', block)
        self.assertIn('Do not mark "Improve" for the word "you"', block)
        self.assertIn("EVALS.md drafts", block)
        self.assertLess(block.index("The rules, in this order:"), block.index("Change this first:"))
        self.assertIn("To make changes from your notes, use NEXT.md.", block)
        self.assertIn("Do not make any change yourself", block)

    def test_evals_asks_for_outcome_cases_and_does_not_run_them(self):
        block = self.block["EVALS.md"]
        for part in ("Name:", "Input:", "A good result:", "From:"):
            self.assertIn(part, block)
        self.assertIn("two colleagues would agree on pass or fail", block)
        self.assertIn("Grade the result, not the path.", block)
        self.assertIn("20 to 50 cases", block)
        self.assertIn("Say first what exists", block)
        self.assertIn("Do not run the cases, and do not run any step of the pack.", block)

    def test_the_why_parts_cite_only_the_fixed_sources_and_say_the_date_once(self):
        for name in ("CHECK.md", "EVALS.md"):
            with self.subTest(file=name):
                source = read(name)
                urls = set(re.findall(r"https?://[^\s)\]>\"'`]+", source))
                self.assertTrue(urls)
                self.assertLessEqual(urls, SOURCES)
                self.assertEqual(source.count("2026-12-17"), 1)
                self.assertNotIn("\u2014", source)
                self.assertIn("were not checked by us beyond that" if name == "CHECK.md" else "not checked by us beyond that",
                              flat(source))
        for url in SOURCES - {"https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents"}:
            self.assertIn(url, read("CHECK.md"))
        self.assertIn("https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents", read("EVALS.md"))

    def test_the_readme_lists_the_new_prompts_in_order(self):
        readme = read("README.md")
        table = readme.split("## What is here", 1)[1].split("## How to use it", 1)[0]
        for name in ("CHECK.md", "EVALS.md"):
            self.assertIn("| `%s` |" % name, table)
        path = readme.split("The careful path", 1)[1].split("## For people", 1)[0]
        order = [path.index(n) for n in ("INTERVIEW.md", "CHECK.md", "role-packs/BUILD.md", "role-notes.md",
                                         "EVALS.md", "NEXT.md")]
        self.assertEqual(order, sorted(order))

    def test_no_prompt_file_uses_an_em_dash(self):
        for name in ("START.md", "INTERVIEW.md", "CHECK.md", "EVALS.md", "README.md"):
            with self.subTest(file=name):
                self.assertNotIn("\u2014", read(name))


class SchemaAndSampleTest(unittest.TestCase):
    def schema_top_keys(self):
        source = read("SCHEMA.md")
        section = source.split("## The six top-level keys", 1)[1].split("\n## ", 1)[0]
        return re.findall(r"^\| `([a-z_]+)` \|", section, flags=re.M)

    def test_the_schema_table_lists_the_six_keys(self):
        self.assertEqual(self.schema_top_keys(), TOP_KEYS)

    def test_the_sample_is_json_with_version_2_and_the_keys_of_the_schema_table(self):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(pack["schema_version"], 2)
        self.assertEqual(sorted(pack), sorted(self.schema_top_keys()))

    def test_the_sample_obeys_the_limits(self):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(pack_errors(pack), [])

    def test_a_schema_1_pack_with_no_routine_is_still_valid(self):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        pack.update(schema_version=1, always_on=None)
        pack["agent"]["wake"] = "on demand"
        self.assertEqual(pack_errors(pack), [])

    def test_the_limits_accept_a_check_then_act_routine(self):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        pack["always_on"]["routines"].append({
            "name": "new-ticket-check", "kind": "check-then-act", "days": ["mon", "tue", "wed", "thu", "fri"],
            "times": [], "every_minutes": 15, "hours": {"from": "07:00", "to": "19:00"},
            "timezone": "America/Toronto", "steps": [2], "prepare": None, "check": "New tickets", "report_to": "inbox"})
        self.assertEqual(pack_errors(pack), [])

    def test_the_schema_example_routines_follow_the_rules(self):
        found = re.findall(r"^```json\n(.*?)^```$", read("SCHEMA.md"), flags=re.M | re.S)
        always_on = json.loads(found[-1])
        steps = [{"n": n, "skill": "a-skill"} for n in range(1, 5)]
        self.assertEqual(routine_errors(always_on, steps), [])

    def test_the_limits_accept_named_sources(self):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        pack["agent"]["env_requires"] = [{"source": "Help desk", "steps": [1], "access": "paste"},
                                         {"source": "Team chat", "steps": [5], "access": "read"}]
        self.assertEqual(pack_errors(pack), [])

    def test_the_limits_refuse_a_pack_that_breaks_them(self):
        good = json.loads(SAMPLE.read_text(encoding="utf-8"))
        breaks = {
            "schema_version": lambda p: p.update(schema_version=3),
            "schema_version: 1 has no routines": lambda p: p.update(schema_version=1),
            "role.id": lambda p: p["role"].update(id="default"),
            "role.title": lambda p: p["role"].update(title="Support assistant"),
            "role.one_job": lambda p: p["role"].update(one_job='Say "hi"'),
            "role.anti_jobs": lambda p: p["role"].update(anti_jobs=["Always reply."]),
            "process.attribution": lambda p: p["process"].update(source="library", attribution=""),
            "process.steps": lambda p: p["process"].update(steps=p["process"]["steps"][:2]),
            "process.steps[].skill": lambda p: p["process"]["steps"][0].update(skill="missing"),
            "skills[].description": lambda p: p["skills"][0].update(description="Groups tickets."),
            "skills[].side_effects": lambda p: p["skills"][0].update(side_effects=True),
            "skills[].evals": lambda p: p["skills"][0]["evals"].update(should_not_trigger=[]),
            "agent": lambda p: p["agent"].update(tools="terminal"),
            "agent ": lambda p: p["agent"].update(wake="on demand"),
            "agent.env_requires": lambda p: p["agent"].update(env_requires=[{"source": "x", "steps": [1], "access": "read"}] * 6),
            "agent.env_requires[].source": lambda p: p["agent"].update(env_requires=[{"source": "https://chat.example", "steps": [1], "access": "read"}]),
            "agent.env_requires[].steps": lambda p: p["agent"].update(env_requires=[{"source": "Team chat", "steps": [42], "access": "read"}]),
            "agent.env_requires[].access": lambda p: p["agent"].update(env_requires=[{"source": "Team chat", "steps": [1], "access": "write"}]),
            "always_on": lambda p: p.update(always_on={"schedule": "daily"}),
            "always_on.routines": lambda p: p["always_on"].update(routines=[]),
            "always_on.routines[].name": lambda p: p["always_on"]["routines"][0].update(name="Weekly Summary"),
            "always_on.routines[].kind": lambda p: p["always_on"]["routines"][0].update(kind="always"),
            "always_on.routines[].days": lambda p: p["always_on"]["routines"][0].update(days=["fri", "mon"]),
            "always_on.routines[].times": lambda p: p["always_on"]["routines"][0].update(times=["00:30"]),
            "always_on.routines[].timezone": lambda p: p["always_on"]["routines"][0].update(timezone="EST 5"),
            "always_on.routines[].steps": lambda p: p["always_on"]["routines"][0].update(steps=[1, 2]),
            "always_on.routines[].prepare": lambda p: p["always_on"]["routines"][0].update(prepare="https://desk.example"),
            "always_on.routines[].report_to": lambda p: p["always_on"]["routines"][0].update(report_to="team chat"),
            "always_on.routines[].every_minutes": lambda p: p["always_on"].update(routines=[dict(
                p["always_on"]["routines"][0], kind="check-then-act", times=[], every_minutes=5,
                hours={"from": "07:00", "to": "19:00"}, prepare=None, check="New tickets")]),
            "always_on.routines[].hours": lambda p: p["always_on"].update(routines=[dict(
                p["always_on"]["routines"][0], kind="check-then-act", times=[], every_minutes=15,
                hours={"from": "19:00", "to": "07:00"}, prepare=None, check="New tickets")]),
            "always_on.routines[].check": lambda p: p["always_on"].update(routines=[dict(
                p["always_on"]["routines"][0], kind="check-then-act", times=[], every_minutes=15,
                hours={"from": "07:00", "to": "19:00"}, prepare=None, check=None)]),
            "string": lambda p: p["role"].update(audience="See /etc/team"),
        }
        for rule, change in breaks.items():
            pack = copy.deepcopy(good)
            change(pack)
            with self.subTest(rule=rule):
                self.assertTrue([e for e in pack_errors(pack) if e.startswith(rule.strip())], pack_errors(pack))
        extra = copy.deepcopy(good)
        extra["cron"] = []
        self.assertEqual(pack_errors(extra), ["top-level keys"])


class FolderTest(unittest.TestCase):
    def test_nothing_in_it_names_a_person_a_company_of_ours_or_a_local_path(self):
        # The names are held as hashes so that this public file does not spell them out.
        hashes = {
            "4320472dca0d474b698d34e00ea152eae7c4fe91290b6745c78ed67b4b0551b4",
            "70fa5c262a530e45fc0e987b723f832aa08aa2a0a3bca95e137d3693d8e8d662",
            "345b37d0fcfcded20df73c4dfcb678c89422c921a91b17c3022ad0fa054731e6",
            "3848e9eff8d31953e3762251e377bb08f78099d2f2193740cd0523738da8b1a5",
            "265719f4e7ee032fe4a0c5ed5735a0530545e4f35c8648155dc5450330327e2a",
            "eabcc103521f954d9f2d75f3a6c7ac7db88f60065f26505a315d1b7d1d906048",
            "d0793bf682ad6f4825e742e3465b6208b5a54e238d26340b0d11aa5996bec826",
            "b5270bcbac59b94fe615fbc6324141afe42b945788ed4cfdb48b88dfb87b59e7",
            "76592e8a99940c952f826f0b1c6b2a937bc9e1ddc3eac9e8890555930e43422e",
            "d26a1d4891d441dca9b8f29b15282bed029aaa53640f7afeef2a495892af91bb",
            "8a1e095ab7b8a83c9c3fded8e60b25a25d846f82ab70c96f123a4f43b6a03849",
        }
        files = sorted(p for p in FOLDER.rglob("*") if p.is_file())
        self.assertTrue(files)
        for path in files:
            text = path.read_text(encoding="utf-8").lower()
            with self.subTest(file=str(path.relative_to(REPO))):
                words = re.findall(r"[a-z]+", text)
                self.assertEqual([w for w in words if hashlib.sha256(w.encode()).hexdigest() in hashes], [])
                self.assertNotRegex(text, r"/users/|/home/|@[a-z0-9-]+\.[a-z]")
                self.assertIsNone(SECRET_SHAPED.search(path.read_text(encoding="utf-8")))

    def test_the_sample_flow_page_shows_the_sample_pack_and_loads_nothing(self):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        page = (FOLDER / "examples" / "sample.role-flow.html").read_text(encoding="utf-8")
        self.assertIn(pack["role"]["one_job"], page)
        for step in pack["process"]["steps"]:
            self.assertIn("<h3>%s</h3>" % step["name"], page)
            self.assertIn(step["does"], page)
            if step["skill"]:
                self.assertIn(step["skill"], page)
        for line in pack["role"]["anti_jobs"]:
            self.assertIn(line, page)
        for part in ("You", "Automated", "What it reads", "What it never does", "What it needs", "After version 0"):
            self.assertIn(part, page)
        self.assertNotRegex(page.lower(), r"<script|<link|<img|<iframe|https?:|url\(|\bsrc=|@import")

    def test_it_holds_no_code(self):
        self.assertEqual(list(FOLDER.rglob("*.py")), [])

    def test_the_readme_says_the_four_things(self):
        readme = flat(read("README.md"))
        self.assertIn("This folder is an internal test.", readme)
        self.assertIn("It is not part of the check.", readme)
        self.assertIn("The promises of the check are unchanged.", readme)
        self.assertIn("The prompts here are judged by an AI.", readme)
        self.assertIn("START.md", readme)


if __name__ == "__main__":
    unittest.main()
