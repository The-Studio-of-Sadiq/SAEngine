"""Web-tapered and haunched steel I-members: their depth along the member and the prismatic
pieces the analysis and the design take them as (:class:`saengine.library.objects.TaperedMember`).

- :func:`depth_at`: the overall depth at a distance along the member.
- :func:`pieces`: the stepped pieces ``(start, end, depth)`` [mm], each with the depth at its
  middle: a linear taper in ``taper.pieces`` equal pieces; haunches in ``taper.pieces`` pieces
  shared between them by length (at least one each) and the prismatic part between them as one
  piece.
- :func:`local_pieces`: the pieces of a stretch of a longer member (``run``), along it.
- :func:`profile_at`: the I-profile with another overall depth (same flanges and web).
- :func:`taper_of`: the taper of an object type when it is a steel I-member.
"""

from __future__ import annotations

from typing import Any

from saengine.library.objects import IShapeProfile, TaperedMember


def taper_of(object_type: Any) -> TaperedMember | None:
    """The taper of ``object_type`` when it has one and an I-profile; else None."""
    taper = getattr(object_type, "taper", None)
    profile = getattr(object_type, "profile", None)
    if taper is None or not isinstance(profile, IShapeProfile):
        return None
    return taper


def depth_at(taper: TaperedMember, profile_depth: float, length: float, x: float) -> float:
    """The overall depth [mm] at ``x`` [mm] from the start of a member ``length`` [mm] long."""
    hs, he = _haunches(taper, length)
    if hs <= 0 and he <= 0:
        t = min(max(x / length, 0.0), 1.0) if length > 0 else 0.0
        return taper.startDepth + (taper.endDepth - taper.startDepth) * t
    if hs > 0 and x < hs:
        return taper.startDepth + (profile_depth - taper.startDepth) * max(x, 0.0) / hs
    if he > 0 and x > length - he:
        return taper.endDepth + (profile_depth - taper.endDepth) * max(length - x, 0.0) / he
    return profile_depth


def _haunches(taper: TaperedMember, length: float) -> tuple[float, float]:
    """The haunch lengths [mm], shortened in proportion when together longer than the member."""
    hs, he = float(taper.haunchStart), float(taper.haunchEnd)
    if hs + he > length > 0:
        scale = length / (hs + he)
        hs, he = hs * scale, he * scale
    return hs, he


def pieces(
    taper: TaperedMember, profile_depth: float, length: float
) -> list[tuple[float, float, float]]:
    """The prismatic pieces ``(start, end, depth)`` [mm] of a member ``length`` [mm] long."""
    n = int(taper.pieces)
    hs, he = _haunches(taper, length)
    zones: list[tuple[float, float, int]] = []
    if hs <= 0 and he <= 0:
        zones.append((0.0, length, n))
    else:
        total = hs + he
        n_s = max(1, round(n * hs / total)) if hs > 0 else 0
        n_e = max(1, n - n_s) if he > 0 else 0
        if hs > 0:
            zones.append((0.0, hs, n_s))
        if length - hs - he > 1e-6:
            zones.append((hs, length - he, 1))
        if he > 0:
            zones.append((length - he, length, n_e))
    result = []
    for a, b, count in zones:
        step = (b - a) / count
        for k in range(count):
            x0, x1 = a + k * step, a + (k + 1) * step
            result.append((x0, x1, depth_at(taper, profile_depth, length, 0.5 * (x0 + x1))))
    return result


def local_pieces(
    taper: TaperedMember,
    profile_depth: float,
    length: float,
    run: tuple[float, float, bool] | None = None,
) -> list[tuple[float, float, float]]:
    """The pieces ``(start, end, depth)`` [mm, along the member] of a member ``length`` [mm]
    long; ``run``: it is a stretch of a longer member, (offset of its start along that member,
    that member's length, reversed): the longer member's pieces within this one."""
    if run is None:
        return pieces(taper, profile_depth, length)
    offset, whole, back = run
    found = []
    for a, b, depth in pieces(taper, profile_depth, whole):
        la, lb = (offset - b, offset - a) if back else (a - offset, b - offset)
        la, lb = max(la, 0.0), min(lb, length)
        if lb - la > 1e-6:
            found.append((la, lb, depth))
    return sorted(found) or [(0.0, length, depth_at(taper, profile_depth, whole, offset))]


def profile_at(profile: IShapeProfile, depth: float) -> IShapeProfile:
    """``profile`` with the overall depth ``depth`` [mm] (same flanges and web thickness)."""
    return profile.model_copy(update={"overallDepth": float(depth)})


def piece_of(
    table: list[tuple[float, float, float]], x: float
) -> tuple[int, tuple[float, float, float]]:
    """The piece holding ``x`` [mm] (its index and itself)."""
    for k, piece in enumerate(table):
        if piece[0] - 1e-6 <= x <= piece[1] + 1e-6:
            return k, piece
    k = 0 if x < table[0][0] else len(table) - 1
    return k, table[k]
