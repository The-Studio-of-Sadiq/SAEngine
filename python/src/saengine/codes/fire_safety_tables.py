"""Table model of the life-safety checks of a building (the fire protection chapter's
classification, fire resistance schedule, means of escape, compartments, active systems and
fire-fighting access): ``fireSafety``.

The occupancy rows are keyed by the program's occupancy group (the ``group`` of 07 MEP's
occupancy keys, e.g. "A3", "E1") or by its letter ("E"); the most specific key found is used.
Each value carries its clause in the table's ``clauses`` (a row's ``sources`` overrides one for
that row). A value left out (None) is not covered by the pack: the check says so and assumes
nothing. ``practice`` marks a pack whose code has no fire regulation: every value is SAEngine
practice, to be checked against the regulation in force.

The checks are :mod:`saengine.fire.life_safety`. Units: m, m², mm, hours.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from saengine.codes.tables import Positive, TableModel, _Group, _Row

Hours = float
#: A value without sprinklers and with them: [unsprinklered, sprinklered]; None: no limit.
Pair = list[Annotated[float, Field(ge=0)] | None]


def _pair(value: Pair | None, what: str) -> None:
    if value is not None and len(value) != 2:
        raise ValueError(f"{what}: [unsprinklered, sprinklered]")


class WidthBand(_Row):
    """The least width of each stair up to an occupant load (None: above the last band)."""

    maxLoad: int | None = Field(default=None, description="Up to this occupant load.")
    width: Positive = Field(description="Least clear width [mm].")


class SafetyOccupancy(_Row):
    """The means of escape and classification values of one occupancy group."""

    label: str = Field(description="The pack's classification of the group (e.g. 'R-2').")
    loadFactor: Positive | None = Field(
        default=None,
        description="Floor area per occupant [m²]; None: the actual occupant load is entered.",
    )
    loadArea: Literal["gross", "net"] = Field(
        default="gross",
        description="The area the factor applies to (net: the gross area is used, on the safe "
        "side, unless the occupants are entered).",
    )
    loadFactorUpper: Positive | None = Field(
        default=None,
        description="Floors above the ground floor, where the pack gives another factor "
        "(mercantile) [m²/person].",
    )
    travel: Pair | None = Field(
        default=None, description="Largest travel distance to an exit [m]; None: no requirement."
    )
    deadEnd: Pair | None = Field(
        default=None, description="Largest dead-end corridor [m]; 0: not permitted."
    )
    stairPerPerson: Pair | None = Field(
        default=None, description="Stair width per occupant [mm/person]."
    )
    doorPerPerson: Pair | None = Field(
        default=None, description="Exit door width per occupant [mm/person]."
    )
    stairMin: list[WidthBand] | None = Field(
        default=None, description="Least width of each exit stair by occupant load."
    )
    doorMin: Positive | None = Field(default=None, description="Least clear exit door width [mm].")
    constructionGroups: list[str] | None = Field(
        default=None,
        description="Construction groups permitted (the construction types' ``group``); None: any.",
    )
    limits: str | None = Field(
        default=None, description="Its row of ``limits.storeys`` and ``limits.area``."
    )
    compartment: Pair | None = Field(
        default=None, description="Largest fire compartment [m²]; None: no limit set."
    )
    sources: dict[str, str] = Field(
        default_factory=dict,
        description="Clauses of this row's values where they differ from the table's ``clauses`` "
        "(key: the field name).",
    )

    @model_validator(mode="after")
    def _pairs(self) -> SafetyOccupancy:
        for name in ("travel", "deadEnd", "stairPerPerson", "doorPerPerson", "compartment"):
            _pair(getattr(self, name), name)
        return self


class ExitBand(_Row):
    maxLoad: int | None = Field(default=None, description="Up to this occupant load (None: more).")
    exits: int = Field(ge=1)


class TwoStairs(_Group):
    """At least two stairs on the floors of a high-rise building of these groups with floors
    larger than ``minArea``."""

    groups: list[str]
    minArea: float = Field(ge=0, description="[m²]")


class HighRise(_Group):
    height: Positive = Field(description="Highest occupied floor above the ground [m].")
    storeys: int | None = Field(default=None, description="More storeys than this; None: none.")


class ConstructionType(_Row):
    label: str
    group: str = Field(description="e.g. nonCombustible, combustible")


class Limits(_Group):
    """Allowable building height, storeys and floor area by construction type."""

    height: dict[str, Pair] = Field(
        default_factory=dict, description="Construction type -> height [m] (None: unlimited)."
    )
    storeys: dict[str, dict[str, Pair]] = Field(
        default_factory=dict, description="Occupancy limits row -> construction type -> storeys."
    )
    area: dict[str, dict[str, Positive | None]] = Field(
        default_factory=dict,
        description="Occupancy limits row -> construction type -> floor area of a storey "
        "without sprinklers [m²] (None: unlimited).",
    )
    sprinklerAreaFactor: tuple[Positive, Positive] = Field(
        description="With sprinklers the area is this many times: [one storey, more storeys]."
    )


class ElementRatings(_Row):
    """Required fire resistance [h] of the structural elements of a construction type."""

    frame: Hours = Field(ge=0, description="Columns, girders and beams (primary frame).")
    bearingExterior: Hours = Field(ge=0)
    bearingInterior: Hours = Field(ge=0)
    floor: Hours = Field(ge=0)
    roof: Hours = Field(ge=0)


class HeightRating(_Row):
    """Required fire resistance [h] of the structure up to a height of the top floor."""

    maxHeight: Positive | None = Field(default=None, description="[m]; None: above.")
    hours: Hours = Field(ge=0)


class StoreyRating(_Row):
    """Required rating [h] of an enclosure from this many storeys it connects."""

    minStoreys: int = Field(ge=0)
    hours: Hours = Field(ge=0)


class Ratings(_Group):
    """Where the required ratings come from: ``byType`` (construction type), else ``byHeight``,
    else (both None) the pack's ``fireResistance`` construction types."""

    byType: dict[str, ElementRatings] | None = None
    byHeight: list[HeightRating] | None = None
    exitEnclosures: list[StoreyRating] | None = Field(
        default=None, description="Exit stair enclosures by storeys connected."
    )
    shafts: list[StoreyRating] | None = None
    exitEnclosureHighRise: Hours | None = Field(
        default=None, description="Exit stair enclosures of a high-rise building [h]."
    )


SYSTEMS = ("sprinklers", "hydrant", "automaticAlarm", "manualAlarm")


class SystemRule(_Row):
    """A system the building needs when all the given conditions hold (an unset condition is
    not tested): one of the groups is present, it is high-rise, the highest occupied floor is
    above ``heightAbove``, it has more than ``storeysAbove`` storeys above the ground, a storey
    (fire area) is larger than ``areaAbove``, or the occupant load is at least
    ``occupantsFrom``."""

    system: Literal["sprinklers", "hydrant", "automaticAlarm", "manualAlarm"]
    groups: list[str] | None = None
    highRise: bool | None = None
    heightAbove: float | None = Field(default=None, ge=0)
    storeysAbove: int | None = Field(default=None, ge=0)
    areaAbove: float | None = Field(default=None, ge=0)
    occupantsFrom: int | None = Field(default=None, ge=0)
    text: str = Field(description="What the rule says, as the report prints it.")
    clause: str


class Access(_Group):
    """Fire-fighting access: the access road and the hydrant."""

    roadWidth: Positive | None = Field(default=None, description="Least clear width [m].")
    clearance: Positive | None = Field(default=None, description="Least headroom [m].")
    deadEndRoad: Positive | None = Field(
        default=None, description="A dead-end access road longer than this needs a turning area."
    )
    hydrantDistance: Pair | None = Field(
        default=None, description="Largest distance from a hydrant [m]."
    )


class FireSafetyTable(TableModel):
    """The life-safety checks: classification, required fire resistance, means of escape,
    compartments, active systems and fire-fighting access."""

    name: str = ""
    practice: bool = Field(
        default=False,
        description="True: the pack's codes give no fire regulation; every value is SAEngine "
        "practice after a national regulation, to be checked against the one in force.",
    )
    regulation: str = Field(
        default="",
        description="What governs the values, as the report prints it (e.g. the practice note).",
    )
    clauses: dict[str, str] = Field(
        default_factory=dict,
        description="Clause of each value: classification, construction, highRiseConstruction, "
        "highRise, limits, ratings, exitRatings, occupantLoad, exits, twoStairs, separation, "
        "travel, deadEnd, widthPerPerson, stairMin, doorMin, compartment, systems, access, "
        "hydrant.",
    )
    occupancies: dict[str, SafetyOccupancy]
    highRise: HighRise | None = Field(
        default=None, description="None: the pack's ``fire`` table's definition."
    )
    constructionTypes: dict[str, ConstructionType] | None = Field(
        default=None, description="None: the pack's ``fireResistance`` construction types."
    )
    highRiseTypes: list[str] | None = Field(
        default=None, description="Construction types a high-rise building may be of."
    )
    limits: Limits | None = None
    ratings: Ratings | None = None
    exits: list[ExitBand] | None = None
    twoStairs: TwoStairs | None = None
    separation: Pair | None = Field(
        default=None, description="Exits apart at least this share of the floor's diagonal."
    )
    systems: list[SystemRule] | None = Field(
        default=None,
        description="None: the systems the pack's ``fire`` table requires (the fire protection "
        "design's requirements).",
    )
    access: Access | None = None

    @model_validator(mode="after")
    def _checks(self) -> FireSafetyTable:
        _pair(self.separation, "separation")
        if self.exits:
            loads = [b.maxLoad for b in self.exits]
            if any(v is None for v in loads[:-1]):
                raise ValueError("exits: only the last band may be open (maxLoad null)")
        return self
