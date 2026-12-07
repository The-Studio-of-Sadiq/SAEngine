"""Load actions: area loads (02 Project Settings, assigned to slabs on the floor plan) and member
loads (``05 Floor Plan/loads.json``: line, point and wall loads on beams and columns,
:mod:`saengine.library.line_loads`). Wall types and their weights come from the code pack's dead
loads; values are checked by the loads model and the member load guardrails."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from saengine.actions.catalogue import _plan as P
from saengine.actions.catalogue._util import Params, fmt
from saengine.actions.errors import refuse
from saengine.actions.paths import FLOOR_PLAN, LOADS, SETTINGS
from saengine.actions.registry import action
from saengine.actions.result import ActionResult
from saengine.actions.view import ProjectView

#: A load case: a built-in gravity case (D, SD, L, Lr) or one of the project's own load patterns
#: (load.pattern.add).
Case = str


def _case(view: ProjectView, case: str) -> str:
    """``case`` when loads may go to it: a built-in gravity case or a project load pattern."""
    from saengine.library import load_patterns as lp

    settings = view.read(SETTINGS, {})
    own = [str(x.get("id")) for x in (settings or {}).get("loadPatterns") or []]
    if case not in lp.BUILT_IN_IDS and case not in own:
        refuse(
            f"There is no load pattern '{case}': D, SD, L, Lr"
            + (f" or the project's {', '.join(own)}" if own else "")
            + " (load.pattern.add makes one).",
            "case",
            case,
        )
    return case


# ── area loads ──


class AreaParams(Params):
    id: str | None = Field(
        default=None,
        description="The area load to set (e.g. FL floors, RF roof); a new id makes a new one. "
        "Default: a new area load AL<n> when storeys or slabs are given.",
    )
    storeys: P.Storeys | None = Field(
        default=None, description="Assign it to every slab of these storeys."
    )
    slabs: list[str] | None = Field(default=None, description="Or: to these slabs (ids).")
    name: str | None = None
    use: str | None = Field(default=None, description="Area use (one of the pack's).")
    SD: float | None = Field(default=None, description="Superimposed dead load (finish) [kN/m²].")
    L: float | None = Field(default=None, description="Live load [kN/m²].")
    Lr: float | None = Field(
        default=None, description="Roof live load [kN/m²] (an area load of roof use)."
    )
    partitions: float | None = Field(default=None, description="Partition allowance [kN/m²].")
    otherLoad: float | None = Field(
        default=None,
        description="A further area load [kN/m²] in a project load pattern (otherPattern); 0 "
        "removes it.",
    )
    otherPattern: str | None = Field(
        default=None, description="The project load pattern of otherLoad (load.pattern.add)."
    )


@action(
    "load.area.set",
    summary="Set an area load (SD, L or Lr, partitions) and assign it to the slabs of storeys "
    "or to slabs; without a target it changes the area load itself (e.g. FL, RF).",
    params=AreaParams,
    parts=("settings", "floorPlan"),
    kind="edit",
    example={"id": "FL", "SD": 1.5, "L": 2.0},
)
def load_area_set(view: ProjectView, p: AreaParams) -> ActionResult:
    from saengine.codes import context as code_context
    from saengine.library import load_patterns as lp

    if p.L is not None and p.Lr is not None:
        refuse(
            "Give L (a floor) or Lr (a roof), not both: an area load has one live load.", "Lr", p.Lr
        )
    settings = view.part(SETTINGS)
    areas = settings.setdefault("areaLoads", [])
    target = p.storeys is not None or p.slabs is not None
    area_id = p.id
    if area_id is None:
        if not target:
            refuse("Give the area load's id, or the storeys or slabs to load.", "id", None)
        n = 1
        while any(a.get("id") == f"AL{n}" for a in areas):
            n += 1
        area_id = f"AL{n}"
    area = next((a for a in areas if a.get("id") == area_id), None)
    created = []
    if area is None:
        pack = code_context.current()
        uses = pack.table("areaLoads").uses if pack.has("areaLoads") else {}
        use = p.use or ("roof" if p.Lr is not None else "residential")
        live = p.Lr if p.Lr is not None else p.L
        if live is None:
            if use not in uses:
                refuse(f"Give the live load: the code pack has no area use '{use}'.", "L", None)
            live = float(uses[use].live)
        area = {"id": area_id, "name": p.name or area_id, "use": use, "live": live}
        areas.append(area)
        created.append(area_id)
    if p.name:
        area["name"] = p.name
    if p.use:
        area["use"] = p.use
    if p.L is not None:
        area["live"] = p.L
    if p.Lr is not None:
        area["live"] = p.Lr
        area.setdefault("use", "roof")
    if p.SD is not None:
        area["finish"] = p.SD
    if p.partitions is not None:
        area["partitions"] = p.partitions
    if p.otherPattern is not None:
        if p.otherPattern in lp.BUILT_IN_IDS:
            refuse(
                "The other load goes to a project load pattern, not a built-in case.",
                "otherPattern",
                p.otherPattern,
            )
        area["otherPattern"] = _case(view, p.otherPattern)
    if p.otherLoad is not None:
        if p.otherLoad == 0:
            area.pop("otherLoad", None)
            area.pop("otherPattern", None)
        else:
            if not area.get("otherPattern"):
                refuse("Give the other load's load pattern (otherPattern).", "otherPattern", None)
            area["otherLoad"] = p.otherLoad
    view.put(SETTINGS, settings)
    assigned: list[str] = []
    if target:
        plan = view.part(FLOOR_PLAN)
        slabs = P.members(plan, "slabs")
        if p.slabs is not None:
            known = {s["id"] for s in slabs}
            for slab_id in p.slabs:
                if slab_id not in known:
                    refuse(f"There is no slab '{slab_id}'.", "slabs", slab_id)
            chosen = set(p.slabs)
        else:
            stories = P.resolve_storeys(plan, p.storeys or "all")
            chosen = {s["id"] for s in slabs if s.get("story") in stories}
        for s in slabs:
            if s["id"] in chosen:
                s["areaLoad"] = area_id
                assigned.append(s["id"])
        if not assigned:
            refuse("There are no slabs to load there (slabs.place first).", "storeys", p.storeys)
        view.put(FLOOR_PLAN, plan)
    values = ", ".join(
        f"{k} {fmt(v)} kN/m²"
        for k, v in (
            ("SD", area.get("finish")),
            ("live", area.get("live")),
            ("partitions", area.get("partitions")),
        )
        if v is not None
    )
    message = f"Area load {area_id} ({area.get('use')}): {values}"
    if assigned:
        message += f"; on {len(assigned)} slabs"
    return ActionResult(message=message + ".", created=created)


# ── member loads ──


def _loads(view: ProjectView) -> dict[str, Any]:
    data = view.part(LOADS, None)
    if not isinstance(data, dict):
        from saengine.library.line_loads import default_loads

        data = default_loads().model_dump(mode="json", by_alias=True, exclude_none=True)
    data.setdefault("loads", [])
    data.setdefault("wallTypes", [])
    return data


def _next_load_id(data: dict[str, Any], prefix: str, taken: set[str]) -> str:
    used = {x.get("id") for x in data.get("loads") or []} | taken
    n = 1
    while f"{prefix}{n}" in used:
        n += 1
    taken.add(f"{prefix}{n}")
    return f"{prefix}{n}"


def _beams(view: ProjectView, ids: list[str]) -> list[dict[str, Any]]:
    plan = view.read(FLOOR_PLAN)
    found = []
    for beam_id in ids:
        group, member = P.find_member(plan, beam_id)
        if group != "beams":
            refuse(
                f"{beam_id} is a {group[:-1]}, not a beam: line loads go on beams.",
                "beams",
                beam_id,
            )
        found.append(member)
    return found


def _beam_ids(view: ProjectView, beams: list[str] | None, storeys: Any) -> list[str]:
    if beams:
        return beams
    if storeys is None:
        refuse("Give the beams (ids) or the storeys whose beams to load.", "beams", None)
    plan = view.read(FLOOR_PLAN)
    # A load on a typical floor applies to its whole family (line_loads.stories_of): one storey
    # of each family is loaded, else the family would carry it twice.
    stories = {P.family(plan, s)[0] for s in P.resolve_storeys(plan, storeys)}
    ids = [b["id"] for b in P.members(plan, "beams") if b.get("story") in stories]
    if not ids:
        refuse("There are no beams on those storeys (beams.place first).", "storeys", storeys)
    return ids


def _beam_key(beam: dict[str, Any]) -> str:
    return " ".join(sorted((P.key(beam.get("start")), P.key(beam.get("end")))))


def _same_place(plan: dict[str, Any], member_id: str, source: str, target: str) -> str | None:
    """The member at the place of ``member_id`` (on ``source``) on storey ``target``: a beam at
    the same ends, or a column at the same point rising to it (floorPlanLoads.ts samePlace)."""
    if source == target:
        return member_id
    for beam in P.members(plan, "beams"):
        if beam.get("id") == member_id:
            key = _beam_key(beam)
            return next(
                (
                    b["id"]
                    for b in P.members(plan, "beams")
                    if b.get("story") == target and _beam_key(b) == key
                ),
                None,
            )
    for column in P.members(plan, "columns"):
        if column.get("id") == member_id:
            key = P.key(column.get("at"))
            return next(
                (
                    c["id"]
                    for c in P.members(plan, "columns")
                    if c.get("top") == target and P.key(c.get("at")) == key
                ),
                None,
            )
    return None


def _stored_on(
    plan: dict[str, Any], member_id: str, story: str, this_only: bool
) -> tuple[str, str]:
    """(storey, member) a load entered on ``member_id`` of ``story`` is stored on, as the floor
    plan's Loads panel stores it: on the master storey's member at the same place (a load on a
    typical floor applies to its family), else as entered."""
    master = P.master_of(plan, story)
    if this_only or not master:
        return story, member_id
    on_master = _same_place(plan, member_id, story, master)
    return (master, on_master) if on_master else (story, member_id)


def _reversed(plan: dict[str, Any], beam_id: str, other: str) -> bool:
    """Whether beam ``other`` runs the other way from ``beam_id`` (same place, ends swapped)."""
    if beam_id == other:
        return False
    beams = {b.get("id"): b for b in P.members(plan, "beams")}
    a, b = beams.get(beam_id), beams.get(other)
    return (
        a is not None
        and b is not None
        and P.key(a.get("start")) != P.key(b.get("start"))
        and P.key(a.get("start")) == P.key(b.get("end"))
    )


def _beam_depth(view: ProjectView, plan: dict[str, Any], beam_id: str) -> float | None:
    """Depth of a beam's section [mm], from its object type's profile."""
    from saengine.actions.paths import OBJECTS

    beam = next((b for b in P.members(plan, "beams") if b.get("id") == beam_id), None)
    objects = view.read(OBJECTS, None) or {}
    kind = next(
        (o for o in objects.get("objects") or [] if beam and o.get("id") == beam.get("type")), None
    )
    profile = (kind or {}).get("profile") or {}
    for key in ("yDim", "overallDepth", "depth"):
        if isinstance(profile.get(key), int | float):
            return float(profile[key])
    if isinstance(profile.get("radius"), int | float):
        return 2.0 * float(profile["radius"])
    return None


def _wall_height(view: ProjectView, plan: dict[str, Any], beam_id: str) -> float:
    """A wall's height on ``beam_id`` [mm] (floorPlanLoads.ts wallHeightBasis): the storey height
    above less the depth of the beam above it (else of this beam); a parapet on the top storey."""
    from saengine.library.line_loads import PARAPET_HEIGHT

    beam = next((b for b in P.members(plan, "beams") if b.get("id") == beam_id), None)
    ids = P.story_ids(plan)
    if beam is None or beam.get("story") not in ids or ids.index(beam["story"]) == len(ids) - 1:
        return PARAPET_HEIGHT
    index = ids.index(beam["story"])
    levels = {s["id"]: float(s["elevation"]) for s in P.stories(plan)}
    key = _beam_key(beam)
    above = next(
        (
            b
            for b in P.members(plan, "beams")
            if b.get("story") == ids[index + 1] and _beam_key(b) == key
        ),
        None,
    )
    depth = _beam_depth(view, plan, above["id"]) if above else None
    if depth is None:
        depth = _beam_depth(view, plan, beam_id) or 0.0
    height = levels[ids[index + 1]] - levels[beam["story"]] - depth
    return float(round(height)) if height > 0 else PARAPET_HEIGHT


def _entry(load: dict[str, Any], this_only: bool, note: str) -> dict[str, Any]:
    """A member load as the Loads panel writes it: thisStoryOnly and note only when given."""
    if this_only:
        load["thisStoryOnly"] = True
    if note:
        load["note"] = note
    return load


class LineParams(Params):
    beams: list[str] | None = Field(default=None, description="Beam ids.")
    storeys: P.Storeys | None = Field(default=None, description="Or: every beam of these storeys.")
    value: float = Field(description="Uniform load [kN/m, down].")
    case: Case = Field(
        default="SD", description="Load case: D, SD, L, Lr or a project load pattern's id."
    )
    thisStoryOnly: bool = Field(
        default=False, description="On a typical floor: only this storey, not its family."
    )
    note: str = ""


@action(
    "load.line.add",
    summary="Add a uniform line load [kN/m] on beams (by id, or every beam of storeys).",
    params=LineParams,
    parts=("loads",),
    kind="edit",
    example={"beams": ["B1"], "value": 5, "case": "SD"},
)
def load_line_add(view: ProjectView, p: LineParams) -> ActionResult:
    _case(view, p.case)
    data = _loads(view)
    plan = view.read(FLOOR_PLAN)
    created: list[str] = []
    taken: set[str] = set()
    for beam in _beams(view, _beam_ids(view, p.beams, p.storeys)):
        story, member = _stored_on(plan, beam["id"], beam["story"], p.thisStoryOnly)
        load_id = _next_load_id(data, "LL", taken)
        data["loads"].append(
            _entry(
                {
                    "id": load_id,
                    "kind": "line",
                    "story": story,
                    "member": member,
                    "case": p.case,
                    "value": p.value,
                },
                p.thisStoryOnly,
                p.note,
            )
        )
        created.append(load_id)
    view.put(LOADS, data)
    return ActionResult(
        message=f"{fmt(p.value)} kN/m ({p.case}) on {len(created)} beams.", created=created
    )


class PointParams(Params):
    member: str = Field(description="A beam id (with distance) or a column id (a joint load).")
    value: float = Field(description="[kN, down]")
    distance: float | None = Field(default=None, description="Beams: from its start [mm].")
    story: str | None = Field(
        default=None, description="Columns: the storey of the joint (default: the column's top)."
    )
    case: Case = "SD"
    thisStoryOnly: bool = False
    note: str = ""


@action(
    "load.point.add",
    summary="Add a point load [kN] on a beam (at a distance from its start) or at a column's joint.",
    params=PointParams,
    parts=("loads",),
    kind="edit",
    example={"member": "B1", "value": 20, "distance": 2500, "case": "L"},
)
def load_point_add(view: ProjectView, p: PointParams) -> ActionResult:
    _case(view, p.case)
    plan = view.read(FLOOR_PLAN)
    group, member = P.find_member(plan, p.member)
    if group == "beams":
        if p.distance is None:
            refuse(
                "A point load on a beam needs its distance from the beam's start [mm].",
                "distance",
                None,
            )
        story = member["story"]
        a, b = P.where(plan, member["start"]), P.where(plan, member["end"])
        length = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
        if p.distance > length + 1e-6:
            refuse(
                f"{fmt(p.distance)} mm is beyond the end of {p.member} ({fmt(round(length))} mm "
                "long).",
                "distance",
                p.distance,
            )
        distance = min(max(p.distance, 0.0), length)
    elif group == "columns":
        if p.distance is not None:
            refuse("A joint load on a column has no distance.", "distance", p.distance)
        story = p.story or member["top"]
        P.check_story(plan, story, "story")
        distance = None
    else:
        refuse(
            f"{p.member} is a {group[:-1]}: point loads go on beams and columns.",
            "member",
            p.member,
        )
        raise AssertionError  # pragma: no cover
    data = _loads(view)
    stored_story, stored = _stored_on(plan, p.member, story, p.thisStoryOnly)
    if distance is not None and _reversed(plan, p.member, stored):
        distance = length - distance  # from the start of the beam it is stored on
    load_id = _next_load_id(data, "PL", set())
    entry: dict[str, Any] = {
        "id": load_id,
        "kind": "point",
        "story": stored_story,
        "member": stored,
        "case": p.case,
        "value": p.value,
    }
    if distance is not None:
        entry["distance"] = round(distance)
    data["loads"].append(_entry(entry, p.thisStoryOnly, p.note))
    view.put(LOADS, data)
    return ActionResult(message=f"{fmt(p.value)} kN ({p.case}) on {p.member}.", created=[load_id])


class WallParams(Params):
    beams: list[str] | None = Field(default=None, description="Beam ids the walls stand on.")
    storeys: P.Storeys | None = Field(default=None, description="Or: every beam of these storeys.")
    wallType: str | None = Field(
        default=None,
        description="Wall type id of loads.json (the pack's masonry walls); default: the first.",
    )
    height: float | None = Field(
        default=None, description="Wall height [mm]; none: worked out per storey (auto)."
    )
    openings: float = Field(default=0, description="Doors and windows, % of the wall's face.")
    skipRoof: bool = Field(default=False, description="Auto height: no parapet on the top storey.")
    case: Case = Field(default="SD", description="Load case: SD (default) or another case.")
    thisStoryOnly: bool = False


@action(
    "load.wall.add",
    summary="Add masonry wall loads on beams: a wall type of the pack's dead loads with its "
    "height (or the storey height less the beam above) and openings.",
    params=WallParams,
    parts=("loads",),
    kind="edit",
    example={"storeys": "all", "openings": 20},
)
def load_wall_add(view: ProjectView, p: WallParams) -> ActionResult:
    data = _loads(view)
    types = [w.get("id") for w in data["wallTypes"]]
    wall_type = p.wallType or (types[0] if types else None)
    if wall_type is None:
        refuse(
            "There are no wall types in loads.json: the code pack gives none; add one.",
            "wallType",
            None,
        )
    if wall_type not in types:
        refuse(
            f"There is no wall type '{wall_type}' (the wall types: {', '.join(types)}).",
            "wallType",
            wall_type,
        )
    _case(view, p.case)
    auto = p.height is None
    plan = view.read(FLOOR_PLAN)
    created: list[str] = []
    taken: set[str] = set()
    for beam in _beams(view, _beam_ids(view, p.beams, p.storeys)):
        story, member = _stored_on(plan, beam["id"], beam["story"], p.thisStoryOnly)
        # The height stored with an auto wall is the one of the beam it is stored on (the
        # analysis works it out again on each beam and storey: line_loads.auto_height).
        height = _wall_height(view, plan, member) if auto else p.height
        wall: dict[str, Any] = {"type": wall_type, "height": height}
        if auto:
            wall["auto"] = True
            if p.skipRoof:
                wall["skipRoof"] = True
        if p.openings:
            wall["openings"] = p.openings
        load_id = _next_load_id(data, "LL", taken)
        data["loads"].append(
            _entry(
                {
                    "id": load_id,
                    "kind": "line",
                    "story": story,
                    "member": member,
                    "case": p.case,
                    "wall": wall,
                },
                p.thisStoryOnly,
                "",
            )
        )
        created.append(load_id)
    view.put(LOADS, data)
    how = "its height per storey" if auto else f"{fmt(p.height or 0)} mm high"
    return ActionResult(
        message=f"Wall loads ({wall_type}, {how}, {fmt(p.openings)} % openings) on "
        f"{len(created)} beams.",
        created=created,
    )


# ── changing and deleting member loads ──


class LoadSetParams(Params):
    ids: list[str] = Field(min_length=1, description="Member load ids (LL1, PL1, ...).")
    value: float | None = Field(default=None, description="[kN/m or kN, down]")
    case: Case | None = Field(default=None, description="D, SD, L, Lr or a project pattern.")
    distance: float | None = Field(default=None, description="Point loads on beams [mm].")
    height: float | None = Field(
        default=None, gt=0, description="Wall loads: a fixed height [mm] on every storey."
    )
    auto: bool | None = Field(
        default=None, description="Wall loads: true works the height out on each beam and storey."
    )
    openings: float | None = Field(
        default=None, ge=0, lt=100, description="Wall loads: doors and windows, % of the face."
    )
    thisStoryOnly: bool | None = None
    note: str | None = None


@action(
    "load.set",
    summary="Change member loads (line, point or wall): value, load case or pattern, distance, "
    "typical-floor scope or note.",
    params=LoadSetParams,
    parts=("loads",),
    kind="edit",
    example={"ids": ["LL1"], "value": 6, "case": "L"},
)
def load_set(view: ProjectView, p: LoadSetParams) -> ActionResult:
    from saengine.actions.catalogue._util import given

    fields = {
        k: v for k, v in given(p, "value", "case", "distance", "thisStoryOnly", "note").items()
    }
    wall_fields = given(p, "height", "auto", "openings")
    if wall_fields.get("auto") is False:
        refuse("Give a height to stop working it out per storey (height).", "auto", False)
    if not fields and not wall_fields:
        refuse(
            "Give what to change (value, case, distance, height, auto, openings, thisStoryOnly "
            "or note).",
            "ids",
            p.ids,
        )
    if p.case is not None:
        _case(view, p.case)
    data = _loads(view)
    by_id = {x.get("id"): x for x in data["loads"]}
    missing = [i for i in p.ids if i not in by_id]
    if missing:
        refuse(f"There is no member load {', '.join(missing)}.", "ids", missing)
    for load_id in p.ids:
        load = by_id[load_id]
        if "distance" in fields and load.get("kind") != "point":
            refuse(f"{load_id} is not a point load: it has no distance.", "distance", p.distance)
        if "value" in fields and load.get("wall"):
            refuse(
                f"{load_id} is a wall load: its weight comes from the wall (load.wall.add).",
                "value",
                p.value,
            )
        if wall_fields and not load.get("wall"):
            refuse(f"{load_id} is not a wall load.", next(iter(wall_fields)), None)
        for key, value in fields.items():
            if value is None:
                refuse(f"{key} cannot be empty.", key, None)
            load[key] = value
        if wall_fields:
            # As the Loads panel (floorPlanLoads.ts updateLoad): a typed height fixes it on every
            # storey; auto works it out on each again; openings change on their own.
            wall = dict(load["wall"])
            if wall_fields.get("height") is not None:
                wall = {
                    "type": wall["type"],
                    "height": wall_fields["height"],
                    **({"openings": wall["openings"]} if "openings" in wall else {}),
                }
            elif wall_fields.get("auto"):
                wall["auto"] = True
            if wall_fields.get("openings") is not None:
                wall["openings"] = wall_fields["openings"]
            load["wall"] = wall
    view.put(LOADS, data)
    return ActionResult(message=f"Changed {', '.join(p.ids)}: {', '.join(sorted(fields))}.")


class LoadDeleteParams(Params):
    ids: list[str] = Field(min_length=1, description="Member load ids (LL1, PL1, ...).")


@action(
    "load.delete",
    summary="Delete member loads (line, point or wall) by their ids.",
    params=LoadDeleteParams,
    parts=("loads",),
    kind="edit",
    example={"ids": ["LL1"]},
)
def load_delete(view: ProjectView, p: LoadDeleteParams) -> ActionResult:
    data = _loads(view)
    have = {x.get("id") for x in data["loads"]}
    missing = [i for i in p.ids if i not in have]
    if missing:
        refuse(f"There is no member load {', '.join(missing)}.", "ids", missing)
    data["loads"] = [x for x in data["loads"] if x.get("id") not in p.ids]
    view.put(LOADS, data)
    return ActionResult(message=f"Deleted {', '.join(p.ids)}.")
