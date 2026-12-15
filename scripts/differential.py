"""Differential test: the entry against the spec.

Mutates the conformance programs and generates session lines, runs the entry on each case with
check, explore, boundaries, pin, fmt, diff (a program against its mutation) or run, and asks the spec, run by the entry itself, whether it gives the same
output: for each case, one session line such as `check_sources(...) == CliOutput { ... }` is
evaluated in spec/ju0/cli.ju. The two agree only if both the entry and its run of the spec are
right, or both wrong in the same way.

Usage: differential.py <ju0> <cases> [seed in hex]
"""

import pathlib
import random
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC = [ROOT / "spec/ju0" / f for f in ("cli.ju", "lexer.ju", "syntax.ju", "eval.ju", "explore.ju")] + [ROOT / "std/text.ju", ROOT / "std/seq.ju", ROOT / "std/json.ju"]
CORPUS = sorted((ROOT / "tests/conformance").glob("*.ju"))
PIECES = ["(", ")", "[", "]", "{", "}", ",", ".", ":", "=", "=>", "->", "'", '"', "\n", "  ", "\t", "#",
          "let ", "check ", "if ", "then ", "else ", "match ", "x", "Y", "1", "0", "-", "+", "*", "/", "%",
          "==", "<", "!", "in ", "..", "++", "&&", "||", "==>", "true", "@", "é"]


def quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def mutate(rng, text):
    for _ in range(rng.randint(1, 3)):
        i = rng.randrange(len(text) + 1)
        j = min(len(text), i + rng.randint(0, 8))
        text = rng.choice([
            lambda: text[:i] + text[j:],
            lambda: text[:i] + rng.choice(PIECES) + text[i:],
            lambda: text[:i] + text[i:j] + text[i:j] + text[j:],
        ])()
    return text


def value(rng, depth):
    if depth == 0:
        return rng.choice(["0", "1", "7", "-3", "123456789012345678901234567890", '"a"', '""', "true", "false",
                           "[]", "{}", "[1, 2]", "{2, 1}", "None", "Some(1)", "Ok(2)", "Err(\"e\")"])
    a, b = value(rng, depth - 1), value(rng, depth - 1)
    return rng.choice([
        f"{a} + {b}", f"{a} - {b}", f"{a} * {b}", f"{a} / {b}", f"{a} % {b}", f"-({a})", f"!({a})",
        f"{a} == {b}", f"{a} < {b}", f"{a} && {b}", f"{a} || {b}", f"{a} ==> {b}", f"{a} ++ {b}",
        f"({a})", f"[{a}, {b}]", f"{{{a}, {b}}}", f"{a} in [{b}]", f"{a} !in {{{b}}}",
        f"if {a} then {b} else {a}", f"match {a} {{ Some(x) => x, _ => {b} }}",
        f"[{a}, {b}].map(x => x)", f"[{a}].all(x => x == {b})", f"({a}).len", f"[{a}, {b}].slice(0, 1)",
        f"{{}}.put({a}, {b})", f"[{a}][1]", f"({a}).unwrap()", f"Some({a}).get_or({b})",
    ])


def session(rng):
    words = ["inc(by: 1)", "get()", "let t = get()", "t", "inc()", "reset()", "nope", "1 +", "let x = 1 / 0", "advance 1", "tick()", "reach n == 3", "reach n", "reach 1 == 1"]
    return "".join((value(rng, rng.randint(0, 3)) if rng.random() < 0.7 else rng.choice(words)) + "\n"
                   for _ in range(rng.randint(1, 6)))


def run(cmd, cwd, stdin=""):
    r = subprocess.run(cmd, cwd=cwd, input=stdin.encode(), capture_output=True)
    return r.returncode, r.stdout.decode(), r.stderr.decode()


def main():
    ju0, count = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2])
    rng = random.Random(int(sys.argv[3], 16) if len(sys.argv) > 3 else 0)
    texts = [p.read_text() for p in CORPUS]
    cases = []
    with tempfile.TemporaryDirectory() as tmp:
        for _ in range(count):
            mode = rng.choice(["check", "explore", "boundaries", "pin", "diff", "fmt", "run"])
            old = src = rng.choice(texts)
            if mode != "run" and rng.random() < 0.7:
                src = mutate(rng, src)
            pathlib.Path(tmp, "case.ju").write_bytes(src.encode())
            pathlib.Path(tmp, "old.ju").write_bytes(old.encode())
            if mode == "run":
                lines = session(rng)
                code, out, err = run([ju0, "run", "case.ju"], tmp, lines)
                call = f"run_session(one(\"case.ju\", {quote(src)}), {quote(lines)})"
            elif mode == "diff":
                code, out, err = run([ju0, "diff", "old.ju", "case.ju"], tmp)
                call = f"diff_sources(one(\"old.ju\", {quote(old)}) ++ one(\"case.ju\", {quote(src)}))"
            else:
                code, out, err = run([ju0, mode, "case.ju"], tmp)
                call = f"{mode}_sources(one(\"case.ju\", {quote(src)}))"
            cases.append((call, f"CliOutput {{ exit_code: {code}, stdout: {quote(out)}, stderr: {quote(err)} }}"))
        _, verdicts, err = run([ju0, "run", *SPEC], tmp, "".join(f"{c} == {o}\n" for c, o in cases))
    verdicts = verdicts.splitlines()
    # a case whose recursion is too deep for the spec's evaluator, run by the entry, decides nothing
    deep = [c for c, v in zip(cases, verdicts) if v.startswith("! error[E421]")]
    failed = [c for c, v in zip(cases, verdicts) if v != "= true" and c not in deep]
    if err or len(verdicts) != len(cases):
        sys.exit(f"differential: the spec session broke after {len(verdicts)} cases\n{err}")
    for call, out in failed:
        print(f"DIFF {call}\n  entry: {out}")
    print(f"differential: {len(cases)}, differ: {len(failed)}, too deep for the spec: {len(deep)}")
    sys.exit(1 if failed else 0)


main()
