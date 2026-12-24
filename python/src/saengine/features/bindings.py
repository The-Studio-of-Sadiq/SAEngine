"""What the open model knows about a feature's inputs.

A feature's panel should not ask for what the project already holds: with a beam selected, its
width, f'c, clear cover, span and factored forces are in the floor plan, the object types, the
materials and the design run. :func:`bind` matches a feature's fields with those facts and
answers each value **with its source**, so the panel can show where a number came from and the
engineer can still type another.

The rules are strict on purpose, a wrong value filled in silently is worse than an empty one:

- a label has to match a rule whole ("Beam width b" is a beam's width, "Opening width" is not);
- a feature about something else (a footing, a base plate, a door) takes no section of the
  selected member (:data:`_FOREIGN`);
- forces come only from a design run that is current with the saved files, and an axial force
  and a moment asked for together are taken from the same check, so they act together.

Everything is read from the saved part files; nothing is written.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from saengine.features import Feature, FeatureContext, Field, _load_one

#: Millimetres, megapascals, kilonewtons and kilonewton metres are the facts' own units.
_FACTORS = {
    "mm": {"mm": 1.0, "cm": 0.1, "m": 0.001},
    "MPa": {"MPa": 1.0, "N/mm²": 1.0, "kPa": 1000.0},
    "kN": {"kN": 1.0, "N": 1000.0},
    "kN·m": {"kN·m": 1.0, "kNm": 1.0, "N·mm": 1e6},
    "": {"": 1.0, "nr": 1.0, "ea": 1.0, "-": 1.0},
}

#: Subjects that are not the selected member: such a feature takes no section or force of it.
_FOREIGN = re.compile(
    r"\b(footing|foundation|pile|pier|raft|mat|pedestal|base ?plate|plate|anchor|bolt|weld|"
    r"opening|door|window|room|shaft|duct|pipe|masonry|timber|wood|deck|stair|ramp|curtain|"
    r"mullion|facade|façade|cladding|truss|cable|tank|retaining|parapet|lintel|corbel|"
    r"bracket|column strip|topping|glazing|glass|panel|tile|sheet|viewport|new|purlin|girt|"
    r"connection|escalator|section cut|architectural|cold[- ]formed|joist|glulam|composite|"
    r"encased|channel|i[- ]section|plastic modulus|effective section|spray|add|shear key)s?\b",
    re.IGNORECASE,
)
_SECTION_PARTS = frozenset({"fem", "objects", "floorPlan", "bim", "materials", "settings"})


@dataclass(frozen=True)
class Fact:
    """A value of the model: in the unit of its kind, and where it is from."""

    value: float | str
    unit: str
    source: str


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


#: (label without its unit, the fact it asks for). The whole label has to match.
_SECTION_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (_rx(r"((beam|column|section|member|rib)( section)? )?(web )?width( b| bw| b_w)?"), "width"),
    (
        _rx(
            r"((beam|column|section|member)( section)? )?((overall )?depth( h)?|overall depth d)"
            r"|(beam|section|member) height h"
        ),
        "depth",
    ),
    (_rx(r"(slab|wall|shell|element) thickness( h| t| tw)?"), "thickness"),
    (
        _rx(r"(unconfined )?concrete( (cylinder |compressive )?strength)? f['′]c|f['′]c"),
        "fc",
    ),
    (
        _rx(
            r"(re)?bar (yield )?(strength )?fy|rebar yield( strength)? fy"
            r"|(main|longitudinal) (re)?bar (yield )?fy"
        ),
        "fyBar",
    ),
    (_rx(r"(structural )?steel yield( strength)? fy"), "fySteel"),
    (_rx(r"clear cover( cc)?|(concrete )?cover"), "cover"),
    (_rx(r"(main|longitudinal) (re)?bar (diameter|db)( db)?"), "barDia"),
    (_rx(r"(tie|stirrup|link|transverse)( bar)? diameter( db| dbt)?"), "tieDia"),
    (_rx(r"(tie|stirrup|link) spacing( s)?"), "tieSpacing"),
    (_rx(r"(beam|member) span l|(beam|member) length( l)?"), "length"),
)
_FORCE_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (_rx(r"(factored |design |ultimate )(bending )?moment( m_?u)?"), "Mu"),
    (_rx(r"(factored |design |ultimate )(beam )?shear( (force|demand))?( v_?u)?"), "Vu"),
    (
        _rx(
            r"(factored |design |ultimate )(axial (load|force|compression)|compression)"
            r"( [pn]_?u)?"
        ),
        "Pu",
    ),
)
_BUILDING_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (_rx(r"building height( h)?"), "buildingHeight"),
    (_rx(r"(number of )?storeys|storey count"), "storeys"),
)
_ID_NOUNS = {
    "columns": ("column",),
    "beams": ("beam", "girder"),
    "walls": ("wall",),
    "slabs": ("slab", "panel"),
    "footings": ("footing", "foundation"),
}


def _split_label(field: Field) -> tuple[str, str]:
    """The label without its unit, and the unit (of the field, or in the label's brackets)."""
    label = field.label.strip()
    unit = field.unit or ""
    while (found := re.search(r"\s*\[([^\]]*)\]\s*$", label)) is not None:
        unit = unit or found.group(1)
        label = label[: found.start()]
    return label.strip(), unit.strip()


def _convert(fact: Fact, unit: str) -> float | None:
    """The fact in the field's unit; None when the field asks for another kind of quantity."""
    factor = _FACTORS.get(fact.unit, {}).get(unit)
    if factor is None or isinstance(fact.value, str):
        return None
    return round(float(fact.value) * factor, 4)


# ─────────────────────────────── the model's facts ───────────────────────────────


def _by_id(document: Any, key: str) -> dict[str, dict[str, Any]]:
    items = document.get(key) if isinstance(document, dict) else None
    return {str(i["id"]): i for i in items or [] if isinstance(i, dict) and "id" in i}


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def _find(plan: dict[str, Any], member_id: str) -> tuple[str, dict[str, Any]] | None:
    for group in _ID_NOUNS:
        for member in plan.get(group) or []:
            if isinstance(member, dict) and member.get("id") == member_id:
                return group, member
    return None


def _member_length(plan: dict[str, Any], member: dict[str, Any]) -> float | None:
    """Centre to centre of its grid points, or the rise of a column or wall [mm]."""
    from saengine.actions.catalogue._plan import where

    try:
        if "start" in member and "base" not in member:
            return math.dist(where(plan, member["start"]), where(plan, member["end"]))
        levels = {s["id"]: float(s["elevation"]) for s in plan.get("stories") or []}
        if "base" in member and "top" in member:
            return levels[member["top"]] - levels[member["base"]]
    except (KeyError, TypeError, ValueError):
        pass
    return None


def _section_facts(ctx: FeatureContext, member: dict[str, Any], facts: dict[str, Fact]) -> None:
    kind = _by_id(ctx.raw("objects"), "objects").get(str(member.get("type")))
    if kind is None:
        return
    source = f"type {kind['id']}"

    def put(key: str, value: Any, unit: str = "mm", where: str = source) -> None:
        number = _num(value)
        if number is not None and number > 0:
            facts[key] = Fact(number, unit, where)

    profile = kind.get("profile") or {}
    # Only a rectangle has one width and one depth; a flanged section's differ by the check.
    if profile.get("shape") == "rectangle":
        put("width", profile.get("xDim"))
        put("depth", profile.get("yDim"))
    put("thickness", kind.get("thickness"))

    materials = _by_id(ctx.raw("materials"), "materials")
    material = materials.get(str(kind.get("material"))) or {}
    put("fc", (material.get("concrete") or {}).get("fc"), "MPa", f"material {material.get('id')}")
    put("fySteel", (material.get("steel") or {}).get("fy"), "MPa", f"material {material.get('id')}")

    bars = kind.get("reinforcement") or {}
    put("cover", bars.get("cover"))
    rebar = materials.get(str(bars.get("material"))) or {}
    fy = next(
        (v["fy"] for v in rebar.values() if isinstance(v, dict) and _num(v.get("fy"))),
        None,
    )
    put("fyBar", fy, "MPa", f"material {rebar.get('id')}")
    main = [b for b in bars.get("longitudinal") or [] if isinstance(b, dict)]
    if len({b.get("dia") for b in main}) == 1:  # several sizes: the engineer chooses
        put("barDia", main[0].get("dia"))
    ties = bars.get("transverse") or {}
    put("tieDia", ties.get("dia"))
    put("tieSpacing", ties.get("spacing"))


def _design_element(root: Path, member_id: str) -> tuple[dict[str, Any] | None, str | None]:
    """The member's checks of the design run while it is current, or why there are none."""
    from saengine.pipeline import design_mode

    model = root / "08 FEM" / "model.osmodel"
    folder = root / "08 FEM" / "model.results"
    if not (folder / design_mode.REPORT_FILE).is_file():
        return None, "No design run yet: forces are not filled in. Run the analysis and design."
    try:
        report = design_mode.kept_report(folder, model)
    except Exception:  # noqa: BLE001 - an unreadable run gives no forces, never an error here
        report = None
    if report is None:
        return None, (
            "The design run is older than the model: its forces are not filled in. "
            "Run the analysis and design again."
        )
    for element in report.get("elements") or []:
        if isinstance(element, dict) and element.get("id") == member_id:
            return element, None
    return None, f"The design run has no checks of {member_id}."


_PU = re.compile(r"\bPu = (-?\d+(?:\.\d+)?) kN\b")


def _force_facts(element: dict[str, Any], with_axial: bool, facts: dict[str, Fact]) -> None:
    """The governing factored forces. ``with_axial``: the feature asks for an axial force and a
    moment, which are then the pair of one check, not two maxima that never act together."""
    checks = [c for c in element.get("checks") or [] if isinstance(c, dict)]

    def largest(name: re.Pattern[str], unit: str) -> dict[str, Any] | None:
        found = [
            c
            for c in checks
            if c.get("unit") == unit and name.match(str(c.get("name"))) and _num(c.get("demand"))
        ]
        return max(found, key=lambda c: abs(c["demand"]), default=None)

    def put(key: str, check: dict[str, Any] | None, unit: str) -> None:
        if check is not None:
            source = (
                f"design run, {check['name'].lower()}, {check.get('combination') or 'envelope'}"
            )
            facts[key] = Fact(abs(check["demand"]), unit, source)

    put("Vu", largest(_rx(r"shear\b"), "kN"), "kN")
    biaxial = largest(_rx(r"axial force and .*bending"), "kN·m")
    flexure = largest(_rx(r"flexure\b"), "kN·m")
    put("Mu", biaxial or flexure, "kN·m")
    put("Pu", largest(_rx(r"axial compression"), "kN"), "kN")
    if with_axial and biaxial is not None:
        facts.pop("Pu", None)
        pair = _PU.search(str(biaxial.get("note") or ""))
        if pair is None:
            facts.pop("Mu", None)
        elif float(pair.group(1)) >= 0:
            facts["Pu"] = Fact(float(pair.group(1)), "kN", facts["Mu"].source)
        else:
            facts.pop("Mu", None)


def _building_facts(plan: dict[str, Any], facts: dict[str, Fact]) -> None:
    levels = sorted(
        float(s["elevation"])
        for s in plan.get("stories") or []
        if isinstance(s, dict) and _num(s.get("elevation")) is not None
    )
    if len(levels) > 1:
        facts["buildingHeight"] = Fact(levels[-1] - levels[0], "mm", "floor plan storeys")
        facts["storeys"] = Fact(len(levels) - 1, "", "floor plan storeys")


# ─────────────────────────────── matching the fields ───────────────────────────────


def _match(label: str, rules: tuple[tuple[re.Pattern[str], str], ...]) -> str | None:
    return next((fact for pattern, fact in rules if pattern.fullmatch(label)), None)


def _takes_id(field: Field, group: str) -> bool:
    """Whether a text field takes the selected member's id: any member's, or one of its kind."""
    if field.type != "text" or not re.fullmatch(
        r"(member|element|beam|column|wall|slab)Ids?", field.key
    ):
        return False
    words = f"{field.key} {field.label}".lower()
    if re.search(r"blank.*(all|overall)|\bomit\b|component", words):
        return False  # empty means every member there: an id would narrow it unasked
    return _names(words, group)


def _takes_type(field: Field) -> bool:
    return field.type == "text" and field.key == "typeId" and field.label == "Object type"


def _names(words: str, group: str) -> bool:
    """Whether the words name no kind of member, or this one."""
    named = {g for g, nouns in _ID_NOUNS.items() if any(re.search(rf"\b{n}", words) for n in nouns)}
    return not named or group in named


def _wants(feature: Feature, rules: tuple[tuple[re.Pattern[str], str], ...]) -> set[str]:
    return {
        fact
        for f in feature.fields
        if f.type == "number" and (fact := _match(_split_label(f)[0], rules))
    }


def _about(feature: Feature, group: str) -> bool:
    """Whether the feature can be about a member of ``group`` (its title names no other)."""
    if feature.part not in _SECTION_PARTS or _FOREIGN.search(feature.title):
        return False
    return _names(feature.title.lower(), group)


def bind_feature(
    feature: Feature, ctx: FeatureContext, selection: dict[str, Any] | None
) -> dict[str, Any]:
    """The values of ``feature``'s fields the project knows: ``{values, sources, subject,
    notes, usesSelection}``. ``selection``: the app's model selection ({kind, group, id})."""
    values: dict[str, Any] = {}
    sources: dict[str, str] = {}
    notes: list[str] = []
    subject: dict[str, Any] | None = None
    plan = ctx.raw("floorPlan") or {}
    facts: dict[str, Fact] = {}
    if feature.part == "fem":  # elsewhere a storey count is a choice (a shaft's, a copy's)
        _building_facts(plan, facts)

    section = _wants(feature, _SECTION_RULES)
    forces = _wants(feature, _FORCE_RULES)
    takes_id = any(
        _takes_type(f) or any(_takes_id(f, g) for g in _ID_NOUNS) for f in feature.fields
    )
    takes_section = bool(section or forces) and any(_about(feature, g) for g in _ID_NOUNS)
    story: str | None = None
    group = ""

    kind = (selection or {}).get("kind")
    if kind == "story":
        story = str((selection or {}).get("id"))
    elif kind == "member":
        found = _find(plan, str((selection or {}).get("id")))
        if found is not None:
            group, member = found
            story = member.get("story") or member.get("top")
            subject = {
                "id": member["id"],
                "group": group,
                "type": member.get("type"),
                "story": story,
            }
            if _about(feature, group):
                _section_facts(ctx, member, facts)
                length = _member_length(plan, member)
                if length:
                    facts["length"] = Fact(length, "mm", f"{member['id']} in the floor plan")
                if forces and ctx.root is not None:
                    element, why = _design_element(ctx.root, str(member["id"]))
                    if element is not None:
                        _force_facts(element, {"Pu", "Mu"} <= forces, facts)
                    elif why:
                        notes.append(why)

    def fill(field: Field, value: Any, source: str) -> None:
        values[field.key] = value
        sources[field.key] = source

    rules: list[tuple[re.Pattern[str], str]] = list(_BUILDING_RULES)
    if subject is not None and _about(feature, group):
        rules += [*_SECTION_RULES, *_FORCE_RULES]
    for field in feature.fields:
        if field.type == "number":
            label, unit = _split_label(field)
            known = _match(label, tuple(rules)) if _names(label.lower(), group) else None
            fact = facts.get(known or "")
            value = _convert(fact, unit) if fact is not None else None
            if (
                fact is not None
                and value is not None
                and (field.min is None or value >= field.min)
                and (field.max is None or value <= field.max)
            ):
                fill(field, value, fact.source)
        elif subject is not None and subject["type"] and _takes_type(field):
            fill(field, subject["type"], f"the type of {subject['id']}")
        elif subject is not None and _takes_id(field, group):
            fill(field, subject["id"], "the selection")
        elif (
            story
            and field.type == "text"
            and re.fullmatch(r"(story|storey)(Id)?", field.key)
            and not re.search(r"blank|target|new|prefix|hide", field.label, re.IGNORECASE)
        ):
            fill(field, story, "the selection")
    return {
        "values": values,
        "sources": sources,
        "subject": subject,
        "notes": notes,
        "usesSelection": takes_id or takes_section,
    }


_WRITES = re.compile(
    r"^_?(write|save|export|store|append_to|unlink|rmtree|mkdir|makedirs|copy2?$|copyfile|copytree|"
    r"ZipFile|to_csv|to_excel|run_actions?$|put$|open$|Popen|check_call|check_output|system$)"
)


def writes(function: Callable[..., Any]) -> bool:
    """Whether running a feature may write files (or start a program), read from its code and
    the engine functions it calls. The app runs a feature that only reads when its window opens
    and whenever the selection changes; one that may write waits for the Run button. It errs
    towards "may write"."""
    seen: set[int] = set()
    waiting: list[Any] = [function]
    while waiting:
        fn = waiting.pop()
        code = getattr(fn, "__code__", None)
        if code is None or id(code) in seen:
            continue
        seen.add(id(code))
        codes = [code]
        for c in codes:
            codes += [k for k in c.co_consts if hasattr(k, "co_names")]
            for name in c.co_names:
                if _WRITES.match(name):
                    return True
                found = fn.__globals__.get(name)
                if str(getattr(found, "__module__", "")).startswith("saengine.features"):
                    waiting.append(found)
        # A linked button runs its owner's function, held in its closure.
        for cell in fn.__closure__ or ():
            held = cell.cell_contents
            waiting.append(getattr(held, "run", held))
    return False


def bind(
    feature_id: str, project_root: str | None, selection: dict[str, Any] | None = None
) -> dict[str, Any]:
    """:func:`bind_feature` by id (``features/context``)."""
    feature = _load_one(feature_id)
    if feature is None:
        return {"values": {}, "sources": {}, "subject": None, "notes": [], "usesSelection": False}
    return {
        **bind_feature(feature, FeatureContext(project_root), selection),
        "writes": writes(feature.run),
    }


def locate(project_root: str | None, ids: list[str]) -> dict[str, str] | None:
    """The first of ``ids`` that is a member of the floor plan, for a result row's selection."""
    plan = FeatureContext(project_root).raw("floorPlan") or {}
    for word in ids:
        found = _find(plan, word)
        if found is not None:
            return {"group": found[0], "id": word}
    return None


def coverage(
    describe: Callable[[], list[dict[str, Any]]], ctx: FeatureContext, selections: list[dict]
) -> dict[str, dict[str, Any]]:
    """What each feature takes from the model for some selections, for tests and reviews."""
    from saengine.features import REGISTRY

    out: dict[str, dict[str, Any]] = {}
    for item in describe():
        for selection in selections:
            bound = bind_feature(REGISTRY[item["id"]], ctx, selection)
            if bound["values"]:
                out.setdefault(item["id"], {})[str(selection.get("id"))] = bound
    return out
