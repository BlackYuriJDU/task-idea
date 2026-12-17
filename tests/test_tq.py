"""Unit tests for tq's pure model + integration tests against a real
Taskwarrior binary (set TQ_TEST_TASK_BIN; skipped otherwise).

Run: python3 -m unittest discover -s tests -v
"""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
loader = importlib.machinery.SourceFileLoader("tq", os.path.join(ROOT, "tq"))
spec = importlib.util.spec_from_loader("tq", loader)
tq = importlib.util.module_from_spec(spec)
loader.exec_module(tq)

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


def mk(uuid, desc, kind="task", status="pending", parent=None, **kw):
    t = {"uuid": uuid, "description": desc, "kind": kind, "status": status,
         "entry": "20261201T000000Z"}
    if parent:
        t["parentuuid"] = parent
    t.update(kw)
    return t


class TestResolveSelector(unittest.TestCase):
    def test_exact_uuid_can_select_a_completed_task(self):
        done = mk("3b416ebb-1b1b-478a-b86a-02c34d266495", "Send invoice", status="completed")
        other = mk("other", done["uuid"])
        self.assertIs(tq.resolve_selector([other, done], done["uuid"]), done)

    def test_numeric_id_requires_a_pending_task(self):
        done = mk("old", "Previous task", id=7, status="completed")
        pending = mk("new", "Check invoice 7", id=9)
        tasks = [done, pending]
        self.assertIs(tq.resolve_selector(tasks, "9"), pending)
        with self.assertRaisesRegex(tq.TqError, "no pending task with id 7"):
            tq.resolve_selector(tasks, "7")

    def test_substring_only_matches_pending_tasks_ignoring_case(self):
        pending = mk("open", "Review Invoice")
        tasks = [mk("old", "Invoice", status="completed"),
                 mk("gone", "Invoice", status="deleted"), pending]
        self.assertIs(tq.resolve_selector(tasks, "iNVo"), pending)

    def test_ambiguous_substring_names_both_matches(self):
        tasks = [mk("a", "Buy tea", id=1), mk("b", "Buy coffee", id=2)]
        with self.assertRaisesRegex(tq.TqError, "ambiguous") as err:
            tq.resolve_selector(tasks, "buy")
        self.assertIn("1: Buy tea", str(err.exception))
        self.assertIn("2: Buy coffee", str(err.exception))

    def test_no_matching_description(self):
        with self.assertRaisesRegex(tq.TqError, "no pending task matches"):
            tq.resolve_selector([mk("a", "Buy tea")], "coffee")


class TestNextRule(unittest.TestCase):
    def test_blocked_and_parent_with_unfinished_children_excluded(self):
        tasks = [
            mk("i1", "idea", "idea"),
            mk("p1", "proj", "proj", parent="i1"),
            mk("a", "blocker", parent="p1", priority="L"),
            mk("b", "blocked", parent="p1", priority="H", depends=["a"]),
            mk("c", "parent task", parent="p1", priority="H"),
            mk("d", "child", parent="c", priority="M"),
        ]
        got = [t["uuid"] for t in tq.next_candidates(tasks, NOW)]
        # b blocked by a; c has unfinished child d; order by priority: d, a
        self.assertEqual(got, ["d", "a"])

    def test_wait_and_scheduled_future_excluded(self):
        tasks = [
            mk("a", "waiting", wait="20261220T000000Z"),
            mk("b", "scheduled future", scheduled="20261220T000000Z"),
            mk("c", "ready"),
        ]
        got = [t["uuid"] for t in tq.next_candidates(tasks, NOW)]
        self.assertEqual(got, ["c"])

    def test_priority_then_due_then_age(self):
        tasks = [
            mk("a", "low due soon", priority="L", due="20261218T000000Z"),
            mk("b", "high no due", priority="H"),
            mk("c", "high due later", priority="H", due="20261225T000000Z"),
        ]
        got = [t["uuid"] for t in tq.next_candidates(tasks, NOW)]
        self.assertEqual(got, ["c", "b", "a"])


class TestHierarchy(unittest.TestCase):
    def test_ancestry_chain(self):
        tasks = [mk("i", "idea", "idea"), mk("p", "proj", "proj", parent="i"),
                 mk("t", "task", parent="p")]
        chain = tq.ancestry(tasks[2], tq.index(tasks))
        self.assertEqual([c["uuid"] for c in chain], ["i", "p", "t"])

    def test_cycle_raises(self):
        tasks = [mk("a", "a", parent="b"), mk("b", "b", parent="a")]
        with self.assertRaises(tq.TqError):
            tq.ancestry(tasks[0], tq.index(tasks))

    def test_validate_parent(self):
        idea = mk("i", "idea", "idea")
        proj = mk("p", "proj", "proj")
        task = mk("t", "task")
        tq.validate_parent("proj", idea)
        tq.validate_parent("task", proj)
        tq.validate_parent("task", task)
        tq.validate_parent("idea", None)
        with self.assertRaises(tq.TqError):
            tq.validate_parent("idea", task)
        with self.assertRaises(tq.TqError):
            tq.validate_parent("proj", proj)

    def test_validate_parent_full_matrix(self):
        # Pins ALLOWED_PARENTS exactly (issue #5): every child kind x
        # every parent kind + root. Docs in ARCHITECTURE.md must match.
        parents = {k: mk(k, k, k) for k in ("idea", "proj", "task")}
        allowed = {
            "idea": {"idea", None},
            "proj": {"idea", None},
            "task": {"proj", "task", None},
        }
        for child, ok_parents in allowed.items():
            for parent_kind in ("idea", "proj", "task", None):
                parent = parents[parent_kind] if parent_kind else None
                with self.subTest(child=child, parent=parent_kind):
                    if parent_kind in ok_parents:
                        tq.validate_parent(child, parent)
                    else:
                        with self.assertRaises(tq.TqError):
                            tq.validate_parent(child, parent)


class TestHookStdin(unittest.TestCase):
    """The on-modify hook must never reject a modification: whatever
    arrives on stdin, it exits 0 and echoes a task line back. Needs no
    Taskwarrior; the hook is installed into a scratch hooks dir and
    run as a subprocess, as Taskwarrior would."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tq-hook-test-")
        self.hook = os.path.join(self.dir, "on-modify.tq-time-log")
        shutil.copy(os.path.join(ROOT, "hooks", "on-modify.tq-time-log"),
                    self.hook)
        os.chmod(self.hook, 0o755)
        self.log = os.path.join(self.dir, "time_log.jsonl")
        self.env = dict(os.environ, TQ_TIME_LOG=self.log)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_hook(self, stdin):
        return subprocess.run([sys.executable, self.hook], input=stdin,
                              capture_output=True, env=self.env)

    def assert_passed_through(self, stdin, echoed):
        r = self.run_hook(stdin)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, echoed)
        self.assertEqual(r.stderr, b"")
        self.assertFalse(os.path.exists(self.log))

    def test_malformed_first_line(self):
        self.assert_passed_through(b'not json\n{"uuid":"x"}\n',
                                   b'{"uuid":"x"}\n')

    def test_malformed_second_line(self):
        self.assert_passed_through(b'{"uuid":"x"}\n{"uuid": tru\n',
                                   b'{"uuid": tru\n')

    def test_invalid_utf8(self):
        self.assert_passed_through(b'{"uuid":"x"}\n{"description":"\xff"}\n',
                                   b'{"description":"\xff"}\n')

    def test_single_line(self):
        self.assert_passed_through(b'{"uuid":"x"}\n', b'{"uuid":"x"}\n')

    def test_empty_stdin(self):
        self.assert_passed_through(b"", b"")

    def test_valid_start_still_logged(self):
        old = {"uuid": "x", "description": "d", "status": "pending"}
        new = dict(old, start="20261217T120000Z")
        stdin = (json.dumps(old) + "\n" + json.dumps(new) + "\n").encode()
        r = self.run_hook(stdin)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), new)
        with open(self.log) as f:
            events = [json.loads(line) for line in f]
        self.assertEqual(events, [{"event": "start", "uuid": "x",
                                   "description": "d",
                                   "ts": "20261217T120000Z"}])


TASK_BIN = os.environ.get("TQ_TEST_TASK_BIN")


@unittest.skipUnless(TASK_BIN, "set TQ_TEST_TASK_BIN to a task binary")
class TestIntegration(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tq-test-")
        self.data = os.path.join(self.dir, "data")
        os.makedirs(os.path.join(self.data, "hooks"))
        theme = os.environ.get("TQ_TEST_THEME")
        if theme and os.path.exists(theme):
            shutil.copy(theme, os.path.join(self.dir, "default.theme"))
        self.rc = os.path.join(self.dir, "taskrc")
        with open(self.rc, "w") as f:
            f.write(f"data.location={self.data}\nconfirmation=off\nverbose=nothing\n")
            f.write(tq.UDA_BLOCK)
        self.log = os.path.join(self.dir, "time_log.jsonl")
        hook_src = os.path.join(ROOT, "hooks", "on-modify.tq-time-log")
        hook_dst = os.path.join(self.data, "hooks", "on-modify.tq-time-log")
        shutil.copy(hook_src, hook_dst)
        os.chmod(hook_dst, 0o755)
        self.env = dict(os.environ, TQ_TASK_BIN=TASK_BIN, TASKRC=self.rc,
                        TASKDATA=self.data, TQ_TIME_LOG=self.log)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def tq_run(self, *args):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tq")] + list(args),
                           capture_output=True, text=True, env=self.env,
                           cwd=self.dir)
        return r

    def test_full_flow(self):
        r = self.tq_run("add", "big", "idea", "--purpose", "why it matters")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("idea: big idea", r.stdout)

        r = self.tq_run("add", "p:", "the", "project", "--parent", "big idea")
        self.assertEqual(r.returncode, 0, r.stderr)

        r = self.tq_run("add", "t:", "first", "task", "--parent", "the project",
                        "priority:H")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.tq_run("add", "t:", "second", "task", "--parent", "the project")
        self.assertEqual(r.returncode, 0, r.stderr)

        r = self.tq_run("next")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("task: first task <- project: the project <- idea: big idea",
                      r.stdout)
        self.assertIn("purpose: why it matters", r.stdout)

        r = self.tq_run("start", "first task")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.tq_run("status")
        status = json.loads(r.stdout)
        self.assertEqual(len(status["active"]), 1)
        self.assertEqual(status["active"][0]["description"], "first task")
        self.assertEqual(status["counts"]["ideas"], 1)

        # Single-active: starting second stops first; hook logs both.
        r = self.tq_run("start", "second task")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("stopped: first task", r.stdout)
        status = json.loads(self.tq_run("status").stdout)
        self.assertEqual([a["description"] for a in status["active"]],
                         ["second task"])

        r = self.tq_run("done", "second task")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("next:", r.stdout)

        with open(self.log) as f:
            events = [json.loads(line) for line in f if line.strip()]
        kinds = [(e["event"], e["description"]) for e in events]
        self.assertIn(("start", "first task"), kinds)
        self.assertIn(("stop", "first task"), kinds)
        self.assertIn(("start", "second task"), kinds)
        done_stop = [e for e in events
                     if e["event"] == "stop" and e["description"] == "second task"]
        self.assertTrue(done_stop and done_stop[0]["reason"] == "done")

        r = self.tq_run("doctor")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("no hierarchy problems", r.stdout)

    def test_illegal_parent_rejected(self):
        self.tq_run("add", "t:", "lonely", "task")
        r = self.tq_run("add", "i:", "bad", "idea", "--parent", "lonely task")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot sit under", r.stderr)


if __name__ == "__main__":
    unittest.main()
