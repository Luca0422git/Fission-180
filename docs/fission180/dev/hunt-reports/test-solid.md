# Report: test-solid (branch `parity/test-solid`, 2026-12-22)

Ten exercises people learn Fusion with, done through the real window with the X server's own mouse and
keyboard and a new install's settings, then changed the way the exercise goes on.

## Next

1. Nothing half done. **Whoever merges: regenerate the AI tool pages** (`src/Mod/Fission180/docs/ai/`): Hole has a new
   input `concentric`, so `test_ai_docs_contract` fails until then (generated files are not committed on this branch).
2. First of the open points below: let the AI's Hole cut several bodies too.

## Built

Ten scenarios `Fission180Tests/gui/scenarios/replay_solid_*`, each with sizes worked out by hand, a change of an
early step, undo and redo, save, close, open and an STL export:

| Scenario | The exercise | What it goes on with |
| --- | --- | --- |
| `pipe_flange` | circles, bore, bolt circle, raised face | 4 bolts to 6, another bolt circle |
| `crank_arm` | two hubs, tangent arm, slot | longer arm, press pull |
| `twisted_vase` | sweep with twist and taper, Shell | another foot, another wall |
| `bottle_and_cap` | profile, Shell, thread, a cap round the neck | other sizes, section |
| `wrench` | hexagon, ring, handle | other key size |
| `belt_pulley` | Revolve, lightening holes, key slot | 5 holes, thicker, split in halves |
| `fan_duct` | Loft square to circle, Shell, flange | smaller fan |
| `pillow_block` | bearing stand on XZ, counterbored bolts, Mirror | wider bore, longer foot, section, split cap |
| `pcb_case` | sizes by parameters, lid, standoffs, vents | bigger board, thicker wall |
| `hinged_box` | lid, three-part hinge, Combine, pin hole | longer box |

(The phone stand and the knob of the task are covered by `first_hours_*` already.) Helpers:
`Fission180Tests/gui/exercise_input.py`: a dialog used by the words it shows. And `hole_through_bodies`.

## Fixed

1. **Polygon: Tab went to an angle, not to the number of sides.** "40, Tab, 8" drew six sides turned by 8
   degrees, without a word. Autodesk's help ("Create polygons": radius, Tab, number of sides, turn it, click)
   says Tab goes to the sides. Now a sides box opens there; one more Tab goes to the angle
   (`sketch_field_names.SidesBox`).
2. **Circular Pattern: "4" typed after the axis made an Angle pattern of 4 degrees** (four bolt holes in one
   spot). With Type Full the number typed is the Quantity (`pattern_ui.typing_field`).
3. **Shell refused a twisted vase at every thickness** ("the walls run into each other"). The wall was right;
   OpenCASCADE's box round it was 0.93 mm too tall. Measured on the surface itself now
   (`shelling._drawn_within`); and a wall just measured is not measured again (2.5 s less per value).
4. **A design saved and opened again could not be changed any more.** After a sketch's sizes were changed,
   FreeCAD lost the links to some of its areas as it read the file: the extrude was marked "Lost a reference to
   InternalFace1" and its next change failed with "Sub shape not found". The areas are found again right after
   opening (`sketch_area_id.heal`); the design does not count as changed.
   Check: `headless/sketch_area_id_check.py` "crank" (fails without it).
5. **Hole: a round edge could not be clicked.** In Fusion a round edge clicked after the face makes the hole
   concentric with it. Only straight edges were taken; by eye the bore of the flange sat 0.37 mm off. Now
   Reference says Concentric and the hole stays in the middle when the edge moves or grows
   (`hole.set_position(centre=...)`; the AI's Hole has `concentric`).
6. **Extrude: a ring drawn over a round face's own edge could not be picked.** On the cap's underside a circle on
   the rim and a smaller one: a click between them took the whole face, the cap came out without its hole. An
   area whose outline was drawn all the way round is a profile (`sketch_regions.face_areas`).
   Check: `replay_solid_bottle_and_cap` B.
7. **Shell could not hollow a duct from a square to a circle** (Loft, then Shell with both ends away: the fan
   adapter), "no wall thickness works here". Where the kernel gives up on a body that runs between two flat
   ends, its inside is built from the sides moved in and trimmed at 13 levels (`shell_between.py`): the wall
   measured 1.9998 to 2.0000 mm.
8. **Sizes of circles round one centre were written on one spot** (a washer, a hexagon in a ring): not to be
   read, and a double-click changed the wrong one. Each goes to a free side (`sketch_dimension_spread.py`,
   unit test beside it).
9. **An opening in the sketched face could not be picked** (Extrude, the inside of a rim: a lid over an open box).
   It is an area now; never taken by itself (`sketch_regions.face_areas(holes=...)`). Check: `replay_solid_hinged_box` A.
10. **Split Body: the drawn origin square was not what a click took** when it lay over the part: the face under it
    was, "does not cut the body in two". Where that face cannot split the body, the square takes the click.
    Check: `replay_solid_belt_pulley` E.
11. **Hole on a part drawn on XZ or YZ: X showed minus the place** (-45.31 for +45). X and Y are the design's own.
    Check: `replay_solid_pillow_block` B.
12. **A parameter's name typed over the view ran shortcuts.** E, then "Height", Enter: the H opened Hole, nothing
    was extruded. The first letter of one of the design's own parameters (upper and lower case as in the name)
    now goes into the value box, like a digit (`taskui.starts_name`). Check: `replay_solid_pcb_case` A.
13. **A Hole drilled one body only.** The pin hole through a hinge stopped at the lid's part, without a word. Now it
    cuts every shown body in its way, with a "Bodies to Cut" row to leave one out, only shown when it meets more
    than one (`hole_bodies.py`, on Extrude's own mechanism). Source: Autodesk help, Hole reference ("Objects to
    Cut", shown bodies) and `HoleFeatureInput.participantBodies`. Holes in existing designs stay as they are.
    Check: `hole_through_bodies`, `replay_solid_hinged_box` C.
14. **Split Body advised to turn on Extend Splitting Tool while it was on.** Only said while it is off.
15. **Digits typed while a preview was being computed were lost**, "105" became 15 and OK made it (the fan duct's
    screw holes, 1 run in 3). FreeCAD throws the keys away that arrive between the steps of a recompute
    (`Gui/ProgressBar.cpp`). They wait now, also those pressed right after Finish Sketch (`preview.keys_wait`; with
    a mouse button down nothing changes). Esc pressed during a preview now cancels the dialog after it, FreeCAD's
    question to stop the recompute no longer comes there. Check: `typing_while_preview` (fails without it).
16. **Finish Sketch moved away from under the mouse.** With a polygon, rectangle or circle tool the palette's button
    is 114 px further down; after Esc it went back up to 0.3 s later. A click in between hit nothing, the sketch
    stayed open. It moves at once now (`sketch_palette._CursorChanges`). Check: `sketch_finish_stays`.
17. **A double-click in the VIEW workspace (or two trigger pulls in VR) opened a step for editing.** View only looks
    (`view_edit_ui._free`). Check: `view_workspace_clicks` F and G.

## Closed already

None: nothing was found that somebody else had fixed meanwhile.

## Not done, not confirmed

- **Wrench, seen a few times:** after Finish Sketch and F6 the view was back at the home view, and a click missed.
  Probably fix 15 (the F6 came during the recompute); not proven, it never came on purpose.
- One circle of 115 was missing once under load (six runs after it were fine). Cause not known. Mouse clicks and
  keys during other recomputes than previews and Finish Sketch are still thrown away by FreeCAD.
- The AI's Hole and scripts still drill one body; only the dialog cuts the others.
- An "All" hole with a modeled thread goes on into a body further away without the thread there.
- An edge is only hit within 1 or 2 pixels, beside it the face is taken (Fillet, Hole). Fusion is more generous (not
  measured).
- Mirror: the origin squares are drawn through the part, but a click there takes the part's face. The plane is
  picked in the browser instead. Left: a face is a fair mirror plane too.
- A step picked in the timeline lights the whole face it stands on as well (a standoff: the case's floor).
- The box beside an arrow shows no preview while a number is being typed (known).
- Extent All + Cut from a top face needs a click on Flip; the message says so. Fusion's own behaviour not confirmed.
- Shell works out a vase twice per value (10 to 15 s).
- A circle held on an axis only moved 0.026 mm when a tangent line snapped to it; dimensioned it stays.
- The browser says "Plane 1", dialogs say "Plane1".

- `replay_solid_wrench` on one core with 5 busy loops still loses the double-click on a size (`d_smaller`); with the
  usual stress (2 loops) it passes. Not looked into.

## Tests run

On this branch's last code, `origin/develop` had nothing new to merge.

```
[Fission 180] golden summary: {'pass': 720, 'xfail': 2}
[Fission 180] headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing
[Fission 180] docs summary: 259 items, 0 failed, 1971 calls
[Fission 180] agent summary: 81 checks, 0 failed
[Fission 180] rebuild summary: 6 parts, 178 checks, 0 failed
[Fission 180] rebuild-mcp summary: 15 checks, 0 failed
[Fission 180] recognize summary: 71 parts, 0 failed
[Fission 180] check_waits: fixed waits 0 (allowed 0)
Ran 7042 tests in 2232.914s: FAILED (failures=2, skipped=24)   (both test_ai_docs_contract, see Next)
```

- The ten `replay_solid_*`: PASS (31 to 46 checks each); `replay_solid_wrench: 5 of 5`, `replay_solid_fan_duct: 4 of 4`.
  Before fix 15 both had failed now and then.
- New: `hole_through_bodies: PASS (48 checks)`, `typing_while_preview: PASS (9 checks)`.
- Neighbours, all PASS: 20 hole scenarios, 9 shell and draft, 18 extrude, press pull and dragging, 8 patterns, 5 split,
  8 sketch, 2 fillet, 2 construct, 5 `first_hours_*`, 3 others. The hole, shell and draft ones ran before fix 15
  (`hole_qa_more` and `hole_through_bodies` again after it).
- Not run: the smoke test and journey, the other scenarios (over a thousand), anything on Windows.

## Change list

- Polygon: Tab after the size goes to the number of sides, Tab again to the angle.
- Circular Pattern: the number typed after the axis is the quantity.
- Shell works on twisted, tapered sweeps and on lofts from a square to a circle.
- A design whose sketch sizes were changed keeps its extrudes after saving and opening again.
- Hole: click a round edge to put the hole in its middle, and it stays there.
- Hole: goes through every shown body in its way; a "Bodies to Cut" row leaves one out.
- Hole: X and Y are the design's own on parts drawn on the front or side plane.
- Extrude: rings drawn over a round face's edge, and openings in a face, can be picked.
- Split Body: the origin plane you click is the one that is taken.
- Finish Sketch no longer jumps away when a drawing tool ends.
- A double-click in the View workspace no longer opens a feature.
- A quick typist loses no digits any more while a slow preview is computed.
- A parameter's name can be typed right over the 3D view while a dialog is open.
- Sizes of circles round one centre no longer cover each other.
