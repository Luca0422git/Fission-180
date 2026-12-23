# Track E: four new simulation studies

Branch `track/e-simulation`. Nothing of it is in `develop`. Spec: [briefs/track-e.md](../briefs/track-e.md); details and
sources: [parity/simulation.md](../../parity/simulation.md), "Modal, buckling and thermal studies".

Until now a study could only answer "does it break?" (Static Stress). It can now also answer:

| Study | The question | For example |
|---|---|---|
| **Modal Frequencies** | At what speed does it hum or shake? | A motor at 12,000 turns a minute shakes 200 times a second; a bracket that hums at 200 Hz will rattle |
| **Structural Buckling** | Does this thin part fold under a push? | A tall, thin leg can fold long before the plastic breaks |
| **Thermal** | How hot does it get? | A heat sink in air, a hot end, a motor mount |
| **Thermal Stress** | Does the heat bend or break it? | A part between two screws that gets warm and cannot grow |

They run on your computer, like Static Stress. No new library: CalculiX and Gmsh are in the program already.

## Look at it in five minutes

1. New design. CREATE > Box, on the floor: 200 x 20 x 10 mm. OK.
2. The workspace button (DESIGN) > SIMULATION. **New Study** opens: five types are in colour now. Pick **Modal
   Frequencies**, Create Study.
3. CONSTRAINTS > Structural Constraints: click one small end face. OK.
4. SOLVE > Solve, then Solve 1 Study; Close when it says Done.
5. The bar is coloured, and the box at the top left says "Mode 1: 204.4 Hz". Pick "Mode 3" there. **RESULT TOOLS >
   Animate** makes it swing. The "i" beside Mode Shape opens the list of all frequencies.
6. Finish Results. STUDY > New Simulation Study: **Thermal**. Its Structural Loads are grey (hold the mouse on them: it says why).
7. LOADS > Thermal Loads: click an end face, type `100 °C`, OK. Again Thermal Loads, Type **Convection**, click the top, type `50` as the Convection Value, OK.
   (50 is a small fan; the air is 20 °C.)
8. SOLVE > Solve. The answer: "The temperatures go from 41.26 °C to 100 °C", and 7.7 W go in at the hot end and out into the air.
   (On paper, a steel fin of this size: 41.3 °C.)

With Claude connected, ask: "At what frequency does this bracket vibrate when it is held at its two holes?" or "How hot does this heat
sink get with 15 W on the bottom and a small fan?"

## What works, with the proof

Every number below comes from a textbook formula and from Fission 180, side by side (`sim_modes_check`, `sim_heat_check`:
29 cases; the table is in the parity document):

- **Vibration**: a bar held at one end 0.6 % off, a free bar 0.8 %, with a weight on its end 0.5 %. A finer mesh comes
  nearer (0.5 % to 0.1 %). A free part's six movements as a whole are named as such, not shown as vibrations.
- **Buckling**: Euler's column held in the four usual ways, 0.6 to 2.1 % off, and nearer the slimmer the column is. Loads five times too
  large: "The model BUCKLES under these loads: it carries only 0.2 times them", in red.
- **Heat**: a wall, a wall of three materials, air on both sides, a cooling fin, a plate that glows its heat away, heat made
  inside: all within 0.1 %.
- **Heat stress**: a bar held at both ends and heated by 100 °C: 240 MPa, as the formula says. A strip of two metals bends 0.4 % off.
  A tube, hot inside and cold outside: 3.5 % off at the inner wall, 1.1 % at the outer.
- **Around it**: undo, save and open again, Clone Study, a part inside a moved and turned component, a design in inches (°F and
  BTU), a study saved before this change (same results, still up to date).
- **In the window**: two test walks with real clicks (`sim_study_types`, `simres_study_types`), 98 checks.
- **AI connector**: the tools that were there take the new types (no new tool); 36 calls and a worked example are tested.
- **Ordinary shapes**: twelve parts (tubes, a bracket, a flange, a shaft, an elbow, a box with thin walls...) at three mesh sizes
  in all five types: 180 of 180 solved (`sim_shapes_check`, half an hour). Before, a plain tube solved in Static Stress only.
- **Report**: every type writes its own numbers and pictures.
- **Static Stress is as before**: its own checks were run again (228 comparisons with formulas among them), none differs.

## What does not work

- **Load cases and automatic mesh refinement**: Static Stress only. Refused in a sentence, or grey.
- **Contacts that open or rub** (Separation, Rough) in Modal and Buckling: the pre-check says so. A screw counts as stiff, its tightening
  is left out (a note says it).
- **Heat over time** ("how long until it is hot?"): no, only how hot it ends up.
- **Two hot faces that glow at each other**, a contact that lets less heat through, a material that changes when hot: no.
- **3D-printed parts**: the numbers are for solid, even material. A print with infill is weaker, hums lower and lets less heat through.
- **50 or more vibrations at once** on a small part take minutes.

## Found on the way

- FreeCAD's card for stainless steel gives a wrong thermal expansion (11 instead of about 16), and materials that Fission 180
  built on another card (lead on copper) had that card's heat values. Fixed with a table of its own (`material.THERMAL`).
- CalculiX leaves out, without a word, every buckling factor below 1: exactly the dangerous ones. Fission 180 solves in two
  steps so that they are found.
- The Pre-check light could stay red after Undo on a big design or a busy computer (older than this branch). Fixed.
- The cheat sheet still said that sheet metal, simulation and CAM do not exist. Corrected.

## Decided without asking

1. Eight vibrations and three buckling shapes at first (Fusion's help gives the three, not the eight).
2. Parts are free of stress at 25 °C at first (Study Settings > Stress-free Temperature).
3. Heat flux in kW/m² (numbers one can read), power in watts, temperatures in °C (inch designs: °F).
4. A material without a heat value (carbon fibre) stops the study with a sentence; nothing is guessed.
5. Parts that touch pass heat freely, whatever their contact type; only No Contact stops it.
6. The new types' icons are drawn for Fission 180, and the look's fingerprint has the nine new icons added (nothing old changed).

## Next

1. Your look at it (the steps above): are the words clear, above all the red one of a part that buckles?
2. Compare one part of yours with your Fusion (the study types there need its cloud).
3. Load cases for Thermal Stress (hot and cold day), then adaptive refinement for it.
4. Heat over time, if you miss it: CalculiX can do it; Fusion's Thermal study cannot.

**For the merge**: LOADS has a new entry (Thermal Loads) and New Study's pictures are in colour, so the look pictures
(`fixtures/look_baseline/`) of the SIMULATION workspace may differ. I did not touch them. `MEMORY.md`, `CHANGELOG.md` and `VERSION` are not
changed either.
