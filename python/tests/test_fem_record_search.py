"""T35: record search over a user's flatfile (saengine.fem.record_search) and time-domain
wavelet matching (saengine.fem.spectral_matching). Offline: the flatfile is written here.

Worked example of the log fit: target Sa 0.5, 0.4, 0.3 g and record Sa 0.3, 0.25, 0.2 g at
three periods. ln(target / record) = 0.5108, 0.4700, 0.4055; mean 0.4621, f = e^0.4621 =
1.5874; the deviations 0.0487, 0.0079, -0.0566, MSE = (0.002372 + 0.000062 + 0.003204) / 3 =
0.001880. (The research draft's example, f 1.62 and MSE 0.0138, used other ordinates that
were not given with it; the formula is the same.)
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.fem import record_search as rs
from saengine.fem import records, spectral_matching

PERIODS = [0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 3.0, 4.0]


def _using(pack_id: str):
    return code_context.using(registry.load(pack_id))


def _goal(p):
    p = np.asarray(p, dtype=float)
    return np.where(p < 0.5, 0.75, 0.75 * 0.5 / p)


def _flatfile(tmp_path, rows):
    header = "Record Sequence Number,Earthquake Name,Earthquake Magnitude,Mechanism Based on Rake Angle,ClstD (km),Vs30 (m/s) selected for analysis,File Name (Horizontal 1)"
    header += "," + ",".join(f"T{t:.3f}S" for t in PERIODS)
    lines = [header]
    for rsn, event, m, mech, r, vs, scale, shape in rows:
        sa = [scale * float(_goal(t)) * shape(t) for t in PERIODS]
        lines.append(
            f"{rsn},{event},{m},{mech},{r},{vs},RSN{rsn}.AT2," + ",".join(f"{v:.6g}" for v in sa)
        )
    path = tmp_path / "flatfile.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_log_fit_worked_example():
    f, mse = rs.fit(np.array([0.5, 0.4, 0.3]), np.array([0.3, 0.25, 0.2]))
    assert f == pytest.approx(1.5874, abs=1e-4)
    assert mse == pytest.approx(0.001880, abs=2e-6)


def test_search_ranks_filters_and_limits_per_event(tmp_path):
    flat = lambda t: 1.0
    tilted = lambda t: t**0.3
    slight = lambda t: t**0.05
    path = _flatfile(
        tmp_path,
        [
            (1, "A", 7.0, 2, 20, 400, 0.5, flat),  # perfect shape, factor 2
            (2, "A", 7.0, 2, 25, 420, 0.8, flat),  # perfect, factor 1.25
            (3, "A", 7.0, 2, 30, 380, 0.4, slight),  # near, but a third record of A
            (4, "B", 6.5, 0, 15, 500, 1.0, tilted),  # off shape
            (5, "C", 6.8, 1, 40, 350, 0.1, flat),  # factor 10: outside the bounds
            (6, "D", 5.0, 2, 10, 400, 1.0, flat),  # filtered out by magnitude
        ],
    )
    found_records = rs.read_flatfile(path)
    assert len(found_records) == 6
    assert found_records[0].mechanism == "reverse" and found_records[0].file == "RSN1.AT2"
    with _using("aci318-asce7-22"):
        rule = records.rules().search
        found = rs.search(
            found_records, _goal, 0.2, 2.0, rule, 3, 0.9, rs.Filters(magnitude=(6.0, None))
        )
    ids = [c.record.id for c in found.suite]
    assert ids[:2] in (["1", "2"], ["2", "1"])  # the perfect shapes first, MSE 0
    assert "3" not in ids  # two records of earthquake A already
    assert "5" not in ids  # scale factor 10 > 4
    assert "6" not in {c.record.id for c in found.candidates}
    assert ids[2] == "4"
    first = next(c for c in found.candidates if c.record.id == "1")
    assert first.factor == pytest.approx(2.0, rel=1e-6) and first.mse == pytest.approx(0, abs=1e-12)
    # The suite's mean against 0.9 × the target: the tilted record pulls part of it down.
    assert found.least > 0
    assert found.suite_factor == pytest.approx(max(1.0, 1.0 / found.least))


def test_flatfile_without_spectra_is_refused(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("RSN,Earthquake Name,Magnitude\n1,A,7\n", encoding="utf-8")
    with pytest.raises(ValueError, match="spectral columns"):
        rs.read_flatfile(path)


def test_short_spectra_are_left_out(tmp_path):
    path = tmp_path / "short.csv"
    path.write_text("RSN,Earthquake Name,SA(0.1),SA(0.2),SA(0.5)\n1,A,0.5,0.6,0.4\n", "utf-8")
    with _using("aci318-asce7-22"):
        found = rs.search(rs.read_flatfile(path), _goal, 0.2, 2.0, records.rules().search, 3, 0.9)
    assert not found.suite and "do not cover" in found.notes[0]


def _record(seed: int) -> tuple[float, np.ndarray]:
    rng = np.random.default_rng(seed)
    dt, n = 0.01, 2000
    t = np.arange(n) * dt
    env = (t / 2) ** 2 * np.exp(-(t / 2 - 1) * 2)
    return dt, 0.2 * env / env.max() * rng.standard_normal(n)


@pytest.mark.parametrize("seed", [3, 7])
def test_wavelet_matching_converges(seed):
    dt, a = _record(seed)
    with _using("aci318-asce7-22"):
        rule = records.rules().matching.model_copy(update={"method": "timeDomainWavelets"})
        found = spectral_matching.match(dt, a, _goal, 0.2, 2.0, rule, 0.05)
    assert found.method == "timeDomainWavelets"
    assert found.converged and found.misfit <= rule.tolerance
    assert found.history[0] > found.misfit
    # The matched record keeps its length and ends at rest (baseline corrected).
    assert found.accel.size == a.size
    velocity = np.cumsum(found.accel) * dt
    assert abs(velocity[-1]) < 0.05 * np.max(np.abs(velocity))


def test_wavelet_shape():
    # T = 1 s, β = 0.05: ω' = 2π √(1 - 0.0025) = 6.2753 rad/s, Δt = atan(0.99875 / 0.05) / ω'
    # = 1.52078 / 6.2753 = 0.24234 s: the wavelet's crest at 7.0 - 0.24234 = 6.7577 s;
    # γ = 1.178 × 1^0.93 = 1.178 s, so at 2γ from the crest the envelope is e^-4.
    t = np.arange(150000) * 0.0001
    w = spectral_matching.wavelet(t, 1.0, 0.05, 7.0, 1.178, 0.93)
    crest = t[np.argmax(w)]
    assert crest == pytest.approx(6.7577, abs=2e-4)
    x = crest + 2 * 1.178
    envelope = math.exp(-4)
    got = spectral_matching.wavelet(np.array([x]), 1.0, 0.05, 7.0, 1.178, 0.93)[0]
    assert got == pytest.approx(envelope * math.cos(6.2753 * 2 * 1.178), abs=1e-4)


def test_wavelets_not_covered_without_pack_values():
    dt, a = _record(7)
    with _using("aci318-asce7-22"):
        rule = records.rules().matching.model_copy(
            update={"method": "timeDomainWavelets", "wavelets": None}
        )
        with pytest.raises(ValueError, match="no wavelets"):
            spectral_matching.match(dt, a, _goal, 0.2, 2.0, rule, 0.05)
