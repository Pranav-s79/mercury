"""Gates G0..G3. Usage: gate.py <G0|G1|G2|G3> <blk>

Any check fail gives 1; all skipped gives 4; some skipped gives 3; else 0 (errors give 2).
Every gate rechecks the lock. On a G1 or G3 pass, rtl, tb and pd config go to runs/best/<blk>/.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lock  # noqa: E402
import sim  # noqa: E402
from common import (ERROR, FAIL, INCONCLUSIVE, NAMES, PASS, ROOT, RUNS, SKIPPED, TOOL, append_jsonl, block_dir,  # noqa: E402
                    combine, constraints, main_guard, all_rtl, rtl_dir, tree_hash)


def contract_ok(blk: str) -> int:
    path = block_dir(blk) / "contract.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"contract: {path.relative_to(ROOT).as_posix()} missing or invalid JSON: {exc}")
        return FAIL
    return PASS if isinstance(data, dict) else FAIL


def mutation(blk: str) -> int:
    return subprocess.run([sys.executable, str(TOOL / "flow" / "mutate.py"), blk], cwd=ROOT).returncode


def pd_basis(blk: str) -> str:
    """Fingerprint of what a layout is made from. A result made from anything else says nothing about the block as it is now."""
    cfg, own = constraints(blk).get("pd", {}), [block_dir(blk) / "pd" / n for n in ("config.mk", "constraint.sdc")]
    own = [f if f.is_file() else TOOL / "env" / "orfs" / f"{f.name}.tmpl" for f in own]
    return f"{tree_hash([*all_rtl(blk), *own])}-{cfg.get('platform')}-{cfg.get('clock_period_ns')}"


def pd_checks(blk: str) -> int:
    cfg = constraints(blk).get("pd", {})
    path = block_dir(blk) / "pd" / "metrics.json"
    if not path.is_file():
        print(f"skipped: no {path.relative_to(ROOT).as_posix()} (run make pd PD=2)")
        return SKIPPED
    runs, now = {s: e for s, e in json.loads(path.read_text()).items() if e.get("stage") == "pd2"}, pd_basis(blk)
    seeds = {s: e for s, e in runs.items() if e.get("of") == now}
    if old := sorted(runs.keys() - seeds.keys()):
        print(f"not counted: seed {', '.join(old)} was laid out from other RTL, settings or limits than there are now")
    if not seeds:
        print("skipped: pd/metrics.json has no PD-2 (full flow) seed runs of the block as it is now")
        return SKIPPED
    keys = cfg.get("metric_keys", {})
    margin = cfg["setup_margin_frac"] * cfg["clock_period_ns"]
    rules = {
        "setup_ws": lambda v: v >= margin,
        "hold_ws": lambda v: v >= 0,
        "drc_errors": lambda v: v == 0,
        "lvs_errors": lambda v: v == 0,
        "area_um2": lambda v: v <= cfg["max_area_um2"],
    }
    codes = []
    for seed, entry in sorted(seeds.items()):
        metrics = entry.get("metrics", {})
        for check, ok in rules.items():
            key = keys.get(check)
            value = metrics.get(key) if key else None
            if value is None:
                print(f"seed {seed} {check}: skipped (no metric_keys.{check} or key {key!r} missing)")
                codes.append(SKIPPED)
                continue
            good = ok(float(value))
            print(f"seed {seed} {check}: {value} {'ok' if good else 'FAIL'}")
            codes.append(PASS if good else FAIL)
    if len(seeds) < 3:
        print(f"inconclusive: {len(seeds)} PD-2 seeds, need 3 or more")
        codes.append(INCONCLUSIVE)
    return combine(codes)


def record(blk: str, gate: str, code: int, checks: dict) -> None:
    """The block's numbers in docs/blocks/<blk>/metrics.json, copied from the tools' own reports, not typed by an agent."""
    path = ROOT / "docs" / "blocks" / blk / "metrics.json"
    folder, data = Path(os.environ.get("AGENTFLOW_RUN_DIR", "")), json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    entry = {"run": os.environ.get("AGENTFLOW_RUN_ID"), "result": NAMES[code], "checks": {n: NAMES[c] for n, c in checks.items()}}
    if (folder / "mutation.json").is_file():
        found = json.loads((folder / "mutation.json").read_text())
        entry["mutation"] = {k: found[k] for k in ("kill_rate", "threshold", "killed", "survived", "equivalent", "invalid")}
    if (folder / "synth.json").is_file():
        entry["cells"] = {k: {"cells": v["cells"], "max_cells": v["max_cells"]} for k, v in json.loads((folder / "synth.json").read_text()).items()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data | {gate: entry}, indent=1) + "\n", encoding="utf-8")


def save_best(blk: str) -> None:
    base, best = block_dir(blk), RUNS / "best" / blk
    shutil.rmtree(best, ignore_errors=True)
    for part in ("rtl", "tb"):
        shutil.copytree(rtl_dir(blk) if part == "rtl" else base / part, best / part, ignore=shutil.ignore_patterns("__pycache__", "sim_build"))
    if (base / "pd" / "config.mk").is_file():
        (best / "pd").mkdir(parents=True)
        shutil.copy2(base / "pd" / "config.mk", best / "pd" / "config.mk")
    (best / "SOURCE_RUN").write_text(os.environ.get("AGENTFLOW_RUN_ID", "manual") + "\n")
    print(f"best: copied rtl, tb and pd config to runs/best/{blk}/")


CHECKS = {
    "G0": [("lock", lock.check), ("contract", contract_ok)],
    "G1": [("lock", lock.check), ("lint", sim.lint), ("sim", sim.sim), ("formal", sim.formal),
           ("trace", sim.trace), ("mutation", mutation)],
    "G2": [("lock", lock.check), ("synth", sim.synth)],
    "G3": [("lock", lock.check), ("pd", pd_checks)],
}


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1].upper() not in CHECKS:
        print(__doc__)
        return ERROR
    gate, blk = sys.argv[1].upper(), sys.argv[2]
    block_dir(blk)
    results = []
    for name, check in CHECKS[gate]:
        print(f"--- {gate} {name}", flush=True)
        if name == "mutation" and FAIL in [c for _, c in results]:
            print("not run: the RTL already fails a cheaper check")  # the gate fails either way
            results.append((name, SKIPPED))
            continue
        code = check(blk)
        results.append((name, code))
        print(f"--- {gate} {name}: {NAMES[code]}", flush=True)
    code = combine([c for _, c in results])
    print(f"{gate} {blk}: {NAMES[code]} (" + ", ".join(f"{n} {NAMES[c]}" for n, c in results) + ")")
    append_jsonl(RUNS / "gates.jsonl", {"run_id": os.environ.get("AGENTFLOW_RUN_ID"), "block": blk, "gate": gate,
                                        "exit_code": code, "checks": dict(results),
                                        "rtl": tree_hash(all_rtl(blk))})
    if os.environ.get("AGENTFLOW_RECORD"):  # only the orchestrator's own runs: an agent may not write this file
        record(blk, gate, code, dict(results))
    if code == PASS and gate in ("G1", "G3"):
        save_best(blk)
    return code


if __name__ == "__main__":
    os.chdir(ROOT)
    main_guard(main)
