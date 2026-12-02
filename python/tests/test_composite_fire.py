"""Composite members in fire (:mod:`saengine.design.steel.fire`, ``composite.compositeFire``):
known-answer hand checks for composite beams (lumped & per-part), concrete-filled hollow columns
(EN tabulated & IBC formula), encased columns, and composite slabs on profiled steel deck
(effective thickness, topping thickness, and rib-bar sagging resistance)."""

from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.design import fire_resistance
from saengine.design.steel import composite as cp
from saengine.design.steel import fire as steel_fire
from saengine.design.steel.lengths import MemberLengths
from saengine.design.steel.members import Stations
from saengine.design.steel.properties import chs, i_shape
from saengine.library.materials import Material
from saengine.library.objects import (
    BarMesh,
    Beam,
    CompositeBeam,
    CompositeColumn,
    CompositeSlabDeck,
    IShapeProfile,
    PlanarReinforcement,
    ShearConnectors,
    Slab,
)

STEEL = Material.model_validate(
    {
        "id": "S355",
        "name": "S355",
        "category": "steel",
        "mechanical": {"E": 210000, "density": 7850},
        "steel": {"fy": 355, "fu": 490},
    }
)
C30 = Material.model_validate(
    {
        "id": "C30",
        "name": "C30",
        "category": "concrete",
        "mechanical": {"E": 33000, "density": 2400},
        "concrete": {"fc": 30},
    }
)
W450 = i_shape(450, 200, 14, 9, label="W450")


@pytest.fixture(autouse=True)
def _fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("SAENGINE_USER_DATA", str(tmp_path / "user"))
    registry.clear_cache()
    yield
    registry.clear_cache()


def _using(pack_id: str):
    return code_context.using(registry.load(pack_id))


def _by(rows: list[dict], name: str) -> dict:
    return next(r for r in rows if r["name"] == name)


def test_composite_beam_fire_lumped_and_per_part_hand_calc() -> None:
    """Hand calculation for composite beam at R60 (1.0 h):

    Steel section W450 (d=450, bf=200, tf=14, tw=9, fy=355 MPa), solid slab tc=130 mm,
    beff = 2000 mm (spacingLeft=spacingRight=2000 -> spanShare 0.125*8000 = 1000 each side),
    concrete C30 (f'c=30 MPa). Ambient demand M_amb = 400 kN·m.
    - US pack (lumped): theta_a from fire.steel_temperature(1.0, am_v, box_v, "I", fire.table()),
      ky from fire.retention(theta_a), T_i = A_i * ky * fy, a = T_tot / (0.85 * 30 * 2000),
      M_fi_Rd = 0.90 * sum(T_i * (y_i - a/2)), M_fi_Ed = 0.60 * 400 = 240 kN·m.
    - Eurocodes pack (per-part): web heats faster than bottom flange, top flange shielded (0.85),
      different ky per part, phiFire = 1.0, M_fi_Ed = 0.65 * 400 = 260 kN·m.
    - bnbc2020 pack: works via compositeFire.heating/retention (SAEngine practice) even though
      steelFire table is absent.
    """
    beam = CompositeBeam(
        concrete="C30",
        slabThickness=130,
        deck=None,
        spacingLeft=2000,
        spacingRight=2000,
        connectors=ShearConnectors(diameter=19, height=100, fu=450),
    )
    with _using("aci318-asce7-22"):
        table = cp.composite_table()
        geom = cp.beam_geometry(W450, 355.0, 200000.0, beam, 8000.0, table)
        assert geom.beff == pytest.approx(2000.0)
        ft = steel_fire.table()
        am_v, box_v = steel_fire.section_factor(W450, "beam")
        theta = steel_fire.steel_temperature(1.0, am_v, box_v, "I", ft)
        ky, _ = steel_fire.retention(theta, ft)
        a_tf = 200.0 * 14.0
        a_w = (450.0 - 28.0) * 9.0
        a_bf = 200.0 * 14.0
        t_tot = (a_tf + a_w + a_bf) * ky * 355.0
        a = t_tot / (0.85 * 30.0 * 2000.0)
        y_tf = 130.0 + 7.0
        y_w = 130.0 + 225.0
        y_bf = 130.0 + 443.0
        m_nom = ky * 355.0 * (a_tf * (y_tf - a / 2) + a_w * (y_w - a / 2) + a_bf * (y_bf - a / 2))
        m_fi_rd = 0.90 * m_nom

        rows = steel_fire.composite_beam_rows(
            W450, 355.0, 30.0, geom, 400e6, "ULS", 1.0, "Project Settings"
        )
        row = _by(rows, "Fire: composite beam bending at temperature")
        assert row["demand"] == pytest.approx(240.0)
        assert row["capacity"] == pytest.approx(m_fi_rd / 1e6, abs=0.05)

    with _using("eurocodes"):
        table = cp.composite_table()
        geom = cp.beam_geometry(W450, 355.0, 210000.0, beam, 8000.0, table)
        rows = steel_fire.composite_beam_rows(
            W450, 355.0, 30.0, geom, 400e6, "ULS", 1.0, "Project Settings"
        )
        row = _by(rows, "Fire: composite beam bending at temperature")
        assert row["demand"] == pytest.approx(260.0)
        assert "θbf" in row["note"] and "θw" in row["note"] and "θtf" in row["note"]

    with _using("bnbc2020"):
        assert steel_fire.table() is None
        table = cp.composite_table()
        geom = cp.beam_geometry(W450, 355.0, 210000.0, beam, 8000.0, table)
        rows = steel_fire.composite_beam_rows(
            W450, 355.0, 30.0, geom, 400e6, "ULS", 1.0, "Project Settings"
        )
        assert _by(rows, "Fire: composite beam bending at temperature")["demand"] == pytest.approx(
            240.0
        )


def test_filled_and_encased_columns_in_fire() -> None:
    """Concrete-filled hollow columns (Eurocodes Table 4.7, US IBC 722.5.2.3 formula)
    and concrete-encased columns (EN 1994-1-2 Table 4.4)."""
    shape_chs = chs(300, 10)
    lengths = MemberLengths.simple(3.5)

    with _using("eurocodes"):
        table = cp.composite_table()
        col_no_bars = CompositeColumn(form="filled", concrete="C30", bars=0)
        sec_no_bars = cp.column_section(shape_chs, col_no_bars, 0.0, table)
        # R60, eta_fi = 0.65 * (500 / 1300) = 0.25 <= 0.28: minDim = 200 mm, minRebarRatio = 1.5%, minAxis = 30 mm
        rows = steel_fire.composite_column_rows(
            shape_chs,
            30.0,
            col_no_bars,
            sec_no_bars,
            lengths,
            500e3,
            1300e3,
            "ULS",
            1.0,
            "Project Settings",
        )
        assert _by(rows, "Fire: filled column least dimension")["ok"]
        assert not _by(rows, "Fire: filled column reinforcement ratio")["ok"]

        # Provide 6 x 28 mm bars inside CHS (area = 3695 mm², Ac = pi*140² - 3695, rho = 6.0% >= 1.5%), cover 30 + tie 10 + 14 = 54 >= 30
        col_bars = CompositeColumn(
            form="filled", concrete="C30", bars=6, barDiameter=28, cover=30, tieDiameter=10
        )
        rows_ok = steel_fire.composite_column_rows(
            shape_chs,
            30.0,
            col_bars,
            sec_no_bars,
            lengths,
            500e3,
            1300e3,
            "ULS",
            1.0,
            "Project Settings",
        )
        assert all(r["ok"] for r in rows_ok)

        # High load level at R120 -> not in table
        rows_hi = steel_fire.composite_column_rows(
            shape_chs,
            30.0,
            col_no_bars,
            sec_no_bars,
            lengths,
            1200e3,
            1300e3,
            "ULS",
            2.0,
            "Project Settings",
        )
        assert not _by(rows_hi, "Fire: filled column tabulated rating")["ok"]

        # Encased column 400x400 with IPE 200 (bf=100, d=200 -> steel cover = 100 mm)
        ipe200 = i_shape(200, 100, 8.5, 5.6)
        col_enc = CompositeColumn(
            form="encased",
            concrete="C30",
            width=400,
            depth=400,
            bars=4,
            barDiameter=20,
            cover=40,
            tieDiameter=10,
        )
        sec_enc = cp.column_section(ipe200, col_enc, 415.0, table)
        enc_rows = steel_fire.composite_column_rows(
            ipe200, 30.0, col_enc, sec_enc, lengths, 800e3, 2000e3, "ULS", 2.0, "Project Settings"
        )
        # R120: minDim 300, minCover 75, minAxis 50 -> 400 >= 300, 100 >= 75, u_s = 40+10+10 = 60 >= 50
        assert all(r["ok"] for r in enc_rows)

        col_small = CompositeColumn(
            form="encased",
            concrete="C30",
            width=250,
            depth=250,
            bars=4,
            barDiameter=20,
            cover=40,
            tieDiameter=10,
        )
        sec_small = cp.column_section(ipe200, col_small, 415.0, table)
        small_rows = steel_fire.composite_column_rows(
            ipe200,
            30.0,
            col_small,
            sec_small,
            lengths,
            800e3,
            2000e3,
            "ULS",
            2.0,
            "Project Settings",
        )
        assert not _by(small_rows, "Fire: encased column least dimension")["ok"]

    with _using("aci318-asce7-22"):
        table = cp.composite_table()
        col_us = CompositeColumn(form="filled", concrete="C30", bars=0)
        sec_us = cp.column_section(shape_chs, col_us, 0.0, table)
        # Hand calc: a=0.070, fc=30, KL=3500, D=300, P_amb=1666.67 kN -> C = 0.60*1666.67 = 1000 kN
        # R = 0.070 * (30 + 20) / (3500 - 1000) * 300^2 * sqrt(300 / 1000) = 69.01 min
        r_expected = 0.070 * 50.0 / 2500.0 * 300.0**2 * math.sqrt(300.0 / 1000.0)
        us_rows = steel_fire.composite_column_rows(
            shape_chs,
            30.0,
            col_us,
            sec_us,
            lengths,
            1666.6667e3,
            3000e3,
            "ULS",
            1.0,
            "Project Settings",
        )
        row_us = _by(us_rows, "Fire: filled column fire resistance")
        assert row_us["demand"] == pytest.approx(60.0)
        assert row_us["capacity"] == pytest.approx(r_expected, abs=0.1)
        assert row_us["ok"]


def test_composite_slab_fire_insulation_and_load_bearing_hand_calc() -> None:
    """Hand calculation for 130 mm slab on 50 mm trapezoidal deck (pitch 300, l1=180, l2=120):
    - h1 = 130 - 50 = 80 mm, l3 = 300 - 180 = 120 mm
    - Eurocodes heff = 80 + 0.5 * 50 * (180 + 120) / (180 + 120) = 105.0 mm
      -> passes I90 (need 100 mm), fails I120 (need 120 mm).
    - US topping h1 = 80 mm -> passes 1 h (64 mm), fails 1.5 h (83 mm).
    - Load bearing: unreinforced passes R30 (0.5 h), fails R60 (1.0 h).
      With 400 mm²/m bottom bars at axis 40 mm (fy=500 MPa) at R60: theta_bar = 360 °C (ky=1.0),
      T_fi = 400 * 1.0 * 500 = 200 kN/m, a = 200e3 / (0.85 * 30 * 1000) = 7.84 mm,
      M_fi_Rd = 200e3 * (90 - 7.84/2) = 17.22 kN·m/m.
    """
    deck = CompositeSlabDeck(ribHeight=50.0, pitch=300.0, ribTopWidth=180.0, ribBottomWidth=120.0)
    with _using("eurocodes"):
        r90 = steel_fire.composite_slab_rows(
            deck, 130.0, 30.0, 20e6, "ULS", 1.5, "Project Settings"
        )
        ins90 = _by(r90, "Fire: composite slab thermal insulation (heff)")
        assert ins90["demand"] == pytest.approx(105.0)
        assert ins90["capacity"] == pytest.approx(100.0)
        assert ins90["ok"]

        r120 = steel_fire.composite_slab_rows(
            deck, 130.0, 30.0, 20e6, "ULS", 2.0, "Project Settings"
        )
        ins120 = _by(r120, "Fire: composite slab thermal insulation (heff)")
        assert ins120["capacity"] == pytest.approx(120.0) and not ins120["ok"]

        # Unreinforced R30 vs R60
        r30 = steel_fire.composite_slab_rows(
            deck, 130.0, 30.0, 20e6, "ULS", 0.5, "Project Settings"
        )
        assert _by(r30, "Fire: composite slab load bearing (unreinforced deck)")["ok"]
        r60 = steel_fire.composite_slab_rows(
            deck, 130.0, 30.0, 20e6, "ULS", 1.0, "Project Settings"
        )
        assert not _by(r60, "Fire: composite slab load bearing (unreinforced deck)")["ok"]

        # Reinforced R60 hand check
        r60_reinf = steel_fire.composite_slab_rows(
            deck,
            130.0,
            30.0,
            20e6,
            "ULS",
            1.0,
            "Project Settings",
            bottom_bars_mm2_per_m=400.0,
            bar_axis_mm=40.0,
            bar_fy_mpa=500.0,
        )
        lb = _by(r60_reinf, "Fire: composite slab sagging resistance")
        a = 400.0 * 500.0 / (0.85 * 30.0 * 1000.0)
        m_expected = 400.0 * 500.0 * (90.0 - a / 2.0) / 1e6
        assert lb["demand"] == pytest.approx(0.65 * 20.0, abs=0.02)
        assert lb["capacity"] == pytest.approx(m_expected, abs=0.02)
        assert lb["ok"]

    with _using("aci318-asce7-22"):
        r60_us = steel_fire.composite_slab_rows(
            deck, 130.0, 30.0, 20e6, "ULS", 1.0, "Project Settings"
        )
        assert _by(r60_us, "Fire: composite slab thermal insulation (topping)")["ok"]
        r90_us = steel_fire.composite_slab_rows(
            deck, 130.0, 30.0, 20e6, "ULS", 1.5, "Project Settings"
        )
        assert not _by(r90_us, "Fire: composite slab thermal insulation (topping)")["ok"]


def test_integration_composite_apply_and_add_fire_checks() -> None:
    """composite.apply replaces steel-alone Fire rows with composite fire rows, and
    fire_resistance.add_fire_checks handles composite slabs."""
    s = np.linspace(0, 8.0, 11)
    m = -4 * 300e6 * s * (8.0 - s) / 8.0**2
    z = np.zeros_like(s)
    stations = [Stations("ULS", s, z, m, z, z, z, [f"at {x:.1f}" for x in s])]
    beam_type = Beam(
        id="CB1",
        name="CB1",
        material="S355",
        profile=IShapeProfile(
            overallWidth=200, overallDepth=450, webThickness=9, flangeThickness=14
        ),
        composite=CompositeBeam(
            concrete="C30",
            slabThickness=130,
            deck=None,
            connectors=ShearConnectors(diameter=19, height=100, fu=450),
        ),
    )
    entry = {
        "id": "B1",
        "section": {"notes": []},
        "checks": [
            {
                "name": "Flexure about x (major)",
                "demand": 300.0,
                "capacity": 500.0,
                "utilisation": 0.6,
                "ok": True,
                "flag": False,
                "note": "",
            },
            {
                "name": "Fire: steel temperature against the critical temperature",
                "demand": 700.0,
                "capacity": 550.0,
                "utilisation": 1.27,
                "ok": False,
                "flag": False,
                "note": "",
            },
        ],
    }
    with _using("eurocodes"):
        cp.apply(
            entry,
            "beam",
            beam_type,
            STEEL,
            {"S355": STEEL, "C30": C30},
            stations,
            MemberLengths.simple(8.0),
            ["ULS"],
            fire_ratings={"beam": (1.0, "Project Settings")},
        )
        assert entry["checks"][1]["flag"] is True
        comp_fire = _by(entry["checks"], "Fire: composite beam bending at temperature")
        assert not comp_fire["flag"]

        # Composite slab via add_fire_checks
        slab_type = Slab(
            id="CS1",
            name="CS1",
            material="C30",
            thickness=130.0,
            reinforcement=PlanarReinforcement(
                material="S355",
                cover=30.0,
                bottomX=BarMesh(dia=10.0, spacing=200.0),
                bottomY=BarMesh(dia=10.0, spacing=200.0),
            ),
            compositeDeck=CompositeSlabDeck(
                ribHeight=50.0, pitch=300.0, ribTopWidth=180.0, ribBottomWidth=120.0
            ),
        )
        settings = SimpleNamespace(
            construction=None,
            analysis=SimpleNamespace(
                fireResistance=SimpleNamespace(columns=0.0, beams=0.0, slabs=1.0, walls=0.0)
            ),
        )
        slab_entry = {
            "id": "S1",
            "kind": "slab",
            "type": "CS1",
            "ok": True,
            "utilisation": 0.5,
            "compositeSlab": {"fc": 30.0, "mEd": 15.0},
            "checks": [
                {
                    "name": "Composite slab: sagging bending (plastic)",
                    "demand": 15.0,
                    "capacity": 40.0,
                    "utilisation": 0.375,
                    "ok": True,
                    "flag": False,
                    "combination": "6.10",
                }
            ],
        }
        added = fire_resistance.add_fire_checks([slab_entry], {"CS1": slab_type}, settings)
        assert added == 1
        assert any(
            c["name"] == "Fire: composite slab thermal insulation (heff)"
            for c in slab_entry["checks"]
        )
        assert any(
            c["name"] == "Fire: composite slab sagging resistance" for c in slab_entry["checks"]
        )
