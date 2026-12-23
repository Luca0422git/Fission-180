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

The body with its skin stands in the study as a solid; the inside gets the stiffness and weight its cells have at their
density, worked out by our own calculation of one cell with CalculiX. Said clearly: no stress inside the walls. It goes in
only if a small block with a really meshed lattice agrees within 15 %. Otherwise the refusal stays, and the report says
what was found.
