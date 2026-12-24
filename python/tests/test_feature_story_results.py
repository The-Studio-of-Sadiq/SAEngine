# SAEngine: Structural Analysis Engine
# Copyright (C) 2026 SAEngine contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The storey windows read the storey results the engine really gives, in their own units."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from saengine.features import FeatureInputError, story_results


def _level(name: str, z: float, **values: float | None) -> dict[str, Any]:
    keys = ("dispX", "dispY", "driftX", "driftY", "forceX", "shearX", "overturningX")
    return {"name": name, "z": z, "height": None, **dict.fromkeys(keys), **values}


@pytest.fixture
def view(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    levels = [
        _level("Base", 0.0, dispX=0.0),
        _level("Roof", 3.0, dispX=0.006, driftX=0.002, forceX=5e3, shearX=5e3, overturningX=0.0),
    ]
    reaction = [-5e3, 0.0, 9e4, 0.0, 0.0, 0.0]
    drift = {"combination": "D + W", "direction": "X", "from": 0.0, "to": 3.0}
    response = {
        "results": [
            {"label": label, "kind": kind, "storeys": levels, "baseReaction": reaction}
            for label, kind in (
                ("D: Dead", "static"),
                ("EX: Earthquake in X", "static"),
                ("EXC: Excess live", "static"),
                ("WX: Wind in X", "static"),
                ("RX: Response spectrum X", "spectrum"),
                ("1.2D + 1.0EX", "combination"),
            )
        ],
        "modal": {"modes": [{"number": 1, "period": 0.5, "uX": 0.8, "uY": 0.0}]},
        "serviceability": {
            "wind": {
                "drift": [{**drift, "drift": 0.003, "limit": 0.004}],
                "sway": [{**drift, "ratio": 0.001, "height": 3.0, "limit": 0.002}],
                "clauses": {"drift": "the clause"},
            }
        },
    }
    monkeypatch.setattr(story_results.story_response, "story_response", lambda *_: response)
    return story_results.view(Path("out"), Path("model"))


def test_cases_in_the_units_of_the_windows(view: dict[str, Any]) -> None:
    assert [c["code"] for c in view["cases"]] == ["D", "EX", "EXC", "WX", "RX"]
    assert [c["label"] for c in view["combinations"]] == ["1.2D + 1.0EX"]
    base, roof = view["cases"][1]["levels"]
    assert (roof["maxUxMm"], roof["shearXKn"], roof["driftX"]) == (6.0, 5.0, 0.002)
    assert "driftX" not in base, "no drift is not a drift of zero"
    assert view["cases"][1]["baseReaction"]["fzKn"] == 90.0
    assert view["modes"] == [{"mode": 1, "period": 0.5, "ux": 0.8, "uy": 0.0}]


def test_a_case_is_found_by_its_code_not_by_letters_in_its_name(view: dict[str, Any]) -> None:
    cases = view["cases"]
    assert story_results.find(cases, "ex")["code"] == "EX"
    assert [c["code"] for c in cases if story_results.is_seismic(c)] == ["EX", "RX"]
    assert [c["code"] for c in cases if story_results.is_wind(c)] == ["WX"]
    with pytest.raises(FeatureInputError, match="D, EX, EXC, WX, RX"):
        story_results.find(cases, "EY")


def test_wind_service_uses_the_combinations_and_limits_of_the_code(view: dict[str, Any]) -> None:
    rows, notes = story_results.wind_service(view)
    assert [(r["check"], r["utilisation"], r["ok"]) for r in rows] == [
        ("Storey drift", 0.75, True),
        ("Roof sway", 0.5, True),
    ]
    assert notes == ["the clause"]
    rows, _ = story_results.wind_service(view, 500.0)
    assert [r["ok"] for r in rows] == [False, True]


def test_wind_service_without_a_check_is_refused_not_passed() -> None:
    with pytest.raises(FeatureInputError, match="no wind service check"):
        story_results.wind_service({"serviceability": {"wind": {"drift": [], "sway": []}}})
