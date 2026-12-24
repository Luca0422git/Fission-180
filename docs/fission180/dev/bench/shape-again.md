# Shape Optimization: whole studies with the crease rule

`shape_study_check` parts run whole and unchanged on 9c1fc48c02d (FreeCAD 1.1.4, two cores), 24 December 2026. All checks of all parts ok (whole 13, thin 8, bracket 12, ways 12, sharp 4). Wanted: safety 2. "surely": the factor without the careful number at a crease nobody can judge. Shape Optimization makes no editable form.

| Part | Weight (g) | Of the whole | Safety | surely | Colour | Only by an unsettled crease | Tries | Seconds | Decides |
|---|---|---|---|---|---|---|---|---|---|
| whole | 221.2 | 35.0 % | 8.289 | 8.289 | green | no | 1 | 75.3 | Load Case 1: 25.0 MPa at [0.0, 20.0, 40.0], at the edge of what Fixed 1 holds (there 30.71 MPa, grown 1.16 times) |
| thin | 76.0 | 12.0 % | 1.959 | 2.163 | amber | yes | 1 | 111.5 | Load Case 1: 105.7 MPa at [58.0204, 9.9428, 37.0401], in a crease of 20.1 degrees between two faces of its skin (at one point there 85.22 MPa) |
| bracket | 297.8 | 35.2 % | 1.984 | 3.969 | amber | yes | 1 | 710.1 | Load Case 1: 104.3 MPa at [19.5227, 16.4577, 27.5178], in a crease of 72.4 degrees between two faces of its skin (at one point there 121.4 MPa) |
| ways cut | 252.8 | 40.0 % | 6.990 | 6.990 | green | no | 1 | 109.2 | Load Case 1: 29.6 MPa at [0.0, 0.0, 0.0], at the edge of what Fixed 1 holds (there 35.22 MPa, grown 1.17 times) |
| ways mill | 252.8 | 40.0 % | 9.526 | 9.526 | green | no | 1 | 82.2 | Load Case 1: 21.7 MPa at [0.0, 20.0, 0.0], at the edge of what Fixed 1 holds (there 27.24 MPa, grown 1.17 times) |
| ways print | 252.2 | 39.9 % | 6.309 | 7.170 | green | no | 1 | 81.8 | Load Case 1: 32.8 MPa at [92.89, 9.9659, 9.2136], in a crease of 37.1 degrees between two faces of its skin (at one point there 28.15 MPa) |
| sharp | 296.5 | 35.2 % | 2.913 | 2.913 | green | no | 1 | 503.4 | Load Case 1: 71.1 MPa at [20.0, 29.1396, 20.0], away from held edges |

## What each said

- **whole 1** (`again-shape-whole-1.FCStd`, kept on the benchmark machine): Strong enough: safety factor 8.29, wanted 2.
  - The thinnest place is only 2.8 mm (at 1.41, 10.3, 24 mm), the ribs were to be 5 mm: too little weight for cubes this big.
  - Right at the edge of what Fixed 1 holds (at 0, 20, 40 mm) the calculated safety factor is 6.74, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 8.29. Check the bolt and what it presses on separately.
- **thin 1** (`again-shape-thin-1.FCStd`, kept on the benchmark machine): Close to the limit: the safety factor is somewhere between 1.96 and 2.16, wanted 2. The stress there has no settled value: the faces of the new skin are wide there against the thickness of the part.
  - The ribs are only about two cubes (3.3 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.1 mm show them better.
  - For its weight this part is 14 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.
  - The thinnest place is only 1.8 mm (at 99.1, 17.2, 21.5 mm), the ribs were to be 3.3 mm: too little weight for cubes this big.
  - The highest stress (at 58, 9.94, 37 mm) has no settled value: the faces of the new skin are wide there against the thickness of the part. So it counts with a careful number, 106 MPa. A fillet there helps.
- **bracket 1** (`again-shape-bracket-1.FCStd`, kept on the benchmark machine): Close to the limit: the safety factor is somewhere between 1.98 and 3.97, wanted 2. The stress there has no settled value: two faces of the new skin meet there in a corner as sharp as 108 degrees.
  - The body as a whole is as stiff as worked out, but one small place (at 19.5, 16.5, 27.5 mm) works much harder than estimated (safety factor 1.98, estimated 4.25).
  - 15 % of the shape is thinner than the 5 mm its ribs should have: let more material stay, or use cubes smaller than 2.5 mm.
  - The ribs are only about two cubes (5 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.7 mm show them better.
  - This close to the limit the check was made 3 times, each time with a finer mesh: safety factor 2.43, 2.03 and 1.98. The lowest one counts.
  - The highest stress (at 19.5, 16.5, 27.5 mm) has no settled value: two faces of the new skin meet there in a corner as sharp as 108 degrees. So it counts with a careful number, 104 MPa. A fillet there helps.
- **ways 1** (`again-shape-ways-1.FCStd`, kept on the benchmark machine): Strong enough: safety factor 6.99, wanted 2.
  - 6 % of the shape is thinner than the 5 mm its ribs should have: let more material stay, or use cubes smaller than 2.5 mm.
  - The ribs are only about two cubes (5 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.7 mm show them better.
  - For its weight this part is 18 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.
  - Right at the edge of what Fixed 1 holds (at 0, 0, 0 mm) the calculated safety factor is 5.88, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 6.99. Check the bolt and what it presses on separately.
- **ways 2** (`again-shape-ways-2.FCStd`, kept on the benchmark machine): Strong enough: safety factor 9.53, wanted 2.
  - The thinnest place is only 2.8 mm (at 1.38, 13.5, 16.5 mm), the ribs were to be 5 mm: too little weight for cubes this big.
  - Right at the edge of what Fixed 1 holds (at 0, 20, 0 mm) the calculated safety factor is 7.6, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 9.53. Check the bolt and what it presses on separately.
- **ways 3** (`again-shape-ways-3.FCStd`, kept on the benchmark machine): Strong enough: safety factor 6.31, wanted 2.
  - The ribs are only about two cubes (5 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.7 mm show them better.
  - The thinnest place is only 1.5 mm (at 35.9, 1.18, 39.3 mm), the ribs were to be 5 mm: too little weight for cubes this big.
  - The highest stress (at 92.9, 9.97, 9.21 mm) has no settled value: the faces of the new skin are wide there against the thickness of the part. So it counts with a careful number, 32.8 MPa. A fillet there helps.
- **sharp 1** (`again-shape-sharp-1.FCStd`, kept on the benchmark machine): Strong enough: safety factor 2.91, wanted 2.
  - The highest stress is at a sharp inside corner of the original (at 20, 29.1, 20 mm): the number there depends on the mesh. A fillet there makes the part stronger and the number reliable.
  - 16 % of the shape is thinner than the 5 mm its ribs should have: let more material stay, or use cubes smaller than 2.5 mm.
  - The ribs are only about two cubes (5 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.7 mm show them better.
  - Fission 180 made 1 curved mesh element straight-sided: at tight curves it would have turned inside out.
