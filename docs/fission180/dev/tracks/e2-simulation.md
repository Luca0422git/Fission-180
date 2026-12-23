# Track E, second version: heat over time, shaking, 3D-printed parts

Branch `track/e2-simulation`. Nothing of it is in `develop`. Spec: [briefs/track-e2.md](../briefs/track-e2.md); every number and
source: [parity/simulation.md](../../parity/simulation.md), from "Heat over time" on.

All four parts of the order are done:

| New | The question it answers |
|---|---|
| **Heat over Time** | How long until it is hot? A slider plays the time; a clicked point gets its curve and "reaches 60 °C after 12 min" |
| **Load cases and Adaptive Mesh Refinement** for Vibration and Heat | Summer and winter, or two loads, in one study; the mesh gets finer where it matters by itself |
| **Shake at a Frequency** | A motor shakes it 50 times a second: how far does it swing? And a tightened wire hums higher |
| **3D-printed** | The part is not solid plastic: infill, walls, and layers that come apart. An **estimate** |

## Look at it in five minutes

1. New design. CREATE > Box: 200 x 20 x 10 mm, OK (it is steel). Workspace button > SIMULATION, **Static Stress**, Create Study.
2. CONSTRAINTS: click one small end face, OK. LOADS > Structural Loads: click the other end face, 10 N, downwards, OK.
3. MATERIALS > Study Materials: pick **PLA**, OK. Solve: lowest safety factor about 6.3.
4. Study Materials again: tick **3D-printed**. Brown lines on the bar show the layers. OK, Solve: about 1.8, and it bends three
   times as far. Now set **Up on the Printer** to X (printed standing up) and solve: about 0.9. It breaks between two layers.
5. STUDY > New Simulation Study > **Modal Frequencies**, hold the same end, the same 10 N. MANAGE > Settings: tick **Shake at a
   Frequency**, 150 Hz. Solve: "Swings 0.169 mm at 150 Hz". RESULT > INSPECT > **Shake Curve** shows the peak at 204 Hz.
6. New study, **Thermal**: 100 °C on one end; Convection of 50 on the top. Settings: **Heat over Time**, 1 hour. Solve, drag the time
   slider, then INSPECT > **Heat Curve** and click the cold end.

With Claude connected: "How long until the far end of this bar is at 40 °C?" or "Is this bracket strong enough printed in PETG with 30 % infill?"

## The proof (numbers from outside, beside Fission 180's)

- **Heat over time** against the textbook series: wall 0.06 %, a wall suddenly hot 0.33 %, bar 0.48 %, ball 0.30 % off at worst.
- **Load cases**: each case is the same as a study of its own. **Refinement**: a strip's error went from 1.57 to 0.74 %.
- **Shaking**: one mass on a spring 0.0 %; a tightened strip's hum 0.15 %; CalculiX's own method gives the same everywhere.
- **3D print**: a published test of PLA at 25 % infill measured 0.47 of the full print's stiffness, Fission 180 says 0.51; its weight
  0.60 measured, 0.61 here. Along, across and slanted to the layers the solver gives back exactly what was put in.

Run after joining `track/all`: Static Stress (256 and 228 checks), connectors, the 31 published benchmarks, the mistakes, load cases,
heat over time, shaking and prints; all 58 window tests with a simulation in them; the AI's 59 calls. None fails. Not run: the
program's whole test suite, and nothing on Windows.

## The freeze with many parts is gone

Creating a study in a design of 18 parts held the window for over 3 minutes: to see which parts touch, every face of a rail was
measured against every face of every screw. Now only near faces are (`body_gap.py`): 4 s for 18 parts, 13 s for 60, then under 1 s when one part
moves. Past one second a window shows how far it is, and Cancel leaves no study behind. Also for Automatic Contacts,
Contact Manager, Pre-check, Interference and the AI. The same contacts, gaps and overlaps as before on 22 assemblies (`body_gap_check`).

## Still wrong or missing

- **The print's numbers need one look by a person.** The papers' sites are blocked here: I could only read what search results quoted
  from them. The list with its sources is in the parity document, "3D-printed bodies".
- A print whose walls are thinner than the mesh's elements bends 10 to 35 % too much (a note says so; it errs to the safe side). Its safety colours
  look grainy. The infill's pattern is not known to the program; slanted printing only through the AI.
- A printed body gets a fine mesh: 20 to 60 seconds instead of a few.
- Structural Buckling has load cases now, but no refinement. Loads stay the same over time; no stress over time.
- One damping value for all vibrations: 2 % is a rough guess, near a resonance the answer depends on it.

## What I decided

- An inch design shows the print settings in inches too; `0.45 mm` can be typed. Without a known value the weaker one counts.
- "Across the layers" has a strength of its own; the safety factor is the worse of plastic and layers.
- The branch is joined with `track/all` (2026-12-23) and has both sides: the 13 repairs of track e-check also work in load cases,
  heat over time, shaking and prints (`sim_cases_check`: a bolt warm in one case only, numbers of a millionth, a Remote on a fine face).
- An inch design tells stored heat in BTU. The look pictures (`look_baseline`) show no simulation: they still match, none was taken again.
- No new library, no change to FreeCAD's own files.
