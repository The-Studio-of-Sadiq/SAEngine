"""Batch Y: ice on lattice towers (the pack's ``latticeTowers.ice``).

Known answers by hand: tz = 2.0 × 25 mm × (30 / 10.06)^0.10 = 55.8 mm at 30 m; the ice on a
100 mm member 900 × 9.80665 × π × 0.0558 × 0.1558 = 240 N/m; the height factor capped at 1.4."""

from __future__ import annotations

import math

import numpy as np
import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.library.shapes import TrussTower
from saengine.library.special_structures import LatticeTower
from saengine.special import common
from saengine.special import frame as fr
from saengine.special import towers as tw


@pytest.fixture
def us():
    with code_context.using(registry.load("aci318-asce7-22")) as pack:
        yield pack


def _tower(**changes) -> LatticeTower:
    data = {"id": "T1", "height": 30.0, "baseWidth": 4.0, "topWidth": 1.5, "panels": 6,
            "legType": "L", "bracingType": "B", "iceThickness": 25.0}  # fmt: skip
    data.update(changes)
    return LatticeTower.model_validate(data)


def _model(tower: LatticeTower):
    shape = TrussTower(height=tower.height * 1000, baseWidth=tower.baseWidth * 1000,
                       topWidth=tower.topWidth * 1000, panels=tower.panels, memberType="L",
                       bracingType="B")  # fmt: skip
    section = fr.Section(area=1e-3, iy=1e-6, iz=1e-6, j=1e-7, e=2e11, g=8e10, mass=10.0)
    types = {k: common.MemberType(k, None, None, section, 0.1, False, k) for k in ("L", "B")}
    frame = fr.Frame()
    kinds = []
    for m in shape.local().members:
        frame.member(m.start / 1000, m.end / 1000, section)
        kinds.append(m.type)
    levels = [z / 1000 for z in shape.levels()]
    corners = [[frame.node(np.array(c) / 1000) for c in shape.corners_at(z * 1000)] for z in levels]
    return shape, frame, kinds, types, corners


def test_design_thickness_and_weight(us):
    ice = us.table("latticeTowers").ice
    t = tw.ice_thickness(ice, 25.0, 30.0)
    assert t == pytest.approx(2.0 * 0.025 * (30 / 10.06) ** 0.10)
    assert t * 1000 == pytest.approx(55.8, abs=0.05)
    assert tw.ice_weight(ice, 0.1, t) == pytest.approx(900 * 9.80665 * math.pi * t * (0.1 + t))
    assert tw.ice_weight(ice, 0.1, t) == pytest.approx(240, abs=1.0)
    assert tw.ice_thickness(ice, 25.0, 1000.0) == pytest.approx(2.0 * 0.025 * 1.4)


def test_ice_cases_weight_and_combinations(us):
    tower = _tower()
    shape, frame, kinds, types, corners = _model(tower)
    notes: list[str] = []
    out = tw._ice_cases(tower, None, frame, kinds, types, shape, lambda z: 1.0,
                        tw._Coefficients(), [("W0", np.array([1.0, 0, 0]), False)], corners,
                        notes)  # fmt: skip
    expected = 0.0
    ice = us.table("latticeTowers").ice
    for k, (a, b, _) in enumerate(frame.members):
        z = (frame.nodes[a][2] + frame.nodes[b][2]) / 2
        expected += tw.ice_weight(ice, 0.1, tw.ice_thickness(ice, 25.0, z)) * frame.length(k)
    assert out["summary"]["weight"] == pytest.approx(expected / 1000, abs=0.01)
    assert out["combinations"] == [("1.2D + 1.0Di + 1.0Wi", {"D": 1.2, "Di": 1.0})]
    assert any("ice:" in n for n in notes)


def test_iced_members_catch_more_wind(us):
    tower = _tower()
    shape, _, _, types, _ = _model(tower)
    coefficients = tw._Coefficients()
    bare = tw.panel_winds(tower, shape, types, lambda z: 1.0, coefficients, False)
    iced = tw.panel_winds(tower, shape, types, lambda z: 1.0, coefficients, False,
                          extra=lambda z: 0.05)  # fmt: skip
    assert iced[0]["Af"] == pytest.approx(bare[0]["Af"] * 1.5, rel=1e-3)
    assert iced[0]["F"] > bare[0]["F"]


@pytest.mark.parametrize("pack_id", ["bnbc2020", "eurocodes"])
def test_ice_not_covered(pack_id):
    tower = _tower()
    with code_context.using(registry.load(pack_id)):
        shape, frame, kinds, types, corners = _model(tower)
        with pytest.raises(ValueError, match="ice is not covered"):
            tw._ice_cases(tower, None, frame, kinds, types, shape, lambda z: 1.0,
                          tw._Coefficients(), [], corners, [])  # fmt: skip
