# eurocodes-cy: values to verify against the printed National Annexes

No copy of the National Annexes of Cyprus was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| CY1 | combinations | recommended (Eq 6.10, γG 1.35, γQ 1.5, ψ of Table A1.1) | CYS EN 1990 NA | The annex keeps the recommended values (research T06d) | Check |
| CY2 | concreteMethods.ultimate.alphaCC | 0.85 | CYS EN NA 3.1.6(1)P | αcc | Uncertain (research 'verify') |
| CY3 | geotechnicalMethods.designApproach | DA1 | CYS EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| CY4 | locations, snow, wind, zoneCoefficients | not set | CYS EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
