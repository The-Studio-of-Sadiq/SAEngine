"""Existing Masonry - Design tab (T22): the assessment of existing unreinforced and confined
masonry piers (saengine.fem.existing_masonry): their in-plane strength by failure mode, drift
and out-of-plane slenderness, one pier entered by hand or every masonry wall pier of the run.

The method and every factor come from the project's code pack (``existing.masonry``); the
knowledge level and κ / CF from the project's existing building settings (Project Settings,
Analysis, Existing building), else the pack's default level.
"""

from __future__ import annotations

from typing import Any

from saengine.features import (
    FeatureContext,
    FeatureInputError,
    checkbox,
    feature,
    number,
    result,
    select,
    table,
)
from saengine.features.fem_common import load_settings

_MASONRY_FIELDS = [
    number("fm", "Masonry strength fm", 4.5, unit="MPa", min=0.5, max=40,
           help="Expected (mean) compressive strength from prism tests or the drawings."),
    number("shear", "Bed-joint shear vt / fvm0", 0.3, unit="MPa", min=0.01, max=5,
           help="In-place shear test strength (vt) or the initial shear strength fvm0, by "
           "the code pack's method."),
    number("tension", "Diagonal tension fdt / τ0", 0.0, unit="MPa", min=0, max=5,
           help="Diagonal tension strength (0: the mode is not checked)."),
]  # fmt: skip

_PLACES = [
    ("other", "Other storeys"),
    ("first", "First storey"),
    ("top", "Top storey"),
    ("single", "One-storey building"),
]

_CHECK_FIELDS = [
    select("level", "Performance level", [("", "The pack's main level"), ("IO", "IO"),
           ("LS", "LS"), ("CP", "CP"), ("DL", "DL"), ("SD", "SD"), ("NC", "NC")], "",
           help="A level of the code pack (IO / LS / CP or DL / SD / NC)."),
    number("s1", "S1 (0: strictest band)", 0, unit="g", min=0, max=3,
           help="The 1-s spectral acceleration that picks the out-of-plane h/t band."),
]  # fmt: skip


def _r(value: Any, digits: int = 2) -> Any:
    return round(float(value), digits) if value is not None else None


def _masonry(values: dict[str, Any]) -> Any:
    from saengine.fem import existing_masonry as em

    return em.Masonry(
        fm=float(values.get("fm") or 4.5),
        shear=float(values.get("shear") or 0.3),
        tension=float(values.get("tension") or 0),
    )


def _existing(settings: Any) -> Any:
    return getattr(getattr(settings, "analysis", None), "existingBuilding", None)


def _not_covered(error: Exception) -> FeatureInputError:
    return FeatureInputError(str(error))


@feature(
    "design.masonryPierAssessment",
    "Masonry Pier Assessment",
    part="fem",
    fields=[
        number("length", "Pier length L", 2.0, unit="m", min=0.1, max=50),
        number("height", "Effective height heff", 2.6, unit="m", min=0.1, max=20),
        number("thickness", "Thickness t", 0.25, unit="m", min=0.05, max=2),
        number("axial", "Axial load P (gravity)", 180, unit="kN", min=0, max=1e5),
        number("shearForce", "In-plane shear V", 100, unit="kN", min=0, max=1e5),
        checkbox(
            "fixed", "Fixed at both ends", True, help="Off: a cantilever pier (α 0.5, H0 = heff)."
        ),
        *_MASONRY_FIELDS,
        number("ties", "Tie columns (confined; 0: none)", 0, min=0, max=10),
        number("tieWidth", "Tie column width", 0.25, unit="m", min=0.1, max=1),
        number("tieDepth", "Tie column depth", 0.25, unit="m", min=0.1, max=1),
        number("tieFc", "Tie column f'c", 20, unit="MPa", min=10, max=80),
        number("drift", "Drift (0: not checked)", 0, unit="rad", min=0, max=0.1),
        select("place", "Wall's place (out of plane)", _PLACES, "other"),
        *_CHECK_FIELDS,
    ],
    help="An existing masonry pier's in-plane strength by failure mode (rocking, sliding, toe "
    "crushing, diagonal tension or the pack's), the governing one against the shear, the drift "
    "limits and the out-of-plane h/t, by the code pack's existing masonry rules.",
)
def masonry_pier_assessment(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """One masonry pier entered by hand."""
    from saengine.fem import existing_masonry as em
    from saengine.report.clauses import in_force

    ties = int(values.get("ties") or 0)
    pier = em.Pier(
        length=float(values.get("length") or 2.0),
        height=float(values.get("height") or 2.6),
        thickness=float(values.get("thickness") or 0.25),
        axial=float(values.get("axial") or 0),
        fixed=bool(values.get("fixed", True)),
        ties=em.TieColumns(
            ties,
            float(values.get("tieWidth") or 0.25),
            float(values.get("tieDepth") or 0.25),
            float(values.get("tieFc") or 20),
        )
        if ties
        else None,
    )
    settings = load_settings(ctx)
    with in_force(ctx.root, settings):
        try:
            a = em.assess(
                pier,
                _masonry(values),
                float(values.get("shearForce") or 0),
                existing=_existing(settings),
                level=str(values.get("level") or "") or None,
                drift=float(values["drift"]) if values.get("drift") else None,
                place=str(values.get("place") or "other"),
                s1=float(values["s1"]) if values.get("s1") else None,
            )
        except (em.NotCovered, ValueError) as error:
            raise _not_covered(error) from None
    modes = [
        {
            "mode": m.label,
            "controlled": m.controlled,
            "strength": _r(m.strength),
            "utilisation": _r(m.utilisation, 3),
            "formula": m.formula,
        }
        for m in a.modes
    ]
    checks = [
        {
            "check": f"In plane: {a.governing.label}",
            "demand": _r(a.demand),
            "capacity": _r(a.governing.strength),
            "utilisation": _r(a.utilisation, 3),
            "ok": "OK" if a.utilisation <= 1 else "FAIL",
        },
        {
            "check": "Out of plane h/t",
            "demand": _r(a.out_of_plane["ratio"]),
            "capacity": _r(a.out_of_plane["limit"]),
            "utilisation": _r(a.out_of_plane["utilisation"], 3),
            "ok": "OK" if a.out_of_plane["ok"] else "FAIL",
        },
        *[
            {
                "check": f"Drift ({d['mode']})",
                "demand": _r(d["drift"], 5),
                "capacity": _r(d["limit"], 5),
                "utilisation": _r(d["utilisation"], 3),
                "ok": "OK" if d["ok"] else "FAIL",
            }
            for d in a.drift
        ],
    ]
    return result(
        summary={
            "governing": a.governing.label,
            "utilisation": _r(a.utilisation, 3),
            "ok": a.ok,
            "knowledge": a.knowledge,
            "kappa": a.kappa,
        },
        tables=[
            table(
                "Strength by mode (× κ)",
                [
                    ("mode", "Mode"),
                    ("controlled", "Controlled"),
                    ("strength", "Strength (kN)"),
                    ("utilisation", "V / strength"),
                    ("formula", "Formula"),
                ],
                modes,
            ),
            table(
                "Checks",
                [
                    ("check", "Check"),
                    ("demand", "Demand"),
                    ("capacity", "Capacity"),
                    ("utilisation", "Utilisation"),
                    ("ok", "Result"),
                ],
                checks,
            ),
        ],
        notes=[f"Knowledge level: {a.knowledge}, κ {a.kappa:g}, CF {a.cf:g}.", *a.notes],
    )


@feature(
    "design.masonryWallsAssessment",
    "Masonry Walls Assessment",
    part="fem",
    requires_project=True,
    fields=[
        *_MASONRY_FIELDS,
        number("drift", "Storey drift (0: not checked)", 0, unit="rad", min=0, max=0.1),
        *_CHECK_FIELDS,
    ],
    help="Every masonry wall pier of the run assessed as an existing pier: its length, height "
    "and thickness from the model, its axial load and shear from the governing combination of "
    "the design, the tested masonry strengths entered here.",
)
def masonry_walls_assessment(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Every masonry pier of the run's design."""
    from saengine.features.fem_design import _run_design_checks
    from saengine.fem import existing_masonry as em
    from saengine.report.clauses import in_force

    found = _run_design_checks(ctx)
    walls = [
        e
        for e in found.get("elements", [])
        if e.get("kind") == "wall" and str(e.get("wallType", "")).startswith("masonry")
    ]
    if not walls:
        raise FeatureInputError("The run has no masonry walls to assess.")
    settings = load_settings(ctx)
    storeys = sorted({str(p.get("storey", "")) for w in walls for p in w.get("piers", [])})
    rows: list[dict[str, Any]] = []
    notes: list[str] = []
    worst = 0.0
    with in_force(ctx.root, settings):
        if em.rules() is None:
            raise _not_covered(em.NotCovered("the code pack does not cover existing masonry"))
        for w in walls:
            for p in w.get("piers", []):
                forces = p.get("forces") or {}
                height = float(p.get("height") or w.get("height") or 0) / 1e3
                if not forces or height <= 0:
                    notes.append(f"{p.get('id')}: no forces or height, not assessed")
                    continue
                storey = str(p.get("storey", ""))
                place = (
                    "single"
                    if len(storeys) == 1
                    else "first"
                    if storey == storeys[0]
                    else "top"
                    if storey == storeys[-1]
                    else "other"
                )
                pier = em.Pier(
                    length=float(p["lw"]) / 1e3,
                    height=height,
                    thickness=float(p["tw"]) / 1e3,
                    axial=max(0.0, float(forces.get("P", 0))),
                    fixed=True,
                )
                try:
                    a = em.assess(
                        pier,
                        _masonry(values),
                        abs(float(forces.get("V2", 0))),
                        existing=_existing(settings),
                        level=str(values.get("level") or "") or None,
                        drift=float(values["drift"]) if values.get("drift") else None,
                        place=place,
                        s1=float(values["s1"]) if values.get("s1") else None,
                    )
                except (em.NotCovered, ValueError) as error:
                    notes.append(f"{p.get('id')}: {error}")
                    continue
                worst = max(worst, a.utilisation, a.out_of_plane["utilisation"])
                rows.append(
                    {
                        "pier": p.get("id"),
                        "storey": storey,
                        "combination": forces.get("combination", ""),
                        "P": _r(pier.axial),
                        "V": _r(a.demand),
                        "governing": a.governing.label,
                        "strength": _r(a.governing.strength),
                        "utilisation": _r(a.utilisation, 3),
                        "ht": _r(a.out_of_plane["ratio"], 1),
                        "htLimit": _r(a.out_of_plane["limit"], 1),
                        "ok": "OK" if a.ok else "FAIL",
                    }
                )
                last = a
    if not rows:
        raise FeatureInputError("No masonry pier could be assessed: " + "; ".join(notes))
    return result(
        summary={
            "piers": len(rows),
            "utilisation": _r(worst, 3),
            "failed": sum(r["ok"] == "FAIL" for r in rows),
        },
        tables=[
            table(
                "Masonry piers",
                [
                    ("pier", "Pier"),
                    ("storey", "Storey"),
                    ("combination", "Combination"),
                    ("P", "P (kN)"),
                    ("V", "V (kN)"),
                    ("governing", "Governing mode"),
                    ("strength", "Strength × κ (kN)"),
                    ("utilisation", "Utilisation"),
                    ("ht", "h/t"),
                    ("htLimit", "h/t limit"),
                    ("ok", "Result"),
                ],
                rows,
            )
        ],
        notes=[
            (
                "Piers fixed at both ends (α 1, H0 = heff / 2); forces of the design's governing "
                "combination of each pier."
            ),
            f"Knowledge level: {last.knowledge}, κ {last.kappa:g}, CF {last.cf:g}.",
            *last.notes,
            *notes,
        ],
    )
