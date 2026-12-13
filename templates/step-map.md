# Step map: your workflow

Workflow: ___
Engineer responsible: ___
Result the team needs: ___

Choose one write action first. Use the smallest setup that does the job.

| Step | Who acts | Inputs and output | Limits / evidence |
| --- | --- | --- | --- |
| 1. Read context | Read tools | Sources: ___; context supplied: ___ | Read access: ___; missing or untrusted input: ___ |
| 2. Propose actions | Model | Judgment needed: ___; proposed action: ___ | Missing details to flag: ___; extraction eval: ___ |
| 3. Review and save approval | Human + service | Reviewer: ___; exact approved fields: ___ | Where trusted approval is stored: ___; changes require: ___ |
| 4. Call the write tool | Service | Tool: ___; allowed mutation: ___; saved result: ___ | Replay behavior: ___; retry limit: ___; failure evidence: ___ |

## Choose the setup

- Chat, Assistant, Agent, or Loop: ___
- Why this is the smallest setup that works: ___
- Fixed rules handled by code: ___

## Specify one action

Fill in [tool-contract.md](tool-contract.md) for the write action.

- The tool may: ___
- Approval covers: ___
- If ___ happens, the test must show ___

## Before a launch decision

Evidence you have: ___
Evidence still missing: ___
Person responsible for the next check: ___

Check your real authentication, permissions, approval expiry/revocation,
concurrency, model output, and external API failure behavior. The lesson's
local SQLite tests do not establish production readiness for your integration.
