# How agentflow works

Read this once from top to bottom and you know the whole tool. The [README](../README.md) is the short version with the commands. How it is built inside, with pictures, is in
[architecture.html](architecture.html): open that file in a browser.

1. [The idea](#1-the-idea)
2. [The journey of one block](#2-the-journey-of-one-block)
3. [A real example](#3-a-real-example)
4. [What you do](#4-what-you-do)
5. [How one job runs](#5-how-one-job-runs)
6. [How work is judged](#6-how-work-is-judged)
7. [What gets redone when something changes](#7-what-gets-redone-when-something-changes)
8. [Stopping, crashing, carrying on](#8-stopping-crashing-carrying-on)
9. [A new spec in the middle](#9-a-new-spec-in-the-middle)
10. [What agents remember](#10-what-agents-remember)
11. [Blocks that belong together](#11-blocks-that-belong-together)
12. [Several people at once](#12-several-people-at-once)
13. [Every file and who writes it](#13-every-file-and-who-writes-it)
14. [Settings](#14-settings)
15. [What protects you, and what does not](#15-what-protects-you-and-what-does-not)
16. [What it cannot do](#16-what-it-cannot-do)
17. [Words used here](#17-words-used-here)

## 1. The idea

You give it a written spec for a chip block. It gives you RTL, tests, and a page that shows what was checked and who accepted it.

Three parties do the work, and none of them can do another's part:

| Who | Does | Cannot |
| --- | --- | --- |
| AI agents | write the contract, the RTL, the tests, the docs | approve anything, or say that something passed |
| Scripts | run the real chip tools and decide pass or fail | change a design |
| People | sign the contract, accept results, change the spec | be skipped at the signature |

An agent saying "done" counts for nothing here. Only the exit code of a script counts.

## 2. The journey of one block

```
 your spec ──► spec ──► SIGN ──► arch ──► rtl ──► tests ──► verify ──► synth ──► pd ──► docs
              agent     you     agent    agent   another    scripts   scripts   agent   agent
                                 │you             agent       │you              │you
                                                              │
                          a check fails: triage finds whose fault it is, and that agent gets it back
```

`│you` marks where it waits for you unless you change that (see [settings](#14-settings)). The signature can never be left out.

| Stage | Who | Gets | Leaves behind | Checked by |
| --- | --- | --- | --- | --- |
| `spec` | spec agent | your spec and the limits | `contract.json`: every port, and every requirement as its own numbered line (R1, R2, ...). `ref/model.py`: a small Python model that behaves the way the block should. A list of everything in your spec that was unclear, with the reading it chose | the ports and rules are well formed, and the model passes its own test |
| `sign` | you | the contract and that list | your signature: a fingerprint of the spec, limits, contract and model | from here on, any change to those files is noticed |
| `arch` | architecture agent | the contract | one page that compares at most two ways to build it, with size estimates, and picks one | you read it |
| `rtl` | RTL agent | the contract and the chosen design | the RTL | lint must be clean and the ports must match the contract |
| `tests` | a different agent | the contract and the model, never the RTL | simulation tests and formal checks | the next stage |
| `verify` | scripts | everything | a result per check | gate G1, see [section 6](#6-how-work-is-judged) |
| `synth` | scripts | the RTL | the size in cells | gate G2 |
| `pd` | PD agent | the RTL and the clock target | a layout, tried with at least 3 seeds | gate G3 |
| `docs` | docs agent | the results | one page about the block; every number names the run it comes from | nobody; the sign-off page is written by script |

**Why two agents for RTL and tests.** An agent that tests its own RTL tests what it built, not what you asked for. So the test writer never sees the RTL and the
RTL writer never sees the tests: the files are moved out of the way while the other one works. The studies behind this are in [ideas/two-agents.md](../ideas/two-agents.md).

## 3. A real example

A decoder for a rotary knob, done by real agents on December 21 ([full notes](../ideas/trial.md)).

| Step | What happened | Tokens |
| --- | --- | --- |
| Contract | 10 unclear lines found in a one-page spec, for example "what counts as the first position after reset?" | 60,546 |
| Architecture | two designs compared, the smaller one picked | 62,415 |
| RTL | right the first time | 61,790 |
| Tests | 10 tests and a formal check, in two rounds | 175,763 |
| Sorting out one failure | sent to the right agent | 67,508 |
| Synthesis | 100 and 165 cells, limit 1,200. No AI involved | 0 |
| Docs | one page | 69,820 |
| **Total** | 7 agents | **497,842** |

Then the "customer" sent a new spec with one more input. The contract got 4 new requirements, the architecture was kept, and only the RTL and tests were extended:
317,792 tokens. Afterwards 9 bugs were planted by hand and the tests caught all 9. One small block, so take these as an example and not as an average.

## 4. What you do

Most of the time you talk to the AI session you have open: "run the fifo block". It reads the project's `AGENTS.md` and runs the commands below for you, and it
may only approve something after you said yes. You can also type every command yourself.

| Moment | Command | What you see |
| --- | --- | --- |
| Start | `make new BLK=fifo SPEC=fifo.md` | a folder `designs/fifo/`. Fill in the limits in `constraints.toml` |
| Work | `make go BLK=fifo` | it runs stage after stage until it needs you |
| Look | `make` | one line per stage for every block: done, ready, waiting for you, stuck |
| Decide | `make review BLK=fifo` | exactly what you are asked to accept, on one screen |
| | `make approve BLK=fifo` | recorded under your git name. If a check was skipped you must say why that is fine (`WHY=`) |
| | `make reject BLK=fifo WHY="too big"` | the stage is redone, and the next agent reads your reason |
| Change | `make change BLK=fifo SPEC=new.md` | see [section 9](#9-a-new-spec-in-the-middle) |
| Stuck | `make retry BLK=fifo` | three more tries, after you changed something |
| Finish | `make report BLK=fifo` | the sign-off page: READY, or what is still missing |

**The signature is the most important minute of the whole run.** Both agents work from the contract, so a mistake in it gets built and tested faithfully. The
review shows every port, every requirement, every limit (with a mark on those nobody has changed from the starter value) and every unclear line with the reading chosen. An agent cannot
settle such a line itself: whatever it writes, you see it until you have signed it.

## 5. How one job runs

`make go` decides *what* is next (`flow/orchestrate.py`). `flow/dispatch.py` then runs *one agent on one job*, always in the same steps:

1. **Read the role.** `flow/roles/rtl.md` and its sisters say what the agent has to do, which files it may write, which are hidden from it, how strong a worker it needs, and which check it must pass.
2. **Pick a worker.** Each role asks for high, medium or low strength. Your own settings file lists which AI programs you have for each. The first usable one gets the job. A job moves up
   a level when it is too big for the worker, or when the worker ran out of room last time. RTL also moves up after two different versions failed the checks.
3. **Write the prompt.** 1,000 to 2,500 tokens for a normal block:
   - the rules, the role and the limits (the same bytes every time, so the AI provider can cache them);
   - a summary of what is on record about this block: open issues first;
   - what changed since this role last did the job, as a difference;
   - which check failed last and where its log is;
   - lessons you kept for this role.
4. **Hide** what it must not see. The files go to `runs/.hidden/` and come back afterwards, also after a crash.
5. **Run it** in a fresh session. No agent carries its conversation into the next job.
6. **Check its borders.** Every file it changed outside its own area is put back, with a copy kept in `runs/<id>/reverted/`, and the job has failed.
7. **Check its work** with a script: lint for RTL, the model's own test for a contract, and unique, existing numbers in its notes.
8. **Write it down:** one line in `flow/log/<block>.jsonl` with worker, tokens, time and result.

**Two kinds of worker, same steps.** Either an AI program installed on your machine, or the AI session you already have open (`WORKER=session`). In the second case `make job` names the
prompt file and says what happened since the last job (what failed, who asked for a change), the session gives the file to a fresh helper of its own, and `make done` hands the result in. While a job is out, nobody can approve or sign, so a helper cannot do it either.

## 6. How work is judged

Every check is a real tool with a script around it. Each has five possible answers: 0 pass, 1 fail, 2 error (the check itself broke), 3 inconclusive, 4 skipped.

| Check | Tool | Question it answers | Fails when |
| --- | --- | --- | --- |
| `ref` | Python | Does the contract make sense? | a port has no width or is called like the module, a rule has no id, the model fails its own test |
| `lint` | Verilator, Yosys | Is the RTL clean, and does it have the ports you signed? | any warning, or one port of a different width |
| `sim` | Icarus and cocotb | Does it do what the tests say, at every parameter set? | one test fails |
| `formal` | SymbiYosys | Is it true for *every* input, not only the tested ones? | a counterexample, or a situation the proof never reaches |
| `trace` | script | Is every requirement tested? | a requirement no passing test names, or a test that names one that is gone |
| `mutate` | script | Would the tests notice a bug? | fewer than 95% of the bugs planted in the RTL are caught |
| `synth` | Yosys | Is it small enough, and real hardware? | too many cells, a latch, a missing module |
| `pd` | OpenROAD (ORFS) | Does the layout meet timing, area and rules? | one seed misses. Results of older RTL, settings or clock do not count |

They are grouped in gates. A later gate runs only when the one before it is accepted, and every gate first checks that the signed files are untouched.

| Gate | Checks |
| --- | --- |
| G0 | signature, contract |
| G1 | signature, lint, sim, formal, trace, mutate |
| G2 | signature, synth |
| G3 | signature, pd on at least 3 seeds |

**Planting bugs** (`flow/mutate.py`) works like this: change one thing in the RTL, for example `==` to `!=`, and run the tests. If they still pass, the tests are blind there. Some changes
make no difference to the outside at all. Those are proved identical by formal and not counted, so 95% is fair and nobody needs to ask for an exception.

**When a gate fails,** no person has to look yet:

| What failed | Who gets it |
| --- | --- |
| lint or synth | the RTL agent |
| only trace or mutate | the test writer: the design works, the tests are too weak |
| a test or a proof | the triage agent reads the log first and says whose fault it is, because a wrong test must not bend good RTL |
| the signature, or the contract itself is the problem | you |

An agent that finds the signed contract wrong writes that down with what it proposes, and all work on the block waits. `make review` shows it: yes goes on, no sends it back to the spec agent.

After 3 rounds without a pass it stops and says "stuck", so it cannot burn tokens all night.

**What the agent sees of a log.** Tools print thousands of lines. `flow/digest.py` keeps the full log in `runs/<id>/full.log` and shows at most 60 lines: the result, the first error with its
surroundings, and the end.

## 7. What gets redone when something changes

Every finished stage stores a fingerprint of the files it was based on. When one of those files changes, the fingerprint no longer fits and the stage is due again. Nothing else decides this, so it
does not matter who changed the file or how.

| You change | Done again | Kept |
| --- | --- | --- |
| a limit, like the maximum size | architecture looks again, the checks rerun | RTL, tests |
| the behaviour, or a port | contract, architecture, RTL, tests, checks | everything in them that still fits: the agents get the difference and their own earlier files |
| only wording in the spec | the contract is looked at again, the checks rerun | architecture, RTL, tests |
| the RTL, by hand | the checks | your RTL |
| a child block's RTL | the checks of the parent | the parent's own RTL and tests |

If you know that a stage is still right although something under it changed, `make approve BLK=x STAGE=arch WHY="..."` keeps it. Files you wrote yourself are never overwritten without asking.

## 8. Stopping, crashing, carrying on

- `make stop` ends after the current job. `make stop NOW=1` ends at once. Ctrl-C and closing the terminal do the same as `NOW=1`.
- Half-done work stays. The next agent is told "your last run was stopped partway, check what is there".
- After a crash or a power cut the next command brings hidden files back, ends an agent that is still running on its own, and logs the job as stopped.
- `make go` always carries on, today or next month, because everything it needs is in files.

## 9. A new spec in the middle

`make change BLK=x SPEC=new.md` for a new document, or `WHY="it must also count down"` for one sentence. It works at any moment, also while an agent is busy: that job is stopped first.

1. The request gets a number (CHG-1) with your name and the date in `docs/blocks/x/changes.md`.
2. The spec agent updates the contract for this change and nothing else.
3. You see only the difference and sign it. That is revision 2. Every signed revision is kept in `flow/signed/x/`.
4. The stages that depended on the changed part run again, as in [section 7](#7-what-gets-redone-when-something-changes).

## 10. What agents remember

An agent starts empty each time, which keeps it cheap and keeps old mistakes out. What it needs to know lives in files:

| What | Where | How it reaches an agent |
| --- | --- | --- |
| Decisions, issues and changes of a block, each with a number: `DEC-3`, `RTL-1`, `CHG-2` | `docs/blocks/<blk>/` | a summary in the prompt, at most 6,000 characters, open issues first |
| The same for all other blocks | the same place | the agent searches: `make recall BLK=x Q="reset polarity"`, at most 3,000 characters back |
| Lessons about how to work | `memory/` | in the prompt of that role, but only the ones **you** kept |

- **Search, not a graph.** `flow/membank.py` builds a search index from the files each time, so it can never be out of date. When a decision replaced an older one, the search shows both together.
  On 60 test questions it finds 54 answers; `make selftest` checks that this does not get worse.
- **Lessons wait for you.** In the first trial an agent wrote down a "lesson" that was false. So a new lesson goes to `make lessons`, and no agent reads it until you keep it.
- **Where the tokens go.** Most of the cost of a job is the agent rereading its own conversation. That is why logs are cut to 60 lines, agents start with six tools only, and each job gets a new agent.
  The measurements are in [ideas/context.md](../ideas/context.md).

## 11. Blocks that belong together

**A block with others inside.** List them as `children` in the parent's `constraints.toml`. The parent waits until all children are verified. Its RTL is written by the integrator, who sees only
the children's contracts. Every check then uses the children's real RTL, so two swapped wires are caught. When a child changes, the parent is checked again.

**Blocks next to each other.** List them as `neighbours`. When a neighbour signs a contract with other ports, your block asks you: does it still fit? `make review` shows the difference. You approve, or
say what has to change. Until then your block does not count as signed. Your signature keeps a copy of the ports you agreed to, so this cannot be missed.

## 12. Several people at once

One person per block, as many blocks at once as you like. Everybody has their own copy of the project and shares through one GitHub repository.
Tried with two AI sessions on two connected blocks, with a change to the connection halfway: [what happened](../ideas/team.md#what-the-trial-changed).

**Setting it up.** One person runs `make team LEAD=@their-github-name` in the project, commits and pushes. The others clone it and run `python3 <agentflow>/flow/init.py project .` once.

**A normal day**

```
 ana                                   GitHub                              bo
 make go BLK=uart  ── reserves uart ──►  uart: ana                          make go BLK=uart
                                                                            "ana has uart since 09:12"
                                                                            make go BLK=fifo  ► fifo: bo
 make share BLK=uart ── files, state ─►  uart: free
                                                                            make sync   (gets uart)
```

| Command | What it does |
| --- | --- |
| `make` | also shows who has which block, what others ask for, and whether you are behind |
| `make go`, `approve`, `reject`, `change`, `retry` | reserve the block for you first, after getting the newest version. Refused if someone else has it |
| `make share BLK=x` | commits this block's files, merges what others shared, pushes, and frees the block. `KEEP=1` pushes and keeps it |
| `make sync` | gets what others shared |
| `make take BLK=x` | reserves without starting work. With `WHY="ana is on holiday"` it takes the block over |

**How the reservation works.** It is a tiny marker on GitHub, not a file in your project, so it never causes a merge conflict. Each marker builds on the previous one. If two people take a block in the same
second, GitHub accepts one and refuses the other. If your block was taken over, your next push is refused as a whole. Your files stay on your machine and you are told who has it and why.

**A change for a block somebody else has.** `make change` sends it to that person. Who you are decides what happens:

| You are | What happens |
| --- | --- |
| named as `owner` of the block, like a lead | their `make go` takes the change in after the current job. Whoever signs still sees what changed |
| anybody else | it waits for their yes or no in `make review`, and work goes on meanwhile. After a no, `make` shows you the reason |

If the block changes hands in between, the new holder gets the request.

A new spec document goes on top of what others wrote in the spec meanwhile. If both changed the same lines, nothing is changed and you are asked to put the two together
(`make change SPEC=<combined file> ASK=<id>`). The spec as it was before is kept in `runs/spec-<blk>-before.md`.

**Nobody starts from an old version without knowing it.** Before you work on a block, the tool checks that you have the newest shared work on it, even if it sits on another branch or in a
pull request. If not, it stops and says where that work is. With `WHY=` you can go on without it.

**Nothing is shared by accident.** `make share` commits only the files of that block and names the ones it left out. Commits you made yourself go along, as with any push, unless they
change a block that somebody else has by now: then nothing is pushed and you see which files.

**"It passed on my machine"** is checked again. `make team` adds a GitHub job that runs `make recheck` on every pull request: it takes everything on record as passed and runs those checks on GitHub's own machine.
A check that was skipped does not count as passed. The layout is not made again, only its numbers are checked. It also refuses a decision by someone who is not an owner of the block.

**The lead stays in control** through three things that build on each other:
1. `owner = ["ana", "bo"]` in a block's `flow.toml`: only they can run it or decide. This goes by git name, so it prevents accidents, not cheating.
2. Protect the main branch on GitHub: nothing gets in without a pull request and a passing `recheck`.
3. With `LEAD=` set and "Require review from code owners" on, a new signature, a changed owner or a changed stop point also needs the lead's approval on GitHub. This one cannot be talked around.

**A newer version of the tool.** The project remembers which version of agentflow it uses, and `make` says so when yours is another one. To move everybody: get the new version, run `make team` again, share.

**Two blocks at once on one machine:** use two clones. One folder runs one agent at a time, because the border check could not tell two agents apart.

## 13. Every file and who writes it

### In your project

| Path | What | Written by |
| --- | --- | --- |
| `designs/<blk>/spec.md` | what you want | you, through `make new` and `make change` |
| `designs/<blk>/constraints.toml` | top module, sizes to test, limits, children, neighbours | you |
| `designs/<blk>/flow.toml` | how far agents may go on this block | you |
| `designs/<blk>/contract.json`, `ref/` | the exact version of the spec, and the model | spec agent, then signed |
| `designs/<blk>/rtl/` | the design | RTL agent (integrator for a parent) |
| `designs/<blk>/tb/`, `sva/` | tests and formal checks | test writer. `tb/public/` is for tests you write yourself; those are signed too |
| `designs/<blk>/pd/` | layout settings (`config.mk`) and results (`metrics.json`). Your own clock file `constraint.sdc`, if the clock is not a port called `clk` | PD agent; the clock file only you |
| `docs/blocks/<blk>/decisions.md`, `issues.md` | numbered notes | agents and `make reject` |
| `docs/blocks/<blk>/changes.md`, `metrics.json` | change requests, and the numbers of each gate | scripts only |
| `docs/adr/` | one page per architecture choice, `0001-<blk>-...`. Two people can both get number 1; the block's name tells them apart | architecture agent |
| `docs/signoff/<blk>.md` | the sign-off page | `make report` |
| `flow/state/<blk>.json` | where the block stands | scripts only |
| `flow/lock/<blk>.json`, `flow/signed/<blk>/` | the signature, and a copy of each signed revision | `make approve` at the signature |
| `flow/log/<blk>.jsonl` | one line per agent job | scripts only |
| `memory/<role>.md`, `memory/lessons/` | lessons | you; agents only propose |
| `runs/` | logs, prompts, last good copies. Stays on your machine, not in git | scripts |
| `agentflow.toml` | project settings | you |

One file per block or per lesson everywhere, so two people on two blocks never change the same file.

### In the tool

| Path | What it does |
| --- | --- |
| `Makefile` | every command; each line calls one script |
| `flow/orchestrate.py` | decides what is next, runs it, records it; approve, reject, change, stop, recheck |
| `flow/dispatch.py` | runs one agent on one job ([section 5](#5-how-one-job-runs)) |
| `flow/session.py` | hands jobs to the AI session you have open |
| `flow/gate.py` | runs the checks of a gate and adds up the result |
| `flow/sim.py` | ref, lint, sim, formal, trace, synth |
| `flow/mutate.py` | plants bugs and counts how many the tests catch |
| `flow/digest.py` | turns a long log into 60 lines |
| `flow/lock.py` | signatures and revisions |
| `flow/team.py` | reserving, sharing, passing on changes |
| `flow/membank.py` | block summaries and search |
| `flow/lessons.py` | keeps lessons waiting for you |
| `flow/report.py` | the review screen and the sign-off page |
| `flow/init.py`, `flow/templates/` | sets up a project, a block, a team |
| `flow/common.py` | paths, exit codes and small helpers the others share |
| `flow/roles/` | one page of instructions per kind of agent |
| `flow/tiers.toml` | which AI programs exist, by strength. The only file that names a model |
| `env/` | installs the chip tools, in fixed versions |
| `tests/` | tests of the tool itself: `make selftest`, under a minute, no AI and no tokens |
| `ideas/` | what was tried to make the tool better, what was dropped and why |
| `designs/t1-uart/`, `spec/` | the test block and plan for comparing ways to run agents |

## 14. Settings

**`designs/<blk>/flow.toml`: how far agents may go.** Every line is optional. A typo is an error, so a stop point cannot vanish by accident.

| Setting | Default | Meaning |
| --- | --- | --- |
| `owner` | anyone | git names that may run this block and decide |
| `ask` | arch, verify, pd | wait for a person after these. `[]` means only the signature |
| `stop_after` | none | never go past this stage |
| `skip` | nothing | leave stages out, for example `["pd"]`. The sign-off page says so |
| `verif` | `after_rtl` | `with_rtl` writes the tests before any RTL exists |
| `max_rounds` | 3 | tries before it stops and asks |
| `budget_tokens` | none | stop before the next job once this many are used |

**`agentflow.toml`: the project.** `independence = "family"` insists that tests come from another maker's model than the RTL; `"agent"` (the default) only prefers it. `team = "origin"` turns on [several people](#12-several-people-at-once).

**`~/.config/agentflow/tiers.toml`: your AI programs.** Personal, copied from `flow/tiers.toml`. A project can never supply one, because that would let a project run commands on your machine.

| Field | Meaning |
| --- | --- |
| `cli`, `cmd` | the program and how to call it. `{model}` and `{max_turns}` are filled in |
| `model`, `needs_model`, `model_args` | which model. Empty means the program's default |
| `family` | a letter per maker, so tests can come from another one |
| `context` | how many tokens it can hold. A job that fills over half goes to a bigger one |
| `key_env` | the environment variable with its key; skipped when that is not set |
| `usage` | how to read its token report: `single-json`, `events`, or leave out |
| `prompt_as_arg` | give the prompt as an argument, not on standard input |

Any program that takes a prompt can be a worker, a local model included.

## 15. What protects you, and what does not

| Risk | Protection | Limit |
| --- | --- | --- |
| An agent says "done" and it is not | scripts decide | they decide what they check; see the next section |
| An agent changes the spec, a limit or a test to get a pass | border check after each job, and the signature check in each gate | |
| An agent approves its own work | refused while any job is out | |
| The test writer copies the RTL's mistakes | separate agents, files hidden | both read the same contract, so a mistake there passes. That is why you sign it |
| An agent goes looking for hidden files | told not to, and the project's settings refuse it | it is moved away, not locked away. An agent set on cheating could find it |
| A false "passed" in a shared project | GitHub runs the checks again | needs a protected main branch |
| Someone decides under another name | with code owners on, GitHub asks the real account | without it, names are taken from git and can be faked |
| A shared project runs something on your machine | workers come only from your own settings, and what others write in reservations and requests is checked before use | the project's Makefile, RTL and tests are code: working in a stranger's project runs them |

## 16. What it cannot do

- **Physical design** has been run by script on the two small finished blocks of the second trial, 3 seeds each: timing, design rules and area were met. No agent has tuned a layout yet, and no parent
  with its children has been laid out. Only the default parameters are laid out. There is no layout-versus-schematic check yet, so G3 ends at "inconclusive".
- **No code coverage and no clock-domain-crossing check.**
- **It is not certified** to any safety standard. It borrows habits from them: numbered requirements, a test for each, signed revisions, reasons for every skipped check.
- **An open AI session's helper** cannot be stopped by the tool. After `make stop NOW=1` the session has to stop it.
- **Token counts** in session mode are only as good as the number passed to `make done TOKENS=`.
- **The budget** is checked between jobs, so one job can go over it.

## 17. Words used here

| Word | Meaning |
| --- | --- |
| Block | one piece of the chip with its own spec, for example a FIFO |
| Contract | the exact, checkable version of your spec: ports, numbered requirements, limits |
| Role | one kind of agent: spec, arch, rtl, verif, triage, integrator, synth, pd, docs |
| Stage | one step on the journey of a block |
| Gate | a group of checks that must pass before the next stage |
| Round | one try to get through a gate |
| Revision | one signed version of the contract |
| Due | has to run (again) |
| Ledger | the numbered notes about a block in `docs/blocks/<blk>/` |
| ADR | architecture decision record: one page on what was chosen and why |
| Mutant | a copy of the RTL with one planted bug |
| Digest | the short version of a log |
