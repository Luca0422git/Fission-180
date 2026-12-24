# Shape optimization engine: benchmark record, third run (final engine)

Commit benchmarked: `a31117f5117057f72f63aa214b781f277c39124c` (`next/gen-a`; `shape_opt_benchmarks.py`, quick and `--fine`, the fine set as one job per `--only` case).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most.

The script's own `main()` was started through a small wrapper outside the repository that also writes down each row's tolerance. Cases, tolerances and engine are untouched; numbers are as the script prints them. Without `--write` (jobs at once would overwrite each other's page). "Seconds" is the time since the row before it. The script has no word for "settled"; the number of rounds is in the row's name where it gives one.

## Misses

- fine, MBB beam 300 x 100, half full, filter 8.75: compliance after 600 rounds: ours 224.84, published 252.7 (-11.02 %, tolerance +-2 %)

## Fine rows that moved by more than 2 % against shape-2.md (commit 437216f1248)

Measured on our own number (new / old). 12 rows moved by 2 % or less. shape-2.md has no quick set to compare with.

- Usual settings: a pull along 80 x 40 x 40 cubes, 12 %: compliance: new row, not in shape-2.md, 0.86857 (published 0.83334)
- Usual settings: load between two fixed points, 160 x 140 x 12 cubes, 25 %: compliance: new row, not in shape-2.md, 2.669 (published 2.5177)
- Slope of the goal along the steepest way, 3 load cases, no way of making: new row, not in shape-2.md, -2.742e+05 (published -2.742e+05)
- Slope of the goal along the steepest way, 3 load cases, 3D print: new row, not in shape-2.md, -2.1403e+05 (published -2.1403e+05)
- Slope of the goal along the steepest way, 3 load cases, milling two ways: new row, not in shape-2.md, -5.6477e+05 (published -5.6477e+05)
- Blur of radius 2.2: what a full cell gives to the one 2 further on: new row, not in shape-2.md, 0.0084129 (published 0.0084129)
- Blur of radius 3.4: what a full cell gives to the one 2 further on: new row, not in shape-2.md, 0.0099513 (published 0.0099513)

## Jobs

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| quick | finished | 2026-12-24T02:29:45Z | 2026-12-24T02:31:17Z | 91.2 | 0.07 0.86 1.39 | 7.24 3.21 2.18 |
| fine-mbb | finished | 2026-12-24T02:29:45Z | 2026-12-24T02:37:40Z | 474.6 | 0.07 0.86 1.39 | 2.94 3.61 2.82 |
| fine-everyday | finished | 2026-12-24T02:29:45Z | 2026-12-24T02:31:06Z | 80.2 | 0.07 0.86 1.39 | 7.46 3.04 2.12 |
| fine-cantilever | finished | 2026-12-24T02:29:45Z | 2026-12-24T02:31:48Z | 122.9 | 0.07 0.86 1.39 | 7.44 3.64 2.36 |
| fine-michell | finished | 2026-12-24T02:31:06Z | 2026-12-24T02:33:20Z | 134.0 | 7.46 3.04 2.12 | 6.35 4.25 2.70 |
| fine-steps | finished | 2026-12-24T02:31:17Z | 2026-12-24T02:31:18Z | 1.6 | 7.24 3.21 2.18 | 7.24 3.21 2.18 |
| fine-beams | finished | 2026-12-24T02:31:18Z | 2026-12-24T02:31:19Z | 0.7 | 7.24 3.21 2.18 | 7.24 3.21 2.18 |

## Quick set

15 rows so far, 0 marked MISS.

| | Case | What | Ours | Published | Difference | Tolerance | Source | Note | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|
| ok | steps | Slope of the goal along the steepest way, 3 load cases, no way of making | -2.742e+05  | -2.742e+05  | -0.00 % | +-0.1 % | differences of the goal |  | not reported | 0.7 |
| ok | steps | Slope of the goal along the steepest way, 3 load cases, 3D print | -2.1403e+05  | -2.1403e+05  | +0.00 % | +-0.1 % | differences of the goal |  | not reported | 0.4 |
| ok | steps | Slope of the goal along the steepest way, 3 load cases, milling two ways | -5.6477e+05  | -5.6477e+05  | -0.00 % | +-0.1 % | differences of the goal |  | not reported | 0.5 |
| ok | steps | Blur of radius 2.2: what a full cell gives to the one 2 further on | 0.0084129  | 0.0084129  | +0.00 % | +-0.0001 % | its definition (a cone; Bruns and Tortorelli 2001) |  | not reported | 0.0 |
| ok | steps | Blur of radius 3.4: what a full cell gives to the one 2 further on | 0.0099513  | 0.0099513  | -0.00 % | +-0.0001 % | its definition (a cone; Bruns and Tortorelli 2001) |  | not reported | 0.0 |
| ok | everyday | Usual settings: a pull along 40 x 20 x 20 cubes, 12 %: compliance | 0.90226  | 0.83338  | +8.27 % | +0 % to +12 % | a straight tie, formula |  | not reported | 4.6 |
| ok | everyday | Usual settings: load between two fixed points, 80 x 70 x 6 cubes, 25 %: compliance | 2.9441  | 2.5177  | +16.94 % | +0 % to +22 % | Michell 1904, formula | his frame is the limit for ever thinner bars | not reported | 17.6 |
| ok | beams | Beam, 2 cubes high, bending brick: movement of the end | 4.025 mm | 4.0312 mm | -0.15 % | +-0.2 % | beam formula with shear |  | not reported | 0.1 |
| ok | beams | Beam, 2 cubes high, plain brick: movement of the end | 3.5492 mm | 4.0312 mm | -11.96 % | -13 % to -11 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 0.0 |
| ok | beams | Beam, 4 cubes high, bending brick: movement of the end | 4.0301 mm | 4.0312 mm | -0.03 % | +-0.2 % | beam formula with shear |  | not reported | 0.1 |
| ok | beams | Beam, 4 cubes high, plain brick: movement of the end | 3.899 mm | 4.0312 mm | -3.28 % | -4 % to -2.5 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 0.0 |
| ok | cantilever | 3D cantilever 48 x 24 x 24, 12 %, filter zero beyond the edge: compliance after 40 rounds | 4137.9  | 4074.3  | +1.56 % | +-3 % | Ferrari and Sigmund 2020, Fig. 8, read | the steepness of the step, 2, is our assumption: the paper does not give it for this part; a separate check with it, updating as the paper does, gave 4075.8 | not reported | 26.1 |
| ok | mbb | MBB beam 150 x 50, half full, filter 6: compliance after 60 rounds | 237.28  | 235.73  | +0.66 % | +-1.5 % | He, Wei and Tian 2025 (SOPTX), Fig. 10, read | with their flat squares; 237.1 with our own cubes | not reported | 11.1 |
| ok | mbb | The same, filter 4.5, black and white by a step: compliance after 48 rounds | 194.12  | 191.49  | +1.37 % | +-2.5 % | He, Wei and Tian 2025 (SOPTX), Fig. 10, read | with their flat squares; 193.9 with our own cubes | not reported | 16.4 |
| ok | michell | Load between two fixed points, 20 % of 80 x 70 cells: compliance | 21.808  | 18.883  | +15.49 % | +0 % to +22 % | Michell 1904, formula | his frame is the limit for ever thinner bars | not reported | 13.1 |

## Fine set

19 rows so far, 1 marked MISS.

| | Case | What | Ours | Published | Difference | Tolerance | Source | Note | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|
| ok | mbb | MBB beam 150 x 50, half full, filter 6: compliance after 300 rounds | 235.82  | 235.73  | +0.04 % | +-0.5 % | He, Wei and Tian 2025 (SOPTX), Fig. 10, read | with their flat squares; 235.7 with our own cubes | not reported | 47.9 |
| ok | mbb | The same, filter 4.5, black and white by a step: compliance after 280 rounds | 195.24  | 191.49  | +1.96 % | +-2.5 % | He, Wei and Tian 2025 (SOPTX), Fig. 10, read | with their flat squares; 195.0 with our own cubes | not reported | 87.0 |
| **MISS** | mbb | MBB beam 300 x 100, half full, filter 8.75: compliance after 600 rounds | 224.84  | 252.7  | -11.02 % | +-2 % | Ferrari and Sigmund 2020, Table 2 (T1, 2500 rounds), read | with their flat squares; 224.7 with our own cubes. Not explained: a separate check by another way gave 225.05 with the size, share and filter the paper names | not reported | 339.2 |
| ok | everyday | Usual settings: a pull along 80 x 40 x 40 cubes, 12 %: compliance | 0.86857  | 0.83334  | +4.23 % | +0 % to +12 % | a straight tie, formula |  | not reported | 23.1 |
| ok | everyday | Usual settings: load between two fixed points, 160 x 140 x 12 cubes, 25 %: compliance | 2.669  | 2.5177  | +6.01 % | +0 % to +22 % | Michell 1904, formula | his frame is the limit for ever thinner bars | not reported | 56.6 |
| ok | cantilever | 3D cantilever 48 x 24 x 24, 12 %, filter zero beyond the edge: compliance after 100 rounds | 4055.5  | 4074.3  | -0.46 % | +-2 % | Ferrari and Sigmund 2020, Fig. 8, read | the steepness of the step, 2, is our assumption: the paper does not give it for this part; a separate check with it, updating as the paper does, gave 4075.8 | not reported | 62.4 |
| ok | cantilever | 3D cantilever 48 x 24 x 24, 12 %, filter mirrored beyond the edge: compliance after 100 rounds | 4068.1  | 3993.7  | +1.86 % | +-2 % | Ferrari and Sigmund 2020, Fig. 8, read | the steepness of the step, 2, is our assumption: the paper does not give it for this part; a separate check with it, updating as the paper does, gave 4066.7: why the paper's two filters differ by 2 % and ours do not is not known | not reported | 60.1 |
| ok | michell | Load between two fixed points, 12 % of 160 x 140 cells: compliance | 36.375  | 31.471  | +15.58 % | +0 % to +18 % | Michell 1904, formula | his frame is the limit for ever thinner bars | not reported | 133.7 |
| ok | steps | Slope of the goal along the steepest way, 3 load cases, no way of making | -2.742e+05  | -2.742e+05  | -0.00 % | +-0.1 % | differences of the goal |  | not reported | 0.5 |
| ok | steps | Slope of the goal along the steepest way, 3 load cases, 3D print | -2.1403e+05  | -2.1403e+05  | +0.00 % | +-0.1 % | differences of the goal |  | not reported | 0.5 |
| ok | steps | Slope of the goal along the steepest way, 3 load cases, milling two ways | -5.6477e+05  | -5.6477e+05  | -0.00 % | +-0.1 % | differences of the goal |  | not reported | 0.4 |
| ok | steps | Blur of radius 2.2: what a full cell gives to the one 2 further on | 0.0084129  | 0.0084129  | +0.00 % | +-0.0001 % | its definition (a cone; Bruns and Tortorelli 2001) |  | not reported | 0.0 |
| ok | steps | Blur of radius 3.4: what a full cell gives to the one 2 further on | 0.0099513  | 0.0099513  | -0.00 % | +-0.0001 % | its definition (a cone; Bruns and Tortorelli 2001) |  | not reported | 0.0 |
| ok | beams | Beam, 2 cubes high, bending brick: movement of the end | 4.025 mm | 4.0312 mm | -0.15 % | +-0.2 % | beam formula with shear |  | not reported | 0.0 |
| ok | beams | Beam, 2 cubes high, plain brick: movement of the end | 3.5492 mm | 4.0312 mm | -11.96 % | -13 % to -11 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 0.1 |
| ok | beams | Beam, 4 cubes high, bending brick: movement of the end | 4.0301 mm | 4.0312 mm | -0.03 % | +-0.2 % | beam formula with shear |  | not reported | 0.0 |
| ok | beams | Beam, 4 cubes high, plain brick: movement of the end | 3.899 mm | 4.0312 mm | -3.28 % | -4 % to -2.5 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 0.1 |
| ok | beams | Beam, 8 cubes high, bending brick: movement of the end | 4.0322 mm | 4.0312 mm | +0.03 % | +-0.2 % | beam formula with shear |  | not reported | 0.1 |
| ok | beams | Beam, 8 cubes high, plain brick: movement of the end | 3.9984 mm | 4.0312 mm | -0.81 % | -1.5 % to +0 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 0.2 |

## Unit tests on the same commit, inside FreeCAD's Python

| File | Run | Passed | Failed | Skipped | Seconds |
|---|---|---|---|---|---|
| unit/test_shape_opt_core.py | 37 | 37 | 0 | 0 | 348.679 |
| unit/test_shape_opt_freecad.py | 2 | 2 | 0 | 0 | 449.453 |

The second file starts FreeCAD (`freecadcmd`) itself and runs the same 37 tests and the quick benchmarks in it once more. There is no file `unit/test_voxel_fem*` on this commit, so nothing was run for it.
