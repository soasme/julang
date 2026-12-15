"""Mutation test of the gate: does it reject a wrong entry?

Copies the entry, plants one small bug at a time in its source (outside its own tests), builds it,
and runs the checks that come from the spec: the conformance cases, the spec's own examples and the
differential test. A mutant that passes them all survived, and points at behaviour the spec's
checks leave open. A mutant that does not build is not counted.

Usage: mutants.py <entry> <count> [seed in hex]
"""

import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC = ROOT / "spec/ju0"
LIB = [ROOT / "std/text.ju", ROOT / "std/seq.ju", ROOT / "std/json.ju"]
SELF = [["lexer.ju"], ["syntax.ju", "lexer.ju"], ["eval.ju", "lexer.ju", "syntax.ju"],
        ["explore.ju", "lexer.ju", "syntax.ju", "eval.ju"], ["cli.ju", "lexer.ju", "syntax.ju", "eval.ju", "explore.ju"]]
SWAPS = [("==", "!="), ("!=", "=="), ("<=", "<"), (">=", ">"), (" < ", " <= "), (" > ", " >= "), ("&&", "||"),
         ("||", "&&"), ("+ 1", "+ 2"), ("- 1", "- 0"), ("true", "false"), ("false", "true"), ("Some(", "None.or(Some(")]


def sites(src):
    for path in sorted((src / "src").rglob("*.rs")):
        lines = path.read_text().split("\n")
        for i, line in enumerate(lines):
            if "#[cfg(test)]" in line:
                break
            if line.strip().startswith("//") or "#[" in line:
                continue
            for old, new in SWAPS:
                for m in re.finditer(re.escape(old), line):
                    yield path, i, m.start(), old, new


def gate(ju0, tmp):
    def ok(cmd, **kw):
        try:
            return subprocess.run(cmd, capture_output=True, timeout=120, **kw).returncode == 0
        except subprocess.TimeoutExpired:
            return False
    py = sys.executable
    return (ok([py, ROOT / "scripts/conformance.py", ju0, ROOT / "tests/conformance"])
            and all(ok([ju0, mode, *[SPEC / f for f in fs], *LIB]) for fs in SELF for mode in ["check", "explore"])
            and ok([py, ROOT / "scripts/differential.py", ju0, "300", "0"]))


def main():
    entry, count = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2])
    rng = random.Random(int(sys.argv[3], 16) if len(sys.argv) > 3 else 0)
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp, "ju0")
        shutil.copytree(entry, work, ignore=shutil.ignore_patterns(".git"))
        ju0 = work / "target/release/ju0"
        chosen = rng.sample(list(sites(work)), count)
        killed = survived = unviable = 0
        for name, i, col, old, new in chosen:
            path = name
            original = path.read_text()
            lines = original.split("\n")
            lines[i] = lines[i][:col] + new + lines[i][col + len(old):]
            path.write_text("\n".join(lines))
            built = subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=work, capture_output=True)
            if built.returncode != 0:
                unviable += 1
            elif gate(ju0, tmp):
                survived += 1
                print(f"SURVIVED {name.relative_to(work)}:{i + 1}: {old!r} -> {new!r}: {lines[i].strip()}")
            else:
                killed += 1
            path.write_text(original)
        print(f"mutants: {killed + survived}, killed: {killed}, survived: {survived}, unviable: {unviable}")


main()
