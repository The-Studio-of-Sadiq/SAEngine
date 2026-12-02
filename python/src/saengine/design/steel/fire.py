"""Steel members in the standard fire by the simple method: the pack's ``steelFire`` table
(alpha 9 C12; the US pack: AISC 360-22 Appendix 4, the Eurocodes pack: EN 1993-1-2, the IS
pack: IS 800:2007 Section 16). The rating each member is checked for is the fire resistance
rating of its kind (Project Settings > Construction and > Fire resistance, the ratings of
:func:`saengine.design.fire_resistance.ratings_of`); a pack without the table leaves steel
members to the least-size rows of the fire resistance table (the default pack: unchanged).

Per steel beam or column with a rating:

- **Steel temperature** θa at the rating in the standard fire θg = 20 + 345 log10(8 t + 1) (t in
  minutes; the pack's ``heating.curve``) by the lumped heat capacity of the section: unprotected
  Δθa = ksh (Am/V) hnet Δt / (ca ρa), hnet = αc (θg - θa) + εm εf σ ((θg + 273)⁴ - (θa + 273)⁴);
  protected (the project's ``steelFire.protection``: dp, λp, cp, ρp) Δθa = λp (Ap/V) (θg - θa)
  Δt / (dp ca ρa (1 + φ/3)) - (e^(φ/10) - 1) Δθg, φ = cp ρp dp (Ap/V) / (ca ρa). Am/V of the
  member's exposure: columns on four sides, beams on three (the slab covers the top flange);
  ksh = 0.9 [Am/V]b / [Am/V] of unprotected I-sections where the pack takes the shadow effect.
- **Load ratio** μ0 = ηfi × the member's ambient utilisation (its governing strength row;
  ``loadRatio``; SAEngine practice: the ambient resistance stands for the resistance at 20 °C
  in fire, on the safe side where γM,fi < γM).
- **Critical temperature** θcr at μ0 (``critical``: the Eurocode formula, a linear limiting
  temperature, or the temperature where ky,θ = μ0) against θa: members without compression
  (and every member where the pack's ``compression`` is ``critical``).
- **Compression members**: the buckling resistance at θa, χfi A ky,θ fy / γM,fi with λ̄θ = λ̄
  √(ky,θ / kE,θ) and α = 0.65 √(235 / fy) (``eurocode``) or Fn(T) = 0.42^√(Fy(T)/Fe(T)) Fy(T) Ag
  (``aisc``), against ηfi × the ambient compression.

Units: °C, s, mm, N; Am/V in 1/m.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from typing import Any

from saengine.codes import context as code_context

TABLE = "steelFire"
SIGMA = 5.67e-8  # Stefan-Boltzmann [W/m²K⁴] (a physical constant)


def table() -> Any | None:
    """The pack's ``steelFire`` table; None when the pack in force has none."""
    try:
        pack = code_context.current()
        return pack.table(TABLE) if pack.has(TABLE) else None
    except Exception:  # noqa: BLE001 - a bare calculation without packs
        return None


def cite(key: str) -> str:
    return code_context.cite(TABLE, key)


# ───────────────────────────────────────── material ─────────────────────────────────────────


def retention(theta: float, t: Any) -> tuple[float, float]:
    """(ky,θ, kE,θ) at ``theta`` [°C]."""
    r = t.retention
    if r.method == "tabulated":
        pts = r.points
        if theta <= pts[0][0]:
            return float(pts[0][1]), float(pts[0][2])
        for (t0, y0, e0), (t1, y1, e1) in itertools.pairwise(pts):
            if theta <= t1:
                f = (theta - t0) / (t1 - t0)
                return y0 + f * (y1 - y0), e0 + f * (e1 - e0)
        return float(pts[-1][1]), float(pts[-1][2])
    if theta <= r.yieldFlat:
        ky = 1.0
    else:
        ky = max((r.yieldZero - theta) / r.yieldSpan, 0.0)
    if theta <= 0:
        ke = 1.0
    elif theta <= r.modulusSplit:
        ke = 1.0 + theta / (r.modulusA * math.log(theta / r.modulusB))
    else:
        ke = r.modulusC * (1 - theta / 1000) / (theta - r.modulusD)
    return min(ky, 1.0), min(max(ke, 0.0), 1.0)


def critical_temperature(mu0: float, t: Any) -> float:
    """θcr [°C] at the load ratio ``mu0``."""
    c = t.critical
    f = [float(x) for x in c.factors]
    mu = min(max(mu0, 1e-3), 1.0)
    if c.method == "eurocode":
        a, b, p, d = f[:4]
        inner = 1 / (b * mu**p) - 1
        theta = a * math.log(inner) + d if inner > 0 else c.floor
    elif c.method == "linear":
        theta = f[0] - f[1] * mu
    else:
        lo, hi = 20.0, 1200.0
        if retention(hi, t)[0] >= mu:
            return hi
        for _ in range(60):
            mid = (lo + hi) / 2
            if retention(mid, t)[0] > mu:
                lo = mid
            else:
                hi = mid
        theta = (lo + hi) / 2
    return min(max(theta, float(c.floor)), 1200.0)


# ───────────────────────────────────────── heating ─────────────────────────────────────────


def section_factor(shape: Any, kind: str, box: bool = False) -> tuple[float, float]:
    """(Am/V, [Am/V]b) [1/m] of ``shape`` exposed as a ``kind`` (columns 4 sides, beams 3);
    ``box``: the box value for both (boxed protection)."""
    d = shape.dims
    beam = kind == "beam"
    fam = shape.family
    if fam in ("I", "channel"):
        contour = 2 * d["d"] + 4 * d["bf"] - 2 * d["tw"] - (d["bf"] if beam else 0.0)
        boxed = 2 * d["d"] + d["bf"] * (1 if beam else 2)
    elif fam == "tee":
        contour = 2 * d["d"] + 2 * d["bf"] - (d["bf"] if beam else 0.0)
        boxed = 2 * d["d"] + d["bf"] * (1 if beam else 2)
    elif fam == "rhs":
        contour = boxed = 2 * d["H"] + d["B"] * (1 if beam else 2)
    elif fam in ("chs", "round"):
        contour = boxed = math.pi * d["D"]
    elif fam in ("angle", "bar"):
        contour = boxed = 2 * (d["d"] + d["b"])
    else:  # lipped channels and Z sections: the developed perimeter, both faces
        contour = 2 * (d["d"] + 2 * d["b"] + 2 * d["c"])
        boxed = 2 * d["d"] + d["b"] * (1 if beam else 2)
    a = shape.area
    am_v, box_v = contour / a * 1e3, boxed / a * 1e3
    return (box_v, box_v) if box else (am_v, box_v)


def gas(t_s: float, t: Any) -> float:
    a, b = (float(x) for x in t.heating.curve)
    return 20 + a * math.log10(b * t_s / 60 + 1)


def steel_temperature(hours: float, am_v: float, box_v: float, family: str, t: Any) -> float:
    """θa [°C] after ``hours`` of the standard fire (protected when the protection has a
    thickness)."""
    h = t.heating
    p = t.protection
    ca, rho = float(h.specificHeat), float(h.density)
    dt = float(h.step)
    steps = math.ceil(hours * 3600 / dt)
    theta = 20.0
    tg_prev = 20.0
    if p.thickness > 0:
        dp = p.thickness / 1e3
        ap_v = box_v if p.encasement == "box" else am_v
        phi = p.specificHeat * p.density * dp * ap_v / (ca * rho)
        for i in range(1, steps + 1):
            tg = gas(i * dt, t)
            rise = p.conductivity * ap_v / (dp * ca * rho) * (tg - theta) * dt / (1 + phi / 3) - (
                math.exp(phi / 10) - 1
            ) * (tg - tg_prev)
            if tg > tg_prev:
                rise = max(rise, 0.0)
            theta += rise
            tg_prev = tg
        return theta
    ksh = 1.0
    if h.shadow and family in ("I", "channel"):
        ksh = min(float(h.shadowFactor) * box_v / am_v, 1.0)
    eps = float(h.emissivity) * float(h.fireEmissivity)
    for i in range(1, steps + 1):
        tg = gas(i * dt, t)
        hnet = float(h.convection) * (tg - theta) + eps * SIGMA * (
            (tg + 273) ** 4 - (theta + 273) ** 4
        )
        theta += ksh * am_v * hnet * dt / (ca * rho)
    return theta


# ───────────────────────────────────────── checks ─────────────────────────────────────────


def chi(lam: float, alpha: float) -> float:
    phi = 0.5 * (1 + alpha * lam + lam**2)
    return min(1.0, 1 / (phi + math.sqrt(max(phi**2 - lam**2, 0.0))))


def ratings(settings: Any) -> dict[str, tuple[float, str]] | None:
    """The ratings by member kind when the pack has the table (None: no steel fire design)."""
    if table() is None or settings is None:
        return None
    from saengine.design.fire_resistance import ratings_of

    found = {k: v for k, v in ratings_of(settings).items() if v[0] > 0}
    return found or None


def _slenderness(shape: Any, lengths: Any) -> float:
    mid = float(lengths.length) / 2
    kx, lx, _ = lengths.effective("x", mid)
    ky, ly, _ = lengths.effective("y", mid)
    r_minor = shape.rz if shape.family in ("angle", "lippedZ") else shape.ry
    return max(kx * lx / shape.rx, ky * ly / r_minor)


def rows(
    shape: Any, steel: Any, lengths: Any, kind: str, checks: Sequence[dict[str, Any]], options: Any
) -> list[dict[str, Any]]:
    """The fire rows of one member ([] without the table or a rating for its kind)."""
    from saengine.design.steel.members import _check, _Worst

    t = table()
    found = getattr(options, "fire", None)
    if t is None or not found or kind not in found:
        return []
    hours, why = found[kind]
    if hours <= 0:
        return []
    strength = [c for c in checks if not c.get("flag") and not str(c["name"]).startswith("Fire")]
    if not strength:
        return []
    governing = max(strength, key=lambda c: c["utilisation"])
    mu0 = float(t.loadRatio) * float(governing["utilisation"])
    am_v, box_v = section_factor(shape, kind, t.protection.encasement == "box")
    theta = steel_temperature(hours, am_v, box_v, shape.family, t)
    ky, ke = retention(theta, t)
    protected = t.protection.thickness > 0
    exposure = (
        f"{t.protection.thickness:g} mm protection (λp {t.protection.conductivity:g} W/mK), "
        f"Ap/V = {box_v if t.protection.encasement == 'box' else am_v:.0f} 1/m"
        if protected
        else f"unprotected, Am/V = {am_v:.0f} 1/m"
    )
    head = f"{hours:g} h ({why}), {exposure}, θa = {theta:.0f} °C (ky = {ky:.3f}, kE = {ke:.3f})"
    out: list[dict[str, Any]] = []
    compression = [c for c in strength if str(c["name"]).startswith("Compression")]
    critical_rule = t.compression == "critical" or not compression
    if critical_rule:
        theta_cr = critical_temperature(mu0, t)
        w = _Worst()
        w.offer(
            theta / theta_cr,
            theta,
            theta_cr,
            governing.get("combination"),
            f"{head}; θcr = {theta_cr:.0f} °C at μ0 = {float(t.loadRatio):g} × "
            f"{float(governing['utilisation']):.3f} = {mu0:.3f} ({governing['name']})",
            cite("critical"),
        )
        out.append(_check("Fire: steel temperature against the critical temperature", w, "°C", 1))
    if compression and t.compression != "critical":
        row = max(compression, key=lambda c: c["utilisation"])
        n_fi = float(t.loadRatio) * float(row["demand"]) * 1e3  # kN -> N
        fy, e = float(steel.fy), float(steel.e)
        kl_r = _slenderness(shape, lengths)
        if t.compression == "eurocode":
            lam = kl_r / (math.pi * math.sqrt(e / fy))
            lam_t = lam * math.sqrt(ky / ke) if ke > 0 else math.inf
            alpha = float(t.alphaFactor) * math.sqrt(235 / fy)
            x = chi(lam_t, alpha)
            cap = x * shape.area * ky * fy / float(t.gammaFire)
            how = f"χfi = {x:.3f} at λ̄θ = {lam_t:.2f} (α = {alpha:.3f}), A ky fy / γM,fi"
        else:
            fy_t, e_t = ky * fy, ke * e
            fe_t = math.pi**2 * e_t / kl_r**2 if kl_r > 0 else math.inf
            fn = float(t.aiscBase) ** math.sqrt(fy_t / fe_t) * fy_t if fe_t > 0 else 0.0
            cap = fn * shape.area / float(t.gammaFire)
            how = f"Fn(T) = {float(t.aiscBase):g}^√(Fy(T)/Fe(T)) Fy(T) = {fn:.0f} MPa, KL/r = {kl_r:.0f}"
        w = _Worst()
        w.offer(
            n_fi / cap if cap > 0 else 99.0,
            n_fi,
            cap,
            row.get("combination"),
            f"{head}; Nfi = {float(t.loadRatio):g} × {float(row['demand']):.1f} kN; {how}",
            cite("compression"),
        )
        out.append(_check("Fire: buckling resistance at temperature", w, "kN", 1e3))
    return out


def method_line() -> str | None:
    """The report paragraph (None without the table)."""
    t = table()
    if t is None:
        return None
    p = t.protection
    protection = (
        f"protected by {p.thickness:g} mm (λp {p.conductivity:g} W/mK, {p.encasement})"
        if p.thickness > 0
        else "unprotected (no protection set in Code Values)"
    )
    return (
        f"Steel in fire ({cite('code')}): the steel temperature at each member's fire rating in "
        f"the standard fire by the lumped heat capacity ({cite('heating')}), {protection}; "
        f"ky,θ and kE,θ ({cite('retention')}); μ0 = {float(t.loadRatio):g} × the ambient "
        f"utilisation; the critical temperature ({cite('critical')}) and, for compression "
        f"members, the buckling resistance at temperature ({cite('compression')})."
    )


# ───────────────────────────────── composite members in fire ─────────────────────────────────


def composite_fire_rules(composite_table: Any = None) -> Any | None:
    """The active pack's ``composite.compositeFire`` group; None when absent."""
    if composite_table is None:
        from saengine.design.steel import composite as composite_design

        composite_table = composite_design.composite_table()
    return getattr(composite_table, "compositeFire", None) if composite_table is not None else None


def _fire_thermal_table(cf: Any, fire_table: Any = None) -> Any:
    """Thermal rules (``.heating``, ``.retention``, ``.protection``) for composite fire checks."""
    from types import SimpleNamespace

    ft = fire_table if fire_table is not None else table()
    if ft is not None:
        prot = (
            cf.protection
            if getattr(cf, "protection", None) is not None and cf.protection.thickness > 0
            else ft.protection
        )
        return SimpleNamespace(heating=ft.heating, retention=ft.retention, protection=prot)
    if cf.heating is None or cf.retention is None:
        raise ValueError(
            "composite fire thermal rules missing (no steelFire or compositeFire.heating/retention)"
        )
    from saengine.codes.steel_remainder_tables import SteelFireProtection

    prot = cf.protection if getattr(cf, "protection", None) is not None else SteelFireProtection()
    return SimpleNamespace(heating=cf.heating, retention=cf.retention, protection=prot)


def composite_ratings(settings: Any) -> dict[str, tuple[float, str]] | None:
    """Fire resistance ratings by member kind when the pack covers composite fire."""
    if composite_fire_rules() is None or settings is None:
        return None
    from saengine.design.fire_resistance import ratings_of

    found = {k: v for k, v in ratings_of(settings).items() if v[0] > 0}
    return found or None


def _next_up_index(ratings_min: Sequence[float], minutes: float) -> int | None:
    for idx, rating in enumerate(ratings_min):
        if minutes <= float(rating) + 1e-9:
            return idx
    return None


def _fire_row(
    name: str,
    demand: float,
    capacity: float,
    unit: str,
    clause: str,
    note: str = "",
    combination: str | None = None,
    flag: bool = False,
    scale: float = 1.0,
    upper: bool = True,
) -> dict[str, Any]:
    if upper:
        u = demand / capacity if capacity > 0 else (0.0 if demand <= 0 else 99.0)
    else:
        u = capacity / demand if demand > 0 else (0.0 if capacity <= 0 else 99.0)
    u = round(float(u), 3) if math.isfinite(u) else 99.0
    digits = 4 if not unit else 2
    return {
        "name": f"Fire: {name}",
        "demand": round(float(demand) / scale, digits),
        "capacity": round(float(capacity) / scale, digits),
        "unit": unit,
        "utilisation": u,
        "combination": combination,
        "ok": bool(u <= 1.0),
        "note": note,
        "flag": flag,
        "clause": clause,
    }


def composite_beam_rows(
    shape: Any,
    fy_mpa: float,
    concrete_fc_mpa: float,
    geom: Any,
    ambient_moment_nmm: float,
    combination: str | None,
    hours: float,
    why: str,
    composite_table: Any = None,
    fire_table: Any = None,
) -> list[dict[str, Any]]:
    """Fire resistance check rows for a composite steel-concrete beam."""
    cf = composite_fire_rules(composite_table)
    if cf is None or hours <= 0 or ambient_moment_nmm <= 0:
        return []
    ft = _fire_thermal_table(cf, fire_table)
    protected = ft.protection.thickness > 0
    if cf.beam.method == "perPart" and not protected:
        bf, tf, tw = geom.bf, geom.tf, geom.tw
        am_bf = 2.0 * (bf + tf) / max(bf * tf, 1e-9) * 1e3
        am_w = 2.0 / max(tw, 1e-9) * 1e3
        am_tf = float(cf.beam.topFlangeFactor) * (bf + 2.0 * tf) / max(bf * tf, 1e-9) * 1e3
        theta_bf = steel_temperature(hours, am_bf, am_bf, "plate", ft)
        theta_w = steel_temperature(hours, am_w, am_w, "plate", ft)
        theta_tf = steel_temperature(hours, am_tf, am_tf, "plate", ft)
        ky_bf, _ = retention(theta_bf, ft)
        ky_w, _ = retention(theta_w, ft)
        ky_tf, _ = retention(theta_tf, ft)
        temp_note = (
            f"per-part unprotected: θbf = {theta_bf:.0f} °C (ky {ky_bf:.3f}), "
            f"θw = {theta_w:.0f} °C (ky {ky_w:.3f}), θtf = {theta_tf:.0f} °C (ky {ky_tf:.3f})"
        )
    else:
        am_v, box_v = section_factor(shape, "beam", ft.protection.encasement == "box")
        theta = steel_temperature(hours, am_v, box_v, shape.family, ft)
        ky, _ = retention(theta, ft)
        ky_bf = ky_w = ky_tf = ky
        exposure = (
            f"{ft.protection.thickness:g} mm protection"
            if protected
            else f"unprotected, Am/V = {am_v:.0f} 1/m"
        )
        temp_note = f"lumped ({exposure}), θa = {theta:.0f} °C (ky = {ky:.3f})"

    a_tf = geom.bf * geom.tf
    y_tf = geom.tc + geom.tf / 2.0
    a_w = max(geom.d - 2.0 * geom.tf, 0.0) * geom.tw
    y_w = geom.tc + geom.d / 2.0
    a_bf = geom.bf * geom.tf
    y_bf = geom.tc + geom.d - geom.tf / 2.0

    t_tf = a_tf * ky_tf * fy_mpa
    t_w = a_w * ky_w * fy_mpa
    t_bf = a_bf * ky_bf * fy_mpa
    t_tot = t_tf + t_w + t_bf

    block = float(cf.concreteBlock) * concrete_fc_mpa * geom.beff
    c_max = block * geom.t_top
    if t_tot <= c_max:
        a = t_tot / max(block, 1e-9)
        y_c = a / 2.0
        m_nom = t_tf * (y_tf - y_c) + t_w * (y_w - y_c) + t_bf * (y_bf - y_c)
    else:
        y_c = geom.t_top / 2.0
        c_steel = (t_tot - c_max) / 2.0
        # Take steel compression from the top flange downward into the web.
        if c_steel <= t_tf:
            f_tf_c = c_steel
            y_tf_c = geom.tc + (c_steel / max(t_tf, 1e-9)) * geom.tf / 2.0
            f_tf_t = t_tf - f_tf_c
            y_tf_t = geom.tc + geom.tf - ((1.0 - c_steel / max(t_tf, 1e-9)) * geom.tf / 2.0)
            m_nom = f_tf_t * y_tf_t + t_w * y_w + t_bf * y_bf - c_max * y_c - f_tf_c * y_tf_c
        else:
            rem = min(c_steel - t_tf, t_w)
            web_h = max(geom.d - 2.0 * geom.tf, 0.0)
            frac = rem / max(t_w, 1e-9)
            y_w_c = geom.tc + geom.tf + frac * web_h / 2.0
            f_w_t = t_w - rem
            y_w_t = geom.tc + geom.tf + (1.0 + frac) * web_h / 2.0
            m_nom = f_w_t * y_w_t + t_bf * y_bf - c_max * y_c - t_tf * y_tf - rem * y_w_c

    m_fi_rd = float(cf.phiFire) * max(m_nom, 0.0)
    m_fi_ed = float(cf.loadRatio) * ambient_moment_nmm
    return [
        _fire_row(
            "composite beam bending at temperature",
            m_fi_ed,
            m_fi_rd,
            "kN·m",
            cf.clauses.get("beam", ""),
            f"{hours:g} h ({why}), {temp_note}; cool slab top, Mfi,Ed = {float(cf.loadRatio):g} × "
            f"{ambient_moment_nmm / 1e6:.1f} kN·m",
            combination=combination,
            scale=1e6,
        )
    ]


def composite_column_rows(
    shape: Any,
    concrete_fc_mpa: float,
    col: Any,
    sec: Any,
    lengths: Any,
    ambient_compression_n: float,
    ambient_capacity_n: float,
    combination: str | None,
    hours: float,
    why: str,
    aggregate: str = "siliceous",
    composite_table: Any = None,
) -> list[dict[str, Any]]:
    """Fire resistance check rows for concrete-filled and concrete-encased composite columns."""
    cf = composite_fire_rules(composite_table)
    if cf is None or hours <= 0:
        return []
    minutes = hours * 60.0
    rows: list[dict[str, Any]] = []
    if col.form == "filled":
        fc_cfg = cf.filledColumn
        clause = cf.clauses.get("filledColumn", "")
        if fc_cfg.method == "tabulated":
            eta_fi = (
                float(cf.loadRatio) * ambient_compression_n / ambient_capacity_n
                if ambient_capacity_n > 0
                else float(cf.loadRatio)
            )
            band = next((b for b in fc_cfg.bands if eta_fi <= float(b.loadLevelMax) + 1e-9), None)
            idx = _next_up_index(fc_cfg.ratingsMin, minutes)
            if band is None or idx is None or band.minDim[idx] is None:
                rows.append(
                    _fire_row(
                        "filled column tabulated rating",
                        minutes,
                        0.0,
                        "min",
                        clause,
                        f"{hours:g} h ({why}), ηfi,t = {eta_fi:.3f}: outside tabulated range; "
                        "fire protection required",
                        combination=combination,
                    )
                )
                return rows
            min_dim = float(band.minDim[idx])
            min_rho = float(band.minRebarRatio[idx] or 0.0)
            min_axis = float(band.minAxis[idx] or 0.0)
            rows.append(
                _fire_row(
                    "filled column least dimension",
                    sec.least,
                    min_dim,
                    "mm",
                    clause,
                    f"{hours:g} h ({why}), ηfi,t = {eta_fi:.3f} <= {float(band.loadLevelMax):g}",
                    combination=combination,
                    upper=False,
                )
            )
            if min_rho > 0:
                asr = col.bars * math.pi * col.barDiameter**2 / 4.0
                rho_s = asr / max(sec.ac + asr, 1.0)
                rows.append(
                    _fire_row(
                        "filled column reinforcement ratio",
                        rho_s,
                        min_rho,
                        "",
                        clause,
                        f"{col.bars} bars Ø{col.barDiameter:g} inside HSS",
                        combination=combination,
                        upper=False,
                    )
                )
            if min_axis > 0:
                u_s = col.cover + col.tieDiameter + col.barDiameter / 2.0 if col.bars > 0 else 0.0
                rows.append(
                    _fire_row(
                        "filled column bar axis distance",
                        u_s,
                        min_axis,
                        "mm",
                        clause,
                        f"{hours:g} h ({why})",
                        combination=combination,
                        upper=False,
                    )
                )
            return rows

        # ibcFormula (SI form of IBC 722.5.2.3 / AISC DG19 Eq 4-9)
        kl_mm = max(
            float(lengths.k.get("x", 1.0)) * lengths.x.longest() * 1000.0,
            float(lengths.k.get("y", 1.0)) * lengths.y.longest() * 1000.0,
        )
        c_kn = max(float(cf.loadRatio) * ambient_compression_n / 1e3, 1e-3)
        is_circ = shape.family == "chs"
        is_carb = aggregate == "carbonate"
        if is_circ:
            a = float(fc_cfg.aCircularCarbonate if is_carb else fc_cfg.aCircularSiliceous)
        else:
            a = float(fc_cfg.aRectCarbonate if is_carb else fc_cfg.aRectSiliceous)
        asr = col.bars * math.pi * col.barDiameter**2 / 4.0
        rho_s = asr / max(sec.ac, 1.0)
        if col.bars > 0 and rho_s >= float(fc_cfg.barBonusRatio):
            a += float(fc_cfg.barBonus)
        denom = max(kl_mm - float(fc_cfg.klOffset), 100.0)
        r_min = (
            a
            * (concrete_fc_mpa + float(fc_cfg.fcOffset))
            / denom
            * sec.least**2
            * math.sqrt(sec.least / c_kn)
        )
        r_cap = min(r_min, float(fc_cfg.maxRatingMin))
        rows.append(
            _fire_row(
                "filled column fire resistance",
                minutes,
                r_cap,
                "min",
                clause,
                f"{hours:g} h ({why}), a = {a:g} ({aggregate}), KL = {kl_mm:.0f} mm, "
                f"C = {c_kn:.1f} kN, R = {r_min:.1f} min (capped at {float(fc_cfg.maxRatingMin):g} min)",
                combination=combination,
            )
        )
        return rows

    # Encased column (tabulated)
    enc = cf.encasedColumn
    clause = cf.clauses.get("encasedColumn", "")
    idx = _next_up_index(enc.ratingsMin, minutes)
    if idx is None:
        rows.append(
            _fire_row(
                "encased column tabulated rating",
                minutes,
                0.0,
                "min",
                clause,
                f"{hours:g} h ({why}): above tabulated ratings; fire protection required",
                combination=combination,
            )
        )
        return rows
    c_steel = min((col.width - shape.dims["bf"]) / 2.0, (col.depth - shape.dims["d"]) / 2.0)
    u_s = col.cover + col.tieDiameter + col.barDiameter / 2.0 if col.bars > 0 else 0.0
    rows.append(
        _fire_row(
            "encased column least dimension",
            sec.least,
            float(enc.minDim[idx]),
            "mm",
            clause,
            f"{hours:g} h ({why})",
            combination=combination,
            upper=False,
        )
    )
    rows.append(
        _fire_row(
            "encased column concrete cover to steel",
            c_steel,
            float(enc.minCover[idx]),
            "mm",
            clause,
            f"steel section inside {col.width:g} × {col.depth:g} mm concrete",
            combination=combination,
            upper=False,
        )
    )
    rows.append(
        _fire_row(
            "encased column bar axis distance",
            u_s,
            float(enc.minAxis[idx]),
            "mm",
            clause,
            f"{hours:g} h ({why})",
            combination=combination,
            upper=False,
        )
    )
    return rows


def _interpolate_bar_temp(
    minutes: float, axis_mm: float, axis_list: Sequence[float], temp_map: dict[str, list[float]]
) -> float:
    """Bilinear interpolation of rib-bar temperature [°C] by fire duration and axis distance."""
    ratings = sorted((float(k), v) for k, v in temp_map.items())
    if not ratings or not axis_list:
        return 20.0

    def at_axis(temps: Sequence[float]) -> float:
        if axis_mm <= axis_list[0]:
            return float(temps[0])
        if axis_mm >= axis_list[-1]:
            return float(temps[-1])
        for i in range(len(axis_list) - 1):
            a0, a1 = float(axis_list[i]), float(axis_list[i + 1])
            if axis_mm <= a1:
                frac = (axis_mm - a0) / max(a1 - a0, 1e-9)
                return float(temps[i]) + frac * (float(temps[i + 1]) - float(temps[i]))
        return float(temps[-1])

    if minutes <= ratings[0][0]:
        return at_axis(ratings[0][1])
    if minutes >= ratings[-1][0]:
        return at_axis(ratings[-1][1])
    for i in range(len(ratings) - 1):
        r0, t0 = ratings[i]
        r1, t1 = ratings[i + 1]
        if minutes <= r1:
            frac = (minutes - r0) / max(r1 - r0, 1e-9)
            v0, v1 = at_axis(t0), at_axis(t1)
            return v0 + frac * (v1 - v0)
    return at_axis(ratings[-1][1])


def composite_slab_rows(
    deck: Any,
    h_mm: float,
    fc_mpa: float,
    ambient_moment_nmm_per_m: float,
    combination: str | None,
    hours: float,
    why: str,
    bottom_bars_mm2_per_m: float = 0.0,
    bar_axis_mm: float = 30.0,
    bar_fy_mpa: float = 500.0,
    lightweight: bool = False,
    composite_table: Any = None,
    fire_table: Any = None,
) -> list[dict[str, Any]]:
    """Fire insulation and load-bearing check rows for a composite slab on profiled steel deck."""
    cf = composite_fire_rules(composite_table)
    if cf is None or hours <= 0:
        return []
    from saengine.design import composite_slab

    g = composite_slab.geometry(deck)
    h2 = float(g["ribHeight"])
    pitch = float(g["pitch"])
    l1 = float(g["ribTopWidth"])
    l2 = float(g["ribBottomWidth"])
    l3 = max(pitch - l1, 0.0)
    h1 = h_mm - h2
    minutes = hours * 60.0
    sl = cf.slab
    rows: list[dict[str, Any]] = []

    # 1. Thermal insulation criterion
    idx = _next_up_index(sl.ratingsMin, minutes)
    clause_ins = cf.clauses.get("slabInsulation", "")
    if idx is None:
        rows.append(
            _fire_row(
                "composite slab thermal insulation",
                minutes,
                0.0,
                "min",
                clause_ins,
                f"{hours:g} h ({why}): above tabulated ratings",
                combination=combination,
            )
        )
    else:
        scale = float(sl.lightweightFactor) if lightweight else 1.0
        need = float(sl.minThickness[idx]) * scale
        if sl.method == "effectiveThickness":
            heff = h1 + 0.5 * h2 * (l1 + l2) / max(l1 + l3, 1e-9)
            rows.append(
                _fire_row(
                    "composite slab thermal insulation (heff)",
                    heff,
                    need,
                    "mm",
                    clause_ins,
                    f"{hours:g} h ({why}), h1 = {h1:.0f} mm, h2 = {h2:.0f} mm, heff = {heff:.1f} mm",
                    combination=combination,
                    upper=False,
                )
            )
        else:
            rows.append(
                _fire_row(
                    "composite slab thermal insulation (topping)",
                    h1,
                    need,
                    "mm",
                    clause_ins,
                    f"{hours:g} h ({why}), concrete topping above deck ribs",
                    combination=combination,
                    upper=False,
                )
            )

    # 2. Load-bearing resistance (deck lower flange lost; rib bars carry tension)
    clause_lb = cf.clauses.get("slabLoadBearing", "")
    if bottom_bars_mm2_per_m <= 0:
        cap_h = float(sl.unreinforcedMaxHours)
        rows.append(
            _fire_row(
                "composite slab load bearing (unreinforced deck)",
                hours,
                cap_h,
                "h",
                clause_lb,
                f"deck lower flange lost in fire; no sagging bars in ribs (max {cap_h:g} h unreinforced)",
                combination=combination,
            )
        )
    else:
        ft = _fire_thermal_table(cf, fire_table)
        theta_bar = _interpolate_bar_temp(minutes, bar_axis_mm, sl.barAxisMm, sl.barTempByRating)
        ky_bar, _ = retention(theta_bar, ft)
        t_fi = bottom_bars_mm2_per_m * ky_bar * bar_fy_mpa
        a = min(t_fi / max(float(cf.concreteBlock) * fc_mpa * 1000.0, 1e-9), h1)
        d_bar = max(h_mm - bar_axis_mm, 0.0)
        m_fi_rd = float(cf.phiFire) * t_fi * max(d_bar - a / 2.0, 0.0)
        m_fi_ed = float(cf.loadRatio) * ambient_moment_nmm_per_m
        rows.append(
            _fire_row(
                "composite slab sagging resistance",
                m_fi_ed,
                m_fi_rd,
                "kN·m/m",
                clause_lb,
                f"{hours:g} h ({why}), As = {bottom_bars_mm2_per_m:.0f} mm²/m at axis {bar_axis_mm:g} mm, "
                f"θs = {theta_bar:.0f} °C (ky = {ky_bar:.3f}), Mfi,Ed = {float(cf.loadRatio):g} × "
                f"{ambient_moment_nmm_per_m / 1e6:.2f} kN·m/m",
                combination=combination,
                scale=1e6,
                upper=True,
            )
        )
    return rows


def composite_method_line() -> str | None:
    """The design report's composite fire paragraph (None without compositeFire)."""
    cf = composite_fire_rules()
    if cf is None:
        return None
    return (
        f"Composite members in fire ({cf.clauses.get('code', '')}): composite beams by the plastic "
        f"stress distribution with steel heating ({cf.beam.method}) and cool slab concrete "
        f"({cf.clauses.get('beam', '')}); concrete-filled columns ({cf.clauses.get('filledColumn', '')}) "
        f"and encased columns ({cf.clauses.get('encasedColumn', '')}); composite slabs on steel deck "
        f"by thermal insulation ({cf.clauses.get('slabInsulation', '')}) and sagging load-bearing "
        f"resistance ({cf.clauses.get('slabLoadBearing', '')}) at load ratio ηfi = {float(cf.loadRatio):g}."
    )
