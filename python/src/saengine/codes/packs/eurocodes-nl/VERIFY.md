# eurocodes-nl: values to verify against the printed National Annexes

No copy of the National Annexes of the Netherlands was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| NL1 | combinations.strengthSet | 6.10ab | NEN-EN 1990 NA to 6.4.3.2(3) | ULS equation | Check |
| NL2 | combinations.strengthSets (D) | γG 1.35, ξγG 1.2 | NEN-EN NA Table A1.2(B) | Partial factor of the permanent actions | Check |
| NL3 | combinations.strengthSets / service (ψ0) | Q 0.5, snow 0, wind 0 | NEN-EN NA Table A1.1 | Combination values of the accompanying actions | Check (NB Table NB.2: ψ0 category B 0.5, category A 0.4 - SAEngine's one floor case L takes 0.5; snow and wind 0) |
| NL4 | areaLoads.uses.residential.live | 1.75 kN/m² | NEN-EN NA Table 6.2 | Imposed load qk (category A) | Check |
| NL5 | areaLoads.uses.dwelling.live | 1.75 kN/m² | NEN-EN NA Table 6.2 | Imposed load qk (category A) | Check |
| NL6 | areaLoads.uses.office.live | 2.5 kN/m² | NEN-EN NA Table 6.2 | Imposed load qk (category B) | Check |
| NL7 | geotechnicalMethods.designApproach | DA3 | NEN-EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| NL8 | locations, snow, wind, zoneCoefficients | not set | NEN-EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
