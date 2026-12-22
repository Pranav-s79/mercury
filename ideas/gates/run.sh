#!/usr/bin/env bash
# Runners and gates on a real two-file design with a package. Uses a temp copy; no T1 answer is involved.
# The RTL is copied from the read-only sibling project RV32i_cpu. Run in WSL: bash ideas/gates/run.sh
set -u
bench=$(cd "$(dirname "$0")/../.." && pwd); src=$bench/../RV32i_cpu/rtl; lab=$(mktemp -d)
cp -r "$bench"/{flow,designs,docs,memory,env,Makefile} "$lab"; cd "$lab"; mkdir -p runs designs/lsu/{rtl,tb/public,sva,ref,pd} docs/blocks/lsu; git init -q; git config user.name gate-test
cp "$src"/{load_store_unit,rv32i_pkg}.sv designs/lsu/rtl/; cp "$bench/ideas/gates/lsu_tests.py" designs/lsu/tb/test_lsu.py
python3 - <<'P'
import re
p = "designs/lsu/rtl/load_store_unit.sv"; s = open(p).read()
s = s.replace("module load_store_unit\n    import rv32i_pkg::*;\n(", "module load_store_unit (")   # Yosys 0.33 has no header import
open(p, "w").write(re.sub(r"\b(F3_\w+)", r"rv32i_pkg::\1", s))
P
printf '[design]\ntop = "load_store_unit"\n[sim]\nparams = [ {} ]\n[gate]\nmutation_kill_min = 0.95\n[synth]\nmax_cells = 1500\n' > designs/lsu/constraints.toml
echo '{"ports": [{"name": "see rtl", "dir": "in", "width": 1}]}' > designs/lsu/contract.json; echo "# lsu" > designs/lsu/spec.md
PY=/opt/agentflow-venv/bin/python3
$PY flow/orchestrate.py approve lsu --stage spec; $PY flow/lock.py sign lsu
for t in lint sim synth; do make -s $t BLK=lsu 2>/dev/null | grep -E '^==|%(Warn|Err)' & done; wait
for j in 1 4; do s=$(date +%s.%N); $PY flow/mutate.py lsu --jobs $j | tail -1; echo "  $j workers: $(echo "$(date +%s.%N) - $s" | bc | cut -c1-5) s, load $(cut -d' ' -f1 /proc/loadavg)"; done
make -s gate1 BLK=lsu 2>/dev/null | tail -2
rm -rf "$lab"
