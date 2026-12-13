# Worked example: invoice-exception review

You are building an internal integration that flags invoice exceptions and
creates review tasks. A purchase order (PO) records what the team agreed to buy.
These invoices, amounts, assignments, and approvals are fictional teaching fixtures.

The model may help explain an exception and propose a review task. Deterministic
field checks and arithmetic belong in code. Missing records need clarification.
Creating a review task does **not** approve an invoice or authorize a payment.

## Fictional inputs

| Invoice | Invoice total | Matching PO total | Exception to review |
| --- | --- | --- | --- |
| INV-1042 | $2,750 | $2,500 | $250 mismatch |
| INV-1043 | $1,800 | No matching PO | Missing PO |
| INV-1044 | $1,200 | $1,000 | $200 mismatch |

The comparisons and proposed tasks are illustrations, not executed model output.
The Python demo starts with fixed human-approved task fields; it does not extract
invoice fields, look up POs, compute those differences, or test model reasoning.

## Four workflow steps

| Step | Responsible person / system | Smallest AI gear | Verifiable output | Boundary / evidence |
| --- | --- | --- | --- | --- |
| 1. Read context | Read tools + code | No AI needed for fixed reads and arithmetic | Invoice ID, source records, totals and missing-record flags | Approved read access; compare known fields and totals; flag missing PO |
| 2. Propose actions | Model | Assistant for supplied records; Agent only if dynamic work across tools requires judgment | Review-task proposal with source invoice and stated exception | Missing PO stays missing; no invented approval; evaluate proposals against labeled cases |
| 3. Review and save approval | Human reviewer + service | No AI approval authority | Exact approved task fields stored by the service | Reviewer approves creating the task only; fixed fixtures stand in for this service in the demo |
| 4. Call the write tool | Service | No AI needed for a fixed write contract | One saved review task per approved action | Exact fields, stable task ID on replay, rejected changes, bounded retries |

Chat can answer a question about the case; it need not become an Agent. A Loop
would mean maintaining a recurring outcome across runs, which is beyond this
single-action lesson. A scheduled fixed sequence can remain ordinary code.

## Approved review tasks

All three target board `invoice-review`. The human reviewer approves the exact
action ID, title, owner, date, and board below. This approval grants no authority
to change invoice status, move money, edit other tasks, delete, or send messages.

| Action ID | Title | Owner | Due date |
| --- | --- | --- | --- |
| `inv-1042-review` | Review INV-1042: $250 mismatch | `sam` | `2026-12-18` |
| `inv-1043-review` | Review INV-1043: missing PO | `priya` | `2026-12-21` |
| `inv-1044-review` | Review INV-1044: $200 mismatch | `alex` | `2026-12-18` |

A fourth proposed action, `inv-1045-review` / “Review INV-1045: missing receipt,”
has no saved approval. The tool must reject it. A proposed review task and an
invoice appearing in source records do not grant permission to write it.

## One tool contract

```python
create_approved_task(request, operation_key)
```

```json
{
  "action_id": "inv-1042-review",
  "title": "Review INV-1042: $250 mismatch",
  "owner": "sam",
  "due_date": "2026-12-18",
  "board": "invoice-review"
}
```

The service compares all request fields with trusted approval before writing
or returning a saved result. The stable operation key is
`create-task:v1:inv-1042-review`. The task and replay record commit together in
one SQLite transaction. A unique action constraint prevents another operation
key from creating the same approved action twice.

## What the tests show

| Failure condition | Expected result |
| --- | --- |
| Reply is lost after commit | Retry returns the saved task ID |
| Store is reopened and the approved list is repeated | Same three review tasks, matching fields and IDs; no extra tasks |
| Unapproved INV-1045 review action is submitted | Reject without retry or state change |
| Approved fields change while reusing a successful key | Reject before replay; saved tasks stay unchanged |
| A classified transient failure continues | Stop after two attempts and record the failure |

The demo computes 12 checks from its observed results. The unit suite has 14
tests, including concurrency and rollback. IDs and timestamps vary across fresh
runs; replay within a run must return that run’s saved IDs.

## Before using a real system

Replace the approval fixture with authenticated approval and define expiry,
revocation, caller access, model evaluations, monitoring, and recovery. Verify
the real provider’s idempotency support or test reconciliation for uncertain
remote writes. Local SQLite atomicity does not provide an exactly-once guarantee
for an external API. The demo makes no invoice-system or payment API calls.

Start your own version with [the step map](../templates/step-map.md) and
[the tool contract](../templates/tool-contract.md). Name the owner, smallest AI
gear, expected output, and evidence for each step before granting write access.
