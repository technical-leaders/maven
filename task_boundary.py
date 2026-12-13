#!/usr/bin/env python3
"""A local invoice-review task tool. No model call, payment or external API is used."""

from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import shlex
import sqlite3
import sys
import tempfile
from typing import Any, Callable, Mapping
from uuid import uuid4


@dataclass(frozen=True)
class ApprovedAction:
    action_id: str
    title: str
    owner: str
    due_date: str
    board: str = "invoice-review"


# Server-owned approval snapshots for creating review tasks, not approving or paying invoices.
# The agent may not approve these task fields for itself.
APPROVED_ACTIONS = (
    ApprovedAction("inv-1042-review", "Review INV-1042: $250 mismatch", "sam", "2026-12-18"),
    ApprovedAction("inv-1043-review", "Review INV-1043: missing PO", "priya", "2026-12-21"),
    ApprovedAction("inv-1044-review", "Review INV-1044: $200 mismatch", "alex", "2026-12-18"),
)
FIELDS = frozenset(ApprovedAction.__dataclass_fields__)


class BoundaryError(Exception):
    """A named tool failure."""


class ValidationError(BoundaryError):
    """Permanent: do not retry an unchanged invalid request."""


class NoApproval(ValidationError):
    pass


class ApprovalMismatch(ValidationError):
    pass


class IdempotencyConflict(ValidationError):
    pass


class TransientFailure(BoundaryError):
    """Explicitly classified as retryable; success may already have committed."""


class RetryLimitExceeded(BoundaryError):
    pass


def canonical(payload: Mapping[str, str]) -> str:
    return json.dumps(dict(payload), sort_keys=True, separators=(",", ":"))


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def append_event(log, event):
    log.append({"at_utc": now_utc(), **event})


def operation_key(action_id: str) -> str:
    """Keep this key stable across retries; do not derive it from a new attempt."""
    return f"create-task:v1:{action_id}"


class TaskBoundary:
    def __init__(self, db_path: str | Path, approvals=APPROVED_ACTIONS):
        self.db_path = str(db_path)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS approvals (
                    action_id TEXT PRIMARY KEY, payload TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS approvals_no_update
                    BEFORE UPDATE ON approvals BEGIN
                    SELECT RAISE(ABORT, 'approval snapshots are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS approvals_no_delete
                    BEFORE DELETE ON approvals BEGIN
                    SELECT RAISE(ABORT, 'approval snapshots are immutable'); END;
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    action_id TEXT NOT NULL UNIQUE REFERENCES approvals(action_id),
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS operations (
                    operation_key TEXT PRIMARY KEY,
                    action_id TEXT NOT NULL REFERENCES approvals(action_id),
                    task_id TEXT NOT NULL REFERENCES tasks(task_id),
                    payload_hash TEXT NOT NULL
                );
            """)
            for action in approvals:
                payload = canonical(asdict(action))
                db.execute("INSERT OR IGNORE INTO approvals VALUES (?, ?)",
                           (action.action_id, payload))
                saved = db.execute("SELECT payload FROM approvals WHERE action_id = ?",
                                   (action.action_id,)).fetchone()[0]
                if saved != payload:
                    raise ApprovalMismatch("Configured approval differs from its saved snapshot")

    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def create_approved_task(
        self,
        request: Mapping[str, str],
        operation_key: str,
        *,
        lose_confirmation_after_commit: bool = False,
    ) -> dict[str, str]:
        """Validate exact approval, atomically save task + replay record, then reply."""
        if set(request) != FIELDS or any(not isinstance(v, str) or not v.strip()
                                         for v in request.values()):
            raise ValidationError("Supply exactly action_id, title, owner, due_date and board")
        if not isinstance(operation_key, str) or not operation_key.strip():
            raise ValidationError("A stable operation key is required")
        try:
            date.fromisoformat(request["due_date"])
        except ValueError as exc:
            raise ValidationError("due_date must be an ISO calendar date") from exc
        payload = canonical(request)
        fingerprint = hashlib.sha256(payload.encode()).hexdigest()
        action_id = request["action_id"]
        db = self._connect()
        try:
            # The approval check, task write and replay record share one local transaction.
            db.execute("BEGIN IMMEDIATE")
            approval = db.execute("SELECT payload FROM approvals WHERE action_id = ?",
                                  (action_id,)).fetchone()
            if approval is None:
                raise NoApproval("No human-approved snapshot for this action")
            if payload != approval["payload"]:
                raise ApprovalMismatch("Request differs from the exact approved task")

            # Approval is checked before replay, so a changed request cannot reuse success.
            previous = db.execute("SELECT * FROM operations WHERE operation_key = ?",
                                  (operation_key,)).fetchone()
            if previous:
                if previous["action_id"] != action_id or previous["payload_hash"] != fingerprint:
                    raise IdempotencyConflict("Operation key was used for another request")
                task_id, outcome = previous["task_id"], "replayed"
            else:
                existing = db.execute("SELECT task_id FROM tasks WHERE action_id = ?",
                                      (action_id,)).fetchone()
                task_id = existing["task_id"] if existing else str(uuid4())
                outcome = "deduplicated_action" if existing else "created"
                if existing is None:
                    db.execute("INSERT INTO tasks VALUES (?, ?, ?)",
                               (task_id, action_id, payload))
                db.execute("INSERT INTO operations VALUES (?, ?, ?, ?)",
                           (operation_key, action_id, task_id, fingerprint))
            db.execute("COMMIT")
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

        # Deliberate failure AFTER commit models a lost reply, not a failed write.
        if lose_confirmation_after_commit:
            raise TransientFailure("Confirmation lost after the local write committed")
        return {**dict(request), "task_id": task_id, "outcome": outcome}

    def list_tasks(self) -> list[dict[str, str]]:
        with closing(self._connect()) as db:
            return [{**json.loads(row["payload"]), "task_id": row["task_id"]}
                    for row in db.execute("SELECT * FROM tasks ORDER BY action_id")]


def retry_transient(
    call: Callable[[], dict[str, str]],
    *,
    max_attempts: int = 2,
    events: list[dict[str, Any]] | None = None,
) -> dict[str, str]:
    """Only classified transient failures retry. The request/key stay in the closure."""
    if max_attempts < 1:
        raise ValidationError("max_attempts must be at least one")
    log = events if events is not None else []
    for attempt in range(1, max_attempts + 1):
        append_event(log, {"event": "attempt", "attempt": attempt})
        try:
            result = call()
        except TransientFailure as exc:
            append_event(log, {"event": "transient_failure", "attempt": attempt, "message": str(exc)})
            if attempt == max_attempts:
                append_event(log, {"event": "stopped_at_cap", "attempts": attempt})
                raise RetryLimitExceeded(f"Stopped after {attempt} attempts") from exc
        except ValidationError as exc:
            append_event(log, {"event": "rejected_without_retry", "attempt": attempt,
                        "error": type(exc).__name__, "message": str(exc)})
            raise
        else:
            append_event(log, {"event": "returned", "attempt": attempt,
                        "task_id": result["task_id"], "outcome": result["outcome"]})
            return result
    raise AssertionError("Unreachable retry state")


def run_demo() -> dict[str, Any]:
    """Execute real local calls and derive every reported check from their results."""
    evidence: dict[str, Any] = {
        "scope": "Local SQLite invoice-review task boundary with fixed approved fixtures; no model, invoice update, payment or external API",
        "generated_at_utc": now_utc(),
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "command": shlex.join([Path(sys.executable).name, *sys.argv]),
        "approved_actions": [asdict(a) for a in APPROVED_ACTIONS],
        "stages": [], "checks": [],
    }

    def check(name, actual, expected):
        passed = actual == expected
        evidence["checks"].append({"name": name, "at_utc": now_utc(), "actual": actual,
                                   "expected": expected, "passed": passed})
        if not passed:
            raise AssertionError(name)

    with tempfile.TemporaryDirectory(prefix="maven-task-boundary-") as tmp:
        path = Path(tmp) / "tasks.sqlite3"
        store = TaskBoundary(path)
        first_ids = {}
        stage = {"started_at_utc": now_utc(), "name": "Create approved tasks; lose one reply after commit", "events": []}
        evidence["stages"].append(stage)
        lose_reply = True

        def create_first():
            nonlocal lose_reply
            lose_now, lose_reply = lose_reply, False
            first = APPROVED_ACTIONS[0]
            return store.create_approved_task(asdict(first), operation_key(first.action_id),
                                             lose_confirmation_after_commit=lose_now)

        result = retry_transient(create_first, events=stage["events"])
        first_ids[result["action_id"]] = result["task_id"]
        check("lost reply retries to the saved task", result["outcome"], "replayed")
        for action in APPROVED_ACTIONS[1:]:
            result = retry_transient(lambda a=action: store.create_approved_task(
                asdict(a), operation_key(a.action_id)), events=stage["events"])
            first_ids[result["action_id"]] = result["task_id"]
        stage["tasks"] = store.list_tasks()
        expected = sorted([asdict(a) for a in APPROVED_ACTIONS], key=lambda a: a["action_id"])
        check("three exact approved tasks", [{k: t[k] for k in FIELDS}
                                             for t in stage["tasks"]], expected)

        store = TaskBoundary(path)  # Reopen: persistence, not an in-memory cache.
        stage = {"started_at_utc": now_utc(), "name": "Reopen store and process the approved list again", "events": []}
        evidence["stages"].append(stage)
        for action in APPROVED_ACTIONS:
            result = retry_transient(lambda a=action: store.create_approved_task(
                asdict(a), operation_key(a.action_id)), events=stage["events"])
            check(f"same task ID: {action.action_id}", result["task_id"], first_ids[action.action_id])
        stage["tasks"] = store.list_tasks()
        baseline = stage["tasks"]
        check("repeat list adds no tasks", len(baseline), 3)

        for name, request, key, error_type in [
            ("Reject an unapproved invoice-review action",
             asdict(ApprovedAction("inv-1045-review", "Review INV-1045: missing receipt", "alex", "2026-12-18")),
             operation_key("inv-1045-review"), NoApproval),
            ("Reject changed fields even with a successful operation key",
             {**asdict(APPROVED_ACTIONS[0]), "owner": "alex"},
             operation_key(APPROVED_ACTIONS[0].action_id), ApprovalMismatch),
        ]:
            stage = {"started_at_utc": now_utc(), "name": name, "events": []}
            evidence["stages"].append(stage)
            try:
                retry_transient(lambda: store.create_approved_task(request, key), events=stage["events"])
            except error_type as exc:
                stage["rejection"] = type(exc).__name__
            else:
                raise AssertionError("The boundary accepted a disallowed request")
            stage["tasks"] = store.list_tasks()
            check(name + ": state unchanged", stage["tasks"], baseline)
            attempts = sum(e["event"] == "attempt" for e in stage["events"])
            check(name + ": no retry", attempts, 1)

        stage = {"started_at_utc": now_utc(), "name": "Stop a classified transient failure at the attempt cap", "events": []}
        evidence["stages"].append(stage)
        def unavailable():
            raise TransientFailure("Simulated temporary unavailability before a write")
        try:
            retry_transient(unavailable, max_attempts=2, events=stage["events"])
        except RetryLimitExceeded as exc:
            stage["rejection"] = str(exc)
        check("retry cap is two attempts", sum(e["event"] == "attempt" for e in stage["events"]), 2)
        check("retry cap adds no tasks", store.list_tasks(), baseline)
        evidence["final_tasks"] = store.list_tasks()
    evidence["passed"] = all(c["passed"] for c in evidence["checks"])
    return evidence


def render_report(evidence: dict[str, Any]) -> str:
    lines = ["# Invoice-review task boundary: actual local run", "", evidence["scope"], "",
             f"Command: `{evidence['command']}`", f"Source SHA-256: `{evidence['source_sha256']}`", ""]
    for i, stage in enumerate(evidence["stages"], 1):
        lines += [f"## {i}. {stage['name']}"]
        for event in stage["events"]:
            lines.append("- " + json.dumps(event, sort_keys=True))
        if "tasks" in stage:
            lines.append(f"- Saved tasks: {len(stage['tasks'])}")
        lines.append("")
    lines += ["## Computed checks"]
    lines += [f"- {'PASS' if c['passed'] else 'FAIL'}: {c['name']}" for c in evidence["checks"]]
    lines += ["", "These checks verify only this local SQLite boundary. They do not establish safety for an external API, a live agent, or production deployment.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="execute the local fixture demo")
    parser.add_argument("--output", type=Path, help="write events.json and report.md into this directory")
    args = parser.parse_args()
    if not args.demo:
        parser.error("Use --demo, or run python3 -m unittest -v test_task_boundary.py")
    evidence = run_demo()
    encoded = json.dumps(evidence, indent=2, sort_keys=True) + "\n"
    report = render_report(evidence)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "events.json").write_text(encoded, encoding="utf-8")
        (args.output / "report.md").write_text(report, encoding="utf-8")
        print(report)
        print(f"Evidence files: {args.output / 'events.json'} and {args.output / 'report.md'}")
    else:
        print(report)
        print(encoded, end="")


if __name__ == "__main__":
    main()
