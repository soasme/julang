# Changelog

## 0.9.0

* Specs can have a command-line surface: `surface cli` maps arguments to calls and each outcome to an exit code, stdout and stderr, and `ju0 exec` runs one call, keeping durable state between runs
* Specs can have an HTTP surface: routes decode JSON bodies by type and reply with a status and JSON, and `ju0 serve` runs the spec as a server
* `ju0 gate` checks a program in any language against a spec's surface: it draws traces of calls, reusing ids from earlier answers, runs each from an empty directory, and shows the shortest one that differs from what the spec says. It explores the spec first and refuses to judge against a spec whose theorems, invariants or step properties fail
* A standard library in `std/`: `std.text`, `std.seq` and `std.json`, each with examples; `std.json` parses and prints JSON, and its theorems say printed JSON parses back
* A command's `let` puts its `else` arm on its own indented line, so `ju0 fmt` keeps long lets readable
* The spec is the only source of truth: an implementation, its source and its binaries, is a cache an agent materializes and the tools check

## 0.8.0

* `ju0 diff` classifies a change. It searches for a breaking trace, where a call that gave a value now gives something else, and a refining one, where a call that failed now gives a value. A change that only refines exits 0; with both kinds, the change is incomparable
* A `ju0 run` session can ask `reach goal`: ju0 searches from the session's state for the shortest trace of action calls that makes `goal` true, drawing the goal's own literals too, and prints it under `reached`. The session's state doesn't change
* `ju0 fmt file.ju` prints a spec in its canonical layout, and breaks a line wider than 100 characters at its widest brackets
* Rendered sets and `use` lists hug their braces, as in `{1, 2}` and `use a.{x, Y}`
* The differential test also compares `ju0 fmt` and sessions that ask `reach`

## 0.7.0

* Specs can use a clock: `uses clock: Clock` declares it, actions and queries read it with `clock.now()`, and examples move it with `advance n`. Defs, types and record invariants can't read it, as with state. `advance` in a module without a clock is error E424
* `ju0 explore` draws `advance` steps between the calls of a trace, and shrinking makes two adjacent steps one
* A `ju0 run` session can say `advance n`
* `ju0 pin` writes, for each unpinned boundary a trace tells apart, an example that pins it the way the spec decides it now, ready to append
* The shortlink case reads the time from its clock instead of taking it as a parameter, and the tutorial has a section on time
* New conformance cases pin that types and record invariants can't use state, a hole at the very end of a file, and each clock error

## 0.6.0

* `ju0 diff old.ju new.ju` shows a spec change as changed behaviour: the old examples whose outcome changes, and the shortest trace whose calls now give something else
* `ju0 boundaries` shows, under each unpinned boundary, the shortest trace that tells the spec from the changed one, and what its last call gives and could give
* `ju0 boundaries` also leaves out each guarded arm of an action or query, and lists the arms no example reaches
* Rendered code writes `!in`, `!x` and a prefix minus against what follows, as in `-a` and `f(-1)`
* The tutorial reviews a change to the cart with `ju0 diff`
* The differential test also compares `ju0 diff` of a program and its mutation with the spec

## 0.5.0

* Specs can leave holes, such as `when ?full => n`: `ju0 check` lists them, reaching one is error E423 with the values in scope, and `ju0 explore` shrinks a trace to the shortest way to reach it
* `ju0 boundaries` flips each `<`, `<=`, `>` and `>=` between strict and not, and lists the comparisons no example or sampled theorem notices, as questions for the author to pin with an example
* The ju0 spec's own examples pin its boundaries: new examples in the lexer, syntax, evaluator and explore specs fail on a flip of any comparison in them, except a few flips that change nothing
* The tutorial shows a hole, and asks which boundaries the cart's examples decide
* New conformance cases, found by `make mutants`, pin an `if` inside an index, and which bound a failing slice reports

## 0.4.0

* Specs can state step properties, such as `n' >= n`, which ju0 checks after every action step and `ju0 explore` searches for, as error E422
* `ju0 explore` shrinks a theorem's counterexample while it fails the same way, so it prints values such as `xs: [0, 0]` instead of the first ones drawn
* `ju0 explore` also makes the arguments of a failing trace smaller, and shrinks inside records and constructors, so traces show values such as `Box { item: 0 }`
* `ju0 explore` draws a module's own integer and string literals too, so traces reach its limits, such as `50` in `n < 50`, and values that fit its refined strings
* `ju0 explore` lists the actions and queries no trace called, instead of passing without testing them
* A tutorial, [Writing a spec](docs/tutorial.md), walks through a small spec from data and actions to examples, sessions and exploring for bugs; its specs are conformance cases, so its outputs stay true
* The lexer and evaluator specs state theorems that `make self` samples: numbers and strings lex back, and division and the order of values agree with the meta language
* New conformance cases, found by `make mutants`, cover `Set.remove`, consts that read state, `if` after `ensures`, `repeat` and `forall`, and lexing at the end of input

## 0.3.0

* Records, enums and defs take type parameters, as in `record Box[T]` and `def unbox[T](b: Box[T]) -> T`; an applied type such as `Box[Nat]` checks fields and payloads at boundaries
* The ju0 spec uses its own generics: one `Parsed[T]` record replaces 25 parse results
* `ju0 explore` tests each theorem on 100 draws for the `forall`s it starts with, and prints the first counterexample with its values
* A name that refers to nothing, or a pattern that names no constructor, is refused when the spec loads with error E315
* An action that calls another action is refused when the spec loads with error E314
* At most 10000 calls to defs and queries may be in progress at once, and one more is error E421, so every example, session line and explored call ends
* The differential and mutation tests take their seed from the cache key
* New conformance cases, found by `make mutants`, pin operators, patterns, boundaries, rendering, comments and usage errors
* The ju0 docs list the built-in methods and the checks made when a spec loads

## 0.2.0

* ju0 links modules: `use` brings in the types, consts and defs of other files given on the command line, and every error names its file
* ju0 runs its own spec: the parser in `syntax.ju` is constructive, and `make check` runs the examples of the lexer, parser, evaluator, explorer and command line
* `ju0 explore` searches random traces of a spec's actions and queries for a broken invariant or a failing call, and prints the shortest trace it shrinks to
* A spec whose def reads state, or whose query steps an action, is refused when it loads with error E314
* ju0 runs its own spec about 75 times faster
* `make check` runs a differential test: on generated programs and sessions, ju0 must give the output its own spec gives
* `make mutants` plants bugs in a copy of the entry to find what the checks miss
* The remote cache holds ju0 entries by key: `make publish` uploads one, `make fetch` downloads one
* CI checks every release platform, and each release binary passes the spec's own examples and the differential test
* ju0 runs on a 1 GiB stack, so deep specs no longer overflow on Windows

## 0.1.0

* The JuLang design: the spec is the program, and the implementation is a cache
* The spec of ju0, the bootstrap interpreter, written in JuLang
* A ju0 cache entry in Rust that passes every conformance case
* Conformance cases that state the exact output the ju0 spec requires
