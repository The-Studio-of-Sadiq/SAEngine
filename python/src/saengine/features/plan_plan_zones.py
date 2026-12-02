"""Zones & Areas ribbon: slab load areas, tributary distribution and zone schedules."""

from __future__ import annotations

import json
import math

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
from saengine.features.plan_common import export_csv, member_rows, plan_data, profile


def _slabs(ctx: FeatureContext, story: str | None = None) -> list[dict]:
    rows = [r for r in profile(ctx)[1] if r["category"] == "slab"]
    if story:
        rows = [r for r in rows if r["story"] == story]
    return rows


def _polygon(raw: str) -> list[tuple[float, float]]:
    pts = []
    try:
        for item in raw.split(";"):
            if item.strip():
                x, y = [float(v.strip()) for v in item.split(",")[:2]]
                pts.append((x, y))
    except ValueError as exc:
        raise FeatureInputError(
            "Zone vertices must be x,y coordinates in millimetres separated by semicolons."
        ) from exc
    if len(pts) < 3:
        raise FeatureInputError("A zone boundary needs at least three points.")
    return pts


def _poly_area(pts: list[tuple[float, float]]) -> float:
    return (
        abs(
            sum(
                pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                for i in range(len(pts))
            )
        )
        / 2e6
    )


def _cross(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_intersect(a, b, c, d) -> bool:
    eps = 1e-9
    ab_c, ab_d, cd_a, cd_b = _cross(a, b, c), _cross(a, b, d), _cross(c, d, a), _cross(c, d, b)
    return ab_c * ab_d < -eps and cd_a * cd_b < -eps


def _slab_polygons(plan: dict, story: str) -> list[tuple[str, list[tuple[float, float]], dict]]:
    from saengine.features.plan_common import point_xy

    out = []
    for slab in plan.get("slabs", []):
        if slab.get("story") != story:
            continue
        try:
            corners = [point_xy(plan, p) for p in slab["boundary"]]
        except (KeyError, TypeError, ValueError):
            continue
        if len(corners) >= 3:
            out.append((slab["id"], corners, slab))
    return out


def _use_row(use: str):
    from saengine.codes import context as code_context

    pack = code_context.current()
    uses = pack.table("areaLoads").uses if pack.has("areaLoads") else {}
    return uses.get(use), sorted(uses)


@feature(
    "planPlanZones.createZone",
    "Create Zone",
    part="floorPlan",
    fields=[
        text("name", "Zone name", "Office area"),
        text("storey", "Storey id", "L1"),
        text("boundaryMm", "Boundary x,y mm", "0,0;6000,0;6000,5000;0,5000"),
        text("use", "Occupancy (area load use; blank: none)", "office"),
        number("pressureKpa", "Custom live load (0: the occupancy's)", 0, unit="kPa", min=0),
    ],
)
def create_zone(ctx: FeatureContext, values: dict) -> dict:
    """Check a load zone before it is drawn: a simple polygon (no self-intersection, repeated or
    closing points dropped, turned counter-clockwise) with its area, perimeter and centroid;
    how much of it lies on the storey's slabs and which slabs it overlaps; and the occupancy's
    loads from the code pack (live load, concentrated load, whether it may be reduced). The
    model is not changed: the zone is applied by the slabs' area loads."""
    from shapely.geometry import Polygon

    plan = plan_data(ctx)
    pts = _polygon(values["boundaryMm"])
    if values["storey"] not in {s["id"] for s in plan["stories"]}:
        raise FeatureInputError("Storey id was not found.")
    clean = []
    for point in pts:
        if not clean or math.dist(point, clean[-1]) >= 0.1:
            clean.append(point)
    if len(clean) > 1 and math.dist(clean[0], clean[-1]) < 0.1:
        clean.pop()
    if len(clean) < 3:
        raise FeatureInputError("A zone boundary needs at least three distinct vertices.")
    n = len(clean)
    for i in range(n):
        for j in range(i + 1, n):
            if j in {i, (i + 1) % n} or i == (j + 1) % n:
                continue
            if _segments_intersect(clean[i], clean[(i + 1) % n], clean[j], clean[(j + 1) % n]):
                raise FeatureInputError("Zone boundary self-intersects; use a simple polygon.")
    cross = [
        clean[i][0] * clean[(i + 1) % n][1] - clean[(i + 1) % n][0] * clean[i][1] for i in range(n)
    ]
    twice = sum(cross)
    if abs(twice) < 20_000:
        raise FeatureInputError("Zone area must be at least 0.01 m².")
    cx = sum((clean[i][0] + clean[(i + 1) % n][0]) * cross[i] for i in range(n)) / (3 * twice)
    cy = sum((clean[i][1] + clean[(i + 1) % n][1]) * cross[i] for i in range(n)) / (3 * twice)
    if twice < 0:
        clean.reverse()
    area = abs(twice) / 2e6
    perimeter = sum(math.dist(clean[i], clean[(i + 1) % n]) for i in range(n)) / 1000
    zone = Polygon(clean)
    overlaps = []
    covered = 0.0
    for sid, corners, _slab in _slab_polygons(plan, values["storey"]):
        shared = zone.intersection(Polygon(corners).buffer(0)).area / 1e6
        if shared > 1e-6:
            covered += shared
            overlaps.append({"slab": sid, "sharedM2": shared, "shareOfZone": shared / area})
    notes, problems = [], []
    coverage = min(covered / area, 1.0)
    if not overlaps:
        problems.append(f"The zone lies on no slab of {values['storey']}.")
    elif coverage < 0.999:
        notes.append(f"{(1 - coverage) * 100:.1f} % of the zone is off the storey's slabs.")
    use = values["use"].strip()
    live = concentrated = None
    reducible = None
    if use:
        row, known = _use_row(use)
        if row is None:
            raise FeatureInputError(
                f"'{use}' is not a use of the code pack's area loads: "
                + ", ".join(known[:15])
                + " ..."
            )
        live, concentrated = float(row.live), getattr(row, "concentrated", None)
        reducible = bool(getattr(row, "reducible", True))
        notes.append(f"{use}: {getattr(row, 'source', '')}")
    pressure = values["pressureKpa"] or live
    if values["pressureKpa"] and live is not None and values["pressureKpa"] < live:
        problems.append(
            f"The custom live load {values['pressureKpa']:g} kPa is below the code minimum "
            f"{live:g} kPa for {use}."
        )
    return result(
        summary={
            "zoneName": values["name"],
            "storey": values["storey"],
            "areaM2": area,
            "perimeterM": perimeter,
            "centroidXMm": cx,
            "centroidYMm": cy,
            "winding": "CCW",
            "boundaryVertices": len(clean),
            "simplePolygonPass": True,
            "slabCoverage": coverage,
            "slabsOverlapped": len(overlaps),
            "liveKpa": pressure,
            "concentratedKn": None if concentrated is None else float(concentrated),
            "reducible": reducible,
            "liveResultantKn": None if pressure is None else pressure * area,
        },
        tables=[
            table(
                "Slabs under the zone",
                [("slab", "Slab"), ("sharedM2", "Shared area", "m²"), ("shareOfZone", "Share")],
                overlaps,
            )
        ],
        notes=[
            *notes,
            (
                "A check: the zone is not written to the model. Apply it by giving the slabs under "
                "it an area load of this use (Slab Load, Settings > Area loads)."
            ),
        ],
        problems=problems,
    )


@feature(
    "planPlanZones.assignMembers",
    "Assign Members",
    part="floorPlan",
    fields=[text("zoneName", "Zone name", "Office area"), text("slabIds", "Slab ids", "S1,S2")],
)
def assign_members(ctx: FeatureContext, values: dict) -> dict:
    """Assign slab panels to an explicit zone and total their polygon areas."""
    slabs = _slabs(ctx)
    ids = {x.strip() for x in values["slabIds"].split(",") if x.strip()}
    unknown = ids - {s["id"] for s in slabs}
    if unknown:
        raise FeatureInputError(f"Unknown slab id(s): {', '.join(sorted(unknown))}.")
    chosen = [s for s in slabs if s["id"] in ids]
    return result(
        summary={
            "zoneName": values["zoneName"],
            "assignedSlabs": len(chosen),
            "totalAreaM2": sum(s["areaM2"] for s in chosen),
        },
        tables=[
            table(
                "Zone slab members",
                [("id", "Slab"), ("story", "Storey"), ("areaM2", "Area", "m²")],
                chosen,
            )
        ],
    )


@feature(
    "planPlanZones.zoneBoundary",
    "Zone Boundary",
    part="floorPlan",
    fields=[
        text("zoneName", "Zone name", "Office area"),
        text("verticesMm", "Zone vertices x,y mm", "0,0;6000,0;6000,5000;0,5000"),
    ],
    requires_project=False,
)
def zone_boundary(ctx: FeatureContext, values: dict) -> dict:
    """Measure a polygonal zone boundary, perimeter and polygon centroid."""
    pts = _polygon(values["verticesMm"])
    twice_signed_area = sum(
        pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
        for i in range(len(pts))
    )
    if abs(twice_signed_area) <= 1e-9:
        raise FeatureInputError("Zone boundary has zero area; enter a non-degenerate polygon.")
    cx = sum(
        (pts[i][0] + pts[(i + 1) % len(pts)][0])
        * (pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1])
        for i in range(len(pts))
    ) / (3 * twice_signed_area)
    cy = sum(
        (pts[i][1] + pts[(i + 1) % len(pts)][1])
        * (pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1])
        for i in range(len(pts))
    ) / (3 * twice_signed_area)
    perimeter = (
        sum(
            math.hypot(
                pts[(i + 1) % len(pts)][0] - pts[i][0], pts[(i + 1) % len(pts)][1] - pts[i][1]
            )
            for i in range(len(pts))
        )
        / 1000
    )
    return result(
        summary={
            "zoneName": values["zoneName"],
            "areaM2": abs(twice_signed_area) / 2e6,
            "perimeterM": perimeter,
            "centroidXMm": cx,
            "centroidYMm": cy,
        }
    )


@feature(
    "planPlanZones.zoneColour",
    "Zone Colour",
    part="floorPlan",
    fields=[
        text("zoneName", "Zone name", "Office area"),
        text("colourHex", "Fill colour", "#4E79A7"),
    ],
    requires_project=False,
)
def zone_colour(ctx: FeatureContext, values: dict) -> dict:
    """Validate a zone fill color for plan display."""
    color = values["colourHex"]
    if (
        len(color) != 7
        or not color.startswith("#")
        or any(c not in "0123456789abcdefABCDEF" for c in color[1:])
    ):
        raise FeatureInputError("Enter a six-digit hexadecimal colour.")
    return result(summary={"zoneName": values["zoneName"], "colourHex": color.upper()})


@feature(
    "planPlanZones.tributaryArea",
    "Tributary Area",
    part="floorPlan",
    fields=[
        text("slabIds", "Slab ids", "S1,S2"),
        select(
            "distribution",
            "Load distribution",
            [("oneWayX", "One-way X"), ("oneWayY", "One-way Y"), ("twoWay", "Two-way 45 degree")],
        ),
    ],
)
def tributary_area(ctx: FeatureContext, values: dict) -> dict:
    """Calculate slab panel tributary area and allocate it by the selected support direction."""
    slabs = _slabs(ctx)
    ids = {x.strip() for x in values["slabIds"].split(",") if x.strip()}
    unknown = ids - {s["id"] for s in slabs}
    if unknown:
        raise FeatureInputError(f"Unknown slab id(s): {', '.join(sorted(unknown))}.")
    chosen = [s for s in slabs if s["id"] in ids]
    total = sum(s["areaM2"] for s in chosen)
    return result(
        summary={
            "panelCount": len(chosen),
            "tributaryAreaM2": total,
            "distribution": values["distribution"],
            "areaPerSupportSideM2": total / (4 if values["distribution"] == "twoWay" else 2)
            if chosen
            else 0,
        },
        notes=[
            "The two-way four-side allocation is an area screening approximation; panel dimensions and edge support conditions affect actual load distribution."
        ],
    )


@feature(
    "planPlanZones.loadTakeDown",
    "Load Take Down",
    part="floorPlan",
    fields=[
        text("slabIds", "Slab ids", "S1,S2"),
        number("deadLoadKpa", "Dead pressure", 2, unit="kPa", min=0),
        number("liveLoadKpa", "Live pressure", 3, unit="kPa", min=0),
        number("partitionLoadKpa", "Partition pressure", 1, unit="kPa", min=0),
    ],
)
def load_take_down(ctx: FeatureContext, values: dict) -> dict:
    """Sum engineer-entered dead, live and partition pressures over selected slab panels."""
    slabs = _slabs(ctx)
    ids = {x.strip() for x in values["slabIds"].split(",") if x.strip()}
    unknown = ids - {s["id"] for s in slabs}
    if unknown:
        raise FeatureInputError(f"Unknown slab id(s): {', '.join(sorted(unknown))}.")
    chosen = [s for s in slabs if s["id"] in ids]
    area = sum(s["areaM2"] for s in chosen)
    components = {
        "dead": values["deadLoadKpa"] * area,
        "live": values["liveLoadKpa"] * area,
        "partition": values["partitionLoadKpa"] * area,
    }
    return result(
        summary={
            "loadedAreaM2": area,
            "deadLoadKn": components["dead"],
            "liveLoadKn": components["live"],
            "partitionLoadKn": components["partition"],
            "totalLoadKn": sum(components.values()),
        },
        tables=[
            table(
                "Area load take-down",
                [
                    ("case", "Load component"),
                    ("intensityKpa", "Intensity", "kPa"),
                    ("areaM2", "Area", "m²"),
                    ("resultantKn", "Resultant", "kN"),
                ],
                [
                    {
                        "case": "dead",
                        "intensityKpa": values["deadLoadKpa"],
                        "areaM2": area,
                        "resultantKn": components["dead"],
                    },
                    {
                        "case": "live",
                        "intensityKpa": values["liveLoadKpa"],
                        "areaM2": area,
                        "resultantKn": components["live"],
                    },
                    {
                        "case": "partition",
                        "intensityKpa": values["partitionLoadKpa"],
                        "areaM2": area,
                        "resultantKn": components["partition"],
                    },
                ],
            )
        ],
    )


@feature(
    "planPlanZones.influenceArea",
    "Influence Area",
    part="floorPlan",
    fields=[
        text("memberId", "Supporting beam id", "B1"),
        number("tributaryWidthM", "Tributary width", 3, unit="m", min=0),
        number("adjacentSpanM", "Adjacent span", 6, unit="m", min=0),
    ],
)
def influence_area(ctx: FeatureContext, values: dict) -> dict:
    """Calculate the floor influence area and equivalent line load on a selected supporting beam."""
    rows = profile(ctx)[1]
    beam = next(
        (r for r in rows if r["id"] == values["memberId"] and r["category"] == "beam"), None
    )
    if beam is None:
        raise FeatureInputError("Choose an existing supporting beam.")
    area = values["tributaryWidthM"] * beam["lengthM"]
    return result(
        summary={
            "beamId": beam["id"],
            "beamLengthM": beam["lengthM"],
            "influenceAreaM2": area,
            "adjacentSpanM": values["adjacentSpanM"],
            "halfAdjacentSpanAreaM2": area / 2,
        }
    )


@feature(
    "planPlanZones.previewLoads",
    "Preview Loads",
    part="floorPlan",
    fields=[
        text("slabIds", "Slab ids", "S1,S2"),
        number("intensityKpa", "Preview pressure", 3, unit="kPa", min=0),
        select(
            "case",
            "Load case",
            [("D", "Dead"), ("SD", "Superimposed dead"), ("L", "Live"), ("Lr", "Roof live")],
        ),
    ],
)
def preview_loads(ctx: FeatureContext, values: dict) -> dict:
    """Preview total applied pressure resultant on each selected slab panel."""
    slabs = _slabs(ctx)
    ids = {x.strip() for x in values["slabIds"].split(",") if x.strip()}
    unknown = ids - {s["id"] for s in slabs}
    if unknown:
        raise FeatureInputError(f"Unknown slab id(s): {', '.join(sorted(unknown))}.")
    out = [
        {
            "slabId": s["id"],
            "storey": s["story"],
            "areaM2": s["areaM2"],
            "case": values["case"],
            "resultantKn": s["areaM2"] * values["intensityKpa"],
        }
        for s in slabs
        if s["id"] in ids
    ]
    return result(
        summary={"previewPanels": len(out), "totalLoadKn": sum(r["resultantKn"] for r in out)},
        tables=[
            table(
                "Slab load preview",
                [
                    ("slabId", "Slab"),
                    ("storey", "Storey"),
                    ("areaM2", "Area", "m²"),
                    ("case", "Case"),
                    ("resultantKn", "Resultant", "kN"),
                ],
                out,
            )
        ],
    )


@feature(
    "planPlanZones.areaSchedule",
    "Area Schedule",
    part="floorPlan",
    fields=[text("storey", "Storey id (blank for all)", "")],
)
def area_schedule(ctx: FeatureContext, values: dict) -> dict:
    """Schedule each slab panel's plan area and its storey subtotal."""
    slabs = _slabs(ctx, values["storey"] or None)
    totals = {}
    for slab in slabs:
        totals[slab["story"]] = totals.get(slab["story"], 0) + slab["areaM2"]
    return result(
        summary={
            "slabCount": len(slabs),
            "totalAreaM2": sum(totals.values()),
            "storeys": len(totals),
        },
        tables=[
            table(
                "Slab area schedule",
                [
                    ("id", "Slab"),
                    ("storey", "Storey"),
                    ("type", "Type"),
                    ("areaM2", "Area", "m²"),
                    ("perimeterM", "Perimeter", "m"),
                ],
                slabs,
            ),
            table(
                "Area by storey",
                [("storey", "Storey"), ("areaM2", "Area", "m²")],
                [{"storey": k, "areaM2": v} for k, v in sorted(totals.items())],
            ),
        ],
    )


@feature(
    "planPlanZones.loadSummary",
    "Load Summary",
    part="floorPlan",
    fields=[
        number("deadKpa", "Dead pressure", 2, unit="kPa", min=0),
        number("liveKpa", "Live pressure", 3, unit="kPa", min=0),
        number("partitionKpa", "Partition pressure", 1, unit="kPa", min=0),
    ],
)
def load_summary(ctx: FeatureContext, values: dict) -> dict:
    """Summarise total floor-zone dead, live and partition loads across modelled slab area."""
    slabs = _slabs(ctx)
    out = []
    for story in sorted({s["story"] for s in slabs}):
        area = sum(s["areaM2"] for s in slabs if s["story"] == story)
        for name, q in (
            ("dead", values["deadKpa"]),
            ("live", values["liveKpa"]),
            ("partition", values["partitionKpa"]),
        ):
            out.append(
                {
                    "storey": story,
                    "case": name,
                    "areaM2": area,
                    "intensityKpa": q,
                    "resultantKn": area * q,
                }
            )
    return result(
        summary={"loadRows": len(out), "totalGravityKn": sum(r["resultantKn"] for r in out)},
        tables=[
            table(
                "Zone load summary",
                [
                    ("storey", "Storey"),
                    ("case", "Case"),
                    ("areaM2", "Area", "m²"),
                    ("intensityKpa", "Intensity", "kPa"),
                    ("resultantKn", "Resultant", "kN"),
                ],
                out,
            )
        ],
    )


def _project_zones(ctx: FeatureContext, storey: str) -> list[dict]:
    """The project's load zones: its slabs grouped by their area load (the floor or roof load of
    the settings where a slab names none), with the area load's use and live load."""
    plan = plan_data(ctx)
    settings = ctx.settings()
    loads = {a.id: a for a in settings.areaLoads}
    stories = sorted(plan.get("stories", []), key=lambda s: float(s.get("elevation", 0)))
    top = stories[-1]["id"] if stories else None
    areas = {r["id"]: r["areaM2"] for r in member_rows(plan) if r["category"] == "slab"}
    zones: dict[str, dict] = {}
    for slab in plan.get("slabs", []):
        if storey and slab.get("story") != storey:
            continue
        load_id = slab.get("areaLoad") or (
            settings.roofLoad if slab.get("story") == top else settings.floorLoad
        )
        load = loads.get(load_id)
        if load is None:
            continue
        zone = zones.setdefault(
            load_id,
            {
                "name": f"{load_id} ({load.name})",
                "use": load.use,
                "liveKpa": float(load.live),
                "areaM2": 0.0,
                "slabs": 0,
            },
        )
        zone["areaM2"] += areas.get(slab["id"], 0.0)
        zone["slabs"] += 1
    return [z for z in zones.values() if z["areaM2"] > 0]


@feature(
    "planPlanZones.compareZones",
    "Compare Zones",
    part="floorPlan",
    fields=[
        select(
            "source",
            "Zones from",
            [("project", "The project's slabs by area load"), ("entered", "Entered records")],
            "entered",
        ),
        text("storey", "Storey id (project; blank: all)", ""),
        text(
            "zonesJson",
            "Zone records JSON (entered)",
            '[{"name":"A","areaM2":90,"liveKpa":2.4,"use":"office"},'
            '{"name":"B","areaM2":60,"liveKpa":3.83}]',
        ),
    ],
    requires_project=False,
)
def compare_zones(ctx: FeatureContext, values: dict) -> dict:
    """Compare load zones: each zone's live load against the code pack's minimum for its use,
    its resultant, the differences from the first (reference) zone and the area-weighted mean
    pressure. Zones are the project's slabs grouped by their area load, or entered records."""
    from saengine.codes import context as code_context

    if values["source"] == "project":
        if ctx.root is None:
            raise FeatureInputError("Open a project to compare its zones, or enter records.")
        zones = _project_zones(ctx, values["storey"].strip())
        if len(zones) < 2:
            raise FeatureInputError("The project has fewer than two load zones to compare.")
    else:
        try:
            zones = json.loads(values["zonesJson"])
        except ValueError as exc:
            raise FeatureInputError("Zone comparison input must be valid JSON.") from exc
        if not isinstance(zones, list):
            raise FeatureInputError("Zone comparison must be a JSON array.")
        if len(zones) < 2:
            raise FeatureInputError("Enter at least two zones to compare.")
    pack = code_context.current()
    uses = pack.table("areaLoads").uses if pack.has("areaLoads") else {}
    out, problems = [], []
    for z in zones:
        if not isinstance(z, dict):
            raise FeatureInputError("Each zone record must be a JSON object.")
        try:
            area, load = float(z["areaM2"]), float(z["liveKpa"])
        except (KeyError, TypeError, ValueError) as exc:
            raise FeatureInputError(
                "Each zone requires numeric areaM2 and liveKpa values."
            ) from exc
        if not math.isfinite(area) or not math.isfinite(load) or area <= 0 or load < 0:
            raise FeatureInputError(
                "Zone areas must be positive and pressures must be non-negative finite values."
            )
        use = str(z.get("use") or "")
        minimum = float(uses[use].live) if use in uses else None
        status = "no use" if not use else ("unknown use" if minimum is None else "OK")
        if minimum is not None and load < minimum - 1e-9:
            status = "BELOW MINIMUM"
            problems.append(f"{z.get('name', '')}: {load:g} kPa below {minimum:g} kPa for {use}")
        out.append(
            {
                "name": z.get("name", ""),
                "use": use,
                "areaM2": area,
                "liveKpa": load,
                "minimumKpa": minimum,
                "status": status,
                "liveResultantKn": area * load,
            }
        )
    reference = out[0]
    for row in out:
        row["deltaPressurePct"] = (
            (row["liveKpa"] - reference["liveKpa"]) / reference["liveKpa"] * 100
            if reference["liveKpa"]
            else None
        )
        row["deltaResultantPct"] = (
            (row["liveResultantKn"] - reference["liveResultantKn"])
            / reference["liveResultantKn"]
            * 100
            if reference["liveResultantKn"]
            else None
        )
    total_area = sum(r["areaM2"] for r in out)
    total_force = sum(r["liveResultantKn"] for r in out)
    return result(
        summary={
            "zones": len(out),
            "totalAreaM2": total_area,
            "areaDifferenceM2": max(r["areaM2"] for r in out) - min(r["areaM2"] for r in out),
            "totalResultantKn": total_force,
            "areaWeightedMeanKpa": total_force / total_area,
            "belowMinimum": sum(r["status"] == "BELOW MINIMUM" for r in out),
            "referenceZone": reference["name"],
        },
        tables=[
            table(
                "Zone load comparison",
                [
                    ("name", "Zone"),
                    ("use", "Use"),
                    ("areaM2", "Area", "m²"),
                    ("liveKpa", "Live load", "kPa"),
                    ("minimumKpa", "Code minimum", "kPa"),
                    ("status", "Status"),
                    ("liveResultantKn", "Live resultant", "kN"),
                    ("deltaPressurePct", "Δ load vs reference", "%"),
                    ("deltaResultantPct", "Δ resultant vs reference", "%"),
                ],
                out,
            )
        ],
        notes=["The code minimum is the code pack's live load for the zone's use (Area loads)."],
        problems=problems,
    )


@feature(
    "planPlanZones.exportZones",
    "Export Zones",
    part="floorPlan",
    fields=[text("filename", "CSV filename", "floor-zones.csv")],
)
def export_zones(ctx: FeatureContext, values: dict) -> dict:
    """Write current slab panels and calculated polygon areas as a zone-area CSV."""
    slabs = _slabs(ctx)
    name = values["filename"].strip()
    if not name.lower().endswith(".csv") or "/" in name or "\\" in name:
        raise FeatureInputError("Use a simple .csv filename without folders.")
    path = export_csv(ctx, name, ["id", "story", "type", "areaM2", "perimeterM"], slabs)
    return result(
        summary={"exportedSlabs": len(slabs), "file": path},
        notes=[f"Wrote slab area zones to {path}."],
    )


@feature(
    "planPlanZones.occupancyType",
    "Occupancy Type",
    part="floorPlan",
    fields=[
        text("zoneName", "Zone name", "Office area"),
        select(
            "occupancy",
            "Occupancy type",
            [
                ("residential", "Residential"),
                ("office", "Office"),
                ("assembly", "Assembly"),
                ("storage", "Storage"),
                ("parking", "Parking"),
                ("custom", "Custom"),
            ],
        ),
        number("userLiveLoadKpa", "User-entered live load", 3, unit="kPa", min=0),
    ],
)
def occupancy_type(ctx: FeatureContext, values: dict) -> dict:
    """Record a zone use and its engineer-entered live pressure without substituting code-table loads."""
    return result(
        summary={
            "zoneName": values["zoneName"],
            "occupancy": values["occupancy"],
            "liveLoadKpa": values["userLiveLoadKpa"],
        },
        notes=[
            "Occupancy classification is descriptive; live load remains the explicit engineer input."
        ],
    )


@feature(
    "planPlanZones.areaLiveLoad",
    "Area Live Load",
    part="floorPlan",
    fields=[
        text("slabIds", "Slab ids", "S1,S2"),
        number("liveLoadKpa", "Uniform live pressure", 3, unit="kPa", min=0),
        number("reductionFactor", "Applied tributary reduction factor", 1, min=0, max=1),
    ],
)
def area_live_load(ctx: FeatureContext, values: dict) -> dict:
    """Calculate the live-load resultant over selected slabs using explicit pressure and reduction factor."""
    slabs = _slabs(ctx)
    ids = {x.strip() for x in values["slabIds"].split(",") if x.strip()}
    chosen = [s for s in slabs if s["id"] in ids]
    if ids - {s["id"] for s in slabs}:
        raise FeatureInputError("One or more slab ids do not exist.")
    area = sum(s["areaM2"] for s in chosen)
    effective = values["liveLoadKpa"] * values["reductionFactor"]
    return result(
        summary={
            "loadedSlabAreaM2": area,
            "enteredLiveLoadKpa": values["liveLoadKpa"],
            "effectiveLiveLoadKpa": effective,
            "totalLiveLoadKn": area * effective,
        }
    )


@feature(
    "planPlanZones.partitionLoad",
    "Partition Load",
    part="floorPlan",
    fields=[
        text("slabIds", "Slab ids", "S1,S2"),
        number("partitionLoadKpa", "Partition allowance", 1, unit="kPa", min=0),
        number("wallLineLoadKnPerM", "Known wall line load", 0, unit="kN/m", min=0),
        number("wallLengthM", "Wall length on floor", 0, unit="m", min=0),
    ],
)
def partition_load(ctx: FeatureContext, values: dict) -> dict:
    """Combine an area partition allowance with an explicit wall line load over selected panels."""
    slabs = _slabs(ctx)
    ids = {x.strip() for x in values["slabIds"].split(",") if x.strip()}
    chosen = [s for s in slabs if s["id"] in ids]
    if ids - {s["id"] for s in slabs}:
        raise FeatureInputError("One or more slab ids do not exist.")
    area = sum(s["areaM2"] for s in chosen)
    distributed = area * values["partitionLoadKpa"]
    wall = values["wallLengthM"] * values["wallLineLoadKnPerM"]
    return result(
        summary={
            "slabAreaM2": area,
            "areaPartitionLoadKn": distributed,
            "wallLoadKn": wall,
            "combinedPartitionLoadKn": distributed + wall,
        }
    )


@feature(
    "planPlanZones.oneWayDistribution",
    "One Way Distribution",
    part="floorPlan",
    fields=[
        number("panelShortSpanM", "Panel short span", 4, unit="m", min=0.1),
        number("panelLongSpanM", "Panel long span", 6, unit="m", min=0.1),
        number("areaLoadKpa", "Area load", 3, unit="kPa", min=0),
        select(
            "direction",
            "Span direction",
            [("short", "Short direction"), ("long", "Long direction")],
        ),
    ],
    requires_project=False,
)
def one_way_distribution(ctx: FeatureContext, values: dict) -> dict:
    """Convert one-way panel pressure into uniform edge line loads along the span direction."""
    span = values["panelShortSpanM"] if values["direction"] == "short" else values["panelLongSpanM"]
    transverse = (
        values["panelLongSpanM"] if values["direction"] == "short" else values["panelShortSpanM"]
    )
    line = values["areaLoadKpa"] * span / 2
    return result(
        summary={
            "spanDirection": values["direction"],
            "spanM": span,
            "tributaryWidthM": span / 2,
            "lineLoadKnPerMPerSupport": line,
            "totalPanelLoadKn": values["areaLoadKpa"] * span * transverse,
        }
    )


@feature(
    "planPlanZones.twoWayDistribution",
    "Two Way Distribution",
    part="floorPlan",
    fields=[
        number("shortSpanM", "Short span", 4, unit="m", min=0.1),
        number("longSpanM", "Long span", 6, unit="m", min=0.1),
        number("areaLoadKpa", "Area load", 3, unit="kPa", min=0),
    ],
)
def two_way_distribution(ctx: FeatureContext, values: dict) -> dict:
    """Partition rectangular slab load to four edges with 45-degree tributary boundaries."""
    lx, ly = sorted((values["shortSpanM"], values["longSpanM"]))
    q = values["areaLoadKpa"]
    if ly < lx:
        raise FeatureInputError("Long span must be at least the short span.")
    short_edge_area = lx**2 / 4
    long_edge_area = (lx * ly / 2) - lx**2 / 4
    rows = [
        {"edge": "short edge 1", "tributaryAreaM2": short_edge_area, "loadKn": q * short_edge_area},
        {"edge": "short edge 2", "tributaryAreaM2": short_edge_area, "loadKn": q * short_edge_area},
        {"edge": "long edge 1", "tributaryAreaM2": long_edge_area, "loadKn": q * long_edge_area},
        {"edge": "long edge 2", "tributaryAreaM2": long_edge_area, "loadKn": q * long_edge_area},
    ]
    return result(
        summary={
            "panelAreaM2": lx * ly,
            "distributedAreaM2": sum(r["tributaryAreaM2"] for r in rows),
            "totalLoadKn": sum(r["loadKn"] for r in rows),
        },
        tables=[
            table(
                "45-degree two-way tributary areas",
                [
                    ("edge", "Supporting edge"),
                    ("tributaryAreaM2", "Area", "m²"),
                    ("loadKn", "Load", "kN"),
                ],
                rows,
            )
        ],
        notes=[
            "Ideal rectangular panel with four supported edges and 45-degree tributary boundaries; openings and unequal edge stiffness are omitted."
        ],
    )


@feature(
    "planPlanZones.lineLoadTransfer",
    "Line Load Transfer",
    part="floorPlan",
    fields=[
        text("wallId", "Wall id", "W1"),
        number("wallUnitWeightKnPerM3", "Wall unit weight", 18, unit="kN/m³", min=0),
        number("wallThicknessMm", "Wall thickness", 200, unit="mm", min=1),
        number("wallHeightM", "Wall height", 3, unit="m", min=0),
        number("beamTributaryWidthM", "Beam tributary width", 3, unit="m", min=0),
    ],
)
def line_load_transfer(ctx: FeatureContext, values: dict) -> dict:
    """Calculate wall line load and convert it to an area-equivalent pressure over a beam tributary width."""
    plan = plan_data(ctx)
    wall = next((m for m in plan["walls"] if m["id"] == values["wallId"]), None)
    if wall is None:
        raise FeatureInputError("Choose an existing wall id.")
    line = (
        values["wallUnitWeightKnPerM3"] * values["wallThicknessMm"] / 1000 * values["wallHeightM"]
    )
    return result(
        summary={
            "wallId": wall["id"],
            "wallLineLoadKnPerM": line,
            "equivalentAreaLoadKpa": line / values["beamTributaryWidthM"]
            if values["beamTributaryWidthM"]
            else None,
            "beamTributaryWidthM": values["beamTributaryWidthM"],
        }
    )


@feature(
    "planPlanZones.zoneEdgeOffset",
    "Zone Edge Offset",
    part="floorPlan",
    fields=[
        text("boundaryMm", "Boundary x,y mm", "0,0;6000,0;6000,5000;0,5000"),
        number("insetMm", "Inset from boundary", 100, unit="mm", min=0),
    ],
    requires_project=False,
)
def zone_edge_offset(ctx: FeatureContext, values: dict) -> dict:
    """Compute an inward rectangular zone inset and remaining area."""
    pts = _polygon(values["boundaryMm"])
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    width = max(xs) - min(xs)
    depth = max(ys) - min(ys)
    if width <= 2 * values["insetMm"] or depth <= 2 * values["insetMm"]:
        raise FeatureInputError("Inset consumes the entire zone width or depth.")
    original = width * depth / 1e6
    remaining = (width - 2 * values["insetMm"]) * (depth - 2 * values["insetMm"]) / 1e6
    return result(
        summary={
            "originalEnvelopeAreaM2": original,
            "insetAreaM2": remaining,
            "excludedEdgeAreaM2": original - remaining,
            "insetMm": values["insetMm"],
        },
        notes=[
            "Inset area uses the polygon's axis-aligned rectangular envelope; angled boundaries need a polygon offset operation."
        ],
    )


@feature(
    "planPlanZones.excludeArea",
    "Exclude Area",
    part="floorPlan",
    fields=[
        text("slabId", "Slab id", "S1"),
        number("excludedAreaM2", "Excluded void area", 2, unit="m²", min=0),
        number("areaLoadKpa", "Area load", 3, unit="kPa", min=0),
    ],
)
def exclude_area(ctx: FeatureContext, values: dict) -> dict:
    """Subtract a void area from a slab panel's load area and resultant."""
    _, rows = profile(ctx)
    slab = next((r for r in rows if r["id"] == values["slabId"] and r["category"] == "slab"), None)
    if slab is None:
        raise FeatureInputError("Choose an existing slab id.")
    if values["excludedAreaM2"] > slab["areaM2"]:
        raise FeatureInputError("Excluded area exceeds the slab panel.")
    net = slab["areaM2"] - values["excludedAreaM2"]
    return result(
        summary={
            "grossAreaM2": slab["areaM2"],
            "excludedAreaM2": values["excludedAreaM2"],
            "netLoadedAreaM2": net,
            "netLoadKn": net * values["areaLoadKpa"],
        }
    )


@feature(
    "planPlanZones.zoneReCalculate",
    "Zone Re-calculate",
    part="floorPlan",
    fields=[
        number("areaToleranceM2", "Area change tolerance", 0.01, unit="m²", min=0),
        text("storey", "Storey id filter (blank for all)", ""),
    ],
)
def zone_recalculate(ctx: FeatureContext, values: dict) -> dict:
    """Recalculate each slab's area and identify panels changed beyond the entered tolerance."""
    slabs = _slabs(ctx, values["storey"] or None)
    plan = plan_data(ctx)
    raw = {s["id"]: s for s in plan["slabs"]}
    out = []
    for slab in slabs:
        geometry = raw[slab["id"]]
        coords = []
        from saengine.features.plan_common import point_xy

        for p in geometry["boundary"]:
            coords.append(point_xy(plan, p))
        area = (
            abs(
                sum(
                    coords[i][0] * coords[(i + 1) % len(coords)][1]
                    - coords[(i + 1) % len(coords)][0] * coords[i][1]
                    for i in range(len(coords))
                )
            )
            / 2e6
        )
        difference = area - slab["areaM2"]
        out.append(
            {
                "slabId": slab["id"],
                "storedAreaM2": slab["areaM2"],
                "recalculatedAreaM2": area,
                "differenceM2": difference,
                "changed": abs(difference) > values["areaToleranceM2"],
            }
        )
    return result(
        summary={"recalculatedSlabs": len(out), "changedAreas": sum(r["changed"] for r in out)},
        tables=[
            table(
                "Slab zone recalculation",
                [
                    ("slabId", "Slab"),
                    ("storedAreaM2", "Stored", "m²"),
                    ("recalculatedAreaM2", "Recalculated", "m²"),
                    ("differenceM2", "Difference", "m²"),
                    ("changed", "Changed"),
                ],
                out,
            )
        ],
    )
