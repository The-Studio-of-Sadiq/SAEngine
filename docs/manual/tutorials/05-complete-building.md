# Tutorial 5: A complete building — Dhaka Residence G+5

You will open a finished example, a G+5 residential building carried from the soil report to the
issued drawings, and walk through it part by part: what each part holds, how it was entered, and
what the checks say. Use it as a template for your own projects and as a reference for what a
complete SAEngine project contains.

Time: about 45 minutes.

You need the archive [dhaka-residence-g5.civil](../files/dhaka-residence-g5.civil). The project,
its client, its address and its boreholes are synthetic.

The building: a residential frame in Dhaka on grids A–D (0, 6, 12, 18 m) and 1–3 (0, 5, 10 m).
A ground floor of parking (2.45 m), five typical floors of two flats each (3.2 m), a roof
terrace at +18.45 m and a stair room with the overhead tank at +21.45 m. RC special moment
frames carry all the lateral load; the lift shaft is non-structural brick.

## 1. Open the example

1. **≡ › File › Open Project Archive...** (or double-click the file) and pick
   *dhaka-residence-g5.civil*. Choose a folder for it:
   SAEngine unpacks the project there and opens it.
2. Click **Run All** in the title bar. It takes a few minutes. The notification sums up:

   *Run All done: design 376 pass · joints 76 pass · foundations 29 of 29 pass · plumbing,
   HVAC, electrical and fire: all checks pass*

The **Overview** shows every part done, from *1 Soil Report: 3 boreholes* to *11 Exports*.

![The Overview of the finished example](../images/t5-overview.png)

## 2. Soil report

Open **1 Soil Report**. Three boreholes stand around the building: BH-1 and BH-2 at the front
corners, BH-3 behind it. Each log has the same four strata (fill, stiff silty clay, sandy silt,
dense fine sand with mica) and an SPT every 1.5 m; the water table is 2.5–3.0 m down.

- **Site class SD**, from BH-3, which was drilled to 30 m so that Table 6.2.13's top 30 m are
  measured rather than extrapolated.
- The **bearing table** gives the net allowable pressure by footing width and depth; for 4 m
  footings at about 2 m depth it is close to 150 kPa, shear governing.
- **Liquefaction**: none of the 46 SPT points is liquefiable (the clays screen out, the sands
  are dense).

Project Settings › Foundation has no allowable bearing typed in, so every footing takes its
pressure from this report.

## 3. Project settings, materials and objects

**2 Project Settings** holds the project information that goes into the title blocks (number
*SAE-EX-005*, client, address, the engineer of record, drawn / checked / approved), the code pack
(BNBC 2020), residential occupancy category II, site Dhaka (seismic zone 2, wind 65.7 m/s), the
area loads (floors 2.0 kPa live and 1.2 kPa finish, stairs 4.8, roof 1.0, balconies 4.8) and the
load combinations.

**3 Materials** has C27.6 concrete and B420DWR bars. **4 Objects** has 15 types: columns
C400x400 to C700x700, beams B275x600 and B300x500, the slab S150, the brick walls W250 and
W125, the staircase STR1, the tie beams, and two types for beams carried on other beams:

| Type | Bars | Why |
| --- | --- | --- |
| B300x500-S16 | 5Ø16 top, 4Ø16 bottom, 3-leg Ø10 stirrups | balcony cantilevers, balcony edge beams and lift beams landing on 300 mm beams: a Ø20 hook needs 296 mm, more than a 300 mm beam holds |
| B300x500-S12 | 4Ø12 top, 6Ø12 bottom, 4-leg Ø10 stirrups | beams landing on 275 mm beams |

## 4. Floor plan and building model

**5 Floor Plan** holds the structure: 76 columns, 158 beams, 50 slabs and 125 walls on nine
storeys. The perimeter and the flat-dividing walls are W250 brick and the partitions on grid 2
are W125, all non-structural (they load the beams under them, they do not resist sideways
load). The lift shaft is four W250 walls standing on the ground slab.

**6 BIM** adds what the floor plan does not hold: the stairs ST1–ST6, the slab openings for the
stair and the lift, and the wall openings (doors, windows, the 3.2 m parking shutters). Open
**6 BIM › 3D View**: the building stands on the ground plane with the grid lines A–D and 1–3
dashed on it.

![The building model in 3D](../images/t5-3d.png)

## 5. Architecture: rooms, partitions, doors, finishes

Open **6 BIM › Architecture**. On every typical floor (Level 1 to Level 5) the light partitions
are drawn here, as architecture walls of type *PW125* (brick 100 mm with plaster both faces),
with their doors (*DB* room door, *DT* toilet door, *DL* double living door). Rooms are found
between these partitions **and the brick walls of the floor plan**: a room needs walls all
around, whichever part they are drawn in.

Each flat has six rooms:

| Room | Area (net) | Floor finish |
| --- | --- | --- |
| Living / Dining | 28.0 m² | FF1 homogeneous tile |
| Kitchen | 8.4 m² (flat A), 5.5 m² (flat B) | FF2 anti-skid tile, wet |
| Dining | 7.9 m², 5.2 m² | FF1 |
| Bedroom | 19.3 m² | FF1 |
| Passage | 4.1 m² | FF1 |
| Toilet | 3.7 m² | FF2, wet |

The ground floor has the car parking (122.7 m²), the entrance lobby, a guard room, the meter
room and the pump room; the roof has the roof terrace (bounded by room separators along the roof
edge, where there are no walls) and the stair room.

Each room carries its use from the code pack (residential, parking, corridors, stairs, roof) and
its finishes. The analysis takes them over the floor's flat values: a room's floor finish
replaces the floor's 1.2 kPa, its use sets its live load. The wet rooms give the plumbing its
fixtures.

![Level 1 in the Architecture editor: partitions, doors and the rooms with their areas](../images/t5-architecture.png)

## 6. Building services

Open **7 MEP**.

**Plumbing and drainage.** Water comes from the city main into an underground reservoir in front
of the building, a lift pump fills the overhead tank on the stair room roof, and the flats are
fed down from it by two cold-water risers. The fixtures come from the wet rooms: 50 people,
9.0 m³ a day. Soil and waste stacks run down beside the toilets and kitchens, four rain-water
pipes from the roof drains, and the sewage goes to the public sewer.

- *Overhead tank 4.5 m³, underground reservoir 9.0 m³*; the pump delivers 37.5 l/min at 26.6 m
  (a 0.37 kW motor).
- Level 5 is ticked **Booster** in the plumbing storeys table: the overhead tank stands only
  about 4 m above its showers, 1.5 m short of the pressure they need, so a booster pump from the
  tank feeds that floor (*34 l/min at 3.5 m head*).
- Every riser and stack crossing a slab has its sleeve (64 in all).

**Electrical.** Connected load 81.2 kW, maximum demand 76.4 kVA: above 50 kW, so the supply is
11 kV with a compact substation (one 100 kVA transformer) in a kiosk in the front setback. The
main distribution board stands in the meter room, a cable tray rises in its own 400 × 200 mm
shaft beside the lift, and each flat has its board (lights, sockets, kitchen, water heater, two
split ACs). A standby generator carries the lift, the pumps and the common lights. Lightning
protection uses the column bars as three down conductors.

**Fire.** For this G+5 residential building with ten flats the fire checks require no hydrant,
sprinkler or detection system, and they pass.

**HVAC.** Split units per room with an exhaust fan in every toilet.

## 7. Analysis and design

Open **8 FEM**. The model is derived from the building model with its loads (the rooms' finishes
and uses, the walls as line loads on the beams, the overhead tank), analysed for gravity, wind
and the response spectrum, and designed:

- RC special moment frame, Seismic Design Category D, R = 8, height 22.6 m.
- *Design checks pass: all 376 members, 76 beam-column joints, 7 diaphragms and 3 seismic
  requirements*.

Choose **Show** *Design Utilisation* and click a member for its checks. Two things that took a
change while the example was built:

- The lift shaft walls are brick, not RC: an RC core would have taken most of the earthquake
  and needed a mat of its own. The frame carries the lateral load alone.
- The joints at A2 and D2 on Level 1 were at their joint-shear limit; their columns are
  C700x700 on that storey only.

## 8. Foundations

Open **9 Substructure**: twelve isolated footings, 2.9 m to 4.8 m square and 650 to 1000 mm
thick, joined by 17 tie beams, and a 150 mm slab on grade under the ground floor. Each footing
is checked for bearing (with the soil report's pressure), settlement and differential
settlement, punching and one-way shear, flexure and the bars' development: *all 29 pass*, the
largest utilisation 0.97.

## 9. Bill of quantities and deliverables

**10 BOQ** measures the whole building, structure, architecture and services, among them:

| Item | Quantity |
| --- | --- |
| Concrete | 558 m³ |
| Reinforcement | 80.9 t |
| Formwork | 2,775 m² |
| Excavation | 579 m³ |
| Plaster | 3,452 m² |
| Floor and wall tiles | 1,240 m² |
| Cement | 5,126 bags |

**11 Exports** holds the issue set: **Export Drawings** writes 212 files with a PDF set:

- **A-101 to A-107**: architectural plans with rooms, areas and finish codes, elevations,
  sections, the door and window schedule (the floor plan's openings marked D1, W1, ... by size)
  and the room finish schedule.
- **S-101 to S-1xx**: general notes, the foundation plan and details, framing plans, slab
  reinforcement, the column schedule, beam elevations and wall details.
- **P-, E-, M-, MC-**: plumbing and drainage, electrical, HVAC and MEP coordination plans and
  schedules.

The design report (PDF), the IFC model and the bill of quantities (Excel) complete the
deliverables. Export Drawings reports nothing *to resolve before issue*.

## What to take from it

- Every part is filled in: a project is complete when the Overview shows every part *done* and
  Run All and the drawings report nothing to resolve.
- Rooms are what the architecture, the loads, the bill and the services share: draw them early.
- Read every failing check for what it asks. Here the answers were bigger footings, smaller bars
  where a hook did not fit, a booster pump, an electrical shaft and an 11 kV supply, each one
  the change the check named.
