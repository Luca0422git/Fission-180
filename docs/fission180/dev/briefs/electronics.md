# Electronics workspace: spec and working rules (2026-12-23)

Luca, 2026-12-23: electronics is in scope. "Fusion's Electronics workspace: linked Schematic, 2D PCB, 3D PCB and Library.
Native Fission code only." For the release after 0.1.0-beta.6.0. Branch **`next/electronics`** (from `track/all`). Not touched:
`develop`, `Release`, `track/*`, no full build. Rules: `tracks.md` (its rules count here too). **Nothing new is started after
Thursday 2026-12-24, 12:00 Pacific (20:00 UTC); everything stops at 17:00 Pacific (2026-12-25, 01:00 UTC).**

## What a person does and gets

WORKSPACES > Electronics. New Electronics Design makes an electronics design in the open design. Its **Schematic** and **2D
PCB** are tabs of their own beside the design's 3D view (like a drawing's sheets); the 3D view shows the board as a
component, the **3D PCB**. Place parts and wires in the schematic; the board gets the parts and their airwires at once; outline
from a sketch or drawn; place, route, pour copper; ERC and DRC; the 3D board follows; Gerber, drill, BOM and place files.

**The thin path (first of all):** an LED, a resistor and a 2-pin connector: schematic -> routed 2-layer board -> 3D board in an
assembly -> Gerber and drill files, through the window and through the AI tools. Then Luca's list in order: (1) KiCad files, (2)
schematic, (3) PCB, (4) library, (5) 3D link and enclosure, (6) fabrication files, (7) push and shove, autorouter, SPICE, EAGLE.

## Hard rules of this track

- **No GPL code.** Do not open, copy or translate source of KiCad, LibrePCB, Freerouting, gerbv, ngspice front ends or their
  kin, not from memory either. Formats: published descriptions and files. KiCad runs only as a separate program, in checks
  (`tools/fission180/ecad/`), never needed by the program. KiCad's libraries (CC-BY-SA) are not bundled; a person's own copy can be opened.
- **Core in plain Python**: `fission180/ecad/` imports only the standard library (Python 3.11). Tests: `Fission180Tests/unit/test_ecad_*.py`,
  without FreeCAD, all together under a minute (mark a slow one with an environment variable, or make it smaller). numpy,
  scipy and shapely may be used in tests and tools as the judge of our results, not in the core.
- **Never drop silently.** What a reader does not understand goes to `extra` and is written again; what a feature cannot do with
  it (a rule we do not check, a shape we do not draw) is said in words to the person.
- Every bundled part (symbol, footprint, 3D shape) is made by our own code from standards' or datasheets' numbers and says so
  in its license field; anything taken from elsewhere needs its license checked and listed in `docs/fission180/third-party.md`.
- Every feature: window, AI tool, undo, save / reopen, docs, tests. No feature is faked: grey with the reason, or absent.

## The model: `ecad/model.py` (read it first, all of it), `units.py`, `place.py`, `store.py`

Whole nanometres, y down on sheets and boards, library symbols y up, nets by name, KiCad's layer names, `extra` for the unknown.
A new field may be added by whoever needs it (with a default); renaming or a new meaning only after telling the coordinator.
In the document: `fission180/electronics.py`: `create`, `designs`, `read`, `edit` (one undo step), `watch`.

## Who builds what (file ownership; another's file is changed only for a small fix, in a commit of its own)

| Part | Files | What others call |
|---|---|---|
| KiCad schematic side | `ecad/kicad/sym.py`, `sch.py`, `project.py` | `sym.read(text) -> Library`, `sym.write(library) -> text`; `sch.read(texts, root) -> Schematic` (texts: {file name: text}), `sch.write(schematic) -> {file name: text}`; `project.open_project(path) -> (Design, Report)`, `project.save_project(design, folder, name) -> Report`. `Report.notes`: sentences for the person |
| KiCad board side | `ecad/kicad/mod.py`, `pcb.py`, `pro.py` | `mod.read(text) -> Footprint`, `mod.write(footprint)`; `pcb.read(text) -> Board`, `pcb.write(board, rules=None)`; `pro.read(text) -> Rules`, `pro.write(rules)` |
| Shapes and pours | `ecad/geom.py`, `poly.py`, `index.py`, `items.py`, `pour.py` | see below |
| Connections and DRC | `ecad/connect.py`, `drc.py` | `connect.Connections(board)`: `.clusters(net)`, `.airwires()`, `.open_count`; `drc.check(design, only=None) -> [Finding]` |
| Netlist, ERC, schematic operations | `ecad/netlist.py`, `erc.py`, `sch_ops.py`, `annotate.py`, `sync.py` | `netlist.build(schematic) -> Netlist`; `erc.check(design) -> [Finding]`; `sync.board_from_schematic(design) -> Changes` |
| Board operations, routing | `ecad/board_ops.py`, `route.py` | functions over a `Design`: place, move, turn, flip, track, via, outline, zone...; `route.Router` (interactive) |
| Fabrication | `ecad/stroke_font.py`, `gerber.py`, `drill.py`, `bom.py`, `positions.py`, `fab.py` | `fab.write_all(design, folder, options) -> Report`; `stroke_font.strokes(text, style) -> [[(x, y)...]]` |
| Library | `ecad/parts/*.py` (`packages.py`, `symbols.py`, `parts.py`, `packages3d.py`) | `parts.library() -> Library` (Fission 180's own), `parts.find(text)`, `packages3d.solids(recipe) -> [plain shape records]` |
| Document, workspace, 3D | `electronics.py`, `electronics_ui.py`, `electronics_board3d.py`, the ribbon, icons | `electronics_ui.enter_workspace()`, `.active_design()`; `electronics_board3d.update(obj)` |
| 2D canvas, schematic editor | `electronics_canvas.py`, `electronics_sch_ui.py` | `electronics_canvas.Canvas` (pan, zoom, grid, snap, pick, rubber band, tools), `Tool` |
| Board editor | `electronics_pcb_ui.py` + panels | |
| AI tools, user docs | `ai/catalog/electronics_tools.py`, `ai/actions/electronics_actions.py`, `docs/fission180/electronics.md`, `docs/ai/...` | |
| Checks against KiCad | `tools/fission180/ecad/*`, `ecad/gerber_read.py` | |

**Finding** (`ecad/finding.py`, for ERC and DRC): rule names are KiCad's where the rule is the same (`clearance`, `unconnected_items`,
`pin_not_connected`): then the comparison with `kicad-cli` is a comparison of lists.

**Shapes** (`ecad/geom.py`): everything on copper is a `Shape(points, radius=0, filled=False, holes=())`: the points' chain (or closed area when `filled`)
grown by `radius`. A round pad: one point and a radius; a track or oval: two points; a rectangle: four points, filled; a rounded
rectangle: the inner rectangle with a radius; an arc track: a fine chain (error at most `rules.max_error`). `distance(a, b)` is the exact
gap between the edges (negative or 0: they touch), with `nearest(a, b)` the place. `items.copper(board, layer) -> [Item(uid, net, kind, shape, owner)]` gives
what is on a layer, `items.holes(board)`, `items.outline(board) -> (polygons, problems)`; `index.Grid` finds neighbours. `poly.union / difference / intersection /
offset` work on polygons with holes in whole numbers, exact and never failing on touching, collinear or doubled edges.

## The window

Tabs: `Schematic` and `2D PCB` are MDI windows of the design's document holding a `Canvas` (a QWidget that paints with QPainter: no
TechDraw, no Coin), named "<name> Schematic", "<name> PCB". The ribbon shows one tab for what is in front: `elec_schematic`, `elec_pcb`, `elec_library`, and
`elec_pcb3d` for the 3D view while in the workspace. Fusion's look and keys as in `docs/fission180/parity/electronics.md` (being written: it wins
over a guess). Dark and Light and Neon looks through `theme.py`. Colours of nets and layers: the canvas's own palette. Tools are state machines fed with
points in nanometres (`press(x, y)`, `move`, `key`, `cancel`), so that tests drive them without a mouse or a clock. Coordinates shown to a
person: y up, in the design's unit (mm or inch), plus mil where Fusion has it.

## Proof

Numbers from outside: `kicad-cli` (netlist, ERC, DRC, Gerber, drill, position files) on our own and on real open-source boards, shapely for areas,
hand-worked cases. Every difference goes in `docs/fission180/dev/tracks/electronics-vs-kicad.md`: ours right, KiCad's right (then it is fixed), or a
different rule on purpose, with the reason.

## Working side by side

One worktree and branch for each helper, made from `next/electronics`. Small commits. `tools/fission180/ecad/deliver.sh` joins, tests and
moves `next/electronics` on (also on GitHub); `--take` only brings in what others delivered. Deliver the first thin version early
(others build on it), then at least every 45 minutes. A conflict: keep both sides' work. Commit texts: plain English, "[skip ci]"
in them. 4 cores and 15 GB for all: tests with `nice`, one FreeCAD at a time per helper, runs of about a minute, delete your output.
Python for unit tests: `python3 -m pytest -p no:cacheprovider`; FreeCAD's own Python 3.11 (`.fission180-cache/freecad/squashfs-root/usr/bin/python`)
must run the code too. The cache folder is the main checkout's, `/home/user/Fission-180/.fission180-cache`: pass `--freecad
/home/user/Fission-180/.fission180-cache/freecad` to `run_tests.sh`, and never write into it.
KiCad for checks: `FISSION180_KICAD_DIR=/tmp/claude-0/s/745143929420/scratchpad/kicad-clean` with `tools/fission180/ecad/kicad_run.py` (9 and 10).
Not yours: `MEMORY.md`, `CHANGELOG.md`, `VERSION`, `CLAUDE.md`, `fixtures/look_baseline/`.
