"""Cost of one role run under context policies. No model calls; growth numbers from sessions.json.

Unit: 1 base input token. Weights (pricing page, Dec 21 2026): cache read 0.05 on current high and
medium tier models (0.1 on others), cache write 1.25 (5 min TTL) or 2 (1 h, the subscription default), output 5.
A handoff costs one closing turn on the hot cache, HANDOFF output tokens, a cold restart,
REREAD tokens of files, and `extra` turns of getting back up to speed.
"""
import json, math
from pathlib import Path

OUT = 5
READ, WRITE = 0.05, 2
G, O = 2400, 1400          # context growth and output per call (measured, 3 sessions)
HANDOFF, REREAD = 1000, 8000

def run(turns, base, limit=None, extra=4, g=G, keep_prefix=0):
    """Returns (cost, peak, handoffs). keep_prefix: part of base still cached at a restart."""
    ctx = base; cost = WRITE * base; peak = ctx; n = 0; left = turns
    while left > 0:
        cost += READ * ctx + WRITE * g + OUT * O
        ctx += g; left -= 1; peak = max(peak, ctx)
        if limit and ctx >= limit and left > 0:
            cost += READ * ctx + OUT * HANDOFF                               # closing turn
            fresh = base + HANDOFF + REREAD
            cost += WRITE * (fresh - keep_prefix) + READ * keep_prefix
            ctx = fresh; left += extra; n += 1
            if n > 50: return math.inf, peak, n
    return cost, peak, n

if __name__ == "__main__":
    for READ, WRITE in ((0.05, 2), (0.05, 1.25), (0.1, 1.25)):
        print(f"\n=== read {READ}, write {WRITE}")
        a, b = run(80, 55_000)[0], run(80, 12_000)[0]
        print(f"80 turns, start 55K -> 12K, no retirement: {b/a-1:+.0%}")
        for turns in (40, 80, 160):
            ref, peak, _ = run(turns, 12_000)
            print(f"{turns} turns (peak {peak:,}): cost vs no retirement, by limit and re-orientation turns")
            for lim in (60_000, 80_000, 120_000, 150_000):
                cells = [(e, *run(turns, 12_000, lim, e)) for e in (0, 4, 8)]
                print(f"  {lim:>7} " + "  ".join(f"extra={e}: {c/ref-1:+.0%} ({n})" for e, c, p, n in cells))
    READ, WRITE = 0.05, 2
    print("\ncache TTL, 80 turns from 12K:")
    print(f"  5 min instead of 1 h, no expiry: {1.25*204_000/(2*204_000)-1:+.0%} on writes; "
          f"saves {0.75*204_000:,.0f}; one expiry at 100K context costs {1.2*100_000:,.0f}")
