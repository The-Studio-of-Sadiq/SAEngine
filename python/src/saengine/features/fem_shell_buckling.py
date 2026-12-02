"""Nonlinear tab, Stability group: buckling of unstiffened steel cylinders by stress design of
the membrane stresses (:mod:`saengine.design.steel.shell_buckling`, the code pack's
``shellStructures.buckling``)."""

from __future__ import annotations

from typing import Any

from saengine.design.steel import shell_buckling
from saengine.features import (
    FeatureContext,
    FeatureInputError,
    feature,
    number,
    result,
    select,
    table,
)

_BOUNDARY = [("BC1", "BC1 (clamped or pinned, radially and axially held)"),
             ("BC2", "BC2 (radially held, axially free)"),
             ("BC3", "BC3 (free edge)")]  # fmt: skip


@feature(
    "femNonlinear.shellBuckling",
    "Shell Buckling",
    part="fem",
    fields=[
        number("radiusMm", "Middle-surface radius r", 2000.0, unit="mm", min=10.0),
        number("thicknessMm", "Wall thickness t", 10.0, unit="mm", min=0.5),
        number("lengthMm", "Length between boundaries l", 6000.0, unit="mm", min=1.0),
        number("fyMpa", "Yield strength fy", 355.0, unit="MPa", min=100.0),
        number("eMpa", "Elastic modulus E", 210000.0, unit="MPa", min=1000.0),
        select("quality", "Fabrication quality class", [("A", "A"), ("B", "B"), ("C", "C")], "B"),
        select("top", "Top boundary", _BOUNDARY, "BC1"),
        select("bottom", "Bottom boundary", _BOUNDARY, "BC1"),
        number("sigmaX", "Meridional membrane stress σx,Ed (compression +)", 80.0, unit="MPa"),
        number(
            "sigmaTheta", "Circumferential membrane stress σθ,Ed (compression +)", 10.0, unit="MPa"
        ),
        number("tau", "Membrane shear stress τEd", 20.0, unit="MPa"),
    ],
    help="Buckling of an unstiffened steel cylinder (tube, silo or tank wall, tower) under its "
    "design membrane stresses: critical stresses, slenderness, reduction factors, design "
    "resistances and their interaction, by the code pack's shell buckling method.",
    requires_project=False,
)
def shell_buckling_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    try:
        r = shell_buckling.check(
            r=values["radiusMm"],
            t=values["thicknessMm"],
            length=values["lengthMm"],
            fy=values["fyMpa"],
            e=values["eMpa"],
            quality=values["quality"],
            top=values["top"],
            bottom=values["bottom"],
            sigma_x=values["sigmaX"],
            sigma_theta=values["sigmaTheta"],
            tau=values["tau"],
        )
    except ValueError as error:
        raise FeatureInputError(str(error)) from error
    clause = shell_buckling.clause()
    return result(
        summary={
            "omega": r.omega,
            "interaction": r.interaction,
            "utilisation": r.utilisation,
            "status": "OK" if r.ok else "FAIL",
        },
        tables=[
            table(
                "Shell buckling by membrane stress component",
                [
                    ("component", "Component", ""),
                    ("critical", "Critical stress", "MPa"),
                    ("slenderness", "λ", ""),
                    ("alpha", "α", ""),
                    ("lambdaP", "λp", ""),
                    ("chi", "χ", ""),
                    ("resistance", "Design resistance", "MPa"),
                    ("stress", "Design stress", "MPa"),
                    ("ratio", "Utilisation", ""),
                    ("status", "Status", ""),
                    ("note", "Length class", ""),
                ],
                [c.as_dict() for c in r.components],
            ),
            table(
                "Interaction",
                [("check", "Check", ""), ("ratio", "Utilisation", ""), ("status", "Status", "")],
                [
                    {
                        "check": "Combined membrane stresses",
                        "ratio": r.interaction,
                        "status": "OK" if r.interaction <= 1.0 + 1e-9 else "FAIL",
                    }
                ],
            ),
        ],
        notes=[*([f"Clauses: {clause}."] if clause else []), *r.notes],
    )
