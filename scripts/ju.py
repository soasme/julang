"""Stage 0 of ju: run the compiler spec in spec/ju on ju0, then assemble and link its output.

    python3 scripts/ju.py build <ju0> file.ju -o out

Writes out.s and the executable out. A spec ju can't compile yet, or one that
doesn't load, exits 2 with the error on stderr, as `ju0 check` would.
"""

import codecs
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPECS = ([ROOT / "spec/ju/compile.ju"] + [ROOT / f"spec/ju0/{n}.ju" for n in ["lexer", "syntax", "eval", "explore", "cli"]]
         + [ROOT / f"std/{n}.ju" for n in ["text", "seq"]])


def quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def compiled(ju0, path, text):
    """The assembly for a spec, or None and the error ju reports."""
    line = f'compile(Source {{ path: {quote(path)}, text: {quote(text)} }})\n'
    run = subprocess.run([ju0, "run", *map(str, SPECS)], input=line, capture_output=True, text=True)
    m = re.fullmatch(r'= (Ok|Err)\("(.*)"\)\n', run.stdout, re.S)
    if not m:
        sys.exit(f"ju: unexpected answer from the compiler spec: {run.stdout}{run.stderr}")
    result = codecs.decode(m.group(2), "unicode_escape").encode("latin-1").decode("utf-8")
    return (result, "") if m.group(1) == "Ok" else (None, result)


def build(ju0, path, out):
    asm, error = compiled(ju0, path, pathlib.Path(path).read_text())
    if asm is None:
        sys.stderr.write(error)
        sys.exit(2)
    pathlib.Path(out + ".s").write_text(asm)
    subprocess.run(["cc", out + ".s", "-o", out], check=True)


if __name__ == "__main__":
    if len(sys.argv) != 6 or sys.argv[1] != "build" or sys.argv[4] != "-o":
        sys.exit("usage: ju.py build <ju0> file.ju -o out")
    build(sys.argv[2], sys.argv[3], sys.argv[5])
