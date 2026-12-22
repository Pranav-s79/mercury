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
- Write designs/{blk}/contract.json: ports, parameters, frame/timing rules, reset behaviour, and under `ppa` the limits from constraints.toml.
  Leave out any status: whether it is signed is recorded elsewhere.
  `top` is the module's name, from constraints.toml; no port may have the same name. `ports` is a list of {"name", "dir", "width"}: dir is in, out or inout; width is a number or arithmetic on the parameters.
  `parameters` is {"NAME": {"default": n, ...}}. `rules` is a list of {"id": "R1", "text": ...}: one testable requirement each, reset
  and timing included. Everything a designer or tester must know is in the contract; after signing they work from it, not the spec.
- Write designs/{blk}/ref/model.py: a cycle-level Python reference model (no simulator imports). Running the file checks the model itself;
  make ref does that. Its docstring says how to call it: the test writer works from that.
- Log every ambiguity in docs/blocks/{blk}/issues.md as SPEC-n with the spec line and the reading you chose. Never resolve one silently, and leave it [open]: the signature closes it.
- Done when make ref BLK={blk} exits 0; then stop. The owner reads the contract and your SPEC readings, and signs.
