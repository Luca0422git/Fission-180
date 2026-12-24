# The bracket's held bolt holes: node stresses, and the new rim rule on them

The body of 469.6 g of round 4's trial (68702e0ff19, outcome 1), made again from its kept inputs (same volume, 106013.99 mm3), solved by the check's own setup with other element sizes at the rims. h = 0.5162 mm (0.1 r). Yield 910 MPa, safety 1.1 asked.

`held-rim-bracket.npz` (NumPy, float32), per mesh: `<mesh>/xyz` (nodes, mm), `<mesh>/d` (mm to the held face with its rims), `<mesh>/bolt` (1 to 4, the nearest hole), `<mesh>/vm` (4 cases x nodes, von Mises, MPa; order Up, Out, Slanted, Twist). Only nodes within 0.6 r of a held hole. Corners and middles alike; no elements. Stresses rounded to about 0.02 %, places to about 0.01 %.

Holes: r 5.1625, axis Z, Z 0 to 9, at (16, 16), (162, 16), (28, 92), (150, 92) = Bolt 1 to 4.

| Mesh | Elements at the rims | Nodes kept | Nodes in all | Highest of the whole body, per case | Highest beyond 0.6 r, per case |
|---|---|---|---|---|---|
| all-2h | 2h at all rims | 15098 | 47060 | 1398.0, 908.5, 782.2, 397.0 | 556.5, 547.8, 457.9, 362.1 |
| bolt4-2h | 2h at Bolt 4, z 0; h at the others | 40081 | 74756 | 1712.1, 1094.3, 987.1, 461.7 | 568.0, 555.0, 460.9, 359.5 |
| h | h at all rims | 44909 | 79892 | 1713.6, 1094.0, 986.7, 461.8 | 568.6, 567.0, 466.6, 359.3 |
| bolt4-half | h/2 at Bolt 4, z 0; h at the others | 53695 | 89125 | 1713.1, 1233.3, 1135.5, 523.6 | 568.4, 571.3, 468.4, 361.5 |
| bolt4-quarter | h/4 at Bolt 4, z 0; h at the others | 68282 | 103867 | 1713.0, 1473.1, 1305.1, 652.7 | 568.4, 554.8, 461.0, 345.6 |

## Growth and verdict (worked out here from the node stresses, not by the program)

Rule: counted = the highest of the stress outside the bands (0.25 r); the rim's, at most 1.10 times that; the rim in full where its growth averaged over an arc of 1 r is up to 1.02, none from 1.10 on, evenly between. My reading of "arc": 1 r long, centred on the finer mesh's peak, the same place on both meshes. Bolts 1 to 3 were solved at 2h and h only, so on the two finest meshes their growth is that from 2h to h. "x2" is bolt4-2h, "all2" is all-2h, "x1" is h, "x0.5" bolt4-half, "x0.25" bolt4-quarter.

```
BOLT 4, z 0: peak and mean over an arc of 1 r at the peak; growth against the mesh before
Up       x2->x1: peak 173.1 -> 212.3 x1.227; arc 153.9 -> 186.6 x1.213
Up       x1->x0.5: peak 212.3 -> 271.5 x1.279; arc 189.3 -> 226.3 x1.195
Up       x0.5->x0.25: peak 271.5 -> 316.4 x1.165; arc 220.8 -> 257.4 x1.166
Out      x2->x1: peak 845.0 -> 978.8 x1.158; arc 793.0 -> 912.1 x1.150
Out      x1->x0.5: peak 978.8 -> 1233.3 x1.260; arc 901.3 -> 1107.0 x1.228
Out      x0.5->x0.25: peak 1233.3 -> 1472.1 x1.194; arc 1101.5 -> 1315.0 x1.194
Slanted  x2->x1: peak 771.9 -> 891.2 x1.155; arc 724.0 -> 830.9 x1.148
Slanted  x1->x0.5: peak 891.2 -> 1135.5 x1.274; arc 832.1 -> 1017.9 x1.223
Slanted  x0.5->x0.25: peak 1135.5 -> 1305.1 x1.149; arc 996.7 -> 1175.5 x1.179
Twist    x2->x1: peak 370.5 -> 423.2 x1.142; arc 354.5 -> 402.2 x1.134
Twist    x1->x0.5: peak 423.2 -> 523.6 x1.237; arc 401.5 -> 478.8 x1.193
Twist    x0.5->x0.25: peak 523.6 -> 652.2 x1.246; arc 484.6 -> 579.5 x1.196
ALL rims all2->x1
Up       Bolt 1: peak 1354.2 -> 1681.1 x1.241; arc 1228.7 -> 1484.7 x1.208
Up       Bolt 2: peak 1397.9 -> 1713.2 x1.226; arc 1306.9 -> 1511.6 x1.157
Up       Bolt 3: peak 170.2 -> 219.8 x1.292; arc 161.1 -> 193.2 x1.200
Up       Bolt 4: peak 174.2 -> 212.3 x1.219; arc 155.3 -> 186.6 x1.201
Out      Bolt 1: peak 908.4 -> 1094.0 x1.204; arc 856.5 -> 1006.7 x1.175
Out      Bolt 2: peak 900.5 -> 1091.4 x1.212; arc 833.1 -> 965.1 x1.159
Out      Bolt 3: peak 887.2 -> 1078.1 x1.215; arc 776.9 -> 943.7 x1.215
Out      Bolt 4: peak 854.9 -> 978.8 x1.145; arc 778.3 -> 912.1 x1.172
Slanted  Bolt 1: peak 581.6 -> 757.1 x1.302; arc 556.0 -> 667.1 x1.200
Slanted  Bolt 2: peak 602.2 -> 697.1 x1.158; arc 549.8 -> 628.8 x1.144
Slanted  Bolt 3: peak 782.2 -> 986.5 x1.261; arc 711.9 -> 862.8 x1.212
Slanted  Bolt 4: peak 780.7 -> 891.2 x1.142; arc 712.0 -> 830.9 x1.167
Twist    Bolt 1: peak 302.4 -> 367.6 x1.216; arc 287.7 -> 336.5 x1.170
Twist    Bolt 2: peak 302.2 -> 363.2 x1.202; arc 293.2 -> 342.3 x1.167
Twist    Bolt 3: peak 397.0 -> 461.8 x1.163; arc 332.2 -> 403.5 x1.214
Twist    Bolt 4: peak 368.8 -> 423.2 x1.148; arc 346.3 -> 402.2 x1.161
VERDICT on x1 (growth from all2)
  Up       away 760.7 (alone 1.196) counted 836.7 = 1.088  ('Bolt 1 peak 1681.1, arc growth 1.208, share 0.00',)
  Out      away 567.0 (alone 1.605) counted 623.7 = 1.459  ('Bolt 1 peak 1094.0, arc growth 1.175, share 0.00',)
  Slanted  away 466.6 (alone 1.950) counted 513.2 = 1.773  ('Bolt 1 peak 757.1, arc growth 1.200, share 0.00',)
  Twist    away 359.3 (alone 2.533) counted 395.2 = 2.302  ('Bolt 3 peak 461.8, arc growth 1.214, share 0.00',)
  => 1.088 below 1.1
VERDICT on x0.5 (growth from x1)
  Up       away 760.9 (alone 1.196) counted 836.9 = 1.087  ('Bolt 1 peak 1681.9, arc growth 1.208, share 0.00',)
  Out      away 571.3 (alone 1.593) counted 628.5 = 1.448  ('Bolt 1 peak 1094.5, arc growth 1.175, share 0.00',)
  Slanted  away 468.4 (alone 1.943) counted 515.2 = 1.766  ('Bolt 1 peak 757.4, arc growth 1.200, share 0.00',)
  Twist    away 361.5 (alone 2.518) counted 397.6 = 2.289  ('Bolt 3 peak 461.4, arc growth 1.214, share 0.00',)
  => 1.087 below 1.1
VERDICT on x0.25 (growth from x0.5)
  Up       away 761.2 (alone 1.195) counted 837.4 = 1.087  ('Bolt 1 peak 1682.2, arc growth 1.208, share 0.00',)
  Out      away 554.8 (alone 1.640) counted 610.3 = 1.491  ('Bolt 1 peak 1095.0, arc growth 1.175, share 0.00',)
  Slanted  away 461.0 (alone 1.974) counted 507.0 = 1.795  ('Bolt 1 peak 757.4, arc growth 1.200, share 0.00',)
  Twist    away 345.6 (alone 2.633) counted 380.1 = 2.394  ('Bolt 3 peak 462.0, arc growth 1.214, share 0.00',)
  => 1.087 below 1.1
```
