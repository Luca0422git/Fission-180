# Generative Design: real runs, round 4 as a TRIAL (not the proof)

Commit: `68702e0ff1965f8f03d0c1f880897717ef1871c2` (`next/round4-trial`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| bracket | running | 16 | 0 | | | | |  | |  |
| mill | finished | 15 | 0 | Outcome 1 | 52.4 | 2.54 (asked 2) | not run (not near the limit) | 3 | meets:  | 592.7 |
| cut | finished | 15 | 0 | Outcome 1 | 46.3 | 2.63 (asked 2) | not run (not near the limit) | 2 | meets:  | 258.3 |
| print | running | 0 | 0 | | | | |  | |  |
| pair | waiting | 0 | 0 | | | | |  | |  |
| gravity | waiting | 0 | 0 | | | | |  | |  |
| free | waiting | 0 | 0 | | | | |  | |  |

## Where each weight tried has its highest stress

| Run | Body | Safety factor (estimate) | Weight (g) | Highest stress, place and distance to a kept body |
|---|---|---|---|---|
| bracket | outcome 1, body 1 of shape 1 | 1.15 (1.63) | 469.6 | 794.5 MPa, is at 145, 89.5, 0 (0.00022 mm from the surface of Bolt 4) |
| mill | outcome 1, body 1 of shape 1 | 2.63 (2.67) | 72.41 | 105.1 MPa, is at 5.13, 0.898, 10 (0 mm from the surface of Left) |
| mill | outcome 1, body 2 of shape 2 | 2.62 (2.57) | 61.61 | 105.5 MPa, is at 4.76, 0.566, 9.36 (0.64 mm from the surface of Left) |
| mill | outcome 1, body 3 of shape 3 | 2.54 (2.45) | 52.4 | 108.5 MPa, is at 4.72, 1.2, 0.494 (0.49 mm from the surface of Left) |
| cut | outcome 1, body 1 of shape 1 | 1.66 (1.81) | 40.14 | 166.2 MPa, is at 12.7, 4.61, 0.245 (2.7 mm from the surface of Left) |
| cut | outcome 1, body 2 of shape 2 | 2.63 (1.77) | 46.3 | 104.9 MPa, is at 4.96, -0.658, 0.258 (0.26 mm from the surface of Left) |
| print | outcome 1, body 1 of shape 1 | 2.86 (3.02) | 55.02 | 96.64 MPa, is at 4.71, 0.853, 9.35 (0.65 mm from the surface of Left) |
| print | outcome 1, body 2 of shape 1 | 2.89 (3.02) | 53.35 | 95.67 MPa, is at 5, -0.28, 0.281 (0.28 mm from the surface of Left) |

## Every check of a body

make: which of the bodies made (`make-N` in the kept inputs). Stress is the one that decided. Seconds: from start to end, and what its solves took. Held rims, worst load case first: how much the rim's stress grew on the finer mesh (times), and how much of it counts (share).

| Run | make | State | Weight (g) | Safety factor | Stress (MPa) | At | Evenness of its element | Solves | Seconds (solving) | Held rims |
|---|---|---|---|---|---|---|---|---|---|---|
| bracket | 1 | done | 469.6 | 1.15 | 794.5 | 145, 89.5, 0 | 0.15 | 2 | 132.9 (126) | **DOES NOT COUNT: decided by a rim with a share between 0 and 1.** Fixed 1, case 1: 1714 MPa, times 1.23, share 0; Fixed 1, case 1: 1681 MPa, times 1.24, share 0; Fixed 1, case 2: 1094 MPa, times 1.2, share 0 |
| bracket | 1 (finer mesh) | done | 469.6 | 1.15 | 794.5 | 145, 89.5, 0 | 0.15 | 1 | 82.1 (78) | **DOES NOT COUNT: decided by a rim with a share between 0 and 1.** Fixed 1, case 1: 1714 MPa, times 1.23, share 0; Fixed 1, case 1: 1681 MPa, times 1.24, share 0; Fixed 1, case 2: 1094 MPa, times 1.2, share 0 |
| mill | 1 | done | 72.41 | 2.63 | 105.1 | 5.13, 0.898, 10 | 0.082 | 2 | 34.0 (32.2) | Fixed 1, case 1: 200.7 MPa, times 1.25, share 0; Fixed 1, case 2: 36.4 MPa, times 1, share 1 |
| mill | 2 | done | 61.61 | 2.62 | 105.5 | 4.76, 0.566, 9.36 | 0.17 | 2 | 37.1 (34.5) | Fixed 1, case 1: 204.3 MPa, times 1.23, share 0; Fixed 1, case 2: 36.37 MPa, times 1.01, share 1 |
| mill | 3 | done | 52.4 | 2.54 | 108.5 | 4.72, 1.2, 0.494 | 0.17 | 2 | 37.0 (34.3) | Fixed 1, case 1: 210 MPa, times 1.28, share 0; Fixed 1, case 2: 35.47 MPa, times 1.01, share 1 |
| cut | 1 | done | 40.14 | 1.66 | 166.2 | 12.7, 4.61, 0.245 | 0.2 | 2 | 17.1 (16.3) | Fixed 1, case 1: 219.2 MPa, times 1.21, share 0; Fixed 1, case 2: 37.83 MPa, times 1.01, share 1 |
| cut | 3 | done | 46.3 | 2.63 | 104.9 | 4.96, -0.658, 0.258 | 0.17 | 2 | 17.3 (16.6) | Fixed 1, case 1: 209 MPa, times 1.25, share 0; Fixed 1, case 2: 36.36 MPa, times 1.01, share 1 |
| print | 1 | done | 55.02 | 2.86 | 96.64 | 4.71, 0.853, 9.35 | 0.16 | 2 | 31.1 (28.4) | Fixed 1, case 1: 189.6 MPa, times 1.29, share 0; Fixed 1, case 2: 36.6 MPa, times 1.01, share 1 |
| print | 2 | done | 53.35 | 2.89 | 95.67 | 5, -0.28, 0.281 | 0.22 | 2 | 31.0 (28.4) | Fixed 1, case 1: 194 MPa, times 1.28, share 0; Fixed 1, case 2: 36.66 MPa, times 1.02, share 1 |

## Editable forms

- `generative form mill, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.`
- `generative form cut, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.`

mill's own line above is NOT VALID: the benchmark's wrapper broke its form step (and the bracket's, which was started with the same wrapper). Made again afterwards from the kept inputs of the chosen body, with the program's own `generative_form.cage_of`:

- `FORM body made again in 164 s: 19405.8 mm3, in the run 19405.8; faces 1391 / 1391`
- `FORM mill 3 ok in 10 s: valid True, solids 1, faces 151, volume 19391.5 mm3 (body 19405.8, -0.07 %)`
- `[Fission 180] the form: form of 696 faces: valid True, 1 solids, volume 0.02 % off, holes -2 of -2`

## Bodies left out, refused, or repeated, and what the search did then

- mill: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %
- cut: [Fission 180] Generative Study 1: outcome 1, the search for the lightest part gave up, trying half of the space: Even the whole part only reaches a safety factor of about 1.8, not 2.6: use a stronger material, a smaller load or more room.
- cut: [Fission 180] Generative Study 1: outcome 1, shape 1 cannot be made 46.52 g heavy (40.14 g was checked)
- cut: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.00211 %, solid 0 %, the kept bodies' own 0 %
- print: [Fission 180] Generative Study 1: outcome 1, 49.77 g of shape 1 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 47.97 g, another shape

## BAD lines in full

None so far.

## bracket: what it printed

```
generative ok bracket: round faces
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: the pin hole's radius
generative ok bracket: its area
generative ok bracket: the pin hole's radius
generative ok bracket: its area
generative ok bracket: between the two bolts in front
generative ok bracket: between the two behind
generative ok bracket: between the lugs' middles
BENCH face of Bolt 1: radius 5.1625 mm, area 291.93 mm2
BENCH face of Bolt 2: radius 5.1625 mm, area 291.93 mm2
BENCH face of Bolt 3: radius 5.1625 mm, area 291.93 mm2
BENCH face of Bolt 4: radius 5.1625 mm, area 291.93 mm2
BENCH face of Lug 1: radius 9.5250 mm, area 718.17 mm2
BENCH face of Lug 2: radius 9.5250 mm, area 718.17 mm2
bracket materials [{'youngs_mpa': 114000.0, 'poisson': 0.33000001311302185, 'density': 4430.0, 'yield_mpa': 910.0, 'ultimate_mpa': 975.5, 'key': 'titanium', 'name': 'Titanium'}]
bracket precheck []
[Fission 180] Generative Study 1: 2 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 47060 nodes, max von Mises 1398 MPa, max displacement 0.3563 mm
[Fission 180] simulation Study 1 - Static Stress solved: 47060 nodes, max von Mises 908.5 MPa, max displacement 0.3058 mm
[Fission 180] simulation Study 1 - Static Stress solved: 47060 nodes, max von Mises 782.2 MPa, max displacement 0.1937 mm
[Fission 180] simulation Study 1 - Static Stress solved: 47060 nodes, max von Mises 397 MPa, max displacement 0.1203 mm
[Fission 180] simulation Study 1 - Static Stress solved: 79892 nodes, max von Mises 1714 MPa, max displacement 0.3566 mm
[Fission 180] simulation Study 1 - Static Stress solved: 79892 nodes, max von Mises 1094 MPa, max displacement 0.3059 mm
[Fission 180] simulation Study 1 - Static Stress solved: 79892 nodes, max von Mises 986.7 MPa, max displacement 0.1938 mm
[Fission 180] simulation Study 1 - Static Stress solved: 79892 nodes, max von Mises 461.8 MPa, max displacement 0.1204 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 79892 nodes, max von Mises 1714 MPa, max displacement 0.3566 mm
[Fission 180] simulation Study 1 - Static Stress solved: 79892 nodes, max von Mises 1094 MPa, max displacement 0.3059 mm
[Fission 180] simulation Study 1 - Static Stress solved: 79892 nodes, max von Mises 986.7 MPa, max displacement 0.1938 mm
[Fission 180] simulation Study 1 - Static Stress solved: 79892 nodes, max von Mises 461.8 MPa, max displacement 0.1204 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 1.15, before 1.15
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.15 (estimate 1.63), movement 0.3566 mm (estimate 0.356), 469.6 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 2.03, too thin 0.0436, met True: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 794.5 MPa, is at 145, 89.5, 0 (0.00022 mm from the surface of Bolt 4)
[Fission 180] Generative Study 1: outcome 1, next: 399.2 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 399.2 g
KEPT inputs of make-2
```

## mill: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 21649 nodes, max von Mises 160 MPa, max displacement 0.2092 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21649 nodes, max von Mises 36.23 MPa, max displacement 0.04384 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30024 nodes, max von Mises 200.7 MPa, max displacement 0.2092 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30024 nodes, max von Mises 36.4 MPa, max displacement 0.04385 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.63 (estimate 2.67), movement 0.2092 mm (estimate 0.189), 72.41 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.134, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 105.1 MPa, is at 5.13, 0.898, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 61.55 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 61.55 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 23627 nodes, max von Mises 166.5 MPa, max displacement 0.2069 mm
[Fission 180] simulation Study 1 - Static Stress solved: 23627 nodes, max von Mises 36.19 MPa, max displacement 0.0441 mm
[Fission 180] simulation Study 1 - Static Stress solved: 31715 nodes, max von Mises 204.3 MPa, max displacement 0.2067 mm
[Fission 180] simulation Study 1 - Static Stress solved: 31715 nodes, max von Mises 36.37 MPa, max displacement 0.04408 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.62 (estimate 2.57), movement 0.2067 mm (estimate 0.2035), 61.61 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.22, too thin 0.0754, met True: 8 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 105.5 MPa, is at 4.76, 0.566, 9.36 (0.64 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 52.37 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 52.37 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 24053 nodes, max von Mises 164.3 MPa, max displacement 0.2342 mm
[Fission 180] simulation Study 1 - Static Stress solved: 24053 nodes, max von Mises 35.49 MPa, max displacement 0.05389 mm
[Fission 180] simulation Study 1 - Static Stress solved: 32550 nodes, max von Mises 210 MPa, max displacement 0.2345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 32550 nodes, max von Mises 35.64 MPa, max displacement 0.05392 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.54 (estimate 2.45), movement 0.2345 mm (estimate 0.236), 52.4 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 108.5 MPa, is at 4.72, 1.2, 0.494 (0.49 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] Generative Study 1: outcome 1, no form: TypeError: _run() takes 3 positional arguments but 4 were given
[Fission 180] Generative Study 1: outcome 1, no form: _run() takes 3 positional arguments but 4 were given
[Fission 180] Generative Study 1: done in 586 s
generative real task Milling from +Z, -Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 586 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.05239564280213578, 'safety': 2.544155003393537, 'movement': 0.23448838099492755, 'stress': 108.48395621801961, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'The cutter reaches everything.'}}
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
generative form mill, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok a form, or the reason and the solid No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok saved and opened again 2.33 MB
generative real done 15
wrapper done 592 s
```

## cut: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, the search for the lightest part gave up, trying half of the space: Even the whole part only reaches a safety factor of about 1.8, not 2.6: use a stronger material, a smaller load or more room.
[Fission 180] Generative Study 1: outcome 1, a search for 40 g
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 12017 nodes, max von Mises 181.4 MPa, max displacement 0.4787 mm
[Fission 180] simulation Study 1 - Static Stress solved: 12017 nodes, max von Mises 51.96 MPa, max displacement 0.1026 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22561 nodes, max von Mises 219.2 MPa, max displacement 0.4787 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22561 nodes, max von Mises 54.61 MPa, max displacement 0.1027 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.66 (estimate 1.81), movement 0.4787 mm (estimate 0.4118), 40.14 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 166.2 MPa, is at 12.7, 4.61, 0.245 (2.7 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.52 g, the same shape
KEPT inputs of make-2
[Fission 180] Generative Study 1: outcome 1, shape 1 cannot be made 46.52 g heavy (40.14 g was checked)
[Fission 180] Generative Study 1: outcome 1, next: 46.61 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 46.61 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 12323 nodes, max von Mises 167.2 MPa, max displacement 0.3405 mm
[Fission 180] simulation Study 1 - Static Stress solved: 12323 nodes, max von Mises 36.12 MPa, max displacement 0.05724 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22642 nodes, max von Mises 209 MPa, max displacement 0.3406 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22642 nodes, max von Mises 36.36 MPa, max displacement 0.05724 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.63 (estimate 1.77), movement 0.3406 mm (estimate 0.3731), 46.3 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.29, too thin 0.16, met True: 16 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 104.9 MPa, is at 4.96, -0.658, 0.258 (0.26 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.00211 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] making the body: exit 0: ission180/fission180/generative_form.py", line 164, in work
[Fission 180] the form:
[Fission 180] Generative Study 1: outcome 1, no form: This body could not be made into a form that can be edited: it has thin or crowded places.
[Fission 180] Generative Study 1: done in 257 s
generative real task Cutting along Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 257 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.046300259382223416, 'safety': 2.6319361309774814, 'movement': 0.34059279208196036, 'stress': 104.86576659346808, 'state': 'meets', 'why': '', 'make': {'area': 0.1412168318383328, 'kept': 0.0, 'level': 0, 'share': 2.1143820353366154e-05, 'words': 'One outline all through.'}}
generative real ok Outcome 1: one valid closed solid 64 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so One outline all through.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.0 s, 17148 mm3 (the outcome: 17148)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form cut, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok a form, or the reason and the solid No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok saved and opened again 0.11 MB
generative real done 15
wrapper done 258 s
```

## print: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 19548 nodes, max von Mises 146.8 MPa, max displacement 0.1936 mm
[Fission 180] simulation Study 1 - Static Stress solved: 19548 nodes, max von Mises 36.07 MPa, max displacement 0.05168 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27820 nodes, max von Mises 189.6 MPa, max displacement 0.1939 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27820 nodes, max von Mises 36.6 MPa, max displacement 0.05173 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.86 (estimate 3.02), movement 0.1939 mm (estimate 0.1964), 55.02 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.109, met True: 11 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 96.64 MPa, is at 4.71, 0.853, 9.35 (0.65 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 53.32 g, the same shape
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 20440 nodes, max von Mises 151.1 MPa, max displacement 0.1993 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20440 nodes, max von Mises 36.12 MPa, max displacement 0.05438 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28737 nodes, max von Mises 194 MPa, max displacement 0.1993 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28737 nodes, max von Mises 36.66 MPa, max displacement 0.05441 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 2.89 (estimate 3.02), movement 0.1993 mm (estimate 0.1964), 53.35 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.109, met True: 11 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 95.67 MPa, is at 5, -0.28, 0.281 (0.28 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 49.77 g, the same shape
KEPT inputs of make-3
[Fission 180] making the body: exit 0: ome-print/Mod/Fission180/fission180/shape_study_make.py", line 143, in work
[Fission 180] Generative Study 1: outcome 1, 49.77 g of shape 1 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 47.97 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 47.97 g
KEPT inputs of make-4
```

## Kept files of runs with a BAD line

None.
