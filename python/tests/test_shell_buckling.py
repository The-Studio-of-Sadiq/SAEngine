"""Batch Y: buckling of unstiffened steel cylinders by stress design (the pack's
``shellStructures.buckling``).

Known answer re-derived by hand: r 2000 mm, t 10 mm, l 6000 mm, fy 355 MPa, quality class B,
σx 80, σθ 10, τ 20 MPa. With both ends BC2 (Cθ = 1.0) the research's numbers reproduce
(interaction 1.05, fails); the research called this pair BC1-BC1, whose Cθ is 1.5 (the joint
then passes)."""

from __future__ import annotations

import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.design.steel import shell_buckling
from saengine.features import run

INPUT = {"r": 2000.0, "t": 10.0, "length": 6000.0, "fy": 355.0, "quality": "B",
             "sigma_x": 80.0, "sigma_theta": 10.0, "tau": 20.0}  # fmt: skip


@pytest.fixture
def eurocodes():
    with code_context.using(registry.load("eurocodes")) as pack:
        yield pack


def test_medium_cylinder_bc2(eurocodes):
    r = shell_buckling.check(top="BC2", bottom="BC2", **INPUT)
    assert r.omega == pytest.approx(42.43, abs=0.01)
    mer, hoop, shear = r.components
    assert mer.critical == pytest.approx(635.25, abs=0.01)
    assert mer.alpha == pytest.approx(0.337, abs=1e-3)
    assert mer.chi == pytest.approx(0.542, abs=1e-3)
    assert mer.resistance == pytest.approx(175.0, abs=0.2)
    assert mer.ratio == pytest.approx(0.457, abs=1e-3)
    assert hoop.critical == pytest.approx(22.77, abs=0.01)
    assert hoop.chi == pytest.approx(0.0417, abs=1e-4)
    assert hoop.ratio == pytest.approx(0.743, abs=2e-3)
    assert shear.critical == pytest.approx(120.9, abs=0.1)
    assert shear.chi == pytest.approx(0.383, abs=1e-3)
    assert shear.ratio == pytest.approx(0.280, abs=1e-3)
    assert r.interaction == pytest.approx(1.05, abs=0.005)
    assert not r.ok


def test_bc1_ends_stiffer_hoop(eurocodes):
    r = shell_buckling.check(top="BC1", bottom="BC1", **INPUT)
    hoop = r.components[1]
    assert hoop.critical == pytest.approx(1.5 * 22.77, abs=0.02)
    assert r.interaction < 1.0


def test_short_and_long_cylinders(eurocodes):
    short = shell_buckling.check(r=1000, t=10, length=150, fy=355, sigma_x=50)
    omega = 150 / 100
    assert short.components[0].note.startswith("short")
    cx = 1.36 - 1.83 / omega + 2.07 / omega**2
    assert short.components[0].critical == pytest.approx(0.605 * 210_000 * cx / 100)
    long = shell_buckling.check(r=500, t=5, length=200_000, fy=355, top="BC2", bottom="BC2")
    assert long.components[0].note.startswith("long")
    assert long.components[0].note.endswith("0.600")  # the floor of Cx


def test_tension_counts_as_zero(eurocodes):
    r = shell_buckling.check(top="BC2", bottom="BC2", **{**INPUT, "sigma_theta": -50.0})
    assert r.components[1].ratio == 0.0


def test_not_covered_on_the_default_pack():
    with (
        code_context.using(registry.load("bnbc2020")),
        pytest.raises(shell_buckling.ShellBucklingNotCovered),
    ):
        shell_buckling.check(top="BC2", bottom="BC2", **INPUT)
    out = run("femNonlinear.shellBuckling", None, {})
    assert out.get("problems")
