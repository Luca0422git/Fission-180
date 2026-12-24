# Generative Design: real runs, second round

Commit: `0b6f69f158e85043c6731475f173b40ee31c93ca` (`next/gen-f`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

**Older commit: the third round, on 68f058c8e44, is in generative-3.md.**

## The BAD lines of cut and print are the check's, not the parts'

Since this commit the room in front of a flat face has another form for each way of making (`generative.OPENS`: print slope, cut straight, the rest round). The parts are made with the right one, but `generative_real_check.py` (lines 66 and 87) measures with `gen.Space(study)`, which is always the round one. Measured again on the kept files with `gen.Space(study, opens)`, mm3 inside what must stay free:

| Part | round (what the check uses) | slope | straight | its own form |
|---|---|---|---|---|
| print | 1310 | 0 | 0 | slope: 0 |
| cut | 1486 | 549.5 | 0 | straight: 0 |
| mill | 0 | 0 | 0 | round: 0 |

The part of print is the same as on 2d8758055f4 to the last digit, where it passed this check.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| cut | finished | 11 | 2 | Outcome 1 | 39.7 | 2.09 (asked 2) | 2.44 -> 2.43, 2.09 -> 2.11 | 6 | meets:  | 357.3 |
| mill | finished | 12 | 1 | Outcome 1 | 71.49 | 1.82 (asked 2) | not run (not near the limit) | 2 | below: Checked with a Static Stress study: a safety factor of 1.82 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more. | 374.8 |
| print | finished | 11 | 2 | Outcome 1 | 48.95 | 2 (asked 2) | 2.38 -> 2 | 2 | meets:  | 379.8 |
| free | finished | 12 | 0 | Outcome 1 | 52.25 | 2.04 (asked 2) | 2.44 -> 2.22, 2.04 -> 2.05 | 3 | meets:  | 363.8 |
| bracket | stopped on purpose, runs again on the newer commit | 0 | 0 | | | | |  | | 501.4 |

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
| print | outcome 1, body 1 of shape 1 | 2 (2.93) | 48.95 | 138 MPa, is at 1.84, -10, 10 (0.062 mm from the surface of Left) |
| print | outcome 1, body 2 of shape 2 | 1.73 (1.81) | 45.07 | 159.6 MPa, is at 1.23, 10.1, 10.1 (0.079 mm from the surface of Left) |
| free | outcome 1, body 1 of shape 1 | 2.54 (2.68) | 72.39 | 108.7 MPa, is at 4, 0, 10 (0 mm from the surface of Left) |
| free | outcome 1, body 2 of shape 2 | 2.22 (2.58) | 61.46 | 124.1 MPa, is at 4, 0, 0 (0 mm from the surface of Left) |
| free | outcome 1, body 3 of shape 3 | 2.04 (2.49) | 52.25 | 135.2 MPa, is at 3.78, -1.3, 10 (0 mm from the surface of Left) |

pair and gravity are left out: their default weight for "stiff" is still being changed.

## BAD lines in full

- cut: `generative real BAD Outcome 1: the avoided body and the holes are free 1.5e+03 mm3 inside`
- cut: `generative real BAD in the solid too the holes are free and the kept bodies whole 1.49e+03 0`
- mill: `generative real BAD it holds what was asked below: Checked with a Static Stress study: a safety factor of 1.82 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more.`
- print: `generative real BAD Outcome 1: the avoided body and the holes are free 1.3e+03 mm3 inside`
- print: `generative real BAD in the solid too the holes are free and the kept bodies whole 1.31e+03 0`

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
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 20244 nodes, max von Mises 115.8 MPa, max displacement 0.2082 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20244 nodes, max von Mises 37.21 MPa, max displacement 0.05451 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 20633 nodes, max von Mises 138 MPa, max displacement 0.2086 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20633 nodes, max von Mises 44.95 MPa, max displacement 0.05463 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2, before 2.38
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2 (estimate 2.93), movement 0.2086 mm (estimate 0.2122), 48.95 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.0748, met True: 7 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 138 MPa, is at 1.84, -10, 10 (0.062 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 41.61 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 41.61 g
[Fission 180] making the body: exit 0:     ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
[Fission 180] Generative Study 1: outcome 1, 41.59 g of shape 2 gives   258.3 s  Try 2: finding the shape
generative real task 3D print, up +Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 373 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.048953465668317805, 'safety': 2.000476253399665, 'movement': 0.2085617869491571, 'stress': 137.96714633875703, 'state': 'meets', 'why': '', 'make': {'area': 97.17059938862873, 'kept': 0.08814962381490792, 'level': 0, 'share': 0.012223228837587544, 'words': '1.2 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 8.8 % more.'}}
generative real ok Outcome 1: one valid closed solid 1556 faces
generative real BAD Outcome 1: the avoided body and the holes are free 1.3e+03 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so 1.2 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 8.8 % more.
generative real ok a solid of Outcome 1 in the design 0.1 s, 18131 mm3 (the outcome: 18131)
generative real ok the kept and avoided bodies are as they were
generative real BAD in the solid too the holes are free and the kept bodies whole 1.31e+03 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 2.76 MB
generative real done 13
wrapper done 379 s
[Fission 180] simulation Study 1 - Static Stress solved: 20695 nodes, max von Mises 159.6 MPa, max displacement 0.2423 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20695 nodes, max von Mises 52.86 MPa, max displacement 0.0628 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 1.73 (estimate 1.81), movement 0.2423 mm (estimate 0.2725), 45.07 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.99, too thin 0.152, met True: 15 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 159.6 MPa, is at 1.23, 10.1, 10.1 (0.079 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 1.06 %, solid 1.22 %, the kept bodies' own 8.81 %
[Fission 180] Generative Study 1: done in 372 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## free: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 8141 nodes, max von Mises 108.7 MPa, max displacement 0.1787 mm
[Fission 180] simulation Study 1 - Static Stress solved: 8141 nodes, max von Mises 34.39 MPa, max displacement 0.0405 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.54 (estimate 2.68), movement 0.1787 mm (estimate 0.1724), 72.39 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.128, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 108.7 MPa, is at 4, 0, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 61.53 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 61.53 g
[Fission 180] simulation Study 1 - Static Stress solved: 15413 nodes, max von Mises 113 MPa, max displacement 0.1869 mm
[Fission 180] simulation Study 1 - Static Stress solved: 15413 nodes, max von Mises 34.08 MPa, max displacement 0.04402 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 18246 nodes, max von Mises 124.1 MPa, max displacement 0.1878 mm
[Fission 180] simulation Study 1 - Static Stress solved: 18246 nodes, max von Mises 35.74 MPa, max displacement 0.04411 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.22, before 2.44
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.22 (estimate 2.58), movement 0.1878 mm (estimate 0.1861), 61.46 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.27, too thin 0.07  258.3 s  It holds, trying a lighter one: a safety factor of 2.22 was found
generative real task Unrestricted {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 357 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.05224518544759263, 'safety': 2.0413751518211316, 'movement': 0.21430549930456486, 'stress': 135.20297812666996, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1426 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok a solid of Outcome 1 in the design 0.1 s, 19350 mm3 (the outcome: 19350)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 2.43 MB
generative real done 12
wrapper done 363 s
[Fission 180] Generative Study 1: outcome 1, its highest stress, 124.1 MPa, is at 4, 0, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 52.24 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 52.24 g
[Fission 180] simulation Study 1 - Static Stress solved: 17065 nodes, max von Mises 135.2 MPa, max displacement 0.2135 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17065 nodes, max von Mises 37.05 MPa, max displacement 0.05453 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 19754 nodes, max von Mises 134.6 MPa, max displacement 0.2143 mm
[Fission 180] simulation Study 1 - Static Stress solved: 19754 nodes, max von Mises 37.03 MPa, max displacement 0.05461 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.05, before 2.04
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.04 (estimate 2.49), movement 0.2143 mm (estimate 0.2232), 52.25 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.0744, met True: 7 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 135.2 MPa, is at 3.78, -1.3, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: done in 357 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## bracket: what it printed

```
bracket materials [{'youngs_mpa': 114000.0, 'poisson': 0.33000001311302185, 'density': 4430.0, 'yield_mpa': 910.0, 'ultimate_mpa': 975.5, 'key': 'titanium', 'name': 'Titanium'}]
bracket precheck []
```

## Kept files of runs with a BAD line

- cut: `generative-2-cut.FCStd` (0.10 MB)
- mill: `generative-2-mill.FCStd` (2.27 MB)
- print: `generative-2-print.FCStd` (2.76 MB)
