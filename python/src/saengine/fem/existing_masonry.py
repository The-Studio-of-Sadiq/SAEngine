"""T22: the assessment of existing unreinforced and confined masonry buildings.

A masonry pier (a wall's length between openings, or the whole wall) is checked in plane by
the strength of each of its failure modes and out of plane by its height to thickness. The code
pack's ``existing.masonry`` table (:class:`saengine.codes.existing_tables.MasonryAssessment`)
picks the method and gives every factor; no table: not covered.

- ``strengthModes`` (expected and lower-bound strengths): rocking α P L / heff and bed-joint
  sliding vme An (deformation-controlled, expected strengths), toe crushing α PL (L / heff)
  (1 - fa / (k fm)) and diagonal tension fdt An β √(1 + fa / fdt) (force-controlled, lower-bound
  strengths and the lower-bound axial load PL = the pack's ``linear.gravityLower`` × P). α is
  0.5 for a cantilever pier and 1 for one fixed at both ends.
- ``meanOverCf`` (mean strengths over the confidence factor): flexure (D N / 2 H0) (1 - c ν)
  with ν = N / (D t fd), fd = fm / CF, and shear (sliding) fvd D' t with fvd = fvm0 / CF +
  μ N / (D' t) ≤ cap fm / CF on the compressed length D' = 3 (D / 2 - e), e = V H0 / N; H0
  the shear span (heff for a cantilever, heff / 2 fixed at both ends).
- Diagonal cracking (where the pack has it): L t (f τ0d / b) √(1 + σ0 / (f τ0d)), b = heff / L
  within the pack's bounds, τ0d = τ0 / CF over the pack's brittle factor.
- Confined masonry: the masonry's governing strength over its length less the tie columns'
  depth plus the tie columns' concrete at the pack's ``concreteShear`` √f'c.

All strengths are times the knowledge factor κ (the project's existing building settings, else
the pack's default level). The utilisation of a mode is the pier's shear over its strength;
the linear procedure's m-factors are not applied (m = 1, on the safe side). A drift, where
given, is checked against the pack's limits of the deformation-controlled modes.

Units: kN, m, MPa.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from saengine.fem import existing_building as eb


class NotCovered(ValueError):
    """The code pack in force gives no assessment of existing masonry buildings."""


def rules() -> Any | None:
    """The pack's ``existing.masonry`` table; None when it has none."""
    found = eb.table()
    return getattr(found, "masonry", None) if found is not None else None


def required() -> tuple[Any, Any]:
    """``(existing table, masonry rules)``, or :class:`NotCovered`."""
    found = eb.table()
    rule = getattr(found, "masonry", None) if found is not None else None
    if rule is None:
        raise NotCovered(
            "the code pack in force does not cover the assessment of existing masonry buildings"
        )
    return found, rule


@dataclass(frozen=True)
class TieColumns:
    """The RC tie columns of a confined pier: their count in the pier's length, size [m] and
    the concrete's f'c [MPa]."""

    count: int
    width: float
    depth: float
    fc: float


@dataclass(frozen=True)
class Pier:
    """A masonry pier: length L, effective height heff and thickness t [m], the axial load P on
    it (expected gravity, compression positive) [kN], ``fixed``: fixed against rotation at both
    ends (else a cantilever), and its tie columns when it is confined."""

    length: float
    height: float
    thickness: float
    axial: float
    fixed: bool = False
    ties: TieColumns | None = None

    @property
    def area(self) -> float:
        return self.length * self.thickness

    @property
    def shear_span(self) -> float:
        return self.height / 2 if self.fixed else self.height


@dataclass(frozen=True)
class Masonry:
    """The tested masonry [MPa]: ``fm`` the compressive strength, ``shear`` the bed-joint shear
    strength (an in-place shear test's vt; fvm0 without vertical load), ``tension`` the diagonal
    tension strength (fdt; τ0 for diagonal cracking). Expected (mean) values."""

    fm: float
    shear: float
    tension: float = 0.0


@dataclass
class Mode:
    id: str
    label: str
    strength: float
    controlled: str  # "deformation" | "force"
    formula: str
    utilisation: float = 0.0


@dataclass
class Assessment:
    modes: list[Mode]
    governing: Mode
    demand: float
    utilisation: float
    ok: bool
    kappa: float
    cf: float
    knowledge: str
    drift: list[dict[str, Any]] = field(default_factory=list)
    out_of_plane: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _alpha(pier: Pier) -> float:
    return 1.0 if pier.fixed else 0.5


def _strength_modes(pier: Pier, m: Masonry, s: Any, gravity_lower: float) -> list[Mode]:
    a, L, h, An = _alpha(pier), pier.length, pier.height, pier.area * 1e6  # mm²
    P = pier.axial
    PL = gravity_lower * P
    fa = P * 1e3 / An
    fa_l = PL * 1e3 / An
    lb = float(s.lowerBound)
    fm_l, fdt_l = m.fm * lb, m.tension * lb
    out = [
        Mode(
            "rocking",
            "Rocking",
            s.rocking * a * P * L / h,
            "deformation",
            f"{s.rocking:g} α P L / heff, α {a:g}",
        )
    ]
    vme = s.slidingShare * (s.slidingTest * m.shear + fa) / s.slidingDivisor
    out.append(
        Mode(
            "sliding",
            "Bed-joint sliding",
            vme * An / 1e3,
            "deformation",
            f"vme An, vme = {s.slidingShare:g} ({s.slidingTest:g} vt + P / An) / "
            f"{s.slidingDivisor:g} = {vme:.3f} MPa",
        )
    )
    crush = max(0.0, 1.0 - fa_l / (s.toeCrushing * fm_l))
    out.append(
        Mode(
            "toeCrushing",
            "Toe crushing",
            a * PL * (L / h) * crush,
            "force",
            f"α PL (L / heff) (1 - fa / ({s.toeCrushing:g} fm)), PL {PL:.1f} kN, fm "
            f"lower-bound {fm_l:.2f} MPa",
        )
    )
    if m.tension > 0:
        lo, hi = s.diagonalBeta
        beta = min(max(L / h, lo), hi)
        vdt = fdt_l * math.sqrt(1.0 + fa_l / fdt_l)
        out.append(
            Mode(
                "diagonalTension",
                "Diagonal tension",
                vdt * An * beta / 1e3,
                "force",
                f"fdt An β √(1 + fa / fdt), β {beta:.3f}, fdt lower-bound {fdt_l:.3f} MPa",
            )
        )
    return out


def _mean_over_cf(pier: Pier, m: Masonry, s: Any, cf: float, demand: float) -> list[Mode]:
    D, t, H0, N = pier.length, pier.thickness, pier.shear_span, pier.axial
    fd = m.fm / cf
    nu = N * 1e3 / (D * t * 1e6 * fd)
    flexure = D * N / (2 * H0) * max(0.0, 1.0 - s.flexureFactor * nu)
    out = [
        Mode(
            "flexure",
            "Flexure (rocking)",
            flexure,
            "deformation",
            f"(D N / 2 H0) (1 - {s.flexureFactor:g} ν), ν {nu:.3f}, H0 {H0:.2f} m",
        )
    ]
    e = demand * H0 / N if N > 0 else math.inf
    d_c = min(D, max(0.0, 3.0 * (D / 2 - e)))
    if d_c <= 0:
        shear, fvd, text = 0.0, 0.0, "no compressed length (e ≥ D / 2)"
    else:
        fvd = min(m.shear / cf + s.frictionShare * N * 1e3 / (d_c * t * 1e6), s.shearCap * fd)
        shear = fvd * d_c * t * 1e3
        text = f"fvd D' t, D' {d_c:.3f} m, fvd {fvd:.3f} MPa"
    out.append(Mode("shear", "Shear (sliding)", shear, "deformation", text))
    return out


def _diagonal_cracking(pier: Pier, m: Masonry, dc: Any, cf: float, brittle: float) -> Mode:
    lo, hi = dc.shape
    b = min(max(pier.height / pier.length, lo), hi)
    tau = m.tension / cf / brittle
    sigma = pier.axial * 1e3 / (pier.area * 1e6)
    v = pier.area * 1e3 * (dc.factor * tau / b) * math.sqrt(1.0 + sigma / (dc.factor * tau))
    return Mode(
        "diagonalCracking",
        "Diagonal cracking",
        v,
        "force",
        f"L t ({dc.factor:g} τ0d / b) √(1 + σ0 / ({dc.factor:g} τ0d)), b {b:.2f}, τ0d {tau:.3f} MPa",
    )


def modes(
    pier: Pier, masonry: Masonry, demand: float = 0.0, cf: float = 1.0
) -> tuple[list[Mode], list[str]]:
    """The pier's in-plane strengths by mode (before κ) and notes, by the pack's method."""
    found, rule = required()
    notes: list[str] = []
    core = pier
    if pier.ties is not None:
        if rule.confined is None:
            raise NotCovered("the code pack in force does not cover confined masonry")
        masonry_length = pier.length - pier.ties.count * pier.ties.depth
        if masonry_length <= 0:
            raise ValueError("the tie columns take the whole pier's length")
        core = Pier(masonry_length, pier.height, pier.thickness, pier.axial, pier.fixed)
    s = rule.strengths
    if s.method == "strengthModes":
        out = _strength_modes(core, masonry, s, float(found.linear.gravityLower))
    else:
        out = _mean_over_cf(core, masonry, s, cf, demand)
    dc = rule.diagonalCracking
    if dc is not None and masonry.tension > 0:
        brittle = float(getattr(s, "brittleFactor", 1.0))
        out.append(_diagonal_cracking(core, masonry, dc, cf, brittle))
    if pier.ties is not None:
        ties = pier.ties
        vc = rule.confined.concreteShear * math.sqrt(ties.fc) * ties.count * ties.width
        add = vc * ties.depth * 1e3
        for mode in out:
            mode.strength += add
            mode.formula += f"; + tie columns {add:.1f} kN"
        notes.append(
            f"confined: the masonry over {core.length:.2f} m plus {ties.count} tie columns' "
            f"concrete at {rule.confined.concreteShear:g} √f'c ({add:.1f} kN), bars not counted"
        )
    return out, notes


def out_of_plane(
    height: float, thickness: float, place: str, s1: float | None = None
) -> dict[str, Any]:
    """The wall's h / t against the pack's limit; ``place``: single (one-storey building),
    first, top or other storey; ``s1``: the 1-s spectral acceleration [g] that picks the band
    (None: the strictest band)."""
    _, rule = required()
    bands = rule.outOfPlane
    if s1 is None:
        band = min(bands, key=lambda b: getattr(b, place))
    else:
        band = next(
            (b for b in bands if b.upTo is None or s1 <= b.upTo + 1e-12),
            bands[-1],
        )
    limit = float(getattr(band, place))
    ratio = height / thickness
    return {"ratio": ratio, "limit": limit, "utilisation": ratio / limit, "ok": ratio <= limit}


def drift_limits(pier: Pier, level: str) -> list[dict[str, Any]]:
    """The pack's drift limits of the deformation-controlled modes at ``level`` (rad)."""
    _, rule = required()
    rows = []
    for mode, d in rule.drift.items():
        if level not in d.limits:
            continue
        scale = {
            "none": 1.0,
            "height": pier.height / pier.length,
            "shearSpan": pier.shear_span / pier.length,
        }[d.aspect]
        if level in d.unscaled:
            scale = 1.0
        rows.append({"mode": mode, "limit": float(d.limits[level]) * scale})
    return rows


def assess(
    pier: Pier,
    masonry: Masonry,
    demand: float,
    *,
    existing: Any = None,
    level: str | None = None,
    drift: float | None = None,
    place: str = "other",
    s1: float | None = None,
) -> Assessment:
    """The pier's assessment under the in-plane shear ``demand`` [kN]: every mode × κ, the
    governing one, drift (when given) and out of plane. ``existing``: the project's existing
    building settings (knowledge level, κ, CF)."""
    found, rule = required()
    know = eb.knowledge(existing, found)
    cf = know.cf if rule.strengths.method == "meanOverCf" else 1.0
    found_modes, notes = modes(pier, masonry, demand, cf)
    for mode in found_modes:
        mode.strength *= know.kappa
        mode.utilisation = demand / mode.strength if mode.strength > 0 else math.inf
    governing = max(found_modes, key=lambda m: m.utilisation)
    levels = [lv.id for lv in found.linear.levels]
    level = level if level in levels else found.linear.hazards[0].level
    drifts = []
    if drift is not None:
        for row in drift_limits(pier, level):
            drifts.append(
                {
                    **row,
                    "drift": drift,
                    "utilisation": drift / row["limit"],
                    "ok": drift <= row["limit"],
                }
            )
        if not drifts:
            notes.append(f"the code pack gives no drift limit at {level}")
    oop = out_of_plane(pier.height, pier.thickness, place, s1)
    if rule.strengths.method == "strengthModes":
        notes.append(
            "linear procedure: the deformation-controlled modes are checked with m = 1 (the "
            "pack's m-factors are not applied, on the safe side)"
        )
    if know.note:
        notes.append(know.note)
    if rule.note:
        notes.append(rule.note)
    ok = governing.utilisation <= 1.0 and oop["ok"] and all(d["ok"] for d in drifts)
    return Assessment(
        modes=found_modes,
        governing=governing,
        demand=demand,
        utilisation=governing.utilisation,
        ok=ok,
        kappa=know.kappa,
        cf=know.cf,
        knowledge=know.label,
        drift=drifts,
        out_of_plane=oop,
        notes=notes,
    )
