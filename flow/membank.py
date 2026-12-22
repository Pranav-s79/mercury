"""Memory bank: search over every ledger entry, contract line, metric, ADR and lesson, by words or id.

Usage: membank.py recall <blk> [words or ids...] [--role R] [--budget CHARS]
                          (no words: that block's own summary)
       membank.py check <blk>     (exit 1 on a malformed or duplicate id, or a reference to nothing)
The files are the only store. The index is rebuilt in memory on each call, so it can never be stale.
Ids: <blk>/DEC-3, <blk>/RTL-2, <blk>/contract#port, adr/0002, memory/rtl#4. A bare DEC-3 means this block.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import tomllib
from collections import defaultdict
from functools import cached_property
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FAIL, PASS, ROOT, main_guard  # noqa: E402

KINDS = "DEC|SPEC|RTL|VERIF|PD|CHG"
ENTRY = re.compile(rf"^- \**((?:{KINDS})-\d+)\b\**", re.M)
REF = re.compile(rf"\b(?:([a-z][\w-]*)/)?((?:{KINDS})-\d+)\b|\badr/(\d{{4}})\b")
HEAD = re.compile(rf"^\**(?:{KINDS})-\d+\**\s*")
BUDGET = 3000  # chars, about 750 tokens
CLIP = 1800  # longest single entry shown


class Bank:
    def __init__(self, root: Path = ROOT):
        self.nodes: dict[str, str] = {}
        self.problems: list[str] = []
        self.neighbours: dict[str, list[str]] = {}
        for path in sorted((root / "docs" / "blocks").glob("*/*.md")):
            self._entries(path.parent.name, path)
        self.adrs: dict[str, list[str]] = defaultdict(list)  # number -> ids; two people can pick the same number
        for path in sorted((root / "docs" / "adr").glob("[0-9]*.md")):
            self.adrs[path.name[:4]].append(path.stem)
        for number, stems in self.adrs.items():
            for stem in stems:
                self.nodes[f"adr/{number if len(stems) == 1 else stem}"] = (root / "docs" / "adr" / f"{stem}.md").read_text(encoding="utf-8").strip()
        for path in sorted((root / "memory").glob("*.md")):
            bullets = [x[2:] for x in path.read_text(encoding="utf-8").splitlines() if x.startswith("- ")]
            self.nodes |= {f"memory/{path.stem}#{i}": b for i, b in enumerate(bullets, 1)}
        for path in sorted((root / "memory" / "lessons").glob("*.json")):
            lesson = json.loads(path.read_text(encoding="utf-8"))
            if lesson["status"] == "kept":
                self.nodes[f"memory/{lesson['role']}#{lesson['id']}"] = lesson["text"]
        for path in sorted((root / "designs").glob("*/contract.json")):
            self._fields(f"{path.parent.name}/contract", path)
        for path in sorted((root / "docs" / "blocks").glob("*/metrics.json")):
            self._fields(f"{path.parent.name}/metrics", path)
        for path in sorted((root / "designs").glob("*/constraints.toml")):
            self.neighbours[path.parent.name] = tomllib.loads(path.read_text(encoding="utf-8")).get("design", {}).get("neighbours", [])
        self.out: dict[str, list[str]] = {}
        self.back: dict[str, list[str]] = defaultdict(list)
        for nid, text in self.nodes.items():
            blk = nid.split("/")[0]
            refs = [self._target(m, blk) for m in REF.finditer(text)]
            self.out[nid] = [r for r in dict.fromkeys(refs) if r != nid]
            for r in self.out[nid]:
                self.back[r].append(nid)

    def _target(self, m: re.Match, blk: str) -> str:
        """The entry a reference means. An ADR number used twice means the block's own one."""
        if not m[3]:
            return f"{m[1] or blk}/{m[2]}"
        stems = self.adrs.get(m[3], [])
        return f"adr/{m[3]}" if len(stems) < 2 else f"adr/{next((s for s in stems if f'-{blk}-' in s), stems[0])}"

    def _entries(self, blk: str, path: Path) -> None:
        text = path.read_text(encoding="utf-8")
        starts = [*ENTRY.finditer(text)]
        for m, end in zip(starts, [s.start() for s in starts[1:]] + [len(text)]):
            nid = f"{blk}/{m[1]}"
            if nid in self.nodes:
                self.problems.append(f"{nid} is defined twice")
            self.nodes[nid] = text[m.start() + 2:end].strip()
        if path.name in ("decisions.md", "issues.md"):
            self.problems += [f"{blk}/{path.name}: entry without an id: {x[:70]}" for x in text.splitlines()
                              if x.startswith("- ") and not ENTRY.match(x)]

    def _fields(self, prefix: str, path: Path) -> None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            self.problems.append(f"{prefix}: invalid JSON: {exc}")
            return
        for key, value in data.items() if isinstance(data, dict) else ():
            if isinstance(value, list) and value and all(isinstance(v, dict) and "name" in v for v in value):
                for v in value:
                    self.nodes[f"{prefix}#{v['name']}"] = " ".join(f"{x}" if k in ("name", "dir", "description") else f"{k}={x}"
                                                                         for k, x in v.items())
            elif value not in ({}, [], ""):
                self.nodes[f"{prefix}#{key}"] = f"{key}: {value if isinstance(value, str) else json.dumps(value)}"

    @cached_property
    def index(self) -> sqlite3.Connection:
        db = sqlite3.connect(":memory:")
        db.execute("create virtual table n using fts5(id unindexed, body, tokenize='porter unicode61')")
        db.executemany("insert into n values (?, ?)", [(i, f"{i.replace('/', ' ').replace('#', ' ')} {t}") for i, t in self.nodes.items()])
        return db

    def scores(self, query: str, blk: str, role: str | None) -> dict[str, float]:
        """Full-text match (stemmed, bm25), nudged towards this block, its neighbours and this role's lessons."""
        words = re.findall(r"[A-Za-z0-9_]{2,}", REF.sub(" ", query))
        found: dict[str, float] = {}
        if words:
            for nid, rank in self.index.execute("select id, bm25(n) from n where n match ?", (" OR ".join(f'"{w}"' for w in words),)):
                home = nid.split("/")[0]
                boost = 1.5 if home == blk else 1.2 if home in self.neighbours.get(blk, []) or nid.startswith(f"memory/{role}#") else 1
                found[nid] = -rank * boost
        top = max(found.values(), default=1.0)
        for m in REF.finditer(query):  # an id in the query is a direct hit
            nid = self._target(m, blk)
            if nid in self.nodes:
                found[nid] = 2 * top
        return found

    def recall(self, query: str, blk: str, role: str | None = None, budget: int = BUDGET) -> list[str]:
        """Node ids, best first, within budget."""
        found = self.scores(query, blk, role)
        picked, used = [], 0
        for nid in sorted(found, key=lambda n: -found[n]):
            size = len(self.show(nid))
            if used + size > budget:
                continue
            picked.append(nid)
            used += size
        return picked

    def show(self, nid: str) -> str:
        """The entry, plus a pointer to every later entry that cites it: a superseded decision never
        shows up without the entry that replaced it."""
        body = HEAD.sub("", self.nodes[nid])
        if len(body) > CLIP:  # else one long decision record is over every budget and can never be found
            body = f"{body[:CLIP]}... (cut; the rest is in {self.source(nid)})"
        text = f"{nid}: {body}\n"
        if self.back[nid]:
            text += "  cited by " + "; ".join(f"{b} \"{self._gist(b)}\"" for b in self.back[nid][:3]) + "\n"
        return text

    def pack(self, blk: str, cap: int) -> str:
        """Pushed into the prompt: this block's open issues, then decisions, metrics and closed issues, newest
        first. Whatever does not fit is named by id so it can be recalled. The contract is left out: a real one
        fills the whole cap, and every role that needs it opens the file."""
        mine = [n for n in self.nodes if n.startswith(f"{blk}/") and not n.startswith(f"{blk}/contract#")]
        def rank(n: str) -> int:
            if "#" in n:
                return 2
            return 1 if "/DEC-" in n else 0 if re.match(r"\s*\[open", HEAD.sub("", self.nodes[n])) else 3
        order = [n for r in range(4) for n in reversed(mine) if rank(n) == r]
        text, left = "", []
        for n in order:
            line = self.show(n)
            if len(text) + len(line) > cap:
                left.append(n.split("/", 1)[1])
            else:
                text += line
        return text + (f"(not shown, recall by id: {', '.join(left)})\n" if left else "")

    def problems_in(self, blk: str) -> list[str]:
        return [p for p in self.problems if p.startswith(f"{blk}/")] + [
            f"{n} cites {r}, which does not exist" for n, refs in self.out.items()
            if n.startswith(f"{blk}/") for r in refs if r not in self.nodes]

    def source(self, nid: str) -> str:
        blk, name = nid.split("/", 1)
        if blk == "adr":
            return f"docs/adr/{name}-*.md" if name.isdigit() else f"docs/adr/{name}.md"
        return f"designs/{blk}/contract.json" if name.startswith("contract#") else f"docs/blocks/{blk}/"

    def _gist(self, nid: str) -> str:
        return re.sub(r"^\S+ (\[\w+\] )?(\([\d-]+\):? ?)?", "", self.nodes[nid].replace("\n", " "))[:120]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cmd", choices=["recall", "check"])
    parser.add_argument("blk")
    parser.add_argument("query", nargs="*")
    parser.add_argument("--role", default=os.environ.get("AGENTFLOW_ROLE"))
    parser.add_argument("--budget", type=int, default=BUDGET)
    args = parser.parse_args()
    bank = Bank()
    if args.cmd == "check":
        problems = bank.problems_in(args.blk)
        print("\n".join(problems) or f"ledger {args.blk}: every entry has a unique id and every reference resolves")
        return FAIL if problems else PASS
    query = " ".join(args.query).strip()
    if not query:
        print(bank.pack(args.blk, args.budget) or f"nothing recorded for {args.blk}")
        return PASS
    hits = bank.recall(query, args.blk, args.role, args.budget)
    print("".join(bank.show(h) for h in hits) or "nothing recorded matches")
    return PASS


if __name__ == "__main__":
    main_guard(main)
