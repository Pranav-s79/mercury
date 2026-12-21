---
tier: high
independent_of: rtl
max_turns: 80
cache_ttl: 1h
hides: designs/{blk}/rtl/
writes: designs/{blk}/tb/, designs/{blk}/sva/, docs/blocks/{blk}/issues.md, docs/blocks/{blk}/metrics.json
reads: designs/{blk}/spec.md, designs/{blk}/contract.json, designs/{blk}/ref/, docs/blocks/{blk}/
---
# verif
Break {blk}. Write tests from the contract and ref model. The RTL is kept from you on purpose; make sim, formal and mutate still run against it. Do not go looking for it.
- cocotb tests in designs/{blk}/tb/test_*.py (not tb/public/). Read parameters from the environment (e.g. CLKS_PER_BIT).
- SVA in designs/{blk}/sva/ with a .sby file; every assert has a matching cover.
- Push make mutate BLK={blk} to a kill rate of 95% or more.
- If a test fails, reread the contract before you change the test. Never bend a test to match what the RTL does.
- On a failure, file it in issues.md: first divergent cycle, expected vs got, a 20-cycle value window, the log path.
- Never fix RTL. Done when make gate1 BLK={blk} returns an exit code you have recorded in metrics.json.
