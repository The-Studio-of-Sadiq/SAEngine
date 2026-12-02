"""Joints with dowel-type fasteners (bolts, dowels, nails) by the yield limit equations of
limit state timber design (batch Y). Every number is the pack's ``timber.limitState.joints``
(:class:`saengine.codes.material_method_tables.TimberDowelJoints`); a pack without it: the
joint is not covered (:class:`JointNotCovered`).

Per shear plane:

- embedment strength fh,0,k = a (1 - b d) ρk (bolts, dowels, pre-drilled nails) or a ρk d^c
  (nails without pre-drilling), at the angle α to the grain fh,0,k / (k90 sin²α + cos²α),
  k90 = e + f d by the wood kind (nails: no angle reduction);
- yield moment My,Rk = m fu,k d^n;
- the failure modes of timber-to-timber joints in single shear (six modes) and double shear
  (four modes), and of steel-to-timber joints with thin or thick plates (thin: t <= 0.5 d,
  thick: t >= d, linear between the two), with the rope effect Fax,Rk / 4 at most the pack's
  share of the Johansen part by fastener;
- the effective number of bolts or dowels in a row along the grain nef = min(n, n^p (a1 /
  (q d))^r), linear to n at 90° to the grain;
- design resistance Fv,Rd = planes × nef × rows × Fv,Rk × kmod / γM, against FEd;
- slip moduli Kser = ρm^1.5 d^s / u per shear plane (× the steel factor with steel plates),
  Ku = share × Kser and Kser,fin = Kser / (1 + kdef).

- the least spacings a1 (along the grain) and a2 (across it) and the end and edge distances
  a3 and a4 (loaded or unloaded) of the pack's ``spacing`` rules at the force-to-grain angle α:
  max((A + B |cos α| + C |sin α|) d, sinMm |sin α|, minD d, minMm); a spacing not given is not
  checked, and a pack without the rules does not cover them.

Block shear and plug shear of the timber are not checked here (said in the notes).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from saengine.design.timber import limit_state

KINDS = ("bolt", "dowel", "nailPredrilled", "nail")
CONFIGS = ("timberSingle", "timberDouble", "steelSingle", "steelCentral", "steelOuter")


class JointNotCovered(ValueError):
    """The code pack in force gives no yield limit method for dowel-type joints."""


def joints_table() -> Any:
    """The pack's ``timber.limitState.joints``; :class:`JointNotCovered` when it has none."""
    t = limit_state.table()
    group = getattr(t, "joints", None) if t is not None else None
    if group is None:
        raise JointNotCovered(
            "Dowel-type timber joints by the yield limit equations are not covered by the "
            "active code pack (choose a pack whose timber method is limit state design with "
            "a joints group)."
        )
    return group


def kdef(kind: str, service_class: str) -> float:
    """kdef of the pack by the timber kind (solid, glulam) and the service class."""
    t = limit_state.table()
    by_kind = t.kdef.get(kind) or t.kdef.get("solid")
    if by_kind is None or str(service_class) not in by_kind:
        raise JointNotCovered(f"kdef for service class {service_class} is not in the code pack")
    return float(by_kind[str(service_class)])


def kmod(kind: str, service_class: str, duration: str) -> float:
    """kmod of the pack by the timber kind, the service class and the load-duration class."""
    t = limit_state.table()
    by_kind = t.kmod.get(kind) or t.kmod.get("solid")
    try:
        return float(by_kind[f"{service_class}.{duration}"])
    except (KeyError, TypeError) as error:
        raise JointNotCovered(
            f"kmod for service class {service_class}, duration '{duration}' is not in the code pack"
        ) from error


def embedment(d: float, rho_k: float, alpha_deg: float, wood: str, fastener: str) -> float:
    """fh,α,k [MPa] of the timber under a fastener of diameter d [mm]."""
    j = joints_table()
    if fastener == "nail":
        a, c = j.nailEmbedment
        return float(a) * rho_k * d ** float(c)
    a, b = j.embedment
    f0 = float(a) * (1.0 - float(b) * d) * rho_k
    if fastener == "nailPredrilled":
        return f0
    e, f = j.k90.get(wood) or j.k90["softwood"]
    k90 = float(e) + float(f) * d
    s = math.sin(math.radians(alpha_deg))
    return f0 / (k90 * s * s + (1.0 - s * s))


def yield_moment(fu: float, d: float) -> float:
    """My,Rk [N·mm] of a fastener of tensile strength fu [MPa] and diameter d [mm]."""
    m, n = joints_table().yieldMoment
    return float(m) * fu * d ** float(n)


def _rope(johansen: float, fax: float, fastener: str) -> float:
    share = float(joints_table().ropeShare.get(fastener, 0.0))
    return min(fax / 4.0, share * johansen)


def modes(
    config: str,
    d: float,
    t1: float,
    t2: float,
    fh1: float,
    fh2: float,
    my: float,
    fax: float = 0.0,
    fastener: str = "bolt",
    plate: float = 0.0,
) -> dict[str, float]:
    """The characteristic load-carrying capacity [N] per shear plane of each failure mode.

    t1 the side member (or the timber of a steel-to-timber joint), t2 the central member
    (single shear: the other member), ``plate`` the steel plate thickness."""
    k1, k2 = (float(v) for v in joints_table().modeFactors)
    beta = fh2 / fh1
    m: dict[str, float] = {}

    def rope(j: float) -> float:
        return j + _rope(j, fax, fastener)

    if config == "timberSingle":
        r = t2 / t1
        m["a"] = fh1 * t1 * d
        m["b"] = fh2 * t2 * d
        m["c"] = rope(
            fh1
            * t1
            * d
            / (1 + beta)
            * (math.sqrt(beta + 2 * beta**2 * (1 + r + r * r) + beta**3 * r * r) - beta * (1 + r))
        )
        m["d"] = rope(
            k1
            * fh1
            * t1
            * d
            / (2 + beta)
            * (
                math.sqrt(2 * beta * (1 + beta) + 4 * beta * (2 + beta) * my / (fh1 * d * t1**2))
                - beta
            )
        )
        m["e"] = rope(
            k1
            * fh1
            * t2
            * d
            / (1 + 2 * beta)
            * (
                math.sqrt(
                    2 * beta**2 * (1 + beta) + 4 * beta * (1 + 2 * beta) * my / (fh1 * d * t2**2)
                )
                - beta
            )
        )
        m["f"] = rope(k2 * math.sqrt(2 * beta / (1 + beta)) * math.sqrt(2 * my * fh1 * d))
        return m
    if config == "timberDouble":
        m["g"] = fh1 * t1 * d
        m["h"] = 0.5 * fh2 * t2 * d
        m["j"] = rope(
            k1
            * fh1
            * t1
            * d
            / (2 + beta)
            * (
                math.sqrt(2 * beta * (1 + beta) + 4 * beta * (2 + beta) * my / (fh1 * d * t1**2))
                - beta
            )
        )
        m["k"] = rope(k2 * math.sqrt(2 * beta / (1 + beta)) * math.sqrt(2 * my * fh1 * d))
        return m
    thin_share = float(joints_table().thinPlateShare)
    thinness = 0.0 if plate <= 0.5 * d else 1.0 if plate >= d else (plate - 0.5 * d) / (0.5 * d)

    def blend(thin: dict[str, float], thick: dict[str, float]) -> dict[str, float]:
        lo, hi = min(thin.values()), min(thick.values())
        out = {f"thin {k}": v for k, v in thin.items()} if thinness < 1 else {}
        if thinness > 0:
            out.update({f"thick {k}": v for k, v in thick.items()})
        if 0 < thinness < 1:
            out = {"interpolated": lo + (hi - lo) * thinness}
        return out

    if config == "steelSingle":
        thin = {
            "a": thin_share * fh1 * t1 * d,
            "b": rope(k2 * math.sqrt(2 * my * fh1 * d)),
        }
        thick = {
            "c": fh1 * t1 * d,
            "d": rope(fh1 * t1 * d * (math.sqrt(2 + 4 * my / (fh1 * d * t1**2)) - 1)),
            "e": rope(2 * k2 * math.sqrt(my * fh1 * d)),
        }
        return blend(thin, thick)
    if config == "steelCentral":
        return {
            "f": fh1 * t1 * d,
            "g": rope(fh1 * t1 * d * (math.sqrt(2 + 4 * my / (fh1 * d * t1**2)) - 1)),
            "h": rope(2 * k2 * math.sqrt(my * fh1 * d)),
        }
    if config == "steelOuter":
        thin = {"j": 0.5 * fh2 * t2 * d, "k": rope(k2 * math.sqrt(2 * my * fh2 * d))}
        thick = {"l": 0.5 * fh2 * t2 * d, "m": rope(2 * k2 * math.sqrt(my * fh2 * d))}
        return blend(thin, thick)
    raise ValueError(f"unknown joint configuration '{config}'")


def planes(config: str) -> int:
    return 2 if config in ("timberDouble", "steelCentral", "steelOuter") else 1


def effective_number(n: int, a1: float, d: float, alpha_deg: float, fastener: str) -> float:
    """nef of n bolts or dowels in a row along the grain (nails: n), linear to n at 90°."""
    if n <= 1 or fastener not in ("bolt", "dowel"):
        return float(n)
    p, q, r = (float(v) for v in joints_table().groupFactor)
    along = min(float(n), n**p * (a1 / (q * d)) ** r)
    share = abs(alpha_deg) / 90.0
    return along + (n - along) * min(1.0, share)


def slip(rho_m: float, d: float, fastener: str, steel: bool) -> float:
    """Kser [N/mm] per shear plane per fastener."""
    j = joints_table()
    s, u = j.slip.get(fastener) or j.slip["bolt"]
    k = rho_m**1.5 * d ** float(s) / float(u)
    return k * (float(j.steelFactor) if steel else 1.0)


#: The spacings and distances checked, by the rule names of the pack.
SPACINGS = {
    "a1": "Spacing a1 along the grain",
    "a2": "Spacing a2 across the grain",
    "a3t": "Loaded end distance a3,t",
    "a3c": "Unloaded end distance a3,c",
    "a4t": "Loaded edge distance a4,t",
    "a4c": "Unloaded edge distance a4,c",
}


def least_spacing(rule_name: str, fastener: str, d: float, alpha_deg: float) -> float | None:
    """The least spacing or distance [mm] of a rule (a1, a2, a3t, a3c, a4t, a4c) at the angle
    α between the force and the grain; None when the pack gives no rules."""
    rules = joints_table().spacing
    kind = (rules or {}).get(fastener)
    if kind is None:
        return None
    rule = getattr(kind, rule_name)
    if kind.largeFrom is not None and d >= float(kind.largeFrom) - 1e-9:
        rule = kind.large.get(rule_name, rule)
    a = math.radians(alpha_deg)
    cos, sin = abs(math.cos(a)), abs(math.sin(a))
    k0, k1, k2 = (float(v) for v in rule.terms)
    return max(
        (k0 + k1 * cos + k2 * sin) * d,
        float(rule.sinMm) * sin,
        float(rule.minD) * d,
        float(rule.minMm),
    )


def spacing_checks(
    fastener: str,
    d: float,
    alpha_deg: float,
    given: dict[str, float],
    end_loaded: bool,
    edge_loaded: bool,
) -> list[dict[str, Any]]:
    """The spacings given (a1, a2, a3, a4 [mm], 0: not given) against their least values."""
    out = []
    for name, value in given.items():
        if value <= 0:
            continue
        rule = name
        if name == "a3":
            rule = "a3t" if end_loaded else "a3c"
        elif name == "a4":
            rule = "a4t" if edge_loaded else "a4c"
        need = least_spacing(rule, fastener, d, alpha_deg)
        if need is None:
            continue
        out.append(
            {
                "rule": rule,
                "name": SPACINGS[rule],
                "required": need,
                "provided": float(value),
                "ok": value + 1e-9 >= need,
            }
        )
    return out


@dataclass
class JointResult:
    modes: dict[str, float]
    governing: str
    fvrk: float  # N per plane per fastener
    fvrd: float  # N, whole joint
    nef: float
    fh1: float
    fh2: float
    my: float
    kser: float
    ku: float
    kser_fin: float
    utilisation: float | None
    notes: list[str] = field(default_factory=list)
    spacing: list[dict[str, Any]] = field(default_factory=list)


def check(
    *,
    config: str,
    fastener: str,
    d: float,
    fu: float,
    t1: float,
    t2: float,
    rho_k1: float,
    rho_k2: float,
    rho_m: float,
    alpha1: float = 0.0,
    alpha2: float = 0.0,
    wood: str = "softwood",
    kind: str = "solid",
    service_class: str = "1",
    duration: str = "medium",
    n_row: int = 1,
    rows: int = 1,
    a1: float = 0.0,
    fax: float = 0.0,
    plate: float = 0.0,
    f_ed: float = 0.0,
    a2: float = 0.0,
    a3: float = 0.0,
    a4: float = 0.0,
    end_loaded: bool = True,
    edge_loaded: bool = False,
) -> JointResult:
    """Checks a joint: N, mm, MPa, kg/m³, degrees. FEd [N] on the whole joint; a1 to a4 [mm]
    the spacings and distances in member 1 (0: not given, not checked)."""
    if fastener not in KINDS:
        raise ValueError(f"unknown fastener '{fastener}'")
    j = joints_table()
    fh1 = embedment(d, rho_k1, alpha1, wood, fastener)
    fh2 = embedment(d, rho_k2, alpha2, wood, fastener)
    my = yield_moment(fu, d)
    m = modes(config, d, t1, t2, fh1, fh2, my, fax, fastener, plate)
    gov = min(m, key=lambda k: m[k])
    fvrk = m[gov]
    if n_row > 1 and a1 <= 0 and fastener in ("bolt", "dowel"):
        raise ValueError("the spacing a1 of the bolts or dowels in a row is needed")
    nef = effective_number(n_row, a1, d, alpha1, fastener)
    km = kmod(kind, service_class, duration)
    fvrd = planes(config) * nef * rows * fvrk * km / float(j.gammaM)
    steel = config.startswith("steel")
    ks = slip(rho_m, d, fastener, steel)
    kd = kdef(kind, service_class)
    spaced = spacing_checks(
        fastener,
        d,
        alpha1,
        {"a1": a1 if n_row > 1 else 0.0, "a2": a2 if rows > 1 else 0.0, "a3": a3, "a4": a4},
        end_loaded,
        edge_loaded,
    )
    notes = ["Block shear and plug shear of the timber are not checked by this method."]
    if j.spacing is None:
        notes.append(
            "The code pack gives no least spacings or end and edge distances: not covered."
        )
    elif fastener not in j.spacing:
        notes.append(f"The code pack gives no least spacings of a {fastener}: not covered.")
    else:
        missing = [
            n
            for n, v in (("a1", a1 if n_row > 1 else 1), ("a2", a2 if rows > 1 else 1),
                         ("a3", a3), ("a4", a4))
            if v <= 0
        ]  # fmt: skip
        if missing:
            notes.append(f"Not given, not checked: {', '.join(missing)}.")
    return JointResult(
        modes=m,
        governing=gov,
        fvrk=fvrk,
        fvrd=fvrd,
        nef=nef,
        fh1=fh1,
        fh2=fh2,
        my=my,
        kser=ks,
        ku=float(j.ultimateShare) * ks,
        kser_fin=ks / (1.0 + kd),
        utilisation=(f_ed / fvrd) if f_ed > 0 and fvrd > 0 else None,
        notes=notes,
        spacing=spaced,
    )
