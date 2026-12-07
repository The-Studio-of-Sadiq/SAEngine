"""Hand-calculation tests for bolted end-plate moment connections (yield-line method)."""

from __future__ import annotations

import math

import pytest

from saengine.codes import context as code_context
from saengine.design import steel_connections as sc
from saengine.design import steel_design
from saengine.design.steel_proposal import SteelMaterial
from saengine.library.objects import Beam, EndPlateMomentConnection
from saengine.library.steel_sections import find

A36 = SteelMaterial("A36", 250, 400)
A992 = SteelMaterial("A992", 345, 450)


def _by_name(result: dict, name: str) -> dict:
    return next(c for c in result["checks"] if c["name"] == name)


def _names(result: dict) -> set[str]:
    return {c["name"] for c in result["checks"]}


def test_extended4_end_plate_moment_hand_calc() -> None:
    """Extended 4-bolt unstiffened end-plate moment connection (IPE 400 beam on HEB 300 column).

    Hand calculation (A992 beam, plate and column Fy = 345 MPa, M24 A490N bolts, tp = 25,
    bp = 220, g = 100, pfi = 45, pfo = 45, de = 40, Mu = 200 kN·m, Vu = 150 kN):
      IPE 400: d = 400, bf = 180, tw = 8.6, tf = 13.5, r = 21
      HEB 300: dc = 300, bcf = 300, twc = 11, tcf = 19, rc = 27
      h1 = 400 - 1.5 * 13.5 - 45 = 334.75 mm
      h0 = 400 - 0.5 * 13.5 + 45 = 438.25 mm -> sum(h) = 773.0 mm
      Bolt tension (no prying):
        Ab = pi * 24^2 / 4 = 452.39 mm^2, Pt = 0.75 * 780 * 452.39 = 264.65 kN
        phi Mnp = 2 * 264.65 * 773.0 / 1e3 = 409.15 kN·m
      End plate yield lines:
        s_p = 0.5 * sqrt(220 * 100) = 74.162 mm (pfi = 45 <= s_p)
        Yp = (220/2)*(334.75*(1/45 + 1/74.162) + 438.25/45 - 0.5)
             + (2/100)*(334.75*(45 + 74.162)) = 3128.81 mm
        phi_b Mpl = 0.90 * 345 * 25^2 * 3128.81 / 1e6 = 607.18 kN·m
      Column flange yield lines (unstiffened):
        s_c = 0.5 * sqrt(300 * 100) = 86.603 mm, c = 45 + 13.5 + 45 = 103.5 mm
        Yc = 150*(334.75/86.603 + 438.25/86.603)
             + 0.02*(334.75*(86.603 + 77.625) + 438.25*(86.603 + 25.875) + 0.5*103.5^2) + 50
           = 3581.37 mm
        phi_b Mcf = 0.90 * 345 * 19^2 * 3581.37 / 1e6 = 401.43 kN·m
      Compression bolt shear: 4 bolts, phi * Fnv * Ab = 0.75 * 414 * 452.39 / 1e3 = 140.47 kN
    """
    beam = find("IPE 400")
    col = find("HEB 300")
    c = EndPlateMomentConnection(
        configuration="extended4",
        boltGrade="A490N",
        boltDiameter=24,
        plateThickness=25,
        plateWidth=220,
        gauge=100,
        pfi=45,
        pfo=45,
        endDistance=40,
        flangeWeld="fillet",
        flangeWeldSize=10,
        webWeldSize=8,
        columnSection="HEB 300",
    )
    res = sc.check_end_plate_moment(c, beam, A992, None, [("M", 200e6, 150e3)], col, A992)
    assert _by_name(res, "bolt tension rupture (moment)")["capacity"] == pytest.approx(
        409.15, rel=0.01
    )
    assert _by_name(res, "end plate flexural yielding")["capacity"] == pytest.approx(
        607.18, rel=0.01
    )
    assert _by_name(res, "column flange flexural yielding")["capacity"] == pytest.approx(
        401.43, rel=0.01
    )
    assert _by_name(res, "compression-side bolt shear")["demand"] == pytest.approx(37.5, rel=0.01)
    assert _by_name(res, "compression-side bolt shear")["capacity"] == pytest.approx(
        140.47, rel=0.01
    )
    assert "column flange local bending" not in _names(res)
    assert "column panel zone shear" in _names(res)
    assert "column web local yielding" in _names(res)
    assert "column web crippling" in _names(res)
    assert res["ok"] is True


def test_stiffened_column_flange_increases_capacity_and_checks_stiffeners() -> None:
    beam = find("IPE 400")
    col = find("HEB 300")
    base = EndPlateMomentConnection(
        configuration="extended4",
        boltGrade="A490N",
        boltDiameter=24,
        plateThickness=25,
        plateWidth=220,
        gauge=100,
        pfi=45,
        pfo=45,
        endDistance=40,
        columnSection="HEB 300",
    )
    unstiff = sc.check_end_plate_moment(base, beam, A992, None, [("M", 200e6, 120e3)], col, A992)
    stiff = sc.check_end_plate_moment(
        base.model_copy(update={"columnStiffeners": True, "stiffenerThickness": 14}),
        beam,
        A992,
        None,
        [("M", 200e6, 120e3)],
        col,
        A992,
    )
    assert (
        _by_name(stiff, "column flange flexural yielding")["capacity"]
        > _by_name(unstiff, "column flange flexural yielding")["capacity"]
    )
    assert "stiffeners in tension" in _names(stiff)


def test_flush2_end_plate_moment_hand_calc() -> None:
    """Flush 2-bolt end-plate moment connection (IPE 400 beam on HEB 300 column).

    Hand calculation:
      h1 = 334.75 mm
      phi Mnp = 2 * 264.65 * 334.75 / 1e3 = 177.18 kN·m
      s_p = 74.162 mm
      Yp = 110 * (334.75 * (1/45 + 1/74.162) - 0.5) + 0.02 * 334.75 * (45 + 74.162) = 2057.53 mm
      phi_b Mpl = 0.90 * 345 * 25^2 * 2057.53 / 1e6 = 399.29 kN·m
      s_c = 86.603 mm
      Yc = 150 * (2 * 334.75 / 86.603) + 0.02 * (2 * 334.75 * 86.603) = 2319.14 mm
      phi_b Mcf = 0.90 * 345 * 19^2 * 2319.14 / 1e6 = 259.95 kN·m
      2 compression-side shear bolts -> 100 kN / 2 = 50 kN per bolt
    """
    beam = find("IPE 400")
    col = find("HEB 300")
    c = EndPlateMomentConnection(
        configuration="flush2",
        boltGrade="A490N",
        boltDiameter=24,
        plateThickness=25,
        plateWidth=220,
        gauge=100,
        pfi=45,
        columnSection="HEB 300",
    )
    res = sc.check_end_plate_moment(c, beam, A992, None, [("M", 120e6, 100e3)], col, A992)
    assert _by_name(res, "bolt tension rupture (moment)")["capacity"] == pytest.approx(
        177.18, rel=0.01
    )
    assert _by_name(res, "end plate flexural yielding")["capacity"] == pytest.approx(
        399.29, rel=0.01
    )
    assert _by_name(res, "column flange flexural yielding")["capacity"] == pytest.approx(
        259.95, rel=0.01
    )
    assert _by_name(res, "compression-side bolt shear")["demand"] == pytest.approx(50.0, rel=0.01)


def test_extended4_pfi_capped_at_s() -> None:
    """In extended4, if pfi > s = 0.5 * sqrt(bp * g), pfi is limited to s."""
    s = 0.5 * math.sqrt(220.0 * 100.0)
    yp_big, s_out = sc._end_plate_moment_yp("extended4", 220.0, 100.0, 120.0, 45.0, 260.0, 438.0)
    yp_at_s, _ = sc._end_plate_moment_yp("extended4", 220.0, 100.0, s, 45.0, 260.0, 438.0)
    assert s_out == pytest.approx(s)
    assert yp_big == pytest.approx(yp_at_s)


def test_end_plate_moment_dispatch_and_code_packs() -> None:
    from types import SimpleNamespace

    assert "endPlateMoment" not in sc.SIMPLE_KINDS

    stations = SimpleNamespace(
        combination="U",
        s=[0.0, 3.0],
        P=[0.0, 0.0],
        Mx=[150e6, -150e6],
        My=[0.0, 0.0],
        Vx=[0.0, 0.0],
        Vy=[100e3, -100e3],
    )
    mat = {
        "id": "A992",
        "name": "A992",
        "category": "steel",
        "steel": {"fy": 345.0, "fu": 450.0, "E": 200_000.0},
    }

    c = EndPlateMomentConnection()
    beam_type = Beam(
        id="B1",
        name="B1",
        material="A992",
        profile={
            "shape": "I",
            "overallDepth": 400,
            "overallWidth": 180,
            "webThickness": 8.6,
            "flangeThickness": 13.5,
            "filletRadius": 21,
        },
        connection=c,
    )
    out = steel_design.connection_results(beam_type, mat, {}, [stations], "beam")
    assert len(out) == 1
    assert out[0]["connection"] == "endPlateMoment"

    with pytest.raises(ValueError, match="beams"):
        steel_design.connection_results(beam_type, mat, {}, [stations], "column")

    beam = find("IPE 400")
    col = find("HEB 300")
    for pack_id in ("bnbc2020", "aci318-asce7-22", "eurocodes"):
        with code_context.using(pack_id):
            res = sc.check_end_plate_moment(
                c.model_copy(update={"columnSection": "HEB 300"}),
                beam,
                A992,
                None,
                [("U", 150e6, 100e3)],
                col,
                A992,
            )
            assert _by_name(res, "end plate flexural yielding")["ok"] is True
