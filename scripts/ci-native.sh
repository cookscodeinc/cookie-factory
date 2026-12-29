#!/usr/bin/env bash
# Native CI for the standard workflow of the local Git server (make CI=1 install, make CI=1 test).
#
# install (root, in the shared CI image): the same toolchain as docker/Dockerfile, at the same paths, from the
#   official package archives through the CI package proxy, and a checkout of every enabled template repository
#   from the catalog, read with the Ansible-managed read-only token CI_READ_TOKEN from CI_READ_URL.
# test (unprivileged): the repository linters, then the tests, upstream template tests, generation and the
#   Jekyll builds; the GitHub workflow's lint, test and site-test stages in one run.
set -euo pipefail

workspace="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
templates="${COOKIECUTTER_ROOT:-$(dirname -- "$workspace")/cookie-factory-templates}"
export BUNDLE_GEMFILE=/opt/jekyll/Gemfile BUNDLE_PATH=/opt/gems GEM_HOME=/opt/gems BUNDLE_FROZEN=true
export PATH="/opt/lint/node_modules/.bin:/opt/venv/bin:/opt/gems/bin:${PATH}"

apt_install() {
	sed -i 's#http://deb.debian.org/#https://deb.debian.org/#g' /etc/apt/sources.list.d/debian.sources
	apt-get -o "Acquire::https::Proxy=${https_proxy:-DIRECT}" -o Acquire::http::Proxy=DIRECT update -qq
	apt-get -o "Acquire::https::Proxy=${https_proxy:-DIRECT}" -o Acquire::http::Proxy=DIRECT \
		install --yes --quiet --no-install-recommends "$@"
}

# The shared spelling dictionary is the submodule vendor/cspell-dictionary; the job's own token cannot read that
# repository, so it is fetched here with the same read-only token (develop: the dictionary follows its repository).
fetch_dictionary() {
	: "${CI_READ_TOKEN:?CI_READ_TOKEN is not set (the Ansible-managed read credential)}"
	: "${CI_READ_URL:?CI_READ_URL is not set}"
	local auth owner
	auth="$(printf 'x-access-token:%s' "$CI_READ_TOKEN" | base64 -w0)"
	owner="$(/opt/venv/bin/python -c 'import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))["repository_owner"])' \
		"$workspace/cookiecutters.yml")"
	GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.extraHeader \
		GIT_CONFIG_VALUE_0="Authorization: Basic $auth" \
		git clone --quiet --branch develop "$CI_READ_URL/$owner/cspell-dictionary.git" \
		"$workspace/vendor/cspell-dictionary"
	printf 'dictionary at %s\n' "$(git -C "$workspace/vendor/cspell-dictionary" rev-parse HEAD)"
}

clone_templates() {
	: "${CI_READ_TOKEN:?CI_READ_TOKEN is not set (the Ansible-managed read credential)}"
	: "${CI_READ_URL:?CI_READ_URL is not set}"
	local auth owner
	auth="$(printf 'x-access-token:%s' "$CI_READ_TOKEN" | base64 -w0)"
	owner="$(/opt/venv/bin/python -c 'import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))["repository_owner"])' \
		"$workspace/cookiecutters.yml")"
	mkdir -p "$templates"
	/opt/venv/bin/python -c '
import sys, yaml
for t in yaml.safe_load(open(sys.argv[1]))["templates"]:
    if t["enabled"]:
        print(t["repository"], t["directory"], t["ref"])
' "$workspace/cookiecutters.yml" | while read -r repository directory ref; do
		rm -rf "${templates:?}/$directory"
		GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.extraHeader \
			GIT_CONFIG_VALUE_0="Authorization: Basic $auth" \
			git clone --quiet --branch "$ref" "$CI_READ_URL/$owner/$repository.git" "$templates/$directory"
		git config --system --add safe.directory "$templates/$directory"
		printf 'template %s at %s\n' "$repository" "$(git -C "$templates/$directory" rev-parse HEAD)"
	done
}

install() {
	apt_install shellcheck build-essential libssl-dev
	git config --system --add safe.directory "$workspace"
	python3 -m venv /opt/venv
	/opt/venv/bin/python -m pip install --quiet --requirement "$workspace/docker/requirements-test.txt"
	mkdir -p /opt/lint /opt/jekyll
	cp "$workspace/package.json" "$workspace/package-lock.json" /opt/lint/
	(cd /opt/lint && npm ci --ignore-scripts --no-audit --no-fund)
	cp "$workspace/docker/Gemfile" "$workspace/docker/Gemfile.lock" /opt/jekyll/
	gem install bundler --version 2.5.23 --no-document
	bundle config set --global frozen true
	bundle install --gemfile /opt/jekyll/Gemfile --jobs 4 --retry 3
	clone_templates
	fetch_dictionary
}

run_tests() {
	local output
	output="$(mktemp -d)"
	export HOME="${HOME:-$output/home}" XDG_CACHE_HOME="$output/cache" RUFF_CACHE_DIR="$output/ruff-cache" CI=1
	WORKSPACE_ROOT="$workspace" "$workspace/tests/container/lint.sh"
	WORKSPACE_ROOT="$workspace" COOKIECUTTER_ROOT="$templates" OUTPUT_ROOT="$output/output" \
		TEMPLATE_USE_CHECKED_OUT_REFS=1 BUILD_SITE=1 "$workspace/tests/container/run.sh"
}

case "${1:-}" in
install) install ;;
test) run_tests ;;
*)
	printf 'Usage: %s install|test\n' "$0" >&2
	exit 2
	;;
esac
