"""The T-stub component method of bolted moment end plates and column bases: the method a code
pack picks with ``steel.connections.methods`` ``momentEndPlate`` / ``basePlateThickness`` =
``tStub`` (the Eurocodes pack: EN 1993-1-8 Sec 6.2 and 6.3). Every factor is the pack's
``steel.connections.tStub`` group; γM0, γM2, k2 and the bolts are the limit state table's
partial-factor joints (:mod:`saengine.design.steel.joint_resistances`).

**End plates** (:func:`check_end_plate`, flush 2-bolt and extended 4-bolt unstiffened plates on
an I column):

- Each bolt row in tension is an equivalent T-stub of the end plate and of the column flange.
  The effective lengths: the row on the extension leff,cp = min(2π mx, π mx + w, π mx + 2e),
  leff,nc = min(4 mx + 1.25 ex, e + 2 mx + 0.625 ex, bp / 2, w / 2 + 2 mx + 0.625 ex); the row
  next to the beam flange (or a column stiffener) 2π m and α m (α the pack's ``stiffenerAlpha``,
  the chart's least value, on the safe side); a row of an unstiffened column flange 2π m and
  4m + 1.25 e alone, π m + p and 2m + 0.625 e + p/2 as the end of a group.
- T-stub resistance: mode 1 4 Mpl,1 / m, mode 2 (2 Mpl,2 + n ΣFt,Rd) / (m + n), n = emin <=
  1.25 m, mode 3 ΣFt,Rd; without prying (Lb > Lb* = 8.8 m³ As nb / (Σleff,1 tf³)) modes 1-2 =
  2 Mpl,1 / m. Mpl = 0.25 Σleff tf² fy / γM0.
- Each row's Ftr,Rd is the least of the end plate, the column flange, the column web in tension
  ω beff twc fy / γM0 and (rows below the flange) the beam web in tension beff twb fyb / γM0,
  and of the groups less the rows above; the sum is capped by the column web in compression,
  the beam flange in compression Mc,Rd / (h - tfb) and the web panel Vwp,Rd / β; a row above
  1.9 Ft,Rd limits the rows below it to a triangular distribution. Mj,Rd = Σ hr Ftr,Rd.
- The initial stiffness Sj,ini = E zeq² / Σ (1 / ki) with k1 = 0.38 Avc / (β z), k2 = 0.7
  beff,c twc / dc, and per row k3 = 0.7 beff,t twc / dc, k4 = 0.9 leff tfc³ / m³, k5 = 0.9 leff
  tp³ / m³, k10 = 1.6 As / Lb combined by zeq and keq; the joint is rigid at Sj,ini >= kb E Ib
  / Lb (kb 8 braced, 25 unbraced), pinned at <= 0.5 E Ib / Lb, else semi-rigid.

**Column bases** (:func:`check_base_plate`, I columns, the moment about the major axis):
fjd = βj α fcd, α = √(Ac1 / Ac0) <= the pack's largest; c = tp √(fy / (3 fjd γM0)); the
compression T-stub under each flange of (bf + 2c) × (tf + 2c) clipped by the plate edges and
the half web; Nj,Rd = fjd Aeff; the tension T-stub of the plate on the anchor row outside the
flange (modes 1-3 as above, the anchors' Ft,Rd); Mj,Rd by the lever arms zC (flange centre) and
zT (anchor row); the stiffness by k13 = Ec √(beff leff) / (1.275 E), k15, k16.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from typing import Any

from saengine.design.steel import column_side as cs
from saengine.design.steel import joint_resistances as jr

TWO_PI = 2.0 * math.pi


def table() -> Any:
    """The pack's ``tStub`` group (raises when the pack does not give one)."""
    from saengine.design.steel_connections import connection_data

    found = connection_data().tStub
    if found is None:
        raise ValueError("the code pack gives no values for the T-stub component method")
    return found


def _gamma_m0() -> float:
    return float(jr._t().gammaM0)


def _clause(key: str) -> str:
    from saengine.design.steel_connections import clause

    return clause(key).split(" (")[0] or "the code pack"


# ─────────────────────────────────────── T-stub ───────────────────────────────────────


def t_stub(
    leff1: float,
    leff2: float,
    tf: float,
    fy: float,
    m: float,
    e_min: float,
    ft_rd: float,
    n_bolts: int,
    lb: float,
    a_s: float,
) -> tuple[float, str]:
    """Design tension resistance FT,Rd [N] of a T-stub flange (thickness ``tf``) with the
    effective lengths ``leff1`` (mode 1) and ``leff2`` (mode 2) and ``n_bolts`` bolts of Ft,Rd
    ``ft_rd``, and the note naming the governing mode."""
    t = table()
    g0 = _gamma_m0()
    if m <= 0 or leff1 <= 0:
        return 0.0, "m <= 0: the bolts lie inside the weld (not a T-stub)"
    mpl1 = 0.25 * leff1 * tf**2 * fy / g0
    mpl2 = 0.25 * leff2 * tf**2 * fy / g0
    n = min(e_min, t.nOverM * m)
    sum_ft = n_bolts * ft_rd
    lb_star = t.pryingLength * m**3 * a_s * n_bolts / (leff1 * tf**3)
    f3 = sum_ft
    if lb <= lb_star:
        f1 = 4.0 * mpl1 / m
        f2 = (2.0 * mpl2 + n * sum_ft) / (m + n)
        modes = {"mode 1": f1, "mode 2": f2, "mode 3": f3}
        how = "prying"
    else:
        modes = {"modes 1-2 (no prying)": 2.0 * mpl1 / m, "mode 3": f3}
        how = "no prying"
    name = min(modes, key=lambda k: modes[k])
    note = (
        f"{name} {modes[name] / 1e3:.0f} kN ({how}, Lb = {lb:.0f} vs Lb* = {lb_star:.0f} mm; "
        f"leff,1 = {leff1:.0f}, leff,2 = {leff2:.0f}, m = {m:.1f}, n = {n:.1f} mm)"
    )
    return modes[name], note


def _extension_lengths(mx: float, ex: float, w: float, e: float, bp: float) -> tuple[float, float]:
    """(leff,cp, leff,nc) of the bolt row on an end plate's extension (or a base plate's anchor
    row outside the flange)."""
    cp = min(TWO_PI * mx, math.pi * mx + w, math.pi * mx + 2.0 * e)
    nc = min(
        4.0 * mx + 1.25 * ex, e + 2.0 * mx + 0.625 * ex, 0.5 * bp, 0.5 * w + 2.0 * mx + 0.625 * ex
    )
    return cp, nc


def _bolt_length(grip: float, d: float) -> float:
    t = table()
    return grip + 2.0 * t.washer + 0.5 * (t.boltHead + t.boltNut) * d


# ─────────────────────────────────────── end plates ───────────────────────────────────────


def _not_covered(kind: str, why: str) -> dict[str, Any]:
    from saengine.design.steel_connections import _check, _result

    return _result(
        kind,
        [_check(f"{kind}: not covered", 1.0, 0.0, "-", None, why, flag=True)],
        [why],
    )


def check_end_plate(
    c: Any,
    beam: Any,
    beam_material: Any,
    plate_material: Any,
    demands: list[tuple[str | None, float, float]],
    column: Any,
    column_material: Any,
    span: float | None,
) -> dict[str, Any]:
    """End-plate moment connection by the T-stub component method (the format of
    :func:`saengine.design.steel_connections.check_end_plate_moment`)."""
    from saengine.design.steel_connections import (
        _check,
        _governing_vector,
        _result,
        bearing_line,
        bolt_shear_capacity,
        fillet_capacity_per_mm,
        min_edge,
        min_spacing,
        slip_checks,
    )

    if c.configuration not in ("flush2", "extended4"):
        return _not_covered(
            "endPlateMoment",
            f"the T-stub component method of the code pack covers flush and extended "
            f"unstiffened end plates; the {c.configuration} plate is not covered",
        )
    if c.seismic:
        return _not_covered(
            "endPlateMoment",
            "the code pack gives no prequalified (seismic) end-plate design",
        )
    t = table()
    g0 = _gamma_m0()
    ref = _clause("momentEndPlate")
    plate = plate_material or beam_material
    m_row = _governing_vector(demands, 1) or (None, 0.0, 0.0)
    v_row = _governing_vector(demands, 2) or (None, 0.0, 0.0)
    comb_m, m_ed = m_row[0], abs(m_row[1])
    comb_v, v_ed = v_row[0], abs(v_row[2])

    d_b, bfb, tfb, twb = beam.h, beam.b, beam.tf, beam.tw
    tbf = tfb
    tp, bp, w = c.plateThickness, c.plateWidth, c.gauge
    db = c.boltDiameter
    fyp = plate.fy
    extended = c.configuration == "extended4"
    a_s = jr.tensile_area(db)
    ft_rd, ft_note = jr.tension(c.boltGrade, db)
    root2 = math.sqrt(2.0)
    a_f = 0.707 * c.flangeWeldSize if c.flangeWeld == "fillet" else 0.0
    a_w = 0.707 * c.webWeldSize
    red = t.weldReduction

    # End plate geometry (Fig 6.10): m to the web weld, m2 to the flange weld, mx on the
    # extension; e to the plate edge, ex the end distance.
    m_p = (w - twb) / 2.0 - red * a_w * root2
    e_p = (bp - w) / 2.0
    mx = c.pfo - red * a_f * root2
    ex = c.endDistance

    rows: list[dict[str, Any]] = []
    if extended:
        rows.append({"name": "row 1 (extension)", "h": d_b - 0.5 * tbf + c.pfo, "ext": True})
    rows.append(
        {
            "name": f"row {len(rows) + 1} (below the flange)",
            "h": d_b - 1.5 * tbf - c.pfi,
            "ext": False,
        }
    )
    if rows[-1]["h"] <= 0:
        raise ValueError("inner bolt row lies past the beam compression flange")

    col_ok = column is not None and column.shape == "I"
    cm = column_material or beam_material
    tfc = column.tf if col_ok else 0.0
    lb = _bolt_length(tp + tfc, db)
    checks: list[dict[str, Any]] = []
    assumptions = [
        (
            "extended four-bolt end plate (a row on the extension and a row below the flange)"
            if extended
            else "flush two-bolt end plate (one row below the tension flange)"
        )
        + f", by the T-stub component method ({ref})",
        f"bolts {ft_note}, Ft,Rd = {ft_rd / 1e3:.1f} kN, As = {a_s:.0f} mm², Lb = {lb:.0f} mm",
        (
            f"α of the row next to the flange or a stiffener taken {t.stiffenerAlpha:g} (the chart's "
            "least value, on the safe side)"
        ),
        "the beam end is kept rigid in the analysis; see the stiffness classification",
    ]

    # End plate T-stubs and the beam web in tension
    for r in rows:
        if r["ext"]:
            cp, nc = _extension_lengths(mx, ex, w, e_p, bp)
            f, note = t_stub(min(cp, nc), nc, tp, fyp, mx, ex, ft_rd, 2, lb, a_s)
            r["ep"] = (f, f"end plate T-stub (extension): {note}")
            r["leff_ep"], r["m_ep"] = min(cp, nc), mx
            r["wb"] = None
        else:
            cp, nc = TWO_PI * m_p, t.stiffenerAlpha * m_p
            e_min = min(e_p, (column.b - w) / 2.0) if col_ok else e_p
            f, note = t_stub(min(cp, nc), nc, tp, fyp, m_p, e_min, ft_rd, 2, lb, a_s)
            r["ep"] = (f, f"end plate T-stub (next to the flange): {note}")
            r["leff_ep"], r["m_ep"] = min(cp, nc), m_p
            beff = min(cp, nc)
            r["wb"] = (
                beff * twb * beam_material.fy / g0,
                f"beam web in tension beff twb fyb / γM0, beff = {beff:.0f} mm",
            )

    # Column flange T-stubs, column web in tension (rows and the group of an unstiffened
    # flange), compression and the web panel
    group = None
    caps: list[tuple[str, float, str]] = []
    k1 = k2 = math.inf
    beff_c = 0.0
    if col_ok:
        twc, rc, bc, dc = column.tw, column.r, column.b, column.h
        fyc = cm.fy
        m_c = (w - twc) / 2.0 - red * rc
        e_c = (bc - w) / 2.0
        e_min = min(e_c, e_p)
        avc = cs.shear_area(column)
        if c.doublerThickness > 0:
            avc += (dc - 2.0 * (tfc + rc)) * twc
        e1 = c.columnEndDistance
        for i, r in enumerate(rows):
            if c.columnStiffeners:
                cp, nc = TWO_PI * m_c, t.stiffenerAlpha * m_c
                how = "next to a stiffener"
            else:
                cp, nc = TWO_PI * m_c, 4.0 * m_c + 1.25 * e_c
                if e1 is not None and i == 0:
                    near = max(e1 - (c.pfo if extended else -tfb - c.pfi), 0.0)
                    cp = min(cp, math.pi * m_c + 2.0 * near)
                    nc = min(nc, 2.0 * m_c + 0.625 * e_c + near)
                how = "a single row"
            f, note = t_stub(min(cp, nc), nc, tfc, fyc, m_c, e_min, ft_rd, 2, lb, a_s)
            r["cf"] = (f, f"column flange T-stub ({how}): {note}")
            r["leff_cf"], r["m_c"] = min(cp, nc), m_c
            beff = min(cp, nc)
            om, om_note = cs.omega(beff, twc, avc, False)
            r["wc"] = (
                om * beff * twc * fyc / g0,
                f"column web in tension ω beff twc fy / γM0, beff = {beff:.0f} mm, {om_note} = {om:.3f}",
            )
            r["beff_wc"] = beff
        if extended and not c.columnStiffeners:
            p = c.pfo + tfb + c.pfi
            cp_g = 2.0 * (math.pi * m_c + p)
            nc_g = 2.0 * (2.0 * m_c + 0.625 * e_c + 0.5 * p)
            fg, gnote = t_stub(min(cp_g, nc_g), nc_g, tfc, fyc, m_c, e_min, ft_rd, 4, lb, a_s)
            om, _ = cs.omega(min(cp_g, nc_g), twc, avc, False)
            fwg = om * min(cp_g, nc_g) * twc * fyc / g0
            group = (fg, fwg, f"rows 1-2 as a group (p = {p:.0f} mm): column flange {gnote}")
            for r in rows:
                share = min(cp_g, nc_g) / 2.0
                r["leff_cf"] = min(r["leff_cf"], share)
                r["beff_wc"] = min(r["beff_wc"], share)
        # Compression: the column web (unless stiffened) and the beam flange
        sp = 2.0 * tp if extended else tp
        beff_c = tfb + 2.0 * root2 * a_f + 5.0 * (tfc + rc) + sp
        if not c.columnStiffeners:
            om, om_note = cs.omega(beff_c, twc, avc, False)
            sigma = c.columnAxialRatio * fyc
            kwc = 1.0 if sigma <= t.webStressLimit * fyc else max(1.7 - sigma / fyc, 0.0)
            rh, lam = cs.rho(beff_c, dc - 2.0 * (tfc + rc), twc, fyc, cm.E)
            fcwc = om * kwc * rh * beff_c * twc * fyc / g0
            caps.append(
                (
                    "column web in transverse compression",
                    fcwc,
                    (
                        f"ω kwc ρ beff twc fy / γM0, beff = tfb + 2√2 af + 5 (tfc + s) + sp = "
                        f"{beff_c:.0f} mm, {om_note} = {om:.3f}, kwc = {kwc:.2f}, ρ = {rh:.3f} "
                        f"(λp = {lam:.2f})"
                    ),
                )
            )
        beta = 1.0
        vwp = t.panelShare * fyc * avc / (math.sqrt(3.0) * g0)
        caps.append(
            (
                "column web panel in shear",
                vwp / beta,
                (
                    f"Vwp,Rd / β = {t.panelShare:g} fy Avc / (√3 γM0) / β, Avc = {avc:.0f} mm², β = 1 "
                    "(one-sided; a two-sided joint taken so, on the safe side)"
                ),
            )
        )
    else:
        assumptions.append("column side not checked: no I column section given")
    mc_rd = beam.Zx * beam_material.fy / g0
    caps.append(
        (
            "beam flange and web in compression",
            mc_rd / (d_b - tfb),
            (
                f"Mc,Rd / (h - tfb), Mc,Rd = Wpl fy / γM0 = {mc_rd / 1e6:.0f} kN·m (class 1 or 2 "
                "beam)"
            ),
        )
    )

    # Row resistances, the group, the compression cap and the triangular rule
    total = 0.0
    for i, r in enumerate(rows):
        comps = [("end plate", *r["ep"])]
        if r.get("wb"):
            comps.append(("beam web in tension", *r["wb"]))
        if col_ok:
            comps.append(("column flange", *r["cf"]))
            comps.append(("column web in tension", *r["wc"]))
        if group is not None and i == 1:
            comps.append(("column flange, group 1-2 less row 1", group[0] - total, group[2]))
            comps.append(
                (
                    "column web, group 1-2 less row 1",
                    group[1] - total,
                    "ω beff twc fy / γM0 of the group",
                )
            )
        name, f, note = min(comps, key=lambda x: x[1])
        r["F"] = max(f, 0.0)
        r["gov"] = f"{name}: {note}"
        total += r["F"]
    cap_name, cap_value, cap_note = min(caps, key=lambda x: x[1])
    if total > cap_value:
        excess = total - cap_value
        for r in reversed(rows):
            cut = min(excess, r["F"])
            r["F"] -= cut
            excess -= cut
            r["gov"] += f"; reduced for the {cap_name}"
        total = cap_value
    for i, r in enumerate(rows):
        if r["F"] > t.plasticRowLimit * ft_rd:
            for lower in rows[i + 1 :]:
                limit = r["F"] * lower["h"] / r["h"]
                if lower["F"] > limit:
                    lower["F"] = limit
                    lower["gov"] += (
                        f"; triangular below {r['name']} (> {t.plasticRowLimit:g} Ft,Rd)"
                    )
    mj_rd = sum(r["F"] * r["h"] for r in rows)
    row_text = "; ".join(
        f"{r['name']}: h = {r['h']:.0f} mm, Ftr,Rd = {r['F'] / 1e3:.0f} kN ({r['gov']})"
        for r in rows
    )
    checks.append(
        _check(
            "joint moment resistance Mj,Rd",
            m_ed / 1e6,
            mj_rd / 1e6,
            "kN·m",
            comb_m,
            f"{ref}: Mj,Rd = Σ hr Ftr,Rd = {mj_rd / 1e6:.1f} kN·m; {row_text}; ΣFt,Rd <= "
            f"{cap_name} {cap_value / 1e3:.0f} kN ({cap_note})",
        )
    )
    f_c = m_ed / max(rows[-1]["h"] if len(rows) == 1 else d_b - tfb, 1.0)
    for name, value, note in caps:
        checks.append(_check(name, f_c / 1e3, value / 1e3, "kN", comb_m, f"{ref}: {note}"))

    # Shear: the compression-side bolts, bearing; welds
    n_comp = 2 * len(rows)
    phi_vb = bolt_shear_capacity(c.boltGrade, db, 1)
    checks.append(
        _check(
            "compression-side bolt shear",
            v_ed / n_comp / 1e3,
            phi_vb / 1e3,
            "kN",
            comb_v,
            f"Fv,Rd, {n_comp} compression-side bolts in single shear",
        )
    )
    checks += slip_checks(c, "compression-side bolt", v_ed / n_comp, comb_v)
    bear = (
        2.0 * bearing_line(db, tp, plate.fu, 2, c.pfo + tfb + c.pfi, ex)
        if extended
        else 2.0 * bearing_line(db, tp, plate.fu, 1, 0.0, c.pfi + tfb)
    )
    checks.append(
        _check(
            "bearing on the end plate",
            v_ed / 1e3,
            bear / 1e3,
            "kN",
            comb_v,
            "Fb,Rd, compression-side bolts",
        )
    )
    if c.flangeWeld == "fillet":
        l_wf = max(2.0 * bfb - twb, bfb)
        cap_wf = l_wf * fillet_capacity_per_mm(c.flangeWeldSize, c.electrode, 90.0)
        checks.append(
            _check(
                "beam flange welds to the end plate",
                f_c / 1e3,
                cap_wf / 1e3,
                "kN",
                comb_m,
                f"the flange force M / (h - tfb) on fillet welds L = {l_wf:.0f} mm",
            )
        )
    h_w = max(d_b - 2.0 * tfb - 2.0 * beam.r, 1.0)
    cap_ww = 2.0 * h_w * fillet_capacity_per_mm(c.webWeldSize, c.electrode, 0.0)
    checks.append(
        _check(
            "beam web welds to the end plate", v_ed / 1e3, cap_ww / 1e3, "kN", comb_v,
            f"two fillet welds along the web, L = {h_w:.0f} mm each",
        )
    )  # fmt: skip
    checks.append(
        _check(
            "bolt gauge",
            min_spacing(db),
            w,
            "mm",
            None,
            "least bolt spacing",
        )
    )
    checks.append(
        _check(
            "edge distance", min_edge(db, c.shearedEdges), e_p, "mm", None, "least edge distance"
        )
    )
    if extended:
        checks.append(
            _check(
                "end distance", min_edge(db, c.shearedEdges), ex, "mm", None, "least end distance"
            )
        )

    # Stiffness and classification
    e_mod = plate.E
    z_rows = [r["h"] for r in rows]
    keff = []
    for r in rows:
        coef = t.stiffness
        ks = [
            coef["plate"] * r["leff_ep"] * tp**3 / r["m_ep"] ** 3,
            coef["bolts"] * a_s / lb,
        ]
        if col_ok:
            ks.append(coef["flange"] * r["leff_cf"] * tfc**3 / r["m_c"] ** 3)
            if not c.columnStiffeners:
                ks.append(coef["webTension"] * r["beff_wc"] * column.tw / column.h)
        keff.append(1.0 / sum(1.0 / k for k in ks))
    z_eq = sum(k * h * h for k, h in zip(keff, z_rows, strict=True)) / sum(
        k * h for k, h in zip(keff, z_rows, strict=True)
    )
    k_eq = sum(k * h for k, h in zip(keff, z_rows, strict=True)) / z_eq
    if col_ok:
        coef = t.stiffness
        k1 = coef["panel"] * cs.shear_area(column) / (1.0 * z_eq)
        if not c.columnStiffeners:
            k2 = coef["webCompression"] * beff_c * column.tw / column.h
    flex = 1.0 / k1 + 1.0 / k2 + 1.0 / k_eq
    sj = e_mod * z_eq**2 / flex
    cls_note = f"Sj,ini = E zeq² / Σ(1/ki) = {sj / 1e9:.1f} kN·m/mrad (zeq = {z_eq:.0f} mm, keq = {k_eq:.2f} mm"
    cls_note += (
        f", k1 = {k1:.2f}, k2 = {k2:.2f} mm)" if col_ok else "; the column side not included)"
    )
    if span:
        kb = t.rigidBraced if c.frameBraced else t.rigidUnbraced
        ref_s = e_mod * beam.Ix / span
        rigid = kb * ref_s
        pinned = t.pinned * ref_s
        kind = "rigid" if sj >= rigid else ("nominally pinned" if sj <= pinned else "semi-rigid")
        checks.append(
            _check(
                "joint stiffness (rigid classification)",
                rigid / 1e9,
                sj / 1e9,
                "kN·m/mrad",
                None,
                f"{_clause('tStubClassification')}: {cls_note}; {kind}: rigid at Sj,ini >= "
                f"{kb:g} E Ib / Lb = {rigid / 1e9:.1f}, pinned at <= {t.pinned:g} E Ib / Lb = "
                f"{pinned / 1e9:.1f} kN·m/mrad ({'braced' if c.frameBraced else 'unbraced'} frame, "
                f"Lb = {span:.0f} mm)"
                + ("" if kind == "rigid" else "; the analysis keeps the end rigid: model the "
                   "joint's rotational spring"),
                flag=True,
            )
        )  # fmt: skip
        assumptions.append(f"joint classified {kind} by its initial stiffness")
    else:
        assumptions.append(f"{cls_note}; not classified: the beam length is not known")
    mpl = beam.Zx * beam_material.fy / g0
    assumptions.append(
        "full strength"
        if mj_rd >= mpl
        else f"partial strength (Mj,Rd < Mpl,Rd = {mpl / 1e6:.0f} kN·m)"
    )
    return _result("endPlateMoment", checks, assumptions)


# ─────────────────────────────────────── column bases ───────────────────────────────────────


def base_components(c: Any, column: Any, plate: Any) -> dict[str, Any]:
    """The components of a column base about the column's major axis: fjd, c, the compression
    T-stub resistance FC,Rd under one flange and its lever arm zC, the axial resistance Nj,Rd,
    the tension T-stub FT,Rd on the anchor row and its lever arm zT, and the stiffness
    coefficients."""
    t = table()
    g0 = _gamma_m0()
    if column.shape != "I":
        raise ValueError("the T-stub column base of the code pack is for I columns")
    n_len, b_wid, tp = c.length, c.width, c.thickness
    h, bf, tf, tw = column.h, column.b, column.tf, column.tw
    fck = c.concreteStrength
    fcd = t.alphaCC * fck / t.gammaC
    a0 = n_len * b_wid
    a1 = max((c.supportLength or n_len) * (c.supportWidth or b_wid), a0)
    alpha = min(math.sqrt(a1 / a0), t.bearingMax)
    fjd = t.betaJ * alpha * fcd
    cc = tp * math.sqrt(plate.fy / (t.baseSpread * fjd * g0))
    # Compression T-stub under one flange: outward to the plate edge, inward to the half web
    out = min(cc, max((n_len - h) / 2.0, 0.0))
    inward = min(cc, max((h - 2.0 * tf) / 2.0, 0.0))
    beff = tf + out + inward
    leff = min(bf + 2.0 * cc, b_wid)
    fc_rd = fjd * beff * leff
    z_c = h / 2.0 - tf / 2.0 + (out - inward) / 2.0
    web_len = max(h - 2.0 * tf - 2.0 * cc, 0.0)
    a_web = min(tw + 2.0 * cc, b_wid) * web_len
    nj_rd = fjd * (2.0 * beff * leff + a_web)
    fc_fc = column.Zx * plate.fy / g0 / (h - tf)  # column flange and web in compression
    # Tension T-stub: the anchor row outside the flange
    z_t = n_len / 2.0 - c.anchorEdge
    n_t = c.anchors - c.anchors // 2
    a_w = 0.707 * c.weldSize
    mx = z_t - h / 2.0 - t.weldReduction * a_w * math.sqrt(2.0)
    ex = c.anchorEdge
    as_a = jr.tensile_area(float(c.anchorDiameter))
    ft_a = float(jr._t().k2) * c.anchorFu * as_a / float(jr._t().gammaM2)
    lb = t.anchorLength * c.anchorDiameter + tp + t.washer + 0.5 * t.boltNut * c.anchorDiameter
    if mx <= 0:
        ft_rd, t_note = 0.0, "the anchor row is inside the flange: not covered"
        leff_t = 0.0
    else:
        if n_t == 2:
            w = b_wid - 2.0 * c.anchorEdge
            cp, nc = _extension_lengths(mx, ex, w, c.anchorEdge, b_wid)
        else:
            cp = min(n_t * TWO_PI * mx, b_wid)
            nc = min(n_t * (4.0 * mx + 1.25 * ex), b_wid)
        leff_t = min(cp, nc)
        ft_rd, t_note = t_stub(leff_t, nc, tp, plate.fy, mx, ex, ft_a, n_t, lb, as_a)
    coef = t.stiffness
    k13 = t.concreteModulus * math.sqrt(beff * leff) / (coef["concrete"] * plate.E)
    lb_star = t.pryingLength * mx**3 * as_a * n_t / (max(leff_t, 1e-9) * tp**3) if mx > 0 else 0
    prying = lb <= lb_star
    k15_c = coef["basePlate"] if prying else coef["basePlateNoPrying"]
    k15 = k15_c * leff_t * tp**3 / mx**3 if mx > 0 else 0.0
    k16 = (coef["anchors"] if prying else coef["anchorsNoPrying"]) * as_a * n_t / lb
    return {
        "fcd": fcd,
        "alpha": alpha,
        "fjd": fjd,
        "c": cc,
        "beff": beff,
        "leff": leff,
        "FC": min(fc_rd, fc_fc),
        "FCnote": (
            f"FC,Rd = fjd beff leff = {fc_rd / 1e3:.0f} kN (beff = {beff:.0f}, leff = {leff:.0f} mm)"
            + (f", the column flange in compression {fc_fc / 1e3:.0f} kN" if fc_fc < fc_rd else "")
        ),
        "zC": z_c,
        "Nj": nj_rd,
        "FT": ft_rd,
        "FTnote": f"anchor row of {n_t} rods: {t_note}, anchors Ft,Rd = {ft_a / 1e3:.1f} kN each",
        "zT": z_t,
        "k13": k13,
        "k15": k15,
        "k16": k16,
    }


def check_base_plate(
    c: Any,
    column: Any,
    plate: Any,
    demands: list[tuple[str | None, float, float, float]],
    column_length: float | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """The checks and notes of a column base by the T-stub component method under the base
    forces ``[(combination, P [N] compression +, V [N], M [N·mm])]``."""
    from saengine.design.steel_connections import _check

    t = table()
    ref = _clause("basePlateThickness")
    k = base_components(c, column, plate)
    checks: list[dict[str, Any]] = []
    head = (
        f"{ref}: fjd = βj α fcd = {t.betaJ:.3g} × {k['alpha']:.2f} × {k['fcd']:.1f} = "
        f"{k['fjd']:.1f} MPa, c = tp √(fy / ({t.baseSpread:g} fjd γM0)) = {k['c']:.0f} mm"
    )
    worst_n = max(demands, key=lambda r: r[1], default=None)
    if worst_n is not None and worst_n[1] > 0:
        checks.append(
            _check(
                "base plate: axial compression Nj,Rd",
                worst_n[1] / 1e3,
                k["Nj"] / 1e3,
                "kN",
                worst_n[0],
                f"{head}; Nj,Rd = fjd Aeff (two flange T-stubs and the web strip)",
            )
        )
    z = k["zC"] + k["zT"]
    best: tuple[float, dict[str, Any]] | None = None
    for comb, p, _v, m in demands:
        m = abs(m)
        if m <= 0 and p >= 0:
            continue
        zc, zt = k["zC"], k["zT"]
        if p > 0 and m <= p * zc:  # both flanges in compression
            mj = max((k["FC"] - p / 2.0) * 2.0 * zc, 0.0)
            how = "both flanges in compression: Mj,Rd = (FC,Rd - N/2) 2 zC"
        elif p >= 0:  # anchor row in tension, the far flange in compression
            mj = max(min(k["FT"] * z + p * zc, (k["FC"] - p) * z + p * zc), 0.0)
            how = (
                "anchor row in tension, the far flange in compression: Mj,Rd = min(FT,Rd z + N zC,"
                " (FC,Rd - N) z + N zC), z = zC + zT"
            )
        else:  # net uplift: the anchor rows of both sides
            mj = max(k["FT"] * 2.0 * zt + p * zt, 0.0)
            how = "net uplift, the anchor rows in tension: Mj,Rd = FT,Rd 2 zT - |N| zT"
        u = m / mj if mj > 0 else math.inf
        row = {"comb": comb, "m": m, "mj": mj, "how": how, "p": p}
        if best is None or u > best[0]:
            best = (u, row)
    if best is not None:
        b = best[1]
        checks.append(
            _check(
                "base plate: moment resistance Mj,Rd",
                b["m"] / 1e6,
                b["mj"] / 1e6,
                "kN·m",
                b["comb"],
                f"{head}; {b['how']}, N = {b['p'] / 1e3:.0f} kN, zC = {k['zC']:.0f}, zT = "
                f"{k['zT']:.0f} mm; {k['FCnote']}; {k['FTnote']}",
            )
        )
    # Stiffness (one-side tension, the other in compression)
    kt = 1.0 / (1.0 / k["k15"] + 1.0 / k["k16"]) if k["k15"] > 0 and k["k16"] > 0 else 0.0
    kc = k["k13"]
    notes = [
        (
            f"column base by the T-stub component method ({ref}): the moment resultant taken about "
            "the column's major axis (minor-axis bases are not covered by the method)"
        ),
    ]
    if kt > 0 and best is not None:
        e = best[1]["m"] / best[1]["p"] if best[1]["p"] > 0 else math.inf
        ek = (k["zC"] * kc - k["zT"] * kt) / (kc + kt)
        factor = e / (e + ek) if math.isfinite(e) and e + ek > 0 else 1.0
        sj = plate.E * z**2 / (1.0 / kt + 1.0 / kc) * factor
        note = (
            f"Sj,ini = E z² / (1/kT + 1/kC) × e / (e + ek) = {sj / 1e9:.1f} kN·m/mrad (k13 = "
            f"{kc:.1f}, k15 = {k['k15']:.2f}, k16 = {k['k16']:.2f} mm)"
        )
        if column_length:
            rigid = t.baseRigid * plate.E * column.Ix / column_length
            checks.append(
                _check(
                    "base stiffness (rigid classification)",
                    rigid / 1e9,
                    sj / 1e9,
                    "kN·m/mrad",
                    None,
                    f"{_clause('tStubClassification')}: {note}; rigid at Sj,ini >= "
                    f"{t.baseRigid:g} E Ic / Lc = {rigid / 1e9:.1f} kN·m/mrad (Lc = "
                    f"{column_length:.0f} mm); else semi-rigid: the analysis keeps its support",
                    flag=True,
                )
            )
        else:
            notes.append(note)
    return checks, notes
