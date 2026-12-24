# Shape optimization engine: benchmark record, third run (final engine)

Commit benchmarked: `a31117f5117057f72f63aa214b781f277c39124c` (`next/gen-a`; `shape_opt_benchmarks.py`, quick and `--fine`, the fine set as one job per `--only` case).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most.

The script's own `main()` was started through a small wrapper outside the repository that also writes down each row's tolerance. Cases, tolerances and engine are untouched; numbers are as the script prints them. Without `--write` (jobs at once would overwrite each other's page). "Seconds" is the time since the row before it. The script has no word for "settled"; the number of rounds is in the row's name where it gives one.

## Misses

None so far.

## Fine rows that moved by more than 2 % against shape-2.md (commit 437216f1248)

Measured on our own number (new / old). 0 rows moved by 2 % or less. shape-2.md has no quick set to compare with.

- Usual settings: a pull along 80 x 40 x 40 cubes, 12 %: compliance: new row, not in shape-2.md, 0.86857 (published 0.83334)

## Jobs

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| quick | running | 2026-12-24T02:29:45Z |  |  | 0.07 0.86 1.39 |  |
| fine-mbb | running | 2026-12-24T02:29:45Z |  |  | 0.07 0.86 1.39 |  |
| fine-everyday | running | 2026-12-24T02:29:45Z |  |  | 0.07 0.86 1.39 |  |
| fine-cantilever | running | 2026-12-24T02:29:45Z |  |  | 0.07 0.86 1.39 |  |
| fine-michell | waiting |  |  |  |  |  |
| fine-steps | waiting |  |  |  |  |  |
| fine-beams | waiting |  |  |  |  |  |

## Quick set

11 rows so far, 0 marked MISS.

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

## Fine set

1 rows so far, 0 marked MISS.

| | Case | What | Ours | Published | Difference | Tolerance | Source | Note | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|
| ok | everyday | Usual settings: a pull along 80 x 40 x 40 cubes, 12 %: compliance | 0.86857  | 0.83334  | +4.23 % | +0 % to +12 % | a straight tie, formula |  | not reported | 23.1 |
