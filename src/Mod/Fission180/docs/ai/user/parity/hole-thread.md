<!-- A copy of docs/fission180/parity/hole-thread.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Hole (H) and Thread (outline 7.6)

Source: Fusion's documented behaviour and everyday use. Not yet checked against Luca's own
screen captures (outline 2.4). Implemented in `src/Mod/Fission180/fission180/hole_ui.py` (Hole
dialog and command), `fission180/hole.py` (the geometry rules, no GUI; on top of FreeCAD's
`PartDesign::Hole` with Refine on), `fission180/thread_ui.py` + `fission180/thread.py` +
`fission180/thread_core.py` (Thread, a Fission 180 timeline feature), `fission180/thread_tables.py`
(ISO metric and Unified sizes, the same rows as FreeCAD's Hole). Status: **first pass, not yet
signed off**.

## Values past what fits stop at the limit (Luca's decision, 2026-10-21)

**This deliberately differs from Fusion.** Fusion refuses a value that does not fit (a
radius too big, a wall too thick, an angle too steep) with an error, and the dialog waits
until a smaller value is typed. Luca (2026-10-21): "limit edits to stop at that limit, so if
I want to chamfer something to the max I can quickly drag it without having to type
whatever obscure value the error spits out", and "add the functionality to any tool that
can give that sort of error". So in Fission 180 (shared helper `fission180/value_limits.py`):

- an arrow (or disc) dragged past the limit stops there, like the end of a slider; the
  preview shows that result and a blue note under the message says "Largest that fits
  here: 3.47 mm" ("Furthest that fits here" for a limit on the other side: a push into the
  part, a negative angle); OK works at once;
- a plain number typed past the limit is set to it and the note says so: "5 mm does not
  fit: limited to 3.47 mm" (the box keeps what is being typed and shows the limit once it
  is left);
- the limit is found once (a time-budgeted bisection), rounded toward the safe side to the
  box's precision (0.01 mm, 0.1 deg) and built once more to be sure; it is kept for the
  inputs it was found for (the part, the picks, the other values), so a drag never runs a
  search on every mouse move;
- a value from a formula or parameter ("width / 2") is never rewritten: the dialog keeps
  the explanation, with "Largest that fits here: ..." added, and OK waits.

Not held here (yet): Hole and Thread map FreeCAD's own refusals ("This countersink does
not fit the hole", "would cut the part into pieces") to plain words; those depend on
several values together (a countersink against the hole and its depth), so there is no
single value to stop. The thread's arrow already stops at the end of its face.

## Wave 4: Taper Tapped, clearance by fastener, threads in their class, holes on curved faces (branch `sf/modeling-2`, 2026-10-14)

Sources: **Autodesk**: the Fusion API reference (ClearanceHoleFits: close, normal, loose;
ClearanceHoleDataQuery: "the same functionality as the hole command dialog" to find the
clearance standards, fastener types and sizes) and the Fusion help on the Hole command (Hole
Tap Type Simple, Clearance, Tapped, Taper Tapped), read through search excerpts; the standards
themselves for the numbers (ISO 273, ASME B18.2.8, ASME B1.20.1, ISO 7-1, ISO 965-1, ASME
B1.1, DIN 974-1, ISO 4762 / 4017 / 10642, ASME B18.3 / B18.2.1). **Forum**: "Hole command keep
fastener size" (the fastener is chosen per hole type). **Guess**: rows marked so.

| Fusion (source) | Fission 180 |
|---|---|
| Hole Tap Type **Taper Tapped**: Thread Type (taper pipe threads), Size; the hole tapers with the thread (Autodesk; standards) | Same (`hole_tables.py`): NPT 1/16 to 3 (ASME B1.20.1) and BSPT Rc 1/16 to 3 (ISO 7-1). The hole starts at the thread's minor diameter at the opening (NPT 1/8-27: 8.737 mm) and narrows 1 in 16 on the diameter (FreeCAD's tapered Hole, 1.79 degrees a side); the diameter follows the size and cannot be typed; the pipe thread is cosmetic (dashed) |
| **Clearance**: Standard, Fastener Type, Size, Fit Close / Normal / Loose (Autodesk API) | Same: ISO (ISO 273 fine / medium / coarse) and ANSI (ASME B18.2.8). The fastener types follow the hole type: Counterbore offers socket head and hex head screws, Countersink countersunk screws. The fastener fills in the counterbore or countersink (DIN 974-1 counterbores for ISO 4762 socket heads, room for a socket wrench on hex heads, ISO 10642's 90 degree and ASME's 82 degree countersinks at the head's diameter, so the head sits flush; Guess for the inch counterbores); they can still be typed over. M6 Normal: 6.6 mm |
| Tapped, Modeled: the thread's **Class** (6H, 6g, 2B...) (Autodesk) | The modeled thread now cuts the class's tolerance zone instead of the basic profile: ISO 965-1 (fundamental deviation and tolerances of the pitch, major and minor diameters; the middle of the zone) and ASME B1.1 (allowance and tolerances). A tapped hole's drill and major diameter move with the class (FreeCAD's Hole thread clearance) |
| A hole on a curved face goes in square to the face (Autodesk); it stays there when the face changes (Guess: Fusion's holes are parametric) | A hidden helper ("Hole On Face") remembers where on the cylinder, cone, sphere or torus the hole was placed (the face's u and v) and puts the hole's sketch back on the face's new place and normal at every recompute (golden `hole_curved_follows`) |

Tests: scenario `modeling2_holes` (Taper Tapped NPT with its taper measured on the model,
clearance M6 Normal 6.6 measured, counterbore by fastener, edit from the timeline, undo / redo,
save / reopen, BSPT, Esc); goldens `hole_taper_npt`, `hole_taper_bspt_through`,
`hole_clearance_socket_cbore`, `hole_clearance_countersunk`, `hole_curved_follows`,
`thread_shaft_modeled_6e` (and the modeled thread goldens updated to their class); unit tests
`test_hole_tables.py`.

## Hole: what the user does (and what Fission 180 does)

| Fusion | Fission 180 |
|---|---|
| CREATE > Hole or `H`; with nothing selected the dialog waits for a face | Same; it says "Click a face ..." and changes nothing until then |
| Placement **Single Hole**: click a face, the hole is where you clicked | Same, on flat and curved faces (on a curved face the hole goes in square to the surface at the click). Under the hood a hidden sketch "Hole N Sketch" with one point sits on the face; the hole and its sketch are one undo step |
| Click elsewhere on the face (or another face) to move it; drag the centre point | Same: the blue dot is dragged over the face; X / Y fields show and take the position on the face |
| **Reference**: click up to two edges, type the distances from them | Same: the distances are constraints to the edges, so the hole follows them when the part changes (golden `hole_references_follow_edge`). Two parallel edges cannot both be references |
| A round edge clicked after the face: the hole is concentric with it (Fusion course "Tips, Tricks, and Techniques", Concentric holes) | Same (2026-12-22): the Reference box says Concentric, X / Y go away, and the hole stays at the centre when the edge moves or grows; the same edge again, or a drag of the dot, lets go of it (`replay_solid_crank_arm`) |
| Objects to Cut: the hole goes through every shown body in its way (help, Hole reference; API `HoleFeatureInput.participantBodies`) | The same, with a "Bodies to Cut" row while it meets more than one body; the body it starts on always stays. Holes made before, by the AI or by scripts cut their own body (`hole_bodies.py`) |
| Placement **From Sketch (Multiple Holes)**: click sketch points (circle centres too) | Same; click a picked point again to drop it. A sketch selected before `H` starts From Sketch with all its points. Holes drill into the part (turned round by themselves for a sketch under it; **Flip** turns them) and the used sketch is hidden on OK |
| **Extents** Distance / To / All | Same. To: click a face or an origin/construction plane (also in the browser); while the To box waits, the dialog says so (no warning) and OK waits for the click. The hole keeps ending on that face when an earlier step moves it (a hidden helper in the body measures the depth on every recompute; golden `hole_to_face_follows`) |
| **Hole Type** Simple / Counterbore / Countersink | Same, with counterbore diameter and depth, countersink diameter and angle |
| **Hole Tap Type** Simple / Clearance / Tapped | Same. Clearance: ISO 273 (Close / Normal / Loose) or ASME B18.2.8 by thread size. Tapped: Thread Type (ISO Metric profile, ANSI Unified Screw Threads), Size, Designation, Class, Direction, **Modeled**, Full Tap Depth / Tap Depth. The size starts from the hole's diameter; the diameter becomes the tap drill or clearance size |
| **Drill Point** Flat / Angle (118 deg) | Same. The depth is measured to the end of the full diameter; the point comes on top |
| Blue arrows: depth, diameter | A blue arrow above the hole sets its depth (drag it down to drill deeper; dragged far up it stops at 0.1 mm), one at the rim the diameter (Simple tap type; pulled in through the centre it stops at its smallest, it does not grow again) |
| Value fields take parameters and formulas | Same in every Hole and Thread value field ("holedepth", "width / 2 + 1"): the hole follows the parameter later; a typo is said in the dialog and Enter / OK wait; a plain number typed over a formula wins at once |
| A hole that does not reach the part | Said in the dialog ("The hole misses the part...") and OK waits, also when the centre dot is dragged off the part |
| A tapped hole that is not modeled shows a thread texture | Drawn as a dashed helix inside the hole and the major diameter as a dashed circle at its mouth |
| Problems are shown in the dialog | Same, in plain words (counterbore narrower than the hole, too deep, a face the hole never reaches...); OK waits; nothing in the Report view |
| OK / Enter, Cancel / Esc, one undo step; Fusion starts the next hole with the last settings | Same; Enter works with the mouse over the 3D view too, and the marking menu offers OK / Cancel. A dialog closed without a change keeps the Redo list |
| Another command while the dialog is open | Its key (E, F, H, Q...) keeps a good hole and starts the command, or drops a hole that cannot be made. Ctrl+Z cancels the hole being made, Ctrl+S / N / O finish it first (a file never holds a half-made hole), Delete deletes nothing |
| Edit: double-click the hole in the timeline | Same; the hole's point is moved in the dialog. Double-clicking its sketch in the browser, or timeline "Edit Profile Sketch", opens the same dialog |

## Thread

| Fusion | Fission 180 |
|---|---|
| CREATE > Thread; click cylindrical faces (only those light up) | Same; a face selected before the command is taken at once. Several faces of the same size can share one thread |
| A shaft gets an outside thread, a hole an inside one; the size comes from the diameter | Same (a hole's size from its tap drill); the dialog says "Outside thread, d 6 mm, 12 mm long" |
| **Modeled** off: cosmetic thread | The part is unchanged; the thread is recorded (size, class, hand, length) and drawn as a dashed helix on the face |
| **Modeled** on | The real thread: ISO 68-1 basic profile (60 deg) swept along a helix and cut. A shaft wider than the major diameter is turned down to it, a hole narrower than the minor diameter is bored up to it |
| **Full Length**, or Thread Length + Offset | Same; the thread starts at the end of the face nearer to where it was clicked; a blue arrow drags the length (it stops at the face's end and at 0.1 mm). A length longer than the face becomes the face's length. Thread Length / Offset take parameters and formulas |
| Thread Type, Size, Designation, Class, Direction | Same lists as the Hole (ISO metric coarse and fine, UNC / UNF / UNEF) |
| Edit from the timeline, undo, Esc / Cancel | Same; Enter over the 3D view is OK, Ctrl+Z cancels, Ctrl+S finishes first, as for the Hole |
| An earlier step changes the part | The thread stays on its cylinder; when FreeCAD loses the face's name it is found again by where the cylinder is (same axis and radius) |
| A construction plane or axis drawn in front of the part is not picked by Hole (but its To box) or Thread | The face behind it lights up under the pointer and a click takes it; Hole drills where the click met the face (`selection_ui._behind_hover`, `_behind_glyphs`; scenario `construction_click_through_hole_thread`). Before, nothing lit and the click picked nothing |

## Known gaps (never faked)

| Fusion option | Why not yet |
|---|---|
| A **modeled** taper pipe thread | Taper Tapped holes get a cosmetic thread only (a modeled tapered thread would need a conical helix sweep; not built) |
| Fastener types beyond socket head, hex head and countersunk screws | Built (G-26, 2026-12-22): button, low, pan (cross and slotted), cheese heads, hex flange bolts, countersunk machine screws; ASME's button, low, pan and flat machine heads. Which types Fusion lists could not be confirmed (its API's `allFastenerTypes` lists them only in the running program). Counterbores for these are 1 mm (1/32 in) wider than the head, as the hardware library cuts them (Guess). A head with a washer under it: not in the tables |
| Cosmetic thread texture | Drawn as dashed lines (helix, and a circle at a tapped hole's mouth) |
| Depth to the tip instead of the shoulder | FreeCAD measures to the shoulder; Fusion's default to be confirmed with Luca |
| A hole that follows a **freeform** face (a loft, sweep, patch: Luca's square-to-hexagon loft) | Placed square to the face where clicked, once; it does not follow the face when earlier steps change it (cylinders, cones, spheres and tori do, through `HoleOnFace`). Luca, 2026-10-16: "call it a limitation and continue". The dialog says so when the face is freeform (`hole.on_freeform_face`, scenario `limits_notes` B) |

## Tests

- Scenarios (real clicks, keys, drags, menus; any Report-view error fails them):
  `Fission180Tests/gui/scenarios/hole.py` (Single Hole, arrows, types, references, edit,
  Cancel/Esc, undo/redo, timeline Delete), `hole_sketch.py` (From Sketch, flip),
  `hole_tapped.py` (tapped, modeled, clearance fits, ANSI, To a plane), `hole_thread.py`
  (cosmetic / modeled / partial / left-hand thread on a shaft), `hole_thread_inside.py` (hole on
  a curved face and dragging it along the face, inside thread from a selected hole wall),
  `hole_edges.py` (empty design, Ctrl+Z / Ctrl+Y inside the open dialog, a hole in a second
  body). Volumes hand-derived (`gui/hole_steps.py`).
- QA scenarios (trying to break it the way users do): `hole_qa.py` (paths 1-8: nothing
  picked, values before picks, Esc mid-pick, the Redo list, fast typing, 0 / negative
  values, arrows dragged far and through, the dot dragged off the part, three timeline edits
  with a person's double-click, other commands' keys, Ctrl+S, save / reopen / edit, a
  parameter in Depth), `hole_qa_part.py` (paths 9-15: a part of many steps, Press Pull after,
  an earlier Extrude edited, From Sketch with the sketch picked in the browser, the sketch
  edited, a hole inserted with the marker rolled back, a modeled thread following a taller
  boss), `hole_qa_thread.py` (T1-T7: nothing picked, values first, arrow far / back, timeline
  edits, inside thread on a hole, other keys, a parameter in Thread Length, Ctrl+S and
  reopen), `hole_qa_more.py` (paths 16-21: To following its face also after reopening, From
  Sketch for a beginner, H inside H, OK during a slow recompute, marking menu OK / Cancel,
  Suppress).
- Golden models `hole_*` and `thread_*` (ops `hole_at`, `hole_points`, `thread` in
  `fission180/ai/ops/hole_ops.py`; the same code as the dialogs). From the QA: `hole_to_face_follows`
  (To keeps the hole on its face after an edit), `hole_second_survives_first` (deleting the
  first of two holes leaves the second on its face), `thread_second_after_modeled` (a thread
  whose face an earlier thread split keeps working).
- Unit tests: `Fission180Tests/unit/test_thread_core.py` (sizes, groove, volumes, lengths).

## Value boxes and typing over the view (2026-10-13)

Every drag handle of this dialog has a value box beside it (`taskui.ValueBoxes`): it shows the
field's text with units, follows the handle, takes a value or formula (Enter = OK, a click away
keeps it), never covers a handle or another box, and goes with the dialog. A digit, minus or
decimal point typed with the mouse over the 3D view goes into the box of the handle last dragged
or hovered (else the main one), with its text selected (`taskui.TypeOverView`; FreeCAD's view
keys 0-6 no longer turn the view while the dialog is open). Which handle a digit goes to is
Fission 180's guess at Fusion's rule.

## Wave 7, the book parity report (branch `sf/book-modify`, 2026-11-11)

What Fusion does, checked again for the report's items (Autodesk = Autodesk's own pages or
staff, Forum = the Autodesk Community forum, Book = the report quoting *Mastering Autodesk
Fusion*, Guess = not confirmed):

| Behaviour | Source | Fission 180 now |
|---|---|---|
| The Thread tool offers "the closest standard thread in relation to the size of the circular face you selected" | Autodesk (tech tip "Threading Parts in Fusion 360") | The nearest nominal (major) diameter, for a shaft **and for a hole** (`thread_tables.closest`). The report was right that a 6 mm hole must be offered M6: until beta.4 a hole was matched by its tap drill (M7 for 6 mm), a guess of the first pass |
| "Fusion 360 will currently adjust the diameter of a threaded hole to the minor diameter of the thread" | Autodesk staff, forum "HOLE WITH THREADING OPTION" | A modeled thread gives the cylinder the thread's own size: a hole wider than the minor diameter is filled in to it, a narrower one bored up; a shaft is turned down or built up to the major diameter (`thread.parts`, `thread_core.removed_area`) |
| A chamfered rod: "you can drag the thread in the timeline to before the chamfer and you get a thread that runs through the chamfer" | Forum (several threads, 2016-2023) and Book (Geocache, Metric Bolt, Pizza Cutter) | Works: `timeline_ops.move` lets the Thread find its cylinder on its new step before, and the chamfer after a modeled thread is built through the thread (`fillet_robust.py`). Scenario `book_modify_thread_chamfer` |
| A chamfer on the edge of a modeled **threaded hole** fails in Fusion too; people reorder, or make the thread cosmetic first | Forum ("How to chamfer modeled threaded holes"); Book (Hot End: "no chamfer on threaded holes") | A blend of a hole's rim after its modeled thread is refused with the reason (the rim is the thread's own edge); the book's reorder works |
| Deleting a step before a Thread keeps the thread | Guess (Fusion keeps features on their faces) | The Thread's faces are always faces of the step before it; found again by place (`ThreadFeature.execute`) |
| Thread Type list has pipe threads | Forum (NPT added "after years"; ISO pipe = Whitworth form) | "ISO Pipe Threads" (G, ISO 228-1, parallel, 55 degrees) and "ANSI Taper Pipe Threads (NPT)" (ASME B1.20.1, cut on a cone of 1 in 16). The names of the two entries are a Guess |
| The thread type follows the design's units | Book (Fire Piston, Pizza Cutter: inch designs) / Guess for the exact rule | ANSI Unified in an inch / foot design, ISO metric otherwise; the last type used is remembered per unit system |
| A single Hole has no sketch row in the browser | Book ("Fusion hides it") | The hole's own sketch is not listed under Sketches (`browser_core`); edit the hole from the timeline |

Known gaps: a modeled taper thread's incomplete (vanishing) threads are cut as full threads
that run out on the pipe; the classes of a pipe thread (G A / B) are not modeled apart; the
a Hole's modeled thread is one face per turn and flank (FreeCAD's own Hole); see the
2026-12-18 row below.

## Wave 7, second builder (branch `sf/book-modify-b`, 2026-11-11)

| What | Fusion (source) | Fission 180 now |
|---|---|---|
| Offset Face / Press Pull on a modeled thread (the Geocache: -0.25 mm so the printed thread turns freely) | The thread's faces are picked and offset (**Book**: the report quoting the book's step) | A click on any face of the thread takes the Thread step: its faces all move together by the distance (`FaceOffset`: the crest and the root along the radius, the flanks apart), and it stays one step. The kernel cannot offset the swept faces one by one. Too far either way is refused with the reason in the dialog. `book_modifyb_thread_offset` (22 checks), golden `book_thread_face_offset` |
| The modeled thread's faces | 4 (two flanks, crest, root) (**Book**: the report) | **2026-12-18 (0.1.0-beta.4.5.1):** each flank, the root and (round 2, same day) the crest are ONE face (up to 24 turns; a longer thread gets a few, an M3 x 40 mm: 4 each): 4 faces, as in Fusion. How (`thread.py`, `_screw_groove` / `_join`): each side of the groove is a ruled surface between two helices (degree-11 B-splines fitted to 1e-9 of the radius), one surface per side; for the booleans it is cut into one face per turn starting on the cylinders' seam (faces of many turns made the booleans lose whole grooves, as measured before), and the faces of each surface are joined after the cut with `UnifySameDomain`, edges kept one turn long (FreeCAD's volume integration samples an edge at 61 points at most: 13 % off on an edge of 40 turns). The crest is the turned cylinder cut by its seam once a turn; FreeCAD joins those pieces only with their edges, which brings the wrong volumes back, so each piece is put on a ruled surface between the helices where the crest meets the flanks (exactly on the cylinder, the same edges: `_onto_bands`, `replaceShape`) and joined like the flanks. (Cutting the crest with a second screwed solid also gave one face, exact, but took 3 s: B-spline against B-spline intersections.) OpenCASCADE's check of booleans (`shape.check(True)`) runs for minutes on a joined face (its self-intersection test), so Fission 180 calls `thread.bop_check` (check(False) on a one-face thread). `thread.parts` keeps what it built, and a chamfer after the thread reuses the Thread step's tool (a copy, each face on its own surface): the book's drag of the thread before its chamfer 2.3 s headless (was 3.1 s; 10 to 25 s in the book run). Volumes match the old build and the ISO 68-1 formula within 2e-5 (16 sizes / standards, both hands, inside and outside, taper). Threads saved before keep one face per turn (`OneFacePerSide` off) so later steps find their faces; a Hole's modeled thread is FreeCAD's own Hole (C++) and still has one face per turn (the core change is written up in known-issues.md). `Fission180Tests/headless/thread_faces_check.py` (93 checks) |


## Wave 7, second pass (branch `sf/book-modify-c`, 2026-11-11)

| Behaviour | Source | Fission 180 now |
|---|---|---|
| The Hole dialog starts with the last hole's settings | Fusion (kept since the first pass) | Kept. With Tapped + Modeled remembered, a Hole step of several holes cut every thread again at each click and key (the report's "~60 s" for five holes From Sketch): now more than one modeled thread is previewed as the drilled holes, the dialog says "The 5 threads are modeled when you press OK", and OK cuts them once (Guess: what Fusion's preview shows for modeled threads was not found) |
| A Simple hole of a typed diameter made Tapped | Fission 180's own (in Fusion the thread size is picked and the diameter follows) | The diameter stays as the tap drill: 5 mm gives M6x1 (`hole_tables.size_for_drill`). The Thread tool's rule (the nominal size nearest to the picked face: Autodesk) is its own function again |
| The hole's dot dragged | G | A drag lands on clean values: the smallest clean step of the design's unit that is at least two pixels on the screen (0.5 mm in a fitted view of a small part); typed values are taken as typed. FreeCAD's value box still shows a length below 0.1 mm in micrometres (the box is `taskui.DistanceField`: params / shell) |

Scenarios: `book_modifyc_hole_sketch` (58 checks), `book_modifyc_hole_drag` (27).

## Pipe threads cut for real (G-46, branch `parity/modify`, 2026-12-22)

**Forum** ("Hole tool NPT thread missing modeled option", "Modeled NPT tapped threads", "NPT threads to
.stl"): Fusion's Taper Tapped hole has no Modeled box, its pipe threads are a picture only, and people
ask for real ones. Fission 180 has the box: ticked, FreeCAD's Hole cuts the thread along a helix that
tapers 1 in 16 with the hole (`hole._model_taper`), one step, read back and edited like the rest.
NPT: the groove's 60 degree form has a flat of P/8 where the standard has less, so it is laid by its
pitch diameter (`TaperThread.crest`): 1/8 NPT 10.10 mm across at the opening, 0.07 mm on each side
short of the basic form's 10.24. BSPT: the Whitworth form at the gauge diameter. FreeCAD sets a drill of its own
whenever the hole's properties are read back (opening, Undo, Cancel): `hole_heads` puts the standard's
back before anything is computed. The rim takes a chamfer or fillet as a straight tapped hole's does.
Checks: `modify_parity_check.py` case pipe, scenario `hole_pipe_modeled`.

## Room for printed threads (branch `next/thread-fit`, 2026-12-22)

Two blind readers made an M64x4 jar lid through the AI connector. The pull of its four thread faces ran
for more than a quarter of an hour; the looser fit, the angle at which the lid screws on and the
way up to print it were hard or impossible to find.

| What | Source | Fission 180 now |
|---|---|---|
| Offset Face / Press Pull on the faces of a modeled thread: all four, or only some (the flanks, the flanks and the crest...) | **Web**, read as search summaries only: the usual way to give a printed thread room is to press-pull its faces by a tenth or two | The Thread step makes its thread again with those sides moved (`thread_pull.py`, `thread_core.moved_profile`); no boolean of two nearly equal helicoids, no step of its own. The window's box **Thread Faces** says which sides move. Inside and outside, M6 to M64x4, UNC, both hands, part length, after a chamfer, a slot or a Move. Where flanks meet before the crest is reached, the thread ends there in an edge |
| How much | **Web**, read as search summaries only: Formlabs (by All3DP) 0.1 to 0.2 mm a side; Sovol 0.10 to 0.20 mm with a 0.4 mm nozzle; an Autodesk forum user 0.13 to 0.25 mm | Told as a starting value: 0.1 on both parts, or 0.2 on one |
| The rim chamfered after the modeled thread | **Forum**: fails in Fusion | Works, and the crest stays one sound face (a slot cut after such a chamfer took nothing away: `thread.tidied`) |
| A pull the kernel does not come back from (an imported thread, a free-form face of very many points) | - | Done by a second program with a time limit of 60 s and a Cancel (`kernel_limit.py`); then a plain refusal. A tapped hole's own thread is refused at once, with what to do |
| Interference of two threads | - | OpenCASCADE says "nothing" for some that reach into each other: checked by the threads' own profiles (`thread_mate.py`) or along rays (`overlap_rays.py`) |
| AI: `thread` {"clearance": 0.2} | - | The same `FaceOffset`, the other way round; takes a parameter. The answer gives the diameters cut and the play on each flank |
| AI: does it screw on | - | `interference` of the two bodies answers in one call: play, the turn at which they mesh (with the `move_copy` for it), and what else overlaps there |
| AI: `check_print` | - | A thread's flanks (60 degrees from upright, a millimetre or two out) print upright and are no reason to turn the part over |

Not done: taper threads are left out of the fit check. Checks: `thread_pull_check.py`,
`thread_mate_check.py`, scenarios `thread_fit_clicks`, `book_modifyb_thread_offset`.

## A thread of no standard (2026-12-24)

| What | Source | Fission 180 now |
|---|---|---|
| Thread Type "Custom" in the Thread dialog: Pitch, and Groove Depth, Groove Angle and Root Width (0 = as on a metric thread of that pitch) | - (Fusion adds its own thread tables as files) | A Thread step like any other, modeled or cosmetic; all four take formulas. Turns that would touch each other are refused with the reason. Made for the threads of Partdown files, which name their groove in numbers |
