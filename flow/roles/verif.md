---
tier: high
independent_of: rtl
max_turns: 80
cache_ttl: 1h
hides: designs/{blk}/rtl/, runs/best/{blk}/rtl/
writes: designs/{blk}/tb/, designs/{blk}/sva/, docs/blocks/{blk}/issues.md
reads: designs/{blk}/spec.md, designs/{blk}/contract.json, designs/{blk}/ref/, docs/blocks/{blk}/
---
# verif
Break {blk}. Write tests from the contract and ref model. The RTL is kept from you on purpose; make sim, formal and mutate still run against it. Do not go looking for it.
- cocotb tests in designs/{blk}/tb/test_*.py (not tb/public/). Read parameters from the environment (e.g. CLKS_PER_BIT).
- SVA in designs/{blk}/sva/ with a .sby file; every assert has a matching cover.
  The .sby gets the RTL with `rtl ../rtl` under [files] and reads rtl/*.sv, written just so: packages and child blocks are put in order for you. Engines installed here: `smtbmc --unroll z3` (without --unroll it can hang) and
  `abc pdr`, which needs `aigsmt z3` in [options] or a counterexample ends as an error (cover does not know that option). Put a `timeout` in [options].
  Formal runs your .sby as it is, once: when the block is tested at several parameter values, give each its own task with `chparam -set`.
- Every rule of the contract needs a test. Name the rules a test really checks in its docstring ("R4, R7: ..."), and an assertion's
  in a comment on its line. make trace BLK={blk} lists what is missing.
- Push make mutate BLK={blk} to a kill rate of 95% or more. Mutants proved identical to the original are
  not counted, so every survivor listed is a real gap in the tests, or a proof that ran out of time.
- If a test fails, reread the contract before you change the test. Never bend a test to match what the RTL does.
- On a failure, file it in issues.md: first divergent cycle, expected vs got, a 20-cycle value window, the log path.
- If the contract itself is wrong or unclear, log it in issues.md as SPEC-n [open], with what you propose. The owner answers it.
- Never fix RTL. Done when make gate1 BLK={blk} exits 0, or what stops it is filed in issues.md. Say in issues.md which run it was.
