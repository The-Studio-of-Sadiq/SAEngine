<p align="center"><img src="workbench/resources/brand/saengine-lockup.svg" alt="SAEngine" width="560"></p>

# SAEngine

**Free, open-source structural analysis and design.** SAEngine takes a building from the soil
report to finite element analysis (OpenSees), reinforced concrete and foundation design, drawings,
the bill of quantities and the calculation report, in one program. Building codes come as code
packs: BNBC 2020 by default, with ACI/ASCE, the Eurocodes, the Indian Standards and more.

[Website](https://thestudioofsadiq.tech/SAEngine/) ·
[Wiki](https://github.com/The-Studio-of-Sadiq/SAEngine/wiki) ·
[Download](https://github.com/The-Studio-of-Sadiq/SAEngine/releases) ·
[Project board](https://github.com/orgs/The-Studio-of-Sadiq/projects/8) ·
[Changelog](CHANGELOG.md)

> **Pre-alpha.** For trying out and feedback, not yet for design work you sign. Check every
> result independently.

Under the hood SAEngine is a native fork of Code - OSS: its engineering features are native
workbench contributions (not webview extensions), and existing open-source engines are reused
wherever they exist.

- **Get started:** [Installing](https://github.com/The-Studio-of-Sadiq/SAEngine/wiki/Installing) and
  [Getting Started](https://github.com/The-Studio-of-Sadiq/SAEngine/wiki/Getting-Started) on the wiki.
- **User manual:** [docs/manual](docs/manual/README.md), with tutorials and a glossary, also as one
  PDF ([SAEngine-User-Manual.pdf](docs/manual/SAEngine-User-Manual.pdf)).
- **Engineering decisions:** [docs/engineering-decisions.md](docs/engineering-decisions.md), the
  choices behind SAEngine's results where a code is silent, misprinted or open to more than one
  reading.
- **Research paper:** *SAEngine: an open source engineering integrated development platform for
  structural analysis and design* (preprint, December 2026),
  doi:[10.5281/zenodo.24914698](https://doi.org/10.5281/zenodo.24914698); also in the repository as
  [docs/paper/SAEngine-paper.docx](docs/paper/SAEngine-paper.docx).
- **Help and reports:** [SUPPORT.md](SUPPORT.md); confidential reports and security:
  [SECURITY.md](SECURITY.md).
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).
  Pull requests go into the `beta` branch; `main` holds releases.

## Modules

1. Soil report importer and form generator
2. Project type, design codes (BNBC, ACI, AISC, ...) and design checks
3. Material editor (material composition)
4. Object editor (beam, column, slab, wall, ...)
5. Floor plan CAD
6. 3D BIM model
7. MEP
8. FEM analysis and design (OpenSees)
9. Substructure analysis
10. BOQ analyzer
11. Exporter

## Projects

SAEngine opens on a start page (New Project, Open Project, the sample project, import, recent
projects; also *File > New Project...* / *Open Project...*). New Project is one wizard: the
project, its site and use, and the grid and storeys. A project is a folder with a
`<name>.saengine` manifest and one folder per module:

```
Office Building/
├─ Office Building.saengine
├─ 01 Soil Report/soil-report.json
├─ 02 Project Settings/project-settings.json
├─ 03 Materials/materials.json
├─ 04 Objects/objects.json
├─ 05 Floor Plan/floor-plan.json
├─ 06 BIM/bim.json
├─ 07 MEP/mep.json
├─ 08 FEM/model.osmodel
├─ 09 Substructure/substructure.json
├─ 10 BOQ/boq.json
└─ 11 Exports/
```

### Material and object libraries (Parts 3 and 4)

`03 Materials/materials.json` (`saengine.materials/1`) holds the project's physical
materials; `04 Objects/objects.json` (`saengine.objects/1`) its structural object types
(beam, column, brace, slab, wall, staircase, footing, pile cap, pile). Both use fixed SI
units (mm, MPa, kg/m³). Material categories and property groups follow IFC
(`Pset_MaterialConcrete`, `Pset_MaterialSteel`, ...); profiles use the IFC profile
definitions and parameter names, and become section properties through
[sectionproperties](https://github.com/robbievanleeuwen/section-properties). Concrete and
mortar record their mix (nominal volume ratio or design mix in kg/m³) for quantities.
New projects start with a BNBC 2020 / common Bangladeshi material set; each value records
its standard or code formula.

Both files open in **visual editors** (`contrib/saengineLibrary`): a list grouped by
category or kind, and a form generated from the schema with units, dropdowns for
references (materials, rebar, mortars, piles) and per-field validation. Only valid values
are written, as undoable edits to the file's text model, so Save, Undo/Redo and hot exit
work as usual. The raw JSON stays reachable on purpose via *Reopen Editor With...*.

The formats are Pydantic models in `python/src/saengine/library`, the single source of
truth. Their JSON Schemas give validation and completion in the JSON editor. After changing
a model, regenerate the workbench copy (a test fails when it is stale):

```powershell
.venv\Scripts\python -m saengine.library.export workbench\src\vs\workbench\services\saengineProject\common\projectLibraries.generated.ts
```

The manifest, the module folders and each module's main file are core items: the
Explorer shows them with a lock and refuses to delete, rename or move them, and they are
recreated if removed outside SAEngine. Users can add and remove anything else. The
`.json` main files are versioned placeholders until their module is implemented.

## Repository layout

| Path | Contents |
|---|---|
| `workbench/` | Code - OSS fork, branded via `workbench/product.json` |
| `workbench/src/vs/workbench/contrib/saengineFem/` | Native FEM model editor (`*.osmodel`) |
| `workbench/src/vs/workbench/services/saengineProject/` | Project detection, core-item protection and restore |
| `workbench/src/vs/workbench/contrib/saengineProject/` | Start window, New/Open Project commands |
| `workbench/src/vs/workbench/contrib/saengineFem/electron-browser/` | Run Analysis / Check Python Runtime commands (desktop) |
| `workbench/src/vs/platform/saengine/` | Shared-process service hosting the Python backend |
| `packages/fem-viewer/` | FEM viewport library: three.js + [That Open Engine](https://github.com/ThatOpen/engine_components), bundled to one ESM file |
| `python/` | `saengine` Python package: JSON-RPC server (pygls) over the opensees-studio core |
| `third_party/opensees-studio/` | Git submodule, pinned: model schema, OpenSeesPy runner, result services |
| `legacy/` | Earlier prototypes kept for reference only (see `legacy/README.md`) |
| `scripts/run-saengine.ps1` | Windows launcher for the branded dev build |

## FEM architecture (module 8)

- **Model format:** the [opensees-studio](https://github.com/ogunc/opensees-studio)
  `.osmodel` JSON schema. Its headless core (Pydantic model, OpenSeesPy runner,
  results store, response spectrum, SRSS/CQC) will be the Python backend.
- **Solver:** OpenSeesPy.
- **Viewport:** `packages/fem-viewer`, loaded lazily by URL from the workbench
  renderer (`resolveAmdNodeModulePath`). The renderer cannot resolve bare module
  specifiers, so the package bundles its dependencies with esbuild. The build also
  removes one `innerHTML` assignment from That Open (its hidden logo), because the
  workbench enforces Trusted Types.

- **Backend process model:** the workbench's shared process
  (`platform/saengine/node/femSolverService.ts`) starts
  - one `python -m opensees_studio.run` per analysis run, reading its JSON-lines
    progress protocol (a solver crash only ends that run), and
  - one long-lived `python -m saengine.rpc` JSON-RPC server (LSP framing,
    `vscode-jsonrpc` ↔ `pygls`) for validation and result queries.

Opening any `*.osmodel` file shows it in the **FEM Model Viewport** (grid, members,
nodes, supports, click selection). Use *Reopen Editor With...* to edit the JSON.
The ▷ **Run Analysis** button in its title bar validates the model, lets you pick
cases, shows solver progress, writes results to `<model>.results/` next to the model,
and prints the result tables to the **SAEngine Analysis** output channel.

## Build and run (Windows)

1. Python backend. OpenSeesPy 3.8 on Windows is built against Python **3.12**
   exactly (`pymanager install 3.12` with the Python install manager):

   ```powershell
   git submodule update --init
   python3.12 -m venv .venv
   .venv\Scripts\python -m pip install -e third_party\opensees-studio -e "python[dev]"
   cd python; ..\.venv\Scripts\python -m pytest
   ```

   The workbench uses `.venv` next to the sources by default; set
   `saengine.python.path` to use another interpreter. *Structural Engineering:
   Check Python Runtime* verifies it.

2. Build the viewer:

   ```powershell
   cd packages\fem-viewer
   npm install
   npm run build
   ```

3. Install and build Code - OSS following [its instructions](./workbench/README.md).
   The viewer is linked into the workbench as `"@saengine/fem-viewer": "file:../packages/fem-viewer"`.
   For client-only rebuilds: `npm run build-fast -- --client-only` in `workbench/`.
   Native modules must be built for Electron; if logs and output channels stay empty
   ("Could not locate the bindings file" for `spdlog`), run
   `npm rebuild @vscode/spdlog` in `workbench/` (needs Visual Studio Build Tools).

4. Launch:

   ```powershell
   .\scripts\run-saengine.ps1
   ```

   The launcher creates a branded `SAEngine.exe` from the cached Electron runtime and
   keeps its profile under `%APPDATA%\SAEngine`. It reopens the last project, or shows
   the start window; new projects default to `%USERPROFILE%\Documents\SAEngine Projects`.

   For **Desktop and Start Menu shortcuts** that start SAEngine without a console window,
   run `.\scripts\install-shortcut.ps1` once (again after moving the repository). After
   code changes, rebuild with `npm run transpile-client` in `workbench/` before launching.

## License

SAEngine is licensed under the [GNU Affero General Public License v3.0](./LICENSE),
which is required to reuse opensees-studio (AGPL-3.0). The Code - OSS sources in
`workbench/` remain under their original MIT license (`workbench/LICENSE.txt`).
OpenSees/OpenSeesPy are distributed by the Regents of the University of California
under their own license; commercial use of OpenSees requires a license from UC Berkeley.
