"""Use this tool in any repo. Never overwrites a file that is already there.

Usage: python3 <tool>/flow/init.py project [dir]    make a folder an agentflow project
       make new BLK=<name> SPEC=<file>              add a block to it, starting from a spec
       make team [LEAD=@github-name]                share it: several people, one git remote (REMOTE=origin)
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from orchestrate import read_spec  # noqa: E402
import team as shared  # noqa: E402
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
    link = ("-include .agentflow.mk\n$(if $(AGENTFLOW),,$(error once per copy of this project, run: python3 <agentflow folder>/flow/init.py project .))\n"
            "include $(AGENTFLOW)/Makefile\n")
    theirs = root / "Makefile"
    if theirs.exists() and "AGENTFLOW" not in theirs.read_text(encoding="utf-8"):
        put(root / "agentflow.mk", link)
        print("  you have a Makefile already, so use: make -f agentflow.mk <command>")
    else:
        put(theirs, link)
    # Where the tool is differs per person, so this one stays out of git.
    (root / ".agentflow.mk").write_text(f"AGENTFLOW := {os.path.relpath(TOOL, root)}\n", encoding="utf-8")
    ends = root / ".gitattributes"  # git on Windows would rewrite every line ending, and git in WSL then sees every file as changed
    if not re.search(r"(?m)^\*\s.*\beol=", old := ends.read_text(encoding="utf-8") if ends.is_file() else ""):
        ends.write_text(f"* text=auto eol=lf\n{old}", encoding="utf-8", newline="\n")
    ignore = root / ".gitignore"
    have = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
    want = [x for x in (HERE / "gitignore").read_text(encoding="utf-8").splitlines() if x and x not in have]
    ignore.write_text("\n".join(have + want) + "\n", encoding="utf-8", newline="\n")
    put(root / "AGENTS.md", (HERE / "AGENTS.md").read_text(encoding="utf-8"))
    put(root / "CLAUDE.md", "@AGENTS.md\n")
    put(root / ".claude" / "settings.json", (HERE / "settings.json").read_text(encoding="utf-8"))
    for lessons in sorted((TOOL / "memory").glob("*.md")):
        put(root / "memory" / lessons.name, lessons.read_text(encoding="utf-8"))
    for folder in ("designs", "docs/adr", "docs/blocks", "memory", "runs"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    if str(root).startswith("/mnt/"):
        print("  tip: everything runs about 20 times faster on WSL's own disk (a folder under ~) than on a Windows drive")
    print("next: make" if any((root / "designs").iterdir()) else "next: write a spec, then make new BLK=<name> SPEC=<file>")
    return PASS


def new(blk: str, spec: str) -> int:
    if not re.fullmatch(r"[a-z][a-z0-9]*([-_][a-z0-9]+)*", blk):
        raise FlowError(f"block name {blk!r}: use lower case letters, digits, - and _, starting with a letter")
    text = read_spec(spec)
    base = ROOT / "designs" / blk
    if shared.remote():
        shared.sync()  # someone may have made it already
    if base.exists():
        raise FlowError(f"designs/{blk} already exists")
    shared.hold(blk)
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
    print(f"check designs/{blk}/constraints.toml (top module, parameters, limits) and flow.toml (who decides, when to stop), then: make go BLK={blk}")
    return PASS


def team(remote: str, lead: str) -> int:
    """Everything a shared project needs, as files to commit. GitHub's own settings stay with the person who owns the repository."""
    if remote not in shared.git("remote").splitlines():
        raise FlowError(f"no git remote called {remote}. Make an empty repository on GitHub, then: git remote add {remote} <its address>")
    if lead and not re.fullmatch(r"@[\w-]+(/[\w.-]+)?", lead):
        raise FlowError("LEAD is a GitHub name: LEAD=@name or LEAD=@organisation/team")
    here, conf = shared.branch(), ROOT / "agentflow.toml"
    text = conf.read_text(encoding="utf-8")
    if not re.search(r"(?m)^team\s*=", text):  # first, so that it never lands inside a [table]
        conf.write_text(f'team = "{remote}"    # the git remote everybody here shares; take this line out to work alone\n{text}', encoding="utf-8", newline="\n")
    top, prefix = Path(shared.git("rev-parse", "--show-toplevel")), shared.git("rev-parse", "--show-prefix")
    asked = lambda *a: subprocess.run(["git", *a], cwd=TOOL, capture_output=True, text=True).stdout.strip()  # noqa: E731
    tool = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(\.git)?/?$", asked("remote", "get-url", "origin"))
    flow, commit = top / ".github" / "workflows" / "agentflow.yml", asked("rev-parse", "HEAD") or "main"
    before = flow.read_text(encoding="utf-8") if flow.is_file() else ""
    if not before:
        put(flow, (HERE / "workflow.yml").read_text(encoding="utf-8").replace("{branch}", here)
            .replace("{tool}", tool[1] if tool else "OWNER/REPOSITORY-OF-AGENTFLOW").replace("{commit}", commit).replace("{prefix}", prefix))
    moved = re.sub(r"(?m)^(\s*ref: )[0-9a-f]{40}\b", rf"\g<1>{commit}", before)
    if moved != before:
        flow.write_text(moved, encoding="utf-8", newline="\n")
        print(f"  this project now uses agentflow {commit[:7]}, the one you have; push it, and make tells the others")
    if (ROOT / "AGENTS.md").is_file() and (ROOT / "AGENTS.md").read_text(encoding="utf-8") != (HERE / "AGENTS.md").read_text(encoding="utf-8"):
        print(f"  AGENTS.md is not the one this version comes with; compare it with {HERE / 'AGENTS.md'}")
    if lead:
        put(top / ".github" / "CODEOWNERS", (HERE / "CODEOWNERS").read_text(encoding="utf-8").replace("{prefix}", prefix).replace("{lead}", lead))
    if before and shared.sha(f"refs/remotes/{remote}/{here}"):
        print("already shared. Commit and push what changed: git status")
        return PASS
    if not tool:
        print("  fill in where agentflow itself lives in .github/workflows/agentflow.yml")
    print(f"""shared through {remote}. Then:
  1. commit it all and push: git add -A && git commit -m "Share this project" && git push -u {remote} {here}
  2. the others, once each: git clone, then in the copy: python3 <agentflow folder>/flow/init.py project .
  3. to have every change looked at first, protect {here} on GitHub: pull requests only, the check "recheck" must pass"""
          + (f", review from code owners.\n     Signed contracts, stop points and owners then need {lead}" if lead else ""))
    return PASS


def main() -> int:
    match sys.argv[1:]:
        case ["project"]: return project(Path.cwd())
        case ["project", where]: return project(Path(where).resolve())
        case ["new", blk, spec]: return new(blk, spec)
        case ["team", remote, lead]: return team(remote, lead)
    print(__doc__)
    return ERROR


if __name__ == "__main__":
    main_guard(main)
