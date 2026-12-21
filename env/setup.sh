#!/usr/bin/env bash
# Install the pinned agentflow toolchain on Ubuntu 24.04 (WSL2 or the Dockerfile). Run as root.
set -euo pipefail

SBY_COMMIT=85dd50b92a3acf170954a06f20f49e2162ce5273   # YosysHQ/sby tag yosys-0.33, matches noble yosys 0.33
COCOTB_VERSION=2.1.0
VENV=/opt/agentflow-venv

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    iverilog=12.0-2build2 verilator=5.020-1 yosys=0.33-5build2 z3=4.8.12-3.1build1 \
    python3 python3-venv python3-pip make g++ git ca-certificates curl

rm -rf /tmp/sby && git init -q /tmp/sby
git -C /tmp/sby fetch -q --depth 1 https://github.com/YosysHQ/sby "$SBY_COMMIT"
git -C /tmp/sby checkout -q FETCH_HEAD
make -C /tmp/sby install PREFIX=/usr/local
rm -rf /tmp/sby

python3 -m venv "$VENV"
"$VENV/bin/pip" install --no-cache-dir "cocotb==$COCOTB_VERSION"
echo "agentflow toolchain installed; Makefile uses $VENV"
