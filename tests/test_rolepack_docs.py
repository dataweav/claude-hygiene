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


def pack_errors(pack):
    """The v0 rules of role-pack.json, as SCHEMA.md writes them."""
    errors = []
    if not isinstance(pack, dict) or sorted(pack) != sorted(TOP_KEYS):
        return ["top-level keys"]
    if pack["schema_version"] != 1 or isinstance(pack["schema_version"], bool):
        errors.append("schema_version")

    role = pack["role"]
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}", role.get("id", "")) or role["id"] == "default":
        errors.append("role.id")
    for key in ("title", "voice", "audience"):
        value = role.get(key)
        if not isinstance(value, str) or not value or len(value) > 120 or "\n" in value:
            errors.append("role." + key)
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
    if not isinstance(agent, dict) or sorted(agent) != sorted(V0_AGENT) or any(
        agent[key] != V0_AGENT[key] for key in ("wake", "tools")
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
            if not isinstance(name, str) or not name or len(name) > 60 or "\n" in name or re.search(r"[/\\:@]", name):
                errors.append("agent.env_requires[].source")
            if not isinstance(item["steps"], list) or not item["steps"] or any(n not in numbers for n in item["steps"]):
                errors.append("agent.env_requires[].steps")
            if item["access"] not in ("read", "paste"):
                errors.append("agent.env_requires[].access")
    if pack["always_on"] is not None:
        errors.append("always_on")

    for value in strings(pack):
        if SECRET_SHAPED.search(value) or ABSOLUTE_PATH.search(value) or "${" in value:
            errors.append("string: " + value[:40])
        elif re.search(r"[\x00-\x1f\x7f]", value):
            errors.append("string: control character")
    return errors


class PromptShapeTest(unittest.TestCase):
    def test_each_prompt_file_has_exactly_one_text_block(self):
        for name in ("SWEEP.md", "INTERVIEW.md"):
            with self.subTest(file=name):
                self.assertEqual(len(text_blocks(read(name))), 1)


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
        self.assertIn("Write only these two new files, in the current folder.", self.block)
        self.assertIn("Do not open any file to do this.", self.block)
        # The confirmation question comes after the pack is printed and before the write rules.
        self.assertLess(self.block.index("Print the whole role-pack.json"),
                        self.block.index("Shall I write this to role-pack.json"))
        self.assertLess(self.block.index("Shall I write this to role-pack.json"),
                        self.block.index("Writing the files:"))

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
        test = self.block.index("Shall I try this plan on the real case you gave me?")
        self.assertLess(self.block.index("Print the whole role-pack.json"), test)
        self.assertLess(test, self.block.index("Shall I write this to role-pack.json"))
        self.assertIn("using only what is in this chat", self.block)
        self.assertIn("A test round is not a new question.", self.block)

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
        self.assertIn("always_on is null. Do not add scheduled work.", self.block)

    def test_it_says_the_file_is_private_and_a_first_draft(self):
        self.assertIn("Do not commit them to a shared repo.", self.block)
        self.assertIn("first default to improve, not a proven process", self.block)

    def test_its_json_skeleton_parses_and_has_the_six_keys(self):
        found = re.findall(r"^```json\n(.*?)^```$", prompt("INTERVIEW.md"), flags=re.M | re.S)
        self.assertEqual(len(found), 1)
        skeleton = json.loads(found[0])
        self.assertEqual(list(skeleton), TOP_KEYS)
        self.assertEqual(skeleton["schema_version"], 1)
        self.assertEqual(sorted(skeleton["agent"]), sorted(V0_AGENT))
        self.assertEqual(skeleton["agent"]["tools"], "read-and-advise")
        self.assertEqual(sorted(skeleton["agent"]["env_requires"][0]), SOURCE_KEYS)
        self.assertIsNone(skeleton["always_on"])


class SchemaAndSampleTest(unittest.TestCase):
    def schema_top_keys(self):
        source = read("SCHEMA.md")
        section = source.split("## The six top-level keys", 1)[1].split("\n## ", 1)[0]
        return re.findall(r"^\| `([a-z_]+)` \|", section, flags=re.M)

    def test_the_schema_table_lists_the_six_keys(self):
        self.assertEqual(self.schema_top_keys(), TOP_KEYS)

    def test_the_sample_is_json_with_version_1_and_the_keys_of_the_schema_table(self):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(pack["schema_version"], 1)
        self.assertEqual(sorted(pack), sorted(self.schema_top_keys()))

    def test_the_sample_obeys_the_v0_limits(self):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(pack_errors(pack), [])

    def test_the_limits_accept_named_sources(self):
        pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
        pack["agent"]["env_requires"] = [{"source": "Help desk", "steps": [1], "access": "paste"},
                                         {"source": "Team chat", "steps": [5], "access": "read"}]
        self.assertEqual(pack_errors(pack), [])

    def test_the_limits_refuse_a_pack_that_breaks_them(self):
        good = json.loads(SAMPLE.read_text(encoding="utf-8"))
        breaks = {
            "schema_version": lambda p: p.update(schema_version=2),
            "role.id": lambda p: p["role"].update(id="default"),
            "role.one_job": lambda p: p["role"].update(one_job='Say "hi"'),
            "role.anti_jobs": lambda p: p["role"].update(anti_jobs=["Always reply."]),
            "process.attribution": lambda p: p["process"].update(source="library", attribution=""),
            "process.steps": lambda p: p["process"].update(steps=p["process"]["steps"][:2]),
            "process.steps[].skill": lambda p: p["process"]["steps"][0].update(skill="missing"),
            "skills[].description": lambda p: p["skills"][0].update(description="Groups tickets."),
            "skills[].side_effects": lambda p: p["skills"][0].update(side_effects=True),
            "skills[].evals": lambda p: p["skills"][0]["evals"].update(should_not_trigger=[]),
            "agent": lambda p: p["agent"].update(tools="terminal"),
            "agent.env_requires": lambda p: p["agent"].update(env_requires=[{"source": "x", "steps": [1], "access": "read"}] * 6),
            "agent.env_requires[].source": lambda p: p["agent"].update(env_requires=[{"source": "https://chat.example", "steps": [1], "access": "read"}]),
            "agent.env_requires[].steps": lambda p: p["agent"].update(env_requires=[{"source": "Team chat", "steps": [42], "access": "read"}]),
            "agent.env_requires[].access": lambda p: p["agent"].update(env_requires=[{"source": "Team chat", "steps": [1], "access": "write"}]),
            "always_on": lambda p: p.update(always_on={"schedule": "daily"}),
            "string": lambda p: p["role"].update(audience="See /etc/team"),
        }
        for rule, change in breaks.items():
            pack = copy.deepcopy(good)
            change(pack)
            with self.subTest(rule=rule):
                self.assertTrue([e for e in pack_errors(pack) if e.startswith(rule)], pack_errors(pack))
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
        self.assertIn("Both prompts are judged by an AI.", readme)


if __name__ == "__main__":
    unittest.main()
