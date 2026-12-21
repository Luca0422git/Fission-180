# Performance (hunt of 2026-12-21, branch `hunt/performance`)

Measured first, then fixed what a person waits for the longest. The big design: a plate of 1,716
faces (280 hexagon holes, bosses), a body of 121 steps and a component (`perf_big_model`). The big
sketch: 320 curves with 512 constraints. The AI's big part: 320 holes and 192 bosses, all rounded
and bevelled (`ai_speed_bench`, design brep). Machine: 4 cores, no graphics card.

## Times before and after

One FreeCAD at a time, nothing else running, each measured once (so differences under about 15 %
say nothing). Before: `develop` at `20ace318`; after: this branch before the last merge.

| Big part (1,716 faces) | before | after |
|---|---:|---:|
| Unstitch, a face selected | stopped after 4 min | 7.2 s |
| Shell, a face selected (refused in the end) | stopped after 4 min | 22 s |
| Fillet, a face selected: open / Cancel | 27.1 / 3.3 s | 15.3 / 1.8 s |
| Press Pull: open / Cancel | 6.8 / 3.2 s | 5.6 / 1.9 s |
| Hole: open / Cancel | 7.7 / 3.2 s | 6.0 / 1.8 s |
| Text on a face: open / Cancel | 4.2 / 3.4 s | 3.3 / 2.3 s |
| Create Sketch on the face / finish | 3.9 / 3.1 s | 3.2 / 2.3 s |
| Gear / Box (the snap points known already) | 1.1 / 1.0 s | 0.3 / 0.8 s |
| Closing a dialog that changed nothing | 0.3-0.4 s | 0.1-0.2 s |
| Appearance (the same on any design) | 3.8 s | 0.4 s |
| Opening the design | 7.5 s | 6.8 s |
| Changing the first step: plate / 121 steps | 12.0 / 9.9 s | 11.2 / 9.0 s (the kernel) |

| Sketch of 320 curves | before | after |
|---|---:|---:|
| Placing a dimension | 1.08 s | 0.45 s |
| A circle's second click | 0.97 s | 0.46 s |
| A line's clicks | 1.15-1.28 s | 0.69-1.04 s |
| Letting go of a dragged corner | 0.79 s | 0.14 s |
| Delete a line | 1.63 s | 1.30 s |
| Finish Sketch | 1.75 s | 1.10 s |
| Extrude: the dialog | 3.2 s | 1.1 s |
| Ten sketches opened and finished: menus left behind | 580 | the 20 small lists |

| AI tools, 320 holes and 192 bosses (other tests ran beside it, both times) | before | after |
|---|---:|---:|
| edit_step on the first step | 89 s | 52 s |
| chamfer of 320 hole rims | 102 s | 52 s |
| fillet of 192 boss feet | 51 s | 27 s |
| fillet of 320 hole rims | 34 s | 16 s |

All 86 AI answers are the same as before, word for word (their first 300 characters).

Not faster: turning, zooming and hovering (the drawing), save, Undo / Redo of the big part, the
first click on a face of a changed part, idle work, start-up (4 s here, not looked into further).

## Fixed

1. **Unstitch froze Fission 180** (over 4 minutes, stopped by hand) when a face of a part with
   1,700 faces was selected. To reproduce: select a face of such a part, SURFACE > MODIFY >
   Unstitch. Causes, one behind the other: for each edge OpenCASCADE mapped the whole part again and
   the answer was compared with every face; every picked face was measured against every face; then
   each of the 1,716 faces became a body of its own just for the preview. Now the faces of each
   edge are read once, and more than 150 faces are made only on OK (the dialog says so and how to
   take single faces). `f51df2b7`; checks: headless `big_part_speed_check` (joined), scenario
   `big_part_dialogs` A, B.
2. **Shell froze for minutes on such a part.** Whether a corner is an inside corner was found by
   measuring the distance of a probe point to a face with 1,100 edges, thousands of times. The
   direction in which the edge runs in its face tells it. (Old and new agreed on 2,671 of 2,740
   corners; the 69 others are on a narrow thread, where 24 sample points of the solid showed the
   old answer wrong and the new one right.) The part with its faces' places baked in is made once,
   not four times. `f51df2b7`; check: `big_part_speed_check` (corners).
3. **After an edit of an early step, a part with many rounds took minutes**: every picked edge was
   compared with every edge of the new part, twice over (`refind`, `follow`). Now they are looked up
   by place. Same answers in 8,748 comparisons with the old code. `deeb6e36`; check:
   `big_part_speed_check` (found again).
4. **Fillet and Chamfer of many edges**: whether there is room on the face beside each edge was
   measured against a face with 320 holes, six times for each (26 s before the kernel began). Same
   answers in 2,940 comparisons. The dialog also checked the same solid twice (5 s each).
   `deeb6e36`, `f51df2b7`; checks: `big_part_speed_check` (landing, twins, around).
5. **Each sketch opened and finished kept 58 menus and 3.5 MB for the rest of the day**, and each
   one made the next slower. FreeCAD makes a new menu bar at every workbench switch and never
   deletes the old menus. Fission 180 now deletes them (`menu_leftovers.py`), except an add-on's own
   and the workbench lists, which FreeCAD keeps bare pointers to (deleting those could crash it
   later). `5833f1ef`; scenario `sketch_menus_let_go` (before: 580 menus after ten sketches).
6. **Appearance opened after 3 s on any design**: it painted all 200 pictures of the library
   first. Each is painted when it is first seen. `deeb6e36`; scenario `big_part_dialogs` C.
7. **Every click in a sketch of 320 curves took about a second**: the 90 degree marks compared
   every level line with every upright one, and every closed area was meshed again after each
   change. `f51df2b7`; checks: `test_sketch_right_angles` (the same marks on 150 random sketches),
   `big_part_speed_check` (areas).
8. **Extrude of a sketch with 130 areas opened after 4 s**: 441 points of each area were tested to
   find one inside it. `f51df2b7`; check: `big_part_speed_check` (areas).
9. **Opening a big design, every change of it and every dialog closed**: the hidden seam lines were
   worked out for all 69 steps when a design opened (only what shows is needed), twice for each
   change (the body and its last step are one shape), and each object's drawing was looked for
   again after every change (0.2 s). `f51df2b7`; check: `big_part_speed_check` (seams), scenarios
   `seam_lines`, `seam_point_picks`.
10. **A click on a face, Create Sketch, Box, Gear...** read all corners, boxes or snap points of the
    part each time; they are remembered while the part does not change. `f51df2b7`, `deeb6e36`;
    scenario `big_part_dialogs` D.
11. The analyses (Zebra, Draft...) mesh flat faces with less work. `5833f1ef`.
12. **Project (P) on a face with hundreds of edges**: every edge was looked for among all edges of
    the part and measured against every edge the sketch had. Found by reading the code; the old
    way was not timed on the big part. `a8eac4f0`; check: `big_part_speed_check` (project).
13. `perf_big_model` writes `perf-big-report.json` after each measurement (`complete` is false in it
    until the end), as asked. `496b7b5c`.

## Found, not fixed

- **The kernel's own time** is most of what is left on parts this big: recomputing the plate or the
  121 steps after an edit (12 s and 11 s), a hole in the plate (4 s), OpenCASCADE's validity check
  (5 s, of which 4 s for the one face with 1,684 edges; its parallel mode did not help), Shell where
  it refuses in the end. While opening a file, half of FreeCAD's part goes into composing nested
  placements (`TopLoc_Location`). Needs C++, so a full build at least.
- **Stop asking 25 times a second** (idle): the suspects from the earlier hunter are fine. `home_ui`'s
  50 ms timer runs only while Home loads, `ai/chat_ui`'s only while an answer is on its way,
  `ai/bridge`'s only with "Allow AI apps" on; `pickpanel`, `properties_readout_ui` and `surface_pick`
  are single shots. What repeats is the ViewCube (40 ms) and the Tasks panel check (150 ms). All of
  Fission 180 idle: about 21 ms of work a second in a small design, 36 with the big one. Making
  them event-driven has known traps (`quest-native/efficiency/idle.md`, E2-02 and E2-05): not
  worth the risk in a patch.
- Boundary Fill on the big part (7 s) and Accessibility Analysis (13 s): the work itself.
- The browser and the timeline read the design again every 5 s "just in case" (25 ms each on the big
  design): left, it catches changes FreeCAD does not announce.

## Not reproduced

- `fillet_live` failed once ("chamfer drag: no exact rebuild between the moves") while four other
  FreeCADs ran beside it, and passed on every other run. The check looks for a pause in the
  drag, and a busy machine makes one.
- Dialogs leaving memory behind: 25 rounds each of Extrude, Fillet, Box, Hole, edit + Undo + Redo and
  close + open kept 0.1 to 0.3 MB a round and got no slower.

## Tests run

On the branch merged with `develop` (`c94bd2ff`, the same files as `develop` then):

- GUI scenarios around the changes: 12 of 12 passed (`last-a`: "all passed").
- Unit tests that start FreeCAD: 157 of 157 files passed.
- The other unit tests: `Ran 6986 tests in 367.489s`, `FAILED (errors=2, skipped=381)`. The two errors
  are `test_pc_pivy` in the frozen copy the tests ran on, which lacks the build files it reads; in
  the repository it passes. (The skipped ones are mostly those that start FreeCAD, run above.)

On the merge before that (`b30030fe`):

- GUI scenarios: 32 of 32 passed (two runs of 16, both "all passed").
- `golden summary: {'pass': 720, 'xfail': 2}`; `headless summary: 1102 calls, 0 failed`;
  `agent summary: 81 checks, 0 failed`; `rebuild summary: 6 parts, 177 checks, 0 failed`;
  `recognize summary: 71 parts, 0 failed`.
- `docs summary: 259 items, 8 failed`: recorded answers in the AI docs that other hunts changed. The
  same 8 fail on `develop` without this branch's changes. They need recording again.
- Three unit test files failed: `test_shape_id_freecad` (this branch's: it called a helper that is
  gone; it now asks for the seams themselves, `71611089`), `test_insert_damaged_freecad` (failed on
  `develop` too; passes since the last merge) and `test_presspull_complex_freecad` (0.94 s where 0.9 s
  is allowed, with four FreeCADs running; alone it passes, 64 s against 67 s on `develop`).
- The AI speed bench (design brep only): `86 calls, 0 unexpected`, on the branch before the merges.

Not run: the whole scenario suite, and the bench's other two designs (relic, assembly).

## Change list

- Unstitch and Shell no longer freeze on parts with a thousand faces and more.
- Changing an early step of a part with hundreds of rounded edges takes about 40 % less time.
- Rounding or bevelling hundreds of edges at once takes half the time.
- Sketches with hundreds of lines react faster to clicks, dimensions and drags, often twice as fast.
- Extrude opens three times as fast on a sketch with many areas.
- Appearance opens at once.
- Fission 180 no longer gets slower and bigger with every sketch you open and finish.
- In parts with many faces, dialogs such as Fillet, Hole and Press Pull open and close faster.
- Project (P) on a face with hundreds of edges no longer takes minutes.
