"""Token counts per API call from local Claude Code transcripts (numbers only, no text).

Usage: measure_sessions.py <projects-dir-glob>...  -> sessions.json next to this file
"""
import glob, json, statistics as st, sys
from pathlib import Path

rows = []
for pat in sys.argv[1:]:
    for f in glob.glob(pat + "/**/*.jsonl", recursive=True):
        calls, seen = [], set()
        for line in open(f, encoding="utf-8", errors="replace"):
            if '"usage"' not in line:
                continue
            try:
                m = json.loads(line).get("message") or {}
            except ValueError:
                continue
            u, mid = m.get("usage"), m.get("id")
            if not u or mid in seen or m.get("role") != "assistant" or "claude" not in str(m.get("model")):
                continue
            seen.add(mid)
            calls.append((u.get("input_tokens", 0), u.get("cache_creation_input_tokens", 0) or 0,
                          u.get("cache_read_input_tokens", 0) or 0, u.get("output_tokens", 0)))
        if len(calls) >= 10:
            rows.append(calls)
out = []
for c in rows:
    ctx = [a + b + r for a, b, r, _ in c]
    grow = [y - x for x, y in zip(ctx, ctx[1:]) if 0 <= y - x < 50_000]
    drops = sum(y < 0.6 * x for x, y in zip(ctx, ctx[1:]))
    out.append({"calls": len(c), "start_ctx": ctx[0], "peak_ctx": max(ctx), "growth_mean": round(st.mean(grow or [0])),
                "growth_median": round(st.median(grow or [0])), "out_mean": round(st.mean(x[3] for x in c)),
                "compactions": drops, "fresh": sum(x[0] for x in c), "write": sum(x[1] for x in c),
                "read": sum(x[2] for x in c), "out": sum(x[3] for x in c)})
Path(__file__).with_name("sessions.json").write_text(json.dumps(out, indent=0))
tot = {k: sum(r[k] for r in out) for k in ("fresh", "write", "read", "out", "calls")}
print(len(out), "sessions", tot)
for rd, wr in ((.05, 2), (.05, 1.25), (.1, 1.25)):
    cost = {k: tot[k] * w for k, w in {"fresh": 1, "write": wr, "read": rd, "out": 5}.items()}; s = sum(cost.values())
    print(f"cost share at read {rd} write {wr}", {k: f"{v / s:.0%}" for k, v in cost.items()})
for k in ("calls", "start_ctx", "peak_ctx", "growth_mean", "growth_median", "out_mean"):
    v = sorted(r[k] for r in out); print(f"{k:14} p25 {v[len(v)//4]:>8} p50 {v[len(v)//2]:>8} p75 {v[3*len(v)//4]:>8}")
