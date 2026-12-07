"""Issue #280: the floor plan's bulk edits and typical floors as actions (members.move/copy/mirror/
rotate/fill, members.copy_to_storeys with ids, storey.typical.sync/set), by the editor's rules
(``floorPlanBulk.ts``, ``floorPlanTypical.ts``), on a 2 × 1 bay grid: X lines A, B, C at 0, 5000,
10000 mm; Y lines 1, 2 at 0, 4000 mm; storeys BASE, L1, L2, L3."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saengine.actions import run_actions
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


def _on(root: Path, group: str, story: str) -> list[dict]:
    key = "top" if group in ("columns", "walls") else "story"
    return [m for m in _plan(root)[group] if m.get(key) == story]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "P"
    _ok(
        root,
        ("project.create", {"name": "P"}),
        ("grid.set", {"x": [5000, 5000], "y": [4000]}),
        ("storeys.set", {"count": 3, "height": 3000}),
        ("type.column.add", {"id": "C400", "width": 400, "depth": 400}),
        ("type.beam.add", {"id": "B300", "width": 300, "depth": 500}),
        ("type.slab.add", {"id": "S150", "thickness": 150}),
    )
    assert [s["id"] for s in _plan(root)["stories"]] == ["BASE", "L1", "L2", "L3"]
    return root


def test_copy_twice_makes_an_array_and_skips_duplicates(project: Path):
    _ok(project, ("columns.place", {"type": "C400", "points": ["A-1"], "storeys": ["L1"]}))
    result = _ok(project, ("members.copy", {"ids": ["C1"], "dx": 5000, "dy": 0, "times": 2}))
    assert result.results[0].created == ["C2", "C3"]
    assert _member(project, "C2")["at"] == {"x": "B", "y": "1"}
    assert _member(project, "C3")["at"] == {"x": "C", "y": "1"}
    assert _member(project, "C3")["base"] == "BASE" and _member(project, "C3")["top"] == "L1"
    # Again from C1: both places are taken now, so nothing is placed.
    again = _ok(project, ("members.copy", {"ids": ["C1"], "dx": 5000, "dy": 0, "times": 2}))
    assert again.results[0].created == [] and again.results[0].data["skipped"] == 2
    assert "distance" in _refused(project, "members.copy", {"ids": ["C1"], "dx": 0, "dy": 0})
    assert "1 to 100" in _refused(
        project, "members.copy", {"ids": ["C1"], "dx": 1, "dy": 0, "times": 0}
    )


def test_paste_on_another_storey_keeps_the_plan_label(project: Path):
    _ok(project, ("beams.place", {"type": "B300", "between": [["A-1", "B-1"]], "storeys": ["L1"]}))
    result = _ok(project, ("members.copy", {"ids": ["B1"], "dx": 0, "dy": 4000, "story": "L2"}))
    assert result.results[0].created == ["B1-L2"]
    beam = _member(project, "B1-L2")
    assert (beam["start"], beam["end"], beam["story"]) == (
        {"x": "A", "y": "2"},
        {"x": "B", "y": "2"},
        "L2",
    )


def test_move_is_rigid_and_keeps_blocked_members(project: Path):
    _ok(project, ("columns.place", {"type": "C400", "points": ["A-1", "B-1"], "storeys": ["L1"]}))
    # Both move one bay to the right: C1 lands where C2 was, which moves away too.
    _ok(project, ("members.move", {"ids": ["C1", "C2"], "dx": 5000, "dy": 0}))
    assert _member(project, "C1")["at"] == {"x": "B", "y": "1"}
    assert _member(project, "C2")["at"] == {"x": "C", "y": "1"}
    # C1 alone onto C2: it would land on another member, so nothing moves.
    message = _refused(project, "members.move", {"ids": ["C1"], "dx": 5000, "dy": 0})
    assert "Nothing moved" in message


def test_mirror_about_a_grid_line(project: Path):
    _ok(
        project,
        ("columns.place", {"type": "C400", "points": ["A-1"], "storeys": ["L1"], "rotation": 30}),
        ("beams.place", {"type": "B300", "between": [["A-1", "A-2"]], "storeys": ["L1"]}),
    )
    # Keep: images about line B (x = 5000) are new members at C.
    result = _ok(project, ("members.mirror", {"ids": ["C1", "B1"], "axis": "x", "line": "B"}))
    column_id, beam_id = result.results[0].created
    image = _member(project, column_id)
    assert image["at"] == {"x": "C", "y": "1"} and image["rotation"] == 150
    beam = _member(project, beam_id)
    assert {beam["start"]["x"], beam["end"]["x"]} == {"C"}
    # Move (keep false) about y = 2000 mm: C1 goes from y 0 to 4000, same id.
    _ok(project, ("members.mirror", {"ids": ["C1"], "axis": "y", "line": 2000, "keep": False}))
    moved = _member(project, "C1")
    assert moved["at"] == {"x": "A", "y": "2"} and moved["rotation"] == 330
    assert "no grid line" in _refused(
        project, "members.mirror", {"ids": ["C1"], "axis": "x", "line": "Q"}
    )


def test_rotate_turns_columns_only(project: Path):
    _ok(
        project,
        ("columns.place", {"type": "C400", "points": ["A-1"], "storeys": ["L1"], "rotation": 300}),
        ("beams.place", {"type": "B300", "between": [["A-1", "B-1"]], "storeys": ["L1"]}),
    )
    result = _ok(project, ("members.rotate", {"ids": ["C1", "B1"], "degrees": 90}))
    assert _member(project, "C1")["rotation"] == 30 and result.results[0].data["skipped"] == 1
    _ok(project, ("members.rotate", {"ids": ["C1"], "degrees": -45, "absolute": True}))
    assert _member(project, "C1")["rotation"] == 315
    assert "Only columns rotate" in _refused(
        project, "members.rotate", {"ids": ["B1"], "degrees": 90}
    )


def test_fill_a_window(project: Path):
    fill = {"kind": "columns", "type": "C400", "story": "L1", "window": ["A-1", "B-2"]}
    result = _ok(project, ("members.fill", fill))
    assert len(result.results[0].created) == 4  # A-1, A-2, B-1, B-2
    again = _ok(project, ("members.fill", fill))
    assert again.results[0].created == [] and again.results[0].data["skipped"] == 4
    beams = {"kind": "beams", "type": "B300", "story": "L1", "direction": "x"}
    result = _ok(project, ("members.fill", beams))
    assert len(result.results[0].created) == 4  # 2 segments on each of lines 1 and 2
    slabs = _ok(project, ("members.fill", {"kind": "slabs", "type": "S150", "story": "L1"}))
    assert len(slabs.results[0].created) == 2
    assert _member(project, slabs.results[0].created[0])["boundary"] == [
        {"x": "A", "y": "1"},
        {"x": "B", "y": "1"},
        {"x": "B", "y": "2"},
        {"x": "A", "y": "2"},
    ]
    assert "from the one below" in _refused(
        project, "members.fill", {"kind": "columns", "type": "C400", "story": "BASE"}
    )
    narrow = {**fill, "window": [[100, 100], [200, 200]]}
    assert "No grid intersection" in _refused(project, "members.fill", narrow)


def test_typical_set_reports_losses_and_sync_makes_the_family_identical(project: Path):
    _ok(
        project,
        ("columns.place", {"type": "C400", "points": ["A-1", "B-1"], "storeys": ["L2"]}),
        ("columns.place", {"type": "C400", "points": ["C-2"], "storeys": ["L3"]}),
    )
    message = _refused(project, "storey.typical.set", {"master": "L2", "similar": ["L3"]})
    assert "replace: true" in message and "L3: deletes C3" in message
    result = _ok(
        project, ("storey.typical.set", {"master": "L2", "similar": ["L3"], "replace": True})
    )
    assert result.results[0].data["losses"] == [{"story": "L3", "removed": ["C3"], "retyped": []}]
    assert sorted(c["id"] for c in _on(project, "columns", "L3")) == ["C1-L3", "C2-L3"]
    assert next(s for s in _plan(project)["stories"] if s["id"] == "L3")["similarTo"] == "L2"
    # An edit on the typical floor is made on its family; the twins keep their ids.
    _ok(project, ("members.move", {"ids": ["C1"], "dx": 0, "dy": 4000}))
    assert _member(project, "C1-L3")["at"] == {"x": "A", "y": "2"}
    copied = _ok(project, ("members.copy", {"ids": ["C2"], "dx": 5000, "dy": 0}))
    assert copied.results[0].created == ["C3", "C3-L3"]
    # thisStoreyOnly lets the family differ; further edits are refused until it is synced.
    _ok(project, ("members.rotate", {"ids": ["C1"], "degrees": 90, "thisStoreyOnly": True}))
    assert "differ" in _refused(project, "members.rotate", {"ids": ["C2"], "degrees": 90})
    _ok(project, ("storey.typical.sync", {"story": "L3"}))
    plan = _plan(project)

    def floor(story: str) -> list:
        return sorted(
            (c["at"]["x"], c["at"]["y"], c.get("rotation", 0))
            for c in plan["columns"]
            if c["top"] == story
        )

    assert floor("L2") == floor("L3") and ("A", "2", 90) in floor("L3")
    assert sorted(c["id"] for c in _on(project, "columns", "L3")) == ["C1-L3", "C2-L3", "C3-L3"]
    # [] ends the typical floor; the plans stay.
    _ok(project, ("storey.typical.set", {"master": "L2", "similar": []}))
    assert all("similarTo" not in s for s in _plan(project)["stories"])


def test_copy_selection_to_storeys(project: Path):
    _ok(
        project,
        ("columns.place", {"type": "C400", "points": ["A-1", "B-1"], "storeys": ["L1"]}),
        ("storey.typical.set", {"master": "L2", "similar": ["L3"]}),
    )
    result = _ok(project, ("members.copy_to_storeys", {"from": "L1", "to": ["L2"], "ids": ["C1"]}))
    # L2's family brings L3.
    assert result.results[0].created == ["C1-L2", "C1-L3"]
    again = _ok(project, ("members.copy_to_storeys", {"from": "L1", "to": ["L3"], "ids": ["C1"]}))
    assert again.results[0].data == {"ids": [], "placed": 0, "skipped": 2}
    assert "other stories" in _refused(
        project, "members.copy_to_storeys", {"from": "L2", "to": ["L3"], "ids": ["C1-L2"]}
    )
