# Report: cam-safety (branch parity/ai-sheet-plastic)

Would a program written by MANUFACTURE break a tool, the part, the machine or hurt someone, without a word before? Every
operation with every way in and out, checked from the posted program's text by a checker that shares nothing with
the module (`Fission180Tests/headless/cam_safety_lib.py`: its own G-code reader, stock as 3D cubes, the part as a formula).
The hunt itself: `cam_safety_hunt.py`, 193 single operations and 13 whole programs.

## Next

- [x] Single operations, LinuxCNC, Fanuc, Grbl and Mach3, mm and inches: no silent fault left
- [x] Whole programs: several operations, two setups, a part turned over
- [ ] A unit test that runs a slice of the hunt; every wrong thing proven on the old code
- [ ] Post posts again after the merge; report's table

## Found and fixed so far

1. **Ramps were plunges.** FreeCAD's ramp takes its angle from the vertical; Fission 180 gave it Fusion's angle from the horizontal, so a
   Profile or Zig-zag ramp of 2 degrees went 7 mm down in 0.4 mm. The Helix (2D Pocket's default) ignored the angle and left
   out the level lap at every depth but the last, which then took up to 11 mm at once. Our own ramps now.
2. **A Retract Height inside the stock**: the drill went 14.5 mm into metal at rapid speed while the message said it would not. The
   simulation left out every move before the first full position: it now checks the way into every operation too.
3. **Bore, Circular, Parallel, Trace** could cut 18 to 28 mm deep in one pass, or plunge 16 mm, without a word.
4. **The spindle turned while the program waited for a person** to turn the part over (M0 between two setups).
