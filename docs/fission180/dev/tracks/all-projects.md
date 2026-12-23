# All tracks together: ten projects from idea to finished files

Branch `track/all-projects`, 2026-12-23. Made from `track/all`. Nothing of it is in `develop`.
**In one line:** ten real things made with everything the tracks added: five through the AI connector, five with clicks in
the window. The tracks did not always know of each other; now they do, and each seam has a test.

## The ten projects
| Project | How | Proof (the program / by hand or a second way) |
|---|---|---|
| Drone arm, lattice inside, three lengths | AI | 33978, 43578, 53178 mm3 / the same; vibrates at 205.8, 114.6, 73.0 Hz / own beam sum 209, 116, 73.6 |
| Heat sink by code, five fin counts | AI | volumes exact; hottest spot 35.9, 29.9, 27.2 °C / 35.5, 29.7, 27.1 |
| Shelf bracket, three sizes | AI | buckles at 108.9, 57.5, 35.4 times the load / own frame sum 105.5, 57.0, 35.6 |
| Lamp shade by code, gyroid inside | AI | 148121 mm3 / 148116; the gyroid 66735 / about 66730 |
| Enclosure, coded vents, snap fits | AI | 28224 and 10674 mm3 / the same |
| Bottle, sculpted, threaded neck | clicks | neck, room inside (216 ml) and thread by hand |
| Controller half, bosses, lid | clicks | walls 31662 mm3 / the form 2 mm further in; boss rings by hand |
| Chair leg with two joints | clicks | three parts by hand; where each stands; nothing overlaps |
| Sheet metal tray, coded cover | clicks | tray, cover and flat pattern by hand at 80 and 110 mm |
| Key chain with a name, four versions | clicks | letters measured by a second program |

Each was drawn, photographed (a renderer was built here), read back from STEP and 3MF, saved, reopened, and changed early on.

## What was wrong and is right now (worst first)

1. **A sculpted body, split and shelled, was printed up to 0.6 mm wrong** (0.05 mm promised), and nothing said so. Shell
   loosened the body's own corners. Test: `shell_form_check` (0.42 mm without the repair, 0.05 with it).
2. **The heat study forgot fins.** With 13 fins instead of 11, the new ones gave off no heat. Air cooling can take the whole body now (track E).
3. **A drawing of a split sculpted body, from above, could hang for good**, and the window with it. Now 14 seconds.
4. **Drawings of modeled threads:** M10 x 40 bolt from the side 20 s, now 8; from its end more than 10 minutes, now 20 s; a bottle neck 11 and 258 s, now 3 and 5. Same lines: `test_drawing_threads_freecad`.
5. **A lattice switched off hid the solid**: no STEP, no drawing, no study of the plain version (track C).
6. **A body with its eye off came back** when Shell, Fillet, Hole and others opened, lay over what you wanted to click, and stayed after Cancel. Ten dialogs tested.
7. **Exact volumes** of some coded parts were 0.002 % off and took 54 s; now right, in 1.7 s (track B).
8. **Drawings** gave a wavy outline a false radius, and a row of fins one size each. Now no radius, and "8x 7.31".
9. **Snap Fit** and **Thread** say when a catch does not hold, or a thread leaves almost no wall.
10. **The AI connector:** 17 of 157 calls were refused; 14 of these now work or say what to do instead. It makes a table of versions in one call,
   knows code, lattices, buckling and photos when it plans, and tells you when an *earlier* step now needs a look.
11. A lattice shows and renders the colour of its solid (tracks C and F).

## See it in five minutes
1. SOLID > CREATE > **Code**, OK. MODIFY > **Volumetric Lattice**, click the block, OK. Right-click it in the timeline > Suppress Features: the block is back, and File > Export writes a STEP.
2. A cylinder of 30 mm, Shell 2 mm, CREATE > **Thread** M30x3.5, Modeled: yellow words say that almost no wall is left.
3. All of it by itself: `tools/fission180/run_tests.sh --scenario project_controller` (also `project_bottle`,
   `project_chair_leg`, `project_housing`, `project_keychain`), and `test_tracks_together_freecad`.

## Still wrong
- Views with many long modeled threads still take a while: a plate with four M10 x 40 bolts 47 s, a bolt seen from its end 20 s. The sheet says so; FreeCAD has no way to stop it.
- Six quick tests are red on `track/all` itself (`test_configurations_repair_core`, `test_quest_mode_leaving`); not from here.
- FreeCAD's drawings show some wavy or gentle curves *as* circles or arcs (no size is put on them now). Needs a change of FreeCAD's own files.
- The strength of a lattice cannot be calculated. A lattice's colour can be set by the AI, not yet in the Appearance dialog.
- A lattice of a million triangles needs 25 s for each change before it.
- **For whoever joins the branches:** the AI's list of tools is 67 characters under its limit; one more tool turns two tests red.

## What I decided
- A lattice shows its solid's look until it gets its own. Snap Fit and Thread warn but still make what you ask for.
- "Not covered" fins are a warning in the study, not an automatic repair: only you know which faces touch air.
- Repairs that belong to one track are commits of their own, "Track C: ..." and so on.

## Tried and held
Undo and redo through the timeline, suppressed sketches, mesh tools, insert and export, sculpted solids, plastic parts, papers and
drawings of the AI, threads, shells and surfaces: more than 40 older test groups run again, all green.
