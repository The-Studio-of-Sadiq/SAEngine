"""What a feature's panel takes from the open model (saengine.features.bindings)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from saengine.features import Feature, FeatureContext, number, text
from saengine.features import bindings as B
from saengine.pipeline import design_mode

SAMPLE = Path(__file__).resolve().parents[2] / "workbench/resources/saengine/samples/Sample Frame"
BEAM = {"kind": "member", "group": "beams", "id": "B1"}
COLUMN = {"kind": "member", "group": "columns", "id": "C1"}


def feature(*fields: Any, title: str = "Section Check", part: str = "fem") -> Feature:
    return Feature("t.x", title, part, tuple(fields), lambda c, v: {})


def bound(f: Feature, selection: dict | None, root: Path = SAMPLE) -> dict[str, Any]:
    return B.bind_feature(f, FeatureContext(root), selection)


SECTION = (
    number("b", "Section width b", 1, unit="mm"),
    number("hM", "Overall depth h", 1, unit="m"),
    number("fc", "Concrete f'c", 1, unit="MPa"),
    number("fy", "Rebar fy", 1, unit="MPa"),
    number("cover", "Clear cover", 1, unit="mm"),
    number("span", "Beam span L", 1, unit="m"),
)


def test_a_beams_section_materials_and_span_with_their_sources() -> None:
    out = bound(feature(*SECTION), BEAM)
    assert out["values"] == {
        "b": 300, "hM": 0.5, "fc": 24.1, "fy": 420, "cover": 40, "span": pytest.approx(5.0, abs=3)
    }  # fmt: skip
    assert out["sources"]["b"] == "type B300x500"
    assert out["sources"]["fc"] == "material C24.1"
    assert out["subject"]["id"] == "B1" and out["usesSelection"]


def test_nothing_is_filled_without_a_selection_or_for_a_deleted_member() -> None:
    assert bound(feature(*SECTION), None)["values"] == {}
    gone = bound(feature(*SECTION), {**BEAM, "id": "B999"})
    assert gone["values"] == {} and gone["subject"] is None


def test_a_feature_about_something_else_takes_no_section() -> None:
    for title in ("Isolated Footing", "Base Plate", "Door Opening", "Column Interaction"):
        assert bound(feature(*SECTION, title=title), BEAM)["values"] == {}, title


def test_a_label_of_another_kind_or_quantity_is_left_alone() -> None:
    f = feature(
        number("a", "Column width b", 1, unit="mm"),
        number("b", "Opening width", 1, unit="mm"),
        number("c", "Effective depth d", 1, unit="mm"),
        number("d", "Clear span ln", 1, unit="mm"),
        number("e", "Section width b", 1, unit="kN"),
        number("f", "Section width b", 1, unit="mm", max=200),
    )
    assert bound(f, BEAM)["values"] == {}


def test_ids_follow_the_selection_but_blank_means_all_stays_blank() -> None:
    f = feature(
        text("memberId", "Member ID (blank = first)"),
        text("memberIds", "Member ids (blank means all)"),
        text("columnId", "Column id"),
    )
    assert bound(f, BEAM)["values"] == {"memberId": "B1"}
    assert bound(f, COLUMN)["values"] == {"memberId": "C1", "columnId": "C1"}


def _check(name: str, demand: float, unit: str, note: str = "") -> dict[str, Any]:
    return {"name": name, "demand": demand, "unit": unit, "combination": "U1", "note": note}


@pytest.fixture
def designed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "p"
    shutil.copytree(SAMPLE, root)
    folder = root / "08 FEM" / "model.results"
    folder.mkdir(parents=True)
    (folder / design_mode.REPORT_FILE).write_text("{}", encoding="utf-8")
    report = {
        "elements": [
            {
                "id": "B1",
                "checks": [
                    _check("Flexure, sagging (bottom bars)", 45, "kN·m"),
                    _check("Flexure, hogging (top bars)", -108, "kN·m"),
                    _check("Shear", 75, "kN"),
                ],
            },
            {
                "id": "C1",
                "checks": [
                    _check("Axial compression", 840, "kN"),
                    _check("Axial force and biaxial bending", 175, "kN·m", "Pu = 202.6 kN; C1"),
                ],
            },
        ]
    }
    monkeypatch.setattr(design_mode, "kept_report", lambda *a: report)
    return root


MU = number("mu", "Factored moment Mu", 0, unit="kN·m")
VU = number("vu", "Factored shear Vu", 0, unit="kN")
PU = number("pu", "Factored axial load Pu", 0, unit="kN")


def test_forces_are_the_governing_ones_of_the_current_design_run(designed: Path) -> None:
    out = bound(feature(MU, VU), BEAM, designed)
    assert out["values"] == {"mu": 108, "vu": 75}
    assert "hogging" in out["sources"]["mu"] and "U1" in out["sources"]["mu"]


def test_an_axial_force_and_a_moment_come_from_one_check(designed: Path) -> None:
    assert bound(feature(PU), COLUMN, designed)["values"] == {"pu": 840}
    assert bound(feature(PU, MU), COLUMN, designed)["values"] == {"pu": 202.6, "mu": 175}


def test_forces_of_an_old_or_missing_design_run_are_not_used(
    designed: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(design_mode, "kept_report", lambda *a: None)
    old = bound(feature(VU), BEAM, designed)
    assert old["values"] == {} and "older than the model" in old["notes"][0]
    none = bound(feature(VU), BEAM)
    assert none["values"] == {} and "No design run" in none["notes"][0]


def test_a_feature_that_may_write_files_is_known_from_its_code() -> None:
    from saengine import features

    features.load_all()
    run = {k: f.run for k, f in features.REGISTRY.items()}
    assert not B.writes(run["design.beamFlexureCheck"])
    assert not B.writes(run["femCode.utilisationMap"])
    assert B.writes(run["femCode.reviewerNotes"])
    assert B.writes(run["femCode.designReport"])
    assert B.writes(run["femDesignOptimisation.applyDesign"])


def test_a_windows_object_type_is_the_selected_members() -> None:
    out = bound(feature(text("typeId", "Object type")), BEAM)
    assert out["values"] == {"typeId": "B300x500"} and out["usesSelection"]
