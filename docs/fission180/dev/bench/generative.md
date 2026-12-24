# Generative Design: real runs

Commit: `2d8758055f4fa69d4d926feaca5bad92595817d3` (`next/gen-f`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| mill | finished | 12 | 1 | Outcome 1 | 66.57 | 2.26 (asked 2) | 2.3 -> 2.26 | 3 | meets:  | 343.0 |
| cut | finished | 12 | 1 | Outcome 1 | 40.65 | 2.13 (asked 2) | 2.17 -> 2.13 | 3 | meets:  | 221.3 |
| print | running | 0 | 0 | | | | |  | |  |
| pair | running | 0 | 0 | | | | |  | |  |
| gravity | waiting | 0 | 0 | | | | |  | |  |
| bracket | waiting | 0 | 0 | | | | |  | |  |

## BAD lines in full

- mill: `generative real BAD it can be made so 1.2 % of its surface cannot be reached by a 6 mm cutter from +Z, -Z. The bodies you keep and their holes: 0.74 % more.`
- cut: `generative real BAD it can be made so 7.7 % of its surface does not follow the cut along Z.`

## mill: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 22741 nodes, max von Mises 145.3 MPa, max displacement 0.1854 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22741 nodes, max von Mises 33.18 MPa, max displacement 0.04812 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.9 (estimate 2.71), movement 0.1854 mm (estimate 0.1857), 55.88 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.19, too thin 0.142, met True: 14 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, next: 62.05 g, the same shape
[Fission 180] simulation Study 1 - Static Stress solved: 28223 nodes, max von Mises 184 MPa, max displacement 0.1707 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28223 nodes, max von Mises 33.72 MPa, max displacement 0.04282 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 1.5 (estimate 2.71), movement 0.1707 mm (estimate 0.1857), 62.16 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.19, too thin 0.142, met True: 14 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, next: 74.66 g, the same shape
[Fission 180] simulation Study 1 - Static Stress solved: 32193 nodes, max von Mises 120 MPa, max displacement 0.165 mm
[Fission 180] simulation Study 1 - Static Stress solved: 3219  306.8 s  Close to the limit: checking it once more with a finer mesh
generative real task Milling from +Z, -Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 330 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.06656814561916659, 'safety': 2.256192477177535, 'movement': 0.1652488288631451, 'stress': 122.3299885944448, 'state': 'meets', 'why': '', 'make': {'area': 101.02473767904988, 'kept': 0.007382523231789233, 'level': 2, 'share': 0.012318230205855886, 'words': '1.2 % of its surface cannot be reached by a 6 mm cutter from +Z, -Z. The bodies you keep and their holes: 0.74 % more.'}}
generative real ok Outcome 1: one valid closed solid 1763 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real BAD it can be made so 1.2 % of its surface cannot be reached by a 6 mm cutter from +Z, -Z. The bodies you keep and their holes: 0.74 % more.
generative real ok a solid of Outcome 1 in the design 0.1 s, 24655 mm3 (the outcome: 24655)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 3.33 MB
generative real done 13
wrapper done 342 s
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 34400 nodes, max von Mises 122.3 MPa, max displacement 0.1652 mm
[Fission 180] simulation Study 1 - Static Stress solved: 34400 nodes, max von Mises 33.78 MPa, max displacement 0.04055 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.26, before 2.3
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 1: safety factor 2.26 (estimate 2.71), movement 0.1652 mm (estimate 0.1857), 66.57 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.19, too thin 0.142, met True: 14 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.666 %, solid 1.23 %, the kept bodies' own 0.738 %
[Fission 180] Generative Study 1: done in 330 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## cut: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 2709 nodes, max von Mises 109.2 MPa, max displacement 0.2138 mm
[Fission 180] simulation Study 1 - Static Stress solved: 2709 nodes, max von Mises 36.8 MPa, max displacement 0.05593 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.53 (estimate 3.66), movement 0.2138 mm (estimate 0.1981), 47.85 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.16, too thin 0.0762, met True: 8 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, next: 40.67 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 40.67 g
[Fission 180] simulation Study 1 - Static Stress solved: 1937 nodes, max von Mises 127.1 MPa, max displacement 0.3031 mm
[Fission 180] simulation Study 1 - Static Stress solved: 1937 nodes, max von Mises 45.64 MPa, max displacement 0.2169 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 2913 nodes, max von Mises 129.6 MPa, max displacement 0.3112 mm
[Fission 180] simulation Study 1 - Static Stress solved: 2913 nodes, max von Mises 46.55 MPa, max displacement 0.2205 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.13, before 2.17
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.13 (estimate 1.9), movement 0.3112 mm (estimate 0.3289), 40.65 g
[Fission 180] Generative Study 1: outcome 1, its search: effici  182.6 s  It holds, trying a lighter one: a safety factor of 2.13 was found
generative real task Cutting along Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 218 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04065253115754902, 'safety': 2.1294364363992133, 'movement': 0.31116426440748296, 'stress': 129.61175796667794, 'state': 'meets', 'why': '', 'make': {'area': 469.2655245292498, 'kept': 0.0, 'level': 2, 'share': 0.0774111328643663, 'words': '7.7 % of its surface does not follow the cut along Z.'}}
generative real ok Outcome 1: one valid closed solid 41 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real BAD it can be made so 7.7 % of its surface does not follow the cut along Z.
generative real ok a solid of Outcome 1 in the design 0.0 s, 15056 mm3 (the outcome: 15056)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 0.10 MB
generative real done 13
wrapper done 221 s
[Fission 180] Generative Study 1: outcome 1, next: 34.55 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 34.55 g
[Fission 180] simulation Study 1 - Static Stress solved: 2241 nodes, max von Mises 245.7 MPa, max displacement 0.4212 mm
[Fission 180] simulation Study 1 - Static Stress solved: 2241 nodes, max von Mises 120.7 MPa, max displacement 0.4211 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 1.12 (estimate 1.58), movement 0.4212 mm (estimate 0.4868), 34.61 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.557, too thin 0.0223, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: For its weight this part is 44 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 7.71 %, solid 7.74 %, the kept bodies' own 0 %
[Fission 180] Generative Study 1: done in 217 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## print: what it printed

```
```

## Kept files of runs with a BAD line

- mill: `generative-mill.FCStd` (3.33 MB)
- cut: `generative-cut.FCStd` (0.10 MB)
