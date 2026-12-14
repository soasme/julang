"""Hold ju to the conformance cases: each `ju0 check` case on one file that ju can compile must,
compiled for the target, print and exit exactly as the case says. A spec that doesn't load must
fail to build with the same error. A case ju can't compile yet is counted, not failed.

    python3 scripts/ju_conformance.py <ju0> <dir> <target> [runner...]

A runner, such as `docker run -q --rm --platform linux/amd64 -v /var/folders:/var/folders alpine`,
runs each program, for a target the host can't run itself.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from conformance import parse  # noqa: E402
from ju import compiled, write  # noqa: E402


def main(ju0, cases, target, runner):
    passed, failed, later = 0, [], []
    with tempfile.TemporaryDirectory() as tmp:
        for case in sorted(Path(cases).glob("*.expect")):
            args, stdin, want = parse(case.read_text())
            if args[:1] != ["check"] or len(args) != 2 or stdin or not (case.parent / args[1]).exists():
                continue
            made, error = compiled(ju0, args[1], (case.parent / args[1]).read_text(newline=""), target)
            if made is None and "ju can't compile" in error:
                later.append(case.stem)
                continue
            if made is None:
                got = {"exit": 2, "stdout": "", "stderr": error}
            else:
                p = subprocess.run(runner + write(made, str(Path(tmp) / case.stem), target), cwd=case.parent, capture_output=True, timeout=60)
                got = {"exit": p.returncode, "stdout": p.stdout.decode(), "stderr": p.stderr.decode()}
            diffs = [f"  {k}: want {want[k]!r}\n  {k}: got  {got[k]!r}" for k in want if want[k] != got[k]]
            if diffs:
                failed.append(case.stem)
                print(f"FAIL {case.stem}\n" + "\n".join(diffs))
            else:
                passed += 1
    print(f"ju conformance on {target}: {passed + len(failed)}, failed: {len(failed)}, not compiled yet: {len(later)}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
