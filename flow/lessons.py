"""Lessons agents want to pass on to later jobs. Nothing reaches a prompt until a person keeps it.

  make lessons                     what is waiting
  make lessons KEEP="L1a2b L3c4d"  add them to memory/<role>.md (KEEP=all for every one)
  make lessons DROP="L5e6f"        refuse them; the same lesson is not offered again
An agent writes a bullet in memory/<role>.md as before. The dispatcher moves it to memory/lessons.jsonl.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUSY, PASS, ROOT, FlowError, agent_env, append_jsonl, main_guard, person  # noqa: E402

BOOK = ROOT / "memory" / "lessons.jsonl"
MAX_LINES = 200  # of memory/<role>.md: every line is read again on every job


def bullets(text: str) -> list[str]:
    """Each bullet as one line, continuation lines included."""
    return [" ".join(b.split()) for b in re.findall(r"^[-*] (.*(?:\n[ \t]+\S.*)*)", text, re.M)]


def book() -> dict[str, dict]:
    """Every lesson ever offered, by id. Later lines overrule earlier ones, so merges just add lines."""
    out: dict[str, dict] = {}
    for line in BOOK.read_text(encoding="utf-8").splitlines() if BOOK.is_file() else []:
        if line.strip():
            entry = json.loads(line)
            out[entry["id"]] = out.get(entry["id"], {}) | entry
    return out


def waiting() -> list[dict]:
    return [x for x in book().values() if x["status"] == "new"]


def collect(role: str, before: str | None, blk: str, run_id: str) -> int:
    """After a run: put memory/<role>.md back as it was, and keep what the agent added for a person to judge."""
    path = ROOT / "memory" / f"{role}.md"
    now = path.read_text(encoding="utf-8") if path.is_file() else ""
    if now == (before or ""):
        return 0
    if before is None:
        path.unlink()
    else:
        path.write_text(before, encoding="utf-8")
    known, count = book(), 0
    for text in bullets(now):
        lid = "L" + hashlib.sha256(f"{role} {text}".encode()).hexdigest()[:4]
        if text in bullets(before or "") or lid in known:
            continue
        append_jsonl(BOOK, {"id": lid, "role": role, "block": blk, "run_id": run_id, "text": text, "status": "new"})
        known[lid], count = {}, count + 1
    return count


def decide(ids: str, status: str) -> None:
    known = {x["id"]: x for x in waiting()}
    picked = list(known) if ids.strip().lower() == "all" else ids.replace(",", " ").split()
    wrong = [i for i in picked if i not in known]
    if wrong:
        raise FlowError(f"not waiting: {', '.join(wrong)}; see make lessons")
    from orchestrate import check_owner, settings
    for lid in picked:
        entry = known[lid]
        if (ROOT / "designs" / entry["block"]).is_dir():
            check_owner(entry["block"], settings(entry["block"]))
        path = ROOT / "memory" / f"{entry['role']}.md"
        if status == "kept":
            text = (path.read_text(encoding="utf-8") if path.is_file() else f"# {entry['role']} memory\n").rstrip("\n")
            if len(text.splitlines()) >= MAX_LINES:
                raise FlowError(f"memory/{path.name} already has {MAX_LINES} lines; take some out first")
            path.write_text(f"{text}\n- {entry['text']}\n", encoding="utf-8")
        append_jsonl(BOOK, {"id": lid, "status": status, "by": person()})
        print(f"{status} {lid}: {entry['text'][:100]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", default="")
    parser.add_argument("--drop", default="")
    args = parser.parse_args()
    if args.keep or args.drop:
        if agent_env():
            raise FlowError(BUSY)
        if person() == "unknown":
            raise FlowError('this is recorded under your name; set it first: git config --global user.name "..."')
        if args.drop:
            decide(args.drop, "dropped")
        if args.keep:
            decide(args.keep, "kept")
        return PASS
    for x in waiting():
        print(f"{x['id']}  for {x['role']}, learned on {x['block']}\n    {x['text']}")
    print('keep the true ones: make lessons KEEP="<ids>"   refuse: make lessons DROP="<ids>"' if waiting() else "no lessons waiting")
    return PASS


if __name__ == "__main__":
    main_guard(main)
