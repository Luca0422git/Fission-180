# Node stresses at held rims

`held-rim-nodes.npz` (NumPy, float32), made on 68f058c8e44's Static Stress study. For each mesh three arrays: `<mesh>/xyz` (nodes, mm), `<mesh>/d` (distance to the held face, mm; for a hole to the cylinder with its rims), `<mesh>/vm` (cases x nodes, von Mises, MPa). Only nodes within 1.5 r of a held hole or 10 mm (1 t) of a held flat face. All nodes of the second-order elements, corners and middles alike; which is which was not kept, nor the elements.

- Plates `own-ang<r>-<size at the rims>` and `own-hole<r>-...`: 120 x 60 x 10 mm, hole at the origin, axis Z, Z 0 to 10; `ang`: 500 N, 0 degrees = in the plate's plane (+Y), 90 = down (-Z), pull/push along +X/-X; `hole`: Down 200 N, Aside 500 N.
- Cantilevers `own-sec<width>-<size>` (100 N; pull 1000 N) and `own-beam-...` (20 x 10; Down 100 N, Aside 200 N): held at X = 0, 100 long, 10 high (Z).
- `mill-...`, `pair-...`: round 3's chosen bodies, hole of Left (r 4, at the origin, Z 0 to 10). `z0`: control on the lower rim only, `both`: on both; `usual`, `1of2` ... `1of16`: 3.14 mm and its parts. `fixed`; `pinT`: Pin with Tangential on; `pinY`: Pin and Right's hole held along Y.

| Mesh | Hole radius | Nodes kept | Nodes in all | Cases (row order of vm) | Highest von Mises of the whole body, per case |
|---|---|---|---|---|---|
| mill-both-fixed-1of16 | 4.0 | 44327 | 58439 | Load Case 1, Aside | 268.8, 37.2 |
| mill-both-fixed-1of2 | 4.0 | 2844 | 16657 | Load Case 1, Aside | 173.2, 35.5 |
| mill-both-fixed-1of4 | 4.0 | 7364 | 21438 | Load Case 1, Aside | 192.5, 36.3 |
| mill-both-fixed-1of8 | 4.0 | 18493 | 32559 | Load Case 1, Aside | 235.1, 36.6 |
| mill-both-fixed-usual | 4.0 | 1117 | 14641 | Load Case 1, Aside | 129.5, 34.4 |
| mill-both-pinT-1of16 | 4.0 | 44327 | 58439 | Load Case 1, Aside | 268.8, 37.2 |
| mill-both-pinT-1of8 | 4.0 | 18493 | 32559 | Load Case 1, Aside | 235.1, 36.6 |
| mill-both-pinT-usual | 4.0 | 1117 | 14641 | Load Case 1, Aside | 129.5, 34.4 |
| mill-both-pinY-1of16 | 4.0 | 44327 | 58439 | Load Case 1, Aside | 338.8, 0.0 |
| mill-both-pinY-1of2 | 4.0 | 2844 | 16657 | Load Case 1, Aside | 228.3, 0.0 |
| mill-both-pinY-1of4 | 4.0 | 7364 | 21438 | Load Case 1, Aside | 261.6, 0.0 |
| mill-both-pinY-1of8 | 4.0 | 18493 | 32559 | Load Case 1, Aside | 303.3, 0.0 |
| mill-both-pinY-usual | 4.0 | 1117 | 14641 | Load Case 1, Aside | 194.9, 0.0 |
| mill-z0-fixed-1of16 | 4.0 | 8486 | 22415 | Load Case 1, Aside | 281.7, 36.9 |
| mill-z0-fixed-1of2 | 4.0 | 1811 | 15577 | Load Case 1, Aside | 172.6, 35.2 |
| mill-z0-fixed-1of4 | 4.0 | 2940 | 16716 | Load Case 1, Aside | 183.3, 35.8 |
| mill-z0-fixed-1of8 | 4.0 | 5088 | 18934 | Load Case 1, Aside | 238.1, 36.3 |
| mill-z0-fixed-usual | 4.0 | 1117 | 14641 | Load Case 1, Aside | 129.5, 34.4 |
| own-ang10-0.05r | 10.0 | 18373 | 19458 | 0 deg, 2 deg, 5 deg, 10 deg, 15 deg, 20 deg, 30 deg, 45 deg, 90 deg, pull, push | 15.0, 16.6, 19.9, 27.4, 36.0, 45.6, 64.1, 88.8, 122.9, 2.4, 2.4 |
| own-ang10-0.1r | 10.0 | 6955 | 8022 | 0 deg, 2 deg, 5 deg, 10 deg, 15 deg, 20 deg, 30 deg, 45 deg, 90 deg, pull, push | 14.9, 16.3, 19.0, 25.1, 32.6, 40.3, 55.4, 75.2, 103.5, 2.2, 2.2 |
| own-ang10-0.2r | 10.0 | 2629 | 3637 | 0 deg, 2 deg, 5 deg, 10 deg, 15 deg, 20 deg, 30 deg, 45 deg, 90 deg, pull, push | 14.7, 16.1, 18.3, 22.8, 27.4, 33.5, 45.5, 61.5, 83.1, 1.9, 1.9 |
| own-ang2-0.05r | 2.0 | 26520 | 29414 | 0 deg, 2 deg, 5 deg, 10 deg, 15 deg, 20 deg, 30 deg, 45 deg, 90 deg, pull, push | 316.3, 323.6, 338.5, 362.4, 385.2, 408.6, 454.5, 524.0, 654.1, 11.1, 11.1 |
| own-ang2-0.1r | 2.0 | 11105 | 13794 | 0 deg, 2 deg, 5 deg, 10 deg, 15 deg, 20 deg, 30 deg, 45 deg, 90 deg, pull, push | 315.9, 322.7, 336.7, 359.7, 380.6, 399.3, 430.1, 490.9, 565.6, 9.7, 9.7 |
| own-ang2-0.2r | 2.0 | 4666 | 7077 | 0 deg, 2 deg, 5 deg, 10 deg, 15 deg, 20 deg, 30 deg, 45 deg, 90 deg, pull, push | 319.2, 319.6, 333.8, 355.7, 375.2, 392.1, 417.6, 436.4, 420.4, 8.0, 8.0 |
| own-ang4-0.05r | 4.0 | 29933 | 31871 | 0 deg, 2 deg, 5 deg, 10 deg, 15 deg, 20 deg, 30 deg, 45 deg, 90 deg, pull, push | 80.8, 84.8, 91.2, 103.9, 121.5, 140.5, 179.1, 231.8, 304.7, 5.8, 5.8 |
| own-ang4-0.1r | 4.0 | 12267 | 14078 | 0 deg, 2 deg, 5 deg, 10 deg, 15 deg, 20 deg, 30 deg, 45 deg, 90 deg, pull, push | 80.7, 84.4, 90.4, 100.4, 111.9, 124.5, 149.2, 185.1, 242.6, 4.7, 4.7 |
| own-ang4-0.2r | 4.0 | 4689 | 6388 | 0 deg, 2 deg, 5 deg, 10 deg, 15 deg, 20 deg, 30 deg, 45 deg, 90 deg, pull, push | 80.5, 84.2, 89.8, 98.8, 107.5, 116.4, 134.0, 157.2, 196.5, 4.2, 4.2 |
| own-beam-0.025t | flat face | 42611 | 43339 | Down, Aside | 60.8, 76.8 |
| own-beam-0.05t | flat face | 12300 | 12997 | Down, Aside | 50.4, 63.3 |
| own-beam-0.1t | flat face | 3835 | 4514 | Down, Aside | 39.6, 49.0 |
| own-beam-0.2t | flat face | 1125 | 1744 | Down, Aside | 30.2, 35.3 |
| own-beam-usual | flat face | 79 | 511 | Down, Aside | 28.3, 30.0 |
| own-hole10-0.05r | 10.0 | 18373 | 19458 | Down, Aside | 49.2, 15.0 |
| own-hole10-0.1r | 10.0 | 6955 | 8022 | Down, Aside | 41.4, 14.9 |
| own-hole10-0.2r | 10.0 | 2629 | 3637 | Down, Aside | 33.2, 14.7 |
| own-hole10-0.4r | 10.0 | 775 | 1662 | Down, Aside | 27.5, 14.5 |
| own-hole10-usual | 10.0 | 315 | 1158 | Down, Aside | 23.1, 13.1 |
| own-hole2-0.05r | 2.0 | 26520 | 29414 | Down, Aside | 261.7, 316.3 |
| own-hole2-0.1r | 2.0 | 11105 | 13794 | Down, Aside | 226.2, 315.9 |
| own-hole2-0.2r | 2.0 | 4666 | 7077 | Down, Aside | 168.1, 319.2 |
| own-hole2-0.4r | 2.0 | 1804 | 3705 | Down, Aside | 143.7, 305.4 |
| own-hole2-usual | 2.0 | 484 | 2202 | Down, Aside | 102.5, 287.5 |
| own-hole4-0.05r | 4.0 | 29933 | 31871 | Down, Aside | 121.9, 80.8 |
| own-hole4-0.1r | 4.0 | 12267 | 14078 | Down, Aside | 97.0, 80.7 |
| own-hole4-0.2r | 4.0 | 4689 | 6388 | Down, Aside | 78.6, 80.5 |
| own-hole4-0.4r | 4.0 | 1403 | 2888 | Down, Aside | 65.3, 78.8 |
| own-hole4-usual | 4.0 | 435 | 1714 | Down, Aside | 50.4, 73.8 |
| own-sec10-0.25mm | flat face | 22514 | 23088 | over 10 (down), over the width (aside), 45 deg, pull | 122.5, 122.5, 172.0, 28.6 |
| own-sec10-0.5mm | flat face | 7151 | 7690 | over 10 (down), over the width (aside), 45 deg, pull | 104.7, 104.7, 144.0, 24.4 |
| own-sec10-1mm | flat face | 1817 | 2307 | over 10 (down), over the width (aside), 45 deg, pull | 75.0, 74.8, 105.1, 17.3 |
| own-sec10-2mm | flat face | 644 | 1143 | over 10 (down), over the width (aside), 45 deg, pull | 59.6, 59.8, 82.4, 13.0 |
| own-sec10-usual | flat face | 58 | 459 | over 10 (down), over the width (aside), 45 deg, pull | 59.4, 58.4, 76.2, 10.7 |
| own-sec20-0.25mm | flat face | 42611 | 43339 | over 10 (down), over the width (aside), 45 deg, pull | 60.8, 38.4, 70.1, 16.6 |
| own-sec20-0.5mm | flat face | 12300 | 12997 | over 10 (down), over the width (aside), 45 deg, pull | 50.4, 31.7, 57.8, 13.7 |
| own-sec20-1mm | flat face | 3835 | 4514 | over 10 (down), over the width (aside), 45 deg, pull | 39.6, 24.5, 44.6, 10.6 |
| own-sec20-2mm | flat face | 1125 | 1744 | over 10 (down), over the width (aside), 45 deg, pull | 30.2, 17.6, 32.8, 7.6 |
| own-sec20-usual | flat face | 79 | 511 | over 10 (down), over the width (aside), 45 deg, pull | 28.3, 15.0, 28.2, 5.4 |
| own-sec40-0.25mm | flat face | 74684 | 76016 | over 10 (down), over the width (aside), 45 deg, pull | 30.5, 11.4, 26.0, 9.3 |
| own-sec40-0.5mm | flat face | 21577 | 22730 | over 10 (down), over the width (aside), 45 deg, pull | 24.0, 9.5, 21.4, 7.7 |
| own-sec40-1mm | flat face | 6673 | 7821 | over 10 (down), over the width (aside), 45 deg, pull | 18.7, 7.4, 16.8, 6.1 |
| own-sec40-2mm | flat face | 2054 | 3047 | over 10 (down), over the width (aside), 45 deg, pull | 16.0, 5.7, 13.0, 4.6 |
| own-sec40-usual | flat face | 138 | 901 | over 10 (down), over the width (aside), 45 deg, pull | 13.6, 4.0, 11.5, 2.8 |
| pair-both-fixed-1of16 | 4.0 | 54112 | 67989 | Load Case 1, Aside | 301.9, 38.8 |
| pair-both-fixed-1of2 | 4.0 | 3252 | 16663 | Load Case 1, Aside | 166.4, 37.0 |
| pair-both-fixed-1of4 | 4.0 | 7533 | 21072 | Load Case 1, Aside | 197.9, 37.1 |
| pair-both-fixed-1of8 | 4.0 | 19060 | 32811 | Load Case 1, Aside | 224.4, 37.9 |
| pair-both-fixed-usual | 4.0 | 1109 | 14016 | Load Case 1, Aside | 130.0, 37.0 |
| pair-both-pinT-1of16 | 4.0 | 54112 | 67989 | Load Case 1, Aside | 301.9, 38.8 |
| pair-both-pinT-1of8 | 4.0 | 19060 | 32811 | Load Case 1, Aside | 224.4, 37.9 |
| pair-both-pinT-usual | 4.0 | 1109 | 14016 | Load Case 1, Aside | 130.0, 37.0 |
| pair-both-pinY-1of16 | 4.0 | 54112 | 67989 | Load Case 1, Aside | 363.2, 0.0 |
| pair-both-pinY-1of2 | 4.0 | 3252 | 16663 | Load Case 1, Aside | 225.2, 0.0 |
| pair-both-pinY-1of4 | 4.0 | 7533 | 21072 | Load Case 1, Aside | 264.2, 0.0 |
| pair-both-pinY-1of8 | 4.0 | 19060 | 32811 | Load Case 1, Aside | 292.0, 0.0 |
| pair-both-pinY-usual | 4.0 | 1109 | 14016 | Load Case 1, Aside | 186.9, 0.0 |
