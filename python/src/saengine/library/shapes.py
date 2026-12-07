"""Parametric shapes for the structural model of a special structure (Part 5).

Long-span roofs and towers are rarely drawn member by member: the engineer picks a shape (a
space truss, a dome, a barrel vault...), sets its few dimensions and places it. Each shape here
is a Pydantic model of those parameters, so the 3D modeller can show it as a form and scripts
can build it in one line; :func:`shape_geometry` turns one into members, panels and supports.

Generated geometry, imported geometry (:mod:`saengine.library.importers`) and script geometry
(:mod:`saengine.library.script`) all enter the model through :func:`insert`, which gives the new
elements fresh ids and leaves out what the model already has (a member between the same two
points, an area with the same corners, a support at the same point).

Shapes are built in their own axes (x along the span or length, y across, z up, origin at a
corner or the centre of the base, as each shape says) and then turned by ``rotation`` about the
vertical through ``origin`` and moved there. Units are mm and degrees, as in the model.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

import numpy as np
from pydantic import Field, model_validator

from saengine.library.materials import Id
from saengine.library.structure import (
    TOLERANCE,
    Area,
    Member,
    MemberRun,
    Opening,
    Point,
    StructuralModel,
    Support,
    _Model,
)

Supports = Literal["none", "pinned", "fixed"]
SupportAt = Literal["corners", "perimeter"]

Mm = Annotated[float, Field(gt=0, description="[mm]")]


def _origin() -> Any:
    return Field(
        default_factory=lambda: Point(x=0, y=0, z=0),
        description="Where the shape's own origin is placed [mm].",
    )


def _rotation() -> Any:
    return Field(default=0, description="Rotation in plan about the origin [°].")


def _supports(default: Supports = "pinned") -> Any:
    return Field(default=default, description="Supports added where the shape meets the ground.")


def _secondary(what: str) -> Any:
    return Field(
        default=None,
        title=f"{what} type",
        description=f"Object type of the {what.lower()}s; none uses the member type.",
    )


def _panels() -> Any:
    return Field(
        default=None,
        title="Panel type",
        description="Slab or wall type of the cladding panels between the members; none adds "
        "no panels.",
    )


# ───────────────────────────── geometry ─────────────────────────────


@dataclass
class LineElement:
    start: np.ndarray
    end: np.ndarray
    type: str
    #: A stretch of a longer member: (offset of its start, the whole length [mm], reversed).
    run: tuple[float, float, bool] | None = None


@dataclass
class PanelElement:
    outline: list[np.ndarray]
    type: str
    openings: list[list[np.ndarray]] = field(default_factory=list)


@dataclass
class SupportPoint:
    at: np.ndarray
    fixity: Literal["pinned", "fixed"]


@dataclass
class Geometry:
    """Elements ready to go into a structural model, with notes on what was left out."""

    members: list[LineElement] = field(default_factory=list)
    areas: list[PanelElement] = field(default_factory=list)
    supports: list[SupportPoint] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def line(
        self, start: Any, end: Any, type_: str, run: tuple[float, float, bool] | None = None
    ) -> None:
        a, b = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
        if np.linalg.norm(b - a) >= TOLERANCE:
            self.members.append(LineElement(a, b, type_, run))

    def run_line(self, start: Any, end: Any, type_: str, first: Any, last: Any) -> None:
        """A line that is a stretch of the longer member ``first``-``last`` (points)."""
        a, b = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
        f, z = np.asarray(first, dtype=float), np.asarray(last, dtype=float)
        whole = float(np.linalg.norm(z - f))
        if whole <= TOLERANCE or np.linalg.norm(b - a) >= whole - TOLERANCE:
            self.line(a, b, type_)
            return
        at_a, at_b = float(np.linalg.norm(a - f)), float(np.linalg.norm(b - f))
        self.line(a, b, type_, (round(at_a, 1), round(whole, 1), at_b < at_a))

    def panel(self, outline: list[Any], type_: str) -> None:
        self.areas.append(PanelElement([np.asarray(p, dtype=float) for p in outline], type_))

    def support(self, at: Any, fixity: Supports) -> None:
        if fixity != "none":
            self.supports.append(SupportPoint(np.asarray(at, dtype=float), fixity))

    def extend(self, other: Geometry) -> None:
        self.members += other.members
        self.areas += other.areas
        self.supports += other.supports
        self.notes += other.notes

    def placed(self, origin: Point, rotation: float) -> Geometry:
        """This geometry turned by ``rotation`` in plan and moved to ``origin``."""
        a = math.radians(rotation)
        turn = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        o = origin.array()

        def move(p: np.ndarray) -> np.ndarray:
            return turn @ p + o

        return Geometry(
            [LineElement(move(m.start), move(m.end), m.type, m.run) for m in self.members],
            [
                PanelElement(
                    [move(p) for p in a.outline], a.type, [[move(p) for p in h] for h in a.openings]
                )
                for a in self.areas
            ],
            [SupportPoint(move(s.at), s.fixity) for s in self.supports],
            list(self.notes),
        )

    @staticmethod
    def from_json(data: dict[str, Any]) -> Geometry:
        """The inverse of :meth:`to_json`."""

        def p(v: list[float]) -> np.ndarray:
            return np.asarray(v, dtype=float)

        return Geometry(
            [
                LineElement(
                    p(m["start"]),
                    p(m["end"]),
                    m["type"],
                    (
                        (float(m["run"][0]), float(m["run"][1]), bool(m["run"][2]))
                        if m.get("run")
                        else None
                    ),
                )
                for m in data.get("members", [])
            ],
            [
                PanelElement(
                    [p(v) for v in a["outline"]],
                    a["type"],
                    [[p(v) for v in h] for h in a.get("openings", [])],
                )
                for a in data.get("areas", [])
            ],
            [SupportPoint(p(s["at"]), s["fixity"]) for s in data.get("supports", [])],
            list(data.get("notes", [])),
        )

    def to_json(self) -> dict[str, Any]:
        """For the modeller's preview: points as [x, y, z] lists."""

        def p(v: np.ndarray) -> list[float]:
            return [_mm(x) for x in v]

        return {
            "members": [
                {
                    "start": p(m.start),
                    "end": p(m.end),
                    "type": m.type,
                    **({"run": list(m.run)} if m.run else {}),
                }
                for m in self.members
            ],
            "areas": [
                {
                    "outline": [p(v) for v in a.outline],
                    "openings": [[p(v) for v in h] for h in a.openings],
                    "type": a.type,
                }
                for a in self.areas
            ],
            "supports": [{"at": p(s.at), "fixity": s.fixity} for s in self.supports],
            "notes": list(self.notes),
        }


def _mm(value: float) -> float:
    """Coordinates rounded to 0.1 mm (and no negative zero), so files stay readable."""
    return round(float(value), 1) + 0.0


# ───────────────────────────── shapes ─────────────────────────────


class SpaceTruss(_Model):
    """A double-layer grid (square on square, offset): a flat roof spanning both ways."""

    kind: Literal["spaceTruss"] = "spaceTruss"
    lengthX: Mm = Field(title="Length X", description="[mm]")
    lengthY: Mm = Field(title="Length Y", description="[mm]")
    baysX: int = Field(ge=1, le=200, title="Bays in X")
    baysY: int = Field(ge=1, le=200, title="Bays in Y")
    depth: Mm = Field(description="Between the top and bottom layers [mm].")
    memberType: Id = Field(title="Member type", description="Object type of the chords.")
    diagonalType: Id | None = _secondary("Diagonal")
    supports: Supports = _supports()
    supportAt: SupportAt = Field(
        default="perimeter", title="Supports at", description="Top-layer nodes that are held."
    )
    origin: Point = _origin()
    rotation: float = _rotation()

    def local(self) -> Geometry:
        g = Geometry()
        nx, ny = self.baysX, self.baysY
        ax, ay = self.lengthX / nx, self.lengthY / ny
        diagonal = self.diagonalType or self.memberType

        def top(i: int, j: int) -> tuple[float, float, float]:
            return (i * ax, j * ay, 0.0)

        def bottom(i: int, j: int) -> tuple[float, float, float]:
            return ((i + 0.5) * ax, (j + 0.5) * ay, -self.depth)

        for i in range(nx + 1):
            for j in range(ny + 1):
                if i < nx:
                    g.line(top(i, j), top(i + 1, j), self.memberType)
                if j < ny:
                    g.line(top(i, j), top(i, j + 1), self.memberType)
                edge = i in (0, nx) or j in (0, ny)
                corner = i in (0, nx) and j in (0, ny)
                if corner or (edge and self.supportAt == "perimeter"):
                    g.support(top(i, j), self.supports)
        for i in range(nx):
            for j in range(ny):
                if i < nx - 1:
                    g.line(bottom(i, j), bottom(i + 1, j), self.memberType)
                if j < ny - 1:
                    g.line(bottom(i, j), bottom(i, j + 1), self.memberType)
                for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    g.line(bottom(i, j), top(i + di, j + dj), diagonal)
        return g


class PlaneTruss(_Model):
    """A flat truss with parallel chords, in its own vertical plane along x."""

    kind: Literal["planeTruss"] = "planeTruss"
    span: Mm
    depth: Mm = Field(description="Between the chord centre lines [mm].")
    panels: int = Field(ge=2, le=200, description="Panels along the span.")
    pattern: Literal["warren", "pratt", "howe"] = Field(
        default="pratt",
        description="Warren: diagonals only; Pratt: diagonals down towards midspan (in tension "
        "under gravity); Howe: diagonals up towards midspan.",
    )
    memberType: Id = Field(title="Member type", description="Object type of the chords.")
    webType: Id | None = Field(
        default=None,
        title="Web type",
        description="Object type of the diagonals and verticals; none uses the member type.",
    )
    supports: Supports = _supports()
    origin: Point = _origin()
    rotation: float = _rotation()

    def local(self) -> Geometry:
        g = Geometry()
        n, s, d = self.panels, self.span / self.panels, self.depth
        web = self.webType or self.memberType

        def bottom(i: float) -> tuple[float, float, float]:
            return (i * s, 0.0, 0.0)

        def top(i: float) -> tuple[float, float, float]:
            return (i * s, 0.0, d)

        for i in range(n):
            g.line(bottom(i), bottom(i + 1), self.memberType)
        if self.pattern == "warren":
            for i in range(n):
                if i < n - 1:
                    g.line(top(i + 0.5), top(i + 1.5), self.memberType)
                g.line(bottom(i), top(i + 0.5), web)
                g.line(top(i + 0.5), bottom(i + 1), web)
        else:
            for i in range(n):
                g.line(top(i), top(i + 1), self.memberType)
            for i in range(n + 1):
                g.line(bottom(i), top(i), web)
            for i in range(n):
                left = i + 0.5 < n / 2
                if (self.pattern == "pratt") == left:
                    g.line(top(i), bottom(i + 1), web)
                else:
                    g.line(bottom(i), top(i + 1), web)
        g.support(bottom(0), self.supports)
        g.support(bottom(n), self.supports)
        return g


def _arc(span: float, rise: float, segments: int, form: str) -> list[tuple[float, float]]:
    """(x, z) of the points of an arch from (0, 0) to (span, 0) with its crown at ``rise``."""
    if form == "parabolic":
        xs = [span * k / segments for k in range(segments + 1)]
        return [(x, 4 * rise * x * (span - x) / span**2) for x in xs]
    radius = (span**2 / 4 + rise**2) / (2 * rise)
    cz = rise - radius
    start, end = math.atan2(-cz, -span / 2), math.atan2(-cz, span / 2)
    result = []
    for k in range(segments + 1):
        a = start + (end - start) * k / segments
        result.append((span / 2 + radius * math.cos(a), cz + radius * math.sin(a)))
    result[0], result[-1] = (0.0, 0.0), (span, 0.0)
    return result


class Arch(_Model):
    """A single arch in its own vertical plane along x, springing at z = 0."""

    kind: Literal["arch"] = "arch"
    span: Mm
    rise: Mm = Field(description="Of the crown above the springings [mm].")
    segments: int = Field(ge=2, le=400, description="Straight members along the arch.")
    form: Literal["circular", "parabolic"] = "circular"
    memberType: Id = Field(title="Member type")
    supports: Supports = _supports()
    origin: Point = _origin()
    rotation: float = _rotation()

    @model_validator(mode="after")
    def _rise(self) -> Arch:
        if self.form == "circular" and self.rise > self.span / 2 + TOLERANCE:
            raise ValueError("a circular arch rises at most half its span (a half circle)")
        return self

    def local(self) -> Geometry:
        g = Geometry()
        points = [(x, 0.0, z) for x, z in _arc(self.span, self.rise, self.segments, self.form)]
        for a, b in itertools.pairwise(points):
            g.line(a, b, self.memberType)
        g.support(points[0], self.supports)
        g.support(points[-1], self.supports)
        return g


class Dome(_Model):
    """A spherical dome (a cap of a sphere) on a circular base centred on the origin."""

    kind: Literal["dome"] = "dome"
    radius: Mm = Field(description="Of the base circle [mm].")
    rise: Mm = Field(description="Of the crown above the base [mm].")
    rings: int = Field(ge=1, le=100, description="Rings from the crown down to the base.")
    segments: int = Field(ge=3, le=360, description="Meridian ribs around the dome.")
    pattern: Literal["ribbed", "schwedler"] = Field(
        default="schwedler",
        description="Ribbed: ribs and rings; Schwedler: also a diagonal in every bay.",
    )
    memberType: Id = Field(title="Member type", description="Object type of the ribs and rings.")
    diagonalType: Id | None = _secondary("Diagonal")
    panelType: Id | None = _panels()
    supports: Supports = _supports()
    origin: Point = _origin()
    rotation: float = _rotation()

    @model_validator(mode="after")
    def _rise(self) -> Dome:
        if self.rise > self.radius + TOLERANCE:
            raise ValueError("a dome rises at most its base radius (a half sphere)")
        return self

    def local(self) -> Geometry:
        g = Geometry()
        n, m = self.rings, self.segments
        sphere = (self.radius**2 + self.rise**2) / (2 * self.rise)
        centre = self.rise - sphere
        base = math.acos(max(-1.0, min(1.0, -centre / sphere)))  # polar angle of the base ring
        diagonal = self.diagonalType or self.memberType
        crown = (0.0, 0.0, self.rise)

        def node(k: int, j: int) -> tuple[float, float, float]:
            """Ring k (1 = nearest the crown, n = base), meridian j."""
            if k == n:
                r, z = self.radius, 0.0
            else:
                phi = base * k / n
                r, z = sphere * math.sin(phi), centre + sphere * math.cos(phi)
            a = 2 * math.pi * (j % m) / m
            return (r * math.cos(a), r * math.sin(a), z)

        for j in range(m):
            g.line(crown, node(1, j), self.memberType)
            if self.panelType:
                g.panel([crown, node(1, j), node(1, j + 1)], self.panelType)
            for k in range(1, n + 1):
                g.line(node(k, j), node(k, j + 1), self.memberType)
                if k < n:
                    g.line(node(k, j), node(k + 1, j), self.memberType)
                    quad = [node(k, j), node(k, j + 1), node(k + 1, j + 1), node(k + 1, j)]
                    if self.pattern == "schwedler":
                        g.line(node(k, j), node(k + 1, j + 1), diagonal)
                        if self.panelType:
                            g.panel([quad[0], quad[1], quad[2]], self.panelType)
                            g.panel([quad[0], quad[2], quad[3]], self.panelType)
                    elif self.panelType:
                        g.panel(quad, self.panelType)  # a symmetric trapezoid: flat
            g.support(node(n, j), self.supports)
        return g


class BarrelVault(_Model):
    """A cylindrical vault: arches across x (the span) repeated along y (the length)."""

    kind: Literal["barrelVault"] = "barrelVault"
    span: Mm
    rise: Mm = Field(description="Of the crown above the springings [mm].")
    length: Mm
    segments: int = Field(ge=2, le=400, description="Straight members across each arch.")
    bays: int = Field(ge=1, le=400, description="Bays along the length.")
    pattern: Literal["ribbed", "braced"] = Field(
        default="braced",
        description="Ribbed: arches and purlins; braced: also a diagonal in every bay.",
    )
    memberType: Id = Field(
        title="Member type", description="Object type of the arches and purlins."
    )
    diagonalType: Id | None = _secondary("Diagonal")
    panelType: Id | None = _panels()
    supports: Supports = _supports()
    origin: Point = _origin()
    rotation: float = _rotation()

    @model_validator(mode="after")
    def _rise(self) -> BarrelVault:
        if self.rise > self.span / 2 + TOLERANCE:
            raise ValueError("a barrel vault rises at most half its span (a half cylinder)")
        return self

    def local(self) -> Geometry:
        g = Geometry()
        arc = _arc(self.span, self.rise, self.segments, "circular")
        step = self.length / self.bays
        diagonal = self.diagonalType or self.memberType

        def node(i: int, j: int) -> tuple[float, float, float]:
            return (arc[i][0], j * step, arc[i][1])

        for j in range(self.bays + 1):
            for i in range(self.segments):
                g.line(node(i, j), node(i + 1, j), self.memberType)
            for i in range(self.segments + 1):
                if j < self.bays:
                    g.line(node(i, j), node(i, j + 1), self.memberType)
            g.support(node(0, j), self.supports)
            g.support(node(self.segments, j), self.supports)
        for j in range(self.bays):
            for i in range(self.segments):
                if self.pattern == "braced":
                    # Diagonals mirror about the crown, so the vault is braced symmetrically.
                    if i < self.segments / 2:
                        g.line(node(i, j), node(i + 1, j + 1), diagonal)
                    else:
                        g.line(node(i + 1, j), node(i, j + 1), diagonal)
                if self.panelType:
                    g.panel(
                        [node(i, j), node(i + 1, j), node(i + 1, j + 1), node(i, j + 1)],
                        self.panelType,
                    )
        return g


class CableNet(_Model):
    """A saddle-shaped (hyperbolic paraboloid) net of cables over a rectangle.

    Its corners lie at z = 0; the edges rise by ``rise`` at the middle of the x edges and fall by
    it at the middle of the y edges. Cables are drawn as members: a tension-only brace type
    (Part 4) releases the ones a combination compresses (:mod:`saengine.fem.tension_only`);
    prestress and large displacements come with the nonlinear analyses.
    """

    kind: Literal["cableNet"] = "cableNet"
    lengthX: Mm = Field(title="Length X", description="[mm]")
    lengthY: Mm = Field(title="Length Y", description="[mm]")
    divisionsX: int = Field(ge=2, le=400, title="Divisions in X")
    divisionsY: int = Field(ge=2, le=400, title="Divisions in Y")
    rise: float = Field(description="Saddle height at the middle of the edges [mm].")
    memberType: Id = Field(title="Member type", description="Object type of the cables.")
    edgeType: Id | None = Field(
        default=None,
        title="Edge type",
        description="Object type of the edge members; none uses the member type.",
    )
    supports: Supports = _supports()
    supportAt: SupportAt = Field(default="perimeter", title="Supports at")
    origin: Point = _origin()
    rotation: float = _rotation()

    def local(self) -> Geometry:
        g = Geometry()
        nx, ny = self.divisionsX, self.divisionsY
        edge = self.edgeType or self.memberType

        def node(i: int, j: int) -> tuple[float, float, float]:
            u, v = 2 * i / nx - 1, 2 * j / ny - 1
            return (i * self.lengthX / nx, j * self.lengthY / ny, self.rise * (v * v - u * u))

        for i in range(nx + 1):
            for j in range(ny + 1):
                if i < nx:
                    g.line(node(i, j), node(i + 1, j), edge if j in (0, ny) else self.memberType)
                if j < ny:
                    g.line(node(i, j), node(i, j + 1), edge if i in (0, nx) else self.memberType)
                on_edge = i in (0, nx) or j in (0, ny)
                corner = i in (0, nx) and j in (0, ny)
                if corner or (on_edge and self.supportAt == "perimeter"):
                    g.support(node(i, j), self.supports)
        return g


def _slope_points(start: float, end: float, step: float) -> list[float]:
    """Plan positions from ``start`` to ``end`` (both kept) at equal intervals no longer than
    ``step``."""
    length = abs(end - start)
    sign = 1.0 if end >= start else -1.0
    count = max(1, math.ceil(length / step - 1e-9))
    spacing = length / count
    return [start + sign * k * spacing for k in range(count)] + [end]


class PortalFrame(_Model):
    """A steel shed of portal frames (a pre-engineered building, PEB): columns and rafters in
    frames across x, repeated along y, tied by purlins on the roof, girts on the walls and
    eave struts, with X-bracing in the braced bays of the roof and the side walls.

    The shape's origin is the base of the first frame's left column; x runs across the
    ``width`` (the frames' plane), y along the ``length``, z up. A gable roof rises from both
    eaves to a ridge at mid-width, a mono-slope roof from x = 0 to x = width. ``spans`` > 1
    puts interior columns at equal spacing (a multi-span frame under one roof). Rafters and
    columns are split where purlins, girts and braces meet them, so every member joins the
    frames at a node. Bracing uses the bracing type (a tension-only brace type for rods and
    slender angles, Part 4). A column or rafter type with a taper (a web-tapered or haunched
    I-member) tapers along the whole column (base to roof) and the whole rafter (eave or
    interior column to the ridge or the next column), though they are split at the girts and
    purlins: each stretch carries its place along the whole member (``run``).
    """

    kind: Literal["portalFrame"] = "portalFrame"
    width: Mm = Field(description="Across the frames, column centre to centre [mm].")
    length: Mm = Field(description="Along the building, first to last frame [mm].")
    bays: int = Field(ge=1, le=100, description="Bays along the length (frames = bays + 1).")
    eaveHeight: Mm = Field(title="Eave height", description="Base to the eave [mm].")
    roof: Literal["gable", "monoSlope"] = Field(
        default="gable", description="Gable: ridge at mid-width; mono-slope: rising along x."
    )
    slope: float = Field(
        default=5.71, gt=0, le=30, description="Roof slope [°] (5.71° is 1 in 10)."
    )
    spans: int = Field(ge=1, le=6, default=1, description="Spans across the width.")
    columnType: Id = Field(title="Column type", description="Object type of the frame columns.")
    rafterType: Id = Field(title="Rafter type", description="Object type of the rafters.")
    interiorColumnType: Id | None = _secondary("Interior column")
    endColumns: int = Field(
        default=0,
        ge=0,
        le=12,
        title="End wall columns",
        description="Wind columns between the corner columns of each gable end wall.",
    )
    endColumnType: Id | None = _secondary("End wall column")
    purlinType: Id | None = Field(
        default=None, title="Purlin type", description="Object type of the purlins; none: none."
    )
    purlinSpacing: Mm = Field(
        default=1500, title="Purlin spacing", description="Along the roof slope [mm]."
    )
    girtType: Id | None = Field(
        default=None, title="Girt type", description="Object type of the wall girts; none: none."
    )
    girtSpacing: Mm = Field(default=1800, title="Girt spacing", description="Vertical [mm].")
    eaveStrutType: Id | None = Field(
        default=None,
        title="Eave strut type",
        description="Object type of the eave struts; none uses the purlin type (and no struts "
        "without one).",
    )
    bracingType: Id | None = Field(
        default=None,
        title="Bracing type",
        description="Brace type of the roof and wall X-bracing; none: no bracing.",
    )
    bracedBays: list[int] = Field(
        default_factory=list,
        title="Braced bays",
        description="Bays with X-bracing, 1 = the first; empty: the first and the last bay.",
    )
    roofBracingPanels: int = Field(
        default=2,
        ge=1,
        le=20,
        title="Roof bracing panels",
        description="X-braced panels along each roof slope in a braced bay.",
    )
    roofPanelType: Id | None = Field(
        default=None,
        title="Roof panel type",
        description="Slab type of roof cladding panels (they carry the roof area loads); none "
        "adds no panels.",
    )
    wallPanelType: Id | None = Field(
        default=None,
        title="Wall panel type",
        description="Wall type of side wall cladding panels; none adds no panels.",
    )
    endWallPanelType: Id | None = Field(
        default=None,
        title="End wall panel type",
        description="Wall type of the gable end walls' cladding panels (between the end "
        "posts, up to the roof); none adds no panels. With roof and side wall panels the shed "
        "is clad all round: its wind can be the wall and roof pressures (wind form 'clad').",
    )
    overhang: float = Field(
        default=0,
        ge=0,
        title="Eave overhang",
        description="The roof (rafters, panels and an edge purlin) runs on past each eave by "
        "this, in plan [mm]; a windward overhang also takes the wind on its underside.",
    )
    supports: Supports = _supports()
    origin: Point = _origin()
    rotation: float = _rotation()

    @model_validator(mode="after")
    def _check(self) -> PortalFrame:
        wrong = [b for b in self.bracedBays if not 1 <= b <= self.bays]
        if wrong:
            raise ValueError(f"braced bays {wrong} are not between 1 and {self.bays}")
        return self

    def roof_z(self, x: float) -> float:
        """Height of the roof (rafter centre line) at ``x`` [mm]."""
        rise = math.tan(math.radians(self.slope))
        if self.roof == "gable":
            return self.eaveHeight + rise * min(x, self.width - x)
        return self.eaveHeight + rise * x

    def purlin_lines(self) -> list[float]:
        """Plan x of the purlin lines, eaves and ridge included [mm]."""
        step = self.purlinSpacing * math.cos(math.radians(self.slope))
        if self.roof == "gable":
            half = self.width / 2
            left = _slope_points(0.0, half, step)
            right = _slope_points(self.width, half, step)
            return sorted({round(x, 1) for x in (*left, *right)})
        return sorted({round(x, 1) for x in _slope_points(0.0, self.width, step)})

    def local(self) -> Geometry:
        g = Geometry()
        w, n = self.width, self.bays
        step = self.length / n
        frames = [k * step for k in range(n + 1)]
        purlins = self.purlin_lines()
        ridge = [w / 2] if self.roof == "gable" else []
        interior = [w * k / self.spans for k in range(1, self.spans)]
        ends = [w * k / (self.endColumns + 1) for k in range(1, self.endColumns + 1)]

        # Roof bracing panel points: equal divisions of each slope, snapped to purlin lines.
        slopes = [(0.0, w / 2), (w, w / 2)] if self.roof == "gable" else [(0.0, w)]
        brace_x: list[float] = []
        for a, b in slopes:
            for k in range(self.roofBracingPanels + 1):
                target = a + (b - a) * k / self.roofBracingPanels
                brace_x.append(min(purlins, key=lambda x, t=target: abs(x - t)))
        brace_x = sorted(set(brace_x))

        def rafter_points(y: float, end_frame: bool) -> list[float]:
            xs = {0.0, w, *ridge, *interior, *(ends if end_frame else [])}
            if self.purlinType or self.roofPanelType:
                xs |= set(purlins)
            if self.bracingType:
                xs |= set(brace_x)
            return sorted(xs)

        def girt_heights(top: float) -> list[float]:
            if not self.girtType:
                return []
            count = int((top - 1.0) // self.girtSpacing)
            return [
                self.girtSpacing * k
                for k in range(1, count + 1)
                if self.girtSpacing * k < top - 100
            ]

        def column(x: float, y: float, type_: str) -> None:
            top = self.roof_z(x)
            zs = [0.0, *girt_heights(min(top, self.eaveHeight)), top]
            for z0, z1 in itertools.pairwise(zs):
                g.run_line((x, y, z0), (x, y, z1), type_, (x, y, 0.0), (x, y, top))
            g.support((x, y, 0.0), self.supports)

        braced = set(self.bracedBays or ([1, n] if n > 1 else [1]))
        # The roof past each eave: (x0, x1) of the overhang strips, in increasing x.
        o = self.overhang
        overhangs = [(-o, 0.0), (w, w + o)] if o > 0 else []
        for f, y in enumerate(frames):
            end_frame = f in (0, n)
            column(0.0, y, self.columnType)
            column(w, y, self.columnType)
            for x in interior:
                column(x, y, self.interiorColumnType or self.columnType)
            if end_frame:
                for x in ends:
                    if not any(abs(x - i) < 1.0 for i in interior):
                        column(x, y, self.endColumnType or self.columnType)
            xs = rafter_points(y, end_frame)
            # Whole rafters: between the column lines and the ridge, from their lower end.
            breaks = sorted({0.0, w, *ridge, *interior})
            for x0, x1 in itertools.pairwise(xs):
                ra = max(b for b in breaks if b <= x0 + 1e-6)
                rb = min(b for b in breaks if b >= x1 - 1e-6)
                first, last = (ra, rb) if self.roof_z(ra) <= self.roof_z(rb) + 1e-6 else (rb, ra)
                g.run_line(
                    (x0, y, self.roof_z(x0)),
                    (x1, y, self.roof_z(x1)),
                    self.rafterType,
                    (first, y, self.roof_z(first)),
                    (last, y, self.roof_z(last)),
                )
            for x0, x1 in overhangs:
                g.line((x0, y, self.roof_z(x0)), (x1, y, self.roof_z(x1)), self.rafterType)

        eave = self.eaveStrutType or self.purlinType
        for b in range(n):
            y0, y1 = frames[b], frames[b + 1]
            # Purlins (the eave lines get the eave struts).
            for x in purlins:
                at_eave = abs(x) < 1.0 or abs(x - w) < 1.0
                type_ = eave if at_eave else self.purlinType
                if type_:
                    z = self.roof_z(x)
                    g.line((x, y0, z), (x, y1, z), type_)
            # Girts on both side walls.
            if self.girtType:
                for x in (0.0, w):
                    for z in girt_heights(self.eaveHeight):
                        g.line((x, y0, z), (x, y1, z), self.girtType)
            # X-bracing of the braced bays: side walls base to eave, roof panels.
            if self.bracingType and b + 1 in braced:
                for x in (0.0, w):
                    h = self.roof_z(x)
                    g.line((x, y0, 0.0), (x, y1, h), self.bracingType)
                    g.line((x, y1, 0.0), (x, y0, h), self.bracingType)
                for x0, x1 in itertools.pairwise(brace_x):
                    z0, z1 = self.roof_z(x0), self.roof_z(x1)
                    g.line((x0, y0, z0), (x1, y1, z1), self.bracingType)
                    g.line((x1, y0, z1), (x0, y1, z0), self.bracingType)
            # Cladding panels between purlin lines and on the side walls.
            if self.roofPanelType:
                for x0, x1 in itertools.pairwise(purlins):
                    z0, z1 = self.roof_z(x0), self.roof_z(x1)
                    g.panel(
                        [(x0, y0, z0), (x1, y0, z1), (x1, y1, z1), (x0, y1, z0)],
                        self.roofPanelType,
                    )
            if self.wallPanelType:
                for x in (0.0, w):
                    h = self.roof_z(x)
                    g.panel(
                        [(x, y0, 0.0), (x, y1, 0.0), (x, y1, h), (x, y0, h)], self.wallPanelType
                    )
            # The overhangs: an edge purlin at the tip and their panels.
            for x0, x1 in overhangs:
                tip = x0 if x0 < 0 else x1
                if self.purlinType:
                    z = self.roof_z(tip)
                    g.line((tip, y0, z), (tip, y1, z), self.purlinType)
                if self.roofPanelType:
                    z0, z1 = self.roof_z(x0), self.roof_z(x1)
                    g.panel(
                        [(x0, y0, z0), (x1, y0, z1), (x1, y1, z1), (x0, y1, z0)],
                        self.roofPanelType,
                    )

        # End wall girts between the end wall columns (where both reach the girt).
        if self.girtType and (ends or interior):
            posts = sorted({0.0, w, *interior, *ends})
            for y in (frames[0], frames[-1]):
                for x0, x1 in itertools.pairwise(posts):
                    for z in girt_heights(min(self.roof_z(x0), self.roof_z(x1))):
                        g.line((x0, y, z), (x1, y, z), self.girtType)
        # End wall cladding: one panel between each pair of posts (and the ridge), up to the
        # roof line.
        if self.endWallPanelType:
            posts = sorted({0.0, w, *interior, *ends, *ridge})
            for y in (frames[0], frames[-1]):
                for x0, x1 in itertools.pairwise(posts):
                    z0, z1 = self.roof_z(x0), self.roof_z(x1)
                    g.panel(
                        [(x0, y, 0.0), (x1, y, 0.0), (x1, y, z1), (x0, y, z0)],
                        self.endWallPanelType,
                    )
        g.notes.append(
            "a tapered or haunched column or rafter type tapers along the whole column and "
            "rafter (its stretches between girts and purlins carry their place along it)"
        )
        return g


# ─────────────── alpha 9 L9: bridge decks, lattice towers, shells, jackets ───────────────


class DeckGrillage(_Model):
    """A bridge deck as a grillage: girders along x (the spans), transverse members across y
    at every station (the deck slab's strips and the diaphragms), supported under every
    girder at each support line. The origin is the first girder's start; girders are
    ``girderSpacing`` apart along +y."""

    kind: Literal["deckGrillage"] = "deckGrillage"
    spans: list[Annotated[float, Field(gt=0)]] = Field(
        min_length=1, description="Span lengths in order [mm]."
    )
    girders: int = Field(ge=1, le=20, description="Girders across the deck.")
    girderSpacing: Mm = Field(title="Girder spacing", description="[mm].")
    divisions: int = Field(
        default=10, ge=2, le=100, description="Elements of each girder in each span."
    )
    memberType: Id = Field(title="Girder type", description="Object type of the girders.")
    crossType: Id | None = Field(
        default=None,
        title="Transverse type",
        description="Object type of the transverse members (deck strips, diaphragms); none "
        "uses the girder type.",
    )
    panelType: Id | None = _panels()
    supports: Supports = _supports()
    origin: Point = _origin()
    rotation: float = _rotation()

    def stations(self) -> list[float]:
        """x of every station along the deck [mm], the support lines among them."""
        xs = [0.0]
        for span in self.spans:
            start = xs[-1]
            xs += [start + span * k / self.divisions for k in range(1, self.divisions + 1)]
        return xs

    def support_lines(self) -> list[float]:
        return [0.0, *itertools.accumulate(self.spans)]

    def local(self) -> Geometry:
        g = Geometry()
        xs = self.stations()
        ys = [k * self.girderSpacing for k in range(self.girders)]
        cross = self.crossType or self.memberType
        for y in ys:
            for x0, x1 in itertools.pairwise(xs):
                g.line((x0, y, 0.0), (x1, y, 0.0), self.memberType)
        for x in xs:
            for y0, y1 in itertools.pairwise(ys):
                g.line((x, y0, 0.0), (x, y1, 0.0), cross)
        if self.panelType and len(ys) > 1:
            for x0, x1 in itertools.pairwise(xs):
                for y0, y1 in itertools.pairwise(ys):
                    g.panel([(x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0)],
                            self.panelType)  # fmt: skip
        for x in self.support_lines():
            for y in ys:
                g.support((x, y, 0.0), self.supports)
        g.notes.append(
            "bearings are pinned supports here; their kinds (fixed, guided, free) and the traffic "
            "loads are set in Project Settings, Bridges and Special Structures"
        )
        return g


def tower_corners(width: float, section: str) -> list[tuple[float, float]]:
    """Plan corners of a lattice tower's cross-section of face width ``width`` about its axis:
    a square, or an equilateral triangle (one corner on +y)."""
    if section == "square":
        h = width / 2
        return [(-h, -h), (h, -h), (h, h), (-h, h)]
    radius = width / math.sqrt(3.0)
    return [
        (radius * math.cos(math.radians(a)), radius * math.sin(math.radians(a)))
        for a in (210.0, 330.0, 90.0)
    ]


class TrussTower(_Model):
    """A self-supporting lattice tower, tapering linearly from its base to its top: legs at the
    corners, X or single-diagonal bracing in every face of every panel, optional horizontals.
    The origin is the centre of its base."""

    kind: Literal["trussTower"] = "trussTower"
    height: Mm
    baseWidth: Mm = Field(title="Base width", description="Face width at the base [mm].")
    topWidth: Mm = Field(title="Top width", description="Face width at the top [mm].")
    section: Literal["square", "triangular"] = "square"
    panels: int = Field(ge=1, le=200, description="Panels up the height.")
    bracing: Literal["x", "single"] = "x"
    memberType: Id = Field(title="Leg type", description="Object type of the legs.")
    bracingType: Id | None = _secondary("Bracing")
    horizontalType: Id | None = Field(
        default=None,
        title="Horizontal type",
        description="Object type of the horizontals at the panel points; none: no horizontals "
        "(the top is closed with the bracing type).",
    )
    supports: Supports = _supports("fixed")
    origin: Point = _origin()
    rotation: float = _rotation()

    def width_at(self, z: float) -> float:
        return self.baseWidth + (self.topWidth - self.baseWidth) * z / self.height

    def levels(self) -> list[float]:
        return [self.height * k / self.panels for k in range(self.panels + 1)]

    def corners_at(self, z: float) -> list[tuple[float, float, float]]:
        return [(x, y, z) for x, y in tower_corners(self.width_at(z), self.section)]

    def local(self) -> Geometry:
        g = Geometry()
        brace = self.bracingType or self.memberType
        levels = self.levels()
        for k, (z0, z1) in enumerate(itertools.pairwise(levels)):
            low, high = self.corners_at(z0), self.corners_at(z1)
            n = len(low)
            for i in range(n):
                j = (i + 1) % n
                g.line(low[i], high[i], self.memberType)
                if self.bracing == "x":
                    g.line(low[i], high[j], brace)
                    g.line(low[j], high[i], brace)
                elif k % 2 == 0:
                    g.line(low[i], high[j], brace)
                else:
                    g.line(low[j], high[i], brace)
        for k, z in enumerate(levels):
            if k == 0:
                continue
            ring = self.corners_at(z)
            kind = self.horizontalType or (brace if k == len(levels) - 1 else None)
            if kind is None:
                continue
            for i in range(len(ring)):
                g.line(ring[i], ring[(i + 1) % len(ring)], kind)
        for corner in self.corners_at(0.0):
            g.support(corner, self.supports)
        return g


class RevolutionShell(_Model):
    """A shell of revolution about the vertical axis through the origin, as flat facets
    between rings and meridians: a cylinder (silo, tank), a cone (chimney) or a hyperboloid of
    one sheet (cooling tower, its throat at ``throatHeight``)."""

    kind: Literal["revolutionShell"] = "revolutionShell"
    profile: Literal["cylinder", "cone", "hyperboloid"] = "cylinder"
    height: Mm
    baseRadius: Mm = Field(title="Base radius", description="Of the mid-surface [mm].")
    topRadius: float | None = Field(
        default=None, gt=0, title="Top radius", description="Cone, hyperboloid [mm]."
    )
    throatRadius: float | None = Field(
        default=None, gt=0, title="Throat radius", description="Hyperboloid [mm]."
    )
    throatHeight: float | None = Field(
        default=None, gt=0, title="Throat height", description="Hyperboloid, above the base [mm]."
    )
    rings: int = Field(default=12, ge=1, le=200, description="Facets up the height.")
    segments: int = Field(default=24, ge=6, le=360, description="Facets round the shell.")
    panelType: Id = Field(title="Shell type", description="Wall type of the shell.")
    memberType: Id | None = Field(
        default=None,
        title="Ring beam type",
        description="Object type of ring beams at the top and the base; none: no ring beams.",
    )
    supports: Supports = _supports("fixed")
    origin: Point = _origin()
    rotation: float = _rotation()

    @model_validator(mode="after")
    def _profile(self) -> RevolutionShell:
        if self.profile != "cylinder" and self.topRadius is None:
            raise ValueError("a cone or hyperboloid needs its top radius")
        if self.profile == "hyperboloid":
            if self.throatRadius is None or self.throatHeight is None:
                raise ValueError("a hyperboloid needs its throat radius and height")
            if self.throatHeight >= self.height:
                raise ValueError("the throat must be below the top")
            if self.throatRadius >= min(self.baseRadius, self.topRadius or 0.0):
                raise ValueError("the throat radius must be the least radius")
        return self

    def radius(self, z: float) -> float:
        """Mid-surface radius at height ``z`` [mm]."""
        return revolution_radius(
            self.profile,
            z,
            self.height,
            self.baseRadius,
            self.topRadius,
            self.throatRadius,
            self.throatHeight,
        )

    def local(self) -> Geometry:
        g = Geometry()
        zs = [self.height * k / self.rings for k in range(self.rings + 1)]
        m = self.segments

        def node(k: int, j: int) -> tuple[float, float, float]:
            a = 2 * math.pi * (j % m) / m
            r = self.radius(zs[k])
            return (r * math.cos(a), r * math.sin(a), zs[k])

        for k in range(self.rings):
            for j in range(m):
                g.panel([node(k, j), node(k, j + 1), node(k + 1, j + 1), node(k + 1, j)],
                        self.panelType)  # fmt: skip
        if self.memberType:
            for k in (0, self.rings):
                for j in range(m):
                    g.line(node(k, j), node(k, j + 1), self.memberType)
        for j in range(m):
            g.support(node(0, j), self.supports)
        return g


def revolution_radius(
    profile: str,
    z: float,
    height: float,
    base: float,
    top: float | None,
    throat: float | None,
    throat_height: float | None,
) -> float:
    """The radius of a shell of revolution at height ``z``: constant (cylinder), linear (cone),
    or two hyperbolas meeting at the throat, r = a √(1 + ((z - zt) / b)²), b set below the
    throat by the base radius and above it by the top radius (hyperboloid)."""
    if profile == "cylinder" or top is None:
        return base
    if profile == "cone":
        return base + (top - base) * z / height
    assert throat is not None and throat_height is not None
    a, zt = throat, throat_height
    end, length = (base, zt) if z <= zt else (top, height - zt)
    b = length / math.sqrt(max((end / a) ** 2 - 1.0, 1e-12))
    return a * math.sqrt(1.0 + ((z - zt) / b) ** 2)


class JacketFrame(_Model):
    """A fixed offshore structure from the mudline (z = 0, the origin at its centre): a
    four-legged jacket with battered legs, a horizontal frame at every bay level and X braces
    in every face, or a monopile (one vertical pile)."""

    kind: Literal["jacketFrame"] = "jacketFrame"
    form: Literal["jacket", "monopile"] = "jacket"
    height: Mm = Field(description="From the mudline to the top [mm].")
    baseWidth: Mm = Field(default=20000, title="Base width", description="Legs apart [mm].")
    topWidth: Mm = Field(default=12000, title="Top width", description="Legs apart [mm].")
    bays: int = Field(default=4, ge=1, le=40, description="Braced bays up the jacket.")
    memberType: Id = Field(title="Leg type", description="Object type of the legs or the pile.")
    braceType: Id | None = _secondary("Brace")
    supports: Supports = _supports("fixed")
    origin: Point = _origin()
    rotation: float = _rotation()

    def levels(self) -> list[float]:
        return [self.height * k / self.bays for k in range(self.bays + 1)]

    def corners_at(self, z: float) -> list[tuple[float, float, float]]:
        w = self.baseWidth + (self.topWidth - self.baseWidth) * z / self.height
        return [(x, y, z) for x, y in tower_corners(w, "square")]

    def local(self) -> Geometry:
        g = Geometry()
        if self.form == "monopile":
            levels = self.levels()
            for z0, z1 in itertools.pairwise(levels):
                g.line((0.0, 0.0, z0), (0.0, 0.0, z1), self.memberType)
            g.support((0.0, 0.0, 0.0), self.supports)
            return g
        brace = self.braceType or self.memberType
        levels = self.levels()
        for z0, z1 in itertools.pairwise(levels):
            low, high = self.corners_at(z0), self.corners_at(z1)
            for i in range(4):
                j = (i + 1) % 4
                g.line(low[i], high[i], self.memberType)
                g.line(low[i], high[j], brace)
                g.line(low[j], high[i], brace)
        for z in levels[1:]:
            ring = self.corners_at(z)
            for i in range(4):
                g.line(ring[i], ring[(i + 1) % 4], brace)
        for corner in self.corners_at(0.0):
            g.support(corner, self.supports)
        return g


Shape = Annotated[
    SpaceTruss
    | PlaneTruss
    | Arch
    | Dome
    | BarrelVault
    | CableNet
    | PortalFrame
    | DeckGrillage
    | TrussTower
    | RevolutionShell
    | JacketFrame,
    Field(discriminator="kind"),
]

SHAPES: tuple[type[_Model], ...] = (
    SpaceTruss,
    PlaneTruss,
    Arch,
    Dome,
    BarrelVault,
    CableNet,
    PortalFrame,
    DeckGrillage,
    TrussTower,
    RevolutionShell,
    JacketFrame,
)


class ShapeInput(_Model):
    """What the modeller's Generate panel edits: one shape."""

    shape: Shape


def shape_geometry(
    shape: SpaceTruss
    | PlaneTruss
    | Arch
    | Dome
    | BarrelVault
    | CableNet
    | PortalFrame
    | DeckGrillage
    | TrussTower
    | RevolutionShell
    | JacketFrame,
) -> Geometry:
    """The members, panels and supports of ``shape``, placed in the model."""
    return shape.local().placed(shape.origin, shape.rotation)


# ───────────────────────────── insertion ─────────────────────────────


def _key(p: np.ndarray) -> tuple[int, int, int]:
    return (round(float(p[0])), round(float(p[1])), round(float(p[2])))


def _point(p: np.ndarray) -> Point:
    return Point(x=_mm(p[0]), y=_mm(p[1]), z=_mm(p[2]))


def insert(model: StructuralModel, geometry: Geometry) -> tuple[StructuralModel, list[str], int]:
    """``model`` with ``geometry`` added: (new model, ids of the new elements, how many were
    already there and left out). Points within 1 mm count as the same point."""
    result = model.model_copy(deep=True)
    used = {e.id for e in (*result.members, *result.areas, *result.supports)}
    counters: dict[str, int] = {}

    def next_id(prefix: str) -> str:
        n = counters.get(prefix, 1)
        while f"{prefix}{n}" in used:
            n += 1
        counters[prefix] = n + 1
        used.add(f"{prefix}{n}")
        return f"{prefix}{n}"

    members = {frozenset((_key(m.start.array()), _key(m.end.array()))) for m in result.members}
    areas = {frozenset(_key(p.array()) for p in a.outline) for a in result.areas}
    supports = {_key(s.at.array()) for s in result.supports}
    ids: list[str] = []
    skipped = 0
    for m in geometry.members:
        key = frozenset((_key(m.start), _key(m.end)))
        if len(key) < 2 or key in members:
            skipped += 1
            continue
        members.add(key)
        member = Member(
            id=next_id("M"),
            type=m.type,
            start=_point(m.start),
            end=_point(m.end),
            run=(MemberRun(offset=m.run[0], length=m.run[1], reversed=m.run[2]) if m.run else None),
        )
        result.members.append(member)
        ids.append(member.id)
    for a in geometry.areas:
        key = frozenset(_key(p) for p in a.outline)
        if key in areas:
            skipped += 1
            continue
        areas.add(key)
        area = Area(
            id=next_id("A"),
            type=a.type,
            outline=[_point(p) for p in a.outline],
            openings=[Opening(outline=[_point(p) for p in h]) for h in a.openings],
        )
        result.areas.append(area)
        ids.append(area.id)
    for s in geometry.supports:
        key = _key(s.at)
        if key in supports:
            skipped += 1
            continue
        supports.add(key)
        support = Support(id=next_id("SP"), at=_point(s.at), fixity=s.fixity)
        result.supports.append(support)
        ids.append(support.id)
    return result, ids, skipped
