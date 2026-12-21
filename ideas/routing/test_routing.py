"""Edge cases for moving jobs between workers. Fake workers, no model. Run: python3 ideas/routing/test_routing.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "flow"))
import dispatch as d

small, big = {"cli": "x", "family": "a", "context": 32_000}, {"cli": "x", "family": "b", "context": 200_000}
unknown = {"cli": "x", "family": "c"}
def setup(low, medium, high, log=()):
    b = {**{f"low-{i}": w for i, w in enumerate(low)}, **{f"medium-{i}": w for i, w in enumerate(medium)}, **{f"high-{i}": w for i, w in enumerate(high)}}
    d.load_tiers = lambda: {"backends": b, "tiers": {t: [n for n in b if n.startswith(t)] for t in ("low", "medium", "high")}}
    d.runs_log = lambda: [{"role": r, "block": k, "exit_code": c} for r, k, c in log]
d.usable = lambda name, w: "missing" if w.get("off") else None
full, ok, bad = ("rtl", "uart", 3), ("rtl", "uart", 0), ("rtl", "uart", 1)

cases = [
    ("small job stays put",                     ([small], [big], [big]), 5_000, "low", "low"),
    ("exactly half full still fits",            ([small], [big], [big]), 16_000, "low", "low"),
    ("one token over half moves up",            ([small], [big], [big]), 16_001, "low", "medium"),
    ("skips a tier that is also too small",     ([small], [small], [big]), 50_000, "low", "high"),
    ("a second, bigger worker in the tier",     ([small, big], [big], [big]), 50_000, "low", "low"),
    ("bigger worker is not installed",          ([small, {**big, "off": 1}], [big], [big]), 50_000, "low", "medium"),
    ("unknown size is trusted",                 ([unknown], [big], [big]), 500_000, "low", "low"),
    ("empty tier",                              ([], [big], [big]), 10, "low", "medium"),
    ("filled up once",                          ([big], [big], [big], [full]), 10, "low", "medium"),
    ("filled up twice",                         ([big], [big], [big], [full, full]), 10, "low", "high"),
    ("many times: stops at the top",            ([big], [big], [big], [full] * 9), 10, "low", "high"),
    ("finished since: back to normal",          ([big], [big], [big], [full, full, ok]), 10, "low", "low"),
    ("a failed run is not a full one",          ([big], [big], [big], [full, bad]), 10, "low", "low"),
    ("another block filled up",                 ([big], [big], [big], [("rtl", "fifo", 3)]), 10, "low", "low"),
    ("another role filled up",                  ([big], [big], [big], [("verif", "uart", 3)]), 10, "low", "low"),
]
for name, args, need, start, want in cases:
    setup(*args); got = d.route("rtl", "uart", start, need)
    print(f"{'ok  ' if got == want else 'FAIL'} {name}: {start} -> {got}"); assert got == want
setup([small], [small], [small])
try: d.resolve("rtl", {}, "uart", d.route("rtl", "uart", "low", 50_000), None, 50_000); raise AssertionError("ran anyway")
except d.FlowError: print("ok   nothing can hold the job: stops instead of running")
