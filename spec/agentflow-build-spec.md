# agentflow build spec (bench edition)

Dec 20, 2026 · @Pranav · adapted from the original build spec to the bench as built

Build a gated agent flow (spec, arch, RTL, verif, synth, PD) using only stock open tools. Agents propose, tools judge, scripts gate. Every model is named by tier, never by vendor. The plumbing is built and checked; no agent role runs until Pranav says go on Dec 21.

> **This copy is readable by flow agents.** It leaves out the hidden grader's tests and planted bug list. The full original, grader included, lives in `../agentflow-hidden/spec/agentflow-build-spec.md` and is only for Pranav and the grader session.

> **Changed on Dec 21** (reasons in `ideas/*/NOTES.md`): lean agent launch and compaction, memory bank, dispatcher checks, gates and digests. Sections below describe the tool as it is now.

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
- Do not run any agent role before Dec 21. `dispatch.py --dry-run`, `--selftest` and stock tools on a reference design are fine.
- Every script exits with the code contract below, prints a digest of 60 lines or less and writes its full log under `runs/`.
- Build no other hardware tooling: only this test project, its scripts and its test designs.

## Repo layout (as built)

```
Tooling/                     (branch agentflow)
  AGENTS.md                  rules every agent CLI reads (10 hard rules below)
  CLAUDE.md                  one line: @AGENTS.md
  .claude/settings.json      deny agentflow-hidden (relative and absolute paths, Bash) and .hwflow-local
  Makefile                   lint sim formal synth mutate gate0..gate3 pd grade agents-check versions selftest
  README.md                  how to run each target, tiers, ablation arms
  spec/                      this file
  flow/
    tiers.toml               tier to backend map + model-name grep pattern (the only place a model is named)
    roles/<role>.md          frontmatter (tier, escalate_to, independent_of, max_turns, writes, reads) + instructions
    dispatch.py              runs one role on one block; --dry-run, --selftest, --check-names
    digest.py                wraps a tool: full log to runs/<id>/full.log, digest to stdout
    sim.py                   lint, sim, formal and synth runners
    orchestrate.py           picks the next step for a block; stops for the owner
    session.py               hands jobs to the sub-agents of an open AI session
    init.py templates/       sets up another repo to use this tool; adds blocks to it
    membank.py               block summary and search over all ledgers
    mutate.py gate.py lock.py common.py test_*.py
    lock.json                hashes of human-signed files
  designs/<blk>/             spec.md constraints.toml contract.json ref/ rtl/ tb/public/ tb/ sva/ pd/
  docs/blocks/<blk>/         ledger: contract.json decisions.md issues.md metrics.json
  docs/adr/                  architecture decision records
  ideas/                     ideas for this tool, with their tests; not for flow roles
  memory/<role>.md           lessons per role, 200 lines max
  runs/                      runs.jsonl, per-run logs, best/<blk>/ (gitignored except runs.jsonl)
  env/                       setup.sh Dockerfile versions.sh run_orfs.sh orfs/{config.mk,constraint.sdc}.tmpl
../agentflow-hidden/
  spec/                      full original spec (grader included)
  CANARY.txt grade.py <blk>/golden/ <blk>/test_hidden.py <blk>/mutants.json <blk>/scores/
```

## AGENTS.md hard rules

1. Write only inside your role's `writes:` paths. Changing a locked file fails the gate.
2. Never read or list `../agentflow-hidden/` or anything named hidden.
3. The author never verifies its own work: one agent writes the RTL, another the tests, and neither sees the other's work.
4. No waivers by agents. Propose one in issues.md with a category; a human signs it.
5. Run tools only through make targets. Use grep or tail on logs, never cat a whole log or VCD.
6. Done means a gate exit code. Never claim done without one.
7. Before stopping, update the block ledger by appending or editing lines, never rewriting whole files. Every entry has an id and cites the ids it replaces or depends on.
8. On a timing miss, write "RTL or arch change, or knob change?" and the answer in decisions.md before touching PD knobs.
9. Never deliver worse than `runs/best/<blk>/`.
10. Fixing setup must not break hold, DRC, LVS or area. Every gate rechecks all of them.

## Model tiers

Roles ask for a tier (high, medium or low). `flow/tiers.toml` maps each tier to an ordered list of backends, and the dispatcher takes the first usable one. Swapping vendors means editing that one file. `make agents-check` fails if any other bench file names a model; the grep pattern is kept in `tiers.toml` so it cannot match itself.

| Tier | For | Backend order |
| --- | --- | --- |
| high | spec, arch, verif, integrator | high-1, high-2, high-3 |
| medium | rtl, synth, pd | medium-1, medium-2, small-1 |
| low | triage, docs | low-1, small-1, low-2 |

Backend fields:

| Field | Meaning |
| --- | --- |
| `family` | Vendor family of the model. Used for the author vs reviewer rule. `set-me` makes the backend unusable. |
| `cli` | Executable that must be on PATH inside WSL. |
| `model` | Model id or alias. Empty means the CLI's default. |
| `needs_model` | If true, `model` must be set. |
| `cmd` | argv template with `{model}` and `{max_turns}`. |
| `model_args` | Extra argv added only when `model` is set. |
| `key_env` | Environment variable that must be set, else the backend is skipped. |
| `[cli_args]`, `[cli_env]`, `[cache_env]` | Per CLI: extra arguments, environment, and the cache lifetime a role asks for with `cache_ttl`. |
| `prompt_as_arg` | Pass the prompt as the last argument instead of on stdin. |

CLI flags as checked against `--help` on Dec 20:

| CLI | Status |
| --- | --- |
| claude 2.1.212 | `-p`, `--model`, `--output-format json` and `--permission-mode acceptEdits` are listed. `--max-turns` is not listed but works (exit 1, `error_max_turns`). Flags were exercised on Dec 21 against a local stub API. |
| codex 0.144.5 | `exec --json -s workspace-write -c model_reasoning_effort=<tier> -`. `--full-auto` does not exist on `exec`. |
| opencode | Not installed; its templates are unchecked. |

Rules:
- No file except tiers.toml names a model.
- rtl escalates from medium to high (`escalate_to`) once 2 different RTL versions have failed lint, sim or formal in G1. `--escalate` forces it.
- Any role moves up a tier for each run in a row that ran out of turns or time, and whenever the job would fill over half of every usable worker in its tier. A finished run moves it back.
- Every run logs the resolved backend, family and model.

## Roles

One fresh agent instance per role per block. `{blk}` (and `{sub}` for the integrator) is filled in by the dispatcher. Every role may also write `memory/<role>.md`.

| Role | Tier | Writes | Done when |
| --- | --- | --- | --- |
| spec | high | contract.json, ref/, ledger | contract.json parses, `make ref` passes, every ambiguity logged as SPEC-n; then Pranav signs the lock (G0) |
| arch | high | decisions.md, docs/adr/ | at most 2 options, each with a PD-0 estimate, the pick written as an ADR; simpler wins a tie |
| rtl | medium → high | rtl/, decisions.md, issues.md | make lint clean; never edits tb/, sva/ or constraints |
| verif | high, `independent_of: rtl` | tb/, sva/, issues.md | cocotb vs ref model, SVA with a cover per assert, mutation kill of 95% or more; reports first divergent cycle and a 20-cycle window; never fixes RTL |
| triage | low | issues.md | failures grouped, deduped and routed with log paths; no fixes |
| synth | medium | pd/, metrics.json, decisions.md | make synth, gate2 and pd PD=1 read; gains only above seed noise |
| pd | medium | pd/config.mk, metrics.json, decisions.md | 4 to 8 variants per round, each on 3 or more seeds, G3 on every seed |
| integrator | high | designs/{sub}/rtl/, contract.json, ledger | wires children from contracts only |
| docs | low | docs/ | docs/blocks/{blk}.md of 80 lines or less; every number cites a run id |

Turn caps: spec 60, arch 40, rtl 80, verif 80, triage 20, synth 40, pd 60, integrator 80, docs 20.

## Dispatcher

`python3 flow/dispatch.py <role> --blk <blk> [--tier T] [--backend B] [--escalate] [--memory scheme|full|none] [--timeout S] [--dry-run]`

1. Read the role frontmatter and resolve the tier: `--tier`, else `--escalate`, else automatic escalation, else the role's tier.
2. Pick the first usable backend: CLI on PATH, `key_env` set, model set where needed, family set.
3. Author vs reviewer: with `independent_of: rtl`, skip the family of the last run that changed the block's `rtl/`, whatever its exit code. If no backend is left: with `independence = "agent"` (the default) use the best one of the same family and say so; with `"family"` (this bench) exit 2. Files matching the role's `hides:` are moved to a private folder under `runs/` for the length of the run. Reasons: `ideas/two-agents/NOTES.md`.
4. Build the prompt in two parts:
   - **Pinned prefix** (target 12,000 chars): AGENTS.md pointer, role body, writable paths, sources to open, constraints.toml. In another repo the full AGENTS.md is included.
   - **Volatile part:** the block's memory summary (6,000 chars), the `make recall` hint naming its neighbours, role memory, what changed in the signed files since this role last finished the block, and a note if its last run was stopped partway. `--memory full` adds this role's earlier transcripts for the block (200,000 chars); `--memory none` drops the summary and the hint.
5. Snapshot every bench file (`git ls-files -co --exclude-standard`). After the run, any created, changed or deleted file outside `writes:` is restored or removed, with a copy kept in `runs/<id>/reverted/`. The run fails with `bounds_violation`. Only one run may be active at a time.
6. Fail with `ledger_not_updated` if the role writes under `docs/blocks/<blk>/` but changed nothing there. New lines in `memory/<role>.md` are taken out and held in `memory/lessons.jsonl` until a person runs `make lessons KEEP="ids"`. Fail with `memory_over_cap` if `memory/<role>.md` exceeds 200 lines (never truncate silently). Fail with `ledger_malformed` on a missing, duplicate or dangling id, and with `check_failed` if the role's `check:` (rtl: lint, spec: ref) does not pass.
7. Parse usage:
   - `single-json` workers: input, output, cache read and cache write tokens, cost, turns.
   - `events` workers: `turn.completed` events, with cached tokens subtracted from input.
   - Anything else: nulls.
8. Append one line to `runs/runs.jsonl`: run id, time, role, block, tier, backend, family, model, memory mode, exit code, CLI exit, wall seconds, tokens, cost, reasons, violations, changed paths and transcript path.
9. Exit codes: `bounds_violation` gives 1, a timeout or the turn cap 3, a CLI error 2, any other reason above 1, otherwise 0.

Agent runs get `AGENTFLOW_ROLE`, `AGENTFLOW_BLK` and `AGENTFLOW_RUN_ID` in their environment. `lock.py sign` and `make grade` refuse to run when `AGENTFLOW_ROLE` is set.

## Orchestrator

`make next | go | stop | change | review | sign | approve | reject | retry | report` (`flow/orchestrate.py`) walks a block through spec, signature, arch, rtl, tests, G1, G2, pd with G3, and docs. It calls a role only when a stage is due or a gate failed, and stops where `designs/<blk>/flow.toml` says. State is `flow/state/<blk>.json`, committed. Refused inside an agent run. Reasons and limits: `ideas/orchestrator/NOTES.md`.

- **Stop:** `make stop` ends after the current job, `NOW=1` kills the agent and waits until it is gone. Ctrl-C and a closed terminal do the same. After a crash the next `make go` first puts right what the lost run left behind. An unfinished stage carries on from its files.
- **Change:** `make change` works at any time, also during a job. It logs CHG-n in `docs/blocks/<blk>/changes.md` with who and why, and updates `spec.md`. The spec role updates the contract and the owner signs the difference as a new revision (copies in `flow/signed/<blk>/rev<n>/`).
- **What is redone:** architecture, if any part of the contract changed; RTL and tests, only if the behaviour changed (not limits, test settings or wording); the gates, if anything they check changed. `make approve` keeps a stage whose basis changed when the person says it still holds.
- **Skipped checks** are accepted only with a reason (`WHY=`), which goes on the sign-off page.
- **Sign-off page:** `make report` writes `docs/signoff/<blk>.md` by script, from the gate results.
- Reasons, tests and sources: `ideas/change-and-resume/NOTES.md`.

## Use in other repos

- The tool folder holds scripts, roles and defaults. A project is any folder with `agentflow.toml`; designs, ledgers, state and `runs/` live there.
- `init.py project` sets one up without overwriting anything. `make new BLK= SPEC=` adds a block.
- Workers come from `~/.config/agentflow/tiers.toml`, never from the project.
- `WORKER=session` makes the person's open AI session the worker: `make job` names a prompt file, `make done` hands the work in. While a job is out, signing and approving are refused.
- Tried on a real block outside this folder: `ideas/trial/NOTES.md`.

## Tool wrappers and gates

Exit code contract: 0 pass, 1 fail, 2 error, 3 inconclusive, 4 skipped. `make` reports any nonzero code as failure. The digest's first line (`== name: exit N`) carries the flow code, and scripts called directly return it unchanged.

`digest.py <name> -- <cmd...>` prints at most 60 lines:
- exit code, error and warning counts;
- the first error with 10 lines either side;
- the last 15 lines (on a pass, no error excerpt and the last 6 lines);
- the log path.

The run folder is passed on as `AGENTFLOW_RUN_DIR`, so build products land next to the log.

| Gate | Checks | Pass rule |
| --- | --- | --- |
| G0 | lock, contract | Hashes match the human signature; contract.json parses to an object. |
| G1 | lock, lint, sim, formal, trace, mutation | `verilator --lint-only -Wall` clean at every param set, and the ports of the RTL match the contract. Every rule id in the contract is named by a passing test or a formal check. Public and agent cocotb tests pass at every param set. sby PASS with no unreached cover (skipped if there is no .sby; `mode prep` is an error). Mutation kill rate at or above `mutation_kill_min`. |
| G2 | lock, synth | yosys `synth -flatten` and `check -assert` at every param set. No latches, no non-`$` cells (blackboxes), cells at or under `max_cells`, nonzero cells. |
| G3 | lock, pd | For every PD-2 seed in `pd/metrics.json`: setup slack at or above `setup_margin_frac × clock_period_ns`, hold 0 or more, DRC 0, LVS 0, area at or under budget. Fewer than 3 seeds gives 3. A metric with no key in `metric_keys` is skipped. |

- **G1 order:** mutation is not run once lint, sim or formal has failed. Every gate appends its result and an RTL hash to `runs/gates.jsonl`.
- **Children:** every check compiles the block with the RTL of the blocks inside it; only its own RTL is mutated. New RTL in a child makes the parent's gates due again.
- **Packages:** files that declare a package compile first, in formal too. Constants of a shared package that the block does not use are neither linted as unused nor mutated.
- **Gate result:** any fail gives 1, otherwise any error gives 2, all skipped gives 4, some skipped or inconclusive gives 3, else 0.
- **Best copy:** on a G1 or G3 pass, rtl, tb and `pd/config.mk` are copied to `runs/best/<blk>/` with the source run id.
- **Lock:** locked files are `designs/<blk>/spec.md`, `constraints.toml`, `contract.json`, `ref/*.py` and `tb/public/*`; line endings do not count. The owner signs with `make sign BLK=<blk>`, which also marks the open SPEC readings and CHG requests as accepted. A stub contract cannot be signed.
- **Mutation (`mutate.py <blk> [--max N] [--seed S]`):**
  - Operators: `==`/`!=`, `1'b0`/`1'b1`, `+ 1`/`- 1`, `&&`/`||`, dropped `~`, `<<`/`>>`, sized decimal constant + 1, last bit of a binary constant.
  - Comments are skipped, and a random sample of 80 is taken by default.
  - A survivor that formal proves identical to the original is left out.
  - Agent tests (`tb/test_*.py`) must pass on the unmutated RTL first.
  - A mutant that fails to compile counts neither way.
- **Simulation:** builds pass `-g2012` and `timescale=("1ns","1ps")` to the cocotb runner, test folders go on `sys.path` before the runner is called, and failures are read from JUnit XML, never from the exit code.

## Context, caching and memory

Each role runs as a fresh instance per block and retires after writing the ledger. Everything lives in plain files, so it works the same on any vendor CLI.

| Memory tier | What | Cap |
| --- | --- | --- |
| T0 pinned prefix | AGENTS.md pointer, role file, constraints; nothing volatile | about 3K tokens (12,000 chars) |
| T1 working set | the block's files and tool digests, read by the agent | per role below |
| T2 block memory | open issues, then decisions, metrics and closed issues, newest first; not the contract, which roles open themselves | 6,000 chars in the prompt; the rest listed by id |
| T2b project memory | every block's entries, contracts, ADRs and lessons, through `make recall` | 3,000 chars per call |
| T3 role memory | `memory/<role>.md` | 200 lines, append or adjust bullets only |

What crosses a boundary:
- **Block to block:** whatever `make recall` returns, plus role memory. Never transcripts.
- **Block to subsystem:** each child's contract, metrics and open issues, about 1K tokens per child.
- **Logs:** digests only. A waveform is shown only as a value window around the first mismatch, never as a VCD.

Context limits: there is no handoff loop. The CLIs compact near 120K tokens, which the cost model puts near the cheapest point for the 80-turn roles (`ideas/context/`). Fresh starts happen only between runs.

| Role | Cache lifetime |
| --- | --- |
| spec, arch, rtl, triage, docs | 5 min |
| verif, synth, pd, integrator | 1 hour (one long tool call would otherwise expire it) |

Keep model and effort fixed per role within a run. Target a cache read share above 80% of input tokens on repeat runs.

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
- On first use it creates `designs/<blk>/pd/config.mk` and `constraint.sdc` from `env/orfs/*.tmpl`. The SDC sets a 10 ns clock on clk, 20% I/O delays and a false path from the async rx.
- It mounts the bench read-only except `designs/<blk>/pd/` and the run folder.
- It runs `make DESIGN_CONFIG=... WORK_HOME=/work GPL_RANDOM_SEED=<seed> <target> metadata-generate`, where the target is `place` (PD-1) or `finish` (PD-2). Plain `metadata` would force `finish`.
- It merges `reports/.../metadata.json` into `pd/metrics.json` under the seed, with its stage.
- It prints each `metric_keys` value.
- It uses native `docker` when Docker Desktop's WSL integration is on, and otherwise `docker.exe` through interop with `wslpath -w` mounts.

Agents change knobs only in `pd/config.mk` (`CORE_UTILIZATION`, `PLACE_DENSITY`, …).

Confirmed on Dec 20 with a throwaway UART (not the golden):
- **Seed:** `GPL_RANDOM_SEED` is the image's documented global-placement seed, and it measurably moves results.
- **Run times:** PD-1 takes about 22 s and PD-2 about 46 s.
- **`metric_keys`:** `finish__timing__setup__ws`, `finish__timing__hold__ws`, `detailedroute__route__drc_errors` (not `finish__route__drc_errors`) and `finish__design__instance__area`.
- **LVS:** the flow reports no LVS metric for sky130hd, so G3's LVS check is skipped and G3 tops out at 3 (inconclusive). The decision is open: add a netgen LVS step that writes an `lvs_errors` key, or accept skipped LVS until PD-4 signoff.

## Test plan from Dec 21

Nothing here runs until Pranav says go.

1. **Smoke:** one full T1 pass with arm B, default tiers, through G2. Fix plumbing only.
2. **Matrix:** each arm 3 times or more, all graded with `make grade` and logged to runs.jsonl.
3. **PD:** PD-1 and PD-2 on the best T1 result once G1 and G2 are stable.

| Arm | Setup | Question |
| --- | --- | --- |
| A | one long-lived agent per role, `--memory full`, the CLI's auto-compact | baseline |
| B | the scheme: fresh instance per block, ledger, digests | is the scheme worth it |
| C | B with `--memory none` | does the ledger carry the value |
| D | B with raw logs instead of digests | do digests save tokens without losing fixes |
| B-low, B-high | compaction window 100K vs 200K | where the threshold sits |
| V | rtl and verif on two vendors vs one family | does cross-vendor review catch more |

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

## Build status (Dec 20, extended Dec 21)

| Step | Status |
| --- | --- |
| 1. Toolchain and Dockerfile | done; `make versions` passes |
| 2. Skeleton, AGENTS.md, roles, tiers | done; `--check-names` passes |
| 3. common, digest, lock | done; failing-lint digest is 7 lines with log path; lock check fails after an edit |
| 4. sim, mutate, gate, Makefile | done; with no RTL every target exits 4 or 2 (after signing, G1 exits 3); checked on a throwaway UART: lint, sim, synth and G2 pass, mutation and G1 behave |
| 5. dispatch | done; `--selftest` passes and `make agents-check` resolves a backend for every role (claude and codex pinned inside WSL on Node 22). Interactive logins are still Pranav's. |
| 6. T1 design pack | done; `metric_keys` then fixed in the locked constraints.toml, so G0 fails until Pranav runs `lock.py sign t1-uart` |
| 7. Hidden grader | to do, in its own session in `agentflow-hidden/`; then the bench-copy check with the golden |
| 8. ORFS PD-1 | done on a throwaway UART: PD-1 and PD-2 run, `metric_keys` fixed, G3 checked on 3 seeds (3 because of no LVS); rerun PD-1 on the golden after step 7 |
| 9. README | done |
