"""T07a loads 1: the load checks of the Loads ribbon with worked examples, per code pack.

Each check reads its code values from the pack's ``loadChecks`` table (and ``flood``,
``combinations``, ``areaLoads``, ``liveReduction``, ``snow``); a pack without a value says the
check is not covered.
"""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import pytest

from saengine import features
from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.fem import load_checks as lc
from saengine.library.settings import default_project_settings

REPO = Path(__file__).resolve().parents[2]
SAMPLE = REPO / "workbench/resources/saengine/samples/Sample Frame"
PACKS = ("bnbc2020", "aci318-asce7-22", "eurocodes")


def approx(value, rel=1e-3, abs=1e-4):  # noqa: A002 - pytest's name
    """The summaries are rounded to 4 decimals."""
    return pytest.approx(value, rel=rel, abs=abs)


def _root(tmp_path: Path, pack: str) -> str:
    """A project folder with only the settings, choosing ``pack``."""
    root = tmp_path / pack
    (root / "02 Project Settings").mkdir(parents=True)
    settings = default_project_settings("T07a", code_pack=pack)
    (root / "02 Project Settings" / "project-settings.json").write_text(
        settings.model_dump_json(by_alias=True), encoding="utf-8"
    )
    return str(root)


def _run(fid: str, root: str | None, values: dict | None = None) -> dict:
    return features.run(fid, root, values or {})


# ─────────────────────────────────────── pack tables ───────────────────────────────────────


@pytest.mark.parametrize("pid", PACKS)
def test_every_pack_has_the_load_checks(pid):
    pack = registry.load(pid)
    assert pack.has("loadChecks")
    table = pack.table("loadChecks")
    assert table.ponding.limit == approx(0.25)
    assert table.pattern.unloadedDead == "combination"
    assert table.projection.roofLive == "horizontal"


def test_bnbc_unit_weights_are_table_6_2_1():
    # BNBC 2020 Part 6 Table 6.2.1: stone aggregate concrete 22.8 kN/m³ + 0.63 per 1 % bars.
    with code_context.using(registry.load("bnbc2020")):
        gamma, why = lc.concrete_weight(1.0)
        assert gamma == approx(23.43)
        assert "Table 6.2.1" in why
        assert lc.concrete_weight(2.0)[0] == approx(24.06)
        assert lc.steel_weight() == approx(77.0)
    with code_context.using(registry.load("aci318-asce7-22")):
        assert lc.concrete_weight(1.0)[0] == approx(23.6)
    with code_context.using(registry.load("eurocodes")):
        assert lc.concrete_weight(3.0)[0] == approx(25.0)


# ─────────────────────────────────────── diaphragm ───────────────────────────────────────


def test_diaphragm_chord_deflection_and_ratio(tmp_path):
    # L = 36, D = 10: u1 6.2, u2 5.8, umax 14.4 at 18 m -> chord 6.0, δMDD 8.4; ΔADVE 6.0
    # η = 1.40: semi-rigid (flexible above 2.0, rigid at or below 0.5).
    res = _run("analyze.diaphragmFlexibility", _root(tmp_path, "bnbc2020"))
    assert res["problems"] == []
    s = res["summary"]
    assert s["deflectionMm"] == approx(8.4)
    assert s["averageDriftMm"] == approx(6.0)
    assert s["deflectionRatio"] == approx(1.4)
    assert s["classification"] == "SEMI-RIGID"
    flexible = _run(
        "analyze.diaphragmFlexibility",
        _root(tmp_path / "b", "bnbc2020"),
        {"uMaxMm": 20.0},
    )["summary"]
    assert flexible["deflectionRatio"] == approx(14.0 / 6.0)
    assert flexible["classification"] == "FLEXIBLE"
    rigid = _run(
        "analyze.diaphragmFlexibility", _root(tmp_path / "c", "bnbc2020"), {"uMaxMm": 8.0}
    )["summary"]
    assert rigid["classification"] == "RIGID"  # η = 2 / 6 = 0.33


def test_diaphragm_three_lines_takes_the_worst_bay():
    found = lc.diaphragm_deflection(
        [(0.0, 5.0, 5.0), (10.0, 5.0, 5.0), (30.0, 7.0, 7.0)],
        [(5.0, 6.0), (20.0, 12.0)],
    )
    # bay 10-30: chord at 20 = 6.0, δ = 6.0; ΔADVE = (5 + 7) / 2 = 6.
    assert found["deflection"] == approx(6.0)
    assert found["drift"] == approx(6.0)
    assert found["between"] == (10.0, 30.0)


def test_diaphragm_prescriptive_rules_by_pack(tmp_path):
    us = _root(tmp_path, "aci318-asce7-22")
    values = {"spanM": 24.0, "depthM": 10.0, "uMaxMm": 8.0}
    res = _run("analyze.diaphragmFlexibility", us, values)
    assert res["summary"]["prescriptive"] == "RIGID"  # concrete slab, L/D 2.4 <= 3
    res = _run("analyze.diaphragmFlexibility", us, {**values, "horizontalIrregularity": True})
    assert res["summary"]["prescriptive"] == "none"
    res = _run("analyze.diaphragmFlexibility", us, {**values, "construction": "untoppedDeck"})
    assert res["summary"]["prescriptive"] == "FLEXIBLE"
    bnbc = _run("analyze.diaphragmFlexibility", _root(tmp_path, "bnbc2020"), values)
    assert bnbc["summary"]["prescriptive"] == "none"
    assert any("not covered" in n for n in bnbc["notes"])


def test_diaphragm_displacement_comparison_of_the_eurocodes(tmp_path):
    root = _root(tmp_path, "eurocodes")
    res = _run("analyze.diaphragmFlexibility", root)
    assert res["summary"]["classification"] == "enter u_flex,u_rigid pairs"
    ok = _run("analyze.diaphragmFlexibility", root, {"comparePairs": "25.6,24.0; 10.2,10.0"})
    # (25.6 - 24.0) / 24.0 = 0.0667 <= 0.10
    assert ok["summary"]["displacementIncrease"] == approx(1.6 / 24.0)
    assert ok["summary"]["classification"] == "RIGID"
    bad = _run("analyze.diaphragmFlexibility", root, {"comparePairs": "25.6,7.2"})
    assert bad["summary"]["classification"] == "NOT RIGID"


# ─────────────────────────────────────── live load reduction ───────────────────────────────────────


def test_live_load_reduction_influence_area(tmp_path):
    root = _root(tmp_path, "bnbc2020")
    # Interior column KLL 4, AT 36 m², office 2.4 kPa, 3 floors: KLL AT = 144 m²,
    # L/L0 = 0.25 + 4.57 / 12 = 0.6308 >= 0.40; L = 1.514 kPa.
    s = _run("femLoads.liveLoadReduction", root)["summary"]
    assert s["influenceAreaM2"] == approx(144.0)
    assert s["reductionFactor"] == approx(0.25 + 4.57 / 12)
    assert s["reducedLiveKpa"] == approx(2.4 * (0.25 + 4.57 / 12))
    # An interior beam (KLL 2) of 10 m²: 20 m² < 37.16 m², not reduced.
    s = _run(
        "femLoads.liveLoadReduction",
        root,
        {"memberKind": "interiorBeam", "tributaryAreaM2": 10, "floors": 1},
    )["summary"]
    assert s["reductionFactor"] == 1.0
    # One floor: at least 0.50.
    s = _run("femLoads.liveLoadReduction", root, {"tributaryAreaM2": 500, "floors": 1})["summary"]
    assert s["reductionFactor"] == approx(0.5)


def test_live_load_reduction_heavy_and_assembly(tmp_path):
    root = _root(tmp_path, "bnbc2020")
    heavy = {"unreducedLiveKpa": 6.0, "tributaryAreaM2": 50}
    one = _run("femLoads.liveLoadReduction", root, {**heavy, "floors": 1})["summary"]
    two = _run("femLoads.liveLoadReduction", root, {**heavy, "floors": 2})["summary"]
    assert one["reductionFactor"] == 1.0  # over 4.8 kPa: not on one floor
    assert two["reductionFactor"] == approx(0.8)  # 20 % on two or more floors
    res = _run("femLoads.liveLoadReduction", root, {"use": "nonsense"})
    assert res["problems"]


def test_live_load_reduction_eurocodes_lesser_of_alpha_a_and_alpha_n(tmp_path):
    s = _run("femLoads.liveLoadReduction", _root(tmp_path, "eurocodes"))["summary"]
    # Category B office 3.0 kPa, A = 36 m² (no KLL), 3 storeys:
    # αA = 5/7 × 0.7 + 10/36 = 0.7778; αn = (2 + 1 × 0.7) / 3 = 0.9: αA used (never both).
    assert s["kll"] == 1.0
    assert s["reductionFactor"] == approx(0.5 + 10 / 36, rel=1e-4)


# ─────────────────────────────────────── live patterns ───────────────────────────────────────


def test_span_moments_two_spans():
    # Two 6 m spans, w = 10 kN/m: support -wL²/8 = -45, span 9/128 w L² = 25.3125.
    m = lc.span_moments([6.0, 6.0], [10.0, 10.0])
    assert m[0]["right"] == approx(-45.0)
    assert m[0]["span"] == approx(9 / 128 * 10 * 36)


def test_live_pattern_two_spans_by_hand(tmp_path):
    root = _root(tmp_path, "bnbc2020")
    res = _run("planLoads.livePattern", root, {"spanLengthsM": "6,6"})
    s = res["summary"]
    # 1.2D + 1.6L: loaded 1.2 × 20 + 1.6 × 12 = 43.2; unloaded 1.2 × 20 = 24 (Sec 6.1.12.2).
    assert s["loadedKnM"] == approx(43.2)
    assert s["unloadedKnM"] == approx(24.0)
    # One span loaded: MB = -(43.2 + 24) × 36 / 16 = -151.2; span 1 at x0 = 3 - 151.2 / 259.2:
    x0 = 3 - 151.2 / (43.2 * 6)
    span = -151.2 * x0 / 6 + 43.2 * x0 * (6 - x0) / 2
    assert s["maxSpanMomentKnm"] == approx(span)
    assert s["maxSupportMomentKnm"] == approx(-43.2 * 36 / 8)  # both loaded
    assert s["patternIncreasePct"] > 0
    flat = _run("planLoads.livePattern", root, {"spanLengthsM": "6,6", "system": "flat"})
    assert flat["summary"]["patternsRequired"] is False  # 12 <= 0.75 × 20


def test_pattern_masks():
    names = [n for n, _ in lc.pattern_masks(3)]
    assert names == ["All", "Odd", "Even", "Adjacent 1-2", "Adjacent 2-3"]


# ─────────────────────────────────────── envelope ───────────────────────────────────────


def test_load_envelope_from_entered_cases(tmp_path):
    res = _run("planLoads.loadEnvelopeView", _root(tmp_path, "aci318-asce7-22"))
    s = res["summary"]
    # 1.2D + 1.0W + 1.0L + 0.5Lr: M3 = 1.2 × 80 + 150 + 60 = 306, P = -240 + 40 - 100 = -300
    assert s["maximum"] == approx(306.0)
    assert s["minimum"] == approx(0.9 * 80 - 150)  # 0.9D - 1.0W = -78
    rows = {r["component"]: r for r in res["tables"][0]["rows"]}
    assert rows["M3"]["maxConcurrent"] == "P=-300.00"
    assert rows["M3"]["reversal"] is True
    assert rows["P"]["min"] == approx(-1.2 * 200 - 1.6 * 100)  # 1.2D + 1.6L = -400
    bad = _run("planLoads.loadEnvelopeView", None, {"caseValues": "D P=1"})
    assert bad["problems"]


def test_envelope_rows():
    rows = lc.envelope(
        {"D": {"M": 10.0}, "W": {"M": 20.0}},
        [("a", {"D": 1.0, "W": 1.0}), ("b", {"D": 1.0, "W": -1.0})],
    )
    assert rows[0]["max"] == 30.0 and rows[0]["min"] == -10.0 and rows[0]["reversal"]


# ─────────────────────────────────────── projection ───────────────────────────────────────


def test_projected_loads_by_pack(tmp_path):
    root = _root(tmp_path, "bnbc2020")
    s = _run("planLoads.projectedLoad", root, {"loadKind": "dead", "value": 1.2})["summary"]
    # Dead per sloping area: q_h = 1.2 / cos 30° = 1.3856.
    assert s["basis"] == "surface"
    assert s["horizontalKpa"] == approx(1.2 / math.cos(math.radians(30)))
    live = _run("planLoads.projectedLoad", root, {"value": 1.5})["summary"]
    # Roof live per horizontal projection: q_s = 1.5 cos 30 = 1.299, normal 1.125, along 0.65.
    assert live["surfaceKpa"] == approx(1.299, abs=1e-3)
    assert live["normalKpa"] == approx(1.125)
    assert live["tangentialKpa"] == approx(0.6495, abs=1e-3)
    assert live["forceBalanceErrorKn"] == approx(0.0, abs=1e-9)
    snow = _run("planLoads.projectedLoad", root, {"loadKind": "snow"})
    assert snow["problems"]  # BNBC: no snow
    en = _run("planLoads.projectedLoad", _root(tmp_path, "eurocodes"), {"loadKind": "snow"})
    assert en["summary"]["basis"] == "horizontal"
    steep = _run("planLoads.projectedLoad", root, {"slopeDeg": 88})
    assert steep["problems"]


# ─────────────────────────────────────── rain and ponding ───────────────────────────────────────


def test_rain_load_with_and_without_the_ponding_head(tmp_path):
    values = {"staticHeadMm": 50, "hydraulicHeadMm": 30, "pondingHeadMm": 20}
    bnbc = _run("planLoads.rainPondingLoad", _root(tmp_path, "bnbc2020"), values)["summary"]
    us = _run("planLoads.rainPondingLoad", _root(tmp_path, "aci318-asce7-22"), values)["summary"]
    assert bnbc["rainLoadKpa"] == approx(9.8 * 80 / 1000)  # dp not added
    assert us["rainLoadKpa"] == approx(9.8 * 100 / 1000)  # R = 0.0098 (ds + dh + dp)


def test_rain_hydraulic_head_over_a_scupper(tmp_path):
    s = _run("planLoads.rainPondingLoad", _root(tmp_path, "bnbc2020"))["summary"]
    # Q = 100 mm/h × 200 m² = 0.005556 m³/s; dh = (Q / (1.84 × 0.3))^(2/3) = 46.6 mm.
    q = 100 * 200 / 3.6e6
    assert s["hydraulicHeadMm"] == approx((q / (1.84 * 0.3)) ** (2 / 3) * 1000)
    assert s["rainLoadKpa"] == approx(9.8 * (50 + s["hydraulicHeadMm"]) / 1000)


def test_ponding_check(tmp_path):
    res = _run(
        "planLoads.rainPondingLoad",
        _root(tmp_path, "bnbc2020"),
        {"checkPonding": True, "deckInertiaMm4": 50000},
    )
    s = res["summary"]
    # Cp = 504 × 12 × 10⁴ / 6e8 = 0.1008; Cs = 504 × 2 × 12⁴ / 1.5e8 = 0.13935.
    assert s["Cp"] == approx(0.1008)
    assert s["Cs"] == approx(504 * 2 * 12**4 / 1.5e8)
    assert s["pondingIndex"] == approx(0.1008 + 0.9 * 504 * 2 * 12**4 / 1.5e8)
    assert s["pondingPass"] is True
    assert s["deckPass"] is False  # Id >= 3940 × 2⁴ = 63,040 mm⁴/m
    joists = lc.ponding_check  # Is decreased 15 % for joists
    with code_context.using(registry.load("bnbc2020")):
        check = joists(10, 6e8, 12, 2, 1.5e8, joists=True)
    assert check["Cs"] == approx(504 * 2 * 12**4 / (0.85 * 1.5e8))


# ─────────────────────────────────────── snow drift ───────────────────────────────────────


def test_snow_drift_not_covered_without_snow(tmp_path):
    res = _run("planLoads.snowDrift", _root(tmp_path, "bnbc2020"))
    assert res["problems"] and "not covered" in res["problems"][0]


def test_snow_drift_wind_parameter_by_hand(tmp_path):
    # pg 2.0 kPa = 41.77 psf, lu 30 m = 98.43 ft, W2 0.45, γ = 0.426 × 2 + 2.2 = 3.052 kN/m³
    # = 19.43 pcf; hd = 1.5 √(41.77^0.74 × 98.43^0.70 × 0.45^1.7 / 19.43) = 3.423 ft = 1.043 m.
    # No balanced snow: hc = 2.5 m > hd, w = 4 hd = 4.173 m, pd = γ hd = 3.184 kPa.
    root = _root(tmp_path, "aci318-asce7-22")
    s = _run("planLoads.snowDrift", root, {"balancedKpa": 0})["summary"]
    hd = 3.4229 * 0.3048
    assert s["driftHeightM"] == approx(hd, rel=1e-3)
    assert s["driftWidthM"] == approx(4 * hd, rel=1e-3)
    assert s["surchargeKpa"] == approx(3.052 * hd, rel=1e-3)
    assert s["driftForceKnPerM"] == approx(3.052 * hd * 4 * hd / 2, rel=1e-3)
    assert s["driftCentroidFromStepM"] == approx(4 * hd / 3, rel=1e-3)
    # Truncated by a 3 m lower roof: a trapezoid.
    cut = _run("planLoads.snowDrift", root, {"balancedKpa": 0, "lowerLengthM": 3})["summary"]
    assert cut["truncated"] is True
    w, pd = 4 * hd, 3.052 * hd
    assert cut["driftForceKnPerM"] == approx((pd + pd * (1 - 3 / w)) / 2 * 3, rel=1e-3)
    # Balanced snow 1.4 kPa on a 0.5 m step: hb = 0.459 m, hc = 0.041 < 0.2 hb: no drift.
    none = _run("planLoads.snowDrift", root, {"stepHeightM": 0.5})["summary"]
    assert none["driftRequired"] is False
    assert none["driftForceKnPerM"] == 0.0


def test_snow_drift_shape_coefficients(tmp_path):
    s = _run("planLoads.snowDrift", _root(tmp_path, "eurocodes"))["summary"]
    # μw = (30 + 20) / (2 × 2.5) = 10, capped γ h / sk = 2 × 2.5 / 2 = 2.5; s = 2.5 × 2 = 5.0;
    # μ1 sk = 1.6; ls = 2h = 5 m: surcharge 3.4 kPa, force 3.4 × 5 / 2 = 8.5 kN/m.
    assert s["peakTotalKpa"] == approx(5.0)
    assert s["surchargeKpa"] == approx(3.4)
    assert s["driftWidthM"] == approx(5.0)
    assert s["driftForceKnPerM"] == approx(8.5)


# ─────────────────────────────────────── stairs ───────────────────────────────────────


def test_stair_load_bnbc(tmp_path):
    root = _root(tmp_path, "bnbc2020")
    s = _run("planLoads.stairLoad", root)["summary"]
    gamma = 22.8 + 0.63
    cos = 250 / math.hypot(150, 250)
    flight = gamma * 0.15 / cos + gamma * 0.075 + 1.0
    assert s["unitWeightKnM3"] == approx(gamma)
    assert s["flightDeadKpa"] == approx(flight)
    assert s["liveKpa"] == approx(4.8)  # Table 6.2.3, stairs and exit ways
    dead = flight * 3.6 + (gamma * 0.15 + 1.0) * 2.4
    assert s["deadKn"] == approx(dead)
    assert s["totalFactoredKn"] == approx(1.2 * dead + 1.6 * 4.8 * 6.0)
    home = _run("planLoads.stairLoad", root, {"dwelling": True})["summary"]
    assert home["liveKpa"] == approx(2.0)


def test_stair_load_eurocodes_matches_the_worked_example(tmp_path):
    s = _run("planLoads.stairLoad", _root(tmp_path, "eurocodes"))["summary"]
    # γ = 25 kN/m³, G 250, R 150, t 150, finish 1.0: 4.373 + 1.875 + 1.0 = 7.248 kPa.
    assert s["flightDeadKpa"] == approx(7.248, abs=1e-3)


# ─────────────────────────────────────── zones ───────────────────────────────────────


def _plan(tmp_path: Path, pack: str = "bnbc2020") -> str:
    root = Path(_root(tmp_path, pack))
    (root / "05 Floor Plan").mkdir()
    plan = {
        "schema": "saengine.floorPlan/1",
        "grids": {
            "x": [{"label": "A", "position": 0}, {"label": "B", "position": 6000}],
            "y": [{"label": "1", "position": 0}, {"label": "2", "position": 5000}],
        },
        "stories": [
            {"id": "BASE", "name": "Base", "elevation": 0},
            {"id": "L1", "name": "Level 1", "elevation": 3200},
        ],
        "slabs": [
            {
                "id": "S1",
                "type": "S150",
                "story": "L1",
                "boundary": [
                    {"x": "A", "y": "1"},
                    {"x": "B", "y": "1"},
                    {"x": "B", "y": "2"},
                    {"x": "A", "y": "2"},
                ],
            }
        ],
    }
    (root / "05 Floor Plan" / "floor-plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return str(root)


def test_create_zone_geometry_coverage_and_occupancy(tmp_path):
    root = _plan(tmp_path)
    res = _run(
        "planPlanZones.createZone",
        root,
        {"boundaryMm": "0,7000;4000,7000;4000,4000;8000,4000;8000,0;0,0"},
    )
    s = res["summary"]
    assert s["areaM2"] == approx(44.0)
    assert s["perimeterM"] == approx(30.0)
    assert s["centroidXMm"] == approx(3454.545, abs=0.01)
    # On the 6 × 5 m slab: 6 × 4 + 4 × 1 = 28 m² of 44.
    assert s["slabCoverage"] == approx(28 / 44)
    assert s["liveKpa"] == approx(2.4)  # office, BNBC Table 6.2.3
    low = _run("planPlanZones.createZone", root, {"pressureKpa": 1.5})
    assert any("below the code minimum" in p for p in low["problems"])
    off = _run("planPlanZones.createZone", root, {"boundaryMm": "9000,9000;10000,9000;10000,10000"})
    assert any("no slab" in p for p in off["problems"])
    bad = _run("planPlanZones.createZone", root, {"boundaryMm": "0,0;1000,1000;1000,0;0,1000"})
    assert bad["problems"]


def test_compare_zones_against_the_code_minimum(tmp_path):
    res = _run("planPlanZones.compareZones", _root(tmp_path, "eurocodes"))
    # 90 × 2.4 + 60 × 3.83 = 445.8 kN, mean 2.972 kPa; office (cat. B) is 3.0 kPa.
    assert res["summary"]["totalResultantKn"] == approx(445.8)
    assert res["summary"]["areaWeightedMeanKpa"] == approx(2.972)
    assert res["summary"]["belowMinimum"] == 1
    project = _run("planPlanZones.compareZones", _plan(tmp_path / "p"), {"source": "project"})
    assert project["problems"]  # one slab: one zone


# ─────────────────────────────────────── self-weight and directions ───────────────────────────────────────


def test_self_weight_of_the_sample_frame(tmp_path):
    root = tmp_path / "Sample Frame"
    shutil.copytree(SAMPLE, root)
    res = _run("femLoads.selfWeight", str(root))
    assert res["problems"] == []
    s = res["summary"]
    assert s["elements"] > 0
    assert s["packConcreteKnM3"] == approx(23.43)
    total = sum(s[k] for k in ("columnsKn", "beamsKn", "wallsKn", "slabsKn"))
    assert s["estimatedSelfWeightKn"] == approx(total)
    assert s["modelSelfWeightKn"] >= s["estimatedSelfWeightKn"]
    plain = _run("femLoads.selfWeight", str(root), {"deductOverlap": False})["summary"]
    assert plain["estimatedSelfWeightKn"] == approx(s["modelSelfWeightKn"])


def _model() -> dict:
    return {
        "nodes": [
            {"id": 1, "coords": [0, 0, 3]},
            {"id": 2, "coords": [6, 0, 3]},
        ],
        "elements": [{"id": 10, "nodes": [1, 2], "type": "elasticBeamColumn"}],
        "load_patterns": [
            {"name": "D", "element_loads": [{"element_id": 10, "wx": 0, "wy": 0, "wz": -1000}]},
            {"name": "L", "element_loads": [{"element_id": 10, "wx": 0, "wy": 0, "wz": 500}]},
            {"name": "WX", "nodal_loads": [{"node_id": 1, "forces": [1000, 0, 0, 0, 0, 0]}]},
            {"name": "WY", "nodal_loads": [{"node_id": 1, "forces": [1000, 0, 0, 0, 0, 0]}]},
            {"name": "SD", "nodal_loads": [{"node_id": 2, "forces": [30, 0, -1000, 0, 0, 0]}]},
        ],
    }


def test_load_direction_audit():
    rows = {
        r["pattern"]: r for r in lc.audit_directions(_model(), {"D", "SD", "L"}, {"WX": 0, "WY": 1})
    }
    # A horizontal beam along X: local z is global +Z, so wz = -1000 is down.
    assert rows["D"]["netZ"] == approx(-1000.0)
    assert rows["D"]["status"] == "PASS"
    assert rows["L"]["status"] == "FAIL"  # pointing up
    assert rows["WX"]["status"] == "PASS"
    assert rows["WY"]["status"] == "FAIL"  # along X
    assert rows["SD"]["status"] == "WARN"  # 3 % sideways


def test_load_direction_check_feature(tmp_path):
    root = Path(_root(tmp_path, "bnbc2020"))
    (root / "08 FEM").mkdir()
    (root / "08 FEM" / "model.osmodel").write_text(json.dumps(_model()), encoding="utf-8")
    res = _run("femLoads.loadDirectionCheck", str(root))
    assert res["summary"]["status"] == "FAIL"
    assert res["summary"]["failedPatterns"] == 2
