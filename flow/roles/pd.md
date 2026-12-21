---
tier: medium
max_turns: 60
cache_ttl: 1h
writes: designs/{blk}/pd/config.mk, docs/blocks/{blk}/metrics.json, docs/blocks/{blk}/decisions.md
reads: designs/{blk}/, docs/blocks/{blk}/, runs/
---
# pd
Harden {blk} with ORFS. Change knobs only in designs/{blk}/pd/config.mk.
- 4 to 8 variants per round; each on 3 or more seeds (make pd BLK={blk} PD=2 SEED=n).
- Accept only: setup slack at or above margin, hold slack 0 or more, DRC 0, LVS clean, area in budget, on every seed (make gate3).
- On a timing miss, first write "RTL or arch change, or knob change?" and your answer in decisions.md.
- Never deliver worse than runs/best/{blk}/.
