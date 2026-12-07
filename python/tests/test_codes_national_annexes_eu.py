"""Batch Y: the National Annex packs of 17 more countries on the Eurocodes pack.

Each pack extends ``eurocodes`` and sets only what differs (combination factors, imposed loads,
material factors, the geotechnical design approach, importance factors); most values are
"Check" or "Uncertain" in its VERIFY.md. The tests pin what the packs say, not that the values
are confirmed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from saengine.codes import registry

COUNTRIES = [
    "at",
    "be",
    "cy",
    "cz",
    "dk",
    "es",
    "fi",
    "fr",
    "gr",
    "ie",
    "it",
    "nl",
    "no",
    "pl",
    "pt",
    "ro",
    "se",
]
PACKS = [f"eurocodes-{c}" for c in COUNTRIES]
ROOT = Path(registry.__file__).parent / "packs"


@pytest.fixture(autouse=True)
def _user_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SAENGINE_USER_DATA", str(tmp_path / "user"))
    registry.clear_cache()
    yield
    registry.clear_cache()


@pytest.mark.parametrize("pack_id", PACKS)
def test_pack_is_sound_and_extends_eurocodes(pack_id):
    assert pack_id in [p.id for p in registry.list_packs()]
    pack = registry.load(pack_id)
    assert pack.broken == {}
    assert pack.chain == [pack_id, "eurocodes", "bnbc2020"]
    assert pack.provided_by("pushover") == "eurocodes"
    verify = (ROOT / pack_id / "VERIFY.md").read_text(encoding="utf-8")
    # Nothing is presented as confirmed: every row is Check, Uncertain or Not covered.
    rows = [line for line in verify.splitlines() if line.startswith("| ") and "---" not in line]
    body = [r for r in rows[1:] if not r.startswith("| #")]
    assert body
    assert all(("Check" in r) or ("Uncertain" in r) or ("Not covered" in r) for r in body)
    assert "| Sure |" not in verify


def _strength(pack_id):
    c = registry.load(pack_id).table("combinations")
    return c.strengthSet, {x.id: x.factors for x in c.strength}


def test_denmark_610ab_and_material_factors():
    strength_set, s = _strength("eurocodes-dk")
    assert strength_set == "6.10ab"
    assert s["6.10a-G"]["D"] == pytest.approx(1.2)
    pack = registry.load("eurocodes-dk")
    u = pack.table("concreteMethods").ultimate
    assert (u.gammaC, u.gammaS) == (1.45, 1.2)
    # fcd of C30/37: αcc fck / γc
    assert u.alphaCC * 30 / u.gammaC == pytest.approx(20.69, abs=0.01)
    assert pack.table("geotechnicalMethods").designApproach == "DA3"


def test_italy_gamma_g_and_alpha_cc():
    strength_set, s = _strength("eurocodes-it")
    assert strength_set == "6.10"
    assert s["6.10-Q"]["D"] == pytest.approx(1.3) and s["6.10-Q"]["L"] == pytest.approx(1.5)
    pack = registry.load("eurocodes-it")
    u = pack.table("concreteMethods").ultimate
    assert u.alphaCC * 30 / u.gammaC == pytest.approx(17.0)
    assert pack.table("areaLoads").uses["office"].live == 2.0
    assert pack.table("steelLimitState").memberResistance.gammaM0 == pytest.approx(1.05)


def test_sweden_safety_class_factor():
    _, s = _strength("eurocodes-se")
    # γd 0.91: 6.10a 1.35 γd G + 1.5 γd ψ0 Q, 6.10b 1.2 γd G + 1.5 γd Q
    assert s["6.10a-G"]["D"] == pytest.approx(1.35 * 0.91)
    assert s["6.10b-Q"]["L"] == pytest.approx(1.5 * 0.91)


def test_netherlands_and_poland():
    strength_set, s = _strength("eurocodes-nl")
    assert strength_set == "6.10ab"
    assert s["6.10b-Q"]["D"] == pytest.approx(1.2)
    assert len(s) == len(set(s))
    pl = registry.load("eurocodes-pl")
    assert pl.table("concreteMethods").ultimate.gammaC == 1.4
    verify = (ROOT / "eurocodes-pl" / "VERIFY.md").read_text(encoding="utf-8")
    assert "Uncertain" in verify


@pytest.mark.parametrize("pack_id", PACKS)
def test_service_combinations_have_unique_ids(pack_id):
    c = registry.load(pack_id).table("combinations")
    ids = [x.id for x in c.service]
    assert len(ids) == len(set(ids)), pack_id


def test_uk_service_combinations_have_unique_ids():
    """The UK annex replaces the parent's 6.14b-Q; its ``$remove`` names the parent's
    combination exactly, so the id is not listed twice."""
    c = registry.load("eurocodes-uk").table("combinations")
    ids = [x.id for x in c.service]
    assert len(ids) == len(set(ids))
    assert "Characteristic: G + Q + 0.5S + 0.6W" not in [x.name for x in c.service]
