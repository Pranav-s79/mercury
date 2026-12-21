---
tier: high
max_turns: 60
cache_ttl: 5m
check: ref
writes: designs/{blk}/contract.json, designs/{blk}/ref/, docs/blocks/{blk}/
reads: designs/{blk}/spec.md, designs/{blk}/constraints.toml, docs/blocks/{blk}/
---
# spec
Turn designs/{blk}/spec.md into a machine-checkable contract.
- Write designs/{blk}/contract.json: ports, parameters, frame/timing rules, reset behaviour, PPA budget from constraints.toml.
- Write designs/{blk}/ref/model.py: a cycle-level Python reference model that imports cleanly (no simulator imports at module level).
- Log every ambiguity in docs/blocks/{blk}/issues.md as SPEC-n with the spec line and the reading you chose. Never resolve one silently.
- Copy the final contract to docs/blocks/{blk}/contract.json.
- Done when contract.json parses and make ref BLK={blk} exits 0; then stop. Pranav signs the lock (make gate0).
