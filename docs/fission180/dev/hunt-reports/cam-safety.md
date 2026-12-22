# Report: cam-safety (branch parity/ai-sheet-plastic)

Would a program written by MANUFACTURE break a tool, the part, the machine or hurt someone, without a word before? Every
operation with every way in and out, checked from the posted program's text by a checker that shares nothing with
the module (`Fission180Tests/headless/cam_safety_lib.py`: its own G-code reader, stock as 3D cubes, the part as a formula).
The hunt itself: `cam_safety_hunt.py`, 193 single operations and 13 whole programs.

## Next

- [x] Single operations and whole programs, LinuxCNC, Fanuc, Grbl, Mach3, Centroid; mm and inches
- [x] Threads (after the merge of next/merge), coolant, two setups in one program
- [x] A unit test that runs a sixth of it; the same hunt on the code from before

Nothing is open here; see "Not done".

## Before and after

The same cases on the code this branch started from (deb9993d; it has no Thread) and now:

| | Before | Now |
|---|---|---|
| Programs with a fault nobody told | **66** | **0** |
| Faults that were told | 34 | 120 |
| Refused with a reason | 16 | 18 |
| No fault, no word of danger | 106 | 93 |
| Warned without a fault | 1 | 2 |
| All | 223 | 233 (10 with Thread) |

What the 66 were (some had more than one): one pass far too deep 28, cuts into the part 21, shank or holder in metal 13, straight
down into metal 12, rapid moves into the stock 10, under the stock 6, spindle on while waiting for a person 1, tap in solid metal 1.
Every fault needs a warning about that very fault: another one's does not count.

## Fixed

1. **Ramps were plunges (Profile, Zig-zag; 2D Pocket, Pocket Clearing, 2D Contour without leads).** FreeCAD's ramp takes its angle from the
   vertical, Fission 180 gave it Fusion's from the horizontal: a 2 degree ramp went 7 mm down in 0.4 mm. The **Helix**, 2D Pocket's
   default, ignored the angle and left out the level lap at every depth but the last, which then took up to 11 mm at once.
   Now our own (`manufacture_pocket.link` and `ramped`). Saved toolpaths with a ramp read "needs regenerating".
2. **A Retract Height inside the stock**: the drill went 14.5 mm into metal at rapid speed while the message said it would not. Simulate
   and the check before posting left out every move before the first full position; they now include the way into each operation.
3. **Too much at once** is measured in the simulation (depth, width) for every milling operation, not guessed from the options:
   Bore, Circular, Parallel, 3D Contour and Trace could cut 18 to 28 mm deep in one pass without a word. Straight down too.
4. **Coolant was never switched on.** Flood and Mist did not reach the program in any post. Now M8 / M7 before the operation, M9 after,
   in all nine posts (as lines of the program: FreeCAD's scripts for Centroid and Smoothie write none themselves).
5. **Between two setups in one program the spindle kept turning** (and the coolant would have run) while a person turns the part over. Now
   off before the stop, on again after Cycle Start.
6. **Post Process and NC Program write nothing** when a toolpath cuts into the part, moves into the stock at rapid speed or
   hits with the shank: they say which and why, and offer Post Anyway.
7. Curved open sides of pockets are run out, as straight ones.
8. Face in steps was called too deep for its flutes: a false alarm.

## Decided

- A pass is "too much" over 1.25 times the tool's diameter with the whole width in metal, or over 2 times with about half of it. My numbers,
  from common workshop rules, not from Fusion. The independent checker allows a little more, so that the two do not argue at the limit.
- A ring of a pocket next to one already cut at that depth is entered from there, sideways, instead of a ramp of its own.

## Not done, not confirmed

- **Fixtures, vises and clamps are not known to Fission 180**: nothing warns when a tool would hit one.
- Real machines differ: whether M0 stops the spindle on Fanuc was not confirmed (LinuxCNC's documents describe M0 as a pause and
  do not say it stops the spindle: linuxcnc.org/docs/html/gcode/m-code.html). M7 on Grbl may need a build that has it: not checked.
- One toolpath setting stays rough: 3D Adaptive with Keep Tool Down crosses slivers thinner than 0.3 mm at rapid speed. It is told.
- Marlin, RepRapFirmware and Masso were run for their coolant and tool change codes only, not through the hunt.
- Holders are only known for library tools.

## Tests run

- The hunt: 218 single operations and 15 whole programs, LinuxCNC. The first 206 also as Grbl in inches, Fanuc in inches and Mach3
  in mm: no silent fault. The whole programs also as Centroid.
- `test_cam_safety_freecad` (a sixth of the hunt, all whole programs, and the checker's own planted faults): OK
- unit: the ramps by hand (`RampsOfPockets`), Face from outside; all Manufacture unit tests OK
- windows: cam_sim_part_check (now with Post Process), book_cam_program, book_cam_operations, replay_manufacture,
  cam_contour_tabs_comp, ai_workspace_manufacture PASS
- `--only sim`: "sim summary: 256 checks, 0 failed", "simqa summary: 228 checks, 0 failed"; smoke test and journey: "all passed" (before the ramps)

## Change list

- Ramps go down at the angle you give; before, they were nearly straight plunges. Pockets with a ramp ask to be generated again.
- Coolant (Flood, Mist) is written into the program.
- Post Process stops when a toolpath cuts into the part or crashes into the stock, says why, and lets you post anyway.
- Simulate finds a crash on the way to the first cut too.
- A program for two setups switches the spindle and coolant off before you turn the part over.
- You are warned when a pass is too deep or too wide for its tool, in every milling operation.
