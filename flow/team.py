"""Several people in one project. Off until agentflow.toml says team = "origin", the git remote they share (make team).

  make take  BLK=x     reserve a block; go, approve and the rest do it by themselves. WHY="..." takes it over from someone
  make share BLK=x     commit the block's files, merge what others shared, push, and let go of it (KEEP=1 holds on to it)
  make sync            get what others shared
One person works on a block at a time; different people work on different blocks. Who has it is a small commit under
refs/agentflow/blocks/ in the shared repository. Each one builds on the one before, so when two people take a block at the
same moment the server lets one of them win, and whoever lost a block can no longer push over the new holder's work.
A change asked for while someone else has the block waits under refs/agentflow/asks/ and reaches them between two jobs. From a
named owner of the block it goes in; from anybody else it waits for the holder's yes or no.
"""
import datetime
import json
import os
import re
import secrets
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PASS, ROOT, FlowError, agent_env, held, main_guard, person  # noqa: E402

BLOCKS, ASKS = "refs/agentflow/blocks/", "refs/agentflow/asks/"
MINE = "refs/worktree/agentflow/"  # what this folder holds; never pushed, and separate for each git worktree
NEXT = "refs/worktree/agentflow-next/"  # written before a push, so a push that worked and was never heard of again is still known as ours


class Unreachable(FlowError):
    """The shared repository did not answer."""


# ---------------------------------------------------------------- git
def run(*args: str, stdin: str | None = None, limit: int | None = 120) -> subprocess.CompletedProcess:
    env = os.environ | {"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}  # never wait for a password nobody can see
    try:
        return subprocess.run(["git", *args], cwd=ROOT, env=env, input=stdin, stdin=subprocess.DEVNULL if stdin is None else None,
                              capture_output=True, text=True, errors="replace", timeout=limit)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "no answer in time")


def git(*args: str, stdin: str | None = None, limit: int | None = 120) -> str:
    done = run(*args, stdin=stdin, limit=limit)
    if done.returncode:
        raise FlowError(f"git {args[0]} failed: {(done.stderr or done.stdout).strip()[-600:]}")
    return done.stdout.strip()


def remote() -> str:
    """The shared remote, or "" when nobody shares this project."""
    path = ROOT / "agentflow.toml"
    name = tomllib.loads(path.read_text(encoding="utf-8")).get("team", "") if path.is_file() else ""
    # Only the name of a remote this person set up: an address from a project file could make git run a command.
    if name and name not in git("remote").splitlines():
        raise FlowError(f'agentflow.toml says team = "{name}", and this copy has no git remote with that name; see git remote -v')
    return name


def branch(must: bool = True) -> str:
    name = run("symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
    if must and not name:
        raise FlowError("you are not on a branch; git switch to one first")
    return name


def sha(ref: str) -> str:
    return run("rev-parse", "-q", "--verify", f"{ref}^{{commit}}").stdout.strip()


def inside(old: str, new: str) -> bool:
    return run("merge-base", "--is-ancestor", old, new).returncode == 0


def fetch(limit: int = 60) -> None:
    done = run("fetch", "-q", "--prune", remote(), f"+refs/heads/*:refs/remotes/{remote()}/*", "+refs/agentflow/*:refs/agentflow/*", limit=limit)
    if done.returncode:
        raise Unreachable(f"cannot reach the shared repository ({remote()}): {done.stderr.strip()[-300:]}")


def pulled(paths: list[str], before: str) -> set[str]:
    """Which of these files a git pull brought in since `before`: they are now exactly what the shared branch has."""
    if not paths or sha("HEAD") == before or not sha("@{u}"):
        return set()
    differ = {*git("diff", "--relative", "--name-only", "--no-renames", "-z", "@{u}", "--").split("\0")}
    unknown = {*git("ls-files", "-o", "-z").split("\0")}
    return {p for p in paths if p not in differ and p not in unknown}


# ---------------------------------------------------------------- who has what
def read(ref: str, fields: dict[str, str]) -> dict | None:
    """A note somebody else's machine wrote: every field is there, looks as it must, and is one line of plain text.
    None when it is not: anybody who can push can write one, and these values reach git, files and the terminal."""
    try:
        note = json.loads(git("log", "-1", "--format=%B", ref))
        return note | {k: one_line(note[k]) for k in fields} if all(re.fullmatch(form, note[k], re.S) for k, form in fields.items()) else None
    except (ValueError, KeyError, TypeError):
        return None


def one_line(text: str) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def holder(blk: str) -> dict | None:
    """The latest marker of a block: {state: taken or free, by, at, why, commit: last shared work, branch, sha}."""
    at = sha(BLOCKS + blk)
    if not at:
        return None
    note = read(at, {"state": "taken|free", "commit": "([0-9a-f]{40,64})?", "by": ".+", "at": ".+", "why": ".*", "branch": ".*"})
    if note is None:
        raise FlowError(f"the marker that says who has {blk} is damaged. Remove it, and the block is free: git push {remote()} :{BLOCKS}{blk}")
    return note | {"sha": at}


def mine(blk: str) -> bool:
    now = holder(blk)
    return bool(now) and now["state"] == "taken" and now["sha"] in (sha(MINE + blk), sha(NEXT + blk))


def elsewhere(blk: str) -> dict | None:
    """Whoever has the block, when that is not this folder."""
    try:
        fetch()
    except Unreachable as exc:
        if not mine(blk):
            raise
        print(f"note: {exc}\nyou had {blk} when last heard, so going on; make share will check")
    now = holder(blk)
    return now if now and now["state"] == "taken" and not mine(blk) else None


def told(blk: str, now: dict) -> str:
    who = "you have" if now["by"] == person() else f"{now['by']} has"
    lost = f" It was yours until then{': ' + now['why'] if now['why'] else ''}. What you wrote is still in this folder." if sha(MINE + blk) else ""
    behind = f"\n  {newest(blk, now)}" if now["commit"] and not has(blk, now["commit"]) else ""
    return (f"{who} {blk}{' in another folder or on another machine' if who == 'you have' else ''} since {now['at']}.{lost}{behind}\n"
            f'  free it: make share BLK={blk}, over there.   ask for a change: make change BLK={blk} WHY="..."\n'
            f'  if that cannot happen: make take BLK={blk} WHY="the reason"; what they have not shared is then theirs to merge')


def newest(blk: str, last: dict) -> str:
    here, commit = branch(must=False), last["commit"]
    if (up := sha(f"refs/remotes/{remote()}/{here}")) and inside(commit, up):
        where, how = f"on {here}", "make sync"
    elif last["branch"] != here:
        where, how = f"on branch {last['branch']}", f"git switch {last['branch']}, or merge its pull request and make sync"
    else:
        where, how = f"no longer on {here}, because somebody rewrote that branch", f"git merge {commit[:10]}"
    return f"the newest work on {blk}, shared by {last['by']}, is {where}, and not in yours. Get it: {how}"


def mark(blk: str, state: str, why: str = "", commit: str | None = None, push: tuple[str, ...] = (), over: str = "") -> str:
    """Put a new marker on the shared repository, together with `push` or not at all. Returns "" or what went wrong.
    commit: the newest shared work, when that changes. over: the marker of the person this knowingly replaces."""
    old = holder(blk) or {}
    # The marker may have moved since the caller looked: only build on one that is ours, free, or knowingly replaced.
    if old and old["sha"] not in (sha(MINE + blk), sha(NEXT + blk), over) and (push or old["state"] == "taken"):
        return "it changed hands a moment ago"
    note = {"id": secrets.token_hex(4), "state": state, "by": person(), "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "why": why, "commit": old.get("commit", "") if commit is None else commit, "branch": old.get("branch", "") if commit is None else branch()}
    parents = [x for p in (old.get("sha"), commit) if p for x in ("-p", p)]  # commit: keeps shared work alive when its branch goes
    new = git("commit-tree", git("mktree", stdin=""), *parents, "-m", json.dumps(note))
    git("update-ref", NEXT + blk, new)
    done = run("push", "-q", "--atomic", remote(), *push, f"{new}:{BLOCKS}{blk}", limit=600)
    if done.returncode:
        fetch()
        if sha(BLOCKS + blk) != new:  # else it arrived, and only the answer got lost
            return done.stderr.strip()[-600:] or "push failed"
    git("update-ref", BLOCKS + blk, new)
    run("update-ref", *((MINE + blk, new) if state == "taken" else ("-d", MINE + blk)))
    run("update-ref", "-d", NEXT + blk)
    return ""


def idle() -> None:
    if agent_env() or held(".orchestrate.lock"):
        raise FlowError("not while make go is at work here: it would change files under it. Do it before or after, or: make stop")


def hold(blk: str) -> None:
    """Every command that changes a block comes through here: this folder has it, gets it, or is refused."""
    if not remote():
        return
    now = elsewhere(blk)
    if now:
        raise FlowError(told(blk, now))
    if not mine(blk):
        return take(blk)
    last = holder(blk)
    if last["commit"] and not has(blk, last["commit"]):  # say, after a git switch
        raise FlowError(f"{newest(blk, last)}.\n  To go on without it: make take BLK={blk} WHY=\"the reason\"")


def take(blk: str, why: str = "") -> None:
    idle()
    if person() == "unknown":
        raise FlowError('others see who has a block; set your name first: git config --global user.name "..."')
    now = elsewhere(blk)
    if now and not why.strip():
        raise FlowError(told(blk, now))
    if mine(blk) and not why.strip():
        print(f"you already have {blk}")
        return
    merge()
    last, start = holder(blk) or {}, None
    if last.get("commit") and not has(blk, last["commit"]):
        if not why.strip():
            raise FlowError(f"{newest(blk, last)}.\n  To start without it: make take BLK={blk} WHY=\"the reason\"")
        print(f"note: you start without it, but {newest(blk, last)}")
        start = sha(f"refs/remotes/{remote()}/{branch()}")  # from here on, this branch is where the block goes on
    failed = mark(blk, "taken", one_line(why), commit=start, over=now["sha"] if now else "")
    if failed:
        now = elsewhere(blk)
        raise FlowError(told(blk, now) if now else f"could not take {blk}: {failed}")
    print(f"{blk} is yours now" + (f"; {now['by']} is told at their next command" if now else "") + f". When done, or to hand it over: make share BLK={blk}")


def has(blk: str, commit: str) -> bool:
    """This branch has that shared work, by history or (after a squashed pull request) by content."""
    return inside(commit, "HEAD") or bool(sha("HEAD")) and run("diff", "--quiet", commit, "HEAD", "--", f"designs/{blk}", f"docs/blocks/{blk}",
                                                               f"flow/state/{blk}.json").returncode == 0


# ---------------------------------------------------------------- giving and getting work
def merge() -> bool:
    """Bring in the shared version of this branch. All of it or nothing: a conflict is undone and named."""
    up = f"refs/remotes/{remote()}/{branch()}"
    if not sha(up) or sha("HEAD") and inside(up, "HEAD"):
        return False
    done = run("merge", "-q", "--no-edit", up, limit=None)
    if done.returncode:
        clash = run("diff", "--name-only", "--diff-filter=U").stdout.splitlines()
        if sha("MERGE_HEAD"):  # a clash, or a hook that said no
            git("merge", "--abort")
        raise FlowError(f"others changed the same files as you, so nothing was merged: {', '.join(clash)}\n  sort it out with: git merge {remote()}/{branch()}"
                        if clash else f"cannot bring in what others shared: {(done.stderr or done.stdout).strip()[-600:]}")
    return True


def sync() -> int:
    idle()
    if not remote():
        raise FlowError("this project is not shared yet: make team")
    fetch()
    print("up to date with the others now" if merge() else "nothing new")
    return PASS


def belongs(blk: str, path: str) -> bool:
    """A file that travels with the block. Lessons go along with whoever shares first."""
    from orchestrate import is_adr
    return path.startswith((f"designs/{blk}/", f"docs/blocks/{blk}/", f"flow/signed/{blk}/", "memory/")) or path in (
        f"docs/blocks/{blk}.md", f"docs/signoff/{blk}.md", f"flow/state/{blk}.json", f"flow/lock/{blk}.json", f"flow/log/{blk}.jsonl") \
        or path.startswith("docs/adr/") and is_adr(blk, path.removeprefix("docs/adr/"))


def commit_block(blk: str, message: str) -> list[str]:
    """Commit the block's files and nothing else. Returns what is left uncommitted."""
    prefix = git("rev-parse", "--show-prefix")
    listed = run("status", "--porcelain", "-z", "--no-renames", "--untracked-files=all").stdout.split("\0")
    changed = [x[3 + len(prefix):] for x in listed if x[3:].startswith(prefix) and x[3:]]
    ours = [p for p in changed if belongs(blk, p)]
    if ours:
        fresh = {x[3 + len(prefix):] for x in listed if x[1:2].strip()}  # git add refuses a file whose deletion is staged already
        if adding := "\0".join(p for p in ours if p in fresh):
            git("--literal-pathspecs", "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul", stdin=adding)
        git("--literal-pathspecs", "commit", "-q", "-m", message, "--pathspec-from-file=-", "--pathspec-file-nul", stdin="\0".join(ours), limit=None)
    return [p for p in changed if p not in ours]


def markers() -> list[str]:
    return [r.removeprefix(BLOCKS) for r in git("for-each-ref", "--format=%(refname)", BLOCKS).splitlines()]


def not_ours(blk: str) -> str:
    """Commits made here and shared nowhere yet can touch a block that is somebody else's by now. A push would take them along."""
    listed = lambda *a: {*git(*a, "--name-only", "--no-renames", "--relative", "-z").split("\0")}  # noqa: E731
    up = sha(f"refs/remotes/{remote()}/{branch()}")
    ours = listed("log", "--format=", "HEAD", "--not", f"--remotes={remote()}", f"--glob={BLOCKS}*")
    ours &= listed("diff", up, "HEAD") if up else ours
    for other in markers():
        files = sorted(p for p in ours if other != blk and belongs(other, p) and not p.startswith("memory/"))
        if files and not mine(other):
            now = holder(other)
            return (f"nothing was shared, because commits you made here also change {other}, which "
                    + (f"{now['by']} has: " if now["state"] == "taken" else "you have not reserved: ") + ", ".join(files[:5])
                    + (f"\n  they are yours to share again after: make take BLK={other}" if now["state"] == "free" else "")
                    + f"\n  to leave them out: put these files back as they are on {remote()}/{branch()}, and commit that")
    return ""


def share(blk: str, message: str, keep: bool) -> int:
    if not remote():
        raise FlowError("this project is not shared yet: make team")
    idle()
    hold(blk)
    left = commit_block(blk, message)
    for _ in range(8):  # someone may push another block between our look and our push
        merge()
        if not sha("HEAD"):
            raise FlowError("there is nothing to share yet")
        if wrong := not_ours(blk):
            raise FlowError(wrong)
        before, head = sha(f"refs/remotes/{remote()}/{branch()}"), sha("HEAD")
        failed = mark(blk, "taken" if keep else "free", commit=head, push=(f"HEAD:refs/heads/{branch()}",))
        if not failed:
            git("update-ref", f"refs/remotes/{remote()}/{branch()}", head)
            if not sha("@{u}"):
                run("branch", "-q", f"--set-upstream-to={remote()}/{branch()}")
            print(f"{blk} is shared on {branch()}" + ("; you still have it" if keep else " and free for the next person"))
            if left:
                print(f"not shared, because it is not part of {blk}: {', '.join(left[:8])}{' ...' if len(left) > 8 else ''}; commit it yourself if others need it")
            return PASS
        now = elsewhere(blk)  # asks the server again
        if now or not mine(blk):
            raise FlowError(told(blk, now) if now else f"{blk} was somebody else's for a moment. Your work is committed here; look at theirs with make sync, then make share again")
        if sha(f"refs/remotes/{remote()}/{branch()}") == before:
            raise FlowError(f"could not share it: {failed}\n  your work is committed here, and you still have {blk}. If {branch()} is protected, work on a branch: "
                            f"git switch -c {blk}, make share BLK={blk}, and open a pull request")
    raise FlowError("others keep pushing at the same moment; try make share again")


# ---------------------------------------------------------------- a change for a block someone else has
def ask(blk: str, why: str, spec: str | None, base: str) -> str:
    """base: the spec they changed, so that theirs can be put on top of what the block's holder wrote meanwhile."""
    aid = secrets.token_hex(3)
    tree = "".join(f"100644 blob {git('hash-object', '-w', '--stdin', stdin=text)}\t{name}\n" for name, text in (("base.md", base), ("spec.md", spec))) if spec is not None else ""
    note = {"id": aid, "by": person(), "why": why, "spec": "yes" if tree else "no",
            "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}
    new = git("commit-tree", git("mktree", stdin=tree), "-m", json.dumps(note))
    done = run("push", "-q", remote(), f"{new}:{ASKS}{blk}/{aid}")
    if done.returncode:
        fetch()
        if sha(f"{ASKS}{blk}/{aid}") != new:  # else it arrived, and only the answer got lost
            raise FlowError(f"could not send it: {done.stderr.strip()[-600:]}")
    git("update-ref", f"{ASKS}{blk}/{aid}", new)
    return aid


def asks(blk: str, refused: bool = False) -> list[dict]:
    """Changes asked for and not answered yet, oldest first; `text` is the new spec, if there is one.
    With refused: the ones that got a no, with the line that says so as `answer`."""
    path, out = f"docs/blocks/{blk}/changes.md", []
    done = (ROOT / path).read_text(encoding="utf-8") if (ROOT / path).is_file() else ""
    done += "\n" + run("show", f"{(holder(blk) or {}).get('commit') or 'HEAD'}:./{path}").stdout
    for ref in git("for-each-ref", "--format=%(refname)", f"{ASKS}{blk}/").splitlines():
        note = read(ref, {"id": re.escape(ref.rsplit("/", 1)[1]), "by": ".+", "why": ".*", "spec": "yes|no", "at": ".+"})
        texts = {n: run("show", f"{ref}:{n}.md") for n in ("base", "spec")} if note and note["spec"] == "yes" else {}
        if note is None or any(x.returncode for x in texts.values()):
            continue  # not written by this tool
        answer = next((x for x in done.splitlines() if f"(request {note['id']}" in x), "")
        if refused and "[wontfix]" in answer:
            out.append(note | {"answer": answer.split("). ", 1)[-1]})
        elif not refused and not answer:
            out.append(note | {"text": texts["spec"].stdout if texts else None, "base": texts["base"].stdout if texts else None})
    return sorted(out, key=lambda x: x["at"])


# ---------------------------------------------------------------- for make
def news(blks: list[str]) -> tuple[dict[str, str], list[str]]:
    """({block: who has it and what waits}, lines about the project)."""
    if not remote():
        return {}, []
    lines, about = [], {}
    week = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)).strftime("%Y-%m-%d")
    try:
        fetch(limit=30)
    except Unreachable as exc:
        lines.append(f"who has what is as last heard: {' '.join(str(exc).split())}")
    here = branch(must=False)
    for blk in sorted({*blks, *markers()}):
        try:
            now, text = holder(blk), []
        except FlowError as exc:
            lines.append(str(exc))
            continue
        if now and now["state"] == "taken":
            text.append("you have it" if mine(blk) else f"{now['by']} has it since {now['at']}")
        if now and now["commit"] and not has(blk, now["commit"]):
            text.append(newest(blk, now))
        text += [f"{a['by']} asks: {a['why'] or 'a new spec'}" + (f" (yes or no: make review BLK={blk})" if mine(blk) else "") for a in asks(blk)]
        text += [f"your change ({a['why'] or 'a new spec'}) got a no. {a['answer']}" for a in asks(blk, refused=True) if a["by"] == person() and a["at"][:10] >= week]
        if blk in blks:
            about[blk] = "; ".join(text)
        elif text and not (ROOT / "designs" / blk).is_dir():
            lines.append(f"{blk}: not in your copy; {'; '.join(text)}")
    up = f"refs/remotes/{remote()}/{here}"
    behind = git("rev-list", "--count", f"HEAD..{up}") if sha(up) and sha("HEAD") else "0"
    if behind != "0":
        lines.append(f"{behind} newer commits from the others: make sync")
    pin = next((m[1] for f in (Path(git("rev-parse", "--show-toplevel")) / ".github" / "workflows").glob("agentflow.yml")
                if (m := re.search(r"^\s*ref: ([0-9a-f]{40})\b", f.read_text(encoding="utf-8"), re.M))), "")
    have = subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, capture_output=True, text=True).stdout.strip()
    if pin and have and pin != have:
        newer = subprocess.run(["git", "merge-base", "--is-ancestor", pin, have], cwd=Path(__file__).parent, capture_output=True).returncode == 0
        lines.append(f"this project uses agentflow {pin[:7]} and you have {'a newer one, ' if newer else ''}{have[:7]}; results can differ. " + (
            "To move the project to yours: make team, commit, push. To go back" if newer else "To get the project's") + f": git fetch, git checkout {pin[:7]} in the agentflow folder")
    return about, lines


if __name__ == "__main__":
    main_guard(sync)
