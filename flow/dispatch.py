"""Run one role on one block through the first usable backend of its tier.

Usage: dispatch.py <role> --blk <blk> [--tier T] [--backend B] [--escalate]
                   [--memory scheme|full|none] [--timeout S] [--dry-run]
       dispatch.py --selftest     (fake backends in a temp copy; runs no agent)
Exit: the role's code. 0 pass, 1 fail (bounds_violation, ledger_not_updated,
ledger_malformed, check_failed),
2 error (no backend, CLI error, another run in progress), 3 timeout, turn cap reached, or stopped by a person.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lessons  # noqa: E402
import lock  # noqa: E402
from common import (ERROR, FAIL, HIDDEN, INCONCLUSIVE, NAMES, PASS, ROOT, RUNS, SKIPPED, TOOL, FlowError, append_jsonl, bench_files,  # noqa: E402
                    block_dir, main_guard, new_run, sha256, stoppable)
from membank import Bank  # noqa: E402

ROLES = TOOL / "flow" / "roles"
PERSONAL = Path.home() / ".config" / "agentflow" / "tiers.toml"
LEDGER_CAP, DIFF_CAP, FULL_CAP, PREFIX_CAP = 6000, 6000, 200_000, 12_000  # chars (prefix ~3K tokens)
ACTIVE = RUNS / ".active.json"  # there while a run is on; still there afterwards only if everything died
OURS = ["flow/state/", "flow/signed/", "flow/lock.json", "memory/lessons.jsonl", "runs/runs.jsonl"]  # written by the tool itself


# ---------------------------------------------------------------- role and tiers
def read_role(role: str, blk: str) -> tuple[dict, str]:
    path = ROLES / f"{role}.md"
    if not path.is_file():
        raise FlowError(f"unknown role {role!r}; roles: {', '.join(p.stem for p in sorted(ROLES.glob('*.md')))}")
    text = path.read_text(encoding="utf-8").replace("{blk}", blk).replace("{sub}", blk)
    _, head, body = text.split("---", 2)
    meta: dict = {}
    for line in head.strip().splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    for key in ("writes", "reads", "hides"):
        meta[key] = [p.strip() for p in meta.get(key, "").split(",") if p.strip()]
    meta["writes"].append(f"memory/{role}.md")
    meta["max_turns"] = int(meta.get("max_turns", 40))
    return meta, body.strip()


def load_tiers() -> dict:
    """Which workers exist is personal: a project repo can never supply a command to run."""
    path = PERSONAL if ROOT != TOOL and PERSONAL.is_file() else TOOL / "flow" / "tiers.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def independence() -> str:
    """agent: tests and RTL come from separate agents that cannot see each other's work; a different family
    is preferred. family: a different family is required."""
    path = ROOT / "agentflow.toml"
    value = tomllib.loads(path.read_text(encoding="utf-8")).get("independence", "agent") if path.is_file() else "agent"
    if value not in ("agent", "family"):
        raise FlowError(f"agentflow.toml: independence must be agent or family, not {value!r}")
    return value


def runs_log() -> list[dict]:
    path = RUNS / "runs.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def failed_rtl_rounds(blk: str) -> int:
    """Distinct RTL versions that failed lint, sim or formal in G1. A weak mutation score is verif's problem."""
    path = RUNS / "gates.jsonl"
    log = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.is_file() else []
    return len({g["rtl"] for g in log if g["block"] == blk and g["gate"] == "G1"
                and any(g["checks"].get(c) == FAIL for c in ("lint", "sim", "formal"))})


STEP_UP = {"low": "medium", "medium": "high"}


def filled_up(role: str, blk: str) -> int:
    """How many runs in a row, latest first, this job ran out of turns or time. A finished run resets it."""
    count = 0
    for run in reversed([r for r in runs_log() if r["role"] == role and r["block"] == blk and "stopped" not in r.get("reasons", [])]):
        if run["exit_code"] != INCONCLUSIVE:
            break
        count += 1
    return count


def job_tokens(blk: str, prompt: str) -> int:
    """Rough size of the job before any work: the prompt plus the block's own files, 4 characters a token."""
    files = [p for p in bench_files() if p.startswith(f"designs/{blk}/")]
    return (len(prompt) + sum((ROOT / p).stat().st_size for p in files)) // 4


def fits(backend: dict, need: int) -> bool:
    return need <= backend.get("context", float("inf")) / 2  # the other half is for the work itself


def route(role: str, blk: str, tier: str, need: int) -> str:
    """Move a job up when it keeps filling its worker, or when no worker of the tier can hold it."""
    tiers = load_tiers()
    for _ in range(filled_up(role, blk)):
        tier = STEP_UP.get(tier, tier)
    while tier in STEP_UP and not any(fits(tiers["backends"][n], need) and usable(n, tiers["backends"][n]) is None
                                      for n in tiers["tiers"].get(tier, [])):
        tier = STEP_UP[tier]
    return tier


def pick_tier(role: str, meta: dict, blk: str, args: argparse.Namespace) -> str:
    if args.tier:
        return args.tier
    if args.escalate:
        if not meta.get("escalate_to"):
            raise FlowError(f"role {role} has no escalate_to")
        return meta["escalate_to"]
    if meta.get("escalate_to"):
        failed = failed_rtl_rounds(blk)
        if failed >= 2:
            print(f"escalating {role} to {meta['escalate_to']}: {failed} RTL versions of {blk} failed G1")
            return meta["escalate_to"]
    return meta["tier"]


def usable(name: str, backend: dict) -> str | None:
    """None if usable, else the reason it is skipped."""
    found = shutil.which(backend["cli"])
    if not found:
        return f"{backend['cli']} not on PATH"
    if found.startswith("/mnt/"):  # a Windows binary reached through WSL interop; agents must run in Linux
        return f"{backend['cli']} resolves to Windows {found}; install it inside WSL (env/setup_agents.sh)"
    if backend.get("key_env") and not os.environ.get(backend["key_env"]):
        return f"{backend['key_env']} not set"
    if backend.get("needs_model") and not backend.get("model"):
        return "model not set in tiers.toml"
    if backend.get("family", "set-me") == "set-me":
        return "family not set in tiers.toml"
    return None


def resolve(role: str, meta: dict, blk: str, tier: str, forced: str | None, need: int = 0) -> tuple[str, dict]:
    tiers = load_tiers()
    if tier not in tiers["tiers"]:
        raise FlowError(f"unknown tier {tier!r}")
    forced = forced or os.environ.get("WORKER") or None  # make go WORKER=session
    names = [forced] if forced else tiers["tiers"][tier]
    avoid = None
    if meta.get("independent_of"):
        # Whoever last changed the RTL is its author, even if that run ended in a fail or a timeout.
        rtl = f"designs/{blk}/{ {'rtl': 'rtl/', 'verif': 'tb/'}[meta['independent_of']] }"
        author = [r for r in runs_log() if r["block"] == blk and any(p.startswith(rtl) for p in r.get("changed", []))]
        if author:
            avoid = author[-1]["family"]
    second_best = None
    for name in names:
        backend = tiers["backends"].get(name)
        if backend is None:
            raise FlowError(f"backend {name!r} is not defined in tiers.toml")
        reason = usable(name, backend)
        if reason is None and not forced and not fits(backend, need):
            reason = f"too small for this job (about {need} tokens before any work)"
        if reason is None and avoid and backend["family"] == avoid:
            reason = f"family {avoid} wrote the current {meta['independent_of']}"
            second_best = second_best or (name, backend)
        print(f"backend {name}: {'usable' if reason is None else 'skip, ' + reason}")
        if reason is None:
            return name, backend
    if second_best and independence() == "agent":
        print(f"no other family available: {second_best[0]} runs as a separate agent that cannot see the other's work")
        return second_best
    hint = f" (must differ from family {avoid})" if avoid else ""
    raise FlowError(f"no usable backend for role {role} in tier {tier}{hint}; never falling back to the same family")


def build_argv(backend: dict, max_turns: int, prompt: str) -> tuple[list[str], str | None]:
    model = backend.get("model", "")
    argv = [part.replace("{tool}", str(TOOL)).replace("{model}", model).replace("{max_turns}", str(max_turns)) for part in backend["cmd"]]
    if model:
        argv += [a.replace("{model}", model) for a in backend.get("model_args", [])]
    argv += load_tiers().get("cli_args", {}).get(backend["cli"], [])
    if "-" in argv:  # the stdin marker stays last
        argv.remove("-")
        argv.append("-")
    if backend.get("prompt_as_arg"):
        return argv + [prompt], None
    return argv, prompt


def cli_env(backend: dict, meta: dict) -> dict[str, str]:
    tiers, cli = load_tiers(), backend["cli"]
    return tiers.get("cli_env", {}).get(cli, {}) | tiers.get("cache_env", {}).get(cli, {}).get(meta.get("cache_ttl"), {})


# ---------------------------------------------------------------- context pack
def last_gate(blk: str) -> str:
    """The block's latest gate run, when it did not pass: what failed and where the log is."""
    path = RUNS / "gates.jsonl"
    runs = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.is_file() else []
    last = next((r for r in reversed(runs) if r["block"] == blk), None)
    if last is None or last["exit_code"] == PASS:
        return ""
    bad = [f"{c} {NAMES[code]}" for c, code in last["checks"].items() if code not in (PASS, SKIPPED)]
    return f"\n## Latest gate run: {last['gate']} did not pass\n{', '.join(bad)}. Log: runs/{last['run_id']}/full.log\n"


STAGE_OF = {"spec": "spec", "arch": "arch", "rtl": "rtl", "integrator": "rtl", "verif": "tests"}


def since_last_time(role: str, blk: str) -> str:
    """For a job that is done again: what changed since this role last finished it, and whether a run was cut short."""
    path, text = ROOT / "flow" / "state" / f"{blk}.json", ""
    try:
        done = json.loads(path.read_text(encoding="utf-8")).get(STAGE_OF.get(role, ""), {}).get("rev", 0)
    except (OSError, ValueError):
        done = 0
    now = lock.rev(blk)
    if role == "spec" and now:
        diff, title = lock.changes(blk, now, ("spec.md", "constraints.toml")), f"since revision {now} was signed"
        rule = ("Update the contract and the reference model for this and nothing else. Keep the ids of rules that stay, never reuse "
                "the id of a rule that goes, and log a new SPEC-n for anything unclear.")
    elif done and done < now:
        diff, title = lock.changes(blk, done, ("contract.json",), now), f"since you last did this job (revision {done} to {now})"
        rule = "Your earlier work is in place. Change what this calls for and nothing else; if nothing is needed, say so in the ledger."
    else:
        diff = ""
    if diff:
        cut = "" if len(diff) <= DIFF_CAP else f"\n(cut; the signed copies are in flow/signed/{blk}/)"
        text += f"\n## What changed {title}\n{rule}\n```diff\n{diff[:DIFF_CAP]}{cut}\n```\n"
    last = next((r for r in reversed(runs_log()) if r["role"] == role and r["block"] == blk), None)
    if last and "stopped" in last.get("reasons", []):
        text += "\n## Your last run was stopped partway\nWhat it wrote is still in your files. Check it before you build on it.\n"
    return text


def context(role: str, meta: dict, body: str, blk: str, memory: str) -> str:
    cons = (block_dir(blk) / "constraints.toml").read_text(encoding="utf-8")
    # T0: pinned, identical bytes on every run of this role and block, so it caches.
    prefix = (f"# agentflow: role {role}, block {blk}\n"
              + (f"The hard rules below override everything else.\n\n{(TOOL / 'AGENTS.md').read_text(encoding='utf-8')}\n"
                 if ROOT != TOOL else "Follow AGENTS.md in the bench root; its hard rules override everything below.\n\n") +
              f"## Role\n{body}\n\n## You may write only\n" + "\n".join(f"- {w}" for w in meta["writes"])
              + "\n\n## Your sources, besides the files you write (open what you need)\n" + "\n".join(f"- {r}" for r in meta["reads"])
              + f"\n\n## Constraints (designs/{blk}/constraints.toml)\n{cons}\n")
    if len(prefix) > PREFIX_CAP:
        print(f"warning: pinned prefix is {len(prefix)} chars, over the {PREFIX_CAP} char target")
    parts = [prefix, "\n# Volatile context\n"]
    if memory != "none":
        neighbours = tomllib.loads(cons).get("design", {}).get("neighbours", [])
        parts.append(f"## Memory of {blk}\n" + (Bank().pack(blk, LEDGER_CAP) or "(empty)\n")
                     + f"\nEverything else on record (neighbours: {', '.join(neighbours) or 'none'}; closed issues, ADRs, "
                       "other roles' lessons) is one call away. Ask before you assume something about another block:\n"
                       f"make recall BLK={blk} Q=\"words or ids, e.g. lsu/DEC-6\"\n")
    parts.append(since_last_time(role, blk))
    parts.append(last_gate(blk))
    mem = ROOT / "memory" / f"{role}.md"
    parts.append(f"\n## Role memory (memory/{role}.md)\n" + (mem.read_text(encoding="utf-8") if mem.is_file() else "(empty)\n"))
    if memory == "full":
        old = [ROOT / r["transcript"] for r in runs_log()
               if r["role"] == role and r["block"] == blk and r.get("transcript")]
        text = "".join(f"\n### {p.parent.name}\n{p.read_text(encoding='utf-8', errors='replace')}"
                       for p in old if p.is_file())
        if text:
            parts.append("\n## Previous transcripts\n" + text[-FULL_CAP:])
    return "".join(parts)


# ---------------------------------------------------------------- bounds
def snapshot() -> dict[str, bytes]:
    return {p: (ROOT / p).read_bytes() for p in bench_files()}


def allowed(path: str, writes: list[str]) -> bool:
    return any(path == w.rstrip("/") or (w.endswith("/") and path.startswith(w)) for w in writes)


def enforce_bounds(before: dict[str, bytes], writes: list[str], keep: Path) -> tuple[list[str], list[str]]:
    """Revert changes outside writes, keeping a copy under `keep` (a human may have been editing too).
    Returns (violations, changed paths inside writes)."""
    after = bench_files()
    changed = sorted({p for p in after if p not in before or (ROOT / p).read_bytes() != before[p]}
                     | {p for p in before if p not in after})
    violations = [p for p in changed if not allowed(p, writes)]
    for p in violations:
        if p in after:
            (keep / p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / p, keep / p)
        if p in before:
            (ROOT / p).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / p).write_bytes(before[p])
        else:
            (ROOT / p).unlink(missing_ok=True)
    return violations, [p for p in changed if p not in violations]


# ---------------------------------------------------------------- usage
def usage(form: str | None, stdout: str) -> dict:
    fields = dict.fromkeys(["input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens",
                            "cost_usd", "turns"])
    try:
        if form == "single-json":
            data = json.loads(stdout)
            u = data.get("usage", {})
            fields.update(input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
                          cache_read_tokens=u.get("cache_read_input_tokens"),
                          cache_write_tokens=u.get("cache_creation_input_tokens"),
                          cost_usd=data.get("total_cost_usd"), turns=data.get("num_turns"))
            fields["is_error"] = data.get("is_error")
            fields["subtype"] = data.get("subtype")
        elif form == "events":
            turns = [json.loads(line) for line in stdout.splitlines() if '"turn.completed"' in line]
            if turns:
                total = lambda k: sum(t.get("usage", {}).get(k) or 0 for t in turns)  # noqa: E731
                # this CLI counts cached tokens inside input_tokens; report uncached input like the other one
                fields.update(input_tokens=total("input_tokens") - total("cached_input_tokens"), output_tokens=total("output_tokens"),
                              cache_read_tokens=total("cached_input_tokens"), turns=len(turns))
    except (ValueError, AttributeError):
        pass
    return fields


# ---------------------------------------------------------------- run
def run_cli(argv: list[str], stdin: str | None, env: dict, timeout: int) -> tuple[str, str, int | None, str]:
    """(stdout, stderr, exit code, how it was cut short: "", "timeout" or "stopped"). Cutting it short kills the whole
    process group, so no tool the agent started can keep writing after the bounds check."""
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                            cwd=ROOT, env=env, start_new_session=True)
    (RUNS / env["AGENTFLOW_RUN_ID"] / "pid").write_text(str(proc.pid))
    parent, end, cut = os.getppid(), time.monotonic() + timeout, ""
    while True:
        try:
            out, err = proc.communicate(stdin, timeout=0.5)
            return out, err, proc.returncode, ""
        except subprocess.TimeoutExpired:
            stdin = None  # already on its way
            # the command that started us can be killed outright; the agent must not go on alone
            cut = "timeout" if time.monotonic() > end else "stopped" if os.getppid() != parent else ""
        except KeyboardInterrupt:
            cut = "stopped"
        if cut:
            os.killpg(proc.pid, signal.SIGKILL)
            out, err = proc.communicate()
            return out or "", (err or "") + f"\n{cut}", None, cut


def hide(patterns: list[str]) -> None:
    """Move files a role must not see out of its way. ponytail: hidden, not locked away; an agent that goes
    looking in runs/.hidden breaks rule 2. Use a container per role if that ever happens."""
    for path in sorted({f for p in patterns for f in (ROOT.glob(f"{p}**/*") if p.endswith("/") else ROOT.glob(p)) if f.is_file()}):
        dest = HIDDEN / path.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(path, dest)


def unhide(keep: Path) -> None:
    """Put them back. Anything written in their place meanwhile is kept aside: the original wins."""
    for path in [f for f in HIDDEN.rglob("*") if f.is_file()] if HIDDEN.is_dir() else []:
        home = ROOT / path.relative_to(HIDDEN)
        if home.exists():
            (keep / path.relative_to(HIDDEN)).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(home, keep / path.relative_to(HIDDEN))
        home.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(path, home)
    shutil.rmtree(HIDDEN, ignore_errors=True)


def one_at_a_time():
    """The bounds check cannot tell two runs' writes apart, so only one run may be active.
    ponytail: one lock for the bench; give each lane its own clone if parallel runs are wanted."""
    import fcntl  # Linux only, like the agents
    handle = (RUNS / ".dispatch.lock").open("w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise FlowError("another dispatch run is in progress on this bench") from None
    return handle  # held until closed


def active() -> dict:
    """The run that is on, or was on when everything died."""
    try:
        return json.loads(ACTIVE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def recover() -> None:
    """After a crash or power cut: bring hidden files back and log the run as stopped. Files outside its area are
    named, not reverted: by now the change may be the person's own."""
    run = active()
    if not run:
        return
    try:  # the agent may have outlived us. Its environment proves the number was not given to another program since
        pid = int((RUNS / run["run_id"] / "pid").read_text())
        if f"AGENTFLOW_RUN_ID={run['run_id']}".encode() in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0"):
            os.killpg(pid, signal.SIGKILL)
    except (OSError, ValueError):
        pass
    unhide(RUNS / run["run_id"] / "reverted")
    now = {p: sha256(ROOT / p) for p in bench_files()}
    changed = sorted(p for p in now.keys() | run["files"].keys() if now.get(p) != run["files"].get(p))
    outside = [p for p in changed if not allowed(p, [*run["writes"], *OURS])]
    lessons.collect(run["role"], run["memory"], run["block"], run["run_id"])
    append_jsonl(RUNS / "runs.jsonl", {k: run[k] for k in ("run_id", "role", "block", "tier", "backend", "family", "prompt_chars")}
                 | {"time": run["time"], "exit_code": INCONCLUSIVE, "reasons": ["stopped"], "bounds_violations": outside,
                    "changed": [p for p in changed if p not in outside]})
    ACTIVE.unlink()
    print(f"the {run['role']} job on {run['block']} was cut off; what it wrote is kept, and make go carries on from there")
    if outside:
        print(f"changed since that job began, outside its area; check with git diff that you know why: {', '.join(outside)}")


def dispatch(args: argparse.Namespace) -> int:
    blk = args.blk
    block_dir(blk)
    meta, body = read_role(args.role, blk)
    tier = pick_tier(args.role, meta, blk, args)
    prompt = context(args.role, meta, body, blk, args.memory)
    need = job_tokens(blk, prompt)
    if not (args.tier or args.backend or os.environ.get("WORKER")):
        start, tier = tier, route(args.role, blk, tier, need)
        if tier != start:
            print(f"moved up from {start} to {tier}: the job is too big for, or keeps filling, {start} workers")
    name, backend = resolve(args.role, meta, blk, tier, args.backend, need)
    argv, stdin = build_argv(backend, meta["max_turns"], prompt)
    shown = [a if a != prompt else "<prompt>" for a in argv]
    print(f"role {args.role} block {blk} tier {tier} backend {name} family {backend['family']} "
          f"model {backend.get('model') or '(cli default)'} memory {args.memory}")
    print(f"argv: {json.dumps(shown)}" + ("  (prompt on stdin)" if stdin else ""))
    print(f"prompt: {len(prompt)} chars, about {len(prompt) // 4} tokens")
    if args.dry_run:
        return PASS
    lock = one_at_a_time()  # noqa: F841  keep the handle alive
    run_id, folder = new_run(f"{args.role}-{blk}")
    recover()  # an earlier run may have died; its files must be back before this one looks
    unhide(folder / "reverted")
    prompt = context(args.role, meta, body, blk, args.memory)  # again, now that everything is in place
    argv, stdin = build_argv(backend, meta["max_turns"], prompt)
    (folder / "prompt.md").write_text(prompt, encoding="utf-8")
    before, start = snapshot(), time.monotonic()
    mem = ROOT / "memory" / f"{args.role}.md"
    lessons_before = mem.read_text(encoding="utf-8") if mem.is_file() else None
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    ACTIVE.write_text(json.dumps({"run_id": run_id, "role": args.role, "block": blk, "tier": tier, "backend": name, "family": backend["family"],
                                  "prompt_chars": len(prompt), "time": stamp, "writes": meta["writes"], "memory": lessons_before,
                                  "files": {p: hashlib.sha256(data).hexdigest() for p, data in before.items()}}), encoding="utf-8")
    stoppable()
    env = os.environ | cli_env(backend, meta) | {"AGENTFLOW_ROLE": args.role, "AGENTFLOW_BLK": blk,
                                                 "AGENTFLOW_RUN_ID": run_id, "AGENTFLOW_TIER": tier}
    try:
        hide(meta["hides"])
        stdout, stderr, cli_code, cut = run_cli(argv, stdin, env, args.timeout)
    finally:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, signal.SIG_IGN)  # tidying up takes a moment and must finish
        (RUNS / "job.json").unlink(missing_ok=True)
        unhide(folder / "reverted")
    wall = round(time.monotonic() - start, 1)
    (folder / "transcript.txt").write_text(stdout, encoding="utf-8")
    (folder / "stderr.txt").write_text(stderr, encoding="utf-8")
    violations, changed = enforce_bounds(before, meta["writes"], folder / "reverted")
    offered = lessons.collect(args.role, lessons_before, blk, run_id)  # after the bounds check, which would undo it
    reasons = []
    if violations:
        reasons.append("bounds_violation")
    if cut == "stopped":
        reasons.append("stopped")
    ledger = f"docs/blocks/{blk}/"
    if not cut and any(w.startswith(ledger) for w in meta["writes"]) and not any(p.startswith(ledger) for p in changed):
        reasons.append("ledger_not_updated")
    malformed = Bank().problems_in(blk)
    if malformed:
        reasons.append("ledger_malformed")
        print("\n".join(malformed))
    if meta.get("check") and not cut:  # the script judges, not the agent's word
        res = subprocess.run([sys.executable, str(TOOL / "flow" / "digest.py"), f"{meta['check']}-{blk}", "--",
                              sys.executable, str(TOOL / "flow" / "sim.py"), meta["check"], blk], cwd=ROOT)
        if res.returncode != PASS:
            reasons.append(f"check_failed:{meta['check']}")
    used = usage(backend.get("usage"), stdout)
    is_error, capped_turns = used.pop("is_error", None), used.pop("subtype", None) == "error_max_turns"
    if capped_turns:
        reasons.append("max_turns")
    if "bounds_violation" in reasons:
        code = FAIL
    elif cut or capped_turns:
        code = INCONCLUSIVE
    elif cli_code != 0 or is_error:
        code = ERROR
    else:
        code = FAIL if reasons else PASS
    append_jsonl(RUNS / "runs.jsonl", {
        "run_id": run_id, "time": stamp,
        "role": args.role, "block": blk, "tier": tier, "backend": name, "family": backend["family"],
        "model": backend.get("model") or None, "memory": args.memory, "prompt_chars": len(prompt), "exit_code": code, "cli_exit": cli_code,
        "wall_s": wall, **used, "reasons": reasons, "bounds_violations": violations,
        "changed": changed, "transcript": (folder / "transcript.txt").relative_to(ROOT).as_posix(),
    })
    ACTIVE.unlink(missing_ok=True)
    if offered:
        print(f"{offered} new lessons wait for a person: make lessons")
    print(f"run {run_id}: exit {code}" + (f" ({', '.join(reasons)})" if reasons else "")
          + (f"; reverted {violations}" if violations else ""))
    return code


# ---------------------------------------------------------------- selftest
def selftest() -> int:
    """Family refusal and bounds revert, in a temp copy with fake python backends. Runs no agent."""
    tmp = Path(tempfile.mkdtemp(prefix="agentflow-selftest-"))
    try:
        for rel in bench_files():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, tmp / rel)
        subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
        py = sys.executable
        # no backslashes: the command goes through a TOML basic string
        writer = ("import pathlib as p; p.Path('designs/t1-uart/rtl/fake.sv').write_text('module fake; endmodule');"
                  "p.Path('AGENTS.md').write_text('tampered'); p.Path('stray.txt').write_text('x');"
                  "p.Path('docs/blocks/t1-uart/issues.md').open('a').write('- RTL-1 [open] (2026-12-21): see DEC-9')")
        (tmp / "flow" / "tiers.toml").write_text(f"""
[tiers]
high = ["fake-a", "fake-b"]
medium = ["fake-a"]
only_a = ["fake-a"]
[backends.fake-a]
family = "fam-a"
cli = "{py}"
model = ""
cmd = ["{py}", "-c", "{writer}"]
[backends.fake-b]
family = "fam-b"
cli = "{py}"
model = ""
cmd = ["{py}", "-c", "print('{{}}')"]
""")
        (tmp / "runs").mkdir(exist_ok=True)
        run = lambda *a: subprocess.run([py, str(tmp / "flow" / "dispatch.py"), *a],  # noqa: E731
                                        cwd=tmp, capture_output=True, text=True)
        # 1. a fake run that writes outside writes: gets reverted and logged
        res = run("rtl", "--blk", "t1-uart")
        log = [json.loads(x) for x in (tmp / "runs" / "runs.jsonl").read_text().splitlines()]
        assert res.returncode == FAIL, res.stdout + res.stderr
        assert set(log[-1]["bounds_violations"]) == {"AGENTS.md", "stray.txt"}, log[-1]
        assert "ledger_malformed" in log[-1]["reasons"] and "DEC-9, which does not exist" in res.stdout, res.stdout
        assert (tmp / "AGENTS.md").read_text() != "tampered" and not (tmp / "stray.txt").exists()
        assert (tmp / "designs/t1-uart/rtl/fake.sv").exists()
        kept = tmp / "runs" / log[-1]["run_id"] / "reverted"
        assert (kept / "stray.txt").exists() and (kept / "AGENTS.md").read_text() == "tampered"
        print("selftest: write outside writes: reverted and logged as bounds_violation  ok")
        # 2. verif refuses the family that last changed the RTL, even from a run that did not pass
        append_jsonl(tmp / "runs" / "runs.jsonl", {"run_id": "fake", "role": "rtl", "block": "t1-uart",
                                                    "family": "fam-a", "exit_code": FAIL,
                                                    "changed": ["designs/t1-uart/rtl/fake.sv"]})
        res = run("verif", "--blk", "t1-uart", "--dry-run")
        assert res.returncode == PASS and "backend fake-b" in res.stdout and "family fam-b" in res.stdout, res.stdout
        res = run("verif", "--blk", "t1-uart", "--dry-run", "--tier", "only_a")
        assert res.returncode == ERROR and "must differ from family fam-a" in res.stdout, res.stdout
        print("selftest: verif skips the rtl author's family and exits 2 when none is left  ok")
        # 3. rtl escalates after two different RTL versions failed G1, not on repeats or weak mutation scores
        gates = tmp / "runs" / "gates.jsonl"
        entry = lambda rtl, check: append_jsonl(gates, {"block": "t1-uart", "gate": "G1", "rtl": rtl,  # noqa: E731
                                                        "run_id": "fake", "exit_code": FAIL, "checks": {check: FAIL}})
        entry("v1", "sim"), entry("v1", "sim"), entry("v2", "mutation")
        assert "tier medium" in run("rtl", "--blk", "t1-uart", "--dry-run").stdout
        entry("v3", "lint")
        assert "tier high" in run("rtl", "--blk", "t1-uart", "--dry-run").stdout
        print("selftest: rtl escalates after two RTL versions fail G1  ok")
        # 4. a second run is refused while one is active; a timeout kills the agent's children too
        tiers = tmp / "flow" / "tiers.toml"
        tiers.write_text(tiers.read_text().replace(writer, "import subprocess as s; s.run(['sh', '-c', "
                                                   "'sleep 3; touch late.txt'])"))
        first = subprocess.Popen([py, str(tmp / "flow" / "dispatch.py"), "rtl", "--blk", "t1-uart", "--tier", "medium",
                                  "--timeout", "2"], cwd=tmp, stdout=subprocess.PIPE, text=True)
        time.sleep(1)
        res = run("rtl", "--blk", "t1-uart")
        assert res.returncode == ERROR and "in progress" in res.stdout, res.stdout
        first.communicate()
        time.sleep(2.5)
        assert first.returncode == INCONCLUSIVE and not (tmp / "late.txt").exists(), first.returncode
        print("selftest: one run at a time, timeout kills the whole process group  ok")
        return PASS
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check_names() -> int:
    """No file except flow/tiers.toml names a model (pattern kept in tiers.toml so it can't match itself)."""
    pattern = load_tiers()["model_name_pattern"]
    res = subprocess.run(["git", "grep", "--untracked", "-n", "-i", "-P", pattern, "--", ".",
                          ":!flow/tiers.toml"], cwd=ROOT, capture_output=True, text=True)
    if res.returncode == 0:
        print("model names found outside flow/tiers.toml:\n" + res.stdout)
        return FAIL
    if res.returncode != 1:
        print(f"git grep failed: {res.stderr}")
        return ERROR
    print("check-names: no model named outside flow/tiers.toml  ok")
    return PASS


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    if "--check-names" in sys.argv:
        return check_names()
    parser = argparse.ArgumentParser(description="Run one role on one block.")
    parser.add_argument("role")
    parser.add_argument("--blk", required=True)
    parser.add_argument("--tier")
    parser.add_argument("--backend")
    parser.add_argument("--escalate", action="store_true")
    parser.add_argument("--memory", choices=["scheme", "full", "none"], default="scheme")
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--dry-run", action="store_true")
    return dispatch(parser.parse_args())


if __name__ == "__main__":
    os.chdir(ROOT)
    main_guard(main)
