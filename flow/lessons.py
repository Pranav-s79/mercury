"""Lessons agents want to pass on to later jobs. Nothing reaches a prompt until a person keeps it.

  make lessons                     what is waiting, and what was kept
  make lessons KEEP="L1a2b3c"      every later job of that role reads it (KEEP=all for every one that waits)
  make lessons DROP="L5e6f7a"      refuse it, or take out one that was kept; the same lesson is not offered again
An agent writes a bullet in memory/<role>.md as before. The dispatcher moves it to memory/lessons/<id>.json: one file per
lesson, so people who decide about different ones never touch the same file. memory/<role>.md itself is for people.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUSY, PASS, ROOT, FlowError, agent_env, main_guard, person  # noqa: E402

BOOK = ROOT / "memory" / "lessons"
MAX_LINES = 200  # per role: every line is read again on every job


def bullets(text: str) -> list[str]:
    """Each bullet as one line, continuation lines included."""
    return [" ".join(b.split()) for b in re.findall(r"^[-*] (.*(?:\n[ \t]+\S.*)*)", text, re.M)]


def book() -> dict[str, dict]:
    """Every lesson ever offered, by id."""
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(BOOK.glob("*.json"))}


def write(entry: dict) -> None:
    BOOK.mkdir(parents=True, exist_ok=True)
    (BOOK / f"{entry['id']}.json").write_text(json.dumps(entry, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def waiting() -> list[dict]:
    return [x for x in book().values() if x["status"] == "new"]


def kept(role: str) -> list[dict]:
    return [x for x in book().values() if x["status"] == "kept" and x["role"] == role]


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
        lid = "L" + hashlib.sha256(f"{role} {text}".encode()).hexdigest()[:6]
        if text in bullets(before or "") or lid in known:
            continue
        known[lid] = {"id": lid, "role": role, "block": blk, "run_id": run_id, "text": text, "status": "new"}
        write(known[lid])
        count += 1
    return count


def decide(ids: str, status: str) -> None:
    known = {x["id"]: x for x in book().values() if x["status"] == "new" or (status, x["status"]) == ("dropped", "kept")}
    picked = [x["id"] for x in waiting()] if ids.strip().lower() == "all" else ids.replace(",", " ").split()
    wrong = [i for i in picked if i not in known]
    if wrong:
        raise FlowError(f"not waiting: {', '.join(wrong)}; see make lessons")
    from orchestrate import is_owner, settings
    for lid in picked:
        entry = known[lid]
        if (ROOT / "designs" / entry["block"]).is_dir():
            is_owner(entry["block"], settings(entry["block"]))
        path = ROOT / "memory" / f"{entry['role']}.md"
        lines = len(path.read_text(encoding="utf-8").splitlines()) if path.is_file() else 0
        if status == "kept" and lines + len(kept(entry["role"])) >= MAX_LINES:
            raise FlowError(f"{entry['role']} already has {MAX_LINES} lines to read; take some out first")
        write(entry | {"status": status, "by": person()})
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
    have = [x for x in book().values() if x["status"] == "kept"]
    if have:
        print("\nkept (DROP takes one out):\n" + "\n".join(f"{x['id']}  {x['role']}: {x['text'][:110]}" for x in have))
    return PASS


if __name__ == "__main__":
    main_guard(main)
