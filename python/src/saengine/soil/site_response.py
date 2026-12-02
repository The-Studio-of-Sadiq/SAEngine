"""Equivalent-linear 1D site response analysis (SHAKE-type, frequency domain).

Computes the nonlinear soil column response to rock outcrop ground motions using
frequency-domain wave propagation (Kramer 1996) and iterative equivalent-linear
shear modulus reduction and damping:

- **Soil column.** Taken from a borehole of the soil report: per-layer thickness, unit weight
  and shear-wave velocity ``Vs``. Measured ``Layer.vs`` is used when provided; otherwise ``Vs``
  is correlated from SPT blow counts using the active code pack's correlation
  (``siteInvestigation.siteResponse.vsCorrelation``) or its soil-type defaults. Thick layers
  are split at the water table and subdivided so ``h <= Vs / (wavelengthPoints * fmax)`` and
  ``h <= maxSublayerThickness`` (from the pack). The column rests on an elastic half-space
  bedrock with ``Vs``, unit weight and damping.
- **Modulus reduction & damping curves.** Read from ``siteInvestigation.siteResponse.curves``
  in the code pack in force: either the empirical hyperbolic model (``darendeli``) using layer
  PI, OCR and mean effective confining pressure ``σ'm``, or the tabulated PI-based curves
  (``vuceticDobry``). Granular layers use ``PI = 0``.
- **Equivalent-linear solver.** Complex shear modulus ``G* = G (1 - 2ξ² + 2iξ√(1 - ξ²))``
  (or ``G (1 + 2iξ)`` if configured by the pack), Kramer (1996) up/down-going wave recursion
  for rock outcrop input, effective shear strain ``γ_eff = ratio · max|γ(t)|``, iterated until
  relative changes in both ``G`` and ``ξ`` fall below the pack's tolerance or ``maxIterations``.
- **Input motions.** Uses the project's time-history records from Project Settings via
  :func:`saengine.fem.records.read_acceleration` when available, or generates synthetic
  spectrum-compatible rock outcrop motions matched to the rock target spectrum with
  :func:`saengine.fem.spectral_matching.match`.
- **Outputs.** Surface 5 %-damped response spectra (per motion and mean), spectral amplification
  against period, transfer function ``|H(f)|``, depth profiles of peak shear strain, PGA, max
  shear stress, final ``G/Gmax`` and damping, mean short/long-period amplification factors, and
  checks (convergence, peak strain limit, and comparison against the assumed-class design
  spectrum).

All code-dependent values, curve tables and clause citations come from the code pack in force.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from saengine.codes import context as code_context
from saengine.codes.registry import CodePackError
from saengine.fem import records, spectral_matching
from saengine.library.settings import ProjectSettings
from saengine.library.soil import SoilReport
from saengine.soil import code_data
from saengine.soil.profile import Profile, SoilLayer

#: Standard gravitational acceleration [m/s²].
G = 9.80665

#: Output period grid [s] for response spectra and amplification curves.
SPECTRUM_PERIODS = np.round(np.geomspace(0.02, 4.0, 56), 4)

#: Output frequency grid [Hz] for the transfer function amplitude |H(f)|.
TF_FREQUENCIES = np.round(np.linspace(0.1, 25.0, 125), 3)


def rules() -> Any | None:
    """The pack's 1D site response parameters (``siteInvestigation.siteResponse``), or None."""
    return code_data.site_response()


def _rules() -> Any:
    found = rules()
    if found is None:
        raise ValueError(code_data.not_covered("1D site response"))
    return found


def vs_from_spt(n: float, rule: Any | None = None) -> float:
    """Correlate small-strain shear wave velocity ``Vs`` [m/s] from SPT blow count ``N`` using
    the active code pack's power-law parameters."""
    corr = (rule or _rules()).vsCorrelation
    n_clamped = min(max(float(n), float(corr.minN)), float(corr.maxN))
    vs = float(corr.coefficient) * (n_clamped ** float(corr.exponent))
    return min(max(vs, float(corr.minVs)), float(corr.maxVs))


def darendeli_gamma_r(pi: float, ocr: float, sigma_m_kpa: float, rule: Any | None = None) -> float:
    """Darendeli (2001) reference shear strain ``γr`` [%] from PI [%], OCR and ``σ'm`` [kPa]."""
    d = (rule or _rules()).curves.darendeli
    sigma_atm = max(float(sigma_m_kpa), 1.0) / float(d.atmKpa)
    pi_val = max(float(pi), 0.0)
    ocr_val = max(float(ocr), 1.0)
    return float((d.phi1 + d.phi2 * pi_val * (ocr_val**d.phi3)) * (sigma_atm**d.phi4))


def darendeli_curves(
    strain_pct: float,
    pi: float,
    ocr: float,
    sigma_m_kpa: float,
    rule: Any | None = None,
) -> tuple[float, float]:
    """Darendeli (2001) ``(G/Gmax, damping ratio)`` at shear strain ``strain_pct`` [%]."""
    r = rule or _rules()
    d = r.curves.darendeli
    solver = r.solver
    gamma_r = darendeli_gamma_r(pi, ocr, sigma_m_kpa, r)
    sigma_atm = max(float(sigma_m_kpa), 1.0) / float(d.atmKpa)
    pi_val = max(float(pi), 0.0)
    ocr_val = max(float(ocr), 1.0)

    a = float(d.phi5)
    x = max(float(strain_pct), 1e-7) / max(gamma_r, 1e-7)
    g_ratio = 1.0 / (1.0 + x**a)

    d_min_pct = (
        (d.phi6 + d.phi7 * pi_val * (ocr_val**d.phi8))
        * (sigma_atm**d.phi9)
        * (1.0 + d.phi10 * math.log(float(d.loadingFrequencyHz)))
    )
    if x < 1e-4:
        # Taylor expansion of 4*(x - ln(1+x))*(1+x)/x^2 - 2 to avoid catastrophic cancellation.
        d_m1 = (100.0 / math.pi) * ((2.0 / 3.0) * x - (1.0 / 3.0) * x**2 + 0.2 * x**3)
    else:
        d_m1 = (100.0 / math.pi) * (4.0 * (x - math.log1p(x)) * (1.0 + x) / (x * x) - 2.0)

    c1_v = d.c1[0] * a * a + d.c1[1] * a + d.c1[2]
    c2_v = d.c2[0] * a * a + d.c2[1] * a + d.c2[2]
    c3_v = d.c3[0] * a * a + d.c3[1] * a + d.c3[2]
    d_masing = c1_v * d_m1 + c2_v * (d_m1**2) + c3_v * (d_m1**3)
    b = d.phi11 + d.phi12 * math.log(float(d.loadingCycles))
    d_total_pct = b * (g_ratio ** float(d.dampingExponent)) * d_masing + d_min_pct

    g_clamped = min(max(g_ratio, float(solver.minModulusRatio)), 1.0)
    xi_clamped = min(max(d_total_pct / 100.0, float(solver.minDamping)), float(solver.maxDamping))
    return g_clamped, xi_clamped


def vucetic_dobry_curves(
    strain_pct: float, pi: float, rule: Any | None = None
) -> tuple[float, float]:
    """Tabulated Vucetic & Dobry (1991) ``(G/Gmax, damping ratio)`` interpolated by log-strain
    and plasticity index ``PI`` [%]."""
    r = rule or _rules()
    vd = r.curves.vuceticDobry
    solver = r.solver
    log_strains = np.log10(np.asarray(vd.strainsPercent, dtype=float))
    log_gamma = math.log10(max(float(strain_pct), 1e-7))
    rows = sorted(vd.curves, key=lambda row: row.pi)
    pis = [float(row.pi) for row in rows]
    g_at_pi = [
        float(np.interp(log_gamma, log_strains, np.asarray(row.gRatio, dtype=float)))
        for row in rows
    ]
    d_at_pi = [
        float(np.interp(log_gamma, log_strains, np.asarray(row.dampingPercent, dtype=float)))
        for row in rows
    ]
    pi_val = max(float(pi), 0.0)
    g_ratio = float(np.interp(pi_val, pis, g_at_pi))
    d_pct = float(np.interp(pi_val, pis, d_at_pi))
    g_clamped = min(max(g_ratio, float(solver.minModulusRatio)), 1.0)
    xi_clamped = min(max(d_pct / 100.0, float(solver.minDamping)), float(solver.maxDamping))
    return g_clamped, xi_clamped


def curve_values(
    curve_set: str,
    strain_pct: float,
    pi: float | None,
    ocr: float,
    sigma_m_kpa: float,
    soil_type: str,
    behaviour: str,
    rule: Any | None = None,
) -> tuple[float, float]:
    """``(G/Gmax, damping ratio)`` for one sublayer at shear strain ``strain_pct`` [%]."""
    r = rule or _rules()
    if soil_type == "rock":
        return 1.0, float(r.solver.rockDamping)
    if curve_set == "vuceticDobry":
        eff_pi = (
            0.0
            if behaviour == "granular"
            else (float(pi) if pi is not None else float(r.curves.vuceticDobry.defaultCohesivePi))
        )
        return vucetic_dobry_curves(strain_pct, eff_pi, r)
    eff_pi = (
        0.0
        if behaviour == "granular"
        else (float(pi) if pi is not None else float(r.curves.darendeli.defaultCohesivePi))
    )
    return darendeli_curves(strain_pct, eff_pi, ocr, sigma_m_kpa, r)


@dataclass
class Sublayer:
    """One discretised horizontal soil sublayer in the 1D column."""

    index: int
    layer_index: int
    top: float  # m
    bottom: float  # m
    thickness: float  # m
    soil_type: str
    behaviour: str
    unit_weight: float  # kN/m^3
    density: float  # kg/m^3
    vs_max: float  # m/s
    g_max_kpa: float  # kPa
    pi: float | None
    ocr: float
    sigma_m_kpa: float
    vs_source: str


def _layer_vs(
    profile: Profile, layer: SoilLayer, bedrock_vs: float, rule: Any
) -> tuple[float, str]:
    """Small-strain Vs [m/s] and its source label for one resolved ``SoilLayer``."""
    if layer.vs is not None and layer.vs > 0:
        return float(layer.vs), "measured (log)"
    if layer.soil_type == "rock":
        return float(bedrock_vs), "bedrock default"
    corr = rule.vsCorrelation
    pts = [
        p
        for p in profile.spt
        if layer.contains(p.depth) or (layer is profile.layers[-1] and p.depth >= layer.top)
    ]
    if pts:
        n_val = float(sum(p.n60 if corr.useN60 else p.n for p in pts) / len(pts))
        return vs_from_spt(n_val, rule), f"{corr.label} (N={n_val:.1f})"
    if profile.spt:
        nearest = min(profile.spt, key=lambda p: abs(p.depth - layer.mid))
        n_val = float(nearest.n60 if corr.useN60 else nearest.n)
        return vs_from_spt(n_val, rule), f"{corr.label} (nearest N={n_val:.1f})"
    default_vs = float(corr.defaultBySoilType.get(layer.soil_type, 180.0))
    return default_vs, f"soil-type default ({layer.soil_type})"


def build_column(
    profile: Profile,
    bedrock_vs: float | None = None,
    bedrock_unit_weight: float | None = None,
    rule: Any | None = None,
) -> tuple[list[Sublayer], dict[str, Any], list[str]]:
    """Discretise a borehole :class:`Profile` into sublayers and elastic half-space bedrock."""
    r = rule or _rules()
    col = r.column
    notes: list[str] = []
    if not profile.layers:
        raise ValueError(f"borehole {profile.id} has no soil layers")

    rock_vs = (
        float(bedrock_vs)
        if bedrock_vs is not None and bedrock_vs > 0
        else float(col.defaultBedrockVs)
    )
    rock_gamma = (
        float(bedrock_unit_weight)
        if bedrock_unit_weight is not None and bedrock_unit_weight > 0
        else float(col.defaultBedrockUnitWeight)
    )
    rock_rho = rock_gamma * 1000.0 / G
    rock_damping = float(col.defaultBedrockDamping)

    wt = profile.water_table
    sublayers: list[Sublayer] = []
    idx = 0
    for layer in profile.layers:
        vs_max, vs_src = _layer_vs(profile, layer, rock_vs, r)
        if vs_src.startswith("soil-type default"):
            notes.append(
                f"Layer {layer.index + 1} ({layer.soil_type}): no measured Vs or SPT; used "
                f"default Vs = {vs_max:.0f} m/s."
            )
        # Split at the water table if it lies strictly inside the layer.
        cuts = [layer.top]
        if wt is not None and layer.top + 1e-6 < wt < layer.bottom - 1e-6:
            cuts.append(wt)
        cuts.append(layer.bottom)

        h_limit = max(
            float(col.minSublayerThickness),
            min(
                float(col.maxSublayerThickness),
                vs_max / (float(col.wavelengthPoints) * float(col.maxFrequencyHz)),
            ),
        )
        for seg_top, seg_bot in itertools.pairwise(cuts):
            seg_h = seg_bot - seg_top
            if seg_h <= 1e-6:
                continue
            n_sub = max(1, math.ceil(seg_h / h_limit))
            dh = seg_h / n_sub
            for k in range(n_sub):
                z_top = seg_top + k * dh
                z_bot = seg_top + (k + 1) * dh
                z_mid = 0.5 * (z_top + z_bot)
                gamma = layer.gamma_sat if profile.below_water(z_mid) else layer.gamma
                rho = gamma * 1000.0 / G
                g_max_kpa = rho * (vs_max**2) / 1000.0
                sv_eff = profile.sigma_v_eff(z_mid)
                if layer.phi is not None and layer.phi > 0:
                    k0 = (1.0 - math.sin(math.radians(layer.phi))) * math.sqrt(max(layer.ocr, 1.0))
                else:
                    k0 = float(col.k0Default) * math.sqrt(max(layer.ocr, 1.0))
                k0 = min(max(k0, 0.35), 1.5)
                sigma_m = max(float(col.sigmaMeanMin), sv_eff * (1.0 + 2.0 * k0) / 3.0)
                sublayers.append(
                    Sublayer(
                        index=idx,
                        layer_index=layer.index,
                        top=z_top,
                        bottom=z_bot,
                        thickness=dh,
                        soil_type=layer.soil_type,
                        behaviour=layer.behaviour,
                        unit_weight=gamma,
                        density=rho,
                        vs_max=vs_max,
                        g_max_kpa=g_max_kpa,
                        pi=layer.pi,
                        ocr=layer.ocr,
                        sigma_m_kpa=sigma_m,
                        vs_source=vs_src,
                    )
                )
                idx += 1

    bedrock = {
        "vs": rock_vs,
        "unitWeight": rock_gamma,
        "density": rock_rho,
        "damping": rock_damping,
    }
    return sublayers, bedrock, notes


def _complex_vs(vs: np.ndarray, damping: np.ndarray, complex_form: str) -> np.ndarray:
    """Complex shear wave velocity ``Vs*`` ensuring ``Im(k*) = Im(ω / Vs*) < 0`` for ``ω > 0``."""
    xi = np.clip(damping, 0.0, 0.49)
    if complex_form == "kelvinVoigt":
        return vs * np.sqrt(1.0 + 2j * xi)
    return vs * (np.sqrt(np.maximum(1.0 - xi**2, 1e-6)) + 1j * xi)


def transfer_functions(
    sublayers: list[Sublayer],
    g_ratios: np.ndarray,
    dampings: np.ndarray,
    bedrock: dict[str, Any],
    freqs: np.ndarray,
    complex_form: str = "exact",
    rigid_base: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Kramer (1996) frequency-domain up/down-going wave recursion for a rock outcrop motion.

    Returns ``(H_surface, H_acc_mid, H_strain_mid, G_star_layers)`` where:
    - ``H_surface`` has shape ``(nf,)``: free-surface / rock-outcrop acceleration transfer ratio;
    - ``H_acc_mid`` has shape ``(nl, nf)``: sublayer-mid acceleration / rock-outcrop ratio;
    - ``H_strain_mid`` has shape ``(nl, nf)``: sublayer-mid shear strain / rock-outcrop
      acceleration [s²/m] (multiply by acceleration in m/s² to get shear strain);
    - ``G_star_layers`` has shape ``(nl,)``: complex shear modulus ``G*`` [Pa].
    """
    nf = freqs.size
    nl = len(sublayers)
    omega = 2.0 * np.pi * freqs

    h = np.array([s.thickness for s in sublayers], dtype=float)
    rho = np.array([s.density for s in sublayers], dtype=float)
    vs_strain = np.array([s.vs_max for s in sublayers], dtype=float) * np.sqrt(
        np.maximum(g_ratios, 1e-4)
    )
    vs_star = _complex_vs(vs_strain, dampings, complex_form)
    g_star = rho * (vs_star**2)

    vs_rock_star = _complex_vs(
        np.array([float(bedrock["vs"])]),
        np.array([float(bedrock["damping"])]),
        complex_form,
    )[0]
    rho_rock = float(bedrock["density"])

    # Overburden mass per unit area above each sublayer midpoint [kg/m²] for ω -> 0 limit.
    mass_layers = rho * h
    overburden_mid = np.cumsum(mass_layers) - 0.5 * mass_layers

    a_list = np.empty((nl, nf), dtype=np.complex128)
    b_list = np.empty((nl, nf), dtype=np.complex128)
    a_cur = np.ones(nf, dtype=np.complex128)
    b_cur = np.ones(nf, dtype=np.complex128)
    surf_amp = 2.0 * np.ones(nf, dtype=np.complex128)

    for m in range(nl):
        a_list[m] = a_cur
        b_list[m] = b_cur
        if m == nl - 1:
            alpha = 0.0 if rigid_base else (rho[m] * vs_star[m]) / (rho_rock * vs_rock_star)
        else:
            alpha = (rho[m] * vs_star[m]) / (rho[m + 1] * vs_star[m + 1])

        k_star = omega / vs_star[m]
        kh = np.clip(np.imag(-k_star * h[m]), -50.0, 50.0)
        # Re(i*k*h) = -Im(k*)*h >= 0; keep overflow strictly guarded by rescaling.
        _ = kh
        e_pos = np.exp(1j * k_star * h[m])
        e_neg = np.exp(-1j * k_star * h[m])
        a_next = 0.5 * a_cur * (1.0 + alpha) * e_pos + 0.5 * b_cur * (1.0 - alpha) * e_neg
        b_next = 0.5 * a_cur * (1.0 - alpha) * e_pos + 0.5 * b_cur * (1.0 + alpha) * e_neg

        mag = np.maximum(np.abs(a_next), np.abs(b_next))
        big = mag > 1e30
        if np.any(big):
            scale = np.where(big, mag, 1.0)
            a_next = a_next / scale
            b_next = b_next / scale
            surf_amp = surf_amp / scale
            a_list[: m + 1] /= scale[None, :]
            b_list[: m + 1] /= scale[None, :]
        a_cur, b_cur = a_next, b_next

    denom = 2.0 * a_cur
    h_surface = surf_amp / denom

    h_acc_mid = np.empty((nl, nf), dtype=np.complex128)
    h_strain_mid = np.empty((nl, nf), dtype=np.complex128)
    nz = omega > 0.0
    for m in range(nl):
        k_star = omega / vs_star[m]
        e_pos_half = np.exp(1j * k_star * (0.5 * h[m]))
        e_neg_half = np.exp(-1j * k_star * (0.5 * h[m]))
        h_acc_mid[m] = (a_list[m] * e_pos_half + b_list[m] * e_neg_half) / denom

        strain_row = np.empty(nf, dtype=np.complex128)
        diff = a_list[m, nz] * e_pos_half[nz] - b_list[m, nz] * e_neg_half[nz]
        strain_row[nz] = -1j * diff / (omega[nz] * vs_star[m] * denom[nz])
        if not np.all(nz):
            strain_row[~nz] = overburden_mid[m] / g_star[m]
        h_strain_mid[m] = strain_row

    return h_surface, h_acc_mid, h_strain_mid, g_star


def _trapezoidal_envelope(
    n: int, dt: float, rise: float, strong: float, decay: float
) -> np.ndarray:
    t = np.arange(n, dtype=float) * dt
    t1 = rise
    t2 = rise + strong
    t3 = t2 + decay
    env = np.zeros(n, dtype=float)
    if t1 > 0:
        m1 = t < t1
        env[m1] = t[m1] / t1
    m2 = (t >= t1) & (t <= t2)
    env[m2] = 1.0
    if decay > 0:
        m3 = (t > t2) & (t <= t3)
        env[m3] = np.maximum(0.0, 1.0 - (t[m3] - t2) / decay)
    return env


def synthetic_rock_motions(
    periods: np.ndarray,
    rock_sa: np.ndarray,
    rule: Any,
    settings: ProjectSettings,
    count: int | None = None,
) -> list[tuple[str, float, np.ndarray]]:
    """Generate ``count`` synthetic random-phase rock outcrop motions matched to ``rock_sa``."""
    from saengine.codes.tables import SpectralMatching

    syn = rule.synthetic
    n_motions = int(count if count is not None else syn.count)
    dt = float(syn.dt)
    n = max(64, round(float(syn.duration) / dt))
    env = _trapezoidal_envelope(
        n, dt, float(syn.riseTime), float(syn.strongDuration), float(syn.decayTime)
    )
    freqs = np.fft.rfftfreq(n, dt)
    valid = (freqs >= 0.1) & (freqs <= 25.0)

    # Prefer the pack's spectral matching rule if present, otherwise use synthetic defaults.
    pack_match = records.matching_rule(settings)
    m_rule = SpectralMatching(
        method="frequencyDomain",
        lowerShare=float(pack_match.lowerShare) if pack_match else 1.0,
        upperShare=float(pack_match.upperShare) if pack_match else 1.0,
        tolerance=float(syn.matchTolerance),
        iterations=int(syn.matchIterations),
        points=int(syn.matchPoints),
        baselineOrder=int(syn.baselineOrder),
    )

    p_arr = np.asarray(periods, dtype=float)
    s_arr = np.asarray(rock_sa, dtype=float)

    def goal(p: np.ndarray) -> np.ndarray:
        return np.interp(np.asarray(p, dtype=float), p_arr, s_arr)

    low_t = float(syn.matchLowPeriod)
    high_t = float(syn.matchHighPeriod)
    out: list[tuple[str, float, np.ndarray]] = []
    for k in range(n_motions):
        rng = np.random.default_rng(int(syn.seed) + k)
        phases = rng.uniform(0.0, 2.0 * math.pi, size=freqs.size)
        spec = np.where(valid, np.exp(1j * phases), 0.0 + 0.0j)
        spec[0] = 0.0
        raw = np.fft.irfft(spec, n=n) * env
        peak = float(np.max(np.abs(raw)))
        target_pga = float(np.interp(0.02, p_arr, s_arr))
        if peak > 0:
            raw = raw * (target_pga / peak)
        raw = spectral_matching.baseline_corrected(dt, raw, int(syn.baselineOrder))
        matched = spectral_matching.match(
            dt,
            raw,
            goal,
            low=low_t,
            high=high_t,
            rule=m_rule,
            damping=float(rule.solver.spectrumDamping),
        )
        out.append((f"Synthetic-{k + 1}", dt, matched.accel))
    return out


def _effective_site_class(site_class: str, seismic: Any) -> str:
    """Resolve a special-study site class (S1/S2/SF) to the pack's assumed class if needed."""
    if site_class in seismic.siteClasses:
        return site_class
    study = getattr(seismic, "siteSpecificStudy", None)
    if study is not None and study.assumedClass in seismic.siteClasses:
        return str(study.assumedClass)
    return next(iter(seismic.siteClasses))


def _target_spectra(
    report: SoilReport,
    settings: ProjectSettings,
    periods: np.ndarray,
    rule: Any,
) -> tuple[np.ndarray | None, np.ndarray | None, str | None, list[str]]:
    """Compute ``(rock_sa, code_sa, code_site_class, notes)`` at ``periods`` [s]."""
    notes: list[str] = []
    seismic = code_context.table("seismic")
    rock_cls = (
        rule.rockSiteClass
        if rule.rockSiteClass in seismic.siteClasses
        else next(iter(seismic.siteClasses))
    )
    assumed_cls = _effective_site_class(settings.site.siteClass, seismic)

    def _from_records(cls: str) -> np.ndarray | None:
        if records.rules() is None:
            return None
        s_copy = settings.model_copy(
            update={"site": settings.site.model_copy(update={"siteClass": cls})}
        )
        try:
            ts = records.target_spectrum(s_copy, axes="X", procedure="nonlinear")
            return np.interp(
                periods, np.asarray(ts.periods, dtype=float), np.asarray(ts.sa, dtype=float)
            )
        except ValueError:
            return None

    rock_sa = _from_records(rock_cls)
    code_sa = _from_records(assumed_cls)
    if rock_sa is None:
        notes.append(
            "The rock design spectrum could not be read from Project Settings (seismic zone "
            "and the code pack's spectrum): synthetic motions cannot be matched to it."
        )
    if code_sa is None:
        assumed_cls = None
    return rock_sa, code_sa, assumed_cls, notes


def run_single_motion(
    sublayers: list[Sublayer],
    bedrock: dict[str, Any],
    dt: float,
    accel_g: np.ndarray,
    curve_set: str,
    rule: Any,
    periods: np.ndarray,
    tf_freqs: np.ndarray,
    max_iterations: int | None = None,
) -> dict[str, Any]:
    """Run equivalent-linear 1D site response for one rock outcrop accelerogram ``accel_g`` [g]."""
    solver = rule.solver
    nl = len(sublayers)
    a_in_g = np.asarray(accel_g, dtype=float)
    n = a_in_g.size
    if n < 4:
        raise ValueError("input acceleration record must have at least 4 points")

    nfft = 1 << math.ceil(math.log2(max(2 * n, 64)))
    fft_freqs = np.fft.rfftfreq(nfft, dt)
    a_in_fft_g = np.fft.rfft(a_in_g, n=nfft)
    a_in_fft_ms2 = a_in_fft_g * G

    g_ratios = np.ones(nl, dtype=float)
    dampings = np.array(
        [
            curve_values(
                curve_set,
                1e-4,
                s.pi,
                s.ocr,
                s.sigma_m_kpa,
                s.soil_type,
                s.behaviour,
                rule,
            )[1]
            for s in sublayers
        ],
        dtype=float,
    )

    n_iter = int(max_iterations if max_iterations is not None else solver.maxIterations)
    eff_ratio = float(solver.effectiveStrainRatio)
    tol = float(solver.tolerance)
    c_form = str(solver.complexModulusForm)

    converged = False
    iters_done = 0
    max_rel_change = 0.0
    h_surf = np.ones_like(fft_freqs, dtype=np.complex128)
    h_acc_mid = np.ones((nl, fft_freqs.size), dtype=np.complex128)
    h_strain_mid = np.zeros((nl, fft_freqs.size), dtype=np.complex128)
    g_star = np.zeros(nl, dtype=np.complex128)
    peak_strain_pct = np.zeros(nl, dtype=float)

    for it in range(1, n_iter + 1):
        iters_done = it
        h_surf, h_acc_mid, h_strain_mid, g_star = transfer_functions(
            sublayers, g_ratios, dampings, bedrock, fft_freqs, complex_form=c_form
        )
        g_new = np.empty(nl, dtype=float)
        xi_new = np.empty(nl, dtype=float)
        for m, sub in enumerate(sublayers):
            gamma_t = np.fft.irfft(h_strain_mid[m] * a_in_fft_ms2, n=nfft)[:n]
            g_max_pct = float(np.max(np.abs(gamma_t))) * 100.0
            peak_strain_pct[m] = g_max_pct
            g_eff_pct = max(eff_ratio * g_max_pct, 1e-6)
            g_new[m], xi_new[m] = curve_values(
                curve_set,
                g_eff_pct,
                sub.pi,
                sub.ocr,
                sub.sigma_m_kpa,
                sub.soil_type,
                sub.behaviour,
                rule,
            )
        dg = np.max(np.abs(g_new - g_ratios) / np.maximum(g_ratios, 1e-6))
        dxi = np.max(np.abs(xi_new - dampings) / np.maximum(dampings, 1e-6))
        max_rel_change = float(max(dg, dxi))
        g_ratios = g_new
        dampings = xi_new
        if max_rel_change <= tol:
            converged = True
            break

    # Final surface and profile response using the converged equivalent-linear properties.
    h_surf, h_acc_mid, h_strain_mid, g_star = transfer_functions(
        sublayers, g_ratios, dampings, bedrock, fft_freqs, complex_form=c_form
    )
    a_surf_g = np.fft.irfft(h_surf * a_in_fft_g, n=nfft)[:n]
    pga_in = float(np.max(np.abs(a_in_g)))
    pga_surf = float(np.max(np.abs(a_surf_g)))

    pga_profile = np.empty(nl, dtype=float)
    tau_max_kpa = np.empty(nl, dtype=float)
    for m in range(nl):
        a_m_g = np.fft.irfft(h_acc_mid[m] * a_in_fft_g, n=nfft)[:n]
        pga_profile[m] = float(np.max(np.abs(a_m_g)))
        gamma_t = np.fft.irfft(h_strain_mid[m] * a_in_fft_ms2, n=nfft)[:n]
        g_max_rad = float(np.max(np.abs(gamma_t)))
        peak_strain_pct[m] = g_max_rad * 100.0
        tau_max_kpa[m] = float(abs(g_star[m])) * g_max_rad / 1000.0

    damp_spec = float(solver.spectrumDamping)
    sa_surf = spectral_matching.spectrum(dt, a_surf_g, periods, damp_spec)
    sa_in = spectral_matching.spectrum(dt, a_in_g, periods, damp_spec)
    tf_amp = np.interp(tf_freqs, fft_freqs, np.abs(h_surf))

    return {
        "iterations": iters_done,
        "converged": converged,
        "maxRelChange": max_rel_change,
        "inputPgaG": pga_in,
        "surfacePgaG": pga_surf,
        "surfaceSa": sa_surf,
        "inputSa": sa_in,
        "tfAmp": tf_amp,
        "peakStrainPct": peak_strain_pct,
        "pgaProfileG": pga_profile,
        "tauMaxKpa": tau_max_kpa,
        "gRatio": g_ratios,
        "dampingPct": dampings * 100.0,
    }


def _vs30(sublayers: list[Sublayer], depth_limit: float = 30.0) -> float:
    """Harmonic-mean shear wave velocity over the top ``depth_limit`` [m]."""
    if not sublayers:
        return 0.0
    travel_time = 0.0
    covered = 0.0
    for s in sublayers:
        if s.top >= depth_limit:
            break
        bot = min(s.bottom, depth_limit)
        h = bot - s.top
        if h > 0:
            travel_time += h / s.vs_max
            covered += h
    if covered < depth_limit:
        rem = depth_limit - covered
        travel_time += rem / sublayers[-1].vs_max
    return depth_limit / max(travel_time, 1e-6)


def _load_project_motions(
    settings: ProjectSettings, project_root: str | Path | None
) -> tuple[list[tuple[str, float, np.ndarray]], list[str]]:
    """Load rock/input acceleration records listed in ``settings.timeHistories``."""
    motions: list[tuple[str, float, np.ndarray]] = []
    notes: list[str] = []
    histories = getattr(settings, "timeHistories", None) or []
    if not histories:
        return motions, notes
    base = code_context.find_project_root(project_root) if project_root else None
    if base is None and project_root:
        base = Path(project_root)
    for hist in histories:
        rec_path = Path(hist.record)
        if not rec_path.is_absolute():
            if base is None:
                notes.append(
                    f"Record '{hist.name}' ({hist.record}): skipped without project folder."
                )
                continue
            rec_path = base / rec_path
        if not rec_path.is_file():
            notes.append(f"Record '{hist.name}' ({hist.record}): file not found.")
            continue
        try:
            dt, accel_g = records.read_acceleration(rec_path, units=hist.units, dt=hist.dt)
            motions.append((hist.name, dt, float(hist.scale) * accel_g))
        except (OSError, ValueError) as exc:
            notes.append(f"Record '{hist.name}': could not read ({exc}).")
    return motions, notes


def run_site_response(
    soil_text: str,
    settings_text: str | None = None,
    project_root: str | Path | None = None,
    borehole: str | None = None,
    curve_set: str | None = None,
    bedrock_vs: float | None = None,
    bedrock_unit_weight: float | None = None,
    motion_source: str = "auto",
    max_iterations: int | None = None,
    synthetic_count: int | None = None,
) -> dict[str, Any]:
    """Run 1D equivalent-linear site response on a borehole of the soil report."""
    from saengine.soil import report as soil_report_mod

    report, problems, _ = soil_report_mod.parse_boreholes(soil_text)
    if report is None:
        return {"problems": problems}
    if not report.boreholes:
        return {"problems": ["Soil report has no boreholes for 1D site response."]}

    settings, s_notes = soil_report_mod._settings(settings_text)
    notes: list[str] = list(problems) + list(s_notes)

    try:
        pack = code_context.pack_for(settings, root=project_root)
    except CodePackError as exc:
        pack = None
        notes.append(f"The project's code pack cannot be used ({exc}): the default pack is used.")

    with code_context.using(pack):
        r = rules()
        if r is None:
            return {"problems": [code_data.not_covered("1D site response")]}

        selected_curve = curve_set or str(r.curves.default)
        if selected_curve not in ("darendeli", "vuceticDobry"):
            selected_curve = str(r.curves.default)

        chosen_bh = None
        if borehole:
            chosen_bh = next((b for b in report.boreholes if b.id == borehole), None)
            if chosen_bh is None:
                return {"problems": [f"Borehole '{borehole}' not found in soil report."]}
        else:
            try:
                classified = soil_report_mod.classify(report, settings)
                gov_id = classified.get("project", {}).get("governing")
                if gov_id:
                    chosen_bh = next((b for b in report.boreholes if b.id == gov_id), None)
            except Exception:  # noqa: BLE001 - fall back to the first borehole
                chosen_bh = None
            if chosen_bh is None:
                chosen_bh = report.boreholes[0]

        profile = Profile(report, chosen_bh)
        sublayers, bedrock, col_notes = build_column(
            profile, bedrock_vs=bedrock_vs, bedrock_unit_weight=bedrock_unit_weight, rule=r
        )
        notes.extend(col_notes)

        periods = SPECTRUM_PERIODS
        tf_freqs = TF_FREQUENCIES
        rock_sa, code_sa, code_cls, spec_notes = _target_spectra(report, settings, periods, r)
        notes.extend(spec_notes)

        motions: list[tuple[str, float, np.ndarray]] = []
        used_source = motion_source
        if motion_source in ("auto", "project"):
            loaded, rec_notes = _load_project_motions(settings, project_root)
            notes.extend(rec_notes)
            if loaded:
                motions = loaded
                used_source = "project"
            elif motion_source == "project":
                return {"problems": ["No readable time-history records found in Project Settings."]}

        if not motions:
            if rock_sa is None:
                return {"problems": [*notes, "Add time-history records in Project Settings."]}
            motions = synthetic_rock_motions(periods, rock_sa, r, settings, count=synthetic_count)
            used_source = "synthetic"
            notes.append(
                f"Generated {len(motions)} synthetic spectrum-compatible rock outcrop motion(s) "
                f"(seed {r.synthetic.seed})."
            )

        motion_results = [
            (
                name,
                run_single_motion(
                    sublayers,
                    bedrock,
                    dt,
                    accel_g,
                    selected_curve,
                    r,
                    periods,
                    tf_freqs,
                    max_iterations=max_iterations,
                ),
            )
            for name, dt, accel_g in motions
        ]

        surf_stack = np.vstack([m["surfaceSa"] for _, m in motion_results])
        in_stack = np.vstack([m["inputSa"] for _, m in motion_results])
        tf_stack = np.vstack([m["tfAmp"] for _, m in motion_results])
        strain_stack = np.vstack([m["peakStrainPct"] for _, m in motion_results])
        pga_stack = np.vstack([m["pgaProfileG"] for _, m in motion_results])
        tau_stack = np.vstack([m["tauMaxKpa"] for _, m in motion_results])
        g_stack = np.vstack([m["gRatio"] for _, m in motion_results])
        xi_stack = np.vstack([m["dampingPct"] for _, m in motion_results])

        mean_surf = np.mean(surf_stack, axis=0)
        mean_in = np.mean(in_stack, axis=0)
        amp = mean_surf / np.maximum(mean_in, 1e-6)
        mean_tf = np.mean(tf_stack, axis=0)

        mean_strain = np.mean(strain_stack, axis=0)
        mean_pga_prof = np.mean(pga_stack, axis=0)
        mean_tau = np.mean(tau_stack, axis=0)
        mean_g = np.mean(g_stack, axis=0)
        mean_xi = np.mean(xi_stack, axis=0)

        t_short_lo, t_short_hi = r.shortPeriodRange
        t_long_lo, t_long_hi = r.longPeriodRange
        short_mask = (periods >= t_short_lo) & (periods <= t_short_hi)
        long_mask = (periods >= t_long_lo) & (periods <= t_long_hi)
        short_amp = float(np.mean(amp[short_mask])) if np.any(short_mask) else float(np.mean(amp))
        long_amp = float(np.mean(amp[long_mask])) if np.any(long_mask) else float(np.mean(amp))

        mean_in_pga = float(np.mean([m["inputPgaG"] for _, m in motion_results]))
        mean_surf_pga = float(np.mean([m["surfacePgaG"] for _, m in motion_results]))
        pga_amp = mean_surf_pga / max(mean_in_pga, 1e-6)
        max_iters_used = max(m["iterations"] for _, m in motion_results)
        all_converged = all(m["converged"] for _, m in motion_results)
        max_strain = float(np.max(mean_strain))
        max_stress = float(np.max(mean_tau))

        t0 = 4.0 * sum(s.thickness / s.vs_max for s in sublayers)
        f0 = 1.0 / max(t0, 1e-6)
        vs30 = _vs30(sublayers)

        checks: list[dict[str, Any]] = [
            {
                "id": "convergence",
                "label": "Equivalent-linear convergence",
                "value": f"{max_iters_used} / {int(max_iterations or r.solver.maxIterations)} iter",
                "limit": f"≤ {float(r.solver.tolerance) * 100:.1f} % change",
                "utilisation": round(
                    max(m["maxRelChange"] for _, m in motion_results) / float(r.solver.tolerance),
                    3,
                ),
                "status": "pass" if all_converged else "warn",
                "detail": "All motions converged within tolerance."
                if all_converged
                else "Reached iteration cap on one or more motions; increase max iterations or check strain level.",
            },
            {
                "id": "peakStrain",
                "label": "Peak shear strain",
                "value": f"{max_strain:.3f} %",
                "limit": f"≤ {float(r.solver.maxStrainLimitPct):.2f} %",
                "utilisation": round(max_strain / float(r.solver.maxStrainLimitPct), 3),
                "status": "pass" if max_strain <= float(r.solver.maxStrainLimitPct) else "warn",
                "detail": "Within typical equivalent-linear validity range."
                if max_strain <= float(r.solver.maxStrainLimitPct)
                else "Shear strain exceeds equivalent-linear threshold; verify with nonlinear time-domain analysis.",
            },
        ]

        exceedances: list[float] = []
        if code_sa is not None:
            ratio_code = mean_surf / np.maximum(code_sa, 1e-6)
            max_ratio = float(np.max(ratio_code))
            gov_idx = int(np.argmax(ratio_code))
            gov_t = float(periods[gov_idx])
            exceedances = [
                round(float(periods[i]), 3) for i in np.where(ratio_code > 1.0 + 1e-4)[0]
            ]
            checks.append(
                {
                    "id": "codeSpectrum",
                    "label": f"Surface vs assumed {code_cls} design spectrum",
                    "value": f"{max_ratio:.2f}× at T = {gov_t:.2f} s",
                    "limit": "≤ 1.00×",
                    "utilisation": round(max_ratio, 3),
                    "status": "pass" if max_ratio <= 1.0 + 1e-4 else "fail",
                    "detail": (
                        f"Site surface spectrum stays below the assumed {code_cls} spectrum."
                        if max_ratio <= 1.0 + 1e-4
                        else f"Site surface spectrum exceeds the assumed {code_cls} spectrum "
                        f"(peak {max_ratio:.2f}× at T = {gov_t:.2f} s); use the site-specific spectrum."
                    ),
                }
            )

        return {
            "borehole": chosen_bh.id,
            "boreholes": [b.id for b in report.boreholes],
            "curveSet": selected_curve,
            "curveSets": [
                {"id": "darendeli", "label": str(r.curves.darendeli.label)},
                {"id": "vuceticDobry", "label": str(r.curves.vuceticDobry.label)},
            ],
            "motionSource": used_source,
            "columnDepthM": round(sum(s.thickness for s in sublayers), 3),
            "vs30": round(vs30, 1),
            "fundamentalPeriodS": round(t0, 3),
            "fundamentalFrequencyHz": round(f0, 2),
            "bedrock": {
                "vs": round(bedrock["vs"], 1),
                "unitWeight": round(bedrock["unitWeight"], 2),
                "dampingPct": round(bedrock["damping"] * 100.0, 2),
            },
            "summary": {
                "inputPgaG": round(mean_in_pga, 4),
                "surfacePgaG": round(mean_surf_pga, 4),
                "pgaAmplification": round(pga_amp, 3),
                "shortPeriodAmplification": round(short_amp, 3),
                "longPeriodAmplification": round(long_amp, 3),
                "shortPeriodRange": [float(t_short_lo), float(t_short_hi)],
                "longPeriodRange": [float(t_long_lo), float(t_long_hi)],
                "maxPeakStrainPct": round(max_strain, 4),
                "maxShearStressKpa": round(max_stress, 2),
                "motionCount": len(motion_results),
                "iterations": max_iters_used,
                "converged": all_converged,
            },
            "periods": [round(float(p), 4) for p in periods],
            "meanSurfaceSpectrum": [round(float(v), 5) for v in mean_surf],
            "meanInputSpectrum": [round(float(v), 5) for v in mean_in],
            "amplification": [round(float(v), 4) for v in amp],
            "rockTargetSpectrum": (
                [round(float(v), 5) for v in rock_sa] if rock_sa is not None else None
            ),
            "codeSiteClass": code_cls,
            "codeSpectrum": (
                [round(float(v), 5) for v in code_sa] if code_sa is not None else None
            ),
            "exceedancePeriods": exceedances,
            "motions": [
                {
                    "name": name,
                    "inputPgaG": round(m["inputPgaG"], 4),
                    "surfacePgaG": round(m["surfacePgaG"], 4),
                    "iterations": m["iterations"],
                    "converged": m["converged"],
                    "surfaceSa": [round(float(v), 5) for v in m["surfaceSa"]],
                    "inputSa": [round(float(v), 5) for v in m["inputSa"]],
                }
                for name, m in motion_results
            ],
            "transferFunction": {
                "frequenciesHz": [round(float(f), 3) for f in tf_freqs],
                "amplitude": [round(float(v), 4) for v in mean_tf],
            },
            "profile": [
                {
                    "index": s.index + 1,
                    "layer": s.layer_index + 1,
                    "topM": round(s.top, 3),
                    "bottomM": round(s.bottom, 3),
                    "midM": round(0.5 * (s.top + s.bottom), 3),
                    "soilType": s.soil_type,
                    "vsInitial": round(s.vs_max, 1),
                    "vsSource": s.vs_source,
                    "gRatio": round(float(mean_g[i]), 4),
                    "dampingPct": round(float(mean_xi[i]), 2),
                    "peakStrainPct": round(float(mean_strain[i]), 4),
                    "pgaG": round(float(mean_pga_prof[i]), 4),
                    "maxStressKpa": round(float(mean_tau[i]), 2),
                }
                for i, s in enumerate(sublayers)
            ],
            "checks": checks,
            "clause": str(r.clause),
            "codeName": code_data.code_name(),
            "notes": notes,
        }
