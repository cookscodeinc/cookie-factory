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
    disabled = run("generate", "typescript", "--ci", "--output-dir", str(tmp_path))
    assert disabled.returncode == REFUSED
    assert disabled.stderr.startswith("Cookie Factory error:")
    assert "disabled" in disabled.stderr
    unknown = run("generate", "no-such-template", "--ci", "--output-dir", str(tmp_path))
    assert unknown.returncode == REFUSED
    assert run("generate").returncode == USAGE_ERROR
    assert not any(tmp_path.iterdir())
