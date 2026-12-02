"""Cutting patterns of a fabric membrane (alpha 9 L7): its found form cut into panels and each
panel flattened for the fabric roll.

**Panels.** The seams follow the net's warp lines (the grid lines along u, corner 1 to 2), so
every panel runs along the warp, as the fabric does off the roll. From one edge, a panel takes
as many strips of the grid as fit the roll: its widest row (the fill lengths across it), less
the fill compensation, plus a seam allowance on each side, within the fabric's width. A single
strip wider than the roll cannot be cut: refine the mesh.

**Flattening.** A panel's nodes are placed in the plane so that the lengths of its warp and fill
links and of both diagonals of every quad change as little as possible (least squares on the
relative change, from the panel unrolled along its middle warp line). A doubly curved surface
is not developable, so some lengths must change: the largest relative change is the panel's
distortion, checked against the pack's ``cutting.distortionLimit``; narrower panels distort
less.

**Compensation.** The flat panel is turned so that its warp runs along x and shrunk by 1 / (1 +
the warp compensation) along x and 1 / (1 + the fill compensation) along y, so that the
prestress stretches the fabric back to the form (the compensations are the fabric's strains
under the prestress, from its biaxial test).

The pack's ``membranes.cutting`` table (:class:`saengine.codes.special_member_tables.
MembraneCutting`) gives the compensations, the distortion limit and the seam allowance; the
fabric width is the user's. Units: mm.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class Panel:
    """A panel: grid columns ``first``..``last`` (v lines), its flat nodes (rows × columns × 2,
    compensated) [mm], outline (closed, compensated) [mm], the largest width and the length on
    the form, its distortion and area [m²] on the form."""

    index: int
    first: int
    last: int
    flat: np.ndarray
    outline: np.ndarray
    width: float
    length: float
    distortion: float
    area: float
    ok: bool = True
    notes: list[str] = field(default_factory=list)


def _grid(net: Any) -> np.ndarray:
    n = int(net.n)
    return np.asarray(net.xyz, dtype=float).reshape(n + 1, n + 1, 3)


def _strip_widths(g: np.ndarray) -> np.ndarray:
    """The fill length of each strip j at every row i (rows × strips)."""
    return np.linalg.norm(g[:, 1:] - g[:, :-1], axis=2)


def _edges(rows: int, cols: int) -> np.ndarray:
    """Warp and fill links and both diagonals of every quad of a rows × cols node grid."""
    ids = np.arange(rows * cols).reshape(rows, cols)
    pairs = [
        np.stack([ids[:-1, :].ravel(), ids[1:, :].ravel()], axis=1),
        np.stack([ids[:, :-1].ravel(), ids[:, 1:].ravel()], axis=1),
        np.stack([ids[:-1, :-1].ravel(), ids[1:, 1:].ravel()], axis=1),
        np.stack([ids[1:, :-1].ravel(), ids[:-1, 1:].ravel()], axis=1),
    ]
    return np.concatenate([p for p in pairs if p.size], axis=0)


def _unrolled(p: np.ndarray) -> np.ndarray:
    """A first flat layout: down the middle warp line by its lengths, across each row by its
    fill lengths."""
    rows, cols = p.shape[:2]
    mid = cols // 2
    x = np.concatenate([[0.0], np.cumsum(np.linalg.norm(p[1:, mid] - p[:-1, mid], axis=1))])
    flat = np.zeros((rows, cols, 2))
    for i in range(rows):
        seg = np.linalg.norm(p[i, 1:] - p[i, :-1], axis=1)
        y = np.concatenate([[0.0], np.cumsum(seg)])
        flat[i, :, 0] = x[i]
        flat[i, :, 1] = y - y[mid]
    return flat


def flatten(p: np.ndarray, iterations: int = 200) -> tuple[np.ndarray, float]:
    """The panel's nodes ``p`` (rows × cols × 3) in the plane (rows × cols × 2) and the largest
    relative length change of its links and diagonals."""
    from scipy.optimize import least_squares
    from scipy.sparse import lil_matrix

    rows, cols = p.shape[:2]
    pts = p.reshape(-1, 3)
    edges = _edges(rows, cols)
    target = np.linalg.norm(pts[edges[:, 1]] - pts[edges[:, 0]], axis=1)
    keep = target > 1e-9
    edges, target = edges[keep], target[keep]

    def residual(z: np.ndarray) -> np.ndarray:
        q = z.reshape(-1, 2)
        return np.linalg.norm(q[edges[:, 1]] - q[edges[:, 0]], axis=1) / target - 1.0

    sparsity = lil_matrix((len(edges), pts.shape[0] * 2), dtype=int)
    for k, (a, b) in enumerate(edges):
        sparsity[k, 2 * a : 2 * a + 2] = 1
        sparsity[k, 2 * b : 2 * b + 2] = 1
    start = _unrolled(p).reshape(-1)
    found = least_squares(
        residual, start, jac_sparsity=sparsity, method="trf", max_nfev=iterations, x_scale="jac"
    )
    flat = found.x.reshape(rows, cols, 2)
    return flat, float(np.max(np.abs(residual(found.x))))


def _aligned(flat: np.ndarray) -> np.ndarray:
    """Turned so that the warp (the panel's first to last row) runs along +x, from the origin."""
    rows = flat.shape[0]
    mid = flat.shape[1] // 2
    axis = flat[rows - 1, mid] - flat[0, mid]
    angle = np.arctan2(axis[1], axis[0])
    c, s = np.cos(-angle), np.sin(-angle)
    turned = flat @ np.array([[c, s], [-s, c]])
    return turned - turned.reshape(-1, 2).min(axis=0)


def _outline(flat: np.ndarray) -> np.ndarray:
    rows, cols = flat.shape[:2]
    ring = [flat[0, j] for j in range(cols)]
    ring += [flat[i, cols - 1] for i in range(1, rows)]
    ring += [flat[rows - 1, j] for j in range(cols - 2, -1, -1)]
    ring += [flat[i, 0] for i in range(rows - 2, 0, -1)]
    return np.array(ring)


def _area(g: np.ndarray) -> float:
    a = np.cross(g[1:, 1:] - g[:-1, :-1], g[:-1, 1:] - g[1:, :-1]) / 2
    return float(np.linalg.norm(a, axis=2).sum()) / 1e6


def panels(
    net: Any,
    fabric_width: float,
    rule: Any,
    *,
    warp: float | None = None,
    fill: float | None = None,
) -> tuple[list[Panel], list[str]]:
    """The found form ``net`` (:class:`saengine.fem.form_finding.Net`) cut into panels for a
    roll of ``fabric_width`` [mm] by the pack's cutting ``rule``; ``warp``, ``fill``: the
    fabric's compensations (shares) when known, else the pack's."""
    ew = float(rule.compensationWarp if warp is None else warp)
    ef = float(rule.compensationFill if fill is None else fill)
    seam = float(rule.seamWidth)
    usable = fabric_width - 2 * seam
    if usable <= 0:
        raise ValueError("the fabric is narrower than its two seam allowances")
    g = _grid(net)
    widths = _strip_widths(g) / (1.0 + ef)
    strips = widths.shape[1]
    out: list[Panel] = []
    notes: list[str] = []
    j = 0
    while j < strips:
        k = j
        while k + 1 < strips and widths[:, j : k + 2].sum(axis=1).max() <= usable:
            k += 1
        p = g[:, j : k + 2]
        flat, distortion = flatten(p)
        flat = _aligned(flat)
        flat[..., 0] /= 1.0 + ew
        flat[..., 1] /= 1.0 + ef
        width = float(np.ptp(flat[..., 1]))
        panel = Panel(
            index=len(out) + 1,
            first=j,
            last=k + 1,
            flat=flat,
            outline=_outline(flat),
            width=width,
            length=float(np.linalg.norm(p[1:] - p[:-1], axis=2).sum(axis=0).max()),
            distortion=distortion,
            area=_area(p),
        )
        if widths[:, j : k + 1].sum(axis=1).max() > usable:
            panel.ok = False
            panel.notes.append("one strip of the mesh is wider than the fabric: refine the mesh")
        if distortion > float(rule.distortionLimit):
            panel.ok = False
            panel.notes.append(
                f"flattening changes a length by {100 * distortion:.2f} % > "
                f"{100 * float(rule.distortionLimit):g} %: cut narrower panels"
            )
        out.append(panel)
        j = k + 1
    notes.append(
        f"seams along the net's warp lines; compensation warp {100 * ew:g} %, fill {100 * ef:g} %;"
        f" seam allowance {seam:g} mm each side"
    )
    return out, notes


def dxf(panels_found: list[Panel], seam: float, gap: float = 300.0) -> str:
    """The panels' outlines (layer PANELS, compensated, mm) side by side with their numbers
    (layer TEXT), the seam allowance named on each (it is added outside the outline)."""
    import io

    import ezdxf

    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    for name, color in (("PANELS", 7), ("TEXT", 2)):
        doc.layers.add(name, color=color)
    msp = doc.modelspace()
    y0 = 0.0
    for panel in panels_found:
        ring = panel.outline + np.array([0.0, y0 + seam])
        msp.add_lwpolyline([tuple(v) for v in ring], close=True, dxfattribs={"layer": "PANELS"})
        lo, hi = ring.min(axis=0), ring.max(axis=0)
        msp.add_text(
            f"P{panel.index} + {seam:g} mm seams",
            height=max(50.0, panel.width / 8),
            dxfattribs={"layer": "TEXT"},
        ).set_placement(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2))
        y0 = hi[1] + seam + gap
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue()
