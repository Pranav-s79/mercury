"""What a person reads. Both are put together by script from the tools' own records; no agent writes a word of them.

  make review BLK=x    what you are being asked to decide right now, with what you need to decide it
  make report BLK=x    the sign-off page, docs/signoff/<blk>.md: READY, or what is missing. Exit 0 or 1
"""
import datetime
import difflib
import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lock  # noqa: E402
import orchestrate as o  # noqa: E402
import sim  # noqa: E402
import team  # noqa: E402
from common import ERROR, FAIL, PASS, ROOT, TOOL, block_dir, main_guard  # noqa: E402

GATE_OF = {"verify": "G1", "synth": "G2", "pd": "G3"}


def entries(blk: str, name: str, state: str = "") -> list[str]:
    """Ledger entries, first line only; state: only those marked [open] and so on."""
    path = ROOT / "docs" / "blocks" / blk / name
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return [x for x in lines if re.match(r"- [A-Z]+-\d+ ", x) and (not state or f"[{state}]" in x[:20])]


def metrics(blk: str) -> dict:
    path = ROOT / "docs" / "blocks" / blk / "metrics.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def requirements(blk: str) -> list[str]:
    have = sim.covered(blk)
    return ["| Requirement | What it says | Checked by |", "| --- | --- | --- |"] + [
        f"| {r['id']} | {str(r['text']).replace('|', '/')} | {', '.join(have.get(r['id'], [])) or '**nothing**'} |"
        for r in sim.contract(blk).get("rules") or [] if isinstance(r, dict) and "id" in r and "text" in r]


def limits(blk: str) -> str:
    """The numbers the block is judged by, and which of them nobody has changed since make new."""
    now, start = o.constraints(blk), tomllib.loads((TOOL / "flow" / "templates" / "constraints.toml").read_text(encoding="utf-8"))
    out = ["Limits it will be judged by (designs/" + blk + "/constraints.toml):"]
    for part, key, what in (("sim", "params", "tested at"), ("synth", "max_cells", "most cells"), ("pd", "clock_period_ns", "clock period, ns"), ("pd", "max_area_um2", "most area, um2")):
        value = now.get(part, {}).get(key)
        text = ("; ".join(", ".join(f"{k}={v}" for k, v in p.items()) or "the default size only" for p in value or [{}])) if key == "params" else value
        out.append(f"  {what}: {text}" + ("   <- starter value, is it right for this block?" if value == start[part][key] else ""))
    return "\n".join(out)


def results(blk: str, gate: str) -> list[str]:
    m = metrics(blk).get(gate)
    if not m:
        return [f"{gate}: no result on record"]
    out = [f"{gate}: {m['result']} (" + ", ".join(f"{n} {r}" for n, r in m["checks"].items()) + f"), run {m['run']}"]
    if "mutation" in m:
        x = m["mutation"]
        out.append(f"planted bugs caught: {x['killed']} of {x['killed'] + x['survived']}"
                   + (f"; {x['equivalent']} more change nothing, by formal proof" if x["equivalent"] else "")
                   + (". So few bugs could be planted that this says little about the tests" if x["killed"] + x["survived"] < 10 else ""))
    out += [f"cells at {k}: {v['cells']}, limit {v['max_cells']}" for k, v in m.get("cells", {}).items()]
    return out


def review(blk: str) -> int:
    cfg, state = o.settings(blk), o.load(blk)
    view = o.survey(blk, cfg, state)
    waits = [s for s in view if view[s][0] in ("wait", "stuck")]
    if team.remote():
        try:
            team.fetch()
        except team.Unreachable as exc:
            print(f"note: {exc}; a newer request may be missing below\n")
    wishes = team.asks(blk) if team.remote() else []
    for a in wishes:
        print(f"=== {blk}: {a['by']} asks for a change, {a['at']}\n\n{a['why'] or 'a new spec'}\n")
        if a["text"] is not None:
            print("\n".join(difflib.unified_diff(a["base"].splitlines(), a["text"].splitlines(), "the spec they started from", "as they want it", lineterm="", n=1)) + "\n")
        print(f'yes: make change BLK={blk} ASK={a["id"]}      the contract is updated, and you sign what changed\n'
              f'no:  make reject BLK={blk} ASK={a["id"]} WHY="what they should know"\n')
    if not waits and not wishes:
        print(f"{blk}: nothing to decide; {o.choose(blk, cfg, state)[1] or 'work goes on with make go'}")
        return PASS
    for stage in waits:
        rec, adopt = state.get(stage, {}), "already there" in view[stage][1]
        print(f"=== {blk}: {stage}. {re.sub(r"[:?] make review.*", "", view[stage][1])}\n")
        if stage == "sign":
            last, c = lock.rev(blk), sim.contract(blk)
            asked = entries(blk, "changes.md", "open")
            if asked:
                print("Asked for:\n" + "\n".join(asked) + "\n")
            if o.unchanged(blk):
                print(f"The contract is as {lock.load()[blk]['signed_by']} signed it (revision {last}).\n")
            elif last and (lock.SIGNED / blk / f"rev{last}").is_dir():
                print(f"Changed since revision {last}, which {lock.load()[blk]['signed_by']} signed:\n"
                      + (lock.changes(blk, last, ("contract.json", "constraints.toml")) or "nothing in the contract or the limits; only the text of the spec") + "\n")
            else:
                print(f"Module {sim.top_of(blk)}, ports:\n" + "\n".join(f"  {p['dir']:5} {p['name']} [{p['width']}]" for p in c.get("ports", [])))
                print("\nRequirements:\n" + "\n".join(f"  {r['id']}  {r['text']}" for r in c.get("rules", [])))
                print("\n" + limits(blk) + f"\n\nAll of it, with timing and reset: designs/{blk}/contract.json\n")
            for name, (since, then, now) in (lock.moved(blk) if o.unchanged(blk) else {}).items():
                sides = [[f"{p['dir']:5} {p['name']} [{p['width']}]" for p in side] for side in (then, now)]
                rest = lock.changes(name, since, ("contract.json",), lock.rev(name), frozenset({"ports"}))
                print(f"{name}, which this block connects to, has other ports since revision {lock.rev(name)}:\n"
                      + "\n".join(f"  {x}" for x in difflib.ndiff(*sides) if x[0] in "+-")
                      + f"\n  as before: {', '.join(p['name'] for p in now if p in then) or 'none'}" + (f"\n\nWhat else changed in its contract:\n{rest}" if rest else "")
                      + f"\n\nDoes {blk} still fit?\n")
            if unclear := lock.unseen(blk):
                print("{'Agents found this wrong or unclear in it. Yes accepts what each entry proposes' if o.unchanged(blk) else 'The spec was unclear here. Signing accepts these readings'}:\n" + "\n".join(unclear) + "\n")
        elif stage == "arch":
            print("\n\n".join(f.read_text(encoding="utf-8").strip() for f in o.matches(blk, ["ADR"])) + "\n")
        elif stage in GATE_OF and not adopt:
            print("\n".join(results(blk, GATE_OF[stage])) + "\n")
            if stage == "verify":
                print("\n".join(requirements(blk)) + "\n")
        else:
            print("Files: " + ", ".join(f.relative_to(ROOT).as_posix() for f in o.matches(blk, o.STAGES[stage][3])) + "\n")
        issues = [x for x in entries(blk, "issues.md", "open") if not x.startswith("- SPEC-")]
        if issues and stage != "sign":
            print("Open issues:\n" + "\n".join(issues) + "\n")
        if view[stage][0] == "stuck":
            print(f"when you have changed something: make retry BLK={blk}\n")
            continue
        why = ' WHY="why the skipped checks are acceptable"' if rec.get("result") == o.INCONCLUSIVE else ""
        if stage == "sign" and o.unchanged(blk) and not lock.unseen(blk):  # only a neighbour moved
            print(f'yes, it still fits: make approve BLK={blk} STAGE=sign\nno:                 make change BLK={blk} WHY="what has to change in {blk}"\n')
            continue
        print(f'yes: make approve BLK={blk} STAGE={stage}{why}\nno:  make reject BLK={blk} STAGE={stage} WHY="what is wrong"\n')
    return PASS


def report(blk: str) -> int:
    cfg, state = o.settings(blk), o.load(blk)
    view, locked = o.survey(blk, cfg, state), lock.load().get(blk, {})
    todo = [f"{s}: {status}{', ' + note if note else ''}" for s, (status, note) in view.items() if status not in ("done", "skip")]
    todo += [f"open: {x[2:]}" for name in ("issues.md", "changes.md") for x in entries(blk, name, "open")]
    left_out = [s for s in view if view[s][0] == "skip"]
    ready = "READY" + (f", without {', '.join(left_out)}" if left_out else "") if not todo else "NOT READY"
    out = [f"# {blk}: {ready}", "", f"Written by `make report` on {datetime.date.today()}. Do not edit; run it again.", ""]
    if todo:
        out += ["## Missing", "", *(f"- {x}" for x in todo), ""]
    out += ["## Contract", "", f"Revision {locked.get('rev', 0)}, signed by {locked['signed_by']} on {locked['signed_at'][:10]}."
            if locked else "Not signed.", ""]
    if beside := [f"{n} (revision {x['rev']})" for n, x in locked.get("neighbours", {}).items() if isinstance(x, dict) and x["rev"]]:
        out += [f"Confirmed to fit the ports of: {', '.join(beside)}.", ""]
    if read := [x for sid, x in lock.readings(blk).items() if sid in locked.get("readings", lock.readings(blk) if locked else [])]:
        out += ["Where the spec was unclear, and the reading that was signed:", *(re.sub(r" \[\w+\]", "", x, count=1) for x in read), ""]
    if entries(blk, "changes.md"):
        out += ["Changes asked for along the way:", *entries(blk, "changes.md"), ""]
    out += ["## Requirements", "", *requirements(blk), "", "## Checks", ""]
    for stage, gate in GATE_OF.items():
        out += [f"- {x}" for x in (results(blk, gate) if stage not in left_out else [f"{gate}: left out in flow.toml"])]
    if notes := [x for x in entries(blk, "issues.md") if x.startswith("- VERIF-")]:
        out += ["", "Notes from the test writer:", *notes]
    said = [f"- {s}: {r['approved_by']}, {r.get('approved_at', 'date not kept')}" + (f". Accepted with checks skipped: {r['why']}" if r.get("result") == o.INCONCLUSIVE
            and r.get("why") else f". {r['why']}" if r.get("why") else "") for s, r in ((s, state.get(s, {})) for s in view) if r.get("approved_by") and view[s][0] == "done"]
    out += ["", "## Accepted by a person", "", *(said or ["- nothing yet"]), "", "## Design decisions", "",
            *(entries(blk, "decisions.md") or ["- none"]), ""]
    # Looking at someone else's block must not leave a changed file that gets in the way of theirs.
    path = (ROOT / "docs" / "signoff" if not team.remote() or team.mine(blk) else ROOT / "runs" / "signoff") / f"{blk}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    print("\n".join([out[0], *(f"- {x}" for x in todo), f"full page: {path.relative_to(ROOT).as_posix()}"]))
    return FAIL if todo else PASS


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("review", "report"):
        print(__doc__)
        return ERROR
    block_dir(sys.argv[2])
    return (review if sys.argv[1] == "review" else report)(sys.argv[2])


if __name__ == "__main__":
    main_guard(main)
