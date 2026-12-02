# eurocodes-dk: values to verify against the printed National Annexes

No copy of the National Annexes of Denmark was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| DK1 | combinations.strengthSet | 6.10ab | DS/EN 1990 NA to 6.4.3.2(3) | ULS equation | Check |
| DK2 | combinations.strengthSets (D) | γG 1.2, ξγG 1 | DS/EN NA Table A1.2(B) | Partial factor of the permanent actions | Uncertain (DK NA: 6.10a 1.2 G, 6.10b 1.0 G + 1.5 Q with KFI 1.0 of CC2, as the research gives and marks 'verify'; the 6.10a rows here carry the accompanying Q at γQ ψ0 as the research's worked example does) |
| DK3 | combinations.strengthSets / service (ψ0) | Q 0.6, snow 0.6, wind 0.6 | DS/EN NA Table A1.1 | Combination values of the accompanying actions | Uncertain (research 'verify': ψ0 category B 0.6 taken for L, A 0.5 not separated; snow 0.6, wind 0.6) |
| DK4 | areaLoads.uses.residential.live | 1.5 kN/m² | DS/EN NA Table 6.2 | Imposed load qk (category A) | Check |
| DK5 | areaLoads.uses.dwelling.live | 1.5 kN/m² | DS/EN NA Table 6.2 | Imposed load qk (category A) | Check |
| DK6 | areaLoads.uses.office.live | 2.5 kN/m² | DS/EN NA Table 6.2 | Imposed load qk (category B) | Check |
| DK7 | concreteMethods.ultimate.gammaC | 1.45 | DS/EN NA 2.4.2.4 | γc | Uncertain (DK NA γc 1.45, γs 1.20 for normal inspection: the research's values, doubtful in the research's own note) |
| DK8 | concreteMethods.ultimate.gammaS | 1.2 | DS/EN NA 2.4.2.4 | γs | Uncertain (DK NA γc 1.45, γs 1.20 for normal inspection: the research's values, doubtful in the research's own note) |
| DK9 | steelLimitState.memberResistance | gammaM0 1.1, gammaM1 1.2, gammaM2 1.35 | DS/EN NA 6.1(1) | Partial factors of the member resistances | Uncertain (DK NA γM0 1.10, γM1 1.20, γM2 1.35 for normal inspection, CC2: the research's values, to be confirmed) |
| DK10 | geotechnicalMethods.designApproach | DA3 | DS/EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| DK11 | locations, snow, wind, zoneCoefficients | not set | DS/EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
