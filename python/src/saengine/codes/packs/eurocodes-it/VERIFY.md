# eurocodes-it: values to verify against the printed National Annexes

No copy of the National Annexes of Italy was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| IT1 | combinations.strengthSet | 6.10 | UNI EN 1990 NA to 6.4.3.2(3) | ULS equation | Check |
| IT2 | combinations.strengthSets (D) | γG 1.3 | UNI EN NA Table A1.2(B) | Partial factor of the permanent actions | Check (γG1 1.3 of the structural weight; the non-structural permanent loads G2 take 1.5 unless fully defined, NTC 2018 Table 2.6.I: SAEngine's D case holds D and SD together and takes 1.3 - the finishes must be fully defined, else override the factor to 1.5) |
| IT3 | areaLoads.uses.office.live | 2 kN/m² | UNI EN NA Table 6.2 | Imposed load qk (category B) | Check |
| IT4 | concreteMethods.ultimate.alphaCC | 0.85 | UNI EN NA 3.1.6(1)P | αcc | Check |
| IT5 | steelLimitState.memberResistance | gammaM0 1.05, gammaM1 1.05 | UNI EN NA 6.1(1) | Partial factors of the member resistances | Check |
| IT6 | geotechnicalMethods.designApproach | DA2 | UNI EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| IT7 | locations, snow, wind, zoneCoefficients | not set | UNI EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
| IT8 | seismic | not set | UNI EN 1998-1 NA | NTC 2018 sets the return period by CU instead of γI and gives ag on a grid: not covered (enter agR and the importance by the base classes) | Not covered |
