"""Run: python3 tests/test_membank.py"""
import json, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "flow"))
from membank import Bank

root = Path(tempfile.mkdtemp())
def put(rel, text):
    (root / rel).parent.mkdir(parents=True, exist_ok=True); (root / rel).write_text(text, encoding="utf-8")

put("docs/blocks/fifo/decisions.md", "# fifo decisions\n\n- DEC-1 (2026-01-01): Depth is 8 entries.\n"
    "- DEC-2 (2026-01-02): Supersedes DEC-1. Depth is 16,\n  because the uart bursts; see uart/RTL-1.\n")
put("docs/blocks/uart/issues.md", "- RTL-1 [fixed] (2026-01-01): burst of 12 bytes overran the fifo\n- RTL-2 [open] (2026-01-03): parity glitch\n"
    "- RTL-2 [open] (2026-01-03): same id again\n- no id here\n- RTL-3 [open] (2026-01-04): waits on spi/DEC-1\n")
put("designs/uart/contract.json", '{"ports": [{"name": "tx", "dir": "output", "width": 1}], "reset": "active low"}')
put("designs/uart/constraints.toml", '[design]\nneighbours = ["fifo"]\n')
put("docs/blocks/bad/metrics.json", "{oops")
b = Bank(root)
assert "because the uart bursts" in b.nodes["fifo/DEC-2"]                      # continuation lines belong to the entry
assert "cited by fifo/DEC-2" in b.show("fifo/DEC-1")                           # a stale entry points at its replacement
assert b.recall("how deep is the queue: depth entries", "uart")[0].startswith("fifo/DEC")
assert b.recall("fifo/DEC-2", "uart")[0] == "fifo/DEC-2" and b.recall("RTL-3", "uart")[0] == "uart/RTL-3"
assert b.recall('") OR drop; --', "uart") is not None and b.recall("", "uart") == []  # query text is data
assert sum(len(b.show(n)) for n in b.recall("depth burst parity", "uart", budget=200)) <= 200
pack = b.pack("uart", 160)
assert "contract#" not in pack and "recall by id: " in pack and "RTL-1" in pack.splitlines()[-1], pack
put("designs/big/contract.json", json.dumps({"rules": "x" * 9000})); put("docs/adr/0009-big-x.md", "# zebra\n" + "y " * 5000)
put("docs/blocks/big/issues.md", "- RTL-1 [open] (2026-01-01): broken\n- RTL-2 [fixed] (2026-01-01): old\n"); put("docs/blocks/big/decisions.md", "- DEC-1 (2026-01-01): d\n")
big = Bank(root); assert big.pack("big", 60).startswith("big/RTL-1")                   # a big contract cannot push out an open issue
assert big.recall("zebra", "big") == ["adr/0009"] and "docs/adr/0009-*.md)" in big.show("adr/0009")  # long entries are cut, not lost
put("docs/adr/0007-fifo-depth.md", "# sixteen deep"); put("docs/adr/0007-uart-baud.md", "# fixed rate"); put("docs/blocks/fifo/issues.md", "- RTL-1 [open] (2026-01-05): see adr/0007\n")
two = Bank(root); assert two.recall("adr/0007", "uart")[0] == "adr/0007-uart-baud" and "sixteen" in two.show("adr/0007-fifo-depth") and "fifo/RTL-1" in two.show("adr/0007-fifo-depth")  # two people, one number
assert not two.problems_in("fifo")
probs = "\n".join(b.problems_in("uart"))
assert "defined twice" in probs and "without an id" in probs and "spi/DEC-1, which does not exist" in probs
assert "invalid JSON" in b.problems_in("bad")[0]

# Does it find the right thing? 60 questions about 8 made-up blocks, written by an agent that did not know how the search works.
# Answered: every answer string is in what an agent would get (the block's summary, the role's lessons and one search).
data = json.loads((HERE / "recall_set.json").read_text(encoding="utf-8")); lib = Path(tempfile.mkdtemp())
for name, text in data["files"].items(): (lib / name).parent.mkdir(parents=True, exist_ok=True); (lib / name).write_text(text, encoding="utf-8")
bank = Bank(lib); flat = lambda s: " ".join(s.replace("\\", "").replace('"', "").split())
def given(q): m = lib / "memory" / f"{q['role']}.md"; return bank.pack(q["blk"], 6000) + (m.read_text(encoding="utf-8") if m.is_file() else "") + "".join(map(bank.show, bank.recall(q["q"], q["blk"], q["role"])))
found = sum(all(flat(a) in flat(given(q)) for a in q["answer"]) for q in data["questions"])
assert found >= 54, f"only {found} of 60 questions answered; it was 54"
print(f"{found} of 60 questions answered\nmembank tests ok")
