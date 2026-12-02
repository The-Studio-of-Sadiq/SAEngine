"""Loads ribbon: member, slab, equipment and environmental gravity loads."""

from __future__ import annotations

import math

from saengine.features import (
    FeatureContext,
    FeatureInputError,
    checkbox,
    feature,
    number,
    result,
    select,
    table,
    text,
)
from saengine.features.plan_common import (
    loads_data,
    member_rows,
    plan_data,
    profile,
    story_map,
)

_CASES = [("D", "Dead"), ("SD", "Superimposed dead"), ("L", "Live"), ("Lr", "Roof live")]


def _case_ids(ctx: FeatureContext) -> set[str]:
    """The load cases a member load may be in: the built-in ones and, with a project, its own
    load patterns (issue #301; the ribbon's case pickers list them too)."""
    from saengine.library.load_patterns import pattern_ids

    built_in = {case for case, _ in _CASES}
    return built_in | pattern_ids(ctx.settings()) if ctx.root else built_in


@feature(
    "planLoads.slabLoad",
    "Slab Load",
    part="floorPlan",
    fields=[
        text("slabId", "Slab id", "S1"),
        number("intensityKpa", "Area load", 2.0, unit="kPa", min=0),
        select("case", "Load case", _CASES, "L"),
    ],
    requires_project=False,
)
def slab_load(ctx: FeatureContext, values: dict) -> dict:
    """Convert a uniform slab pressure to panel load using the modelled slab area."""
    plan = plan_data(ctx)
    rows = [r for r in member_rows(plan) if r["category"] == "slab"]
    slab = next((r for r in rows if r["id"] == values["slabId"]), None)
    if slab is None:
        raise FeatureInputError("Choose an existing slab id.")
    return result(
        summary={
            "slabId": slab["id"],
            "areaM2": slab["areaM2"],
            "intensityKpa": values["intensityKpa"],
            "resultantKn": slab["areaM2"] * values["intensityKpa"],
            "case": values["case"],
        },
        notes=[
            "Uniform vertical pressure; total force is intensity multiplied by the floor-plan polygon area."
        ],
    )


def _numbers(raw: str, what: str) -> list[float]:
    try:
        out = [float(v) for v in raw.replace(";", ",").split(",") if v.strip()]
    except ValueError as exc:
        raise FeatureInputError(f"{what}: enter numbers separated by commas.") from exc
    if not out or any(v <= 0 for v in out):
        raise FeatureInputError(f"{what}: enter one or more positive numbers.")
    return out


@feature(
    "planLoads.livePattern",
    "Live Pattern",
    part="floorPlan",
    fields=[
        text("spanIds", "Beam ids in order along the line (blank: the lengths below)", ""),
        text("spanLengthsM", "Span lengths (m, comma-separated)", "6,6,6,6"),
        number("deadKnM", "Dead load (service)", 20.0, unit="kN/m", min=0),
        number("liveKnM", "Live load (service)", 12.0, unit="kN/m", min=0),
        select(
            "system",
            "System",
            [
                ("beam", "Continuous beam"),
                ("oneWay", "One-way slab strip"),
                ("flat", "Two-way slab (equivalent frame)"),
            ],
            "beam",
        ),
    ],
    requires_project=False,
)
def live_pattern(ctx: FeatureContext, values: dict) -> dict:
    """The live load arrangements of a continuous line of spans by the code pack: the full load,
    odd and even spans and each pair of adjacent spans, the loaded spans at the gravity
    combination's factors and the unloaded spans at the pack's dead load factor; the support
    and span moments of each (three-moment equation, knife-edge supports) and the governing
    arrangement of every span and support."""
    from saengine.fem import load_checks as lc
    from saengine.fem.pattern_live import patterns_required

    ids = [s.strip() for s in values["spanIds"].split(",") if s.strip()]
    if ids:
        if ctx.root is None:
            raise FeatureInputError("Open a project to use beam ids, or leave them blank.")
        beams = {r["id"]: r for r in member_rows(plan_data(ctx)) if r["category"] == "beam"}
        missing = [i for i in ids if i not in beams]
        if missing:
            raise FeatureInputError(f"Unknown beam id(s): {', '.join(missing)}.")
        lengths = [beams[i]["lengthM"] for i in ids]
    else:
        lengths = _numbers(values["spanLengthsM"], "Span lengths")
        ids = [f"Span {i + 1}" for i in range(len(lengths))]
    dead, live = values["deadKnM"], values["liveKnM"]
    needed, why = patterns_required(values["system"], dead, live)
    factors = lc.gravity_factors()
    if factors is None:
        raise FeatureInputError("The code pack has no gravity load combinations.")
    combo, gd, gl = factors
    gu, unloaded_why = lc.unloaded_dead_factor(gd)
    if gu is None:
        raise FeatureInputError(unloaded_why)
    loaded_w, unloaded_w = gd * dead + gl * live, gu * dead
    arrangements = lc.pattern_masks(len(lengths)) if needed else [("All", [True] * len(lengths))]
    span_best = [{"max": -math.inf, "by": ""} for _ in lengths]
    support_best = [{"min": math.inf, "by": ""} for _ in range(len(lengths) + 1)]
    rows = []
    for name, mask in arrangements:
        loads = [loaded_w if m else unloaded_w for m in mask]
        moments = lc.span_moments(lengths, loads)
        for i, m in enumerate(moments):
            if m["span"] > span_best[i]["max"]:
                span_best[i] = {"max": m["span"], "by": name}
            for j, value in ((i, m["left"]), (i + 1, m["right"])):
                if value < support_best[j]["min"]:
                    support_best[j] = {"min": value, "by": name}
        rows.append(
            {
                "arrangement": name,
                "loaded": ", ".join(ids[i] for i, m in enumerate(mask) if m),
                "maxSpanKnm": max(m["span"] for m in moments),
                "maxSupportKnm": min(min(m["left"], m["right"]) for m in moments),
            }
        )
    full = lc.span_moments(lengths, [loaded_w] * len(lengths))
    governing = [
        {
            "span": ids[i],
            "lengthM": lengths[i],
            "spanMaxKnm": span_best[i]["max"],
            "spanBy": span_best[i]["by"],
            "allLoadedKnm": full[i]["span"],
            "supportLeftKnm": support_best[i]["min"],
            "supportLeftBy": support_best[i]["by"],
        }
        for i in range(len(lengths))
    ]
    full_max = max(m["span"] for m in full)
    pattern_max = max(g["spanMaxKnm"] for g in governing)
    return result(
        summary={
            "spanCount": len(lengths),
            "arrangements": len(arrangements),
            "patternsRequired": needed,
            "loadedKnM": loaded_w,
            "unloadedKnM": unloaded_w,
            "maxSpanMomentKnm": pattern_max,
            "maxSupportMomentKnm": min(s["min"] for s in support_best),
            "patternIncreasePct": (pattern_max / full_max - 1) * 100 if full_max > 0 else 0.0,
            "combination": combo,
        },
        tables=[
            table(
                "Live load arrangements",
                [
                    ("arrangement", "Arrangement"),
                    ("loaded", "Spans with live load"),
                    ("maxSpanKnm", "Largest span moment", "kNm"),
                    ("maxSupportKnm", "Largest support moment", "kNm"),
                ],
                rows,
            ),
            table(
                "Governing arrangement per span",
                [
                    ("span", "Span"),
                    ("lengthM", "Length", "m"),
                    ("spanMaxKnm", "Span moment", "kNm"),
                    ("spanBy", "Governing"),
                    ("allLoadedKnm", "All spans loaded", "kNm"),
                    ("supportLeftKnm", "Left support moment", "kNm"),
                    ("supportLeftBy", "Governing"),
                ],
                governing,
            ),
        ],
        notes=[
            why,
            f"Loaded spans: {gd:g} D + {gl:g} L ({combo}); {unloaded_why}.",
            (
                "Moments of a continuous beam on knife-edge supports with pinned ends (the "
                "three-moment equation), for comparing the arrangements; the analysis model's "
                "LP cases give the design forces."
            ),
        ],
    )


@feature(
    "planLoads.patternRanges",
    "Pattern Ranges",
    part="floorPlan",
    fields=[
        text("spanIds", "Ordered span ids", "B1,B2,B3,B4"),
        number("firstLoaded", "First loaded span number", 1, min=1),
        number("lastLoaded", "Last loaded span number", 4, min=1),
        number("stride", "Load every N spans", 2, min=1),
    ],
)
def pattern_ranges(ctx: FeatureContext, values: dict) -> dict:
    """Build explicit loaded and unloaded span ranges for a repeated loading pattern."""
    spans = [part.strip() for part in values["spanIds"].split(",") if part.strip()]
    first, last, stride = (
        int(values["firstLoaded"]),
        int(values["lastLoaded"]),
        int(values["stride"]),
    )
    if last < first:
        raise FeatureInputError("Last loaded span must be at or after the first loaded span.")
    rows = [
        {
            "span": span,
            "sequence": i + 1,
            "loaded": first <= i + 1 <= last and (i + 1 - first) % stride == 0,
        }
        for i, span in enumerate(spans)
    ]
    return result(
        summary={"loadedSpanCount": sum(row["loaded"] for row in rows), "spanCount": len(rows)},
        tables=[
            table(
                "Pattern range",
                [("span", "Span"), ("sequence", "Sequence"), ("loaded", "Loaded")],
                rows,
            )
        ],
    )


@feature(
    "planLoads.loadGroups",
    "Load Groups",
    part="floorPlan",
    fields=[
        text("name", "Load group name", "Floor gravity"),
        text("cases", "Case ids (comma-separated)", "D,SD,L"),
        select(
            "combination",
            "Combination rule",
            [("sum", "Sum"), ("envelope", "Envelope maximum"), ("separate", "Keep separate")],
        ),
    ],
    requires_project=False,
)
def load_groups(ctx: FeatureContext, values: dict) -> dict:
    """Validate a named load group against the load cases supported by the member-load model."""
    cases = [item.strip() for item in values["cases"].split(",") if item.strip()]
    allowed = _case_ids(ctx)
    unknown = sorted(set(cases) - allowed)
    if not cases or unknown:
        raise FeatureInputError(
            f"Enter known load case ids; unknown: {', '.join(unknown) if unknown else 'none were entered'}."
        )
    return result(
        summary={
            "group": values["name"],
            "caseCount": len(cases),
            "combination": values["combination"],
        },
        tables=[
            table(
                "Load group cases",
                [("order", "Order"), ("case", "Case")],
                [{"order": i + 1, "case": case} for i, case in enumerate(cases)],
            )
        ],
    )


@feature(
    "planLoads.loadSummary",
    "Load Summary",
    part="floorPlan",
    fields=[select("case", "Case filter", [("all", "All cases"), *_CASES], "all")],
)
def load_summary(ctx: FeatureContext, values: dict) -> dict:
    """Summarise stored member loads by case, storey and calculated force."""
    plan = plan_data(ctx)
    data = loads_data(ctx)
    member = {row["id"]: row for row in member_rows(plan)}
    wall_types = {wall["id"]: wall for wall in data.get("wallTypes", [])}
    story_map(plan)
    totals: dict[tuple[str, str], float] = {}
    rows = []
    for item in data.get("loads", []):
        case = item.get("case", "SD")
        if values["case"] != "all" and case != values["case"]:
            continue
        m = member.get(item.get("member"))
        if m is None:
            continue
        force = 0.0
        if item.get("kind", "line") == "point":
            force = float(item.get("value", 0))
        elif item.get("value") is not None:
            force = float(item["value"]) * float(m.get("lengthM", 0))
        elif item.get("wall"):
            wall = wall_types.get(item["wall"].get("type"))
            if wall:
                area_weight = (
                    float(wall["unitWeight"]) * float(wall["thickness"])
                    + float(wall.get("plasterUnitWeight", 23))
                    * float(wall.get("plaster", 0))
                    * int(wall.get("plasterFaces", 2))
                ) / 1000
                height = float(item["wall"].get("height", 0))
                force = (
                    area_weight
                    * height
                    / 1000
                    * (1 - float(item["wall"].get("openings", 0)) / 100)
                    * float(m.get("lengthM", 0))
                )
        storey = m.get("story", "")
        totals[(case, storey)] = totals.get((case, storey), 0) + force
        rows.append(
            {
                "loadId": item.get("id"),
                "member": item.get("member"),
                "case": case,
                "storey": storey,
                "resultantKn": force,
            }
        )
    summary_rows = [
        {"case": case, "storey": storey, "resultantKn": force}
        for (case, storey), force in sorted(totals.items())
    ]
    return result(
        summary={"loadCount": len(rows), "resultantKn": sum(item["resultantKn"] for item in rows)},
        tables=[
            table(
                "Load by record",
                [
                    ("loadId", "Load"),
                    ("member", "Member"),
                    ("case", "Case"),
                    ("storey", "Storey"),
                    ("resultantKn", "Resultant", "kN"),
                ],
                rows,
            ),
            table(
                "Load by case and storey",
                [("case", "Case"), ("storey", "Storey"), ("resultantKn", "Resultant", "kN")],
                summary_rows,
            ),
        ],
    )


@feature(
    "planLoads.loadArrows",
    "Load Arrows",
    part="floorPlan",
    fields=[
        select("scale", "Arrow scale", [("force", "Scale to load"), ("equal", "Equal size")]),
        number("referenceKn", "Reference force", 10, unit="kN", min=0.01),
    ],
)
def load_arrows(ctx: FeatureContext, values: dict) -> dict:
    """Create arrow direction, magnitude and display-length data for stored loads."""
    plan = plan_data(ctx)
    data, members = loads_data(ctx), {row["id"]: row for row in member_rows(plan)}
    rows = []
    for item in data.get("loads", []):
        m = members.get(item.get("member"))
        if m is None:
            continue
        magnitude = float(item.get("value") or 0)
        rows.append(
            {
                "loadId": item.get("id"),
                "member": m["id"],
                "direction": "down"
                if item.get("kind", "line") == "line" or item.get("distance") is None
                else "down at beam station",
                "magnitude": magnitude,
                "arrowScale": min(1.0, magnitude / values["referenceKn"])
                if values["scale"] == "force"
                else 1.0,
            }
        )
    return result(
        summary={"arrowCount": len(rows), "scaleMode": values["scale"]},
        tables=[
            table(
                "Load arrow data",
                [
                    ("loadId", "Load"),
                    ("member", "Member"),
                    ("direction", "Direction"),
                    ("magnitude", "Input value"),
                    ("arrowScale", "Relative arrow length"),
                ],
                rows,
            )
        ],
    )


@feature(
    "planLoads.loadCheck",
    "Load Check",
    part="floorPlan",
    fields=[
        checkbox("checkMemberExists", "Check member references", True),
        checkbox("checkCase", "Check load cases", True),
        number("zeroTolerance", "Near-zero load tolerance", 0.001, unit="kN", min=0),
    ],
)
def load_check(ctx: FeatureContext, values: dict) -> dict:
    """Find stored loads with deleted member references, unsupported cases or negligible values."""
    plan, data = plan_data(ctx), loads_data(ctx)
    known = {row["id"] for row in member_rows(plan)}
    cases = _case_ids(ctx)
    issues = []
    for item in data.get("loads", []):
        if values["checkMemberExists"] and item.get("member") not in known:
            issues.append(
                {
                    "loadId": item.get("id"),
                    "issue": "member reference is missing",
                    "member": item.get("member"),
                }
            )
        if values["checkCase"] and item.get("case", "SD") not in cases:
            issues.append(
                {
                    "loadId": item.get("id"),
                    "issue": "unknown load case",
                    "member": item.get("member"),
                }
            )
        load_value = float(item.get("value") or 0)
        if abs(load_value) <= values["zeroTolerance"]:
            issues.append(
                {
                    "loadId": item.get("id"),
                    "issue": "load is at or below the near-zero threshold",
                    "member": item.get("member"),
                }
            )
    return result(
        summary={"loadCount": len(data.get("loads", [])), "issueCount": len(issues)},
        tables=[
            table(
                "Load validation issues",
                [("loadId", "Load"), ("member", "Member"), ("issue", "Issue")],
                issues,
            )
        ],
    )


@feature(
    "planLoads.linearLoad",
    "Linear Load",
    part="floorPlan",
    fields=[
        text("beamId", "Beam id", "B1"),
        number("intensityKnPerM", "Uniform intensity", 5, unit="kN/m", min=0),
        number("startRatio", "Start ratio", 0, min=0, max=1),
        number("endRatio", "End ratio", 1, min=0, max=1),
    ],
)
def linear_load(ctx: FeatureContext, values: dict) -> dict:
    """Calculate the resultant of a uniform load over a selected portion of a beam."""
    _, rows = profile(ctx)
    beam = next((r for r in rows if r["id"] == values["beamId"] and r["category"] == "beam"), None)
    if beam is None or values["endRatio"] <= values["startRatio"]:
        raise FeatureInputError(
            "Choose an existing beam and an end ratio greater than the start ratio."
        )
    length = beam["lengthM"] * (values["endRatio"] - values["startRatio"])
    return result(
        summary={
            "loadedLengthM": length,
            "resultantKn": values["intensityKnPerM"] * length,
            "centroidFromBeamStartM": beam["lengthM"]
            * (values["startRatio"] + values["endRatio"])
            / 2,
        }
    )


@feature(
    "planLoads.trapezoidalLoad",
    "Trapezoidal Load",
    part="floorPlan",
    fields=[
        text("beamId", "Beam id", "B1"),
        number("startKnPerM", "Start intensity", 0, unit="kN/m", min=0),
        number("endKnPerM", "End intensity", 10, unit="kN/m", min=0),
    ],
)
def trapezoidal_load(ctx: FeatureContext, values: dict) -> dict:
    """Integrate a linearly varying beam load and locate its centroid."""
    _, rows = profile(ctx)
    beam = next((r for r in rows if r["id"] == values["beamId"] and r["category"] == "beam"), None)
    if beam is None:
        raise FeatureInputError("Choose an existing beam id.")
    w0, w1, length = values["startKnPerM"], values["endKnPerM"], beam["lengthM"]
    resultant = (w0 + w1) * length / 2
    centroid = length * (w0 + 2 * w1) / (3 * (w0 + w1)) if w0 + w1 else length / 2
    return result(
        summary={
            "spanM": length,
            "resultantKn": resultant,
            "centroidFromStartM": centroid,
            "startIntensityKnPerM": w0,
            "endIntensityKnPerM": w1,
        }
    )


@feature(
    "planLoads.patchLoad",
    "Patch Load",
    part="floorPlan",
    fields=[
        text("slabId", "Slab id", "S1"),
        number("widthM", "Patch width", 1, unit="m", min=0.01),
        number("lengthM", "Patch length", 1, unit="m", min=0.01),
        number("intensityKpa", "Patch pressure", 5, unit="kPa", min=0),
    ],
)
def patch_load(ctx: FeatureContext, values: dict) -> dict:
    """Calculate patch load area and resultant, checking it fits within the slab polygon area."""
    _, rows = profile(ctx)
    slab = next((r for r in rows if r["id"] == values["slabId"] and r["category"] == "slab"), None)
    if slab is None:
        raise FeatureInputError("Choose an existing slab id.")
    area = values["widthM"] * values["lengthM"]
    if area > slab["areaM2"]:
        raise FeatureInputError("Patch area exceeds the selected slab's total area.")
    return result(
        summary={
            "patchAreaM2": area,
            "slabAreaM2": slab["areaM2"],
            "resultantKn": area * values["intensityKpa"],
            "areaFraction": area / slab["areaM2"],
        }
    )


@feature(
    "planLoads.projectedLoad",
    "Projected Load",
    part="floorPlan",
    fields=[
        select(
            "loadKind",
            "Load",
            [
                ("dead", "Dead load"),
                ("roofLive", "Roof live load"),
                ("snow", "Snow"),
                ("wind", "Wind"),
            ],
            "roofLive",
        ),
        number("value", "Load as the code gives it", 1.2, unit="kPa"),
        number("slopeDeg", "Roof slope from horizontal", 30, unit="°", min=0, max=89.9),
        number("planAreaM2", "Horizontal projected area", 20, unit="m²", min=0),
    ],
    requires_project=False,
)
def projected_load(ctx: FeatureContext, values: dict) -> dict:
    """A roof load on a slope in every form the model needs: per horizontal projection, per
    sloping area, and the sloping load's parts normal and along the surface; which form the
    code's value is in comes from the code pack (dead loads per actual area, roof live and snow
    per horizontal projection, wind normal to the surface). The total force is the same in every
    form."""
    from saengine.fem import load_checks as lc

    slope = values["slopeDeg"]
    if slope > lc.SLOPE_GUARD:
        raise FeatureInputError(
            f"A surface steeper than {lc.SLOPE_GUARD:g}° is a wall: give its load per wall area "
            "(SAEngine practice)."
        )
    kind = values["loadKind"]
    basis = lc.projection_basis(kind)
    if basis is None:
        raise FeatureInputError(lc.not_covered(f"the {kind} load on a slope"))
    q = lc.project_load(values["value"], slope, basis)
    area_h = values["planAreaM2"]
    area_s = area_h / math.cos(math.radians(slope))
    total_h = q["horizontal"] * area_h
    total_s = q["surface"] * area_s
    rows = [
        {"form": "per horizontal projection q_h", "value": q["horizontal"]},
        {"form": "per sloping area q_s", "value": q["surface"]},
        {"form": "normal to the surface q_n", "value": q["normal"]},
        {"form": "along the surface q_t", "value": q["tangential"]},
    ]
    return result(
        summary={
            "basis": basis,
            "horizontalKpa": q["horizontal"],
            "surfaceKpa": q["surface"],
            "normalKpa": q["normal"],
            "tangentialKpa": q["tangential"],
            "projectionFactor": q["horizontal"] / q["surface"] if q["surface"] else None,
            "totalKn": total_h,
            "slopingAreaM2": area_s,
            "forceBalanceErrorKn": abs(total_h - total_s),
        },
        tables=[table("Load on the slope", [("form", "Form"), ("value", "Load", "kPa")], rows)],
        notes=[
            f"The pack gives the {kind} load per {basis} "
            f"({'surface (sloping) area' if basis == 'surface' else basis}): "
            + lc.cite(f"projection.{kind}"),
            (
                "The total force is q_h × horizontal area = q_s × sloping area; gravity loads act "
                "vertically, wind normal to the surface (its horizontal part is q_n tan θ per "
                "horizontal projection)."
            ),
        ],
    )


@feature(
    "planLoads.areaLoadDirection",
    "Area Load Direction",
    part="floorPlan",
    fields=[
        number("intensityKpa", "Area load intensity", 2, unit="kPa", min=0),
        number("slopeDeg", "Surface slope", 0, unit="°", min=0, max=90),
        select(
            "direction",
            "Load direction",
            [("vertical", "Global vertical"), ("normal", "Normal to surface")],
        ),
    ],
    requires_project=False,
)
def area_load_direction(ctx: FeatureContext, values: dict) -> dict:
    """Resolve vertical and surface-normal components of an area load on a sloped plane."""
    theta = math.radians(values["slopeDeg"])
    if values["direction"] == "vertical":
        vertical, horizontal = values["intensityKpa"], 0.0
    else:
        vertical = values["intensityKpa"] * math.cos(theta)
        horizontal = values["intensityKpa"] * math.sin(theta)
    return result(
        summary={
            "verticalComponentKpa": vertical,
            "horizontalComponentKpa": horizontal,
            "direction": values["direction"],
        }
    )


@feature(
    "planLoads.wallSelfLoad",
    "Wall Self Load",
    part="floorPlan",
    fields=[
        number("heightMm", "Wall height", 3000, unit="mm", min=1),
        number("thicknessMm", "Wall thickness", 150, unit="mm", min=1),
        number("densityKnPerM3", "Wall density", 18, unit="kN/m³", min=0),
        number("plasterMm", "Plaster on each face", 12, unit="mm", min=0),
        number("plasterDensity", "Plaster density", 23, unit="kN/m³", min=0),
    ],
)
def wall_self_load(ctx: FeatureContext, values: dict) -> dict:
    """Derive wall line load per metre including plaster on both faces."""
    masonry = values["heightMm"] * values["thicknessMm"] * values["densityKnPerM3"] / 1_000_000
    plaster = values["heightMm"] * 2 * values["plasterMm"] * values["plasterDensity"] / 1_000_000
    return result(
        summary={
            "masonryKnPerM": masonry,
            "plasterKnPerM": plaster,
            "totalLineLoadKnPerM": masonry + plaster,
        }
    )


@feature(
    "planLoads.stairLoad",
    "Stair Load",
    part="floorPlan",
    fields=[
        number("riserMm", "Riser R", 150, unit="mm", min=50, max=300),
        number("goingMm", "Going (tread) G", 250, unit="mm", min=100, max=500),
        number("waistMm", "Waist thickness t", 150, unit="mm", min=50),
        number("runM", "Flight going on plan", 3.0, unit="m", min=0.1),
        number("widthM", "Flight width", 1.2, unit="m", min=0.1),
        number("landingAreaM2", "Landing area", 2.4, unit="m²", min=0),
        number("landingThicknessMm", "Landing thickness", 150, unit="mm", min=0),
        number("finishKpa", "Floor finish", 1.0, unit="kPa", min=0),
        number("reinforcementPercent", "Main reinforcement (RC unit weight)", 1.0, unit="%", min=0),
        checkbox("dwelling", "One- or two-family dwelling stair", False),
    ],
    requires_project=False,
)
def stair_load(ctx: FeatureContext, values: dict) -> dict:
    """The gravity loads of a straight flight and its landing per plan area: the waist γ t / cos θ
    and the steps γ R / 2 (cos θ = G / √(R² + G²)), the finish, and the stair live load of the
    code pack (its dwelling row for one- and two-family houses), with the unit weight of
    reinforced concrete and the gravity combination of the pack."""
    from saengine.codes import context as code_context
    from saengine.fem import load_checks as lc

    gamma, gamma_why = lc.concrete_weight(values["reinforcementPercent"])
    if gamma is None:
        raise FeatureInputError(gamma_why)
    pack = code_context.current()
    uses = pack.table("areaLoads").uses if pack.has("areaLoads") else {}
    key = "stairsDwelling" if values["dwelling"] else "stairs"
    if key not in uses:
        raise FeatureInputError(lc.not_covered("the live load on stairs"))
    live_row = uses[key]
    live = float(live_row.live)
    factors = lc.gravity_factors()
    if factors is None:
        raise FeatureInputError("The code pack has no gravity load combinations.")
    combo, gd, gl = factors
    flight = lc.stair_dead(gamma, values["waistMm"], values["riserMm"], values["goingMm"])
    flight_dead = flight["total"] + values["finishKpa"]
    landing_dead = gamma * values["landingThicknessMm"] / 1000 + values["finishKpa"]
    flight_area = values["runM"] * values["widthM"]
    flight_d = flight_dead * flight_area
    landing_d = landing_dead * values["landingAreaM2"]
    live_kn = live * (flight_area + values["landingAreaM2"])
    dead_kn = flight_d + landing_d
    rows = [
        {"part": "Waist γ t / cos θ", "flight": flight["waist"], "landing": None},
        {"part": "Steps γ R / 2", "flight": flight["steps"], "landing": None},
        {"part": "Slab γ t", "flight": None, "landing": landing_dead - values["finishKpa"]},
        {"part": "Finish", "flight": values["finishKpa"], "landing": values["finishKpa"]},
        {"part": "Dead load", "flight": flight_dead, "landing": landing_dead},
        {"part": "Live load", "flight": live, "landing": live},
        {
            "part": f"Factored ({combo})",
            "flight": gd * flight_dead + gl * live,
            "landing": gd * landing_dead + gl * live,
        },
    ]
    return result(
        summary={
            "slopeDeg": flight["slope"],
            "unitWeightKnM3": gamma,
            "flightDeadKpa": flight_dead,
            "landingDeadKpa": landing_dead,
            "liveKpa": live,
            "deadKn": dead_kn,
            "liveKn": live_kn,
            "totalServiceKn": dead_kn + live_kn,
            "totalFactoredKn": gd * dead_kn + gl * live_kn,
        },
        tables=[
            table(
                "Stair loads per plan area",
                [("part", "Part"), ("flight", "Flight", "kPa"), ("landing", "Landing", "kPa")],
                rows,
            )
        ],
        notes=[
            f"Unit weight: {gamma_why}",
            f"Live load on {'dwelling ' if values['dwelling'] else ''}stairs {live:g} kPa "
            f"({getattr(live_row, 'source', '') or pack.name})"
            + (
                f"; or a concentrated {float(live_row.concentrated):g} kN"
                if getattr(live_row, "concentrated", None)
                else ""
            ),
            (
                f"Factored: {gd:g} D + {gl:g} L ({combo}). The analysis applies the stairs in the "
                "building model by their supports (Stairs in 06 BIM)."
            ),
        ],
    )


@feature(
    "planLoads.equipmentLoad",
    "Equipment Load",
    part="floorPlan",
    fields=[
        text("slabId", "Slab id", "S1"),
        number("equipmentKn", "Equipment weight", 20, unit="kN", min=0),
        number("footprintM2", "Footprint area", 1, unit="m²", min=0.01),
        number("maintenanceKn", "Maintenance load", 0, unit="kN", min=0),
    ],
)
def equipment_load(ctx: FeatureContext, values: dict) -> dict:
    """Convert equipment and maintenance weights into footprint pressure on a slab."""
    _, rows = profile(ctx)
    slab = next((r for r in rows if r["id"] == values["slabId"] and r["category"] == "slab"), None)
    if slab is None:
        raise FeatureInputError("Choose an existing slab id.")
    force = values["equipmentKn"] + values["maintenanceKn"]
    return result(
        summary={
            "slabId": slab["id"],
            "footprintPressureKpa": force / values["footprintM2"],
            "totalForceKn": force,
            "footprintFraction": values["footprintM2"] / slab["areaM2"],
        }
    )


@feature(
    "planLoads.rainPondingLoad",
    "Rain Ponding Load",
    part="floorPlan",
    fields=[
        number(
            "staticHeadMm", "Static head ds (to the secondary drain inlet)", 50, unit="mm", min=0
        ),
        number("hydraulicHeadMm", "Hydraulic head dh (0: from the scupper)", 0, unit="mm", min=0),
        number("pondingHeadMm", "Ponding head dp", 0, unit="mm", min=0),
        number("rainfallMmH", "Design rainfall intensity", 100, unit="mm/h", min=0),
        number("catchmentM2", "Roof area draining to the scupper", 200, unit="m²", min=0),
        number("scupperWidthM", "Scupper (open channel) width", 0.3, unit="m", min=0),
        checkbox("controlledDrainage", "Controlled drainage roof", False),
        checkbox("checkPonding", "Check ponding stability", False),
        number("primarySpanM", "Primary member span Lp", 10, unit="m", min=0.1),
        number("primaryInertiaMm4", "Primary member Ip", 6e8, unit="mm⁴", min=1),
        number("secondarySpanM", "Secondary member span Ls", 12, unit="m", min=0.1),
        number("secondarySpacingM", "Secondary member spacing S", 2, unit="m", min=0.1),
        number("secondaryInertiaMm4", "Secondary member Is", 1.5e8, unit="mm⁴", min=1),
        checkbox("joists", "Secondary members are trusses or steel joists", False),
        number("deckInertiaMm4", "Deck Id per metre (0: not checked)", 0, unit="mm⁴/m", min=0),
    ],
    requires_project=False,
)
def rain_ponding_load(ctx: FeatureContext, values: dict) -> dict:
    """The rain load on a roof whose primary drains are blocked, R = γw (ds + dh [+ dp]): the
    static head to the secondary drainage, the hydraulic head to pass the flow (entered, or by
    the weir formula over an open scupper from the rainfall on its catchment) and, where the
    code pack includes it, the ponding head; and the simplified ponding stability check of the
    roof framing (Cp + share × Cs within the pack's limit, the deck's stiffness). One pass on
    the entered stiffness, not a ponding iteration with the analysis model."""
    from saengine.codes import context as code_context
    from saengine.fem import load_checks as lc

    notes = []
    dh = values["hydraulicHeadMm"]
    flow = lc.rainfall_flow(values["rainfallMmH"], values["catchmentM2"])
    if dh <= 0 and flow > 0:
        head, why = lc.weir_head(flow, values["scupperWidthM"])
        if head is None:
            raise FeatureInputError(why + "; enter the hydraulic head dh.")
        dh = head
        notes.append(why)
    load = lc.rain_load(values["staticHeadMm"], dh, values["pondingHeadMm"])
    if load["load"] is None:
        raise FeatureInputError(load["why"])
    notes.append(load["why"])
    if load.get("ignored"):
        notes.append(
            f"The ponding head {load['ignored']:g} mm is not added: the code pack takes ponding "
            "by the stability check instead."
        )
    rain_load = load["load"]
    if values["controlledDrainage"]:
        pack = code_context.current()
        allowance = float(pack.table("flood").rain.controlledAllowance)
        rain_load += allowance
        notes.append(f"Controlled drainage: + {allowance:g} kPa")
    summary = {
        "rainLoadKpa": rain_load,
        "waterDepthMm": load["depth"],
        "hydraulicHeadMm": dh,
        "flowM3s": flow,
        "unitWeightKnM3": load["unitWeight"],
        "pondingHeadIncluded": load["pondingHead"],
    }
    rows = []
    if values["checkPonding"]:
        check = lc.ponding_check(
            values["primarySpanM"],
            values["primaryInertiaMm4"],
            values["secondarySpanM"],
            values["secondarySpacingM"],
            values["secondaryInertiaMm4"],
            values["joists"],
            values["deckInertiaMm4"] or None,
        )
        if not check["covered"]:
            notes.append(check["why"])
        else:
            notes.append(check["why"])
            summary.update(
                Cp=check["Cp"],
                Cs=check["Cs"],
                pondingIndex=check["sum"],
                pondingUtilisation=check["utilisation"],
                pondingPass=check["pass"],
            )
            rows = [
                {"item": "Cp", "value": check["Cp"], "limit": None},
                {"item": "Cs", "value": check["Cs"], "limit": None},
                {"item": "Cp + share × Cs", "value": check["sum"], "limit": check["limit"]},
            ]
            if "deckRequired" in check:
                summary["deckPass"] = check["deckPass"]
                rows.append(
                    {
                        "item": "Deck Id [mm⁴/m]",
                        "value": values["deckInertiaMm4"],
                        "limit": check["deckRequired"],
                    }
                )
    notes.append(
        "Single pass: the roof's deflection under the water is not iterated with the analysis "
        "model; a roof failing the simplified check needs the improved (iterative) method."
    )
    return result(
        summary=summary,
        tables=[
            table(
                "Rain and ponding",
                [("item", "Item"), ("value", "Value"), ("limit", "Limit")],
                [
                    {"item": "ds [mm]", "value": values["staticHeadMm"], "limit": None},
                    {"item": "dh [mm]", "value": dh, "limit": None},
                    {"item": "R [kPa]", "value": rain_load, "limit": None},
                    *rows,
                ],
            )
        ],
        notes=notes,
    )


@feature(
    "planLoads.snowDrift",
    "Snow Drift",
    part="floorPlan",
    fields=[
        number("groundSnowKpa", "Ground snow load", 2.0, unit="kPa", min=0.01),
        number(
            "balancedKpa", "Balanced (flat roof) snow on the lower roof", 1.4, unit="kPa", min=0
        ),
        number(
            "stepHeightM", "Roof step height (upper roof to lower roof)", 2.5, unit="m", min=0.01
        ),
        number("upperLengthM", "Upper roof length upwind of the step", 30, unit="m", min=0.1),
        number("lowerLengthM", "Lower roof length", 20, unit="m", min=0.1),
        number(
            "windParameter", "Winter wind parameter W2 (where the code uses it)", 0.45, min=0, max=1
        ),
        number("exposure", "Exposure coefficient Ce (shape method)", 1.0, min=0.1),
        number("thermal", "Thermal coefficient Ct (shape method)", 1.0, min=0.1),
    ],
    requires_project=False,
)
def snow_drift(ctx: FeatureContext, values: dict) -> dict:
    """The snow drift on a lower roof at a roof step by the code pack's drift rule: the leeward
    and windward drift heights by the wind parameter (hd from the upper and lower roof lengths,
    the clear height above the balanced snow, the width and its cap), or the drift shape
    coefficient over the drift length; the drift's surcharge, its width cut where the lower roof
    ends, its force per metre of step and its centroid."""
    from types import SimpleNamespace

    from saengine.codes import context as code_context
    from saengine.fem import load_checks as lc
    from saengine.fem import snow_load

    pack = code_context.current()
    if not pack.has("snow"):
        raise FeatureInputError(lc.not_covered("snow drift"))
    snow = pack.table("snow")
    rule = getattr(snow, "drift", None)
    if rule is None:
        raise FeatureInputError(lc.not_covered("snow drift"))
    ground = values["groundSnowKpa"]
    lower = values["lowerLengthM"]
    step = SimpleNamespace(
        upperLength=values["upperLengthM"],
        lowerLength=lower,
        stepHeight=values["stepHeightM"],
        windParameter=values["windParameter"] or None,
    )
    notes = []
    if getattr(rule, "method", "windParameter") == "shapeCoefficient":
        out = snow_load.shape_drift(
            rule, ground, step, values["exposure"], values["thermal"], None
        )
        base = out["s1"]
        surcharge = max(out["pd"] - base, 0.0)
        width = out["ls"]
        notes.append(
            f"μw = {out['muw']}, μ2 = {out['mu2']}: s = {out['pd']:.3f} kPa at the step, falling "
            f"to μ1 sk = {base:.3f} kPa at ls = {width:.2f} m"
        )
        required = True
        hd = out["hd"]
        method = "shape coefficients"
    else:
        out = snow_load.drift(snow, ground, step, values["balancedKpa"])
        if out is None:
            raise FeatureInputError(lc.not_covered("the drift with these inputs (W2 needed)"))
        base = values["balancedKpa"]
        surcharge = out["pd"]
        width = out["w"]
        required = out["required"]
        hd = out["hd"]
        method = "wind parameter"
        if not required:
            notes.append(
                f"Clear height hc = {out['hc']:.2f} m against the balanced snow depth hb = "
                f"{out['hb']:.2f} m: no drift needed"
            )
        else:
            notes.append(
                f"Leeward hd = {out['leeward']:.3f} m, windward {out['windward']:.3f} m; "
                f"γ = {out['gamma']:.3f} kN/m³; hc = {out['hc']:.3f} m"
            )
    # The drift is a triangle of height `surcharge` over `width`, cut at the lower roof's end.
    cut = min(width, lower)
    end = surcharge * (1 - cut / width) if width > 0 else 0.0
    force = (surcharge + end) / 2 * cut
    centroid = cut * (surcharge + 2 * end) / (3 * (surcharge + end)) if surcharge + end > 0 else 0.0
    if width > lower:
        notes.append(
            f"The drift width {width:.2f} m is longer than the lower roof ({lower:g} m): cut at "
            f"its end, {end:.3f} kPa left there."
        )
    return result(
        summary={
            "driftRequired": required,
            "method": method,
            "driftHeightM": hd,
            "driftWidthM": width,
            "surchargeKpa": surcharge,
            "peakTotalKpa": base + surcharge,
            "driftForceKnPerM": force,
            "driftCentroidFromStepM": centroid,
            "truncated": width > lower,
        },
        tables=[
            table(
                "Snow drift",
                [("item", "Item"), ("value", "Value")],
                [
                    {"item": "Drift height hd [m]", "value": hd},
                    {"item": "Drift width w [m]", "value": width},
                    {"item": "Surcharge at the step [kPa]", "value": surcharge},
                    {"item": "Uniform snow below [kPa]", "value": base},
                    {"item": "Surcharge force [kN/m]", "value": force},
                    {"item": "Centroid from the step [m]", "value": centroid},
                ],
            )
        ],
        notes=[
            *notes,
            f"Drift rule: {snow.sources.get('drift', '') if hasattr(snow, 'sources') else ''}",
        ],
    )


@feature(
    "planLoads.loadTakeDown",
    "Load Take-Down",
    part="floorPlan",
    fields=[select("case", "Load case", [("all", "All cases"), *_CASES], "all")],
)
def load_take_down(ctx: FeatureContext, values: dict) -> dict:
    """Sum actual stored member-load resultants one floor at a time."""
    plan = plan_data(ctx)
    data = loads_data(ctx)
    members = {row["id"]: row for row in member_rows(plan)}
    totals = {s["id"]: 0.0 for s in plan["stories"]}
    for item in data.get("loads", []):
        if values["case"] != "all" and item.get("case", "SD") != values["case"]:
            continue
        member = members.get(item.get("member"))
        if member is None:
            continue
        force = float(item.get("value") or 0)
        if item.get("kind", "line") == "line":
            force *= float(member.get("lengthM", 0))
        story = member.get("story")
        totals[story] = totals.get(story, 0) + force
    rows = [
        {
            "storey": story["id"],
            "elevationMm": story["elevation"],
            "directLoadKn": totals.get(story["id"], 0),
        }
        for story in sorted(plan["stories"], key=lambda s: float(s["elevation"]), reverse=True)
    ]
    cumulative = 0.0
    for row in rows:
        cumulative += row["directLoadKn"]
        row["loadCarriedBelowKn"] = cumulative
    return result(
        summary={"baseAccumulatedLoadKn": cumulative, "storeyCount": len(rows)},
        tables=[
            table(
                "Floor-by-floor load take-down",
                [
                    ("storey", "Storey"),
                    ("elevationMm", "Elevation", "mm"),
                    ("directLoadKn", "Direct load", "kN"),
                    ("loadCarriedBelowKn", "Accumulated", "kN"),
                ],
                rows,
            )
        ],
        notes=[
            "Only stored member-load records are summed; slab self-weight and load combinations are outside this take-down."
        ],
    )


@feature(
    "planLoads.loadPathCheck",
    "Load Path Check",
    part="floorPlan",
    fields=[
        text("memberId", "Loaded member id", "B1"),
        number("nodeToleranceMm", "Joint coincidence tolerance", 1, unit="mm", min=0.01),
    ],
)
def load_path_check(ctx: FeatureContext, values: dict) -> dict:
    """Check whether each beam end is coincident with a column or wall support line."""
    plan = plan_data(ctx)
    rows = member_rows(plan)
    beam = next(
        (r for r in rows if r["id"] == values["memberId"] and r["category"] == "beam"), None
    )
    if beam is None:
        raise FeatureInputError("Choose an existing beam id.")
    supports = [
        r for r in rows if r["category"] in {"column", "wall"} and r["story"] == beam["story"]
    ]
    ends = [("start", (beam["x1Mm"], beam["y1Mm"])), ("end", (beam["x2Mm"], beam["y2Mm"]))]
    matched = [
        {
            "end": label,
            "nearestSupportId": min(
                supports, key=lambda s: math.hypot(s["x1Mm"] - pt[0], s["y1Mm"] - pt[1])
            )["id"]
            if supports
            else "",
            "distanceMm": min(
                (math.hypot(s["x1Mm"] - pt[0], s["y1Mm"] - pt[1]) for s in supports), default=None
            ),
            "supported": bool(supports)
            and min(math.hypot(s["x1Mm"] - pt[0], s["y1Mm"] - pt[1]) for s in supports)
            <= values["nodeToleranceMm"],
        }
        for label, pt in ends
    ]
    return result(
        summary={
            "beamId": beam["id"],
            "supportedEnds": sum(row["supported"] for row in matched),
            "endCount": 2,
            "continuousToSupport": all(row["supported"] for row in matched),
        },
        tables=[
            table(
                "Beam end support path",
                [
                    ("end", "End"),
                    ("nearestSupportId", "Nearest support"),
                    ("distanceMm", "Distance", "mm"),
                    ("supported", "Connected"),
                ],
                matched,
            )
        ],
        notes=[
            "This geometric screen checks only endpoint coincidence against support centrelines at the beam storey."
        ],
    )


def _member_envelope(ctx: FeatureContext, member: str) -> tuple[list[dict], list[dict], int]:
    """Per station of ``member``, the largest and least of each force over the project's
    combinations (analysis results), with the governing combination; and the overall rows."""
    from saengine.features.fem_common import require_results
    from saengine.fem import result_tables as rt

    out_dir, model_path = require_results(ctx)
    combos = [
        r for r in rt.table_index(out_dir, model_path)["results"] if r["group"] == "combination"
    ]
    if not combos:
        raise FeatureInputError("The project has no load combinations with results.")
    stations: dict[float, dict[str, dict]] = {}
    for combo in combos:
        try:
            data = rt.result_table(out_dir, model_path, combo["key"], "members")
        except ValueError:
            continue
        cols = [c["id"] if isinstance(c, dict) else c for c in data["columns"]]
        for row in data["rows"]:
            rec = dict(zip(cols, row, strict=False))
            name = str(rec.get(cols[0]))
            if name != member:
                continue
            station = float(rec.get(cols[1]) or 0.0)
            vec = {c.split(" [")[0]: float(rec.get(c) or 0.0) for c in cols[2:]}
            slot = stations.setdefault(station, {})
            for comp, value in vec.items():
                best = slot.setdefault(comp, {"max": None, "min": None})
                if best["max"] is None or value > best["max"][0]:
                    best["max"] = (value, combo["label"], vec)
                if best["min"] is None or value < best["min"][0]:
                    best["min"] = (value, combo["label"], vec)
    if not stations:
        raise FeatureInputError(f"No member '{member}' in the combinations' member forces.")
    per_station = []
    overall: dict[str, dict] = {}
    for station in sorted(stations):
        for comp, best in stations[station].items():
            per_station.append(
                {
                    "station": station,
                    "component": comp,
                    "max": best["max"][0],
                    "maxCombination": best["max"][1],
                    "min": best["min"][0],
                    "minCombination": best["min"][1],
                    "reversal": best["max"][0] > 1e-9 and best["min"][0] < -1e-9,
                }
            )
            o = overall.setdefault(comp, {"max": best["max"], "min": best["min"], "at": station})
            if best["max"][0] > o["max"][0]:
                o["max"], o["atMax"] = best["max"], station
            if best["min"][0] < o["min"][0]:
                o["min"], o["atMin"] = best["min"], station
    rows = [
        {
            "component": comp,
            "max": o["max"][0],
            "maxCombination": o["max"][1],
            "maxConcurrent": ", ".join(f"{k}={v:.2f}" for k, v in o["max"][2].items() if k != comp),
            "min": o["min"][0],
            "minCombination": o["min"][1],
            "minConcurrent": ", ".join(f"{k}={v:.2f}" for k, v in o["min"][2].items() if k != comp),
            "reversal": o["max"][0] > 1e-9 and o["min"][0] < -1e-9,
        }
        for comp, o in overall.items()
    ]
    return rows, per_station, len(combos)


@feature(
    "planLoads.loadEnvelopeView",
    "Load Envelope View",
    part="floorPlan",
    fields=[
        text("memberId", "Member (analysis results; blank: the values below)", ""),
        text(
            "caseValues",
            "Case forces (case: P=..., M3=...; ...)",
            "D: P=-200, M3=80; L: P=-100, M3=60; WX: P=40, M3=150",
        ),
    ],
    requires_project=False,
)
def load_envelope_view(ctx: FeatureContext, values: dict) -> dict:
    """The envelope of a member's forces over the load combinations: per force, the largest and
    least value, the governing combination, the concurrent values of the other forces and
    whether the sign reverses. From the analysis results of a member (per station, over the
    project's combinations), or from entered forces per load case combined by the code pack's
    strength combinations."""
    from saengine.fem import combinations as fem_combos
    from saengine.fem import load_checks as lc

    member = values["memberId"].strip()
    notes = []
    per_station: list[dict] = []
    if member:
        if ctx.root is None:
            raise FeatureInputError("Open a project with analysis results to use a member id.")
        rows, per_station, count = _member_envelope(ctx, member)
        source = f"analysis results of {member}, {count} combinations"
    else:
        try:
            cases = lc.parse_case_values(values["caseValues"])
        except ValueError as exc:
            raise FeatureInputError(
                "Enter the case forces as 'D: P=-200, M3=80; L: P=-100, M3=60'."
            ) from exc
        if not cases:
            raise FeatureInputError("Enter the forces of one or more load cases.")
        present = set(cases)
        combos = fem_combos.strength_combinations(present)
        used = {case for _, factors in combos for case in factors}
        if not combos:
            raise FeatureInputError("The code pack forms no strength combination of these cases.")
        unused = sorted(present - used)
        if unused:
            notes.append(f"Case(s) {', '.join(unused)} are in no strength combination of the pack.")
        rows = lc.envelope(cases, combos)
        count = len(combos)
        source = f"entered case forces, {count} strength combinations of the code pack"
    reversals = [r["component"] for r in rows if r["reversal"]]
    tables = [
        table(
            "Force envelope",
            [
                ("component", "Force"),
                ("max", "Largest"),
                ("maxCombination", "Governing"),
                ("maxConcurrent", "Concurrent"),
                ("min", "Least"),
                ("minCombination", "Governing"),
                ("minConcurrent", "Concurrent"),
                ("reversal", "Sign reversal"),
            ],
            rows,
        )
    ]
    if per_station:
        tables.append(
            table(
                "Envelope per station",
                [
                    ("station", "Station", "m"),
                    ("component", "Force"),
                    ("max", "Largest"),
                    ("maxCombination", "Governing"),
                    ("min", "Least"),
                    ("minCombination", "Governing"),
                    ("reversal", "Sign reversal"),
                ],
                per_station,
            )
        )
    by = {r["component"]: r for r in rows}
    main = by.get("M3") or (rows[0] if rows else None)
    return result(
        summary={
            "combinations": count,
            "component": main["component"] if main else "",
            "maximum": main["max"] if main else None,
            "maximumCombination": main["maxCombination"] if main else "",
            "minimum": main["min"] if main else None,
            "minimumCombination": main["minCombination"] if main else "",
            "signReversals": len(reversals),
            "source": source,
        },
        tables=tables,
        notes=[
            *notes,
            "Forces in kN and kNm as entered or as the result tables give them. A sign reversal "
            "(largest above zero, least below) asks for reinforcement or checks on both faces."
            + (f" Reversing: {', '.join(reversals)}." if reversals else ""),
        ],
    )
