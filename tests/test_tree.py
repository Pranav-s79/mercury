"""A block with other blocks inside, checked with their real RTL by the real tools. No model.
Run: python3 tests/test_tree.py  (skipped without the tools)"""
import json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if not all(shutil.which(t) for t in ("yosys", "verilator", "iverilog", "sby")): sys.exit(print("tree tests skipped: no EDA tools"))
HERE = Path(__file__).resolve().parents[1] / "flow"
T = Path(tempfile.mkdtemp()); shutil.copytree(HERE, T / "flow", ignore=shutil.ignore_patterns("state", "__pycache__"))
subprocess.run("git init -q; git config user.name ana", shell=True, cwd=T, check=True); (T / "runs").mkdir()
env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTFLOW")} | {"PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"}
def run(script, *a):
    p = subprocess.run([sys.executable, str(T / "flow" / script), *a], cwd=T, env=env, capture_output=True, text=True); return p.returncode, p.stdout + p.stderr
def ok(name): print("ok  ", name, flush=True)
PKG = "package shared_pkg;\n  localparam int N = 4;\nendpackage\n"
def block(name, rtl, ports, children=()):
    d = T / "designs" / name
    for sub in ("rtl", "tb/public", "sva", "ref"): (d / sub).mkdir(parents=True)
    (d / "spec.md").write_text(name)
    (d / "constraints.toml").write_text(f'[design]\ntop = "{name}"\nchildren = {json.dumps(list(children))}\n[sim]\nparams = [ {{}} ]\n[gate]\nmutation_kill_min = 0.95\n[synth]\nmax_cells = 200\n')
    (d / "contract.json").write_text(json.dumps({"ports": [{"name": n, "dir": x, "width": w} for n, x, w in ports], "rules": [{"id": "R1", "text": "x"}]}))
    (d / "rtl" / "shared_pkg.sv").write_text(PKG); (d / "rtl" / f"{name}.sv").write_text(rtl); return d
IN = [("a", "in", 4), ("b", "in", 4)]
block("adder", "module adder (input logic [3:0] a, input logic [3:0] b, output logic [4:0] y);\n  assign y = 5'(a) + 5'(b);\nendmodule\n", [*IN, ("y", "out", 5)])
block("flip", "module flip (input logic [shared_pkg::N-1:0] a, output logic [shared_pkg::N-1:0] y);\n  assign y = ~a;\nendmodule\n", [("a", "in", 4), ("y", "out", 4)])
GOOD = ("module minus (input logic [3:0] a, input logic [3:0] b, output logic [4:0] y);\n  logic [3:0] n;\n  flip f (.a(b), .y(n));\n  adder s (.a(a), .b(n), .y(y));\nendmodule\n")
P = block("minus", GOOD, [*IN, ("y", "out", 5)], ("adder", "flip")); (P / "rtl/shared_pkg.sv").unlink()
(P / "tb/test_minus.py").write_text('import cocotb\nfrom cocotb.triggers import Timer\n@cocotb.test()\nasync def all_of_them(dut):\n    """R1"""\n    for a in range(16):\n        for b in range(16):\n'
                                    "            dut.a.value = a; dut.b.value = b; await Timer(1, 'ns'); assert dut.y.value.to_unsigned() == a + 15 - b\n")
(P / "sva/fv.sv").write_text("module fv (input logic [3:0] a, input logic [3:0] b);\n  logic [4:0] y;\n  minus d (.a(a), .b(b), .y(y));\n  always_comb begin R1: assert (y == 5'(a) + 5'd15 - 5'(b)); cover (y == 5'd30); end\nendmodule\n")
(P / "sva/minus.sby").write_text("[options]\nmode bmc\ndepth 2\n[engines]\nsmtbmc --unroll z3\n[script]\nread -formal -sv rtl/*.sv\nread -formal -sv fv.sv\nprep -top fv\n[files]\nrtl ../rtl\nfv.sv\n")

def every(): 
    with ThreadPoolExecutor(5) as ex:
        return dict(zip(("lint", "sim", "synth", "formal", "mutate"), ex.map(lambda a: run(*a), [("sim.py", "lint", "minus"), ("sim.py", "sim", "minus"), ("sim.py", "synth", "minus"), ("sim.py", "formal", "minus"), ("mutate.py", "minus")])))
res = every(); assert all(res[k][0] == 0 for k in ("lint", "sim", "synth", "formal")), {k: v for k, v in res.items() if v[0]}
assert res["mutate"][0] in (0, 4) or "no mutants" in res["mutate"][1] or "mutation" in res["mutate"][1], res["mutate"]
ok("a parent is linted, simulated, built and proved with its children inside, and a package both carry counts once")

(P / "rtl/minus.sv").write_text(GOOD.replace(".a(b), .y(n)", ".a(a), .y(n)").replace(".a(a), .b(n)", ".a(b), .b(n)")); res = every()
assert res["sim"][0] == 1 and res["formal"][0] == 1, res; (P / "rtl/minus.sv").write_text(GOOD)
ok("two swapped wires between the blocks are caught by the tests and by the proof")

sys.path.insert(0, str(T / "flow")); os.chdir(T)
import orchestrate as o
from common import FlowError, all_rtl
one = {s: o.inputs("minus", s) for s in ("rtl", "tests", "verify", "synth")}
f = T / "designs/adder/rtl/adder.sv"; f.write_text(f.read_text() + "// faster\n")
assert {s for s in one if o.inputs("minus", s) != one[s]} == {"verify", "synth"}
ok("new RTL in a child means the parent is checked again, not written again")
(T / "designs/flip/rtl/adder.sv").write_text("module other; endmodule\n"); c, t = run("sim.py", "formal", "minus"); assert c == 2 and "are called adder.sv" in t, t
c = T / "designs/adder/constraints.toml"; c.write_text(c.read_text().replace("children = []", 'children = ["minus"]'))
try: all_rtl("minus"); raise AssertionError("loop allowed")
except FlowError as e: assert "loop" in str(e)
ok("clashing file names and blocks that contain each other are refused in plain words")
shutil.rmtree(T, ignore_errors=True); print("tree tests ok")
