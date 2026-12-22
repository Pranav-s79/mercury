# Gates that work on real multi-file blocks, shorter digests on a pass

Status: accepted, Dec 21 2026. Measured on a load/store unit; scripts and raw results are in git history (commit 6120477, `ideas/gates/` and `ideas/digest/`).

- **Compile order.** Files were passed alphabetically, so any block using a package failed lint, sim and synth. Packages now go first.
- **Unused constants in a shared package** are no longer mutated or linted as unused. The same RTL and tests went from a 0.235 kill rate to 1.0, because 13 "survivors" could never be killed.
- **More operators** (shift direction, last bit of binary constants), since that left only 4 mutants. The fixture now gets 23. Fewer than 10 prints a warning.
- **Mutation** runs on half the cores and stops at the first failing param set. G1 skips it when a cheaper check has already failed.
- **Survivors** are listed with the exact change, so verif does not have to open mutation.json.
- **Digests** show 6 lines on a pass instead of 15 plus a false "first error". Typical pass digests are about half the size, roughly 200 tokens per call.

Rejected: caching gate results by input hash. With mutation skipped on failures, repeats are cheap, and a wrong hit would hide a failure.

Known limits: Yosys 0.33 cannot parse `import pkg::*` (noted in `memory/rtl.md`). Mutation with 4 workers instead of 1: 4.8 s to 1.7 s on an idle machine, 20.8 s to 13.6 s on a loaded one.

## Layout, tried on two finished blocks (Dec 22 2026)
Writing down the architecture showed that the layout stage could never have passed with a real agent. Fixed, with a stand-in Docker in `tests/test_runners.py`, and run once for real:

| Was | Now |
| --- | --- |
| `make pd` wrote two files the PD agent may not touch, so the border check undid every result | its role lists the results file, and nothing else is written into the project |
| the standard clock file named `rx`, a port of one block | that line is in the t1-uart's own `pd/constraint.sdc`; any block can have its own |
| results of older RTL still counted in G3 | each result has a fingerprint of RTL, settings and clock; others are named and not counted |
| `config.mk` could set another clock, module or file list | those come from what was signed and win |
| a parent was laid out without its children's RTL | the same file list as every other check, packages first. Not run on a real parent yet |

| 3 seeds each, 10 ns clock | setup slack (needs 0.5 ns) | hold slack | rule errors | area (limit 40,000) |
| --- | --- | --- | --- | --- |
| `dimmer` | 6.87 to 6.90 ns | 0.50 to 0.51 ns | 0 | 539 to 541 um2 |
| `tick` | 7.35 ns | 0.52 to 0.53 ns | 0 | 211 um2 |

About two minutes per block. `tick`, with 12 cells, was too small for the standard power grid until its die size was set by hand; the settings file now says how.
