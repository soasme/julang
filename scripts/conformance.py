"""Run a ju0 binary against the conformance cases: every `.expect` file in a directory.

A case names one or more commands, each with the exit code and the exact output the spec requires:

    $ ju0 run counter.ju < session.in
    exit 0
    --- stdout
    = 2
    --- stderr

Sections left out must be empty. Each case runs in a fresh copy of the cases' directory, and its
commands run there in order, so a command sees the files the ones before it wrote. The word
`python3` in a command stands for the Python running the cases, and `ju0` after the first word
for the binary under test.

    python3 scripts/conformance.py <ju0> <dir>
"""

import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def parse(text):
    commands = []
    for line in text.splitlines():
        if line.startswith("$ "):
            words = [sys.executable if w == "python3" else w for w in shlex.split(line.removeprefix("$ "))]
            stdin = None
            if "<" in words:
                stdin = words[words.index("<") + 1]
                words = words[: words.index("<")]
            commands.append((words[1:], stdin, {"exit": None, "stdout": "", "stderr": ""}))
            section = None
        elif line.startswith("exit "):
            commands[-1][2]["exit"] = int(line.removeprefix("exit "))
        elif line.startswith("--- "):
            section = line.removeprefix("--- ")
        else:
            commands[-1][2][section] += line + "\n"
    return commands


def run(binary, case):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "cases"
        shutil.copytree(case.parent, folder)
        diffs = []
        for args, stdin, want in parse(case.read_text()):
            data = (folder / stdin).read_bytes() if stdin else b""
            args = [str(binary) if a == "ju0" else a for a in args]
            p = subprocess.run([binary, *args], cwd=folder, input=data, capture_output=True, timeout=600)
            got = {"exit": p.returncode, "stdout": p.stdout.decode(), "stderr": p.stderr.decode()}
            diffs += [f"  {k}: want {want[k]!r}\n  {k}: got  {got[k]!r}" for k in want if want[k] != got[k]]
        return diffs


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
