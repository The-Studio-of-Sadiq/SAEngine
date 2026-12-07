"""Time-step AAEM prestress losses and automatic PT slab tendon layout
(saengine.design.prestress, design.check, rpc.handlers).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from saengine.codes import context as code_context
from saengine.codes.registry import load as load_pack
from saengine.design import check as design_check
from saengine.design import prestress, slab
from saengine.library.bim import BuildingModel, ColumnElement, SlabElement
from saengine.library.defaults import (
    default_material_library,
    default_object_library,
)
from saengine.library.settings import default_project_settings
from saengine.library.templates import TEMPLATES
from saengine.rpc import handlers


def test_single_step_aaem_matches_hand_calculation_aci_pack():
    """Exact single-step Trost-Bazant AAEM hand calculation under the aci318-asce7-22 pack.

    Given:
      f'c = 35 MPa, Ec = 4700 sqrt(f'c), b = 4000 mm, h = 250 mm:
        Ac = 4000 * 250 = 1.0e6 mm^2
        Ic = 4000 * 250^3 / 12 = 5.208333333e9 mm^4
        r^2 = Ic / Ac = 5208.333333 mm^2
      e = 85 mm (e^2 = 7225 mm^2) -> 1 + e^2 / r^2 = 1 + 7225 / 5208.333333 = 2.3872
      Aps = 1000 mm^2, Ep = 195000 MPa, fpu = 1860 MPa, fpy = 1674 MPa
      Pi = 1302000 N (fpi = 1302 MPa, fpi / fpy = 0.777778)
      Constant sustained stress at CGS sigma_c = 2.5 MPa (k_p = 0)
      t0 = 7 days, t_f = 10950 days, t_cure = 7 days, RH = 75 %, V/S = 100 mm (h0 = 200 mm)
      chi = 0.8, 1 step, low relaxation.

    Hand calculation:
      1) Concrete strength & modulus at t0 = 7 d (hyperbolic a=4.0, b=0.85):
         share(7) = 7 / (4 + 0.85 * 7) = 7 / 9.95 = 0.703517588
         Ec(7) = 4700 * sqrt(35 * 0.703517588) = 23319.9921 MPa
      2) Creep coefficient phi(10950, 7) (V/S = 100 mm, RH = 75 %, t0 = 7):
         gamma_la = 1.25 * 7^(-0.118) = 0.99374836
         gamma_h  = 1.27 - 0.67 * 0.75 = 0.7675
         gamma_vs = 0.6667 * (1 + 1.13 * exp(-0.0213 * 100)) = 0.75628020
         phi_u    = 2.35 * gamma_la * gamma_h * gamma_vs = 1.35555110
         dt       = 10950 - 7 = 10943 days
         phi      = phi_u * dt^0.6 / (10 + dt^0.6) = 1.30607281
      3) Shrinkage strain delta_eps_sh from t0 = 7 d to t_f = 10950 d (drying from 7 d):
         eps_sh(7) = 0
         gamma_cp(7) = 1.0, gamma_h = 1.40 - 1.02 * 0.75 = 0.635,
         gamma_vs = 1.2 * exp(-0.00472 * 100) = 0.74849987
         eps_shu = 780e-6 * 1.0 * 0.635 * 0.74849987 = 370.7320e-6
         eps_sh(10950) = 370.7320e-6 * 10943 / (35 + 10943) = 369.5499e-6
      4) Reduced intrinsic relaxation (logarithmic divisor = 45, threshold = 0.55, factor = 0.8):
         hours = 10943 * 24 = 262632 h
         df_rel_int = 1302 * (log10(262632) / 45) * (1302/1674 - 0.55) = 35.729436 MPa
         df_rel_red = 0.8 * 35.729436 = 28.583549 MPa
      5) AAEM transformed section denominator:
         Ee = Ec(7) / (1 + 0.8 * 1.30607281) = 11404.2286 MPa
         D  = 1 + (1000 / 1e6) * 2.3872 * (195000 / 11404.2286) = 1.04081856
      6) Loss components:
         df_creep  = (195000 * (2.5 / 23319.9921) * 1.30607281) / D = 26.23564 MPa
         df_shrink = (195000 * 369.5499e-6) / D = 69.23612 MPa
         df_relax  = 28.58355 / D = 27.46257 MPa
         total     = 122.9343 MPa
    """
    pack = load_pack("aci318-asce7-22")
    area = 4000.0 * 250.0
    inertia = 4000.0 * 250.0**3 / 12.0
    e_sq = 85.0**2
    ep = 195_000.0
    fpu = 1860.0
    fpy = 0.9 * fpu
    aps = 1000.0
    p_i = 1302.0 * aps
    fc = 35.0
    t0 = 7.0
    tf = 10950.0
    dt = tf - t0

    ec7 = 4700.0 * math.sqrt(fc * (t0 / (4.0 + 0.85 * t0)))
    gamma_la = 1.25 * t0 ** (-0.118)
    gamma_h_c = 1.27 - 0.67 * 0.75
    gamma_vs_c = 0.6667 * (1.0 + 1.13 * math.exp(-0.0213 * 100.0))
    phi_u = 2.35 * gamma_la * gamma_h_c * gamma_vs_c
    phi = phi_u * (dt**0.6) / (10.0 + dt**0.6)

    gamma_h_s = 1.40 - 1.02 * 0.75
    gamma_vs_s = 1.2 * math.exp(-0.00472 * 100.0)
    eps_sh = 780e-6 * 1.0 * gamma_h_s * gamma_vs_s * (dt / (35.0 + dt))

    f_rel_red = 0.8 * 1302.0 * (math.log10(dt * 24.0) / 45.0) * (1302.0 / fpy - 0.55)
    e_eff = ec7 / (1.0 + 0.8 * phi)
    alpha_p = 1.0 + e_sq / (inertia / area)
    denom = 1.0 + (aps / area) * alpha_p * (ep / e_eff)

    expected_creep = ep * (2.5 / ec7) * phi / denom
    expected_shrink = ep * eps_sh / denom
    expected_relax = f_rel_red / denom

    with code_context.using(pack):
        res = prestress.time_step_long_term_losses(
            ep,
            fpu,
            fpy,
            aps,
            p_i,
            lambda _p: 2.5,
            fc,
            area,
            inertia,
            e_sq,
            t0,
            relative_humidity=75.0,
            volume_surface_ratio=100.0,
            relaxation_class="low",
            curing_days=7.0,
            final_age=tf,
            steps=1,
        )
    assert res.final.creep == pytest.approx(expected_creep, rel=1e-4)
    assert res.final.shrinkage == pytest.approx(expected_shrink, rel=1e-4)
    assert res.final.relaxation == pytest.approx(expected_relax, rel=1e-4)
    assert res.final.total == pytest.approx(
        expected_creep + expected_shrink + expected_relax, rel=1e-4
    )


@pytest.mark.parametrize("pack_id", ["bnbc2020", "aci318-asce7-22", "eurocodes"])
def test_multi_step_aaem_trends_and_staged_stressing(pack_id: str):
    """Multi-step AAEM across all 3 code packs: monotonicity, RH/VS/relaxation sensitivities,
    and staged stressing reducing total loss compared to single early stressing."""
    pack = load_pack(pack_id)
    area = 4000.0 * 250.0
    inertia = 4000.0 * 250.0**3 / 12.0
    e_sq = 60.0**2
    aps = 1000.0
    fpu = 1860.0
    fpy = 0.9 * fpu
    p_i = 0.70 * fpu * aps

    def stress_fn(force: float) -> float:
        return 0.5 + 1.8 * (force / p_i)

    with code_context.using(pack):
        base = prestress.time_step_long_term_losses(
            195_000.0,
            fpu,
            fpy,
            aps,
            p_i,
            stress_fn,
            35.0,
            area,
            inertia,
            e_sq,
            7.0,
            relative_humidity=75.0,
            volume_surface_ratio=100.0,
            relaxation_class="low",
        )
        assert [m.age_days for m in base.milestones] == pytest.approx([28.0, 365.0, 10950.0])
        totals = [m.total for m in base.milestones]
        assert totals == sorted(totals) and totals[0] > 0.0 and totals[-1] > totals[0]
        assert base.final.total == pytest.approx(
            base.final.creep + base.final.shrinkage + base.final.relaxation
        )

        normal = prestress.time_step_long_term_losses(
            195_000.0,
            fpu,
            fpy,
            aps,
            p_i,
            stress_fn,
            35.0,
            area,
            inertia,
            e_sq,
            7.0,
            relative_humidity=75.0,
            volume_surface_ratio=100.0,
            relaxation_class="normal",
        )
        assert normal.final.relaxation > base.final.relaxation

        drier = prestress.time_step_long_term_losses(
            195_000.0,
            fpu,
            fpy,
            aps,
            p_i,
            stress_fn,
            35.0,
            area,
            inertia,
            e_sq,
            7.0,
            relative_humidity=50.0,
            volume_surface_ratio=100.0,
            relaxation_class="low",
        )
        assert drier.final.total > base.final.total

        thinner = prestress.time_step_long_term_losses(
            195_000.0,
            fpu,
            fpy,
            aps,
            p_i,
            stress_fn,
            35.0,
            area,
            inertia,
            e_sq,
            7.0,
            relative_humidity=75.0,
            volume_surface_ratio=60.0,
            relaxation_class="low",
        )
        assert thinner.final.total > base.final.total

        single_early = prestress.time_step_long_term_losses(
            195_000.0,
            fpu,
            fpy,
            aps,
            p_i,
            stress_fn,
            35.0,
            area,
            inertia,
            e_sq,
            3.0,
            relative_humidity=75.0,
            volume_surface_ratio=100.0,
            relaxation_class="low",
        )
        staged = prestress.time_step_long_term_losses(
            195_000.0,
            fpu,
            fpy,
            aps,
            p_i,
            stress_fn,
            35.0,
            area,
            inertia,
            e_sq,
            3.0,
            relative_humidity=75.0,
            volume_surface_ratio=100.0,
            relaxation_class="low",
            stages=[(0.5, 3.0), (0.5, 28.0)],
        )
        assert staged.final.total < single_early.final.total


def test_tendon_design_uses_time_step_loss_when_selected():
    """Verify loss_method='timeStep' replaces lump loss in forces, precompression and checks,
    while default 'lump' stays unchanged and entered longTermLoss overrides both."""
    from saengine.library.bim import SlabTendon

    tendon = SlabTendon(**{**TEMPLATES["SlabTendon"], "transferStrength": 25})
    loads = prestress.StripLoads(0.006, 0.0015, 0.003)
    lump_d = prestress.tendon_design(tendon, 250, 35, 420, loads, 400, 600, 215, 215, True)
    ts_d = prestress.tendon_design(
        tendon,
        250,
        35,
        420,
        loads,
        400,
        600,
        215,
        215,
        True,
        loss_method="timeStep",
        relative_humidity=55.0,
        volume_surface_ratio=90.0,
        relaxation_class="normal",
    )
    assert lump_d.losses is not None and lump_d.time_step is not None
    assert lump_d.forces.long_term == pytest.approx(lump_d.losses.total)
    assert ts_d.forces.long_term == pytest.approx(ts_d.time_step.final.total)
    assert ts_d.forces.long_term != pytest.approx(lump_d.forces.long_term)
    assert ts_d.precompression == pytest.approx(
        float(ts_d.forces.effective.mean()) / (4000.0 * 250.0)
    )
    entered = prestress.tendon_design(
        SlabTendon(**{**TEMPLATES["SlabTendon"], "longTermLoss": 140.0}),
        250,
        35,
        420,
        loads,
        400,
        600,
        215,
        215,
        True,
        loss_method="timeStep",
    )
    assert entered.forces.long_term == pytest.approx(140.0)
    assert entered.time_step is None


def test_automatic_tendon_layout_hand_calculation_and_model_roundtrip(tmp_path: Path):
    """Hand-calculated 2x2 bay flat plate (16 m x 12 m, h = 250 mm, cover = 25 mm).

    Geometry:
      Slab S1: [0, 16000] x [0, 12000] mm, h = 250 mm, self-weight = 0.006 MPa (6 kN/m^2).
      Columns on 3x3 grid: x in {0, 8000, 16000}, y in {0, 6000, 12000}.
      Max span in X = 8000 mm >= max span in Y = 6000 mm -> banded along X, distributed along Y.

    Hand calculation (outer layer = banded along X, duct = 16 mm, cover = 25 mm):
      y_low = 25 + 16/2 = 33 mm
      y_top = 250 - 25 - 16/2 = 217 mm
      y_mid = 250 / 2 = 125 mm (end anchorage at CGC)
      Low point fraction alpha in span [0, 8000]:
        d1 = 125 - 33 = 92 mm, d2 = 217 - 33 = 184 mm
        alpha = sqrt(92) / (sqrt(92) + sqrt(184)) = 1 / (1 + sqrt(2)) = 0.41421356
        chord at x_low = 125 + alpha * (217 - 125) = 163.1076 mm
        drape a = 163.1076 - 33 = 130.1076 mm
      Edge band strip width (y = 0, tributary [0, 3000]): b = 3000 mm
      Balanced load (80 % of self-weight): w_bal = 0.80 * 0.006 * 3000 = 14.4 N/mm (= kN/m)
      Force required for load balancing:
        P_bal = w_bal * L^2 / (8 * a) = 14.4 * 8000^2 / (8 * 130.1076) = 885.42 kN
      Target precompression force (1.4 MPa):
        P_fpc = 1.4 * 3000 * 250 = 1050.0 kN  (governs over 885.42 kN)
      For interior band strip (y = 6000, tributary [3000, 9000]): b = 6000 mm:
        w_bal = 28.8 kN/m -> P_bal = 1770.8 kN, P_fpc = 1.4 * 6000 * 250 = 2100.0 kN
      All spans have fpc in [0.9, 2.1] MPa and pass.
    """
    outline = [(0.0, 0.0), (16000.0, 0.0), (16000.0, 12000.0), (0.0, 12000.0)]
    cols = [
        SimpleNamespace(id=f"C{i}{j}", centre=(float(x), float(y)), c1=400.0, c2=400.0, angle=0.0)
        for i, x in enumerate((0, 8000, 16000))
        for j, y in enumerate((0, 6000, 12000))
    ]
    proposal = prestress.propose_tendon_layout(
        "S1",
        outline,
        slab.plan_axes(),
        250.0,
        35.0,
        0.006,
        cols,
        balanced_share=80.0,
        target_precompression=1.4,
        cover=25.0,
    )
    assert proposal.banded_direction == "X"
    assert len(proposal.tendons) == 4  # 3 banded along X (y=0,6000,12000) + 1 distributed along Y
    banded = [t for t in proposal.tendons if t.layout == "banded"]
    dist = [t for t in proposal.tendons if t.layout == "distributed"]
    assert len(banded) == 3 and len(dist) == 1
    assert [t.width for t in banded] == pytest.approx([3000.0, 6000.0, 3000.0])
    assert dist[0].width == pytest.approx(16000.0)
    # Distributed tendon spacing <= min(8h, 1500) = 1500 mm.
    assert dist[0].width / dist[0].count <= 1500.0

    # Check hand-calculated drape a = 130.1 mm and governing force for edge band.
    edge_span = next(s for s in proposal.spans if s.group == banded[0].id and s.span_index == 1)
    assert edge_span.drape == pytest.approx(130.1, abs=0.2)
    assert edge_span.force_req / 1e3 == pytest.approx(1050.0, abs=1.0)
    assert all(0.9 <= s.precompression <= 2.1 and s.ok for s in proposal.spans)

    # Check precompression out-of-range detection (> 2.1 MPa).
    heavy = prestress.propose_tendon_layout(
        "S1",
        outline,
        slab.plan_axes(),
        250.0,
        35.0,
        0.006,
        cols,
        balanced_share=80.0,
        target_precompression=2.5,
        cover=25.0,
    )
    assert not all(s.ok for s in heavy.spans)

    # Full BuildingModel + design_check.tendon_designs + RPC round-trip.
    from saengine.library.objects import Column, Slab

    mats_lib = default_material_library()
    objs_lib = default_object_library()
    slab_type = next(o for o in objs_lib.objects if isinstance(o, Slab))
    col_type = next(o for o in objs_lib.objects if isinstance(o, Column))
    s250 = slab_type.model_copy(update={"id": "S250", "thickness": 250.0, "system": "flat"})
    objs_lib = objs_lib.model_copy(update={"objects": [*objs_lib.objects, s250]})
    elements: list[SlabElement | ColumnElement] = [
        SlabElement(id="S1", type="S250", elevation=3000.0, boundary=outline),
        *[
            ColumnElement(
                id=c.id,
                type=col_type.id,
                position=[c.centre[0], c.centre[1]],
                bottom=0.0,
                top=3000.0,
            )
            for c in cols
        ],
    ]
    bim = BuildingModel(stories=[], elements=elements)
    settings = default_project_settings()
    (tmp_path / "02 Project Settings").mkdir(parents=True)
    (tmp_path / "03 Materials").mkdir(parents=True)
    (tmp_path / "04 Objects").mkdir(parents=True)
    (tmp_path / "06 BIM").mkdir(parents=True)
    (tmp_path / "08 FEM").mkdir(parents=True)
    (tmp_path / "02 Project Settings/project-settings.json").write_text(
        json.dumps(settings.model_dump(mode="json", by_alias=True, exclude_none=True)),
        encoding="utf-8",
    )
    (tmp_path / "03 Materials/materials.json").write_text(
        json.dumps(mats_lib.model_dump(mode="json", by_alias=True, exclude_none=True)),
        encoding="utf-8",
    )
    (tmp_path / "04 Objects/objects.json").write_text(
        json.dumps(objs_lib.model_dump(mode="json", by_alias=True, exclude_none=True)),
        encoding="utf-8",
    )
    (tmp_path / "06 BIM/bim.json").write_text(
        json.dumps(bim.model_dump(mode="json", by_alias=True, exclude_none=True)),
        encoding="utf-8",
    )
    model_path = str(tmp_path / "08 FEM/model.osmodel")

    rpc_prop = handlers.pt_propose_layout(model_path, "S1", 80.0, 1.4, 25.0)
    assert "error" not in rpc_prop and rpc_prop["groups"] == 4
    rpc_applied = handlers.pt_apply_layout(model_path, "S1", rpc_prop["tendons"])
    assert "error" not in rpc_applied and rpc_applied["count"] == 4
    (tmp_path / "06 BIM/bim.json").write_text(rpc_applied["bimText"], encoding="utf-8")

    rpc_settings = handlers.pt_update_settings(
        model_path,
        loss_method="timeStep",
        relative_humidity=70.0,
        volume_surface_ratio=125.0,
        relaxation_class="normal",
    )
    assert "error" not in rpc_settings
    assert rpc_settings["prestress"]["lossMethod"] == "timeStep"

    bim_after = BuildingModel.model_validate_json(rpc_applied["bimText"])
    settings_after = type(settings).model_validate_json(rpc_settings["settingsText"])
    types_map = {o.id: o for o in objs_lib.objects}
    mats_map = {m.id: m for m in mats_lib.materials}
    designs, notes = design_check.tendon_designs(bim_after, types_map, mats_map, settings_after)
    assert len(designs) == 4, notes
    assert all(row["design"].time_step is not None for row in designs)
    assert all(
        row["design"].forces.long_term == pytest.approx(row["design"].time_step.final.total)
        for row in designs
    )
