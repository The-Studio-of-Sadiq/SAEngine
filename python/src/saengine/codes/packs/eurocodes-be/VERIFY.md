# eurocodes-be: values to verify against the printed National Annexes

No copy of the National Annexes of Belgium was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| BE1 | combinations | recommended (Eq 6.10, γG 1.35, γQ 1.5, ψ of Table A1.1) | NBN EN 1990 NA | The annex keeps the recommended values (research T06d) | Check |
| BE2 | concreteMethods.ultimate.alphaCC | 0.85 | NBN EN NA 3.1.6(1)P | αcc | Check |
| BE3 | geotechnicalMethods.designApproach | DA1 | NBN EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| BE4 | locations, snow, wind, zoneCoefficients | not set | NBN EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
