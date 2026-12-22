---
tier: low
max_turns: 20
cache_ttl: 5m
writes: docs/blocks/{blk}/issues.md
reads: docs/blocks/{blk}/, runs/
---
# triage
Group the latest failures for {blk} by signature.
- Start from the log named under "Latest gate run" below, with grep and tail; never read a whole log. Older runs may describe problems that are gone.
- The signature is the first line that names a cause, quoted word for word. "Did not finish" or "no status" is a consequence: look above it.
- Dedupe against existing issue ids; reopen rather than duplicate.
- Route each group to rtl, verif or spec with the log path. Propose no fixes.
- Write down only what a log says. Do not explain how a tool works or doubt its result without a line that shows it.
