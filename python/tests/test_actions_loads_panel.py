"""Issue #280: the member load actions store loads as the floor plan's Loads panel does
(floorPlanLoads.ts), so the panel can run them: a load on a typical floor is stored on the
master storey's member at the same place, a point load's distance is measured from the start of
the beam it is stored on, a wall's height is worked out as the panel works it out, and load.set
changes a wall's height, auto height and openings as the panel does."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saengine.actions import run_actions
from saengine.actions.paths import FLOOR_PLAN as PLAN
from saengine.actions.paths import LOADS


def _ok(root: Path, *steps: tuple[str, dict]):
    result = run_actions(root, [{"action": a, "params": p} for a, p in steps], write=True)
    assert result.ok, [f"{r.action}: {r.message}" for r in result.results]
    return result


def _refused(root: Path, action: str, params: dict) -> str:
    result = run_actions(root, [{"action": action, "params": params}])
    assert not result.ok
    return result.results[-1].message


def _json(root: Path, path: Path) -> dict:
    return json.loads((root / path).read_text(encoding="utf-8"))


def _load(root: Path, load_id: str) -> dict:
    return next(x for x in _json(root, LOADS)["loads"] if x["id"] == load_id)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Two bays (A-B-C at 0, 5000, 10000; 1-2 at 0, 4000), storeys L1-L3 of 3000 mm, L3 a typical
    floor of L2, beams B300x500 everywhere."""
    root = tmp_path / "P"
    _ok(
        root,
        ("project.create", {"name": "P"}),
        ("grid.set", {"x": [5000, 5000], "y": [4000]}),
        ("storeys.set", {"count": 3, "height": 3000, "typical": True}),
        ("type.column.add", {"id": "C400", "width": 400, "depth": 400}),
        ("type.beam.add", {"id": "B300", "width": 300, "depth": 500}),
        ("columns.place", {"type": "C400"}),
        ("beams.place", {"type": "B300"}),
    )
    return root


def _beam(root: Path, story: str, start: str, end: str) -> dict:
    plan = _json(root, PLAN)

    def label(p: dict) -> str:
        return f"{p['x']}-{p['y']}"

    return next(
        b
        for b in plan["beams"]
        if b["story"] == story and {label(b["start"]), label(b["end"])} == {start, end}
    )


def _stories(root: Path) -> list[dict]:
    return _json(root, PLAN)["stories"]


def test_a_load_on_a_typical_floor_is_stored_on_the_master(project: Path):
    stories = _stories(project)
    master, typical = stories[2], stories[3]
    assert typical.get("similarTo") == master["id"]
    upper = _beam(project, typical["id"], "A-1", "B-1")
    lower = _beam(project, master["id"], "A-1", "B-1")
    created = _ok(project, ("load.line.add", {"beams": [upper["id"]], "value": 5})).results[0]
    load = _load(project, created.created[0])
    assert (load["story"], load["member"]) == (master["id"], lower["id"])
    assert "thisStoryOnly" not in load and "note" not in load  # as the panel writes it
    # This storey only: stored as entered.
    created = _ok(
        project,
        ("load.line.add", {"beams": [upper["id"]], "value": 5, "thisStoryOnly": True}),
    ).results[0]
    load = _load(project, created.created[0])
    assert (load["story"], load["member"], load["thisStoryOnly"]) == (
        typical["id"],
        upper["id"],
        True,
    )


def test_a_point_load_distance_follows_the_master_beam_direction(project: Path):
    stories = _stories(project)
    master, typical = stories[2], stories[3]
    lower = _beam(project, master["id"], "A-1", "B-1")
    plan = _json(project, PLAN)
    for beam in plan["beams"]:  # the master's beam runs B-1 -> A-1
        if beam["id"] == lower["id"]:
            beam["start"], beam["end"] = beam["end"], beam["start"]
    (project / PLAN).write_text(json.dumps(plan, indent="\t"), encoding="utf-8")
    upper = _beam(project, typical["id"], "A-1", "B-1")
    assert upper["start"]["x"] == "A"
    created = _ok(
        project,
        ("load.point.add", {"member": upper["id"], "value": 20, "distance": 1000.4}),
    ).results[0]
    load = _load(project, created.created[0])
    assert (load["member"], load["distance"]) == (lower["id"], 4000)  # 5000 - 1000, rounded


def test_wall_heights_as_the_panel_works_them_out(project: Path):
    stories = _stories(project)
    first = _beam(project, stories[1]["id"], "A-1", "B-1")
    top = _beam(project, stories[2]["id"], "A-1", "B-1")  # master of the top storey L3
    created = _ok(
        project,
        ("load.wall.add", {"beams": [first["id"], top["id"]], "openings": 20, "case": "SD"}),
    ).results[0]
    on_first, on_top = (_load(project, i) for i in created.created)
    # Storey height 3000 less the 500 mm beam above.
    assert on_first["wall"] == {
        "type": on_first["wall"]["type"],
        "height": 2500,
        "auto": True,
        "openings": 20,
    }
    assert on_top["wall"]["height"] == 2500  # L2 has L3 above it
    fixed = _ok(project, ("load.wall.add", {"beams": [first["id"]], "height": 2700})).results[0]
    assert _load(project, fixed.created[0])["wall"] == {
        "type": on_first["wall"]["type"],
        "height": 2700,
    }


def test_load_set_changes_a_wall_as_the_panel_does(project: Path):
    first = _beam(project, _stories(project)[1]["id"], "A-1", "B-1")
    created = _ok(project, ("load.wall.add", {"beams": [first["id"]], "openings": 10})).results[0]
    load_id = created.created[0]
    _ok(project, ("load.set", {"ids": [load_id], "height": 2800}))
    wall = _load(project, load_id)["wall"]
    assert wall["height"] == 2800 and "auto" not in wall and wall["openings"] == 10
    _ok(project, ("load.set", {"ids": [load_id], "auto": True, "openings": 25}))
    wall = _load(project, load_id)["wall"]
    assert wall["auto"] is True and wall["openings"] == 25
    line = _ok(project, ("load.line.add", {"beams": [first["id"]], "value": 3})).results[0]
    assert "not a wall load" in _refused(
        project, "load.set", {"ids": [line.created[0]], "height": 2500}
    )
