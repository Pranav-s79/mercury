"""`make go` end to end: real orchestrator, dispatcher and agent CLI in a throwaway clone; the model is a local stub."""
import json, os, shutil, subprocess, sys, tempfile, threading
from http.server import ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "context"))
import stub_api as s

lab = Path(tempfile.mkdtemp()) / "bench"
subprocess.run(["git", "clone", "-q", str(s.ROOT), str(lab)], check=True)
for rel in subprocess.run(["git", "ls-files", "-mo", "--exclude-standard"], cwd=s.ROOT, capture_output=True, text=True).stdout.split():
    if (s.ROOT / rel).is_file():
        (lab / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(s.ROOT / rel, lab / rel)
subprocess.run(["git", "config", "user.name", "lead"], cwd=lab)
d, led = lab / "designs/t1-uart", lab / "docs/blocks/t1-uart/issues.md"
s.SCRIPT[:] = [("Bash", {"command": "make go BLK=t1-uart", "description": "an agent must not be able to do this"}),
               ("Read", {"file_path": str(d / "contract.json")}),
               ("Write", {"file_path": str(d / "contract.json"), "content": '{"block": "t1-uart", "top": "uart", "ports": []}'}),
               ("Write", {"file_path": str(d / "ref/model.py"), "content": "x = 1\n"}),
               ("Read", {"file_path": str(led)}),
               ("Edit", {"file_path": str(led), "old_string": "# t1-uart issues", "new_string": "# t1-uart issues\n- SPEC-1 [open] (2026-12-21): stub"})]
srv = ThreadingHTTPServer(("127.0.0.1", 0), s.H); threading.Thread(target=srv.serve_forever, daemon=True).start()
env = {**os.environ, "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.server_port}", "ANTHROPIC_API_KEY": "stub",
       "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "HOME": tempfile.mkdtemp(), "WHY": "it's \"too\" $(big)"}
def make(*a):
    p = subprocess.run(["make", "-s", *a, "BLK=t1-uart"], cwd=lab, env=env, capture_output=True, text=True)
    print(f"$ make {' '.join(a)}  -> {p.returncode}\n" + "\n".join("   " + x[:170] for x in p.stdout.splitlines() if not x.startswith("argv")))
make("next"); make("go")
print("agent asked to start work itself:", s.results(s.LOG)[0])
make("go"); make("reject", "STAGE=spec"); print("   " + led.read_text().splitlines()[-1])
make("next"); shutil.rmtree(lab.parent)
