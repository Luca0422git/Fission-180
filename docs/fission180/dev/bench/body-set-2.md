# The body step judged again: fecd69efe48

Body step: `next/gen-b` at `fecd69efe48`; set and judge: `next/gen-b-set` at `1dc635caa99` (38 bodies: the 24 and round 3's 14), four at a time on 4 cores. The columns "before" are f00f7fbc836 with the older judge (`body-set.md`), which meshed at 6 and 3 mm without the Netgen pass and did not look for skins, so its verdict is not made by the same measure; volume and thickness are.

`SET ok 32 of 38`

| Body | Result | Before | Seconds | Tries/mended | Quality at 9, 6, 3 mm | Volume off (%) | Before | Thinnest under two cubes (mm) | Before | Most lost (mm) | Places under half a cube |
|---|---|---|---|---|---|---|---|---|---|---|---|
| again | ok | ok | 38.5 | 1/0 | 0.0447 0.0447 0.0529 | 0.46 | 0.48 | 3.09 (density 2.17) | 3.40 (density 2.13) | 0.59 | thin wedges on 3.2 mm2, at most 0.28 mm deep, at (20.0, 19.5, 26.2) |
| free2 | FAIL gmsh quality | ok | 39.2 | 1/0 | 0.0044 -1.0000 0.0021 again at 6 | 0.13 | 0.18 | 2.92 (density 3.71) | 2.93 (density 3.54) | 0.87 | thin wedges on 128.1 mm2, at most 1.21 mm deep, at (5.2, 14.0, 14.0) |
| free3 | ok | ok | 40.0 | 1/0 | 0.0092 0.0072 0.0167 | 0.23 | 0.1 | 3.40 (density 3.86) | 3.33 (density 3.77) | 0.70 | thin wedges on 147.6 mm2, at most 1.27 mm deep, at (11.9, 14.0, -4.0) |
| head | ok | ok | 144.8 | 1/0 | 0.0229 0.0283 0.0410 | 0.12 | 0.12 | 3.50 (density 4.10) | 3.50 (density 4.10) | 0.96 | thin wedges on 1.1 mm2, at most 0.25 mm deep, at (26.9, 14.5, 73.4) |
| mill_free | ok | ok | 54.7 | 2/0 | 0.0156 0.0189 0.0405 | 0.01 | -0.12 | 1.00 (density 0.00) | 0.70 (density 0.00) | 0.00 | thin wedges on 21.9 mm2, at most 1.29 mm deep, at (-4.0, -0.1, 11.5) |
| mill_rule | ok | ok | 24.4 | 1/0 | 0.0170 0.0176 0.0248 | 0.46 | 0.58 | 1.10 (density 0.00) | 1.10 (density 0.00) | 0.00 | thin wedges on 23.5 mm2, at most 1.09 mm deep, at (-4.0, -0.2, -1.3) |
| r3_cut_1 | ok | ok | 22.9 | 1/0 | 0.0106 0.0187 0.0268 | -0.28 | -0.1 | over two cubes | over two cubes | - | no place under half a cube |
| r3_cut_2 | ok | FAIL volume | 21.3 | 1/0 | 0.0109 0.0265 0.0355 | -0.27 | -6.57 | over two cubes | over two cubes | - | no place under half a cube |
| r3_cut_3 | FAIL volume | FAIL volume | 22.1 | 1/0 | 0.0106 0.0254 0.0290 | -1.35 | -15.96 | over two cubes | over two cubes | - | no place under half a cube |
| r3_cut_4 | ok | FAIL volume | 18.0 | 1/0 | 0.0123 0.0199 0.0356 | -0.4 | -4.51 | over two cubes | over two cubes | - | no place under half a cube |
| r3_cut_5 | FAIL volume | FAIL volume | 18.4 | 1/0 | 0.0104 0.0147 0.0265 | -3.38 | -10.79 | over two cubes | over two cubes | - | no place under half a cube |
| r3_cut_6 | ok | FAIL volume | 18.0 | 1/0 | 0.0132 0.0266 0.0440 | 0.3 | -18.1 | over two cubes | over two cubes | - | no place under half a cube |
| r3_mill_1 | FAIL volume | FAIL quality volume | 72.8 | 1/0 | 0.0031 0.0044 0.0077 | -1.08 | -3.01 | 3.71 (density 0.00) | over two cubes | 0.00 | no place under half a cube |
| r3_mill_2 | ok | FAIL clean quality | 95.1 | 1/0 | 0.0037 0.0031 0.0075 | 0.03 | -0.04 | over two cubes | over two cubes | - | no place under half a cube |
| r3_mill_3 | ok | FAIL quality | 93.3 | 1/0 | 0.0030 0.0028 0.0068 | 0.08 | -0.04 | 4.61 (density 0.00) | 4.57 (density 0.00) | 0.00 | no place under half a cube |
| r3_print_1 | ok | FAIL quality | 29.6 | 1/0 | 0.0021 0.0117 0.0198 | -0.34 | -0.23 | over two cubes | over two cubes | - | thin wedges on 126.8 mm2, at most 1.25 mm deep, at (12.1, 14.0, -4.0) |
| r3_print_2 | ok | REFUSED | 127.0 | 1/2 | 0.0037 0.0068 0.0156 | 0.07 | - | 0.02 (density 0.00) | - | 0.00 | thin wedges on 348.5 mm2, at most 1.76 mm deep, at (47.6, 0.1, 11.8) |
| r3_print_3 | ok | FAIL quality | 39.4 | 1/0 | 0.0060 0.0064 0.0199 | -0.09 | 0.16 | over two cubes | 0.38 (density 0.00) | - | thin wedges on 166.4 mm2, at most 1.29 mm deep, at (11.3, -14.0, -4.0) |
| r3_print_4 | ok | FAIL quality | 49.2 | 1/0 | 0.0012 0.0096 0.0173 | 0.13 | 0.13 | 2.30 (density 0.00) | 2.19 (density 0.00) | 0.78 | thin wedges on 126.4 mm2, at most 1.25 mm deep, at (0.7, 14.0, -4.0) |
| r3_print_5 | FAIL quality | ok | 44.9 | 1/1 | 0.0007 0.0042 0.0102 again at 9 | -0.2 | -0.37 | 3.42 (density 0.00) | 0.27 (density 0.00) | 0.00 | thin wedges on 84.3 mm2, at most 1.24 mm deep, at (11.6, -14.0, -4.0) |
| rib | ok | ok | 25.7 | 1/0 | 0.0238 0.0434 0.0482 | 0.02 | 0.02 | 2.59 (density 2.50) | 2.59 (density 2.50) | 0.98 | no place under half a cube |
| self | ok | ok | 75.6 | 1/0 | 0.0150 0.0129 0.0175 | -0.02 | -0.02 | 0.29 (density 0.00) | 0.02 (density 0.00) | 0.00 | thin wedges on 86.6 mm2, at most 1.52 mm deep, at (60.9, 8.1, -1.5) |
| self2 | ok | ok | 55.3 | 1/0 | 0.0084 0.0094 0.0158 | -0.4 | -0.37 | 3.15 (density 0.00) | 2.78 (density 0.00) | 0.00 | thin wedges on 29.7 mm2, at most 0.86 mm deep, at (25.0, -4.1, 8.7) |
| shapebracket | ok | ok | 35.6 | 1/0 | 0.0347 0.0509 0.0559 | 0.46 | 0.48 | 3.02 (density 2.28) | 3.03 (density 2.06) | 0.62 | thin wedges on 1.8 mm2, at most 0.24 mm deep, at (20.0, 19.9, 25.3) |
| shapelimit | ok | ok | 35.2 | 1/0 | 0.0215 0.0347 0.0654 | 0.37 | 0.39 | 0.89 (density 0.00) | 1.18 (density 0.00) | 0.72 | thin wedges on 17.9 mm2, at most 0.91 mm deep, at (50.6, 20.8, 0.0) |
| slow | FAIL clean | ok | 66.8 | 3/0 | 0.0126 0.0159 0.0160 | -0.05 | -0.27 | over two cubes | over two cubes | - | thin wedges on 2.9 mm2, at most 0.45 mm deep, at (58.0, 7.7, -1.1) |
| way00 | ok | ok | 31.7 | 1/0 | 0.0493 0.0527 0.0536 | 0.39 | 0.33 | 3.02 (density 2.70) | 1.81 (density 0.00) | 0.70 | thin wedges on 8.3 mm2, at most 1.29 mm deep, at (20.0, 19.3, 23.5) |
| way01 | ok | ok | 30.4 | 1/0 | 0.0528 0.0548 0.0595 | 0.55 | 0.49 | 3.17 (density 0.00) | 3.15 (density 0.00) | 0.71 | no place under half a cube |
| way02 | ok | ok | 32.2 | 1/0 | 0.0448 0.0447 0.0651 | 0.32 | 0.48 | 2.95 (density 0.00) | 2.99 (density 0.00) | 0.70 | no place under half a cube |
| way03 | ok | ok | 30.9 | 1/0 | 0.0579 0.0524 0.0475 | 0.07 | 0.08 | 3.02 (density 0.00) | 3.02 (density 0.00) | 0.86 | no place under half a cube |
| way04 | ok | ok | 32.5 | 1/0 | 0.0362 0.0663 0.0524 | 0.12 | 0.17 | 3.02 (density 0.00) | 3.04 (density 0.00) | 0.87 | no place under half a cube |
| way05 | ok | ok | 40.4 | 1/0 | 0.0192 0.0152 0.0194 | 0.37 | 0.33 | 2.96 (density 2.70) | 2.93 (density 2.69) | 0.67 | no place under half a cube |
| way06 | ok | ok | 39.8 | 1/0 | 0.0511 0.0475 0.0421 | 0.19 | 0.19 | 2.30 (density 0.00) | 2.30 (density 0.00) | 0.45 | no place under half a cube |
| way07 | ok | ok | 42.1 | 1/0 | 0.0439 0.0521 0.0444 | -0.03 | -0.02 | 2.37 (density 0.00) | 2.31 (density 0.00) | 0.51 | no place under half a cube |
| way08 | ok | ok | 21.8 | 1/0 | 0.0537 0.0683 0.0563 | 0.61 | 0.61 | 3.60 (density 3.25) | 3.60 (density 3.25) | 0.57 | no place under half a cube |
| way09 | ok | ok | 21.1 | 1/0 | 0.0309 0.0552 0.0621 | 0.47 | 0.47 | 3.60 (density 3.00) | 3.60 (density 3.00) | 0.58 | no place under half a cube |
| way10 | ok | ok | 28.9 | 1/0 | 0.0215 0.0309 0.0568 | 0.04 | 0.04 | 2.96 (density 0.00) | 2.93 (density 0.00) | 0.69 | no place under half a cube |
| way11 | ok | ok | 47.0 | 1/1 | 0.0554 0.0623 0.0471 | 0.28 | 0.27 | 2.64 (density 2.70) | 2.66 (density 2.70) | 0.63 | no place under half a cube |

## Not ok, in the judge's words

- **free2**: FAIL gmsh quality. quality 0.0044 -1.0000 0.0021 again at 6, volume +0.13 % (1.06 of the density's), thinnest 2.92 mm at (6.5, -10.5, 2.9), density there 3.71; most lost 0.87 mm at (5.2, -10.5, 7.1), limit 1.17, on 0.00 mm2; thin wedges on 128.1 mm2, at most 1.21 mm deep, at (5.2, 14.0, 14.0); ribs lost 0, webs 0 
- **r3_cut_3**: FAIL volume. quality 0.0106 0.0254 0.0290, volume -1.35 % (1.50 of the density's), nothing under two cubes; no place under half a cube; ribs lost 0, webs 0 
- **r3_cut_5**: FAIL volume. quality 0.0104 0.0147 0.0265, volume -3.38 % (1.26 of the density's), nothing under two cubes; no place under half a cube; ribs lost 0, webs 2 
- **r3_mill_1**: FAIL volume. quality 0.0031 0.0044 0.0077, volume -1.08 % (1.11 of the density's), thinnest 3.71 mm at (24.0, 1.7, -3.6), density there 0.00; most lost 0.00 mm at (35.3, -4.4, -3.8), limit 1.17, on 0.00 mm2; no place under half a cube; ribs lost 0, webs 0 
- **r3_print_5**: FAIL quality. quality 0.0007 0.0042 0.0102 again at 9, volume -0.20 % (1.04 of the density's), thinnest 3.42 mm at (19.9, 14.0, -0.8), density there 0.00; most lost 0.00 mm at (1.1, -13.5, -3.0), limit 1.17, on 0.00 mm2; thin wedges on 84.3 mm2, at most 1.24 mm deep, at (11.6, -14.0, -4.0); ribs lost 0, webs 0 
- **slow**: FAIL clean. quality 0.0126 0.0159 0.0160, volume -0.05 % (1.10 of the density's), nothing under two cubes; thin wedges on 2.9 mm2, at most 0.45 mm deep, at (58.0, 7.7, -1.1); ribs lost 0, webs 0 a strip of a face

## Three of the six are real steps back

free2, slow and r3_print_5 were ok before. Their solids from f00f7fbc836 measured with the NEW judge's own functions:

| Body | Measure | Solid of f00f7fbc836 | Solid of fecd69efe48 |
|---|---|---|---|
| free2 | mesh at 9, 6, 3 mm, worst quality | 0.0058, 0.0097, 0.0230 | 0.0044, no mesh (nor at 5.1 mm), 0.0021 |
| r3_print_5 | the same | 0.0085, 0.0078, 0.0144 | 0.0007 (after trying 7.65 mm too), 0.0042, 0.0102 |
| slow | voxel_solid.flaw of fecd69efe48 | nothing | "a strip of a face", after 3 tries |

At 6 and 5.1 mm Gmsh ends without a mesh for free2 while its Netgen pass runs ("Total badness = 2e+12").
