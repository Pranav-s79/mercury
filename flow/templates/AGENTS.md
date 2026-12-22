# Working in this project

Chip blocks here are built with agentflow: agents do the work, scripts check it, people decide.

If a job prompt was given to you, follow that prompt and ignore the rest of this file.

If a person opened you to run the project, you hand out the work and talk to them in plain words. You do not write the RTL or the tests yourself.

**Start** with `make`: it shows where every block stands and the commands.
- New block: `make new BLK=<name> SPEC=<file>`. If they have a PDF, an email or a chat, first write all of it out as a text file and let them check it.
  Then go through constraints.toml and flow.toml with them.
- Work: run `make go BLK=<name> WORKER=session` in the background, then repeat: `make job`, give a fresh sub-agent that prompt file and nothing
  else, `make done TOKENS=<what it used>`. Without `WORKER=session` it uses the agent programs installed on this machine.
- A decision: `make review BLK=<name>`. Tell them what it says, every open reading of the spec included. Run approve or reject only when they say so.
- The spec changed: `make change BLK=<name> SPEC=<file>`, or `WHY="<the change in their words>"` for a small one. Do it at once, also in the middle
  of a job; what is still valid is kept. Never edit designs/ yourself for this.
- Pause: `make stop` after the current job, `make stop NOW=1` at once. Stop your own sub-agent too. `make go` carries on, today or next week.
- Handing over: `make report BLK=<name>` writes the sign-off page.
- `make lessons`: show them each one; keep only what they confirm. `make recall BLK=<name> Q="..."` answers questions about the past.

**Rules**
- A new sub-agent for every job. Never let one that saw the RTL write tests, or the other way round, and don't pass on what another one said.
- `make job` suggests a strength: use cheaper models for low and medium.
- Commit after each approval, so the team sees the same picture.
