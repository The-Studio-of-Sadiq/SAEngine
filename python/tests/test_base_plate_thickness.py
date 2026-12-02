"""Hand-calculation tests for column base plate thickness checks (cantilever method)."""

from __future__ import annotations

import math

import pytest

from saengine.codes import context as code_context
from saengine.design import steel_connections as sc
from saengine.design.steel_proposal import SteelMaterial
from saengine.library.objects import ColumnBasePlate
from saengine.library.steel_sections import SteelSection, find

A36 = SteelMaterial("A36", 250, 400)
A992 = SteelMaterial("A992", 345, 450)


def _w250_column() -> SteelSection:
    return SteelSection(
        name="W250-test",
        family="IPE",
        shape="I",
        h=250.0,
        b=250.0,
        tw=9.0,
        tf=14.0,
        r=12.0,
        r2=0.0,
        A=8000.0,
        Ix=90e6,
        Iy=35e6,
        Sx=720e3,
        Sy=280e3,
        Zx=800e3,
        Zy=420e3,
        rx=106.0,
        ry=66.0,
        J=400e3,
        Cw=500e9,
        mass=62.8,
        cx=125.0,
        cy=125.0,
    )


def _by_name(result: dict, name: str) -> dict:
    return next(c for c in result["checks"] if c["name"] == name)


def test_concentric_i_column_cantilever_hand_calc() -> None:
    """Concentric compression on an I-section base plate.

    Hand calculation (default code pack):
      N = 450 mm, B = 350 mm, d = 250 mm, bf = 250 mm, Pu = 1000 kN, Fy = 250 MPa, fc = 25 MPa
      m = (450 - 0.95 * 250) / 2 = 106.25 mm
      n = (350 - 0.80 * 250) / 2 = 75.00 mm
      n' = sqrt(250 * 250) / 4 = 62.50 mm
      phi_c Pp = 0.60 * 0.80 * 25 * 450 * 350 = 1890 kN
      X = [4 * 250 * 250 / (250 + 250)^2] * (1000 / 1890) = 0.52910
      lambda = 2 * sqrt(X) / (1 + sqrt(1 - X)) = 0.86275 <= 1
      lambda * n' = 53.92 mm
      l = max(106.25, 75.00, 53.92) = 106.25 mm
      tp = l * sqrt(2 * Pu / (phi_b * Fy * B * N))
         = 106.25 * sqrt(2e6 / (0.90 * 250 * 350 * 450)) = 25.24 mm
    """
    col = _w250_column()
    c = ColumnBasePlate(length=450, width=350, thickness=26, concreteStrength=25)
    tp_req, note = sc.base_plate_required_thickness(c, col, A36, 1000e3, 0.0)
    assert tp_req == pytest.approx(25.241, rel=0.01)
    assert "l = 106.2" in note

    res = sc.check_base_plate(c, col, A992, A36, [("G", 1000e3, 0.0, 0.0)])
    chk = _by_name(res, "plate bending (thickness)")
    assert chk["demand"] == pytest.approx(25.24, rel=0.01)
    assert chk["capacity"] == pytest.approx(26.0)
    assert chk["ok"] is True
    assert not any("planned feature" in a for a in res["assumptions"])


def test_concentric_small_plate_lambda_n_prime_governs() -> None:
    """Small plate where the yield-line cantilever lambda * n' governs over m and n.

    Hand calculation:
      N = 300 mm, B = 300 mm, d = 250 mm, bf = 250 mm, Pu = 1000 kN, Fy = 250 MPa, fc = 25 MPa
      m = (300 - 0.95 * 250) / 2 = 31.25 mm
      n = (300 - 0.80 * 250) / 2 = 50.00 mm
      n' = 62.50 mm
      phi_c Pp = 0.60 * 0.80 * 25 * 300 * 300 = 1080 kN
      X = 1000 / 1080 = 0.92593 -> raw 2*sqrt(X)/(1+sqrt(1-X)) > 1 -> lambda = 1.0
      l = max(31.25, 50.00, 62.50) = 62.50 mm
      tp = 62.50 * sqrt(2e6 / (0.90 * 250 * 300 * 300)) = 19.64 mm
    """
    col = _w250_column()
    c = ColumnBasePlate(length=300, width=300, thickness=22, concreteStrength=25)
    tp_req, _ = sc.base_plate_required_thickness(c, col, A36, 1000e3, 0.0)
    assert tp_req == pytest.approx(19.642, rel=0.01)


def test_moment_base_small_and_large_eccentricity() -> None:
    """Base plate under axial compression and moment (small and large eccentricity).

    Small eccentricity (about N, N = 450, B = 350, Pu = 1000 kN, Mu = 40 kN·m):
      q_max = 1890 kN / 450 mm = 4200 N/mm, e = 40 mm <= e_crit = 105.95 mm
      Y = 450 - 2 * 40 = 370 mm >= m = 106.25 mm
      fp = 1000e3 / (350 * 370) = 7.722 MPa
      tp_N = 106.25 * sqrt(2 * 7.722 / (0.90 * 250)) = 27.84 mm

    Large eccentricity (about N, N = 500, B = 350, f = 210 mm, Pu = 250 kN, Mu = 110 kN·m):
      phi_c Pp = 0.60 * 0.80 * 25 * 500 * 350 = 2100 kN -> fp_max = 12.0 MPa, q_max = 4200 N/mm
      e = 440 mm > e_crit = 220.24 mm
      lever = 210 + 250 = 460 mm, need = sqrt(2 * 250e3 * (440 + 210) / 4200) = 278.17 mm
      Y = 460 - sqrt(460^2 - 278.17^2) = 93.64 mm < m = 131.25 mm
      Tu = 4200 * 93.64 - 250e3 = 143.29 kN
      Compression side: tp_c = sqrt(4 * 12.0 * 93.64 * (131.25 - 93.64/2) / (0.90 * 250)) = 41.07 mm
      Tension side: x = 210 - 250/2 + 14/2 = 92.0 mm,
                    tp_t = sqrt(4 * 143.29e3 * 92 / (0.90 * 250 * 350)) = 25.88 mm
    """
    col = _w250_column()
    c_small = ColumnBasePlate(length=450, width=350, thickness=30, concreteStrength=25)
    tp_small, _ = sc.base_plate_required_thickness(c_small, col, A36, 1000e3, 40e6, axis="N")
    assert tp_small == pytest.approx(27.84, rel=0.01)

    c_large = ColumnBasePlate(
        length=500, width=350, thickness=42, anchorEdge=40, concreteStrength=25
    )
    tp_large, note_large = sc.base_plate_required_thickness(
        c_large, col, A36, 250e3, 110e6, axis="N"
    )
    assert tp_large == pytest.approx(41.07, rel=0.01)
    assert "compression side" in note_large

    # Pure uplift / tension-side bending check:
    # Tu = 100 kN on outer rod row (total uplift = 200 kN across two rows -> 100 kN per row)
    # x = 210 - 125 + 7 = 92 mm -> tp_t = sqrt(4 * 100e3 * 92 / (0.90 * 250 * 350)) = 21.62 mm
    tp_uplift, note_uplift = sc.base_plate_required_thickness(
        c_large, col, A36, -200e3, 0.0, axis="N"
    )
    assert tp_uplift == pytest.approx(21.62, rel=0.01)
    assert "tension side" in note_uplift


def test_hss_base_plate_cantilever_factors() -> None:
    """Rectangular HSS (0.95 d, 0.95 b) and round HSS (0.80 D) cantilever factors.

    Hand calculation:
      SHS 200x200x8 on N = 350, B = 350, Pu = 600 kN, Fy = 250:
        m = n = (350 - 0.95 * 200) / 2 = 80.0 mm
        tp = 80.0 * sqrt(2 * 600e3 / (0.90 * 250 * 350 * 350)) = 16.68 mm
      CHS 219.1x8 on N = 350, B = 350, Pu = 600 kN, Fy = 250:
        m = n = (350 - 0.80 * 219.1) / 2 = 87.36 mm
        tp = 87.36 * sqrt(2 * 600e3 / (0.90 * 250 * 350 * 350)) = 18.21 mm
    """
    shs = find("SHS 200x200x8")
    chs = find("CHS 219.1x8")
    c = ColumnBasePlate(length=350, width=350, thickness=20, concreteStrength=25)
    tp_shs, _ = sc.base_plate_required_thickness(c, shs, A36, 600e3, 0.0)
    tp_chs, _ = sc.base_plate_required_thickness(c, chs, A36, 600e3, 0.0)
    assert tp_shs == pytest.approx(16.68, rel=0.01)
    assert tp_chs == pytest.approx(18.21, rel=0.01)


@pytest.mark.parametrize("pack_id", ["bnbc2020", "aci318-asce7-22", "eurocodes"])
def test_base_plate_thickness_across_code_packs(pack_id: str) -> None:
    col = _w250_column()
    c = ColumnBasePlate(length=450, width=350, thickness=28, concreteStrength=25)
    with code_context.using(pack_id):
        res = sc.check_base_plate(c, col, A992, A36, [("C", 1000e3, 20e3, 0.0)])
        chk = _by_name(res, "plate bending (thickness)")
        assert chk["ok"] is True
        assert math.isfinite(chk["demand"]) and chk["demand"] > 0
