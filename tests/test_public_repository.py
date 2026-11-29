"""Protect the repository policies required for public contributions."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_cla_workflow_is_pinned_and_uses_default_branch_storage() -> None:
    """Keep the privileged CLA workflow pinned to the reviewed default-branch agreement."""
    workflow_path = PROJECT_ROOT / ".github/workflows/cla.yml"
    workflow_text = workflow_path.read_text(encoding="utf-8")
    workflow = yaml.load(workflow_text, Loader=yaml.BaseLoader)
    steps = workflow["jobs"]["CLAAssistant"]["steps"]
    action = steps[-1]
    assert set(workflow["on"]) == {"issue_comment", "pull_request_target"}
    assert re.fullmatch(r"contributor-assistant/github-action@[0-9a-f]{40}", action["uses"])
    assert action["with"]["branch"] == "${{ github.event.repository.default_branch }}"
    assert steps[1]["env"]["SIGNATURE_BRANCH"] == "${{ github.event.repository.default_branch }}"
    assert steps[0]["env"]["AGREEMENT_BRANCH"] == "${{ github.event.repository.default_branch }}"
    assert action["with"]["path-to-signatures"] == "cla/v2/signatures.json"
    assert action["with"]["path-to-document"] == (
        "https://github.com/${{ github.repository }}/blob/"
        "${{ github.event.repository.default_branch }}/cla/v2/agreement.md"
    )
    assert action["with"]["custom-pr-sign-comment"] == (
        "I have read the Cookie Factory CLA v2.0 and I hereby sign the CLA"
    )
    assert set(action["with"]["allowlist"].split(",")) == {
        "jcook3701",
        "cookscodeinc-bot",
        "github-actions[bot]",
        "dependabot[bot]",
    }
    assert "checkout" not in workflow_text
    assert workflow["concurrency"]["group"] == "cla-signatures"


def test_public_contribution_documents_are_present() -> None:
    """Keep contribution, licensing, privacy, and security guidance together."""
    required = {
        ".github/CLA.md",
        ".github/CLA_PRIVACY.md",
        ".github/CONTRIBUTING.md",
        ".github/SECURITY.md",
        "LICENSE.md",
        "cla/v1/signatures.json",
        "cla/v2/agreement.md",
        "cla/v2/privacy.md",
    }
    assert all((PROJECT_ROOT / path).is_file() for path in required)


def test_dependabot_targets_integration_branch() -> None:
    """Keep automated dependency changes out of the release branch."""
    config = yaml.safe_load((PROJECT_ROOT / ".github/dependabot.yml").read_text(encoding="utf-8"))
    assert config["updates"]
    assert all(update["target-branch"] == "develop" for update in config["updates"])
