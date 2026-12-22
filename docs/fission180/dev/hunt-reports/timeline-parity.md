# Timeline parity (2026-12-22, branch parity/timeline, area timeline-parity)

## Next

Everything on the list is done (G-01, G-04, G-07, G-37, G-28, G-27, G-47). What could come next:

1. (done) The rest of G-04: a sketch whose face is gone stays where it was, yellow; Redefine Sketch Plane
   (browser, timeline) puts it on another face or plane. Checks: `timeline_parity_check.py`,
   scenario `browser_more`. (After the merge: the Redefine Sketch Plane of `develop` stays, this branch's
   second one is gone; what keeps the sketch is `sketch_kept.py`.)
2. Parts whose faces do not come from a sketch (an imported STEP body) are still found by place and
   size only: `lineage.origin` gives "" for them.
3. A right-click entry "Edit Profile Sketch" in the 3D view beside Edit Feature (Fusion has it, forum).

## The count: 30 edits of an early step

Each case builds a real part (mounting plate, electronics box, L bracket, shaft, rail of pins, flange, posts, funnel),
makes one big change to step 1 or 2 and compares it with the same part built from the start with
the new values: nothing red, the same volume, area and middle.

| | lost something before | after |
|---|---:|---:|
| The 30 cases of the task | 5 | **0** |
| 30 more, other parts and changes, written after the code passed the first 30 | 7 | **0** |

(The first commits say 6: one case, the notch, redrew the whole front line, which nobody does; drawn by
trimming, as a person does it, the old code kept it.)

By cause, over the 12:

| Cause | Cases | Fixed by |
|---|---:|---|
| FreeCAD mixes up the names of edges and corners, and the element moved or grew too much to be recognised (a leg 3 times as thick, a shaft 3 times as wide) | 7 | `lineage.py`: an edge is known by its two faces, a face by the sketch curve that made it |
| A step in between was deleted (rounds under a shell or a bevel) | 2 | the same |
| One of several edges is gone: the whole step failed, and all after it | 1 | `some_picks.py`: it goes on with the others, yellow warning; the edge is picked again when it is back |
| An edge was cut in two: only one piece stayed bevelled | 1 | `some_picks.py`: all the pieces |
| A revolve turned less far (the edit itself was refused) | 1 | `lineage.py` |

In `posts_one_gone` (one of the 30) the fillet of a post that is no longer drawn is red, and nothing
else: that is right, Fusion fails it too, so it is not counted as a loss.

## Built

- **G-04.** Try: a plate with four rounded corners and more on it; cut one corner off the first sketch. The
  Fillet stays, with a yellow warning, three corners round; draw the corner again and the fourth is
  back. Checks: `edits_kept_check.py` (62 cases, `test_edits_kept_freecad`). Sources: Autodesk,
  `Design.findEntityByToken` (a split face is all its pieces) and "Debugging Your Fusion 360 Design" (a
  warning is a failure that still gives a result).
- **G-07.** Double-click a face or edge in the 3D view: the dialog of the step that made it, the design rolled
  back to it. Edit Feature / Edit Sketch in the right-click list does the same (Fusion has these there:
  Autodesk forum, "Edit hole features"). **Not confirmed**: what a double-click itself does on a face in
  Fusion; the task asked for this. Check: scenario `gaps_double_click_view` (22 checks, real mouse events).
- **G-27.** Delete on one of a pattern's (or mirror's) bodies deletes the whole pattern, one undo step; Remove
  takes one body. Source: Autodesk forum, "Unable to delete part of pattern-generated bodies".
- **G-47.** Compute Option Adjust: a hole with Extents To, a revolve To Object, and a plain fillet or equal chamfer
  picked with one of them. Checks: golden models `pattern_adjust_hole_to_slope`,
  `pattern_adjust_revolve_to_plane` (both wrong before), `pattern_adjust_post_and_round` (failed before).
- **G-01.** Golden models `deep_edit_pi5_case`, `deep_edit_flange`, `deep_edit_motor_bracket`: 21 to 23 steps
  after step 2, volumes by hand. **They pass on the old code too**: they guard, they did not find a fault.

## Fixed (found on the way)

- An Extrude **to a tilted construction plane** could freeze Fission for good (an endless plane's "middle" is
  5e99 mm away, and the kernel cut with a slab that big).
- Adjust with an extrude to a construction plane failed ("Cannot create polygon...") or went the wrong
  way, and a copy far from the plane's own middle came out too long.

## Closed already

- **G-28**: the marker's place has been a property inside the undo step since 2026-12-18. Now checked
  (`timeline_parity_check.py`).
- **G-37**: no gap. Fusion's API help for `TimelineGroups.add`, as quoted on Autodesk's forum: "a group
  cannot contain another group". No source names a New Body command; bodies come from the Create
  tools. Building either would move away from Fusion.

## Not done, not confirmed

- FreeCAD's `getElementHistory()` **never returns** on some mixed-up names (13 GB, then the system killed
  FreeCAD). `lineage.history` reads the names itself, with a limit. Nobody should call FreeCAD's. (For
  `lessons.md`.)
- Autodesk's help site is blocked from this sandbox: its pages were read through the web search only.
- Adjust leaves identical: holes with a modeled or tapered thread, fillets with several sets, chamfers with
  two distances.
- `make_ai_docs.py` has to be run after the merge (docs under `docs/fission180/` changed).
- Nothing needs a full build: Python only.

## Tests run

Stock FreeCAD 1.1.4 in the cloud sandbox (`origin/develop` had nothing new to merge):

- The 60 edits + 2 checks: `edits kept done 21 lost 0`, `21 lost 0`, `20 lost 0`.
- Golden models, all 728: 726 pass, 2 xfail (known gaps, as before).
- 73 window scenarios around the area (gaps, timeline, patterns, bodies, fillet, undo, navigation, marking
  menu): `all passed`, both halves. The face rule got one more condition afterwards (a boss turned into a
  pocket): 8 of them were run again.
- All unit tests (3422 + 3618): 11 failures. **2 were mine and are fixed** (`extrude_kind_change`,
  `no_raw_removesplitter`). 2 are the generated AI docs, to be made after the merge. The other 7 are
  green now too: six (`sketch_chamfer_d`, `sketch_corner_pins`, `sketch_fillet_tab`, `hardware_stack`) were no fault
  of `develop` or the sandbox, **as this report first said, but of the shortcut script they were run
  with**: it lacked `FISSION180_AI_NAMES=off`, which `run_tests.sh` sets. `Fission180Tests/headless/__init__.py` sets
  it now, so a check run by itself passes as well. The seventh, `big_part_speed`, was really slow (27 s
  of 25 allowed): `refind._moved_together` compared 29 million places; it looks them up now (2.9 s, limit
  unchanged).

## Change list

- A sketch whose face disappears stays where it was, with a yellow warning, and what is built on it goes on.
- Later steps keep their edge or face after much bigger changes to an early step.
- A Fillet, Chamfer, Shell or Draft that loses one of its edges or faces keeps the others and shows a yellow warning.
- An edge cut in two by an earlier step keeps its fillet or chamfer on both pieces.
- Double-click a face in the 3D view to edit the step that made it; Edit Feature is in the right-click list too.
- Delete on one body of a pattern deletes the whole pattern; use Remove for just one.
- Pattern with Compute Option Adjust: holes and revolves that go to a face or plane end on it at every copy, with their rounds.
- Extruding to a tilted construction plane no longer freezes.
