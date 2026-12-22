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
4. **A design saved and opened again could not be changed any more.** After a sketch's sizes were changed,
   FreeCAD lost the links to some of its areas as it read the file: the extrude was marked "Lost a reference to
   InternalFace1" and its next change failed with "Sub shape not found". The areas are found again right after
   opening (`sketch_area_id.heal`); the design does not count as changed.
   Check: `headless/sketch_area_id_check.py` "crank" (fails without it).
5. **Hole: a round edge could not be clicked.** In Fusion a round edge clicked after the face makes the hole
   concentric with it. Only straight edges were taken; by eye the bore of the flange sat 0.37 mm off. Now
   Reference says Concentric and the hole stays in the middle when the edge moves or grows
   (`hole.set_position(centre=...)`; the AI's Hole has `concentric`).
