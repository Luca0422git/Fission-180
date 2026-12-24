# Generative Design: real runs

Commit: `2d8758055f4fa69d4d926feaca5bad92595817d3` (`next/gen-f`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

**Older commit: the round on 0b6f69f158e is in generative-2.md.**

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| mill | finished | 12 | 1 | Outcome 1 | 66.57 | 2.26 (asked 2) | 2.3 -> 2.26 | 3 | meets:  | 343.0 |
| cut | finished | 12 | 1 | Outcome 1 | 40.65 | 2.13 (asked 2) | 2.17 -> 2.13 | 3 | meets:  | 221.3 |
| print | finished | 13 | 0 | Outcome 1 | 48.95 | 2 (asked 2) | 2.38 -> 2 | 3 | meets:  | 553.5 |
| pair | finished | 9 | 3 | Outcome 1 | 30.78 | 0.489 (asked none) | not run (not near the limit) | 1 | below: Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.489. | 248.3 |
| pair | finished | 9 | 3 | Outcome 2 | 30.62 | 0.328 (asked none) | not run (not near the limit) | 1 | below: Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.328. | same run |
| gravity | finished | 6 | 1 | Outcome 1 | 30.68 | 0.697 (asked none) | not run (not near the limit) | 1 | below: Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.697. | 128.9 |
| bracket | stopped, to run on the newer commit | 0 | 0 | | | | |  | | 46.0 |

## BAD lines in full

- mill: `generative real BAD it can be made so 1.2 % of its surface cannot be reached by a 6 mm cutter from +Z, -Z. The bodies you keep and their holes: 0.74 % more.`
- cut: `generative real BAD it can be made so 7.7 % of its surface does not follow the cut along Z.`
- pair: `generative real BAD one of them is recommended None: None is recommended: no outcome kept the limits when it was checked with a Static Stress study. A stronger material, more room or a lower safety factor helps.`
- pair: `generative real BAD it holds what was asked below: Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.489.`
- pair: `generative real BAD it holds what was asked below: Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.328.`
- gravity: `generative real BAD it holds what was asked below: Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.697.`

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
[Fission 180] Generative Study 1: outcome 1, next: 41.61 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 41.61 g
[Fission 180] making the body: exit 0:      ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
[Fission 180] Generative Study 1: outcome 1, 41.59 g of shape 2 gives no sound solid, trying it thicker: The body could not be made into a clean solid (it goes through itself). Try cubes of another si  244.8 s  Try 2: finding the shape
generative real task 3D print, up +Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 545 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.048953465668317805, 'safety': 2.000476253399665, 'movement': 0.2085617869491571, 'stress': 137.96714633875703, 'state': 'meets', 'why': '', 'make': {'area': 97.17059938862873, 'kept': 0.08814962381490792, 'level': 0, 'share': 0.012223228837587544, 'words': '1.2 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 8.8 % more.'}}
generative real ok Outcome 1: one valid closed solid 1556 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so 1.2 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 8.8 % more.
[Fission 180] simulation Study 1 - Static Stress solved: 20695 nodes, max von Mises 159.6 MPa, max displacement 0.2423 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20695 nodes, max von Mises 52.86 MPa, max displacement 0.0628 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 1.73 (estimate 1.81), movement 0.2423 mm (estimate 0.2725), 45.07 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.99, too thin 0.152, met True: 15 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, next: 41.61 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 41.61 g
[Fission 180] making the body: exit 0:      ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
[Fission 180] Generative Study 1: outcome 1, 41.59 g of shape 3 gives no sound solid, trying it thicker: The body could not be made into a clean solid (it goes through itself). Try cubes of another size.
[Fission 180] simulation Study 1 - Static Stress solved: 20695 nodes, max von Mises 159.6 MPa, max displacement 0.2423 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20695 nodes, max von Mises 52.86 MPa, max displacement 0.0628 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 1.73 (estimate 1.81), movement 0.2423 mm (estimate 0.2725), 45.07 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.99, too thin 0.152, met True: 15 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 1.06 %, solid 1.22 %, the kept bodies' own 8.81 %
[Fission 180] Generative Study 1: done in 545 s
generative real ok a solid of Outcome 1 in the design 0.1 s, 18131 mm3 (the outcome: 18131)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 2.76 MB
generative real done 13
wrapper done 553 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## pair: what it printed

```
generative real task Unrestricted {'goal': 'stiff', 'mass': None} done Below the limits 242 s
generative real task 3D print, up +Z {'goal': 'stiff', 'mass': None} done Below the limits 242 s
generative real ok every outcome is there 2 of 2
generative real BAD one of them is recommended None: None is recommended: no outcome kept the limits when it was checked with a Static Stress study. A stronger material, more room or a lower safety factor helps.
generative real {'title': 'Outcome 1', 'mass': 0.03078354198620306, 'safety': 0.48902281351829746, 'movement': 0.7560177310902337, 'stress': 564.3908471555859, 'state': 'below', 'why': 'Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.489.', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1592 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real BAD it holds what was asked below: Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.489.
generative real {'title': 'Outcome 2', 'mass': 0.03061662185314688, 'safety': 0.328256610742009, 'movement': 0.8924146297648028, 'stress': 840.8056105134172, 'state': 'below', 'why': 'Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.328.', 'make': {'area': 51.070389362564704, 'kept': 0.11123026803363628, 'level': 0, 'share': 0.0081033349257346, 'words': '0.81 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 11 % more.'}}
generative real ok Outcome 2: one valid closed solid 1573 faces
generative real ok Outcome 2: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 2: the kept bodies are in it 0 mm3 missing
generative real BAD it holds what was asked below: Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.328.
generative real ok it can be made so 0.81 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 11 % more.
[Fission 180] Generative Study 1: 2 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 20559 nodes, max von Mises 564.4 MPa, max displacement 0.756 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20559 nodes, max von Mises 172.9 MPa, max displacement 0.2234 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 0.489 (estimate 1.2), movement 0.756 mm (estimate 0.7641), 30.78 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.459, too thin 0.5, met False: 50 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: For its weight this part is 54 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.
[Fission 180] Generative Study 1: outcome 2, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 20514 nodes, max von Mises 840.8 MPa, max displacement 0.8924 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20514 nodes, max von Mises 237.5 MPa, max displacement 0.3008 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 2, body 1 of shape 1: safety factor 0.328 (estimate 0.663), movement 0.8924 mm (estimate 0.9331), 30.62 g
[Fission 180] Generative Study 1: outcome 2, its search: efficiency 0.396, too thin 0.286, met False: 29 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: For its weight this part is 60 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.
[Fission 180] Generative Study 1: outcome 2, out of reach or hanging: mesh 0.81 %, solid 0.717 %, the kept bodies' own 11.1 %
[Fission 180] Generative Study 1: done, done in 241 s
generative real ok saved and opened again 1.66 MB
generative real done 12
wrapper done 248 s
```

## gravity: what it printed

```
generative real task Unrestricted {'goal': 'stiff', 'mass': None} done Below the limits 125 s
generative real ok its own weight bends it, in a load case of its own [{'at': [-0.1212, 10.1776, -0.1776], 'id': '3', 'label': 'Own weight', 'movement': 0.020635932973594735, 'safety': 15.0, 'stress': 10.445269347057309}]
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.030677781292449646, 'safety': 0.6967084034540381, 'movement': 0.7429622168349566, 'stress': 396.1485158377421, 'state': 'below', 'why': 'Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.697.', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1454 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real BAD it holds what was asked below: Checked with a Static Stress study: it breaks or bends for good: the safety factor is 0.697.
generative real ok saved and opened again 0.81 MB
generative real done 7
wrapper done 129 s
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 17666 nodes, max von Mises 396.1 MPa, max displacement 0.743 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17666 nodes, max von Mises 139.7 MPa, max displacement 0.2194 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17666 nodes, max von Mises 10.45 MPa, max displacement 0.02064 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 0.697 (estimate 0.854), movement 0.743 mm (estimate 0.7312), 30.68 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.475, too thin 0.485, met False: 49 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: For its weight this part is 52 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.
[Fission 180] Generative Study 1: done in 125 s
```

## bracket: what it printed

```
bracket materials [{'youngs_mpa': 114000.0, 'poisson': 0.33000001311302185, 'density': 4430.0, 'yield_mpa': 910.0, 'ultimate_mpa': 975.5, 'key': 'titanium', 'name': 'Titanium'}]
bracket precheck []
```

## Kept files of runs with a BAD line

- mill: `generative-mill.FCStd` (3.33 MB)
- cut: `generative-cut.FCStd` (0.10 MB)
- pair: `generative-pair.FCStd` (1.66 MB)
- gravity: `generative-gravity.FCStd` (0.81 MB)
