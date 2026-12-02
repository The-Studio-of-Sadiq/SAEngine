"""Screwed timber joints by the limit state method (``timber.limitState.screws`` of the code
pack; the Eurocodes pack: EN 1995-1-1 8.2.2, 8.2.3, 8.3.1, 8.5.1 and 8.7). Every number is the
pack's.

One screw in single shear through a side plate into the member (the member's strength class,
ρk):

- effective diameter def = 1.1 d1 (the root diameter); up to the pack's small diameter the
  nail rules apply (fh,k = 0.082 ρk d^-0.3 not pre-drilled, 0.082 (1 - 0.01 d) ρk pre-drilled,
  no grain-angle effect), above it the bolt rules (fh,α,k = fh,0,k / (k90 sin²α + cos²α));
- yield moment My,Rk = 0.3 fu,k def^2.6;
- withdrawal fax,k = 0.52 d^-0.5 lef^-0.1 ρk^0.8, Fax,Rk = kd fax,k d lef / (1.2 cos²α +
  sin²α), kd = min(d / 8, 1), α = 90° (the screw across the grain); the rope effect Fax,Rk / 4
  at most the pack's share of the Johansen part;
- a timber side plate t1 into a penetration t2 (single shear, modes a-f of 8.2.2, β = 1: the
  same timber); a steel plate thin (ts <= 0.5 d: modes a, b), thick (ts >= d: modes c, d, e)
  or interpolated between;
- per row n_ef = n^kef (nail rules, kef by a1 / d) or min(n, n^0.9 (a1 / 13 d)^0.25) (bolt
  rules); Fv,Rd = rows × n_ef × Fv,Rk kmod / γM; axially n_ef = n^0.9;
- combined (Fax,Ed / Fax,Rd)² + (Fv,Ed / Fv,Rd)² <= 1;
- the spacings a1 (along), a2 (across), a3 (end), a4 (edge) by the angle of the force.

Units: N, mm, MPa, kg/m³.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from typing import Any

from saengine.design.timber.members import TimberDesignError


def table() -> Any | None:
    from saengine.design.timber import limit_state

    t = limit_state.table()
    return getattr(t, "screws", None) if t is not None else None


def effective_diameter(d: float, d1: float | None) -> float:
    t = table()
    root = d1 if d1 else t.rootShare * d
    return t.effectiveDiameter * root


def embedment(rho_k: float, d_ef: float, alpha: float, predrilled: bool, hardwood: bool) -> float:
    """fh,k [MPa] at ``alpha`` [rad] to the grain."""
    t = table()
    a, b, c = t.embedment
    if d_ef <= t.smallDiameter:
        if predrilled:
            return a * (1.0 - c * d_ef) * rho_k
        return a * rho_k * d_ef**b
    f0 = a * (1.0 - c * d_ef) * rho_k
    k1, k2 = t.k90["hardwood" if hardwood else "softwood"]
    k90 = k1 + k2 * d_ef
    return f0 / (k90 * math.sin(alpha) ** 2 + math.cos(alpha) ** 2)


def yield_moment(fu: float, d_ef: float) -> float:
    a, b = table().yieldMoment
    return a * fu * d_ef**b


def withdrawal(d: float, lef: float, rho_k: float, angle: float = math.pi / 2) -> float:
    """Fax,Rk [N] of one screw with threaded length ``lef`` at ``angle`` to the grain."""
    w = table().withdrawal
    fax = (
        w["coefficient"] * d ** w["diameterExp"] * lef ** w["lengthExp"] * rho_k ** w["densityExp"]
    )
    kd = min(d / w["kdDiameter"], 1.0)
    return kd * fax * d * lef / (w["cosFactor"] * math.cos(angle) ** 2 + math.sin(angle) ** 2)


def _rope(johansen: float, fax: float) -> float:
    return johansen + min(fax / 4.0, table().ropeShare * johansen)


def shear_steel(ts: float, d: float, t1: float, fh: float, my: float, fax: float):
    """(Fv,Rk [N], mode) of one screw, steel plate ``ts`` into timber ``t1`` (single shear)."""
    t = table()
    thin = {
        "a": 0.4 * fh * t1 * d,
        "b": _rope(1.15 * math.sqrt(2.0 * my * fh * d), fax),
    }
    thick = {
        "c": fh * t1 * d,
        "d": _rope(fh * t1 * d * (math.sqrt(2.0 + 4.0 * my / (fh * d * t1**2)) - 1.0), fax),
        "e": _rope(2.3 * math.sqrt(my * fh * d), fax),
    }
    f_thin = min(thin.items(), key=lambda x: x[1])
    f_thick = min(thick.items(), key=lambda x: x[1])
    lo, hi = t.steelThin * d, t.steelThick * d
    if ts <= lo:
        return f_thin[1], f"thin plate, mode {f_thin[0]}"
    if ts >= hi:
        return f_thick[1], f"thick plate, mode {f_thick[0]}"
    share = (ts - lo) / (hi - lo)
    value = f_thin[1] + share * (f_thick[1] - f_thin[1])
    return value, f"plate between thin and thick (modes {f_thin[0]}/{f_thick[0]} interpolated)"


def shear_timber(t1: float, t2: float, d: float, fh1: float, fh2: float, my: float, fax: float):
    """(Fv,Rk [N], mode) of one screw, timber side ``t1`` into ``t2`` (single shear)."""
    beta = fh2 / fh1
    r = t2 / t1
    base = fh1 * t1 * d
    c_ = (
        base
        / (1 + beta)
        * (math.sqrt(beta + 2 * beta**2 * (1 + r + r**2) + beta**3 * r**2) - beta * (1 + r))
    )
    d_ = (
        1.05
        * base
        / (2 + beta)
        * (math.sqrt(2 * beta * (1 + beta) + 4 * beta * (2 + beta) * my / (fh1 * d * t1**2)) - beta)
    )
    e_ = (
        1.05
        * fh1
        * t2
        * d
        / (1 + 2 * beta)
        * (
            math.sqrt(2 * beta**2 * (1 + beta) + 4 * beta * (1 + 2 * beta) * my / (fh1 * d * t2**2))
            - beta
        )
    )
    f_ = 1.15 * math.sqrt(2 * beta / (1 + beta)) * math.sqrt(2 * my * fh1 * d)
    modes = {
        "a": fh1 * t1 * d,
        "b": fh2 * t2 * d,
        "c": _rope(c_, fax),
        "d": _rope(d_, fax),
        "e": _rope(e_, fax),
        "f": _rope(f_, fax),
    }
    name = min(modes, key=lambda k: modes[k])
    return modes[name], f"mode {name}"


def effective_number(n: int, a1: float, d_ef: float) -> tuple[float, str]:
    """n_ef of ``n`` screws in a row along the grain at spacing ``a1``."""
    t = table()
    if n <= 1:
        return float(n), "one screw in the row"
    if d_ef <= t.smallDiameter:
        pts = sorted(t.nefSmall)
        ratio = a1 / d_ef
        if ratio <= pts[0][0]:
            kef = pts[0][1]
        elif ratio >= pts[-1][0]:
            kef = pts[-1][1]
        else:
            kef = pts[0][1]
            for (x0, y0), (x1, y1) in itertools.pairwise(pts):
                if x0 <= ratio <= x1:
                    kef = y0 + (y1 - y0) * (ratio - x0) / (x1 - x0)
                    break
        return n**kef, f"n^kef, kef = {kef:.3f} at a1 = {ratio:.1f} d"
    a, b = t.nefBolt
    value = min(n, n**a * (a1 / (b * d_ef)) ** 0.25)
    return value, f"min(n, n^{a:g} (a1 / {b:g} d)^0.25)"


def spacing_rules(d: float, alpha: float, predrilled: bool, steel: bool) -> dict[str, float]:
    """The least a1, a2, a3t, a3c, a4t, a4c [mm] at ``alpha`` to the grain."""
    t = table()
    if d > t.smallDiameter:
        key = "bolt"
    else:
        key = ("smallPredrilled" if predrilled else "small") + ("Under5" if d < 5 else "")
        if key not in t.spacing:
            key = key.replace("Under5", "")
    rows = t.spacing.get(key)
    if rows is None:
        raise TimberDesignError(f"the code pack gives no screw spacings '{key}'")
    c, s = abs(math.cos(alpha)), abs(math.sin(alpha))
    out = {}
    for name, (c0, cc, cs, least) in rows.items():
        out[name] = max((c0 + cc * c + cs * s) * d, least)
    if steel and key != "bolt":
        out["a1"] *= t.steelSpacing
        out["a2"] *= t.steelSpacing
    return out


def check(
    joint: Any,
    section: Any,
    rho_k: float,
    hardwood: bool,
    stations: Sequence[Any],
    kmods: Sequence[tuple[float, str]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The check rows of a member's screwed end joints: ``kmods`` each combination's (kmod,
    note) in the order of ``stations``; the rows in the limit state row format."""
    from saengine.design.timber import limit_state as ls
    from saengine.design.timber.connections import end_forces

    t = table()
    ref = ls._clause("screws")
    if t is None:
        return [
            ls._row(
                "Screwed joint", 0.0, 0.0, 1.0, "kN", None,
                "not covered: the code pack gives no screw values for its limit state method",
                ref, flag=True,
            )
        ], {}  # fmt: skip
    d = float(joint.diameter)
    d_ef = effective_diameter(d, joint.rootDiameter)
    fu = float(joint.screwFu or t.screwFu)
    my = yield_moment(fu, d_ef)
    lef = float(joint.penetration)
    t1 = lef  # the screw's penetration into the member
    steel = joint.sideMaterial == "steel"
    ts = float(joint.sideThickness)
    fax_rk = withdrawal(d, lef, rho_k)
    rows_n = max(int(joint.rowCount), 1)
    per_row = max(math.ceil(joint.count / rows_n), 1)
    n_ef, n_note = effective_number(per_row, float(joint.spacing), d_ef)
    gm = t.gammaM
    forces = end_forces(stations)
    order = {st.combination: i for i, st in enumerate(stations)}

    def per_screw(alpha: float) -> tuple[float, str]:
        fh = embedment(rho_k, d_ef, alpha, joint.predrilled, hardwood)
        if steel:
            return shear_steel(ts, d_ef, t1, fh, my, fax_rk)
        return shear_timber(ts, t1, d_ef, fh, fh, my, fax_rk)

    worst = None
    for name, end, p, v in forces:
        f = math.hypot(p, v)
        if f <= 0:
            continue
        alpha = math.atan2(v, abs(p))
        k, k_note = kmods[order.get(name, 0)] if kmods else (1.0, "")
        fv, mode = per_screw(alpha)
        cap = rows_n * n_ef * fv * k / gm
        u = f / cap if cap > 0 else math.inf
        if worst is None or u > worst[0]:
            worst = (u, f, cap, name, end, alpha, fv, mode, k, k_note)
    out: list[dict[str, Any]] = []
    summary: dict[str, Any] = {"type": "screws", "diameter": d, "count": joint.count}
    title = f"Joint: {joint.count} screws {d:g} mm per end in {rows_n} row(s), single shear" + (
        ", steel side plate" if steel else ", timber side plate"
    )
    if worst is not None:
        u, f, cap, name, end, alpha, fv, mode, k, k_note = worst
        out.append(
            ls._row(
                title, u, f / 1e3, cap / 1e3, "kN", name,
                f"{end}: α = {math.degrees(alpha):.0f}° to the grain; Fv,Rk = {fv:.0f} N per "
                f"screw ({mode}; def = {d_ef:.2f} mm, My,Rk = {my:.0f} N·mm, Fax,Rk = "
                f"{fax_rk:.0f} N, ρk = {rho_k:g}); n_ef = {n_ef:.2f} per row ({n_note}); "
                f"× kmod {k:g} ({k_note}) / γM {gm:g}",
                ref,
            )
        )  # fmt: skip
        summary["FvRk"] = round(fv, 1)
        fax_ed = float(joint.withdrawal) * 1e3
        if fax_ed > 0:
            n_total = rows_n * per_row
            n_ax = n_total**t.nefAxial
            fax_rd = n_ax * fax_rk * k / gm
            out.append(
                ls._row(
                    "Screw withdrawal", fax_ed / fax_rd, fax_ed / 1e3, fax_rd / 1e3, "kN", name,
                    f"Fax,Rd = n^{t.nefAxial:g} kd fax,k d lef / (...) kmod / γM, n_ef = "
                    f"{n_ax:.2f}; the head pull-through and the screw's tension: not checked "
                    "(the product's values)",
                    ref,
                )
            )  # fmt: skip
            comb = (fax_ed / fax_rd) ** 2 + (f / cap) ** 2
            out.append(
                ls._row(
                    "Screws: axial and lateral combined", comb, comb, 1.0, "", name,
                    "(Fax,Ed / Fax,Rd)² + (Fv,Ed / Fv,Rd)² <= 1",
                    ref,
                )
            )  # fmt: skip
        rules = spacing_rules(d_ef, alpha, joint.predrilled, steel)
        minimum = t.withdrawal["minLength"] * d
        out.append(
            ls._row(
                "Screw threaded penetration", minimum / lef, minimum, lef, "mm", None,
                f"lef >= {t.withdrawal['minLength']:g} d for the withdrawal resistance", ref,
            )
        )  # fmt: skip
        tension = any(p < 0 for _, _, p, _ in forces)
        a3 = rules["a3t"] if tension else rules["a3c"]
        for label, need, have in (
            ("Screw spacing along the grain a1", rules["a1"], float(joint.spacing)),
            ("Screw rows across the grain a2", rules["a2"], float(joint.rowSpacing)),
            (f"Screw end distance a3 ({'loaded' if tension else 'unloaded'} end)", a3,
             float(joint.endDistance)),
            ("Screw edge distance a4", max(rules["a4t"], rules["a4c"]), float(joint.edgeDistance)),
        ):  # fmt: skip
            if label.startswith("Screw rows") and rows_n == 1:
                continue
            out.append(
                ls._row(
                    label, need / have if have > 0 else math.inf, need, have, "mm", None,
                    f"at α = {math.degrees(alpha):.0f}°"
                    + (", steel side plate" if steel else ""),
                    ref,
                )
            )  # fmt: skip
    return out, summary
