"""Compare ways of delivering project memory on the blind question set. No model calls.

answered: every answer string of the question is in the delivered text (what a perfect reader could use).
Tune on odd question numbers only; the even ones are held out.
"""
import json, sys, tomllib
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "flow"))
from membank import Bank

C = HERE / "corpus"
Q = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
bank = Bank(C)
read = lambda p: p.read_text(encoding="utf-8")
norm = lambda s: " ".join(s.replace('\\', '').replace('"', '').split())

def ledger(blk, issues=lambda x: True):
    return "".join(f"\n### {p.name}\n{read(p)}" for p in sorted((C / "docs/blocks" / blk).glob("*")))
def today(q):
    cons = tomllib.loads(read(C / "designs" / q["blk"] / "constraints.toml"))
    own = f"\n### contract.json\n{read(C / 'designs' / q['blk'] / 'contract.json')}"    # roles copy it into the ledger
    n = "".join(f"\n### {b}\n{read(C / 'designs' / b / 'contract.json')}" for b in cons["design"].get("neighbours", []))
    m = C / "memory" / f"{q['role']}.md"
    return (own + ledger(q["blk"]))[:6000] + n[:4000] + (read(m) if m.is_file() else "")
def everything(q):
    return "".join(read(p) for p in sorted(C.rglob("*")) if p.is_file())
def own_nodes(q):
    """Smarter push: this block's nodes in compact form, plus this role's lessons."""
    return "".join(bank.show(n) for n in bank.nodes if n.startswith(q["blk"] + "/") or n.startswith(f"memory/{q['role']}#"))
def pull(hop, links, budget):
    return lambda q: "".join(bank.show(n, links) for n in bank.recall(q["q"], q["blk"], q["role"], budget, hop, links))
def lessons(q):
    m = C / "memory" / f"{q['role']}.md"
    return read(m) if m.is_file() else ""
def pack(cap):
    return lambda q: bank.pack(q["blk"], cap) + lessons(q)

SEARCH, LINKS, GRAPH = (False, False), (False, True), (True, True)
METHODS = {"push today": today, "push everything": everything}
for b in (1500, 3000):
    METHODS |= {f"search {b}": pull(*SEARCH, b), f"search+links {b}": pull(*LINKS, b), f"graph {b}": pull(*GRAPH, b)}
METHODS |= {"push own, compact": own_nodes, "pack 6000": pack(6000), "pack 4000": pack(4000)}
def both(a, b): return lambda q: a(q) + b(q)
for cap in (6000, 4000):
    for n, m in (("search", SEARCH), ("search+links", LINKS), ("graph", GRAPH)):
        METHODS[f"pack {cap} + {n} 1500"] = both(pack(cap), pull(*m, 1500))
        METHODS[f"pack {cap} + {n} 3000"] = both(pack(cap), pull(*m, 3000))

def stale(q, text):
    """A superseded entry is delivered and nothing in the text points at its replacement."""
    new = [g for g in q["gold"] if "/DEC-" in g]
    old = [r for g in new for r in bank.out[g] if r.split("/")[0] == g.split("/")[0] and "/DEC-" in r]
    seen = lambda n: norm(bank.nodes[n].split(":", 1)[-1])[:60] in norm(text)
    return any(seen(o) for o in old) and not any(seen(g) or g in text for g in new)

if __name__ == "__main__":
    kinds = ["lookup", "current", "cross", "impact", "contract", "lesson"]
    for name, part in (("tuning half", 1), ("held-out half", 0)):
        qs = [q for q in Q if int(q["id"][1:]) % 2 == part]
        print(f"\n{name}: {len(qs)} questions\n{'method':28}{'answered':>9}{'chars':>8}{'stale':>7}  " + "".join(f"{k:>9}" for k in kinds))
        for m, f in METHODS.items():
            got = [(q["kind"], all(norm(a) in norm(f(q)) for a in q["answer"]), stale(q, f(q)) if q["kind"] == "current" else 0, len(f(q))) for q in qs]
            cell = lambda k: f"{sum(g for kk, g, *_ in got if kk == k)}/{sum(kk == k for kk, *_ in got)}"
            print(f"{m:28}{sum(g for _, g, *_ in got):>6}/{len(qs)}{sum(c for *_, c in got)//len(qs):>8}{sum(x[2] for x in got):>7}  " + "".join(f"{cell(k):>9}" for k in kinds))
    if "-v" in sys.argv:
        for q in Q:
            t = METHODS["graph 3000"](q)
            if int(q["id"][1:]) % 2 and not all(norm(a) in norm(t) for a in q["answer"]):
                print(q["id"], q["kind"], q["blk"], q["q"], q["gold"], q["answer"], bank.recall(q["q"], q["blk"], q["role"])[:6])
