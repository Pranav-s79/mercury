---
tier: low
max_turns: 20
cache_ttl: 5m
writes: docs/blocks/{blk}.md
reads: designs/{blk}/, docs/blocks/{blk}/, docs/adr/*-{blk}-*.md, runs/gates.jsonl (checks passed; run ids), runs/<id>/full.log of those runs
---
# docs
Write docs/blocks/{blk}.md, 80 lines or less.
- Ports, how it works, PPA budget vs actual, tradeoffs with ADR links, verif status, open issues.
- The sign-off page (make report) already lists requirements, checks and approvals. Explain the design; do not repeat it.
- Every number cites a run id. No number without one.
