"""Shared paths, exit codes and helpers for the agentflow scripts."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import tomllib
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
# The project being worked on: the nearest folder upwards with an agentflow.toml, else the tool's own folder.
ROOT = next((p for p in (Path.cwd(), *Path.cwd().parents) if (p / "agentflow.toml").is_file()), TOOL).resolve()
RUNS = ROOT / "runs"
HIDDEN = RUNS / ".hidden"  # files a role must not see, kept here while it runs (dispatch.py)
PASS, FAIL, ERROR, INCONCLUSIVE, SKIPPED = 0, 1, 2, 3, 4
NAMES = {PASS: "pass", FAIL: "fail", ERROR: "error", INCONCLUSIVE: "inconclusive", SKIPPED: "skipped"}


class FlowError(Exception):
    """Actionable error: printed and mapped to exit code 2."""


def block_dir(blk: str) -> Path:
    path = ROOT / "designs" / blk
    if not blk or "/" in blk or "\\" in blk or not path.is_dir():
        known = ", ".join(sorted(p.parent.name for p in (ROOT / "designs").glob("*/constraints.toml"))) or "none yet"
        raise FlowError((f"unknown block {blk!r}" if blk else "say which block: BLK=<name>") + f"; blocks here: {known}")
    return path


def rtl_dir(blk: str) -> Path:
    """The block's RTL, also while it is hidden from the agent that writes the tests."""
    away = HIDDEN / "designs" / blk / "rtl"
    return away if away.is_dir() else block_dir(blk) / "rtl"


def constraints(blk: str) -> dict:
    path = block_dir(blk) / "constraints.toml"
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise FlowError(f"cannot read {path.relative_to(ROOT)}: {exc}") from exc


def is_package(path: Path) -> bool:
    return re.search(r"^\s*package\s", path.read_text(encoding="utf-8", errors="replace"), re.M) is not None


def rtl_files(rtl_dir: Path) -> list[Path]:
    """Compile order: files that declare a package first (every tool needs that), then by name.
    ponytail: a package that imports another must sort after it by name; add a real sort if that bites."""
    files = [p for p in rtl_dir.glob("*") if p.suffix in (".sv", ".v") and p.is_file()]
    return sorted(files, key=lambda p: (not is_package(p), p.name))


def all_rtl(blk: str, own: Path | None = None, above: tuple[str, ...] = ()) -> list[Path]:
    """The block's RTL with that of every block inside it, or nothing if it has none of its own yet.
    `own`: read the block's own part from here. Two children that carry the same package file count it once."""
    if blk in above:
        raise FlowError(f"children form a loop: {' -> '.join((*above, blk))}")
    files = rtl_files(own or rtl_dir(blk))
    if not files:
        return []
    for child in constraints(blk).get("design", {}).get("children", []):
        files += all_rtl(child, above=(*above, blk))
    once = {(p.name, p.read_bytes()): p for p in reversed(files)}
    return sorted(once.values(), key=lambda p: (not is_package(p), p.name, str(p)))


def new_run(name: str) -> tuple[str, Path]:
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{stamp}-{name}-{secrets.token_hex(2)}"
    path = RUNS / run_id
    path.mkdir(parents=True)
    return run_id, path


def combine(codes: list[int]) -> int:
    """Gate rule: any fail 1; any error 2; all skipped 4; some skipped or inconclusive 3; else 0."""
    if not codes:
        return SKIPPED
    if FAIL in codes:
        return FAIL
    if ERROR in codes:
        return ERROR
    if all(c == SKIPPED for c in codes):
        return SKIPPED
    if SKIPPED in codes or INCONCLUSIVE in codes:
        return INCONCLUSIVE
    return PASS


def sha256(path: Path) -> str:
    """Of the content, whatever the line endings: git on Windows rewrites those, and that must not void a signature."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def tree_hash(paths: list[Path]) -> str:
    """One hash over names and contents, for telling versions of a file set apart."""
    lines = "".join(f"{p.name} {sha256(p)}\n" for p in sorted(paths))
    return hashlib.sha256(lines.encode()).hexdigest()[:16]


def bench_files() -> list[str]:
    """Tracked and untracked-but-not-ignored files, relative POSIX paths."""
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT,
                         capture_output=True, check=True).stdout.decode()
    return sorted(p for p in out.split("\0") if p and (ROOT / p).is_file())


def append_jsonl(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, sort_keys=True) + "\n")


def run_log() -> list[dict]:
    """Every agent run on record, in order within a block. One file per block, so two people never write the same one."""
    return [json.loads(x) for f in sorted((ROOT / "flow" / "log").glob("*.jsonl")) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]


def log_run(record: dict) -> None:
    (ROOT / "flow" / "log").mkdir(parents=True, exist_ok=True)
    append_jsonl(ROOT / "flow" / "log" / f"{record['block']}.jsonl", record)


def main_guard(func) -> None:
    """Run a script main, mapping FlowError to exit 2 with a clear message."""
    try:
        sys.exit(func())
    except FlowError as exc:
        print(f"error: {exc}")
        sys.exit(ERROR)


def person() -> str:
    """Whoever is at the keyboard, by their git name. Signatures and approvals are recorded under it."""
    return subprocess.run(["git", "config", "user.name"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or "unknown"


def held(name: str) -> bool:
    """A running process holds runs/<name>. The lock dies with its process, so a crash cannot leave it stuck."""
    try:
        import fcntl
        with (RUNS / name).open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except ImportError:  # Windows: work runs in WSL, looking works anywhere
        return (RUNS / "job.json").is_file()
    except FileNotFoundError:
        return False
    except OSError:
        return True


def agent_env() -> bool:
    """Inside an agent run, or while one is active in this folder. The bounds check would undo a decision written
    meanwhile, and an open session's sub-agents look just like the person."""
    return bool(os.environ.get("AGENTFLOW_ROLE")) or held(".dispatch.lock")


BUSY = "only a person decides this, and not while an agent is working. Wait for it, or: make stop"


def stoppable() -> None:
    """Closing the terminal or a kill ends a run the same tidy way as Ctrl-C. A command started in the background by a script or an
    AI session is born ignoring Ctrl-C, and so is everything it starts: undone here, or make stop NOW=1 could not end a job tidily."""
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, signal.default_int_handler)
