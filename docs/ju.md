# ju: the compiler

`ju` is the toolchain people use. ju0 is the reference interpreter. It defines what a JuLang program means and stays slow on purpose. ju compiles a program to native code that does the same thing.

The spec of ju is in [`spec/ju/`](../spec/ju), and it is written in JuLang, using the standard library in [`std/`](../std) as ju0's spec does. ju reads a module with ju0's own front end: `lex`, `parse` and `load` from `spec/ju0`. So a spec ju0 rejects, ju rejects with the same error. Every const is already a value when ju generates code.

| File | Defines |
| --- | --- |
| `front.ju` | What ju can compile so far: it loads a module with ju0's front end and names the first thing it can't compile |
| `ir.ju` | ju's intermediate form: a stack machine over 64-bit words, with structured `If` and `While`, calls and a few primitives |
| `runtime.ju` | ju's runtime, written in the IR, so every target shares it: taking memory, building, joining, slicing and comparing strings and sequences, printing values, failing an example |
| `lower.ju` | A module as IR: a function for each def, example, type, record invariant and field, and `main`, which runs the examples |
| `wasm.ju` | The IR as a WebAssembly module that imports WASI's `fd_write` and `proc_exit` |
| `x86.ju`, `arm64.ju` | The IR as machine code for each architecture. Every instruction has a fixed size, so the image is laid out once and then written. x86-64 keeps IR values on the machine stack; arm64 keeps them on a stack of its own, in `x27`, because its `sp` must stay 16-byte aligned. A program talks to its system by system calls |
| `machine.ju`, `image.ju` | What the architectures share: an image of read-only code and texts, followed by zeroed memory for globals, buffers and arm64's value stack |
| `elf.ju`, `macho.ju` | The image as a Linux ELF executable or a macOS Mach-O executable |
| `build.ju` | The targets, and the file each one makes |

| Target | Output | Runs on |
| --- | --- | --- |
| `aarch64-apple-darwin` | Mach-O | arm64 macOS |
| `x86_64-apple-darwin` | Mach-O | x86-64 macOS, or arm64 macOS under Rosetta |
| `aarch64-unknown-linux-gnu` | ELF | arm64 Linux, with no libraries |
| `x86_64-unknown-linux-gnu` | ELF | x86-64 Linux, with no libraries |
| `wasm32-wasi` | a WebAssembly module | any WASI host; the gate uses Node |

ju writes every file itself, byte by byte: no assembler, no linker, no C library. So any target builds on any machine. The one tool ju borrows is macOS's `codesign -s -`, which gives a Mach-O file the ad-hoc signature arm64 macOS needs before it runs one. Windows (PE) is still to come.

## The contract

A compiled program must print and exit as `ju0 check` does on the same file, on every target. `make ju` holds ju to this. It runs the examples of each compiler module. Then, for each target the host can run, it compiles every single-file `ju0 check` conformance case, runs it and compares it with the case: natively for the host's own target, and wasm under Node on any host with Node. A runner lets a host run another target's programs: `python3 scripts/ju_conformance.py <ju0> tests/conformance x86_64-unknown-linux-gnu docker run -q --rm --platform linux/amd64 -v /var/folders:/var/folders alpine` runs the Linux gate on a Mac, and the runner `arch -x86_64` runs the x86-64 macOS one under Rosetta. A case that uses something ju can't compile yet is counted, not failed.

## Bootstrapping

ju has no binary of its own yet. Stage 0 is ju0 running the compiler spec:

```
$ python3 scripts/ju.py build cache/ju0/target/release/ju0 fib.ju -o fib --target aarch64-apple-darwin
$ ./fib
ok   big
examples: 1, failed: 0
```

`scripts/ju.py` asks ju0 to evaluate `build(target, ...)` on the file and writes the file ju made, signing it on macOS. A `wasm32-wasi` module runs with `node --stack-size=7000 scripts/wasi.mjs fib`; the larger stack is for ju0's 10000 nested calls. Once ju can compile its own spec, the output of stage 0 is the first native `ju`. The bootstrap is then checked by a fixpoint: that `ju` must compile its own spec to the same code.

## What ju compiles so far

- `def` over `Int`, `Nat`, `Bool`, `String`, `Seq`, `Option`, `Result` and the module's own types, generic or not, with an inline body or `let`s, positional or named arguments, and recursion;
- `const` of those types, which ju0 has already evaluated;
- `example` with `let` and `check`, and `theorem`, which is skipped as `ju0 check` skips it;
- integer literals, `+ - * / %` (division and remainder floor, as in ju0), comparisons, `==` and `!=`, `! && || ==>` (lazy), unary `-`, `if`;
- string literals of ASCII characters, `++`, `len`, and comparisons, which order strings as ju0 does;
- sequence literals, indexing, `++`, `len`, `slice`, `contains`, `get`, `index_of`, `in` and `!in`, and `==` that compares values all the way down;
- `record` with its invariants, `{ ..base, field: value }` and field access; `enum` and its constructors, `Some`, `None`, `Ok` and `Err` among them, with the methods of `Option` and `Result` that take no function;
- `match` over every kind of pattern, and `type` with a refinement;
- lambdas, which capture the values they use, as arguments to `map`, `filter`, `all` and `any` or as values a def calls.

Anything else is error E900, which names what ju can't compile yet, such as `record R` or `expression [1].len`.

## How the code works

Every value is one 64-bit word. An `Int` n is `2n + 1`; `false` is 2 and `true` is 6; anything else is the address of an object on the heap, whose low three bits are 0. So a tag check is one instruction, and so is the test that tells a Bool from an Int. An object starts with three words: its kind, its length and an id, which says which record or constructor it is. A string's bytes, or the words of a sequence, record or constructor, follow. So equality, printing and patterns work the same way on every kind. Each type the module uses gets a function that checks a value against it, so a `Seq[Nat]` reports the element that isn't a `Nat`, and a refinement reports E411, as ju0 does. A field access looks up the record's id, and each record invariant is a function. A lambda is a function too, and its value is a closure object: the lambda's id and the values it captures. Calling one goes through a function that dispatches on the id. The heap is 256 MiB of zeroed memory, and the runtime takes from it in order and never gives back: a program that `ju0 check` runs is short-lived. Arithmetic works on tagged words directly. For example, `a + b` is `(a - 1) + b`, and the processor's overflow flag catches a result that doesn't fit.

Every target runs the same IR, so it computes the same way. ju0's checks are compiled in, because they are part of what a program means. A value of the wrong kind is E402. Division by zero is E403. A parameter or result outside `Nat` or `Bool` is E410, with the value. Calls that nest deeper than 10000 are E421. In the IR, a failure records its error and returns, and every call returns at once when a failure is recorded, up to the example, which prints `FAIL` and lets the next one run. Returning works on every target; WebAssembly has no other way to unwind the stack.

A def is an IR function. Its caller pushes the arguments, and the def keeps them and its `let`s in numbered locals, with a few more for temporaries.

## Gaps

- `Int` is unbounded in JuLang but 62 bits in ju so far. A result outside that range is error E900 where ju0 would go on. Compiling big integers is the next step.
- Strings outside ASCII don't compile yet: JuLang has no way yet to get a character's code point, which ju needs to encode one as UTF-8.
- Sets, maps, state and actions don't compile yet, and neither do modules that `use` others.
- No Windows target yet.
