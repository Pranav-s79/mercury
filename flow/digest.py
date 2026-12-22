"""Run a tool, keep its full log under runs/<id>/full.log, print a digest of 60 lines or less.

Usage: digest.py <name> -- <cmd...>
Exit code: the command's own code when it is 0..4 (the flow contract), 1 for any other
nonzero code, 2 when the command cannot be started.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ERROR, FAIL, NAMES, ROOT, new_run  # noqa: E402

MAX_LINES, WIDTH, CONTEXT, TAIL, PASS_TAIL = 60, 200, 10, 15, 6
# Not the bare word: designs have ports called error, and test names and docstrings mention them.
ERROR_RE = re.compile(r"(%Error|\b[Ee]rror:|\bsyntax error\b|\bERROR\b|\b(fatal|Fatal|FATAL)\b|\bFAIL\b(?!=)|\bfail\b(?!=)|Traceback)")
WARN_RE = re.compile(r"(%Warning|\bwarning\b)", re.I)


def digest(name: str, code: int, lines: list[str], log: Path) -> list[str]:
    errors = [i for i, line in enumerate(lines) if ERROR_RE.search(line)]
    warnings = sum(1 for line in lines if WARN_RE.search(line))
    out = [f"== {name}: exit {code} ({NAMES.get(code, 'fail')})  errors {len(errors)}  warnings {warnings}  "
           f"lines {len(lines)}"]
    # A pass needs no evidence beyond its last lines; every line here is re-read on each later turn.
    shown_tail = max(0, len(lines) - (TAIL if code else PASS_TAIL))
    if errors and code:
        first = errors[0]
        lo, hi = max(0, first - CONTEXT), min(len(lines), first + CONTEXT + 1)
        out.append(f"-- first error at line {first + 1}:")
        out += [f"{i + 1:>6}| {lines[i]}" for i in range(lo, hi)]
        shown_tail = max(shown_tail, hi)
    if shown_tail < len(lines):
        out.append("-- last lines:")
        out += [f"{i + 1:>6}| {lines[i]}" for i in range(shown_tail, len(lines))]
    out.append(f"-- full log: {log.relative_to(ROOT).as_posix()}")
    out = [line.replace(f"{ROOT.as_posix()}/", "").replace("runs/.hidden/", "") for line in out]
    out = [line if len(line) <= WIDTH else line[:WIDTH - 3] + "..." for line in out]
    assert len(out) <= MAX_LINES
    return out


def main() -> int:
    argv = sys.argv[1:]
    if len(argv) < 3 or argv[1] != "--":
        print("usage: digest.py <name> -- <cmd...>")
        return ERROR
    name, command = argv[0], argv[2:]
    run_id, folder = new_run(name)
    log = folder / "full.log"
    env = os.environ | {"AGENTFLOW_RUN_ID": run_id, "AGENTFLOW_RUN_DIR": str(folder), "PYTHONUNBUFFERED": "1"}
    try:
        with log.open("wb") as stream:
            code = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT).returncode
    except OSError as exc:
        log.write_text(f"cannot start {command[0]}: {exc}\n")
        code = ERROR
    if code not in range(5):
        code = FAIL
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    print("\n".join(digest(name, code, lines, log)))
    return code


if __name__ == "__main__":
    lines = [f"line {i}" for i in range(500)] + ["%Error: x"] + [f"after {i}" for i in range(500)]
    if os.environ.get("DIGEST_SELFTEST"):
        out = digest("t", 1, lines, ROOT / "runs" / "x" / "full.log")
        assert len(out) <= MAX_LINES and any("%Error" in line for line in out), out
        ok = digest("t", 0, lines, ROOT / "runs" / "x" / "full.log")
        assert len(ok) <= 9 and not any("%Error" in line for line in ok), ok
        assert ERROR_RE.search("a.sv:3: error: x") and ERROR_RE.search("ERROR: y") and not ERROR_RE.search("the error flag stays high")
        print("digest self-check ok")
        sys.exit(0)
    sys.exit(main())
