# Third-party data of the verification pack

## bsi-building-architecture-ifc2x3.ifc

- **What:** `Building-Architecture.ifc` of the "Simple-Scene" set, IFC2X3 (CoordinationView 2.0),
  exported by the IFC manager for SketchUp 5.6.0 (header dated 2026-06-23). Four walls with
  `Qto_WallBaseQuantities`, two spaces, three slabs, one storey.
- **Source:** buildingSMART International, Sample-Test-Files,
  <https://github.com/buildingSMART/Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3%20TC1)/Simple-Scene>
- **Licence:** © buildingSMART International Ltd., licensed under the Creative Commons
  Attribution 4.0 International License (<https://creativecommons.org/licenses/by/4.0/>), as the
  repository's `LICENSE` states. Copied unchanged, only renamed.
- **Used by:** case DI1 (`cases/bim_mep.py`), which validates it and adopts its walls and rooms
  through the architect-IFC import.

## saengine-revit-sample-ifc2x3.ifc, saengine-revit-sample-ifc4.ifc

- **What:** SAEngine's own Revit-exported sample (issue #299). It is one storey: a 10 × 6 m box
  of 200 mm walls and a 100 mm partition at x = 6 m. It has a door and a window opening, a
  150 mm ground slab, a 200 mm roof slab, and two rooms (Office, Store). It was exported by
  Autodesk Revit 2027.3 to IFC2X3 (Coordination View 2.0) and IFC4 (Reference View) with base
  quantities.
- **How it was made:**
  - The add-in `revit-addin/SAEngine.IfcSample` builds the model through the Revit API, and
    `scripts/verification/make_revit_ifc_sample.ps1` runs it.
  - The project is created without a template, and no loadable families are used. The wall and
    floor types and the materials are the add-in's own (`SAE ...`).
  - So the files hold no Autodesk template or family content, only the exporter's header and
    the model above.
  - They were made with the Revit Education licence. The owner checked that its terms allow
    this use (2026-12-01).
- **Licence:** © SAEngine contributors, under the repository's AGPL-3.0 licence (the add-in
  that makes them is MIT, like the rest of `revit-addin`).
- **Used by:** case DI1, which validates both files and adopts their walls and rooms. It
  checks the wall lengths and widths against Revit's quantities, and the rooms' net areas
  against hand values (Office 5.85 × 5.80 m, Store 3.85 × 5.80 m).

No openly licensed third-party Revit- or ArchiCAD-exported sample could be confirmed:
buildingSMART's older Revit and ArchiCAD files were removed from that repository's history, and
the licence of KIT's AC20-FZK-Haus is not stated where it is published.
