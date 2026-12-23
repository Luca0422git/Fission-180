# Electronics: the Library editor

The LIBRARY tab of an electronics design: look at every part, make parts of your own, change copies of Fission 180's, bring in and give out
KiCad libraries. Spec: `../../parity/electronics.md` section 5. The parts Fission 180 brings: `electronics-parts.md`.

## How it thinks

- **There is no Save.** Every step is one undo step of the design and stands in the design's library at once; it is saved with the
  design. A part can be placed the moment nothing serious is missing. Until then `Place` says what is missing and refuses.
- **Fission 180's own parts never change.** `Edit a Copy` makes one of yours. A symbol or footprint that a part of yours only borrows from
  Fission 180 (or shares with another part) becomes a copy at the first change, and the editor says so.
- **What is placed is a copy.** A change in the library reaches the schematic and the board only through `Update Placed` (this part) or
  `Update Design from All Libraries` (all, Fission 180's newer versions too). Place, turn, name and a value typed by hand stay. Traces and
  wires do not move: the answer names every pin that has left its wire, and sends you to the DRC when the board changed.
- **3D models are kept in the design.** A STEP file or a body is copied into the design (`ElecModel_<key>` on the electronics object); the
  file is not needed later. The model's path is `design:<key>`, a generated one's `fission:<family>?<sizes>`.
- **License and source** are fields of the symbol, the footprint and the part (`origin`). The import asks for both. What nobody
  said is shown as "nobody said"; nothing is filled in by itself. In KiCad files they are the fields `License` and `Source`.

## Where it is

| File (`src/Mod/Fission180/fission180/`) | What |
|---|---|
| `ecad/lib_ops.py` | every step, without FreeCAD: `(design, name, ...) -> Did`, refusals are `NotPossible` sentences |
| `ecad/script_part.py` | the same steps as a list of operations (the AI tool `electronics_part`) |
| `electronics_library.py` | 3D models kept in the design, STEP and bodies, KiCad and EAGLE files in, KiCad files out |
| `electronics_library_ui.py` | the page and the ribbon's commands (`Fission180_ElecLib...`) |
| `electronics_library_panels.py` | the panels Library, Part, Pins / Pads / 3D Model, Connect, and the small windows |
| `electronics_library_draw.py` | the pictures: symbol, footprint, the 3D model from above, front and right |
| `electronics_library_tools.py` | move, put pins and pads, click pads together |
| `ai/actions/electronics_part_actions.py` | the AI tools `electronics_part`, `electronics_library_files` |

Tests: `unit/test_ecad_lib.py` (steps), `unit/test_ecad_licenses.py` (where everything bundled is from), `headless/elec_lib_check.py` (the page
without a screen), `headless/elec_library_check.py` (real FreeCAD: undo, redo, save, reopen, 3D board, files), GUI scenario `elec_library`.

## Which gaps stop a part from being placed

Serious: a symbol without pins and lines, a pin with no pad while there is a footprint, a pin that names a pad that is not there, a
symbol or footprint that is not there. Only told: no footprint (it can stand in the schematic), no 3D model, pads without a pin.

## Not there yet

- **Symbols of several units** (a quad op amp) can be taken in from a library, looked at and changed pin by pin; they cannot be made here, and
  the box does not draw itself for them. `Add Part` in the ribbon is grey with that reason.
- **Library Manager** (which libraries are searched) and libraries shared between designs: a library travels as KiCad files for now.
- One 3D model for each footprint can be changed; further ones from a KiCad file are kept and shown.
- STEP files are written without colours.
- Pads of a free shape and trapezoids from a file are kept, shown and moved; their sizes cannot be typed.
