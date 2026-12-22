"""A block's whole life with real commands, processes and EDA tools; only the agent is a script. Stops it, kills it, changes the
spec halfway, and signs off. Run: python3 tests/test_life.py  (about half a minute; skipped without the tools)"""
import json, os, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

import atexit
if not all(shutil.which(t) for t in ("yosys", "verilator", "iverilog")): sys.exit(print("life tests skipped: no EDA tools"))
HERE = Path(__file__).resolve().parents[1]
base = Path(tempfile.mkdtemp()); tool, proj = base / "tool", base / "chip"
shutil.copytree(HERE / "flow", tool / "flow", ignore=shutil.ignore_patterns("__pycache__", "state")); shutil.copytree(HERE / "memory", tool / "memory", ignore=shutil.ignore_patterns("*.jsonl")); shutil.copy(HERE / "AGENTS.md", tool)
env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTFLOW") and k != "WORKER"} | {"HOME": str(base / "home"), "BASE": str(base), "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"}
atexit.register(lambda: subprocess.run(["pkill", "-KILL", "-f", f"{base}/"]))  # whatever a failed test left running
def cmd(script, *a): return [sys.executable, str(tool / "flow" / script), *a]
def run(script, *a):
    p = subprocess.run(cmd(script, *a), cwd=proj, env=env, capture_output=True, text=True, timeout=120); return p.returncode, p.stdout + p.stderr
def o(*a, code=0): c, t = run("orchestrate.py", *a); assert c == code, (a, c, t); return t
def ok(name): print("ok  ", name, flush=True)

(base / "agent.py").write_text(r'''
import json, os, subprocess, sys, time
from pathlib import Path
role, base, d, led = os.environ["AGENTFLOW_ROLE"], Path(os.environ["BASE"]), Path("designs/cnt"), Path("docs/blocks/cnt")
def add(name, kind, text):
    p = led / name; t = p.read_text(); p.write_text(t.rstrip("\n") + f"\n- {kind}-{t.count('- ' + kind + '-') + 1} (2026-01-01): {text}\n")
slow = base / "slow"
if slow.is_file() and slow.read_text() == role:
    (d / ("rtl/half.sv" if role == "rtl" else "tb/test_half.py")).write_text("// half\n")
    subprocess.Popen(["sh", "-c", f"sleep 6; touch {base}/late"])  # a helper that would write after the end
    (base / "ready").touch(); time.sleep(600)
down = "down" in (d / "spec.md").read_text()
bug = (base / "bug").read_text() if (base / "bug").is_file() else ""
if role == "spec":
    c = {"block": "cnt", "parameters": {"W": {"default": 4}}, "ports": [{"name": n, "dir": "in", "width": 1} for n in ("clk", "rst_n", "en") + (("down",) if down else ())]
         + [{"name": "q", "dir": "out", "width": "W"}], "rules": [{"id": "R1", "text": "reset gives 0"}, {"id": "R2", "text": "en counts up, wrapping"}]
         + ([{"id": "R3", "text": "down counts down"}] if down else [])}
    (d / "contract.json").write_text(json.dumps(c)); (d / "ref/model.py").write_text('"""none"""\n'); add("issues.md", "SPEC [open]"[:4], "x") if 0 else None
    add("decisions.md", "DEC", "contract written")
if role == "arch": (Path("docs/adr/0001-cnt-shape.md")).write_text("# one register\n"); add("decisions.md", "DEC", "one register")
if role == "rtl":
    (d / "rtl/half.sv").unlink(missing_ok=True)
    w = "W" if bug == "width" else "W-1"
    (d / "rtl/cnt.sv").write_text(f"module cnt #(parameter int W = 4) (input logic clk, input logic rst_n, input logic en, {'input logic down, ' if down else ''}output logic [{w}:0] q);\n"
        "  always_ff @(posedge clk or negedge rst_n)\n    if (!rst_n) q <= '0;\n    else if (en) q <= " + ("down ? q - 1 : q + 1" if down else "q + 1") + ";\nendmodule\n")
    add("decisions.md", "DEC", "rtl written")
    m = Path("memory/rtl.md"); m.write_text(m.read_text() + "- Counters need\n  a reset.\n- The moon is cheese.\n")
if role == "verif":
    (d / "tb/test_half.py").unlink(missing_ok=True)
    (d / "tb/test_cnt.py").write_text('import os, cocotb\nfrom cocotb.clock import Clock\nfrom cocotb.triggers import FallingEdge, Timer\nW = int(os.environ["W"])\n'
        '@cocotb.test()\nasync def counts(dut):\n    """R1, R2' + (", R3" if down and bug != "untested" else "") + '"""\n    Clock(dut.clk, 10, "ns").start(); dut.en.value = 0' + ("; dut.down.value = 0" if down else "") + '\n'
        '    dut.rst_n.value = 0; await Timer(12, "ns"); assert dut.q.value.to_unsigned() == 0\n    await FallingEdge(dut.clk); dut.rst_n.value = 1; dut.en.value = 1; n = 0\n'
        '    for i in range(2 ** W + 3):\n        await FallingEdge(dut.clk); n = (n + 1) % 2 ** W; assert dut.q.value.to_unsigned() == n\n'
        + ('    dut.down.value = 1\n    for i in range(2 ** W + 3):\n        await FallingEdge(dut.clk); n = (n - 1) % 2 ** W; assert dut.q.value.to_unsigned() == n\n' if down else "")
        + '    dut.en.value = 0; await FallingEdge(dut.clk); assert dut.q.value.to_unsigned() == n\n')
    p = led / "issues.md"; p.write_text(p.read_text().rstrip("\n") + f"\n- VERIF-{p.read_text().count('- VERIF') + 1} [fixed] (2026-01-01): tests written\n")
''')
proj.mkdir(); assert run("init.py", "project")[0] == 0; subprocess.run("git init -q; git config user.name ana", shell=True, cwd=proj, check=True)
(base / "home/.config/agentflow").mkdir(parents=True)
(base / "home/.config/agentflow/tiers.toml").write_text(f'[tiers]\nhigh=["w"]\nmedium=["w"]\nlow=["w"]\n[backends.w]\nfamily="f"\ncli="{sys.executable}"\ncmd=["{sys.executable}","{base}/agent.py"]\n')
(proj / "s.md").write_text("count up\n"); assert run("init.py", "new", "cnt", "s.md")[0] == 0
D = proj / "designs/cnt"; (D / "flow.toml").write_text('ask = ["arch", "verify"]\nskip = ["pd", "docs"]\n')
f = D / "constraints.toml"; f.write_text(f.read_text().replace("params = [ {} ]", "params = [ {W = 3}, {W = 5} ]"))
prompt = lambda: (proj / "runs" / last()["run_id"] / "prompt.md").read_text()  # by the log, as the clock can jump
alive = lambda: subprocess.run(["pgrep", "-f", str(base / "agent.py")], capture_output=True, text=True).stdout.split()
def until(what, limit=15):
    end = time.monotonic() + limit
    while not what():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.1)
def start(role):
    """make go in the background, up to the moment the agent for `role` is halfway."""
    (base / "ready").unlink(missing_ok=True); (base / "slow").write_text(role)
    p = subprocess.Popen(cmd("orchestrate.py", "go", "cnt"), cwd=proj, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))  # as a shell starts anything with &
    until((base / "ready").is_file); (base / "slow").unlink(); return p
last = lambda: [json.loads(x) for x in (proj / "flow/log/cnt.jsonl").read_text().splitlines()][-1]

t = o("go", "cnt"); assert "sign the contract" in t
c, t = run("report.py", "review", "cnt"); assert "R2  en counts up" in t and "starter value" in t and "most cells" in t and "make approve BLK=cnt STAGE=sign" in t
o("approve", "cnt"); o("go", "cnt"); assert "# one register" in run("report.py", "review", "cnt")[1]; o("approve", "cnt")
ok("contract and architecture, each reviewed on one page")

p = start("rtl"); assert "an agent is working: rtl on cnt" in o("next") and "stop" in o("approve", "cnt", code=2); assert "stopped" in o("stop", "--now"); assert p.wait(5) == 0
assert not alive() and (D / "rtl/half.sv").is_file() and last()["reasons"] == ["stopped"] and "carries on" in o("next") and "nothing is running" in o("stop")
ok("stop at once: agent gone, half-done work kept, next says so")
for how in ("ctrl-c", "closed terminal", "make go killed outright"):
    p = start("rtl"); p.send_signal({"ctrl-c": signal.SIGINT, "closed terminal": signal.SIGHUP}.get(how, signal.SIGKILL)); p.wait(25)
    until(lambda: not alive()); until(lambda: not (proj / "runs/.active.json").exists()); assert last()["reasons"] == ["stopped"], how
ok("Ctrl-C, a closed terminal and a killed command leave no agent behind")

p = start("rtl"); t = o("change", "cnt", "--why", "it must also count down when input down is 1"); assert "CHG-1 recorded against revision 1" in t and p.wait(5) == 0 and not alive()
t = o("go", "cnt"); assert "running spec" in t; assert "+- CHG-1" in prompt() and "since revision 1 was signed" in prompt(), (t, last(), prompt()[-3000:])
c, t = run("report.py", "review", "cnt"); assert '+   "name": "down"' in t and "CHG-1 [open]" in t and "count down when" in t
with (proj / "docs/blocks/cnt/issues.md").open("a") as f: f.write("- SPEC-7 [fixed] (2026-01-01): wraps at the top\n")
assert "wraps at the top" in run("report.py", "review", "cnt")[1]  # marked as settled by the agent itself, and shown all the same
o("approve", "cnt"); assert "running arch" in o("go", "cnt"); assert "revision 1 to 2" in prompt() and "R3" in prompt(); o("approve", "cnt")
ok("the spec changes in the middle of a job: stopped, contract updated, and later jobs are shown the difference")

(base / "bug").write_text("width"); t = o("go", "cnt", code=1); assert "contract says output of 3 bits, RTL has output of 4 bits" in t and "rtl is stuck" in t
(base / "bug").unlink(); o("retry", "cnt")
ok("RTL whose ports differ from the contract never gets past lint")
p = start("verif"); disp = subprocess.run(["pgrep", "-f", f"{base}/.*dispatch.py verif"], capture_output=True, text=True).stdout.split()
assert not (D / "rtl/cnt.sv").exists(); [os.kill(int(x), signal.SIGKILL) for x in (p.pid, *disp)]; p.wait(); assert alive() and not (D / "rtl/cnt.sv").exists()
(D / "constraints.toml").write_text((D / "constraints.toml").read_text() + "\n"); (D / "constraints.toml").write_text((D / "constraints.toml").read_text()[:-1])
t = o("next"); assert "was cut off" in t and not alive() and (D / "rtl/cnt.sv").is_file() and (D / "tb/test_half.py").is_file(), t
ok("power cut while the RTL was hidden: the next command brings it back and ends the orphan")

(base / "bug").write_text("untested"); t = o("go", "cnt", "--once"); assert "stopped partway" in prompt(); t = o("go", "cnt", "--once"); assert "no test or assertion names R3" in t and "rtl" not in [l.split()[1] for l in t.splitlines() if l.startswith("role ")]
(base / "bug").unlink(); t = o("go", "cnt"); assert "trace: 3 of 3 rules have a test" in t or "pass (" in t or "inconclusive" in t, t
ok("a requirement without a test goes back to the test writer")
c, t = run("report.py", "review", "cnt"); assert "| R3 | down counts down | counts |" in t and "planted bugs caught" in t and 'WHY="why the skipped' in t, t
assert "say why" in o("approve", "cnt", code=2); o("approve", "cnt", "--why", "formal not needed for a counter")
c, t = run("report.py", "report", "cnt"); assert c == 1 and "NOT READY" in t and "synth" in t
o("go", "cnt"); c, t = run("report.py", "report", "cnt"); page = (proj / "docs/signoff/cnt.md").read_text()
assert c == 0 and "READY, without pd, docs" in t and "Revision 2, signed by ana" in page and "formal not needed for a counter" in page and "cells at W5" in page and "the reading that was signed:\n- SPEC-7" in page, page
ok("sign-off page: not ready until every stage is done, then with every requirement, check and approval")

t = run("lessons.py")[1]; ids = {("reset" in b): a.split()[0] for a, b in zip(t.splitlines()[::2], t.splitlines()[1::2])}; assert len(ids) == 2, t
assert "Counters" not in (proj / "memory/rtl.md").read_text() and "to keep or drop, learned on cnt: make lessons" in o("next")
assert run("lessons.py", "--keep", ids[True], "--drop", ids[False])[0] == 0 and "Counters" in run("lessons.py")[1] and "moon" not in run("lessons.py")[1]
o("reject", "cnt", "--stage", "rtl", "--why", "again"); o("go", "cnt", "--once"); assert "Counters need a reset" in prompt() and "moon" not in prompt() and "no lessons waiting" in run("lessons.py")[1]
assert run("lessons.py", "--keep", "Lxxxx")[0] == 2 and run("lessons.py", "--drop", ids[True])[0] == 0 and "Counters" not in run("lessons.py")[1]
ok("lessons reach a prompt only after a person keeps them, and a refused one is not offered again")
time.sleep(1); assert not (base / "late").exists(); ok("nothing an agent started wrote anything after its end")
shutil.rmtree(base, ignore_errors=True); print("life tests ok")
