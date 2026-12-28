#!/usr/bin/env bash

set -euo pipefail

PROJECT_NAME="${PROJECT_NAME:?Set PROJECT_NAME to the name of the new project}"
SLUG_NAME="${SLUG_NAME:-$PROJECT_NAME}"
TEMPLATE="cookiecutter-cookiecutter"
LICENSE="GPL-3.0-or-later"
BRANCH="${BRANCH:-main}"
DESCRIPTION="Cookiecutter utilities for streamlining development and utilization of Cookiecutter templates."

# A virtual environment that holds cookiecutter, when cookiecutter is not on PATH.
if [[ -n "${PYTHON_ACTIVATE:-}" ]]; then
	# shellcheck disable=SC1090
	source "$PYTHON_ACTIVATE"
fi

if [[ -z "$SLUG_NAME" || "$SLUG_NAME" == "." || "$SLUG_NAME" == ".." || "$SLUG_NAME" == */* ]]; then
	printf 'Refusing to remove an unsafe project path: %q\n' "$SLUG_NAME" >&2
	exit 1
fi

rm -rf -- "$SLUG_NAME"
cookiecutter "git@github.com:cookscodeinc/${TEMPLATE}.git" \
	--checkout "$BRANCH" \
	--no-input \
	project_name="$PROJECT_NAME" \
	description="$DESCRIPTION" \
	license="$LICENSE"
