"""Table model of the live-load surcharges behind retaining walls.

The pack's ``wallSurcharges`` table gives the surcharge models of the code for the lateral
pressure on walls (:mod:`saengine.soil.wall_surcharge`); a group the pack leaves empty is a
load the code does not cover, and the Soil Report's buttons say so (an engineer may enter the
surcharge instead, shown as theirs):

- ``traffic``: road traffic as an equivalent height of soil (``equivalentHeight``): the
  lateral pressure Δp = K γ heq, uniform over the wall, heq by the wall height (linear
  interpolation between the rows, the end rows beyond them), one row list per case (abutment,
  wall parallel to the traffic next to it or set back from it); ``default`` the case used
  where the code does not tell the cases apart;
- ``railway``: the rail traffic load model (axles and line load) spread uniformly over a width
  at a depth below the running surface (``stripLoad``), then on the wall by the elastic strip
  load solution (Boussinesq) from the track's offset;
- ``compaction``: the pressure of compaction plant next to the wall (``ingold``, the line-load
  envelope of Ingold 1979: the passive γ z / Ka down to the critical depth, then the residual
  pressure √(2 P γ / π) down to where the active Ka γ z takes over; the plant's line load is
  the engineer's input).

Every number is the pack's; the pack's VERIFY.md gives each value's source.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from saengine.codes.tables import Positive, TableModel, _Group, _Row


class TrafficCase(_Row):
    label: str
    heights: list[tuple[float, float]] = Field(
        min_length=1, description="(wall height H [m], equivalent soil height heq [m]) rows."
    )

    @model_validator(mode="after")
    def _ordered(self) -> TrafficCase:
        hs = [h for h, _ in self.heights]
        if hs != sorted(hs) or any(heq < 0 for _, heq in self.heights):
            raise ValueError("traffic heights: rows by rising wall height, heq not negative")
        return self


class TrafficSurcharge(_Group):
    method: Literal["equivalentHeight"] = "equivalentHeight"
    cases: dict[str, TrafficCase] = Field(min_length=1)
    default: str = Field(description="The case used where the code gives one for every wall.")

    @model_validator(mode="after")
    def _default(self) -> TrafficSurcharge:
        if self.default not in self.cases:
            raise ValueError("traffic: the default case is not one of the cases")
        return self


class RailwaySurcharge(_Group):
    method: Literal["stripLoad"] = "stripLoad"
    label: str
    axleLoad: Positive = Field(description="Each axle [kN].")
    axles: int = Field(ge=1, description="Number of axles.")
    axleSpacing: Positive = Field(description="Between the axles [m].")
    lineLoad: float = Field(ge=0, description="The distributed load beyond the axles [kN/m].")
    width: Positive = Field(description="Spread uniformly over this width [m] ...")
    depth: float = Field(ge=0, description="... at this depth below the running surface [m].")
    factor: Positive = Field(default=1.0, description="On the load model (classified loads).")


class CompactionSurcharge(_Group):
    method: Literal["ingold"] = "ingold"


class WallSurchargesTable(TableModel):
    """Live-load surcharges on retaining walls: road traffic, rail traffic and compaction
    plant (see the module); a group set to null is a load the code does not cover."""

    traffic: TrafficSurcharge | None = None
    railway: RailwaySurcharge | None = None
    compaction: CompactionSurcharge | None = None
    clauses: dict[str, str] = Field(default_factory=dict)


__all__ = [
    "CompactionSurcharge",
    "RailwaySurcharge",
    "TrafficCase",
    "TrafficSurcharge",
    "WallSurchargesTable",
]
