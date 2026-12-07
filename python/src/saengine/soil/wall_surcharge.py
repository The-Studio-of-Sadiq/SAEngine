"""Lateral pressures on retaining walls from live-load surcharges behind them.

The models and their values come from the code pack's ``wallSurcharges`` table
(:mod:`saengine.codes.wall_surcharge_tables`):

- road traffic as an equivalent height of soil: Δp = K γ heq, uniform over the wall height;
- rail traffic as the load model spread uniformly over a strip at a depth below the running
  surface, on the wall by the elastic strip-load solution (Boussinesq):
  σh = q/π (β − sin β cos 2α), β the angle the strip subtends at the point and α the angle of
  its bisector from the vertical; × 2 on an unyielding wall (the mirror image of the load);
- compaction plant by Ingold (1979): for a roller line load P [kN/m], the lateral pressure is
  the passive γ z / Ka down to the critical depth zc = Ka √(2P/(πγ)), the residual
  √(2Pγ/π) below it down to hc = √(2P/(πγ)) / Ka, and the active Ka γ z deeper.

Depths z are below the top of the retained ground (the running surface of a track).
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

POINTS = 41


@dataclass
class SurchargeProfile:
    """A lateral pressure profile over the wall height and its resultant per metre run."""

    rows: list[dict[str, float]] = field(default_factory=list)  # depthM, pressureKpa
    resultant: float = 0.0  # kN/m
    arm: float = 0.0  # above the base [m]
    peak: float = 0.0  # kPa


def _integrate(points: list[tuple[float, float]], height: float) -> SurchargeProfile:
    force = moment = 0.0
    for (z0, p0), (z1, p1) in itertools.pairwise(points):
        f = (z1 - z0) * (p0 + p1) / 2
        force += f
        moment += f * (height - (z0 + z1) / 2)
    return SurchargeProfile(
        rows=[{"depthM": z, "pressureKpa": p} for z, p in points],
        resultant=force,
        arm=moment / force if force > 0 else 0.0,
        peak=max((p for _, p in points), default=0.0),
    )


def equivalent_height(heights: list[tuple[float, float]], wall_height: float) -> float:
    """heq by the wall height: linear between the rows, the end rows beyond them."""
    if wall_height <= heights[0][0]:
        return heights[0][1]
    for (h0, e0), (h1, e1) in itertools.pairwise(heights):
        if wall_height <= h1:
            return e0 + (e1 - e0) * (wall_height - h0) / (h1 - h0)
    return heights[-1][1]


def traffic(height: float, gamma: float, k: float, heq: float) -> SurchargeProfile:
    """Road traffic as soil of height heq: Δp = k γ heq over the whole wall."""
    dp = k * gamma * heq
    return _integrate([(height * i / (POINTS - 1), dp) for i in range(POINTS)], height)


def railway_pressure(axle_load, axles, axle_spacing, line_load, width, factor) -> float:
    """The uniform pressure of the rail load model spread over its strip [kPa]: the axles over
    their length (axles × spacing) or the line load, whichever is larger, × the factor."""
    axle_zone = axles * axle_load / (axles * axle_spacing)
    return factor * max(axle_zone, line_load) / width


def strip_lateral(q: float, near: float, far: float, z: float) -> float:
    """Boussinesq horizontal stress at depth z on a vertical line from a strip load q between
    horizontal distances near and far (0 <= near < far)."""
    if z <= 0:
        return 0.0
    t1, t2 = math.atan2(near, z), math.atan2(far, z)
    beta = t2 - t1
    alpha = t1 + beta / 2
    return q / math.pi * (beta - math.sin(beta) * math.cos(2 * alpha))


def railway(
    height: float,
    q: float,
    width: float,
    depth: float,
    offset: float,
    unyielding: bool,
) -> SurchargeProfile:
    """The strip (width, at ``depth`` below the running surface, centred ``offset`` from the
    back of the wall) on the wall; the part of the strip over the wall line is left out."""
    near = max(0.0, offset - width / 2)
    far = offset + width / 2
    if far <= 0:
        return _integrate([(0.0, 0.0), (height, 0.0)], height)
    mult = 2.0 if unyielding else 1.0
    points = []
    for i in range(POINTS):
        z = height * i / (POINTS - 1)
        points.append((z, mult * strip_lateral(q, near, far, z - depth)))
    return _integrate(points, height)


@dataclass
class Compaction:
    critical_depth: float  # zc [m]
    residual: float  # σ'hm [kPa]
    lower_depth: float  # hc [m]
    profile: SurchargeProfile


def ingold(height: float, gamma: float, ka: float, line_load: float) -> Compaction:
    """Ingold (1979) envelope of the lateral pressure from compaction by a roller line load."""
    root = math.sqrt(2 * line_load / (math.pi * gamma))
    zc, hc = ka * root, root / ka
    residual = math.sqrt(2 * line_load * gamma / math.pi)
    depths = sorted({height * i / (POINTS - 1) for i in range(POINTS)} | {min(zc, height)})
    if hc < height:
        depths = sorted(set(depths) | {hc})
    points = [
        (z, gamma * z / ka if z < zc else residual if z <= hc else ka * gamma * z) for z in depths
    ]
    return Compaction(zc, residual, hc, _integrate(points, height))
