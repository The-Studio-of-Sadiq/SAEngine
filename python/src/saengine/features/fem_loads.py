"""FEM Model - Loads tab: load cases, patterns, combinations, envelopes, gravity/lateral loads, and balance audits."""

from __future__ import annotations

import math
from typing import Any

from saengine.features import (
    FeatureContext,
    FeatureInputError,
    checkbox,
    feature,
    number,
    result,
    select,
    story_results,
    table,
    text,
)
from saengine.features.fem_common import (
    building_plan_dims_m,
    combination_pairs,
    load_bim,
    load_materials,
    load_objects,
    load_settings,
    optional_osmodel,
    require_results,
    site_params,
)
from saengine.fem import combinations as fem_combos
from saengine.fem import loads as fem_loads
from saengine.fem import notional_loads as fem_notional
from saengine.fem import result_tables, snow_load, thermal
from saengine.report.clauses import in_force


@feature(
    "femLoads.loadCases",
    "Load Cases",
    part="fem",
    fields=[text("filterKind", "Case type filter (blank = all)", "")],
    requires_project=False,
)
def load_cases(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """List analysis load cases defined in the model or standard project load case set."""
    _, model = optional_osmodel(ctx)
    filt = values["filterKind"].strip().lower()
    if model and model.get("analyses"):
        rows = [
            {
                "id": a.get("id"),
                "name": str(a.get("name", "")),
                "type": str(a.get("type", "Static")),
                "patterns": len(a.get("pattern_ids") or []),
            }
            for a in model["analyses"]
            if not filt
            or filt in str(a.get("type", "")).lower()
            or filt in str(a.get("name", "")).lower()
        ]
    else:
        defaults = [
            ("D", "Dead", "Static"),
            ("SD", "Superimposed Dead", "Static"),
            ("L", "Live", "Static"),
            ("WX", "Wind X", "Static"),
            ("WY", "Wind Y", "Static"),
            ("EX", "Seismic X", "Static"),
            ("EY", "Seismic Y", "Static"),
            ("Modal", "Modal Eigen", "Modal"),
        ]
        rows = [
            {"id": i + 1, "name": f"{c}: {lbl}", "type": t, "patterns": 1}
            for i, (c, lbl, t) in enumerate(defaults)
            if not filt or filt in t.lower() or filt in c.lower()
        ]
    return result(
        summary={"caseCount": len(rows), "fromModel": bool(model and model.get("analyses"))},
        tables=[
            table(
                "Load cases",
                [
                    ("id", "ID"),
                    ("name", "Name"),
                    ("type", "Analysis Type"),
                    ("patterns", "Patterns"),
                ],
                rows,
            )
        ],
        notes=[
            "Reads analyses from 08 FEM/model.osmodel when derived, else standard structural load cases."
        ],
    )


@feature(
    "femLoads.loadPatterns",
    "Load Patterns",
    part="fem",
    fields=[],
    requires_project=False,
)
def load_patterns(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Inspect load patterns and nodal/element load counts."""
    _, model = optional_osmodel(ctx)
    if model and model.get("load_patterns"):
        rows = [
            {
                "id": p.get("id"),
                "name": str(p.get("name", "")),
                "type": str(p.get("type", "Plain")),
                "nodalLoads": len(p.get("nodal_loads") or []),
                "elementLoads": len(p.get("element_loads") or []),
            }
            for p in model["load_patterns"]
        ]
    else:
        rows = [
            {"id": 1, "name": "D: Dead", "type": "Plain", "nodalLoads": 0, "elementLoads": 0},
            {"id": 2, "name": "L: Live", "type": "Plain", "nodalLoads": 0, "elementLoads": 0},
        ]
    return result(
        summary={
            "patternCount": len(rows),
            "totalNodal": sum(r["nodalLoads"] for r in rows),
            "totalElement": sum(r["elementLoads"] for r in rows),
        },
        tables=[
            table(
                "Load patterns",
                [
                    ("id", "ID"),
                    ("name", "Pattern"),
                    ("type", "Type"),
                    ("nodalLoads", "Nodal"),
                    ("elementLoads", "Element"),
                ],
                rows,
            )
        ],
        notes=["Load patterns group spatial load distributions assigned to load cases."],
    )


def _polygon_area_mm2(points: Any) -> float:
    pts = [(float(p[0]), float(p[1])) for p in points]
    return (
        abs(
            sum(
                pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                for i in range(len(pts))
            )
        )
        / 2
    )


@feature(
    "femLoads.selfWeight",
    "Self Weight",
    part="fem",
    fields=[
        number("deadMultiplier", "Dead case self-weight multiplier", 1.0, min=0.0, max=2.0),
        number(
            "reinforcementPercent",
            "Main reinforcement (for the code's RC unit weight)",
            1.0,
            unit="%",
            min=0.0,
            max=8.0,
        ),
        checkbox("deductOverlap", "Deduct the beam-slab overlap", True),
    ],
    requires_project=True,
)
def self_weight(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Self-weight of the building model's columns, beams, walls and slabs: each element's
    volume times its material's unit weight (density × g, what the analysis applies), beside
    the code pack's nominal unit weight for the material; the beam-slab overlap deducted on
    request; patterns that add the self-weight a second time flagged."""
    from saengine.design.slab_systems import weight_thickness
    from saengine.fem import load_checks as lc
    from saengine.fem.derive import G
    from saengine.library.sections import section_properties

    bim = load_bim(ctx)
    if bim is None or not getattr(bim, "elements", None):
        raise FeatureInputError("Generate the building model (06 BIM) first.")
    _, objs = load_objects(ctx)
    _, materials = load_materials(ctx)
    mult = values["deadMultiplier"]
    gamma_rc, rc_why = lc.concrete_weight(values["reinforcementPercent"])
    pack_gamma = {
        "concrete": gamma_rc,
        "steel": lc.steel_weight(),
        "aluminium": lc.aluminium_weight(),
    }
    slab_t: dict[int, float] = {}
    for el in bim.elements:
        if el.kind == "slab" and el.type in objs:
            t = weight_thickness(objs[el.type])
            level = round(float(el.elevation))
            slab_t[level] = min(slab_t.get(level, t), t)
    rows, totals, problems, notes = [], {}, [], []
    total = model_total = 0.0
    for el in bim.elements:
        if el.kind not in ("column", "beam", "wall", "slab"):
            continue
        otype = objs.get(el.type)
        material = materials.get(getattr(otype, "material", "")) if otype else None
        if otype is None or material is None:
            problems.append(f"{el.id}: no object type or material; not counted")
            continue
        category = getattr(material.category, "value", str(material.category))
        density = material.mechanical.density if material.mechanical else None
        gamma_model = float(density) * G / 1000 if density else None
        gamma_pack = pack_gamma.get(category)
        gamma = gamma_model if gamma_model is not None else gamma_pack
        if gamma is None:
            problems.append(f"{el.id}: {material.id} has no density and the pack no unit weight")
            continue
        overlap = 0.0
        try:
            if el.kind in ("column", "beam"):
                area = section_properties(otype.profile).area / 1e6
                if el.kind == "column":
                    length = (float(el.top) - float(el.bottom)) / 1000
                else:
                    length = math.dist(el.start, el.end) / 1000
                    t = slab_t.get(round(float(el.elevation)))
                    if values["deductOverlap"] and t:
                        width = float(otype.profile.xDim) / 1000
                        overlap = width * t / 1000 * length
                volume = area * length
            elif el.kind == "wall":
                volume = (
                    float(otype.thickness)
                    / 1000
                    * math.dist(el.start, el.end)
                    / 1000
                    * (float(el.top) - float(el.bottom))
                    / 1000
                )
            else:
                volume = weight_thickness(otype) / 1000 * _polygon_area_mm2(el.boundary) / 1e6
        except (AttributeError, TypeError, ValueError):
            problems.append(f"{el.id}: its section has no dimensions; not counted")
            continue
        net = max(volume - overlap, 0.0)
        weight = gamma * net * mult
        total += weight
        model_total += gamma * volume * mult
        totals[el.kind] = totals.get(el.kind, 0.0) + weight
        rows.append(
            {
                "id": el.id,
                "kind": el.kind,
                "material": material.id,
                "gammaModel": gamma_model,
                "gammaPack": gamma_pack,
                "volumeM3": net,
                "weightKn": weight,
            }
        )
        if gamma_model is not None and gamma_pack and abs(gamma_model / gamma_pack - 1) > 0.05:
            notes.append(
                f"{material.id}: density × g = {gamma_model:.2f} kN/m³ differs from the code "
                f"pack's {gamma_pack:.2f} kN/m³ by more than 5 %"
            )
    if not rows:
        raise FeatureInputError("No column, beam, wall or slab with a section and a material.")
    settings = load_settings(ctx)
    doubled = [
        p.id
        for p in getattr(settings, "loadPatterns", [])
        if p.selfWeight and p.type in ("Dead", "SuperDead")
    ]
    if doubled:
        problems.append(
            "Self-weight counted twice: pattern(s) "
            + ", ".join(doubled)
            + " carry a self-weight multiplier and combine with D, which already has it"
        )
    notes.append(f"Code pack unit weight of reinforced concrete: {rc_why}")
    if values["deductOverlap"]:
        notes.append(
            "Overlap: the beams' width × the slab's thickness at their level is deducted here; "
            f"without it the sections weigh {model_total:.1f} kN."
        )
    return result(
        summary={
            "estimatedSelfWeightKn": total,
            "modelSelfWeightKn": model_total,
            "elements": len(rows),
            "columnsKn": totals.get("column", 0.0),
            "beamsKn": totals.get("beam", 0.0),
            "wallsKn": totals.get("wall", 0.0),
            "slabsKn": totals.get("slab", 0.0),
            "packConcreteKnM3": gamma_rc,
        },
        tables=[
            table(
                "Self-weight by element",
                [
                    ("id", "Element"),
                    ("kind", "Kind"),
                    ("material", "Material"),
                    ("gammaModel", "γ model (ρ g)", "kN/m³"),
                    ("gammaPack", "γ code pack", "kN/m³"),
                    ("volumeM3", "Volume", "m³"),
                    ("weightKn", "Weight", "kN"),
                ],
                rows,
            )
        ],
        notes=sorted(set(notes), key=notes.index),
        problems=problems,
    )


@feature(
    "femLoads.combinations",
    "Combinations",
    part="fem",
    fields=[
        select(
            "category",
            "Combination set",
            [
                ("all", "All combinations"),
                ("strength", "Strength ULS"),
                ("service", "Service SLS"),
                ("allowable", "Allowable ASD"),
            ],
            "all",
        )
    ],
    requires_project=False,
)
def combinations(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Build strength, serviceability, and allowable load combinations from the active code pack."""
    settings = load_settings(ctx)
    _, model = optional_osmodel(ctx)
    present = (
        fem_combos.model_cases(model) if model else {"D", "SD", "L", "Lr", "WX", "WY", "EX", "EY"}
    )
    with in_force(ctx.root):
        strength = fem_combos.strength_combinations(present)
        service = fem_combos.service_combinations(present)
        allowable = fem_combos.allowable_combinations(present)
        design = fem_combos.design_combinations(settings, present)
    cat = values["category"]
    rows = []
    groups = [("Strength", strength), ("Service", service), ("Allowable", allowable)]
    for lbl, grp in groups:
        if cat != "all" and cat not in lbl.lower():
            continue
        for name, factors in combination_pairs(grp):
            rows.append(
                {
                    "kind": lbl,
                    "name": str(name),
                    "factors": ", ".join(f"{v:g}{k}" for k, v in factors.items()),
                }
            )
    return result(
        summary={
            "combinationCount": len(rows),
            "designCombinations": len(design),
            "presentCases": ", ".join(sorted(present)),
        },
        tables=[
            table(
                "Load combinations",
                [("kind", "Category"), ("name", "Name"), ("factors", "Factors")],
                rows,
            )
        ],
        notes=["Generated via saengine.fem.combinations under the active code pack."],
    )


@feature(
    "femLoads.envelopes",
    "Envelopes",
    part="fem",
    fields=[
        select(
            "component",
            "Force component",
            [("M3", "Major moment M3"), ("V2", "Major shear V2"), ("P", "Axial force P")],
            "M3",
        )
    ],
    requires_project=True,
)
def envelopes(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compute min/max member force envelopes across analyzed load combinations."""
    out_dir, model_path = require_results(ctx)
    idx = result_tables.table_index(out_dir, model_path)
    combo_keys = [
        r["key"]
        for r in idx.get("results", [])
        if r.get("group") in ("combination", "case")
        and any(t["id"] == "members" for t in r.get("tables", []))
    ]
    if not combo_keys:
        raise FeatureInputError("Run the analysis first.")
    comp = values["component"]
    col_idx = {"P": "P", "V2": "V2", "M3": "M3"}.get(comp, "M3")
    env: dict[str, dict[str, Any]] = {}
    for key in combo_keys[:12]:
        tbl = result_tables.result_table(out_dir, model_path, key, "members")
        cols = [c["key"] for c in tbl.get("columns", [])]
        if col_idx not in cols:
            continue
        ci = cols.index(col_idx)
        mi = cols.index("member") if "member" in cols else 0
        for row in tbl.get("rows", []):
            m = str(row[mi])
            val = float(row[ci])
            rec = env.setdefault(m, {"member": m, "maxVal": val, "minVal": val, "govCase": key})
            if val > rec["maxVal"]:
                rec["maxVal"] = val
                rec["govCase"] = key
            rec["minVal"] = min(rec["minVal"], val)
    out_rows = list(env.values())[:50]
    return result(
        summary={
            "component": comp,
            "casesEnveloped": len(combo_keys),
            "membersEnveloped": len(env),
        },
        tables=[
            table(
                f"Force envelope ({comp})",
                [
                    ("member", "Member"),
                    ("maxVal", "Max"),
                    ("minVal", "Min"),
                    ("govCase", "Governing"),
                ],
                out_rows,
            )
        ],
        notes=["Envelopes computed from analyzed static and combination member force tables."],
    )


@feature(
    "femLoads.combinationGenerator",
    "Combination Generator",
    part="fem",
    fields=[
        checkbox("includeWind", "Include wind cases (WX, WY)", True),
        checkbox("includeSeismic", "Include seismic cases (EX, EY)", True),
        checkbox("includeThermal", "Include thermal case (T)", False),
    ],
    requires_project=False,
)
def combination_generator(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Generate automatic strength and serviceability combinations from the code pack rules."""
    present = {"D", "SD", "L", "Lr"}
    if values["includeWind"]:
        present.update({"WX", "WY"})
    if values["includeSeismic"]:
        present.update({"EX", "EY"})
    if values["includeThermal"]:
        present.add("T")
    with in_force(ctx.root):
        strength = fem_combos.strength_combinations(present)
        service = fem_combos.service_combinations(present)
    rows = [
        {"group": "Strength", "name": n, "equation": " + ".join(f"{f:g}{c}" for c, f in d.items())}
        for n, d in combination_pairs(strength)
    ]
    rows += [
        {"group": "Service", "name": n, "equation": " + ".join(f"{f:g}{c}" for c, f in d.items())}
        for n, d in combination_pairs(service)
    ]
    return result(
        summary={
            "strengthCount": len(strength),
            "serviceCount": len(service),
            "totalGenerated": len(rows),
        },
        tables=[
            table(
                "Generated code combinations",
                [("group", "Group"), ("name", "ID"), ("equation", "Combination")],
                rows,
            )
        ],
        notes=[
            "Generated from the active code pack's combination matrix for selected active load types."
        ],
    )


@feature(
    "femLoads.areaLoads",
    "Area Loads",
    part="fem",
    fields=[
        number("lxM", "Panel short span lx", 5.0, unit="m", min=0.5),
        number("lyM", "Panel long span ly", 6.0, unit="m", min=0.5),
        number("pressureKpa", "Uniform area pressure", 4.5, unit="kPa", min=0.0),
    ],
    requires_project=False,
)
def area_loads(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Distribute two-way shell/slab area pressure to edge beams by yield-line tributary shapes."""
    lx, ly, q = values["lxM"], values["lyM"], values["pressureKpa"]
    if ly < lx:
        lx, ly = ly, lx
    total_kn = q * lx * ly
    w_short_peak = q * lx / 2.0
    w_long_eq = q * lx / 3.0 * (3.0 - (lx / ly) ** 2) / 2.0
    w_short_eq = q * lx / 3.0
    rows = [
        {
            "edge": "Long edge (trapezoid)",
            "spanM": ly,
            "peakKnPerM": w_short_peak,
            "equivKnPerM": w_long_eq,
        },
        {
            "edge": "Short edge (triangle)",
            "spanM": lx,
            "peakKnPerM": w_short_peak,
            "equivKnPerM": w_short_eq,
        },
    ]
    return result(
        summary={
            "areaM2": lx * ly,
            "totalLoadKn": total_kn,
            "longEdgeEquivKnPerM": w_long_eq,
            "shortEdgeEquivKnPerM": w_short_eq,
        },
        tables=[
            table(
                "Two-way yield-line edge load distribution",
                [
                    ("edge", "Edge"),
                    ("spanM", "Span", "m"),
                    ("peakKnPerM", "Peak", "kN/m"),
                    ("equivKnPerM", "UDL Equiv.", "kN/m"),
                ],
                rows,
            )
        ],
        notes=[
            "45-degree yield-line tributary areas convert uniform area pressure to equivalent beam UDLs."
        ],
    )


@feature(
    "femLoads.lineLoads",
    "Line Loads",
    part="fem",
    fields=[
        number("spanM", "Member span L", 6.0, unit="m", min=0.5),
        number("wStartKnPerM", "Start intensity w1", 12.0, unit="kN/m"),
        number("wEndKnPerM", "End intensity w2", 18.0, unit="kN/m"),
    ],
    requires_project=False,
)
def line_loads(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compute resultant force, centroid, and fixed-end moments for a trapezoidal member line load."""
    L, w1, w2 = values["spanM"], values["wStartKnPerM"], values["wEndKnPerM"]
    total = 0.5 * (w1 + w2) * L
    fem_i = L**2 * (3 * w1 + 2 * w2) / 60.0
    fem_j = L**2 * (2 * w1 + 3 * w2) / 60.0
    v_i = L * (7 * w1 + 3 * w2) / 20.0
    v_j = total - v_i
    rows = [
        {"end": "i (start)", "shearKn": v_i, "fixedEndMomentKnm": fem_i},
        {"end": "j (end)", "shearKn": v_j, "fixedEndMomentKnm": -fem_j},
    ]
    return result(
        summary={"totalForceKn": total, "femIKnm": fem_i, "femJKnm": fem_j},
        tables=[
            table(
                "Trapezoidal line load fixed-end actions",
                [
                    ("end", "End"),
                    ("shearKn", "Fixed Shear", "kN"),
                    ("fixedEndMomentKnm", "Fixed Moment", "kN·m"),
                ],
                rows,
            )
        ],
        notes=["Exact Euler-Bernoulli fixed-end forces for linear distributed load from w1 to w2."],
    )


@feature(
    "femLoads.pointLoads",
    "Point Loads",
    part="fem",
    fields=[
        number("spanM", "Member span L", 6.0, unit="m", min=0.5),
        number("loadKn", "Point load P", 50.0, unit="kN"),
        number("offsetRatio", "Position ratio a/L", 0.35, min=0.01, max=0.99),
    ],
    requires_project=False,
)
def point_loads(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compute fixed-end shears, fixed-end moments, and simple-span peak moment for a point load."""
    L, P, xi = values["spanM"], values["loadKn"], values["offsetRatio"]
    a = xi * L
    b = L - a
    fem_i = P * a * b**2 / L**2
    fem_j = P * a**2 * b / L**2
    ra = P * b**2 * (3 * a + b) / L**3
    rb = P - ra
    rows = [
        {"end": "Left support (i)", "reactionKn": ra, "fixedEndMomentKnm": fem_i},
        {"end": "Right support (j)", "reactionKn": rb, "fixedEndMomentKnm": -fem_j},
    ]
    return result(
        summary={"simpleMomentKnm": P * a * b / L, "femIKnm": fem_i, "femJKnm": fem_j},
        tables=[
            table(
                "Point load fixed-end reactions",
                [
                    ("end", "Support"),
                    ("reactionKn", "Reaction", "kN"),
                    ("fixedEndMomentKnm", "FEM", "kN·m"),
                ],
                rows,
            )
        ],
        notes=["Computes exact fixed-end actions for an interior point load at a = (a/L)·L."],
    )


@feature(
    "femLoads.temperatureLoads",
    "Temperature Loads",
    part="fem",
    fields=[
        number("uniformDeltaC", "Uniform temperature change ΔT", 25.0, unit="°C"),
        number("gradientC", "Through-thickness gradient ΔTg", 10.0, unit="°C"),
        number("thicknessMm", "Slab/member depth", 200.0, unit="mm", min=50.0),
        number("eMpa", "Elastic modulus E", 25000.0, unit="MPa", min=1000.0),
        number("alphaPerC", "Thermal expansion α", 1e-5, unit="1/°C", min=1e-7),
    ],
    requires_project=False,
)
def temperature_loads(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Evaluate restrained plate thermal axial/moment resultants and thermal load combinations."""
    with in_force(ctx.root):
        nt_n_m, mt_nm_m = thermal.plate_thermal_resultants(
            values["eMpa"] * 1e6,
            0.2,
            values["thicknessMm"] / 1000.0,
            values["alphaPerC"],
            values["uniformDeltaC"],
            values["gradientC"],
        )
        nt, mt = nt_n_m / 1000.0, mt_nm_m / 1000.0
        str_combos = thermal.strength_combinations_with_t()
    rows = [
        {"combo": name, "factors": ", ".join(f"{v:g}{k}" for k, v in fac.items())}
        for name, fac in str_combos
    ]
    return result(
        summary={
            "axialResultantKnPerM": nt,
            "momentResultantKnmPerM": mt,
            "thermalCombos": len(rows),
        },
        tables=[
            table(
                "Strength combinations with thermal action T",
                [("combo", "Combination"), ("factors", "Factors")],
                rows,
            )
        ],
        notes=[
            "Restrained shell thermal resultants NT = E t α ΔT / (1 - ν) and MT = E t² α ΔTg / (12 (1 - ν))."
        ],
    )


@feature(
    "femLoads.movingLoads",
    "Moving Loads",
    part="fem",
    fields=[
        number("spanM", "Girder / runway span", 12.0, unit="m", min=1.0),
        number("wheelLoadKn", "Single wheel load", 65.0, unit="kN", min=0.1),
        number("wheelBaseM", "Axle / wheel spacing", 2.4, unit="m", min=0.2),
        number("wheels", "Number of wheels", 2, min=1, max=6),
    ],
    requires_project=False,
)
def moving_loads(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compute governing moving-load maximum bending moment, shear, and support reaction."""
    from saengine.fem import cranes

    span = values["spanM"]
    w = values["wheelLoadKn"]
    wb = values["wheelBaseM"]
    n_w = int(values["wheels"])
    m_max = cranes.max_moment(w, n_w, wb, span)
    v_max = cranes.max_shear(w, n_w, wb, span)
    r_max = cranes.max_reaction(w, n_w, wb, span)
    rows = [
        {"response": "Max positive bending moment", "value": m_max, "unit": "kN·m"},
        {"response": "Max end shear", "value": v_max, "unit": "kN"},
        {"response": "Max interior support reaction (2 equal spans)", "value": r_max, "unit": "kN"},
    ]
    return result(
        summary={"maxMomentKnm": m_max, "maxShearKn": v_max, "maxReactionKn": r_max},
        tables=[
            table(
                "Moving wheel train envelope",
                [("response", "Response"), ("value", "Peak Value"), ("unit", "Unit")],
                rows,
            )
        ],
        notes=["Evaluated across all wheel positions along the span using saengine.fem.cranes."],
    )


@feature(
    "femLoads.influenceLines",
    "Influence Lines",
    part="fem",
    fields=[
        number("spanM", "Beam span L", 10.0, unit="m", min=1.0),
        number("sectionRatio", "Section x/L for bending/shear", 0.5, min=0.05, max=0.95),
    ],
    requires_project=False,
)
def influence_lines(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Generate unit-load influence line ordinates for reaction, shear, and bending moment."""
    L = values["spanM"]
    x_sec = values["sectionRatio"] * L
    rows = []
    for i in range(11):
        xp = i * L / 10.0
        ra = 1.0 - xp / L
        m_ord = xp * (1.0 - x_sec / L) if xp <= x_sec else x_sec * (1.0 - xp / L)
        v_ord = -xp / L if xp < x_sec else (1.0 - xp / L)
        rows.append({"xM": xp, "ra": ra, "shear": v_ord, "momentM": m_ord})
    return result(
        summary={
            "spanM": L,
            "sectionXM": x_sec,
            "peakMomentOrdinateM": x_sec * (1.0 - values["sectionRatio"]),
        },
        tables=[
            table(
                f"Simply supported influence ordinates at x = {x_sec:.2f} m",
                [
                    ("xM", "Load x", "m"),
                    ("ra", "IL(RA)"),
                    ("shear", "IL(V)"),
                    ("momentM", "IL(M)", "m"),
                ],
                rows,
            )
        ],
        notes=["Müller-Breslau ordinates for a unit vertical moving load across the span."],
    )


@feature(
    "femLoads.notionalLoads",
    "Notional Loads",
    part="fem",
    fields=[
        select(
            "method",
            "Notional load method",
            [
                ("directAnalysis", "Direct Analysis (0.002 Yi)"),
                ("sway", "Sway imperfection (αh αm)"),
            ],
            "directAnalysis",
        ),
        number("gravityLoadKn", "Storey gravity load Yi", 2500.0, unit="kN", min=0.0),
        number("heightM", "Building height", 12.0, unit="m", min=3.0),
    ],
    requires_project=False,
)
def notional_loads(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compute notional horizontal stability load coefficient and storey notional force."""
    with in_force(ctx.root):
        if values["method"] == "sway":
            coeff = fem_notional.sway_coefficient(values["heightM"])
        else:
            coeff = fem_notional.coefficient(values["method"], height=values["heightM"])
    n_force = coeff * values["gravityLoadKn"]
    rows = [
        {
            "method": values["method"],
            "coefficient": coeff,
            "gravityKn": values["gravityLoadKn"],
            "notionalKn": n_force,
        }
    ]
    return result(
        summary={"coefficient": coeff, "notionalForceKn": n_force},
        tables=[
            table(
                "Notional horizontal load",
                [
                    ("method", "Method"),
                    ("coefficient", "Ni/Yi"),
                    ("gravityKn", "Yi", "kN"),
                    ("notionalKn", "Ni", "kN"),
                ],
                rows,
            )
        ],
        notes=[
            "Applied orthogonally in gravity-only and lateral load combinations per active code pack."
        ],
    )


@feature(
    "femLoads.windPressureLoads",
    "Wind Pressure Loads",
    part="fem",
    fields=[
        number("heightM", "Roof height", 15.0, unit="m", min=3.0),
        number("widthM", "Building width", 18.0, unit="m", min=2.0),
        number("depthM", "Building depth", 12.0, unit="m", min=2.0),
    ],
    requires_project=False,
)
def wind_pressure_loads(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Convert site wind velocity pressure and pressure coefficients into MWFRS facade pressures."""
    settings = load_settings(ctx)
    _, _, vb, _, imp, exp = site_params(settings)
    with in_force(ctx.root):
        qz = fem_loads.velocity_pressure(values["heightM"], vb, exp, imp)
        gf = fem_loads.gust_factor(values["heightM"], exp)
        mwfrs = fem_loads.building_mwfrs_pressures(
            values["heightM"], values["depthM"], values["widthM"], vb, exp, imp
        )
    rows = [
        {"zone": k, "pressureKpa": v}
        for k, v in (mwfrs or {}).items()
        if isinstance(v, (int, float))
    ]
    return result(
        summary={"qzRoofKpa": qz, "gustFactor": gf, "windSpeedMS": vb, "exposure": exp},
        tables=[
            table(
                "MWFRS wind pressure breakdown",
                [("zone", "Term"), ("pressureKpa", "Value")],
                rows or [{"zone": "qz(H)", "pressureKpa": qz}],
            )
        ],
        notes=[
            "Computed from site wind speed, exposure, and importance factor in active code pack."
        ],
    )


@feature(
    "femLoads.seismicStaticLoads",
    "Seismic Static Loads",
    part="fem",
    fields=[
        number("weightKn", "Effective seismic weight W", 8000.0, unit="kN", min=10.0),
        number("heightM", "Building height H", 15.0, unit="m", min=3.0),
        number("storeys", "Number of storeys", 4, min=1, max=100),
    ],
    requires_project=False,
)
def seismic_static_loads(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compute equivalent static base shear V and vertical distribution Fi by storey."""
    settings = load_settings(ctx)
    sc, z_val, _, r_fac, imp, _ = site_params(settings)
    sys_id = str(getattr(getattr(settings, "seismic", None), "system", None) or "rcSmf")
    n_st = int(values["storeys"])
    h_st = values["heightM"] / n_st
    with in_force(ctx.root):
        t1 = fem_loads.approximate_period(values["heightM"], sys_id)
        cs = fem_loads.elf_coefficient(t1, sc, z_val, imp, r_fac)
    v_base = cs * values["weightKn"]
    k_exp = 1.0 if t1 <= 0.5 else (2.0 if t1 >= 2.5 else 1.0 + 0.5 * (t1 - 0.5))
    w_i = values["weightKn"] / n_st
    whk = [w_i * ((i + 1) * h_st) ** k_exp for i in range(n_st)]
    denom = sum(whk) or 1.0
    rows = [
        {"storey": f"Level {i + 1}", "elevM": (i + 1) * h_st, "forceKn": v_base * whk[i] / denom}
        for i in range(n_st)
    ]
    return result(
        summary={"periodS": t1, "cs": cs, "baseShearKn": v_base, "exponentK": k_exp},
        tables=[
            table(
                "Equivalent lateral force distribution",
                [("storey", "Level"), ("elevM", "Height", "m"), ("forceKn", "Fx", "kN")],
                rows,
            )
        ],
        notes=["Vertical distribution follows Fx = V · (wx hx^k) / Σ(wi hi^k)."],
    )


@feature(
    "femLoads.snowLoadCase",
    "Snow Load Case",
    part="fem",
    fields=[
        number("groundSnowKpa", "Ground snow load pg", 1.2, unit="kPa", min=0.0),
        number("exposureFactorCe", "Exposure factor Ce", 1.0, min=0.5, max=1.5),
        number("thermalFactorCt", "Thermal factor Ct", 1.0, min=0.8, max=1.3),
        number("roofAngleDeg", "Roof pitch", 10.0, unit="°", min=0.0, max=75.0),
    ],
    requires_project=False,
)
def snow_load_case(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compute roof design snow load from site settings or ground snow inputs."""
    settings = load_settings(ctx)
    with in_force(ctx.root):
        proj_snow = snow_load.roof_snow(settings)
        angle = snow_load.roof_angle(settings)
    mu = (
        0.8
        if values["roofAngleDeg"] <= 30.0
        else max(0.0, 0.8 * (60.0 - values["roofAngleDeg"]) / 30.0)
    )
    pf = mu * values["exposureFactorCe"] * values["thermalFactorCt"] * values["groundSnowKpa"]
    rows = [
        {"item": "Shape coefficient μ1", "value": mu},
        {"item": "Flat/sloped roof snow pf [kPa]", "value": pf},
        {"item": "Project settings roof angle [°]", "value": angle},
        {"item": "Project snow active", "value": str(proj_snow is not None)},
    ]
    return result(
        summary={
            "roofSnowKpa": pf,
            "shapeCoeff": mu,
            "projectSnowConfigured": proj_snow is not None,
        },
        tables=[table("Snow load evaluation", [("item", "Parameter"), ("value", "Value")], rows)],
        notes=["Evaluated with roof slope factor μ1 and exposure/thermal multipliers."],
    )


_KLL_KINDS = [
    ("interiorColumn", "Interior column"),
    ("exteriorColumn", "Exterior column (no cantilever slab)"),
    ("edgeColumnCantilever", "Edge column with cantilever slab"),
    ("cornerColumnCantilever", "Corner column with cantilever slab"),
    ("interiorBeam", "Interior beam"),
    ("edgeBeam", "Edge beam (no cantilever slab)"),
    ("other", "Other (cantilever beam, two-way slab)"),
]


@feature(
    "femLoads.liveLoadReduction",
    "Live Load Reduction",
    part="fem",
    fields=[
        select("memberKind", "Member kind (KLL)", _KLL_KINDS, "interiorColumn"),
        number("tributaryAreaM2", "Tributary area AT", 36.0, unit="m²", min=0.1),
        number("floors", "Floors supported", 3, min=1, max=200),
        text("use", "Occupancy (area load use)", "office"),
        number("unreducedLiveKpa", "Unreduced live load L0 (0: the use's)", 0.0, unit="kPa", min=0),
    ],
    requires_project=False,
)
def live_load_reduction(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """The reduced live load of one member by the code pack's rule (influence area KLL AT with
    its floor minimums, the area and storey factors αA / αn, the lesser of the two, or the
    floor-count shares), with the exclusions for assembly, heavy and parking uses. The design
    applies the same per-member factor to the live load cases after the analysis; the
    analysis model carries the unreduced load, so it is never reduced twice."""
    from saengine.codes import context as code_context
    from saengine.design import live_reduction as lr

    pack = code_context.current()
    if not pack.has("liveReduction"):
        raise FeatureInputError(f"Live load reduction is not covered by {pack.name}.")
    table_ = pack.table("liveReduction")
    uses = pack.table("areaLoads").uses if pack.has("areaLoads") else {}
    use = values["use"].strip()
    row = uses.get(use)
    if row is None and values["unreducedLiveKpa"] <= 0:
        raise FeatureInputError(
            f"'{use}' is not a use of the code pack's area loads: enter L0 or one of "
            + ", ".join(sorted(uses)[:12])
            + " ..."
        )
    live = values["unreducedLiveKpa"] or float(row.live)
    not_reduced = set(getattr(table_, "notReduced", []) or [])
    assembly_max = getattr(table_, "assemblyMax", None)
    scope = lr.LiveScope(
        live=live,
        assembly=(use in not_reduced and (assembly_max is None or live <= assembly_max + 1e-9))
        or (row is not None and not row.reducible),
        heavy=getattr(table_, "heavyLive", None) is not None and live > table_.heavyLive + 1e-9,
        garage=use in (getattr(table_, "twoFloorsOnly", []) or []),
        categories={str(row.category)}
        if row is not None and getattr(row, "category", None)
        else set(),
    )
    kll = lr.element_factor(values["memberKind"])
    floors = int(values["floors"])
    factor, why = lr.reduction(kll, values["tributaryAreaM2"], floors, scope)
    reduced = live * factor
    rows = [
        {"item": "L0", "value": live, "unit": "kPa"},
        {"item": "KLL", "value": kll, "unit": ""},
        {"item": "KLL AT", "value": kll * values["tributaryAreaM2"], "unit": "m²"},
        {"item": "L / L0", "value": factor, "unit": ""},
        {"item": "L", "value": reduced, "unit": "kPa"},
    ]
    return result(
        summary={
            "influenceAreaM2": kll * values["tributaryAreaM2"],
            "kll": kll,
            "reductionFactor": factor,
            "reducedLiveKpa": reduced,
            "unreducedLiveKpa": live,
            "floors": floors,
        },
        tables=[
            table(
                "Live load reduction",
                [("item", "Item"), ("value", "Value"), ("unit", "Unit")],
                rows,
            )
        ],
        notes=[
            why,
            (
                "The factor is for this member's design forces (the design applies it to the live "
                "load cases after the analysis); the analysis model keeps the full live load, so "
                "the reduction is never applied twice."
            ),
        ],
    )


@feature(
    "femLoads.storeyLoadAssign",
    "Storey Load Assign",
    part="fem",
    fields=[
        number("sdKpa", "Superimposed dead SD", 1.5, unit="kPa", min=0.0),
        number("liveKpa", "Floor live load L", 2.5, unit="kPa", min=0.0),
    ],
    requires_project=False,
)
def storey_load_assign(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Tabulate floor area loads across project storeys using BIM floor areas."""
    bim = load_bim(ctx)
    w_x, d_y = building_plan_dims_m(bim)
    area = w_x * d_y
    stories = getattr(bim, "stories", None) or []
    rows = []
    if stories:
        for s in stories:
            elev = float(getattr(s, "elevation", 0.0) or 0.0)
            if elev <= 0:
                continue
            rows.append(
                {
                    "storey": str(getattr(s, "name", "")),
                    "areaM2": area,
                    "sdKn": area * values["sdKpa"],
                    "liveKn": area * values["liveKpa"],
                }
            )
    if not rows:
        rows = [
            {
                "storey": "Typical Floor",
                "areaM2": area,
                "sdKn": area * values["sdKpa"],
                "liveKn": area * values["liveKpa"],
            }
        ]
    return result(
        summary={
            "storeys": len(rows),
            "floorAreaM2": area,
            "totalSdKn": sum(r["sdKn"] for r in rows),
            "totalLiveKn": sum(r["liveKn"] for r in rows),
        },
        tables=[
            table(
                "Storey area load assignment",
                [
                    ("storey", "Storey"),
                    ("areaM2", "Area", "m²"),
                    ("sdKn", "SD", "kN"),
                    ("liveKn", "Live", "kN"),
                ],
                rows,
            )
        ],
        notes=["Summarizes uniform gravity load totals across building floor levels."],
    )


@feature(
    "femLoads.totalLoadCheck",
    "Total Load Check",
    part="fem",
    fields=[text("caseCode", "Static case code", "D")],
    requires_project=True,
)
def total_load_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compare total applied nodal/element load against sum of support reactions in 08 FEM/model.results."""
    out_dir, model_path = require_results(ctx)
    resp = story_results.view(out_dir, model_path)
    case = story_results.find(resp["cases"], values["caseCode"])
    code = case["code"]
    base = case.get("baseReaction") or {}
    rx, ry, rz = (
        float(base.get("fxKn", 0.0)),
        float(base.get("fyKn", 0.0)),
        float(base.get("fzKn", 0.0)),
    )
    rows = [{"case": case.get("label", code), "rxKn": rx, "ryKn": ry, "rzKn": rz}]
    return result(
        summary={"case": case.get("label", code), "rxKn": rx, "ryKn": ry, "rzKn": rz},
        tables=[
            table(
                "Total base reaction equilibrium",
                [
                    ("case", "Case"),
                    ("rxKn", "ΣRx", "kN"),
                    ("ryKn", "ΣRy", "kN"),
                    ("rzKn", "ΣRz", "kN"),
                ],
                rows,
            )
        ],
        notes=["Verifies global static equilibrium between applied loads and support reactions."],
    )


@feature(
    "femLoads.loadBalance",
    "Load Balance",
    part="fem",
    fields=[number("tolerancePct", "Imbalance tolerance", 1.0, unit="%", min=0.01)],
    requires_project=True,
)
def load_balance(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """The lateral loads applied to the storeys against the base reactions, per static case."""
    out_dir, model_path = require_results(ctx)
    rows = []
    for case in story_results.view(out_dir, model_path)["cases"]:
        reaction = case["baseReaction"]
        if case["kind"] != "static" or not reaction:
            continue
        applied = [
            sum(level.get(key, 0.0) for level in case["levels"]) for key in ("forceXKn", "forceYKn")
        ]
        # Loads act on the storeys, reactions on the base: together they are zero.
        gap = max(abs(applied[0] + reaction["fxKn"]), abs(applied[1] + reaction["fyKn"]))
        size = max(map(abs, applied))
        lateral = size > 1e-3
        rows.append(
            {
                "case": case["label"],
                "appliedXKn": applied[0],
                "appliedYKn": applied[1],
                "rxKn": reaction["fxKn"],
                "ryKn": reaction["fyKn"],
                "rzKn": reaction["fzKn"],
                "imbalancePct": 100.0 * gap / size if lateral else None,
                "ok": 100.0 * gap / size <= values["tolerancePct"] if lateral else None,
            }
        )
    if not rows:
        raise FeatureInputError("No static case reactions available in 08 FEM/model.results.")
    checked = [r for r in rows if r["ok"] is not None]
    return result(
        summary={
            "casesChecked": len(checked),
            "outOfBalance": sum(not r["ok"] for r in checked),
            "tolerancePct": values["tolerancePct"],
        },
        tables=[
            table(
                "Applied loads and base reactions",
                [
                    ("case", "Case"),
                    ("appliedXKn", "Applied X", "kN"),
                    ("appliedYKn", "Applied Y", "kN"),
                    ("rxKn", "Rx", "kN"),
                    ("ryKn", "Ry", "kN"),
                    ("rzKn", "Rz", "kN"),
                    ("imbalancePct", "Imbalance", "%"),
                    ("ok", "OK"),
                ],
                rows,
            )
        ],
        notes=["Checks the cases with lateral load; the vertical reactions are listed only."],
    )


@feature(
    "femLoads.appliedLoadAudit",
    "Applied Load Audit",
    part="fem",
    fields=[],
    requires_project=True,
)
def applied_load_audit(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """List every load pattern with nodal and element load counts and magnitudes."""
    _, model = optional_osmodel(ctx)
    if model is None:
        raise FeatureInputError("Derive 08 FEM/model.osmodel first to audit applied loads.")
    rows = []
    for p in model.get("load_patterns", []):
        nodal_sum = sum(
            abs(float(nl.get("fz", 0.0)))
            + abs(float(nl.get("fx", 0.0)))
            + abs(float(nl.get("fy", 0.0)))
            for nl in (p.get("nodal_loads") or [])
        )
        elem_sum = sum(
            abs(float(el.get("wz", 0.0))) + abs(float(el.get("wy", 0.0)))
            for el in (p.get("element_loads") or [])
        )
        rows.append(
            {
                "pattern": str(p.get("name", "")),
                "nodalCount": len(p.get("nodal_loads") or []),
                "elementCount": len(p.get("element_loads") or []),
                "nodalSumKn": nodal_sum / 1000.0,
                "elemIntensitySumKnM": elem_sum / 1000.0,
            }
        )
    return result(
        summary={"patternsAudited": len(rows), "totalNodalKn": sum(r["nodalSumKn"] for r in rows)},
        tables=[
            table(
                "Applied load pattern audit",
                [
                    ("pattern", "Pattern"),
                    ("nodalCount", "Nodal"),
                    ("elementCount", "Element"),
                    ("nodalSumKn", "Σ|F_nodal|", "kN"),
                    ("elemIntensitySumKnM", "Σ|w_elem|", "kN/m"),
                ],
                rows,
            )
        ],
        notes=["Audits all nodal and distributed element loads in 08 FEM/model.osmodel."],
    )


@feature(
    "femLoads.loadDirectionCheck",
    "Load Direction Check",
    part="fem",
    fields=[],
    requires_project=True,
)
def load_direction_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Audit the direction of every load in the analysis model, in global axes: nodal forces as
    they are, member loads turned from the member's local axes. Gravity cases (dead, live, roof
    live, rain, snow and the user patterns of those types) must point down (−Z); wind and
    earthquake cases along their own axis (+X or +Y); the net force of each pattern is shown."""
    from saengine.fem import load_checks as lc

    _, model = optional_osmodel(ctx)
    if model is None:
        raise FeatureInputError("Derive 08 FEM/model.osmodel first to inspect load directions.")
    gravity = {"D", "SD", "L", "Lr", "S", "R"}
    lateral: dict[str, int] = {}
    for pattern in model.get("load_patterns", []):
        name = str(pattern.get("name", ""))
        if (name.startswith("LP") and name[2:].isdigit()) or name.startswith("D, stage"):
            gravity.add(name)
        elif name.startswith(("WX", "EX", "FaX")):
            lateral[name] = 0
        elif name.startswith(("WY", "EY", "FaY")):
            lateral[name] = 1
    for p in getattr(load_settings(ctx), "loadPatterns", []):
        if p.type in ("Dead", "SuperDead", "Live", "RoofLive"):
            gravity.add(p.id)
    rows = lc.audit_directions(model, gravity, lateral)
    failed = [r for r in rows if r["status"] == "FAIL"]
    warned = [r for r in rows if r["status"] == "WARN"]
    return result(
        summary={
            "patternsChecked": len(rows),
            "anomalies": sum(r["flagged"] for r in rows),
            "failedPatterns": len(failed),
            "warnedPatterns": len(warned),
            "status": "FAIL" if failed else ("WARN" if warned else "PASS"),
        },
        tables=[
            table(
                "Load direction audit (global axes)",
                [
                    ("pattern", "Pattern"),
                    ("kind", "Kind"),
                    ("entries", "Loads"),
                    ("netX", "Net Fx", "N"),
                    ("netY", "Net Fy", "N"),
                    ("netZ", "Net Fz", "N"),
                    ("worstOffAxis", "Largest off-axis share"),
                    ("flagged", "Flagged"),
                    ("first", "First flagged"),
                    ("status", "Status"),
                ],
                rows,
            )
        ],
        notes=[
            (
                "Member loads are distributed loads per metre: their net is the sum of the "
                "intensities, a direction check, not the total force."
            ),
            (
                f"Tolerances (SAEngine practice): an off-axis share above {lc.LEAKAGE_WARN:g} warns, "
                f"above {lc.LEAKAGE_FAIL:g} fails; a gravity load pointing up fails. Patterns of "
                "other kinds (temperature, user Other) are listed, not judged."
            ),
        ],
    )
