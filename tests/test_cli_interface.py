"""Keep the command-line interface that other tools call stable."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CATALOG_SCRIPT = PROJECT_ROOT / "scripts/cookie_factory.py"
REFUSED = 1
USAGE_ERROR = 2


def run(*args: str) -> subprocess.CompletedProcess[str]:
    """Run the Cookie Factory command directly, as the plugin's worker does."""
    return subprocess.run(
        [sys.executable, str(CATALOG_SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_list_json_is_the_catalog() -> None:
    """`list --json` prints the checked-in catalog, field for field."""
    result = run("list", "--json")
    assert result.returncode == 0, result.stderr
    exported = json.loads(result.stdout)
    document = yaml.safe_load((PROJECT_ROOT / "cookiecutters.yml").read_text(encoding="utf-8"))
    assert exported == document
    assert list(exported) == ["schema_version", "repository_owner", "templates"]


def test_list_json_reads_a_json_catalog(tmp_path: Path) -> None:
    """The output can be fed back in with --catalog, as the plugin's worker does."""
    exported = run("list", "--json").stdout
    catalog = tmp_path / "catalog.json"
    catalog.write_text(exported, encoding="utf-8")
    again = run("--catalog", str(catalog), "list", "--json")
    assert again.returncode == 0, again.stderr
    assert json.loads(again.stdout) == json.loads(exported)


def test_documented_exit_codes(tmp_path: Path) -> None:
    """Exit 1 for a refused request, 2 for a usage error (see README)."""
    catalog = tmp_path / "catalog.json"
    document = json.loads(run("list", "--json").stdout)
    entries = document["templates"] if isinstance(document, dict) else document
    entries[0].update(enabled=False, disabled_reason="made-up reason")
    catalog.write_text(json.dumps(document), encoding="utf-8")
    output = tmp_path / "output"
    output.mkdir()
    disabled = run("--catalog", str(catalog), "generate", entries[0]["id"], "--ci", "--output-dir", str(output))
    assert disabled.returncode == REFUSED
    assert disabled.stderr.startswith("Cookie Factory error:")
    assert "disabled" in disabled.stderr
    unknown = run("generate", "no-such-template", "--ci", "--output-dir", str(tmp_path))
    assert unknown.returncode == REFUSED
    assert run("generate").returncode == USAGE_ERROR
    assert not any(output.iterdir())


def fixture_template(tmp_path: Path) -> tuple[Path, Path, str]:
    """Create a one-template catalog and a committed synthetic template checkout."""
    root = tmp_path / "templates"
    checkout = root / "demo-cookiecutter"
    checkout.mkdir(parents=True)
    (checkout / "cookiecutter.json").write_text(
        json.dumps(
            {
                "project_name": "demo",
                "project_slug": "{{ cookiecutter.project_name|lower }}",
                "license": ["MIT", "GPL-3.0-or-later"],
                "docs": True,
                "company": None,
                "_extensions": ["jinja2_time.TimeExtension"],
                "__private": "hidden",
                "__prompts__": {"project_name": "Project name"},
            }
        ),
        encoding="utf-8",
    )

    def git(*args: str) -> str:
        return subprocess.check_output(["git", "-C", str(checkout), *args], text=True).strip()

    git("init", "-q")
    git("add", "cookiecutter.json")
    # Synthetic fixture commit only; never commit to a real project.
    git(
        "-c",
        "user.name=Synthetic Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-qm",
        "t",
    )
    catalog = tmp_path / "catalog.json"
    catalog.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repository_owner": "cookscodeinc",
                "templates": [
                    {
                        "id": "demo",
                        "name": "Demo",
                        "directory": "demo-cookiecutter",
                        "repository": "demo-cookiecutter",
                        "ref": "HEAD",
                        "enabled": True,
                        "upstream_tests": False,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return root, catalog, git("rev-parse", "HEAD")


def test_describe_json_lists_the_questions(tmp_path: Path, monkeypatch) -> None:
    """`describe --json` reports public questions, choices and computed defaults."""
    root, catalog, commit = fixture_template(tmp_path)
    monkeypatch.setenv("COOKIECUTTER_ROOT", str(root))
    result = run("--catalog", str(catalog), "describe", "demo", "--json")
    assert result.returncode == 0, result.stderr
    description = json.loads(result.stdout)
    assert description["id"] == "demo"
    assert description["commit"] == commit
    questions = {question["name"]: question for question in description["questions"]}
    assert list(questions) == ["project_name", "project_slug", "license", "docs", "company"]
    assert questions["project_name"]["prompt"] == "Project name"
    assert questions["project_slug"]["computed"] is True
    assert questions["license"] == {
        "name": "license",
        "type": "choice",
        "choices": ["MIT", "GPL-3.0-or-later"],
        "default": "MIT",
        "computed": False,
    }
    assert questions["docs"]["type"] == "boolean"
    assert questions["company"]["default"] is None
    assert run("--catalog", str(catalog), "describe", "missing").returncode == REFUSED


def test_check_reports_each_target(tmp_path: Path, monkeypatch) -> None:
    """`check --json` runs the project's own targets and reports each one."""
    monkeypatch.setenv("COOKIECUTTER_ROOT", str(tmp_path / "templates"))
    (tmp_path / "templates").mkdir()
    project = tmp_path / "generated" / "demo"
    project.mkdir(parents=True)
    (project / "Makefile").write_text(
        "install:\n\t@echo installed\nlint-check:\n\t@echo lint failed; exit 3\n",
        encoding="utf-8",
    )
    result = run("check", str(project), "--json")
    assert result.returncode == REFUSED
    report = json.loads(result.stdout)
    assert report["passed"] is False
    statuses = {check["target"]: check["status"] for check in report["checks"]}
    assert statuses == {"install": "passed", "lint-check": "failed", "test": "missing"}
    assert report["checks"][0]["output"] == ["installed"]
    passed = run("check", str(project), "--target", "install", "--json")
    assert passed.returncode == 0
    assert json.loads(passed.stdout)["passed"] is True


def test_check_refuses_unsafe_requests(tmp_path: Path, monkeypatch) -> None:
    """Never run in a template checkout; only plain target names."""
    root = tmp_path / "templates"
    checkout = root / "demo-cookiecutter"
    checkout.mkdir(parents=True)
    (checkout / "Makefile").write_text("test:\n\t@true\n", encoding="utf-8")
    monkeypatch.setenv("COOKIECUTTER_ROOT", str(root))
    refused = run("check", str(checkout))
    assert refused.returncode == REFUSED
    assert "template checkouts" in refused.stderr
    project = tmp_path / "project"
    project.mkdir()
    (project / "Makefile").write_text("test:\n\t@true\n", encoding="utf-8")
    for target in ("CI=0", "-f/etc/passwd", "../test"):
        assert run("check", str(project), f"--target={target}").returncode == REFUSED
    assert run("check", str(tmp_path / "missing")).returncode == REFUSED
