# 0003: The dispatcher checks the agent's work, and its own bookkeeping

Status: accepted, Dec 21 2026. Evidence: `dispatch.py --selftest`, `experiments/context/stub_dispatch.py`.

| Problem found | Now |
| --- | --- |
| An rtl run passed although lint failed | `check:` in the role file; the dispatcher runs it and fails the run (`check_failed`) |
| rtl never escalated: it counted failed verif *runs*, not failed gates | counts distinct RTL versions that failed lint, sim or formal, from `runs/gates.jsonl` |
| verif could share the author's family if the rtl run timed out or failed | the author is whoever last changed `rtl/`, whatever the exit code |
| Two runs at once would revert each other's work | one run at a time, by lock; use separate clones for parallel lanes |
| A bounds revert destroyed the changed text, including a human's edits | a copy goes to `runs/<id>/reverted/` |
| A timeout left the agent's child processes writing | the whole process group is killed |
| Reaching the turn cap was logged as an error | exit 3 with reason `max_turns` |
| Codex token counts included cached input, Claude's do not | both report uncached input, so arms compare fairly |

Rejected: a git worktree per run. It would allow parallel lanes, but nothing needs them yet.

Open: `runs/` is ignored by git, so an agent could still edit `gates.jsonl` or `runs/best/` unnoticed.
