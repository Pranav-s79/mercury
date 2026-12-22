"""The real agent program against a small web server that plays the model: do its flags, permissions and reports work as we assume?
Nothing leaves this machine and no tokens are used. Run: python3 tests/test_cli.py  (skipped when the program is not installed)"""
import json, os, shutil, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

found = shutil.which("claude")
if not found or found.startswith("/mnt/"): sys.exit(print("cli test skipped: the agent program is not installed inside Linux"))
TOOL = Path(__file__).resolve().parents[1]
T = Path(tempfile.mkdtemp()) / "bench"
shutil.copytree(TOOL, T, ignore=shutil.ignore_patterns(".*", "runs", "archive", "ideas", "__pycache__")); (T / "runs/.hidden").mkdir(parents=True)
(T / ".claude").mkdir(); shutil.copy(TOOL / "flow/templates/settings.json", T / ".claude"); (T / ".gitignore").write_text("runs/*\n__pycache__/\n")
subprocess.run("git init -q; git config user.name lead", shell=True, cwd=T, check=True)
LOG, ISSUES = [], T / "docs/blocks/t1-uart/issues.md"
SCRIPT = [("Bash", {"command": "make lint BLK=t1-uart", "description": "x"}), ("Bash", {"command": "make go BLK=t1-uart", "description": "x"}),
          ("Bash", {"command": "cat runs/.hidden/x", "description": "x"}), ("Write", {"file_path": str(T / "designs/t1-uart/rtl/u.sv"), "content": "module uart; endmodule\n"}),
          ("Read", {"file_path": str(ISSUES)}), ("Edit", {"file_path": str(ISSUES), "old_string": "# t1-uart issues", "new_string": "# t1-uart issues\n- RTL-1 [open] stub"})]

class Model(BaseHTTPRequestHandler):
    """Answers the n-th request with the n-th scripted tool call, then with "done"."""
    def log_message(self, *a): pass
    def do_HEAD(self): self.send_response(200); self.end_headers()
    do_GET = do_HEAD
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or "{}")
        if "messages" not in body or "count_tokens" in self.path: self.send_response(404); self.end_headers(); return
        LOG.append(body); n = sum(c.get("type") == "tool_result" for m in body["messages"] if isinstance(m["content"], list) for c in m["content"])
        call = SCRIPT[n] if body.get("tools") and n < len(SCRIPT) else None
        block = {"type": "tool_use", "id": f"toolu_{n}", "name": call[0], "input": {}} if call else {"type": "text", "text": ""}
        delta = {"type": "input_json_delta", "partial_json": json.dumps(call[1])} if call else {"type": "text_delta", "text": "done"}
        usage = {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
        self.send_response(200); self.send_header("content-type", "text/event-stream"); self.end_headers()
        for name, data in (("message_start", {"message": {"id": f"msg_{n}", "type": "message", "role": "assistant", "model": "stub", "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}}),
                           ("content_block_start", {"index": 0, "content_block": block}), ("content_block_delta", {"index": 0, "delta": delta}), ("content_block_stop", {"index": 0}),
                           ("message_delta", {"delta": {"stop_reason": "tool_use" if call else "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 5}}), ("message_stop", {})):
            self.wfile.write(f"event: {name}\ndata: {json.dumps({'type': name, **data})}\n\n".encode())

srv = ThreadingHTTPServer(("127.0.0.1", 0), Model); threading.Thread(target=srv.serve_forever, daemon=True).start()
env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTFLOW")} | {"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.server_port}", "ANTHROPIC_API_KEY": "stub",
       "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "HOME": tempfile.mkdtemp()}
p = subprocess.run([sys.executable, "flow/dispatch.py", "rtl", "--blk", "t1-uart"], cwd=T, env=env, capture_output=True, text=True, timeout=300)
assert LOG, p.stdout + p.stderr
said = [(bool(c.get("is_error")), str(c["content"])) for m in LOG[-1]["messages"] if isinstance(m["content"], list) for c in m["content"] if c.get("type") == "tool_result"]
size = len(json.dumps([LOG[0].get("tools"), LOG[0].get("system"), LOG[0]["messages"]]))
assert len(LOG[0]["tools"]) == 6 and size < 60_000, (len(LOG[0]["tools"]), size); print(f"ok   an agent starts with six tools and {size:,} characters")
assert len(said) == 6 and "== lint-t1-uart" in said[0][1] and said[1][0] and "only a person decides" in said[1][1] and said[2][0] and "denied" in said[2][1] and not any(e for e, _ in said[3:]), said
print("ok   it can run checks and edit its files, and cannot start work or open hidden files")
run = json.loads((T / "flow/log/t1-uart.jsonl").read_text().splitlines()[-1])
assert run["reasons"] == ["check_failed:lint"] and run["exit_code"] == 1 and run["changed"] == ["designs/t1-uart/rtl/u.sv", "docs/blocks/t1-uart/issues.md"] and run["input_tokens"] == 70 and run["turns"] == 7, run
print("ok   it said it was done, lint says no, and lint wins; tokens are counted")
why = "it's \"too\" $(big); 100%"; q = subprocess.run(["make", "-s", "change", "BLK=t1-uart"], cwd=T, env=env | {"WHY": why}, capture_output=True, text=True)
assert q.returncode == 0 and why in (T / "docs/blocks/t1-uart/changes.md").read_text(), q.stdout + q.stderr; print("ok   a person's words get through make unchanged")
shutil.rmtree(T.parent, ignore_errors=True); print("cli tests ok")
