"""The life-safety checks of the fire chapter (FP-01 to FP-12, :mod:`saengine.fire.life_safety`)
by the code pack in force, against hand calculations."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.fire.life_safety import life_safety
from saengine.library.mep import parse

SAMPLE = Path(__file__).resolve().parents[2] / "workbench/resources/saengine/samples/Sample Frame"


def _office(egress: dict, *, sprinklered: bool | None = None, access: dict | None = None):
    """One office floor of 1,200 m² (no building model: the storey is the ground floor)."""
    story = {"story": "F1", "occupancy": "office", "area": 1200}
    if sprinklered is not None:
        story["sprinklered"] = sprinklered
    return parse(json.dumps({
        "fire": {
            "stories": [story],
            "lifeSafety": {"egress": [{"story": "F1", **egress}], "access": access or {}},
        }
    }))  # fmt: skip


def _check(result: dict, fp: str, name: str) -> dict:
    found = [c for c in result["checks"] if c["id"] == fp and c["name"].startswith(name)]
    assert found, (fp, name, [c["name"] for c in result["checks"]])
    return found[0]


def test_bnbc_office_floor():
    """BNBC 2020 Part 4, office (group E), not sprinklered, 1,200 m² gross:

    - occupant load = ceil(1200 / 3) = 400 (Table 4.3.1, 3 m² gross a person);
    - exits: 50-500 occupants need 2 (Sec 3.14.2); 2 given: OK;
    - travel 55 m against 60 m (Table 4.3.8): U = 55 / 60 = 0.917;
    - separation 1/3 of the 50 m diagonal = 16.67 m against 20 m: U = 0.833;
    - stairs 400 x 8 mm = 3,200 mm against 2 x 1,200 = 2,400 mm: FAIL (Table 4.3.2);
    - doors 400 x 4 mm = 1,600 mm against 2,000 mm: OK; least door 1,000 mm (Sec 3.9.3)."""
    mep = _office({
        "exits": 2, "travel": 55, "separation": 20, "diagonal": 50,
        "stairWidths": [1200, 1200], "doorWidths": [1000, 1000],
    }, access={"roadWidth": 4.5, "clearance": 5.5})  # fmt: skip
    with code_context.using(registry.load("bnbc2020")):
        r = life_safety(mep)
    assert r["available"] and not r["practice"]
    assert r["egress"][0][3] == "400"
    exits = _check(r, "FP-05", "Exits")
    assert exits["demand"] == 2 and exits["status"] == "OK"
    travel = _check(r, "FP-06", "Travel")
    assert travel["capacity"] == 60 and travel["utilisation"] == pytest.approx(55 / 60)
    sep = _check(r, "FP-07", "Exit separation")
    assert sep["demand"] == pytest.approx(50 / 3, rel=1e-4)
    assert sep["utilisation"] == pytest.approx(50 / 3 / 20, rel=1e-4)
    stair = _check(r, "FP-08", "Stair width")
    assert stair["demand"] == 3200 and stair["capacity"] == 2400 and stair["status"] == "FAIL"
    door = _check(r, "FP-09", "Exit door width")
    assert door["demand"] == 1600 and door["status"] == "OK"
    assert _check(r, "FP-09", "Least exit door")["demand"] == 1000
    # Part 3 Sec 1.7(b)-(c): a 4.8 m wide access road with 5 m headroom.
    road = _check(r, "FP-12", "Access road width")
    assert road["demand"] == 4.8 and road["status"] == "FAIL"
    assert _check(r, "FP-12", "Headroom")["status"] == "OK"
    # BNBC sets no compartment limit: not covered, no pass.
    assert _check(r, "FP-10", "Compartment")["status"] == "not covered"
    assert r["failed"] == 2


def test_us_office_worked_example():
    """The research answer's IBC example, an office floor of 1,200 m², sprinklered:

    - occupant load = ceil(1200 / 13.935) = 87 (Table 1004.5, 150 ft² gross);
    - 2 exits (Table 1006.3.3: up to 500);
    - separation 1/3 of a 50 m diagonal with sprinklers (Sec 1007.1.1) = 16.67 m against 22 m:
      U = 0.758;
    - travel 55 m against 300 ft = 91.44 m (Table 1017.2, B sprinklered): U = 0.601."""
    mep = _office({"exits": 2, "travel": 55, "separation": 22, "diagonal": 50}, sprinklered=True)
    with code_context.using(registry.load("aci318-asce7-22")):
        r = life_safety(mep)
    assert r["egress"][0][3] == str(math.ceil(1200 / 13.935)) == "87"
    assert _check(r, "FP-05", "Exits")["demand"] == 2
    sep = _check(r, "FP-07", "Exit separation")
    assert sep["utilisation"] == pytest.approx(50 / 3 / 22, rel=1e-4)
    travel = _check(r, "FP-06", "Travel")
    assert travel["capacity"] == pytest.approx(91.44)
    assert travel["utilisation"] == pytest.approx(55 / 91.44)
    assert r["failed"] == 0


def test_eurocodes_practice_and_not_covered():
    """The Eurocodes give no fire regulation: the table is SAEngine practice (the report says
    so) and the exit separation by the diagonal is not covered (no pass)."""
    mep = _office({"exits": 2, "travel": 40, "separation": 20, "diagonal": 50})
    with code_context.using(registry.load("eurocodes")):
        r = life_safety(mep)
    assert r["practice"] and r["regulation"]
    assert r["notes"][0] == r["regulation"]
    assert _check(r, "FP-07", "Exit separation")["status"] == "not covered"
    # 1,200 / 6 = 200 occupants; travel 40 m against the practice table's 45 m.
    assert r["egress"][0][3] == "200"
    assert _check(r, "FP-06", "Travel")["status"] == "OK"


def test_missing_inputs_are_not_checked():
    """Without the travel distance, the exits or the widths nothing passes: not checked."""
    mep = _office({})
    with code_context.using(registry.load("bnbc2020")):
        r = life_safety(mep)
    for name in ("Exits", "Travel"):
        c = _check(r, "FP-05" if name == "Exits" else "FP-06", name)
        assert c["status"] == "not checked" and c["ok"] is None
    assert _check(r, "FP-01", "Construction type")["status"] == "not checked"
    assert r["failed"] == 0 and r["notChecked"] >= 3


def test_chapter_and_report_print_life_safety():
    from saengine.fire.chapter import fire_chapter
    from saengine.library.mep import MEP_FILE
    from saengine.report import document

    mep = parse((SAMPLE / MEP_FILE).read_text(encoding="utf-8"))
    chapter = fire_chapter(SAMPLE, mep, {})
    life = chapter["lifeSafety"]
    assert life["available"] and life["checks"]
    assert chapter["failed"] == 0
    blocks = document._life_safety(life)
    titles = [b.get("text") for b in blocks if b["t"] == "h"]
    assert "Life safety" in titles and "Life-safety checks" in titles
