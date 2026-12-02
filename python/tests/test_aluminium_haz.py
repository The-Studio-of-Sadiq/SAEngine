"""Hand-calculation tests: welded aluminium members with part of the section in the heat-affected
zone (the material's ``hazAreaShare``, Awz / A)."""

from __future__ import annotations

import numpy as np
import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.design import aluminium as al
from saengine.design.steel import members as sm
from saengine.design.steel.lengths import MemberLengths
from saengine.design.steel.properties import rhs
from saengine.library.materials import Material


@pytest.fixture(autouse=True)
def _user_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SAENGINE_USER_DATA", str(tmp_path / "user"))
    registry.clear_cache()
    yield
    registry.clear_cache()


def _mat(alloy: str, welded: bool, share: float | None) -> Material:
    return Material.model_validate(
        {
            "id": "AL",
            "name": alloy,
            "category": "aluminium",
            "mechanical": {"E": 70000, "density": 2700},
            "aluminium": {"alloy": alloy, "welded": welded, "hazAreaShare": share},
        }
    )


def _stations(p: float, length: float, n: int = 5):
    s = np.linspace(0, length, n)
    zeros = np.zeros(n)
    return [
        sm.Stations(
            "ULS", s, np.full(n, p), zeros, zeros, zeros, zeros, [f"at {x:.2f} m" for x in s]
        )
    ]


def _run(mat: Material, p: float, kl_r: float = 60.0):
    shape = rhs(100, 100, 6)
    length = kl_r * shape.ry / 1e3
    checks, summary = al.check_member(
        shape, mat, _stations(p, length), MemberLengths.simple(length), "column"
    )
    return shape, {c["name"]: c for c in checks}, summary


def test_us_weighted_average_of_unwelded_and_welded_strengths() -> None:
    """6061-T6 RHS 100x100x6 at kL/r = 60, Awz / A = 0.25 (ADM weighted average):
    unwelded Fc = 169.33 MPa, welded (whole section) Fc = 82.37 MPa (the hand values of
    test_aluminium_adm) -> Fc = 0.75 × 169.33 + 0.25 × 82.37 = 147.59 MPa, φPn = 0.90 × 147.59
    Ag. Tension: φPny = 0.90 (0.75 × 240 + 0.25 × 105) Ag = 185.6 Ag, φPnu = 0.75 (0.75 × 260
    + 0.25 × 165) Ag = 177.2 Ag (governs)."""
    with code_context.using(registry.load("aci318-asce7-22")):
        shape, by, summary = _run(_mat("6061-T6", True, 0.25), 100e3)
        assert by["Compression: buckling"]["capacity"] == pytest.approx(
            0.90 * 147.59 * shape.area / 1e3, rel=0.01
        )
        assert summary["hazShare"] == 0.25
        assert "weighted average" in by["Flexure about x (major)"]["note"]
        _, by_t, _ = _run(_mat("6061-T6", True, 0.25), -100e3)
        assert by_t["Tension"]["capacity"] == pytest.approx(
            0.75 * (0.75 * 260 + 0.25 * 165) * shape.area / 1e3, rel=0.01
        )


def test_us_share_limits_match_unwelded_and_whole_section() -> None:
    with code_context.using(registry.load("aci318-asce7-22")):
        _, none_, _ = _run(_mat("6061-T6", False, None), 100e3)
        _, zero, s0 = _run(_mat("6061-T6", True, 0.0), 100e3)
        _, whole, _ = _run(_mat("6061-T6", True, None), 100e3)
        _, one, _ = _run(_mat("6061-T6", True, 1.0), 100e3)
        cap = "Compression: buckling"
        assert zero[cap]["capacity"] == none_[cap]["capacity"]
        assert s0["welded"] is False
        assert one[cap]["capacity"] == whole[cap]["capacity"] < none_[cap]["capacity"]


def test_ec_haz_area_in_axial_resistances() -> None:
    """EN AW-6082 T6 (t 5-15): f0 260, fu 310, ρo,haz 0.48, ρu,haz 0.60, γM1 1.1, γM2 1.25,
    Ahaz / A = 0.30: No,Rd = A × 260 (0.7 + 0.3 × 0.48) / 1.1 = 199.5 A; Nu,Rd = 0.9 A × 310
    (0.7 + 0.3 × 0.60) / 1.25 = 196.4 A (governs); bending with the whole section reduced."""
    with code_context.using(registry.load("eurocodes")):
        alloy = "EN AW-6082 T6 (t 5-15)"
        shape, by_t, summary = _run(_mat(alloy, True, 0.30), -100e3)
        assert by_t["Tension"]["capacity"] == pytest.approx(
            0.9 * 310 * 0.88 / 1.25 * shape.area / 1e3, rel=0.01
        )
        assert any("HAZ 30%" in e for e in summary["elements"])
        _, whole, _ = _run(_mat(alloy, True, None), -100e3)
        _, unwelded, _ = _run(_mat(alloy, False, None), -100e3)
        assert whole["Tension"]["capacity"] < by_t["Tension"]["capacity"]
        assert by_t["Tension"]["capacity"] < unwelded["Tension"]["capacity"]
