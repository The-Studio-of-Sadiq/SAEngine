"""Settlement of single piles and pile groups (Part 9, deep foundations).

Every number comes from the code pack's ``foundations.piles.settlement`` group and every
clause from the table's ``sources`` (the default pack: BNBC 2020 Part 6 Sec 3.10.5).

Single pile under its working load Q (:func:`single_settlement`), split between the tip and
the shaft in the proportion of the ultimate end bearing and skin friction (Qp = Q Qb / (Qs +
Qb), Qs,w = Q - Qp):

- axial shortening ``Sax = (Qp + a Qs,w) L / (A Ep)``, a by the soil along the shaft (the
  pack's cohesive value for clay and silt, its granular value for sand, weighted by the shares
  of the skin friction);
- at the tip ``Spt = Cp Qp / (D qo)``, Cp from the pack's table by pile kind and the soil at
  the tip (sand and silt by density, clay by consistency, :func:`saengine.soil.piles.
  density_class`), qo the ultimate unit end bearing;
- by the skin friction ``Ssf = Cs Qs,w / (X qo)`` with ``Cs = (intercept + slope L/D) Cp``
  and X the embedded length L or the diameter D by the pack's ``skinDenominator`` (the default
  pack: L, see its note on Eq 6.3.36);
- ``St = Sax + Spt + Ssf``.

Pile group (:func:`group_settlement`):

- short term, the larger of ``Sg = St (B/D)^e1`` (B the group's least width) and
  ``Sg = St n^e2`` (the group settlement ratio);
- long term, the group as a solid foundation at ``blockDepth`` × L below its head under the
  group's load spread 2:1 below it (:func:`saengine.soil.settlement.settlement`): 1D
  consolidation of the clay layers with Cc and e0; for the other layers within the stressed
  depth (clay without them, sand, gravel and silt), the modulus number method (:func:`janbu`)
  with the pack's lower M of the soil's row: ``j = 0``: ``S = H/M ln(σ1'/σ0')``; ``j > 0``:
  ``S = H/(M j) [(σ1'/σr)^j - (σ0'/σr)^j]`` (for a clay with j > 0 the larger of both);
- the total: the short-term (at least the block's immediate settlement) plus the long-term.

Units: m, kN and kPa inside; settlements reported in mm.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from saengine.soil import piles as soil_piles
from saengine.soil.profile import Profile, SoilLayer

# The modulus number method lives with the settlement of the soil (one place).
from saengine.soil.settlement import janbu_strain


def rules() -> Any | None:
    found = soil_piles.pile_rules()
    return found.settlement if found is not None else None


def _cp_key(layer: SoilLayer | None) -> str:
    """The Cp row of the soil at the tip (loose / soft when its class is not known)."""
    if layer is None:
        return "looseSand"
    cls = soil_piles.density_class(layer)
    dense = cls == "dense"
    if layer.behaviour == "cohesive":
        return "stiffClay" if dense else "softClay"
    if layer.soil_type == "silt":
        return "denseSilt" if dense else "looseSilt"
    return "denseSand" if dense else "looseSand"


def single_settlement(
    pile: dict[str, Any],
    load: float,
    profile: Profile,
    modulus: float,
) -> dict[str, Any] | None:
    """Settlement [mm] of one pile (``pile``: :func:`saengine.substructure.piles.single_pile`)
    under the working ``load`` [kN], Ep ``modulus`` [MPa]. None when the pack does not cover
    pile settlement."""
    found = rules()
    if found is None:
        return None
    from saengine.substructure.piles import capacity_kind, section_shape

    kind = pile["kind"]
    d = pile["diameter"] / 1e3
    length = pile["length"] / 1e3
    qs_ult, qb_ult = max(pile["Qs"], 0.0), max(pile["Qb"], 0.0)
    total_ult = qs_ult + qb_ult
    if total_ult <= 0 or load <= 0:
        return {"total": 0.0, "Sax": 0.0, "Spt": 0.0, "Ssf": 0.0, "note": "no load or capacity"}
    qp = load * qb_ult / total_ult
    qs = load - qp
    area = section_shape(kind, d, pile.get("shape"))[1]
    # a: weighted by the skin friction carried in cohesive and in granular layers
    cohesive = sum(r["Qs"] for r in pile["layers"] if _cohesive(profile, r["layer"]))
    share = cohesive / qs_ult if qs_ult > 0 else 1.0
    a = share * found.axialShare["cohesive"] + (1 - share) * found.axialShare["granular"]
    s_ax = (qp + a * qs) * length / (area * modulus * 1e3)
    tip_layer = profile.layer_at(pile["tip"] / 1e3 + 1e-6)
    key = _cp_key(tip_layer)
    cp = found.cp[capacity_kind(kind)][key]
    qo = pile["qb"]
    if qo <= 0:
        s_pt = s_sf = 0.0
        note = "no end bearing at the tip: Spt and Ssf not computed"
    else:
        s_pt = cp * qp / (d * qo)
        cs = (found.csIntercept + found.csSlope * length / d) * cp
        span = length if found.skinDenominator == "length" else d
        s_sf = cs * qs / (span * qo)
        note = None
    total = s_ax + s_pt + s_sf
    return {
        "load": round(load, 1),
        "Qp": round(qp, 1),
        "QsWorking": round(qs, 1),
        "a": round(a, 3),
        "Ep": round(modulus),
        "Cp": cp,
        "soil": key,
        "Sax": round(s_ax * 1e3, 2),
        "Spt": round(s_pt * 1e3, 2),
        "Ssf": round(s_sf * 1e3, 2),
        "total": round(total * 1e3, 2),
        "note": note,
        "method": (
            f"St = Sax + Spt + Ssf; Ssf = Cs Qs / ({'L' if span == length else 'D'} qo)"
            if qo > 0
            else "St = Sax"
        ),
    }


def _cohesive(profile: Profile, index: int) -> bool:
    layer = next((x for x in profile.layers if x.index == index), None)
    return layer is not None and layer.behaviour == "cohesive"


def janbu(
    profile: Profile,
    df: float,
    b: float,
    l_: float,
    q: float,
    depth: float,
    skip: set[int],
) -> tuple[float, list[dict[str, Any]]]:
    """Long-term settlement [m] by the modulus number method of the layers within ``depth``
    below ``df`` not in ``skip`` (their indexes), under q [kPa] on B × L [m] spread 2:1."""
    from saengine.soil.settlement import stress_increase

    found = rules()
    if found is None:
        return 0.0, []
    total = 0.0
    rows: dict[int, dict[str, Any]] = {}
    steps = max(1, math.ceil(depth / 0.25))
    h = depth / steps
    for k in range(steps):
        z = df + (k + 0.5) * h
        layer = profile.layer_at(z)
        if layer is None or layer.index in skip or layer.behaviour == "rock":
            continue
        s0 = max(profile.sigma_v_eff(z), 1e-6)
        s1 = s0 + stress_increase(q, b, l_, z - df)
        strain, row = janbu_strain(layer, s0, s1, found)
        if row is None:
            continue
        ds = strain * h
        total += ds
        r = rows.setdefault(
            layer.index,
            {"layer": layer.index, "soilType": layer.soil_type, "row": row.id, "M": row.M[1],
             "j": row.j, "settlement": 0.0},
        )  # fmt: skip
        r["settlement"] += ds * 1e3
    for r in rows.values():
        r["settlement"] = round(r["settlement"], 2)
    return total, sorted(rows.values(), key=lambda r: r["layer"])


def group_settlement(
    profile: Profile,
    pile: dict[str, Any],
    count: int,
    bg: float,
    lg: float,
    load: float,
    modulus: float,
) -> dict[str, Any]:
    """Settlement [mm] of a group of ``count`` piles, outline Bg × Lg [m] under the total
    working ``load`` [kN] (see the module notes): ``{"total", "shortTerm", "longTerm",
    "single", "block", "janbu", "permissible", ...}``."""
    from saengine.soil.settlement import influence_depth, rounded, settlement

    found = rules()
    head, length = pile["head"] / 1e3, pile["length"] / 1e3
    depth_share = found.blockDepth if found is not None else 2 / 3
    df = head + depth_share * length
    q = load / (bg * lg)
    block = rounded(settlement(profile, bg, lg, df, q))
    result: dict[str, Any] = {**block, "block": dict(block)}
    if found is None:
        result["method"] = soil_piles.pack_name() + ": pile settlement not covered"
        return result
    single = single_settlement(pile, load / max(count, 1), profile, modulus)
    d = pile["diameter"] / 1e3
    st = single["total"] if single else 0.0
    by_width = st * (min(bg, lg) / d) ** found.groupWidthExponent if count > 1 else st
    by_count = st * count**found.groupCountExponent if count > 1 else st
    short = max(by_width, by_count)
    immediate = block["immediate"]
    # the layers the block's consolidation covered (clay with Cc and e0, or estimated there by
    # the same modulus numbers)
    covered = set(block.get("consolidated", []))
    depth = influence_depth(profile, bg, lg, df, q)
    janbu_total, janbu_rows = janbu(profile, df, bg, lg, q, depth, covered)
    long_term = block["consolidation"] + block.get("secondary", 0.0) + janbu_total * 1e3
    total = max(short, immediate) + long_term
    result.update(
        {
            "total": round(total, 2),
            "shortTerm": round(short, 2),
            "shortByWidth": round(by_width, 2),
            "shortByCount": round(by_count, 2),
            "longTerm": round(long_term, 2),
            "janbu": round(janbu_total * 1e3, 2),
            "janbuLayers": janbu_rows,
            "single": single,
            "method": (
                f"short term: the larger of St (B/D)^{found.groupWidthExponent:g} and St "
                f"n^{found.groupCountExponent:g} (at least the block's immediate settlement), "
                f"single pile St = Sax + Spt + Ssf; long term: the group as a solid block at "
                f"{depth_share:.3g} L, consolidation of clay with Cc and e0, the modulus number "
                f"method for the other layers ({soil_piles.pack_name()}: "
                f"{soil_piles.pile_clause('settlement.groupWidthExponent').split(':')[0]})"
            ),
        }
    )
    return result


# ─────────────────────── interaction factors (Poulos / Randolph-Wroth) ───────────────────────


def interaction_rules() -> Any | None:
    """The pack's ``foundations.piles.settlement.interaction`` rules, or None when not covered."""
    found = rules()
    return getattr(found, "interaction", None) if found is not None else None


def randolph_wroth_single(
    diameter_m: float,
    length_m: float,
    soil_modulus_mpa: float,
    pile_modulus_mpa: float | None = None,
    *,
    nu: float | None = None,
    rho: float | None = None,
    rm_factor: float | None = None,
    eta: float | None = None,
) -> dict[str, float]:
    """Single-pile elastic head stiffness and flexibility by Randolph & Wroth (1978).

    Returns ``{"k1_kn_m", "s1_m_per_kn", "rm_m", "r0_m", "zeta", "gl_kpa", "mu_l", "nu",
    "rho", "rm_factor"}``.
    """
    ir = interaction_rules()
    if ir is None:
        raise ValueError(
            f"{soil_piles.pack_name()}: pile-group interaction factor parameters are not covered"
        )
    if diameter_m <= 0 or length_m <= 0 or soil_modulus_mpa <= 0:
        raise ValueError("pile diameter, length and soil modulus must be positive")
    nu_v = float(ir.poissonRatio if nu is None else nu)
    rho_v = float(ir.homogeneityFactor if rho is None else rho)
    rm_f = float(ir.rmFactor if rm_factor is None else rm_factor)
    eta_v = float(ir.baseEta if eta is None else eta)
    ep_mpa = float(ir.defaultPileModulus if pile_modulus_mpa is None else pile_modulus_mpa)
    if ep_mpa <= 0:
        raise ValueError("pile Young's modulus must be positive")

    r0 = diameter_m / 2.0
    gl_mpa = soil_modulus_mpa / (2.0 * (1.0 + nu_v))
    gl_kpa = gl_mpa * 1e3
    rm = max(rm_f * length_m * rho_v * (1.0 - nu_v), float(ir.minRadiusRatio) * r0)
    zeta = math.log(rm / r0)
    lam = ep_mpa / gl_mpa
    l_r0 = length_m / r0
    mu_l = math.sqrt(2.0 / (zeta * lam)) * l_r0
    tanh_term = math.tanh(mu_l) / mu_l if mu_l > 1e-9 else 1.0
    xi = 1.0
    num = (4.0 * eta_v / ((1.0 - nu_v) * xi)) + (2.0 * math.pi * rho_v / zeta) * tanh_term * l_r0
    den = 1.0 + (4.0 * eta_v / (math.pi * lam * (1.0 - nu_v) * xi)) * tanh_term * l_r0
    k1 = gl_kpa * r0 * (num / den)
    return {
        "k1_kn_m": k1,
        "s1_m_per_kn": 1.0 / k1,
        "rm_m": rm,
        "r0_m": r0,
        "zeta": zeta,
        "gl_kpa": gl_kpa,
        "mu_l": mu_l,
        "nu": nu_v,
        "rho": rho_v,
        "rm_factor": rm_f,
    }


def interaction_factor(spacing_m: float, r0_m: float, rm_m: float) -> float:
    """Elastic interaction factor α(s) = ln(rm/s) / ln(rm/r0) for r0 < s < rm (Randolph-Wroth)."""
    if spacing_m <= r0_m:
        return 1.0
    if spacing_m >= rm_m or rm_m <= r0_m:
        return 0.0
    return math.log(rm_m / spacing_m) / math.log(rm_m / r0_m)


def _pile_roles(coords: np.ndarray) -> list[str]:
    """Classify each pile as 'single', 'corner', 'edge', or 'interior' from its plan coords."""
    n = len(coords)
    if n <= 1:
        return ["single"] * n
    xs, ys = coords[:, 0], coords[:, 1]
    x_span = float(xs.max() - xs.min())
    y_span = float(ys.max() - ys.min())
    tol_x = max(1e-4, 1e-3 * x_span)
    tol_y = max(1e-4, 1e-3 * y_span)
    x_ext = (np.abs(xs - xs.min()) <= tol_x) | (np.abs(xs - xs.max()) <= tol_x)
    y_ext = (np.abs(ys - ys.min()) <= tol_y) | (np.abs(ys - ys.max()) <= tol_y)
    roles: list[str] = []
    for i in range(n):
        if x_span <= 1e-4:
            roles.append("corner" if y_ext[i] else "interior")
        elif y_span <= 1e-4:
            roles.append("corner" if x_ext[i] else "interior")
        elif x_ext[i] and y_ext[i]:
            roles.append("corner")
        elif x_ext[i] or y_ext[i]:
            roles.append("edge")
        else:
            roles.append("interior")
    return roles


def pile_group_interaction(
    positions_m: list[tuple[float, float]],
    diameter_m: float,
    length_m: float,
    total_load_kn: float,
    soil_modulus_mpa: float,
    *,
    cap_stiffness: str = "rigid",
    mx_knm: float = 0.0,
    my_knm: float = 0.0,
    pile_modulus_mpa: float | None = None,
    soil_column: str = "sand",
    structure_type: str = "rcc",
    wall_length_height: float | None = None,
    pile_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Pile group settlement, cap tilt, efficiency and pile load sharing by Poulos /
    Randolph-Wroth elastic interaction factors.

    Solves the linear superposition system ``w_i = s1 * sum_j(alpha_ij * P_j)``:
    - ``cap_stiffness == "rigid"``: equal-plane settlement ``w_i = w0 + theta_y * dx_i - theta_x * dy_i``
      with vertical and moment equilibrium ``sum P_i = P``, ``sum P_i dx_i = My``,
      ``sum P_i dy_i = -Mx``;
    - ``cap_stiffness == "flexible"``: equal pile loads (or linear moment distribution when moments
      are non-zero) giving individual pile settlements ``w_i``.
    """
    from saengine.design.check import _check
    from saengine.substructure import shallow_rules

    if not positions_m:
        raise ValueError("pile group interaction needs at least one pile position")
    if total_load_kn < 0:
        raise ValueError("total vertical load must not be negative")
    if cap_stiffness not in ("rigid", "flexible"):
        raise ValueError(f"cap_stiffness must be 'rigid' or 'flexible', got {cap_stiffness!r}")

    ir = interaction_rules()
    if ir is None:
        raise ValueError(
            f"{soil_piles.pack_name()}: pile-group interaction factor parameters are not covered"
        )
    ep_mpa = float(ir.defaultPileModulus if pile_modulus_mpa is None else pile_modulus_mpa)
    single = randolph_wroth_single(diameter_m, length_m, soil_modulus_mpa, ep_mpa)
    s1 = single["s1_m_per_kn"]
    k1 = single["k1_kn_m"]
    r0 = single["r0_m"]
    rm = single["rm_m"]

    coords = np.asarray(positions_m, dtype=float).reshape(-1, 2)
    n = len(coords)
    centroid = coords.mean(axis=0)
    rel = coords - centroid

    alpha = np.eye(n, dtype=float)
    for i in range(n):
        for j in range(i + 1, n):
            dist = float(math.hypot(coords[i, 0] - coords[j, 0], coords[i, 1] - coords[j, 1]))
            a_ij = interaction_factor(dist, r0, rm)
            alpha[i, j] = a_ij
            alpha[j, i] = a_ij
    flex = s1 * alpha

    dx = rel[:, 0]
    dy = rel[:, 1]
    notes: list[str] = []

    if cap_stiffness == "rigid":
        cols = [np.ones(n, dtype=float)]
        rhs = [float(total_load_kn)]
        active = ["w0"]
        if float(np.sum(dx**2)) > 1e-12:
            cols.append(dx)
            rhs.append(float(my_knm))
            active.append("theta_y")
        elif abs(my_knm) > 1e-6:
            notes.append("all piles share the same X coordinate: My is not resisted by the group")
        if float(np.sum(dy**2)) > 1e-12:
            cols.append(-dy)
            rhs.append(float(mx_knm))
            active.append("theta_x")
        elif abs(mx_knm) > 1e-6:
            notes.append("all piles share the same Y coordinate: Mx is not resisted by the group")
        b_mat = np.column_stack(cols)
        try:
            f_inv_b = np.linalg.solve(flex, b_mat)
        except np.linalg.LinAlgError:
            f_inv_b = np.linalg.pinv(flex) @ b_mat
        k_cap = b_mat.T @ f_inv_b
        try:
            q_vec = np.linalg.solve(k_cap, np.asarray(rhs, dtype=float))
        except np.linalg.LinAlgError:
            q_vec = np.linalg.pinv(k_cap) @ np.asarray(rhs, dtype=float)
        w_m = b_mat @ q_vec
        try:
            loads = np.linalg.solve(flex, w_m)
        except np.linalg.LinAlgError:
            loads = np.linalg.pinv(flex) @ w_m
        theta_y = float(q_vec[active.index("theta_y")]) if "theta_y" in active else 0.0
        theta_x = float(q_vec[active.index("theta_x")]) if "theta_x" in active else 0.0
        tilt_rad = math.hypot(theta_x, theta_y)
    else:
        if abs(mx_knm) < 1e-9 and abs(my_knm) < 1e-9:
            loads = np.full(n, float(total_load_kn) / n, dtype=float)
        else:
            moment_mat = rel.T @ rel
            coeffs = np.linalg.pinv(moment_mat, rcond=1e-9) @ np.array(
                [my_knm, -mx_knm], dtype=float
            )
            loads = float(total_load_kn) / n + rel @ coeffs
        w_m = flex @ loads
        tilt_rad = 0.0

    w_mm = w_m * 1e3
    w_avg_mm = float(np.mean(w_mm))
    w_max_mm = float(np.max(w_mm))
    w_min_mm = float(np.min(w_mm))
    diff_mm = max(0.0, w_max_mm - w_min_mm)

    max_ang = 0.0
    for i in range(n):
        for j in range(i + 1, n):
            dist = float(math.hypot(coords[i, 0] - coords[j, 0], coords[i, 1] - coords[j, 1]))
            if dist > 1e-9:
                max_ang = max(max_ang, abs(float(w_m[i] - w_m[j])) / dist)

    if cap_stiffness == "flexible":
        tilt_rad = max_ang

    avg_load = float(total_load_kn) / n
    w1_avg_mm = s1 * avg_load * 1e3
    rs = (w_avg_mm / w1_avg_mm) if w1_avg_mm > 1e-12 else 1.0
    efficiency = (1.0 / rs) if rs > 1e-12 else 1.0
    group_k_kn_mm = (float(total_load_kn) / w_avg_mm) if w_avg_mm > 1e-12 else (n * k1 / 1e3)

    roles = _pile_roles(coords)
    ids = pile_ids if pile_ids and len(pile_ids) == n else [f"P{i + 1}" for i in range(n)]
    pile_rows = []
    for i in range(n):
        share_pct = (100.0 * float(loads[i]) / total_load_kn) if total_load_kn > 0 else (100.0 / n)
        pile_rows.append(
            {
                "id": ids[i],
                "role": roles[i],
                "xM": round(float(coords[i, 0]), 3),
                "yM": round(float(coords[i, 1]), 3),
                "loadKn": round(float(loads[i]), 2),
                "sharePct": round(share_pct, 2),
                "settlementMm": round(float(w_mm[i]), 3),
            }
        )

    corner_loads = [float(loads[i]) for i, r in enumerate(roles) if r == "corner"]
    interior_loads = [float(loads[i]) for i, r in enumerate(roles) if r == "interior"]
    min_load = float(np.min(loads))
    max_load = float(np.max(loads))
    corner_centre_ratio: float | None = None
    if corner_loads and interior_loads:
        mean_corner = sum(corner_loads) / len(corner_loads)
        mean_interior = sum(interior_loads) / len(interior_loads)
        if mean_interior > 1e-6:
            corner_centre_ratio = round(mean_corner / mean_interior, 3)
    elif min_load > 1e-6:
        corner_centre_ratio = round(max_load / min_load, 3)

    # Reference span for differential settlement check
    if n > 1:
        idx_max = int(np.argmax(w_mm))
        idx_min = int(np.argmin(w_mm))
        span_m = float(
            math.hypot(
                coords[idx_max, 0] - coords[idx_min, 0], coords[idx_max, 1] - coords[idx_min, 1]
            )
        )
        if span_m <= 1e-6:
            span_m = max(
                float(coords[:, 0].max() - coords[:, 0].min()),
                float(coords[:, 1].max() - coords[:, 1].min()),
                diameter_m,
            )
    else:
        span_m = 0.0

    checks: list[dict[str, Any]] = []
    limit_info = shallow_rules.settlement_limit(
        structure_type, "isolated", soil_column, wall_length_height
    )
    limit_clause = shallow_rules.clause("settlementLimits")
    soil_label = "plastic clay" if soil_column == "plasticClay" else "sand and hard clay"
    if limit_info is not None:
        limit, row_label = limit_info
        checks.append(
            _check(
                "Total group settlement",
                w_max_mm,
                limit.total,
                "mm",
                None,
                f"interaction-factor group maximum ({cap_stiffness} cap); {row_label} on "
                f"{soil_label}: {limit.total:g} mm ({limit_clause})",
            )
        )
        if n > 1 and span_m > 0:
            checks.append(
                _check(
                    "Differential settlement",
                    diff_mm,
                    limit.differential * span_m * 1e3,
                    "mm",
                    None,
                    f"across span L = {span_m:.2f} m; {row_label} on {soil_label}: "
                    f"{limit.differential:g} L ({limit_clause})",
                )
            )
            checks.append(
                _check(
                    "Angular distortion / cap tilt",
                    max_ang * 1e3,
                    limit.angular * 1e3,
                    "‰",
                    None,
                    f"max pairwise δ/L ({tilt_rad * 1e3:.3f} ‰ cap tilt); {row_label} on "
                    f"{soil_label}: 1/{1.0 / limit.angular:.0f} ({limit_clause})",
                )
            )
    else:
        notes.append(
            f"{soil_piles.pack_name()} gives no settlement limits for structure type "
            f"'{structure_type}'"
        )

    int_clause = soil_piles.pile_clause("settlement.interaction")
    notes.append(
        f"Method: Randolph-Wroth single-pile closed form (K1 = {k1:.0f} kN/m, "
        f"s1 = {s1 * 1e3:.4f} mm/kN, Es = {soil_modulus_mpa:g} MPa, Ep = {ep_mpa:g} MPa, "
        f"ν = {single['nu']:g}, ρ = {single['rho']:g}, rm = {single['rm_factor']:g} L ρ (1-ν) = "
        f"{rm:.2f} m) with logarithmic interaction α(s) = ln(rm/s)/ln(rm/r0); "
        f"{cap_stiffness} cap superposition ({int_clause})."
    )
    if min_load < 0:
        notes.append(
            f"Minimum pile load is {min_load:.1f} kN (uplift/tension under applied moments)."
        )

    ok = all(c["ok"] for c in checks if not c["flag"])
    utilisation = max(
        (c["utilisation"] for c in checks if not c["flag"] and c["utilisation"] is not None),
        default=0.0,
    )

    return {
        "capStiffness": cap_stiffness,
        "pileCount": n,
        "diameterMm": round(diameter_m * 1e3, 1),
        "lengthM": round(length_m, 3),
        "soilModulusMpa": round(soil_modulus_mpa, 2),
        "pileModulusMpa": round(ep_mpa, 1),
        "totalLoadKn": round(float(total_load_kn), 2),
        "mxKnm": round(float(mx_knm), 2),
        "myKnm": round(float(my_knm), 2),
        "soilColumn": soil_column,
        "structureType": structure_type,
        "rmM": round(rm, 3),
        "singlePile": {
            "k1KnPerM": round(k1, 2),
            "s1MmPerKn": round(s1 * 1e3, 6),
            "rmM": round(rm, 3),
            "r0M": round(r0, 4),
            "zeta": round(single["zeta"], 4),
            "nu": single["nu"],
            "rho": single["rho"],
            "rmFactor": single["rm_factor"],
        },
        "groupStiffnessKnPerMm": round(group_k_kn_mm, 3),
        "maxSettlementMm": round(w_max_mm, 3),
        "minSettlementMm": round(w_min_mm, 3),
        "avgSettlementMm": round(w_avg_mm, 3),
        "differentialMm": round(diff_mm, 3),
        "capTiltPerMille": round(tilt_rad * 1e3, 4),
        "maxAngularDistortionPerMille": round(max_ang * 1e3, 4),
        "settlementRatioRs": round(rs, 4),
        "groupEfficiency": round(efficiency, 4),
        "loadShare": {
            "minLoadKn": round(min_load, 2),
            "maxLoadKn": round(max_load, 2),
            "avgLoadKn": round(avg_load, 2),
            "cornerToCentreRatio": corner_centre_ratio,
            "maxToAvgRatio": round((max_load / avg_load) if avg_load > 1e-9 else 1.0, 3),
            "minToAvgRatio": round((min_load / avg_load) if avg_load > 1e-9 else 1.0, 3),
        },
        "piles": pile_rows,
        "checks": checks,
        "ok": ok,
        "utilisation": round(utilisation, 3),
        "notes": notes,
    }
