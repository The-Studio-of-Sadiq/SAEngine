"""The life-safety checks of the fire protection chapter: the building's classification, the
fire resistance its structure needs against what it has, the means of escape of each storey,
the compartments, the active systems and the fire-fighting access (checks FP-01 to FP-12).

Every value comes from the code pack's ``fireSafety`` table
(:class:`saengine.codes.fire_safety_tables.FireSafetyTable`); where the table leaves a value out
the check says "not covered" and assumes nothing. The default pack's table defers to its
``fireResistance`` table for the construction types and their ratings and to its ``fire`` table
for the high-rise definition and the systems (the fire protection design's requirements,
:mod:`saengine.fire.requirements`); a pack whose codes give no fire regulation marks its table
``practice``, and the chapter says so.

The checks read what the project already has:

- the storeys' use, area, largest undivided area and sprinklers (07 MEP fire stories, else the
  storey uses of Plumbing and Coordination; the slabs of 06 BIM);
- the construction type (02 Project Settings > Construction);
- the stairs of 06 BIM with their flight widths (04 Objects), the exit doors of 05 Floor Plan;
- the members' least sizes (04 Objects, by the pack's ``fireResistance`` least sizes);
- 07 MEP ``fire.lifeSafety``: occupants, exits, travel and dead-end distances, exit separation,
  the floor's diagonal, widths, the access road and the hydrant, ratings provided.

A check without its input is "not checked" (never a pass). Utilisation = demand / capacity: the
travel distance against its limit, the required exits, widths and separation against those
provided.
"""

from __future__ import annotations

import math
from typing import Any

from saengine.mep import code_pack

TABLE = "fireSafety"

#: The structural elements of the fire resistance schedule (key, label).
ELEMENTS = (
    ("columns", "Columns"),
    ("beams", "Beams and girders"),
    ("floors", "Floors"),
    ("roof", "Roof"),
    ("walls", "Bearing walls"),
    ("exitEnclosures", "Exit stair enclosures"),
    ("shafts", "Shafts"),
)
SYSTEM_LABELS = {
    "sprinklers": "Automatic sprinklers",
    "hydrant": "Standpipes (hydrant risers)",
    "automaticAlarm": "Automatic detection and alarm",
    "manualAlarm": "Manual fire alarm",
}


# ─────────────────────────────── helpers ───────────────────────────────


def _check(
    fp: str,
    name: str,
    demand: float | None,
    capacity: float | None,
    unit: str,
    note: str,
    clause: str,
    *,
    state: str | None = None,
    ok: bool | None = None,
) -> dict[str, Any]:
    """A check row. ``state``: "notChecked" or "notCovered" (no pass, no fail); otherwise
    ``ok`` (a yes/no check) or demand <= capacity (capacity 0: not permitted)."""
    util: float | None = None
    if state is None and ok is None:
        if demand is None or capacity is None:
            state = "notChecked"
        elif capacity <= 0:
            ok = demand <= 0
            util = 0.0 if ok else None
        else:
            util = demand / capacity
            ok = util <= 1.0 + 1e-9
    status = (
        "not checked"
        if state == "notChecked"
        else "not covered"
        if state == "notCovered"
        else "OK"
        if ok
        else "FAIL"
    )
    return {
        "id": fp,
        "name": name,
        "demand": demand,
        "capacity": capacity,
        "unit": unit,
        "utilisation": util,
        "ok": bool(ok) if state is None else None,
        "status": status,
        "note": note,
        "clause": clause,
    }


def _pick(pair: list[float | None] | None, sprinklered: bool) -> float | None:
    return None if pair is None else pair[1 if sprinklered else 0]


def _fmt(value: float | None, digits: int = 1) -> str:
    if value is None or not isinstance(value, int | float) or not math.isfinite(value):
        return "–"
    return f"{value:,.{digits}f}"


def _hours(value: float | None) -> str:
    return "–" if value is None else f"{value:g} h"


def occupancy_row(table: Any, group: str) -> tuple[str, Any] | tuple[None, None]:
    """The table's row of an occupancy group: the group itself, else its letter."""
    for key in (group, group[:1]):
        row = table.occupancies.get(key)
        if row is not None:
            return key, row
    return None, None


def _source(table: Any, row: Any, field: str, key: str | None = None) -> str:
    """The clause of ``field`` of an occupancy row (its own ``sources``, else the table's)."""
    if row is not None and field in row.sources:
        return str(row.sources[field])
    return str(table.clauses.get(key or field, ""))


def _matches(groups: list[str] | None, group: str) -> bool:
    return groups is None or any(group == g or group[:1] == g for g in groups)


def _rating_at(rows: list[Any] | None, storeys: int) -> float | None:
    if not rows:
        return None
    chosen = None
    for r in sorted(rows, key=lambda r: r.minStoreys):
        if storeys >= r.minStoreys:
            chosen = float(r.hours)
    return chosen


# ─────────────────────────────── the building ───────────────────────────────


def _stories(mep: Any, building: Any, report: dict[str, Any] | None) -> tuple[list[dict], list]:
    """The storeys with their use, group, area, undivided area, level [m] and sprinklers."""
    from saengine.electrical.demand import story_area
    from saengine.fire.report import fire_stories
    from saengine.plumbing import tables as plumbing_tables

    entries, notes = fire_stories(mep)
    reported = {r["story"]: r for r in (report or {}).get("stories") or []}
    order = building.ordered() if building.known else [e.story for e in entries]
    rows = []
    for e in entries:
        if building.known and e.story not in building.stories:
            continue
        area = e.area or (story_area(e.story, building, order)[0] if building.known else 0.0)
        occupancy = plumbing_tables.OCCUPANCIES.get(e.occupancy)
        group = occupancy.group if occupancy is not None else "E1"
        level = (
            building.height(e.story) / 1000.0
            if building.known
            else float(order.index(e.story)) * 3.0
            if e.story in order
            else 0.0
        )
        sprinklered = e.sprinklered
        if sprinklered is None and e.story in reported:
            sprinklered = reported[e.story].get("sprinklered")
        rows.append(
            {
                "story": e.story,
                "name": building.names.get(e.story, e.story) if building.known else e.story,
                "use": occupancy.label if occupancy is not None else str(e.occupancy),
                "group": group,
                "area": float(area or 0.0),
                "undivided": float(e.undivided or area or 0.0),
                "level": level,
                "sprinklered": bool(sprinklered),
            }
        )
    rows.sort(key=lambda r: r["level"])
    return rows, notes


def _construction(table: Any, settings: Any) -> tuple[str, Any, str]:
    """The construction type id, its row ({label, group}) and where the types come from."""
    construction = getattr(settings, "construction", None) if settings is not None else None
    type_id = str(getattr(construction, "constructionType", "") or "")
    if table.constructionTypes is not None:
        return (
            type_id,
            table.constructionTypes.get(type_id),
            str(table.clauses.get("construction", "")),
        )
    resistance = code_pack.table("fireResistance")
    if resistance is None:
        return type_id, None, ""
    row = resistance.constructionTypes.get(type_id)
    group = row.group if row is not None else None
    clause = str(resistance.clauses.get(group, "")) if group else ""
    return type_id, row, clause


def _high_rise(table: Any, height: float, storeys: int) -> tuple[bool | None, str]:
    """Whether the building is high-rise by the pack, and the definition as printed."""
    if table.highRise is not None:
        h, n = table.highRise.height, table.highRise.storeys
        clause = str(table.clauses.get("highRise", ""))
    else:
        fire = code_pack.table("fire")
        if fire is None:
            return None, "not covered"
        h, n = fire.highRiseHeight, fire.highRiseStoreys
        clause = str((fire.pages or {}).get("high-rise", ""))
    high = height > h or (n is not None and storeys > n)
    text = f"an occupied floor above {h:g} m" + (f" or more than {n} storeys" if n else "")
    return high, f"{text} ({clause})" if clause else text


# ─────────────────────────────── fire resistance ───────────────────────────────


def _provided_by_sizes(bim: Any, objects: Any, materials: Any, settings: Any) -> dict[str, Any]:
    """The rating [h] the least sizes of the members give each element (the weakest type
    used), by the pack's ``fireResistance`` least sizes; {} where the pack has none."""
    from saengine.design import fire_resistance as fr

    if bim is None or objects is None or code_pack.table("fireResistance") is None:
        return {}
    if not fr.covered():
        return {}
    construction = getattr(settings, "construction", None) if settings is not None else None
    aggregate = str(getattr(construction, "aggregate", "siliceous") or "siliceous")
    types = {o.id: o for o in objects.objects}
    used: dict[str, set[str]] = {"column": set(), "slab": set(), "wall": set()}
    for e in bim.elements:
        if e.kind in used and getattr(e, "type", None) in types:
            used[e.kind].add(e.type)
    out: dict[str, Any] = {}

    def weakest(kind: str, name: str, size_of: Any) -> tuple[float, str] | None:
        found: tuple[float, str] | None = None
        for type_id in sorted(used[kind]):
            size = size_of(types[type_id])
            if size is None:
                continue
            hours = fr.achieved(name, size, aggregate)
            if hours is None:
                continue
            if found is None or hours < found[0]:
                found = (hours, f"{type_id}: {size:g} mm")
        return found

    def column_size(t: Any) -> float | None:
        profile = getattr(t, "profile", None)
        if profile is None:
            return None
        if getattr(profile, "shape", "") == "circle":
            return 2 * float(profile.radius)
        if hasattr(profile, "xDim") and hasattr(profile, "yDim"):
            return min(float(profile.xDim), float(profile.yDim))
        return None

    def concrete(t: Any) -> bool:
        material = materials.get(t.material) if materials is not None else None
        return material is not None and getattr(material.category, "value", "") == "concrete"

    def thickness(t: Any) -> float | None:
        return float(t.thickness) if hasattr(t, "thickness") else None

    def wall_thickness(t: Any) -> float | None:
        return thickness(t) if getattr(t, "structural", True) and concrete(t) else None

    clause = fr.CLAUSE
    for element, kind, name, size_of in (
        ("columns", "column", "columnSize", column_size),
        ("floors", "slab", "thickness", thickness),
        ("walls", "wall", "thickness", wall_thickness),
    ):
        found = weakest(kind, name, size_of)
        if found is not None:
            out[element] = (found[0], f"least sizes ({found[1]}, {clause})")
    if "floors" in out:
        out["roof"] = out["floors"]
    return out


def _required_ratings(
    table: Any, settings: Any, type_id: str, height: float, storeys: int, high_rise: bool
) -> tuple[dict[str, tuple[float | None, str]], str]:
    """The required rating [h] of each element with its basis, and a note when none."""
    ratings = table.ratings
    out: dict[str, tuple[float | None, str]] = {}
    clause = str(table.clauses.get("ratings", ""))
    by_type = ratings.byType if ratings is not None else None
    by_height = ratings.byHeight if ratings is not None else None
    if by_type is not None:
        row = by_type.get(type_id)
        if row is None:
            return {}, (
                f"construction type '{type_id}' is not a type of the code pack: the ratings are "
                "not checked"
                if type_id
                else "the construction type is not set (Project Settings > Construction)"
            )
        text = f"type {type_id} ({row.source or clause})"
        walls = max(float(row.bearingExterior), float(row.bearingInterior))
        out = {
            "columns": (float(row.frame), text),
            "beams": (float(row.frame), text),
            "floors": (float(row.floor), text),
            "roof": (float(row.roof), text),
            "walls": (walls, text + ", the larger of the exterior and interior bearing walls"),
        }
    elif by_height is not None:
        hours = None
        for band in by_height:
            if band.maxHeight is None or height <= band.maxHeight + 1e-9:
                hours = float(band.hours)
                break
        text = f"top storey at {height:.1f} m ({clause})"
        out = {k: (hours, text) for k in ("columns", "beams", "floors", "roof", "walls")}
    else:
        from saengine.design import fire_resistance as fr

        if code_pack.table("fireResistance") is None or not fr.covered():
            return {}, "the code pack sets no ratings of the elements: not covered"
        by_kind = fr.ratings_of(settings)
        for element, kind in (
            ("columns", "column"),
            ("beams", "beam"),
            ("floors", "slab"),
            ("roof", "slab"),
            ("walls", "wall"),
        ):
            hours, why = by_kind.get(kind, (0.0, ""))
            out[element] = (float(hours), why or "not classified")
        if not type_id and all(h <= 0 for h, _ in out.values()):
            return {}, "the construction type is not set (Project Settings > Construction)"
        _, type_row = fr._type_row(settings)
        if type_row is not None:
            text = f"type {type_id}, {fr._clause(type_row.group)}"
            if type_row.verticalExits is not None:
                out["exitEnclosures"] = (float(type_row.verticalExits), text)
            if type_row.shafts is not None:
                out["shafts"] = (float(type_row.shafts), text)
    exit_clause = str(table.clauses.get("exitRatings", ""))
    if ratings is not None:
        for element, rows in (
            ("exitEnclosures", ratings.exitEnclosures),
            ("shafts", ratings.shafts),
        ):
            hours = _rating_at(rows, storeys)
            if hours is not None:
                out[element] = (hours, f"{storeys} storeys connected ({exit_clause})")
        if high_rise and ratings.exitEnclosureHighRise is not None:
            current = out.get("exitEnclosures", (None, ""))[0]
            if current is None or ratings.exitEnclosureHighRise > current:
                out["exitEnclosures"] = (
                    float(ratings.exitEnclosureHighRise),
                    f"high-rise ({exit_clause})",
                )
    return out, ""


# ─────────────────────────────── the systems ───────────────────────────────


def _rule_applies(rule: Any, ctx: dict[str, Any]) -> bool:
    groups = [r for r in ctx["rows"] if _matches(rule.groups, r["group"])]
    if not groups:
        return False
    if rule.highRise is not None and bool(ctx["highRise"]) != rule.highRise:
        return False
    if rule.heightAbove is not None and not ctx["top"] > rule.heightAbove:
        return False
    if rule.storeysAbove is not None and not ctx["storeys"] > rule.storeysAbove:
        return False
    if rule.areaAbove is not None and not max(r["undivided"] for r in groups) > rule.areaAbove:
        return False
    return rule.occupantsFrom is None or sum(r["load"] or 0 for r in groups) >= rule.occupantsFrom


def _provided_systems(fire: Any) -> dict[str, bool]:
    risers = {r.system for r in fire.risers}
    devices = {d.kind for d in fire.alarmDevices}
    detection = bool(fire.detection) or bool(devices & {"smokeDetector", "heatDetector"})
    return {
        "sprinklers": any(s.sprinklered for s in fire.stories)
        or bool(fire.sprinklerHeads)
        or bool(risers & {"sprinkler", "combined"}),
        "hydrant": bool(fire.hydrant) or bool(risers & {"standpipe", "combined"}),
        "automaticAlarm": detection,
        "manualAlarm": detection or "callPoint" in devices,
    }


def _systems(
    table: Any, fire: Any, ctx: dict[str, Any], report: dict[str, Any] | None
) -> tuple[list[list[str]], list[dict[str, Any]]]:
    rows: list[list[str]] = []
    checks: list[dict[str, Any]] = []
    clause = str(table.clauses.get("systems", ""))
    if table.systems is None:
        req = (report or {}).get("requirements")
        if not req:
            checks.append(
                _check(
                    "FP-11",
                    "Active fire protection systems",
                    None,
                    None,
                    "",
                    "the code pack's fire protection requirements are not available",
                    clause,
                    state="notCovered",
                )
            )
            return rows, checks
        for s in req["systems"]:
            why = "; ".join(s["reasons"]) or "–"
            status = s["status"]
            rows.append([s["label"], status, "yes" if s["provided"] else "no", why])
            if status == "required":
                checks.append(
                    _check(
                        "FP-11",
                        f"{s['label']}: required",
                        None,
                        None,
                        "",
                        why,
                        clause,
                        ok=bool(s["provided"]),
                    )
                )
            elif status == "performance":
                checks.append(
                    _check(
                        "FP-11",
                        f"{s['label']}: performance based",
                        None,
                        None,
                        "",
                        why + " (the design is the fire engineer's)",
                        clause,
                        state="notChecked",
                    )
                )
        return rows, checks
    provided = _provided_systems(fire)
    for system, label in SYSTEM_LABELS.items():
        hits = [r for r in table.systems if r.system == system and _rule_applies(r, ctx)]
        why = "; ".join(f"{r.text} ({r.clause})" for r in hits)
        rows.append([label, "required" if hits else "not required",
                     "yes" if provided[system] else "no", why or "–"])  # fmt: skip
        if hits:
            checks.append(
                _check(
                    "FP-11", f"{label}: required", None, None, "", why, clause, ok=provided[system]
                )
            )
    return rows, checks


# ─────────────────────────────── stairs and doors ───────────────────────────────


def _stairs_of(story: str, row: dict[str, Any], rows: list[dict], bim: Any, objects: Any):
    """The stairs of 06 BIM that serve a storey as exits (down from it above the ground floor,
    up from it below the ground) and their flight widths [mm]; None for the ground floor (its
    exits are doors to the outside)."""
    if bim is None:
        return None
    above = [r for r in rows if r["level"] >= -1e-6]
    ground = above[0]["story"] if above else None
    if story == ground:
        return None
    types = {o.id: o for o in objects.objects} if objects is not None else {}
    widths = []
    for s in bim.additions.stairs:
        serves = s.top == story if row["level"] > 0 else s.base == story
        if serves:
            t = types.get(s.type)
            widths.append(
                float(t.flightWidth) if t is not None and hasattr(t, "flightWidth") else None
            )
    return widths


def _door_widths(egress: Any, arch: Any) -> tuple[list[float], list[str]]:
    widths = [float(w) for w in egress.doorWidths] if egress is not None else []
    problems = []
    if egress is not None and egress.exitDoors:
        doors = {d.id: d for d in arch.doors} if arch is not None else {}
        types = {t.id: t for t in arch.doorTypes} if arch is not None else {}
        for door_id in egress.exitDoors:
            door = doors.get(door_id)
            dtype = types.get(door.type) if door is not None else None
            if dtype is None:
                problems.append(f"{egress.story}: no door '{door_id}' in 05 Floor Plan")
            else:
                widths.append(float(dtype.width))
    return widths, problems


def _diagonal(building: Any, story: str) -> float | None:
    from saengine.fire.report import _extent

    if not building.known:
        return None
    box = _extent(building, story)
    if box is None:
        return None
    return math.hypot(box[2] - box[0], box[3] - box[1]) / 1000.0


# ─────────────────────────────── the checks ───────────────────────────────


def life_safety(
    mep: Any,
    bim: Any = None,
    objects: Any = None,
    arch: Any = None,
    ground: float | None = None,
    settings: Any = None,
    materials: Any = None,
    report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The life-safety checks of a project's parsed models (all but ``mep`` optional).
    ``report``: the fire protection report (:func:`saengine.fire.report.fire_report`) whose
    requirements and sprinkler decisions the default pack's systems reuse."""
    from saengine.plumbing.building import Building

    empty = {
        "available": False, "covered": False, "practice": False, "regulation": "", "problem": "",
        "classification": [], "schedule": [], "egress": [], "compartments": [], "systems": [],
        "access": [], "checks": [], "failed": 0, "notChecked": 0, "notes": [],
    }  # fmt: skip
    fire = mep.fire
    table = code_pack.table(TABLE)
    if table is None:
        return {**empty, "problem": code_pack.not_covered("Life safety")}
    if fire is None:
        from saengine.library.mep import Fire

        fire = Fire()
        mep = mep.model_copy(update={"fire": fire})
    building = Building.of(bim, ground)
    rows, notes = _stories(mep, building, report)
    if not rows:
        return {**empty, "covered": True, "problem": "no storey uses: give them in Plumbing, "
                "Coordination > Storey use or MEP > Fire"}  # fmt: skip
    life = fire.lifeSafety
    egress_of = {e.story: e for e in life.egress}
    problems = [f"life safety: no story '{s}'" for s in egress_of if building.known and
                s not in building.stories]  # fmt: skip
    above = [r for r in rows if r["level"] >= -1e-6]
    storeys = len(above)
    top = max((r["level"] for r in above), default=0.0)
    height = max([top, *(building.height(s) / 1000.0 for s in building.stories)]) if (
        building.known) else top  # fmt: skip
    sprinklered = bool(above) and all(r["sprinklered"] for r in above)
    high_rise, high_text = _high_rise(table, top, storeys)
    checks: list[dict[str, Any]] = []

    # Occupant loads.
    for r in rows:
        key, occ = occupancy_row(table, r["group"])
        r["row"] = occ
        e = egress_of.get(r["story"])
        by_area = None
        if occ is not None and occ.loadFactor is not None and r["area"] > 0:
            factor = occ.loadFactor
            if occ.loadFactorUpper is not None and r["level"] > 1e-6:
                factor = occ.loadFactorUpper
            by_area = math.ceil(r["area"] / factor - 1e-9)
            r["factor"] = factor
        actual = e.occupants if e is not None else None
        loads = [v for v in (by_area, actual) if v is not None]
        r["load"] = max(loads) if loads else None

    # FP-01, FP-02, FP-03: classification and construction.
    type_id, type_row, type_clause = _construction(table, settings)
    classification: list[list[str]] = []
    for r in rows:
        occ = r["row"]
        classification.append([
            f"Use of {r['name']}", f"{r['use']}: "
            + (occ.label if occ is not None else f"group {r['group']} not in the code pack"),
            _source(table, occ, "classification") if occ is not None else "",
        ])  # fmt: skip
    classification.append([
        "Construction type",
        (type_row.label if type_row is not None else f"'{type_id}' is not a type of the code pack")
        if type_id else "not set (Project Settings > Construction)",
        type_clause,
    ])  # fmt: skip
    classification.append([
        "Height", f"{storeys} storeys above the ground, highest occupied floor {top:.1f} m: "
        + ("not covered" if high_rise is None else "high-rise" if high_rise else "not high-rise"),
        f"high-rise: {high_text}",
    ])  # fmt: skip
    classification.append(["Sprinklers", "throughout" if sprinklered else "not throughout", ""])
    groups_present = sorted({r["group"] for r in rows})
    construction_clause = str(table.clauses.get("construction", ""))
    if not type_id or type_row is None:
        checks.append(
            _check(
                "FP-01",
                "Construction type",
                None,
                None,
                "",
                "set the construction type in Project Settings > Construction"
                if not type_id
                else f"'{type_id}' is not a construction type of the code pack",
                type_clause or construction_clause,
                state="notChecked",
            )
        )
    else:
        for g in groups_present:
            _, occ = occupancy_row(table, g)
            if occ is None or occ.constructionGroups is None:
                continue
            checks.append(
                _check(
                    "FP-01",
                    f"Construction of group {g}",
                    None,
                    None,
                    "",
                    f"type {type_id} ({type_row.group}); permitted: "
                    + ", ".join(occ.constructionGroups),
                    _source(table, occ, "constructionGroups", "construction"),
                    ok=type_row.group in occ.constructionGroups,
                )
            )
        if high_rise and table.highRiseTypes:
            checks.append(
                _check(
                    "FP-01",
                    "Construction of a high-rise building",
                    None,
                    None,
                    "",
                    f"type {type_id}; permitted: {', '.join(table.highRiseTypes)}",
                    str(table.clauses.get("highRiseConstruction", "")),
                    ok=type_id in table.highRiseTypes,
                )
            )
    limits = table.limits
    limits_clause = str(table.clauses.get("limits", ""))
    if limits is None:
        checks.append(
            _check(
                "FP-01",
                "Building height, storeys and floor areas by construction type",
                None,
                None,
                "",
                "the code pack gives no limits",
                limits_clause,
                state="notCovered",
            )
        )
    elif type_row is not None:
        pair = limits.height.get(type_id)
        h_limit = _pick(pair, sprinklered) if pair is not None else None
        if pair is None:
            checks.append(_check("FP-01", "Building height", height, None, "m",
                                 f"no height limit of type {type_id}", limits_clause,
                                 state="notCovered"))  # fmt: skip
        elif h_limit is None:
            checks.append(_check("FP-01", "Building height", height, None, "m",
                                 f"type {type_id}: unlimited", limits_clause, ok=True))  # fmt: skip
        else:
            checks.append(_check("FP-01", "Building height", height, h_limit, "m",
                                 f"type {type_id}" + (", sprinklered" if sprinklered else ""),
                                 limits_clause))  # fmt: skip
        for g in groups_present:
            _, occ = occupancy_row(table, g)
            key = occ.limits if occ is not None else None
            by_type = limits.storeys.get(key) if key else None
            if by_type is None or type_id not in by_type:
                checks.append(_check("FP-02", f"Storeys of group {g}", storeys, None, "",
                                     f"the code pack gives no storey limit of group {g}",
                                     limits_clause, state="notCovered"))  # fmt: skip
                continue
            limit = _pick(by_type[type_id], sprinklered)
            checks.append(
                _check(
                    "FP-02",
                    f"Storeys of group {g}",
                    float(storeys),
                    limit,
                    "",
                    f"type {type_id} ({occ.label})" + (", unlimited" if limit is None else ""),
                    limits_clause,
                    ok=True if limit is None else None,
                )
            )
        factor = limits.sprinklerAreaFactor[0 if storeys <= 1 else 1]
        for r in above:
            occ = r["row"]
            key = occ.limits if occ is not None else None
            by_type = limits.area.get(key) if key else None
            if by_type is None or type_id not in by_type:
                checks.append(_check("FP-03", f"Floor area of {r['name']}", r["area"], None, "m²",
                                     f"the code pack gives no area limit of group {r['group']}",
                                     limits_clause, state="notCovered"))  # fmt: skip
                continue
            base = by_type[type_id]
            limit = None if base is None else base * (factor if r["sprinklered"] else 1.0)
            checks.append(
                _check(
                    "FP-03",
                    f"Floor area of {r['name']}",
                    r["area"],
                    limit,
                    "m²",
                    f"type {type_id}, {occ.label}"
                    + (
                        ", unlimited"
                        if limit is None
                        else f", {factor:g} x with sprinklers"
                        if r["sprinklered"]
                        else ""
                    ),
                    limits_clause,
                    ok=True if limit is None else None,
                )
            )

    # FP-04: the fire resistance schedule.
    required, why_none = _required_ratings(table, settings, type_id, top, storeys, bool(high_rise))
    sized = _provided_by_sizes(bim, objects, materials, settings)
    entered = life.provided
    schedule: list[list[str]] = []
    if why_none:
        checks.append(_check("FP-04", "Fire resistance of the elements", None, None, "h",
                             why_none, str(table.clauses.get("ratings", "")),
                             state="notChecked" if "not set" in why_none or "not a type" in
                             why_none else "notCovered"))  # fmt: skip
    for key, label in ELEMENTS:
        need, basis = required.get(key, (None, ""))
        given = getattr(entered, key)
        source = "entered (MEP > Fire > Life safety)"
        if given is None and key in sized:
            given, source = sized[key]
        if need is None:
            if not why_none:
                schedule.append([label, "–", _hours(given), source if given is not None else "–",
                                 "not covered", basis])  # fmt: skip
            continue
        if need <= 0:
            row = _check("FP-04", f"Fire resistance: {label.lower()}", 0.0, given, "h",
                         "no rating required", basis, ok=True)  # fmt: skip
        elif given is None:
            row = _check("FP-04", f"Fire resistance: {label.lower()}", need, None, "h",
                         "the rating provided is not known: enter it (MEP > Fire > Life safety)",
                         basis, state="notChecked")  # fmt: skip
        else:
            row = _check("FP-04", f"Fire resistance: {label.lower()}", need, given, "h",
                         f"provided: {source}", basis, ok=given + 1e-9 >= need)  # fmt: skip
            row["utilisation"] = need / given if given > 0 else None
        checks.append(row)
        schedule.append([label, _hours(need), _hours(given),
                         source if given is not None else "–", row["status"], basis])  # fmt: skip

    # FP-05 to FP-09: the means of escape of each storey; FP-10 compartments.
    egress_rows: list[list[str]] = []
    compartments: list[list[str]] = []
    exits_clause = str(table.clauses.get("exits", ""))
    for r in rows:
        occ = r["row"]
        name = r["name"]
        e = egress_of.get(r["story"])
        s = r["sprinklered"]
        if occ is None:
            checks.append(_check("FP-05", f"Means of escape of {name}", None, None, "",
                                 f"group {r['group']} is not in the code pack", "",
                                 state="notCovered"))  # fmt: skip
            continue
        load = r["load"]
        load_note = (
            f"{_fmt(r['area'], 0)} m² {occ.loadArea} / {r['factor']:g} m² a person"
            if "factor" in r
            else "no factor in the code pack"
        ) + (f", {e.occupants} entered" if e is not None and e.occupants is not None else "")
        # exits
        stairs = _stairs_of(r["story"], r, rows, bim, objects)
        exits = e.exits if e is not None and e.exits is not None else (
            len(stairs) if stairs is not None else None)  # fmt: skip
        need_exits = None
        if load is not None and table.exits:
            for band in table.exits:
                if band.maxLoad is None or load <= band.maxLoad:
                    need_exits = band.exits
                    break
        two = table.twoStairs
        if (two is not None and high_rise and _matches(two.groups, r["group"])
                and r["area"] > two.minArea):  # fmt: skip
            need_exits = max(need_exits or 0, 2)
        if load is None:
            checks.append(_check("FP-05", f"Exits of {name}", None, None, "",
                                 "the occupant load is not known: enter the occupants",
                                 _source(table, occ, "loadFactor", "occupantLoad"),
                                 state="notChecked"))  # fmt: skip
        elif need_exits is None:
            checks.append(_check("FP-05", f"Exits of {name}", None, None, "",
                                 "the code pack gives no number of exits", exits_clause,
                                 state="notCovered"))  # fmt: skip
        else:
            clause = exits_clause + (
                f"; {table.clauses.get('twoStairs', '')}" if two is not None and high_rise
                and _matches(two.groups, r["group"]) and r["area"] > two.minArea else "")  # fmt: skip
            checks.append(_check("FP-05", f"Exits of {name}", float(need_exits),
                                 None if exits is None else float(exits), "",
                                 f"{load} occupants ({load_note})" + (
                                     "" if exits is not None else
                                     "; exits not known: enter them (ground floor: the exit "
                                     "doors)"), clause))  # fmt: skip
        # travel
        travel_limit = _pick(occ.travel, s)
        travel = e.travel if e is not None else None
        tclause = _source(table, occ, "travel")
        if occ.travel is None:
            checks.append(_check("FP-06", f"Travel distance of {name}", travel, None, "m",
                                 "no limit in the code pack", tclause, state="notCovered"))  # fmt: skip
        elif travel_limit == 0 and not s:
            checks.append(_check("FP-06", f"Travel distance of {name}", travel, 0.0, "m",
                                 "not permitted without sprinklers", tclause, ok=False))  # fmt: skip
        else:
            checks.append(_check("FP-06", f"Travel distance of {name}", travel, travel_limit,
                                 "m", ("sprinklered" if s else "not sprinklered")
                                 + ("" if travel is not None else "; enter the travel distance"),
                                 tclause))  # fmt: skip
        dead_limit = _pick(occ.deadEnd, s)
        dead = e.deadEnd if e is not None else None
        if occ.deadEnd is not None and dead is not None:
            checks.append(_check("FP-06", f"Dead-end corridor of {name}", dead, dead_limit, "m",
                                 "dead ends not permitted" if dead_limit == 0 else "",
                                 _source(table, occ, "deadEnd")))  # fmt: skip
        # separation
        sep_clause = str(table.clauses.get("separation", ""))
        if need_exits is not None and need_exits >= 2:
            factor = _pick(table.separation, s)
            diagonal = (e.diagonal if e is not None and e.diagonal else None) or _diagonal(
                building, r["story"])  # fmt: skip
            separation = e.separation if e is not None else None
            if factor is None:
                checks.append(_check("FP-07", f"Exit separation of {name}", None, separation,
                                     "m", "the code pack sets no separation by the diagonal",
                                     sep_clause, state="notCovered"))  # fmt: skip
            elif diagonal is None:
                checks.append(_check("FP-07", f"Exit separation of {name}", None, separation,
                                     "m", "the floor's diagonal is not known: enter it",
                                     sep_clause, state="notChecked"))  # fmt: skip
            else:
                checks.append(_check("FP-07", f"Exit separation of {name}", factor * diagonal,
                                     separation, "m",
                                     f"{factor:.3g} x diagonal {diagonal:.1f} m"
                                     + ("" if separation is not None else
                                        "; enter the exits' separation"), sep_clause))  # fmt: skip
        # widths
        stair_widths = [float(w) for w in e.stairWidths] if e is not None and e.stairWidths else (
            [w for w in stairs if w is not None] if stairs else [])  # fmt: skip
        door_widths, door_problems = _door_widths(e, arch)
        problems += door_problems
        wclause = _source(table, occ, "stairPerPerson", "widthPerPerson")
        stair_need = door_need = None
        if load is not None and occ.stairPerPerson is not None and stairs is not None or (
                load is not None and occ.stairPerPerson is not None and stair_widths):  # fmt: skip
            stair_need = load * _pick(occ.stairPerPerson, s)
            checks.append(_check("FP-08", f"Stair width of {name} (total)", stair_need,
                                 sum(stair_widths) if stair_widths else None, "mm",
                                 f"{load} x {_pick(occ.stairPerPerson, s):g} mm"
                                 + ("" if stair_widths else "; the stair widths are not known"),
                                 wclause))  # fmt: skip
            least = None
            for band in occ.stairMin or []:
                if band.maxLoad is None or load <= band.maxLoad:
                    least = band.width
                    break
            mclause = _source(table, occ, "stairMin")
            if occ.stairMin is None:
                checks.append(_check("FP-08", f"Least stair width of {name}", None, None, "mm",
                                     "no least width in the code pack", mclause,
                                     state="notCovered"))  # fmt: skip
            elif stair_widths:
                checks.append(_check("FP-08", f"Least stair width of {name}", least,
                                     min(stair_widths), "mm", "", mclause))  # fmt: skip
        if load is not None and occ.doorPerPerson is not None and (
                door_widths or r["level"] <= 1e-6 or stairs is None):  # fmt: skip
            door_need = load * _pick(occ.doorPerPerson, s)
            checks.append(_check("FP-09", f"Exit door width of {name} (total)", door_need,
                                 sum(door_widths) if door_widths else None, "mm",
                                 f"{load} x {_pick(occ.doorPerPerson, s):g} mm"
                                 + ("" if door_widths else "; give the exit doors"),
                                 _source(table, occ, "doorPerPerson", "widthPerPerson")))  # fmt: skip
            dclause = _source(table, occ, "doorMin")
            if occ.doorMin is None:
                checks.append(_check("FP-09", f"Least exit door width of {name}", None, None,
                                     "mm", "no least width in the code pack", dclause,
                                     state="notCovered"))  # fmt: skip
            elif door_widths:
                checks.append(_check("FP-09", f"Least exit door width of {name}", occ.doorMin,
                                     min(door_widths), "mm", "", dclause))  # fmt: skip
        egress_rows.append([
            name, occ.label, _fmt(r["area"], 0), "–" if load is None else str(load),
            f"{'–' if need_exits is None else need_exits} / {'–' if exits is None else exits}",
            f"{_fmt(travel, 1)} / {_fmt(travel_limit, 1) if occ.travel is not None else '–'}",
            f"{_fmt(stair_need, 0)} / {_fmt(sum(stair_widths), 0) if stair_widths else '–'}",
            f"{_fmt(door_need, 0)} / {_fmt(sum(door_widths), 0) if door_widths else '–'}",
        ])  # fmt: skip
        # compartments
        cclause = _source(table, occ, "compartment")
        limit = _pick(occ.compartment, s)
        if occ.compartment is None or limit is None:
            compartments.append([name, _fmt(r["undivided"], 0), "–", "no limit", cclause])
        else:
            row = _check("FP-10", f"Compartment of {name}", r["undivided"], limit, "m²",
                         "the largest undivided area", cclause)  # fmt: skip
            checks.append(row)
            compartments.append([name, _fmt(r["undivided"], 0), _fmt(limit, 0), row["status"],
                                 cclause])  # fmt: skip
    if not any(c["id"] == "FP-10" for c in checks):
        checks.append(_check("FP-10", "Compartment areas", None, None, "m²",
                             "the code pack sets no largest compartment for these uses",
                             str(table.clauses.get("compartment", "")), state="notCovered"))  # fmt: skip

    # FP-11: the active systems.
    ctx = {"rows": rows, "highRise": bool(high_rise), "top": top, "storeys": storeys}
    systems, system_checks = _systems(table, fire, ctx, report)
    checks += system_checks

    # FP-12: fire-fighting access.
    access_rows: list[list[str]] = []
    acc = table.access
    given = life.access
    aclause = str(table.clauses.get("access", ""))
    if acc is None:
        checks.append(_check("FP-12", "Fire-fighting access", None, None, "", "",
                             aclause, state="notCovered"))  # fmt: skip
    else:
        for label, need, have in (
            ("Access road width", acc.roadWidth, given.roadWidth),
            ("Headroom over the access road", acc.clearance, given.clearance),
        ):
            if need is None:
                continue
            row = _check("FP-12", label, need, have, "m",
                         "" if have is not None else "enter it (MEP > Fire > Life safety)",
                         aclause)  # fmt: skip
            checks.append(row)
            access_rows.append([label, f"{need:g} m", _fmt(have, 2), row["status"], aclause])
        if acc.deadEndRoad is not None and given.deadEndRoad:
            ok = given.deadEndRoad <= acc.deadEndRoad or given.turningArea
            row = _check("FP-12", "Dead-end access road", None, None, "",
                         f"{given.deadEndRoad:g} m long; a turning area is needed above "
                         f"{acc.deadEndRoad:g} m", aclause, ok=ok)  # fmt: skip
            checks.append(row)
            access_rows.append(["Dead-end access road", f"turning above {acc.deadEndRoad:g} m",
                                f"{given.deadEndRoad:g} m" + (", turning area" if
                                given.turningArea else ""), row["status"], aclause])  # fmt: skip
        hclause = str(table.clauses.get("hydrant", ""))
        limit = _pick(acc.hydrantDistance, sprinklered)
        if acc.hydrantDistance is None:
            access_rows.append(["Hydrant distance", "–", _fmt(given.hydrantDistance, 0),
                                "not covered", hclause])  # fmt: skip
        else:
            row = _check("FP-12", "Distance from the hydrant", given.hydrantDistance, limit, "m",
                         "" if given.hydrantDistance is not None else "enter it", hclause)  # fmt: skip
            checks.append(row)
            access_rows.append(["Hydrant distance", f"{_fmt(limit, 0)} m",
                                _fmt(given.hydrantDistance, 0), row["status"], hclause])  # fmt: skip

    notes = list(notes)
    if table.practice:
        notes.insert(0, table.regulation)
    if any(r["row"] is not None and r["row"].loadArea == "net" for r in rows):
        notes.append(
            "occupant loads per net area are taken on the gross floor area (on the safe side) "
            "unless the occupants are entered"
        )
    failed = sum(1 for c in checks if c["status"] == "FAIL")
    return {
        "available": True,
        "covered": True,
        "practice": bool(table.practice),
        "regulation": str(table.regulation),
        "problem": "",
        "highRise": high_rise,
        "sprinklered": sprinklered,
        "classification": classification,
        "schedule": schedule,
        "egress": egress_rows,
        "compartments": compartments,
        "systems": systems,
        "access": access_rows,
        "checks": checks,
        "failed": failed,
        "notChecked": sum(1 for c in checks if c["status"] == "not checked"),
        "notes": notes,
        "problems": problems,
    }


def project_life_safety(
    project_root: Any, mep_text: str | None = None, report: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The life-safety checks of a saved project (``mep_text``: unsaved 07 MEP); never raises."""
    from pathlib import Path

    from saengine.fire.report import _load, _read
    from saengine.plumbing.project import finite

    try:
        loaded = _load(project_root, mep_text)
    except ValueError as error:
        return {"available": False, "problem": str(error), "checks": [], "notes": []}
    root = Path(project_root)
    settings = materials = None
    text = _read(root, "02 Project Settings/project-settings.json")
    if text:
        try:
            from saengine.library.settings import ProjectSettings

            settings = ProjectSettings.model_validate_json(text)
        except ValueError:
            settings = None
    if loaded.get("materials"):
        try:
            from saengine.library.materials import MaterialLibrary

            materials = MaterialLibrary.model_validate_json(loaded["materials"])
        except ValueError:
            materials = None
    try:
        result = life_safety(
            loaded["mep"], loaded["bim"], loaded["objects"], loaded["arch"], loaded["ground"],
            settings, materials, report,
        )  # fmt: skip
    except (ValueError, KeyError, AttributeError, TypeError) as error:
        return {"available": False, "problem": f"the life-safety checks failed: {error!r}",
                "checks": [], "notes": []}  # fmt: skip
    result["problems"] = [*loaded["problems"], *result.get("problems", [])]
    return finite(result)
