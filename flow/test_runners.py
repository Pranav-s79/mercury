"""Run: python3 flow/test_runners.py   (no EDA tools needed)"""
import tempfile
from pathlib import Path

import gate
from common import FAIL, PASS, SKIPPED, rtl_files
from mutate import mutants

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
print("runner tests ok")
