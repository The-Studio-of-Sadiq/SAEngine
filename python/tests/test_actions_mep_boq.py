"""Issue #280: the MEP and BOQ editors write their edits through ``part.set``; these are the round
trips they rely on, on a real project (the Sample Frame)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from saengine.actions import run_actions
from saengine.actions.paths import BOQ, MEP

SAMPLE = Path(__file__).resolve().parents[2] / "workbench/resources/saengine/samples/Sample Frame"


def _run(root: Path, *steps: tuple[str, dict]):
    return run_actions(root, [{"action": a, "params": p} for a, p in steps], write=True)


def _read(root: Path, path: str) -> dict:
    return json.loads((root / path).read_text(encoding="utf-8"))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "Sample Frame"
    shutil.copytree(SAMPLE, root)
    return root


def test_mep_value_by_path(project: Path):
    result = _run(
        project, ("part.set", {"part": "mep", "path": "openings.0.diameter", "value": 150})
    )
    assert result.ok, result.results[0].message
    mep = _read(project, MEP)
    assert mep["openings"][0]["diameter"] == 150
    text = (project / MEP).read_text(encoding="utf-8")
    assert text.startswith('{\n\t"schema"') and text.endswith("\n")  # formatted as the editor


def test_mep_whole_document_as_the_editor_sends_it(project: Path):
    mep = _read(project, MEP)
    mep["shafts"][0]["service"] = "Riser"
    mep["openings"].append({**mep["openings"][0], "id": "OP2", "host": "B2"})
    assert _run(project, ("part.set", {"part": "mep", "value": mep})).ok
    assert _read(project, MEP) == mep


def test_mep_bad_value_refused(project: Path):
    before = (project / MEP).read_text(encoding="utf-8")
    refused = _run(
        project, ("part.set", {"part": "mep", "path": "openings.0.shape", "value": "hexagon"})
    )
    assert not refused.ok and "shape" in refused.results[0].message
    assert (project / MEP).read_text(encoding="utf-8") == before  # not written


def test_boq_round_trip_and_refusal(project: Path):
    boq = _read(project, BOQ)
    boq["source"]["mep"] = "0" * 40
    assert _run(project, ("part.set", {"part": "boq", "value": boq})).ok
    assert _read(project, BOQ) == boq
    assert _run(
        project, ("part.set", {"part": "boq", "path": "source.materialIds.0", "value": "C30"})
    ).ok
    assert _read(project, BOQ)["source"]["materialIds"][0] == "C30"
    before = (project / BOQ).read_text(encoding="utf-8")
    assert not _run(project, ("part.set", {"part": "boq", "value": [1, 2]})).ok
    assert (project / BOQ).read_text(encoding="utf-8") == before
