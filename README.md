# Scope an AI Agent for Production

Map an invoice-exception workflow, choose the smallest AI gear for each step,
and run the local review-task boundary tests. Then scope your own pilot.

You need **Git and Python 3.10+**. No packages, API keys, or paid accounts.

## Clone and run

```sh
git clone https://github.com/technical-leaders/maven.git
cd maven
python3 task_boundary.py --demo
python3 -m unittest -v test_task_boundary.py
```

On Windows, use `py -3` instead of `python3`.

Look for **12 passing demo checks** and **14 passing unit tests**:

- Three approved invoice-review actions create three matching review tasks.
- A lost reply and retry return the saved task ID, with no extra task.
- Unapproved or changed requests are rejected without changing saved tasks.
- Classified transient failures stop after two attempts.

Each demo starts with a fresh temporary database. Task IDs and timestamps vary
between fresh runs. Within a run, retries and reopening the same store return
the saved IDs. The checks compare exact fields and IDs, not just task counts.

To save your run's evidence:

```sh
python3 task_boundary.py --demo --output evidence
```

This writes `evidence/events.json` and `evidence/report.md`. Generated evidence
is ignored by Git. The report includes the actual source SHA-256 and assertions.

## During the lesson

1. Keep this README open while we walk through the four workflow steps.
2. At the live demo, run the commands above. If setup gets in the way, follow
   the [recorded run and evidence](https://www.technical-leaders.com/maven-lesson/demo/index.html).
3. Read the [completed invoice-exception step map](examples/invoice-exception-step-map.md).
   Check each step’s output, owner, smallest AI gear, and evidence.
4. Open [templates/tool-contract.md](templates/tool-contract.md) in any text editor.
   For the 90-second exercise, copy these four prompts to the top of the file
   and answer only those for one write action from your pilot:

   - The tool may: ___
   - Approval covers: ___
   - If ___ happens,
   - the test must show ___.

   Leave the other fields for later. Review one condition/result pair with
   the group. You do not need to complete the full template during the lesson.

For the broader workflow, use [templates/step-map.md](templates/step-map.md).
You do not need to fork, commit, or push during the session. Edit the templates
in your local clone. Editing a template does not grant runtime approval.

## How the boundary works

`TaskBoundary.create_approved_task(request, operation_key)` checks a request
against an immutable, server-owned approval snapshot. The approved fields are
`action_id`, `title`, `owner`, `due_date`, and `board`. The agent cannot authorize
work by sending an `approved` flag.

The action ID identifies the business action. Keep the operation key stable
across retries. A task and its replay record commit in one SQLite transaction.
An action-level uniqueness constraint also prevents a second operation key from
creating the same action again. The lost-confirmation test throws after commit.
Only errors classified as transient are retried, up to the two-attempt limit.

The model proposes. A human approves. The service stores and enforces approval.
In this demo, fixed approval fixtures stand in for the real approval service.
Changing a stored approval silently should fail; a new request needs its own
valid approval. The templates describe the design, not an authorization input.

## What this proves

These tests cover a **local SQLite write boundary with fixed inputs**. The
fictional workflow routes invoice exceptions to review tasks. Human approval
covers creating those tasks only; it does not approve an invoice or a payment.
The invoice comparisons and proposed actions in the step map are illustrations.
Fixed arithmetic belongs in code; model interpretation needs its own evaluations.

There is no model call, invoice extraction or reconciliation, external task-board
API, invoice update, payment, or production deployment. No updates, deletes, or
messages are implemented.

The example does not implement authenticated approval, expiry or revocation,
model evaluations, real API rate limits, or production monitoring. One local
transaction cannot make a remote write atomic. A real integration needs the
provider's idempotency support or tested reconciliation for a write that
succeeds before its confirmation is recorded. It also needs API-specific error
classification, backoff, operational limits, and a recovery path.

## Lesson resources

- [Slides](https://www.technical-leaders.com/maven-lesson)
- [One-page workflow step map](https://www.technical-leaders.com/maven-lesson/step-map.html)
- [Recorded run and source snapshot](https://www.technical-leaders.com/maven-lesson/demo/index.html)

The slides and recorded fallback remain on the website. This repo is the
editable starter source. Attendees do not need Node, Sharp, or FFmpeg.
