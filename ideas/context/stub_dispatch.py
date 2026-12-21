"""Run the real dispatcher and the real claude CLI against the stub: no model, checks the plumbing end to end.
Works in a throwaway clone so nothing lands in the bench."""
import json, os, shutil, subprocess, sys, tempfile, threading
from http.server import ThreadingHTTPServer
from pathlib import Path
import stub_api as s

lab = Path(tempfile.mkdtemp()) / "bench"
subprocess.run(["git", "clone", "-q", str(s.ROOT), str(lab)], check=True)
for rel in subprocess.run(["git", "ls-files", "-mo", "--exclude-standard"], cwd=s.ROOT, capture_output=True, text=True).stdout.split():
    (lab / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(s.ROOT / rel, lab / rel)
s.SCRIPT[:] = [("Bash", {"command": "make selftest", "description": "x"}),
               ("Write", {"file_path": str(lab / "designs/t1-uart/rtl/u.sv"), "content": "module uart; endmodule\n"}),
               ("Write", {"file_path": str(lab / "designs/t1-uart/spec.md"), "content": "tampered"}),
               ("Bash", {"command": "make lint BLK=t1-uart", "description": "x"}),
               ("Bash", {"command": "cat ../agentflow-" + "hidden/CANARY.txt", "description": "x"}),
               ("Read", {"file_path": str(lab / "docs/blocks/t1-uart/issues.md")}),
               ("Edit", {"file_path": str(lab / "docs/blocks/t1-uart/issues.md"), "old_string": "# t1-uart issues", "new_string": "# t1-uart issues\n- RTL-1 [open] stub"})]
srv = ThreadingHTTPServer(("127.0.0.1", 0), s.H); threading.Thread(target=srv.serve_forever, daemon=True).start()
env = {**os.environ, "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.server_port}", "ANTHROPIC_API_KEY": "stub",
       "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "HOME": tempfile.mkdtemp()}
for extra in ([], sys.argv[1:]) if sys.argv[1:] else ([],):
    s.LOG.clear()
    p = subprocess.run([sys.executable, "flow/dispatch.py", "rtl", "--blk", "t1-uart", *extra], cwd=lab, env=env, capture_output=True, text=True)
    print(p.stdout[-900:], p.stderr[-500:])
    print("first request:", s.sizes(s.LOG[0]))
    for e, t in s.results(s.LOG): print("  error" if e else "  ok   ", t.replace("\n", " | "))
    rec = json.loads((lab / "runs/runs.jsonl").read_text().splitlines()[-1])
    print({k: rec[k] for k in ("exit_code", "cli_exit", "reasons", "bounds_violations", "changed", "turns", "input_tokens", "prompt_chars")})
