"""A worker that is the AI session a person already has open: it gives each job to a fresh sub-agent of its own.

  make go BLK=x WORKER=session   (in the background) hands out jobs and waits for each
  make job                       waits for the next job and says where its prompt is, or that work has stopped
  make done [TOKENS=n]           the sub-agent finished; the tool now checks its work
While a job is out, approving, rejecting and signing are refused, so a sub-agent cannot do them.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ERROR, PASS, ROOT, RUNS, FlowError, held, main_guard  # noqa: E402

JOB = RUNS / "job.json"


def wait() -> int:
    """Run by the dispatcher in place of an agent CLI. The prompt is already in the run folder."""
    sys.stdin.read()
    run_id, folder = os.environ["AGENTFLOW_RUN_ID"], RUNS / os.environ["AGENTFLOW_RUN_ID"]
    JOB.write_text(json.dumps({"run_id": run_id, "role": os.environ["AGENTFLOW_ROLE"], "block": os.environ["AGENTFLOW_BLK"],
                               "tier": os.environ.get("AGENTFLOW_TIER"), "pid": os.getpid(),
                               "prompt": (folder / "prompt.md").relative_to(ROOT).as_posix()}))
    try:
        while not (folder / "done").is_file():
            time.sleep(0.3)
        tokens = (folder / "done").read_text().strip()
        print(json.dumps({"usage": {"input_tokens": int(tokens)} if tokens else {}, "is_error": False}))
        return PASS
    finally:
        JOB.unlink(missing_ok=True)


def current() -> dict | None:
    """The job that is out, dropping one whose dispatcher was killed."""
    try:
        job = json.loads(JOB.read_text())
        os.kill(job["pid"], 0)
        return job
    except ProcessLookupError:
        JOB.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass
    return None


def news() -> str:
    """What make go said since the last make job: what failed, what changed, who asks for something."""
    path, seen = RUNS / ".said", RUNS / ".said.read"
    try:
        path.replace(seen)
        return seen.read_text(encoding="utf-8") + "\n"
    except OSError:
        return ""


def job(limit: float = 100) -> int:
    seen = time.monotonic()
    end = seen + limit
    while time.monotonic() < end:
        out = current()
        if out:
            print(news() + f"job: {out['role']} on {out['block']}, suggested strength: {out['tier']}\n"
                  f"Give a FRESH sub-agent the file {out['prompt']} and nothing else, then run: make done")
            return PASS
        if held(".orchestrate.lock"):
            seen = time.monotonic()
        elif time.monotonic() - seen > 5:  # make go in the background needs a moment to start
            print(news() + "no job: make go has stopped. Where things stand now:\n", flush=True)
            return subprocess.run([sys.executable, str(Path(__file__).with_name("orchestrate.py")), "next"], cwd=ROOT).returncode
        time.sleep(0.5)
    print("still checking; run make job again")
    return PASS


def done(tokens: str) -> int:
    out = current()
    if not out:
        raise FlowError("no job is out")
    if tokens and not tokens.isdigit():
        raise FlowError("TOKENS must be a whole number")
    (RUNS / out["run_id"] / "done").write_text(tokens)
    print(f"{out['role']} on {out['block']}: handed in; make job shows what is next")
    return PASS


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd not in ("wait", "job", "done"):
        print(__doc__)
        sys.exit(ERROR)
    main_guard({"wait": wait, "job": job, "done": lambda: done("".join(sys.argv[2:3]))}[cmd])
