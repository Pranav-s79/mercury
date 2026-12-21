"""Digest size, old rule vs new, over every full.log in the given run folders. Usage: replay.py <runs-dir>..."""
import importlib.util, re, subprocess, sys, tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "flow"))
def load(text, name):
    p = Path(tempfile.mkdtemp()) / f"{name}.py"; p.write_text(text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m
old = load(subprocess.run(["git", "show", "26ad9cf:flow/digest.py"], cwd=ROOT, capture_output=True, text=True).stdout, "old")
new = load((ROOT / "flow/digest.py").read_text(encoding="utf-8"), "new")
tot = defaultdict(lambda: [0, 0, 0])
for d in sys.argv[1:]:
    for log in Path(d).glob("*/full.log"):
        kind = log.parent.name.split("-")[1]
        text = log.read_text(encoding="utf-8", errors="replace")
        final = re.findall(r"(?:^|\n)(?:G\d \S+: (\w+)|\w+ \[.*?\]: (clean|exit \d|cells)|mutation: .*)", text)
        bad = bool(re.search(r"error|: fail|: exit [1-9]|failed\": [1-9]", text, re.I))
        size = lambda m: sum(len(x) + 1 for x in m.digest(kind, int(bad), text.splitlines(), ROOT / "runs" / "x" / "full.log"))
        t = tot[kind, "fail" if bad else "pass"]; t[0] += 1; t[1] += size(old); t[2] += size(new)
print(f"{'tool':14}{'logs':>5}{'old chars':>11}{'new chars':>11}")
for (k, r), (n, a, b) in sorted(tot.items()): print(f"{k + ' ' + r:14}{n:>5}{a // n:>11}{b // n:>11}")
