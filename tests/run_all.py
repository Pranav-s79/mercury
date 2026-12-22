"""Run every test of the tool side by side; each one's output is kept together. Any failure fails the lot."""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
TESTS = sorted(p.name for p in Path(__file__).parent.glob("test_*.py"))


def one(test: str) -> tuple[str, int, str]:
    done = subprocess.run([sys.executable, str(TOOL / "tests" / test)], cwd=TOOL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          errors="replace")
    return test, done.returncode, done.stdout


with ThreadPoolExecutor(4) as pool:
    results = list(pool.map(one, TESTS))
for test, code, out in sorted(results, key=lambda r: r[1] == 0):  # failures first, so the digest shows them
    print(f"==== {test}\n{out.rstrip()}")
for test, code, _ in results:
    print(f"{'ok  ' if code == 0 else 'FAIL'} {test}")
sys.exit(any(code for _, code, _ in results))
