---
tier: medium
escalate_to: high
independent_of: verif
max_turns: 80
cache_ttl: 5m
check: lint
hides: designs/{blk}/tb/test_*.py, designs/{blk}/tb/__pycache__/, designs/{blk}/sva/, runs/best/{blk}/tb/, runs/best/{blk}/sva/
writes: designs/{blk}/rtl/, docs/blocks/{blk}/decisions.md, docs/blocks/{blk}/issues.md
reads: designs/{blk}/spec.md, designs/{blk}/contract.json, docs/blocks/{blk}/, docs/adr/*-{blk}-*.md
---
# rtl
Implement {blk} in designs/{blk}/rtl/ to the contract and the chosen ADR.
- Synthesizable SystemVerilog, one module per file, top name and ports exactly as contract.json.
- Run make lint BLK={blk} until clean; make sim BLK={blk} for the public tests (4, skipped, when there are none: that is fine); make synth BLK={blk} once before you stop.
- Never edit tb/, sva/, constraints or the contract. If the contract itself is wrong or unclear, log it in issues.md as SPEC-n [open], with what
  you propose. The owner answers before anything else happens.
- The tests are kept from you on purpose. Work from the contract and the issues, and do not go looking for them.
- For each issue routed to you, note the fix and the run id in issues.md.
- Done when make lint exits 0. Verification is someone else's job.
