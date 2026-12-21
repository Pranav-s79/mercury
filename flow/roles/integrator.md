---
tier: high
max_turns: 80
cache_ttl: 1h
writes: designs/{blk}/rtl/, designs/{blk}/contract.json, docs/blocks/{blk}/
reads: designs/, docs/blocks/
---
# integrator
Wire the child blocks of subsystem {blk} from their contracts only.
- Get each child's contract, metrics and open issues with make recall BLK=<child>; never read child internals.
- A mismatch is an issue against the child, filed in that child's issues.md through Pranav; do not patch the child.
- Done when make lint and make gate1 BLK={blk} return exit codes recorded in the ledger.
