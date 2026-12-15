# ju0: the bootstrap interpreter

ju0 is the smallest JuLang toolchain worth having. It reads specs written in the everyday layer of the language (see the [design](design.md)), runs its examples, and serves its actions in a line-based session. It is the reference interpreter from the design, without everything that needs a solver.

The spec of ju0 is in [`spec/ju0/`](../spec/ju0). It is written in JuLang, and it is the only source of truth. Nothing else describes what ju0 does. This page explains how to use the spec.

The spec uses the standard library in [`std/`](../std): `std.text` for joining, printing and splitting text, `std.seq` for flattening, deduplicating and counting, and `std.json` for reading and printing JSON. These are ordinary JuLang modules with their own examples and theorems. Like any other module a spec uses, they go on the command line, as in `ju0 check spec/ju0/lexer.ju std/text.ju std/seq.ju`.

| File | Defines |
| --- | --- |
| `lexer.ju` | Characters to tokens, including the layout tokens `TNewline`, `TIndent` and `TDedent`, and the comment ban |
| `syntax.ju` | The syntax tree, the canonical token form of every tree (`emit`), well-formedness, and a parser with theorems that it inverts `emit` |
| `eval.ju` | Values and their total order, loading and static checks, type boundaries and refinements, evaluation, action steps, built-in methods, examples, error messages |
| `explore.ju` | Sampling theorems for a counterexample; searching random traces of actions and queries for a failing call, or for one that tells two specs apart, then shrinking the trace; and changing each boundary to see whether an example notices |
| `cli.ju` | What `check`, `run`, `explore`, `boundaries`, `pin`, `diff` and `fmt` print for a list of source files, exact output formats, exit codes, and the end-to-end acceptance examples |
| `main.ju` | The command line: `ju0 check`, `ju0 run`, `ju0 explore`, `ju0 boundaries` and `ju0 pin`, each on `<file>...`, `ju0 diff <old> <new> <file>...` and `ju0 fmt <file>`; reading the files, and usage errors |

## What ju0 runs

The input language, called the ju0 subset here:
- a `module` header with optional `owners`, `edition` and `verify` lines;
- `type` aliases with `where` refinements, `record` with fields and invariants, `enum` with payloads, `const`;
- type parameters on records, enums and defs: `record Box[T]`, `enum Tree[T] { Leaf, Node(T) }`, `def unbox[T](b: Box[T]) -> T`;
- `def` with an inline expression or an indented block of `let`s ending in an expression;
- `state volatile` and `state durable`, which differ only between runs of a program: a run starts with each volatile variable at its initial value, and with each durable one where the last run left it. A `cli` surface is one run per call; an `http` surface keeps both across the requests of one run;
- `action` and `query` with `let`s and `when … =>` arms, and primed assignments in arm blocks;
- top-level `invariant`, checked after every action step;
- `step property`, also checked after every action step, which relates the state before it to the state after: `x` is a state variable's value before the step and `x'` its value after, and a query reads the state before. A violation is error E422;
- `example` blocks with `let`, `check` and `repeat`;
- holes: `?name` stands for an expression not decided yet. `ju0 check` lists each hole and the item it is in. Reaching one is error E423, which shows the values in scope, such as `hole ?full reached with by = 3, n = 0`. Exploring shrinks a trace to the shortest way to reach it, and skips a theorem that needs it;
- a clock: `uses clock: Clock` declares one, and `clock.now()` reads the time, an `Int` that starts at 0. Actions, queries, invariants and step properties can read it; defs, types and record invariants can't, as with state (E314). Time moves only when an example, or a line of a `ju0 run` session, says `advance n`, for a Nat `n`; `advance` in a module without a clock is error E424. `ju0 explore` draws `advance` steps between the calls of a trace, so a trace can show how much time passed. ju0 has no other capabilities, and a module has at most one clock;
- `use a.b.{x, Y}` and `use a.b.x`, which bring types, consts and defs of another module into scope; using an enum brings its constructors;
- a `surface cli`, below;
- expressions: integers, strings, booleans, names, calls with positional or named arguments, fields, indexing, unary and binary operators, lambdas, `if … then … else`, `match … { … }`, record literals with `..base` updates, sequence and set literals, and `{}`.

Built-in methods, each defined in `eval.ju` (a method without arguments can drop its parentheses):

| Receiver | Methods |
| --- | --- |
| `Seq` | `len`, `get`, `contains`, `index_of`, `slice`, `map`, `filter`, `all`, `any` |
| `Set` | `len`, `contains`, `add`, `remove`, `to_seq`, `all`, `any` |
| `Map` | `len`, `get`, `get_or`, `put`, `remove`, `keys`, `values`, `map_values`, `all`, `any` |
| `String` | `len`, `chars` |
| `Option` | `is_some`, `is_none`, `unwrap`, `get_or`, `or`, `map`, `all`, `any` |
| `Result` | `is_ok`, `is_err`, `unwrap`, `ok` |

ju0 also reads the parts of the precision layer it can't run, so a spec that uses them still loads:
- a declarative `def` (an indented `ensures`) has no body to run, and calling it is error E419;
- `forall` and `exists` parse anywhere a lambda can stand, and evaluating one is error E420;
- a `theorem` needs a prover, so `ju0 check` lists it as `skip <name>`, and `ju0 explore` tests it on drawn values.

Not in ju0: `choose`, `sample`, temporal properties, witnesses, capabilities, oracles, surfaces other than `cli` and `http`, and budgets. When a spec loads, ju0 checks its names, effects, type names and arities, and assignments. It checks the types of values only at boundaries (parameters, results, fields, state and constants), not statically.

A `surface cli` is the spec of a command-line program, run once per call:

```ju
surface cli tally
  command "add <n>"
    let Some(k) = digits(n)
      else None => exit 64 stderr "not a number: " ++ n ++ "\n"
    call add(k)
    on t => exit 0 stdout "total " ++ text(t) ++ "\n"
  command "runs"
    call seen()
    on 0 => exit 1
    on r => exit 0 stdout text(r)
```

- The first command whose usage fits the arguments runs. A usage is words separated by single spaces: the first is the command's name, a word like `add` must be given as it is, `<n>` binds one argument as a `String`, and `<ns...>` binds one or more as a `Seq[String]`, up to the next plain word. A usage that doesn't follow these rules is error E316.
- A command's `let`s run in order. `let P = e` binds the names in pattern `P`. When the value doesn't fit `P`, the arm after `else`, on its own indented line, replies instead; with no arm that fits, it is error E409.
- `call e` evaluates `e`, which may call actions, and the first `on` arm whose pattern fits its value replies.
- A reply is `exit e`, then optionally `stdout e` and `stderr e`: an exit code in 0..255 (error E425 otherwise) and the exact text of each stream.
- When no command fits, the `otherwise` reply runs, or, without one, exit 64 with the usage of every command on stderr.

A `surface http` is the spec of an HTTP API. Its routes take the place of commands:

```ju
surface http tictactoe
  route "POST /games/{game}/moves"
    body json Move
      else 400 json "bad move"
    let Some(g) = nat_of(game)
      else None => 404
    call play(g, body)
    on Some(Ok(s)) => 200 json s
    on Some(Err(r)) => 422 json r
    on None => 404
```

- A request is a call of three words: its method, its path without the query string, and its body, if it has one. A route's usage is a method (`GET`, `POST`, `PUT`, `PATCH` or `DELETE`) and a path. The first route whose method is the request's, and whose path has as many `/`-separated segments with the same plain ones, runs. A segment `{x}` binds `x` as a `String`.
- `body json T` decodes the body as JSON into a value of type `T`, bound as `body`. A body that isn't JSON, or doesn't fit `T` and its refinements and invariants, gets the reply after `else`, or `400` with no body.
- A reply is a status, then optionally `json e`: the value of `e` as JSON. The status must be in 100..599 (error E426 otherwise). When no route fits, the `otherwise` reply runs, or `404`.

A value and its JSON: `Int` and `Nat` are numbers, `String` a string, `Bool` `true` or `false`; `Seq` and `Set` are arrays; a record is an object of its fields, where a missing `Option` field is `None`, and other keys are ignored; `None` is `null` and `Some(x)` is `x`; a constructor without a payload is its name as a string, `Circle(2)` is `{"Circle": 2}` and `Box(1, 2)` is `{"Box": [1, 2]}`; a `Map` with `String` keys is an object, and any other `Map` an array of `[key, value]` pairs. ju0 prints JSON with no spaces and object keys in order. It reads integers only, strings with the escapes `\"`, `\\`, `\/`, `\n` and `\t`, and no repeated keys.

`ju0 exec <files...> -- <args...>` runs one call of the first file's surface: error E317 if it has none. For an `http` surface the arguments are a request, and ju0 prints its status and JSON body, as `201 0`, and exits 0. ju0 keeps durable state in `.ju0-store` in the current directory: it holds the arguments of every run that ended without an error, and each run replays them before its own. That is slow, and obviously correct; a cache entry for the same spec may keep its state any way it likes. A run that ends in an error exits 2, prints the error, and changes no state.

`ju0 gate <files...> -- <program...>` checks a program that claims to implement the first file's surface, written in any language, against the spec:
- It first explores the spec, as `ju0 explore` does. If a theorem, invariant or step property fails, the spec contradicts itself, so there is nothing to hold the program to: the gate prints explore's report and exits with its code without running the program. Otherwise the verdict starts with explore's summary.
- It draws 100 traces of 1 to 5 calls from the surface. Each call is a command's usage with its arguments drawn from a pool of words, the way `explore` draws values: small numbers, short strings, and the spec's own literals. Some calls are a single word, to exercise the `otherwise` reply.
- It runs each trace in a new empty directory, so the program starts from its initial state. Each call runs the program with the call's arguments added, and empty stdin. A word of the program that names a file in the current directory becomes an absolute path, so `python3 tally.py` works from anywhere.
- It compares each call's exit code, stdout and stderr with what `ju0 exec` gives for the same trace. It prints the shortest trace that differs, up to its first differing call, and how many traces differ. It exits 0 when none differ, and 1 otherwise.

For an `http` surface, the gate starts the program once for each trace, in a new empty directory, with the environment variable `PORT` set to a free port. It waits up to 10 seconds for the port to accept connections, sends the trace's requests one at a time, and stops the program after the last. It compares each response's status, and its body read as JSON with object keys in order, with the spec's answer. A request that ends in an error in the spec is answered `500` with no body.

Each call's arguments are drawn from the pool, or, half the time, from the words in the answers earlier in the same trace, so a call can use an id an earlier call returned. A body is a drawn value of its type as JSON, or, a quarter of the time, a word from the pool.

A call that can't start, or ends without an exit code, ends its trace, and the verdict shows it as `got nothing`. The draw is fixed, so the same spec always gets the same traces, and a deterministic program gets the same verdict.

`ju0 serve <files...>` serves the first file's `http` surface on `127.0.0.1` at port `PORT`, or 8080, so `curl localhost:8080/games` asks the spec itself. Each request is answered as the spec says, with state kept in memory across requests, and lost when ju0 stops. It is error E317 if the file has no `http` surface, and error E002 if ju0 can't listen on the port.

A `ju0 run` session line `reach goal` asks the spec a question: which calls, from the session's state, make `goal` true? `goal` is a `Bool` expression over state, as an invariant is. ju0 explores with `goal`'s negation as the only invariant, drawing calls to actions only, since queries can't change state, and adds the goal's literals to the pools, so `reach "abc" in links` can draw `"abc"`. It tries traces of 1 call, then 2, and so on up to 10, and prints the first it finds, shrunk, under `reached`. A goal that holds already is `reached` with no calls. A call that fails on the way is printed as an error, with the trace that led to it. When no trace reaches the goal, ju0 says so; the search is random, so that is no proof the goal can't be reached. The session's state stays as it was.

`ju0 check`, `ju0 run`, `ju0 explore` and `ju0 boundaries` take one or more files. The first file's examples run, its actions serve the session, its theorems, actions and queries are explored, or its boundaries are tried. The other files are modules it may use, found by the name in their `module` line, not by their path. An error names the file it is in.

```
$ ju0 check tests/conformance/counter.ju
ok   counts_up
ok   stops_at_ten
examples: 2, failed: 0
$ printf 'inc(by: 2)\nlet x = get()\n' | ju0 run tests/conformance/counter.ju
= 2
x = 2
$ ju0 check tests/conformance/app.ju tests/conformance/shapes.ju
ok   areas_add_up
FAIL other_names_stay_out: error[E401] unknown name unit
examples: 2, failed: 1
$ ju0 explore tests/conformance/ledger.ju
FAIL error[E412] invariant bounded violated
  post(e: Entry { who: "", amount: 1 }, kind: Debit(1000))
theorems: 0, failed: 0
traces: 1, failed: 1
$ ju0 explore tests/conformance/numbers.ju
ok   doubles
FAIL small: counterexample
  x: 100, ys: []
skip keeps_length
theorems: 3, failed: 1
traces: 0, failed: 0
```

`ju0 explore` finds spec bugs no example covers. It tries each theorem of the first module on 100 draws for the `forall`s it starts with. On the first counterexample, or the first error, it shrinks the values while the theorem fails the same way: an integer toward 0, a string to one earlier in its pool, `true` to `false`, a collection to one with an element fewer or smaller, and a record or constructor to one with a part smaller. Then it prints them. A theorem that needs a declarative def or another quantifier is skipped: ju0 can't evaluate it. Then it runs up to 100 traces of 10 random calls to the first module's actions and queries. Each argument is drawn from its parameter's type, from small pools of boundary values: `0`, `1`, `-1`, `10`, `100`, `""`, short collections, every variant of an enum. Each module adds its own integer and string literals to the pools, so draws reach its limits, such as `50` in `n < 50`, and its sample strings. A draw outside a refinement or a record invariant is outside the type, so that call is skipped. An action or query that no trace called is listed as `never called`, so a type no pool value fits can't make exploring pass without testing it. A trace fails when a call breaks an invariant or a step property, or ends in an error. ju0 then shrinks the trace while the same error remains: it drops calls, makes two adjacent `advance` steps one, and makes arguments smaller the way it shrinks a counterexample. Then it prints the trace. The random numbers come from a 64-bit linear congruential generator with a fixed seed, all specified in `explore.ju`, so every entry finds the same trace.

`ju0 boundaries` asks which boundaries the examples decide. Outside its examples, theorems and declarative defs, it changes the first module one boundary at a time: it flips each `<`, `<=`, `>` and `>=` between strict and not, and leaves out each guarded `when` arm of an action or query. After each change it runs the examples and samples the theorems again. A boundary is pinned when the change alters the outcome of some example or sampled theorem, or stops the spec loading. Each unpinned one is listed with the item it is in, as it is and as it could be. Under it is the shortest trace that tells the two specs apart, if traces of up to 10 calls find one: ju0 searches traces of 1 call, then 2, and so on, and shrinks the first one whose calls give something different under the changed spec. The last call of the trace shows what it gives and what it could give. The exit code is 1:

```
$ ju0 boundaries tests/conformance/counter.ju
unpinned in action inc: n + by > 10
  could be: n + by >= 10
  inc(by: 10) gives 10, could give 0
unpinned in invariant small: n <= 10
  could be: n < 10
  inc(by: 10) gives 10, could give error[E412] invariant small violated
boundaries: 3, unpinned: 2
```

Each unpinned boundary is a question for the author: an example at the boundary answers it. Some flips change nothing, such as `a < b` in `if a < b then a else b`, and no example can pin them. The ju0 spec's own boundaries are pinned except for a handful of that kind.

`ju0 pin` writes those examples. For each unpinned boundary with a trace, where the spec's answer is a value, it prints an example that makes the trace's calls and checks the last one gives what the spec gives now. Appended to the spec, the examples pass and pin those boundaries:

```
$ ju0 pin tests/conformance/counter.ju
example pin_1
  check inc(by: 10) == 10
```

An example can't check that a call fails, so a boundary where the spec gives an error is left for the author, and so is one no trace tells apart. Rename the examples once appended; they are named by number only.

`ju0 fmt file.ju` prints a spec in its canonical layout: the canonical token form `emit` gives, one line per statement, two spaces an indent, and a blank line between items, but none between one-line items that start with the same keyword. A line wider than 100 characters breaks at its widest outermost bracket group, one element a line. JuLang has no comments, so formatting loses nothing, and formatted text parses back to the same module.

`ju0 diff old.ju new.ju` shows a change to a spec as changed behaviour. The two first modules share the files that follow. It runs the old spec's examples on the new spec and lists each one whose outcome changes. Then it searches, the way `ju0 boundaries` does, for the shortest trace of each kind of change. A trace is breaking when the first call that gives something else in the new spec gave a value in the old one; a client may rely on that value. It is refining when that call failed with an error in the old spec and gives a value in the new one, so the change removes a failure and breaks no client that worked. A trace whose first difference is of the other kind doesn't count. ju0 prints a breaking trace and a refining trace, if it finds them; with both, the change is incomparable. It exits with 1 when an example changed or it found a breaking trace, and with 0 for a change that only refines:

```
$ ju0 diff tests/conformance/counter.ju tests/conformance/counter_doubled.ju
changed example counts_up: ok
  now: FAIL check failed: inc(by: 3) == 3
breaking trace:
  inc(by: 1) gave 1, now gives 2
$ ju0 diff tests/conformance/halving.ju tests/conformance/halving_strict.ju
breaking trace:
  half(by: 1) gave 10, now gives 0
refining trace:
  half(by: 0) gave error[E403] division by zero, now gives 0
```

The search is random and bounded, so a change for which ju0 finds no breaking trace may still break a client; ju0 reports what it found, not a proof.

A reviewer who doesn't read the spec's formulas can still review the change from this.

## The cache

The design says the implementation is a cache: you can delete it and regenerate it from the spec, and it is trusted only after it passes checks. This repository works the same way.

- The spec, the conformance cases and the tooling are in git. The implementation is not.
- The current implementation is a Rust crate in `cache/ju0/`. Git ignores this folder. The crate's `receipt` file names the spec it was made from, as a key: a hash of `spec/ju0/*.ju`. `make key` prints the key of the spec as it is now.
- `make check` is the gate. It refuses a missing or stale entry. If the entry is current, it builds the entry and runs:
  - the conformance cases in [`tests/conformance/`](../tests/conformance), each a command, an exit code and the exact output, taken from the spec's examples;
  - the spec's own examples, run by the entry (`make self`);
  - a differential test (`make differential`). It mutates the conformance programs and generates session lines. Then it checks that the entry prints what the spec says it prints: for each case, the entry runs `check_sources`, `explore_sources` or `run_session` from `cli.ju` and compares. The seed is the cache key, so a spec always gets the same verdict, and each change to it explores new cases. A case too deep for the spec's evaluator, which the entry runs under the same limit, decides nothing and is counted apart. `make differential CASES=5000 SEED=7` searches further;
  - the entry's own tests and lints.
- `make mutants` tests the gate itself. It plants one small bug at a time in a copy of the entry, such as `<` for `<=` or `&&` for `||`. Then it runs the checks that come from the spec. A mutant that passes them all shows behaviour the spec's checks leave open: add an example to the spec, or a conformance case, that the mutant fails.
- The remote cache is the GitHub release named `cache`. Its assets are entries named by key, such as `ju0-23fc44f7d55f86a3.tar.gz`. `make publish` runs the gate and uploads the entry under the current key. `make fetch` downloads the entry for the current key, or reports a cache miss. CI fetches, then runs the gate.
- A versioned release publishes the entry's source as `ju0-<version>-src.tar.gz`. Publishing it starts a workflow that builds ju0 for Linux, macOS and Windows on x86-64 and Arm64, runs the conformance cases against each binary, and attaches the binaries that pass.

## Materializing the spec

When `spec/ju0/` or `std/` changes, the key changes, and every entry is stale. Someone, a person or a coding agent, materializes the spec again:

1. **Start from the last entry.** `make fetch` gets the entry for the current key if one exists. Otherwise, start from the previous entry, since most spec changes need a small code change.
2. **Brief.** Give the materializer the files in `spec/ju0/` and `std/`, the conformance cases, and this brief:

   > `spec/ju0/`, with the modules it uses from `std/`, is the complete spec of a CLI called `ju0`, and `cache/ju0/` is its implementation. Change the implementation so it does exactly what the spec says: no behaviour the spec doesn't define, and none left out. Every `example` in the spec is an acceptance test, and so is every case in `tests/conformance/`. Mirror new examples as tests in the implementation. Then write the output of `make key` into `cache/ju0/receipt` as `spec <key>`, and run `make check`.

3. **Gate.** `make check` is the only judge. Its failures are the counterexamples: a conformance case names the command, and the expected and actual output; a failed example names the check. Feed them back to the materializer until the gate passes.
4. **Publish.** `make publish` puts the entry in the remote cache, so CI and everyone else get it from there.

A conformance case is part of the spec's acceptance tests, not of the entry. Derive each expected output from the spec, never from an entry's output.

## How to bootstrap

**Stage 0: materialize ju0 by hand.** This is done: the Rust entry is the first one. Another entry, in any language, starts from an empty `cache/ju0/` and the brief above.

The acceptance tests are the examples:
- `lexer.ju`: layout, brackets, symbols, primes, strings, and every lexical error;
- `syntax.ju`: precedence, associativity, guards, blocks, headers, error positions and rendering;
- `eval.ju`: integer division, unbounded integers, the total order of values, error codes, and the depth of calls;
- `explore.ju`: drawing values from types, sampling theorems, finding a failing trace, shrinking counterexamples and traces, and pinning boundaries;
- `cli.ju`: whole programs through `check`, `run` and `explore`, with exact stdout, stderr and exit codes.

**Stage 1: ju0 runs specs.** `ju0 check` runs the examples of any spec in the subset, and `ju0 run` drives its actions. JuLang can now describe small state machines, and every new spec in the subset is executable.

**Stage 2: ju0 checks its own logic (done).** The ju0 spec is written in the subset, except `main.ju`, whose surface needs capabilities. `make self` has ju0 run the spec's own examples: the lexer's, the parser's, and the end-to-end examples of `cli.ju`, which lex, parse, load and run programs with the lexer, parser and evaluator written in JuLang. The parser in `syntax.ju` is constructive. Its declarative definition is now a theorem about it: `parse` inverts `emit`, and fails at the first token no well-formed module can continue with. Until a solver exists, testing links the two. The parser must pass every `syntax.ju` example, and must invert `emit` on a module that uses every form. `make self` also explores every spec file, which samples the theorems ju0 can evaluate: that `emit` is injective, that integers and strings lex back to what was printed, and that division, remainder and the order of values agree with the meta language.

After that, ju1 is specified in JuLang, materialized by agents, and checked by ju0 running ju1's examples. From there the toolchain grows as the design describes.

## Decisions the spec makes

These are deliberate choices. They're listed here because the spec can't carry prose.
- **Effects are checked when a spec loads, not when it runs.** A `def`, a `const`, a state initializer, a refinement, a record invariant, an `ensures` or a theorem is pure. It may not use state, a query or an action. An action, a query, a top-level invariant or a step property reads state, so it may not use an action. Only examples and session lines may call actions. A breach is error E314, before any example runs, as a compiler refuses an undeclared effect. The kind of item is its effect declaration, so there is no separate `needs` list to keep in sync.
- **Names are resolved when a spec loads.** A name in a type, record, const, def, state, action, query, invariant, step property or theorem that is not a local, a constructor, or a value of the module or one it uses is error E315. So is a constructor in a pattern that names none, which would otherwise never match. Examples are tests, so a name they get wrong fails only that example, at run time, with E401.
- **Examples are indented blocks**, like every other block. Braces join lines in the lexer, so a braced example couldn't separate its statements.
- **`match` uses braces and commas** (`match s { A => 1, B => 2 }`), so a match works inside any expression, including lambdas and arguments.
- **A zero-argument method can be called without parentheses** (`xs.len`, `m.keys`).
- **Integer division and remainder round toward negative infinity.** The meta-language uses the same rule, so `x / y` in the spec means floor division.
- **Sets and maps are kept sorted** by a total order on values defined in `eval.ju`, so printing, iteration and `keys` are deterministic.
- **Functions can't be stored or compared.** A lambda can be passed to a built-in method and applied, but putting one in a collection, a record, state, or `==` is error E417.
- **Lambdas never step.** A lambda created in an example runs in read context, so an action can only run as a statement-level step of an example or a session line. A lambda sees state as it was when the lambda was created.
- **A session's output is a function of all its input.** An implementation may print each line's result as soon as it's computed, because timing isn't observable.
- **Surfaces call `def`s directly.** ju0 is stateless, so its CLI surface maps commands to pure definitions.
- **Modules are found by name, not by path.** `use geo.shapes.x` needs some given file to start with `module geo.shapes`. Where that file lives is the caller's business, so a spec reads the same wherever it is checked out.
- **Use doesn't re-export, and only pure things cross modules.** A module can use the types, consts and defs another module defines, not ones it uses itself, and not state or actions. A module's state belongs to the module that runs.
- **Type parameters accept anything until a boundary names them.** Inside `record Box[T]`, a literal `Box { item: x }` takes any `x`, and so does `unbox[T](b: Box[T])`. Where a parameter, result, field or state has an applied type like `Box[Nat]`, each field of the record, or each payload of the variant, must have its type with `T` replaced by `Nat`. That is one level deep, as a plain record is checked only by its name. Wrong arity, as in `Box` or `Box[Int, Int]`, is error E303 when the spec loads.
- **A single used name is never braced.** `use a.b.x`, not `use a.b.{x}`: each tree has one written form, so `parse` stays the inverse of `emit`.
- **Recursion is bounded, so everything finishes.** In ju0 only calls to defs and queries can recur, and at most 10000 may be in progress at once. One more is error E421. So every example, session line and explored call ends, even on drawn values like `-1` that a recursion never counts down from. A step budget, for time rather than depth, is ju1 work.
