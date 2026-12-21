# Hunt report: sketch profiles (finding, showing and picking a sketch's areas), 2026-12-21

Taken over from an earlier hunter's untested work in progress; everything it claimed was checked
again, two of its changes were corrected, and every fix below has a check that failed first.
New modules and checks: `fission180/sketch_open_ends.py`, headless `sketch_profiles_check`
(215 checks) and `whole_note_check` (24), scenarios `sketch_open_outline` and
`sketch_area_follow`, a new case "cut" in `sketch_area_id_check`.

## Fixed

1. **A line drawn across an extruded area could make most of the extrude vanish, silently.**
   Extrude a circle, edit the sketch, draw four lines that cross in it: 500 mm3 of 6283 were
   left, without a word. The same when one line crossed two picked areas next to each other, or
   when a line was drawn and a circle moved in the same edit. Cause: the pieces were guessed from
   the curves around them and had to add up to the old area; a neighbour's piece spoiled the sum,
   and then only one piece was kept. Now the area is found in the sketch *without the curves drawn
   since* (each note keeps the newest curve's number), and what lies in it is kept. A circle drawn
   inside an area is still a hole. `sketch_area_id._cut_since`. Checks: `sketch_area_id_check`
   "cut" (4 failed before), scenario `sketch_area_follow`.
2. **A Sweep or Loft of an area failed when its sketch also had a loose line** ("A fatal error
   occurred when making the pipe"). FreeCAD's own Pipe / Loft ignores which area was picked and
   takes the whole sketch. Such a sketch now gets Fission 180's own sweep / loft.
   Check: `sketch_profiles_check` `sweep_and_loft` (8 failed before).
3. **Revolve, Sweep and Loft did not clear the "whole sketch" note** when a person picked other
   profiles: after the sketch was drawn again, the step silently took every area.
   `sketch_area_id.picked_again`, used by all four. Check: `whole_note_check` (6 failed before).
4. **A gap a hair wide made no area** (a side 0.000001 to 0.005 mm short, an arc almost a full
   circle, a line that stops short of another). Closed now up to 0.1 % of the sketch's size, at
   most 0.05 mm. Two lines a hair apart, or a line a hair too long, make no false area.
5. **An open outline: nobody said so.** Extrude opened empty; OK said "click inside a sketch
   area", and there was none. Now each open end has a red ring, and Extrude and Revolve say which
   sketch is open and what to do (also: only construction lines; empty sketch). In the open sketch
   an end that narrowly misses another curve gets a ring. A script or AI model gets the
   coordinates of the open ends in the refusal. Scenario `sketch_open_outline`.
6. **A circle touching another from inside gave the whole disc instead of the crescent**, two
   circles touching from outside gave each area twice, and an island touching the outline in a
   corner was not cut out. `sketch_area_fill.corrected_areas`.
7. **A spline that crosses itself** gave one stray sliver instead of its loops. It is now cut only
   where it crosses itself, small loops included.
8. **A whole sketch (the AI tools) with an open line, or closed but for a hair, failed** in Extrude
   and Revolve. It is taken as the areas it covers. `extrude.settle_whole`. (My first version broke a
   revolve whose closed outline a loose line nearly touches; `test_edge_kinds_freecad` caught it,
   fixed in 83ef03ad with a check of its own.)
9. **A loft whose area a line was drawn across** lofted from one piece to the other (a wrong shape,
   no word). The pieces are one section. `loft._joined_areas`.
10. Areas FreeCAD gets wrong are mended in sketches of up to 1000 curves (400 before; measured
    0.6 s at 1600).

## Found, not fixed

- **A Sweep / Loft of a sketch's only area breaks when a line or shape is drawn in that sketch
  later.** While the sketch holds nothing else the step is FreeCAD's own Pipe / Loft, and that
  one always takes the whole sketch. Now the timeline says what to do (double-click it, OK: it is
  rebuilt as Fission 180's own step and stays right from then on; checked). Not repaired by
  itself: either every sweep / loft of a picked area becomes Fission 180's own step, which
  `sweep_loft_sweep` and `sweep_loft_qa_loft` (P3) forbid by name, or the step is swapped inside a
  recompute, which changes its name (tried: it builds, but AI tools hold on to step names). Needs
  a decision. The AI's sweeps and lofts (step rules 5) break the same way.
- **An old design whose extrude took the wrong full disc of fix 6** becomes the crescent (what was
  clicked) the next time its sketch is edited. Opening it changes nothing.
- After E in a sketch that was opened in an empty design, the camera goes back to where it was
  before the sketch, which can be very close (seen in the test's pictures only).

## Not reproduced

- Very small and very large areas: 0.02 mm squares, a 0.05 mm hole in a 2 m plate, 100 m
  rectangles, circles 10 m from the origin: shaded, offered and extruded right. A 0.0001 mm square
  makes no area (under 1e-7 mm2): left so.
- Islands in islands, construction lines, points, doubled lines and circles, shapes meeting in one
  point, six curves in one point, a 10 x 10 grid: right before and after.
- Projected edges: a line a hair short of both of a face's projected edges splits the face, one
  half joined 5 mm stays right with a line drawn across it and with the base made wider.
- Text: only the existing scenarios were run, nothing new was tried.

## Tests run

On 2fbe7f6b (this branch with develop 93f1a136 merged in):

- Scenarios: 19 of 19 passed (`sketch_open_outline`, `sketch_area_follow`, `sketch_areas`, `_more`,
  `_face`, `sketch_projected_profiles`, `sketch_line_through_circle`, 7 of extrude, 2 of revolve,
  3 of sweep and loft: "all passed").
- Unit: `Ran 6966 tests`, `FAILED (failures=1, skipped=24)`. **The one failure is develop's, not this
  branch's:** `test_insert_damaged_freecad` (".stl: cut near its start: nothing comes in 6", ".stl: cut
  after two thirds: nothing comes in 3071"). It fails the same on plain develop 93f1a136 (2 runs of 2).
- The six headless checks of the area: no failure (215, 98, 33, 32, 24 and 51 checks).

On 83ef03ad (the same code before that last merge; golden and headless were not repeated after it):

- Golden: `{'pass': 720, 'xfail': 2}`. Headless: `1103 calls, 0 failed`; docs `259 items, 0 failed`;
  agent `81 checks, 0 failed`; rebuild `178 checks, 0 failed`; recognize `71 parts, 0 failed`.
- Scenarios: 17 of 17 passed. On c71afa49, before the last fix: 35 of 35.

## Change list

- Drawing lines across a sketch area you have extruded no longer makes parts of the solid vanish.
- Sweep and Loft work when the profile's sketch also has other, loose lines in it.
- An outline that misses closing by a hair counts as closed.
- If a sketch's outline is open, red rings show where, and Extrude and Revolve tell you.
- Touching circles give the right areas: a crescent extrudes as a crescent.
- A spline that crosses itself gives its real areas.
- Revolve, Sweep and Loft keep to the profiles you picked when the sketch is drawn again.
- A loft keeps its shape when a line is drawn across one of its profiles.
