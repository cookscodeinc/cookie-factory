#!/bin/bash

# Note: Github Docs Cookiecutter Project
# cookiecutter git@github.com:cookscodeinc/github-docs-cookiecutter.git --checkout develop


# Note: Python3 Cookiecutter Project
LICENSE="GPL-3.0-or-later"

cookiecutter git@github.com:cookscodeinc/python3-cookiecutter.git \
	--checkout "${BRANCH:-main}" \
	--no-input \
	project_name="testing" \
	description="Cookiecutter utilities for jcook3701's cookiecutter templates." \
	license="$LICENSE"


# cd python3_cookiecutter/docs/jekyll/
# bundle install
# bundle exec jekyll serve

# Safely export all simple JSON keys as variables
# eval $(jq -r 'to_entries | map("\(.key)=\"\(.value|tostring)\"") | .[]' test.json)
# echo "$project_name"

# 	   $(jq -r 'to_entries|map("\(.key)=\(.value|tostring)")|.[]' test.json)

#	  "$(cat test.json)"
