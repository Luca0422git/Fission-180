# Hunt report: Manufacture (branch hunt/manufacture)

Hunter: the 2026-12-21 bug hunt, area **manufacture** (setups and stock, tool libraries, every
operation, heights, passes, leads, Simulate, NC programs, post processing; plain reasons for
wrong picks and impossible values; toolpaths must never cut into the part).

How it was hunted: a test plate with a pocket, a through hole, a blind hole, a dish and a boss
standing 6 mm over the plate (so the plate's top lies under stock), every operation made with
sample tools and their defaults, then simulated and compared with the part column by column (the
same comparison as the AI's `cam_simulate`: rapid moves into the stock, shank or holder hits,
cuts into the part). Then every number field of every operation fed zero, negative, huge, NaN
and text values.

## Bugs found and fixed

### 1. Drill: rapid move into the stock over a low hole
- **Reproduce:** a part whose holes start lower than its top (a boss on a plate, holes in a pocket
  floor). New setup with the default stock, Drill the holes. Simulate: "rapid move into the stock".
- **Why:** the drilling cycle starts at the Feed Height (hole top + 5 mm); with 7 mm of stock over
  the hole, that is inside the stock, and a cycle goes down to it (and from hole to hole) at rapid
  speed. FreeCAD's Tapping also rapids to 3 mm over the hole whatever its heights.
- **Fix:** the cycle (and FreeCAD's safe height) starts just over the stock's top when the Feed
  Height is inside it, never above the Retract Height (`manufacture_core.drill_start`); Tapping's
  rapid is lifted (`manufacture_core.lift_rapids`). The operation says why ("The Feed Height ... is
  inside the stock ... Face the stock first and lower the Feed Height to drill faster"). A second
  warning when the drill goes deeper into material than its flutes (Drill was left out of that
  check before).
- Commit: 30a5047b (with 2-5).

### 2. 2D Chamfer three times too wide
- **Reproduce:** 2D Chamfer on a pocket's top edge with a 90 degree chamfer mill (Taper angle 45),
  Chamfer Width 0.5. The tool went 1.7 mm under the edge instead of 1.0, 0.2 mm from the wall
  instead of 0.5: a 1.5 mm chamfer.
- **Why:** Fission 180 (like Fusion) keeps a chamfer mill's angle as one side's angle from the
  axis; FreeCAD's 2D Chamfer (Deburr) reads `CuttingEdgeAngle` as the whole angle between the
  sides. It was given 45 for a 90 degree mill.
- **Fix:** the whole angle (2 x taper) goes to FreeCAD (`manufacture_core.to_fctb`). Own tool files
  still read back the same (they carry the whole tool). Old 2D Chamfer toolpaths show out of date.

### 3. 2D Chamfer of a pocket's floor cut 8 mm into the walls
- **Reproduce:** 2D Chamfer, pick the pocket's floor face. The chamfer followed the floor's edges
  at the floor's depth: those edges are inside corners (the floor meets the walls).
- **Fix:** refused with why: "2D Chamfer cannot follow the edges of Face15: that is an inside
  corner (where a floor meets a wall) ... Pick the top edge of the pocket or the outside edge you
  want chamfered" (`manufacture._check_chamfer_edges`). Picking the plate's top face with a boss
  on it is refused the same way (the boss's foot is an inside corner).

### 4. Drill or spot drill wider than the hole
- **Reproduce:** Drill the 6 and 8 mm holes with a 10 mm spot drill (or a 7 mm drill) and the
  default heights. Simulate: both holes made 10 mm wide all the way down (a 15 mm deep cut into
  the part).
- **Fix:** a drill wider than a hole is refused ("The drill (7 mm) is wider than the 6 mm hole: it
  would make the hole 7 mm wide"); a spot drill wider than the hole is refused only when it goes
  past its point (which would cut the hole to its full width), with how deep to set the Bottom
  Height instead. Taps are left alone (a tap is wider than its drilled hole by design).

### 5. Simulate replayed an old toolpath (and the intermittent CI failure of workspace_tools)
- **Reproduce (CI, intermittent):** `Fission180Tests/headless/workspace_tools.py`: Setup2 "From
  preceding setup" was sometimes 104 x 64 x **11** mm instead of 10.
- **Why:** Simulate kept each operation's moves by (the second its toolpath was made, the length of
  its text). Face1 was simulated, the stock's top raised from 1 to 2 mm and Face1 made again: the
  new toolpath differs only in its Z (same length). On a fast machine, all within one second, the
  old 1 mm facing was replayed, so the next setup started from 11 mm. The same happened to a new
  operation given a deleted one's name within the same second, and to a quick edit in the window.
- **Fix:** the moves are kept by the toolpath's text itself (`manufacture.segments`).
- The check pins Manufacture's clock and repeats it: 104 x 64 x 11 on the old code, 10 on the new.

### 6. Impossible numbers taken silently, or Python errors
- **Reproduce:** Ramp Angle 0 (became 2 degrees), Pecking Depth -1 (a 0.05 mm peck: thousands of
  pecks), Bore Pitch 0 (a 0.05 mm helix), Tolerance 0 (became 0.01), Optimal Load 0, Chamfer
  Width 0, finishing passes -1, Pass Extension -2: no word. Text, NaN or a list in a number field
  (an AI's JSON or an old file) raised ValueError / TypeError deep in the plan; a tool number of
  infinity raised OverflowError.
- **Fix:** each is refused with the field's name, only for the operations that use it
  (`manufacture_core.value_problems`); number fields are checked when the options are read
  (`manufacture_core._numbers_of`).
- Commit: a033ba9a.

### 7. A setup turned over cut through the part to reach the other side
- **Reproduce:** a second setup with Flip Z (machining the underside). Drill the blind hole (it
  opens on the top): the drill went 20 mm through solid material to reach it. 2D Pocket (or 2D
  Adaptive, Pocket Clearing, Face) of the pocket's floor, seen from below: 12 mm through the part.
- **Fix:** refused with why and what to do ("opens on the other side of the part ... Machine it in
  a setup from that side"; "faces away from the tool"). Same Diameter leaves such holes out.
- Commit: 0f26ddd1.

### 8. Tool Library import of odd files said nothing; names lost their letters
- **Reproduce:** Tool Library > Import a .fctl whose entries are not tools, an exported library
  with something else in its tool list, or a tool bit whose parameters are a list: nothing happened
  (an AttributeError went only to the log). New Library "Fräsen für Alu" became "Frsen fr Alu"; a
  Japanese name was refused, and so was importing a file named in Japanese.
- **Fix:** a plain reason ("... holds no tool Fission 180 can read"); letters of every language
  are kept in library names, only what a file name cannot hold is taken out.
- Commit: df7a1871.

### 9. Grbl and Marlin programs never stopped for a tool change
- **Reproduce:** Face with a 50 mm face mill (T1), 2D Pocket with a 6 mm mill (T2), Post Process
  with Grbl. The tool change is only the comment "( M6 T2 )": the machine goes straight on and
  plunges the face mill into the 25 x 20 mm pocket.
- **Fix:** each change after the first is "M5", "(Tool change: put in T2 6 mm flat end mill, then
  Cycle Start)", "M0"; the post's own M3 then starts the spindle again (Grbl and Marlin only:
  Smoothieware writes M6 and RepRapFirmware T2, which run the machine's own macros).
- Commit: 7d43dc35.

### 10. Marlin or RepRapFirmware in inches ended Fission 180
- **Reproduce:** Post Process with Marlin (or RepRapFirmware), Unit Inches, as the AI tools post
  (in Fission 180's own process). FreeCAD's post does not know `--inches`, prints its usage and
  raises SystemExit, which ends the program.
- **Fix:** inches refused with why for those two posts (Post Process and NC Program); the engine
  turns a post that exits into an error message.
- Commit: 7d43dc35. Also there: two cutters with one number and the same name are told apart by
  what differs ("flute length 18 mm" / "30 mm") instead of "the 6 mm flat end mill and the 6 mm flat
  end mill".

### 11. Parallel cut up to 0.1 mm into a sharp rim
- **Reproduce:** a plate with a dish, Parallel with a 6 mm flat or bull nose mill (0 or 45
  degrees). Simulate against the part: 4 to 12 spots up to 0.1 mm deep on the dish's rim.
- **Why:** the drop cutter's heights were found every d / 6 (1 mm) and cut straight between: where
  the mill drops over a convex edge, the straight line cuts the corner.
- **Fix:** every d / 12, at most 0.5 mm (`manufacture_core.parallel_sample`); generating took the
  same time on the test part. Old Parallel toolpaths show out of date.
- Commit: 63901d62.

### 12. "Nothing is selected" after a design change took the picks away
- **Reproduce:** 2D Pocket on a floor, then change the design so that face is gone; Generate:
  "Nothing is selected: click a face", though the person had picked one.
- **Fix:** "What was picked for this operation is gone (the design changed): pick again on the
  Geometry tab". For hole operations the "N of the picks are gone" warning was overwritten; kept now.
- Commit: 15e84d54.

### 13. The window's Simulate never said when the tool cut into the part
- **Reproduce:** a Slot along a pocket floor's edges (half the tool in the walls), Simulate, To End:
  "No rapid move went into the stock, and no shoulder, shaft or holder did." Only the AI's
  Simulate compared the result with the part.
- **Fix:** at the end of a simulation the player compares the stock with the part once (the AI's
  comparison, now shared: `manufacture.part_heights` / `compare_with_part`) and says "The tool cut
  into the part: up to 5 mm deep over 25.7 mm2, the deepest at (...). Check the operations' picks,
  heights and stock to leave" (2D Chamfer, Trace and Engrave cut edges on purpose: it says so), or
  that nothing was cut into the part. The player grows with its message (the safety note under it
  was cut off). About 0.4 s once, at the end.
- Commit: d3f27c5d. New GUI scenario `cam_sim_part_check`.

### 14. Slot followed only its first two picks
- **Reproduce:** Slot with the four top edges of a pocket: one diagonal cut across its corner.
- **Why:** FreeCAD's Slot reads only the first two picks (one: along it; two: from the middle of one
  to the other) and drops the rest.
- **Fix:** each pick is its own slot, along it. Old Slot toolpaths show out of date.
- Commits: f890e50d, 66782733.

### 15. 2D Contour: FreeCAD's error for one edge; Machine the Other Side into the part
- **Reproduce:** 2D Contour on one edge of the outline: "Profile.ERROR: Check edge selection and
  Final Depth requirements for profiling open edge(s)". 2D Contour of the outline (or a hole) with
  Machine the Other Side ticked: a 20 mm deep cut all round the part, no word.
- **Fix:** the first says FreeCAD follows an open edge only down from it, and what to do (a lower
  Bottom Height, or the whole loop); with the Bottom 2 mm lower it is cut on the waste side. The
  second is refused with why (Fission 180 finds the waste side from the solid).
- Commit: 65f3cce2.

## Tests added
- `Fission180Tests/unit/test_manufacture_hunt.py` (no FreeCAD): the chamfer angle, the drill's
  start height (cycle, safe height, tapping), Tapping's lifted rapid, the impossible numbers.
  7 of its first 8 tests failed on the code before the fixes.
  Later: tool-number clashes of one name, metric-only posts, the tool-change stops (16 tests).
- `Fission180Tests/headless/manufacture_hunt_check.py`, run by
  `Fission180Tests/unit/test_manufacture_hunt_freecad.py` (real FreeCAD 1.1.4, no window): 53
  checks: every bug above made, simulated and compared with the part. Run on the old code (the
  fix taken out): the stale-moves, preceding-setup and dish-rim checks fail.
- `Fission180Tests/gui/scenarios/book_cam_program.py`: its Grbl program now has one named tool and
  two tool-change stops (was: three "M6 T" comments).

## Suites run
- `manufacture_hunt_check`: hunt check done 53, no BAD.
- GUI scenarios (xvfb): ai_workspace_manufacture 45, book_cam_book_projects 69, book_cam_feeds 77,
  book_cam_operations 88, book_cam_orientation 35, book_cam_refusals 50, book_cam_setup 62,
  cam_contour_tabs_comp 41, replay_manufacture 97: PASS; book_cam_program failed on its old count
  of "M6 T" (see above), updated: PASS 106 (with book_cam_refusals 50 and book_cam_operations 88
  again on the final code).
- `check_waits.py`: 0 fixed waits. `parity.py --check` and `make_ai_docs.py --check`: up to date.
- Every post (9) in mm and inches on a 5-tool program: read back clean by the checker (Centroid,
  Marlin, RRF: "no end word" note, as before).
- `manufacture_leads_check` (the existing Manufacture check): leads check done 220, no BAD.
- Unit tests for manufacture / cam / workspace (`pytest -k "manufacture or cam or workspace"`):
  245 passed, 6 skipped.
- The full unit suite (`run_tests.sh --only unit`) ran 5,344 tests OK before the run's 30-minute
  limit in this sandbox stopped it; its only failure was the new check's own case count (fixed).
- Final round, on the last code (nothing edited while each ran):
  - headless AI tools (`Fission180Tests/headless/runner.py`, a clean profile): 1099 calls,
    0 failed, 224 tools called, 0 missing (its workspace_tools includes the parent session's
    intermittent Setup2 "104 x 64 x 10").
  - documentation examples (`docs_runner.py`): 259 items, 0 failed. The `cam_post` example was
    recorded again (FISSION180_DOCS_RECORD=1): its Grbl program is 108 lines, not 106 (the
    tool-change stop), then `make_ai_docs.py`.
  - GUI scenarios: ai_workspace_manufacture 45, book_cam_book_projects 69, book_cam_feeds 77,
    book_cam_operations 88, book_cam_orientation 35, book_cam_program 106, book_cam_refusals 50,
    book_cam_setup 62, cam_contour_tabs_comp 41, cam_sim_part_check 7, replay_manufacture 97:
    all PASS.
  - Not run here: the whole unit suite to its end (over this sandbox's 30-minute limit for one
    background command; 5,344 tests passed before the stop in the first round) and the GUI
    scenarios outside Manufacture: CI runs them.

## Still open
- Operations on a part whose top is lower than the stock (a boss, a stepped part) still go through
  the raw stock above with their shank when nothing faced it first: Simulate reports the shank
  hits, as Fusion's does. Not changed: facing first is the user's choice.
- 2D Contour of the whole outline with a tool whose flutes are shorter than the part: warned
  ("The cut is 27 mm deep but the tool's flutes are 18 mm long"), Simulate reports the hits.
- FreeCAD's chamfer tool files (the 45 Deg. Chamfer in FreeCAD's library) are read with their
  `CuttingEdgeAngle` as the side's angle; FreeCAD's own 2D Chamfer reads it as the whole angle.
  Which FreeCAD means is not settled in FreeCAD itself; left as it was.

- Smoothieware (M6 T2) and RepRapFirmware (T2) tool changes run the machine's own macros; not
  changed. Centroid's, Marlin's and RRF's programs have no end word (M2 / M30): the checker notes it.
- Tool changes stop at the Clearance Height (15 mm over the part by default); a person may want to
  raise it to change a tool by hand.

- Trace and Engrave cut 0.5 to 1 mm under the picked edge by design (their default Bottom Height
  is the selection minus 1 / 0.5 mm): on a model's edge that cuts the part. Documented behaviour,
  not changed; Simulate now says so when it happens.
- 2D Contour of a loop whose edges do not make a clean wire (5 edges at a pocket's floor where a
  dish touches it) fails with "FreeCAD's CAM could not compute it" (FreeCAD: "Failed to create face
  from wire"). Picked by a click, the loop is chained correctly; only an odd hand-made pick list
  gets here.

## CHANGELOG lines
- Manufacture Drill: holes lower than the part's top (under stock) are drilled from over the stock,
  no longer with a rapid move into material; Tapping too. A warning says why, and when the drill is
  shorter than the material it goes through.
- Manufacture 2D Chamfer: the chamfer is the width you asked for (a 90 degree chamfer mill was cut
  as a 45 degree one: three times too wide); picking a pocket's floor is refused with why instead
  of cutting into the walls.
- Manufacture Drill: a drill wider than the hole, or a spot drill sent past its point, is refused
  with why instead of making the hole wider.
- Manufacture Simulate: always shows the newest toolpath (a toolpath made again within a second
  showed the old one; "From preceding setup" could start from the wrong stock).
- Manufacture: impossible numbers (a ramp angle of 0, a negative peck depth, a pitch of 0, a
  tolerance of 0 ...) get a plain reason instead of being changed without a word.
- Manufacture: a setup turned over refuses a blind hole or a pocket floor that opens on the other
  side, instead of cutting through the part to reach it.
- Manufacture Tool Library: importing a file that is not quite a tool library says why; library
  names keep accented and non-English letters.
- Manufacture Post Process: Grbl and Marlin programs stop for each tool change (before, the machine
  went on with the old tool); Marlin and RepRapFirmware in inches are refused with why (before,
  posting from the AI closed Fission 180).
- Manufacture Parallel: no longer cuts a little into sharp rims (a dish's edge).
- Manufacture: after a design change takes the picked faces away, Generate says so ("pick again")
  instead of "Nothing is selected".

- Manufacture Simulate: the player says when a toolpath cut into the part, how deep and where.
- Manufacture Slot: follows every picked edge (it followed only the first two).
- Manufacture 2D Contour: one edge alone gets a plain reason and what to do; Machine the Other Side
  on the part's outline is refused instead of cutting into the part.
