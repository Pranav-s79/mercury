# agentflow

Give it a written spec for a chip block. AI agents write the contract, the RTL and the tests, scripts check every step, and it stops where a
person has to decide. It runs from the AI session you already have open, or with agent programs on your machine. No model is named anywhere but in
one settings file.

## Start

Once per machine: the setup below. Once per project, from inside WSL, with this folder cloned next to it:

```bash
python3 ../<this folder>/flow/init.py project .     # adds a Makefile, settings and rules; never overwrites a file
make new BLK=fifo SPEC=notes/fifo.md                # starts a block; then fill in designs/fifo/constraints.toml
```

Then open your AI session in the project and say "run the fifo block". It reads the project's `AGENTS.md` and does the rest, asking you before
anything is approved. Or run `make go BLK=fifo` yourself.

## The commands

| You want to | Command |
| --- | --- |
| See where everything stands | `make` |
| Let it work until it needs you | `make go BLK=x` (`UPTO=rtl` to stop early, `ONCE=1` for one step) |
| Pause, and carry on later | `make stop`, or `make stop NOW=1` at once; then `make go` |
| See what you are asked to decide | `make review BLK=x` |
| Decide | `make approve BLK=x`, or `make reject BLK=x WHY="too big"` |
| Bring in a new spec, at any moment | `make change BLK=x SPEC=new.md`, or `WHY="one changed requirement"` |
| Get the sign-off page | `make report BLK=x` |
| Keep or drop what the agents say they learned | `make lessons`, then `KEEP="ids"` or `DROP="ids"` |
| Try again after it got stuck | `make retry BLK=x` |

**Where it stops:** for your signature on the contract, then after architecture, verification and PD. Change that per block in
`designs/<blk>/flow.toml`; the settings are listed at the top of `flow/orchestrate.py`. Approvals are recorded under your git name.

**When the spec changes:** the request is logged, the contract is updated, and you sign only what is different. Then each stage is redone only if
the change touches what it was based on. Its agent gets the difference and its own earlier work, not a blank page. If only a limit changed, the
RTL and the tests stay and only the checks rerun.

**What "done" means:** every requirement in the contract is named by a passing test, the ports match the contract, injected bugs are caught, and the
sign-off page lists who accepted what, with a reason for every check that was skipped.

**Blocks inside blocks:** list them as `children` in the parent's `constraints.toml`. The parent waits until they are verified, is wired from their
contracts, and is checked with their real RTL. When a child changes, the parent is checked again.

**Not in it yet:** code coverage, clock-domain-crossing checks, and physical design of a parent with its children.

## Setup (WSL2 Ubuntu 24.04)

```bash
sudo bash env/setup.sh                 # iverilog 12, verilator 5, yosys 0.33, sby, z3, cocotb 2.1.0 in /opt/agentflow-venv
sudo bash env/setup_agents.sh          # node 22, claude and codex CLIs pinned, installed inside WSL
claude; codex login                    # one-time interactive logins, by Pranav
git config --global --add safe.directory "$PWD"   # repo lives on /mnt/c
make versions                          # writes env/versions.txt
```

`env/Dockerfile` builds the same toolchain from the same `env/setup.sh`. ORFS runs separately in the official ORFS image, pinned by digest in `env/run_orfs.sh`. `make pd` needs Docker Desktop running. It uses native `docker` when Docker Desktop's WSL integration is on, and otherwise `docker.exe` through interop.

The dispatcher ignores any agent CLI that resolves to a Windows binary under `/mnt/`. Agents must run inside Linux.

**Keep projects on WSL's own disk** (`~/...`), not under `/mnt/c`: the same command took 0.05 s there and 1 to 1.5 s on `/mnt/c`, sometimes far longer.

To use agent programs instead of an open session, copy `flow/tiers.toml` to `~/.config/agentflow/tiers.toml` and edit it. Which workers you
have is personal: a project can never supply a command to run.

## Working on the tool itself

**No agent role runs until Pranav says go (Dec 21).** `dispatch.py --dry-run` and running stock tools on the reference design are fine.

## Targets

All targets take `BLK=<blk>` (not needed when the project has one block). Each one prints a digest of 60 lines or less and writes the full log to `runs/<id>/full.log`.

| Target | What it runs |
| --- | --- |
| `recall` | `Q="words or ids"`: search every block's decisions, issues, contracts, ADRs and lessons; no `Q` prints the block's summary |
| `ref` | the contract lists its ports; the reference model passes its own self-check |
| `lint` | `verilator --lint-only -Wall` at every param set, and the RTL's ports against the contract |
| `sim` | cocotb on Icarus (`-g2012`, timescale 1ns/1ps) at every param set; `TESTS=public\|agent\|all` |
| `formal` | every `sva/*.sby`; PASS with no unreached cover |
| `trace` | every rule in the contract is named by a test that passes, or by a formal check |
| `synth` | yosys `synth -flatten` + `check -assert`; no latches, no blackboxes, cells under `max_cells` |
| `mutate` | operator mutants of `rtl/` against the agent tests in `tb/test_*.py`; kill rate vs `mutation_kill_min` |
| `gate0`..`gate3` | G0 lock + contract; G1 lock, lint, sim, formal, trace, mutation; G2 synth; G3 PD metrics on every seed |
| `pd` | `PD=1` ORFS through placement (not gated), `PD=2` full flow; `SEED=n` |
| `grade` | the hidden grader in `../agentflow-hidden/` (humans only; refused inside an agent run) |
| `agents-check` | no model named outside `flow/tiers.toml`, dispatcher self-test, dry-run of every role |
| `versions`, `selftest` | toolchain listing; script self-checks |

Exit codes: 0 pass, 1 fail, 2 error, 3 inconclusive, 4 skipped. `make` reports any nonzero code as a failure. The digest's first line (`== name: exit N`) carries the flow code, and scripts called directly return it unchanged.

Locked files (`designs/<blk>/spec.md`, `constraints.toml`, `contract.json`, `ref/*.py`, `tb/public/*`) are signed by the block's owner with `make sign BLK=<blk>`. Every gate rechecks the lock.

## Tiers and dispatch

Roles (`flow/roles/*.md`) ask for a tier: high, medium or low. `flow/tiers.toml` maps each tier to an ordered backend list and is the only file that names a model. Swapping vendors means editing that file.

```bash
python3 flow/dispatch.py rtl --blk t1-uart --dry-run       # chosen backend, argv, prompt size
python3 flow/dispatch.py verif --blk t1-uart [--tier T] [--backend B] [--escalate] [--memory scheme|full|none]
```

The dispatcher:
- takes the first usable backend: CLI on PATH, `key_env` set, model filled where needed;
- hides the RTL from the test writer and the tests from the RTL writer while each works;
- prefers another model family for verif than the one that last changed the RTL. With `independence = "family"` in `agentflow.toml` (set here) it exits 2 rather than use the same one;
- reverts any write outside the role's `writes:` (`bounds_violation`);
- keeps a copy of anything it reverts in `runs/<id>/reverted/`, and allows one run at a time;
- fails a run that should have touched the ledger and didn't (`ledger_not_updated`), left a bad id (`ledger_malformed`) or fails the role's own check (`check_failed`);
- holds new lessons back until a person keeps them (`make lessons`), and caps `memory/<role>.md` at 200 lines;
- appends one line per run to `runs/runs.jsonl` with backend, family, model, tokens, cost and wall time.

rtl escalates to high once 2 RTL versions of the block have failed G1.

## Context and memory

Each role runs as a fresh instance per block. The prompt has two parts:
- **Pinned prefix:** AGENTS.md pointer, role file, constraints. Identical bytes on every run of a role, so it caches.
- **Volatile context:** a summary of the block's memory (6,000 chars) and role memory. The rest of the project is one `make recall` away.

`--memory full` adds the role's earlier transcripts for this block (200k chars), and `--memory none` drops the ledger. Both exist only for the ablation arms.

## Ablation arms (from Dec 21)

| Arm | Setup |
| --- | --- |
| A | one long-lived agent per role, `--memory full`, the CLI's own auto-compact (baseline) |
| B | the scheme: fresh instance per block, ledger, digests |
| C | B with `--memory none` |
| D | B with raw logs instead of digests |
| B-low, B-high | compaction window 100K vs 200K |
| V | rtl and verif on two vendors vs one family |

Run each arm 3 times or more, grade with `make grade` and compare on run ids from `runs/runs.jsonl`. B is worth keeping if it matches A on hidden pass rate and interface bugs with 40% fewer input tokens. A difference smaller than the spread across repeats counts as no difference.

## Layout

`flow/` scripts and roles · `designs/<blk>/` spec, constraints, contract, ref, rtl, tb, sva, pd · `docs/blocks/<blk>/` ledger · `docs/adr/` · `ideas/` ideas for this tool, with their tests · `memory/` · `runs/` (gitignored except `runs.jsonl`) · `env/`.
