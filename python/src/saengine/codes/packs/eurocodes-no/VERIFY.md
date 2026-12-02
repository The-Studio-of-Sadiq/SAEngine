# eurocodes-no: values to verify against the printed National Annexes

No copy of the National Annexes of Norway was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| NO1 | combinations.strengthSet | 6.10ab | NS-EN 1990 NA to 6.4.3.2(3) | ULS equation | Check |
| NO2 | combinations.strengthSets (D) | γG 1.35, ξγG 1.2 | NS-EN NA Table A1.2(B) | Partial factor of the permanent actions | Check |
| NO3 | combinations.strengthSets / service (ψ0) | Q 0.7, snow 0.7, wind 0.6 | NS-EN NA Table A1.1 | Combination values of the accompanying actions | Check |
| NO4 | concreteMethods.ultimate.alphaCC | 0.85 | NS-EN NA 3.1.6(1)P | αcc | Check |
| NO5 | steelLimitState.memberResistance | gammaM0 1.05, gammaM1 1.05 | NS-EN NA 6.1(1) | Partial factors of the member resistances | Check |
| NO6 | geotechnicalMethods.designApproach | DA3 | NS-EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| NO7 | occupancyCategories.categories.*.seismicImportance | 0.7 / 1 / 1.4 / 2 | NS-EN NA 4.2.5(5) | γI of classes I-IV | Uncertain (the research marks the seismic classes of NS-EN 1998-1/NA 'verify') |
| NO8 | locations, snow, wind, zoneCoefficients | not set | NS-EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
