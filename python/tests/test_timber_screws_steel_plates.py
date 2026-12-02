"""Timber wood-screw joints and bolted joints with steel side plates: the default pack (the
permissible stress method, SAEngine practice values of its ``screws`` group and the bolt
tables' steel side plate factors) and the US pack (the yield limit equations of the reference
design value method)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.design import timber as T
from saengine.design.steel.members import Stations
from saengine.library.objects import TimberBoltedJoint, TimberScrewedJoint

IN = 25.4
LBF = 4.4482216
PSI = 0.00689476


@pytest.fixture(autouse=True)
def _user_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SAENGINE_USER_DATA", str(tmp_path / "user"))
    registry.clear_cache()
    yield
    registry.clear_cache()


@pytest.fixture
def bnbc():
    with code_context.using(registry.load("bnbc2020")):
        yield


@pytest.fixture
def us():
    with code_context.using(registry.load("aci318-asce7-22")):
        yield


def _axial(p: float, name: str = "D + L") -> Stations:
    s = np.array([0.0, 2.0])
    z = np.zeros_like(s)
    return Stations(name, s, np.full_like(s, p), z, z, z, z, ["", ""])


def _single_shear_modes(d, lm, ls, fem, fes, fyb, rd):
    """The six single-shear yield modes [lbf] (inches, psi), written out independently."""
    re, rt = fem / fes, lm / ls
    k1 = (math.sqrt(re + 2 * re**2 * (1 + rt + rt**2) + rt**2 * re**3) - re * (1 + rt)) / (1 + re)
    k2 = -1 + math.sqrt(2 * (1 + re) + 2 * fyb * (1 + 2 * re) * d**2 / (3 * fem * lm**2))
    k3 = -1 + math.sqrt(2 * (1 + re) / re + 2 * fyb * (2 + re) * d**2 / (3 * fem * ls**2))
    return {
        "Im": d * lm * fem / rd,
        "Is": d * ls * fes / rd,
        "II": k1 * d * ls * fes / rd,
        "IIIm": k2 * d * lm * fem / ((1 + 2 * re) * rd),
        "IIIs": k3 * d * ls * fem / ((2 + re) * rd),
        "IV": d**2 / rd * math.sqrt(2 * fem * fyb / (3 * (1 + re))),
    }


def test_screws_default_pack_wood_side(bnbc):
    """Eight 6 mm wood screws through a 25 mm wooden side plate, 50 mm penetration, group B
    timber (no species):

    - G = 0.00089 × 600 = 0.534; root diameter 0.72 × 6 = 4.32 mm (< 6.35 mm: small dowel),
      Fe = 16600 G^1.84 = 5233 psi; Rd = KD = 2.2 (D ≤ 4.32 mm); Fyb = 70 000 psi (root > 4.0 mm).
    - Modes [lbf]: Im 796.4, Is 398.2, II 270.6, IIIm 278.6, IIIs 158.0, IV 145.3: mode IV,
      Z = 145.3 lbf = 646.3 N; eight screws 5.17 kN (K2 = 1).
    - A 4 kN tension: utilisation 4 / 5.17 = 0.77.
    """
    section = T.Section(75, 150)
    timber = T.Timber.of("B")
    joint = TimberScrewedJoint(count=8, diameter=6, penetration=50, sideThickness=25)
    rows, summary = T.check_joint(joint, section, timber, [_axial(-4e3)], {})
    cap = rows[0]
    assert "mode IV" in cap["note"]
    assert summary["G"] == pytest.approx(0.534, abs=1e-3)
    fe = 16600 * 0.534**1.84
    z = min(_single_shear_modes(4.32 / IN, 50 / IN, 25 / IN, fe, fe, 70000, 2.2).values())
    assert z * LBF == pytest.approx(646.3, rel=2e-3)
    assert cap["capacity"] == pytest.approx(8 * z * LBF / 1e3, rel=2e-3)
    assert cap["utilisation"] == pytest.approx(4.0 / (8 * 0.6463), rel=5e-3)
    names = [r["name"] for r in rows]
    assert any(n.startswith("Wood screw penetration") for n in names)
    end = next(r for r in rows if r["name"].startswith("Screw end distance, tension"))
    assert end["demand"] == pytest.approx(15 * 6)  # 15 D, member in tension


def test_screws_default_pack_steel_side_and_penetration(bnbc):
    """The same screws through a 4 mm steel side plate (Fu 400 MPa): Fes = 1.5 × 400 MPa =
    87 023 psi; modes Im 796.4, Is 1059.5, II 337.7, IIIm 342.3, IIIs 201.9, IV 199.6 lbf: mode
    IV, Z = 887.7 N per screw. A 30 mm penetration is under 6 D = 36 mm: that row fails."""
    section = T.Section(75, 150)
    timber = T.Timber.of("B")
    joint = TimberScrewedJoint(
        count=8, diameter=6, penetration=50, sideThickness=4, sideMaterial="steel"
    )
    rows, _ = T.check_joint(joint, section, timber, [_axial(-4e3)], {})
    assert rows[0]["capacity"] == pytest.approx(8 * 887.7 / 1e3, rel=2e-3)
    short = TimberScrewedJoint(count=8, diameter=6, penetration=30, sideThickness=25)
    rows, _ = T.check_joint(short, section, timber, [_axial(-4e3)], {})
    pen = next(r for r in rows if r["name"].startswith("Wood screw penetration"))
    assert pen["demand"] == pytest.approx(36.0) and not pen["ok"]


def test_bolts_with_steel_side_plates_default_pack(bnbc):
    """Bolts with steel side plates: the permissible load along the grain × 1.25, across the
    grain unchanged (the pack's steelSideParallel and steelSidePerpendicular)."""
    timber = T.Timber.of("B")
    wood_par = T.bolt_capacity(timber.fc, timber.fcn, 75, 16, 0.0)
    steel_par = T.bolt_capacity(timber.fc, timber.fcn, 75, 16, 0.0, steel=True)
    assert steel_par == pytest.approx(1.25 * wood_par)
    wood_per = T.bolt_capacity(timber.fc, timber.fcn, 75, 16, math.pi / 2)
    steel_per = T.bolt_capacity(timber.fc, timber.fcn, 75, 16, math.pi / 2, steel=True)
    assert steel_per == pytest.approx(wood_per)
    joint = TimberBoltedJoint(
        diameter=16, count=4, mainThickness=75, sideThickness=8, sideMaterial="steel"
    )
    rows, summary = T.check_joint(joint, T.Section(75, 150), timber, [_axial(-10e3)], {})
    assert summary["sides"] == "steel"
    assert rows[0]["capacity"] == pytest.approx(4 * steel_par / 1e3, rel=1e-3)
    # the steel plates are not held to the wooden side member thickness
    assert not any(r["name"].startswith("Side member thickness") for r in rows)


def test_us_pack_screws_and_steel_side_plates(us):
    """Douglas Fir-Larch No.2 post (G = 0.50), eight 6 mm screws through a 4 mm steel plate
    (Fu 400 MPa), 50 mm penetration, parallel to the grain, CD = 1:

    - root 4.32 mm, Fe = 16600 × 0.5^1.84 = 4637 psi, Fes = 1.5 Fu = 87 023 psi, KD = 2.2,
      Fyb 70 000 psi;
    - modes Im 705.6, Is 1059.5, II 302.6, IIIm 305.9, IIIs 191.8, IV 188.5 lbf: mode IV,
      Z = 838.3 N, eight screws 6.71 kN.

    Bolts with steel side plates: the yield modes with Fes = 1.5 Fu (double shear).
    """
    from saengine.design.timber import reference as R
    from saengine.design.timber.members import Section

    class _Material:
        id = "DF2"

        def __init__(self, **timber):
            from saengine.library.materials import TimberProperties

            self.timber = TimberProperties(**timber)

    post = Section(140, 140)
    ref = R.Reference.of(_Material(species="Douglas Fir-Larch", referenceGrade="No.2"), post, 3000)
    joint = TimberScrewedJoint(
        count=8, diameter=6, penetration=50, sideThickness=4, sideMaterial="steel"
    )
    rows, summary = R.check_joint(joint, post, ref, [_axial(-5e3)], {"D + L": 1.0}, False)
    assert summary["mode"] == "IV"
    fe = 16600 * 0.5**1.84
    z = min(
        _single_shear_modes(4.32 / IN, 50 / IN, 4 / IN, fe, 1.5 * 400 / PSI, 70000, 2.2).values()
    )
    assert z * LBF == pytest.approx(838.3, rel=2e-3)
    assert rows[0]["capacity"] == pytest.approx(8 * z * LBF / 1e3, rel=2e-3)
    bolts = TimberBoltedJoint(
        diameter=16, count=4, rows=2, spacing=64, endDistance=112, sideThickness=8,
        sideMaterial="steel",
    )  # fmt: skip
    rows, summary = R.check_joint(bolts, post, ref, [_axial(-20e3)], {"D + L": 1.0}, False)
    assert "steel side plates" in rows[0]["name"]
    d, lm, ls = 16 / IN, 140 / IN, 8 / IN
    fem, fes = 11200 * 0.5, 1.5 * 400 / PSI
    re = fem / fes
    k3 = -1 + math.sqrt(2 * (1 + re) / re + 2 * 45000 * (2 + re) * d**2 / (3 * fem * ls**2))
    modes = {
        "Im": d * lm * fem / 4.0,
        "Is": 2 * d * ls * fes / 4.0,
        "IIIs": 2 * k3 * d * ls * fem / ((2 + re) * 3.2),
        "IV": 2 * d**2 / 3.2 * math.sqrt(2 * fem * 45000 / (3 * (1 + re))),
    }
    mode = min(modes, key=lambda m: modes[m])
    assert summary["mode"] == mode
    assert rows[0]["capacity"] == pytest.approx(
        4 * modes[mode] * LBF * summary["Cg"] * summary["CDelta"] / 1e3, rel=2e-3
    )
