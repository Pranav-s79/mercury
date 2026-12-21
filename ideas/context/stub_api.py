"""Local stand-in for the model API: records request sizes and plays scripted tool calls. No model, no network.

Usage: stub_api.py [profile ...]   runs the real claude CLI against the stub once per profile.
"""
import json, os, subprocess, sys, threading, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG, SCRIPT = [], []

def sse(h, block, stop):
    usage = {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    ev = [("message_start", {"message": {"id": f"msg_{len(LOG)}", "type": "message", "role": "assistant", "model": "stub",
                                         "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}})]
    if block["type"] == "text":
        ev += [("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}),
               ("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": block["text"]}})]
    else:
        ev += [("content_block_start", {"index": 0, "content_block": {**block, "input": {}}}),
               ("content_block_delta", {"index": 0, "delta": {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}})]
    ev += [("content_block_stop", {"index": 0}),
           ("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 5}}),
           ("message_stop", {})]
    h.send_response(200); h.send_header("content-type", "text/event-stream"); h.end_headers()
    for name, data in ev:
        h.wfile.write(f"event: {name}\ndata: {json.dumps({'type': name, **data})}\n\n".encode())

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_HEAD(self): self.send_response(200); self.end_headers()
    do_GET = do_HEAD
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or "{}")
        if "messages" not in body or "count_tokens" in self.path:
            self.send_response(404); self.end_headers(); return
        LOG.append(body)
        # play the n-th scripted command, where n = tool results already in the conversation
        done = sum(c.get("type") == "tool_result" for m in body["messages"] if isinstance(m["content"], list) for c in m["content"])
        if body.get("tools") and done < len(SCRIPT):
            name, inp = SCRIPT[done]
            sse(self, {"type": "tool_use", "id": f"toolu_{done}", "name": name, "input": inp}, "tool_use")
        else:
            sse(self, {"type": "text", "text": "done"}, "end_turn")

def run(argv, prompt="hi", env=None, script=()):
    LOG.clear(); SCRIPT[:] = script
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    e = {**os.environ, "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.server_port}", "ANTHROPIC_API_KEY": "stub",
         "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "HOME": tempfile.mkdtemp(), **(env or {})}
    p = subprocess.run(argv, input=prompt, capture_output=True, text=True, cwd=ROOT, env=e, timeout=120)
    srv.shutdown()
    return p, list(LOG)

def sizes(body):
    n = lambda x: len(json.dumps(x))
    ttl = {c["cache_control"].get("ttl", "5m") for part in (body.get("system") or [], *[m["content"] for m in body["messages"]])
           if isinstance(part, list) for c in part if isinstance(c, dict) and c.get("cache_control")}
    return {"tools": len(body.get("tools", [])), "tool_chars": n(body.get("tools", [])), "system_chars": n(body.get("system", "")),
            "message_chars": n(body["messages"]), "total": n(body.get("tools", [])) + n(body.get("system", "")) + n(body["messages"]),
            "ttl": sorted(ttl)}

BASE = ["claude", "-p", "--model", "stub-model", "--output-format", "json", "--max-turns", "10", "--permission-mode", "acceptEdits"]
LEAN = ["--strict-mcp-config", "--disable-slash-commands", "--setting-sources", "project", "--tools", "Bash,Read,Edit,Write,Grep,Glob"]
ALLOW = ["--allowedTools", "Bash(make *)", "Bash(grep *)", "Bash(tail *)"]

def results(log):
    return [(c.get("is_error"), str(c["content"])[:110]) for m in log[-1]["messages"] if isinstance(m["content"], list)
            for c in m["content"] if c.get("type") == "tool_result"]

if __name__ == "__main__":
    for name, extra, env in [("today", [], {}), ("no skills", ["--disable-slash-commands"], {}), ("6 tools", LEAN[-2:], {}),
                             ("lean", LEAN, {}), ("lean+5m", LEAN, {"FORCE_PROMPT_CACHING_5M": "1"}),
                             ("lean+1h", LEAN, {"ENABLE_PROMPT_CACHING_1H": "1"}),
                             ("bare", ["--bare"], {})]:
        p, log = run(BASE + extra, env=env)
        print(f"{name:10} exit {p.returncode}", sizes(log[0]) if log else p.stdout[:300] + p.stderr[:300])
    probe = [("Bash", {"command": "make selftest", "description": "x"}), ("Bash", {"command": "tail -2 README.md", "description": "x"}),
             ("Read", {"file_path": str(ROOT / "runs/runs.jsonl")})]
    for name, extra in (("today", []), ("lean+allow", LEAN + ALLOW)):
        p, log = run(BASE + extra, script=probe)
        print(f"\n{name}: can the agent run its tools?"); [print("  error" if e else "  ok   ", t) for e, t in results(log)]
    p, log = run(BASE[:7] + ["2"] + BASE[8:] + LEAN + ALLOW, script=probe * 3)
    d = json.loads(p.stdout); print("\nmax-turns 2: exit", p.returncode, {k: d.get(k) for k in ("subtype", "is_error", "num_turns", "session_id")})
