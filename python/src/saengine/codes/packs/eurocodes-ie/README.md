# Eurocodes with the National Annexes of Ireland (`eurocodes-ie`)

A National Annex pack: it `extends` the base pack `eurocodes` (recommended values) and sets only the Nationally Determined Parameters listed below; every other table and value is the base pack's. Choose it in **02 Project Settings → Design code** or in the **New Building** wizard.

Every value, with its clause and how sure it is, is in [`VERIFY.md`](VERIFY.md): no value is confirmed against the printed annexes yet.

## What it sets

| Table | What |
| --- | --- |
| `combinations` | ULS equation: 6.10ab |
| `combinations` | Partial factor of the permanent actions: γG 1.35, ξγG 1.25 |
| `combinations` | Combination values of the accompanying actions: Q 0.7, snow 0.5, wind 0.5 |
| `areaLoads` | Imposed load qk (category A): 1.5 kN/m² |
| `areaLoads` | Imposed load qk (category A): 1.5 kN/m² |
| `areaLoads` | Imposed load qk (category B): 2.5 kN/m² |
| `concreteMethods` | αcc: 0.85 |

Not covered: the national snow, wind and seismic maps (enter the site's sk, vb,0 and agR), the consequence class factor KFI (CC2 taken), national exposure and cover tables.
