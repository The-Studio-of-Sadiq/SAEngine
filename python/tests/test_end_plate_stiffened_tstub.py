"""Hand-calculation tests: thick-plate end plates (the no-prying factor), stiffened 4- and
8-bolt extended end plates, seismic end plates, and the T-stub component method of end plates
and column bases."""

from __future__ import annotations

import math

import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.design import steel_connections as sc
from saengine.design.steel import t_stub
from saengine.design.steel_proposal import SteelMaterial
from saengine.library.objects import ColumnBasePlate, EndPlateMomentConnection
from saengine.library.steel_sections import find, i_section

IN = 25.4
KIP_IN = 4448.222 * IN  # N·mm
A36 = SteelMaterial("A36", 36.0 * 6.894757, 400)
A992 = SteelMaterial("A992", 345, 450)
S275 = SteelMaterial("S275", 275, 430, 210_000)
S355 = SteelMaterial("S355", 355, 490, 210_000)


def _by_name(result: dict, name: str) -> dict:
    return next(c for c in result["checks"] if c["name"] == name)


def _w24x55():
    return i_section("W24x55", "W", 23.6 * IN, 7.01 * IN, 0.395 * IN, 0.505 * IN, 0.0)


def _research_4e(**update) -> EndPlateMomentConnection:
    c = EndPlateMomentConnection(
        configuration="extended4",
        boltGrade="A325N",
        boltDiameter=24,
        plateThickness=25.4,
        plateWidth=8 * IN,
        gauge=4 * IN,
        pfi=1.75 * IN,
        pfo=1.75 * IN,
        endDistance=1.5 * IN,
    )
    return c.model_copy(update=update)


def test_extended4_thick_plate_worked_example() -> None:
    """4E end plate, W24x55 beam, Mu = 3000 kip-in, bp = 8, g = 4, pfi = pfo = 1.75 in, Fyp =
    36 ksi (the design guide example the research adapted; arithmetic re-checked):
      h0 = 23.6 - 0.5 × 0.505 + 1.75 = 25.10 in, h1 = 23.6 - 1.5 × 0.505 - 1.75 = 21.09 in
      s = 0.5 √(8 × 4) = 2.828 in, pfi = 1.75 <= s
      Yp = 4 (21.09 (1/1.75 + 1/2.828) + 25.10 / 1.75 - 0.5) + 0.5 × 21.09 (1.75 + 2.828)
         = 181.7 in = 4615 mm
      thick plate: tp,req = √(1.11 × 3000 / (0.90 × 36 × 181.7)) = 0.752 in = 19.1 mm
      the check: 1.11 Mu = 3330 kip-in against φ Fyp tp² Yp = 0.9 × 36 × 1² × 181.7 = 5887
    """
    with code_context.using(registry.load("aci318-asce7-22")):
        r = sc.check_end_plate_moment(
            _research_4e(), _w24x55(), A992, A36, [("U", 3000 * KIP_IN, 50e3)]
        )
    row = _by_name(r, "end plate flexural yielding")
    assert "Yp = 4615 mm" in row["note"]
    assert "tp required = 19.1 mm" in row["note"]
    assert row["demand"] == pytest.approx(1.11 * 3000 * KIP_IN / 1e6, rel=1e-3)
    assert row["capacity"] == pytest.approx(0.9 * 36 * 181.7 * KIP_IN / 1e6, rel=2e-3)


def test_no_prying_factor_missing_means_not_covered(monkeypatch) -> None:
    data = sc.connection_data()
    monkeypatch.setattr(type(data), "endPlateNoPrying", None, raising=False)
    found = sc.connection_data()
    if found.endPlateNoPrying is not None:  # pydantic instance attribute: patch the instance
        monkeypatch.setattr(found, "endPlateNoPrying", None)
    r = sc.check_end_plate_moment(_research_4e(), _w24x55(), A992, A36, [("U", 300e6, 50e3)])
    assert not any(c["name"] == "end plate flexural yielding" for c in r["checks"])
    assert any("no-prying" in a or "no prying" in a for a in r["assumptions"])


def test_stiffened_4_bolt_yield_line() -> None:
    """4ES, de = 1.5 <= s = 2.828 in (same plate as the 4E example):
    Yp = bp/2 [h1 (1/pfi + 1/s) + h0 (1/pfo + 1/(2 de))] + 2/g [h1 (pfi + s) + h0 (de + pfo)]
       = 4 (21.09 × 0.9249 + 25.10 × 0.9048) + 0.5 (96.56 + 81.57) = 257.94 in
    (the research printed 1/(2 s) in the first bracket; the yield-line tables give 1/(2 de)).
    """
    h = [25.0975, 21.0925]
    yp, s, case = sc._end_plate_yp_stiffened("extended4Stiffened", 8, 4, 1.75, 1.75, 1.5, 0, h)
    assert case == "de <= s"
    assert s == pytest.approx(2.8284, rel=1e-4)
    assert yp == pytest.approx(257.94, rel=1e-4)


def test_stiffened_8_bolt_yield_line_de_beyond_s() -> None:
    """8ES, bp = 10, g = 5.5, pfi = pfo = 1.75, pb = 3.5, de = 4 > s = 3.708 in,
    h = 30, 26.5, 22, 18.5 in:
    Yp = 5 (30/3.708 + 26.5/1.75 + 22/1.75 + 18.5/3.708) + (2/5.5) (30 (3.708 + 0.875)
         + 26.5 (1.75 + 2.625) + 22 (1.75 + 0.875) + 18.5 (3.708 + 2.625) + 3.5²) + 5.5
       = 203.97 + 160.21 + 5.5 = 369.68 in
    """
    yp, _s, case = sc._end_plate_yp_stiffened(
        "extended8Stiffened", 10, 5.5, 1.75, 1.75, 4.0, 3.5, [30, 26.5, 22, 18.5]
    )
    assert case == "de > s"
    assert yp == pytest.approx(369.68, rel=1e-4)


def test_eight_bolt_rows_and_bolt_rupture() -> None:
    """8ES rows: h = d - tf/2 + pfo + pb, d - tf/2 + pfo, d - 1.5 tf - pfi, that - pb;
    φ Mnp = φ 2 Pt Σh over the four rows."""
    rows = sc._end_plate_rows("extended8Stiffened", 600, 20, 45, 45, 90)
    assert rows == pytest.approx([725.0, 635.0, 525.0, 435.0])
    beam = i_section("BEAM", "W", 600, 250, 12, 20, 0)
    c = EndPlateMomentConnection(
        configuration="extended8Stiffened", boltGrade="A325N", boltDiameter=24, plateWidth=280,
        gauge=140, pfi=45, pfo=45, boltPitch=90, endDistance=40, plateThickness=32,
    )  # fmt: skip
    with code_context.using(registry.load("aci318-asce7-22")):
        r = sc.check_end_plate_moment(c, beam, A992, A992, [("U", 900e6, 200e3)])
        pt, _ = sc.bolt_tension_capacity("A325N", 24)
    assert _by_name(r, "bolt tension rupture (moment)")["capacity"] == pytest.approx(
        2 * pt * sum(rows) / 1e6, rel=1e-3
    )
    assert _by_name(r, "compression-side bolt shear")["demand"] == pytest.approx(25.0, rel=1e-3)
    assert "extension stiffener thickness" in {k["name"] for k in r["checks"]}


def test_seismic_end_plate_uses_mf_and_prequalification_limits() -> None:
    """Seismic 4E: Mpr = Cpr Ry Fy Z, Cpr = min((Fy + Fu) / 2Fy, 1.2); Sh = min(d/2, 3 bf);
    Vu = 2 Mpr / Lh; Mf = Mpr + Vu Sh; the plate's demand 1.11 Mf with φd = 1.0."""
    beam = _w24x55()
    with code_context.using(registry.load("aci318-asce7-22")):
        c = _research_4e(seismic=True, hingeSpan=6000)
        r = sc.check_end_plate_moment(c, beam, A992, A36, [("U", 100e6, 50e3)])
        from saengine.design.steel import seismic as steel_seismic

        ry, _, _ = steel_seismic.expected_ratios(
            {"id": "A992", "name": "A992", "steel": {"fy": 345, "grade": "A992"}}, "I"
        )
    cpr = min((345 + 450) / (2 * 345), 1.2)
    mpr = cpr * ry * 345 * beam.Zx
    sh = min(beam.h / 2, 3 * beam.b)
    mf = mpr + 2 * mpr / 6000 * sh
    row = _by_name(r, "end plate flexural yielding")
    assert row["demand"] == pytest.approx(1.11 * mf / 1e6, rel=1e-3)
    assert "φb = 1" in row["note"]
    names = {k["name"] for k in r["checks"]}
    assert "prequalification tp (least)" in names and "prequalification bp (largest)" in names
    # d = 599 mm is within 349-1397 mm; tp = 25.4 within 12.7-57.2 mm
    assert _by_name(r, "prequalification d (least)")["ok"]


def test_t_stub_modes_hand_calc() -> None:
    """T-stub: leff = 200, tf = 20, fy = 275, m = 40, emin = 50, 2 bolts Ft,Rd = 203.3 kN,
    As = 353, Lb = 50 mm:
      Mpl = 0.25 × 200 × 20² × 275 = 5.5 kN·m; n = min(50, 1.25 × 40) = 50 mm
      Lb* = 8.8 × 40³ × 353 × 2 / (200 × 20³) = 248.5 mm >= Lb: prying
      mode 1 = 4 Mpl / m = 550 kN; mode 2 = (2 × 5.5e6 + 50 × 406.6e3) / 90 = 348.1 kN;
      mode 3 = 406.6 kN -> mode 2 governs"""
    with code_context.using(registry.load("eurocodes")):
        f, note = t_stub.t_stub(200, 200, 20, 275, 40, 50, 203.3e3, 2, 50, 353)
        f_np, note_np = t_stub.t_stub(200, 200, 20, 275, 40, 50, 203.3e3, 2, 400, 353)
    assert f == pytest.approx(348.1e3, rel=1e-3)
    assert note.startswith("mode 2")
    assert f_np == pytest.approx(2 * 5.5e6 / 40, rel=1e-6)  # no prying: 2 Mpl / m
    assert "no prying" in note_np


def test_eurocode_end_plate_by_components() -> None:
    beam = find("IPE 400")
    col = find("HEB 300")
    c = EndPlateMomentConnection(
        configuration="extended4", boltGrade="A490N", boltDiameter=24, plateThickness=20,
        plateWidth=200, gauge=110, pfi=50, pfo=50, endDistance=40, columnSection="HEB 300",
    )  # fmt: skip
    with code_context.using(registry.load("eurocodes")):
        r = sc.check_end_plate_moment(c, beam, S355, S275, [("U", 200e6, 150e3)], col, S355, 6000)
        flush = sc.check_end_plate_moment(
            c.model_copy(update={"configuration": "flush2"}), beam, S355, S275,
            [("U", 200e6, 150e3)], col, S355, 6000,
        )  # fmt: skip
        stiff = sc.check_end_plate_moment(
            c.model_copy(update={"configuration": "extended8Stiffened"}), beam, S355, S275,
            [("U", 200e6, 150e3)], col, S355, 6000,
        )  # fmt: skip
    mj = _by_name(r, "joint moment resistance Mj,Rd")
    assert 0 < mj["capacity"] < 400
    # Mj,Rd = Σ hr Ftr,Rd: the extension row alone already exceeds the flush plate's one row
    assert mj["capacity"] > _by_name(flush, "joint moment resistance Mj,Rd")["capacity"]
    cls = _by_name(r, "joint stiffness (rigid classification)")
    assert cls["flag"] is True and "semi-rigid" in cls["note"]
    assert "not covered" in stiff["checks"][0]["name"]
    # no yield-line rows under the component method
    assert not any(k["name"] == "end plate flexural yielding" for k in r["checks"])


def test_eurocode_base_plate_components() -> None:
    """HEB 300 on a 500 × 400 × 25 S275 plate, fck = 30 MPa, no spread (α = 1):
    fcd = 30 / 1.5 = 20, fjd = 2/3 × 20 = 13.33 MPa
    c = 25 √(275 / (3 × 13.33)) = 65.6 mm
    flange T-stub beff = 19 + 65.6 + 65.6 = 150.1, leff = min(300 + 131.1, 400) = 400 mm
    FC,Rd = 13.33 × 150.1 × 400 = 800.6 kN
    web strip (11 + 131.1) × (300 - 38 - 131.1) = 18 600 mm²
    Nj,Rd = 13.33 × (2 × 150.1 × 400 + 18 600) = 1849 kN"""
    col = find("HEB 300")
    b = ColumnBasePlate(length=500, width=400, thickness=25, concreteStrength=30, anchorDiameter=24)
    with code_context.using(registry.load("eurocodes")):
        k = t_stub.base_components(b, col, S275)
        r = sc.check_base_plate(b, col, S355, S275, [("U", 800e3, 50e3, 120e6)], column_length=4000)
    assert k["fjd"] == pytest.approx(13.333, rel=1e-3)
    assert k["c"] == pytest.approx(65.55, rel=1e-3)
    assert k["FC"] == pytest.approx(800.6e3, rel=2e-3)
    assert k["Nj"] == pytest.approx(1849e3, rel=2e-3)
    names = {x["name"] for x in r["checks"]}
    assert "base plate: moment resistance Mj,Rd" in names
    assert "plate bending (thickness)" not in names
    assert "bearing on the concrete" not in names
    mj = _by_name(r, "base plate: moment resistance Mj,Rd")
    # N = 800 kN, M = 120 kN·m: e = 150 > zC = 140.5 -> anchor row in tension
    assert "anchor row in tension" in mj["note"]
    assert math.isfinite(mj["capacity"])


def test_us_base_plate_research_example() -> None:
    """Large-moment base plate (design guide example the research adapted; arithmetic checked):
    W12x96, N = 22, B = 16 in, f'c = 4 ksi, A2/A1 = 1, rods 1.5 in from the edge (f = 9.5 in),
    Pu = 100 kip, Mu = 1200 kip-in, Fy = 36 ksi:
      fp,max = 0.65 × 0.85 × 4 = 2.21 ksi, q = 35.36 kip/in, e = 12 > ecrit = 9.59 in
      Y = 20.5 - √(20.5² - 2 × 100 × 21.5 / 35.36) = 3.219 in, m = 4.968 in
      tp,req = √(4 × 2.21 × 3.219 (4.968 - 1.610) / (0.9 × 36)) = 1.717 in (43.6 mm)"""
    col = i_section("W12x96", "W", 12.7 * IN, 12.2 * IN, 0.55 * IN, 0.9 * IN, 0.0)
    b = ColumnBasePlate(
        length=22 * IN, width=16 * IN, thickness=1.75 * IN, concreteStrength=4 * 6.894757,
        anchorEdge=1.5 * IN, anchors=4,
    )  # fmt: skip
    with code_context.using(registry.load("aci318-asce7-22")):
        tp, note = sc.base_plate_required_thickness(
            b, col, A36, 100 * 4448.222, 1200 * KIP_IN, axis="N"
        )
    assert tp / IN == pytest.approx(1.717, rel=3e-3)
    assert "compression side" in note
