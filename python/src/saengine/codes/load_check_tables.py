"""Table model of the load checks of the floor plan and analysis ribbons (T07a): ``loadChecks``.

The values the load features need beyond the existing load tables (``areaLoads``,
``deadLoads``, ``liveReduction``, ``snow``, ``flood.rain``, ``combinations``):

- ``unitWeights``: nominal unit weights of the structural materials [kN/m³] for the members'
  self-weight; reinforced concrete either given or the plain concrete plus
  ``reinforcementPerPercent`` per 1 % of reinforcement by volume;
- ``diaphragm``: the classification of a floor diaphragm (``flexibleRatio``: flexible when the
  in-plane deflection δMDD exceeds this × the average storey drift ΔADVE of the adjoining
  vertical elements; ``rigidRatio``: rigid at or below this ratio; ``rigidAspect``: the
  prescriptive rigid span-to-depth limit for the ``rigidTypes`` without a horizontal
  irregularity; ``flexibleTypes``: prescriptively flexible constructions;
  ``displacementIncrease``: rigid when the in-plane flexibility raises no horizontal
  displacement by more than this share of the rigid-diaphragm one);
- ``ponding``: the simplified ponding stability of roof framing, Cp + ``secondaryShare``·Cs ≤
  ``limit`` with Cp = ``primaryCoefficient``·Ls·Lp⁴/Ip (m, mm⁴) and the deck stiffness Id ≥
  ``deckCoefficient``·S⁴ (mm⁴/m, S in m), joists' and trusses' Is × ``joistInertiaShare``;
- ``rain``: whether the ponding head dp is part of the rain load (``pondingHead``) and the
  weir coefficient of an open scupper, Q = ``weirCoefficient``·b·dh^1.5 (m, m³/s);
- ``pattern``: the dead load on the unloaded spans of a live load arrangement (``combination``:
  the factored dead load of the same combination on all spans, or a factor);
- ``projection``: the area each load kind is given on (``surface``: per actual sloping area,
  ``horizontal``: per horizontal projection, ``normal``: acting normal to the surface).

A value left out (None) is not covered by the pack: the check says so and assumes nothing. Each
value carries its clause in ``sources`` and the short references the results cite in
``clauses``. The checks are :mod:`saengine.features.fem_loads`,
:mod:`saengine.features.fem_analyze` and :mod:`saengine.features.plan_plan_loads`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from saengine.codes.tables import Positive, Share, TableModel, _Group

#: The diaphragm constructions the classification knows.
DiaphragmType = Literal[
    "concreteSlab", "filledDeck", "untoppedDeck", "woodPanel", "horizontalBracing"
]
AreaBasis = Literal["surface", "horizontal", "normal"]


class UnitWeights(_Group):
    """Nominal unit weights of structural materials [kN/m³]; None: not given by the pack."""

    concretePlain: Positive | None = Field(default=None, description="Plain normal concrete.")
    concreteReinforced: Positive | None = Field(
        default=None,
        description="Reinforced normal concrete; None: concretePlain + reinforcementPerPercent "
        "per 1 % of reinforcement by volume.",
    )
    reinforcementPerPercent: Positive | None = Field(
        default=None, description="Added per 1 % of reinforcement by volume [kN/m³ per %]."
    )
    steel: Positive | None = Field(default=None, description="Structural steel.")
    aluminium: Positive | None = Field(default=None, description="Aluminium alloys.")


class DiaphragmRules(_Group):
    """The classification of a floor or roof diaphragm as rigid, semi-rigid or flexible."""

    flexibleRatio: Positive | None = Field(
        default=None, description="Flexible when δMDD / ΔADVE exceeds this."
    )
    rigidRatio: Positive | None = Field(
        default=None, description="Rigid when δMDD / ΔADVE is at most this (else semi-rigid)."
    )
    rigidAspect: Positive | None = Field(
        default=None, description="Prescriptively rigid up to this span-to-depth ratio L/D."
    )
    rigidTypes: list[DiaphragmType] = Field(
        default_factory=list, description="Constructions the prescriptive rigid rule covers."
    )
    flexibleTypes: list[DiaphragmType] = Field(
        default_factory=list, description="Constructions prescriptively flexible."
    )
    displacementIncrease: Share | None = Field(
        default=None,
        description="Rigid when (u_flexible - u_rigid) / u_rigid is at most this everywhere.",
    )


class PondingRules(_Group):
    """Simplified ponding stability of roof framing (primary and secondary members)."""

    primaryCoefficient: Positive = Field(
        description="Cp = this × Ls × Lp⁴ / Ip (Ls, Lp in m, Ip in mm⁴); Cs likewise."
    )
    secondaryShare: Positive = Field(description="Cp + this × Cs ...")
    limit: Positive = Field(description="... at most this.")
    deckCoefficient: Positive | None = Field(
        default=None, description="Id at least this × S⁴ (Id in mm⁴/m, S in m)."
    )
    joistInertiaShare: Share | None = Field(
        default=None, description="Is of trusses and steel joists taken as this share."
    )


class RainRules(_Group):
    """The rain load on a roof with the primary drains blocked."""

    pondingHead: bool = Field(
        description="Whether the ponding head dp (water from the roof's deflection) is part "
        "of the rain load R = γw (ds + dh [+ dp])."
    )
    weirCoefficient: Positive | None = Field(
        default=None,
        description="Open scupper: Q = this × b × dh^1.5 (m, m³/s); None: dh is entered.",
    )


class PatternRules(_Group):
    """The dead load of a live load arrangement."""

    unloadedDead: Literal["combination"] | Positive = Field(
        description="Factor on the dead load of the spans without live load: 'combination' "
        "(the combination's own dead load factor on all spans) or a factor."
    )


class ProjectionRules(_Group):
    """The area each load kind is given on; None: the pack does not say (not covered)."""

    dead: AreaBasis | None = None
    roofLive: AreaBasis | None = None
    snow: AreaBasis | None = None
    wind: AreaBasis | None = None


class LoadChecksTable(TableModel):
    """Values of the load checks (unit weights, diaphragms, ponding, rain, live load
    arrangements and projections); a group left out is not covered by the pack."""

    unitWeights: UnitWeights | None = None
    diaphragm: DiaphragmRules | None = None
    ponding: PondingRules | None = None
    rain: RainRules | None = None
    pattern: PatternRules | None = None
    projection: ProjectionRules | None = None
