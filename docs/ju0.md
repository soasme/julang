# ju0: the bootstrap interpreter

ju0 is the smallest JuLang toolchain worth having. It reads one `.ju` spec written in the everyday layer of the language (see the [design](design.md)), runs its examples, and serves its actions in a line-based session. It is the reference interpreter from the design, without everything that needs a solver.

The spec of ju0 is in [`spec/ju0/`](../spec/ju0). It is written in JuLang, and it is the only source of truth. Nothing else describes what ju0 does. This page explains how to use the spec.

| File | Defines |
| --- | --- |
| `lexer.ju` | Characters to tokens, including the layout tokens `TNewline`, `TIndent` and `TDedent`, and the comment ban |
| `syntax.ju` | The syntax tree, the canonical token form of every tree (`emit`), well-formedness, and `parse` as the inverse of `emit` |
| `eval.ju` | Values and their total order, loading and static checks, type boundaries and refinements, evaluation, action steps, built-in methods, examples, error messages |
| `cli.ju` | `ju0 check <file>` and `ju0 run <file>`, exact output formats, exit codes, and the end-to-end acceptance examples |

## What ju0 runs

The input language, called the ju0 subset here:
- a `module` header with optional `owners`, `edition` and `verify` lines;
- `type` aliases with `where` refinements, `record` with fields and invariants, `enum` with payloads, `const`;
- `def` with an inline expression or an indented block of `let`s ending in an expression;
- `state volatile` and `state durable` (the same in ju0, since ju0 has no crashes);
- `action` and `query` with `let`s and `when … =>` arms, and primed assignments in arm blocks;
- top-level `invariant`, checked after every action step;
- `example` blocks with `let`, `check` and `repeat`;
- expressions: integers, strings, booleans, names, calls with positional or named arguments, fields, indexing, unary and binary operators, lambdas, `if … then … else`, `match … { … }`, record literals with `..base` updates, sequence and set literals, and `{}`.

Not in ju0: `use`, `choose`, `sample`, `ensures`, quantifiers, temporal properties, theorems, witnesses, capabilities, oracles, surfaces, budgets, holes and generics. ju0 checks types only at boundaries (parameters, results, fields, state and constants), not statically.

```
$ ju0 check tests/conformance/counter.ju
ok   counts_up
ok   stops_at_ten
examples: 2, failed: 0
$ printf 'inc(by: 2)\nlet x = get()\n' | ju0 run tests/conformance/counter.ju
= 2
x = 2
```

## The cache

The design says the implementation is a cache: you can delete it and regenerate it from the spec, and it is trusted only after it passes checks. This repository works the same way.

- The spec, the conformance cases and the tooling are in git. The implementation is not.
- The current implementation is a Rust crate in `cache/ju0/`. Git ignores this folder. The crate's `receipt` file names the spec it was made from, as a key: a hash of `spec/ju0/*.ju`.
- `make check` refuses a missing or stale entry. If the entry is current, it builds the entry, runs the entry's own tests and lints, and runs the conformance cases in [`tests/conformance/`](../tests/conformance). Each case states a command, an exit code and the exact output, all taken from the spec's examples.
- A release publishes the cache entry's source as `ju0-<version>-src.tar.gz`. Publishing it starts a workflow that builds ju0 for Linux, macOS and Windows on x86-64 and Arm64, runs the conformance cases against each binary, and attaches the binaries that pass. `make fetch` unpacks the latest release's source into `cache/ju0/`.

When the spec changes, its key changes, and the entry is stale until someone materializes the spec again and writes the new key into `receipt`. `make key` prints the key.

## How to bootstrap

**Stage 0: materialize ju0 by hand.** This is done: the Rust entry is the first one. A person or a coding agent can write another, in any language, from this brief:

> Read every file in `spec/ju0/`. They are the complete spec of a CLI called `ju0`. Implement it in <language>. `parse` is defined declaratively, as the inverse of `emit` on well-formed trees: write a parser that satisfies that definition, including the error position rule. Every `example` in the four files is an acceptance test. Turn each one into a test in your language, and make all of them pass, and all of `tests/conformance/`. Don't add behaviour the spec doesn't define, and don't leave out behaviour it does.

The acceptance tests are the examples:
- `lexer.ju`: layout, brackets, symbols, primes, strings, and every lexical error;
- `syntax.ju`: precedence, associativity, guards, blocks, headers, error positions and rendering;
- `cli.ju`: whole programs through `check` and `run`, with exact stdout, stderr and exit codes.

**Stage 1: ju0 runs specs.** `ju0 check` runs the examples of any spec in the subset, and `ju0 run` drives its actions. JuLang can now describe small state machines, and every new spec in the subset is executable.

**Stage 2: ju0 checks its own logic.** Most of the ju0 spec is itself written in the subset. The exceptions are `use`, the `ensures` definitions in `syntax.ju`, the theorems, and the `surface` and `uses` declarations in `cli.ju`. Two additions let ju0 run its own examples:
1. multi-file modules and `use`;
2. a constructive parser written in the subset, replacing the declarative `parse`. Until a solver exists, testing links the two: the constructive parser must pass every `syntax.ju` example, and must agree with `emit` on round trips of generated trees.

After that, ju1 is specified in JuLang, materialized by agents, and checked by ju0 running ju1's examples. From there the toolchain grows as the design describes.

## Decisions the spec makes

These are deliberate choices. They're listed here because the spec can't carry prose.
- **Examples are indented blocks**, like every other block. Braces join lines in the lexer, so a braced example couldn't separate its statements.
- **`match` uses braces and commas** (`match s { A => 1, B => 2 }`), so a match works inside any expression, including lambdas and arguments.
- **A zero-argument method can be called without parentheses** (`xs.len`, `m.keys`).
- **Integer division and remainder round toward negative infinity.** The meta-language uses the same rule, so `x / y` in the spec means floor division.
- **Sets and maps are kept sorted** by a total order on values defined in `eval.ju`, so printing, iteration and `keys` are deterministic.
- **Functions can't be stored or compared.** A lambda can be passed to a built-in method and applied, but putting one in a collection, a record, state, or `==` is error E417.
- **Lambdas never step.** A lambda created in an example runs in read context, so an action can only run as a statement-level step of an example or a session line. A lambda sees state as it was when the lambda was created.
- **Contexts are strict.** `def` bodies, refinements and record invariants are pure. Queries, action bodies and top-level invariants read state. Only examples and session lines may call actions.
- **A session's output is a function of all its input.** An implementation may print each line's result as soon as it's computed, because timing isn't observable.
- **Surfaces call `def`s directly.** ju0 is stateless, so its CLI surface maps commands to pure definitions.
- **Non-termination isn't bounded.** An example that loops forever never finishes. A step budget is ju1 work.
