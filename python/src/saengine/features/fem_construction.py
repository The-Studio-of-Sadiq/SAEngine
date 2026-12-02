"""Construction Loads and Shoring - Design tab (T17): the floors of a concrete building cast one
after another on shores and reshores, the load each floor and each shore level carries at every
stage (saengine.fem.shoring), and the floors' strength at their age against it.

The construction live load, the forms' weight, the combinations and the young concrete's
strength come from the project's code pack (``concreteTime.shoring`` and its strength gain);
a pack without them says so.
"""

from __future__ import annotations

from typing import Any

from saengine.features import (
    FeatureContext,
    FeatureInputError,
    feature,
    number,
    result,
    select,
    table,
)
from saengine.features.fem_common import load_bim, load_settings


def _floors_of(ctx: FeatureContext) -> int | None:
    bim = load_bim(ctx)
    stories = getattr(bim, "stories", None) if bim is not None else None
    return max(len(stories) - 1, 1) if stories else None


def _r(value: Any, digits: int = 2) -> Any:
    return round(float(value), digits) if value is not None else None


@feature(
    "design.shoringReshoring",
    "Shoring & Reshoring",
    part="fem",
    fields=[
        number(
            "floors",
            "Floors cast (0: the building's storeys)",
            0,
            min=0,
            max=200,
            help="Suspended floors cast one after another; 0 takes the storeys of 6 BIM.",
        ),
        number("cycle", "Floor cycle", 7, unit="days", min=1, max=60),
        number(
            "shored",
            "Shored levels",
            3,
            min=1,
            max=10,
            help="Levels of shores under the floor cast.",
        ),
        number(
            "reshored",
            "Reshored levels",
            0,
            min=0,
            max=10,
            help="Levels of reshores under the shores (put in snug after stripping).",
        ),
        number(
            "slab",
            "Slab self-weight D",
            4.8,
            unit="kPa",
            min=0.5,
            max=50,
            help="Thickness × unit weight of the fresh concrete (200 mm: about 4.8 kPa).",
        ),
        number(
            "formwork",
            "Forms (0: the code pack's)",
            0,
            unit="kPa",
            min=0,
            max=10,
        ),
        number(
            "live",
            "Construction live load (0: the code pack's)",
            0,
            unit="kPa",
            min=0,
            max=20,
        ),
        select(
            "stiffness",
            "Load sharing",
            [
                ("equal", "Equal floors (Grundy and Kabaila)"),
                ("age", "By each floor's modulus at its age"),
            ],
            "equal",
        ),
        number("fc", "Specified concrete strength f'c", 30, unit="MPa", min=10, max=100),
        number(
            "superimposed",
            "Superimposed dead load (design)",
            1.5,
            unit="kPa",
            min=0,
            max=50,
            help="With D and the live load: the factored load the floor is designed for, taken as "
            "its 28-day strength when the capacities below are 0.",
        ),
        number("designLive", "Live load (design)", 2.0, unit="kPa", min=0, max=50),
        number(
            "flexure",
            "28-day factored capacity in flexure (0: the design load)",
            0,
            unit="kPa",
            min=0,
            max=200,
        ),
        number(
            "shear",
            "28-day factored capacity in shear (0: the design load)",
            0,
            unit="kPa",
            min=0,
            max=200,
            help="One-way or punching shear of the floor as a uniform load: flat plates usually "
            "govern in punching at an early age.",
        ),
        number(
            "mechanical",
            "Reinforcement index q = ρ fy / f'c",
            0.08,
            min=0.01,
            max=0.5,
            help="Of the floor's main tension bars, for the young slab's flexural strength.",
        ),
        number("shoreLoad", "Shore safe working load (0: not checked)", 0, unit="kN", min=0),
        number("shoreArea", "Floor area per shore", 1.5, unit="m²", min=0.1, max=20),
        number("reshoreLoad", "Reshore safe working load (0: as the shores)", 0, unit="kN", min=0),
        number("reshoreArea", "Floor area per reshore (0: as the shores)", 0, unit="m²", min=0),
    ],
    help="Casts the floors one after another on shores and reshores and shares each load between "
    "the floors the shores join as their stiffness (Grundy and Kabaila 1963, simplified "
    "method): the load ratio of every floor and the shore forces at every stage, each floor "
    "checked at its age in flexure and shear under the code pack's combinations, the shores "
    "against their safe working load.",
)
def shoring_reshoring(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    from saengine.fem import shoring
    from saengine.report.clauses import in_force

    floors = int(values.get("floors") or 0) or _floors_of(ctx) or 6
    settings = load_settings(ctx)
    scheme = shoring.Scheme(
        floors=floors,
        cycle=float(values.get("cycle") or 7),
        shored=int(values.get("shored") or 1),
        reshored=int(values.get("reshored") or 0),
        slab=float(values.get("slab") or 0),
        formwork=float(values["formwork"]) if values.get("formwork") else None,
        live=float(values["live"]) if values.get("live") else None,
        stiffness=str(values.get("stiffness") or "equal"),
        fc=float(values.get("fc") or 30),
    )
    with in_force(ctx.root, settings) as problems:
        rule = shoring.rules()
        if rule is None:
            from saengine.codes import context as code_context

            raise FeatureInputError(
                "Construction loads and shoring are not covered by the code pack "
                f"{code_context.current().name}."
            )
        try:
            seq = shoring.sequence(scheme, rule)
        except ValueError as error:
            raise FeatureInputError(str(error)) from None
        design, design_combo = shoring.factored(
            rule,
            scheme.slab + float(values.get("superimposed") or 0),
            float(values.get("designLive") or 0),
        )
        capacity = shoring.Capacity(
            flexure=float(values.get("flexure") or 0) or design,
            shear=float(values.get("shear") or 0) or design,
            mechanical=float(values.get("mechanical") or 0.08),
            shore_load=float(values.get("shoreLoad") or 0) or None,
            shore_area=float(values.get("shoreArea") or 0) or None,
            reshore_load=float(values.get("reshoreLoad") or 0) or None,
            reshore_area=float(values.get("reshoreArea") or 0) or None,
        )
        found = shoring.check(seq, capacity, rule)

        clause = rule.source
    stages = []
    for st in seq.stages:
        row: dict[str, Any] = {
            "stage": st.index,
            "day": _r(st.day, 1),
            "operation": f"{st.operation} floor {st.floor}",
        }
        row["floors"] = ", ".join(
            f"{k}: {v[0] / seq.dead:.2f}" for k, v in st.slab.items() if st.ages[k] > 0
        )
        row["shores"] = ", ".join(
            f"{j}{'R' if kind == 'reshore' else ''}: {(d + lv) / seq.dead:.2f}"
            for j, (kind, d, lv) in st.shores.items()
        )
        stages.append(row)
    floor_rows = [
        {
            "floor": r["floor"],
            "peak": _r(r["peakRatio"], 3),
            "stage": r["stage"],
            "age": _r(r["age"], 1),
            "strength": _r(100 * r["strength"], 1),
            "wu": _r(r["factored"]),
            "combination": r["combination"],
            "flexureCap": _r(r.get("flexureCapacity")),
            "flexure": _r(r.get("flexure"), 3),
            "shearCap": _r(r.get("shearCapacity")),
            "shear": _r(r.get("shear"), 3),
            "ok": "OK" if r["utilisation"] <= 1.0 else "FAIL",
        }
        for r in found["floors"]
    ]
    shore_rows = [
        {
            "level": f"under floor {r['level']}",
            "kind": r["kind"],
            "stage": r["stage"],
            "force": _r(r["force"]),
            "ratio": _r(r["ratio"], 3),
            "perShore": _r(r["perShore"]),
            "capacity": _r(r["capacity"]),
            "utilisation": _r(r["utilisation"], 3),
            "ok": "in tension"
            if r["tension"]
            else ("OK" if (r["utilisation"] or 0) <= 1 else "FAIL"),
        }
        for r in found["shores"]
    ]
    gov = found["governing"] or {}
    notes = [
        (
            f"Construction live load {seq.live:g} kPa on the floor cast, forms {seq.formwork:g} kPa "
            f"({clause})."
        ),
        (
            f"28-day strength taken as the factored design load {design:.2f} kPa ({design_combo}) "
            "where no capacity is entered (a floor is at least as strong as its design load)."
        ),
        (
            "Load ratio: the load a floor carries over its own slab weight D. Shore forces in kPa of "
            "floor area; per shore times its tributary area (unfactored, against the safe working "
            "load)."
        ),
        (
            "Young floors: flexure × (1 - k q / r) / (1 - k q), shear × r^e with r = f'c(t) / f'c "
            f"(k = {float(rule.flexureBlock):g}, e = {float(rule.shearExponent):g}, the code "
            "pack's)."
        ),
        rule.note,
        *problems,
    ]
    return result(
        summary={
            "floors": floors,
            "stages": len(seq.stages),
            "peakLoadRatio": round(found["peakRatio"], 3),
            "utilisation": round(found["utilisation"], 3),
            "governing": (
                f"floor {gov['floor']} at stage {gov['stage']} ({gov['operation']})"
                if gov
                else None
            ),
            "ok": found["ok"],
        },
        tables=[
            table(
                "Floors: worst stage",
                [
                    ("floor", "Floor"),
                    ("peak", "Peak load ratio"),
                    ("stage", "Worst stage"),
                    ("age", "Age", "days"),
                    ("strength", "f'c(t) / f'c", "%"),
                    ("wu", "Factored load", "kPa"),
                    ("combination", "Combination"),
                    ("flexureCap", "Flexure capacity", "kPa"),
                    ("flexure", "Flexure ratio"),
                    ("shearCap", "Shear capacity", "kPa"),
                    ("shear", "Shear ratio"),
                    ("ok", "Result"),
                ],
                floor_rows,
            ),
            table(
                "Shore and reshore levels: worst stage",
                [
                    ("level", "Level"),
                    ("kind", "Kind"),
                    ("stage", "Stage"),
                    ("force", "Force", "kPa"),
                    ("ratio", "Of D"),
                    ("perShore", "Per shore", "kN"),
                    ("capacity", "Safe working load", "kN"),
                    ("utilisation", "Ratio"),
                    ("ok", "Result"),
                ],
                shore_rows,
            ),
            table(
                "Stages (floor: load ratio; shores under floor: force / D, R reshores)",
                [
                    ("stage", "Stage"),
                    ("day", "Day"),
                    ("operation", "Operation"),
                    ("floors", "Floors carry"),
                    ("shores", "Shores carry"),
                ],
                stages,
            ),
        ],
        notes=[n for n in notes if n],
    )
