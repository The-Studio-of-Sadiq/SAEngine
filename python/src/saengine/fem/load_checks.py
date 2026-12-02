"""Load checks of the Loads ribbon: diaphragm flexibility, ponding and rain, roof projection,
live load patterns and envelopes, stair loads and the direction of the model's loads.

Every value a code sets comes from the code pack's ``loadChecks`` table (and the tables it names:
``flood.rain``, ``combinations``, ``areaLoads``); a value the pack leaves empty is *not covered*
and the check says so, never falling back on a number of its own. The functions here take plain
numbers and return plain dicts, so the ribbon features and the tests call them alike.

The few tolerances of the direction audit (:data:`LEAKAGE_WARN`, :data:`LEAKAGE_FAIL`,
:data:`SLOPE_GUARD`) are SAEngine practice: they judge the model's data, not a code's limit.
Units: kN, m, kN/m² (kPa), mm where said.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np

from saengine.codes import context as code_context

#: SAEngine practice: a gravity load's horizontal share (|F_h| / |F|) above this warns, above
#: :data:`LEAKAGE_FAIL` fails (a load modelled in the wrong axis); a lateral load's share off its
#: own axis the same.
LEAKAGE_WARN = 0.01
LEAKAGE_FAIL = 0.10
#: SAEngine practice: a roof steeper than this [deg] is a wall for the projection of loads; the
#: horizontal projection of a near-vertical surface is not meaningful.
SLOPE_GUARD = 85.0

PRACTICE = "SAEngine practice"


def rules() -> Any | None:
    """The pack's ``loadChecks`` table, None when the pack has none."""
    pack = code_context.current()
    return pack.table("loadChecks") if pack.has("loadChecks") else None


def cite(key: str) -> str:
    """The pack's source line of ``loadChecks`` ``key`` (``group.field`` or ``group``)."""
    table = rules()
    if table is None:
        return ""
    sources = getattr(table, "sources", {}) or {}
    return str(sources.get(key) or sources.get(key.split(".")[0]) or "")


def not_covered(what: str) -> str:
    return f"{what}: not covered by the code pack ({code_context.current().name})"


# ───────────────────────────────────────── unit weights ─────────────────────────────────────────


def concrete_weight(reinforcement_percent: float) -> tuple[float | None, str]:
    """(γ [kN/m³], why) of reinforced concrete with ``reinforcement_percent`` % of main bars by
    volume: the pack's ``concreteReinforced`` when it gives one, else ``concretePlain`` +
    ``reinforcementPerPercent`` × ρ; (None, why) when the pack gives neither."""
    table = rules()
    weights = table.unitWeights if table is not None else None
    if weights is None:
        return None, not_covered("concrete unit weight")
    if weights.concreteReinforced is not None:
        return float(weights.concreteReinforced), (
            f"reinforced concrete {weights.concreteReinforced:g} kN/m³ ({cite('unitWeights')})"
        )
    if weights.concretePlain is not None and weights.reinforcementPerPercent is not None:
        gamma = float(weights.concretePlain) + float(weights.reinforcementPerPercent) * float(
            reinforcement_percent
        )
        return gamma, (
            f"{weights.concretePlain:g} + {weights.reinforcementPerPercent:g} × "
            f"{reinforcement_percent:g} % = {gamma:.2f} kN/m³ ({cite('unitWeights')})"
        )
    if weights.concretePlain is not None:
        return float(weights.concretePlain), (
            f"plain concrete {weights.concretePlain:g} kN/m³ ({cite('unitWeights')})"
        )
    return None, not_covered("concrete unit weight")


def steel_weight() -> float | None:
    table = rules()
    weights = table.unitWeights if table is not None else None
    return None if weights is None or weights.steel is None else float(weights.steel)


def aluminium_weight() -> float | None:
    table = rules()
    weights = table.unitWeights if table is not None else None
    return None if weights is None or weights.aluminium is None else float(weights.aluminium)


# ───────────────────────────────────────── diaphragms ─────────────────────────────────────────


def diaphragm_deflection(
    lines: Sequence[tuple[float, float, float]], points: Sequence[tuple[float, float]]
) -> dict[str, Any]:
    """The diaphragm's own in-plane deflection between its vertical lines.

    ``lines``: (position across the load [m], top displacement along the load [mm], storey drift
    [mm]) of each line of vertical elements; ``points``: (position, displacement [mm]) of the
    diaphragm's points. Each point between two lines is measured from the chord joining the two
    lines' top displacements: δ = u − u_chord. The largest |δ| is δMDD, and ΔADVE is the mean
    of the drifts of the two lines bounding it. Points outside the outer lines (cantilevers) are
    left out."""
    ordered = sorted(lines)
    if len(ordered) < 2:
        return {"deflection": None, "drift": None, "at": None, "between": None}
    best: dict[str, Any] = {"deflection": 0.0, "drift": None, "at": None, "between": None}
    for pos, disp in points:
        for (a, ua, da), (b, ub, db) in itertools.pairwise(ordered):
            if a - 1e-6 <= pos <= b + 1e-6 and b - a > 1e-9:
                chord = ua + (ub - ua) * (pos - a) / (b - a)
                delta = disp - chord
                if best["at"] is None or abs(delta) > abs(best["deflection"]):
                    best = {
                        "deflection": delta,
                        "drift": (da + db) / 2,
                        "at": pos,
                        "between": (a, b),
                    }
                break
    if best["at"] is None:
        a, ua, da = ordered[0]
        b, ub, db = ordered[-1]
        best = {"deflection": 0.0, "drift": (da + db) / 2, "at": (a + b) / 2, "between": (a, b)}
    return best


def diaphragm_from_entries(
    span: float, u1: float, u2: float, d1: float, d2: float, u_max: float, x_max: float
) -> dict[str, Any]:
    """:func:`diaphragm_deflection` of one span ``span`` [m] between two lines with top
    displacements ``u1``, ``u2`` and drifts ``d1``, ``d2`` [mm], the diaphragm's largest
    displacement ``u_max`` at ``x_max`` [m] from line 1."""
    return diaphragm_deflection([(0.0, u1, d1), (span, u2, d2)], [(x_max, u_max)])


def classify_diaphragm(
    deflection: float | None,
    drift: float | None,
    kind: str,
    aspect: float,
    irregular: bool,
) -> dict[str, Any]:
    """The diaphragm's class by the pack: the prescriptive types (``rigidTypes`` with span/depth
    at most ``rigidAspect`` and no horizontal irregularity; ``flexibleTypes``) and the
    deflection ratio η = δMDD / ΔADVE (flexible above ``flexibleRatio``, rigid at or below
    ``rigidRatio``, semi-rigid between). Returns {class, ratio, basis, notes, covered}."""
    table = rules()
    rule = table.diaphragm if table is not None else None
    notes: list[str] = []
    out: dict[str, Any] = {"class": None, "ratio": None, "basis": "", "notes": notes}
    if rule is None:
        notes.append(not_covered("diaphragm flexibility"))
        return out
    if rule.flexibleRatio is not None and deflection is not None and drift:
        ratio = abs(deflection) / abs(drift)
        out["ratio"] = ratio
        if ratio > rule.flexibleRatio:
            out["class"] = "FLEXIBLE"
        elif rule.rigidRatio is not None and ratio <= rule.rigidRatio:
            out["class"] = "RIGID"
        else:
            out["class"] = "SEMI-RIGID"
        out["basis"] = (
            f"η = δMDD / ΔADVE = {abs(deflection):.2f} / {abs(drift):.2f} = {ratio:.3f}: flexible "
            f"above {rule.flexibleRatio:g} ({cite('diaphragm.flexibleRatio')})"
            + (
                f", rigid at or below {rule.rigidRatio:g} ({cite('diaphragm.rigidRatio')})"
                if rule.rigidRatio is not None
                else ""
            )
        )
    elif rule.flexibleRatio is None:
        notes.append(not_covered("the deflection ratio classification"))
    prescriptive = None
    if kind in (rule.flexibleTypes or []):
        prescriptive = "FLEXIBLE"
        notes.append(
            f"{kind}: permitted to be idealized as flexible "
            f"({cite('diaphragm.flexibleTypes')}); the further conditions are the engineer's"
        )
    elif kind in (rule.rigidTypes or []):
        if rule.rigidAspect is not None and aspect <= rule.rigidAspect and not irregular:
            prescriptive = "RIGID"
            notes.append(
                f"{kind} with span/depth {aspect:.2f} <= {rule.rigidAspect:g} and no horizontal "
                f"irregularity: permitted to be idealized as rigid ({cite('diaphragm.rigidAspect')})"
            )
        else:
            why = "horizontal irregularity" if irregular else f"span/depth {aspect:.2f}"
            notes.append(f"{kind}: the prescriptive rigid rule does not apply ({why})")
    elif rule.rigidAspect is None and not rule.rigidTypes and not rule.flexibleTypes:
        notes.append(not_covered("a prescriptive diaphragm rule"))
    out["prescriptive"] = prescriptive
    if prescriptive and out["class"] is None:
        out["class"] = prescriptive
        out["basis"] = "prescriptive"
    return out


def displacement_increase(pairs: Iterable[tuple[float, float]]) -> dict[str, Any]:
    """The rigid-diaphragm test by displacement comparison: at every point (u_flexible,
    u_rigid), (u_flexible − u_rigid) / |u_rigid| at most ``displacementIncrease``. Returns
    {limit, worst, index, pass} (limit None: not covered)."""
    table = rules()
    limit = (
        None if table is None or table.diaphragm is None else table.diaphragm.displacementIncrease
    )
    worst, index = None, None
    for i, (flex, rigid) in enumerate(pairs):
        if abs(rigid) < 1e-12:
            continue
        share = (flex - rigid) / abs(rigid)
        if worst is None or share > worst:
            worst, index = share, i
    return {
        "limit": limit,
        "worst": worst,
        "index": index,
        "pass": None if limit is None or worst is None else worst <= limit,
    }


# ───────────────────────────────────────── rain and ponding ─────────────────────────────────────────


def rainfall_flow(intensity: float, area: float) -> float:
    """Q [m³/s] of rainfall ``intensity`` [mm/h] on ``area`` [m²]."""
    return intensity * area / 3.6e6


def weir_head(flow: float, width: float) -> tuple[float | None, str]:
    """(dh [mm], why) over an open scupper of ``width`` [m] passing ``flow`` [m³/s]:
    dh = (Q / (C b))^(2/3); None when the pack has no weir coefficient."""
    table = rules()
    c = None if table is None or table.rain is None else table.rain.weirCoefficient
    if c is None:
        return None, not_covered("the hydraulic head of the drains")
    if width <= 0:
        return None, "the scupper width must be positive"
    head = (flow / (c * width)) ** (2 / 3) * 1000
    return head, (
        f"dh = (Q / ({c:g} b))^(2/3) = ({flow:.4f} / ({c:g} × {width:g}))^(2/3) = "
        f"{head:.1f} mm ({cite('rain.weirCoefficient')})"
    )


def rain_load(static: float, hydraulic: float, ponding: float = 0.0) -> dict[str, Any]:
    """R [kN/m²] = γw (ds + dh [+ dp]) with the depths [mm]: the water's unit weight of the pack's
    ``flood.rain``; the ponding head ``dp`` added where the pack's ``rain.pondingHead`` says so."""
    pack = code_context.current()
    table = rules()
    rain_rule = getattr(pack.table("flood"), "rain", None) if pack.has("flood") else None
    if rain_rule is None or table is None or table.rain is None:
        return {"load": None, "why": not_covered("the rain load")}
    gamma = float(rain_rule.unitWeight)
    with_ponding = bool(table.rain.pondingHead)
    depth = static + hydraulic + (ponding if with_ponding else 0.0)
    load = gamma * depth / 1000
    why = (
        f"R = {gamma:g} × ({static:g} + {hydraulic:.1f}"
        + (f" + {ponding:g}" if with_ponding else "")
        + f") / 1000 = {load:.3f} kN/m² ({cite('rain.pondingHead')})"
    )
    out = {
        "load": load,
        "why": why,
        "unitWeight": gamma,
        "depth": depth,
        "pondingHead": with_ponding,
    }
    if not with_ponding and ponding:
        out["ignored"] = ponding
    return out


def ponding_check(
    primary_span: float,
    primary_inertia: float,
    secondary_span: float,
    secondary_spacing: float,
    secondary_inertia: float,
    joists: bool = False,
    deck_inertia: float | None = None,
) -> dict[str, Any]:
    """The simplified ponding stability check of the pack's ``ponding``: Cp = C Ls Lp⁴ / Ip,
    Cs = C S Ls⁴ / Is (spans and spacings [m], I [mm⁴]), Cp + share × Cs ≤ limit, and the deck's
    Id ≥ deckCoefficient S⁴ [mm⁴/m]. A single pass on the entered stiffness: the deflection of
    the water's weight is not iterated with the model."""
    table = rules()
    rule = table.ponding if table is not None else None
    if rule is None:
        return {"covered": False, "why": not_covered("ponding stability")}
    c = float(rule.primaryCoefficient)
    inertia_s = secondary_inertia
    if joists and rule.joistInertiaShare is not None:
        inertia_s = secondary_inertia * float(rule.joistInertiaShare)
    cp = c * secondary_span * primary_span**4 / primary_inertia
    cs = c * secondary_spacing * secondary_span**4 / inertia_s
    total = cp + float(rule.secondaryShare) * cs
    out: dict[str, Any] = {
        "covered": True,
        "Cp": cp,
        "Cs": cs,
        "sum": total,
        "limit": float(rule.limit),
        "utilisation": total / float(rule.limit),
        "pass": total <= float(rule.limit),
        "secondaryInertiaUsed": inertia_s,
        "why": (
            f"Cp + {rule.secondaryShare:g} Cs = {cp:.4f} + {rule.secondaryShare:g} × {cs:.4f} = "
            f"{total:.4f} <= {rule.limit:g} ({cite('ponding')})"
        ),
    }
    if deck_inertia is not None and rule.deckCoefficient is not None:
        need = float(rule.deckCoefficient) * secondary_spacing**4
        out["deckRequired"] = need
        out["deckPass"] = deck_inertia >= need
    return out


# ───────────────────────────────────────── projection ─────────────────────────────────────────


def projection_basis(kind: str) -> str | None:
    """How the pack gives load ``kind`` (dead, roofLive, snow, wind): "surface", "horizontal",
    "normal" or None (not covered)."""
    table = rules()
    if table is None or table.projection is None:
        return None
    return getattr(table.projection, kind, None)


def project_load(value: float, slope: float, basis: str) -> dict[str, float]:
    """A load ``value`` [kN/m²] on a roof at ``slope`` [deg] given per ``basis``, as the same
    total force per horizontal projection (q_h), per sloping area (q_s) and the sloping
    load's normal and tangential parts (q_n, q_t). Gravity loads (surface, horizontal) act
    vertically; a "normal" load (wind) acts normal to the surface."""
    c, s = math.cos(math.radians(slope)), math.sin(math.radians(slope))
    if basis == "surface":
        q_s = value
        q_h = value / c
    elif basis == "horizontal":
        q_h = value
        q_s = value * c
    elif basis == "normal":
        # Pressure normal to the surface: its total per horizontal projection is p / cos θ,
        # vertical part p, horizontal part p tan θ.
        return {
            "horizontal": value / c,
            "surface": value,
            "normal": value,
            "tangential": 0.0,
            "vertical": value,
            "lateral": value * s / c,
        }
    else:
        raise ValueError(f"unknown basis {basis}")
    return {
        "horizontal": q_h,
        "surface": q_s,
        "normal": q_s * c,
        "tangential": q_s * s,
        "vertical": q_h,
        "lateral": 0.0,
    }


# ───────────────────────────────────────── live load patterns ─────────────────────────────────────────


def pattern_masks(count: int) -> list[tuple[str, list[bool]]]:
    """The arrangements of the live load on ``count`` spans: all, odd, even and each pair of
    adjacent spans (names "All", "Odd", "Even", "Adjacent i-j")."""
    out = [
        ("All", [True] * count),
        ("Odd", [i % 2 == 0 for i in range(count)]),
        ("Even", [i % 2 == 1 for i in range(count)]),
    ]
    for i in range(count - 1):
        out.append((f"Adjacent {i + 1}-{i + 2}", [j in (i, i + 1) for j in range(count)]))
    seen: set[tuple[bool, ...]] = set()
    unique = []
    for name, mask in out:
        if any(mask) and tuple(mask) not in seen:
            seen.add(tuple(mask))
            unique.append((name, mask))
    return unique


def gravity_factors() -> tuple[str, float, float] | None:
    """(name, D factor, L factor) of the pack's gravity strength combination with the largest
    live load factor; None when the pack has none."""
    pack = code_context.current()
    if not pack.has("combinations"):
        return None
    rows = [
        (c.name, float(c.factors.get("D", 0.0)), float(c.factors.get("L", 0.0)))
        for c in pack.table("combinations").gravity
    ]
    rows = [r for r in rows if r[2] > 0]
    return max(rows, key=lambda r: (r[2], r[1])) if rows else None


def unloaded_dead_factor(loaded_dead: float) -> tuple[float | None, str]:
    """The factor on the dead load of the spans without live load: the combination's own
    (``"combination"``) or the pack's number; None when the pack has no rule."""
    table = rules()
    rule = None if table is None or table.pattern is None else table.pattern.unloadedDead
    if rule is None:
        return None, not_covered("the dead load of the unloaded spans")
    if rule == "combination":
        return loaded_dead, f"the combination's factored dead load on all spans ({cite('pattern')})"
    return float(rule), f"{float(rule):g} × dead on the unloaded spans ({cite('pattern')})"


def span_moments(lengths: Sequence[float], loads: Sequence[float]) -> list[dict[str, float]]:
    """Support and largest span moments [kNm] of a continuous beam on knife-edge supports with
    spans ``lengths`` [m] and uniform loads ``loads`` [kN/m] (three-moment equation, ends
    pinned). Returns one dict per span: left, right (support moments, hogging negative) and
    span (largest sagging)."""
    n = len(lengths)
    if n == 1:
        w, l = loads[0], lengths[0]
        return [{"left": 0.0, "right": 0.0, "span": w * l * l / 8}]
    # Unknown interior support moments M1..M(n-1) (hogging negative).
    a = np.zeros((n - 1, n - 1))
    rhs = np.zeros(n - 1)
    for i in range(1, n):
        l1, l2 = lengths[i - 1], lengths[i]
        row = i - 1
        if row > 0:
            a[row, row - 1] = l1
        a[row, row] = 2 * (l1 + l2)
        if row < n - 2:
            a[row, row + 1] = l2
        rhs[row] = -(loads[i - 1] * l1**3 + loads[i] * l2**3) / 4
    m = [0.0, *np.linalg.solve(a, rhs).tolist(), 0.0]
    out = []
    for i in range(n):
        w, l = loads[i], lengths[i]
        ml, mr = m[i], m[i + 1]
        # M(x) = ml + (mr - ml) x / l + w x (l - x) / 2; dM/dx = 0 at x0.
        x0 = l / 2 + (mr - ml) / (w * l) if w > 0 else 0.0
        x0 = min(max(x0, 0.0), l)
        mid = ml + (mr - ml) * x0 / l + w * x0 * (l - x0) / 2
        out.append({"left": ml, "right": mr, "span": max(mid, 0.0)})
    return out


# ───────────────────────────────────────── envelopes ─────────────────────────────────────────


def envelope(
    cases: dict[str, dict[str, float]], combinations: Sequence[tuple[str, dict[str, float]]]
) -> list[dict[str, Any]]:
    """Per component, the largest and least value over ``combinations`` of the elementary
    ``cases`` ({case: {component: value}}), the governing combination and the concurrent values
    of the other components, and whether the sign reverses. A combination naming a case not
    given counts it as zero (noted by the caller)."""
    components: list[str] = []
    for values in cases.values():
        for comp in values:
            if comp not in components:
                components.append(comp)
    combined = []
    for name, factors in combinations:
        vec = {
            comp: sum(f * cases.get(case, {}).get(comp, 0.0) for case, f in factors.items())
            for comp in components
        }
        combined.append((name, vec))
    rows = []
    for comp in components:
        hi = max(combined, key=lambda c: c[1][comp])
        lo = min(combined, key=lambda c: c[1][comp])
        rows.append(
            {
                "component": comp,
                "max": hi[1][comp],
                "maxCombination": hi[0],
                "maxConcurrent": ", ".join(f"{k}={v:.2f}" for k, v in hi[1].items() if k != comp),
                "min": lo[1][comp],
                "minCombination": lo[0],
                "minConcurrent": ", ".join(f"{k}={v:.2f}" for k, v in lo[1].items() if k != comp),
                "reversal": hi[1][comp] > 1e-9 and lo[1][comp] < -1e-9,
            }
        )
    return rows


def parse_case_values(raw: str) -> dict[str, dict[str, float]]:
    """``"D: P=-200, M3=80; L: P=-100, M3=60"`` as {case: {component: value}}."""
    out: dict[str, dict[str, float]] = {}
    for chunk in raw.split(";"):
        if not chunk.strip():
            continue
        case, _, body = chunk.partition(":")
        if not body.strip():
            raise ValueError(chunk)
        values = {}
        for item in body.split(","):
            if item.strip():
                comp, _, value = item.partition("=")
                values[comp.strip()] = float(value)
        out[case.strip()] = values
    return out


# ───────────────────────────────────────── stairs ─────────────────────────────────────────


def stair_dead(gamma: float, waist: float, riser: float, going: float) -> dict[str, float]:
    """Self-weight of a flight per plan area [kN/m²]: the waist γ t / cos θ and the steps
    γ R / 2, with cos θ = G / √(R² + G²) (``waist``, ``riser``, ``going`` [mm])."""
    cos = going / math.hypot(riser, going)
    w = gamma * waist / 1000 / cos
    s = gamma * riser / 2000
    return {
        "cos": cos,
        "slope": math.degrees(math.acos(cos)),
        "waist": w,
        "steps": s,
        "total": w + s,
    }


# ───────────────────────────────────────── load directions ─────────────────────────────────────────


def _axes(coords: dict[int, np.ndarray], element: dict[str, Any]) -> np.ndarray | None:
    from saengine.fem.derive import local_axes

    nodes = element.get("nodes") or []
    if len(nodes) < 2 or nodes[0] not in coords or nodes[1] not in coords:
        return None
    vecxz = element.get("vecxz")
    try:
        return np.asarray(local_axes(coords[nodes[0]], coords[nodes[1]], vecxz), dtype=float)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def audit_directions(
    model: dict[str, Any], gravity: set[str], lateral: dict[str, int]
) -> list[dict[str, Any]]:
    """Each load pattern's net force and the entries pointing the wrong way, in global axes:
    nodal loads by their ``forces[:3]``, member loads (wx, wy, wz per local axes) turned to
    global by the member's axes. ``gravity``: the patterns that should point down (−Z);
    ``lateral``: pattern → its axis (0 X, 1 Y). Returns one row per pattern with status FAIL
    (a gravity load up, or a lateral load mainly off its axis), WARN (a share off the axis
    above :data:`LEAKAGE_WARN`) or PASS."""
    coords = {int(n["id"]): np.asarray(n["coords"], dtype=float) for n in model.get("nodes", [])}
    elements = {int(e["id"]): e for e in model.get("elements", [])}
    axes_cache: dict[int, np.ndarray | None] = {}
    rows = []
    for pattern in model.get("load_patterns", []):
        name = str(pattern.get("name", ""))
        vectors: list[tuple[str, np.ndarray]] = []
        for load in pattern.get("nodal_loads") or []:
            forces = list(load.get("forces") or [])[:3]
            if len(forces) == 3:
                vectors.append((f"node {load.get('node_id')}", np.asarray(forces, dtype=float)))
        for load in pattern.get("element_loads") or []:
            eid = int(load.get("element_id", -1))
            if eid not in axes_cache:
                axes_cache[eid] = _axes(coords, elements[eid]) if eid in elements else None
            axes = axes_cache[eid]
            local = np.array(
                [float(load.get("wx", 0.0)), float(load.get("wy", 0.0)), float(load.get("wz", 0.0))]
            )
            if axes is None:
                vectors.append((f"member {eid} (no axes)", local))
                continue
            vectors.append((f"member {eid}", axes.T @ local))
        net = sum((v for _, v in vectors), np.zeros(3))
        bad, warn, worst = [], 0, 0.0
        kind = "gravity" if name in gravity else ("lateral" if name in lateral else "other")
        for label, vec in vectors:
            size = float(np.linalg.norm(vec))
            if size < 1e-9 or kind == "other":
                continue
            if kind == "gravity":
                off = math.hypot(vec[0], vec[1]) / size
                wrong = vec[2] > 0 and off < 1 - LEAKAGE_FAIL
            else:
                # A lateral case may carry vertical parts (roof wind pressures): only the
                # horizontal part is judged, against the case's own axis.
                axis = lateral[name]
                horizontal = math.hypot(vec[0], vec[1])
                if horizontal < 1e-9:
                    continue
                off = abs(vec[1 - axis]) / horizontal
                wrong = False
            worst = max(worst, off)
            if wrong or off > LEAKAGE_FAIL:
                bad.append(label)
            elif off > LEAKAGE_WARN:
                warn += 1
        if kind == "lateral":
            axis = lateral[name]
            horizontal = math.hypot(net[0], net[1])
            if horizontal > 1e-9 and (
                net[axis] <= 0 or abs(net[1 - axis]) > LEAKAGE_FAIL * horizontal
            ):
                bad.append("net horizontal resultant not along +" + "XY"[axis])
        status = "FAIL" if bad else ("WARN" if warn else "PASS")
        rows.append(
            {
                "pattern": name,
                "kind": kind,
                "entries": len(vectors),
                "netX": float(net[0]),
                "netY": float(net[1]),
                "netZ": float(net[2]),
                "worstOffAxis": worst,
                "flagged": len(bad),
                "warnings": warn,
                "first": bad[0] if bad else "",
                "status": status if kind != "other" else "not checked",
            }
        )
    return rows
