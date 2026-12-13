# Tool contract: one write action

Workflow: ___
Action / tool name: ___
Engineer responsible: ___
Human reviewer: ___

## The job and its limits

- The model proposes: ___
- The tool may: ___
- The tool must never: ___
- Target system / board: ___
- Expected successful result: ___

## Approval

A person approves; the service stores and enforces the approval. The model must
not grant itself permission with an `approved` flag.

| Exact field | Value or rule |
| --- | --- |
| Stable action ID | ___ |
| Title / intended change | ___ |
| Owner | ___ |
| Exact due date | ___ |
| Target board / resource | ___ |
| Other fields this tool needs | ___ |

Approval is stored in: ___
The service verifies the reviewer / caller by: ___
If approved fields change: ___
Expiry / revocation policy: ___

## Request and saved state

Tool signature: ___
Operation key, stable across retries: ___
Duplicate protection for the action: ___
Saved task/result ID: ___

If the remote write succeeds but the reply is lost, we will: ___
Provider idempotency support or tested reconciliation: ___

## Failure test

**If this happens:** ___

**The test must show:** ___

**Evidence to retain:** ___

Example: if the reply is lost after creating an invoice-review task, retrying
the same request must return the saved task ID without creating another task.
Approval to create that review task does not authorize an invoice update or payment.

| Case to consider | Expected result for your tool |
| --- | --- |
| No approval or changed fields | ___ |
| Repeated request / lost reply | ___ |
| Concurrent requests for the same action | ___ |
| Transient failure continues | ___ |

Retryable errors: ___
Maximum attempts and backoff: ___
At the limit, stop / report / recover by: ___

Editing this file is a design exercise. It does not change the demo's trusted
approval records or grant permission to a real system.
