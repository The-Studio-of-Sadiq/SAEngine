"""Issue #280: the floor plan's CAD edits as actions (member.move, slab.polygon, slab.split), by
the editor's geometry (``floorPlanEdits.ts``), on a 2 × 1 bay grid: X lines A, B, C at 0, 5000,
10000 mm; Y lines 1, 2 at 0, 4000 mm."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saengine.actions import run_actions
from saengine.actions.catalogue.plan_edits import anchor, clip_to_side, polygon_area
from saengine.actions.paths import FLOOR_PLAN as PLAN


def _ok(root: Path, *steps: tuple[str, dict]):
    result = run_actions(root, [{"action": a, "params": p} for a, p in steps], write=True)
    assert result.ok, [f"{r.action}: {r.message}" for r in result.results]
    return result


def _refused(root: Path, action: str, params: dict) -> str:
    result = run_actions(root, [{"action": action, "params": params}])
    assert not result.ok
    return result.results[-1].message


def _plan(root: Path) -> dict:
    return json.loads((root / PLAN).read_text(encoding="utf-8"))


def _member(root: Path, member_id: str) -> dict:
    plan = _plan(root)
    return next(
        m for g in ("columns", "beams", "walls", "slabs") for m in plan[g] if m["id"] == member_id
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "P"
    _ok(
        root,
        ("project.create", {"name": "P"}),
        ("grid.set", {"x": [5000, 5000], "y": [4000]}),
        ("storeys.set", {"count": 1, "height": 3000}),
        ("type.column.add", {"id": "C400", "width": 400, "depth": 400}),
        ("type.beam.add", {"id": "B300", "width": 300, "depth": 500}),
        ("type.slab.add", {"id": "S150", "thickness": 150}),
    )
    return root


def _story(root: Path) -> str:
    return _plan(root)["stories"][-1]["id"]


def test_anchor_takes_the_nearest_intersection_and_whole_millimetres(project: Path):
    plan = _plan(project)
    assert anchor(plan, (0, 0)) == {"x": "A", "y": "1"}
    assert anchor(plan, (5300.4, 3800.6)) == {"x": "B", "y": "2", "dx": 300, "dy": -199}
    assert anchor(plan, (2400.0004, 0), exact=True) == {"x": "A", "y": "1", "dx": 2400}
    # Halfway between two lines: the later intersection, as the editor's snap picks it.
    assert anchor(plan, (2500, 0)) == {"x": "B", "y": "1", "dx": -2500}
    assert anchor(plan, (2600.1234, 0), exact=True) == {"x": "B", "y": "1", "dx": -2399.877}


def test_move_keeps_the_id_and_reanchors_each_point(project: Path):
    story = _story(project)
    _ok(project, ("columns.place", {"type": "C400", "points": ["A-1"], "storeys": [story]}))
    _ok(project, ("beams.place", {"type": "B300", "between": [["A-1", "B-1"]], "storeys": [story]}))
    column = _member(project, "C1")
    _ok(project, ("member.move", {"ids": ["C1"], "dx": 4800, "dy": 100}))
    moved = _member(project, "C1")
    # A column moved onto the next bay's intersection belongs to its lines (B-1, offset -200, 100).
    assert moved["at"] == {"x": "B", "y": "1", "dx": -200, "dy": 100}
    assert {k: v for k, v in moved.items() if k != "at"} == {
        k: v for k, v in column.items() if k != "at"
    }
    _ok(project, ("member.move", {"ids": ["B1"], "dx": 0, "dy": 4000}))
    beam = _member(project, "B1")
    assert (beam["start"], beam["end"]) == ({"x": "A", "y": "2"}, {"x": "B", "y": "2"})
    assert "different point" in _refused(project, "member.move", {"ids": ["B1"], "dx": 0, "dy": 0})


def test_polygon_slab_and_its_area_rule(project: Path):
    story = _story(project)
    _ok(
        project,
        (
            "slab.polygon",
            {"type": "S150", "story": story, "points": [[0, 0], [5000, 0], [5000, 4000], [0, 0]]},
        ),
    )
    slab = _member(project, "S1")
    # The repeated closing corner is dropped; three corners stored on their intersections.
    assert slab["boundary"] == [{"x": "A", "y": "1"}, {"x": "B", "y": "1"}, {"x": "B", "y": "2"}]
    assert slab["story"] == story
    too_small = {"type": "S150", "story": story, "points": [[0, 0], [50, 0], [50, 50]]}
    assert "three corners" in _refused(project, "slab.polygon", too_small)


def test_split_keeps_the_slab_on_one_side_and_adds_its_twin(project: Path):
    story = _story(project)
    _ok(
        project,
        ("slabs.place", {"type": "S150", "panels": ["A-1"], "storeys": [story]}),
        ("beams.place", {"type": "B300", "between": [["A-1", "A-2"]], "storeys": [story]}),
    )
    # A secondary beam across the bay at x = 2000, from (2000, 0) to (2000, 4000).
    _ok(project, ("member.move", {"ids": ["B1"], "dx": 2000, "dy": 0}))
    beam = _member(project, "B1")
    assert beam["start"] == {"x": "A", "y": "1", "dx": 2000}
    whole = _member(project, "S1")
    _ok(project, ("slab.split", {"slab": "S1", "along": "B1"}))
    one, other = _member(project, "S1"), _member(project, "S2")
    assert other["type"] == whole["type"] == one["type"] and other["story"] == story
    from saengine.library.grid_geometry import GridGeometry

    geometry = GridGeometry(_plan(project)["grids"])
    areas = sorted(
        abs(polygon_area([geometry.point(c) for c in s["boundary"]])) for s in (one, other)
    )
    assert areas == pytest.approx([2000 * 4000, 3000 * 4000])
    assert "does not run across" in _refused(project, "slab.split", {"slab": "S1", "along": "B1"})


def test_clip_to_side_halves_a_square():
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    left = clip_to_side(square, (5.0, -1.0), (5.0, 11.0), 1)
    right = clip_to_side(square, (5.0, -1.0), (5.0, 11.0), -1)
    assert abs(polygon_area(left)) == pytest.approx(50) == abs(polygon_area(right))
