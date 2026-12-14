# Changelog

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
