# Move a job to a stronger worker as it fills up

Status: kept, needs real runs.

A job starts on its role's normal tier. It moves up one tier for each run in a row that ran out of turns or time, and past
any tier whose usable workers would be over half full before starting. A finished run moves it back to normal.
Workers are only numbers in `flow/tiers.toml`; a small local model works the same way as a large hosted one.

- Tested: 16 edge cases in `test_routing.py`.
- Guess to check on real runs: "half full". Size is estimated at 4 characters a token.
- Limit: the move happens between runs. A worker is not swapped in the middle of one, because the next would have to reread everything.
