# Shape optimization engine: benchmark record

**OUT OF DATE: see shape-3.md.** This run was paused before any optimizer case started, so it holds no results.

Commit benchmarked: `2bb2d45d04b2ed5e4b5453595bfba884c4b25134` (tip of `next/gen-a`; `shape_opt_benchmarks.py --fine`, one job per `--only` case).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most. Load averages are in the job table.

Numbers are as the script prints them. The script prints seconds per case, not per row, and has no word for "settled": the number of rounds is in the row's name where it gives one.

Jobs:

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| shape-beams | not started (paused at the coordinator's request) |  |  |  |  |  |
| shape-cantilever | not started (paused at the coordinator's request) |  |  |  |  |  |
| shape-mbb | not started (paused at the coordinator's request) |  |  |  |  |  |
| shape-michell | not started (paused at the coordinator's request) |  |  |  |  |  |

| | Case | What | Ours | Published | Difference | Tolerance | Source | Note | Settled | Seconds (whole case) |
|---|---|---|---|---|---|---|---|---|---|---|
