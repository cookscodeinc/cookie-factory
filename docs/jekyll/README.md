# Cookie Factory

[![License](https://img.shields.io/github/license/cookscodeinc/cookie-factory)](https://github.com/cookscodeinc/cookie-factory/blob/main/LICENSE.md)
[![Container tests](https://github.com/cookscodeinc/cookie-factory/actions/workflows/container-tests.yml/badge.svg)](https://github.com/cookscodeinc/cookie-factory/actions/workflows/container-tests.yml)
[![Deploy website](https://github.com/cookscodeinc/cookie-factory/actions/workflows/pages.yml/badge.svg)](https://github.com/cookscodeinc/cookie-factory/actions/workflows/pages.yml)

**Author:** Jared W. Cook
**Version:** 0.1.0
**Website:** [https://cookscodeinc.github.io/cookie-factory](https://cookscodeinc.github.io/cookie-factory)

## Overview

Cookie Factory provides repeatable wrapper scripts for generating Cook's Code, Inc.
projects. Its Docker Compose toolchain validates the wrappers against the
default-branch GitHub Docs Cookiecutter without requiring Python, Ruby, Bundler,
Jekyll, Node.js, or linting tools on the host.

## What it provides

- Wrapper scripts for GitHub Pages, Cookiecutter, Python, and Ansible projects
- A pinned VS Code Dev Container and Docker Compose development workflow
- Offline lint, pre-commit, upstream template, and integration test services
- A networked Jekyll stage for validating real remote-theme builds
- Generated Just the Docs documentation with a repeatable update path

## Getting started

- [Requirements](https://cookscodeinc.github.io/cookie-factory/manual/setup-guide/requirements)
- [Installation guide](https://cookscodeinc.github.io/cookie-factory/manual/introduction/installation-guide)
- [Container workflow](https://cookscodeinc.github.io/cookie-factory/manual/tutorials/container-workflow)
- [Template catalog](https://cookscodeinc.github.io/cookie-factory/manual/tutorials/template-catalog)
- [GitHub Docs generation](https://cookscodeinc.github.io/cookie-factory/manual/tutorials/github-docs)
- [Release guide](https://cookscodeinc.github.io/cookie-factory/manual/release/)

## Documentation

The complete Cookie Factory documentation is available on the
[project website](https://cookscodeinc.github.io/cookie-factory).

## Contributing

Read the repository's
[contribution guide](https://github.com/cookscodeinc/cookie-factory/blob/main/.github/CONTRIBUTING.md)
and
[Contributor License Agreement](https://github.com/cookscodeinc/cookie-factory/blob/main/cla/v2/agreement.md)
before opening a pull request.

## License

Copyright (c) 2026, Jared W. Cook

This project is licensed under the **GPL-3.0-or-later License**. See the
[LICENSE](https://github.com/cookscodeinc/cookie-factory/blob/main/LICENSE.md)
file for the full license text.

SPDX-License-Identifier: GPL-3.0-or-later

## Local development

With Docker and the Compose plugin installed, run from the repository root:

```bash
make -C docs/jekyll run
```

Open [http://localhost:4000/cookie-factory/](http://localhost:4000/cookie-factory/).
The preview uses Ruby 3.3 in a container, mounts the site source read-only,
and reloads the browser when files change. No host Ruby is required.
The container uses your local user and group IDs to read private checkouts
without changing file permissions.
The first image build installs the gems; the pinned remote theme requires
network access. Existing Gemfile.lock dependencies are preserved. For a
new site without a lockfile, gems are resolved inside the image.

Press Ctrl+C to stop the server, or use `make -C docs/jekyll stop` to remove its container
and network. Stop one preview before starting another on the same ports.
For native development with Ruby 3.3, use `make -C docs/jekyll ruby-install` and
`make -C docs/jekyll jekyll-serve`.
