# Partdown importer: how it is built, what it cannot do

Partdown is the text format of the "3D Builds" that Claude makes in the Claude app (`.part`, `.asm`, often with `.txt` behind it).
Fission 180 brings such files in as real designs: a component for each part, sketches, a timeline that can be edited, parameters, joints,
materials and colours; later, changed files are brought into the design that was made of them, and what the person changed stays. Since
0.1.0-beta.7. The plan's format, the contract between reading and building, is `partdown-plan.md` beside this file.

## Rules that hold for whoever goes on

- **This repository is public; the kit is not.** The kit is a zip that Luca has: the language's manual (somebody else's file without a
  known licence), two of Luca's designs with the numbers and STEP files to compare with, and the order. Ask Luca for it when it is not on the
  computer and unpack it outside the repository. Nothing of it goes in: no sentence or example of the manual, no name, number,
  outline or comment of the designs, not in code, tests, docs, commit messages or branch names. Tests use small designs that we make up. Before
  a push compare what the branch adds with the kit (runs of words, names, numbers; scripts outside the repository, `python3 -I`).
- A file is **data**: parsed, never run, and nothing is read outside its folder or zip.
- **Never guess, never skip in silence.** What cannot be converted is a finding with file, line and reason. The part stops there and is marked
  unfinished; the other parts come in. When a STEP file lies in the same folder or zip, the part has its finished shape from there
  (`finished.py`), named "(no timeline)", with what could be built of it hidden beside it.

## The ways in

All go through `partdown/intake.py`: one undo step, with progress and Cancel.

| Way | Where | Proof |
|---|---|---|
| AI tool `import_partdown`: texts in one or more calls, or a path; `dry_run`; `insert`; `update` with `choices`; compared with `expected` and a STEP | `ai/catalog/partdown_tools.py`, `ai/actions/partdown_actions.py` | `headless/partdown_calls.py` |
| File > Open, Insert STEP, Data Panel (upload, drop, double-click), a drop on the window: folder, `.zip`, one file, known by its first line | `partdown_ui.py`, `exchange_ui.py`, `insert_ui.py`, `file_drop.py`, `data_panel_*.py` | `gui/scenarios/partdown_open.py`, `partdown_reopen.py` |
| Update: right-click the design or an imported component > **Update from Partdown...** | `partdown_ui.py`, `browser_ui.py` | `gui/scenarios/partdown_update.py` |
| Cancelled or failed at any step: the design as before; Undo, Redo; twice into one design | `partdown/intake.py`, `design.py` | `headless/partdown_ways_check.py`, `partdown_again_check.py` |

## The files (`fission180/partdown/`)

| Files | What they do |
|---|---|
| `files`, `text`, `grammar`, `vocabulary`, `values`, `evaluate`, `sketching`, `spreading`, `shapes`, `placing`, `plan` | Reading, no FreeCAD needed: the texts, the language, formulas, the area that a sketch means, the plan |
| `design` | `bring_in()`: parameters first, then each part in its component, shapes that only cut others in a hidden group, linked and mirrored copies, joints with their limits, looks and materials |
| `build`, `making` and `build_*` | The steps of one part: `build` the common ones, `_along` tubes, sweeps, lofts, `_copies` repeats, `_faces` moved faces, `_flange` bent walls, `_holes` (threads too), `_lip`, `_places` what stands on slopes and frames, `_rounds` fillets and chamfers, `_shaping` draft, split, rib, thicken, `_wrap` shapes bent round a cylinder |
| `jointing`, `sets` | Joints of every kind, their limits and places; closed rings of joints; joints that follow another |
| `sketches`, `sized`, `numbers_of`, `crossings`, `faces` | A sketch as it was drawn, fully defined; which of its curves are outline; which areas, faces and edges a step takes |
| `strokes`, `gears`, `letters`, `outlines` | Outlines that are worked out: a line with a width, gear teeth, text; `outlines` puts them into the sketch |
| `follow` | After FreeCAD computed a sketch: curves that no dimension can hold are worked out again, and steps take the areas that the text means now |
| `larger` | A part cut out of another with a gap: made again from the same steps with other numbers where Offset Face cannot do it |
| `merge`, `now`, `update`, `store` | The update: what the file said, what it says now, what the design holds; what is kept in the design for the next one |
| `finished` | A part that cannot be built: its shape from the STEP file that came along, found by its name or its measures |
| `drawings`, `drawn`, `svg_shapes`, `svg_colors`, `dxf_shapes` | An SVG or DXF in a sketch: what is filled in it, or what its closed lines enclose, with the exact curves of the file; read as data, never a file outside the design |
| `rims` | `outline()`: the edge of the face that a sketch lies on; asked for again each time FreeCAD computed the sketch |
| `design_files`, `build_import`, `step_parts` | STEP files that the lines of a design use: a solid as the first step of a part or as a tool that joins or cuts; a whole file part by part in an assembly (names, colours, copies, some left out or replaced) |
| `check`, `telling`, `looks` | Comparing with an `expected` and a STEP file; what people and AI apps are told; materials and colours |

Outside this folder the import needed: `blend_seam.py` (rounds that begin on their own seam), `presspull_within.py` (Offset Face inside a
sketch), `sketch_fit_points.py`, `extrude_prism.py`, `refine_guard.py`, `ai/headless_look.py` (used sketches and base solids hidden without a
window), `opened_look.py` (what the file says is hidden stays hidden),
`params_recompute.py` called from `parameters.py` (without a window a changed parameter computed every step that uses any).

## What it cannot do yet

Each of these is a finding with file, line and reason; the part has its finished shape when a STEP file came along.

- **Meshes:** sculpt, cuts by a formula, STL / OBJ / 3MF files. The order lets them wait.
- **The files do not say enough to be exact**, so nothing is guessed: surfaces that are given by points only (skin, sew, fill, and cuts,
  splits or moves up to such a surface); bevel gears; a stroke that closes on itself or has a corner beside an arc; a closed path with
  round corners; what lies round a layer (thicken) whose neighbours are not square to it.
- **Fission or FreeCAD has no such thing:** a coil or thread whose pitch changes, a hollow coil, a thread with a sharp root, sizes that no
  standard has (threads, pipe threads), a rib that grows at a slant, a chamfer that stops where its edge goes on smoothly, a joint
  that keeps two axes parallel and lets the part slide freely, motors on joints. Limits of a Ball or Planar joint are told, not kept.
- **Rare, and not built:** cams (their rim and a roller on them), a hollow sweep or loft that is not the first solid of its part, a conical
  hole with a thread or a second diameter, a sketch on a copy that a parameter turns, a rectangle whose corners have different radii.
- **STEP files of a design:** surfaces and open shells in an assembly's file are left out and named; its sub-assemblies come in flat; one part
  of several copies cannot be the end of a joint by its number alone. Files from other programs than the kit's were not tried.
- **How many there are** (holes and copies in a row or a grid, holes in a ring) follows its parameter; copies of a step in a ring, holes
  on a sloping face and places told by three numbers keep their number, and the import says so. Rounds never go on to edges that a parameter adds.
- **`outline()`** wants a sketch that lies on one face; when that face comes apart later, the sketch keeps the edge of one piece and says so.
- **Update:** a part that the person added steps of their own to gets new numbers, but no added or removed lines; the update says so.
- **Cancel** is looked at between two steps, so it can take as long as the step that is running.
- A large design with heavy splines takes minutes (OpenCASCADE's own booleans and offsets, not the reading, which takes under a second).

## How to run the checks

From the repository's root, after `tools/fission180/get_freecad.sh`:

```bash
cd src/Mod/Fission180 && python3 -m unittest discover -s Fission180Tests/unit -p "test_partdown_*.py" -t . ; cd ../../..   # reading only
export FISSION180_FC_CMD="$PWD/.fission180-cache/freecad/squashfs-root/AppRun freecadcmd"    # now test_partdown_freecad.py builds too
tools/fission180/run_tests.sh --scenario partdown_open,partdown_reopen,partdown_update      # the window, with real input
```

- One headless check alone (each prints `partdown OK|BAD ...` and `partdown <name> done <how many>`; 1 to 5 minutes):
  `$FISSION180_FC_CMD -c "import sys; sys.path.insert(0, 'src/Mod/Fission180'); from Fission180Tests.headless import partdown_build_check as c; c.main()"`
- Sizes are measured against solids built directly with OpenCASCADE, and each changed parameter against a fresh import of the text
  with that number. After a change in the building also bring in the kit's large design, outside the repository, with its `expected`
  and STEP file: made-up designs were green twice while a shape of it was gone.
- The AI tools' list has almost no characters to spare (`test_ai_wire`, `agent_e2e`): a longer text needs a shorter one elsewhere.

## What was decided (2026-12-23)

1. **Parse, never run.** No `eval`, `exec` or import of anything in a file. No path outside the folder or the zip (`..`, absolute
   paths, links, drive letters, zip entries that climb out: refused with the name). Limits on sizes, nesting and counts
   (a zip bomb, a million points, a deeply nested formula) with a plain message.
2. **The plan is data** (plain dicts and lists that go through JSON unchanged), so that it can be tested without FreeCAD, shown
   to a person before anything happens, and compared on an update. Every step carries `file`, `line`, `name`, `title` (the
   readable name), `note` (the `//` comment above it) and `text` (the statement as written).
3. **Formulas stay formulas.** A number in the plan is `{"value": 12.5, "formula": "wall / 2"}` when it depends on a
   param, a bare number when it does not. The builder turns the formula into a parameter expression. What Fission's
   expressions cannot say (`atan2`, lists, `floor` ...) keeps its value, and the report says so.
4. **Params are user parameters** named `<part>_<param>` when two parts use one name and `<param>` otherwise, with label, unit
   and range. A part used with other values: see 8.
5. **A sketch keeps its shapes as drawn.** `a + b`, `a - b` and `a & b` do not become one computed outline: the shapes are
   drawn, and the step that uses the sketch picks the regions that the expression covers (a point inside each region is
   tested against the expression, `shapes.py`). `mirror` and `repeat` of shapes are copies tied to the original (symmetry,
   equal size), `offset` is Fission's own sketch offset where that gives the same curve.
6. **Fully defined.** A number that came from a param is a dimension with that parameter; everything else is fixed in place,
   not dimensioned hundreds of times.
7. **Splines:** the curve through the points with centripetal spacing (closed ones periodic, open ones not-a-knot), as fit points a
   person can drag.
8. **One component per part file**, titled as the file says, with colour and material. Same file with the same values: a linked
   instance. With `mirror:` a mirrored component that follows. With other values: a separate component whose parameters
   carry that use's values.
9. **Steps as if made by hand:** material kept only inside an outline comes from an Intersect, another part taken away from a Combine
   whose tool body stays, a drilled place from the Hole tool. Shapes that only cut others are in a hidden group, once each.
10. Versions `partdown 2` and `partdown 3` are read, also mixed in one design; any other one is refused. (What cannot be
    converted: the rules above.) Version 3 as Fission reads it (`partdown/units.py` and its readers):
    - Every number has its unit; one without is a count or a ratio (0 needs none). Units multiply and divide (`mm/rev`,
      `W/m2/K`), formulas keep account of them, and a mistake (a length plus a plain number) is said at its line. Fission's
      own formulas know fewer units: what they cannot say is worked out to a number, with the formula beside it.
    - `smooth:` ends of a spline take the direction of the curve beside them. **Guess:** how fast the curve leaves there is
      not in the language; Fission keeps the speed that the spline has there without `smooth:`. A preview of a real design
      rules out half and double that speed, but cannot tell it from other rules close to it (under about 0.01 mm apart
      there). Two splines that both follow each other are refused.
    - `place(...)` and `axis(...)` may stand in the line of a hole or a sketch: they become a frame step of their own.
    - `spread(..., stagger: true)`. **Guess:** every other row is shifted by half a step, the row through the middle is
      not; with one `step:` all neighbours are that far apart. `jitter:` is refused: nobody can say where its points go.
    - A line whose solid only touches the part at a point or along a line (`partdown/touching.py`): the language keeps such
      a part as one part of two solids, and so does Fission, with a note. When OpenCASCADE cannot join anything more to
      that body (a straight leg at the flat end of a coil: "Null shape"), the piece's own sketch is moved 0.001 mm into
      its neighbour so that they are one solid, and the note says so.
    - A step that is made and then does not compute is taken out again with its path and planes (until 0.1.0-beta.7.0.1 it
      stayed in the timeline in error, in the hidden unfinished body). Any step in error at the end of an import or an
      update is said with its part and line.
    - Still refused, with a message at the line: `rides()` and `track()` (a roller on a cam), a coil whose pitch changes,
      a hollow coil, a `skin` or `sew` between curves, `fill`.
11. **One undo step, with progress and Cancel;** a cancelled or failed import or update leaves the design as it was.
12. **Marks for updating:** every component, sketch, step and parameter remembers its place in the files and its numbers at the time of
    the import. An update compares three states. Changed in the text alone: that step is changed in place. Changed by hand alone: it stays.
    Changed in both: the design's number stays, and both are listed to choose from. Lines that came or went: steps added or taken out where
    they belong, but nothing that something of the person's own stands on. What the person added stays. The list of changes comes first.
13. **Where nothing says how, the plain engineering answer,** the same each time: a line with a width has flat ends and sharp corners; gear teeth have
    the heights of ISO 53; text with a font uses the DejaVu fonts that come with FreeCAD (matplotlib's folder), text without one Fission's own drawing
    letters, both as outlines; `round()` rounds the corners that point outward, inward or both, and leaves alone a corner that has no room.
