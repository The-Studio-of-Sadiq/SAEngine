"""Hand-calculation tests: screwed timber joints by the limit state method (the Eurocodes
pack's ``timber.limitState.screws``)."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.design.timber import screws_limit_state as s
from saengine.library.objects import TimberScrewedJoint


@pytest.fixture
def ec():
    with code_context.using(registry.load("eurocodes")):
        yield


def test_steel_to_timber_worked_example(ec) -> None:
    """4 screws d = 6 (def = 6) in a row at a1 = 10 d, fu,k = 800 MPa, 6 mm steel plate (thick,
    ts >= d), C24 ρk = 350, t1 = 60, lef = 48 mm, not pre-drilled, kmod 0.80, γM 1.3:
      fh,k = 0.082 × 350 × 6^-0.3 = 16.77 MPa
      My,Rk = 0.3 × 800 × 6^2.6 = 25 317 N·mm
      fax,k = 0.52 × 6^-0.5 × 48^-0.1 × 350^0.8 = 15.63 MPa, kd = 0.75
      Fax,Rk = 0.75 × 15.63 × 6 × 48 = 3377 N, /4 = 844 N
      mode c 16.77 × 60 × 6 = 6036; mode d 6036 (√(2 + 4 × 25317 / (16.77 × 6 × 60²)) - 1)
      + 844 = 3078 + 844 = 3922; mode e 2.3 √(25317 × 16.77 × 6) + 844 = 4515 -> 3922 N
      n_ef = 4^0.85 = 3.249; Fv,Rd = 3.249 × 3922 × 0.80 / 1.3 = 7.84 kN (the research's
      value, reproduced)"""
    fh = s.embedment(350, 6.0, 0.0, False, False)
    my = s.yield_moment(800, 6.0)
    fax = s.withdrawal(6.0, 48.0, 350)
    fv, mode = s.shear_steel(6.0, 6.0, 60.0, fh, my, fax)
    nef, _ = s.effective_number(4, 60.0, 6.0)
    assert fh == pytest.approx(16.77, rel=1e-3)
    assert my == pytest.approx(25317, rel=1e-3)
    assert fax == pytest.approx(3377, rel=1e-3)
    assert fv == pytest.approx(3922, rel=1e-3)
    assert mode == "thick plate, mode d"
    assert nef == pytest.approx(3.249, rel=1e-3)
    assert nef * fv * 0.8 / 1.3 / 1e3 == pytest.approx(7.84, rel=1e-3)


def test_plate_between_thin_and_thick_is_interpolated(ec) -> None:
    fh = s.embedment(350, 6.0, 0.0, False, False)
    my = s.yield_moment(800, 6.0)
    fax = s.withdrawal(6.0, 48.0, 350)
    thin, _ = s.shear_steel(3.0, 6.0, 60.0, fh, my, fax)
    thick, _ = s.shear_steel(6.0, 6.0, 60.0, fh, my, fax)
    mid, how = s.shear_steel(4.5, 6.0, 60.0, fh, my, fax)
    assert mid == pytest.approx((thin + thick) / 2, rel=1e-9)
    assert "interpolated" in how
    assert thin < thick


def test_rope_effect_capped_and_timber_modes(ec) -> None:
    """Timber-to-timber, t1 = 30, t2 = 50, def = 6, fh = 16.77 (β = 1): mode b fh t2 d =
    5031 N; the rope effect Fax/4 is added to modes c-f only and capped at the Johansen part."""
    fh = s.embedment(350, 6.0, 0.0, False, False)
    my = s.yield_moment(400, 6.0)
    fv, mode = s.shear_timber(30.0, 50.0, 6.0, fh, fh, my, 0.0)
    huge, _ = s.shear_timber(30.0, 50.0, 6.0, fh, fh, my, 1e9)
    assert fv <= fh * 30 * 6 + 1e-9  # never above mode a
    assert huge <= min(fh * 30 * 6, fh * 50 * 6) + 1e-6 or huge <= 2 * fv + 1e-6
    assert mode.startswith("mode")


def test_bolt_rules_above_six_mm(ec) -> None:
    """def = 8.8 > 6: fh,0,k = 0.082 (1 - 0.01 × 8.8) × 350 = 26.17 MPa; at 90°, k90 = 1.35 +
    0.015 × 8.8 = 1.482 -> 17.66 MPa; n_ef = min(4, 4^0.9 (60 / (13 × 8.8))^0.25)."""
    f0 = s.embedment(350, 8.8, 0.0, False, False)
    f90 = s.embedment(350, 8.8, math.pi / 2, False, False)
    assert f0 == pytest.approx(26.17, rel=1e-3)
    assert f90 == pytest.approx(26.17 / 1.482, rel=1e-3)
    nef, _ = s.effective_number(4, 60.0, 8.8)
    assert nef == pytest.approx(min(4, 4**0.9 * (60 / (13 * 8.8)) ** 0.25), rel=1e-9)


def test_spacings_steel_plate_and_combined_check(ec) -> None:
    """d = 6 (>= 5), not pre-drilled, α = 0: a1 = (5 + 7) × 6 = 72 × 0.7 (steel) = 50.4 mm,
    a3,t = 15 × 6 = 90, a4,c = 30 mm."""
    rules = s.spacing_rules(6.0, 0.0, False, True)
    assert rules["a1"] == pytest.approx(50.4)
    assert rules["a3t"] == pytest.approx(90.0)
    joint = TimberScrewedJoint(
        count=4, diameter=6, rootDiameter=4.0, penetration=50, sideThickness=6,
        sideMaterial="steel", spacing=60, endDistance=100, edgeDistance=40, withdrawal=1.0,
    )  # fmt: skip
    st = SimpleNamespace(
        combination="U", s=[0.0, 3.0], P=[-5e3, -5e3], Vy=[0.0, 0.0], Vx=[0.0, 0.0]
    )
    rows, summary = s.check(joint, None, 350, False, [st], [(0.8, "medium, service class 1")])
    names = {r["name"] for r in rows}
    assert "Screw withdrawal" in names
    comb = next(r for r in rows if r["name"] == "Screws: axial and lateral combined")
    lat = rows[0]
    wd = next(r for r in rows if r["name"] == "Screw withdrawal")
    assert comb["demand"] == pytest.approx(
        (wd["demand"] / wd["capacity"]) ** 2 + (lat["demand"] / lat["capacity"]) ** 2, rel=1e-2
    )
    assert summary["FvRk"] > 0


def test_no_screw_values_means_not_covered() -> None:
    with code_context.using(registry.load("bnbc2020")):
        assert s.table() is None
