"""One run of one role: who may write what, which worker gets the job, and one at a time. Fake workers in a throwaway copy; no model.
Run: python3 tests/test_dispatch.py"""
import json, shutil, subprocess, sys, tempfile, time
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "flow"))
import dispatch as d
from common import ERROR, FAIL, INCONCLUSIVE, PASS, append_jsonl
def ok(name): print("ok  ", name)

# ---- when a job moves up to a stronger worker
small, big, unknown = {"cli": "x", "family": "a", "context": 32_000}, {"cli": "x", "family": "b", "context": 200_000}, {"cli": "x", "family": "c"}
full, done, bad = ("rtl", "uart", 3), ("rtl", "uart", 0), ("rtl", "uart", 1)
def setup(low, medium, high, log=()):
    b = {f"{tier}-{i}": w for tier, ws in (("low", low), ("medium", medium), ("high", high)) for i, w in enumerate(ws)}
    d.load_tiers = lambda: {"backends": b, "tiers": {t: [n for n in b if n.startswith(t)] for t in ("low", "medium", "high")}}
    d.run_log = lambda: [{"role": r, "block": k, "exit_code": c} for r, k, c in log]
real = d.usable; d.usable = lambda name, w: "missing" if w.get("off") else None
for name, workers, need, want in (
        ("small job stays put",                 ([small], [big], [big]), 5_000, "low"),
        ("exactly half full still fits",        ([small], [big], [big]), 16_000, "low"),
        ("one token over half moves up",        ([small], [big], [big]), 16_001, "medium"),
        ("skips a tier that is also too small", ([small], [small], [big]), 50_000, "high"),
        ("a second, bigger worker in the tier", ([small, big], [big], [big]), 50_000, "low"),
        ("bigger worker is not installed",      ([small, {**big, "off": 1}], [big], [big]), 50_000, "medium"),
        ("unknown size is trusted",             ([unknown], [big], [big]), 500_000, "low"),
        ("empty tier",                          ([], [big], [big]), 10, "medium"),
        ("filled up once",                      ([big], [big], [big], [full]), 10, "medium"),
        ("filled up twice",                     ([big], [big], [big], [full, full]), 10, "high"),
        ("many times: stops at the top",        ([big], [big], [big], [full] * 9), 10, "high"),
        ("finished since: back to normal",      ([big], [big], [big], [full, full, done]), 10, "low"),
        ("a failed run is not a full one",      ([big], [big], [big], [full, bad]), 10, "low"),
        ("another block filled up",             ([big], [big], [big], [("rtl", "fifo", 3)]), 10, "low"),
        ("another role filled up",              ([big], [big], [big], [("verif", "uart", 3)]), 10, "low")):
    setup(*workers); got = d.route("rtl", "uart", "low", need); assert got == want, (name, got)
setup([small], [small], [small])
try: d.resolve("rtl", {}, "uart", d.route("rtl", "uart", "low", 50_000), None, 50_000); raise AssertionError("ran anyway")
except d.FlowError: pass
d.usable = real; ok("a job moves up when it is too big or keeps filling its worker, and stops when nothing can hold it")

# ---- real runs with fake workers
T = Path(tempfile.mkdtemp()) / "bench"
shutil.copytree(TOOL, T, ignore=shutil.ignore_patterns(".*", "runs", "archive", "ideas", "__pycache__")); (T / "runs").mkdir(); (T / ".gitignore").write_text("runs/*\n__pycache__/\n")
subprocess.run(["git", "init", "-q"], cwd=T, check=True)
py, log, blk = sys.executable, T / "flow/log/t1-uart.jsonl", "t1-uart"
writer = ("import pathlib as p; p.Path('designs/t1-uart/rtl/fake.sv').write_text('module fake; endmodule');"  # no backslashes: it goes through TOML
          "p.Path('AGENTS.md').write_text('tampered'); p.Path('stray.txt').write_text('x');"
          "p.Path('docs/blocks/t1-uart/issues.md').open('a').write('- RTL-1 [open] (2026-12-21): see DEC-9')")
(T / "flow/tiers.toml").write_text(f"""
[tiers]
high = ["fake-a", "fake-b"]
medium = ["fake-a"]
only_a = ["fake-a"]
[backends.fake-a]
family = "fam-a"
cli = "{py}"
cmd = ["{py}", "-c", "{writer}"]
[backends.fake-b]
family = "fam-b"
cli = "{py}"
cmd = ["{py}", "-c", "print('{{}}')"]
""")
argv = lambda *a: [py, str(T / "flow/dispatch.py"), *a]
run = lambda *a: subprocess.run(argv(*a), cwd=T, capture_output=True, text=True)
res = run("rtl", "--blk", blk); last = json.loads(log.read_text().splitlines()[-1]); kept = T / "runs" / last["run_id"] / "reverted"
assert res.returncode == FAIL and set(last["bounds_violations"]) == {"AGENTS.md", "stray.txt"}, res.stdout + res.stderr
assert "ledger_malformed" in last["reasons"] and "DEC-9, which does not exist" in res.stdout, res.stdout
assert (T / "AGENTS.md").read_text() != "tampered" and not (T / "stray.txt").exists() and (T / "designs/t1-uart/rtl/fake.sv").exists()
assert (kept / "stray.txt").exists() and (kept / "AGENTS.md").read_text() == "tampered"
ok("a write outside the role's area is undone, with a copy kept, and the run fails; so does a reference to nothing")
append_jsonl(log, {"run_id": "fake", "role": "rtl", "block": blk, "family": "fam-a", "exit_code": FAIL, "changed": ["designs/t1-uart/rtl/fake.sv"]})
res = run("verif", "--blk", blk, "--dry-run"); assert res.returncode == PASS and "backend fake-b" in res.stdout and "family fam-b" in res.stdout, res.stdout
res = run("verif", "--blk", blk, "--dry-run", "--tier", "only_a"); assert res.returncode == ERROR and "must differ from family fam-a" in res.stdout, res.stdout
ok("the test writer comes from another family than whoever last changed the RTL, even in a failed run")
gate = lambda rtl, check: append_jsonl(T / "runs/gates.jsonl", {"block": blk, "gate": "G1", "rtl": rtl, "run_id": "fake", "exit_code": FAIL, "checks": {check: FAIL}})
gate("v1", "sim"), gate("v1", "sim"), gate("v2", "mutation"); assert "tier medium" in run("rtl", "--blk", blk, "--dry-run").stdout
gate("v3", "lint"); assert "tier high" in run("rtl", "--blk", blk, "--dry-run").stdout
ok("two different RTL versions that fail the gate bring in the stronger tier; repeats and weak tests do not")
tiers = T / "flow/tiers.toml"; tiers.write_text(tiers.read_text().replace(writer, "import subprocess as s; s.run(['sh', '-c', 'sleep 3; touch late.txt'])"))
first = subprocess.Popen(argv("rtl", "--blk", blk, "--tier", "medium", "--timeout", "2"), cwd=T, stdout=subprocess.PIPE, text=True)
time.sleep(1); res = run("rtl", "--blk", blk); assert res.returncode == ERROR and "in progress" in res.stdout, res.stdout
first.communicate(); time.sleep(2.5); assert first.returncode == INCONCLUSIVE and not (T / "late.txt").exists(), first.returncode
ok("one run at a time, and a timeout ends everything the worker started")
shutil.rmtree(T.parent, ignore_errors=True); print("dispatch tests ok")
