# Memory bank is a searchable log with citations, not a graph to walk

Status: accepted, Dec 21 2026. Raw results are in git history (commit 6120477, `ideas/membank/`); the losing variant is on branch `part/memory-bank`. The questions are in `tests/recall_set.json`, and `tests/test_membank.py` asks them again on every run.

## Context
The prompt carried the first 6,000 characters of the ledger, cut from the end. Files go in alphabetical order, so a long
contract pushed out the newest decisions and the open issues. Other blocks' decisions were not reachable at all.

A separate agent, blind to the design, wrote 8 blocks of ledgers (171 entries) and 60 questions. Tuned on half, scored on the other half.
"Answered" means the answer is in the text delivered.

## Options and held-out results (30 questions)

| Option | Answered | Characters |
| --- | --- | --- |
| Before: truncated ledger + neighbour contracts | 21 | 9,901 |
| Push every file | 30 | 50,828 |
| Search only | 23 | 2,980 |
| Graph walk only (search, then follow references) | 23 | 2,978 |
| Own-block summary + search | 27 | 8,329 |
| Own-block summary + graph walk | 27 | 8,327 |
| **Chosen: summary with closed issues last + search with citations** | **28** | **8,963** |

## Decision
- **Push** the block's own summary: contract, metrics, open issues, then decisions and closed issues, newest first. What does not fit is listed by id.
- **Pull** everything else with `make recall BLK=<blk> Q="words or ids"`, 3,000 characters at most.
- **Keep the graph's edges, drop the walk.** Each result names the entries that cite it. Plain search handed over a superseded decision without its replacement in 2 of 10 cases; with citations, 0.

**Changed after the first real block** ([trial.md](trial.md)): the contract is no longer in the summary. A real one is about 6,000 characters, which
filled the cap and pushed open issues out. Roles open the contract file themselves. On this question set the choice now scores 54 of 60 instead of
57; the three lost are contract questions, which the set does not count as answered by that file. Entries over 1,800 characters are now cut with a
pointer to the file; before, a decision record longer than the search limit could never be found at all.

## The hardware analogy, where it held
Levels (prompt, own block, whole project) and banking by block are useful. Coherence is solved by not caching: the index is rebuilt
from the ledger files on every call (0.7 s for 412 entries), so there is no second store to go stale. Eviction is not needed at this size.

## Consequences
- Entries need ids. The dispatcher fails a run that leaves a duplicate id, a missing id or a dangling reference (`ledger_malformed`).
- This is mainly a correctness gain. Memory text is a few percent of a run's cost; [context.md](context.md) is where the tokens are.
- For T1 (one block) it changes little. It should matter from T3 on.
- To confirm on real runs: whether agents call recall when they should. Questions phrased by agents may match worse than these.
- Revisit graph walking if a project passes a few thousand entries.
