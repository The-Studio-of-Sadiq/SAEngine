"""Known-answer tests for pile group interaction factors and piled rafts (PDR).

Every test documents the hand calculation and expected values from the Randolph & Wroth (1978),
Poulos & Davis (1980), Gazetas (1991), and Randolph (1994) / Poulos (2001) formulas using the
active code pack's parameters.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from test_substructure_piles import CLAY_ON_SAND

from saengine.codes import registry
from saengine.library.settings import default_project_settings
from saengine.rpc import handlers
from saengine.substructure import pile_settlement, raft


@pytest.mark.parametrize("pack_id", ["bnbc2020", "aci318-asce7-22", "eurocodes"])
def test_code_packs_supply_interaction_and_piled_raft_parameters(pack_id: str) -> None:
    """All three target packs supply interaction and piled-raft parameters with no code leakage."""
    pack = registry.load(pack_id)
    assert not pack.broken
    found = pack.table("foundations")
    ir = found.piles.settlement.interaction
    pr = found.piles.piledRaft
    assert ir is not None and pr is not None
    assert (ir.poissonRatio, ir.homogeneityFactor, ir.rmFactor) == pytest.approx((0.3, 0.75, 2.5))
    assert (pr.defaultInteractionFactor, pr.raftPoissonRatio) == pytest.approx((0.8, 0.3))
    assert "piles.settlement.interaction" in found.sources
    assert "piles.piledRaft" in found.sources
    if pack_id != "bnbc2020":
        assert "BNBC" not in found.sources["piles.settlement.interaction"]
        assert "BNBC" not in found.sources["piles.piledRaft"]


def test_two_pile_interaction_hand_calculation() -> None:
    """Two-pile rigid/flexible group hand calculation.

    Inputs: D = 0.6 m (r0 = 0.3 m), L = 18.0 m, Es = 30 MPa, Ep = 25000 MPa, spacing s = 1.8 m,
    total load P = 1600 kN (800 kN per pile), pack defaults (ν = 0.3, ρ = 0.75, rmFactor = 2.5,
    η = 1.0).

    Hand calculation:
    - GL = Es / (2 (1 + ν)) = 30 / (2 * 1.3) = 11.5384615 MPa = 11538.4615 kPa
    - rm = 2.5 * 18.0 * 0.75 * (1 - 0.3) = 23.625 m
    - ζ = ln(23.625 / 0.3) = ln(78.75) = 4.36627834
    - λ = 25000 / 11.5384615 = 2166.66667
    - μL = sqrt(2 / (4.36627834 * 2166.66667)) * (18.0 / 0.3) = 0.01453953 * 60 = 0.8723720
    - tanh(μL)/μL = 0.70257298 / 0.8723720 = 0.8053594
    - num = 4 / 0.7 + (2 * π * 0.75 / 4.36627834) * 0.8053594 * 60 = 5.7142857 + 52.1553655 = 57.8696512
    - den = 1 + (4 / (π * 2166.66667 * 0.7)) * 0.8053594 * 60 = 1 + 0.0405600 = 1.0405600
    - K1 = 11538.4615 * 0.3 * (57.8696512 / 1.0405600) = 192507.26 kN/m (s1 = 5.194609e-6 m/kN)
    - α(1.8) = ln(23.625 / 1.8) / ln(23.625 / 0.3) = ln(13.125) / ln(78.75) = 2.5745187 / 4.3662783 = 0.5896369
    - w_single(800 kN) = 800 * s1 * 1000 = 4.15569 mm
    - w_group = (1 + α) * w_single = 1.5896369 * 4.15569 = 6.6060 mm
    - Rs = 1 + α = 1.5896, efficiency ηw = 1 / 1.5896369 = 0.6291
    """
    single = pile_settlement.randolph_wroth_single(0.6, 18.0, 30.0, 25000.0)
    r0 = 0.3
    rm = 2.5 * 18.0 * 0.75 * 0.7
    gl_mpa = 30.0 / 2.6
    zeta = math.log(rm / r0)
    lam = 25000.0 / gl_mpa
    mu_l = math.sqrt(2.0 / (zeta * lam)) * (18.0 / r0)
    t = math.tanh(mu_l) / mu_l
    k1_expected = (
        gl_mpa
        * 1000.0
        * r0
        * (4.0 / 0.7 + 2.0 * math.pi * 0.75 / zeta * t * 60.0)
        / (1.0 + 4.0 / (math.pi * lam * 0.7) * t * 60.0)
    )
    assert single["rm_m"] == pytest.approx(rm, rel=1e-6)
    assert single["k1_kn_m"] == pytest.approx(k1_expected, rel=1e-6)

    alpha_expected = math.log(rm / 1.8) / math.log(rm / r0)
    assert pile_settlement.interaction_factor(1.8, r0, rm) == pytest.approx(
        alpha_expected, rel=1e-6
    )
    assert pile_settlement.interaction_factor(rm + 1.0, r0, rm) == 0.0
    assert pile_settlement.interaction_factor(0.3, r0, rm) == 1.0

    res = pile_settlement.pile_group_interaction(
        [(-0.9, 0.0), (0.9, 0.0)],
        0.6,
        18.0,
        1600.0,
        30.0,
        cap_stiffness="rigid",
        pile_modulus_mpa=25000.0,
    )
    w_expected_mm = (1.0 + alpha_expected) * (800.0 / k1_expected) * 1000.0
    assert res["maxSettlementMm"] == pytest.approx(w_expected_mm, abs=0.01)
    assert res["differentialMm"] == pytest.approx(0.0, abs=1e-6)
    assert res["settlementRatioRs"] == pytest.approx(1.0 + alpha_expected, rel=1e-3)
    assert res["groupEfficiency"] == pytest.approx(1.0 / (1.0 + alpha_expected), rel=1e-3)
    assert res["piles"][0]["loadKn"] == pytest.approx(800.0, abs=0.05)
    assert res["piles"][1]["loadKn"] == pytest.approx(800.0, abs=0.05)
    assert res["ok"] is True


def test_3x3_group_rigid_vs_flexible_cap_and_moment_tilt() -> None:
    """3x3 group behaviour:
    - Rigid cap without moment: equal settlement on all 9 piles, corner load > edge load > centre load.
    - Rigid cap with My = 900 kN·m: linear tilt across X, outer +X piles carry more load.
    - Flexible cap without moment: equal load (500 kN each), centre pile settles most (dishing).
    """
    s = 2.4
    coords = [(ix * s, iy * s) for ix in (-1, 0, 1) for iy in (-1, 0, 1)]

    rigid = pile_settlement.pile_group_interaction(
        coords, 0.6, 18.0, 4500.0, 30.0, cap_stiffness="rigid"
    )
    assert rigid["differentialMm"] == pytest.approx(0.0, abs=1e-4)
    assert rigid["loadShare"]["cornerToCentreRatio"] > 1.2
    corners = [p for p in rigid["piles"] if p["role"] == "corner"]
    edges = [p for p in rigid["piles"] if p["role"] == "edge"]
    centre = [p for p in rigid["piles"] if p["role"] == "interior"]
    assert len(corners) == 4 and len(edges) == 4 and len(centre) == 1
    assert corners[0]["loadKn"] > edges[0]["loadKn"] > centre[0]["loadKn"]
    assert sum(p["loadKn"] for p in rigid["piles"]) == pytest.approx(4500.0, abs=0.2)

    tilted = pile_settlement.pile_group_interaction(
        coords, 0.6, 18.0, 4500.0, 30.0, cap_stiffness="rigid", my_knm=900.0
    )
    assert tilted["differentialMm"] > 0.0
    assert tilted["capTiltPerMille"] > 0.0
    plus_x = [p["settlementMm"] for p in tilted["piles"] if p["xM"] > 0.5]
    minus_x = [p["settlementMm"] for p in tilted["piles"] if p["xM"] < -0.5]
    assert min(plus_x) > max(minus_x)
    # Check moment equilibrium sum(P_i * dx_i) = My = 900 kN·m
    moment_x = sum(p["loadKn"] * p["xM"] for p in tilted["piles"])
    assert moment_x == pytest.approx(900.0, abs=0.5)

    flex = pile_settlement.pile_group_interaction(
        coords, 0.6, 18.0, 4500.0, 30.0, cap_stiffness="flexible"
    )
    assert all(p["loadKn"] == pytest.approx(500.0, abs=0.05) for p in flex["piles"])
    flex_corners = [p for p in flex["piles"] if p["role"] == "corner"]
    flex_centre = [p for p in flex["piles"] if p["role"] == "interior"]
    assert flex_centre[0]["settlementMm"] > flex_corners[0]["settlementMm"]
    assert flex["differentialMm"] > 0.0
    assert len(flex["checks"]) == 3


def test_piled_raft_pdr_trilinear_hand_calculation() -> None:
    """Piled raft (PDR) hand calculation across Stage 1 (elastic) and Stage 2 (pile yield).

    Setup: 12 m × 15 m raft (Ar = 180 m²), t = 0.8 m, Es = 30 MPa, Ec = 25000 MPa,
    16 piles (4 × 4 at 3.0 m c/c, D = 0.6 m, L = 18.0 m), Qult_pile = 1500 kN, Qa_pile = 600 kN,
    raft qa = 150 kPa, raft qult = 450 kPa, spring_model = "elastic".

    Hand calculation:
    - Raft stiffness (Gazetas 1991, νs = 0.3):
      Gs = 30000 / (2 * 1.3) = 11538.4615 kPa
      Kr = (11538.4615 * 15 / 0.7) * (0.73 + 1.54 * (12/15)^0.75)
         = 247252.747 * (0.73 + 1.54 * 0.845897) = 247252.747 * 2.03268 = 502586 kN/m
    - Equivalent radius per pile: rc = sqrt(180 / (π * 16)) = 1.89235 m
      rm = 2.5 * 18 * 0.75 * 0.7 = 23.625 m, r0 = 0.3 m
      αrp = 1 - ln(1.89235 / 0.3) / ln(23.625 / 0.3) = 1 - 1.84180 / 4.36628 = 0.57818
    - Group stiffness Kp from pile_group_interaction (rigid, 4×4, 3.0 m c/c)
    - Kpr = (Kp + Kr (1 - 2 αrp)) / (1 - αrp² Kr / Kp)
    - Pr/Pt = Kr (1 - αrp) / (Kp + Kr (1 - 2 αrp))  (Randolph 1994, consistent with Kpr)
    - Pile group ultimate Ppu = 16 * 1500 = 24000 kN; Raft ultimate Pru = 450 * 180 = 81000 kN
    - Yield transition P1 = Ppu / (1 - Pr/Pt)
    - In Stage 1 (Pt = 18000 kN <= P1): w = Pt / Kpr, Pp = Pt * (1 - Pr/Pt), Pr = Pt * (Pr/Pt)
    - In Stage 2 (Pt = P1 + 5000 kN): Pp = Ppu = 24000 kN, Pr = Pt - Ppu, w = P1/Kpr + (Pt - P1)/Kr
    """
    coords = [(ix * 3.0 - 4.5, iy * 3.0 - 4.5) for ix in range(4) for iy in range(4)]
    grp = pile_settlement.pile_group_interaction(coords, 0.6, 18.0, 18000.0, 30.0)
    kp = grp["groupStiffnessKnPerMm"] * 1000.0

    gs = 30000.0 / 2.6
    kr = (gs * 15.0 / 0.7) * (0.73 + 1.54 * (12.0 / 15.0) ** 0.75)
    rc = math.sqrt(180.0 / (math.pi * 16.0))
    rm = 23.625
    alpha_rp = 1.0 - math.log(rc / 0.3) / math.log(rm / 0.3)
    kpr = (kp + kr * (1.0 - 2.0 * alpha_rp)) / (1.0 - (alpha_rp**2) * (kr / kp))
    raft_share = (kr * (1.0 - alpha_rp)) / (kp + kr * (1.0 - 2.0 * alpha_rp))
    pile_share = 1.0 - raft_share

    s1 = raft.piled_raft_pdr(
        12.0,
        15.0,
        0.8,
        18000.0,
        coords,
        0.6,
        18.0,
        30.0,
        pile_qult_kn=1500.0,
        pile_qa_kn=600.0,
        raft_qa_kpa=150.0,
        raft_qult_kpa=450.0,
        spring_model="elastic",
    )
    assert s1["stage"] == "elastic"
    assert s1["krKnPerM"] == pytest.approx(kr, rel=1e-3)
    assert s1["alphaRp"] == pytest.approx(alpha_rp, rel=1e-3)
    assert s1["kprKnPerM"] == pytest.approx(kpr, rel=1e-3)
    assert s1["pileSharePct"] == pytest.approx(pile_share * 100.0, abs=0.05)
    assert s1["settlementMm"] == pytest.approx(18000.0 / kpr * 1000.0, abs=0.05)
    assert s1["pileLoadKn"] + s1["raftLoadKn"] == pytest.approx(18000.0, abs=0.2)

    # Compare loadTransfer spring model (Kp scaled by 0.85 -> slightly softer Kpr, higher raft share)
    s1_lt = raft.piled_raft_pdr(
        12.0,
        15.0,
        0.8,
        18000.0,
        coords,
        0.6,
        18.0,
        30.0,
        pile_qult_kn=1500.0,
        pile_qa_kn=600.0,
        raft_qa_kpa=150.0,
        raft_qult_kpa=450.0,
        spring_model="loadTransfer",
    )
    assert s1_lt["kpKnPerM"] == pytest.approx(0.85 * kp, rel=1e-3)
    assert s1_lt["raftSharePct"] > s1["raftSharePct"]
    assert s1_lt["settlementMm"] > s1["settlementMm"]

    # Stage 2: piles yielded (Pt = P1 + 5000 kN)
    p1 = 24000.0 / pile_share
    pt_stage2 = p1 + 5000.0
    s2 = raft.piled_raft_pdr(
        12.0,
        15.0,
        0.8,
        pt_stage2,
        coords,
        0.6,
        18.0,
        30.0,
        pile_qult_kn=1500.0,
        pile_qa_kn=600.0,
        raft_qa_kpa=150.0,
        raft_qult_kpa=450.0,
        spring_model="elastic",
    )
    w_stage2_expected = (p1 / kpr + 5000.0 / kr) * 1000.0
    assert s2["stage"] == "pileYield"
    assert s2["pileLoadKn"] == pytest.approx(24000.0, abs=0.5)
    assert s2["raftLoadKn"] == pytest.approx(pt_stage2 - 24000.0, abs=0.5)
    assert s2["settlementMm"] == pytest.approx(w_stage2_expected, abs=0.05)


def test_rpc_handlers_with_soil_report_and_pack(tmp_path: Path) -> None:
    """RPC handlers resolve boreholes and respect active code pack limits."""
    soil_dir = tmp_path / "01 Soil Report"
    soil_dir.mkdir(parents=True)
    (soil_dir / "soil-report.json").write_text(
        json.dumps({"boreholes": [CLAY_ON_SAND], "design": {"hammerEnergy": 60}}),
        encoding="utf-8",
    )
    settings_dir = tmp_path / "02 Project Settings"
    settings_dir.mkdir(parents=True)
    settings = default_project_settings(code_pack="eurocodes")
    (settings_dir / "project-settings.json").write_text(
        settings.model_dump_json(by_alias=True, exclude_none=True),
        encoding="utf-8",
    )

    pgi = handlers.substructure_pile_group_interaction(
        str(tmp_path),
        nx=2,
        ny=2,
        spacing_mm=1800.0,
        total_load_kn=2400.0,
        soil_modulus_mpa=25.0,
    )
    assert pgi["problems"] == []
    assert pgi["borehole"] == "BH-1"
    assert pgi["pileCount"] == 4
    assert len(pgi["checks"]) == 3
    assert all("BNBC" not in c["note"] for c in pgi["checks"])

    pr = handlers.substructure_piled_raft(
        str(tmp_path),
        raft_b_m=10.0,
        raft_l_m=12.0,
        total_load_kn=12000.0,
        nx=3,
        ny=3,
        spacing_mm=3000.0,
        soil_modulus_mpa=25.0,
    )
    assert pr["problems"] == []
    assert pr["borehole"] == "BH-1"
    assert pr["pileCount"] == 9
    assert len(pr["checks"]) == 6
    assert all("BNBC" not in c["note"] for c in pr["checks"])
