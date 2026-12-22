"""Decide what a block needs next, and hand it out. The person who owns the block sets how far it may go.

Usage: orchestrate.py next    [blk]                   show where each block stands and what comes next; runs nothing
       orchestrate.py go      <blk> [--upto STAGE]    work until a stop point; --once for a single step
       orchestrate.py approve <blk> <stage>           accept a result, or adopt work a person did by hand
       orchestrate.py reject  <blk> <stage> <why...>  redo it; the reason goes into the block's issues
       orchestrate.py retry   <blk>                   allow more rounds after it got stuck
Settings, all optional, in designs/<blk>/flow.toml:
  owner = ["name"]           only these git users may run or approve (default: anyone)
  stop_after = "arch"        never go past this stage
  ask = ["arch", "verify", "pd"]   wait for a person after these (the default; [] means only the signature)
  skip = ["pd"]              leave these out
  verif = "after_rtl"        or "with_rtl": write the tests before seeing any RTL
  max_rounds = 3             tries before it stops and asks
  budget_tokens = 2000000    new input + output for the whole block; no limit when left out
Exit: 0 finished or waiting for a person, 1 stuck, 2 error.
State is flow/state/<blk>.json, committed, so everyone who pulls sees the same picture. Each result is tied to
the content of the files it was based on: change the spec or the RTL and whatever depended on it is due again.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lock  # noqa: E402
from common import (ERROR, FAIL, INCONCLUSIVE, PASS, ROOT, RUNS, SKIPPED, TOOL, FlowError, agent_env, block_dir,  # noqa: E402
                    constraints, main_guard, person, sha256)
from membank import Bank  # noqa: E402

LOCKED = ["spec.md", "constraints.toml", "contract.json", "tb/public/*"]
# stage: (needs, role or gate that does it, files its result depends on, files it produces)
STAGES = {
    "spec": ([], "spec", ["spec.md", "constraints.toml"], ["contract.json"]),
    "sign": (["spec"], "person", LOCKED, []),
    "arch": (["sign"], "arch", LOCKED, ["ADR"]),
    "rtl": (["arch"], "rtl", [*LOCKED, "ADR"], ["rtl/*.sv", "rtl/*.v"]),
    "tests": (["rtl"], "verif", LOCKED, ["tb/test_*.py"]),
    "verify": (["rtl", "tests"], "G1", [*LOCKED, "rtl/*", "tb/*.py", "sva/*"], []),
    "synth": (["verify"], "G2", [*LOCKED, "rtl/*"], []),
    "pd": (["synth"], "pd", [*LOCKED, "rtl/*", "pd/config.mk"], ["pd/metrics.json"]),
    "docs": (["pd"], "docs", [*LOCKED, "rtl/*", "pd/metrics.json"], []),
}
DEFAULTS = {"owner": [], "stop_after": None, "ask": ["arch", "verify", "pd"], "skip": [], "verif": "after_rtl",
            "max_rounds": 3, "budget_tokens": None}
STATE = ROOT / "flow" / "state"


# ---------------------------------------------------------------- settings and facts
def settings(blk: str) -> dict:
    path = block_dir(blk) / "flow.toml"
    try:
        given = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except tomllib.TOMLDecodeError as exc:
        raise FlowError(f"designs/{blk}/flow.toml: {exc}") from exc
    cfg = DEFAULTS | given
    bad = [k for k in given if k not in DEFAULTS]
    bad += [s for k in ("ask", "skip") for s in cfg[k] if s not in STAGES]
    bad += [cfg["stop_after"]] if cfg["stop_after"] not in (None, *STAGES) else []
    bad += [cfg["verif"]] if cfg["verif"] not in ("after_rtl", "with_rtl") else []
    bad += ["sign cannot be skipped"] if "sign" in cfg["skip"] else []
    bad += ["max_rounds must be 1 or more"] if not isinstance(cfg["max_rounds"], int) or cfg["max_rounds"] < 1 else []
    if bad:  # a typo here must not quietly remove a stop point
        raise FlowError(f"designs/{blk}/flow.toml: not understood: {', '.join(map(str, bad))}; stages: {', '.join(STAGES)}")
    return cfg


def matches(blk: str, patterns: list[str]) -> list[Path]:
    base, found = block_dir(blk), []
    for p in patterns:
        if p == "ADR":
            longer = [d.name for d in base.parent.iterdir() if d.name.startswith(f"{blk}-")]  # fifo must not claim fifo-async's
            found += [f for f in (ROOT / "docs" / "adr").glob(f"[0-9]*-{blk}-*.md")
                      if not any(f"-{name}-" in f.name for name in longer)]
        else:
            found += base.glob(p)
    return sorted({f for f in found if f.is_file() and f.name != ".gitkeep"})


def produced(blk: str, stage: str) -> bool:
    """The files a stage is meant to leave behind exist (a stub contract does not count)."""
    if stage == "spec":
        try:
            data = json.loads((block_dir(blk) / "contract.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(data, dict) and "ports" in data and not str(data.get("status", "")).startswith("stub")
    return bool(matches(blk, STAGES[stage][3]))


def inputs(blk: str, stage: str) -> str:
    text = "".join(f"{f.relative_to(ROOT).as_posix()} {sha256(f)}\n" for f in matches(blk, STAGES[stage][2]))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def load(blk: str) -> dict:
    path = STATE / f"{blk}.json"
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:  # usually an unresolved merge conflict
        raise FlowError(f"flow/state/{blk}.json is not valid JSON ({exc}); resolve the merge or delete it to start over") from exc


def save(blk: str, state: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / f"{blk}.tmp"
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(STATE / f"{blk}.json")


def record(blk: str, stage: str, entry: dict | None) -> None:
    """Change one stage, on top of whatever is on disk now: a person may have approved something meanwhile."""
    state = load(blk)
    state.pop(stage, None)
    if entry is not None:
        state[stage] = entry
    save(blk, state)


def over_budget(blk: str, cfg: dict) -> str:
    used, limit = tokens_used(blk), cfg["budget_tokens"]
    return f"budget used up ({used:,} of {limit:,} tokens); raise budget_tokens to go on" if limit is not None and used >= limit else ""


def tokens_used(blk: str) -> int:
    path, total = RUNS / "runs.jsonl", 0
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        run = json.loads(line) if line.strip() else {}
        if run.get("block") == blk:
            known = [run.get(k) for k in ("input_tokens", "cache_write_tokens", "output_tokens")]
            # a worker that reports nothing still counts for the prompt it was given
            total += sum(x or 0 for x in known) or run.get("prompt_chars", 0) // 4
    return total


def children(blk: str) -> list[str]:
    return constraints(blk).get("design", {}).get("children", [])


# ---------------------------------------------------------------- where the block stands
def survey(blk: str, cfg: dict, state: dict, seen: tuple = ()) -> dict[str, tuple[str, str]]:
    """{stage: (status, note)}. Status: done, skip, ready, wait (for a person), stuck, blocked."""
    if blk in seen:
        raise FlowError(f"children form a loop: {' -> '.join((*seen, blk))}")
    out: dict[str, tuple[str, str]] = {}
    for stage, (needs, doer, _, made) in STAGES.items():
        if stage == "tests" and cfg["verif"] == "with_rtl":
            needs = ["arch"]
        missing = [n for n in needs if out[n][0] not in ("done", "skip")]
        if missing:
            out[stage] = ("blocked", f"needs {', '.join(missing)}")
            continue
        if stage in cfg["skip"]:
            out[stage] = ("skip", "left out in flow.toml")
            continue
        if stage == "rtl":
            waiting = [c for c in children(blk) if survey(c, settings(c), load(c), (*seen, blk))["verify"][0] != "done"]
            if waiting:
                out[stage] = ("blocked", f"child blocks not verified yet: {', '.join(waiting)}")
                continue
        rec, now = state.get(stage, {}), inputs(blk, stage)
        if stage == "sign":
            out[stage] = ("done", "signed") if signed(blk) else ("wait", sign_note(blk))
            continue
        current = rec.get("inputs") == now
        if current and rec.get("approved_by"):
            out[stage] = ("done", f"accepted by {rec['approved_by']}")
        elif current and rec.get("result") == PASS:
            out[stage] = ("wait", "finished; approve or reject it") if stage in cfg["ask"] else ("done", "")
        elif current and rec.get("result") == INCONCLUSIVE and not rec.get("tries"):  # a gate, not a run cut short
            out[stage] = ("wait", "nothing failed, but some checks were skipped; approve to accept that")
        elif current and rec.get("tries", 0) >= cfg["max_rounds"]:
            out[stage] = ("stuck", f"{rec['tries']} rounds without a pass; look at it, then: make retry BLK={blk}")
        elif not rec and made and produced(blk, stage):
            out[stage] = ("wait", "files are already there; approve to keep them, or reject to have them redone")
        else:
            why = "rejected" if rec.get("rejected") else "the files it was based on changed" if rec and not current else f"round {rec['tries'] + 1}" if rec.get("tries") else ""
            out[stage] = ("ready", why)
    return out


def sign_note(blk: str) -> str:
    path = ROOT / "docs" / "blocks" / blk / "issues.md"
    count = len(re.findall(r"(?m)^- SPEC-\d+ \[open\]", path.read_text(encoding="utf-8"))) if path.is_file() else 0
    also = f" and the {count} open SPEC readings in docs/blocks/{blk}/issues.md" if count else ""
    return f"read designs/{blk}/contract.json{also}, then: make sign BLK={blk}"


def signed(blk: str) -> bool:
    entry = lock.load().get(blk)
    if not entry:
        return False
    now = {p.relative_to(ROOT).as_posix(): sha256(p) for p in lock.locked_files(blk) if p.is_file()}
    return now == entry["files"]


def choose(blk: str, cfg: dict, state: dict, upto: str | None = None) -> tuple[str | None, str]:
    """(stage to run, or None; why)."""
    view, order = survey(blk, cfg, state), list(STAGES)
    last = min((order.index(s) for s in (upto, cfg["stop_after"]) if s), default=len(order))
    ready = [s for s in order if view[s][0] == "ready"]
    allowed = [s for s in ready if order.index(s) <= last]
    if allowed:
        broke = STAGES[allowed[0]][1] not in ("G1", "G2") and over_budget(blk, cfg)  # gates cost no tokens
        if broke:
            return None, broke
        return allowed[0], view[allowed[0]][1]
    for status in ("stuck", "wait"):
        held = [s for s in order if view[s][0] == status and order.index(s) <= last]
        if held:
            return None, f"{held[0]} {'is stuck' if status == 'stuck' else 'needs a person'}: {view[held[0]][1]}"
    if ready:
        return None, f"stopping before {ready[0]}, as asked"
    blocked = [s for s in order if view[s][0] == "blocked" and order.index(s) <= last]
    return None, f"{blocked[0]}: {view[blocked[0]][1]}" if blocked else "nothing left to do"


# ---------------------------------------------------------------- doing the work
def run_role(role: str, blk: str) -> int:
    return subprocess.run([sys.executable, str(TOOL / "flow" / "dispatch.py"), role, "--blk", blk], cwd=ROOT).returncode


def run_gate(gate: str, blk: str) -> tuple[int, dict]:
    """(code, {check: code}). Goes through the digest, so a person sees the usual summary."""
    name, log = f"{gate.replace('G', 'gate')}-{blk}", RUNS / "gates.jsonl"
    read = lambda: [x for x in log.read_text(encoding="utf-8").splitlines() if x.strip()] if log.is_file() else []  # noqa: E731
    before = len(read())
    code = subprocess.run([sys.executable, str(TOOL / "flow" / "digest.py"), name, "--", sys.executable,
                           str(TOOL / "flow" / "gate.py"), gate, blk], cwd=ROOT).returncode
    new = [g for g in map(json.loads, read()[before:]) if g["block"] == blk and g["gate"] == gate]
    # A gate that died before giving a verdict (a missing tool, a crash) says nothing about the design.
    return (code, new[-1]["checks"]) if new else (ERROR, {})


def open_issues(blk: str) -> set[str]:
    return {n.split("/")[1].split("-")[0] for n, text in Bank().nodes.items()
            if n.startswith(f"{blk}/") and re.match(r"\S+ \[open", text)}


def repair(blk: str, checks: dict) -> tuple[str | None, int]:
    """A gate failed: find out whose problem it is and give it to them. (role or None, code)."""
    failed = {c for c, code in checks.items() if code == FAIL}
    if "lock" in failed:
        return None, FAIL
    if failed == {"mutation"}:
        role = "verif"  # the design works; the tests are too weak
    elif failed & {"lint", "synth"}:
        role = "rtl"
    else:  # a failing test can be the test's fault: sort that out before touching the RTL
        code = run_role("triage", blk)
        if code == ERROR:
            return "triage", code
        kinds = open_issues(blk)
        if "SPEC" in kinds and "RTL" not in kinds and "VERIF" not in kinds:
            return None, FAIL
        role = "verif" if "VERIF" in kinds and "RTL" not in kinds else "rtl"
    return role, run_role(role, blk)


def step(blk: str, stage: str, state: dict) -> tuple[int, str]:
    """Run one stage and record it. (code, message when a person is needed)."""
    doer, before = STAGES[stage][1], state.get(stage, {})
    same = before.get("inputs") == inputs(blk, stage)
    cfg, checks, message = settings(blk), {}, ""
    if stage == "rtl" and children(blk):
        doer = "integrator"
    if doer in ("G1", "G2"):
        code, checks = run_gate(doer, blk)
        tries = before.get("tries", 0)  # rounds count across RTL versions, or a fix loop would never end
        if code == FAIL:
            message = over_budget(blk, cfg)
            if not message and tries + 1 < cfg["max_rounds"]:
                role, fixed = repair(blk, checks)
                message = f"{doer} failed on the spec or the lock, which only a person may change" if role is None else ""
                code = ERROR if fixed == ERROR else code
            tries += 1
        elif code == SKIPPED:
            code = ERROR  # nothing was checked at all: never let that look like progress
        if code in (PASS, INCONCLUSIVE):
            tries = 0
    else:
        code = run_role(doer, blk)
        if code == PASS and STAGES[stage][3] and not produced(blk, stage):
            print(f"{blk}: {stage} said it finished but left no {' or '.join(STAGES[stage][3])}")
            code = FAIL
        tries = 0 if code == PASS else before.get("tries", 0) * same + (code != ERROR)
        if code == PASS and stage == "pd":
            code = run_gate("G3", blk)[0]
            tries = 0 if code in (PASS, INCONCLUSIVE) else before.get("tries", 0) + 1
    if code != ERROR:  # a missing tool or worker is not a round
        record(blk, stage, {"inputs": inputs(blk, stage), "result": code, "tries": tries, "by": person(),
                            "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
    return code, message


def go(blk: str, upto: str | None, once: bool) -> int:
    cfg = settings(blk)
    check_owner(blk, cfg)
    import fcntl  # work runs in Linux; next, approve and reject work anywhere
    busy = (RUNS / ".orchestrate.lock").open("w")
    try:
        fcntl.flock(busy, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise FlowError("another make go is running in this folder") from None
    while True:
        state = load(blk)
        stage, why = choose(blk, cfg, state, upto)
        if stage is None:
            print(f"{blk}: {why}")
            return FAIL if " is stuck" in why else PASS
        print(f"{blk}: running {stage}" + (f" ({why})" if why else ""), flush=True)
        code, message = step(blk, stage, state)
        if code == ERROR:
            print(f"{blk}: {stage} could not run; nothing was recorded")
            return ERROR
        if message:
            print(f"{blk}: {message}")
            return FAIL
        if once:
            return PASS


# ---------------------------------------------------------------- the person's side
def check_owner(blk: str, cfg: dict) -> None:
    if agent_env():
        raise FlowError("only a person may start, approve or reject work; refused inside an agent run")
    if cfg["owner"] and person() not in cfg["owner"]:
        raise FlowError(f"{blk} belongs to {', '.join(cfg['owner'])}; you are {person()}")


def approve(blk: str, stage: str) -> int:
    cfg, state = settings(blk), load(blk)
    check_owner(blk, cfg)
    if person() == "unknown":
        raise FlowError("this is recorded under your name; set it first: git config --global user.name \"...\"")
    if stage == "sign":
        status, note = survey(blk, cfg, state)["sign"]
        if status == "blocked":
            raise FlowError(f"nothing to sign yet: {note}")
        return lock.sign(blk)
    status, note = survey(blk, cfg, state)[stage]
    keep = status == "ready" and state.get(stage) and not state[stage].get("rejected") and STAGES[stage][3] and produced(blk, stage)
    if status != "wait" and not keep:  # keep: something it was based on changed, and the person says it still holds
        raise FlowError(f"{stage} is not waiting for approval: {status}{', ' + note if note else ''}")
    record(blk, stage, state.get(stage, {}) | {"tries": 0, "inputs": inputs(blk, stage), "approved_by": person()})
    print(f"{blk}: {stage} accepted by {person()}")
    return PASS


def reject(blk: str, stage: str, why: str) -> int:
    cfg, state = settings(blk), load(blk)
    check_owner(blk, cfg)
    if not why.strip():
        raise FlowError("say why, so the next run knows what to change")
    status = survey(blk, cfg, state)[stage][0]
    if stage == "sign" or status not in ("wait", "done", "stuck"):
        raise FlowError(f"{stage} has nothing to reject ({status})")
    path = ROOT / "docs" / "blocks" / blk / "issues.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else f"# {blk} issues\n"
    kind = {"rtl": "RTL", "tests": "VERIF", "verify": "VERIF", "synth": "RTL", "pd": "PD"}.get(stage, "SPEC")
    number = max([int(n) for n in re.findall(rf"\b{kind}-(\d+)", text)], default=0) + 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{text.rstrip()}\n- {kind}-{number} [open] ({datetime.date.today()}): {person()} rejected {stage}: "
                    f"{' '.join(why.split())}\n", encoding="utf-8")
    redo = {"verify": "tests", "synth": "rtl"}.get(stage, stage)  # a gate only repeats itself; redo what feeds it
    record(blk, stage, None)
    record(blk, redo, {"rejected": True})  # no inputs: due again, and never mistaken for a person's own files
    print(f"{blk}: {redo} will be redone; logged as {kind}-{number}")
    return PASS


def retry(blk: str) -> int:
    state = load(blk)
    check_owner(blk, settings(blk))
    for rec in state.values():
        if rec.get("tries"):
            rec["tries"] = 0
    save(blk, state)
    print(f"{blk}: rounds reset")
    return PASS


def show(blks: list[str]) -> int:
    code = PASS
    if (RUNS / "job.json").is_file():
        print("a job is out with an agent right now; some files are hidden, so the picture below may be off\n")
    for blk in blks:
        try:
            cfg, state = settings(blk), load(blk)
            view, (stage, why) = survey(blk, cfg, state), choose(blk, cfg, state)
        except FlowError as exc:  # one broken block must not hide the others
            print(f"{blk}: error: {exc}\n")
            code = ERROR
            continue
        print(f"{blk}" + (f"  (owner: {', '.join(cfg['owner'])})" if cfg["owner"] else "") + f"  {tokens_used(blk):,} tokens so far")
        for s, (status, note) in view.items():
            print(f"  {s:7} {status:8} {note}")
        print(f"  next: {f'make go BLK={blk} would run {stage}' if stage else why}\n")
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cmd", choices=["next", "go", "approve", "reject", "retry"])
    parser.add_argument("blk", nargs="?")
    parser.add_argument("stage", nargs="?", choices=STAGES)
    parser.add_argument("why", nargs="*")
    parser.add_argument("--upto", choices=STAGES)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.cmd == "next":
        return show([args.blk] if args.blk else sorted(p.parent.name for p in (ROOT / "designs").glob("*/constraints.toml")))
    if not args.blk or (args.cmd in ("approve", "reject") and not args.stage):
        raise FlowError(f"{args.cmd} needs a block" + (" and a stage" if args.blk else ""))
    if args.cmd == "go":
        return go(args.blk, args.upto, args.once)
    if args.cmd == "reject":
        return reject(args.blk, args.stage, " ".join(args.why))
    return approve(args.blk, args.stage) if args.cmd == "approve" else retry(args.blk)


if __name__ == "__main__":
    os.chdir(ROOT)
    main_guard(main)
