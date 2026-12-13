"""Run a ju0 binary against the conformance cases: every `.expect` file in a directory.

A case names the command, the exit code and the exact output the spec requires:

    $ ju0 run counter.ju < session.in
    exit 0
    --- stdout
    = 2
    --- stderr

Sections left out must be empty. Commands run in the cases' directory.

    python3 scripts/conformance.py <ju0> <dir>
"""

import shlex
import subprocess
import sys
from pathlib import Path


def parse(text):
    lines = text.splitlines()
    words = shlex.split(lines[0].removeprefix("$ "))
    stdin = None
    if "<" in words:
        stdin = words[words.index("<") + 1]
        words = words[: words.index("<")]
    want = {"exit": int(lines[1].removeprefix("exit ")), "stdout": "", "stderr": ""}
    section = None
    for line in lines[2:]:
        if line.startswith("--- "):
            section = line.removeprefix("--- ")
        else:
            want[section] += line + "\n"
    return words[1:], stdin, want


def run(binary, case):
    args, stdin, want = parse(case.read_text())
    data = (case.parent / stdin).read_bytes() if stdin else b""
    p = subprocess.run([binary, *args], cwd=case.parent, input=data, capture_output=True, timeout=60)
    got = {"exit": p.returncode, "stdout": p.stdout.decode(), "stderr": p.stderr.decode()}
    return [f"  {k}: want {want[k]!r}\n  {k}: got  {got[k]!r}" for k in want if want[k] != got[k]]


def main():
    binary, folder = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    cases = sorted(folder.glob("*.expect"))
    failed = 0
    for case in cases:
        diffs = run(binary, case)
        failed += bool(diffs)
        print(("FAIL " if diffs else "ok   ") + case.stem)
        for d in diffs:
            print(d)
    print(f"conformance: {len(cases)}, failed: {failed}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
