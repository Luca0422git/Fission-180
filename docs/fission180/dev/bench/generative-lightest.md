# Generative Design: real runs, the new search for the lightest part (trial)

Commit: `933f58b7555d3cab6548b336995bdfe750407965` (`next/gen-f`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| cut | finished | 14 | 1 | Outcome 1 | 54.26 | 1.71 (asked 2) | not run (not near the limit) | 3 | below: Checked with a Static Stress study: a safety factor of 1.71 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more. | 443.4 |
| free | waiting | 0 | 0 | | | | |  | |  |

## Where each weight tried has its highest stress

| Run | Body | Safety factor (estimate) | Weight (g) | Highest stress, place and distance to a kept body |
|---|---|---|---|---|
| cut | outcome 1, body 1 of shape 1 | 1.44 (1.81) | 43.2 | 192.3 MPa, is at 3.87, -0.998, 10 (0 mm from the surface of Left) |
| cut | outcome 1, body 2 of shape 2 | 1.63 (1.79) | 49.81 | 169.7 MPa, is at 3.99, -0.262, 10 (0 mm from the surface of Left) |
| cut | outcome 1, body 3 of shape 3 | 1.71 (1.78) | 54.26 | 161.2 MPa, is at 3.95, 0.654, 10 (0.000023 mm from the surface of Left) |

## Every check of a body

make: which of the bodies made (`make-N` in the kept inputs). Stress is the one that decided. Seconds: from start to end, and what its solves took. Held rims, those at the deciding place first: how much the rim's stress grew on the finer mesh (times), and how much of it counts (share).

| Run | make | State | Weight (g) | Safety factor | Stress (MPa) | At | Evenness of its element | Solves | Seconds (solving) | Held rims |
|---|---|---|---|---|---|---|---|---|---|---|
| cut | 2 | done | 43.2 | 1.44 | 192.3 | 3.87, -0.998, 10 | 0.23 | 2 | 16.1 (15.3) | **DOES NOT COUNT: decided by a rim with a share between 0 and 1.** Fixed 1, case 1: 230.8 MPa, times 1.14, share 0.61; Fixed 1, case 2: 35.59 MPa, times 1.01, share 1 |
| cut | 4 | done | 49.81 | 1.63 | 169.7 | 3.99, -0.262, 10 | 0.21 | 2 | 27.1 (26) | **DOES NOT COUNT: decided by a rim with a share between 0 and 1.** Fixed 1, case 1: 225.8 MPa, times 1.17, share 0.34; Fixed 1, case 2: 36.1 MPa, times 1.01, share 1 |
| cut | 6 | done | 54.26 | 1.71 | 161.2 | 3.95, 0.654, 10 | 0.16 | 2 | 17.3 (16.6) | **DOES NOT COUNT: decided by a rim with a share between 0 and 1.** Fixed 1, case 1: 228.8 MPa, times 1.15, share 0.45; Fixed 1, case 2: 36.46 MPa, times 1.01, share 1 |

## Editable forms

- `generative form cut, Outcome 1: A form is made only of a part that keeps the limits. Make a solid body of it.`

## Bodies left out, refused, or repeated, and what the search did then

- cut: [Fission 180] Generative Study 1: outcome 1, 40 g of shape 1 is left out: The shape could not be made into a smooth body: an opening would be closed near (15.04, 0.02894, 5.017) mm. Try smaller cubes, or let more material stay. Next: 43.2 g, the same shape
- cut: [Fission 180] Generative Study 1: outcome 1, shape 1 cannot be made 49.81 g heavy (43.2 g was checked)
- cut: [Fission 180] Generative Study 1: outcome 1, 55.09 g of shape 2 is left out: The shape could not be made into a smooth body: an opening would be closed near (22.06, 0.2498, 5) mm. Try smaller cubes, or let more material stay. Next: 57.28 g, another shape
- cut: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.000279 %, solid 0 %, the kept bodies' own 0 %

## BAD lines in full

- cut: `generative real BAD it holds what was asked below: Checked with a Static Stress study: a safety factor of 1.71 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more.`

## cut: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, the estimate on cubes sees no part that is strong enough; it starts with half of the space and the study decides: Even the whole part only reaches a safety factor of about 1.8, not 2.6: use a stronger material, a smaller load or more room.
[Fission 180] Generative Study 1: outcome 1, a search for 40 g
KEPT inputs of make-1
[Fission 180] making the body: exit 0: home/user/bench-genrun5/home-cut/Mod/Fission180/fission180/voxel_solid.py", line 57, in solid
[Fission 180] Generative Study 1: outcome 1, 40 g of shape 1 is left out: The shape could not be made into a smooth body: an opening would be closed near (15.04, 0.02894, 5.017) mm. Try smaller cubes, or let more material stay. Next: 43.2 g, the same shape
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 10899 nodes, max von Mises 202.7 MPa, max displacement 0.3993 mm
[Fission 180] simulation Study 1 - Static Stress solved: 10899 nodes, max von Mises 39.56 MPa, max displacement 0.07706 mm
[Fission 180] simulation Study 1 - Static Stress solved: 19585 nodes, max von Mises 230.8 MPa, max displacement 0.3995 mm
[Fission 180] simulation Study 1 - Static Stress solved: 19585 nodes, max von Mises 39.7 MPa, max displacement 0.0771 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.44 (estimate 1.81), movement 0.3995 mm (estimate 0.4118), 43.2 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 192.3 MPa, is at 3.87, -0.998, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 49.81 g, the same shape
KEPT inputs of make-3
[Fission 180] Generative Study 1: outcome 1, shape 1 cannot be made 49.81 g heavy (43.2 g was checked)
[Fission 180] Generative Study 1: outcome 1, next: 49.81 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 49.81 g
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 13040 nodes, max von Mises 193.6 MPa, max displacement 0.3462 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13040 nodes, max von Mises 35.8 MPa, max displacement 0.0496 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22757 nodes, max von Mises 225.8 MPa, max displacement 0.3463 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22757 nodes, max von Mises 36.1 MPa, max displacement 0.04962 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 1.63 (estimate 1.79), movement 0.3463 mm (estimate 0.358), 49.81 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.165, met True: 17 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 169.7 MPa, is at 3.99, -0.262, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 55.09 g, the same shape
KEPT inputs of make-5
[Fission 180] making the body: exit 0: le "/home/user/bench-genrun5/home-cut/Mod/Fission180/fission180/voxel_solid.py", line 57, in solid
[Fission 180] Generative Study 1: outcome 1, 55.09 g of shape 2 is left out: The shape could not be made into a smooth body: an opening would be closed near (22.06, 0.2498, 5) mm. Try smaller cubes, or let more material stay. Next: 57.28 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 57.28 g
KEPT inputs of make-6
[Fission 180] simulation Study 1 - Static Stress solved: 11631 nodes, max von Mises 198.1 MPa, max displacement 0.3181 mm
[Fission 180] simulation Study 1 - Static Stress solved: 11631 nodes, max von Mises 36.23 MPa, max displacement 0.04668 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20630 nodes, max von Mises 228.8 MPa, max displacement 0.3181 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20630 nodes, max von Mises 36.46 MPa, max displacement 0.04669 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 1.71 (estimate 1.78), movement 0.3181 mm (estimate 0.3449), 54.26 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.19, too thin 0.179, met True: 18 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 161.2 MPa, is at 3.95, 0.654, 10 (0.000023 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.000279 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] Generative Study 1: done in 442 s
generative real task Cutting along Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Below the limits 442 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.05425950305904827, 'safety': 1.7125720629035412, 'movement': 0.31809972492568167, 'stress': 161.161101467498, 'state': 'below', 'why': 'Checked with a Static Stress study: a safety factor of 1.71 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more.', 'make': {'area': 0.019715303895613972, 'kept': 0.0, 'level': 0, 'share': 2.7905552669942987e-06, 'words': 'One outline all through.'}}
generative real ok Outcome 1: one valid closed solid 47 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real BAD it holds what was asked below: Checked with a Static Stress study: a safety factor of 1.71 was found where 2 was asked. The highest stress is at Left, a body you keep: made thicker or bigger it carries more.
generative real ok it can be made so One outline all through.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.0 s, 20096 mm3 (the outcome: 20096)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form cut, Outcome 1: A form is made only of a part that keeps the limits. Make a solid body of it.
generative real ok a form, or the reason and the solid A form is made only of a part that keeps the limits. Make a solid body of it.
generative real ok saved and opened again 0.08 MB
generative real done 15
wrapper done 443 s
```

## Kept files of runs with a BAD line

- cut, the mesher's inputs of every body made (`make-N`: in.npz, in.json, shape.brep, keep*.brep, rule.pkl, and make.log, out.json or failed.txt where there was one): `generative-lightest-cut-inputs.tar.xz` (0.01 MB)
- cut: `generative-lightest-cut.FCStd` (0.08 MB)
