"""#408: the member window's interaction diagram is worked out for its own column only, and a
run without design checks answers at once instead of designing every member first."""

from __future__ import annotations

import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from saengine.fem import member_detail
from saengine.pipeline import design_mode


def _run(tmp_path: Path, designed: bool) -> tuple[Path, Path]:
    out = tmp_path / "model.results"
    out.mkdir()
    (out / "manifest.json").write_text(json.dumps({"cases": []}), encoding="utf-8")
    if designed:
        (out / design_mode.REPORT_FILE).write_text("{}", encoding="utf-8")
    model = tmp_path / "model.osmodel"
    model.write_text("{}", encoding="utf-8")
    return out, model


def test_not_designed_answers_at_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out, model = _run(tmp_path, designed=False)

    def never(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("no design checks without a design report")

    monkeypatch.setattr(design_mode, "gathered", never)
    answer = member_detail.column_interaction(out, model, "C1")
    assert answer["notDesigned"] is True
    assert answer["columns"] == {}
    assert answer["notes"] == [member_detail.NOT_DESIGNED_NOTE]


def test_only_the_column_asked_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out, model = _run(tmp_path, designed=True)
    members = [
        {"id": "C1", "kind": "column", "type": "T1", "section": "s1", "points": [1]},
        {"id": "C2", "kind": "column", "type": "T1", "section": "s1", "points": [2]},
        {"id": "C3", "kind": "column", "type": "T2", "section": "s2", "points": [3]},
    ]
    gathered = SimpleNamespace(assumed=set(), collect={"members": members})
    drawn: list[Any] = []
    surfaces: list[Any] = []

    class Surface:
        def __init__(self, section: Any) -> None:
            surfaces.append(section)

    def diagram(section: Any, surface: Any, points: Any) -> dict[str, Any]:
        drawn.append(points[0])
        return {"phiPnMax": 1.0, "points": points}

    from saengine.design import rc

    monkeypatch.setattr(rc, "InteractionSurface", Surface)
    monkeypatch.setattr(member_detail, "_diagram", diagram)
    monkeypatch.setattr(member_detail, "_stamp", lambda *_a: "run-1")
    monkeypatch.setattr(design_mode, "gathered", lambda *_a, **_k: gathered)
    monkeypatch.setattr(design_mode, "recording", lambda *_a: nullcontext())
    member_detail._SURFACES.clear()

    first = member_detail.column_interaction(out, model, "C2")
    assert list(first["columns"]) == ["C2"] and drawn == [2]
    # Asked again: from the run's cache file, nothing worked out.
    assert member_detail.column_interaction(out, model, "C2")["columns"] == first["columns"]
    assert drawn == [2]
    # Another column of the same type: its type's surface is reused.
    assert list(member_detail.column_interaction(out, model, "C1")["columns"]) == ["C1"]
    assert drawn == [2, 1] and surfaces == ["s1"]
    # Every column (no member named): only the ones not worked out yet.
    every = member_detail.column_interaction(out, model, None)
    assert sorted(every["columns"]) == ["C1", "C2", "C3"] and drawn == [2, 1, 3]
