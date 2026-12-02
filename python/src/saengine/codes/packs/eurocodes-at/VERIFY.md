# eurocodes-at: values to verify against the printed National Annexes

No copy of the National Annexes of Austria was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| AT1 | combinations.strengthSet | 6.10 | ÖNORM EN 1990 NA to 6.4.3.2(3) | ULS equation | Check |
| AT2 | combinations.strengthSets / service (ψ0) | Q 0.7, snow 0.7, wind 0.6 | ÖNORM EN NA Table A1.1 | Combination values of the accompanying actions | Uncertain (the research: ψ0 snow 0.7 at all altitudes, 'verify') |
| AT3 | concreteMethods.ultimate.alphaCC | 0.85 | ÖNORM EN NA 3.1.6(1)P | αcc | Uncertain (the research gives 0.85 and itself notes 1.0 in ÖNORM B 1992-1-1:2018; 0.85 is on the safe side) |
| AT4 | geotechnicalMethods.designApproach | DA2* | ÖNORM EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| AT5 | locations, snow, wind, zoneCoefficients | not set | ÖNORM EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
