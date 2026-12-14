# ju: the compiler

`ju` is the toolchain people use. ju0 is the reference interpreter. It defines what a JuLang program means and stays slow on purpose. ju compiles a program to native code that does the same thing.

The spec of ju is in [`spec/ju/`](../spec/ju), and it is written in JuLang, using the standard library in [`std/`](../std) as ju0's spec does. ju reads a module with ju0's own front end: `lex`, `parse` and `load` from `spec/ju0`. So a spec ju0 rejects, ju rejects with the same error. Every const is already a value when ju generates code.

| File | Defines |
| --- | --- |
| `build.ju` | The targets, and the backend each one uses |
| `ir.ju` | ju's intermediate form: a stack machine over 64-bit words, with structured `If`, calls and a few primitives. A module lowers to it, and ju's runtime (printing numbers, building error messages, failing an example) is written in it, so every target shares one runtime |
| `elf.ju` | An ELF executable for Linux: two segments, code and data, and no C library, loader or section table |
| `image.ju` | A machine-code image: where each function, text, global and buffer goes, and the code for an architecture |
| `x86.ju`, `arm64.ju` | The IR as machine code for each architecture. Every instruction has a fixed size, so the image is laid out once and then written. x86-64 keeps IR values on the machine stack; arm64 keeps them on a stack of its own, in `x27`, because its `sp` must stay 16-byte aligned |
| `machine.ju` | What the architectures share: little-endian words and the image's records |
| `wasm.ju` | The IR as a WebAssembly module, written byte by byte: no assembler, no linker, no C library. It imports WASI's `fd_write` and `proc_exit` |
| `compile.ju` | What ju can compile so far, and the first backend: arm64 assembly for macOS, which the system `cc` assembles and links |

ju targets:

| Target | Output | Runs on |
| --- | --- | --- |
| `wasm32-wasi` | a `.wasm` module ju writes itself | any WASI host; the gate uses Node |
| `x86_64-unknown-linux-gnu` | an ELF executable ju writes itself | x86-64 Linux, with no libraries |
| `aarch64-unknown-linux-gnu` | an ELF executable ju writes itself | arm64 Linux, with no libraries |
| `aarch64-apple-darwin` | assembly, linked by `cc` | arm64 macOS |

Writing every target's executable ju's own way, as the wasm and Linux backends do, is the plan: Mach-O with an ad-hoc code signature for macOS, and PE for Windows. Then a target needs no assembler, linker or C library, and any target can be built on any machine.

## The contract

A compiled program must print and exit as `ju0 check` does on the same file, on every target. `make ju` holds ju to this. It runs the examples of each compiler module. Then, for each target the host can run, it compiles every single-file `ju0 check` conformance case, runs it and compares it with the case: natively on arm64 macOS and on Linux, and wasm under Node on any host with Node. A runner lets a host run another target's programs: `python3 scripts/ju_conformance.py <ju0> tests/conformance x86_64-unknown-linux-gnu docker run -q --rm --platform linux/amd64 -v /var/folders:/var/folders alpine` runs the Linux gate on a Mac. A case that uses something ju can't compile yet is counted, not failed.

## Bootstrapping

ju has no binary of its own yet. Stage 0 is ju0 running the compiler spec:

```
$ python3 scripts/ju.py build cache/ju0/target/release/ju0 fib.ju -o fib
$ ./fib
ok   big
examples: 1, failed: 0
```

`scripts/ju.py` asks ju0 to evaluate `build(target, ...)` on the file. For `--target wasm32-wasi` it writes the module ju made, which runs with `node --stack-size=7000 scripts/wasi.mjs fib`; the larger stack is for ju0's 10000 nested calls. For a Linux target it writes the executable ju made. For arm64 macOS, the default, it writes the assembly to `fib.s`, then assembles and links it with the system `cc`. Once ju can compile its own spec, the output of stage 0 is the first native `ju`. The bootstrap is then checked by a fixpoint: that `ju` must compile its own spec to the same code.

## What ju compiles so far

- `def` over `Int`, `Nat` and `Bool`, with an inline body or `let`s, positional or named arguments, and recursion;
- `const` of those types, which ju0 has already evaluated;
- `example` with `let` and `check`, and `theorem`, which is skipped as `ju0 check` skips it;
- integer literals, `+ - * / %` (division and remainder floor, as in ju0), comparisons, `==` and `!=`, `! && || ==>` (lazy), unary `-`, `if`.

Anything else is error E900, which names what ju can't compile yet, such as `record R` or `expression [1].len`.

## How the code works

Every value is one 64-bit word. An `Int` n is `2n + 1`; `false` is 2 and `true` is 6. So a tag check is one instruction, and so is the test that tells a Bool from an Int. Arithmetic works on tagged words directly. For example, `a + b` is `(a - 1) + b`, and the processor's overflow flag catches a result that doesn't fit.

Every target runs the same IR, so it computes the same way. ju0's checks are compiled in, because they are part of what a program means. A value of the wrong kind is E402. Division by zero is E403. A parameter or result outside `Nat` or `Bool` is E410, with the value. Calls that nest deeper than 10000 are E421. In the IR, a failure records its error and returns, and every call returns at once when a failure is recorded, up to the example, which prints `FAIL` and lets the next one run. Returning works on every target; WebAssembly has no other way to unwind the stack. (The arm64 backend still restores its stack pointer instead, until it is moved onto the IR.)

A def is an arm64 function. Its arguments come in `x0` to `x7`. Its frame holds its parameters and `let`s, and its result goes in `x0`. Each expression leaves its value in `x0`, and a temporary goes on the stack.

## Gaps

- `Int` is unbounded in JuLang but 62 bits in ju so far. A result outside that range is error E900 where ju0 would go on. Compiling big integers is the next step.
- Strings, collections, records, enums, `match`, lambdas, methods, state and actions don't compile yet, and neither do modules that `use` others.
- Four targets so far. The arm64 macOS one needs the system assembler and linker; the others need nothing.
