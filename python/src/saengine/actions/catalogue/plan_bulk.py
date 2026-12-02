"""Floor plan bulk edits and typical floors as actions (issue #280): many members moved, copied (an
array), mirrored about a grid line or rotated at once, copied to other storeys, the fill tools, and
a typical floor copied to its family or (re)defined. The rules are the floor plan editor's
(``floorPlanBulk.ts``, ``floorPlanTypical.ts``), so the plan's own edits, the terminal and the
assistant are one code path:

- members stay on grid points: a moved or copied point keeps its nearest intersection plus an
  offset in whole millimetres;
- nothing is placed twice: a copy or fill landing on a member already there (same group, level and
  place) is skipped and counted; a moved member that would land on another stays where it is;
- a copy on another storey keeps the source's plan label (B5 on L3 is "B5-L3"), else the next id;
- an edit on a typical floor is made on its whole family (``similarTo``): the edited storey's plan
  is copied to the others, each copy keeping the id of the member it replaces at that place, unless
  ``thisStoreyOnly``; it is refused while the family's plans differ (``storey.typical.sync``).
"""

from __future__ import annotations

import copy
import math
import re
from collections.abc import Callable
from typing import Any, Literal

from pydantic import Field

from saengine.actions.catalogue import _plan as P
from saengine.actions.catalogue._util import Params
from saengine.actions.catalogue.plan_edits import anchor, resolve
from saengine.actions.errors import refuse
from saengine.actions.paths import FLOOR_PLAN, LOADS
from saengine.actions.registry import action
from saengine.actions.result import ActionResult
from saengine.actions.view import ProjectView

Point = tuple[float, float]
Item = tuple[str, dict[str, Any]]

#: Distance [mm] within which two points are the same place.
SAME = 1
#: Characters a storey id keeps in a copy's id ("B5-L3").
ID_CHARS = re.compile(r"[^A-Za-z0-9._-]")
#: The groups whose ids are counted (the editor's pick order: footings too).
ID_GROUPS = ("columns", "footings", "walls", "beams", "slabs")

ONLY_HELP = (
    "On a typical floor: edit only this storey, not the other storeys of its family (they then "
    "differ until storey.typical.sync)."
)
FAMILY_DIFFERS = (
    "The stories of this typical floor differ; copy the typical floor to them first "
    "(storey.typical.sync)."
)


def _plan(view: ProjectView) -> dict[str, Any]:
    plan = view.part(FLOOR_PLAN)
    for group in P.GROUPS:
        plan.setdefault(group, [])
    return plan


def _num(v: float) -> float | int:
    v = v + 0.0
    return int(v) if float(v).is_integer() else v


def normalize(degrees: float) -> float | int:
    """An angle within 0–360°, to 0.001°."""
    return _num(round(degrees % 360, 3))


# ── ids ──


def next_id(plan: dict[str, Any], group: str) -> str:
    used = {m.get("id") for g in ID_GROUPS for m in P.members(plan, g)}
    n = 1
    while f"{P.ID_PREFIX[group]}{n}" in used:
        n += 1
    return f"{P.ID_PREFIX[group]}{n}"


def plan_label(plan: dict[str, Any], member_id: str) -> str:
    """The label of ``member_id`` on the plan: its id without the storey it was copied to."""
    dash = member_id.rfind("-")
    if dash <= 0:
        return member_id
    suffix = member_id[dash + 1 :]
    stories = P.story_ids(plan)
    return member_id[:dash] if any(ID_CHARS.sub("", s) == suffix for s in stories) else member_id


def copy_id(plan: dict[str, Any], group: str, source_id: str, story: str) -> str:
    """The id of a copy of ``source_id`` on ``story``: "B5-L3", else (taken) the next free id."""
    candidate = f"{plan_label(plan, source_id)}-{ID_CHARS.sub('', story)}"
    used = any(m.get("id") == candidate for g in ID_GROUPS for m in P.members(plan, g))
    return next_id(plan, group) if used or len(candidate) > 64 else candidate


# ── geometry ──


def _keys(group: str) -> list[str]:
    return (
        ["at"] if group in ("columns", "footings") else [] if group == "slabs" else ["start", "end"]
    )


def points_of(plan: dict[str, Any], group: str, member: dict[str, Any]) -> list[Point] | None:
    """The resolved points of a member: its location, its ends or its slab corners."""
    raw = (
        list(member.get("boundary") or [])
        if group == "slabs"
        else [member.get(k) for k in _keys(group)]
    )
    points = [resolve(plan, p) for p in raw]
    return points if points and all(p is not None for p in points) else None  # type: ignore[return-value]


def transform(
    plan: dict[str, Any], group: str, member: dict[str, Any], fn: Callable[[Point], Point]
) -> dict[str, Any] | None:
    """The member with every point mapped by ``fn`` and re-anchored to the grid; None when a point
    is off the grid."""

    def move(value: Any) -> dict[str, Any] | None:
        at = resolve(plan, value)
        return anchor(plan, fn(at)) if at is not None else None

    out = copy.deepcopy(member)
    for k in _keys(group):
        moved = move(member.get(k))
        if moved is None:
            return None
        out[k] = moved
    if group == "slabs":
        corners = [move(c) for c in member.get("boundary") or []]
        if not corners or any(c is None for c in corners):
            return None
        out["boundary"] = corners
    return out


def level_key(group: str, member: dict[str, Any]) -> str:
    """Where a member is in height: its storey, or the storeys a column or wall rises between."""
    if group in P.RISING:
        return f"{member.get('base')}/{member.get('top')}"
    return str(member.get("story"))


def _near(p: Point, q: Point) -> bool:
    return math.hypot(p[0] - q[0], p[1] - q[1]) < SAME


def same_points(a: list[Point], b: list[Point], ordered: bool) -> bool:
    if len(a) != len(b):
        return False
    if ordered:
        return all(_near(p, b[i]) for i, p in enumerate(a)) or all(
            _near(p, b[len(b) - 1 - i]) for i, p in enumerate(a)
        )
    return all(any(_near(p, q) for q in b) for p in a)


def exists(
    plan: dict[str, Any], group: str, candidate: dict[str, Any], except_id: str | None = None
) -> bool:
    """Whether a member like ``candidate`` (same group, level and place) is in the plan already."""
    points = points_of(plan, group, candidate)
    if points is None:
        return False
    level = level_key(group, candidate)
    return any(
        m.get("id") != except_id
        and level_key(group, m) == level
        and same_points(points, points_of(plan, group, m) or [], group != "slabs")
        for m in P.members(plan, group)
    )


def add_copies(
    plan: dict[str, Any],
    items: list[Item],
    fn: Callable[[Point], Point],
    story: str | None = None,
    turn: Callable[[float], float] | None = None,
) -> tuple[list[str], int]:
    """Adds a copy of each member, mapped by ``fn`` and moved to ``story`` (when given), with a new
    id; copies landing on a member already there, or off the grid, are skipped and counted."""
    below = P.below(plan, story) if story else None
    placed: list[str] = []
    skipped = 0
    for group, member in items:
        twin = transform(plan, group, member, fn)
        if (
            twin is None
            or (story and group in P.RISING and below is None)
            or (story and group == "footings")
        ):
            skipped += 1
            continue
        if story:
            if group in P.RISING:
                twin["base"], twin["top"] = below, story
            else:
                twin["story"] = story
        if turn and group in ("columns", "footings"):
            twin["rotation"] = normalize(turn(float(twin.get("rotation") or 0)))
        if turn and group == "slabs":
            twin["boundary"] = list(reversed(twin["boundary"]))  # a mirror image runs the other way
        if exists(plan, group, twin):
            skipped += 1
            continue
        source = member.get("top") if group in P.RISING else member.get("story")
        if story and story != source and isinstance(member.get("id"), str):
            member_id = copy_id(plan, group, member["id"], story)
        else:
            member_id = next_id(plan, group)
        twin.pop("id", None)
        plan[group] = [*P.members(plan, group), {**twin, "id": member_id}]
        placed.append(member_id)
    return placed, skipped


def relocate(
    plan: dict[str, Any],
    items: list[Item],
    relocated: Callable[[dict[str, Any], str, dict[str, Any]], dict[str, Any] | None],
) -> tuple[dict[str, Any], list[str], int]:
    """Replaces each member by ``relocated(member)`` (same id) as one rigid group: collisions are
    checked with the whole group in its new place, so its members never block one another. A
    member whose new place is off the grid or taken by a member outside the group stays where it
    is; members that would then land on it stay too."""
    moved: dict[tuple[str, str], dict[str, Any]] = {}
    for group, m in items:
        nxt = relocated(plan, group, m)
        if nxt is not None:
            moved[(group, m["id"])] = nxt
    groups = {g for g, _ in items}

    def build() -> dict[str, Any]:
        out = copy.deepcopy(plan)
        for g in groups:
            out[g] = [moved.get((g, m.get("id")), m) for m in P.members(out, g)]
        return out

    trial = build()
    changed = True
    while changed:
        changed = False
        for group, m in items:
            nxt = moved.get((group, m["id"]))
            if nxt is not None and exists(trial, group, nxt, m["id"]):
                del moved[(group, m["id"])]  # stays in place
                changed = True
        if changed:
            trial = build()
    placed = [m["id"] for g, m in items if (g, m["id"]) in moved]
    return copy.deepcopy(trial), placed, len(items) - len(placed)


# ── typical floors ──


def signature(plan: dict[str, Any], story: str) -> list[str]:
    """The plan of ``story`` without ids and storey references, for comparing storeys."""
    return sorted(
        f"{g}|{P.place_key(g, m)}|{m.get('type')}|{float(m.get('rotation') or 0):g}"
        for g in P.PLAN_GROUPS
        for m in P.members(plan, g)
        if P.on_story(plan, g, m, story)
    )


def in_sync(plan: dict[str, Any], family: list[str]) -> bool:
    """Whether every storey of the family has the same plan."""
    if len(family) < 2:
        return True
    first = signature(plan, family[0])
    return all(signature(plan, s) == first for s in family)


def copy_story(
    plan: dict[str, Any],
    source: str,
    targets: list[str],
    renamed: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """The plan with the plan of each storey of ``targets`` replaced by a copy of ``source``'s. A
    copy keeps the id of the target's member at the same place (``renamed[group]``: a member's new
    place → its place before the edit, so a moved member's twins keep their ids too)."""
    out = copy.deepcopy(plan)
    for target in targets:
        if target == source:
            continue
        below = P.below(out, target)
        for group in P.PLAN_GROUPS:
            rising = group in P.RISING
            everything = P.members(out, group)
            sources = [m for m in everything if P.on_story(out, group, m, source)]
            reusable: dict[str, list[str]] = {}
            for old in everything:
                if P.on_story(out, group, old, target):
                    reusable.setdefault(P.place_key(group, old), []).append(old["id"])
            out[group] = [m for m in everything if not P.on_story(out, group, m, target)]
            if rising and below is None:
                continue  # nothing rises to the lowest storey
            for m in sources:
                where = P.place_key(group, m)
                before = (renamed or {}).get(group, {}).get(where, where)
                ids = reusable.get(where) or reusable.get(before) or []
                member_id = ids.pop(0) if ids else copy_id(out, group, m["id"], target)
                twin = {**copy.deepcopy(m), "id": member_id}
                if rising:
                    twin["base"], twin["top"] = below, target
                else:
                    twin["story"] = target
                out[group] = [*P.members(out, group), twin]
    return out


def _families(plan: dict[str, Any], stories: list[str], only: bool) -> dict[str, list[str]]:
    """The family each edited storey repeats on (none with ``only``); refused while a family's
    plans differ, or when two edited storeys are of one family."""
    out: dict[str, list[str]] = {}
    if only:
        return out
    seen: dict[str, str] = {}
    for story in stories:
        family = P.family(plan, story)
        if len(family) < 2:
            continue
        if not in_sync(plan, family):
            refuse(FAMILY_DIFFERS, "thisStoreyOnly", False)
        if family[0] in seen and seen[family[0]] != story:
            refuse(
                f"{seen[family[0]]} and {story} are storeys of one typical floor: edit the members "
                "of one of them (the others follow).",
                "ids",
                story,
            )
        seen[family[0]] = story
        out[story] = family
    return out


def _repeat(
    plan: dict[str, Any],
    families: dict[str, list[str]],
    renamed: dict[str, dict[str, str]] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """``plan`` with each edited storey copied to its family, and the ids that appeared."""
    before = {m.get("id") for g in P.GROUPS for m in P.members(plan, g)}
    for story, family in families.items():
        plan = copy_story(plan, story, family, renamed)
    after = [m["id"] for g in P.GROUPS for m in P.members(plan, g) if m.get("id") not in before]
    return plan, after


def items_of(plan: dict[str, Any], ids: list[str]) -> list[Item]:
    out: list[Item] = []
    for member_id in ids:
        group, m = P.find_member(plan, member_id)
        if group == "footings":
            refuse("Footings are placed and edited in 9 Substructure.", "ids", member_id)
        out.append((group, m))
    return out


def _stories_of(plan: dict[str, Any], items: list[Item]) -> list[str]:
    found = {P.story_of(plan, g, m) for g, m in items}
    return [s for s in P.story_ids(plan) if s in found]


def _renamed(before: dict[str, Any], after: dict[str, Any], ids: list[str]) -> dict:
    """A moved member's new place → its place before, per group."""
    out: dict[str, dict[str, str]] = {}
    for member_id in ids:
        group, old = P.find_member(before, member_id)
        _, new = P.find_member(after, member_id)
        out.setdefault(group, {})[P.place_key(group, new)] = P.place_key(group, old)
    return out


def _done(
    view: ProjectView,
    plan: dict[str, Any],
    message: str,
    placed: list[str],
    skipped: int,
    family: list[str],
    created: bool = True,
) -> ActionResult:
    view.put(FLOOR_PLAN, plan)
    also = f" (their typical floors too: {', '.join(family)})" if family else ""
    return ActionResult(
        message=message + also + ".",
        created=[*placed, *family] if created else family,
        data={"ids": placed, "placed": len(placed), "skipped": skipped, "family": family},
    )


# ── move, copy, mirror, rotate ──


class MembersMoveParams(Params):
    ids: list[str] = Field(min_length=1, description="Member ids (columns, beams, walls, slabs).")
    dx: float = Field(description="Move along X [mm].")
    dy: float = Field(description="Move along Y [mm].")
    thisStoreyOnly: bool = Field(default=False, description=ONLY_HELP)


@action(
    "members.move",
    summary="Move members by dx, dy [mm] as one rigid group: a member that would land on another "
    "member or off the grid stays where it is (member.move moves each regardless).",
    params=MembersMoveParams,
    parts=("floorPlan",),
    kind="edit",
    example={"ids": ["C1", "B1"], "dx": 5000, "dy": 0},
)
def members_move(view: ProjectView, p: MembersMoveParams) -> ActionResult:
    if not p.dx and not p.dy:
        refuse("Choose a different point to move to (dx and dy are both 0).", "dx", p.dx)
    plan = _plan(view)
    items = items_of(plan, p.ids)
    families = _families(plan, _stories_of(plan, items), p.thisStoreyOnly)
    out, placed, skipped = relocate(
        plan, items, lambda pl, g, m: transform(pl, g, m, lambda q: (q[0] + p.dx, q[1] + p.dy))
    )
    if not placed:
        refuse("Nothing moved: every member would land on another or off the grid.", "ids", p.ids)
    out, family = _repeat(out, families, _renamed(plan, out, placed))
    kept = f", kept {skipped} in place (would land on another member or off the grid)"
    return _done(
        view,
        out,
        f"Moved {len(placed)} by {p.dx:g}, {p.dy:g} mm{kept if skipped else ''}",
        placed,
        skipped,
        family,
        created=False,
    )


class MembersCopyParams(Params):
    ids: list[str] = Field(min_length=1, description="Member ids (columns, beams, walls, slabs).")
    dx: float = Field(default=0, description="Each copy this much further along X [mm].")
    dy: float = Field(default=0, description="Each copy this much further along Y [mm].")
    times: int = Field(default=1, description="How many copies (an array), 1 to 100.")
    story: str | None = Field(
        default=None,
        description="Paste the copies on this storey (columns and walls rise from the one below "
        "it); none: on the members' own storeys.",
    )
    thisStoreyOnly: bool = Field(default=False, description=ONLY_HELP)


@action(
    "members.copy",
    summary="Copy members by dx, dy [mm], times copies in a row (an array), on their storey or "
    "pasted on another; copies landing on a member already there or off the grid are skipped.",
    params=MembersCopyParams,
    parts=("floorPlan",),
    kind="edit",
    example={"ids": ["C1", "B1"], "dx": 5000, "dy": 0, "times": 2},
)
def members_copy(view: ProjectView, p: MembersCopyParams) -> ActionResult:
    plan = _plan(view)
    if p.story is not None:
        P.check_story(plan, p.story, "story")
    elif not p.dx and not p.dy:
        refuse("Give the copy a distance; a copy on top of the original is skipped.", "dx", p.dx)
    if not 1 <= p.times <= 100:
        refuse("Copy 1 to 100 times.", "times", p.times)
    items = items_of(plan, p.ids)
    stories = [p.story] if p.story else _stories_of(plan, items)
    families = _families(plan, stories, p.thisStoreyOnly)
    placed: list[str] = []
    skipped = 0
    for k in range(1, p.times + 1):
        done, missed = add_copies(
            plan, items, lambda q, k=k: (q[0] + k * p.dx, q[1] + k * p.dy), p.story
        )
        placed += done
        skipped += missed
    out, family = _repeat(plan, families)
    missed = f", skipped {skipped} (already there or off the grid)" if skipped else ""
    return _done(view, out, f"Copied {len(placed)}{missed}", placed, skipped, family)


class PlacedItem(Params):
    group: Literal["columns", "beams", "walls", "slabs", "footings"] = Field(
        description="The member's group in 05 Floor Plan."
    )
    member: dict[str, Any] = Field(
        description="The member record as in 05 Floor Plan (its id is replaced by a new one)."
    )


class MembersPlaceParams(Params):
    members: list[PlacedItem] = Field(
        min_length=1,
        description="The member records to place (a paste of members copied before; they need "
        "not be in the plan any more).",
    )
    story: str = Field(
        description="Place them on this storey (columns and walls rise from the one below it)."
    )
    dx: float = Field(default=0, description="Move them along X [mm].")
    dy: float = Field(default=0, description="Move them along Y [mm].")
    thisStoreyOnly: bool = Field(default=False, description=ONLY_HELP)


@action(
    "members.place",
    summary="Place copies of given member records (a paste) on a storey, moved by dx, dy [mm]; "
    "copies landing on a member already there or off the grid are skipped, footings too.",
    params=MembersPlaceParams,
    parts=("floorPlan",),
    kind="edit",
    example={
        "members": [
            {
                "group": "columns",
                "member": {
                    "id": "C1",
                    "type": "C400",
                    "at": {"x": "A", "y": "1"},
                    "base": "BASE",
                    "top": "L1",
                },
            }
        ],
        "story": "L2",
        "dx": 5000,
        "dy": 0,
    },
)
def members_place(view: ProjectView, p: MembersPlaceParams) -> ActionResult:
    plan = _plan(view)
    P.check_story(plan, p.story, "story")
    families = _families(plan, [p.story], p.thisStoreyOnly)
    items: list[Item] = [(i.group, copy.deepcopy(i.member)) for i in p.members]
    placed, skipped = add_copies(plan, items, lambda q: (q[0] + p.dx, q[1] + p.dy), p.story)
    out, family = _repeat(plan, families)
    missed = f", skipped {skipped} (already there, off the grid or footings)" if skipped else ""
    return _done(view, out, f"Placed {len(placed)}{missed}", placed, skipped, family)


class MembersMirrorParams(Params):
    ids: list[str] = Field(min_length=1, description="Member ids (columns, beams, walls, slabs).")
    axis: Literal["x", "y"] = Field(
        description='The mirror line: an "x" grid line (it runs along Y) or a "y" one.'
    )
    line: str | float = Field(description="The grid line's label, or its position [mm].")
    keep: bool = Field(
        default=True,
        description="Keep the originals and add the mirror images (as AutoCAD's MIRROR); false: "
        "the originals move to their images.",
    )
    thisStoreyOnly: bool = Field(default=False, description=ONLY_HELP)


@action(
    "members.mirror",
    summary="Mirror members about a grid line (or a position): images are copies beside the "
    "originals, or with keep false the originals move; a column's rotation is mirrored too.",
    params=MembersMirrorParams,
    parts=("floorPlan",),
    kind="edit",
    example={"ids": ["C1", "B1"], "axis": "x", "line": "B"},
)
def members_mirror(view: ProjectView, p: MembersMirrorParams) -> ActionResult:
    plan = _plan(view)
    if isinstance(p.line, str):
        lines = {g.get("label"): float(g.get("position", 0)) for g in P.grid_lines(plan, p.axis)}
        if p.line not in lines:
            refuse(f"There is no grid line {p.line}.", "line", p.line)
        at = lines[p.line]
    else:
        at = float(p.line)
    items = items_of(plan, p.ids)
    families = _families(plan, _stories_of(plan, items), p.thisStoreyOnly)

    def fn(q: Point) -> Point:
        return (2 * at - q[0], q[1]) if p.axis == "x" else (q[0], 2 * at - q[1])

    def turn(degrees: float) -> float:
        return 180 - degrees if p.axis == "x" else -degrees

    if p.keep:
        placed, skipped = add_copies(plan, items, fn, None, turn)
        out, family = _repeat(plan, families)
        missed = f", skipped {skipped} (already there)" if skipped else ""
        return _done(view, out, f"Mirrored {len(placed)}{missed}", placed, skipped, family)

    def image(pl: dict[str, Any], group: str, m: dict[str, Any]) -> dict[str, Any] | None:
        twin = transform(pl, group, m, fn)
        if twin is not None and group in ("columns", "footings"):
            twin["rotation"] = normalize(turn(float(twin.get("rotation") or 0)))
        if twin is not None and group == "slabs":
            twin["boundary"] = list(reversed(twin["boundary"]))
        return twin

    out, placed, skipped = relocate(plan, items, image)
    if not placed:
        refuse(
            "Nothing mirrored: every image would land on another member or off the grid.",
            "ids",
            p.ids,
        )
    out, family = _repeat(out, families, _renamed(plan, out, placed))
    missed = f", kept {skipped} in place (would land on another member)" if skipped else ""
    return _done(
        view, out, f"Mirrored {len(placed)}{missed}", placed, skipped, family, created=False
    )


class MembersRotateParams(Params):
    ids: list[str] = Field(min_length=1, description="Member ids; only columns rotate.")
    degrees: float = Field(description="Turn by this angle [°], or to it with absolute.")
    absolute: bool = Field(default=False, description="Set the rotation to degrees.")
    thisStoreyOnly: bool = Field(default=False, description=ONLY_HELP)


@action(
    "members.rotate",
    summary="Rotate the columns among members by degrees (or to degrees with absolute), kept "
    "within 0-360°; beams, walls and slabs follow their points and are skipped.",
    params=MembersRotateParams,
    parts=("floorPlan",),
    kind="edit",
    example={"ids": ["C1", "C2"], "degrees": 90},
)
def members_rotate(view: ProjectView, p: MembersRotateParams) -> ActionResult:
    if not math.isfinite(p.degrees):
        refuse("Enter an angle in degrees.", "degrees", p.degrees)
    plan = _plan(view)
    items = items_of(plan, p.ids)
    turning = [(g, m) for g, m in items if g == "columns"]
    if not turning:
        refuse(
            "Only columns rotate here; beams, walls and slabs follow their points, and footings "
            "turn in 9 Substructure.",
            "ids",
            p.ids,
        )
    families = _families(plan, _stories_of(plan, turning), p.thisStoreyOnly)
    for _, m in turning:
        m["rotation"] = normalize(
            p.degrees if p.absolute else float(m.get("rotation") or 0) + p.degrees
        )
    placed = [m["id"] for _, m in turning]
    skipped = len(items) - len(turning)
    out, family = _repeat(plan, families)
    rest = f"; {skipped} beams, walls or slabs do not rotate" if skipped else ""
    return _done(view, out, f"Rotated {len(placed)}{rest}", placed, skipped, family, created=False)


# ── fill ──


class MembersFillParams(Params):
    kind: Literal["columns", "beams", "walls", "slabs"] = Field(description="What to place.")
    type: str = Field(description="Object type id (04 Objects).")
    story: str = Field(description="The storey (a typical floor brings its whole family).")
    window: list[str | list[float]] | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description='Two opposite corners, grid points ("A-1") or [x, y] mm; none: the whole grid.',
    )
    direction: Literal["both", "x", "y"] = Field(
        default="both", description='Beams, walls: the grid segments along X ("x"), Y, or both.'
    )
    thisStoreyOnly: bool = Field(default=False, description=ONLY_HELP)


def _corner(plan: dict[str, Any], c: str | list[float]) -> Point:
    if isinstance(c, list):
        if len(c) != 2:
            refuse("A window corner is a grid point or [x, y] in millimetres.", "window", c)
        return (float(c[0]), float(c[1]))
    return P.where(plan, P.point(plan, c, "window"))


def inside_polygon(p: Point, points: list[Point]) -> bool:
    x, y = p
    inside = False
    j = len(points) - 1
    for i in range(len(points)):
        xi, yi = points[i]
        xj, yj = points[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def distance_to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = 0.0
    if dx or dy:
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


@action(
    "members.fill",
    summary="Fill a storey (or a window of it) with members of one type: columns at every grid "
    "intersection, beams or walls on every grid segment, slabs in every bay; places already "
    "taken are skipped and counted.",
    params=MembersFillParams,
    parts=("floorPlan",),
    kind="edit",
    example={"kind": "beams", "type": "B250x450", "story": "L1", "window": ["A-1", "B-2"]},
)
def members_fill(view: ProjectView, p: MembersFillParams) -> ActionResult:
    plan = _plan(view)
    group = p.kind
    P.check_type(view, p.type, group)
    P.check_story(plan, p.story, "story")
    families = _families(plan, [p.story], p.thisStoreyOnly)
    below = P.below(plan, p.story)
    if group in P.RISING and below is None:
        refuse(
            "Columns and walls rise to a story from the one below; choose a higher story.",
            "story",
            p.story,
        )
    rect = None
    if p.window:
        a, b = _corner(plan, p.window[0]), _corner(plan, p.window[1])
        rect = ((min(a[0], b[0]), min(a[1], b[1])), (max(a[0], b[0]), max(a[1], b[1])))

    def inside(q: Point) -> bool:
        return rect is None or (
            rect[0][0] <= q[0] <= rect[1][0] and rect[0][1] <= q[1] <= rect[1][1]
        )

    xs = [(g["label"], float(g.get("position", 0))) for g in P.grid_lines(plan, "x")]
    ys = [(g["label"], float(g.get("position", 0))) for g in P.grid_lines(plan, "y")]
    placed: list[str] = []
    skipped = candidates = 0

    def add(member: dict[str, Any]) -> None:
        member_id = next_id(plan, group)
        plan[group] = [*P.members(plan, group), {"id": member_id, **member}]
        placed.append(member_id)

    if group == "columns":
        elevation = {s["id"]: float(s.get("elevation", 0)) for s in P.stories(plan)}
        level = elevation[p.story]
        for x, px in xs:
            for y, py in ys:
                if not inside((px, py)):
                    continue
                candidates += 1
                taken = False
                for c in P.members(plan, "columns"):
                    at = resolve(plan, c.get("at"))
                    if (
                        at is not None
                        and math.hypot(at[0] - px, at[1] - py) < SAME
                        and elevation.get(c.get("base"), math.inf)
                        < level
                        <= elevation.get(c.get("top"), -math.inf)
                    ):
                        taken = True
                        break
                if taken:
                    skipped += 1
                else:
                    add(
                        {
                            "type": p.type,
                            "at": {"x": x, "y": y},
                            "base": below,
                            "top": p.story,
                            "rotation": 0,
                        }
                    )
    elif group == "slabs":
        for i in range(1, len(xs)):
            for j in range(1, len(ys)):
                (x0, px0), (x1, px1) = xs[i - 1], xs[i]
                (y0, py0), (y1, py1) = ys[j - 1], ys[j]
                if not inside((px0, py0)) or not inside((px1, py1)):
                    continue
                candidates += 1
                centre = ((px0 + px1) / 2, (py0 + py1) / 2)
                taken = any(
                    s.get("story") == p.story
                    and inside_polygon(centre, points_of(plan, "slabs", s) or [])
                    for s in P.members(plan, "slabs")
                )
                if taken:
                    skipped += 1
                else:
                    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
                    add(
                        {
                            "type": p.type,
                            "story": p.story,
                            "boundary": [{"x": cx, "y": cy} for cx, cy in corners],
                        }
                    )
    else:
        level = f"{below}/{p.story}" if group == "walls" else p.story
        segments: list[tuple[dict, dict, Point, Point]] = []
        if p.direction != "y":
            for y, py in ys:
                for i in range(1, len(xs)):
                    (xa, pa), (xb, pb) = xs[i - 1], xs[i]
                    segments.append(({"x": xa, "y": y}, {"x": xb, "y": y}, (pa, py), (pb, py)))
        if p.direction != "x":
            for x, px in xs:
                for j in range(1, len(ys)):
                    (ya, pa), (yb, pb) = ys[j - 1], ys[j]
                    segments.append(({"x": x, "y": ya}, {"x": x, "y": yb}, (px, pa), (px, pb)))
        for start, end, a, b in segments:
            if not inside(a) or not inside(b):
                continue
            candidates += 1
            covered = False
            for m in P.members(plan, group):
                if level_key(group, m) != level:
                    continue
                ends = points_of(plan, group, m)
                if (
                    ends is not None
                    and distance_to_segment(a, ends[0], ends[1]) < SAME
                    and distance_to_segment(b, ends[0], ends[1]) < SAME
                ):
                    covered = True
                    break
            if covered:
                skipped += 1
            elif group == "walls":
                add({"type": p.type, "base": below, "top": p.story, "start": start, "end": end})
            else:
                add({"type": p.type, "story": p.story, "start": start, "end": end})
    if not candidates:
        what = {
            "slabs": "No whole bay is inside the window.",
            "columns": "No grid intersection is inside the window.",
        }.get(group, "No grid segment is inside the window.")
        refuse(what, "window", p.window)
    out, family = _repeat(plan, families)
    missed = f", skipped {skipped} existing" if skipped else ""
    return _done(view, out, f"Placed {len(placed)} {group}{missed}", placed, skipped, family)


# ── typical floors ──


def _drop_loads(view: ProjectView, gone: set[str]) -> list[str]:
    """The member loads on members that are gone, deleted too."""
    loads = view.read(LOADS, None)
    if not gone or not isinstance(loads, dict) or not loads.get("loads"):
        return []
    kept = [x for x in loads["loads"] if x.get("member") not in gone]
    if len(kept) == len(loads["loads"]):
        return []
    view.put(LOADS, {**loads, "loads": kept})
    return [f"{len(loads['loads']) - len(kept)} member loads on them deleted too."]


def _ids(plan: dict[str, Any]) -> set[str]:
    return {m.get("id") for g in P.GROUPS for m in P.members(plan, g)}


class TypicalSyncParams(Params):
    story: str = Field(description="A storey of the typical floor (its master or a similar one).")


@action(
    "storey.typical.sync",
    summary="Copy a typical floor's plan (its master storey's) to the storeys that repeat it, so "
    "the family is alike again; each copy keeps the id of the member it replaces at that place.",
    params=TypicalSyncParams,
    parts=("floorPlan", "loads"),
    kind="edit",
    example={"story": "L2"},
)
def storey_typical_sync(view: ProjectView, p: TypicalSyncParams) -> ActionResult:
    plan = _plan(view)
    P.check_story(plan, p.story, "story")
    master = P.master_of(plan, p.story) or p.story
    family = P.family(plan, master)
    if len(family) < 2:
        refuse(f"{p.story} is not a typical floor (no storey repeats it).", "story", p.story)
    out = copy_story(plan, master, family)
    gone = _ids(plan) - _ids(out)
    view.put(FLOOR_PLAN, out)
    warnings = _drop_loads(view, gone)
    if gone:
        warnings.insert(
            0, f"Deleted (nothing at their place on {master}): {', '.join(sorted(gone))}"
        )
    created = sorted(_ids(out) - _ids(plan))
    return ActionResult(
        message=f"Copied the typical floor {master} to {', '.join(family[1:])}.",
        created=created,
        warnings=warnings,
    )


def set_similar(plan: dict[str, Any], master: str, similar: list[str]) -> dict[str, Any]:
    """The plan with ``similar`` repeating ``master`` (and only those, of the storeys that repeated
    it), the family made like the master; storeys that repeated a storey of ``similar`` join too."""
    out = copy.deepcopy(plan)
    chosen = {s for s in similar if s != master}
    stories = [s for s in out.get("stories") or [] if isinstance(s, dict)]
    before = {s.get("id"): s.get("similarTo") for s in stories}
    for s in stories:
        was = before.get(s.get("id"))
        if s.get("id") == master:
            s.pop("similarTo", None)
        elif s.get("id") in chosen or (isinstance(was, str) and was in chosen):
            s["similarTo"] = master
        elif was == master:
            s.pop("similarTo", None)
    return copy_story(out, master, P.family(out, master))


def typical_losses(plan: dict[str, Any], master: str, similar: list[str]) -> list[dict[str, Any]]:
    """What :func:`set_similar` takes from the storeys that join ``master``'s family: per storey,
    its members with nothing at their place on the master (removed) and those whose type or
    rotation differs there (retyped)."""
    after = set_similar(plan, master, similar)
    losses = []
    for story in [s for s in P.family(after, master) if s != master]:
        removed: list[str] = []
        retyped: list[str] = []
        for g in P.PLAN_GROUPS:
            on_master = {
                P.place_key(g, m): m for m in P.members(plan, g) if P.on_story(plan, g, m, master)
            }
            for m in P.members(plan, g):
                if not P.on_story(plan, g, m, story):
                    continue
                there = on_master.get(P.place_key(g, m))
                if there is None:
                    removed.append(str(m.get("id")))
                elif there.get("type") != m.get("type") or float(
                    there.get("rotation") or 0
                ) != float(m.get("rotation") or 0):
                    retyped.append(str(m.get("id")))
        if removed or retyped:
            losses.append({"story": story, "removed": removed, "retyped": retyped})
    return losses


class TypicalSetParams(Params):
    master: str = Field(description="The typical floor: the storey whose plan the others repeat.")
    similar: list[str] = Field(
        description="All the storeys that repeat it (others that did stop); [] ends the typical "
        "floor."
    )
    replace: bool = Field(
        default=False,
        description="Confirm that the joining storeys lose their own members that differ from "
        "the master's (refused with the list otherwise).",
    )


@action(
    "storey.typical.set",
    summary="Define a typical floor: exactly these storeys repeat the master (similarTo) and their "
    "plans become copies of its plan; storeys that would lose members need replace: true.",
    params=TypicalSetParams,
    parts=("floorPlan", "loads"),
    kind="edit",
    example={"master": "L2", "similar": ["L3", "L4"], "replace": True},
)
def storey_typical_set(view: ProjectView, p: TypicalSetParams) -> ActionResult:
    plan = _plan(view)
    P.check_story(plan, p.master, "master")
    for s in p.similar:
        P.check_story(plan, s, "similar")
        if P.below(plan, s) is None:
            refuse(f"{s} is the lowest level: it has no plan of its own.", "similar", s)
    losses = typical_losses(plan, p.master, p.similar)
    said = [
        f"{loss['story']}: "
        + "; ".join(
            ([f"deletes {', '.join(loss['removed'])}"] if loss["removed"] else [])
            + (
                [f"replaces {', '.join(loss['retyped'])} by the master's type or rotation"]
                if loss["retyped"]
                else []
            )
        )
        for loss in losses
    ]
    if losses and not p.replace:
        refuse(
            f"The storeys joining {p.master} lose members of their own ({' | '.join(said)}): give "
            "replace: true to replace their plans.",
            "replace",
            False,
        )
    out = set_similar(plan, p.master, p.similar)
    gone = _ids(plan) - _ids(out)
    view.put(FLOOR_PLAN, out)
    warnings = said + _drop_loads(view, gone)
    family = [s for s in P.family(out, p.master) if s != p.master]
    message = (
        f"{p.master} is not a typical floor now."
        if not family
        else f"{', '.join(family)} repeat {p.master} now; edits on any of them apply to all."
    )
    return ActionResult(
        message=message,
        created=sorted(_ids(out) - _ids(plan)),
        warnings=warnings,
        data={"family": family, "losses": losses},
    )


# ── copy the selection to other storeys ──


def copy_to_storeys(
    plan: dict[str, Any], items: list[Item], source: str, targets: list[str]
) -> tuple[list[str], int, list[str]]:
    """Copies ``items`` of ``source``'s plan to the same places on each storey of ``targets``' and
    their typical floors' families (not ``source``'s own): placed ids, skipped, storeys."""
    own = set(P.family(plan, source))
    stories = {s for t in targets for s in P.family(plan, t) if s not in own}
    if not stories:
        refuse("Choose other stories than this one and its typical floor.", "to", targets)
    placed: list[str] = []
    skipped = 0
    ordered = [s for s in P.story_ids(plan) if s in stories]
    for story in ordered:
        done, missed = add_copies(plan, items, lambda q: q, story)
        placed += done
        skipped += missed
    return placed, skipped, ordered
