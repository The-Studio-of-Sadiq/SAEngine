"""Staged construction and fatigue of girder bridges (batch Y), beside :mod:`saengine.special.
bridges`.

Staged construction (the bridge's ``stages``, prestressed girders). The precast girder (the web
below the deck slab, a rectangle) carries the prestress, its own weight and the wet deck slab;
the barriers, the surfacing and the traffic act on the composite tee, the deck transformed by
n = Ec,deck / Ec,girder. At the station of the largest service moment the girder's bottom and
top and the deck's top are checked against the pack's stress limits (``bridgeDesign.prestress``,
else the building prestress limits):

- transfer: Pi with the girder's weight;
- deck casting: Pi (compression) and Pe (tension) with the girder and the wet slab;
- service: Pe with the permanent loads (and the traffic for the total compression; × the pack's
  tension factor for the tension).

A continuous bridge made continuous at the girder age ``continuityAge`` carries the girder and
slab weight on simple spans at first; creep moves it towards the continuous moments,
M = Ms + (Mc - Ms)(1 - e^-φ) with φ the creep coefficient of the pack's concrete time model for
loading at that age. Without a creep model both bounds (simple and continuous) are checked.

Fatigue (the pack's ``bridgeDesign.fatigue``): the fatigue vehicle (its axles × the pack's
vehicle factor, its dynamic allowance) moved along each girder line, the girder's share of one
lane by the rigid cross-section (the largest share of any lane position), gives the moment range
at every station; the bottom bars' stress range by the cracked section (reinforced girders) or
the uncracked composite section (prestressed girders), n = Es / Ec:

- ``thresholdRange``: γ (1 + IM) Δf against a - b fmin of the bars, fmin with the permanent
  loads and the least fatigue moment;
- ``damageEquivalent``: γF λs Δσ against ΔσRsk / γs,fat, λs the engineer's (``fatigueLambda``).

Strands are not checked for fatigue (no strand modulus in the girder's input); neither are the
deck slab, the stirrups and the concrete in compression.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from saengine.special import moving_loads as ml


@dataclass(frozen=True)
class Rect:
    width: float
    depth: float

    @property
    def area(self) -> float:
        return self.width * self.depth

    @property
    def inertia(self) -> float:
        return self.width * self.depth**3 / 12


def _bridges() -> Any:
    from saengine.special import bridges

    return bridges


def stage_loads(bridge: Any, concrete: Any) -> dict[str, float]:
    """Per girder [kN/m]: the girder's own weight, the wet deck slab, the barriers (DC on the
    composite section) and the surfacing (DW)."""
    b = _bridges()
    gamma = b.unit_weight(concrete)
    t = bridge.deckThickness / 1000
    girder = bridge.girder
    own = girder.webWidth / 1000 * max(girder.depth / 1000 - t, 0.0) * gamma
    deck = max(bridge.carriageway, bridge.girders * bridge.girderSpacing)
    slab = deck * t * gamma / bridge.girders
    barriers = 2 * bridge.barrier / bridge.girders
    dw = bridge.wearingSurface * bridge.carriageway / bridge.girders
    return {"own": own, "slab": slab, "barriers": barriers, "dw": dw}


def simple_moments(x: np.ndarray, spans: list[float], w: float) -> np.ndarray:
    """Moments [kN·m] of ``w`` [kN/m] on each span simply supported, at stations ``x``."""
    out = np.zeros(len(x))
    start = 0.0
    for span in spans:
        local = x - start
        inside = (local >= -1e-9) & (local <= span + 1e-9)
        out[inside] = w * local[inside] * (span - local[inside]) / 2
        start += span
    return out


def creep_factor(bridge: Any, materials: Any, notes: list[str]) -> float | None:
    """1 - e^-φ for the girder loaded at the continuity age; None without a creep model."""
    from saengine.fem import concrete_time

    s = bridge.stages
    g = bridge.girder
    hg = g.depth - bridge.deckThickness
    h0 = concrete_time.effective_thickness(g.webWidth * hg, 2 * (g.webWidth + hg))
    try:
        days = max(s.finalAge - s.continuityAge, 1.0)
        fc = float(_bridges()._material(materials, g.concrete, "concrete").concrete.fc)
        phi = concrete_time.creep_phi(h0, s.humidity, s.continuityAge, days, fc)
    except concrete_time.NotCovered as error:
        notes.append(
            f"staged construction: creep {error}: the girder and slab weight is checked both on "
            "simple spans and as continuous"
        )
        return None
    share = 1.0 - math.exp(-phi)
    notes.append(
        f"staged construction: continuity at {s.continuityAge:g} days, φ = {phi:.2f} "
        f"(h0 {h0:.0f} mm, RH {s.humidity:g} %): 1 - e^-φ = {share:.3f} of the continuous "
        "moments of the girder and slab weight are reached"
    )
    return share


def _modular(materials: Any, bridge: Any) -> tuple[float, float, float]:
    """(Ec girder, Ec deck, n = Ec,deck / Ec,girder)."""
    from saengine.design.rc_detailing import material_modulus

    b = _bridges()
    girder = b._material(materials, bridge.girder.concrete, "concrete")
    deck_id = (bridge.stages.deckConcrete if bridge.stages else None) or bridge.girder.concrete
    deck = b._material(materials, deck_id, "deck concrete")
    eg = material_modulus(girder)[0]
    ed = material_modulus(deck)[0]
    if eg <= 0 or ed <= 0:
        raise ValueError("the concrete's elastic modulus is not known")
    return eg, ed, ed / eg


def staged_checks(
    bridge: Any, materials: Any, found: list[Any], t: Any, notes: list[str]
) -> list[Any]:
    """The rows of the staged stress checks of a prestressed girder (see the module)."""
    b = _bridges()
    Row = b.Row
    g = bridge.girder
    p = g.prestress
    if p is None or bridge.stages is None:
        return []
    lim = b._stress_limits(t, notes)
    if lim is None:
        return []
    concrete = b._material(materials, g.concrete, "concrete")
    fc = float(concrete.concrete.fc)
    fci = float(p.transferStrength or 0.7 * fc)
    loads = stage_loads(bridge, concrete)
    _, _, n = _modular(materials, bridge)
    slab_t = float(bridge.deckThickness)
    hg = float(g.depth) - slab_t
    girder = Rect(float(g.webWidth), hg)
    ag, ig = girder.area, girder.inertia
    yb_g = hg / 2
    e_nc = (p.depth - slab_t) - hg / 2
    tee = b._tee(bridge)
    comp = b.TeeSection(tee.depth, tee.web, tee.flange * n, tee.slab)
    ic, yt_c = comp.inertia, comp.top
    yb_c = comp.depth - yt_c
    jack = p.jacking * p.fpu * p.area
    pi = jack * (1 - p.initialLoss)
    pe = jack * (1 - p.totalLoss)
    sv = t.service
    live_t = t.tensionLive or sv.ll

    def tension_cap(coefficient: float, strength: float) -> float:
        return coefficient if lim["absolute"] else coefficient * math.sqrt(strength)

    def girder_stress(force: float, m1: float, m2: float) -> tuple[float, float]:
        """(top, bottom) of the precast girder [MPa], compression +; m1 on the girder alone,
        m2 on the composite section [N·mm]."""
        top = force / ag - force * e_nc / (ig / yb_g) + m1 / (ig / yb_g)
        top += m2 * (yt_c - slab_t) / ic
        bottom = force / ag + force * e_nc / (ig / yb_g) - m1 / (ig / yb_g) - m2 * yb_c / ic
        return top, bottom

    # cases of the girder and slab moments: continuity made later redistributes them
    cases: list[tuple[str, dict[int, np.ndarray]]] = []
    later = bridge.continuity == "continuous" and bridge.stages.continuityAge is not None
    w1 = loads["own"] + loads["slab"]
    dc_total = loads["own"] + loads["slab"] + loads["barriers"]
    simple = {}
    cont = {}
    for i, eff in enumerate(found):
        spans = (
            [float(s) for s in bridge.spans]
            if bridge.continuity == "continuous"
            else [float(bridge.spans[eff.segment])]
        )
        cont[i] = eff.dc["moment"] * (w1 / dc_total)
        simple[i] = simple_moments(eff.x, spans, w1)
    if later:
        share = creep_factor(bridge, materials, notes)
        if share is None:
            cases = [("simple spans", simple), ("continuous", cont)]
        else:
            cases = [
                ("after creep", {i: simple[i] + (cont[i] - simple[i]) * share for i in simple})
            ]
    else:
        cases = [("", cont)]

    rows: list[Any] = []
    for label, m1_of in cases:
        best = None
        for i, eff in enumerate(found):
            m1 = m1_of[i]
            m2 = (
                eff.dc["moment"] * (loads["barriers"] / dc_total) * sv.dc + sv.dw * eff.dw["moment"]
            )
            total = sv.dc * m1 + m2 + sv.ll * eff.moment[0]
            k = int(np.argmax(total))
            if best is None or total[k] > best[0]:
                best = (float(total[k]), i, k, eff)
        assert best is not None
        _, i, k, eff = best
        # at transfer the precast girder spans alone (simply supported)
        spans_k = (
            [float(s) for s in bridge.spans]
            if bridge.continuity == "continuous"
            else [float(bridge.spans[eff.segment])]
        )
        own = float(simple_moments(eff.x, spans_k, loads["own"])[k])
        m1 = float(m1_of[i][k]) * sv.dc * 1e6
        own_n = own * 1e6
        m2 = (
            float(
                eff.dc["moment"][k] * loads["barriers"] / dc_total * sv.dc
                + sv.dw * eff.dw["moment"][k]
            )
            * 1e6
        )
        ml_ = float(sv.ll * eff.moment[0][k]) * 1e6
        mt = float(live_t * eff.moment[0][k]) * 1e6
        where = f"girder {eff.girder + 1} at x = {eff.x[k]:.1f} m" + (f", {label}" if label else "")
        top, bottom = girder_stress(pi, own_n, 0.0)
        rows.append(
            Row(
                f"Transfer, compression ({where})",
                max(top, bottom),
                lim["transferCompression"] * fci,
                "MPa",
                "Pi with the precast girder's weight, girder section",
            )
        )
        cap = tension_cap(lim["transferTension"], fci)
        rows.append(
            Row(
                f"Transfer, tension ({where})",
                max(-min(top, bottom), 0.0),
                cap,
                "MPa",
                "Pi with the precast girder's weight, girder section",
                ok=-min(top, bottom) <= cap + 1e-9,
            )
        )
        top, bottom = girder_stress(pi, m1, 0.0)
        rows.append(
            Row(
                f"Deck casting, compression ({where})",
                max(top, bottom),
                lim["permanentCompression"] * fc,
                "MPa",
                "Pi with the girder and the wet deck slab on the girder section",
            )
        )
        top, bottom = girder_stress(pe, m1, m2)
        rows.append(
            Row(
                f"Service, permanent loads, compression ({where})",
                max(top, bottom),
                lim["permanentCompression"] * fc,
                "MPa",
                "Pe; girder and slab on the girder, barriers and surfacing on the composite",
            )
        )
        top, bottom = girder_stress(pe, m1, m2 + ml_)
        deck_top = n * (m2 + ml_) * yt_c / ic
        rows.append(
            Row(
                f"Service, all loads, compression ({where})",
                max(top, bottom),
                lim["totalCompression"] * fc,
                "MPa",
                "Pe with the permanent loads and LL + IM; girder fibres",
            )
        )
        rows.append(
            Row(
                f"Service, all loads, deck top ({where})",
                deck_top,
                lim["totalCompression"] * fc,
                "MPa",
                f"composite actions only, n = {n:.2f}",
            )
        )
        _, bottom = girder_stress(pe, m1, m2 + mt)
        cap = tension_cap(lim["serviceTension"], fc)
        rows.append(
            Row(
                f"Service, tension ({where})",
                max(-bottom, 0.0),
                cap,
                "MPa",
                f"Pe with the permanent loads and {live_t:g} (LL + IM), girder bottom",
                ok=-bottom <= cap + 1e-9,
            )
        )
    if later:
        support_note = []
        for i, eff in enumerate(found):
            for s in eff.supports[1:-1]:
                support_note.append(float(cont[i][s] - simple[i][s]))
        if support_note:
            notes.append(
                "staged construction: the girder and slab weight's continuous support moment "
                f"(fully redistributed) is {min(support_note):.0f} kN·m per girder; the deck's "
                "reinforcement over the supports takes it"
            )
    notes.append(
        f"staged construction: girder section {girder.width:.0f} × {girder.depth:.0f} mm, "
        f"composite with n = {n:.2f}; Pi = {pi / 1e3:.0f} kN, Pe = {pe / 1e3:.0f} kN"
    )
    return rows


# ───────────────────────────────────── fatigue ─────────────────────────────────────


def fatigue_utilisation(range_: float, factor: float, resistance: float) -> float:
    """γ × Δσ / the resistance (both MPa)."""
    return factor * range_ / resistance if resistance > 0 else math.inf


def _share(bridge: Any, girder: int) -> float:
    """The girder's largest share of one lane anywhere across the carriageway."""
    if bridge.girders <= 1:
        return 1.0
    b = _bridges()
    girders = b.girder_positions(bridge)
    table = ml.basis("movingLoads").table
    best = 0.0
    for lanes in ml.lane_centres(bridge.carriageway, 0.0, table):
        for c in lanes:
            best = max(best, ml.courbon_share(c, girders)[girder])
    return best


def fatigue_rows(
    bridge: Any, materials: Any, found: list[Any], t: Any, notes: list[str]
) -> list[Any]:
    """The bottom bars' fatigue check (see the module)."""
    b = _bridges()
    Row = b.Row
    f = getattr(t, "fatigue", None)
    if f is None:
        notes.append("fatigue: not covered by the code pack")
        return []
    g = bridge.girder
    if g.bottomBars <= 0:
        notes.append("fatigue: the girder has no bottom bars to check")
        return []
    steel = b._material(materials, g.rebar, "rebar")
    es = getattr(getattr(steel, "mechanical", None), "E", None)
    if not es:
        notes.append("fatigue: the rebar material gives no elastic modulus E; not checked")
        return []
    ec, _, _ = _modular(materials, bridge)
    n = float(es) / ec
    tee = b._tee(bridge)
    d = tee.depth - g.cover - g.stirrupDiameter - g.bottomDiameter / 2
    area = g.bottomBars * math.pi * g.bottomDiameter**2 / 4
    if g.prestress is None:
        bw = tee.flange
        x = (-n * area + math.sqrt((n * area) ** 2 + 2 * bw * n * area * d)) / bw
        inertia = bw * x**3 / 3 + n * area * (d - x) ** 2
        lever, section = d - x, f"cracked section, x = {x:.0f} mm"
    else:
        inertia, lever, section = tee.inertia, d - tee.top, "uncracked composite section"
    axles = np.array([a for a, _ in f.vehicle], dtype=float) * f.vehicleFactor
    offsets = np.array([o for _, o in f.vehicle], dtype=float)
    group = ml.AxleGroup(offsets - offsets[0], axles)
    best: tuple[float, float, Any, int] | None = None
    for eff in found:
        spans = (
            [float(s) for s in bridge.spans]
            if bridge.continuity == "continuous"
            else [float(bridge.spans[eff.segment])]
        )
        infl = ml.line_influence(spans, b.LINE_STEP)
        share = _share(bridge, eff.girder) * (1 + f.dynamic)
        for s in range(len(infl.x)):
            hi, lo = ml._vehicle_extremes(infl.x, infl.moment[s], [group])
            rng = (hi - lo) * share
            if best is None or rng > best[0]:
                at = float(np.interp(infl.x[s], eff.x, np.arange(len(eff.x))))
                best = (rng, lo * share, eff, round(at))
    if best is None:
        return []
    rng, low, eff, k = best
    sigma = n * rng * 1e6 * lever / inertia
    where = f"girder {eff.girder + 1} at x = {eff.x[k]:.1f} m"
    rows: list[Any] = []
    if f.method == "thresholdRange":
        if f.barThreshold is None:
            notes.append("fatigue: the pack gives no bar threshold; not checked")
            return []
        perm = float(t.service.dc * eff.dc["moment"][k] + t.service.dw * eff.dw["moment"][k])
        fmin = max(n * (perm + f.loadFactor * low) * 1e6 * lever / inertia, 0.0)
        a, bb = f.barThreshold
        limit = a - bb * fmin
        rows.append(
            Row(
                f"Fatigue, bottom bars ({where})",
                f.loadFactor * sigma,
                limit,
                "MPa",
                f"γ {f.loadFactor:g} × Δf {sigma:.1f} MPa (IM {f.dynamic:g}); limit {a:g} - "
                f"{bb:g} fmin, fmin {fmin:.0f} MPa; {section}",
            )
        )
    else:
        if f.barRange is None:
            notes.append("fatigue: the pack gives no bar stress range; not checked")
            return []
        if bridge.fatigueLambda is None:
            notes.append(
                "fatigue: the damage equivalent factor λs is not given (Bridge > Fatigue "
                "damage equivalent factor); not checked"
            )
            return []
        demand = f.loadFactor * bridge.fatigueLambda * sigma
        rows.append(
            Row(
                f"Fatigue, bottom bars ({where})",
                demand,
                f.barRange / f.steelFactor,
                "MPa",
                f"γF {f.loadFactor:g} × λs {bridge.fatigueLambda:g} × Δσ {sigma:.1f} MPa "
                f"(axles × {f.vehicleFactor:g}); ΔσRsk {f.barRange:g} / γs,fat "
                f"{f.steelFactor:g}; {section}",
            )
        )
    notes.append(
        "fatigue: one lane of the fatigue vehicle, the girder's largest share by the rigid "
        "cross-section; strands, stirrups and the deck slab not checked"
    )
    return rows
