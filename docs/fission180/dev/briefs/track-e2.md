# Track E, second version: heat over time, load cases, shaking, printed parts

Written before the code (2026-12-23). Builds on [track-e.md](track-e.md). Solver: the CalculiX 2.23 and Gmsh in the program;
no new library. "Guess" marks what is our own choice. Not here: comparing configurations and lattices (track/together),
repairs of the first version (track/e-check).

## 1. Heat over time (Thermal study)

- **Does**: Study Settings of a Thermal study: tick **Heat over Time**, type the start temperature, how long, how many
  moments. Solve. Fusion has no such thing (its Thermal study is steady), so the words and the place are ours.
- **Gets**: the start and every moment as results. A bar in the view with a **time slider** and Play (one colour scale
  for all moments). **Heat Curve**: click points of the part, their temperatures are drawn over the time. Type a
  temperature: "Reached first after 2 min 10 s, everywhere after 5 min 3 s", and the same for each point. In
  the results: whether it had settled at the end, and if not, about when it would.
- **Inside**: `*HEAT TRANSFER, DIRECT` with even steps; solved twice, the second time with half the steps. The two give
  the difference that the steps make (said when it is large) and a better value (Richardson). Needs density and
  specific heat: a table with sources (`material.SPECIFIC_HEAT`) where FreeCAD's cards have none or another material's. A
  moment is a result set like a mode ("t5"), all on one mesh.
- **Proof**: a wall, a long bar and a sphere put into another temperature and into moving air, against the series
  solutions (Heisler's charts are drawn from them); a small lump; heat taken up = heat that went in.
- **Left out**: loads that change with time, stress over time, melting, radiation between parts.

## 2. Load cases and mesh refinement for the other types

- **Does**: New / Clone Load Case in Thermal, Thermal Stress and Modal, as in Static Stress. Adaptive Mesh Refinement in
  the same three, judged by the hottest place or the heat flux (Thermal), the stresses too (Thermal Stress), the first
  frequency (Modal).
- **Inside**: every case on the same mesh, one after the other. The legend lists the cases, or "Load Case 2, Mode 1: 81 Hz".
- **Proof**: each case equals the same study with only that case; refinement comes nearer to the formula than the
  first mesh.
- **Left out**: Buckling (its cases would need three solves each), modes compared between cases.

## 3. Shaking

- **Does**: Modal with Compute Preloaded Modes finds the hum under a load (there since version 1; now proven on a
  tightened wire and switched on with one click from the pre-check's note). New: **Shake at a Frequency** in Study
  Settings: the loads swing to and fro at e.g. 50 Hz with a damping of e.g. 2 %.
- **Gets**: how far every place moves and how high the stress goes at that frequency, a curve over the frequencies with
  its peaks, and in words: "At 50 Hz it moves up to 0.12 mm, 3.4 times as far as under the same load at rest."
- **Inside**: the modes of the solve added up with their damping, plus the part of the static solution that the
  modes left out miss. Checked in the tests against CalculiX's own `*STEADY STATE DYNAMICS`.
- **Proof**: a mass on a spring (textbook): at rest, below, at and above its frequency.

## 4. A 3D-printed part

- **Does**: Study Materials: a body is **3D-printed**: infill %, walls, line width, layer direction. The layers' direction
  is drawn on the part.
- **Gets**: a softer and weaker material, weaker across the layers, and everywhere the word **estimate** with the
  sources of the numbers.
- **Inside**: solid share of the cross-section from walls and infill, stiffness and strength from it (Gibson-Ashby and
  published tests), different along and across the layers (`*ELASTIC, TYPE=ENGINEERING CONSTANTS` with an orientation).
- **Proof**: a bar along and across the layers gives the numbers put in; published bending tests in the right range.
- **Left out**: the real tool path, the pattern's own directions, warping, the slicer's settings read from a file.

## Every item

Window, AI tools (existing ones take the new settings), help pages, undo, save and reopen, an older study not out of
date, inches and °F, tests without a window; one window check `paced_by="state"` where the window has something new.
