"""Record Search - FEM Seismic tab, Ground Motion (T35): picking the records of a suite from a
flatfile the user exports from a record database (saengine.fem.record_search), offline.

SAEngine ships and downloads no third-party records: the flatfile and the records are the
user's, under the database's own terms. The target spectrum, the period range, the number of
records and the suite's criterion come from the code pack (``seismic.timeHistory``); the scale
bounds and the records per earthquake from its ``search`` (no table: not covered).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from saengine.features import (
    FeatureContext,
    FeatureInputError,
    feature,
    number,
    result,
    select,
    table,
    text,
)
from saengine.features.fem_common import load_settings

_MECHANISMS = [
    ("", "Any"),
    ("strike-slip", "Strike-slip"),
    ("normal", "Normal"),
    ("reverse", "Reverse"),
    ("reverse-oblique", "Reverse-oblique"),
    ("normal-oblique", "Normal-oblique"),
]


def _bound(values: dict[str, Any], key: str) -> float | None:
    v = values.get(key)
    return float(v) if v not in (None, "", 0, 0.0) else None


@feature(
    "femSeismic.recordSearch",
    "Record Search",
    part="fem",
    fields=[
        text(
            "flatfile",
            "Flatfile (CSV)",
            "",
            help="A flatfile exported from a record database: one row per record with its "
            "earthquake, magnitude, distance, Vs30, mechanism and 5 %-damped spectral ordinates "
            "(columns named by period, e.g. T0.200S). Path relative to the project folder.",
        ),
        number("periodS", "Period T", 1.0, unit="s", min=0.01, max=10),
        select(
            "procedure",
            "Target",
            [("linear", "Linear procedure"), ("nonlinear", "Nonlinear procedure")],
            "linear",
        ),
        number("count", "Records (0: the code pack's minimum)", 0, min=0, max=100),
        number("mMin", "Magnitude from (0: any)", 0, min=0, max=10),
        number("mMax", "Magnitude to (0: any)", 0, min=0, max=10),
        number("rMin", "Distance from (0: any)", 0, unit="km", min=0, max=1000),
        number("rMax", "Distance to (0: any)", 0, unit="km", min=0, max=1000),
        number("vsMin", "Vs30 from (0: any)", 0, unit="m/s", min=0, max=3000),
        number("vsMax", "Vs30 to (0: any)", 0, unit="m/s", min=0, max=3000),
        select("mechanism", "Mechanism", _MECHANISMS, ""),
    ],
    help="Ranks the records of a flatfile you exported from a record database by how well "
    "their spectral shape fits the target over the suite's period range, and picks the "
    "suite. Offline: no records are bundled or downloaded.",
)
def record_search(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """The suite picked from the user's flatfile."""
    from saengine.fem import record_search as rs
    from saengine.fem import records
    from saengine.report.clauses import in_force

    name = str(values.get("flatfile") or "").strip()
    if not name:
        raise FeatureInputError("Choose the flatfile (CSV) exported from a record database.")
    path = Path(name) if Path(name).is_absolute() or ctx.root is None else Path(ctx.root) / name
    try:
        found_records = rs.read_flatfile(path)
    except (OSError, ValueError, UnicodeDecodeError) as error:
        raise FeatureInputError(f"The flatfile could not be read: {error}") from None
    procedure = str(values.get("procedure") or "linear")
    period = float(values.get("periodS") or 1.0)
    settings = load_settings(ctx)
    with in_force(ctx.root, settings):
        rules = records.rules()
        if rules is None or rules.search is None:
            raise FeatureInputError("The code pack in force does not cover record searches.")
        try:
            target = records.target_spectrum(settings, "X", procedure)
        except ValueError as error:
            raise FeatureInputError(str(error)) from None
        low, high, _ = records.period_range("X", {"X": period}, period, procedure)
        count = int(values.get("count") or 0) or int(records.value("minimumRecords", procedure))
        ratio = records._ratio(False, procedure)
        tp, ts = np.log(np.asarray(target.periods)), np.log(np.asarray(target.sa))

        def goal(p: np.ndarray) -> np.ndarray:
            return np.exp(np.interp(np.log(p), tp, ts))

        filters = rs.Filters(
            magnitude=(_bound(values, "mMin"), _bound(values, "mMax")),
            distance=(_bound(values, "rMin"), _bound(values, "rMax")),
            vs30=(_bound(values, "vsMin"), _bound(values, "vsMax")),
            mechanisms=(str(values["mechanism"]),) if values.get("mechanism") else (),
        )
        try:
            found = rs.search(found_records, goal, low, high, rules.search, count, ratio, filters)
        except ValueError as error:
            raise FeatureInputError(str(error)) from None
        search_note = rules.search.note
        records_clause = records.clause("records")
    rows = [
        {
            "rank": i + 1,
            "id": c.record.id,
            "event": c.record.event,
            "M": c.record.magnitude,
            "R": c.record.distance,
            "vs30": c.record.vs30,
            "mechanism": c.record.mechanism,
            "factor": round(c.factor, 3),
            "mse": round(c.mse, 4),
            "picked": "yes" if c.selected else c.reason,
            "file": c.record.file,
        }
        for i, c in enumerate(found.candidates[:100])
    ]
    spectrum_rows = [
        {"periodS": round(p, 4), "target": round(t, 4), "mean": round(m, 4)}
        for p, t, m in zip(found.periods, found.target, found.mean or found.target, strict=True)
    ]
    notes = [
        (
            f"{len(found_records)} records in the flatfile, {len(found.candidates)} pass the filters "
            f"and cover {low:.3g}-{high:.3g} s; each scaled by exp(mean ln(target / Sa)), ranked by "
            "the mean squared log misfit."
        ),
        (
            f"Suite: the mean scaled spectrum is at least {found.least:.3f} × {ratio:g} × the "
            f"target (at {found.governing:.3g} s); the factor {found.suite_factor:.3f} on the "
            "whole suite meets the criterion."
        )
        if found.suite
        else "No record could be picked.",
        (
            "Get the picked records from the database under its terms, then add them as time "
            "histories (Project Settings, Analysis)."
        ),
        *found.notes,
    ]
    for extra in (search_note, records_clause):
        if extra:
            notes.append(extra)
    return result(
        summary={
            "candidates": len(found.candidates),
            "picked": len(found.suite),
            "needed": count,
            "least": round(found.least, 3),
            "suiteFactor": round(found.suite_factor, 3),
        },
        tables=[
            table(
                "Candidates",
                [
                    ("rank", "#"),
                    ("id", "Record"),
                    ("event", "Earthquake"),
                    ("M", "M"),
                    ("R", "R", "km"),
                    ("vs30", "Vs30", "m/s"),
                    ("mechanism", "Mechanism"),
                    ("factor", "Scale"),
                    ("mse", "MSE"),
                    ("picked", "Picked"),
                    ("file", "File"),
                ],
                rows,
            ),
            table(
                "Suite mean against the target",
                [("periodS", "Period", "s"), ("target", "Target", "g"), ("mean", "Mean", "g")],
                spectrum_rows,
            ),
        ],
        notes=notes,
    )
