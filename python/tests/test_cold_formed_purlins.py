"""Cold-formed purlins and girts (:func:`saengine.design.steel.cold_formed.check_purlin`,
``coldFormed.purlin``): known-answer hand checks for US (AISI S100-16) and Eurocodes
(EN 1993-1-3) packs, lapped and continuous spans, wind uplift, web crippling, shear,
deflection, schedule, default-pack exclusion, and the ``design.purlinsGirts`` ribbon feature."""

from __future__ import annotations

import math

import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.design.steel import cold_formed
from saengine.design.steel.members import Steel, SteelDesignError
from saengine.design.steel.properties import lipped
from saengine.features import run as run_feature
from saengine.library.settings import default_project_settings

Z200 = lipped("Z", 200.0, 75.0, 20.0, 2.0, 3.0, "Z200x75x20x2.0")
C200 = lipped("C", 200.0, 75.0, 20.0, 2.0, 3.0, "C200x75x20x2.0")
STEEL = Steel(350.0, 450.0)


@pytest.fixture(autouse=True)
def _fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("SAENGINE_USER_DATA", str(tmp_path / "user"))
    registry.clear_cache()
    yield
    registry.clear_cache()


def _using(pack_id: str):
    return code_context.using(registry.load(pack_id))


def _by(rows: list[dict], name: str) -> dict:
    return next(r for r in rows if r["name"] == name)


def test_two_span_continuous_z200_purlin_us_hand_calc() -> None:
    """Hand calculation (US pack, AISI S100-16):

    Section: Z200x75x20x2.0 (r = 3 mm, Fy = 350 MPa, E = 203 000 MPa).
    2-span continuous purlin, L = 6.0 m (6000 mm), spacing = 1.5 m, 1 sag rod line (Lb = 3000 mm),
    through-fastened sheeting, bearing N = 100 mm, dead = 0.5 kPa, live = 0.6 kPa, uplift = 1.0 kPa.
    - Self-weight: A * 7850e-6 = mass [kg/m], w_self = mass * 9.80665e-3 [kN/m]
    - w_d = 0.5 * 1.5 + w_self; w_lr = 0.6 * 1.5 = 0.90 kN/m
    - Governing downward (1.2D + 1.6Lr): w_down = 1.2 w_d + 1.6 * 0.90
    - Governing uplift (0.9D + 1.0W): w_up = 1.0 * (1.0 * 1.5) - 0.9 w_d
    - Span gravity moment: M_span = (9/128) w_down L²
    - Interior support moment: M_sup = (1/8) w_down L²
    - Interior support reaction: R_int = 1.25 w_down L
    - Uplift R-factor (continuous Z): R = 0.70, phi_b = 0.90 -> M_cap_up = 0.90 * 0.70 * Se * Fy
    - Interior web crippling (Table G5-4 fastened): C=13, CR=0.23, CN=0.14, Ch=0.01, phi=0.90
      Pn = 13 t² Fy (1 - 0.23 √(r/t)) (1 + 0.14 √(N/t)) (1 - 0.01 √(h/t))
    - Combined bending + web crippling (H3.2-1): 0.91 P/Pn + M/Mnxo <= 1.33 * 0.90
    - Service deflection (L = 6000 mm): max(w_lr, w_wu) * L^4 / (185 E Ix) against L/180 = 33.33 mm
    """
    inp = cold_formed.PurlinInputs(
        span_m=6.0,
        spacing_m=1.5,
        spans=2,
        continuity="continuous",
        restraint="throughFastened",
        sag_rods=1,
        dead_kpa=0.5,
        live_kpa=0.6,
        wind_down_kpa=0.0,
        wind_uplift_kpa=1.0,
        bearing_length_mm=100.0,
    )
    with _using("aci318-asce7-22"):
        res = cold_formed.check_purlin(Z200, STEEL, inp)
        t_ = cold_formed.table()
        se, _ = cold_formed.effective_modulus(Z200, 350.0, t_, True)

        mass_per_m = Z200.area * 7850e-6
        w_self = mass_per_m * 9.80665e-3
        w_d = 0.5 * 1.5 + w_self
        w_lr = 0.6 * 1.5
        w_wu = 1.0 * 1.5
        w_down = 1.2 * w_d + 1.6 * w_lr
        w_up = w_wu - 0.9 * w_d
        span_mm = 6000.0

        rows = res["checks"]
        span_grav = _by(rows, "Purlin flexure in span (gravity)")
        assert span_grav["demand"] == pytest.approx(
            (9.0 / 128.0) * w_down * span_mm**2 / 1e6, abs=0.02
        )
        assert span_grav["capacity"] == pytest.approx(0.90 * se * 350.0 / 1e6, abs=0.02)

        sup_grav = _by(rows, "Purlin flexure at interior support (gravity)")
        assert sup_grav["demand"] == pytest.approx(0.125 * w_down * span_mm**2 / 1e6, abs=0.02)

        span_up = _by(rows, "Purlin flexure in span (wind uplift)")
        assert span_up["demand"] == pytest.approx((9.0 / 128.0) * w_up * span_mm**2 / 1e6, abs=0.02)
        assert span_up["capacity"] == pytest.approx(0.90 * 0.70 * se * 350.0 / 1e6, abs=0.02)

        d = Z200.dims
        t, r, h = d["t"], d["r"], d["web"]
        pn_int = (
            13.0
            * t**2
            * 350.0
            * (1.0 - 0.23 * math.sqrt(r / t))
            * (1.0 + 0.14 * math.sqrt(100.0 / t))
            * (1.0 - 0.01 * math.sqrt(h / t))
        )
        wc_int = _by(rows, "Web crippling at interior support")
        assert wc_int["demand"] == pytest.approx(1.25 * w_down * span_mm / 1e3, abs=0.02)
        assert wc_int["capacity"] == pytest.approx(0.90 * pn_int / 1e3, abs=0.02)

        comb = _by(rows, "Combined bending and web crippling at interior support")
        r_int = 1.25 * w_down * span_mm
        m_sup = 0.125 * w_down * span_mm**2
        lhs = 0.91 * (r_int / pn_int) + (m_sup / (se * 350.0))
        rhs = 1.33 * 0.90
        assert comb["utilisation"] == pytest.approx(lhs / rhs, abs=0.002)

        defl = _by(rows, "Serviceability deflection")
        expected_delta = max(w_lr, w_wu) * span_mm**4 / (185.0 * 203000.0 * Z200.ix)
        assert defl["demand"] == pytest.approx(expected_delta, abs=0.05)
        assert defl["capacity"] == pytest.approx(6000.0 / 180.0, abs=0.05)


def test_two_span_continuous_z200_purlin_eurocodes_hand_calc() -> None:
    """Hand calculation (Eurocodes pack, EN 1993-1-3):

    Same 2-span Z200x75x20x2.0 purlin:
    - Downward (1.35G + 1.5S): w_down = 1.35 w_d + 1.5 * 0.90
    - Uplift (1.0G + 1.5W): w_up = 1.5 * 1.5 - 1.0 w_d
    - Interior web crippling (Eq 6.18, α = 0.115):
      Rw,Rd = 0.115 t² √(fy E) (1 - 0.1 √(r/t)) (0.5 + √(0.02 la/t)) * 3.4 / γM1
    - Deflection limit: L / 200 = 30.0 mm
    """
    inp = cold_formed.PurlinInputs(span_m=6.0, spacing_m=1.5, spans=2, continuity="continuous")
    with _using("eurocodes"):
        res = cold_formed.check_purlin(Z200, STEEL, inp)
        mass_per_m = Z200.area * 7850e-6
        w_d = 0.5 * 1.5 + mass_per_m * 9.80665e-3
        w_down = 1.35 * w_d + 1.5 * 0.90
        d = Z200.dims
        t, r = d["t"], d["r"]
        rw_rd = (
            0.115
            * t**2
            * math.sqrt(350.0 * 210000.0)
            * (1.0 - 0.1 * math.sqrt(r / t))
            * (0.5 + math.sqrt(0.02 * 100.0 / t))
            * 3.4
        )
        wc_int = _by(res["checks"], "Web crippling at interior support")
        assert wc_int["demand"] == pytest.approx(1.25 * w_down * 6000.0 / 1e3, abs=0.02)
        assert wc_int["capacity"] == pytest.approx(rw_rd / 1e3, abs=0.02)
        defl = _by(res["checks"], "Serviceability deflection")
        assert defl["capacity"] == pytest.approx(6000.0 / 200.0, abs=0.05)


def test_lapped_purlin_doubles_support_and_checks_lap_end_plus_schedule() -> None:
    """2-span lapped purlin (lap = 600 mm -> a = 300 mm from interior support):
    - Interior support capacity is doubled compared to unlapped continuous.
    - Lap-end moment from continuous beam diagram: M(a) = -0.125 wL² + 0.625 wLa - 0.5 wa².
    - Schedule length per line = 2 * 6.0 + 0.6 = 12.6 m; 10 lines -> 126.0 m total.
    """
    common = {
        "span_m": 6.0,
        "spacing_m": 1.5,
        "spans": 2,
        "lap_length_mm": 600.0,
        "lines": 10,
        "mark": "P1",
    }
    with _using("aci318-asce7-22"):
        cont = cold_formed.check_purlin(
            Z200, STEEL, cold_formed.PurlinInputs(continuity="continuous", **common)
        )
        lapped_res = cold_formed.check_purlin(
            Z200, STEEL, cold_formed.PurlinInputs(continuity="lapped", **common)
        )

        cap_cont = _by(cont["checks"], "Web crippling at interior support")["capacity"]
        cap_lap = _by(lapped_res["checks"], "Web crippling at interior support")["capacity"]
        assert cap_lap == pytest.approx(2.0 * cap_cont, abs=0.02)

        w_d = 0.5 * 1.5 + Z200.area * 7850e-6 * 9.80665e-3
        w_down = 1.2 * w_d + 1.6 * 0.90
        l_mm, a_mm = 6000.0, 300.0
        m_lap = abs(
            -0.125 * w_down * l_mm**2 + 0.625 * w_down * l_mm * a_mm - 0.5 * w_down * a_mm**2
        )
        lap_row = _by(lapped_res["checks"], "Purlin flexure at lap end")
        assert lap_row["demand"] == pytest.approx(m_lap / 1e6, abs=0.02)

        sched = lapped_res["schedule"]
        assert sched["lapsPerLine"] == 1
        assert sched["lengthPerLineM"] == pytest.approx(12.6)
        assert sched["totalLengthM"] == pytest.approx(126.0)
        assert sched["totalMassKg"] == pytest.approx(Z200.area * 7850e-6 * 126.0, abs=0.5)


def test_three_span_standing_seam_girt_and_bnbc_exclusion() -> None:
    """3-span coefficients (0.08, 0.10, 1.10), standing-seam sag-rod uplift LTB, wall girt
    deflection divisor (L/120 US), and bnbc2020 exclusion + ribbon feature call."""
    with _using("aci318-asce7-22"):
        r3 = cold_formed.check_purlin(
            C200,
            STEEL,
            cold_formed.PurlinInputs(span_m=6.0, spacing_m=1.5, spans=3, continuity="continuous"),
        )
        w_d = 0.5 * 1.5 + C200.area * 7850e-6 * 9.80665e-3
        w_down = 1.2 * w_d + 1.6 * 0.90
        assert _by(r3["checks"], "Purlin flexure in span (gravity)")["demand"] == pytest.approx(
            0.08 * w_down * 6000.0**2 / 1e6, abs=0.02
        )
        assert _by(r3["checks"], "Purlin flexure at interior support (gravity)")[
            "demand"
        ] == pytest.approx(0.10 * w_down * 6000.0**2 / 1e6, abs=0.02)
        assert _by(r3["checks"], "Web crippling at interior support")["demand"] == pytest.approx(
            1.10 * w_down * 6000.0 / 1e3, abs=0.02
        )

        # Standing seam uses unbraced LTB with sag rod spacing under uplift
        ss_0 = cold_formed.check_purlin(
            C200,
            STEEL,
            cold_formed.PurlinInputs(
                span_m=6.0,
                spacing_m=1.5,
                spans=1,
                continuity="simple",
                restraint="standingSeam",
                sag_rods=0,
            ),
        )
        ss_2 = cold_formed.check_purlin(
            C200,
            STEEL,
            cold_formed.PurlinInputs(
                span_m=6.0,
                spacing_m=1.5,
                spans=1,
                continuity="simple",
                restraint="standingSeam",
                sag_rods=2,
            ),
        )
        cap_0 = _by(ss_0["checks"], "Purlin flexure in span (wind uplift)")["capacity"]
        cap_2 = _by(ss_2["checks"], "Purlin flexure in span (wind uplift)")["capacity"]
        assert cap_2 > cap_0

        girt = cold_formed.check_purlin(
            C200,
            STEEL,
            cold_formed.PurlinInputs(
                span_m=6.0,
                spacing_m=1.5,
                spans=2,
                continuity="continuous",
                role="girt",
                wind_down_kpa=0.8,
            ),
        )
        assert _by(girt["checks"], "Serviceability deflection")["capacity"] == pytest.approx(
            6000.0 / 120.0, abs=0.05
        )

    with _using("bnbc2020"), pytest.raises(SteelDesignError):
        cold_formed.check_purlin(Z200, STEEL, cold_formed.PurlinInputs(span_m=6.0, spacing_m=1.5))


def test_purlins_girts_ribbon_feature(tmp_path) -> None:
    """The design.purlinsGirts feature runs against the active pack and produces checks + schedule."""
    proj = tmp_path / "proj"
    (proj / "02 Project Settings").mkdir(parents=True)
    ps_us = default_project_settings("Shed", code_pack="aci318-asce7-22")
    settings_path = proj / "02 Project Settings" / "project-settings.json"
    settings_path.write_text(ps_us.model_dump_json(), encoding="utf-8")
    vals = {
        "role": "purlin",
        "profile": "Z",
        "depthMm": 200.0,
        "flangeMm": 75.0,
        "lipMm": 20.0,
        "thicknessMm": 2.0,
        "radiusMm": 3.0,
        "fyMpa": 350.0,
        "spanM": 6.0,
        "spacingM": 1.5,
        "spans": 2.0,
        "continuity": "lapped",
        "lapLengthMm": 600.0,
        "restraint": "throughFastened",
        "sagRods": "1",
        "deadKpa": 0.5,
        "liveKpa": 0.6,
        "windDownKpa": 0.0,
        "windUpliftKpa": 1.0,
        "bearingLengthMm": 100.0,
        "deflectionDivisor": 0.0,
        "lines": 8.0,
        "mark": "P1",
    }
    res = run_feature("design.purlinsGirts", proj, vals)
    assert len(res["tables"]) == 2
    assert res["tables"][0]["title"] == "Purlin / girt design checks"
    assert res["tables"][1]["rows"][0]["totalLengthM"] == pytest.approx(8.0 * 12.6)

    # bnbc2020 reports not covered without crashing
    ps_bnbc = default_project_settings("Shed", code_pack="bnbc2020")
    settings_path.write_text(ps_bnbc.model_dump_json(), encoding="utf-8")
    res_bnbc = run_feature("design.purlinsGirts", proj, vals)
    assert res_bnbc["summary"]["covered"] is False and res_bnbc["problems"]
