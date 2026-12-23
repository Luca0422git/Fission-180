# Shape optimization engine: benchmark record, second run

Commit benchmarked: `437216f1248ea82eb70a9df2c191a38a3baef757` (tip of `next/gen-a`; `shape_opt_benchmarks.py --fine`, one job per `--only` case).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most. Load averages are in the job table.

Numbers are as the script prints them. The script prints seconds per case, not per row, and has no word for "settled": the number of rounds is in the row's name where it gives one. Run without `--write`: that option only puts the same table into the parity page, and four jobs at once would overwrite each other's; the numbers do not depend on it.

Jobs:

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| shape-mbb | running | 2026-12-23T23:18:51Z |  |  | 0.17 0.05 0.01 |  |
| shape-cantilever | running | 2026-12-23T23:18:51Z |  |  | 0.17 0.05 0.01 |  |
| shape-michell | running | 2026-12-23T23:18:51Z |  |  | 0.17 0.05 0.01 |  |
| shape-beams | finished | 2026-12-23T23:18:51Z | 2026-12-23T23:18:58Z | 6.8 | 0.17 0.05 0.01 | 0.47 0.11 0.04 |

| | Case | What | Ours | Published | Difference | Tolerance | Source | Note | Settled | Seconds (whole case) |
|---|---|---|---|---|---|---|---|---|---|---|
| ok | beams | Beam, 2 cubes high, bending brick: movement of the end | 4.025 mm | 4.0312 mm | -0.15 % | +-2 % | beam formula with shear |  | not reported | 1 |
| ok | beams | Beam, 2 cubes high, plain brick: movement of the end | 3.5492 mm | 4.0312 mm | -11.96 % | -40 % to 0 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 1 |
| ok | beams | Beam, 4 cubes high, bending brick: movement of the end | 4.0301 mm | 4.0312 mm | -0.03 % | +-2 % | beam formula with shear |  | not reported | 1 |
| ok | beams | Beam, 4 cubes high, plain brick: movement of the end | 3.899 mm | 4.0312 mm | -3.28 % | -40 % to 0 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 1 |
| ok | beams | Beam, 8 cubes high, bending brick: movement of the end | 4.0322 mm | 4.0312 mm | +0.03 % | +-2 % | beam formula with shear |  | not reported | 1 |
| ok | beams | Beam, 8 cubes high, plain brick: movement of the end | 3.9984 mm | 4.0312 mm | -0.81 % | -40 % to 0 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 1 |
