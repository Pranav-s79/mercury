# Stop at any time, change the spec at any time, sign off on one page

Status: kept. Tested by script (`tests/test_life.py`, `tests/test_orchestrate.py`) and with real agents on the block from [trial.md](trial.md).

## What it does

| Need | How |
| --- | --- |
| Pause and carry on, today or next week | `make stop` or `make stop NOW=1`, then `make go`. Ctrl-C, a closed terminal, a killed command and a power cut end the same way: nothing keeps running, half-done work stays, the next agent is told to check it |
| The customer sends a new spec | `make change SPEC=` or `WHY=`, also during a job. It is logged, the contract is updated, a person signs only the difference |
| Redo no more than needed | a stage is due only if what it was based on changed. A new limit reruns the checks; a new input also redoes the RTL and the tests, and those agents get the difference plus their earlier work |
| Know what you are deciding | `make review`: the difference, every unclear spot in the spec, the limits and which are still starter values |
| Prove it is done | `make report`: every requirement with the test that checks it, every gate, who accepted what, and why a skipped check was fine |
| Agents learn, but not falsehoods | new lessons wait in `make lessons` until a person keeps them |

## Where the expectations come from

- A requirement change must be traceable through design, re-verification and results: [DO-254 guide](https://www.jamasoftware.com/requirements-management-guide/aerospace-and-defense/do-254/).
- Baselines, and a change takes the same approval path as the original: [aerospace requirements](https://www.jamasoftware.com/requirements-management-guide/aerospace-and-defense/aerospace-requirements-management/).
- Every requirement traced to a test: [traceability](https://resources.altium.com/p/do-254-and-do-178c-traceability-requirements-defense-electronics).
- Stages with a checklist, tests mapped to features, waivers reviewed by a person: [OpenTitan checklist](https://opensecura.googlesource.com/3p/lowrisc/opentitan/+/42765f88a7ba6ae6b7578906e098c40baed26ea8/doc/project/checklist.md).

Read as search summaries. This borrows habits from those rules; it does not make a block certified to any of them.

## The real-agent run

The finished decoder got a new customer spec: an index input that sets the position to 0. The session stood in for the owner (`trial-stand-in`).

| Stage | Agent | Tokens | Outcome |
| --- | --- | --- | --- |
| Contract | 1 | 72,697 | 4 new requirements, the other ids kept; found 3 gaps in the spec, among them "what if the index is already high at reset" |
| Architecture | none | 0 | still valid; kept by the person with a reason |
| RTL | 2 (cheaper model) | not known | stopped on purpose halfway |
| RTL, resumed | 3 (cheaper model) | 65,407 | checked the half-done work, found it complete, finished in 4 tool calls; 12 lines added, 2 removed |
| Tests | 4 | 95,293 | 5 new tests, formal extended, gate passed first time |
| Synthesis | none | 0 | 115 and 173 cells, limit 1200 |
| Docs | 5 (cheapest model) | 84,395 | every number in it matches the runs |
| **Total** | 5 agents | **317,792** without the stopped one | building the block the first time took 497,842 |

- 14 of 14 requirements have a test, 20 of 20 real mutants killed, 7 of 7 formal jobs passed.
- Nine index bugs planted afterwards, unknown to every agent: all nine caught.
- One small block, one change: not an average.

## What it broke, all fixed

| Found | Fix |
| --- | --- |
| The test writer's old tests stayed readable for the RTL author as compiled Python files, and both sides could read the other's last good copy in `runs/best/` | both are hidden too |
| Moved line numbers made every unchanged requirement look changed at signing | left out of the difference |
| Git on Windows rewrites line endings, which voided signatures | line endings do not count |
| A job killed from outside used up a round, and the next agent was not shown the difference | it is not a round; the difference is shown until the job is finished |
| The self-test's fake power cut also killed a real job running in another project | it only touches its own |
| Formal read the RTL files by name, so a shared package could come after the file that needs it | packages first |
| A test looked up the newest run by clock time, which can jump in WSL (likely cause of one failure under load, not proven) | it follows the run log |
| Commands on `/mnt/c` took 1 to 1.5 s, once over a minute when Windows was busy | setup advises WSL's own disk, where the same command took 0.05 s |

## Limits
- With an open AI session as the worker, the tool cannot stop that session's sub-agent; the session has to.
- An edit by hand while an agent runs is undone when it ends (a `git pull` is not). A copy is kept in `runs/<id>/reverted/`.
- A parent block is checked with its children's real RTL (`tests/test_tree.py`, no agents yet), but not through physical design.
- No code coverage and no clock-crossing check.
