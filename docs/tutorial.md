# Writing a spec

This page walks through one small spec, a shopping cart, with ju0. Every output shown is what ju0 prints. For what each form means, see [ju0](ju0.md). For why the language is built this way, see the [design](design.md).

## Data

```ju
module cart

type Qty = Nat where self <= 10

record Line
  item: String
  qty: Qty
```

`Qty` is a `Nat` of at most 10. The refinement is checked wherever a value crosses a boundary: a parameter, a result, a field or a state variable. A `Line` with `qty: 11` can't exist.

## State and actions

```ju
state volatile
  lines: Seq[Line] = []

action add(item: String, qty: Qty) -> Nat
  when lines.len >= 3 => lines.len
  otherwise =>
    lines' = lines ++ [Line { item, qty }]
    lines'.len

query total() -> Nat
  otherwise => count(lines)

def count(ls: Seq[Line]) -> Nat = if ls.len == 0 then 0 else ls[0].qty + count(ls.slice(1, ls.len))
```

An action takes the first arm whose guard holds. `lines'` is the value of `lines` after the step. A query reads state and changes nothing, and a `def` is pure: it can't read state at all. ju0 refuses a spec that breaks these rules when it loads it, before anything runs.

## What must always hold

```ju
invariant small: total() <= 30

step property lines_only_grow:
  lines'.len >= lines.len

theorem counts_add_up:
  forall ls: Seq[Line]: count(ls) <= 10 * ls.len
```

An invariant is checked after every action step. A step property is too, and relates the state before the step, `lines`, to the state after it, `lines'`. A theorem is a claim about every value of its types.

## Examples

```ju
example adding_counts
  check add(item: "tea", qty: 2) == 1
  check add(item: "jam", qty: 3) == 2
  check total() == 5
```

Each example starts from the initial state and runs its checks in order.

```
$ ju0 check cart.ju
skip counts_add_up
ok   adding_counts
examples: 1, failed: 0
```

ju0 has no prover, so `check` skips the theorem.

## Leaving a decision for later

A `?name` hole stands for an expression you haven't decided yet. Write the guard as `when ?full => lines.len`, and the spec still loads and runs:

```
$ ju0 check cart.ju
hole ?full in action add
skip counts_add_up
FAIL adding_counts: error[E423] hole ?full reached with item = "tea", qty = 2, lines = []
examples: 1, failed: 1
```

When a run reaches the hole, ju0 stops and shows the values in scope, so you decide what should happen in a real situation: here, whether a cart with no lines is full.

## Driving it by hand

`ju0 run` reads one line at a time: an expression, an action call, or a `let`.

```
$ printf 'add(item: "tea", qty: 4)\nlet n = total()\nadd(item: "x", qty: 11)\n' | ju0 run cart.ju
= 1
n = 4
! error[E411] value 11 violates the refinement of Qty
```

A line can also ask a question. `reach` and a condition on the state finds the calls that get there:

```
$ printf 'reach total() == 30\n' | ju0 run cart.ju
reached
  add(item: "", qty: 10)
  add(item: "", qty: 10)
  add(item: "", qty: 10)
```

The answer is the shortest trace ju0 found, and the session's state doesn't change. When ju0 finds no trace, it says so. That often shows a constraint nobody intended.

## Looking for bugs no example covers

`ju0 explore` tests each theorem on drawn values, then runs random traces of the actions and queries, looking for a broken invariant or a failing call.

```
$ ju0 explore cart.ju
ok   counts_add_up
theorems: 1, failed: 0
traces: 100, failed: 0
```

Delete the guard `when lines.len >= 3 => lines.len`, and the one example still passes. Exploring finds the bug:

```
$ ju0 explore cart.ju
ok   counts_add_up
FAIL error[E412] invariant small violated
  add(item: "", qty: 3)
  add(item: "", qty: 10)
  add(item: "", qty: 10)
  add(item: "", qty: 3)
  add(item: "", qty: 5)
theorems: 1, failed: 0
traces: 16, failed: 1
```

The trace is shrunk before it's printed: calls are dropped, and arguments made smaller, while the same error remains. A false theorem gets a shrunk counterexample the same way. With `xs: Seq[Nat]` instead of `Seq[Line]`, nothing bounds the elements, and:

```
FAIL bounded: counterexample
  xs: [100]
```

The random choices come from a fixed seed, so every run, and every implementation of ju0, finds the same trace.

## Asking which boundaries the examples decide

Each comparison and guard in a spec is a decision: is a cart with 3 lines full, or one with 4? `ju0 boundaries` flips every `<`, `<=`, `>` and `>=` between strict and not, leaves out each guarded arm, and lists the changes no example notices:

```
$ ju0 boundaries cart.ju
unpinned in type Qty: self <= 10
  could be: self < 10
  add(item: "", qty: 10) gives 1, could give error[E411] value 10 violates the refinement of Qty
unpinned in action add: lines.len >= 3
  could be: lines.len > 3
  add(item: "", qty: 0)
  add(item: "", qty: 0)
  add(item: "", qty: 0)
  add(item: "", qty: 0) gives 3, could give 4
unpinned in action add: when lines.len >= 3
  could be: left out
  add(item: "", qty: 0)
  add(item: "", qty: 0)
  add(item: "", qty: 0)
  add(item: "", qty: 0) gives 3, could give 4
unpinned in invariant small: total() <= 30
  could be: total() < 30
unpinned in step property lines_only_grow: lines'.len >= lines.len
  could be: lines'.len > lines.len
  add(item: "", qty: 0)
  add(item: "", qty: 0)
  add(item: "", qty: 0)
  add(item: "", qty: 0) gives 3, could give error[E422] step property lines_only_grow violated
boundaries: 5, unpinned: 5
```

Under each boundary is the shortest trace ju0 found that tells the spec from the changed one: what its last call gives now, and what it could give. The fourth `add` gives 3 because the cart is full; with `>` it would give 4. An example at a boundary pins it, and the trace is that example almost written: one that adds a fourth line and checks that the cart still has 3 pins both the guard of `add` and its comparison. A boundary with no trace, like `total() <= 30` here, is one no trace of 10 calls tells apart. It may change nothing at all, or it may need a longer trace.

`ju0 pin` writes those examples, deciding each boundary the way the spec decides it now:

```
$ ju0 pin cart.ju
example pin_1
  check add(item: "", qty: 10) == 1

example pin_2
  let r = add(item: "", qty: 0)
  let r = add(item: "", qty: 0)
  let r = add(item: "", qty: 0)
  check add(item: "", qty: 0) == 3
```

Append them, rename them, and `ju0 boundaries` is left with only `total() <= 30`. If an example says the opposite of what you meant, the spec is wrong, not the example: change the spec, and the example with it.

## Time

A spec that needs the time declares a clock and reads it with `clock.now()`. The clock starts at 0 and moves only when an example says so:

```ju
uses clock: Clock

state volatile
  last: Int = 0

action tick() -> Int
  let now = clock.now()
  otherwise =>
    last' = now
    now

example waits
  advance 3
  check tick() == 3
```

A def can't read the clock: pass it the time instead, so the def stays a plain function of its arguments. Exploring draws `advance` steps between calls. With `invariant early: last < 5`, ju0 finds that waiting breaks it:

```
$ ju0 explore ticking.ju
FAIL error[E412] invariant early violated
  advance 5
  tick()
theorems: 0, failed: 0
traces: 1, failed: 1
```

## Reviewing a change

Say a change to the cart drops the guard `when lines.len >= 3 => lines.len` from `add`, and saves the result as `cart_new.ju`. `ju0 diff` shows what the change does, not which lines it touches. It runs the old examples on the new spec, and searches for the shortest trace that gives something else:

```
$ ju0 diff cart.ju cart_new.ju
breaking trace:
  add(item: "", qty: 0)
  add(item: "", qty: 0)
  add(item: "", qty: 0)
  add(item: "", qty: 0) gave 3, now gives 4
```

No old example notices the change, but the fourth `add` used to give 3 and now gives 4. Whether that is the intended change is a question for the reviewer, and the trace is the evidence. The trace is breaking because the old call gave a value, and a client may have relied on it. A change that only turns failures into values, such as a new guard in front of a division by zero, shows a refining trace instead, and `ju0 diff` exits with 0.

## Generic types

Records, enums and defs can take type parameters:

```ju
record Box[T]
  item: T

def unbox[T](b: Box[T]) -> T = b.item
```

Inside `unbox`, `T` accepts anything. Where a boundary names an applied type such as `Box[Nat]`, the fields are checked against it.
