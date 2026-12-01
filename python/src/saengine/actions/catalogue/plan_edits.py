"""Floor plan CAD edits as actions (issue #280): a member moved, a slab drawn as a polygon, a slab
split along a beam or wall. The geometry is the floor plan editor's (``floorPlanEdits.ts``,
``moveMember``, ``placePolygonSlab``, ``splitSlab``), so the plan's own edits, the terminal and the
assistant are one code path. A point is stored against its nearest grid intersection plus an
offset in whole millimetres (0.001 mm for a point that must stay on another member); an edit on a
typical floor is made on its whole family (``similarTo``) unless ``thisStoreyOnly``."""

from __future__ import annotations

import math
from typing import Any

from pydantic import Field

from saengine.actions.catalogue import _plan as P
from saengine.actions.catalogue._util import Params
from saengine.actions.errors import refuse
from saengine.actions.paths import FLOOR_PLAN
from saengine.actions.registry import action
from saengine.actions.result import ActionResult
from saengine.actions.view import ProjectView

Point = tuple[float, float]

#: A slab's least area [mm²] (the editor's 1e4: 100 mm × 100 mm).
LEAST_AREA = 1e4


def _plan(view: ProjectView) -> dict[str, Any]:
    plan = view.part(FLOOR_PLAN)
    for group in P.GROUPS:
        plan.setdefault(group, [])
    return plan


def _geometry(plan: dict[str, Any]) -> Any:
    from saengine.library.grid_geometry import GridGeometry

    return GridGeometry(plan.get("grids") or {})


def anchor(plan: dict[str, Any], p: Point, exact: bool = False) -> dict[str, Any] | None:
    """``p`` as the floor plan stores it: its nearest grid intersection and an offset in whole
    millimetres (0.001 mm when ``exact``), no offset on the intersection itself."""
    best: tuple[float, str, str, Point] | None = None
    for first, second, at in _geometry(plan).intersections():
        d = math.hypot(p[0] - at[0], p[1] - at[1])
        if best is None or d <= best[0]:  # a tie goes to the later one, as in the editor
            best = (d, first, second, at)
    if best is None:
        return None
    _, x, y, at = best

    def rounded(v: float) -> float:
        r = round(v * 1000) / 1000 if exact else round(v)
        return r + 0.0  # no -0.0

    out: dict[str, Any] = {"x": x, "y": y}
    dx, dy = rounded(p[0] - at[0]), rounded(p[1] - at[1])
    if dx:
        out["dx"] = int(dx) if float(dx).is_integer() else dx
    if dy:
        out["dy"] = int(dy) if float(dy).is_integer() else dy
    return out


def resolve(plan: dict[str, Any], value: Any) -> Point | None:
    """Where a grid point of the floor plan is [mm], or None."""
    if not isinstance(value, dict):
        return None
    try:
        return _geometry(plan).point(value)
    except (ValueError, KeyError):
        return None


def polygon_area(points: list[Point]) -> float:
    """The signed area [mm²] of a polygon (shoelace)."""
    n = len(points)
    return 0.5 * sum(
        points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1]
        for i in range(n)
    )


def clip_to_side(points: list[Point], a: Point, b: Point, side: int) -> list[Point]:
    """The part of polygon ``points`` on the left of the line ``a``→``b`` (``side`` 1) or on its
    right (-1)."""

    def s(p: Point) -> float:
        return side * ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]))

    out: list[Point] = []
    for i, p in enumerate(points):
        q = points[(i + 1) % len(points)]
        sp, sq = s(p), s(q)
        if sp >= 0:
            out.append(p)
        if (sp > 0 and sq < 0) or (sp < 0 and sq > 0):
            t = sp / (sp - sq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _targets(plan: dict[str, Any], group: str, m: dict[str, Any], only: bool) -> list[dict]:
    """``m`` and, on a typical floor, its twins on the family's other storeys."""
    return [m] if only else [m, *P.twins(plan, group, m)]


# ── move ──


class MemberMoveParams(Params):
    ids: list[str] = Field(min_length=1, description="Member ids (columns, beams, walls, slabs).")
    dx: float = Field(description="Move along X [mm].")
    dy: float = Field(description="Move along Y [mm].")
    thisStoreyOnly: bool = Field(
        default=False,
        description="On a typical floor: move only these, not their twins on the family's "
        "other storeys.",
    )


@action(
    "member.move",
    summary="Move members by dx, dy [mm]; each point is stored against the grid intersection "
    "nearest to where it lands (a member moved onto another bay belongs to that bay's lines).",
    params=MemberMoveParams,
    parts=("floorPlan",),
    kind="edit",
    example={"ids": ["C1"], "dx": 500, "dy": 0},
)
def member_move(view: ProjectView, p: MemberMoveParams) -> ActionResult:
    if not p.dx and not p.dy:
        refuse("Choose a different point to move to (dx and dy are both 0).", "dx", p.dx)
    plan = _plan(view)
    targets: list[tuple[str, dict[str, Any]]] = []
    for member_id in p.ids:
        group, m = P.find_member(plan, member_id)
        if group == "footings":
            refuse("Footings are placed and edited in 9 Substructure.", "ids", member_id)
        targets += [(group, t) for t in _targets(plan, group, m, p.thisStoreyOnly)]
    moved: list[str] = []
    seen: set[int] = set()
    for group, m in targets:
        if id(m) in seen:
            continue
        seen.add(id(m))
        keys = ["at"] if group == "columns" else [] if group == "slabs" else ["start", "end"]
        for k in keys:
            m[k] = _moved(plan, m, m.get(k), p)
        if group == "slabs":
            m["boundary"] = [_moved(plan, m, c, p) for c in m.get("boundary") or []]
        moved.append(m["id"])
    view.put(FLOOR_PLAN, plan)
    extra = [i for i in moved if i not in p.ids]
    also = f" (and their twins on the typical floors: {', '.join(extra)})" if extra else ""
    return ActionResult(
        message=f"Moved {', '.join(p.ids)} by {p.dx:g}, {p.dy:g} mm{also}.", data={"moved": moved}
    )


def _moved(plan: dict[str, Any], m: dict[str, Any], value: Any, p: MemberMoveParams) -> dict:
    at = resolve(plan, value)
    landed = anchor(plan, (at[0] + p.dx, at[1] + p.dy)) if at else None
    if landed is None:
        refuse(f"{m.get('id')} refers to a grid line that does not exist.", "ids", m.get("id"))
    return landed


# ── slabs: polygon, split ──


class SlabPolygonParams(Params):
    type: str = Field(description="Slab object type id (04 Objects).")
    story: str = Field(description="The storey (a typical floor brings its whole family).")
    points: list[list[float]] = Field(
        min_length=3, description="Corners [[x, y], ...] in plan millimetres, in order around it."
    )
    areaLoad: str | None = Field(default=None, description="Area load id.")


@action(
    "slab.polygon",
    summary="Draw a slab bounded by corners in plan millimetres (any shape); each corner is "
    "stored against its nearest grid intersection.",
    params=SlabPolygonParams,
    parts=("floorPlan",),
    kind="edit",
    example={"type": "S150", "story": "L1", "points": [[0, 0], [6000, 0], [6000, 5000]]},
)
def slab_polygon(view: ProjectView, p: SlabPolygonParams) -> ActionResult:
    plan = _plan(view)
    P.check_type(view, p.type, "slabs")
    stories = P.resolve_storeys(plan, [p.story], "story")
    corners: list[Point] = []
    for q in p.points:
        if len(q) != 2:
            refuse("Each corner is [x, y] in millimetres.", "points", q)
        pt = (float(q[0]), float(q[1]))
        if not corners or math.hypot(pt[0] - corners[-1][0], pt[1] - corners[-1][1]) >= 1:
            corners.append(pt)
    if len(corners) >= 2 and math.dist(corners[0], corners[-1]) < 1:
        corners.pop()
    if len(corners) < 3 or abs(polygon_area(corners)) < LEAST_AREA:
        refuse("A slab needs at least three corners around an area.", "points", p.points)
    boundary = [anchor(plan, c) for c in corners]
    if any(b is None for b in boundary):
        refuse("The floor plan needs grid lines on both axes first (grid.set).", "points", None)
    created, taken = [], set()
    for story in stories:
        member: dict[str, Any] = {"type": p.type, "boundary": [dict(b) for b in boundary]}
        if p.areaLoad:
            member["areaLoad"] = p.areaLoad
        member_id = P.next_id(plan, "slabs", taken)
        taken.add(member_id)
        plan["slabs"].append({"id": member_id, "story": story, **member})
        created.append(member_id)
    view.put(FLOOR_PLAN, plan)
    return ActionResult(
        message=f"Slab {', '.join(created)} drawn on {', '.join(stories)}.", created=created
    )


class SlabSplitParams(Params):
    slab: str = Field(description="The slab to split.")
    along: str = Field(description="A beam or wall running across it.")
    thisStoreyOnly: bool = Field(
        default=False, description="On a typical floor: split only this slab, not its twins."
    )


@action(
    "slab.split",
    summary="Split a slab in two along a beam or wall across it: the slab keeps its id, type and "
    "properties on one side, a new slab like it takes the other; both meet on the member.",
    params=SlabSplitParams,
    parts=("floorPlan",),
    kind="edit",
    example={"slab": "S1", "along": "B7"},
)
def slab_split(view: ProjectView, p: SlabSplitParams) -> ActionResult:
    plan = _plan(view)
    group, slab = P.find_member(plan, p.slab)
    if group != "slabs":
        refuse(f"{p.slab} is not a slab.", "slab", p.slab)
    line_group, line = P.find_member(plan, p.along)
    if line_group not in ("beams", "walls"):
        refuse(f"{p.along} is not a beam or wall.", "along", p.along)
    a, b = resolve(plan, line.get("start")), resolve(plan, line.get("end"))
    if a is None or b is None:
        refuse(f"{p.along} refers to a grid line that does not exist.", "along", p.along)
    created, taken = [], set()
    for target in _targets(plan, "slabs", slab, p.thisStoreyOnly):
        corners = [resolve(plan, c) for c in target.get("boundary") or []]
        if len(corners) < 3 or any(c is None for c in corners):
            refuse(f"{target['id']} refers to a grid line that does not exist.", "slab", p.slab)
        halves = [clip_to_side(corners, a, b, side) for side in (1, -1)]
        if any(len(h) < 3 or abs(polygon_area(h)) < LEAST_AREA for h in halves):
            refuse(f"{p.along} does not run across {target['id']}.", "along", p.along)
        other = {k: v for k, v in target.items() if k != "id"}
        target["boundary"] = [anchor(plan, c, exact=True) for c in halves[0]]
        other["boundary"] = [anchor(plan, c, exact=True) for c in halves[1]]
        new_id = P.next_id(plan, "slabs", taken)
        taken.add(new_id)
        plan["slabs"].append({"id": new_id, **other})
        created.append(new_id)
    view.put(FLOOR_PLAN, plan)
    return ActionResult(
        message=f"Split {p.slab} along {p.along}: the other side is {', '.join(created)}.",
        created=created,
    )
