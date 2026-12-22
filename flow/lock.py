"""Human-signed hashes of a block's locked files, one file per block: flow/lock/<blk>.json.

Usage: make sign BLK=<blk>  (the owner only: refused inside an agent run)
       lock.py check <blk>  (exit 0 match, 1 changed, 2 not signed)
Each signature of changed files is a new revision. A copy is kept in flow/signed/<blk>/rev<n>/, so every later job can
be told exactly what changed since it last ran. Signing accepts the open SPEC readings and CHG requests.
Locked: designs/<blk>/spec.md, constraints.toml, contract.json, ref/*.py and tb/public/*.
"""

from __future__ import annotations

import datetime
import difflib
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUSY, ERROR, FAIL, PASS, ROOT, FlowError, agent_env, block_dir, constraints, main_guard, person, sha256  # noqa: E402

LOCK = ROOT / "flow" / "lock"
SIGNED = ROOT / "flow" / "signed"
COPIED = ("spec.md", "constraints.toml", "contract.json")
REJECTED = r"\): .+ rejected (\w+): "  # what make reject writes in issues.md: a person's reason, not an agent's question
# Parts of a contract that do not say what the block does. Limits and test settings are judged by the gates.
BOOKKEEPING = {"status", "spec_line"}
NOT_BEHAVIOUR = BOOKKEEPING | {"ppa", "tested_params", "verification", "spec", "reference_model"}


def locked_files(blk: str) -> list[Path]:
    base = block_dir(blk)
    files = [base / "spec.md", base / "constraints.toml", base / "contract.json"]
    files += sorted((base / "ref").glob("*.py"))
    files += sorted(p for p in (base / "tb" / "public").glob("*") if p.is_file() and "__pycache__" not in p.parts)
    return files


def load() -> dict:
    data = {}
    for path in LOCK.glob("*.json"):
        try:
            data[path.stem] = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise FlowError(f"flow/lock/{path.name} is not valid JSON ({exc}); resolve the merge, or sign again") from exc
    return data


def readings(blk: str) -> dict[str, str]:
    """{SPEC id: entry} for everything agents found unclear in the spec or wrong in the contract, whatever they marked it as."""
    path = ROOT / "docs" / "blocks" / blk / "issues.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return {m[1]: m[0] for m in re.finditer(r"(?m)^- (SPEC-\d+) .*", text) if not re.search(REJECTED, m[0])}


def unseen(blk: str) -> list[str]:
    """The ones no signature has covered yet. An agent may mark its own reading as settled; only a person settles it."""
    entry = load().get(blk, {})
    seen = entry.get("readings", readings(blk) if entry else [])  # a signature from before December 22 did not say
    return [text for sid, text in readings(blk).items() if sid not in seen or " [open] " in text]


def rev(blk: str) -> int:
    return load().get(blk, {}).get("rev", 0)


def without(x, keys: set[str]):
    """The same JSON value with these keys left out at every level."""
    if isinstance(x, dict):
        return {k: without(v, keys) for k, v in x.items() if k not in keys}
    return [without(v, keys) for v in x] if isinstance(x, list) else x


def contract_hash(text: str, leave_out: set[str]) -> str:
    try:
        text = json.dumps(without(json.loads(text), leave_out), sort_keys=True)
    except ValueError:
        text = text.replace("\r\n", "\n")
    return hashlib.sha256(text.encode()).hexdigest()


def ports(blk: str, number: int):
    """The ports as signed in that revision; None when there is no copy."""
    path = SIGNED / blk / f"rev{number}" / "contract.json"
    return json.loads(path.read_text(encoding="utf-8")).get("ports") if path.is_file() else None


def moved(blk: str) -> dict[str, tuple[int, list, list]]:
    """{neighbour: (revision this block was signed against, its ports then, its ports now)} for each one whose ports are different now.
    The ports are kept in this block's own signature: after a takeover the same revision number can mean something else."""
    out = {}
    for n, seen in load().get(blk, {}).get("neighbours", {}).items():
        seen = seen if isinstance(seen, dict) else {"rev": seen}  # a signature from before December 22
        then, now = seen.get("ports") or ports(n, max(seen["rev"], 1)), ports(n, rev(n))  # nothing signed yet: its first revision is news to nobody
        if None not in (then, now) and then != now:
            out[n] = (max(seen["rev"], 1), then, now)
    return out


def changes(blk: str, since: int, names: tuple[str, ...], until: int | None = None, leave_out: frozenset = frozenset()) -> str:
    """Diff of signed files between two revisions, or up to the files as they are now."""
    out = ""
    for name in names:
        sides = []
        for n in (since, until):
            path = (block_dir(blk) if n is None else SIGNED / blk / f"rev{n}") / name
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            if name.endswith(".json"):
                try:  # one value per line; a moved line number would make every rule look changed
                    text = json.dumps(without(json.loads(text), BOOKKEEPING | leave_out), indent=1)
                except ValueError:
                    pass
            sides.append(text.splitlines())
        out += "\n".join(difflib.unified_diff(*sides, f"{name} rev {since}", f"{name} {'now' if until is None else f'rev {until}'}", lineterm="", n=2)) + "\n"
    return out.strip()


def sign(blk: str) -> int:
    if agent_env():
        raise FlowError(BUSY)
    files = locked_files(blk)
    missing = [p.relative_to(ROOT).as_posix() for p in files if not p.is_file()]
    if missing:
        raise FlowError(f"cannot sign, missing: {', '.join(missing)}")
    old = load().get(blk, {})
    hashes = {p.relative_to(ROOT).as_posix(): sha256(p) for p in files}
    number = old.get("rev", 0) + (old.get("files") != hashes)
    entry = {
        "rev": number,
        "signed_by": person(),
        "signed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "files": hashes,
        "readings": sorted(readings(blk)),
        "neighbours": {n: {"rev": rev(n), "ports": ports(n, rev(n))} for n in constraints(blk).get("design", {}).get("neighbours", [])},
    }
    LOCK.mkdir(parents=True, exist_ok=True)
    (LOCK / f"{blk}.json").write_text(json.dumps(entry, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for name in COPIED:
        (SIGNED / blk / f"rev{number}").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(block_dir(blk) / name, SIGNED / blk / f"rev{number}" / name)
    print(f"signed {blk} revision {number} as {person()} ({len(files)} files)")
    if beside := [f"{n} revision {x['rev']}" for n, x in entry["neighbours"].items() if x["rev"]]:
        print(f"this also says that it fits {', '.join(beside)}")
    for name, what in (("issues.md", "SPEC readings"), ("changes.md", "change requests")):
        path = ROOT / "docs" / "blocks" / blk / name
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        closed, count = re.subn(r"(?m)^(- (?:SPEC|CHG)-\d+) \[open\]", r"\1 [fixed]", text)
        if count:
            path.write_text(closed, encoding="utf-8")
            print(f"accepted {count} open {what} in docs/blocks/{blk}/{name}")
    return PASS


def check(blk: str) -> int:
    entry = load().get(blk)
    if not entry:
        print(f"error: {blk} has no signature in flow/lock/; its owner runs make sign BLK={blk}")
        return ERROR
    signed = entry["files"]
    current = {p.relative_to(ROOT).as_posix() for p in locked_files(blk)}
    changed = [f for f, h in signed.items() if not (ROOT / f).is_file() or sha256(ROOT / f) != h]
    added = sorted(current - signed.keys())
    for f in changed:
        print(f"lock: changed or missing {f}")
    for f in added:
        print(f"lock: unsigned new locked file {f}")
    if changed or added:
        return FAIL
    print(f"lock: {len(signed)} files match the signature by {entry['signed_by']} at {entry['signed_at']}")
    return PASS


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("sign", "check"):
        print(__doc__)
        return ERROR
    if sys.argv[1] == "check":
        return check(sys.argv[2])
    import orchestrate  # knows who owns the block
    return orchestrate.approve(sys.argv[2], "sign")


if __name__ == "__main__":
    main_guard(main)
