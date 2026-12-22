# agentflow

Give it a written spec for a chip block. AI agents write the contract, the RTL and the tests, real chip tools check every step, and it stops where a
person has to decide. It runs from the AI session you already have open, or with AI programs on your machine. Several people can work in one project.

**[How it works](docs/HOW-IT-WORKS.md)** explains the whole tool, step by step, with a real example.

**[Architecture](docs/architecture.html)** shows how it is built inside, with pictures. GitHub shows that file as code, so open it from your copy in a browser.

## Start

Once per machine: [the setup](#setup-wsl2-ubuntu-2404). Once per project, from inside WSL, with this folder cloned next to it:

```bash
python3 ../<this folder>/flow/init.py project .     # adds a Makefile, settings and rules; never overwrites a file
make new BLK=fifo SPEC=notes/fifo.md                # starts a block; then fill in designs/fifo/constraints.toml
```

Then open your AI session in the project and say "run the fifo block". It reads the project's `AGENTS.md` and does the rest, asking you before
anything is approved. Or run `make go BLK=fifo` yourself.

## Commands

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
| Look something up | `make recall BLK=x Q="words or ids"` |

### Several people

| You want to | Command |
| --- | --- |
| Share the project (once, by one person) | `make team LEAD=@github-name`, then commit and push |
| Join (once per person) | `git clone`, then `python3 <agentflow folder>/flow/init.py project .` |
| Hand in your work and free the block | `make share BLK=x` (`KEEP=1` to go on with it) |
| Get what others shared | `make sync` |
| Answer someone who asks for a change to your block | `make review BLK=x` shows it with an id; then `make change BLK=x ASK=id`, or `make reject BLK=x ASK=id WHY="..."` |
| Move the project to a newer agentflow | get it, run `make team` again, commit and push |
| Take over a block from someone who is away | `make take BLK=x WHY="the reason"` |

A block is reserved for you as soon as you work on it. If someone else has it, `make change` passes your request on to them.

### Single checks

`make <check> BLK=x`, where the check is `ref`, `lint`, `sim` (`TESTS=public|agent|all`), `formal`, `trace`, `synth`, `mutate`, `pd` (`PD=1` placement only, `PD=2` all of it,
`SEED=n`) or `gate0` to `gate3`. `make recheck` runs everything again that is on record as passed. Each prints 60 lines or less and keeps the full log in `runs/<id>/full.log`.
The first line shows the result: 0 pass, 1 fail, 2 error, 3 inconclusive, 4 skipped.

## Setup (WSL2 Ubuntu 24.04)

```bash
sudo bash env/setup.sh                 # the chip tools: iverilog 12, verilator 5, yosys 0.33, sby, z3, cocotb 2.1.0
sudo bash env/setup_agents.sh          # only to use AI programs instead of an open session: node 22 and two agent CLIs
make versions                          # lists what is installed
```

- **Keep projects on WSL's own disk** (`~/...`), not under `/mnt/c`: the same command took 0.05 s there and 1 to 1.5 s on `/mnt/c`, sometimes far longer. For a folder that has to stay on
  `/mnt/c`, run `git config --global --add safe.directory <folder>` once.
- **AI programs** have to be installed inside Linux and logged in once. Copy `flow/tiers.toml` to `~/.config/agentflow/tiers.toml` and edit it to say which ones you have.
- **Physical design** (`make pd`) needs Docker Desktop running.

## Working on the tool itself

- `make selftest` tests the whole tool in under a minute, without AI. `make agents-check BLK=t1-uart` shows which worker each role would get, and that no model is named outside `flow/tiers.toml`.
- What was tried, kept and dropped: [ideas/](ideas/README.md).
- [spec/](spec/agentflow-build-spec.md) is the plan for comparing ways to run agents on the test block `t1-uart`. No agent role runs on it until Pranav says go.
