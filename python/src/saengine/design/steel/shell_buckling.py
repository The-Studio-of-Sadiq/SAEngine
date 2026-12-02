"""Buckling of unstiffened steel cylinders (tubes, silo and tank walls, towers) by the stress
design of the membrane stresses (batch Y). Every factor is the pack's
``shellStructures.buckling`` (:class:`saengine.codes.bridge_special_tables.ShellBucklingRules`);
a pack without it: not covered (:class:`ShellBucklingNotCovered`).

From the middle-surface radius r, the wall thickness t, the length l between boundaries or
ring stiffeners and the boundary pair:

- ω = l / √(r t); the elastic critical stresses (classical shell theory, ν = 0.3):
  meridional σx,Rcr = 0.605 E Cx t / r with Cx of short (ω <= 1.7: 1.36 - 1.83 / ω + 2.07 / ω²),
  medium (1) and long (ω > 0.5 r / t: max(1 + 0.2 / Cxb (1 - 2 ω t / r), the floor)) cylinders;
  circumferential σθ,Rcr = 0.92 E (Cθ / ω) t / r (short, ω / Cθ < 20: Cθs of the pack; long,
  ω / Cθ > 1.63 r / t: E (t / r)² (0.275 + 2.03 (Cθ r / (ω t))⁴)); shear τRcr = 0.75 E Cτ
  √(1 / ω) t / r with Cτ = √(1 + 42 / ω³) (short, ω < 10), 1, or √(ω t / r) / 3 (long, ω > 8.7
  r / t);
- the relative slendernesses λx = √(fy / σx,Rcr), λθ, λτ = √(fy / √3 / τRcr);
- the meridional imperfection factor αx = a / (1 + b (Δwk / t)^c), Δwk = √(r t) / Q, and α of
  the quality class for the other two;
- χ = 1 (λ <= λ0), 1 - β ((λ - λ0) / (λp - λ0))^η (λ < λp = √(α / (1 - β))), α / λ²;
- the design resistances χ fy / γM1 (shear: χ fy / √3 / γM1), each against its design stress
  (compression positive; tension counts as zero), and the interaction (σx / σx,Rd)^kx - ki
  (σx / σx,Rd)(σθ / σθ,Rd) + (σθ / σθ,Rd)^kθ + (τ / τRd)^kτ <= 1.

Use the membrane stresses (forces per unit width / t), not the surface stresses of shell
elements.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from saengine.codes import context as code_context


class ShellBucklingNotCovered(ValueError):
    """The code pack in force gives no shell buckling method."""


def rules() -> Any:
    try:
        t = code_context.pack_table("shellStructures")
    except Exception:  # noqa: BLE001 - no shell table at all: not covered
        t = None
    found = getattr(t, "buckling", None) if t is not None else None
    if found is None:
        raise ShellBucklingNotCovered(
            "Buckling of steel shells is not covered by the active code pack."
        )
    return found


def clause() -> str:
    try:
        t = code_context.pack_table("shellStructures")
    except Exception:  # noqa: BLE001
        return ""
    return str(getattr(t, "clauses", {}).get("shellBuckling", ""))


def _pair(top: str, bottom: str) -> str:
    a, b = sorted((top.upper(), bottom.upper()))
    return f"{a}-{b}"


def chi(lam: float, alpha: float, beta: float, eta: float, lam0: float) -> tuple[float, float]:
    """(χ, λp) of a relative slenderness."""
    lam_p = math.sqrt(alpha / (1.0 - beta))
    if lam <= lam0:
        return 1.0, lam_p
    if lam < lam_p:
        return 1.0 - beta * ((lam - lam0) / (lam_p - lam0)) ** eta, lam_p
    return alpha / lam**2, lam_p


@dataclass
class Component:
    name: str
    critical: float
    slenderness: float
    alpha: float
    lam_p: float
    chi: float
    resistance: float
    stress: float
    note: str = ""

    @property
    def ratio(self) -> float:
        return max(self.stress, 0.0) / self.resistance if self.resistance > 0 else math.inf

    def as_dict(self) -> dict[str, Any]:
        return {
            "component": self.name,
            "critical": self.critical,
            "slenderness": self.slenderness,
            "alpha": self.alpha,
            "lambdaP": self.lam_p,
            "chi": self.chi,
            "resistance": self.resistance,
            "stress": self.stress,
            "ratio": self.ratio,
            "status": "OK" if self.ratio <= 1.0 + 1e-9 else "FAIL",
            "note": self.note,
        }


@dataclass
class ShellResult:
    omega: float
    components: list[Component]
    interaction: float
    notes: list[str] = field(default_factory=list)

    @property
    def utilisation(self) -> float:
        return max([self.interaction, *(c.ratio for c in self.components)])

    @property
    def ok(self) -> bool:
        return self.utilisation <= 1.0 + 1e-9


def check(
    *,
    r: float,
    t: float,
    length: float,
    fy: float,
    e: float = 210_000.0,
    quality: str = "B",
    top: str = "BC1",
    bottom: str = "BC1",
    sigma_x: float = 0.0,
    sigma_theta: float = 0.0,
    tau: float = 0.0,
) -> ShellResult:
    """r, t, length [mm], fy and E [MPa], design membrane stresses [MPa] (compression +)."""
    if r <= 0 or t <= 0 or length <= 0:
        raise ValueError("the radius, thickness and length must be positive")
    g = rules()
    if quality not in g.quality:
        raise ValueError(f"fabrication quality class '{quality}' is not in the code pack")
    pair = _pair(top, bottom)
    rt = r / t
    omega = length / math.sqrt(r * t)
    notes: list[str] = []

    # meridional
    if omega <= 1.7:
        cx, length_note = 1.36 - 1.83 / omega + 2.07 / omega**2, "short"
    elif omega <= 0.5 * rt:
        cx, length_note = 1.0, "medium"
    else:
        cxb = g.longMeridional.get(pair)
        if cxb is None:
            raise ValueError(f"long cylinder: no Cxb for the boundary pair {pair} in the code pack")
        cx = max(1.0 + 0.2 / cxb * (1.0 - 2.0 * omega / rt), g.longMeridionalFloor)
        length_note = "long"
    sx_cr = 0.605 * e * cx / rt
    a, b, c = g.meridionalAlpha
    dwk = math.sqrt(r * t) / g.quality[quality]
    ax = a / (1.0 + b * (dwk / t) ** c)
    lx = math.sqrt(fy / sx_cr)
    m = g.meridional
    chx, lpx = chi(lx, ax, m.beta, m.eta, m.lambda0)
    comps = [
        Component(
            "Meridional",
            sx_cr,
            lx,
            ax,
            lpx,
            chx,
            chx * fy / g.gammaM1,
            sigma_x,
            f"{length_note}, Cx {cx:.3f}",
        )
    ]

    # circumferential
    ctheta = g.hoopFactor.get(pair)
    h = g.circumferential
    if ctheta is None:
        raise ValueError(f"no Cθ for the boundary pair {pair} in the code pack")
    if ctheta > 0 and omega / ctheta < 20:
        terms = g.shortHoop.get(pair)
        if terms is None:
            raise ValueError(
                f"short cylinder: no Cθs for the boundary pair {pair} in the code pack"
            )
        cts = sum(cc * omega ** (-p) for cc, p in terms)
        st_cr = 0.92 * e * cts / omega / rt
        hoop_note = f"short, Cθs {cts:.3f}"
    elif ctheta > 0 and omega / ctheta <= 1.63 * rt:
        st_cr = 0.92 * e * ctheta / omega / rt
        hoop_note = f"medium, Cθ {ctheta:g}"
    else:
        st_cr = e / rt**2 * (0.275 + 2.03 * (ctheta / omega * rt) ** 4)
        hoop_note = f"long, Cθ {ctheta:g}"
    lt = math.sqrt(fy / st_cr)
    at = h.alpha[quality]
    cht, lpt = chi(lt, at, h.beta, h.eta, h.lambda0)
    comps.append(
        Component(
            "Circumferential", st_cr, lt, at, lpt, cht, cht * fy / g.gammaM1, sigma_theta, hoop_note
        )
    )

    # shear
    if omega < 10:
        ctau, shear_note = math.sqrt(1.0 + 42.0 / omega**3), "short"
    elif omega <= 8.7 * rt:
        ctau, shear_note = 1.0, "medium"
    else:
        ctau, shear_note = math.sqrt(omega / rt) / 3.0, "long"
    tau_cr = 0.75 * e * ctau * math.sqrt(1.0 / omega) / rt
    fv = fy / math.sqrt(3.0)
    ltau = math.sqrt(fv / tau_cr)
    s = g.shear
    atau = s.alpha[quality]
    chtau, lptau = chi(ltau, atau, s.beta, s.eta, s.lambda0)
    comps.append(
        Component(
            "Shear",
            tau_cr,
            ltau,
            atau,
            lptau,
            chtau,
            chtau * fv / g.gammaM1,
            abs(tau),
            f"{shear_note}, Cτ {ctau:.3f}",
        )
    )

    ux, ut, uv = (cmp.ratio for cmp in comps)
    k = g.interaction
    kx = k["x"][0] + k["x"][1] * chx
    kt = k["theta"][0] + k["theta"][1] * cht
    kv = k["tau"][0] + k["tau"][1] * chtau
    ki = (chx * cht) ** k["ki"][0]
    inter = ux**kx - ki * ux * ut + ut**kt + uv**kv
    if sigma_x < 0 or sigma_theta < 0:
        notes.append("Tensile membrane stresses count as zero in the buckling checks.")
    notes.append(
        "Membrane stresses (forces per unit width / t) are needed, not the surface stresses."
    )
    return ShellResult(omega, comps, inter, notes)
