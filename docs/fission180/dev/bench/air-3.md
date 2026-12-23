# Air solver: benchmark record, third run

Commit benchmarked: `f2ecb78ca7939873304baf96788b0a2e607492fc` (`air_benchmarks.py`).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most. Load averages are in the job table.

The script's own `main()` was started through a small wrapper outside the repository, which only writes down each row and the solver's progress as they come, so that a job that is stopped keeps its finished rows. Solver, cases and tolerances are untouched. Numbers are as the script prints them. "Seconds" is the time since the row before it: rows read from the same calculation show about 0. "Absolute": the published value is 0, so the difference is not a percentage. "Settled" is the flag the script judges by (`Result.steady`); where the solver's closing sentence (`Result.words`, which the script does not print) says something else than plainly settled, it is quoted behind it. The two can contradict each other.

A row is also marked MISS, beyond what the script itself prints, when the solver's words and its state contradict each other or say "Not settled", and when our number is 0 or nan where the published one is not; the reason stands behind MISS.

The step (step_back) is now worked out until it stands stiller (tolerance 1e-6 instead of 1e-4, at most 4000 rounds instead of 1500), so a change in its rows can come from that as well as from the solver.

## Rows that moved by more than 2 % against air-2.md (commit ecf9da2942c)

Measured on our own number (new / old), not on the difference from the published one. 34 rows so far; 34 moved by 2 % or less.


In air-2.md but not (yet) here: 87 rows.

Jobs:

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| quick | running | 2026-12-23T23:06:19Z |  |  | 1.00 1.13 1.59 |  |
| fine-cavity_warm | running | 2026-12-23T23:06:19Z |  |  | 1.00 1.13 1.59 |  |
| fine-cube_warm | running | 2026-12-23T23:06:19Z |  |  | 1.00 1.13 1.59 |  |
| fine-gaps | running | 2026-12-23T23:07:01Z |  |  | 2.62 1.53 1.71 |  |
| fine-heat_sink_upright | waiting |  |  |  |  |  |
| fine-heat_sink_blown | waiting |  |  |  |  |  |
| fine-step_back | waiting |  |  |  |  |  |
| fine-cavity_lid | waiting |  |  |  |  |  |
| fine-channels | waiting |  |  |  |  |  |
| fine-block_in_channel | waiting |  |  |  |  |  |
| fine-plates | waiting |  |  |  |  |  |
| fine-small | waiting |  |  |  |  |  |
| fine-closed_cabinet | waiting |  |  |  |  |  |

## Quick set

30 rows so far, 0 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | cavity_lid | Sliding lid, Re 100: largest speed difference on the middle line (part of the lid's speed) | 0.003445 | 0 | 0.0034 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 3.2 |
| ok | cavity_lid | Sliding lid, Re 400: largest speed difference on the middle line (part of the lid's speed) | 0.008173 | 0 | 0.0082 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 3.1 |
| ok | cavity_lid | Sliding lid, Re 1000: largest speed difference on the middle line (part of the lid's speed) | 0.01466 | 0 | 0.0147 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 4.8 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+03: Nusselt number | 1.118 | 1.118 | -0.0 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 5.0 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+04: Nusselt number | 2.244 | 2.243 | +0.1 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 3.7 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+05: Nusselt number | 4.53 | 4.519 | +0.2 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 1.4 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+06: Nusselt number | 8.889 | 8.8 | +1.0 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 1.7 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+05: Nusselt number | 4.358 | 4.337 | +0.5 % | 3.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 3.1 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+06: Nusselt number | 8.793 | 8.641 | +1.8 % | 3.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 4.0 |
| ok | channel_slow | Two plates, Re 500: friction times Re | 95.26 | 96 | -0.8 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.7 |
| ok | channel_slow | Two plates, walls at one temperature: Nusselt number | 7.545 | 7.541 | +0.1 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_slow | Two plates, even heating: Nusselt number | 8.258 | 8.235 | +0.3 % | 2 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.7 |
| ok | channel_slow | Square duct, Re 500: friction times Re | 56.66 | 56.91 | -0.4 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 2.6 |
| ok | channel_slow | Square duct, walls at one temperature: Nusselt number | 3.007 | 2.976 | +1.0 % | 2 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 10000: friction factor | 0.03457 | 0.0292 | +18.4 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 0.8 |
| ok | channel_fast | Two plates, Re 10000: Nusselt number | 32.81 | 30.03 | +9.3 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 30000: friction factor | 0.02499 | 0.02219 | +12.6 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 0.8 |
| ok | channel_fast | Two plates, Re 30000: Nusselt number | 75.68 | 70.82 | +6.9 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 100000: friction factor | 0.01905 | 0.01642 | +16.0 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 0.9 |
| ok | channel_fast | Two plates, Re 100000: Nusselt number | 193.2 | 180.2 | +7.2 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Square duct, Re 10000: friction factor | 0.02673 | 0.03148 | -15.1 % | 20 % | Petukhov (1970) on the hydraulic diameter (formula) | settled | 1.1 |
| ok | channel_fast | Square duct, Re 10000: Nusselt number | 24.28 | 30.03 | -19.2 % | 25 % | Gnielinski (1976) (formula) | settled | 0.0 |
| ok | wall_only | Layered wall with an air film: W through it | 0.09972 | 0.09972 | +0.0 % | 0.1 % | resistances in a row (formula) | settled | 0.2 |
| ok | radiation | Cube in a room, radiation alone: degrees above it | 94.98 | 94.98 | +0.0 % | 1 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: e s A (T^4 - T0^4) (formula) | settled | 0.4 |
| ok | radiation | Two black squares face to face, the heated one: degrees above the room | 64.72 | 64.73 | -0.0 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 0.6 |
| ok | radiation | Two black squares face to face, the other: degrees above the room | 16.91 | 16.73 | +1.1 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 0.0 |
| ok | plate_upright | Upright plate 100 mm, 40 K warmer, Ra 3.1e+06: Nusselt number | 22.2 | 22.2 | -0.0 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 4.7 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | 13 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.2 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | 6.06 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.3 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | 3.62 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.5 |

## Fine

4 rows so far, 0 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | gap_narrow | Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | 13 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.1 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | 6.06 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.4 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | 3.62 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.6 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | 1.89 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.8 |
