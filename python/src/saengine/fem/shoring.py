"""T17: construction loads and shoring of the floors of a multistorey concrete building.

The floors are cast one after another on shores; the shores of the lowest shored floor are
stripped (and that floor reshored, when the scheme has reshores) before the next floor is cast,
and the lowest reshores are taken out. While shores and reshores join a floor to the ones below
them, a load put on the stack is shared between its hardened floors; where the stack reaches the
ground, the ground takes it. The method is the simplified one of Grundy and Kabaila (1963),
ACI 347.2R: the shores are rigid against the floors' bending, the floors joined by them deflect
alike and share a load increment in proportion to their flexural stiffness (equal floors, or E
at each floor's age by the pack's strength gain); a reshore goes in snug, carrying nothing,
and takes only what is added afterwards. The shore force under a floor is the equilibrium of
the loads on the floors it holds less what those floors carry. Each operation:

- **cast** floor k: its forms and shores go up on the floor below (or the ground), then the
  fresh slab D, the forms F and the construction live load Lc land on the stack; the live load
  is taken off once the floor is cast;
- **strip** floor j: its shores and forms come out; the shore force S below it no longer pushes
  up on the floors above (they share +S, the forms' weight leaves them) nor down on the floor
  below (its stack sheds S); reshores, when the scheme has them, go in snug;
- **remove reshores** below floor j: the same without forms.

Every floor at every stage is checked under the pack's factored combinations of the dead load
it carries (slab, forms) and the construction live load, against its strength at its age: the
28-day factored load it can carry in flexure scales as (1 - k q / r) / (1 - k q) (stress block,
q = ρ fy / f'c the slab's mechanical reinforcement ratio) and in shear as r^e, with r = f'c(t) /
f'c by the pack's strength gain (:func:`saengine.fem.concrete_time.strength_share`); the shores'
loads (unfactored, per shore from its tributary area) against their safe working load; a shore
in tension (separating) is flagged.

The pack's ``concreteTime.shoring`` table (:class:`saengine.codes.tables.Shoring`) gives the
construction live load, the forms' weight, the combinations, k and e; no table: not covered.

Units: kPa (kN/m²), days, kN, m².
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from saengine.fem import concrete_time

DEAD, LIVE = 0, 1


class NotCovered(ValueError):
    """The code pack in force gives no construction loads and shoring."""


def rules() -> Any | None:
    """The pack's shoring rules; None when the pack in force has none."""
    found = concrete_time.table()
    return getattr(found, "shoring", None) if found is not None else None


def required_rules() -> Any:
    found = rules()
    if found is None:
        raise NotCovered("the code pack in force does not cover construction loads and shoring")
    return found


def construction_live(rule: Any, slab: float) -> float:
    """The pack's construction live load [kPa] on a floor of fresh slab weight ``slab``."""
    live = rule.live
    if live.value is not None:
        return float(live.value)
    value = float(live.shareOfSlab) * slab
    if live.min is not None:
        value = max(value, float(live.min))
    if live.max is not None:
        value = min(value, float(live.max))
    return value


@dataclass
class Scheme:
    """A floor-by-floor construction: ``floors`` cast every ``cycle`` days on ``shored`` levels
    of shores and ``reshored`` levels of reshores; the fresh slab ``slab`` [kPa], the forms
    ``formwork`` and the construction live load ``live`` (None: the pack's); ``stiffness``
    "equal" (Grundy and Kabaila) or "age" (E at each floor's age); ``fc`` [MPa] for the
    modulus at an age."""

    floors: int
    cycle: float
    shored: int
    reshored: int
    slab: float
    formwork: float | None = None
    live: float | None = None
    stiffness: str = "equal"
    fc: float = 30.0

    def validate(self) -> None:
        if self.floors < 1:
            raise ValueError("at least one floor")
        if self.cycle <= 0:
            raise ValueError("the cycle must be longer than 0 days")
        if self.shored < 1:
            raise ValueError("at least one level of shores")
        if self.reshored < 0:
            raise ValueError("reshored levels cannot be negative")
        if self.slab <= 0:
            raise ValueError("the slab's weight must be positive")
        if self.stiffness not in ("equal", "age"):
            raise ValueError(f"unknown stiffness '{self.stiffness}'")


@dataclass
class Capacity:
    """A floor's strength as the factored uniform load it carries at 28 days [kPa] in flexure
    and in shear (None: not checked), its mechanical reinforcement ratio q = ρ fy / f'c, and the
    shores' and reshores' safe working loads [kN] and tributary areas [m²] (None: not checked)."""

    flexure: float | None = None
    shear: float | None = None
    mechanical: float = 0.1
    shore_load: float | None = None
    shore_area: float | None = None
    reshore_load: float | None = None
    reshore_area: float | None = None


@dataclass
class Stage:
    """The state after one operation: the load each floor carries ``slab`` (floor -> (dead,
    live) [kPa]) and each level's shore force ``shores`` (floor above it -> (kind, dead, live)
    [kPa])."""

    index: int
    day: float
    operation: str
    floor: int
    slab: dict[int, tuple[float, float]]
    ages: dict[int, float]
    shores: dict[int, tuple[str, float, float]]


@dataclass
class Sequence:
    stages: list[Stage] = field(default_factory=list)
    dead: float = 0.0  # the slab's own weight D [kPa], for the ratios
    formwork: float = 0.0
    live: float = 0.0


class _State:
    def __init__(self, scheme: Scheme, formwork: float, live: float) -> None:
        self.s = scheme
        n = scheme.floors
        self.formwork, self.live = formwork, live
        self.slab = np.zeros((n + 2, 2))
        self.cast_day: dict[int, float] = {}
        self.support: dict[int, str] = {}  # floor -> "shore" | "reshore" (what is under it)
        self.forms: set[int] = set()
        self.live_on: set[int] = set()
        self.day = 0.0

    # The loads standing on a floor: its slab (and forms) and the live load on it.
    def load(self, k: int) -> np.ndarray:
        if k not in self.cast_day:
            return np.zeros(2)
        dead = self.s.slab + (self.formwork if k in self.forms else 0.0)
        return np.array([dead, self.live if k in self.live_on else 0.0])

    def age(self, k: int) -> float:
        return self.day - self.cast_day[k] if k in self.cast_day else -1.0

    def chain(self, k: int) -> tuple[list[int], bool]:
        """The floors joined to ``k`` by shores and reshores, and whether they reach the
        ground."""
        low = k
        while low in self.support and low - 1 >= 1:
            low -= 1
        grounded = low in self.support and low == 1
        high = k
        while high + 1 in self.support:
            high += 1
        return list(range(low, high + 1)), grounded

    def weight(self, k: int) -> float:
        age = self.age(k)
        if age <= 0:
            return 0.0
        if self.s.stiffness == "equal":
            return 1.0
        return concrete_time.modulus_ratio(age, self.s.fc)

    def share(self, k: int, force: np.ndarray, what: str) -> None:
        """Put ``force`` (dead, live) [kPa] on the stack of floor ``k``."""
        floors, grounded = self.chain(k)
        if grounded or not np.any(force):
            return
        weights = np.array([self.weight(i) for i in floors])
        total = float(weights.sum())
        if total <= 0:
            raise ValueError(
                f"{what}: no hardened floor carries the load (the shores reach no hardened "
                "floor nor the ground); strip later or add shored levels"
            )
        for i, w in zip(floors, weights, strict=True):
            self.slab[i] += force * (w / total)

    def shore_force(self, j: int) -> np.ndarray:
        """The force [kPa] in the shores (or reshores) under floor ``j``: what the floors they
        hold carry less what their own slabs take."""
        if j not in self.support:
            return np.zeros(2)
        total = np.zeros(2)
        k = j
        while True:
            total += self.load(k) - self.slab[k]
            if k + 1 in self.support:
                k += 1
            else:
                break
        return total

    def snapshot(self, index: int, operation: str, floor: int) -> Stage:
        return Stage(
            index,
            self.day,
            operation,
            floor,
            {k: (float(self.slab[k][0]), float(self.slab[k][1])) for k in sorted(self.cast_day)},
            {k: self.age(k) for k in sorted(self.cast_day)},
            {
                j: (kind, *(float(v) for v in self.shore_force(j)))
                for j, kind in sorted(self.support.items())
            },
        )


def sequence(scheme: Scheme, rule: Any | None = None) -> Sequence:
    """The stages of ``scheme`` (see the module), with the pack's loads where the scheme gives
    none."""
    scheme.validate()
    rule = rule if rule is not None else required_rules()
    formwork = float(rule.formwork) if scheme.formwork is None else float(scheme.formwork)
    live = construction_live(rule, scheme.slab) if scheme.live is None else float(scheme.live)
    st = _State(scheme, formwork, live)
    out = Sequence(dead=scheme.slab, formwork=formwork, live=live)

    def record(operation: str, floor: int) -> None:
        out.stages.append(st.snapshot(len(out.stages) + 1, operation, floor))

    def strip(j: int, kind: str) -> None:
        force = st.shore_force(j)
        del st.support[j]
        st.share(j, force, f"stripping floor {j}")
        if j - 1 >= 1:
            st.share(j - 1, -force, f"stripping floor {j}")
        if kind == "shore" and j in st.forms:
            st.forms.discard(j)
            st.share(j, np.array([-formwork, 0.0]), f"stripping floor {j}")

    k = 0
    while True:
        k += 1
        st.day = (k - 1) * scheme.cycle
        lowest_reshore = k - scheme.shored - scheme.reshored
        if scheme.reshored and lowest_reshore >= 1 and st.support.get(lowest_reshore) == "reshore":
            strip(lowest_reshore, "reshore")
            record("remove reshores", lowest_reshore)
        lowest_shore = k - scheme.shored
        if lowest_shore >= 1 and st.support.get(lowest_shore) == "shore":
            strip(lowest_shore, "shore")
            if scheme.reshored:
                st.support[lowest_shore] = "reshore"
                record("strip and reshore", lowest_shore)
            else:
                record("strip", lowest_shore)
        if k <= scheme.floors:
            st.cast_day[k] = st.day
            st.support[k] = "shore"
            st.forms.add(k)
            st.live_on.add(k)
            st.share(k, np.array([scheme.slab + formwork, live]), f"casting floor {k}")
            record("cast", k)
            st.live_on.discard(k)
            st.share(k, np.array([0.0, -live]), f"casting floor {k}")
        elif not st.support:
            break
        if k > scheme.floors + scheme.shored + scheme.reshored + 1:  # pragma: no cover
            break
    return out


# ───────────────────────────────────────── checks ─────────────────────────────────────────


def strength_ratio(age: float) -> float:
    """f'c(t) / f'c by the pack's strength gain (1 from 28 days on)."""
    return 1.0 if age >= 28 else concrete_time.strength_share(age)


def flexure_share(r: float, mechanical: float, k: float) -> float:
    """The young slab's flexural strength over its 28-day strength."""
    full = 1.0 - k * mechanical
    if r <= 0 or full <= 0:
        return 0.0
    return max(0.0, (1.0 - k * mechanical / r) / full)


def factored(rule: Any, dead: float, live: float) -> tuple[float, str]:
    """The largest factored load of the pack's combinations and its name."""
    best = max(rule.combinations, key=lambda c: c.dead * dead + c.live * live)
    return best.dead * dead + best.live * live, best.name


def _ratio(demand: float, capacity: float) -> float:
    if capacity > 0:
        return demand / capacity
    return 0.0 if demand <= 0 else math.inf


def check(seq: Sequence, capacity: Capacity, rule: Any | None = None) -> dict[str, Any]:
    """The checks of every floor and shore level over the stages of ``seq``."""
    rule = rule if rule is not None else required_rules()
    k_block, e_shear = float(rule.flexureBlock), float(rule.shearExponent)
    floors: dict[int, dict[str, Any]] = {}
    peaks: dict[int, float] = {}
    shores: dict[int, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    for stage in seq.stages:
        for f, (dead, live) in stage.slab.items():
            age = stage.ages[f]
            if age <= 0 or (dead <= 0 and live <= 0):
                continue
            w_u, combo = factored(rule, dead, live)
            r = strength_ratio(age)
            entry = {
                "stage": stage.index,
                "day": stage.day,
                "operation": f"{stage.operation} {stage.floor}",
                "floor": f,
                "age": age,
                "ratio": dead / seq.dead if seq.dead else 0.0,
                "dead": dead,
                "live": live,
                "factored": w_u,
                "combination": combo,
                "strength": r,
            }
            if capacity.flexure:
                cap = capacity.flexure * flexure_share(r, capacity.mechanical, k_block)
                entry["flexureCapacity"] = cap
                entry["flexure"] = _ratio(w_u, cap)
            if capacity.shear:
                cap = capacity.shear * r**e_shear
                entry["shearCapacity"] = cap
                entry["shear"] = _ratio(w_u, cap)
            entry["utilisation"] = max(entry.get("flexure", 0.0), entry.get("shear", 0.0))
            rows.append(entry)
            worst = floors.get(f)
            if (
                worst is None
                or entry["utilisation"] > worst["utilisation"]
                or (
                    entry["utilisation"] == worst["utilisation"] and entry["ratio"] > worst["ratio"]
                )
            ):
                floors[f] = entry
            peaks[f] = max(peaks.get(f, 0.0), entry["ratio"])
        for j, (kind, dead, live) in stage.shores.items():
            force = dead + live
            if kind == "shore":
                swl, area = capacity.shore_load, capacity.shore_area
            else:
                swl = capacity.reshore_load or capacity.shore_load
                area = capacity.reshore_area or capacity.shore_area
            per = force * area if area else None
            u = _ratio(per, swl) if per is not None and swl else None
            item = {
                "stage": stage.index,
                "day": stage.day,
                "operation": f"{stage.operation} {stage.floor}",
                "level": j,
                "kind": kind,
                "force": force,
                "ratio": force / seq.dead if seq.dead else 0.0,
                "perShore": per,
                "capacity": swl,
                "utilisation": u,
                "tension": force < -1e-9,
            }
            worst = shores.get(j)
            key = u if u is not None else item["force"]
            have = (
                (worst["utilisation"] if worst["utilisation"] is not None else worst["force"])
                if worst
                else None
            )
            if worst is None or key > have:
                shores[j] = item
            if item["tension"]:
                shores[j]["tension"] = True
    governing = max(rows, key=lambda r: r["utilisation"], default=None)
    floor_rows = [{**floors[f], "peakRatio": peaks[f]} for f in sorted(floors)]
    shore_rows = [shores[j] for j in sorted(shores)]
    checks = []
    for r in floor_rows:
        for key, name in (("flexure", "flexure"), ("shear", "shear")):
            if key in r:
                checks.append(
                    {
                        "name": f"Floor {r['floor']} {name} at stage {r['stage']}",
                        "utilisation": r[key],
                        "ok": r[key] <= 1.0,
                    }
                )
    for r in shore_rows:
        if r["utilisation"] is not None:
            checks.append(
                {
                    "name": f"{r['kind'].capitalize()}s under floor {r['level']}",
                    "utilisation": r["utilisation"],
                    "ok": r["utilisation"] <= 1.0,
                }
            )
        if r["tension"]:
            checks.append(
                {
                    "name": f"Shores under floor {r['level']} in tension",
                    "utilisation": None,
                    "ok": False,
                }
            )
    peak = max((r["peakRatio"] for r in floor_rows), default=0.0)
    return {
        "rows": rows,
        "floors": floor_rows,
        "shores": shore_rows,
        "checks": checks,
        "governing": governing,
        "peakRatio": peak,
        "utilisation": max((c["utilisation"] or 0.0 for c in checks), default=0.0),
        "ok": all(c["ok"] for c in checks),
    }
