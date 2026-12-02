"""Cold-formed steel members and purlin/girt systems of lipped channels and lipped Z sections:
the pack's ``coldFormed`` table (method ``effectiveSection``; alpha 9 C12, plus ``purlin``
system checks). The US pack follows AISI S100 (LRFD, Winter's effective width, the direct
strength distortional curves, R-factor uplift and web crippling), the Eurocodes pack EN 1993-1-3
(partial factors, the effective widths of EN 1993-1-5, the edge stiffener's χd, web crippling)
and the IS pack IS 801 (permissible stresses, the limiting widths in kgf/cm², the lip's least
depth). :func:`saengine.design.steel.members.check_member` hands a member of a lipped section
here; :func:`check_purlin` checks purlin and girt systems (restraint from the sheeting, laps and
continuity over the frames, web crippling, wind uplift, deflection and BOQ schedule); a pack
without the table does not design them.

What is checked, every number from the table:

- **Effective widths** of the flat plates (web, flanges, lips; the flat width less t + r at
  each bend): the web and the lipped flanges as stiffened elements, the lips as unstiffened
  ones, by the pack's method: ``winter``, ``plateSlenderness`` or ``limitingWidth``.
- **Distortional buckling** (every method's critical stress): the edge stiffener (the lip and
  half the flange) as a strut on the elastic spring of the web and flange plates, then
  ``reductionCurve`` χd, ``directStrength`` Pnd and Mnd, or ``lipAdequacy``.
- **Members**: tension, compression, flexure about x with LTB and about y, web shear and
  combined forces.
- **Purlin and girt systems** (:func:`check_purlin`): line loads from spacing and self-weight
  combined using the pack's ``combinations`` table; simple, 2-span, 3+-span continuous and
  lapped continuous moment/shear/reaction coefficients (moment at lap end from the continuous
  beam diagram, doubled section over the lap); gravity restrained span vs unbraced interior
  support LTB; uplift R-factor (through-fastened) or unbraced LTB over sag-rod spacing;
  web crippling at end and interior supports and combined bending + web crippling; combined
  bending + shear; serviceability deflection; and a schedule for the BOQ.

Units: mm, N, MPa; the rows in kN and kN·m.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from saengine.codes import context as code_context

FAMILIES = ("lippedChannel", "lippedZ")
TABLE = "coldFormed"


def table() -> Any | None:
    """The pack's ``coldFormed`` table; None when the pack in force has none."""
    try:
        pack = code_context.current()
        return pack.table(TABLE) if pack.has(TABLE) else None
    except Exception:  # noqa: BLE001 - a bare calculation without packs
        return None


def is_cold_formed(shape: Any) -> bool:
    return getattr(shape, "family", None) in FAMILIES


def cite(key: str) -> str:
    return code_context.cite(TABLE, key)


# ─────────────────────────────────── effective widths ───────────────────────────────────


def rho(w: float, t: float, f: float, internal: bool, psi: float, t_: Any) -> float:
    """ρ = be / w of a flat element ``w`` wide, ``t`` thick at the stress ``f`` [MPa]
    (``internal``: stiffened; ``psi``: the stress ratio of its edges, 1 uniform)."""
    ew = t_.effectiveWidth
    fac = [float(x) for x in ew.factors]
    e = float(t_.E)
    if w <= 0 or f <= 0:
        return 1.0
    ratio = w / t
    if ew.method == "winter":
        a, lim, c = fac[0], fac[1], fac[2]
        k = float(ew.kInternal) if internal else float(ew.kOutstand)
        if internal and psi < 1:
            k = 4 + 2 * (1 - psi) ** 3 + 2 * (1 - psi)
        lam = c / math.sqrt(k) * ratio * math.sqrt(f / e)
        return 1.0 if lam <= lim else min(1.0, (1 - a / lam) / lam)
    if ew.method == "plateSlenderness":
        a, b, c, ref = fac[0], fac[1], fac[2], fac[3] if len(fac) > 3 else 235.0
        eps = math.sqrt(ref / f)
        if internal:
            k = float(ew.kInternal) if psi >= 1 else (23.9 if psi <= -1 else 8.2 / (1.05 + psi))
            lam = ratio / (c * eps * math.sqrt(k))
            limit = 0.5 + math.sqrt(max(0.085 - 0.055 * psi, 0.0))
            return 1.0 if lam <= limit else min(1.0, (lam - a * (3 + psi)) / lam**2)
        k = float(ew.kOutstand)
        lam = ratio / (c * eps * math.sqrt(k))
        return 1.0 if lam <= 0.748 else min(1.0, (lam - b) / lam**2)
    # limitingWidth (IS 801 type): f in the pack's stress unit
    a, b, c = fac[0], fac[1], fac[2]
    fu = f / float(ew.stressUnit)
    root = math.sqrt(fu)
    if internal:
        if ratio <= a / root:
            return 1.0
        return min(1.0, b / root * (1 - c / (ratio * root)) / ratio)
    full = fac[3] / root if len(fac) > 3 else ratio
    return min(1.0, full / ratio)


def stiffened_flange(shape: Any, fy: float, t_: Any) -> tuple[bool, str]:
    """Whether the lips stiffen the flanges (``lipAdequacy``: dmin; the other methods: always,
    the distortional mode carrying the lip's weakness)."""
    dist = t_.distortional
    if dist.method != "lipAdequacy":
        return True, ""
    d = shape.dims
    a, b, c = (float(x) for x in dist.factors[:3])
    f = fy / float(dist.stressUnit)
    wt = d["flange"] / d["t"]
    inner = max(wt**2 - b / f, 0.0)
    dmin = max(a * d["t"] * inner ** (1 / 6), c * d["t"])
    ok = d["c"] >= dmin
    return ok, f"lip {d['c']:.0f} mm against dmin = {dmin:.1f} mm"


def effective_area(shape: Any, f: float, t_: Any, stiff: bool) -> tuple[float, str]:
    """Ae at the uniform compression ``f`` and how."""
    d = shape.dims
    t = d["t"]
    web = rho(d["web"], t, f, True, 1.0, t_)
    flange = rho(d["flange"], t, f, stiff, 1.0, t_)
    lip = rho(d["lip"], t, f, False, 1.0, t_) if stiff else 1.0
    lost = (1 - web) * d["web"] * t + 2 * (1 - flange) * d["flange"] * t
    lost += 2 * (1 - lip) * d["lip"] * t
    return shape.area - lost, f"ρ web {web:.2f}, flanges {flange:.2f}, lips {lip:.2f}"


def effective_modulus(shape: Any, f: float, t_: Any, stiff: bool, stiffener_loss: float = 0.0):
    """(Se about x with the top in compression at ``f``, how); ``stiffener_loss``: area of the
    top edge stiffener lost to distortional buckling (χd), taken off at its centroid."""
    d = shape.dims
    t, h, bend = d["t"], d["d"], d["t"] + d["r"]
    cy = d["cy"]
    flange = rho(d["flange"], t, f, stiff, 1.0, t_)
    lip = rho(d["lip"], t, f, False, 1.0, t_) if stiff else 1.0
    bc = d["web"] / 2
    web = (
        rho(d["web"], t, f, True, -1.0, t_) if t_.effectiveWidth.method != "limitingWidth" else 1.0
    )
    # ρ of the whole web under ψ = -1 applies to its compression half (be = ρ bc).
    strips = [
        ((1 - flange) * d["flange"] * t, h - t / 2 - cy),
        ((1 - lip) * d["lip"] * t, h - bend - d["lip"] / 2 - cy),
        (
            (1 - web) * bc * t,
            (h / 2 - bend) - 0.4 * web * bc - (1 - web) * bc / 2 + (h / 2 - cy),
        ),
        (stiffener_loss, h - t - d["lip"] / 2 - cy),
    ]
    a_eff = shape.area - sum(a for a, _ in strips)
    shift = -sum(a * y for a, y in strips) / a_eff
    i_eff = shape.ix - sum(a * y**2 for a, y in strips) - a_eff * shift**2
    top = h - (cy + shift)
    bottom = cy + shift
    se = i_eff / max(top, bottom)
    return se, f"ρ flange {flange:.2f}, lip {lip:.2f}, web {web:.2f} (compression half)"


# ─────────────────────────────────── distortional buckling ───────────────────────────────────


def distortional_stress(shape: Any, e: float, nu: float, bending: bool) -> tuple[float, float]:
    """(σcr,d [MPa], As [mm²]) of the edge stiffener: the lip and half the flange on the spring
    of the web and flange plates."""
    d = shape.dims
    t = d["t"]
    bp = d["b"] - t
    bs, cs = bp / 2, d["c"] - t / 2
    area = t * (bs + cs)
    yc = (cs * t * cs / 2) / area  # from the flange centreline, towards the lip's tip
    i_s = t * cs**3 / 12 + cs * t * (cs / 2 - yc) ** 2 + bs * t * yc**2
    xc = (bs * t * (bp - bs / 2) + cs * t * bp) / area
    hw = d["d"] - t
    kf = 0.0 if bending else 1.0
    denom = xc**2 * hw + xc**3 + 0.5 * xc * xc * hw * kf
    k = e * t**3 / (4 * (1 - nu**2)) / denom
    return 2 * math.sqrt(k * e * i_s) / area, area


def chi_d(lam: float, f: list[float]) -> float:
    """χd of the reduction curve: 1 to a, b - c λd to d, e / λd beyond."""
    a, b, c, dd, e = f[:5]
    if lam <= a:
        return 1.0
    if lam < dd:
        return min(1.0, b - c * lam)
    return min(1.0, e / lam)


def dsm(ratio: float, limit: float, k: float, power: float) -> float:
    """The direct strength curve's share of the yield: 1 while λd <= ``limit``, else (1 - k
    r^p) r^p, r = Pcr / Py."""
    lam = math.sqrt(1 / ratio) if ratio > 0 else math.inf
    if lam <= limit:
        return 1.0
    return (1 - k * ratio**power) * ratio**power


# ─────────────────────────────────── member resistances ───────────────────────────────────


def elastic_buckling(shape: Any, e: float, g: float, klx: float, kly: float, klz: float):
    """(Fe [MPa], mode) of flexural, torsional and flexural-torsional buckling."""

    def euler(kl: float, r: float) -> float:
        return math.pi**2 * e / (kl / r) ** 2 if kl > 0 else math.inf

    fex = euler(klx, shape.rx)
    r_minor = shape.rz if shape.family == "lippedZ" else shape.ry
    fey = euler(kly, r_minor)
    ro2 = shape.ro2
    ft = (g * shape.j + (math.pi**2 * e * shape.cw / klz**2 if klz > 0 else 0.0)) / (
        shape.area * ro2
    )
    modes = [(fex, "flexural about x"), (fey, "flexural about the minor axis"), (ft, "torsional")]
    if shape.family == "lippedChannel":
        beta = 1 - shape.x0**2 / ro2
        s = fex + ft
        fft = (s - math.sqrt(max(s**2 - 4 * beta * fex * ft, 0.0))) / (2 * beta)
        modes.append((fft, "flexural-torsional"))
    return min(modes, key=lambda m: m[0])


def chi(lam: float, alpha: float) -> float:
    if lam <= 0.2:
        return 1.0
    phi = 0.5 * (1 + alpha * (lam - 0.2) + lam**2)
    return min(1.0, 1 / (phi + math.sqrt(max(phi**2 - lam**2, 0.0))))


def critical_moment(shape: Any, e: float, g: float, kly: float, klz: float) -> float:
    """Mcr [N·mm] with Cb = 1: channels r0 A √(σey σt), Z sections π² E d Iyc / (2 (Ky Ly)²)."""
    if kly <= 0 or klz <= 0:
        return math.inf
    if shape.family == "lippedZ":
        return math.pi**2 * e * shape.dims["d"] * (shape.iy / 2) / (2 * kly**2)
    sey = math.pi**2 * e / (kly / shape.ry) ** 2
    st = (g * shape.j + math.pi**2 * e * shape.cw / klz**2) / (shape.area * shape.ro2)
    return math.sqrt(shape.ro2) * shape.area * math.sqrt(sey * st)


def _section_flexure(shape: Any, fy: float, t_: Any, stiff: bool) -> tuple[float, float, str]:
    """(design Mx [N·mm], nominal Mx [N·mm], note) of the restrained cross-section."""
    r = t_.resistance
    fac = r.factors
    if r.format == "lrfd":
        se, how = effective_modulus(shape, fy, t_, stiff)
        mn = se * fy
        return float(fac["flexure"]) * mn, mn, f"Se = {se / 1e3:.1f}×10³ mm³ ({how})"
    if r.format == "partialFactors":
        se, how = effective_modulus(shape, fy, t_, stiff)
        gamma = float(fac.get("section", fac["flexure"]))
        return se * fy / gamma, se * fy / gamma, f"Weff = {se / 1e3:.1f}×10³ mm³ ({how})"
    se, how = effective_modulus(shape, 0.6 * fy, t_, stiff)
    fb = float(fac["flexure"]) * fy
    return fb * se, fb * se, f"Fb = {fb:.0f} MPa, Se = {se / 1e3:.1f}×10³ mm³ ({how})"


def _unbraced_flexure(
    shape: Any, fy: float, lb: float, t_: Any, stiff: bool
) -> tuple[float, float, float | None, str]:
    """(design Mx [N·mm], nominal Mx [N·mm], Fb_allowable_or_None, note) for unbraced length ``lb`` [mm]."""
    r = t_.resistance
    fac = r.factors
    e, g = float(t_.E), float(t_.G)
    dist = t_.distortional
    nu = float(dist.poisson)
    df = [float(x) for x in dist.factors]
    sig_b, a_sb = distortional_stress(shape, e, nu, True)
    mcr = critical_moment(shape, e, g, lb, lb)
    sf = shape.sx
    if r.format == "lrfd":
        fcre = mcr / sf
        if fcre >= 2.78 * fy:
            fn = fy
        elif fcre > 0.56 * fy:
            fn = 10 / 9 * fy * (1 - 10 * fy / (36 * fcre))
        else:
            fn = fcre
        se, how = effective_modulus(shape, fy, t_, stiff)
        mn = se * fn
        note = f"Mcr = {mcr / 1e6:.1f} kN·m (Cb = 1), Fn = {fn:.0f} MPa, Se = {se / 1e3:.1f}×10³ mm³ ({how})"
        if dist.method == "directStrength":
            my = sf * fy
            share = dsm(sf * sig_b / my, df[3], df[4], df[5])
            note += f"; distortional Fcrd = {sig_b:.0f} MPa, Mnd = {share * my / 1e6:.2f} kN·m"
            mn = min(mn, share * my)
        return float(fac["flexure"]) * mn, mn, None, note
    if r.format == "partialFactors":
        loss = 0.0
        how_d = ""
        if dist.method == "reductionCurve":
            xd = chi_d(math.sqrt(fy / sig_b), df)
            loss = (1 - xd) * a_sb
            how_d = f"; χd = {xd:.3f} (σcr,s = {sig_b:.0f} MPa)"
        se, how = effective_modulus(shape, fy, t_, stiff, loss)
        lam_lt = math.sqrt(se * fy / mcr) if mcr > 0 else 0.0
        xlt = chi(lam_lt, float(r.alpha.get("lt", r.alpha.get("b", 0.34))))
        mn = min(
            se * fy / float(fac.get("section", fac["flexure"])),
            xlt * se * fy / float(fac["flexure"]),
        )
        note = f"Weff = {se / 1e3:.1f}×10³ mm³ ({how}{how_d}), Mcr = {mcr / 1e6:.1f} kN·m (C1 = 1), χLT = {xlt:.3f}"
        return mn, mn, None, note
    se, how = effective_modulus(shape, 0.6 * fy, t_, stiff)
    ratio = (
        lb**2
        * sf
        / (shape.dims["d"] * (shape.iy / 2) * (0.5 if shape.family == "lippedZ" else 1.0))
        if lb > 0
        else 0.0
    )
    share = float(fac["flexure"])
    lo, hi = 0.36 * math.pi**2 * e / fy, 1.8 * math.pi**2 * e / fy
    if ratio <= lo:
        fb = share * fy
    elif ratio <= hi:
        fb = 2 / 3 * fy - fy**2 * ratio / (5.4 * math.pi**2 * e)
    else:
        fb = share * math.pi**2 * e / ratio
    fb = min(fb, share * fy)
    note = f"Fb = {fb:.0f} MPa (L² Sxc / (d Iyc) = {ratio:.0f}, Cb = 1), Se = {se / 1e3:.1f}×10³ mm³ ({how})"
    return fb * se, fb * se, fb, note


def _web_shear(shape: Any, fy: float, t_: Any) -> tuple[float, float, str]:
    """(design V [N], nominal Vn [N], note) along the web."""
    r = t_.resistance
    fac = r.factors
    e = float(t_.E)
    d = shape.dims
    h, t = d["web"], d["t"]
    aw = h * t
    ht = h / t
    lim = [float(x) for x in r.shearLimits]
    if r.format == "lrfd":
        kv = 5.34
        root = math.sqrt(e * kv / fy)
        if ht <= lim[0] * root:
            vn = float(r.shearYield) * fy * aw
        elif ht <= lim[1] * root:
            vn = float(r.shearYield) * t**2 * math.sqrt(kv * fy * e)
        else:
            vn = 0.904 * e * kv * t**3 / h
        return float(fac["shear"]) * vn, vn, f"h/t = {ht:.0f}, kv = {kv:g}, Vn = {vn / 1e3:.1f} kN"
    if r.format == "partialFactors":
        lam_w = 0.346 * ht * math.sqrt(fy / e)
        if lam_w <= lim[0]:
            fbv = float(r.shearYield) * fy
        elif lam_w < lim[1]:
            fbv = 0.48 * fy / lam_w
        else:
            fbv = 0.67 * fy / lam_w**2
        vd = aw * fbv / float(fac["shear"])
        return vd, vd, f"λ̄w = {lam_w:.2f}, fbv = {fbv:.0f} MPa (no stiffening at the support)"
    unit = float(t_.effectiveWidth.stressUnit)
    fyu = fy / unit
    a, b = float(fac.get("shearA", 1275.0)), float(fac.get("shearB", 5_850_000.0))
    if ht <= lim[0] / math.sqrt(fyu):
        fv = min(a * math.sqrt(fyu) / ht, float(r.shearYield) * fyu)
    else:
        fv = b / ht**2
    vd = fv * unit * aw
    return vd, vd, f"h/t = {ht:.0f}, Fv = {fv:.0f} (×{unit:g} MPa)"


class _Resistances:
    """The member's resistances (design values, N and N·mm) and their notes."""

    def __init__(self, shape: Any, steel: Any, lengths: Any, options: Any, t_: Any) -> None:
        r = t_.resistance
        self.t_, self.shape = t_, shape
        fy, e, g = float(steel.fy), float(t_.E), float(t_.G)
        self.fy = fy
        self.fa: float | None = None  # allowableStress: Fa1, Fb and F'e of the interaction
        self.fb: float | None = None
        self.fe_prime = math.inf
        unit_k = getattr(getattr(options, "stability", None), "unit_k", None)
        mid = float(lengths.length) / 2
        kx, lx, _ = lengths.effective("x", mid, unit_k)
        ky, ly, _ = lengths.effective("y", mid, unit_k)
        kz, lz, _ = lengths.effective("z", mid, unit_k)
        self.klx, self.kly, self.klz = kx * lx, ky * ly, kz * lz
        lb = max(lengths.ltb_top.longest(), lengths.ltb_bottom.longest()) * 1e3
        stiff, self.lip_note = stiffened_flange(shape, fy, t_)
        self.lip_ok = stiff
        self.allowable = r.format == "allowableStress"
        fac = r.factors
        dist = t_.distortional
        nu = float(dist.poisson)
        df = [float(x) for x in dist.factors]
        fe, mode = elastic_buckling(shape, e, g, self.klx, self.kly, self.klz)
        sig_c, a_s = distortional_stress(shape, e, nu, False)
        lam_c = math.sqrt(fy / fe) if fe > 0 else math.inf
        # Compression
        if r.format == "lrfd":
            fn = (0.658 ** (lam_c**2) if lam_c <= 1.5 else 0.877 / lam_c**2) * fy
            ae, how = effective_area(shape, fn, t_, stiff)
            pn = ae * fn
            note = f"Fe = {fe:.0f} MPa ({mode}), Fn = {fn:.0f} MPa, Ae = {ae:.0f} mm² ({how})"
            if dist.method == "directStrength":
                py = shape.area * fy
                share = dsm(shape.area * sig_c / py, df[0], df[1], df[2])
                pnd = share * py
                note += f"; distortional Fcrd = {sig_c:.0f} MPa, Pnd = {pnd / 1e3:.1f} kN"
                pn = min(pn, pnd)
            self.pc = float(fac["compression"]) * pn
        elif r.format == "partialFactors":
            ae, how = effective_area(shape, fy, t_, stiff)
            if dist.method == "reductionCurve":
                xd = chi_d(math.sqrt(fy / sig_c), df)
                ae -= 2 * (1 - xd) * a_s
                how += f"; χd = {xd:.3f} (σcr,s = {sig_c:.0f} MPa)"
            lam = math.sqrt(ae * fy / (shape.area * fe)) if fe > 0 else math.inf
            curve = r.bucklingCurve
            x = chi(lam, float(r.alpha.get(curve, 0.34)))
            pn = min(
                ae * fy / float(fac.get("section", fac["compression"])),
                x * ae * fy / float(fac["compression"]),
            )
            note = f"Ncr = A Fe, Fe = {fe:.0f} MPa ({mode}), λ̄ = {lam:.2f}, χ = {x:.3f} (curve {curve}), Aeff = {ae:.0f} mm² ({how})"
            self.pc = pn
        else:
            ae, how = effective_area(shape, 0.6 * fy, t_, stiff)
            q = ae / shape.area
            s = math.pi * math.sqrt(e / fe) if fe > 0 else math.inf
            cc = math.sqrt(2 * math.pi**2 * e / fy)
            share = float(fac["compression"])
            if s < cc / math.sqrt(q):
                fa = share * q * fy - 3 * (q * fy) ** 2 * s**2 / (23 * math.pi**2 * e)
            else:
                fa = 12 * math.pi**2 * e / (23 * s**2)
            self.pc = max(fa, 0.0) * shape.area
            self.fa = max(fa, 1e-9)
            self.fe_prime = (
                12 * math.pi**2 * e / (23 * (self.klx / shape.rx) ** 2)
                if self.klx > 0
                else math.inf
            )
            note = f"Fa1 = {fa:.0f} MPa at the equivalent slenderness {s:.0f} ({mode}), Q = {q:.3f} ({how})"
        self.pc_note = note
        # Tension
        self.pt = (
            float(fac["tension"]) * shape.area * fy
            if r.format != "partialFactors"
            else shape.area * fy / float(fac["tension"])
        )
        # Flexure about x
        self.mx, _mn, self.fb, self.mx_note = _unbraced_flexure(
            shape, fy, max(self.kly, self.klz, lb), t_, stiff
        )
        # Flexure about y: yielding of the gross section
        if r.format == "partialFactors":
            self.my = shape.sy * fy / float(fac["flexure"])
        else:
            self.my = float(fac["flexure"]) * shape.sy * fy
        # Shear along the web
        self.v, _vn, self.v_note = _web_shear(shape, fy, t_)
        self.load_factor = float(r.loadFactor) if self.allowable else 1.0


def check_member(
    shape: Any,
    steel: Any,
    stations: Sequence[Any],
    lengths: Any,
    kind: str = "member",
    options: Any = None,
) -> list[dict[str, Any]]:
    """The checks of a cold-formed member, enveloping its combinations and stations (the steel
    member's report format)."""
    from saengine.design.steel.members import SteelDesignError, _check, _ratio, _Worst

    t_ = table()
    if t_ is None:
        raise SteelDesignError(
            "cold-formed lipped sections: not covered by the code pack in force (no coldFormed "
            "table)"
        )
    d = shape.dims
    if d["t"] > float(t_.thicknessMax):
        raise SteelDesignError(
            f"cold-formed: t = {d['t']:g} mm above the {float(t_.thicknessMax):g} mm the code "
            "pack covers"
        )
    res = _Resistances(shape, steel, lengths, options, t_)
    lf = res.load_factor
    tail = f" (working forces: the factored ones / {lf:g})" if lf != 1.0 else ""
    r = t_.resistance
    worst = {k: _Worst() for k in ("t", "c", "mx", "my", "v", "i")}
    compressed = tensioned = False
    for st in stations:
        for k in range(len(st.s)):
            p = float(st.P[k]) / lf
            mx, my = abs(float(st.Mx[k])) / lf, abs(float(st.My[k])) / lf
            vy = abs(float(st.Vy[k])) / lf
            where = st.where[k]
            if p < 0:
                tensioned = True
                worst["t"].offer(
                    _ratio(-p, res.pt),
                    -p,
                    res.pt,
                    st.combination,
                    f"Ag fy{tail}; {where}",
                    cite("tension"),
                )
            elif p > 0:
                compressed = True
                worst["c"].offer(
                    _ratio(p, res.pc),
                    p,
                    res.pc,
                    st.combination,
                    f"{res.pc_note}{tail}; {where}",
                    cite("compression"),
                )
            worst["mx"].offer(
                _ratio(mx, res.mx),
                mx,
                res.mx,
                st.combination,
                f"{res.mx_note}{tail}; {where}",
                cite("flexure"),
            )
            worst["my"].offer(
                _ratio(my, res.my),
                my,
                res.my,
                st.combination,
                f"the gross section yielding{tail}; {where}",
                cite("flexure"),
            )
            worst["v"].offer(
                _ratio(vy, res.v),
                vy,
                res.v,
                st.combination,
                f"{res.v_note}{tail}; {where}",
                cite("shear"),
            )
            # combined
            if p > 0:
                pr, cap_p = p, res.pc
            else:
                pr, cap_p = -p, res.pt
            if r.interaction == "power":
                e_ = float(r.exponent)
                ratio = (_ratio(pr, cap_p)) ** e_ + (_ratio(mx, res.mx) + _ratio(my, res.my)) ** e_
                how = f"(N/Nb)^{e_:g} + (M/Mb)^{e_:g}"
            elif r.interaction == "amplified" and p > 0 and res.fa and res.fb:
                fa = p / shape.area
                amp = max(1 - fa / res.fe_prime, 1e-6)
                fb = mx / res.mx * res.fb if res.mx > 0 else 0.0
                ratio = fa / res.fa + 0.85 * fb / (amp * res.fb) + _ratio(my, res.my)
                how = "fa/Fa1 + Cm fb / ((1 - fa/F'e) Fb), Cm = 0.85"
            else:
                ratio = _ratio(pr, cap_p) + _ratio(mx, res.mx) + _ratio(my, res.my)
                how = "P/Pa + Mx/Max + My/May"
            worst["i"].offer(
                ratio, ratio, 1.0, st.combination, f"{how}{tail}; {where}", cite("combined")
            )
    rows: list[dict[str, Any]] = []
    if tensioned:
        rows.append(_check("Tension: yielding (gross section)", worst["t"], "kN", 1e3))
    if compressed:
        rows.append(_check("Compression: buckling (cold-formed)", worst["c"], "kN", 1e3))
    rows.append(_check("Flexure about x (major, cold-formed)", worst["mx"], "kN·m", 1e6))
    rows.append(_check("Flexure about y (minor)", worst["my"], "kN·m", 1e6))
    rows.append(_check("Shear along y (web)", worst["v"], "kN", 1e3))
    rows.append(_check("Combined forces (cold-formed)", worst["i"], "", 1.0))
    for part in ("web", "flange", "lip"):
        limit = float(t_.widthRatioMax.get(part, 0.0) or 0.0)
        if limit <= 0:
            continue
        w = _Worst()
        ratio = d[part] / d["t"]
        w.offer(
            ratio / limit,
            ratio,
            limit,
            None,
            f"flat {part} {d[part]:.0f} mm / t {d['t']:g} mm",
            cite("limits"),
        )
        rows.append(_check(f"Cold-formed {part} w/t", w, "", 1.0))
    if t_.distortional.method == "lipAdequacy":
        w = _Worst()
        w.offer(
            0.0 if res.lip_ok else 99.0,
            0.0,
            1.0,
            None,
            f"{res.lip_note}; the flange "
            + ("stiffened" if res.lip_ok else "taken as unstiffened"),
            cite("lip"),
        )
        rows.append(_check("Cold-formed lip as a stiffener", w, "", 1.0, flag=True))
    for c in rows:
        if c["utilisation"] < 0:
            c.update(utilisation=0.0, ok=True, demand=0.0)
    return rows


def method_lines() -> list[str]:
    """The design report's paragraphs (none without the table)."""
    t_ = table()
    if t_ is None:
        return []
    r = t_.resistance
    form = {
        "lrfd": "LRFD (φ Rn)",
        "partialFactors": "partial factors (R / γ)",
        "allowableStress": f"permissible stresses against the working forces (factored / {float(r.loadFactor):g})",
    }[r.format]
    lines = [
        (
            f"Cold-formed lipped channels and Z sections ({cite('code')}): {form}; effective "
            f"widths by {t_.effectiveWidth.method} ({cite('effectiveWidth')}), distortional "
            f"buckling by the edge stiffener on its elastic spring with {t_.distortional.method} "
            f"({cite('distortional')}); compression by the elastic buckling stress (flexural, "
            "torsional, flexural-torsional) on the effective area, flexure with lateral-torsional "
            f"buckling (Cb = 1), web shear and the {r.interaction} interaction "
            f"({cite('combined')})."
        )
    ]
    if getattr(t_, "purlin", None) is not None:
        p = t_.purlin
        lines.append(
            f"Purlins and girts: continuity/lapped spans with sheeting restraint ({p.clauses.get('uplift', '')}), "
            f"web crippling ({p.clauses.get('webCrippling', '')}), combined bending and crippling/shear "
            f"({p.clauses.get('bendingCrippling', '')}; {p.clauses.get('bendingShear', '')}), and "
            f"serviceability deflection ({p.clauses.get('deflection', '')})."
        )
    return lines


# ─────────────────────────────────── purlin and girt systems ───────────────────────────────────


@dataclass(frozen=True)
class PurlinInputs:
    """Inputs defining a cold-formed purlin or girt line."""

    span_m: float
    spacing_m: float
    spans: int = 2
    continuity: Literal["simple", "lapped", "continuous"] = "lapped"
    lap_length_mm: float = 600.0
    restraint: Literal["throughFastened", "standingSeam", "none"] = "throughFastened"
    sag_rods: int = 1
    dead_kpa: float = 0.5
    live_kpa: float = 0.6
    wind_down_kpa: float = 0.0
    wind_uplift_kpa: float = 1.0
    bearing_length_mm: float = 100.0
    deflection_limit: float | None = None
    role: Literal["purlin", "girt"] = "purlin"
    lines: int = 1
    mark: str = "P1"


def purlin_combinations(
    w_d: float, w_lr: float, w_wd: float, w_wu: float
) -> tuple[tuple[str, float], tuple[str, float]]:
    """Return governing ``((down_name, w_down), (up_name, w_up))`` [kN/m = N/mm] from the
    active pack's ``combinations`` table (excluding seismic combinations)."""
    comb_table = code_context.table("combinations")
    strength_sets = getattr(comb_table, "strengthSets", None) or {}
    strength_set = getattr(comb_table, "strengthSet", None)
    combos = (
        strength_sets.get(strength_set)
        if strength_sets and strength_set in strength_sets
        else getattr(comb_table, "strength", [])
    )
    down_best = ("ULS gravity", 0.0)
    up_best = ("ULS uplift", 0.0)
    for c in combos:
        fac = getattr(c, "factors", {}) or {}
        if fac.get("E", 0.0):
            continue
        f_d = float(fac.get("D", 0.0))
        f_lr = float(fac.get("Lr", 0.0))
        f_w = float(fac.get("W", 0.0))
        w_down = f_d * w_d + f_lr * w_lr + f_w * w_wd
        if w_down >= down_best[1]:
            down_best = (str(c.name), w_down)
        if f_w > 0:
            w_up = max(f_w * w_wu - f_d * w_d, 0.0)
            if w_up >= up_best[1]:
                up_best = (str(c.name), w_up)
    return down_best, up_best


def web_crippling(
    shape: Any, fy: float, bearing_mm: float, interior: bool, t_: Any
) -> tuple[float, float, str]:
    """(design Rw [N], nominal Pn [N], note) at an end or interior support."""
    from saengine.design.steel.members import SteelDesignError

    wc = t_.purlin.webCrippling
    d = shape.dims
    t = float(d["t"])
    r = float(d["r"])
    h = float(d["web"])
    e = float(t_.E)
    if wc.method == "en1993Web":
        alpha = float(wc.alphaInterior if interior else wc.alphaEnd)
        la = (
            min(float(bearing_mm), float(wc.laMax))
            if (interior or wc.laEnd is None)
            else float(wc.laEnd)
        )
        rt = min(r / t, float(wc.rtMax))
        rw = (
            alpha
            * t**2
            * math.sqrt(fy * e)
            * (1.0 - 0.1 * math.sqrt(rt))
            * (0.5 + math.sqrt(0.02 * la / t))
            * 3.4
        )
        rd = rw / float(wc.gammaM1)
        return (
            rd,
            rd,
            f"α = {alpha:g}, la = {la:.0f} mm, r/t = {r / t:.2f}, Rw,Rd = {rd / 1e3:.2f} kN",
        )
    if shape.family == "lippedZ":
        coeffs = wc.zInterior if interior else wc.zEnd
    else:
        coeffs = wc.channelInterior if interior else wc.channelEnd
    if coeffs is None:
        raise SteelDesignError(
            f"cold-formed purlin web crippling coefficients missing for {shape.family}"
        )
    rt = min(r / t, float(wc.rtMax))
    ht = min(h / t, float(wc.htMax))
    pn = (
        float(coeffs.C)
        * t**2
        * fy
        * max(1.0 - float(coeffs.CR) * math.sqrt(rt), 0.0)
        * (1.0 + float(coeffs.CN) * math.sqrt(bearing_mm / t))
        * max(1.0 - float(coeffs.Ch) * math.sqrt(ht), 0.0)
    )
    design = float(coeffs.phi) * pn
    note = (
        f"C = {float(coeffs.C):g}, N = {bearing_mm:.0f} mm, r/t = {r / t:.2f}, h/t = {h / t:.0f}, "
        f"Pn = {pn / 1e3:.2f} kN, φ = {float(coeffs.phi):g}"
    )
    return design, pn, note


def _span_coefficients(
    spans: int, continuity: str
) -> tuple[float, float, float, float, float, float, float]:
    """(c_m_span, c_m_sup, c_r_ext, c_r_int, c_v_int, c_x_inf, c_defl) for continuous/simple beam."""
    if spans <= 1 or continuity == "simple":
        return 0.125, 0.0, 0.5, 0.0, 0.0, 0.0, 5.0 / 384.0
    if spans == 2:
        return 9.0 / 128.0, 0.125, 0.375, 1.25, 0.625, 0.25, 1.0 / 185.0
    return 0.08, 0.10, 0.40, 1.10, 0.60, 0.20, 0.0069


def check_purlin(shape: Any, steel: Any, inputs: PurlinInputs) -> dict[str, Any]:
    """Check a cold-formed purlin or girt system under gravity, uplift, web crippling, shear and
    deflection, returning ``{"checks", "schedule", "summary", "notes"}``."""
    from saengine.design.steel.members import SteelDesignError, _check, _ratio, _Worst

    if not is_cold_formed(shape):
        raise SteelDesignError(
            f"purlin/girt check needs a lipped C or Z section, not {shape.family}"
        )
    t_ = table()
    if t_ is None or getattr(t_, "purlin", None) is None:
        raise SteelDesignError(
            "cold-formed purlins and girts: not covered by the code pack in force"
        )
    d = shape.dims
    if d["t"] > float(t_.thicknessMax):
        raise SteelDesignError(
            f"cold-formed: t = {d['t']:g} mm above the {float(t_.thicknessMax):g} mm the code "
            "pack covers"
        )
    if inputs.span_m <= 0 or inputs.spacing_m <= 0:
        raise SteelDesignError("span and spacing must be positive")
    fy = float(steel.fy)
    e = float(t_.E)
    p_rules = t_.purlin
    clauses = p_rules.clauses
    stiff, lip_note = stiffened_flange(shape, fy, t_)
    notes: list[str] = []
    if not stiff:
        notes.append(f"lip check: {lip_note}")

    mass_per_m = shape.area * 7850e-6  # kg/m
    w_self = mass_per_m * 9.80665e-3  # kN/m
    if inputs.role == "girt":
        w_d = 0.0
        w_lr = 0.0
        notes.append(
            "wall girt: gravity self-weight/cladding dead load carried by sag rods (major-axis bending from wind)"
        )
    else:
        w_d = inputs.dead_kpa * inputs.spacing_m + w_self
        w_lr = inputs.live_kpa * inputs.spacing_m
    w_wd = inputs.wind_down_kpa * inputs.spacing_m
    w_wu = inputs.wind_uplift_kpa * inputs.spacing_m

    (down_name, w_down), (up_name, w_up) = purlin_combinations(w_d, w_lr, w_wd, w_wu)
    span_mm = inputs.span_m * 1e3
    is_cont = inputs.spans > 1 and inputs.continuity != "simple"
    is_lapped = is_cont and inputs.continuity == "lapped"
    c_ms, c_msup, c_re, c_ri, c_vi, c_xi, c_defl = _span_coefficients(
        inputs.spans, inputs.continuity
    )

    m_span_d = c_ms * w_down * span_mm**2
    m_sup_d = c_msup * w_down * span_mm**2
    r_ext_d = c_re * w_down * span_mm
    r_int_d = c_ri * w_down * span_mm
    v_int_d = c_vi * w_down * span_mm

    m_span_u = c_ms * w_up * span_mm**2
    m_sup_u = c_msup * w_up * span_mm**2
    r_ext_u = c_re * w_up * span_mm
    r_int_u = c_ri * w_up * span_mm
    v_int_u = c_vi * w_up * span_mm

    # Restrained section strength and unbraced LTB strength
    mx_sec_d, mx_sec_nom, sec_note = _section_flexure(shape, fy, t_, stiff)
    lb_sag = span_mm / (max(inputs.sag_rods, 0) + 1)
    mx_ltb_sag_d, _mx_ltb_sag_nom, _fb, ltb_sag_note = _unbraced_flexure(
        shape, fy, lb_sag, t_, stiff
    )

    rows: list[dict[str, Any]] = []
    kind_label = "Girt" if inputs.role == "girt" else "Purlin"

    # 1. Gravity / inward flexure in span
    if inputs.restraint == "throughFastened":
        m_cap_span_d = mx_sec_d
        span_note = f"compression flange restrained by sheeting; {sec_note}"
        span_clause = cite("flexure")
    else:
        m_cap_span_d = mx_ltb_sag_d
        span_note = (
            f"unbraced Lb = {lb_sag:.0f} mm ({inputs.sag_rods} sag rod lines); {ltb_sag_note}"
        )
        span_clause = cite("flexure")
    w = _Worst()
    w.offer(
        _ratio(m_span_d, m_cap_span_d),
        m_span_d,
        m_cap_span_d,
        down_name,
        span_note,
        span_clause,
    )
    rows.append(
        _check(
            f"{kind_label} flexure in span ({'inward' if inputs.role == 'girt' else 'gravity'})",
            w,
            "kN·m",
            1e6,
        )
    )

    # 2. Gravity / inward flexure at interior support (bottom flange in compression)
    sup_mult = 2.0 if is_lapped else 1.0
    if is_cont:
        lb_sup = min(c_xi * span_mm, lb_sag)
        mx_sup_single_d, _mx_sup_nom, _fb, sup_ltb_note = _unbraced_flexure(
            shape, fy, lb_sup, t_, stiff
        )
        m_cap_sup_d = sup_mult * mx_sup_single_d
        w = _Worst()
        w.offer(
            _ratio(m_sup_d, m_cap_sup_d),
            m_sup_d,
            m_cap_sup_d,
            down_name,
            f"unbraced bottom flange Lb = {lb_sup:.0f} mm"
            + (" (doubled section over lap)" if is_lapped else "")
            + f"; {sup_ltb_note}",
            clauses.get("laps", cite("flexure")) if is_lapped else cite("flexure"),
        )
        rows.append(_check(f"{kind_label} flexure at interior support (gravity)", w, "kN·m", 1e6))

    # 3. Wind uplift flexure in span
    if w_up > 0:
        rest = p_rules.restraint
        if inputs.restraint == "throughFastened":
            key = ("continuous" if is_cont else "simple") + (
                "Z" if shape.family == "lippedZ" else "C"
            )
            r_fac = float(rest.throughFastened[key])
            cap_up = r_fac * mx_sec_d
            up_note = f"R = {r_fac:g} ({key}), {sec_note}"
            if d["d"] > float(rest.depthMax) or d["b"] < float(rest.flangeMin):
                up_note += (
                    f"; scope limits (depth <= {float(rest.depthMax):g} mm, "
                    f"flange >= {float(rest.flangeMin):g} mm) exceeded"
                )
                notes.append(
                    f"uplift R-factor scope limit: section d = {d['d']:g} mm, b = {d['b']:g} mm"
                )
            up_clause = clauses.get("uplift", cite("flexure"))
        elif inputs.restraint == "standingSeam" and rest.standingSeam is not None:
            r_fac = float(rest.standingSeam)
            cap_up = r_fac * mx_sec_d
            up_note = f"standing-seam R = {r_fac:g}, {sec_note}"
            up_clause = clauses.get("uplift", cite("flexure"))
        else:
            cap_up = mx_ltb_sag_d
            up_note = (
                f"unbraced free compression flange Lb = {lb_sag:.0f} mm ({inputs.sag_rods} sag rod lines); "
                f"{ltb_sag_note}"
            )
            up_clause = clauses.get("uplift", cite("flexure"))
        w = _Worst()
        w.offer(_ratio(m_span_u, cap_up), m_span_u, cap_up, up_name, up_note, up_clause)
        rows.append(_check(f"{kind_label} flexure in span (wind uplift)", w, "kN·m", 1e6))

        if is_cont:
            if inputs.restraint == "throughFastened":
                cap_sup_u = sup_mult * mx_sec_d
                note_sup_u = (
                    "top flange in compression restrained by sheeting"
                    + (" (doubled section over lap)" if is_lapped else "")
                    + f"; {sec_note}"
                )
            else:
                cap_sup_u = sup_mult * mx_ltb_sag_d
                note_sup_u = f"unbraced Lb = {lb_sag:.0f} mm; {ltb_sag_note}"
            w = _Worst()
            w.offer(
                _ratio(m_sup_u, cap_sup_u),
                m_sup_u,
                cap_sup_u,
                up_name,
                note_sup_u,
                cite("flexure"),
            )
            rows.append(
                _check(f"{kind_label} flexure at interior support (wind uplift)", w, "kN·m", 1e6)
            )

    # 4. Lap end flexure (single section at continuous-beam moment diagram)
    a_lap = min(inputs.lap_length_mm / 2.0, span_mm / 2.0) if is_lapped else 0.0
    m_lap_d = 0.0
    v_lap_d = 0.0
    m_lap_u = 0.0
    v_lap_u = 0.0
    if is_lapped:

        def _lap_forces(w_line: float) -> tuple[float, float]:
            m_val = (
                -c_msup * w_line * span_mm**2
                + c_vi * w_line * span_mm * a_lap
                - 0.5 * w_line * a_lap**2
            )
            v_val = max(c_vi * w_line * span_mm - w_line * a_lap, 0.0)
            return m_val, v_val

        m_lap_d, v_lap_d = _lap_forces(w_down)
        m_lap_u, v_lap_u = _lap_forces(w_up)
        lb_lap = max(min(c_xi * span_mm - a_lap, lb_sag), 0.0)
        cap_lap_d, _, _, lap_d_note = (
            _unbraced_flexure(shape, fy, lb_lap, t_, stiff)
            if m_lap_d < 0
            else (m_cap_span_d, 0.0, None, span_note)
        )
        w = _Worst()
        w.offer(
            _ratio(abs(m_lap_d), cap_lap_d),
            abs(m_lap_d),
            cap_lap_d,
            down_name,
            f"lap end at {a_lap:.0f} mm from support (Lb = {lb_lap:.0f} mm); {lap_d_note}",
            clauses.get("laps", cite("flexure")),
        )
        if w_up > 0:
            cap_lap_u = (
                mx_sec_d if (m_lap_u < 0 and inputs.restraint == "throughFastened") else cap_up
            )
            w.offer(
                _ratio(abs(m_lap_u), cap_lap_u),
                abs(m_lap_u),
                cap_lap_u,
                up_name,
                f"lap end at {a_lap:.0f} mm from support (uplift)",
                clauses.get("laps", cite("flexure")),
            )
        rows.append(_check(f"{kind_label} flexure at lap end", w, "kN·m", 1e6))

    # 5. Web shear (end, interior, lap end)
    v_single, _vn, v_note = _web_shear(shape, fy, t_)
    w = _Worst()
    for dem, cap, comb, where in [
        (r_ext_d, v_single, down_name, "end support"),
        (r_ext_u, v_single, up_name, "end support (uplift)"),
    ]:
        if dem > 0:
            w.offer(_ratio(dem, cap), dem, cap, comb, f"{where}; {v_note}", cite("shear"))
    if is_cont:
        for dem, cap, comb, where in [
            (v_int_d, sup_mult * v_single, down_name, "interior support"),
            (v_int_u, sup_mult * v_single, up_name, "interior support (uplift)"),
        ]:
            if dem > 0:
                w.offer(_ratio(dem, cap), dem, cap, comb, f"{where}; {v_note}", cite("shear"))
    if is_lapped:
        for dem, comb, where in [
            (v_lap_d, down_name, "lap end"),
            (v_lap_u, up_name, "lap end (uplift)"),
        ]:
            if dem > 0:
                w.offer(
                    _ratio(dem, v_single), dem, v_single, comb, f"{where}; {v_note}", cite("shear")
                )
    rows.append(_check("Web shear", w, "kN", 1e3))

    # 6. Combined bending and shear (interior support / lap end)
    bs = p_rules.bendingShear
    w = _Worst()
    bs_points: list[tuple[float, float, float, float, str, str]] = []
    if is_cont:
        bs_points.append(
            (m_sup_d, m_cap_sup_d, v_int_d, sup_mult * v_single, down_name, "interior support")
        )
        if w_up > 0:
            bs_points.append(
                (
                    m_sup_u,
                    cap_sup_u,
                    v_int_u,
                    sup_mult * v_single,
                    up_name,
                    "interior support (uplift)",
                )
            )
    if is_lapped:
        bs_points.append((abs(m_lap_d), cap_lap_d, v_lap_d, v_single, down_name, "lap end"))
    if not bs_points:
        bs_points.append(
            (m_span_d, m_cap_span_d, r_ext_d, v_single, down_name, "span/support envelope")
        )
    for md, mc, vd, vc, comb, where in bs_points:
        um = _ratio(md, mc)
        uv = _ratio(vd, vc)
        if bs.method == "en1993Threshold":
            ratio = um if uv <= float(bs.threshold) else um + (2.0 * uv - 1.0) ** 2
            how = (
                f"M/Mc + (2V/Vw - 1)² ({where})"
                if uv > float(bs.threshold)
                else f"V/Vw <= {float(bs.threshold):g} ({where})"
            )
        else:
            ratio = um**2 + uv**2
            how = f"(M/Mn)² + (V/Vn)² ({where})"
        w.offer(ratio, ratio, 1.0, comb, how, clauses.get("bendingShear", cite("combined")))
    rows.append(_check("Combined bending and shear", w, "", 1.0))

    # 7. Web crippling at end support
    wc_end_d, _wc_end_nom, wc_end_note = web_crippling(
        shape, fy, inputs.bearing_length_mm, False, t_
    )
    w = _Worst()
    for dem, comb, tag in [(r_ext_d, down_name, "gravity"), (r_ext_u, up_name, "uplift")]:
        if dem > 0 or tag == "gravity":
            w.offer(
                _ratio(dem, wc_end_d),
                dem,
                wc_end_d,
                comb,
                f"end one-flange ({tag}); {wc_end_note}",
                clauses.get("webCrippling", cite("combined")),
            )
    rows.append(_check("Web crippling at end support", w, "kN", 1e3))

    # 8. Web crippling and combined bending + web crippling at interior support
    if is_cont:
        wc_int_d, wc_int_nom, wc_int_note = web_crippling(
            shape, fy, inputs.bearing_length_mm, True, t_
        )
        wc_cap_int = sup_mult * wc_int_d
        wc_nom_int = sup_mult * wc_int_nom
        w_wc = _Worst()
        w_int = _Worst()
        inter = p_rules.webCrippling.interaction
        m_nxo_int = sup_mult * mx_sec_nom
        for dem_r, dem_m, comb, tag in [
            (r_int_d, m_sup_d, down_name, "gravity"),
            (r_int_u, m_sup_u, up_name, "uplift"),
        ]:
            if dem_r <= 0 and tag != "gravity":
                continue
            w_wc.offer(
                _ratio(dem_r, wc_cap_int),
                dem_r,
                wc_cap_int,
                comb,
                f"interior one-flange ({tag})"
                + (" (doubled over lap)" if is_lapped else "")
                + f"; {wc_int_note}",
                clauses.get("webCrippling", cite("combined")),
            )
            lhs = float(inter.aP) * _ratio(dem_r, wc_nom_int) + float(inter.aM) * _ratio(
                dem_m, m_nxo_int
            )
            rhs = float(inter.limit) * float(inter.phi)
            w_int.offer(
                lhs / rhs,
                lhs,
                rhs,
                comb,
                f"{float(inter.aP):g} P/Pn + {float(inter.aM):g} M/Mnxo <= {rhs:.3f} ({tag})",
                clauses.get("bendingCrippling", cite("combined")),
            )
        rows.append(_check("Web crippling at interior support", w_wc, "kN", 1e3))
        rows.append(
            _check("Combined bending and web crippling at interior support", w_int, "", 1.0)
        )

    # 9. Serviceability deflection
    divisor = (
        float(inputs.deflection_limit)
        if inputs.deflection_limit and inputs.deflection_limit > 0
        else float(
            p_rules.deflection.girtDivisor
            if inputs.role == "girt"
            else p_rules.deflection.roofDivisor
        )
    )
    delta_lim = span_mm / divisor
    w_serv_wind = max(w_wd, w_wu)
    w = _Worst()
    for w_serv, label in [(w_lr, "live load"), (w_serv_wind, "wind load")]:
        if w_serv > 0 or label == "live load":
            delta = c_defl * w_serv * span_mm**4 / (e * shape.ix)
            w.offer(
                _ratio(delta, delta_lim),
                delta,
                delta_lim,
                f"Service ({label})",
                f"w = {w_serv:.2f} kN/m, L/{divisor:g}",
                clauses.get("deflection", ""),
            )
    rows.append(_check("Serviceability deflection", w, "mm", 1.0))

    lap_len_m = inputs.lap_length_mm / 1e3 if is_lapped else 0.0
    laps_per_line = (inputs.spans - 1) if is_lapped else 0
    length_per_line_m = inputs.spans * inputs.span_m + laps_per_line * lap_len_m
    total_length_m = inputs.lines * length_per_line_m
    total_mass_kg = mass_per_m * total_length_m
    schedule = {
        "mark": inputs.mark,
        "role": inputs.role,
        "section": shape.label,
        "continuity": inputs.continuity,
        "spans": inputs.spans,
        "spanM": round(inputs.span_m, 3),
        "lapsPerLine": laps_per_line,
        "lapLengthMm": round(inputs.lap_length_mm, 0) if is_lapped else 0.0,
        "lines": inputs.lines,
        "unitMassKgPerM": round(mass_per_m, 2),
        "lengthPerLineM": round(length_per_line_m, 2),
        "totalLengthM": round(total_length_m, 2),
        "totalMassKg": round(total_mass_kg, 1),
    }
    strength_rows = [r for r in rows if not r.get("flag")]
    governing = max(strength_rows, key=lambda r: r["utilisation"])
    summary = {
        "section": shape.label,
        "role": inputs.role,
        "governingCheck": governing["name"],
        "utilisation": governing["utilisation"],
        "ok": all(r["ok"] for r in strength_rows),
        "totalMassKg": schedule["totalMassKg"],
    }
    return {"checks": rows, "schedule": schedule, "summary": summary, "notes": notes}
