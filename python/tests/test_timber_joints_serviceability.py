"""Batch Y: dowel-type timber joints by the yield limit equations, deflections and floor
vibration (the pack's ``timber.limitState.joints`` and ``serviceability``).

Known answers re-derived by hand: a double-shear bolted timber-to-timber joint (C24, M12 grade
4.6, t1 45 mm, t2 90 mm, service class 1, medium term) and a residential joist floor (4.2 m x
5.0 m, 45 x 220 mm C24 joists at 600 mm, (EI)b 1.5e4 N·m²/m, 45 kg/m²)."""

from __future__ import annotations

import math

import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.design.timber import dowel_joints, serviceability
from saengine.features import run


@pytest.fixture
def eurocodes():
    with code_context.using(registry.load("eurocodes")) as pack:
        yield pack


def test_double_shear_bolt(eurocodes):
    r = dowel_joints.check(
        config="timberDouble",
        fastener="bolt",
        d=12.0,
        fu=400.0,
        t1=45.0,
        t2=90.0,
        rho_k1=350.0,
        rho_k2=350.0,
        rho_m=420.0,
        service_class="1",
        duration="medium",
        f_ed=6500.0,
    )
    assert r.fh1 == pytest.approx(25.256, rel=1e-4)
    assert r.my == pytest.approx(76_746, rel=1e-3)
    assert r.modes["g"] == pytest.approx(13_638, rel=1e-3)
    assert r.modes["h"] == pytest.approx(13_638, rel=1e-3)
    assert r.modes["k"] == pytest.approx(7_840, rel=2e-3)
    assert r.governing == "j"
    assert r.fvrk == pytest.approx(6_420, rel=2e-3)
    assert r.fvrd == pytest.approx(7_903, rel=2e-3)
    assert r.utilisation == pytest.approx(0.823, abs=2e-3)
    assert r.kser == pytest.approx(4_491, rel=1e-3)
    assert r.ku == pytest.approx(2_994, rel=1e-3)
    assert r.kser_fin == pytest.approx(2_807, rel=1e-3)


def test_row_of_bolts_effective_number(eurocodes):
    # n 4 at a1 = 5 d along the grain: 4^0.9 (5/13)^0.25 = 2.711
    assert dowel_joints.effective_number(4, 60.0, 12.0, 0.0, "bolt") == pytest.approx(
        4**0.9 * (60 / 156) ** 0.25
    )
    # at 90 degrees to the grain all count; nails always n
    assert dowel_joints.effective_number(4, 60.0, 12.0, 90.0, "bolt") == pytest.approx(4)
    assert dowel_joints.effective_number(4, 60.0, 3.0, 0.0, "nail") == 4
    with pytest.raises(ValueError):
        dowel_joints.check(
            config="timberDouble", fastener="bolt", d=12, fu=400, t1=45, t2=90,
            rho_k1=350, rho_k2=350, rho_m=420, n_row=3,
        )  # fmt: skip


def test_steel_central_plate_and_angle(eurocodes):
    r = dowel_joints.check(
        config="steelCentral",
        fastener="dowel",
        d=12.0,
        fu=400.0,
        t1=60.0,
        t2=0.0,
        rho_k1=350.0,
        rho_k2=350.0,
        rho_m=420.0,
        alpha1=90.0,
    )
    k90 = 1.35 + 0.015 * 12
    fh = 0.082 * 0.88 * 350 / k90
    assert r.fh1 == pytest.approx(fh)
    my = 0.3 * 400 * 12**2.6
    assert r.modes["h"] == pytest.approx(2.3 * math.sqrt(my * fh * 12))
    assert r.kser == pytest.approx(2 * 420**1.5 * 12 / 23)


def test_floor_vibration_and_deflection(eurocodes):
    ei_l = 11_000 * 45 * 220**3 / 12 / 600  # N·mm²/mm = N·m²/m × 1e3 ... per mm width
    d = serviceability.deflection(span=4200, ei=ei_l, g=0.0, q=2.0e-3, psi2=0.3)
    assert d.w_q == pytest.approx(11.1, abs=0.05)
    assert d.rows[0].ratio == pytest.approx(0.791, abs=3e-3)
    v = serviceability.floor_vibration(
        span=4.2,
        width=5.0,
        ei_l=ei_l / 1000.0,
        ei_b=1.5e4,
        mass=45.0,
        joist_ei=11_000e6 * 45e-3 * 0.22**3 / 12,
        sharing=3,
    )
    assert v.f1 == pytest.approx(11.36, abs=0.01)
    assert v.n40 == pytest.approx(5.78, abs=0.01)
    assert v.v == pytest.approx(0.01352, abs=5e-5)
    assert v.v_lim == pytest.approx(0.01685, abs=5e-5)


def test_not_covered_without_the_group():
    with code_context.using(registry.load("bnbc2020")):
        with pytest.raises(ValueError):
            dowel_joints.joints_table()
        with pytest.raises(ValueError):
            serviceability.service_table()


def test_ribbon_feature_says_not_covered_on_the_default_pack():
    out = run("femDesignConnections.dowelledJoint", None, {})
    assert out.get("problems")


def test_bolt_spacings_and_end_edge_distances(eurocodes):
    """EN 1995-1-1 Table 8.4, an M12 bolt with the force along the grain (α = 0):

    - a1 = (4 + |cos 0|) 12 = 60 mm; a2 = 4 x 12 = 48 mm;
    - loaded end a3,t = max(7 x 12, 80) = 84 mm; unloaded end a3,c = max((1 + 6 sin 0) 12,
      4 x 12) = 48 mm;
    - loaded edge a4,t = max((2 + 2 sin 0) 12, 3 x 12) = 36 mm; unloaded edge a4,c = 3 x 12.

    At α = 90°: a1 = 4 x 12 = 48 mm, a4,t = (2 + 2) 12 = 48 mm."""
    least = dowel_joints.least_spacing
    assert least("a1", "bolt", 12.0, 0.0) == pytest.approx(60.0)
    assert least("a2", "bolt", 12.0, 0.0) == pytest.approx(48.0)
    assert least("a3t", "bolt", 12.0, 0.0) == pytest.approx(84.0)
    assert least("a3c", "bolt", 12.0, 0.0) == pytest.approx(48.0)
    assert least("a4t", "bolt", 12.0, 0.0) == pytest.approx(36.0)
    assert least("a4c", "bolt", 12.0, 0.0) == pytest.approx(36.0)
    assert least("a1", "bolt", 12.0, 90.0) == pytest.approx(48.0)
    assert least("a4t", "bolt", 12.0, 90.0) == pytest.approx(48.0)
    # Dowels (Table 8.5): a3,c = max(|sin α| max(7d, 80), 3d): at 90° with d = 8, 80 mm.
    assert least("a3c", "dowel", 8.0, 90.0) == pytest.approx(80.0)
    # Nails, not pre-drilled (Table 8.2): a1 = (5 + 7) 5 = 60 mm from d = 5, (5 + 5) 4 below.
    assert least("a1", "nail", 5.0, 0.0) == pytest.approx(60.0)
    assert least("a1", "nail", 4.0, 0.0) == pytest.approx(40.0)
    r = dowel_joints.check(
        config="timberDouble",
        fastener="bolt",
        d=12.0,
        fu=400.0,
        t1=45.0,
        t2=90.0,
        rho_k1=350.0,
        rho_k2=350.0,
        rho_m=420.0,
        n_row=2,
        rows=2,
        a1=60.0,
        a2=48.0,
        a3=70.0,
        a4=40.0,
        f_ed=6500.0,
    )
    by = {c["rule"]: c for c in r.spacing}
    assert by["a1"]["ok"] and by["a2"]["ok"] and by["a4c"]["ok"]
    assert not by["a3t"]["ok"] and by["a3t"]["required"] == pytest.approx(84.0)
    assert not any("not covered" in n for n in r.notes)
    # a1 = 50 < 60 mm fails; the end distance 90 >= 84 mm passes.
    fails = [
        c["rule"]
        for c in dowel_joints.spacing_checks(
            "bolt", 12.0, 0.0, {"a1": 50.0, "a3": 90.0}, end_loaded=True, edge_loaded=False
        )
        if not c["ok"]
    ]
    assert fails == ["a1"]
