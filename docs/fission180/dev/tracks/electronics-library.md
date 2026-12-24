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
- **License and source** are fields of the symbol, the footprint and the part (`origin`). The import asks for both. What is
  missing is shown as "not stated"; nothing is filled in by itself. In KiCad files they are the fields `License` and `Source`.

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

## Libraries on this computer, and My Library

`my-library.md` is the contract for My Library; this is its electronic half.

| File | What |
|---|---|
| `ecad/shelf.py` | without FreeCAD: `Place` (a folder or a file, its index with a cache, read only in the parts that are asked for), `Shelves` (several of them: search, find, fetch), `Loan` (one part with everything it needs), `installed_kicads` |
| `ecad/zipped.py` | a zip read safely (sizes limited, no path outside, nothing executed) and joined into one part |
| `electronics_my_library.py` | which libraries are searched (setting `Libraries`), reading beside the window, writing into My Library, `PROVIDER` for the common window |
| `electronics_my_library_ui.py` | pictures, insert, `Copy to My Library`, the window `Libraries on This Computer` |

- **A placed part is a copy** that remembers where it came from and how it looked (`Part.came = {id, mark}`). `lib_ops.renew` brings the
  library's newer one, unless the part was edited in the design (its mark is another one): that is said, and it stays.
- **STEP files are never read inside an undo step** (FreeCAD's reader opens a document). `electronics_my_library.fetch`, `prepare` and `renewals` read
  before; the follower `keep_lent` puts them into the design inside the step.
- **Only My Library is written to**: into a new folder beside, read again and compared, then renamed into place. What was there goes to
  `.fission180-trash/Electronics`. A different part of the same name is refused until `replace` is said.
- `FISSION180_MY_LIBRARY` and `FISSION180_KICAD` give tests their own folders; `run_tests.sh` leaves this computer's KiCad out.
- Measured with KiCad 9's libraries (22,583 symbols): first index 2.5 to 3.5 s, from the cache 0.3 s, a search at most 0.05 s.

Tests: `unit/test_ecad_shelf.py`, `unit/test_ecad_zipped.py`, `headless/elec_shelf_check.py` (without a screen),
`headless/elec_my_library_check.py` (real FreeCAD), GUI scenario `elec_shelf`.

## Which gaps stop a part from being placed

Serious: a symbol without pins and lines, a pin with no pad while there is a footprint, a pin that names a pad that is not there, a
symbol or footprint that is not there. Only told: no footprint (it can stand in the schematic), no 3D model, pads without a pin.

## Not there yet

- **Symbols of several units** (a quad op amp) can be taken in from a library, looked at and changed pin by pin; they cannot be made here, and
  the box does not draw itself for them. `Add Part` in the ribbon is grey with that reason.
- A part is taken out of an EAGLE file in My Library only together with the whole file.
- KiCad's own 3D models are found when they are installed as STEP; the ones that are only there as WRL are left out, and it is said.
- One 3D model for each footprint can be changed; further ones from a KiCad file are kept and shown.
- Pads of a free shape and trapezoids from a file are kept, shown and moved; their sizes cannot be typed.
