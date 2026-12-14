# ju: the compiler

`ju` is the toolchain people use. ju0 is the reference interpreter. It defines what a JuLang program means and stays slow on purpose. ju compiles a program to native code that does the same thing.

The spec of ju is in [`spec/ju/`](../spec/ju), and it is written in JuLang. `compile.ju` turns a module into arm64 assembly for macOS. ju reads the module with ju0's own front end: `lex`, `parse` and `load` from `spec/ju0`. So a spec ju0 rejects, ju rejects with the same error. Every const is already a value when ju generates code.

## The contract

A compiled program must print and exit as `ju0 check` does on the same file. `make ju` holds ju to this. It runs the compiler spec's own examples. Then, on arm64 macOS, it compiles every single-file `ju0 check` conformance case, runs each one natively and compares it with the case. A case that uses something ju can't compile yet is counted, not failed.

## Bootstrapping

ju has no binary of its own yet. Stage 0 is ju0 running the compiler spec:

```
$ python3 scripts/ju.py build cache/ju0/target/release/ju0 fib.ju -o fib
$ ./fib
ok   big
examples: 1, failed: 0
```

`scripts/ju.py` asks ju0 to evaluate `compile(...)` on the file. It writes the assembly to `fib.s`, then assembles and links it with the system `cc`. Once ju can compile its own spec, the output of stage 0 is the first native `ju`. The bootstrap is then checked by a fixpoint: that `ju` must compile its own spec to the same code.

## What ju compiles so far

- `def` over `Int`, `Nat` and `Bool`, with an inline body or `let`s, positional or named arguments, and recursion;
- `const` of those types, which ju0 has already evaluated;
- `example` with `let` and `check`, and `theorem`, which is skipped as `ju0 check` skips it;
- integer literals, `+ - * / %` (division and remainder floor, as in ju0), comparisons, `==` and `!=`, `! && || ==>` (lazy), unary `-`, `if`.

Anything else is error E900, which names what ju can't compile yet, such as `record R` or `expression [1].len`.

## How the code works

Every value is one 64-bit word. An `Int` n is `2n + 1`; `false` is 2 and `true` is 6. So a tag check is one instruction, and so is the test that tells a Bool from an Int. Arithmetic works on tagged words directly. For example, `a + b` is `(a - 1) + b`, and the processor's overflow flag catches a result that doesn't fit.

ju0's checks are compiled in, because they are part of what a program means. A value of the wrong kind is E402. Division by zero is E403. A parameter or result outside `Nat` or `Bool` is E410, with the value. Calls that nest deeper than 10000 are E421. An example's failure unwinds to the example, which prints `FAIL` and lets the next one run.

A def is an arm64 function. Its arguments come in `x0` to `x7`. Its frame holds its parameters and `let`s, and its result goes in `x0`. Each expression leaves its value in `x0`, and a temporary goes on the stack.

## Gaps

- `Int` is unbounded in JuLang but 62 bits in ju so far. A result outside that range is error E900 where ju0 would go on. Compiling big integers is the next step.
- Strings, collections, records, enums, `match`, lambdas, methods, state and actions don't compile yet, and neither do modules that `use` others.
- Only arm64 macOS. ju emits assembly and uses the system assembler and linker; writing machine code and object files itself comes later.
