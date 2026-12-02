"""Tensile Membranes - Design tab (alpha 9 L7): the cutting patterns of a fabric membrane type of
04 Objects (saengine.fem.cutting_patterns): its found form cut into panels for the fabric roll,
flattened, compensated, and written as DXF.

The compensations, the distortion limit and the seam allowance come from the code pack
(``membranes.cutting``); the fabric's roll width, and its compensations when its biaxial test
gives them, are entered here.
"""

from __future__ import annotations

import re
from typing import Any

from saengine.features import (
    FeatureContext,
    FeatureInputError,
    feature,
    number,
    result,
    table,
    text,
)
from saengine.features.fem_common import export_fem_file, load_objects


@feature(
    "design.cuttingPatterns",
    "Cutting Patterns",
    part="fem",
    fields=[
        text(
            "type",
            "Membrane type (empty: the first)",
            "",
            help="The id of a fabric membrane type of 04 Objects.",
        ),
        number("fabricWidth", "Fabric roll width", 2500, unit="mm", min=300, max=6000),
        number(
            "warp",
            "Warp compensation (0: the code pack's)",
            0,
            unit="%",
            min=0,
            max=10,
            help="The fabric's warp strain under the prestress, from its biaxial test.",
        ),
        number(
            "fill",
            "Fill compensation (0: the code pack's)",
            0,
            unit="%",
            min=0,
            max=10,
            help="The fabric's fill strain under the prestress, from its biaxial test.",
        ),
    ],
    help="Cuts a fabric membrane's found form into panels along its warp lines that fit the "
    "fabric roll, flattens them, shrinks them by the compensation and writes them as DXF.",
)
def cutting_patterns(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    from saengine.codes import context as code_context
    from saengine.design import membranes
    from saengine.fem import cutting_patterns as cp
    from saengine.report.clauses import in_force

    _, types = load_objects(ctx)
    found = {k: o for k, o in types.items() if getattr(o, "kind", None) == "membrane"}
    if not found:
        raise FeatureInputError("04 Objects has no membrane type.")
    wanted = str(values.get("type") or "").strip()
    key = wanted or next(iter(found))
    if key not in found:
        raise FeatureInputError(f"'{key}' is not a membrane type of 04 Objects.")
    membrane = found[key]
    if getattr(membrane, "system", "fabric") != "fabric":
        raise FeatureInputError(f"'{key}' is a cable net: it has no fabric to cut.")
    with in_force(ctx.root):
        rules = code_context.table("membranes") if code_context.current().has("membranes") else None
        rule = getattr(rules, "cutting", None)
        if rule is None:
            raise FeatureInputError("The code pack in force does not cover cutting patterns.")
        clause = str(rules.clauses.get("cutting", "")) if rules is not None else ""
        net = membranes.found_form(membrane)
        warp = float(values.get("warp") or 0) / 100 or None
        fill = float(values.get("fill") or 0) / 100 or None
        try:
            panels, notes = cp.panels(
                net, float(values.get("fabricWidth") or 2500), rule, warp=warp, fill=fill
            )
        except ValueError as error:
            raise FeatureInputError(str(error)) from None
        seam = float(rule.seamWidth)
        limit = float(rule.distortionLimit)
    rows = [
        {
            "panel": f"P{p.index}",
            "strips": f"{p.first}-{p.last}",
            "length": round(p.length),
            "width": round(p.width),
            "cutWidth": round(p.width + 2 * seam),
            "area": round(p.area, 2),
            "distortion": round(100 * p.distortion, 3),
            "ok": "OK" if p.ok else "CHECK",
            "note": "; ".join(p.notes),
        }
        for p in panels
    ]
    summary: dict[str, Any] = {
        "panels": len(panels),
        "fabricArea": round(sum(p.area for p in panels), 2),
        "worstDistortion": round(100 * max(p.distortion for p in panels), 3),
        "ok": all(p.ok for p in panels),
    }
    if ctx.root is not None:
        name = re.sub(r"[^A-Za-z0-9_.-]+", "-", key) + "-cutting-patterns.dxf"
        path = export_fem_file(ctx, name, cp.dxf(panels, seam))
        summary["dxf"] = str(path.relative_to(ctx.root)).replace("\\", "/")
    return result(
        summary=summary,
        tables=[
            table(
                "Panels",
                [
                    ("panel", "Panel"),
                    ("strips", "Grid lines"),
                    ("length", "Length", "mm"),
                    ("width", "Width (cut)", "mm"),
                    ("cutWidth", "With seams", "mm"),
                    ("area", "Area on the form", "m²"),
                    ("distortion", "Distortion", "%"),
                    ("ok", "Result"),
                    ("note", "Note"),
                ],
                rows,
            )
        ],
        notes=[
            *notes,
            (
                f"Distortion: the largest change of a link or quad diagonal's length by flattening, "
                f"at most {100 * limit:g} %."
            ),
            *([clause] if clause else []),
        ],
    )
