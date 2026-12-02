"""T17: construction loads and shoring of the floors (saengine.fem.shoring).

Known answer, Grundy and Kabaila (1963) Table 1: three levels of shores, no reshores, a rigid
ground, equal floors, the slab's weight D only (no forms, no live load). By hand:

- floors 1 to 3 cast on shores to the ground: the slabs carry nothing, the shores 3D, 2D, 1D;
- strip floor 1: the 3D on the ground shores goes to floors 1-3, 1D each;
- cast floor 4: +1D shared by floors 1-3: 1.333D each; shores 0.333D, 0.667D, 1D;
- strip floor 2: its 0.333D leaves floor 1 (1.0D) and goes to floors 2-4: 1.444, 1.444, 0.111;
- cast floor 5: +0.333D on floors 2-4: 1.778, 1.778, 0.444;
- strip floor 3: 0.778D leaves floor 2 (1.0D), +0.259D on floors 3-5: 2.037, 0.704, 0.259;
- cast floor 6: +0.333D on floors 3-5: floor 3 carries 2.370D, the peak of the method (the
  paper gives 2.36);
- once every shore is out, each floor carries its own weight, 1.0D.

The strength check of floor 3 at that stage (ACI 209R hyperbolic gain t / (4 + 0.85 t) of the
US pack, D = 4.8 kPa, 28-day shear capacity 12 kPa, age 21 days): r = 21 / 21.85 = 0.96110;
capacity 12 √0.96110 = 11.764 kPa; demand 1.4 × 2.3704 × 4.8 = 15.929 kPa (1.4D governs);
ratio 1.354 (fails: the research's worked example rounds it to 16.0 / 11.8 = 1.36).
"""

from __future__ import annotations

import math

import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.fem import shoring


@pytest.fixture(autouse=True)
def _user_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SAENGINE_USER_DATA", str(tmp_path / "user"))
    registry.clear_cache()
    yield
    registry.clear_cache()


def _using(pack_id: str):
    return code_context.using(registry.load(pack_id))


def _gk(stiffness: str = "equal") -> shoring.Sequence:
    return shoring.sequence(
        shoring.Scheme(
            floors=6, cycle=7, shored=3, reshored=0, slab=4.8, formwork=0, live=0,
            stiffness=stiffness,
        )
    )  # fmt: skip


def test_grundy_kabaila_ratios():
    with _using("aci318-asce7-22"):
        seq = _gk()
    by = {(s.operation, s.floor): s for s in seq.stages}
    assert [round(by[("cast", 3)].shores[j][1] / 4.8, 3) for j in (1, 2, 3)] == [3.0, 2.0, 1.0]
    after = by[("strip", 1)].slab
    assert [round(after[k][0] / 4.8, 3) for k in (1, 2, 3)] == [1.0, 1.0, 1.0]
    s6 = by[("strip", 2)].slab
    assert [round(s6[k][0] / 4.8, 3) for k in (1, 2, 3, 4)] == [1.0, 1.444, 1.444, 0.111]
    s9 = by[("cast", 6)].slab
    assert s9[3][0] / 4.8 == pytest.approx(64 / 27, abs=1e-9)  # 2.370
    assert round(s9[4][0] / 4.8, 3) == 1.037 and round(s9[5][0] / 4.8, 3) == 0.593
    last = seq.stages[-1]
    assert not last.shores
    assert all(v[0] == pytest.approx(4.8) for v in last.slab.values())


def test_strength_check_of_the_peak_floor():
    with _using("aci318-asce7-22"):
        seq = _gk()
        found = shoring.check(seq, shoring.Capacity(shear=12.0, mechanical=0.08))
    row = next(r for r in found["rows"] if r["floor"] == 3 and r["operation"] == "cast 6")
    assert row["age"] == 21
    assert row["strength"] == pytest.approx(21 / 21.85, rel=1e-9)
    assert row["shearCapacity"] == pytest.approx(12 * math.sqrt(21 / 21.85), rel=1e-9)
    assert row["factored"] == pytest.approx(1.4 * 64 / 27 * 4.8, rel=1e-9)
    assert row["combination"] == "1.4D"
    assert row["shear"] == pytest.approx(1.354, abs=1e-3)
    assert not found["ok"]
    assert found["governing"]["floor"] == 3


def test_flexure_of_a_young_floor():
    # q = 0.1, k = 1/1.7, r = 0.5: (1 - 0.1/(1.7 × 0.5)) / (1 - 0.1/1.7) = 0.88235 / 0.94118
    assert shoring.flexure_share(0.5, 0.1, 1 / 1.7) == pytest.approx(0.9375, rel=1e-6)
    assert shoring.flexure_share(1.0, 0.1, 1 / 1.7) == pytest.approx(1.0)
    assert shoring.flexure_share(0.05, 0.1, 1 / 1.7) == 0.0


def test_reshores_go_in_snug_and_every_shore_comes_out():
    with _using("bnbc2020"):
        seq = shoring.sequence(
            shoring.Scheme(floors=5, cycle=7, shored=2, reshored=1, slab=5.0, formwork=0, live=0)
        )
    reshored = [s for s in seq.stages if s.operation == "strip and reshore"]
    assert reshored
    for s in reshored:
        assert s.shores[s.floor][0] == "reshore"
        assert s.shores[s.floor][1] == pytest.approx(0.0, abs=1e-12)
    assert not seq.stages[-1].shores
    assert all(v[0] == pytest.approx(5.0) for v in seq.stages[-1].slab.values())


def test_pack_loads_and_shores():
    with _using("eurocodes"):
        rule = shoring.required_rules()
        # 10 % of a 4.8 kPa slab is below the least 0.75 kN/m²; 10 % of 20 kPa is 2.0 > 1.5.
        assert shoring.construction_live(rule, 4.8) == pytest.approx(0.75)
        assert shoring.construction_live(rule, 20.0) == pytest.approx(1.5)
        assert shoring.factored(rule, 10.0, 2.0) == (pytest.approx(16.5), "1.35G + 1.5Q")
        seq = shoring.sequence(shoring.Scheme(floors=3, cycle=7, shored=2, reshored=0, slab=4.8))
        found = shoring.check(seq, shoring.Capacity(shore_load=10.0, shore_area=1.0))
    first = found["shores"][0]
    # Floor 1's ground shores when floor 2 is cast: two floors' slab and forms, one live load.
    assert first["force"] == pytest.approx(2 * (4.8 + 0.5) + 0.75)
    assert first["utilisation"] == pytest.approx(first["force"] / 10.0)
    with _using("bnbc2020"):
        assert shoring.construction_live(shoring.required_rules(), 4.8) == 2.4
