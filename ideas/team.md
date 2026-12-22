# Several people, one project

Status: built, Dec 22 2026 (`flow/team.py`). How it works for a user: [guide, section 12](../docs/HOW-IT-WORKS.md#12-several-people-at-once). Checked by `tests/test_team.py`,
`tests/test_team_safety.py`, one review by an agent told to break it, and one trial with two AI sessions playing two people. No real team has used it yet.

## Decision
One person per block at a time, different people on different blocks, everything through the team's normal git remote. No server, no database, no extra account.

| Question | Chosen | Why not the other |
| --- | --- | --- |
| Where to keep who has what | a small commit under `refs/agentflow/` in the shared repository | a file in the project would cause merge conflicts, and is only seen after a pull; a server is one more thing to run |
| Two people take a block at once | each marker builds on the last one, so git's own rule lets one push win | a lock file with a time limit: clocks differ, and a holiday is longer than any limit |
| Someone lost a block and pushes anyway | work and marker are pushed together, all or nothing | trusting the tool on each machine |
| Notes numbered twice (`DEC-7`) | cannot happen in one block, since one person has it | random ids are hard to talk about |
| Shared files | none: one file per block for state, signatures and logs, one per lesson | git's `merge=union` setting, because GitHub's merge button ignores it |
| Change for somebody else's block | goes to them; a named owner's goes in, anybody else's waits for a yes | changing it directly under their hands |
| "It passed on my machine" | `make recheck` runs everything again on GitHub | trusting a committed result |
| How others get the tool | clone it once, the project remembers the version | copying the scripts into every project, which puts our code in everyone's history |

## What the review broke, and what holds now
14 bugs, each reproduced, fixed and kept as a test. The ones that mattered most:

| Broken | Now |
| --- | --- |
| A forged marker could empty a file on a teammate's machine | every field is checked before use |
| Four copies with the same name could all hold one block | each marker is unique |
| Someone who had just lost a block could still push over the new holder | a push only builds on the marker it looked at |
| Yes to a colleague's new spec wiped the holder's own unshared lines | the two are merged; where they clash, a person decides |
| Work on a lost block left with the next block's share | the share is refused and names the files |
| `recheck` accepted "passed" for checks that had been skipped | skipped is not passed |
| On Windows, git rewrote line endings and every file looked changed | the project fixes its line endings |

## What the trial changed
Two AI sessions, two people played by the author, two small connected blocks, one change to the connection halfway.

TRIAL

## Limits
- The GitHub job has only been run by hand on a clean copy, never on GitHub itself.
- Names come from git and can be faked, unless the lead turns on review by code owners on GitHub.
- One agent at a time per folder. Two blocks at once on one machine need two clones.
- No budget per person or for the whole project, only per block.

## Sources
Partly read as search summaries: [git push](https://git-scm.com/docs/git-push) · [code owners](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners) ·
[union merges on GitHub](https://github.com/orgs/community/discussions/9288) · [OpenTitan stages](https://opentitan.org/book/doc/project_governance/development_stages.html) ·
[project files that run commands](https://research.checkpoint.com/2026/rce-and-api-token-exfiltration-through-claude-code-project-files-cve-2025-59536/)
