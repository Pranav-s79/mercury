# First real block: a quadrature decoder, in a repo outside this folder

Status: finished through synthesis and docs on Dec 21. PD was left out because Docker was off.

An open AI session ran it with `WORKER=session`: every job went to a fresh sub-agent that got only the prompt file. The spec was written for
this test. The session stood in for the owner; its approvals are recorded as `trial-stand-in`, not under a person's name.

## Result

| Stage | Agent | Tokens | Outcome |
| --- | --- | --- | --- |
| Spec | 1 | 60,546 | contract, reference model, 10 unclear lines of the spec listed with the reading chosen |
| Architecture | 2 | 62,415 | two options compared; estimated 90 and 130 cells, synthesis gave 100 and 165 |
| RTL | 3 (cheaper model) | 61,790 | right first time |
| Tests | 4 | 79,989 | 10 tests and a formal checker, but the gate failed on two faults of this tool |
| Triage | 5 (cheapest model) | 67,508 | right agent, wrong reason |
| Tests, round 2 | 6 | 95,774 | gate passed |
| Synthesis | none | 0 | passed |
| Docs | 7 (cheapest model) | 69,820 | cell counts right; one percentage slightly off (said 10 to 25%, it is 11 to 27%) and it cites the gate run before the last |
| **Total** | 7 agents | **497,842** | the tool itself shows 371,062, because two jobs were handed in without `TOKENS=` |

- Final gate: 16 of 16 real mutants killed, 7 of 7 formal jobs passed, including a full proof at both sizes.
- Seven bugs planted afterwards, unknown to every agent: all seven caught, though the tests' author never saw the design.
- The job prompts were 1,000 to 2,500 tokens. Most of each total is the host session's own start-up text, which this tool does not control
  in session mode. One block, one run: these are not averages.

## What it broke, all fixed

| Found | Fix |
| --- | --- |
| Formal had never run through `make`: sby picked up our Python and crashed | sby runs with the system's |
| A killed formal run was reported as a pass | any unfinished run is an error; a hung solver is stopped after 30 minutes |
| The 95% mutation bar could not be met: 4 of 20 mutants behave exactly like the original | survivors are checked by formal proof and left out if identical. On this block it was right on all 20 |
| A real contract filled the prompt's memory summary and pushed open issues out | issues first; the contract is read from its file |
| A decision record longer than the search limit could never be found | long entries are cut, with a pointer |
| Anyone could sign, even with an owner set, and an empty contract could be signed | owner check, and refused until the contract exists |
| `next` told people to run a file that is not in their repo | `make sign` |
| Accepted readings of the spec stayed open for ever | signing closes them |
| A design port called `error` made the digest count false errors | matches real error lines only |
| Agents had to hunt for the failing run | the prompt names the failed check and its log |

## Still open
- **A wrong lesson sticks.** Triage wrote a false one into `memory/triage.md`, which every later run would have read. The owner caught it by reading. Idea: new lessons wait until the owner accepts them.
- The cheapest model is weak at triage. Its instructions are tighter now, not retried.
- The RTL author's decision entry tells the test writer how the design is built, though not its code.
- In session mode the token count depends on someone passing `TOKENS=`, so a budget can be undercounted.
- `metrics.json` is typed by the agent; the gate should write it.
- One small block. No integration, no PD, and no second person yet.
