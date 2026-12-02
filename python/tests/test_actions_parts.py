"""Issue #280: part.get and part.set, the generic path the forms write their edits through, checked
by each part's model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saengine.actions import run_actions
from saengine.actions.paths import SETTINGS


def _run(root: Path, *steps: tuple[str, dict]):
    return run_actions(root, [{"action": a, "params": p} for a, p in steps], write=True)


def _settings(root: Path) -> dict:
    return json.loads((root / SETTINGS).read_text(encoding="utf-8"))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "P"
    assert _run(root, ("project.create", {"name": "P"})).ok
    return root


def test_get_and_set_a_value_by_its_path(project: Path):
    got = _run(project, ("part.get", {"part": "settings", "path": "site.siteClass"}))
    assert got.ok and got.results[0].data == {"value": "SD"}
    assert _run(
        project, ("part.set", {"part": "settings", "path": "site.siteClass", "value": "SC"})
    ).ok
    assert _settings(project)["site"]["siteClass"] == "SC"
    # A list item by its index, and a key removed with null.
    first = _settings(project)["combinations"][0]["name"]
    assert _run(
        project, ("part.set", {"part": "settings", "path": "combinations.0.name", "value": "U1"})
    ).ok
    assert _settings(project)["combinations"][0]["name"] == "U1" != first
    assert _run(project, ("part.set", {"part": "settings", "path": "site.rain", "value": None})).ok
    assert "rain" not in _settings(project)["site"]


def test_the_part_model_checks_the_value(project: Path):
    refused = _run(
        project, ("part.set", {"part": "settings", "path": "site.siteClass", "value": 7})
    )
    assert not refused.ok and "siteClass" in refused.results[0].message
    assert _settings(project)["site"]["siteClass"] == "SD"  # not written
    missing = _run(project, ("part.set", {"part": "settings", "path": "site.nope.x", "value": 1}))
    assert not missing.ok and "no 'site.nope.x'" in missing.results[0].message


def test_the_whole_part_replaced(project: Path):
    settings = _settings(project)
    settings["site"]["siteClass"] = "SB"
    assert _run(project, ("part.set", {"part": "settings", "value": settings})).ok
    assert _settings(project) == settings
    assert not _run(project, ("part.set", {"part": "settings", "value": [1, 2]})).ok
