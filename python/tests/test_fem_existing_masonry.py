"""T22: the assessment of existing masonry piers (saengine.fem.existing_masonry).

Worked example (US pack, ASCE 41 type strengths): a pier L 2.0 m, heff 2.6 m, t 0.25 m, fixed at
both ends (α = 1), P = 180 kN, fm 4.5 MPa, in-place shear vt 0.45 MPa, diagonal tension fdt 0.30
MPa, κ = 1. An = 0.5 m², fa = 0.36 MPa; PL = 0.9 P = 162 kN, fa,L = 0.324 MPa; lower-bound
strengths × 1 / 1.3: fm 3.4615, fdt 0.23077 MPa. By hand:

- rocking 0.9 × 1 × 180 × 2.0 / 2.6 = 124.62 kN;
- bed-joint sliding vme = 0.75 (0.75 × 0.45 + 0.36) / 1.5 = 0.34875 MPa, × 0.5 m² = 174.38 kN;
- toe crushing 162 × (2.0 / 2.6) (1 - 0.324 / (0.7 × 3.4615)) = 124.62 × 0.86629 = 107.95 kN;
- diagonal tension 0.23077 × 0.5e6 × 0.76923 × √(1 + 0.324 / 0.23077) / 1e3 = 137.61 kN;
- toe crushing governs: V = 105 kN, utilisation 105 / 107.95 = 0.973; h / t = 10.4.

(The research's draft took the expected fm and P for toe crushing, 123 kN and 0.854; the
lower-bound strength and axial load of a force-controlled action are used here.)

Eurocode pack (EN 1998-3 Annex C type, mean over CF, KL1 CF 1.35): the same pier as a cantilever
(H0 = 2.6 m), N = 180 kN, fm 4.5, fvm0 0.20, τ0 0.15 MPa, V = 20 kN: fd = 3.3333, ν = 0.108,
flexure (2 × 180 / 5.2) (1 - 1.15 × 0.108) = 60.63 kN; e = 20 × 2.6 / 180 = 0.2889 m, D' =
min(D, 3 (1 - 0.2889)) = 2.0 m, fvd = min(0.20 / 1.35 + 0.4 × 0.18 / (2.0 × 0.25), 0.065 ×
3.3333) = min(0.2921, 0.2167) = 0.2167 MPa, shear 0.2167 × 2.0 × 0.25 × 1e3 = 108.33 kN;
diagonal cracking b = 1.3, τ0d = 0.15 / 1.35 / 1.5 = 0.07407, 500 (1.5 × 0.07407 / 1.3)
√(1 + 0.36 / 0.11111) = 88.00 kN.
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.fem import existing_masonry as em


def _using(pack_id: str):
    return code_context.using(registry.load(pack_id))


KAPPA_1 = SimpleNamespace(knowledgeLevel=None, knowledgeFactor=1.0, confidenceFactor=None)
PIER = em.Pier(length=2.0, height=2.6, thickness=0.25, axial=180.0, fixed=True)
MASONRY = em.Masonry(fm=4.5, shear=0.45, tension=0.30)


def test_us_worked_example():
    with _using("aci318-asce7-22"):
        a = em.assess(PIER, MASONRY, 105.0, existing=KAPPA_1, level="LS", drift=0.002)
    got = {m.id: m.strength for m in a.modes}
    assert got["rocking"] == pytest.approx(124.615, abs=0.01)
    assert got["sliding"] == pytest.approx(174.375, abs=0.01)
    assert got["toeCrushing"] == pytest.approx(107.95, abs=0.02)
    assert got["diagonalTension"] == pytest.approx(137.61, abs=0.05)
    assert a.governing.id == "toeCrushing"
    assert a.utilisation == pytest.approx(105 / 107.95, abs=1e-3)
    assert a.ok
    assert a.out_of_plane["ratio"] == pytest.approx(10.4)
    # LS drift: rocking 0.003 × heff / L = 0.0039, sliding 0.003.
    limits = {d["mode"]: d["limit"] for d in a.drift}
    assert limits["rocking"] == pytest.approx(0.0039)
    assert limits["sliding"] == pytest.approx(0.003)


def test_knowledge_factor_scales_every_mode():
    with _using("aci318-asce7-22"):
        a = em.assess(PIER, MASONRY, 105.0)  # the pack's default level: minimum, κ 0.75
    assert a.kappa == pytest.approx(0.75)
    toe = next(m for m in a.modes if m.id == "toeCrushing")
    assert toe.strength == pytest.approx(0.75 * 107.95, abs=0.02)
    assert not a.ok


def test_eurocode_worked_example():
    pier = em.Pier(length=2.0, height=2.6, thickness=0.25, axial=180.0)
    with _using("eurocodes"):
        a = em.assess(pier, em.Masonry(fm=4.5, shear=0.20, tension=0.15), 20.0, level="SD")
        limits = {d["mode"]: d["limit"] for d in em.drift_limits(pier, "SD")}
    got = {m.id: m.strength for m in a.modes}
    assert a.cf == pytest.approx(1.35)
    assert got["flexure"] == pytest.approx(60.63, abs=0.02)
    assert got["shear"] == pytest.approx(108.33, abs=0.02)
    assert got["diagonalCracking"] == pytest.approx(88.00, abs=0.05)
    assert a.governing.id == "flexure"
    # SD flexure drift 0.008 H0 / D = 0.0104.
    assert limits["flexure"] == pytest.approx(0.0104)
    assert a.out_of_plane["limit"] == 12


def test_confined_pier_adds_the_tie_columns():
    ties = em.TieColumns(count=2, width=0.25, depth=0.25, fc=20.0)
    pier = em.Pier(2.0, 2.6, 0.25, 180.0, fixed=True, ties=ties)
    with _using("bnbc2020"):
        found, notes = em.modes(pier, MASONRY)
    add = 0.17 * math.sqrt(20.0) * 2 * 0.25 * 0.25 * 1e3
    # The masonry over 1.5 m: bed-joint sliding at fa = 180 kN / 0.375 m².
    vme = 0.75 * (0.75 * 0.45 + 0.48) / 1.5
    sliding = next(m for m in found if m.id == "sliding")
    assert sliding.strength == pytest.approx(vme * 0.375e3 + add, rel=1e-6)
    assert "tie columns" in notes[0]


def test_not_covered_confined_and_out_of_plane_bands():
    ties = em.TieColumns(count=2, width=0.25, depth=0.25, fc=20.0)
    with _using("aci318-asce7-22"):
        with pytest.raises(em.NotCovered):
            em.modes(em.Pier(2.0, 2.6, 0.25, 180.0, ties=ties), MASONRY)
        # Top storey, S1 = 0.3 g: the middle band, 14; above 0.37 g: 9.
        assert em.out_of_plane(3.0, 0.25, "top", 0.3)["limit"] == 14
        assert em.out_of_plane(3.0, 0.25, "top", 0.5)["limit"] == 9
        assert not em.out_of_plane(3.0, 0.25, "top", 0.5)["ok"]


def test_no_compressed_length_has_no_shear():
    pier = em.Pier(length=1.0, height=2.6, thickness=0.25, axial=50.0)
    with _using("eurocodes"):
        found, _ = em.modes(pier, em.Masonry(fm=4.5, shear=0.2), demand=40.0, cf=1.0)
    assert next(m for m in found if m.id == "shear").strength == 0.0
