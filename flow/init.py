"""Use this tool in any repo. Never overwrites a file that is already there.

Usage: python3 <tool>/flow/init.py project [dir]    make a folder an agentflow project
       make new BLK=<name> SPEC=<file>              add a block to it, starting from a spec
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from orchestrate import read_spec  # noqa: E402
from common import ERROR, PASS, ROOT, TOOL, FlowError, main_guard  # noqa: E402

HERE = TOOL / "flow" / "templates"


def put(path: Path, text: str) -> None:
    if path.exists():
        print(f"  kept    {path.name} (already there)")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  created {path.name}")


def project(root: Path) -> int:
    if root == TOOL:
        raise FlowError("this is the tool itself; give the folder of your project")
    root.mkdir(parents=True, exist_ok=True)
    print(f"agentflow project in {root}")
    if subprocess.run(["git", "rev-parse"], cwd=root, capture_output=True).returncode:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    put(root / "agentflow.toml", (HERE / "agentflow.toml").read_text(encoding="utf-8"))
    link = "-include .agentflow.mk\ninclude $(AGENTFLOW)/Makefile\n"
    theirs = root / "Makefile"
    if theirs.exists() and "AGENTFLOW" not in theirs.read_text(encoding="utf-8"):
        put(root / "agentflow.mk", link)
        print("  you have a Makefile already, so use: make -f agentflow.mk <command>")
    else:
        put(theirs, link)
    # Where the tool is differs per person, so this one stays out of git.
    (root / ".agentflow.mk").write_text(f"AGENTFLOW := {os.path.relpath(TOOL, root)}\n", encoding="utf-8")
    ignore = root / ".gitignore"
    have = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
    want = [x for x in (HERE / "gitignore").read_text(encoding="utf-8").splitlines() if x and x not in have]
    ignore.write_text("\n".join(have + want) + "\n", encoding="utf-8", newline="\n")
    put(root / "AGENTS.md", (HERE / "AGENTS.md").read_text(encoding="utf-8"))
    put(root / "CLAUDE.md", "@AGENTS.md\n")
    put(root / ".claude" / "settings.json", (HERE / "settings.json").read_text(encoding="utf-8"))
    for lessons in sorted((TOOL / "memory").glob("*.md")):
        put(root / "memory" / lessons.name, lessons.read_text(encoding="utf-8"))
    for folder in ("designs", "docs/adr", "docs/blocks", "runs"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    if str(root).startswith("/mnt/"):
        print("  tip: everything runs about 20 times faster on WSL's own disk (a folder under ~) than on a Windows drive")
    print("next: write a spec, then make new BLK=<name> SPEC=<file>")
    return PASS


def new(blk: str, spec: str) -> int:
    if not re.fullmatch(r"[a-z][a-z0-9]*([-_][a-z0-9]+)*", blk):
        raise FlowError(f"block name {blk!r}: use lower case letters, digits, - and _, starting with a letter")
    text = read_spec(spec)
    base = ROOT / "designs" / blk
    if base.exists():
        raise FlowError(f"designs/{blk} already exists")
    for folder in ("rtl", "tb/public", "sva", "ref", "pd"):
        (base / folder).mkdir(parents=True)
        (base / folder / ".gitkeep").touch()
    (base / "spec.md").write_text(text, encoding="utf-8", newline="\n")
    top = blk.replace("-", "_")
    put(base / "constraints.toml", (HERE / "constraints.toml").read_text(encoding="utf-8").replace("{top}", top))
    put(base / "contract.json", json.dumps({"block": blk, "top": top, "status": "stub: the spec role fills this in"}, indent=1) + "\n")
    put(base / "flow.toml", (HERE / "flow.toml").read_text(encoding="utf-8"))
    led = ROOT / "docs" / "blocks" / blk
    put(led / "decisions.md", f"# {blk} decisions\n")
    put(led / "issues.md", f"# {blk} issues\n")
    put(led / "metrics.json", "{}\n")
    print(f"check designs/{blk}/constraints.toml (top module, parameters, limits), then: make next")
    return PASS


def main() -> int:
    match sys.argv[1:]:
        case ["project"]: return project(Path.cwd())
        case ["project", where]: return project(Path(where).resolve())
        case ["new", blk, spec]: return new(blk, spec)
    print(__doc__)
    return ERROR


if __name__ == "__main__":
    main_guard(main)
