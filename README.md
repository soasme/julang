# JuLang

[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**A language where the spec is the program, and the implementation is a cache.**

In JuLang you write what software is: its data, its states, the actions it takes, what each action must do, and what must never happen. You don't write how it works. Implementations are generated from the spec, accepted only on evidence that they meet it, and can be deleted and regenerated at any time. Nobody needs to read them, the same way nobody reads a compiler's assembly.

```ju
module counter

state volatile
  n: Nat = 0

action inc(by: Nat) -> Nat
  when n + by > 10 => n
  otherwise =>
    n' = n + by
    n'

query get() -> Nat
  otherwise => n

invariant small: n <= 10

example counts_up
  check inc(by: 3) == 3
  check inc(by: 4) == 7
  check get() == 7

example stops_at_ten
  repeat 3
    let r = inc(by: 4)
  check get() == 8
```

```
$ ju0 check tests/conformance/counter.ju
ok   counts_up
ok   stops_at_ten
examples: 2, failed: 0
$ ju0 explore tests/conformance/counter.ju
theorems: 0, failed: 0
traces: 100, failed: 0
$ ju0 boundaries tests/conformance/counter.ju
unpinned in action inc: n + by > 10
  could be: n + by >= 10
  inc(by: 10) gives 10, could give 0
unpinned in invariant small: n <= 10
  could be: n < 10
  inc(by: 10) gives 10, could give error[E412] invariant small violated
boundaries: 3, unpinned: 2
```

`check` runs the examples, `explore` searches random traces for a broken invariant, `boundaries` lists the comparisons and guards no example decides, `pin` writes examples that decide them as the spec does now, `diff` shows how a change to a spec changes what it does, and `fmt` prints a spec in its canonical layout.

[Writing a spec](docs/tutorial.md) walks through a small spec, from data to finding a bug no example covers.

## Install

Download ju0 for your platform from the [latest release](https://github.com/soasme/julang/releases/latest):

| Platform | Archive |
| --- | --- |
| Linux, x86-64 | `ju0-<version>-x86_64-unknown-linux-gnu.tar.gz` |
| Linux, Arm64 | `ju0-<version>-aarch64-unknown-linux-gnu.tar.gz` |
| macOS, Intel | `ju0-<version>-x86_64-apple-darwin.tar.gz` |
| macOS, Apple silicon | `ju0-<version>-aarch64-apple-darwin.tar.gz` |
| Windows, x86-64 | `ju0-<version>-x86_64-pc-windows-msvc.zip` |
| Windows, Arm64 | `ju0-<version>-aarch64-pc-windows-msvc.zip` |

For example, on Linux:

```
curl -sSfLO https://github.com/soasme/julang/releases/download/v0.8.0/ju0-0.8.0-x86_64-unknown-linux-gnu.tar.gz
tar -xzf ju0-0.8.0-x86_64-unknown-linux-gnu.tar.gz
./ju0 check counter.ju
```

Every binary passed the conformance cases, the spec's own examples and the differential test on its platform before it was published.

## What runs today

[ju0](docs/ju0.md) is the bootstrap interpreter. It runs a spec's examples, lets you drive its actions line by line, and explores a spec for bugs no example covers: it tests theorems on drawn values, and searches random traces of actions for a broken invariant. ju0 is itself specified in JuLang, in [`spec/ju0/`](spec/ju0), and this repository treats its own implementation the way the language treats every implementation:
- The spec is in git. The implementation is not. It is a cache entry in `cache/ju0/`, currently in Rust.
- `make check` accepts the entry only when its receipt names the current spec and it passes every [conformance case](tests/conformance). Each case gives the exact output, taken from the spec's examples.
- ju0 runs its own spec: the lexer, parser and evaluator in `spec/ju0/` are written in the language ju0 runs, and `make check` has the entry run their examples.
- `make check` also runs a differential test: on generated programs, the entry must print what its spec, run by the entry, says it prints.
- A release publishes the entry's source, and binaries for Linux, macOS and Windows on x86-64 and Arm64.

[ju](docs/ju.md) is the compiler, and it is just starting. Its spec, in [`spec/ju/`](spec/ju), is written in JuLang and turns a module into an executable for macOS or Linux, on arm64 or x86-64, or into a WebAssembly module. It writes each file itself, with no assembler, linker or C library. For now ju0 runs it: `scripts/ju.py build` compiles a file, and the program it makes prints what `ju0 check` prints. ju compiles defs, consts and examples over `Int`, `Nat` and `Bool` so far, and says so for anything else.

```
make check    # the entry is current, its own tests pass, and it conforms to the spec
make key      # the cache key of spec/ju0
```

`make check` needs Rust and Python 3, and an entry in `cache/ju0/`.

## Layout

| Path | What it is |
| --- | --- |
| [`docs/design.md`](docs/design.md) | The language design: determinacy, evidence, and making precise specs easy |
| [`docs/ju0.md`](docs/ju0.md) | ju0: what it runs, how its cache works, and how the bootstrap proceeds |
| [`spec/ju0/`](spec/ju0) | The spec of ju0, the only source of truth for what ju0 does |
| [`docs/ju.md`](docs/ju.md) | ju, the compiler: what it compiles, how its code works, and how it is bootstrapped |
| [`spec/ju/`](spec/ju) | The spec of ju, in JuLang |
| [`std/`](std) | The standard library: JuLang modules ju0's spec, ju's spec and any other spec can use |
| [`tests/conformance/`](tests/conformance) | Commands and the exact output the spec requires |
| `cache/ju0/` | The cache entry, outside git |

## License

[MIT](LICENSE)
