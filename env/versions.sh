#!/usr/bin/env bash
# List every tool version and write env/versions.txt. Exit 1 if a required tool is missing.
set -uo pipefail
cd "$(dirname "$0")/.."
VENV=${VENV:-/opt/agentflow-venv}
missing=0
line() { printf '%-14s %s\n' "$1" "$2"; }
probe() {  # name, command...
    local name=$1; shift
    local out
    command -v "$1" >/dev/null || { line "$name" "MISSING"; missing=1; return; }
    out=$("$@" 2>&1 | head -1)  # some tools (iverilog -V) exit nonzero after printing the version
    line "$name" "${out:-MISSING}"
    [ -n "$out" ] || missing=1
}
{
    line generated "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    line distro "$(. /etc/os-release && echo "$PRETTY_NAME") on $(uname -r)"
    probe iverilog iverilog -V
    probe verilator verilator --version
    probe yosys yosys -V
    probe sby bash -c "echo \"$(command -v sby) (YosysHQ/sby commit 85dd50b92a3acf170954a06f20f49e2162ce5273, tag yosys-0.33)\""
    probe z3 z3 --version
    probe python "$VENV/bin/python3" --version
    probe cocotb "$VENV/bin/python3" -c "import cocotb; print('cocotb', cocotb.__version__)"
    probe make make --version
    probe g++ g++ --version
    probe git git --version
    line orfs-image "$(grep -E '^ORFS_IMAGE=' env/run_orfs.sh | cut -d= -f2-)"
    if command -v docker >/dev/null && docker info >/dev/null 2>&1; then
        probe docker docker version --format 'docker server {{.Server.Version}} (native)'
    elif command -v docker.exe >/dev/null && docker.exe info >/dev/null 2>&1; then
        probe docker docker.exe version --format 'docker server {{.Server.Version}} (Docker Desktop via docker.exe)'
    else
        line docker "NOT REACHABLE: start Docker Desktop (needed only for make pd)"
    fi
    probe node node --version
    for cli in claude codex opencode; do
        if command -v "$cli" >/dev/null; then probe "$cli" "$cli" --version; else line "$cli" "not on PATH"; fi
    done
} | tee env/versions.txt
exit $missing
