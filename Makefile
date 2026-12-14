SPEC = spec/ju0
# the standard library: modules every spec may use, ju0's and ju's included
STD = std
LIB = $(STD)/text.ju $(STD)/seq.ju
PYTHON ?= python3
CACHE = cache/ju0
# a Rust target triple, to build for one; the default is the host
TARGET ?=
JU0 = $(CACHE)/target/$(if $(TARGET),$(TARGET)/)release/ju0
# the cache key: what the entry in $(CACHE) must have been materialized from
KEY = $(shell $(PYTHON) -c "import glob, hashlib; print(hashlib.sha256(b''.join(open(f, 'rb').read() for f in sorted(glob.glob('$(SPEC)/*.ju') + glob.glob('$(STD)/*.ju')))).hexdigest()[:16])")
VERSION = $(shell sed -n 's/^version = "\(.*\)"/\1/p' $(CACHE)/Cargo.toml)
# the remote cache: a release whose assets are entries, named by key
STORE = cache
ENTRY = ju0-$(KEY).tar.gz

.PHONY: check key current build conformance self differential ju mutants release fetch publish

check: conformance self differential ju
	$(MAKE) -C $(CACHE) check

key:
	@echo $(KEY)

# a missing or stale entry is a cache miss: materialize the spec again
current:
	@test -f $(CACHE)/receipt || { echo "cache miss: no entry in $(CACHE); run make fetch, or materialize $(SPEC)"; exit 1; }
	@grep -qx "spec $(KEY)" $(CACHE)/receipt || { echo "cache miss: $(SPEC) changed since $(CACHE) was materialized (key $(KEY))"; exit 1; }

build: current
	cargo build --release --locked --quiet $(if $(TARGET),--target $(TARGET)) --manifest-path $(CACHE)/Cargo.toml

# the exact outputs the spec requires, against the entry's binary
conformance: build
	$(PYTHON) scripts/conformance.py $(JU0) tests/conformance

# the compiler: each of its modules' examples, each module checked with those it uses, then each
# case it compiles, run as the target runs it: natively on arm64 macOS and on Linux, and as
# WebAssembly wherever node is
JU_MODULES = build elf image arm64 x86 machine wasm ir compile
JU = $(JU_MODULES:%=spec/ju/%.ju) $(SPEC)/lexer.ju $(SPEC)/syntax.ju $(SPEC)/eval.ju $(SPEC)/explore.ju $(SPEC)/cli.ju $(LIB)
ju: build
	for i in $$(seq $(words $(JU_MODULES))); do $(JU0) check $$(echo $(JU) | cut -d' ' -f$$i-) || exit 1; done
ifeq ($(shell uname -sm),Darwin arm64)
	$(PYTHON) scripts/ju_conformance.py $(abspath $(JU0)) tests/conformance aarch64-apple-darwin
else
	@echo "ju conformance on aarch64-apple-darwin: skipped on this host"
endif
ifeq ($(shell uname -sm),Linux x86_64)
	$(PYTHON) scripts/ju_conformance.py $(abspath $(JU0)) tests/conformance x86_64-unknown-linux-gnu
else ifeq ($(shell uname -sm),Linux aarch64)
	$(PYTHON) scripts/ju_conformance.py $(abspath $(JU0)) tests/conformance aarch64-unknown-linux-gnu
else
	@echo "ju conformance on Linux: skipped on this host"
endif
ifneq ($(shell node --version 2>/dev/null),)
	$(PYTHON) scripts/ju_conformance.py $(abspath $(JU0)) tests/conformance wasm32-wasi
else
	@echo "ju conformance on wasm32-wasi: skipped, no node"
endif

CASES ?= 300
# in hex; the default is the key, so the same spec always gets the same verdict
SEED ?= $(KEY)

differential: build
	$(PYTHON) scripts/differential.py $(JU0) $(CASES) $(SEED)

MUTANTS ?= 40

# plants bugs in a copy of the entry; each one the checks above miss is a gap in the spec's checks
mutants: build
	$(PYTHON) scripts/mutants.py $(CACHE) $(MUTANTS) $(SEED)

# the spec's own examples, run by the entry
self: build
	$(JU0) check $(STD)/text.ju
	$(JU0) explore $(STD)/text.ju
	$(JU0) check $(STD)/seq.ju
	$(JU0) explore $(STD)/seq.ju
	$(JU0) check $(SPEC)/lexer.ju $(LIB)
	$(JU0) explore $(SPEC)/lexer.ju $(LIB)
	$(JU0) check $(SPEC)/syntax.ju $(SPEC)/lexer.ju $(LIB)
	$(JU0) explore $(SPEC)/syntax.ju $(SPEC)/lexer.ju $(LIB)
	$(JU0) check $(SPEC)/eval.ju $(SPEC)/lexer.ju $(SPEC)/syntax.ju $(LIB)
	$(JU0) explore $(SPEC)/eval.ju $(SPEC)/lexer.ju $(SPEC)/syntax.ju $(LIB)
	$(JU0) check $(SPEC)/explore.ju $(SPEC)/lexer.ju $(SPEC)/syntax.ju $(SPEC)/eval.ju $(LIB)
	$(JU0) explore $(SPEC)/explore.ju $(SPEC)/lexer.ju $(SPEC)/syntax.ju $(SPEC)/eval.ju $(LIB)
	$(JU0) check $(SPEC)/cli.ju $(SPEC)/lexer.ju $(SPEC)/syntax.ju $(SPEC)/eval.ju $(SPEC)/explore.ju $(LIB)
	$(JU0) explore $(SPEC)/cli.ju $(SPEC)/lexer.ju $(SPEC)/syntax.ju $(SPEC)/eval.ju $(SPEC)/explore.ju $(LIB)

# the entry's source, to attach to a GitHub release; publishing it builds the binaries
release: check
	mkdir -p dist
	tar -czf dist/ju0-$(VERSION)-src.tar.gz -C cache --exclude target --exclude .git ju0

# the entry for the spec as it is now, from the remote cache
fetch:
	@test ! -e $(CACHE) || { echo "$(CACHE) exists; remove it to fetch"; exit 1; }
	mkdir -p dist cache
	gh release download $(STORE) --pattern $(ENTRY) --dir dist --clobber || { echo "cache miss: no entry for key $(KEY); materialize $(SPEC)"; exit 1; }
	tar -xzf dist/$(ENTRY) -C cache

# a checked entry, into the remote cache under its key
publish: check
	mkdir -p dist
	tar -czf dist/$(ENTRY) -C cache --exclude target --exclude .git ju0
	gh release view $(STORE) > /dev/null 2>&1 || gh release create $(STORE) --prerelease --latest=false --title "Cache entries" --notes "Checked ju0 cache entries, named by the key of the spec each was materialized from. See docs/ju0.md."
	gh release upload $(STORE) dist/$(ENTRY) --clobber
