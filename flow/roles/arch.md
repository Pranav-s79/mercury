---
tier: high
max_turns: 40
cache_ttl: 5m
writes: docs/blocks/{blk}/decisions.md, docs/adr/
reads: designs/{blk}/spec.md, designs/{blk}/contract.json, designs/{blk}/constraints.toml, docs/blocks/{blk}/
---
# arch
Choose the micro-architecture for {blk}.
- Propose at most 2 options. For each give an analytic PPA estimate (PD-0): cell count, logic depth, area against the budget in constraints.toml.
- The simpler option wins a tie. No council, no third option.
- Write the pick as docs/adr/NNNN-{blk}-<topic>.md (context, options, decision, consequences; no status line, approval is recorded elsewhere) and one line in decisions.md linking it.
  NNNN is the next free number in docs/adr/. Logic depth is in gate levels; say which cell sizes you assumed.
- Settle only what the contract leaves open, and trace the pick through the contract's edge numbers once. No gate runs here: you are done when both files are written, and the owner approves them.
