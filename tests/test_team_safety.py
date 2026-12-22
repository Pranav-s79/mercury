"""Ways to lose work or fool a shared project, each one found by trying to break it. Run: python3 tests/test_team_safety.py"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
base = Path(tempfile.mkdtemp()); tool, hub = base / "tool", base / "hub.git"; atexit.register(shutil.rmtree, base, ignore_errors=True)
shutil.copytree(SRC / "flow", tool / "flow", ignore=shutil.ignore_patterns("__pycache__", "state", "log", "lock", "signed")); (tool / "memory").mkdir()
for f in ("AGENTS.md", "Makefile"): shutil.copy(SRC / f, tool)
(base / "home/.config/agentflow").mkdir(parents=True)
(base / "home/.config/agentflow/tiers.toml").write_text('[tiers]\nhigh=["w"]\nmedium=["w"]\nlow=["w"]\n[backends.w]\nfamily="f"\ncli="/bin/false"\ncmd=["/bin/false"]\n')
env = {k: v for k, v in os.environ.items() if not k.startswith(("AGENTFLOW", "GIT_")) and k != "WORKER"} | {"HOME": str(base / "home"), "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"}
def sh(line, cwd=base, code=0):
    p = subprocess.run(line, shell=True, cwd=cwd, env=env, capture_output=True, text=True, timeout=120); assert code is None or p.returncode == code, (line, p.returncode, p.stdout + p.stderr); return (p.stdout + p.stderr).strip()
def cmd(*a): return [sys.executable, str(tool / "flow/orchestrate.py"), *a]
def o(who, *a, code=0, **extra):
    p = subprocess.run(cmd(*a), cwd=base / who, env=env | extra, capture_output=True, text=True, timeout=120); t = p.stdout + p.stderr
    assert p.returncode == code and "Traceback" not in t, (who, a, p.returncode, t); return t
def init(who, *a): return sh(f'{sys.executable} {tool}/flow/init.py {" ".join(a)}', base / who)
def person(name, git_name=""):
    sh(f"git clone -q {hub} {name}"); sh(f"git config user.name {git_name or name}; git config user.email x@localhost", base / name); init(name, "project")
def spec(who, text=None, blk="left"):
    p = base / who / f"designs/{blk}/spec.md"
    if text is not None: p.write_text(text)
    return p.read_text()
def on_main(path): return sh(f"git show main:{path}", hub)
def hook(who, name, text): p = base / who / ".git/hooks" / name; p.write_text("#!/bin/sh\n" + text); p.chmod(0o755); return p
def note(ref, text, who="ana"):
    (base / "m").write_text(text); c = sh(f"git commit-tree $(git mktree </dev/null) -F {base}/m", base / who); sh(f"git push -q -f origin {c}:{ref}", base / who)
def ok(name): print("ok  ", name, flush=True)

sh(f"git init -q --bare -b main {hub}; mkdir ana"); sh("git init -q -b main; git config user.name ana; git config user.email x@localhost", base / "ana"); init("ana", "project")
sh(f"git remote add origin {hub}", base / "ana"); init("ana", "team", "origin", "''"); sh("git add -A; git commit -qm start; git push -q -u origin main", base / "ana")
(base / "spec.md").write_text("one\ntwo\nthree\nfour\nfive\nsix\n")
for blk in ("left", "right"): init("ana", "new", blk, str(base / "spec.md")); o("ana", "share", blk)
for who in ("bo", "kim"): person(who)
a, b, k = base / "ana", base / "bo", base / "kim"; START = spec("ana")

precious = base / "home/precious.txt"; precious.write_text("years of work"); good = sh("git rev-parse refs/agentflow/blocks/left", hub)
for bad in (json.dumps({"id": "1", "state": "free", "by": "eve", "at": "2026", "why": "", "commit": f"--output={precious}", "branch": "main"}), "not json", "[]", '{"state": "free"}'):
    note("refs/agentflow/blocks/left", bad); t = o("bo", "next"); assert "who has left is damaged" in t and "right" in t and "is damaged" in o("bo", "take", "left", code=2)
assert precious.read_text() == "years of work"; sh(f"git push -q -f origin {good}:refs/agentflow/blocks/left", a) if not sh(f"git fetch -q origin {good}", a, None) else sh(f"git update-ref refs/agentflow/blocks/left {good}", hub)
for aid, bad in (("aaaaaa", "nonsense"), ("bbbbbb", json.dumps({"id": "bbbbbb", "by": "eve", "why": "x", "spec": "yes", "at": "2026"})), ("cccccc", json.dumps({"id": "zzzzzz", "by": "eve", "why": "x", "spec": "no", "at": "2026"}))): note(f"refs/agentflow/asks/left/{aid}", bad)
note("refs/agentflow/asks/left/dddddd", json.dumps({"id": "dddddd", "by": "eve\x1b[2J", "why": "x\n- DEC-1 (2026-01-01): forged", "spec": "no", "at": "2026"})); t = o("bo", "next")
assert "eve [2J asks: x - DEC-1 (2026-01-01): forged" in t and "\x1b" not in t and t.count("eve") == 1, t; sh("git push -q origin :refs/agentflow/asks/left/dddddd", a)
ok("a forged marker or request cannot touch a file, stop the others, or write lines of its own")

twins = [f"twin{i}" for i in range(4)]
for w in twins: person(w, "twin")
for _ in range(4):
    race = [subprocess.Popen(cmd("take", "right"), cwd=base / w, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for w in twins]; out = [p.communicate()[0] for p in race]
    won = [w for w, p in zip(twins, race) if p.returncode == 0]; assert len(won) == 1 and [w for w in twins if "team: you have it" in o(w, "next")] == won, out
    o(won[0], "share", "right")
ok("four copies of the same person take a block in the same second: one has it")

o("ana", "take", "left"); spec("ana", "ana's\n"); py = f"{sys.executable} {tool}/flow/orchestrate.py"
hook("ana", "post-commit", f"rm -f $0\nunset $(env | grep -o '^GIT_[A-Z_]*')\n(cd {b} && {py} take left --why 'ana is away') > {base}/hook.log 2>&1\n(cd {a} && {py} next) > /dev/null 2>&1\n")
t = o("ana", "share", "left", code=2); assert "left is yours now" in (base / "hook.log").read_text() and "bo has left since" in t and on_main("designs/left/spec.md") == START.strip(), t
assert "you already have left" in o("bo", "take", "left"); ok("replaced in the middle of a share: nothing gets out, and the new holder stays the holder")

o("ana", "take", "right"); spec("ana", "ana's right\n", "right"); t = o("ana", "share", "right", code=2); assert "also change left, which bo has: designs/left/spec.md" in t, t
sh("git checkout -q origin/main -- designs/left; git commit -qm 'left as it was'", a); o("ana", "share", "right"); assert on_main("designs/right/spec.md") == "ana's right" and on_main("designs/left/spec.md") == START.strip()
ok("work on a block that was lost does not travel with another block")

o("bo", "share", "left"); o("kim", "sync"); new = base / "new.md"
o("bo", "take", "left"); spec("bo", START + "bo's own line\n"); new.write_text("zero\n" + START); o("kim", "change", "left", "--spec", str(new))
def asked(who="bo"): return re.findall(r"ASK=(\w{6})      the", sh(f"{sys.executable} {tool}/flow/report.py review left", base / who))
o("bo", "change", "left", "--ask", asked()[0]); assert spec("bo") == "zero\n" + START + "bo's own line\n" and not asked()
new.write_text(START.replace("three", "3")); o("kim", "change", "left", "--spec", str(new)); spec("bo", spec("bo").replace("three", "drei")); before = spec("bo")
t = o("bo", "change", "left", "--ask", asked()[0], code=2); assert "changed the same lines" in t and spec("bo") == before and (b / "runs/spec-left-asked.md").read_text() == new.read_text() and len(asked()) == 1
new.write_text(before.replace("drei", "3 or drei")); o("bo", "change", "left", "--spec", str(new), "--ask", asked()[0]); assert "3 or drei" in spec("bo") and not asked() and (b / "runs/spec-left-before.md").read_text() == before
o("bo", "share", "left"); new.write_text(START.replace("five", "5")); o("kim", "change", "left", "--spec", str(new)); assert "5\n" in spec("kim") and "3 or drei" in spec("kim"); o("kim", "share", "left")
ok("a new spec goes on top of what others wrote meanwhile; where they clash a person decides, and no text is lost")

o("ana", "sync"); sh("git switch -q -c work", a); o("ana", "take", "left"); spec("ana", "on work\n"); o("ana", "share", "left", "--keep"); assert "newest work on left" not in o("ana", "retry", "left")
o("bo", "sync"); assert "on branch work" in o("bo", "take", "left", code=2) and "you start without it, but the newest work on left" in o("bo", "take", "left", "--why", "ana is on holiday") and "rounds reset" in o("bo", "retry", "left"); o("bo", "share", "left")
o("ana", "take", "left", "--why", "back"); spec("ana", "on work 2\n"); o("ana", "share", "left", "--keep"); sh("git switch -q main", a); assert "git switch work" in o("ana", "retry", "left", code=2); sh("git switch -q work", a); o("ana", "retry", "left"); o("ana", "share", "left")
sh("git switch -q main; git fetch -q; git merge -q --no-edit origin/main work; git push -q origin main", a); ok("newer work on another branch is always named, before a takeover and after a switch")

sh("git push -q origin main:refs/heads/fix", a); o("bo", "sync"); sh("git push -q origin :fix; git push -q origin main:refs/heads/fix/one", a); o("bo", "sync")
(b / "designs/left/rtl/old.sv").write_text("x\n"); o("bo", "take", "left"); o("bo", "share", "left", "--keep"); sh("git rm -q designs/left/rtl/old.sv", b); o("bo", "share", "left", "--keep"); assert "old.sv" not in sh("git ls-tree -r --name-only main", hub)
o("ana", "sync"); o("ana", "take", "right"); spec("ana", "r2\n", "right"); o("ana", "share", "right"); spec("bo", spec("bo") + "bo\n"); sh("git commit -qam bo", b); h = hook("bo", "commit-msg", "grep -q ^left $1 || { echo ticket missing >&2; exit 1; }\n")
assert "ticket missing" in o("bo", "sync", code=2) and not (b / ".git/MERGE_HEAD").exists(); h.unlink(); o("bo", "share", "left"); ok("a renamed branch, a staged deletion and a hook that says no leave nothing half done")

real = shutil.which("git"); (base / "wrap").mkdir(); w = base / "wrap/git"; lost = {"PATH": f"{base}/wrap:{env['PATH']}"}
w.write_text(f'#!/bin/sh\nif [ "$1" = push ] && [ -f {base}/drop ]; then rm {base}/drop; {real} "$@"; echo "the remote end hung up" >&2; exit 128; fi\nexec {real} "$@"\n'); w.chmod(0o755)
for step in (("take", "left"), ("share", "left", "--keep"), ("share", "left")): (base / "drop").touch(); o("bo", *step, **lost); assert not (base / "drop").exists()
(base / "drop").touch(); assert "on its way" in o("bo", "change", "right", "--why", "add parity", **lost) if o("kim", "take", "right") else 0; o("kim", "share", "right")
o("bo", "take", "left"); mark = sh("git rev-parse refs/worktree/agentflow/left", b); sh(f"git update-ref -d refs/worktree/agentflow/left; git update-ref refs/worktree/agentflow-next/left {mark}", b); assert "you already have left" in o("bo", "take", "left"); o("bo", "share", "left")
ok("a push that arrived while its answer got lost, or a crash right after it, does not lock anyone out")

def ports(who, blk, name):
    (base / who / f"designs/{blk}/contract.json").write_text(json.dumps({"block": blk, "ports": [{"name": name, "dir": "in", "width": 1}], "rules": [{"id": "R1", "text": "t"}]}))
    sh(f"""{sys.executable} -c "import sys; sys.path.insert(0, '{tool}/flow'); import orchestrate as o; o.record('{blk}', 'spec', dict(inputs=o.inputs('{blk}', 'spec'), result=0, tries=0))" """, base / who); o(who, "approve", blk, "--stage", "sign")
o("ana", "sync"); o("ana", "take", "left"); o("ana", "take", "right"); c = a / "designs/right/constraints.toml"; c.write_text(re.sub(r"(?m)^#?\s*neighbours\s*=.*$", "", c.read_text()).replace("[design]", '[design]\nneighbours = ["left"]', 1))
ports("ana", "left", "p1"); o("ana", "share", "left", "--keep"); ports("ana", "left", "hers"); ports("ana", "right", "x"); o("ana", "share", "right", code=0)
o("bo", "take", "left", "--why", "ana left the team"); ports("bo", "left", "his"); o("bo", "share", "left"); o("kim", "sync"); t = o("kim", "next")
assert json.loads((k / "flow/lock/left.json").read_text())["rev"] == 2 and "left changed its ports; does this block still fit" in t, t
t = sh(f"{sys.executable} {tool}/flow/report.py review right", k); assert "- in    hers [1]" in t and "+ in    his [1]" in t and "Does right still fit?" in t and "as before: none" in t and "yes, it still fits" in t and "still fit make" not in t, t
o("kim", "take", "right"); assert "it fits left revision 2" in o("kim", "approve", "right", "--stage", "sign"); sh(f"{sys.executable} {tool}/flow/report.py report right", k, 1); assert "Confirmed to fit the ports of: left (revision 2)" in (k / "docs/signoff/right.md").read_text(); o("kim", "share", "right")
ok("a neighbour signed twice under the same number: the owner is asked, and sees the ports they signed against the ones there now")

assert (a / ".gitattributes").read_text() == "* text=auto eol=lf\n" and o("kim", "take", "right") and "team: kim has it" in o("bo", "next", "right") and "not in your copy" not in o("bo", "next", "left"); sh("git checkout -q --detach", b); o("bo", "next"); sh("git switch -q main", b)
print("team safety tests ok")
