"""The ribbon's design windows show the design run's own checks, never a stand-in pass."""

from __future__ import annotations

from typing import Any

import pytest

from saengine import features
from saengine.features import design_results
from saengine.pipeline import design_mode


def _check(name: str, u: float | None, ok: bool, **more: Any) -> dict[str, Any]:
    return {"name": name, "demand": 10, "capacity": 5, "unit": "kN", "utilisation": u, "ok": ok, **more}  # fmt: skip


REPORT = {
    "elements": [
        {
            "id": "B1", "kind": "beam", "type": "B300", "utilisation": 2.0, "ok": False,
            "governingCheck": "Shear",
            "checks": [_check("Flexure, sagging (bottom bars)", 0.5, True), _check("Shear", 2.0, False)],
        },
        {
            "id": "C1", "kind": "column", "type": "C400", "utilisation": None, "ok": False,
            "governingCheck": "Axial compression",
            "checks": [_check("Axial compression", None, False), _check("Slenderness", 1.2, False, flag=True)],
        },
    ]
}  # fmt: skip


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch):
    report: dict[str, Any] = {"now": REPORT}
    monkeypatch.setattr(design_results, "require_results", lambda ctx: ("out", "model"))
    monkeypatch.setattr(design_mode, "kept_report", lambda *a: report["now"])
    monkeypatch.setattr(design_mode, "report", lambda *a: None)

    def go(feature_id: str, now: Any = REPORT, **values: Any) -> dict[str, Any]:
        report["now"] = now
        return features.run(feature_id, None, values)

    return go


def test_a_failing_beam_is_reported_as_failing(run) -> None:
    out = run("design.beamShearCheck")
    assert out["summary"]["failing"] == 1 and out["summary"]["governingMember"] == "B1"
    assert out["tables"][0]["rows"][0]["status"] == "Fail"
    failed = run("femCode.failedMembers")
    assert failed["summary"] == {"failedMembers": 2, "totalChecked": 2}


def test_a_member_without_any_capacity_is_the_worst_not_the_best(run) -> None:
    rows = run("femCode.criticalMembers")["tables"][0]["rows"]
    assert [r["member"] for r in rows] == ["C1", "B1"]


def test_a_flagged_check_informs_and_does_not_fail(run) -> None:
    assert run("design.slendernessCheck")["tables"][0]["rows"][0]["status"] == "Info"


def test_one_members_checks(run) -> None:
    assert run("design.beamFlexureCheck", memberId="B1")["summary"]["checks"] == 1
    assert "C1 is not a beam" in run("design.beamFlexureCheck", memberId="C1")["problems"][0]


CHECK_WINDOWS = [
    "design.shearDesign", "design.torsionDesign", "design.anchorageCheck",
    "design.beamFlexureCheck", "design.beamShearCheck", "design.beamTorsionCheck",
    "design.deflectionLimit", "design.columnAxialCheck", "design.biaxialBending",
    "design.slendernessCheck", "design.slabFlexureCheck", "design.punchingCheck",
    "design.crackControlCheck", "femCode.utilisationMap", "femCode.criticalMembers",
    "femCode.overstressList", "femCode.failedMembers", "femCode.ratioHistogram",
    "femCode.governingCase", "femCode.checkDetails", "femCode.redesignSuggestions",
    "femCharts.utilisationChart",
]  # fmt: skip


@pytest.mark.parametrize("feature_id", CHECK_WINDOWS)
def test_nothing_checked_is_a_problem_never_a_pass(run, feature_id: str) -> None:
    out = run(feature_id, now={"elements": []})
    assert out["problems"] and not out["tables"] and not out["summary"]


def test_the_proposal_offers_to_apply_only_the_types_that_change(
    run, monkeypatch: pytest.MonkeyPatch
) -> None:
    from saengine.design import proposal

    types = [
        {"type": "S150", "kind": "slab", "status": "ok", "current": {"text": "a"},
         "proposed": {"text": "b"}, "utilisation": {"x": 0.4, "y": 0.9}, "governingMember": "S1"},
        {"type": "B300", "kind": "beam", "status": "unchanged", "utilisation": {"shear": 0.7}},
        {"type": "C400", "kind": "column", "status": "tooSmall", "tooSmall": {"reason": "small"}},
    ]  # fmt: skip
    monkeypatch.setattr(proposal, "design_proposal", lambda *a: {"types": types})
    ctx = features.FeatureContext(None)
    monkeypatch.setattr(features.FeatureContext, "root", None, raising=False)
    out = design_results.proposal_window(ctx, "", "Bars", [])
    assert out["apply"]["steps"] == [
        {"action": "design.reinforcement.apply", "params": {"types": ["S150"]}}
    ]
    rows = {r["type"]: r for r in out["tables"][0]["rows"]}
    assert (rows["S150"]["utilisation"], rows["S150"]["governs"]) == (0.9, "y")
    assert rows["C400"]["status"] == "Fail" and rows["C400"]["utilisation"] is None
