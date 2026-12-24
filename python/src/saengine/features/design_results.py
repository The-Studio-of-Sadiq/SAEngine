"""The design checks every design window reads: one source, the design run's own report.

:func:`members` answers the checked members of the current design run (Run All and the Design
window keep it as ``design-report.json``; when the model changed since, the checks are worked
out again and kept). A window never shows a stand-in row: with nothing checked it says so
(:class:`~saengine.features.FeatureInputError`), because an empty table that reads "OK" is
taken for a pass.
"""

from __future__ import annotations

import math
import re
from typing import Any

from saengine.features import FeatureContext, FeatureInputError, result, table
from saengine.features.fem_common import require_results

#: Rows a window lists at most; the note says how many there are.
MAX_ROWS = 2000

CHECK_COLUMNS = [
    ("member", "Member"),
    ("type", "Type"),
    ("check", "Check"),
    ("demand", "Demand"),
    ("capacity", "Capacity"),
    ("unit", "Unit"),
    ("utilisation", "Utilisation"),
    ("status", "Status"),
    ("combination", "Combination"),
    ("note", "Basis"),
]


def _ratio(value: Any) -> float:
    """A utilisation; the report keeps an infinite one (no capacity at all) as null."""
    return float(value) if isinstance(value, int | float) else math.inf


def members(ctx: FeatureContext) -> list[dict[str, Any]]:
    """The checked elements of the design run: the report's own, with ``member`` (the id),
    ``utilisation`` as a number and ``governingCheck`` as the check itself."""
    from saengine.pipeline import design_mode

    out_dir, model_path = require_results(ctx)
    report = design_mode.kept_report(out_dir, model_path) or design_mode.report(out_dir, model_path)
    found = []
    for element in (report or {}).get("elements") or []:
        checks = [
            {**c, "utilisation": _ratio(c.get("utilisation")), "ok": bool(c.get("ok"))}
            for c in element.get("checks") or []
        ]
        governing = element.get("governingCheck")
        if not isinstance(governing, dict):
            governing = next((c for c in checks if c.get("name") == governing), None)
        found.append(
            {
                **element,
                "member": str(element.get("id") or ""),
                "checks": checks,
                "governingCheck": governing
                or max(checks, key=lambda c: c["utilisation"], default={}),
                "utilisation": _ratio(element.get("utilisation")),
                "ok": bool(element.get("ok")),
            }
        )
    if not found:
        raise FeatureInputError(
            "The design run checked no members. Give the object types their reinforcement or "
            "sections, then run the analysis and design."
        )
    return found


def one_member(ctx: FeatureContext, member_id: str) -> dict[str, Any]:
    """The checked member of that id, or the most utilised one when it is blank."""
    checked = members(ctx)
    wanted = member_id.strip()
    if not wanted:
        return max(checked, key=lambda m: m["utilisation"])
    for m in checked:
        if m["member"] == wanted:
            return m
    raise FeatureInputError(f"The design run has no checks of {wanted}.")


def status(check: dict[str, Any]) -> str:
    """OK, Fail, or Info for a check that is reported without failing the member."""
    if check.get("ok"):
        return "OK"
    return "Info" if check.get("flag") else "Fail"


def capped(rows: list[dict[str, Any]], notes: list[str]) -> list[dict[str, Any]]:
    """The rows a window lists; says in ``notes`` when there are more."""
    if len(rows) > MAX_ROWS:
        notes.append(f"The {MAX_ROWS} most utilised of {len(rows)} rows are listed.")
    return rows[:MAX_ROWS]


def check_window(
    ctx: FeatureContext,
    member_id: str,
    kinds: tuple[str, ...],
    pattern: str,
    what: str,
    notes: list[str],
) -> dict[str, Any]:
    """The checks whose name matches ``pattern``, of members of ``kinds`` (any when empty):
    of one member, or of all of them with the most utilised first."""
    checked = [m for m in members(ctx) if not kinds or m.get("kind") in kinds]
    return _checks(checked, member_id, " or ".join(kinds) or "member", pattern, what, notes)


def foundation_window(
    ctx: FeatureContext,
    foundation_id: str,
    kinds: tuple[str, ...],
    pattern: str,
    what: str,
    notes: list[str],
) -> dict[str, Any]:
    """:func:`check_window` for the foundations of 09 Substructure: its own design checks,
    with each foundation's size, soil and combinations. A foundation it could not check is
    named in the problems."""
    from saengine.substructure.report import substructure_report

    require_results(ctx)
    try:
        report = substructure_report(str(ctx.root), supersede=False)
    except ValueError as error:
        raise FeatureInputError(str(error)) from error
    wanted = foundation_id.strip()
    skipped = [
        f"{f.get('id')} is not checked: {f.get('reason')}"
        for f in report.get("skipped") or []
        if (not kinds or f.get("type") in kinds) and wanted in ("", f.get("id"))
    ]
    found = [
        {
            **f,
            "member": str(f.get("id")),
            "checks": [
                {**c, "utilisation": _ratio(c.get("utilisation")), "ok": bool(c.get("ok"))}
                for c in f.get("checks") or []
            ],
        }
        for f in report.get("foundations") or []
        if not kinds or f.get("type") in kinds
    ]
    if not found:
        raise FeatureInputError(
            " ".join(skipped) or f"09 Substructure has no foundations for the {what} checks."
        )
    out = _checks(found, foundation_id, "foundation of this kind", pattern, what, notes)
    out["problems"] = skipped
    return out


def _checks(
    checked: list[dict[str, Any]],
    member_id: str,
    named: str,
    pattern: str,
    what: str,
    notes: list[str],
) -> dict[str, Any]:
    wanted = member_id.strip()
    if wanted:
        checked = [m for m in checked if m["member"] == wanted]
        if not checked:
            raise FeatureInputError(f"{wanted} is not a {named} the design run checked.")
    name = re.compile(pattern, re.IGNORECASE)
    rows = [
        {
            "member": m["member"],
            "type": m.get("type"),
            "check": c.get("name"),
            "demand": c.get("demand"),
            "capacity": c.get("capacity"),
            "unit": c.get("unit"),
            "utilisation": c["utilisation"],
            "status": status(c),
            "combination": c.get("combination"),
            "note": c.get("note"),
        }
        for m in checked
        for c in m["checks"]
        if name.search(str(c.get("name")))
    ]
    if not rows:
        where = wanted or "this design run"
        raise FeatureInputError(f"There are no {what} checks for {where}.")
    rows.sort(key=lambda r: (r["status"] != "Fail", -r["utilisation"]))
    worst = max(rows, key=lambda r: r["utilisation"])
    notes = list(notes)
    return result(
        summary={
            "members": len({r["member"] for r in rows}),
            "checks": len(rows),
            "failing": sum(1 for r in rows if r["status"] == "Fail"),
            "highestUtilisation": worst["utilisation"],
            "governingMember": worst["member"],
        },
        tables=[table(f"{what[:1].upper()}{what[1:]} checks", CHECK_COLUMNS, capped(rows, notes))],
        notes=notes,
    )


#: As the Design Reinforcement page asks, so both share the proposal kept for the run.
_PROPOSAL_OPTIONS = {"mode": "byType"}


def proposed_types(ctx: FeatureContext) -> list[dict[str, Any]]:
    """The bars proposed for every designed object type (the Design Reinforcement window's
    proposal, kept while the run's inputs do not change)."""
    from saengine.design import proposal
    from saengine.report.clauses import in_force

    out_dir, model_path = require_results(ctx)
    with in_force(ctx.root):
        found = proposal.design_proposal(out_dir, model_path, _PROPOSAL_OPTIONS).get("types") or []
    if not found:
        raise FeatureInputError(
            "The design run has no reinforced concrete types to propose bars for."
        )
    return found


PROPOSAL_COLUMNS = [
    ("type", "Type"),
    ("kind", "Kind"),
    ("status", "Status"),
    ("current", "Bars now"),
    ("proposed", "Proposed bars"),
    ("utilisation", "Utilisation"),
    ("governs", "Governed by"),
    ("member", "Governing member"),
    ("count", "Members"),
    ("remark", "Remark"),
]
_PROPOSAL_STATUS = {"ok": "Change", "unchanged": "OK", "tooSmall": "Fail"}


def proposal_rows(types: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def bars(value: Any) -> str | None:
        return value.get("text") if isinstance(value, dict) else None

    rows = []
    for t in types:
        small = t.get("tooSmall") or {}
        remark = " ".join(str(small[k]) for k in ("reason", "suggestion") if small.get(k))
        count = t.get("members")
        shares = t.get("utilisation")
        shares = shares if isinstance(shares, dict) else {"": shares}
        known = [(k, float(v)) for k, v in shares.items() if isinstance(v, int | float)]
        governing = max(known, key=lambda kv: kv[1], default=(None, None))
        rows.append(
            {
                "type": t.get("type"),
                "kind": t.get("kind"),
                "status": _PROPOSAL_STATUS.get(str(t.get("status")), t.get("status")),
                "current": bars(t.get("current")),
                "proposed": bars(t.get("proposed")),
                "utilisation": governing[1],
                "governs": re.sub(r"(?<=[a-z])(?=[A-Z])", " ", governing[0] or "") or None,
                "member": t.get("governingMember"),
                "count": len(count) if isinstance(count, list) else count,
                "remark": remark or None,
            }
        )
    return rows


def proposal_window(ctx: FeatureContext, type_id: str, title: str, notes: list[str]) -> Any:
    """The proposed bars per type, with the button that gives them to the types."""
    types = proposed_types(ctx)
    wanted = type_id.strip()
    if wanted:
        types = [t for t in types if t.get("type") == wanted]
        if not types:
            raise FeatureInputError(f"No bars are proposed for {wanted}.")
    changing = [str(t["type"]) for t in types if t.get("status") == "ok"]
    small = [t for t in types if t.get("status") == "tooSmall"]
    return result(
        summary={
            "types": len(types),
            "toChange": len(changing),
            "unchanged": sum(1 for t in types if t.get("status") == "unchanged"),
            "sectionTooSmall": len(small),
        },
        tables=[table(title, PROPOSAL_COLUMNS, proposal_rows(types))],
        notes=notes,
        apply=(
            f"Apply Bars to {len(changing)} Type{'s' if len(changing) > 1 else ''}",
            [{"action": "design.reinforcement.apply", "params": {"types": changing}}],
        )
        if changing
        else None,
    )
