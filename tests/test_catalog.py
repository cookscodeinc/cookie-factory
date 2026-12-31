"""Validate the manifest-driven Cookie Factory catalog."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = PROJECT_ROOT / "cookiecutters.yml"
CATALOG_SCRIPT = PROJECT_ROOT / "scripts/cookie_factory.py"


def catalog_document() -> dict[str, object]:
    """Return the checked-in catalog document."""
    document = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8"))
    assert document["schema_version"] == 1
    return document


def catalog_templates() -> list[dict[str, object]]:
    """Return the checked-in catalog entries."""
    return catalog_document()["templates"]


def test_catalog_covers_every_local_cookiecutter() -> None:
    """Keep the intended repository inventory explicit and reviewable."""
    templates = catalog_templates()
    assert {template["id"] for template in templates} == {
        "ansible-galaxy",
        "cookiecutter",
        "github-docs",
        "python3",
        "sphinx",
        "typescript",
    }
    enabled = {template["id"] for template in templates if template["enabled"]}
    assert enabled == {"ansible-galaxy", "cookiecutter", "github-docs", "python3", "sphinx"}


def test_typescript_is_explicitly_disabled() -> None:
    """Do not silently claim support for the structurally incomplete template."""
    typescript = next(
        template for template in catalog_templates() if template["id"] == "typescript"
    )
    assert typescript["enabled"] is False
    assert typescript["upstream_tests"] is False
    assert "NonTemplatedInputDirException" in typescript["disabled_reason"]

    result = subprocess.run(
        [sys.executable, str(CATALOG_SCRIPT), "generate", "typescript", "--ci"],
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 1
    assert "template typescript is disabled" in result.stderr


def test_ci_checkouts_match_enabled_catalog() -> None:
    """Keep GitHub's sibling checkouts aligned with the canonical catalog."""
    workflow_path = PROJECT_ROOT / ".github/workflows/container-tests.yml"
    workflow = yaml.load(workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    repository_owner = catalog_document()["repository_owner"]
    assert workflow["jobs"]["verify"]["env"]["TEMPLATE_REPOSITORY_OWNER"] == repository_owner
    steps = workflow["jobs"]["verify"]["steps"]
    auxiliary = {
        step["with"]["path"].removeprefix("templates/"): step["with"]
        for step in steps
        if step.get("with", {}).get("path", "").startswith("templates/")
    }

    enabled_templates = [template for template in catalog_templates() if template["enabled"]]
    enabled = {template["directory"]: template for template in enabled_templates}
    owner_expression = "${{ env.TEMPLATE_REPOSITORY_OWNER }}"
    assert set(auxiliary) == set(enabled)
    for directory, template in enabled.items():
        checkout = auxiliary[directory]
        expected_repository = f"{owner_expression}/{template['repository']}"
        assert checkout["repository"] == expected_repository
        key = template["id"].replace("-", "_")
        assert checkout["ref"] == "${{ inputs." + key + "_ref || '" + template["ref"] + "' }}"
        assert key + "_ref" in workflow["on"]["workflow_dispatch"]["inputs"]


def test_snapshot_preserves_checkout_and_selects_explicit_ref(tmp_path: Path) -> None:
    """Use committed default and alternate content without changing the source."""

    spec = importlib.util.spec_from_file_location("factory", CATALOG_SCRIPT)
    assert spec is not None and spec.loader is not None
    factory = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(factory)
    repo = tmp_path / "source"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

    git("init", "-b", "main")
    git("config", "user.name", "Cookie Factory Test")
    git("config", "user.email", "test@example.invalid")
    source = repo / "content.txt"
    source.write_text("default\n")
    git("add", "content.txt")
    git("commit", "-m", "default")
    git("switch", "-c", "develop")
    source.write_text("alternate\n")
    git("add", "content.txt")
    git("commit", "-m", "alternate")
    source.write_text("uncommitted\n")

    with factory.template_snapshot(repo, "main") as snapshot:
        assert (snapshot / "content.txt").read_text() == "default\n"
    assert not snapshot.exists()
    with factory.template_snapshot(repo, "develop") as snapshot:
        assert (snapshot / "content.txt").read_text() == "alternate\n"
    assert git("branch", "--show-current") == "develop"
    assert source.read_text() == "uncommitted\n"
    assert git("status", "--porcelain") == "M content.txt"


def test_all_enabled_templates_use_organization_main() -> None:
    """Keep the enabled catalog on the organization-standard branch."""
    assert catalog_document()["repository_owner"] == "cookscodeinc"
    assert all(
        template["ref"] == "main" and template["directory"] == template["repository"]
        for template in catalog_templates()
        if template["enabled"]
    )
