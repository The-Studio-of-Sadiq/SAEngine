"""Stiffness modifiers and design overwrites of placed members as actions (issue #280), by the
floor plan Properties panel's rules (``modifiersModel.ts``), so the panel, the terminal and the
assistant are one code path.

A member of ``05 Floor Plan/floor-plan.json`` may carry::

    "modifiers":        { "I33": 0.35, "I22": 0.35, "J": 0.1, "mass": 1, ... }
    "designOverwrites": { "k3": 1.2, "k2": 1, "Lu3": 2800, "Lu2": 2800,
                          "Lb": 3000, "framing": "sway", "stiffenerSpacing": 1500 }

A key that is absent inherits (the member's object type, else the code's cracked factor or
"auto"); an empty group is removed. Which keys a member has follows its object type's kind
(a slab has no I33; footings have none). An edit on a typical floor is made on the members at the
same place on the family's other storeys too, unless ``thisStoreyOnly``.
"""

from __future__ import annotations

import math
import re
from typing import Any, Literal

from pydantic import Field

from saengine.actions.catalogue import _plan as P
from saengine.actions.catalogue._util import Params
from saengine.actions.errors import refuse
from saengine.actions.paths import FLOOR_PLAN, OBJECTS
from saengine.actions.registry import action
from saengine.actions.result import ActionResult
from saengine.actions.view import ProjectView

FieldGroup = Literal["modifiers", "designOverwrites"]

FRAME_MODIFIER_KEYS = ("A", "As2", "As3", "J", "I22", "I33", "mass", "weight")
SHELL_MODIFIER_KEYS = ("membrane", "bending", "mass", "weight")
DESIGN_OVERWRITE_KEYS = ("k3", "k2", "Lu3", "Lu2", "Lb", "framing", "stiffenerSpacing")
FRAMINGS = ("auto", "braced", "sway")
#: The kind of a group's members when their object type is missing.
GROUP_KIND = {
    "columns": "column",
    "beams": "beam",
    "walls": "wall",
    "slabs": "slab",
    "footings": "footing",
}
LENGTH_KEYS = ("Lu3", "Lu2", "Lb", "stiffenerSpacing")

#: Largest modifier taken: ten times the gross section is surely a typing slip.
MODIFIER_MAX = 10
#: Stiffness modifiers below this leave the member almost without stiffness.
MODIFIER_LOW = 0.1
#: Mass or weight modifiers above this are more often loads that belong in the load cases.
MASS_HIGH = 2
#: The largest effective length factor taken.
K_MAX = 10
#: Effective length factors below this are unusual.
K_LOW = 0.5
#: Unbraced lengths [mm] shorter than this are unusual.
LENGTH_LOW = 300
#: Unbraced lengths [mm] longer than this are unusual for a building.
LENGTH_HIGH = 30000

ONLY_HELP = (
    "On a typical floor: change only these members, not their twins on the family's other storeys."
)


def keys_of(group: str, kind: str | None) -> tuple[str, ...]:
    """The keys of ``group`` an object kind has."""
    if group == "modifiers":
        if kind in ("beam", "column", "brace"):
            return FRAME_MODIFIER_KEYS
        return SHELL_MODIFIER_KEYS if kind in ("slab", "wall") else ()
    return {
        "column": ("k3", "k2", "Lu3", "Lu2", "framing"),
        "beam": ("k3", "k2", "Lu3", "Lu2", "Lb", "stiffenerSpacing"),
        "brace": ("k3", "k2", "Lu3", "Lu2"),
    }.get(kind or "", ())


def _is_stiffness(key: str) -> bool:
    return (
        key in FRAME_MODIFIER_KEYS
        and key not in ("mass", "weight")
        or key in SHELL_MODIFIER_KEYS[:2]
    )


def _number(value: Any) -> float:
    """A number, or "0.35" / "0,35" (a decimal comma) as typed; NaN when it is none."""
    if isinstance(value, bool):
        return math.nan
    if isinstance(value, int | float):
        return float(value)
    text = re.sub(r"^(-?\d*),(\d+)$", r"\1.\2", str(value).strip())
    try:
        return float(text) if text else math.nan
    except ValueError:
        return math.nan


def check_value(group: str, key: str, value: Any) -> float | str | None:
    """The value to store (None clears the field), as the panel's ``checkField``; refused when it
    cannot be stored."""
    if key == "framing":
        if value is None or value == "":
            return None
        if value not in FRAMINGS:
            refuse("Framing must be auto, braced or sway.", "value", value)
        return None if value == "auto" else value
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    v = _number(value)
    if not math.isfinite(v):
        refuse("Give a number, or null for the inherited value.", "value", value)
    if group == "modifiers":
        if v <= 0 if _is_stiffness(key) else v < 0:
            refuse(
                "A stiffness modifier must be more than 0."
                if _is_stiffness(key)
                else "A mass or weight modifier cannot be negative.",
                "value",
                value,
            )
        if v > MODIFIER_MAX:
            refuse(f"A modifier can be at most {MODIFIER_MAX}.", "value", value)
    elif v <= 0:
        refuse("Must be more than 0.", "value", value)
    elif key in ("k3", "k2") and v > K_MAX:
        refuse(f"An effective length factor can be at most {K_MAX}.", "value", value)
    return int(v) if v.is_integer() else v


def field_warning(group: str, key: str, value: float) -> str | None:
    """A warning for an unusual value (the panel's ``fieldWarning`` without the framing)."""
    if group == "modifiers":
        if key in ("mass", "weight"):
            if value == 0:
                return (
                    "No mass: the member is left out of the seismic weight and the modes."
                    if key == "mass"
                    else "No weight: the member's self-weight is left out of the dead load."
                )
            if value > MASS_HIGH:
                return (
                    "More than twice the member's own: added mass is usually entered as a load "
                    "instead."
                )
            return None
        if value > 1:
            return "Stiffer than the gross section: unusual."
        if value < MODIFIER_LOW:
            return (
                f"Below {MODIFIER_LOW:g}: the member hardly takes any force this way. Check that "
                "this is intended."
            )
        return None
    if key in ("k3", "k2"):
        return f"Below {K_LOW:g}: less than a member fixed at both ends." if value < K_LOW else None
    if key in LENGTH_KEYS:
        if value < LENGTH_LOW:
            return f"Shorter than {LENGTH_LOW} mm: check the unit (mm)."
        if value > LENGTH_HIGH:
            return f"Longer than {LENGTH_HIGH // 1000} m: check the unit (mm)."
    return None


def with_field(member: dict[str, Any], group: str, key: str, value: Any) -> dict[str, Any]:
    """``member`` with ``group.key`` set to ``value`` (None removes it); an empty group is
    removed. Not in place."""
    fields = dict(member.get(group) or {}) if isinstance(member.get(group), dict) else {}
    if value is None:
        fields.pop(key, None)
    else:
        fields[key] = value
    out = dict(member)
    if fields:
        out[group] = fields
    else:
        out.pop(group, None)
    return out


def _kinds(view: ProjectView) -> dict[str, str]:
    objects = view.read(OBJECTS, {"objects": []})
    items = objects.get("objects") if isinstance(objects, dict) else None
    return {
        o.get("id"): o.get("kind")
        for o in items or []
        if isinstance(o, dict) and isinstance(o.get("kind"), str)
    }


def _edit(
    view: ProjectView, ids: list[str], only: bool, change: Any
) -> tuple[list[str], list[str]]:
    """Applies ``change(member, kind)`` (the new member, or None to leave it) to each member of
    ``ids`` and, unless ``only``, to its twins on the typical family; the changed ids and the
    twins' ids. Refused when nothing changes."""
    plan = view.part(FLOOR_PLAN)
    kinds = _kinds(view)
    changed: list[str] = []
    followed: list[str] = []
    for member_id in ids:
        group, member = P.find_member(plan, member_id)
        targets = [member] + ([] if only else P.twins(plan, group, member))
        for target in targets:
            kind = kinds.get(target.get("type")) or GROUP_KIND[group]
            updated = change(target, kind)
            if updated is None or updated == target:
                continue
            target.clear()
            target.update(updated)
            if target is member:
                changed.append(member_id)
            elif target["id"] not in ids and target["id"] not in followed:
                followed.append(target["id"])
    if not changed:
        refuse("Nothing to change: the selected members already have this value.", "ids", ids)
    view.put(FLOOR_PLAN, plan)
    return changed, followed


def _also(followed: list[str]) -> str:
    return f" (and their twins on the typical floors: {', '.join(followed)})" if followed else ""


class MemberFieldsSetParams(Params):
    ids: list[str] = Field(min_length=1, description="Member ids (columns, beams, walls, slabs).")
    group: FieldGroup = Field(
        description='"modifiers" (stiffness modifiers) or "designOverwrites".'
    )
    key: str = Field(
        description="modifiers: A, As2, As3, J, I22, I33 (frames), membrane, bending (slabs, "
        "walls), mass, weight; designOverwrites: k3, k2, Lu3, Lu2 [mm], Lb [mm] (beams), "
        "framing (columns: auto, braced, sway), stiffenerSpacing [mm] (beams)."
    )
    value: float | str | None = Field(
        default=None,
        description="The value; null (or framing auto) clears it back to the inherited one.",
    )
    thisStoreyOnly: bool = Field(default=False, description=ONLY_HELP)


@action(
    "member.fields.set",
    summary="Set (or clear, value null) one stiffness modifier or design overwrite of members; "
    "members whose kind has no such field are left; on a typical floor the twins follow.",
    params=MemberFieldsSetParams,
    parts=("floorPlan",),
    kind="edit",
    example={"ids": ["B1", "B2"], "group": "modifiers", "key": "J", "value": 0.1},
)
def member_fields_set(view: ProjectView, p: MemberFieldsSetParams) -> ActionResult:
    known = (
        FRAME_MODIFIER_KEYS + SHELL_MODIFIER_KEYS[:2]
        if p.group == "modifiers"
        else DESIGN_OVERWRITE_KEYS
    )
    if p.key not in known:
        refuse(f"{p.group} has no '{p.key}' (it has {', '.join(known)}).", "key", p.key)
    value = check_value(p.group, p.key, p.value)

    def change(member: dict[str, Any], kind: str | None) -> dict[str, Any] | None:
        return (
            with_field(member, p.group, p.key, value) if p.key in keys_of(p.group, kind) else None
        )

    changed, followed = _edit(view, p.ids, p.thisStoreyOnly, change)
    warning = field_warning(p.group, p.key, value) if isinstance(value, int | float) else None
    said = "cleared" if value is None else f"= {value}"
    return ActionResult(
        message=f"{p.key} {said} on {', '.join(changed)}{_also(followed)}.",
        warnings=[warning] if warning else [],
        data={"ids": changed, "twins": followed},
    )


class MemberFieldsResetParams(Params):
    ids: list[str] = Field(min_length=1, description="Member ids (columns, beams, walls, slabs).")
    group: FieldGroup = Field(
        description='"modifiers" (stiffness modifiers) or "designOverwrites".'
    )
    thisStoreyOnly: bool = Field(default=False, description=ONLY_HELP)


@action(
    "member.fields.reset",
    summary="Clear all stiffness modifiers (or all design overwrites) of members, back to the "
    "inherited values; on a typical floor the twins follow.",
    params=MemberFieldsResetParams,
    parts=("floorPlan",),
    kind="edit",
    example={"ids": ["B1"], "group": "modifiers"},
)
def member_fields_reset(view: ProjectView, p: MemberFieldsResetParams) -> ActionResult:
    def change(member: dict[str, Any], _kind: str | None) -> dict[str, Any] | None:
        if member.get(p.group) is None:
            return None
        return {k: v for k, v in member.items() if k != p.group}

    changed, followed = _edit(view, p.ids, p.thisStoreyOnly, change)
    what = "Stiffness modifiers" if p.group == "modifiers" else "Design overwrites"
    return ActionResult(
        message=f"{what} of {', '.join(changed)} back to the inherited values{_also(followed)}.",
        data={"ids": changed, "twins": followed},
    )
