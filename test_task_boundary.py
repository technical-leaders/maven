from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, replace
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from task_boundary import (
    APPROVED_ACTIONS, ApprovalMismatch, IdempotencyConflict, NoApproval,
    RetryLimitExceeded, TaskBoundary, TransientFailure, ValidationError,
    operation_key, retry_transient, run_demo,
)


class TaskBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "tasks.sqlite3"
        self.store = TaskBoundary(self.path)
        self.action = APPROVED_ACTIONS[0]
        self.request = asdict(self.action)
        self.key = operation_key(self.action.action_id)

    def test_lost_confirmation_replays_the_committed_task_id(self):
        with self.assertRaises(TransientFailure):
            self.store.create_approved_task(self.request, self.key,
                                           lose_confirmation_after_commit=True)
        saved = self.store.list_tasks()
        self.assertEqual(len(saved), 1)
        result = self.store.create_approved_task(self.request, self.key)
        self.assertEqual(result["task_id"], saved[0]["task_id"])
        self.assertEqual(result["outcome"], "replayed")
        self.assertEqual(self.store.list_tasks(), saved)

    def test_three_exact_tasks_survive_reopen_and_repeated_list(self):
        first = {}
        for action in APPROVED_ACTIONS:
            result = self.store.create_approved_task(asdict(action), operation_key(action.action_id))
            first[action.action_id] = result["task_id"]
        reopened = TaskBoundary(self.path)
        for action in APPROVED_ACTIONS:
            result = reopened.create_approved_task(asdict(action), operation_key(action.action_id))
            self.assertEqual(result["task_id"], first[action.action_id])
        actual = reopened.list_tasks()
        self.assertEqual(len(actual), 3)
        for task in actual:
            approved = next(a for a in APPROVED_ACTIONS if a.action_id == task["action_id"])
            self.assertEqual({k: task[k] for k in asdict(approved)}, asdict(approved))

    def test_unapproved_action_cannot_create_any_task(self):
        request = {**self.request, "action_id": "inv-1045-review",
                   "title": "Review INV-1045: missing receipt", "owner": "alex"}
        with self.assertRaises(NoApproval):
            self.store.create_approved_task(request, "new-key")
        self.assertEqual(self.store.list_tasks(), [])

    def test_changed_approved_fields_rejected_before_replay(self):
        self.store.create_approved_task(self.request, self.key)
        before = self.store.list_tasks()
        for field, changed in [("title", "Approve INV-1042 for payment"), ("owner", "alex"),
                               ("due_date", "2027-01-01"), ("board", "another-board")]:
            with self.subTest(field=field), self.assertRaises(ApprovalMismatch):
                self.store.create_approved_task({**self.request, field: changed}, self.key)
        self.assertEqual(self.store.list_tasks(), before)

    def test_operation_key_cannot_be_reused_for_another_approved_action(self):
        self.store.create_approved_task(self.request, self.key)
        with self.assertRaises(IdempotencyConflict):
            self.store.create_approved_task(asdict(APPROVED_ACTIONS[1]), self.key)
        self.assertEqual(len(self.store.list_tasks()), 1)

    def test_replay_record_failure_rolls_back_the_task_insert(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TRIGGER fail_replay_record BEFORE INSERT ON operations BEGIN
                SELECT RAISE(ABORT, 'injected replay record failure'); END;
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.create_approved_task(self.request, self.key)
        self.assertEqual(self.store.list_tasks(), [])
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM operations").fetchone()[0], 0)
            db.execute("DROP TRIGGER fail_replay_record")
        result = self.store.create_approved_task(self.request, self.key)
        self.assertEqual(result["outcome"], "created")

    def test_different_operation_keys_cannot_duplicate_one_action(self):
        first = self.store.create_approved_task(self.request, self.key)
        second = self.store.create_approved_task(self.request, "different-operation-key")
        self.assertEqual(first["task_id"], second["task_id"])
        self.assertEqual(second["outcome"], "deduplicated_action")
        self.assertEqual(len(self.store.list_tasks()), 1)

    def test_concurrent_same_action_and_key_create_once(self):
        self._concurrent_create([self.key] * 8)

    def test_concurrent_different_keys_still_create_one_action(self):
        self._concurrent_create([f"attempt-key-{i}" for i in range(8)])

    def _concurrent_create(self, keys):
        start = threading.Barrier(len(keys))
        def create(key):
            start.wait(timeout=5)
            return self.store.create_approved_task(self.request, key)
        with ThreadPoolExecutor(max_workers=len(keys)) as workers:
            results = list(workers.map(create, keys))
        self.assertEqual(len({r["task_id"] for r in results}), 1)
        self.assertEqual(sum(r["outcome"] == "created" for r in results), 1)
        self.assertEqual(len(self.store.list_tasks()), 1)

    def test_transient_retry_stops_at_cap(self):
        calls = []
        def unavailable():
            calls.append(1)
            raise TransientFailure("not available")
        with self.assertRaises(RetryLimitExceeded):
            retry_transient(unavailable, max_attempts=3)
        self.assertEqual(len(calls), 3)

    def test_permanent_validation_failure_is_not_retried(self):
        events = []
        with self.assertRaises(ValidationError):
            retry_transient(lambda: self.store.create_approved_task(
                {**self.request, "due_date": "guess-next-week"}, self.key),
                max_attempts=5, events=events)
        self.assertEqual(sum(e["event"] == "attempt" for e in events), 1)
        self.assertEqual(self.store.list_tasks(), [])

    def test_agent_cannot_add_its_own_approval_field(self):
        with self.assertRaises(ValidationError):
            self.store.create_approved_task({**self.request, "approved": "true"}, self.key)
        self.assertEqual(self.store.list_tasks(), [])

    def test_approval_snapshot_cannot_silently_change_on_reopen(self):
        changed = (replace(self.action, owner="alex"), *APPROVED_ACTIONS[1:])
        with self.assertRaises(ApprovalMismatch):
            TaskBoundary(self.path, approvals=changed)
        with closing(sqlite3.connect(self.path)) as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("UPDATE approvals SET payload = '{}' WHERE action_id = ?",
                       (self.action.action_id,))

    def test_demo_checks_are_computed_from_a_real_run(self):
        evidence = run_demo()
        self.assertTrue(evidence["passed"])
        self.assertTrue(all(c["actual"] == c["expected"] for c in evidence["checks"]))
        self.assertEqual(len(evidence["final_tasks"]), 3)
        self.assertEqual(len(evidence["source_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
