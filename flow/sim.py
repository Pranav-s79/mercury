"""Tool runners: lint (Verilator), sim (cocotb on Icarus), formal (SymbiYosys), synth (Yosys).

Usage: sim.py <ref|lint|sim|formal|trace|synth> <blk> [--tests public|agent|all] [--rtl DIR]
Exit codes: 0 pass, 1 fail, 2 error, 3 inconclusive, 4 skipped.
"""

from __future__ import annotations

import argparse
import ast
import json
import operator
import os
import re
import shutil
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ERROR, FAIL, INCONCLUSIVE, PASS, ROOT, SKIPPED, FlowError, block_dir, combine,  # noqa: E402
                    all_rtl, constraints, is_package, main_guard, new_run, rtl_dir)


def run_dir(name: str) -> Path:
    """The digest's run folder when called through make, else a new one."""
    env = os.environ.get("AGENTFLOW_RUN_DIR")
    return Path(env) if env else new_run(name)[1]


def param_sets(blk: str) -> list[dict]:
    return constraints(blk).get("sim", {}).get("params", [{}]) or [{}]


def top_of(blk: str) -> str:
    """The module's name: what the contract says, since that is what gets signed, else what constraints.toml asks for."""
    try:
        top = contract(blk).get("top")
    except (OSError, ValueError, AttributeError):
        top = None
    top = top or constraints(blk).get("design", {}).get("top")
    if not top:
        raise FlowError(f"designs/{blk}/constraints.toml needs [design] top")
    return top


def tag(params: dict) -> str:
    return "_".join(f"{k}{v}" for k, v in params.items()) or "default"


def need_rtl(blk: str, rtl: Path | None) -> list[Path] | None:
    files = all_rtl(blk, rtl)
    if not files:
        print(f"skipped: no .sv/.v files in {(rtl or rtl_dir(blk))}")
        return None
    return files


# ---------------------------------------------------------------- contract
def contract(blk: str) -> dict:
    return json.loads((block_dir(blk) / "contract.json").read_text(encoding="utf-8"))


def contract_params(blk: str) -> dict:
    """Default values of the contract's parameters."""
    given = contract(blk).get("parameters") or {}
    pairs = given.items() if isinstance(given, dict) else ((p.get("name"), p) for p in given if isinstance(p, dict))
    return {k: v.get("default") if isinstance(v, dict) else v for k, v in pairs}


def width(text: object, params: dict) -> int:
    """A port width: a number, or arithmetic on the parameters, $clog2 included."""
    def value(node: ast.AST) -> int:
        match node:
            case ast.Expression(body=x): return value(x)
            case ast.Constant(value=int() as x): return x
            case ast.Name(id=x) if isinstance(params.get(x), int): return params[x]
            case ast.BinOp(left=a, op=op, right=b) if type(op) in OPS: return OPS[type(op)](value(a), value(b))
            case ast.Call(func=ast.Name(id="clog2"), args=[x]): return max(0, value(x) - 1).bit_length()
        raise ValueError
    try:
        return value(ast.parse(str(text).replace("$clog2", "clog2").strip(), mode="eval"))
    except (ValueError, SyntaxError, ZeroDivisionError):
        raise FlowError(f"port width {text!r} is not a number or arithmetic on the parameters {sorted(params)}") from None


OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.FloorDiv: operator.floordiv, ast.Div: operator.floordiv,
       ast.Pow: operator.pow}


def port_problems(blk: str, files: list[Path], params: dict, out: Path) -> list[str]:
    """The RTL's ports against the contract's, at one param set. Yosys reads the RTL."""
    want = {p["name"]: ({"in": "input", "out": "output"}.get(p["dir"], p["dir"]), width(p["width"], contract_params(blk) | params))
            for p in contract(blk).get("ports") or []}
    if not want or any(" " in str(f) for f in (*files, out)):
        return []
    top, dump, script = top_of(blk), out / f"ports_{tag(params)}.json", out / f"ports_{tag(params)}.ys"
    script.write_text("\n".join(["read_verilog -sv " + " ".join(map(str, files)), *(f"chparam -set {k} {v} {top}" for k, v in params.items()),
                                 f"hierarchy -top {top}", "proc", f"write_json {dump}"]) + "\n", encoding="utf-8")
    if subprocess.run(["yosys", "-q", "-s", str(script)]).returncode != 0:
        return ["yosys cannot read the RTL (above)"]
    module = next(m for m in json.loads(dump.read_text())["modules"].values() if "top" in m.get("attributes", {}))
    have = {n: (p["direction"], len(p["bits"])) for n, p in module["ports"].items()}
    show = lambda p: f"{p[0]} of {p[1]} bits" if p else "missing"  # noqa: E731
    return [f"port {n}: contract says {show(want.get(n))}, RTL has {show(have.get(n))}"
            for n in sorted(want.keys() | have.keys()) if want.get(n) != have.get(n)]


def covered(blk: str) -> dict[str, list[str]]:
    """{rule id: tests and assertions that name it}. A test names rules in its docstring, an assertion on its own line."""
    out: dict[str, list[str]] = {}
    base = block_dir(blk)
    for path in sorted([*(base / "tb").glob("test_*.py"), *(base / "tb" / "public").glob("test_*.py")]):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.AsyncFunctionDef) and any("test" in ast.unparse(d) for d in node.decorator_list):
                for rule in RULE.findall(ast.get_docstring(node) or ""):
                    out.setdefault(rule, []).append(node.name)
    for path in sorted(p for p in (base / "sva").glob("*") if p.suffix in (".sv", ".v", ".sva")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if re.search(r"\bassert\b", line.split("//")[0]):
                name = re.match(r"\s*(?:if\s*\(.*?\)\s*)?(\w+)\s*:", line)
                for rule in RULE.findall(line.partition("//")[2]):
                    out.setdefault(rule, []).append(name[1] if name else f"assertion in {path.name}")
    return {rule: list(dict.fromkeys(names)) for rule, names in out.items()}


RULE = re.compile(r"\bR\d+\b")


def trace(blk: str, rtl: Path | None = None) -> int:
    """Every requirement in the contract is named by a test or an assertion, and no test names one that is gone."""
    rules = [r["id"] for r in contract(blk).get("rules") or [] if isinstance(r, dict) and "id" in r]
    if not rules:
        print("skipped: the contract has no rules with ids")
        return SKIPPED
    have = covered(blk)
    missing, stale = [r for r in rules if r not in have], sorted(set(have) - set(rules))
    if missing:
        print(f"trace: no test or assertion names {', '.join(missing)}. A test names its rules in its docstring, an assertion in a comment on its line")
    for rule in stale:
        print(f"trace: {', '.join(have[rule])} names {rule}, which is not in the contract")
    print(f"trace: {len(rules) - len(missing)} of {len(rules)} rules have a test")
    return FAIL if missing or stale else PASS


# ---------------------------------------------------------------- ref
def ref(blk: str, rtl: Path | None = None) -> int:
    """The contract lists the ports, and the reference model passes its own self-check without a simulator."""
    try:
        ports = contract(blk).get("ports")
    except (OSError, ValueError, AttributeError) as exc:
        print(f"ref: contract.json is missing or not a JSON object: {exc}")
        return FAIL
    if not isinstance(ports, list) or not ports or not all(isinstance(p, dict) and {"name", "dir", "width"} <= p.keys() for p in ports):
        print("ref: contract.json needs ports: a list of {name, dir, width}")
        return FAIL
    if not all(p["dir"] in ("in", "out", "inout") for p in ports):
        print("ref: every port's dir is in, out or inout")
        return FAIL
    try:
        for params in param_sets(blk):
            [width(p["width"], contract_params(blk) | params) for p in ports]
    except FlowError as exc:
        print(f"ref: {exc}")
        return FAIL
    ids = [r.get("id") if isinstance(r, dict) and r.get("text") else None for r in contract(blk).get("rules") or [None]]
    if not all(isinstance(i, str) and re.fullmatch(r"R\d+", i) for i in ids) or len(set(ids)) < len(ids):
        print('ref: contract.json needs rules: a list of {"id": "R1", "text": ...}, one testable requirement each, every id once')
        return FAIL
    if (top := top_of(blk)) in [p["name"] for p in ports]:
        print(f'ref: port {top} is called like the module itself, which the simulators cannot handle. Rename the module, not the port: '
              f'"top": "{top}_core" in contract.json. Log it as a SPEC reading')
        return FAIL
    model = block_dir(blk) / "ref" / "model.py"
    if not model.is_file():
        print(f"ref: no designs/{blk}/ref/model.py")
        return FAIL
    code = subprocess.run([sys.executable, "-B", "model.py"], cwd=model.parent, timeout=60).returncode
    print(f"ref: contract.json ok; model.py {'ok' if code == 0 else f'FAIL, exit {code}'}")
    return PASS if code == 0 else FAIL


# ---------------------------------------------------------------- lint
def lint(blk: str, rtl: Path | None = None) -> int:
    files = need_rtl(blk, rtl)
    if files is None:
        return SKIPPED
    codes = []
    # One block never uses every constant of a shared package. Everything else in packages is still linted.
    config = run_dir("lint") / "packages.vlt"
    packages = [f for f in files if is_package(f)]
    config.write_text("`verilator_config\n" + "".join(f'lint_off -rule UNUSEDPARAM -file "*/{f.name}"\n' for f in packages))
    for params in param_sets(blk):
        argv = ["verilator", "--lint-only", "-Wall", "--top-module", top_of(blk), *([str(config)] if packages else []),
                *(f"-G{k}={v}" for k, v in params.items()), *map(str, files)]
        print(f"lint [{tag(params)}]: {' '.join(argv)}", flush=True)
        code = subprocess.run(argv).returncode
        print(f"lint [{tag(params)}]: {'clean' if code == 0 else f'exit {code}'}", flush=True)
        codes.append(PASS if code == 0 else FAIL)
        if code == 0:
            wrong = port_problems(blk, files, params, run_dir("lint"))
            print("\n".join(f"ERROR: {w}" for w in wrong) or f"ports [{tag(params)}]: as in the contract", flush=True)
            codes.append(FAIL if wrong else PASS)
    return combine(codes)


# ---------------------------------------------------------------- sim
def junit(path: Path) -> tuple[int, int]:
    """(tests, failures) from a cocotb JUnit file; failures include errors."""
    cases = ET.parse(path).getroot().iter("testcase")
    total = failed = 0
    for case in cases:
        total += 1
        failed += any(child.tag in ("failure", "error") for child in case)
    return total, failed


def test_dirs(blk: str, which: str) -> list[Path]:
    tb = block_dir(blk) / "tb"
    dirs = {"public": [tb / "public"], "agent": [tb], "all": [tb / "public", tb]}[which]
    return [d for d in dirs if any(d.glob("test_*.py"))]


def simulate(blk: str, files: list[Path], dirs: list[Path], out: Path, quiet: bool = False,
             first_fail: bool = False) -> tuple[int, dict]:
    """Build and run every param set. Returns (code, {tag: summary}). Build failure is ERROR.
    first_fail stops at the first failing param set, which is all a mutant needs."""
    from cocotb_tools.runner import get_runner

    modules = sorted({p.stem for d in dirs for p in d.glob("test_*.py")})
    for d in dirs:  # the runner builds the simulator's PYTHONPATH from sys.path
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
    runner, codes, summary = get_runner("icarus"), [], {}
    for params in param_sets(blk):
        build = out / f"sim_{tag(params)}"
        log = build / "sim.log" if quiet else None
        try:
            build.mkdir(parents=True, exist_ok=True)
            runner.build(sources=files, hdl_toplevel=top_of(blk), parameters=params, build_dir=build,
                         build_args=["-g2012"], timescale=("1ns", "1ps"), always=True, log_file=log)
            results = runner.test(test_module=modules, hdl_toplevel=top_of(blk), build_dir=build,
                                  test_dir=build, results_xml=str(build / "results.xml"),
                                  extra_env={k: str(v) for k, v in params.items()},
                                  timescale=("1ns", "1ps"), log_file=log)
        except (Exception, SystemExit) as exc:  # compile error, simulator crash
            summary[tag(params)] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
            codes.append(ERROR)
            continue
        try:
            total, failed = junit(Path(results))
        except (OSError, ET.ParseError) as exc:
            summary[tag(params)] = {"error": f"unreadable JUnit: {exc}"}
            codes.append(ERROR)
            continue
        summary[tag(params)] = {"tests": total, "failed": failed}
        codes.append(INCONCLUSIVE if total == 0 else FAIL if failed else PASS)
        if first_fail and failed:
            break
    return combine(codes), summary


def sim(blk: str, which: str = "all", rtl: Path | None = None) -> int:
    files = need_rtl(blk, rtl)
    if files is None:
        return SKIPPED
    dirs = test_dirs(blk, which)
    if not dirs:
        print(f"skipped: no test_*.py for --tests {which}")
        return SKIPPED
    code, summary = simulate(blk, files, dirs, run_dir("sim"))
    for key, value in summary.items():
        print(f"sim [{key}]: {json.dumps(value)}")
    return code


# ---------------------------------------------------------------- formal
def formal(blk: str) -> int:
    scripts = sorted((block_dir(blk) / "sva").glob("*.sby"))
    if not scripts:
        print(f"skipped: no .sby in designs/{blk}/sva/")
        return SKIPPED
    if not (files := all_rtl(blk)):
        print(f"error: designs/{blk}/sva has .sby files but rtl/ is empty")
        return ERROR
    out, codes = run_dir("formal"), []
    # Run on a copy, so ../rtl/ in a .sby file resolves even while the RTL is hidden from its author.
    shutil.copytree(block_dir(blk) / "sva", out / "src" / "sva", dirs_exist_ok=True)
    shutil.copytree(rtl_dir(blk), out / "src" / "rtl", dirs_exist_ok=True)
    for path in files:  # the blocks inside this one
        here = out / "src" / "rtl" / path.name
        if here.is_file() and here.read_bytes() != path.read_bytes():
            print(f"error: two different RTL files are called {path.name}; one of the blocks has to rename its own")
            return ERROR
        shutil.copyfile(path, here)
    for script in scripts:
        if re.search(r"^\s*(\w+:\s*)?mode\s+prep\b", script.read_text(encoding="utf-8"), re.M):
            print(f"error: {script.name} uses mode prep, which proves nothing")
            codes.append(ERROR)
            continue
        copy = out / "src" / "sva" / script.name  # packages first: a plain *.sv would go by name
        copy.write_text(script.read_text(encoding="utf-8").replace("rtl/*.sv", " ".join(f"rtl/{p.name}" for p in files)), encoding="utf-8")
        prefix = out / f"formal_{script.stem}"
        sby_log = out / f"{script.stem}.log"  # hundreds of progress lines; show only what went wrong
        with sby_log.open("w") as stream:
            code = sby(out / "src" / "sva", script.name, prefix, stdout=stream, stderr=subprocess.STDOUT)
        for line in sby_log.read_text(errors="replace").splitlines():
            if re.search(r"ERROR|[Aa]ssert failed|[Uu]nreached|not found|counterexample trace|Traceback|ModuleNotFound", line):
                print(re.sub(r"^SBY +[\d:]+ \[(?:\S*/)?([^\]/]+)\]", r"\1", line))
        started = [d for d in out.glob(f"formal_{script.stem}*") if d.is_dir()]
        workdirs = [d for d in started if (d / "status").is_file()]
        before = len(codes)
        if not workdirs:
            print(f"formal {script.name}: no status file (sby exit {code})")
            codes.append(ERROR)
            continue
        for wd in workdirs:
            status = (wd / "status").read_text().split()[0]
            log = (wd / "logfile.txt").read_text(errors="replace") if (wd / "logfile.txt").is_file() else ""
            unreached = re.search(r"[Uu]nreached cover", log)
            print(f"formal {wd.name}: {status}" + (", with unreached cover statements" if unreached else ""))
            # sby ran and choked on the .sby or the SVA: that is the test writer's to fix, not a broken bench
            codes.append(FAIL if status in ("FAIL", "ERROR") or unreached else
                         PASS if status == "PASS" else INCONCLUSIVE if status in ("UNKNOWN", "TIMEOUT") else ERROR)
        # sby exits 0 only when every task passed: a killed or crashed run must not count on the tasks it finished
        if len(workdirs) < len(started) or (code != 0 and all(c == PASS for c in codes[before:])):
            print(f"ERROR: {script.name} did not finish: {len(workdirs)} of {len(started)} started tasks have a result (sby exit {code})")
            codes.append(ERROR)
    return combine(codes)


def sby(folder: Path, script: str, prefix: Path, limit: float = 1800, **kw) -> int:
    """sby is a system tool: its `env python3` must not find our virtualenv, which lacks its modules.
    A solver can hang for ever, so sby and everything it started is killed after `limit` seconds."""
    ours = str(Path(sys.prefix) / "bin")
    env = os.environ | {"PATH": os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep) if p != ours)}
    proc = subprocess.Popen(["sby", "-f", "--prefix", str(prefix), script], cwd=folder, env=env, start_new_session=True, **kw)
    try:
        return proc.wait(limit)
    except subprocess.TimeoutExpired:
        print(f"ERROR: {script} was still running after {limit} s; stopped")
        return ERROR
    finally:  # also when make itself is interrupted: no solver may be left behind
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


# ---------------------------------------------------------------- synth
def stat_cells(stat: dict, top: str) -> dict[str, int]:
    design = stat.get("design") or stat.get("modules", {}).get(f"\\{top}") or {}
    return {k: int(v) for k, v in design.get("num_cells_by_type", {}).items()}


def synth(blk: str, rtl: Path | None = None) -> int:
    files = need_rtl(blk, rtl)
    if files is None:
        return SKIPPED
    top, out = top_of(blk), run_dir("synth")
    limit = constraints(blk).get("synth", {}).get("max_cells")
    codes, report = [], {}
    for params in param_sets(blk):
        stat_file = out / f"stat_{tag(params)}.json"
        if any(" " in str(p) for p in (*files, stat_file)):
            raise FlowError("yosys script paths cannot contain spaces; move the bench to a path without spaces")
        lines = ["read_verilog -sv " + " ".join(map(str, files))]
        if params:
            lines.append("chparam " + " ".join(f"-set {k} {v}" for k, v in params.items()) + f" {top}")
        lines += [f"hierarchy -check -top {top}", f"synth -flatten -top {top}", "check -assert",
                  f"tee -q -o {stat_file} stat -json"]
        script = out / f"synth_{tag(params)}.ys"
        script.write_text("\n".join(lines) + "\n", encoding="utf-8")
        code = subprocess.run(["yosys", "-q", "-l", str(out / f"yosys_{tag(params)}.log"), "-s", str(script)]).returncode
        if code != 0:
            print(f"synth [{tag(params)}]: yosys exit {code} (check -assert or elaboration failed)")
            codes.append(FAIL)
            continue
        cells = stat_cells(json.loads(stat_file.read_text()), top)
        total = sum(cells.values())
        latches = {k: v for k, v in cells.items() if "DLATCH" in k.upper()}
        blackboxes = {k: v for k, v in cells.items() if not k.startswith("$")}
        over = limit is not None and total > limit
        report[tag(params)] = {"cells": total, "latches": latches, "blackboxes": blackboxes, "max_cells": limit}
        print(f"synth [{tag(params)}]: cells {total}" + (f" / max {limit}" if limit else "")
              + f", latches {sum(latches.values())}, blackboxes {sum(blackboxes.values())}")
        codes.append(FAIL if latches or blackboxes or over or total == 0 else PASS)
    (out / "synth.json").write_text(json.dumps(report, indent=1))
    return combine(codes)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tool", choices=["ref", "lint", "sim", "formal", "trace", "synth"])
    parser.add_argument("blk")
    parser.add_argument("--tests", choices=["public", "agent", "all"], default="all")
    parser.add_argument("--rtl", type=Path, help="RTL folder to use instead of designs/<blk>/rtl")
    args = parser.parse_args()
    rtl = args.rtl.resolve() if args.rtl else None
    if args.tool == "sim":
        return sim(args.blk, args.tests, rtl)
    if args.tool == "formal":
        return formal(args.blk)
    return {"ref": ref, "lint": lint, "trace": trace, "synth": synth}[args.tool](args.blk, rtl)


if __name__ == "__main__":
    os.chdir(ROOT)
    main_guard(main)
