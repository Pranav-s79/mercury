"""Run: python3 flow/test_membank.py"""
import json, tempfile
from pathlib import Path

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
probs = "\n".join(b.problems_in("uart"))
assert "defined twice" in probs and "without an id" in probs and "spi/DEC-1, which does not exist" in probs
assert "invalid JSON" in b.problems_in("bad")[0]
print("membank tests ok")
