"""Memory scaling and exactness regression tests for factored CombinedForces (#407)."""

from __future__ import annotations

import gc
import io
import json
import sys
import tracemalloc
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from test_design import frame  # noqa: F401 - analysed one-bay frame fixture

from saengine.design import check as check_mod
from saengine.design import design_report, design_required, face_forces, live_reduction, member_pool
from saengine.design.check import _Piece
from saengine.design.combined_forces import (
    CaseTable,
    CombinedForces,
    RsTable,
    WeightPlan,
    build_case_tables,
)
from saengine.fem.combinations import DesignCombination, sign_patterns


def _assert_sequences_close(got: Any, ref: list[np.ndarray]) -> None:
    assert len(got) == len(ref)
    for a, b in zip(got, ref, strict=True):
        np.testing.assert_allclose(a, b, rtol=1e-12, atol=1e-12)
        assert not a.flags.writeable
    if len(ref) > 0:
        np.testing.assert_allclose(got[-1], ref[-1], rtol=1e-12, atol=1e-12)
        _assert_list = got[1:4]
        assert len(_assert_list) == len(ref[1:4])
        for a, b in zip(_assert_list, ref[1:4], strict=True):
            np.testing.assert_allclose(a, b, rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(got.stacked(), np.stack(ref), rtol=1e-12, atol=1e-12)
        sub_idx = [0, len(ref) - 1]
        np.testing.assert_allclose(
            got.stacked(sub_idx), np.stack([ref[i] for i in sub_idx]), rtol=1e-12, atol=1e-12
        )


def test_combined_forces_matches_eager_arithmetic() -> None:
    rng = np.random.default_rng(42)
    cases = ("D", "SD", "L", "Lr", "WX")
    n_el, n_cases, n_stations = 4, len(cases), 11
    raw = rng.normal(size=(n_el, n_cases, n_stations, 6))
    table = CaseTable(raw, cases)

    factors_of = [
        {"D": 1.4, "SD": 1.4},
        {"D": 1.2, "SD": 1.2, "L": 1.6, "Lr": 0.5},
        {"D": 1.2, "SD": 1.2, "L": 1.0, "WX": 1.6},
        {"D": 0.9, "SD": 0.9, "WX": -1.0},
        {},
    ]
    live_factors = [{"L": f.get("L", 0.0)} if "L" in f else {} for f in factors_of]
    sway_factors = [{"WX": f["WX"]} if "WX" in f else {} for f in factors_of]

    plan_f = WeightPlan.from_factors(cases, factors_of)
    plan_l = WeightPlan.from_factors(cases, live_factors)
    plan_s = WeightPlan.from_factors(cases, sway_factors)

    row = 2
    cf_f = CombinedForces(table, row, plan_f)
    cf_l = CombinedForces(table, row, plan_l)
    cf_s = CombinedForces(table, row, plan_s)

    ref_f = [
        sum((f * raw[row, cases.index(c)] for c, f in facs.items()), np.zeros((n_stations, 6)))
        for facs in factors_of
    ]
    ref_l = [
        sum((f * raw[row, cases.index(c)] for c, f in facs.items()), np.zeros((n_stations, 6)))
        for facs in live_factors
    ]
    ref_s = [
        sum((f * raw[row, cases.index(c)] for c, f in facs.items()), np.zeros((n_stations, 6)))
        for facs in sway_factors
    ]
    _assert_sequences_close(cf_f, ref_f)
    _assert_sequences_close(cf_l, ref_l)
    _assert_sequences_close(cf_s, ref_s)

    # Zeroed combinations.
    cf_z = cf_f.with_zeroed([1, 3])
    ref_z = [np.zeros((n_stations, 6)) if i in (1, 3) else a.copy() for i, a in enumerate(ref_f)]
    _assert_sequences_close(cf_z, ref_z)

    # RS expansion + shorter subtraction (like live_reduction after RS expansion).
    rs_parts = ("RX", "RY")
    rs_raw = np.abs(rng.normal(size=(n_el, len(rs_parts), n_stations, 6)))
    rs_table = RsTable(rs_raw, rs_parts)
    patterns = sign_patterns("frame", "corners")
    rs_comb = DesignCombination(
        name="1.2D+L+E", factors={"D": 1.2, "L": 1.0}, envelope={"RX": 1.0, "RY": 0.3}
    )
    plan_entries: list[tuple[int, Any, int]] = [(0, None, 0), (1, None, 0)]
    for p_idx in range(len(patterns)):
        plan_entries.append((2, rs_comb, p_idx))
    exp_plan_f = WeightPlan.expand_rs(plan_f, plan_entries, rs_parts, patterns, True, n_cases, 6)
    exp_plan_s = WeightPlan.expand_rs(plan_s, plan_entries, rs_parts, patterns, True, n_cases, 6)

    cf_rs = CombinedForces(table, row, exp_plan_f, rs_table, row)
    cf_rs_s = CombinedForces(table, row, exp_plan_s, rs_table, row)
    env_arr = 1.0 * rs_raw[row, 0] + 0.3 * rs_raw[row, 1]
    ref_rs = []
    ref_rs_s = []
    for idx, comb, p_idx in plan_entries:
        if comb is None:
            ref_rs.append(ref_f[idx])
            ref_rs_s.append(ref_s[idx])
        else:
            e = patterns[p_idx][1] * env_arr
            ref_rs.append(ref_f[idx] + e)
            ref_rs_s.append(ref_s[idx] + e)
    _assert_sequences_close(cf_rs, ref_rs)

    # Shorter subtraction (live has 5 combos, cf_rs has 10 combos).
    cf_red = cf_rs.with_subtracted(cf_l, 0.35)
    ref_red = [a - 0.35 * ref_l[i] if i < len(ref_l) else a.copy() for i, a in enumerate(ref_rs)]
    _assert_sequences_close(cf_red, ref_red)

    # Seismic grade scaling with sway_add + shorter subtraction.
    mask = np.array([i >= 2 for i in range(len(cf_red))], dtype=bool)
    gamma = np.array([1.15, 1.15, 1.15, 1.0, 1.15, 1.15])
    eta = np.array([1.0, 1.25, 1.25, 1.0, 1.25, 1.25])
    cf_graded = cf_rs.with_grade(mask, gamma, (cf_rs_s, (eta - 1.0) * gamma)).with_subtracted(
        cf_l, 0.35
    )
    ref_graded = []
    for i, a in enumerate(ref_rs):
        val = (a + (eta - 1.0) * ref_rs_s[i]) * gamma if mask[i] else a.copy()
        if i < len(ref_l):
            val = val - 0.35 * ref_l[i]
        ref_graded.append(val)
    _assert_sequences_close(cf_graded, ref_graded)


def test_face_forces_factored_matches_eager() -> None:
    rng = np.random.default_rng(11)
    cases = ("D", "L", "EX")
    by_case = {
        c: {
            1: rng.normal(size=(11, 6)),
            2: rng.normal(size=(11, 6)),
        }
        for c in cases
    }
    tables, fallback = build_case_tables(by_case, [1, 2])
    assert not fallback

    factors_of = [
        {"D": 1.4},
        {"D": 1.2, "L": 1.6},
        {"D": 1.2, "L": 1.0, "EX": 1.0},
    ]
    sway_factors = [{}, {}, {"EX": 1.0}]
    sus_factors = [{"D": 1.4}, {"D": 1.2}, {"D": 1.2}]
    live_factors = [{}, {"L": 1.6}, {"L": 1.0}]

    plan_f = WeightPlan.from_factors(cases, factors_of)
    plan_sw = WeightPlan.from_factors(cases, sway_factors)
    plan_su = WeightPlan.from_factors(cases, sus_factors)
    plan_lv = WeightPlan.from_factors(cases, live_factors)

    rs_parts = ("RX",)
    rs_data = np.abs(rng.normal(size=(2, 1, 11, 6)))
    rs_table = RsTable(rs_data, rs_parts)
    patterns = sign_patterns("frame", "corners")
    rs_comb = DesignCombination(name="1.2D+L+E", factors={"D": 1.2, "L": 1.0}, envelope={"RX": 1.0})
    entries: list[tuple[int, Any, int]] = [(0, None, 0), (1, None, 0)] + [
        (2, rs_comb, k) for k in range(len(patterns))
    ]
    exp_f = WeightPlan.expand_rs(plan_f, entries, rs_parts, patterns, True, len(cases), 6)
    exp_sw = WeightPlan.expand_rs(plan_sw, entries, rs_parts, patterns, True, len(cases), 6)
    exp_su = WeightPlan.expand_rs(plan_su, entries, rs_parts, patterns, False, len(cases), 6)

    def make_factored() -> list[_Piece]:
        out = []
        for idx, name in enumerate(("B1#1", "B1#2")):
            eid = idx + 1
            tbl, row = tables[eid]
            out.append(
                _Piece(
                    name=name,
                    id=eid,
                    length=3.0,
                    depth_along_z=True,
                    axes=np.eye(3),
                    forces=CombinedForces(tbl, row, exp_f, rs_table, idx),
                    start=np.array([idx * 3.0, 0.0, 3.0]),
                    end=np.array([(idx + 1) * 3.0, 0.0, 3.0]),
                    sway=CombinedForces(tbl, row, exp_sw, rs_table, idx),
                    sustained=CombinedForces(tbl, row, exp_su),
                    live=CombinedForces(tbl, row, plan_lv),
                )
            )
        return out

    factored_pieces = live_reduction.reduced(make_factored(), 0.72)
    eager_pieces = [
        _Piece(
            name=p.name,
            id=p.id,
            length=p.length,
            depth_along_z=p.depth_along_z,
            axes=p.axes,
            forces=[a.copy() for a in p.forces],
            start=p.start,
            end=p.end,
            sway=[a.copy() for a in p.sway] if p.sway is not None else None,
            sustained=[a.copy() for a in p.sustained] if p.sustained is not None else None,
            live=[a.copy() for a in p.live] if p.live is not None else None,
        )
        for p in factored_pieces
    ]

    project = {
        "elements": [
            {
                "id": 1,
                "faceOffsets": {"i": 250.0, "j": 0.0},
                "joint_offsets": [0.15, 0, 0, 0, 0, 0],
            },
            {
                "id": 2,
                "faceOffsets": {"i": 0.0, "j": 300.0},
                "joint_offsets": [0, 0, 0, -0.15, 0, 0],
            },
        ]
    }
    faced_fast = face_forces.at_faces(factored_pieces, project, shear_depth=0.4)
    faced_ref = face_forces.at_faces(eager_pieces, project, shear_depth=0.4)

    for pf, pr in zip(faced_fast.pieces, faced_ref.pieces, strict=True):
        assert pf.face_labels == pr.face_labels  # type: ignore[attr-defined]
        assert isinstance(pf.forces, CombinedForces)
        assert isinstance(pf.sway, CombinedForces)
        assert isinstance(pf.sustained, CombinedForces)
        for attr in ("forces", "sway", "sustained"):
            got = getattr(pf, attr)
            ref = getattr(pr, attr)
            assert len(got) == len(ref)
            for a, b in zip(got, ref, strict=True):
                np.testing.assert_allclose(a, b, rtol=1e-12, atol=1e-12)


@pytest.mark.skipif(sys.platform != "win32", reason="member_pool shared memory runs on Windows")
def test_member_pool_shares_combined_forces_and_refs() -> None:
    rng = np.random.default_rng(9)
    n_pieces, n_cases, n_combos = 60, 20, 200
    cases = tuple(f"C{i}" for i in range(n_cases))
    table = CaseTable(rng.normal(size=(n_pieces, n_cases, 11, 6)), cases)
    rs_table = RsTable(np.abs(rng.normal(size=(n_pieces, 2, 11, 6))), ("RX", "RY"))
    factors = [{cases[i % n_cases]: 1.2, cases[(i + 1) % n_cases]: 0.8} for i in range(n_combos)]
    plan = WeightPlan.from_factors(cases, factors)
    live_plan = WeightPlan.from_factors(cases, [{cases[0]: 1.0} for _ in range(n_combos)])

    pieces = {
        f"M{k}": [
            _Piece(
                name=f"M{k}",
                id=k + 1,
                length=4.0,
                depth_along_z=True,
                axes=np.eye(3),
                forces=CombinedForces(table, k, plan, rs_table, k),
                live=CombinedForces(table, k, live_plan),
            )
        ]
        for k in range(n_pieces)
    }
    run = SimpleNamespace(
        pieces=pieces,
        types={},
        mats={},
        members=[(f"M{k}", "T1", object()) for k in range(n_pieces)],
    )
    block = member_pool._share(run)
    try:
        # 20 cases * 60 elements * 11 * 6 * 8 = ~633 KB (+2 RS parts = ~63 KB) << 10.5 MB eager.
        assert block.size < 1_500_000
        back, other = member_pool._unshare(block.name)
        try:
            refs = member_pool._refs(back)
            p0 = back.pieces["M0"][0]
            assert isinstance(p0.forces, CombinedForces)
            np.testing.assert_allclose(p0.forces[17], pieces["M0"][0].forces[17], rtol=1e-13)
            # Modified piece via live_reduction must NOT serialize CaseTable/RsTable back.
            reduced = live_reduction.reduced(back.pieces["M0"], 0.65)
            buf = io.BytesIO()
            member_pool._Shipper(buf, refs).dump(reduced)
            payload = buf.getvalue()
            assert len(payload) < 5_000
            restored = member_pool._Taker(payload, run, {}).load()
            assert len(restored) == 1
            assert restored[0].forces.cases is table
            np.testing.assert_allclose(
                restored[0].forces[17],
                pieces["M0"][0].forces[17] - 0.35 * pieces["M0"][0].live[17],
                rtol=1e-13,
            )
        finally:
            del back, p0, reduced, restored, refs
            gc.collect()
            other.close()
    finally:
        block.close()


def _assert_reports_match(got: Any, ref: Any) -> None:
    if isinstance(ref, dict):
        assert isinstance(got, dict) and set(got) == set(ref)
        for k in ref:
            _assert_reports_match(got[k], ref[k])
    elif isinstance(ref, list):
        assert isinstance(got, list) and len(got) == len(ref)
        for a, b in zip(got, ref, strict=True):
            _assert_reports_match(a, b)
    elif isinstance(ref, float):
        assert got == pytest.approx(ref, rel=1e-9, abs=1e-9)
    else:
        assert got == ref


def test_design_report_and_required_parity_and_memory(
    frame: Path,  # noqa: F811 - fixture from test_design
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    results, model = frame / "08 FEM" / "model.results", frame / "08 FEM" / "model.osmodel"
    monkeypatch.setenv(member_pool.ENV_SERIAL, "1")

    tracemalloc.start()
    fast_report = design_report(results, model)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    fast_required = design_required(results, model)

    # Force eager _combined_stacks list path as baseline reference.
    monkeypatch.setattr(
        check_mod,
        "build_case_tables",
        lambda _by_case, ids: ({}, list(ids)),
    )
    eager_report = design_report(results, model)
    eager_required = design_required(results, model)

    _assert_reports_match(fast_report, eager_report)
    _assert_reports_match(fast_required, eager_required)
    assert json.dumps(fast_report, sort_keys=True, default=str) == json.dumps(
        eager_report, sort_keys=True, default=str
    )
    assert peak < 50 * 1024 * 1024  # < 50 MiB on sample frame


def test_demands_memory_stays_flat_with_combinations() -> None:
    rng = np.random.default_rng(123)
    n_el, n_cases = 2_000, 20
    cases = tuple(f"L{i}" for i in range(n_cases))
    by_case = {c: {eid: rng.normal(size=(11, 6)) for eid in range(n_el)} for c in cases}

    def build(n_combos: int) -> float:
        gc.collect()
        tracemalloc.start()
        tables, fallback = build_case_tables(by_case, list(range(n_el)))
        assert not fallback
        factors = [
            {cases[c % n_cases]: 1.2, cases[(c + 1) % n_cases]: 0.8} for c in range(n_combos)
        ]
        plans = [WeightPlan.from_factors(cases, factors) for _ in range(5)]
        pieces = [
            _Piece(
                name=f"E{eid}",
                id=eid,
                length=4.0,
                depth_along_z=True,
                axes=np.eye(3),
                forces=CombinedForces(tables[eid][0], tables[eid][1], plans[0]),
                sway=CombinedForces(tables[eid][0], tables[eid][1], plans[1]),
                sustained=CombinedForces(tables[eid][0], tables[eid][1], plans[2]),
                live=CombinedForces(tables[eid][0], tables[eid][1], plans[3]),
                roof=CombinedForces(tables[eid][0], tables[eid][1], plans[4]),
            )
            for eid in range(n_el)
        ]
        # RS expansion over the 50/250 combinations.
        rs_table = RsTable(np.abs(rng.normal(size=(n_el, 2, 11, 6))), ("RX", "RY"))
        patterns = sign_patterns("frame", "corners")
        rs_comb = DesignCombination(
            name="RS", factors={cases[0]: 1.2}, envelope={"RX": 1.0, "RY": 0.3}
        )
        entries: list[tuple[int, Any, int]] = [(i, None, 0) for i in range(n_combos - 1)] + [
            (n_combos - 1, rs_comb, p) for p in range(len(patterns))
        ]
        exp_plan = WeightPlan.expand_rs(plans[0], entries, ("RX", "RY"), patterns, True, n_cases, 6)
        for k, p in enumerate(pieces):
            p.forces = CombinedForces(tables[k][0], tables[k][1], exp_plan, rs_table, k)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        del pieces, tables, rs_table, plans, exp_plan
        gc.collect()
        return peak / (1024 * 1024)

    peak_50 = build(50)
    peak_250 = build(250)
    # Growth for 5x combinations across 2,000 elements x 5 fields must stay flat (< 20 MiB).
    assert peak_250 - peak_50 < 20.0
