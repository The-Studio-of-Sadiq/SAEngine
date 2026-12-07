# Eurocodes with the National Annexes of Sweden (`eurocodes-se`)

A National Annex pack: it `extends` the base pack `eurocodes` (recommended values) and sets only the Nationally Determined Parameters listed below; every other table and value is the base pack's. Choose it in **02 Project Settings → Design code** or in the **New Building** wizard.

Every value, with its clause and how sure it is, is in [`VERIFY.md`](VERIFY.md): no value is confirmed against the printed annexes yet.

## What it sets

| Table | What |
| --- | --- |
| `combinations` | ULS equation: 6.10ab |
| `combinations` | Partial factor of the permanent actions: γG 1.35, ξγG 1.2 |
| `combinations` | Safety class factor on the actions: γd 0.91 |
| `combinations` | Combination values of the accompanying actions: Q 0.7, snow 0.7, wind 0.3 |
| `areaLoads` | Imposed load qk (category B): 2.5 kN/m² |
| `geotechnicalMethods` | Design approach of footings, piles and retaining structures: DA3 |

Not covered: the national snow, wind and seismic maps (enter the site's sk, vb,0 and agR), the consequence class factor KFI (CC2 taken), national exposure and cover tables.
