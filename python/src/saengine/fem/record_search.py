"""T35: picking ground-motion records for a suite from a flatfile the user imports.

SAEngine bundles and downloads no third-party records: the user exports a flatfile (a CSV of
records with their earthquake, magnitude, distance, Vs30, mechanism and 5 %-damped spectral
ordinates, such as a database's own flatfile) and gets the records themselves under that
database's terms. This module reads such a file, filters it, and ranks the candidates by how
well their spectral shape fits the target over the suite's period range:

- each candidate's spectrum is interpolated in log-log to the matching periods; its scale
  factor is the one that minimises the mean squared misfit in log space, f = exp(mean(ln(Sa,t
  / Sa,r))), and the misfit is MSE = mean((ln Sa,t - ln(f Sa,r))²);
- candidates whose factor lies outside the pack's ``search.scaleMin`` to ``scaleMax`` are
  dropped; at most ``search.perEvent`` records of one earthquake are kept; the best ``count``
  (the pack's ``minimumRecords`` by default) form the suite;
- the suite is checked as an amplitude-scaled suite: the least ratio over the range of the
  mean scaled spectrum to the pack's ratio × the target (``singleRatio``), and the factor
  on the whole suite that meets it.

Flatfile columns (case and spacing ignored): an id (record sequence number, RSN, id), the
earthquake (earthquake name, event), magnitude, distance (closest distance, Rrup, Rjb),
Vs30, mechanism (a name or the usual codes 0 strike-slip, 1 normal, 2 reverse, 3
reverse-oblique, 4 normal-oblique), optionally a file name; the spectral ordinates in g as
columns named by their period: ``T0.010S``, ``SA(0.2)``, ``PSA_0.200``, ``0.2``. Values ≤ 0
(missing, -999) are left out.
"""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

MECHANISMS = {
    "0": "strike-slip",
    "1": "normal",
    "2": "reverse",
    "3": "reverse-oblique",
    "4": "normal-oblique",
}

_ALIASES: dict[str, tuple[str, ...]] = {
    "id": ("recordsequencenumber", "rsn", "id", "recordid", "record"),
    "event": ("earthquakename", "event", "eventname", "earthquake", "eqid"),
    "magnitude": ("earthquakemagnitude", "magnitude", "mw", "m"),
    "distance": (
        "closestd(km)",
        "clstd(km)",
        "closestd",
        "rrup(km)",
        "rrup",
        "rjb(km)",
        "rjb",
        "distance(km)",
        "distance",
        "r(km)",
    ),
    "vs30": ("vs30(m/s)selectedforanalysis", "vs30(m/s)", "vs30"),
    "mechanism": ("mechanismbasedonrakeangle", "mechanism", "faulttype"),
    "file": ("filename(horizontal1)", "filename", "file"),
}
_PERIOD = re.compile(r"^(?:t|sa|psa|psa_|sa_)?\(?_?(\d*\.?\d+)\)?(?:s|sec)?\)?$")


def _key(name: str) -> str:
    return re.sub(r"\s+", "", name.strip().lower())


@dataclass
class Record:
    """A flatfile row: spectral ordinates ``sa`` [g] at ``periods`` [s]."""

    id: str
    event: str
    magnitude: float | None
    distance: float | None
    vs30: float | None
    mechanism: str
    file: str
    periods: np.ndarray
    sa: np.ndarray

    def spectrum_at(self, periods: np.ndarray) -> np.ndarray | None:
        """Log-log interpolation to ``periods``; None when they reach outside the record's."""
        if self.periods.size < 2 or periods.min() < self.periods.min() * (1 - 1e-9):
            return None
        if periods.max() > self.periods.max() * (1 + 1e-9):
            return None
        return np.exp(np.interp(np.log(periods), np.log(self.periods), np.log(self.sa)))


def _float(text: str | None) -> float | None:
    try:
        value = float(str(text).strip())
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def read_flatfile(path: str | Path) -> list[Record]:
    """The records of a flatfile (CSV). Raises ``ValueError`` without spectral columns."""
    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.reader(handle))
    if not rows:
        raise ValueError("the flatfile is empty")
    header = rows[0]
    keys = [_key(h) for h in header]
    columns: dict[str, int] = {}
    for name, aliases in _ALIASES.items():
        for alias in aliases:
            if alias in keys and keys.index(alias) not in columns.values():
                columns[name] = keys.index(alias)
                break
    spectral: list[tuple[float, int]] = []
    for i, k in enumerate(keys):
        if i in columns.values():
            continue
        m = _PERIOD.match(k)
        if m and float(m.group(1)) > 0:
            spectral.append((float(m.group(1)), i))
    spectral.sort()
    if len(spectral) < 3:
        raise ValueError(
            "the flatfile has no spectral columns (named by their period, e.g. T0.200S or SA(0.2))"
        )
    out = []
    for n, row in enumerate(rows[1:], start=1):
        if not any(cell.strip() for cell in row):
            continue

        def cell(name: str, row: list[str] = row) -> str | None:
            i = columns.get(name)
            return row[i] if i is not None and i < len(row) else None

        pairs = [(t, _float(row[i]) if i < len(row) else None) for t, i in spectral]
        pairs = [(t, v) for t, v in pairs if v is not None and v > 0]
        if len(pairs) < 3:
            continue
        mech = (cell("mechanism") or "").strip()
        mech = MECHANISMS.get(mech.split(".")[0], mech.lower()) if mech else ""
        out.append(
            Record(
                id=(cell("id") or str(n)).strip(),
                event=(cell("event") or "").strip(),
                magnitude=_float(cell("magnitude")),
                distance=_float(cell("distance")),
                vs30=_float(cell("vs30")),
                mechanism=mech,
                file=(cell("file") or "").strip(),
                periods=np.array([t for t, _ in pairs]),
                sa=np.array([v for _, v in pairs]),
            )
        )
    return out


@dataclass(frozen=True)
class Filters:
    """Bounds of the search (None: open)."""

    magnitude: tuple[float | None, float | None] = (None, None)
    distance: tuple[float | None, float | None] = (None, None)
    vs30: tuple[float | None, float | None] = (None, None)
    mechanisms: tuple[str, ...] = ()

    def accepts(self, r: Record) -> bool:
        for value, (lo, hi) in (
            (r.magnitude, self.magnitude),
            (r.distance, self.distance),
            (r.vs30, self.vs30),
        ):
            if lo is None and hi is None:
                continue
            if value is None:
                return False
            if (lo is not None and value < lo) or (hi is not None and value > hi):
                return False
        return not self.mechanisms or r.mechanism in self.mechanisms


@dataclass
class Candidate:
    record: Record
    factor: float
    mse: float
    selected: bool = False
    reason: str = ""


def fit(target: np.ndarray, sa: np.ndarray) -> tuple[float, float]:
    """The scale factor of least mean squared log misfit and that misfit."""
    log_ratio = np.log(target) - np.log(sa)
    factor = float(np.exp(np.mean(log_ratio)))
    mse = float(np.mean((log_ratio - math.log(factor)) ** 2))
    return factor, mse


@dataclass
class Search:
    periods: list[float]
    target: list[float]
    candidates: list[Candidate]
    suite: list[Candidate]
    mean: list[float] = field(default_factory=list)
    ratio: float = 1.0
    least: float = 0.0
    governing: float = 0.0
    suite_factor: float = 1.0
    notes: list[str] = field(default_factory=list)


def search(
    records: Iterable[Record],
    goal: Callable[[np.ndarray], np.ndarray],
    low: float,
    high: float,
    rule: Any,
    count: int,
    ratio: float,
    filters: Filters | None = None,
    points: int = 30,
) -> Search:
    """The candidates ranked and the suite of ``count`` records over ``low``-``high`` [s];
    ``rule``: the pack's :class:`saengine.codes.tables.RecordSearch`; ``ratio``: the pack's
    criterion of the suite's mean (× the target)."""
    if not (0 < low < high):
        raise ValueError("the search needs a period range")
    periods = np.geomspace(low, high, points)
    target = np.asarray(goal(periods), dtype=float)
    if np.any(target <= 0):
        raise ValueError("the target spectrum is zero in the period range")
    filters = filters or Filters()
    notes: list[str] = []
    candidates: list[Candidate] = []
    short = 0
    for r in records:
        if not filters.accepts(r):
            continue
        sa = r.spectrum_at(periods)
        if sa is None:
            short += 1
            continue
        factor, mse = fit(target, sa)
        candidates.append(Candidate(r, factor, mse))
    if short:
        notes.append(f"{short} records' spectra do not cover {low:.3g}-{high:.3g} s: left out")
    candidates.sort(key=lambda c: c.mse)
    per_event: dict[str, int] = {}
    suite: list[Candidate] = []
    for c in candidates:
        if not rule.scaleMin <= c.factor <= rule.scaleMax:
            c.reason = f"scale factor outside {rule.scaleMin:g}-{rule.scaleMax:g}"
            continue
        event = c.record.event or c.record.id
        if per_event.get(event, 0) >= rule.perEvent:
            c.reason = f"already {rule.perEvent} records of this earthquake"
            continue
        if len(suite) >= count:
            c.reason = "not among the best"
            continue
        per_event[event] = per_event.get(event, 0) + 1
        c.selected = True
        suite.append(c)
    found = Search(
        periods=[float(p) for p in periods],
        target=[float(v) for v in target],
        candidates=candidates,
        suite=suite,
        ratio=ratio,
        notes=notes,
    )
    if suite:
        scaled = np.array([c.factor * c.record.spectrum_at(periods) for c in suite])
        mean = scaled.mean(axis=0)
        share = mean / (ratio * target)
        k = int(np.argmin(share))
        found.mean = [float(v) for v in mean]
        found.least = float(share[k])
        found.governing = float(periods[k])
        found.suite_factor = max(1.0, 1.0 / found.least)
    if len(suite) < count:
        notes.append(f"only {len(suite)} of the {count} records the suite needs were found")
    return found
