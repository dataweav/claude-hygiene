"""session_summary: window, counting rules, schema, failure modes, switches, local copy, parent path."""
import copy
import io
import json
import os
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone

from helpers import Sandbox, fixture  # sets sys.path to the scripts
import common  # noqa: E402
import summary  # noqa: E402
import transcript  # noqa: E402

SID = "sess-0001"
T0 = datetime.now(timezone.utc) + timedelta(seconds=120)  # lines after the run started


def ts(sec):
    return (T0 + timedelta(seconds=sec)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def usage(i=0, o=0, cr=0, cc=0):
    return {"input_tokens": i, "output_tokens": o, "cache_read_input_tokens": cr, "cache_creation_input_tokens": cc}


def asst(sec, mid, blocks=(), model="claude-sonnet-4-6", u=None, side=False):
    return {"type": "assistant", "timestamp": ts(sec), "sessionId": SID, "isSidechain": side, "uuid": "a%s" % sec,
            "message": {"id": mid, "role": "assistant", "model": model, "usage": u or usage(),
                        "content": list(blocks)}}


def use(tid, name, **inp):
    return {"type": "tool_use", "id": tid, "name": name, "input": inp}


def user(sec, content, **extra):
    d = {"type": "user", "timestamp": ts(sec), "sessionId": SID, "isSidechain": False, "uuid": "u%s" % sec,
         "message": {"role": "user", "content": content}}
    d.update(extra)
    return d


def result(sec, tid, err=None):
    b = {"type": "tool_result", "tool_use_id": tid, "content": "x"}
    if err is not None:
        b["is_error"] = err
    return user(sec, [b])


class Base(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox()
        self.addCleanup(self.sb.close)
        self.proj = os.path.join(self.sb.home, ".claude", "projects", "-work-proj")
        os.makedirs(self.proj)
        self.path = os.path.join(self.proj, SID + ".jsonl")

    def write(self, lines, path=None, mode="w"):
        with open(path or self.path, mode) as f:
            for l in lines:
                f.write((l if isinstance(l, str) else json.dumps(l)) + "\n")

    def start(self, sid=SID, at_ms=None):
        """What SessionStart leaves behind: run_start in cursor.json."""
        ctx = common.resolve_config(self.sb.env())
        common.cursor_update(ctx, sid, run_start=at_ms if at_ms is not None else common.ts_ms(ts(0)) - 1000)

    def end(self, path=None, sid=SID, **over):
        f = fixture("session_end")
        f["session_id"] = sid
        f["transcript_path"] = path or self.path
        f.update(over.pop("fields", {}))
        env = dict(USAGE_DRY_RUN="1", USAGE_STABLE_MS="0")
        env.update(over)
        before = len(self.sb.dry_events())
        self.sb.run("", stdin=json.dumps(f), **env)
        return self.sb.dry_events()[before:]

    def summary_of(self, evs):
        s = [e for e in evs if e["event"] == "session_summary"]
        self.assertLessEqual(len(s), 1)
        return s[0]["properties"] if s else None


class Window(Base):
    def cur_file(self, sid=SID):
        return os.path.join(self.sb.data, "cursors", sid + ".json")

    def test_fresh_session(self):
        self.start()
        self.write([user(1, "hello"), asst(2, "m1", [use("t1", "Read")], u=usage(5, 6, 7, 8)), result(3, "t1")])
        evs = self.end()
        self.assertEqual([e["event"] for e in evs], ["session_ended", "session_summary"])
        p = self.summary_of(evs)
        self.assertTrue(common.validate_summary(p))
        self.assertEqual((p["parse_ok"], p["parse_error"], p["parse_version"]), (True, "none", 1))
        self.assertEqual((p["prompts"], p["assistant_turns"], p["tool_calls"], p["span_s"]), (1, 1, 1, 2))
        self.assertEqual(p["tools"], {"Read": 1})
        self.assertEqual(p["permission_mode"], "default")
        self.assertEqual(p["models"], [{"model": "claude-sonnet-4-6", "input_tokens": 5, "output_tokens": 6,
                                        "cache_read_tokens": 7, "cache_creation_tokens": 8}])

    def test_lines_before_run_start_ignored(self):
        self.start()
        old = (T0 - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        a = asst(0, "old", [use("o1", "Read")], u=usage(900, 900))
        a["timestamp"] = old
        u = user(0, "an old prompt")
        u["timestamp"] = old
        self.write([u, a, user(1, "new prompt")])
        p = self.summary_of(self.end())
        self.assertEqual((p["prompts"], p["tool_calls"], p["models"]), (1, 0, []))

    def test_result_inside_window_matches_call_before_it(self):
        self.start()
        old = asst(0, "old", [use("o1", "Edit", old_string="a", new_string="b\nc")])
        old["timestamp"] = (T0 - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        self.write([old, result(1, "o1")])
        p = self.summary_of(self.end())
        self.assertEqual((p["tool_calls"], p["lines_added"], p["lines_removed"]), (0, 2, 1))

    def test_lines_before_notice_ignored(self):
        self.start()
        with open(os.path.join(self.sb.udir, "notice.json"), "w") as f:
            json.dump({"version": common.NOTICE_VERSION, "shown_at": ts(5), "session_id": "sess-earlier"}, f)
        self.write([user(1, "before"), user(4, "before"), user(6, "after"), user(7, "after")])
        self.assertEqual(self.summary_of(self.end())["prompts"], 2)

    def test_second_session_end_sends_only_new_part(self):
        self.start()
        self.write([user(1, "one"), user(2, "two")])
        self.assertEqual(self.summary_of(self.end())["prompts"], 2)
        self.assertIsNone(self.summary_of(self.end()))  # nothing new: nothing sent
        self.write([user(3, "three")], mode="a")  # resume in the same file
        evs = self.end()
        self.assertEqual(self.summary_of(evs)["prompts"], 1)
        cur = common.load_json(self.cur_file())
        self.assertGreater(cur["last_ts"], common.ts_ms(ts(3)))

    def test_event_id_is_stable_and_differs_per_window(self):
        self.start()
        self.write([user(1, "one")])
        a = self.summary_of(self.end())["event_id"]
        self.write([user(2, "two")], mode="a")
        b = self.summary_of(self.end())["event_id"]
        self.assertNotEqual(a, b)
        self.assertRegex(a, r"^[0-9a-f-]{36}$")

    def test_no_run_start_sends_no_summary(self):
        self.write([user(1, "one")])
        evs = self.end()
        self.assertEqual([e["event"] for e in evs], ["session_ended"])
        self.assertFalse(os.path.exists(os.path.join(self.sb.udir, "my-usage.jsonl")))

    def test_session_start_hook_writes_run_start_only(self):
        self.sb.run("session_start_startup", USAGE_DRY_RUN="1")
        raw = self.sb.read(os.path.join("cursors", SID + ".json"))
        cur = json.loads(raw)
        self.assertEqual(set(cur), {"run_start", "seen"})
        self.assertNotIn("/", raw)
        # about 2 seconds before now, so a prompt written just before the hook ran is kept
        self.assertTrue(1000 < cur["seen"] - cur["run_start"] < 30000)
        self.assertLess(abs(cur["run_start"] - common.now_ms()), 30000)

    def test_compact_does_not_reset_run_start(self):
        self.sb.run("session_start_startup", USAGE_DRY_RUN="1")
        a = common.load_json(self.cur_file())
        time.sleep(0.01)
        self.sb.run("session_start_compact", USAGE_DRY_RUN="1")
        self.assertEqual(common.load_json(self.cur_file()), a)

    def test_old_cursor_files_removed_on_session_start(self):
        ctx = common.resolve_config(self.sb.env())
        common.cursor_update(ctx, "old-one", run_start=1)
        common.cursor_update(ctx, "new-one", run_start=2)
        old = os.path.join(self.sb.data, "cursors", "old-one.json")
        t = time.time() - 31 * 86400
        os.utime(old, (t, t))
        self.sb.run("session_start_startup", USAGE_DRY_RUN="1")
        self.assertEqual(set(common.read_cursor(ctx)), {"new-one", SID})

    def test_cursor_files_are_per_session_and_safe_names(self):
        ctx = common.resolve_config(self.sb.env())
        common.cursor_update(ctx, "a", run_start=1)
        common.cursor_update(ctx, "b", run_start=2)
        common.cursor_update(ctx, "../x/y:z", run_start=3)
        names = sorted(os.listdir(os.path.join(self.sb.data, "cursors")))
        self.assertTrue(all("/" not in n and n.endswith(".json") for n in names))
        self.assertEqual(len(names), 3)
        self.assertFalse(os.path.exists(os.path.join(self.sb.data, "x")))
        self.assertEqual(common.read_session_cursor(ctx, "a")["run_start"], 1)
        self.assertEqual(common.read_session_cursor(ctx, "../x/y:z")["run_start"], 3)

    def test_cursor_update_merges_fields(self):
        ctx = common.resolve_config(self.sb.env())
        common.cursor_update(ctx, "a", run_start=1)
        common.cursor_update(ctx, "a", last_ts=5)
        e = common.read_session_cursor(ctx, "a")
        self.assertEqual((e["run_start"], e["last_ts"]), (1, 5))


class Counting(Base):
    def one(self, lines):
        self.start()
        self.write(lines)
        return self.summary_of(self.end())

    def test_tokens_dedupe_by_message_id_keep_last(self):
        p = self.one([asst(1, "m1", [use("a", "Read")], u=usage(1, 1)), asst(2, "m1", [use("b", "Grep")], u=usage(10, 20, 30, 40)),
                      asst(3, "m2", u=usage(100, 200)), asst(4, "m3", model="claude-opus-4-6", u=usage(7, 8))])
        by = {m["model"]: m for m in p["models"]}
        self.assertEqual(by["claude-sonnet-4-6"]["input_tokens"], 110)
        self.assertEqual(by["claude-sonnet-4-6"]["output_tokens"], 220)
        self.assertEqual(by["claude-sonnet-4-6"]["cache_read_tokens"], 30)
        self.assertEqual(by["claude-opus-4-6"]["output_tokens"], 8)
        self.assertEqual(p["assistant_turns"], 3)
        self.assertEqual(p["tool_calls"], 2)

    def test_prompts_rules(self):
        p = self.one([
            user(1, "typed"),
            user(2, [{"type": "text", "text": "typed in blocks"}]),
            result(3, "x"),                                        # tool result
            user(4, "meta", isMeta=True),
            user(5, "summary of the old chat", isCompactSummary=True),
            user(6, "<command-name>/clear</command-name>"),
            user(7, "<local-command-stdout>x</local-command-stdout>"),
            user(8, "[Request interrupted by user]"),
            user(9, [{"type": "text", "text": "a"}, {"type": "tool_result", "tool_use_id": "q", "content": "b"}]),
            user(10, ""),
            dict(user(11, "from a subagent"), isSidechain=True),
            user(12, {"not": "valid"}),
        ])
        self.assertEqual(p["prompts"], 2)

    def test_lines_commits_prs_only_on_non_error_results(self):
        calls = [use("e1", "Edit", old_string="a\nb", new_string="c\nd\ne"),            # ok
                 use("e2", "Edit", old_string="1\n2\n3", new_string="4"),               # error
                 use("m1", "MultiEdit", edits=[{"old_string": "a", "new_string": "b\nc"}, {"old_string": "x\ny", "new_string": "z"}]),
                 use("w1", "Write", content="1\n2\n3\n4"),
                 use("n1", "NotebookEdit", new_source="x\ny"),
                 use("g1", "Bash", command="git commit -m 'x'"),
                 use("g2", "Bash", command="git commit -m 'failed'"),                    # error
                 use("g3", "Bash", command="FOO=1 cd sub && git commit -am y"),          # env word, then cd, then commit: counts
                 use("g4", "Bash", command='cd "my dir" && gh pr create --fill'),
                 use("g5", "Bash", command="echo git commit"),                           # not a commit
                 use("g6", "Bash", command="GIT_AUTHOR_NAME=a git commit -m z"),
                 use("g7", "Bash", command="git commit-tree abc"),                       # not a commit
                 use("g8", "Bash", command="git commit")]                                # no result at all
        res = [result(2, "e1", False), result(3, "e2", True), result(4, "m1"), result(5, "w1"), result(6, "n1"),
               result(7, "g1", False), result(8, "g2", True), result(9, "g3"), result(10, "g4"),
               result(11, "g5"), result(12, "g6"), result(13, "g7")]
        p = self.one([asst(1, "m1", calls)] + res)
        self.assertEqual(p["lines_added"], 3 + 3 + 4 + 2)
        self.assertEqual(p["lines_removed"], 2 + 1 + 2)
        self.assertEqual((p["commits"], p["prs"]), (3, 1))  # g1, g3, g6
        self.assertEqual(p["tools"], {"Edit": 2, "MultiEdit": 1, "Write": 1, "NotebookEdit": 1, "Bash": 8})

    def commits_prs(self, cmd):
        """(commits, prs) counted for one successful Bash call."""
        return transcript._command_kinds(cmd)

    def test_commit_and_pr_matcher(self):
        yes_commit = ["git add . && git commit -m x", "git -C dir commit -m x", "git -c user.name=a commit -m x",
                      "git status; git commit", "(cd x && git commit -m y)", "git status\ngit commit -m z",
                      "A=1 B=2 git commit -m z", "git commit -m 'a; b' && git commit -m c",
                      "git commit -m \"$(cat <<'EOF'\nmsg\nEOF\n)\"", "false || git commit -m x"]
        for c in yes_commit:
            self.assertEqual(self.commits_prs(c), (1, 0), c)
        self.assertEqual(self.commits_prs("git push && gh pr create --fill"), (0, 1))
        self.assertEqual(self.commits_prs("git commit -m a && git push && gh pr create && gh pr create"), (1, 1))
        for c in ["git commit --dry-run", "git commit -m x --dry-run", 'echo "git commit"', "echo git commit",
                  "cat <<EOF\ngit commit -m x\nEOF", "git commit-tree abc", "git -C commit status",
                  'echo "x && git commit"', "git status && echo gh pr create"]:
            self.assertEqual(self.commits_prs(c), (0, 0), c)

    def test_commit_counted_end_to_end_once_per_call(self):
        p = self.one([asst(1, "m1", [use("g", "Bash", command="git add . && git commit -m x && gh pr create")]),
                      result(2, "g")])
        self.assertEqual((p["commits"], p["prs"]), (1, 1))

    def test_bash_wrapper_is_not_a_prompt_and_images_count(self):
        p = self.one([
            user(1, "<bash-input>ls</bash-input>"),
            user(2, "<bash-stdout>x</bash-stdout><bash-stderr></bash-stderr>"),
            user(3, [{"type": "text", "text": "look"}, {"type": "image", "source": {"type": "base64"}}]),
            user(4, [{"type": "text", "text": "a"}, {"type": "mystery"}]),
            user(5, [{"type": "image", "source": {}}]),
        ])
        self.assertEqual(p["prompts"], 1)

    def test_trailing_newline_is_not_a_valid_name(self):
        self.assertEqual(common.clean_name("abc\n"), "invalid")
        self.assertEqual(common.clean_name("abc"), "abc")
        self.assertEqual(common.clean_model("claude-opus-4-6\n"), "other")
        self.assertFalse(common.TOOL_RE.fullmatch("Bash\n"))
        p = self.one([asst(1, "m1", [use("a", "Bash\n")], u=usage(1, 1))])
        self.assertEqual(p["tools"], {"other": 1})

    def test_model_ids_are_normalised(self):
        for given, want in (("claude-opus-5-5[1m]", "claude-opus-5-5"),
                            ("us.anthropic.claude-sonnet-5-5-v1:0", "claude-sonnet-5-5"),
                            ("eu.anthropic.claude-haiku-5-v2:1", "claude-haiku-5"),
                            ("global.anthropic.claude-opus-5-5", "claude-opus-5-5"),
                            ("anthropic.claude-opus-5-5-v1:0", "claude-opus-5-5"),
                            ("arn:aws:bedrock:us-east-1:123456789012:inference-profile/us.anthropic.claude-x", "other"),
                            ("claude-123456789012", "other"), ("gpt-5", "other"), (None, "other"), ("", "other")):
            self.assertEqual(common.clean_model(given), want, given)
        p = self.one([asst(1, "m1", model="claude-opus-5-5[1m]", u=usage(1, 2)),
                      asst(2, "m2", model="us.anthropic.claude-opus-5-5-v1:0", u=usage(3, 4))])
        self.assertEqual([m["model"] for m in p["models"]], ["claude-opus-5-5"])
        self.assertEqual(p["models"][0]["output_tokens"], 6)

    def test_tool_names_subagents_plan_mode(self):
        p = self.one([asst(1, "m1", [use("a", "Agent", subagent_type="x"), use("b", "Task"), use("c", "ExitPlanMode"),
                                     use("d", "mcp__srv__tool"), use("e", "mcp__other__tool"), use("f", "lowercase"),
                                     use("g", "Has_Underscore"), {"type": "tool_use", "name": 5}, "junk"])])
        self.assertEqual((p["subagent_calls"], p["plan_mode_uses"], p["tool_calls"]), (2, 1, 7))
        self.assertEqual(p["tools"], {"Agent": 1, "Task": 1, "ExitPlanMode": 1, "mcp": 2, "other": 2})

    def test_subagent_files_and_sidechain_lines(self):
        self.start()
        self.write([asst(1, "main", [use("a", "Read")], u=usage(1, 1)),
                    asst(2, "side1", [use("b", "Grep")], u=usage(10, 20), side=True),
                    user(3, "from sidechain", isSidechain=True)])
        sub = os.path.join(self.proj, SID, "subagents")
        os.makedirs(sub)
        self.write([asst(4, "side2", [use("c", "Edit", old_string="a", new_string="b\nc")], u=usage(100, 200)),
                    user(5, "sub prompt"), result(6, "c")], path=os.path.join(sub, "agent-1.jsonl"))
        self.write([asst(7, "side3", [], u=usage(1000, 2000))], path=os.path.join(sub, "agent-2.txt"))  # wrong name
        os.symlink(os.path.join(sub, "agent-1.jsonl"), os.path.join(sub, "agent-3.jsonl"))              # symlink
        p = self.summary_of(self.end())
        self.assertEqual(p["prompts"], 0)
        self.assertEqual(p["tool_calls"], 3)
        self.assertEqual(p["lines_added"], 2)
        self.assertEqual(p["subagent_tokens"], 330)
        self.assertEqual(p["assistant_turns"], 1)
        self.assertEqual(p["models"][0]["input_tokens"], 111)

    def test_caps_the_number_of_subagent_files(self):
        sub = os.path.join(self.proj, SID, "subagents")
        os.makedirs(sub)
        for i in range(transcript.MAX_SUBAGENT_FILES + 10):
            open(os.path.join(sub, "a%03d.jsonl" % i), "w").close()
        self.assertEqual(len(transcript.subagent_files(self.path, SID)), transcript.MAX_SUBAGENT_FILES)
        self.assertEqual(transcript.subagent_files(self.path, "../escape"), [])

    def test_workflow_subagent_files_are_found_and_links_are_not_followed(self):
        run = os.path.join(self.proj, SID, "subagents", "workflows", "wf_1")
        os.makedirs(run)
        open(os.path.join(run, "a.jsonl"), "w").close()
        os.symlink(run, os.path.join(self.proj, SID, "subagents", "workflows", "wf_link"))
        self.assertEqual([os.path.basename(p) for p in transcript.subagent_files(self.path, SID)], ["a.jsonl"])

    def test_commit_with_several_git_flags(self):
        for cmd in ('git -c user.name=A -c user.email=b@c commit -m x', 'git -c user.name="A B" commit',
                    "git -C /tmp/x -c a=b --no-pager commit", "git --git-dir=/x/.git commit -m y"):
            self.assertEqual(transcript._command_kinds(cmd), (1, 0), cmd)
        for cmd in ("git log commit", "git -c a=b status", "git committed", "git -c a=b commit --dry-run"):
            self.assertEqual(transcript._command_kinds(cmd), (0, 0), cmd)

    def test_bookkeeping_entries_are_not_tools(self):
        st = transcript._State(0)
        for i, name in enumerate(("Read", "SubagentHandback")):
            st.tool_use({"name": name, "id": "t%d" % i, "input": {}})
        self.assertEqual((st.tool_calls, st.tools), (1, {"Read": 1}))

    def test_synthetic_model_dropped_arn_becomes_other_and_caps_models(self):
        arn = "arn:aws:bedrock:us-east-1:123456789012:inference-profile/x"
        lines = [asst(1, "s", model="<synthetic>", u=usage(1, 1)), asst(2, "b", model=arn, u=usage(1, 5))]
        for i in range(6):
            lines.append(asst(3 + i, "k%d" % i, model="claude-m%d" % i, u=usage(1, 100 + i)))
        p = self.one(lines)
        names = [m["model"] for m in p["models"]]
        self.assertEqual(len(names), 5)
        self.assertIn("other", names)
        self.assertNotIn("<synthetic>", names)
        self.assertEqual(sum(m["output_tokens"] for m in p["models"]), 5 + sum(100 + i for i in range(6)))
        self.assertEqual([m for m in p["models"] if m["model"] == "other"][0]["output_tokens"], 5 + 100 + 101)

    def test_tool_keys_capped_at_30(self):
        blocks = [use("t%d" % i, "Tool" + "".join(chr(65 + int(d)) for d in str(i))) for i in range(45)]
        p = self.one([asst(1, "m", blocks)])
        self.assertLessEqual(len(p["tools"]), 30)
        self.assertEqual(sum(p["tools"].values()), 45)
        self.assertTrue(common.validate_summary(p))

    def test_bad_shapes_are_skipped_not_raised(self):
        junk = ['{"type":"assistant","timestamp":5}', '{"type":"assistant","timestamp":"2099-01-01T00:00:00Z","message":"x"}',
                json.dumps(asst(1, "m", [use("a", "Read")], u={"input_tokens": "9", "output_tokens": True})),
                '[1,2]', '{"type":"user","timestamp":"nope"}', "", asst(2, 5)]
        p = self.one(junk + [user(3, "ok"), user(4, "ok"), user(5, "ok"), user(6, "ok"), user(7, "ok"), user(8, "ok")])
        self.assertTrue(p["parse_ok"])
        self.assertEqual(p["models"][0]["input_tokens"], 0)


class Failures(Base):
    def test_bad_lines(self):
        self.start()
        self.write(["not json"] * 3 + [user(1, "x")])
        p = self.summary_of(self.end())
        self.assertEqual((p["parse_ok"], p["parse_error"]), (False, "bad_lines"))
        self.assertEqual(set(p) - set(common.COMMON_PROPS), {"parse_version", "parse_ok", "parse_error"})
        self.assertTrue(common.validate_summary(p))

    def test_assistant_lines_without_usage_are_bad_lines(self):
        self.start()
        noisy = [dict(asst(1, "m1", [use("a", "Read")]), message={"id": "m1", "role": "assistant", "content": []}),
                 asst(2, "m2", u={"tokens_in": 5, "tokens_out": 6}), user(3, "hi")]
        self.write(noisy)
        p = self.summary_of(self.end())
        self.assertEqual((p["parse_ok"], p["parse_error"]), (False, "bad_lines"))
        self.assertEqual(set(p) - set(common.COMMON_PROPS), {"parse_version", "parse_ok", "parse_error"})
        self.assertTrue(common.validate_summary(p))

    def test_user_only_window_is_still_ok(self):
        self.start()
        self.write([user(1, "hi")])
        self.assertTrue(self.summary_of(self.end())["parse_ok"])

    def test_too_big_with_lowered_limit(self):
        self.start()
        self.write([user(1, "x" * 200)])
        old = transcript.MAX_READ_BYTES
        transcript.MAX_READ_BYTES = 50
        self.addCleanup(setattr, transcript, "MAX_READ_BYTES", old)
        ctx = self.inproc_ctx()
        evs = self.inproc_end(ctx)
        p = evs[-1]["properties"]
        self.assertEqual((p["parse_ok"], p["parse_error"]), (False, "too_big"))
        self.assertNotIn("prompts", p)
        # tried once: not read again next time
        self.assertGreater(common.read_session_cursor(ctx, SID)["last_ts"], common.now_ms() - 60000)

    def inproc_ctx(self):
        return common.resolve_config(self.sb.env(USAGE_DRY_RUN="1", USAGE_STABLE_MS="0"))

    def inproc_end(self, ctx, path=None):
        job = {"session_id": SID, "transcript_path": path or self.path, "cwd": self.sb.proj, "reason": "other",
               "permission_mode": "plan", "agent_id": False, "agent_type": None}
        env = self.sb.env(USAGE_DRY_RUN="1", USAGE_STABLE_MS="0")
        if os.path.exists(self.sb.dry_file()):
            os.remove(self.sb.dry_file())
        summary.run_job({"job": job, "debug": False}, env)
        return self.sb.dry_events()

    def test_timeout(self):
        self.start()
        self.write([user(i, "x") for i in range(1, 1200)])
        counts, err, _ = transcript.parse_files([(self.path, False)], 0, seconds=-1)
        self.assertEqual((counts, err), (None, "timeout"))

    def assertNoFile(self, path):
        self.start()
        evs = self.end(path=path)
        p = self.summary_of(evs)
        self.assertEqual((p["parse_ok"], p["parse_error"]), (False, "no_file"))
        self.assertTrue(common.validate_summary(p))

    def test_no_file(self):
        self.assertNoFile(os.path.join(self.proj, "missing.jsonl"))

    def test_path_outside_projects_folder(self):
        out = os.path.join(self.sb.tmp, "elsewhere.jsonl")
        self.write([user(1, "x")], path=out)
        self.assertNoFile(out)
        sneaky = os.path.join(self.proj, "..", "..", "..", "..", "elsewhere.jsonl")
        self.assertIsNone(transcript.safe_transcript(sneaky, self.sb.env()))

    def test_wrong_extension(self):
        p = os.path.join(self.proj, "a.txt")
        self.write([user(1, "x")], path=p)
        self.assertNoFile(p)

    def test_symlink_transcript(self):
        real = os.path.join(self.sb.tmp, "real.jsonl")
        self.write([user(1, "x")], path=real)
        link = os.path.join(self.proj, "link.jsonl")
        os.symlink(real, link)
        self.assertNoFile(link)

    def test_not_a_string(self):
        for bad in (None, 5, [], "", "a\0b.jsonl"):
            self.assertIsNone(transcript.safe_transcript(bad, self.sb.env()))

    def test_claude_config_dir_is_honoured(self):
        cfg = os.path.join(self.sb.tmp, "cfg")
        os.makedirs(os.path.join(cfg, "projects", "p"))
        p = os.path.join(cfg, "projects", "p", "s.jsonl")
        self.write([user(1, "x")], path=p)
        self.assertIsNotNone(transcript.safe_transcript(p, self.sb.env(CLAUDE_CONFIG_DIR=cfg)))
        self.assertIsNone(transcript.safe_transcript(p, self.sb.env()))

    def test_no_file_does_not_move_the_cursor(self):
        self.start()
        before = common.read_session_cursor(common.resolve_config(self.sb.env()), SID).get("last_ts")
        self.end(path=os.path.join(self.proj, "missing.jsonl"))
        self.assertEqual(common.read_session_cursor(common.resolve_config(self.sb.env()), SID).get("last_ts"), before)


class Validate(unittest.TestCase):
    def good(self):
        p = {"team": "t", "project": "p", "session_id": "s", "identity_mode": "env", "plugin_version": "0.4.1",
             "os": "linux", "remote": False, "in_subagent": False, "event_id": "e", "$lib": "x",
             "$geoip_disable": True, "parse_version": 1, "parse_ok": True, "parse_error": "none", "span_s": 5,
             "prompts": 1, "assistant_turns": 1, "tool_calls": 2, "tools": {"Read": 1, "mcp": 1}, "subagent_calls": 0,
             "plan_mode_uses": 0, "permission_mode": "default", "lines_added": 1, "lines_removed": 0, "commits": 0,
             "prs": 0, "subagent_tokens": 0,
             "models": [{"model": "claude-a", "input_tokens": 1, "output_tokens": 1, "cache_read_tokens": 0,
                         "cache_creation_tokens": 0}]}
        return p

    def drops(self, mutate):
        p = self.good()
        mutate(p)
        self.assertFalse(common.validate_summary(p))

    def test_good(self):
        self.assertTrue(common.validate_summary(self.good()))

    def test_bad_key(self):
        self.drops(lambda p: p.update(extra=1))
        self.drops(lambda p: p["models"][0].update(extra=1))
        self.drops(lambda p: p["models"][0].pop("model"))
        self.drops(lambda p: p.pop("commits"))

    def test_bad_type(self):
        for k in ("prompts", "span_s", "lines_added", "subagent_tokens"):
            self.drops(lambda p: p.update({k: "5"}))
            self.drops(lambda p: p.update({k: 1.0}))
            self.drops(lambda p: p.update({k: True}))
            self.drops(lambda p: p.update({k: -1}))
        self.drops(lambda p: p.update(tools=[]))
        self.drops(lambda p: p.update(models={}))
        self.drops(lambda p: p.update(parse_ok=1))
        self.drops(lambda p: p.update(parse_version=2))
        self.drops(lambda p: p["tools"].update(Read="1"))
        self.drops(lambda p: p["models"][0].update(input_tokens=None))

    def test_over_cap(self):
        self.drops(lambda p: p.update(span_s=86401))
        self.drops(lambda p: p.update(prompts=100001))
        self.drops(lambda p: p.update(commits=10000001))
        self.drops(lambda p: p.update(subagent_tokens=10000000001))
        self.drops(lambda p: p["models"][0].update(output_tokens=10000000001))
        self.drops(lambda p: p["tools"].update(Read=100001))
        self.drops(lambda p: p.update(models=copy.deepcopy(p["models"]) * 6))
        self.drops(lambda p: p.update(tools={"T%s" % chr(97 + i % 26) * 1 + "x" * i: 1 for i in range(31)}))

    def test_bad_names_drop_the_event(self):
        for name in ("read", "Read_x", "R", "A" * 41, "../x", "mcp__a__b"):
            self.drops(lambda p: p["tools"].update({name: 1}))
        self.drops(lambda p: p["models"][0].update(model="arn:aws:bedrock:us-east-1:123456789012:x"))
        self.drops(lambda p: p["models"][0].update(model="claude-" + "a" * 61))
        self.drops(lambda p: p.update(permission_mode="whatever"))
        self.drops(lambda p: p.update(parse_error="boom"))

    def test_other_is_valid(self):
        p = self.good()
        p["tools"]["other"] = 3
        p["models"].append({"model": "other", "input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0,
                            "cache_creation_tokens": 0})
        self.assertTrue(common.validate_summary(p))

    def test_failed_parse_carries_no_counts(self):
        p = {k: v for k, v in self.good().items() if k in common.COMMON_PROPS}
        p.update(parse_version=1, parse_ok=False, parse_error="too_big")
        self.assertTrue(common.validate_summary(p))
        p["prompts"] = 1
        self.assertFalse(common.validate_summary(p))
        p.pop("prompts")
        p["parse_error"] = "none"
        self.assertFalse(common.validate_summary(p))

    def test_not_a_dict(self):
        for v in (None, [], "x", 5):
            self.assertFalse(common.validate_summary(v))


class Switches(Base):
    def setup_session(self):
        self.start()
        self.write([user(1, "one")])

    def test_env_switch_keeps_session_ended_only(self):
        self.setup_session()
        evs = self.end(USAGE_SUMMARY="0")
        self.assertEqual([e["event"] for e in evs], ["session_ended"])
        self.assertFalse(os.path.exists(os.path.join(self.sb.udir, "my-usage.jsonl")))
        self.assertEqual(self.summary_of(self.end())["prompts"], 1)  # the switch did not use up the window

    def test_config_switch(self):
        self.setup_session()
        with open(os.path.join(self.sb.udir, "config.json"), "w") as f:
            json.dump({"email": "canary.person@example.test", "session_summary": False}, f)
        self.assertEqual([e["event"] for e in self.end()], ["session_ended"])

    def test_session_start_does_not_write_cursor_when_off(self):
        self.sb.run("session_start_startup", USAGE_DRY_RUN="1", USAGE_SUMMARY="0")
        self.assertFalse(os.path.exists(os.path.join(self.sb.data, "cursors")))

    def test_tracking_off_turns_everything_off(self):
        self.setup_session()
        for over in ({"USAGE_TRACKING": "0"}, {"DO_NOT_TRACK": "1"}):
            self.assertEqual(self.end(**over), [])
        open(os.path.join(self.sb.udir, "off"), "w").close()
        self.assertEqual(self.end(), [])
        self.assertFalse(os.path.exists(os.path.join(self.sb.udir, "my-usage.jsonl")))

    def test_usagectl_status(self):
        r = self.sb.run_py([os.path.join(common.PLUGIN_ROOT, "scripts", "usagectl.py"), "status"])
        out = r.stdout.decode()
        self.assertIn("session summary: on", out)
        self.assertIn(os.path.join(self.sb.udir, "my-usage.jsonl"), out)
        r = self.sb.run_py([os.path.join(common.PLUGIN_ROOT, "scripts", "usagectl.py"), "status"], USAGE_SUMMARY="0")
        self.assertIn("session summary: off (USAGE_SUMMARY=0)", r.stdout.decode())


class LocalCopy(Base):
    def test_shape_mode_and_send_mode(self):
        self.start()
        self.write([user(1, "one"), asst(2, "m", [use("a", "Read")], u=usage(1, 2))])
        f = fixture("session_end")
        f["transcript_path"] = self.path
        self.sb.run("", stdin=json.dumps(f), USAGE_STABLE_MS="0")  # send mode (fake PostHog)
        local = os.path.join(self.sb.udir, "my-usage.jsonl")
        self.assertEqual(oct(os.stat(local).st_mode & 0o777), "0o600")
        with open(local) as fh:
            lines = [json.loads(l) for l in fh]
        self.assertEqual(len(lines), 1)
        self.assertEqual(set(lines[0]), {"event", "distinct_id", "timestamp", "properties"})
        self.assertEqual(lines[0]["event"], "session_summary")
        self.assertTrue(common.validate_summary(lines[0]["properties"]))
        sent = [b for b in self.sb.bodies() if b["event"] == "session_summary"]
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["properties"], lines[0]["properties"])
        self.assertEqual(sent[0]["distinct_id"], lines[0]["distinct_id"])
        self.assertEqual([b["event"] for b in self.sb.bodies()], ["session_ended", "session_summary"])

    def test_written_in_dry_run_too_and_rotates(self):
        self.start()
        self.write([user(1, "one")])
        self.end()
        local = os.path.join(self.sb.udir, "my-usage.jsonl")
        self.assertTrue(os.path.exists(local))
        old = summary.MAX_LOCAL_BYTES
        summary.MAX_LOCAL_BYTES = 10
        self.addCleanup(setattr, summary, "MAX_LOCAL_BYTES", old)
        job = {"session_id": SID, "transcript_path": self.path, "cwd": self.sb.proj, "reason": "other"}
        self.write([user(2, "two")], mode="a")
        summary.run_job({"job": job}, self.sb.env(USAGE_DRY_RUN="1", USAGE_STABLE_MS="0"))
        self.assertTrue(os.path.exists(local + ".1"))
        with open(local) as fh:
            self.assertEqual(len(fh.readlines()), 1)

    def test_cursor_holds_no_path(self):
        self.start()
        self.write([user(1, "one")])
        self.end()
        raw = self.sb.read(os.path.join("cursors", SID + ".json"))
        self.assertNotIn(self.proj, raw)
        self.assertNotIn("projects", raw)
        self.assertNotIn(".jsonl", raw)
        self.assertEqual(set(json.loads(raw)), {"run_start", "last_ts", "seen"})


class ParentPath(unittest.TestCase):
    def test_session_end_parent_has_no_git_and_reads_no_transcript(self):
        import builtins
        import track
        sb = Sandbox()
        self.addCleanup(sb.close)
        marker = os.path.join(sb.tmp, "transcript-never-read.jsonl")
        with open(marker, "w") as f:
            f.write("{}\n")
        hi = fixture("session_end")
        hi["transcript_path"] = marker
        hi["cwd"] = sb.proj
        env = sb.env(USAGE_SYNC=None)
        opened, handed, git_calls = [], [], []
        real_open, real_git = builtins.open, common._git
        real_resolve_tags, real_stdin = common.resolve_tags, sys.stdin

        def spy_open(file, *a, **k):
            opened.append(str(file))
            return real_open(file, *a, **k)

        common._git = lambda *a, **k: git_calls.append(a) or ""
        common.resolve_tags = lambda ctx: git_calls.append("resolve_tags") or ctx
        builtins.open = spy_open
        sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(hi).encode()))
        old_env = dict(os.environ)
        track._hand_off = lambda payload, sync: handed.append(payload)
        try:
            os.environ.clear()
            os.environ.update(env)
            track.main()
        finally:
            builtins.open = real_open
            common._git, common.resolve_tags, sys.stdin = real_git, real_resolve_tags, real_stdin
            os.environ.clear()
            os.environ.update(old_env)
        self.assertEqual(git_calls, [])
        self.assertNotIn(marker, opened)
        self.assertEqual(len(handed), 1)
        job = handed[0]["job"]
        self.assertEqual(set(job), {"session_id", "transcript_path", "cwd", "reason", "permission_mode",
                                    "agent_id", "agent_type"})
        self.assertEqual((job["session_id"], job["transcript_path"], job["permission_mode"]),
                         ("sess-0001", marker, "default"))

    def test_session_end_parent_is_fast(self):
        sb = Sandbox()
        self.addCleanup(sb.close)
        f = fixture("session_end")
        f["transcript_path"] = os.path.join(sb.home, ".claude", "projects", "p", "s.jsonl")
        rc, out, err, elapsed = sb.run("", stdin=json.dumps(f), USAGE_SYNC=None)
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertLess(elapsed, 1.0)
        self.assertTrue(sb.wait_for(lambda: [b for b in sb.bodies() if b["event"] == "session_ended"]))


class Standalone(unittest.TestCase):
    def test_summary_runs_from_copied_bin(self):
        import shutil
        from helpers import SCRIPTS
        sb = Sandbox()
        self.addCleanup(sb.close)
        b = os.path.join(sb.udir, "bin")
        os.makedirs(b)
        for f in os.listdir(SCRIPTS):
            if f.endswith(".py") or f == "hook.sh":
                shutil.copy(os.path.join(SCRIPTS, f), b)
        sb.hook = os.path.join(b, "hook.sh")
        proj = os.path.join(sb.home, ".claude", "projects", "p")
        os.makedirs(proj)
        path = os.path.join(proj, SID + ".jsonl")
        sb.run("session_start_startup", USAGE_DRY_RUN="1")
        with open(path, "w") as fh:
            fh.write(json.dumps(user(1, "hi")) + "\n")
        f = fixture("session_end")
        f["transcript_path"] = path
        sb.run("", stdin=json.dumps(f), USAGE_DRY_RUN="1", USAGE_STABLE_MS="0")
        ev = [e for e in sb.dry_events() if e["event"] == "session_summary"]
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]["properties"]["prompts"], 1)


if __name__ == "__main__":
    unittest.main()
