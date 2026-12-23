.PHONY: help check-versions image test-image image-ai test-image-ai test-local test-all test-clean teaser teaser-site-image package-lock _copy-skills \
	bench-image vision-corpus vision-corpus-check vision-smoke vision-bench vision-gate-freeze vision-gate

# Single source of the Playwright version and base digest (spec 024).
include src/container/versions.env
CEP_VERSION := $(shell cat VERSION)
VCS_REF := $(shell git rev-parse HEAD)$(if $(shell git status --porcelain),-dirty)
BUILD_DATE := $(shell date -u +%Y-%m-%dT%H:%M:%SZ)
OPENCODE_VERSION ?= 2.5.1
# The skills shipped in the ai image; .gitignore tracks the same list.
PROJECT_SKILLS := cep-test-authoring check-cep-vision sakuli-migration

BUILD_ARGS = \
	--build-arg PLAYWRIGHT_VERSION=$(PLAYWRIGHT_VERSION) \
	--build-arg PLAYWRIGHT_BASE_DIGEST=$(PLAYWRIGHT_BASE_DIGEST) \
	--build-arg CEP_VERSION=$(CEP_VERSION) \
	--build-arg VCS_REF=$(VCS_REF) \
	--build-arg BUILD_DATE=$(BUILD_DATE)

help:
	@echo "Available targets:"
	@echo "  image                             Build lean production image (no AI tools) (localhost/check_cep:latest, :$(CEP_VERSION), :v$(PLAYWRIGHT_VERSION))"
	@echo "  test-image                        Build lean test image (no AI tools)"
	@echo "  image-ai                          Build AI-enhanced production image (opencode, playwright-cli, skills) (localhost/check_cep:ai-latest + :ai-$(CEP_VERSION) + :ai-v$(PLAYWRIGHT_VERSION))"
	@echo "  test-image-ai                     Build AI-enhanced test image (check_cep:test-ai)"
	@echo "  check-versions                    Check VERSION/CEP_VERSION and the Playwright pins agree (runs before every image build)"
	@echo "  test-local                        Run tests without external services (fast)"
	@echo "  test-all                          Run full suite (requires podman-compose stack)"
	@echo "  test-clean                        Tear down the podman-compose stack"
	@echo "  teaser-site-image                 Build the disposable demo monitoring site image (one-time)"
	@echo "  teaser                            Generate docs/teaser.gif from a disposable demo monitoring site"
	@echo "  package-lock                      Regenerate src/container/package-lock.json from package.json"
	@echo ""
	@echo "Vision engine benchmark (spec 032, tests/vision-bench/README.md):"
	@echo "  bench-image ENGINE=<id> [TAG=<t>] Build check_cep:bench-<id> from check_cep:test with that engine"
	@echo "  vision-corpus                     Render the corpus (offline), write hashes; frozen: verify hashes only"
	@echo "  vision-corpus-check               Validate the corpus manifest (hashes, lanes, coverage, held-out)"
	@echo "  vision-smoke ENGINE=<id>          Offline smoke check of check_cep:bench-<id> (writes maintainer/benchmarks/vision/reports/<id>/smoke.json)"
	@echo "  vision-bench ENGINE=<id> [BASELINE=<id>] [SKIP_FEATURE_CASES=1] [IMAGE=<t>] [BASELINE_IMAGE=<t>]"
	@echo "                                    Measure an engine (paired with BASELINE); exit 0 complete, 2 inconclusive, 3 error"
	@echo "  vision-gate-freeze REPORT=<p> [V1_MANIFEST=<p>]  Freeze gate.json on a baseline report (hard lane, hashes)"
	@echo "  vision-gate                       Evaluate every candidate report; write gate/decision.md + decision.json"
	@echo ""
	@echo "Release $(CEP_VERSION), Playwright $(PLAYWRIGHT_VERSION) (src/container/versions.env; upgrade procedure in docs/releasing.md)"
	@echo "Override opencode CLI version: make image-ai OPENCODE_VERSION=2.5.1"

check-versions:
	python3 scripts/check-versions.py

image: check-versions
	podman build \
		$(BUILD_ARGS) \
		--target base \
		-t localhost/check_cep:v$(PLAYWRIGHT_VERSION) \
		-t localhost/check_cep:$(CEP_VERSION) \
		-t localhost/check_cep:latest \
		src/container/

test-image: check-versions
	podman build \
		$(BUILD_ARGS) \
		--target base \
		-t check_cep:test \
		src/container/

image-ai: check-versions
	$(MAKE) --no-print-directory _copy-skills
	podman build \
		$(BUILD_ARGS) \
		--build-arg OPENCODE_VERSION=$(OPENCODE_VERSION) \
		-t localhost/check_cep:ai-v$(PLAYWRIGHT_VERSION) \
		-t localhost/check_cep:ai-$(CEP_VERSION) \
		-t localhost/check_cep:ai-latest \
		src/container/; \
	ret=$$?; rm -rf src/container/.agents-skills; exit $$ret

test-image-ai: check-versions
	$(MAKE) --no-print-directory _copy-skills
	podman build \
		$(BUILD_ARGS) \
		--build-arg OPENCODE_VERSION=$(OPENCODE_VERSION) \
		-t check_cep:test-ai \
		src/container/; \
	ret=$$?; rm -rf src/container/.agents-skills; exit $$ret

# Called from each AI recipe, not as a prerequisite: make would run it once per
# invocation, and the first AI build removes the copy the second one needs.
_copy-skills:
	rm -rf src/container/.agents-skills
	mkdir -p src/container/.agents-skills
	for s in $(PROJECT_SKILLS); do \
		cp -rL .agents/skills/$$s src/container/.agents-skills/ || exit 1; \
	done

test-local: test-image
	SKIP_INTEGRATION=1 pytest tests/integration/ -v

test-all: test-image
	pytest tests/integration/ -v

test-clean:
	podman-compose -f tests/compose/docker-compose.yml down

teaser-site-image:
	podman build -t localhost/check_cep-teaser-site:latest -f scripts/teaser/site/Containerfile scripts/teaser/site/

teaser: test-image teaser-site-image
	bash scripts/generate-teaser.sh

package-lock:
	npm install --package-lock-only --prefix src/container

# ---------------------------------------------------------------------------
# Vision engine benchmark (spec 032). Developer tooling, not plugin interface.
# Every Node script runs inside the check_cep image; nothing runs on the host
# but podman, make and bash.
# ---------------------------------------------------------------------------
VISION_BENCH := tests/vision-bench
BENCH_ENGINES := baseline s1-4.12 s1-5.0 s2-4.13 s2-5.0

bench-image:
	@case " $(BENCH_ENGINES) " in *" $(ENGINE) "*) ;; *) \
		echo "usage: make bench-image ENGINE=<id> [TAG=<tag>]; ENGINE one of: $(BENCH_ENGINES)"; exit 1;; esac
	podman build --build-arg ENGINE=$(ENGINE) \
		-t $(or $(TAG),check_cep:bench-$(ENGINE)) \
		-f $(VISION_BENCH)/Containerfile $(VISION_BENCH)/

# Node scripts in the test image, offline. The repository is mounted under
# /home/pwuser so ESM imports resolve the image's node_modules.
BENCH_RUN = podman run --rm --network=none --security-opt label=disable -v "$(CURDIR):/home/pwuser/repo:ro" --entrypoint node check_cep:test
BENCH_RUN_RW = podman run --rm --network=none --userns=keep-id:uid=1001,gid=1001 --security-opt label=disable \
	-v "$(CURDIR):/home/pwuser/repo" --entrypoint node check_cep:test
BENCH_IN_IMAGE = /home/pwuser/repo/$(VISION_BENCH)

vision-corpus:
	$(BENCH_RUN_RW) $(BENCH_IN_IMAGE)/generate/generate.mjs
	$(BENCH_RUN) $(BENCH_IN_IMAGE)/generate/validate.mjs

vision-corpus-check:
	$(BENCH_RUN) $(BENCH_IN_IMAGE)/generate/validate.mjs

vision-smoke:
	@case " $(BENCH_ENGINES) " in *" $(ENGINE) "*) ;; *) \
		echo "usage: make vision-smoke ENGINE=<id>; ENGINE one of: $(BENCH_ENGINES)"; exit 1;; esac
	podman run --rm --network=none --userns=keep-id:uid=1001,gid=1001 --security-opt label=disable \
		-v "$(CURDIR):/home/pwuser/repo" --entrypoint node check_cep:bench-$(ENGINE) \
		$(BENCH_IN_IMAGE)/generate/smoke.mjs $(ENGINE)

vision-bench:
	@test -n "$(ENGINE)" || { echo "usage: make vision-bench ENGINE=<id> [BASELINE=<id>] [SKIP_FEATURE_CASES=1] [IMAGE=<tag>] [BASELINE_IMAGE=<tag>]"; exit 3; }
	ENGINE=$(ENGINE) BASELINE=$(BASELINE) SKIP_FEATURE_CASES=$(SKIP_FEATURE_CASES) IMAGE=$(IMAGE) \
		BASELINE_IMAGE=$(BASELINE_IMAGE) RESOURCE_RUN_ID=$(RESOURCE_RUN_ID) bash $(VISION_BENCH)/run-bench.sh

vision-gate-freeze:
	@test -n "$(REPORT)" || { echo "usage: make vision-gate-freeze REPORT=reports/baseline/<run id>/report.json [V1_MANIFEST=<path>]"; exit 1; }
	$(BENCH_RUN_RW) $(BENCH_IN_IMAGE)/gate/freeze.mjs --report $(REPORT) $(if $(V1_MANIFEST),--v1-manifest $(V1_MANIFEST))

vision-gate:
	$(BENCH_RUN_RW) $(BENCH_IN_IMAGE)/gate/evaluate.mjs
