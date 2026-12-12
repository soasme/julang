# JuLang: an agent-native verified language

Dec 13, 2026 · @Ju · revision 3

## Thesis

JuLang is a systems language built for a world where agents write most of the code. Humans write the intent: types, contracts, effect limits and performance budgets. Agents write the implementation and the proofs. A small kernel is the referee. Every build ends in a receipt that says exactly what was proved, measured, checked at runtime or assumed, and who approved each assumption.

The name comes from 矩 (jǔ), the carpenter's square. The same tool draws a right angle and checks one, so it both builds and verifies, which is the language's whole job. It is also half of 规矩 (guīju), "rules" or "proper standards".

The point is to change what humans review. Today a reviewer reads a 5,000-line diff and hopes. In JuLang, the approval gate is a 40-line spec change and a receipt. The code underneath stays readable, and people read it when they debug, but they don't have to read it to approve it. Agents can rewrite an implementation at will. The kernel rejects anything that breaks the spec, uses authority it wasn't granted, or exceeds a budget.

Three bets make this work. Each has a test that can falsify it (see Roadmap, phase 0):

1. **Proofs are cheap when agents write them.** Hand-written proofs were always the bottleneck of formal methods. Agents iterating against counterexamples remove most of that cost.
2. **Specs are the new source of truth, so they get first-class tooling.** A weak spec is the new bug, and JuLang treats spec quality as a compiler concern.
3. **Trust must be small and checkable.** Everything trusted has to be tiny, explicit, listed in the receipt, and checkable again by anyone, years later.

JuLang asks: "how do we make a human's intent impossible for an agent to violate quietly?"

Put another way, borrowing a line from Lauren Tan: ["the language you choose is a form of agent harness"](https://x.com/poteto/status/2130810986537885779). JuLang moves the harness out of prose files and into the language itself.

## Workflow

The agent loops against the compiler on its own. A human enters only at the two ends: writing intent, and reviewing the spec diff and the receipt.

```
 human ── writes ──▶ .jus spec (owned)
                         │
                         ▼
          agent ⇄ ju server: check · obligations · counterexample · try-proof
                         │  (inner loop: seconds, no human)
                         ▼
          protected CI gate: rebuild + kernel replay ──▶ receipt
                         │
                         ▼
 human ── reviews ──▶ spec diff + hatch diff + receipt   (outer loop: small by design)
```

The inner loop runs in seconds. Only the protected CI gate (see Trust model) produces a receipt that can approve a merge. Receipts built locally are advisory.

## Design principles

1. **The language is the harness.** Rules that would otherwise live in AGENTS.md or a style guide are built into the grammar, the type system and the compiler.
2. **No comments, no free prose.** Every piece of source text either runs or names something that runs. Unchecked text drifts, and agents copy it.
3. **Intent and implementation live apart.** Specs sit in their own files with their own owners. An agent can rewrite an implementation freely, but no spec, policy or escape hatch changes without an owner's approval.
4. **Every claim is classified.** A receipt line is `certified` (checked by the kernel), `attested` (reported and signed by the CI gate), `measured`, `runtime-checked` or `assumed`. Nothing goes unlisted.
5. **Find proofs anywhere, check them in one place.** Solvers, tactics and agents are untrusted proof finders. A small kernel checks every certificate.
6. **Performance and authority are part of correctness.** Cost, allocation, stack, panic-freedom and what a module does with its capabilities are spec clauses, enforced like types.
7. **One construct per job.** One iteration form, one error mechanism, no syntactic macros, no user operator overloading, one canonical format. Fewer ways to write a thing means fewer patterns for agents to copy wrongly.
8. **Diagnostics are an API.** Every error is structured, versioned data with a counterexample and candidate fixes, because the main reader is an agent.
9. **No aliasing of mutable state, no ambient authority.** These two rules keep proofs small enough for automation to succeed most of the time. The one ambient capability, `observe`, is write-only and cannot influence results (see Effects as capabilities).
10. **The right thing is the easy thing.** Illegal states are unrepresentable, capabilities enforce architecture, and every deprecation ships with an automatic migration.
11. **Nothing on the verdict path calls a model.** The compiler, kernel, spec audit and receipt are deterministic. AI-assisted tools live in `ju assist` and never change whether a build passes.
12. **Adopt gradually, assure precisely.** Assurance is chosen per module, and the receipt says which level each module reached.

## The intent layer

Every JuLang module is a pair:
- a spec file (`.jus`), owned by humans;
- an implementation file (`.ju`), which anyone may change, agents included.

Tests that agents write live in a third kind of file (`.jut`; see Packages). The spec is the module's whole public contract. Callers, and proofs about callers, see only the spec.

```ju
spec module cache
  owners storage_team
  edition 2027
  assurance proved+budgets

type Cache[K: Hash + Eq + Copy, V]
  ghost model entries: Map[K, V]
  ghost model capacity: usize
  invariant fits: capacity > 0 && entries.len <= capacity

fn new(capacity: usize, seed: HashSeed) -> Cache[K, V]
  requires capacity > 0
  ensures result.entries == Map.empty() && result.capacity == capacity
  alloc <= capacity * (3 * size_of[K] + 2 * size_of[V] + 16) + 64
  nopanic

fn get(c: Cache[K, V], k: K) -> Option[proj V] of c
  ensures result == c.entries.get(k)
  cost worst <= 30 + K.hash_cost + 2 * c.capacity * K.eq_cost
  cost expected <= 30 + K.hash_cost + 2 * K.eq_cost assuming uniform_hash(K)
  alloc 0
  nopanic

fn put(inout c: Cache[K, V], k: K, own v: V) -> Option[(K, V)]
  modifies c.entries
  ensures c.entries.get(k) == Some(v)
  ensures k in old(c.entries)
    ==> result == Some((k, old(c.entries)[k])) && c.entries == old(c.entries).set(k, v)
  ensures k !in old(c.entries) && old(c.entries).len < c.capacity
    ==> result == None && c.entries == old(c.entries).set(k, v)
  ensures k !in old(c.entries) && old(c.entries).len == c.capacity
    ==> choose evicted in old(c.entries).keys:
          result == Some((evicted, old(c.entries)[evicted]))
          && c.entries == old(c.entries).remove(evicted).set(k, v)
  cost worst <= 60 + 3 * K.hash_cost + 6 * c.capacity * K.eq_cost
  cost expected <= 60 + 3 * K.hash_cost + 6 * K.eq_cost assuming uniform_hash(K)
  alloc 0
  nopanic

example evicts_one_when_full {
  var c = Cache[u32, u32].new(capacity: 2, seed: HashSeed.fixed(7))
  check c.put(k: 1, v: 10) == None
  check c.put(k: 2, v: 20) == None
  check c.put(k: 3, v: 30) != None
  check c.entries.len == 2 && c.get(3) == Some(30)
}

witness may_evict_oldest {
  var c = Cache[u32, u32].new(capacity: 2, seed: HashSeed.fixed(7))
  check c.put(k: 1, v: 10) == None
  check c.put(k: 2, v: 20) == None
  check c.put(k: 3, v: 30) == Some((1, 10))
}
```

### Rules

- **Approval.** Every change to a `.jus` file needs an owner's approval. A repository may record standing pre-approvals in its policy, for example "pure budget tightenings and added examples". Each use of a pre-approval is listed in the receipt. The compiler's change classification (below) informs approval but never replaces it.
- **Frames are explicit.** An `inout` parameter's model fields not listed in `modifies` are unchanged. Here `put` cannot touch `capacity`. The compiler proves that; it does not trust it.
- **Nondeterminism is declared and narrow.** Inside an `ensures`, `choose x in S: P` says on purpose that the implementation picks `x` from `S`. Given every declared choice, each output must be determined. Any other spot where two different results satisfy the spec is a determinacy error. A plain `exists` that leaves outputs undetermined is reported the same way.
- **`example` must be entailed; `witness` must be allowed.**
  - An `example` is a case the spec forces. The compiler proves the spec implies it, and also runs it as a test.
  - A `witness` is a case the spec must permit. The compiler proves it is consistent with the spec, which catches specs that rule out behaviour the owner wanted.
  - Only examples run as tests. Witnesses are checked against the spec alone and never run against the implementation, so a witness can't become a hidden requirement that a valid rewrite fails.
  - Examples may read ghost models. When they run as tests in `tested` modules, models come from the refinement mapping, which is itself unproved there, so the receipt marks those runs `runtime-checked`.
- **The spec's meaning is spec-owned.** Everything a spec's obligations depend on must be owned by a spec:
  - ghost function bodies;
  - the cost functions and law statements of trait impls;
  - every definition a law or `ensures` refers to.
  A spec may mention another public function, such as `Config.decode`, only through that function's own spec, never its body. Elaboration rejects a spec that reaches a definition in a `.ju` file. An agent therefore can't change what a spec means by editing an implementation.
- **Parameters in specs mean their values at entry.** `ensures c.entries.get(k) == Some(v)` refers to the `v` that was passed in, even though `own v` moved it. Specs are logic, not code, so moves don't apply to them.
- **Trait impls are declared in specs.** `impl Hash for UserId` appears in the spec of the module that owns `UserId`, together with its cost functions and any ghost definitions. Only the method bodies and the law proofs live in `.ju`.
- **Implementation files can't add public API.** Anything not in the spec is private, which keeps module boundaries deep and reviewable.
- **Models, not representations.** Specs talk about abstract models (`entries: Map[K, V]`). The implementation proves it refines the model, so agents can swap data structures without touching the spec.

### Spec change classification

For each function, a new spec S′ **refines** the old spec S, meaning it is safe for every caller, when all of the following hold.

| Part | Condition for "refines" |
| --- | --- |
| `requires` | pre(S) ⇒ pre(S′): the precondition did not get stronger |
| `ensures` | pre(S) ∧ post(S′) ⇒ post(S): the postcondition did not get weaker. A `choose` is an existential, so naming a choice the old spec already allowed changes nothing; a choice over a bigger domain is weaker |
| `modifies`, `effects` | S′ changes and emits a subset of what S allowed |
| `fails` | The failure set of S′ is a subset of S's |
| `uses` | Capabilities of S′ ⊆ capabilities of S |
| Budgets | Each budget of S′ is ≤ the corresponding one in S, under pre(S) |
| `nopanic`, `checks 0` | S′ keeps every one S has |
| Type invariants | The invariants of S′ imply those of S |
| `assurance` | The level of S′ is ≥ that of S |
| Examples and witnesses | Every example of S is entailed by S′; every witness of S is allowed by S′ |
| `diverges` | S′ does not add `diverges` |
| Assumptions | S′ adds no new `assuming` name and changes none |
| Signature | Same types and parameter modes; generic bounds may only get weaker |

Classification is a certificate, not an opinion. The compiler reports each change in one of five classes:
- **refines**, with a kernel-checkable proof;
- **breaking**, with a counterexample: a caller-visible behaviour S′ allows and S forbids, or the reverse for `requires`;
- **incomparable**, with counterexamples both ways;
- **unknown**, when the solver could not decide within its resource limit;
- **equivalent-by-migration** (below).

Consequences:
- **Unknown** is handled like breaking for approval, but it is recorded separately, and an owner can attach a manual proof to settle it.
- A refining change keeps every caller's proofs valid. It still needs approval, because it can make the spec impossible to implement or lock in accidental behaviour.
- A breaking change needs approval, and the callers of the changed items are re-verified. For a published package it forces a major version. Semantic versioning is computed: the package registry checks the classification certificate and never re-runs the search, so publisher and registry cannot disagree.
- **Model migrations.** A change that restructures a ghost model must include a `model migration`, which gives the old model as a function of the new one. The migration must be proved a simulation: the invariants map across, and the mapping commutes with every operation in the spec. An asserted migration is not enough.
- **Equivalent by migration.** A spec rewrite generated by the toolchain, such as an edition codemod or a rescaling of cost units, comes with a kernel-checked proof that it is equivalent to the old spec. A policy owner may approve such rewrites in a batch, and the receipt lists them.
- Agents never edit `.jus` files directly. They submit proposals through `spec-propose`, and those arrive as patches for an owner.

### Ownership at scale

- **Owners must be real people or teams.** `owners` names handles, and `ju.toml [owners]` maps them to identities in the version-control system. The mapping is platform-neutral. Ownership is checked against the **base** revision of a change, never the proposed one, so a change cannot appoint its own approvers.
- **Inheritance and fallback.** A module without explicit owners inherits from its enclosing package and directory. Every repository has a mandatory fallback owner. A new `.jus` file needs approval from the owner of its enclosing package. Changing ownership needs the old owners plus the root policy owner.
- **Owners who leave.** The receipt flags specs whose owners are unmapped or inactive past a policy-set threshold. CI routes those specs to the fallback owner until they are reassigned.
- **Approval load.** Policy can set lighter approval for `tested` modules (one owner) than for `proved` modules (one or two). Phase 0 measures owner review hours per week.
- **Approvals are records, not clicks.** Each approval is a signed record stored in the repository. It holds the approver, the content hash of what was approved, the change class, and a free-text rationale. The rationale field is the one deliberate place for prose: it is history, not source, and it never ships in a build. `ju why <item>` reads these records, so rationale survives a move to a different hosting platform.
- **Signing keys outlive people.** An approval is signed with the approver's version-control signing identity (SSH, GPG or Sigstore keyless) and verified against the owner mapping at the base revision. Rotating a key is an ownership change, and records signed before a rotation stay valid because they are checked against the mapping of their own time. Revoking a key **because it was compromised** is different: the revocation carries a compromise time, and every record signed with that key after it is invalid. The specs and hatches those records approved return to pending until an owner approves them again.

## No comments

JuLang has no comment syntax. The lexer rejects `//`, `/* */`, `--` and `#` at the start of a token, so every piece of text in a JuLang program either runs or names something that runs.

The reason is that agents learn from the codebase. A comment is a claim nothing checks: it drifts from the code, and a stale one teaches every future agent the wrong thing with the authority of the repo. JuLang triages every comment people would have written:
- If it restates the code, delete it.
- If it can be enforced, make it a type, contract, lint or test.
- If it points outside the code, make it a structured reference.
- If it is a genuine judgment call, it belongs in the approval record of the spec change that made it.

### Where comments go instead

| What a comment used to do | Where it lives in JuLang |
| --- | --- |
| Explain what the code does | Names and types; restating the code is deleted |
| State an assumption ("never empty") | A refinement type or `requires` clause |
| Explain why a rule holds | A named `law`, `invariant`, `example` or `witness`, checked by the compiler |
| Warn about misuse ("call `init` first") | Typestate or a capability, so misuse doesn't compile |
| Cite an external source (RFC, paper, issue) | `@ref(rfc: 9110, section: "5.1")`, `@ref(doi: "…")`, `@ref(issue: 1423)`: structured, format-checked, rendered by `ju doc` |
| Explain a workaround | `@workaround(issue: 1423, until: v2.4)`: no semantics, listed in the receipt, expires |
| TODO or FIXME | `todo(issue: 1423)`: a panic, so it fails any `nopanic` proof; listed in the receipt and rejected in release builds |
| Commented-out code | Deleted; version control keeps it |
| API documentation | The `.jus` spec, examples and witnesses; `ju doc` renders them |
| Silencing a lint | `@allow(lint: name, until: v2.4)`: expires at a release defined in policy |
| Licence | An SPDX `@license` attribute per file, plus notice texts in `LICENSES/` (REUSE layout) |
| Design rationale | The rationale field of the spec change's approval record; `ju why <item>` |

### Why the rationale survives rewrites

Agents are expected to rewrite implementations wholesale, which erases `git blame` on `.ju` files. That is by design: an implementation carries no human rationale worth keeping. Rationale lives in approval records for spec changes, and those are stable and stored in the repository.

Implementation-level reasons that matter are written so they survive a rewrite, because the next implementation must meet them too:
- `@workaround` and `@ref` attributes;
- budgets;
- `@vectorize` requirements.

### Rules that close the loopholes

- **Names are identifiers, never strings.** `example evicts_one_when_full`, not `example "evicts one when full"`. Labels can't grow into paragraphs.
- **Identifiers stay identifiers.** A lint caps their length (40 characters, at most 6 words), so names can't turn into sentences.
- **No prose smuggling.** Outside attribute arguments and `.jut` fixtures reachable from a `check`, a string literal whose value can't reach program output, a capability or a returned value is a compile error. `let _ = "note: ..."` doesn't work.
- **A prose budget for the repo.** The receipt reports the bytes of unstructured text in the repo (READMEs, `AGENTS.md`, rules files), aiming at zero beyond a short root file. `ju assist prose` is advisory; it sorts each claim into restates-code, enforceable, reference or judgment, and drafts the check that replaces it.
- **Skills earn their place.** The skills JuLang ships for agents are kept only if a blinded ablation shows agents do better with them than without.

The cost is real: newcomers lose the inline "why" that comments give. JuLang bets that named laws, examples, structured references and approval records carry what matters, and that a stale comment costs more than a missing one. Phase 0 measures this bet and can kill it.

## Language core

Static types, refinement types, sum types, no null, monomorphised generics, value semantics, capabilities, and generics with contracts.

### Parameter modes

There are no references. Every parameter has one of three modes, and the modes are the whole aliasing story.

| Mode | Syntax | Meaning |
| --- | --- | --- |
| Read | `x: T` | Read-only access during the call. Nothing is copied, and the caller keeps ownership |
| Inout | `inout x: T` | Exclusive read-write access. The caller can't touch `x` until the call returns, or, for `spawn`, until the enclosing `scope` ends |
| Own | `own x: T` | The value moves into the callee. The caller can't use it again unless `T: Copy` |

Capabilities are values of `cap` types and are passed with these same modes.

### Memory: value semantics plus projections

Variables own their values, and mutable state is never aliased. **Projections** are borrowed views whose scope the compiler tracks without lifetime annotations. The only annotation is `of`, and it appears only in signatures.

```ju
struct Token { kind: Kind, text: proj Str }

fn lex(src: Str) -> Vec[Token] of src

fn longer(a: Str, b: Str) -> proj Str of a | b
```

- **Views.** `proj T of x` is a read-only view into `x`. Any number may coexist. While one is alive, `x` may be read but not mutated or moved.
- **Owned values that contain views.** `T of x` is a freshly owned value, such as the `Vec` that `lex` allocates, that contains projections of `x`. The caller owns it, may mutate it and must drop it, but it cannot outlive `x`.
- **Exclusive views.** `inout xs: Slice[T]` is an exclusive mutable view, and the owner is inaccessible while it lives. `Slice[T]` is the view type over contiguous storage; the parameter mode decides read or write.
- **Several owners.** `of a | b` ties the result to both.
- **Disjoint fields.** Views of different fields of one value are independent. An `inout` view of `c.slots` does not block reading `c.order`, which keeps exclusive access precise without hand-written splitting.
- **Projection types.** A struct with a `proj` field is a projection type. Its owners are inferred in bodies and written only in signatures. A projection can't be stored in a non-projection value, outlive its owner, or be sent to a task outside a `scope` nested within its owner's lifetime. A projection of a projection of `src` is a projection of `src`.
- **Closures.** Closures capture by `proj` unless a capture is marked `own` or `inout`. A closure that captures a projection is a projection type. A closure with an `inout` capture is an exclusive view: it is second-class (it can't be stored or returned), and the captured variable is inaccessible while the closure lives.
- **Equality across views.** `==` between `proj T` and `T` compares values. In specs, `==` is logical equality.
- **Shared ownership.** `Shared[T]` is a `sync` type with an atomic reference count, and it is immutable unless `T` is itself a `sync` type. Capabilities and `@linear` values may not be placed in `Shared`. Reference cycles through `Shared[Mutex[…]]` can leak memory. A lint detects possible cycles, and drop is guaranteed only for values outside reference cycles.
- **Graphs.** Graph structures use `Arena[T]` with typed indices `Id[T]`.
- **Statics.** Statics are immutable compile-time constants only. There is no global mutable state, and statics can't hold capabilities.

The soundness of stored projections is a phase-1 gate, proved in the formal semantics. **The fallback is planned:** if the proof fails, projections become second-class, as in Hylo (no `proj` fields, and no `of` on results). Iterators and slices still work; zero-copy parsers then return indices into `src`.

### Destruction and resources

- **Drop order.** Values are dropped at the end of their scope, in reverse order of declaration. A move skips the drop.
- **Drop is limited.** A `drop` implementation must be `nopanic`, may not block, and cannot fail.
- **Explicit cleanup with `@linear`.** Anything whose cleanup can fail or block is `@linear` and must be consumed explicitly. Examples are a buffered writer's `close() fails IoError` and a transaction's `commit` or `abort`. Letting a `@linear` value fall out of scope on any path, including `?` and cancellation, is a compile error.
- **Generic parameters are non-linear by default.** `V: Linear` opts in, so a generic container that drops values implicitly can't hold `@linear` contents.

### Numbers

- **Integers** are fixed-width (`u8` … `u128`, `i8` … `i128`, `usize`, `isize`). Ranges with `lo > hi` are empty.
- **Overflow and division by zero** are proof obligations. In `tested` modules they become runtime checks that abort. `wrapping_*`, `saturating_*` and `checked_*` are explicit.
- **Ghost arithmetic.** Ghost code and specs use mathematical `Int` and `Nat`. Budget formulas are `Nat`-valued.
- **Floats** are IEEE 754 binary32 and binary64, round-to-nearest-even.
  - There is no fast-math and no implicit FMA contraction (`fma` is explicit). NaN payloads are unspecified.
  - Reductions (`sum`, `dot`, `min`) on `Simd` values use a fixed order over a fixed **logical** lane count, whatever the hardware's width. `@vectorize` may not reorder float operations unless the loop also says `@reassociate`.
  - Together these make float results identical on every target, in the reference interpreter and in simulation. The exceptions are `@reassociate` loops and reductions over `Simd[_, scalable]`, which the receipt flags as `target-dependent floats`.
  - `f32` and `f64` implement neither `Eq` nor `Ord`. Their `==` and `<` are built-in IEEE comparisons. Generic code that needs `Eq` or `Ord` uses `TotalF64`, which implements both through `total_cmp`.

### Effects as capabilities

Effects are capabilities passed in, not ambient permissions. A function can do I/O only if it receives a capability for it.

```ju
fn load(fs: cap io.fs.read, path: Path) -> Config fails LoadError
```

- **Creation.** Only the entry point receives root capabilities: `fn main(caps: Caps)` gets what the binary's manifest grants. Capabilities are unforgeable and can't be copied.
- **Narrowing.** `fs.subdir("/data")`, `net.only(host: api, port: 443)` and `clock.monotonic()` each make a new capability with less authority. Narrowed types appear in signatures (`cap io.net.to(api)`), so the authority a function needs is visible in its type.
- **`uses` is a ceiling.** A spec's `uses` list bounds which capability types may appear anywhere in the module, private code included. That covers parameters, fields, and closure and `dyn` capability rows.
- **Closures and `dyn` carry capability rows.** A closure that captures a network capability has type `fn(Req) -> Resp uses io.net`. A module whose ceiling lacks `io.net` cannot hold one, unless it is generic over the row (`fn run[E](f: fn() uses E)`). In that case the authority belongs to the caller, the module's receipt says `forwards caller capabilities E`, and its `effects` clauses can still bound how often it calls `f`.
- **Dependencies get authority from the application.** `ju.toml [grants.<package>]` sets each dependency's capability ceiling. It also sets whether the dependency may use FFI, which escape hatches it may use, and its minimum assurance level. Hatch grants pin content hashes, not just kinds. A JSON library that starts asking for `io.net`, or an update that adds or changes any `@axiom`, fails to build until the application grants exactly that new item.
- **Bundles.** Threading capabilities through layers is the cost of having no ambient authority. Plain structs of capabilities (`struct Env { fs: cap io.fs, clock: cap io.clock }`) keep signatures short.
- **`observe`, the one ambient capability.** Logging, metrics and tracing would otherwise force signature changes through whole call stacks. So `observe` is ambient, with strict limits:
  - It is write-only. Its operations return nothing, never block and never fail. A full sink drops records and counts the drops, so logging can't change timing-sensitive behaviour or create back-pressure.
  - The kernel checks that nothing it does can influence results, other traces or control flow.
  - `Secret` data can't flow into it.
  - The root configures its sinks.
  - Adding an `observe` call is not a `uses` change, so it doesn't break callers. It is still authority: `[grants.<package>]` decides whether each dependency may observe at all. New observation points show up in the dependency-upgrade diff, so a dependency can't quietly start shipping data to off-host log sinks.
  - Events are typed: an identifier and typed fields, never free text, so `observe` can't become a channel for prose.
  - Each call has a fixed cost and writes into a pre-allocated ring, so it is charged to `cost` budgets and keeps `alloc 0`. It is forbidden inside `@ct` functions.
- **Not capabilities.** Allocation and stack use are bounded by budgets where a spec asks (`alloc 0`, `stack <= e`). Panics are not effects; `nopanic` is a proved property.
- **Resource exhaustion.** Running out of memory or stack aborts the process. It is not a panic. Code that must survive allocation failure uses `try_reserve` or a pre-reserved `Arena`, which turns exhaustion into an ordinary `fails OutOfMemory`. Policy may set per-dependency allocation quotas, enforced by a tagging allocator.

What this buys:
- **Architecture checks.** Layering rules are type errors, not lint warnings.
- **Supply-chain containment.** A package's authority is granted by the application, not chosen by the package.
- **Sandboxing.** A binary receives only what its manifest grants. This maps onto WASI, CHERI and OS sandboxes.
- **Deterministic simulation.** Tests hand in simulated clock, network, disk, randomness and scheduler capabilities.

### Effect specs: what a module does with its capabilities

Return values are not enough. A module that holds `io.net` could send anything anywhere. Every capability has a ghost event trace, and specs constrain the events a call adds to it:

```ju
fn report(net: cap io.net.to(collector), m: Metrics) fails NetError
  effects net: sent == [Request.post(to: collector, body: encode(m))]
```

- **Traces under concurrency.** Each capability has one trace. When tasks share a capability, the trace is an interleaving of their events. `effects` clauses on concurrent code talk about the events each task contributes, and properties of the whole interleaving are checked by `ju model`.
- **Unconstrained capabilities are flagged.** If a function takes a capability but has no `effects` clause for it, the spec audit flags it, and the receipt lists it under `unconstrained effects`. A reviewer sees exactly where the code underneath is still trusted.
- **Secret data.**
  - `Secret[T]` values are tracked with program-counter labelling. A branch on a secret taints everything that depends on the branch.
  - Secret data cannot reach a capability trace, a non-`Secret` result, a failure variant, a panic or an `observe` call, except through `declassify`, which is an escape hatch.
  - The guarantee is termination-insensitive noninterference. Timing and divergence leaks are covered only by `@ct`.
- **Constant time.**
  - `@ct` functions are proved free of branches, memory indices and variable-time operations that depend on `Secret` data, at the core IR level.
  - That proof reaches machine code only with the verified baseline backend, or with a per-target binary-level constant-time check. The receipt names the leakage model it used.
  - Speculative execution is out of scope and stated as such.

### Errors and cancellation

```ju
enum LoadError {
  io(IoError) from
  parse(DecodeError) from
}

fn load(fs: cap io.fs.read, path: Path) -> Config fails LoadError
  effects fs: reads == [path]
  fails LoadError.io(IoError.cancelled) when fs.cancelled
  fails LoadError.io(e) when fs.model.read(path) == Err(e)
  fails LoadError.parse(e) when fs.model.read(path) is Ok(bytes) && Config.decode(bytes) == Err(e)
  ensures fs.model.read(path) is Ok(bytes) ==> Config.decode(bytes) == Ok(result)
```

- **One mechanism.** `fails E` in the signature, `fail e` to raise, `?` to propagate. There are no exceptions, no error codes and no null.
- **Conversion is declared, never implicit.** `?` converts an error only through a variant marked `from`.
- **Specs cover failure.** `fails V when cond` says when each failure happens, and `ensures` covers success. A function succeeds exactly when no `when` condition holds. If several hold, the first one listed wins, so the clauses read top to bottom. The spec audit flags any failure variant without a `when` clause.
- **Cancellation is typed.** Every blocking operation's error type has a `cancelled` variant (`IoError.cancelled`, `RecvError.cancelled`), so cancellation travels through ordinary `fails` types. Nothing is injected outside the type system. Each capability's ghost model has an input event `cancelled`, so specs say what happens on cancellation (`fails … when fs.cancelled`). The determinacy check treats cancellation as an input, not as undeclared nondeterminism.
- **Panics abort the process.** Panics don't unwind and can't be caught.
  - A panic carries a fixed code and a source location, never user data, so it can't leak data.
  - Proved code (`nopanic`) has no panics. `tested` code may panic.
  - Isolation happens at the process or component boundary. This keeps the semantics simple and the proofs small, at the cost of in-process recovery.
- **What `nopanic` means.** `nopanic` is "no panic, failed check, `todo` or contract violation". Resource exhaustion is excluded unless the function also has `alloc 0` and a `stack` budget. The receipt marks each `nopanic` that carries this exclusion. When it is not excluded, the no-exhaustion part takes the category of the `stack` claim, which is `attested` unless the verified baseline backend is used.
- **`nopanic` needs certified callees.** A `nopanic` function may call only functions whose own `nopanic` is certified, and its proof may not rest on any `runtime-checked` or `assumed` fact. A `tested` callee can abort on a contract violation, so it can't be called from `nopanic` code.

### Generics with contracts

Traits carry laws and cost functions, and generic code can name the cost of what it calls.

```ju
trait Eq {
  fn eq(self, o: Self) -> bool
  ghost fn eq_cost(self) -> Nat
  law is_equality: forall a, b: a.eq(b) == (a == b)
  cost eq(a, b) <= a.eq_cost()
}

trait Hash: Eq {
  fn hash(self, seed: HashSeed) -> u64
  ghost fn hash_cost(self) -> Nat
  law agrees_with_eq: forall a, b, s: a.eq(b) ==> a.hash(s) == b.hash(s)
  cost hash(a, s) <= a.hash_cost()
}

trait Ord: Eq {
  fn cmp(self, o: Self) -> Order
  ghost fn cmp_cost(self) -> Nat
  law antisymmetric: forall a, b: a.cmp(b) == b.cmp(a).flip()
  law transitive:    forall a, b, c: a.cmp(b) != Order.gt && b.cmp(c) != Order.gt ==> a.cmp(c) != Order.gt
  law agrees_with_eq: forall a, b: (a.cmp(b) == Order.eq) == a.eq(b)
  cost cmp(a, b) <= a.cmp_cost()
}

fn sort[T: Ord](inout xs: Slice[T])
  modifies xs
  ensures sorted(xs) && permutation(xs, old(xs))
  cost worst <= 16 + 4 * xs.len * (clog2(xs.len) + 1) * (8 + max_cost(old(xs), T.cmp_cost))
```

- **Laws are proved per impl.** Every `impl` must prove its trait's laws, so generic proofs can rely on them. Reflexivity of `Ord` follows from `agrees_with_eq` and `Eq.is_equality`.
- **`eq` is equality of models.** In specs, `==` compares models. A type whose spec declares a ghost model is compared by that model. A case-insensitive key type declares its model as the lower-cased string, so `a.eq(b)`, logical `==` and every `Map[K, V]` in a spec agree. A spec's meaning never depends on an `eq` body in a `.ju` file.
- **Cost functions are spec-owned.** An impl's cost functions are declared in the spec of the module that defines the impl. They depend on the value: `Str.hash_cost(s) = 8 + 2 * s.len`. For `Copy` types they must be constants, written without an argument (`K.hash_cost`).
- **Closures carry contracts and capability rows:** `f: fn(T) -> U uses E requires p ensures q cost <= c`.
- **Dynamic dispatch.** `dyn Trait` values carry the trait's laws, method contracts and capability row. A call through `dyn` is verified against the trait.
- **Coherence.** One impl per (trait, type) pair, with an orphan rule. Traits may have associated types.

## Implementation language

The `.ju` implementation language is designed for agents to write and humans to debug: a small design space, predictable machine code, and proof annotations that sit inside ordinary code. Public functions take their contracts from the `.jus` spec. Private helpers may carry contracts inline. Agents write those, and the compiler checks them.

### Syntax and control flow

There is one way to write each common thing.

| Construct | The one way | Ruled out |
| --- | --- | --- |
| Iteration | `for x in xs { }`, `for i in 0..n { }`; `for` is always followed by a pattern | C-style `for(;;)`, `do … while` |
| Condition loop | `while cond { }`, which needs `decreases` unless the function is `diverges` | — |
| Infinite loop | `loop { }`, only with a `break` or in a `diverges` function | `while true` |
| Branching | `if` and `match`, both expressions; `match` must be exhaustive | `switch`, fallthrough, ternary operator |
| Errors | `fails E` in the signature, `fail e` to raise, `?` to propagate | Exceptions, error codes, null |
| Early exit on a pattern | `let Some(x) = opt else { … }` | Nested `if let` pyramids |
| Pattern tests | `x is Some(_)` in code; binding patterns (`x is Some(y)`) only in specs and ghost code | `if let` |
| Closures | `\|x\| x + 1`, capturing by `proj` unless marked `own` or `inout` | Implicit capture by move |
| Call arguments | Labelled, unless the function takes exactly one argument besides the receiver: `Cache.new(capacity: 2, seed: s)`, `c.get(3)` | Positional arguments that can be swapped silently |
| Function bodies | A block `{ … }` | Expression-bodied shorthand |
| Names | No shadowing; a name means one thing in a scope | Rebinding `x` to a different value |

Ghost and spec-library functions (`permutation`, `old`, `Map.set`, `sorted_except`) are exempt from labelling, because they read as mathematics and are never called at runtime.

- **Recursion** is allowed. It needs `decreases`, and in a function with a `stack` budget it also needs a depth bound.
- **Termination.** Functions are total by default. `diverges` marks a function that may run forever, such as an event loop; its contract holds whenever it returns. Only `diverges` functions may call `diverges` functions, so partial correctness can't leak into total code. Liveness is checked by `ju model`.

**Grammar commitments:**
- The grammar is LL(1) after newline handling, so it parses one obvious way.
- A newline ends a statement, with three exceptions:
  - after a binary operator, a comma or an open bracket;
  - before a line that starts with a binary operator (`==>`, `&&`, `||`);
  - inside an item header (`fn`, `type`, `for`, `while`, `trait`) while the next line is indented further or starts with a clause keyword (`requires`, `ensures`, `invariant`, `decreases`, …) or `{`.
- A newline acts as the separator, `;` in statements and `,` in field lists. Writing a separator out is allowed only to put several items on one line, and `ju fmt` canonicalises it.
- A struct literal may not appear unparenthesised in the head of `if`, `while`, `for` or `match`.
- `in` directly after `for` and a pattern is loop syntax. After a binder in `choose`, `forall` or `exists` (`choose x in S:`), `in` gives the binder's domain. Anywhere else, `in` is the membership operator.
- In a `cost` clause, `cost eq(a, b) <= …` names a method and binds its parameters by position. It is a declaration, not a call, so the labelling rule doesn't apply.
- `of` goes once, at the end of a result type, and `proj` marks which parts are views: `-> Option[proj V] of c`, `-> Vec[Token] of src`, `-> proj Str of a | b`.
- Owner handles are identifiers (`owners storage_team`); `@` is only for attributes.
- Quantifier binders with types are parenthesised: `forall (a: T, b: T): body`.

```ju
struct Header { name: proj Str, value: proj Str }

fn parse_header(src: Str) -> Header of src fails ParseError {
  let Some((name, rest)) = src.split_once(':') else { fail ParseError.missing_colon }
  for b in name.bytes() {
    if !is_token_byte(b) { fail ParseError.bad_byte(b) }
  }
  Header { name: name, value: rest.trim() }
}
```

- **No conversions in disguise.** No user operator overloading (only the standard numeric traits), no syntactic macros, no implicit conversions and no default arguments.
- **Strings.** `Str` is UTF-8, iterated explicitly with `.bytes()` or `.chars()`; there is no default `for c in s`.
- **Iterators** are lazy and proved to allocate nothing.

### Data and layout

Layout is predictable by default and fully controllable when it matters.

- **Structs** may have fields reordered by the compiler to minimise padding. `@layout(c)` fixes C order for FFI; `@packed` and `@align(64)` control padding and alignment. Without `@layout`, layout is not part of any ABI.
- **Enums** use niche packing: `Option[NonZeroU32]` is 4 bytes, and `Option` of a refined type uses an excluded value as its tag.
- **Collections.** `[T; N]` fixed arrays, `Vec[T]` growable, `Slice[T]` as a view, `Map` and `Set` in hashed and ordered forms, and fixed-capacity `FixedMap`, `FixedVec` and `Ring`.
- **Struct of arrays.** `@soa struct Particle { … }` makes `Vec[Particle]` store each field in its own array, without changing the code that uses it.
- **The perf report shows layouts.** `ju perf --layout` prints each type's size, alignment and padding for every target.

### Performance controls

Every performance control is either a request the compiler must honour or a claim it must prove. Nothing is a silent hint.

| Control | Meaning | If it can't be honoured |
| --- | --- | --- |
| `@inline(always)`, `@inline(never)` | Inlining decision | Compile error |
| `@hot`, `@cold` | Block placement and optimisation effort | Always applied; affects layout only, never semantics |
| `@vectorize` on a loop | The loop must compile to SIMD on targets that have it | Compile error naming the blocker |
| `Simd[f32, 8]`, `Simd[f32, scalable]` | Portable fixed-width SIMD and scalable vectors (SVE, RVV) | Scalar fallback on targets without SIMD, flagged in the receipt |
| `region r { … }` and `Arena[T]` | Bulk allocation freed at once | n/a |
| `checks 0` (from the spec) | No bounds or overflow checks remain | Compile error listing each remaining check |

```ju
fn dot(a: Slice[f32], b: Slice[f32]) -> f32
  requires a.len == b.len
  checks 0
{
  let n8 = a.len - a.len % 8
  var acc = Simd[f32, 8].zero()
  for i in (0..n8).step(8) {
    acc += Simd.load(from: a, at: i) * Simd.load(from: b, at: i)
  }
  var total = acc.sum()
  for i in n8..a.len { total += a[i] * b[i] }
  total
}
```

Every bounds and overflow check is a proof obligation on the core IR, before optimisation. A check is omitted only when its proof is certified and depends on nothing `runtime-checked` or `assumed`. So `checks 0` never depends on what the optimiser does, and an unproved fact can never remove a safety check. Here the obligations for `Simd.load` and `a[i]` are discharged by the `requires` clause and the loop ranges.

### Proofs inside code

Proof annotations are ordinary, checked code. The compiler infers what it can, and agents write the rest. Annotations that turn out to be unnecessary are flagged as dead proof and removed by `ju fix`.

| Annotation | Purpose | Usually inferred? |
| --- | --- | --- |
| `invariant name: expr` on a loop | What stays true each iteration | Yes for simple range loops; agents write the rest |
| `decreases expr` | Termination of `while` loops and recursion | Yes for `for` loops |
| `assert expr` | A proved fact, never a runtime check | No |
| `assert expr by lemma(args)` | A fact plus the lemma that proves it | No |
| `ghost { … }` | Updates to ghost state, erased at compile time | No |
| `calc { a == b == c }` | Step-by-step equational reasoning | No |
| `refines T { field = expr; invariant name: expr }` | Maps the implementation to the spec's model | No |
| `reveal f` | Lets a proof see a function's body; bodies are opaque by default | No |

There is no `assume` statement. The only sources of unproved facts are the escape hatches listed in the Trust model.

```ju
fn insertion_sort(inout xs: Slice[i32])
  modifies xs
  ensures sorted(xs) && permutation(xs, old(xs))
{
  for i in 1..xs.len
    invariant prefix_sorted: sorted(xs[..i])
    invariant same_items: permutation(xs, old(xs))
  {
    var j = i
    while j > 0 && xs[j - 1] > xs[j]
      invariant shifting: sorted_except(xs[..i + 1], j)
      invariant still_same_items: permutation(xs, old(xs))
      decreases j
    {
      xs.swap(i: j - 1, j: j)
      j -= 1
    }
  }
}
```

Named invariants matter in a language without comments: the name is the only explanation a reader gets, and it is attached to something the compiler proves.

### Concurrency in code

- **Structured tasks.** `scope(sched) { spawn fetch(a); spawn fetch(b) }` waits for every task, and no task outlives its scope. Tasks may hold projections of values owned outside the scope.
- **Cancellation.** When a task fails, its scope cancels the siblings. Each sibling's next blocking operation returns its `cancelled` error variant, and drops run normally.
- **One task model.** There is no `async` colouring. Tasks are stackful. A task's stack is sized from its entry function's declared `stack` budget when it has one, otherwise from a default with a guard page. Blocking operations are the only points where tasks are suspended.
- **Shared mutable state** exists only inside `sync` types (`Mutex`, `Atomic`, `Chan`, `OnceCell`, `Shared`), the only types with interior mutability. A `Mutex[T, level: 2] where inv` carries an invariant that proofs may assume on acquire and must re-establish on release.
- **Deadlock freedom for locks.** Lock levels prove that the lock order is free of deadlock.
- **Channels.** `Chan[T, capacity: 64]` is always bounded, so back-pressure is explicit. Lock levels do **not** rule out cyclic waits on channels. `ju model` checks those up to a bound, or mandatory timeouts break them, and the receipt says which.
- **Atomics.** `Atomic[u64]` operations need an explicit ordering (`relaxed`, `acquire`, `release`, `acq_rel`, `seq_cst`) under an RC11-style memory model. Automatic proofs cover `seq_cst` and acquire/release message passing. Code that uses `relaxed` lives in `sync` library modules. Those modules are proved in a weak-memory logic, or their unproved facts are listed as named `@axiom`s.
- **Scheduling is a capability.** `scope` needs `cap sched`, which is what makes deterministic simulation possible.

### Unsafe in practice

`unsafe` is for raw memory, not for skipping proofs. Inside it, each `RawPtr[T]` operation creates proof obligations: in bounds, aligned, initialised, not aliased. These are discharged with ghost permission tokens (`Perm[T]`) that track who may read or write each address. `unsafe` obligations are always proved, at every assurance level, because they can't be checked at runtime, so `tested` modules may not contain `unsafe` at all. `unsafe` is not an escape hatch. Extern modules (see Interop) are a separate kind: their bodies are foreign code behind an `@axiom` boundary, not JuLang `unsafe`. Nothing inside `unsafe` is trusted without proof, and `unsafe` obligations may not rest on any `runtime-checked` or `assumed` fact. Unproved facts enter a program only through the escape hatches listed in the Trust model.

### Standard library

Every standard library module ships as a `.jus` spec with budgets and a verified implementation, so agents reach for proven building blocks first.

| Module | Contents |
| --- | --- |
| `core` | `Option`, `Result`, integers, floats, `TotalF64`, refinements, `Simd`, `Secret`; no allocation, usable on bare targets |
| `collections` | `Vec`, `Map`, `Set` (hashed and ordered), `FixedMap`, `FixedVec`, `Ring`, `Arena`, each with a ghost model and amortised budgets where relevant |
| `text` | `Str`, plus Unicode operations in versioned modules (`text.unicode16`) so a module states which Unicode it means; formatting without allocation where possible |
| `io` | Capabilities for files, network, clock, time zones, randomness and environment, each with a ghost model and event trace, plus simulated versions |
| `sync` | `Chan`, `Mutex`, `Atomic`, `OnceCell`, `Shared`, `scope` and `spawn` |

The JuLang parts of `io` and `sync` are verified. Where they meet the operating system (system calls, futexes, the clock), they rest on a thin extern layer. Its facts are named `@axiom`s, listed in every receipt that depends on them.
| `observe` | The write-only logging, metrics and tracing capability |
| `spec` | Ghost-only types and lemmas: `Seq`, `Map`, `Set`, `Int`, `Nat`, `sorted`, `sorted_except`, `permutation`, `max_cost`, `clog2` |

Time-zone data is a versioned data dependency pinned in `ju.lock`, reached through the `io.tz` capability and listed in the receipt. Hermetic builds get an explicit version of time zones, and updating the data is an ordinary dependency bump.

## Packages, generics and code generation

- **Packages.**
  - A package is a directory with a `ju.toml`, holding modules (`.jus` + `.ju` pairs) and tests (`.jut`).
  - The manifest lists which modules are exported, so internal modules are visible only within the package.
  - Two major versions of one package are distinct packages, and their types are distinct. A package can bridge them by re-exporting one major's types from the other.
- **Tests that agents own.**
  - `.jut` files hold regression, golden and property tests. They may call private items and can't change any spec or classification.
  - Agents edit them freely. Test fixtures may contain string literals when those literals are reachable from a `check`.
  - Owner-level intent belongs in a spec's `example` or `witness` instead.
  - Their results are `attested` evidence about one implementation. They never count toward spec classification or spec audits, so an agent weakening a `.jut` test can't weaken anything a reviewer relies on.
- **Generics and monomorphisation.**
  - A generic function's functional proofs are parametric, done once, and recorded in the library's receipt.
  - Some obligations exist only for a concrete instantiation: `stack` after code generation, `@vectorize` success, per-target `alloc` numbers, layout. These are proved when the type is instantiated and recorded in the **instantiating** module's receipt.
  - A library's receipt never claims what only an instantiation can prove.
- **Derives instead of macros.** Serialization, comparison, hashing and CLI parsing come from **typed derives**: `derive Decode for Config`. Derives must be written in JuLang and run at compile time over a type's structure.
  - They are deterministic and receive no capabilities.
  - Each derive emits a spec, an implementation and its proofs together.
  - The output is hashed into the receipt.
  - The generated spec belongs to the owner of the deriving type. When a new derive version changes the generated spec, the change is classified like any other spec change.
- **Code generated from schemas.** Protobuf, OpenAPI and SQL schemas go through `ju gen`. Its inputs and generator version are hashed into the receipt, and the generated specs belong to the schema's owner.

## Interop and targets

- **C and foreign code.** `ju bind` generates an `extern module` from C headers.
  - Its spec is generated: `tested` level, with runtime checks wherever a contract can be checked at runtime.
  - It is approved once, as a module-level `@axiom` boundary. Calling it requires the `ffi` grant for the package.
  - C callbacks into JuLang are `extern fn` and receive no projections.
  - Buffers handed to C are `own` or `Pinned[T]` for a declared duration.
  - When any FFI is linked, the receipt marks process-wide guarantees (memory safety, capability containment) as conditional on the named extern modules.
  - For real containment, foreign code runs as a WASM component or in a subprocess, behind a capability.
- **Rust.** Rust interop goes through the C ABI, with `ju bind --rust` for `extern "C"` crates. `ju rewrite-check` can use foreign code as the oracle for a port.
- **Asynchronous I/O.** Completion-based I/O (io_uring, IOCP) takes `own` buffers. Cancelling an operation returns the buffer only after the kernel has released it.
- **Plugins.** A stable-ABI subset (`@layout(c)` types plus an `extern dyn` vtable layout) supports dynamically loaded plugins. The host declares the plugin interface in its own spec. At load time it verifies the plugin's receipt against that interface and its accepted kernels, and refuses plugins that fail. It then passes the plugin narrowed capabilities. That a loaded plugin meets the interface is `runtime-checked` at load in the host's receipt, because the host was built before the plugin existed.
- **Freestanding targets.** The `freestanding` profile supports kernels, firmware and embedded systems:
  - an abort-handler capability replaces process abort;
  - memory-mapped I/O registers are capabilities;
  - inline assembly is an `@axiom` construct with declared clobbers;
  - interrupt handlers must be `alloc 0`, non-blocking and stack-budgeted.
- **Accelerators.** GPUs and NPUs are out of scope for the first editions. A future offload subset (no allocation, no capabilities, `Simd`-like semantics) is the planned route, and until then accelerator libraries are extern modules.

## Performance contracts

Performance budgets are concrete formulas in defined units, not big-O. Agents can prove them step by step, and humans can compare them across versions.

| Clause | Unit and meaning | How it's checked |
| --- | --- | --- |
| `cost worst <= e` | Abstract steps under the edition's cost semantics | Resource analysis over core IR; the agent supplies a potential function when automation fails. Certified |
| `cost amortised <= e` | Steps plus the change in the type's declared `potential` | Amortised resource analysis (AARA-style). Certified |
| `cost expected <= e assuming a` | Expected steps under a named probabilistic assumption | Reported as `assumed(a)`. The derivation is checked where the logic supports it, but the assumption itself is never proved |
| `alloc <= e` | Heap bytes, including callees, written with `size_of[T]` | Certified symbolically; the receipt evaluates it per target and per instantiation |
| `stack <= e` | Bytes of stack | Computed after code generation for each target. Attested, or certified with the verified baseline backend |
| `nopanic` | See Errors and cancellation | Certified |
| `checks 0` | No bounds or overflow checks emitted | Certified on core IR |
| `latency p99 <= t on profile` | Measured wall time on a named hardware profile | Statistical gate in CI. Measured, never certified |

### Rules that keep this honest

- **The cost unit is defined per edition.** Cost is defined over **core JuLang**, the small elaborated language the formal semantics describes, not over the optimiser's IR. Each core operation has a fixed cost in the edition's cost table, and a call is charged its callee's spec budget. Compiler upgrades within an edition can't change the cost of unchanged code.
- **Editions convert.** Each new edition ships a proved conversion to every older edition it can link with. That means a constant factor bounding each old operation's cost in new units, and a proof that the old semantics embeds into the new one. The kernel applies the conversion at every cross-edition call, so a 2030 caller can compose 2027 budgets soundly. `ju migrate` rewrites budgets in owned specs as equivalent-by-migration changes.
- **Cost is not time.** Abstract steps ignore caches and the memory hierarchy on purpose, which keeps them provable and portable. Wall time is covered by `latency` budgets, which are measured.
- **Amortised costs are first-class.** A type may declare `ghost potential: Nat` in its spec. `Vec.push` has `cost amortised <= 20`, and its worst case (a resize) is a separate clause.
- **Cost is compositional.** A caller's cost is computed from its callees' spec budgets, never from their implementations. Agents can optimise inside a budget without breaking anything upstream.
- **Generic cost is a parameter.** `K.hash_cost`, `max_cost(xs, T.cmp_cost)` and `f.cost` let generic code state bounds that hold for every instantiation.
- **Dropping costs something.** Dropping a value is charged its type's `drop_cost`, a spec-owned ghost function, which is 0 for types without a `drop` implementation. Generic code that drops a `V` inside a budgeted function needs a `V.drop_cost` term. The cache instead returns every value it removes, so `put` drops nothing.
- **`uniform_hash(K)` is an assumption about one `Hash` impl.** It is declared with the impl in the type's spec, and listed in receipts next to that impl. A `hash` that ignores its seed satisfies every law but makes the assumption false. The assumption is only as good as the impl's owner.
- **Hash seeds must be truly random outside tests.** In production code, the only allowed `HashSeed` constructor is `HashSeed.random(rng)` with a real `io.rand`, not a simulated one. `HashSeed.fixed` and seeds from simulated randomness are allowed only in examples, witnesses, `.jut` tests and simulation runs. Anywhere else the build fails, which blocks an easy route to HashDoS.
- **Big-O is a lint, not a contract.** `ju perf` can report that a budget grows like n log n, but the contract is the concrete formula.
- **Measured gates are statistical.** A `latency` gate runs a sequential test at a fixed confidence on registered hardware profiles. Flaky profiles are quarantined automatically, and results are kept for bisection. When a profile's hardware is retired, its measured claims are marked `measured on retired profile` until someone recalibrates them.
- **Budgets are proposed by agents, accepted by humans.** `ju assist budget` suggests formulas from the proof and from measured runs. The owner accepts or tightens them.

## Assurance levels

JuLang has to serve kernels, databases, web services and CLI tools. Not every module is worth full proof. Each spec declares its level, and the receipt reports the level each module reached.

| Level | Guaranteed | Contracts | Typical use |
| --- | --- | --- | --- |
| `tested` | Types, ownership, capability ceilings, memory safety (no `unsafe` allowed) | Executable clauses are runtime-checked. Clauses that can't run (quantifiers over models, frames, `effects`, budgets) are listed as `assumed` | Glue code, prototypes, application layers, generated FFI bindings |
| `proved` | Above, plus certified functional contracts and `nopanic` where stated | Certified | Libraries, protocol logic, data structures |
| `proved+budgets` | Above, plus certified cost, alloc and `checks 0` | Certified | Hot paths, embedded, real-time, kernels |

- **Mixing levels.**
  - A proved caller may rely on a `tested` callee's spec, clause by clause. Clauses the callee checks at runtime appear in the caller's receipt as `runtime-checked: dep.fn.clause`. Clauses that can't run, such as frames and quantified `ensures`, appear as `assumed: dep.fn.clause`.
  - New reliance on a `tested` callee needs approval from the **caller's** owner, not just the callee's, because the caller's guarantee is what weakens.
  - `nopanic` proofs, `unsafe` obligations and safety-check removal may never rest on these facts.
  - A violated runtime check aborts with a contract violation.
  - Runtime-checked facts never become optimiser facts, and they never discharge a safety check.
- **Changing levels.** Raising a module's level is a refining spec change; lowering it is breaking.
- **Every level is memory-safe.** Memory safety holds at every level. So does capability containment, except where FFI is linked, and then the receipt says so.

## Spec quality

When agents write the code, a weak spec is the main way bugs ship: the agent satisfies the spec exactly, and the spec didn't say enough. JuLang treats spec weakness as a class of compiler error. The checks are split by whether they need an implementation, so a spec can be judged before any code exists.

| Check | Needs an implementation? | Catches | Example |
| --- | --- | --- | --- |
| Vacuity | No | A `requires` that can never hold, or an `ensures` that is always true | `ensures result.len >= 0` on a `usize` length; `requires false` |
| Determinacy | No | Inputs where two different results both satisfy the spec, after fixing every declared `choose` | "`put` may evict key 1 or key 2" without a `choose` |
| Frame and effect coverage | No | Model fields in `modifies` with no `ensures`; capabilities with no `effects`; failures with no `when` | `put` that says nothing about the keys it doesn't touch |
| Example entailment | No | `example`s the spec doesn't imply; `witness`es the spec rules out | An example expecting `len == 2` that the spec allows to be 1 |
| Trigger quality | No | Quantifiers without good triggers, a leading cause of brittle proofs | `forall a, b: f(a) <= g(b)` with no term covering both |
| Change classification | No | Spec changes that break callers or can't be classified | A PR that strengthens a `requires` or drops an `ensures` |
| Mutation survival | Yes | Implementation changes the spec fails to forbid | Drop the "is full" guard so `put` evicts every time; if the spec allows it, it is too weak |

### How the checks run

- **Determinacy** runs two copies of the spec on the same inputs and the same declared choices, and asks whether the outputs can differ. Every difference becomes a concrete pair of runs.
- **Underspecification** works from the abstract model and the `modifies`, `effects` and `fails` clauses.
- **Mutation kills need counterexamples.** `ju spec-audit` generates mutants of the implementation (flipped comparisons, off-by-one bounds, dropped writes, removed guards). Each mutant ends in one of four outcomes:
  - **killed:** a concrete counterexample to the spec, replayed in the reference interpreter;
  - **survived:** the mutant is proved to satisfy the spec;
  - **equivalent:** the mutant is proved equal to the original by a product-program check, and is excluded;
  - **undetermined:** none of the above.

  A proof that merely fails is not a kill, since the agent's invariants may simply not fit the mutant. The receipt shows all four counts and no single score to optimise against. Survivors are described in templated sentences built from the mutation operator and a witness run, never by a model.
- **Agents may propose spec strengthenings** through `spec-propose`. The owner approves them.
- **Checks can't be turned off.** Vacuity, determinacy and example failures are errors at the `proved` levels and warnings at `tested`.

## Trust model

A JuLang proof is trusted because a small kernel checked a certificate, not because a solver or an agent said so. Everything else (SMT solvers, tactics, agents, the front end, the optimiser) is an untrusted proof finder whose mistakes can only make verification fail.

### Threat model

| Actor | Assumed able to | Defence |
| --- | --- | --- |
| Agent | Edit any file a pull request can touch, run any tool, optimise hard for "passing" (reward hacking) | The gate runs from protected configuration, not from the pull request. Specs, policy, lockfiles, CI configuration and hatches are owner-gated against the base revision. Red-team CI |
| Dependency author | Publish code with valid proofs of a weak spec, a malicious update, or hatches the author approves for their own package | Per-dependency grants of capabilities, FFI, hatches and minimum level; effect specs; certified semver; spec and receipt diffs on every upgrade |
| Toolchain bug (front end, solver, optimiser, backend) | Produce wrong IR, wrong proofs or wrong code | Kernel certificate checking; differential testing; translation validation; a verified baseline backend |
| Compromised builder | Forge a receipt or pair it with a different binary | Receipts bind artifact digests and certificates. The verifier chooses which kernels it accepts. SLSA-style provenance; reproducible builds |
| Spec owner error | Approve a spec that says the wrong thing | Examples, witnesses, determinacy, model checking; optional two-owner rule for axioms and declassification |
| Out of scope | Malicious spec owners or policy owners; hardware faults; speculative execution; timing outside `@ct`; abort and OOM used as signals | Stated in every receipt's `trusted` line |

### The gate

Every guarantee rests on the CI gate computing diffs faithfully, so the gate cannot be in reach of the change it judges.

- **The gate runs from protected configuration.** It is a required check defined on the protected base branch and owned by policy owners. A change to the gate takes effect only after it merges with policy approval, never on the pull request that proposes it.
- **Policy covers every file that can change a verdict.** That is all of `ju.toml` and `ju.lock`, the CI configuration, the toolchain and kernel pin, the release-profile definition, and the solver limits. All of them are owner-gated against the base revision. Changes that only tighten, such as raising a solver limit, may be pre-approved in policy.
- **The kernel pin has a floor.** Policy sets a minimum kernel version, and a signed revocation list retires kernels found to be unsound.
- **A kernel bug has a known blast radius.** When a kernel version is revoked, every receipt it certified is flagged. `ju receipt verify --all` replays the stored certificates with a fixed kernel. Certificates that still pass are re-certified without rebuilding. Those that fail name the exact obligations to re-prove, which makes a soundness incident a bounded, mechanical job.
- **Formatting is part of the gate.** Code that is not in `ju fmt`'s canonical form fails the gate, so there is exactly one way it looks.
- **The policy date only moves forward.** `until:` dates are compared with a policy date in `ju.lock`. That date can only increase, and it can never be later than the gate's trusted clock.
- **Approvals bind content.** An approval record holds the hash of exactly what was approved: the spec change, or a hatch together with its enclosing item and the labels and types it releases. Moving or editing an approved hatch invalidates its approval.
- **The hatch diff follows reachability.** New call paths into hatched items, such as a fresh caller of an approved `declassify` helper, show up in the hatch diff even when the hatch itself is unchanged. `declassify` must declare its release policy: which label it releases, and to which sinks.

### What is trusted, and what isn't

| Component | Trusted? | Why |
| --- | --- | --- |
| Proof kernel | Yes | Core logic target: under 10k lines. Separate small checkers for ownership, frames, cost and information flow on core IR, each with a published line budget. An independent second kernel can replay everything |
| Formal semantics of core JuLang | Yes | Normative, written in Lean, with the Lean toolchain vendored per semantics edition |
| Spec elaborator | Yes, listed in every receipt | Turns `.jus` into kernel obligations. Kept small, archived per version, with a revocation list like the kernel's. Its correctness against the semantics is a phase-3 proof target |
| Goal generator | Yes, listed in every receipt | Turns core IR into proof obligations: bounds, overflow, `unwrap`, `nopanic`, loop invariants, refinement. A goal it drops would go unproved, so it is trusted, kept small (published line budget), and re-run by `ju receipt verify` |
| Capability and hatch checker | Yes, part of the kernel's checkers | Checks `uses` ceilings, capability rows and `[grants]` on core IR. It computes the `effects`, `hatches`, `axioms` and `ffi` receipt lines from the core IR and the certificates it actually replays, never from the front end's report |
| Change classifier, spec audits | No | Classification emits certificates the kernel checks. Audit results are `attested`, never `certified` |
| Front end and type checker | No | Its output is core IR. The kernel checks the proofs **and** the ownership discipline of that IR, and that IR is what gets compiled |
| SMT solvers, tactics, agents | No | They produce certificates. Certificates with `trust` or hole steps are rejected |
| Proof cache | No | It only speeds up the search for proofs. The gate replays every certificate against the obligation it elaborated itself. Cache keys cover the full context: callee specs, revealed bodies, axioms in scope, kernel and edition |
| Reference interpreter | No | Extracted from the Lean semantics. Used to replay counterexamples and as a differential oracle |
| Optimiser and backends (LLVM, Cranelift, WASM) | Assumed, per target | Listed in every receipt. Always differentially tested. Translation-validated per function on `@critical` functions, with the validator listed. The verified baseline backend is available for builds that need it |
| Package registry | Listed | Stores packages and checks classification certificates. Consumers re-verify what they download |
| Escape hatches and extern modules | Assumed | Each one listed by name in the receipt, with its approver |

"Certified" in a receipt means certified for core IR. The receipt's `trusted` line says what carries that to machine code for each target: `assumed (LLVM 21)`, `validated (Alive2 on 14 functions)` or `verified (baseline backend)`.

### Escape hatches

This is the complete list. There is no `assume` statement, and nothing else can introduce an unproved fact.

| Hatch | Purpose | Approval | Receipt shows | Release builds |
| --- | --- | --- | --- | --- |
| `@axiom` and `extern module` | FFI, hardware, inline assembly, unproved `sync` internals | Owner (two owners if configured); dependencies also need the application's grant | `axioms` / `ffi` by name | Allowed |
| `@check(runtime)` | One contract checked at runtime instead of proved | Owner | `runtime-checked` | Allowed |
| `assurance tested` | A whole module runtime-checked | Owner (it's in the spec); the caller's owner for each new reliance on it | Level per module; each relied-on clause as `runtime-checked` or `assumed` | Allowed |
| Plugin interface | A plugin loaded at runtime meets the host's declared interface | Host owner (it's in the host spec) | `runtime-checked at load` | Allowed |
| `assuming <name>` | Assumption behind an expected cost | Owner (it's in the spec) | `assumed` | Allowed |
| `declassify` | Release a `Secret`, under a declared policy | Security owner (configurable) | `declassified` with locations and reachability | Allowed |
| `diverges` | May not terminate; propagates to callers | Owner | `diverges` on each affected public function | Allowed |
| `choose` | Declared nondeterminism | Owner (it's in the spec) | `nondeterminism` | Allowed |
| `@allow(lint:, until:)` | Silence a lint | Policy owner, for deny-level lints | `allowances` with expiry | Until expiry |
| `@workaround(…, until:)` | Mark a workaround; no semantics | None | `workarounds` with expiry | Until expiry |
| `todo(issue:)` | Unfinished work; a panic | None | `todos` | Rejected |

- **Hatches in `.ju` files are gated as the table says.** Most need the module owner's approval, as a spec change does; `@allow` needs a policy owner; `@workaround` and `todo` need none but are listed and expire or block release.
- **Dependencies cannot approve themselves.** A third-party package's hatches count only if the application's `[grants.<package>]` grants them, pinned by content hash. A dependency update that adds or changes a hatch needs a new grant.
- **Expiry and release builds are defined by policy.** The `until:` versions, the release profile and the policy date all come from policy, so a pull request cannot redefine them.

### Mechanisms

- **Certificates.** SMT results come back as proof certificates (Alethe or LFSC) that the kernel replays. A solver upgrade can make a proof slower to find, never unsound. Certificate coverage for non-linear arithmetic and bit-vectors is a known weak spot. Phase 0 measures it. Where coverage fails, the obligation goes to tactics that emit kernel terms directly.
- **The semantics is the definition.** The formal semantics of core JuLang is written in Lean and is normative. The reference interpreter is extracted from it, so the two cannot drift. The kernel's soundness with respect to the semantics is proved in Lean (phase 3).
- **Differential testing.** `ju run --reference` executes core IR directly and detects all undefined behaviour. Compiled binaries are differentially tested against it on fuzzed inputs.
- **The compiler is not self-trusting.** The first compilers are written in Rust or OCaml, not JuLang, and the kernel never depends on the compiler that built it. If the toolchain later becomes self-hosting, releases are checked by diverse double-compiling against an independent bootstrap, so a compromised compiler cannot hide in its own binary.
- **Verified baseline backend.** A small, non-optimising backend for x86_64, aarch64 and riscv64, in the CompCert and CakeML tradition. It is a multi-year effort (phase 5), and the receipt never claims `verified` without it.
- **Optimiser facts are certified facts only.** Measured budgets, runtime-checked contracts and assumptions never reach the optimiser, so an unproved claim can't turn into undefined behaviour.
- **Assumptions are transitive and summarised.** A receipt binds each dependency by spec hash plus a **claims summary**: level reached, assumptions, hatches, FFI. Assumptions propagate upward through the summaries. A dependency change that leaves its spec and summary the same doesn't re-run its dependents' proofs. Dependents' artifacts are still rebuilt, and per-instantiation claims (stack, `@vectorize`, layout) are re-checked when a generic body changes. Precisely, an obligation is re-verified when the hash of its elaborated context changes. That context includes callee specs, ghost definitions, impl cost functions and type invariants, so a change to `UserId.hash_cost` re-verifies every `Cache[UserId, _]`.

### Receipts

Every build emits a receipt. It is a content-addressed record that binds:

- source, spec and policy hashes;
- the elaborated core IR and its obligations;
- edition, compiler, elaborator and kernel versions;
- the per-target artifact digests;
- dependency spec hashes and claims summaries;
- the proof certificates and approval records.

Every claim is marked `certified`, `attested`, `measured`, `runtime-checked` or `assumed`. The identity lines (inputs, artifacts, dependencies, toolchain and the out-of-scope list) are facts about the build, attested by the gate. Results from nightly checks are stamped with the revision they ran on.

- **Receipts are checkable, not just trusted.** `ju receipt verify` re-derives the obligations itself: it runs the pinned spec elaborator on the spec and the goal generator on the stored core IR. Only then does it replay the certificates with the kernel. Stored obligations are never trusted, so a builder can't store a weak obligation next to a valid certificate and the real spec hash. Verification needs the elaborator, goal generator and kernel, all small and archived, not the whole toolchain, and it costs far less than finding the proofs.
  - **The verifier chooses the kernel.** It uses its own set of accepted kernels and the revocation list, not whatever kernel the receipt names.
  - **Optional rebuild.** A separate rebuild step (`--rebuild`) also checks that the source produces the stored core IR and the artifact digests. Without it, the link from core IR to source and artifacts is `attested`, not `certified`.
  - **Attested lines** carry the gate's signature, and are only as good as the gate.
- **Dependencies are verified on lock.** Adding or upgrading a dependency verifies its receipt against the consumer's accepted kernels. It also checks that the spec the consumer proved against matches the spec hash in that receipt.
- **Crypto-agile.** Hashes use a self-describing multihash, and signatures name their suite. A move to post-quantum signatures (for example ML-DSA) or a new hash function is a format-version bump.
- **Durable.** Receipt and certificate formats are versioned schemas. Every release of the kernel, elaborator and goal generator stays available as a reproducible build. A 2027 receipt can still be checked in 2037 with those versions, or with any later ones that support its format and haven't been revoked.

## Agent interface

The compiler's main user is an agent, so its output is a protocol first and human text second. `ju` runs as a long-lived server that agents talk to over a versioned JSON-RPC protocol (also exposed as an MCP server), alongside the usual CLI. The protocol assumes nothing about which agent or model is on the other end.

### Structured diagnostics

Every failure is a JSON object with:
- a stable error code;
- the failing obligation;
- a minimal counterexample, runnable in the reference interpreter;
- a trace;
- candidate fixes, derived from templates and ranked deterministically.

```json
{
  "schema": "ju.diagnostic/1",
  "code": "E-ENSURES",
  "fn": "cache.put",
  "obligation": "k !in old(c.entries) && old(c.entries).len == c.capacity ==> c.entries.len == old(c.entries).len",
  "counterexample": { "capacity": 1, "before": [[7, 70]], "call": { "k": 8, "v": 80 } },
  "trace": ["put:9 insert_new without evict"],
  "fixes": [
    { "kind": "code", "template": "guard-before-insert", "at": "put:9" },
    { "kind": "invariant", "at": "put:4", "text": "c.slots.len <= c.slots.capacity" }
  ]
}
```

### Protocol operations

| Operation | Purpose |
| --- | --- |
| `check` | Incremental type checking and verification of changed functions; milliseconds when cached |
| `obligations` | List open proof goals with their context |
| `try-proof` | Submit a candidate invariant, lemma or tactic for one goal without editing files |
| `counterexample` | Concrete inputs that break a goal, runnable in the reference interpreter |
| `spec-audit` | Run spec-quality checks; return determinacy pairs and mutant results |
| `spec-propose` | Submit a spec change as a patch for an owner; never applied directly |
| `rewrite` | Apply a codemod over the syntax tree, then re-verify |
| `receipt` | Produce an advisory receipt for the current state; only the gate's receipt counts |

### Built for agents, safe from agents

- **Skills ship with the toolchain.** `ju skill` prints guides for writing implementations against a spec, scaling proofs, and proposing spec changes.
- **Codemods are first-class.** Every deprecation carries a syntax-tree migration, so `ju migrate` removes old patterns repo-wide and agents never see them to copy.
- **Fail closed, enforced by the gate.** The protocol refuses edits to `.jus` files, policy and hatches unless a human session grants them. That refusal is a convenience: an agent with a shell can edit any file. The real control is the protected gate.
- **Red-teaming.** The toolchain's own CI runs agents that try to make wrong code pass:
  - mutating guards;
  - smuggling assumptions;
  - loosening policy;
  - laundering capabilities through closures;
  - reusing approved hatches.
  Every attempt must end in a failed build or a visible receipt line.

### Making proofs scale and stay stable

Proof brittleness, where unrelated edits or solver versions break proofs, is the main practical failure of today's verifiers. JuLang designs against it:

- **Modular by construction.** Each function is verified only against its callees' specs. Bodies are opaque unless revealed.
- **Disciplined quantifiers.** Every quantifier has inferred triggers, and the trigger-quality check catches bad ones before they cause instability.
- **Deterministic limits.** Solver limits are counted in solver steps, not wall time. Solvers are pinned by policy.
- **Stability checks.** Nightly, a sample of proofs is re-checked under shuffled solver seeds and reordered contexts. Fragile proofs are flagged in the receipt.
- **Escalation, never silent fallback.** When a goal exceeds its budget, the agent escalates the open obligation to a human. The toolchain never switches a proof to a runtime check by itself; that takes `@check(runtime)` and an owner.

### Scale

The gate's cost decides adoption as much as any language feature. Checks run in tiers:

| Tier | What runs | Target |
| --- | --- | --- |
| Agent loop | Type checking and verification of changed functions, using the proof cache | Seconds |
| Pull request | Replay of every affected certificate; verification of every obligation whose elaborated context hash changed; classification; determinacy; hatch diff | Minutes for a 1% change to a 1M-line codebase |
| Nightly | Mutation audits, stability checks, model checking, differential fuzzing, translation validation | Hours |
| Release | Full rebuild, full replay, reproducibility check, provenance | Hours |

Certificates and receipts are kept for every release and for a policy-set window on other builds; everything else is garbage-collected. Phase 0 and phase 1 measure the following and publish them as targets:
- certificate bytes per thousand lines;
- replay time per thousand lines;
- gate time for a pull request;
- full-rebuild time at one million lines.

### Time to rewrite

A useful test of how ready a codebase is for agents is this: how long would agents take to rewrite it, and would you trust the result? JuLang is designed to make the answer "quickly, and yes". `ju rewrite-check` checks a new implementation of a module against the unchanged spec and the same budgets. It then runs the new and old versions differentially in the reference interpreter. The old version may be foreign code through the C ABI, which turns porting into JuLang into an ordinary rewrite. A full rewrite then needs the same review as any other change: the receipt.

## Verification stack

JuLang covers all seven layers of the verification stack. Most of them come from a few shared mechanisms: specs, capabilities and the reference interpreter.

| Layer | JuLang feature | Built on |
| --- | --- | --- |
| 1. Codebase shape | Refinement and sum types; spec/implementation split; `ju migrate` codemods; editions for deleting old APIs | Types, specs |
| 2. Static analysis | Type checking; `uses` ceilings and dependency grants as architecture boundaries; dead-code and unused-export detection; lint rules written in JuLang | Capabilities, whole-program view |
| 3. Testing | `example` and `witness` blocks; `.jut` tests; contract-driven fuzzing (`ju fuzz`); model-based tests from spec models; differential tests against the reference interpreter; mutation testing of code and specs | Specs, reference interpreter |
| 4. Formal methods | SMT and tactic proofs with certificates; model checking of concurrent and distributed protocols, weak-memory code and liveness (`ju model`); export of hard goals to Lean | Proof kernel |
| 5. Runtime | Runtime-checked contracts at the `tested` level; deterministic simulation; record and replay; `observe` | Capabilities |
| 6. Feedback loop | Agent protocol; proof cache; hermetic builds with lockfiles; capability sandboxing; receipts as gate results | Toolchain |
| 7. Agent judgment | Human review of spec diffs, hatch diffs and receipts | Receipts |

### Deterministic simulation, in detail

Every source of nondeterminism arrives as a capability or an explicit value: clock, randomness, network, disk, scheduling, time zones and hash seeds. A test can pass in seeded simulated versions of all of them. A whole distributed system then runs in one process, reproducibly, with injected faults, and any failure replays exactly from its seed. This is the FoundationDB approach, but the language enforces it rather than relying on discipline.

- **Choice points.** There are no data races. The scheduler's choice points are therefore exactly the `sync` operations and the blocking capability calls. For `seq_cst` code, systematic exploration (bounded, with PCT-style prioritisation) covers every interleaving.
- **Weak memory.** Weaker atomic orderings allow outcomes that no interleaving produces. Those are explored by a weak-memory model checker in `ju model`, or listed as unexplored in the receipt.
- **Same floats everywhere.** Floating point is deterministic across targets, so a replay on a laptop matches a failure seen in production.
- **FFI.** Extern modules must be stubbed in simulation, or the test is marked non-deterministic in the receipt.

### Debugging and operations

Humans don't read code to approve it, but they do read it during incidents. JuLang supports that:
- source maps from machine code to `.ju` lines and named invariants;
- record and replay;
- `ju explain <receipt line>`, which shows the obligation, its certificate and the code it covers;
- `ju export c`, which emits readable C with contracts as assertions. This is a way out, so adoption is never a one-way door.

## Worked example

This follows the `cache` spec from the intent layer through one agent loop: implement, fail, fix, audit, receipt. The terminal output and receipt are design mock-ups showing the intended format, not measured runs.

### 1. The agent's implementation

The agent picks a representation and states how it maps to the spec's abstract model. It never edits `cache.jus`.

```ju
impl module cache

struct Cache[K: Hash + Eq + Copy, V] {
  slots: FixedMap[K, V]
  order: Ring[K]
}

refines Cache {
  entries = self.slots.as_map()
  capacity = self.slots.capacity
  invariant order_is_keys: self.order.as_seq().distinct() && self.order.as_seq().to_set() == self.slots.keys()
  invariant same_capacity: self.order.capacity == self.slots.capacity
}

fn new(capacity: usize, seed: HashSeed) -> Cache[K, V] {
  Cache { slots: FixedMap.new(capacity: capacity, seed: seed), order: Ring.new(capacity) }
}

fn get(c: Cache[K, V], k: K) -> Option[proj V] of c {
  c.slots.get(k)
}

fn put(inout c: Cache[K, V], k: K, own v: V) -> Option[(K, V)] {
  if c.slots.contains(k) {
    Some((k, c.slots.replace(k: k, v: v).unwrap()))
  } else {
    let evicted = if c.slots.len == c.slots.capacity {
      let oldest = c.order.pop_front().unwrap()
      Some((oldest, c.slots.remove(oldest).unwrap()))
    } else {
      None
    }
    c.order.push_back(k)
    c.slots.insert_new(k: k, v: v)
    evicted
  }
}
```

**The proof obligations:**
- **`unwrap`.** Under `nopanic`, each `unwrap` is a proof obligation, not a runtime check. Both are discharged by `fits` (capacity > 0, so a full cache is non-empty), `order_is_keys` and the "full" branch condition.
- **Cost budgets.** The full-cache path hashes three times (`contains`, `remove`, `insert_new`), and the replace path twice. Each `FixedMap` operation probes at most `capacity` slots. That is where the spec's `3 * K.hash_cost + 3 * c.capacity * K.eq_cost` comes from.
- **Alloc budget.** `FixedMap.new` reserves two slots per unit of capacity, which keeps the load factor at or below one half, and `new` also allocates the ring. Hence `3 * size_of[K] + 2 * size_of[V]` per unit of capacity.
- **Worst-case probes.** With `2 * capacity` slots, a lookup probes at most `2 * capacity` of them, which gives the `2 * c.capacity * K.eq_cost` term in `get` and `6 * c.capacity * K.eq_cost` across `put`'s three operations.
- **Nothing is dropped.** `put` returns whichever value it removes, whether replaced or evicted, so it drops nothing and needs no `V.drop_cost` term.

### 2. The first attempt fails

The agent's first draft forgot the eviction branch. The compiler returned the `E-ENSURES` diagnostic shown in Agent interface, with the counterexample "capacity 1, put a second key". The agent added the branch and re-ran `check`. The whole loop runs without a human.

### 3. The spec audit

In the owner's first draft of the spec, before it was ever merged, the full-cache clause only said "some key from `old(c.entries)` was removed". `ju spec-audit` runs on drafts, and it reported:

```
$ ju spec-audit cache
  determinacy   FAIL  put: two results allowed for the same input
                  input:  capacity 2, entries {1: 10, 2: 20}, put(k: 3, v: 30)
                  run A:  evicts (1, 10)     run B:  evicts (2, 20)
                  declare the choice with `choose`, or add an ensures that picks one
  mutants       46: killed 41, equivalent 3, undetermined 2, survived 0
```

Which key to evict is a decision for the spec owner, not the agent. The owner left it open on purpose: they declared `choose evicted in old(c.entries).keys` and added the `may_evict_oldest` witness, so FIFO stays allowed. Had they wanted to require FIFO, they would have added an `order: Seq[K]` model and an `ensures` that picks its head.

### 4. The receipt the reviewer reads

```
receipt cache  edition 2027  ju 1.4.2  elaborator e1  goals g1  kernel k1 (mh:sha2-256:51ac…)
  identity (attested)
    inputs          spec mh:…9f2c  impl mh:…07be  policy mh:…c411  core-ir mh:…5d10
    artifacts       x86_64-linux mh:…e7a2   wasm32-wasip2 mh:…41c9
    deps            core 1.0         spec mh:…aa01  claims: proved+budgets, no hatches, no ffi
                    collections 1.0  spec mh:…3be9  claims: proved+budgets, no hatches, no ffi
    trusted         kernel k1; elaborator e1; goals g1; semantics core-2027;
                    backends LLVM 21, ju-wasm 1.4 (assumed); core-ir → artifacts (attested, no --rebuild)
    out of scope    malicious owners; hardware faults; speculation; timing outside @ct; abort/OOM as signals
  certified
    level           proved+budgets (declared, reached)
    cache.new       alloc <= cap·(3·size_of[K]+2·size_of[V]+16)+64   nopanic†
    cache.get       cost worst <= 30 + K.hash_cost + 2·cap·K.eq_cost   alloc 0  nopanic†
    cache.put       cost worst <= 60 + 3·K.hash_cost + 6·cap·K.eq_cost   alloc 0  nopanic†
    spec change     new module (no previous spec) · approval storage_team, record mh:…0c3e
    nondeterminism  put.evicted (declared with choose)
    effects         none (no capabilities, no capability rows, no observe points)
    hatches         none   axioms none   ffi none
  assumed
    uniform_hash(K) → cost expected of cache.get, cache.put (declared per Hash impl)
  attested
    spec audit      determinacy ok
    mutants         46 = killed 41, equivalent 3, undetermined 2, survived 0   (nightly, impl mh:…07be)
    stability       sampled proofs stable under 5 solver seeds                 (nightly, impl mh:…07be)
  † resource exhaustion excluded: new allocates; get and put declare no stack budget
```

The reviewer has three things to check:
1. The spec is new, and the owner's approval record is listed. The declared choice `put.evicted` is a decision the owner made on purpose: it records that eviction order is open.
2. There are no hatches, axioms, FFI or runtime checks.
3. The only assumption, `uniform_hash(K)`, affects expected costs alone. It belongs to each key type's `Hash` impl, and production seeds must come from real randomness.

## Built to last

JuLang is meant to sit underneath many applications for at least a decade. The ways that kind of infrastructure fails are known, and each one gets a design response.

| Failure mode over a decade | Design response |
| --- | --- |
| Language churn breaks old code | **Editions** every three years. Every compiler builds every edition, and modules of different editions link together through proved cost and semantics conversions. Removals ship with codemods whose spec rewrites are equivalent-by-migration |
| A breaking change hides in a minor release | Semver computed from classification certificates; the registry checks them |
| Every leaf fix rebuilds the world | Dependents bind to spec hashes and claims summaries, not full receipts. Proofs are re-run only for obligations whose elaborated context changed |
| Old proofs can't be checked | Receipts store core IR, so checking them needs only the small, archived elaborator, goal generator and kernel. Kernels are small, frozen per major version, and kept as reproducible builds. The Lean toolchain is vendored per semantics edition |
| Cryptography ages | Multihash and named signature suites; a post-quantum migration is a format bump |
| Text and time change | Unicode versions are explicit in `text.unicodeNN` modules. Time-zone data is a pinned, versioned dependency reached through a capability |
| Hardware changes (scalable vectors, RISC-V, CHERI) | Portable `Simd` with scalable widths; layout is ABI only under `@layout`; capabilities map onto CHERI and WASI; backends sit behind a narrow core-IR interface. Accelerators are explicitly out of scope until an offload subset is designed |
| Agents change, a lot | Guarantees depend only on the kernel, never on the agent being good. The protocol is model-agnostic and versioned. Better agents raise proof throughput; they don't change what a receipt means |
| Agents turn adversarial | Already the threat model: protected gate, base-revision ownership, content-bound approvals, red-team CI |
| Owners leave, teams reorganise | Owner inheritance, a mandatory fallback owner, inactive-owner flags in receipts, rationale stored in approval records inside the repo |
| A hosting platform disappears | Owners map to version-control identities. Approvals and rationale live in the repo, not in a platform's review threads |
| The toolchain becomes a single point of failure | Normative semantics in Lean, a public conformance suite, a second kernel, and independent implementations encouraged |
| Teams want out | `ju export c` and C ABI interop: leaving is possible, so adopting is safe |
| Supply-chain attacks | Per-dependency grants of capabilities, FFI, hatches and level; receipts verified on lock; hermetic, reproducible builds with provenance |
| Governance capture or stagnation | The language spec has owners and an RFC process with conformance tests. Language owners are a named group with a fallback, like any repository. Editions are the only way to remove features |

## Specification roadmap

This design says what JuLang does. Implementing it needs five layers of precise definitions, in dependency order: each layer rests on the ones above it.

| Layer | What must be defined | Notes |
| --- | --- | --- |
| 1. Core semantics | Grammar (EBNF, keywords, precedence, newline and continuation rules, LL(1) check); typing rules (inference, generics, coherence, refinements, linearity, capability rows); core IR semantics including undefined behaviour; memory model (parameter modes, moves, `proj`, `T of x`, `inout` views and captures, drop order); numeric semantics | Decide first. Written in Lean. Projection soundness is a gate, with the Hylo-style fallback |
| 2. Spec and proof | Spec logic (quantifiers and triggers, ghost state, `old()`, `modifies`, `effects`, `fails … when`, `choose`, refinement of models); the rule that a spec's meaning is spec-owned; classification certificates, model migrations and simulation proofs; kernel logic, checker split and certificate format; SMT-to-certificate translation; cost semantics (edition cost tables, cross-edition conversions, amortised and expected cost); mutation operators and kill criteria | Sets what a proof means |
| 3. Runtime and concurrency | Capability creation, narrowing, rows and per-dependency grants; `observe` non-interference; ghost event traces; `Secret` labelling and `@ct`; RC11-style atomics; stackful tasks and typed cancellation; determinism rules for simulation; abort semantics; how `fails` compiles | |
| 4. External interfaces | ABI and data layout; stable plugin ABI; C ABI, `ju bind` and WASM component bindings; extern modules; freestanding profile; packages, visibility, `ju.toml`, `ju.lock` and policy; typed derives; editions; JSON schemas for diagnostics, the protocol, receipts, approval records and certificates | Machine formats are versioned like APIs |
| 5. Proof it works | Conformance suite run against the compiler and the reference interpreter; minimal verified standard library; bootstrap language for the first compiler (Rust or OCaml, with Lean for the kernel and semantics) | |

## Risks and roadmap

The largest risk is that JuLang needs a new language when verified Rust is becoming practical. Its case rests on what a verifier bolted onto Rust can't easily offer:
- specs as owned files with certified change classes;
- performance and effect budgets;
- capabilities that contain dependencies;
- a design without aliasing that keeps automation succeeding.

Phase 0 tests that case before the large investment.

### Risks

| Risk | Why it matters | Mitigation |
| --- | --- | --- |
| Verified Rust gets good enough | Tools like [Anneal](https://github.com/google/anneal), Verus, Aeneas, Creusot and Prusti bring proofs to an existing ecosystem | Phase 0 runs on Verus; interop through the C ABI; position JuLang for new, high-assurance components first |
| Specs are wrong in ways audits miss | A precise spec of the wrong behaviour passes every check | `example` and `witness` blocks, determinacy, spec review as the human's main job, model checking for protocols |
| Proof automation stalls on real code | Agents loop forever on hard goals | Deterministic per-goal limits; escalate to a human with the open obligation; the `tested` level as an explicit, visible fallback |
| Proofs are brittle | Unrelated changes break proofs; teams lose trust | Modularity, opaque definitions, trigger checks, pinned solvers, stability checks |
| Certificates don't cover enough | Kernel replay fails on non-linear or bit-vector goals | Phase 0 measures coverage; tactic proofs emit kernel terms directly as a fallback |
| Kernel or semantics bugs | Everything rests on them | Small kernel with separate checkers, semantics in Lean, kernel soundness proof, second kernel, differential testing |
| Projections turn out unsound | The memory model depends on them | Soundness gate in phase 1, with the Hylo-style fallback already designed |
| The gate is too slow or too expensive | CI cost decides adoption | Tiered checks, claims summaries, published scale targets from phase 0 |
| Concrete cost bounds are tedious | Humans won't write `<= 60 + 3 * K.hash_cost` by hand | Agents propose budgets; humans accept or tighten; budgets are only required at `proved+budgets` |
| Capability threading is verbose | Developers resist passing capabilities through every layer | Bundles, capability rows on closures, and the ambient write-only `observe` |
| No comments drives people away | Newcomers lose context | Structured references, approval-record rationale, `ju why`; measured in phase 0 with a kill threshold |
| Spec ownership becomes a bottleneck | Unowned or overloaded specs freeze modules or get rubber-stamped | Inheritance, fallback owners, lighter approval for `tested`, review-load metric in phase 0 |
| Starting with no ecosystem | No libraries means no adoption | `tested` level and `ju bind` for fast porting; typed derives; verified standard library first; `ju export c` as a way out |

### Roadmap

0. **Phase 0: test the bets (months, not years).**
   - Build a `.jus` front end, classification certificates, receipts and the agent protocol on top of Verus, without a new compiler.
   - Measure on 40–60 modules. At least 30% of them must be I/O, concurrency or protocol code, not just data structures.
   - Each measure has a threshold set in advance:

   | Measure | Threshold |
   | --- | --- |
   | Obligations agents discharge without human proof help | ≥ 90% |
   | Discharged obligations that produce certificates the kernel can replay | ≥ 95% |
   | Proofs stable under seed shuffling | ≥ 99% |
   | Reviewer time and defect escapes, spec + receipt review vs diff review (blinded) | Spec review must win on both |
   | Human hours to write a spec, examples and budgets, per module | Measured and published |
   | Owner review hours per week | Measured and published |
   | Newcomer comprehension, no comments vs comments (blinded) | No worse than 15% below |
   | Gate time and certificate size per thousand lines | Measured and published as the phase-1 targets |

   - Missing any threshold means rethinking before phase 1:
     - missing proof discharge, replayable certificates or review outcome sends the project back to design;
     - missing comprehension reopens the no-comments rule.
1. **Phase 1: core and trust base.** Grammar; the Lean semantics of core JuLang with the projection soundness gate; reference interpreter extracted from it; proof kernel and checkers with SMT certificates; native backend.
2. **Phase 2: the intent layer.** `.jus` specs, ownership and approval records, classification certificates, the protected gate, escape-hatch gating, receipts with claims summaries, the agent protocol and diagnostics, assurance levels, `.jut` tests.
3. **Phase 3: spec quality and trust depth.** Determinacy and mutation audits, fuzzing from contracts, deterministic simulation, kernel soundness proof, elaborator proof, second kernel.
4. **Phase 4: performance, effects and interop.** Worst-case, amortised and expected cost; cross-edition conversions; alloc and stack budgets; effect traces, `observe`, `Secret` and `@ct`; measured latency gates; `ju bind` and extern modules; typed derives.
5. **Phase 5: reach.** WASM component backend, verified baseline backend, translation validation, freestanding profile, plugin ABI, Lean export, model checking including weak memory, package registry with certified semver, verified standard library 1.0.

### Prior art

- **[Anneal](https://github.com/google/anneal)** for the small-kernel trust model, receipts and agent skills.
- **Dafny, Verus, F\*, SPARK, Why3, Prusti, Creusot, Kani and Liquid Haskell** for contract-based and refinement-type verification.
- **Hylo** for mutable value semantics and projections.
- **WUFFS** for proving bounds and overflow so that no runtime checks remain.
- **RaML and automatic amortised resource analysis (AARA)** for concrete, amortised cost bounds.
- **CompCert and CakeML** for verified compilation; **Alive2** for translation validation.
- **Pony, Austral, E, WASI and CHERI** for object capabilities; **Koka** for effect typing.
- **Jif and FaCT** for information flow and constant-time programming.
- **GenMC** for weak-memory model checking.
- **Go** for a single iteration keyword; **Rust editions** for evolving a language without breaking old code.
- **FoundationDB and Antithesis** for deterministic simulation testing.
- **SLSA and Sigstore** for build provenance.
- **Lauren Tan ([@poteto](https://x.com/poteto))** for framing the language as an agent harness, and for her [audit prompt](https://poteto.fyi/en/prompts/audit-all-unstructured-agent-facing-text-four-step-prompt/) that turns agent-facing prose into types, lints and tests.
