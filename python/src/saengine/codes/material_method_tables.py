"""Table models of the partial-factor methods of steel, composite, timber, masonry and
aluminium design that a pack chooses by id (alpha 9 C6).

The groups plug into the existing tables (a pack without them keeps the default pack's
methods, unchanged):

- ``steelLimitState.memberResistance`` (method ``crossSectionClasses``, a group of the limit
  state steel table of :mod:`saengine.codes.limit_state_tables`): members by cross-section classes, design resistances with γM and the
  buckling curves with their imperfection factors, lateral-torsional buckling by χLT and the
  interaction factors of the combined checks (:mod:`saengine.design.steel.buckling_curves`);
- ``steelLimitState.connections`` (``method = "partialFactors"``): bolts, bearing, welds and
  block tearing by design resistances with γM2 (:mod:`saengine.design.steel.joint_resistances`);
- ``steelStability.notional.swayImperfection``: the global sway imperfection φ = φ0 αh αm in
  place of a fixed notional coefficient (:mod:`saengine.fem.notional_loads`);
- ``steelLimitState.seismic`` (``method = "dissipativeZones"``): capacity design of dissipative steel frames by the overstrength
  factor, the ductility class's section classes and the brace slenderness limits
  (:mod:`saengine.design.steel.seismic_dissipative`);
- ``composite.partialFactors``: shear connectors by PRd with γV, the secant modulus Ecm, the
  least degree of shear connection, columns by χ of the buckling curves
  (:mod:`saengine.design.steel.composite`);
- ``timber.method = "partialFactors"`` with ``timber.limitState``: strength classes, kmod,
  γM, kdef, ksys and the member checks of limit state design
  (:mod:`saengine.design.timber.limit_state`);
- ``masonry.method = "partialFactors"`` with ``masonry.partialFactors``: fk = K fb^α fm^β,
  γM, the capacity reduction Φ and the shear strength fvk (:mod:`saengine.design.
  masonry_partial_factors`);
- the ``aluminium`` table: alloys with f0, fu, the heat-affected zone and the buckling class,
  γM1, γM2 and the member checks (:mod:`saengine.design.aluminium`).

Every number is the pack's; the method notes and VERIFY.md of the pack give each clause.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from saengine.codes.steel_remainder_tables import DissipativeLinks  # alpha 9 C12
from saengine.codes.tables import Positive, Share, TableModel, _Group

# ───────────────────────────── steel members (buckling curves) ─────────────────────────────


class SteelClassLimits(_Group):
    """c/t limits of the cross-section classes 1, 2, 3, as multiples of ε = √(ref / fy)."""

    epsilonReference: Positive = Field(description="ε = √(this / fy).")
    internalCompression: tuple[Positive, Positive, Positive] = Field(
        description="Internal parts in compression: c/t <= [class 1, 2, 3] ε."
    )
    internalBending: tuple[Positive, Positive, Positive] = Field(
        description="Internal parts in bending: c/t <= [class 1, 2, 3] ε."
    )
    webClass1: tuple[Positive, Positive, Positive, Positive] = Field(
        description="Bending and compression, class 1: α > 0.5: a ε / (b α - c), else d ε / α."
    )
    webClass2: tuple[Positive, Positive, Positive, Positive] = Field(
        description="Bending and compression, class 2 (as webClass1)."
    )
    webClass3: tuple[Positive, Positive, Positive, Positive] = Field(
        description="Bending and compression, class 3: ψ > -1: a ε / (b + c ψ), else "
        "d ε (1 - ψ) √(-ψ)."
    )
    outstandCompression: tuple[Positive, Positive, Positive] = Field(
        description="Outstand flanges in compression: c/t <= [class 1, 2, 3] ε."
    )
    tubes: tuple[Positive, Positive, Positive] = Field(
        description="Tubular sections: d/t <= [class 1, 2, 3] ε²."
    )
    angle: tuple[Positive, Positive] = Field(
        description="Angles, class 3: h/t <= a ε and (b + h) / (2 t) <= b ε."
    )


class SteelPlateBuckling(_Group):
    """Effective widths of class 4 plates: ρ by the plate slenderness λ̄p = (b/t) / (factor ε
    √kσ)."""

    plateFactor: Positive = Field(description="λ̄p = (b/t) / (this ε √kσ).")
    internal: tuple[Positive, Positive] = Field(
        description="Internal elements: ρ = (λ̄p - a (b + ψ)) / λ̄p² <= 1: [a, b]."
    )
    internalLimit: tuple[Positive, Positive] = Field(
        description="ρ = 1 while λ̄p <= a + √(b - c ψ): [a, b] with c = internal[0]."
    )
    outstand: Positive = Field(description="Outstands: ρ = (λ̄p - this) / λ̄p² <= 1.")
    outstandLimit: Positive = Field(description="ρ = 1 while λ̄p <= this.")
    kSigmaUniform: Positive = Field(description="kσ of an internal element, ψ = 1.")
    kSigmaBending: Positive = Field(description="kσ of an internal element, ψ = -1.")
    kSigmaPositive: tuple[Positive, Positive] = Field(
        description="kσ = a / (b + ψ) for 1 > ψ > 0: [a, b]."
    )
    kSigmaNegative: tuple[Positive, Positive, Positive] = Field(
        description="kσ = a - b ψ + c ψ² for 0 > ψ > -1: [a, b, c]."
    )
    kSigmaOutstand: Positive = Field(description="kσ of an outstand in uniform compression.")
    kSigmaOutstandTip: Positive = Field(
        description="kσ of an outstand, the tip in compression and the root at zero stress."
    )


class SteelCurveRow(_Group):
    """One row of the selection of buckling curves: the shape family and its conditions, and
    the curve about each axis (``y`` the major, ``z`` the minor), for the high-strength steels
    from ``highFrom`` their own curves."""

    family: Literal[
        "rolledI", "weldedI", "hotHollow", "coldHollow", "channel", "tee", "angle", "solid"
    ]
    depthWidthAbove: float | None = Field(default=None, description="h/b above this ...")
    depthWidthMax: float | None = Field(default=None, description="... or at most this.")
    flangeMax: float | None = Field(default=None, description="tf at most this [mm] ...")
    flangeAbove: float | None = Field(default=None, description="... or above this [mm].")
    y: str = Field(description="Curve of buckling about the major axis.")
    z: str = Field(description="Curve of buckling about the minor axis.")
    yHigh: str | None = Field(default=None, description="High-strength steel, major axis.")
    zHigh: str | None = Field(default=None, description="High-strength steel, minor axis.")


class SteelLtbCurveRow(_Group):
    """A lateral-torsional buckling curve by family and h/b."""

    family: Literal["rolledI", "weldedI", "other"]
    depthWidthMax: float | None = Field(default=None, description="h/b at most this.")
    curve: str


class SteelLateralTorsional(_Group):
    """Lateral-torsional buckling: the general case or the rolled (and equivalent welded) case,
    Mcr by the C1 formula (load at the shear centre, k = kw = 1, C1 from the moment diagram of
    the segment), and the factor f of the moment distribution."""

    method: Literal["general", "rolled"] = Field(
        description="``general``: χLT by the curves of the general case; ``rolled``: with "
        "λ̄LT,0 and β."
    )
    general: list[SteelLtbCurveRow] = Field(min_length=1)
    rolled: list[SteelLtbCurveRow] = Field(min_length=1)
    plateauGeneral: Positive = Field(description="λ̄LT,0 of the general case.")
    plateauRolled: Positive = Field(description="λ̄LT,0 of the rolled case.")
    beta: Positive = Field(description="β of the rolled case.")
    c1Max: Positive = Field(description="C1 from the moment diagram at most this.")
    modification: Literal["none", "inverseRootC1"] = Field(
        default="none",
        description="f of χLT,mod: ``none`` (f = 1), ``inverseRootC1`` (kc = 1 / √C1).",
    )
    fA: Positive = Field(default=0.5, description="f = 1 - a (1 - kc) [1 - 2 (λ̄LT - b)²]: a.")
    fB: Positive = Field(default=0.8, description="... b.")


class SteelInteractionB(_Group):
    """Annex B: the interaction factors kyy, kyz, kzy, kzz by the method's alternative 2."""

    cmMin: Positive = Field(description="Cm at least this.")
    plasticYY: tuple[Positive, Positive] = Field(
        description="Class 1, 2: kyy = Cmy (1 + (λ̄y - a) nY) <= Cmy (1 + b nY): [a, b]."
    )
    plasticZZ: tuple[Positive, Positive, Positive] = Field(
        description="Class 1, 2 I-sections: kzz = Cmz (1 + (a λ̄z - b) nZ) <= Cmz (1 + c nZ)."
    )
    plasticYZ: Positive = Field(description="Class 1, 2: kyz = this kzz.")
    plasticZY: Positive = Field(description="Class 1, 2, no torsional deformation: kzy = this kyy.")
    plasticZYTorsional: tuple[Positive, Positive] = Field(
        description="Class 1, 2, torsional deformation: kzy = 1 - a λ̄z nZ / (CmLT - b) >= "
        "1 - a nZ / (CmLT - b): [a, b] (λ̄z >= 0.4)."
    )
    elasticYY: tuple[Positive, Positive] = Field(
        description="Class 3, 4: kyy = Cmy (1 + a λ̄y nY) <= Cmy (1 + b nY)."
    )
    elasticYZ: Positive = Field(description="Class 3, 4: kyz = this kzz.")
    elasticZY: Positive = Field(description="Class 3, 4, no torsional deformation: kzy = this kyy.")
    elasticZYTorsional: tuple[Positive, Positive] = Field(
        description="Class 3, 4, torsional deformation: kzy = 1 - a λ̄z nZ / (CmLT - b) >= ..."
    )


class SteelInteractionA(_Group):
    """Annex A: the interaction factors by μ, w, Cij and the equivalent moment factors Cmi,0."""

    cm0: tuple[float, float, float, float] = Field(
        description="Cmi,0 = a + b ψ + c (ψ - d) NEd / Ncr,i (a linear moment diagram)."
    )
    wMax: Positive = Field(description="wy, wz = Wpl / Wel at most this.")
    elasticShare: Positive = Field(description="0.6 √(wz/wy) of kyz and kzy (class 1, 2).")
    cyy: tuple[Positive, Positive] = Field(description="Cyy: 2 - (a / w) Cm² λ̄max - (b / w) ...")
    cyz: tuple[Positive, Positive] = Field(description="Cyz: 2 - a Cm² λ̄max² / w^b.")
    bLT: Positive = Field(description="bLT = this aLT λ̄0² ...")
    cLT: tuple[Positive, Positive] = Field(description="cLT = a aLT λ̄0² / (b + λ̄z⁴) ...")
    dLT: tuple[Positive, Positive] = Field(description="dLT = a aLT λ̄0 / (b + λ̄z⁴) ...")
    eLT: tuple[Positive, Positive] = Field(description="eLT = a aLT λ̄0 / (b + λ̄z⁴) ...")
    lateralLimit: Positive = Field(
        description="λ̄0 <= this √C1 [(1 - NEd/Ncr,z)(1 - NEd/Ncr,TF)]^(1/4): no LTB."
    )


class SteelInteraction(_Group):
    method: Literal["annexB", "annexA"] = Field(
        description="The interaction factors: ``annexB`` (alternative method 2) or ``annexA`` "
        "(alternative method 1)."
    )
    annexB: SteelInteractionB
    annexA: SteelInteractionA | None = None


class SteelShearResistance(_Group):
    """Plastic shear resistance and shear buckling of webs."""

    eta: Positive = Field(description="η of the shear area and of the shear buckling limit.")
    bucklingLimit: Positive = Field(description="Webs with hw/tw > this ε / η buckle in shear.")
    plateFactor: Positive = Field(description="λ̄w = hw / (this t ε √kτ).")
    kTau: Positive = Field(description="kτ of a web without intermediate stiffeners.")
    chiW: Positive = Field(description="χw = this / λ̄w (non-rigid end post) ...")
    reductionFrom: Share = Field(description="VEd above this × Vpl,Rd reduces the moment.")


class SteelGlobalAnalysis(_Group):
    """When the global analysis must be of second order: αcr below ``firstOrder``; below
    ``amplified`` the sway amplification of a first-order analysis is not permitted."""

    firstOrder: Positive = Field(description="αcr >= this: first-order analysis suffices.")
    amplified: Positive = Field(description="αcr >= this: amplified first-order analysis.")


class SteelMemberResistance(_Group):
    """Alpha 9 C6, ``steelLimitState.memberResistance`` (method ``crossSectionClasses``): the
    member checks by design resistances (R / γM), cross-section classes 1-4, buckling curves and
    interaction factors."""

    method: Literal["crossSectionClasses"] = "crossSectionClasses"
    gammaM0: Positive = Field(description="Resistance of cross-sections.")
    gammaM1: Positive = Field(description="Resistance of members to instability.")
    gammaM2: Positive = Field(description="Resistance of cross-sections in tension to fracture.")
    modulus: Positive = Field(description="E [MPa] of the calculations.")
    shearModulus: Positive = Field(description="G [MPa] of the calculations.")
    netTension: Share = Field(description="Nu,Rd = this × Anet fu / γM2.")
    thickPlates: list[tuple[Positive, Positive, Positive]] = Field(
        default_factory=list,
        description="[nominal fy, thickness above which [mm], fy there [MPa]] (the lower yield "
        "strength of thick plates).",
    )
    classes: SteelClassLimits
    plates: SteelPlateBuckling
    imperfection: dict[str, Positive] = Field(
        min_length=1, description="α of the buckling curves by name."
    )
    plateau: Positive = Field(description="Φ = 0.5 [1 + α (λ̄ - this) + λ̄²].")
    highFrom: Positive = Field(description="fy from which the high-strength curves apply [MPa].")
    curves: list[SteelCurveRow] = Field(min_length=1)
    lateralTorsional: SteelLateralTorsional
    interaction: SteelInteraction
    shear: SteelShearResistance
    globalAnalysis: SteelGlobalAnalysis


# ───────────────────────────── steel joints (partial factors) ─────────────────────────────


class SteelJointBolt(_Group):
    fyb: Positive = Field(description="Nominal yield strength [MPa].")
    fub: Positive = Field(description="Nominal ultimate tensile strength [MPa].")
    alphaV: Share = Field(description="αv of the shear resistance (shear plane through threads).")


class SteelJointBearing(_Group):
    """Fb,Rd = k1 αb fu d t / γM2."""

    endDistance: Positive = Field(description="αd = e1 / (this d0) of end bolts ...")
    innerPitch: Positive = Field(description="... = p1 / (this d0) - innerOffset of inner bolts.")
    innerOffset: Positive
    k1Max: Positive = Field(description="k1 at most this (edge distance e2 >= the limit).")


class SteelJointWeld(_Group):
    method: Literal["simplified", "directional"] = Field(
        description="``simplified``: fvw,d = fu / (√3 βw γM2) on the throat; ``directional``: "
        "the stresses on the throat checked against fu / (βw γM2) and 0.9 fu / γM2."
    )
    betaW: list[tuple[Positive, Share]] = Field(
        min_length=1, description="[fu of the parent up to [MPa], βw] in ascending order."
    )
    perpendicularShare: Share = Field(description="σ⊥ <= this fu / γM2 (directional).")


class SteelJointSlip(_Group):
    """Fs,Rd = ks n μ (Fp,C - reduction Ft,Ed) / γM3, Fp,C = preload fub As."""

    preload: Share = Field(description="Fp,C = this fub As.")
    mu: dict[str, Positive] = Field(description="μ by the type's surface class.")
    ks: dict[str, Positive] = Field(description="ks by the type's hole type.")
    gammaM3: dict[str, Positive] = Field(description="γM3 by 'strength', 'serviceability'.")
    tensionReduction: Positive = Field(description="Fp,C less this × Ft,Ed under tension.")


class SteelJointResistances(_Group):
    """Alpha 9 C6, ``steelLimitState.connections``: bolts, bearing, welds and block tearing by design
    resistances with γM2 (``method`` its id)."""

    method: Literal["partialFactors"] = "partialFactors"
    gammaM0: Positive
    gammaM2: Positive
    bolts: dict[str, SteelJointBolt] = Field(min_length=1, description="Bolt classes.")
    gradeOf: dict[str, str] = Field(
        default_factory=dict, description="Other grade names taken as a bolt class of ``bolts``."
    )
    tensileArea: dict[int, Positive] = Field(description="As [mm²] by bolt diameter [mm].")
    k2: Share = Field(description="Ft,Rd = k2 fub As / γM2.")
    combinedTension: Positive = Field(description="Fv/Fv,Rd + Ft / (this Ft,Rd) <= 1.")
    bearing: SteelJointBearing
    weld: SteelJointWeld
    blockShear: Positive = Field(description="Veff = fu Ant / γM2 + fy Anv / (√3 γM0) × this.")
    slip: SteelJointSlip | None = None


# ───────────────────────────── sway imperfection (global analysis) ─────────────────────────


class SwayImperfection(_Group):
    """φ = φ0 αh αm: αh = 2 / √h within [heightMin, 1], αm = √(0.5 (1 + 1/m)) (m taken as 1:
    the conservative value, SAEngine practice). The equivalent horizontal forces φ × the
    vertical loads in every combination."""

    phi0: Positive = Field(description="Basic value φ0.")
    heightFactor: Positive = Field(description="αh = this / √h, h the height [m] ...")
    heightMin: Share = Field(description="... at least this ...")
    heightMax: Positive = Field(description="... and at most this.")
    everyCombination: bool = Field(
        default=True, description="Applied in every combination (else gravity-only)."
    )
    clause: str = ""


# ───────────────────────────── seismic: dissipative steel frames ─────────────────────────────


class DissipativeFrame(_Group):
    """One frame kind: the class of the dissipative zones by ductility class, the brace
    slenderness, the overstrength of the non-dissipative members."""

    kind: Literal["moment", "concentric", "eccentric"]
    ductility: Literal["DCL", "DCM", "DCH"]
    classMax: int = Field(ge=1, le=3, description="Least section class of dissipative members.")
    braceSlenderness: tuple[float, float] | None = Field(
        default=None, description="[least, largest] λ̄ of diagonal braces (X bracing)."
    )
    linkShear: Positive | None = Field(
        default=None, description="Short links: e <= this Mp,link / Vp,link."
    )


class SteelDissipative(_Group):
    """Alpha 9 C6, ``steelLimitState.seismic``: capacity design of dissipative steel frames by
    the overstrength ratio Ω of the dissipative members and γov."""

    method: Literal["dissipativeZones"] = "dissipativeZones"
    gammaOv: Positive = Field(description="Material overstrength factor γov.")
    capacityFactor: Positive = Field(
        description="Non-dissipative members: NEd = NEd,G + this γov Ω NEd,E (and M, V)."
    )
    beamShear: Share = Field(description="MRF beams: VEd / Vpl,Rd at most this.")
    beamAxial: Share = Field(description="MRF beams: NEd / Npl,Rd at most this.")
    columnShear: Share = Field(description="MRF columns: VEd / Vpl,Rd at most this.")
    strongColumn: Positive = Field(description="ΣMRc >= this ΣMRb at the joints.")
    braceOmegaSpread: Positive = Field(
        description="Braces: Ωmax at most this × Ωmin (homogeneous dissipative behaviour)."
    )
    systems: dict[str, DissipativeFrame] = Field(
        min_length=1, description="Structural system id -> its frame kind and ductility class."
    )
    clauses: dict[str, str] = Field(default_factory=dict)
    #: Alpha 9 C12: the links of eccentrically braced frames (saengine.design.steel.
    #: dissipative_links); None: the links taken as short links (C6).
    links: DissipativeLinks | None = None


# ───────────────────────────── composite members (EN-type) ─────────────────────────────


class CompositePartialFactors(_Group):
    """Alpha 9 C6, ``composite.partialFactors``: the partial factors of composite members and
    the methods of the shear connectors, the concrete modulus, the degree of connection and
    the columns' buckling."""

    method: Literal["partialFactors"] = "partialFactors"
    gammaA: Positive = Field(description="Structural steel (γM0).")
    gammaC: Positive
    gammaS: Positive
    gammaV: Positive
    studSteel: Share = Field(description="PRd = this fu π d²/4 / γV ...")
    studConcrete: Positive = Field(description="... or this α d² √(fck Ecm) / γV.")
    studAspect: tuple[Positive, Positive] = Field(
        description="α = 0.2 (hsc/d + 1) for a <= hsc/d <= b, else 1: [a, b]."
    )
    studFuMax: Positive = Field(description="fu of the stud at most this [MPa].")
    transverseRibs: tuple[Positive, Positive] = Field(
        description="kt = a / √nr (b0/hp) (hsc/hp - 1), a = [one stud, two studs] ..."
    )
    transverseMax: tuple[Share, Share] = Field(description="... kt at most [nr = 1, nr = 2].")
    parallelRibs: Positive = Field(description="kl = this (b0/hp)(hsc/hp - 1) <= 1.")
    modulus: tuple[Positive, Positive, Positive] = Field(
        description="Ecm = a (fcm / b)^c [MPa], fcm = fck + increment."
    )
    fcmIncrement: Positive
    minimumConnection: tuple[Positive, Positive, Positive, Share] = Field(
        description="η >= 1 - (a / fy)(b - c Le), at least d (equal flanges, Le <= 25 m)."
    )
    columnCurves: dict[str, str] = Field(
        description="Buckling curve by column: encasedMajor, encasedMinor, filled."
    )
    imperfection: dict[str, Positive] = Field(
        description="Member imperfection e0 = L / this by column (encasedMajor, encasedMinor, "
        "filled)."
    )
    secondOrderStiffness: tuple[Positive, Positive] = Field(
        description="(EI)eff,II = a (Ea Ia + Es Is + b Ecm Ic): [a, b]."
    )
    beta: tuple[Positive, Positive, Positive] = Field(
        description="β of the end moments = a + b ψ >= c (the imperfection's β = 1)."
    )
    alphaM: list[tuple[Positive, Share]] = Field(
        min_length=1, description="[fy up to [MPa], αM] of MEd <= αM μd Mpl,Rd."
    )


# ───────────────────────────── timber (limit state design) ─────────────────────────────


class TimberStrengthClass(_Group):
    """Characteristic values of a strength class [MPa; E and G in GPa; kg/m³]."""

    fmk: Positive
    ft0k: Positive
    ft90k: Positive
    fc0k: Positive
    fc90k: Positive
    fvk: Positive
    E0mean: Positive
    E005: Positive
    Gmean: Positive
    rhok: Positive
    kind: Literal["solid", "glulam"]


class TimberLimitStateScrews(_Group):
    """Screws in single shear through a timber or steel side plate by the limit state method
    (EN 1995-1-1 8.7 type): the screw-only values. The embedment strength, the yield moment,
    the yield modes, the rope share and γM are the joints group's (:class:`TimberDowelJoints`,
    fastener ``screw``); here the effective diameter, the withdrawal resistance, the effective
    number in a row and the spacings."""

    smallDiameter: Positive = Field(
        description="Screws up to this effective diameter [mm] follow the nail rules, larger "
        "the bolt rules."
    )
    effectiveDiameter: Positive = Field(description="def = this × the root diameter d1.")
    rootShare: Share = Field(description="d1 = this × d when the joint gives no root diameter.")
    screwFu: Positive = Field(description="fu,k of the screw wire [MPa] when the joint gives none.")
    withdrawal: dict[str, float] = Field(
        description="fax,k = coefficient d^diameterExp lef^lengthExp ρk^densityExp; kd = "
        "min(d / kdDiameter, 1); Fax,Rk = kd fax,k d lef / (cosFactor cos²α + sin²α); lef >= "
        "minLength d."
    )
    nefSmall: list[tuple[Positive, Positive]] = Field(
        description="Nail rules, not pre-drilled: kef by a1 / d ([[a1/d, kef], ...] ascending, "
        "interpolated), n_ef = n^kef."
    )
    nefAxial: Positive = Field(description="Axially loaded screws: n_ef = n^this.")
    steelSpacing: Share = Field(description="Steel-to-timber, nail rules: a1 and a2 times this.")
    spacing: dict[str, dict[str, tuple[float, float, float, float]]] = Field(
        description="Least spacings by table (smallUnder5, small, smallPredrilledUnder5, "
        "smallPredrilled, bolt) -> a1, a2, a3t, a3c, a4t, a4c -> [c0, c|cos α|, c|sin α|, least "
        "mm]: (c0 + ...) d, at least the mm."
    )


class TimberLimitState(_Group):
    """Alpha 9 C6, ``timber.method = "partialFactors"``: limit state design of timber members
    by the strength classes, kmod by service class and load duration, γM, kdef and the member
    checks (bending, shear, axial, combined, buckling, lateral-torsional stability)."""

    classes: dict[str, TimberStrengthClass] = Field(min_length=1)
    gammaM: dict[str, Positive] = Field(description="γM by kind (solid, glulam).")
    kmod: dict[str, dict[str, Positive]] = Field(
        description="kmod by kind -> service class (1, 2, 3) and load duration -> value: keys "
        "'<service class>.<duration>'."
    )
    kdef: dict[str, dict[str, Positive]] = Field(description="kdef by kind -> service class.")
    durations: dict[str, str] = Field(
        description="Analysis case code -> load-duration class (permanent, long, medium, short, "
        "instantaneous); a case not listed: permanent (the conservative class)."
    )
    durationOrder: list[str] = Field(
        min_length=1, description="Load-duration classes from the longest to the shortest."
    )
    defaultClass: str = Field(description="Strength class when the material names none.")
    defaultServiceClass: Literal["1", "2", "3"] = "1"
    kcr: dict[str, Share] = Field(description="kcr of the shear width by kind.")
    depthFactor: dict[str, tuple[Positive, Positive, Positive]] = Field(
        description="kh = min((reference / h)^exponent, max) by kind: [reference, exponent, max]."
    )
    km: Share = Field(description="km of rectangular sections (biaxial bending).")
    betaC: dict[str, Share] = Field(description="βc of the straightness by kind.")
    relativeSlenderness: Share = Field(description="λrel,m <= this: kcrit = 1 ...")
    lateralTorsional: tuple[Positive, Positive, Positive] = Field(
        description="kcrit = a - b λrel,m up to c, then 1 / λrel,m²."
    )
    columnPlateau: Share = Field(description="λrel <= this: no buckling reduction.")
    criticalBending: Positive = Field(
        description="σm,crit = this b² E0,05 / (h lef) (rectangular softwood)."
    )
    joints: TimberDowelJoints | None = Field(
        default=None,
        description="Batch Y: dowel-type fasteners (bolts, dowels, nails, screws) by the yield "
        "limit (Johansen) equations, the effective number in a row and the slip moduli.",
    )
    serviceability: TimberServiceability | None = Field(
        default=None,
        description="Batch Y: the instantaneous and final deflections with kdef and the "
        "vibration of residential floors.",
    )
    screws: TimberLimitStateScrews | None = Field(
        default=None,
        description="Screwed joints (timber or steel side plates): the screw-only values, with the "
        "joints group; None: not covered.",
    )
    clauses: dict[str, str] = Field(default_factory=dict)


class SpacingRule(_Group):
    """A least spacing or end/edge distance of a fastener [mm], at the angle α between the
    force and the grain: max((A + B |cos α| + C |sin α|) d, sinMm |sin α|, minD d, minMm)."""

    terms: tuple[float, float, float] = Field(
        description="[A, B, C] of (A + B |cos α| + C |sin α|) d."
    )
    sinMm: float = Field(default=0.0, ge=0, description="A distance [mm] × |sin α| (or 0).")
    minD: float = Field(default=0.0, ge=0, description="At least this × d.")
    minMm: float = Field(default=0.0, ge=0, description="At least this [mm].")


class FastenerSpacing(_Group):
    """The least spacings and distances of one fastener kind: a1 (along the grain), a2 (across
    it), a3t / a3c (loaded / unloaded end), a4t / a4c (loaded / unloaded edge); ``large``
    replaces rules from ``largeFrom`` [mm] diameter up."""

    a1: SpacingRule
    a2: SpacingRule
    a3t: SpacingRule
    a3c: SpacingRule
    a4t: SpacingRule
    a4c: SpacingRule
    largeFrom: Positive | None = Field(default=None, description="[mm]")
    large: dict[str, SpacingRule] = Field(default_factory=dict)


class TimberDowelJoints(_Group):
    """Batch Y: joints with dowel-type fasteners, per shear plane. The embedment strength
    fh,0,k = a (1 - b d) ρk (bolts, dowels, pre-drilled nails) or a ρk d^c (nails without
    pre-drilling), at an angle α to the grain fh,0,k / (k90 sin²α + cos²α) with k90 = e + f d by
    wood kind; the yield moment My,Rk = m fu,k d^n; the yield limit modes of timber-to-timber
    and steel-to-timber joints in single or double shear with the rope effect at most a share
    of the Johansen part; a row of bolts along the grain counts as nef = min(n, n^p (a1 /
    (q d))^r); the slip modulus Kser = ρm^1.5 d^s / u (per shear plane), × steelFactor for steel
    side plates, Ku = ultimateShare Kser."""

    gammaM: Positive = Field(description="γM of connections.")
    embedment: tuple[Positive, Positive] = Field(
        description="fh,0,k = a (1 - b d) ρk [MPa, d mm, ρk kg/m³]: [a, b]."
    )
    nailEmbedment: tuple[Positive, float] = Field(
        description="Nails without pre-drilling: fh,k = a ρk d^c: [a, c]."
    )
    k90: dict[str, tuple[Positive, Positive]] = Field(
        description="k90 = e + f d by wood kind (softwood, lvl, hardwood): [e, f]."
    )
    yieldMoment: tuple[Positive, Positive] = Field(
        description="My,Rk = m fu,k d^n [N·mm]: [m, n] (bolts, dowels, round nails)."
    )
    modeFactors: tuple[Positive, Positive] = Field(
        description="The coefficients of the mixed modes (one hinge, two hinges): [1.05, 1.15]."
    )
    ropeShare: dict[str, Annotated[float, Field(ge=0, le=1)]] = Field(
        description="The rope effect at most this share of the Johansen part, by fastener "
        "(bolt, dowel, nail, screw)."
    )
    groupFactor: tuple[Positive, Positive, Positive] = Field(
        description="nef = min(n, n^p (a1 / (q d))^r) of bolts and dowels in a row along the "
        "grain: [p, q, r]."
    )
    slip: dict[str, tuple[Positive, Positive]] = Field(
        description="Kser = ρm^1.5 d^s / u [N/mm] by fastener (dowel, bolt, nailPredrilled, "
        "nail): [s, u]."
    )
    thinPlateShare: Positive = Field(
        description="Thin steel plate in single shear: the embedment mode this fh t1 d."
    )
    steelFactor: Positive = Field(description="Kser × this for steel-to-timber joints.")
    ultimateShare: Share = Field(description="Ku = this Kser (ultimate limit state analysis).")
    spacing: dict[str, FastenerSpacing] | None = Field(
        default=None,
        description="Least spacings and end/edge distances by fastener (bolt, dowel, "
        "nailPredrilled, nail); None: not covered (not checked).",
    )


class TimberServiceability(_Group):
    """Batch Y: deflections and floor vibration of timber members. w_fin = w_inst,G (1 + kdef) +
    w_inst,Q1 (1 + ψ2 kdef) against L / the limits; residential floors: f1 = π / (2 l²)
    √((EI)l / m) above ``frequencyMin``, the point load deflection w/F <= a and the unit impulse
    velocity v = 4 (0.4 + 0.6 n40) / (m b l + 200) <= b^(f1 ζ - 1), n40 = (((40 / f1)² - 1)
    (b / l)^4 (EI)l / (EI)b)^0.25."""

    instantaneous: Positive = Field(description="w_inst <= L / this (variable action).")
    netFinal: Positive = Field(description="w_net,fin <= L / this.")
    final: Positive = Field(description="w_fin <= L / this.")
    frequencyMin: Positive = Field(description="Floors below this f1 [Hz] need a special study.")
    pointDeflection: Positive = Field(description="a: w under 1 kN <= this [mm/kN].")
    impulseBase: Positive = Field(description="b of the impulse velocity limit (paired with a).")
    damping: Share = Field(description="Modal damping ratio ζ.")


# ───────────────────────────── masonry (partial factors) ─────────────────────────────


class MasonryUnitGroup(_Group):
    """K, α, β of fk = K fb^α fm^β for one unit group and mortar kind."""

    K: Positive
    alpha: Positive
    beta: Positive


class MasonryPartialFactors(_Group):
    """Alpha 9 C6, ``masonry.method = "partialFactors"``: unreinforced (and reinforced) walls by
    the characteristic compressive strength fk, γM, the capacity reduction Φ at the top,
    bottom and mid-height and the shear strength fvk."""

    gammaM: Positive = Field(description="γM of masonry (class of execution as the pack sets).")
    gammaS: Positive = Field(description="γS of reinforcing steel.")
    unitGroups: dict[str, MasonryUnitGroup] = Field(
        description="K, α, β by '<unit kind>.<group>' (clay.1, concrete.2 ...)."
    )
    groupOf: dict[str, str] = Field(
        description="Unit group by the material's units (solid, hollow): SAEngine practice."
    )
    defaultMortar: Positive = Field(
        description="fm [MPa] when the material's mortar grade is not known (the safe side)."
    )
    shapeFactor: Positive = Field(
        default=1.0, description="fb = this × the unit's mean compressive strength (δ)."
    )
    fbMax: Positive = Field(description="fb taken at most this [MPa] ...")
    fmMax: Positive = Field(description="... fm at most this, and at most fmShare fb.")
    fmShare: Positive
    fvk0: dict[str, list[tuple[float, Positive]]] = Field(
        description="fvk0 [MPa] by unit kind: [[mortar fm from [MPa], fvk0], ...] ascending."
    )
    shearCompression: Share = Field(description="fvk = fvk0 + this σd ...")
    shearMax: Share = Field(description="... <= this fb.")
    eccentricityMin: Share = Field(description="ei >= this t.")
    heightEccentricity: Positive = Field(description="einit = hef / this.")
    endReduction: Positive = Field(description="Φi = 1 - this ei / t.")
    slendernessMax: Positive = Field(description="hef / tef at most this.")
    restraint: dict[str, Positive] = Field(
        description="ρn of the effective height: 'braced' (restrained top and bottom), "
        "'unbraced' (a free top)."
    )
    creep: Positive = Field(description="φ∞ of ek = 0.002 φ∞ (hef/tef) √(t em).")
    creepFrom: Positive = Field(description="ek = 0 while hef/tef <= this.")
    elasticModulus: Positive = Field(description="E = this fk.")
    stressBlock: tuple[Positive, Positive] = Field(
        description="Reinforced: the rectangular block fd over a x: [a, ε_mu (per mille)]."
    )
    clauses: dict[str, str] = Field(default_factory=dict)


# ───────────────────────────── aluminium (partialFactors / lrfdBuckling) ─────────────────────────────


class AluminiumAlloy(_Group):
    """One alloy and temper: strengths and buckling class (partialFactors or lrfdBuckling)."""

    label: str
    thicknessMax: Positive | None = Field(default=None, description="Up to this thickness [mm].")
    f0: Positive | None = Field(default=None, description="0.2 % proof strength [MPa].")
    fu: Positive | None = Field(default=None, description="Ultimate tensile strength [MPa].")
    rhoHazProof: Share | None = Field(default=None, description="ρo,haz = fo,haz / fo.")
    rhoHazUltimate: Share | None = Field(default=None, description="ρu,haz = fu,haz / fu.")
    bucklingClass: Literal["A", "B"] | None = None
    Ftu: Positive | None = Field(
        default=None, description="Minimum tensile ultimate strength [MPa]."
    )
    Fty: Positive | None = Field(default=None, description="Minimum tensile yield strength [MPa].")
    Fcy: Positive | None = Field(
        default=None, description="Minimum compressive yield strength [MPa]."
    )
    Fsu: Positive | None = Field(default=None, description="Minimum shear ultimate strength [MPa].")
    Ftuw: Positive | None = Field(
        default=None, description="Welded tensile ultimate strength [MPa]."
    )
    Ftyw: Positive | None = Field(default=None, description="Welded tensile yield strength [MPa].")
    Fcyw: Positive | None = Field(
        default=None, description="Welded compressive yield strength [MPa]."
    )
    Fsuw: Positive | None = Field(default=None, description="Welded shear ultimate strength [MPa].")
    temperClass: Literal["artificiallyAged", "other"] | None = Field(
        default=None, description="Buckling-constant temper class."
    )
    kt: Positive = Field(default=1.0, description="Tension coefficient kt (rupture Ftu / kt).")


class AluminiumClassLimits(_Group):
    """β/ε limits [class 1, class 2, class 3] by element and buckling class (ε = √(ref/f0))."""

    epsilonReference: Positive
    internal: dict[str, tuple[Positive, Positive, Positive]]
    outstand: dict[str, tuple[Positive, Positive, Positive]]


class AluminiumLocalBuckling(_Group):
    """ρc = C1 / (β/ε) - C2 / (β/ε)² of class 4 elements by element and buckling class."""

    internal: dict[str, tuple[Positive, Positive]]
    outstand: dict[str, tuple[Positive, Positive]]


class AluminiumBuckling(_Group):
    """α and λ̄0 of flexural buckling by buckling class; of lateral-torsional buckling by the
    section class."""

    flexural: dict[str, tuple[Positive, float]]
    lateralTorsional: dict[str, tuple[Positive, float]]
    interaction: tuple[Positive, Positive, Positive] = Field(
        description="Exponents ξ of the combined checks: [axial (major), axial (minor), "
        "bending] (the conservative values)."
    )


class AluminiumBucklingFormula(_Group):
    """Formula coefficients for buckling constants B, D and intercept C in SI [MPa]."""

    multiplier: Positive = 1.0
    exponent: Positive
    reference: Positive | None = None
    divisor: Positive | None = None
    dDivisor: Positive
    dFactor: Positive = 1.0
    dExponent: Positive = 0.5
    cFactor: Positive | None = None

    @model_validator(mode="after")
    def _check_b_term(self) -> AluminiumBucklingFormula:
        if self.reference is None and self.divisor is None:
            raise ValueError("either 'reference' or 'divisor' must be set")
        return self


class AluminiumTemperBuckling(_Group):
    """Buckling constant formulas and postbuckling coefficients of one temper class."""

    column: AluminiumBucklingFormula
    flatCompression: AluminiumBucklingFormula
    flatFlexure: AluminiumBucklingFormula
    shear: AluminiumBucklingFormula
    roundCompression: AluminiumBucklingFormula
    roundFlexure: AluminiumBucklingFormula
    k1: Positive
    k2: Positive


class AluminiumLrfdPhi(_Group):
    """LRFD resistance factors φ for aluminium members."""

    tensionYield: Share
    tensionRupture: Share
    compression: Share
    flexure: Share
    shear: Share


class AluminiumElementFactors(_Group):
    """Element slenderness multipliers, shape caps and round-tube divisors."""

    oneEdgeCompression: Positive
    bothEdgesCompression: Positive
    bothEdgesFlexure: Positive
    oneEdgeFlexure: Positive
    shearWeb: Positive
    flexureShapeCap: Positive = 1.5
    flexureWebK1: Positive = 0.5
    flexureWebK2: Positive = 2.04
    roundElasticDivisor: Positive = 16.0
    roundImperfectionDivisor: Positive = 35.0
    shearYieldFactor: Share = 0.6


class AluminiumLrfdBuckling(_Group):
    """LRFD buckling method parameters for aluminium members."""

    phi: AluminiumLrfdPhi
    bucklingConstants: dict[Literal["artificiallyAged", "other"], AluminiumTemperBuckling]
    weldedBucklingClass: Literal["artificiallyAged", "other"] = "other"
    elements: AluminiumElementFactors
    netTension: Share = 1.0


class AluminiumBolt(_Group):
    """A bolt material of aluminium joints."""

    fub: Positive | None = Field(default=None, description="Ultimate strength of the bolt [MPa].")
    alphaV: Share | None = Field(
        default=None, description="Fv,Rd = αv fub A / γM2 (A the stress area)."
    )
    fsu: Positive | None = Field(
        default=None, description="Shear ultimate strength of the bolt [MPa]."
    )
    stressArea: Share = Field(
        default=0.78, description="The threaded part's stress area As = this × π d² / 4."
    )


class AluminiumJoints(_Group):
    """Alpha 9 L7: bolted and welded joints of aluminium members."""

    gammaM2: Positive | None = Field(
        default=None, description="γM2 of bolts and the members' bearing."
    )
    gammaMw: Positive | None = Field(
        default=None, description="γMw of welds and the heat-affected zone."
    )
    bolts: dict[str, AluminiumBolt] = Field(min_length=1)
    bearingK1Max: Positive | None = Field(
        default=None, description="k1 = min(2.8 e2/d0 - 1.7, this)."
    )
    holeClearance: float = Field(ge=0, description="d0 = d + this [mm].")
    weldStrength: dict[str, Positive] = Field(
        description="fw or Fsw [MPa] of the weld metal by '<alloy key>|<filler>' or '<filler>'."
    )
    weldCriterion: Positive = Field(
        default=3.0, description="Fillet welds: √(σ⊥² + this (τ⊥² + τ∥²)) ≤ fw / γMw."
    )
    phiBolt: Share | None = Field(
        default=None, description="LRFD resistance factor for bolt shear."
    )
    phiBearing: Share | None = Field(
        default=None, description="LRFD resistance factor for bearing."
    )
    phiWeld: Share | None = Field(
        default=None, description="LRFD resistance factor for fillet welds and HAZ."
    )
    bearingEdgeFactor: Positive = Field(
        default=1.0, description="Bearing edge distance multiplier."
    )
    bearingMaxFactor: Positive = Field(
        default=2.0, description="Maximum bearing length factor on d."
    )


class AluminiumTable(TableModel):
    """Aluminium members and joints (partialFactors or lrfdBuckling)."""

    method: Literal["partialFactors", "lrfdBuckling"] = "partialFactors"
    gammaM1: Positive | None = None
    gammaM2: Positive | None = None
    modulus: Positive = Field(description="E [MPa].")
    shearModulus: Positive = Field(description="G [MPa].")
    density: Positive = Field(description="[kg/m³].")
    alloys: dict[str, AluminiumAlloy] = Field(min_length=1)
    classes: AluminiumClassLimits | None = None
    localBuckling: AluminiumLocalBuckling | None = None
    buckling: AluminiumBuckling | None = None
    netTension: Share | None = Field(default=None, description="Nu,Rd = this Anet fu / γM2.")
    shearSlenderness: Positive | None = Field(
        default=None, description="hw/tw <= this ε: no shear buckling."
    )
    lrfdBuckling: AluminiumLrfdBuckling | None = None
    # Alpha 9 L7: joints (None: aluminium joints are not covered).
    joints: AluminiumJoints | None = None
    clauses: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_method_fields(self) -> AluminiumTable:
        if self.method == "partialFactors":
            missing = [
                name
                for name in (
                    "gammaM1",
                    "gammaM2",
                    "classes",
                    "localBuckling",
                    "buckling",
                    "netTension",
                    "shearSlenderness",
                )
                if getattr(self, name) is None
            ]
            if missing:
                raise ValueError(f"partialFactors requires: {', '.join(missing)}")
            for key, alloy in self.alloys.items():
                for field_name in ("f0", "fu", "rhoHazProof", "rhoHazUltimate", "bucklingClass"):
                    if getattr(alloy, field_name) is None:
                        raise ValueError(f"alloy '{key}' missing '{field_name}' for partialFactors")
            if self.joints is not None:
                for field_name in ("gammaM2", "gammaMw", "bearingK1Max"):
                    if getattr(self.joints, field_name) is None:
                        raise ValueError(f"joints missing '{field_name}' for partialFactors")
                for bkey, bolt in self.joints.bolts.items():
                    if bolt.fub is None or bolt.alphaV is None:
                        raise ValueError(
                            f"bolt '{bkey}' missing 'fub' or 'alphaV' for partialFactors"
                        )
        elif self.method == "lrfdBuckling":
            if self.lrfdBuckling is None:
                raise ValueError("lrfdBuckling requires 'lrfdBuckling' settings")
            for tclass in ("artificiallyAged", "other"):
                if tclass not in self.lrfdBuckling.bucklingConstants:
                    raise ValueError(f"lrfdBuckling.bucklingConstants missing '{tclass}'")
            for key, alloy in self.alloys.items():
                for field_name in (
                    "Ftu",
                    "Fty",
                    "Fcy",
                    "Fsu",
                    "Ftuw",
                    "Ftyw",
                    "Fcyw",
                    "temperClass",
                ):
                    if getattr(alloy, field_name) is None:
                        raise ValueError(f"alloy '{key}' missing '{field_name}' for lrfdBuckling")
            if self.joints is not None:
                for field_name in ("phiBolt", "phiBearing", "phiWeld"):
                    if getattr(self.joints, field_name) is None:
                        raise ValueError(f"joints missing '{field_name}' for lrfdBuckling")
                for bkey, bolt in self.joints.bolts.items():
                    if bolt.fsu is None:
                        raise ValueError(f"bolt '{bkey}' missing 'fsu' for lrfdBuckling")
        return self
