#!/bin/bash

NAMESPACE=jcook3701
# PROJECT=flatpak
# PROJECT=snap
# PROJECT=source
# PROJECT=pkgs
# PROJECT=utils
# PROJECT=docker
# PROJECT=homelab
# PROJECT=lab
# PROJECT=
LICENSE="GPL-3.0-or-later"

BRANCH="${BRANCH:-main}"
OUTPUT_DIR="${OUTPUT_DIR:-./build}"

# Note: Github Docs Cookiecutter Project
# cookiecutter git@github.com:cookscodeinc/github-docs-cookiecutter.git --checkout develop
rm -rf "$NAMESPACE.$PROJECT/"
# A virtual environment that holds cookiecutter, when cookiecutter is not on PATH.
if [[ -n "${PYTHON_ACTIVATE:-}" ]]; then
	# shellcheck disable=SC1090
	source "$PYTHON_ACTIVATE"
fi
# Note: Ansible Galaxy Cookiecutter Project
cookiecutter git@github.com:cookscodeinc/ansible-galaxy-cookiecutter.git \
	--checkout "$BRANCH" \
	--no-input \
	--output-dir "$OUTPUT_DIR" \
	project_name="$PROJECT" \
	description="Ansible Galaxy collection used to install docker packages." \
	license="$LICENSE"



# cd python3_cookiecutter/docs/jekyll/
# bundle install
# bundle exec jekyll serve

# Safely export all simple JSON keys as variables
# eval $(jq -r 'to_entries | map("\(.key)=\"\(.value|tostring)\"") | .[]' test.json)
# echo "$project_name"

# 	   $(jq -r 'to_entries|map("\(.key)=\(.value|tostring)")|.[]' test.json)

#	  "$(cat test.json)"
