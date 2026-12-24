# Together: what joins the tracks (configurations with simulation, lattices and rendering)

Branch `track/together`, made on top of `track/all` (simulation, lattices, rendering, sculpting, configurations). Nothing
of it is on `develop`. For Luca, to decide whether it goes in.

**In one sentence:** a design with several sizes (a Configuration Table) can now answer "which size is strong enough and
the lightest?" by itself, its lattices can differ from row to row, it gives you one picture of every size, and a study tells
how far a part with a lattice in it bends.

Fusion has none of these four. So nothing here is copied; the words and the order of the dialogs are our own.

## Look at it in five minutes

1. Ask Claude for a **quick update of the branch `track/together`** and install it.
2. Make a block, with its length as a user parameter. SOLID > CONFIGURE > **Create Configured Design**, add the parameter as a
   column, add two rows with other lengths.
3. Workspace SIMULATION: a static study, one side **Fixed**, a **Force** on the other. SOLVE > **Solve Configurations**: type the
   safety factor you want, **Solve**. The table names the rows that are good enough and the lightest of them.
   **Show** makes a row the active one with its colors.
4. SOLID > MODIFY > **Volumetric Lattice** on the block. Right-click it in the timeline > **Configure**: tick *Solidity* and
   *Skin Thickness*, give each row its own. **Export Configurations** writes an STL or 3MF of each.
5. Workspace RENDER > **Render**: *Configurations: All*, Quality *Draft*, **OK** (needs the renderer, see `f.md`). The window has a
   list to go from one row's picture to the next: with *The Same in All* the longer block is longer in its picture.
6. SIMULATION again, with the lattice still in the block: you see the solid it was made in, to pick faces on. Fix one side,
   push on the other, **Solve**. The colors show how far it moves; in a **Slice** the inside is grey: that is the lattice.

## What works, and the proof

"Off" is the difference from a number that is known without us (a textbook formula, or another program reading the file).

### 1. Which size is strong enough?

| What | The proof |
|---|---|
| Static: how far it bends | Three depths of a cantilever: 0.3 to 1.2 % off Timoshenko's formula |
| Static: the largest stress | 0.1 to 5.4 % off 6FL / bh2 (the thinnest row is the 5.4) |
| Own frequency; buckling | 0.6 to 0.7 % off the formula; 0.3 to 0.4 % off Euler's |
| Heat; growth by warmth | 0.0 % off, with another material in one row too |
| Each row | The same as a design made afresh with that row's value and solved alone (0.05 %) |
| The design is left alone | Its active row, Undo and what is open: also after Cancel, after an error, and when it is closed in the middle |
| Out of date is noticed | After a change of the table, the design or the study; not after a change that does nothing to the part |

Checked: 164 checks without a window, a window scenario, the study tests that were there.

### 2. Lattices that differ from row to row

They followed the table already, all of them. But a row whose lattice **could not be made** (a skin thicker than half the part, a
solidity of 0 or 100 %) quietly became a **solid block**, was activated and exported without a word, and Change Parameters and
the AI took such a value too. Now it counts as a step that fails, everywhere, with its reason. The same holds for every other
step of the MESH tab.

| What | The proof |
|---|---|
| Skin, solidity | The volume is 0.0 to 0.14 % off the formula |
| Cell size, strut and wall thickness | 0.0 to 0.45 % off for struts; up to 1.3 % for gyroid walls (calculated from Medium and High) |
| The files | STL and 3MF of each row, read by a reader of our own: closed, the right size, at most 0.16 % off, both formats alike |

Checked: 356 checks without a window, a window scenario.

**Good to know**: at one setting of Refinement, thin struts weigh a little less than the formula says, because their triangles lie
inside the round strut: Low 8 to 12 %, Medium 5 to 8 %, High 2 to 4 %. (It was so before; Solidity in percent is not touched.)

### 3. A picture of every configuration

| What | The proof |
|---|---|
| One scale for all | Blocks of 40, 60 and 100 mm: their width in the picture is within 0.04 of a pixel of what it should be |
| Each fills its picture | All as wide, within 0.1 of a pixel |
| From a corner, both kinds of camera | The outline is where a calculation by hand has the block's corners, for each row |
| Each row's picture | Every pixel the same as that of a design made afresh with that row's value |
| What a row changes | A hole that is off, a hidden body, another color, a denser lattice (its covered area 1 to 2 % off its solidity) |
| A row that cannot be made | Named in the window with its reason; the others are made |
| **Stop** | At once, while reading and while rendering; finished pictures stay; no program and no temporary file is left |

Checked: 95 checks without a window with the real renderer, a window scenario of 86 checks, the RENDER scenario of
track F again (108 checks).

### 4. How far does a part with a lattice bend?

Until now a study refused such a part. Meshing every thin wall would take hours and all the memory. So the study takes the
part as what it is from a distance: a solid skin, and inside it a material as soft and as light as the lattice is.

**What it cannot say: whether the lattice's own thin walls hold.** The inside is grey, has no safety factor, and no answer
(window, report, AI) ever calls such a part strong enough. It says so by itself.

*The lattice's softness* is our own calculation of one cell that repeats for ever (7 shapes, 8 densities, 3 kinds of
material), kept as a table in the program. *How much is filled* is measured on the finished lattice.

| What | The proof |
|---|---|
| **Against real lattices**, every wall there: 82 blocks, all 7 shapes, 12 to 55 % filled, half a cell to 3 cells across, the cells straight, moved and turned, with a Blend Distance and with drain holes, pressed and pushed aside | 121 of the 164 numbers within 6 %, 148 within 10 %, **all within 14.5 %**. We say "right to about 15 %" |
| The same for lattices a study refuses | Up to 26 % off. That is why it refuses them |
| The same softer block solved by another program | 0.0 to 1.7 % |
| A bar pulled; the same with cells turned by 45 degrees (textbook) | 0.9 and 0.7 % |
| A beam that bends (textbook, two materials): movement; stress on its skin | 0.7 %; 0.1 % |
| What the support carries under gravity, against the triangles of the file you print | 0.0 % |
| Undo, redo, suppressed and back, saved and opened, a component moved and turned, a row of a table | The same number again |
| Two bodies glued, inches, a cylinder, a part rounded all over, an L, one with a hole, an older design | Solved, in 1 to 70 s |

Checked: 191 checks without a window, a window scenario of 26 checks, 17 of the numbers alone.

**How the numbers of a real lattice were made.** By a second program without FreeCAD and CalculiX
(`tools/fission180/measure_real_lattice.py`): the block is cut into up to 600,000 small cubes, twice, and the answer is where the two
lead to. That program was itself checked against CalculiX: a solid and a hollow block (0.0 to 0.5 % apart), and three
real lattices whose own triangles were filled with tetrahedra: 1.2 to 1.6 % apart when pressed, 0.1 to 5 % when pushed aside.

**Taken**: a Static Stress study; the lattice in the whole body with a skin on *All Faces* of at least a tenth of a cell; the
same Solidity everywhere, 10 % or more; cells as long as they are wide. And, found when the new Blend Distance was measured:

- **The body must be some cells thick**: 2 for Cross, 3 for X-Cell, 1 for Octet and Schwarz P, half a one for the others. In a
  thin plate the skins hold the struts so tightly that the real part is up to 20 % stiffer than we would say.
- **A Blend Distance** up to an eighth of a cell, not with Cross, and not when the rounds take most of the material from the
  walls in the middle. A light lattice with a big round was 26 % softer than we would have said, and that is the dangerous side.
- **Drain holes** are fine (up to 8 mm tried): they are in the weight. The skin right beside a hole is weaker than the colors
  show; the study says so.

**Everything else is refused with its reason**: with no skin, for instance, a small block was up to 40 % off. Usually smaller
cells, or Gyroid as the shape, will do.

## What does not work, or was not tried

- **The stress in the lattice's walls** (above), and whether they buckle. Print a piece and break it.
- A lattice in the other studies (frequencies, buckling, heat), graded, with open faces or without a skin; in a body marked as
  3D-printed in Study Materials: refused, with the reason.
- A lattice body cannot be moved into a component with Components from Bodies (it was so before).
- Solve Configurations keeps the numbers of each row, not its colors: **Show** solves that row again.
- Several designs at once, or work on the design while rows are solved: the window is in front until it is done or stopped.
- Never tried: Windows, a headset, a real print.

## Decided without asking

- **Solve Configurations** solves in a hidden copy, so your design is not touched. It asks for a safety factor of 3 until you type
  another. With load cases the worst one counts. A doubtful result (or a lattice) never counts as strong enough. The table is
  kept with the study and makes no Undo step.
- **Lattices**: a lattice that cannot be made is a failed step everywhere now. The cell's shape is no column, only numbers are.
- **Pictures**: the same scale for all rows unless you choose another; the files are called `picture-row.png`; what the eye hides is
  in no picture; at most 12 million triangles for all rows together.
- **A lattice in a study**: SIMULATION shows the solid in the lattice's place, without touching the design. Adaptive Mesh
  Refinement is left out with a note. The limits above are drawn where the measurements stay under 15 %; some lattices that are
  refused would have been right (an X-Cell of 2 cells that is not turned, for one).

## For whoever works on it next

- Joined with everything on `track/all` on 2026-12-23. Files of other tracks that were changed: `simulation*.py` (a body can stand
  in the model as two solids), `parameters.py`, `configurations*.py`, `render*.py`, `ai/executor.py`, `ai/stress_facts.py`,
  `ai/approach_core.py`, the catalog. The lattice's own files are as they were.
- `fixtures/look_baseline/`: pictures that show the SOLVE menu differ (a new entry). They were not made again here.
- A lesson: my first proof took blocks as thick as they are wide, with the cells in one position. All of them were
  within 12 %, and thin plates, moved and turned cells were not. Try the shapes and positions people make, not the handy ones.
- Another: a check that accepted any message with the word "lattice" in it hid that, with only a refused lattice in the design,
  the AI was told "no solid body yet" and not why. It is told now, and so are Generate Mesh, DOF View and Study Materials.
- New shapes of lattice: `tools/fission180/make_lattice_stiffness.py` (hours) and a row in `REAL` of `sim_lattice_check.py`.
- A lesson: tetrahedra of a lattice need a *finely divided outside*. Gmsh keeps the triangles it gets, and two big ones on each
  face of the block made it 15 to 20 % too stiff.
