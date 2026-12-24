# Shape optimization engine: benchmark record, second run

**OUT OF DATE: see shape-3.md.**

**Engine before its last fix:** the engine changes once more after this commit (it made one real part 25 to 30 % softer, says the coordinator); kept for comparison with shape-3.md.

Commit benchmarked: `437216f1248ea82eb70a9df2c191a38a3baef757` (tip of `next/gen-a`; `shape_opt_benchmarks.py --fine`, one job per `--only` case).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most. Load averages are in the job table.

Numbers are as the script prints them. The script prints seconds per case, not per row, and has no word for "settled": the number of rounds is in the row's name where it gives one. Run without `--write`: that option only puts the same table into the parity page, and four jobs at once would overwrite each other's; the numbers do not depend on it.

To look at (both rows are within their tolerance): the two filters of the 3D cantilever come out in the opposite order to the paper. Published: mirrored 3993.7 is 2.0 % lower than zero beyond the edge, 4074.3. Ours: mirrored 4068.1 is 0.3 % higher than 4055.5. The filter does have an effect (the results differ), but not the published one. The cause was not looked for; the script says that the steepness of the step, 2, is an assumption.

Jobs:

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| shape-mbb | finished | 2026-12-23T23:18:51Z | 2026-12-23T23:27:31Z | 519.2 | 0.17 0.05 0.01 | 1.81 1.98 1.21 |
| shape-cantilever | finished | 2026-12-23T23:18:51Z | 2026-12-23T23:21:12Z | 140.6 | 0.17 0.05 0.01 | 5.59 2.35 0.88 |
| shape-michell | finished | 2026-12-23T23:18:51Z | 2026-12-23T23:21:06Z | 134.6 | 0.17 0.05 0.01 | 5.90 2.36 0.88 |
| shape-beams | finished | 2026-12-23T23:18:51Z | 2026-12-23T23:18:58Z | 6.8 | 0.17 0.05 0.01 | 0.47 0.11 0.04 |

| | Case | What | Ours | Published | Difference | Tolerance | Source | Note | Settled | Seconds (whole case) |
|---|---|---|---|---|---|---|---|---|---|---|
| ok | mbb | MBB beam 150 x 50, half full, filter 6: compliance after 300 rounds | 235.82  | 235.73  | +0.04 % | +-2 % | He, Wei and Tian 2025 (SOPTX), Fig. 10, read | with their flat squares; 235.7 with our own cubes | not reported | 513 |
| ok | mbb | The same, filter 4.5, black and white by a step: compliance after 280 rounds | 195.24  | 191.49  | +1.96 % | -10 % to +2 % | He, Wei and Tian 2025 (SOPTX), Fig. 10, read | with their flat squares; 195.0 with our own cubes | not reported | 513 |
| **MISS** | mbb | MBB beam 300 x 100, half full, filter 8.75: compliance after 600 rounds | 224.84  | 252.7  | -11.02 % | +-2 % | Ferrari and Sigmund 2020, Table 2 (T1, 2500 rounds), read | with their flat squares; 224.7 with our own cubes | not reported | 513 |
| ok | cantilever | 3D cantilever 48 x 24 x 24, 12 %, filter zero beyond the edge: compliance after 100 rounds | 4055.5  | 4074.3  | -0.46 % | +-2 % | Ferrari and Sigmund 2020, Fig. 8, read | the steepness of the step, 2, is our assumption: the paper does not give it for this part | not reported | 134 |
| ok | cantilever | 3D cantilever 48 x 24 x 24, 12 %, filter mirrored beyond the edge: compliance after 100 rounds | 4068.1  | 3993.7  | +1.86 % | +-2 % | Ferrari and Sigmund 2020, Fig. 8, read | the steepness of the step, 2, is our assumption: the paper does not give it for this part | not reported | 134 |
| ok | michell | Load between two fixed points, 12 % of 160 x 140 cells: compliance | 36.097  | 31.471  | +14.70 % | -3 % to +25 % | Michell 1904, formula | his frame is the limit for ever thinner bars | not reported | 128 |
| ok | beams | Beam, 2 cubes high, bending brick: movement of the end | 4.025 mm | 4.0312 mm | -0.15 % | +-2 % | beam formula with shear |  | not reported | 1 |
| ok | beams | Beam, 2 cubes high, plain brick: movement of the end | 3.5492 mm | 4.0312 mm | -11.96 % | -40 % to 0 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 1 |
| ok | beams | Beam, 4 cubes high, bending brick: movement of the end | 4.0301 mm | 4.0312 mm | -0.03 % | +-2 % | beam formula with shear |  | not reported | 1 |
| ok | beams | Beam, 4 cubes high, plain brick: movement of the end | 3.899 mm | 4.0312 mm | -3.28 % | -40 % to 0 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 1 |
| ok | beams | Beam, 8 cubes high, bending brick: movement of the end | 4.0322 mm | 4.0312 mm | +0.03 % | +-2 % | beam formula with shear |  | not reported | 1 |
| ok | beams | Beam, 8 cubes high, plain brick: movement of the end | 3.9984 mm | 4.0312 mm | -0.81 % | -40 % to 0 % | beam formula with shear | the ordinary brick is too stiff; not used for parts | not reported | 1 |
