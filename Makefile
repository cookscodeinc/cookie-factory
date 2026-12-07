SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help

RELEASE_COMMIT ?= HEAD
RELEASE_NOTES_FILE ?= build/release-notes.md
RELEASE_TAG ?= v$(shell tr -d '[:space:]' < VERSION)
ALLOW_PRERELEASE ?= false

.PHONY: build config dev docs-generate down format generate help install lint pre-commit release release-check release-dry-run release-notes site-test templates-list templates-validate test verify

config: ## Validate the resolved Compose model.
	docker compose config --quiet

build: config ## Build the pinned development and test toolchain.
	docker compose build

dev: config ## Start the VS Code development service.
	docker compose up --detach dev

docs-generate: config ## Regenerate docs/jekyll from the mounted GitHub Docs template.
	docker compose run --rm \
		--env CI=1 \
		--env GEMFILE_LOCK_SOURCE=/workspace/docker/Gemfile.lock \
		--env INSTALL_DIR=/workspace/docs/jekyll \
		--env OUTPUT_DIR=/workspace/build \
		dev /workspace/cookie-factory.sh generate-docs $(if $(REF),--ref "$(REF)")

templates-list: config ## List every enabled and disabled Cookiecutter template.
	docker compose run --rm dev /workspace/cookie-factory.sh list

templates-validate: config ## Validate the catalog and all enabled local checkouts.
	docker compose run --rm dev /workspace/cookie-factory.sh validate --require-paths

generate: config ## Generate TEMPLATE into build/generated with catalog defaults.
	@test -n "$(TEMPLATE)" || { printf '%s\n' 'Usage: make generate TEMPLATE=<id>'; exit 2; }
	docker compose run --rm dev \
		/workspace/cookie-factory.sh generate "$(TEMPLATE)" --output-dir /workspace/build/generated $(if $(REF),--ref "$(REF)")

down: ## Stop the development stack without deleting its home volume.
	docker compose down

format: config ## Apply supported automatic formatting in the dev service.
	docker compose run --rm dev bash -lc 'ruff check --fix scripts tests && ruff format scripts tests && npm run format'

lint: config ## Run every repository linter without runtime network access.
	docker compose run --rm lint

pre-commit: config ## Run every pre-commit hook against the repository offline.
	docker compose run --rm hooks

release-check: config ## Validate the local release candidate without publishing.
	docker compose run --rm \
		--env ALLOW_PRERELEASE="$(ALLOW_PRERELEASE)" \
		--env CHECK_REMOTE_RELEASE=auto \
		--env RELEASE_COMMIT="$(RELEASE_COMMIT)" \
		--env RELEASE_TAG="$(RELEASE_TAG)" \
		--env REQUIRE_MAIN_BRANCH=true \
		dev /workspace/scripts/release.sh check

release-notes: config ## Generate scoped git-cliff notes for the candidate.
	docker compose run --rm \
		--env ALLOW_PRERELEASE="$(ALLOW_PRERELEASE)" \
		--env CHECK_REMOTE_RELEASE=auto \
		--env RELEASE_COMMIT="$(RELEASE_COMMIT)" \
		--env RELEASE_NOTES_FILE="$(RELEASE_NOTES_FILE)" \
		--env RELEASE_TAG="$(RELEASE_TAG)" \
		--env REQUIRE_MAIN_BRANCH=true \
		dev /workspace/scripts/release.sh notes

release-dry-run: config ## Preview release validation and notes without publishing.
	docker compose run --rm \
		--env ALLOW_PRERELEASE="$(ALLOW_PRERELEASE)" \
		--env CHECK_REMOTE_RELEASE=auto \
		--env RELEASE_COMMIT="$(RELEASE_COMMIT)" \
		--env RELEASE_NOTES_FILE="$(RELEASE_NOTES_FILE)" \
		--env RELEASE_TAG="$(RELEASE_TAG)" \
		--env REQUIRE_MAIN_BRANCH=true \
		dev /workspace/scripts/release.sh dry-run

release: release-dry-run ## Validate and print the manual tag-push instructions.
	@printf '%s\n' 'Release publishing is performed only by the verified GitHub tag workflow.'

ifeq ($(CI),1)
# Standard workflow of the local Git server: make CI=1 install (root), then make CI=1 test (unprivileged), natively in the
# shared CI image; see scripts/ci-native.sh.
install:
	scripts/ci-native.sh install

test:
	scripts/ci-native.sh test
else
install: build ## Build the pinned development and test toolchain (CI=1: native install, see scripts/ci-native.sh).

test: config ## Run upstream tests and generation checks offline (CI=1: every stage natively).
	docker compose run --rm test
endif

site-test: config ## Run generation checks plus a networked Jekyll build.
	docker compose run --rm site-test

verify: build lint test site-test ## Build and run the complete CI-equivalent stages.

help: ## Show available targets.
	@awk 'BEGIN {FS = ":.*## "; printf "Usage: make <target>\n\nTargets:\n"} /^[a-zA-Z_-]+:.*## / {printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
