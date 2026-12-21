"""Operator mutants of the agent's RTL, run against the agent's tests (tb/test_*.py).

Usage: mutate.py <blk> [--max N] [--seed S] [--jobs J]
Writes runs/<id>/mutation.json. Exit 0 if kill rate >= [gate] mutation_kill_min, else 1;
4 when there is no RTL or no agent tests; 3 when no mutant compiles; 1 if the baseline fails.
A mutant that fails to compile counts neither way.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ERROR, FAIL, INCONCLUSIVE, PASS, SKIPPED, block_dir, constraints, is_package, main_guard, rtl_files  # noqa: E402
from sim import run_dir, simulate, test_dirs  # noqa: E402

# (name, pattern, replacement). Each match site gives one mutant.
OPERATORS = [
    ("eq_to_ne", r"(?<![=!<>])==(?!=)", "!="),
    ("ne_to_eq", r"!=(?!=)", "=="),
    ("zero_to_one", r"1'b0", "1'b1"),
    ("one_to_zero", r"1'b1", "1'b0"),
    ("plus1_to_minus1", r"\+\s*1(?![0-9'])", "- 1"),
    ("minus1_to_plus1", r"-\s*1(?![0-9'])", "+ 1"),
    ("and_to_or", r"&&", "||"),
    ("or_to_and", r"\|\|", "&&"),
    ("drop_not", r"~(?!\^)", ""),
    ("shl_to_shr", r"(?<!<)<<(?!<)", ">>"),
    ("shr_to_shl", r"(?<!>)>>(?!>)", "<<"),
    ("const_plus1", r"\b(\d+)'d(\d+)\b", lambda m: f"{m.group(1)}'d{int(m.group(2)) + 1}"),
    ("bin_flip_lsb", r"\b(?!1')(\d+)'b([01]*)([01])\b",
     lambda m: f"{m.group(1)}'b{m.group(2)}{1 - int(m.group(3))}"),
]


def code_spans(text: str) -> list[tuple[int, int]]:
    """Character ranges outside // and /* */ comments."""
    spans, pos = [], 0
    for m in re.finditer(r"//[^\n]*|/\*.*?\*/", text, re.S):
        spans.append((pos, m.start()))
        pos = m.end()
    spans.append((pos, len(text)))
    return spans


def used_elsewhere(line: str, others: str) -> bool:
    name = re.search(r"(\w+)\s*=", line)
    return not name or re.search(rf"\b{name[1]}\b", others) is not None


def mutants(files: list[Path]) -> list[dict]:
    found = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        spans = code_spans(text)
        package = is_package(path)
        others = "\n".join(p.read_text(encoding="utf-8") for p in files if p != path)
        for name, pattern, repl in OPERATORS:
            for m in re.finditer(pattern, text):
                if not any(a <= m.start() < b for a, b in spans):
                    continue
                new = repl(m) if callable(repl) else repl
                line = text.count("\n", 0, m.start()) + 1
                if package and not used_elsewhere(text.splitlines()[line - 1], others):
                    continue  # a shared constant this block never reads: no test could kill it
                found.append({"file": path.name, "op": name, "line": line, "start": m.start(), "end": m.end(),
                              "find": m.group(0), "replace": new})
    return found


def run_mutant(i: int, mut: dict, rtl: Path, out: Path, blk: str, dirs: list[Path]) -> tuple[str, dict]:
    work = out / f"m{i:03d}"
    shutil.copytree(rtl, work / "rtl")
    target = work / "rtl" / mut["file"]
    text = target.read_text(encoding="utf-8")
    target.write_text(text[:mut["start"]] + mut["replace"] + text[mut["end"]:], encoding="utf-8")
    code, detail = simulate(blk, rtl_files(work / "rtl"), dirs, work, quiet=True, first_fail=True)
    return {PASS: "survived", FAIL: "killed"}.get(code, "invalid"), detail


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("blk")
    parser.add_argument("--max", type=int, default=80, help="sample at most N mutants (0 = all)")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    args = parser.parse_args()
    blk, rtl = args.blk, block_dir(args.blk) / "rtl"
    files = rtl_files(rtl)
    dirs = test_dirs(blk, "agent")
    if not files or not dirs:
        print(f"skipped: needs RTL in designs/{blk}/rtl and agent tests in designs/{blk}/tb/test_*.py")
        return SKIPPED
    threshold = constraints(blk).get("gate", {}).get("mutation_kill_min")
    if threshold is None:
        print(f"error: designs/{blk}/constraints.toml needs [gate] mutation_kill_min")
        return ERROR
    out = run_dir("mutate")
    base, summary = simulate(blk, files, dirs, out / "baseline", quiet=True)
    if base != PASS:
        print(f"baseline: agent tests do not pass on the unmutated RTL ({summary}); mutation not measured")
        return FAIL
    pool = mutants(files)
    # ponytail: random sample caps runtime; raise --max or pass 0 when the block grows.
    if args.max and len(pool) > args.max:
        pool = sorted(random.Random(args.seed).sample(pool, args.max), key=lambda m: (m["file"], m["start"]))
    results = []
    # Each mutant is its own simulator process, so this stays well inside the machine's cores.
    with ProcessPoolExecutor(max_workers=args.jobs) as pool_exec:
        jobs = [pool_exec.submit(run_mutant, i, mut, rtl, out, blk, dirs) for i, mut in enumerate(pool)]
        for i, (mut, job) in enumerate(zip(pool, jobs)):
            mut["result"], mut["detail"] = job.result()
            results.append(mut["result"])
            print(f"m{i:03d} {mut['op']:<16} {mut['file']}:{mut['line']:<4} {mut['result']}", flush=True)
    killed, survived, invalid = (results.count(r) for r in ("killed", "survived", "invalid"))
    counted = killed + survived
    rate = killed / counted if counted else None
    (out / "mutation.json").write_text(json.dumps({"kill_rate": rate, "killed": killed, "survived": survived,
                                                    "invalid": invalid, "threshold": threshold,
                                                    "mutants": pool}, indent=1))
    alive = [f"m{i:03d} {m['file']}:{m['line']} {m['find']} -> {m['replace'] or '(dropped)'}" for i, m in enumerate(pool)
             if m["result"] == "survived"]
    print("survivors to kill next (first 8):\n  " + "\n  ".join(alive[:8]) if alive else "no survivors")
    if counted < 10:
        print(f"warning: only {counted} usable mutants, so the kill rate says little")
    print(f"mutation: killed {killed}, survived {survived}, invalid {invalid}, "
          f"kill rate {rate if rate is None else round(rate, 3)} (min {threshold})")
    if rate is None:
        return INCONCLUSIVE
    return PASS if rate >= threshold else FAIL


if __name__ == "__main__":
    main_guard(main)
