"""Web-tapered and haunched steel I-members: the stepped pieces, the elastic buckling load of the
stepped member, the analysis model's pieces and the design by the elastic buckling load ratio
method (the pack's ``steel.tapered`` group)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.design.steel import tapered as T
from saengine.design.steel.lengths import MemberLengths
from saengine.design.steel.members import Stations, Steel, compression
from saengine.design.steel.properties import shape_properties
from saengine.library import tapered as geometry
from saengine.library.objects import IShapeProfile, TaperedMember

E = 200_000.0
PROFILE = IShapeProfile(overallWidth=200, overallDepth=500, webThickness=6, flangeThickness=10)


@pytest.fixture(autouse=True)
def _user_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SAENGINE_USER_DATA", str(tmp_path / "user"))
    registry.clear_cache()
    yield
    registry.clear_cache()


def test_linear_taper_and_haunch_pieces():
    """A linear taper 300 → 900 mm over 6000 mm in 8 pieces: piece 1 is 0-750 mm with the depth
    at 375 mm, 300 + 600 × 375 / 6000 = 337.5 mm; the last 862.5 mm.

    A 500 mm profile with a 2400 mm end haunch to 900 mm, 8 pieces: the prismatic part as one
    piece (0-3600 mm, 500 mm) and eight 300 mm haunch pieces; the first at x = 3750 mm:
    900 - 400 × 2250 / 2400 = 525 mm."""
    linear = TaperedMember(startDepth=300, endDepth=900, pieces=8)
    table = geometry.pieces(linear, 500, 6000)
    assert len(table) == 8
    assert table[0] == pytest.approx((0, 750, 337.5))
    assert table[-1][2] == pytest.approx(862.5)
    haunch = TaperedMember(startDepth=500, endDepth=900, haunchEnd=2400, pieces=8)
    table = geometry.pieces(haunch, 500, 6000)
    assert len(table) == 9
    assert table[0] == pytest.approx((0, 3600, 500))
    assert table[1] == pytest.approx((3600, 3900, 525))
    assert geometry.depth_at(haunch, 500, 6000, 6000) == pytest.approx(900)


def test_stepped_buckling_load_uniform_and_stepped():
    """Uniform: Pcr = π² E I / L². Symmetric stepped column, pinned ends, L = 6 m, I1 in the end
    quarters (a = 1.5 m), I2 = 4 I1 in the middle half: the symmetric mode w = A sin k1 x in the
    ends, B cos k2 (x - L/2) in the middle, k = √(P / E I); continuity of w and w' at x = a:
    k1 cot(k1 a) = k2 tan(k2 c), c = L/2 - a, solved by bisection (independent of the finite
    elements)."""
    i1, length = 1.0e8, 6000.0
    uniform = T.stepped_buckling_load(E, [length / 4] * 4, [i1] * 4)
    assert uniform == pytest.approx(math.pi**2 * E * i1 / length**2, rel=1e-5)

    a, c = 1500.0, 1500.0

    def f(p: float) -> float:
        k1, k2 = math.sqrt(p / (E * i1)), math.sqrt(p / (E * 4 * i1))
        return k1 / math.tan(k1 * a) - k2 * math.tan(k2 * c)

    lo, hi = math.pi**2 * E * i1 / length**2, 4 * math.pi**2 * E * i1 / length**2
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if f(lo) * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    exact = 0.5 * (lo + hi)
    stepped = T.stepped_buckling_load(E, [a, 2 * c, a], [i1, 4 * i1, i1])
    assert stepped == pytest.approx(exact, rel=1e-4)
    assert lo > math.pi**2 * E * i1 / length**2


def _axial(p: float, length: float) -> Stations:
    s = np.linspace(0.0, length, 17)
    z = np.zeros_like(s)
    return Stations("1.4D", s, np.full_like(s, p), z, z, z, z, [""] * len(s))


def test_tapered_column_design_default_pack():
    """A 6 m pin-ended column, 300 → 900 mm, 200 × 10 flanges, 6 mm web, A36 (Fy 250), 8
    pieces, 200 kN:

    - Ieq,x = Pcr,x L² / (π² E) of the stepped member; piece 1 (337.5 mm): K L,x = 6000
      √(Ix,1 / Ieq,x), K L,y = 6000 √(Iy,1 / Ieq,y); its φPn by the pack's prismatic
      compression with those lengths is the capacity of the worst piece (the shallowest);
    - taper ratio γ = 600 / 300 = 2.0, limit min(6.0, 0.268 × 6000 / 300 = 5.36): 2.0 / 5.36.
    """
    with code_context.using(registry.load("bnbc2020")):
        taper = TaperedMember(startDepth=300, endDepth=900, pieces=8)
        steel = Steel(250, 400)
        lengths = MemberLengths.simple(6.0)
        rows, summary = T.check_tapered_member(
            PROFILE, taper, steel, [_axial(200e3, 6.0)], lengths, "column"
        )
        pieces = T.member_pieces(PROFILE, taper, 6000)
        spans = [p.end - p.start for p in pieces]
        ieq_x = T.stepped_buckling_load(E, spans, [p.shape.ix for p in pieces]) * 6000**2
        ieq_y = T.stepped_buckling_load(E, spans, [p.shape.iy for p in pieces]) * 6000**2
        ieq_x, ieq_y = ieq_x / (math.pi**2 * E), ieq_y / (math.pi**2 * E)
        first = shape_properties(geometry.profile_at(PROFILE, 337.5))
        cap = compression(
            first,
            steel,
            6000 * math.sqrt(first.ix / ieq_x),
            6000 * math.sqrt(first.iy / ieq_y),
        ).design
        row = next(r for r in rows if r["name"] == "Compression: buckling")
        assert row["capacity"] == pytest.approx(cap / 1e3, rel=1e-3)
        assert "piece 1 of 8" in row["note"]
        limit = next(r for r in rows if r["name"].startswith("Taper ratio of the member"))
        assert limit["demand"] == pytest.approx(2.0)
        assert limit["capacity"] == pytest.approx(0.268 * 6000 / 300, rel=1e-3)
        assert limit["ok"]
        assert len(summary["pieces"]) == 8
        assert summary["pieces"][0]["web"] == "318 × 6"  # 337.5 - 2 × 10
        assert summary["pieces"][0]["flanges"] == "2 × 200 × 10"


def test_tapered_member_in_the_analysis_model():
    """A tapered steel column 300 → 900 mm in the structure model: the analysis takes it as 8
    pieces with the depth at their middles; its self-weight is Σ A_i L_i ρ g."""
    from saengine.fem.derive import derive_fem
    from saengine.library import ObjectLibrary, default_material_library
    from saengine.library.bim import generate_from_structure
    from saengine.library.settings import default_project_settings
    from saengine.library.structure import StructuralModel, default_structural_model

    objects = ObjectLibrary.model_validate(
        {
            "objects": [
                {
                    "id": "TC",
                    "name": "Tapered column",
                    "kind": "column",
                    "material": "A36",
                    "profile": PROFILE.model_dump(mode="json"),
                    "taper": {"startDepth": 300, "endDepth": 900, "pieces": 8},
                }
            ]
        }
    )
    model = StructuralModel.model_validate(
        {
            **default_structural_model().model_dump(mode="json", by_alias=True),
            "members": [
                {
                    "id": "C1",
                    "type": "TC",
                    "start": {"x": 0, "y": 0, "z": 0},
                    "end": {"x": 0, "y": 0, "z": 6000},
                }
            ],
            "supports": [{"id": "S1", "at": {"x": 0, "y": 0, "z": 0}}],
        }
    )
    building = generate_from_structure(model, "s")
    d = derive_fem(
        building, objects, default_material_library(), default_project_settings("Tapered")
    )
    names = {s["name"] for s in d.project["sections"] if "tapered" in s["name"]}
    assert len(names) == 8
    assert any("tapered members: 1" in n for n in d.notes)
    areas = [
        shape_properties(geometry.profile_at(PROFILE, depth)).area
        for _, _, depth in geometry.pieces(TaperedMember(startDepth=300, endDepth=900), 500, 6000)
    ]
    weight = sum(areas) * 1e-6 * 0.75 * 7850 * 9.80665
    pattern = next(p for p in d.project["load_patterns"] if p["name"] == "D")
    coords = {n["id"]: np.array(n["coords"]) for n in d.project["nodes"]}
    elements = {e["id"]: e for e in d.project["elements"]}
    total = sum(n["forces"][2] for n in pattern["nodal_loads"])
    for load in pattern["element_loads"]:
        a, b = (coords[n] for n in elements[load["element_id"]]["nodes"])
        total += abs(load.get("wx", 0.0)) * np.linalg.norm(b - a) * (-1)
    assert total == pytest.approx(-weight, rel=1e-3)


def test_stretches_of_a_split_member():
    """A 6 m column split at 2 m, taper 300 → 900 in 8 pieces of 750 mm: the upper stretch
    drawn top-down (offset 6000, reversed) holds the whole member's pieces 1500-6000 mm: its
    first local piece (0-750) is the run's 5250-6000 (862.5 mm), its last the clipped
    1500-2250 piece (depth at 1875: 300 + 600 × 1875 / 6000 = 487.5 mm) at 3750-4000 mm.

    A gable portal frame 12 m wide, slope 15°, purlins at 3 m: its rafters are cut at the
    purlins, each stretch carrying the whole rafter (eave to ridge, from the eave)."""
    from saengine.library.shapes import Geometry, PortalFrame, shape_geometry

    g = Geometry()
    g.run_line((0, 0, 0), (0, 0, 2000), "T", (0, 0, 0), (0, 0, 6000))
    g.run_line((0, 0, 6000), (0, 0, 2000), "T", (0, 0, 0), (0, 0, 6000))
    assert g.members[0].run == (0.0, 6000.0, False)
    assert g.members[1].run == (6000.0, 6000.0, True)
    assert Geometry.from_json(g.to_json()).members[1].run == (6000.0, 6000.0, True)
    taper = TaperedMember(startDepth=300, endDepth=900, pieces=8)
    upper = geometry.local_pieces(taper, 500, 4000, g.members[1].run)
    assert upper[0] == pytest.approx((0, 750, 862.5))
    assert upper[-1] == pytest.approx((3750, 4000, 487.5))

    frame = PortalFrame(
        width=12000, length=12000, bays=2, eaveHeight=6000, slope=15, columnType="C",
        rafterType="R", purlinType="P", purlinSpacing=3000,
    )  # fmt: skip
    g = shape_geometry(frame)
    whole = 6000 / math.cos(math.radians(15))
    rafters = [m for m in g.members if m.type == "R" and m.run is not None]
    assert rafters and all(m.run[1] == pytest.approx(whole, abs=0.2) for m in rafters)
    left = [m for m in rafters if m.run[0] == 0.0 and not m.run[2]]
    # the right half is drawn towards the eave: its eave stretch ends there (reversed)
    right = [
        m
        for m in rafters
        if m.run[2] and m.run[0] == pytest.approx(np.linalg.norm(m.end - m.start), abs=0.2)
    ]
    assert len(left) == 3 and len(right) == 3  # both eaves of three frames
    assert all(m.end[0] == pytest.approx(12000) for m in right)


def test_tapered_column_design_entry():
    """The design report entry of a tapered column (one analysis piece, 200 kN): the label
    gives the depths of the end pieces (337.5 and 862.5 mm), the notes the plate schedule, the
    mass per metre the mean of the pieces (the mean depth 600 mm: A = 2 × 200 × 10 + 580 × 6
    = 7480 mm², 58.7 kg/m), and a stretch of a longer member (options ``run``) takes that
    member's pieces."""
    from saengine.design.check import _Piece
    from saengine.design.steel.members import design_steel_member
    from saengine.library.materials import Material
    from saengine.library.objects import Column

    axes = np.array([[0.0, 0, 1], [-1.0, 0, 0], [0, -1.0, 0]])
    forces = np.zeros((11, 6))
    forces[:, 0] = -200e3
    piece = _Piece(
        "C1", 1, 6.0, False, axes, [forces], start=np.zeros(3), end=np.array([0, 0, 6.0])
    )
    column = Column(
        id="TC",
        name="Tapered",
        material="A36",
        profile=PROFILE,
        taper=TaperedMember(startDepth=300, endDepth=900, pieces=8),
    )
    material = Material.model_validate(
        {
            "id": "A36",
            "name": "A36",
            "category": "steel",
            "mechanical": {"E": 200000, "density": 7850},
            "steel": {"grade": "A36", "fy": 250, "fu": 400},
        }
    )
    with code_context.using(registry.load("bnbc2020")):
        entry = design_steel_member("C1", "column", "TC", column, material, [piece], ["1.4D"])
        assert entry["section"]["label"].endswith("tapered 338-862 mm deep")
        assert any(n.startswith("plates 0-750 mm: depth 338") for n in entry["section"]["notes"])
        assert entry["section"]["massPerMetre"] == pytest.approx(7480e-6 * 7850, rel=1e-3)
        assert entry["section"]["taper"]["pieces"][0]["depth"] == 337.5
        run = design_steel_member(
            "C1", "column", "TC", column, material, [piece], ["1.4D"],
            options={"run": (0.0, 12000.0, False)},
        )  # fmt: skip
        # the lower half of a 12 m member: depths 337.5 ... 562.5 (pieces of 1500 mm)
        assert [p["depth"] for p in run["section"]["taper"]["pieces"]] == [
            pytest.approx(d) for d in (337.5, 412.5, 487.5, 562.5)
        ]
