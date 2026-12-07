"""Any value of a project part, set and checked (issue #280): ``part.get`` and ``part.set``.

The forms of the app (Project Settings, Grids & Stories, BIM Additions, Materials, Object Types)
write their structural edits through ``part.set``, so the forms, the terminal and the assistant
share one code path: the part with the change is checked by its model (the one the project's
validation uses) before it is written, and a value the model refuses is refused with the
model's reason. The terminal and the assistant reach every field a form can edit this way,
besides the purpose-made actions (``settings.site``, ``combination.add``, ...), which remain the
better choice where they exist: they check more than the shape.

A ``path`` is a dotted path into the part (``site.zone``, ``combinations.2.D``; a number indexes
a list), or empty for the whole part."""

from __future__ import annotations

import copy
import importlib
from typing import Any, Literal

from pydantic import Field, ValidationError

from saengine.actions.catalogue._util import Params
from saengine.actions.errors import refuse
from saengine.actions.paths import PART_OF_PATH
from saengine.actions.registry import action
from saengine.actions.result import ActionResult
from saengine.actions.view import ProjectView

Part = Literal[
    "soil",
    "settings",
    "materials",
    "objects",
    "floorPlan",
    "loads",
    "bim",
    "mep",
    "substructure",
    "boq",
]

#: The model of each part, as the project's validation reads it (pipeline/validate.py,
#: project/diff.py); a part without one is checked as JSON only.
MODELS = {
    "soil": ("saengine.library.soil", "SoilReport"),
    "settings": ("saengine.library.settings", "ProjectSettings"),
    "materials": ("saengine.library.materials", "MaterialLibrary"),
    "objects": ("saengine.library.objects", "ObjectLibrary"),
    "floorPlan": ("saengine.library.floorplan", "FloorPlan"),
    "loads": ("saengine.library.line_loads", "MemberLoads"),
    "bim": ("saengine.library.bim", "BuildingModel"),
    "mep": ("saengine.library.mep", "MepModel"),
    "substructure": ("saengine.library.substructure", "Substructure"),
}

PATH_OF_PART = {part: path for path, part in PART_OF_PATH.items()}


def _steps(path: str) -> list[str | int]:
    out: list[str | int] = []
    for step in [s for s in path.replace("/", ".").split(".") if s != ""]:
        out.append(int(step) if step.lstrip("-").isdigit() else step)
    return out


def _walk(data: Any, steps: list[str | int], path: str) -> Any:
    here = data
    for step in steps:
        if isinstance(here, list) and isinstance(step, int) and -len(here) <= step < len(here):
            here = here[step]
        elif isinstance(here, dict) and str(step) in here:
            here = here[str(step)]
        else:
            refuse(f"There is no '{path}' in this part.", "path", path)
    return here


def _problems(part: str, data: Any) -> list[tuple[str, str, Any]]:
    """(where, why, value) of what the part's model does not accept in ``data``."""
    if not isinstance(data, dict):
        return [("value", "a part is a JSON object", None)]
    found = MODELS.get(part)
    if found is None:
        return []
    module, name = found
    model = getattr(importlib.import_module(module), name)
    try:
        model.model_validate(data)
    except ValidationError as error:
        return [
            (".".join(str(p) for p in e.get("loc", ())) or part, str(e.get("msg")), e.get("input"))
            for e in error.errors()
        ]
    return []


class PartGetParams(Params):
    part: Part = Field(description="The part: settings, floorPlan, bim, objects, materials, ...")
    path: str = Field(default="", description="Dotted path into the part; empty: all of it.")


@action(
    "part.get",
    summary="Read a value of a project part by its path (site.zone, combinations.0, ...).",
    params=PartGetParams,
    parts=(),
    kind="query",
    example={"part": "settings", "path": "site"},
)
def part_get(view: ProjectView, p: PartGetParams) -> ActionResult:
    data = view.read(PATH_OF_PART[p.part], None)
    if data is None:
        refuse(f"The project has no {p.part} yet.", "part", p.part)
    value = _walk(data, _steps(p.path), p.path)
    return ActionResult(message=f"{p.part}{'.' + p.path if p.path else ''}", data={"value": value})


class PartSetParams(Params):
    part: Part = Field(description="The part: settings, floorPlan, bim, objects, materials, ...")
    path: str = Field(
        default="",
        description="Dotted path of the value (site.zone, combinations.2.D); empty: the whole part.",
    )
    value: Any = Field(description="The new value (JSON); null removes a key of an object.")


@action(
    "part.set",
    summary="Set a value of a project part by its path, checked by the part's model (the forms "
    "write their edits this way); prefer a purpose-made action where there is one.",
    params=PartSetParams,
    parts=(
        "settings",
        "floorPlan",
        "bim",
        "objects",
        "materials",
        "soil",
        "mep",
        "substructure",
        "loads",
        "boq",
    ),
    kind="edit",
    example={"part": "settings", "path": "site.zone", "value": "2"},
)
def part_set(view: ProjectView, p: PartSetParams) -> ActionResult:
    path = PATH_OF_PART[p.part]
    steps = _steps(p.path)
    if not steps:
        data = copy.deepcopy(p.value)
    else:
        data = view.part(path, None)
        if data is None:
            refuse(f"The project has no {p.part} yet.", "part", p.part)
        parent = _walk(data, steps[:-1], p.path)
        last = steps[-1]
        if isinstance(parent, list):
            if not isinstance(last, int) or not -len(parent) <= last < len(parent):
                refuse(f"There is no '{p.path}' in this part.", "path", p.path)
            parent[last] = copy.deepcopy(p.value)
        elif isinstance(parent, dict):
            if p.value is None:
                parent.pop(str(last), None)
            else:
                parent[str(last)] = copy.deepcopy(p.value)
        else:
            refuse(f"'{p.path}' is not inside an object or a list.", "path", p.path)
    if not isinstance(data, dict):
        refuse("A part is a JSON object.", "value", None)
    problems = _problems(p.part, data)
    if problems:
        where, why, value = problems[0]
        refuse(f"{where}: {why}", where, value)
    view.put(path, data)  # the actions' own checks of the changed part follow (run.py)
    return ActionResult(message=f"{p.part}{'.' + p.path if p.path else ''} set.")
