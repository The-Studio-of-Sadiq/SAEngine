"""Pile actions (09 Substructure, issue #280): pile types, the pile grid, piles placed in plan and
the pile caps over them (:mod:`saengine.library.substructure`: ``PileType``, ``PileGrid``,
``Pile``, a ``Foundation`` of type ``pileCap``). Piles are set out on their own grid, not the
building's; a pile cap lists the piles it stands on and the columns it carries. Every change is
checked by the substructure model (pile types known, a pile under one cap only, the piles of a
cap of one type), as the editor checks it."""

from __future__ import annotations

import math
from typing import Any

from pydantic import Field, ValidationError, create_model

from saengine.actions.catalogue import _plan as P
from saengine.actions.catalogue._util import Params, fmt, given, plain
from saengine.actions.catalogue.foundations import _columns_at, _substructure
from saengine.actions.errors import refuse
from saengine.actions.paths import FLOOR_PLAN, MATERIALS, SUBSTRUCTURE
from saengine.actions.registry import action
from saengine.actions.result import ActionResult
from saengine.actions.view import ProjectView
from saengine.library.substructure import (
    PILE_PREFIX,
    PileGrid,
    PileGridLine,
    PileType,
    Substructure,
)

Point = list[float]


def _checked(data: dict[str, Any], field: str) -> None:
    """Refused with the substructure model's reason when ``data`` does not validate."""
    try:
        Substructure.model_validate(data)
    except ValidationError as error:
        first = error.errors()[0]
        refuse(
            f"The substructure is not valid: {first['msg'].removeprefix('Value error, ')}.",
            field,
            None,
        )


def _list(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return data.setdefault(key, [])


def _free(taken: set[str], prefix: str) -> str:
    n = 1
    while f"{prefix}{n}" in taken:
        n += 1
    return f"{prefix}{n}"


# ── pile types ──


def _type_params() -> type[Params]:
    """``id`` and every field of :class:`PileType` optional (a new type needs its diameter and
    length; its material defaults to the project's concrete)."""
    fields: dict[str, Any] = {
        "id": (str, Field(description="The pile type to change, or a new one's id (e.g. P600)."))
    }
    for name, info in PileType.model_fields.items():
        if name != "id":
            fields[name] = (
                info.annotation | None,
                Field(default=None, title=info.title, description=info.description),
            )
    return create_model("PileTypeSetParams", __base__=Params, **fields)


PileTypeSetParams = _type_params()


@action(
    "pile.type.set",
    summary="Add or change a pile type: kind (bored, driven), size, length below the cap, "
    "material, head fixity and the other design values (null: the default again).",
    params=PileTypeSetParams,
    parts=("substructure",),
    kind="edit",
    example={"id": "P500", "kind": "bored", "diameter": 500, "length": 18000},
)
def pile_type_set(view: ProjectView, p: Any) -> ActionResult:
    from saengine.library.materials import Category, default_of

    data = _substructure(view)
    types = _list(data, "pileTypes")
    existing = next((t for t in types if t.get("id") == p.id), None)
    patch = plain(given(p, *(n for n in type(p).model_fields if n != "id")))
    if existing is None:
        missing = [n for n in ("diameter", "length") if patch.get(n) is None]
        if missing:
            refuse(f"A new pile type needs its {', '.join(missing)} [mm].", missing[0], None)
        if patch.get("material") is None:
            patch["material"] = default_of(view.read(MATERIALS, {}), Category.CONCRETE)
    elif not patch:
        refuse("Give what to change (kind, diameter, length, material, ...).", "id", p.id)
    for name, value in patch.items():
        if value is None and PileType.model_fields[name].is_required():
            refuse(f"{name} cannot be empty.", name, None)
    entry = {k: v for k, v in {**(existing or {"id": p.id}), **patch}.items() if v is not None}
    try:
        entry = plain(PileType.model_validate(entry))
    except ValidationError as error:
        first = error.errors()[0]
        refuse(
            f"The pile type is not valid: {first['msg'].removeprefix('Value error, ')}.",
            ".".join(str(x) for x in first["loc"]) or "id",
            first.get("input") if not isinstance(first.get("input"), dict | list) else None,
        )
        raise
    if existing is None:
        types.append(entry)
    else:
        existing.clear()
        existing.update(entry)
    view.put(SUBSTRUCTURE, data)
    size = f"Ø{fmt(entry['diameter'])} x {fmt(entry['length'])} mm"
    return ActionResult(
        message=f"Pile type {p.id} ({entry.get('kind', 'bored')}, {size}) "
        + ("added." if existing is None else "changed."),
        created=[p.id] if existing is None else [],
    )


class PileTypeDeleteParams(Params):
    id: str


@action(
    "pile.type.delete",
    summary="Delete a pile type that no pile uses.",
    params=PileTypeDeleteParams,
    parts=("substructure",),
    kind="edit",
    example={"id": "P500"},
)
def pile_type_delete(view: ProjectView, p: PileTypeDeleteParams) -> ActionResult:
    data = _substructure(view)
    types = _list(data, "pileTypes")
    if not any(t.get("id") == p.id for t in types):
        known = ", ".join(str(t.get("id")) for t in types) or "none"
        refuse(f"There is no pile type '{p.id}' (the types: {known}).", "id", p.id)
    users = [str(x.get("id")) for x in data.get("piles") or [] if x.get("type") == p.id]
    users += [str(t.get("id")) for t in data.get("loadTests") or [] if t.get("pileType") == p.id]
    if users:
        refuse(
            f"Pile type {p.id} is used by {', '.join(users[:8])}: delete those first.", "id", p.id
        )
    data["pileTypes"] = [t for t in types if t.get("id") != p.id]
    view.put(SUBSTRUCTURE, data)
    return ActionResult(message=f"Pile type {p.id} deleted.")


# ── the pile grid ──


class PileGridParams(Params):
    origin: Point | None = Field(
        default=None, min_length=2, max_length=2, description="Plan position of its origin [mm]."
    )
    rotation: float | None = Field(default=None, description="Of its x axis from the global X [°].")
    x: list[PileGridLine] | None = Field(
        default=None, description="Lines at x = position (local): [{label, position}, ...]."
    )
    y: list[PileGridLine] | None = Field(
        default=None, description="Lines at y = position (local): [{label, position}, ...]."
    )


@action(
    "pile.grid.set",
    summary="Set the pile grid the piles are set out on (its own origin, rotation and lines, "
    "independent of the building's grid); a list given replaces that list.",
    params=PileGridParams,
    parts=("substructure",),
    kind="edit",
    example={
        "x": [{"label": "P1", "position": 0}, {"label": "P2", "position": 1500}],
        "y": [{"label": "Q1", "position": 0}, {"label": "Q2", "position": 1500}],
    },
)
def pile_grid_set(view: ProjectView, p: PileGridParams) -> ActionResult:
    data = _substructure(view)
    patch = plain(given(p))
    if not patch:
        refuse("Give what to change (origin, rotation, x or y).", "x", None)
    grid = {k: v for k, v in {**(data.get("pileGrid") or {}), **patch}.items() if v is not None}
    try:
        data["pileGrid"] = plain(PileGrid.model_validate(grid))
    except ValidationError as error:
        first = error.errors()[0]
        refuse(
            f"The pile grid is not valid: {first['msg'].removeprefix('Value error, ')}.",
            ".".join(str(x) for x in first["loc"]) or "x",
            None,
        )
    view.put(SUBSTRUCTURE, data)
    count = len(data["pileGrid"].get("x") or []) * len(data["pileGrid"].get("y") or [])
    return ActionResult(message=f"Pile grid set: {count} grid points.")


# ── piles ──


def _positions(data: dict[str, Any], at: list[str | Point], field: str) -> list[Point]:
    """Plan positions of ``at``: [x, y] mm, or a point of the pile grid "<x label>-<y label>"."""
    grid = data.get("pileGrid")
    points: dict[str, Point] = {}
    if grid:
        model = PileGrid.model_validate(grid)
        points = {f"{gx}-{gy}": xy for gx, gy, xy in model.intersections()}
    out = []
    for ref in at:
        if isinstance(ref, str):
            if ref not in points:
                refuse(
                    f"There is no pile grid point '{ref}'"
                    + (
                        f" (e.g. {next(iter(points))})."
                        if points
                        else ": set the pile grid first (pile.grid.set)."
                    ),
                    field,
                    ref,
                )
            out.append([round(v, 1) for v in points[ref]])
        else:
            if len(ref) != 2:
                refuse("A position is [x, y] in mm.", field, ref)
            out.append([float(ref[0]), float(ref[1])])
    return out


class PileAddParams(Params):
    type: str = Field(description="The pile type (pile.type.set).")
    at: list[str | Point] = Field(
        min_length=1,
        description='Where: [x, y] in mm, or pile grid points "<x label>-<y label>" (e.g. P1-Q1).',
    )


@action(
    "pile.add",
    summary="Place piles of a pile type in plan (at positions or pile grid points); a pile cap "
    "then names them.",
    params=PileAddParams,
    parts=("substructure",),
    kind="edit",
    example={"type": "P500", "at": ["P1-Q1", "P2-Q1", [750, 1500]]},
)
def pile_add(view: ProjectView, p: PileAddParams) -> ActionResult:
    data = _substructure(view)
    if not any(t.get("id") == p.type for t in data.get("pileTypes") or []):
        refuse(f"There is no pile type '{p.type}' (pile.type.set).", "type", p.type)
    piles = _list(data, "piles")
    taken = {str(x.get("id")) for x in piles}
    created = []
    for xy in _positions(data, p.at, "at"):
        clash = next((x for x in piles if math.dist(x.get("position") or [0, 0], xy) < 1), None)
        if clash is not None:
            refuse(f"Pile {clash['id']} is at ({fmt(xy[0])}, {fmt(xy[1])}) already.", "at", xy)
        pile_id = _free(taken, PILE_PREFIX)
        taken.add(pile_id)
        piles.append({"id": pile_id, "type": p.type, "position": xy})
        created.append(pile_id)
    _checked(data, "at")
    view.put(SUBSTRUCTURE, data)
    return ActionResult(
        message=f"{len(created)} piles placed: {', '.join(created)}.", created=created
    )


class PileDeleteParams(Params):
    ids: list[str] = Field(min_length=1)


@action(
    "pile.delete",
    summary="Delete piles that no pile cap stands on.",
    params=PileDeleteParams,
    parts=("substructure",),
    kind="edit",
    example={"ids": ["PL1"]},
)
def pile_delete(view: ProjectView, p: PileDeleteParams) -> ActionResult:
    data = _substructure(view)
    piles = _list(data, "piles")
    have = {x.get("id") for x in piles}
    missing = [i for i in p.ids if i not in have]
    if missing:
        refuse(f"There is no pile {', '.join(missing)}.", "ids", missing)
    caps = [
        f"{f.get('id')} ({', '.join(set(p.ids) & set(f.get('piles') or []))})"
        for f in data["foundations"]
        if set(p.ids) & set(f.get("piles") or [])
    ]
    if caps:
        refuse(
            f"Pile caps stand on them: {'; '.join(caps)}. Change the caps first (pile.cap.set) "
            "or delete them with their piles (pile.cap.delete with deletePiles).",
            "ids",
            p.ids,
        )
    data["piles"] = [x for x in piles if x.get("id") not in p.ids]
    view.put(SUBSTRUCTURE, data)
    return ActionResult(message=f"Deleted piles {', '.join(p.ids)}.")


# ── pile caps ──


class CapFields(Params):
    piles: list[str] | None = Field(
        default=None, description="Ids of the placed piles it stands on (all of one type)."
    )
    pileType: str | None = Field(
        default=None, description="Or: new piles of this type at the layout's offsets."
    )
    layout: list[Point] | None = Field(
        default=None,
        description="With pileType: the piles' offsets [[dx, dy], ...] mm from the cap's centre "
        "in its local axes (placed as new piles PL<n>).",
    )
    columns: list[str] | None = Field(default=None, description="Column ids it carries.")
    at: P.PointRef | None = Field(
        default=None, description="Or: the grid point of the column it carries (lowest storey)."
    )
    center: Point | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description="Plan position of its centre [x, y] mm; default: the centroid of its piles "
        "(with a layout: of its columns).",
    )
    length: float | None = Field(default=None, gt=0, description="Along its local x [mm].")
    width: float | None = Field(default=None, gt=0, description="Along its local y [mm].")
    thickness: float | None = Field(default=None, gt=0, description="[mm]")
    rotation: float | None = Field(default=None, description="[°]")
    foundingLevel: float | None = Field(
        default=None, description="Level of its underside, project datum [mm]."
    )
    material: str | None = Field(default=None, description="Concrete id; default: the project's.")


class CapAddParams(CapFields):
    id: str | None = Field(default=None, description="Default: the next free F<n>.")


class CapSetParams(CapFields):
    id: str = Field(description="The pile cap to change.")


def _cap_columns(view: ProjectView, p: CapFields) -> list[str] | None:
    plan = view.read(FLOOR_PLAN)
    columns = p.columns or (_columns_at(plan, p.at) if p.at is not None else None)
    if columns:
        known = {c["id"] for c in P.members(plan, "columns")}
        for c in columns:
            if c not in known:
                refuse(f"There is no column '{c}'.", "columns", c)
    return columns


def _centre_of(view: ProjectView, columns: list[str]) -> Point:
    plan = view.read(FLOOR_PLAN)
    points = [P.where(plan, c["at"]) for c in P.members(plan, "columns") if c["id"] in columns]
    return [sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points)]


def _fill_cap(
    view: ProjectView, data: dict[str, Any], cap: dict[str, Any], p: CapFields
) -> list[str]:
    """``p`` into ``cap``; the ids of the piles it placed."""
    columns = _cap_columns(view, p)
    if columns:
        cap["columns"] = columns
    if p.piles is not None and (p.pileType or p.layout):
        refuse("Give the cap's piles, or a pileType and layout, not both.", "piles", p.piles)
    if p.center is not None:
        cap["center"] = [float(v) for v in p.center]
    for name in ("length", "width", "thickness", "rotation", "foundingLevel", "material"):
        value = getattr(p, name)
        if value is not None:
            cap[name] = value
    placed: list[str] = []
    piles = _list(data, "piles")
    if p.piles is not None:
        known = {x.get("id"): x for x in piles}
        unknown = [i for i in p.piles if i not in known]
        if unknown:
            refuse(f"There is no pile {', '.join(unknown)} (pile.add).", "piles", unknown)
        cap["piles"] = list(p.piles)
        if p.center is None:
            xs = [known[i]["position"] for i in p.piles]
            cap["center"] = [
                round(sum(x for x, _ in xs) / len(xs), 1),
                round(sum(y for _, y in xs) / len(xs), 1),
            ]
    elif p.pileType or p.layout:
        if not (p.pileType and p.layout):
            refuse("New piles need both the pileType and the layout.", "layout", p.layout)
        if not any(t.get("id") == p.pileType for t in data.get("pileTypes") or []):
            refuse(f"There is no pile type '{p.pileType}' (pile.type.set).", "pileType", p.pileType)
        if "center" not in cap:
            if not cap.get("columns"):
                refuse("Give the cap's centre or its columns to place the piles.", "center", None)
            cap["center"] = [round(v, 1) for v in _centre_of(view, cap["columns"])]
        old = set(cap.get("piles") or [])
        data["piles"] = piles = [x for x in piles if x.get("id") not in old]
        taken = {str(x.get("id")) for x in piles}
        a = math.radians(float(cap.get("rotation") or 0))
        c, s = math.cos(a), math.sin(a)
        cx, cy = cap["center"]
        for dx, dy in p.layout:
            pile_id = _free(taken, PILE_PREFIX)
            taken.add(pile_id)
            position = [round(cx + dx * c - dy * s, 1), round(cy + dx * s + dy * c, 1)]
            piles.append({"id": pile_id, "type": p.pileType, "position": position})
            placed.append(pile_id)
        cap["piles"] = placed
    return placed


def _check_cap(data: dict[str, Any], cap: dict[str, Any]) -> None:
    from saengine.library.substructure import Foundation

    try:
        Foundation.model_validate(cap)
    except ValidationError as error:
        first = error.errors()[0]
        refuse(
            f"The pile cap is not valid: {first['msg'].removeprefix('Value error, ')}.",
            ".".join(str(x) for x in first["loc"]) or "id",
            None,
        )
    _checked(data, "piles")


@action(
    "pile.cap.add",
    summary="Add a pile cap over piles: the placed piles it stands on (or new piles of a type "
    "at a layout of offsets), the columns it carries and its size.",
    params=CapAddParams,
    parts=("substructure",),
    kind="edit",
    example={
        "at": "A-1",
        "pileType": "P500",
        "layout": [[-750, -750], [750, -750], [-750, 750], [750, 750]],
        "length": 2500,
        "width": 2500,
        "thickness": 900,
    },
)
def pile_cap_add(view: ProjectView, p: CapAddParams) -> ActionResult:
    from saengine.library.materials import Category, default_of

    data = _substructure(view)
    taken = {str(f.get("id")) for f in data["foundations"]}
    cap_id = p.id or _free(taken, "F")
    if cap_id in taken:
        refuse(f"There is a foundation '{cap_id}' already (pile.cap.set).", "id", p.id)
    missing = [n for n in ("length", "width", "thickness") if getattr(p, n) is None]
    if missing:
        refuse(f"A new pile cap needs its {', '.join(missing)} [mm].", missing[0], None)
    if p.piles is None and not (p.pileType or p.layout):
        refuse("A pile cap needs its piles (piles, or pileType and layout).", "piles", None)
    material = p.material or default_of(view.read(MATERIALS, {}), Category.CONCRETE)
    cap: dict[str, Any] = {"id": cap_id, "type": "pileCap", "material": material}
    placed = _fill_cap(view, data, cap, p)
    data["foundations"].append(cap)
    _check_cap(data, cap)
    view.put(SUBSTRUCTURE, data)
    size = "x".join(fmt(cap[k]) for k in ("length", "width", "thickness"))
    under = f" under {', '.join(cap['columns'])}" if cap.get("columns") else ""
    return ActionResult(
        message=f"Pile cap {cap_id} ({size} mm) on {len(cap['piles'])} piles{under}.",
        created=[cap_id, *placed],
    )


@action(
    "pile.cap.set",
    summary="Change a pile cap: its piles (a new list, or new piles at a layout, which replace "
    "the ones it had), columns, centre, size, rotation or material.",
    params=CapSetParams,
    parts=("substructure",),
    kind="edit",
    example={"id": "F1", "thickness": 1000},
)
def pile_cap_set(view: ProjectView, p: CapSetParams) -> ActionResult:
    data = _substructure(view)
    cap = next((f for f in data["foundations"] if f.get("id") == p.id), None)
    if cap is None or cap.get("type") != "pileCap":
        caps = [str(f.get("id")) for f in data["foundations"] if f.get("type") == "pileCap"]
        refuse(
            f"There is no pile cap '{p.id}' (the caps: {', '.join(caps) or 'none'}).", "id", p.id
        )
        raise AssertionError
    if not given(p, *CapFields.model_fields):
        refuse("Give what to change (piles, columns, center, length, width, ...).", "id", p.id)
    placed = _fill_cap(view, data, cap, p)
    _check_cap(data, cap)
    view.put(SUBSTRUCTURE, data)
    return ActionResult(
        message=f"Pile cap {p.id} changed ({', '.join(sorted(given(p, *CapFields.model_fields)))}).",
        created=placed,
    )


class CapDeleteParams(Params):
    ids: list[str] = Field(min_length=1)
    deletePiles: bool = Field(
        default=False, description="Also delete the piles they stand on (else they stay placed)."
    )


@action(
    "pile.cap.delete",
    summary="Delete pile caps (with their tie beams; their piles too when deletePiles is true).",
    params=CapDeleteParams,
    parts=("substructure",),
    kind="edit",
    example={"ids": ["F1"], "deletePiles": True},
)
def pile_cap_delete(view: ProjectView, p: CapDeleteParams) -> ActionResult:
    data = _substructure(view)
    caps = {f.get("id"): f for f in data["foundations"] if f.get("type") == "pileCap"}
    missing = [i for i in p.ids if i not in caps]
    if missing:
        refuse(f"There is no pile cap {', '.join(missing)}.", "ids", missing)
    data["foundations"] = [f for f in data["foundations"] if f.get("id") not in p.ids]
    extra: list[str] = []
    ties = [t for t in data.get("tieBeams") or [] if {t.get("from"), t.get("to")} & set(p.ids)]
    if ties:
        data["tieBeams"] = [t for t in data["tieBeams"] if t not in ties]
        extra.append(f"tie beams {', '.join(str(t.get('id')) for t in ties)}")
    if p.deletePiles:
        gone = {i for c in p.ids for i in caps[c].get("piles") or []}
        data["piles"] = [x for x in data.get("piles") or [] if x.get("id") not in gone]
        if gone:
            extra.append(f"{len(gone)} piles")
    view.put(SUBSTRUCTURE, data)
    with_ = f" with {' and '.join(extra)}" if extra else ""
    return ActionResult(message=f"Deleted pile caps {', '.join(p.ids)}{with_}.")
