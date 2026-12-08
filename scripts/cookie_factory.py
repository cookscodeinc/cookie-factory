#!/usr/bin/env python3
"""List, validate, generate, and test Cookie Factory templates."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import yaml
from cookiecutter.main import cookiecutter

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = PROJECT_ROOT / "cookiecutters.yml"


class CatalogError(RuntimeError):
    """Report an invalid template catalog or selection."""


def validate_repository_owner(document: dict[str, Any]) -> None:
    """Require one safe GitHub owner for every cataloged template source."""
    repository_owner = document.get("repository_owner")
    if not isinstance(repository_owner, str) or Path(repository_owner).name != repository_owner:
        raise CatalogError("cookiecutters.yml must declare one safe repository_owner")


def template_root() -> Path:
    """Return the configured parent directory containing template checkouts."""
    configured = os.environ.get("COOKIECUTTER_ROOT")
    if configured:
        return Path(configured).expanduser().resolve()
    return (Path.home() / "Documents/git_repo/cookscodeinc").resolve()


def load_catalog(path: Path = DEFAULT_CATALOG) -> list[dict[str, Any]]:
    """Load and structurally validate the template catalog."""
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise CatalogError(f"Unable to read template catalog {path}: {error}") from error

    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise CatalogError("cookiecutters.yml must use schema_version: 1")
    validate_repository_owner(document)
    templates = document.get("templates")
    if not isinstance(templates, list) or not templates:
        raise CatalogError("cookiecutters.yml must contain a nonempty templates list")

    required = {"directory", "enabled", "id", "name", "ref", "repository", "upstream_tests"}
    identifiers: set[str] = set()
    directories: set[str] = set()
    for index, template in enumerate(templates, start=1):
        if not isinstance(template, dict):
            raise CatalogError(f"template entry {index} must be a mapping")
        missing = sorted(required - template.keys())
        if missing:
            raise CatalogError(f"template entry {index} is missing: {', '.join(missing)}")

        identifier = template["id"]
        directory = template["directory"]
        if not isinstance(identifier, str) or not identifier:
            raise CatalogError(f"template entry {index} has an invalid id")
        if identifier in identifiers:
            raise CatalogError(f"duplicate template id: {identifier}")
        identifiers.add(identifier)

        if not isinstance(directory, str) or Path(directory).name != directory:
            raise CatalogError(f"template {identifier} has an unsafe directory: {directory!r}")
        if directory in directories:
            raise CatalogError(f"duplicate template directory: {directory}")
        directories.add(directory)

        if not isinstance(template["enabled"], bool) or not isinstance(
            template["upstream_tests"], bool
        ):
            raise CatalogError(f"template {identifier} enable/test flags must be booleans")
        template["repository_owner"] = document["repository_owner"]
        if not template["enabled"] and not template.get("disabled_reason"):
            raise CatalogError(f"disabled template {identifier} requires disabled_reason")
    return templates


def select_template(templates: list[dict[str, Any]], identifier: str) -> dict[str, Any]:
    """Return one catalog entry by stable identifier."""
    for template in templates:
        if template["id"] == identifier:
            return template
    choices = ", ".join(template["id"] for template in templates)
    raise CatalogError(f"unknown template {identifier!r}; choose one of: {choices}")


def resolve_template_path(template: dict[str, Any], root: Path | None = None) -> Path:
    """Resolve one template beneath the configured root without path traversal."""
    resolved_root = root or template_root()
    path = (resolved_root / template["directory"]).resolve()
    if path.parent != resolved_root:
        raise CatalogError(f"template path escapes {resolved_root}: {path}")
    return path


def validate_paths(templates: list[dict[str, Any]], root: Path) -> None:
    """Require every enabled local checkout and its test interface."""
    if not root.is_dir():
        raise CatalogError(f"template root does not exist: {root}")

    for template in templates:
        path = resolve_template_path(template, root)
        if not template["enabled"]:
            continue
        if not (path / "cookiecutter.json").is_file():
            raise CatalogError(f"{template['id']} is missing {path / 'cookiecutter.json'}")
        if template["upstream_tests"] and not (path / "tests").is_dir():
            raise CatalogError(f"{template['id']} is missing its upstream tests directory")


def parse_refs(values: list[str], templates: list[dict[str, Any]]) -> dict[str, str]:
    """Validate explicit per-template ref overrides."""
    refs: dict[str, str] = {}
    for value in values:
        identifier, separator, ref = value.partition("=")
        template = select_template(templates, identifier)
        if not separator or not ref or identifier in refs or not template["enabled"]:
            raise CatalogError(f"invalid or duplicate template ref override: {value!r}")
        refs[identifier] = ref
    return refs


@contextmanager
def template_snapshot(path: Path, ref: str) -> Iterator[Path]:
    """Export a committed ref into disposable storage without modifying the checkout."""
    if not ref or ref.startswith("-") or not re.fullmatch(r"[A-Za-z0-9_./-]+", ref):
        raise CatalogError(f"invalid Git ref: {ref!r}")
    git = ["git", "-c", f"safe.directory={path}", "-C", str(path)]
    # Prefer the fetched remote branch over a potentially stale local branch.
    candidates = [f"refs/remotes/origin/{ref}", ref]
    commit = None
    for candidate in candidates:
        result = subprocess.run(
            [*git, "rev-parse", "--verify", f"{candidate}^{{commit}}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            commit = result.stdout.strip()
            break
    if commit is None:
        raise CatalogError(f"ref {ref!r} is unavailable in {path}; fetch it on the host first")
    with tempfile.TemporaryDirectory(prefix="cookie-factory-") as directory:
        root = Path(directory)
        snapshot = root / "template"
        snapshot.mkdir()
        env = {**os.environ, "GIT_INDEX_FILE": str(root / "index")}
        subprocess.run([*git, "read-tree", commit], env=env, check=True)
        subprocess.run(
            [*git, "checkout-index", "--all", f"--prefix={snapshot}/"],
            env=env,
            check=True,
        )
        yield snapshot


def parse_context(values: list[str]) -> dict[str, Any]:
    """Parse repeatable KEY=VALUE context overrides using YAML scalar types."""
    context: dict[str, Any] = {}
    for value in values:
        key, separator, raw_value = value.partition("=")
        if not separator or not key:
            raise CatalogError(f"context override must use KEY=VALUE syntax: {value!r}")
        context[key] = yaml.safe_load(raw_value)
    return context


def list_templates(templates: list[dict[str, Any]]) -> None:
    """Print the complete catalog, including intentionally disabled entries."""
    print(f"{'ID':<18} {'STATUS':<10} {'REF':<12} DIRECTORY")
    for template in templates:
        status = "enabled" if template["enabled"] else "disabled"
        print(f"{template['id']:<18} {status:<10} {template['ref']:<12} {template['directory']}")
        if not template["enabled"]:
            print(f"  reason: {template['disabled_reason']}")


def catalog_json(templates: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the validated catalog in the schema_version 1 shape, for other tools.

    This is a supported interface: the Cookie Factory AI plugin builds its public
    catalog from it. Add fields freely; renaming or removing one is a breaking change.
    """
    owners = {template["repository_owner"] for template in templates}
    if len(owners) != 1:
        raise CatalogError("the catalog must have exactly one repository_owner")
    return {
        "schema_version": 1,
        "repository_owner": owners.pop(),
        "templates": [
            {key: value for key, value in template.items() if key != "repository_owner"}
            for template in templates
        ],
    }


JINJA_MARKERS = ("{{", "{%", "{#")


def question_type(value: Any) -> str:
    """Name the kind of answer a cookiecutter.json value expects."""
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, list):
        return "choice"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, (int, float)):
        return "number"
    return "string"


def describe_questions(context: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the questions a template asks, in cookiecutter.json order.

    Keys starting with an underscore are private template settings and are not
    questions. A list offers choices and defaults to its first entry. A default
    holding Jinja is computed from other answers when left unset.
    """
    prompts = context.get("__prompts__")
    prompts = prompts if isinstance(prompts, dict) else {}
    questions = []
    for name, value in context.items():
        if name.startswith("_"):
            continue
        kind = question_type(value)
        question: dict[str, Any] = {"name": name, "type": kind}
        if kind == "choice":
            question["choices"] = value
            question["default"] = value[0] if value else None
        else:
            question["default"] = value
        question["computed"] = isinstance(value, str) and any(
            marker in value for marker in JINJA_MARKERS
        )
        prompt = prompts.get(name)
        if isinstance(prompt, str):
            question["prompt"] = prompt
        questions.append(question)
    return questions


def describe_template(template: dict[str, Any], ref: str | None) -> dict[str, Any]:
    """Describe one enabled template's questions at a committed ref, read-only."""
    if not template["enabled"]:
        raise CatalogError(f"template {template['id']} is disabled: {template['disabled_reason']}")
    path = resolve_template_path(template)
    validate_paths([template], template_root())
    selected = selected_ref(template, ref)
    with template_snapshot(path, selected) as snapshot:
        try:
            context = json.loads((snapshot / "cookiecutter.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise CatalogError(f"{template['id']} has an unreadable cookiecutter.json") from error
    if not isinstance(context, dict):
        raise CatalogError(f"{template['id']} cookiecutter.json must be an object")
    return {
        "id": template["id"],
        "name": template["name"],
        "ref": selected,
        "commit": commit_of(path, selected),
        "questions": describe_questions(context),
    }


def commit_of(path: Path, ref: str) -> str:
    """Return the commit ID template_snapshot used for REF."""
    git = ["git", "-c", f"safe.directory={path}", "-C", str(path), "rev-parse", "--verify"]
    for candidate in (f"refs/remotes/origin/{ref}", ref):
        result = subprocess.run(
            [*git, f"{candidate}^{{commit}}"], capture_output=True, text=True, check=False
        )
        if result.returncode == 0:
            return result.stdout.strip()
    raise CatalogError(f"ref {ref!r} is unavailable in {path}; fetch it on the host first")


CHECK_TARGETS = ("install", "lint-check", "test")
CHECK_OUTPUT_LINES = 40
TARGET_NAME = re.compile(r"[a-z][a-z0-9_-]{0,47}")


def check_project(path: Path, targets: list[str], timeout: int) -> dict[str, Any]:
    """Run a generated project's own Make targets in order and report each one.

    Runs `make CI=1 TARGET` in the project, never in a template checkout. A target
    the Makefile does not define is reported as missing; the check passes only
    when every requested target passes.
    """
    project = path.expanduser().resolve()
    if not (project / "Makefile").is_file():
        raise CatalogError(f"no Makefile in {project}")
    root = template_root()
    if project == root or project.is_relative_to(root):
        raise CatalogError("check runs generated projects, not template checkouts")
    for target in targets:
        if not TARGET_NAME.fullmatch(target):
            raise CatalogError(f"invalid make target: {target!r}")
    results = []
    for target in targets:
        try:
            done = subprocess.run(
                ["make", "--no-print-directory", "-C", str(project), "CI=1", target],
                capture_output=True,
                text=True,
                timeout=timeout,
                stdin=subprocess.DEVNULL,
                env={**os.environ, "CI": "1"},
                check=False,
            )
        except subprocess.TimeoutExpired as expired:
            output = expired.stdout or ""
            output = output.decode(errors="replace") if isinstance(output, bytes) else output
            results.append(
                {
                    "target": target,
                    "status": "timed-out",
                    "exit_code": None,
                    "output": output.splitlines()[-CHECK_OUTPUT_LINES:],
                }
            )
            continue
        missing = f"No rule to make target '{target}'" in done.stderr
        status = "passed" if done.returncode == 0 else "missing" if missing else "failed"
        lines = (done.stdout + done.stderr).splitlines()[-CHECK_OUTPUT_LINES:]
        results.append(
            {"target": target, "status": status, "exit_code": done.returncode, "output": lines}
        )
    return {
        "path": str(project),
        "passed": all(result["status"] == "passed" for result in results),
        "checks": results,
    }


def preserve_template_source(
    project: Path, snapshot: Path, template: dict[str, Any], ref: str
) -> None:
    """Replace disposable snapshot paths in saved generator context."""
    remote = f"https://github.com/{template['repository_owner']}/{template['repository']}.git"
    for context_path in project.rglob("cookiecutter_input.json"):
        if context_path.is_symlink() or not context_path.is_file():
            continue
        data = json.loads(context_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("_template") != str(snapshot):
            continue
        data["_template"] = remote
        data["_checkout"] = ref
        if data.get("_repo_dir") == str(snapshot):
            del data["_repo_dir"]
        context_path.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")


def recorded_ref(path: Path, ref: str) -> str:
    """Record a portable commit ID when CI selects a detached HEAD."""
    if ref != "HEAD":
        return ref
    return subprocess.check_output(
        ["git", "-c", f"safe.directory={path}", "-C", str(path), "rev-parse", "HEAD"],
        text=True,
    ).strip()


def generate_project(args: argparse.Namespace, templates: list[dict[str, Any]]) -> None:
    """Generate one project from a selected enabled local template."""
    template = select_template(templates, args.template)
    if not template["enabled"]:
        raise CatalogError(f"template {args.template} is disabled: {template['disabled_reason']}")

    path = resolve_template_path(template)
    validate_paths([template], template_root())
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if args.ci:
        os.environ["CI"] = "1"

    ref = selected_ref(template, args.ref)
    with template_snapshot(path, ref) as snapshot:
        project_path = cookiecutter(
            str(snapshot),
            no_input=True,
            output_dir=str(output_dir),
            extra_context=parse_context(args.context),
            overwrite_if_exists=args.overwrite,
        )
        preserve_template_source(Path(project_path), snapshot, template, recorded_ref(path, ref))
    print(f"Generated {args.template}: {project_path}")


def selected_ref(template: dict[str, Any], override: str | None = None) -> str:
    """Resolve a catalog ref or the exact checkout selected by CI."""
    if override:
        return override
    if os.environ.get("TEMPLATE_USE_CHECKED_OUT_REFS") == "1":
        return "HEAD"
    return template["ref"]


def generate_docs(templates: list[dict[str, Any]], ref: str | None) -> None:
    """Run the configured documentation wrapper against an isolated Git snapshot."""
    template = select_template(templates, "github-docs")
    validate_paths([template], template_root())
    path = resolve_template_path(template)
    selected = selected_ref(template, ref)
    with template_snapshot(path, selected) as snapshot:
        subprocess.run(
            ["bash", str(PROJECT_ROOT / "github-docs-cookie.sh")],
            check=True,
            env={**os.environ, "COOKIE_REPO": str(snapshot), "BRANCH": "", "PYTHON_ACTIVATE": ""},
        )
        project = Path(os.environ.get("OUTPUT_DIR") or "./build") / (
            os.environ.get("PROJECT_SLUG") or "cookie-factory"
        )
        source_ref = recorded_ref(path, selected)
        preserve_template_source(project, snapshot, template, source_ref)
        if install_dir := os.environ.get("INSTALL_DIR"):
            preserve_template_source(Path(install_dir), snapshot, template, source_ref)


def run_upstream_tests(templates: list[dict[str, Any]], root: Path, refs: dict[str, str]) -> None:
    """Run each enabled template's own bake suite in the current container."""
    validate_paths(templates, root)
    tested = 0
    for template in templates:
        if not template["enabled"]:
            print(f"==> Skipping disabled template: {template['id']}")
            continue
        if not template["upstream_tests"]:
            raise CatalogError(f"enabled template {template['id']} has no verification interface")

        path = resolve_template_path(template, root)
        print(f"==> Upstream template tests: {template['id']}", flush=True)
        ref = selected_ref(template, refs.get(template["id"]))
        with template_snapshot(path, ref) as snapshot:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "--quiet",
                    "-p",
                    "no:cacheprovider",
                    "--template",
                    str(snapshot),
                    str(snapshot / "tests"),
                ],
                cwd=snapshot,
                check=True,
                env={**os.environ, "CI": "1"},
            )
        tested += 1
    print(f"Validated {tested} enabled Cookiecutter templates.")


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list", help="List enabled and disabled templates.")
    list_parser.add_argument(
        "--json", action="store_true", help="Print the catalog as JSON (a supported interface)."
    )

    validate_parser = subparsers.add_parser("validate", help="Validate catalog structure.")
    validate_parser.add_argument("--require-paths", action="store_true")

    path_parser = subparsers.add_parser("path", help="Print one local template path.")
    path_parser.add_argument("template")

    describe_parser = subparsers.add_parser(
        "describe", help="Print one template's questions and defaults."
    )
    describe_parser.add_argument("template")
    describe_parser.add_argument("--ref", help="Describe a fetched local Git ref instead.")
    describe_parser.add_argument(
        "--json", action="store_true", help="Print JSON (a supported interface)."
    )

    generate_parser = subparsers.add_parser("generate", help="Generate from one template.")
    generate_parser.add_argument("template")
    generate_parser.add_argument("--output-dir", default=str(PROJECT_ROOT / "build/generated"))
    generate_parser.add_argument("--set", dest="context", action="append", default=[])
    generate_parser.add_argument(
        "--ref", help="Override the catalog ref with a fetched local Git ref."
    )
    generate_parser.add_argument("--overwrite", action="store_true")
    generate_parser.add_argument("--ci", action="store_true", help="Skip post-generation setup.")

    check_parser = subparsers.add_parser(
        "check", help="Run a generated project's own checks and report each one."
    )
    check_parser.add_argument("path", type=Path)
    check_parser.add_argument(
        "--target",
        dest="targets",
        action="append",
        metavar="TARGET",
        help=f"Make target to run (repeatable; default: {' '.join(CHECK_TARGETS)}).",
    )
    check_parser.add_argument(
        "--timeout", type=int, default=900, help="Seconds allowed for each target."
    )
    check_parser.add_argument(
        "--json", action="store_true", help="Print JSON (a supported interface)."
    )

    docs_parser = subparsers.add_parser(
        "generate-docs", help="Generate Cookie Factory documentation."
    )
    docs_parser.add_argument("--ref", help="Override the GitHub Docs catalog ref.")

    test_parser = subparsers.add_parser("test-all", help="Run every enabled upstream bake suite.")
    test_parser.add_argument(
        "--ref",
        action="append",
        default=[],
        metavar="ID=REF",
        help="Override an individual template ref (repeatable).",
    )
    return parser


def show(args: argparse.Namespace, templates: list[dict[str, Any]]) -> None:
    """Print the catalog (list) or one template's questions (describe)."""
    if args.command == "list":
        if args.json:
            print(json.dumps(catalog_json(templates), indent=2))
        else:
            list_templates(templates)
        return
    description = describe_template(select_template(templates, args.template), args.ref)
    if args.json:
        print(json.dumps(description, indent=2))
        return
    print(f"{description['id']} at {description['ref']} ({description['commit']})")
    for question in description["questions"]:
        print(f"  {question['name']}: {json.dumps(question['default'])}")


def print_check(report: dict[str, Any], *, as_json: bool) -> None:
    """Print a check report as JSON or one line per target."""
    if as_json:
        print(json.dumps(report, indent=2))
        return
    for result in report["checks"]:
        print(f"{result['status']:<10} make {result['target']}")
    print("All checks passed." if report["passed"] else "Some checks did not pass.")


def main() -> None:
    """Run the selected catalog operation with concise errors."""
    parser = build_parser()
    args = parser.parse_args()
    try:
        templates = load_catalog(args.catalog)
        if args.command in {"list", "describe"}:
            show(args, templates)
        elif args.command == "validate":
            if args.require_paths:
                validate_paths(templates, template_root())
            print(f"Template catalog is valid: {len(templates)} entries")
        elif args.command == "path":
            template = select_template(templates, args.template)
            print(resolve_template_path(template))
        elif args.command == "check":
            report = check_project(args.path, args.targets or list(CHECK_TARGETS), args.timeout)
            print_check(report, as_json=args.json)
            if not report["passed"]:
                sys.exit(1)
        elif args.command == "generate":
            generate_project(args, templates)
        elif args.command == "generate-docs":
            generate_docs(templates, args.ref)
        elif args.command == "test-all":
            run_upstream_tests(templates, template_root(), parse_refs(args.ref, templates))
    except (CatalogError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Cookie Factory error: {error}\n")


if __name__ == "__main__":
    main()
