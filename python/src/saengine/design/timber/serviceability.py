"""Deflections and floor vibration of timber members by limit state timber design (batch Y).
Every limit is the pack's ``timber.limitState.serviceability`` and kdef its ``kdef``; a pack
without them: not covered (:class:`ServiceabilityNotCovered`).

- Simply supported member under uniform permanent and variable loads: w_inst = 5 q L⁴ /
  (384 E0,mean I); the final deflection w_fin = w_inst,G (1 + kdef) + w_inst,Q (1 + ψ2 kdef)
  and the net final deflection w_net,fin = w_fin - w_c (precamber); against L / the pack's
  limits.
- Residential floors of joists (per metre of width): the fundamental frequency f1 = π / (2 l²)
  √((EI)l / m) above the pack's least frequency, the deflection under a 1 kN point load against
  a [mm/kN] (the load carried by the number of joists the engineer gives), the number of
  first-order modes below 40 Hz n40 = (((40 / f1)² - 1) (b / l)⁴ (EI)l / (EI)b)^0.25 and the
  unit impulse velocity response v = 4 (0.4 + 0.6 n40) / (m b l + 200) <= b^(f1 ζ - 1).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from saengine.design.timber import limit_state
from saengine.design.timber.dowel_joints import JointNotCovered, kdef


class ServiceabilityNotCovered(ValueError):
    """The code pack in force gives no serviceability limits for timber."""


def service_table() -> Any:
    t = limit_state.table()
    group = getattr(t, "serviceability", None) if t is not None else None
    if group is None:
        raise ServiceabilityNotCovered(
            "Timber deflection limits and floor vibration are not covered by the active code "
            "pack (choose a pack whose timber method is limit state design with a "
            "serviceability group)."
        )
    return group


@dataclass
class Row:
    name: str
    value: float
    limit: float
    unit: str
    ratio: float
    ok: bool
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "check": self.name,
            "value": self.value,
            "limit": self.limit,
            "unit": self.unit,
            "ratio": self.ratio,
            "status": "OK" if self.ok else "FAIL",
            "note": self.note,
        }


def _at_most(name: str, value: float, limit: float, unit: str, note: str = "") -> Row:
    ratio = value / limit if limit > 0 else math.inf
    return Row(name, value, limit, unit, ratio, ratio <= 1.0 + 1e-9, note)


@dataclass
class DeflectionResult:
    w_g: float
    w_q: float
    w_inst: float
    w_fin: float
    w_net_fin: float
    kdef: float
    rows: list[Row] = field(default_factory=list)


def deflection(
    *,
    span: float,
    ei: float,
    g: float,
    q: float,
    psi2: float,
    kind: str = "solid",
    service_class: str = "1",
    precamber: float = 0.0,
) -> DeflectionResult:
    """span [mm], EI [N·mm²], g and q [N/mm]: the deflections [mm] and their checks."""
    s = service_table()
    kd = kdef(kind, service_class)
    w_g = 5 * g * span**4 / (384 * ei)
    w_q = 5 * q * span**4 / (384 * ei)
    w_fin = w_g * (1 + kd) + w_q * (1 + psi2 * kd)
    w_net = w_fin - precamber
    rows = [
        _at_most(
            "Instantaneous deflection (variable)",
            w_q,
            span / s.instantaneous,
            "mm",
            f"L / {s.instantaneous:g}",
        ),
        _at_most("Net final deflection", w_net, span / s.netFinal, "mm", f"L / {s.netFinal:g}"),
        _at_most("Final deflection", w_fin, span / s.final, "mm", f"L / {s.final:g}"),
    ]
    return DeflectionResult(w_g, w_q, w_g + w_q, w_fin, w_net, kd, rows)


@dataclass
class VibrationResult:
    f1: float
    point: float
    n40: float
    v: float
    v_lim: float
    rows: list[Row] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def floor_vibration(
    *,
    span: float,
    width: float,
    ei_l: float,
    ei_b: float,
    mass: float,
    joist_ei: float,
    sharing: float = 1.0,
) -> VibrationResult:
    """span l and width b [m], (EI)l and (EI)b [N·m²/m], mass m [kg/m²], the EI of one joist
    [N·m²] and the number of joists sharing a 1 kN point load (the engineer's)."""
    s = service_table()
    f1 = math.pi / (2 * span**2) * math.sqrt(ei_l / mass)
    point = 1000.0 * span**3 / (48 * joist_ei * max(sharing, 1.0)) * 1000.0  # mm under 1 kN
    rows: list[Row] = []
    notes: list[str] = []
    ratio = s.frequencyMin / f1
    rows.append(
        Row(
            "Fundamental frequency f1",
            f1,
            s.frequencyMin,
            "Hz",
            ratio,
            f1 > s.frequencyMin,
            "above the least frequency",
        )
    )
    rows.append(
        _at_most(
            "Deflection under 1 kN",
            point,
            s.pointDeflection,
            "mm/kN",
            f"{sharing:g} joist(s) share the load",
        )
    )
    n40 = 0.0
    v = v_lim = math.nan
    if f1 >= 40.0:
        notes.append("f1 is 40 Hz or more: no modes below 40 Hz (n40 = 0).")
    else:
        n40 = (((40 / f1) ** 2 - 1) * (width / span) ** 4 * ei_l / ei_b) ** 0.25
    v = 4 * (0.4 + 0.6 * n40) / (mass * width * span + 200)
    v_lim = s.impulseBase ** (f1 * s.damping - 1)
    rows.append(
        _at_most(
            "Unit impulse velocity v",
            v,
            v_lim,
            "m/(N·s²)",
            f"b^(f1 ζ - 1), b {s.impulseBase:g}, ζ {s.damping:g}",
        )
    )
    if f1 <= s.frequencyMin:
        notes.append(
            f"f1 is not above {s.frequencyMin:g} Hz: the floor needs a special investigation."
        )
    notes.append("The floor is taken as rectangular and supported on all four sides.")
    return VibrationResult(f1, point, n40, v, v_lim, rows, notes)


__all__ = [
    "JointNotCovered",
    "ServiceabilityNotCovered",
    "deflection",
    "floor_vibration",
]
