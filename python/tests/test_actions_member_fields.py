"""Issue #280: members' stiffness modifiers and design overwrites (member.fields.set/reset, by the
Properties panel's rules in ``modifiersModel.ts``) and the paste of copied member records
(members.place, ``floorPlanBulk.ts``'s paste), on a 2 × 1 bay grid: X lines A, B, C at 0, 5000,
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
        ("columns.place", {"type": "C400", "points": ["A-1"], "storeys": ["L1"]}),
        ("beams.place", {"type": "B300", "between": [["A-1", "B-1"]], "storeys": ["L1"]}),
        ("slabs.place", {"type": "S150", "panels": ["A-1"], "storeys": ["L1"]}),
    )
    assert {m["id"] for g in ("columns", "beams", "slabs") for m in _plan(root)[g]} == {
        "C1",
        "B1",
        "S1",
    }
    return root


def test_set_a_modifier_only_where_the_kind_has_it(project: Path):
    # A slab has no I33: it is left, the beam gets it (a mixed selection, as the panel).
    result = _ok(
        project,
        (
            "member.fields.set",
            {"ids": ["B1", "S1"], "group": "modifiers", "key": "I33", "value": 0.35},
        ),
    )
    assert result.results[0].data == {"ids": ["B1"], "twins": []}
    assert _member(project, "B1")["modifiers"] == {"I33": 0.35}
    assert "modifiers" not in _member(project, "S1")
    # A decimal comma as typed; a whole number is stored as one.
    _ok(
        project,
        (
            "member.fields.set",
            {"ids": ["S1"], "group": "modifiers", "key": "bending", "value": "0,25"},
        ),
    )
    _ok(
        project,
        ("member.fields.set", {"ids": ["B1"], "group": "modifiers", "key": "mass", "value": 1}),
    )
    assert _member(project, "S1")["modifiers"] == {"bending": 0.25}
    assert _member(project, "B1")["modifiers"] == {"I33": 0.35, "mass": 1}
    # null clears the key; the last key cleared removes the group.
    _ok(
        project,
        (
            "member.fields.set",
            {"ids": ["S1"], "group": "modifiers", "key": "bending", "value": None},
        ),
    )
    assert "modifiers" not in _member(project, "S1")


def test_set_design_overwrites_and_framing(project: Path):
    _ok(
        project,
        (
            "member.fields.set",
            {"ids": ["C1"], "group": "designOverwrites", "key": "framing", "value": "sway"},
        ),
        (
            "member.fields.set",
            {"ids": ["C1"], "group": "designOverwrites", "key": "k3", "value": 1.2},
        ),
        (
            "member.fields.set",
            {"ids": ["B1"], "group": "designOverwrites", "key": "Lb", "value": 2500},
        ),
    )
    assert _member(project, "C1")["designOverwrites"] == {"framing": "sway", "k3": 1.2}
    assert _member(project, "B1")["designOverwrites"] == {"Lb": 2500}
    # auto is the inherited framing: it clears the key.
    _ok(
        project,
        (
            "member.fields.set",
            {"ids": ["C1"], "group": "designOverwrites", "key": "framing", "value": "auto"},
        ),
    )
    assert _member(project, "C1")["designOverwrites"] == {"k3": 1.2}


def test_reset_clears_the_group(project: Path):
    _ok(
        project,
        ("member.fields.set", {"ids": ["B1"], "group": "modifiers", "key": "J", "value": 0.1}),
        (
            "member.fields.set",
            {"ids": ["B1"], "group": "designOverwrites", "key": "k2", "value": 1},
        ),
        ("member.fields.reset", {"ids": ["B1", "C1"], "group": "modifiers"}),
    )
    beam = _member(project, "B1")
    assert "modifiers" not in beam and beam["designOverwrites"] == {"k2": 1}
    assert "Nothing to change" in _refused(
        project, "member.fields.reset", {"ids": ["B1"], "group": "modifiers"}
    )


def test_warnings_for_unusual_values(project: Path):
    result = _ok(
        project,
        ("member.fields.set", {"ids": ["B1"], "group": "modifiers", "key": "I33", "value": 0.05}),
        (
            "member.fields.set",
            {"ids": ["B1"], "group": "designOverwrites", "key": "Lu3", "value": 120},
        ),
    )
    assert "hardly takes any force" in result.results[0].warnings[0]
    assert "check the unit" in result.results[1].warnings[0]


@pytest.mark.parametrize(
    ("params", "reason"),
    [
        ({"group": "modifiers", "key": "Q", "value": 1}, "has no 'Q'"),
        ({"group": "designOverwrites", "key": "I33", "value": 1}, "has no 'I33'"),
        ({"group": "modifiers", "key": "I33", "value": 0}, "more than 0"),
        ({"group": "modifiers", "key": "mass", "value": -1}, "cannot be negative"),
        ({"group": "modifiers", "key": "I33", "value": 11}, "at most 10"),
        ({"group": "designOverwrites", "key": "k3", "value": 12}, "at most 10"),
        ({"group": "designOverwrites", "key": "Lu3", "value": 0}, "more than 0"),
        ({"group": "designOverwrites", "key": "framing", "value": "fixed"}, "auto, braced or sway"),
        ({"group": "modifiers", "key": "I33", "value": "abc"}, "Give a number"),
        # A beam has no framing: nothing changes.
        ({"group": "designOverwrites", "key": "framing", "value": "sway"}, "Nothing to change"),
    ],
)
def test_refusals(project: Path, params: dict, reason: str):
    assert reason in _refused(project, "member.fields.set", {"ids": ["B1"], **params})


def test_typical_floor_twins_follow_unless_this_storey_only(project: Path):
    _ok(
        project,
        ("members.copy_to_storeys", {"from": "L1", "to": ["L2"], "ids": ["B1"]}),
        ("storey.typical.set", {"master": "L2", "similar": ["L3"], "replace": True}),
    )
    assert _member(project, "B1-L3")["story"] == "L3"
    result = _ok(
        project,
        ("member.fields.set", {"ids": ["B1-L2"], "group": "modifiers", "key": "J", "value": 0.1}),
    )
    assert result.results[0].data == {"ids": ["B1-L2"], "twins": ["B1-L3"]}
    assert _member(project, "B1-L3")["modifiers"] == {"J": 0.1}
    assert "modifiers" not in _member(project, "B1")  # L1 is not of the family
    _ok(
        project,
        ("member.fields.reset", {"ids": ["B1-L2"], "group": "modifiers", "thisStoreyOnly": True}),
    )
    assert "modifiers" not in _member(project, "B1-L2")
    assert _member(project, "B1-L3")["modifiers"] == {"J": 0.1}


def test_place_pastes_given_records(project: Path):
    # The records as copied (Ctrl+C), the beam since changed in the plan: the copy is the record's.
    beam = {**_member(project, "B1"), "type": "B300", "modifiers": {"J": 0.1}}
    column = _member(project, "C1")
    _ok(project, ("member.set", {"ids": ["B1"], "story": "L2"}))
    result = _ok(
        project,
        (
            "members.place",
            {
                "members": [
                    {"group": "beams", "member": beam},
                    {"group": "columns", "member": column},
                ],
                "story": "L2",
                "dx": 5000,
                "dy": 0,
            },
        ),
    )
    assert result.results[0].created == ["B1-L2", "C1-L2"]
    pasted = _member(project, "B1-L2")
    assert (pasted["start"], pasted["end"], pasted["story"], pasted["modifiers"]) == (
        {"x": "B", "y": "1"},
        {"x": "C", "y": "1"},
        "L2",
        {"J": 0.1},
    )
    col = _member(project, "C1-L2")
    assert (col["at"], col["base"], col["top"]) == ({"x": "B", "y": "1"}, "L1", "L2")
    # Again at the same place: both are there, so both are skipped.
    again = _ok(
        project,
        (
            "members.place",
            {
                "members": [
                    {"group": "beams", "member": beam},
                    {"group": "columns", "member": column},
                ],
                "story": "L2",
                "dx": 5000,
            },
        ),
    )
    assert again.results[0].data == {"ids": [], "placed": 0, "skipped": 2, "family": []}
    # Nothing rises to the lowest storey.
    low = _ok(
        project,
        ("members.place", {"members": [{"group": "columns", "member": column}], "story": "BASE"}),
    )
    assert low.results[0].data["skipped"] == 1
    assert "no storey 'L9'" in _refused(
        project,
        "members.place",
        {"members": [{"group": "columns", "member": column}], "story": "L9"},
    )


def test_place_on_a_typical_floor_repeats_on_the_family(project: Path):
    _ok(project, ("storey.typical.set", {"master": "L2", "similar": ["L3"]}))
    column = _member(project, "C1")
    result = _ok(
        project,
        (
            "members.place",
            {"members": [{"group": "columns", "member": column}], "story": "L2", "dx": 10000},
        ),
    )
    assert result.results[0].created == ["C1-L2", "C1-L3"]
    assert _member(project, "C1-L3")["at"] == {"x": "C", "y": "1"}
