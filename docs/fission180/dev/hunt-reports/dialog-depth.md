# Hunt report: dialog-depth (2026-12-22)

Branch `parity/test-panels`. SOLID > CREATE and MODIFY, dialog by dialog, against what Fusion documents:
options, defaults, order of the rows, keyboard, arrows. Fusion's help pages cannot be opened from here;
"confirmed" below means that a web search quoted the page.

## Next

1. **Mirror and patterns of construction planes, axes and points** (confirmed: patterns since April 2026,
   mirror since July 2026). Biggest difference left; a step of its own, about a day's work for one helper.
2. Dialog presets (see "Not done").
3. The arrows, dialog by dialog, against Fusion on a real screen: not possible from here.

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
| Mirror, patterns | Object type Construction Geometry (confirmed) | missing | no: see Next |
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
- **For the AI helper:** `sf_draft` (`ai/ops/shell_draft_ops.py`, `modify2_ops.py`) passes no angle mode and
  stays Absolute. It could take `angle_mode`. I did not touch the AI's files.
- **For the pattern helper:** 60 holes on top of each other (0.7 mm apart) take 12 s and half a gigabyte, 120
  more than a minute: OpenCASCADE's cutting. A warning before it would help.

## Tests run

See `test-panels.md`, "Second round".

## Change list

- Draft: Angle Mode. Relative turns a wall from how it leans now (as Fusion does), Absolute measures from the
  pull direction. Older designs keep their shape.
