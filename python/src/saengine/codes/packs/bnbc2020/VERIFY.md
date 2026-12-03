# BNBC 2020 pack: values to verify

The BNBC 2020 values of this pack were transcribed from the code text with their pages. This
file lists the values that are **not** BNBC's own: the methods of other codes and references the
pack uses where BNBC 2020 requires a check but gives no method (alpha 9 track P7), and the ASCE/SEI
7-05 Chapter 15 values BNBC Sec 2.5.18 adopts. They were entered from knowledge of the sources,
without a copy at hand: check each against the printed document. "Check" marks the ones the
author is less sure of.

## Floor vibration (`floorVibration`; BNBC Part 6 Sec 1.4.2(e) p. 495, 10.12.5 p. 1375)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| FV1 | frequencyConstant | 0.18 (fn = 0.18 √(g/Δ)) | AISC DG11 2nd ed. Eq 3-3 | Sure |
| FV2 | walkingAcceleration.force | 0.29 kN (65 lb) | AISC DG11 Eq 4-1 | Sure |
| FV3 | walkingAcceleration.decay | 0.35 | AISC DG11 Eq 4-1 | Sure |
| FV4 | walkingAcceleration.minimumFrequency / maximumFrequency | 3 Hz / 9 Hz | AISC DG11 Ch 4 (validity) | Check |
| FV5 | walkingAcceleration.damping | 0.01 bare, 0.02 ceilings, 0.025 furnished, 0.05 partitions | AISC DG11 2nd ed. Table 4-2 | Check |
| FV6 | walkingAcceleration.panelBays | 1.0 bay | SAEngine practice (DG11 B ≤ 2/3 floor width gives more) | Practice |
| FV7 | occupancies.*.accelerationLimit | 0.5 % offices, residences, hospitals; 0.25 % critical; 1.5 % shopping, indoor walkways | AISC DG11 Table 4-1 (critical: SAEngine practice) | Check |
| FV8 | occupancies.*.serviceLive | 0.5 kPa offices, 0.3 kPa residences, 0 shopping | AISC DG11 Sec 4.1 (11 psf, 6 psf) | Check |
| FV9 | responseFactor.walkerWeight | 746 N | SCI P354 (76 kg) | Check |
| FV10 | responseFactor.pace | 1.8 - 2.2 Hz | SCI P354 Table 3.1, harmonic 1 | Check |
| FV11 | responseFactor.harmonics | r1 = 0.436(fp - 0.95), r2 = 0.006(2fp + 12.3), r3 = 0.007(3fp + 5.2), r4 = 0.007(4fp + 2.0) | SCI P354 Table 3.1 (Arup / Young 2001) | Check |
| FV12 | responseFactor.highFrequency | 10 Hz | SCI P354 / CCIP-016 | Check |
| FV13 | responseFactor.baseAcceleration | 0.005 m/s² rms | ISO 10137 base curve (4-8 Hz) | Sure |
| FV14 | responseFactor.impulse, impulsePace, impulseFrequency, impulseWeight | 54 fp^1.43 / fn^1.30 × Q/700 N·s | CCIP-016 effective impulse | Check |
| FV15 | responseFactor.stepLength, modalShare | 0.75 m, 0.25 of one bay | SAEngine practice (simply supported panel) | Practice |
| FV15a | responseFactor.spread | adjacentShare 0.5, maxBays 4, minimumSpanRatio 0.7: modal mass = modalShare × bay mass × (1 + 0.5 (nx - 1)) × (1 + 0.5 (ny - 1)), n the bays continuous with the panel along its row of supports (to the slab's free edges, adjacent spans ≥ 0.7 × the panel's, at most 4) | SAEngine practice after SCI P354 Sec 7.3 Eq 44-46 (effective floor area over up to 4 bays each way, capped at the bays present) and AISC DG11 2nd ed. Ch 4 (continuous panel weight × 1.5 when the adjacent span ≥ 0.7 × the span); a single bay keeps 0.25 of one bay | Practice |
| FV16 | responseFactor.damping | 0.015 bare, 0.02 ceilings, 0.03 furnished, 0.045 partitions | CCIP-016 | Check |
| FV17 | occupancies.*.responseLimit | 4 office, residential, shopping; 2 hospital ward; 1 critical; 8 walkway | ISO 10137:2007 Annex C, SCI P354 Table 5.1 | Check |

## Wind comfort (`windComfort`; BNBC Part 6 Sec 10.12.6 p. 1376)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| WC1 | response | along-wind σ = 0.85 φ ρ B h Cfx V̄z̄² Iz̄ K R / m1, K = 1.65^ᾱ/(ᾱ + ξ + 1) | ASCE 7-05 Commentary C6.5.8 | Check (ᾱ or α̂ in K) |
| WC2 | mriTerms | V_T/V_50 = 0.36 + 0.10 ln(12 T) | ASCE 7-05 Commentary C6.5.5 | Sure |
| WC3 | referencePeriod | 50 years | BNBC 2020 Part 6 Sec 2.4.2 (p. 516) | Sure |
| WC4 | returnPeriod | 10 years | SAEngine practice (tall-building criteria) | Practice |
| WC5 | airDensity | 1.25 kg/m³ | SAEngine practice | Practice |
| WC6 | duration, peakConstant | 3600 s, 0.5772 | ASCE 7-05 Eq 6-9 (gR) | Sure |
| WC7 | damping | 0.015 concrete, 0.01 steel | SAEngine practice (serviceability damping) | Practice |
| WC8 | limits | 15 / 18 / 25 milli-g residential / hotel / office (10-year peak) | Isyumov 1993; CTBUH practice | Check |

## Non-building structures (`nonBuilding`; BNBC Part 6 Sec 2.5.18 p. 669 → ASCE/SEI 7-05 Ch 15)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| NB1 | supportedShare | 25 % | BNBC Sec 2.5.15 (p. 653); ASCE 7-05 15.3.1 | Sure |
| NB2 | rigidPeriod, rigidFactor | 0.06 s, 0.30 SDS W I | ASCE 7-05 15.4.2 | Sure |
| NB3 | minimumCoefficient | 0.044 SDS I ≥ 0.03 | ASCE 7-05 15.4.1(2) | Check (7-05 wording) |
| NB4 | elevatedTankBraced | R 3, Ω0 2, Cd 2.5 | ASCE 7-05 Table 15.4-2 | Check |
| NB5 | elevatedTankUnbraced | R 2, Ω0 2, Cd 2.5 | Table 15.4-2 | Check |
| NB6 | horizontalVessel | R 3, Ω0 2, Cd 2.5 | Table 15.4-2 | Check |
| NB7 | trussedTower | R 3, Ω0 2, Cd 2.5 | Table 15.4-2 | Check |
| NB8 | cantileverColumn | R 2, Ω0 2, Cd 2 | Table 15.4-2 | Check |
| NB9 | signBillboard | R 3.5, Ω0 1.75, Cd 3 (US pack: 3.0) | Table 15.4-2 | Check |
| NB10 | telecomTrussSteel / telecomPoleSteel | 3 / 1.5 / 3; 1.5 / 1.5 / 1.5 | Table 15.4-2 | Check |
| NB11 | coolingTower | R 3.5, Ω0 1.75, Cd 3 | Table 15.4-2 | Check |
| NB12 | steelStorageRack | R 4, Ω0 2, Cd 3.5 | Table 15.4-1 | Check |
| NB13 | otherSelfSupporting | R 1.25, Ω0 2, Cd 2.5 | Table 15.4-2 | Check |

## Laterally loaded piles (`foundations.piles.lateral.soilFailure`, `.pyAnalysis`; BNBC Sec 3.10.1.21 p. 752)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| LP1 | soilFailure.passiveCohesive, cohesiveGap | 9 cu D below 1.5 D | Broms 1964a | Sure |
| LP2 | soilFailure.passiveGranular | 3 Kp γ' D z | Broms 1964b | Sure |
| LP3 | soilFailure.factorOfSafety | 2.5 | SAEngine practice | Practice |
| LP4 | soilFailure.averagingDepth | 10 D | SAEngine practice | Practice |
| LP5 | pyAnalysis.clayJ | 0.5 | Matlock 1970 | Sure |
| LP6 | pyAnalysis.stiffClayCu | 96 kPa | SAEngine practice (stiff clay band) | Practice |
| LP7 | pyAnalysis.strain50 | ε50 0.02 / 0.01 / 0.007 / 0.005 / 0.004 up to cu 24 / 48 / 96 / 192 / 383 kPa | Reese & Van Impe | Check |
| LP8 | pyAnalysis.sandModulus | k above / below water: φ 28: 6.8 / 5.4, 32: 24.4 / 16.3, 36: 61 / 34, 40: 81 / 45 MN/m³ | API RP 2GEO figure (digitised from memory) | Check |
| LP9 | pyAnalysis.sandCoefficient | A = 3 - 0.8 z/D ≥ 0.9 | API RP 2GEO (static) | Sure |
| LP10 | pyAnalysis.inertiaFactor | 1.0 (gross EI) | SAEngine practice | Practice |

## Embedded walls (`embeddedWalls`; BNBC Part 6 Sec 3.12 p. 797)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| EW1 | passiveFactor | 2.0 | CIRIA Report 104 (Padfield & Mair 1984) | Check |
| EW2 | embedmentIncrease | 1.2 | Blum's simplification (fixed earth) | Sure (practice) |
| EW3 | freeEarthIncrease | 1.0 | with the factor on Kp | Practice |
| EW4 | minimumSurcharge | 10 kPa | CIRIA C580 / EN 1997-1 practice | Check |
| EW5 | overdigShare, overdigMax | 10 % of H, 0.5 m | EN 1997-1 9.3.2.2 | Sure |

## Wall surcharges (`wallSurcharges`; BNBC Part 6 Sec 2.6.5.1 p. 683)

BNBC 2020 asks for an allowance for surcharge due to fixed or moving loads on basement walls and gives no load model: road and rail traffic are not covered (the Soil Report buttons say so and take the engineer's surcharge instead).

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| WS1 | traffic | null (not covered) | Part 6 Sec 2.6.5.1 (p. 683): allowance, no model | Sure |
| WS2 | railway | null (not covered) | Part 6 Sec 2.6.5.1 (p. 683) | Sure |
| WS3 | compaction.method | ingold: γz/Ka to zc = Ka√(2P/(πγ)), √(2Pγ/π) to hc = √(2P/(πγ))/Ka, then Ka γ z; P the plant's line load (engineer's input) | Ingold (1979), Géotechnique 29(3); SAEngine practice where the code gives no method | Practice |

## Excavation support (`excavationSupport`; BNBC Part 6 Sec 3.12 p. 797, Sec 3.16 p. 805; alpha 9 P1)

BNBC 2020 asks for retained excavation sides and names sheet piles with tie-back anchors without
a method: every value below except ES2 and ES16 is SAEngine practice.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| ES1 | analysis | subgradeReaction: elastic-plastic springs, each stage on the total deflection, supports from their placing | SAEngine practice | Practice |
| ES2 | analyses[0] | characteristic soil, effects × hFactor 1.6 | BNBC Part 6 Sec 2.7.3.1 (p. 685): 1.6H | Check (1.6H on the effects of a characteristic soil-structure analysis) |
| ES3 | earthPressure.activeMethod / passiveMethod | coulomb / coulomb, horizontal components | SAEngine practice | Practice |
| ES4 | earthPressure.activeFriction | δa = 2/3 φ' | CIRIA C580, BS 8002 practice (from memory) | Check |
| ES5 | earthPressure.passiveFriction | δp = 1/3 φ' (Coulomb overestimates Kp above about φ'/3) | SAEngine practice | Check |
| ES6 | earthPressure.minimumFluid | 5 kN/m³ × z behind the wall | CIRIA C580 4.1.3 (from memory) | Check |
| ES7 | earthPressure.stripFactor | 1.0 (a flexible wall; 2.0 for an unyielding one) | Boussinesq, SAEngine practice | Check |
| ES8 | subgrade.method, schmittCoefficient | schmitt, 2.1 | Schmitt (1995), kh = 2.1 Eoed^(4/3) / EI^(1/3) | Check |
| ES9 | subgrade.poisson | 0.3 | SAEngine practice | Practice |
| ES10 | subgrade.granularModulus | φ' 28/32/36/40° → E 10/25/50/80 MPa | SAEngine practice (typical ranges) | Unsure |
| ES11 | subgrade.cohesiveModulus | E = 300 cu | SAEngine practice | Unsure |
| ES12 | subgrade.tabulatedGranular, tabulatedCohesive | φ' 28/32/36/40° → 10/25/50/80 MN/m³; 80 cu | SAEngine practice (Terzaghi 1955 order of magnitude) | Unsure |
| ES13 | subgrade.concreteStiffness | 0.7 × uncracked EI | SAEngine practice | Check |
| ES14 | subgrade.soldierPassiveWidth | 3 × flange width (≤ spacing) | FHWA / Broms arching practice | Check |
| ES15 | struts.temperatureRange, temperatureRestraint, expansion, temperatureFactor | 15 °C, 0.5, 1.2e-5 /°C, 1.0 | CIRIA C517 practice (ΔT for Bangladesh SAEngine's) | Unsure |
| ES16 | struts.selfWeightFactor | 1.2 | BNBC Part 6 Sec 2.7.3.1: 1.2D | Sure |
| ES17 | struts.effectiveLength, symmetricShare | K 1.0; half the strut's length shortens | SAEngine practice | Practice |
| ES18 | struts.walerMoment, walerShear | w s²/10, 0.6 w s | continuous-beam coefficients | Practice |
| ES19 | anchors.tendonFactor, groundFactor (permanent) | 1.4, 2.0 (2.0, 3.0) | BS 8081:2015 minimum factors of safety (from memory) | Check |
| ES20 | anchors.proofFactor (permanent), lockOffShare, testTendonLimit | 1.25 (1.5), 1.1, 0.8 fpk A | BS 8081 practice (from memory) | Check |
| ES21 | anchors.freeLengthMin, fixedLengthMin, fixedLengthMax | 5 m, 3 m, 10 m | BS 8081 practice | Check |
| ES22 | anchors.wedgeClearance, wedgeClearanceMin | 0.2 H, 1.5 m | FHWA GEC No. 4 | Check |
| ES23 | anchors.groutDiameter | 150 mm | SAEngine practice | Practice |
| ES24 | anchors.bondGranular | φ' 28/32/36/40° → τ 100/200/300/400 kPa | PTI DC35.1 ranges (mid values, from memory) | Unsure |
| ES25 | anchors.bondCohesive, bondCohesiveMax | 0.35 cu, 250 kPa | BS 8081 α for stiff clay (from memory) | Check |
| ES26 | anchors.stiffnessLength | free + 0.5 × fixed length | PTI apparent free length | Practice |
| ES27 | heave.basalFactor, basalNcMax | 1.5, Nc ≤ 9 | Bjerrum & Eide (1956), Skempton's Nc | Check |
| ES28 | heave.pipingFactor | 2.0 on Harr's exit gradient | Harr (1962) | Check |
| ES29 | deflectionShare | 0.5 % of the excavation depth (reported) | SAEngine practice | Practice |
| ES30 | sheet pile U sections (saengine.library.sheet_piles) | 400×100×10.5: W 874 cm³/m, I 8 740 cm⁴/m, 120 kg/m²; 400×125×13: 1 340, 16 800, 150; 400×170×15.5: 2 270, 38 600, 190; 600×130×10.3: 1 000, 13 000, 102; 600×180×13.4: 1 800, 32 400, 136; 600×210×18: 2 700, 56 700, 176 | JIS A 5523 / A 5528 types II-IV, IIw-IVw (from memory) | Check |
| ES31 | sheet pile Z sections | generic nominal W 1 100-3 000 cm³/m, I ≈ W h / 2 | SAEngine nominal | Unsure (use the supplier's) |

## Alpha 9 P2: the creep and shrinkage forces case

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| P2B1 | combinations.creepShrinkage | 1.2D + 1.2CS + 1.6L + 0.5Lr | Part 6 Sec 2.7.3.1 combination 2, 1.2(D + F + T), T including creep and shrinkage (Sec 2.1 notation, part 1 p. 525) | Sure |
| P2B2 | concreteTime (no ageing, no analysis) | χ = 0.8 generic for the forces' relaxation; superposition for the shortening (B25 unchanged) | SAEngine practice | Practice |

## Alpha 9 P4: assessment and retrofit of existing buildings (existing)

BNBC 2020 asks for the structural analysis of an existing building (Part 10 Sec 1.3.2, gazette p.
5003) and names seismic strengthening and retrofitting (Part 7 Sec 5.10.3-5.10.4, gazette pp.
4506-4507) without a method or values. Every value of `existing.json` is SAEngine practice on the
ASCE 41-17 basis: the same values as the aci318-asce7-22 pack's P4U1-P4U30 (see its VERIFY.md).

| # | Key | Value | Clause | Confidence |
|---|---|---|---|---|
| P4B1 | existing.sources.requirement | the existing building investigated and analysed by professionals; it supports the Part 6 loads | BNBC 2020 Part 10 Sec 1.3.1-1.3.2 (gazette p. 5003) | Sure |
| P4B2 | existing.sources.liveLoads | detail engineering assessment of factory buildings: 3 kN/m² manufacturing, 6 kN/m² storage; retrofit design with Part 6 loads | BNBC 2020 Part 10 Sec 1.3.2.3 | Sure (cited, not applied: the area loads are the project's) |
| P4B3 | existing.linear.hazards | DBE (scale 1.0) at LS, MCE (1.5 × DBE) at CP | BNBC 2020 Part 6 Sec 2.5.2.1 (gazette p. 3186: the design basis earthquake is 2/3 of the MCE) | Sure for the 1.5; SAEngine practice for the levels |
| P4B4 | all other values | as the US pack's P4U1-P4U30 | ASCE 41-17, ACI 440.2R-17, EN 1998-3 A.4.2.2 | SAEngine practice |

## Nonlinear stability (`nonlinearStability`) and the FE check of joints (`connectionFe`), alpha 9 L4 / L6

BNBC 2020 gives no geometrically and materially nonlinear analysis and no finite element design
of joints. These tables are SAEngine practice on the AISC 360 basis that Part 6 Chapter 10
adopts; the results label them so.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| L4B1 | bow.fixedRatio, sway.baseRatio | L/1000, L/500 | AISC 360-05 Appendix 7 Sec 7.3 (the basis of Part 6 Ch 10) | Practice (check the section) |
| L4B2 | yieldFactor, stiffnessFactor | 0.9 Fy, 0.9 E | AISC 360 Appendix 1 Sec 1.3 (later editions) | Practice |
| L4B3 | eigenmode, plates, hardeningRatio, path | as the US pack's L4U4 | SAEngine practice | Practice |
| L4B4 | cables.breakingShare | 0.741 | EN 1993-1-11 6.2 | Practice, unsure |
| L6B1 | plasticStrainLimit, yieldFactor, hardeningRatio | 5 %, 0.9, E/1000 | EN 1993-1-5 C.8; φ of Part 6 Ch 10 | Practice |
| L6B2 | classification | pinned ≤ 2, rigid ≥ 20 (× E Ib / Lb) | AISC 360-05 Commentary B3.6 | Practice (check) |
| L6B3 | bolts, welds | the pack's own connection rules (Part 6 Sec 10.10.3, 10.10.2) | BNBC 2020 Part 6 Ch 10 | Sure (reused) |

## Precast pieces (`precast`; alpha 9 L1; BNBC Part 6 Sec 6.10 pp. 987-992)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| L1B1 | bearing.spanDivisor | ln / 180 | BNBC 2020 Part 6 Sec 6.10.6.2.2(a) (p. 991) | Sure |
| L1B2 | bearing.minimum | 50 mm solid or hollow-core slabs, 75 mm beams and stemmed members | Sec 6.10.6.2.2(a) | Sure |
| L1B3 | bearing.padSetback | 13 mm from an unarmoured edge | Sec 6.10.6.2.2(b) | Sure |
| L1B4 | bearing.stressFactor | 0.85 f'c A1, φ of factors.phi.bearing (0.65) | Sec 6.10.6.2.1, 6.3.14 | Sure |
| L1B5 | dowel.method | shearFriction (Sec 6.4.5) | Sec 6.10.6.1.1 (p. 990) | Sure |
| L1B6 | connections.tensionShare | 0.2 Vu where none is entered | the corbel's least Nuc, Sec 6.4.7.3.4, applied to every bearing | SAEngine practice |
| L1B7 | integrity.diaphragm | 4.4 kN/m | Sec 6.10.5.1.2 (p. 988) | Sure |
| L1B8 | integrity.columnTension | 1.4 Ag [N] | Sec 6.10.5.1.3(a) (p. 989) | Sure |
| L1B9 | integrity.panelTies / panelTieForce | 2 ties of 44 kN per panel | Sec 6.10.5.1.3(b) | Sure |
| L1B10 | integrity.bearingWallStoreys, floorTies, floorTieSpacing, perimeterTie, perimeterEdge, verticalTies | 3 storeys; 22 kN/m; 3 m; 71 kN; 1.2 m; 44 kN/m | Sec 6.10.5.2.1-6.10.5.2.5 (pp. 989-990) | Sure (printed as requirements, not checked member by member) |
| L1B11 | handling.stripping | 1.3 flat removable forms, 1.4 false joints, 1.6 fluted, 1.7 sculptured (smooth form column) | PCI Design Handbook 8th ed., equivalent static load multipliers | Check (table number and the smooth-form column) |
| L1B12 | handling.yard / transport / erection | 1.2 / 1.5 / 1.2 | PCI Design Handbook 8th ed. | Check |
| L1B13 | handling.stripShare | f'ci = 0.7 f'c when not entered | none | SAEngine practice |
| L1B14 | handling.tension | 0.62 √f'ci / 1.5 (fr = 7.5 √f'ci psi) | PCI Design Handbook (cracking during handling, SF 1.5) | Check |
| L1B15 | handling.inserts | 2 / 4 / 2 inserts carry the load (two-point / four-point equalised / four-point rigid) | none (rigid four-point rigging: two inserts assumed) | SAEngine practice |
| L1B16 | handling.insertSafety | 4 on the insert's ultimate load | PCI Design Handbook (lifting devices) | Check |
| L1B17 | erection.windPressure | 0.5 kPa while erected | none (Sec 6.10.9.2 asks for bracing) | SAEngine practice |
| L1B18 | erection.overturningSafety | 1.5 | none | SAEngine practice |
| L1B19 | erection.hanging | FS 1.5, sweep L/960, insert tolerance 6 mm | Mast, PCI Journal 1989 and 1993; PCI sweep tolerance 1/8 in per 10 ft | Check |

## Floor response spectra (`floorSpectra`; alpha 9 L5)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| L5-1 | methods | timeHistory, spectrumToSpectrum (time history first when the run has one) | none in the code | SAEngine practice |
| L5-2 | broadening | ±15 % of the period | ASCE 4-16 Sec 6.2 / US NRC RG 1.122 practice | Check |
| L5-3 | damping | 2, 3, 5, 7 % computed; 5 % for the components | none | SAEngine practice |
| L5-4 | periods | 0.02-4 s, 120 on a log scale | none | SAEngine practice |
| L5-5 | direct.duration / iterations | 20 s strong motion (Davenport peak factor), 8 iterations of the density | none | SAEngine practice |
| L5-6 | components | F = Sa(Tc) Wc Ic / Rc within the nonstructural table's least and largest force; rigid (αc ≤ 1) at 0.06 s, flexible at the peak | the form of ASCE 7-16 Eq 13.3-4 / EN 1998-1 Eq 4.24 with the floor spectrum | SAEngine practice (off unless the project turns it on) |

## CFD wind tunnel (`cfdWind`; alpha 9 L3)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| L3-1 | directionStep | 30° | none in the code | SAEngine practice |
| L3-2 | roughness.A / B / C | z0 = 0.3 / 0.02 / 0.005 m | BNBC exposures A, B, C (Sec 2.4.6.3) read as ASCE 7 exposures B, C, D; typical z0 of ASCE 7-22 Commentary Table C26.7-1 | Check (the commentary's typical values and the exposure mapping) |
| L3-3 | lowerLimit | 0.8 of the code's base shear on each axis | after ASCE 7-22 Sec 31.4.3; BNBC Sec 2.4.16 has no limit | SAEngine practice |
| L3-4 | validation / clauses | Method 3 wind tunnel procedure, test conditions | Part 6 Sec 2.4.16, 2.4.16.2 (printed pp. 563-564, PDF pp. 566-567), Sec 1.5.3.5 (printed p. 496) | Check (page numbers) |

## Steel fabrication (`fabrication`) and rebar CNC (`barSchedule` bvbs; alpha 9 L10)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| L10-1 | weldSymbols | aws | SAEngine practice: AWS A2.4, as the steel connection details (BNBC 2020 Part 6 Chapter 10 is AISC 360-05 based; the code gives no symbols) | SAEngine practice |
| L10-2 | anchorHoleClearance | rod + 6 mm in base plates | none in the code (AISC Design Guide 1 Table 2.3 gives larger holes with plate washers) | SAEngine practice |
| L10-3 | copeClearance | 10 mm from the supporting flange and root | none in the code | SAEngine practice |
| L10-4 | plateGrades | ASTM A992 (shapes only) -> ASTM A572 Grade 50 plates when a connection names no plate material | AISC Manual Table 2-4 (A992: shapes; A572 Gr 50: shapes, plates and bars, the same Fy 345 / Fu 450 MPa) | Check |
| L10-B1 | barSchedule.standards.*.shapes.*.bvbs | BVBS legs (outside dimensions), arcs (inside radius) and bend angles of each shape; one sign for one bending direction, the last angle 0 | BVBS guideline (Bundesverband Bausoftware) "Data exchange of reinforcement data", geometry block G (legs l, radius r, angle w; outer dimensions for 2D shapes) | Check (the shape's legs against the printed shape code; the sign convention of the angles) |
| L10-B2 | (record) | header j r i p l n e d g s v, l = the cutting length, e = mass of one bar, s = 2 x the bend radius; checksum 96 - (sum of ASCII codes up to and including C) mod 32 | BVBS guideline, header and checksum blocks; checked against its examples (C72, C71, C82; "abcde@C" = 78) | Check (l: the cutting length, where the guideline's examples print the sum of the legs) |

BS 8666 shapes 00, 01, 11, 12, 13, 21, 22, 23, 31, 41, 51 have a BVBS geometry; 15, 26, 33, 63, 77, 99 are sent without one. The bolt holes drilled are the steel table's standard holes (`steel` connections).

## Slope stability (`slopeStability`; alpha 9 L8)

BNBC 2020 gives no slope method or factor of safety (Part 6 Sec 3.21 p. 817 lists landslides as a geo-hazard; Sec 3.14 p. 803 the stability of adjoining buildings, FS 1.5 against overturning and sliding of the building). Every value below is SAEngine practice.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| L8B1 | methods / checked | Bishop, Janbu, Spencer, Morgenstern-Price run; Bishop, Spencer, Morgenstern-Price checked, Janbu reported | none in the code | SAEngine practice |
| L8B2 | verification | factors of safety | none in the code | SAEngine practice |
| L8B3 | required.permanent | 1.5 | USACE EM 1110-2-1902 (2003) Table 3-1, long-term steady seepage | Check (table and condition) |
| L8B4 | required.temporary | 1.3 | USACE EM 1110-2-1902 Table 3-1, end of construction | Check |
| L8B5 | required.seismic | 1.1 | common pseudo-static practice (e.g. California SP 117A, FHWA-NHI-11-032) | Check |
| L8B6 | seismic.khFactor | kh = 0.5 PGA | Hynes-Griffin and Franklin (1984) | Check (some practice uses 0.5-0.67 PGA) |
| L8B7 | seismic.kvRatio | 0 | Hynes-Griffin and Franklin (1984) neglect kv | SAEngine practice |
| L8B8 | reinforcement.tendonFactor | 1.8 on the nail's tensile capacity | FHWA-NHI-14-007 (GEC 7, 2015) Table 5.x (tensile resistance, static) | Unsure (value and table: the GEC 7 LRFD/ASD equivalents) |
| L8B9 | reinforcement.bondFactor | 2.0 on the pull-out | FHWA-NHI-14-007 (GEC 7, 2015), pull-out FS 2.0 (static) | Check |

## MEP fabrication supports (`mepFabrication`; alpha 9 L11)

Read by `saengine.mep.fabrication` (MEP LOD 400: hanger and support spacing, hanger design load). A project value in `07 MEP/fabrication.json` wins; a material the table lacks (PPR, HDPE, CI) needs one.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| L11F1 | pipeSupports GI | 3.5 m horizontal, 4.5 m vertical | Part 8 Sec 5.17.2, Table 8.5.14 (part 2 PDF p. 1063) | Check |
| L11F2 | pipeSupports copper > 38 mm | 3.5 m / 3.0 m | Table 8.5.14 | Check |
| L11F3 | pipeSupports copper up to 38 mm | 2.0 m / 3.0 m | Table 8.5.14 ("< 38 mm": 38 mm itself read into this row) | Check (the boundary) |
| L11F4 | pipeSupports uPVC | 1.0 m / 1.0 m | Table 8.5.14 ("PVC pipe and tubing") | Check |
| L11F5 | pipeSupports aluminium | 3.0 m / 4.5 m | Table 8.5.14 | Check |
| L11F6 | pipeSupports brass | 3.0 m / 3.0 m | Table 8.5.14 | Check |
| L11F7 | ductSupports | 3.7 m up to 200 mm, 6 m larger | Part 8 Sec 2.11.4.8(b) (part 2 PDF p. 911), written for exhaust system ducts | SAEngine practice (applied to every duct; the code gives no other duct support spacing) |
| L11F8 | fireMains.spacing | 5 m | Part 4 Sec 4.2.3.14 (part 1 PDF p. 330), horizontal standpipes | Check |
| L11F9 | fireMains.loadFactor / extraMass | 5 x water-filled pipe + 110 kg | Part 4 Sec 4.2.3.14 | Check |
| L11F10 | sprinklerHangers.loadFactor / extraMass | 5 x water-filled pipe + 110 kg | Part 4 Sec 4.2.10.6 (part 1 PDF p. 332) | Check (not yet used: sprinkler branch pipes are not routed in 07 MEP) |

## Steel section tables (`steelSections`; issue #286)

Read by `saengine.library.steel_sections` (the section library, the design mode and Size Steel Members). Only nominal dimensions are entered; the properties are computed from them. No AISC Shapes Database data: its licence (commercial developer licence, single-user non-commercial licence) does not clearly allow redistribution in an AGPL app.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| S286-1 | rolled.HEM | HEM 100 to HEM 1000 (24 sizes): h, b, tw, tf, r | EN 10365 | Check (computed masses within 0.1 % of the published ones) |
| S286-2 | rolled.UPE | UPE 80 to UPE 400 (14 sizes) | EN 10365 | Check (masses within 0.1 %) |
| S286-3 | rolled.UPN | UPN 80 to UPN 400 (16 sizes), mean flange thickness | EN 10365 / DIN 1026-1 | Check (taken with parallel flanges and no toe radius: about 2 % heavier than published) |
| S286-4 | unequalAngles | L 30x20x3 to L 200x150x15 (45 sizes), root radius r1 | EN 10056-1 | Uncertain (root radii recalled from the standard; masses within 0.2 % of the published ones) |
| S286-5 | hollow | SHS 350, 400; RHS 140x80, 180x100, 250x100, 300x100, 300x150, 400x200; CHS 33.7, 42.4, 355.6, 406.4, 457 | EN 10219-2 | Check (sizes of the standard's range; walls by the table's b/t and d/t limits) |

## Pile group interaction factors and piled rafts (`foundations.piles`)

BNBC 2020 gives no elastic pile-group interaction factors (Sec 3.10.5 gives single-pile settlement, width/count ratios, and equivalent-raft consolidation) and no piled-raft (PDR) design method. Every parameter below is SAEngine practice.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| PGI-1 | piles.settlement.interaction.poissonRatio | 0.3 | Randolph & Wroth (1978), Poulos & Davis (1980) | SAEngine practice |
| PGI-2 | piles.settlement.interaction.homogeneityFactor | 0.75 | Randolph & Wroth (1978), Gibson soil ρ = G(L/2)/G(L) | SAEngine practice |
| PGI-3 | piles.settlement.interaction.rmFactor | 2.5 | Randolph & Wroth (1978), rm = 2.5 L ρ (1 - ν) | SAEngine practice |
| PGI-4 | piles.settlement.interaction.minRadiusRatio | 2.0 | Numerical guard on rm / r0 > 1 | SAEngine practice |
| PGI-5 | piles.settlement.interaction.baseEta | 1.0 | Uniform shaft η = rb / r0 = 1.0 | SAEngine practice |
| PGI-6 | piles.settlement.interaction.defaultPileModulus | 25000 MPa | Typical pile concrete modulus fallback | SAEngine practice |
| PR-1 | piles.piledRaft.defaultInteractionFactor | 0.8 | Poulos (2001), Randolph (1994) default αrp | SAEngine practice |
| PR-2 | piles.piledRaft.maxInteractionFactor | 0.8 | Upper cap on αrp (αrp tends to 0.8 for large groups, Randolph 1994) | SAEngine practice |
| PR-3 | piles.piledRaft.raftPoissonRatio | 0.3 | Gazetas (1991) / Poulos (2001) elastic raft stiffness νs | SAEngine practice |
| PR-4 | piles.piledRaft.pileCapacityFactor | 1.0 | PDR pile group capacity factor ηp on Σ Qult | SAEngine practice |
| PR-5 | piles.piledRaft.raftBearingFs | 3.0 | Fallback FS when deriving raft qult from qa | SAEngine practice |
| PR-6 | piles.piledRaft.differentialRatioRigid | 0.25 | Poulos (2001) Δs / s_avg for stiff piled raft (Krs ≥ 1) | SAEngine practice |
| PR-7 | piles.piledRaft.differentialRatioFlexible | 0.50 | Poulos (2001) Δs / s_avg for flexible piled raft (Krs ≤ 0.01) | SAEngine practice |
| PR-8 | piles.piledRaft.targetShareMin / Max | 0.20 / 0.80 | ISSMGE CPRF Guideline (2013) typical pile load share band | SAEngine practice |
| PR-9 | piles.piledRaft.loadTransferStiffnessFactor | 0.85 | Secant t-z/q-z pile spring stiffness reduction vs linear elastic | SAEngine practice |

## Post-tensioned slabs: time-step losses and automatic layout (`concrete.prestress.timeStep`, `concrete.prestress.layout`)

BNBC 2020 Part 6 Chapter 9 gives lump-sum prestress losses (Sec 9.6.5–9.6.7) and minimum average precompression / tendon spacing (Sec 9.12.4), without a time-step AAEM formulation, upper average precompression limit, or flat-slab banding defaults.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| PT-TS1 | (no concreteTime.ageing) | χ = 0.8, the generic AAEM ageing coefficient the engine uses when the pack gives none (Trost 1967 / Bažant 1972); BNBC 2020 gives no χ | SAEngine practice | Practice |
| PT-TS2 | concrete.prestress.timeStep.method, divisorLow, divisorNormal, threshold | logarithmic, 45.0, 10.0, 0.55 | Magura, Sozen & Siess (1964) logarithmic intrinsic relaxation (`fpi * (log10(t_h)/divisor) * (fpi/fpy - 0.55)`) | SAEngine practice |
| PT-TS3 | concrete.prestress.timeStep.reductionFactor | 0.8 | Creep/shrinkage interaction reduction factor on intrinsic relaxation | SAEngine practice |
| PT-TS4 | concrete.prestress.timeStep.finalAgeDays, steps, reportAgesDays | 10950.0, 30, [28.0, 365.0, 10950.0] | 30-year horizon (matches `concreteTime.creep.finalAgeDays`) | SAEngine practice |
| PT-LY1 | concrete.prestress.layout.maxPrecompression | 2.1 MPa | Common upper average precompression limit for PT slabs (ACI 423.3R / PTI DC20.9) | SAEngine practice |
| PT-LY2 | concrete.prestress.layout.bandWidth, bandWidthMin, bandWidthMax | 1200 mm, 1000–1500 mm | Typical column-line band width (PTI DC20.9) | SAEngine practice |
| PT-LY3 | concrete.prestress.layout.ductDiameter, strandArea, fpu, fpyShare, ep, jackingShare, wobble, friction, anchorSet, defaultCover, defaultBalancedShare, defaultTargetPrecompression, twoEndLength | 16 mm, 98.7 mm², 1860 MPa, 0.90, 195000 MPa, 0.75, 0.0033 /m, 0.07, 6 mm, 25 mm, 80 %, 1.4 MPa, 30000 mm | Standard 12.7 mm unbonded monostrand tendon defaults and BNBC Sec 9.5.4 jacking check | SAEngine practice |

## 1D site response (`siteInvestigation.siteResponse`)

BNBC 2020 Part 6 Sec 2.5.3.1 / Table 6.2.13 requires a site-specific study for site classes S1 and S2 without prescribing a 1D solver, modulus-reduction curves, or Vs-N correlation. Every numerical parameter below is SAEngine practice except the bedrock reference class/velocity from Table 6.2.13.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| SR-1 | siteInvestigation.siteResponse.method, rockSiteClass, shortPeriodRange, longPeriodRange | equivalentLinear1D, SA, [0.1, 0.5] s, [0.5, 2.0] s | BNBC 2020 Part 6 Sec 2.5.3.1 / Table 6.2.13 (site class SA); period bands for Fa / Fv reporting | SAEngine practice |
| SR-2 | siteInvestigation.siteResponse.vsCorrelation | Vs = 97 N^0.314 m/s (field N in 1–100, clamped 60–1200 m/s), soil defaults 100–800 m/s | Imai & Tonouchi (1982), all soils | SAEngine practice |
| SR-3 | siteInvestigation.siteResponse.column | maxSublayerThickness 2.0 m, minSublayerThickness 0.25 m, fmax 25 Hz, wavelengthPoints 4, defaultBedrockVs 800 m/s, unitWeight 22 kN/m³, damping 1 %, K0 0.5, σ'm min 10 kPa | Kramer (1996) h ≤ Vs/(4 fmax) & BNBC Table 6.2.13 SA (> 800 m/s) | SAEngine practice |
| SR-4 | siteInvestigation.siteResponse.solver | complexModulusForm exact, effectiveStrainRatio 0.65, tolerance 2 %, maxIterations 15, min/max damping 0.5–30 %, min G/Gmax 0.05, maxStrainLimitPct 1.0 %, spectrumDamping 5 % | Kramer (1996) / SHAKE91 equivalent-linear formulation | SAEngine practice |
| SR-5 | siteInvestigation.siteResponse.curves.darendeli | φ1–φ12 (0.0352, 0.0010, 0.3246, 0.3483, 0.9190, 0.8005, 0.0129, -0.1069, -0.2889, 0.2919, 0.6329, -0.0057), c1–c3, f = 1 Hz, N = 10, pa = 101.325 kPa, defaultCohesivePi 20 | Darendeli (2001) nonlinear curve model | SAEngine practice |
| SR-6 | siteInvestigation.siteResponse.curves.vuceticDobry | strains 0.0001–1.0 %, PI = 0, 15, 30, 50, 100, 200 | Vucetic & Dobry (1991) cyclic G/Gmax and damping curves | SAEngine practice |
| SR-7 | siteInvestigation.siteResponse.synthetic | count 3, duration 20 s, dt 0.01 s, rise/strong/decay 2/12/6 s, seed 20260101, match 0.05–4.0 s, tol 5 %, 15 iter, 40 pts, baselineOrder 3 | Frequency-domain matched synthetic rock-outcrop motions | SAEngine practice |

## Base plate thickness and end-plate moment connections (`steel`)

BNBC 2020 Part 6 Chapter 10 gives concrete bearing, anchor rods, bolts and welds without a base-plate thickness formula or a yield-line method for end-plate moment connections.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| C1 | steel.phi.basePlateBending | 0.90 | SAEngine practice (after AISC Design Guide 1 / Part 6 Sec 10.6 φb 0.90) | Practice |
| C2 | steel.phi.endPlateYielding | 0.90 | SAEngine practice (after AISC Design Guides 4 and 16 / AISC 358 φb 0.90) | Practice |
| C3 | steel.connections.basePlateDepthFactor, basePlateFlangeFactor | 0.95, 0.80 | SAEngine practice (AISC Design Guide 1: m = (N - 0.95 d)/2, n = (B - 0.80 bf)/2 for I columns) | Practice |
| C4 | steel.connections.basePlateHssFactor, basePlateRoundFactor | 0.95, 0.80 | SAEngine practice (AISC Design Guide 1: 0.95 b for rectangular HSS, 0.80 D for round HSS) | Practice |
| C5 | steel.connections.methods.basePlateThickness | cantilever | SAEngine practice (AISC Design Guide 1 cantilever method; BNBC gives no plate thickness rule) | Practice |
| C6 | steel.connections.methods.momentEndPlate | yieldLine | SAEngine practice (AISC Design Guides 4 and 16 / AISC 358 yield-line method, flush 2-bolt and extended 4-bolt unstiffened; BNBC gives no method) | Practice |
| C7 | steel.connections.endPlateNoPrying | 1.11 (φb Fyp tp² Yp >= 1.11 Mu, end plate and column flange) | SAEngine practice (AISC Design Guide 4 Sec 2.3 / AISC 358 Eq 6.9 thick-plate design; BNBC gives no method) | Practice (Check the column flange also carries 1.11) |
| C8 | stiffened end plates (code, not pack values) | 4ES Yp de <= s: bp/2 [h1 (1/pfi + 1/s) + h0 (1/pfo + 1/(2de))] + 2/g [h1 (pfi + s) + h0 (de + pfo)], de > s with s for de; 8ES Yp and column flange Yc of the 8-bolt plate | AISC 358 Tables 6.3, 6.4, 6.6 (as recalled) | Check |
| C9 | steel.connections.endPlateSeismic | φd 1.00, φn 0.90, Cpr <= 1.2, Lst = hst / tan 30°, hst / ts <= 0.56 √(E / Fys), Sh = min(d/2, 3 bbf) (4E) or Lst + tp; limits 4E: tbf 9.5-19.1, bbf 152-235, d 349-1397, tp 12.7-57.2, bp 178-273, g 102-152, pfi/pfo 38.1-114.3; 4ES: tbf 9.5-19.1, bbf 152-229, d 349-610, tp 12.7-38.1, bp 273-273, g 82.6-152, pfi/pfo 44.5-139.7; 8ES: tbf 14.3-25.4, bbf 191-311, d 457-914, tp 19.1-63.5, bp 229-381, g 127-152, pfi/pfo 41.3-50.8, pb 88.9-95.3 mm (the inch limits × 25.4) | BNBC Part 6 Sec 10.20.9.4.2 names ANSI/AISC 358; values after AISC 358 Ch 6 (Table 6.1, Sec 6.8-6.9) | Check (Table 6.1 limits entered from memory, every cell to verify; 4ES bp 273 mm both least and largest) |

## Fire resistance of composite members (`composite.compositeFire`)

BNBC 2020 gives no structural fire design method for steel-concrete composite beams, columns or composite slabs on steel deck: every value below is SAEngine practice.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| CF1 | compositeFire.loadRatio, phiFire, concreteBlock | ηfi 0.60, φ 1.0, concreteBlock 0.85 | SAEngine practice (EN 1994-1-2 / ASCE 7-22 load ratio) | Practice |
| CF2 | compositeFire.beam, heating, retention | lumped heat capacity in ISO 834 standard fire, carbon steel retention factors (20–1200 °C), cool slab concrete | SAEngine practice (after EN 1994-1-2) | Practice |
| CF3 | compositeFire.filledColumn | tabulated ratings [30, 60, 90, 120, 180] min by load band (0.28 / 0.47 / 0.66) | SAEngine practice (after EN 1994-1-2 Table 4.7) | Practice |
| CF4 | compositeFire.encasedColumn | tabulated ratings [30, 60, 90, 120, 180, 240] min (minDim, minCover, minAxis) | SAEngine practice (after EN 1994-1-2 Table 4.4) | Practice |
| CF5 | compositeFire.slab | effective thickness heff >= [60, 80, 100, 120, 150, 175] mm; unreinforcedMaxHours 0.5 (R30); rib bar temperatures | SAEngine practice (after EN 1994-1-2 Annex D) | Practice |

## Timber wood screws and steel side plates (`timber.screws`, `timber.bolts`)

BNBC 2020 Part 6 Chapter 11 gives no wood screw values and its bolt tables are for wooden side
plates: every value below is SAEngine practice.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| TS1 | timber.bolts.steelSideParallel, steelSidePerpendicular | × 1.25 along the grain, × 1.0 across | The steel side plate rule of the bolt tables of IS 883 and the former US timber specification (NDS before 1991) | Check |
| TS2 | timber.screws.dowels | The yield limit equations' constants of the US pack (Fe = 11200 G, 6100 G^1.45/√D, 16600 G^1.84 below 6.35 mm; Rd 4 / 3.6 / 3.2 Kθ, KD 2.2 to 4.32 mm, 10 D + 0.5 above; steel side plates 1.5 Fu) | NDS 2018 Sec 12.3, Tables 12.3.1B, 12.3.3, 12.3.3B | Practice |
| TS3 | timber.screws.dowels.screwFyb, screwRootShare, screwMinPenetration | Fyb 100 000 / 90 000 / 80 000 / 70 000 psi by root diameter up to 2.6 / 3.3 / 4.0 mm / above; root 0.72 D; p at least 6 D | NDS 2018 Table 12L footnotes, Table L3, Sec 12.1.5.6 | Practice |
| TS4 | timber.screws.specificGravityPerDensity | G = 0.00089 × density (kg/m³): oven-dry mass over the volume at about 12 % moisture | SAEngine practice (the species table gives the density) | Practice |
| TS5 | timber.screws.groupDensity | A 750, B 600, C 450 kg/m³ (members without a species) | SAEngine practice (low ends of the groups' typical densities) | Practice |
| TS6 | timber.screws end, spacing, edge, rows | end 15 D (tension) / 10 D (compression), along the grain 10 D, edge 5 D, rows 5 D | SAEngine practice after the code's nail spacing (Table 6.11.14) | Practice |
| TS7 | the screws' Z used as the permissible load, times K2 | the yield limit value Z (ASD reference value) as the permissible lateral load | SAEngine practice | Practice |

## Tapered and haunched members (`steel.tapered`)

BNBC 2020 Part 6 Chapter 10 designs prismatic members only: every value below is SAEngine
practice.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| TP1 | steel.tapered.method | `elasticBucklingRatio`: each prismatic piece checked by Chapter 10 with K L = K L0 √(I / Ieq), Ieq = Pcr L² / (π² E) of the stepped member (Pcr by an eigenvalue analysis, pinned ends); lateral-torsional buckling of each piece with its own section over the unbraced length | AISC Design Guide 25 (2nd ed., 2021) Sec 5 (elastic buckling load ratio γe) | Practice |
| TP2 | steel.tapered.taperRatioMax, taperRatioPerSlenderness | γ = (d1 - d0) / d0 at most 6.0 and at most 0.268 L / d0 | AISC LRFD 1999 Appendix F3.1 (the former US tapered member clauses) | Check |

## Ice on lattice towers (batch Y)

| # | Path | Value | Clause | Sure? |
|---|---|---|---|---|
| Y-I1 | latticeTowers.ice | none: not covered (BNBC 2020 has no atmospheric ice loads; a tower with ice is an error under this pack) | — | Not covered |

## Construction loads and shoring (`concreteTime.shoring`)

BNBC 2020 asks for the construction loads (Part 6 Sec 2.6.9, p. 686) and for an analysis before
shores are removed (Part 6 Sec 5.16.2, p. 865) but gives no values or method.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| SH1 | concreteTime.shoring.live.value | 2.4 kPa on the floor cast | not covered: SAEngine practice (the usual 50 psf of formwork practice) | Practice |
| SH2 | concreteTime.shoring.formwork | 0.5 kPa | not covered: SAEngine practice | Practice |
| SH3 | concreteTime.shoring.combinations | 1.4D; 1.2D + 1.6L (construction live load as L) | Part 6 Sec 2.7.3.1 (p. 688) | OK |
| SH4 | concreteTime.shoring.flexureBlock | k = 1 / (2 × 0.85) = 0.588 | SAEngine practice from the 0.85 f'c stress block, Part 6 Sec 6.3.2.7.1 (p. 908) | Practice |
| SH5 | concreteTime.shoring.shearExponent | 0.5 (shear in √f'c) | SAEngine practice from Part 6 Sec 6.4.2.1.1 (p. 925) | Practice |
| SH6 | the load sharing | Grundy and Kabaila (1963) simplified method | not covered: SAEngine practice | Practice |

## Existing masonry buildings (`existing.masonry`)

BNBC 2020 gives no assessment method for existing masonry buildings (Part 10 Sec 1.3.2 asks for
the analysis without a method): the strengths and drift limits are SAEngine practice on the
basis of ASCE/SEI 41-17 Ch 11 (see the aci318-asce7-22 pack's VERIFY.md, EM1-EM7).

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| EM1 | existing.masonry.strengths | ASCE 41-17 Ch 11 strengths (rocking 0.9, sliding 0.75 / 0.75 / 1.5, toe crushing 0.7, β 0.67-1.0, lower bound 1 / 1.3) | SAEngine practice (BNBC not covered) | Practice |
| EM2 | existing.masonry.drift | ASCE 41-17 Table 11-4 values | SAEngine practice (BNBC not covered) | Practice |
| EM3 | existing.masonry.confined | shear = masonry + confining concrete, bars not counted | BNBC 2020 Part 6 Sec 7.11.5.2 (p. 1060) | Sure |
| EM4 | existing.masonry.confined.concreteShear | 0.17 √f'c | BNBC 2020 Part 6 Sec 6.4.2.1.1, Eq 6.6.49 (p. 925) | Sure |
| EM5 | existing.masonry.outOfPlane | h/t ≤ 20 everywhere | BNBC 2020 Part 6 Sec 7.4.2.5(a) (p. 1017), the new load-bearing wall's limit used for existing walls | Practice |

## Record search (`seismic.timeHistory.search`)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| RS1 | seismic.timeHistory.search.scaleMin, scaleMax | 0.25 to 4 | SAEngine practice (BNBC 2020 Part 6 Sec 2.5.10.2 sets no bounds) | Practice |
| RS2 | seismic.timeHistory.search.perEvent | 2 records per earthquake | SAEngine practice | Practice |
| RS3 | seismic.timeHistory.matching (wavelets) | none | BNBC 2020 gives no spectral matching: not covered | Sure |

## Walls with openings in the pushover (fibre piers and coupling beams)

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| FW1 | pushover.hinges (none) | Not covered: BNBC 2020 gives no hinge tables for walls or coupling beams (Part 6 Sec 2.5.12) | BNBC 2020 Part 6 Sec 2.5.12, p. 642-644 | Not covered |
| FW2 | pushover.acceptance (fibreStrain) | The piers and coupling beams are checked by the pack's fibre strain acceptance like any fibre member | BNBC 2020 Part 6 Sec 2.5.12.4, p. 644 | Code |
| FW3 | the equivalent frame | Piers between the openings, coupling beams at the tie levels between the piers' faces, rigid arms, diagonal groups as horizontal bars of Asd·cos α | SAEngine practice | Practice |


## Life safety (`fireSafety`; BNBC Part 3 and Part 4 Chapter 3)

The values are BNBC 2020's own, from the code text (the page is the PDF page marker). "Code" rows
are transcribed; "Not covered" rows are where BNBC gives no value (the check says so); "Practice"
rows are SAEngine's where a value is needed and BNBC gives none.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| FS1 | occupancies.*.loadFactor | A 18 gross; B 2 net (preschool 3.5 net); C 12 gross; D 15 gross (in-patient), D2 10 gross (out-patient); E 3 gross; F 2.3 net ground and basement, 4.6 net upper floors (loadFactorUpper); G 10 gross; H 20 net; I 0.93 net (movable seats); K 23 net; J, L, M: actual occupants | Part 4 Table 4.3.1 (p303-304) | Code |
| FS2 | occupancies.*.stairPerPerson / doorPerPerson [mm/person, unsprinklered / sprinklered] | A, B, E, F1, F2, G, H, K, L, M: stairs 8/5, doors 4/4; C1, C2 8/5, 4/4; C3-C5 10/8, 4/4; D 25/15, 10/10; I, F3 10/7, 5/5; J 8/8, 4/4 | Part 4 Table 4.3.2 (p305) | Code |
| FS3 | occupancies.*.travel [m] | A3-A5 45/60; B 45/60; C 38/53; D 38/53; E 60/90; F 45/60; G 60/120; H1 30/53, H2 38/45; I 45/60; J 15/45; A1, A2 no requirement | Part 4 Table 4.3.8 (p320-321) | Code |
| FS4 | occupancies.*.deadEnd [m] | 12.19 (A3-A5, B, C1, C2); 9.15 (C3-C5, D, I); 15.24 (E, F, G, H); J not permitted | Part 4 Table 4.3.8 (p320-321) | Code |
| FS5 | occupancies.*.stairMin [mm] | A3-A5 1120; B 1120 up to 130 occupants, 2235 for 130-250 (above: 2235 taken); D 2235 (patients; staff stairs 1120) | Part 4 Table 4.3.6 (p312) | Code |
| FS6 | occupancies.(C, E, F, G, H, I, J, K, L, M).stairMin | 1120 mm | SAEngine practice: Table 4.3.6 gives these occupancies no least width; 1120 mm, the least it gives any, is taken | Practice |
| FS7 | occupancies.(A1, A2).stairMin | not covered (Table 4.3.6 refers single-family dwellings to their own provisions) | Part 4 Table 4.3.6 (p312) | Not covered |
| FS8 | occupancies.*.doorMin | 1000 mm | Part 4 Sec 3.9.3 (p308) | Code |
| FS9 | exits | fewer than 50 occupants 1; 50-500 2; 501-1000 3; more 4 | Part 4 Sec 3.14.2 (p319) | Code |
| FS10 | separation | one-third of the floor's diagonal (with or without sprinklers) | Part 4 Sec 3.14.2 (p319) | Code |
| FS11 | twoStairs | high-rise buildings of groups B, C, G, H, I, J with floors over 500 m² need two stairs | Part 4 Sec 3.14.3 (p319) | Code |
| FS12 | ratings.exitEnclosureHighRise | 4 h (smoke-proof enclosures of the exit stairs of high-rise buildings) | Part 4 Sec 3.13.2, 3.13.4 (p318) | Code |
| FS13 | occupancies.(G, H, J).constructionGroups | non-combustible (Group I) construction only | Part 3 Table 3.2.4 (p94) | Code |
| FS14 | highRiseTypes | I-A, I-B | Part 3 Sec 2.4.4.2 (p94) | Code |
| FS15 | highRise, constructionTypes, ratings (None) | the fire table's high-rise (33 m or 10 storeys) and the fireResistance table's construction types and ratings (Part 3 Tables 3.3.1(a)-(b)) | as those tables | Code |
| FS16 | limits | not covered: height and floor area are governed by FAR | Part 3 Sec 1.8, 2.4.2; Part 4 Sec 1.3.1 (p283) | Not covered |
| FS17 | occupancies.*.compartment | not covered: BNBC sets no largest compartment area (Part 3 Table 3.2.1 rates the separations) | Part 3 Table 3.2.1 | Not covered |
| FS18 | systems (None) | the fire table's requirements (Part 4 Chapter 5) | Part 4 Sec 5.3-5.9 | Code |
| FS19 | access.roadWidth, clearance, deadEndRoad | 4.8 m, 5 m headroom, a turning area beyond 30 m | Part 3 Sec 1.7(b)-(c) (p51) | Code |
| FS20 | access.hydrantDistance | not covered (no largest distance from a hydrant) | Part 3 Sec 1.7 | Not covered |

## Load checks (`loadChecks`; BNBC Part 6 Chapters 2, 6 and 10)

Read against the BNBC 2020 full text (page numbers as printed). Rows marked Practice are SAEngine's
where BNBC gives no rule.

| # | Path | Value | Source | Sure? |
|---|---|---|---|---|
| LC1 | unitWeights.concretePlain | 22.8 kN/m³ (stone aggregate, unreinforced) | Part 6 Sec 2.2.4, Table 6.2.1 (p529) | Code |
| LC2 | unitWeights.reinforcementPerPercent | +0.63 kN/m³ per 1 % main reinforcement by volume (reinforced concrete is not one value: 23.4 at 1 %) | Part 6 Table 6.2.1 footnote (p530) | Code |
| LC3 | unitWeights.concreteReinforced | null (derived from LC1 + LC2) | Part 6 Table 6.2.1 | Code |
| LC4 | unitWeights.steel, aluminium | 77.0, 27.0 kN/m³ | Part 6 Table 6.2.1 (p530) | Code |
| LC5 | diaphragm.flexibleRatio | 2.0 (max diaphragm deformation > 2 x average storey drift) | Part 6 Sec 2.1, FLEXIBLE DIAPHRAGM (p516) | Code |
| LC6 | diaphragm.rigidRatio | 0.5 (rigid at or below, semi-rigid between) | NIST GCR 11-917-10 | Practice |
| LC7 | diaphragm.rigidAspect, rigidTypes, flexibleTypes | none: no prescriptive rule | Part 6 Sec 2.1 | Not covered |
| LC8 | diaphragm.displacementIncrease | not covered | - | Not covered |
| LC9 | ponding.primaryCoefficient, secondaryShare, limit | Cp = 504 Ls Lp^4/Ip; Cp + 0.9 Cs <= 0.25 | Part 6 Sec 10.16.1, Eq 6.10.272 (p1394) | Code |
| LC10 | ponding.deckCoefficient | Id >= 3940 S^4 (mm^4/m) | Part 6 Sec 10.16.1, Eq 6.10.273 (p1394) | Code |
| LC11 | ponding.joistInertiaShare | 0.85 (Is of trusses and steel joists decreased 15 %) | Part 6 Sec 10.16.1 (p1394) | Code |
| LC12 | rain.pondingHead | false: water to the secondary drainage (ds + dh), ponding checked by Sec 10.16 | Part 6 Sec 2.6.2.1-2.6.2.2 (p667) | Code |
| LC13 | rain.weirCoefficient | 1.84 (Q = 1.84 b dh^1.5, SI) | sharp-crested weir | Practice |
| LC14 | pattern.unloadedDead | combination (factored dead load on all spans) | Part 6 Sec 6.1.12.2 (p894) | Code |
| LC15 | projection.dead | surface (actual sloping area) | Part 6 Sec 2.2.4 | Practice |
| LC16 | projection.roofLive | horizontal projection | Part 6 Sec 2.3.14.1, Eq 6.2.2 (p544) | Code |
| LC17 | projection.snow | not covered (no snow loads) | - | Not covered |
| LC18 | projection.wind | normal to the surface | Part 6 Sec 2.4.1 (p545) | Code |
