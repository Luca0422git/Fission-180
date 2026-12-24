# Generative Design: real runs, third round

Commit: `68f058c8e44be1a6dfbfd87fe6db16629934cd4a` (`next/gen-f`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| mill | running | 0 | 0 | | | | |  | |  |
| cut | finished | 12 | 1 | Outcome 1 | 54.27 | 1.97 (asked 2) | not run (not near the limit) | 4 | below: Checked with a Static Stress study: a safety factor of 1.97 was found where 2 was asked. The highest stress is at the rim of the face of Left that is held Fixed: a study holds it perfectly stiff there, which a real bolt does not. Hold it with a Pin, or make that body thicker. | 247.0 |
| pair | running | 0 | 0 | | | | |  | |  |
| gravity | waiting | 0 | 0 | | | | |  | |  |
| print | waiting | 0 | 0 | | | | |  | |  |
| free | waiting | 0 | 0 | | | | |  | |  |
| bracket | waiting | 0 | 0 | | | | |  | |  |

## Where each weight tried has its highest stress

| Run | Body | Safety factor (estimate) | Weight (g) | Highest stress, place and distance to a kept body |
|---|---|---|---|---|
| mill | outcome 1, body 1 of shape 1 | 2.26 (2.67) | 67.46 | 122.1 MPa, is at 4, 0, 0 (0 mm from the surface of Left) |
| cut | outcome 1, body 1 of shape 1 | 1.68 (1.81) | 40.23 | 163.8 MPa, is at 12.5, 4.53, 10 (2.5 mm from the surface of Left) |
| cut | outcome 1, body 2 of shape 1 | 1.92 (1.81) | 46.74 | 143.6 MPa, is at 3.97, 0.46, 0 (0 mm from the surface of Left) |
| cut | outcome 1, body 3 of shape 1 | 1.8 (1.81) | 49.22 | 153.4 MPa, is at 3.92, -0.816, 0 (0 mm from the surface of Left) |
| cut | outcome 1, body 4 of shape 2 | 1.97 (1.78) | 54.27 | 140.3 MPa, is at 3.92, -0.785, 0 (0 mm from the surface of Left) |

## BAD lines in full

- cut: `generative real BAD it holds what was asked below: Checked with a Static Stress study: a safety factor of 1.97 was found where 2 was asked. The highest stress is at the rim of the face of Left that is held Fixed: a study holds it perfectly stiff there, which a real bolt does not. Hold it with a Pin, or make that body thicker.`

## mill: what it printed

```
KEPT inputs of make-1
CHECKED {"state": "done", "make": 1, "safety": 2.2688801729478385, "stress": 121.64591294453753, "at": [3.6039, -1.7355, 0.0], "element": 0.0, "usual": 9.657048232971153, "nodes": 10669, "movement": 0.20479375401041797, "mass": 0.0674610298731484}
CHECKED {"state": "done", "make": 1, "safety": 2.26025086980377, "stress": 122.11033902796892, "at": [4.0, -0.0, 0.0], "element": 5.794228939782692, "usual": 5.794228939782692, "nodes": 10582, "movement": 0.2071627098596779, "mass": 0.0674610298731484}
KEPT inputs of make-2
CHECKED {"state": "done", "make": 2, "safety": 2.238054994661418, "stress": 123.32136639106778, "at": [4.0, -0.0, 0.0], "element": 0.0, "usual": 9.159018165251718, "nodes": 13609, "movement": 0.21724956092670458, "mass": 0.05754918493136881}
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 10669 nodes, max von Mises 121.6 MPa, max displacement 0.2048 mm
[Fission 180] simulation Study 1 - Static Stress solved: 10669 nodes, max von Mises 34.34 MPa, max displacement 0.04207 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 10582 nodes, max von Mises 122.1 MPa, max displacement 0.2072 mm
[Fission 180] simulation Study 1 - Static Stress solved: 10582 nodes, max von Mises 34.7 MPa, max displacement 0.04212 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.26, before 2.27
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.26 (estimate 2.67), movement 0.2072 mm (estimate 0.2043), 67.46 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.11, too thin 0.165, met True: 17 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 122.1 MPa, is at 4, 0, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 57.34 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 57.34 g
[Fission 180] simulation Study 1 - Static Stress solved: 13609 nodes, max von Mises 123.3 MPa, max displacement 0.2172 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13609 nodes, max von Mises 34.5 MPa, max displacement 0.04539 mm
[Fission 180] shape check done: Done
KEPT inputs of make-3
```

## cut: what it printed

```
KEPT inputs of make-1
CHECKED {"state": "done", "make": 1, "safety": 1.6845405397757607, "stress": 163.8428957232101, "at": [12.503, 4.525, 10.0], "element": 0.0, "usual": 8.53463531734075, "nodes": 4646, "movement": 0.4650735607932892, "mass": 0.04022781031105684}
KEPT inputs of make-2
CHECKED {"state": "done", "make": 2, "safety": 1.9223722842962103, "stress": 143.57260674981325, "at": [3.9735, 0.4598, 0.0], "element": 0.0, "usual": 8.540673524238077, "nodes": 6414, "movement": 0.36700039399206713, "mass": 0.0467359570704252}
KEPT inputs of make-3
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, the search for the lightest part gave up, trying half of the space: Even the whole part only reaches a safety factor of about 1.8, not 2.6: use a stronger material, a smaller load or more room.
[Fission 180] Generative Study 1: outcome 1, a search for 40 g
[Fission 180] simulation Study 1 - Static Stress solved: 4646 nodes, max von Mises 163.8 MPa, max displacement 0.4651 mm
[Fission 180] simulation Study 1 - Static Stress solved: 4646 nodes, max von Mises 41.39 MPa, max displacement 0.09995 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.68 (estimate 1.81), movement 0.4651 mm (estimate 0.4118), 40.23 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 163.8 MPa, is at 12.5, 4.53, 10 (2.5 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.49 g, the same shape
[Fission 180] simulation Study 1 - Static Stress solved: 6414 nodes, max von Mises 143.6 MPa, max displacement 0.367 mm
[Fission 180] simulation Study 1 - Static Stress solved: 6414 nodes, max von Mises 34.5 MPa, max displacement 0.0611 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 1.92 (estimate 1.81), movement 0.367 mm (estimate 0.4118), 46.74 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 143.6 MPa, is at 3.97, 0.46, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 51.68 g, the same shape
KEPT inputs of make-4
CHECKED {"state": "done", "make": 4, "safety": 1.9670800116233202, "stress": 140.30949344670162, "at": [3.9223, -0.7848, 0.0], "element": 0.0, "usual": 8.720706854999587, "nodes": 4430, "movement": 0.316769373563909, "mass": 0.054267542352915345}
KEPT inputs of make-5
KEPT inputs of make-6
generative real task Cutting along Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Below the limits 246 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.054267542352915345, 'safety': 1.9670800116233202, 'movement': 0.316769373563909, 'stress': 140.30949344670162, 'state': 'below', 'why': 'Checked with a Static Stress study: a safety factor of 1.97 was found where 2 was asked. The highest stress is at the rim of the face of Left that is held Fixed: a study holds it perfectly stiff there, which a real bolt does not. Hold it with a Pin, or make that body thicker.', 'make': {'area': 3.403606775936562, 'kept': 0.0, 'level': 0, 'share': 0.0004808172242961884, 'words': 'One outline all through.'}}
generative real ok Outcome 1: one valid closed solid 46 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real BAD it holds what was asked below: Checked with a Static Stress study: a safety factor of 1.97 was found where 2 was asked. The highest stress is at the rim of the face of Left that is held Fixed: a study holds it perfectly stiff there, which a real bolt does not. Hold it with a Pin, or make that body thicker.
generative real ok it can be made so One outline all through.
generative real ok a solid of Outcome 1 in the design 0.0 s, 20099 mm3 (the outcome: 20099)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 0.08 MB
generative real done 13
wrapper done 247 s
[Fission 180] simulation Study 1 - Static Stress solved: 5879 nodes, max von Mises 153.4 MPa, max displacement 0.3463 mm
[Fission 180] simulation Study 1 - Static Stress solved: 5879 nodes, max von Mises 34.93 MPa, max displacement 0.05461 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 1: safety factor 1.8 (estimate 1.81), movement 0.3463 mm (estimate 0.4118), 49.22 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 153.4 MPa, is at 3.92, -0.816, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 55.64 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 55.64 g
[Fission 180] simulation Study 1 - Static Stress solved: 4430 nodes, max von Mises 140.3 MPa, max displacement 0.3168 mm
[Fission 180] simulation Study 1 - Static Stress solved: 4430 nodes, max von Mises 35.62 MPa, max displacement 0.04639 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 2: safety factor 1.97 (estimate 1.78), movement 0.3168 mm (estimate 0.346), 54.27 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.185, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 140.3 MPa, is at 3.92, -0.785, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 59.56 g, the same shape
[Fission 180] Generative Study 1: outcome 1, 59.56 g of shape 2 comes out as the body of 54.27 g again
[Fission 180] Generative Study 1: outcome 1, next: 53.03 g, the same shape
[Fission 180] Generative Study 1: outcome 1, 53.03 g of shape 1 comes out as the body of 49.22 g again
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.0481 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] Generative Study 1: done in 246 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## pair: what it printed

```
```

## Kept files of runs with a BAD line

- cut, the mesher's inputs of every body made (`make-N`: in.npz, in.json, shape.brep, keep*.brep, rule.pkl, and make.log, out.json or failed.txt where there was one): `generative-3-cut-inputs.tar.xz` (0.01 MB)
- cut: `generative-3-cut.FCStd` (0.08 MB)
