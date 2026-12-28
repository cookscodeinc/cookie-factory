#!/bin/bash

PROJECT="${PROJECT:?Set PROJECT to the name of the new template}"

LICENSE="GPL-3.0-or-later"

BRANCH="${BRANCH:-main}"

# Note: Github Docs Cookiecutter Project
# cookiecutter git@github.com:cookscodeinc/github-docs-cookiecutter.git --checkout develop
rm -rf "$PROJECT"
# A virtual environment that holds cookiecutter, when cookiecutter is not on PATH.
if [[ -n "${PYTHON_ACTIVATE:-}" ]]; then
	# shellcheck disable=SC1090
	source "$PYTHON_ACTIVATE"
fi
# Note: Ansible Galaxy Cookiecutter Project
cookiecutter git@github.com:cookscodeinc/cookiecutter-cookiecutter.git \
	--checkout "$BRANCH" \
	--no-input \
	project_name="$PROJECT" \
	description="${DESCRIPTION:-Cookiecutter template project.}" \
	license="$LICENSE"

