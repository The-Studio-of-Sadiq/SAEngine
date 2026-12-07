"""Walls with openings in the pushover: fibre piers between the openings and fibre coupling
beams over them (an equivalent frame, ``saengine.fem.nonlinear.fibre_walls``), and the
coupling beams' hinges (ASCE 41-17 Table 10-19 in the US pack, EN 1998-3 Eq A.1 with the
diagonal term in the Eurocodes pack)."""

from __future__ import annotations

import json
import math
import subprocess
import sys

import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.fem import hinges as H
from saengine.fem.nonlinear import (
    FiberMaterials,
    WallSpec,
    coupling_beam_section,
    fibre_walls,
    spandrel,
    wall_piers,
)
from saengine.library import ObjectLibrary, default_material_library

MATERIALS = default_material_library()
BY_ID = {m.id: m for m in MATERIALS.materials}
CONCRETE = next(m for m in MATERIALS.materials if m.category.value == "concrete")
REBAR = next(m for m in MATERIALS.materials if m.category.value == "rebar")
US, EU = "aci318-asce7-22", "eurocodes"


@pytest.fixture(autouse=True)
def _user_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SAENGINE_USER_DATA", str(tmp_path / "user"))
    registry.clear_cache()
    yield
    registry.clear_cache()


def wall_type(thickness: float = 250, cover: float = 30, **bars) -> object:
    reinforcement = {
        "material": REBAR.id,
        "cover": cover,
        "vertical": {"dia": 12, "spacing": 200},
        "horizontal": {"dia": 12, "spacing": 200},
        "boundary": {"length": 400, "count": 6, "dia": 20, "hoop": {"dia": 10, "spacing": 100}},
        **bars,
    }
    reinforcement = {k: v for k, v in reinforcement.items() if v is not None}
    return ObjectLibrary.model_validate(
        {
            "objects": [
                {
                    "id": "W",
                    "name": "Wall",
                    "kind": "wall",
                    "material": CONCRETE.id,
                    "thickness": thickness,
                    "reinforcement": reinforcement,
                }
            ]
        }
    ).objects[0]


# ── piers and spandrels ──

#: A 6 m wall, 3 m high, with a 1.5 m wide, 2.1 m high door 2.25 m from its start.
DOOR = WallSpec("W1", "W", (0.0, 0.0), (6.0, 0.0), [(2.25, 1.5, 0.0, 2.1)], 0.0, 3.0)


def test_piers_between_the_openings() -> None:
    assert wall_piers(DOOR, 6.0) == pytest.approx([(0.0, 2.25), (3.75, 6.0)])
    # No openings: the whole wall; a small hole (under 1/4 of the height) does not split it.
    assert wall_piers(WallSpec("W", "W", (0, 0), (6, 0)), 6.0) == [(0.0, 6.0)]
    duct = WallSpec("W", "W", (0, 0), (6, 0), [(2.0, 0.4, 2.4, 0.3)], 0.0, 3.0)
    assert wall_piers(duct, 6.0) == [(0.0, 6.0)]
    # Opened over its whole length: no pier.
    gone = WallSpec("W", "W", (0, 0), (2, 0), [(0.0, 2.0, 0.0, 2.1)], 0.0, 3.0)
    assert wall_piers(gone, 2.0) == []


def test_spandrels_over_and_under_the_openings() -> None:
    gap = (2.25, 3.75)
    # The wall's top: from the door's head (2.1 m) to the top.
    assert spandrel(DOOR, gap, 3.0, 0.0, None) == pytest.approx((2.1, 3.0))
    # Its bottom: the door stands on it, nothing under the door.
    assert spandrel(DOOR, gap, 0.0, None, 3.0) is None
    # A window (sill 0.9 m, 1.2 m high): 0.9 m under it at the bottom, 0.9 m over it at the top.
    window = WallSpec("W", "W", (0, 0), (6, 0), [(2.25, 1.5, 0.9, 1.2)], 0.0, 3.0)
    assert spandrel(window, gap, 0.0, None, 3.0) == pytest.approx((0.0, 0.9))
    assert spandrel(window, gap, 3.0, 0.0, None) == pytest.approx((2.1, 3.0))
    # A level the window crosses has no spandrel; a level between two heights without an
    # opening takes the wall halfway to each.
    assert spandrel(window, gap, 1.5, 0.0, 3.0) is None
    solid = WallSpec("W", "W", (0, 0), (6, 0), [(2.25, 1.5, 0.0, 2.1)], 0.0, 6.0)
    assert spandrel(solid, gap, 4.0, 3.0, 6.0) == pytest.approx((3.5, 5.0))


# ── the coupling beam's section ──


def test_diagonal_coupling_beam_section_worked_example() -> None:
    # Re-derived from the research's diagonally reinforced beam (after Naish et al. 2013):
    # ln = 1.5 m, h = 0.75 m, bw = 0.4 m, two groups of 6 bars of 25 mm, the groups' centroid
    # 100 mm from the faces (cover 50 + a 10 mm hoop + two 20 mm layers, the walls' design).
    # α = atan((750 - 200)/1500) = 20.14°. Asd = 6 × 490.87 = 2945 mm² (the research took
    # 510 mm² a bar, 3060 mm²: Vne 973 kN, Mne 730 kN·m with fye = 462 MPa).
    t = wall_type(400, 50, horizontal=None, diagonal={"count": 6, "dia": 25})
    section = coupling_beam_section(1, "CB", t, 0.75, 1.5, BY_ID, FiberMaterials())
    assert section is not None
    alpha = math.atan(0.55 / 1.5)
    assert math.degrees(alpha) == pytest.approx(20.136, abs=1e-3)
    asd = 6 * math.pi * 0.025**2 / 4
    diagonal = [f for f in section["fibres"] if f["y"] == 0.0]
    assert sorted(f["z"] for f in diagonal) == pytest.approx([-0.275, 0.275])
    assert all(f["area"] == pytest.approx(asd * math.cos(alpha)) for f in diagonal)
    # At yield the groups' horizontal forces give the beam's end moment Vne·ln/2,
    # Vne = 2·Asd·fye·sin α.
    fye = 462e6
    vne = 2 * asd * fye * math.sin(alpha)
    moment = sum(f["area"] * abs(f["z"]) for f in diagonal) * fye
    assert vne / 1e3 == pytest.approx(936.8, abs=0.1)
    assert moment / 1e3 == pytest.approx(vne * 1.5 / 2 / 1e3) == pytest.approx(702.6, abs=0.1)
    # The research's 3060 mm²: 973 kN and 730 kN·m, as it says.
    assert 2 * 3060e-6 * fye * math.sin(alpha) / 1e3 == pytest.approx(973.4, abs=0.1)
    # Without longitudinal bars of its own the beam has the wall's none (horizontal=None) here;
    # with the wall's horizontal bars: rows 200 mm apart down the depth, two layers.
    plain = coupling_beam_section(1, "CB", wall_type(), 0.9, 1.5, BY_ID, FiberMaterials())
    assert plain is not None and len(plain["fibres"]) == 2 * 5
    assert plain["shear"] > 0 and plain["E"] > 0
    # No bars at all: no section.
    bare = wall_type(horizontal=None)
    assert coupling_beam_section(1, "CB", bare, 0.9, 1.5, BY_ID, FiberMaterials()) is None


# ── the coupling beams' hinges ──


def test_us_coupling_beam_table() -> None:
    beam = registry.load(US).table("pushover").hinges.components["rcCouplingBeam"]
    assert beam.deformation == "chordRotation"
    # ASCE 41-17 Table 10-19 (ii): conforming, halfway between V/(tw·l·√f'c) = 3 and 6 psi.
    found = H.lookup(beam, {"reinforcement": "conventional", "conforming": "C", "shearStress": 4.5})
    assert (found["a"], found["b"], found["c"]) == pytest.approx((0.0225, 0.045, 0.625))
    assert found["limits"] == pytest.approx({"IO": 0.0075, "LS": 0.0225, "CP": 0.045})
    low = H.lookup(beam, {"reinforcement": "conventional", "conforming": "NC", "shearStress": 9})
    assert low["limits"] == pytest.approx({"IO": 0.005, "LS": 0.01, "CP": 0.025})
    diagonal = H.lookup(beam, {"reinforcement": "diagonal", "shearStress": 8})
    assert (diagonal["a"], diagonal["b"], diagonal["c"]) == (0.03, 0.05, 0.8)
    # The research's demand of 0.0145 rad at LS: 0.0145 / 0.030 = 0.48 (it took LS = 0.018,
    # the primary-member value of ASCE 41-06, giving 0.81).
    assert 0.0145 / diagonal["limits"]["LS"] == pytest.approx(0.4833, abs=1e-4)


def test_eurocodes_diagonal_term() -> None:
    beam = registry.load(EU).table("pushover").hinges.components["rcCouplingBeam"]
    rule = beam.chordRotation
    assert rule.diagonalBase == 1.25
    args = (rule, 0.05, 0.1, 0.1, 30.0, 1.5, 0.0, False)
    # EN 1998-3 Eq A.1: × 1.25^(100·ρd); ρd = 1 %: × 1.25.
    assert H.theta_um_formula(*args, 0.01) / H.theta_um_formula(*args) == pytest.approx(1.25)


# ── the equivalent frame of a wall with a door ──


def door_wall_project() -> dict:
    """The 6 m wall with the door meshed into shells on a 1 m x 1.5 m grid (the mesh does not
    matter here): a fixed base, its top end nodes tied by a floor diaphragm."""
    nodes, k = [], 0
    ids = {}
    for z in (0.0, 1.5, 3.0):
        for x in range(7):
            k += 1
            ids[x, z] = k
            nodes.append(
                {
                    "id": k,
                    "coords": [float(x), 0.0, z],
                    "mass": [50.0] * 2 + [0.0] * 4,
                    "restraint": [z == 0.0] * 6,
                }
            )
    nodes.append(
        {"id": 100, "coords": [3.0, 5.0, 3.0], "mass": [0.0] * 6, "restraint": [False] * 6}
    )
    elements = []
    for zi, (z0, z1) in enumerate(((0.0, 1.5), (1.5, 3.0))):
        for x in range(6):
            e = len(elements) + 1
            elements.append(
                {
                    "id": e,
                    "name": "W1" if e == 1 else f"W1#{e}",
                    "type": "Shell",
                    "nodes": [ids[x, z0], ids[x + 1, z0], ids[x + 1, z1], ids[x, z1]],
                }
            )
    return {
        "nodes": nodes,
        "elements": elements,
        "sections": [],
        "materials": [],
        "mp_constraints": [
            {
                "type": "RigidDiaphragm",
                "retained_node": 100,
                "constrained_nodes": [ids[0, 3.0], ids[6, 3.0]],
            }
        ],
        "load_patterns": [
            {"id": 1, "name": "D", "nodal_loads": [{"node_id": ids[3, 1.5], "forces": [0] * 6}]}
        ],
    }


def test_wall_with_a_door_becomes_piers_and_a_coupling_beam() -> None:
    project = door_wall_project()
    notes: list[str] = []
    library = FiberMaterials()
    count, moved = fibre_walls(project, [DOOR], {"W": wall_type()}, BY_ID, library, notes)
    assert count == 1
    elements = project["elements"]
    assert not any(e["type"] == "Shell" for e in elements)
    piers = sorted((e for e in elements if e["type"] == "ForceBeamColumn"), key=lambda e: e["name"])
    assert [p["name"] for p in piers] == ["W1/P1", "W1/P2"]
    coords = {n["id"]: n["coords"] for n in project["nodes"]}
    # On the piers' centre lines (1.125 m and 4.875 m), from the base to the floor.
    for pier, x in zip(piers, (1.125, 4.875), strict=True):
        a, b = (coords[n] for n in pier["nodes"])
        assert (a[0], a[2], b[0], b[2]) == pytest.approx((x, 0.0, x, 3.0))
    (beam,) = [e for e in elements if e["type"] == "DispBeamColumn"]
    assert beam["name"] == "W1/CB1.2" and beam["vecxz"] == [0.0, 0.0, 1.0]
    a, b = (coords[n] for n in beam["nodes"])
    assert (a[0], b[0], a[2]) == pytest.approx((2.25, 3.75, 3.0))  # between the piers' faces
    sections = {s["id"]: s for s in project["sections"]}
    assert sections[beam["section_id"]]["name"] == "W coupling beam fibers and shear"
    inner = sections[sections[beam["section_id"]]["section_id"]]
    depth = max(p["z_j"] for p in inner["patches"]) - min(p["z_i"] for p in inner["patches"])
    assert depth == pytest.approx(0.9)  # the door's head to the floor
    # Each pier has its boundary zone at the wall's end only (P1 at its start, -z; P2 at its
    # end): mirror images, two sections.
    assert len({p["section_id"] for p in piers}) == 2
    first = sections[sections[piers[0]["section_id"]]["section_id"]]["fibres"]
    start = sum(f["area"] for f in first if f["z"] < 0)
    end = sum(f["area"] for f in first if f["z"] > 0)
    assert start > end > 0  # 6 bars of 20 mm against the web bars at its far end
    # Rigid arms: the floor's end nodes to the piers, the piers to the beam's faces, the base.
    arms = [e for e in elements if e["name"] == "W1/arm"]
    assert len(arms) == 2 + 2 + 7
    # The mid-height nodes and the top row but its ends go to the nearest pier's centre.
    assert len(moved) == 12 and set(moved.values()) <= {p["nodes"][1] for p in piers} | {
        p["nodes"][0] for p in piers
    }
    assert any("fibre piers and 1 fibre coupling beam " in n for n in notes)
    # The hinges: the piers as walls, the beam's two ends as coupling beams.
    project["materials"] = library.materials
    found = H.assign(project, {"W": wall_type()})
    assert sorted((h.member, h.end, h.component) for h in found) == [
        ("W1/CB1.2", "i", "rcCouplingBeam"),
        ("W1/CB1.2", "j", "rcCouplingBeam"),
        ("W1/P1", "base", "rcWall"),
        ("W1/P2", "base", "rcWall"),
    ]


def test_walls_whose_coupling_beams_have_no_bars_stay_shells() -> None:
    project = door_wall_project()
    notes: list[str] = []
    bare = wall_type(horizontal=None)
    count, _ = fibre_walls(project, [DOOR], {"W": bare}, BY_ID, FiberMaterials(), notes)
    assert count == 0 and any("coupling beams have no bars" in n for n in notes)
    assert sum(e["type"] == "Shell" for e in project["elements"]) == 12
    assert project["sections"] == []
    # A pier too short for a section (less than four covers): the wall stays shells too.
    narrow = WallSpec("W1", "W", (0.0, 0.0), (6.0, 0.0), [(0.05, 5.9, 0.0, 2.1)], 0.0, 3.0)
    count, _ = fibre_walls(project, [narrow], {"W": wall_type()}, BY_ID, FiberMaterials(), notes)
    assert count == 0 and sum(e["type"] == "Shell" for e in project["elements"]) == 12


# ── derived and pushed ──


def test_two_storeys_with_doors_pushed_over(tmp_path) -> None:
    from saengine.fem import pushover_target as pt
    from saengine.fem.derive import derive_fem
    from saengine.library.bim import BuildingModel
    from saengine.library.settings import Pushover, default_project_settings

    objects = ObjectLibrary.model_validate({"objects": [wall_type().model_dump()]})
    model = BuildingModel.model_validate(
        {
            "stories": [
                {"id": "BASE", "name": "Base", "elevation": 0},
                {"id": "L1", "name": "Level 1", "elevation": 3000},
                {"id": "L2", "name": "Level 2", "elevation": 6000},
            ],
            "elements": [
                {
                    "id": f"W{k}",
                    "type": "W",
                    "kind": "wall",
                    "start": [0, 0],
                    "end": [6000, 0],
                    "bottom": (k - 1) * 3000,
                    "top": k * 3000,
                }
                for k in (1, 2)
            ],
            "additions": {
                "wallOpenings": [
                    {"id": f"D{k}", "host": f"W{k}", "offset": 2250, "width": 1500, "sill": 0}
                    | {"height": 2100}
                    for k in (1, 2)
                ]
            },
        }
    )
    settings = default_project_settings("walls")
    settings = settings.model_copy(
        update={
            "analysis": settings.analysis.model_copy(
                update={
                    "meshSize": 500,
                    "pushover": Pushover(directions=["X"], targetDrift=1.0, steps=40),
                }
            )
        }
    )
    push = derive_fem(model, objects, MATERIALS, settings, {"bim": "x"}, tmp_path).pushover
    names = {e["name"] for e in push["elements"] if e["type"].endswith("BeamColumn")}
    assert {"W1/P1", "W1/P2", "W2/P1", "W2/P2", "W1/CB1.2", "W2/CB1.2"} <= names
    assert not any(e["type"] == "Shell" for e in push["elements"])
    path = tmp_path / "pushover.osmodel"
    path.write_text(json.dumps(push), encoding="utf-8")
    out = tmp_path / "pushover.results"
    run = subprocess.run(
        [sys.executable, "-m", "opensees_studio.run", "--project", str(path)]
        + ["--cases", "2", "--out", str(out)],
        check=False,
        capture_output=True,
        text=True,
        timeout=900,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    from opensees_studio.services.result_store import load_manifest, load_results

    (entry,) = load_manifest(str(out))["cases"]
    results = load_results(entry, str(out))
    # Pushed to the target drift: 1 % of 6 m.
    assert results.control_disp[-1] == pytest.approx(0.06, rel=1e-3)
    analysis = next(a for a in push["analyses"] if a["type"] == "Pushover")
    target = pt.evaluate(push, analysis, results, settings)
    last = len(results.control_disp) - 1
    types = {o.id: o for o in objects.objects}
    with code_context.using(registry.load(US)):
        rows = H.evaluate_rows_at(push, results, target, last, library=types)
    beams = [r for r in rows if r["component"] == "rcCouplingBeam"]
    assert len(beams) == 4 and all(r["covered"] for r in beams)
    # The lower beam rotates most; at 1 % drift it is past IO and within LS.
    worst = max(r["demand"] for r in beams)
    assert 0.0 < worst < 0.05
    assert all(set(r["limits"]) == {"IO", "LS", "CP"} for r in beams)
    with code_context.using(registry.load(EU)):
        eu = H.evaluate_rows_at(push, results, target, last, library=types)
    assert all("thetaUm" in r["variables"] for r in eu if r["component"] == "rcCouplingBeam")
