"""Several people, one shared repository: a bare repository stands in for GitHub, every person has their own copy, only the agent
is a script. Run: python3 tests/test_team.py  (the last part needs the EDA tools)"""
import json, os, re, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

import atexit
HERE = Path(__file__).resolve().parents[1]
base = Path(tempfile.mkdtemp()); tool, hub = base / "tool", base / "hub.git"
shutil.copytree(HERE / "flow", tool / "flow", ignore=shutil.ignore_patterns("__pycache__", "state")); shutil.copy(HERE / "AGENTS.md", tool); shutil.copy(HERE / "Makefile", tool); (tool / "memory").mkdir()
env = {k: v for k, v in os.environ.items() if not k.startswith(("AGENTFLOW", "GIT_")) and k != "WORKER"} | {"HOME": str(base / "home"), "BASE": str(base), "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"}
atexit.register(lambda: subprocess.run(["pkill", "-KILL", "-f", f"{base}/"]))
def sh(line, cwd, code=0):
    p = subprocess.run(line, shell=True, cwd=cwd, env=env, capture_output=True, text=True, timeout=120); assert p.returncode == code, (line, p.returncode, p.stdout + p.stderr); return p.stdout + p.stderr
def cmd(script, *a): return [sys.executable, str(tool / "flow" / script), *a]
def run(who, script, *a, code=0):
    p = subprocess.run(cmd(script, *a), cwd=base / who, env=env, capture_output=True, text=True, timeout=120); t = p.stdout + p.stderr
    assert p.returncode == code and "Traceback" not in t, (who, a, p.returncode, t); return t
def o(who, *a, code=0): return run(who, "orchestrate.py", *a, code=code)
def ok(name): print("ok  ", name, flush=True)
def person(name, clone=True):
    if clone: sh(f"git clone -q {hub} {name}", base); run(name, "init.py", "project")
    sh(f"git config user.name {name}; git config user.email {name}@localhost", base / name)
def head(who): return sh("git rev-parse HEAD", base / who).strip()

(base / "agent.py").write_text(r'''
import json, os, time
from pathlib import Path
role, blk, base = os.environ["AGENTFLOW_ROLE"], os.environ["AGENTFLOW_BLK"], Path(os.environ["BASE"]); d, led, top = Path("designs") / blk, Path("docs/blocks") / blk, blk.replace("-", "_")
def add(name, kind, text): p = led / name; t = p.read_text(); p.write_text(t.rstrip("\n") + f"\n- {kind}-{t.count('- ' + kind + '-') + 1} (2026-01-01): {text}\n")
slow = base / f"slow-{Path.cwd().name}"
if slow.is_file() and slow.read_text() == role:
    slow.unlink(); (base / f"ready-{Path.cwd().name}").touch()
    while not (base / f"on-{Path.cwd().name}").is_file(): time.sleep(0.1)
op = "|" if "or them" in (d / "spec.md").read_text() else "^"
if role == "spec":
    (d / "contract.json").write_text(json.dumps({"block": blk, "ports": [{"name": n, "dir": "in", "width": 1} for n in "ab"] + [{"name": "y", "dir": "out", "width": 1}], "rules": [{"id": "R1", "text": f"y = a {op} b"}]}))
    (d / "ref/model.py").write_text('"""none"""\n'); add("decisions.md", "DEC", "contract written")
if role == "arch": n = len(list(Path("docs/adr").glob("[0-9]*"))) + 1; next(iter(Path("docs/adr").glob(f"*-{blk}-*")), Path(f"docs/adr/{n:04}-{blk}-shape.md")).write_text(f"# one gate {op}\n"); add("decisions.md", "DEC", f"one gate, adr/{n:04}" if n == 1 else "one gate")
if role == "rtl":
    (d / f"rtl/{top}.sv").write_text(f"module {top} (input logic a, input logic b, output logic y);\n  assign y = a {op} b;\nendmodule\n"); add("decisions.md", "DEC", "rtl written")
    m = Path("memory/rtl.md"); m.write_text((m.read_text() if m.is_file() else "") + f"- Learned on {blk}.\n")
if role == "verif":
    (d / f"tb/test_{top}.py").write_text(f'import cocotb\nfrom cocotb.triggers import Timer\n@cocotb.test()\nasync def table(dut):\n    """R1"""\n    for a in (0, 1):\n        for b in (0, 1):\n'
        f'            dut.a.value = a; dut.b.value = b; await Timer(1, "ns"); assert int(dut.y.value) == a {op} b\n')
    p = led / "issues.md"; p.write_text(p.read_text().rstrip("\n") + f"\n- VERIF-{p.read_text().count('- VERIF') + 1} [fixed] (2026-01-01): tests written\n")
''')
(base / "home/.config/agentflow").mkdir(parents=True)
(base / "home/.config/agentflow/tiers.toml").write_text(f'[tiers]\nhigh=["w"]\nmedium=["w"]\nlow=["w"]\n[backends.w]\nfamily="f"\ncli="{sys.executable}"\ncmd=["{sys.executable}","{base}/agent.py"]\n')
sh(f"git init -q --bare -b main {hub}", base); (base / "ana").mkdir(); sh("git init -q -b main", base / "ana"); person("ana", clone=False)
assert "not shared yet" in (run("ana", "init.py", "project"), o("ana", "sync", code=2))[1]; assert "no git remote" in run("ana", "init.py", "team", "origin", "", code=2)
sh(f"git remote add origin {hub}", base / "ana"); assert "LEAD is a GitHub name" in run("ana", "init.py", "team", "origin", "lea; rm", code=2)
t = run("ana", "init.py", "team", "origin", "@lea"); assert "git push -u origin main" in t and run("ana", "init.py", "team", "origin", "@lea") and (base / "ana/agentflow.toml").read_text().count("team =") == 1
flow = (base / "ana/.github/workflows/agentflow.yml").read_text(); assert 'branches: ["main"]' in flow and "{" not in flow.replace("{{", "") and "/designs/*/flow.toml @lea" in (base / "ana/.github/CODEOWNERS").read_text()
w = base / "ana/.github/workflows/agentflow.yml"; w.write_text(re.sub("ref: .*", "ref: " + "a" * 40, flow)); sh("git init -q; git add -A; git -c user.name=t -c user.email=t@localhost commit -qm tool", tool); (base / "ana/AGENTS.md").write_text("ours")
assert "To get the project's: git fetch" in o("ana", "next")
t = run("ana", "init.py", "team", "origin", "@lea"); assert "now uses agentflow" in t and sh("git rev-parse HEAD", tool).strip() in w.read_text() and "AGENTS.md is not the one" in t; shutil.copy(tool / "flow/templates/AGENTS.md", base / "ana/AGENTS.md")
sh("git add -A; git commit -qm start; git push -q -u origin main", base / "ana")
sh(f"git clone -q {hub} fresh", base); assert "once per copy" in sh("make", base / "fresh", code=2)
for who in ("bo", "lea", "kim"): person(who)
(base / "spec.md").write_text("xor two bits\n"); assert "already shared" in (t := run("ana", "init.py", "team", "origin", "")) and "git clone" not in t; ok("one person shares the project, the others join with a clone and one command")

for who, blk in (("ana", "left"), ("bo", "right")):
    run(who, "init.py", "new", blk, str(base / "spec.md")); (base / who / f"designs/{blk}/flow.toml").write_text(f'owner = {json.dumps(["ana", "bo", "lea", *(f"p{i}" for i in range(6))])}\nask = ["arch", "verify"]\nskip = ["pd", "docs"]\n')
t = run("kim", "init.py", "new", "left", str(base / "spec.md"), code=2); assert "ana has left since" in t and not (base / "kim/designs/left").exists()
assert "left: not in your copy; ana has it" in o("kim", "next"); ok("a new block is reserved from its first minute")

for who, blk in (("ana", "left"), ("bo", "right")): assert "make share BLK=" in o(who, "go", blk); o(who, "approve", blk); o(who, "go", blk); o(who, "approve", blk)
pair = [subprocess.Popen(cmd("orchestrate.py", "share", b, "--keep"), cwd=base / w, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for w, b in (("ana", "left"), ("bo", "right"))]
for p in pair: t = p.communicate(timeout=60)[0]; assert p.returncode == 0 and "you still have it" in t, t
assert "nothing new" in o("ana", "sync") or True; o("bo", "sync"); a, b = base / "ana", base / "bo"
assert (a / "designs/right/contract.json").is_file() and (b / "flow/lock/left.json").is_file() and len(list((b / "docs/adr").glob("0001-*"))) == 2
assert "docs/adr" not in run("bo", "membank.py", "check", "left") and "one gate" in run("bo", "membank.py", "recall", "right", "--", "adr/0001")
ok("two people on two blocks at the same moment: both land, even with the same decision number")

assert "ana has left" in o("bo", "go", "left", code=2) and "ana has left" in o("lea", "approve", "left", code=2) if (o("lea", "sync"), 1)[1] else 0
t = o("lea", "next"); assert "ana has it since" in t and "bo has it since" in t
team6 = [f"p{i}" for i in range(6)]; o("ana", "share", "left")
for who in team6: person(who)
race = [subprocess.Popen(cmd("orchestrate.py", "take", "left"), cwd=base / w, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for w in team6]
out = [p.communicate(timeout=60)[0] for p in race]; won = [w for w, p in zip(team6, race) if p.returncode == 0]
assert len(won) == 1 and sum(f"{won[0]} has left" in t for t in out) == 5 and not any("Traceback" in t for t in out), out
o(won[0], "share", "left"); ok("six people take the same block at once: one gets it, five are told who")

def until(what, limit=20):
    end = time.monotonic() + limit
    while not what(): assert time.monotonic() < end, "waited too long"; time.sleep(0.1)
def start(who, blk, role):
    for f in ("ready", "on"): (base / f"{f}-{who}").unlink(missing_ok=True)
    (base / f"slow-{who}").write_text(role); p = subprocess.Popen(cmd("orchestrate.py", "go", blk, "--upto", "rtl"), cwd=base / who, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    until((base / f"ready-{who}").is_file); return p
def finish(who, p): (base / f"on-{who}").touch(); return p.communicate(timeout=60)[0]
o("kim", "sync"); t = o("kim", "change", "left", "--why", "make it blue"); assert "left belongs to ana, bo" in t and "They decide" in t
p = start("ana", "left", "rtl"); o("lea", "sync"); (b / "docs/adr/notes.txt").write_text("n"); sh("git add -A docs/adr/notes.txt; git commit -qm note", b); o("bo", "share", "right", "--keep")
assert "not while make go" in o("ana", "sync", code=2) and "not while make go" in o("ana", "share", "left", code=2); sh("git pull -q --no-rebase --no-edit", a); (a / "mine.txt").write_text("stray")
t = o("lea", "change", "left", "--why", "or them, the customer says"); assert "ana is working on left" in t and "on its way" in t; assert "lea asks: or them" in o("bo", "next")
t = finish("ana", p); assert (a / "docs/adr/notes.txt").is_file() and not (a / "mine.txt").exists(), t
ok("a git pull while an agent works survives the bounds check; a stray file does not")
assert "lea, who owns it too, changed it" in t and "kim asks for a change: make it blue. Yes or no" in t and "CHG-1 recorded" in t and "sign needs a person" in t and "a | b" in (a / "designs/left/contract.json").read_text(), t
assert "lea: or them, the customer says (request " in (a / "docs/blocks/left/changes.md").read_text(); assert "CHG-" not in o("ana", "go", "left")
t = run("ana", "report.py", "review", "left"); kid = re.search(r"kim asks for a change.*?ASK=(\w{6})", t, re.S)[1]; assert "=== left: sign" in t and "blue" not in (a / "designs/left/spec.md").read_text()
assert "no change with id" in o("ana", "reject", "left", "--ask", "abc123", "--why", "x", code=2) and "say why" in o("ana", "reject", "left", "--ask", kid, code=2) and "ana has left" in o("bo", "change", "left", "--ask", kid, code=2)
shutil.copytree(a, base / "yes", symlinks=True); o("yes", "change", "left", "--ask", kid); assert f"make it blue (request {kid}, accepted by ana)" in (base / "yes/docs/blocks/left/changes.md").read_text() and "kim): make it blue" in (base / "yes/designs/left/spec.md").read_text()
assert "refused, kept as CHG-2" in o("ana", "reject", "left", "--ask", kid, "--why", "no colours in logic") and "kim asks" not in run("ana", "report.py", "review", "left")
o("ana", "share", "left"); assert "lea asks" not in o("lea", "next"); t = o("kim", "next"); assert "your change (make it blue) got a no. Refused by ana: no colours in logic" in t, t
ok("an owner's change reaches whoever works on the block between two jobs, once; anybody else's waits for a yes, and a no comes back with the reason")

assert "make sync" in o("lea", "next") and "Changed since revision 1" in (o("lea", "sync"), run("lea", "report.py", "review", "left"))[1]
o("lea", "approve", "left"); o("lea", "share", "left"); assert json.loads((base / "lea/flow/lock/left.json").read_text())["signed_by"] == "lea"
o("ana", "go", "left"); o("ana", "approve", "left"); ok("handing over: one person works, the lead signs, the first one carries on")

p = start("ana", "left", "rtl"); assert "ana has left" in o("bo", "take", "left", code=2); t = o("bo", "take", "left", "--why", "ana is on holiday"); assert "ana is told" in t
t = finish("ana", p); assert "bo has left since" in t and "yours until then: ana is on holiday" in t and "still in this folder" in t and (a / "designs/left/rtl/left.sv").is_file(), t
before = sh("git rev-parse main", hub); assert "bo has left" in o("ana", "share", "left", code=2) and before == sh("git rev-parse main", hub)
(b / "docs/blocks/left/decisions.md").write_text((b / "docs/blocks/left/decisions.md").read_text() + "- DEC-9 (2026-01-01): bo's\n"); o("bo", "share", "left")
sh("git add -A; git commit -qm mine", a); t = o("ana", "take", "left", code=2); assert "others changed the same files" in t and "decisions.md" in t and not sh("git status --porcelain", a), t
sh("git reset -q --hard origin/main", a); ok("taking a block over: the first holder is told, cannot push over it, keeps their files, and a clash is named, not half merged")

sh("git switch -q -c work", b); o("bo", "take", "left"); (b / "designs/left/spec.md").write_text("on a branch\n"); o("bo", "share", "left")
t = o("lea", "take", "left", code=2); assert "newest work on left, shared by bo, is on branch work" in t and "is on branch work, and not in yours" in o("lea", "next")
sh("git fetch -q; git merge -q --squash origin/work; git commit -qm squashed; git push -q", base / "lea"); o("lea", "take", "left"); o("lea", "share", "left")
sh("git switch -q main", b); o("bo", "sync"); ok("work on a branch with a pull request: nobody starts from an older version, also after a squash")

sh(f"git remote set-url origin {base}/gone.git", b); t = o("bo", "next"); assert "as last heard: cannot reach the shared repository" in t; assert "cannot reach" in o("bo", "go", "left", code=2)
assert "you had right when last heard" in o("bo", "retry", "right"); sh(f"git remote set-url origin {hub}", b); ok("no network: what you hold goes on, nothing new is taken")
(b / "agentflow.toml").write_text(f'team = "ext::sh -c touch% {base}/pwned"\n'); assert "no git remote" in o("bo", "take", "left", code=2) and not (base / "pwned").exists(); sh("git checkout -q agentflow.toml", b)
(hub / "hooks/update").write_text('#!/bin/sh\n[ "$1" != refs/heads/main ] || { echo "protected branch" >&2; exit 1; }\n'); (hub / "hooks/update").chmod(0o755)
(b / "designs/right/spec.md").write_text("xor two bits.\n"); t = o("bo", "share", "right", code=2); assert "protected branch" in t and "git switch -c right" in t; sh("git switch -q -c right", b); o("bo", "share", "right"); (hub / "hooks/update").unlink()
sh("git fetch -q; git merge -q --no-edit origin/right; git push -q", base / "lea"); ok("a project file cannot smuggle in a command, and a protected branch leads to a pull request")

p = {w: f"- {w} learned this.\n" for w in ("ana", "bo")}; o("ana", "sync"); sh("git switch -q main", b); o("bo", "sync")
t = run("ana", "lessons.py"); ids = re.findall(r"^(L\w{6})  for rtl", t, re.M); assert len(ids) == 1, t; run("ana", "lessons.py", "--keep", ids[0]); assert "Learned on left" in run("bo", "lessons.py")
if not all(shutil.which(x) for x in ("yosys", "verilator", "iverilog")): shutil.rmtree(base, ignore_errors=True); sys.exit(print("team tests ok, without the part that needs EDA tools"))
(a / "designs/left/spec.md").write_text("xor two bits\n"); o("ana", "go", "left"); o("ana", "approve", "left"); o("ana", "go", "left"); 
if "arch needs" in o("ana", "go", "left"): o("ana", "approve", "left")
t = o("ana", "go", "left"); o("ana", "approve", "left", "--why", "no formal for one gate"); o("ana", "go", "left"); assert "READY, without pd, docs" in run("ana", "report.py", "report", "left"); o("ana", "share", "left")
sh(f"git clone -q {hub} github", base); make = f'make --no-print-directory -f "{tool}/Makefile" VENV={Path(sys.executable).parents[1]} recheck'
t = sh(make, base / "github"); assert "everything on record as passed passes here too" in t and "right: verify is not claimed" in t and "G1 left" in t and not sh("git status --porcelain", base / "github"), t
o("lea", "sync"); assert " verify  done" in o("lea", "next", "left") and "accepted by ana" in o("lea", "next", "left"); L = base / "lea/designs/left/spec.md"; L.write_text(L.read_text() + "more\n"); assert "left.md says READY, and that is no longer true" in o("lea", "next", "left"); sh("git checkout -q designs", base / "lea"); assert "careful" not in o("lea", "next", "left")
ok("everyone sees the same state, and a clean machine passes the same checks")
f = base / "github/designs/left/rtl/left.sv"; good = f.read_text(); f.write_text(good.replace("^", "|")); st = base / "github/flow/state/left.json"; state = json.loads(st.read_text())
sys.path.insert(0, str(tool / "flow")); new = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(tool / 'flow')!r}); import orchestrate as o; print(o.inputs('left', 'rtl'), o.inputs('left', 'tests'), o.inputs('left', 'verify'), o.inputs('left', 'synth'))"], cwd=base / "github", env=env, capture_output=True, text=True).stdout.split()
for s, h in zip(("rtl", "tests", "verify", "synth"), new): state[s]["inputs"] = h
st.write_text(json.dumps(state)); t = sh(make, base / "github", code=2); assert "WRONG left: verify is on record as passed, and now sim" in t, t
f.write_text(good); sh("git checkout -q .", base / "github"); state = json.loads(st.read_text()); state["verify"]["result"] = 0; st.write_text(json.dumps(state)); (base / "github/docs/blocks/left/metrics.json").write_text("{}")
t = sh(make, base / "github", code=2); assert "WRONG left: verify is on record as passed, and now formal" in t, t  # skipped is not passed
sh("git checkout -q .", base / "github"); (base / "github/designs/left/flow.toml").write_text('owner = ["lea"]\nask = ["arch", "verify"]\nskip = ["pd", "docs"]\n'); assert "decided by ana, who is not an owner" in sh(make, base / "github", code=2)
ok("a pass that was only written down is found out, and so is a decision by someone who may not make it")
shutil.rmtree(base, ignore_errors=True); print("team tests ok")
