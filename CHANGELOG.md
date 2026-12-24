# Changelog

What changed in each release, for engineers. Each release's full notes and setup are on
[Releases](https://github.com/The-Studio-of-Sadiq/SAEngine/releases). SAEngine is alpha:
check every result independently.

## Unreleased

- **Fixed: tool windows that showed passes nobody had checked.** Ribbon windows of Design, Code
  Checks, Charts, Seismic, Wind, Serviceability and Dynamics read results under names the engine
  does not use. They showed empty tables, stand-in rows marked OK or, in Storey Drift, the storey
  height as the drift. They now read the design report and the storey results of the last run,
  and refuse when there is nothing to show. The Design window, the results view and the report
  were not affected. **Alpha 2 to Alpha 5 have this fault: do not rely on those ribbon windows
  there.**
- **Wind drift, sway and the limit table** use the service combinations and limits of the code in
  force; before, each window had its own limit and judged the unfactored wind.
- **Foundation windows** (footing, pile cap, base pressure) show the checks of 9 Substructure.
- **Tools follow the selection:** select a member on the plan and the open tool takes its id, type
  and section, says where each value came from and works out the result. Tools that write files
  wait for Run.
- **Apply and Undo beside the result:** Rebar Design puts the proposed bars into the object types
  and takes them back.
- **The ribbon keeps its window's tabs** when a tool opens, and changes at once while a long
  calculation runs. Tables show every row.

## Alpha 5 — 0.0.54 (14 Dec 2026)

- **New engineering (first versions, to be checked independently):**
  - steel connections, end plates (4ES/8ES, seismic), the Eurocode component method,
    cold-formed members, tapered members, aluminium with heat-affected zones (#437, #441);
  - timber joints and screws, composite members in fire (#437, #439, #441, #442);
  - site response, piled rafts with a load share consistent with the combined stiffness, pile
    group interaction, post-tensioning tendon layout and time-step losses (#436, #438);
  - shoring, existing masonry, ground-motion record search, cutting patterns, walls with
    openings (#440);
  - shell buckling, bridge construction stages, ice on towers (#439).
- **Fire chapter:** life-safety checks (occupant load, exits, travel distance) from the code
  pack (#439, #442).
- **Code packs:** National Annexes of the Eurocodes, and a corrected UK combination (#439,
  #442); researched town values in the country packs; least f'c and greatest fy checked
  against the standards' texts (#295); wall surcharges and 12 load and zone checks read from
  the pack (#443, #444).
- **Ribbon:** duplicate buttons run the one built feature (#443).
- **Editing through shared actions, with undo:** floor-plan CAD and bulk edits, typical
  floors, the Loads panel, load combinations, piles and pile caps, member stiffness modifiers
  and design overwrites, the MEP and BOQ editors and the forms (#280).
- **Autosave** is on by default, and the status bar says so (#434).
- **Architecture and 3D view:** rooms close along walls and the floor plan's walls; a ground
  plane with the grid lines and labels; walls by kind, dog-legged stairs as designed, railings
  and slabs on grade.
- **Design fixes:** Size Steel Members runs on projects, and the data panels' Run button runs
  (#406); cantilevers and beams on beams are not held to frame-beam rules; a wall across a
  combined footing gets its transverse strip.
- **Sample Frame:** S1 160 mm, S2 190 mm and B5 350x600, so every element passes, the
  long-term slab deflection included.
- **Manual:** tutorial 5, a complete building (Dhaka Residence G+5).
- **Docs:** the research paper (doi:10.5281/zenodo.24914698) and
  [docs/decisions_needed.md](docs/decisions_needed.md), the engineering choices for expert
  review.
- The demonstration videos moved out of the repository: they are assets of the
  [Pre-Alpha 10 release](https://github.com/The-Studio-of-Sadiq/SAEngine/releases/tag/Pre-Alpha-v10).

## Alpha 4 — 0.0.53 (30 Nov 2026)

- **Large buildings:** the design step's memory stays flat as storeys are added (#407).
  Column interaction diagrams are worked out per column on request, 0.1 s each (#408). The
  storey response is kept beside the results, so it opens at once after a restart.
- **New engineering:**
  - user-defined load patterns (#301);
  - member end releases and point springs (#303);
  - rotated, radial and angled grid systems (#300);
  - post-tensioned slab design (#285);
  - Size Steel Members with fuller section tables (#286);
  - cracked long-term deflection and crack widths of FE slabs (#302).
- **Exchange:** SAFE .f2k files and result-level round trips with other analysis programs
  (#305).
- **Terminal and actions:** `saengine <noun> <verb>` commands, the missing shared edits, and
  undo (#280).
- **FEM results:** continuous member diagrams and smoothed shell contours; the 3D view shows
  the Results tab.
- **Fixes from the walkthroughs:**
  - Floor Plan: Beam, Point and Wall Load act on the selected members (#396); the member
    pick list closes properly (#397); load values keep clear of member labels (#403).
  - Design Reinforcement keeps its proposal when the tab is shown again (#398); types without
    bars, slabs included, are ticked (#402).
  - Run All keeps a failed run's message until it is dismissed (#401).
  - No false "closed unexpectedly" prompt after opening a project (#400).
  - The Tables panel fits short windows and shows only the active part's tables (#399).
  - Wizard site class, built-in load patterns and the parts list layout (#403).
- **Verification pack:** structural, advanced analysis, and BIM and MEP depth tests (#298,
  #290, #299).

## Alpha 3 — 0.0.52 (25 Nov 2026)

- **Start page:** no ribbon until a project is open; a translucent (acrylic) backdrop on
  Windows 11.
- **Project stages:** a stage after the analysis no longer shows as done or in progress while the
  analysis is not done or out of date (#274).
- **Output log:** the log panel stays out of the way unless you open it or a run asks for it
  (#272).
- **Faster reruns:** buckling results are kept between runs of the same model (#278); section
  properties are worked out one by one, which removes a worker crash on 20- and 30-storey
  buildings (#277).
- **Release builds:** the setup is now built and smoke-tested on GitHub Actions (#275).

## Alpha 2 — 0.0.51 (25 Nov 2026)

- **A full ribbon in every window:** Office-style ribbons with tabs and groups for each part and
  sub-window (Soil, Substructure, Floor Plan, BIM, MEP, FEM and its sub-views, Documents,
  Settings sections and more). The ribbon follows the active window, so only the tools for what
  you are working on show; no tool appears twice in a window. Tabs and groups fill the row.
- **Every ribbon button works:** 5,340 buttons each open an input panel and run a real
  calculation or project check (inputs with units and defaults, results, tables and notes), with
  a clear message when the project lacks the data instead of blank results.
- **Hand-checked calculators:** 1,816 known-answer tests compare the calculators with
  independent hand calculations. They found and fixed wrong results, among them a plate
  temperature moment 1000x too large, beam-column joint shear about 12x too low, a wind
  acceleration check that always gave 0, a floor natural frequency of 22 Hz instead of 7 Hz,
  lap splices that returned the development length, punching capacity given as a stress, and
  strut-and-tie checks that ignored the project's own model.
- **BIM and coordination:** section box, 3D measure, hide and isolate in the BIM and FEM 3D views;
  electrical boards, cable sizing, voltage drop and short circuit; more interoperability.
- **Floor plan CAD:** Space/Enter repeat, PEDIT, path arrays, lasso selection, text and dimension
  styles, and the remaining AutoCAD 2D parity items.

## Alpha 1 — 0.0.50 (19 Nov 2026)

The first alpha.

- **The floor plan is a CAD drawing:** each storey has its own editable drawing (saved as a DXF
  beside the floor plan) with AutoCAD-style 2D drafting: lines, polylines, circles, arcs,
  rectangles, polygons and donuts; trim, extend, offset, fillet, chamfer, scale, stretch, arrays,
  break, join, explode, lengthen, align and mirror; dimensions, text, leaders, tables, centre
  marks and hatch; blocks and attributes; layers, colours, linetypes and lineweights, MATCHPROP;
  distance, area and list inquiries. Commands can be typed in the command line as in AutoCAD.
- **Drafting aids:** a status bar under the plan with SNAP, GRID, ORTHO (F8), POLAR, OSNAP with
  all its modes, OTRACK and dynamic input, the cursor position, and the current layer and
  properties. New drafting goes on the DRAFT layer.
- **Selection and grips:** window, crossing, fence, polygon, All, Last, Previous, Remove and Undo
  at every Select objects prompt; click a drafted object for its grips and Stretch, Move, Rotate,
  Scale or Mirror it.
- **Drafting to members:** drafted shapes become beams, walls or slabs (the `convert` command);
  `drafting.*` actions for the AI and scripts.
- **Grid Lines toggle**, and Grids & Stories before Plan in the project parts.
- No stock VS Code Welcome page.

## Pre-Alpha 10 — 0.0.49 (13 Nov 2026)

The last pre-alpha. From here on releases are alpha.

- **The AI assistant builds and changes projects:** the SAEngine mode in the title-bar chat
  (GitHub Copilot sign-in or your own API key) creates a whole building from one prompt, runs it,
  designs it and writes the report, through the same 59 actions as the command line
  (`saengine action`) and scripts. Every change shows as a change set to accept or undo, every run
  asks first, and the AI is refused what the engineer would be refused. See the video among
  the assets of the
  [Pre-Alpha 10 release](https://github.com/The-Studio-of-Sadiq/SAEngine/releases/tag/Pre-Alpha-v10).
- **Shared actions:** `saengine action list|describe|run|batch`, the RPC and SDK 1.1.0.
- **Speed:** a 10-storey Run All down from 7.2 to 2.7 minutes (alpha 10, wave 1).
- **A clearer window:** the stage bar (Site & Soil › Model › Loads › Analysis › Design › Drawings ·
  BOQ · Report) showing done, out of date or failing; the model view in the centre, Properties on
  the right and Tables below, with one selection everywhere; VS Code's developer tools out of the
  way unless developer mode is on.
- **One New Project wizard** with the project, site and use, and the grid and storeys.
- **The new SAEngine logo and typography** across the app.
- **Trust:** impossible input refused with the reason; delete confirmation for important data; a
  consent dialog before any data goes to an AI provider; diagnostics off by default; Help › Report
  a Bug / Send Feedback, sent publicly as a GitHub issue or privately by e-mail.
- **Live co-editing:** several engineers in one part at once over a relay on the office network,
  with each colleague's selected members outlined on the plan in their colour.
- **Each code pack sets its own least f'c and greatest fy.**
- **Detailing:** one direction's bottom bars raised at crossing beam joints.
- **Fixes:** the engine no longer hangs on opening a project (a lock-order deadlock); the ≡ File
  menu opens on Windows; Properties shows the selection once and applies a field when you leave
  it; a rotated column's label is no longer drawn twice.

## Pre-Alpha 9 — 0.0.48 (11 Nov 2026)

The design code becomes a full setting: 34 code packs beside BNBC 2020 (ACI 318 + ASCE 7, the
Eurocodes with National Annexes, the Indian Standards and packs for 25 other countries and
legacy codes), display units per project (SI or US), base isolators and dampers, pushover
acceptance, nonlinear time history, staged construction with creep and shrinkage, assessment and
retrofit, and more exchange formats.

## Pre-Alpha 8 — 0.0.47 (3 Nov 2026)

Most of the remaining BNBC 2020 provisions; the design code as a setting with BNBC 2020 as the
default pack and every value overridable; shear walls in Design Reinforcement.

## Pre-Alpha 7 (29 Oct 2026)

The site plot on the map and the floor plan; bored piles with pile caps on their own pile grid; a
first architecture layer whose walls and rooms load the model and go into the bill. The release
check ran on a 10-storey building.

## Pre-Alpha 6 (28 Oct 2026)

The usability release: every screen walked as an engineer would, from the soil report to the
exports, and what got in the way fixed. Run All says exactly what it did and did not do.

## Pre-Alpha 5 — 0.0.42 (24 Oct 2026)

The structural office prototype: from the soil report to construction drawings, with design mode,
ductile detailing, walls, stairs, steel members, and imports from ETABS, STAAD.Pro and SAP2000.

## Pre-Alpha 4 — 0.0.34 (18 Oct 2026)

Building services in 7 MEP for the structural engineer who coordinates them: plumbing with the RC
tanks, HVAC loads with EnergyPlus, electrical loads.

## Pre-Alpha 3 (18 Oct 2026)

The chain from the ground up, from the soil report to the exports, with MEP coordination
(equipment loads, sleeves and openings, clash checks).

## Pre-Alpha 2 (17 Oct 2026)

A simpler, more minimal interface.

## Pre-Alpha (16 Oct 2026)

The first public build.
