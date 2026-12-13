# JuLang design: the spec is the program

Draft, December 2026. Everything here may change before 1.0; [ju0](ju0.md) is the part that runs today.

## Thesis

In JuLang, programming means writing contracts. A JuLang program is a precise description of what a piece of software is: its data, its states, the operations it accepts, what each operation must do, what must never happen, how it talks to the outside world, and how fast it has to be. There is no implementation language. Implementations are produced by materializers (agents, synthesizers, or hand-written escape hatches), checked against the spec by deterministic tools, and stored in a content-addressed cache. Delete the cache and nothing is lost.

We stopped reading assembly once compilers earned our trust. Two facts made that safe:
1. The compiler's input fully determines what its output means.
2. The translation is checked, by testing, by use at scale, and in a few cases by proof.

JuLang needs the same two facts, and each one becomes a rule in the language:
1. **Determinacy.** If two implementations both satisfy a spec, no user can tell them apart, except where the spec says on purpose that the choice is free. This is what makes "implementation is a cache" true rather than a slogan. Regenerating can't change behaviour the spec cares about, because the spec cares about all observable behaviour.
2. **Evidence, not trust.** Materializers are untrusted. Each cache entry carries evidence that it refines the spec, and that evidence is checked by tools that never call a model.

A third rule comes from who JuLang is for:

3. **Precision is easy.** If specs are the only thing engineers write, writing a precise one has to be an ordinary skill, as ordinary as writing a function is today. Formal specification has always been a specialist's craft. JuLang treats that as a design failure to fix, not a fact to accept. The goal is that an engineer who can write a web handler can write a precise spec for the same service in the same afternoon, with no training in logic (see "Making precise specs easy").

The spec language borrows from languages that were always "beyond code":
- **TLA+ and Quint:** systems as state machines, actions as transitions, safety and liveness as properties over behaviours.
- **Lean:** refinement and dependent types, theorems as first-class items, proofs found by anyone and checked by a small kernel.
- **Alloy:** bounded instance finding, so you can ask a spec "show me an example of X" before anything is built.
- **Dafny and Event-B:** pre/postconditions, and refinement as the relation between an abstract spec and a concrete system.

## Why no check asks a model

A spec written partly in prose and checked by agents has the right premise and the wrong mechanics. Almost every mechanism asks a model for a judgment, so the guarantees are only as strong as the model.

| Concern | Prose spec, checked by agents | JuLang |
| --- | --- | --- |
| Spec text | Formal shapes filled with prose (`effect: "..."`) | Formal logic only; no clause has free-text meaning |
| Who checks the implementation | A verifier agent writes tests from the prose | Oracles are derived mechanically from the spec: postconditions, a reference interpreter, invariants |
| Behaviour stability across rebuilds | Lock-file snapshots of past builds | Determinacy is checked on the spec, so every valid rebuild behaves the same |
| Ambiguity detection | An LLM reads the spec | Vacuity, determinacy and exhaustiveness checks by solver and model checker |
| Bug triage | A diagnostics agent guesses "implementation bug" or "spec defect" | Trace checking: is the observed trace allowed by the spec? The answer is yes or no |
| Fixing implementation bugs | Agent hot-swaps production code | Evict the entry and rematerialize through the same gate; rollout follows deploy policy |
| Design rationale | `rationale "..."` prose that also changed the hash and the prompt | No prose in source; names, structured references, approval records |
| Rules that need world knowledge ("no phishing domains") | Free text | `oracle` declarations: typed, versioned external facts |
| Cache key | Includes a lock file the build rewrites, so the cache never hits | Includes only inputs the build never writes |

## The model of software

A JuLang system is a state machine with surfaces, running in an environment.

- **Types** describe values.
- **State** is the system's variables, each `durable` (survives a crash) or `volatile` (lost on a crash).
- **Actions** are atomic transitions, triggered by calls arriving on a surface. **Queries** are actions that can't change state.
- **The environment** is everything outside: clock, randomness, storage, network, other services, external datasets. The system reaches it only through declared capabilities, each with a model in the standard library.
- **Surfaces** are the wire contracts: HTTP, CLI, MCP, a library ABI, a TCP protocol.
- **Properties** are invariants, step properties, temporal properties and theorems.
- **Budgets** are latency, throughput and memory limits.

### What "observable" means

The observable behaviour of a system is the set of traces of events at its boundary: bytes in and out on surfaces, and calls to environment capabilities. Internal state, data structures, and the choice of language and libraries are not observable. Timing is observable only through budgets and through behaviour that reads the clock.

An implementation **refines** a spec when every trace it can produce is a trace the spec allows, and it meets the spec's liveness properties and budgets. Two implementations that both refine a determinate spec produce the same traces, up to declared choices. That sentence is the formal content of "implementation is just a cache".

## The language

### Files

| File | Written by | Committed | Meaning |
| --- | --- | --- | --- |
| `*.ju` | Humans (agents may propose) | Yes | Specs: the only source of truth |
| `ju.toml` | Humans | Yes | Targets, verification strength, deploy profiles, allowed dependencies |
| `ju.lock` | Toolchain, on explicit update | Yes | Pinned toolchain, standard library, oracle dataset versions |
| `.ju/approvals/` | Toolchain, on owner approval | Yes | Signed approval records, including the "why" of each spec change |
| `.ju/corpus/` | Toolchain | Yes | Inputs that once broke a cache entry; inputs only, never expected outputs |
| `.ju/cache/` | Materializers | No | Implementations, builds, evidence, receipts |

The build never writes to `ju.lock`. Updating pins is a separate command (`ju lock update`) and a reviewed change.

### Types

Spec types are mathematical. `Int` and `Nat` are unbounded, `Seq`, `Set`, `Map` and `Bag` are values, and there is no null. Machine widths only appear where they are observable, for example in a wire format, and then as refinements: `Nat where self < 2^32`. Overflow doesn't exist at the spec level. Integer `/` and `%` round toward negative infinity, so `-7 / 2 == -4` and `-7 % 2 == 1`, and dividing by zero is an error. Whether the cache uses `u64` or a bignum is its own business, as long as every observable result is right.

```ju
type Port = Nat where 1 <= self && self <= 65535
type Code = String where 6 <= self.len && self.len <= 8 && self.chars.all(Base62.contains)

record Link
  code: Code
  target: Target
  created: Instant
  expires: Option[Instant]
  invariant expires_after_created: expires.all(e => e > created)

enum Resolution { Redirect(Target), NotFound, Gone }
```

A refinement is checked wherever a value of the type is built. A literal in a spec, like `"https://example.com"` used as a `Target`, is checked at compile time.

### Definitions: constructive or declarative

`def` introduces a pure, total function. It describes a value, not a computation: the cache may compute it any way it likes. There are two forms.

```ju
def recent(ts: Seq[Instant], now: Instant) -> Seq[Instant] =
  ts.filter(t => now - t < rate_window)

def sort(xs: Seq[Int]) -> Seq[Int]
  ensures result.is_permutation_of(xs) && result.is_sorted()
```

- The **constructive** form (`= expr`) is executable, so the reference interpreter can run it.
- The **declarative** form (`ensures`) says what the result is. The determinacy check must prove the postcondition pins exactly one result for every input. For `sort` it does, because a sorted permutation is unique. The reference interpreter can't run a declarative `def`, but the postcondition is still an oracle: given an input and the cache's output, checking `ensures` is mechanical.

### State and actions

State variables are grouped by durability. Actions and queries are written as an ordered list of guarded outcomes. The first guard that holds decides. The list must be exhaustive, so the last arm is `otherwise` unless the guards provably cover every case.

Updates use primed names, as in TLA+: `links'` is the value of `links` after the step. Any state variable not primed in an arm is unchanged in that arm, so there are no hidden writes.

```ju
state durable
  links: Map[Code, Link] = {}

state volatile
  accepted: Map[ClientId, Seq[Instant]] = {}

query resolve(code: String) -> Resolution
  let now = clock.now()
  when code !in links => NotFound
  when !live(links[code], now) => Gone
  otherwise => Redirect(links[code].target)
```

Actions run atomically by default. Concurrent calls behave as if they ran one at a time in some order consistent with real time: the cache must be linearizable with respect to the spec. A system that genuinely needs finer-grained interleaving (a distributed protocol, a pipeline) declares sub-steps with `step` blocks and states its properties over them, as in a TLA+ spec.

### Nondeterminism is declared, and comes in two kinds

- `choose x: T where P` means any `x` satisfying `P`, and the implementation picks. Use it when you truly don't care.
- `sample x from rng uniform { y: T | P }` means a uniformly random choice drawn from the `rng` capability. Use it when unpredictability is a requirement, as it is for short codes that shouldn't be guessable.

Everywhere else the spec must be determinate. The determinacy check runs two copies of the spec on the same inputs, the same environment and the same declared choices, and asks a solver (or a bounded model checker for state machines) whether their outputs can differ. Every difference is reported as a concrete pair of runs:

```ju
query find_by_target(url: Target) -> Option[Code]
  ensures result.all(c => links[c].target == url)
```

```
error[E0301] indeterminate result: find_by_target
  state  links = { "aB3x9Zq": Link { target: "https://a.example", ... } }
  input  url = "https://a.example"
  both   result = None
  and    result = Some("aB3x9Zq")
  satisfy the ensures clause.
  fix    strengthen ensures, or make the choice explicit with choose
```

Undecided cases are reported as `unknown`. Under `verify strict`, `unknown` is an error. Under `verify standard`, it's a warning listed in the receipt.

### The environment and capabilities

A spec names every capability it uses. Each one has a model in the standard library: `Clock` is monotonic and advances only between steps, `Rng` produces independent uniform draws, `Kv` is a linearizable key-value store, `Http.Client` sends requests and receives any response its model allows. The environment also owns faults. A crash resets `volatile` state and keeps `durable` state. A network call may time out if its model says it may.

```ju
uses clock: Clock, rng: Rng
```

Capabilities do two jobs:
1. **Meaning.** Every input from the outside world enters the spec through a capability, so the spec stays a closed, checkable object.
2. **Containment.** At runtime the cache gets exactly these capabilities and nothing else (see "Why nobody needs to read the cache"). Generated code can't read the real clock, open a socket or write a file unless the spec says the system does.

### Oracles: facts the spec can't compute

Some rules need knowledge that isn't logic: which hosts are phishing sites, which country an IP is in, what a currency code means. A prose spec writes these as sentences. JuLang turns them into typed external facts.

```ju
oracle blocklist: Set[Host]
  source dataset phishing_hosts
  max_age 1.h
```

To the spec, `blocklist` is an abstract set that the environment may change between steps, as long as it's never older than `max_age`. To the gate, it's an input that verification controls fully. In production it's a capability bound to the dataset version pinned in `ju.lock`. The receipt lists every oracle and its version. The judgment "is this host malicious" stays outside the program, where it belongs. The program's job is precise: never redirect to anything in the set.

### Properties and theorems

```ju
invariant codes_are_keys: links.all((c, l) => l.code == c)

step property targets_never_change:
  forall c in links.keys: c in links' ==> links'[c] == links[c]

property limit_holds:
  always forall c in accepted.keys: recent(accepted[c], clock.now()).len <= rate_limit

theorem never_redirects_to_blocked:
  always forall code: String: resolve(code) is Redirect(t) ==> t.host !in blocklist
```

- An `invariant` must hold in every reachable state.
- A `step property` relates each state to the next (TLA+'s `[][A]_v`).
- A `property` is temporal: `always`, `eventually`, `leads_to`, with fairness declared on actions.
- A `theorem` is any claim about the spec that a human wants established. A `theorem` may call queries, because queries don't change state.

All four are proved, or model-checked to a declared bound, **about the spec**, before any implementation exists. A cache that refines the spec inherits every one of them. Humans reason once, at the spec level. They never re-verify per implementation.

Proofs follow the same philosophy as implementations: **the statement is source, the proof is cache.** Agents and tactics find proofs, a small kernel checks them, and they're stored under `.ju/cache/` keyed by the spec. Lose them and they get found again.

### Examples and witnesses

Concrete scenarios are how humans check that the spec says what they mean. Both run on the reference interpreter, so they work before anything is materialized.

- An `example` must be **entailed**: the spec forces this outcome. It also becomes a test for every cache entry.
- A `witness` must be **allowed**: the spec permits this outcome. Witnesses catch specs that accidentally forbid something the owner wants. They're checked against the spec only and never run against a cache, so a witness can't quietly become a requirement.

```ju
example expired_link_is_gone
  at 2027-01-01T00:00:00Z
  let l = shorten(client: 10.0.0.1, url: "https://example.com/a", ttl: Some(1.s)).unwrap()
  advance 2.s
  check resolve(l.code) == Gone
```

### Surfaces

A surface maps wire input to actions, and action outcomes to wire output. Decoding is total and specified: every malformed input has a defined response. Every outcome of every action reached through a surface must be mapped, or the spec doesn't compile.

```ju
surface http public
  listen 0.0.0.0:8080

  record ShortenBody { url: String, ttl_seconds: Option[Nat] }

  route POST "/links"
    body json ShortenBody else 400
    let url = Target.parse(body.url) else 400 json { error: "invalid_url" }
    call shorten(client: request.peer_ip, url, ttl: body.ttl_seconds.map(Duration.seconds))
    on Ok(l) => 201 json { code: l.code }
    on Err(RateLimited) => 429 header "Retry-After" = "60"
    on Err(Blocked) => 422 json { error: "blocked" }
    on Err(BadTtl) => 400 json { error: "bad_ttl" }

  route GET "/{code}"
    call resolve(code)
    on Redirect(t) => 302 header "Location" = t.to_string()
    on NotFound => 404
    on Gone => 410
```

Surface kinds in v1: `http`, `cli`, `mcp`, `library` (C ABI, or a named host language such as Python or TypeScript) and `tcp` (with a framing spec). Internal modules have no surfaces. Whether they become in-process calls, separate services or something else is up to the cache, guided by budgets and the deploy profile in `ju.toml`.

The JSON schema, the OpenAPI document, the CLI's `--help` text and the MCP tool schemas are all derived from the surface. They're outputs, not sources.

### Budgets

```ju
budget
  resolve latency p99 <= 15.ms at 5_000.rps on profile small_vm
  shorten latency p99 <= 50.ms at 200.rps on profile small_vm
  memory <= 512.MiB with 1_000_000 links
```

Budgets are part of the spec, so a cache that is correct but too slow is a cache miss. They're measured on a declared hardware profile and labelled `measured` in the receipt. Under `verify strict` a spec may also give asymptotic bounds (`cost resolve O(1) expected`), which need proof.

Performance tuning means changing a budget. Asking for faster code without a budget asks for nothing anyone can check.

### No comments, no prose

The lexer has no comment syntax, and there is no `rationale` string. Every piece of text in a spec either has formal meaning, names something that does, or is data that reaches a wire (like `"invalid_url"` above). What comments used to carry goes elsewhere:

| What a comment used to do | Where it goes |
| --- | --- |
| Explain what a rule means | The rule is formal; its name says what it's for |
| Explain why a rule exists | The approval record of the spec change; `ju why <item>` |
| Cite a source | `@ref(rfc: 9110, section: "15.4.3")` |
| Show intended behaviour | `example` and `witness` |
| Warn about an edge case | An `example` for that case, or a refinement type that rules it out |
| TODO | `todo(issue: 142)`: the spec is incomplete and can't be released; listed in the receipt |

## Making precise specs easy

When code is a cache, the spec is the only thing an engineer writes, and a wrong spec is the only bug left that a human ships. So writing a precise spec has to be easy, and that's a design goal with the same weight as determinacy. Precise specification has been hard for decades, and nearly all of the reasons were about tooling and workflow, not about the ideas:

| Why precise specs were hard | What JuLang does instead |
| --- | --- |
| The notation was foreign: set theory, temporal logic, proof scripts | Specs read like simple programs. Logic is a second layer you reach for when you need it |
| A spec was a second artifact beside the code, so it doubled the work and drifted | The spec is the only artifact. There is no second copy to keep in sync |
| A spec was a document you couldn't run | Specs run, answer questions and show counterexamples as you type |
| You had to think of every edge case yourself | The compiler finds the edge cases and asks you about them |
| Every spec started from a blank page | A standard library of specified building blocks |
| Only experts could review one | Changes are reviewed as changed behaviour: concrete scenarios anyone can read |

### 1. Write the simplest program that is correct

This is the biggest lever. Performance belongs to the cache, through budgets, so the spec can be the naive version: linear scans, unbounded maps, recompute everything every time. Few engineers can write temporal logic on day one. Every engineer can write the obviously correct slow version of their software. In JuLang, that version is a precise spec.

The constructive style covers most of a typical service: `when … =>` arms, primed updates and `def … =`. The rate limit in the worked example is a `filter` over a list of timestamps, slow and obvious. The cache may use a token bucket or a ring buffer, and differential testing checks that it agrees. The declarative layer (`ensures`, quantifiers, temporal properties) exists for two jobs a program can't do: saying less than a program would, which leaves the cache free, and stating a claim to be proved.

The rule the docs teach first: write it the way you'd explain it on a whiteboard, and let the cache make it fast.

### 2. Holes: start incomplete, and let the compiler guide you

Like Agda, Idris and Lean, JuLang has holes. A `?` can stand anywhere an expression goes. `ju check` reports each hole with its type, what's in scope, and which examples constrain it. The reference interpreter runs specs with holes. When execution reaches one, it stops and shows the concrete state, so the author answers "what should happen here?" about a real situation instead of in the abstract.

```ju
action shorten(client: ClientId, url: Target, ttl: Option[Duration]) -> Result[Link, ShortenError]
  let now = clock.now()
  when ? => Err(RateLimited)
  when url.host in blocklist => Err(Blocked)
  otherwise => ?
```

```
hole ?1 : Bool                     shorten, guard for Err(RateLimited)
  in scope     client, url, ttl, now, links, accepted
  constrained  example sixty_first_call_is_limited needs false on calls 1-60 and true on call 61
hole ?2 : Result[Link, ShortenError]   shorten, otherwise arm
  constrained  example expired_link_is_gone needs Ok(l) with l.expires == Some(now + 1.s)
```

A spec with holes can be run, explored and reviewed, but it can't be built. Holes are the honest form of "I haven't decided yet".

### 3. The spec interview: the compiler asks, you answer

`ju interview` turns the spec checks into questions with concrete options. There are two kinds:
- **Open questions** come from holes, indeterminate results, unmapped outcomes and unhandled capability failures. The spec doesn't say yet, and it has to.
- **Confirmation questions** come from boundaries. The tool mutates the spec slightly (`<` to `<=`, a dropped guard, a swapped arm order). When a mutant behaves differently on a case no example covers, it asks which one you meant. This is mutation testing aimed at the spec instead of the code. It finds the cases where the author's intent and the spec's text could plausibly have come apart.

```
$ ju interview shortlink.ju
Q1  open      shorten has hole ?1, the guard for Err(RateLimited).
              Client 10.0.0.1 made 60 calls in the last minute; 3 of them returned Err(Blocked).
              Is call 61 rate limited?
    a) no, only accepted calls count     -> ?1 := recent(accepted[client], now).len >= 60
    b) yes, every call counts            -> ?1 := recent(calls[client], now).len >= 60, adds state calls
    c) decide later                      -> keep the hole
> a
Q2  confirm   resolve is called at exactly created + ttl.
              Your spec says Gone. With now <= e in live, it would say Redirect. No example covers this.
    a) Gone, keep it                     -> adds example gone_at_exact_expiry
    b) Redirect                          -> changes live
> a
Q3  confirm   shorten with ttl = 365.d exactly. Your spec accepts it. With d >= max_ttl it would reject it.
    a) accept, keep it                   -> adds example max_ttl_is_allowed
    b) reject                            -> changes the BadTtl guard
> a
3 answered · spec updated · 2 examples added · 0 open questions
```

Every answer is an ordinary spec edit (a guard, a `choose`, or an example), visible in the diff and approved like any other change. The questions come from the solver and the mutator, so the same spec always gets the same questions. Candidate expressions for holes come from bounded enumeration over what's in scope, filtered by the examples. If `ju assist` suggests one, it's labelled as a suggestion. Nothing about the verdict depends on where a candidate came from, because the chosen clause is checked like any other.

The interview ends when there are no open questions and every boundary is pinned. At that point the spec says what the author means in every case the tools could find, and the cache has nowhere left to improvise.

### 4. Building blocks that come with proofs

Most of a real system is familiar shapes: rate limiters, idempotency keys, paginated listings, resources over a durable store, sessions, job queues with retries, caches with expiry, append-only logs, sagas. The standard library ships each one as a parameterized spec with its examples written and its properties already proved. Using one takes one line, and its theorems come with it.

The worked example's rate limit, using the library:

```ju
use std.patterns.SlidingWindowLimit

state volatile
  limiter: SlidingWindowLimit[ClientId](max: 60, per: 60.s) = .empty

action shorten(client: ClientId, url: Target, ttl: Option[Duration]) -> Result[Link, ShortenError]
  let now = clock.now()
  when !limiter.allows(client, now) => Err(RateLimited)
  when url.host in blocklist => Err(Blocked)
  when ttl.any(d => d <= 0.s || d > max_ttl) => Err(BadTtl)
  otherwise =>
    sample code from rng uniform { c: Code | c.len == 7 && c !in links }
    let link = Link { code, target: url, created: now, expires: ttl.map(d => now + d) }
    links' = links.put(code, link)
    limiter' = limiter.record(client, now)
    Ok(link)
```

```
$ ju diff shortlink.ju@hand-written shortlink.ju
  shorten  equivalent (kernel-checked)
  removed  property limit_holds; now provided by SlidingWindowLimit.never_exceeds (proved in std)
```

Library specs are owned by the standard library team, follow the same change classification as any other spec, and are versioned through `ju.lock`.

### 5. Feedback while you type

The language server treats a spec as a live program:
- examples turn green or red inline;
- a failed property shows its counterexample trace at the clause that broke;
- each module gets a state diagram, and each trace a sequence diagram, both derived from the spec;
- `ju run --reference --watch` serves the spec through its surfaces and reloads on save, so `curl localhost:8080/links` hits the spec itself.

The target is one second for every check that doesn't need a long solver call, so precision feels like editing code with a fast type checker.

Two tools from earlier sections belong here too:
- **Run the spec.** `ju run --reference` serves the spec itself. It's slow, but it works before anything is materialized, so a product owner can click through the real behaviour.
- **Ask the spec questions.** `ju explore` finds instances and traces, as Alloy does: "show a trace where `resolve` returns `Gone` less than a second after `shorten`". If no instance exists, it says so, which often reveals a constraint nobody intended.

### 6. Start from what already exists

New specs rarely start from nothing.
- **`ju learn`** reads boundary traces from an existing system: HTTP logs with bodies, recorded CLI runs. From them it infers candidate guards and invariants (deterministically, in the style of Daikon) and writes a draft spec full of holes and examples. Then `ju trace check` runs the old system's traces against the new spec, which turns a rewrite into a checked migration.
- **`ju assist spec`** drafts from documents, tickets or legacy code. Its drafts must take the form of examples and holes, not finished logic, so the owner validates them by answering interview questions rather than by reading formulas. It's advisory and never on the verdict path.

### 7. Review behaviour, not formulas

`ju diff` shows a spec change as changed behaviour: the examples and generated traces whose outcome differs between the old spec and the new one, side by side.

```
$ ju diff main..count-all-calls
  breaking  shorten
    given   client 10.0.0.1 made 57 accepted and 3 blocked calls in the last 60 s
    before  shorten(client: 10.0.0.1, url: "https://example.com", ttl: None)  -> Ok(...)
    after   shorten(client: 10.0.0.1, url: "https://example.com", ttl: None)  -> Err(RateLimited)
```

A reviewer who doesn't read quantifiers can still review this. The logic is there for those who want it.

### 8. A small language on purpose

The language has two layers, and a newcomer needs only the first.

| Layer | Concepts |
| --- | --- |
| Everyday | Types, records and enums · refinements (`where`) · `def` · `state` (durable, volatile) · `action` and `query` with `when` · primed updates · `uses` · `example` · `surface` · holes |
| Precision | `choose` and `sample` · `ensures` · `invariant` and `property` · `theorem` · `witness` · `oracle` · `budget` · `migrate` |

The everyday layer has ten concepts, about what a first programming course teaches, and it's enough to write a complete, determinate spec for a typical service. The interview supplies the precision the author didn't think of. There's one way to write each thing, and `ju fmt` has no options.

This shifts what engineering skill means. Writing implementations becomes a specialist skill, practised by the people who build materializers, the standard library and the toolchain. For everyone else, the skill is saying exactly what software should do, and JuLang should make that as learnable as programming became.

## Materialization

`ju build` turns a spec into a verified cache entry. The pipeline runs the same way on a laptop and in CI.

```
 .ju specs ──▶ elaborate ──▶ spec checks ──▶ cache lookup ──hit──▶ done
                             (no impl)          │ miss
                                                ▼
                                         revalidate old entry ──pass──▶ store
                                                │ fail
                                                ▼
                         materializer (untrusted) ⇄ gate (deterministic)
                                                │ pass
                                                ▼
                                       store entry + receipt
```

1. **Elaborate.** Parse and type-check the specs, then normalize them to a core logic. The normalized form is hashed, so renaming a local `let` or reformatting doesn't change the hash.
2. **Spec checks.** These need no implementation: types, exhaustiveness, vacuity (a guard that can never hold, an action that can never fire), determinacy, examples and witnesses, invariants and theorems. Proofs come from the proof cache or are found again.
3. **Cache lookup.** The key is the hash of:
   - the normalized spec of the module and everything it imports;
   - the target profile from `ju.toml`;
   - the toolchain, standard library and oracle pins in `ju.lock`;
   - the verification strength.

   Nothing the build writes is part of the key.
4. **Revalidate.** On a miss, the gate first checks whether the previous cache entry for this module still refines the new spec. Many spec changes (a new theorem, a looser budget, an added example the old entry already satisfies) don't require new code. Revalidation keeps rebuilds cheap and keeps code from churning without reason.
5. **Materialize.** A materializer produces a candidate implementation in any language allowed by `ju.toml`, plus whatever evidence it can supply (proofs, an abstraction function). The gate checks it and returns structured counterexamples, and the materializer tries again until it passes or hits its limit.
6. **Store.** The passing entry goes into `.ju/cache/<key>/` with its build, its evidence and a receipt.

### Materializers

A materializer is anything that turns a spec into code: a coding agent, a program synthesizer, a template for a well-known shape (CRUD over a store, say), or a person writing an `extern` component. The gate doesn't care which. Several can run in parallel, and the first to pass wins. A shared remote cache works like Bazel's: one team's verified entry serves everyone with the same key. Entries are accepted because their evidence checks, not because of who built them.

### The cache contract

Every entry must meet one mechanical contract, or the gate can't check it:
- **All nondeterminism goes through capabilities.** The entry gets its clock, randomness, network, storage and oracles from the host. That lets the gate run it under fully simulated, seeded environments. This is deterministic simulation testing, in the style of FoundationDB, and it's required.
- **Runs inside a sandbox with only the declared capabilities.** The default target is a WebAssembly component whose imports are exactly the spec's capabilities. Native targets run behind a capability shim and a syscall filter.
- **Uses only allowed dependencies.** Third-party libraries must appear in the allowlist in `ju.toml`, pinned in `ju.lock`.
- **Exposes a trace port.** The host records surface and capability events, so any run can be checked against the spec.

## Two signals: proved and verified

Humans see one signal per layer, and the two layers answer different questions.

| Signal | About | Question it answers | Established by |
| --- | --- | --- | --- |
| `proved` | The spec | Is the software we described good? Does it have the properties we asked for? | The kernel checks proofs of invariants, properties, theorems, example entailment, determinacy and change classification |
| `verified` | A cache entry | Is this entry the software we described? | The gate: refinement proofs, model checking, spec-derived testing, in whatever mix the entry supports |

`proved` is the signal that matters to people. It's a statement about the design, made once, and it holds for every implementation that will ever exist, because each one must be `verified` against the spec it was proved about. A verified entry inherits every proved claim.

`verified` is a yes-or-no fact about one cache entry. How the gate got there is internal to the cache, the way a compiler's optimisation passes are internal to a binary. Tests, fuzzing and model checking are the cache's business. `ju receipt --evidence` shows them to toolchain engineers and to policy, but approving a change never requires reading them.

Two more labels stay visible because they're about the world, not the code:
- **`measured`:** a budget was met on the declared hardware profile.
- **`assumed`:** something nobody checks, listed with its owner. This covers `extern` components, oracle contents and environment models.

A property explored only up to a bound is reported as `proved to bound 6`, never as plain `proved`.

### How strong `verified` is

`ju.toml` sets the verification strength per module, and the receipt shows it next to the signal:
- **`verify standard`**: the gate uses a refinement proof wherever the entry supplies one, and spec-derived testing for everything else. This is strong evidence, but for the obligations covered only by tests it isn't a proof.
- **`verify strict`**: every obligation needs a refinement proof checked by the kernel. The entry must be materialized into a verification-ready target, such as Verus, Dafny or Lean.

The same spec can be verified at either strength. Moving a module from standard to strict changes no spec text, only how much the cache has to show.

### Inside `verified`: the evidence ladder

| Evidence | How the gate establishes it | Reaches |
| --- | --- | --- |
| Refinement proof | A proof certificate from a verification-ready target, checked by the kernel | All inputs, all schedules |
| Model checking | Exhaustive exploration of the entry's state machine against the spec, up to a declared bound | All behaviours within the bound |
| Spec-derived testing | Listed below | Everything the gate tried, with the effort and mutation score reported |

### Spec-derived testing

No model writes a test. Every oracle comes from the spec:
- **Examples** run against the entry.
- **Differential testing.** Random action sequences, generated from the spec's types and guards, run on the entry and on the reference interpreter in the same simulated environment. Outputs at the boundary must match. Where the spec declares `choose` or `sample`, the interpreter runs in checking mode: it accepts the entry's choice if the choice satisfies the declared predicate, then continues from the state that choice produces.
- **Postconditions as oracles.** For declarative `def`s and `ensures` clauses, every observed input/output pair is checked against the predicate.
- **Wire fuzzing.** Coverage-guided fuzzing of each surface, including malformed input, checked against the surface's decoding rules.
- **Fault injection.** Crashes, restarts, timeouts and capability failures, as the environment model allows them. After a crash, `durable` state must survive and `volatile` state must reset.
- **Linearizability.** Concurrent client histories are checked against the spec's sequential semantics.
- **Corpus replay.** Every input in `.ju/corpus/` runs against every new entry.
- **Evidence strength.** The gate mutates the entry (flipped comparisons, off-by-one bounds, dropped writes) and reports how many mutants its own tests killed. A test suite that kills few mutants is weak evidence, and the receipt says so.

Seeds and effort limits are derived from the cache key, so the same entry always gets the same verdict.

Boundary traces are the primary check, and they're sound however the entry is built. If the entry also supplies an abstraction function (its internal state mapped to spec state), the gate checks invariants step by step and gives sharper diagnostics. A wrong abstraction function can only make diagnostics worse. It can't make a wrong entry pass.

## Why nobody needs to read the cache

Not reading the implementation is safe only if each way it could go wrong is covered. Here is the accounting:

| Risk | Covered by |
| --- | --- |
| Wrong behaviour | `verified` against a determinate spec, at the strength policy requires |
| Doing more than it should (exfiltration, stray writes) | The sandbox grants only declared capabilities |
| Malicious or vulnerable dependencies | Dependency allowlist, owned by policy and pinned |
| Too slow, too large | Budgets, measured |
| Weak evidence | Mutation score in the evidence report; `verify strict` for modules that need proof |
| The spec is wrong | Not covered by the cache. That's the human's job, supported by `proved` claims and the tools under "Making precise specs easy" |
| Side channels, behaviour the environment models don't capture | Not covered in v1; listed as residual risk |

People can still open a cache entry, the way they occasionally read assembly when debugging a compiler. Nothing requires it.

## Operations and debugging

### Trace checking replaces triage

In production, the host records boundary traces, sampled at a rate set in the deploy profile. `ju trace check` replays a trace against the spec, and the answer is mechanical:
- **The spec forbids the trace.** The cache is wrong. The entry is evicted, the input that exposed the bug goes into `.ju/corpus/`, and a new entry is materialized through the same gate. How the new entry rolls out (canary, staged, immediate) is set by deploy policy. Owners get a report, but no spec change is needed.
- **The spec allows the trace.** The system did what the spec says. If that's not what anyone wanted, the spec is wrong. The report shows the trace step by step in spec terms, like a TLC counterexample, ready for a spec edit.

No model decides which case applies.

### Errors in spec terms

Runtime failures (a capability failing in a way the spec doesn't handle, a budget breach, a trap in the cache) are reported against the spec clause that was executing, through a source map from cache to spec. The stack trace of the generated code is available for toolchain debugging, but people fixing their software don't need it.

## Evolution

### Changing a spec

Every spec change is classified mechanically, using the classification from `julang.md` revision 3:
- **refines** (safe for every client): weaker preconditions, stronger postconditions, tighter budgets, fewer failures;
- **breaking**, with a counterexample;
- **incomparable**, with counterexamples both ways;
- **unknown**, treated as breaking for approval.

Spec changes need an owner's approval. Approval records are signed, stored in the repository, and carry the "why".

### Durable state migrations

Changing the type of `durable` state requires a `migrate` definition from old state to new. The migration must be proved (or model-checked) to map every reachable old state to a valid new state, preserving the invariants. The cache implements the data migration, and the gate tests it like any other obligation.

```ju
migrate links from v3
  links' = old.links.map_values(l => Link { ..l, expires: l.expires.or(Some(l.created + max_ttl)) })
```

### Merging

Git merges text, so two spec changes can merge cleanly and still contradict each other. After every merge, the gate re-runs the spec checks on the merged result. A typical conflict becomes a mechanical failure:

```ju
invariant ttl_capped: links.all((c, l) => l.expires.any(e => e - l.created <= 30.d))
```

```ju
witness vip_links_are_permanent
  let l = shorten_vip(client: vip_client, url: "https://example.com", ttl: None).unwrap()
  check l.expires == None
```

```
error[E0420] witness not allowed: vip_links_are_permanent
  violated  invariant ttl_capped (security.ju)
  by        shorten_vip with ttl = None produces expires = None (vip.ju)
  the spec rules out behaviour this witness requires. Merge blocked.
```

Both authors see exactly which clauses collide. The fix is a spec decision, such as capping only non-VIP links.

## Composition and cache granularity

- **Modules see each other through specs only.** A module's proofs and tests use its imports' specs, never their cache entries.
- **The unit of caching is a module.** Changing a module's spec misses its own entry. Modules that import it then miss too, but revalidation usually passes them without new code. Clients only depend on the imported spec, so if the change refines it, nothing changes for them.
- **Fusion is opt-in.** `fuse [a, b, c]` in `ju.toml` asks the materializer to build several modules as one entry, so they can be optimized together. The gate still checks each spec at its own boundary.
- **Deployment is a cache decision.** One process, several services, serverless: the deploy profile and budgets decide, and the cache follows. The spec doesn't change.

## Worked example: a short-link service

This is a short-link service, written precisely. Rules that a prose spec leaves vague are exact here. For example, only accepted calls count toward the rate limit, the window is a 60-second sliding window, codes are 7 characters and random, and the blocklist is a pinned dataset.

```ju
module shortlink
  owners links_team
  edition 2027
  verify standard

use std.time.{Instant, Duration, Clock}
use std.net.{Url, Host, IpAddr}
use std.text.Base62
use std.random.Rng

type Code = String where 6 <= self.len && self.len <= 8 && self.chars.all(Base62.contains)
type Target = Url where self.scheme in {"http", "https"} && !self.host.is_private()
type ClientId = IpAddr

record Link
  code: Code
  target: Target
  created: Instant
  expires: Option[Instant]
  invariant expires_after_created: expires.all(e => e > created)

enum ShortenError { RateLimited, Blocked, BadTtl }
enum Resolution { Redirect(Target), NotFound, Gone }

uses clock: Clock, rng: Rng

oracle blocklist: Set[Host]
  source dataset phishing_hosts
  max_age 1.h

const rate_limit: Nat = 60
const rate_window: Duration = 60.s
const max_ttl: Duration = 365.d

state durable
  links: Map[Code, Link] = {}

state volatile
  accepted: Map[ClientId, Seq[Instant]] = {}

def recent(ts: Seq[Instant], now: Instant) -> Seq[Instant] =
  ts.filter(t => now - t < rate_window)

def live(l: Link, now: Instant) -> Bool =
  l.expires.all(e => now < e)

action shorten(client: ClientId, url: Target, ttl: Option[Duration]) -> Result[Link, ShortenError]
  let now = clock.now()
  let window = recent(accepted.get_or(client, []), now)
  when window.len >= rate_limit => Err(RateLimited)
  when url.host in blocklist => Err(Blocked)
  when ttl.any(d => d <= 0.s || d > max_ttl) => Err(BadTtl)
  otherwise =>
    sample code from rng uniform { c: Code | c.len == 7 && c !in links }
    let link = Link { code, target: url, created: now, expires: ttl.map(d => now + d) }
    links' = links.put(code, link)
    accepted' = accepted.put(client, window ++ [now])
    Ok(link)

query resolve(code: String) -> Resolution
  let now = clock.now()
  when code !in links => NotFound
  when !live(links[code], now) => Gone
  otherwise => Redirect(links[code].target)

invariant codes_are_keys: links.all((c, l) => l.code == c)

step property targets_never_change:
  forall c in links.keys: c in links' ==> links'[c] == links[c]

property limit_holds:
  always forall c in accepted.keys: recent(accepted[c], clock.now()).len <= rate_limit

theorem never_redirects_to_blocked:
  always forall code: String: resolve(code) is Redirect(t) ==> t.host !in blocklist

example expired_link_is_gone
  at 2027-01-01T00:00:00Z
  let l = shorten(client: 10.0.0.1, url: "https://example.com/a", ttl: Some(1.s)).unwrap()
  advance 2.s
  check resolve(l.code) == Gone

example sixty_first_call_is_limited
  at 2027-01-01T00:00:00Z
  repeat 60
    check shorten(client: 10.0.0.1, url: "https://example.com", ttl: None).is_ok()
  check shorten(client: 10.0.0.1, url: "https://example.com", ttl: None) == Err(RateLimited)
  advance 60.s
  check shorten(client: 10.0.0.1, url: "https://example.com", ttl: None).is_ok()

surface http public
  listen 0.0.0.0:8080

  record ShortenBody { url: String, ttl_seconds: Option[Nat] }

  route POST "/links"
    body json ShortenBody else 400
    let url = Target.parse(body.url) else 400 json { error: "invalid_url" }
    call shorten(client: request.peer_ip, url, ttl: body.ttl_seconds.map(Duration.seconds))
    on Ok(l) => 201 json { code: l.code }
    on Err(RateLimited) => 429 header "Retry-After" = "60"
    on Err(Blocked) => 422 json { error: "blocked" }
    on Err(BadTtl) => 400 json { error: "bad_ttl" }

  route GET "/{code}"
    call resolve(code)
    on Redirect(t) => 302 header "Location" = t.to_string()
    on NotFound => 404
    on Gone => 410

budget
  resolve latency p99 <= 15.ms at 5_000.rps on profile small_vm
  shorten latency p99 <= 50.ms at 200.rps on profile small_vm
  memory <= 512.MiB with 1_000_000 links
```

### The spec catches its own bug

Before anything is materialized, `ju check` finds that the theorem is false:

```
$ ju check shortlink.ju
error[E0510] theorem does not hold: never_redirects_to_blocked
  trace
    1  shorten(client: 10.0.0.1, url: "https://bad.example/x", ttl: None)
         blocklist = {}                        -> Ok(Link { code: "Qm4T0aZ", ... })
    2  environment: blocklist := { bad.example }
    3  resolve("Qm4T0aZ")                      -> Redirect("https://bad.example/x")
  a host can join the blocklist after a link to it is created.
  candidate fixes
    add a guard to resolve: when links[code].target.host in blocklist => ...
    weaken the theorem to: hosts blocked at creation time
```

That's a real product decision that a prose spec never raises. The owner picks one. Say links to newly blocked hosts should stop working:

```ju
query resolve(code: String) -> Resolution
  let now = clock.now()
  when code !in links => NotFound
  when !live(links[code], now) => Gone
  when links[code].target.host in blocklist => Gone
  otherwise => Redirect(links[code].target)
```

### Building it

```
$ ju build shortlink.ju
  spec    determinacy ok · vacuity ok · 2 examples entailed · 4 properties proved
  cache   miss 7f3a91c0 · no previous entry to revalidate
  build   materializer agent:default · target wasm-component · 3 attempts
          attempt 1  differential: shorten at window boundary, cache returned RateLimited at now - t == 60s
          attempt 2  fault: volatile 'accepted' survived restart (written to kv)
          attempt 3  pass
  store   .ju/cache/7f3a91c0

$ ju receipt shortlink
  shortlink                                           entry 7f3a91c0
  proved      codes_are_keys · targets_never_change · limit_holds · never_redirects_to_blocked
              determinacy · 2 examples entailed
  verified    standard
  measured    resolve p99 6.1 ms @ 5k rps · shorten p99 21 ms @ 200 rps · 188 MiB @ 1M links
  assumed     oracle phishing_hosts @ 2026-12-14 · std.time.Clock model · std.random.Rng model
  capabilities clock, rng, kv(durable), net.listen(:8080)

$ ju receipt shortlink --evidence
  verified standard, by spec-derived testing (no refinement proof supplied)
    differential 200k steps · wire fuzz 1.2M inputs · 400 crash points
    linearizability 5k histories · corpus 0 · mutants killed 94%
```

The output above is a design mock-up, not a measured run.

## Tooling

| Command | Does |
| --- | --- |
| `ju check` | Elaborate and run every spec check; no implementation needed |
| `ju explore <query>` | Find instances and traces of the spec |
| `ju interview` | Ask the open and confirmation questions the spec checks found; each answer becomes a spec edit |
| `ju learn` | Draft a spec, with holes and examples, from traces of an existing system |
| `ju run --reference [--watch]` | Serve the spec itself through its surfaces, reloading on save |
| `ju build` | Look up, revalidate or materialize, then gate and store |
| `ju run` | Run the cached entry; build first on a miss |
| `ju receipt` | Show what is proved about the spec, whether the entry is verified and at what strength, and what is measured and assumed; `--evidence` adds the gate's internal evidence |
| `ju diff` | Classify a spec change (refines, breaking, incomparable, equivalent or unknown) and show the behaviour that changed |
| `ju trace check` | Check a recorded production trace against the spec |
| `ju why <item>` | Show the approval records behind a spec item |
| `ju clean` | Delete `.ju/cache/`; never touches specs, `ju.lock`, approvals or corpus |
| `ju lock update` | Update pins in `ju.lock` as a reviewable change |
| `ju assist spec` | Advisory: draft spec proposals; never on the verdict path |

## Scope

JuLang v1 targets software whose behaviour can be stated exactly: services, CLIs, libraries, protocols, data pipelines, agent tools (MCP). It doesn't try to specify visual design, user experience, or the quality of machine-learning outputs. Those can still be built as `extern` components with specified interfaces, but their contents stay outside what JuLang guarantees, and the receipt says so.

## Open problems and risks

| Risk | Why it matters | Response |
| --- | --- | --- |
| Precise specs stay hard to write | This is the goal the whole design rests on. TLA+ and Alloy stayed niche, and if JuLang does too, the premise fails | Treated as a goal, not a risk to mitigate: "Making precise specs easy". Phase 0 has hard thresholds on authoring time and learnability, and missing them sends the design back |
| The spec says the wrong thing | Every check passes and the software is still wrong | Examples, witnesses, theorems, exploration, reference runs. This is the human's main job, and the tools are built around it |
| `verify standard` isn't proof | "No defects" holds only as far as the evidence reaches | The receipt shows the strength next to `verified`; the mutation score shows how strong the tests are; critical modules use `verify strict` |
| Determinacy is undecidable in general | Some specs get `unknown` | Bounded model checking, `choose` to declare intent, `unknown` listed in the receipt |
| Environment models are wrong | A cache can match the model and still fail against the real OS or network | Small, conservative standard models; production trace checking flags divergence |
| Materialization cost and latency | Every cache miss is an agent run | Revalidation, small modules, a shared remote cache, templates for common shapes |
| Proofs need verification-ready targets | `verify strict` restricts the cache's language choice | Accepted: strict modules materialize to Verus, Dafny or Lean targets; standard modules can use any allowed language |
| No cross-module optimization | Spec boundaries block inlining | `fuse` groups |
| Specs grow large | A spec can approach the size of the code it replaces | Phase 0 measures spec size against equivalent hand-written code |

## Roadmap

0. **Phase 0: test the premise.** Build a subset: the everyday layer, holes, examples and witnesses, `http` and `cli` surfaces, and a first set of standard-library patterns. Add the reference interpreter with `--watch`, `ju interview`, determinacy and vacuity checks (SMT plus bounded model checking), one materializer (a coding agent) targeting WebAssembly components, and a gate doing differential testing, wire fuzzing, fault injection and linearizability checking. Write 20 to 30 specs, at least a third of them stateful services with crash and concurrency concerns. Set thresholds in advance:

   | Measure | Threshold |
   | --- | --- |
   | Specs materialized to a passing entry with no human help | ≥ 80% |
   | Seeded defects in materialized entries caught by the gate | ≥ 95% |
   | Rebuild stability: `ju clean` then rebuild ten times; observable differences outside declared choices | 0 |
   | Spec size relative to equivalent hand-written code | Measured and published |
   | Spec bugs found by `ju check`, `ju interview` and `ju explore` before materialization | Measured and published |

   The ease goal gets its own study. Engineers with no formal-methods background get one day of onboarding, then a set of service tasks. Half write the spec in JuLang and half hand-write the implementation, assigned blind:

   | Measure | Threshold |
   | --- | --- |
   | Participants who finish a passing spec after one day of onboarding | ≥ 80% |
   | Time to a passing spec, against time to a hand-written implementation with tests | No slower |
   | Defects in the result, judged against a hidden reference behaviour | Fewer than hand-written |
   | Spec size with the standard library, against hand-written code | ≤ 50% |
   | Ambiguities seeded in the task statement that the interview surfaces before build | ≥ 90% |

   Missing the stability or seeded-defect threshold sends the design back to the drawing board. Those two are the premise. Missing the ease thresholds does the same for the spec language and its tooling, since precision that nobody can write is a premise failure too.
1. **Phase 1: the spec language.** Full grammar, temporal properties, theorems with a proof kernel, the proof cache, change classification with behaviour diffs, approval records, `ju explore`, the language server with live diagrams, `ju learn`.
2. **Phase 2: evidence depth.** `verify strict` through verification-ready targets, model-checked entries, mutation scoring, budgets and profiles, a remote cache.
3. **Phase 3: operations.** Trace recording and `ju trace check`, eviction and corpus, durable migrations, deploy profiles, `fuse`.
4. **Phase 4: reach.** `mcp`, `library` and `tcp` surfaces, more capability models, `extern` components, and the JuLang toolchain specified in JuLang. The [bootstrap](ju0.md) ends once `ju` itself is a spec.

## Prior art

- **TLA+ and Quint** for state machines, primed variables, step and temporal properties, and counterexample traces.
- **Lean** for theorems as first-class items and a small checking kernel; **Agda, Idris and Lean** for holes and type-directed development.
- **Alloy** for instance finding and bounded exploration.
- **Dafny, Event-B, Z and VDM** for pre/postconditions and refinement.
- **P and Ivy** for executable specs of distributed systems.
- **QuickCheck, Hypothesis and model-based testing** for spec-derived tests.
- **Daikon** for inferring invariants from traces; **FlashFill and programming by example** for synthesizing expressions from examples.
- **Elm** for compiler errors written as help, and **Cucumber and specification by example** for scenarios as the shared language of review.
- **Jepsen and Porcupine** for linearizability checking; **FoundationDB** for deterministic simulation.
- **Unison, Nix and Bazel** for content-addressed code and builds, and shared caches.
- **Smithy and TypeSpec** for interface definitions as the source of wire formats.
- **WASI and the component model** for capability-based sandboxing.
- **An earlier JuLang design** (revision 3, in this repository's history) for receipts, change classification, approval records and the no-comments rule.
