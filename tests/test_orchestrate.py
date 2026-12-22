"""Edge cases for the orchestrator: a throwaway bench, fake workers and gates, no model and no EDA tool.
Run: python3 tests/test_orchestrate.py"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "flow"
T = Path(tempfile.mkdtemp()); shutil.copytree(HERE, T / "flow", ignore=shutil.ignore_patterns("state", "__pycache__"))
(T / "runs").mkdir(); (T / "docs/adr").mkdir(parents=True)
subprocess.run("git init -q && git config user.name ana", shell=True, cwd=T, check=True)
os.chdir(T); sys.path.insert(0, str(T / "flow")); os.environ.pop("AGENTFLOW_ROLE", None)
import lock, orchestrate as o
from common import FlowError, append_jsonl, log_run
assert o.ROOT == T
D = T / "designs"; calls = []; G = {}; W = {}

def block(name="uart", flow="", design=""):
    """Fresh block and fresh fakes: every worker does its job, every gate passes."""
    shutil.rmtree(D, ignore_errors=True) if name == "uart" else None
    for p in ("state",): shutil.rmtree(T / "flow" / p, ignore_errors=True) if name == "uart" else None
    if name == "uart":
        [f.unlink() for f in (T / "docs/adr").iterdir()]; shutil.rmtree(T / "flow/log", ignore_errors=True); shutil.rmtree(T / "docs/blocks", ignore_errors=True)
        calls.clear(); G.clear(); W.clear(); shutil.rmtree(lock.LOCK, ignore_errors=True)
    b = D / name
    for d in ("rtl", "tb/public", "sva", "pd"): (b / d).mkdir(parents=True)
    (b / "spec.md").write_text("spec"); (b / "constraints.toml").write_text(f'[design]\ntop="t"\n{design}'); (b / "contract.json").write_text('{"status": "stub: x"}')
    (b / "flow.toml").write_text(flow)
    return b
def role(r, blk):
    calls.append(r); b = D / blk; n = len(calls)
    if r in W:
        x = W[r]; x = (x.pop(0) if x else None) if isinstance(x, list) else x
        if callable(x): x = x(b)
        if x is not None: return x
    if r == "spec": (b / "contract.json").write_text(json.dumps({"ports": [], "rules": (b / "spec.md").read_text()}))
    if r == "arch": (T / f"docs/adr/0001-{blk}-shape.md").write_text(f"adr {n}")
    if r in ("rtl", "integrator"): (b / "rtl/t.sv").write_text(f"v{n}")
    if r == "verif": (b / "tb/test_t.py").write_text(f"v{n}")
    if r == "pd": (b / "pd/metrics.json").write_text("{}")
    return 0
def gate(g, blk):
    calls.append(g); x = G.get(g, 0); x = x.pop(0) if isinstance(x, list) and x else x or 0
    return x if isinstance(x, tuple) else (x, {})
real_gate, o.run_role, o.run_gate = o.run_gate, role, gate
def go(blk="uart", upto=None, once=False): calls.clear(); code = o.go(blk, upto, once); return code, " ".join(calls)
def st(stage, blk="uart"): return o.survey(blk, o.settings(blk), o.load(blk))[stage][0]
def sign(blk="uart"): lock.sign(blk)
def to(stage, **kw):
    """A block taken to just before `stage`."""
    block(**kw); go(); sign(); go(); 
    if stage != "arch": o.approve("uart", "arch")
def refused(f, *a, has=""):
    try: f(*a)
    except FlowError as e: assert has in str(e), e; return True
    raise AssertionError(f"{f.__name__}{a} was allowed")
def test(name):
    def run(f): f(); print("ok  ", name, file=sys.stderr)
    return run

@test("dropping a spec runs only the spec role, then waits for the signature")
def _(): block(); assert go() == (0, "spec") and st("sign") == "wait" and go() == (0, "")
@test("only the owner signs, never a stub, and signing accepts the open SPEC readings")
def _():
    block(flow='owner = ["ben"]'); refused(o.approve, "uart", "sign", has="belongs to ben"); (D / "uart/flow.toml").write_text(""); refused(o.approve, "uart", "sign", has="nothing to sign yet")
    go(); f = T / "docs/blocks/uart/issues.md"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text("- SPEC-1 [open] (2026-01-01): a\n- RTL-1 [open] (2026-01-01): b\n")
    assert "accept 1 reading of" in o.choose("uart", o.settings("uart"), o.load("uart"))[1]; o.approve("uart", "sign")
    assert f.read_text().count("[open]") == 1 and "SPEC-1 [fixed]" in f.read_text() and st("sign") == "done" and lock.load()["uart"]["signed_by"] == "ana"
@test("an agent finds the signed contract wrong: work waits for the owner, and a yes goes on without a new revision")
def _():
    to("rtl"); f = T / "docs/blocks/uart/issues.md"; W["rtl"] = [lambda b: (f.parent.mkdir(parents=True, exist_ok=True), f.write_text("- SPEC-9 [open] (2026-01-01): port a clashes; rename it\n"), 1)[2]]
    assert go() == (0, "rtl") and st("sign") == "wait" and "1 question from agents about" in o.choose("uart", o.settings("uart"), o.load("uart"))[1] and st("rtl") == "blocked"
    f.write_text(f.read_text().replace("[open]", "[fixed]")); assert st("sign") == "wait"  # an agent cannot settle it by writing that it is settled
    o.approve("uart", "sign"); assert st("sign") == "done" and lock.load()["uart"]["readings"] == ["SPEC-9"]; assert lock.rev("uart") == 1 and st("arch") == "done" and go() == (0, "rtl verif G1")
@test("after signing: architecture only, then waits; rtl is not started")
def _(): block(); go(); sign(); assert go() == (0, "arch") and st("arch") == "wait" and st("rtl") == "blocked"
@test("after approval: rtl, then tests, then the gate, then waits")
def _(): to("rtl"); assert go() == (0, "rtl verif G1") and st("verify") == "wait"
@test("full run to the end, with every approval")
def _(): to("rtl"); go(); o.approve("uart", "verify"); assert go() == (0, "G2 pd G3"); o.approve("uart", "pd"); assert go() == (0, "docs") and go() == (0, "")
@test("hands-off owner: ask = [] stops only for the signature")
def _(): block(flow="ask = []"); go(); sign(); assert go() == (0, "arch rtl verif G1 G2 pd G3 docs")
@test("stop_after and --upto both hold; the tighter one wins")
def _(): to("rtl", flow='stop_after = "rtl"'); assert go(upto="verify") == (0, "rtl"); assert go() == (0, "")
@test("--upto never skips an approval that is still open")
def _(): block(); go(); sign(); go(); assert go(upto="verify") == (0, "")
@test("--once does one step")
def _(): to("rtl"); assert go(once=True) == (0, "rtl") and go(once=True) == (0, "verif")
@test("with_rtl: tests can start while rtl is still waiting for a person")
def _(): to("rtl", flow='verif = "with_rtl"\nask = ["arch","rtl"]'); assert go() == (0, "rtl verif") and st("rtl") == "wait" and st("verify") == "blocked"
@test("a skipped stage lets the next one run")
def _(): to("rtl", flow='skip = ["pd", "docs"]\nask = ["arch"]'); assert go() == (0, "rtl verif G1 G2") and go() == (0, "")
@test("a left out stage says so from the start, and what follows it still waits for the work before it")
def _(): to("rtl", flow='skip = ["pd"]\nask = ["arch"]'); assert st("pd") == "skip" and st("docs") == "blocked" and go() == (0, "rtl verif G1 G2 docs")
@test("typo in flow.toml is an error, not a missing stop point")
def _():
    for bad in ('ask = ["arhc"]', 'asks = []', 'skip = ["sign"]', 'stop_after = "x"', 'verif = "x"', 'max_rounds = 0', 'ask = ['): block(flow=bad); refused(o.go, "uart", None, False)
@test("a requirement without a test goes to verif")
def _(): to("rtl"); G["G1"] = [(1, {"trace": 1, "sim": 0})]; assert go() == (0, "rtl verif G1 verif G1")
@test("weak tests go to verif, not rtl")
def _(): to("rtl"); G["G1"] = [(1, {"mutation": 1, "sim": 0})]; assert go() == (0, "rtl verif G1 verif G1")
@test("lint failure goes straight to rtl, no triage")
def _(): to("rtl"); G["G1"] = [(1, {"lint": 1})]; assert go() == (0, "rtl verif G1 rtl G1")
def files(kind):
    def f(b): p = T / "docs/blocks/uart/issues.md"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(f"- {kind}-1 [open] (2026-12-21): x\n"); return 0
    return f
@test("a failing test is triaged first: test's fault goes to verif")
def _(): to("rtl"); W["triage"] = files("VERIF"); G["G1"] = [(1, {"sim": 1})]; assert go() == (0, "rtl verif G1 triage verif G1")
@test("a failing test is triaged first: spec's fault goes to a person")
def _(): to("rtl"); W["triage"] = files("SPEC"); G["G1"] = [(1, {"sim": 1})]; assert go() == (1, "rtl verif G1 triage")
@test("a changed locked file goes to a person, no model called")
def _(): to("rtl"); G["G1"] = [(1, {"lock": 1})]; assert go() == (1, "rtl verif G1")
@test("endless failure stops after max_rounds, and stays stopped")
def _(): to("rtl"); G["G1"] = (1, {"lint": 1}); assert go() == (1, "rtl verif G1 rtl G1 rtl G1") and st("verify") == "stuck" and go() == (1, "")
@test("retry allows more rounds; a person's fix is judged without calling a model")
def _():
    (D / "uart/rtl/t.sv").write_text("fixed by hand"); G.clear(); assert go() == (0, "G1") and st("verify") == "wait"
    to("rtl"); G["G1"] = (1, {"lint": 1}); go(); o.retry("uart"); assert go()[1].count("rtl") == 2
@test("a role that keeps failing or filling up stops too")
def _():
    for code in (1, 3): to("rtl"); W["rtl"] = code; assert go() == (1, "rtl rtl rtl")
@test("no worker or a missing tool is an error, and not counted as a round")
def _(): to("rtl"); W["rtl"] = 2; assert go() == (2, "rtl") and "rtl" not in o.load("uart"); W.clear(); G["G1"] = (2, {}); assert go() == (2, "rtl verif G1") and st("verify") == "ready"
@test("a gate that dies without a verdict is an error, even if an old verdict exists")
def _():
    append_jsonl(T / "runs/gates.jsonl", {"block": "uart", "gate": "G1", "checks": {"lint": 1}}); real = o.child
    o.child = lambda *a, **k: 1
    try: assert real_gate("G1", "uart") == (2, {})
    finally: o.child = real
@test("a role that claims success but leaves nothing has failed")
def _(): block(flow="max_rounds = 1"); W["spec"] = 0; assert go() == (1, "spec"); block(); go(); sign(); W["arch"] = [0]; assert go() == (0, "arch arch")
@test("skipped checks wait for a person, in G1 and in pd, and do not loop")
def _():
    to("rtl", flow="ask = [\"arch\"]"); G["G1"] = (3, {}); go(); assert st("verify") == "wait"; refused(o.approve, "uart", "verify", has="say why"); o.approve("uart", "verify", "no formal here"); G["G3"] = (3, {}); assert go() == (0, "G2 pd G3") and go() == (0, "")
@test("gate that checked nothing at all is never progress")
def _(): to("rtl"); G["G1"] = (4, {}); assert go()[0] == 2
@test("spec edited after rtl: everything after it is due, and it must be signed again")
def _(): to("rtl"); go(); (D / "uart/spec.md").write_text("spec 2"); assert st("spec") == "ready" and st("rtl") == "blocked" and st("verify") == "blocked"
@test("spec edit was cosmetic: the person keeps the contract, architecture and rtl")
def _():
    to("rtl"); go(); (D / "uart/spec.md").write_text("spec 2"); o.approve("uart", "spec"); sign(); assert go() == (0, "G1") and lock.rev("uart") == 2
@test("git on Windows rewriting line endings changes nothing")
def _():
    to("rtl"); (D / "uart/spec.md").write_bytes(b"spec\nmore\n"); o.approve("uart", "spec"); sign(); go()
    for f in [*D.rglob("*.*"), *(T / "docs/adr").iterdir()]: f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))
    assert st("sign") == "done" and st("verify") == "wait" and lock.check("uart") == 0
@test("a killed job is not a round, and a failed one still gets shown what changed")
def _():
    to("rtl"); go(); (D / "uart/spec.md").write_text("spec\nmore"); go(); sign(); o.approve("uart", "arch"); rec = lambda: o.load("uart")["rtl"]
    assert lock.rev("uart") == 2 and rec()["rev"] == 1
    W["rtl"] = [-9]; assert go()[0] == 2 and rec().get("tries", 0) == 0 and st("rtl") == "ready"
    W["rtl"] = [1]; go(once=True); assert rec()["rev"] == 1 and rec()["tries"] == 1
    go(once=True); assert rec()["rev"] == 2 and st("rtl") == "done"
@test("a rule that only moved to another line does not show up as changed")
def _():
    path = D / "uart/contract.json"; to("rtl"); data = json.loads(path.read_text()); before = lock.rev("uart")
    path.write_text(json.dumps(data | {"rules": [{"id": "R1", "spec_line": 4, "text": "x"}]})); o.approve("uart", "sign")
    path.write_text(json.dumps(data | {"rules": [{"id": "R1", "spec_line": 9, "text": "x"}]}))
    assert lock.changes("uart", before + 1, ("contract.json",)) == ""
@test("a changed limit: architecture looks again, rtl and tests stay")
def _():
    to("rtl"); go(); f = D / "uart/constraints.toml"; f.write_text(f.read_text() + "[synth]\nmax_cells = 9\n"); c = D / "uart/contract.json"
    W["spec"] = lambda b: c.write_text(json.dumps(json.loads(c.read_text()) | {"ppa": 9})) * 0; W["arch"] = 0; assert go() == (0, "spec"); sign(); assert go() == (0, "arch")
    o.approve("uart", "arch"); assert go() == (0, "G1")
@test("changed behaviour: everything is redone, and a person may still keep a part")
def _():
    to("rtl"); go(); o.change("uart", "", "must also blink"); assert "blink" in (D / "uart/spec.md").read_text() and go() == (0, "spec"); sign(); assert go() == (0, "arch")
    o.approve("uart", "arch"); assert st("rtl") == "ready"; o.approve("uart", "rtl"); assert go() == (0, "verif G1")
    assert "CHG-1 [fixed]" in (T / "docs/blocks/uart/changes.md").read_text() and "blink" in lock.changes("uart", 1, ("contract.json",), 2)
@test("change requests: words pile up, a new file warns about lost ones, nonsense is refused")
def _():
    to("rtl"); o.change("uart", "", "one"); o.change("uart", "", "two"); t = (D / "uart/spec.md").read_text(); assert t.count("## Changes") == 1 and "CHG-2" in t
    n = T / "new.md"; n.write_text("brand new, keeps CHG-1\n"); o.change("uart", str(n), ""); assert (D / "uart/spec.md").read_text() == n.read_text()
    refused(o.change, "uart", str(n), "", has="same as"); refused(o.change, "uart", "", " ", has="give the new spec"); refused(o.change, "uart", "nope.md", "x", has="no spec file")
    n.write_bytes(b"%PDF\0\xff"); refused(o.change, "uart", str(n), "", has="not a text file"); n.write_bytes("\ufeffa\r\nb".encode()); o.change("uart", str(n), ""); assert (D / "uart/spec.md").read_bytes() == b"a\nb"
    (D / "uart/flow.toml").write_text('owner = ["ben"]'); refused(o.change, "uart", "", "x", has="belongs to ben")
@test("a job cut off at any point is due again, and its rounds are kept")
def _():
    to("rtl"); o.record("uart", "rtl", {"running": True, "tries": 1, "inputs": o.inputs("uart", "rtl")}); assert st("rtl") == "ready" and "carries on" in o.survey("uart", o.settings("uart"), o.load("uart"))["rtl"][1]
    (D / "uart/rtl/half.sv").write_text("half"); W["rtl"] = [1, 1]; assert go() == (1, "rtl rtl") and st("rtl") == "stuck"
@test("stop while working: this job counts as unfinished; stop after: it counts")
def _():
    def now(b): raise o.Stopped
    to("rtl"); W["rtl"] = [now]; assert go() == (0, "rtl") and o.load("uart")["rtl"]["running"]; assert go() == (0, "rtl verif G1")
    to("rtl"); W["rtl"] = [lambda b: o.STOP.write_text("after") and None]; assert go() == (0, "rtl") and st("rtl") == "done"; assert go() == (0, "verif G1")
@test("no stage named: the one that waits; none waiting is an error")
def _(): block(); go(); o.approve("uart"); assert lock.rev("uart") == 1; go(); o.approve("uart"); assert st("arch") == "done"; refused(o.approve, "uart", has="not waiting"); refused(o.reject, "uart", None, "x", has="not waiting")
@test("reject at the signature redoes the contract")
def _(): block(); go(); o.reject("uart", None, "wrong clock"); assert go() == (0, "spec")
@test("a gate result can never be carried over to changed files")
def _(): to("rtl"); go(); (D / "uart/rtl/t.sv").write_text("x"); assert st("verify") == "ready"; refused(o.approve, "uart", "verify", has="not waiting")
@test("architecture changed later: rtl is due again")
def _(): to("rtl"); go(); (T / "docs/adr/0001-uart-shape.md").write_text("new"); assert st("rtl") == "ready"
@test("fifo's architecture is not confused with fifo-async's")
def _(): block(); block("uart-lite"); (T / "docs/adr/0002-uart-lite-x.md").write_text("x"); assert not o.produced("uart", "arch") and o.produced("uart-lite", "arch")
@test("rtl written by a person is kept until they say otherwise")
def _(): to("rtl"); (D / "uart/rtl/mine.sv").write_text("m"); assert go() == (0, "") and st("rtl") == "wait"; o.approve("uart", "rtl"); assert go() == (0, "verif G1")
@test("reject redoes the work and files the reason; ids do not collide")
def _():
    to("arch"); o.reject("uart", "arch", "too\nbig"); o.reject("uart", "spec", "again"); t = (T / "docs/blocks/uart/issues.md").read_text()
    assert "SPEC-1 [open]" in t and "ana rejected arch: too big" in t and "SPEC-2" in t
@test("a rejection does not ask for a new signature, and is closed when the new version is accepted")
def _():
    to("arch"); o.reject("uart", "arch", "too big"); assert st("sign") == "done" and go() == (0, "arch") and st("arch") == "wait"
    o.approve("uart", "arch"); assert "SPEC-1 [fixed]" in (T / "docs/blocks/uart/issues.md").read_text() and go() == (0, "rtl verif G1")
@test("reject verify redoes the tests, not just the gate")
def _(): to("rtl"); go(); o.reject("uart", "verify", "no reset test"); assert go() == (0, "verif G1"); refused(o.reject, "uart", "pd", "x"); refused(o.reject, "uart", "verify", " ")
@test("budget: stops before the next model call, gates still run, silent workers count")
def _():
    to("rtl", flow="budget_tokens = 1000"); log_run({"block": "uart", "input_tokens": None, "prompt_chars": 4000}); assert go() == (0, "")
    to("rtl", flow="budget_tokens = 1000"); go(upto="tests"); log_run({"block": "uart", "input_tokens": 900, "output_tokens": 200}); G["G1"] = (1, {"lint": 1}); assert go() == (1, "G1")
    to("rtl", flow="budget_tokens = 1000"); log_run({"block": "fifo", "input_tokens": 9999}); assert go()[1] == "rtl verif G1"
@test("only the owner may run or approve; anyone may look")
def _(): block(flow='owner = ["ben"]'); refused(o.go, "uart", None, False, has="belongs to ben"); refused(o.retry, "uart"); assert o.show(["uart"]) == 0
@test("an agent cannot start or approve work")
def _():
    to("arch"); os.environ["AGENTFLOW_ROLE"] = "rtl"
    try: [refused(f, *a, has="only a person") for f, a in ((o.go, ("uart", None, False)), (o.approve, ("uart", "arch")), (o.reject, ("uart", "arch", "x")), (o.retry, ("uart",)))]
    finally: del os.environ["AGENTFLOW_ROLE"]
@test("approval given while a run is active is not lost")
def _(): to("rtl", flow='verif = "with_rtl"\nask = ["arch", "rtl"]'); go(upto="rtl"); W["verif"] = lambda b: o.approve("uart", "rtl") or None; go(); assert st("rtl") == "done" and st("tests") == "done"
@test("second make go in the same folder is refused")
def _(): to("rtl"); W["rtl"] = lambda b: refused(o.go, "uart", None, False, has="another make go") and None; assert go()[0] == 0
@test("merge conflict in the state file is reported, and other blocks still show")
def _(): block(); block("spi"); o.STATE.mkdir(exist_ok=True); (o.STATE / "uart.json").write_text("<<<<<<< HEAD\n{}"); refused(o.load, "uart", has="merge"); assert o.show(["spi", "uart"]) == 2
@test("a subsystem waits for its child blocks, and uses the integrator")
def _():
    to("rtl", design='children = ["spi"]\n'); block("spi"); assert go() == (0, "") and st("rtl") == "blocked"
    go("spi"); sign("spi"); go("spi"); o.approve("spi", "arch"); go("spi"); o.approve("spi", "verify"); assert go() == (0, "integrator verif G1")
@test("blocks that contain each other are an error")
def _(): to("rtl", design='children = ["spi"]\n'); block("spi", design='children = ["uart"]\n', flow="ask = []"); go("spi"); sign("spi"); refused(o.go, "spi", None, False, has="loop")
@test("a neighbour that changes its ports: this block's owner is asked whether it still fits, then work goes on")
def _():
    ports = lambda blk, *names: (D / blk / "contract.json").write_text(json.dumps({"ports": [{"name": n, "dir": "in", "width": 1} for n in names]}))
    block(design='neighbours = ["spi"]\n'); block("spi"); W["spec"] = lambda b: ports(b.name, "a") * 0
    go(); sign(); go("spi"); sign("spi"); assert lock.load()["uart"]["neighbours"] == {"spi": {"rev": 0, "ports": None}} and st("sign") == "done"
    ports("spi", "a", "b"); sign("spi"); assert st("sign") == "wait" and "spi changed its ports" in o.sign_note("uart") and '"b"' in lock.changes("spi", 1, ("contract.json",), 2)
    rev = lock.rev("uart"); o.approve("uart", "sign"); assert st("sign") == "done" and lock.rev("uart") == rev
shutil.rmtree(T, ignore_errors=True); print("orchestrator tests ok")
