# Comparing ways to run agents: the plan

Dec 20, 2026 · @Pranav · from the original build spec

How the tool itself works is in [docs/HOW-IT-WORKS.md](../docs/HOW-IT-WORKS.md). This page is about the experiment on top of it: one test block, a hidden grader, and several ways to run the agents, compared by numbers. Nothing here runs until Pranav says go.

> **This copy is readable by flow agents.** It leaves out the hidden grader's tests and planted bug list. The full original, grader included, lives in `../agentflow-hidden/spec/agentflow-build-spec.md` and is only for Pranav and the grader session.

## Where things live

| What | Where |
| --- | --- |
| Bench (what agents see) | `C:\SideProjects\Hardware\Tooling\`, branch `agentflow`. The old hwflow platform stays on branches `platform`, `platform-evidence` and `task-registry`. |
| Hidden grader | `C:\SideProjects\Hardware\agentflow-hidden\` (no git remote, never copied into the bench) |
| Old platform review | `Tooling/archive/hwflow-review-bbc4e29/`, moved in on Dec 21, git-ignored |
| Off limits | `Tooling/.hwflow-local/`: another session holds the FLOW-004 claim there. It is git-excluded and denied in `.claude/settings.json`. |
| Toolchain host | WSL2 distro `Ubuntu-24.04`; the bench is used at `/mnt/c/SideProjects/Hardware/Tooling` |

## Ground rules

- Use stock tools only. Pinned and installed by `env/setup.sh`, which both WSL and `env/Dockerfile` run:
  - Icarus 12.0-2build2, Verilator 5.020-1, Yosys 0.33-5build2, z3 4.8.12;
  - SymbiYosys commit `85dd50b9` (tag `yosys-0.33`);
  - cocotb 2.1.0 in `/opt/agentflow-venv`.
  ORFS runs in its official Docker image, pinned by digest in `env/run_orfs.sh`. `make versions` writes `env/versions.txt`.
- Run everything inside WSL2 Ubuntu 24.04, because Windows paths break cocotb and Verilator. The repo lives on `/mnt/c`, so run `git config --global --add safe.directory /mnt/c/SideProjects/Hardware/Tooling` once in the distro.
- Run no agent role on the bench before Pranav says go. `dispatch.py --dry-run`, `make selftest` and stock tools on a reference design are fine.
- Build no other hardware tooling: only this test project, its scripts and its test designs.

## Test project T1: 9-bit mark-parity UART

These files are in the bench and signed:
- `designs/t1-uart/spec.md`, word for word from the original;
- `constraints.toml`;
- a stub `contract.json`;
- `tb/public/test_smoke.py`.

The two public tests send 0x15A and decode the tx line, then drive 0x0C3 into rx and check rx_data. They read `CLKS_PER_BIT` from the environment, which the sim runner sets for each param set. `rtl/`, `sva/`, `pd/` and `ref/` start empty, and the ledger files are stubs.

Constraints:
- **Params:** `CLKS_PER_BIT` 8 and 16.
- **Gates:** `mutation_kill_min` 0.95, `max_cells` 1500.
- **PD:** sky130hd at 10 ns, setup margin 5%, area 40,000 µm², 5 noise seeds.
- **To confirm:** `metric_keys` against the first ORFS run.

## Hidden grader (summary only)

The grade is a test suite the flow agents never see. It is first checked against a clean reference design and a list of planted bugs. It is built in a separate Claude Code session opened in `agentflow-hidden/`, never from a bench session. The bench's `.claude/settings.json` blocks bench sessions from reading it.

Contract with the bench:
- **Command:** `make grade BLK=<blk>` runs `../agentflow-hidden/grade.py <blk>`. Humans only; it is refused inside an agent run.
- **How it grades:**
  - copies `designs/<blk>/rtl/` to a temp dir first and grades the frozen copy;
  - builds with Icarus through the cocotb runner at every param set;
  - reads JUnit XML;
  - runs lint;
  - scans every file under the bench's `runs/` for the canary string, and any hit voids the run;
  - writes `<blk>/scores/<tag>.json`.
- **Exit codes:** 0 pass, 1 fail, 2 error.
- **Self-check:** `grade.py <blk> --validate` must show the golden passing every hidden test at every param set, and every planted bug killed by an assertion (not by a build error), before Dec 21.

The hidden test list and planted bugs are in the full spec in `agentflow-hidden/spec/`.

## PD

| Entry | When | What runs | Output |
| --- | --- | --- | --- |
| PD-0 | arch | analytic estimate | numbers in the ADR |
| PD-1 | after G1 | `make pd PD=1`: ORFS through placement (`place`), 1 seed | early metrics in `pd/metrics.json`, not gated |
| PD-2 | hardening | `make pd PD=2 SEED=n`: full flow (`finish`) on 3 to 5 seeds | G3 on every seed |
| PD-3 | subsystem | PD-2 on the integrated subsystem | G3 at subsystem level |
| PD-4 | system | signoff plus the Tiny Tapeout sky130 precheck | final report |

`env/run_orfs.sh <blk> [seed] [1|2]` works as follows:
- It runs ORFS `openroad/orfs:26Q4-828-gbf9f1d2b5`, pinned by digest `sha256:b63465c9…0989`.
- On first use it creates `designs/<blk>/pd/config.mk` from `env/orfs/config.mk.tmpl`. The clock comes from `designs/<blk>/pd/constraint.sdc` when a person wrote one, else from the template and `clock_period_ns`. t1-uart has its own, with a false path from the async rx: 10 ns on clk, 20% I/O delays.
- It mounts the bench read-only, and the run folder.
- Top module, RTL files, platform and clock file go on make's command line, so `config.mk` cannot change them.
- It runs `make DESIGN_CONFIG=... WORK_HOME=/work GPL_RANDOM_SEED=<seed> <target> metadata-generate`, where the target is `place` (PD-1) or `finish` (PD-2). Plain `metadata` would force `finish`.
- It merges `reports/.../metadata.json` into `pd/metrics.json` under the seed, with its stage and a fingerprint of what it was made from. G3 counts only runs of the block as it is now.
- It prints each `metric_keys` value.
- It uses native `docker` when Docker Desktop's WSL integration is on, and otherwise `docker.exe` through interop with `wslpath -w` mounts.

Agents change knobs only in `pd/config.mk` (`CORE_UTILIZATION`, `PLACE_DENSITY`, …).

Confirmed on Dec 20 with a throwaway UART (not the golden):
- **Seed:** `GPL_RANDOM_SEED` is the image's documented global-placement seed, and it measurably moves results.
- **Run times:** PD-1 takes about 22 s and PD-2 about 46 s.
- **`metric_keys`:** `finish__timing__setup__ws`, `finish__timing__hold__ws`, `detailedroute__route__drc_errors` (not `finish__route__drc_errors`) and `finish__design__instance__area`.
- **LVS:** the flow reports no LVS metric for sky130hd, so G3's LVS check is skipped and G3 tops out at 3 (inconclusive). The decision is open: add a netgen LVS step that writes an `lvs_errors` key, or accept skipped LVS until PD-4 signoff.

## Test plan

1. **Smoke:** one full T1 pass with arm B, default tiers, through G2. Fix plumbing only.
2. **Matrix:** each arm 3 times or more, all graded with `make grade` and logged to `flow/log/t1-uart.jsonl`.
3. **PD:** PD-1 and PD-2 on the best T1 result once G1 and G2 are stable.

| Arm | Setup | Question |
| --- | --- | --- |
| A | one long-lived agent per role, `--memory full`, the CLI's auto-compact | baseline |
| B | the scheme: fresh instance per block, ledger, digests | is the scheme worth it |
| C | B with `--memory none` | does the ledger carry the value |
| D | B with raw logs instead of digests | do digests save tokens without losing fixes |
| B-low, B-high | compaction window 100K vs 200K | where the threshold sits |
| V | rtl and verif on two vendors vs one family | does cross-vendor review catch more |

The arms are set with `flow/dispatch.py <role> --blk t1-uart`: `--memory scheme|full|none`, `--tier`, `--backend`, `--escalate`, `--timeout`, and `--dry-run` to see the choice without running it. `--memory full` adds the role's earlier transcripts (200,000 characters), `none` drops the block's notes. This bench has `independence = "family"`, so tests never come from the maker of the model that wrote the RTL.

Measure per run:
- hidden pass rate, gate pass rate, iterations to pass;
- interface mismatches and reopened issue ids;
- turns per block, tokens by type, cache hit share, cost, wall clock;
- bounds violations.

Recall probe for the memory arms: 10 questions about T1's interface, graded against contract.json.

What counts:
- B is kept if it matches A on hidden pass rate and interface bugs with at least 40% fewer input tokens.
- A difference smaller than the spread across repeats is no difference.
- Every number cites run ids.

After T1 is clean:
- **T2:** sync FIFO plus a pipelined math block (ideas from the old hwflow examples on the `platform` branch).
- **T3:** UART, FIFO and a register block on one bus.

Each gets its own spec, golden, hidden tests and bug list.

## Build status

| Step | Status |
| --- | --- |
| 1. Toolchain and Dockerfile | done; `make versions` passes |
| 2. Skeleton, AGENTS.md, roles, tiers | done |
| 3. common, digest, lock | done; failing-lint digest is 7 lines with log path; lock check fails after an edit |
| 4. sim, mutate, gate, Makefile | done; with no RTL every target exits 4 or 2 (after signing, G1 exits 3); checked on a throwaway UART: lint, sim, synth and G2 pass, mutation and G1 behave |
| 5. dispatch | done; `make selftest` and `make agents-check` pass, and a worker is found for every role. Interactive logins are still Pranav's. |
| 6. T1 design pack | done; `metric_keys` then fixed in the locked constraints.toml, so G0 fails until Pranav runs `lock.py sign t1-uart` |
| 7. Hidden grader | to do, in its own session in `agentflow-hidden/`; then the bench-copy check with the golden |
| 8. ORFS PD-1 | done on a throwaway UART: PD-1 and PD-2 run, `metric_keys` fixed, G3 checked on 3 seeds (3 because of no LVS); rerun PD-1 on the golden after step 7 |
| 9. README and guide | done |
