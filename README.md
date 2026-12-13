# JuLang

[![Status: pre-1.0](https://img.shields.io/badge/status-pre--1.0-orange)](docs/design.md)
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
```

JuLang is pre-1.0. The language, the tools and their output may change in any release.

## What runs today

[ju0](docs/ju0.md) is the bootstrap interpreter. It runs a spec's examples and lets you drive its actions line by line. ju0 is itself specified in JuLang, in [`spec/ju0/`](spec/ju0), and this repository treats its own implementation the way the language treats every implementation:
- The spec is in git. The implementation is not. It is a cache entry in `cache/ju0/`, currently in Rust.
- `make check` accepts the entry only when its receipt names the current spec and it passes every [conformance case](tests/conformance). Each case gives the exact output, taken from the spec's examples.
- A release publishes the entry's source, and binaries for Linux, macOS and Windows on x86-64 and Arm64.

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
| [`tests/conformance/`](tests/conformance) | Commands and the exact output the spec requires |
| `cache/ju0/` | The cache entry, outside git |

## License

[MIT](LICENSE)
