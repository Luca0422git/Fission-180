# Generative Design: real runs, third round

Commit: `68f058c8e44be1a6dfbfd87fe6db16629934cd4a` (`next/gen-f`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| mill | finished | 13 | 0 | Outcome 1 | 48.89 | 2.13 (asked 2) | 2.27 -> 2.26, 2.24 -> 2.23, 2.13 -> 2.14 | 3 | meets:  | 299.8 |
| cut | finished | 12 | 1 | Outcome 1 | 54.27 | 1.97 (asked 2) | not run (not near the limit) | 4 | below: Checked with a Static Stress study: a safety factor of 1.97 was found where 2 was asked. The highest stress is at the rim of the face of Left that is held Fixed: a study holds it perfectly stiff there, which a real bolt does not. Hold it with a Pin, or make that body thicker. | 247.0 |
| pair | finished | 12 | 0 | Outcome 1 | 42.99 | 2.06 (asked 2) | 2.12 -> 2.06 | 1 | meets:  | 334.9 |
| pair | finished | 12 | 0 | Outcome 2 | 48.26 | 2.72 (asked 2) | not run (not near the limit) | 1 | meets:  | same run |
| gravity | finished | 7 | 0 | Outcome 1 | 42.97 | 2.07 (asked 2) | 2.08 -> 2.07 | 1 | meets:  | 227.5 |
| print | running | 0 | 0 | | | | |  | |  |
| free | running | 0 | 0 | | | | |  | |  |
| bracket | waiting | 0 | 0 | | | | |  | |  |

## Where each weight tried has its highest stress

| Run | Body | Safety factor (estimate) | Weight (g) | Highest stress, place and distance to a kept body |
|---|---|---|---|---|
| mill | outcome 1, body 1 of shape 1 | 2.26 (2.67) | 67.46 | 122.1 MPa, is at 4, 0, 0 (0 mm from the surface of Left) |
| mill | outcome 1, body 2 of shape 2 | 2.23 (2.49) | 57.55 | 123.7 MPa, is at 4, 0, 10 (0 mm from the surface of Left) |
| mill | outcome 1, body 3 of shape 3 | 2.13 (2.37) | 48.89 | 129.5 MPa, is at 4, 0, 0 (0 mm from the surface of Left) |
| cut | outcome 1, body 1 of shape 1 | 1.68 (1.81) | 40.23 | 163.8 MPa, is at 12.5, 4.53, 10 (2.5 mm from the surface of Left) |
| cut | outcome 1, body 2 of shape 1 | 1.92 (1.81) | 46.74 | 143.6 MPa, is at 3.97, 0.46, 0 (0 mm from the surface of Left) |
| cut | outcome 1, body 3 of shape 1 | 1.8 (1.81) | 49.22 | 153.4 MPa, is at 3.92, -0.816, 0 (0 mm from the surface of Left) |
| cut | outcome 1, body 4 of shape 2 | 1.97 (1.78) | 54.27 | 140.3 MPa, is at 3.92, -0.785, 0 (0 mm from the surface of Left) |
| pair | outcome 1, body 1 of shape 1 | 2.06 (2.61) | 42.99 | 134.2 MPa, is at 3.63, 1.68, 10 (0.00003 mm from the surface of Left) |
| pair | outcome 2, body 1 of shape 1 | 2.72 (2.88) | 48.26 | 101.4 MPa, is at 4, 0, 10 (0 mm from the surface of Left) |
| gravity | outcome 1, body 1 of shape 1 | 2.07 (2.61) | 42.97 | 133.6 MPa, is at 3.71, 1.5, 0 (0.0000014 mm from the surface of Left) |

## mill's chosen body, checked again with elements half the size

```
HALF starts: elements of 4.58 mm, the first check had 9.159 mm
HALF {"which": "first check", "element": 9.159018165251718, "nodes": 14641, "stress": 129.46532558128055, "at": [4.0, -0.0, 0.0], "safety": 2.131844945824683, "movement": 0.25059264283587335, "cases": [["Load Case 1", 129.46532558128055, [4.0, -0.0, 0.0]], ["Aside", 34.43524720829361, [4.0, -0.0, 0.0]]]}
HALF {"which": "finer mesh", "element": 5.495410899151031, "nodes": 15122, "stress": 129.08762578111066, "at": [4.0, -0.0, 0.0], "safety": 2.1380825491980424, "movement": 0.2511940498222689, "cases": [["Load Case 1", 129.08762578111066, [4.0, -0.0, 0.0]], ["Aside", 35.263560746207624, [2.494, -3.1273, 10.0]]]}
HALF {"which": "half the size", "element": 4.579509082625859, "nodes": 17041, "stress": 126.20662057576656, "at": [4.0, -0.0, 0.0], "safety": 2.186890027962573, "movement": 0.251640278378178, "cases": [["Load Case 1", 126.20662057576656, [4.0, -0.0, 0.0]], ["Aside", 34.98495282300282, [4.0, -0.0, 10.0]]]}
```

## Can the number at a held rim be trusted?

mill's chosen body (kept file), its own check solved again with a Local Mesh Control on the rim of Left's hole (radius 4, Z 0), at parts of the mean element edge there now. The last two steps were not asked for.

| Elements at the rim | Asked size (mm) | Mean edge at the rim (mm) | Corner nodes on the rim | Nodes in all | Peak stress (MPa) | At | Safety factor | Movement (mm) |
|---|---|---|---|---|---|---|---|---|
| as the program checks it | none | 3.14 | 8 | 14641 | 129.5 | 4, -0, 0 | 2.13 | 0.2506 |
| half the edge | 1.57 | 1.48 | 17 | 15577 | 172.6 | 3.77, 1.35, 0 | 1.60 | 0.2514 |
| a quarter of the edge | 0.785 | 0.785 | 32 | 16716 | 183.3 | 3.92, 0.8, 0 | 1.51 | 0.2515 |
| an eighth of the edge | 0.393 | 0.405 | 62 | 18934 | 238.1 | 3.99, -0.216, 0 | 1.16 | 0.2517 |
| a sixteenth of the edge | 0.196 | 0.219 | 115 | 22415 | 281.7 | 3.86, -1.04, 0 | 0.98 | 0.2519 |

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
CHECKED {"state": "done", "make": 3, "safety": 2.131844945824683, "stress": 129.46532558128055, "at": [4.0, -0.0, 0.0], "element": 0.0, "usual": 9.159018165251718, "nodes": 14641, "movement": 0.25059264283587335, "mass": 0.04888610621925096}
CHECKED {"state": "done", "make": 3, "safety": 2.1380825491980424, "stress": 129.08762578111066, "at": [4.0, -0.0, 0.0], "element": 5.495410899151031, "usual": 5.495410899151031, "nodes": 15122, "movement": 0.2511940498222689, "mass": 0.04888610621925096}
generative real task Milling from +Z, -Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 284 s
HALF starts: elements of 4.58 mm, the first check had 9.159 mm
CHECKED {"state": "done", "make": 3, "safety": 2.186890027962573, "stress": 126.20662057576656, "at": [4.0, -0.0, 0.0], "element": 4.579509082625859, "usual": 4.579509082625859, "nodes": 17041, "movement": 0.251640278378178, "mass": 0.04888610621925096}
HALF {"which": "first check", "element": 9.159018165251718, "nodes": 14641, "stress": 129.46532558128055, "at": [4.0, -0.0, 0.0], "safety": 2.131844945824683, "movement": 0.25059264283587335, "cases": [["Load Case 1", 129.46532558128055, [4.0, -0.0, 0.0]], ["Aside", 34.43524720829361, [4.0, -0.0, 0.0]]]}
HALF {"which": "finer mesh", "element": 5.495410899151031, "nodes": 15122, "stress": 129.08762578111066, "at": [4.0, -0.0, 0.0], "safety": 2.1380825491980424, "movement": 0.2511940498222689, "cases": [["Load Case 1", 129.08762578111066, [4.0, -0.0, 0.0]], ["Aside", 35.263560746207624, [2.494, -3.1273, 10.0]]]}
HALF {"which": "half the size", "element": 4.579509082625859, "nodes": 17041, "stress": 126.20662057576656, "at": [4.0, -0.0, 0.0], "safety": 2.186890027962573, "movement": 0.251640278378178, "cases": [["Load Case 1", 126.20662057576656, [4.0, -0.0, 0.0]], ["Aside", 34.98495282300282, [4.0, -0.0, 10.0]]]}
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04888610621925096, 'safety': 2.131844945824683, 'movement': 0.2511940498222689, 'stress': 129.46532558128055, 'state': 'meets', 'why': '', 'make': {'area': 0.638747764814562, 'kept': 0.0, 'level': 0, 'share': 8.85039915073983e-05, 'words': 'The cutter reaches everything.'}}
generative real ok Outcome 1: one valid closed solid 1254 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so The cutter reaches everything.
[Fission 180] simulation Study 1 - Static Stress solved: 13910 nodes, max von Mises 123.7 MPa, max displacement 0.2177 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13910 nodes, max von Mises 33.68 MPa, max displacement 0.04544 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.23, before 2.24
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.23 (estimate 2.49), movement 0.2177 mm (estimate 0.2243), 57.55 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0686, met True: 7 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 123.7 MPa, is at 4, 0, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 48.92 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 48.92 g
[Fission 180] simulation Study 1 - Static Stress solved: 14641 nodes, max von Mises 129.5 MPa, max displacement 0.2506 mm
[Fission 180] simulation Study 1 - Static Stress solved: 14641 nodes, max von Mises 34.44 MPa, max displacement 0.05747 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 15122 nodes, max von Mises 129.1 MPa, max displacement 0.2512 mm
[Fission 180] simulation Study 1 - Static Stress solved: 15122 nodes, max von Mises 35.26 MPa, max displacement 0.05753 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.14, before 2.13
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.13 (estimate 2.37), movement 0.2512 mm (estimate 0.2619), 48.89 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.2, too thin 0.0961, met True: 10 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 129.5 MPa, is at 4, 0, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0.00885 %, the kept bodies' own 0 %
[Fission 180] Generative Study 1: done in 284 s
[Fission 180] simulation Study 1 - Static Stress solved: 17041 nodes, max von Mises 126.2 MPa, max displacement 0.2516 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17041 nodes, max von Mises 34.98 MPa, max displacement 0.05762 mm
[Fission 180] shape check done: Done
generative real ok a solid of Outcome 1 in the design 0.1 s, 18106 mm3 (the outcome: 18106)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 2.15 MB
generative real done 13
wrapper done 299 s
[Fission 180] Design from Outcome 1 made from Outcome 1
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
KEPT inputs of make-1
CHECKED {"state": "done", "make": 1, "safety": 2.123843999164106, "stress": 129.9530474501079, "at": [3.6296, 1.681, 10.0], "element": 0.0, "usual": 9.087284524988583, "nodes": 14016, "movement": 0.2938568825070487, "mass": 0.04299447391058702}
CHECKED {"state": "done", "make": 1, "safety": 2.0561377857619036, "stress": 134.23224937122973, "at": [3.6296, 1.681, 10.0], "element": 5.452370714993149, "usual": 5.452370714993149, "nodes": 14820, "movement": 0.2938878750260511, "mass": 0.04299447391058702}
KEPT inputs of make-2
CHECKED {"state": "done", "make": 2, "safety": 2.7206419970286686, "stress": 101.44664395441649, "at": [4.0, -0.0, 10.0], "element": 0.0, "usual": 10.577334257741882, "nodes": 22254, "movement": 0.18800565210823603, "mass": 0.04825615614617062}
[Fission 180] Generative Study 1: 2 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, 25.22 g is estimated to give a safety factor of 0.3 where 2 is asked: searching for 42.88 g
[Fission 180] simulation Study 1 - Static Stress solved: 14016 nodes, max von Mises 130 MPa, max displacement 0.2939 mm
[Fission 180] simulation Study 1 - Static Stress solved: 14016 nodes, max von Mises 36.98 MPa, max displacement 0.07796 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 14820 nodes, max von Mises 134.2 MPa, max displacement 0.2939 mm
[Fission 180] simulation Study 1 - Static Stress solved: 14820 nodes, max von Mises 37.9 MPa, max displacement 0.07804 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.06, before 2.12
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.06 (estimate 2.61), movement 0.2939 mm (estimate 0.3447), 42.99 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.01, too thin 0.134, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 134.2 MPa, is at 3.63, 1.68, 10 (0.00003 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 2, a search for the objective
[Fission 180] Generative Study 1: outcome 2, 30.57 g is estimated to give a safety factor of 0.663 where 2 is asked: searching for 48.2 g
[Fission 180] simulation Study 1 - Static Stress solved: 22254 nodes, max von Mises 101.4 MPa, max displacement 0.188 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22254 nodes, max von Mises 31.68 MPa, max displacement 0.05678 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 2, body 1 of shape 1: safety factor 2.72 (estimate 2.88), movement 0.188 mm (estimate 0.179), 48.26 g
[Fission 180] Generative Study 1: outcome 2, its se  328.8 s  Measuring how well it can be made
generative real task Unrestricted {'goal': 'stiff', 'mass': None, 'safety': 2.0} done Meets the limits 329 s
generative real task 3D print, up +Z {'goal': 'stiff', 'mass': None, 'safety': 2.0} done Meets the limits 329 s
generative real ok every outcome is there 2 of 2
generative real ok one of them is recommended {'at': [4.0, -0.0, 10.0], 'cases': [{'at': [4.0, -0.0, 10.0], 'id': '1', 'label': 'Load Case 1', 'movement': 0.18800565210823603, 'safety': 2.7206419970286686, 'stress': 101.44664395441649}, {'at': [-0.8699, 3.9043, 10.0], 'id': '2', 'label': 'Aside', 'movement': 0.056778423016949395, 'safety': 8.712121643771619, 'stress': 31.67999843038407}], 'cube': 2.3313906733005823, 'goal': {'goal': 'stiff', 'mass': None, 'safety': 2.0}, 'key': '1c513dd3', 'make': {'area': 96.1603305619075, 'kept': 0.08712081915170626, 'level': 0, 'share': 0.011952901296734033, 'words': '1.2 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 8.7 % more.'}, 'making': {'angle': 45.0, 'up': '+z', 'way': 'print'}, 'mass': 0.04825615614617062, 'material': 'Aluminium 6061', 'material_from': 'aluminium_6061', 'material_k
generative real {'title': 'Outcome 1', 'mass': 0.04299447391058702, 'safety': 2.0561377857619036, 'movement': 0.2938878750260511, 'stress': 134.23224937122973, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1244 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real {'title': 'Outcome 2', 'mass': 0.04825615614617062, 'safety': 2.7206419970286686, 'movement': 0.18800565210823603, 'stress': 101.44664395441649, 'state': 'meets', 'why': '', 'make': {'area': 96.1603305619075, 'kept': 0.08712081915170626, 'level': 0, 'share': 0.011952901296734033, 'words': '1.2 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 8.7 % more.'}}
generative real ok Outcome 2: one valid closed solid 2073 faces
generative real ok Outcome 2: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 2: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so 1.2 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 8.7 % more.
generative real ok saved and opened again 1.66 MB
generative real done 12
wrapper done 334 s
[Fission 180] Generative Study 1: outcome 2, its highest stress, 101.4 MPa, is at 4, 0, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 2, out of reach or hanging: mesh 1.07 %, solid 1.2 %, the kept bodies' own 8.71 %
[Fission 180] Generative Study 1: done, done in 328 s
```

## gravity: what it printed

```
KEPT inputs of make-1
CHECKED {"state": "done", "make": 1, "safety": 2.0776093795363564, "stress": 132.84499132440033, "at": [3.7083, 1.4995, 0.0], "element": 0.0, "usual": 9.087284524988583, "nodes": 13721, "movement": 0.2939252317052618, "mass": 0.04296816596217385}
CHECKED {"state": "done", "make": 1, "safety": 2.0660166587859696, "stress": 133.5904039429105, "at": [3.7083, 1.4995, 0.0], "element": 5.452370714993149, "usual": 5.452370714993149, "nodes": 15007, "movement": 0.29403698234814163, "mass": 0.04296816596217385}
generative real task Unrestricted {'goal': 'stiff', 'mass': None, 'safety': 2.0} done Meets the limits 224 s
generative real ok its own weight bends it, in a load case of its own [{'at': [3.7083, 1.4995, 0.0], 'id': '3', 'label': 'Own weight', 'movement': 0.010164257250028357, 'safety': 15.0, 'stress': 5.59544850706715}]
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04296816596217385, 'safety': 2.0660166587859696, 'movement': 0.29403698234814163, 'stress': 133.5904039429105, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1233 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok saved and opened again 0.67 MB
generative real done 7
wrapper done 226 s
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, 25.22 g is estimated to give a safety factor of 0.363 where 2 is asked: searching for 42.88 g
[Fission 180] simulation Study 1 - Static Stress solved: 13721 nodes, max von Mises 132.8 MPa, max displacement 0.2939 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13721 nodes, max von Mises 38.67 MPa, max displacement 0.07786 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13721 nodes, max von Mises 5.562 MPa, max displacement 0.01016 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 15007 nodes, max von Mises 133.6 MPa, max displacement 0.294 mm
[Fission 180] simulation Study 1 - Static Stress solved: 15007 nodes, max von Mises 39.63 MPa, max displacement 0.07798 mm
[Fission 180] simulation Study 1 - Static Stress solved: 15007 nodes, max von Mises 5.595 MPa, max displacement 0.01016 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.07, before 2.08
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.07 (estimate 2.61), movement 0.294 mm (estimate 0.3447), 42.97 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.01, too thin 0.134, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 133.6 MPa, is at 3.71, 1.5, 0 (0.0000014 mm from the surface of Left)
[Fission 180] Generative Study 1: done in 224 s
```

## print: what it printed

```
```

## free: what it printed

```
KEPT inputs of make-1
```

## Kept files of runs with a BAD line

- cut, the mesher's inputs of every body made (`make-N`: in.npz, in.json, shape.brep, keep*.brep, rule.pkl, and make.log, out.json or failed.txt where there was one): `generative-3-cut-inputs.tar.xz` (0.01 MB)
- cut: `generative-3-cut.FCStd` (0.08 MB)
