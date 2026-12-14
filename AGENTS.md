# AGENTS.md

## Code taste

Before you finish, ask:

- What can I delete until nothing cannot be deleted?
- Would a newcomer read this without help?
- Did I solve the real problem?
- Did I followed YAGNI (You ain't gonna need it)?
- Does it match its neighbours?

Trust your discomfort. If something feels ugly, find out why and fix it. Check what means not ugly:

* **Is simple.** Remove parts until nothing more can go. As few concepts and branches as possible.
* **Solves the right problem.** Check the problem first. A neat answer to the wrong question is waste.
* **Looks easy.** Hard work hides behind a clear result. Keep refining until it 
* **Is timeless.** Prefer designs that will still make sense in ten years over fashion.
* **Uses symmetry.** Make similar things look and behave alike. Break the pattern only for a reason.
* **Fits its parts to the whole.** Follow how the system already works. Do not fight it.
* **Is suggestive.** A good core makes the next feature obvious. Prefer general tools over special cases.
* **Is strong, not fussy.** Skip needless ornament, config, comment and abstration.
* **Is redesigned.** Expect the first draft/implementation to be wrong. Rewrite it when you see better.
* **Can borrow.** Copy good designs, then adopt. Imitation teaches taste.
* **May be odd.** A bold or unusual choice is fine when it is simpler or truer.
* **Keep stable, strong, and speedy.** API stability, rock solid testing and verification, and high performance are features.
* **Polishing.** Good code does not yield once at a time. They come after iterations until no extra can be simplified or trimmed.

These preferences do not authorize sending messages, publishing, or pushing
changes. Routine local implementation, testing, and documentation are authorized
by the task and do not require repeated confirmation.


## Workflow

* The spec in `spec/` is the source of truth. Change behaviour there first,
  then in the cache entry, never the other way round.
* `cache/ju0/` is a cache entry: a materialization of `spec/ju0/`, kept out
  of this repository. After a spec change, materialize the spec again as
  `docs/ju0.md` describes, and `make publish` the entry before pushing the
  spec, or CI misses the cache.
* `spec/ju/` is the compiler. A program it compiles must do what ju0 does on
  the same file; `make ju` runs the compiled conformance cases to check it.
* A conformance case in `tests/conformance/` states what the spec requires.
  Derive each expected output from the spec, never from the entry's output.
* `make check` must pass before push or release unless the user accepts.
* Commit as often as you can when you make progress. Commit subjects become
  CHANGELOG.md lines, so write each as a line a user would read.

## Release

1. Bump the version in `cache/ju0/Cargo.toml`, and add a CHANGELOG.md
   section for it.
2. `make release` runs `make check` and writes the entry's source to `dist/`.
3. Publishing the release on GitHub needs the user's approval. Attach the
   source; `.github/workflows/release.yml` then builds, checks and attaches
   a binary for each platform.
