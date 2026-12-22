# Report: test-solid (branch `parity/test-solid`, 2026-12-22)

Ten exercises people learn Fusion with, done through the real window with the X server's own mouse and
keyboard and a new install's settings, then changed the way the exercise goes on.

## Next

1. Scenarios `replay_solid_*` (helpers: `Fission180Tests/gui/exercise_input.py`), being written: pipe
   flange, crank arm, twisted vase, bottle with thread and cap, hinged box, fan duct, wrench, PCB case,
   V-belt pulley, pillow block.
2. Unit / GUI checks for the three fixes below (written into those scenarios).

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
