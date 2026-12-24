"""Design Reinforcement - Design tab: RC/steel member checks, rebar proposals, slab/punching, and foundation checks."""

from __future__ import annotations

from typing import Any

from saengine.design import (
    slender,
)
from saengine.features import (
    FeatureContext,
    checkbox,
    feature,
    number,
    result,
    select,
    table,
    text,
)
from saengine.features.design_results import check_window, foundation_window, proposal_window
from saengine.features.fem_common import (
    concrete_rebar_defaults,
)
from saengine.report.clauses import in_force


@feature(
    "design.rebarDesign",
    "Rebar Design",
    part="fem",
    fields=[text("typeId", "Object type", help="Empty: every designed type.")],
    requires_project=True,
)
def rebar_design(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Propose reinforcement for the RC object types from the design run, and apply it."""
    return proposal_window(
        ctx,
        values["typeId"],
        "Proposed reinforcement per type",
        [
            "Nothing changes until Apply Bars is pressed; run the analysis and design again after it."
        ],
    )


@feature(
    "design.shearDesign",
    "Shear Design",
    part="fem",
    fields=[text("memberId", "Member", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def shear_design(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check and design transverse shear reinforcement across all analyzed members."""
    return check_window(
        ctx,
        values["memberId"],
        (),
        r"\bshear\b(?!.*torsion)",
        "shear",
        ["Checks concrete Vc + stirrup Vs capacity at all member stations."],
    )


@feature(
    "design.torsionDesign",
    "Torsion Design",
    part="fem",
    fields=[text("memberId", "Member", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def torsion_design(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check beam threshold torsion and closed-stirrup / longitudinal torsion steel requirements."""
    return check_window(
        ctx,
        values["memberId"],
        (),
        r"torsion",
        "torsion",
        ["Evaluated via saengine.design.torsion."],
    )


@feature(
    "design.barSelection",
    "Bar Selection",
    part="fem",
    fields=[text("typeId", "Object type", help="Empty: every designed type.")],
    requires_project=True,
)
def bar_selection(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Select practical reinforcing bar diameters and counts satisfying member design checks."""
    return proposal_window(
        ctx,
        values["typeId"],
        "Bar arrangements per type",
        ["Bars are arranged within the clear spacing and symmetry rules of the active code pack."],
    )


@feature(
    "design.anchorageCheck",
    "Anchorage Check",
    part="fem",
    fields=[text("memberId", "Member", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def anchorage_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Verify bar anchorage and cutoff checks across analyzed structural members."""
    return check_window(
        ctx,
        values["memberId"],
        (),
        r"anchor|hooked|development",
        "anchorage",
        ["Hooked and straight bars at their supports, from the design run's detailing checks."],
    )


@feature(
    "design.developmentLength",
    "Development Length",
    part="fem",
    fields=[
        number("barDiameterMm", "Bar diameter db", 20.0, unit="mm", min=6.0, max=50.0),
        checkbox("topBar", "Top bar (>300 mm concrete below)", False),
        number("clearCoverMm", "Clear cover / confinement cd", 40.0, unit="mm", min=15.0),
    ],
    requires_project=False,
)
def development_length(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compute tension, compression, and standard 90-degree hook development lengths."""
    fc, fy = concrete_rebar_defaults(ctx)
    db = values["barDiameterMm"]
    from saengine.drawings import detailing

    # The detailing engine's development lengths (the code pack's rules), with their clauses.
    with in_force(ctx.root):
        ten = detailing.development_tension(db, fy, fc, top=values["topBar"])
        comp = detailing.development_compression(db, fy, fc)
        hook = detailing.hook_development(db, fy, fc, cover=values["clearCoverMm"] >= 65.0)
    rows = [
        {"kind": "Straight tension ld", "lengthMm": float(ten.value), "clause": ten.clause},
        {"kind": "Compression ldc", "lengthMm": float(comp.value), "clause": comp.clause},
        {"kind": "Standard 90° hook ldh", "lengthMm": float(hook.value), "clause": hook.clause},
    ]
    return result(
        summary={
            "tensionLengthMm": rows[0]["lengthMm"],
            "compressionLengthMm": rows[1]["lengthMm"],
            "hookLengthMm": rows[2]["lengthMm"],
        },
        tables=[
            table(
                f"Development lengths (Ø{db:g}, fc={fc:g}, fy={fy:g})",
                [("kind", "Anchorage Type"), ("lengthMm", "Length", "mm")],
                rows,
            )
        ],
        notes=["Computed via saengine.design.development_factors under active code pack."],
    )


@feature(
    "design.beamFlexureCheck",
    "Beam Flexure Check",
    part="fem",
    fields=[text("memberId", "Beam", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def beam_flexure_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check beam sagging and hogging flexural capacities against envelope moments."""
    return check_window(
        ctx,
        values["memberId"],
        ("beam",),
        r"^flexure",
        "beam flexure",
        ["Evaluated for sagging and hogging moments including minimum/maximum steel bounds."],
    )


@feature(
    "design.beamShearCheck",
    "Beam Shear Check",
    part="fem",
    fields=[text("memberId", "Beam", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def beam_shear_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check beam shear strength and stirrup limits across all beam stations."""
    return check_window(
        ctx,
        values["memberId"],
        ("beam",),
        r"^shear$|capacity shear",
        "beam shear",
        ["Includes concrete Vc, stirrup Vs, and upper strut-crushing shear caps."],
    )


@feature(
    "design.beamTorsionCheck",
    "Beam Torsion Check",
    part="fem",
    fields=[text("memberId", "Beam", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def beam_torsion_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check combined shear and torsion interaction in beams."""
    return check_window(
        ctx,
        values["memberId"],
        ("beam",),
        r"torsion",
        "beam torsion",
        ["Checks combined shear + torsion web crushing and closed stirrup demand."],
    )


@feature(
    "design.deflectionLimit",
    "Deflection Limit",
    part="fem",
    fields=[text("memberId", "Member", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def deflection_limit(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Verify beam deflection checks from analyzed member demands."""
    return check_window(
        ctx,
        values["memberId"],
        ("beam", "slab", "lintel"),
        r"deflection|min\. thickness",
        "deflection",
        ["Checks immediate and long-term deflections against span-based code limits."],
    )


@feature(
    "design.columnAxialCheck",
    "Column Axial Check",
    part="fem",
    fields=[text("memberId", "Column", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def column_axial_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check column axial compression/tension capacity against design combinations."""
    return check_window(
        ctx,
        values["memberId"],
        ("column",),
        r"^axial compression|^axial tension",
        "column axial",
        ["Includes 0.80/0.85 φP0 maximum axial cap for tied/spiral columns."],
    )


@feature(
    "design.biaxialBending",
    "Biaxial Bending",
    part="fem",
    fields=[text("memberId", "Column", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def biaxial_bending(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check columns under combined axial force and biaxial bending (P-M2-M3 interaction)."""
    return check_window(
        ctx,
        values["memberId"],
        ("column",),
        r"biaxial|^axial force and",
        "axial force and bending",
        ["Evaluated on 3D strain-compatibility interaction surfaces."],
    )


@feature(
    "design.slendernessCheck",
    "Slenderness Check",
    part="fem",
    fields=[text("memberId", "Column", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def slenderness_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Assess column slenderness k·lu/r and second-order moment magnification checks."""
    return check_window(
        ctx,
        values["memberId"],
        ("column",),
        r"slender",
        "slenderness",
        ["Evaluates k·lu/r threshold and nonsway/sway moment magnifiers."],
    )


@feature(
    "design.bucklingLength",
    "Buckling Length",
    part="fem",
    fields=[
        number("psiA", "Joint stiffness ratio ΨA", 1.2, min=0.0, max=50.0),
        number("psiB", "Joint stiffness ratio ΨB", 1.5, min=0.0, max=50.0),
        number("clearLengthMm", "Unsupported length lu", 3000.0, unit="mm", min=500.0),
        checkbox("swayFrame", "Unbraced sway frame", True),
    ],
    requires_project=False,
)
def buckling_length(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Compute column effective buckling length factor K and effective length K·lu."""
    k = (
        slender.k_sway(values["psiA"], values["psiB"])
        if values["swayFrame"]
        else slender.k_nonsway(values["psiA"], values["psiB"])
    )
    klu = k * values["clearLengthMm"]
    rows = [
        {
            "frameType": "Sway" if values["swayFrame"] else "Braced",
            "psiA": values["psiA"],
            "psiB": values["psiB"],
            "kFactor": k,
            "effectiveLengthMm": klu,
        }
    ]
    return result(
        summary={"kFactor": k, "effectiveLengthMm": klu},
        tables=[
            table(
                "Column effective buckling length",
                [
                    ("frameType", "Frame"),
                    ("psiA", "ΨA"),
                    ("psiB", "ΨB"),
                    ("kFactor", "K"),
                    ("effectiveLengthMm", "K·lu", "mm"),
                ],
                rows,
            )
        ],
        notes=["Evaluated via saengine.design.slender alignment-chart equations."],
    )


@feature(
    "design.slabFlexureCheck",
    "Slab Flexure Check",
    part="fem",
    fields=[text("memberId", "Slab", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def slab_flexure_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check slab reinforcement capacity against Wood-Armer design moments."""
    return check_window(
        ctx,
        values["memberId"],
        ("slab",),
        r"flexure|corner reinforcement|reinforcement|tensile strain",
        "slab flexure",
        ["Evaluated from shell bending moments and slab mesh layout."],
    )


@feature(
    "design.punchingCheck",
    "Punching Check",
    part="fem",
    fields=[text("memberId", "Slab", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def punching_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check slab-column punching shear perimeter and shear stud requirements."""
    return check_window(
        ctx,
        values["memberId"],
        (),
        r"punch",
        "punching shear",
        [
            "Checks critical perimeter b0 at d/2 from column faces including unbalanced moment transfer."
        ],
    )


@feature(
    "design.crackControlCheck",
    "Crack Control Check",
    part="fem",
    fields=[text("memberId", "Member", help="Empty: every member, the most utilised first.")],
    requires_project=True,
)
def crack_control_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Verify bar spacing and service steel stress for crack control in slabs and beams."""
    return check_window(
        ctx,
        values["memberId"],
        (),
        r"crack|^max\. spacing",
        "crack control",
        ["Checks bar spacing and tension-face crack widths."],
    )


@feature(
    "design.footingDesign",
    "Footing Design",
    part="fem",
    fields=[text("foundationId", "Foundation", help="Empty: every one, the most utilised first.")],
    requires_project=True,
)
def footing_design(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Every design check of the footings under the reactions of the analysis."""
    return foundation_window(
        ctx,
        values["foundationId"],
        ("isolated", "combined", "strip", "raft"),
        r"",
        "footing",
        ["The design checks of 09 Substructure under the reactions of the analysis."],
    )


@feature(
    "design.pileCapCheck",
    "Pile Cap Check",
    part="fem",
    fields=[text("foundationId", "Foundation", help="Empty: every one, the most utilised first.")],
    requires_project=True,
)
def pile_cap_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Every design check of the pile caps under the reactions of the analysis."""
    return foundation_window(
        ctx,
        values["foundationId"],
        ("pileCap",),
        r"",
        "pile cap",
        ["The design checks of 09 Substructure under the reactions of the analysis."],
    )


@feature(
    "design.basePressureCheck",
    "Base Pressure Check",
    part="fem",
    fields=[text("foundationId", "Foundation", help="Empty: every one, the most utilised first.")],
    requires_project=True,
)
def base_pressure_check(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Soil pressure under each foundation's own size, with overturning, sliding and eccentricity."""
    return foundation_window(
        ctx,
        values["foundationId"],
        (),
        r"^bearing \(|resultant within|overturning|sliding",
        "base pressure and stability",
        [
            (
                "The pressure under each footing's own size, against the allowable bearing of the soil "
                "report at its founding depth (09 Substructure)."
            )
        ],
    )


@feature(
    "design.purlinsGirts",
    "Purlins & Girts",
    part="fem",
    fields=[
        select(
            "role",
            "Member role",
            [("purlin", "Roof purlin"), ("girt", "Wall girt")],
            "purlin",
        ),
        select(
            "profile",
            "Section shape",
            [("Z", "Lipped Z"), ("C", "Lipped C")],
            "Z",
        ),
        number("depthMm", "Overall depth", 200.0, unit="mm", min=50.0, max=600.0),
        number("flangeMm", "Flange width", 75.0, unit="mm", min=20.0, max=250.0),
        number("lipMm", "Lip depth", 20.0, unit="mm", min=5.0, max=80.0),
        number("thicknessMm", "Thickness", 2.0, unit="mm", min=0.6, max=12.0),
        number("radiusMm", "Inside bend radius", 3.0, unit="mm", min=0.0, max=20.0),
        number("fyMpa", "Steel yield strength fy", 350.0, unit="MPa", min=150.0, max=700.0),
        number("spanM", "Bay span", 6.0, unit="m", min=1.0, max=20.0),
        number("spacingM", "Spacing", 1.5, unit="m", min=0.3, max=6.0),
        number("spans", "Number of spans", 2.0, min=1.0, max=20.0),
        select(
            "continuity",
            "Continuity",
            [
                ("lapped", "Lapped over frames"),
                ("continuous", "Continuous"),
                ("simple", "Simple spans"),
            ],
            "lapped",
        ),
        number("lapLengthMm", "Total lap length", 600.0, unit="mm", min=0.0, max=3000.0),
        select(
            "restraint",
            "Sheeting restraint",
            [
                ("throughFastened", "Through-fastened sheeting"),
                ("standingSeam", "Standing-seam sheeting"),
                ("none", "Unrestrained"),
            ],
            "throughFastened",
        ),
        select(
            "sagRods",
            "Sag rod lines per span",
            [("0", "0"), ("1", "1"), ("2", "2")],
            "1",
        ),
        number("deadKpa", "Roof dead load (excl. self-weight)", 0.5, unit="kPa", min=0.0),
        number("liveKpa", "Roof live / snow load", 0.6, unit="kPa", min=0.0),
        number("windDownKpa", "Wind pressure (downward / inward)", 0.0, unit="kPa", min=0.0),
        number("windUpliftKpa", "Wind uplift (suction)", 1.0, unit="kPa", min=0.0),
        number("bearingLengthMm", "Support bearing length", 100.0, unit="mm", min=10.0, max=400.0),
        number(
            "deflectionDivisor",
            "Deflection limit L / ...",
            0.0,
            min=0.0,
            help="0 uses the active code pack's default divisor.",
        ),
        number("lines", "Number of lines (BOQ)", 10.0, min=1.0),
        text("mark", "Schedule mark", "P1"),
    ],
    requires_project=False,
)
def purlins_girts(ctx: FeatureContext, values: dict[str, Any]) -> dict[str, Any]:
    """Check cold-formed C/Z purlins and girts for gravity, uplift, laps, web crippling, shear and deflection."""
    from saengine.design.steel import cold_formed
    from saengine.design.steel.members import Steel, SteelDesignError
    from saengine.design.steel.properties import lipped

    shape = lipped(
        str(values["profile"]),
        float(values["depthMm"]),
        float(values["flangeMm"]),
        float(values["lipMm"]),
        float(values["thicknessMm"]),
        float(values["radiusMm"]),
    )
    steel = Steel(float(values["fyMpa"]), float(values["fyMpa"]))
    inputs = cold_formed.PurlinInputs(
        span_m=float(values["spanM"]),
        spacing_m=float(values["spacingM"]),
        spans=max(round(float(values["spans"])), 1),
        continuity=str(values["continuity"]),  # type: ignore[arg-type]
        lap_length_mm=float(values["lapLengthMm"]),
        restraint=str(values["restraint"]),  # type: ignore[arg-type]
        sag_rods=int(values["sagRods"]),
        dead_kpa=float(values["deadKpa"]),
        live_kpa=float(values["liveKpa"]),
        wind_down_kpa=float(values["windDownKpa"]),
        wind_uplift_kpa=float(values["windUpliftKpa"]),
        bearing_length_mm=float(values["bearingLengthMm"]),
        deflection_limit=float(values["deflectionDivisor"]) or None,
        role=str(values["role"]),  # type: ignore[arg-type]
        lines=max(round(float(values["lines"])), 1),
        mark=str(values["mark"] or "P1"),
    )
    with in_force(ctx.root):
        try:
            res = cold_formed.check_purlin(shape, steel, inputs)
        except SteelDesignError as exc:
            return result(summary={"covered": False}, tables=[], problems=[str(exc)])
    check_rows = [
        {
            "name": str(c.get("name", "")),
            "demand": float(c.get("demand", 0.0) or 0.0),
            "capacity": float(c.get("capacity", 0.0) or 0.0),
            "unit": str(c.get("unit", "")),
            "utilisation": float(c.get("utilisation", 0.0) or 0.0),
            "combination": str(c.get("combination") or "-"),
            "ok": bool(c.get("ok", True)),
            "clause": str(c.get("clause") or ""),
            "note": str(c.get("note") or ""),
        }
        for c in res["checks"]
    ]
    sched = res["schedule"]
    return result(
        summary=res["summary"],
        tables=[
            table(
                "Purlin / girt design checks",
                [
                    ("name", "Check"),
                    ("demand", "Demand"),
                    ("capacity", "Capacity"),
                    ("unit", "Unit"),
                    ("utilisation", "DCR"),
                    ("combination", "Combination"),
                    ("ok", "OK"),
                    ("clause", "Clause"),
                    ("note", "Note"),
                ],
                check_rows,
            ),
            table(
                "Purlin / girt schedule",
                [
                    ("mark", "Mark"),
                    ("section", "Section"),
                    ("continuity", "Continuity"),
                    ("spans", "Spans"),
                    ("spanM", "Span", "m"),
                    ("lapsPerLine", "Laps/line"),
                    ("lapLengthMm", "Lap", "mm"),
                    ("lines", "Lines"),
                    ("unitMassKgPerM", "Unit mass", "kg/m"),
                    ("lengthPerLineM", "Length/line", "m"),
                    ("totalMassKg", "Total mass", "kg"),
                ],
                [sched],
            ),
        ],
        notes=res.get("notes", []),
    )
