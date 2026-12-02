"""Building model addition actions (06 BIM ``additions``, issue #280): the elements the building
model adds to what the floor plan gives it, which rebuilding keeps: slab openings, wall
openings, stairs, inclined members (braces, sloped beams, raking columns) and post-tensioning
tendons in slabs. Each kind has add, set and delete; an entry is checked by its model in
:mod:`saengine.library.bim` (the parameters are that model's fields) and by the building
model's checks of what it refers to (its host slab or wall, its storeys, its object type), so
an unknown host is refused, not saved. They need the building model (Run All's first step, or
``run.step bim``)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field, ValidationError, create_model

from saengine.actions.catalogue._util import Params, given, plain
from saengine.actions.catalogue.releases import _bim, _next
from saengine.actions.errors import refuse
from saengine.actions.paths import BIM, OBJECTS
from saengine.actions.registry import action
from saengine.actions.result import ActionResult
from saengine.actions.view import ProjectView
from saengine.library.bim import (
    BuildingModel,
    InclinedMember,
    SlabOpening,
    SlabTendon,
    Stair,
    WallOpening,
)


@dataclass(frozen=True)
class Kind:
    name: str  # the action's noun: opening.slab
    key: str  # its list in ``additions``
    model: type[BaseModel]
    prefix: str  # ids of new entries: SO1, SO2, ...
    label: str  # in messages
    what: str  # what it is, for the summary
    host: str | None = None  # the element kind its ``host`` names


KINDS = (
    Kind(
        "opening.slab",
        "slabOpenings",
        SlabOpening,
        "SO",
        "slab opening",
        "a rectangular hole through a slab (shafts, stair wells, ducts)",
        "slab",
    ),
    Kind(
        "opening.wall",
        "wallOpenings",
        WallOpening,
        "WO",
        "wall opening",
        "a door or window hole through a wall",
        "wall",
    ),
    Kind(
        "stair",
        "stairs",
        Stair,
        "ST",
        "stair",
        "a straight waist-slab flight between two storeys (a staircase type of 04 Objects)",
    ),
    Kind(
        "member.inclined",
        "members",
        InclinedMember,
        "IM",
        "inclined member",
        "a brace, sloped beam or raking column between two points in space",
    ),
    Kind(
        "tendon",
        "slabTendons",
        SlabTendon,
        "PT",
        "slab tendon",
        "a banded or distributed group of post-tensioning tendons in a slab, with its profile",
        "slab",
    ),
)


def _add_params(kind: Kind) -> type[Params]:
    """The model's fields as they are (required ones required), with ``id`` optional."""
    fields: dict[str, Any] = {
        "id": (
            str | None,
            Field(default=None, description=f"Default: the next free {kind.prefix}<n>."),
        )
    }
    for name, info in kind.model.model_fields.items():
        if name != "id":
            fields[name] = (info.annotation, info)
    return create_model(f"{kind.model.__name__}AddParams", __base__=Params, **fields)


def _set_params(kind: Kind) -> type[Params]:
    """``id`` and every other field of the model optional (null: its default again)."""
    fields: dict[str, Any] = {"id": (str, Field(description=f"The {kind.label} to change."))}
    for name, info in kind.model.model_fields.items():
        if name != "id":
            fields[name] = (
                info.annotation | None,
                Field(default=None, title=info.title, description=info.description),
            )
    return create_model(f"{kind.model.__name__}SetParams", __base__=Params, **fields)


class DeleteParams(Params):
    ids: list[str] = Field(min_length=1)


def _entries(bim: dict[str, Any], kind: Kind) -> list[dict[str, Any]]:
    return bim["additions"].setdefault(kind.key, [])


def _checked(view: ProjectView, bim: dict[str, Any], kind: Kind, entry: dict[str, Any]) -> dict:
    """``entry`` as its model reads it, its host, storeys and type checked by the building model;
    refused with the reason otherwise."""
    try:
        model = kind.model.model_validate(entry)
    except ValidationError as error:
        first = error.errors()[0]
        refuse(
            f"The {kind.label} is not valid: {first['msg'].removeprefix('Value error, ')}.",
            ".".join(str(x) for x in first["loc"]) or "id",
            first.get("input") if not isinstance(first.get("input"), dict | list) else None,
        )
        raise
    checked = plain(model)
    kinds = {
        str(e.get("id")): e.get("kind") for e in bim.get("elements") or [] if isinstance(e, dict)
    }
    if kind.host is not None and kinds.get(checked["host"]) != kind.host:
        refuse(
            f"There is no {kind.host} '{checked['host']}' in the building model.",
            "host",
            checked["host"],
        )
    if checked["id"] in kinds:
        refuse(
            f"'{checked['id']}' is an element of the building model: choose another id.",
            "id",
            checked["id"],
        )
    stories = [str(s.get("id")) for s in bim.get("stories") or [] if isinstance(s, dict)]
    for field in ("base", "top"):
        if field in checked and checked[field] not in stories:
            refuse(
                f"There is no storey '{checked[field]}' in the building model "
                f"({', '.join(stories) or 'none'}).",
                field,
                checked[field],
            )
    # The building model's own checks of this entry (it fits its host, its type's kind).
    trial = {**bim, "additions": {**bim["additions"]}}
    trial["additions"][kind.key] = [
        checked if e.get("id") == checked["id"] else e for e in _entries(bim, kind)
    ]
    if not any(e.get("id") == checked["id"] for e in _entries(bim, kind)):
        trial["additions"][kind.key] = [*_entries(bim, kind), checked]
    try:
        building = BuildingModel.model_validate(trial)
    except ValidationError:
        return checked  # the file had problems before: the part check reports them
    problems = building.check_additions()
    objects = view.read(OBJECTS, None)
    if objects is not None:
        from saengine.library.objects import ObjectLibrary

        try:
            problems += building.check_objects(ObjectLibrary.model_validate(objects))
        except ValidationError:
            pass
    mine = [p for p in problems if p.startswith(f"{checked['id']}:")]
    if mine:
        reason = mine[0].removeprefix(f"{checked['id']}: ")
        refuse(f"{kind.label.capitalize()} {checked['id']}: {reason}.", "id", checked["id"])
    return checked


def _find(bim: dict[str, Any], kind: Kind, entry_id: str) -> dict[str, Any]:
    for e in _entries(bim, kind):
        if e.get("id") == entry_id:
            return e
    known = ", ".join(str(e.get("id")) for e in _entries(bim, kind)) or "none"
    refuse(f"There is no {kind.label} '{entry_id}' (the model's: {known}).", "id", entry_id)
    raise AssertionError


def _register(kind: Kind, example: dict[str, Any], change: dict[str, Any]) -> None:
    add_params = _add_params(kind)
    set_params = _set_params(kind)

    def add(view: ProjectView, p: Any) -> ActionResult:
        bim = _bim(view)
        entries = _entries(bim, kind)
        entry_id = p.id or _next(bim, kind.prefix)
        if any(e.get("id") == entry_id for e in entries):
            refuse(f"There is a {kind.label} '{entry_id}' already ({kind.name}.set).", "id", p.id)
        raw = {"id": entry_id, **plain(given(p, *(n for n in type(p).model_fields if n != "id")))}
        entry = _checked(view, bim, kind, {k: v for k, v in raw.items() if v is not None})
        entries.append(entry)
        view.put(BIM, bim)
        return ActionResult(
            message=f"{kind.label.capitalize()} {entry_id} added.", created=[entry_id]
        )

    def change_fn(view: ProjectView, p: Any) -> ActionResult:
        bim = _bim(view)
        entry = _find(bim, kind, p.id)
        patch = plain(given(p, *(n for n in type(p).model_fields if n != "id")))
        if not patch:
            refuse(
                f"Give what to change ({', '.join(list(type(p).model_fields)[1:])}).", "id", p.id
            )
        for name, value in patch.items():
            if value is None and kind.model.model_fields[name].is_required():
                refuse(f"{name} cannot be empty.", name, None)
        changed = {k: v for k, v in {**entry, **patch}.items() if v is not None}
        checked = _checked(view, bim, kind, changed)
        entry.clear()
        entry.update(checked)
        view.put(BIM, bim)
        return ActionResult(
            message=f"{kind.label.capitalize()} {p.id} changed ({', '.join(sorted(patch))})."
        )

    def delete(view: ProjectView, p: DeleteParams) -> ActionResult:
        bim = _bim(view)
        entries = _entries(bim, kind)
        have = {e.get("id") for e in entries}
        missing = [i for i in p.ids if i not in have]
        if missing:
            refuse(f"There is no {kind.label} {', '.join(missing)}.", "ids", missing)
        bim["additions"][kind.key] = [e for e in entries if e.get("id") not in p.ids]
        extra = ""
        if kind.key == "members":  # their end releases go with them
            releases = bim["additions"].get("endReleases") or []
            kept = [r for r in releases if r.get("member") not in p.ids]
            if len(kept) != len(releases):
                bim["additions"]["endReleases"] = kept
                extra = " with their end releases"
        view.put(BIM, bim)
        return ActionResult(message=f"Deleted {kind.label}s {', '.join(p.ids)}{extra}.")

    action(
        f"{kind.name}.add",
        summary=f"Add a {kind.label} to the building model: {kind.what}.",
        params=add_params,
        parts=("bim",),
        kind="edit",
        example=example,
    )(add)
    action(
        f"{kind.name}.set",
        summary=f"Change a {kind.label} of the building model: the fields given (null: the "
        "default again).",
        params=set_params,
        parts=("bim",),
        kind="edit",
        example=change,
    )(change_fn)
    action(
        f"{kind.name}.delete",
        summary=f"Delete {kind.label}s of the building model by their ids.",
        params=DeleteParams,
        parts=("bim",),
        kind="edit",
        example={"ids": [f"{kind.prefix}1"]},
    )(delete)


_EXAMPLES: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "opening.slab": (
        {"host": "S1", "x": 2500, "y": 2000, "xDim": 1200, "yDim": 900},
        {"id": "SO1", "xDim": 1500},
    ),
    "opening.wall": (
        {"host": "W1", "offset": 600, "sill": 0, "width": 900, "height": 2100},
        {"id": "WO1", "sill": 900, "height": 1200},
    ),
    "stair": (
        {"type": "STR", "base": "L0", "top": "L1", "x": 1200, "y": 500, "direction": 90},
        {"id": "ST1", "direction": 0},
    ),
    "member.inclined": (
        {"type": "BR1", "x1": 0, "y1": 0, "z1": 0, "x2": 5000, "y2": 0, "z2": 3000},
        {"id": "IM1", "z2": 3500},
    ),
    "tendon": (
        {
            "host": "S1",
            "x1": 0,
            "y1": 2000,
            "x2": 10000,
            "y2": 2000,
            "width": 2000,
            "profile": [
                {"at": 0, "height": 160},
                {"at": 5000, "height": 40},
                {"at": 10000, "height": 160},
            ],
        },
        {"id": "PT1", "count": 6},
    ),
}

for _kind in KINDS:
    _register(_kind, *_EXAMPLES[_kind.name])
