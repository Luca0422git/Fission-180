# Report: test-solid (branch `parity/test-solid`, 2026-12-22)

Ten exercises people learn Fusion with, done through the real window with the X server's own mouse and
keyboard and a new install's settings, then changed the way the exercise goes on.

## Next

Nothing half done. The AI tool pages (`src/Mod/Fission180/docs/ai/`) have to be made again by whoever merges: Hole has
new inputs (`bodies`).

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

- An "All" hole with a modeled thread goes on into a body further away without the thread there. Rare; the thread is
  cut by FreeCAD's own Hole, for its own body only.
- An edge is only hit within 1 or 2 pixels, beside it the face is taken: FreeCAD's picking, in C++. How far Fusion goes
  is not measured.
- Mirror: a click on the drawn origin square takes the part's face under it. On purpose, a face is a fair mirror plane.
- Extent All + Cut from a top face needs a click on Flip, the message says so. Whether Fusion turns by itself is not
  known.
- Shell works out a vase twice per value: once by our check, once by FreeCAD's own step (C++).
- A circle held on an axis only moved 0.026 mm when a tangent line snapped to it: it was free to; dimensioned it stays.
- The browser says "Plane 1", dialogs "Plane1" (the object's own name, checked by several scenarios). Only a name.
- `book_cam_orientation` fails on `develop` 09528dd1f5 too ("a 3D strategy has no selection box"): Manufacture, not
  from here.

## Second round (2026-12-22): the open lists of the solid modelling reports

Seven reports, about 47 points: each is fixed, found gone, or has its reason in its own report. Fixed:

1. **A part scaled by different factors reported 0.9 % too much volume** (Properties, mass, the AI). The exact measuring
   cut along the seam, so nothing was cut. It is cut across all three sides now: 1e-6, a torus 1.5e-4.
2. **Pattern on Path round a whole circle with Extent** put the last copy on the first. Evenly round now.
3. **An angle parameter above 360** made the copies go round more than once. Once round is the most.
4. **Copies left out changed** when a quantity changed (they were kept by number). They are kept by row and column.
5. **Full Round Fillet: Side Faces** picked by hand (a post's top has two pairs).
6. **Loft and Emboss** take a sketch selected in the browser.
7. **The preview follows a number while it is typed beside an arrow**, as in Fusion; it waited for Enter.
8. **The AI's Hole** drills every shown body in its way, or the ones named (`bodies`).
9. **Clicks and keys during any recompute while a sketch or a dialog is open** wait for its end (`recompute_keys.py`).
10. A joint's demo size no longer reads a shape FreeCAD kept past an Undo.
11. `replay_solid_wrench` on a very slow machine: the test's double-click was slower than a double-click.

Not a bug: "a step picked in the timeline lights the floor it stands on" was a sketch that was shown.

Checks: `Fission180Tests/headless/solid_open_lists_check.py`, scenarios `full_round_side_faces`, `value_box_live`,
`whole_sketch_picked`, `typing_while_preview` B. Each was run on the code before too and
fails there. No check of its own: 10, 11 (no Undo case was made to show the stale shape).

## Tests run

After the merge of `develop` 199be0cfec (what this branch touches, not everything):

```
[Fission 180] golden: all passed (2 expected failures)
[Fission 180] headless summary: 1216 calls, 0 failed, 239 tools called, 0 missing
[Fission 180] docs summary: 282 items, 0 failed, 2157 calls
[Fission 180] agent summary: 212 checks, 0 failed
[Fission 180] check_waits: fixed waits 0 (allowed 0)
```

- Cancels beside "keys wait for the end of a recompute" (Fixed 15): the progress windows of the mesh steps and of a
  thread's Press Pull, and the AI's stop, work as before (`mesh_big_steps`, `mesh_combine_big`, `mesh_convert_stop`,
  `thread_fit_clicks`, `live_past_limit`, `ai_call_hangs`, `hang_check`, `progress_windows` D). Esc in a long recompute with
  a dialog or sketch open did not work any more: a design where one of the last five recomputes took 5 s or more has
  FreeCAD's progress bar, Esc and question back (`recompute_keys.is_long`; `progress_windows` E and F fail without it).
  Left: the first long recompute of a design cannot be stopped while a dialog is open, and in such a design keys pressed
  during a recompute are lost, as before Fixed 15. FreeCAD throws them away itself; both at once needs its C++.
- Merged by hand: the live value box is `develop`'s version (the one of this branch is gone); exact measuring has both the
  second direction of the loft work and the oval solids of this branch (`loft_surface_parity_check` and
  `solid_open_lists_check` both pass).
- Unit: 40 files, not the whole suite: 39 pass (`test_edge_kinds`, `test_thread_faces` too). `test_ai_docs_contract`
  fails: generated pages, to be made again.
- 53 GUI scenarios: 51 pass (`book_cam_orientation` too). Red: `surface2_extrude`, `surface3_offset_patch`, in the same
  way on plain `develop` 199be0cfec: they ask that no dialog opens in an empty design, and one does.

Before that merge, on `develop` 09528dd1f5 plus this branch:

```
[Fission 180] golden summary: {'pass': 726, 'xfail': 2}
[Fission 180] headless summary: 1206 calls, 0 failed, 239 tools called, 0 missing
[Fission 180] docs summary: 281 items, 1 failed, 2150 calls
[Fission 180] agent summary: 212 checks, 0 failed
[Fission 180] check_waits: fixed waits 0 (allowed 0)
```

- Unit: the whole suite once: 14 tests failed. Five were from here and pass now, each run again by itself. The whole suite was
  not run a second time after that. Of the others:
  - the `test_ai_docs_contract` ones: generated pages, to be made again at the merge;
  - `test_edge_kinds` and `test_thread_faces`: fail on `develop` 09528dd1f5 in the same way;
  - `test_fighting`, `test_mechanisms`, `test_fillet_asymmetric_corners`: time limits on a busy machine, pass alone.
- The one docs example that failed is Thread: its answer has a new sentence since `develop`, the page is older.
- About 230 GUI scenarios: every one that uses a box beside an arrow, patterns, fillets, holes, loft and emboss, the
  ten `replay_solid_*`. Red: `book_cam_orientation` (also on `develop`). `fillet_qa_more` was red on `develop` too (it looked
  for a tab "FilletMore : 1"): the test was brought up to date. `primitives_qa_pipe` asked that the field wait for
  Enter: it asks now that it follows (fix 7).
- Not run: the smoke test and journey, the other scenarios, Windows.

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
- Volume and mass of a round part scaled by different factors are right.
- Pattern on Path round a whole circle spreads the copies evenly.
- Copies left out of a pattern stay the same ones when a quantity changes.
- Full Round Fillet: the two side faces can be picked by hand.
- Loft and Emboss take a sketch selected in the browser.
- The preview follows a number while it is typed in the box beside an arrow.
- Clicks and keys are no longer lost while a sketch or a dialog is open and the design is computed.
- The AI's Hole goes through every shown body in its way, like the Hole dialog.
