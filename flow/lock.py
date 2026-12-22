"""Human-signed hashes of a block's locked files, kept in flow/lock.json.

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
from common import BUSY, ERROR, FAIL, PASS, ROOT, FlowError, agent_env, block_dir, main_guard, person, sha256  # noqa: E402

LOCK = ROOT / "flow" / "lock.json"
SIGNED = ROOT / "flow" / "signed"
COPIED = ("spec.md", "constraints.toml", "contract.json")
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
    return json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.is_file() else {}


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


def changes(blk: str, since: int, names: tuple[str, ...], until: int | None = None) -> str:
    """Diff of signed files between two revisions, or up to the files as they are now."""
    out = ""
    for name in names:
        sides = []
        for n in (since, until):
            path = (block_dir(blk) if n is None else SIGNED / blk / f"rev{n}") / name
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            if name.endswith(".json"):
                try:  # one value per line; a moved line number would make every rule look changed
                    text = json.dumps(without(json.loads(text), BOOKKEEPING), indent=1)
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
    data = load()
    hashes = {p.relative_to(ROOT).as_posix(): sha256(p) for p in files}
    old = data.get(blk, {})
    number = old.get("rev", 0) + (old.get("files") != hashes)
    data[blk] = {
        "rev": number,
        "signed_by": person(),
        "signed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "files": hashes,
    }
    LOCK.parent.mkdir(exist_ok=True)
    LOCK.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for name in COPIED:
        (SIGNED / blk / f"rev{number}").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(block_dir(blk) / name, SIGNED / blk / f"rev{number}" / name)
    print(f"signed {blk} revision {number} as {person()} ({len(files)} files)")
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
        print(f"error: {blk} has no signature in flow/lock.json; its owner runs make sign BLK={blk}")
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
