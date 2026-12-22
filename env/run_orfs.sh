#!/usr/bin/env bash
# Run ORFS in Docker on one block.  usage: env/run_orfs.sh <blk> [seed] [pd-level 1|2]
#   PD-1: through placement, not gated.  PD-2: full flow, feeds G3.
# Mounts the project read-only, and the run folder. Merges the run's metrics into designs/<blk>/pd/metrics.json
# under its seed, with a fingerprint of what it was made from; everything else stays under runs/.
set -euo pipefail

ORFS_IMAGE=openroad/orfs:26Q4-828-gbf9f1d2b5@sha256:b63465c9acd8788a76018f786f98fe8c1d1c60ad4dc5d0d12f761b9bd10d0989
SEED_VAR=GPL_RANDOM_SEED   # global placement seed, documented in this image's scripts/variables.yaml

blk=${1:?usage: run_orfs.sh <blk> [seed] [pd-level]}
seed=${2:-1}
level=${3:-1}
tool=$(cd "$(dirname "$0")/.." && pwd)
bench=$PWD   # the project; make and digest.py run from its root
design=$bench/designs/$blk
pd=$design/pd
py=${VENV:-/opt/agentflow-venv}/bin/python3

[ -d "$design" ] || { echo "error: no designs/$blk"; exit 2; }
compgen -G "$design/rtl/*.sv" >/dev/null || compgen -G "$design/rtl/*.v" >/dev/null \
    || { echo "skipped: no RTL in designs/$blk/rtl"; exit 4; }
[[ $ORFS_IMAGE == *@sha256:* ]] || { echo "error: ORFS_IMAGE is not pinned by digest in env/run_orfs.sh"; exit 2; }
# Native docker (Docker Desktop WSL integration) if it works, else Docker Desktop's docker.exe through
# interop, which needs Windows paths for its mounts.
if docker info >/dev/null 2>&1; then
    dk=docker; host() { echo "$1"; }; user=(-u "$(id -u):$(id -g)")
elif command -v docker.exe >/dev/null && docker.exe info >/dev/null 2>&1; then
    dk=docker.exe; host() { wslpath -w "$1"; }; user=()
else
    echo "error: docker is not reachable; start Docker Desktop (and enable its WSL integration for this distro)"; exit 2
fi
# metadata-generate writes reports/.../metadata.json; plain `metadata` would force the full flow.
case $level in 1) target="place metadata-generate" ;; 2) target="finish metadata-generate" ;;
    *) echo "error: pd level must be 1 or 2"; exit 2 ;; esac

mkdir -p "$pd" "$bench/runs"
[ -f "$pd/config.mk" ] || cp "$tool/env/orfs/config.mk.tmpl" "$pd/config.mk"
# What a person signed (module, files, platform, clock) goes on make's command line, which beats anything in config.mk:
# the agent tunes the layout, not the target.
IFS=$'\t' read -r top period platform basis files < <("$py" - "$tool/flow" "$blk" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1])
import gate, sim
from common import ROOT, all_rtl, constraints
blk, cfg = sys.argv[2], constraints(sys.argv[2])["pd"]
print(sim.top_of(blk), cfg["clock_period_ns"], cfg.get("platform", "sky130hd"), gate.pd_basis(blk),
      " ".join(f"/bench/{f.relative_to(ROOT).as_posix()}" for f in all_rtl(blk)), sep="\t")
EOF
) || { echo "error: cannot read the block's top module, clock or RTL (above)"; exit 2; }

out=${AGENTFLOW_RUN_DIR:-$bench/runs/pd-$blk-$(date -u +%Y%m%dT%H%M%SZ)}/orfs-s$seed
mkdir -p "$out"
if [ -f "$pd/constraint.sdc" ]; then
    cp "$pd/constraint.sdc" "$out/constraint.sdc"
else
    grep -qw clk "$design/contract.json" || { echo "error: $blk has no port called clk. Describe its clock in designs/$blk/pd/constraint.sdc, starting from $tool/env/orfs/constraint.sdc.tmpl"; exit 2; }
    sed "s/__TOP__/$top/g; s/__PERIOD__/$period/g" "$tool/env/orfs/constraint.sdc.tmpl" > "$out/constraint.sdc"
fi
echo "orfs: $ORFS_IMAGE  block $blk  target $target  $SEED_VAR=$seed  via $dk"
$dk run --rm "${user[@]}" -v "$(host "$bench"):/bench:ro" -v "$(host "$out"):/work" "$ORFS_IMAGE" \
    bash -c 'cd /OpenROAD-flow-scripts/flow && exec make "$@"' make "DESIGN_CONFIG=/bench/designs/$blk/pd/config.mk" WORK_HOME=/work \
    "DESIGN_NAME=$top" "DESIGN_NICKNAME=$blk" "PLATFORM=$platform" "VERILOG_FILES=$files" SDC_FILE=/work/constraint.sdc "$SEED_VAR=$seed" $target || code=$?

meta=$(find "$out" -name 'metadata*.json' -print -quit)
[ -n "$meta" ] || { echo "error: ORFS produced no metadata json (exit ${code:-0}); see $out/logs"; exit 2; }
# One at a time: seeds may run side by side, and they share this file.
flock "$bench/runs/.pd.lock" "$py" - "$meta" "$pd/metrics.json" "$seed" "pd$level" "$design/constraints.toml" "$basis" "$bench" <<'EOF'
import json, os, sys, tomllib
meta, dest, seed, stage, cons, basis, bench = sys.argv[1:]
metrics = json.load(open(meta))
data = json.load(open(dest)) if os.path.isfile(dest) else {}
data[seed] = {"stage": stage, "of": basis, "source": os.path.relpath(meta, bench), "metrics": metrics}
json.dump(data, open(dest, "w"), indent=1, sort_keys=True)
keys = tomllib.load(open(cons, "rb"))["pd"].get("metric_keys", {})
for name, key in keys.items():
    print(f"metric_keys.{name}: {key} = {metrics.get(key, 'MISSING: fix metric_keys')}")
EOF
exit "${code:-0}"
