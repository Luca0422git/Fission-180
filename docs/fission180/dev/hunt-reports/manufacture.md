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

## Tests added
- `Fission180Tests/unit/test_manufacture_hunt.py` (no FreeCAD): the chamfer angle, the drill's
  start height (cycle, safe height, tapping), Tapping's lifted rapid, the impossible numbers.
  7 of its first 8 tests failed on the code before the fixes.
- `Fission180Tests/headless/manufacture_hunt_check.py`, run by
  `Fission180Tests/unit/test_manufacture_hunt_freecad.py` (real FreeCAD 1.1.4, no window): 22
  checks: every bug above made, simulated and compared with the part; the stale-moves checks and
  the preceding-setup check fail on the old code.

## Suites run
- `manufacture_hunt_check`: hunt check done 22, no BAD.
- `manufacture_leads_check` (the existing Manufacture check): leads check done 220, no BAD.
- Unit tests for manufacture / cam (`pytest -k "manufacture or cam"`): 179 passed, 6 skipped.
- The full unit suite (`run_tests.sh --only unit`) ran 5,344 tests OK before the run's 30-minute
  limit in this sandbox stopped it; its only failure was the new check's own case count (fixed).
- Headless AI tools and documentation examples: see the end of this file.

## Still open
- Operations on a part whose top is lower than the stock (a boss, a stepped part) still go through
  the raw stock above with their shank when nothing faced it first: Simulate reports the shank
  hits, as Fusion's does. Not changed: facing first is the user's choice.
- 2D Contour of the whole outline with a tool whose flutes are shorter than the part: warned
  ("The cut is 27 mm deep but the tool's flutes are 18 mm long"), Simulate reports the hits.
- FreeCAD's chamfer tool files (the 45 Deg. Chamfer in FreeCAD's library) are read with their
  `CuttingEdgeAngle` as the side's angle; FreeCAD's own 2D Chamfer reads it as the whole angle.
  Which FreeCAD means is not settled in FreeCAD itself; left as it was.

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
