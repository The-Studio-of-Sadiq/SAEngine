"""Known-answer tests for US aluminium design (``lrfdBuckling`` method in ``aci318-asce7-22``).

Every expected value is hand-calculated in each test's docstring from the pack's SI formulas
(1 ksi = 6.895 MPa, E = 70 000 MPa, G = 26 000 MPa).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.codes.conformance import check_pack
from saengine.design import aluminium as al
from saengine.design.steel import members as sm
from saengine.design.steel.buckling_curves import critical_moment
from saengine.design.steel.lengths import MemberLengths
from saengine.design.steel.properties import chs, i_shape, rhs
from saengine.library.materials import Material
from saengine.library.objects import AluminiumJoint

PACK_ID = "aci318-asce7-22"


@pytest.fixture(autouse=True)
def _user_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SAENGINE_USER_DATA", str(tmp_path / "user"))
    registry.clear_cache()
    yield
    registry.clear_cache()


@pytest.fixture
def us():
    pack = registry.load(PACK_ID)
    with code_context.using(pack):
        yield pack


def _mat(alloy: str, welded: bool = False) -> Material:
    return Material.model_validate(
        {
            "id": "AL_US",
            "name": alloy,
            "category": "aluminium",
            "mechanical": {"E": 70000, "density": 2700},
            "aluminium": {"alloy": alloy, "welded": welded},
        }
    )


def _stations(
    p: float = 0.0,
    mx: float = 0.0,
    my: float = 0.0,
    vy: float = 0.0,
    length: float = 4.0,
    n: int = 5,
):
    s = np.linspace(0, length, n)
    return [
        sm.Stations(
            "ULS",
            s,
            np.full(n, p),
            np.full(n, mx),
            np.full(n, my),
            np.full(n, vy),
            np.zeros(n),
            [f"at {x:.2f} m" for x in s],
        )
    ]


def test_column_6061_t6_square_tube_inelastic_and_elastic(us):
    """Hand calculation for 6061-T6 square tube RHS 100x100x6:

    - Alloy 6061-T6 (artificiallyAged): Fcy = 240 MPa, E = 70 000 MPa.
    - Bc = 240 (1 + sqrt(240 / 15500)) = 269.864 MPa
    - Dc = (269.864 / 10) sqrt(269.864 / 70000) = 1.67559 MPa
    - Cc = 0.41 * 269.864 / 1.67559 = 66.03
    - Flat width b = 100 - 3*6 = 82 mm, b/t = 13.67 <= lam1 (20.95): Fc,loc = 240 MPa.
    - Cross-section capacity: phi_c * Fcy * Ag = 0.90 * 240 * Ag.
    - At kL/r = 60.0 (< Cc): Fc = 269.864 - 1.67559 * 60 = 169.33 MPa;
      phi_c * Pn = 0.90 * 169.33 * Ag / 1e3 [kN].
    - At kL/r = 90.0 (> Cc): Fc = pi^2 * 70000 / 90^2 = 85.293 MPa;
      phi_c * Pn = 0.90 * 85.293 * Ag / 1e3 [kN].
    """
    shape = rhs(100, 100, 6)
    mat = _mat("6061-T6")

    # kL/r = 60.0
    length_60 = 60.0 * shape.ry / 1e3
    checks, summary = al.check_member(
        shape, mat, _stations(p=200e3, length=length_60), MemberLengths.simple(length_60), "column"
    )
    by_name = {c["name"]: c for c in checks}
    expected_xs = 0.90 * 240.0 * shape.area / 1e3
    expected_60 = 0.90 * 169.33 * shape.area / 1e3
    assert by_name["Compression: cross-section"]["capacity"] == pytest.approx(expected_xs, rel=0.01)
    assert by_name["Compression: buckling"]["capacity"] == pytest.approx(expected_60, rel=0.01)
    assert summary["f0"] == 240.0 and summary["welded"] is False

    # kL/r = 90.0 (elastic)
    length_90 = 90.0 * shape.ry / 1e3
    checks_90, _ = al.check_member(
        shape, mat, _stations(p=100e3, length=length_90), MemberLengths.simple(length_90), "column"
    )
    by_name_90 = {c["name"]: c for c in checks_90}
    expected_90 = 0.90 * (math.pi**2 * 70000.0 / 90.0**2) * shape.area / 1e3
    assert by_name_90["Compression: buckling"]["capacity"] == pytest.approx(expected_90, rel=0.01)


def test_column_6061_t6_round_pipe(us):
    """Hand calculation for 6061-T6 round pipes:

    - Compact pipe CHS 100x6: Rb/t = (100 - 6) / 12 = 7.833 <= lam1 (27.76), so Fc,loc = 240 MPa.
      At kL/r = 60.0: Fc = 169.33 MPa, phi_c Pn = 0.90 * 169.33 * Ag / 1e3 [kN].
    - Slender pipe CHS 300x2: Rb/t = 74.5 > lam1, local buckling reduces cross-section compression
      below 0.90 * 240 * Ag / 1e3.
    """
    mat = _mat("6061-T6")
    compact = chs(100, 6)
    length_60 = 60.0 * compact.ry / 1e3
    checks, _ = al.check_member(
        compact,
        mat,
        _stations(p=150e3, length=length_60),
        MemberLengths.simple(length_60),
        "column",
    )
    by_name = {c["name"]: c for c in checks}
    assert by_name["Compression: cross-section"]["capacity"] == pytest.approx(
        0.90 * 240.0 * compact.area / 1e3, rel=0.01
    )
    assert by_name["Compression: buckling"]["capacity"] == pytest.approx(
        0.90 * 169.33 * compact.area / 1e3, rel=0.01
    )

    slender = chs(300, 2)
    checks_sl, _ = al.check_member(
        slender, mat, _stations(p=50e3, length=1.0), MemberLengths.simple(1.0), "column"
    )
    by_name_sl = {c["name"]: c for c in checks_sl}
    assert by_name_sl["Compression: cross-section"]["capacity"] < 0.90 * 240.0 * slender.area / 1e3


def test_beam_flexure_yielding_and_ltb(us):
    """Hand calculation for 6061-T6 I-shape 200x100x10x6 in major flexure:

    - Compact flange (b/tf = 4.7 <= 6.70) and web (h/tw = 30.0 <= 32.19).
    - Mny = min(Fcy * Zx, 1.5 * Fcy * Sx); phi_b * Mny = 0.90 * Mny / 1e6 [kN·m].
    - Lb = 4.0 m (uniform moment Cb = 1.0): lam_LT = pi * sqrt(E * Sx / Mcr) > Cc (66.03),
      elastic LTB governs with phi_b * Mcr / 1e6 [kN·m].
    - Lb = 1.5 m (uniform moment Cb = 1.0): lam_LT < Cc (66.03),
      inelastic LTB: Mnb = Mny * (1 - lam_LT / Cc) + (pi^2 E Sx / Cc^2) * (lam_LT / Cc).
    """
    shape = i_shape(200, 100, 10, 6, 0)
    mat = _mat("6061-T6")
    fcy = 240.0
    e, g = 70000.0, 26000.0
    mny = min(fcy * shape.zx, 1.5 * fcy * shape.sx)

    # Elastic LTB (Lb = 4.0 m)
    checks_el, summary = al.check_member(
        shape, mat, _stations(mx=-10e6, length=4.0), MemberLengths.simple(4.0), "beam"
    )
    by_el = {c["name"]: c for c in checks_el}
    assert summary["class"] == "compact"
    assert by_el["Flexure about x (major)"]["capacity"] == pytest.approx(0.90 * mny / 1e6, rel=0.01)
    mcr_4 = critical_moment(shape, e, g, 4000.0, 1.0)
    assert math.pi * math.sqrt(e * shape.sx / mcr_4) > 66.03
    assert by_el["Lateral-torsional buckling"]["capacity"] == pytest.approx(
        0.90 * mcr_4 / 1e6, rel=0.01
    )

    # Inelastic LTB (Lb = 1.5 m)
    checks_in, _ = al.check_member(
        shape, mat, _stations(mx=-10e6, length=1.5), MemberLengths.simple(1.5), "beam"
    )
    by_in = {c["name"]: c for c in checks_in}
    mcr_15 = critical_moment(shape, e, g, 1500.0, 1.0)
    lam_lt = math.pi * math.sqrt(e * shape.sx / mcr_15)
    bc = 240.0 * (1.0 + math.sqrt(240.0 / 15500.0))
    dc = (bc / 10.0) * math.sqrt(bc / e)
    cc = 0.41 * bc / dc
    assert lam_lt < cc
    me_cc = math.pi**2 * e * shape.sx / cc**2
    mnb_15 = mny * (1.0 - lam_lt / cc) + me_cc * (lam_lt / cc)
    assert by_in["Lateral-torsional buckling"]["capacity"] == pytest.approx(
        0.90 * mnb_15 / 1e6, rel=0.01
    )


def test_welded_member_uses_welded_strengths_and_non_aged_buckling(us):
    """Hand calculation for welded 6061-T6 square tube RHS 100x100x6 at kL/r = 60:

    - Welded strengths over whole section: Ftyw = 105 MPa, Fcyw = 105 MPa, Ftuw = 165 MPa.
    - Welded buckling class 'other' (Table B.4.1):
      Bcw = 105 (1 + sqrt(105 / 6895)) = 117.96 MPa
      Dcw = (117.96 / 20) sqrt(6 * 117.96 / 70000) = 0.5931 MPa
      Ccw = (2/3) * 117.96 / 0.5931 = 132.59
      At kL/r = 60.0 (lam1 = 21.85 < 60 < 132.59): Fc = 117.96 - 0.5931 * 60 = 82.37 MPa.
    - phi_c * Pn = 0.90 * 82.37 * Ag / 1e3 [kN].
    - Tension rupture: 0.75 * 165 * Ag = 123.75 * Ag vs yielding: 0.90 * 105 * Ag = 94.5 * Ag
      (welded yielding governs at 94.5 * Ag / 1e3 [kN]).
    """
    shape = rhs(100, 100, 6)
    mat = _mat("6061-T6", welded=True)
    length_60 = 60.0 * shape.ry / 1e3

    checks_c, summary = al.check_member(
        shape, mat, _stations(p=100e3, length=length_60), MemberLengths.simple(length_60), "column"
    )
    by_c = {c["name"]: c for c in checks_c}
    assert summary["f0"] == 105.0 and summary["fu"] == 165.0 and summary["welded"] is True
    assert by_c["Compression: buckling"]["capacity"] == pytest.approx(
        0.90 * 82.37 * shape.area / 1e3, rel=0.01
    )

    checks_t, _ = al.check_member(
        shape, mat, _stations(p=-100e3, length=length_60), MemberLengths.simple(length_60), "brace"
    )
    by_t = {c["name"]: c for c in checks_t}
    assert by_t["Tension"]["capacity"] == pytest.approx(0.90 * 105.0 * shape.area / 1e3, rel=0.01)


def test_tension_rupture_and_yielding(us):
    """Hand calculation for unwelded tension members (RHS 100x100x6):

    - 6061-T6 (Fty = 240, Ftu = 260 MPa): yielding = 0.90 * 240 * Ag = 216 * Ag,
      rupture = 0.75 * 260 * Ag = 195 * Ag -> rupture governs.
    - 5052-H32 (Fty = 160, Ftu = 215 MPa): yielding = 0.90 * 160 * Ag = 144 * Ag,
      rupture = 0.75 * 215 * Ag = 161.25 * Ag -> yielding governs.
    """
    shape = rhs(100, 100, 6)
    c6061, _ = al.check_member(
        shape, _mat("6061-T6"), _stations(p=-200e3, length=3.0), MemberLengths.simple(3.0), "brace"
    )
    assert {c["name"]: c for c in c6061}["Tension"]["capacity"] == pytest.approx(
        0.75 * 260.0 * shape.area / 1e3, rel=0.01
    )

    c5052, _ = al.check_member(
        shape, _mat("5052-H32"), _stations(p=-200e3, length=3.0), MemberLengths.simple(3.0), "brace"
    )
    assert {c["name"]: c for c in c5052}["Tension"]["capacity"] == pytest.approx(
        0.90 * 160.0 * shape.area / 1e3, rel=0.01
    )


def test_shear_stocky_slender_web_and_combined_h1(us):
    """Hand calculation for 6061-T6 shear buckling and H.1 combined interaction:

    - Stocky web I 200x100x10x6: h/tw = 180 / 6 = 30.0 <= lam1 (35.38),
      Fs = Fsy = 0.6 * 240 = 144 MPa, phi_v * Vn = 0.90 * 144 * (180 * 6) / 1e3 = 139.97 kN.
    - Slender web I 340x120x10x4: h/tw = 320 / 4 = 80.0 > lam2 (63.52),
      Fs = pi^2 * 70000 / (1.25 * 80)^2 = 69.09 MPa,
      phi_v * Vn = 0.90 * 69.09 * (320 * 4) / 1e3 = 79.59 kN.
    - Combined H.1: Pu / Pc + Mux / Mcx + Muy / Mcy linear sum, Mcx the lesser of the
      section's flexural strength and lateral-torsional buckling.
    """
    mat = _mat("6061-T6")
    stocky = i_shape(200, 100, 10, 6, 0)
    checks_st, _ = al.check_member(
        stocky, mat, _stations(vy=50e3, length=2.0), MemberLengths.simple(2.0), "beam"
    )
    assert {c["name"]: c for c in checks_st}["Shear along y (depth)"]["capacity"] == pytest.approx(
        139.97, rel=0.01
    )

    slender = i_shape(340, 120, 10, 4, 0)
    checks_sl, _ = al.check_member(
        slender, mat, _stations(vy=50e3, length=2.0), MemberLengths.simple(2.0), "beam"
    )
    shear_sl = {c["name"]: c for c in checks_sl}["Shear along y (depth)"]
    assert shear_sl["capacity"] == pytest.approx(79.59, rel=0.01)
    assert shear_sl["ok"] is True

    # Combined H.1 check
    tube = rhs(100, 100, 6)
    length_60 = 60.0 * tube.ry / 1e3
    checks_comb, _ = al.check_member(
        tube,
        mat,
        _stations(p=150e3, mx=5e6, my=3e6, length=length_60),
        MemberLengths.simple(length_60),
        "column",
    )
    by_comb = {c["name"]: c for c in checks_comb}
    pc = by_comb["Compression: buckling"]["capacity"]
    # Mcx of H.1 is the member's flexural strength: the lesser of the section and LTB.
    mcx = min(
        by_comb["Flexure about x (major)"]["capacity"],
        by_comb["Lateral-torsional buckling"]["capacity"],
    )
    mcy = by_comb["Flexure about y (minor)"]["capacity"]
    expected_u = 150.0 / pc + 5.0 / mcx + 3.0 / mcy
    assert by_comb["Axial force and flexure: member buckling"]["utilisation"] == pytest.approx(
        expected_u, abs=0.005
    )


def test_us_pack_bolted_and_welded_joints(us):
    """Hand calculation for ADM 2020 Chapter J bolted and welded joints:

    - Bolted: 4 x M12 2024-T4 (Fsu = 255 MPa, As = 0.75 * pi * 12^2 / 4 = 84.823 mm^2),
      1 shear plane, 6 mm 6061-T6 plate (Ftu = 260 MPa), e1 = 30 mm, p1 = 40 mm, d0 = 13.6 mm:
      bolt shear = 0.65 * 255 * 84.823 / 1e3 = 14.06 kN per bolt;
      bearing leff = min(30, 40 - 6.8, 24) = 24 mm -> 0.75 * 24 * 6 * 260 / 1e3 = 28.08 kN per bolt.
    - Welded: 5356 filler (Fsw = 115 MPa), throat a = 4 mm, length L = 200 mm, 6 mm 6061-T6 plate
      (Fsuw = 105 MPa):
      fillet weld = 0.75 * 115 * 4 * 200 / 1e3 = 69.0 kN;
      HAZ = 0.75 * 105 * 6 * 200 / 1e3 = 94.5 kN.
    - Welded: 4043 filler (Fsw = 80 MPa): fillet weld = 0.75 * 80 * 4 * 200 / 1e3 = 48.0 kN.
    """
    mat = _mat("6061-T6")
    st = _stations(p=-40e3, vy=10e3, length=3.0)
    bolted = al.joint_checks(AluminiumJoint(boltMaterial="2024-T4"), mat, st)
    assert [r["name"] for r in bolted] == ["Joint: bolt shear", "Joint: bearing on the aluminium"]
    assert bolted[0]["capacity"] == pytest.approx(14.06, rel=0.01)
    assert bolted[1]["capacity"] == pytest.approx(28.08, rel=0.01)

    welded_5356 = al.joint_checks(AluminiumJoint(kind="welded", filler="5356"), mat, st)
    assert [r["name"] for r in welded_5356] == [
        "Joint: fillet welds",
        "Joint: heat-affected zone at the weld",
    ]
    assert welded_5356[0]["capacity"] == pytest.approx(69.0, rel=0.01)
    assert welded_5356[1]["capacity"] == pytest.approx(94.5, rel=0.01)

    welded_4043 = al.joint_checks(AluminiumJoint(kind="welded", filler="4043"), mat, st)
    assert welded_4043[0]["capacity"] == pytest.approx(48.0, rel=0.01)


def test_pack_isolation_conformance_and_method_lines(us):
    """US pack conforms cleanly; bnbc2020 stays without aluminium; eurocodes keeps partialFactors."""
    findings = check_pack(us)
    assert [f for f in findings if f.level == "error"] == []
    lines = al.method_lines()
    assert len(lines) == 2
    assert "ADM 2020" in lines[0] and "ADM 2020" in lines[1]

    with code_context.using(registry.load("bnbc2020")):
        assert al.table() is None

    with code_context.using(registry.load("eurocodes")):
        assert al.table().method == "partialFactors"
