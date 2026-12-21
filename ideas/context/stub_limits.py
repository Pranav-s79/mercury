"""Do the pinned CLIs honour the compaction and tool-output limits? Local stubs only, no model."""
import json, subprocess, sys, tempfile, threading
from http.server import ThreadingHTTPServer
import stub_api as s

# 1) claude: the stub reports a growing context; count compaction requests (they carry a summary instruction)
real = s.sse
def grow(h, block, stop):
    size = 20_000 * len(s.LOG)
    class W:                                                    # patch the reported usage on the way out
        def write(self, b): h.wfile.write(b.replace(b'"cache_read_input_tokens": 0', b'"cache_read_input_tokens": %d' % size))
    class P:
        wfile = W()
        send_response, send_header, end_headers = h.send_response, h.send_header, h.end_headers
    real(P, block, stop)
s.sse = grow
probe = [("Bash", {"command": f"tail -{i+1} README.md", "description": "x"}) for i in range(12)]
for env in ({}, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "150000"}, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "120000"}):
    p, log = s.run(s.BASE[:7] + ["40"] + s.BASE[8:] + s.LEAN + s.ALLOW, env=env, script=probe)
    hit = [i for i, b in enumerate(log, 1) if "summary" in json.dumps(b["messages"][-1]).lower()]
    print("claude compaction", env or "default", "calls", len(log), "first summary request at reported tokens",
          20_000 * (hit[0] - 1) if hit else None)
s.sse = real
for env in ({}, {"BASH_MAX_OUTPUT_LENGTH": "12000"}):
    p, log = s.run(s.BASE + s.LEAN + s.ALLOW, env=env, script=[("Bash", {"command": "grep -r e flow spec README.md", "description": "x"})])
    out = [len(str(c["content"])) for m in log[-1]["messages"] if isinstance(m["content"], list) for c in m["content"] if c.get("type") == "tool_result"]
    print("claude bash output chars", env or "default", out)

# 2) codex: capture the first request
seen = []
class C(s.H):
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("content-length", 0)))
        try: seen.append(json.loads(raw))
        except ValueError: seen.append({"raw": len(raw)})
        self.send_response(400); self.end_headers()
srv = ThreadingHTTPServer(("127.0.0.1", 0), C); threading.Thread(target=srv.serve_forever, daemon=True).start()
prov = ["-c", f'model_providers.stub={{name="stub",base_url="http://127.0.0.1:{srv.server_port}/v1",wire_api="responses"}}', "-c", 'model_provider="stub"']
for name, extra in [("today", []), ("limits", ["--strict-config", "-c", "model_auto_compact_token_limit=150000", "-c", "tool_output_token_limit=4000"]),
                    ("bogus key", ["--strict-config", "-c", "no_such_key=1"]),
                    ("lean", ["--ignore-user-config", "-c", 'web_search="disabled"', "--disable", "multi_agent", "--disable", "apps", "--disable", "plugins"])]:
    seen.clear()
    p = subprocess.run(["codex", "exec", "--json", "-s", "workspace-write", *prov, *extra, "-"], input="hi", capture_output=True,
                       text=True, cwd=s.ROOT, env={**s.os.environ, "CODEX_HOME": tempfile.mkdtemp()}, timeout=90)
    n = lambda x: len(json.dumps(x))
    b = next((x for x in seen if "input" in x), None)
    print("codex", name, {"tools": [t.get("name", t.get("type")) for t in b.get("tools", [])], "tool_chars": n(b.get("tools", [])),
          "instr": n(b.get("instructions", "")), "input": n(b["input"])} if b else (p.returncode, (p.stderr or p.stdout)[-250:]))
