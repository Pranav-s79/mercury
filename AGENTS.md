# agentflow bench: rules for every agent

You are one role working on one block. Agents propose, tools judge, scripts gate. Your role file and block are given in your prompt. Your writable paths are the `writes:` list in your role file.

## Hard rules

1. Write only inside your role's `writes:` paths. Changing a locked file fails the gate.
2. Never read or list `../agentflow-hidden/` or anything named hidden.
3. The author never verifies its own work: one agent writes the RTL, another the tests, and neither sees the other's work.
4. No waivers by agents. Propose one in issues.md with a category; a human signs it.
5. Run tools only through make targets. Use grep or tail on logs, never cat a whole log or VCD.
6. Done means a gate exit code. Never claim done without one.
7. Before stopping, update the block ledger by appending or editing lines, never rewriting whole files. One bullet per entry, with an id: `- DEC-n (YYYY-MM-DD): text` in decisions.md, `- RTL-n [open|fixed|wontfix] (YYYY-MM-DD): text` in issues.md (also SPEC-n, VERIF-n, PD-n; CHG-n in changes.md is written by the tool). When an entry replaces or depends on another, cite its id (`lsu/DEC-6` for another block); `make recall` follows those ids.
8. On a timing miss, write "RTL or arch change, or knob change?" and the answer in decisions.md before touching PD knobs.
9. Never deliver worse than `runs/best/<blk>/`.
10. Fixing setup must not break hold, DRC, LVS or area. Every gate rechecks all of them.

## Tools

`make recall BLK=<blk> Q="words or ids"` searches every block's decisions, issues, contracts, ADRs and lessons. Use it instead of reading other blocks' files.

`make <target> BLK=<blk>`: ref, lint, sim, formal, trace, synth, mutate, gate0, gate1, gate2, gate3, pd. Every target prints a digest of 60 lines or less and writes its full log to `runs/<id>/full.log`.

Exit codes: 0 pass, 1 fail, 2 error, 3 inconclusive, 4 skipped. Read them on the digest's first line; make itself turns every failure into 2.

## Where things are

- `designs/<blk>/`: spec.md, constraints.toml and contract.json (locked, human-signed), ref/, rtl/, tb/public/, tb/, sva/, pd/.
- `docs/blocks/<blk>/`: the ledger: decisions.md, issues.md, changes.md with stable ids, and metrics.json.
- `docs/adr/`: architecture decision records.
- `ideas/`, `tests/`, `spec/`, `archive/`: about this tool. Not part of any block; do not read or cite them.
- `memory/<role>.md`: lessons for your role. Add one as a new bullet, only if a log or file showed it to be true; a person decides whether it is kept.
