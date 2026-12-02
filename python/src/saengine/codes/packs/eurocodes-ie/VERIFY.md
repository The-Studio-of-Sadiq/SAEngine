# eurocodes-ie: values to verify against the printed National Annexes

No copy of the National Annexes of Ireland was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| IE1 | combinations.strengthSet | 6.10ab | I.S. EN 1990 NA to 6.4.3.2(3) | ULS equation | Check |
| IE2 | combinations.strengthSets (D) | γG 1.35, ξγG 1.25 | I.S. EN NA Table A1.2(B) | Partial factor of the permanent actions | Check |
| IE3 | combinations.strengthSets / service (ψ0) | Q 0.7, snow 0.5, wind 0.5 | I.S. EN NA Table A1.1 | Combination values of the accompanying actions | Check |
| IE4 | areaLoads.uses.residential.live | 1.5 kN/m² | I.S. EN NA Table 6.2 | Imposed load qk (category A) | Check |
| IE5 | areaLoads.uses.dwelling.live | 1.5 kN/m² | I.S. EN NA Table 6.2 | Imposed load qk (category A) | Check |
| IE6 | areaLoads.uses.office.live | 2.5 kN/m² | I.S. EN NA Table 6.2 | Imposed load qk (category B) | Check |
| IE7 | concreteMethods.ultimate.alphaCC | 0.85 | I.S. EN NA 3.1.6(1)P | αcc | Check |
| IE8 | locations, snow, wind, zoneCoefficients | not set | I.S. EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
