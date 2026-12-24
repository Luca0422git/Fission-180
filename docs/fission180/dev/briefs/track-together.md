# Track "together": what joins the finished tracks

Written before the code (2026-12-23). It starts from `track/all`: configurations (D), simulation (E), lattices (C) and
rendering (F) are there, but do not know each other yet. Rules: `tracks.md`. No new library.

## 1. Which size is strong enough?

**A person** has a design with configurations and a study. SIMULATION > SOLVE > **Solve Configurations**: a window lists the
configurations, each with a tick. **Solve 4 Configurations** solves the study for one after another; a bar moves, Cancel
stops it. Every solved one is a line of the table: mass, and what the study's type finds:

| Study | Columns | The worst is |
|---|---|---|
| Static Stress | safety factor, largest stress, largest movement | the lowest safety factor (no strength known: the largest stress) |
| Thermal Stress | the same, and the hottest place | the same |
| Modal | lowest frequency | the lowest |
| Buckling | load factor | the lowest |
| Thermal | hottest and coldest place | the hottest |

Below it the answer in words: which ones reach the safety factor asked for (2 at first), and the lightest of them. A
configuration that cannot be built or solved keeps its line, with the reason. **Export CSV**. An AI does the same.

**How it works.** The design is not touched: a hidden copy of it (`configurations.Variants`, as Export Configurations uses)
is switched to a row and solved there by the ordinary `simulation.Job`. So the active configuration stays, whatever
happens, and Undo has nothing to take back. The table is JSON on the study, saved with the design; the coloured results of
each row are not kept (they are big): "Show" makes the row active and solves it as usual.

**Out of date** is said per row, and is exact: the hidden copy is switched to the row again (no solving) and the study's
own fingerprint (`simulation.signature`: shapes, materials, loads, settings) is compared with the one it was solved with.

**Left out**: pictures per row, several studies at once, solving two rows at the same time, working on the design while
it solves (the window is in front; the program paints and Cancel answers).

**Proof**: each row against a formula (a cantilever's bending, its own frequency, Euler's column, a bar warm at one end
with heat put in), and against a design built fresh from the row's numbers.

## 2. A lattice's numbers as columns

Cell size (one, or X, Y, Z), solidity, wall and strut thickness, their end values, skin: columns like every other size of
a step. Proof: the volume by hand (skin and inside), the walls measured, and the fresh design; then Undo, Save and open, the
AI tools, and Export Configurations to STL and 3MF read back by another reader.

## 3. Render every configuration

RENDER > Render gets **Configurations**: this one, or those you tick: one picture each, `<picture>-<configuration>.png`, with the
same light and the same direction of view. **Same scale**: one camera that takes in the largest, so that the small one
looks small; off: each fills its picture. The AI tool `render_picture` too. Inside: the hidden copy again, one render job
after another. Proof: the outline's size in pixels against the row's length.

## 4. A lattice in a study, as a softer solid (only if 1 to 3 are proven by 2026-12-24 04:00 UTC)

**A person** made a part light with a Volumetric Lattice and wants to know how far it bends. The study takes the **solid the
lattice was made in**: its faces are picked for what holds and loads it, as if the lattice were not there yet. The skin is
the part's material; the inside is a softer and lighter material with the stiffness and weight of the cells.

- **The stiffness of a cell** is our own calculation (`tools/fission180/make_lattice_stiffness.py`: one cell that repeats
  for ever, small cubes, two sizes of cube, numpy): 7 shapes, 8 densities, 3 Poisson's ratios, kept as a table in
  `lattice_stiffness_data.py`. How much is filled is measured on the lattice's own triangles, not taken from the typed number.
- **Not known: the stress in the lattice's own walls.** The inside is grey in the results, has no safety factor, and the
  verdict is never "strong enough". Said in the pre-check, in Results Details, in the report and to the AI.
- **Taken**: Static Stress; the lattice in the whole body with a skin on all faces at least a tenth of a cell thick; the same
  solidity everywhere; cells as long as they are wide and high; 10 % filled or more; enough cells across (Cross 2, X-Cell 3,
  Octet and Schwarz P 1, the others half a one); a Blend Distance up to an eighth of a cell that leaves the walls 45 % of their
  material, not with Cross; drain holes. **Refused, with the reason**: everything
  else (graded, open faces, no skin, a closed hollow, long cells, a mesh body, the other study types).
- **It goes in only if** blocks with a really meshed lattice agree within 15 %. Otherwise the refusal stays, and the report
  says what was found.
- Undo, a suppressed lattice, save and reopen, a component, inches, configurations, an older design: as every other study.
