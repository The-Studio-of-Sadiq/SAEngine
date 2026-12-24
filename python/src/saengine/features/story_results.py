# SAEngine: Structural Analysis Engine
# Copyright (C) 2026 SAEngine contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The storey results of the last analysis as the feature windows show them.

:func:`saengine.fem.story_response.story_response` answers in the model's units (m, N) with its
curves under ``results``; the windows show mm, kN and kN·m, one entry per load case. This is the
only place that converts, so a window never reads a key the results do not have."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from saengine.features import FeatureInputError
from saengine.fem import story_response

#: (key of the window, key of the results, factor)
_LEVEL_VALUES = (
    ("maxUxMm", "dispX", 1e3),
    ("maxUyMm", "dispY", 1e3),
    ("driftX", "driftX", 1.0),
    ("driftY", "driftY", 1.0),
    ("forceXKn", "forceX", 1e-3),
    ("forceYKn", "forceY", 1e-3),
    ("shearXKn", "shearX", 1e-3),
    ("shearYKn", "shearY", 1e-3),
    ("momentXKnM", "overturningX", 1e-3),
    ("momentYKnM", "overturningY", 1e-3),
)


def _level(row: dict[str, Any]) -> dict[str, Any]:
    level = {"name": row["name"], "z": row["z"], "height": row.get("height")}
    for key, source, factor in _LEVEL_VALUES:
        # A value the results do not have (the drift of the base) stays out: it is not zero.
        if row.get(source) is not None:
            level[key] = factor * row[source]
    return level


_REACTION = ("fxKn", "fyKn", "fzKn", "mxKnM", "myKnM", "mzKnM")

#: The earthquake cases by their codes: the static ones and those with the masses shifted.
_SEISMIC = {"EX", "EY", "EZ", "EXP", "EXN", "EYP", "EYN"}


def is_seismic(case: dict[str, Any]) -> bool:
    return case["kind"] == "spectrum" or case["code"].upper() in _SEISMIC


def is_wind(case: dict[str, Any]) -> bool:
    return case["kind"] == "static" and case["code"].upper().startswith("W")


def find(cases: list[dict[str, Any]], code: str) -> dict[str, Any]:
    """The case of ``code`` (EX, WX, RX, ...), or refused with the codes there are."""
    wanted = code.strip().upper()
    for case in cases:
        if wanted in (case["code"].upper(), case["label"].upper()):
            return case
    raise FeatureInputError(
        f"The results have no case {code.strip() or '(empty)'!r}. Cases: "
        f"{', '.join(c['code'] for c in cases)}."
    )


def view(out_dir: str | Path, model_path: str | Path) -> dict[str, Any]:
    """The storey response with ``cases`` (``code``, ``label``, ``kind``, ``levels`` bottom up in
    mm, kN and kN·m; load cases and spectra, not the combinations), ``combinations`` (the same
    for the strength and service combinations) and ``modes`` (``mode``,
    ``period`` [s] and the mass shares ``ux``, ``uy`` of the modal analysis)."""
    response = story_response.story_response(out_dir, model_path)
    cases: list[dict[str, Any]] = []
    combinations: list[dict[str, Any]] = []
    for entry in response["results"]:
        label = str(entry["label"])
        shown = {
            "code": label.split(":", 1)[0].strip(),
            "label": label,
            "kind": entry["kind"],
            "levels": [_level(row) for row in entry["storeys"]],
            # Six components in N and N·m; None when the case has none.
            "baseReaction": {
                key: 1e-3 * value
                for key, value in zip(_REACTION, entry.get("baseReaction") or [], strict=False)
            },
        }
        (cases if entry["kind"] in ("static", "spectrum") else combinations).append(shown)
    return {
        **response,
        "cases": cases,
        "combinations": combinations,
        "modes": [
            {"mode": m["number"], "period": m["period"], "ux": m.get("uX"), "uy": m.get("uY")}
            for m in (response.get("modal") or {}).get("modes") or []
        ],
    }


#: The columns of :func:`wind_service` rows.
WIND_SERVICE_COLUMNS = [
    ("check", "Check"),
    ("combination", "Service combination"),
    ("direction", "Direction"),
    ("storey", "Storey"),
    ("demand", "Ratio"),
    ("limit", "Limit"),
    ("utilisation", "Utilisation"),
    ("ok", "OK"),
]


def wind_service(
    response: dict[str, Any], own_denominator: float = 0.0
) -> tuple[list[dict[str, Any]], list[str]]:
    """The wind drift of every storey and the sway of the roof under the service combinations of
    the code, with its limits (or 1 / ``own_denominator`` when the engineer gives one), and the
    clauses they come from. The unfactored wind cases are not judged: the code does not."""
    wind = (response.get("serviceability") or {}).get("wind") or {}

    def row(entry: dict[str, Any], check: str, storey: str, demand: float) -> dict[str, Any]:
        limit = 1.0 / own_denominator if own_denominator > 0 else entry["limit"]
        return {
            "check": check,
            "combination": entry["combination"],
            "direction": entry["direction"],
            "storey": storey,
            "demand": demand,
            "limit": limit,
            "utilisation": round(demand / limit, 3) if limit else None,
            "ok": demand <= limit if limit else None,
        }

    rows = [
        row(d, "Storey drift", f"{d['from']:g} to {d['to']:g} m", d["drift"])
        for d in wind.get("drift") or []
    ] + [row(d, "Roof sway", f"H = {d['height']:g} m", d["ratio"]) for d in wind.get("sway") or []]
    if not rows:
        raise FeatureInputError(
            "The last analysis has no wind service check: run the analysis with the wind load on "
            "(Project Settings, Wind)."
        )
    clauses = wind.get("clauses") or {}
    notes = [f"Limit: 1/{own_denominator:g}, entered here."] if own_denominator > 0 else []
    notes += [str(clauses[key]) for key in ("drift", "sway") if clauses.get(key)]
    return rows, notes


def worst(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The row with the highest utilisation."""
    return max(rows, key=lambda r: r["utilisation"] or 0.0)
