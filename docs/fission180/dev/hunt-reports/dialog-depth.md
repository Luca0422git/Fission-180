# Hunt report: dialog-depth (2026-12-22)

Branch `parity/test-panels`. SOLID > CREATE and MODIFY, dialog by dialog, against what Fusion documents:
options, defaults, order of the rows, keyboard, arrows. Fusion's help pages cannot be opened from here;
"confirmed" below means that a web search quoted the page.

## Next

1. Dialog presets: Fusion has them in its Design Extension only, and no source lists which tools.
2. The arrows, dialog by dialog, against Fusion on a real screen: not possible from here.

## Built

**Draft > Angle Mode: Relative (the default) or Absolute** (Fusion since October 2026; Fixed Plane only).
OpenCASCADE's draft only knows the absolute angle: 2 degrees on a wall that leans 10 already made it lean
2, where Fusion now makes it lean 12. Each face is now turned from how it stands; faces that lean
differently can be drafted together; the picture while dragging, the angle disc, the steepest-angle limit,
Two Side and Symmetric follow. A draft saved before this stays Absolute, so no old design changes. If an
earlier step later makes the wall lean, the draft still counts from the wall.
Checks: `headless/draft_angle_mode_check.py` (64), scenario `draft_angle_mode` (33).
Source: a web search quoting [Autodesk's October 2026 notes](https://www.autodesk.com/products/fusion-360/blog/october-2026-major-product-update-whats-new/)
and the [Draft reference](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-REF-DRAFT.htm).

New scenarios for what was not checked anywhere as a whole:

- `dialog_tab_order` (181): in 36 dialogs the real Tab key reaches every box in reading order; Esc leaves
  nothing in the design and no undo step.
- `dialog_type_enter` (22): pick, open the command, type a number without clicking a box, Enter, for
  Extrude, Press Pull, Offset Face, Fillet, Chamfer, Shell and Scale; one Undo takes each back.

## The differences found, most often met first

| Dialog | Fusion | Here | Done |
|---|---|---|---|
| Draft | Angle Mode Relative / Absolute (confirmed) | absolute only | built |
| Draft | editing opens with Faces taking the clicks (confirmed) | the same already | - |
| Mirror, patterns | Object type Construction Geometry (confirmed) | there since the third round | - |
| Combine, Cut | Objects To Cut: Auto-Select or the bodies chosen (the search quotes it on Combine's page; it may be Extrude's text) | one Target Body | no: not confirmed |
| All | presets: save the dialog's values under a name; "Fusion Defaults"; listed under the Design Extension | missing | no |
| Draft, Parting Line | Move Parting Line | greyed with the reason (G-84, OpenCASCADE) | no |
| Align | Object also takes sketch curves (one search quote) | Bodies, Components | no: not confirmed |
| Shell, Chamfer, Draft | the value starts at 0 (forum posts, for chamfer, fillet and extrude) | 1 mm, 1 degree: something shows at once | left on purpose |

The same as documented, nothing to do: Extrude, Revolve, Rib (symmetric and measured at the bottom by
default, Bottom / Top once a draft angle is set), Web (To Next by default), Emboss, Thread, Box, Cylinder,
Sphere, Torus, Coil, Gear, Pipe, Thicken, Boundary Fill, Shell, Scale, Combine (New Component, Keep Tools),
Offset Face, Replace Face, Split Face (all three Split Types), Split Body, Silhouette Split, Circular
Pattern (Full, Angle, Symmetric), Pattern on Path (Start Point, Identical / Path Direction).
Loft, sweep, fillet, hole, press pull and move were looked at for the keyboard only: other helpers build there.

## Not done, not confirmed

- Defaults of most fields and the order of the rows could not be confirmed: no source names them.
- Whether Fusion's solid Revolve has Project Axis (surface Revolve here has it): not confirmed.
- A round (conical) wall cannot be drafted to exactly upright: OpenCASCADE refuses, the dialog says so.
  Flat walls can.

## Third round (2026-12-22): the open lists of eleven reports

Every item still open in test-panels, dialog-depth, ui-dialogs, first-hours, parameters, parameters-and-speed,
configurations, files, files-parity, never-lose-work and windows was tried on `develop` 09528dd1f5. Each report now
lists only what stays, with the reason.

**New**

1. **Patterns and Mirror take construction planes, axes and points** (type Construction Geometry;
   `construct_pattern.py`). The copies follow the original, the marker, Suppress, Undo and saving.
2. **User Coordinate System has its own dialog** in place of FreeCAD's "Attachment mode".
3. **The box beside an arrow shows the part while you type**, 0.4 s after the last digit. A name, a formula or a
   half-typed number still waits for Enter.
4. **Text parameters can choose**: `if(Length < 20 mm; 'Short'; 'Long')`.
5. **Change Parameters**: a click on a column's title sorts; the Pipe's sizes and the text's Character Spacing are
   listed; `250 micron` is read.
6. **Configurations: a Physical Material column for a whole component.** A body in it with its own column keeps that.
7. **A pattern of many copies over each other** is drawn as a preview, says so, and is built on OK only (60 holes
   0.7 mm apart took about 11 s at every change).
8. AI: `draft` takes `angle_mode`.

**Fixed**

1. Joints of a body that a Switch Configuration removed were deleted. They rest now and come back with the body.
2. A Derive said that a parameter renamed in its design was gone. It follows the new name, formulas too. Only for
   renames made from this version on: older designs did not note the old name.
3. A sketch text copied into another design left its parameters behind in a hidden second set.
4. Combine > Intersect of two bodies a hair apart could give an empty result.
5. After a crash, another program with the old process number hid the recovery notice.
6. Pictures over about 60 megapixels were refused.
7. A stopped simulation could leave its folder in the temporary files.

**In the tests**: `navbar_display` and the colour checks read the screen right at any scaling. `primitives_qa_pipe`
expected the dialog to wait for Enter, which was the listed bug; it now expects the preview.

**For the merger**: run `make_ai_docs.py` and `parity.py` (not committed here, as the brief says).

**Not confirmed**: E as a constant in Fusion, and `micron` as Fusion's own spelling (its unit page does not open here).

Sources: [Configure physical materials](https://help.autodesk.com/cloudhelp/ENU/Fusion-Configurations/files/CFG-PHYSICAL-MATERIAL.htm),
[Unit types](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/DSN-REF-PARAMETERS-UNITS.htm) (both read as search quotes).

### Tests run in the third round

Before the last merge of `develop`:

- `[Fission 180] golden summary: {'pass': 726, 'xfail': 2}`
- `[Fission 180] headless summary: 1206 calls, 0 failed, 239 tools called, 0 missing`; agent 212, hang 32, rebuild
  193, rebuild-mcp 15 checks and recognize 71 parts: 0 failed.
- `[Fission 180] docs summary: 281 items, 1 failed, 2150 calls`: the recorded example `thread#1` lacks the "Cut:" line
  the tool now says (no thread code was changed here). Needs `FISSION180_DOCS_RECORD=1`, then `make_ai_docs.py`.
- Unit: `Ran 7951 tests in 1441 s`, 6 failures. Four are the generated AI documents. `test_edge_kinds_freecad` passes on
  the merged code (51 checks, none BAD). `test_thread_faces_freecad` still fails, and **in plain `develop` f22f4557ea
  too**: "every step keeps its volume after the rebuild (Thread2 11251.1062 -> 11251.1187)".
- Window scenarios: 33 with value boxes, and 46 of the touched tools. Four failed in them and pass now:
  `primitives_qa_pipe` (see above), `book_params_units` (a tab's old name; `develop` had the same fix),
  `tool_switch_any` (it looked for FreeCAD's coordinate system panel, now Fission's) and `configurations_insert`:
  its Ctrl+Z right after a dialog closed did nothing, twice in one run. Not seen again in nine runs, on `develop` or
  here. It now waits until the main window has the keyboard. That this was the cause is likely, not proven.

After the merge of `develop` f22f4557ea:

- `check_waits`: fixed waits 0; `[Fission 180] golden summary: {'pass': 727, 'xfail': 2}`
- Unit tests of the touched files: `Ran 466 tests in 175 s (38 files, 3 at a time)`, `OK (skipped=0)`
- book_params_dialog 93, book_params_units 157, configurations_insert 15, dialog_type_enter 31, params_text 10,
  pattern_construction 24, patterns_hunt_values 32, primitives_qa_pipe 57, tool_switch_any 30, ucs_no_body 19: PASS.
  `primitives_qa_pipe` failed in plain `develop` too (Pipe in an empty design now opens and waits); its check says so now.
- Not run again after the merge: headless and the other scenarios.

### Change list of the third round

- Patterns and Mirror can repeat construction planes, axes and points.
- User Coordinate System has its own dialog.
- The part follows while you type in the box beside an arrow.
- Text parameters can choose between texts with if( ; ; ).
- Change Parameters can be sorted, and lists the sizes of a Pipe and the spacing of a sketch text.
- Configurations: a material for a whole component.
- Joints come back when a configuration brings their body back.
- A Derive follows a parameter that is renamed in its design.
- A sketch text copied to another design brings its parameters.
- A pattern warns before it builds many copies that lie over each other.

## Tests run

See `test-panels.md`, "Second round".

## Change list

- Draft: Angle Mode. Relative turns a wall from how it leans now (as Fusion does), Absolute measures from the
  pull direction. Older designs keep their shape.
