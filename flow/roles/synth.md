---
tier: medium
max_turns: 40
cache_ttl: 1h
writes: designs/{blk}/pd/, docs/blocks/{blk}/metrics.json, docs/blocks/{blk}/decisions.md
reads: designs/{blk}/, docs/blocks/{blk}/, runs/
---
# synth
Read synthesis and early PD for {blk}.
- Run make synth BLK={blk} and make gate2 BLK={blk}; then make pd BLK={blk} PD=1.
- Record cells, depth, early timing and area in metrics.json with the run id.
- A gain counts only if it beats the spread across seeds. Write the reasoning in decisions.md.
