# eurocodes-fr: values to verify against the printed National Annexes

No copy of the National Annexes of France was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| FR1 | combinations | recommended (Eq 6.10, γG 1.35, γQ 1.5, ψ of Table A1.1) | NF EN 1990 NA | The annex keeps the recommended values (research T06d) | Check |
| FR2 | areaLoads.uses.residential.live | 1.5 kN/m² | NF EN NA Table 6.2 | Imposed load qk (category A) | Check |
| FR3 | areaLoads.uses.dwelling.live | 1.5 kN/m² | NF EN NA Table 6.2 | Imposed load qk (category A) | Check |
| FR4 | areaLoads.uses.office.live | 2.5 kN/m² | NF EN NA Table 6.2 | Imposed load qk (category B) | Check |
| FR5 | geotechnicalMethods.designApproach | DA2* | NF EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check (the research gives DA2*; France applies DA2 with the partial factors on the effects for footings and DA3 for overall stability) |
| FR6 | locations, snow, wind, zoneCoefficients | not set | NF EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
