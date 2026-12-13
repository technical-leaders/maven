# Worked example: meeting follow-up for a team

This is the fictional December 15, 2026 meeting used in the lesson. Its task
extraction is an illustration. The Python demo tests fixed approved inputs,
not extraction by a model.

## Four workflow steps

| Step | Who acts | Example | Boundary |
| --- | --- | --- | --- |
| 1. Read context | Read tools | Meeting notes and approved project records | Only the required read access |
| 2. Propose actions | Model | Propose the three tasks below; flag missing owners and dates | A proposal is not approval |
| 3. Review and save approval | Human + service | Meeting owner approves exact task fields; service stores the snapshot | In the demo, fixed fixtures stand in for this approval service |
| 4. Call the write tool | Service | Validate, deduplicate, create, and record the task | Exact approved action only; no updates, deletes, or messages |

## Approved tasks

All three target board `team-project`.

| Action ID | Title | Owner | Due date |
| --- | --- | --- | --- |
| `meeting-1215-01` | Draft project plan | `sam` | `2026-12-18` |
| `meeting-1215-02` | Update FAQ | `priya` | `2026-12-21` |
| `meeting-1215-03` | Review launch checklist | `alex` | `2026-12-18` |

The note “We should update the onboarding guide” has no agreed owner or date.
Action `meeting-1215-04` has no approval and must be rejected.

## One tool contract

```python
create_approved_task(request, operation_key)
```

```json
{
  "action_id": "meeting-1215-01",
  "title": "Draft project plan",
  "owner": "sam",
  "due_date": "2026-12-18",
  "board": "team-project"
}
```

The service compares all request fields with trusted approval before writing
or returning a saved result. The stable operation key is
`create-task:v1:meeting-1215-01`. The task and replay record commit together in
one SQLite transaction. A unique action constraint prevents another operation
key from creating the same approved action twice.

## What the tests show

| Failure condition | Expected result |
| --- | --- |
| Reply is lost after commit | Retry returns the saved task ID |
| Store is reopened and the approved list is repeated | Same three tasks, matching fields and IDs; no extra tasks |
| Unapproved onboarding action is submitted | Reject without retry or state change |
| Approved fields change while reusing a successful key | Reject before replay; saved tasks stay unchanged |
| A classified transient failure continues | Stop after two attempts and record the failure |

The demo computes 12 checks from its observed results. The unit suite has 14
tests, including concurrency and rollback. IDs and timestamps vary across fresh
runs; replay within a run must return that run's saved IDs.

## Before using a real task board

Replace the approval fixture with authenticated approval and define expiry,
revocation, caller access, model evaluations, monitoring, and recovery. Verify
the real provider's idempotency support or test reconciliation for uncertain
remote writes. Local SQLite atomicity does not provide an exactly-once guarantee
for an external API.

Start your own version with [the step map](../templates/step-map.md) and
[the tool contract](../templates/tool-contract.md).
