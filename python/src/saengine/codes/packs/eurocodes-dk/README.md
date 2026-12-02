# Eurocodes with the National Annexes of Denmark (`eurocodes-dk`)

A National Annex pack: it `extends` the base pack `eurocodes` (recommended values) and sets only the Nationally Determined Parameters listed below; every other table and value is the base pack's. Choose it in **02 Project Settings → Design code** or in the **New Building** wizard.

Every value, with its clause and how sure it is, is in [`VERIFY.md`](VERIFY.md): no value is confirmed against the printed annexes yet.

## What it sets

| Table | What |
| --- | --- |
| `combinations` | ULS equation: 6.10ab |
| `combinations` | Partial factor of the permanent actions: γG 1.2, ξγG 1 |
| `combinations` | Combination values of the accompanying actions: Q 0.6, snow 0.6, wind 0.6 |
| `areaLoads` | Imposed load qk (category A): 1.5 kN/m² |
| `areaLoads` | Imposed load qk (category A): 1.5 kN/m² |
| `areaLoads` | Imposed load qk (category B): 2.5 kN/m² |
| `concreteMethods` | γc: 1.45 |
| `concreteMethods` | γs: 1.2 |
| `steelLimitState` | Partial factors of the member resistances: gammaM0 1.1, gammaM1 1.2, gammaM2 1.35 |
| `geotechnicalMethods` | Design approach of footings, piles and retaining structures: DA3 |

Not covered: the national snow, wind and seismic maps (enter the site's sk, vb,0 and agR), the consequence class factor KFI (CC2 taken), national exposure and cover tables.
