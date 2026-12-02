"""Load combination actions (02 Project Settings ``combinations``, issue #280): the factored sums
of load cases the analysis forms and the design checks. A combination has a name and a factor
per load case: the built-in cases of :class:`saengine.library.settings.LoadCombination` (D, which
includes SD, L, Lr, WX, WY, EX, EY, T, ST, CS, F, H, FaX, FaY, S) and the project's own load
patterns (``patterns``, by id). Each combination is checked by that model, so its file is
written as the code pack's combinations are (the empty F and H factors worked out by the
model's rule)."""

from __future__ import annotations

from typing import Any

from pydantic import Field, ValidationError

from saengine.actions.catalogue._util import Params, fmt
from saengine.actions.errors import refuse
from saengine.actions.paths import SETTINGS
from saengine.actions.registry import action
from saengine.actions.result import ActionResult
from saengine.actions.view import ProjectView
from saengine.library.settings import LoadCombination

#: The built-in load cases a combination gives a factor (the model's factor fields).
CASES = tuple(n for n in LoadCombination.model_fields if n not in ("name", "patterns"))

FACTORS_HELP = (
    "Load case -> factor: the built-in cases "
    + ", ".join(CASES)
    + " (D includes SD) and the project's own load patterns by id."
)


def _combinations(settings: dict[str, Any]) -> list[dict[str, Any]]:
    return settings.setdefault("combinations", [])


def _pattern_ids(settings: dict[str, Any]) -> set[str]:
    return {str(p.get("id")) for p in settings.get("loadPatterns") or [] if isinstance(p, dict)}


def _find(settings: dict[str, Any], name: str) -> dict[str, Any]:
    for c in _combinations(settings):
        if c.get("name") == name:
            return c
    known = ", ".join(str(c.get("name")) for c in _combinations(settings)) or "none"
    refuse(f"There is no load combination '{name}' (the project's: {known}).", "name", name)
    raise AssertionError


def _apply(
    settings: dict[str, Any], combo: dict[str, Any], factors: dict[str, float | None]
) -> None:
    """``factors`` into ``combo``: a built-in case to its field, a pattern to ``patterns``; a
    null (or, for a pattern, 0) removes the factor."""
    patterns = _pattern_ids(settings)
    for case, value in factors.items():
        if case == "SD":
            refuse(
                "D includes the superimposed dead load SD: give its factor as D.", "factors", case
            )
        if case in CASES:
            if value is None:
                combo.pop(case, None)
            else:
                combo[case] = value
        elif case in patterns:
            own = dict(combo.get("patterns") or {})
            if value is None or value == 0:
                own.pop(case, None)
            else:
                own[case] = value
            combo["patterns"] = own
        else:
            refuse(
                f"'{case}' is not a load case: the built-in {', '.join(CASES)} or the "
                f"project's load patterns ({', '.join(sorted(patterns)) or 'none'}; "
                "load.pattern.add).",
                "factors",
                case,
            )


def _checked(combo: dict[str, Any]) -> dict[str, Any]:
    """``combo`` as the settings model reads and writes it, or refused with the model's reason."""
    try:
        model = LoadCombination.model_validate(combo)
    except ValidationError as error:
        first = error.errors()[0]
        refuse(
            f"The load combination is not valid: {first['msg'].removeprefix('Value error, ')}.",
            ".".join(str(x) for x in first["loc"]) or "factors",
            first.get("input") if not isinstance(first.get("input"), dict) else None,
        )
        raise
    return model.model_dump(mode="json", by_alias=True, exclude_none=True)


def _label(combo: dict[str, Any]) -> str:
    terms = [(k, combo.get(k)) for k in CASES] + list((combo.get("patterns") or {}).items())
    shown = [f"{fmt(v)}{k}" for k, v in terms if isinstance(v, int | float) and v]
    return " + ".join(shown).replace("+ -", "- ") or "no factors"


class CombinationAddParams(Params):
    name: str = Field(min_length=1, description='Its name, e.g. "1.2D+1.6L+0.5Lr".')
    factors: dict[str, float] = Field(min_length=1, description=FACTORS_HELP)


@action(
    "combination.add",
    summary="Add a load combination: a factor per load case (the built-in cases and the "
    "project's own load patterns).",
    params=CombinationAddParams,
    parts=("settings",),
    kind="edit",
    example={"name": "1.2D+1.6L+0.5Lr", "factors": {"D": 1.2, "L": 1.6, "Lr": 0.5}},
)
def combination_add(view: ProjectView, p: CombinationAddParams) -> ActionResult:
    settings = view.part(SETTINGS)
    combos = _combinations(settings)
    if any(c.get("name") == p.name for c in combos):
        refuse(f"There is a load combination '{p.name}' already (combination.set).", "name", p.name)
    combo: dict[str, Any] = {"name": p.name}
    _apply(settings, combo, dict(p.factors))
    if not any(v for k, v in combo.items() if k in CASES) and not combo.get("patterns"):
        refuse("Give the combination a factor that is not 0.", "factors", p.factors)
    combo = _checked(combo)
    combos.append(combo)
    view.put(SETTINGS, settings)
    return ActionResult(
        message=f"Load combination {p.name} added: {_label(combo)}.", created=[p.name]
    )


class CombinationSetParams(Params):
    name: str = Field(description="The combination to change.")
    newName: str | None = Field(default=None, min_length=1, description="Rename it.")
    factors: dict[str, float | None] | None = Field(
        default=None,
        description=FACTORS_HELP + " The cases not named keep their factors; null removes one.",
    )


@action(
    "combination.set",
    summary="Change a load combination: its factors (merged into what it has; null removes "
    "one) or its name.",
    params=CombinationSetParams,
    parts=("settings",),
    kind="edit",
    example={"name": "1.2D+1.6L+0.5Lr", "factors": {"Lr": None}},
)
def combination_set(view: ProjectView, p: CombinationSetParams) -> ActionResult:
    settings = view.part(SETTINGS)
    combo = _find(settings, p.name)
    if not p.factors and not p.newName:
        refuse("Give what to change (factors or newName).", "name", p.name)
    changed = dict(combo)
    if p.newName and p.newName != p.name:
        if any(c.get("name") == p.newName for c in _combinations(settings)):
            refuse(f"There is a load combination '{p.newName}' already.", "newName", p.newName)
        changed["name"] = p.newName
    warnings = []
    if p.factors:
        # F and H are the code pack's factors when set: they stay unless given (an empty one
        # is worked out from D and L by the model), and the engineer is told.
        kept = [
            f"{k} {changed[k]:g}"
            for k in ("F", "H")
            if changed.get(k) is not None and k not in p.factors
        ]
        if kept and any(k in p.factors for k in ("D", "L")):
            warnings.append(
                f"{', '.join(kept)} kept as they were; give F and H too if they should change "
                "with D and L (null: worked out from them)."
            )
        _apply(settings, changed, dict(p.factors))
    combo.clear()
    combo.update(_checked(changed))
    view.put(SETTINGS, settings)
    renamed = f" (now {p.newName})" if p.newName and p.newName != p.name else ""
    return ActionResult(
        message=f"Load combination {p.name}{renamed}: {_label(combo)}.", warnings=warnings
    )


class CombinationDeleteParams(Params):
    names: list[str] = Field(min_length=1, description="Names of the combinations to delete.")


@action(
    "combination.delete",
    summary="Delete load combinations by their names.",
    params=CombinationDeleteParams,
    parts=("settings",),
    kind="edit",
    example={"names": ["1.2D+1.6L+0.5Lr"]},
)
def combination_delete(view: ProjectView, p: CombinationDeleteParams) -> ActionResult:
    settings = view.part(SETTINGS)
    combos = _combinations(settings)
    have = {c.get("name") for c in combos}
    missing = [n for n in p.names if n not in have]
    if missing:
        refuse(f"There is no load combination {', '.join(missing)}.", "names", missing)
    settings["combinations"] = [c for c in combos if c.get("name") not in p.names]
    view.put(SETTINGS, settings)
    return ActionResult(message=f"Deleted load combinations {', '.join(p.names)}.")
