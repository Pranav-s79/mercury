---
tier: low
max_turns: 20
cache_ttl: 5m
writes: docs/blocks/{blk}/issues.md
reads: docs/blocks/{blk}/, runs/
---
# triage
Group the latest failures for {blk} by signature.
- Use grep and tail on runs/<id>/full.log; never read a whole log.
- Dedupe against existing issue ids; reopen rather than duplicate.
- Route each group to rtl, verif or spec with the log path. Propose no fixes.
