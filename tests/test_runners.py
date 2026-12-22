"""Run: python3 tests/test_runners.py   (the last check needs sby, and is skipped without it)"""
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "flow"))
import gate  # noqa: E402
import mutate  # noqa: E402
from common import FAIL, PASS, ROOT, SKIPPED, combine, rtl_files  # noqa: E402
from digest import ERROR_RE, MAX_LINES, digest  # noqa: E402
from mutate import mutants  # noqa: E402

# how a gate adds up its checks
assert combine([0, 0]) == 0 and combine([0, 1, 2]) == 1 and combine([4, 4]) == 4
assert combine([0, 4]) == 3 and combine([0, 3]) == 3 and combine([0, 2]) == 2 and combine([]) == 4
# a digest stays short, shows the first error of a failure, and claims none on a pass
lines = [f"line {i}" for i in range(500)] + ["%Error: x"] + [f"after {i}" for i in range(500)]
bad, good = (digest("t", code, lines, ROOT / "runs" / "x" / "full.log") for code in (1, 0))
assert len(bad) <= MAX_LINES and any("%Error" in x for x in bad) and len(good) <= 9 and not any("%Error" in x for x in good)
assert ERROR_RE.search("a.sv:3: error: x") and ERROR_RE.search("ERROR: y") and not ERROR_RE.search("the error flag stays high")

d = Path(tempfile.mkdtemp())
(d / "alu.sv").write_text("module alu(input logic [1:0] a, output logic y);\n  assign y = (a == p::USED) && (a << 1 != 2'b10); // a == b\nendmodule\n")
(d / "zpkg.sv").write_text("  package p;\n  localparam logic [1:0] USED = 2'd1;\n  localparam logic [1:0] SPARE = 2'd2;\nendpackage\n")
files = rtl_files(d)
assert [f.name for f in files] == ["zpkg.sv", "alu.sv"]                         # packages compile first
found = {(m["file"], m["find"], m["replace"]) for m in mutants(files)}
assert found == {("zpkg.sv", "2'd1", "2'd2"), ("alu.sv", "==", "!="), ("alu.sv", "&&", "||"), ("alu.sv", "<<", ">>"),
                 ("alu.sv", "!=", "=="), ("alu.sv", "2'b10", "2'b11")}, found    # SPARE and the comment are left alone

calls = []
gate.CHECKS["G1"] = [("lint", lambda b: FAIL), ("sim", lambda b: PASS), ("mutation", lambda b: calls.append(b) or PASS)]
gate.append_jsonl = lambda path, rec: calls.append(rec["checks"])
gate.sys.argv = ["gate.py", "G1", "t1-uart"]
assert gate.main() == FAIL and calls == [{"lint": FAIL, "sim": PASS, "mutation": SKIPPED}]  # no mutation run on failing RTL
# a stand-in sby: what counts is the whole run, not the tasks that happened to finish
import os, sim  # noqa: E401
fake, blk = d / "bin", d / "blk"
for sub in (fake, blk / "sva", blk / "rtl", d / "o"): sub.mkdir(parents=True)
(blk / "sva/t.sby").write_text("[options]\nmode bmc\n"); (blk / "rtl/t.v").write_text("module t; endmodule")
sim.block_dir, sim.rtl_dir, sim.all_rtl, old_path = (lambda b: blk), (lambda b: blk / "rtl"), (lambda b: [blk / "rtl/t.v"]), os.environ["PATH"]
def formal(script: str) -> int:
    out = Path(tempfile.mkdtemp()); (fake / "sby").write_text(f"#!/bin/sh\np=$3\nt() {{ mkdir ${{p}}_$1; [ -z $2 ] || echo $2 > ${{p}}_$1/status; }}\n{script}\n"); (fake / "sby").chmod(0o755)
    sim.run_dir = lambda name: out
    return sim.formal("x")
os.environ["PATH"] = f"{fake}:{old_path}"
assert formal("t a PASS; t b PASS") == PASS
assert formal("t a PASS; t b") == 2                       # one task never got a result
assert formal("t a PASS; kill -9 $$") == 2                # killed before the next task even started
assert formal("t a PASS; t b FAIL; exit 2") == FAIL and formal("t a PASS; t b ERROR; exit 16") == FAIL and formal("exit 1") == 2
os.environ["PATH"] = old_path
if shutil.which("sby"):  # the reset value of q is never seen, because v masks it; dropping the ~ is seen
    src = ("module t(input clk, input rst_n, input d, output y); reg q, v; assign y = v & ~q;\n"
           "always @(posedge clk or negedge rst_n) if (!rst_n) begin q <= 1'b0; v <= 1'b0; end else begin q <= d; v <= 1'b1; end\nendmodule\n")
    mutate.top_of, mutate.param_sets, same = lambda b: "t", lambda b: [{}], {}
    for name, a, b in (("gold", "", ""), ("reset", "q <= 1'b0; v", "q <= 1'b1; v"), ("invert", "~q", "q"), ("broken", "endmodule", "")):
        (d / name).mkdir(); (d / name / "t.v").write_text(src.replace(a, b) if a else src)
        same[name] = mutate.equivalent("x", [d / "gold/t.v"], [d / name / "t.v"], d / name)
    assert same == {"gold": True, "reset": True, "invert": False, "broken": False}, same
print("runner tests ok")
