# The body step: 2aa8652dc39 on 39 bodies

Body step `next/gen-b` at `2aa8652dc39`, set and judge `next/gen-b-set` at `7f5d8a7099d`, number 39 (`r4_print_3`) from `cfb22db06db`. Three at a time on 4 cores; `cut` of Generative Design ran beside the first few. fecd69efe48 ran four at a time with an earlier judge (`body-set-2.md`: volume within 1 % always, no "plain" mesh); where it failed, f00f7fbc836 stands behind the slash. Seconds: the making of the body alone.

`SET ok 39 of 39`

Seconds over the 38 shared bodies: 1998, before 1707 (+17 %).

| Body | Result | fecd69efe48 (/ f00f7fbc836) | Seconds | Before | Tries/mended | Quality at 9, 6, 3 mm | Before | Volume off % (asked: share of the density's) | Before | Thinnest under two cubes (mm) | Before | Most lost (mm) | Under half a cube; ribs | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| again | ok | ok | 45.7 | 38.5 | 1/0 | 0.0447 0.0447 0.0529 | 0.0447 0.0447 0.0529 | +0.46 (1.00) | +0.46 | 3.09 | 3.09 | 0.59 | thin wedges on 3.2 mm2, at most 0.28 mm deep, at (20.0, 19.5, 26.2); ribs lost 0, webs 0 |  |
| free2 | ok | FAIL gmsh quality / ok | 68.4 | 39.2 | 2/0 | 0.0049 0.0033 0.0223 | 0.0044 -1.0000 0.0021 again at 6 | +0.21 (1.06) | +0.13 / +0.18 | 2.77 | 2.92 / 2.93 | 1.11 | thin wedges on 130.7 mm2, at most 1.21 mm deep, at (11.4, 14.0, -4.0); ribs lost 0, webs 0 |  |
| free3 | ok | ok | 47.8 | 40.0 | 1/0 | 0.0092 0.0072 0.0167 | 0.0092 0.0072 0.0167 | +0.23 (1.14) | +0.23 | 3.40 | 3.40 | 0.70 | thin wedges on 147.6 mm2, at most 1.27 mm deep, at (11.9, 14.0, -4.0); ribs lost 0, webs 0 |  |
| head | ok | ok | 149.1 | 144.8 | 1/0 | 0.0229 0.0283 0.0410 | 0.0229 0.0283 0.0410 | +0.12 (0.98) | +0.12 | 3.50 | 3.50 | 0.96 | thin wedges on 1.1 mm2, at most 0.25 mm deep, at (26.9, 14.5, 73.4); ribs lost 0, webs 0 |  |
| mill_free | ok | ok | 59.2 | 54.7 | 2/0 | 0.0156 0.0189 0.0405 | 0.0156 0.0189 0.0405 | +0.01 (1.01) | +0.01 | 1.00 | 1.00 | 0.00 | thin wedges on 21.9 mm2, at most 1.29 mm deep, at (-4.0, -0.1, 11.5); ribs lost 0, webs 0 |  |
| mill_rule | ok | ok | 26.9 | 24.4 | 1/0 | 0.0170 0.0176 0.0248 | 0.0170 0.0176 0.0248 | +0.46 (1.01) | +0.46 | 1.10 | 1.10 | 0.00 | thin wedges on 23.5 mm2, at most 1.09 mm deep, at (-4.0, -0.2, -1.3); ribs lost 0, webs 0 |  |
| r3_cut_1 | ok | ok | 24.1 | 22.9 | 1/0 | 0.0106 0.0187 0.0268 | 0.0106 0.0187 0.0268 | -0.28 (1.16) | -0.28 | over 2 cubes | over 2 cubes | - | no place under half a cube; ribs lost 0, webs 0 |  |
| r3_cut_2 | ok | ok | 23.3 | 21.3 | 1/0 | 0.0109 0.0265 0.0355 | 0.0109 0.0265 0.0355 | -0.27 (1.35) | -0.27 | over 2 cubes | over 2 cubes | - | no place under half a cube; ribs lost 0, webs 0 |  |
| r3_cut_3 | ok | FAIL volume / FAIL volume | 24.1 | 22.1 | 1/0 | 0.0106 0.0254 0.0290 | 0.0106 0.0254 0.0290 | -1.35 (1.50) | -1.35 / -15.96 | over 2 cubes | over 2 cubes / over 2 cubes | - | no place under half a cube; ribs lost 0, webs 0 | The volume asked for could not be met: 1.886e+04 mm3 of 1.914e+04 mm3. |
| r3_cut_4 | ok | ok | 18.2 | 18.0 | 1/0 | 0.0123 0.0199 0.0356 | 0.0123 0.0199 0.0356 | -0.40 (1.18) | -0.40 | over 2 cubes | over 2 cubes | - | no place under half a cube; ribs lost 0, webs 0 |  |
| r3_cut_5 | ok | FAIL volume / FAIL volume | 17.9 | 18.4 | 1/0 | 0.0104 0.0147 0.0265 | 0.0104 0.0147 0.0265 | -3.38 (1.26) | -3.38 / -10.79 | over 2 cubes | over 2 cubes / over 2 cubes | - | no place under half a cube; ribs lost 0, webs 2 | The volume asked for could not be met: 2.131e+04 mm3 of 2.206e+04 mm3. An opening of the shape grew shut, because of the material asked for. |
| r3_cut_6 | ok | ok | 20.3 | 18.0 | 1/0 | 0.0132 0.0266 0.0440 | 0.0132 0.0266 0.0440 | +0.30 (1.54) | +0.30 | over 2 cubes | over 2 cubes | - | no place under half a cube; ribs lost 0, webs 0 |  |
| r3_mill_1 | ok | FAIL volume / FAIL quality volume | 77.0 | 72.8 | 1/0 | 0.0031 0.0044 0.0077 | 0.0031 0.0044 0.0077 | -1.08 (1.11) | -1.08 / -3.01 | 3.71 | 3.71 / over 2 cubes | 0.00 | no place under half a cube; ribs lost 0, webs 0 | The volume asked for could not be met: 2.523e+04 mm3 of 2.555e+04 mm3. |
| r3_mill_2 | ok | ok | 99.8 | 95.1 | 1/0 | 0.0037 0.0031 0.0075 | 0.0037 0.0031 0.0075 | +0.03 (1.10) | +0.03 | over 2 cubes | over 2 cubes | - | no place under half a cube; ribs lost 0, webs 0 |  |
| r3_mill_3 | ok | ok | 97.4 | 93.3 | 1/0 | 0.0030 0.0028 0.0068 | 0.0030 0.0028 0.0068 | +0.08 (1.11) | +0.08 | 4.61 | 4.61 | 0.00 | no place under half a cube; ribs lost 0, webs 0 |  |
| r3_print_1 | ok | ok | 34.1 | 29.6 | 1/0 | 0.0021 0.0117 0.0198 | 0.0021 0.0117 0.0198 | -0.34 (1.07) | -0.34 | over 2 cubes | over 2 cubes | - | thin wedges on 126.8 mm2, at most 1.25 mm deep, at (12.1, 14.0, -4.0); ribs lost 0, webs 0 |  |
| r3_print_2 | ok | ok | 123.9 | 127.0 | 1/2 | 0.0037 0.0068 0.0156 | 0.0037 0.0068 0.0156 | +0.07 (1.21) | +0.07 | 0.02 | 0.02 | 0.00 | thin wedges on 348.5 mm2, at most 1.76 mm deep, at (47.6, 0.1, 11.8); ribs lost 0, webs 2 | An opening of the shape grew shut, because of the material asked for. A thin place was held to its cubes, so that it stays as the study found it. |
| r3_print_3 | ok | ok | 43.7 | 39.4 | 1/0 | 0.0060 0.0064 0.0199 | 0.0060 0.0064 0.0199 | -0.09 (1.18) | -0.09 | over 2 cubes | over 2 cubes | - | thin wedges on 166.4 mm2, at most 1.29 mm deep, at (11.3, -14.0, -4.0); ribs lost 0, webs 0 |  |
| r3_print_4 | ok | ok | 52.4 | 49.2 | 1/0 | 0.0012 0.0096 0.0173 | 0.0012 0.0096 0.0173 | +0.13 (1.06) | +0.13 | 2.30 | 2.30 | 0.78 | thin wedges on 126.4 mm2, at most 1.25 mm deep, at (0.7, 14.0, -4.0); ribs lost 0, webs 0 |  |
| r3_print_5 | ok | FAIL quality / ok | 107.1 | 44.9 | 2/1 | 0.0076 0.0093 0.0017 | 0.0007 0.0042 0.0102 again at 9 | -0.22 (1.04) | -0.20 / -0.37 | 3.43 | 3.42 / 0.27 | 0.00 | thin wedges on 81.8 mm2, at most 1.25 mm deep, at (5.7, -14.0, -4.0); ribs lost 0, webs 0 | A thin place was held to its cubes, so that it stays as the study found it. |
| r4_print_3 | ok | - / - | 107.2 | - | 1/0 | 0.0086 0.0042 0.0059 | - | +0.09 (1.02) | - / - | over 2 cubes | - / - | - | thin wedges on 113.4 mm2, at most 1.30 mm deep, at (11.4, -14.0, -4.0); ribs lost 0, webs 0 |  |
| rib | ok | ok | 27.6 | 25.7 | 1/0 | 0.0238 0.0434 0.0482 | 0.0238 0.0434 0.0482 | +0.02 (1.00) | +0.02 | 2.59 | 2.59 | 0.98 | no place under half a cube; ribs lost 0, webs 0 |  |
| self | ok | ok | 80.6 | 75.6 | 1/0 | 0.0150 0.0129 0.0175 | 0.0150 0.0129 0.0175 | -0.02 (1.09) | -0.02 | 0.29 | 0.29 | 0.00 | thin wedges on 86.6 mm2, at most 1.52 mm deep, at (60.9, 8.1, -1.5); ribs lost 0, webs 0 |  |
| self2 | ok | ok | 58.5 | 55.3 | 1/0 | 0.0084 0.0094 0.0158 | 0.0084 0.0094 0.0158 | -0.40 (1.07) | -0.40 | 3.15 | 3.15 | 0.00 | thin wedges on 29.7 mm2, at most 0.86 mm deep, at (25.0, -4.1, 8.7); ribs lost 0, webs 0 |  |
| shapebracket | ok | ok | 38.5 | 35.6 | 1/0 | 0.0347 0.0509 0.0559 | 0.0347 0.0509 0.0559 | +0.46 (1.00) | +0.46 | 3.02 | 3.02 | 0.62 | thin wedges on 1.8 mm2, at most 0.24 mm deep, at (20.0, 19.9, 25.3); ribs lost 0, webs 0 |  |
| shapelimit | ok | ok | 39.7 | 35.2 | 1/0 | 0.0215 0.0347 0.0654 | 0.0215 0.0347 0.0654 | +0.37 (1.00) | +0.37 | 0.89 | 0.89 | 0.72 | thin wedges on 17.9 mm2, at most 0.91 mm deep, at (50.6, 20.8, 0.0); ribs lost 0, webs 0 |  |
| slow | ok | FAIL clean / ok | 116.8 | 66.8 | 4/0 | 0.0127 0.0113 0.0322 | 0.0126 0.0159 0.0160 | -0.36 (1.10) | -0.05 / -0.27 | over 2 cubes | over 2 cubes / over 2 cubes | - | thin wedges on 2.6 mm2, at most 0.29 mm deep, at (57.8, 7.7, -0.3); ribs lost 0, webs 0 |  |
| way00 | ok | ok | 37.5 | 31.7 | 1/0 | 0.0493 0.0527 0.0536 | 0.0493 0.0527 0.0536 | +0.39 (1.00) | +0.39 | 3.02 | 3.02 | 0.70 | thin wedges on 8.3 mm2, at most 1.29 mm deep, at (20.0, 19.3, 23.5); ribs lost 0, webs 0 |  |
| way01 | ok | ok | 36.2 | 30.4 | 1/0 | 0.0528 0.0548 0.0595 | 0.0528 0.0548 0.0595 | +0.55 (1.00) | +0.55 | 3.17 | 3.17 | 0.71 | no place under half a cube; ribs lost 0, webs 0 |  |
| way02 | ok | ok | 38.0 | 32.2 | 1/0 | 0.0448 0.0447 0.0651 | 0.0448 0.0447 0.0651 | +0.32 (1.00) | +0.32 | 2.95 | 2.95 | 0.70 | no place under half a cube; ribs lost 0, webs 0 |  |
| way03 | ok | ok | 37.2 | 30.9 | 1/0 | 0.0579 0.0524 0.0475 | 0.0579 0.0524 0.0475 | +0.07 (1.00) | +0.07 | 3.02 | 3.02 | 0.86 | no place under half a cube; ribs lost 0, webs 0 |  |
| way04 | ok | ok | 39.7 | 32.5 | 1/0 | 0.0362 0.0663 0.0524 | 0.0362 0.0663 0.0524 | +0.12 (1.00) | +0.12 | 3.02 | 3.02 | 0.87 | no place under half a cube; ribs lost 0, webs 0 |  |
| way05 | ok | ok | 45.8 | 40.4 | 1/0 | 0.0192 0.0152 0.0194 | 0.0192 0.0152 0.0194 | +0.37 (1.00) | +0.37 | 2.96 | 2.96 | 0.67 | no place under half a cube; ribs lost 0, webs 0 |  |
| way06 | ok | ok | 48.3 | 39.8 | 1/0 | 0.0511 0.0475 0.0421 | 0.0511 0.0475 0.0421 | +0.19 (1.00) | +0.19 | 2.30 | 2.30 | 0.45 | no place under half a cube; ribs lost 0, webs 0 |  |
| way07 | ok | ok | 50.3 | 42.1 | 1/0 | 0.0439 0.0521 0.0444 | 0.0439 0.0521 0.0444 | -0.03 (1.00) | -0.03 | 2.37 | 2.37 | 0.51 | no place under half a cube; ribs lost 0, webs 0 |  |
| way08 | ok | ok | 27.1 | 21.8 | 1/0 | 0.0537 0.0683 0.0563 | 0.0537 0.0683 0.0563 | +0.61 (1.00) | +0.61 | 3.60 | 3.60 | 0.57 | no place under half a cube; ribs lost 0, webs 0 |  |
| way09 | ok | ok | 28.1 | 21.1 | 1/0 | 0.0309 0.0552 0.0621 | 0.0309 0.0552 0.0621 | +0.47 (1.00) | +0.47 | 3.60 | 3.60 | 0.58 | no place under half a cube; ribs lost 0, webs 0 |  |
| way10 | ok | ok | 33.7 | 28.9 | 1/0 | 0.0215 0.0309 0.0568 | 0.0215 0.0309 0.0568 | +0.04 (1.00) | +0.04 | 2.96 | 2.96 | 0.69 | no place under half a cube; ribs lost 0, webs 0 |  |
| way11 | ok | ok | 53.6 | 47.0 | 1/1 | 0.0554 0.0623 0.0471 | 0.0554 0.0623 0.0471 | +0.28 (1.00) | +0.28 | 2.64 | 2.64 | 0.63 | no place under half a cube; ribs lost 0, webs 0 | A thin place was held to its cubes, so that it stays as the study found it. |

## Read with it

- free2, slow and r3_print_5, which had stepped back, are sound again by a second try (tries 2, 4 and 2). They pay for it in time: 39 to 68 s, 67 to 117 s, 45 to 107 s.
- r3_cut_3, r3_cut_5 and r3_mill_1 give the same volumes as before (-1.35, -3.38, -1.08 %). They pass because the judge now allows 4 % where more than 1.10 of the density's volume was asked for.
- The other bodies have the same quality, volume and thickness as on fecd69efe48.
- No body needed a second mesh size or the mesh without the Netgen pass.
