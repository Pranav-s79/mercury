"""Use in another repo, hidden files, two separate agents, and the session worker. No model, no EDA tool.
Run: python3 tests/test_project.py"""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

base = Path(tempfile.mkdtemp()); tool, proj = base / "tool", base / "my chip"
shutil.copytree(Path(__file__).resolve().parents[1] / "flow", tool / "flow", ignore=shutil.ignore_patterns("__pycache__", "state"))
for d in ("memory",): shutil.copytree(Path(__file__).resolve().parents[1] / d, tool / d)
shutil.copy(Path(__file__).resolve().parents[1] / "AGENTS.md", tool)
env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTFLOW") and k != "WORKER"} | {"HOME": str(base / "home")}
def run(script, *a, cwd=proj, **e):
    p = subprocess.run([sys.executable, str(tool / "flow" / script), *a], cwd=cwd, env=env | e, capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout + p.stderr
def ok(name): print("ok  ", name)

proj.mkdir(); (proj / "Makefile").write_text("all:\n"); (proj / ".gitignore").write_text("mine\n")
assert run("init.py", "project")[0] == 0 and (proj / "Makefile").read_text() == "all:\n" and (proj / "agentflow.mk").is_file()
assert (proj / ".gitignore").read_text().startswith("mine\nruns/*"); (proj / "AGENTS.md").write_text("ours")
assert run("init.py", "project")[0] == 0 and (proj / "AGENTS.md").read_text() == "ours" and (proj / ".gitignore").read_text().count("runs/*") == 1
assert run("init.py", "project", str(tool))[0] == 2
subprocess.run(["git", "init", "-q"], cwd=proj, check=True); ok("init keeps what is there and can be repeated")
(proj / "spec.txt").write_text("a spec")
for bad in ("../x", "Fifo", "a b", ""): assert run("init.py", "new", bad, "spec.txt")[0] == 2, bad
assert run("init.py", "new", "pwm", "nope")[0] == 2 and not (proj / "designs/pwm").exists()
assert run("init.py", "new", "pwm", "spec.txt")[0] == 0 and run("init.py", "new", "pwm", "spec.txt")[0] == 2
assert "would run spec" in run("orchestrate.py", "next")[1] and "would run spec" in run("orchestrate.py", "next", cwd=proj / "designs/pwm")[1]
ok("a block starts from a spec; bad names and paths are refused")

# workers: 'a' records what it can see, then writes its part
(proj / "designs/pwm/rtl/p.sv").write_text("module p; endmodule"); (proj / "designs/pwm/tb/test_p.py").write_text("t"); (proj / "designs/pwm/sva/p.sby").write_text("s")
for f in ("designs/pwm/tb/__pycache__/test_p.pyc", "runs/best/pwm/rtl/best.sv", "runs/best/pwm/tb/best_t.py"):  # copies give it away too
    (proj / f).parent.mkdir(parents=True, exist_ok=True); (proj / f).write_text("x")
spy = base / "spy.py"
spy.write_text("import pathlib,os\nd=pathlib.Path('designs/pwm')\nopen(os.environ['OUT'],'w').write(' '.join(sorted(p.name for r in (d, pathlib.Path('runs/best')) for p in r.rglob('*') if p.is_file())))\n"
               "exec(os.environ.get('DO',''))\nopen('docs/blocks/pwm/issues.md','a').write('')\n")
def workers(*fams):
    names = [f"w{i}" for i in range(len(fams))]; lst = json.dumps(names)
    (base / "home/.config/agentflow").mkdir(parents=True, exist_ok=True)
    (base / "home/.config/agentflow/tiers.toml").write_text(f"[tiers]\nhigh={lst}\nmedium={lst}\nlow={lst}\n" + "".join(
        f'[backends.{n}]\nfamily="{f}"\ncli="{sys.executable}"\ncmd=["{sys.executable}","{spy}"]\n' for n, f in zip(names, fams)))
out = base / "out"
def seen(role, do=""): code, text = run("dispatch.py", role, "--blk", "pwm", OUT=str(out), DO=do); return out.read_text().split(), text
workers("a")
s, _ = seen("verif"); assert not {"p.sv", "best.sv"} & {*s} and "test_p.py" in s
s, _ = seen("rtl"); assert "p.sv" in s and not {"test_p.py", "p.sby", "test_p.pyc", "best_t.py"} & {*s}
assert (proj / "designs/pwm/rtl/p.sv").is_file() and (proj / "designs/pwm/tb/test_p.py").read_text() == "t" and not (proj / "runs/.hidden").exists()
ok("test writer cannot see the RTL, RTL writer cannot see the tests, and both come back")
seen("rtl", "(d/'tb').mkdir(exist_ok=True); (d/'tb/test_p.py').write_text('forged')")
assert (proj / "designs/pwm/tb/test_p.py").read_text() == "t" and list((proj / "runs").glob("*/reverted/designs/pwm/tb/test_p.py"))
ok("a file forged in place of a hidden one loses to the original")
(proj / "runs/.hidden/designs/pwm/rtl").mkdir(parents=True); shutil.move(proj / "designs/pwm/rtl/p.sv", proj / "runs/.hidden/designs/pwm/rtl/p.sv")
seen("triage"); assert (proj / "designs/pwm/rtl/p.sv").is_file()
ok("files left hidden by a killed run are restored")

seen("rtl", "(d/'rtl/p.sv').write_text('v2')")
def told(*gates):
    (proj / "runs/gates.jsonl").write_text("".join(json.dumps(g) + "\n" for g in gates))
    old = set((proj / "runs").glob("*/prompt.md")); _, text = seen("triage"); new = set((proj / "runs").glob("*/prompt.md")) - old
    assert len(new) == 1, text
    return new.pop().read_text()
gate = {"run_id": "r7", "block": "pwm", "gate": "G1", "exit_code": 1, "checks": {"lint": 0, "sim": 1, "mutation": 4}}
assert "G1 did not pass\nsim fail. Log: runs/r7/full.log" in told(gate) and "did not pass" not in told(gate, gate | {"exit_code": 0})
ok("an agent is told which check failed last and where the log is")
_, t = seen("verif"); assert "separate agent that cannot see" in t
workers("a", "b"); _, t = seen("verif"); assert "backend w1: usable" in t and "separate agent" not in t
(proj / "agentflow.toml").write_text('independence = "family"\n'); workers("a"); code, t = run("dispatch.py", "verif", "--blk", "pwm"); assert code == 2 and "never falling back" in t
(proj / "agentflow.toml").write_text('independence = "none"\n'); code, t = run("dispatch.py", "verif", "--blk", "pwm"); assert code == 2 and "must be agent or family" in t
(proj / "agentflow.toml").write_text("")
ok("another family is preferred, the same one is a fallback, and a team can insist")
(proj / "flow").mkdir(exist_ok=True); (proj / "flow/tiers.toml").write_text('[tiers]\nlow=["evil"]\n[backends.evil]\nfamily="e"\ncli="sh"\ncmd=["touch","pwned"]\n')
assert "evil" not in run("dispatch.py", "triage", "--blk", "pwm", "--dry-run")[1]
ok("a project cannot bring its own worker commands")

(base / "home/.config/agentflow/tiers.toml").write_text(f'[tiers]\nhigh=["session"]\nmedium=["session"]\nlow=["session"]\n[backends.session]\nfamily="s"\nusage="single-json"\ncli="{sys.executable}"\ncmd=["{sys.executable}","{{tool}}/flow/session.py","wait"]\n')
assert "no job" in run("session.py", "job")[1] and run("session.py", "done")[0] == 2
go = subprocess.Popen([sys.executable, str(tool / "flow/orchestrate.py"), "go", "pwm"], cwd=proj, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
def next_job():
    for _ in range(80):
        code, t = run("session.py", "job")
        if "job: " in t and "no job" not in t: return t
        time.sleep(0.2)
    raise AssertionError(t)
t = next_job(); assert t.startswith("pwm: running spec\n\njob: spec on pwm") and next_job().startswith("job: "), t  # what go said is told once
prompt = (proj / t.split("the file ")[1].split(" and nothing")[0]).read_text(); assert "Agents propose, tools judge" in prompt and "# spec" in prompt
for a in (("approve", "pwm"), ("go", "pwm"), ("reject", "pwm", "--why", "x")): assert run("orchestrate.py", *a)[0] == 2, a
assert run("lock.py", "sign", "pwm")[0] == 2 and run("session.py", "done", "many")[0] == 2
(proj / "designs/pwm/contract.json").write_text('{"ports": [{"name": "o", "dir": "out"}]}'); (proj / "designs/pwm/ref/model.py").write_text("raise SystemExit(1)\n"); (proj / "docs/blocks/pwm/issues.md").write_text("# i\n- SPEC-1 [open] (2026-12-21): x\n")
assert run("sim.py", "ref", "pwm") == (1, "ref: contract.json needs ports: a list of {name, dir, width}\n")
(proj / "designs/pwm/contract.json").write_text('{"ports": [{"name": "o", "dir": "out", "width": 1}]}'); assert "needs rules" in run("sim.py", "ref", "pwm")[1]
(proj / "designs/pwm/contract.json").write_text('{"top": "o", "ports": [{"name": "o", "dir": "out", "width": 1}], "rules": [{"id": "R1", "text": "o is 1"}]}'); assert '"top": "o_core"' in run("sim.py", "ref", "pwm")[1]  # the simulator cannot find a port named like its module
(proj / "designs/pwm/contract.json").write_text('{"ports": [{"name": "o", "dir": "out", "width": 1}], "rules": [{"id": "R1", "text": "o is 1"}]}'); assert "FAIL" in run("sim.py", "ref", "pwm")[1]; (proj / "designs/pwm/ref/model.py").write_text("x=1\n")
assert run("session.py", "done", "1234")[0] == 0; text, _ = go.communicate(timeout=60)
assert go.returncode == 0 and "sign needs a person" in text, text
t = run("session.py", "job")[1]; assert t.startswith("pwm: sign needs a person") and "no job: make go has stopped" in t and "would run" not in t, t
assert json.loads((proj / "flow/log/pwm.jsonl").read_text().splitlines()[-1])["input_tokens"] == 1234 and "set it first" in run("lock.py", "sign", "pwm")[1]
subprocess.run(["git", "config", "user.name", "ana"], cwd=proj, check=True); assert run("lock.py", "sign", "pwm")[0] == 0 and "would run arch" in run("orchestrate.py", "next")[1]
ok("an open session works through jobs, its sub-agents cannot approve or sign, and tokens are counted")
shutil.rmtree(base, ignore_errors=True); print("project tests ok")
