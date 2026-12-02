"""Web-tapered and haunched steel I-members (:class:`saengine.library.objects.TaperedMember`),
by the pack's ``steel.tapered`` group.

The member is a chain of prismatic pieces (:func:`saengine.library.tapered.pieces`, the depth at
the middle of each piece), as the analysis takes it. The design:

- the elastic flexural buckling load Pcr of the whole stepped member about each axis, pinned at
  its ends (:func:`stepped_buckling_load`, a finite element eigenvalue analysis of the pieces);
  its equivalent inertia Ieq = Pcr L² / (π² E);
- the elastic buckling load ratio method (``elasticBucklingRatio``): every piece is checked as a
  prismatic member of its own section, with the forces of its stretch of the member and the
  effective length factors K √(I / Ieq), so that K L of the piece gives Fe = Pcr / A of that
  piece (the stepped member's elastic buckling stress there); the section classification (local
  buckling), the strengths, the interactions and lateral-torsional buckling (each piece's own
  section over the unbraced length, with its Cb) are the pack's prismatic member checks;
- the taper limits: γ = (d1 - d0) / d0 of each tapered stretch at most ``taperRatioMax`` and
  ``taperRatioPerSlenderness`` × L / d0;
- every check reports its worst piece; the plate schedule lists the pieces (web and flanges).

Without the pack's group the pieces are checked with the prismatic effective lengths (flagged).
With the direct analysis method (K = 1 in every check) the effective length factors are those of
the method: each piece is checked over the unbraced length with its own section.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from saengine.codes import context as code_context
from saengine.design.steel.lengths import MemberLengths
from saengine.design.steel.members import Stations, Steel, check_member
from saengine.design.steel.properties import ShapeProperties, shape_properties
from saengine.library import tapered as geometry

#: Finite elements per prismatic piece of the eigenvalue analysis.
ELEMENTS_PER_PIECE = 4


def table() -> Any:
    """The pack's ``steel.tapered`` group (None: the pack has none)."""
    try:
        return getattr(code_context.table("steel"), "tapered", None)
    except Exception:  # noqa: BLE001 - no pack at all
        return None


def _clause(key: str) -> str:
    data = table()
    return str(data.clauses.get(key, "")) if data is not None else ""


def stepped_buckling_load(e: float, lengths: Sequence[float], inertias: Sequence[float]) -> float:
    """Pcr [N] of a pin-ended column of prismatic pieces ``lengths`` [mm] with ``inertias``
    [mm⁴], E ``e`` [MPa]: the least eigenvalue of K φ = P Kg φ (cubic beam elements,
    :data:`ELEMENTS_PER_PIECE` per piece, the geometric stiffness of a uniform axial force)."""
    elements: list[tuple[float, float]] = []
    for length, inertia in zip(lengths, inertias, strict=True):
        elements += [(length / ELEMENTS_PER_PIECE, inertia)] * ELEMENTS_PER_PIECE
    n = 2 * (len(elements) + 1)
    k = np.zeros((n, n))
    g = np.zeros((n, n))
    for i, (h, inertia) in enumerate(elements):
        ke = (e * inertia / h**3) * np.array(
            [
                [12, 6 * h, -12, 6 * h],
                [6 * h, 4 * h * h, -6 * h, 2 * h * h],
                [-12, -6 * h, 12, -6 * h],
                [6 * h, 2 * h * h, -6 * h, 4 * h * h],
            ]
        )
        ge = (1 / (30 * h)) * np.array(
            [
                [36, 3 * h, -36, 3 * h],
                [3 * h, 4 * h * h, -3 * h, -h * h],
                [-36, -3 * h, 36, -3 * h],
                [3 * h, -h * h, -3 * h, 4 * h * h],
            ]
        )
        dofs = slice(2 * i, 2 * i + 4)
        k[dofs, dofs] += ke
        g[dofs, dofs] += ge
    keep = [d for d in range(n) if d not in (0, n - 2)]  # no deflection at the pinned ends
    k, g = k[np.ix_(keep, keep)], g[np.ix_(keep, keep)]
    chol = np.linalg.cholesky(g)
    inv = np.linalg.inv(chol)
    return float(np.linalg.eigvalsh(inv @ k @ inv.T)[0])


@dataclasses.dataclass(frozen=True)
class Piece:
    start: float  # mm along the member
    end: float
    depth: float
    shape: ShapeProperties


def member_pieces(
    profile: Any, taper: Any, length: float, erw: bool = True, run: Any = None
) -> list[Piece]:
    """The member's prismatic pieces with their steel shapes; ``length`` [mm]; ``run``: a
    stretch of a longer member (offset, whole length [mm], reversed)."""
    return [
        Piece(a, b, d, shape_properties(geometry.profile_at(profile, d), erw))
        for a, b, d in geometry.local_pieces(taper, float(profile.overallDepth), length, run)
    ]


def _within(st: Stations, a: float, b: float) -> Stations | None:
    """The stations of ``st`` between ``a`` and ``b`` [m] (ends included)."""
    mask = (st.s >= a - 1e-6) & (st.s <= b + 1e-6)
    if not mask.any():
        return None
    return Stations(
        st.combination,
        st.s[mask],
        st.P[mask],
        st.Mx[mask],
        st.My[mask],
        st.Vy[mask],
        st.Vx[mask],
        [w for w, m in zip(st.where, mask, strict=True) if m],
        st.T[mask] if st.T is not None else None,
    )


def _limit_rows(taper: Any, profile_depth: float, length: float) -> list[dict[str, Any]]:
    """The taper limits of each tapered stretch (the start haunch, the end haunch or the
    whole member)."""
    data = table()
    if data is None:
        return []
    stretches: list[tuple[str, float, float, float]] = []
    hs, he = float(taper.haunchStart), float(taper.haunchEnd)
    if hs <= 0 and he <= 0:
        stretches.append(("member", float(taper.startDepth), float(taper.endDepth), length))
    else:
        scale = min(1.0, length / (hs + he))
        if hs > 0:
            stretches.append(("start haunch", float(taper.startDepth), profile_depth, hs * scale))
        if he > 0:
            stretches.append(("end haunch", float(taper.endDepth), profile_depth, he * scale))
    rows = []
    where = _clause("limits")
    for name, da, db, lt in stretches:
        d0, d1 = min(da, db), max(da, db)
        gamma = (d1 - d0) / d0
        limit = min(float(data.taperRatioMax), float(data.taperRatioPerSlenderness) * lt / d0)
        rows.append(
            {
                "name": f"Taper ratio of the {name}" + (f" ({where})" if where else ""),
                "demand": round(gamma, 3),
                "capacity": round(limit, 3),
                "unit": "",
                "utilisation": gamma / limit if limit > 0 else 99.0,
                "combination": None,
                "ok": gamma <= limit + 1e-9,
                "note": f"γ = (d1 - d0) / d0 = ({d1:.0f} - {d0:.0f}) / {d0:.0f}, at most "
                f"{float(data.taperRatioMax):g} and {float(data.taperRatioPerSlenderness):g} "
                f"L / d0 (L = {lt:.0f} mm)",
                "flag": False,
                "clause": where,
            }
        )
    return rows


def _free(seg: Any) -> bool:
    return bool(seg.free_start or seg.free_end)


def check_tapered_member(
    profile: Any,
    taper: Any,
    steel: Steel,
    stations: Sequence[Stations],
    lengths: MemberLengths,
    kind: str = "member",
    options: Any = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The checks of a tapered member (each check at its worst piece) and its taper summary
    ``{pieces: [{from, to, depth, web, flanges, area}], pcr: {x, y} kN, method}``;
    ``options.run``: the member is a stretch of a longer one (its pieces and taper limits are
    that member's; the buckling load is this stretch's, between its ends)."""
    erw = bool(getattr(options, "erw", True))
    run = getattr(options, "run", None)
    length = float(lengths.length) * 1e3
    pieces = member_pieces(profile, taper, length, erw, run)
    data = table()
    e = steel.e
    spans = [p.end - p.start for p in pieces]
    pcr = {
        "x": stepped_buckling_load(e, spans, [p.shape.ix for p in pieces]),
        "y": stepped_buckling_load(e, spans, [p.shape.iy for p in pieces]),
    }
    i_eq = {axis: pcr[axis] * length**2 / (math.pi**2 * e) for axis in pcr}
    base_k = {}
    for axis, seg in (("x", lengths.x), ("y", lengths.y)):
        k0 = lengths.k.get(axis, 1.0)
        base_k[axis] = max(k0, 2.0) if _free(seg) else k0  # a free end: K at least 2
    worst: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for n, piece in enumerate(pieces, start=1):
        part = [w for st in stations if (w := _within(st, piece.start / 1e3, piece.end / 1e3))]
        if not part:
            continue
        k = dict(lengths.k)
        if data is not None:
            k["x"] = base_k["x"] * math.sqrt(piece.shape.ix / i_eq["x"])
            k["y"] = base_k["y"] * math.sqrt(piece.shape.iy / i_eq["y"])
        piece_lengths = dataclasses.replace(lengths, k=k)
        where = (
            f"piece {n} of {len(pieces)}: depth {piece.depth:.0f} mm, "
            f"{piece.start:.0f}-{piece.end:.0f} mm"
        )
        for row in check_member(piece.shape, steel, part, piece_lengths, kind, options):
            name = row["name"]
            if name not in worst:
                order.append(name)
            elif row["utilisation"] <= worst[name]["utilisation"]:
                continue
            note = row.get("note") or ""
            worst[name] = {**row, "note": f"{where}; {note}" if note else where}
    rows = [worst[name] for name in order]
    method = _clause("method")
    pcr_note = (
        f"stepped member Pcr,x = {pcr['x'] / 1e3:.0f} kN, Pcr,y = {pcr['y'] / 1e3:.0f} kN (pinned)"
    )
    for row in rows:
        if row["name"].startswith("Compression"):
            row["note"] = f"{row['note']}; {pcr_note}"
    if data is None:
        rows.append(
            {
                "name": "Tapered member method",
                "demand": 0.0,
                "capacity": 1.0,
                "unit": "",
                "utilisation": 0.0,
                "combination": None,
                "ok": True,
                "note": "the code pack gives no tapered member method: each piece checked with "
                "the prismatic effective lengths",
                "flag": True,
                "clause": "",
            }
        )
    rows += _limit_rows(taper, float(profile.overallDepth), float(run[1]) if run else length)
    schedule = []
    for piece in pieces:
        d = piece.shape.dims
        web = d.get("d", piece.depth) - 2 * d.get("tf", 0.0)
        schedule.append(
            {
                "from": round(piece.start, 1),
                "to": round(piece.end, 1),
                "depth": round(piece.depth, 1),
                "web": f"{web:.0f} × {d.get('tw', 0.0):g}",
                "flanges": f"2 × {d.get('bf', 0.0):g} × {d.get('tf', 0.0):g}",
                "area": round(piece.shape.area, 1),
            }
        )
    summary = {
        "method": method or "stepped pieces",
        "pieces": schedule,
        "pcr": {axis: round(value / 1e3, 1) for axis, value in pcr.items()},
    }
    return rows, summary
