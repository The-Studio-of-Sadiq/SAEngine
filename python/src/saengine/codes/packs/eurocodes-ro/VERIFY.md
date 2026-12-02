# eurocodes-ro: values to verify against the printed National Annexes

No copy of the National Annexes of Romania was available when this pack was written (batch Y, 2026-12-02). The values come from the owner's research (relay T06d, Feature 2) and SAEngine's reading of the annexes; none is confirmed. **Check**: believed right, confirm the number. **Uncertain**: doubtful or marked 'verify' by the research; confirm before any design. Everything the pack does not set is the base pack's recommended value (`eurocodes`, its VERIFY.md).

| # | Path | Value | Clause | What | Confidence |
| --- | --- | --- | --- | --- | --- |
| RO1 | combinations | recommended (Eq 6.10, γG 1.35, γQ 1.5, ψ of Table A1.1) | SR EN 1990 NA | The annex keeps the recommended values (research T06d) | Check |
| RO2 | areaLoads.uses.residential.live | 1.5 kN/m² | SR EN NA Table 6.2 | Imposed load qk (category A) | Uncertain (research 'verify') |
| RO3 | areaLoads.uses.dwelling.live | 1.5 kN/m² | SR EN NA Table 6.2 | Imposed load qk (category A) | Uncertain (research 'verify') |
| RO4 | areaLoads.uses.office.live | 2 kN/m² | SR EN NA Table 6.2 | Imposed load qk (category B) | Uncertain (research 'verify') |
| RO5 | geotechnicalMethods.designApproach | DA1 | SR EN NA 2.4.7.3.4.1 | Design approach of footings, piles and retaining structures | Check |
| RO6 | locations, snow, wind, zoneCoefficients | not set | SR EN 1991-1-3, 1991-1-4, 1998-1 NA | The national snow, wind and seismic maps: enter sk, vb,0 and agR as custom site values | Not covered |
| RO7 | seismic | not set | SR EN 1998-1 NA | P100-1/2013 gives ag for a 225-year return period with its own spectrum shapes: not covered (enter agR) | Not covered |
