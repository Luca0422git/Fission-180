# Generative Design: real runs, round 4

Commit: `a036cf94979a46be66912001c3ee774541291b75` (`next/gen-f`; body step 2aa8652dc39) for `cut` and `mill`; `1a299c96ead64c684aa14dcf5371b4d28214acbe` (new lightest search, third mesh for a narrow pass) for `cut2` (= cut once more), print, free, pair, gravity and bracket, FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| cut | finished | 21 | 0 | Outcome 1 | 46.84 | 2.35 (asked 2) | 2.06 -> 1.72, 2.35 -> 2.36, 2.37 -> 2.35, 2.36 -> 2.35 | 5 | meets:  | 902.3 |
| mill | finished | 21 | 0 | Outcome 1 | 52.4 | 2.28 (asked 2) | 2.4 -> 2.42, 2.35 -> 2.4, 2.31 -> 2.28 | 3 | meets:  | 1428.9 |
| cut2 | running | 0 | 0 | | | | |  | |  |
| print | waiting | 0 | 0 | | | | |  | |  |
| free | waiting | 0 | 0 | | | | |  | |  |
| pair | waiting | 0 | 0 | | | | |  | |  |
| gravity | waiting | 0 | 0 | | | | |  | |  |
| bracket | waiting | 0 | 0 | | | | |  | |  |

## Where each weight tried has its highest stress

| Run | Body | Safety factor (estimate) | Weight (g) | Highest stress, place and distance to a kept body |
|---|---|---|---|---|
| cut | outcome 1, body 1 of shape 1 | 1.53 (1.81) | 40.14 | 180.6 MPa, is at 3.98, -0.424, 10 (0.000032 mm from the surface of Left) |
| cut | outcome 1, body 2 of shape 1 | 1.72 (1.81) | 45.33 | 160.8 MPa, is at 4, 0.19, 0 (0 mm from the surface of Left) |
| cut | outcome 1, body 3 of shape 2 | 2.35 (1.78) | 49.69 | 117.5 MPa, is at 3.96, 0.557, 10 (0.000029 mm from the surface of Left) |
| cut | outcome 1, body 4 of shape 2 | 2.35 (1.78) | 48.84 | 117.7 MPa, is at 3.97, -0.507, 10 (0 mm from the surface of Left) |
| cut | outcome 1, body 5 of shape 2 | 2.35 (1.78) | 46.84 | 117.4 MPa, is at 4, -0.0518, 0 (0 mm from the surface of Left) |
| mill | outcome 1, body 1 of shape 1 | 2.4 (2.67) | 72.41 | 115 MPa, is at 4, 0.199, 0 (0.000027 mm from the surface of Left) |
| mill | outcome 1, body 2 of shape 2 | 2.35 (2.57) | 61.61 | 117.5 MPa, is at 3.98, 0.398, 0 (0.00002 mm from the surface of Left) |
| mill | outcome 1, body 3 of shape 3 | 2.28 (2.45) | 52.4 | 121 MPa, is at 3.93, 0.76, 0 (0.000014 mm from the surface of Left) |

## Every check of a body

make: which of the bodies made (`make-N` in the kept inputs). Stress is the one that counted. Decided by: outside the rims' bands, a rim at its cap (1.10 times the stress outside), or a rim in full. Seconds: from start to end, and what its solves took. Held rims, those at the deciding place first: how much the mean along the rim grew on the finer mesh (times), and how much of it counts (share).

| Run | make | State | Weight (g) | Safety factor | Stress (MPa) | At | Evenness of its element | Solves | Seconds (solving) | Decided by | Held rims |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cut | 1 | done | 40.14 | 1.53 | 180.6 | 3.98, -0.424, 10 | 0.15 | 2 | 26.0 (25) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 226.7, mean grew 1.167, share 0.00, counted 180.6 (outside 164.2 MPa) | Fixed 1, case 1: 226.7 MPa, times 1.17, share 0; Fixed 1, case 2: 37.86 MPa, times 1, share 1 |
| cut | 2 | done | 45.33 | 2.06 | 134 | 4, 0.153, 0 | 0.3 | 2 | 23.7 (22.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 230.8, mean grew 1.170, share 0.00, counted 134.0 (outside 121.9 MPa) | Fixed 1, case 1: 230.8 MPa, times 1.17, share 0; Fixed 1, case 2: 35.9 MPa, times 1.01, share 1 |
| cut | 2 (finer mesh) | done | 45.33 | 1.72 | 160.8 | 4, 0.19, 0 | 0.22 | 1 | 24.2 (23.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 300.8, mean grew 1.170, share 0.00, counted 160.8 (outside 146.1 MPa) | Fixed 1, case 1: 300.8 MPa, times 1.17, share 0; Fixed 1, case 2: 36.12 MPa, times 1.01, share 1 |
| cut | 3 | done | 49.69 | 2.35 | 117.5 | 3.96, 0.557, 10 | 0.29 | 2 | 27.3 (26.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 249.4, mean grew 1.174, share 0.00, counted 117.5 (outside 106.8 MPa) | Fixed 1, case 1: 249.4 MPa, times 1.17, share 0; Fixed 1, case 2: 36.58 MPa, times 1.01, share 1 |
| cut | 3 (finer mesh) | done | 49.69 | 2.36 | 117.1 | 4, 0.172, 10 | 0.26 | 1 | 34.6 (33.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 331.8, mean grew 1.174, share 0.00, counted 117.1 (outside 106.5 MPa) | Fixed 1, case 1: 331.8 MPa, times 1.17, share 0; Fixed 1, case 2: 36.8 MPa, times 1.01, share 1 |
| cut | 4 | done | 48.84 | 2.37 | 116.2 | 3.99, -0.282, 10 | 0.24 | 2 | 31.1 (30) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 249.0, mean grew 1.238, share 0.00, counted 116.2 (outside 105.6 MPa) | Fixed 1, case 1: 249 MPa, times 1.24, share 0; Fixed 1, case 2: 36.57 MPa, times 1.01, share 1 |
| cut | 4 (finer mesh) | done | 48.84 | 2.35 | 117.7 | 3.97, -0.507, 10 | 0.33 | 1 | 50.9 (49.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 328.5, mean grew 1.238, share 0.00, counted 117.7 (outside 107.0 MPa) | Fixed 1, case 1: 328.5 MPa, times 1.24, share 0; Fixed 1, case 2: 36.71 MPa, times 1.01, share 1 |
| cut | 5 | done | 46.84 | 2.36 | 116.9 | 3.99, -0.259, 0 | 0.25 | 2 | 29.1 (28) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 252.5, mean grew 1.244, share 0.00, counted 116.9 (outside 106.3 MPa) | Fixed 1, case 1: 252.5 MPa, times 1.24, share 0; Fixed 1, case 2: 36.53 MPa, times 1.01, share 1 |
| cut | 5 (finer mesh) | done | 46.84 | 2.35 | 117.4 | 4, -0.0518, 0 | 0.25 | 1 | 34.9 (34) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 314.2, mean grew 1.244, share 0.00, counted 117.4 (outside 106.7 MPa) | Fixed 1, case 1: 314.2 MPa, times 1.24, share 0; Fixed 1, case 2: 36.91 MPa, times 1.01, share 1 |
| cut | 6 | done | 46.74 | 2.37 | 116.3 | 4, 0.189, 0 | 0.26 | 2 | 29.1 (27.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 235.1, mean grew 1.224, share 0.00, counted 116.3 (outside 105.7 MPa) | Fixed 1, case 1: 235.1 MPa, times 1.22, share 0; Fixed 1, case 2: 36.52 MPa, times 1.01, share 1 |
| mill | 1 | done | 72.41 | 2.4 | 115 | 4, 0.199, 0 | 0.24 | 2 | 45.3 (43.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 219.7, mean grew 1.236, share 0.00, counted 115.0 (outside 104.5 MPa) | Fixed 1, case 1: 219.7 MPa, times 1.24, share 0; Fixed 1, case 2: 36.46 MPa, times 1.01, share 1 |
| mill | 1 (finer mesh) | done | 72.41 | 2.42 | 113.9 | 3.99, 0.287, 0 | 0.32 | 1 | 70.4 (68.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 263.6, mean grew 1.236, share 0.00, counted 113.9 (outside 103.5 MPa) | Fixed 1, case 1: 263.6 MPa, times 1.24, share 0; Fixed 1, case 2: 36.71 MPa, times 1.01, share 1 |
| mill | 2 | done | 61.61 | 2.35 | 117.5 | 3.98, 0.398, 0 | 0.17 | 2 | 63.4 (59.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 224.2, mean grew 1.206, share 0.00, counted 117.5 (outside 106.8 MPa) | Fixed 1, case 1: 224.2 MPa, times 1.21, share 0; Fixed 1, case 2: 36.57 MPa, times 1.01, share 1 |
| mill | 2 (finer mesh) | done | 61.61 | 2.4 | 115 | 3.95, 0.626, 0 | 0.24 | 1 | 98.6 (96) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 283.7, mean grew 1.206, share 0.00, counted 115.0 (outside 104.5 MPa) | Fixed 1, case 1: 283.7 MPa, times 1.21, share 0; Fixed 1, case 2: 36.82 MPa, times 1.01, share 1 |
| mill | 3 | done | 52.4 | 2.31 | 119.4 | 3.96, 0.596, 0 | 0.21 | 2 | 51.5 (48.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 232.6, mean grew 1.237, share 0.00, counted 119.4 (outside 108.6 MPa) | Fixed 1, case 1: 232.6 MPa, times 1.24, share 0; Fixed 1, case 2: 35.56 MPa, times 1.01, share 1 |
| mill | 3 (finer mesh) | done | 52.4 | 2.28 | 121 | 3.93, 0.76, 0 | 0.24 | 1 | 66.8 (64.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 296.8, mean grew 1.237, share 0.00, counted 121.0 (outside 110.0 MPa) | Fixed 1, case 1: 296.8 MPa, times 1.24, share 0; Fixed 1, case 2: 35.59 MPa, times 1.01, share 1 |
| mill | 3 | done | 52.36 | 2.31 | 119.3 | 3.98, 0.398, 0 | 0.15 | 2 | 67.1 (65) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 238.7, mean grew 1.217, share 0.00, counted 119.3 (outside 108.4 MPa) | Fixed 1, case 1: 238.7 MPa, times 1.22, share 0; Fixed 1, case 2: 35.51 MPa, times 1.01, share 1 |

## Editable forms

- `generative form cut, Outcome 1: As an editable form: safety factor 2.37, 46.74 g.`
- `generative form mill, Outcome 1: As an editable form: safety factor 2.31, 52.36 g.`

## Does it settle? The chosen body, saved by the run, on four ever finer meshes

Made afterwards from the saved design with the check of 1a299c96ead (a script outside the repository), elements 0.6 times as long each time in the setting and about half as long at the places that decide. Under each mesh: the edges within 1.5 mm of the highest stress OUTSIDE the held rims: (mm away, degrees between its faces, inside or outside corner, length, [face area, kind]).

None yet.

## Passes where a finer mesh raised the stress by more than the room left

Rise: safety factor before / after - 1; room: the lower safety factor / what was asked - 1. Both the program's own finer check and the half-size spot check are looked at.

- cut make-2, own finer check: safety 2.059 -> 1.717 (rise +19.9 %, room -14.2 %), stress there 160.8 MPa at 4, 0.19, 0 (Load Case 1), nodes 27593 -> 38508 (does not pass)
- cut make-3, own finer check: safety 2.348 -> 2.357 (rise -0.4 %, room +17.4 %), stress there 117.1 MPa at 4, 0.172, 10 (Load Case 1), nodes 29753 -> 50233
- cut make-4, own finer check: safety 2.375 -> 2.345 (rise +1.3 %, room +17.3 %), stress there 117.7 MPa at 3.97, -0.507, 10 (Load Case 1), nodes 30634 -> 50098
- cut make-5, own finer check: safety 2.361 -> 2.352 (rise +0.4 %, room +17.6 %), stress there 117.4 MPa at 4, -0.0518, 0 (Load Case 1), nodes 27625 -> 40906
- mill make-1, own finer check: safety 2.400 -> 2.423 (rise -0.9 %, room +20.0 %), stress there 113.9 MPa at 3.99, 0.287, 0 (Load Case 1), nodes 38525 -> 62576
- mill make-2, own finer check: safety 2.350 -> 2.400 (rise -2.1 %, room +17.5 %), stress there 115.0 MPa at 3.95, 0.626, 0 (Load Case 1), nodes 41301 -> 63543
- mill make-3, own finer check: safety 2.311 -> 2.281 (rise +1.3 %, room +14.1 %), stress there 121.0 MPa at 3.93, 0.76, 0 (Load Case 1), nodes 42779 -> 64922

## Notes of the outcomes

- cut, Outcome 1: It is cut from one sheet 10 mm thick: as thick as what the kept bodies share along Z.
- cut, Outcome 1: 5 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- cut, Outcome 1: It is stronger than asked, a safety factor of 2.35 for 2: the next lighter one, 45.3 g, did not hold.
- cut, Outcome 1: Its ribs were made evenly thinner after the search, until the Static Stress study was content: 4.9 % less weight in all.
- cut, Outcome 1: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- cut, Outcome 1: This close to the limit the check was made twice: safety factor 2.36, and 2.35 with a finer mesh. The lower one counts.
- cut, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, -0.0518, 0 mm) the calculated safety factor is 0.878, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.35. Check the bolt and what it presses on separately.
- mill, Outcome 1: 3 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- mill, Outcome 1: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- mill, Outcome 1: This close to the limit the check was made twice: safety factor 2.31, and 2.28 with a finer mesh. The lower one counts.
- mill, Outcome 1: Right at the edge of what Fixed 1 holds (at 3.93, 0.76, 0 mm) the calculated safety factor is 0.93, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.28. Check the bolt and what it presses on separately.
- mill, Outcome 1: Fission 180 made 12 curved mesh elements straight-sided: at tight curves they would have turned inside out.

## Bodies left out, refused, or repeated, and what the search did then

- cut: [Fission 180] Generative Study 1: outcome 1, shape 2 cannot be made 43.82 g heavy (46.84 g was checked)
- cut: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %
- mill: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %

## BAD lines in full

None so far.

## cut: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, the estimate on cubes sees no part that is strong enough; it starts with half of the space and the study decides: Even the whole part only reaches a safety factor of about 1.8, not 2.6: use a stronger material, a smaller load or more room.
[Fission 180] Generative Study 1: outcome 1, a search for 40 g
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 12451 nodes, max von Mises 187.1 MPa, max displacement 0.4787 mm
[Fission 180] simulation Study 1 - Static Stress solved: 12451 nodes, max von Mises 54.71 MPa, max displacement 0.1026 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29428 nodes, max von Mises 226.7 MPa, max displacement 0.4788 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29428 nodes, max von Mises 52.34 MPa, max displacement 0.1027 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.53 (estimate 1.81), movement 0.4788 mm (estimate 0.4118), 40.14 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 180.6 MPa, is at 3.98, -0.424, 10 (0.000032 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 45.33 g, the same shape
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 13030 nodes, max von Mises 195.8 MPa, max displacement 0.3699 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13030 nodes, max von Mises 35.86 MPa, max displacement 0.06722 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27593 nodes, max von Mises 230.8 MPa, max displacement 0.37 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27593 nodes, max von Mises 35.9 MPa, max displacement 0.06722 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 38508 nodes, max von Mises 300.8 MPa, max displacement 0.3706 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38508 nodes, max von Mises 38.65 MPa, max displacement 0.06745 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.122, 0.171, before 0.293, 0.348
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 1.72, before 2.06
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 1.72 (estimate 1.81), movement 0.3706 mm (estimate 0.4118), 45.33 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 160.8 MPa, is at 4, 0.19, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 49.24 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 49.24 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 16132 nodes, max von Mises 209.5 MPa, max displacement 0.332 mm
[Fission 180] simulation Study 1 - Static Stress solved: 16132 nodes, max von Mises 36.6 MPa, max displacement 0.05227 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29753 nodes, max von Mises 249.4 MPa, max displacement 0.332 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29753 nodes, max von Mises 36.58 MPa, max displacement 0.05227 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 50233 nodes, max von Mises 331.8 MPa, max displacement 0.3325 mm
[Fission 180] simulation Study 1 - Static Stress solved: 50233 nodes, max von Mises 36.8 MPa, max displacement 0.05241 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.118, 0.196, before 0.25, 0.384
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.36, before 2.35
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 2: safety factor 2.35 (estimate 1.78), movement 0.3325 mm (estimate 0.3572), 49.69 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.5 MPa, is at 3.96, 0.557, 10 (0.000029 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 48.62 g, the same shape
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 15059 nodes, max von Mises 177.9 MPa, max displacement 0.3341 mm
[Fission 180] simulation Study 1 - Static Stress solved: 15059 nodes, max von Mises 36.32 MPa, max displacement 0.05383 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30634 nodes, max von Mises 249 MPa, max displacement 0.3342 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30634 nodes, max von Mises 36.57 MPa, max displacement 0.05381 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 50098 nodes, max von Mises 328.5 MPa, max displacement 0.3345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 50098 nodes, max von Mises 36.71 MPa, max displacement 0.05396 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.116, 0.189, before 0.259, 0.388
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.35, before 2.37
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 2: safety factor 2.35 (estimate 1.78), movement 0.3345 mm (estimate 0.3572), 48.84 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.7 MPa, is at 3.97, -0.507, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.8 g, the same shape
KEPT inputs of make-5
[Fission 180] simulation Study 1 - Static Stress solved: 13062 nodes, max von Mises 192.2 MPa, max displacement 0.3372 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13062 nodes, max von Mises 36.2 MPa, max displacement 0.05926 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27625 nodes, max von Mises 252.5 MPa, max displacement 0.3373 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27625 nodes, max von Mises 36.53 MPa, max displacement 0.0593 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 40906 nodes, max von Mises 314.2 MPa, max displacement 0.3377 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40906 nodes, max von Mises 36.91 MPa, max displacement 0.05944 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.0958, 0.125, before 0.252, 0.332
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.35, before 2.36
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 2: safety factor 2.35 (estimate 1.78), movement 0.3377 mm (estimate 0.3572), 46.84 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.4 MPa, is at 4, -0.0518, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 43.82 g, the same shape
KEPT inputs of make-6
[Fission 180] Generative Study 1: outcome 1, shape 2 cannot be made 43.82 g heavy (46.84 g was checked)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] the form: form of 662 faces: valid True, 1 solids, volume 0.00 % off, holes -2 of -2
[Fission 180] simulation Study 1 - Static Stress solved: 13272 nodes, max von Mises 186.6 MPa, max displacement 0.338 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13272 nodes, max von Mises 36.27 MPa, max displacement 0.05974 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28927 nodes, max von Mises 235.1 MPa, max displacement 0.3381 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28927 nodes, max von Mises 36.52 MPa, max displacement 0.05966 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: done in 890 s
generative real task Cutting along Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 890 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04684195685757863, 'safety': 2.3516407935015566, 'movement': 0.3376944191305775, 'stress': 117.36486318943308, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'One outline all through.'}}
generative real ok Outcome 1: one valid closed solid 65 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so One outline all through.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.0 s, 17349 mm3 (the outcome: 17349)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form cut, Outcome 1: As an editable form: safety factor 2.37, 46.74 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 3.1 s, 17313 mm3 (the outcome: 17349)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 1.65 MB
generative real done 21
```

## mill: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 22720 nodes, max von Mises 183.9 MPa, max displacement 0.2092 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22720 nodes, max von Mises 36.27 MPa, max displacement 0.04385 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38525 nodes, max von Mises 219.7 MPa, max displacement 0.2093 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38525 nodes, max von Mises 36.46 MPa, max displacement 0.04386 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 62576 nodes, max von Mises 263.6 MPa, max displacement 0.21 mm
[Fission 180] simulation Study 1 - Static Stress solved: 62576 nodes, max von Mises 36.71 MPa, max displacement 0.0439 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.161, 0.209, before 0.388, 0.355
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.42, before 2.4
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.4 (estimate 2.67), movement 0.21 mm (estimate 0.189), 72.41 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.134, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 115 MPa, is at 4, 0.199, 0 (0.000027 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 61.55 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 61.55 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 25028 nodes, max von Mises 184.2 MPa, max displacement 0.2068 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25028 nodes, max von Mises 36.4 MPa, max displacement 0.04409 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41301 nodes, max von Mises 224.2 MPa, max displacement 0.2069 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41301 nodes, max von Mises 36.57 MPa, max displacement 0.04411 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 63543 nodes, max von Mises 283.7 MPa, max displacement 0.2077 mm
[Fission 180] simulation Study 1 - Static Stress solved: 63543 nodes, max von Mises 36.82 MPa, max displacement 0.04417 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.159, 0.168, before 0.363, 0.38
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.4, before 2.35
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.35 (estimate 2.57), movement 0.2077 mm (estimate 0.2035), 61.61 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.22, too thin 0.0754, met True: 8 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.5 MPa, is at 3.98, 0.398, 0 (0.00002 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 52.37 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 52.37 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 25347 nodes, max von Mises 188.9 MPa, max displacement 0.2345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25347 nodes, max von Mises 35.43 MPa, max displacement 0.05393 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42779 nodes, max von Mises 232.6 MPa, max displacement 0.2345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42779 nodes, max von Mises 35.73 MPa, max displacement 0.05394 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 64922 nodes, max von Mises 296.8 MPa, max displacement 0.2355 mm
[Fission 180] simulation Study 1 - Static Stress solved: 64922 nodes, max von Mises 35.72 MPa, max displacement 0.05402 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.16, 0.516, before 0.345, 0.801
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.28, before 2.31
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.28 (estimate 2.45), movement 0.2355 mm (estimate 0.236), 52.4 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 121 MPa, is at 3.93, 0.76, 0 (0.000014 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] the form: form of 696 faces: valid True, 1 solids, volume 0.02 % off, holes -2 of -2
[Fission 180] simulation Study 1 - Static Stress solved: 20199 nodes, max von Mises 185.2 MPa, max displacement 0.2348 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20199 nodes, max von Mises 35.52 MPa, max displacement 0.05396 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36840 nodes, max von Mises 238.7 MPa, max displacement 0.2349 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36840 nodes, max von Mises 35.76 MPa, max displacement 0.05398 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: done in 1403 s
generative real task Milling from +Z, -Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 1403 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.05239564280213578, 'safety': 2.281342034696375, 'movement': 0.23548339649649136, 'stress': 120.9814204982783, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'The cutter reaches everything.'}}
generative real ok Outcome 1: one valid closed solid 1391 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so The cutter reaches everything.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.1 s, 19406 mm3 (the outcome: 19406)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form mill, Outcome 1: As an editable form: safety factor 2.31, 52.36 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 7.2 s, 19391 mm3 (the outcome: 19406)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 6.73 MB
generative real done 21
```

## cut2: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, the estimate on cubes sees no part that is strong enough; it starts with half of the space and the study decides: Even the whole part only reaches a safety factor of about 1.8, not 2.6: use a stronger material, a smaller load or more room.
[Fission 180] Generative Study 1: outcome 1, a search for 40 g
```

## Kept files of runs with a BAD line

None.
