"""Aluminium beams, columns and braces: the code pack's ``aluminium`` table (alpha 9 C6:
``partialFactors`` or ``lrfdBuckling``). A pack without the table does not cover aluminium:
the members are listed as not designed.

The members are the steel members' shapes (:mod:`saengine.design.steel.properties`, the
nominal walls), their forces the ultimate combinations, their lengths the steel members'
bracing (:mod:`saengine.design.steel.lengths`). Per member, enveloped over the combinations
and stations:

- ``partialFactors``: alloy ``f0`` and ``fu`` (HAZ ``ρo,haz`` and ``ρu,haz`` when welded:
  axial force on the material's HAZ area share, bending and shear over the whole section;
  ε of the parent metal), section class by ``β/ε`` against ``β1, β2, β3``, class 4 by
  ``ρc = C1/(β/ε) - C2/(β/ε)²``, tension, compression and flexural buckling ``χ``, bending,
  LTB with ``Mcr``, shear of non-slender webs, and combined interaction.
- ``lrfdBuckling``: alloy ``Ftu, Fty, Fcy, Fsu`` (welded ``Ftuw, Ftyw, Fcyw, Fsuw`` when
  welded: every resistance the weighted average of the unwelded and the whole-section welded
  one by the HAZ area share Awz / A, 1 when not given), buckling constants ``B, D, C`` computed from the pack's
  formulas by temper class, element local buckling (with postbuckling on stiffened elements
  and weighted-average member compression and flexure), LTB, web shear buckling, and linear
  combined interaction, with the pack's LRFD resistance factors ``φ``.

Units: mm, MPa, N, N·mm; reported in kN, kN·m.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from saengine.codes import context as code_context

TABLE = "aluminium"


class AluminiumDesignError(ValueError):
    """An aluminium member that cannot be checked."""


def table() -> Any | None:
    try:
        pack = code_context.current()
        return pack.table(TABLE) if pack.has(TABLE) else None
    except Exception:  # noqa: BLE001 - no pack machinery
        return None


def is_aluminium(material: Any) -> bool:
    category = getattr(getattr(material, "category", None), "value", None)
    return category == "aluminium" and getattr(material, "aluminium", None) is not None


def _clause(key: str) -> str:
    t = table()
    return str(t.clauses.get(key, "")) if t is not None else ""


def alloy_of(material: Any) -> tuple[str, Any]:
    t = table()
    name = material.aluminium.alloy
    key = name.strip()
    if key in t.alloys:
        return key, t.alloys[key]
    found = [(k, a) for k, a in t.alloys.items() if a.label.lower() == key.lower()]
    if not found:
        raise AluminiumDesignError(f"alloy '{name}' is not in the code pack's aluminium table")
    return found[0]


def _elements(shape: Any) -> list[tuple[str, str, float, float, float]]:
    """(name, kind, b, t, η of bending) of the shape's plate elements."""
    d = shape.dims
    fam = shape.family
    if fam in ("I", "channel"):
        out = [("web", "internal", d["h"], d["tw"], 0.4)]
        out.append(
            (
                "flange",
                "outstand",
                (d["bf"] - d["tw"]) / 2 if fam == "I" else d["bf"] - d["tw"],
                d["tf"],
                1.0,
            )
        )
        return out
    if fam == "rhs":
        return [
            ("flange", "internal", d["b"], d["t"], 1.0),
            ("web", "internal", d["h"], d["t"], 0.4),
        ]
    if fam == "chs":
        # β = 3 √(D/t) of round tubes (the code's form, taken with the internal limits)
        return [("wall", "internal", 3 * math.sqrt(d["D"] / d["t"]) * d["t"], d["t"], 1.0)]
    if fam == "tee":
        return [
            ("flange", "outstand", (d["bf"] - d["tw"]) / 2, d["tf"], 1.0),
            ("stem", "outstand", d["d"] - d["tf"], d["tw"], 1.0),
        ]
    if fam == "angle":
        return [("leg", "outstand", max(d["d"], d["b"]), d["t"], 1.0)]
    return []


def classify(shape: Any, f0: float, buckling_class: str, welded: bool, bending: bool):
    """(class, least ρc, descriptions) of the section."""
    t = table()
    eps = math.sqrt(float(t.classes.epsilonReference) / f0)
    key = f"{buckling_class}.welded" if welded else buckling_class
    worst, rho, notes = 1, 1.0, []
    for name, kind, b, th, eta in _elements(shape):
        beta = (eta if bending else 1.0) * b / th
        limits = (t.classes.internal if kind == "internal" else t.classes.outstand)[key]
        ratio = beta / eps
        cls = next((i + 1 for i, lim in enumerate(limits) if ratio <= lim + 1e-9), 4)
        if cls == 4:
            c1, c2 = (t.localBuckling.internal if kind == "internal" else t.localBuckling.outstand)[
                key
            ]
            rho = min(rho, max(0.0, min(1.0, c1 / ratio - c2 / ratio**2)))
        worst = max(worst, cls)
        notes.append(f"{name} β/ε = {ratio:.1f}: class {cls}")
    return worst, rho, notes


def _chi(lam: float, alpha: float, lam0: float) -> float:
    if lam <= lam0:
        return 1.0
    phi = 0.5 * (1 + alpha * (lam - lam0) + lam**2)
    return min(1.0, 1.0 / (phi + math.sqrt(max(phi**2 - lam**2, 0.0))))


def _buckling_constants(
    formula: Any, f_yield: float, e: float
) -> tuple[float, float, float | None]:
    """Buckling constants (B, D, C) from a pack formula and yield stress [MPa]."""
    if formula.reference is not None:
        b = (
            float(formula.multiplier)
            * f_yield
            * (1.0 + (f_yield / float(formula.reference)) ** float(formula.exponent))
        )
    else:
        b = (
            float(formula.multiplier)
            * f_yield
            * (1.0 + (f_yield ** float(formula.exponent)) / float(formula.divisor))
        )
    d = (b / float(formula.dDivisor)) * (float(formula.dFactor) * b / e) ** float(formula.dExponent)
    c = float(formula.cFactor) * b / d if formula.cFactor is not None else None
    return b, d, c


def _round_ct(bt: float, dt: float, e: float, el_div: float, imp_div: float) -> float:
    """Slenderness transition Ct (Rb/t) where linear buckling meets elastic tube buckling."""

    def _diff(x: float) -> float:
        sx = math.sqrt(x)
        elastic = math.pi**2 * e / (el_div * x * (1.0 + sx / imp_div) ** 2)
        return (bt - dt * sx) - elastic

    lo, hi = 1.0, max(1000.0, (bt / dt) ** 2)
    while _diff(hi) > 0 and hi < 1e7:
        hi *= 2.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if _diff(mid) >= 0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _column_stress(lam: float, fcy: float, bc: float, dc: float, cc: float, e: float) -> float:
    """Global column buckling stress Fc [MPa] for slenderness λ = kL/r."""
    if lam <= 0:
        return fcy
    lam1 = (bc - fcy) / dc
    if lam <= lam1:
        return fcy
    if lam < cc:
        return bc - dc * lam
    return math.pi**2 * e / lam**2


def _flat_comp_element(
    lam: float,
    fcy: float,
    bp: float,
    dp: float,
    cp: float,
    m: float,
    e: float,
    postbuckling: tuple[float, float] | None,
) -> tuple[float, float, float, float]:
    """Uniform-compression flat element stress (Fc, Fe, λ1, λ2) [MPa]."""
    if lam <= 0:
        return fcy, math.inf, (bp - fcy) / (m * dp), cp / m
    fe = math.pi**2 * e / (m * lam) ** 2
    lam1 = (bp - fcy) / (m * dp)
    if postbuckling is not None:
        k1, k2 = postbuckling
        lam2 = k1 * bp / (m * dp)
        if lam <= lam1:
            fc = fcy
        elif lam < lam2:
            fc = bp - m * dp * lam
        else:
            fc = k2 * math.sqrt(bp * e) / (m * lam)
    else:
        lam2 = cp / m
        if lam <= lam1:
            fc = fcy
        elif lam < lam2:
            fc = bp - m * dp * lam
        else:
            fc = fe
    return min(fc, fcy), fe, lam1, lam2


def _flat_flex_element(
    lam: float,
    fcy: float,
    bbr: float,
    dbr: float,
    cbr: float,
    m: float,
    e: float,
    cap: float,
    postbuckling: tuple[float, float] | None,
) -> tuple[float, float, float]:
    """Flexural-compression flat element stress (Fb, λ1, λ2) [MPa]."""
    f_max = cap * fcy
    lam1 = (bbr - f_max) / (m * dbr)
    if postbuckling is not None:
        k1, k2 = postbuckling
        lam2 = k1 * bbr / (m * dbr)
        if lam <= lam1:
            fb = f_max
        elif lam < lam2:
            fb = bbr - m * dbr * lam
        else:
            fb = k2 * math.sqrt(bbr * e) / (m * lam)
    else:
        lam2 = cbr / m
        if lam <= lam1:
            fb = f_max
        elif lam < lam2:
            fb = bbr - m * dbr * lam
        else:
            fb = math.pi**2 * e / (m * lam) ** 2
    return min(fb, f_max), lam1, lam2


def _round_comp_element(
    rb_t: float,
    fcy: float,
    bt: float,
    dt: float,
    ct: float,
    e: float,
    el_div: float,
    imp_div: float,
) -> tuple[float, float, float, float]:
    """Round tube in uniform compression: (Fc, Fe, λ1, Ct) [MPa]."""
    lam1 = max(0.0, (bt - fcy) / dt) ** 2
    fe = (
        math.pi**2 * e / (el_div * rb_t * (1.0 + math.sqrt(rb_t) / imp_div) ** 2)
        if rb_t > 0
        else math.inf
    )
    if rb_t <= lam1:
        fc = fcy
    elif rb_t < ct:
        fc = bt - dt * math.sqrt(rb_t)
    else:
        fc = fe
    return min(fc, fcy), fe, lam1, ct


def _round_flex_element(
    rb_t: float,
    fcy: float,
    btb: float,
    dtb: float,
    bt: float,
    dt: float,
    ct: float,
    e: float,
    cap: float,
    el_div: float,
    imp_div: float,
) -> tuple[float, float, float]:
    """Round tube in flexure: (Fb, λ1, Ctb) [MPa]."""
    f_max = cap * fcy
    lam1 = max(0.0, (btb - f_max) / dtb) ** 2
    ctb = ((btb - bt) / (dtb - dt)) ** 2 if dtb > dt and btb > bt else ct
    if rb_t <= lam1:
        fb = f_max
    elif rb_t < ctb:
        fb = btb - dtb * math.sqrt(rb_t)
    elif rb_t < ct:
        fb = bt - dt * math.sqrt(rb_t)
    else:
        fb = math.pi**2 * e / (el_div * rb_t * (1.0 + math.sqrt(rb_t) / imp_div) ** 2)
    return min(fb, f_max), lam1, ctb


def _lrfd_compression_elements(shape: Any) -> list[tuple[str, str, float, float]]:
    """(name, kind, slenderness, area) of the shape's elements in uniform compression."""
    d = shape.dims
    fam = shape.family
    if fam == "I":
        return [
            ("web", "bothEdges", d["h"] / d["tw"], d["h"] * d["tw"]),
            ("flange", "oneEdge", ((d["bf"] - d["tw"]) / 2) / d["tf"], 2 * d["bf"] * d["tf"]),
        ]
    if fam == "channel":
        return [
            ("web", "bothEdges", d["h"] / d["tw"], d["h"] * d["tw"]),
            ("flange", "oneEdge", (d["bf"] - d["tw"]) / d["tf"], 2 * d["bf"] * d["tf"]),
        ]
    if fam == "rhs":
        return [
            ("flange", "bothEdges", d["b"] / d["t"], 2 * d["B"] * d["t"]),
            ("web", "bothEdges", d["h"] / d["t"], 2 * max(0.0, d["H"] - 2 * d["t"]) * d["t"]),
        ]
    if fam == "chs":
        return [("wall", "round", ((d["D"] - d["t"]) / 2) / d["t"], shape.area)]
    if fam == "tee":
        return [
            ("flange", "oneEdge", ((d["bf"] - d["tw"]) / 2) / d["tf"], d["bf"] * d["tf"]),
            ("stem", "oneEdge", (d["d"] - d["tf"]) / d["tw"], (d["d"] - d["tf"]) * d["tw"]),
        ]
    if fam == "angle":
        return [("leg", "oneEdge", max(d["d"], d["b"]) / d["t"], shape.area)]
    return [("solid", "solid", 0.0, shape.area)]


def _lrfd_flexure(
    shape: Any,
    fcy: float,
    e: float,
    bc_group: Any,
    el: Any,
) -> tuple[float, float, float, float, str, list[str]]:
    """Return (mn_x, mn_y, mny_x, mny_y, class_label, notes) for flexure."""
    cap = float(el.flexureShapeCap)
    mny_x = min(fcy * shape.zx, cap * fcy * shape.sx)
    mny_y = min(fcy * shape.zy, cap * fcy * shape.sy)
    bp, dp, cp = _buckling_constants(bc_group.flatCompression, fcy, e)
    bbr, dbr, cbr = _buckling_constants(bc_group.flatFlexure, fcy, e)
    assert cp is not None and cbr is not None
    pb_comp = (float(bc_group.k1), float(bc_group.k2))
    pb_web = (float(el.flexureWebK1), float(el.flexureWebK2))
    d = shape.dims
    fam = shape.family
    notes: list[str] = []
    worst_state = 0  # 0 compact, 1 noncompact, 2 slender

    def _track(lam: float, lam1: float, lam2: float, label: str) -> None:
        nonlocal worst_state
        if lam <= lam1 + 1e-9:
            state, tag = 0, "compact"
        elif lam < lam2:
            state, tag = 1, "noncompact"
        else:
            state, tag = 2, "slender"
        worst_state = max(worst_state, state)
        notes.append(f"{label} λ = {lam:.1f}: {tag}")

    if fam in ("I", "channel"):
        lam_f = ((d["bf"] - d["tw"]) / 2) / d["tf"] if fam == "I" else (d["bf"] - d["tw"]) / d["tf"]
        lam_w = d["h"] / d["tw"]
        fcf, _, lam1f, lam2f = _flat_comp_element(
            lam_f, fcy, bp, dp, cp, float(el.oneEdgeCompression), e, None
        )
        fbw, lam1w, lam2w = _flat_flex_element(
            lam_w, fcy, bbr, dbr, cbr, float(el.bothEdgesFlexure), e, cap, pb_web
        )
        _track(lam_f, lam1f, lam2f, "flange")
        _track(lam_w, lam1w, lam2w, "web (bending)")
        if lam_f <= lam1f + 1e-9 and lam_w <= lam1w + 1e-9:
            mn_x = mny_x
        else:
            i_f = (
                2 * d["bf"] * d["tf"] * ((d["d"] - d["tf"]) / 2) ** 2
                + 2 * d["bf"] * d["tf"] ** 3 / 12
            )
            s_f = min(shape.sx, i_f / (d["d"] / 2))
            s_w = max(0.0, shape.sx - s_f)
            mn_x = min(mny_x, fcf * s_f + fbw * s_w)
        fbf_y, lam1fy, _ = _flat_flex_element(
            lam_f, fcy, bbr, dbr, cbr, float(el.oneEdgeFlexure), e, cap, None
        )
        mn_y = mny_y if lam_f <= lam1fy + 1e-9 else min(mny_y, fbf_y * shape.sy)
    elif fam == "rhs":
        lam_b = d["b"] / d["t"]
        lam_h = d["h"] / d["t"]
        fcb, _, lam1b, lam2b = _flat_comp_element(
            lam_b, fcy, bp, dp, cp, float(el.bothEdgesCompression), e, pb_comp
        )
        fbh, lam1h, lam2h = _flat_flex_element(
            lam_h, fcy, bbr, dbr, cbr, float(el.bothEdgesFlexure), e, cap, pb_web
        )
        _track(lam_b, lam1b, lam2b, "flange")
        _track(lam_h, lam1h, lam2h, "web (bending)")
        if lam_b <= lam1b + 1e-9 and lam_h <= lam1h + 1e-9:
            mn_x = mny_x
        else:
            i_fx = 2 * d["B"] * d["t"] * ((d["H"] - d["t"]) / 2) ** 2
            s_fx = min(shape.sx, i_fx / (d["H"] / 2))
            s_wx = max(0.0, shape.sx - s_fx)
            mn_x = min(mny_x, fcb * s_fx + fbh * s_wx)
        fch, _, lam1hy, _ = _flat_comp_element(
            lam_h, fcy, bp, dp, cp, float(el.bothEdgesCompression), e, pb_comp
        )
        fbb, lam1by, _ = _flat_flex_element(
            lam_b, fcy, bbr, dbr, cbr, float(el.bothEdgesFlexure), e, cap, pb_web
        )
        if lam_h <= lam1hy + 1e-9 and lam_b <= lam1by + 1e-9:
            mn_y = mny_y
        else:
            i_fy = 2 * d["H"] * d["t"] * ((d["B"] - d["t"]) / 2) ** 2
            s_fy = min(shape.sy, i_fy / (d["B"] / 2))
            s_wy = max(0.0, shape.sy - s_fy)
            mn_y = min(mny_y, fch * s_fy + fbb * s_wy)
    elif fam == "chs":
        rb_t = ((d["D"] - d["t"]) / 2) / d["t"]
        bt, dt, _ = _buckling_constants(bc_group.roundCompression, fcy, e)
        btb, dtb, _ = _buckling_constants(bc_group.roundFlexure, fcy, e)
        ct = _round_ct(bt, dt, e, float(el.roundElasticDivisor), float(el.roundImperfectionDivisor))
        fbt, lam1b, ctb = _round_flex_element(
            rb_t,
            fcy,
            btb,
            dtb,
            bt,
            dt,
            ct,
            e,
            cap,
            float(el.roundElasticDivisor),
            float(el.roundImperfectionDivisor),
        )
        _track(rb_t, lam1b, ctb, "wall (bending)")
        mn_x = mn_y = mny_x if rb_t <= lam1b + 1e-9 else min(mny_x, fbt * shape.sx)
    elif fam in ("tee", "angle"):
        lams = (
            [((d["bf"] - d["tw"]) / 2) / d["tf"], (d["d"] - d["tf"]) / d["tw"]]
            if fam == "tee"
            else [max(d["d"], d["b"]) / d["t"]]
        )
        lam_m = max(lams)
        fc_m, _, lam1m, lam2m = _flat_comp_element(
            lam_m, fcy, bp, dp, cp, float(el.oneEdgeCompression), e, None
        )
        _track(lam_m, lam1m, lam2m, "outstand (bending)")
        if lam_m <= lam1m + 1e-9:
            mn_x, mn_y = mny_x, mny_y
        else:
            mn_x = min(mny_x, fc_m * shape.sx)
            mn_y = min(mny_y, fc_m * shape.sy)
    else:
        mn_x, mn_y = mny_x, mny_y
        notes.append("solid: compact")

    class_label = ("compact", "noncompact", "slender")[worst_state]
    return mn_x, mn_y, mny_x, mny_y, class_label, notes


def _lrfd_shear(
    shape: Any, fty: float, e: float, bc_group: Any, el: Any
) -> tuple[float, float, float]:
    """Return (av, fs, vc_factor_free_vn) for shear along y."""
    fsy = float(el.shearYieldFactor) * fty
    bs, ds, cs = _buckling_constants(bc_group.shear, fsy, e)
    assert cs is not None
    d = shape.dims
    fam = shape.family
    if fam in ("I", "channel"):
        av = (d.get("d", 0.0) - 2 * d.get("tf", 0.0)) * d.get("tw", 0.0)
        lam_v = d["h"] / d["tw"]
    elif fam == "rhs":
        av = 2 * d["h"] * d["t"]
        lam_v = d["h"] / d["t"]
    elif fam == "chs":
        av = 0.5 * shape.area
        lam_v = 0.0
    elif fam == "tee":
        av = (d["d"] - d["tf"]) * d["tw"]
        lam_v = (d["d"] - d["tf"]) / d["tw"]
    elif fam == "angle":
        av = d["d"] * d["t"]
        lam_v = d["d"] / d["t"]
    else:
        av = shape.area / 2
        lam_v = 0.0
    if lam_v > 0:
        m_s = float(el.shearWeb)
        lam1 = (bs - fsy) / (m_s * ds)
        lam2 = cs / m_s
        if lam_v <= lam1:
            fs = fsy
        elif lam_v < lam2:
            fs = bs - m_s * ds * lam_v
        else:
            fs = math.pi**2 * e / (m_s * lam_v) ** 2
    else:
        fs = fsy
    return av, fs, fs * av


def haz_share(material: Any) -> float:
    """The share of the cross-section area in the heat-affected zone: 0 unwelded, the
    material's ``hazAreaShare`` when given, otherwise 1 (the whole section, on the safe side)."""
    props = material.aluminium
    if not props.welded:
        return 0.0
    share = getattr(props, "hazAreaShare", None)
    return 1.0 if share is None else min(max(float(share), 0.0), 1.0)


def _blend(unwelded: float, welded: float, share: float) -> float:
    """The weighted average F (1 - Awz / A) + Fw Awz / A."""
    return unwelded * (1.0 - share) + welded * share


def _lrfd_strengths(shape: Any, alloy: Any, lrfd: Any, welded: bool, e: float) -> Any:
    """The member-level nominal strengths of ``lrfdBuckling`` with the unwelded or the welded
    (whole-section) alloy strengths and buckling constants."""
    from types import SimpleNamespace

    phi = lrfd.phi
    el = lrfd.elements
    ftu = float(alloy.Ftuw if welded else alloy.Ftu)
    fty = float(alloy.Ftyw if welded else alloy.Fty)
    fcy = float(alloy.Fcyw if welded else alloy.Fcy)
    tclass = str(lrfd.weldedBucklingClass if welded else alloy.temperClass)
    bc_group = lrfd.bucklingConstants[tclass]

    bc, dc, cc = _buckling_constants(bc_group.column, fcy, e)
    bp, dp, cp = _buckling_constants(bc_group.flatCompression, fcy, e)
    assert cc is not None and cp is not None
    pb_comp = (float(bc_group.k1), float(bc_group.k2))

    # Cross-section element compression stresses (weighted average)
    comp_elems: list[tuple[str, str, float, float, float]] = []
    notes_c: list[str] = []
    total_a = 0.0
    weighted_fc_loc = 0.0
    for ename, ekind, elam, earea in _lrfd_compression_elements(shape):
        if ekind == "oneEdge":
            fc_i, fe_i, _, _ = _flat_comp_element(
                elam, fcy, bp, dp, cp, float(el.oneEdgeCompression), e, None
            )
            notes_c.append(f"{ename} λ = {elam:.1f} (Fc = {fc_i:.1f} MPa)")
        elif ekind == "bothEdges":
            fc_i, fe_i, _, _ = _flat_comp_element(
                elam, fcy, bp, dp, cp, float(el.bothEdgesCompression), e, pb_comp
            )
            notes_c.append(f"{ename} λ = {elam:.1f} (Fc = {fc_i:.1f} MPa)")
        elif ekind == "round":
            bt, dt, _ = _buckling_constants(bc_group.roundCompression, fcy, e)
            ct = _round_ct(
                bt, dt, e, float(el.roundElasticDivisor), float(el.roundImperfectionDivisor)
            )
            fc_i, fe_i, _, _ = _round_comp_element(
                elam,
                fcy,
                bt,
                dt,
                ct,
                e,
                float(el.roundElasticDivisor),
                float(el.roundImperfectionDivisor),
            )
            notes_c.append(f"{ename} Rb/t = {elam:.1f} (Fc = {fc_i:.1f} MPa)")
        else:
            fc_i, fe_i = fcy, math.inf
            notes_c.append("solid (Fc = Fcy)")
        comp_elems.append((ename, ekind, earea, fc_i, fe_i))
        total_a += earea
        weighted_fc_loc += fc_i * earea
    fc_loc = weighted_fc_loc / total_a if total_a > 0 else fcy

    p_ny = float(phi.tensionYield) * fty * shape.area
    p_nu = float(phi.tensionRupture) * float(lrfd.netTension) * shape.area * ftu / float(alloy.kt)
    mn_x, mn_y, mny_x, _, class_label, notes_b = _lrfd_flexure(shape, fcy, e, bc_group, el)
    av, fs, vn_s = _lrfd_shear(shape, fty, e, bc_group, el)
    return SimpleNamespace(
        ftu=ftu, fcy=fcy, bc=bc, dc=dc, cc=cc, comp_elems=comp_elems, total_a=total_a,
        fc_loc=fc_loc, pc_loc=float(phi.compression) * fc_loc * shape.area, p_ny=p_ny,
        p_nu=p_nu, mn_x=mn_x, mny_x=mny_x, mc_x=float(phi.flexure) * mn_x,
        mc_y=float(phi.flexure) * mn_y, class_label=class_label, notes_c=notes_c,
        notes_b=notes_b, av=av, fs=fs, vc=float(phi.shear) * vn_s,
    )  # fmt: skip


def _lrfd_member_buckling(st: Any, lam_col: float, e: float, phi_c: float, area: float):
    """(φ Pn, Fc) of member buckling with the elements' local buckling (weighted average)."""
    fc_mem = _column_stress(lam_col, st.fcy, st.bc, st.dc, st.cc, e)
    weighted_fc = 0.0
    for _, ekind, earea, fc_i, fe_i in st.comp_elems:
        fb_i = min(fc_mem, fc_i)
        if ekind == "bothEdges" and fe_i < fc_mem and fe_i > 0:
            fb_i = min(fb_i, (fe_i ** (1.0 / 3.0)) * (fc_mem ** (2.0 / 3.0)))
        weighted_fc += fb_i * earea
    fc_eff = weighted_fc / st.total_a if st.total_a > 0 else fc_mem
    return phi_c * fc_eff * area, fc_eff


def _lrfd_ltb(st: Any, lam_lt: float, mcr: float, e: float, sx: float) -> float:
    """Mn of lateral-torsional buckling (before φ)."""
    if not (math.isfinite(mcr) and mcr > 0):
        return st.mn_x
    if lam_lt < st.cc:
        me_cc = math.pi**2 * e * sx / st.cc**2
        mnb = st.mny_x * (1.0 - lam_lt / st.cc) + me_cc * (lam_lt / st.cc)
    else:
        mnb = mcr
    return min(mnb, st.mn_x)


def _check_member_lrfd(
    shape: Any, material: Any, stations: Sequence[Any], lengths: Any, kind: str, t: Any
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The checks of one aluminium member under ``lrfdBuckling``. A welded member with part of
    its area in the heat-affected zone takes the weighted average of the unwelded and the
    welded strengths, F = Fn (1 - Awz / A) + Fnw Awz / A, of every resistance."""
    from saengine.design.steel.buckling_curves import critical_moment
    from saengine.design.steel.lengths import cb_from_diagram
    from saengine.design.steel.members import _check, _ratio, _Worst

    key, alloy = alloy_of(material)
    share = haz_share(material)
    welded = share > 0
    lrfd = t.lrfdBuckling
    phi = lrfd.phi
    e, g = float(t.modulus), float(t.shearModulus)
    unw = _lrfd_strengths(shape, alloy, lrfd, False, e) if share < 1 else None
    wel = _lrfd_strengths(shape, alloy, lrfd, True, e) if welded else None
    main = wel if share >= 1 else unw
    assert main is not None

    def mix(name: str) -> float:
        if unw is None:
            return float(getattr(wel, name))
        if wel is None:
            return float(getattr(unw, name))
        return _blend(float(getattr(unw, name)), float(getattr(wel, name)), share)

    fc_loc, pc_loc = mix("fc_loc"), mix("pc_loc")
    p_ny, p_nu = mix("p_ny"), mix("p_nu")
    pt = min(p_ny, p_nu)
    mc_x, mc_y = mix("mc_x"), mix("mc_y")
    av, fs, vc = main.av, mix("fs"), mix("vc")
    cc, bc = main.cc, mix("bc")
    class_label, notes_c, notes_b = main.class_label, main.notes_c, main.notes_b
    haz_note = (
        f"; HAZ {share:.0%} of the area: weighted average of unwelded and welded strengths "
        f"({_clause('hazMember') or 'the pack'})"
        if 0 < share < 1
        else ""
    )
    class_label = class_label + haz_note

    def member_buckling(lam_col: float) -> tuple[float, float]:
        parts = [
            _lrfd_member_buckling(x, lam_col, e, float(phi.compression), shape.area)
            for x in (unw, wel)
            if x is not None
        ]
        if len(parts) == 1:
            return parts[0]
        return _blend(parts[0][0], parts[1][0], share), _blend(parts[0][1], parts[1][1], share)

    def ltb(lam_lt: float, mcr: float) -> float:
        parts = [_lrfd_ltb(x, lam_lt, mcr, e, shape.sx) for x in (unw, wel) if x is not None]
        return parts[0] if len(parts) == 1 else _blend(parts[0], parts[1], share)

    w = {k: _Worst() for k in ("t", "c", "b", "my", "mz", "lt", "v", "s", "i")}
    tens = comp = False
    for st in stations:
        s = np.asarray(st.s, dtype=float)
        mx_arr = np.asarray(st.Mx, dtype=float)
        for k in range(len(s)):
            p = float(st.P[k])
            mx, my = abs(float(st.Mx[k])), abs(float(st.My[k]))
            v = abs(float(st.Vy[k]))
            where = st.where[k]
            _, lx, _ = lengths.effective("x", float(s[k]))
            _, ly, _ = lengths.effective("y", float(s[k]))
            w["my"].offer(
                _ratio(mx, mc_x),
                mx,
                mc_x,
                st.combination,
                f"{class_label}; {where}",
                _clause("bending"),
            )
            w["mz"].offer(
                _ratio(my, mc_y),
                my,
                mc_y,
                st.combination,
                f"{class_label}; {where}",
                _clause("bending"),
            )
            w["v"].offer(
                _ratio(v, vc),
                v,
                vc,
                st.combination,
                f"Av = {av:.0f} mm², Fs = {fs:.1f} MPa; {where}",
                _clause("shear"),
            )
            mb_lt = mc_x
            if mx > 0 and shape.family in ("I", "channel", "tee", "angle", "bar", "rhs"):
                seg = (lengths.ltb_top if float(st.Mx[k]) < 0 else lengths.ltb_bottom).around(
                    float(s[k])
                )
                cb = cb_from_diagram(s, mx_arr, seg[0], seg[1]) if not seg[2] else 1.0
                lb = (seg[1] - seg[0]) * 1e3 * (2 if seg[2] else 1)
                mcr = critical_moment(shape, e, g, lb, cb)
                finite = math.isfinite(mcr) and mcr > 0
                lam_lt = math.pi * math.sqrt(e * shape.sx / mcr) if finite else 0.0
                mb_lt = float(phi.flexure) * ltb(lam_lt, mcr)
                w["lt"].offer(
                    _ratio(mx, mb_lt),
                    mx,
                    mb_lt,
                    st.combination,
                    f"Mcr = {mcr / 1e6:.1f} kN·m, λLT = {lam_lt:.1f}, Cc = {cc:.1f}; {where}",
                    _clause("lateralTorsional"),
                )
            if p < 0:
                tens = True
                w["t"].offer(
                    _ratio(-p, pt),
                    -p,
                    pt,
                    st.combination,
                    f"φPny {p_ny / 1e3:.0f}, φPnu {p_nu / 1e3:.0f} kN; {where}",
                    _clause("tension"),
                )
            n_rd = pc_loc if p > 0 else pt
            sec = _ratio(abs(p), n_rd) + _ratio(mx, mc_x) + _ratio(my, mc_y)
            w["s"].offer(sec, sec, 1.0, st.combination, f"linear; {where}", _clause("combined"))
            if p > 0:
                comp = True
                w["c"].offer(
                    _ratio(p, pc_loc),
                    p,
                    pc_loc,
                    st.combination,
                    f"Fc,loc = {fc_loc:.1f} MPa; {where}",
                    _clause("compression"),
                )
                lam_x = lx / shape.rx if lx > 0 else 0.0
                lam_y = ly / shape.ry if ly > 0 else 0.0
                lam_col = max(lam_x, lam_y)
                p_cb, fc_eff = member_buckling(lam_col)
                w["b"].offer(
                    _ratio(p, p_cb),
                    p,
                    p_cb,
                    st.combination,
                    f"kL/r = {lam_col:.1f}, Fc = {fc_eff:.1f} MPa (Bc {bc:.1f}, Cc {cc:.1f}); {where}",
                    _clause("buckling"),
                )
                mb_x = min(mc_x, mb_lt)
                r = _ratio(p, p_cb) + _ratio(mx, mb_x) + _ratio(my, mc_y)
                w["i"].offer(
                    r,
                    r,
                    1.0,
                    st.combination,
                    f"linear interaction; {where}",
                    _clause("interaction"),
                )
    checks = []
    if tens:
        checks.append(_check("Tension", w["t"], "kN", 1e3))
    if comp:
        checks.append(_check("Compression: cross-section", w["c"], "kN", 1e3))
        checks.append(_check("Compression: buckling", w["b"], "kN", 1e3))
    checks.append(_check("Flexure about x (major)", w["my"], "kN·m", 1e6))
    checks.append(_check("Flexure about y (minor)", w["mz"], "kN·m", 1e6))
    if w["lt"].combination is not None:
        checks.append(_check("Lateral-torsional buckling", w["lt"], "kN·m", 1e6))
    checks.append(_check("Shear along y (depth)", w["v"], "kN", 1e3))
    checks.append(_check("Axial force and flexure (cross-section)", w["s"], "", 1.0))
    if comp:
        checks.append(_check("Axial force and flexure: member buckling", w["i"], "", 1.0))
    for c in checks:
        if c["utilisation"] < 0:
            c.update(utilisation=0.0, ok=True, demand=0.0)
    summary = {
        "alloy": key,
        "f0": mix("fcy"),
        "fu": mix("ftu"),
        "welded": welded,
        "hazShare": share,
        "class": class_label,
        "elements": notes_c + notes_b,
    }
    return checks, summary


def check_member(
    shape: Any, material: Any, stations: Sequence[Any], lengths: Any, kind: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The checks of one aluminium member and its summary."""
    from saengine.design.steel.buckling_curves import critical_moment
    from saengine.design.steel.lengths import cb_from_diagram
    from saengine.design.steel.members import _check, _ratio, _Worst

    t = table()
    if getattr(t, "method", "partialFactors") == "lrfdBuckling":
        return _check_member_lrfd(shape, material, stations, lengths, kind, t)
    key, alloy = alloy_of(material)
    share = haz_share(material)
    welded = share > 0
    f0_parent, fu_parent = float(alloy.f0), float(alloy.fu)
    f0, fu = f0_parent, fu_parent
    f0_ax, fu_ax = f0, fu
    if welded:
        rho_o, rho_u = float(alloy.rhoHazProof), float(alloy.rhoHazUltimate)
        # bending, shear and LTB: the HAZ over the whole section (the moduli with the HAZ need
        # the weld's place); axial force: the area in the HAZ at ρhaz, the rest at the parent
        f0, fu = f0_parent * rho_o, fu_parent * rho_u
        f0_ax, fu_ax = f0_parent * _blend(1.0, rho_o, share), fu_parent * _blend(1.0, rho_u, share)
    g1, g2 = float(t.gammaM1), float(t.gammaM2)
    e, g = float(t.modulus), float(t.shearModulus)
    bclass = alloy.bucklingClass
    # ε = √(250 / fo) of the parent metal (the welded buckling class covers the weld)
    cls_c, rho_c, notes_c = classify(shape, f0_parent, bclass, welded, False)
    cls_b, rho_b, notes_b = classify(shape, f0_parent, bclass, welded, True)
    a = shape.area
    a_eff = a * (rho_c if cls_c == 4 else 1.0)
    wy = {1: shape.zx, 2: shape.zx, 3: shape.sx}.get(cls_b, shape.sx * rho_b)
    wz = {1: shape.zy, 2: shape.zy, 3: shape.sy}.get(cls_b, shape.sy * rho_b)
    no_rd = a * f0_ax / g1
    nu_rd = float(t.netTension) * a * fu_ax / g2
    nc_rd = a_eff * f0_ax / g1
    mcy, mcz = wy * f0 / g1, wz * f0 / g1
    d = shape.dims
    av = {
        "I": (d.get("d", 0) - 2 * d.get("tf", 0)) * d.get("tw", 0),
        "channel": (d.get("d", 0) - 2 * d.get("tf", 0)) * d.get("tw", 0),
        "rhs": a * d.get("H", 1) / (d.get("B", 1) + d.get("H", 1)),
        "chs": 2 * a / math.pi,
    }.get(shape.family, a / 2)
    v_rd = av * f0 / (math.sqrt(3) * g1)
    eps = math.sqrt(float(t.classes.epsilonReference) / f0_parent)
    slender_web = (
        shape.family in ("I", "channel") and d["h"] / d["tw"] > float(t.shearSlenderness) * eps
    )
    alpha_f, lam0_f = t.buckling.flexural[bclass]
    lt_key = "12" if cls_b <= 2 else "34"
    alpha_lt, lam0_lt = t.buckling.lateralTorsional[lt_key]
    xi_y, xi_z, xi_m = t.buckling.interaction
    w = {k: _Worst() for k in ("t", "c", "b", "my", "mz", "lt", "v", "s", "i")}
    tens = comp = False
    for st in stations:
        s = np.asarray(st.s, dtype=float)
        mx_arr = np.asarray(st.Mx, dtype=float)
        for k in range(len(s)):
            p = float(st.P[k])
            mx, my = abs(float(st.Mx[k])), abs(float(st.My[k]))
            v = abs(float(st.Vy[k]))
            where = st.where[k]
            _, lx, _ = lengths.effective("x", float(s[k]))
            _, ly, _ = lengths.effective("y", float(s[k]))
            w["my"].offer(
                _ratio(mx, mcy),
                mx,
                mcy,
                st.combination,
                f"class {cls_b}; {where}",
                _clause("bending"),
            )
            w["mz"].offer(
                _ratio(my, mcz),
                my,
                mcz,
                st.combination,
                f"class {cls_b}; {where}",
                _clause("bending"),
            )
            w["v"].offer(
                _ratio(v, v_rd),
                v,
                v_rd,
                st.combination,
                f"Av = {av:.0f} mm²; {where}",
                _clause("shear"),
            )
            chi_lt = 1.0
            if mx > 0 and shape.family in ("I", "channel", "tee", "angle", "bar"):
                seg = (lengths.ltb_top if float(st.Mx[k]) < 0 else lengths.ltb_bottom).around(
                    float(s[k])
                )
                c1 = cb_from_diagram(s, mx_arr, seg[0], seg[1]) if not seg[2] else 1.0
                mcr = critical_moment(
                    shape, e, g, (seg[1] - seg[0]) * 1e3 * (2 if seg[2] else 1), c1
                )
                lam_lt = math.sqrt(wy * f0 / mcr) if math.isfinite(mcr) and mcr > 0 else 0.0
                chi_lt = _chi(lam_lt, float(alpha_lt), float(lam0_lt))
                mb = chi_lt * mcy
                w["lt"].offer(
                    _ratio(mx, mb), mx, mb, st.combination,
                    f"Mcr = {mcr / 1e6:.1f} kN·m, λ̄LT = {lam_lt:.2f}, χLT = {chi_lt:.3f}; {where}",
                    _clause("lateralTorsional"),
                )  # fmt: skip
            if p < 0:
                tens = True
                cap = min(no_rd, nu_rd)
                w["t"].offer(
                    _ratio(-p, cap),
                    -p,
                    cap,
                    st.combination,
                    f"No,Rd {no_rd / 1e3:.0f}, Nu,Rd {nu_rd / 1e3:.0f} kN; {where}",
                    _clause("tension"),
                )
            n_rd = nc_rd if p > 0 else min(no_rd, nu_rd)
            sec = _ratio(abs(p), n_rd) + _ratio(mx, mcy) + _ratio(my, mcz)
            w["s"].offer(sec, sec, 1.0, st.combination, f"linear; {where}", _clause("combined"))
            if p > 0:
                comp = True
                w["c"].offer(
                    _ratio(p, nc_rd),
                    p,
                    nc_rd,
                    st.combination,
                    f"class {cls_c}; {where}",
                    _clause("compression"),
                )
                ncr_y = math.pi**2 * e * shape.ix / lx**2 if lx > 0 else math.inf
                ncr_z = math.pi**2 * e * shape.iy / ly**2 if ly > 0 else math.inf
                nrk = a_eff * f0_ax
                chis = [
                    _chi(math.sqrt(nrk / n), float(alpha_f), float(lam0_f))
                    if math.isfinite(n)
                    else 1.0
                    for n in (ncr_y, ncr_z)
                ]
                chi = min(chis)
                nb = chi * nc_rd
                w["b"].offer(
                    _ratio(p, nb), p, nb, st.combination,
                    f"buckling class {bclass}, χy = {chis[0]:.3f}, χz = {chis[1]:.3f}; {where}",
                    _clause("buckling"),
                )  # fmt: skip
                r1 = _ratio(p, chis[0] * nc_rd) ** float(xi_y) + _ratio(mx, chi_lt * mcy)
                r2 = (
                    _ratio(p, chis[1] * nc_rd) ** float(xi_z)
                    + _ratio(mx, chi_lt * mcy)
                    + _ratio(my, mcz) ** float(xi_m)
                )
                r = max(r1, r2)
                w["i"].offer(
                    r,
                    r,
                    1.0,
                    st.combination,
                    f"exponents {xi_y:g}, {xi_z:g}, {xi_m:g}; {where}",
                    _clause("interaction"),
                )
    checks = []
    if tens:
        checks.append(_check("Tension", w["t"], "kN", 1e3))
    if comp:
        checks.append(_check("Compression: cross-section", w["c"], "kN", 1e3))
        checks.append(_check("Compression: buckling", w["b"], "kN", 1e3))
    checks.append(_check("Flexure about x (major)", w["my"], "kN·m", 1e6))
    checks.append(_check("Flexure about y (minor)", w["mz"], "kN·m", 1e6))
    if w["lt"].combination is not None:
        checks.append(_check("Lateral-torsional buckling", w["lt"], "kN·m", 1e6))
    checks.append(_check("Shear along y (depth)", w["v"], "kN", 1e3))
    if slender_web:
        checks[-1]["note"] += "; slender web: its shear buckling is not covered (check by hand)"
        checks[-1]["ok"] = False
    checks.append(_check("Axial force and flexure (cross-section)", w["s"], "", 1.0))
    if comp:
        checks.append(_check("Axial force and flexure: member buckling", w["i"], "", 1.0))
    for c in checks:
        if c["utilisation"] < 0:
            c.update(utilisation=0.0, ok=True, demand=0.0)
    summary = {
        "alloy": key,
        "f0": f0,
        "fu": fu,
        "welded": welded,
        "hazShare": share,
        "class": cls_b,
        "elements": notes_c
        + notes_b
        + (
            [
                (
                    f"HAZ {share:.0%} of the area: tension and compression with ρo,haz and ρu,haz on "
                    "that share, bending and shear with the whole section reduced "
                    f"({_clause('hazMember') or 'the pack'})"
                )
            ]
            if 0 < share < 1
            else []
        ),
    }
    return checks, summary


def design_member(
    member_id: str,
    kind: str,
    object_type: Any,
    material: Any,
    pieces: Sequence[Any],
    combinations: Sequence[str],
    turned: bool,
    project: dict[str, Any] | None,
) -> dict[str, Any]:
    """The design report entry of one aluminium member (the steel member's format)."""
    from saengine.design.steel.lengths import MemberLengths, member_lengths, positions
    from saengine.design.steel.members import member_stations
    from saengine.design.steel.properties import shape_properties

    if table() is None:
        raise AluminiumDesignError("aluminium is not covered by the code pack")
    if not pieces:
        raise AluminiumDesignError("not in the analysis results")
    try:
        shape = shape_properties(object_type.profile, False)
    except ValueError as error:
        raise AluminiumDesignError(str(error)) from error
    if project is not None:
        lengths = member_lengths(project, pieces, turned)
    else:
        s, _ = positions(pieces, 2)
        lengths = MemberLengths.simple(float(s[-1] - s[0]))
    stations = member_stations(pieces, combinations, turned)
    checks, summary = check_member(shape, material, stations, lengths, kind)
    joint = getattr(object_type, "aluminiumJoint", None)
    if joint is not None:  # alpha 9 L7: the bolted or welded end joints
        checks += joint_checks(joint, material, stations)
    strength = [c for c in checks if not c["flag"]]
    return {
        "id": member_id,
        "kind": kind,
        "type": object_type.id,
        "members": [p.id for p in pieces],
        "checks": checks,
        "utilisation": max((c["utilisation"] for c in strength), default=0.0),
        "ok": all(c["ok"] for c in strength),
        "material": material.id,
        "aluminium": {"label": shape.label, **summary},
    }


def _joint_row(name: str, demand: float, capacity: float, combo: str | None, note: str, key: str):
    u = demand / capacity if capacity > 0 else (0.0 if demand <= 0 else math.inf)
    u = round(u, 3) if math.isfinite(u) else 99.0
    return {
        "name": name,
        "demand": round(demand / 1e3, 2),
        "capacity": round(capacity / 1e3, 2),
        "unit": "kN",
        "utilisation": u,
        "combination": combo,
        "ok": bool(u <= 1.0),
        "note": note,
        "flag": False,
        "clause": _clause(key),
    }


def end_force(stations: Sequence[Any]) -> tuple[float, str | None]:
    """The largest resultant end force [N] (axial and shear at either end) and its
    combination."""
    worst, combo = 0.0, None
    for st in stations:
        if len(st.s) == 0:
            continue
        for k in (0, len(st.s) - 1):
            v = math.hypot(float(st.Vy[k]), float(st.Vx[k]))
            f = math.hypot(float(st.P[k]), v)
            if f > worst:
                worst, combo = f, st.combination
    return worst, combo


def _joint_checks_lrfd(
    joint: Any, material: Any, t: Any, j: Any, force: float, combo: str | None
) -> list[dict[str, Any]]:
    """End joint checks under ``lrfdBuckling``."""
    key, alloy = alloy_of(material)
    rows: list[dict[str, Any]] = []
    if joint.kind == "bolted":
        bolt = j.bolts.get(joint.boltMaterial)
        if bolt is None:
            raise AluminiumDesignError(
                f"bolt material '{joint.boltMaterial}' is not in the code pack's aluminium joints"
            )
        d = float(joint.boltDiameter)
        d0 = d + float(j.holeClearance)
        n = int(joint.bolts)
        per_bolt = force / n
        a_s = float(bolt.stressArea) * math.pi * d**2 / 4
        fv = float(j.phiBolt) * float(bolt.fsu) * a_s * int(joint.shearPlanes)
        rows.append(
            _joint_row(
                "Joint: bolt shear",
                per_bolt,
                fv,
                combo,
                f"{n} bolts M{d:g} {joint.boltMaterial}, φ Fsu As × {joint.shearPlanes} "
                f"plane(s), As = {a_s:.0f} mm²",
                "bolts",
            )
        )
        fu_b = float(alloy.Ftuw if material.aluminium.welded else alloy.Ftu)
        l_eff = min(
            float(j.bearingEdgeFactor)
            * min(float(joint.endDistance), float(joint.pitch) - 0.5 * d0),
            float(j.bearingMaxFactor) * d,
        )
        fb = float(j.phiBearing) * max(l_eff, 0.0) * float(joint.plate) * fu_b
        rows.append(
            _joint_row(
                "Joint: bearing on the aluminium",
                per_bolt,
                fb,
                combo,
                f"leff = {max(l_eff, 0.0):.1f} mm, Ftu = {fu_b:g} MPa, t = {joint.plate:g} mm",
                "bolts",
            )
        )
        return rows
    fsw = j.weldStrength.get(f"{key}|{joint.filler}") or j.weldStrength.get(joint.filler)
    if fsw is None:
        raise AluminiumDesignError(
            f"filler '{joint.filler}' is not in the code pack's aluminium weld strengths"
        )
    a, length = float(joint.throat), float(joint.weldLength)
    rows.append(
        _joint_row(
            "Joint: fillet welds",
            force,
            float(j.phiWeld) * float(fsw) * a * length,
            combo,
            f"φ Fsw a L, a = {a:g} mm, L = {length:g} mm, Fsw = {float(fsw):g} MPa "
            f"({joint.filler})",
            "welds",
        )
    )
    fsuw = (
        float(alloy.Fsuw)
        if alloy.Fsuw is not None
        else float(t.lrfdBuckling.elements.shearYieldFactor) * float(alloy.Ftuw)
    )
    t_haz = float(joint.hazThickness or joint.plate)
    rows.append(
        _joint_row(
            "Joint: heat-affected zone at the weld",
            force,
            float(j.phiWeld) * fsuw * t_haz * length,
            combo,
            f"φ Fsuw t L, Fsuw = {fsuw:g} MPa on t = {t_haz:g} mm along the welds",
            "haz",
        )
    )
    return rows


def joint_checks(joint: Any, material: Any, stations: Sequence[Any]) -> list[dict[str, Any]]:
    """Alpha 9 L7: the end joint of an aluminium member (the pack's ``aluminium.joints``)
    under the largest resultant end force: bolts in shear and bearing, or fillet welds by
    their throat and the heat-affected zone beside them. A pack without the joints group:
    one row saying they are not covered."""
    t = table()
    j = getattr(t, "joints", None) if t is not None else None
    force, combo = end_force(stations)
    if j is None:
        return [
            {
                "name": "Joint",
                "demand": 0.0,
                "capacity": 0.0,
                "unit": "kN",
                "utilisation": 0.0,
                "combination": None,
                "ok": True,
                "note": "aluminium joints are not covered by the code pack: check by hand",
                "flag": True,
                "clause": "",
            }
        ]
    if getattr(t, "method", "partialFactors") == "lrfdBuckling":
        return _joint_checks_lrfd(joint, material, t, j, force, combo)
    key, alloy = alloy_of(material)
    fu = float(alloy.fu)
    rho_u = float(alloy.rhoHazUltimate)
    g2, gw = float(j.gammaM2), float(j.gammaMw)
    rows: list[dict[str, Any]] = []
    if joint.kind == "bolted":
        bolt = j.bolts.get(joint.boltMaterial)
        if bolt is None:
            raise AluminiumDesignError(
                f"bolt material '{joint.boltMaterial}' is not in the code pack's aluminium joints"
            )
        d = float(joint.boltDiameter)
        d0 = d + float(j.holeClearance)
        n = int(joint.bolts)
        per_bolt = force / n
        a_s = float(bolt.stressArea) * math.pi * d**2 / 4
        fv = float(bolt.alphaV) * float(bolt.fub) * a_s / g2 * int(joint.shearPlanes)
        rows.append(
            _joint_row(
                "Joint: bolt shear",
                per_bolt,
                fv,
                combo,
                f"{n} bolts M{d:g} {joint.boltMaterial}, αv fub As / γM2 × {joint.shearPlanes} "
                f"plane(s), As = {a_s:.0f} mm²",
                "bolts",
            )
        )
        fu_b = fu * rho_u if material.aluminium.welded else fu
        alpha_b = min(
            float(joint.endDistance) / (3 * d0),
            float(joint.pitch) / (3 * d0) - 0.25,
            float(bolt.fub) / fu_b,
            1.0,
        )
        k1 = min(2.8 * float(joint.edgeDistance) / d0 - 1.7, float(j.bearingK1Max))
        fb = max(k1, 0.0) * max(alpha_b, 0.0) * fu_b * d * float(joint.plate) / g2
        rows.append(
            _joint_row(
                "Joint: bearing on the aluminium",
                per_bolt,
                fb,
                combo,
                f"k1 = {k1:.2f}, αb = {alpha_b:.2f}, fu = {fu_b:g} MPa, t = {joint.plate:g} mm",
                "bolts",
            )
        )
        return rows
    fw = j.weldStrength.get(f"{key}|{joint.filler}") or j.weldStrength.get(joint.filler)
    if fw is None:
        raise AluminiumDesignError(
            f"filler '{joint.filler}' is not in the code pack's aluminium weld strengths"
        )
    a, length = float(joint.throat), float(joint.weldLength)
    c = math.sqrt(float(j.weldCriterion))
    # The whole force as shear along the throat: the criterion's least favourable direction.
    rows.append(
        _joint_row(
            "Joint: fillet welds",
            c * force,
            float(fw) * a * length / gw,
            combo,
            f"√{float(j.weldCriterion):g} F / (a L) ≤ fw / γMw, a = {a:g} mm, L = {length:g} mm, "
            f"fw = {float(fw):g} MPa ({joint.filler})",
            "welds",
        )
    )
    t_haz = float(joint.hazThickness or joint.plate)
    rows.append(
        _joint_row(
            "Joint: heat-affected zone at the weld",
            c * force,
            rho_u * fu * t_haz * length / gw,
            combo,
            f"fu,haz = ρu,haz fu = {rho_u:g} × {fu:g} MPa on t = {t_haz:g} mm along the welds "
            "(the force as shear: on the safe side)",
            "haz",
        )
    )
    return rows


def method_lines() -> list[str]:
    t = table()
    if t is None:
        return []
    if getattr(t, "method", "partialFactors") == "lrfdBuckling":
        phi = t.lrfdBuckling.phi
        joints = (
            [
                (
                    f"Aluminium joints ({_clause('bolts')}; {_clause('welds')}; {_clause('haz')}): "
                    f"bolts in shear φ = {float(t.joints.phiBolt):g} "
                    f"and bearing φ = {float(t.joints.phiBearing):g}, fillet welds and welded "
                    f"base metal φ = {float(t.joints.phiWeld):g}, under the largest resultant end "
                    "force."
                )
            ]
            if getattr(t, "joints", None) is not None
            else []
        )
        return joints + [
            (
                f"Aluminium members by LRFD buckling constants ({_clause('chapter')}): "
                f"φty = {float(phi.tensionYield):g}, φtu = {float(phi.tensionRupture):g}, "
                f"φc = {float(phi.compression):g}, φb = {float(phi.flexure):g}, "
                f"φv = {float(phi.shear):g}; alloy and temper strengths (welded members: the "
                "weighted average of the unwelded and welded resistances by the HAZ area share, "
                f"the whole section when not given; {_clause('hazMember')}), buckling constants B, D, C by temper "
                "class, element local buckling with postbuckling and weighted-average member "
                "compression and flexure, lateral-torsional buckling, web shear buckling, and "
                "linear combined interaction, under the ultimate combinations."
            )
        ]
    if getattr(t, "joints", None) is not None:
        joints = [
            (
                f"Aluminium joints ({_clause('bolts')}; {_clause('welds')}; {_clause('haz')}): bolts "
                f"in shear αv fub As / γM2 and bearing k1 αb fu d t / γM2 (γM2 = "
                f"{float(t.joints.gammaM2):g}), fillet welds and the heat-affected zone beside them "
                f"against fw and fu,haz over γMw = {float(t.joints.gammaMw):g}, under the largest "
                "resultant end force."
            )
        ]
    else:
        joints = []
    return joints + [
        (
            f"Aluminium members by partial factors ({_clause('chapter')}): γM1 = {float(t.gammaM1):g}, "
            f"γM2 = {float(t.gammaM2):g}, f0 and fu of the alloy (welded members: ρo,haz and "
            "ρu,haz on the HAZ area share for axial force, the whole section when not given and "
            f"for bending and shear; {_clause('hazMember')}), section classes by β/ε and the buckling class, "
            "class 4 by ρc; tension, compression with flexural buckling (α, λ̄0 of the buckling "
            "class), bending, lateral-torsional buckling with Mcr, shear of non-slender webs, the "
            "combined checks with the code's conservative exponents, under the ultimate "
            "combinations."
        )
    ]
