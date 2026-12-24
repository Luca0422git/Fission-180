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
| print | finished | 13 | 0 | Outcome 1 | 45.7 | 2.67 (asked 2) | 2.48 -> 2.76 | 5 | meets:  | 637.2 |
| free | finished | 12 | 0 | Outcome 1 | 50.49 | 2.07 (asked 2) | 2.25 -> 2.27, 2.13 -> 2.11, 2.13 -> 2.07 | 3 | meets:  | 332.4 |
| bracket | finished | 0 | 2 | Outcome 1 | 1321 | 0.288 (asked 1.1) | not run (not near the limit) | 2 | below: Checked with a Static Stress study: a safety factor of 0.288 was found where 1.1 was asked, so it breaks or bends for good. | 3512.4 |
| bracket | finished | 0 | 2 | Outcome 2 | 1223 | 0.319 (asked 1.1) | not run (not near the limit) | 3 | below: Checked with a Static Stress study: a safety factor of 0.319 was found where 1.1 was asked, so it breaks or bends for good. | same run |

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
| print | outcome 1, body 1 of shape 1 | 1.85 (2.93) | 49.16 | 149.3 MPa, is at 10.9, -1.99, 4.13 (0.95 mm from the surface of Left) |
| print | outcome 1, body 2 of shape 1 | 2.86 (2.93) | 55.15 | 96.46 MPa,   282.2 s  It holds, trying a lighter one: a safety factor of 2.86 was found |
| print | outcome 1, body 3 of shape 1 | 2.48 (2.93) | 53.84 | 111.3 MPa, is at 3.74, -1.43, 10 (0.000019 mm from the surface of Left) |
| print | outcome 1, body 4 of shape 2 | 2.67 (2.77) | 45.7 | 103.2 MPa, is at 3.65, -1.64, 0 (0.000033 mm from the surface of Left) |
| print | outcome 1, body 5 of shape 3 | 1.19 (1.85) | 39.06 | 232.8 MPa, is at 10.1, -9.86, 10.1 (0.12 mm from the surface of Left) |
| free | outcome 1, body 1 of shape 1 | 2.25 (2.66) | 69.65 | 122.8 MPa, is at 4, 0, 0 (0 mm from the surface of Left) |
| free | outcome 1, body 2 of shape 2 | 2.11 (2.56) | 59.11 | 130.8 MPa, is at 4, 0, 0 (0 mm from the surface of Left) |
| free | outcome 1, body 3 of shape 3 | 2.07 (2.38) | 50.49 | 133.1 MPa, is at 4, 0, 10 (0 mm from the surface of Left) |
| bracket | outcome 1, body 1 of shape 1 | 0.259 (1.47) | 776.6 | 3510 MPa, is at 15.1, 28.3, 0 (0.33 mm from the surface of Bolt 1) |
| bracket | outcome 1, body 2 of shape 2 | 0.288 (2.38) | 1321 | 3161 MPa, is at 169, 26.5, 0 (0.35 mm from the surface of Bolt 2) |
| bracket | outcome 2, body 1 of shape 1 | 0.213 (1.49) | 717.4 | 4278 MPa, is at 19.1, 28, 0 (0.37 mm from the surface of Bolt 1) |
| bracket | outcome 2, body 2 of shape 2 | 0.319 (2.81) | 1223 | 2848 MPa, is at 167, 4.75, 9.13 (0.18 mm from the surface of Bolt 2) |
| bracket | outcome 2, body 3 of shape 1 | 0.262 (1.49) | 902.4 | 3470 MPa, is at 15.3, 3.48, 0 (0.54 mm from the surface of Bolt 1) |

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

## What a verdict could rest on: the highest stress away from the held face

Highest von Mises stress (MPa) among the nodes farther than d (mm) from the held cylinder (radius 4, Z 0 to 10, its rims included), whichever load case is worst (always Load Case 1); behind it the node's place. The hole's radius is 4 mm, so d = 1 is a quarter of it. The first column is the local element size asked for at the rim (mm).

### mill, Fixed, control on the rim at Z 0 only (the five meshes above)

| Rim | d = 0 (all nodes) | d = 0.25 | d = 0.5 | d = 1 | d = 1.5 | d = 2 | d = 3 |
|---|---|---|---|---|---|---|---|
| usual, 3.14 | 129.5 at 4, -0, 0 | 111.3 at 4.53, 1.08, 0 | 111.3 at 4.53, 1.08, 0 | 107.7 at 4.95, -1.14, 0 | 98.7 at 5.81, -0.07, 10 | 96.4 at 5.98, 1.29, 0 | 80.7 at 7.04, 1.73, 0 |
| 1/2, 1.57 | 172.6 at 3.77, 1.35, 0 | 136.4 at 3.92, 1.85, 0 | 132.0 at 4.33, 1.26, 0 | 117.1 at 4.9, 1.17, 0 | 108.5 at 5.79, -1.15, 0 | 92.9 at 6.53, 1.06, 10 | 84.1 at 7.62, -0.15, 10 |
| 1/4, 0.785 | 183.3 at 3.92, 0.8, 0 | 155.0 at 4.15, 1.09, 0 | 143.3 at 4.65, -0.43, 0 | 107.2 at 5, -0.17, 0.64 | 99.7 at 5.81, -0.07, 10 | 91.9 at 6.53, 1.06, 10 | 81.0 at 7.62, -0.15, 10 |
| 1/8, 0.393 | 238.1 at 3.99, -0.22, 0 | 169.4 at 4.22, 0.55, 0 | 147.9 at 4.46, 0.69, 0 | 106.5 at 4.89, -1.56, 10 | 100.2 at 5.81, -0.07, 10 | 92.8 at 6.53, 1.06, 10 | 83.0 at 7.62, -0.15, 10 |
| 1/16, 0.196 | 281.7 at 3.86, -1.04, 0 | 178.9 at 4.26, 0.24, 0 | 136.3 at 4.24, 1.55, 0 | 111.5 at 5.02, -0.5, 0 | 100.2 at 5.81, -0.07, 10 | 92.2 at 6.08, -0.21, 0 | 82.2 at 7.62, -0.15, 10 |
| usual against the finest | -54.0 % | -37.8 % | -18.4 % | -3.4 % | -1.6 % | +4.6 % | -1.7 % |
| 1/8 against 1/16 | -15.5 % | -5.3 % | +8.5 % | -4.5 % | +0.0 % | +0.7 % | +1.0 % |
| highest of all meshes against the lowest | 117.6 % | 60.8 % | 32.9 % | 10.0 % | 10.0 % | 4.9 % | 4.2 % |

### mill, Fixed, control on both rims of the hole

| Rim | d = 0 (all nodes) | d = 0.25 | d = 0.5 | d = 1 | d = 1.5 | d = 2 | d = 3 |
|---|---|---|---|---|---|---|---|
| usual, 3.14 | 129.5 at 4, -0, 0 | 111.3 at 4.53, 1.08, 0 | 111.3 at 4.53, 1.08, 0 | 107.7 at 4.95, -1.14, 0 | 98.7 at 5.81, -0.07, 10 | 96.4 at 5.98, 1.29, 0 | 80.7 at 7.04, 1.73, 0 |
| 1/2, 1.57 | 173.2 at 3.77, 1.35, 0 | 136.5 at 3.92, 1.85, 0 | 133.4 at 4.33, 1.26, 0 | 123.7 at 5.07, -0.06, 10 | 107.9 at 5.79, -1.15, 0 | 96.7 at 6.17, -1.24, 10 | 79.3 at 6.71, -1.99, 10 |
| 1/4, 0.785 | 192.5 at 3.98, -0.39, 0 | 154.7 at 4.15, 1.09, 0 | 142.6 at 4.68, 0.49, 10 | 122.0 at 4.76, 1.58, 10 | 95.4 at 5.78, -0.52, 0 | 88.5 at 6.53, -0.09, 10 | 80.2 at 7.2, -0.65, 10 |
| 1/8, 0.393 | 235.1 at 3.99, -0.22, 0 | 166.8 at 4.26, 0.43, 10 | 154.7 at 4.47, -0.54, 10 | 111.1 at 4.95, 0.73, 0 | 99.8 at 5.44, 0.87, 0 | 92.7 at 6.13, 0.64, 10 | 80.9 at 7.13, -0.85, 0 |
| 1/16, 0.196 | 268.8 at 3.99, -0.27, 0 | 182.8 at 4.26, 0.24, 0 | 144.9 at 4.52, 0.18, 10 | 109.2 at 5.03, 0.09, 0 | 99.8 at 5.5, 0.38, 0 | 92.8 at 6.08, -0.21, 0 | 77.7 at 7.32, -0, 0 |
| usual against the finest | -51.8 % | -39.1 % | -23.2 % | -1.4 % | -1.1 % | +3.9 % | +3.9 % |
| 1/8 against 1/16 | -12.5 % | -8.7 % | +6.7 % | +1.7 % | +0.0 % | -0.1 % | +4.0 % |
| highest of all meshes against the lowest | 107.6 % | 64.2 % | 39.0 % | 14.9 % | 13.2 % | 9.2 % | 4.0 % |

### pair, unrestricted, Fixed, control on both rims

| Rim | d = 0 (all nodes) | d = 0.25 | d = 0.5 | d = 1 | d = 1.5 | d = 2 | d = 3 |
|---|---|---|---|---|---|---|---|
| usual, 3.14 | 130.0 at 3.63, 1.68, 10 | 110.0 at 4.69, 1.35, 10 | 110.0 at 4.69, 1.35, 10 | 106.8 at 4.91, 1.16, 0 | 101.5 at 5.53, -0.22, 0 | 92.4 at 6.02, 1.43, 10 | 85.4 at 7.05, -0.44, 0 |
| 1/2, 1.57 | 166.4 at 3.93, 0.74, 10 | 138.8 at 4.36, 0.46, 10 | 128.4 at 4.55, -0.47, 0 | 115.9 at 5.1, -0.94, 0 | 109.2 at 5.52, -0.15, 0 | 94.3 at 6.09, 0.71, 10 | 85.0 at 15.21, 7.52, -0.31 |
| 1/4, 0.785 | 197.9 at 3.92, 0.79, 0 | 158.8 at 4.22, 0.6, 0 | 140.3 at 4.52, 0.41, 0 | 123.0 at 5.03, 0.53, 10 | 94.3 at 5.48, 1.24, 0 | 88.1 at 6.09, 0.58, 0 | 82.2 at 14.39, 8.81, -0.11 |
| 1/8, 0.393 | 224.4 at 3.87, 1, 10 | 170.1 at 4.26, -0.13, 0 | 151.4 at 4.45, 0.7, 0 | 111.3 at 4.81, -1.41, 10 | 95.3 at 5.49, -0.57, 10 | 88.7 at 6.07, -0.44, 10 | 85.1 at 15.12, -8.13, -0.28 |
| 1/16, 0.196 | 301.9 at 3.92, 0.77, 0 | 181.4 at 4.23, -0.37, 10 | 136.2 at 4.55, 0.15, 10 | 108.9 at 5.04, -0.14, 0 | 94.5 at 5.57, 0.74, 0 | 87.3 at 6.06, -0, 0 | 83.0 at 15.41, -7.83, -0.37 |
| usual against the finest | -56.9 % | -39.4 % | -19.3 % | -1.9 % | +7.4 % | +5.9 % | +2.9 % |
| 1/8 against 1/16 | -25.7 % | -6.2 % | +11.1 % | +2.2 % | +0.9 % | +1.6 % | +2.6 % |
| highest of all meshes against the lowest | 132.3 % | 64.9 % | 37.6 % | 15.2 % | 15.8 % | 8.0 % | 3.9 % |

### mill, Pin (radial, axial) and Right's hole held along Y

| Rim | d = 0 (all nodes) | d = 0.25 | d = 0.5 | d = 1 | d = 1.5 | d = 2 | d = 3 |
|---|---|---|---|---|---|---|---|
| usual, 3.14 | 194.9 at 4, -0, 0 | 155.3 at 4.53, 1.08, 0 | 155.3 at 4.53, 1.08, 0 | 138.4 at 4.95, -1.14, 0 | 117.0 at 5.81, -0.07, 10 | 94.3 at 5.98, 1.29, 0 | 80.5 at 7.04, 1.73, 0 |
| 1/2, 1.57 | 228.3 at 3.92, -0.79, 10 | 181.3 at 4.41, -0.46, 10 | 170.2 at 4.65, 0.4, 10 | 137.8 at 5.07, -0.06, 10 | 114.2 at 5.5, -1.08, 10 | 102.0 at 5.79, 1.58, 10 | 81.5 at 6.71, -1.99, 10 |
| 1/4, 0.785 | 261.6 at 3.98, -0.39, 0 | 202.2 at 4.34, 0.24, 10 | 174.0 at 4.34, 1.22, 10 | 135.8 at 4.76, 1.58, 10 | 104.0 at 5.78, -0.52, 0 | 92.9 at 6.53, -0.09, 10 | 81.3 at 7.2, -0.65, 10 |
| 1/8, 0.393 | 303.3 at 3.98, -0.43, 0 | 218.5 at 4.28, 0.18, 10 | 189.5 at 4.47, -0.54, 10 | 132.9 at 5.04, -0.44, 10 | 111.7 at 5.44, 0.87, 0 | 98.8 at 6.13, 0.64, 10 | 82.6 at 7.05, 0.5, 10 |
| 1/16, 0.196 | 338.8 at 3.99, -0.27, 0 | 231.4 at 4.26, 0.24, 0 | 182.0 at 4.52, 0.18, 10 | 131.6 at 5.03, 0.09, 0 | 111.7 at 5.5, 0.38, 0 | 99.3 at 6.08, -0.21, 0 | 79.2 at 7.32, -0, 0 |
| usual against the finest | -42.5 % | -32.9 % | -14.7 % | +5.2 % | +4.7 % | -5.0 % | +1.7 % |
| 1/8 against 1/16 | -10.5 % | -5.6 % | +4.1 % | +1.0 % | -0.0 % | -0.5 % | +4.4 % |
| highest of all meshes against the lowest | 73.8 % | 49.0 % | 22.0 % | 5.2 % | 12.4 % | 9.8 % | 4.4 % |

### pair, unrestricted, Pin and Right's hole held along Y

| Rim | d = 0 (all nodes) | d = 0.25 | d = 0.5 | d = 1 | d = 1.5 | d = 2 | d = 3 |
|---|---|---|---|---|---|---|---|
| usual, 3.14 | 186.9 at 4, -0, 10 | 139.6 at 4.91, 1.16, 0 | 139.6 at 4.91, 1.16, 0 | 139.6 at 4.91, 1.16, 0 | 124.3 at 5.53, -0.22, 0 | 96.0 at 5.81, 2.32, 0 | 85.9 at 7.05, -0.44, 0 |
| 1/2, 1.57 | 225.2 at 4, -0, 10 | 186.1 at 4.36, 0.46, 10 | 167.5 at 4.55, -0.47, 0 | 130.3 at 5.1, -0.94, 0 | 119.4 at 5.52, 0.06, 10 | 99.6 at 6.09, 0.71, 10 | 85.2 at 15.21, 7.52, -0.31 |
| 1/4, 0.785 | 264.2 at 3.92, 0.79, 0 | 209.7 at 4.22, 0.6, 0 | 178.1 at 4.52, 0.26, 10 | 140.9 at 5.03, 0.53, 10 | 103.7 at 5.48, 1.24, 0 | 95.2 at 6.09, 0.58, 0 | 82.4 at 14.39, 8.81, -0.11 |
| 1/8, 0.393 | 292.0 at 3.98, -0.4, 10 | 222.6 at 4.26, -0.13, 0 | 186.2 at 4.51, -0.25, 0 | 128.6 at 4.81, -1.41, 10 | 107.7 at 5.49, -0.57, 10 | 95.0 at 6.07, -0.44, 10 | 85.2 at 15.12, -8.13, -0.28 |
| 1/16, 0.196 | 363.2 at 3.92, 0.77, 0 | 229.5 at 4.23, -0.37, 10 | 171.6 at 4.55, 0.15, 10 | 130.6 at 5.04, -0.14, 0 | 105.1 at 5.57, -0.45, 10 | 93.8 at 6.06, -0, 0 | 83.1 at 15.41, -7.83, -0.37 |
| usual against the finest | -48.5 % | -39.2 % | -18.6 % | +6.9 % | +18.2 % | +2.4 % | +3.4 % |
| 1/8 against 1/16 | -19.6 % | -3.0 % | +8.5 % | -1.6 % | +2.4 % | +1.3 % | +2.6 % |
| highest of all meshes against the lowest | 94.3 % | 64.4 % | 33.4 % | 9.6 % | 19.9 % | 6.2 % | 4.3 % |

### Read together

- Nearer than 1 mm (d = 0.25 and 0.5) the number still depends on the mesh.
- d = 1 mm (a quarter of the radius) is the smallest at which the usual mesh and the finest agree within about 3 % (mill -3.4 and -1.4 %, pair -1.9 %). Part of that is luck: on the meshes between them (1/2, 1/4) the same number is up to 13 % higher. The usual mesh has only 27 (mill) and 18 (pair) nodes between 0.5 and 1 mm from the face and 53 and 64 between 1 and 1.5 mm, so what it shows depends on where they happen to lie. With elements of about 0.4 mm at the rim (1/8, a tenth of the radius) the number at 1 mm is 1.7 % (mill) and 2.2 % (pair) off the finest where both rims are refined (4.5 % for mill with only one refined).
- Only d = 3 mm stays within about 4 % on all five meshes, but the number is then 24 to 29 % lower than at 1 mm.
- Pin with its usual options is refused: the part could still turn about the pin ("Body is not held enough"). With Tangential on as well it gives the same numbers as Fixed to the last digit. With a sideways hold at the other boss its peak at the rim is higher than with Fixed and grows with every finer mesh too.

## Does it carry over? Simple parts of our own

Aluminium 6061 (yield 276 MPa), one end loaded. Plate 120 x 60 x 10 mm, hole 30 mm from one end, held Fixed on the whole hole; far end pushed down (200 N, across the plate) or aside (500 N, in its plane). Beam 100 x 20 x 10 mm, held Fixed on its end face; pushed down 100 N (over the 10 mm) or aside 200 N (over the 20 mm). Local Mesh Control on the rims, sizes as a share of the radius r or the thickness t = 10 mm. Highest von Mises stress (MPa) among nodes farther than the distance (same shares) from the held face.

**The rim's number is not always unreal.** Pushed aside, in the plate's own plane, it settles (second finest against finest -0.1, -0.1 and -0.6 %), and leaving out 0.25 r would lose about a third of it: 216.7 of 316.3, 53.6 of 80.8 and 9.7 of 15.0 MPa. For the 2 mm hole that turns a safety factor of 0.87 into 1.27. Pushed down, it grows with every finer mesh.

### hole radius 2 mm, down

| Rim elements | rim included | > 0.0625 r | > 0.125 r | > 0.25 r | > 0.375 r | > 0.5 r | > 0.75 r | > 1 r |
|---|---|---|---|---|---|---|---|---|
| usual | 102.52 | 82.90 | 82.90 | 82.90 | 82.90 | 72.61 | 69.60 | 55.49 |
| 0.4r | 143.73 | 113.03 | 113.03 | 100.24 | 93.54 | 73.13 | 64.82 | 54.34 |
| 0.2r | 168.14 | 130.32 | 121.93 | 108.62 | 85.52 | 77.70 | 61.03 | 54.28 |
| 0.1r | 226.23 | 156.15 | 133.03 | 93.27 | 79.72 | 73.09 | 61.21 | 51.55 |
| 0.05r | 261.66 | 167.64 | 118.24 | 94.15 | 81.97 | 72.58 | 61.36 | 53.29 |
| the usual mesh against the finest | -60.8 % | -50.6 % | -29.9 % | -11.9 % | +1.1 % | +0.0 % | +13.4 % | +4.1 % |
| the second finest against the finest | -13.5 % | -6.9 % | +12.5 % | -0.9 % | -2.7 % | +0.7 % | -0.2 % | -3.3 % |

### hole radius 2 mm, aside

| Rim elements | rim included | > 0.0625 r | > 0.125 r | > 0.25 r | > 0.375 r | > 0.5 r | > 0.75 r | > 1 r |
|---|---|---|---|---|---|---|---|---|
| usual | 287.47 | 202.27 | 193.35 | 193.35 | 184.24 | 160.43 | 129.59 | 108.97 |
| 0.4r | 305.37 | 243.66 | 241.16 | 208.96 | 175.46 | 157.18 | 122.78 | 92.16 |
| 0.2r | 319.19 | 268.93 | 247.16 | 208.55 | 182.08 | 158.39 | 123.31 | 83.74 |
| 0.1r | 315.94 | 278.50 | 253.00 | 211.25 | 189.60 | 159.70 | 106.81 | 85.53 |
| 0.05r | 316.33 | 278.78 | 253.42 | 216.66 | 177.02 | 159.61 | 111.31 | 86.06 |
| the usual mesh against the finest | -9.1 % | -27.4 % | -23.7 % | -10.8 % | +4.1 % | +0.5 % | +16.4 % | +26.6 % |
| the second finest against the finest | -0.1 % | -0.1 % | -0.2 % | -2.5 % | +7.1 % | +0.1 % | -4.0 % | -0.6 % |

### hole radius 4 mm, down

| Rim elements | rim included | > 0.0625 r | > 0.125 r | > 0.25 r | > 0.375 r | > 0.5 r | > 0.75 r | > 1 r |
|---|---|---|---|---|---|---|---|---|
| usual | 50.44 | 39.94 | 39.94 | 39.94 | 39.94 | 34.51 | 33.24 | 29.85 |
| 0.4r | 65.26 | 53.82 | 53.82 | 48.31 | 44.55 | 38.58 | 35.81 | 26.97 |
| 0.2r | 78.61 | 63.66 | 58.70 | 54.70 | 43.67 | 38.93 | 30.60 | 26.72 |
| 0.1r | 97.03 | 76.74 | 67.80 | 46.07 | 39.97 | 36.49 | 32.23 | 28.27 |
| 0.05r | 121.87 | 81.18 | 61.54 | 46.74 | 41.25 | 37.78 | 31.80 | 27.28 |
| the usual mesh against the finest | -58.6 % | -50.8 % | -35.1 % | -14.6 % | -3.2 % | -8.6 % | +4.5 % | +9.4 % |
| the second finest against the finest | -20.4 % | -5.5 % | +10.2 % | -1.4 % | -3.1 % | -3.4 % | +1.4 % | +3.6 % |

### hole radius 4 mm, aside

| Rim elements | rim included | > 0.0625 r | > 0.125 r | > 0.25 r | > 0.375 r | > 0.5 r | > 0.75 r | > 1 r |
|---|---|---|---|---|---|---|---|---|
| usual | 73.78 | 48.98 | 48.98 | 48.98 | 44.54 | 41.67 | 26.43 | 20.99 |
| 0.4r | 78.84 | 62.73 | 62.73 | 52.62 | 45.37 | 39.47 | 28.41 | 19.95 |
| 0.2r | 80.51 | 69.47 | 64.56 | 53.51 | 45.98 | 37.11 | 27.13 | 20.97 |
| 0.1r | 80.71 | 71.12 | 63.99 | 53.69 | 44.71 | 36.58 | 27.19 | 21.09 |
| 0.05r | 80.77 | 71.49 | 64.33 | 53.56 | 43.37 | 37.21 | 28.14 | 21.15 |
| the usual mesh against the finest | -8.7 % | -31.5 % | -23.9 % | -8.5 % | +2.7 % | +12.0 % | -6.1 % | -0.8 % |
| the second finest against the finest | -0.1 % | -0.5 % | -0.5 % | +0.2 % | +3.1 % | -1.7 % | -3.4 % | -0.3 % |

### hole radius 10 mm, down

| Rim elements | rim included | > 0.0625 r | > 0.125 r | > 0.25 r | > 0.375 r | > 0.5 r | > 0.75 r | > 1 r |
|---|---|---|---|---|---|---|---|---|
| usual | 23.07 | 21.14 | 21.14 | 21.14 | 19.88 | 19.88 | 17.42 | 15.67 |
| 0.4r | 27.54 | 26.36 | 26.36 | 25.81 | 25.07 | 19.33 | 16.86 | 15.67 |
| 0.2r | 33.24 | 30.11 | 29.55 | 27.64 | 22.13 | 20.13 | 16.55 | 14.72 |
| 0.1r | 41.40 | 34.37 | 32.83 | 26.09 | 21.65 | 20.03 | 17.17 | 14.82 |
| 0.05r | 49.18 | 38.16 | 28.28 | 24.13 | 21.75 | 20.02 | 16.40 | 14.42 |
| the usual mesh against the finest | -53.1 % | -44.6 % | -25.2 % | -12.4 % | -8.6 % | -0.7 % | +6.2 % | +8.7 % |
| the second finest against the finest | -15.8 % | -9.9 % | +16.1 % | +8.1 % | -0.5 % | +0.0 % | +4.7 % | +2.8 % |

### hole radius 10 mm, aside

| Rim elements | rim included | > 0.0625 r | > 0.125 r | > 0.25 r | > 0.375 r | > 0.5 r | > 0.75 r | > 1 r |
|---|---|---|---|---|---|---|---|---|
| usual | 13.08 | 9.43 | 9.43 | 9.43 | 8.21 | 7.60 | 5.74 | 5.74 |
| 0.4r | 14.55 | 11.54 | 11.54 | 9.81 | 8.35 | 7.06 | 5.70 | 5.70 |
| 0.2r | 14.71 | 12.65 | 11.73 | 10.01 | 8.22 | 7.17 | 5.74 | 5.74 |
| 0.1r | 14.93 | 13.11 | 11.83 | 9.55 | 8.16 | 6.94 | 5.72 | 5.72 |
| 0.05r | 15.03 | 13.17 | 11.78 | 9.69 | 8.07 | 7.01 | 5.72 | 5.72 |
| the usual mesh against the finest | -13.0 % | -28.4 % | -20.0 % | -2.7 % | +1.7 % | +8.5 % | +0.2 % | +0.2 % |
| the second finest against the finest | -0.6 % | -0.4 % | +0.4 % | -1.4 % | +1.0 % | -1.0 % | -0.0 % | -0.0 % |

### beam, flat held face, down

| Rim elements | rim included | > 0.025 t | > 0.05 t | > 0.1 t | > 0.15 t | > 0.2 t | > 0.25 t | > 0.5 t | > 1 t |
|---|---|---|---|---|---|---|---|---|---|
| usual | 28.29 | 28.29 | 28.29 | 28.29 | 28.29 | 28.29 | 28.29 | 28.29 | 26.28 |
| 0.2t | 30.19 | 30.19 | 30.19 | 30.19 | 30.19 | 28.86 | 28.15 | 28.00 | 26.72 |
| 0.1t | 39.63 | 35.05 | 32.54 | 29.81 | 28.26 | 28.26 | 28.26 | 27.85 | 26.81 |
| 0.05t | 50.45 | 40.43 | 33.58 | 28.37 | 28.09 | 28.09 | 28.09 | 27.98 | 26.74 |
| 0.025t | 60.84 | 40.12 | 30.85 | 28.04 | 28.03 | 28.03 | 28.03 | 27.92 | 26.75 |
| the usual mesh against the finest | -53.5 % | -29.5 % | -8.3 % | +0.9 % | +0.9 % | +0.9 % | +0.9 % | +1.3 % | -1.7 % |
| the second finest against the finest | -17.1 % | +0.8 % | +8.9 % | +1.2 % | +0.2 % | +0.2 % | +0.2 % | +0.2 % | -0.0 % |

### beam, flat held face, aside

| Rim elements | rim included | > 0.025 t | > 0.05 t | > 0.1 t | > 0.15 t | > 0.2 t | > 0.25 t | > 0.5 t | > 1 t |
|---|---|---|---|---|---|---|---|---|---|
| usual | 30.01 | 30.01 | 30.01 | 30.01 | 30.01 | 30.01 | 30.01 | 27.99 | 26.11 |
| 0.2t | 35.27 | 33.29 | 33.29 | 32.07 | 31.34 | 29.21 | 29.18 | 28.30 | 27.04 |
| 0.1t | 48.96 | 42.54 | 37.63 | 32.24 | 28.45 | 28.26 | 28.26 | 28.13 | 26.95 |
| 0.05t | 63.31 | 47.09 | 39.49 | 30.78 | 29.27 | 28.46 | 28.14 | 28.14 | 26.83 |
| 0.025t | 76.76 | 50.57 | 35.44 | 30.62 | 28.86 | 28.19 | 28.19 | 28.19 | 26.80 |
| the usual mesh against the finest | -60.9 % | -40.7 % | -15.3 % | -2.0 % | +4.0 % | +6.4 % | +6.4 % | -0.7 % | -2.6 % |
| the second finest against the finest | -17.5 % | -6.9 % | +11.4 % | +0.5 % | +1.4 % | +1.0 % | -0.2 % | -0.2 % | +0.1 % |

## Where the 10 % line lies, and other sections

Same plates, 500 N at an angle between aside (0 degrees, in the plate's plane) and down (90 degrees). MPa. Rule tried: growth of the peak from rim elements of 0.2 r to 0.1 r up to 10 %: the rim counts (0.1 r); more: the highest stress outside 0.25 r. Last column: the part of the load in the plate's plane alone, whose stress at the rim is settled.

| Hole radius | Load | Rim, 0.2 r | 0.1 r | 0.05 r | Growth 0.2 to 0.1 r | Outside 0.25 r (0.1 r) | The rule takes | In-plane part alone, at the rim |
|---|---|---|---|---|---|---|---|---|
| 2 mm | 0 deg | 319.2 | 315.9 | 316.3 | -1.0 % | 211.2 | rim 315.9 | 315.9 |
| 2 mm | 2 deg | 319.6 | 322.7 | 323.6 | +0.9 % | 212.0 | rim 322.7 | 315.8 |
| 2 mm | 5 deg | 333.8 | 336.7 | 338.5 | +0.9 % | 215.1 | rim 336.7 | 314.7 |
| 2 mm | 10 deg | 355.7 | 359.7 | 362.4 | +1.1 % | 224.4 | rim 359.7 | 311.1 |
| 2 mm | 15 deg | 375.2 | 380.6 | 385.2 | +1.4 % | 234.2 | rim 380.6 | 305.2 |
| 2 mm | 20 deg | 392.1 | 399.3 | 408.6 | +1.8 % | 242.8 | rim 399.3 | 296.9 |
| 2 mm | 30 deg | 417.6 | 430.1 | 454.5 | +3.0 % | 256.3 | rim 430.1 | 273.6 |
| 2 mm | 45 deg | 436.4 | 490.9 | 524.0 | +12.5 % | 265.3 | outside 265.3 | 223.4 |
| 2 mm | 90 deg | 420.4 | 565.6 | 654.1 | +34.5 % | 233.2 | outside 233.2 | 0.0 |
| 2 mm | pull along the plate | 8.0 | 9.7 | 11.1 | +21.6 % | 4.9 | outside 4.9 | |
| 4 mm | 0 deg | 80.5 | 80.7 | 80.8 | +0.2 % | 53.7 | rim 80.7 | 80.7 |
| 4 mm | 2 deg | 84.2 | 84.4 | 84.8 | +0.2 % | 54.1 | rim 84.4 | 80.7 |
| 4 mm | 5 deg | 89.8 | 90.4 | 91.2 | +0.7 % | 56.6 | rim 90.4 | 80.4 |
| 4 mm | 10 deg | 98.8 | 100.4 | 103.9 | +1.6 % | 62.0 | rim 100.4 | 79.5 |
| 4 mm | 15 deg | 107.5 | 111.9 | 121.5 | +4.1 % | 67.3 | rim 111.9 | 78.0 |
| 4 mm | 20 deg | 116.4 | 124.5 | 140.5 | +6.9 % | 72.3 | rim 124.5 | 75.8 |
| 4 mm | 30 deg | 134.0 | 149.2 | 179.1 | +11.3 % | 81.1 | outside 81.1 | 69.9 |
| 4 mm | 45 deg | 157.2 | 185.1 | 231.8 | +17.8 % | 93.3 | outside 93.3 | 57.1 |
| 4 mm | 90 deg | 196.5 | 242.6 | 304.7 | +23.4 % | 115.2 | outside 115.2 | 0.0 |
| 4 mm | pull along the plate | 4.2 | 4.7 | 5.8 | +12.7 % | 2.7 | outside 2.7 | |
| 10 mm | 0 deg | 14.7 | 14.9 | 15.0 | +1.5 % | 9.5 | rim 14.9 | 14.9 |
| 10 mm | 2 deg | 16.1 | 16.3 | 16.6 | +1.4 % | 10.5 | rim 16.3 | 14.9 |
| 10 mm | 5 deg | 18.3 | 19.0 | 19.9 | +3.5 % | 12.2 | rim 19.0 | 14.9 |
| 10 mm | 10 deg | 22.8 | 25.1 | 27.4 | +10.1 % | 15.2 | outside 15.2 | 14.7 |
| 10 mm | 15 deg | 27.4 | 32.6 | 36.0 | +19.0 % | 18.6 | outside 18.6 | 14.4 |
| 10 mm | 20 deg | 33.5 | 40.3 | 45.6 | +20.5 % | 23.4 | outside 23.4 | 14.0 |
| 10 mm | 30 deg | 45.5 | 55.4 | 64.1 | +21.8 % | 33.1 | outside 33.1 | 12.9 |
| 10 mm | 45 deg | 61.5 | 75.2 | 88.8 | +22.3 % | 46.2 | outside 46.2 | 10.6 |
| 10 mm | 90 deg | 83.1 | 103.5 | 122.9 | +24.5 % | 65.2 | outside 65.2 | 0.0 |
| 10 mm | pull along the plate | 1.9 | 2.2 | 2.4 | +14.5 % | 1.5 | outside 1.5 | |

Cantilevers 100 mm long, held at the flat end face, width x 10 mm, highest stress (MPa) farther than the distance (mm) from it:

| Section, load | Elements at the rim | 0 | 0.5 | 1 | 1.5 | 2 | 3 | 4 | 5 | 8 |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 x 10, down (over 10) | usual | 59.43 | 59.43 | 59.43 | 59.43 | 59.43 | 59.43 | 59.43 | 56.45 | 53.87 |
| 10 x 10, down (over 10) | 2mm | 59.58 | 59.58 | 59.58 | 59.58 | 57.07 | 56.93 | 56.93 | 56.66 | 55.27 |
| 10 x 10, down (over 10) | 1mm | 75.05 | 64.54 | 59.47 | 57.22 | 57.22 | 56.92 | 56.92 | 56.77 | 55.31 |
| 10 x 10, down (over 10) | 0.5mm | 104.72 | 67.55 | 57.42 | 56.81 | 56.81 | 56.81 | 56.81 | 56.70 | 55.24 |
| 10 x 10, down (over 10) | 0.25mm | 122.48 | 63.53 | 57.39 | 56.79 | 56.79 | 56.79 | 56.79 | 56.71 | 55.18 |
| 10 x 10, aside (over width) | usual | 58.44 | 58.44 | 58.44 | 58.44 | 58.44 | 58.44 | 58.44 | 55.66 | 54.43 |
| 10 x 10, aside (over width) | 2mm | 59.82 | 59.82 | 59.82 | 59.82 | 58.35 | 57.06 | 56.95 | 56.63 | 55.33 |
| 10 x 10, aside (over width) | 1mm | 74.83 | 64.61 | 58.82 | 56.94 | 56.94 | 56.94 | 56.94 | 56.75 | 55.26 |
| 10 x 10, aside (over width) | 0.5mm | 104.68 | 67.92 | 57.59 | 56.78 | 56.78 | 56.78 | 56.78 | 56.69 | 55.28 |
| 10 x 10, aside (over width) | 0.25mm | 122.46 | 64.97 | 57.21 | 56.80 | 56.80 | 56.80 | 56.80 | 56.71 | 55.19 |
| 10 x 10, 45 | usual | 76.23 | 76.23 | 76.23 | 76.23 | 76.23 | 76.23 | 76.23 | 76.23 | 76.23 |
| 10 x 10, 45 | 2mm | 82.41 | 82.41 | 82.41 | 77.74 | 77.74 | 77.74 | 77.74 | 77.74 | 76.15 |
| 10 x 10, 45 | 1mm | 105.07 | 90.85 | 77.77 | 77.77 | 77.77 | 77.77 | 77.77 | 77.77 | 76.60 |
| 10 x 10, 45 | 0.5mm | 144.00 | 91.54 | 77.66 | 77.66 | 77.66 | 77.66 | 77.66 | 77.66 | 76.64 |
| 10 x 10, 45 | 0.25mm | 171.99 | 87.37 | 77.70 | 77.70 | 77.70 | 77.70 | 77.70 | 77.70 | 77.03 |
| 10 x 10, pull | usual | 10.69 | 10.69 | 10.69 | 10.69 | 10.69 | 10.69 | 10.69 | 10.30 | 10.20 |
| 10 x 10, pull | 2mm | 13.05 | 11.64 | 11.11 | 10.47 | 10.47 | 10.47 | 10.47 | 10.47 | 10.21 |
| 10 x 10, pull | 1mm | 17.30 | 13.22 | 11.31 | 10.45 | 10.45 | 10.45 | 10.45 | 10.42 | 10.18 |
| 10 x 10, pull | 0.5mm | 24.42 | 14.09 | 10.51 | 10.41 | 10.41 | 10.41 | 10.41 | 10.41 | 10.26 |
| 10 x 10, pull | 0.25mm | 28.57 | 13.47 | 10.98 | 10.46 | 10.46 | 10.46 | 10.46 | 10.46 | 10.24 |
| 20 x 10, down (over 10) | usual | 28.29 | 28.29 | 28.29 | 28.29 | 28.29 | 28.29 | 28.29 | 28.29 | 26.96 |
| 20 x 10, down (over 10) | 2mm | 30.19 | 30.19 | 30.19 | 30.19 | 28.86 | 28.15 | 28.15 | 28.00 | 26.96 |
| 20 x 10, down (over 10) | 1mm | 39.63 | 32.54 | 29.81 | 28.26 | 28.26 | 28.26 | 28.04 | 27.85 | 27.13 |
| 20 x 10, down (over 10) | 0.5mm | 50.45 | 33.58 | 28.37 | 28.09 | 28.09 | 28.09 | 28.09 | 27.98 | 27.29 |
| 20 x 10, down (over 10) | 0.25mm | 60.84 | 30.85 | 28.04 | 28.03 | 28.03 | 28.03 | 28.03 | 27.92 | 27.33 |
| 20 x 10, aside (over width) | usual | 15.00 | 15.00 | 15.00 | 15.00 | 15.00 | 15.00 | 15.00 | 13.99 | 13.53 |
| 20 x 10, aside (over width) | 2mm | 17.63 | 16.65 | 16.04 | 15.67 | 14.61 | 14.19 | 14.19 | 14.15 | 13.73 |
| 20 x 10, aside (over width) | 1mm | 24.48 | 18.81 | 16.12 | 14.22 | 14.13 | 14.12 | 14.12 | 14.07 | 13.79 |
| 20 x 10, aside (over width) | 0.5mm | 31.65 | 19.75 | 15.39 | 14.64 | 14.23 | 14.07 | 14.07 | 14.07 | 13.78 |
| 20 x 10, aside (over width) | 0.25mm | 38.38 | 17.72 | 15.31 | 14.43 | 14.10 | 14.10 | 14.10 | 14.10 | 13.76 |
| 20 x 10, 45 | usual | 28.19 | 28.19 | 28.19 | 28.19 | 28.19 | 28.19 | 28.19 | 28.19 | 28.19 |
| 20 x 10, 45 | 2mm | 32.82 | 31.72 | 31.72 | 30.06 | 28.41 | 28.41 | 28.41 | 28.41 | 28.25 |
| 20 x 10, 45 | 1mm | 44.64 | 36.15 | 29.24 | 28.72 | 28.42 | 28.42 | 28.42 | 28.42 | 28.36 |
| 20 x 10, 45 | 0.5mm | 57.81 | 36.58 | 30.14 | 28.79 | 28.53 | 28.53 | 28.53 | 28.53 | 28.33 |
| 20 x 10, 45 | 0.25mm | 70.12 | 34.16 | 29.73 | 28.60 | 28.49 | 28.49 | 28.49 | 28.49 | 28.40 |
| 20 x 10, pull | usual | 5.45 | 5.45 | 5.45 | 5.45 | 5.45 | 5.45 | 5.45 | 5.45 | 5.15 |
| 20 x 10, pull | 2mm | 7.56 | 6.64 | 6.26 | 5.79 | 5.33 | 5.16 | 5.16 | 5.16 | 5.14 |
| 20 x 10, pull | 1mm | 10.60 | 7.71 | 6.24 | 5.42 | 5.14 | 5.14 | 5.14 | 5.14 | 5.14 |
| 20 x 10, pull | 0.5mm | 13.70 | 8.18 | 5.94 | 5.38 | 5.25 | 5.14 | 5.14 | 5.14 | 5.14 |
| 20 x 10, pull | 0.25mm | 16.59 | 7.30 | 6.01 | 5.62 | 5.32 | 5.13 | 5.13 | 5.13 | 5.13 |
| 40 x 10, down (over 10) | usual | 13.55 | 13.55 | 13.55 | 13.55 | 13.55 | 13.55 | 13.55 | 13.55 | 13.48 |
| 40 x 10, down (over 10) | 2mm | 15.99 | 15.99 | 15.99 | 15.99 | 15.28 | 13.83 | 13.64 | 13.51 | 13.47 |
| 40 x 10, down (over 10) | 1mm | 18.70 | 16.74 | 16.22 | 14.76 | 13.96 | 13.79 | 13.52 | 13.45 | 13.41 |
| 40 x 10, down (over 10) | 0.5mm | 23.96 | 18.44 | 14.13 | 14.11 | 13.92 | 13.59 | 13.51 | 13.45 | 13.45 |
| 40 x 10, down (over 10) | 0.25mm | 30.51 | 15.71 | 14.13 | 13.78 | 13.62 | 13.60 | 13.54 | 13.44 | 13.37 |
| 40 x 10, aside (over width) | usual | 3.95 | 3.95 | 3.95 | 3.95 | 3.95 | 3.95 | 3.95 | 3.53 | 3.32 |
| 40 x 10, aside (over width) | 2mm | 5.68 | 5.01 | 4.61 | 4.45 | 4.02 | 3.74 | 3.70 | 3.58 | 3.41 |
| 40 x 10, aside (over width) | 1mm | 7.42 | 5.75 | 4.67 | 4.00 | 3.93 | 3.68 | 3.62 | 3.60 | 3.42 |
| 40 x 10, aside (over width) | 0.5mm | 9.45 | 5.75 | 4.48 | 4.08 | 3.87 | 3.65 | 3.61 | 3.58 | 3.42 |
| 40 x 10, aside (over width) | 0.25mm | 11.38 | 5.56 | 4.58 | 4.09 | 3.81 | 3.64 | 3.61 | 3.59 | 3.40 |
| 40 x 10, 45 | usual | 11.46 | 11.46 | 11.46 | 11.46 | 11.46 | 11.46 | 11.46 | 11.46 | 11.46 |
| 40 x 10, 45 | 2mm | 12.95 | 12.55 | 12.54 | 12.54 | 11.61 | 11.61 | 11.61 | 11.60 | 11.56 |
| 40 x 10, 45 | 1mm | 16.81 | 14.28 | 12.10 | 11.63 | 11.63 | 11.63 | 11.63 | 11.63 | 11.55 |
| 40 x 10, 45 | 0.5mm | 21.39 | 14.15 | 11.77 | 11.64 | 11.64 | 11.64 | 11.64 | 11.64 | 11.62 |
| 40 x 10, 45 | 0.25mm | 25.99 | 13.94 | 11.92 | 11.68 | 11.68 | 11.68 | 11.68 | 11.68 | 11.64 |
| 40 x 10, pull | usual | 2.83 | 2.83 | 2.83 | 2.83 | 2.83 | 2.83 | 2.83 | 2.73 | 2.66 |
| 40 x 10, pull | 2mm | 4.62 | 3.94 | 3.57 | 3.36 | 3.00 | 2.70 | 2.64 | 2.64 | 2.56 |
| 40 x 10, pull | 1mm | 6.05 | 4.60 | 3.61 | 3.12 | 2.90 | 2.76 | 2.70 | 2.65 | 2.55 |
| 40 x 10, pull | 0.5mm | 7.71 | 4.58 | 3.50 | 3.06 | 2.93 | 2.76 | 2.70 | 2.66 | 2.55 |
| 40 x 10, pull | 0.25mm | 9.28 | 4.45 | 3.60 | 3.17 | 2.92 | 2.76 | 2.70 | 2.65 | 2.55 |

## Why the bracket fails: its test holds and loads the wrong faces

`generative_bracket.loads` takes the faces from `generative_check.hole()`, which gives the FIRST cylindrical face of a body. On the bosses of the other tests that is the hole; on the bracket's rings it is the outside: radius 12.0 instead of the bolt's 5.16 mm, and on the lugs 15.52 instead of the pin's 9.52 mm.

- In the search those outer faces are held and loaded all round (held nodes at radius 10.0 to 14.0 mm).
- In the finished part most of them are inside the material: 30 to 43 % of the four held faces are left, and 4 and 6 % of the two loaded ones. So the check pushes 35.6 kN through two slivers of 43 and 69 mm2 and holds what is left of the outside.
- That fits what was seen: every body moves 2.3 to 3.4 times as far as the search expected, the peaks lie 0.2 to 0.5 mm outside the rings, and two bodies could not be checked ("Force 1: the face it was on is not in the new part").
- The sums of the forces are the same in the search and in the check (35585.8 N up), and the material beside the rings is not thinner than the density says.

So the numbers of this bracket say nothing about the engine against the published bracket. They have to be made again with the holes' own faces.

Measured as asked, distances from the bolt HOLES (radius 5.16 mm): the peaks of Up, Out and Slanted lie 6.8 to 7.4 mm away from the holes, so leaving out 0.25 r changes nothing here.

## BAD lines in full

- cut: `generative real BAD it holds what was asked below: Checked with a Static Stress study: a safety factor of 1.97 was found where 2 was asked. The highest stress is at the rim of the face of Left that is held Fixed: a study holds it perfectly stiff there, which a real bolt does not. Hold it with a Pin, or make that body thicker.`
- bracket: `bracket BAD Outcome 1: 1321 g, 35 % less than the original, safety factor 0.29 against yield`
- bracket: `bracket BAD Outcome 2: 1223 g, 40 % less than the original, safety factor 0.32 against yield`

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
KEPT inputs of make-1
CHECKED {"state": "done", "make": 1, "safety": 1.8482169708369254, "stress": 149.33311637919834, "at": [10.9483, -1.9917, 4.1305], "element": 0.0, "usual": 10.577334257741882, "nodes": 17810, "movement": 0.2026543983910591, "mass": 0.049163027253434334}
KEPT inputs of make-2
CHECKED {"state": "done", "make": 2, "safety": 2.8612481192454675, "stress": 96.46140023423878, "at": [3.6039, 1.7355, 0.0], "element": 0.0, "usual": 10.577334257741882, "nodes": 17354, "movement": 0.17209390939589142, "mass": 0.055149545315874134}
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 17810 nodes, max von Mises 149.3 MPa, max displacement 0.2027 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17810 nodes, max von Mises 33.22 MPa, max displacement 0.05379 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.85 (estimate 2.93), movement 0.2027 mm (estimate 0.2122), 49.16 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.0748, met True: 7 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 149.3 MPa, is at 10.9, -1.99, 4.13 (0.95 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 55.09 g, the same shape
[Fission 180] simulation Study 1 - Static Stress solved: 17354 nodes, max von Mises 96.46 MPa, max displacement 0.1721 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17354 nodes, max von Mises 32.94 MPa, max displacement 0.04644 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 2.86 (estimate 2.93), movement 0.1721 mm (estimate 0.2122), 55.15 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.0748, met True: 7 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 96.46 MPa,   282.2 s  It holds, trying a lighter one: a safety factor of 2.86 was found
KEPT inputs of make-3
CHECKED {"state": "done", "make": 3, "safety": 2.478763266514565, "stress": 111.34584884666648, "at": [3.7359, -1.4293, 10.0], "element": 0.0, "usual": 10.577334257741882, "nodes": 17896, "movement": 0.17738486307499038, "mass": 0.05383751423817081}
CHECKED {"state": "done", "make": 3, "safety": 2.755143131917284, "stress": 100.1762836938107, "at": [4.0, -0.0, 10.0], "element": 6.346400554645129, "usual": 6.346400554645129, "nodes": 19850, "movement": 0.17758818603829168, "mass": 0.05383751423817081}
KEPT inputs of make-4
CHECKED {"state": "done", "make": 4, "safety": 2.6738442424319864, "stress": 103.22216815029027, "at": [3.6488, -1.6389, 0.0], "element": 0.0, "usual": 10.577334257741882, "nodes": 19275, "movement": 0.20782927731850004, "mass": 0.04569686496931274}
KEPT inputs of make-5
[Fission 180] Generative Study 1: outcome 1, next: 53.78 g, the same shape
[Fission 180] simulation Study 1 - Static Stress solved: 17896 nodes, max von Mises 111.3 MPa, max displacement 0.1774 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17896 nodes, max von Mises 33.82 MPa, max displacement 0.04773 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 19850 nodes, max von Mises 100.2 MPa, max displacement 0.1776 mm
[Fission 180] simulation Study 1 - Static Stress solved: 19850 nodes, max von Mises 32.43 MPa, max displacement 0.0478 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.76, before 2.48
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 1: safety factor 2.48 (estimate 2.93), movement 0.1776 mm (estimate 0.2122), 53.84 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.0748, met True: 7 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 111.3 MPa, is at 3.74, -1.43, 10 (0.000019 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 45.76 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 45.76 g
[Fission 180] simulation Study 1 - Static Stress solved: 19275 nodes, max von Mises 103.2 MPa, max displacement 0.2078 mm
[Fission 180] simulation Study 1 - Static Stress solved: 19275 nodes, max von Mises 33.03 MPa, max displacement 0.0618 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 2: safety factor 2.67 (estimate 2.77), movement 0.2078 mm (estimate 0.2017), 45.7 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.148, met True: 15 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 103.2 MPa, is at 3.65, -1.64, 0 (0.000033 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 38.84 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 38.84 g
generative real task 3D print, up +Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 629 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04569686496931274, 'safety': 2.6738442424319864, 'movement': 0.20782927731850004, 'stress': 103.22216815029027, 'state': 'meets', 'why': '', 'make': {'area': 90.55229413372642, 'kept': 0.08889189956527958, 'level': 0, 'share': 0.0114698057619703, 'words': '1.1 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 8.9 % more.'}}
generative real ok Outcome 1: one valid closed solid 1700 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so 1.1 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 8.9 % more.
generative real ok a solid of Outcome 1 in the design 0.1 s, 16925 mm3 (the outcome: 16925)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 2.95 MB
generative real done 13
wrapper done 637 s
[Fission 180] simulation Study 1 - Static Stress solved: 18632 nodes, max von Mises 232.8 MPa, max displacement 0.349 mm
[Fission 180] simulation Study 1 - Static Stress solved: 18632 nodes, max von Mises 76.65 MPa, max displacement 0.09495 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 3: safety factor 1.19 (estimate 1.85), movement 0.349 mm (estimate 0.3296), 39.06 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.872, too thin 0.153, met True: 15 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: For its weight this part is 13 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 232.8 MPa, is at 10.1, -9.86, 10.1 (0.12 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 1.15 %, solid 1.14 %, the kept bodies' own 8.88 %
[Fission 180] Generative Study 1: done in 629 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## free: what it printed

```
KEPT inputs of make-1
CHECKED {"state": "done", "make": 1, "safety": 2.2466590183773225, "stress": 122.84908290148296, "at": [4.0, -0.0, 0.0], "element": 0.0, "usual": 9.658743821394241, "nodes": 10330, "movement": 0.19772864676861965, "mass": 0.06965130398141611}
CHECKED {"state": "done", "make": 1, "safety": 2.274126559186674, "stress": 121.36527709289386, "at": [4.0, -0.0, 0.0], "element": 5.795246292836544, "usual": 5.795246292836544, "nodes": 10806, "movement": 0.20075853768245275, "mass": 0.06965130398141611}
KEPT inputs of make-2
CHECKED {"state": "done", "make": 2, "safety": 2.128334070498708, "stress": 129.67889008858845, "at": [4.0, -0.0, 0.0], "element": 0.0, "usual": 9.087284524988583, "nodes": 14353, "movement": 0.20702087813394526, "mass": 0.05911480257839208}
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 10330 nodes, max von Mises 122.8 MPa, max displacement 0.1977 mm
[Fission 180] simulation Study 1 - Static Stress solved: 10330 nodes, max von Mises 34.61 MPa, max displacement 0.04187 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 10806 nodes, max von Mises 121.4 MPa, max displacement 0.2008 mm
[Fission 180] simulation Study 1 - Static Stress solved: 10806 nodes, max von Mises 33.94 MPa, max displacement 0.04194 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.27, before 2.25
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.25 (estimate 2.66), movement 0.2008 mm (estimate 0.193), 69.65 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.129, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 122.8 MPa, is at 4, 0, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 59.2 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 59.2 g
[Fission 180] simulation Study 1 - Static Stress solved: 14353 nodes, max von Mises 129.7 MPa, max displacement 0.207 mm
[Fission 180] simulation Study 1 - Static Stress solved: 14353 nodes, max von Mises 34.59 MPa, max displacement 0.04475 mm
[Fission 180] shape check done: Done
KEPT inputs of make-3
CHECKED {"state": "done", "make": 3, "safety": 2.1262658472769314, "stress": 129.80502901528894, "at": [3.5509, 1.8414, 10.0], "element": 0.0, "usual": 9.087284524988583, "nodes": 13508, "movement": 0.23617813796151058, "mass": 0.05048823561077122}
CHECKED {"state": "done", "make": 3, "safety": 2.073708449116217, "stress": 133.09489099956505, "at": [4.0, -0.0, 10.0], "element": 5.452370714993149, "usual": 5.452370714993149, "nodes": 15030, "movement": 0.2366962537543484, "mass": 0.05048823561077122}
generative real task Unrestricted {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 327 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.05048823561077122, 'safety': 2.073708449116217, 'movement': 0.2366962537543484, 'stress': 133.09489099956505, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1234 faces
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok a solid of Outcome 1 in the design 0.1 s, 18699 mm3 (the outcome: 18699)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 2.15 MB
generative real done 12
wrapper done 332 s
[Fission 180] simulation Study 1 - Static Stress solved: 16220 nodes, max von Mises 130.8 MPa, max displacement 0.2072 mm
[Fission 180] simulation Study 1 - Static Stress solved: 16220 nodes, max von Mises 35.29 MPa, max displacement 0.04498 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.11, before 2.13
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.11 (estimate 2.56), movement 0.2072 mm (estimate 0.2081), 59.11 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.26, too thin 0.0664, met True: 7 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 130.8 MPa, is at 4, 0, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 50.25 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 50.25 g
[Fission 180] simulation Study 1 - Static Stress solved: 13508 nodes, max von Mises 129.8 MPa, max displacement 0.2362 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13508 nodes, max von Mises 40.59 MPa, max displacement 0.05665 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 15030 nodes, max von Mises 133.1 MPa, max displacement 0.2367 mm
[Fission 180] simulation Study 1 - Static Stress solved: 15030 nodes, max von Mises 41.72 MPa, max displacement 0.05676 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.07, before 2.13
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.07 (estimate 2.38), movement 0.2367 mm (estimate 0.2504), 50.49 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0491, met True
[Fission 180] Generative Study 1: outcome 1, its highest stress, 133.1 MPa, is at 4, 0, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: done in 327 s
[Fission 180] Design from Outcome 1 made from Outcome 1
```

## bracket: what it printed

```
bracket materials [{'youngs_mpa': 114000.0, 'poisson': 0.33000001311302185, 'density': 4430.0, 'yield_mpa': 910.0, 'ultimate_mpa': 975.5, 'key': 'titanium', 'name': 'Titanium'}]
bracket precheck []
KEPT inputs of make-1
CHECKED {"state": "done", "make": 1, "safety": 0.25925726768476853, "stress": 3510.026963280624, "at": [15.1136, 28.2954, -0.0], "element": 0.0, "usual": 22.64799344983624, "nodes": 17478, "movement": 0.9114735758918083, "mass": 0.7765582863868777}
[Fission 180] Generative Study 1: 2 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 17478 nodes, max von Mises 3510 MPa, max displacement 0.9115 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17478 nodes, max von Mises 2317 MPa, max displacement 0.7012 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17478 nodes, max von Mises 1764 MPa, max displacement 0.408 mm
[Fission 180] simulation Study 1 - Static Stress solved: 17478 nodes, max von Mises 513.7 MPa, max displacement 0.1271 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 0.259 (estimate 1.47), movement 0.9115 mm (estimate 0.3446), 776.6 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.8, too thin 0.0737, met True: 7 % of the shape is thinner than the 8.17 mm its ribs should have: let more material stay, or use cubes smaller than 2.72 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts com     686 s  Unrestricted, Titanium: Trying again: the check found a safety factor of 0.259
KEPT inputs of make-2
CHECKED {"state": "done", "make": 2, "safety": 0.2878999823896016, "stress": 3160.819922415068, "at": [168.531, 26.4798, 0.0], "element": 0.0, "usual": 23.073148063959028, "nodes": 20437, "movement": 0.6123453881385978, "mass": 1.321271991126676}
KEPT inputs of make-3
CHECKED {"state": "failed", "make": 3, "safety": null, "stress": null, "at": null, "element": null, "usual": null, "nodes": null, "movement": null, "mass": null}
KEPT inputs of make-4
CHECKED {"state": "done", "make": 4, "safety": 0.21271454174342913, "stress": 4278.033803150228, "at": [19.0999, 27.9738, 0.0], "element": 0.0, "usual": 22.296827414933777, "nodes": 23099, "movement": 0.6519482345232633, "mass": 0.717401822693291}
KEPT inputs of make-5
[Fission 180] Generative Study 1: outcome 1, its highest stress, 3510 MPa, is at 15.1, 28.3, 0 (0.33 mm from the surface of Bolt 1)
[Fission 180] Generative Study 1: outcome 1, next: 1320 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 1320 g
[Fission 180] simulation Study 1 - Static Stress solved: 20437 nodes, max von Mises 3161 MPa, max displacement 0.6123 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20437 nodes, max von Mises 2197 MPa, max displacement 0.4928 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20437 nodes, max von Mises 1600 MPa, max displacement 0.2839 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20437 nodes, max von Mises 523.8 MPa, max displacement 0.09252 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 0.288 (estimate 2.38), movement 0.6123 mm (estimate 0.1789), 1321 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.84, too thin 0.0237, met True
[Fission 180] Generative Study 1: outcome 1, its highest stress, 3161 MPa, is at 169, 26.5, 0 (0.35 mm from the surface of Bolt 2)
[Fission 180] Generative Study 1: outcome 1, next: 976.8 g, the same shape
[Fission 180] shape check failed: Force 1: the face it was on is not in the new part, so it cannot be checked there.
[Fission 180] Generative Study 1: outcome 2, a search for the objective
[Fission 180] simulation Study 1 - Static Stress solved: 23099 nodes, max von Mises 4278 MPa, max displacement 0.6519 mm
[Fission 180] simulation Study 1 - Static Stress solved: 23099 nodes, max von Mises 2624 MPa, max displacement 0.4403 mm
[Fission 180] simulation Study 1 - Static Stress solved: 23099 nodes, max von Mises 2441 MPa, max displacement 0.3511 mm
[Fission 180] simulation Study 1 - Static Stress solved: 23099 nodes, max von Mises 764.6 MPa, max displacement 0.1238 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 2, body 1 of shape 1: safety factor 0.213 (estimate 1.49), movement 0.6519 mm (estimate 0.2605), 717.4 g
[Fission 180] Generative Study 1: outcome 2, its search: efficiency 1.54, too thin 0.0445, met True: The ribs are only about two cubes (5.4 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.8 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 2, its highest stress, 4278 MPa, is at 19.1, 28, 0 (0.37 mm from the surface of Bolt 1)
[Fission 180] Generative Study 1: outcome 2, next: 1220 g, another shape
[Fission 180] Generative Study 1: outcome 2, a search for 1220 g
KEPT inputs of make-6
CHECKED {"state": "done", "make": 6, "safety": 0.262210863002852, "stress": 3470.489321375301, "at": [15.3264, 3.4784, -0.0], "element": 0.0, "usual": 22.537143749741666, "nodes": 21503, "movement": 0.5919079099741783, "mass": 0.9024258950896686}
KEPT inputs of make-7
CHECKED {"state": "failed", "make": 7, "safety": null, "stress": null, "at": null, "element": null, "usual": null, "nodes": null, "movement": null, "mass": null}
bracket task Unrestricted done Below the limits
bracket task 3D print, up +Z done Below the limits
bracket outcome {'title': 'Outcome 1', 'mass': 1.321271991126676, 'safety': 0.2878999823896016, 'movement': 0.6123453881385978, 'stress': 3160.819922415068, 'state': 'below', 'why': 'Checked with a Static Stress study: a safety factor of 0.288 was found where 1.1 was asked, so it breaks or bends for good.', 'cases': [{'at': [168.531, 26.4798, 0.0], 'id': '1', 'label': 'Up', 'movement': 0.6123453881385978, 'safety': 0.2878999823896016, 'stress': 3160.819922415068}, {'at': [144.993, 103.502, 0.0], 'id': '2', 'label': 'Out', 'movement': 0.4928436193743407, 'safety': 0.4141992490172553, 'stress': 2197.0102605427223}, {'at': [156.389, 81.4563, -0.0], 'id': '3', 'label': 'Slanted', 'movement': 0.28386207401174607, 'safety': 0.5688509759264345, 'stress': 1599.7159862791268}, {'at': [67.6605, 8.7128, 57.6595], 'id': '4', 'label': 'Twist', 'movement': 0.0925230761063255, 'safety': 1.7372443647201
bracket BAD Outcome 1: 1321 g, 35 % less than the original, safety factor 0.29 against yield
bracket outcome {'title': 'Outcome 2', 'mass': 1.2226223418541404, 'safety': 0.31946966236717056, 'movement': 0.42596677529625476, 'stress': 2848.4707851668413, 'state': 'below', 'why': 'Checked with a Static Stress study: a safety factor of 0.319 was found where 1.1 was asked, so it breaks or bends for good.', 'cases': [{'at': [166.538, 4.7525, 9.1284], 'id': '1', 'label': 'Up', 'movement': 0.42596677529625476, 'safety': 0.31946966236717056, 'stress': 2848.4707851668413}, {'at': [141.356, 100.778, -0.0], 'id': '2', 'label': 'Out', 'movement': 0.3405759286473429, 'safety': 0.4716298348101393, 'stress': 1929.4792925183206}, {'at': [26.8905, 79.6879, 0.0], 'id': '3', 'label': 'Slanted', 'movement': 0.23382258150668425, 'safety': 0.5387455242068122, 'stress': 1689.1091602844974}, {'at': [74.64, 8.7734, 57.7233], 'id': '4', 'label': 'Twist', 'movement': 0.1007383882536965, 'safety': 0.852492
bracket BAD Outcome 2: 1223 g, 40 % less than the original, safety factor 0.32 against yield
bracket done 3510 s
wrapper done 3512 s
[Fission 180] simulation Study 1 - Static Stress solved: 27297 nodes, max von Mises 2848 MPa, max displacement 0.426 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27297 nodes, max von Mises 1929 MPa, max displacement 0.3406 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27297 nodes, max von Mises 1689 MPa, max displacement 0.2338 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27297 nodes, max von Mises 1067 MPa, max displacement 0.1007 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 2, body 2 of shape 2: safety factor 0.319 (estimate 2.81), movement 0.426 mm (estimate 0.1276), 1223 g
[Fission 180] Generative Study 1: outcome 2, its search: efficiency 1.79, too thin 0.0249, met True
[Fission 180] Generative Study 1: outcome 2, its highest stress, 2848 MPa, is at 167, 4.75, 9.13 (0.18 mm from the surface of Bolt 2)
[Fission 180] Generative Study 1: outcome 2, next: 899.9 g, the same shape
[Fission 180] simulation Study 1 - Static Stress solved: 21503 nodes, max von Mises 3470 MPa, max displacement 0.5919 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21503 nodes, max von Mises 2563 MPa, max displacement 0.3958 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21503 nodes, max von Mises 1759 MPa, max displacement 0.3321 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21503 nodes, max von Mises 1165 MPa, max displacement 0.1286 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 2, body 3 of shape 1: safety factor 0.262 (estimate 1.49), movement 0.5919 mm (estimate 0.2605), 902.4 g
[Fission 180] Generative Study 1: outcome 2, its search: efficiency 1.54, too thin 0.0445, met True: The ribs are only about two cubes (5.4 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.8 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 2, its highest stress, 3470 MPa, is at 15.3, 3.48, 0 (0.54 mm from the surface of Bolt 1)
[Fission 180] Generative Study 1: outcome 2, next: 1534 g, another shape
[Fission 180] Generative Study 1: outcome 2, a search for 1534 g
[Fission 180] shape check failed: Force 1: the face it was on is not in the new part, so it cannot be checked there.
[Fission 180] Generative Study 1: outcome 2, out of reach or hanging: mesh 3.31 %, solid 3.76 %, the kept bodies' own 0.707 %
[Fission 180] Generative Study 1: done, done in 3509 s
```

## Kept files of runs with a BAD line

- cut, the mesher's inputs of every body made (`make-N`: in.npz, in.json, shape.brep, keep*.brep, rule.pkl, and make.log, out.json or failed.txt where there was one): `generative-3-cut-inputs.tar.xz` (0.01 MB)
- cut: `generative-3-cut.FCStd` (0.08 MB)
- bracket, the mesher's inputs of every body made (`make-N`: in.npz, in.json, shape.brep, keep*.brep, rule.pkl, and make.log, out.json or failed.txt where there was one): `generative-3-bracket-inputs.tar.xz` (0.12 MB)
- bracket: `generative-3-bracket.FCStd` (2.46 MB)
