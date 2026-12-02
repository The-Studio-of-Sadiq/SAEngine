# eurocodes-gr: values to verify against the printed National Annexes

No copy of the National Annexes of Greece was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| GR1 | combinations | recommended (Eq 6.10, γG 1.35, γQ 1.5, ψ of Table A1.1) | ELOT EN 1990 NA | The annex keeps the recommended values (research T06d) | Check |
| GR2 | concreteMethods.ultimate.alphaCC | 0.85 | ELOT EN NA 3.1.6(1)P | αcc | Check |
| GR3 | geotechnicalMethods.designApproach | DA2 | ELOT EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| GR4 | occupancyCategories.categories.*.seismicImportance | 0.8 / 1 / 1.2 / 1.4 | ELOT EN NA 4.2.5(5) | γI of classes I-IV | Check (the research gives 0.85 for class I with 'verify'; SAEngine keeps the recommended 0.8 until confirmed) |
| GR5 | locations, snow, wind, zoneCoefficients | not set | ELOT EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
