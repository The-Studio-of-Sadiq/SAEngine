"""Analysis Charts - Serviceability tab, Timber group: deflections with creep and the vibration
of residential timber floors by the code pack's ``timber.limitState.serviceability``
(:mod:`saengine.design.timber.serviceability`)."""

from __future__ import annotations

from typing import Any

from saengine.design.timber import limit_state, serviceability
from saengine.features import (
    FeatureContext,
    FeatureInputError,
    feature,
    number,
    result,
    select,
    table,
)

_ROWS = [
    ("check", "Check", ""),
    ("value", "Value", ""),
    ("limit", "Limit", ""),
    ("unit", "Unit", ""),
    ("ratio", "Utilisation", ""),
    ("status", "Status", ""),
    ("note", "Note", ""),
]


def _clause(key: str) -> str:
    t = limit_state.table()
    return str(t.clauses.get(key, "")) if t is not None else ""


@feature(
    "femServiceability.timberDeflection",
    "Timber Deflection",
    part="fem",
    fields=[
        number("spanM", "Span L", 4.2, unit="m", min=0.5),
        number("widthMm", "Section width b", 45.0, unit="mm", min=10.0),
        number("depthMm", "Section depth h", 220.0, unit="mm", min=20.0),
        number("e0meanGpa", "E0,mean", 11.0, unit="GPa", min=1.0),
        number("spacingM", "Spacing (loaded width)", 0.6, unit="m", min=0.05),
        number("gKpa", "Permanent load gk", 0.5, unit="kN/m²", min=0.0),
        number("qKpa", "Variable load qk", 2.0, unit="kN/m²", min=0.0),
        number("psi2", "ψ2 of the variable load", 0.3, min=0.0, max=1.0),
        number("precamberMm", "Precamber wc", 0.0, unit="mm", min=0.0),
        select("kind", "Timber", [("solid", "Solid"), ("glulam", "Glued laminated")], "solid"),
        select("serviceClass", "Service class", [("1", "1"), ("2", "2"), ("3", "3")], "1"),
    ],
    help="Instantaneous, final (with creep kdef of the service class) and net final "
    "deflections of a simply supported timber member, against the code pack's span ratios.",
    requires_project=False,
)
def timber_deflection(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    span = values["spanM"] * 1000.0
    ei = values["e0meanGpa"] * 1000.0 * values["widthMm"] * values["depthMm"] ** 3 / 12.0
    s = values["spacingM"]
    try:
        r = serviceability.deflection(
            span=span,
            ei=ei,
            g=values["gKpa"] * s,
            q=values["qKpa"] * s,
            psi2=values["psi2"],
            kind=values["kind"],
            service_class=values["serviceClass"],
            precamber=values["precamberMm"],
        )
    except ValueError as error:
        raise FeatureInputError(str(error)) from error
    worst = max(r.rows, key=lambda row: row.ratio)
    clause = _clause("deflection")
    return result(
        summary={
            "wInstMm": r.w_q,
            "wFinMm": r.w_fin,
            "wNetFinMm": r.w_net_fin,
            "kdef": r.kdef,
            "utilisation": worst.ratio,
            "status": "OK" if all(row.ok for row in r.rows) else "FAIL",
        },
        tables=[table("Timber deflections", _ROWS, [row.as_dict() for row in r.rows])],
        notes=[
            *([f"Clauses: {clause}."] if clause else []),
            (
                f"w_inst,G {r.w_g:.2f} mm, w_inst,Q {r.w_q:.2f} mm; w_fin = w_inst,G (1 + kdef) + "
                f"w_inst,Q (1 + ψ2 kdef), kdef {r.kdef:g}."
            ),
            "ψ2 is the engineer's value for the variable action (from the project's combinations).",
        ],
    )


@feature(
    "femServiceability.timberFloorVibration",
    "Timber Floor Vibration",
    part="fem",
    fields=[
        number("spanM", "Span l", 4.2, unit="m", min=0.5),
        number("floorWidthM", "Floor width b", 5.0, unit="m", min=0.5),
        number("joistWidthMm", "Joist width", 45.0, unit="mm", min=10.0),
        number("joistDepthMm", "Joist depth", 220.0, unit="mm", min=20.0),
        number("spacingM", "Joist spacing", 0.6, unit="m", min=0.05),
        number("e0meanGpa", "E0,mean", 11.0, unit="GPa", min=1.0),
        number("eiB", "Cross stiffness (EI)b", 1.5e4, unit="N·m²/m", min=1.0),
        number("massKgM2", "Floor mass m", 45.0, unit="kg/m²", min=1.0),
        number("sharing", "Joists sharing a point load", 1.0, min=1.0),
    ],
    help="Residential timber floor: fundamental frequency, deflection under a 1 kN point load "
    "and the unit impulse velocity response against the code pack's limits.",
    requires_project=False,
)
def timber_floor_vibration(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    joist_ei = (
        values["e0meanGpa"]
        * 1e9
        * (values["joistWidthMm"] / 1000.0)
        * (values["joistDepthMm"] / 1000.0) ** 3
        / 12.0
    )
    try:
        r = serviceability.floor_vibration(
            span=values["spanM"],
            width=values["floorWidthM"],
            ei_l=joist_ei / values["spacingM"],
            ei_b=values["eiB"],
            mass=values["massKgM2"],
            joist_ei=joist_ei,
            sharing=values["sharing"],
        )
    except ValueError as error:
        raise FeatureInputError(str(error)) from error
    worst = max(r.rows, key=lambda row: row.ratio)
    clause = _clause("vibration")
    return result(
        summary={
            "f1Hz": r.f1,
            "pointDeflectionMmPerKn": r.point,
            "n40": r.n40,
            "impulseVelocity": r.v,
            "impulseVelocityLimit": r.v_lim,
            "utilisation": worst.ratio,
            "status": "OK" if all(row.ok for row in r.rows) else "FAIL",
        },
        tables=[table("Timber floor vibration", _ROWS, [row.as_dict() for row in r.rows])],
        notes=[*([f"Clauses: {clause}."] if clause else []), *r.notes],
    )
