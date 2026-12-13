SPEC = spec/ju0
CACHE = cache/ju0
JU0 = $(CACHE)/target/release/ju0
# the cache key: what the entry in $(CACHE) must have been materialized from
KEY = $(shell cat $(SPEC)/*.ju | shasum -a 256 | cut -c1-16)
VERSION = $(shell sed -n 's/^version = "\(.*\)"/\1/p' $(CACHE)/Cargo.toml)
TARGET = $(shell rustc -vV | sed -n 's/^host: //p')

.PHONY: check key current build conformance release fetch

check: conformance
	$(MAKE) -C $(CACHE) check

key:
	@echo $(KEY)

# a missing or stale entry is a cache miss: materialize the spec again
current:
	@test -f $(CACHE)/receipt || { echo "cache miss: no entry in $(CACHE); run make fetch, or materialize $(SPEC)"; exit 1; }
	@grep -qx "spec $(KEY)" $(CACHE)/receipt || { echo "cache miss: $(SPEC) changed since $(CACHE) was materialized (key $(KEY))"; exit 1; }

build: current
	cargo build --release --quiet --manifest-path $(CACHE)/Cargo.toml

# the exact outputs the spec requires, against the entry's binary
conformance: build
	python3 scripts/conformance.py $(JU0) tests/conformance

# the entry's source and this platform's binary, to attach to a GitHub release
release: check
	mkdir -p dist
	tar -czf dist/ju0-$(VERSION)-src.tar.gz -C cache --exclude target --exclude .git ju0
	tar -czf dist/ju0-$(VERSION)-$(TARGET).tar.gz -C $(CACHE)/target/release ju0

# the latest release's entry, when there is none here
fetch:
	@test ! -e $(CACHE) || { echo "$(CACHE) exists; remove it to fetch"; exit 1; }
	mkdir -p dist cache
	gh release download --pattern 'ju0-*-src.tar.gz' --dir dist --clobber
	tar -xzf dist/ju0-*-src.tar.gz -C cache
