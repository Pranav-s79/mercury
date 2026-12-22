"""Human-signed hashes of a block's locked files, kept in flow/lock.json.

Usage: make sign BLK=<blk>  (the owner only: refused inside an agent run)
       lock.py check <blk>  (exit 0 match, 1 changed, 2 not signed)
Signing accepts the open SPEC readings in the block's issues, and marks them fixed.
Locked: designs/<blk>/spec.md, constraints.toml, contract.json and tb/public/*.
"""

from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ERROR, FAIL, PASS, ROOT, FlowError, agent_env, block_dir, main_guard, person, sha256  # noqa: E402

LOCK = ROOT / "flow" / "lock.json"


def locked_files(blk: str) -> list[Path]:
    base = block_dir(blk)
    files = [base / "spec.md", base / "constraints.toml", base / "contract.json"]
    files += sorted(p for p in (base / "tb" / "public").glob("*") if p.is_file() and "__pycache__" not in p.parts)
    return files


def load() -> dict:
    return json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.is_file() else {}


def sign(blk: str) -> int:
    if agent_env():
        raise FlowError("signing is for humans; refused inside an agent run")
    files = locked_files(blk)
    missing = [p.relative_to(ROOT).as_posix() for p in files if not p.is_file()]
    if missing:
        raise FlowError(f"cannot sign, missing: {', '.join(missing)}")
    data = load()
    data[blk] = {
        "signed_by": person(),
        "signed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "files": {p.relative_to(ROOT).as_posix(): sha256(p) for p in files},
    }
    LOCK.parent.mkdir(exist_ok=True)
    LOCK.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"signed {len(files)} files for {blk} as {person()}")
    issues = ROOT / "docs" / "blocks" / blk / "issues.md"
    text = issues.read_text(encoding="utf-8") if issues.is_file() else ""
    closed, count = re.subn(r"(?m)^(- SPEC-\d+) \[open\]", r"\1 [fixed]", text)
    if count:
        issues.write_text(closed, encoding="utf-8")
        print(f"accepted {count} open SPEC readings in docs/blocks/{blk}/issues.md")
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
