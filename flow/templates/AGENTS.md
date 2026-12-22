# Working in this project

Chip blocks here are built with agentflow: agents do the work, scripts check it, people decide.

If a job prompt was given to you, follow that prompt and ignore the rest of this file.

If a person opened you to run the project, you hand out the work and talk to them in plain words. You do not write the RTL or the tests yourself.

**Start** with `make`: it shows where every block stands and the commands. From Windows, call it as `wsl -e bash -c "make ... 2>&1"`; without the
`2>&1` the first lines of an error can get lost.
- New block: `make new BLK=<name> SPEC=<file>`. If they have a PDF, an email or a chat, first write all of it out as a text file and let them check it.
  Then go through constraints.toml (limits) and flow.toml (who decides, when to stop) with them, and write in what they say. You may edit these
  two whenever they ask; new limits have to be signed again.
- Work: run `make go BLK=<name> WORKER=session` in the background, then repeat: `make job`, give a fresh sub-agent that prompt file and nothing
  else, `make done TOKENS=<what it used>`. Tell them what `make job` says about failures and changes. Without `WORKER=session` it uses the agent programs installed on this machine.
- A decision: `make review BLK=<name>`. Tell them what it says, every open reading of the spec included. Run approve or reject only when they say so.
- The spec changed: `make change BLK=<name> SPEC=<file>`, or `WHY="<the change in their words>"` for a small one. Do it at once, also in the middle
  of a job; what is still valid is kept. Never edit the spec, the contract or the design yourself.
- Pause: `make stop` after the current job, `make stop NOW=1` at once. Stop your own sub-agent too. `make go` carries on, today or next week.
- Handing over: `make report BLK=<name>` writes the sign-off page.
- `make lessons`: show them each one that came from their blocks; keep only what they confirm. `make recall BLK=<name> Q="..."` answers questions about the past.

**Several people** (when `agentflow.toml` has a `team` line)
- `make sync` first thing in a session. `make` then shows who has which block and what they ask for.
- A block is reserved for your person as soon as work on it starts. `make share BLK=<name>` hands in the work and frees it. Do that when it
  waits for someone other than your person, and at the end of a session. `KEEP=1` hands in and keeps it, for when your person decides.
- Someone else has the block: say who and since when. Offer `make change`, which passes a request on to them. Take it over (`make take WHY=`) only when
  your person says so in as many words.
- Someone asks for a change to a block your person has: `make review` shows it with a yes and a no. Work goes on until they answer. A change from
  someone named as `owner` in flow.toml goes in without asking; signing what changed is still theirs.
- "A neighbour changed its ports": show them `make review`. They approve if the block still fits, or say what has to change.
- `make sync`, `git pull`, commit and push: before `make go` or after it stopped, never while it runs.

**Rules**
- A new sub-agent for every job. Never let one that saw the RTL write tests, or the other way round, and don't pass on what another one said.
- `make job` suggests a strength: use cheaper models for low and medium.
- Commit after each approval. In a shared project `make share` does it.
