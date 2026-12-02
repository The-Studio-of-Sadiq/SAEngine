"""Issue #280 gap 4: the actions for edits made only in the schema forms before: load
combinations (02 Project Settings), the building model's additions (openings, stairs, inclined
members, slab tendons) and piles with their caps (09 Substructure). Each is added, changed,
deleted and refused once, and the file it writes still validates with its model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saengine.actions import run_actions
from saengine.actions.paths import BIM, OBJECTS, SETTINGS, SUBSTRUCTURE
from saengine.library.bim import BuildingModel
from saengine.library.settings import ProjectSettings
from saengine.library.substructure import Substructure


def _ok(root: Path, *steps: tuple[str, dict]):
    result = run_actions(root, [{"action": a, "params": p} for a, p in steps], write=True)
    assert result.ok, [f"{r.action}: {r.message}" for r in result.results]
    return result


def _refused(root: Path, action: str, params: dict) -> str:
    result = run_actions(root, [{"action": action, "params": params}])
    assert not result.ok
    return result.results[-1].message


def _json(root: Path, path: str) -> dict:
    return json.loads((root / path).read_text(encoding="utf-8"))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "P"
    _ok(
        root,
        ("project.create", {"name": "P"}),
        ("grid.set", {"x": [5000, 5000], "y": [4000]}),
        ("storeys.set", {"count": 2, "height": 3000}),
        ("type.column.add", {"id": "C400", "width": 400, "depth": 400}),
        ("type.beam.add", {"id": "B300", "width": 300, "depth": 500}),
        ("columns.place", {"type": "C400"}),
        ("beams.place", {"type": "B300"}),
    )
    return root


@pytest.fixture
def building(project: Path) -> Path:
    """The project with a wall and slabs, a staircase type and its building model."""
    _ok(
        project,
        ("type.slab.add", {"id": "S150", "thickness": 150}),
        ("walls.place", {"type": "W200", "between": [["A-1", "B-1"]], "storeys": ["L1"]}),
        ("slabs.place", {"type": "S150"}),
    )
    objects = _json(project, OBJECTS)
    material = objects["objects"][0]["material"]
    objects["objects"].append(
        {
            "id": "STR",
            "name": "Stair",
            "material": material,
            "kind": "staircase",
            "waistThickness": 150,
            "riser": 150,
            "tread": 300,
            "flightWidth": 1200,
        }
    )
    (project / OBJECTS).write_text(json.dumps(objects), encoding="utf-8")
    _ok(project, ("run.step", {"step": "bim"}))
    return project


# ── load combinations ──


def test_combinations_add_set_delete(project: Path):
    _ok(
        project,
        ("load.pattern.add", {"id": "EQP", "type": "Other"}),
        ("combination.add", {"name": "U-EQP", "factors": {"D": 1.2, "L": 1.0, "EQP": 1.6}}),
    )
    combos = {c["name"]: c for c in _json(project, SETTINGS)["combinations"]}
    assert combos["U-EQP"]["D"] == 1.2 and combos["U-EQP"]["patterns"] == {"EQP": 1.6}
    assert combos["U-EQP"]["F"] == 1.2  # worked out by the model's rule
    assert "already" in _refused(project, "combination.add", {"name": "U-EQP", "factors": {"D": 1}})
    assert "'XYZ' is not a load case" in _refused(
        project, "combination.add", {"name": "Bad", "factors": {"D": 1.2, "XYZ": 1}}
    )
    assert "as D" in _refused(project, "combination.add", {"name": "Bad", "factors": {"SD": 1.2}})
    _ok(
        project,
        (
            "combination.set",
            {"name": "U-EQP", "newName": "U2", "factors": {"EQP": None, "WX": 0.5}},
        ),
    )
    combos = {c["name"]: c for c in _json(project, SETTINGS)["combinations"]}
    assert "U-EQP" not in combos
    assert combos["U2"]["WX"] == 0.5 and "patterns" not in combos["U2"]
    assert "no load combination 'NOPE'" in _refused(
        project, "combination.set", {"name": "NOPE", "factors": {"D": 1}}
    )
    _ok(project, ("combination.delete", {"names": ["U2"]}))
    settings = _json(project, SETTINGS)
    assert "U2" not in {c["name"] for c in settings["combinations"]}
    ProjectSettings.model_validate(settings)


# ── building model additions ──


def _additions(root: Path) -> dict:
    data = _json(root, BIM)
    BuildingModel.model_validate(data)
    return data["additions"]


def test_slab_and_wall_openings(building: Path):
    _ok(
        building,
        ("opening.slab.add", {"host": "S1", "x": 2500, "y": 2000, "xDim": 1200, "yDim": 900}),
        ("opening.wall.add", {"host": "W1", "offset": 600, "width": 900, "height": 2100}),
    )
    additions = _additions(building)
    assert additions["slabOpenings"] == [
        {
            "id": "SO1",
            "host": "S1",
            "x": 2500.0,
            "y": 2000.0,
            "xDim": 1200.0,
            "yDim": 900.0,
            "rotation": 0.0,
        }
    ]
    assert additions["wallOpenings"][0]["id"] == "WO1"
    assert "no slab 'S9'" in _refused(
        building, "opening.slab.add", {"host": "S9", "x": 0, "y": 0, "xDim": 500, "yDim": 500}
    )
    assert "no wall 'S1'" in _refused(
        building, "opening.wall.add", {"host": "S1", "offset": 0, "width": 900, "height": 2100}
    )
    assert "runs past the end of wall W1" in _refused(
        building, "opening.wall.set", {"id": "WO1", "offset": 4800}
    )
    _ok(
        building,
        ("opening.slab.set", {"id": "SO1", "xDim": 1500}),
        ("opening.wall.set", {"id": "WO1", "sill": 900, "height": 1200}),
    )
    additions = _additions(building)
    assert additions["slabOpenings"][0]["xDim"] == 1500
    assert (additions["wallOpenings"][0]["sill"], additions["wallOpenings"][0]["height"]) == (
        900,
        1200,
    )
    _ok(
        building,
        ("opening.slab.delete", {"ids": ["SO1"]}),
        ("opening.wall.delete", {"ids": ["WO1"]}),
    )
    additions = _additions(building)
    assert not additions["slabOpenings"] and not additions["wallOpenings"]
    assert "no wall opening WO1" in _refused(building, "opening.wall.delete", {"ids": ["WO1"]})


def test_stairs(building: Path):
    _ok(building, ("stair.add", {"type": "STR", "base": "BASE", "top": "L1", "x": 1200, "y": 500}))
    assert _additions(building)["stairs"][0]["id"] == "ST1"
    assert "no storey 'L9'" in _refused(
        building, "stair.add", {"type": "STR", "base": "BASE", "top": "L9", "x": 0, "y": 0}
    )
    assert "not a staircase type" in _refused(
        building, "stair.add", {"type": "B300", "base": "BASE", "top": "L1", "x": 0, "y": 0}
    )
    assert "top story must be above" in _refused(
        building, "stair.set", {"id": "ST1", "top": "BASE"}
    )
    assert "cannot be empty" in _refused(building, "stair.set", {"id": "ST1", "type": None})
    _ok(building, ("stair.set", {"id": "ST1", "direction": 90, "top": "L2"}))
    stair = _additions(building)["stairs"][0]
    assert (stair["direction"], stair["top"]) == (90, "L2")
    _ok(building, ("stair.delete", {"ids": ["ST1"]}))
    assert not _additions(building)["stairs"]


def test_inclined_members_and_their_releases(building: Path):
    brace = {"type": "B300", "x1": 0, "y1": 0, "z1": 0, "x2": 5000, "y2": 0, "z2": 3000}
    _ok(building, ("member.inclined.add", brace))
    assert _additions(building)["members"][0]["id"] == "IM1"
    assert "same point" in _refused(
        building, "member.inclined.add", {**brace, "x2": 0, "y2": 0, "z2": 0}
    )
    assert "not a brace, beam or column type" in _refused(
        building, "member.inclined.add", {**brace, "type": "S150"}
    )
    _ok(
        building,
        ("member.inclined.set", {"id": "IM1", "z2": 3500}),
        ("release.set", {"members": ["IM1"], "preset": "pinned"}),
    )
    assert _additions(building)["members"][0]["z2"] == 3500
    _ok(building, ("member.inclined.delete", {"ids": ["IM1"]}))
    additions = _additions(building)
    assert not additions["members"] and not additions["endReleases"]


def test_slab_tendons(building: Path):
    tendon = {
        "host": "S1",
        "x1": 0,
        "y1": 2000,
        "x2": 5000,
        "y2": 2000,
        "width": 2000,
        "profile": [
            {"at": 0, "height": 120},
            {"at": 2500, "height": 40},
            {"at": 5000, "height": 120},
        ],
    }
    _ok(building, ("tendon.add", tendon))
    entry = _additions(building)["slabTendons"][0]
    assert entry["id"] == "PT1" and entry["layout"] == "banded" and entry["count"] == 4
    assert "no slab 'W1'" in _refused(building, "tendon.add", {**tendon, "host": "W1"})
    assert "past its length" in _refused(building, "tendon.set", {"id": "PT1", "x2": 2000})
    _ok(building, ("tendon.set", {"id": "PT1", "count": 6, "layout": "distributed"}))
    entry = _additions(building)["slabTendons"][0]
    assert (entry["count"], entry["layout"]) == (6, "distributed")
    _ok(building, ("tendon.delete", {"ids": ["PT1"]}))
    assert not _additions(building)["slabTendons"]


def test_additions_need_the_building_model(project: Path):
    assert "building model" in _refused(
        project, "opening.slab.add", {"host": "S1", "x": 0, "y": 0, "xDim": 500, "yDim": 500}
    )


# ── piles and pile caps ──


def _substructure(root: Path) -> dict:
    data = _json(root, SUBSTRUCTURE)
    Substructure.model_validate(data)
    return data


def test_pile_types_grid_and_piles(project: Path):
    _ok(project, ("pile.type.set", {"id": "P500", "diameter": 500, "length": 18000}))
    data = _substructure(project)
    assert data["pileTypes"][0]["id"] == "P500" and data["pileTypes"][0]["material"]
    assert "needs its length" in _refused(project, "pile.type.set", {"id": "P6", "diameter": 600})
    _ok(
        project,
        ("pile.type.set", {"id": "P500", "length": 20000, "headFixity": "free"}),
        (
            "pile.grid.set",
            {
                "origin": [-750, -750],
                "x": [{"label": "P1", "position": 0}, {"label": "P2", "position": 1500}],
                "y": [{"label": "Q1", "position": 0}, {"label": "Q2", "position": 1500}],
            },
        ),
        ("pile.add", {"type": "P500", "at": ["P1-Q1", "P2-Q1", "P1-Q2", "P2-Q2"]}),
    )
    data = _substructure(project)
    assert data["pileTypes"][0]["length"] == 20000
    assert [p["id"] for p in data["piles"]] == ["PL1", "PL2", "PL3", "PL4"]
    assert data["piles"][3]["position"] == [750, 750]
    assert "no pile grid point 'P9-Q1'" in _refused(
        project, "pile.add", {"type": "P500", "at": ["P9-Q1"]}
    )
    assert "no pile type 'P9'" in _refused(project, "pile.add", {"type": "P9", "at": [[0, 0]]})
    assert "used by PL1" in _refused(project, "pile.type.delete", {"id": "P500"})
    _ok(project, ("pile.delete", {"ids": ["PL4"]}))
    assert len(_substructure(project)["piles"]) == 3


def test_pile_caps(project: Path):
    _ok(
        project,
        ("pile.type.set", {"id": "P500", "diameter": 500, "length": 18000}),
        ("pile.add", {"type": "P500", "at": [[-750, 0], [750, 0]]}),
        (
            "pile.cap.add",
            {"at": "A-1", "piles": ["PL1", "PL2"], "length": 2500, "width": 1000, "thickness": 900},
        ),
    )
    cap = _substructure(project)["foundations"][0]
    assert cap["id"] == "F1" and cap["type"] == "pileCap" and cap["piles"] == ["PL1", "PL2"]
    assert cap["center"] == [0, 0] and cap["columns"]
    assert "no pile PL9" in _refused(
        project,
        "pile.cap.add",
        {"piles": ["PL9"], "center": [0, 0], "length": 1000, "width": 1000, "thickness": 600},
    )
    assert "under both F1" in _refused(
        project,
        "pile.cap.add",
        {"piles": ["PL1"], "center": [0, 0], "length": 1000, "width": 1000, "thickness": 600},
    )
    assert "Pile caps stand on them" in _refused(project, "pile.delete", {"ids": ["PL1"]})
    # New piles at a layout replace the ones the cap had.
    _ok(
        project,
        (
            "pile.cap.set",
            {
                "id": "F1",
                "pileType": "P500",
                "layout": [[-750, -750], [750, -750], [-750, 750], [750, 750]],
                "width": 2500,
            },
        ),
    )
    data = _substructure(project)
    assert data["foundations"][0]["piles"] == ["PL1", "PL2", "PL3", "PL4"]
    assert data["piles"][2]["position"] == [-750, 750]
    assert "no pile cap 'F9'" in _refused(project, "pile.cap.set", {"id": "F9", "thickness": 1})
    _ok(project, ("pile.cap.delete", {"ids": ["F1"], "deletePiles": True}))
    data = _substructure(project)
    assert not data["foundations"] and not data["piles"]
