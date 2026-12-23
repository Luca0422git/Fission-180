# Air solver: benchmark record, fourth run

Commit benchmarked: `7f77190b36753803dfbadb61fe6742fbe7d4cc6a` (`air_benchmarks.py`).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most. Load averages are in the job table.

The script's own `main()` was started through a small wrapper outside the repository, which only writes down each row and the solver's progress as they come, so that a job that is stopped keeps its finished rows. Solver, cases and tolerances are untouched. Numbers are as the script prints them. "Seconds" is the time since the row before it: rows read from the same calculation show about 0. "Absolute": the published value is 0, so the difference is not a percentage. "Settled" is the flag the script judges by (`Result.steady`); where the solver's closing sentence (`Result.words`, which the script does not print) says something else than plainly settled, it is quoted behind it. The two can contradict each other.

A row is also marked MISS, beyond what the script itself prints, when the solver's words and its state contradict each other or say "Not settled", and when our number is 0 or nan where the published one is not; the reason stands behind MISS.

Compared with air-2.md, the last complete run: the step (step_back) is now worked out until it stands stiller (tolerance 1e-6 instead of 1e-4), and thin sheet walls are kept in the grid (closed_cabinet).

## Rows that moved by more than 2 % against air-2.md (commit ecf9da2942c)

Measured on our own number (new / old), not on the difference from the published one. 2 rows so far; 2 moved by 2 % or less.


In air-2.md but not (yet) here: 119 rows.

Jobs:

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| quick | running | 2026-12-23T23:36:53Z |  |  | 0.08 0.02 0.01 |  |
| fine-closed_cabinet | running | 2026-12-23T23:36:53Z |  |  | 0.08 0.02 0.01 |  |
| fine-cavity_warm | running | 2026-12-23T23:36:53Z |  |  | 0.08 0.02 0.01 |  |
| fine-cube_warm | running | 2026-12-23T23:36:53Z |  |  | 0.08 0.02 0.01 |  |
| fine-gaps | waiting |  |  |  |  |  |
| fine-heat_sink_upright | waiting |  |  |  |  |  |
| fine-heat_sink_blown | waiting |  |  |  |  |  |
| fine-step_back | waiting |  |  |  |  |  |
| fine-cavity_lid | waiting |  |  |  |  |  |
| fine-channels | waiting |  |  |  |  |  |
| fine-block_in_channel | waiting |  |  |  |  |  |
| fine-plates | waiting |  |  |  |  |  |
| fine-small | waiting |  |  |  |  |  |

## Quick set

2 rows, 0 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | cavity_lid | Sliding lid, Re 100: largest speed difference on the middle line (part of the lid's speed) | 0.003445 | 0 | 0.0034 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 3.9 |
| ok | cavity_lid | Sliding lid, Re 400: largest speed difference on the middle line (part of the lid's speed) | 0.008173 | 0 | 0.0082 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 4.3 |

## Fine

0 rows, 0 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
