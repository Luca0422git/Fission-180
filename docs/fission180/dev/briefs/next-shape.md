# Shape Optimization: the spec (2026-12-23)

Piece C of [next-common.md](next-common.md), branch `next/gen-c`. Outline 7.18.

## What a person does

1. SIMULATION > New Simulation Study > **Shape Optimization**. The study works on one body (the one its loads are on).
2. Study Materials, Structural Constraints and Structural Loads: the same commands and dialogs as Static Stress, load cases too.
3. SETUP > SHAPE OPTIMIZATION:
   - **Preserve Region**: an area that must stay. Picked faces with a depth; or a box, a cylinder or a sphere round a picked
     hole, edge or corner. Faces that are held or loaded stay by themselves (a tick box, on).
   - **Symmetry**: one to three planes through the middle of the part: both sides become the same.
   - **Shape Criteria**: the target weight as a percentage of the part, or in grams / ounces ("the stiffest part at this
     weight"), or "the lightest part with this safety factor"; the safety factor wanted; the thinnest rib; how fine; how it
     will be made (any way, 3D printed without supports, milled, cut through).
4. SOLVE. The usual progress window: reading the part, working out the shape (the material is seen going away on the
   model), making the body, checking it. Cancel works everywhere; the last result stays.
5. RESULTS: the new shape inside a see-through original, and a table: original, target, new part; weight, safety factor,
   movement. Too weak is red, with "Try again with 45 %".
6. **Create Body** puts the shape in the design as one step of the timeline (undo, export to STL / 3MF / STEP); the original
   is hidden, never changed. A normal Static Stress study of the new body, with the same loads, constraints and material, is
   made with it and solved: anybody can open it and look.

## What Fusion does, and where Fission 180 parts from it

From Autodesk's public help, lessons and forum (addresses below), in own words:

| Fusion | Fission 180 |
|---|---|
| Preserve Region (box, cylinder, sphere sized with a click on the model), a switch that keeps everything held or loaded | the same; plus faces with a depth |
| Up to three Symmetry Planes, all taken from one place on the model | the same: the three middle planes, each on or off |
| Shape Optimization Criteria: Target Mass in %, the stiffest shape for it; 30 % at first | the same, 30 % at first; also a real weight, or a safety factor |
| Solves in the cloud, costs tokens | on this computer, free |
| The result is "Load Path Criticality", 0 to 1, with a slider that takes elements away, and the mass ratio | no slider: see below |
| Promote: a rough mesh as a template to draw a new part over | a closed smooth body to print or go on with |
| Says that its result has no stresses and a separate stress study is needed | that study is made and solved by itself |

**No criticality slider, on purpose.** The engine ends with a shape in which nearly every spot is material or not; there is no
honest scale in between, and a slider would show parts nobody has worked out. Another weight is another run ("Try again
with ..."). The colours show how hard each place works (an estimate, said so).

**The engine's stress is an estimate before the check**, mostly too kind (cubes cannot show a fillet or a sharp corner): it is never
shown as the part's strength. The safety factor people see is CalculiX's; a narrow pass (under 1.25 times the wanted one) is checked
on a second, finer mesh, and is not green without that answer. The 1.25 rests on the parts measured so far: a much finer mesh found
up to 1.19 times less safety than the usual one. A part with a larger gap may exist; then the band has to grow.

## How it works inside

- `shape_study_core.py` (no FreeCAD): the study's settings, the target's rules, grid size, sentences, the verdict.
- `shape_study.py`: `setup_of(study)` (a plain copy of the part, material, constraints and loads per load case, faces as
  geometry, never as names), `cases_of(setup, grid, solid)` and `problem_of(...)` (`voxel_core.Problem`, engine-a), the job, the result.
- `shape_study_check.py`: `Check(shape, setup)`: a Static Stress study in a hidden scratch document with the same
  loads; the faces to hold and load are found on the new body as the ones that lie on the old faces. Generative Design uses it.
- `shape_study_body.py`: the step in the timeline. `shape_study_ui.py`, `shape_study_view.py`: dialogs, results.
- Forces go from points on the true faces to the cubes' corners; the sum of forces is exact, the moment is put right to
  rounding. Pin and Frictionless hold only the direction they hold (`Case.guide`).
- The settings are JSON in the study; preserve regions are study items like loads (undo, save, rename, delete, suppress).
- The shape found is kept in the design file (packed). A change of the part, loads or criteria makes it "out of date".

## Left out, and said so in the program

Greyed or refused with the reason: Remote constraint, connectors, thermal loads, a prescribed movement other than 0, Angular
Global Load, point masses, Remove rigid body modes, more than one body, 3D-printed infill and lattices as material. Without SciPy
(Quest, Android) or without Gmsh / CalculiX the study is grey: a shape that cannot be checked is not offered.

## How it is proven

- Engine: published benchmarks (engine-a, MBB beam and cantilever).
- The forces on the cubes against statics: sum and moment of every kind of load to 1e-6; a plate held at one side carries
  F L on the other.
- A cantilever: the check's movement and stress of the *original* against the beam formula; the new body at 30 % is closed,
  one piece, within 2 % of the weight asked for, holds the bolt faces within 0.02 mm, and is symmetrical when asked.
- The check's study made by the program against the same study made by hand in the test (same numbers).
- Weak on purpose: 5 % target under a big load says "too weak". Round trip: save, reopen, undo, redo, STL read back.

## Guesses

The order of the ribbon's group; three middle planes instead of one picked face with three switches; safety factor wanted: 2;
load cases count the same; the keep depth (two cubes, at least the thinnest rib); what Fusion does with several bodies.

Sources (read through search results; autodesk.com itself cannot be opened from here): Fusion help "Shape optimization symmetry
plane", "Activity 3: Set the shape optimization criteria and solve", "Activity 4: Promote mesh & modify original geometry",
"Mesh promotion after shape optimization", SIM-LOAD-PATH-CRIT-VIEW-CONCEPT, SIM-SHAPE-OPTIM-RESULTS-CONCEPT; lesson
"Lightweighting of Robot Gripper Arm"; forum "Shape optimization and preserve regions" (td-p/8942482).
