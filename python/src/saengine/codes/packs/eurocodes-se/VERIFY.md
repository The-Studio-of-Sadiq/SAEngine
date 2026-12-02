# eurocodes-se: values to verify against the printed National Annexes

No copy of the National Annexes of Sweden was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| SE1 | combinations.strengthSet | 6.10ab | SS-EN 1990 NA to 6.4.3.2(3) | ULS equation | Check |
| SE2 | combinations.strengthSets (D) | γG 1.35, ξγG 1.2 | SS-EN NA Table A1.2(B) | Partial factor of the permanent actions | Check |
| SE3 | combinations.strengthSets (all unfavourable) | γd 0.91 | EKS (NA to A1.3.1) | Safety class factor on the actions | Check (EKS: γd 0.91 of safety class 2 on the unfavourable actions of Eqs 6.10a/b; safety classes 1 and 3: 0.83 and 1.0, override the factors) |
| SE4 | combinations.strengthSets / service (ψ0) | Q 0.7, snow 0.7, wind 0.3 | SS-EN NA Table A1.1 | Combination values of the accompanying actions | Check (EKS: ψ0 snow 0.6-0.8 by sk, 0.7 taken for 2 ≤ sk < 3 kN/m²; wind 0.3) |
| SE5 | areaLoads.uses.office.live | 2.5 kN/m² | SS-EN NA Table 6.2 | Imposed load qk (category B) | Check |
| SE6 | geotechnicalMethods.designApproach | DA3 | SS-EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| SE7 | locations, snow, wind, zoneCoefficients | not set | SS-EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
