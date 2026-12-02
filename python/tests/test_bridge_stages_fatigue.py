"""Batch Y: staged construction of prestressed girder bridges and the girders' fatigue
(:mod:`saengine.special.bridge_stages`, the pack's ``bridgeDesign.fatigue``).

Known answers: the research's fatigue example (Δf 42 MPa: γ 1.75 against 82.7 MPa gives 0.889;
λ 1.36 against 80 / 1.35 gives 0.963) through the generic utilisation, the transfer stress of
the precast girder by hand, and the fatigue truck's moment range on a simple span."""

from __future__ import annotations

import math

import numpy as np
import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.library.defaults import default_material_library
from saengine.library.special_structures import Bridge
from saengine.special import bridge_stages as bs
from saengine.special import bridges as br
from saengine.special import moving_loads as ml


def _bridge(**changes) -> Bridge:
    data = {
        "id": "BR1",
        "spans": [20.0],
        "carriageway": 7.5,
        "girders": 4,
        "girderSpacing": 2.5,
        "analysis": "lineGirder",
        "girder": {
            "depth": 1500,
            "webWidth": 400,
            "concrete": "C24.1",
            "rebar": "B420DWR",
            "bottomBars": 10,
            "bottomDiameter": 32,
        },
    }
    data.update(changes)
    return Bridge.model_validate(data)


def _psc(**changes) -> Bridge:
    girder = {
        "depth": 1500,
        "webWidth": 400,
        "concrete": "C24.1",
        "rebar": "B420DWR",
        "bottomBars": 4,
        "bottomDiameter": 16,
        "prestress": {"area": 2800, "depth": 1350},
    }
    return _bridge(girder=girder, stages={"slabAge": 28}, **changes)


def test_research_fatigue_utilisations():
    assert bs.fatigue_utilisation(42.0, 1.75, 82.7) == pytest.approx(0.889, abs=1e-3)
    assert bs.fatigue_utilisation(42.0, 1.60 * 0.85, 80.0 / 1.35) == pytest.approx(0.963, abs=1e-3)


def test_simple_moments():
    x = np.linspace(0, 30, 31)
    m = bs.simple_moments(x, [10.0, 20.0], 2.0)
    assert m[5] == pytest.approx(2 * 5 * 5 / 2)
    assert m[10] == pytest.approx(0.0)
    assert m[20] == pytest.approx(2 * 10 * 10 / 2)


def test_staged_rows_and_transfer_by_hand():
    bridge = _psc()
    mats = default_material_library()
    with code_context.using(registry.load("aci318-asce7-22")):
        found = br.check_bridge(bridge, mats)
        concrete = br._material(mats, "C24.1", "concrete")
        loads = bs.stage_loads(bridge, concrete)
    names = [r["name"] for r in found["stages"]]
    assert any(n.startswith("Transfer, compression") for n in names)
    assert any(n.startswith("Deck casting") for n in names)
    assert any("deck top" in n for n in names)
    # the composite-only stress rows are replaced by the staged ones
    assert not any(r["name"].startswith("Transfer") for r in found["rows"])
    # transfer tension at the top of the precast girder by hand, at midspan
    row = next(r for r in found["stages"] if r["name"].startswith("Transfer, tension"))
    x = float(row["name"].split("x = ")[1].split(" m")[0])
    m_own = loads["own"] * x * (20 - x) / 2 * 1e6
    hg, bw = 1300.0, 400.0
    a, s = bw * hg, bw * hg**2 / 6
    pi = 0.75 * 1860 * 2800 * (1 - 0.08)
    e = (1350 - 200) - hg / 2
    top = pi / a - pi * e / s + m_own / s
    assert row["demand"] == pytest.approx(max(-top, 0.0), abs=1e-3)


def test_continuity_later_uses_creep():
    bridge = _psc(spans=[20.0, 20.0], continuity="continuous")
    bridge = bridge.model_copy(
        update={"stages": bridge.stages.model_copy(update={"continuityAge": 60})}
    )
    with code_context.using(registry.load("aci318-asce7-22")):
        found = br.check_bridge(bridge, default_material_library())
    assert any("continuity at 60 days" in n for n in found["notes"])
    assert any("after creep" in r["name"] for r in found["stages"])


def test_fatigue_us_threshold():
    with code_context.using(registry.load("aci318-asce7-22")):
        found = br.check_bridge(_bridge(), default_material_library())
    (row,) = found["fatigue"]
    assert row["name"].startswith("Fatigue, bottom bars")
    assert "166" in row["note"]
    # the truck's moment range on the 20 m line, × the girder's share: positive and finite
    infl = ml.line_influence([20.0], br.LINE_STEP)
    group = ml.AxleGroup(np.array([0.0, 4.3, 13.3]), np.array([35.0, 145.0, 145.0]))
    hi = max(ml._vehicle_extremes(infl.x, infl.moment[s], [group])[0] for s in range(len(infl.x)))

    def il(a: float, x: float) -> float:  # simple span 20 m, moment at a for a unit load at x
        if x < 0 or x > 20:
            return 0.0
        return x * (20 - a) / 20 if x <= a else a * (20 - x) / 20

    brute = max(
        sum(
            p * il(a, front - sign * o) for p, o in zip([35, 145, 145], [0, 4.3, 13.3], strict=True)
        )
        for a in np.arange(0, 20.01, 0.5)
        for front in np.arange(-14, 34, 0.05)
        for sign in (1, -1)
    )
    assert hi == pytest.approx(brute, rel=0.01)
    assert 0 < row["demand"] < math.inf


def test_fatigue_eurocodes_needs_lambda():
    with code_context.using(registry.load("eurocodes")):
        found = br.check_bridge(_bridge(), default_material_library())
        assert found["fatigue"] == []
        assert any("λs is not given" in n for n in found["notes"])
        found = br.check_bridge(_bridge(fatigueLambda=1.2), default_material_library())
    (row,) = found["fatigue"]
    assert row["capacity"] == pytest.approx(162.5 / 1.15, abs=1e-3)


def test_fatigue_not_covered_on_default_pack():
    with code_context.using(registry.load("bnbc2020")):
        found = br.check_bridge(_bridge(), default_material_library())
    assert found["fatigue"] == []
    assert any("fatigue: not covered" in n for n in found["notes"])
