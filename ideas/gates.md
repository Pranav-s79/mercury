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
