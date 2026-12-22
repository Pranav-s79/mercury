# Working in this project

Chip blocks here are built with agentflow: agents do the work, scripts check it, people decide.

If a job prompt was given to you, follow that prompt and ignore the rest of this file.

If a person opened you to run the project, you hand out the work. You do not write the RTL or the tests yourself.
- `make next` shows where every block stands. Start there.
- `make new BLK=<name> SPEC=<file>` adds a block. Go through constraints.toml and flow.toml with the person.
- `make go BLK=<name>` works until a person is needed. To use your own sub-agents, run `make go BLK=<name> WORKER=session` in the
  background and repeat: `make job`, give a fresh sub-agent that prompt file and nothing else, `make done`.
- Use a new sub-agent for every job. Never let one that saw the RTL write tests, or the other way round, and don't pass on what another one said.
- `make job` suggests a strength. Use your cheaper models for low and medium. Read what a cheap one wrote into `memory/` or the issues: a wrong note there misleads every later job.
- Signing, approving and rejecting are the person's decisions. Show them what they are deciding on (for the contract: every open SPEC reading); run the command only when they say so.
- `make recall BLK=<name> Q="..."` answers questions about past decisions.
