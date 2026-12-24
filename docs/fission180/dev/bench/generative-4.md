# Generative Design: real runs, round 4

Commit: `a036cf94979a46be66912001c3ee774541291b75` (`next/gen-f`; body step 2aa8652dc39) for `cut` and `mill`; `1a299c96ead64c684aa14dcf5371b4d28214acbe` (new lightest search, third mesh for a narrow pass) for `cut2` (= cut once more), print, free and pair; `fcc4fedd97e` (goes on losing weight while 5 % or more are promised) for `free2`, `mill2`, gravity and bracket; `b27e27889ee` (a try is judged by what came out, a floor starts a new search, 45 degree slopes for any shape) for `free3`, `print2`; `9c1fc48c02d` (the crease rule; thin ribs only a note for any shape; bodies that are not sound cost no weight) for `mill3`, `free4`; `d0a85c0d396` (the thin-rib rule mended) for `free5`; `429759ef4ea` (no sharp edges in the program's own rooms, finer mesh at a thin rib only where it carries) for `free6`, `print3`, FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| cut | finished | 21 | 0 | Outcome 1 | 46.84 | 2.35 (asked 2) | 2.06 -> 1.72, 2.35 -> 2.36, 2.37 -> 2.35, 2.36 -> 2.35 | 5 | meets:  | 902.3 |
| mill | finished | 21 | 0 | Outcome 1 | 52.4 | 2.28 (asked 2) | 2.4 -> 2.42, 2.35 -> 2.4, 2.31 -> 2.28 | 3 | meets:  | 1428.9 |
| cut2 | finished | 21 | 0 | Outcome 1 | 45.27 | 2.35 (asked 2) | 2.06 -> 1.72, 2.39 -> 2.34, 2.4 -> 2.37, 2.37 -> 2.36, 2.38 -> 2.35 | 6 | meets:  | 911.6 |
| print | finished | 21 | 0 | Outcome 1 | 44.22 | 2.04 (asked 2) | 2.3 -> 2.28, 2.27, 2.05 -> 2.04 | 4 | meets:  | 1589.0 |
| free | finished | 20 | 0 | Outcome 1 | 54.57 | 2.28 (asked 2) | 2.41 -> 2.4, 2.43 -> 2.37, 2.28 -> 2.29 | 3 | meets:  | 1505.9 |
| free2 | finished | 20 | 0 | Outcome 1 | 47.15 | 2.34 (asked 2) | not run (not near the limit) | 5 | meets:  | 2946.0 |
| mill2 | finished | 21 | 0 | Outcome 1 | 46.2 | 2.34 (asked 2) | not run (not near the limit) | 6 | meets:  | 2487.6 |
| free3 | finished | 14 | 0 | Outcome 1 | 48.73 | 2.52 (asked 2) | not run (not near the limit) | 4 | meets:  | 1462.4 |
| print2 | finished | 21 | 0 | Outcome 1 | 44.22 | 2.04 (asked 2) | not run (not near the limit) | 4 | meets:  | 1183.1 |
| mill3 | finished | 21 | 0 | Outcome 1 | 45.39 | 2.33 (asked 2) | not run (not near the limit) | 6 | meets:  | 1724.0 |
| free4 | finished | 14 | 0 | Outcome 1 | 48.73 | 2.47 (asked 2) | not run (not near the limit) | 6 | meets:  | 2000.5 |
| free5 | finished | 14 | 0 | Outcome 1 | 48.73 | 2.52 (asked 2) | not run (not near the limit) | 6 | meets:  | 1875.4 |
| free6 | OUT OF TIME | 0 | 0 | | | | |  | | 2840.6 |
| print3 | OUT OF TIME | 0 | 0 | | | | |  | | 1223.5 |
| pair | finished | 28 | 0 | Outcome 1 | 45.05 | 2.1 (asked 2) | 2.1 -> 2.1 | 2 | meets:  | 1553.5 |
| pair | finished | 28 | 0 | Outcome 2 | 46.32 | 2.26 (asked 2) | 2.26 -> 2.29 | 1 | meets:  | same run |
| gravity | finished | 15 | 0 | Outcome 1 | 50.31 | 2.37 (asked 2) | not run (not near the limit) | 2 | meets:  | 1122.8 |
| bracket | finished | 17 | 0 | Outcome 1 | 469.6 | 1.1 (asked 1.1) | not run (not near the limit) | 3 | meets:  | 7211.4 |

## Where each weight tried has its highest stress

| Run | Body | Safety factor (estimate) | Weight (g) | Highest stress, place and distance to a kept body |
|---|---|---|---|---|
| cut | outcome 1, body 1 of shape 1 | 1.53 (1.81) | 40.14 | 180.6 MPa, is at 3.98, -0.424, 10 (0.000032 mm from the surface of Left) |
| cut | outcome 1, body 2 of shape 1 | 1.72 (1.81) | 45.33 | 160.8 MPa, is at 4, 0.19, 0 (0 mm from the surface of Left) |
| cut | outcome 1, body 3 of shape 2 | 2.35 (1.78) | 49.69 | 117.5 MPa, is at 3.96, 0.557, 10 (0.000029 mm from the surface of Left) |
| cut | outcome 1, body 4 of shape 2 | 2.35 (1.78) | 48.84 | 117.7 MPa, is at 3.97, -0.507, 10 (0 mm from the surface of Left) |
| cut | outcome 1, body 5 of shape 2 | 2.35 (1.78) | 46.84 | 117.4 MPa, is at 4, -0.0518, 0 (0 mm from the surface of Left) |
| mill | outcome 1, body 1 of shape 1 | 2.4 (2.67) | 72.41 | 115 MPa, is at 4, 0.199, 0 (0.000027 mm from the surface of Left) |
| mill | outcome 1, body 2 of shape 2 | 2.35 (2.57) | 61.61 | 117.5 MPa, is at 3.98, 0.398, 0 (0.00002 mm from the surface of Left) |
| mill | outcome 1, body 3 of shape 3 | 2.28 (2.45) | 52.4 | 121 MPa, is at 3.93, 0.76, 0 (0.000014 mm from the surface of Left) |
| cut2 | outcome 1, body 1 of shape 1 | 1.53 (1.81) | 40.14 | 180.6 MPa, is at 3.98, -0.424, 10 (0.000032 mm from the surface of Left) |
| cut2 | outcome 1, body 2 of shape 1 | 1.72 (1.81) | 45.33 | 160.5 MPa, is at 4, 0.0634, 0 (0 mm from the surface of Left) |
| cut2 | outcome 1, body 3 of shape 2 | 2.34 (1.78) | 49.66 | 117.7 MPa, is at 4, -0.154, 0 (0 mm from the surface of Left) |
| cut2 | outcome 1, body 4 of shape 2 | 2.37 (1.78) | 48.85 | 116.6 MPa, is at 3.99, -0.332, 10 (0 mm from the surface of Left) |
| cut2 | outcome 1, body 5 of shape 2 | 2.36 (1.78) | 46.46 | 117.1 MPa, is at 3.98, 0.371, 0 (0 mm from the surface of Left) |
| cut2 | outcome 1, body 6 of shape 2 | 2.35 (1.78) | 45.27 | 117.4 MPa, is at 4, -0.147, 10 (0.0000016 mm from the surface of Left) |
| print | outcome 1, body 1 of shape 1 | 2.59 (3.02) | 55.02 | 106.4 MPa, is at 4, -0.199, 10 (0.000027 mm from the surface of Left) |
| print | outcome 1, body 2 of shape 2 | 2.28 (2.53) | 46.67 | 121.3 MPa, is at 3.97, 0.476, 10 (0.000041 mm from the surface of Left) |
| print | outcome 1, body 3 of shape 3 | 1.57 (2.44) | 39.61 | 175.3 MPa, is at 4, -0.194, 10 (0.000017 mm from the surface of Left) |
| print | outcome 1, body 4 of shape 3 | 2.04 (2.44) | 44.22 | 135.4 MPa, is at 4, -0.192, 10 (0 mm from the surface of Left) |
| free | outcome 1, body 1 of shape 1 | 2.4 (2.68) | 75.75 | 114.8 MPa, is at 4, -0.173, 10 (0 mm from the surface of Left) |
| free | outcome 1, body 2 of shape 2 | 2.37 (2.63) | 64.19 | 116.4 MPa, is at 3.99, 0.247, 0 (0 mm from the surface of Left) |
| free | outcome 1, body 3 of shape 3 | 2.28 (2.47) | 54.57 | 120.9 MPa, is at 3.88, -0.978, 10 (0 mm from the surface of Left) |
| free2 | outcome 1, body 1 of shape 1 | 2.4 (2.68) | 75.75 | 114.8 MPa, is at 4, -0.173, 10 (0 mm from the surface of Left) |
| free2 | outcome 1, body 2 of shape 2 | 2.37 (2.63) | 64.19 | 116.4 MPa, is at 3.99, 0.247, 0 (0 mm from the surface of Left) |
| free2 | outcome 1, body 3 of shape 3 | 2.28 (2.47) | 54.57 | 120.9 MPa, is at 3.88, -0.978, 10 (0 mm from the surface of Left) |
| free2 | outcome 1, body 4 of shape 3 | 2.3 (2.47) | 51.92 | 120.1 MPa, is at 3.96, 0.575, 10 (0 mm from the surface of Left) |
| free2 | outcome 1, body 5 of shape 3 | 2.34 (2.47) | 47.15 | 117.9 MPa, is at 4, -0.196, 10 (0.000000019 mm from the surface of Left) |
| mill2 | outcome 1, body 1 of shape 1 | 2.4 (2.67) | 72.41 | 115 MPa, is at 4, 0.199, 0 (0.000027 mm from the surface of Left) |
| mill2 | outcome 1, body 2 of shape 2 | 2.35 (2.57) | 61.61 | 117.5 MPa, is at 3.98, 0.398, 0 (0.00002 mm from the surface of Left) |
| mill2 | outcome 1, body 3 of shape 3 | 2.29 (2.45) | 52.4 | 120.7 MPa, is at 3.93, 0.76, 0 (0.000017 mm from the surface of Left) |
| mill2 | outcome 1, body 4 of shape 3 | 2.29 (2.45) | 49.88 | 120.6 MPa, is at 4, -0.0734, 10 (0.000026 mm from the surface of Left) |
| mill2 | outcome 1, body 5 of shape 3 | 2.32 (2.45) | 47.34 | 118.8 MPa, is at 3.97, -0.51, 0 (0 mm from the surface of Left) |
| mill2 | outcome 1, body 6 of shape 3 | 2.34 (2.45) | 46.2 | 118.1 MPa, is at 4, 0.191, 10 (0.000042 mm from the surface of Left) |
| free3 | outcome 1, body 1 of shape 1 | 2.92 (3.16) | 52.86 | 94.67 MPa, is at 4, -0.194, 10 (0 mm from the surface of Left) |
| free3 | outcome 1, body 2 of shape 2 | 2.52 (2.77) | 48.73 | 109.5 MPa, is at 3.96, -0.594, 0 (0.000019 mm from the surface of Left) |
| free3 | outcome 1, body 3 of shape 3 | 2.54 (2.51) | 43.05 | 108.9 MPa, is at 3.96, 0.583, 0 (0.00003 mm from the surface of Left) |
| free3 | outcome 1, body 4 of shape 4 | 1.68 (2.82) | 39.14 | 164.7 MPa, is at 3.96, 0.584, 0 (0 mm from the surface of Left) |
| print2 | outcome 1, body 1 of shape 1 | 2.59 (3.02) | 55.02 | 106.4 MPa, is at 4, -0.199, 10 (0.000027 mm from the surface of Left) |
| print2 | outcome 1, body 2 of shape 2 | 2.3 (2.53) | 46.67 | 120.2 MPa, is at 3.96, 0.584, 10 (0.000023 mm from the surface of Left) |
| print2 | outcome 1, body 3 of shape 3 | 1.57 (2.44) | 39.61 | 175.3 MPa, is at 4, -0.194, 10 (0.000017 mm from the surface of Left) |
| print2 | outcome 1, body 4 of shape 3 | 2.04 (2.44) | 44.22 | 135.3 MPa, is at 4, -0.199, 10 (0 mm from the surface of Left) |
| mill3 | outcome 1, body 1 of shape 1 | 2.4 (2.67) | 72.41 | 115 MPa, is at 4, 0.199, 0 (0.000027 mm from the surface of Left) |
| mill3 | outcome 1, body 2 of shape 2 | 2.35 (2.57) | 61.61 | 117.5 MPa, is at 3.98, 0.398, 0 (0.00002 mm from the surface of Left) |
| mill3 | outcome 1, body 3 of shape 3 | 2.31 (2.45) | 52.4 | 119.4 MPa, is at 3.96, 0.596, 0 (0.000018 mm from the surface of Left) |
| mill3 | outcome 1, body 4 of shape 3 | 2.3 (2.45) | 49.88 | 119.9 MPa, is at 3.88, 0.984, 10 (0.0000045 mm from the surface of Left) |
| mill3 | outcome 1, body 5 of shape 3 | 2.33 (2.45) | 45.39 | 118.6 MPa, is at 4, -0.137, 0 (0 mm from the surface of Left) |
| mill3 | outcome 1, body 6 of shape 4 | 1.23 (2.21) | 38.96 | 223.8 MPa, is at 10, -9.55, 0 (0 mm from the surface of Left) |
| free4 | outcome 1, body 1 of shape 1 | 2.92 (3.16) | 52.86 | 94.67 MPa, is at 4, -0.194, 10 (0 mm from the surface of Left) |
| free4 | outcome 1, body 2 of shape 2 | 2.47 (2.77) | 48.73 | 111.8 MPa, is at 4, -0.129, 0 (0.000035 mm from the surface of Left) |
| free4 | outcome 1, body 3 of shape 3 | 1.77 (2.51) | 43.05 | 156.3 MPa, is at -0.232, -11.2, 10.7 (1.4 mm from the surface of Left) |
| free4 | outcome 1, body 4 of shape 3 | 2.55 (2.51) | 46.37 | 108.2 MPa, is at 4, 0.135, 10 (0.000031 mm from the surface of Left) |
| free4 | outcome 1, body 5 of shape 3 | 1.74 (2.51) | 45.16 | 158.8 MPa, is at 0.0235, -11.1, 10.8 (1.4 mm from the surface of Left) |
| free4 | outcome 1, body 6 of shape 3 | 2.54 (2.51) | 45.95 | 108.8 MPa, is at 3.81, -1.23, 10 (0.0000013 mm from the surface of Left) |
| free5 | outcome 1, body 1 of shape 1 | 2.92 (3.16) | 52.86 | 94.67 MPa, is at 4, -0.194, 10 (0 mm from the surface of Left) |
| free5 | outcome 1, body 2 of shape 2 | 2.52 (2.77) | 48.73 | 109.5 MPa, is at 3.96, -0.594, 0 (0.000019 mm from the surface of Left) |
| free5 | outcome 1, body 3 of shape 3 | 1.77 (2.51) | 43.05 | 156.3 MPa, is at -0.232, -11.2, 10.7 (1.4 mm from the surface of Left) |
| free5 | outcome 1, body 4 of shape 3 | 2.56 (2.51) | 46.37 | 107.9 MPa, is at 4, -0.134, 10 (0.000048 mm from the surface of Left) |
| free5 | outcome 1, body 5 of shape 4 | 2 (2.82) | 39.14 | 138.3 MPa, is at 19.8, 6.55, 3.72 (9.8 mm from the surface of Left) |
| free5 | outcome 1, body 6 of shape 4 | 2.31 (2.82) | 40.52 | 119.2 MPa, is at 18.4, 13.7, 0.0593 (9.2 mm from the surface of Left) |
| free6 | outcome 1, body 1 of shape 1 | 1.87 (2.69) | 44.14 | 147.9 MPa, is at 0.173, -11.1, -0.229 (1.1 mm from the surface of Left) |
| free6 | outcome 1, body 2 of shape 1 | 1.91 (2.69) | 46.8 | 144.2 MPa, is at 0.507, -11.2, -0.551 (1.3 mm from the surface of Left) |
| free6 | outcome 1, body 3 of shape 1 | 2.52 (2.69) | 48.92 | 109.6 MPa, is at 4, 0.196, 10 (0 mm from the surface of Left) |
| free6 | outcome 1, body 4 of shape 1 | 1.24 (2.69) | 47.96 | 222.1 MPa, is at -1.34, -10, 9.95 (0 mm from the surface of Left) |
| free6 | outcome 1, body 5 of shape 2 | 2.12 (1.82) | 43.35 | 130.2 MPa, is at -0.711, -11.2, 9.97 (1.2 mm from the surface of Left) |
| free6 | outcome 1, body 6 of shape 3 | 1.15 (1.66) | 36.89 | 240.1 MPa, is at 18.5, -11.5, -3.42 (9.2 mm from the surface of Left) |
| print3 | outcome 1, body 1 of shape 1 | 1.8 (2.83) | 48.85 | 153.2 MPa, is at -1.91, -10, 0.0418 (0 mm from the surface of Left) |
| pair | outcome 1, body 1 of shape 1 | 1.69 (2.22) | 39.03 | 163.6 MPa, is at 4, 0.2, 10 (0.000017 mm from the surface of Left) |
| pair | outcome 1, body 2 of shape 1 | 2.1 (2.22) | 45.05 | 131.7 MPa, is at 3.99, -0.226, 10 (0.000016 mm from the surface of Left) |
| pair | outcome 2, body 1 of shape 1 | 2.26 (2.54) | 46.32 | 122 MPa, is at 4, -0.194, 10 (0 mm from the surface of Left) |
| gravity | outcome 1, body 1 of shape 1 | 1.15 (2.22) | 38.24 | 240.8 MPa, is at 4, 0.193, 10 (0 mm from the surface of Left) |
| gravity | outcome 1, body 2 of shape 2 | 2.37 (2.59) | 50.31 | 116.6 MPa, is at 4, -0.0822, 0 (0 mm from the surface of Left) |
| bracket | outcome 1, body 1 of shape 1 | 1.1 (1.63) | 469.6 | 825.5 MPa, is at 21.2, 16.3, 0 (0 mm from the surface of Bolt 1) |
| bracket | outcome 1, body 2 of shape 2 | 0.899 (1.14) | 400 | 1013 MPa, is at 20.7, 13.8, 0 (0 mm from the surface of Bolt 1) |
| bracket | outcome 1, body 3 of shape 2 | 0.915 (1.14) | 440.7 | 994.4 MPa, is at 20.8, 14.1, 0 (0 mm from the surface of Bolt 1) |
| bracket | outcome 2, body 1 of shape 1 | 1.29 (1.48) | 844.4 | 707.2 MPa, is at 21.1, 15.2, 0 (0.000011 mm from the surface of Bolt 1) |
| bracket | outcome 2, body 2 of shape 2 | 0.906 (1.23) | 718.7 | 1004 MPa, is at 21.2, 16.3, 0 (0.000033 mm from the surface of Bolt 1) |

## Every check of a body

make: which of the bodies made (`make-N` in the kept inputs). Stress is the one that counted. Decided by: outside the rims' bands, a rim at its cap (1.10 times the stress outside), or a rim in full. Seconds: from start to end, and what its solves took. Held rims, those at the deciding place first: how much the mean along the rim grew on the finer mesh (times), and how much of it counts (share).

| Run | make | State | Weight (g) | Safety factor | Stress (MPa) | At | Evenness of its element | Solves | Seconds (solving) | Decided by | Held rims |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cut | 1 | done | 40.14 | 1.53 | 180.6 | 3.98, -0.424, 10 | 0.15 | 2 | 26.0 (25) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 226.7, mean grew 1.167, share 0.00, counted 180.6 (outside 164.2 MPa) | Fixed 1, case 1: 226.7 MPa, times 1.17, share 0; Fixed 1, case 2: 37.86 MPa, times 1, share 1 |
| cut | 2 | done | 45.33 | 2.06 | 134 | 4, 0.153, 0 | 0.3 | 2 | 23.7 (22.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 230.8, mean grew 1.170, share 0.00, counted 134.0 (outside 121.9 MPa) | Fixed 1, case 1: 230.8 MPa, times 1.17, share 0; Fixed 1, case 2: 35.9 MPa, times 1.01, share 1 |
| cut | 2 (finer mesh) | done | 45.33 | 1.72 | 160.8 | 4, 0.19, 0 | 0.22 | 1 | 24.2 (23.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 300.8, mean grew 1.170, share 0.00, counted 160.8 (outside 146.1 MPa) | Fixed 1, case 1: 300.8 MPa, times 1.17, share 0; Fixed 1, case 2: 36.12 MPa, times 1.01, share 1 |
| cut | 3 | done | 49.69 | 2.35 | 117.5 | 3.96, 0.557, 10 | 0.29 | 2 | 27.3 (26.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 249.4, mean grew 1.174, share 0.00, counted 117.5 (outside 106.8 MPa) | Fixed 1, case 1: 249.4 MPa, times 1.17, share 0; Fixed 1, case 2: 36.58 MPa, times 1.01, share 1 |
| cut | 3 (finer mesh) | done | 49.69 | 2.36 | 117.1 | 4, 0.172, 10 | 0.26 | 1 | 34.6 (33.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 331.8, mean grew 1.174, share 0.00, counted 117.1 (outside 106.5 MPa) | Fixed 1, case 1: 331.8 MPa, times 1.17, share 0; Fixed 1, case 2: 36.8 MPa, times 1.01, share 1 |
| cut | 4 | done | 48.84 | 2.37 | 116.2 | 3.99, -0.282, 10 | 0.24 | 2 | 31.1 (30) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 249.0, mean grew 1.238, share 0.00, counted 116.2 (outside 105.6 MPa) | Fixed 1, case 1: 249 MPa, times 1.24, share 0; Fixed 1, case 2: 36.57 MPa, times 1.01, share 1 |
| cut | 4 (finer mesh) | done | 48.84 | 2.35 | 117.7 | 3.97, -0.507, 10 | 0.33 | 1 | 50.9 (49.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 328.5, mean grew 1.238, share 0.00, counted 117.7 (outside 107.0 MPa) | Fixed 1, case 1: 328.5 MPa, times 1.24, share 0; Fixed 1, case 2: 36.71 MPa, times 1.01, share 1 |
| cut | 5 | done | 46.84 | 2.36 | 116.9 | 3.99, -0.259, 0 | 0.25 | 2 | 29.1 (28) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 252.5, mean grew 1.244, share 0.00, counted 116.9 (outside 106.3 MPa) | Fixed 1, case 1: 252.5 MPa, times 1.24, share 0; Fixed 1, case 2: 36.53 MPa, times 1.01, share 1 |
| cut | 5 (finer mesh) | done | 46.84 | 2.35 | 117.4 | 4, -0.0518, 0 | 0.25 | 1 | 34.9 (34) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 314.2, mean grew 1.244, share 0.00, counted 117.4 (outside 106.7 MPa) | Fixed 1, case 1: 314.2 MPa, times 1.24, share 0; Fixed 1, case 2: 36.91 MPa, times 1.01, share 1 |
| cut | 6 | done | 46.74 | 2.37 | 116.3 | 4, 0.189, 0 | 0.26 | 2 | 29.1 (27.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 235.1, mean grew 1.224, share 0.00, counted 116.3 (outside 105.7 MPa) | Fixed 1, case 1: 235.1 MPa, times 1.22, share 0; Fixed 1, case 2: 36.52 MPa, times 1.01, share 1 |
| mill | 1 | done | 72.41 | 2.4 | 115 | 4, 0.199, 0 | 0.24 | 2 | 45.3 (43.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 219.7, mean grew 1.236, share 0.00, counted 115.0 (outside 104.5 MPa) | Fixed 1, case 1: 219.7 MPa, times 1.24, share 0; Fixed 1, case 2: 36.46 MPa, times 1.01, share 1 |
| mill | 1 (finer mesh) | done | 72.41 | 2.42 | 113.9 | 3.99, 0.287, 0 | 0.32 | 1 | 70.4 (68.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 263.6, mean grew 1.236, share 0.00, counted 113.9 (outside 103.5 MPa) | Fixed 1, case 1: 263.6 MPa, times 1.24, share 0; Fixed 1, case 2: 36.71 MPa, times 1.01, share 1 |
| mill | 2 | done | 61.61 | 2.35 | 117.5 | 3.98, 0.398, 0 | 0.17 | 2 | 63.4 (59.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 224.2, mean grew 1.206, share 0.00, counted 117.5 (outside 106.8 MPa) | Fixed 1, case 1: 224.2 MPa, times 1.21, share 0; Fixed 1, case 2: 36.57 MPa, times 1.01, share 1 |
| mill | 2 (finer mesh) | done | 61.61 | 2.4 | 115 | 3.95, 0.626, 0 | 0.24 | 1 | 98.6 (96) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 283.7, mean grew 1.206, share 0.00, counted 115.0 (outside 104.5 MPa) | Fixed 1, case 1: 283.7 MPa, times 1.21, share 0; Fixed 1, case 2: 36.82 MPa, times 1.01, share 1 |
| mill | 3 | done | 52.4 | 2.31 | 119.4 | 3.96, 0.596, 0 | 0.21 | 2 | 51.5 (48.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 232.6, mean grew 1.237, share 0.00, counted 119.4 (outside 108.6 MPa) | Fixed 1, case 1: 232.6 MPa, times 1.24, share 0; Fixed 1, case 2: 35.56 MPa, times 1.01, share 1 |
| mill | 3 (finer mesh) | done | 52.4 | 2.28 | 121 | 3.93, 0.76, 0 | 0.24 | 1 | 66.8 (64.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 296.8, mean grew 1.237, share 0.00, counted 121.0 (outside 110.0 MPa) | Fixed 1, case 1: 296.8 MPa, times 1.24, share 0; Fixed 1, case 2: 35.59 MPa, times 1.01, share 1 |
| mill | 3 | done | 52.36 | 2.31 | 119.3 | 3.98, 0.398, 0 | 0.15 | 2 | 67.1 (65) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 238.7, mean grew 1.217, share 0.00, counted 119.3 (outside 108.4 MPa) | Fixed 1, case 1: 238.7 MPa, times 1.22, share 0; Fixed 1, case 2: 35.51 MPa, times 1.01, share 1 |
| cut2 | 1 | done | 40.14 | 1.53 | 180.6 | 3.98, -0.424, 10 | 0.15 | 2 | 23.7 (22.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 226.7, mean grew 1.167, share 0.00, counted 180.6 (outside 164.2 MPa) | Fixed 1, case 1: 226.7 MPa, times 1.17, share 0; Fixed 1, case 2: 37.86 MPa, times 1, share 1 |
| cut2 | 2 | done | 45.33 | 2.06 | 134 | 4, 0.153, 0 | 0.3 | 2 | 24.9 (23.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 230.8, mean grew 1.170, share 0.00, counted 134.0 (outside 121.9 MPa) | Fixed 1, case 1: 230.8 MPa, times 1.17, share 0; Fixed 1, case 2: 35.9 MPa, times 1.01, share 1 |
| cut2 | 2 (finer mesh) | done | 45.33 | 1.72 | 160.5 | 4, 0.0634, 0 | 0.22 | 1 | 26.7 (26) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 304.5, mean grew 1.170, share 0.00, counted 160.5 (outside 146.0 MPa) | Fixed 1, case 1: 304.5 MPa, times 1.17, share 0; Fixed 1, case 2: 36.12 MPa, times 1.01, share 1 |
| cut2 | 3 | done | 49.66 | 2.39 | 115.6 | 3.92, -0.775, 0 | 0.39 | 2 | 24.0 (23.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 228.1, mean grew 1.215, share 0.00, counted 115.6 (outside 105.0 MPa) | Fixed 1, case 1: 228.1 MPa, times 1.21, share 0; Fixed 1, case 2: 36.61 MPa, times 1.01, share 1 |
| cut2 | 3 (finer mesh) | done | 49.66 | 2.34 | 117.7 | 4, -0.154, 0 | 0.24 | 1 | 40.3 (39.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 295.2, mean grew 1.215, share 0.00, counted 117.7 (outside 107.0 MPa) | Fixed 1, case 1: 295.2 MPa, times 1.21, share 0; Fixed 1, case 2: 36.82 MPa, times 1.01, share 1 |
| cut2 | 4 | done | 48.85 | 2.4 | 115.1 | 3.98, -0.415, 10 | 0.27 | 2 | 26.2 (25.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 247.0, mean grew 1.205, share 0.00, counted 115.1 (outside 104.6 MPa) | Fixed 1, case 1: 247 MPa, times 1.21, share 0; Fixed 1, case 2: 36.55 MPa, times 1.01, share 1 |
| cut2 | 4 (finer mesh) | done | 48.85 | 2.37 | 116.6 | 3.99, -0.332, 10 | 0.21 | 1 | 38.9 (38) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 310.4, mean grew 1.205, share 0.00, counted 116.6 (outside 106.0 MPa) | Fixed 1, case 1: 310.4 MPa, times 1.21, share 0; Fixed 1, case 2: 36.82 MPa, times 1.01, share 1 |
| cut2 | 6 | done | 46.46 | 2.37 | 116.6 | 4, 0.196, 0 | 0.072 | 2 | 30.0 (29.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 234.6, mean grew 1.171, share 0.00, counted 116.6 (outside 106.0 MPa) | Fixed 1, case 1: 234.6 MPa, times 1.17, share 0; Fixed 1, case 2: 36.53 MPa, times 1.01, share 1 |
| cut2 | 6 (finer mesh) | done | 46.46 | 2.36 | 117.1 | 3.98, 0.371, 0 | 0.31 | 1 | 32.1 (31.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 301.6, mean grew 1.171, share 0.00, counted 117.1 (outside 106.4 MPa) | Fixed 1, case 1: 301.6 MPa, times 1.17, share 0; Fixed 1, case 2: 36.6 MPa, times 1.01, share 1 |
| cut2 | 7 | done | 45.27 | 2.38 | 115.9 | 4, -0.173, 10 | 0.33 | 2 | 27.9 (27) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 230.0, mean grew 1.207, share 0.00, counted 115.9 (outside 105.3 MPa) | Fixed 1, case 1: 230 MPa, times 1.21, share 0; Fixed 1, case 2: 36.5 MPa, times 1.01, share 1 |
| cut2 | 7 (finer mesh) | done | 45.27 | 2.35 | 117.4 | 4, -0.147, 10 | 0.22 | 1 | 32.3 (31.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 306.9, mean grew 1.207, share 0.00, counted 117.4 (outside 106.7 MPa) | Fixed 1, case 1: 306.9 MPa, times 1.21, share 0; Fixed 1, case 2: 36.71 MPa, times 1.01, share 1 |
| cut2 | 7 | done | 45.2 | 2.37 | 116.5 | 3.42, -2.07, 0 | 0.068 | 2 | 30.2 (28.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 304.4, mean grew 1.161, share 0.00, counted 116.5 (outside 105.9 MPa) | Fixed 1, case 1: 195.8 MPa, times 1.13, share 0; Fixed 1, case 2: 36.69 MPa, times 1.01, share 1; Fixed 1, case 2: 36.37 MPa, times 1.01, share 1 |
| print | 1 | done | 55.02 | 2.59 | 106.4 | 4, -0.199, 10 | 0.2 | 2 | 44.3 (40.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 228.3, mean grew 1.214, share 0.00, counted 106.4 (outside 96.8 MPa) | Fixed 1, case 1: 228.3 MPa, times 1.21, share 0; Fixed 1, case 2: 36.89 MPa, times 1.01, share 1 |
| print | 2 | done | 46.67 | 2.3 | 120.2 | 3.96, 0.584, 10 | 0.24 | 2 | 54.8 (50.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 228.3, mean grew 1.255, share 0.00, counted 120.2 (outside 109.3 MPa) | Fixed 1, case 1: 228.3 MPa, times 1.26, share 0; Fixed 1, case 2: 41.9 MPa, times 1.02, share 1 |
| print | 2 (finer mesh) | done | 46.67 | 2.28 | 121.3 | 3.97, 0.476, 10 | 0.31 | 1 | 44.1 (41.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 287.9, mean grew 1.255, share 0.00, counted 121.3 (outside 110.2 MPa) | Fixed 1, case 1: 287.9 MPa, times 1.26, share 0; Fixed 1, case 2: 42.51 MPa, times 1.02, share 1 |
| print | 3 | done | 39.61 | 1.57 | 175.3 | 4, -0.194, 10 | 0.063 | 2 | 54.5 (50.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 238.9, mean grew 1.275, share 0.00, counted 175.3 (outside 159.3 MPa) | Fixed 1, case 1: 238.9 MPa, times 1.28, share 0; Fixed 1, case 2: 43.31 MPa, times 1.02, share 1 |
| print | 4 | done | 44.22 | 2.27 | 121.6 | 4, -0.199, 10 | 0.29 | 2 | 51.2 (47.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 247.4, mean grew 1.230, share 0.00, counted 121.6 (outside 110.6 MPa) | Fixed 1, case 1: 247.4 MPa, times 1.23, share 0; Fixed 1, case 2: 41.52 MPa, times 1.01, share 1 |
| print | 4 (finer mesh) | done | 44.22 | 2.05 | 134.4 | 3.99, -0.213, 10 | 0.33 | 1 | 40.7 (38.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 327.6, mean grew 1.230, share 0.00, counted 134.4 (outside 122.2 MPa) | Fixed 1, case 1: 327.6 MPa, times 1.23, share 0; Fixed 1, case 2: 41.53 MPa, times 1.01, share 1 |
| print | 4 (finer mesh) | done | 44.22 | 2.04 | 135.4 | 4, -0.192, 10 | 0.37 | 1 | 48.7 (46.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 445.1, mean grew 1.230, share 0.00, counted 135.4 (outside 123.1 MPa) | Fixed 1, case 1: 445.1 MPa, times 1.23, share 0; Fixed 1, case 2: 41.43 MPa, times 1.01, share 1 |
| print | 4 | done | 44.15 | 1.94 | 142.2 | 3.96, -0.586, 10 | 0.25 | 2 | 98.0 (94.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 245.0, mean grew 1.154, share 0.00, counted 142.2 (outside 129.3 MPa) | Fixed 1, case 1: 245 MPa, times 1.15, share 0; Fixed 1, case 2: 41.48 MPa, times 1.02, share 1 |
| free | 1 | done | 75.75 | 2.41 | 114.3 | 3.98, 0.398, 10 | 0.2 | 2 | 54.7 (53.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 226.6, mean grew 1.196, share 0.00, counted 114.3 (outside 103.9 MPa) | Fixed 1, case 1: 226.6 MPa, times 1.2, share 0; Fixed 1, case 2: 36.51 MPa, times 1.01, share 1 |
| free | 1 (finer mesh) | done | 75.75 | 2.4 | 114.8 | 4, -0.173, 10 | 0.13 | 1 | 165.3 (164) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 274.8, mean grew 1.196, share 0.00, counted 114.8 (outside 104.4 MPa) | Fixed 1, case 1: 274.8 MPa, times 1.2, share 0; Fixed 1, case 2: 36.72 MPa, times 1.01, share 1 |
| free | 2 | done | 64.19 | 2.43 | 113.7 | 3.98, -0.398, 0 | 0.22 | 2 | 70.8 (66.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 232.3, mean grew 1.293, share 0.00, counted 113.7 (outside 103.4 MPa) | Fixed 1, case 1: 232.3 MPa, times 1.29, share 0; Fixed 1, case 2: 36.66 MPa, times 1.01, share 1 |
| free | 2 (finer mesh) | done | 64.19 | 2.37 | 116.4 | 3.99, 0.247, 0 | 0.24 | 1 | 128.8 (126) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 288.3, mean grew 1.293, share 0.00, counted 116.4 (outside 105.8 MPa) | Fixed 1, case 1: 288.3 MPa, times 1.29, share 0; Fixed 1, case 2: 36.8 MPa, times 1.01, share 1 |
| free | 3 | done | 54.57 | 2.28 | 120.9 | 3.88, -0.978, 10 | 0.19 | 2 | 53.7 (50.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 230.0, mean grew 1.163, share 0.00, counted 120.9 (outside 109.9 MPa) | Fixed 1, case 1: 230 MPa, times 1.16, share 0; Fixed 1, case 2: 35.5 MPa, times 1.01, share 1 |
| free | 3 (finer mesh) | done | 54.57 | 2.29 | 120.3 | 3.97, -0.478, 10 | 0.16 | 1 | 80.8 (78) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 312.4, mean grew 1.163, share 0.00, counted 120.3 (outside 109.4 MPa) | Fixed 1, case 1: 312.4 MPa, times 1.16, share 0; Fixed 1, case 2: 35.5 MPa, times 1.01, share 1 |
| free | 3 | done | 54.42 | 2.3 | 119.8 | 3.88, 0.966, 10 | 0.26 | 2 | 67.6 (65.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 232.0, mean grew 1.293, share 0.00, counted 119.8 (outside 108.9 MPa) | Fixed 1, case 1: 232 MPa, times 1.29, share 0; Fixed 1, case 2: 35.56 MPa, times 1.01, share 1 |
| free2 | 1 | done | 75.75 | 2.41 | 114.3 | 3.98, 0.398, 10 | 0.2 | 2 | 38.5 (37.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 226.6, mean grew 1.196, share 0.00, counted 114.3 (outside 103.9 MPa) | Fixed 1, case 1: 226.6 MPa, times 1.2, share 0; Fixed 1, case 2: 36.51 MPa, times 1.01, share 1 |
| free2 | 1 (finer mesh) | done | 75.75 | 2.4 | 114.8 | 4, -0.173, 10 | 0.13 | 1 | 129.8 (129) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 274.8, mean grew 1.196, share 0.00, counted 114.8 (outside 104.4 MPa) | Fixed 1, case 1: 274.8 MPa, times 1.2, share 0; Fixed 1, case 2: 36.72 MPa, times 1.01, share 1 |
| free2 | 2 | done | 64.19 | 2.43 | 113.7 | 3.98, -0.398, 0 | 0.22 | 2 | 67.1 (63.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 232.3, mean grew 1.293, share 0.00, counted 113.7 (outside 103.4 MPa) | Fixed 1, case 1: 232.3 MPa, times 1.29, share 0; Fixed 1, case 2: 36.66 MPa, times 1.01, share 1 |
| free2 | 2 (finer mesh) | done | 64.19 | 2.37 | 116.4 | 3.99, 0.247, 0 | 0.24 | 1 | 126.6 (124) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 288.3, mean grew 1.293, share 0.00, counted 116.4 (outside 105.8 MPa) | Fixed 1, case 1: 288.3 MPa, times 1.29, share 0; Fixed 1, case 2: 36.8 MPa, times 1.01, share 1 |
| free2 | 3 | done | 54.57 | 2.28 | 120.9 | 3.88, -0.978, 10 | 0.19 | 2 | 53.9 (50.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 230.0, mean grew 1.163, share 0.00, counted 120.9 (outside 109.9 MPa) | Fixed 1, case 1: 230 MPa, times 1.16, share 0; Fixed 1, case 2: 35.5 MPa, times 1.01, share 1 |
| free2 | 3 (finer mesh) | done | 54.57 | 2.29 | 120.3 | 3.97, -0.478, 10 | 0.16 | 1 | 82.2 (79.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 312.4, mean grew 1.163, share 0.00, counted 120.3 (outside 109.4 MPa) | Fixed 1, case 1: 312.4 MPa, times 1.16, share 0; Fixed 1, case 2: 35.5 MPa, times 1.01, share 1 |
| free2 | 4 | done | 51.92 | 2.3 | 120.1 | 3.96, 0.575, 10 | 0.19 | 2 | 61.4 (57.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 233.0, mean grew 1.150, share 0.00, counted 120.1 (outside 109.2 MPa) | Fixed 1, case 1: 233 MPa, times 1.15, share 0; Fixed 1, case 2: 35.55 MPa, times 1.01, share 1 |
| free2 | 4 (finer mesh) | done | 51.92 | 2.31 | 119.7 | 3.99, 0.215, 10 | 0.18 | 1 | 87.0 (84.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 313.9, mean grew 1.150, share 0.00, counted 119.7 (outside 108.9 MPa) | Fixed 1, case 1: 313.9 MPa, times 1.15, share 0; Fixed 1, case 2: 35.59 MPa, times 1.01, share 1 |
| free2 | 5 | done | 47.15 | 2.34 | 117.9 | 4, -0.196, 10 | 0.11 | 2 | 61.0 (56.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 233.3, mean grew 1.214, share 0.00, counted 117.9 (outside 107.2 MPa) | Fixed 1, case 1: 233.3 MPa, times 1.21, share 0; Fixed 1, case 2: 35.88 MPa, times 1.01, share 1 |
| free2 | 5 (finer mesh) | done | 47.15 | 2.35 | 117.4 | 4, -0.0777, 10 | 0.2 | 1 | 83.4 (80.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 305.0, mean grew 1.214, share 0.00, counted 117.4 (outside 106.7 MPa) | Fixed 1, case 1: 305 MPa, times 1.21, share 0; Fixed 1, case 2: 35.93 MPa, times 1.01, share 1 |
| free2 | 9 | done | 47.05 | 2.34 | 117.9 | 4, -0.194, 10 | 0.12 | 2 | 73.9 (71.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 234.6, mean grew 1.215, share 0.00, counted 117.9 (outside 107.2 MPa) | Fixed 1, case 1: 234.6 MPa, times 1.21, share 0; Fixed 1, case 2: 35.91 MPa, times 1.01, share 1 |
| free2 | 9 (finer mesh) | done | 47.05 | 2.38 | 116.2 | 4, 0.0747, 10 | 0.24 | 1 | 77.0 (74.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 309.6, mean grew 1.215, share 0.00, counted 116.2 (outside 105.6 MPa) | Fixed 1, case 1: 309.6 MPa, times 1.21, share 0; Fixed 1, case 2: 36 MPa, times 1.01, share 1 |
| mill2 | 1 | done | 72.41 | 2.4 | 115 | 4, 0.199, 0 | 0.24 | 2 | 41.1 (39) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 219.7, mean grew 1.236, share 0.00, counted 115.0 (outside 104.5 MPa) | Fixed 1, case 1: 219.7 MPa, times 1.24, share 0; Fixed 1, case 2: 36.46 MPa, times 1.01, share 1 |
| mill2 | 1 (finer mesh) | done | 72.41 | 2.41 | 114.7 | 3.97, 0.478, 0 | 0.23 | 1 | 67.4 (65.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 264.4, mean grew 1.236, share 0.00, counted 114.7 (outside 104.3 MPa) | Fixed 1, case 1: 264.4 MPa, times 1.24, share 0; Fixed 1, case 2: 36.77 MPa, times 1.01, share 1 |
| mill2 | 2 | done | 61.61 | 2.35 | 117.5 | 3.98, 0.398, 0 | 0.17 | 2 | 49.7 (46.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 224.2, mean grew 1.206, share 0.00, counted 117.5 (outside 106.8 MPa) | Fixed 1, case 1: 224.2 MPa, times 1.21, share 0; Fixed 1, case 2: 36.57 MPa, times 1.01, share 1 |
| mill2 | 2 (finer mesh) | done | 61.61 | 2.35 | 117.3 | 3.95, 0.626, 0 | 0.37 | 1 | 68.5 (66.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 285.2, mean grew 1.206, share 0.00, counted 117.3 (outside 106.6 MPa) | Fixed 1, case 1: 285.2 MPa, times 1.21, share 0; Fixed 1, case 2: 36.76 MPa, times 1.01, share 1 |
| mill2 | 3 | done | 52.4 | 2.31 | 119.4 | 3.96, 0.596, 0 | 0.21 | 2 | 49.3 (46.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 232.6, mean grew 1.237, share 0.00, counted 119.4 (outside 108.6 MPa) | Fixed 1, case 1: 232.6 MPa, times 1.24, share 0; Fixed 1, case 2: 35.56 MPa, times 1.01, share 1 |
| mill2 | 3 (finer mesh) | done | 52.4 | 2.29 | 120.7 | 3.93, 0.76, 0 | 0.24 | 1 | 67.3 (65.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 291.6, mean grew 1.237, share 0.00, counted 120.7 (outside 109.7 MPa) | Fixed 1, case 1: 291.6 MPa, times 1.24, share 0; Fixed 1, case 2: 35.63 MPa, times 1.01, share 1 |
| mill2 | 4 | done | 49.88 | 2.31 | 119.7 | 4, -0.192, 10 | 0.26 | 2 | 55.1 (51.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 244.0, mean grew 1.207, share 0.00, counted 119.7 (outside 108.8 MPa) | Fixed 1, case 1: 244 MPa, times 1.21, share 0; Fixed 1, case 2: 35.59 MPa, times 1.01, share 1 |
| mill2 | 4 (finer mesh) | done | 49.88 | 2.29 | 120.6 | 4, -0.0734, 10 | 0.24 | 1 | 69.8 (67.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 309.9, mean grew 1.207, share 0.00, counted 120.6 (outside 109.7 MPa) | Fixed 1, case 1: 309.9 MPa, times 1.21, share 0; Fixed 1, case 2: 36.09 MPa, times 1.01, share 1 |
| mill2 | 6 | done | 47.34 | 2.33 | 118.4 | 3.98, -0.386, 0 | 0.25 | 2 | 59.1 (55.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 238.0, mean grew 1.216, share 0.00, counted 118.4 (outside 107.7 MPa) | Fixed 1, case 1: 238 MPa, times 1.22, share 0; Fixed 1, case 2: 35.53 MPa, times 1.01, share 1 |
| mill2 | 6 (finer mesh) | done | 47.34 | 2.32 | 118.8 | 3.97, -0.51, 0 | 0.23 | 1 | 75.4 (73.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 321.1, mean grew 1.216, share 0.00, counted 118.8 (outside 108.0 MPa) | Fixed 1, case 1: 321.1 MPa, times 1.22, share 0; Fixed 1, case 2: 35.57 MPa, times 1.01, share 1 |
| mill2 | 7 | done | 46.2 | 2.34 | 118.1 | 4, 0.191, 10 | 0.2 | 2 | 54.1 (51) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 229.7, mean grew 1.199, share 0.00, counted 118.1 (outside 107.3 MPa) | Fixed 1, case 1: 229.7 MPa, times 1.2, share 0; Fixed 1, case 2: 35.58 MPa, times 1.01, share 1 |
| mill2 | 7 (finer mesh) | done | 46.2 | 2.35 | 117.6 | 3.98, 0.424, 10 | 0.29 | 1 | 72.7 (70.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 294.2, mean grew 1.199, share 0.00, counted 117.6 (outside 106.9 MPa) | Fixed 1, case 1: 294.2 MPa, times 1.2, share 0; Fixed 1, case 2: 35.49 MPa, times 1.01, share 1 |
| mill2 | 7 | done | 46.17 | 2.36 | 117 | 3.96, 0.596, 0 | 0.25 | 2 | 64.2 (61.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 226.0, mean grew 1.206, share 0.00, counted 117.0 (outside 106.4 MPa) | Fixed 1, case 1: 226 MPa, times 1.21, share 0; Fixed 1, case 2: 35.62 MPa, times 1.02, share 1 |
| mill2 | 7 (finer mesh) | done | 46.17 | 2.31 | 119.3 | 3.99, 0.241, 0 | 0.29 | 1 | 47.4 (45.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 297.0, mean grew 1.206, share 0.00, counted 119.3 (outside 108.5 MPa) | Fixed 1, case 1: 297 MPa, times 1.21, share 0; Fixed 1, case 2: 35.68 MPa, times 1.02, share 1 |
| free3 | 1 | done | 52.86 | 2.92 | 94.67 | 4, -0.194, 10 | 0.17 | 2 | 47.7 (44.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 198.9, mean grew 1.182, share 0.00, counted 94.7 (outside 86.1 MPa) | Fixed 1, case 1: 198.9 MPa, times 1.18, share 0; Fixed 1, case 2: 37 MPa, times 1.01, share 1 |
| free3 | 3 | done | 48.73 | 2.52 | 109.5 | 3.96, -0.594, 0 | 0.15 | 2 | 64.5 (58.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 217.5, mean grew 1.186, share 0.00, counted 109.5 (outside 99.5 MPa) | Fixed 1, case 1: 217.5 MPa, times 1.19, share 0; Fixed 1, case 2: 35.32 MPa, times 1.01, share 1 |
| free3 | 4 | done | 43.05 | 2.54 | 108.9 | 3.96, 0.583, 0 | 0.076 | 2 | 56.5 (51.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 221.1, mean grew 1.187, share 0.00, counted 108.9 (outside 99.0 MPa) | Fixed 1, case 1: 221.1 MPa, times 1.19, share 0; Fixed 1, case 2: 35.29 MPa, times 1.01, share 1 |
| free3 | 6 | done | 39.14 | 2.13 | 129.4 | 4, -0.2, 0 | 0.14 | 2 | 44.6 (40.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 198.3, mean grew 1.193, share 0.00, counted 129.4 (outside 117.7 MPa) | Fixed 1, case 1: 198.3 MPa, times 1.19, share 0; Fixed 1, case 2: 38.13 MPa, times 1.01, share 1 |
| free3 | 6 (finer mesh) | done | 39.14 | 1.68 | 164.7 | 3.96, 0.584, 0 | 0.34 | 1 | 32.3 (30) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 200.8, mean grew 1.193, share 0.00, counted 164.7 (outside 149.7 MPa) | Fixed 1, case 1: 200.8 MPa, times 1.19, share 0; Fixed 1, case 2: 38.16 MPa, times 1.01, share 1 |
| print2 | 1 | done | 55.02 | 2.59 | 106.4 | 4, -0.199, 10 | 0.2 | 2 | 38.9 (36) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 228.3, mean grew 1.214, share 0.00, counted 106.4 (outside 96.8 MPa) | Fixed 1, case 1: 228.3 MPa, times 1.21, share 0; Fixed 1, case 2: 36.89 MPa, times 1.01, share 1 |
| print2 | 2 | done | 46.67 | 2.3 | 120.2 | 3.96, 0.584, 10 | 0.24 | 2 | 45.6 (41.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 228.3, mean grew 1.255, share 0.00, counted 120.2 (outside 109.3 MPa) | Fixed 1, case 1: 228.3 MPa, times 1.26, share 0; Fixed 1, case 2: 41.9 MPa, times 1.02, share 1 |
| print2 | 2 (finer mesh) | done | 46.67 | 2.3 | 120.1 | 4, 0.109, 10 | 0.42 | 1 | 35.1 (32.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 270.5, mean grew 1.255, share 0.00, counted 120.1 (outside 109.2 MPa) | Fixed 1, case 1: 270.5 MPa, times 1.26, share 0; Fixed 1, case 2: 42.95 MPa, times 1.02, share 1 |
| print2 | 3 | done | 39.61 | 1.57 | 175.3 | 4, -0.194, 10 | 0.063 | 2 | 46.1 (42.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 238.9, mean grew 1.275, share 0.00, counted 175.3 (outside 159.3 MPa) | Fixed 1, case 1: 238.9 MPa, times 1.28, share 0; Fixed 1, case 2: 43.31 MPa, times 1.02, share 1 |
| print2 | 4 | done | 44.22 | 2.27 | 121.6 | 4, -0.199, 10 | 0.29 | 2 | 44.2 (40.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 247.4, mean grew 1.230, share 0.00, counted 121.6 (outside 110.6 MPa) | Fixed 1, case 1: 247.4 MPa, times 1.23, share 0; Fixed 1, case 2: 41.52 MPa, times 1.01, share 1 |
| print2 | 4 (finer mesh) | done | 44.22 | 2.06 | 134.2 | 3.88, -0.984, 10 | 0.28 | 1 | 36.6 (34.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 236.9, mean grew 1.230, share 0.00, counted 134.2 (outside 122.0 MPa) | Fixed 1, case 1: 236.9 MPa, times 1.23, share 0; Fixed 1, case 2: 41.46 MPa, times 1.01, share 1 |
| print2 | 4 (finer mesh) | done | 44.22 | 2.04 | 135.3 | 4, -0.199, 10 | 0.22 | 1 | 41.9 (39.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 232.1, mean grew 1.230, share 0.00, counted 135.3 (outside 123.0 MPa) | Fixed 1, case 1: 232.1 MPa, times 1.23, share 0; Fixed 1, case 2: 41.42 MPa, times 1.01, share 1 |
| print2 | 4 | done | 44.15 | 1.94 | 142.2 | 3.96, -0.586, 10 | 0.25 | 2 | 85.4 (82.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 245.0, mean grew 1.154, share 0.00, counted 142.2 (outside 129.3 MPa) | Fixed 1, case 1: 245 MPa, times 1.15, share 0; Fixed 1, case 2: 41.48 MPa, times 1.02, share 1 |
| mill3 | 1 | done | 72.41 | 2.4 | 115 | 4, 0.199, 0 | 0.24 | 2 | 44.3 (40.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 219.7, mean grew 1.236, share 0.00, counted 115.0 (outside 104.5 MPa) | Fixed 1, case 1: 219.7 MPa, times 1.24, share 0; Fixed 1, case 2: 36.46 MPa, times 1.01, share 1 |
| mill3 | 1 (finer mesh) | done | 72.41 | 2.4 | 114.8 | 4, 0.137, 10 | 0.21 | 1 | 67.0 (64.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 236.2, mean grew 1.236, share 0.00, counted 114.8 (outside 104.4 MPa) | Fixed 1, case 1: 236.2 MPa, times 1.24, share 0; Fixed 1, case 2: 36.87 MPa, times 1.01, share 1 |
| mill3 | 2 | done | 61.61 | 2.35 | 117.5 | 3.98, 0.398, 0 | 0.17 | 2 | 48.0 (42.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 224.2, mean grew 1.206, share 0.00, counted 117.5 (outside 106.8 MPa) | Fixed 1, case 1: 224.2 MPa, times 1.21, share 0; Fixed 1, case 2: 36.57 MPa, times 1.01, share 1 |
| mill3 | 2 (finer mesh) | done | 61.61 | 2.37 | 116.7 | 3.97, 0.451, 10 | 0.26 | 1 | 65.2 (61.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 243.8, mean grew 1.206, share 0.00, counted 116.7 (outside 106.1 MPa) | Fixed 1, case 1: 243.8 MPa, times 1.21, share 0; Fixed 1, case 2: 36.81 MPa, times 1.01, share 1 |
| mill3 | 3 | done | 52.4 | 2.31 | 119.4 | 3.96, 0.596, 0 | 0.21 | 2 | 50.7 (44.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 232.6, mean grew 1.237, share 0.00, counted 119.4 (outside 108.6 MPa) | Fixed 1, case 1: 232.6 MPa, times 1.24, share 0; Fixed 1, case 2: 35.56 MPa, times 1.01, share 1 |
| mill3 | 3 (finer mesh) | done | 52.4 | 2.32 | 119.1 | 3.93, -0.726, 0 | 0.3 | 1 | 70.9 (67) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 254.1, mean grew 1.237, share 0.00, counted 119.1 (outside 108.2 MPa) | Fixed 1, case 1: 254.1 MPa, times 1.24, share 0; Fixed 1, case 2: 35.57 MPa, times 1.01, share 1 |
| mill3 | 4 | done | 49.88 | 2.31 | 119.7 | 4, -0.192, 10 | 0.26 | 2 | 55.0 (49.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 244.0, mean grew 1.207, share 0.00, counted 119.7 (outside 108.8 MPa) | Fixed 1, case 1: 244 MPa, times 1.21, share 0; Fixed 1, case 2: 35.59 MPa, times 1.01, share 1 |
| mill3 | 4 (finer mesh) | done | 49.88 | 2.3 | 119.9 | 3.88, 0.984, 10 | 0.36 | 1 | 66.7 (63) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 255.9, mean grew 1.207, share 0.00, counted 119.9 (outside 109.0 MPa) | Fixed 1, case 1: 255.9 MPa, times 1.21, share 0; Fixed 1, case 2: 36.27 MPa, times 1.01, share 1 |
| mill3 | 5 | done | 45.39 | 2.34 | 118.1 | 4, -0.198, 10 | 0.27 | 2 | 59.4 (53.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 231.6, mean grew 1.179, share 0.00, counted 118.1 (outside 107.3 MPa) | Fixed 1, case 1: 231.6 MPa, times 1.18, share 0; Fixed 1, case 2: 36.05 MPa, times 1.01, share 1 |
| mill3 | 5 (finer mesh) | done | 45.39 | 2.33 | 118.6 | 4, -0.137, 0 | 0.16 | 1 | 66.1 (62.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 252.4, mean grew 1.179, share 0.00, counted 118.6 (outside 107.8 MPa) | Fixed 1, case 1: 252.4 MPa, times 1.18, share 0; Fixed 1, case 2: 36.06 MPa, times 1.01, share 1 |
| mill3 | 7 | done | 38.96 | 1.23 | 223.8 | 10, -9.55, 0 | 1 | 2 | 63.0 (52.7) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 42.17 MPa, times 1.02, share 0.99; Fixed 1, case 1: 260.7 MPa, times 1.27, share 0 |
| mill3 | 7 | done | 45.35 | 2.33 | 118.6 | 3.98, 0.398, 0 | 0.2 | 2 | 66.8 (62.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 220.7, mean grew 1.198, share 0.00, counted 118.6 (outside 107.8 MPa) | Fixed 1, case 1: 220.7 MPa, times 1.2, share 0; Fixed 1, case 2: 35.92 MPa, times 1.01, share 1 |
| mill3 | 7 (finer mesh) | done | 45.35 | 2.31 | 119.7 | 4, 0.121, 0 | 0.24 | 1 | 53.7 (50.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 280.7, mean grew 1.198, share 0.00, counted 119.7 (outside 108.9 MPa) | Fixed 1, case 1: 280.7 MPa, times 1.2, share 0; Fixed 1, case 2: 36.09 MPa, times 1.01, share 1 |
| free4 | 1 | done | 52.86 | 2.92 | 94.67 | 4, -0.194, 10 | 0.17 | 2 | 44.2 (37.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 198.9, mean grew 1.182, share 0.00, counted 94.7 (outside 86.1 MPa) | Fixed 1, case 1: 198.9 MPa, times 1.18, share 0; Fixed 1, case 2: 37 MPa, times 1.01, share 1 |
| free4 | 3 | done | 48.73 | 2.52 | 109.5 | 3.96, -0.594, 0 | 0.35 | 2 | 62.7 (52.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 217.5, mean grew 1.186, share 0.00, counted 109.5 (outside 99.5 MPa) | Fixed 1, case 1: 217.5 MPa, times 1.19, share 0; Fixed 1, case 2: 35.32 MPa, times 1.01, share 1 |
| free4 | 3 (finer mesh) | done | 48.73 | 2.47 | 111.8 | 4, -0.129, 0 | 0.22 | 1 | 45.1 (39.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 247.9, mean grew 1.186, share 0.00, counted 111.8 (outside 101.7 MPa) | Fixed 1, case 1: 247.9 MPa, times 1.19, share 0; Fixed 1, case 2: 35.24 MPa, times 1.01, share 1 |
| free4 | 3 (finer mesh) | done | 48.73 | 2.5 | 110.5 | 3.98, -0.395, 10 | 0.39 | 1 | 55.3 (49.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 242.0, mean grew 1.186, share 0.00, counted 110.5 (outside 100.4 MPa) | Fixed 1, case 1: 242 MPa, times 1.19, share 0; Fixed 1, case 2: 35.27 MPa, times 1.01, share 1 |
| free4 | 4 | done | 43.05 | 1.77 | 156.3 | -0.232, -11.2, 10.7 | 1 | 2 | 64.8 (54.6) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.29 MPa, times 1.01, share 1; Fixed 1, case 1: 221.1 MPa, times 1.19, share 0 |
| free4 | 5 | done | 46.37 | 2.57 | 107.4 | 4, 0.199, 10 | 0.3 | 2 | 56.9 (48.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 223.7, mean grew 1.173, share 0.00, counted 107.4 (outside 97.6 MPa) | Fixed 1, case 1: 223.7 MPa, times 1.17, share 0; Fixed 1, case 2: 34.9 MPa, times 1.01, share 1 |
| free4 | 5 (finer mesh) | done | 46.37 | 2.55 | 108.2 | 4, 0.135, 10 | 0.45 | 1 | 40.1 (34.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 234.2, mean grew 1.173, share 0.00, counted 108.2 (outside 98.3 MPa) | Fixed 1, case 1: 234.2 MPa, times 1.17, share 0; Fixed 1, case 2: 34.99 MPa, times 1.01, share 1 |
| free4 | 5 (finer mesh) | done | 46.37 | 2.56 | 108 | 4, -0.162, 10 | 0.26 | 1 | 48.2 (42.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 252.2, mean grew 1.173, share 0.00, counted 108.0 (outside 98.2 MPa) | Fixed 1, case 1: 252.2 MPa, times 1.17, share 0; Fixed 1, case 2: 35.01 MPa, times 1.01, share 1 |
| free4 | 6 | done | 45.16 | 1.74 | 158.8 | 0.0235, -11.1, 10.8 | 1 | 2 | 53.7 (45) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.05 MPa, times 1.01, share 1; Fixed 1, case 1: 213.8 MPa, times 1.17, share 0 |
| free4 | 7 | done | 45.95 | 2.55 | 108.3 | 4, 0.196, 10 | 0.32 | 2 | 56.7 (47.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 219.9, mean grew 1.211, share 0.00, counted 108.3 (outside 98.4 MPa) | Fixed 1, case 1: 219.9 MPa, times 1.21, share 0; Fixed 1, case 2: 34.92 MPa, times 1.01, share 1 |
| free4 | 7 (finer mesh) | done | 45.95 | 2.54 | 108.8 | 3.81, -1.23, 10 | 0.26 | 1 | 37.8 (33.2) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 227.5, mean grew 1.211, share 0.00, counted 108.8 (outside 98.9 MPa) | Fixed 1, case 1: 227.5 MPa, times 1.21, share 0; Fixed 1, case 2: 34.97 MPa, times 1.01, share 1 |
| free4 | 7 (finer mesh) | done | 45.95 | 2.56 | 108 | 4, -0.155, 10 | 0.27 | 1 | 45.4 (40.7) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 260.2, mean grew 1.211, share 0.00, counted 108.0 (outside 98.2 MPa) | Fixed 1, case 1: 260.2 MPa, times 1.21, share 0; Fixed 1, case 2: 34.94 MPa, times 1.01, share 1 |
| free5 | 1 | done | 52.86 | 2.92 | 94.67 | 4, -0.194, 10 | 0.17 | 2 | 51.2 (40.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 198.9, mean grew 1.182, share 0.00, counted 94.7 (outside 86.1 MPa) | Fixed 1, case 1: 198.9 MPa, times 1.18, share 0; Fixed 1, case 2: 37 MPa, times 1.01, share 1 |
| free5 | 3 | done | 48.73 | 2.52 | 109.5 | 3.96, -0.594, 0 | 0.35 | 2 | 81.7 (55.1) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 217.5, mean grew 1.186, share 0.00, counted 109.5 (outside 99.5 MPa) | Fixed 1, case 1: 217.5 MPa, times 1.19, share 0; Fixed 1, case 2: 35.32 MPa, times 1.01, share 1 |
| free5 | 4 | done | 43.05 | 1.77 | 156.3 | -0.232, -11.2, 10.7 | 1 | 2 | 70.7 (57.6) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.29 MPa, times 1.01, share 1; Fixed 1, case 1: 221.1 MPa, times 1.19, share 0 |
| free5 | 5 | done | 46.37 | 2.57 | 107.4 | 4, 0.199, 10 | 0.3 | 2 | 71.2 (50) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 223.7, mean grew 1.173, share 0.00, counted 107.4 (outside 97.6 MPa) | Fixed 1, case 1: 223.7 MPa, times 1.17, share 0; Fixed 1, case 2: 34.9 MPa, times 1.01, share 1 |
| free5 | 5 (finer mesh) | done | 46.37 | 2.56 | 107.9 | 4, -0.134, 10 | 0.43 | 1 | 47.8 (40.8) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 241.4, mean grew 1.173, share 0.00, counted 107.9 (outside 98.1 MPa) | Fixed 1, case 1: 241.4 MPa, times 1.17, share 0; Fixed 1, case 2: 34.83 MPa, times 1.01, share 1 |
| free5 | 7 | done | 39.14 | 2 | 138.3 | 19.8, 6.55, 3.72 | 0.14 | 2 | 51.2 (39.6) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 38.13 MPa, times 1.01, share 1; Fixed 1, case 1: 198.3 MPa, times 1.19, share 0 |
| free5 | 8 | done | 40.52 | 2.31 | 119.2 | 18.4, 13.7, 0.0593 | 0.31 | 2 | 54.4 (43.3) | Aside: OUTSIDE the rims | Fixed 1, case 2: 37.14 MPa, times 1.01, share 1; Fixed 1, case 1: 207.2 MPa, times 1.18, share 0 |
| free6 | 1 | done | 44.14 | 2.29 | 120.5 | 0.156, -11, -0.406 | 1 | 2 | 182.3 (50.7) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.27 MPa, times 1.01, share 1; Fixed 1, case 1: 217 MPa, times 1.24, share 0 |
| free6 | 1 (finer mesh) | done | 44.14 | 1.87 | 147.9 | 0.173, -11.1, -0.229 | 1 | 1 | 154.3 (107) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.33 MPa, times 1.01, share 1; Fixed 1, case 1: 261.3 MPa, times 1.24, share 0 |
| free6 | 2 | done | 46.8 | 2.53 | 109.1 | 0.507, -11.2, -0.551 | 1 | 2 | 178.7 (46.3) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.05 MPa, times 1.01, share 1; Fixed 1, case 1: 221.9 MPa, times 1.2, share 0 |
| free6 | 2 (finer mesh) | done | 46.8 | 1.91 | 144.2 | 0.507, -11.2, -0.551 | 1 | 1 | 164.7 (110) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.09 MPa, times 1.01, share 1; Fixed 1, case 1: 265.5 MPa, times 1.2, share 0 |
| free6 | 3 | done | 48.92 | 2.52 | 109.6 | 4, 0.196, 10 | 0.28 | 2 | 231.0 (50.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 220.3, mean grew 1.200, share 0.00, counted 109.6 (outside 99.7 MPa) | Fixed 1, case 1: 220.3 MPa, times 1.2, share 0; Fixed 1, case 2: 35.07 MPa, times 1.01, share 1 |
| free6 | 4 | done | 47.96 | 2.49 | 110.6 | -1.52, -10, 9.72 | 1 | 2 | 163.3 (49.1) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.11 MPa, times 1.01, share 1; Fixed 1, case 1: 221.5 MPa, times 1.3, share 0 |
| free6 | 4 (finer mesh) | done | 47.96 | 1.24 | 222.1 | -1.34, -10, 9.95 | 1 | 1 | 121.9 (90.7) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.15 MPa, times 1.01, share 1; Fixed 1, case 1: 269.3 MPa, times 1.3, share 0 |
| free6 | 5 | done | 43.35 | 2.54 | 108.6 | -0.157, 11.1, -0.332 | 1 | 2 | 185.9 (60.7) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.47 MPa, times 1.01, share 1; Fixed 1, case 1: 209.9 MPa, times 1.21, share 0 |
| free6 | 5 (finer mesh) | done | 43.35 | 2.12 | 130.1 | -0.157, 11.1, -0.332 | 1 | 1 | 166.8 (113) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.55 MPa, times 1.01, share 1; Fixed 1, case 1: 267.7 MPa, times 1.21, share 0 |
| free6 | 5 (finer mesh) | done | 43.35 | 2.12 | 130.2 | -0.711, -11.2, 9.97 | 1 | 1 | 187.6 (137) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 35.5 MPa, times 1.01, share 1; Fixed 1, case 1: 222.5 MPa, times 1.21, share 0 |
| free6 | 6 | done | 36.89 | 1.15 | 240.1 | 18.5, -11.5, -3.42 | 1 | 1 | 38.6 (17.8) | Load Case 1: OUTSIDE the rims | Fixed 1, case 1: 144.3 MPa, times 0, share 1; Fixed 1, case 2: 43.17 MPa, times 0, share 1 |
| print3 | 1 | done | 48.85 | 2.69 | 102.6 | 4, 0.197, 0 | 0.33 | 2 | 344.8 (43.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 210.4, mean grew 1.253, share 0.00, counted 102.6 (outside 93.4 MPa) | Fixed 1, case 1: 210.4 MPa, times 1.25, share 0; Fixed 1, case 2: 36.69 MPa, times 1.01, share 1 |
| print3 | 1 (finer mesh) | done | 48.85 | 1.8 | 153.2 | -1.91, -10, 0.0418 | 1 | 1 | 243.9 (88.5) | Load Case 1: OUTSIDE the rims | Fixed 1, case 2: 36.78 MPa, times 1.01, share 1; Fixed 1, case 1: 251.2 MPa, times 1.25, share 0 |
| pair | 1 | done | 39.03 | 1.69 | 163.6 | 4, 0.2, 10 | 0.11 | 2 | 54.0 (50.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 258.3, mean grew 1.232, share 0.00, counted 163.6 (outside 148.8 MPa) | Fixed 1, case 1: 258.3 MPa, times 1.23, share 0; Fixed 1, case 2: 41.97 MPa, times 1.02, share 0.97 |
| pair | 2 | done | 45.05 | 2.1 | 131.5 | 4, 0.199, 10 | 0.097 | 2 | 54.1 (50.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 247.7, mean grew 1.252, share 0.00, counted 131.5 (outside 119.6 MPa) | Fixed 1, case 1: 247.7 MPa, times 1.25, share 0; Fixed 1, case 2: 41.18 MPa, times 1.02, share 0.99 |
| pair | 2 (finer mesh) | done | 45.05 | 2.1 | 131.7 | 3.99, -0.226, 10 | 0.21 | 1 | 57.9 (55.6) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 350.4, mean grew 1.252, share 0.00, counted 131.7 (outside 119.8 MPa) | Fixed 1, case 1: 350.4 MPa, times 1.25, share 0; Fixed 1, case 2: 41.26 MPa, times 1.02, share 0.99 |
| pair | 2 | done | 44.94 | 2.08 | 132.6 | 3.98, -0.398, 0 | 0.29 | 2 | 90.6 (87.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 246.8, mean grew 1.237, share 0.00, counted 132.6 (outside 120.5 MPa) | Fixed 1, case 1: 246.8 MPa, times 1.24, share 0; Fixed 1, case 2: 41.07 MPa, times 1.02, share 0.98 |
| pair | 3 | done | 46.32 | 2.26 | 122 | 4, -0.194, 10 | 0.29 | 2 | 46.2 (42.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 238.8, mean grew 1.242, share 0.00, counted 122.0 (outside 110.9 MPa) | Fixed 1, case 1: 238.8 MPa, times 1.24, share 0; Fixed 1, case 2: 42.15 MPa, times 1.01, share 1 |
| pair | 3 (finer mesh) | done | 46.32 | 2.29 | 120.3 | 4, -0.0753, 10 | 0.23 | 1 | 37.2 (34.9) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 326.9, mean grew 1.242, share 0.00, counted 120.3 (outside 109.3 MPa) | Fixed 1, case 1: 326.9 MPa, times 1.24, share 0; Fixed 1, case 2: 42.76 MPa, times 1.01, share 1 |
| pair | 3 | done | 46.2 | 2.33 | 118.5 | 4, 0.195, 10 | 0.0056 | 2 | 111.5 (107) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 233.3, mean grew 1.264, share 0.00, counted 118.5 (outside 107.8 MPa) | Fixed 1, case 1: 233.3 MPa, times 1.26, share 0; Fixed 1, case 2: 26.94 MPa, times 1.01, share 1; Fixed 1, case 2: 42.24 MPa, times 1.02, share 0.95 |
| gravity | 1 | done | 38.24 | 1.15 | 240.8 | 4, 0.193, 10 | 0.24 | 2 | 66.3 (62.5) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 256.8, mean grew 1.242, share 0.00, counted 240.8 (outside 218.9 MPa) | Fixed 1, case 1: 256.8 MPa, times 1.24, share 0; Fixed 1, case 3: 9.451 MPa, times 1.24, share 0; Fixed 1, case 2: 42.55 MPa, times 1.02, share 1 |
| gravity | 2 | done | 50.31 | 2.41 | 114.6 | 4, -0.195, 0 | 0.19 | 2 | 66.5 (63.3) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 229.4, mean grew 1.173, share 0.00, counted 114.6 (outside 104.2 MPa) | Fixed 1, case 1: 229.4 MPa, times 1.17, share 0; Fixed 1, case 3: 11.22 MPa, times 1.18, share 0; Fixed 1, case 2: 35.46 MPa, times 1, share 1 |
| gravity | 2 (finer mesh) | done | 50.31 | 2.37 | 116.6 | 4, -0.0822, 0 | 0.38 | 1 | 101.7 (99.4) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 292.6, mean grew 1.173, share 0.00, counted 116.6 (outside 106.0 MPa) | Fixed 1, case 1: 292.6 MPa, times 1.17, share 0; Fixed 1, case 3: 14.3 MPa, times 1.18, share 0; Fixed 1, case 2: 35.52 MPa, times 1, share 1 |
| gravity | 2 | done | 50.15 | 2.42 | 114 | 3.76, 1.37, 10 | 0.2 | 2 | 88.4 (86) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 219.5, mean grew 1.218, share 0.00, counted 114.0 (outside 103.6 MPa) | Fixed 1, case 1: 219.5 MPa, times 1.22, share 0; Fixed 1, case 3: 10.74 MPa, times 1.22, share 0; Fixed 1, case 2: 35.51 MPa, times 1, share 1 |
| gravity | 2 (finer mesh) | done | 50.15 | 2.39 | 115.3 | 3.87, 1.01, 10 | 0.16 | 1 | 117.3 (115) | Load Case 1: RIM AT ITS CAP: Fixed 1, peak 284.0, mean grew 1.218, share 0.00, counted 115.3 (outside 104.8 MPa) | Fixed 1, case 1: 284 MPa, times 1.22, share 0; Fixed 1, case 3: 13.87 MPa, times 1.22, share 0; Fixed 1, case 2: 35.54 MPa, times 1, share 1 |
| bracket | 1 | done | 469.6 | 1.1 | 825.5 | 21.2, 16.3, 0 | 0.26 | 2 | 180.8 (172) | Up: RIM AT ITS CAP: Fixed 1, peak 1689.8, mean grew 1.206, share 0.00, counted 825.5 (outside 750.4 MPa) | Fixed 1, case 1: 1690 MPa, times 1.21, share 0; Fixed 1, case 1: 1653 MPa, times 1.18, share 0; Fixed 1, case 2: 1137 MPa, times 1.16, share 0 |
| bracket | 1 (finer mesh) | done | 469.6 | 1.11 | 818.9 | 21, 14.8, 0 | 0.26 | 1 | 179.9 (174) | Up: RIM AT ITS CAP: Fixed 1, peak 2250.3, mean grew 1.206, share 0.00, counted 818.9 (outside 744.4 MPa) | Fixed 1, case 1: 2250 MPa, times 1.21, share 0; Fixed 1, case 2: 1486 MPa, times 1.19, share 0; Fixed 1, case 4: 492.4 MPa, times 1.18, share 0 |
| bracket | 2 | done | 400 | 0.899 | 1013 | 20.7, 13.8, 0 | 0.22 | 2 | 185.1 (176) | Up: RIM AT ITS CAP: Fixed 1, peak 2015.7, mean grew 1.185, share 0.00, counted 1012.7 (outside 920.7 MPa) | Fixed 1, case 1: 2016 MPa, times 1.19, share 0; Fixed 1, case 2: 1390 MPa, times 1.18, share 0; Fixed 1, case 1: 1898 MPa, times 1.17, share 0 |
| bracket | 3 | done | 440.7 | 0.915 | 994.4 | 20.8, 14.1, 0 | 0.19 | 2 | 165.1 (157) | Up: RIM AT ITS CAP: Fixed 1, peak 1901.0, mean grew 1.152, share 0.00, counted 994.4 (outside 904.0 MPa) | Fixed 1, case 1: 1897 MPa, times 1.16, share 0; Fixed 1, case 1: 1901 MPa, times 1.15, share 0; Fixed 1, case 2: 1297 MPa, times 1.15, share 0 |
| bracket | 3 | done | 469.9 | 1.11 | 823 | 21.2, 15.8, 0 | 0.3 | 2 | 734.1 (709) | Up: RIM AT ITS CAP: Fixed 1, peak 1780.5, mean grew 1.232, share 0.00, counted 823.0 (outside 748.2 MPa) | Fixed 1, case 1: 1780 MPa, times 1.23, share 0; Fixed 1, case 2: 1123 MPa, times 1.22, share 0; Fixed 1, case 1: 1629 MPa, times 1.21, share 0 |
| bracket | 3 (finer mesh) | done | 469.9 | 1.11 | 823.2 | 21.1, 15.2, 0 | 0.29 | 1 | 557.9 (540) | Up: RIM AT ITS CAP: Fixed 1, peak 2290.7, mean grew 1.232, share 0.00, counted 823.2 (outside 748.4 MPa) | Fixed 1, case 1: 2291 MPa, times 1.23, share 0; Fixed 1, case 1: 1991 MPa, times 1.21, share 0; Fixed 1, case 2: 1501 MPa, times 1.22, share 0 |
| bracket | 4 | done | 844.4 | 1.29 | 704.9 | 21.1, 15.2, 0 | 0.2 | 2 | 166.2 (158) | Up: RIM AT ITS CAP: Fixed 1, peak 1504.8, mean grew 1.237, share 0.00, counted 704.9 (outside 640.8 MPa) | Fixed 1, case 1: 1491 MPa, times 1.2, share 0; Fixed 1, case 2: 855.2 MPa, times 1.21, share 0; Fixed 1, case 1: 1505 MPa, times 1.24, share 0 |
| bracket | 4 (finer mesh) | done | 844.4 | 1.29 | 707.2 | 21.1, 15.2, 0 | 0.25 | 1 | 176.2 (171) | Up: RIM AT ITS CAP: Fixed 1, peak 2074.1, mean grew 1.198, share 0.00, counted 707.2 (outside 642.9 MPa) | Fixed 1, case 1: 2074 MPa, times 1.2, share 0; Fixed 1, case 2: 1180 MPa, times 1.21, share 0; Fixed 1, case 3: 953 MPa, times 1.16, share 0 |
| bracket | 5 | done | 718.7 | 0.906 | 1004 | 21.2, 16.3, 0 | 0.25 | 2 | 182.5 (174) | Up: RIM AT ITS CAP: Fixed 1, peak 1733.8, mean grew 1.115, share 0.00, counted 1003.9 (outside 912.7 MPa) | Fixed 1, case 1: 1720 MPa, times 1.2, share 0; Fixed 1, case 3: 769.8 MPa, times 1.19, share 0; Fixed 1, case 4: 296.3 MPa, times 1.1, share 0.029 |
| bracket | 6 | done | 793.3 | 1.11 | 819.3 | 21.2, 15.7, 0 | 0.24 | 2 | 172.8 (165) | Up: RIM AT ITS CAP: Fixed 1, peak 1795.6, mean grew 1.242, share 0.00, counted 819.3 (outside 744.8 MPa) | Fixed 1, case 1: 1697 MPa, times 1.19, share 0; Fixed 1, case 1: 1796 MPa, times 1.24, share 0; Fixed 1, case 2: 1049 MPa, times 1.22, share 0 |
| bracket | 6 (finer mesh) | cancelled: Cancelled. | - | - | - |  | - | 1 | 20.3 (-) | - | none looked at |

## Editable forms

- `generative form cut, Outcome 1: As an editable form: safety factor 2.37, 46.74 g.`
- `generative form mill, Outcome 1: As an editable form: safety factor 2.31, 52.36 g.`
- `generative form cut, Outcome 1: As an editable form: safety factor 2.37, 45.2 g.`
- `generative form print, Outcome 1: As an editable form: safety factor 1.94, 44.15 g. That is below the 2 that was asked: make it a little thicker, or take the solid body.`
- `generative form free, Outcome 1: As an editable form: safety factor 2.3, 54.42 g.`
- `generative form free, Outcome 1: As an editable form: safety factor 2.34, 47.05 g.`
- `generative form mill, Outcome 1: As an editable form: safety factor 2.31, 46.17 g.`
- `generative form free, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.`
- `generative form print, Outcome 1: As an editable form: safety factor 1.94, 44.15 g. That is below the 2 that was asked: take the solid body, or make the form a little thicker and check it again.`
- `generative form mill, Outcome 1: As an editable form: safety factor 2.31, 45.35 g.`
- `generative form free, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.`
- `generative form free, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.`
- `generative form pair, Outcome 1: As an editable form: safety factor 2.08, 44.94 g.`
- `generative form pair, Outcome 2: As an editable form: safety factor 2.33, 46.2 g.`
- `generative form gravity, Outcome 1: As an editable form: safety factor 2.39, 50.15 g.`

## Does it settle? The chosen body, saved by the run, on four ever finer meshes

Made afterwards from the saved design with the check of 1a299c96ead (a script outside the repository), elements 0.6 times as long each time in the setting and about half as long at the places that decide. Under each mesh: the edges within 1.5 mm of the highest stress OUTSIDE the held rims: (mm away, degrees between its faces, inside or outside corner, length, [face area, kind]).

- `LOOK cut Outcome 1: 46.84 g, safety in the run 2.352, 65 faces, cube 2.331 mm`
- `LOOK   mesh 1, Load Case 1: 27625 nodes, 30 s, safety 2.361, counted 116.91 MPa, at the edge of what Fixed 1 holds (there 252.5 MPa, grown 1.24 times); OUTSIDE the rims 106.28 MPa at [4.8849, -0.5473, 9.5532], elements 0.696 mm`
- `LOOK      [4.8849, -0.5473, 9.5532]: [(1.019, 90.0, 'outside', 0.518, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.022, 90.0, 'outside', 4.927, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.132, 90.0, 'outside', 2.259, [(1734.887, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 1, Aside: 27625 nodes, 30 s, safety 7.555, counted 36.533 MPa, at the edge of what Fixed 1 holds (there 36.53 MPa, grown 1.01 times); OUTSIDE the rims 36.188 MPa at [1.4302, -3.7356, 4.031], elements 0.7 mm`
- `LOOK      [1.4302, -3.7356, 4.031]: []`
- `LOOK   mesh 2, Load Case 1: 42729 nodes, 34 s, safety 2.35, counted 117.46 MPa, at the edge of what Fixed 1 holds (there 317.4 MPa, grown 1.24 times); OUTSIDE the rims 106.78 MPa (+0.5 %) at [4.9243, -0.3027, 9.6248], elements 0.448 mm`
- `LOOK      [4.9243, -0.3027, 9.6248]: [(1.006, 90.0, 'outside', 0.518, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.042, 90.0, 'outside', 2.259, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.051, 90.0, 'outside', 4.927, [(1734.887, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 2, Aside: 42729 nodes, 34 s, safety 7.343, counted 37.585 MPa, away from held edges; OUTSIDE the rims 37.585 MPa (+3.9 %) at [25.0, 5.0, 2.5], elements 3.22 mm`
- `LOOK      [25.0, 5.0, 2.5]: [(0.0, 90.0, 'inside', 10.0, [(10.592, 'Plane'), (12.858, 'Plane')]), (1.059, 32.9, 'outside', 10.0, [(8.592, 'Cylinder'), (10.592, 'Plane')]), (1.286, 26.0, 'outside', 10.0, [(12.858, 'Plane'), (19.274, 'Cylinder')])]`
- `LOOK   mesh 3, Load Case 1: 54772 nodes, 67 s, safety 2.359, counted 117.01 MPa, at the edge of what Fixed 1 holds (there 433 MPa, grown 1.24 times); OUTSIDE the rims 106.37 MPa (-0.4 %) at [4.9188, 0.3101, 9.6292], elements 0.334 mm`
- `LOOK      [4.9188, 0.3101, 9.6292]: [(1.0, 90.0, 'outside', 2.259, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.038, 90.0, 'outside', 0.518, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.314, 90.0, 'outside', 4.927, [(1734.887, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 3, Aside: 54772 nodes, 67 s, safety 7.546, counted 36.573 MPa, at the edge of what Fixed 1 holds (there 36.57 MPa, grown 1.01 times); OUTSIDE the rims 36.025 MPa (-4.1 %) at [1.5024, 3.7071, 2.6537], elements 0.599 mm`
- `LOOK      [1.5024, 3.7071, 2.6537]: []`
- `LOOK   mesh 4: no answer after 165 s: The mesh did not get finer where the stress is highest.`
- `LOOK done`
- `LOOK mill Outcome 1: 52.40 g, safety in the run 2.281, 1391 faces, cube 2.331 mm`
- `LOOK   mesh 1, Load Case 1: 42779 nodes, 55 s, safety 2.311, counted 119.44 MPa, at the edge of what Fixed 1 holds (there 232.6 MPa, grown 1.24 times); OUTSIDE the rims 108.58 MPa at [4.8813, 0.1142, 0.5489], elements 0.732 mm`
- `LOOK      [4.8813, 0.1142, 0.5489]: [(1.039, 90.0, 'outside', 25.133, [(529.943, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 1, Aside: 42779 nodes, 55 s, safety 7.725, counted 35.729 MPa, away from held edges; OUTSIDE the rims 35.729 MPa at [2.1785, -3.3547, 3.6068], elements 0.801 mm`
- `LOOK      [2.1785, -3.3547, 3.6068]: []`
- `LOOK   mesh 2, Load Case 1: 65207 nodes, 92 s, safety 2.287, counted 120.67 MPa, at the edge of what Fixed 1 holds (there 291.6 MPa, grown 1.24 times); OUTSIDE the rims 109.7 MPa (+1.0 %) at [4.8719, -0.1518, 9.5012], elements 0.686 mm`
- `LOOK      [4.8719, -0.1518, 9.5012]: [(1.007, 90.0, 'inside', 25.133, [(251.327, 'Cylinder'), (530.779, 'Plane')])]`
- `LOOK   mesh 2, Aside: 65207 nodes, 92 s, safety 7.739, counted 35.662 MPa, away from held edges; OUTSIDE the rims 35.662 MPa (-0.2 %) at [2.1934, -3.345, 4.1454], elements 0.43 mm`
- `LOOK      [2.1934, -3.345, 4.1454]: []`
- `LOOK   mesh 3, Load Case 1: 73547 nodes, 107 s, safety 2.33, counted 118.47 MPa, at the edge of what Fixed 1 holds (there 386 MPa, grown 1.24 times); OUTSIDE the rims 107.7 MPa (-1.8 %) at [5.018, -0.2198, 0.2311], elements 0.553 mm`
- `LOOK      [5.018, -0.2198, 0.2311]: [(1.049, 90.0, 'outside', 25.133, [(529.943, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 3, Aside: 73547 nodes, 108 s, safety 7.73, counted 35.706 MPa, away from held edges; OUTSIDE the rims 35.706 MPa (+0.1 %) at [2.306, -3.2684, 4.5258], elements 0.226 mm`
- `LOOK      [2.306, -3.2684, 4.5258]: []`
- `LOOK   mesh 4: no answer after 151 s: The mesh did not get finer where the stress is highest.`
- `LOOK done`
- `LOOK cut2 Outcome 1: 45.27 g, safety in the run 2.351, 62 faces, cube 2.331 mm`
- `LOOK   mesh 1, Load Case 1: 28662 nodes, 29 s, safety 2.382, counted 115.87 MPa, at the edge of what Fixed 1 holds (there 230 MPa, grown 1.21 times); OUTSIDE the rims 105.34 MPa at [4.789, 0.8347, 0.5207], elements 0.693 mm`
- `LOOK      [4.789, 0.8347, 0.5207]: [(1.006, 90.0, 'outside', 19.557, [(1676.804, 'Plane'), (251.327, 'Cylinder')]), (1.261, 90.0, 'outside', 1.387, [(1676.804, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 1, Aside: 28662 nodes, 29 s, safety 7.561, counted 36.505 MPa, at the edge of what Fixed 1 holds (there 36.5 MPa, grown 1.01 times); OUTSIDE the rims 36.07 MPa at [1.698, 3.6217, 3.7703], elements 0.849 mm`
- `LOOK      [1.698, 3.6217, 3.7703]: []`
- `LOOK   mesh 2, Load Case 1: 40733 nodes, 34 s, safety 2.354, counted 117.24 MPa, at the edge of what Fixed 1 holds (there 306.9 MPa, grown 1.21 times); OUTSIDE the rims 106.58 MPa (+1.2 %) at [4.9482, 0.3741, 0.3257], elements 0.477 mm`
- `LOOK      [4.9482, 0.3741, 0.3257]: [(1.016, 90.0, 'outside', 19.557, [(1676.804, 'Plane'), (251.327, 'Cylinder')]), (1.07, 90.0, 'outside', 1.387, [(1676.804, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 2, Aside: 40733 nodes, 34 s, safety 7.518, counted 36.714 MPa, at the edge of what Fixed 1 holds (there 36.71 MPa, grown 1.01 times); OUTSIDE the rims 36.096 MPa (+0.1 %) at [1.6994, 3.6211, 6.6314], elements 0.515 mm`
- `LOOK      [1.6994, 3.6211, 6.6314]: []`
- `LOOK   mesh 3, Load Case 1: 55326 nodes, 59 s, safety 2.362, counted 116.85 MPa, at the edge of what Fixed 1 holds (there 397.8 MPa, grown 1.21 times); OUTSIDE the rims 106.23 MPa (-0.3 %) at [4.9739, 0.2607, 9.6447], elements 0.534 mm`
- `LOOK      [4.9739, 0.2607, 9.6447]: [(1.043, 90.0, 'outside', 19.557, [(1676.804, 'Plane'), (251.327, 'Cylinder')]), (1.069, 90.0, 'outside', 1.387, [(1676.804, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 3, Aside: 55326 nodes, 59 s, safety 7.441, counted 37.093 MPa, at the edge of what Fixed 1 holds (there 37.09 MPa, grown 1.01 times); OUTSIDE the rims 36.1 MPa (+0.0 %) at [1.797, -3.5737, 3.7898], elements 0.595 mm`
- `LOOK      [1.797, -3.5737, 3.7898]: []`
- `LOOK   mesh 4: no answer after 144 s: The mesh did not get finer where the stress is highest.`
- `LOOK done`
- `LOOK print Outcome 1: 44.22 g, safety in the run 2.038, 1647 faces, cube 2.331 mm`
- `LOOK   mesh 1, Load Case 1: 42381 nodes, 51 s, safety 2.27, counted 121.61 MPa, at the edge of what Fixed 1 holds (there 247.4 MPa, grown 1.23 times); OUTSIDE the rims 110.55 MPa at [14.3662, -10.0645, 10.472], elements 1.08 mm`
- `LOOK      [14.3662, -10.0645, 10.472]: [(0.065, 0.0, 'outside', 4.524, [(1.606, 'Toroid'), (90.478, 'Cylinder')]), (0.204, 92.2, 'outside', 1.245, [(1.606, 'Toroid'), (2.539, 'Plane')]), (0.205, 96.9, 'outside', 0.941, [(1.606, 'Toroid'), (0.382, 'Plane')]), (0.205, 6.3, 'inside', 1.126, [(0.382, 'Plane'), (2.539, 'Plane')]), (0.963, 9.2, 'outside', 0.893, [(1.642, 'Plane'), (0.382, 'Plane')]), (0.996, 99.0, 'outside', 1.499, [(1.642, 'Plane'), (1.606, 'Toroid')])]`
- `LOOK   mesh 1, Aside: 42381 nodes, 52 s, safety 5.12, counted 53.901 MPa, away from held edges; OUTSIDE the rims 53.901 MPa at [40.3267, 6.5229, 1.1617], elements 1.95 mm`
- `LOOK      [40.3267, 6.5229, 1.1617]: [(0.0, 90.3, 'outside', 1.64, [(1.483, 'Plane'), (1.65, 'Plane')]), (0.598, 33.1, 'inside', 2.478, [(1.918, 'Plane'), (1.483, 'Plane')]), (0.672, 8.8, 'inside', 2.454, [(1.65, 'Plane'), (2.023, 'Plane')]), (0.815, 3.7, 'outside', 2.025, [(2.036, 'Plane'), (1.65, 'Plane')]), (0.819, 20.9, 'inside', 2.217, [(1.918, 'Plane'), (2.129, 'Plane')]), (0.82, 38.6, 'outside', 2.018, [(2.129, 'Plane'), (1.684, 'Plane')])]`
- `LOOK   mesh 2, Load Case 1: 52177 nodes, 39 s, safety 2.053, counted 134.43 MPa, at the edge of what Fixed 1 holds (there 327.6 MPa, grown 1.23 times); OUTSIDE the rims 122.21 MPa (+10.5 %) at [13.7978, -9.8091, 10.1833], elements 0.439 mm`
- `LOOK      [13.7978, -9.8091, 10.1833]: [(0.191, 0.0, 'outside', 4.524, [(1.606, 'Toroid'), (90.478, 'Cylinder')]), (0.392, 92.6, 'outside', 1.245, [(1.606, 'Toroid'), (2.539, 'Plane')]), (0.668, 2.4, 'inside', 2.138, [(2.903, 'Plane'), (2.539, 'Plane')]), (0.688, 92.2, 'outside', 0.435, [(1.606, 'Toroid'), (2.903, 'Plane')]), (0.786, 96.9, 'outside', 0.941, [(1.606, 'Toroid'), (0.382, 'Plane')]), (0.786, 6.3, 'inside', 1.126, [(0.382, 'Plane'), (2.539, 'Plane')])]`
- `LOOK   mesh 2, Aside: 52177 nodes, 40 s, safety 4.597, counted 60.045 MPa, away from held edges; OUTSIDE the rims 60.045 MPa (+11.4 %) at [39.9127, 6.7408, 0.7603], elements 0.754 mm`
- `LOOK      [39.9127, 6.7408, 0.7603]: [(0.0, 33.1, 'inside', 2.478, [(1.918, 'Plane'), (1.483, 'Plane')]), (0.288, 20.9, 'inside', 2.217, [(1.918, 'Plane'), (2.129, 'Plane')]), (0.301, 90.3, 'outside', 1.64, [(1.483, 'Plane'), (1.65, 'Plane')]), (0.412, 3.7, 'outside', 2.025, [(2.036, 'Plane'), (1.65, 'Plane')]), (0.413, 38.6, 'outside', 2.018, [(2.129, 'Plane'), (1.684, 'Plane')]), (0.413, 49.7, 'outside', 2.216, [(1.684, 'Plane'), (2.051, 'Plane')])]`
- `LOOK   mesh 3, Load Case 1: 58518 nodes, 47 s, safety 2.04, counted 135.28 MPa, at the edge of what Fixed 1 holds (there 445.1 MPa, grown 1.23 times); OUTSIDE the rims 122.98 MPa (+0.6 %) at [13.834, -9.6834, 10.1971], elements 0.226 mm`
- `LOOK      [13.834, -9.6834, 10.1971]: [(0.317, 0.0, 'outside', 4.524, [(1.606, 'Toroid'), (90.478, 'Cylinder')]), (0.521, 92.6, 'outside', 1.245, [(1.606, 'Toroid'), (2.539, 'Plane')]), (0.769, 2.4, 'inside', 2.138, [(2.903, 'Plane'), (2.539, 'Plane')]), (0.788, 92.2, 'outside', 0.435, [(1.606, 'Toroid'), (2.903, 'Plane')]), (0.838, 96.9, 'outside', 0.941, [(1.606, 'Toroid'), (0.382, 'Plane')]), (0.838, 6.3, 'inside', 1.126, [(0.382, 'Plane'), (2.539, 'Plane')])]`
- `LOOK   mesh 3, Aside: 58518 nodes, 48 s, safety 3.634, counted 75.949 MPa, away from held edges; OUTSIDE the rims 75.949 MPa (+26.5 %) at [39.7695, 6.8838, 0.8958], elements 0.335 mm`
- `LOOK      [39.7695, 6.8838, 0.8958]: [(0.0, 33.1, 'inside', 2.478, [(1.918, 'Plane'), (1.483, 'Plane')]), (0.118, 20.9, 'inside', 2.217, [(1.918, 'Plane'), (2.129, 'Plane')]), (0.124, 90.3, 'outside', 1.64, [(1.483, 'Plane'), (1.65, 'Plane')]), (0.169, 38.6, 'outside', 2.018, [(2.129, 'Plane'), (1.684, 'Plane')]), (0.169, 49.7, 'outside', 2.216, [(1.684, 'Plane'), (2.051, 'Plane')]), (0.169, 33.0, 'inside', 2.39, [(2.036, 'Plane'), (2.051, 'Plane')])]`
- `LOOK   mesh 4: no answer after 68 s: The mesh did not get finer where the stress is highest.`
- `LOOK   mesh 4, Load Case 1, turned down, but measured: OUTSIDE the rims 123.76 MPa (+0.6 %) at [13.7695, -9.7266, 10.1728], elements 0.115 mm`
- `LOOK      [13.7695, -9.7266, 10.1728]: [(0.273, 0.0, 'outside', 4.524, [(1.606, 'Toroid'), (90.478, 'Cylinder')]), (0.471, 92.7, 'outside', 1.245, [(1.606, 'Toroid'), (2.539, 'Plane')]), (0.689, 2.4, 'inside', 2.138, [(2.903, 'Plane'), (2.539, 'Plane')]), (0.707, 92.2, 'outside', 0.435, [(1.606, 'Toroid'), (2.903, 'Plane')]), (0.86, 96.9, 'outside', 0.941, [(1.606, 'Toroid'), (0.382, 'Plane')]), (0.86, 6.3, 'inside', 1.126, [(0.382, 'Plane'), (2.539, 'Plane')])]`
- `LOOK   mesh 4, Aside, turned down, but measured: OUTSIDE the rims 93.363 MPa (+22.9 %) at [39.6699, 6.9833, 0.9901], elements 0.169 mm`
- `LOOK      [39.6699, 6.9833, 0.9901]: [(0.0, 33.1, 'inside', 2.478, [(1.918, 'Plane'), (1.483, 'Plane')]), (0.0, 20.9, 'inside', 2.217, [(1.918, 'Plane'), (2.129, 'Plane')]), (0.0, 38.6, 'outside', 2.018, [(2.129, 'Plane'), (1.684, 'Plane')]), (0.0, 90.3, 'outside', 1.64, [(1.483, 'Plane'), (1.65, 'Plane')]), (0.0, 49.7, 'outside', 2.216, [(1.684, 'Plane'), (2.051, 'Plane')]), (0.0, 33.0, 'inside', 2.39, [(2.036, 'Plane'), (2.051, 'Plane')])]`
- `LOOK done`
- `LOOK free Outcome 1: 54.57 g, safety in the run 2.283, 1393 faces, cube 2.331 mm`
- `LOOK   mesh 1, Load Case 1: 42591 nodes, 51 s, safety 2.283, counted 120.91 MPa, at the edge of what Fixed 1 holds (there 230 MPa, grown 1.16 times); OUTSIDE the rims 109.92 MPa at [4.9276, -0.2228, 0.4027], elements 0.642 mm`
- `LOOK      [4.9276, -0.2228, 0.4027]: [(1.016, 90.0, 'outside', 11.467, [(472.903, 'Plane'), (251.327, 'Cylinder')]), (1.035, 90.0, 'outside', 11.95, [(472.903, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 1, Aside: 42591 nodes, 52 s, safety 7.763, counted 35.553 MPa, away from held edges; OUTSIDE the rims 35.553 MPa at [2.1155, 3.3948, 5.1404], elements 0.729 mm`
- `LOOK      [2.1155, 3.3948, 5.1404]: []`
- `LOOK   mesh 2, Load Case 1: 69935 nodes, 83 s, safety 2.294, counted 120.32 MPa, at the edge of what Fixed 1 holds (there 312.4 MPa, grown 1.16 times); OUTSIDE the rims 109.38 MPa (-0.5 %) at [4.9337, -0.1448, 9.587], elements 0.645 mm`
- `LOOK      [4.9337, -0.1448, 9.587]: [(1.023, 90.0, 'outside', 9.884, [(472.662, 'Plane'), (251.327, 'Cylinder')]), (1.031, 90.0, 'outside', 9.583, [(472.662, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 2, Aside: 69935 nodes, 83 s, safety 7.728, counted 35.716 MPa, away from held edges; OUTSIDE the rims 35.716 MPa (+0.5 %) at [2.3391, -3.2448, 7.553], elements 0.727 mm`
- `LOOK      [2.3391, -3.2448, 7.553]: []`
- `LOOK   mesh 3, Load Case 1: 76645 nodes, 92 s, safety 2.273, counted 121.43 MPa, at the edge of what Fixed 1 holds (there 384 MPa, grown 1.16 times); OUTSIDE the rims 110.39 MPa (+0.9 %) at [4.9294, 0.1918, 0.4], elements 0.631 mm`
- `LOOK      [4.9294, 0.1918, 0.4]: [(1.015, 90.0, 'outside', 11.95, [(472.903, 'Plane'), (251.327, 'Cylinder')]), (1.03, 90.0, 'outside', 11.467, [(472.903, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 3, Aside: 76645 nodes, 93 s, safety 7.746, counted 35.63 MPa, away from held edges; OUTSIDE the rims 35.63 MPa (-0.2 %) at [2.1524, 3.3715, 5.1682], elements 0.657 mm`
- `LOOK      [2.1524, 3.3715, 5.1682]: []`
- `LOOK   mesh 4: no answer after 142 s: The mesh did not get finer where the stress is highest.`
- `LOOK   mesh 4, Load Case 1, turned down, but measured: OUTSIDE the rims 109.29 MPa (-1.0 %) at [4.9624, -0.1724, 0.2875], elements 0.404 mm`
- `LOOK      [4.9624, -0.1724, 0.2875]: [(1.007, 90.0, 'outside', 11.467, [(472.903, 'Plane'), (251.327, 'Cylinder')]), (1.019, 90.0, 'outside', 11.95, [(472.903, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 4, Aside, turned down, but measured: OUTSIDE the rims 35.64 MPa (+0.0 %) at [2.1832, 3.3516, 4.7578], elements 0.394 mm`
- `LOOK      [2.1832, 3.3516, 4.7578]: []`
- `LOOK done`
- `LOOK print2 Outcome 1: 44.22 g, safety in the run 2.039, 1647 faces, cube 2.331 mm`
- `LOOK   mesh 1, Load Case 1: 42381 nodes, 44 s, safety 2.27, counted 121.61 MPa, at the edge of what Fixed 1 holds (there 247.4 MPa, grown 1.23 times); OUTSIDE the rims 110.55 MPa at [14.3662, -10.0645, 10.472], elements 1.08 mm`
- `LOOK      [14.3662, -10.0645, 10.472]: [(0.065, 0.0, 'outside', 4.524, [(1.606, 'Toroid'), (90.478, 'Cylinder')]), (0.204, 92.2, 'outside', 1.245, [(1.606, 'Toroid'), (2.539, 'Plane')]), (0.205, 96.9, 'outside', 0.941, [(1.606, 'Toroid'), (0.382, 'Plane')]), (0.205, 6.3, 'inside', 1.126, [(0.382, 'Plane'), (2.539, 'Plane')]), (0.963, 9.2, 'outside', 0.893, [(1.642, 'Plane'), (0.382, 'Plane')]), (0.996, 99.0, 'outside', 1.499, [(1.642, 'Plane'), (1.606, 'Toroid')])]`
- `LOOK   mesh 1, Aside: 42381 nodes, 45 s, safety 5.12, counted 53.901 MPa, away from held edges; OUTSIDE the rims 53.901 MPa at [40.3267, 6.5229, 1.1617], elements 1.95 mm`
- `LOOK      [40.3267, 6.5229, 1.1617]: [(0.0, 90.3, 'outside', 1.64, [(1.483, 'Plane'), (1.65, 'Plane')]), (0.598, 33.1, 'inside', 2.478, [(1.918, 'Plane'), (1.483, 'Plane')]), (0.672, 8.8, 'inside', 2.454, [(1.65, 'Plane'), (2.023, 'Plane')]), (0.815, 3.7, 'outside', 2.025, [(2.036, 'Plane'), (1.65, 'Plane')]), (0.819, 20.9, 'inside', 2.217, [(1.918, 'Plane'), (2.129, 'Plane')]), (0.82, 38.6, 'outside', 2.018, [(2.129, 'Plane'), (1.684, 'Plane')])]`
- `LOOK   mesh 2, Load Case 1: 53122 nodes, 35 s, safety 2.056, counted 134.22 MPa, at the edge of what Fixed 1 holds (there 236.9 MPa, grown 1.23 times); OUTSIDE the rims 122.02 MPa (+10.4 %) at [13.6237, -9.8606, 10.1243], elements 0.334 mm`
- `LOOK      [13.6237, -9.8606, 10.1243]: [(0.139, 0.0, 'outside', 4.524, [(1.606, 'Toroid'), (90.478, 'Cylinder')]), (0.323, 92.8, 'outside', 1.245, [(1.606, 'Toroid'), (2.539, 'Plane')]), (0.488, 2.4, 'inside', 2.138, [(2.903, 'Plane'), (2.539, 'Plane')]), (0.505, 92.2, 'outside', 0.435, [(1.606, 'Toroid'), (2.903, 'Plane')]), (0.846, 0.0, 'outside', 20.0, [(90.478, 'Cylinder'), (410.838, 'Plane')]), (0.857, 0.0, 'outside', 0.122, [(1.606, 'Toroid'), (410.838, 'Plane')])]`
- `LOOK   mesh 2, Aside: 53122 nodes, 36 s, safety 4.214, counted 65.501 MPa, away from held edges; OUTSIDE the rims 65.501 MPa (+21.5 %) at [39.852, 6.8014, 0.8177], elements 0.54 mm`
- `LOOK      [39.852, 6.8014, 0.8177]: [(0.0, 33.1, 'inside', 2.478, [(1.918, 'Plane'), (1.483, 'Plane')]), (0.216, 20.9, 'inside', 2.217, [(1.918, 'Plane'), (2.129, 'Plane')]), (0.226, 90.3, 'outside', 1.64, [(1.483, 'Plane'), (1.65, 'Plane')]), (0.309, 3.7, 'outside', 2.025, [(2.036, 'Plane'), (1.65, 'Plane')]), (0.31, 38.6, 'outside', 2.018, [(2.129, 'Plane'), (1.684, 'Plane')]), (0.31, 49.7, 'outside', 2.216, [(1.684, 'Plane'), (2.051, 'Plane')])]`
- `LOOK   mesh 3, Load Case 1: 58639 nodes, 42 s, safety 2.042, counted 135.15 MPa, at the edge of what Fixed 1 holds (there 232.1 MPa, grown 1.23 times); OUTSIDE the rims 122.86 MPa (+0.7 %) at [13.72, -9.6413, 10.1554], elements 0.131 mm`
- `LOOK      [13.72, -9.6413, 10.1554]: [(0.359, 0.0, 'outside', 4.524, [(1.606, 'Toroid'), (90.478, 'Cylinder')]), (0.551, 92.7, 'outside', 1.245, [(1.606, 'Toroid'), (2.539, 'Plane')]), (0.706, 2.4, 'inside', 2.138, [(2.903, 'Plane'), (2.539, 'Plane')]), (0.722, 92.2, 'outside', 0.435, [(1.606, 'Toroid'), (2.903, 'Plane')]), (0.946, 0.0, 'outside', 20.0, [(90.478, 'Cylinder'), (410.838, 'Plane')]), (0.955, 96.9, 'outside', 0.941, [(1.606, 'Toroid'), (0.382, 'Plane')])]`
- `LOOK   mesh 3, Aside: 58639 nodes, 43 s, safety 3.065, counted 90.051 MPa, away from held edges; OUTSIDE the rims 90.051 MPa (+37.5 %) at [39.7293, 6.9239, 0.9339], elements 0.192 mm`
- `LOOK      [39.7293, 6.9239, 0.9339]: [(0.0, 33.1, 'inside', 2.478, [(1.918, 'Plane'), (1.483, 'Plane')]), (0.071, 20.9, 'inside', 2.217, [(1.918, 'Plane'), (2.129, 'Plane')]), (0.074, 90.3, 'outside', 1.64, [(1.483, 'Plane'), (1.65, 'Plane')]), (0.101, 38.6, 'outside', 2.018, [(2.129, 'Plane'), (1.684, 'Plane')]), (0.101, 49.7, 'outside', 2.216, [(1.684, 'Plane'), (2.051, 'Plane')]), (0.101, 33.0, 'inside', 2.39, [(2.036, 'Plane'), (2.051, 'Plane')])]`
- `LOOK done`
- `LOOK pair Outcome 1: 45.05 g, safety in the run 2.095, 1540 faces, cube 2.331 mm`
- `LOOK   mesh 1, Load Case 1: 44226 nodes, 52 s, safety 2.099, counted 131.51 MPa, at the edge of what Fixed 1 holds (there 247.7 MPa, grown 1.25 times); OUTSIDE the rims 119.55 MPa at [4.8521, -0.7849, 0.4273], elements 0.68 mm`
- `LOOK      [4.8521, -0.7849, 0.4273]: [(1.01, 90.0, 'outside', 12.586, [(419.562, 'Plane'), (251.327, 'Cylinder')]), (1.235, 90.0, 'outside', 12.221, [(419.562, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 1, Aside: 44226 nodes, 53 s, safety 6.522, counted 42.316 MPa, away from held edges; OUTSIDE the rims 42.316 MPa at [10.3506, -10.2408, 7.9812], elements 1.54 mm`
- `LOOK      [10.3506, -10.2408, 7.9812]: [(0.148, 67.7, 'inside', 1.884, [(2.916, 'Plane'), (1.904, 'Plane')]), (0.507, 51.3, 'outside', 1.952, [(1.572, 'Plane'), (1.904, 'Plane')]), (0.556, 28.9, 'outside', 2.503, [(1.134, 'Plane'), (2.916, 'Plane')]), (0.627, 3.5, 'outside', 0.956, [(0.882, 'Plane'), (1.134, 'Plane')]), (0.627, 20.0, 'inside', 1.577, [(0.882, 'Plane'), (1.52, 'Plane')]), (0.627, 13.9, 'inside', 1.994, [(1.52, 'Plane'), (1.572, 'Plane')])]`
- `LOOK   mesh 2, Load Case 1: 59550 nodes, 56 s, safety 2.095, counted 131.73 MPa, at the edge of what Fixed 1 holds (there 350.4 MPa, grown 1.25 times); OUTSIDE the rims 119.75 MPa (+0.2 %) at [4.9733, -0.2011, 0.3724], elements 0.45 mm`
- `LOOK      [4.9733, -0.2011, 0.3724]: [(1.046, 90.0, 'outside', 12.586, [(419.562, 'Plane'), (251.327, 'Cylinder')]), (1.061, 90.0, 'outside', 12.221, [(419.562, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 2, Aside: 59550 nodes, 57 s, safety 5.761, counted 47.904 MPa, away from held edges; OUTSIDE the rims 47.904 MPa (+13.2 %) at [10.2337, -9.8196, 7.4817], elements 0.718 mm`
- `LOOK      [10.2337, -9.8196, 7.4817]: [(0.0, 67.7, 'inside', 1.884, [(2.916, 'Plane'), (1.904, 'Plane')]), (0.255, 66.6, 'inside', 0.729, [(1.904, 'Plane'), (1.311, 'Plane')]), (0.295, 90.0, 'outside', 2.667, [(1.311, 'Plane'), (1.849, 'Plane')]), (0.298, 49.2, 'inside', 0.899, [(1.904, 'Plane'), (1.849, 'Plane')]), (0.628, 128.8, 'inside', 0.913, [(2.916, 'Plane'), (1.311, 'Plane')]), (1.048, 28.9, 'outside', 2.503, [(1.134, 'Plane'), (2.916, 'Plane')])]`
- `LOOK   mesh 3, Load Case 1: 68243 nodes, 71 s, safety 2.075, counted 132.98 MPa, at the edge of what Fixed 1 holds (there 456.8 MPa, grown 1.25 times); OUTSIDE the rims 120.89 MPa (+1.0 %) at [4.9257, 0.4781, 9.6373], elements 0.601 mm`
- `LOOK      [4.9257, 0.4781, 9.6373]: [(1.016, 90.0, 'outside', 12.712, [(419.625, 'Plane'), (251.327, 'Cylinder')]), (1.103, 90.0, 'outside', 12.247, [(419.625, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 3, Aside: 68243 nodes, 72 s, safety 4.551, counted 60.648 MPa, away from held edges; OUTSIDE the rims 60.648 MPa (+26.6 %) at [10.1169, -9.8246, 7.4149], elements 0.321 mm`
- `LOOK      [10.1169, -9.8246, 7.4149]: [(0.098, 67.7, 'inside', 1.884, [(2.916, 'Plane'), (1.904, 'Plane')]), (0.127, 66.6, 'inside', 0.729, [(1.904, 'Plane'), (1.311, 'Plane')]), (0.211, 90.0, 'outside', 2.667, [(1.311, 'Plane'), (1.849, 'Plane')]), (0.236, 49.2, 'inside', 0.899, [(1.904, 'Plane'), (1.849, 'Plane')]), (0.545, 128.8, 'inside', 0.913, [(2.916, 'Plane'), (1.311, 'Plane')]), (0.971, 44.1, 'inside', 1.428, [(1.904, 'Plane'), (1.651, 'Plane')])]`
- `LOOK   mesh 4: no answer after 130 s: The mesh did not get finer where the stress is highest.`
- `LOOK   mesh 4, Load Case 1, turned down, but measured: OUTSIDE the rims 120.55 MPa (-0.3 %) at [4.9062, -0.5949, 0.3937], elements 0.63 mm`
- `LOOK      [4.9062, -0.5949, 0.3937]: [(1.021, 90.0, 'outside', 12.586, [(419.562, 'Plane'), (251.327, 'Cylinder')]), (1.153, 90.0, 'outside', 12.221, [(419.562, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 4, Aside, turned down, but measured: OUTSIDE the rims 94.322 MPa (+55.5 %) at [10.0298, -9.582, 7.1151], elements 0.14 mm`
- `LOOK      [10.0298, -9.582, 7.1151]: [(0.03, 67.7, 'inside', 1.884, [(2.916, 'Plane'), (1.904, 'Plane')]), (0.032, 66.6, 'inside', 0.729, [(1.904, 'Plane'), (1.311, 'Plane')]), (0.15, 128.8, 'inside', 0.913, [(2.916, 'Plane'), (1.311, 'Plane')]), (0.419, 90.0, 'outside', 2.667, [(1.311, 'Plane'), (1.849, 'Plane')]), (0.553, 49.2, 'inside', 0.899, [(1.904, 'Plane'), (1.849, 'Plane')]), (0.901, 44.1, 'inside', 1.428, [(1.904, 'Plane'), (1.651, 'Plane')])]`
- `LOOK pair Outcome 2: 46.32 g, safety in the run 2.263, 1620 faces, cube 2.331 mm`
- `LOOK   mesh 1, Load Case 1: 39968 nodes, 52 s, safety 2.263, counted 121.95 MPa, at the edge of what Fixed 1 holds (there 238.8 MPa, grown 1.24 times); OUTSIDE the rims 110.86 MPa at [4.9157, -0.128, 9.544], elements 0.683 mm`
- `LOOK      [4.9157, -0.128, 9.544]: [(1.024, 90.0, 'outside', 5.83, [(409.249, 'Plane'), (251.327, 'Cylinder')]), (1.031, 90.0, 'outside', 11.285, [(409.249, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 1, Aside: 39968 nodes, 52 s, safety 6.548, counted 42.15 MPa, at the edge of what Fixed 1 holds (there 42.15 MPa, grown 1.01 times); OUTSIDE the rims 39.824 MPa at [1.485, 3.7141, 1.0994], elements 0.472 mm`
- `LOOK      [1.485, 3.7141, 1.0994]: [(1.099, 90.0, 'outside', 25.133, [(349.735, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 2, Load Case 1: 49727 nodes, 37 s, safety 2.295, counted 120.27 MPa, at the edge of what Fixed 1 holds (there 326.9 MPa, grown 1.24 times); OUTSIDE the rims 109.34 MPa (-1.4 %) at [4.9666, 0.1108, 9.6627], elements 0.449 mm`
- `LOOK      [4.9666, 0.1108, 9.6627]: [(1.025, 90.0, 'outside', 11.285, [(409.249, 'Plane'), (251.327, 'Cylinder')]), (1.03, 90.0, 'outside', 5.83, [(409.249, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 2, Aside: 49727 nodes, 38 s, safety 6.455, counted 42.76 MPa, at the edge of what Fixed 1 holds (there 42.76 MPa, grown 1.01 times); OUTSIDE the rims 39.918 MPa (+0.2 %) at [1.3508, 3.765, 1.0647], elements 0.277 mm`
- `LOOK      [1.3508, 3.765, 1.0647]: [(1.065, 90.0, 'outside', 25.133, [(349.735, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 3, Load Case 1: 57164 nodes, 48 s, safety 2.318, counted 119.08 MPa, at the edge of what Fixed 1 holds (there 405.7 MPa, grown 1.24 times); OUTSIDE the rims 108.25 MPa (-1.0 %) at [4.8898, 0.0955, 9.5073], elements 0.332 mm`
- `LOOK      [4.8898, 0.0955, 9.5073]: [(1.018, 90.0, 'outside', 11.285, [(409.249, 'Plane'), (251.327, 'Cylinder')]), (1.022, 90.0, 'outside', 5.83, [(409.249, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 3, Aside: 57164 nodes, 48 s, safety 6.274, counted 43.991 MPa, at the edge of what Fixed 1 holds (there 43.99 MPa, grown 1.01 times); OUTSIDE the rims 39.985 MPa (+0.2 %) at [1.3573, 3.7627, 1.0003], elements 0.152 mm`
- `LOOK      [1.3573, 3.7627, 1.0003]: [(1.0, 90.0, 'outside', 25.133, [(349.735, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 4: no answer after 73 s: The mesh did not get finer where the stress is highest.`
- `LOOK   mesh 4, Load Case 1, turned down, but measured: OUTSIDE the rims 108.87 MPa (+0.6 %) at [4.9009, -0.4522, 9.6046], elements 0.25 mm`
- `LOOK      [4.9009, -0.4522, 9.6046]: [(1.003, 90.0, 'outside', 5.83, [(409.249, 'Plane'), (251.327, 'Cylinder')]), (1.083, 90.0, 'outside', 11.285, [(409.249, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 4, Aside, turned down, but measured: OUTSIDE the rims 39.984 MPa (-0.0 %) at [1.3318, 3.7718, 1.0007], elements 0.077 mm`
- `LOOK      [1.3318, 3.7718, 1.0007]: [(1.001, 90.0, 'outside', 25.133, [(349.735, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK done`
- `LOOK gravity Outcome 1: 50.31 g, safety in the run 2.368, 1386 faces, cube 2.331 mm`
- `LOOK   mesh 1, Load Case 1: 42875 nodes, 66 s, safety 2.407, counted 114.65 MPa, at the edge of what Fixed 1 holds (there 229.4 MPa, grown 1.17 times); OUTSIDE the rims 104.22 MPa at [4.9099, -0.3291, 0.4379], elements 0.727 mm`
- `LOOK      [4.9099, -0.3291, 0.4379]: [(1.02, 90.0, 'outside', 11.332, [(472.53, 'Plane'), (251.327, 'Cylinder')]), (1.062, 90.0, 'outside', 10.369, [(472.53, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 1, Aside: 42875 nodes, 66 s, safety 7.684, counted 35.92 MPa, away from held edges; OUTSIDE the rims 35.92 MPa at [4.0, -0.0, 4.6677], elements 1.5 mm`
- `LOOK      [4.0, -0.0, 4.6677]: []`
- `LOOK   mesh 1, Own weight: 42875 nodes, 66 s, safety 15, counted 5.4436 MPa, at the edge of what Fixed 1 holds (there 11.22 MPa, grown 1.18 times); OUTSIDE the rims 4.9487 MPa at [4.9099, -0.3291, 0.4379], elements 0.727 mm`
- `LOOK      [4.9099, -0.3291, 0.4379]: [(1.02, 90.0, 'outside', 11.332, [(472.53, 'Plane'), (251.327, 'Cylinder')]), (1.062, 90.0, 'outside', 10.369, [(472.53, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 2, Load Case 1: 66590 nodes, 98 s, safety 2.368, counted 116.55 MPa, at the edge of what Fixed 1 holds (there 292.6 MPa, grown 1.17 times); OUTSIDE the rims 105.96 MPa (+1.7 %) at [4.9297, -0.2715, 9.6298], elements 0.61 mm`
- `LOOK      [4.9297, -0.2715, 9.6298]: [(1.008, 90.0, 'outside', 25.133, [(473.76, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 2, Aside: 66590 nodes, 98 s, safety 7.664, counted 36.011 MPa, away from held edges; OUTSIDE the rims 36.011 MPa (+0.3 %) at [4.0, -0.0, 4.1537], elements 0.765 mm`
- `LOOK      [4.0, -0.0, 4.1537]: []`
- `LOOK   mesh 2, Own weight: 66590 nodes, 98 s, safety 15, counted 5.518 MPa, at the edge of what Fixed 1 holds (there 14.3 MPa, grown 1.18 times); OUTSIDE the rims 5.0164 MPa (+1.4 %) at [4.9297, -0.2715, 9.6298], elements 0.61 mm`
- `LOOK      [4.9297, -0.2715, 9.6298]: [(1.008, 90.0, 'outside', 25.133, [(473.76, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 3, Load Case 1: 79734 nodes, 134 s, safety 2.415, counted 114.26 MPa, at the edge of what Fixed 1 holds (there 376 MPa, grown 1.17 times); OUTSIDE the rims 103.88 MPa (-2.0 %) at [4.9765, -0.1067, 9.6683], elements 0.411 mm`
- `LOOK      [4.9765, -0.1067, 9.6683]: [(1.032, 90.0, 'outside', 25.133, [(473.76, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 3, Aside: 79734 nodes, 134 s, safety 7.65, counted 36.077 MPa, away from held edges; OUTSIDE the rims 36.077 MPa (+0.2 %) at [4.0, -0.0, 4.6832], elements 0.407 mm`
- `LOOK      [4.0, -0.0, 4.6832]: []`
- `LOOK   mesh 3, Own weight: 79734 nodes, 134 s, safety 15, counted 5.41 MPa, at the edge of what Fixed 1 holds (there 18.37 MPa, grown 1.18 times); OUTSIDE the rims 4.9182 MPa (-2.0 %) at [4.9066, -0.598, 0.3925], elements 0.63 mm`
- `LOOK      [4.9066, -0.598, 0.3925]: [(1.021, 90.0, 'outside', 11.332, [(472.53, 'Plane'), (251.327, 'Cylinder')]), (1.155, 90.0, 'outside', 10.369, [(472.53, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 4, Load Case 1: 114229 nodes, 222 s, safety 2.416, counted 114.24 MPa, at the edge of what Fixed 1 holds (there 436.6 MPa, grown 1.17 times); OUTSIDE the rims 103.86 MPa (-0.0 %) at [4.9395, -0.2136, 9.6333], elements 0.271 mm`
- `LOOK      [4.9395, -0.2136, 9.6333]: [(1.013, 90.0, 'outside', 25.133, [(473.76, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 4, Aside: 114229 nodes, 222 s, safety 7.644, counted 36.107 MPa, away from held edges; OUTSIDE the rims 36.107 MPa (+0.1 %) at [3.9947, -0.2065, 5.4519], elements 0.233 mm`
- `LOOK      [3.9947, -0.2065, 5.4519]: []`
- `LOOK   mesh 4, Own weight: 114229 nodes, 222 s, safety 13.64, counted 5.4093 MPa, at the edge of what Fixed 1 holds (there 21.34 MPa, grown 1.18 times); OUTSIDE the rims 4.9175 MPa (-0.0 %) at [4.9253, 0.0398, 9.5607], elements 0.292 mm`
- `LOOK      [4.9253, 0.0398, 9.5607]: [(1.024, 90.0, 'outside', 25.133, [(473.76, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK done`
- `LOOK cut Outcome 1: 46.84 g, safety in the run 2.352, 65 faces, cube 2.331 mm, EVERYTHING AT HALF SIZE`
- `LOOK   mesh 1, Load Case 1: 27625 nodes, 20 s, safety 2.361, counted 116.91 MPa, at the edge of what Fixed 1 holds (there 252.5 MPa, grown 1.24 times); OUTSIDE the rims 106.28 MPa at [4.8849, -0.5473, 9.5532], elements 0.696 mm`
- `LOOK      [4.8849, -0.5473, 9.5532]: [(1.019, 90.0, 'outside', 0.518, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.022, 90.0, 'outside', 4.927, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.132, 90.0, 'outside', 2.259, [(1734.887, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 1, Aside: 27625 nodes, 20 s, safety 7.555, counted 36.533 MPa, at the edge of what Fixed 1 holds (there 36.53 MPa, grown 1.01 times); OUTSIDE the rims 36.188 MPa at [1.4302, -3.7356, 4.031], elements 0.7 mm`
- `LOOK      [1.4302, -3.7356, 4.031]: []`
- `LOOK   mesh 2, Load Case 1: 106550 nodes, 129 s, safety 2.371, counted 116.41 MPa, at the edge of what Fixed 1 holds (there 296.8 MPa, grown 1.22 times); OUTSIDE the rims 105.83 MPa (-0.4 %) at [4.976, 0.136, 0.2133], elements 0.305 mm`
- `LOOK      [4.976, 0.136, 0.2133]: [(1.001, 90.0, 'outside', 2.259, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.008, 90.0, 'outside', 0.518, [(1734.887, 'Plane'), (251.327, 'Cylinder')]), (1.221, 90.0, 'outside', 4.927, [(1734.887, 'Plane'), (251.327, 'Cylinder')])]`
- `LOOK   mesh 2, Aside: 106550 nodes, 129 s, safety 7.509, counted 36.756 MPa, at the edge of what Fixed 1 holds (there 36.76 MPa, grown 1.01 times); OUTSIDE the rims 36.161 MPa (-0.1 %) at [1.3462, -3.7667, 5.6182], elements 0.404 mm`
- `LOOK      [1.3462, -3.7667, 5.6182]: []`
- `LOOK done`
- `LOOK bracket Outcome 1: 469.64 g, safety in the run 1.102, 2102 faces, cube 2.723 mm`
- `LOOK   mesh 1, Up: 106783 nodes, 196 s, safety 1.102, counted 825.47 MPa, at the edge of what Fixed 1 holds (there 1690 MPa, grown 1.21 times); OUTSIDE the rims 750.43 MPa at [155.831, 15.234, 0.8404], elements 0.916 mm`
- `LOOK      [155.831, 15.234, 0.8404]: [(1.348, 90.0, 'outside', 18.195, [(648.418, 'Plane'), (291.932, 'Cylinder')])]`
- `LOOK   mesh 1, Out: 106783 nodes, 197 s, safety 1.417, counted 642.31 MPa, at the edge of what Fixed 1 holds (there 1121 MPa, grown 1.19 times); OUTSIDE the rims 583.92 MPa at [36.8109, 76.6778, 10.0024], elements 1.48 mm`
- `LOOK      [36.8109, 76.6778, 10.0024]: []`
- `LOOK   mesh 1, Slanted: 106783 nodes, 197 s, safety 1.682, counted 541.02 MPa, at the edge of what Fixed 1 holds (there 736.3 MPa, grown 1.21 times); OUTSIDE the rims 491.84 MPa at [36.1874, 76.1883, 10.131], elements 1.2 mm`
- `LOOK      [36.1874, 76.1883, 10.131]: [(0.827, 93.7, 'outside', 1.176, [(113.142, 'Toroid'), (0.613, 'Plane')]), (0.835, 1.6, 'inside', 1.224, [(2.729, 'Plane'), (0.613, 'Plane')]), (0.843, 93.5, 'outside', 1.928, [(113.142, 'Toroid'), (2.729, 'Plane')]), (1.187, 5.1, 'outside', 1.277, [(0.613, 'Plane'), (2.444, 'Plane')]), (1.251, 10.1, 'outside', 3.449, [(3.271, 'Plane'), (2.729, 'Plane')]), (1.311, 92.9, 'outside', 1.472, [(113.142, 'Toroid'), (2.444, 'Plane')])]`
- `LOOK   mesh 1, Twist: 106783 nodes, 198 s, safety 2.338, counted 389.29 MPa, at the edge of what Fixed 1 holds (there 495.3 MPa, grown 1.22 times); OUTSIDE the rims 353.9 MPa at [75.4058, 43.0, 56.1432], elements 3.03 mm`
- `LOOK      [75.4058, 43.0, 56.1432]: [(0.0, 102.1, 'outside', 0.822, [(2.9, 'Plane'), (37.812, 'Plane')]), (0.335, 1.4, 'inside', 1.761, [(2.9, 'Plane'), (7.326, 'Plane')]), (0.411, 98.8, 'outside', 1.521, [(2.9, 'Plane'), (902.148, 'Plane')]), (0.411, 101.3, 'outside', 1.658, [(37.812, 'Plane'), (7.326, 'Plane')]), (0.411, 90.0, 'inside', 20.665, [(37.812, 'Plane'), (902.148, 'Plane')]), (1.054, 29.3, 'outside', 3.597, [(2.9, 'Plane'), (0.906, 'Plane')])]`
- `LOOK   mesh 2, Up: 127353 nodes, 183 s, safety 1.111, counted 818.88 MPa, at the edge of what Fixed 1 holds (there 2250 MPa, grown 1.21 times); OUTSIDE the rims 744.44 MPa (-0.8 %) at [22.3419, 15.0321, 0.4066], elements 0.687 mm`
- `LOOK      [22.3419, 15.0321, 0.4066]: [(1.317, 90.0, 'outside', 8.364, [(644.755, 'Plane'), (291.932, 'Cylinder')])]`
- `LOOK   mesh 2, Out: 127353 nodes, 184 s, safety 1.384, counted 657.72 MPa, at the edge of what Fixed 1 holds (there 1486 MPa, grown 1.19 times); OUTSIDE the rims 597.93 MPa (+2.4 %) at [36.3381, 76.7434, 9.7589], elements 0.637 mm`
- `LOOK      [36.3381, 76.7434, 9.7589]: [(1.355, 92.1, 'outside', 1.176, [(113.142, 'Toroid'), (0.613, 'Plane')]), (1.437, 5.1, 'outside', 1.277, [(0.613, 'Plane'), (2.444, 'Plane')]), (1.45, 1.6, 'inside', 1.224, [(2.729, 'Plane'), (0.613, 'Plane')]), (1.474, 92.9, 'outside', 1.472, [(113.142, 'Toroid'), (2.444, 'Plane')]), (1.479, 93.5, 'outside', 1.928, [(113.142, 'Toroid'), (2.729, 'Plane')])]`
- `LOOK   mesh 2, Slanted: 127353 nodes, 184 s, safety 1.679, counted 542.15 MPa, at the edge of what Fixed 1 holds (there 997.2 MPa, grown 1.21 times); OUTSIDE the rims 492.86 MPa (+0.2 %) at [36.3381, 76.7434, 9.7589], elements 0.637 mm`
- `LOOK      [36.3381, 76.7434, 9.7589]: [(1.355, 92.1, 'outside', 1.176, [(113.142, 'Toroid'), (0.613, 'Plane')]), (1.437, 5.1, 'outside', 1.277, [(0.613, 'Plane'), (2.444, 'Plane')]), (1.45, 1.6, 'inside', 1.224, [(2.729, 'Plane'), (0.613, 'Plane')]), (1.474, 92.9, 'outside', 1.472, [(113.142, 'Toroid'), (2.444, 'Plane')]), (1.479, 93.5, 'outside', 1.928, [(113.142, 'Toroid'), (2.729, 'Plane')])]`
- `LOOK   mesh 2, Twist: 127353 nodes, 185 s, safety 1.516, counted 600.44 MPa, at the edge of what Fixed 1 holds (there 629.9 MPa, grown 1.22 times); OUTSIDE the rims 545.85 MPa (+54.2 %) at [75.0, 43.0, 55.3866], elements 1.05 mm`
- `LOOK      [75.0, 43.0, 55.3866]: [(0.0, 90.0, 'inside', 20.665, [(37.812, 'Plane'), (902.148, 'Plane')]), (0.692, 102.1, 'outside', 0.822, [(2.9, 'Plane'), (37.812, 'Plane')]), (0.692, 98.8, 'outside', 1.521, [(2.9, 'Plane'), (902.148, 'Plane')]), (0.845, 29.3, 'outside', 3.597, [(2.9, 'Plane'), (0.906, 'Plane')]), (0.95, 1.4, 'inside', 1.761, [(2.9, 'Plane'), (7.326, 'Plane')]), (0.971, 21.6, 'inside', 1.581, [(0.906, 'Plane'), (1.547, 'Plane')])]`
- `LOOK   mesh 3, Up: 129145 nodes, 188 s, safety 1.11, counted 819.53 MPa, at the edge of what Fixed 1 holds (there 2890 MPa, grown 1.21 times); OUTSIDE the rims 745.03 MPa (+0.1 %) at [155.832, 14.3771, 0.4728], elements 0.735 mm`
- `LOOK      [155.832, 14.3771, 0.4728]: [(1.304, 90.0, 'outside', 18.195, [(648.418, 'Plane'), (291.932, 'Cylinder')])]`
- `LOOK   mesh 3, Out: 129145 nodes, 188 s, safety 1.384, counted 657.65 MPa, at the edge of what Fixed 1 holds (there 1919 MPa, grown 1.19 times); OUTSIDE the rims 597.87 MPa (-0.0 %) at [36.7024, 76.9052, 9.7876], elements 0.338 mm`
- `LOOK      [36.7024, 76.9052, 9.7876]: []`
- `LOOK   mesh 3, Slanted: 129145 nodes, 188 s, safety 1.675, counted 543.26 MPa, at the edge of what Fixed 1 holds (there 1253 MPa, grown 1.21 times); OUTSIDE the rims 493.88 MPa (+0.2 %) at [36.5603, 76.6306, 9.9277], elements 0.323 mm`
- `LOOK      [36.5603, 76.6306, 9.9277]: [(1.423, 93.1, 'outside', 1.176, [(113.142, 'Toroid'), (0.613, 'Plane')]), (1.444, 1.6, 'inside', 1.224, [(2.729, 'Plane'), (0.613, 'Plane')]), (1.455, 93.5, 'outside', 1.928, [(113.142, 'Toroid'), (2.729, 'Plane')])]`
- `LOOK   mesh 3, Twist: 129145 nodes, 189 s, safety 1.317, counted 691.09 MPa, at the edge of what Fixed 1 holds (there 787.1 MPa, grown 1.22 times); OUTSIDE the rims 628.26 MPa (+15.1 %) at [75.0, 43.0, 55.8213], elements 0.424 mm`
- `LOOK      [75.0, 43.0, 55.8213]: [(0.0, 90.0, 'inside', 20.665, [(37.812, 'Plane'), (902.148, 'Plane')]), (0.258, 102.1, 'outside', 0.822, [(2.9, 'Plane'), (37.812, 'Plane')]), (0.258, 98.8, 'outside', 1.521, [(2.9, 'Plane'), (902.148, 'Plane')]), (0.659, 29.3, 'outside', 3.597, [(2.9, 'Plane'), (0.906, 'Plane')]), (0.716, 1.4, 'inside', 1.761, [(2.9, 'Plane'), (7.326, 'Plane')]), (0.899, 101.3, 'outside', 1.658, [(37.812, 'Plane'), (7.326, 'Plane')])]`
- `LOOK   mesh 4, Up: 154041 nodes, 251 s, safety 1.11, counted 819.87 MPa, at the edge of what Fixed 1 holds (there 3549 MPa, grown 1.21 times); OUTSIDE the rims 745.34 MPa (+0.0 %) at [22.2273, 14.8834, 0.6954], elements 0.703 mm`
- `LOOK      [22.2273, 14.8834, 0.6954]: [(1.356, 90.0, 'outside', 8.364, [(644.755, 'Plane'), (291.932, 'Cylinder')])]`
- `LOOK   mesh 4, Out: 154041 nodes, 251 s, safety 1.378, counted 660.57 MPa, at the edge of what Fixed 1 holds (there 2336 MPa, grown 1.19 times); OUTSIDE the rims 600.52 MPa (+0.4 %) at [36.4453, 76.8708, 9.7143], elements 0.174 mm`
- `LOOK      [36.4453, 76.8708, 9.7143]: []`
- `LOOK   mesh 4, Slanted: 154041 nodes, 252 s, safety 1.669, counted 545.08 MPa, at the edge of what Fixed 1 holds (there 1496 MPa, grown 1.21 times); OUTSIDE the rims 495.52 MPa (+0.3 %) at [36.3301, 76.5932, 9.8609], elements 0.172 mm`
- `LOOK      [36.3301, 76.5932, 9.8609]: [(1.237, 92.6, 'outside', 1.176, [(113.142, 'Toroid'), (0.613, 'Plane')]), (1.296, 1.6, 'inside', 1.224, [(2.729, 'Plane'), (0.613, 'Plane')]), (1.318, 93.5, 'outside', 1.928, [(113.142, 'Toroid'), (2.729, 'Plane')]), (1.372, 5.1, 'outside', 1.277, [(0.613, 'Plane'), (2.444, 'Plane')]), (1.43, 92.9, 'outside', 1.472, [(113.142, 'Toroid'), (2.444, 'Plane')])]`
- `LOOK   mesh 4, Twist: 154041 nodes, 252 s, safety 1.001, counted 908.99 MPa, at the edge of what Fixed 1 holds (there 956.5 MPa, grown 1.22 times); OUTSIDE the rims 826.36 MPa (+31.5 %) at [75.0, 43.0, 55.7674], elements 0.26 mm`
- `LOOK      [75.0, 43.0, 55.7674]: [(0.0, 90.0, 'inside', 20.665, [(37.812, 'Plane'), (902.148, 'Plane')]), (0.312, 102.1, 'outside', 0.822, [(2.9, 'Plane'), (37.812, 'Plane')]), (0.312, 98.8, 'outside', 1.521, [(2.9, 'Plane'), (902.148, 'Plane')]), (0.67, 29.3, 'outside', 3.597, [(2.9, 'Plane'), (0.906, 'Plane')]), (0.736, 1.4, 'inside', 1.761, [(2.9, 'Plane'), (7.326, 'Plane')]), (0.923, 101.3, 'outside', 1.658, [(37.812, 'Plane'), (7.326, 'Plane')])]`
- `LOOK done`

## Passes where a finer mesh raised the stress by more than the room left

Rise: safety factor before / after - 1; room: the lower safety factor / what was asked - 1. Both the program's own finer check and the half-size spot check are looked at.

- cut make-2, own finer check: safety 2.059 -> 1.717 (rise +19.9 %, room -14.2 %), stress there 160.8 MPa at 4, 0.19, 0 (Load Case 1), nodes 27593 -> 38508 (does not pass)
- cut make-3, own finer check: safety 2.348 -> 2.357 (rise -0.4 %, room +17.4 %), stress there 117.1 MPa at 4, 0.172, 10 (Load Case 1), nodes 29753 -> 50233
- cut make-4, own finer check: safety 2.375 -> 2.345 (rise +1.3 %, room +17.3 %), stress there 117.7 MPa at 3.97, -0.507, 10 (Load Case 1), nodes 30634 -> 50098
- cut make-5, own finer check: safety 2.361 -> 2.352 (rise +0.4 %, room +17.6 %), stress there 117.4 MPa at 4, -0.0518, 0 (Load Case 1), nodes 27625 -> 40906
- mill make-1, own finer check: safety 2.400 -> 2.423 (rise -0.9 %, room +20.0 %), stress there 113.9 MPa at 3.99, 0.287, 0 (Load Case 1), nodes 38525 -> 62576
- mill make-2, own finer check: safety 2.350 -> 2.400 (rise -2.1 %, room +17.5 %), stress there 115.0 MPa at 3.95, 0.626, 0 (Load Case 1), nodes 41301 -> 63543
- mill make-3, own finer check: safety 2.311 -> 2.281 (rise +1.3 %, room +14.1 %), stress there 121.0 MPa at 3.93, 0.76, 0 (Load Case 1), nodes 42779 -> 64922
- cut2 make-2, own finer check: safety 2.059 -> 1.719 (rise +19.8 %, room -14.0 %), stress there 160.5 MPa at 4, 0.0634, 0 (Load Case 1), nodes 27593 -> 40801 (does not pass)
- cut2 make-3, own finer check: safety 2.388 -> 2.344 (rise +1.9 %, room +17.2 %), stress there 117.7 MPa at 4, -0.154, 0 (Load Case 1), nodes 30966 -> 54986
- cut2 make-4, own finer check: safety 2.398 -> 2.366 (rise +1.3 %, room +18.3 %), stress there 116.6 MPa at 3.99, -0.332, 10 (Load Case 1), nodes 30264 -> 51356
- cut2 make-6, own finer check: safety 2.367 -> 2.357 (rise +0.4 %, room +17.9 %), stress there 117.1 MPa at 3.98, 0.371, 0 (Load Case 1), nodes 26444 -> 40624
- cut2 make-7, own finer check: safety 2.382 -> 2.351 (rise +1.3 %, room +17.5 %), stress there 117.4 MPa at 4, -0.147, 10 (Load Case 1), nodes 28662 -> 40737
- print make-2, own finer check: safety 2.295 -> 2.276 (rise +0.9 %, room +13.8 %), stress there 121.3 MPa at 3.97, 0.476, 10 (Load Case 1), nodes 42529 -> 52035
- print make-4, own finer check: safety 2.270 -> 2.053 (rise +10.5 %, room +2.7 %), stress there 134.4 MPa at 3.99, -0.213, 10 (Load Case 1), nodes 42381 -> 52177 **PASS NOT PROVEN: rise bigger than the room**
- print make-4, own finer check: safety 2.053 -> 2.038 (rise +0.7 %, room +1.9 %), stress there 135.4 MPa at 4, -0.192, 10 (Load Case 1), nodes 52177 -> 58477
- free make-1, own finer check: safety 2.414 -> 2.404 (rise +0.4 %, room +20.2 %), stress there 114.8 MPa at 4, -0.173, 10 (Load Case 1), nodes 36337 -> 83707
- free make-2, own finer check: safety 2.426 -> 2.371 (rise +2.3 %, room +18.5 %), stress there 116.4 MPa at 3.99, 0.247, 0 (Load Case 1), nodes 49413 -> 82108
- free make-3, own finer check: safety 2.283 -> 2.294 (rise -0.5 %, room +14.1 %), stress there 120.3 MPa at 3.97, -0.478, 10 (Load Case 1), nodes 42591 -> 69935
- free2 make-1, own finer check: safety 2.414 -> 2.404 (rise +0.4 %, room +20.2 %), stress there 114.8 MPa at 4, -0.173, 10 (Load Case 1), nodes 36337 -> 83707
- free2 make-2, own finer check: safety 2.426 -> 2.371 (rise +2.3 %, room +18.5 %), stress there 116.4 MPa at 3.99, 0.247, 0 (Load Case 1), nodes 49413 -> 82108
- free2 make-3, own finer check: safety 2.283 -> 2.294 (rise -0.5 %, room +14.1 %), stress there 120.3 MPa at 3.97, -0.478, 10 (Load Case 1), nodes 42591 -> 69935
- free2 make-4, own finer check: safety 2.298 -> 2.305 (rise -0.3 %, room +14.9 %), stress there 119.7 MPa at 3.99, 0.215, 10 (Load Case 1), nodes 45555 -> 71778
- free2 make-5, own finer check: safety 2.340 -> 2.351 (rise -0.4 %, room +17.0 %), stress there 117.4 MPa at 4, -0.0777, 10 (Load Case 1), nodes 48604 -> 72944
- free2 make-9, own finer check: safety 2.342 -> 2.376 (rise -1.4 %, room +17.1 %), stress there 116.2 MPa at 4, 0.0747, 10 (Load Case 1), nodes 39386 -> 68622
- mill2 make-1, own finer check: safety 2.400 -> 2.405 (rise -0.2 %, room +20.0 %), stress there 114.7 MPa at 3.97, 0.478, 0 (Load Case 1), nodes 38525 -> 65099
- mill2 make-2, own finer check: safety 2.350 -> 2.353 (rise -0.2 %, room +17.5 %), stress there 117.3 MPa at 3.95, 0.626, 0 (Load Case 1), nodes 41301 -> 65334
- mill2 make-3, own finer check: safety 2.311 -> 2.287 (rise +1.0 %, room +14.4 %), stress there 120.7 MPa at 3.93, 0.76, 0 (Load Case 1), nodes 42779 -> 65207
- mill2 make-4, own finer check: safety 2.307 -> 2.288 (rise +0.8 %, room +14.4 %), stress there 120.6 MPa at 4, -0.0734, 10 (Load Case 1), nodes 45638 -> 67207
- mill2 make-6, own finer check: safety 2.330 -> 2.324 (rise +0.3 %, room +16.2 %), stress there 118.8 MPa at 3.97, -0.51, 0 (Load Case 1), nodes 47015 -> 69576
- mill2 make-7, own finer check: safety 2.337 -> 2.346 (rise -0.4 %, room +16.9 %), stress there 117.6 MPa at 3.98, 0.424, 10 (Load Case 1), nodes 45308 -> 66716
- mill2 make-7, own finer check: safety 2.359 -> 2.313 (rise +2.0 %, room +15.7 %), stress there 119.3 MPa at 3.99, 0.241, 0 (Load Case 1), nodes 34335 -> 49005
- free3 make-6, own finer check: safety 2.133 -> 1.676 (rise +27.2 %, room -16.2 %), stress there 164.7 MPa at 3.96, 0.584, 0 (Load Case 1), nodes 40217 -> 47529 (does not pass)
- print2 make-2, own finer check: safety 2.295 -> 2.298 (rise -0.1 %, room +14.8 %), stress there 120.1 MPa at 4, 0.109, 10 (Load Case 1), nodes 42529 -> 52851
- print2 make-4, own finer check: safety 2.270 -> 2.056 (rise +10.4 %, room +2.8 %), stress there 134.2 MPa at 3.88, -0.984, 10 (Load Case 1), nodes 42381 -> 53122 **PASS NOT PROVEN: rise bigger than the room**
- print2 make-4, own finer check: safety 2.056 -> 2.039 (rise +0.8 %, room +2.0 %), stress there 135.3 MPa at 4, -0.199, 10 (Load Case 1), nodes 53122 -> 58614
- mill3 make-1, own finer check: safety 2.400 -> 2.403 (rise -0.1 %, room +20.0 %), stress there 114.8 MPa at 4, 0.137, 10 (Load Case 1), nodes 38525 -> 66018
- mill3 make-2, own finer check: safety 2.350 -> 2.365 (rise -0.7 %, room +17.5 %), stress there 116.7 MPa at 3.97, 0.451, 10 (Load Case 1), nodes 41301 -> 64725
- mill3 make-3, own finer check: safety 2.311 -> 2.318 (rise -0.3 %, room +15.5 %), stress there 119.1 MPa at 3.93, -0.726, 0 (Load Case 1), nodes 42779 -> 66398
- mill3 make-4, own finer check: safety 2.307 -> 2.303 (rise +0.2 %, room +15.1 %), stress there 119.9 MPa at 3.88, 0.984, 10 (Load Case 1), nodes 45638 -> 67443
- mill3 make-5, own finer check: safety 2.338 -> 2.328 (rise +0.4 %, room +16.4 %), stress there 118.6 MPa at 4, -0.137, 0 (Load Case 1), nodes 45050 -> 63146
- mill3 make-7, own finer check: safety 2.327 -> 2.305 (rise +0.9 %, room +15.3 %), stress there 119.7 MPa at 4, 0.121, 0 (Load Case 1), nodes 34292 -> 51454
- free4 make-3, own finer check: safety 2.521 -> 2.468 (rise +2.2 %, room +23.4 %), stress there 111.8 MPa at 4, -0.129, 0 (Load Case 1), nodes 45418 -> 54907
- free4 make-3, own finer check: safety 2.468 -> 2.499 (rise -1.2 %, room +23.4 %), stress there 110.5 MPa at 3.98, -0.395, 10 (Load Case 1), nodes 54907 -> 63252
- free4 make-5, own finer check: safety 2.570 -> 2.551 (rise +0.7 %, room +27.6 %), stress there 108.2 MPa at 4, 0.135, 10 (Load Case 1), nodes 42591 -> 49323
- free4 make-5, own finer check: safety 2.551 -> 2.556 (rise -0.2 %, room +27.6 %), stress there 108.0 MPa at 4, -0.162, 10 (Load Case 1), nodes 49323 -> 56868
- free4 make-7, own finer check: safety 2.549 -> 2.536 (rise +0.5 %, room +26.8 %), stress there 108.8 MPa at 3.81, -1.23, 10 (Load Case 1), nodes 41554 -> 48098
- free4 make-7, own finer check: safety 2.536 -> 2.556 (rise -0.8 %, room +26.8 %), stress there 108.0 MPa at 4, -0.155, 10 (Load Case 1), nodes 48098 -> 55559
- free5 make-5, own finer check: safety 2.570 -> 2.557 (rise +0.5 %, room +27.9 %), stress there 107.9 MPa at 4, -0.134, 10 (Load Case 1), nodes 42591 -> 54093
- free6 make-1, own finer check: safety 2.290 -> 1.866 (rise +22.7 %, room -6.7 %), stress there 147.9 MPa at 0.173, -11.1, -0.229 (Load Case 1), nodes 46547 -> 108093 (does not pass)
- free6 make-2, own finer check: safety 2.530 -> 1.914 (rise +32.2 %, room -4.3 %), stress there 144.2 MPa at 0.507, -11.2, -0.551 (Load Case 1), nodes 42426 -> 90853 (does not pass)
- free6 make-4, own finer check: safety 2.495 -> 1.243 (rise +100.7 %, room -37.9 %), stress there 222.1 MPa at -1.34, -10, 9.95 (Load Case 1), nodes 42944 -> 90579 (does not pass)
- free6 make-5, own finer check: safety 2.542 -> 2.121 (rise +19.8 %, room +6.0 %), stress there 130.1 MPa at -0.157, 11.1, -0.332 (Load Case 1), nodes 53188 -> 122326 **PASS NOT PROVEN: rise bigger than the room**
- free6 make-5, own finer check: safety 2.121 -> 2.120 (rise +0.0 %, room +6.0 %), stress there 130.2 MPa at -0.711, -11.2, 9.97 (Load Case 1), nodes 122326 -> 146950
- print3 make-1, own finer check: safety 2.690 -> 1.801 (rise +49.4 %, room -9.9 %), stress there 153.2 MPa at -1.91, -10, 0.0418 (Load Case 1), nodes 39491 -> 86410 (does not pass)
- pair make-2, own finer check: safety 2.099 -> 2.095 (rise +0.2 %, room +4.8 %), stress there 131.7 MPa at 3.99, -0.226, 10 (Load Case 1), nodes 44226 -> 59550
- pair make-3, own finer check: safety 2.263 -> 2.295 (rise -1.4 %, room +13.2 %), stress there 120.3 MPa at 4, -0.0753, 10 (Load Case 1), nodes 39968 -> 49727
- gravity make-2, own finer check: safety 2.407 -> 2.368 (rise +1.7 %, room +18.4 %), stress there 116.6 MPa at 4, -0.0822, 0 (Load Case 1), nodes 42875 -> 66590
- gravity make-2, own finer check: safety 2.421 -> 2.394 (rise +1.1 %, room +19.7 %), stress there 115.3 MPa at 3.87, 1.01, 10 (Load Case 1), nodes 37821 -> 68182
- bracket make-1, own finer check: safety 1.102 -> 1.111 (rise -0.8 %, room +0.2 %), stress there 818.9 MPa at 21, 14.8, 0 (Up), nodes 106783 -> 127353
- bracket make-3, own finer check: safety 1.106 -> 1.105 (rise +0.0 %, room +0.5 %), stress there 823.2 MPa at 21.1, 15.2, 0 (Up), nodes 163362 -> 210770
- bracket make-4, own finer check: safety 1.291 -> 1.287 (rise +0.3 %, room +17.0 %), stress there 707.2 MPa at 21.1, 15.2, 0 (Up), nodes 100071 -> 126067

## Notes of the outcomes

- cut, Outcome 1: It is cut from one sheet 10 mm thick: as thick as what the kept bodies share along Z.
- cut, Outcome 1: 5 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- cut, Outcome 1: It is stronger than asked, a safety factor of 2.35 for 2: the next lighter one, 45.3 g, did not hold.
- cut, Outcome 1: Its ribs were made evenly thinner after the search, until the Static Stress study was content: 4.9 % less weight in all.
- cut, Outcome 1: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- cut, Outcome 1: This close to the limit the check was made twice: safety factor 2.36, and 2.35 with a finer mesh. The lower one counts.
- cut, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, -0.0518, 0 mm) the calculated safety factor is 0.878, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.35. Check the bolt and what it presses on separately.
- mill, Outcome 1: 3 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- mill, Outcome 1: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- mill, Outcome 1: This close to the limit the check was made twice: safety factor 2.31, and 2.28 with a finer mesh. The lower one counts.
- mill, Outcome 1: Right at the edge of what Fixed 1 holds (at 3.93, 0.76, 0 mm) the calculated safety factor is 0.93, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.28. Check the bolt and what it presses on separately.
- mill, Outcome 1: Fission 180 made 12 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- cut2, Outcome 1: It is cut from one sheet 10 mm thick: as thick as what the kept bodies share along Z.
- cut2, Outcome 1: 6 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- cut2, Outcome 1: It is stronger than asked, a safety factor of 2.35 for 2: this shape cannot be made with 44 g at this Detail, another shape with 40.1 g did not hold and all 6 weights one part may try were used. Its strength hardly changes with its weight: Left, a body you keep, decides it. Thicker there helps.
- cut2, Outcome 1: Its ribs were made evenly thinner after the search, until the Static Stress study was content: 8 % less weight in all.
- cut2, Outcome 1: A thin place was held to its cubes, so that it stays as the study found it.
- cut2, Outcome 1: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- cut2, Outcome 1: This close to the limit the check was made twice: safety factor 2.38, and 2.35 with a finer mesh. The lower one counts.
- cut2, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, -0.147, 10 mm) the calculated safety factor is 0.899, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.35. Check the bolt and what it presses on separately.
- print, Outcome 1: 4 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- print, Outcome 1: Its ribs were made evenly thicker after the search, until the Static Stress study was content: 12 % more weight in all.
- print, Outcome 1: 9 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- print, Outcome 1: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
- print, Outcome 1: This close to the limit the check was made 3 times, each time with a finer mesh: safety factor 2.27, 2.05 and 2.04. The lowest one counts.
- print, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, -0.192, 10 mm) the calculated safety factor is 0.62, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.04. Check the bolt and what it presses on separately.
- print, Outcome 1: Fission 180 made 5 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- free, Outcome 1: 3 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- free, Outcome 1: 7 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- free, Outcome 1: This close to the limit the check was made twice: safety factor 2.28, and 2.29 with a finer mesh. The lower one counts.
- free, Outcome 1: Right at the edge of what Fixed 1 holds (at 3.88, -0.978, 10 mm) the calculated safety factor is 1.2, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.28. Check the bolt and what it presses on separately.
- free, Outcome 1: Fission 180 made 59 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- free2, Outcome 1: 5 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- free2, Outcome 1: It is stronger than asked, a safety factor of 2.34 for 2: this shape cannot be made with 46.2 g at this Detail. Its strength hardly changes with its weight: Left, a body you keep, decides it. Thicker there helps.
- free2, Outcome 1: Its ribs were made evenly thinner after the search, until the Static Stress study was content: 14 % less weight in all.
- free2, Outcome 1: 7 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- free2, Outcome 1: This close to the limit the check was made twice: safety factor 2.34, and 2.35 with a finer mesh. The lower one counts.
- free2, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, -0.196, 10 mm) the calculated safety factor is 1.18, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.34. Check the bolt and what it presses on separately.
- free2, Outcome 1: Fission 180 made 31 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- mill2, Outcome 1: 6 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- mill2, Outcome 1: It is stronger than asked, a safety factor of 2.34 for 2: this shape cannot be made with 44.9 g at this Detail and all 6 weights one part may try were used. Its strength hardly changes with its weight: Left, a body you keep, decides it. Thicker there helps.
- mill2, Outcome 1: Its ribs were made evenly thinner after the search, until the Static Stress study was content: 12 % less weight in all.
- mill2, Outcome 1: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- mill2, Outcome 1: This close to the limit the check was made twice: safety factor 2.34, and 2.35 with a finer mesh. The lower one counts.
- mill2, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, 0.191, 10 mm) the calculated safety factor is 1.2, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.34. Check the bolt and what it presses on separately.
- mill2, Outcome 1: Fission 180 made 7 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- free3, Outcome 1: 4 weights were tried and this is the lightest of them that holds and can be made as asked; a finer Detail may find a lighter one.
- free3, Outcome 1: It is stronger than asked, a safety factor of 2.52 for 2: another shape with 39.1 g is too close to the limit to rely on, lighter ones did not come out sound and all 6 weights one part may try were used.
- free3, Outcome 1: 2 more bodies did not come out sound or could not be checked, and are left out.
- free3, Outcome 1: Its ribs were made evenly thicker after the search, until the Static Stress study was content: from 44.9 g to 48.7 g.
- free3, Outcome 1: 20 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- free3, Outcome 1: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
- free3, Outcome 1: Right at the edge of what Fixed 1 holds (at 3.96, -0.594, 0 mm) the calculated safety factor is 1.27, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.52. Check the bolt and what it presses on separately.
- print2, Outcome 1: 4 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- print2, Outcome 1: Its ribs were made evenly thicker after the search, until the Static Stress study was content: from 39.6 g to 44.2 g.
- print2, Outcome 1: 9 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- print2, Outcome 1: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
- print2, Outcome 1: This close to the limit the check was made 3 times, each time with a finer mesh: safety factor 2.27, 2.06 and 2.04. The lowest one counts.
- print2, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, -0.199, 10 mm) the calculated safety factor is 1.19, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.04. Check the bolt and what it presses on separately.
- print2, Outcome 1: Fission 180 made 5 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- mill3, Outcome 1: 6 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- mill3, Outcome 1: It is stronger than asked, a safety factor of 2.33 for 2: this shape gets no lighter at this Detail, another shape with 39 g did not hold and all 6 weights one part may try were used.
- mill3, Outcome 1: Its ribs were made evenly thinner after the search, until the Static Stress study was content: from 52.4 g to 45.4 g.
- mill3, Outcome 1: The volume asked for could not be met: 1.68e+04 mm3 of 1.663e+04 mm3.
- mill3, Outcome 1: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- mill3, Outcome 1: This close to the limit the check was made twice: safety factor 2.34, and 2.33 with a finer mesh. The lower one counts.
- mill3, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, -0.137, 0 mm) the calculated safety factor is 1.09, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.33. Check the bolt and what it presses on separately.
- mill3, Outcome 1: Fission 180 made 3 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- free4, Outcome 1: 6 weights were tried and this is the lightest of them that holds and can be made as asked; a finer Detail may find a lighter one.
- free4, Outcome 1: It is stronger than asked, a safety factor of 2.47 for 2: another shape with 45.2 g did not hold, one with 46 g held but is not what was asked (26 % of the shape is thinner than the 4.66 mm its ribs should have), lighter ones did not come out sound and all 6 weights one part may try were used.
- free4, Outcome 1: One more body did not come out sound or could not be checked, and is left out.
- free4, Outcome 1: Its ribs were made evenly thicker after the search, until the Static Stress study was content: from 44.9 g to 48.7 g.
- free4, Outcome 1: 20 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- free4, Outcome 1: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
- free4, Outcome 1: This close to the limit the check was made 3 times, each time with a finer mesh: safety factor 2.52, 2.47 and 2.5. The lowest one counts.
- free4, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, -0.129, 0 mm) the calculated safety factor is 1.11, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.47. Check the bolt and what it presses on separately.
- free5, Outcome 1: 6 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- free5, Outcome 1: It is stronger than asked, a safety factor of 2.52 for 2: another shape with 46.4 g is too close to the limit to rely on, lighter ones did not come out sound and all 6 weights one part may try were used.
- free5, Outcome 1: 2 more bodies did not come out sound or could not be checked, and are left out.
- free5, Outcome 1: Its ribs were made evenly thicker after the search, until the Static Stress study was content: from 44.9 g to 48.7 g.
- free5, Outcome 1: 20 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- free5, Outcome 1: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
- free5, Outcome 1: Right at the edge of what Fixed 1 holds (at 3.96, -0.594, 0 mm) the calculated safety factor is 1.27, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.52. Check the bolt and what it presses on separately.
- pair, Outcome 1: No target mass was given: 30 % of the space was too weak, so it was made 70 % heavier.
- pair, Outcome 1: Its ribs were made evenly thicker after the search, until the Static Stress study was content: 15 % more weight in all.
- pair, Outcome 1: 6 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- pair, Outcome 1: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
- pair, Outcome 1: This close to the limit the check was made twice: safety factor 2.1, and 2.1 with a finer mesh. The lower one counts.
- pair, Outcome 1: Right at the edge of what Fixed 1 holds (at 3.99, -0.226, 10 mm) the calculated safety factor is 0.788, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.1. Check the bolt and what it presses on separately.
- pair, Outcome 1: Fission 180 made 2 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- pair, Outcome 2: No target mass was given: 30 % of the space was too weak, so it was made 62 % heavier.
- pair, Outcome 2: 5 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- pair, Outcome 2: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
- pair, Outcome 2: This close to the limit the check was made twice: safety factor 2.26, and 2.29 with a finer mesh. The lower one counts.
- pair, Outcome 2: Right at the edge of what Fixed 1 holds (at 4, -0.194, 10 mm) the calculated safety factor is 1.16, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.26. Check the bolt and what it presses on separately.
- pair, Outcome 2: Fission 180 made 16 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- gravity, Outcome 1: No target mass was given: 30 % of the space was too weak, so it was made 90 % heavier.
- gravity, Outcome 1: 9 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
- gravity, Outcome 1: This close to the limit the check was made twice: safety factor 2.41, and 2.37 with a finer mesh. The lower one counts.
- gravity, Outcome 1: Right at the edge of what Fixed 1 holds (at 4, -0.0822, 0 mm) the calculated safety factor is 0.943, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 2.37. Check the bolt and what it presses on separately.
- gravity, Outcome 1: Fission 180 made 10 curved mesh elements straight-sided: at tight curves they would have turned inside out.
- bracket, Outcome 1: 3 weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.
- bracket, Outcome 1: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
- bracket, Outcome 1: This close to the limit the check was made twice: safety factor 1.1, and 1.11 with a finer mesh. The lower one counts.
- bracket, Outcome 1: Right at the edge of what Fixed 1 holds (at 21.2, 16.3, 0 mm) the calculated safety factor is 0.539, but that number depends on the mesh: a real bolt or wall gives a little, the calculated one does not. So this edge is counted with up to a tenth on top of the highest stress beside it: 1.1. Check the bolt and what it presses on separately.
- bracket, Outcome 1: Fission 180 made 22 curved mesh elements straight-sided: at tight curves they would have turned inside out.

## Bodies left out, refused, or repeated, and what the search did then

- cut: [Fission 180] Generative Study 1: outcome 1, shape 2 cannot be made 43.82 g heavy (46.84 g was checked)
- cut: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %
- mill: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %
- cut2: [Fission 180] Generative Study 1: outcome 1, shape 2 cannot be made 43.96 g heavy (48.85 g was checked)
- cut2: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.007 %, solid 0 %, the kept bodies' own 0 %
- print: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 1.09 %, solid 1.05 %, the kept bodies' own 9.1 %
- free2: [Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 40.08 g heavy (47.15 g was checked)
- free2: [Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 43.47 g heavy (47.15 g was checked)
- free2: [Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 45.28 g heavy (47.15 g was checked)
- free2: [Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 46.21 g heavy (47.15 g was checked)
- mill2: [Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 44.89 g heavy (49.88 g was checked)
- mill2: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0.00228 %
- free3: [Fission 180] Generative Study 1: outcome 1, 44.93 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 48.52 g, the same shape
- free3: [Fission 180] Generative Study 1: outcome 1, 46.29 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 39.09 g, another shape
- print2: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 1.09 %, solid 1.05 %, the kept bodies' own 9.1 %
- mill3: [Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0.00036 %
- free4: [Fission 180] Generative Study 1: outcome 1, 44.93 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 48.52 g, the same shape
- free5: [Fission 180] Generative Study 1: outcome 1, 44.93 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 48.52 g, the same shape
- free5: [Fission 180] Generative Study 1: outcome 1, 46.57 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 39.09 g, another shape
- pair: [Fission 180] Generative Study 1: outcome 2, out of reach or hanging: mesh 0.922 %, solid 0.689 %, the kept bodies' own 9.09 %

## BAD lines in full

- free6: OUT OF TIME, its last lines:

```


(100 %)



  ElementDimension: 3
  /tmp/fission180_sim_v8t96yfj/SimModel_Geometry.brep
  /tmp/fission180_sim_v8t96yfj/SimModel_Mesh.unv
  /tmp/fission180_sim_v8t96yfj/shape2mesh.geo

[Fission 180] simulation Study 1 - Static Stress solved: 30194 nodes, max von Mises 176.5 MPa, max displacement 0.2124 mm

[Fission 180] simulation Study 1 - Static Stress solved: 30194 nodes, max von Mises 46.96 MPa, max displacement 0.07461 mm
/home/user/Fission-180/.fission180-cache/freecad/squashfs-root/AppRun: line 34: 28984 Killed                  "${MAIN}" "$@"
```
- print3: OUT OF TIME, its last lines:

```


(100 %)



  ElementDimension: 3
  /tmp/fission180_sim_zt_0nf1c/SimModel_Geometry.brep
  /tmp/fission180_sim_zt_0nf1c/SimModel_Mesh.unv
  /tmp/fission180_sim_zt_0nf1c/shape2mesh.geo

[Fission 180] simulation Study 1 - Static Stress solved: 24539 nodes, max von Mises 165.7 MPa, max displacement 0.1981 mm

[Fission 180] simulation Study 1 - Static Stress solved: 24539 nodes, max von Mises 34.92 MPa, max displacement 0.05719 mm
/home/user/Fission-180/.fission180-cache/freecad/squashfs-root/AppRun: line 34: 28985 Killed                  "${MAIN}" "$@"
```

## cut: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, the estimate on cubes sees no part that is strong enough; it starts with half of the space and the study decides: Even the whole part only reaches a safety factor of about 1.8, not 2.6: use a stronger material, a smaller load or more room.
[Fission 180] Generative Study 1: outcome 1, a search for 40 g
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 12451 nodes, max von Mises 187.1 MPa, max displacement 0.4787 mm
[Fission 180] simulation Study 1 - Static Stress solved: 12451 nodes, max von Mises 54.71 MPa, max displacement 0.1026 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29428 nodes, max von Mises 226.7 MPa, max displacement 0.4788 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29428 nodes, max von Mises 52.34 MPa, max displacement 0.1027 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.53 (estimate 1.81), movement 0.4788 mm (estimate 0.4118), 40.14 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 180.6 MPa, is at 3.98, -0.424, 10 (0.000032 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 45.33 g, the same shape
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 13030 nodes, max von Mises 195.8 MPa, max displacement 0.3699 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13030 nodes, max von Mises 35.86 MPa, max displacement 0.06722 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27593 nodes, max von Mises 230.8 MPa, max displacement 0.37 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27593 nodes, max von Mises 35.9 MPa, max displacement 0.06722 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 38508 nodes, max von Mises 300.8 MPa, max displacement 0.3706 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38508 nodes, max von Mises 38.65 MPa, max displacement 0.06745 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.122, 0.171, before 0.293, 0.348
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 1.72, before 2.06
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 1.72 (estimate 1.81), movement 0.3706 mm (estimate 0.4118), 45.33 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 160.8 MPa, is at 4, 0.19, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 49.24 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 49.24 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 16132 nodes, max von Mises 209.5 MPa, max displacement 0.332 mm
[Fission 180] simulation Study 1 - Static Stress solved: 16132 nodes, max von Mises 36.6 MPa, max displacement 0.05227 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29753 nodes, max von Mises 249.4 MPa, max displacement 0.332 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29753 nodes, max von Mises 36.58 MPa, max displacement 0.05227 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 50233 nodes, max von Mises 331.8 MPa, max displacement 0.3325 mm
[Fission 180] simulation Study 1 - Static Stress solved: 50233 nodes, max von Mises 36.8 MPa, max displacement 0.05241 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.118, 0.196, before 0.25, 0.384
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.36, before 2.35
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 2: safety factor 2.35 (estimate 1.78), movement 0.3325 mm (estimate 0.3572), 49.69 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.5 MPa, is at 3.96, 0.557, 10 (0.000029 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 48.62 g, the same shape
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 15059 nodes, max von Mises 177.9 MPa, max displacement 0.3341 mm
[Fission 180] simulation Study 1 - Static Stress solved: 15059 nodes, max von Mises 36.32 MPa, max displacement 0.05383 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30634 nodes, max von Mises 249 MPa, max displacement 0.3342 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30634 nodes, max von Mises 36.57 MPa, max displacement 0.05381 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 50098 nodes, max von Mises 328.5 MPa, max displacement 0.3345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 50098 nodes, max von Mises 36.71 MPa, max displacement 0.05396 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.116, 0.189, before 0.259, 0.388
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.35, before 2.37
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 2: safety factor 2.35 (estimate 1.78), movement 0.3345 mm (estimate 0.3572), 48.84 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.7 MPa, is at 3.97, -0.507, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.8 g, the same shape
KEPT inputs of make-5
[Fission 180] simulation Study 1 - Static Stress solved: 13062 nodes, max von Mises 192.2 MPa, max displacement 0.3372 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13062 nodes, max von Mises 36.2 MPa, max displacement 0.05926 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27625 nodes, max von Mises 252.5 MPa, max displacement 0.3373 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27625 nodes, max von Mises 36.53 MPa, max displacement 0.0593 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 40906 nodes, max von Mises 314.2 MPa, max displacement 0.3377 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40906 nodes, max von Mises 36.91 MPa, max displacement 0.05944 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.0958, 0.125, before 0.252, 0.332
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.35, before 2.36
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 2: safety factor 2.35 (estimate 1.78), movement 0.3377 mm (estimate 0.3572), 46.84 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.4 MPa, is at 4, -0.0518, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 43.82 g, the same shape
KEPT inputs of make-6
[Fission 180] Generative Study 1: outcome 1, shape 2 cannot be made 43.82 g heavy (46.84 g was checked)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] the form: form of 662 faces: valid True, 1 solids, volume 0.00 % off, holes -2 of -2
[Fission 180] simulation Study 1 - Static Stress solved: 13272 nodes, max von Mises 186.6 MPa, max displacement 0.338 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13272 nodes, max von Mises 36.27 MPa, max displacement 0.05974 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28927 nodes, max von Mises 235.1 MPa, max displacement 0.3381 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28927 nodes, max von Mises 36.52 MPa, max displacement 0.05966 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: done in 890 s
generative real task Cutting along Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 890 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04684195685757863, 'safety': 2.3516407935015566, 'movement': 0.3376944191305775, 'stress': 117.36486318943308, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'One outline all through.'}}
generative real ok Outcome 1: one valid closed solid 65 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so One outline all through.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.0 s, 17349 mm3 (the outcome: 17349)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form cut, Outcome 1: As an editable form: safety factor 2.37, 46.74 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 3.1 s, 17313 mm3 (the outcome: 17349)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 1.65 MB
generative real done 21
```

## mill: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 22720 nodes, max von Mises 183.9 MPa, max displacement 0.2092 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22720 nodes, max von Mises 36.27 MPa, max displacement 0.04385 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38525 nodes, max von Mises 219.7 MPa, max displacement 0.2093 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38525 nodes, max von Mises 36.46 MPa, max displacement 0.04386 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 62576 nodes, max von Mises 263.6 MPa, max displacement 0.21 mm
[Fission 180] simulation Study 1 - Static Stress solved: 62576 nodes, max von Mises 36.71 MPa, max displacement 0.0439 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.161, 0.209, before 0.388, 0.355
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.42, before 2.4
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.4 (estimate 2.67), movement 0.21 mm (estimate 0.189), 72.41 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.134, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 115 MPa, is at 4, 0.199, 0 (0.000027 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 61.55 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 61.55 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 25028 nodes, max von Mises 184.2 MPa, max displacement 0.2068 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25028 nodes, max von Mises 36.4 MPa, max displacement 0.04409 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41301 nodes, max von Mises 224.2 MPa, max displacement 0.2069 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41301 nodes, max von Mises 36.57 MPa, max displacement 0.04411 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 63543 nodes, max von Mises 283.7 MPa, max displacement 0.2077 mm
[Fission 180] simulation Study 1 - Static Stress solved: 63543 nodes, max von Mises 36.82 MPa, max displacement 0.04417 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.159, 0.168, before 0.363, 0.38
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.4, before 2.35
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.35 (estimate 2.57), movement 0.2077 mm (estimate 0.2035), 61.61 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.22, too thin 0.0754, met True: 8 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.5 MPa, is at 3.98, 0.398, 0 (0.00002 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 52.37 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 52.37 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 25347 nodes, max von Mises 188.9 MPa, max displacement 0.2345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25347 nodes, max von Mises 35.43 MPa, max displacement 0.05393 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42779 nodes, max von Mises 232.6 MPa, max displacement 0.2345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42779 nodes, max von Mises 35.73 MPa, max displacement 0.05394 mm
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 64922 nodes, max von Mises 296.8 MPa, max displacement 0.2355 mm
[Fission 180] simulation Study 1 - Static Stress solved: 64922 nodes, max von Mises 35.72 MPa, max displacement 0.05402 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.16, 0.516, before 0.345, 0.801
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked again with a finer mesh: safety factor 2.28, before 2.31
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.28 (estimate 2.45), movement 0.2355 mm (estimate 0.236), 52.4 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 121 MPa, is at 3.93, 0.76, 0 (0.000014 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] the form: form of 696 faces: valid True, 1 solids, volume 0.02 % off, holes -2 of -2
[Fission 180] simulation Study 1 - Static Stress solved: 20199 nodes, max von Mises 185.2 MPa, max displacement 0.2348 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20199 nodes, max von Mises 35.52 MPa, max displacement 0.05396 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36840 nodes, max von Mises 238.7 MPa, max displacement 0.2349 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36840 nodes, max von Mises 35.76 MPa, max displacement 0.05398 mm
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: done in 1403 s
generative real task Milling from +Z, -Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 1403 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.05239564280213578, 'safety': 2.281342034696375, 'movement': 0.23548339649649136, 'stress': 120.9814204982783, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'The cutter reaches everything.'}}
generative real ok Outcome 1: one valid closed solid 1391 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so The cutter reaches everything.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.1 s, 19406 mm3 (the outcome: 19406)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form mill, Outcome 1: As an editable form: safety factor 2.31, 52.36 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 7.2 s, 19391 mm3 (the outcome: 19406)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 6.73 MB
generative real done 21
```

## cut2: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, the estimate on cubes sees no part that is strong enough; it starts with half of the space and the study decides: Even the whole part only reaches a safety factor of about 1.8, not 2.6: use a stronger material, a smaller load or more room.
[Fission 180] Generative Study 1: outcome 1, a search for 40 g
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 12451 nodes, max von Mises 187.1 MPa, max displacement 0.4787 mm
[Fission 180] simulation Study 1 - Static Stress solved: 12451 nodes, max von Mises 54.71 MPa, max displacement 0.1026 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29428 nodes, max von Mises 226.7 MPa, max displacement 0.4788 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29428 nodes, max von Mises 52.34 MPa, max displacement 0.1027 mm
[Fission 180] shape check: Load Case 1: safety factor 1.528, 180.6 MPa at 3.977, -0.4243, 10, at the edge of what Fixed 1 holds (there 226.7 MPa, grown 1.17 times); elements 0.235 mm there, evenness 0.23
[Fission 180] shape check: Aside: safety factor 5.273, 52.34 MPa at 20.21, 7.659, 1.429, away from held edges; elements 1.36 mm there, evenness 0.15
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.53 (estimate 1.81), movement 0.4788 mm (estimate 0.4118), 40.14 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 180.6 MPa, is at 3.98, -0.424, 10 (0.000032 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 45.33 g, the same shape
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 13030 nodes, max von Mises 195.8 MPa, max displacement 0.3699 mm
[Fission 180] simulation Study 1 - Static Stress solved: 13030 nodes, max von Mises 35.86 MPa, max displacement 0.06722 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27593 nodes, max von Mises 230.8 MPa, max displacement 0.37 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27593 nodes, max von Mises 35.9 MPa, max displacement 0.06722 mm
[Fission 180] shape check: Load Case 1: safety factor 2.059, 134 MPa at 3.997, 0.1529, 0, at the edge of what Fixed 1 holds (there 230.8 MPa, grown 1.17 times); elements 0.293 mm there, evenness 0.3
[Fission 180] shape check: Aside: safety factor 7.688, 35.9 MPa at 1.399, 3.748, 10, at the edge of what Fixed 1 holds (there 35.9 MPa, grown 1.01 times); elements 0.348 mm there, evenness 0.38
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 40801 nodes, max von Mises 304.5 MPa, max displacement 0.3706 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40801 nodes, max von Mises 38.69 MPa, max displacement 0.06743 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.606, 0.113, 0.386, 0.17, before 1.24, 0.293, 0.632, 0.348
[Fission 180] shape check: Load Case 1: safety factor 1.719, 160.5 MPa at 3.999, 0.0634, 0, at the edge of what Fixed 1 holds (there 304.5 MPa, grown 1.17 times); elements 0.107 mm there, evenness 0.38
[Fission 180] shape check: Aside: safety factor 7.133, 38.69 MPa at 20.01, 5.311, 5.539, away from held edges; elements 0.761 mm there, evenness 0.22
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.06, 1.72
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 1.72 (estimate 1.81), movement 0.3706 mm (estimate 0.4118), 45.33 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.0333, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 160.5 MPa, is at 4, 0.0634, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 49.21 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 49.21 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 15559 nodes, max von Mises 186.5 MPa, max displacement 0.3319 mm
[Fission 180] simulation Study 1 - Static Stress solved: 15559 nodes, max von Mises 36.45 MPa, max displacement 0.05219 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30966 nodes, max von Mises 228.1 MPa, max displacement 0.332 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30966 nodes, max von Mises 36.61 MPa, max displacement 0.05221 mm
[Fission 180] shape check: Load Case 1: safety factor 2.388, 115.6 MPa at 3.924, -0.7754, 0, at the edge of what Fixed 1 holds (there 228.1 MPa, grown 1.21 times); elements 0.336 mm there, evenness 0.44
[Fission 180] shape check: Aside: safety factor 7.54, 36.61 MPa at 1.356, -3.763, 10, at the edge of what Fixed 1 holds (there 36.61 MPa, grown 1.01 times); elements 0.353 mm there, evenness 0.39
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 54986 nodes, max von Mises 295.2 MPa, max displacement 0.3325 mm
[Fission 180] simulation Study 1 - Static Stress solved: 54986 nodes, max von Mises 36.82 MPa, max displacement 0.05236 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.466, 0.171, 0.418, 0.137, before 0.762, 0.336, 0.727, 0.353
[Fission 180] shape check: Load Case 1: safety factor 2.344, 117.7 MPa at 3.997, -0.1537, 0, at the edge of what Fixed 1 holds (there 295.2 MPa, grown 1.21 times); elements 0.144 mm there, evenness 0.24
[Fission 180] shape check: Aside: safety factor 7.497, 36.82 MPa at 1.459, -3.724, 10, at the edge of what Fixed 1 holds (there 36.82 MPa, grown 1.01 times); elements 0.14 mm there, evenness 0.33
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.39, 2.34
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 2: safety factor 2.34 (estimate 1.78), movement 0.3325 mm (estimate 0.3572), 49.66 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.7 MPa, is at 4, -0.154, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 48.62 g, the same shape
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 15029 nodes, max von Mises 194.4 MPa, max displacement 0.3341 mm
[Fission 180] simulation Study 1 - Static Stress solved: 15029 nodes, max von Mises 36.18 MPa, max displacement 0.05378 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30264 nodes, max von Mises 247 MPa, max displacement 0.3341 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30264 nodes, max von Mises 36.55 MPa, max displacement 0.05375 mm
[Fission 180] shape check: Load Case 1: safety factor 2.398, 115.1 MPa at 3.978, -0.4149, 10, at the edge of what Fixed 1 holds (there 247 MPa, grown 1.21 times); elements 0.24 mm there, evenness 0.27
[Fission 180] shape check: Aside: safety factor 7.552, 36.55 MPa at 1.496, 3.71, 10, at the edge of what Fixed 1 holds (there 36.55 MPa, grown 1.01 times); elements 0.343 mm there, evenness 0.31
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 51356 nodes, max von Mises 310.4 MPa, max displacement 0.3346 mm
[Fission 180] simulation Study 1 - Static Stress solved: 51356 nodes, max von Mises 36.82 MPa, max displacement 0.05396 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.412, 0.123, 0.398, 0.149, before 0.655, 0.24, 0.661, 0.343
[Fission 180] shape check: Load Case 1: safety factor 2.366, 116.6 MPa at 3.986, -0.3321, 10, at the edge of what Fixed 1 holds (there 310.4 MPa, grown 1.21 times); elements 0.117 mm there, evenness 0.21
[Fission 180] shape check: Aside: safety factor 7.496, 36.82 MPa at 1.647, 3.645, 10, at the edge of what Fixed 1 holds (there 36.82 MPa, grown 1.01 times); elements 0.152 mm there, evenness 0.41
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.4, 2.37
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 2: safety factor 2.37 (estimate 1.78), movement 0.3346 mm (estimate 0.3572), 48.85 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 116.6 MPa, is at 3.99, -0.332, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 43.96 g, the same shape
KEPT inputs of make-5
[Fission 180] Generative Study 1: outcome 1, shape 2 cannot be made 43.96 g heavy (48.85 g was checked)
[Fission 180] Generative Study 1: outcome 1, next: 46.34 g, the same shape
KEPT inputs of make-6
[Fission 180] simulation Study 1 - Static Stress solved: 12044 nodes, max von Mises 204.5 MPa, max displacement 0.3408 mm
[Fission 180] simulation Study 1 - Static Stress solved: 12044 nodes, max von Mises 37.39 MPa, max displacement 0.06035 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26444 nodes, max von Mises 234.6 MPa, max displacement 0.3409 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26444 nodes, max von Mises 36.53 MPa, max displacement 0.06038 mm
[Fission 180] shape check: Load Case 1: safety factor 2.367, 116.6 MPa at 3.995, 0.1962, 0, at the edge of what Fixed 1 holds (there 234.6 MPa, grown 1.17 times); elements 0.3 mm there, evenness 0.34
[Fission 180] shape check: Aside: safety factor 7.556, 36.53 MPa at 25, 5, 7.5, away from held edges; elements 3.31 mm there, evenness 0.072
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 40624 nodes, max von Mises 301.6 MPa, max displacement 0.3415 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40624 nodes, max von Mises 36.6 MPa, max displacement 0.06071 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.515, 0.141, 1.65, before 0.769, 0.3, 3.31
[Fission 180] shape check: Load Case 1: safety factor 2.357, 117.1 MPa at 3.983, 0.3708, 0, at the edge of what Fixed 1 holds (there 301.6 MPa, grown 1.17 times); elements 0.122 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 7.542, 36.6 MPa at 1.486, -3.714, 0, at the edge of what Fixed 1 holds (there 36.6 MPa, grown 1.01 times); elements 0.329 mm there, evenness 0.31
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.37, 2.36
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 2: safety factor 2.36 (estimate 1.78), movement 0.3415 mm (estimate 0.3572), 46.46 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.1 MPa, is at 3.98, 0.371, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 45.19 g, the same shape
KEPT inputs of make-7
[Fission 180] simulation Study 1 - Static Stress solved: 12558 nodes, max von Mises 190.4 MPa, max displacement 0.3542 mm
[Fission 180] simulation Study 1 - Static Stress solved: 12558 nodes, max von Mises 37.54 MPa, max displacement 0.0626 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28662 nodes, max von Mises 230 MPa, max displacement 0.3544 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28662 nodes, max von Mises 36.5 MPa, max displacement 0.0627 mm
[Fission 180] shape check: Load Case 1: safety factor 2.382, 115.9 MPa at 3.996, -0.1733, 10, at the edge of what Fixed 1 holds (there 230 MPa, grown 1.21 times); elements 0.312 mm there, evenness 0.33
[Fission 180] shape check: Aside: safety factor 7.561, 36.5 MPa at 1.459, 3.724, 10, at the edge of what Fixed 1 holds (there 36.5 MPa, grown 1.01 times); elements 0.373 mm there, evenness 0.39
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 40737 nodes, max von Mises 306.9 MPa, max displacement 0.355 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40737 nodes, max von Mises 36.71 MPa, max displacement 0.06306 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.488, 0.125, 0.516, 0.212, before 0.693, 0.312, 0.849, 0.373
[Fission 180] shape check: Load Case 1: safety factor 2.351, 117.4 MPa at 3.997, -0.1469, 10, at the edge of what Fixed 1 holds (there 306.9 MPa, grown 1.21 times); elements 0.125 mm there, evenness 0.22
[Fission 180] shape check: Aside: safety factor 7.518, 36.71 MPa at 1.756, 3.594, 10, at the edge of what Fixed 1 holds (there 36.71 MPa, grown 1.01 times); elements 0.173 mm there, evenness 0.29
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.38, 2.35
[Fission 180] Generative Study 1: outcome 1, body 6 of shape 2: safety factor 2.35 (estimate 1.78), movement 0.355 mm (estimate 0.3572), 45.27 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.19, met True: 19 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.4 MPa, is at 4, -0.147, 10 (0.0000016 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0.007 %, solid 0 %, the kept bodies' own 0 %
[Fission 180] the form: form of 668 faces: valid True, 1 solids, volume 0.03 % off, holes -2 of -2
[Fission 180] simulation Study 1 - Static Stress solved: 10447 nodes, max von Mises 257.6 MPa, max displacement 0.3545 mm
[Fission 180] simulation Study 1 - Static Stress solved: 10447 nodes, max von Mises 42.34 MPa, max displacement 0.0632 mm
[Fission 180] simulation Study 1 - Static Stress solved: 23565 nodes, max von Mises 304.4 MPa, max displacement 0.3547 mm
[Fission 180] simulation Study 1 - Static Stress solved: 23565 nodes, max von Mises 36.69 MPa, max displacement 0.06325 mm
[Fission 180] shape check: Load Case 1: safety factor 2.368, 116.5 MPa at 3.424, -2.068, 0, at the edge of what Fixed 1 holds (there 195.8 MPa, grown 1.13 times); elements 0.329 mm there, evenness 0.068
[Fission 180] shape check: Aside: safety factor 7.523, 36.69 MPa at 1.464, 3.722, 0, at the edge of what Fixed 1 holds (there 36.69 MPa, grown 1.01 times); elements 0.303 mm there, evenness 0.13
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: done in 903 s
generative real task Cutting along Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 903 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04527371820313826, 'safety': 2.350853405999459, 'movement': 0.3550207911788695, 'stress': 117.40417301037932, 'state': 'meets', 'why': '', 'make': {'area': 0.46519646131995257, 'kept': 0.0, 'level': 0, 'share': 6.995902861698127e-05, 'words': 'One outline all through.'}}
generative real ok Outcome 1: one valid closed solid 62 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so One outline all through.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.0 s, 16768 mm3 (the outcome: 16768)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form cut, Outcome 1: As an editable form: safety factor 2.37, 45.2 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 3.7 s, 16741 mm3 (the outcome: 16768)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 2.41 MB
generative real done 21
wrapper done 911 s
```

## print: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 20977 nodes, max von Mises 174 MPa, max displacement 0.1935 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20977 nodes, max von Mises 36.54 MPa, max displacement 0.05169 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36230 nodes, max von Mises 228.3 MPa, max displacement 0.1941 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36230 nodes, max von Mises 36.89 MPa, max displacement 0.05175 mm
[Fission 180] shape check: Load Case 1: safety factor 2.593, 106.4 MPa at 3.995, -0.1994, 10, at the edge of what Fixed 1 holds (there 228.3 MPa, grown 1.21 times); elements 0.308 mm there, evenness 0.27
[Fission 180] shape check: Aside: safety factor 7.481, 36.89 MPa at 1.083, 3.85, 0, at the edge of what Fixed 1 holds (there 36.89 MPa, grown 1.01 times); elements 0.441 mm there, evenness 0.2
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.59 (estimate 3.02), movement 0.1941 mm (estimate 0.1964), 55.02 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.109, met True: 11 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 106.4 MPa, is at 4, -0.199, 10 (0.000027 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.76 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 46.76 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 27209 nodes, max von Mises 176.8 MPa, max displacement 0.2175 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27209 nodes, max von Mises 41.31 MPa, max displacement 0.06822 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42529 nodes, max von Mises 228.3 MPa, max displacement 0.2178 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42529 nodes, max von Mises 41.9 MPa, max displacement 0.06827 mm
[Fission 180] shape check: Load Case 1: safety factor 2.295, 120.2 MPa at 3.957, 0.5841, 10, at the edge of what Fixed 1 holds (there 228.3 MPa, grown 1.26 times); elements 0.385 mm there, evenness 0.24
[Fission 180] shape check: Aside: safety factor 6.587, 41.9 MPa at 1.461, 3.724, 0, at the edge of what Fixed 1 holds (there 41.9 MPa, grown 1.02 times); elements 0.36 mm there, evenness 0.33
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 52035 nodes, max von Mises 287.9 MPa, max displacement 0.2184 mm
[Fission 180] simulation Study 1 - Static Stress solved: 52035 nodes, max von Mises 42.51 MPa, max displacement 0.06853 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.332, 0.167, 0.344, 0.184, before 0.565, 0.385, 0.596, 0.36
[Fission 180] shape check: Load Case 1: safety factor 2.276, 121.3 MPa at 3.971, 0.4763, 10, at the edge of what Fixed 1 holds (there 287.9 MPa, grown 1.26 times); elements 0.172 mm there, evenness 0.31
[Fission 180] shape check: Aside: safety factor 6.492, 42.51 MPa at 1.55, 3.688, 0, at the edge of what Fixed 1 holds (there 42.51 MPa, grown 1.02 times); elements 0.169 mm there, evenness 0.36
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.3, 2.28
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.28 (estimate 2.53), movement 0.2184 mm (estimate 0.2031), 46.67 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.0422, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 121.3 MPa, is at 3.97, 0.476, 10 (0.000041 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 39.67 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 39.67 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 25791 nodes, max von Mises 183.7 MPa, max displacement 0.2764 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25791 nodes, max von Mises 84.52 MPa, max displacement 0.1005 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42308 nodes, max von Mises 238.9 MPa, max displacement 0.2769 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42308 nodes, max von Mises 84.94 MPa, max displacement 0.1006 mm
[Fission 180] shape check: Load Case 1: safety factor 1.575, 175.3 MPa at 3.995, -0.1935, 10, at the edge of what Fixed 1 holds (there 238.9 MPa, grown 1.28 times); elements 0.305 mm there, evenness 0.37
[Fission 180] shape check: Aside: safety factor 3.249, 84.94 MPa at 45.99, 4.171, 10.27, away from held edges; elements 1.32 mm there, evenness 0.063
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 1.57 (estimate 2.44), movement 0.2769 mm (estimate 0.2915), 39.61 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.02, too thin 0.0894, met True: 9 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 175.3 MPa, is at 4, -0.194, 10 (0.000017 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 44.28 g, the same shape
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 26758 nodes, max von Mises 186.6 MPa, max displacement 0.2465 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26758 nodes, max von Mises 54 MPa, max displacement 0.07836 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42381 nodes, max von Mises 247.4 MPa, max displacement 0.2466 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42381 nodes, max von Mises 53.9 MPa, max displacement 0.07836 mm
[Fission 180] shape check: Load Case 1: safety factor 2.27, 121.6 MPa at 3.995, -0.1987, 10, at the edge of what Fixed 1 holds (there 247.4 MPa, grown 1.23 times); elements 0.292 mm there, evenness 0.29
[Fission 180] shape check: Aside: safety factor 5.12, 53.9 MPa at 40.33, 6.523, 1.162, away from held edges; elements 1.95 mm there, evenness 0.33
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 52177 nodes, max von Mises 327.6 MPa, max displacement 0.2478 mm
[Fission 180] simulation Study 1 - Static Stress solved: 52177 nodes, max von Mises 60.05 MPa, max displacement 0.07874 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.403, 0.11, 0.719, before 1.08, 0.292, 1.95
[Fission 180] shape check: Load Case 1: safety factor 2.053, 134.4 MPa at 3.994, -0.2131, 10, at the edge of what Fixed 1 holds (there 327.6 MPa, grown 1.23 times); elements 0.11 mm there, evenness 0.33
[Fission 180] shape check: Aside: safety factor 4.597, 60.05 MPa at 39.91, 6.741, 0.7603, away from held edges; elements 0.754 mm there, evenness 0.33
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 58477 nodes, max von Mises 445.1 MPa, max displacement 0.2482 mm
[Fission 180] simulation Study 1 - Static Stress solved: 58477 nodes, max von Mises 75.95 MPa, max displacement 0.07881 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.254, 0.0472, 0.33, before 0.439, 0.11, 0.754
[Fission 180] shape check: Load Case 1: safety factor 2.038, 135.4 MPa at 3.995, -0.1919, 10, at the edge of what Fixed 1 holds (there 445.1 MPa, grown 1.23 times); elements 0.0457 mm there, evenness 0.41
[Fission 180] shape check: Aside: safety factor 3.634, 75.95 MPa at 39.77, 6.884, 0.8958, away from held edges; elements 0.335 mm there, evenness 0.37
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.27, 2.05, 2.04
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 3: safety factor 2.04 (estimate 2.44), movement 0.2482 mm (estimate 0.2915), 44.22 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.02, too thin 0.0894, met True: 9 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 135.4 MPa, is at 4, -0.192, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 1.09 %, solid 1.05 %, the kept bodies' own 9.1 %
[Fission 180] the form: form of 694 faces: valid True, 1 solids, volume 0.01 % off, holes -6 of -6
[Fission 180] simulation Study 1 - Static Stress solved: 23546 nodes, max von Mises 205.2 MPa, max displacement 0.2477 mm
[Fission 180] simulation Study 1 - Static Stress solved: 23546 nodes, max von Mises 85.07 MPa, max displacement 0.07932 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38534 nodes, max von Mises 245 MPa, max displacement 0.2481 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38534 nodes, max von Mises 85.55 MPa, max displacement 0.0794 mm
[Fission 180] shape check: Load Case 1: safety factor 1.941, 142.2 MPa at 3.957, -0.5855, 10, at the edge of what Fixed 1 holds (there 245 MPa, grown 1.15 times); elements 0.312 mm there, evenness 0.32
[Fission 180] shape check: Aside: safety factor 3.226, 85.55 MPa at 40.65, -6.31, 7.303, away from held edges; elements 0.156 mm there, evenness 0.25
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: done in 1557 s
generative real task 3D print, up +Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 1558 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.044223983370296, 'safety': 2.038383890652226, 'movement': 0.2481860028657905, 'stress': 135.40138404041633, 'state': 'meets', 'why': '', 'make': {'area': 83.91583007718008, 'kept': 0.09106328413947111, 'level': 0, 'share': 0.010907408482806039, 'words': '1.1 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 9.1 % more.'}}
generative real ok Outcome 1: one valid closed solid 1647 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so 1.1 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 9.1 % more.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.1 s, 16379 mm3 (the outcome: 16379)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form print, Outcome 1: As an editable form: safety factor 1.94, 44.15 g. That is below the 2 that was asked: make it a little thicker, or take the solid body.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 13.7 s, 16350 mm3 (the outcome: 16379)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 9.89 MB
generative real done 21
wrapper done 1588 s
```

## free: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 19805 nodes, max von Mises 183.9 MPa, max displacement 0.1962 mm
[Fission 180] simulation Study 1 - Static Stress solved: 19805 nodes, max von Mises 36.12 MPa, max displacement 0.04301 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36337 nodes, max von Mises 226.6 MPa, max displacement 0.1964 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36337 nodes, max von Mises 36.51 MPa, max displacement 0.04303 mm
[Fission 180] shape check: Load Case 1: safety factor 2.414, 114.3 MPa at 3.98, 0.3983, 10, at the edge of what Fixed 1 holds (there 226.6 MPa, grown 1.2 times); elements 0.346 mm there, evenness 0.2
[Fission 180] shape check: Aside: safety factor 7.56, 36.51 MPa at 1.461, -3.724, 0, at the edge of what Fixed 1 holds (there 36.51 MPa, grown 1.01 times); elements 0.374 mm there, evenness 0.35
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 83707 nodes, max von Mises 274.8 MPa, max displacement 0.1977 mm
[Fission 180] simulation Study 1 - Static Stress solved: 83707 nodes, max von Mises 36.72 MPa, max displacement 0.04314 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.433, 0.162, 0.353, 0.151, before 0.708, 0.346, 0.631, 0.374
[Fission 180] shape check: Load Case 1: safety factor 2.404, 114.8 MPa at 3.996, -0.173, 10, at the edge of what Fixed 1 holds (there 274.8 MPa, grown 1.2 times); elements 0.187 mm there, evenness 0.13
[Fission 180] shape check: Aside: safety factor 7.517, 36.72 MPa at 1.481, -3.716, 0, at the edge of what Fixed 1 holds (there 36.72 MPa, grown 1.01 times); elements 0.151 mm there, evenness 0.4
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.41, 2.4
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.4 (estimate 2.68), movement 0.1977 mm (estimate 0.1717), 75.75 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.128, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 114.8 MPa, is at 4, -0.173, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 64.39 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 64.39 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 29825 nodes, max von Mises 163 MPa, max displacement 0.1937 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29825 nodes, max von Mises 36.64 MPa, max displacement 0.04372 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49413 nodes, max von Mises 232.3 MPa, max displacement 0.1939 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49413 nodes, max von Mises 36.66 MPa, max displacement 0.04371 mm
[Fission 180] shape check: Load Case 1: safety factor 2.426, 113.7 MPa at 3.98, -0.3983, 0, at the edge of what Fixed 1 holds (there 232.3 MPa, grown 1.29 times); elements 0.329 mm there, evenness 0.22
[Fission 180] shape check: Aside: safety factor 7.529, 36.66 MPa at 1.461, 3.724, 10, at the edge of what Fixed 1 holds (there 36.66 MPa, grown 1.01 times); elements 0.354 mm there, evenness 0.22
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 82108 nodes, max von Mises 288.3 MPa, max displacement 0.1947 mm
[Fission 180] simulation Study 1 - Static Stress solved: 82108 nodes, max von Mises 36.8 MPa, max displacement 0.04383 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.398, 0.152, 0.341, 0.179, before 0.68, 0.329, 0.656, 0.354
[Fission 180] shape check: Load Case 1: safety factor 2.371, 116.4 MPa at 3.992, 0.2468, 0, at the edge of what Fixed 1 holds (there 288.3 MPa, grown 1.29 times); elements 0.157 mm there, evenness 0.32
[Fission 180] shape check: Aside: safety factor 7.499, 36.8 MPa at 1.565, 3.681, 10, at the edge of what Fixed 1 holds (there 36.8 MPa, grown 1.01 times); elements 0.185 mm there, evenness 0.24
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.43, 2.37
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.37 (estimate 2.63), movement 0.1947 mm (estimate 0.1804), 64.19 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.25, too thin 0.0857, met True: 9 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 116.4 MPa, is at 3.99, 0.247, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a sliver of a face
[Fission 180] Generative Study 1: outcome 1, next: 54.56 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 54.56 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 26235 nodes, max von Mises 193 MPa, max displacement 0.2138 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26235 nodes, max von Mises 35.37 MPa, max displacement 0.05267 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42591 nodes, max von Mises 230 MPa, max displacement 0.2139 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42591 nodes, max von Mises 35.55 MPa, max displacement 0.05269 mm
[Fission 180] shape check: Load Case 1: safety factor 2.283, 120.9 MPa at 3.878, -0.9784, 10, at the edge of what Fixed 1 holds (there 230 MPa, grown 1.16 times); elements 0.306 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 7.763, 35.55 MPa at 2.115, 3.395, 5.14, away from held edges; elements 0.729 mm there, evenness 0.19
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 69935 nodes, max von Mises 312.4 MPa, max displacement 0.2149 mm
[Fission 180] simulation Study 1 - Static Stress solved: 69935 nodes, max von Mises 35.72 MPa, max displacement 0.05283 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.48, 0.139, 0.339, before 0.642, 0.306, 0.729
[Fission 180] shape check: Load Case 1: safety factor 2.294, 120.3 MPa at 3.971, -0.4784, 10, at the edge of what Fixed 1 holds (there 312.4 MPa, grown 1.16 times); elements 0.123 mm there, evenness 0.31
[Fission 180] shape check: Aside: safety factor 7.728, 35.72 MPa at 2.339, -3.245, 7.553, away from held edges; elements 0.727 mm there, evenness 0.16
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.28, 2.29
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.28 (estimate 2.47), movement 0.2149 mm (estimate 0.2111), 54.57 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.0696, met True: 7 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 120.9 MPa, is at 3.88, -0.978, 10 (0 mm from the surface of Left)
[Fission 180] the form: form of 680 faces: The form crosses itself at 25 of its faces, so it is no solid but a surface body. Edit the form and pull those faces apart: then it is a solid again.; form of 620 faces: valid True, 1 solids, volume 0.08 % off, holes -4 of -4
[Fission 180] simulation Study 1 - Static Stress solved: 21929 nodes, max von Mises 174.2 MPa, max displacement 0.2134 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21929 nodes, max von Mises 35.54 MPa, max displacement 0.05266 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38596 nodes, max von Mises 232 MPa, max displacement 0.2138 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38596 nodes, max von Mises 35.67 MPa, max displacement 0.05274 mm
[Fission 180] shape check: Load Case 1: safety factor 2.304, 119.8 MPa at 3.882, 0.9659, 10, at the edge of what Fixed 1 holds (there 232 MPa, grown 1.29 times); elements 0.314 mm there, evenness 0.37
[Fission 180] shape check: Aside: safety factor 7.737, 35.67 MPa at 1.909, 3.515, 4.31, away from held edges; elements 0.834 mm there, evenness 0.26
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: done in 1485 s
generative real task Unrestricted {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 1486 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.054573900024772706, 'safety': 2.2827013763547135, 'movement': 0.2148798691181421, 'stress': 120.9093764339641, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1393 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.2 s, 20213 mm3 (the outcome: 20213)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form free, Outcome 1: As an editable form: safety factor 2.3, 54.42 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 8.1 s, 20156 mm3 (the outcome: 20213)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 6.70 MB
generative real done 20
wrapper done 1505 s
```

## free2: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 19805 nodes, max von Mises 183.9 MPa, max displacement 0.1962 mm
[Fission 180] simulation Study 1 - Static Stress solved: 19805 nodes, max von Mises 36.12 MPa, max displacement 0.04301 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36337 nodes, max von Mises 226.6 MPa, max displacement 0.1964 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36337 nodes, max von Mises 36.51 MPa, max displacement 0.04303 mm
[Fission 180] shape check: Load Case 1: safety factor 2.414, 114.3 MPa at 3.98, 0.3983, 10, at the edge of what Fixed 1 holds (there 226.6 MPa, grown 1.2 times); elements 0.346 mm there, evenness 0.2
[Fission 180] shape check: Aside: safety factor 7.56, 36.51 MPa at 1.461, -3.724, 0, at the edge of what Fixed 1 holds (there 36.51 MPa, grown 1.01 times); elements 0.374 mm there, evenness 0.35
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 83707 nodes, max von Mises 274.8 MPa, max displacement 0.1977 mm
[Fission 180] simulation Study 1 - Static Stress solved: 83707 nodes, max von Mises 36.72 MPa, max displacement 0.04314 mm
[Fission 180] shape check: Load Case 1: safety factor 2.404, 114.8 MPa at 3.996, -0.173, 10, at the edge of what Fixed 1 holds (there 274.8 MPa, grown 1.2 times); elements 0.187 mm there, evenness 0.13
[Fission 180] shape check: Aside: safety factor 7.517, 36.72 MPa at 1.481, -3.716, 0, at the edge of what Fixed 1 holds (there 36.72 MPa, grown 1.01 times); elements 0.151 mm there, evenness 0.4
[Fission 180] shape check: elements at 4.875, 0.65, 0.4631: 0.433 mm, before 0.708: finer
[Fission 180] shape check: elements at 3.98, 0.3983, 10: 0.162 mm, before 0.346: finer
[Fission 180] shape check: elements at 1.735, -3.604, 7.016: 0.353 mm, before 0.631: finer
[Fission 180] shape check: elements at 1.461, -3.724, 0: 0.151 mm, before 0.374: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.41, 2.4
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.4 (estimate 2.68), movement 0.1977 mm (estimate 0.1717), 75.75 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.128, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 114.8 MPa, is at 4, -0.173, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 64.39 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 64.39 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 29825 nodes, max von Mises 163 MPa, max displacement 0.1937 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29825 nodes, max von Mises 36.64 MPa, max displacement 0.04372 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49413 nodes, max von Mises 232.3 MPa, max displacement 0.1939 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49413 nodes, max von Mises 36.66 MPa, max displacement 0.04371 mm
[Fission 180] shape check: Load Case 1: safety factor 2.426, 113.7 MPa at 3.98, -0.3983, 0, at the edge of what Fixed 1 holds (there 232.3 MPa, grown 1.29 times); elements 0.329 mm there, evenness 0.22
[Fission 180] shape check: Aside: safety factor 7.529, 36.66 MPa at 1.461, 3.724, 10, at the edge of what Fixed 1 holds (there 36.66 MPa, grown 1.01 times); elements 0.354 mm there, evenness 0.22
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 82108 nodes, max von Mises 288.3 MPa, max displacement 0.1947 mm
[Fission 180] simulation Study 1 - Static Stress solved: 82108 nodes, max von Mises 36.8 MPa, max displacement 0.04383 mm
[Fission 180] shape check: Load Case 1: safety factor 2.371, 116.4 MPa at 3.992, 0.2468, 0, at the edge of what Fixed 1 holds (there 288.3 MPa, grown 1.29 times); elements 0.157 mm there, evenness 0.32
[Fission 180] shape check: Aside: safety factor 7.499, 36.8 MPa at 1.565, 3.681, 10, at the edge of what Fixed 1 holds (there 36.8 MPa, grown 1.01 times); elements 0.185 mm there, evenness 0.24
[Fission 180] shape check: elements at 4.981, 0.5228, 10: 0.398 mm, before 0.68: finer
[Fission 180] shape check: elements at 3.98, -0.3983, 0: 0.152 mm, before 0.329: finer
[Fission 180] shape check: elements at 1.698, -3.622, 8.426: 0.341 mm, before 0.656: finer
[Fission 180] shape check: elements at 1.461, 3.724, 10: 0.179 mm, before 0.354: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.43, 2.37
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.37 (estimate 2.63), movement 0.1947 mm (estimate 0.1804), 64.19 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.25, too thin 0.0857, met True: 9 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 116.4 MPa, is at 3.99, 0.247, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a sliver of a face
[Fission 180] Generative Study 1: outcome 1, next: 54.56 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 54.56 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 26235 nodes, max von Mises 193 MPa, max displacement 0.2138 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26235 nodes, max von Mises 35.37 MPa, max displacement 0.05267 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42591 nodes, max von Mises 230 MPa, max displacement 0.2139 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42591 nodes, max von Mises 35.55 MPa, max displacement 0.05269 mm
[Fission 180] shape check: Load Case 1: safety factor 2.283, 120.9 MPa at 3.878, -0.9784, 10, at the edge of what Fixed 1 holds (there 230 MPa, grown 1.16 times); elements 0.306 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 7.763, 35.55 MPa at 2.115, 3.395, 5.14, away from held edges; elements 0.729 mm there, evenness 0.19
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 69935 nodes, max von Mises 312.4 MPa, max displacement 0.2149 mm
[Fission 180] simulation Study 1 - Static Stress solved: 69935 nodes, max von Mises 35.72 MPa, max displacement 0.05283 mm
[Fission 180] shape check: Load Case 1: safety factor 2.294, 120.3 MPa at 3.971, -0.4784, 10, at the edge of what Fixed 1 holds (there 312.4 MPa, grown 1.16 times); elements 0.123 mm there, evenness 0.31
[Fission 180] shape check: Aside: safety factor 7.728, 35.72 MPa at 2.339, -3.245, 7.553, away from held edges; elements 0.727 mm there, evenness 0.16
[Fission 180] shape check: elements at 4.928, -0.2228, 0.4027: 0.48 mm, before 0.642: finer
[Fission 180] shape check: elements at 3.878, -0.9784, 10: 0.139 mm, before 0.306: finer
[Fission 180] shape check: elements at 2.115, 3.395, 5.14: 0.339 mm, before 0.729: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.28, 2.29
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.28 (estimate 2.47), movement 0.2149 mm (estimate 0.2111), 54.57 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.0696, met True: 7 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 120.9 MPa, is at 3.88, -0.978, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 51.85 g, the same shape
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 29246 nodes, max von Mises 198.4 MPa, max displacement 0.2216 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29246 nodes, max von Mises 35.37 MPa, max displacement 0.05659 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45555 nodes, max von Mises 233 MPa, max displacement 0.2216 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45555 nodes, max von Mises 35.57 MPa, max displacement 0.0566 mm
[Fission 180] shape check: Load Case 1: safety factor 2.298, 120.1 MPa at 3.958, 0.5747, 10, at the edge of what Fixed 1 holds (there 233 MPa, grown 1.15 times); elements 0.296 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 7.759, 35.57 MPa at 2.772, -2.883, 6.459, away from held edges; elements 0.805 mm there, evenness 0.19
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 71778 nodes, max von Mises 313.9 MPa, max displacement 0.2228 mm
[Fission 180] simulation Study 1 - Static Stress solved: 71778 nodes, max von Mises 35.59 MPa, max displacement 0.05678 mm
[Fission 180] shape check: Load Case 1: safety factor 2.305, 119.7 MPa at 3.994, 0.2153, 10, at the edge of what Fixed 1 holds (there 313.9 MPa, grown 1.15 times); elements 0.138 mm there, evenness 0.18
[Fission 180] shape check: Aside: safety factor 7.754, 35.59 MPa at 0.9802, 3.878, 0, at the edge of what Fixed 1 holds (there 35.59 MPa, grown 1.01 times); elements 0.321 mm there, evenness 0.38
[Fission 180] shape check: elements at 4.894, 0.6396, 9.566: 0.421 mm, before 0.685: finer
[Fission 180] shape check: elements at 3.958, 0.5747, 10: 0.131 mm, before 0.296: finer
[Fission 180] shape check: elements at 2.772, -2.883, 6.459: 0.441 mm, before 0.805: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.3, 2.31
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 3: safety factor 2.3 (estimate 2.47), movement 0.2228 mm (estimate 0.2111), 51.92 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.0696, met True: 7 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 120.1 MPa, is at 3.96, 0.575, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.72 g, the same shape
KEPT inputs of make-5
[Fission 180] simulation Study 1 - Static Stress solved: 32086 nodes, max von Mises 190.6 MPa, max displacement 0.2487 mm
[Fission 180] simulation Study 1 - Static Stress solved: 32086 nodes, max von Mises 52.71 MPa, max displacement 0.06898 mm
[Fission 180] simulation Study 1 - Static Stress solved: 48604 nodes, max von Mises 233.3 MPa, max displacement 0.2482 mm
[Fission 180] simulation Study 1 - Static Stress solved: 48604 nodes, max von Mises 52.59 MPa, max displacement 0.06893 mm
[Fission 180] shape check: Load Case 1: safety factor 2.34, 117.9 MPa at 3.995, -0.1959, 10, at the edge of what Fixed 1 holds (there 233.3 MPa, grown 1.21 times); elements 0.314 mm there, evenness 0.3
[Fission 180] shape check: Aside: safety factor 5.248, 52.59 MPa at 45.73, -4.888, -0.4137, away from held edges; elements 0.781 mm there, evenness 0.11
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 72944 nodes, max von Mises 305 MPa, max displacement 0.2501 mm
[Fission 180] simulation Study 1 - Static Stress solved: 72944 nodes, max von Mises 55.57 MPa, max displacement 0.06923 mm
[Fission 180] shape check: Load Case 1: safety factor 2.351, 117.4 MPa at 3.999, -0.0777, 10, at the edge of what Fixed 1 holds (there 305 MPa, grown 1.21 times); elements 0.131 mm there, evenness 0.41
[Fission 180] shape check: Aside: safety factor 4.967, 55.57 MPa at 45.95, -4.716, -0.2905, away from held edges; elements 0.297 mm there, evenness 0.2
[Fission 180] shape check: elements at 4.835, -0.5282, 9.493: 0.466 mm, before 0.721: finer
[Fission 180] shape check: elements at 3.995, -0.1959, 10: 0.14 mm, before 0.314: finer
[Fission 180] shape check: elements at 45.73, -4.888, -0.4137: 0.292 mm, before 0.781: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.34, 2.35
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 3: safety factor 2.34 (estimate 2.47), movement 0.2501 mm (estimate 0.2111), 47.15 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.0696, met True: 7 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.9 MPa, is at 4, -0.196, 10 (0.000000019 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 40.08 g, the same shape
KEPT inputs of make-6
[Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 40.08 g heavy (47.15 g was checked)
[Fission 180] Generative Study 1: outcome 1, next: 43.47 g, the same shape
KEPT inputs of make-7
[Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 43.47 g heavy (47.15 g was checked)
[Fission 180] Generative Study 1: outcome 1, next: 45.28 g, the same shape
KEPT inputs of make-8
[Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 45.28 g heavy (47.15 g was checked)
[Fission 180] Generative Study 1: outcome 1, next: 46.21 g, the same shape
KEPT inputs of make-9
[Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 46.21 g heavy (47.15 g was checked)
[Fission 180] the form: form of 684 faces: valid True, 1 solids, volume 0.09 % off, holes -4 of -4
[Fission 180] simulation Study 1 - Static Stress solved: 22931 nodes, max von Mises 183.4 MPa, max displacement 0.2486 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22931 nodes, max von Mises 58.75 MPa, max displacement 0.06925 mm
[Fission 180] simulation Study 1 - Static Stress solved: 39386 nodes, max von Mises 234.6 MPa, max displacement 0.2492 mm
[Fission 180] simulation Study 1 - Static Stress solved: 39386 nodes, max von Mises 58.57 MPa, max displacement 0.06929 mm
[Fission 180] shape check: Load Case 1: safety factor 2.342, 117.9 MPa at 3.995, -0.1944, 10, at the edge of what Fixed 1 holds (there 234.6 MPa, grown 1.21 times); elements 0.304 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 4.712, 58.57 MPa at 46.22, 5.086, 10.18, away from held edges; elements 0.69 mm there, evenness 0.12
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 68622 nodes, max von Mises 309.6 MPa, max displacement 0.251 mm
[Fission 180] simulation Study 1 - Static Stress solved: 68622 nodes, max von Mises 73.2 MPa, max displacement 0.06975 mm
[Fission 180] shape check: Load Case 1: safety factor 2.376, 116.2 MPa at 3.999, 0.0747, 10, at the edge of what Fixed 1 holds (there 309.6 MPa, grown 1.21 times); elements 0.132 mm there, evenness 0.29
[Fission 180] shape check: Aside: safety factor 3.771, 73.2 MPa at 45.83, 5.361, 10.36, away from held edges; elements 0.284 mm there, evenness 0.24
[Fission 180] shape check: elements at 4.909, 0.2395, 9.591: 0.471 mm, before 0.648: finer
[Fission 180] shape check: elements at 3.995, -0.1944, 10: 0.129 mm, before 0.304: finer
[Fission 180] shape check: elements at 46.22, 5.086, 10.18: 0.299 mm, before 0.69: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, the form checked with finer meshes: safety factors 2.34, 2.38
[Fission 180] Generative Study 1: done in 2922 s
generative real task Unrestricted {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 2922 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.0471541948999617, 'safety': 2.3404290545397006, 'movement': 0.2501090961004549, 'stress': 117.92709523266527, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1738 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.2 s, 17465 mm3 (the outcome: 17465)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form free, Outcome 1: As an editable form: safety factor 2.34, 47.05 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 8.5 s, 17426 mm3 (the outcome: 17465)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 8.36 MB
generative real done 20
wrapper done 2943 s
```

## mill2: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 22720 nodes, max von Mises 183.9 MPa, max displacement 0.2092 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22720 nodes, max von Mises 36.27 MPa, max displacement 0.04385 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38525 nodes, max von Mises 219.7 MPa, max displacement 0.2093 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38525 nodes, max von Mises 36.46 MPa, max displacement 0.04386 mm
[Fission 180] shape check: Load Case 1: safety factor 2.4, 115 MPa at 3.995, 0.1994, 0, at the edge of what Fixed 1 holds (there 219.7 MPa, grown 1.24 times); elements 0.388 mm there, evenness 0.24
[Fission 180] shape check: Aside: safety factor 7.571, 36.46 MPa at 1.461, 3.724, 10, at the edge of what Fixed 1 holds (there 36.46 MPa, grown 1.01 times); elements 0.355 mm there, evenness 0.32
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 65099 nodes, max von Mises 264.4 MPa, max displacement 0.21 mm
[Fission 180] simulation Study 1 - Static Stress solved: 65099 nodes, max von Mises 36.77 MPa, max displacement 0.0439 mm
[Fission 180] shape check: Load Case 1: safety factor 2.405, 114.7 MPa at 3.971, 0.4778, 0, at the edge of what Fixed 1 holds (there 264.4 MPa, grown 1.24 times); elements 0.178 mm there, evenness 0.33
[Fission 180] shape check: Aside: safety factor 7.507, 36.77 MPa at 1.236, 3.804, 10, at the edge of what Fixed 1 holds (there 36.77 MPa, grown 1.01 times); elements 0.152 mm there, evenness 0.23
[Fission 180] shape check: elements at 4.863, 0.6073, 9.524: 0.511 mm, before 0.684: finer
[Fission 180] shape check: elements at 3.995, 0.1994, 0: 0.165 mm, before 0.388: finer
[Fission 180] shape check: elements at 1.647, 3.645, 7: 0.388 mm, before 0.673: finer
[Fission 180] shape check: elements at 1.461, 3.724, 10: 0.168 mm, before 0.355: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.4, 2.41
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.4 (estimate 2.67), movement 0.21 mm (estimate 0.189), 72.41 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.134, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 115 MPa, is at 4, 0.199, 0 (0.000027 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 61.55 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 61.55 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 25028 nodes, max von Mises 184.2 MPa, max displacement 0.2068 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25028 nodes, max von Mises 36.4 MPa, max displacement 0.04409 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41301 nodes, max von Mises 224.2 MPa, max displacement 0.2069 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41301 nodes, max von Mises 36.57 MPa, max displacement 0.04411 mm
[Fission 180] shape check: Load Case 1: safety factor 2.35, 117.5 MPa at 3.98, 0.3983, 0, at the edge of what Fixed 1 holds (there 224.2 MPa, grown 1.21 times); elements 0.363 mm there, evenness 0.25
[Fission 180] shape check: Aside: safety factor 7.547, 36.57 MPa at 1.461, 3.724, 0, at the edge of what Fixed 1 holds (there 36.57 MPa, grown 1.01 times); elements 0.38 mm there, evenness 0.17
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 65334 nodes, max von Mises 285.2 MPa, max displacement 0.2077 mm
[Fission 180] simulation Study 1 - Static Stress solved: 65334 nodes, max von Mises 36.76 MPa, max displacement 0.04417 mm
[Fission 180] shape check: Load Case 1: safety factor 2.353, 117.3 MPa at 3.951, 0.6257, 0, at the edge of what Fixed 1 holds (there 285.2 MPa, grown 1.21 times); elements 0.145 mm there, evenness 0.37
[Fission 180] shape check: Aside: safety factor 7.508, 36.76 MPa at 1.556, 3.685, 0, at the edge of what Fixed 1 holds (there 36.76 MPa, grown 1.01 times); elements 0.161 mm there, evenness 0.46
[Fission 180] shape check: elements at 5.039, 0.0738, 10: 0.423 mm, before 0.758: finer
[Fission 180] shape check: elements at 3.98, 0.3983, 0: 0.164 mm, before 0.363: finer
[Fission 180] shape check: elements at 1.939, -3.499, 3.073: 0.441 mm, before 0.758: finer
[Fission 180] shape check: elements at 1.461, 3.724, 0: 0.194 mm, before 0.38: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.35, 2.35
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.35 (estimate 2.57), movement 0.2077 mm (estimate 0.2035), 61.61 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.22, too thin 0.0754, met True: 8 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.5 MPa, is at 3.98, 0.398, 0 (0.00002 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 52.37 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 52.37 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 25347 nodes, max von Mises 188.9 MPa, max displacement 0.2345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25347 nodes, max von Mises 35.43 MPa, max displacement 0.05393 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42779 nodes, max von Mises 232.6 MPa, max displacement 0.2345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42779 nodes, max von Mises 35.73 MPa, max displacement 0.05394 mm
[Fission 180] shape check: Load Case 1: safety factor 2.311, 119.4 MPa at 3.955, 0.5962, 0, at the edge of what Fixed 1 holds (there 232.6 MPa, grown 1.24 times); elements 0.345 mm there, evenness 0.21
[Fission 180] shape check: Aside: safety factor 7.725, 35.73 MPa at 2.179, -3.355, 3.607, away from held edges; elements 0.801 mm there, evenness 0.27
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 65207 nodes, max von Mises 291.6 MPa, max displacement 0.2355 mm
[Fission 180] simulation Study 1 - Static Stress solved: 65207 nodes, max von Mises 35.66 MPa, max displacement 0.05402 mm
[Fission 180] shape check: Load Case 1: safety factor 2.287, 120.7 MPa at 3.927, 0.7601, 0, at the edge of what Fixed 1 holds (there 291.6 MPa, grown 1.24 times); elements 0.156 mm there, evenness 0.3
[Fission 180] shape check: Aside: safety factor 7.739, 35.66 MPa at 2.193, -3.345, 4.145, away from held edges; elements 0.43 mm there, evenness 0.24
[Fission 180] shape check: elements at 4.881, 0.1142, 0.5489: 0.508 mm, before 0.732: finer
[Fission 180] shape check: elements at 3.955, 0.5962, 0: 0.166 mm, before 0.345: finer
[Fission 180] shape check: elements at 2.179, -3.355, 3.607: 0.426 mm, before 0.801: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.31, 2.29
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.29 (estimate 2.45), movement 0.2355 mm (estimate 0.236), 52.4 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 120.7 MPa, is at 3.93, 0.76, 0 (0.000017 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 49.78 g, the same shape
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 28144 nodes, max von Mises 190.9 MPa, max displacement 0.2432 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28144 nodes, max von Mises 35.44 MPa, max displacement 0.0591 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45638 nodes, max von Mises 244 MPa, max displacement 0.2435 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45638 nodes, max von Mises 35.59 MPa, max displacement 0.05913 mm
[Fission 180] shape check: Load Case 1: safety factor 2.307, 119.7 MPa at 3.995, -0.1919, 10, at the edge of what Fixed 1 holds (there 244 MPa, grown 1.21 times); elements 0.296 mm there, evenness 0.28
[Fission 180] shape check: Aside: safety factor 7.754, 35.59 MPa at 1.27, -3.793, 10, at the edge of what Fixed 1 holds (there 35.59 MPa, grown 1.01 times); elements 0.341 mm there, evenness 0.26
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 67207 nodes, max von Mises 309.9 MPa, max displacement 0.2442 mm
[Fission 180] simulation Study 1 - Static Stress solved: 67207 nodes, max von Mises 36.09 MPa, max displacement 0.0592 mm
[Fission 180] shape check: Load Case 1: safety factor 2.288, 120.6 MPa at 3.999, -0.0734, 10, at the edge of what Fixed 1 holds (there 309.9 MPa, grown 1.21 times); elements 0.142 mm there, evenness 0.29
[Fission 180] shape check: Aside: safety factor 7.647, 36.09 MPa at 1.297, -3.784, 10, at the edge of what Fixed 1 holds (there 36.09 MPa, grown 1.01 times); elements 0.15 mm there, evenness 0.24
[Fission 180] shape check: elements at 4.876, 0.1731, 9.472: 0.507 mm, before 0.72: finer
[Fission 180] shape check: elements at 3.995, -0.1919, 10: 0.155 mm, before 0.296: finer
[Fission 180] shape check: elements at 2.439, -3.17, 5.804: 0.573 mm, before 0.87: finer
[Fission 180] shape check: elements at 1.27, -3.793, 10: 0.15 mm, before 0.341: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.31, 2.29
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 3: safety factor 2.29 (estimate 2.45), movement 0.2442 mm (estimate 0.236), 49.88 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 120.6 MPa, is at 4, -0.0734, 10 (0.000026 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 44.89 g, the same shape
KEPT inputs of make-5
[Fission 180] Generative Study 1: outcome 1, shape 3 cannot be made 44.89 g heavy (49.88 g was checked)
[Fission 180] Generative Study 1: outcome 1, next: 47.32 g, the same shape
KEPT inputs of make-6
[Fission 180] simulation Study 1 - Static Stress solved: 30286 nodes, max von Mises 189.5 MPa, max displacement 0.2555 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30286 nodes, max von Mises 35.28 MPa, max displacement 0.06574 mm
[Fission 180] simulation Study 1 - Static Stress solved: 47015 nodes, max von Mises 238 MPa, max displacement 0.256 mm
[Fission 180] simulation Study 1 - Static Stress solved: 47015 nodes, max von Mises 35.61 MPa, max displacement 0.06578 mm
[Fission 180] shape check: Load Case 1: safety factor 2.33, 118.4 MPa at 3.981, -0.3859, 0, at the edge of what Fixed 1 holds (there 238 MPa, grown 1.22 times); elements 0.298 mm there, evenness 0.33
[Fission 180] shape check: Aside: safety factor 7.751, 35.61 MPa at 3.872, -1.004, 3.653, away from held edges; elements 1.29 mm there, evenness 0.25
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 69576 nodes, max von Mises 321.1 MPa, max displacement 0.2567 mm
[Fission 180] simulation Study 1 - Static Stress solved: 69576 nodes, max von Mises 35.68 MPa, max displacement 0.06588 mm
[Fission 180] shape check: Load Case 1: safety factor 2.324, 118.8 MPa at 3.967, -0.5098, 0, at the edge of what Fixed 1 holds (there 321.1 MPa, grown 1.22 times); elements 0.125 mm there, evenness 0.32
[Fission 180] shape check: Aside: safety factor 7.734, 35.68 MPa at 4, 0, 5.881, away from held edges; elements 0.848 mm there, evenness 0.23
[Fission 180] shape check: elements at 4.84, 0.2362, 9.41: 0.518 mm, before 0.707: finer
[Fission 180] shape check: elements at 3.981, -0.3859, 0: 0.158 mm, before 0.298: finer
[Fission 180] shape check: elements at 3.872, -1.004, 3.653: 0.75 mm, before 1.29: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.33, 2.32
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 3: safety factor 2.32 (estimate 2.45), movement 0.2567 mm (estimate 0.236), 47.34 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 118.8 MPa, is at 3.97, -0.51, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.1 g, the same shape
KEPT inputs of make-7
[Fission 180] simulation Study 1 - Static Stress solved: 28769 nodes, max von Mises 183.2 MPa, max displacement 0.2631 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28769 nodes, max von Mises 35.78 MPa, max displacement 0.06961 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45308 nodes, max von Mises 229.7 MPa, max displacement 0.2638 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45308 nodes, max von Mises 36.02 MPa, max displacement 0.06967 mm
[Fission 180] shape check: Load Case 1: safety factor 2.337, 118.1 MPa at 3.995, 0.1909, 10, at the edge of what Fixed 1 holds (there 229.7 MPa, grown 1.2 times); elements 0.342 mm there, evenness 0.33
[Fission 180] shape check: Aside: safety factor 7.662, 36.02 MPa at 4, 0, 3.014, away from held edges; elements 1.33 mm there, evenness 0.2
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 66716 nodes, max von Mises 294.2 MPa, max displacement 0.2645 mm
[Fission 180] simulation Study 1 - Static Stress solved: 66716 nodes, max von Mises 36.05 MPa, max displacement 0.06979 mm
[Fission 180] shape check: Load Case 1: safety factor 2.346, 117.6 MPa at 3.978, 0.4239, 10, at the edge of what Fixed 1 holds (there 294.2 MPa, grown 1.2 times); elements 0.152 mm there, evenness 0.32
[Fission 180] shape check: Aside: safety factor 7.656, 36.05 MPa at 4, 0, 3.317, away from held edges; elements 0.73 mm there, evenness 0.29
[Fission 180] shape check: elements at 4.993, -0.1313, 9.734: 0.403 mm, before 0.606: finer
[Fission 180] shape check: elements at 3.995, 0.1909, 10: 0.157 mm, before 0.342: finer
[Fission 180] shape check: elements at 4, 0, 3.014: 0.712 mm, before 1.33: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.34, 2.35
[Fission 180] Generative Study 1: outcome 1, body 6 of shape 3: safety factor 2.34 (estimate 2.45), movement 0.2645 mm (estimate 0.236), 46.2 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 118.1 MPa, is at 4, 0.191, 10 (0.000042 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0.00228 %
[Fission 180] the form: form of 1104 faces: valid True, 1 solids, volume 0.05 % off, holes -2 of -2
[Fission 180] simulation Study 1 - Static Stress solved: 18703 nodes, max von Mises 188.8 MPa, max displacement 0.2635 mm
[Fission 180] simulation Study 1 - Static Stress solved: 18703 nodes, max von Mises 35.93 MPa, max displacement 0.06958 mm
[Fission 180] simulation Study 1 - Static Stress solved: 34335 nodes, max von Mises 226 MPa, max displacement 0.2638 mm
[Fission 180] simulation Study 1 - Static Stress solved: 34335 nodes, max von Mises 35.94 MPa, max displacement 0.06964 mm
[Fission 180] shape check: Load Case 1: safety factor 2.359, 117 MPa at 3.955, 0.5962, 0, at the edge of what Fixed 1 holds (there 226 MPa, grown 1.21 times); elements 0.322 mm there, evenness 0.25
[Fission 180] shape check: Aside: safety factor 7.68, 35.94 MPa at 4, 0, 6.488, away from held edges; elements 1.49 mm there, evenness 0.26
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 49005 nodes, max von Mises 297 MPa, max displacement 0.2651 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49005 nodes, max von Mises 35.98 MPa, max displacement 0.06998 mm
[Fission 180] shape check: Load Case 1: safety factor 2.313, 119.3 MPa at 3.993, 0.2406, 0, at the edge of what Fixed 1 holds (there 297 MPa, grown 1.21 times); elements 0.134 mm there, evenness 0.44
[Fission 180] shape check: Aside: safety factor 7.671, 35.98 MPa at 4, 0, 4.409, away from held edges; elements 0.773 mm there, evenness 0.29
[Fission 180] shape check: elements at 4.947, -0.4942, 0.3602: 0.458 mm, before 0.702: finer
[Fission 180] shape check: elements at 3.955, 0.5962, 0: 0.164 mm, before 0.322: finer
[Fission 180] shape check: elements at 4, 0, 6.488: 0.749 mm, before 1.49: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, the form checked with finer meshes: safety factors 2.36, 2.31
[Fission 180] Generative Study 1: done in 2466 s
generative real task Milling from +Z, -Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 2467 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04619864279469954, 'safety': 2.337332534600587, 'movement': 0.26446739035018046, 'stress': 118.08332614818288, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'The cutter reaches everything.'}}
generative real ok Outcome 1: one valid closed solid 1353 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so The cutter reaches everything.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.1 s, 17111 mm3 (the outcome: 17111)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form mill, Outcome 1: As an editable form: safety factor 2.31, 46.17 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 8.2 s, 17099 mm3 (the outcome: 17111)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 8.27 MB
generative real done 21
wrapper done 2486 s
```

## free3: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 21657 nodes, max von Mises 166.8 MPa, max displacement 0.1915 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21657 nodes, max von Mises 37 MPa, max displacement 0.05277 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36685 nodes, max von Mises 198.9 MPa, max displacement 0.1917 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36685 nodes, max von Mises 37.17 MPa, max displacement 0.05282 mm
[Fission 180] shape check: Load Case 1: safety factor 2.915, 94.67 MPa at 3.995, -0.1942, 10, at the edge of what Fixed 1 holds (there 198.9 MPa, grown 1.18 times); elements 0.311 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 7.425, 37.17 MPa at 4, 0, 7.525, away from held edges; elements 1.17 mm there, evenness 0.17
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.92 (estimate 3.16), movement 0.1917 mm (estimate 0.1873), 52.86 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.121, met True: 12 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 94.67 MPa, is at 4, -0.194, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 44.93 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 44.93 g
KEPT inputs of make-2
[Fission 180] making the body: exit 0: ree3/Mod/Fission180/fission180/shape_study_make.py", line 145, in work
[Fission 180] Generative Study 1: outcome 1, 44.93 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 48.52 g, the same shape
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 30338 nodes, max von Mises 179.8 MPa, max displacement 0.1855 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30338 nodes, max von Mises 37.43 MPa, max displacement 0.06094 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45418 nodes, max von Mises 217.5 MPa, max displacement 0.186 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45418 nodes, max von Mises 35.37 MPa, max displacement 0.061 mm
[Fission 180] shape check: Load Case 1: safety factor 2.521, 109.5 MPa at 3.956, -0.5942, 0, at the edge of what Fixed 1 holds (there 217.5 MPa, grown 1.19 times); elements 0.313 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 7.804, 35.37 MPa at 2.804, -2.853, 6.726, away from held edges; elements 0.831 mm there, evenness 0.15
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.52 (estimate 2.77), movement 0.186 mm (estimate 0.186), 48.73 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.3, too thin 0.199, met True: 20 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 109.5 MPa, is at 3.96, -0.594, 0 (0.000019 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 41.42 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 41.42 g
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 30037 nodes, max von Mises 174.4 MPa, max displacement 0.2184 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30037 nodes, max von Mises 46.43 MPa, max displacement 0.07194 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45993 nodes, max von Mises 221.1 MPa, max displacement 0.2186 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45993 nodes, max von Mises 46.51 MPa, max displacement 0.07201 mm
[Fission 180] shape check: Load Case 1: safety factor 2.535, 108.9 MPa at 3.957, 0.5827, 0, at the edge of what Fixed 1 holds (there 221.1 MPa, grown 1.19 times); elements 0.296 mm there, evenness 0.3
[Fission 180] shape check: Aside: safety factor 5.934, 46.51 MPa at 18.35, 14, -1.373, away from held edges; elements 1.08 mm there, evenness 0.076
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.54 (estimate 2.51), movement 0.2186 mm (estimate 0.2313), 43.05 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.261, met False: 26 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 108.9 MPa, is at 3.96, 0.583, 0 (0.00003 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.29 g, the same shape
KEPT inputs of make-5
[Fission 180] making the body: exit 0: ree3/Mod/Fission180/fission180/shape_study_make.py", line 145, in work
[Fission 180] Generative Study 1: outcome 1, 46.29 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 39.09 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 39.09 g
KEPT inputs of make-6
[Fission 180] simulation Study 1 - Static Stress solved: 25327 nodes, max von Mises 166.4 MPa, max displacement 0.3017 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25327 nodes, max von Mises 100.2 MPa, max displacement 0.08144 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40217 nodes, max von Mises 198.3 MPa, max displacement 0.3019 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40217 nodes, max von Mises 96.63 MPa, max displacement 0.08145 mm
[Fission 180] shape check: Load Case 1: safety factor 2.133, 129.4 MPa at 3.995, -0.2, 0, at the edge of what Fixed 1 holds (there 198.3 MPa, grown 1.19 times); elements 0.362 mm there, evenness 0.33
[Fission 180] shape check: Aside: safety factor 2.856, 96.63 MPa at 18.23, -14, -0.1528, away from held edges; elements 0.823 mm there, evenness 0.14
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 47529 nodes, max von Mises 200.8 MPa, max displacement 0.3028 mm
[Fission 180] simulation Study 1 - Static Stress solved: 47529 nodes, max von Mises 146.9 MPa, max displacement 0.08172 mm
[Fission 180] shape check: Load Case 1: safety factor 1.676, 164.7 MPa at 3.957, 0.5838, 0, at the edge of what Fixed 1 holds (there 200.8 MPa, grown 1.19 times); elements 0.312 mm there, evenness 0.41
[Fission 180] shape check: Aside: safety factor 1.878, 146.9 MPa at 18.05, -13.93, -0.2075, away from held edges; elements 0.219 mm there, evenness 0.34
[Fission 180] shape check: elements at 19.19, -10.86, 13.57: 0.499 mm, before 1.63: finer
[Fission 180] shape check: elements at 18.23, -14, -0.1528: 0.251 mm, before 0.823: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.13, 1.68
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 4: safety factor 1.68 (estimate 2.82), movement 0.3028 mm (estimate 0.255), 39.14 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.11, too thin 0.21, met False: 21 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 164.7 MPa, is at 3.96, 0.584, 0 (0 mm from the surface of Left)
[Fission 180] making the body: exit 0: sion180/fission180/generative_form.py", line 164, in work
[Fission 180] the form: form of 644 faces: The form crosses itself at 24 of its faces, so it is no solid but a surface body. Edit the form and pull those faces apart: then it is a solid again.
[Fission 180] Generative Study 1: outcome 1, no form: This body could not be made into a form that can be edited: it has thin or crowded places.
[Fission 180] Generative Study 1: done in 1449 s
generative real task Unrestricted {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 1450 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04873078215016787, 'safety': 2.521409294356517, 'movement': 0.185951372937073, 'stress': 109.46259324804991, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 2482 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.2 s, 18048 mm3 (the outcome: 18048)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form free, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok a form, or the reason and the solid No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok saved and opened again 4.09 MB
generative real done 14
wrapper done 1461 s
```

## print2: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 20977 nodes, max von Mises 174 MPa, max displacement 0.1935 mm
[Fission 180] simulation Study 1 - Static Stress solved: 20977 nodes, max von Mises 36.54 MPa, max displacement 0.05169 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36230 nodes, max von Mises 228.3 MPa, max displacement 0.1941 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36230 nodes, max von Mises 36.89 MPa, max displacement 0.05175 mm
[Fission 180] shape check: Load Case 1: safety factor 2.593, 106.4 MPa at 3.995, -0.1994, 10, at the edge of what Fixed 1 holds (there 228.3 MPa, grown 1.21 times); elements 0.308 mm there, evenness 0.27
[Fission 180] shape check: Aside: safety factor 7.481, 36.89 MPa at 1.083, 3.85, 0, at the edge of what Fixed 1 holds (there 36.89 MPa, grown 1.01 times); elements 0.441 mm there, evenness 0.2
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.59 (estimate 3.02), movement 0.1941 mm (estimate 0.1964), 55.02 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.109, met True: 11 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 106.4 MPa, is at 4, -0.199, 10 (0.000027 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.76 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 46.76 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 27209 nodes, max von Mises 176.8 MPa, max displacement 0.2175 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27209 nodes, max von Mises 41.31 MPa, max displacement 0.06822 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42529 nodes, max von Mises 228.3 MPa, max displacement 0.2178 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42529 nodes, max von Mises 41.9 MPa, max displacement 0.06827 mm
[Fission 180] shape check: Load Case 1: safety factor 2.295, 120.2 MPa at 3.957, 0.5841, 10, at the edge of what Fixed 1 holds (there 228.3 MPa, grown 1.26 times); elements 0.385 mm there, evenness 0.24
[Fission 180] shape check: Aside: safety factor 6.587, 41.9 MPa at 1.461, 3.724, 0, at the edge of what Fixed 1 holds (there 41.9 MPa, grown 1.02 times); elements 0.36 mm there, evenness 0.33
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 52851 nodes, max von Mises 270.5 MPa, max displacement 0.2184 mm
[Fission 180] simulation Study 1 - Static Stress solved: 52851 nodes, max von Mises 42.95 MPa, max displacement 0.06852 mm
[Fission 180] shape check: Load Case 1: safety factor 2.298, 120.1 MPa at 3.998, 0.1089, 10, at the edge of what Fixed 1 holds (there 270.5 MPa, grown 1.26 times); elements 0.204 mm there, evenness 0.44
[Fission 180] shape check: Aside: safety factor 6.426, 42.95 MPa at 1.712, 3.615, 0, at the edge of what Fixed 1 holds (there 42.95 MPa, grown 1.02 times); elements 0.125 mm there, evenness 0.42
[Fission 180] shape check: elements at 4.968, 0.2391, 9.771: 0.285 mm, before 0.565: finer
[Fission 180] shape check: elements at 1.461, 3.724, 0: 0.135 mm, before 0.36: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.3, 2.3
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.3 (estimate 2.53), movement 0.2184 mm (estimate 0.2031), 46.67 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.28, too thin 0.0422, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 120.2 MPa, is at 3.96, 0.584, 10 (0.000023 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 39.67 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 39.67 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 25791 nodes, max von Mises 183.7 MPa, max displacement 0.2764 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25791 nodes, max von Mises 84.52 MPa, max displacement 0.1005 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42308 nodes, max von Mises 238.9 MPa, max displacement 0.2769 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42308 nodes, max von Mises 84.94 MPa, max displacement 0.1006 mm
[Fission 180] shape check: Load Case 1: safety factor 1.575, 175.3 MPa at 3.995, -0.1935, 10, at the edge of what Fixed 1 holds (there 238.9 MPa, grown 1.28 times); elements 0.305 mm there, evenness 0.37
[Fission 180] shape check: Aside: safety factor 3.249, 84.94 MPa at 45.99, 4.171, 10.27, away from held edges; elements 1.32 mm there, evenness 0.063
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 1.57 (estimate 2.44), movement 0.2769 mm (estimate 0.2915), 39.61 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.02, too thin 0.0894, met True: 9 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 175.3 MPa, is at 4, -0.194, 10 (0.000017 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 44.28 g, the same shape
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 26758 nodes, max von Mises 186.6 MPa, max displacement 0.2465 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26758 nodes, max von Mises 54 MPa, max displacement 0.07836 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42381 nodes, max von Mises 247.4 MPa, max displacement 0.2466 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42381 nodes, max von Mises 53.9 MPa, max displacement 0.07836 mm
[Fission 180] shape check: Load Case 1: safety factor 2.27, 121.6 MPa at 3.995, -0.1987, 10, at the edge of what Fixed 1 holds (there 247.4 MPa, grown 1.23 times); elements 0.292 mm there, evenness 0.29
[Fission 180] shape check: Aside: safety factor 5.12, 53.9 MPa at 40.33, 6.523, 1.162, away from held edges; elements 1.95 mm there, evenness 0.33
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 53122 nodes, max von Mises 236.9 MPa, max displacement 0.2479 mm
[Fission 180] simulation Study 1 - Static Stress solved: 53122 nodes, max von Mises 65.5 MPa, max displacement 0.07876 mm
[Fission 180] shape check: Load Case 1: safety factor 2.056, 134.2 MPa at 3.877, -0.9836, 10, at the edge of what Fixed 1 holds (there 236.9 MPa, grown 1.23 times); elements 0.327 mm there, evenness 0.28
[Fission 180] shape check: Aside: safety factor 4.214, 65.5 MPa at 39.85, 6.801, 0.8177, away from held edges; elements 0.54 mm there, evenness 0.4
[Fission 180] shape check: elements at 14.37, -10.06, 10.47: 0.331 mm, before 1.08: finer
[Fission 180] shape check: elements at 40.33, 6.523, 1.162: 0.5 mm, before 1.95: finer
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 58614 nodes, max von Mises 232.1 MPa, max displacement 0.2482 mm
[Fission 180] simulation Study 1 - Static Stress solved: 58614 nodes, max von Mises 90.05 MPa, max displacement 0.07879 mm
[Fission 180] shape check: Load Case 1: safety factor 2.039, 135.3 MPa at 3.995, -0.1987, 10, at the edge of what Fixed 1 holds (there 232.1 MPa, grown 1.23 times); elements 0.369 mm there, evenness 0.37
[Fission 180] shape check: Aside: safety factor 3.065, 90.05 MPa at 39.73, 6.924, 0.9339, away from held edges; elements 0.192 mm there, evenness 0.22
[Fission 180] shape check: elements at 13.62, -9.861, 10.12: 0.145 mm, before 0.334: finer
[Fission 180] shape check: elements at 39.85, 6.801, 0.8177: 0.201 mm, before 0.54: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.27, 2.06, 2.04
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 3: safety factor 2.04 (estimate 2.44), movement 0.2482 mm (estimate 0.2915), 44.22 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.02, too thin 0.0894, met True: 9 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 135.3 MPa, is at 4, -0.199, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 1.09 %, solid 1.05 %, the kept bodies' own 9.1 %
[Fission 180] the form: form of 694 faces: valid True, 1 solids, volume 0.01 % off, holes -6 of -6
[Fission 180] simulation Study 1 - Static Stress solved: 23546 nodes, max von Mises 205.2 MPa, max displacement 0.2477 mm
[Fission 180] simulation Study 1 - Static Stress solved: 23546 nodes, max von Mises 85.07 MPa, max displacement 0.07932 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38534 nodes, max von Mises 245 MPa, max displacement 0.2481 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38534 nodes, max von Mises 85.55 MPa, max displacement 0.0794 mm
[Fission 180] shape check: Load Case 1: safety factor 1.941, 142.2 MPa at 3.957, -0.5855, 10, at the edge of what Fixed 1 holds (there 245 MPa, grown 1.15 times); elements 0.312 mm there, evenness 0.32
[Fission 180] shape check: Aside: safety factor 3.226, 85.55 MPa at 40.65, -6.31, 7.303, away from held edges; elements 0.156 mm there, evenness 0.25
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: done in 1155 s
generative real task 3D print, up +Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 1155 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.044223983370296, 'safety': 2.0392891352548963, 'movement': 0.2482306262971071, 'stress': 135.34127909012864, 'state': 'meets', 'why': '', 'make': {'area': 83.91583007718008, 'kept': 0.09106328413947111, 'level': 0, 'share': 0.010907408482806039, 'words': '1.1 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep need supports: 9.1 % of the surface.'}}
generative real ok Outcome 1: one valid closed solid 1647 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so 1.1 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep need supports: 9.1 % of the surface.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.1 s, 16379 mm3 (the outcome: 16379)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form print, Outcome 1: As an editable form: safety factor 1.94, 44.15 g. That is below the 2 that was asked: take the solid body, or make the form a little thicker and check it again.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (below its limits) made from Outcome 1
generative real ok a form of Outcome 1 in the design 12.2 s, 16350 mm3 (the outcome: 16379)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 9.89 MB
generative real done 21
wrapper done 1182 s
```

## mill3: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 22720 nodes, max von Mises 183.9 MPa, max displacement 0.2092 mm
[Fission 180] simulation Study 1 - Static Stress solved: 22720 nodes, max von Mises 36.27 MPa, max displacement 0.04385 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38525 nodes, max von Mises 219.7 MPa, max displacement 0.2093 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38525 nodes, max von Mises 36.46 MPa, max displacement 0.04386 mm
[Fission 180] shape check: Load Case 1: safety factor 2.4, 115 MPa at 3.995, 0.1994, 0, at the edge of what Fixed 1 holds (there 219.7 MPa, grown 1.24 times); elements 0.388 mm there, evenness 0.24
[Fission 180] shape check: Aside: safety factor 7.571, 36.46 MPa at 1.461, 3.724, 10, at the edge of what Fixed 1 holds (there 36.46 MPa, grown 1.01 times); elements 0.355 mm there, evenness 0.32
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 66018 nodes, max von Mises 236.2 MPa, max displacement 0.21 mm
[Fission 180] simulation Study 1 - Static Stress solved: 66018 nodes, max von Mises 36.87 MPa, max displacement 0.0439 mm
[Fission 180] shape check: Load Case 1: safety factor 2.403, 114.8 MPa at 3.998, 0.1365, 10, at the edge of what Fixed 1 holds (there 236.2 MPa, grown 1.24 times); elements 0.287 mm there, evenness 0.21
[Fission 180] shape check: Aside: safety factor 7.485, 36.87 MPa at 1.67, 3.635, 10, at the edge of what Fixed 1 holds (there 36.87 MPa, grown 1.01 times); elements 0.123 mm there, evenness 0.38
[Fission 180] shape check: elements at 4.867, 0.0015, 0.5511: 0.649 mm, before inf: finer
[Fission 180] shape check: elements at 1.67, 3.635, 10: 0.123 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.4, 2.4
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.4 (estimate 2.67), movement 0.21 mm (estimate 0.189), 72.41 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.1, too thin 0.134, met True: 13 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 115 MPa, is at 4, 0.199, 0 (0.000027 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 61.55 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 61.55 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 25028 nodes, max von Mises 184.2 MPa, max displacement 0.2068 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25028 nodes, max von Mises 36.4 MPa, max displacement 0.04409 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41301 nodes, max von Mises 224.2 MPa, max displacement 0.2069 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41301 nodes, max von Mises 36.57 MPa, max displacement 0.04411 mm
[Fission 180] shape check: Load Case 1: safety factor 2.35, 117.5 MPa at 3.98, 0.3983, 0, at the edge of what Fixed 1 holds (there 224.2 MPa, grown 1.21 times); elements 0.363 mm there, evenness 0.25
[Fission 180] shape check: Aside: safety factor 7.547, 36.57 MPa at 1.461, 3.724, 0, at the edge of what Fixed 1 holds (there 36.57 MPa, grown 1.01 times); elements 0.38 mm there, evenness 0.17
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 64725 nodes, max von Mises 243.8 MPa, max displacement 0.2077 mm
[Fission 180] simulation Study 1 - Static Stress solved: 64725 nodes, max von Mises 36.81 MPa, max displacement 0.04417 mm
[Fission 180] shape check: Load Case 1: safety factor 2.365, 116.7 MPa at 3.974, 0.4512, 10, at the edge of what Fixed 1 holds (there 243.8 MPa, grown 1.21 times); elements 0.264 mm there, evenness 0.26
[Fission 180] shape check: Aside: safety factor 7.498, 36.81 MPa at 1.573, 3.678, 0, at the edge of what Fixed 1 holds (there 36.81 MPa, grown 1.01 times); elements 0.138 mm there, evenness 0.51
[Fission 180] shape check: elements at 4.857, -0.4335, 0.5589: 0.746 mm, before inf: finer
[Fission 180] shape check: elements at 1.573, 3.678, 0: 0.138 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.35, 2.37
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.35 (estimate 2.57), movement 0.2077 mm (estimate 0.2035), 61.61 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.22, too thin 0.0754, met True: 8 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 117.5 MPa, is at 3.98, 0.398, 0 (0.00002 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 52.37 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 52.37 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 25347 nodes, max von Mises 188.9 MPa, max displacement 0.2345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25347 nodes, max von Mises 35.43 MPa, max displacement 0.05393 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42779 nodes, max von Mises 232.6 MPa, max displacement 0.2345 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42779 nodes, max von Mises 35.73 MPa, max displacement 0.05394 mm
[Fission 180] shape check: Load Case 1: safety factor 2.311, 119.4 MPa at 3.955, 0.5962, 0, at the edge of what Fixed 1 holds (there 232.6 MPa, grown 1.24 times); elements 0.345 mm there, evenness 0.21
[Fission 180] shape check: Aside: safety factor 7.725, 35.73 MPa at 2.179, -3.355, 3.607, away from held edges; elements 0.801 mm there, evenness 0.27
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 66398 nodes, max von Mises 254.1 MPa, max displacement 0.2355 mm
[Fission 180] simulation Study 1 - Static Stress solved: 66398 nodes, max von Mises 35.69 MPa, max displacement 0.05402 mm
[Fission 180] shape check: Load Case 1: safety factor 2.318, 119.1 MPa at 3.934, -0.7257, 0, at the edge of what Fixed 1 holds (there 254.1 MPa, grown 1.24 times); elements 0.226 mm there, evenness 0.3
[Fission 180] shape check: Aside: safety factor 7.733, 35.69 MPa at 2.355, -3.233, 4.767, away from held edges; elements 0.354 mm there, evenness 0.31
[Fission 180] shape check: elements at 4.975, 0.2165, 0.3216: 0.389 mm, before inf: finer
[Fission 180] shape check: elements at 2.355, -3.233, 4.767: 0.354 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.31, 2.32
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 2.31 (estimate 2.45), movement 0.2355 mm (estimate 0.236), 52.4 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 119.4 MPa, is at 3.96, 0.596, 0 (0.000018 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 49.78 g, the same shape
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 28144 nodes, max von Mises 190.9 MPa, max displacement 0.2432 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28144 nodes, max von Mises 35.44 MPa, max displacement 0.0591 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45638 nodes, max von Mises 244 MPa, max displacement 0.2435 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45638 nodes, max von Mises 35.59 MPa, max displacement 0.05913 mm
[Fission 180] shape check: Load Case 1: safety factor 2.307, 119.7 MPa at 3.995, -0.1919, 10, at the edge of what Fixed 1 holds (there 244 MPa, grown 1.21 times); elements 0.296 mm there, evenness 0.28
[Fission 180] shape check: Aside: safety factor 7.754, 35.59 MPa at 1.27, -3.793, 10, at the edge of what Fixed 1 holds (there 35.59 MPa, grown 1.01 times); elements 0.341 mm there, evenness 0.26
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 67443 nodes, max von Mises 255.9 MPa, max displacement 0.2442 mm
[Fission 180] simulation Study 1 - Static Stress solved: 67443 nodes, max von Mises 36.27 MPa, max displacement 0.0592 mm
[Fission 180] shape check: Load Case 1: safety factor 2.303, 119.9 MPa at 3.877, 0.9839, 10, at the edge of what Fixed 1 holds (there 255.9 MPa, grown 1.21 times); elements 0.226 mm there, evenness 0.36
[Fission 180] shape check: Aside: safety factor 7.61, 36.27 MPa at 1.263, -3.796, 10, at the edge of what Fixed 1 holds (there 36.27 MPa, grown 1.01 times); elements 0.113 mm there, evenness 0.4
[Fission 180] shape check: elements at 4.849, -0.303, 0.5249: 0.656 mm, before inf: finer
[Fission 180] shape check: elements at 1.263, -3.796, 10: 0.113 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.31, 2.3
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 3: safety factor 2.3 (estimate 2.45), movement 0.2442 mm (estimate 0.236), 49.88 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 119.9 MPa, is at 3.88, 0.984, 10 (0.0000045 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 44.89 g, the same shape
KEPT inputs of make-5
[Fission 180] simulation Study 1 - Static Stress solved: 28093 nodes, max von Mises 186.1 MPa, max displacement 0.2732 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28093 nodes, max von Mises 36.23 MPa, max displacement 0.07356 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45050 nodes, max von Mises 231.6 MPa, max displacement 0.2731 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45050 nodes, max von Mises 36.19 MPa, max displacement 0.07356 mm
[Fission 180] shape check: Load Case 1: safety factor 2.338, 118.1 MPa at 3.995, -0.1982, 10, at the edge of what Fixed 1 holds (there 231.6 MPa, grown 1.18 times); elements 0.329 mm there, evenness 0.41
[Fission 180] shape check: Aside: safety factor 7.626, 36.19 MPa at 4, 0, 1.454, away from held edges; elements 0.635 mm there, evenness 0.27
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 63146 nodes, max von Mises 252.4 MPa, max displacement 0.2743 mm
[Fission 180] simulation Study 1 - Static Stress solved: 63146 nodes, max von Mises 36.58 MPa, max displacement 0.07374 mm
[Fission 180] shape check: Load Case 1: safety factor 2.328, 118.6 MPa at 3.998, -0.137, 0, at the edge of what Fixed 1 holds (there 252.4 MPa, grown 1.18 times); elements 0.261 mm there, evenness 0.23
[Fission 180] shape check: Aside: safety factor 7.544, 36.58 MPa at 4, 0, 3.104, away from held edges; elements 0.487 mm there, evenness 0.16
[Fission 180] shape check: elements at 4.914, 0.0183, 9.592: 0.674 mm, before inf: finer
[Fission 180] shape check: elements at 4, 0, 3.104: 0.487 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.34, 2.33
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 3: safety factor 2.33 (estimate 2.45), movement 0.2743 mm (estimate 0.236), 45.39 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.21, too thin 0.0613, met True: 6 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 118.6 MPa, is at 4, -0.137, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 38.58 g, the same shape
KEPT inputs of make-6
[Fission 180] Generative Study 1: outcome 1, shape 3: 38.58 g were asked for and nothing new came out (45.39 g was checked)
[Fission 180] Generative Study 1: outcome 1, next: 38.58 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 38.58 g
KEPT inputs of make-7
[Fission 180] simulation Study 1 - Static Stress solved: 29076 nodes, max von Mises 196.8 MPa, max displacement 0.3179 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29076 nodes, max von Mises 46.91 MPa, max displacement 0.08616 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45123 nodes, max von Mises 260.7 MPa, max displacement 0.3181 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45123 nodes, max von Mises 46.92 MPa, max displacement 0.08619 mm
[Fission 180] shape check: Load Case 1: safety factor 1.233, 223.8 MPa at 10, -9.55, 0, in a crease of 108 degrees between its skin and a face that stays (at one point there 140.4 MPa); elements 0.359 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 3.671, 75.18 MPa at 10.84, -9.661, 8.95, in a crease of 47.8 degrees between two faces of its skin (at one point there 42.76 MPa); elements 1.14 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 6 of shape 4: safety factor 1.23 (estimate 2.21), movement 0.3181 mm (estimate 0.3195), 38.96 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.19, too thin 0.0711, met True: 7 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 223.8 MPa, is at 10, -9.55, 0 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, out of reach or hanging: mesh 0 %, solid 0 %, the kept bodies' own 0.00036 %
[Fission 180] the form: form of 1100 faces: valid True, 1 solids, volume 0.04 % off, holes -2 of -2
[Fission 180] simulation Study 1 - Static Stress solved: 18823 nodes, max von Mises 188.2 MPa, max displacement 0.2732 mm
[Fission 180] simulation Study 1 - Static Stress solved: 18823 nodes, max von Mises 41.53 MPa, max displacement 0.07356 mm
[Fission 180] simulation Study 1 - Static Stress solved: 34292 nodes, max von Mises 220.7 MPa, max displacement 0.2738 mm
[Fission 180] simulation Study 1 - Static Stress solved: 34292 nodes, max von Mises 41.7 MPa, max displacement 0.07368 mm
[Fission 180] shape check: Load Case 1: safety factor 2.327, 118.6 MPa at 3.98, 0.3983, 0, at the edge of what Fixed 1 holds (there 220.7 MPa, grown 1.2 times); elements 0.361 mm there, evenness 0.25
[Fission 180] shape check: Aside: safety factor 6.618, 41.7 MPa at 20.86, 6.594, 4.705, away from held edges; elements 0.99 mm there, evenness 0.2
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 51454 nodes, max von Mises 280.7 MPa, max displacement 0.2753 mm
[Fission 180] simulation Study 1 - Static Stress solved: 51454 nodes, max von Mises 44.43 MPa, max displacement 0.07409 mm
[Fission 180] shape check: Load Case 1: safety factor 2.305, 119.7 MPa at 3.998, 0.1212, 0, at the edge of what Fixed 1 holds (there 280.7 MPa, grown 1.2 times); elements 0.197 mm there, evenness 0.24
[Fission 180] shape check: Aside: safety factor 6.212, 44.43 MPa at 20.79, 6.546, 4.859, away from held edges; elements 0.376 mm there, evenness 0.32
[Fission 180] shape check: elements at 4.906, -0.0446, 9.562: 0.667 mm, before inf: finer
[Fission 180] shape check: elements at 20.79, 6.546, 4.859: 0.376 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, the form checked with finer meshes: safety factors 2.33, 2.31
[Fission 180] Generative Study 1: done in 1700 s
generative real task Milling from +Z, -Z {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 1701 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.045393332409762656, 'safety': 2.32756574320468, 'movement': 0.27434867613205394, 'stress': 118.57882030004137, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'The cutter reaches everything.'}}
generative real ok Outcome 1: one valid closed solid 1348 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so The cutter reaches everything.
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.2 s, 16812 mm3 (the outcome: 16812)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form mill, Outcome 1: As an editable form: safety factor 2.31, 45.35 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 (3) made from Outcome 1
generative real ok a form of Outcome 1 in the design 8.8 s, 16795 mm3 (the outcome: 16812)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 8.08 MB
generative real done 21
wrapper done 1722 s
```

## free4: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 21657 nodes, max von Mises 166.8 MPa, max displacement 0.1915 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21657 nodes, max von Mises 37 MPa, max displacement 0.05277 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36685 nodes, max von Mises 198.9 MPa, max displacement 0.1917 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36685 nodes, max von Mises 37.17 MPa, max displacement 0.05282 mm
[Fission 180] shape check: Load Case 1: safety factor 2.915, 94.67 MPa at 3.995, -0.1942, 10, at the edge of what Fixed 1 holds (there 198.9 MPa, grown 1.18 times); elements 0.311 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 7.425, 37.17 MPa at 4, 0, 7.525, away from held edges; elements 1.17 mm there, evenness 0.17
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.92 (estimate 3.16), movement 0.1917 mm (estimate 0.1873), 52.86 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.121, met True: 12 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 94.67 MPa, is at 4, -0.194, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 44.93 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 44.93 g
KEPT inputs of make-2
[Fission 180] making the body: exit 0: ree4/Mod/Fission180/fission180/shape_study_make.py", line 145, in work
[Fission 180] Generative Study 1: outcome 1, 44.93 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 48.52 g, the same shape
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 30338 nodes, max von Mises 179.8 MPa, max displacement 0.1855 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30338 nodes, max von Mises 37.43 MPa, max displacement 0.06094 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45418 nodes, max von Mises 217.5 MPa, max displacement 0.186 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45418 nodes, max von Mises 35.37 MPa, max displacement 0.061 mm
[Fission 180] shape check: Load Case 1: safety factor 2.521, 109.5 MPa at 3.956, -0.5942, 0, at the edge of what Fixed 1 holds (there 217.5 MPa, grown 1.19 times); elements 0.313 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 4.795, 57.56 MPa at 18.03, 13.45, 10.74, in a crease of 61 degrees between two faces of its skin (at one point there 32.24 MPa); elements 0.66 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 54907 nodes, max von Mises 247.9 MPa, max displacement 0.1861 mm
[Fission 180] simulation Study 1 - Static Stress solved: 54907 nodes, max von Mises 56.49 MPa, max displacement 0.06111 mm
[Fission 180] shape check: Load Case 1: safety factor 2.468, 111.8 MPa at 3.998, -0.1285, 0, at the edge of what Fixed 1 holds (there 247.9 MPa, grown 1.19 times); elements 0.23 mm there, evenness 0.22
[Fission 180] shape check: Aside: safety factor 3.446, 80.09 MPa at 18.03, 13.45, 10.74, in a crease of 61 degrees between two faces of its skin (at one point there 54.42 MPa); elements 0.254 mm there, evenness 1
[Fission 180] shape check: elements at 4.884, 0.2384, 9.473: 0.66 mm, before inf: finer
[Fission 180] shape check: elements at 18.03, 13.45, 10.74: 0.254 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 63252 nodes, max von Mises 242 MPa, max displacement 0.1868 mm
[Fission 180] simulation Study 1 - Static Stress solved: 63252 nodes, max von Mises 73.36 MPa, max displacement 0.0612 mm
[Fission 180] shape check: Load Case 1: safety factor 2.499, 110.5 MPa at 3.981, -0.3949, 10, at the edge of what Fixed 1 holds (there 242 MPa, grown 1.19 times); elements 0.231 mm there, evenness 0.39
[Fission 180] shape check: Aside: safety factor 3.417, 80.76 MPa at 18.03, 13.45, 10.74, in a crease of 18.5 degrees between two faces of its skin (at one point there 68.93 MPa); elements 0.11 mm there, evenness 1
[Fission 180] shape check: elements at 4.841, -0.6739, 0.4853: 0.669 mm, before inf: finer
[Fission 180] shape check: elements at 18.03, 13.45, 10.74: 0.11 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.52, 2.47, 2.5
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.47 (estimate 2.77), movement 0.1868 mm (estimate 0.186), 48.73 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.3, too thin 0.199, met True: 20 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 111.8 MPa, is at 4, -0.129, 0 (0.000035 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 41.42 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 41.42 g
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 30037 nodes, max von Mises 174.4 MPa, max displacement 0.2184 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30037 nodes, max von Mises 46.43 MPa, max displacement 0.07194 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45993 nodes, max von Mises 221.1 MPa, max displacement 0.2186 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45993 nodes, max von Mises 46.51 MPa, max displacement 0.07201 mm
[Fission 180] shape check: Load Case 1: safety factor 1.766, 156.3 MPa at -0.2317, -11.2, 10.71, in a crease of 28.1 degrees between two faces of its skin (at one point there 98.97 MPa); elements 2.12 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 5.336, 51.72 MPa at 18.84, -13.77, 11.25, in a crease of 21 degrees between two faces of its skin (at one point there 42.52 MPa); elements 0.484 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 1.77 (estimate 2.51), movement 0.2186 mm (estimate 0.2313), 43.05 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.261, met False: 26 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 156.3 MPa, is at -0.232, -11.2, 10.7 (1.4 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.32 g, the same shape
KEPT inputs of make-5
[Fission 180] simulation Study 1 - Static Stress solved: 27038 nodes, max von Mises 183.5 MPa, max displacement 0.201 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27038 nodes, max von Mises 36.36 MPa, max displacement 0.06263 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42591 nodes, max von Mises 223.7 MPa, max displacement 0.2012 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42591 nodes, max von Mises 36.71 MPa, max displacement 0.06266 mm
[Fission 180] shape check: Load Case 1: safety factor 2.57, 107.4 MPa at 3.995, 0.1986, 10, at the edge of what Fixed 1 holds (there 223.7 MPa, grown 1.17 times); elements 0.306 mm there, evenness 0.3
[Fission 180] shape check: Aside: safety factor 4.421, 62.43 MPa at 17.82, 14, -1.564, in a crease of 23 degrees between two faces of its skin (at one point there 33.91 MPa); elements 0.641 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 49323 nodes, max von Mises 234.2 MPa, max displacement 0.2015 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49323 nodes, max von Mises 58.22 MPa, max displacement 0.06277 mm
[Fission 180] shape check: Load Case 1: safety factor 2.551, 108.2 MPa at 3.998, 0.1347, 10, at the edge of what Fixed 1 holds (there 234.2 MPa, grown 1.17 times); elements 0.229 mm there, evenness 0.45
[Fission 180] shape check: Aside: safety factor 3.343, 82.55 MPa at 17.38, 13.53, -1.606, in a crease of 23 degrees between two faces of its skin (at one point there 51.78 MPa); elements 0.235 mm there, evenness 1
[Fission 180] shape check: elements at 4.89, -0.0082, 9.534: 0.433 mm, before inf: finer
[Fission 180] shape check: elements at 17.38, 13.53, -1.606: 0.235 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 56868 nodes, max von Mises 252.2 MPa, max displacement 0.2016 mm
[Fission 180] simulation Study 1 - Static Stress solved: 56868 nodes, max von Mises 72.18 MPa, max displacement 0.0628 mm
[Fission 180] shape check: Load Case 1: safety factor 2.556, 108 MPa at 3.997, -0.1615, 10, at the edge of what Fixed 1 holds (there 252.2 MPa, grown 1.17 times); elements 0.244 mm there, evenness 0.26
[Fission 180] shape check: Aside: safety factor 2.832, 97.45 MPa at 17.38, 13.53, -1.606, in a crease of 65.2 degrees between two faces of its skin (at one point there 72.18 MPa); elements 0.0785 mm there, evenness 1
[Fission 180] shape check: elements at 4.932, 0.0897, 9.61: 0.238 mm, before inf: finer
[Fission 180] shape check: elements at 17.38, 13.53, -1.606: 0.0785 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.57, 2.55, 2.56
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 3: safety factor 2.55 (estimate 2.51), movement 0.2016 mm (estimate 0.2313), 46.37 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.261, met False: 26 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 108.2 MPa, is at 4, 0.135, 10 (0.000031 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 45 g, the same shape
KEPT inputs of make-6
[Fission 180] simulation Study 1 - Static Stress solved: 26420 nodes, max von Mises 180.9 MPa, max displacement 0.2047 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26420 nodes, max von Mises 43.85 MPa, max displacement 0.06604 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41943 nodes, max von Mises 213.8 MPa, max displacement 0.2049 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41943 nodes, max von Mises 43.83 MPa, max displacement 0.06608 mm
[Fission 180] shape check: Load Case 1: safety factor 1.738, 158.8 MPa at 0.0235, -11.14, 10.85, in a crease of 50.4 degrees between two faces of its skin (at one point there 100.8 MPa); elements 0.592 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 6.152, 44.87 MPa at 17.71, 13.54, -0.8532, in a crease of 19.1 degrees between two faces of its skin (at one point there 43.83 MPa); elements 0.571 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 3: safety factor 1.74 (estimate 2.51), movement 0.2049 mm (estimate 0.2313), 45.16 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.261, met False: 26 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 158.8 MPa, is at 0.0235, -11.1, 10.8 (1.4 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 45.9 g, the same shape
KEPT inputs of make-7
[Fission 180] simulation Study 1 - Static Stress solved: 27388 nodes, max von Mises 178.9 MPa, max displacement 0.2037 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27388 nodes, max von Mises 35.86 MPa, max displacement 0.06371 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41554 nodes, max von Mises 219.9 MPa, max displacement 0.204 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41554 nodes, max von Mises 35.12 MPa, max displacement 0.06376 mm
[Fission 180] shape check: Load Case 1: safety factor 2.549, 108.3 MPa at 3.995, 0.1964, 10, at the edge of what Fixed 1 holds (there 219.9 MPa, grown 1.21 times); elements 0.317 mm there, evenness 0.32
[Fission 180] shape check: Aside: safety factor 6.91, 39.94 MPa at 18.91, -14, 11.82, in a crease of 18.8 degrees between two faces of its skin (at one point there 32.52 MPa); elements 2.08 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 48098 nodes, max von Mises 227.5 MPa, max displacement 0.2043 mm
[Fission 180] simulation Study 1 - Static Stress solved: 48098 nodes, max von Mises 48.94 MPa, max displacement 0.06388 mm
[Fission 180] shape check: Load Case 1: safety factor 2.536, 108.8 MPa at 3.806, -1.231, 10, at the edge of what Fixed 1 holds (there 227.5 MPa, grown 1.21 times); elements 0.297 mm there, evenness 0.26
[Fission 180] shape check: Aside: safety factor 5.289, 52.19 MPa at 18.24, -13.31, 11.54, in a crease of 42.8 degrees between two faces of its skin (at one point there 48.94 MPa); elements 0.709 mm there, evenness 1
[Fission 180] shape check: elements at 4.97, 0.0289, 9.683: 0.455 mm, before inf: finer
[Fission 180] shape check: elements at 18.24, -13.31, 11.54: 0.709 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 55559 nodes, max von Mises 260.2 MPa, max displacement 0.2046 mm
[Fission 180] simulation Study 1 - Static Stress solved: 55559 nodes, max von Mises 71.12 MPa, max displacement 0.06395 mm
[Fission 180] shape check: Load Case 1: safety factor 2.556, 108 MPa at 3.997, -0.155, 10, at the edge of what Fixed 1 holds (there 260.2 MPa, grown 1.21 times); elements 0.245 mm there, evenness 0.27
[Fission 180] shape check: Aside: safety factor 4.895, 56.39 MPa at 18.24, -13.31, 11.54, in a crease of 42.8 degrees between two faces of its skin (at one point there 71.12 MPa); elements 0.231 mm there, evenness 1
[Fission 180] shape check: elements at 4.925, -0.0482, 9.576: 0.24 mm, before inf: finer
[Fission 180] shape check: elements at 18.24, -13.31, 11.54: 0.231 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.55, 2.54, 2.56
[Fission 180] Generative Study 1: outcome 1, body 6 of shape 3: safety factor 2.54 (estimate 2.51), movement 0.2046 mm (estimate 0.2313), 45.95 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.261, met False: 26 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 108.8 MPa, is at 3.81, -1.23, 10 (0.0000013 mm from the surface of Left)
[Fission 180] making the body: exit 0: sion180/fission180/generative_form.py", line 164, in work
[Fission 180] the form: form of 644 faces: The form crosses itself at 24 of its faces, so it is no solid but a surface body. Edit the form and pull those faces apart: then it is a solid again.
[Fission 180] Generative Study 1: outcome 1, no form: This body could not be made into a form that can be edited: it has thin or crowded places.
[Fission 180] Generative Study 1: done in 1984 s
generative real task Unrestricted {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 1985 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04873078215016787, 'safety': 2.467694711225148, 'movement': 0.18682790946331143, 'stress': 111.84527759634133, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 2482 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.2 s, 18048 mm3 (the outcome: 18048)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form free, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok a form, or the reason and the solid No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok saved and opened again 4.09 MB
generative real done 14
wrapper done 1997 s
```

## free5: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 21657 nodes, max von Mises 166.8 MPa, max displacement 0.1915 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21657 nodes, max von Mises 37 MPa, max displacement 0.05277 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36685 nodes, max von Mises 198.9 MPa, max displacement 0.1917 mm
[Fission 180] simulation Study 1 - Static Stress solved: 36685 nodes, max von Mises 37.17 MPa, max displacement 0.05282 mm
[Fission 180] shape check: Load Case 1: safety factor 2.915, 94.67 MPa at 3.995, -0.1942, 10, at the edge of what Fixed 1 holds (there 198.9 MPa, grown 1.18 times); elements 0.311 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 7.425, 37.17 MPa at 4, 0, 7.525, away from held edges; elements 1.17 mm there, evenness 0.17
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 2.92 (estimate 3.16), movement 0.1917 mm (estimate 0.1873), 52.86 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.121, met True: 12 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 94.67 MPa, is at 4, -0.194, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 44.93 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 44.93 g
KEPT inputs of make-2
[Fission 180] making the body: exit 0: ree5/Mod/Fission180/fission180/shape_study_make.py", line 145, in work
[Fission 180] Generative Study 1: outcome 1, 44.93 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 48.52 g, the same shape
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 30338 nodes, max von Mises 179.8 MPa, max displacement 0.1855 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30338 nodes, max von Mises 37.43 MPa, max displacement 0.06094 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45418 nodes, max von Mises 217.5 MPa, max displacement 0.186 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45418 nodes, max von Mises 35.37 MPa, max displacement 0.061 mm
[Fission 180] shape check: Load Case 1: safety factor 2.521, 109.5 MPa at 3.956, -0.5942, 0, at the edge of what Fixed 1 holds (there 217.5 MPa, grown 1.19 times); elements 0.313 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 4.795, 57.56 MPa at 18.03, 13.45, 10.74, in a crease, an inside corner of 119 degrees between two faces of its skin (at one point there 32.24 MPa); elements 0.66 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.52 (estimate 2.77), movement 0.186 mm (estimate 0.186), 48.73 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.3, too thin 0.199, met True: 20 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 109.5 MPa, is at 3.96, -0.594, 0 (0.000019 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 41.42 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 41.42 g
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 30037 nodes, max von Mises 174.4 MPa, max displacement 0.2184 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30037 nodes, max von Mises 46.43 MPa, max displacement 0.07194 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45993 nodes, max von Mises 221.1 MPa, max displacement 0.2186 mm
[Fission 180] simulation Study 1 - Static Stress solved: 45993 nodes, max von Mises 46.51 MPa, max displacement 0.07201 mm
[Fission 180] shape check: Load Case 1: safety factor 1.766, 156.3 MPa at -0.2317, -11.2, 10.71, in a crease, an inside corner of 152 degrees between two faces of its skin (at one point there 98.97 MPa); elements 2.12 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 5.336, 51.72 MPa at 18.84, -13.77, 11.25, in a crease, an inside corner of 159 degrees between two faces of its skin (at one point there 42.52 MPa); elements 0.484 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 3: safety factor 1.77 (estimate 2.51), movement 0.2186 mm (estimate 0.2313), 43.05 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.261, met False: 26 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 156.3 MPa, is at -0.232, -11.2, 10.7 (1.4 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.32 g, the same shape
KEPT inputs of make-5
[Fission 180] simulation Study 1 - Static Stress solved: 27038 nodes, max von Mises 183.5 MPa, max displacement 0.201 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27038 nodes, max von Mises 36.36 MPa, max displacement 0.06263 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42591 nodes, max von Mises 223.7 MPa, max displacement 0.2012 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42591 nodes, max von Mises 36.71 MPa, max displacement 0.06266 mm
[Fission 180] shape check: Load Case 1: safety factor 2.57, 107.4 MPa at 3.995, 0.1986, 10, at the edge of what Fixed 1 holds (there 223.7 MPa, grown 1.17 times); elements 0.306 mm there, evenness 0.3
[Fission 180] shape check: Aside: safety factor 4.421, 62.43 MPa at 17.82, 14, -1.564, in a crease, an inside corner of 157 degrees between two faces of its skin (at one point there 33.91 MPa); elements 0.641 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 54093 nodes, max von Mises 241.4 MPa, max displacement 0.2017 mm
[Fission 180] simulation Study 1 - Static Stress solved: 54093 nodes, max von Mises 58.64 MPa, max displacement 0.06281 mm
[Fission 180] shape check: Load Case 1: safety factor 2.557, 107.9 MPa at 3.998, -0.1342, 10, at the edge of what Fixed 1 holds (there 241.4 MPa, grown 1.17 times); elements 0.222 mm there, evenness 0.43
[Fission 180] shape check: Aside: safety factor 3.185, 86.67 MPa at 17.38, 13.53, -1.606, in a crease, an inside corner of 115 degrees between two faces of its skin (at one point there 58.64 MPa); elements 0.235 mm there, evenness 1
[Fission 180] shape check: elements at 4.885, 0.3222, 0.4951: 0.662 mm, before inf: finer
[Fission 180] shape check: elements at 17.38, 13.53, -1.606: 0.235 mm, before inf: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.57, 2.56
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 3: safety factor 2.56 (estimate 2.51), movement 0.2017 mm (estimate 0.2313), 46.37 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.13, too thin 0.261, met False: 26 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 107.9 MPa, is at 4, -0.134, 10 (0.000048 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 46.57 g, the same shape
KEPT inputs of make-6
[Fission 180] making the body: exit 0: ree5/Mod/Fission180/fission180/shape_study_make.py", line 145, in work
[Fission 180] Generative Study 1: outcome 1, 46.57 g of shape 2 is left out: The body could not be made into a clean solid (it goes through itself). Try cubes of another size. Next: 39.09 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 39.09 g
KEPT inputs of make-7
[Fission 180] simulation Study 1 - Static Stress solved: 25327 nodes, max von Mises 166.4 MPa, max displacement 0.3017 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25327 nodes, max von Mises 100.2 MPa, max displacement 0.08144 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40217 nodes, max von Mises 198.3 MPa, max displacement 0.3019 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40217 nodes, max von Mises 96.63 MPa, max displacement 0.08145 mm
[Fission 180] shape check: Load Case 1: safety factor 1.996, 138.3 MPa at 19.84, 6.547, 3.722, in a crease, an inside corner of 147 degrees between two faces of its skin (at one point there 116.2 MPa); elements 2.33 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 2.856, 96.63 MPa at 18.23, -14, -0.1528, away from held edges; elements 0.823 mm there, evenness 0.14
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 4: safety factor 2 (estimate 2.82), movement 0.3019 mm (estimate 0.255), 39.14 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.11, too thin 0.21, met False: 21 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 138.3 MPa, is at 19.8, 6.55, 3.72 (9.8 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 40.43 g, the same shape
KEPT inputs of make-8
[Fission 180] simulation Study 1 - Static Stress solved: 26978 nodes, max von Mises 176.5 MPa, max displacement 0.2769 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26978 nodes, max von Mises 72.87 MPa, max displacement 0.07489 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42038 nodes, max von Mises 207.2 MPa, max displacement 0.2771 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42038 nodes, max von Mises 72.94 MPa, max displacement 0.07491 mm
[Fission 180] shape check: Load Case 1: safety factor 2.531, 109.1 MPa at 3.995, 0.1938, 10, at the edge of what Fixed 1 holds (there 207.2 MPa, grown 1.18 times); elements 0.306 mm there, evenness 0.31
[Fission 180] shape check: Aside: safety factor 2.315, 119.2 MPa at 18.39, 13.69, 0.0593, in a crease, an inside corner of 146 degrees between two faces of its skin (at one point there 61.07 MPa); elements 1.06 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 6 of shape 4: safety factor 2.31 (estimate 2.82), movement 0.2771 mm (estimate 0.255), 40.52 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.11, too thin 0.21, met False: 21 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 119.2 MPa, is at 18.4, 13.7, 0.0593 (9.2 mm from the surface of Left)
[Fission 180] making the body: exit 0: sion180/fission180/generative_form.py", line 164, in work
[Fission 180] the form: form of 644 faces: The form crosses itself at 24 of its faces, so it is no solid but a surface body. Edit the form and pull those faces apart: then it is a solid again.
[Fission 180] Generative Study 1: outcome 1, no form: This body could not be made into a form that can be edited: it has thin or crowded places.
[Fission 180] Generative Study 1: done in 1860 s
generative real task Unrestricted {'goal': 'light', 'safety': 2.0, 'movement': None} done Meets the limits 1861 s
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.04873078215016787, 'safety': 2.521409294356517, 'movement': 0.185951372937073, 'stress': 109.46259324804991, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 2482 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a solid of Outcome 1 in the design 0.3 s, 18048 mm3 (the outcome: 18048)
generative real ok the kept and avoided bodies are as they were
generative real ok in the solid too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative form free, Outcome 1: No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok a form, or the reason and the solid No editable form came out of this part: it has thin or crowded places. Make a solid body of it.
generative real ok saved and opened again 4.09 MB
generative real done 14
wrapper done 1873 s
```

## free6: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 30847 nodes, max von Mises 175.4 MPa, max displacement 0.2113 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30847 nodes, max von Mises 43.99 MPa, max displacement 0.07089 mm
[Fission 180] simulation Study 1 - Static Stress solved: 46547 nodes, max von Mises 217 MPa, max displacement 0.2114 mm
[Fission 180] simulation Study 1 - Static Stress solved: 46547 nodes, max von Mises 44.01 MPa, max displacement 0.07092 mm
[Fission 180] shape check: Load Case 1: safety factor 2.29, 120.5 MPa at 0.1562, -10.99, -0.4057, in a crease, an inside corner of 126 degrees between two faces of its skin (at one point there 85.95 MPa); elements 0.922 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 5.02, 54.98 MPa at 43.06, -3.654, 13.54, in a crease, an inside corner of 108 degrees between two faces of its skin (at one point there 32.35 MPa); elements 0.627 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 108093 nodes, max von Mises 261.3 MPa, max displacement 0.212 mm
[Fission 180] simulation Study 1 - Static Stress solved: 108093 nodes, max von Mises 64.02 MPa, max displacement 0.0711 mm
[Fission 180] shape check: Load Case 1: safety factor 1.866, 147.9 MPa at 0.1735, -11.1, -0.2292, in a crease, an inside corner of 126 degrees between two faces of its skin (at one point there 146 MPa); elements 0.306 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 3.253, 84.85 MPa at 43.06, -3.654, 13.54, in a crease, an inside corner of 108 degrees between two faces of its skin (at one point there 47.53 MPa); elements 0.238 mm there, evenness 1
[Fission 180] shape check: elements at 0.1735, -11.1, -0.2292: 0.306 mm, before 1.49: finer
[Fission 180] shape check: elements at 43.06, -3.654, 13.54: 0.238 mm, before 1.45: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.29, 1.87
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.87 (estimate 2.69), movement 0.212 mm (estimate 0.2027), 44.14 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.176, met True: 18 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 147.9 MPa, is at 0.173, -11.1, -0.229 (1.1 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 46.63 g, the same shape
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 27292 nodes, max von Mises 183 MPa, max displacement 0.1983 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27292 nodes, max von Mises 35.58 MPa, max displacement 0.0644 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42426 nodes, max von Mises 221.9 MPa, max displacement 0.1985 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42426 nodes, max von Mises 35.73 MPa, max displacement 0.06443 mm
[Fission 180] shape check: Load Case 1: safety factor 2.53, 109.1 MPa at 0.5069, -11.2, -0.5508, in a crease, an inside corner of 127 degrees between two faces of its skin (at one point there 76.47 MPa); elements 1.99 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 6.359, 43.4 MPa at 42.87, -3.574, 13.8, in a crease, an inside corner of 120 degrees between two faces of its skin (at one point there 33.11 MPa); elements 0.457 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 90853 nodes, max von Mises 265.5 MPa, max displacement 0.1991 mm
[Fission 180] simulation Study 1 - Static Stress solved: 90853 nodes, max von Mises 47.91 MPa, max displacement 0.06457 mm
[Fission 180] shape check: Load Case 1: safety factor 1.914, 144.2 MPa at 0.5069, -11.2, -0.5508, in a crease, an inside corner of 127 degrees between two faces of its skin (at one point there 121 MPa); elements 0.298 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 4.276, 64.55 MPa at 42.68, -3.588, 13.55, in a crease, an inside corner of 120 degrees between two faces of its skin (at one point there 47.91 MPa); elements 0.142 mm there, evenness 1
[Fission 180] shape check: elements at 0.5069, -11.2, -0.5508: 0.298 mm, before 1.35: finer
[Fission 180] shape check: elements at 42.68, -3.588, 13.55: 0.142 mm, before 1.1: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.53, 1.91
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 1.91 (estimate 2.69), movement 0.1991 mm (estimate 0.2027), 46.8 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.176, met True: 18 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 144.2 MPa, is at 0.507, -11.2, -0.551 (1.3 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 49.02 g, the same shape
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 26464 nodes, max von Mises 183.6 MPa, max displacement 0.1859 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26464 nodes, max von Mises 35.25 MPa, max displacement 0.05909 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41693 nodes, max von Mises 220.3 MPa, max displacement 0.186 mm
[Fission 180] simulation Study 1 - Static Stress solved: 41693 nodes, max von Mises 35.27 MPa, max displacement 0.05913 mm
[Fission 180] shape check: Load Case 1: safety factor 2.517, 109.6 MPa at 3.995, 0.1963, 10, at the edge of what Fixed 1 holds (there 220.3 MPa, grown 1.2 times); elements 0.356 mm there, evenness 0.28
[Fission 180] shape check: Aside: safety factor 6.731, 41 MPa at 40.66, -4.696, 9.765, in a crease, an inside corner of 104 degrees between two faces of its skin (at one point there 28.78 MPa); elements 2.46 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 1: safety factor 2.52 (estimate 2.69), movement 0.186 mm (estimate 0.2027), 48.92 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.176, met True: 18 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 109.6 MPa, is at 4, 0.196, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 47.87 g, the same shape
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 27805 nodes, max von Mises 173.6 MPa, max displacement 0.1918 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27805 nodes, max von Mises 35.17 MPa, max displacement 0.06144 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42944 nodes, max von Mises 221.5 MPa, max displacement 0.1919 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42944 nodes, max von Mises 35.33 MPa, max displacement 0.06146 mm
[Fission 180] shape check: Load Case 1: safety factor 2.495, 110.6 MPa at -1.522, -10, 9.723, in a crease, an inside corner of 101 degrees between its skin and a face that stays (at one point there 75.59 MPa); elements 0.531 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 6.672, 41.37 MPa at -1.522, -10, 9.723, in a crease, an inside corner of 101 degrees between its skin and a face that stays (at one point there 22.58 MPa); elements 0.531 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 90579 nodes, max von Mises 269.3 MPa, max displacement 0.1924 mm
[Fission 180] simulation Study 1 - Static Stress solved: 90579 nodes, max von Mises 53.03 MPa, max displacement 0.06159 mm
[Fission 180] shape check: Load Case 1: safety factor 1.243, 222.1 MPa at -1.338, -10, 9.954, in a crease, an inside corner of 101 degrees between its skin and a face that stays (at one point there 148.3 MPa); elements 0.113 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 3.495, 78.97 MPa at -1.338, -10, 9.954, in a crease, an inside corner of 101 degrees between its skin and a face that stays (at one point there 53.03 MPa); elements 0.113 mm there, evenness 1
[Fission 180] shape check: elements at -1.338, -10, 9.954: 0.113 mm, before 1.8: finer
[Fission 180] shape check: elements at -1.338, -10, 9.954: 0.113 mm, before 1.8: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.49, 1.24
[Fission 180] Generative Study 1: outcome 1, body 4 of shape 1: safety factor 1.24 (estimate 2.69), movement 0.1924 mm (estimate 0.2027), 47.96 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.176, met True: 18 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 222.1 MPa, is at -1.34, -10, 9.95 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, next: 41.59 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 41.59 g
KEPT inputs of make-5
[Fission 180] simulation Study 1 - Static Stress solved: 38106 nodes, max von Mises 171.6 MPa, max displacement 0.2119 mm
[Fission 180] simulation Study 1 - Static Stress solved: 38106 nodes, max von Mises 44.38 MPa, max displacement 0.07435 mm
[Fission 180] simulation Study 1 - Static Stress solved: 53188 nodes, max von Mises 209.9 MPa, max displacement 0.212 mm
[Fission 180] simulation Study 1 - Static Stress solved: 53188 nodes, max von Mises 44.37 MPa, max displacement 0.07436 mm
[Fission 180] shape check: Load Case 1: safety factor 2.542, 108.6 MPa at -0.1566, 11.13, -0.3315, in a crease, an inside corner of 136 degrees between two faces of its skin (at one point there 94.78 MPa); elements 0.731 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 5.267, 52.4 MPa at 38.41, -6.495, -0.7976, in a crease, an inside corner of 130 degrees between two faces of its skin (at one point there 44.37 MPa); elements 2.45 mm there, evenness 1
[Fission 180] shape check: the thinnest rib, 3.13 mm at 46.9, -0.744, 10.9: elements of 1.24 mm, safety factor 12.3 there
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 122326 nodes, max von Mises 267.7 MPa, max displacement 0.2125 mm
[Fission 180] simulation Study 1 - Static Stress solved: 122326 nodes, max von Mises 58.86 MPa, max displacement 0.07455 mm
[Fission 180] shape check: Load Case 1: safety factor 2.121, 130.1 MPa at -0.1566, 11.13, -0.3315, in a crease, an inside corner of 136 degrees between two faces of its skin (at one point there 148.6 MPa); elements 0.279 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 4.565, 60.46 MPa at 38.28, -7.279, -0.4947, in a crease, an inside corner of 130 degrees between two faces of its skin (at one point there 48.08 MPa); elements 0.723 mm there, evenness 1
[Fission 180] shape check: the thinnest rib, 3.13 mm at 46.9, -0.744, 10.9: elements of 1.56 mm, safety factor 12 there
[Fission 180] shape check: elements at -0.1566, 11.13, -0.3315: 0.279 mm, before 1.45: finer
[Fission 180] shape check: elements at 38.28, -7.279, -0.4947: 0.723 mm, before 2.32: finer
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 146950 nodes, max von Mises 222.5 MPa, max displacement 0.2126 mm
[Fission 180] simulation Study 1 - Static Stress solved: 146950 nodes, max von Mises 74.72 MPa, max displacement 0.07458 mm
[Fission 180] shape check: Load Case 1: safety factor 2.12, 130.2 MPa at -0.7109, -11.2, 9.966, in a crease, an inside corner of 146 degrees between two faces of its skin (at one point there 141.7 MPa); elements 0.107 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 3.797, 72.69 MPa at 38.31, -7.122, -0.5553, in a crease, an inside corner of 130 degrees between two faces of its skin (at one point there 74.72 MPa); elements 0.191 mm there, evenness 1
[Fission 180] shape check: the thinnest rib, 3.13 mm at 46.9, -0.744, 10.9: elements of 1.26 mm, safety factor 12.2 there
[Fission 180] shape check: elements at -0.7109, -11.2, 9.966: 0.107 mm, before 0.208: finer
[Fission 180] shape check: elements at 38.31, -7.122, -0.5553: 0.191 mm, before 1.08: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.54, 2.12, 2.12
[Fission 180] Generative Study 1: outcome 1, body 5 of shape 2: safety factor 2.12 (estimate 1.82), movement 0.2126 mm (estimate 0.223), 43.35 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.14, too thin 0.228, met False: 23 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 130.2 MPa, is at -0.711, -11.2, 9.97 (1.2 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a sliver of a face
[Fission 180] Generative Study 1: outcome 1, next: 36.85 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 36.85 g
KEPT inputs of make-6
[Fission 180] simulation Study 1 - Static Stress solved: 26312 nodes, max von Mises 194.7 MPa, max displacement 0.3637 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26312 nodes, max von Mises 145.6 MPa, max displacement 0.1042 mm
[Fission 180] shape check: Load Case 1: safety factor 1.15, 240.1 MPa at 18.45, -11.49, -3.418, in a crease, an inside corner of 140 degrees between two faces of its skin (at one point there 189 MPa); elements 0.634 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 1.69, 163.3 MPa at 17.32, -14, 10.97, in a crease, an inside corner of 107 degrees between two faces of its skin (at one point there 123.8 MPa); elements 0.668 mm there, evenness 1
[Fission 180] shape check: the thinnest rib, 2.94 mm at 18.2, -5.56, 5: elements of 2.17 mm, safety factor 2.18 there
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 6 of shape 3: safety factor 1.15 (estimate 1.66), movement 0.3637 mm (estimate 0.3147), 36.89 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 0.941, too thin 0.357, met False: 36 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 240.1 MPa, is at 18.5, -11.5, -3.42 (9.2 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] the form: form of 702 faces: The form crosses itself at 1 of its faces, so it is no solid but a surface body. Edit the form and pull those faces apart: then it is a solid again.; form of 764 faces: The form crosses itself at 16 of its faces, so it is no solid but a surface body. Edit the form and pull those faces apart: then it is a solid again.; form of 1154 faces: valid True, 1 solids, volume 0.06 % off, holes -4 of -4
[Fission 180] simulation Study 1 - Static Stress solved: 30194 nodes, max von Mises 176.5 MPa, max displacement 0.2124 mm
[Fission 180] simulation Study 1 - Static Stress solved: 30194 nodes, max von Mises 46.96 MPa, max displacement 0.07461 mm
```

## print3: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 23977 nodes, max von Mises 172.6 MPa, max displacement 0.2158 mm
[Fission 180] simulation Study 1 - Static Stress solved: 23977 nodes, max von Mises 36.65 MPa, max displacement 0.06561 mm
[Fission 180] simulation Study 1 - Static Stress solved: 39491 nodes, max von Mises 210.4 MPa, max displacement 0.2159 mm
[Fission 180] simulation Study 1 - Static Stress solved: 39491 nodes, max von Mises 36.8 MPa, max displacement 0.06563 mm
[Fission 180] shape check: Load Case 1: safety factor 2.69, 102.6 MPa at 3.995, 0.1971, 0, at the edge of what Fixed 1 holds (there 210.4 MPa, grown 1.25 times); elements 0.307 mm there, evenness 0.33
[Fission 180] shape check: Aside: safety factor 7.301, 37.8 MPa at 37.94, 8.694, -2.215, in a crease, an inside corner of 165 degrees between two faces of its skin (at one point there 30.82 MPa); elements 1.85 mm there, evenness 1
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 86410 nodes, max von Mises 251.2 MPa, max displacement 0.2166 mm
[Fission 180] simulation Study 1 - Static Stress solved: 86410 nodes, max von Mises 37.46 MPa, max displacement 0.06584 mm
[Fission 180] shape check: Load Case 1: safety factor 1.801, 153.2 MPa at -1.907, -10, 0.0418, in a crease, an inside corner of 105 degrees between its skin and a face that stays (at one point there 94.38 MPa); elements 0.181 mm there, evenness 1
[Fission 180] shape check: Aside: safety factor 5.372, 51.38 MPa at -1.907, -10, 0.0418, in a crease, an inside corner of 105 degrees between its skin and a face that stays (at one point there 31.76 MPa); elements 0.181 mm there, evenness 1
[Fission 180] shape check: elements at -1.907, -10, 0.0418: 0.181 mm, before 1.71: finer
[Fission 180] shape check: elements at -1.907, -10, 0.0418: 0.181 mm, before 1.71: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.69, 1.8
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.8 (estimate 2.83), movement 0.2166 mm (estimate 0.2268), 48.85 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.09, too thin 0.144, met True: 14 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 153.2 MPa, is at -1.91, -10, 0.0418 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 52.22 g, the same shape
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 24539 nodes, max von Mises 165.7 MPa, max displacement 0.1981 mm
[Fission 180] simulation Study 1 - Static Stress solved: 24539 nodes, max von Mises 34.92 MPa, max displacement 0.05719 mm
```

## pair: what it printed

```
[Fission 180] Generative Study 1: 2 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, 26.54 g is estimated to give a safety factor of 0.808 where 2 is asked: searching for 39.17 g
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 28330 nodes, max von Mises 196.1 MPa, max displacement 0.2933 mm
[Fission 180] simulation Study 1 - Static Stress solved: 28330 nodes, max von Mises 48.34 MPa, max displacement 0.1055 mm
[Fission 180] simulation Study 1 - Static Stress solved: 44257 nodes, max von Mises 258.3 MPa, max displacement 0.2933 mm
[Fission 180] simulation Study 1 - Static Stress solved: 44257 nodes, max von Mises 49.15 MPa, max displacement 0.1055 mm
[Fission 180] shape check: Load Case 1: safety factor 1.687, 163.6 MPa at 3.995, 0.1996, 10, at the edge of what Fixed 1 holds (there 258.3 MPa, grown 1.23 times); elements 0.331 mm there, evenness 0.39
[Fission 180] shape check: Aside: safety factor 5.616, 49.15 MPa at 10.29, 9.373, 0, away from held edges; elements 0.956 mm there, evenness 0.11
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.69 (estimate 2.22), movement 0.2933 mm (estimate 0.2783), 39.03 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.25, too thin 0.0612, met True: 6 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 163.6 MPa, is at 4, 0.2, 10 (0.000017 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 45.08 g, the same shape
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 27714 nodes, max von Mises 190.3 MPa, max displacement 0.2521 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27714 nodes, max von Mises 40.4 MPa, max displacement 0.07311 mm
[Fission 180] simulation Study 1 - Static Stress solved: 44226 nodes, max von Mises 247.7 MPa, max displacement 0.2522 mm
[Fission 180] simulation Study 1 - Static Stress solved: 44226 nodes, max von Mises 42.32 MPa, max displacement 0.07313 mm
[Fission 180] shape check: Load Case 1: safety factor 2.099, 131.5 MPa at 3.995, 0.1985, 10, at the edge of what Fixed 1 holds (there 247.7 MPa, grown 1.25 times); elements 0.308 mm there, evenness 0.31
[Fission 180] shape check: Aside: safety factor 6.522, 42.32 MPa at 10.35, -10.24, 7.981, away from held edges; elements 1.54 mm there, evenness 0.097
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 59550 nodes, max von Mises 350.4 MPa, max displacement 0.253 mm
[Fission 180] simulation Study 1 - Static Stress solved: 59550 nodes, max von Mises 47.9 MPa, max displacement 0.07333 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.45, 0.138, 0.638, before 0.68, 0.308, 1.54
[Fission 180] shape check: Load Case 1: safety factor 2.095, 131.7 MPa at 3.994, -0.2259, 10, at the edge of what Fixed 1 holds (there 350.4 MPa, grown 1.25 times); elements 0.111 mm there, evenness 0.3
[Fission 180] shape check: Aside: safety factor 5.761, 47.9 MPa at 10.23, -9.82, 7.482, away from held edges; elements 0.718 mm there, evenness 0.21
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, checked with finer meshes: safety factors 2.1, 2.1
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 1: safety factor 2.1 (estimate 2.22), movement 0.253 mm (estimate 0.2783), 45.05 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.25, too thin 0.0612, met True: 6 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 131.7 MPa, is at 3.99, -0.226, 10 (0.000016 mm from the surface of Left)
[Fission 180] the form: form of 698 faces: valid True, 1 solids, volume 0.02 % off, holes -4 of -4
[Fission 180] simulation Study 1 - Static Stress solved: 24744 nodes, max von Mises 196.9 MPa, max displacement 0.2522 mm
[Fission 180] simulation Study 1 - Static Stress solved: 24744 nodes, max von Mises 40.4 MPa, max displacement 0.0734 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40105 nodes, max von Mises 246.8 MPa, max displacement 0.2525 mm
[Fission 180] simulation Study 1 - Static Stress solved: 40105 nodes, max von Mises 41.07 MPa, max displacement 0.07342 mm
[Fission 180] shape check: Load Case 1: safety factor 2.082, 132.6 MPa at 3.98, -0.3983, 0, at the edge of what Fixed 1 holds (there 246.8 MPa, grown 1.24 times); elements 0.353 mm there, evenness 0.29
[Fission 180] shape check: Aside: safety factor 6.721, 41.07 MPa at 1.461, 3.724, 10, at the edge of what Fixed 1 holds (there 41.07 MPa, grown 1.02 times); elements 0.348 mm there, evenness 0.34
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 2, a search for the objective
[Fission 180] Generative Study 1: outcome 2, 28.54 g is estimated to give a safety factor of 0.614 where 2 is asked: searching for 46.18 g
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 25250 nodes, max von Mises 187.1 MPa, max displacement 0.2193 mm
[Fission 180] simulation Study 1 - Static Stress solved: 25250 nodes, max von Mises 41.4 MPa, max displacement 0.06948 mm
[Fission 180] simulation Study 1 - Static Stress solved: 39968 nodes, max von Mises 238.8 MPa, max displacement 0.2195 mm
[Fission 180] simulation Study 1 - Static Stress solved: 39968 nodes, max von Mises 42.15 MPa, max displacement 0.06952 mm
[Fission 180] shape check: Load Case 1: safety factor 2.263, 122 MPa at 3.995, -0.1943, 10, at the edge of what Fixed 1 holds (there 238.8 MPa, grown 1.24 times); elements 0.303 mm there, evenness 0.32
[Fission 180] shape check: Aside: safety factor 6.548, 42.15 MPa at 1.461, -3.724, 0, at the edge of what Fixed 1 holds (there 42.15 MPa, grown 1.01 times); elements 0.354 mm there, evenness 0.29
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 49727 nodes, max von Mises 326.9 MPa, max displacement 0.2203 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49727 nodes, max von Mises 42.76 MPa, max displacement 0.06976 mm
[Fission 180] shape check: elements at the deciding places, mm: 0.442, 0.139, 0.281, 0.197, before 0.683, 0.303, 0.472, 0.354
[Fission 180] shape check: Load Case 1: safety factor 2.295, 120.3 MPa at 3.999, -0.0753, 10, at the edge of what Fixed 1 holds (there 326.9 MPa, grown 1.24 times); elements 0.13 mm there, evenness 0.23
[Fission 180] shape check: Aside: safety factor 6.455, 42.76 MPa at 1.705, -3.618, 0, at the edge of what Fixed 1 holds (there 42.76 MPa, grown 1.01 times); elements 0.17 mm there, evenness 0.26
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 2, checked with finer meshes: safety factors 2.26, 2.29
[Fission 180] Generative Study 1: outcome 2, body 1 of shape 1: safety factor 2.26 (estimate 2.54), movement 0.2203 mm (estimate 0.2062), 46.32 g
[Fission 180] Generative Study 1: outcome 2, its search: efficiency 1.28, too thin 0.0522, met True: 5 % of the shape is thinner than the 4.66 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 2, its highest stress, 122 MPa, is at 4, -0.194, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 2, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 2, out of reach or hanging: mesh 0.922 %, solid 0.689 %, the kept bodies' own 9.09 %
[Fission 180] the form: form of 678 faces: valid True, 1 solids, volume 79.56 % off, holes 0 of -6; form of 648 faces: valid True, 1 solids, volume 0.02 % off, holes -6 of -6
[Fission 180] simulation Study 1 - Static Stress solved: 29523 nodes, max von Mises 186.4 MPa, max displacement 0.2202 mm
[Fission 180] simulation Study 1 - Static Stress solved: 29523 nodes, max von Mises 49.21 MPa, max displacement 0.06969 mm
[Fission 180] simulation Study 1 - Static Stress solved: 48467 nodes, max von Mises 233.3 MPa, max displacement 0.2204 mm
[Fission 180] simulation Study 1 - Static Stress solved: 48467 nodes, max von Mises 53.33 MPa, max displacement 0.06977 mm
[Fission 180] shape check: Load Case 1: safety factor 2.329, 118.5 MPa at 3.995, 0.1949, 10, at the edge of what Fixed 1 holds (there 233.3 MPa, grown 1.26 times); elements 0.314 mm there, evenness 0.3
[Fission 180] shape check: Aside: safety factor 5.175, 53.33 MPa at 15.67, 10.01, 13.71, away from held edges; elements 0.201 mm there, evenness 0.0056
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: done, done in 1491 s
generative real task Unrestricted {'goal': 'stiff', 'mass': None, 'safety': 2.0} done Meets the limits 1492 s
generative real task 3D print, up +Z {'goal': 'stiff', 'mass': None, 'safety': 2.0} done Meets the limits 1492 s
generative real ok every outcome is there 2 of 2
generative real ok one of them is recommended {'at': [3.9953, -0.1943, 10.0], 'cases': [{'at': [3.9953, -0.1943, 10.0], 'edge': 0.3032469193036079, 'even': 0.31841, 'id': '1', 'label': 'Load Case 1', 'movement': 0.21952184113752923, 'places': [[[4.9157, -0.128, 9.544], 0.6831965501663594], [[3.9953, -0.1943, 10.0], 0.3032469193036079]], 'safety': 2.263196531385881, 'stress': 121.95140641674185, 'where': 'at the edge of what Fixed 1 holds (there 238.8 MPa, grown 1.24 times)'}, {'at': [1.4614, -3.7235, 0.0], 'edge': 0.3538500059433992, 'even': 0.293935, 'id': '2', 'label': 'Aside', 'movement': 0.06952152663457269, 'places': [[[1.485, 3.7141, 1.0994], 0.4723571414784514], [[1.4614, -3.7235, 0.0], 0.3538500059433992]], 'safety': 6.5480507749524755, 'stress': 42.14994805106763, 'where': 'at the edge of what Fixed 1 holds (there 42.15 MPa, grown 1.01 times)'}], 'cube': 2.3313906733005823, 'for
generative real {'title': 'Outcome 1', 'mass': 0.04505082516316227, 'safety': 2.095234999666025, 'movement': 0.25301789824528054, 'stress': 131.72746734566465, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1540 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative form pair, Outcome 1: As an editable form: safety factor 2.08, 44.94 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a form of Outcome 1 in the design 12.4 s, 16645 mm3 (the outcome: 16685)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real {'title': 'Outcome 2', 'mass': 0.04631831014221901, 'safety': 2.263196531385881, 'movement': 0.2202815041481016, 'stress': 121.95140641674185, 'state': 'meets', 'why': '', 'make': {'area': 71.02481249299328, 'kept': 0.09114252595493676, 'level': 0, 'share': 0.009221557050631672, 'words': '0.92 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 9.1 % more.'}}
generative real ok Outcome 2: one valid closed solid 1620 faces
generative real ok Outcome 2: no strip of a face in its space []
generative real ok Outcome 2: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 2: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative real ok it can be made so 0.92 % of its surface hangs over flatter than 45 degrees and needs supports. The bodies you keep and their holes: 9.1 % more.
generative form pair, Outcome 2: As an editable form: safety factor 2.33, 46.2 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 2 made from Outcome 2
generative real ok a form of Outcome 2 in the design 25.3 s, 17113 mm3 (the outcome: 17155)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 15.17 MB
generative real done 28
wrapper done 1551 s
```

## gravity: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, 26.54 g is estimated to give a safety factor of 0.866 where 2 is asked: searching for 38.27 g
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 27265 nodes, max von Mises 208.1 MPa, max displacement 0.3026 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27265 nodes, max von Mises 70.95 MPa, max displacement 0.1133 mm
[Fission 180] simulation Study 1 - Static Stress solved: 27265 nodes, max von Mises 7.504 MPa, max displacement 0.009326 mm
[Fission 180] simulation Study 1 - Static Stress solved: 43504 nodes, max von Mises 256.8 MPa, max displacement 0.3032 mm
[Fission 180] simulation Study 1 - Static Stress solved: 43504 nodes, max von Mises 73.15 MPa, max displacement 0.1133 mm
[Fission 180] simulation Study 1 - Static Stress solved: 43504 nodes, max von Mises 9.451 MPa, max displacement 0.009346 mm
[Fission 180] shape check: Load Case 1: safety factor 1.146, 240.8 MPa at 3.995, 0.1927, 10, at the edge of what Fixed 1 holds (there 256.8 MPa, grown 1.24 times); elements 0.306 mm there, evenness 0.34
[Fission 180] shape check: Aside: safety factor 3.773, 73.15 MPa at 10.31, 9.353, 10, away from held edges; elements 0.693 mm there, evenness 0.24
[Fission 180] shape check: Own weight: safety factor 15, 7.651 MPa at 3.995, 0.1927, 10, at the edge of what Fixed 1 holds (there 9.451 MPa, grown 1.24 times); elements 0.306 mm there, evenness 0.34
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.15 (estimate 2.22), movement 0.3032 mm (estimate 0.2886), 38.24 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.23, too thin 0.0429, met True: The ribs are only about two cubes (4.7 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 240.8 MPa, is at 4, 0.193, 10 (0 mm from the surface of Left)
[Fission 180] Generative Study 1: outcome 1, the solid of this body has a strip of a face
[Fission 180] Generative Study 1: outcome 1, next: 50.24 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 50.24 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 26111 nodes, max von Mises 188.7 MPa, max displacement 0.2414 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26111 nodes, max von Mises 35.56 MPa, max displacement 0.05733 mm
[Fission 180] simulation Study 1 - Static Stress solved: 26111 nodes, max von Mises 9.247 MPa, max displacement 0.009826 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42875 nodes, max von Mises 229.4 MPa, max displacement 0.2414 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42875 nodes, max von Mises 35.92 MPa, max displacement 0.05734 mm
[Fission 180] simulation Study 1 - Static Stress solved: 42875 nodes, max von Mises 11.22 MPa, max displacement 0.009825 mm
[Fission 180] shape check: Load Case 1: safety factor 2.407, 114.6 MPa at 3.995, -0.1953, 0, at the edge of what Fixed 1 holds (there 229.4 MPa, grown 1.17 times); elements 0.338 mm there, evenness 0.36
[Fission 180] shape check: Aside: safety factor 7.684, 35.92 MPa at 4, 0, 4.668, away from held edges; elements 1.5 mm there, evenness 0.19
[Fission 180] shape check: Own weight: safety factor 15, 5.444 MPa at 3.995, -0.1953, 0, at the edge of what Fixed 1 holds (there 11.22 MPa, grown 1.18 times); elements 0.338 mm there, evenness 0.36
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 66590 nodes, max von Mises 292.6 MPa, max displacement 0.2428 mm
[Fission 180] simulation Study 1 - Static Stress solved: 66590 nodes, max von Mises 36.01 MPa, max displacement 0.05753 mm
[Fission 180] simulation Study 1 - Static Stress solved: 66590 nodes, max von Mises 14.3 MPa, max displacement 0.009864 mm
[Fission 180] shape check: Load Case 1: safety factor 2.368, 116.6 MPa at 3.999, -0.0822, 0, at the edge of what Fixed 1 holds (there 292.6 MPa, grown 1.17 times); elements 0.154 mm there, evenness 0.44
[Fission 180] shape check: Aside: safety factor 7.664, 36.01 MPa at 4, 0, 4.154, away from held edges; elements 0.765 mm there, evenness 0.38
[Fission 180] shape check: Own weight: safety factor 15, 5.518 MPa at 3.999, -0.0822, 0, at the edge of what Fixed 1 holds (there 14.3 MPa, grown 1.18 times); elements 0.154 mm there, evenness 0.44
[Fission 180] shape check: elements at 4.91, -0.3291, 0.4379: 0.51 mm, before 0.727: finer
[Fission 180] shape check: elements at 3.995, -0.1953, 0: 0.15 mm, before 0.338: finer
[Fission 180] shape check: elements at 4, 0, 4.668: 0.834 mm, before 1.5: finer
[Fission 180] shape check: elements at 4.91, -0.3291, 0.4379: 0.51 mm, before 0.727: finer
[Fission 180] shape check: elements at 3.995, -0.1953, 0: 0.15 mm, before 0.338: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 2.41, 2.37
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 2.37 (estimate 2.59), movement 0.2428 mm (estimate 0.2438), 50.31 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.17, too thin 0.0889, met True: 9 % of the shape is thinner than the 6.99 mm its ribs should have: let more material stay, or use cubes smaller than 2.33 mm.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 116.6 MPa, is at 4, -0.0822, 0 (0 mm from the surface of Left)
[Fission 180] the form: form of 682 faces: The form crosses itself at 22 of its faces, so it is no solid but a surface body. Edit the form and pull those faces apart: then it is a solid again.; form of 632 faces: valid True, 1 solids, volume 0.11 % off, holes -4 of -4
[Fission 180] simulation Study 1 - Static Stress solved: 21938 nodes, max von Mises 178.6 MPa, max displacement 0.2423 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21938 nodes, max von Mises 35.93 MPa, max displacement 0.0576 mm
[Fission 180] simulation Study 1 - Static Stress solved: 21938 nodes, max von Mises 8.703 MPa, max displacement 0.009837 mm
[Fission 180] simulation Study 1 - Static Stress solved: 37821 nodes, max von Mises 219.5 MPa, max displacement 0.242 mm
[Fission 180] simulation Study 1 - Static Stress solved: 37821 nodes, max von Mises 35.87 MPa, max displacement 0.05756 mm
[Fission 180] simulation Study 1 - Static Stress solved: 37821 nodes, max von Mises 10.74 MPa, max displacement 0.009823 mm
[Fission 180] shape check: Load Case 1: safety factor 2.421, 114 MPa at 3.759, 1.368, 10, at the edge of what Fixed 1 holds (there 219.5 MPa, grown 1.22 times); elements 0.347 mm there, evenness 0.35
[Fission 180] shape check: Aside: safety factor 7.694, 35.87 MPa at 4, 0, 2.356, away from held edges; elements 1.1 mm there, evenness 0.2
[Fission 180] shape check: Own weight: safety factor 15, 5.381 MPa at 3.759, 1.368, 10, at the edge of what Fixed 1 holds (there 10.74 MPa, grown 1.22 times); elements 0.347 mm there, evenness 0.35
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 68182 nodes, max von Mises 284 MPa, max displacement 0.244 mm
[Fission 180] simulation Study 1 - Static Stress solved: 68182 nodes, max von Mises 36.15 MPa, max displacement 0.05787 mm
[Fission 180] simulation Study 1 - Static Stress solved: 68182 nodes, max von Mises 13.87 MPa, max displacement 0.009883 mm
[Fission 180] shape check: Load Case 1: safety factor 2.394, 115.3 MPa at 3.871, 1.009, 10, at the edge of what Fixed 1 holds (there 284 MPa, grown 1.22 times); elements 0.156 mm there, evenness 0.48
[Fission 180] shape check: Aside: safety factor 7.635, 36.15 MPa at 4, 0, 4.798, away from held edges; elements 0.817 mm there, evenness 0.16
[Fission 180] shape check: Own weight: safety factor 15, 5.438 MPa at 3.871, 1.009, 10, at the edge of what Fixed 1 holds (there 13.87 MPa, grown 1.22 times); elements 0.156 mm there, evenness 0.48
[Fission 180] shape check: elements at 5.006, 0.1707, 9.699: 0.455 mm, before 0.67: finer
[Fission 180] shape check: elements at 3.759, 1.368, 10: 0.139 mm, before 0.347: finer
[Fission 180] shape check: elements at 4, 0, 2.356: 0.576 mm, before 1.1: finer
[Fission 180] shape check: elements at 4.794, -1.031, 0.475: 0.439 mm, before 0.684: finer
[Fission 180] shape check: elements at 3.759, 1.368, 10: 0.139 mm, before 0.347: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, the form checked with finer meshes: safety factors 2.42, 2.39
[Fission 180] Generative Study 1: done in 1105 s
generative real task Unrestricted {'goal': 'stiff', 'mass': None, 'safety': 2.0} done Meets the limits 1106 s
generative real ok its own weight bends it, in a load case of its own [{'at': [3.9992, -0.0822, 0.0], 'edge': 0.15425549245289366, 'even': 0.444591, 'id': '3', 'label': 'Own weight', 'movement': 0.0098635766399543, 'places': [[[4.9297, -0.2715, 9.6298], 0.6102001277125496], [[3.9992, -0.0822, 0.0], 0.15425549245289366]], 'safety': 15.0, 'stress': 5.518013189526832, 'where': 'at the edge of what Fixed 1 holds (there 14.3 MPa, grown 1.18 times)'}]
generative real ok every outcome is there 1 of 1
generative real {'title': 'Outcome 1', 'mass': 0.05030830064398171, 'safety': 2.3679993601334104, 'movement': 0.2427917585113809, 'stress': 116.55408554859173, 'state': 'meets', 'why': '', 'make': {'area': 0.0, 'kept': 0.0, 'level': 0, 'share': 0.0, 'words': 'Any shape was allowed: check yourself how to make it.'}}
generative real ok Outcome 1: one valid closed solid 1386 faces
generative real ok Outcome 1: no strip of a face in its space []
generative real ok Outcome 1: the avoided body and the holes are free 0 mm3 inside
generative real ok Outcome 1: the kept bodies are in it 0 mm3 missing
generative real ok it holds what was asked meets:
generative form gravity, Outcome 1: As an editable form: safety factor 2.39, 50.15 g.
generative real ok a form, or the reason and the solid
[Fission 180] Design from Outcome 1 made from Outcome 1
generative real ok a form of Outcome 1 in the design 8.5 s, 18576 mm3 (the outcome: 18633)
generative real ok the kept and avoided bodies are as they were
generative real ok in the form too the holes are free and the kept bodies whole 0 0
generative real ok it weighs what the outcome does
generative real ok one Undo takes it away
generative real ok Redo brings it back
generative real ok saved and opened again 5.89 MB
generative real done 15
wrapper done 1122 s
```

## bracket: what it printed

```
generative ok bracket: round faces
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: the pin hole's radius
generative ok bracket: its area
generative ok bracket: the pin hole's radius
generative ok bracket: its area
generative ok bracket: between the two bolts in front
generative ok bracket: between the two behind
generative ok bracket: between the lugs' middles
BENCH face of Bolt 1: radius 5.1625 mm, area 291.93 mm2
BENCH face of Bolt 2: radius 5.1625 mm, area 291.93 mm2
BENCH face of Bolt 3: radius 5.1625 mm, area 291.93 mm2
BENCH face of Bolt 4: radius 5.1625 mm, area 291.93 mm2
BENCH face of Lug 1: radius 9.5250 mm, area 718.17 mm2
BENCH face of Lug 2: radius 9.5250 mm, area 718.17 mm2
bracket materials [{'youngs_mpa': 114000.0, 'poisson': 0.33000001311302185, 'density': 4430.0, 'yield_mpa': 910.0, 'ultimate_mpa': 975.5, 'key': 'titanium', 'name': 'Titanium'}]
bracket precheck []
[Fission 180] Generative Study 1: 2 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
[Fission 180] simulation Study 1 - Static Stress solved: 52219 nodes, max von Mises 1431 MPa, max displacement 0.3563 mm
[Fission 180] simulation Study 1 - Static Stress solved: 52219 nodes, max von Mises 980.2 MPa, max displacement 0.3057 mm
[Fission 180] simulation Study 1 - Static Stress solved: 52219 nodes, max von Mises 794.7 MPa, max displacement 0.1937 mm
[Fission 180] simulation Study 1 - Static Stress solved: 52219 nodes, max von Mises 394 MPa, max displacement 0.1202 mm
[Fission 180] simulation Study 1 - Static Stress solved: 106783 nodes, max von Mises 1690 MPa, max displacement 0.3565 mm
[Fission 180] simulation Study 1 - Static Stress solved: 106783 nodes, max von Mises 1137 MPa, max displacement 0.3059 mm
[Fission 180] simulation Study 1 - Static Stress solved: 106783 nodes, max von Mises 1001 MPa, max displacement 0.1938 mm
[Fission 180] simulation Study 1 - Static Stress solved: 106783 nodes, max von Mises 495.3 MPa, max displacement 0.1203 mm
[Fission 180] shape check: Up: safety factor 1.102, 825.5 MPa at 21.16, 16.25, 0, at the edge of what Fixed 1 holds (there 1690 MPa, grown 1.21 times); elements 0.429 mm there, evenness 0.26
[Fission 180] shape check: Out: safety factor 1.417, 642.3 MPa at 20.88, 14.31, 0, at the edge of what Fixed 1 holds (there 1121 MPa, grown 1.19 times); elements 0.479 mm there, evenness 0.32
[Fission 180] shape check: Slanted: safety factor 1.682, 541 MPa at 21.01, 17.25, 0, at the edge of what Fixed 1 holds (there 736.3 MPa, grown 1.21 times); elements 0.404 mm there, evenness 0.36
[Fission 180] shape check: Twist: safety factor 2.338, 389.3 MPa at 33.11, 91.25, 0, at the edge of what Fixed 1 holds (there 495.3 MPa, grown 1.22 times); elements 0.397 mm there, evenness 0.28
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 127353 nodes, max von Mises 2250 MPa, max displacement 0.3576 mm
[Fission 180] simulation Study 1 - Static Stress solved: 127353 nodes, max von Mises 1486 MPa, max displacement 0.3074 mm
[Fission 180] simulation Study 1 - Static Stress solved: 127353 nodes, max von Mises 1235 MPa, max displacement 0.1944 mm
[Fission 180] simulation Study 1 - Static Stress solved: 127353 nodes, max von Mises 629.9 MPa, max displacement 0.1217 mm
[Fission 180] shape check: Up: safety factor 1.111, 818.9 MPa at 21.02, 14.81, 0, at the edge of what Fixed 1 holds (there 2250 MPa, grown 1.21 times); elements 0.186 mm there, evenness 0.26
[Fission 180] shape check: Out: safety factor 1.384, 657.7 MPa at 21.02, 14.81, 0, at the edge of what Fixed 1 holds (there 1486 MPa, grown 1.19 times); elements 0.186 mm there, evenness 0.26
[Fission 180] shape check: Slanted: safety factor 1.679, 542.1 MPa at 20.99, 17.31, 0, at the edge of what Fixed 1 holds (there 997.2 MPa, grown 1.21 times); elements 0.165 mm there, evenness 0.39
[Fission 180] shape check: Twist: safety factor 1.516, 600.4 MPa at 32.96, 90.57, 0, at the edge of what Fixed 1 holds (there 629.9 MPa, grown 1.22 times); elements 0.184 mm there, evenness 0.41
[Fission 180] shape check: elements at 155.8, 15.23, 0.8404: 0.632 mm, before 0.916: finer
[Fission 180] shape check: elements at 21.16, 16.25, 0: 0.224 mm, before 0.429: finer
[Fission 180] shape check: elements at 36.81, 76.68, 10: 0.633 mm, before 1.48: finer
[Fission 180] shape check: elements at 20.88, 14.31, 0: 0.2 mm, before 0.479: finer
[Fission 180] shape check: elements at 36.19, 76.19, 10.13: 0.647 mm, before 1.2: finer
[Fission 180] shape check: elements at 21.01, 17.25, 0: 0.171 mm, before 0.404: finer
[Fission 180] shape check: elements at 75.41, 43, 56.14: 0.838 mm, before 3.03: finer
[Fission 180] shape check: elements at 33.11, 91.25, 0: 0.178 mm, before 0.397: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, it checked with finer meshes: safety factors 1.1, 1.11
[Fission 180] Generative Study 1: outcome 1, body 1 of shape 1: safety factor 1.1 (estimate 1.63), movement 0.3576 mm (estimate 0.356), 469.6 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 2.03, too thin 0.0436, met True: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 1, its highest stress, 825.5 MPa, is at 21.2, 16.3, 0 (0 mm from the surface of Bolt 1)
[Fission 180] Generative Study 1: outcome 1, next: 399.2 g, another shape
[Fission 180] Generative Study 1: outcome 1, a search for 399.2 g
KEPT inputs of make-2
[Fission 180] simulation Study 1 - Static Stress solved: 46120 nodes, max von Mises 1587 MPa, max displacement 0.4941 mm
[Fission 180] simulation Study 1 - Static Stress solved: 46120 nodes, max von Mises 1181 MPa, max displacement 0.4472 mm
[Fission 180] simulation Study 1 - Static Stress solved: 46120 nodes, max von Mises 939 MPa, max displacement 0.2222 mm
[Fission 180] simulation Study 1 - Static Stress solved: 46120 nodes, max von Mises 483.8 MPa, max displacement 0.2231 mm
[Fission 180] simulation Study 1 - Static Stress solved: 96063 nodes, max von Mises 2016 MPa, max displacement 0.4943 mm
[Fission 180] simulation Study 1 - Static Stress solved: 96063 nodes, max von Mises 1390 MPa, max displacement 0.4479 mm
[Fission 180] simulation Study 1 - Static Stress solved: 96063 nodes, max von Mises 1102 MPa, max displacement 0.2226 mm
[Fission 180] simulation Study 1 - Static Stress solved: 96063 nodes, max von Mises 550.7 MPa, max displacement 0.2233 mm
[Fission 180] shape check: Up: safety factor 0.8986, 1013 MPa at 20.66, 13.78, 0, at the edge of what Fixed 1 holds (there 2016 MPa, grown 1.19 times); elements 0.414 mm there, evenness 0.39
[Fission 180] shape check: Out: safety factor 1.064, 855.2 MPa at 20.66, 13.78, 0, at the edge of what Fixed 1 holds (there 1390 MPa, grown 1.18 times); elements 0.414 mm there, evenness 0.39
[Fission 180] shape check: Slanted: safety factor 1.533, 593.8 MPa at 21.16, 16.25, 0, at the edge of what Fixed 1 holds (there 787.1 MPa, grown 1.22 times); elements 0.424 mm there, evenness 0.24
[Fission 180] shape check: Twist: safety factor 1.725, 527.5 MPa at 33.14, 92.5, 0, at the edge of what Fixed 1 holds (there 547.9 MPa, grown 1.16 times); elements 0.438 mm there, evenness 0.22
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 2 of shape 2: safety factor 0.899 (estimate 1.14), movement 0.4943 mm (estimate 0.5083), 400 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.64, too thin 0.0473, met True
[Fission 180] Generative Study 1: outcome 1, its highest stress, 1013 MPa, is at 20.7, 13.8, 0 (0 mm from the surface of Bolt 1)
[Fission 180] Generative Study 1: outcome 1, next: 441.7 g, the same shape
KEPT inputs of make-3
[Fission 180] simulation Study 1 - Static Stress solved: 46371 nodes, max von Mises 1630 MPa, max displacement 0.4612 mm
[Fission 180] simulation Study 1 - Static Stress solved: 46371 nodes, max von Mises 1170 MPa, max displacement 0.4123 mm
[Fission 180] simulation Study 1 - Static Stress solved: 46371 nodes, max von Mises 913 MPa, max displacement 0.1993 mm
[Fission 180] simulation Study 1 - Static Stress solved: 46371 nodes, max von Mises 481.7 MPa, max displacement 0.187 mm
[Fission 180] simulation Study 1 - Static Stress solved: 94651 nodes, max von Mises 1901 MPa, max displacement 0.4615 mm
[Fission 180] simulation Study 1 - Static Stress solved: 94651 nodes, max von Mises 1297 MPa, max displacement 0.4124 mm
[Fission 180] simulation Study 1 - Static Stress solved: 94651 nodes, max von Mises 1069 MPa, max displacement 0.1996 mm
[Fission 180] simulation Study 1 - Static Stress solved: 94651 nodes, max von Mises 509.2 MPa, max displacement 0.1863 mm
[Fission 180] shape check: Up: safety factor 0.9151, 994.4 MPa at 20.79, 14.08, 0, at the edge of what Fixed 1 holds (there 1897 MPa, grown 1.16 times); elements 0.434 mm there, evenness 0.19
[Fission 180] shape check: Out: safety factor 1.104, 824.5 MPa at 18.79, 11.65, 0, at the edge of what Fixed 1 holds (there 1297 MPa, grown 1.15 times); elements 0.436 mm there, evenness 0.37
[Fission 180] shape check: Slanted: safety factor 1.289, 706.1 MPa at 21.16, 16.25, 0, at the edge of what Fixed 1 holds (there 755.4 MPa, grown 1.2 times); elements 0.465 mm there, evenness 0.24
[Fission 180] shape check: Twist: safety factor 1.787, 509.2 MPa at 144.9, 92.51, 0, at the edge of what Fixed 1 holds (there 509.2 MPa, grown 1.15 times); elements 0.484 mm there, evenness 0.3
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, body 3 of shape 2: safety factor 0.915 (estimate 1.14), movement 0.4615 mm (estimate 0.5083), 440.7 g
[Fission 180] Generative Study 1: outcome 1, its search: efficiency 1.64, too thin 0.0473, met True
[Fission 180] Generative Study 1: outcome 1, its highest stress, 994.4 MPa, is at 20.8, 14.1, 0 (0 mm from the surface of Bolt 1)
[Fission 180] the form: form of 1956 faces: The form crosses itself at 10 of its faces, so it is no solid but a surface body. Edit the form and pull those faces apart: then it is a solid again.; form of 1996 faces: The form crosses itself at 7 of its faces, so it is no solid but a surface body. Edit the form and pull those faces apart: then it is a solid again.; form of 3004 faces: valid True, 1 solids, volume 0.01 % off, holes -8 of -8
[Fission 180] simulation Study 1 - Static Stress solved: 105812 nodes, max von Mises 1407 MPa, max displacement 0.361 mm
[Fission 180] simulation Study 1 - Static Stress solved: 105812 nodes, max von Mises 923.6 MPa, max displacement 0.3062 mm
[Fission 180] simulation Study 1 - Static Stress solved: 105812 nodes, max von Mises 752.5 MPa, max displacement 0.195 mm
[Fission 180] simulation Study 1 - Static Stress solved: 105812 nodes, max von Mises 388.4 MPa, max displacement 0.1216 mm
[Fission 180] simulation Study 1 - Static Stress solved: 163362 nodes, max von Mises 1780 MPa, max displacement 0.3613 mm
[Fission 180] simulation Study 1 - Static Stress solved: 163362 nodes, max von Mises 1123 MPa, max displacement 0.306 mm
[Fission 180] simulation Study 1 - Static Stress solved: 163362 nodes, max von Mises 943 MPa, max displacement 0.195 mm
[Fission 180] simulation Study 1 - Static Stress solved: 163362 nodes, max von Mises 466.1 MPa, max displacement 0.1216 mm
[Fission 180] shape check: Up: safety factor 1.106, 823 MPa at 21.16, 15.76, 0, at the edge of what Fixed 1 holds (there 1780 MPa, grown 1.23 times); elements 0.447 mm there, evenness 0.3
[Fission 180] shape check: Out: safety factor 1.389, 655.3 MPa at 21.16, 15.76, 0, at the edge of what Fixed 1 holds (there 1123 MPa, grown 1.22 times); elements 0.447 mm there, evenness 0.3
[Fission 180] shape check: Slanted: safety factor 1.694, 537.2 MPa at 21.01, 17.26, 0, at the edge of what Fixed 1 holds (there 738.8 MPa, grown 1.2 times); elements 0.47 mm there, evenness 0.31
[Fission 180] shape check: Twist: safety factor 2.405, 378.4 MPa at 20.49, 13.45, 0, at the edge of what Fixed 1 holds (there 380.2 MPa, grown 1.21 times); elements 0.446 mm there, evenness 0.4
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 210770 nodes, max von Mises 2291 MPa, max displacement 0.363 mm
[Fission 180] simulation Study 1 - Static Stress solved: 210770 nodes, max von Mises 1501 MPa, max displacement 0.3078 mm
[Fission 180] simulation Study 1 - Static Stress solved: 210770 nodes, max von Mises 971.5 MPa, max displacement 0.1957 mm
[Fission 180] simulation Study 1 - Static Stress solved: 210770 nodes, max von Mises 502.8 MPa, max displacement 0.1227 mm
[Fission 180] shape check: Up: safety factor 1.105, 823.2 MPa at 21.11, 15.24, 0, at the edge of what Fixed 1 holds (there 2291 MPa, grown 1.23 times); elements 0.196 mm there, evenness 0.32
[Fission 180] shape check: Out: safety factor 1.445, 629.7 MPa at 20.95, 14.54, 0, at the edge of what Fixed 1 holds (there 1501 MPa, grown 1.22 times); elements 0.24 mm there, evenness 0.29
[Fission 180] shape check: Slanted: safety factor 1.758, 517.7 MPa at 21.16, 16.11, 0, at the edge of what Fixed 1 holds (there 942.3 MPa, grown 1.2 times); elements 0.175 mm there, evenness 0.35
[Fission 180] shape check: Twist: safety factor 2.265, 401.8 MPa at 20.95, 14.54, 0, at the edge of what Fixed 1 holds (there 502.8 MPa, grown 1.21 times); elements 0.24 mm there, evenness 0.29
[Fission 180] shape check: elements at 155.6, 16.25, 0.5207: 0.533 mm, before 0.761: finer
[Fission 180] shape check: elements at 21.16, 15.76, 0: 0.198 mm, before 0.447: finer
[Fission 180] shape check: elements at 36.88, 77.01, 9.785: 1.34 mm, before 2.26: finer
[Fission 180] shape check: elements at 21.16, 15.76, 0: 0.198 mm, before 0.447: finer
[Fission 180] shape check: elements at 36.88, 77.01, 9.785: 1.34 mm, before 2.26: finer
[Fission 180] shape check: elements at 21.01, 17.26, 0: 0.231 mm, before 0.47: finer
[Fission 180] shape check: elements at 103, 43, 50.21: 3.69 mm, before 6.9: finer
[Fission 180] shape check: elements at 20.49, 13.45, 0: 0.199 mm, before 0.446: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 1, the form checked with finer meshes: safety factors 1.11, 1.11
[Fission 180] Generative Study 1: outcome 2, a search for the objective
KEPT inputs of make-4
[Fission 180] simulation Study 1 - Static Stress solved: 48591 nodes, max von Mises 1243 MPa, max displacement 0.3165 mm
[Fission 180] simulation Study 1 - Static Stress solved: 48591 nodes, max von Mises 692.2 MPa, max displacement 0.1972 mm
[Fission 180] simulation Study 1 - Static Stress solved: 48591 nodes, max von Mises 665.7 MPa, max displacement 0.1955 mm
[Fission 180] simulation Study 1 - Static Stress solved: 48591 nodes, max von Mises 261.3 MPa, max displacement 0.05757 mm
[Fission 180] simulation Study 1 - Static Stress solved: 100071 nodes, max von Mises 1505 MPa, max displacement 0.3136 mm
[Fission 180] simulation Study 1 - Static Stress solved: 100071 nodes, max von Mises 855.2 MPa, max displacement 0.1948 mm
[Fission 180] simulation Study 1 - Static Stress solved: 100071 nodes, max von Mises 846.7 MPa, max displacement 0.194 mm
[Fission 180] simulation Study 1 - Static Stress solved: 100071 nodes, max von Mises 331.1 MPa, max displacement 0.05721 mm
[Fission 180] shape check: Up: safety factor 1.291, 704.9 MPa at 21.1, 15.23, 0, at the edge of what Fixed 1 holds (there 1491 MPa, grown 1.2 times); elements 0.458 mm there, evenness 0.34
[Fission 180] shape check: Out: safety factor 2.315, 393.1 MPa at 21.1, 15.23, 0, at the edge of what Fixed 1 holds (there 855.2 MPa, grown 1.21 times); elements 0.458 mm there, evenness 0.34
[Fission 180] shape check: Slanted: safety factor 2.24, 406.3 MPa at 21.16, 16.26, 0, at the edge of what Fixed 1 holds (there 684.6 MPa, grown 1.16 times); elements 0.449 mm there, evenness 0.2
[Fission 180] shape check: Twist: safety factor 4.461, 204 MPa at 32.41, 89.31, 0, at the edge of what Fixed 1 holds (there 331.1 MPa, grown 1.25 times); elements 0.412 mm there, evenness 0.35
[Fission 180] shape check done: Done
[Fission 180] simulation Study 1 - Static Stress solved: 126067 nodes, max von Mises 2074 MPa, max displacement 0.3361 mm
[Fission 180] simulation Study 1 - Static Stress solved: 126067 nodes, max von Mises 1180 MPa, max displacement 0.2034 mm
[Fission 180] simulation Study 1 - Static Stress solved: 126067 nodes, max von Mises 1189 MPa, max displacement 0.2074 mm
[Fission 180] simulation Study 1 - Static Stress solved: 126067 nodes, max von Mises 449.8 MPa, max displacement 0.05918 mm
[Fission 180] shape check: Up: safety factor 1.287, 707.2 MPa at 21.1, 15.22, 0, at the edge of what Fixed 1 holds (there 2074 MPa, grown 1.2 times); elements 0.189 mm there, evenness 0.25
[Fission 180] shape check: Out: safety factor 2.266, 401.6 MPa at 21.1, 15.22, 0, at the edge of what Fixed 1 holds (there 1180 MPa, grown 1.21 times); elements 0.189 mm there, evenness 0.25
[Fission 180] shape check: Slanted: safety factor 2.134, 426.5 MPa at 21.1, 15.22, 0, at the edge of what Fixed 1 holds (there 953 MPa, grown 1.16 times); elements 0.189 mm there, evenness 0.25
[Fission 180] shape check: Twist: safety factor 4.634, 196.4 MPa at 21.1, 15.22, 0, at the edge of what Fixed 1 holds (there 271.6 MPa, grown 1.2 times); elements 0.189 mm there, evenness 0.25
[Fission 180] shape check: elements at 22.12, 15.77, 0.8764: 0.582 mm, before 0.958: finer
[Fission 180] shape check: elements at 21.1, 15.23, 0: 0.189 mm, before 0.458: finer
[Fission 180] shape check: elements at 156.2, 14.31, 0.9883: 0.769 mm, before 1.03: finer
[Fission 180] shape check: elements at 21.1, 15.23, 0: 0.189 mm, before 0.458: finer
[Fission 180] shape check: elements at 92.9, 5.797, 16.75: 4.74 mm, before 10.1: finer
[Fission 180] shape check: elements at 21.16, 16.26, 0: 0.182 mm, before 0.449: finer
[Fission 180] shape check: elements at 84.22, 18.21, 12.74: 0.818 mm, before 3.06: finer
[Fission 180] shape check: elements at 32.41, 89.31, 0: 0.2 mm, before 0.412: finer
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 2, it checked with finer meshes: safety factors 1.29, 1.29
[Fission 180] Generative Study 1: outcome 2, body 1 of shape 1: safety factor 1.29 (estimate 1.48), movement 0.3361 mm (estimate 0.2732), 844.4 g
[Fission 180] Generative Study 1: outcome 2, its search: efficiency 1.71, too thin 0.0506, met True: 5 % of the shape is thinner than the 8.17 mm its ribs should have: let more material stay, or use cubes smaller than 2.72 mm.: The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times as much in the parts compared), so check it before you rely on it.
[Fission 180] Generative Study 1: outcome 2, its highest stress, 707.2 MPa, is at 21.1, 15.2, 0 (0.000011 mm from the surface of Bolt 1)
[Fission 180] Generative Study 1: outcome 2, next: 717.7 g, another shape
[Fission 180] Generative Study 1: outcome 2, a search for 717.7 g
KEPT inputs of make-5
[Fission 180] simulation Study 1 - Static Stress solved: 51095 nodes, max von Mises 1564 MPa, max displacement 0.4124 mm
[Fission 180] simulation Study 1 - Static Stress solved: 51095 nodes, max von Mises 951.4 MPa, max displacement 0.2651 mm
[Fission 180] simulation Study 1 - Static Stress solved: 51095 nodes, max von Mises 803.4 MPa, max displacement 0.2458 mm
[Fission 180] simulation Study 1 - Static Stress solved: 51095 nodes, max von Mises 308.5 MPa, max displacement 0.08413 mm
[Fission 180] simulation Study 1 - Static Stress solved: 101442 nodes, max von Mises 1734 MPa, max displacement 0.4078 mm
[Fission 180] simulation Study 1 - Static Stress solved: 101442 nodes, max von Mises 1065 MPa, max displacement 0.2641 mm
[Fission 180] simulation Study 1 - Static Stress solved: 101442 nodes, max von Mises 956.3 MPa, max displacement 0.2429 mm
[Fission 180] simulation Study 1 - Static Stress solved: 101442 nodes, max von Mises 374.8 MPa, max displacement 0.08368 mm
[Fission 180] shape check: Up: safety factor 0.9065, 1004 MPa at 21.16, 16.25, 0, at the edge of what Fixed 1 holds (there 1720 MPa, grown 1.2 times); elements 0.471 mm there, evenness 0.25
[Fission 180] shape check: Out: safety factor 1.644, 553.6 MPa at 20.94, 14.52, 0, at the edge of what Fixed 1 holds (there 1022 MPa, grown 1.19 times); elements 0.48 mm there, evenness 0.28
[Fission 180] shape check: Slanted: safety factor 1.291, 704.8 MPa at 21.16, 16.25, 0, at the edge of what Fixed 1 holds (there 769.8 MPa, grown 1.19 times); elements 0.471 mm there, evenness 0.25
[Fission 180] shape check: Twist: safety factor 3.162, 287.8 MPa at 157.3, 13.82, 0, at the edge of what Fixed 1 holds (there 296.3 MPa, grown 1.1 times); elements 0.483 mm there, evenness 0.31
[Fission 180] shape check done: Done
[Fission 180] Generative Study 1: outcome 2, body 2 of shape 2: safety factor 0.906 (estimate 1.23), movement 0.4078 mm (estimate 0.3589), 718.7 g
[Fission 180] Generative Study 1: outcome 2, its search: efficiency 1.56, too thin 0.0597, met True: 6 % of the shape is thinner than the 8.17 mm its ribs should have: let more material stay, or use cubes smaller than 2.72 mm.
[Fission 180] Generative Study 1: outcome 2, its highest stress, 1004 MPa, is at 21.2, 16.3, 0 (0.000033 mm from the surface of Bolt 1)
[Fission 180] Generative Study 1: outcome 2, next: 791.3 g, the same shape
KEPT inputs of make-6
[Fission 180] simulation Study 1 - Static Stress solved: 49370 nodes, max von Mises 1489 MPa, max displacement 0.3834 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49370 nodes, max von Mises 895.1 MPa, max displacement 0.2467 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49370 nodes, max von Mises 733.1 MPa, max displacement 0.2247 mm
[Fission 180] simulation Study 1 - Static Stress solved: 49370 nodes, max von Mises 281.9 MPa, max displacement 0.07349 mm
[Fission 180] simulation Study 1 - Static Stress solved: 98525 nodes, max von Mises 1796 MPa, max displacement 0.3848 mm
[Fission 180] simulation Study 1 - Static Stress solved: 98525 nodes, max von Mises 1049 MPa, max displacement 0.2474 mm
[Fission 180] simulation Study 1 - Static Stress solved: 98525 nodes, max von Mises 917.9 MPa, max displacement 0.2253 mm
[Fission 180] simulation Study 1 - Static Stress solved: 98525 nodes, max von Mises 335.5 MPa, max displacement 0.07332 mm
[Fission 180] shape check: Up: safety factor 1.111, 819.3 MPa at 21.16, 15.74, 0, at the edge of what Fixed 1 holds (there 1697 MPa, grown 1.19 times); elements 0.476 mm there, evenness 0.24
[Fission 180] shape check: Out: safety factor 1.733, 525 MPa at 21, 14.73, 0, at the edge of what Fixed 1 holds (there 1039 MPa, grown 1.19 times); elements 0.419 mm there, evenness 0.37
[Fission 180] shape check: Slanted: safety factor 2.123, 428.6 MPa at 21, 17.27, 0, at the edge of what Fixed 1 holds (there 773.5 MPa, grown 1.18 times); elements 0.405 mm there, evenness 0.28
[Fission 180] shape check: Twist: safety factor 3.576, 254.4 MPa at 156.8, 15.93, 0, at the edge of what Fixed 1 holds (there 263.1 MPa, grown 1.18 times); elements 0.416 mm there, evenness 0.33
[Fission 180] shape check done: Done
[Fission 180] simulation cancelled: Cancelled.
[Fission 180] shape check cancelled: Cancelled.
[Fission 180] Generative Study 1: done, cancelled in 7204 s
bracket task Unrestricted done Meets the limits
bracket task 3D print, up +Z cancelled Cancelled
bracket outcome {'title': 'Outcome 1', 'mass': 0.4696419842013983, 'safety': 1.1023975676247528, 'movement': 0.35764703469901715, 'stress': 825.4735194678484, 'state': 'meets', 'why': '', 'cases': [{'at': [21.1563, 16.2531, 0.0], 'edge': 0.42940604016180317, 'even': 0.258788, 'id': '1', 'label': 'Up', 'movement': 0.35649611388344754, 'places': [[[155.831, 15.234, 0.8404], 0.9158739143217891], [[21.1563, 16.2531, 0.0], 0.42940604016180317]], 'safety': 1.1023975676247528, 'stress': 825.4735194678484, 'where': 'at the edge of what Fixed 1 holds (there 1690 MPa, grown 1.21 times)'}, {'at': [20.878, 14.3098, 0.0], 'edge': 0.4791245872193637, 'even': 0.320591, 'id': '2', 'label': 'Out', 'movement': 0.3058959301117947, 'places': [[[36.8109, 76.6778, 10.0024], 1.4763085248714036], [[20.878, 14.3098, 0.0], 0.4791245872193637]], 'safety': 1.4167581988051907, 'stress': 642.3114408425091, 'where': '
bracket ok Outcome 1: 470 g, 77 % less than the original, safety factor 1.10 against yield
bracket done 7206 s
wrapper done 7209 s
```

## Kept files of runs with a BAD line

- free6, the mesher's inputs of every body made (`make-N`: in.npz, in.json, shape.brep, keep*.brep, rule.pkl, and make.log, out.json or failed.txt where there was one): `generative-4-free6-inputs.tar.xz` (0.02 MB)
- print3, the mesher's inputs of every body made (`make-N`: in.npz, in.json, shape.brep, keep*.brep, rule.pkl, and make.log, out.json or failed.txt where there was one): `generative-4-print3-inputs.tar.xz` (0.02 MB)
