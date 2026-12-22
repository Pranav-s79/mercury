"""Decide what a block needs next, and hand it out. The person who owns the block sets how far it may go.

Usage: orchestrate.py next    [blk]                   show where each block stands and what comes next; runs nothing
       orchestrate.py go      <blk> [--upto STAGE]    work until a stop point; --once for a single step
       orchestrate.py stop    [--now]                 stop after the current job, or at once; go carries on later
       orchestrate.py change  <blk> [--spec F] [--why W]  a new spec, or one changed requirement; only what it touches is redone
       orchestrate.py approve <blk> [--stage S] [--why W]  accept a result, or adopt work a person did by hand
       orchestrate.py reject  <blk> [--stage S] --why W   redo it; the reason goes into the block's issues
       orchestrate.py retry   <blk>                   allow more rounds after it got stuck
       orchestrate.py take, share <blk>, sync         several people in one project: see team.py
       orchestrate.py recheck [blk]                   run every check again that the project says has passed (GitHub does this)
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
Once signed, agents work from the contract: a new spec that leaves the contract's behaviour alone redoes no agent work,
only the checks.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch  # noqa: E402
import lessons  # noqa: E402
import lock  # noqa: E402
import team  # noqa: E402
from common import (BUSY, ERROR, FAIL, INCONCLUSIVE, NAMES, PASS, ROOT, RUNS, SKIPPED, TOOL, FlowError, agent_env, all_rtl, block_dir,  # noqa: E402
                    constraints, held, main_guard, person, run_log, sha256, stoppable)
from membank import Bank  # noqa: E402

LOCKED = ["spec.md", "constraints.toml", "contract.json", "ref/*.py", "tb/public/*"]
# CONTRACT: all of it. BEHAVIOUR: what the block does, without limits and test settings (lock.NOT_BEHAVIOUR).
# stage: (needs, role or gate that does it, files its result depends on, files it produces)
STAGES = {
    "spec": ([], "spec", ["spec.md", "constraints.toml"], ["contract.json"]),
    "sign": (["spec"], "person", LOCKED, []),
    "arch": (["sign"], "arch", ["CONTRACT"], ["ADR"]),
    "rtl": (["arch"], "rtl", ["BEHAVIOUR", "ADR"], ["rtl/*.sv", "rtl/*.v"]),
    "tests": (["rtl"], "verif", ["BEHAVIOUR", "ref/*.py"], ["tb/test_*.py"]),
    "verify": (["rtl", "tests"], "G1", [*LOCKED, "rtl/*", "tb/*.py", "sva/*"], []),
    "synth": (["verify"], "G2", [*LOCKED, "rtl/*"], []),
    "pd": (["synth"], "pd", [*LOCKED, "rtl/*", "pd/config.mk", "pd/constraint.sdc"], ["pd/metrics.json"]),
    "docs": (["pd"], "docs", [*LOCKED, "rtl/*", "pd/metrics.json"], []),
}
DEFAULTS = {"owner": [], "stop_after": None, "ask": ["arch", "verify", "pd"], "skip": [], "verif": "after_rtl",
            "max_rounds": 3, "budget_tokens": None}
STATE = ROOT / "flow" / "state"
STOP = RUNS / ".stop"  # holds "after" or "now" while a stop is asked for
SAID = RUNS / ".said"  # what make go told the person since the last make job, for an open session that does not see its output
MENU = """  make go BLK=x          carry on until a person is needed      make stop [NOW=1]    pause; go carries on
  make review BLK=x      what you are asked to decide          make approve BLK=x   accept it   (make reject BLK=x WHY="...")
  make change BLK=x SPEC=new.md   or   WHY="one changed requirement"
  make report BLK=x      sign-off page                         make new BLK=x SPEC=spec.md   another block"""


TEAM_MENU = """
  make share BLK=x       hand in your work and free the block   make sync            get what others shared
  make take BLK=x        reserve a block (go does it for you)   ...WHY="reason"      take it over from someone"""


class Stopped(Exception):
    """The person asked to stop at once."""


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


def is_adr(blk: str, name: str) -> bool:
    """docs/adr/<name> is about this block; fifo must not claim fifo-async's."""
    longer = [d.name for d in (ROOT / "designs").iterdir() if d.name.startswith(f"{blk}-")] if (ROOT / "designs").is_dir() else []
    return bool(re.match(rf"\d+-{re.escape(blk)}-.*\.md$", name)) and not any(f"-{x}-" in name for x in longer)


def matches(blk: str, patterns: list[str]) -> list[Path]:
    base, found = block_dir(blk), []
    for p in patterns:
        if p in ("CONTRACT", "BEHAVIOUR"):
            continue  # hashed by inputs()
        if p == "rtl/*":  # with the RTL of the blocks inside: when one of those changes, this one is checked again
            found += [*base.glob(p), *all_rtl(blk)]
        elif p == "ADR":
            found += [f for f in (ROOT / "docs" / "adr").glob("*.md") if is_adr(blk, f.name)]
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
    for token, leave_out in (("CONTRACT", lock.BOOKKEEPING), ("BEHAVIOUR", lock.NOT_BEHAVIOUR)):
        if token in STAGES[stage][2]:
            for name in (blk, *(children(blk) if token == "BEHAVIOUR" else ())):  # a parent is wired from its children's
                path = ROOT / "designs" / name / "contract.json"
                text += f"{name} {lock.contract_hash(path.read_text(encoding='utf-8') if path.is_file() else '', leave_out)}\n"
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
    total = 0
    for run in run_log():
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
    early: dict[str, list[str]] = {}
    for stage, (needs, doer, _, made) in STAGES.items():
        if stage == "tests" and cfg["verif"] == "with_rtl":
            needs = ["arch"]
        missing = [m for n in needs for m in ([] if out[n][0] == "done" else early.get(n, []) if out[n][0] == "skip" else [n])]
        if stage in cfg["skip"]:
            out[stage], early[stage] = ("skip", "left out in flow.toml"), missing  # what comes after it still waits for these
            continue
        if missing:
            out[stage] = ("blocked", f"needs {', '.join(missing)}")
            continue
        if stage == "rtl":
            waiting = [c for c in children(blk) if survey(c, settings(c), load(c), (*seen, blk))["verify"][0] != "done"]
            if waiting:
                out[stage] = ("blocked", f"child blocks not verified yet: {', '.join(waiting)}")
                continue
        rec, now = state.get(stage, {}), inputs(blk, stage)
        if stage == "sign":
            out[stage] = ("done", "signed") if signed(blk) and not lock.unseen(blk) else ("wait", sign_note(blk))
            continue
        current = rec.get("inputs") == now and not rec.get("running")
        if current and rec.get("approved_by"):
            out[stage] = ("done", f"accepted by {rec['approved_by']}")
        elif current and rec.get("result") == PASS:
            out[stage] = ("wait", f"finished: make review BLK={blk}") if stage in cfg["ask"] else ("done", "")
        elif current and rec.get("result") == INCONCLUSIVE and not rec.get("tries"):  # a gate, not a run cut short
            out[stage] = ("wait", f"nothing failed, but some checks were skipped: make review BLK={blk}")
        elif current and rec.get("tries", 0) >= cfg["max_rounds"]:
            out[stage] = ("stuck", f"{rec['tries']} rounds without a pass; look at it, then: make retry BLK={blk}")
        elif not rec and made and produced(blk, stage):
            out[stage] = ("wait", "files are already there; approve to keep them, or reject to have them redone")
        else:
            asked = re.findall(r"(?m)^- (CHG-\d+) \[open\]", log.read_text(encoding="utf-8")) if stage == "spec" and not rec.get("rejected") and (log := ROOT / "docs" / "blocks" / blk / "changes.md").is_file() else []
            why = f"asked for: {', '.join(asked)}" if asked else "stopped partway; carries on from what is there" if rec.get("running") else "rejected" if rec.get("rejected") else ("the spec or its limits changed" if stage == "spec" else "what it was based on changed") if rec and not current else f"round {rec['tries'] + 1}" if rec.get("tries") else ""
            out[stage] = ("ready", why)
    return out


def sign_note(blk: str) -> str:
    if moved := lock.moved(blk) if unchanged(blk) else {}:
        return f"{', '.join(moved)} changed its ports; does this block still fit? make review BLK={blk}"
    count = len(lock.unseen(blk))
    if unchanged(blk):
        return f"{count} question{'s' * (count > 1)} from agents about the signed contract: make review BLK={blk}"
    what = f"what changed since revision {lock.rev(blk)}" if lock.rev(blk) else "the contract"
    return f"sign {what}" + (f" and accept {count} reading{'s' * (count > 1)} of unclear lines" if count else "") + f": make review BLK={blk}"


def signed(blk: str) -> bool:
    return unchanged(blk) and not lock.moved(blk)


def unchanged(blk: str) -> bool:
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
def say(text: str) -> None:
    print(text, flush=True)
    with SAID.open("a", encoding="utf-8") as f:
        f.write(text + "\n")


def stop_wanted() -> str:
    return STOP.read_text().strip() if STOP.is_file() else ""


def child(argv: list[str], **env: str) -> int:
    """Run one job or check. A stop, Ctrl-C or a closed terminal lets it tidy up, then nothing it started is left."""
    proc = subprocess.Popen(argv, cwd=ROOT, env=os.environ | env, start_new_session=True)
    try:
        while True:
            try:
                return proc.wait(0.5)
            except subprocess.TimeoutExpired:
                if stop_wanted() == "now":
                    raise Stopped from None
    except (Stopped, KeyboardInterrupt):
        os.killpg(proc.pid, signal.SIGINT)
        try:
            proc.wait(20)
        except subprocess.TimeoutExpired:
            pass
        raise
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


def run_role(role: str, blk: str) -> int:
    if stop_wanted():  # between the jobs of a repair
        raise Stopped
    return child([sys.executable, str(TOOL / "flow" / "dispatch.py"), role, "--blk", blk])


def run_gate(gate: str, blk: str, keep: bool = True) -> tuple[int, dict]:
    """(code, {check: code}). Goes through the digest, so a person sees the usual summary."""
    name, log = f"{gate.replace('G', 'gate')}-{blk}", RUNS / "gates.jsonl"
    read = lambda: [x for x in log.read_text(encoding="utf-8").splitlines() if x.strip()] if log.is_file() else []  # noqa: E731
    before = len(read())
    code = child([sys.executable, str(TOOL / "flow" / "digest.py"), name, "--", sys.executable,
                  str(TOOL / "flow" / "gate.py"), gate, blk], AGENTFLOW_RECORD="1" if keep else "")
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
    if failed <= {"mutation", "trace"}:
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
        if code < 0:  # killed from outside, which says nothing about the work
            say(f"{blk}: the {doer} job was killed; make go BLK={blk} carries on from there")
            code = ERROR
        if code == PASS and STAGES[stage][3] and not produced(blk, stage):
            say(f"{blk}: {stage} said it finished but left no {' or '.join(STAGES[stage][3])}")
            code = FAIL
        tries = 0 if code == PASS else before.get("tries", 0) * same + (code != ERROR)
        if code == PASS and stage == "pd":
            code = run_gate("G3", blk)[0]
            tries = 0 if code in (PASS, INCONCLUSIVE) else before.get("tries", 0) + 1
    if code != ERROR:  # a missing tool or worker is not a round
        seen = lock.rev(blk) if not tries else before.get("rev", 0)  # until it is done, the next run needs the difference too
        record(blk, stage, {"inputs": inputs(blk, stage), "result": code, "tries": tries, "by": person(), "rev": seen,
                            "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
    return code, message


def failed(blk: str, stage: str) -> str:
    """Which check said no, and where to read it."""
    if STAGES[stage][1] in ("G1", "G2"):
        log = RUNS / "gates.jsonl"
        last = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()][-1] if log.is_file() else {}
        bad = [f"{c} {NAMES[code]}" for c, code in last.get("checks", {}).items() if code != PASS]
    else:
        last = next((r for r in reversed(run_log()) if r.get("block") == blk), {})
        bad = [r.replace("check_failed:", "make ") + (" fails" if r.startswith("check_failed:") else "") for r in last.get("reasons", [])]
    return ", ".join(bad or ["see its log"]) + (f". Log: runs/{last['run_id']}/" if last.get("run_id") else "")


def go(blk: str, upto: str | None, once: bool) -> int:
    check_owner(blk)
    cfg = settings(blk)
    import fcntl  # work runs in Linux; next, approve and reject work anywhere
    stoppable()
    busy = (RUNS / ".orchestrate.lock").open("a")
    try:
        fcntl.flock(busy, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise FlowError("another make go is running in this folder") from None
    STOP.unlink(missing_ok=True)
    SAID.unlink(missing_ok=True)
    heard: set[str] = set()
    while True:
        if team.remote():
            taken = team.elsewhere(blk)
            if taken or not team.mine(blk):
                raise FlowError(team.told(blk, taken) if taken else f"{blk} was let go of from this folder; make go takes it again")
            take_in(blk, heard)
        state = load(blk)
        stage, why = choose(blk, cfg, state, upto)
        if stage is None:
            say(f"{blk}: {why}" + shared_later(blk))
            return FAIL if " is stuck" in why else PASS
        say(f"{blk}: running {stage}" + (f" ({why})" if why else ""))
        # Marked first: if this process dies in any way, the next go knows this job is half done.
        record(blk, stage, state.get(stage, {}) | {"running": True})
        try:
            code, message = step(blk, stage, state)
        except (Stopped, KeyboardInterrupt):
            say(f"{blk}: stopped during {stage}. What was done so far is kept; make go BLK={blk} carries on from there")
            STOP.unlink(missing_ok=True)
            return PASS
        if code == ERROR:
            record(blk, stage, state.get(stage))
            say(f"{blk}: {stage} could not run; nothing was recorded")
            return ERROR
        if code != PASS:
            say(f"{blk}: {stage} is not there yet: {failed(blk, stage)}")
        if message:
            say(f"{blk}: {message}")
            return FAIL
        if once:
            return PASS
        if stop_wanted():
            STOP.unlink(missing_ok=True)
            say(f"{blk}: stopped after {stage}, as asked. make go BLK={blk} carries on")
            return PASS


# ---------------------------------------------------------------- the person's side
def is_owner(blk: str, cfg: dict) -> None:
    if cfg["owner"] and person() not in cfg["owner"]:
        raise FlowError(f"{blk} belongs to {', '.join(cfg['owner'])}; you are {person()}")


def check_owner(blk: str) -> None:
    """Before anything that changes a block. In a shared project this also gets the block and what others did on it,
    so read the block's files after this, not before."""
    if agent_env():
        raise FlowError(BUSY)
    is_owner(blk, settings(blk))
    team.hold(blk)
    is_owner(blk, settings(blk))  # the settings may just have come in


def shared_later(blk: str) -> str:
    return f"\nothers see this after: make share BLK={blk}" if team.remote() else ""


def share(blk: str, message: str, keep: bool) -> int:
    is_owner(blk, settings(blk))
    done = [s for s, (status, _) in survey(blk, settings(blk), load(blk)).items() if status == "done"]
    return team.share(blk, f"{blk}: {' '.join(message.split()) or (f'work up to {done[-1]}' if done else 'first draft')}", keep)


def take(blk: str, why: str) -> int:
    if not team.remote():
        raise FlowError("this project is not shared yet: make team")
    if agent_env():
        raise FlowError(BUSY)
    is_owner(blk, settings(blk))
    team.take(blk, why)
    return PASS


def waiting_stage(blk: str, stage: str | None) -> str:
    """The stage a person means when they name none: the one that waits for them."""
    if stage:
        return stage
    view = survey(blk, settings(blk), load(blk))
    held_up = [s for s in view if view[s][0] == "wait"]
    if len(held_up) != 1:
        raise FlowError(f"say which: STAGE={' or '.join(held_up)}" if held_up else f"{blk} is not waiting for a decision; see make next")
    return held_up[0]


def approve(blk: str, stage: str | None = None, why: str = "") -> int:
    check_owner(blk)
    cfg, state = settings(blk), load(blk)
    stage = waiting_stage(blk, stage)
    if person() == "unknown":
        raise FlowError("this is recorded under your name; set it first: git config --global user.name \"...\"")
    if stage == "sign":
        status, note = survey(blk, cfg, state)["sign"]
        if status == "blocked":
            raise FlowError(f"nothing to sign yet: {note}")
        ports = lambda: json.dumps(json.loads((block_dir(blk) / "contract.json").read_text(encoding="utf-8")).get("ports"))  # noqa: E731
        path = lock.SIGNED / blk / f"rev{lock.rev(blk)}" / "contract.json"
        before = json.dumps(json.loads(path.read_text(encoding="utf-8")).get("ports")) if path.is_file() else None
        code = lock.sign(blk)
        others = [p.parent.name for p in sorted((ROOT / "designs").glob("*/constraints.toml"))
                  if blk in (d := constraints(p.parent.name).get("design", {})).get("neighbours", []) + d.get("children", [])]
        if before not in (None, ports()) and others:
            print(f"its ports changed. Work on {', '.join(others)}, which connects to it, waits until its owner says that it still fits"
                  + (". They are asked as soon as they have your work" if team.remote() else ""))
        print(shared_later(blk).strip() or f"next: make go BLK={blk}")
        return code
    status, note = survey(blk, cfg, state)[stage]
    keep = status == "ready" and state.get(stage) and not state[stage].get("rejected") and STAGES[stage][3] and produced(blk, stage)
    if status != "wait" and not keep:  # keep: something it was based on changed, and the person says it still holds
        raise FlowError(f"{stage} is not waiting for approval: {status}{', ' + note if note else ''}")
    skipped = state.get(stage, {}).get("result") == INCONCLUSIVE
    if skipped and not why.strip():
        raise FlowError(f'some checks were skipped, so say why that is acceptable: make approve BLK={blk} WHY="..."')
    entry = {k: v for k, v in state.get(stage, {}).items() if k != "running"}
    record(blk, stage, entry | {"tries": 0, "inputs": inputs(blk, stage), "approved_by": person(), "rev": lock.rev(blk),
                                "approved_at": datetime.date.today().isoformat()} | ({"why": " ".join(why.split())} if why.strip() else {}))
    path, order = ROOT / "docs" / "blocks" / blk / "issues.md", list(STAGES)
    if path.is_file():  # what was rejected on the way here is answered now
        text = path.read_text(encoding="utf-8")
        done = re.sub(r"(?m)^(- \w+-\d+) \[open\](.*)$", lambda m: f"{m[1]} [fixed]{m[2]}" if (r := re.search(lock.REJECTED, m[2])) and r[1] in order[:order.index(stage) + 1] else m[0], text)
        if done != text:
            path.write_text(done, encoding="utf-8", newline="\n")
    print(f"{blk}: {stage} accepted by {person()}" + shared_later(blk))
    return PASS


def reject(blk: str, stage: str | None, why: str, ask: str = "") -> int:
    check_owner(blk)
    if ask:
        item = wanted(blk, ask)
        if not why.strip():
            raise FlowError(f"say why; {item['by']} gets to read it")
        cid = log_change(blk, "wontfix", item["by"], f"{item['why'] or 'new spec'} (request {ask}). Refused by {person()}: {' '.join(why.split())}")
        print(f"{blk}: refused, kept as {cid}" + shared_later(blk))
        return PASS
    cfg, state = settings(blk), load(blk)
    stage = waiting_stage(blk, stage)
    if stage == "sign":
        stage = "spec"  # the contract is what they do not want to sign
    if not why.strip():
        raise FlowError("say why, so the next run knows what to change")
    status = survey(blk, cfg, state)[stage][0]
    if status not in ("wait", "done", "stuck"):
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
    record(blk, redo, {"rejected": True, "rev": state.get(redo, {}).get("rev", 0)})  # no inputs: due again, and never mistaken for a person's own files
    print(f"{blk}: {redo} will be redone; logged as {kind}-{number}")
    return PASS


def stop(now: bool) -> int:
    """Ask the make go in this folder to stop. With now, wait until everything it started is gone."""
    if os.environ.get("AGENTFLOW_ROLE"):
        raise FlowError(BUSY)
    if not held(".orchestrate.lock") and not held(".dispatch.lock"):
        print("nothing is running")
        return PASS
    STOP.write_text("now" if now else "after")
    if not now:
        print("it stops after the current job. To stop at once and keep the half-done work: make stop NOW=1")
        return PASS
    end = time.monotonic() + 60
    while held(".orchestrate.lock") or held(".dispatch.lock"):
        if time.monotonic() > end:
            raise FlowError("still running after 60 s; look at it with: ps -ef | grep flow/")
        time.sleep(0.3)
    print("stopped. If an open AI session was doing the job, stop its sub-agent too, or its late edits will look like yours")
    return PASS


def wanted(blk: str, ask: str) -> dict:
    found = [a for a in team.asks(blk) if a["id"] == ask] if team.remote() else []
    if not found:
        raise FlowError(f"no change with id {ask!r} waits for {blk}; see make review BLK={blk}")
    return found[0]


def change(blk: str, spec: str, why: str, ask: str = "") -> int:
    """A new spec file, one changed requirement in words, or both; or yes to a change someone asked for. Safe while work is going on."""
    if os.environ.get("AGENTFLOW_ROLE"):
        raise FlowError(BUSY)
    path, why = block_dir(blk) / "spec.md", " ".join(why.split())
    old = path.read_text(encoding="utf-8")
    new = read_spec(spec) if spec else old
    if ask and why:
        raise FlowError("ASK= takes the change as it was asked for. To ask for something else: make change without ASK")
    if not spec and not why and not ask:
        raise FlowError(f'give the new spec, the change in words, or both: make change BLK={blk} SPEC=new.md WHY="..."')
    if spec and new == old:
        raise FlowError(f"{spec} is the same as the current spec")
    now, owners = team.elsewhere(blk) if team.remote() else None, settings(blk)["owner"]
    if ask and now:
        raise FlowError(team.told(blk, now))
    item = wanted(blk, ask) if ask else {"text": new if spec else None, "base": old, "why": why, "by": person()}
    if ask and spec:  # theirs did not go together with the spec here, so the person combined the two
        item |= {"text": new, "base": old}
    if item["text"] is not None and not now:
        combined(blk, item)  # says so before anything is stopped, when it does not fit
    if now or team.remote() and owners and person() not in owners:
        if person() == "unknown":
            raise FlowError('this is recorded under your name; set it first: git config --global user.name "..."')
        team.ask(blk, why, new if spec else None, old)
        print((f"{now['by']} is working on {blk}" if now else f"{blk} belongs to {', '.join(owners)}") + ", so the change is on its way to them. "
              + ("You own the block too, so their make go takes it in after the current job" if person() in owners else
                 "They decide whether it goes in; make shows you when they say no"))
        return PASS
    if held(".orchestrate.lock") or held(".dispatch.lock"):
        busy = dispatch.active().get("block")
        if busy not in (None, blk):
            raise FlowError(f"an agent is working on {busy}; wait for it, or make stop, then change {blk}")
        stop(now=True)
        dispatch.recover()
    check_owner(blk)
    if person() == "unknown":
        raise FlowError('this is recorded under your name; set it first: git config --global user.name "..."')
    record_change(blk, item, f"request {ask}, accepted by {person()}" if ask else "")
    return PASS


def take_in(blk: str, heard: set[str]) -> None:
    """Changes others asked for while this folder had the block. A named owner's goes in; anybody else's waits for a yes."""
    for ask in team.asks(blk):
        try:
            fits = ask["text"] is None or bool(combined(blk, ask))
        except Clash:
            fits = False
        if ask["by"] in settings(blk)["owner"] and fits:
            say(f"{blk}: {ask['by']}, who owns it too, changed it on {ask['at']}: {ask['why'] or 'a new spec'}")
            record_change(blk, ask, f"request {ask['id']}")
        elif ask["id"] not in heard:
            say(f"{blk}: {ask['by']} asks for a change: {ask['why'] or 'a new spec'}. Yes or no: make review BLK={blk}")
        heard.add(ask["id"])


def log_change(blk: str, status: str, by: str, text: str) -> str:
    log = ROOT / "docs" / "blocks" / blk / "changes.md"
    old = log.read_text(encoding="utf-8") if log.is_file() else f"# {blk} changes\n"
    cid = f"CHG-{max([int(n) for n in re.findall(r'^- CHG-([0-9]+)', old, re.M)], default=0) + 1}"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(f"{old.rstrip()}\n- {cid} [{status}] ({datetime.date.today()}): {by}: {text}\n", encoding="utf-8", newline="\n")
    return cid


class Clash(FlowError):
    """Two people changed the same lines of a spec, which only a person can sort out."""


def combined(blk: str, item: dict) -> str:
    """The spec with this change in it. A new spec was written on top of an older one (`base`): what others wrote since then stays."""
    now = (block_dir(blk) / "spec.md").read_text(encoding="utf-8")
    if now in (item["base"], item["text"]):
        return item["text"]
    with tempfile.TemporaryDirectory() as folder:
        for name, text in (("now", now), ("base", item["base"]), ("new", item["text"])):
            (Path(folder) / name).write_text(text, encoding="utf-8", newline="\n")
        done = subprocess.run(["git", "merge-file", "-p", "now", "base", "new"], cwd=folder, capture_output=True)
    if done.returncode == 0:
        return done.stdout.decode()
    asked = RUNS / f"spec-{blk}-asked.md"
    asked.write_text(item["text"], encoding="utf-8", newline="\n")
    raise Clash(f"this new spec and designs/{blk}/spec.md as it is now changed the same lines, so nothing was changed.\n  Put the two together in one file "
                f"(the new one is in {asked.relative_to(ROOT).as_posix()}), then: make change BLK={blk} SPEC=<that file>" + (f" ASK={item['id']}" if "id" in item else ""))


def record_change(blk: str, item: dict, source: str = "") -> None:
    path, why, by = block_dir(blk) / "spec.md", item["why"], item["by"]
    old, new = path.read_text(encoding="utf-8"), combined(blk, item) if item["text"] is not None else None
    if new is not None:
        (RUNS / f"spec-{blk}-before.md").write_text(old, encoding="utf-8", newline="\n")  # nothing somebody typed is ever just gone
    cid = log_change(blk, "open", by, (why or "new spec") + " (with a new spec)" * bool(new is not None and why) + f" ({source})" * bool(source))
    if new is not None:
        lost = sorted(set(re.findall(r"^- (CHG-\d+)", old, re.M)) - set(re.findall(r"\bCHG-\d+\b", new)))
        if lost:
            print(f"note: the new spec does not mention {', '.join(lost)}, asked for earlier in words. Ask for it again if it still holds")
    else:
        new = old.rstrip("\n") + ("" if "\n## Changes\n" in old else "\n\n## Changes\nEach one overrides anything above that disagrees with it.") \
            + f"\n- {cid} ({datetime.date.today()}, {by}): {why}\n"
    path.write_text(new, encoding="utf-8", newline="\n")
    signed_before = lock.rev(blk)
    say(f"{blk}: {cid} recorded" + (f" against revision {signed_before}" if signed_before else "")
          + f". Next: make go BLK={blk}. The contract is updated first, and you sign what changed before anything else moves")


def read_spec(name: str) -> str:
    path = Path(name)
    if not path.is_file():
        raise FlowError(f"no spec file {name!r}")
    try:
        text = path.read_bytes().decode("utf-8-sig")
        if "\0" in text or not text.strip():
            raise ValueError
    except ValueError:
        raise FlowError(f"{path.name} is not a text file. Save it as .md or .txt first; your AI session can write out a PDF or Word file") from None
    return text.replace("\r\n", "\n")


def retry(blk: str) -> int:
    check_owner(blk)
    state = load(blk)
    for rec in state.values():
        if rec.get("tries"):
            rec["tries"] = 0
    save(blk, state)
    print(f"{blk}: rounds reset")
    return PASS


def show(blks: list[str]) -> int:
    code = PASS
    now = dispatch.active() if held(".dispatch.lock") else {}
    if now:
        print(f"an agent is working: {now['role']} on {now['block']}. Some files are out of its sight, so the picture below may be off\n")
    about, project = team.news(blks)
    for blk in blks:
        try:
            cfg, state = settings(blk), load(blk)
            view, (stage, why) = survey(blk, cfg, state), choose(blk, cfg, state)
            if any(rec.get("running") for rec in state.values()) and held(".orchestrate.lock"):
                stage, why = None, "being worked on now"
        except FlowError as exc:  # one broken block must not hide the others
            print(f"{blk}: error: {exc}\n")
            code = ERROR
            continue
        print(f"{blk}" + (f"  (owner: {', '.join(cfg['owner'])})" if cfg["owner"] else "") + f"  {tokens_used(blk):,} tokens so far")
        for s, (status, note) in view.items():
            if state.get(s, {}).get("running") and held(".orchestrate.lock"):
                status, note = "running", ""
            print(f"  {s:7} {status:8} {note}")
        if about.get(blk):
            print(f"  team: {about[blk]}")
        if old := outdated(blk, view):
            print(f"  careful: {old}")
        print(f"  next: {f'make go BLK={blk} would run {stage}' if stage else why}\n")
    if not blks:
        print("no blocks yet: make new BLK=<name> SPEC=<file>\n")
    if lessons.waiting():
        print(f"lessons from agents to keep or drop, learned on {', '.join(sorted({x['block'] for x in lessons.waiting()}))}: make lessons\n")
    for line in project:
        print(line)
    print(("\n" if project else "") + MENU + (TEAM_MENU if team.remote() else ""))
    return code


def outdated(blk: str, view: dict) -> str:
    """A sign-off page is a snapshot. It must not go on saying READY after something changed."""
    path = ROOT / "docs" / "signoff" / f"{blk}.md"
    if path.is_file() and path.read_text(encoding="utf-8").startswith(f"# {blk}: READY") and any(s not in ("done", "skip") for s, _ in view.values()):
        return f"docs/signoff/{blk}.md says READY, and that is no longer true. Once it is again: make report BLK={blk}"
    return ""


def recheck(blks: list[str]) -> int:
    """Run again what the project says has passed. A result in a file is a claim; this is the proof."""
    bad = []
    for blk in blks:
        cfg, state = settings(blk), load(blk)
        view, entry = survey(blk, cfg, state), lock.load().get(blk, {})
        if view["pd"][0] in ("done", "wait"):
            print(f"{blk}: the layout is not made again here, which takes hours; only its numbers are checked")
        names = [entry["signed_by"]] if entry else []
        names += [r["approved_by"] for r in state.values() if r.get("approved_by")]
        bad += [f"{blk}: decided by {n}, who is not an owner" for n in sorted({*names}) if cfg["owner"] and n not in cfg["owner"]]
        bad += dispatch.Bank().problems_in(blk) + [f"{blk}: {x}" for x in (outdated(blk, view),) if x]
        path = ROOT / "docs" / "blocks" / blk / "metrics.json"
        said = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        for stage, gate in (("verify", "G1"), ("synth", "G2"), ("pd", "G3")):
            if view[stage][0] not in ("done", "wait"):
                print(f"{blk}: {stage} is not claimed to have passed ({view[stage][0]})")
                continue
            code, checks = run_gate(gate, blk, keep=False)
            worse = [c for c, result in said.get(gate, {}).get("checks", {}).items() if result == "pass" and checks.get(c) != PASS]
            if code in (FAIL, ERROR, SKIPPED) or worse or code != PASS == state.get(stage, {}).get("result"):
                worse = worse or [c for c, result in checks.items() if result != PASS]
                bad.append(f"{blk}: {stage} is on record as passed, and now {', '.join(worse) or gate} does not")
    print("\n".join(f"WRONG {x}" for x in bad) or "everything on record as passed passes here too")
    return FAIL if bad else PASS


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cmd", choices=["next", "go", "stop", "change", "approve", "reject", "retry", "take", "share", "sync", "recheck"])
    parser.add_argument("blk", nargs="?")
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--why", default="")
    parser.add_argument("--spec", default="")
    parser.add_argument("--ask", default="")
    parser.add_argument("--now", action="store_true")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--upto", choices=STAGES)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.cmd == "stop":
        return stop(args.now)
    if not held(".dispatch.lock"):
        dispatch.recover()
    if args.cmd in ("next", "recheck"):
        return (show if args.cmd == "next" else recheck)(
            [args.blk] if args.blk else sorted(p.parent.name for p in (ROOT / "designs").glob("*/constraints.toml")))
    if args.cmd == "sync":
        return team.sync()
    block_dir(args.blk or "")
    if args.cmd == "go":
        return go(args.blk, args.upto, args.once)
    if args.cmd == "take":
        return take(args.blk, args.why)
    if args.cmd == "share":
        return share(args.blk, args.why, args.keep)
    if args.cmd == "reject":
        return reject(args.blk, args.stage, args.why, args.ask)
    if args.cmd == "change":
        return change(args.blk, args.spec, args.why, args.ask)
    return approve(args.blk, args.stage, args.why) if args.cmd == "approve" else retry(args.blk)


if __name__ == "__main__":
    os.chdir(ROOT)
    main_guard(main)
