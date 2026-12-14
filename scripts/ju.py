"""Stage 0 of ju: run the compiler spec in spec/ju on ju0, and write what it makes.

    python3 scripts/ju.py build <ju0> file.ju -o out [--target T]

Targets:
    aarch64-apple-darwin  assembly that the system cc assembles and links into `out` (the default)
    wasm32-wasi           a WebAssembly module, `out`, written by the spec itself; run it with
                          `node --stack-size=7000 scripts/wasi.mjs out`

A spec ju can't compile yet, or one that doesn't load, exits 2 with the error on stderr, as
`ju0 check` would.
"""

import codecs
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPECS = ([ROOT / f"spec/ju/{n}.ju" for n in ["build", "elf", "image", "arm64", "x86", "machine", "wasm", "ir", "compile"]]
         + [ROOT / f"spec/ju0/{n}.ju" for n in ["lexer", "syntax", "eval", "explore", "cli"]]
         + [ROOT / f"std/{n}.ju" for n in ["text", "seq"]])
TARGETS = ["aarch64-apple-darwin", "wasm32-wasi", "x86_64-unknown-linux-gnu", "aarch64-unknown-linux-gnu"]
WASI = ["node", "--no-warnings", "--stack-size=7000", str(ROOT / "scripts/wasi.mjs")]


def quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def compiled(ju0, path, text, target="aarch64-apple-darwin"):
    """What the compiler spec makes of a file for a target, or None and the error ju reports."""
    line = f'build({quote(target)}, Source {{ path: {quote(path)}, text: {quote(text)} }})\n'
    run = subprocess.run([ju0, "run", *map(str, SPECS)], input=line.encode(), capture_output=True)
    out = run.stdout.decode()
    m = re.fullmatch(r'= (Ok|Err)\("(.*)"\)\n', out, re.S)
    if not m:
        sys.exit(f"ju: unexpected answer from the compiler spec: {out}{run.stderr.decode()}")
    result = codecs.decode(m.group(2), "unicode_escape").encode("latin-1").decode("utf-8")
    return (result, "") if m.group(1) == "Ok" else (None, result)


def write(made, out, target):
    """Turn what the spec made into the program `out`, and give the command that runs it."""
    if target == "wasm32-wasi":
        pathlib.Path(out).write_bytes(bytes.fromhex(made))
        return [*WASI, out]
    if target != "aarch64-apple-darwin":
        pathlib.Path(out).write_bytes(bytes.fromhex(made))
        pathlib.Path(out).chmod(0o755)
        return [out]
    pathlib.Path(out + ".s").write_text(made)
    subprocess.run(["cc", out + ".s", "-o", out], check=True)
    return [out]


def build(ju0, path, out, target):
    made, error = compiled(ju0, path, pathlib.Path(path).read_text(newline=""), target)
    if made is None:
        sys.stderr.write(error)
        sys.exit(2)
    write(made, out, target)


if __name__ == "__main__":
    args = sys.argv[1:]
    target = "aarch64-apple-darwin"
    if "--target" in args:
        i = args.index("--target")
        target, args = args[i + 1], args[:i] + args[i + 2:]
    if len(args) != 5 or args[0] != "build" or args[3] != "-o" or target not in TARGETS:
        sys.exit("usage: ju.py build <ju0> file.ju -o out [--target " + " | ".join(TARGETS) + "]")
    build(args[1], args[2], args[4], target)
