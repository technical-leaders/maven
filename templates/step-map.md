# Step map: your workflow

Workflow: ___
Engineer responsible: ___
Result the team needs: ___

Choose one write action first. Define a result you can verify for every step.
Use the smallest AI gear that helps; code and human decisions do not need an AI gear.

| Step | Responsible person / system | Smallest AI gear | Input → verifiable output | Limits / evidence |
| --- | --- | --- | --- | --- |
| 1. Read context | ___ | Code / no AI, or ___ | Sources: ___ → checked context: ___ | Read access: ___; field / arithmetic checks: ___ |
| 2. Propose actions | ___ | Chat / Assistant / Agent / Loop: ___ | Context: ___ → proposed action with source: ___ | Missing details to flag: ___; model evaluation: ___ |
| 3. Review and save approval | ___ | Human + code / no AI, or ___ | Proposal: ___ → exact approved fields: ___ | Trusted approval store: ___; reviewer access: ___; changes require: ___ |
| 4. Call the write tool | ___ | Code / no AI, or ___ | Approved request: ___ → saved result: ___ | Allowed mutation: ___; replay result: ___; retry limit / evidence: ___ |

## Choose the setup

- Why each selected gear is the smallest setup that works: ___
- Fixed rules handled by code: ___
- Consequential decisions owned by a person: ___
- If an Agent or Loop is needed, what judgment or recurring outcome requires it: ___

## Specify one action

Fill in [tool-contract.md](tool-contract.md) for the write action.

- The tool may: ___
- Approval covers: ___
- If ___ happens,
- the test must show ___.

## Before a launch decision

Evidence you have: ___
Evidence still missing: ___
Person responsible for the next check: ___

Check your real authentication, permissions, approval expiry/revocation,
concurrency, model output, and external API failure behavior. The lesson’s
local SQLite tests do not establish production readiness for your integration.
