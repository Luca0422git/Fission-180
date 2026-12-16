# Which parts of FreeCAD Fission 180 needs on the Quest (W8: freecad-modules)

Wave 1 research, 2026-12-14, branch `experimental-vr`. Nothing in Fission or FreeCAD was changed.
Scripts and raw outputs: `.fission180-cache/quest-native/freecad-modules/` (listed in section 9).

## In plain words

- The FreeCAD we ship today unpacks to **3,207 MB** of files. Fission uses only a part of it. The parts
  needed to **model in VR** (sketch, extrude, fillet, hole, pattern, move, sheet metal, plastic,
  surface tools) add up to about **532 MB** of files in today's Linux build. The rest of the everyday
  workspaces (mesh, drawings, joints, STEP/DXF/SVG import and export) add **75 MB** more. Simulation
  and manufacture add **218 MB** and can stay out at first. About **2,410 MB** of the AppImage is
  never needed. *(Corrected by verification: was "2,380 MB"; Fission's own 25 MB, counted in the
  532 MB, is not part of the AppImage.)*
- Fission's own Python is lean: apart from FreeCAD and Qt it uses only **pivy** and **numpy**
  (plus optional extras for simulation and manufacture). It never uses scipy, pandas, matplotlib,
  requests, yaml or lxml; those are there for FreeCAD's own workbenches.
- **Memory**: a trimmed build was simulated on the PC version. Fission started in **447 MB**
  instead of **717 MB** (-270 MB, -38 %), and a sketch + extrude + fillet worked. Most of the
  saving is FreeCAD loading things Fission never uses: the start-up code of the BIM and Draft
  workbenches costs about 200 MB at every start (it loads two resource files of 38 MB and 26 MB
  of Python; BIM's file is first loaded by the small Tux module's start-up code, then by BIM's
  own, so it goes away only when BIM itself is left out), and Fission's own start pulls in
  FreeCAD's mesher libraries (SMESH, VTK) through the Mesh workbench.
- **Two build rules** in FreeCAD force extra modules in: the module that turns bodies into
  meshes (MeshPart) always builds the big SMESH mesher and VTK, and Joints (Assembly) drag in Draft and TechDraw.
  Small `FISSION180:` patches would remove both (not written yet: wave 2). *(Verification: since
  this report, wave 2 has already patched the MeshPart rule for Android only, core-patches.md #23.)*
- **One real danger**: if a design made on the PC contains objects of a module the Quest build
  leaves out, FreeCAD drops those objects when the design is opened (it only prints one line per
  object), and saving writes the design without them, with no warning. This was measured (9
  objects in, 2 saved). *(Corrected by verification: Fission's own simulation studies and
  manufacture setups are plain FreeCAD objects and survive; what would be lost is a solved
  study's FEM run, i.e. its mesh, solver and detailed results, and anything made with FreeCAD's
  own FEM, CAM, drawing or assembly tools. See section 8.1.)* Wave 2 must add a guard before any
  tier is left out.

## 1. How this was measured

| What | How | Where it ran |
|-|-|-|
| Every import in Fission's program code | AST scan of all 709 files of `src/Mod/Fission180/fission180` (imports at module level and inside functions, inside `try` or not) | `scan_imports.py` -> `imports_program.json` |
| Modules Fission reaches without `import` | AST scan of string constants: FreeCAD type ids (`"PartDesign::Pad"`), command names (`"Sketcher_CreateLine"`), workbench names | `scan_strings.py` -> `strings_program.json` |
| What really loads | FreeCAD 1.1.4 AppImage (`.fission180-cache/freecad/squashfs-root`) with Fission linked in as an add-on, GUI under xvfb; an import tracer (a user module `00probe` that wraps `builtins.__import__`, which FreeCAD's C++ `loadModule` also goes through) records who first imports each module; `/proc/self/maps` and `/proc/self/smaps` for libraries and memory | `probe_gui.py`, `run_probe.sh`, `trace/probe_trace.py`, `out/`, `samples/` |
| Trimmed builds | Same AppImage, with `--disable-addon <Mod>` (FreeCAD skips that module's `Init.py`/`InitGui.py`) and the tracer refusing imports of the left-out modules (as if not built) | `PROBE_ARGS`, `PROBE_BLOCK` in `run_probe.sh` |
| What each module links | `readelf -d` NEEDED, followed transitively inside the AppImage | `elf_closure.py` -> `elf.json`, `needed_direct.txt` |
| Installed size | Real file sizes (symlinks resolved, every file counted once, in tier order) | `tier_sizes.py` -> `tiers.json` |

Sandbox: 4 shared x86_64 cores, Mesa llvmpipe (software OpenGL, no GPU). All sizes are the
**x86_64 conda build** in the AppImage; arm64 Android builds will differ (not measured; the
Android-specific substitutions are in section 7). MB means 1,000,000 bytes everywhere, memory
included. Memory numbers are RSS in this sandbox:
llvmpipe alone holds ~70 MB of it, which the Quest will not have; the Quest's own GPU driver
has a cost nobody has measured yet. Repeated runs gave the same RSS to within 0.6 MB
(3 samples each: full 716.9/717.0/717.1 MB at start and 802.7/803.1/803.3 MB after modelling,
tier 1 447.1/447.4/447.1 and 551.3/551.6/551.5 MB; *verification: was "within 0.5 MB"*), so
single runs are quoted for the other configurations.

## 2. What Fission's program code uses (static scan)

### 2.1 FreeCAD modules

"Imports" = `import` statements (709 files, 7,389 import records); "types" and "commands" = string
constants naming that module's object types or commands (each of these loads the module when
used: `src/Base/Type.cpp:108-128`, `src/App/DocumentPyImp.cpp:343` for `addObject`, `:820` for
`findObjects`).

| FreeCAD module | Imports (files) | Types / commands (files) | Fission features that use it | Tier |
|-|-|-|-|-|
| FreeCAD / FreeCADGui (core) | 537 (400) / 245 (216) | 1,292 `App::`, 41 `Gui::` | everything | core |
| Part (+ BOPTools, its Python) | 481 (156) + 7 `BOPTools.SplitAPI` (3) | 622 `Part::` (142); `Part_SectionCut`, `Part_ShapeFromMesh` | all modelling: sketch (39 files), AI tools (20), sheet metal (11), surface (8), plastic (8), extrude, pattern, fillet, loft, hole, split, move... 211 files | 1 |
| PartDesign | 0 | 510 `PartDesign::` (146); 25 `PartDesign_*` commands | bodies and every feature (extrude, revolve, hole, fillet, chamfer, pattern, sheet metal, plastic) | 1 |
| Sketcher (+ SketcherGui, ProfileLib) | 57 (38) + 2 + 1 | 136 `Sketcher::` (87); 49 `Sketcher_*` commands | sketch mode (39 files), AI sketch tools (17), text, split, derive | 1 |
| Materials / MatGui | 3 (2) | `Material_Edit` | appearance and physical material (`bodies.py`, `material.py`, ribbon) | 1 |
| Show | 1 (`text.py:1248`) | - | texts; also **FreeCAD's Sketcher edit mode imports it** (`src/Mod/Sketcher/Gui/ViewProviderSketch.cpp:3510`) | 1 |
| Fission180XR (VR) | 1 (`vr_view.py:102`) | - | VR | 1 (Android build, W4) |
| Mesh / MeshGui | 8 (3) | 24 `Mesh::` (12); 9 `Mesh_*` commands (ribbon) | MESH workspace, STL/3MF/OBJ export and insert | 2 |
| MeshPart | 8 (5) | - | mesh from a body (export, mesh workspace, plastic advice, AI analysis) | 2 |
| Import / ImportGui | 4+2 (3) | - | STEP/IGES export and STEP import (`exchange.py`, `export.py`, `step_import.py`) | 2 |
| Assembly (JointObject, UtilsAssembly, AssemblyApp) | 3 (2) | 5 `Assembly::` (1) | joints (ASSEMBLE) | 2 |
| Spreadsheet | 0 | 2 (set membership only) | none directly; Assembly imports it (`src/Mod/Assembly/App/AppAssembly.cpp:49`) | 2 |
| TechDraw / TechDrawGui | 2+3 (4) | 19 `TechDraw::`, 1 `TechDrawGui::` (7) | DRAWING workspace, AI drawing tools | 2 |
| Measure | 0 | 0 | none (Fission's Measure is its own); TechDraw links it | 2 (dependency) |
| Draft (`importDXF`, `importDWG`, `importSVG`) | 6 (3) | - | insert SVG/DXF (`insert.py`), DXF/DWG export (`exchange.py`, `drawing_export.py`) | 2 |
| Surface / SurfaceGui | 0 (only `workbench.py:8` loads SurfaceGui) | 0 | **none**: Fission's surface tools use Part only | 2, optional |
| Fem (+ femmesh, femsolver, feminout, femresult, femtools, ObjectsFem) | 15 (1: `simulation.py`) | 4 `Fem::` | SIMULATION | 3 |
| CAM (`Path`, `PathScripts`) | 14 (1: `manufacture_engine.py`) | 2 `Path::` | MANUFACTURE | 3 |
| Image (`Image::ImagePlane`) | - | 3 | canvas (`insert.py`) | core (it is in `src/App/ImagePlane.cpp`) |

Not used by Fission at all: BIM, OpenSCAD, Points, Inspection, ReverseEngineering, Robot, Plot,
Idf, Web, Start, Help, Tux, Test, AddonManager.

Every import of a module outside tier 1 is either inside a function (lazy) or inside `try`
(`joints.py:53-54`, `joints_ui.py:2906`). The only unguarded module-level imports of non-stdlib
modules (besides the core FreeCAD, FreeCADGui and FreeCAD's PySide shim) are of Part (21 files),
Sketcher (`ai/ops/core.py:27`, `ai/ops/sketch_ops.py:20`) and pivy (`vr_panels.py:36`), all
tier 1; numpy's 4 module-level imports are inside `try` with a fallback (`live_shapes.py:28-31`). So Fission's Python loads with tier 1 alone; a left-out
module only makes the tool that uses it fail (measured in section 4).

### 2.2 Python packages (not FreeCAD, not the standard library)

| Package | Imports (files) | Used for | Tier |
|-|-|-|-|
| PySide (FreeCAD's shim) / PySide6 | 46 (14) / 7 (7); `compat.py` re-exports QtCore/QtGui/QtWidgets to 230 files (*verification: was 226; 232 in today's tree*) | the whole interface | core |
| Qt modules actually referenced | QtCore 3,293, QtWidgets 3,063, QtGui 982, QtSvg 5 (`sketch_cursor.py`), QtOpenGL 4 (`neon_shader.py:137`, an FBO for the Neon shader), QtOpenGLWidgets 4 (`report_ui.py:87`, `neon_effects.py:1553`), QtMultimedia 5 (optional sounds, `neon_sound.py:94-99`) | | core |
| shiboken6 | 18 (12) | `wrapInstance` / `isValid` | core |
| pivy | 140 (82), **only `pivy.coin`**, 139 of 140 inside functions | 3D overlays, handles, VR scene | 1 |
| numpy | 38 (18) | live previews (`live_shapes.py:29`, loaded at start), rebuild, analysis, simulation, AI | 1 |
| keyring, secretstorage | 1 each (`secrets_store.py:370`, `:385`, in `try`) | Linux key store; **not in the AppImage**; Android needs the Keystore (W6) | replace |
| PIL | 1 (`simulation_results_panels.py:1942`, in `try`) | simulation result picture | 3 |
| ocl / opencamlib | 2 (`manufacture_engine.py:524`, `:526`, in `try`) | 3D toolpaths | 3 |

Standard library modules with native parts that Fission uses: `ssl` (1 file, AI providers;
needs OpenSSL), `zlib` (9), `ctypes` (6: Windows-only calls except `vr_scene.py:109-133`, which
looks up a FreeCAD symbol by library name), `hashlib` (10), `socket` (4), `xml.etree` (2),
`subprocess` (9 files: video export, simulation, manufacture, sounds, updates, installers).
68 distinct standard-library module names in all, 62 top-level packages (`imports_program.json`).

The tests (`Fission180Tests`, not shipped) use the same set plus `PySide6.QtTest`.

## 3. What loads at start today (measured)

### 3.1 Without a window (`freecadcmd`, every `Init.py`)

39.2 MB RSS. Fission's `Init.py` loads 5 modules (`fission180`, `legacy`, `interface_scale`,
`program_version`, `techdraw_threads`; `techdraw_threads` only creates settings groups, it does
not import TechDraw). FreeCAD's own FEM `Init.py` loads `femtools.migrate_app`. No FreeCAD C++
module is loaded (`out/cmd-started.json`). *(Verification: since this measurement Fission's
`Init.py:53` also loads `fission180.quest_mode`, added at 05:55 for the Quest; not re-measured.)*

### 3.2 With the interface (Fission opens in its workbench)

Who imports what, first time (tracer, `out/fission-started-trace.json`):

| Loaded | First imported by | Needed by Fission at start? |
|-|-|-|
| PartGui, PartDesignGui, SketcherGui, MatGui | `fission180/workbench.py:8-10` (commands of other workbenches) | yes |
| **MeshGui** -> MeshPartGui -> flatmesh -> **SMESH + netgen + VTK** | `workbench.py:8-10`; MeshGui's own start (`src/Mod/Mesh/Gui/AppMeshGui.cpp:148`) imports `MeshFlatteningCommand`, which imports MeshPartGui and flatmesh (`src/Mod/MeshPart/Gui/MeshFlatteningCommand.py:29,129`). Together 43 libraries, 91.9 MB on disk: VTK 14 libraries 64.4 MB, SMESH 15 libraries 9.3 MB, netgen 2 libraries 5.6 MB | no (only the Mesh ribbon commands) |
| **SurfaceGui** | `workbench.py:8-10` | no (no Surface command or type is used) |
| JointObject -> UtilsAssembly -> pivy (Assembly's Python) | `joints.py:53`, imported by `duplicate_joints.py:21` | no (only when a joint is made) |
| numpy | `live_shapes.py:29`, imported by `extrude_ui.py:38` | for the live previews |
| ProfileLib | `sketch_mode.py:4130` | yes (polygon tool) |
| FreeCAD's own: AddonManager (49 modules), Help, Start, Tux, Measure, FEM (4), `Arch_rc` (BIM), `Draft_rc` (Draft), `Assembly_rc` | each module's own `InitGui.py`, except `Arch_rc`: first imported by **Tux**'s `InitGui.py:43` (a check for the old BIM add-on), BIM's own `InitGui.py:31` imports it too (*verification*) | no |

In all, 967 Python modules (486 of them Fission's, out of 709 files; among them 10 of the 14
simulation files, 8 of 14 manufacture, 17 of 23 drawing) and 281 shared libraries.

On the **first modelling call**, `joints.py:134` asks `doc.findObjects("Assembly::AssemblyObject")`.
That loads the Assembly module, and with it AssemblyApp, Spreadsheet and OndselSolver (7.7 MB on
disk), although the design has no joints (`out/fission-modelled-trace.json`: `AssemblyApp <-
Assembly/__init__.py:3 <- joints.py:134 assembly <- joints_ui.py:3054 _run`). A check that does
not load anything exists: `FreeCAD.Base.TypeId.fromName("Assembly::AssemblyObject").isBad()`
returned `True` with AssemblyApp still unloaded before and after (`probe_cmd.py`, printed
`{'bad': True, 'before': False, 'after': False}`); a design that contains an assembly has
already loaded the module while opening.

## 4. Trimmed builds simulated on the PC version (measured RSS)

"Tier 1" = only Part, PartDesign, Sketcher, Material, Show and Fission enabled; every other
module disabled and its imports refused. "Tier 1+2" = tiers 1 and 2 of section 6.

| Configuration | At start | After new design + sketch + extrude + fillet | Modules / libraries at start |
|-|-|-|-|
| Stock FreeCAD 1.1.4, no Fission (opens in Part Design) | 647.5 MB (*verification: only one run's output exists, `out/stock-started.json`, VmRSS 632,288 kB; the "630" of the second run is unverified and matches this run's kB / 1,000*) | - | 460 / 232 |
| Fission as today (all modules) | **717.0 MB** (3 runs) | **803.1 MB** (3 runs) | 967 / 281 |
| Tier 1 only | **447.2 MB** (3 runs) | **551.5 MB** (3 runs) | 863 / 228 |
| Tier 1 + 2 | 585.4 MB | 681.8 MB | 885 / 276 |
| Tier 1 + 2, Draft present but not registered as a workbench | 498.4 MB | 602.9 MB | 884 / 276 |

*Verification notes on this table.* (a) The three tier-1 samples were run with Show also
disabled (`out/fission-t1-modelled.json` argv has `--disable-addon Show`) and without opening
the sketch for editing; the one run with Show and sketch editing (`t1e`) gave 447.4 MB at start
and 573.7 MB after modelling. (b) Both tier 1 + 2 runs still loaded SMESH, netgen, VTK and
flatmesh (18 of their libraries are mapped, `flatmesh` in `sys.modules`), which tier 2 as
defined in section 6 leaves out; their RSS is therefore too high, probably by about the 24 MB
the Mesh + MeshPart row below saves (a guess, not measured).

In the tier-1 run the four modelling calls all succeeded (`out/fission-t1-model-calls.json`:
`Extrude1 ... 12000 mm3`, `Fillet1 ... 11970.3 mm3`, the same volumes as the full build), and
opening the sketch for editing worked once Show was allowed (`out/fission-t1e-model-calls.json`).
The only imports refused were MeshGui and SurfaceGui (`workbench.py:10`), JointObject
(`joints.py:53`) and Assembly (`joints.py:134`); Fission handles all four (warnings at
`workbench.py:11-12`, `joints.py:56-59`).

Where the 270 MB go (one module group left out at a time; the full build starts at 717.0 MB):

| Left out | RSS at start | Saving |
|-|-|-|
| BIM (its `InitGui.py:31` loads `Arch_rc.py`, 38.0 MB of Python source; Tux's `InitGui.py:43` imports it first, and fails harmlessly once BIM's folder is gone) | 597.2-597.9 MB (2 runs) | **~120 MB** |
| Draft (`src/Mod/Draft/InitGui.py:232` loads `Draft_rc.py`, 26.0 MB of source) | 635.3 MB | **82 MB** |
| BIM and Draft together | 510.2 MB | 207 MB |
| Mesh + MeshPart (no SMESH/VTK/netgen: 43 fewer libraries, 91.9 MB on disk) | 692.9 MB | 24 MB |
| AddonManager | 711.5 MB | 5.5 MB |
| Tux + Help | 713.0 MB | 4 MB |
| FEM + CAM | 717.0 MB | 0 (only 4 small FEM Python modules load at start: `femtools.migrate_app`, `femguiutils.migrate_gui` and their packages) |
| Start | 716.2 MB | 0.8 MB |

RSS by kind (smaps, start): anonymous memory 270.0 MB in the full build against 80.0 MB in tier 1,
heap 162.1 against 115.6 MB; mapped `.so` files 267.9 against 235.0 MB, so the libraries
give 33 MB of the saving (*verification: was "almost the same"*; `out/*-started.json`,
`smaps`).

Draft is needed in tier 2 only for its importers. Imported on demand with its workbench not
registered, `import importSVG, importDXF` still loads `Draft_rc` but cost 14.9 MB at that moment
(565.5 -> 580.4 MB), against 79-87 MB when Draft's `InitGui.py` runs at every start (tier 1 + 2
with and without it, table above).

## 5. What each module links (build view)

Direct links in the AppImage (`needed_direct.txt`; core libraries left out of each row) and the
CMake rules (`src/Mod/*/CMakeLists.txt`, `cMake/FreeCAD_Helpers/`):

| Module | Links (beyond FreeCADBase/App/Gui, Coin, Qt) | Extra on disk beyond core |
|-|-|-|
| Part / PartGui | all OCCT libraries at the CMake level (`FindOCC.cmake:22`: `OCC_LIBRARIES = ${OpenCASCADE_LIBRARIES}` when OCCT's CMake config is found; `src/Mod/Part/App/CMakeLists.txt:22`); the built `Part.so` keeps 22 of the AppImage's 51 `libTK*` libraries as NEEDED (*verification*), Materials, freetype; PartGui + MatGui, QtConcurrent | 93.9 / 102.2 MB (closure) |
| Sketcher / SketcherGui | Part / Sketcher, PartGui | +3.9 / +10.1 MB own |
| _PartDesign / PartDesignGui | Part / Sketcher, SketcherGui, PartGui, MatGui | +2.5 / +5.4 MB own |
| Materials / MatGui | yaml-cpp, QtConcurrent | 1.9 / 1.6 MB own |
| Mesh / MeshGui | QtConcurrent / **GLU** (`OPENGL_glu_LIBRARY`; only `glu.h` is included, no `glu*` call was found in `src/Mod/Mesh/Gui`) | 4.7 / 3.0 MB own |
| MeshPart / MeshPartGui, flatmesh | Part, Mesh + **SMESH, StdMeshers, MEFISTO2, netgen, VTK 9.3, boost filesystem/serialization** | 179.9 MB closure |
| Import / ImportGui | Part + OCCT OCAF (TKXCAF, TKLCAF, TKBin, TKV3d...) | 1.3 / 0.6 MB own |
| AssemblyApp / AssemblyGui | _PartDesign, Spreadsheet, OndselSolver (5.2 MB) | 0.8 / 1.7 MB own |
| Spreadsheet / SpreadsheetGui | core only | 1.7 / 2.0 MB |
| Measure / MeasureGui | Part | 0.7 / 1.1 MB |
| TechDraw / TechDrawGui | Measure, Spreadsheet, _PartDesign, Import | 5.0 / 8.7 MB own |
| Fem / FemGui | SMESH, netgen, **35 VTK libraries directly, 45 in the closure** (*verification: was "~40"*), HDF5, GLEW, X11 | 225.7 / 240.1 MB closure |
| PathApp, area (CAM) | Import, Part, area-native | 1.8 + 1.0 MB own |

Build rules that matter for a trimmed Quest build:

1. **Tier 1 builds as it is**: `BUILD_PART` needs `BUILD_MATERIAL`, `BUILD_PART_DESIGN` needs
   `BUILD_SKETCHER` (`CheckInterModuleDependencies.cmake:33-34,40`).
2. **Assembly drags in Draft and TechDraw**: Assembly -> Spreadsheet (`:20`), Spreadsheet ->
   Draft (`:41`), Draft -> TechDraw (`:22`), TechDraw -> Import, Measure (`:43`). The
   Spreadsheet -> Draft rule has no code behind it (no Draft import anywhere in
   `src/Mod/Spreadsheet`). Tier 2 includes all of them anyway; only a build with joints but
   without drawings would need a patch.
3. **MeshPart always builds SMESH, and SMESH needs VTK**: `if(BUILD_FEM OR BUILD_MESH_PART)
   set(BUILD_SMESH ON)` (`InitializeFreeCADBuildOptions.cmake:206-215`), "if we use smesh we
   definitely also need vtk" (`SetupSalomeSMESH.cmake:13`). MeshPart's code already works
   without SMESH (`MeshPart/App/CMakeLists.txt:5-10,41-55`; `Mesher.cpp:248-249` throws "SMESH is
   not available on this platform" for the non-standard meshers). Fission uses the standard
   mesher (`LinearDeflection`) in 5 of its 6 `meshFromShape` calls; the one exception is
   `mesh.py:815` (`MaxLength`, the Mefisto mesher, `AppMeshPartPy.cpp:523-533`) for evenly
   filled caps of a mesh plane cut, which would need a fallback. `BUILD_FLAT_MESH=OFF` drops
   flatmesh. *(Verification: wave 2 has since patched this rule, for Android only, at
   `InitializeFreeCADBuildOptions.cmake:206-219`, core-patches.md #23; the line numbers above are
   from before that patch. The `REQUIRES_MODS` rules of rule 2 do not switch modules on: they
   make the configure fail with `SEND_ERROR` and switch the dependent module off,
   `CheckInterModuleDependencies.cmake:11-13`.)*
4. `libE57Format` is built unless an external one is used (`src/3rdParty/CMakeLists.txt:8-10`);
   only Points uses it.
5. **ICU is a hard dependency of FreeCAD's core**: `libFreeCADBase.so` links `libicuuc` and
   `libicui18n` (`src/Base/CMakeLists.txt:73-78`, and the NEEDED list); `libicudata` is 30.7 MB
   on disk. *(Verification: true of the code measured; since then core patch #23 builds the
   Android version without ICU, `CMakeLists.txt:81-84`, `src/Base/Tools.cpp:25,45`.)*
6. Part links OCCT's data-exchange libraries (TKDESTEP, TKDEIGES, TKDEGLTF, TKDESTL); through
   TKXCAF (needed by all four) they bring TKVCAF/TKV3d and TKService, and TKDEGLTF/TKRWMesh need
   TKService directly; the conda OCCT's TKService pulls FreeImage and its image codec libraries
   (*verification: the chain was "Part links every OCCT library"; recount: FreeImage + 17 image
   libraries + libgomp + liblzma = 20 files, 12.8 MB beyond FreeCADGui's own closure; the
   report's "15 libraries, 11.2 MB" could not be reproduced exactly*).

Fission's own CMake (`src/Mod/Fission180/CMakeLists.txt`) only copies Python and assets;
Fission180XR (`src/Mod/Fission180XR/CMakeLists.txt:13-58`) links the OpenXR loader, OpenGL,
Coin and Python (its Android binding is W4's). *(Verification: that file gained an Android
branch at 05:52, after this report; the desktop links are now at `:87-99`.)*

## 6. Proposed tiers and the size each adds

Sizes: files in the x86_64 AppImage, each counted once, in tier order, without `__pycache__`
and test folders (`tiers.json`). The whole AppImage holds 3,207.2 MB in 29,945 files (symlinks
not counted).

| Tier | What it holds | Adds |
|-|-|-|
| **Core** | FreeCAD Base/App/Gui + Coin + Qt + the libraries they link (221.2 MB), Python 3.11 standard library without tests/idle/tkinter (34.9), FreeCAD Ext + `share/Gui` (1.6), PySide6 with 11 Qt bindings (the 6 Fission uses, see 2.2, and 5 more kept to be safe) + shiboken6 (27.9; the whole PySide6 folder is 44.8 without `__pycache__`, *verification: was "43"*), Qt plugins (10.2), Fission's program without tests/docs (25.3; 17.7 MB of it is Python source) | **321.1 MB** |
| **1: model in VR** | Part + PartGui and OpenCASCADE (98.9), Sketcher (14.0), PartDesign (8.2), Materials (0.7), Show (0.1), pivy (17.0; only `_coin.so` + `coin.py` are needed: 14.4), numpy (72.1, of which OpenBLAS 41.4), Fission180XR (not in the AppImage) | **+211.0 MB** (core + 1 = 532 MB) |
| **2: everyday workspaces** | Mesh (8.2), MeshPart without SMESH/VTK (1.7, needs rule 3's patch), Import (2.9), Spreadsheet (3.8), Assembly + OndselSolver (8.7), Measure (1.8), TechDraw (17.6), Draft (29.0, of which `Draft_rc.py` 26.0), Surface (1.2, optional) | **+75.0 MB** (607 MB) |
| **3: left out at first** | SMESH + netgen + VTK (81.5), FEM + `ccx` + gmsh (103.1), CAM + opencamlib (13.8), PIL (2.2), matplotlib (17.9); video as MP4 (needs an `ffmpeg` program, `animation_video.py:11`; AVI needs nothing extra) | **+218.4 MB** (825 MB) |
| Never | BIM + ifcopenshell (154.6), ReverseEngineering + Points + Inspection with PCL (130.9), AddonManager, Start, Help, Tux, Web, Test, Robot, OpenSCAD, Idf, Plot (24.9), and the rest of the AppImage (other conda packages such as scipy, pandas, sympy, VTK's Python, GTK, PostgreSQL, Tcl; tests; `__pycache__`) | 310.5 + 2,096.5 MB (*verification: was 2,071.6; recomputed as the AppImage files no tier counts, 24,614 files; the old figure subtracted Fission's 25.3 MB, which is not in the AppImage*) |

What tier 1 gives on the Quest: create and edit sketches, every solid and sheet metal / plastic
feature, fillets, holes, patterns, move/align, surfaces made with Part, appearance and
materials, parameters, timeline, AI tools (*verification:* except the AI tools that mesh a body
through MeshPart, e.g. `ai/actions/verify_actions.py:795`, `ai/actions/analysis_actions.py:528`,
and the AI drawing tools, which need tier 2; plastic advice also meshes but falls back to the
unmeshed shape, `plastic_advice.py:358-367`),
VR. Tier 2 adds: the MESH workspace (except
"Remesh with gmsh", a FreeCAD command in the ribbon that needs the gmsh program), STL/3MF/OBJ
and STEP/IGES/DXF/DWG/SVG import and export (DWG also needs an external converter,
`exchange.py:406-415`), drawings, joints.

## 7. Android notes (sizes not measured on Android)

Parts of the 532 MB above are desktop-specific. Candidates, with their measured x86_64 size;
whether each can go is a **guess** until W2/W3 build them:

- OpenBLAS 41.4 MB under numpy: an Android numpy could use a smaller BLAS or none.
- libstdc++ 21.3 MB: Android uses `libc++_shared.so` (plan section 2).
- ICU data 30.7 MB: needed (section 5 rule 5), but ICU's data can be trimmed. *(Verification:
  superseded: core patch #23 now builds the Android version without ICU at all.)*
- FreeImage and image codecs 11.2 MB (only via OCCT's TKService/TKV3d): an OCCT built without
  FreeImage drops them.
- X11, xcb, GLX, glib, D-Bus and the xcb Qt plugins: replaced by Qt's Android platform plugin.
- OCCT data exchange libraries (STEP/IGES/glTF/STL, 14.9 MB) are linked by Part itself, so they
  stay even in tier 1.
- Python bytecode: Fission's `__pycache__` in the sandbox is 25.2 MB of Python 3.11 `.pyc` on top
  of 17.7 MB of source (the sandbox also holds 20.3 MB of Python 3.13 `.pyc`, not shipped);
  shipping one of the two, not both, is W3's choice.

## 8. Risks and what wave 2 should do

1. **Designs lose objects of a left-out module (measured)**. `src/Mod/Fem/femtest/data/calculix/box_static.FCStd`
   (9 objects) opened in FreeCADCmd with FEM refused: FreeCAD printed "Cannot create object
   'Analysis'" and 6 more, kept 2 objects, and `saveAs` succeeded without a warning; the saved
   file has 2 objects (`probe_partial.py`, `probe_count.py`). The skip is
   `src/App/Document.cpp:1498-1526`. *(Verification, rerun: same result, 9 -> 2 objects, saved
   without a warning; one of the 2 kept objects is the material, whose Python part could not
   load either: "blocked import of module 'femobjects.material_common'".)*
   *Corrected by verification:* Fission's own simulation **studies** and their loads are
   `App::FeaturePython` objects (`simulation.py:9-15`, `addObject("App::FeaturePython",
   "SimStudy")` at `:221`), and so are its manufacture **setups** and operations
   (`manufacture.py:10`, `:222`, `:580`); those survive a build without FEM or CAM. What a
   left-out FEM drops is a solved study's run (`SimRun`, a `Fem::FemAnalysis` holding the mesh,
   solver and results, `simulation.py:18-24`). The `Path::FeaturePython` objects
   (`manufacture_engine.py:227`) exist only in the CAM engine's own hidden document, never in a
   design (`manufacture_engine.py:4-10`, `:150`). FreeCAD's own example files hold TechDraw and
   Assembly objects (`data/examples/ArchDetail.FCStd`: 3 TechDraw objects;
   `AssemblyExample.FCStd`: 2 Assembly objects). Before a tier is left
   out, Fission needs a guard: on
   opening, compare the design's object types with the modules present and refuse to save
   over the file (offer a copy) when any were dropped.
2. **Fission loads what it does not use at start** (fixes in shared code, so they also help
   the PC; each must keep the tests green):
   - `workbench.py:8`: do not import SurfaceGui at all (nothing uses it) and import MeshGui
     only when the MESH workspace or a `Mesh_*` command is first used. Saves the SMESH/VTK
     load: 24 MB RSS and 43 libraries at start (section 4).
   - `duplicate_joints.py:21` -> `joints.py:53`: import FreeCAD's Assembly Python on first use.
   - `joints.py:134`: skip `findObjects` when
     `FreeCAD.Base.TypeId.fromName("Assembly::AssemblyObject").isBad()` (verified not to load
     the module). Saves loading Assembly + Spreadsheet + OndselSolver (7.7 MB on disk) on every
     design. (The other `findObjects` calls with a type name ask for core, Part, PartDesign or
     Sketcher types, which are loaded anyway.)
3. **FreeCAD loads what Fission does not use at start**: leave BIM out (~120 MB RSS) and ship
   Draft without registering its workbench (79-87 MB), making its folder importable only when
   `insert.py` / `exchange.py` / `drawing_export.py` need it. AddonManager, Start, Help and Tux
   go too (no Fission code imports them).
4. **Build patches for W3** (`FISSION180:` comments and `core-patches.md` entries): allow
   MeshPart without SMESH/VTK (rule 3) and turn `BUILD_FLAT_MESH` off; give `mesh.py:815` a
   fallback for its Mefisto call; use the cmake switches `BUILD_BIM, BUILD_CAM, BUILD_FEM,
   BUILD_ADDONMGR, BUILD_START, BUILD_HELP, BUILD_TUX, BUILD_WEB, BUILD_TEST, BUILD_ROBOT,
   BUILD_OPENSCAD, BUILD_IDF, BUILD_PLOT, BUILD_POINTS, BUILD_INSPECTION,
   BUILD_REVERSEENGINEERING = OFF` (`InitializeFreeCADBuildOptions.cmake:102-162`).
5. Python packages for W2: Fission's Python uses the PySide6 bindings QtCore, QtGui, QtWidgets,
   QtSvg, QtOpenGL and QtOpenGLWidgets (QtMultimedia optional). FreeCADGui's C++ also links the
   Qt libraries Network, PrintSupport, UiTools, Xml, Svg, SvgWidgets and OpenGL
   (`needed_direct.txt`), so those Qt libraries are needed even where their Python bindings are
   not; whether FreeCAD's own Python in tiers 1-2 needs more bindings was not checked. pivy
   needs only `pivy.coin`. No other package for tiers 1-2.
6. Small leftovers: the ribbon offers FreeCAD's `Mesh_RemeshGmsh`, which runs the gmsh program
   (`src/Mod/Mesh/Gui/RemeshGmsh.cpp:72`, a `QProcess`; tier 3); MeshGui
   links GLU, which has no Android library (W1/W3 check); `vr_scene.py:109-133` finds a symbol
   in `libFreeCADGui.so` by name, which changes if the Android build links FreeCAD into one
   library (W4 check).

## 9. Evidence files

All under `.fission180-cache/quest-native/freecad-modules/`:

- `scan_imports.py`, `scan_strings.py`, `imports_program.json`, `imports_tests.json`,
  `strings_program.json`, `module_users.txt`: the static scans.
- `probe_gui.py`, `run_probe.sh`, `trace/probe_trace.py`, `trace/Init.py`, `analyse_probe.py`:
  the runtime probe. Outputs `out/<config>-started.json`, `-modelled.json`, `-trace.json`,
  `-model-calls.json`; repeated samples in `samples/`.
- `probe_cmd.py` (`out/cmd-started.json`): headless start and the `TypeId.fromName` check.
- `probe_partial.py`, `probe_count.py`, `scratch_partial.FCStd`: the lost-objects test.
- `elf_closure.py`, `elf.json`, `needed_direct.txt`: what links what.
- `tier_sizes.py`, `tiers.json`: the tier sizes.

Re-run a configuration: `PROBE_ARGS="--disable-addon BIM ..." PROBE_BLOCK="MeshGui,..."
./run_probe.sh fission-<name> 1` from that folder (about 10 s each).

## Verification (2026-12-14)

Adversarial check of this report by a second agent, same sandbox (4 shared x86_64 cores, Mesa
llvmpipe). Scratch scripts and outputs: `.fission180-cache/quest-native/freecad-modules/verify/`
(`scan.py`, `my_imports.json`, `counts.py`, `tier_sizes_rest.py`, `counted.pkl`,
`partial_saved*.FCStd`). Corrections are marked *verification* in place above.

**In plain words:** the report holds up. Its import counts, memory numbers, library links and
tier sizes were all reproduced. Three things were wrong enough to matter: the "never needed"
size was about 25 MB too small; the "real danger" overstated what Fission itself would lose
(its simulation studies and manufacture setups survive; only a solved study's FEM results would
be lost); and the tier 1 + 2 memory numbers still included the SMESH/VTK libraries that tier 2
leaves out. Two of its build findings (MeshPart pulling in SMESH, ICU) have already been patched
for Android by wave 2 since it was written.

### What was checked

| Claim | How | Result |
|-|-|-|
| Import counts (2.1, 2.2) | Own AST scanner over today's tree (713 files, 7,412 records: 4 files / 23 records added after the report's scan at 04:43) and the report's `imports_program.json` | every per-module count matches the report's JSON (FreeCAD 537 (400), Part 481 (156), Sketcher 57 (38), pivy 140 (82), 139 in functions, numpy 38 (18), ...); file unions of grouped rows match (Import 3, Assembly 2, TechDraw 4, Draft 3) |
| Type / command string counts (2.1) | Re-aggregated `strings_program.json` | all match (App 1,292, Part 622 (142), PartDesign 510 (146), Sketcher 136 (87), 49 Sketcher and 25 PartDesign commands, Mesh 24 (12), 9 Mesh commands, Assembly 5, TechDraw 19 + 1, Fem 4, Path 2, Image 3); Part's 211 files reproduced |
| "Only Part, Sketcher, pivy unguarded at module level" | Own scan, module scope and not in `try` | true apart from core FreeCAD/FreeCADGui/PySide; numpy's 4 module-level imports are in `try` |
| Never uses scipy, pandas, matplotlib, requests, yaml, lxml | grep of `import` lines | none found |
| Source citations | Opened each: `Type.cpp:108-128`, `DocumentPyImp.cpp:343,820`, `AppAssembly.cpp:49`, `AppMeshGui.cpp:148`, `MeshFlatteningCommand.py:29,129`, `CheckInterModuleDependencies.cmake:20,22,33-34,40,41,43`, `FindOCC.cmake:22`, `SetupSalomeSMESH.cmake:13`, `MeshPart/App/CMakeLists.txt:5-10,41-55`, `Mesher.cpp:248-249`, `AppMeshPartPy.cpp:523-533`, `3rdParty/CMakeLists.txt:8-10`, `Base/CMakeLists.txt:73-78`, `Document.cpp:1498-1526`, `RemeshGmsh.cpp:72`, `Draft/InitGui.py:232`, `workbench.py:8-12`, `joints.py:53-59,134`, `text.py:1248`, `sketch_mode.py:4130`, `live_shapes.py:29`, `mesh.py:815` (+ the 5 other `meshFromShape` calls, all `LinearDeflection`), `exchange.py:406-415`, `animation_video.py:11`, `secrets_store.py:370,385`, `vr_scene.py:109-133`, the 6 `ctypes` files | correct except 4 line or path errors, fixed above |
| Start-up loads (3.1, 3.2) | Re-read `out/cmd-started.json` (VmRSS 38,312 kB = 39.2 MB, the 5 Fission modules, `femtools.migrate_app`) and `out/fission-started-trace.json` | correct, except that `Arch_rc` is first imported by Tux, not BIM; loaded Fission files per group reproduced (simulation 10/14, manufacture 8/14, drawing 17/23) |
| SMESH/VTK at start | Library sets of `fission-started` minus `fission-nomesh-started` | 43 libraries, 91.9 MB; VTK 14 / 64.4 MB; netgen 2 / 5.6 MB (exact) |
| RSS tables (4) | Recomputed VmRSS (kB x 1024) from all 32 `out/` and `samples/` files; smaps by kind | all values match except the stock run (only one run exists) and the spread (0.6 MB); anon 270.0/80.0, heap 162.1/115.6 match; llvmpipe's share at start is libLLVM 62.2 + libgallium 10.8 = 73 MB RSS ("~70 MB" holds) |
| Modelling in tier 1 | `out/fission-t1*-model-calls.json` | 12000 mm3 and 11970.3 mm3 in every configuration; Draft importers 565.5 -> 580.4 MB |
| `TypeId.fromName` does not load Assembly | `out/cmd-started.json` `typeid` | `{'bad': True, 'loaded_before': False, 'loaded_after': False}` |
| Lost objects (8.1) | **Re-ran** `probe_partial.py` and `probe_count.py` in the AppImage's FreeCADCmd | 7 "Cannot create object" lines, 9 -> 2 objects, `saveAs` succeeded, saved file has 2 objects (types App, Part) |
| Links and sizes (5) | `needed_direct.txt`, `elf.json` closures recomputed, `stat` of every module `.so`, `readelf -d` on the OCCT libraries | closures 93.9/102.2, 179.9, 225.7/240.1 MB and every module size match; Part's OCCT and Fem's VTK wording corrected |
| Tier sizes (6) | **Re-ran** `tier_sizes.py` | identical totals (321.1 / 211.0 / 75.0 / 218.4 / 310.5 MB); AppImage 3,207.2 MB in 29,945 files at report time (81 `.pyc` files, 1.8 MB, were written since); the uncounted rest is 2,096.5 MB, not 2,071.6 |
| Tier 1 misses nothing it loads | Every file mapped or imported in the `t1`, `t1e`, `t2`, `t2nodraftinit` and full runs, compared with the files the tiers count | the only AppImage files loaded but counted in no tier are the software-GL stack (libLLVM 188 MB, libdrm, xcb-dri3, ...: not on the Quest), FreeCAD's tiny `site-packages/freecad` package (16 kB) and `_distutils_hack` |
| Python bindings in tiers 1-2 (8.5 left it open) | `sys.modules` of the tier runs | after start and modelling only `PySide6.QtCore`, `QtGui`, `QtWidgets` (+ `support`) are loaded; the full build adds `QtNetwork`, `QtSvg`. Start and modelling only: other tools were not exercised |
| Sizes in 2.2/6/7 | `stat`: pivy `_coin.so` + `coin.py` 14.37 MB, OpenBLAS 41.42 MB, `libstdc++` 21.30 MB, `libicudata` 30.74 MB, `Arch_rc.py` 38.02 MB, `Draft_rc.py` 26.01 MB, OCCT `TKDE*` 14.9 MB, Fission source 17.8 MB | match |

### What was corrected, and why

1. "About 2,380 MB is never needed" -> about 2,410 MB; "2,071.6 MB" -> 2,096.5 MB: Fission's
   25.3 MB (from `src/Mod/Fission180`) was subtracted from the AppImage total although it is not
   in the AppImage (recomputed from the files directly).
2. The "real danger" (plain words and 8.1): Fission's studies and setups are
   `App::FeaturePython`; only a solved study's `Fem::FemAnalysis` run is dropped; the
   `Path::FeaturePython` objects never live in a design (`manufacture_engine.py:4-10`).
3. Tier 1 + 2 RSS still included SMESH/netgen/VTK/flatmesh (18 libraries mapped), and the tier-1
   samples were run with Show disabled: notes added under the table.
4. `Arch_rc` is first imported by Tux's `InitGui.py:43`, then by BIM's `InitGui.py:31`; the BIM
   saving stays because Tux's import fails harmlessly without BIM's folder (trace of
   `fission-nobim-started`: no `Arch_rc`).
5. Line/path fixes: `vr_view.py:98` -> `:102`; `ViewProviderSketch.cpp:3515` -> `:3510`;
   `src/Mod/MeshPart/MeshFlatteningCommand.py` -> `src/Mod/MeshPart/Gui/...`.
6. Numbers: `compat.py` users 226 -> 230; stock run "630-648 MB (2 runs), 459 modules" -> one
   run, 647.5 MB, 460 modules; spread 0.5 -> 0.6 MB; "libraries almost the same" -> 267.9 vs
   235.0 MB; Fem "~40 VTK" -> 35 direct / 45 closure; PySide6 folder 43 -> 44.8 MB; FEM+CAM "nothing
   loads" -> 4 small FEM Python modules; "68 stdlib modules" is 68 names / 62 packages.
7. Part "links every OCCT library": true in CMake, but the built `Part.so` needs 22 of 51 TK
   libraries; TKService/FreeImage come through TKXCAF (data exchange).
8. Tier 1's "AI tools": the AI tools that mesh or make drawings need tier 2.
9. Superseded since the report (not errors when written): MeshPart -> SMESH and ICU are patched
   for Android (core patch #23, 05:34-05:40); `Fission180XR/CMakeLists.txt` and Fission's
   `Init.py` (now also loads `quest_mode`) changed after the measurements.

### Unverified

- The second stock run (630 MB): no output kept.
- "FreeImage and 15 image codec libraries (11.2 MB)": the split could not be reproduced (20 files,
  12.8 MB beyond FreeCADGui's closure by this recount).
- `InitializeFreeCADBuildOptions.cmake:206-215` and `Fission180XR/CMakeLists.txt:13-58` as they
  read before the later edits (no access to the old versions without git).
- The ~24 MB by which the tier 1 + 2 RSS is too high (a guess from the Mesh + MeshPart row).
- Everything about Android sizes and RSS (the report marks these as guesses too).

### What the brief asked for that the report does not cover

- The `src/` libraries outside `src/Mod` (`src/Main`, `src/Ext`, `zipios++`, `3rdParty`'s lazy_loader, GSL, OndselSolver, salomesmesh) are not listed one by one with what each links.
- The `Init.py` / `InitGui.py` of the tier 1-2 FreeCAD modules (Part, Sketcher, PartDesign, Material, Mesh, Import, TechDraw ...) are not described one by one, only the heavy ones.
- Libraries opened at run time with `dlopen` (Qt plugins, OpenSSL through Qt, Coin's GL lookups) are outside the `readelf` closure; checked only on Linux (above), not for Android.
- No RSS for the real tier 2 (MeshPart without SMESH/VTK, flatmesh off).
- Features that start other programs (CAM's child `freecadcmd`, `manufacture_engine.py:12-15`; `ccx`/gmsh for simulation; `ffmpeg`) are not assessed for what an APK can launch.

## Correction (2026-12-14, from the FreeCAD Android build)

MeshPart's C++ did **not** compile without SMESH as it was: `Mesher::createFrom(SMESH_Mesh*)` reads SMESH's mesh. It now has an Android-only guard (`src/Mod/MeshPart/App/Mesher.cpp`, core-patches.md #23); with it MeshPart builds without SMESH and keeps the standard mesher, as this report said.
