# Track E2, checked: simulation, second round

Pushed to `track/e-check` (the only branch this session may push to), on top of `track/all`, joined with `track/e2-simulation`.

## New

1. **A mesh too coarse for thin walls is said before the solve**, with the size to choose: "Lid's walls are about 2 mm thick and its mesh
   elements about 12 mm long: too coarse for them, so it seems stiffer than it is ... Set the Average Element Size to 4.1 mm or less".
   Measured on eleven shapes first: a housing at 12 mm is 22 % too stiff, at the proposed 4.1 mm within 5 %. Ribbed plates, angles and
   strips held at one end stay within 4 % whatever the size, and get no warning in Static Stress. With "Size elements to thin walls" on, as
   it is at first, none of the shapes tried gets one. Table: `parity/simulation.md`, "Coarse meshes on thin walls".
2. **Heat goes through a bolt** in Thermal Stress: 19.63 W for a 10 mm steel bolt, 20 mm long, 100 degrees between its ends; the formula k A / L says the
   same to 0.01 %. A part that only a bolt cools can now be solved. A note says how much flows, and from which end.

3. **Heat over time, load cases, shaking and 3D-printed bodies (`track/e2-simulation`) checked, on the code joined with everything here.**
   Every number held but one sentence (below). Fourteen cases of my own (`sim_second_check`), none of them in its own tests:

| What | Paper | Off |
|---|---|---|
| Long bar suddenly hot, in hot air, heated evenly (Incropera, half-infinite wall) | 32 to 100 °C | 0.0 % |
| A small block that heats itself, with and without air; heat in it 1200 J | 12 moments | at most 0.05 % |
| "It settles after": a thin and a thick part together | 1228 s | -1.1, +1.3 % |
| Load cases: A and B together = A + B, at every node, heat and stress | - | below 0.01 % |
| Cantilever shaken at its end, below, between and above its modes (Bishop and Johnson) | 0.24 to 0.005 mm | at most 1.0 % |
| Its holding shaken at the first mode, 2 % damping | 4.790 mm | 0.0 % |
| Print of infill only; layers 0, 30, 60, 90 degrees to the pull | its own law | 0.0 %; at most 1.0 % |
| Print with solid top layers as a sandwich beam, bent | 2.17 mm | +8 % (to the safe side; the mesh's) |
| Printed column: buckling, vibration, held and warmed | Euler and others | at most 0.5 % |

   **Was wrong, is right now:** shaken faster than the vibrations that were looked for (the first 100 at most), a part was told "The nearest vibration of
   its own is at 15.9 kHz, 60 % away" at 40 kHz, though others can lie between. Now an amber TAKE CARE, and no nearest one is named.

   **Is the print estimate on the safe side?** In all seven bent bars tried, yes: safety factors 3.4 to 4.8 where a sandwich beam on paper gives 5.7 to 6.7 (PLA at 35.9 MPa then)
   (layers across the pull: 1.6 for 2.4), so up to 45 % too careful. At 100 % infill 5 % below paper. Infill's stiffness and strength stay below the
   theoretical upper bound (Hashin and Shtrikman) at every infill, and 100 % gives the solid's numbers. This tests the formulas, not a real print.

   **Few time steps:** two moments for the whole time are at most 0.4 of 100 degrees off. **Solver files:** no number over 20 characters.

   Also held: impossible settings, a material without a specific heat, printed steel, undo, clone, save and reopen, the report, 59 AI calls.
   Repaired too: heat over time at "Start" said "has taken up 31.3 J since the start" (it is 0); the note on a print's thin walls said "up to
   about 25 %", but 37 bars measured gave 16 to 82 % by the elements' size: it now says 20, 35, 50, 70 or 85.
4. **The lower strength counts.** Ten cards (PLA 35.9 over 26.4 MPa, ABS, PET, polycarbonate, acetal, both rubbers, silicone, foam, leather) have
   a yield strength above the ultimate one. The safety factor used the higher: PLA pulled at 30 MPa said 1.2, though it breaks at 26.4. Now it uses the
   lower, solid or printed, in all study types and load cases, and says so in Study Materials (both numbers shown), Results Details, Solver Data,
   the report and the AI's answers. Steel is as before. Such a study solved earlier says "out of date": solve it again. The cards are untouched.

## Not in it

- One thickness is taken for a whole body: a thin wall on a thick block gets no warning.
- A Thermal study still takes no connectors, so its bolts carry no heat; Thermal Stress does.
- A real bolted joint resists heat where the faces meet; here it does not, so a real bolt carries less.

## See it

SIMULATION, a study on any thin box; Study Settings > Mesh: "Size elements to thin walls" off, Average Element Size 12 mm; the Pre-check light
turns amber: click it.
