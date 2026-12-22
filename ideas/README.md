# Ideas

One place for making this tool better. The loop for each idea:

1. Write it in the table: what it changes and what would prove it.
2. Build the smallest version on a branch `idea/<name>`.
3. Test it with no model calls, edge cases included. A test that stays goes in `tests/`.
4. Keep, change or drop it, and say why in `ideas/<name>.md`, with the numbers. Scripts and raw output of a finished idea are deleted; git keeps them. Dropped ideas stay listed so nobody retries them.

## Tried

| Idea | Verdict | Folder |
| --- | --- | --- |
| Start agents with only the tools they need | kept: startup 58% smaller | [context](context.md) |
| Replace a full agent with a fresh one mid-job | dropped: costs about as much as it saves | [context](context.md) |
| Searchable project memory | kept: 57 of 60 answers, was 43 | [membank](membank.md) |
| Walk the memory as a graph | dropped: no better than search | [membank](membank.md) |
| Shorter output when a tool passes | kept: small win | [gates](gates.md) |
| Fix gates for designs with several files; run mutants in parallel | kept | [gates](gates.md) |
| Check the agent's work by script, not by its word | kept | [dispatcher](dispatcher.md) |
| One command that hands out the work and stops where the owner wants | kept: ran one real block | [orchestrator](orchestrator.md) |
| Move a job to a stronger worker when it is too big or keeps filling up | kept, needs real runs | [routing](routing.md) |
| Separate agents for RTL and tests, neither seeing the other's files | kept: caught 7 of 7 planted bugs | [two-agents](two-agents.md) |
| Use the tool from any repo, with your open AI session doing the work | kept: one real block done that way | [trial](trial.md) |
| Prove that a surviving mutant is identical, instead of asking for a waiver | kept: right on 20 of 20 | [trial](trial.md) |
| Stop at any moment and carry on later | kept: survives a kill, a closed terminal and a power cut | [change-and-resume](change-and-resume.md) |
| Take a new spec in the middle of a run and redo only what it touches | kept | [change-and-resume](change-and-resume.md) |
| Hold an agent's new lesson until a person accepts it | kept: a false one no longer reaches a prompt | [change-and-resume](change-and-resume.md) |
| Check a parent block with its children's real RTL | kept: a swapped wire is caught, by script test only | [change-and-resume](change-and-resume.md) |
| Metrics, ports and the sign-off page checked or written by script | kept | [change-and-resume](change-and-resume.md) |

## Next, by process

| Process | Idea | What would prove it | Edge cases |
| --- | --- | --- | --- |
| Team use | Install it as a package in other repos, for several people at once (plan in `team-package/`) | two people finish two connected blocks without clashing | same id twice, same block claimed twice, contract changed halfway |
| Architecture | Fill in the size estimate from a quick synthesis of similar past blocks | estimate within 30% of real cells | no similar block yet |
| RTL | Give the next run the failing test's digest up front (the log's name is there now) | fewer calls before the first fix | failure is old, or the test itself is wrong |
| Verification | Run only tests affected by the changed file while iterating; all of them at the gate | same verdict as the full run on planted bugs | shared package changed, new file added |
| Verification | Try mutants near changed lines first | finds survivors sooner at the same kill rate | nothing changed, change is only a comment |
| Triage | Group failures by script and call a model only for new kinds | same groups as a hand-sorted set of logs | same error at different times, two errors in one log |
| Synthesis | Report the change from the last best, not the whole result | shorter output, same decisions possible | first run, a param set was added |
| PD | Drop a bad variant after one seed instead of running all | same winner with fewer runs, replayed on saved results | winner has one unlucky seed |
| Verification | Measure line and toggle coverage in simulation | shows a part of the RTL no test reaches | code only formal reaches, unreachable defaults |
| Verification | Report every signal that crosses clocks without a synchronizer | catches planted ones | one-clock blocks, reset crossings |
| Integration | Check children's contracts against each other before any wiring | catches planted width and clock mismatches | parameterised widths, unconnected ports |
| Docs | Fill numbers in by script; the model writes only the prose | every number traces to a run | a metric is missing |

Best next step: a spec of the owner's own through the whole flow, PD included, and a parent with two children done by real agents. Then step 2 in `team-package/`.
