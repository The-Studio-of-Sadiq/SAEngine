"""1D equivalent-linear site response (soil part): known answers for the column, the curves and
the frequency-domain transfer functions, then a short end-to-end run through the RPC handler."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from saengine.rpc import handlers
from saengine.soil import site_response as sr


def _layer(vs: float, thickness: float, gamma: float = 18.0, index: int = 0) -> sr.Sublayer:
    rho = gamma * 1000.0 / sr.G
    return sr.Sublayer(
        index=index,
        layer_index=0,
        top=index * thickness,
        bottom=(index + 1) * thickness,
        thickness=thickness,
        soil_type="sand",
        behaviour="granular",
        unit_weight=gamma,
        density=rho,
        vs_max=vs,
        g_max_kpa=rho * vs**2 / 1000.0,
        pi=None,
        ocr=1.0,
        sigma_m_kpa=100.0,
        vs_source="test",
    )


def test_uniform_layer_on_rigid_base_resonance() -> None:
    """A uniform layer H = 20 m, Vs = 200 m/s, ξ = 5 % on a rigid base.

    Hand calculation (Kramer 1996, Eq 7.13): H(f) = 1 / cos(k* H), k* = ω / Vs*,
    Vs* = Vs (√(1 - ξ²) + i ξ). The first mode is at f1 = Vs / (4 H) = 200 / 80 = 2.5 Hz, where
    |H| ≈ 1 / (ξ π/2) = 1 / (0.05 × 1.5708) = 12.73 (the small-damping estimate).
    Ten sublayers of 2 m give the same answer as one layer of 20 m.
    """
    subs = [_layer(200.0, 2.0, index=i) for i in range(10)]
    freqs = np.linspace(0.5, 4.0, 701)
    bedrock = {"vs": 1000.0, "density": 2200.0, "damping": 0.01}
    h_surf, _, _, _ = sr.transfer_functions(
        subs, np.ones(10), np.full(10, 0.05), bedrock, freqs, rigid_base=True
    )
    amp = np.abs(h_surf)
    f_peak = float(freqs[int(np.argmax(amp))])
    assert f_peak == pytest.approx(2.5, abs=0.01)
    assert float(amp.max()) == pytest.approx(1.0 / (0.05 * math.pi / 2.0), rel=0.02)
    vs_star = 200.0 * (math.sqrt(1 - 0.05**2) + 0.05j)
    exact = abs(1.0 / np.cos(2 * math.pi * 2.5 / vs_star * 20.0))
    assert float(np.interp(2.5, freqs, amp)) == pytest.approx(exact, rel=1e-6)


def test_elastic_rock_resonance_is_one_over_impedance_ratio() -> None:
    """An almost undamped layer on elastic rock: |H(f1)| = 1 / I, I = ρs Vs / (ρr Vr).

    ρs = 18000/9.80665 = 1835.5 kg/m³, Vs = 200 m/s; ρr = 2200 kg/m³, Vr = 800 m/s:
    I = 1835.5 × 200 / (2200 × 800) = 0.20858, so |H(2.5 Hz)| = 4.794 (Kramer Eq 7.23).
    """
    subs = [_layer(200.0, 20.0)]
    bedrock = {"vs": 800.0, "density": 2200.0, "damping": 1e-6}
    h_surf, _, _, _ = sr.transfer_functions(
        subs, np.ones(1), np.full(1, 1e-6), bedrock, np.array([0.01, 2.5])
    )
    ratio = (18000.0 / 9.80665) * 200.0 / (2200.0 * 800.0)
    assert abs(h_surf[1]) == pytest.approx(1.0 / ratio, rel=1e-3)
    assert abs(h_surf[0]) == pytest.approx(1.0, abs=1e-3)  # rigid-body motion at low frequency


def test_vs_from_spt_power_law() -> None:
    """Default pack: Vs = 97 N^0.314. N = 10: 97 × 10^0.314 = 97 × 2.0606 = 199.9 m/s;
    N = 0.5 is clamped to N = 1 (97 m/s)."""
    assert sr.vs_from_spt(10) == pytest.approx(97.0 * 10**0.314, rel=1e-9)
    assert sr.vs_from_spt(10) == pytest.approx(199.9, abs=0.1)
    assert sr.vs_from_spt(0.5) == pytest.approx(97.0)


def test_darendeli_reference_strain_and_damping() -> None:
    """Darendeli (2001), PI = 0, OCR = 1, σ'm = 101.325 kPa (1 atm), f = 1 Hz, N = 10.

    γr = φ1 = 0.0352 %; at γ = γr, G/Gmax = 1 / (1 + 1^a) = 0.5.
    Dmin = φ6 = 0.8005 % (ln 1 = 0). a = 0.919: c1 = -1.1143 a² + 1.8618 a + 0.2523 = 1.0222,
    c2 = 0.0805 a² - 0.0710 a - 0.0095 = -0.0068, c3 = -0.0005 a² + 0.0002 a + 0.0003 = 0.00006.
    D_Masing,a=1 at x = 1: (100/π)(4 (1 - ln 2)(2) - 2) = (100/π)(0.45482) = 14.477 %;
    D_Masing = 1.0222 × 14.477 - 0.0068 × 14.477² + 0.00006 × 14.477³ = 13.53 %.
    b = 0.6329 - 0.0057 ln 10 = 0.61978; D = b × 0.5^0.1 × 13.53 + 0.8005 = 8.62 %.
    """
    g, xi = sr.darendeli_curves(0.0352, 0.0, 1.0, 101.325)
    assert sr.darendeli_gamma_r(0.0, 1.0, 101.325) == pytest.approx(0.0352)
    assert g == pytest.approx(0.5, rel=1e-9)
    a = 0.919
    c1 = -1.1143 * a * a + 1.8618 * a + 0.2523
    c2 = 0.0805 * a * a - 0.0710 * a - 0.0095
    c3 = -0.0005 * a * a + 0.0002 * a + 0.0003
    dm1 = 100.0 / math.pi * (4.0 * (1.0 - math.log(2.0)) * 2.0 - 2.0)
    dm = c1 * dm1 + c2 * dm1**2 + c3 * dm1**3
    expected = (0.6329 - 0.0057 * math.log(10.0)) * 0.5**0.1 * dm + 0.8005
    assert xi * 100.0 == pytest.approx(expected, rel=1e-9)
    assert xi * 100.0 == pytest.approx(8.62, abs=0.05)
    # Small strain: G/Gmax → 1 and damping → Dmin.
    g0, xi0 = sr.darendeli_curves(1e-6, 0.0, 1.0, 101.325)
    assert g0 == pytest.approx(1.0, abs=1e-4)
    assert xi0 * 100.0 == pytest.approx(0.8005, abs=0.01)


def test_vucetic_dobry_interpolates_the_table() -> None:
    """PI = 0 at 0.01 % strain: the table's 0.74 and 4.6 %; PI = 22.5 halfway between the
    PI 15 (0.86) and PI 30 (0.91) rows: 0.885."""
    g, xi = sr.vucetic_dobry_curves(0.01, 0.0)
    assert (g, xi) == pytest.approx((0.74, 0.046))
    assert sr.vucetic_dobry_curves(0.01, 22.5)[0] == pytest.approx(0.885)


def test_small_motion_stays_linear_and_converges() -> None:
    """A 0.001 g sine at 1 Hz on a 20 m sand column: the strains stay far below γr, so the
    run converges in at most 2 iterations with G/Gmax ≈ 1, and at 1 Hz (well below
    f1 = 200/80 = 2.5 Hz) the surface/outcrop ratio is near the elastic-rock |H(1 Hz)|."""
    subs = [_layer(200.0, 2.0, index=i) for i in range(10)]
    bedrock = {"vs": 800.0, "density": 2200.0, "damping": 0.01}
    dt = 0.01
    t = np.arange(2000) * dt
    accel = 0.001 * np.sin(2 * math.pi * 1.0 * t) * np.minimum(1.0, t / 2.0)
    rule = sr.rules()
    out = sr.run_single_motion(
        subs, bedrock, dt, accel, "darendeli", rule, sr.SPECTRUM_PERIODS, sr.TF_FREQUENCIES
    )
    assert out["converged"] and out["iterations"] <= 2
    assert float(np.min(out["gRatio"])) > 0.98
    h1 = abs(
        sr.transfer_functions(
            subs, out["gRatio"], out["dampingPct"] / 100, bedrock, np.array([1.0])
        )[0][0]
    )
    assert out["surfacePgaG"] / out["inputPgaG"] == pytest.approx(h1, rel=0.05)


def test_site_response_rpc_end_to_end() -> None:
    """A two-layer borehole (8 m soft clay over 12 m sand) with SPT, synthetic motions matched
    to the rock spectrum of the default pack: the run returns spectra, amplification and
    profiles of the 20 m column (Vs from the SPT power law)."""
    soil = {
        "boreholes": [
            {
                "id": "BH-1",
                "waterTable": 2000,
                "layers": [
                    {"top": 0, "bottom": 8000, "soilType": "clay", "plasticityIndex": 30},
                    {"top": 8000, "bottom": 20000, "soilType": "sand"},
                ],
                "spt": [
                    {"depth": 3000, "N": 4},
                    {"depth": 6000, "N": 6},
                    {"depth": 10000, "N": 18},
                    {"depth": 15000, "N": 30},
                ],
            }
        ],
    }
    result = handlers.soil_site_response(json.dumps(soil), synthetic_count=1, max_iterations=8)
    assert "problems" not in result, result.get("problems")
    assert result["borehole"] == "BH-1"
    assert result["columnDepthM"] == pytest.approx(20.0)
    assert len(result["meanSurfaceSpectrum"]) == len(result["periods"])
    assert result["summary"]["surfacePgaG"] > 0.0
    vs_clay = result["profile"][0]["vsInitial"]
    assert vs_clay == pytest.approx(97.0 * 5.0**0.314, rel=1e-3)  # mean N of the clay = 5
    assert all(row["maxStressKpa"] >= 0 for row in result["profile"])
    assert result["transferFunction"]["amplitude"]
