# eurocodes-pl: values to verify against the printed National Annexes

No copy of the National Annexes of Poland was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| PL1 | combinations.strengthSet | 6.10ab | PN-EN 1990 NA to 6.4.3.2(3) | ULS equation | Check |
| PL2 | concreteMethods.ultimate.gammaC | 1.4 | PN-EN NA 2.4.2.4 | γc | Uncertain (the research's value: γc 1.4 is below the recommended 1.5 and is doubtful; SAEngine could not confirm it - check before any design) |
| PL3 | geotechnicalMethods.designApproach | DA2* | PN-EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| PL4 | locations, snow, wind, zoneCoefficients | not set | PN-EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
