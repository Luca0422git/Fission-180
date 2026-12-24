# Generative Design: real runs, second round

Commit: `0b6f69f158e85043c6731475f173b40ee31c93ca` (`next/gen-f`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| cut | finished | 11 | 2 | Outcome 1 | 39.7 | 2.09 (asked 2) | 2.44 -> 2.43, 2.09 -> 2.11 | 6 | meets:  | 357.3 |
| mill | finished | 12 | 1 | Outcome 1 | 71.49 | 1.82 (asked 2) | not run (not near the limit) | 2 | below: Checked with a Static Stress study: a safety factor of 1.82 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more. | 374.8 |
| print | running | 0 | 0 | | | | |  | |  |
| free | running | 0 | 0 | | | | |  | |  |
| bracket | waiting | 0 | 0 | | | | |  | |  |

## Where each weight tried has its highest stress

| Run | Body | Safety factor (estimate) | Weight (g) | Highest stress, place and distance to a kept body |
|---|---|---|---|---|
| cut | outcome 1, body 1 of shape 1 | 2.76 (2.62) | 48.12 | 99.91 MPa, is at 3.54, -1.85, 0 (0.000013 mm from the surface of Left) |
| cut | outcome 1, body 2 of shape 1 | 2.74 (2.62) | 47.28 | 100.7 MPa, is at -1.21, -10, 10 (0 mm from the surface of Left) |
| cut | outcome 1, body 3 of shape 1 | 2.43 (2.62) | 45.75 | 113.6 MPa, is at -0.717, -10.4, 9.75 (0.36 mm from the surface of Left) |
| cut | outcome 1, body 4 of shape 2 | 2.09 (1.92) | 39.7 | 132 MPa, is at 4, 0, 0 (0 mm from the surface of Left) |
| cut | outcome 1, body 5 of shape 3 | 1.51 (1.35) | 33.68 | 182.2 MPa, is at 3.71, 1.5, 10 (0.000053 mm from the surface of Left) |
| cut | outcome 1, body 6 of shape 3 | 1.92 (1.35) | 38.05 | 143.7 MPa, is at 5.14, 1.6, 0 (0 mm from the surface of Left) |
| mill | outcome 1, body 1 of shape 1 | 1.82 (2.68) | 71.49 | 151.6 MPa, is at 10, -10, 9.81 (0 mm from the surface of Left) |
| mill | outcome 1, body 2 of shape 1 | 1.82 (2.68) | 71.49 | 151.6 MPa, is at 10, -10, 9.81 (0 mm from the surface of Left) |

pair and gravity are left out: their default weight for "stiff" is still being changed.

## BAD lines in full

- cut: `generative real BAD Outcome 1: the avoided body and the holes are free 1.5e+03 mm3 inside`
- cut: `generative real BAD in the solid too the holes are free and the kept bodies whole 1.49e+03 0`
- mill: `generative real BAD it holds what was asked below: Checked with a Static Stress study: a safety factor of 1.82 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more.`

## cut: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 3422 nodes, max von Mises 99.91 MPa, max displacement 0.2227 mm
[Fission 180] simulation Study 1 - Static Stress solved: 3422 nodes, max von Mises 41 MPa, max displacement 0.05502 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.76 (estimate 2.62), movement 0.2227 mm (estimate 0.223), 48.12 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.01, too thin 0.0577, met True: 6 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 99.91 MPa, is at 3.54, -1.85, 0 (0.000013 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 47.16 g, the same shape
[Fission 180] simulation Study 1 - Static Stress solved: 3541 nodes, max von Mises 100.7 MPa, max displacement 0.2318 mm
[Fission 180] simulation Study 1 - Static Stress solved: 3541 nodes, max von Mises 38.49 MPa, max displacement 0.05664 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 2.74 (estimate 2.62), movement 0.2318 mm (estimate 0.223), 47.28 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.01, too thin 0.0577, met True: 6 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 100.7 MPa, is at -1.21, -10, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1  132.1 s  It holds, trying a lighter one: a safety factor of 2.74 was found
[Fission 180] simulation Study 1 - Static Stress solved: 3509 nodes, max von Mises 113.3 MPa, max displacement 0.2463 mm
[Fission 180] simulation Study 1 - Static Stress solved: 3509 nodes, max von Mises 38.66 MPa, max displacement 0.0588 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 4483 nodes, max von Mises 113.6 MPa, max displacement 0.2487 mm
[Fission 180] simulation Study 1 - Static Stress solved: 4483 nodes, max von Mises 38.22 MPa, max displacement 0.05904 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.43, before 2.44
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 1: safety factor 2.43 (estimate 2.62), movement 0.2487 mm (estimate 0.223), 45.75 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.01, too thin 0.0577, met True: 6 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 113.6 MPa, is at -0.717, -10.4, 9.75 (0.36 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 38.89 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 38.89 g
[Fission 180] simulation Study 1 - Static Stress solved: 3408 nodes, max von Mises 132 MPa, max displacement 0.2757 mm
[Fission 180] simulation Study 1 - Static Stress solved: 3408 nodes, max von Mises 38.98 MPa, max displacement 0.09127 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 4675 nodes, max von Mises 130.7 MPa, max displacement 0.2799 mm
[Fission 180] simulation Study 1 - Static Stress solved: 4675 nodes, max von Mises 39.12 MPa, max displacement 0.09227 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.11, before 2.09
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 2: safety factor 2.09 (estimate 1.92), movement 0.2799 mm (estimate 0.3176), 39.7 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.814, too thin 0.0556, met True: 6 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use  227.4 s  It holds, trying a lighter one: a safety factor of 2.09 was found
generative real task Cutting along Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 355 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.039698762780863484, 'safety': 2.0911478635407197, 'movement': 0.27989180092100246, 'stress': 131.98492790111857, 'state': 'meets', 'why': '', 'make': {'area': 0.43049146478017053, 'kept': 0.0, 'level': 0, 'share': 6.158678173078655e-05, 'words': 'One outline all through.'}}
generative real ok Outcome 1: one valid closed solid 71 faces
generative real BAD Outcome 1: the avoided body and the holes are free 1.5e+03 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so One outline all through.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 132 MPa, is at 4, 0, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 33.74 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 33.74 g
[Fission 180] simulation Study 1 - Static Stress solved: 2053 nodes, max von Mises 182.2 MPa, max displacement 0.4287 mm
[Fission 180] simulation Study 1 - Static Stress solved: 2053 nodes, max von Mises 102.1 MPa, max displacement 0.5706 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 3: safety factor 1.51 (estimate 1.35), movement 0.5706 mm (estimate 0.8445), 33.68 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.413, too thin 0.0192, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: For its weight this part is 59 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 182.2 MPa, is at 3.71, 1.5, 10 (0.000053 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 38.12 g, the same shape
[Fission 180] simulation Study 1 - Static Stress solved: 2176 nodes, max von Mises 143.7 MPa, max displacement 0.3446 mm
[Fission 180] simulation Study 1 - Static Stress solved: 2176 nodes, max von Mises 85.24 MPa, max displacement 0.3305 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 6 of shape 3: safety factor 1.92 (estimate 1.35), movement 0.3446 mm (estimate 0.8445), 38.05 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.413, too thin 0.0192, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: For its weight this part is 59 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 143.7 MPa, is at 5.14, 1.6, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.00616 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] Generative Study 1: done in 355 s
generative real ok a solid of Outcome 1 in the design 0.0 s, 14703 mm3 (the outcome: 14703)
generative real ok the kept and avoided bodies are as they were
generative real BAD in the solid too the holes are free and the kept bodies whole 1.49e+03 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 0.10 MB
generative real done 13
wrapper done 357 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## mill: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 20169 nodes, max von Mises 151.6 MPa, max displacement 0.1837 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20169 nodes, max von Mises 33.76 MPa, max displacement 0.04097 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.82 (estimate 2.68), movement 0.1837 mm (estimate 0.1728), 71.49 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.131, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 151.6 MPa, is at 10, -10, 9.81 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 75.93 g, the same shape
[Fission 180] simulation Study 1 - Static Stress solved: 20169 nodes, max von Mises 151.6 MPa, max displacement 0.1837 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20169 nodes, max von Mises 33.76 MPa, max displacement 0.04097 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 1.82 (estimate 2.68), movement 0.1837 mm (estimate 0.1728), 71.49 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.131, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 151.6 MPa, is at 10, -10, 9.81 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.0473 %, solid 0.375 %, the kept bodies' own 1.08 %
[Fission 180] Generative Study 1: done
generative real task Milling from +Z, -Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Below the limits 369 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.07148741353246144, 'safety': 1.8202877834294384, 'movement': 0.18366906060050073, 'stress': 151.62437638295498, 'state': 'below', 'why': 'Checked with a Static Stress study: a safety factor of 1.82 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more.', 'make': {'area': 32.48122354101832, 'kept': 0.010799187888569064, 'level': 0, 'share': 0.003748983013462431, 'words': '0.37 % of its surface cannot be reached by a 6 mm cutter from +Z, -Z. The bodies you keep and their holes: 1.1 % more.'}}
generative real ok Outcome 1: one valid closed solid 1085 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real BAD it holds what was asked below: Checked with a Static Stress study: a safety factor of 1.82 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more.
generative real ok it can be made so 0.37 % of its surface cannot be reached by a 6 mm cutter from +Z, -Z. The bodies you keep and their holes: 1.1 % more.
generative real ok a solid of Outcome 1 in the design 0.1 s, 26477 mm3 (the outcome: 26477)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 2.27 MB
generative real done 13
wrapper done 375 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## print: what it printed

```
```

## free: what it printed

```
```

## Kept files of runs with a BAD line

- cut: `generative-2-cut.FCStd` (0.10 MB)
- mill: `generative-2-mill.FCStd` (2.27 MB)
