# Air solver: benchmark record, third run

**OUT OF DATE: see air-5.md.** Kept for comparison; the solver has changed since (thin sheet walls no longer left out of the grid).

Commit benchmarked: `f2ecb78ca7939873304baf96788b0a2e607492fc` (`air_benchmarks.py`).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most. Load averages are in the job table.

The script's own `main()` was started through a small wrapper outside the repository, which only writes down each row and the solver's progress as they come, so that a job that is stopped keeps its finished rows. Solver, cases and tolerances are untouched. Numbers are as the script prints them. "Seconds" is the time since the row before it: rows read from the same calculation show about 0. "Absolute": the published value is 0, so the difference is not a percentage. "Settled" is the flag the script judges by (`Result.steady`); where the solver's closing sentence (`Result.words`, which the script does not print) says something else than plainly settled, it is quoted behind it. The two can contradict each other.

A row is also marked MISS, beyond what the script itself prints, when the solver's words and its state contradict each other or say "Not settled", and when our number is 0 or nan where the published one is not; the reason stands behind MISS.

The step (step_back) is now worked out until it stands stiller (tolerance 1e-6 instead of 1e-4, at most 4000 rounds instead of 1500), so a change in its rows can come from that as well as from the solver.

**Run stopped on 2026-12-23 at the coordinator's request:** sheet walls thinner than about 0.12 of the average cell are merged away when the grid is made, so the closed cabinet was not there at all in this solver, and the result still said settled. The solver changes again. What had finished is kept below; the rest is marked stopped or not run.

## Rows that moved by more than 2 % against air-2.md (commit ecf9da2942c)

Measured on our own number (new / old), not on the difference from the published one. 75 rows so far; 72 moved by 2 % or less.

- quick, Heated bar in a channel, Re 10000: Nusselt number: 46.75 -> 47.82 (+2.3 %; published 79.01)
- fine, Step, Re 800: eddy behind the step ends: 5.451 -> 5.929 (+8.8 %; published 6.1) (now worked out until it stands stiller)
- fine, Step, Re 800: eddy at the top begins: 4.25 -> 4.689 (+10.3 %; published 4.85) (now worked out until it stands stiller)

In air-2.md but not (yet) here: 46 rows.

Jobs:

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| quick | finished | 2026-12-23T23:06:19Z | 2026-12-23T23:08:47Z | 148.6 | 1.00 1.13 1.59 | 3.80 2.31 1.97 |
| fine-cavity_warm | finished | 2026-12-23T23:06:19Z | 2026-12-23T23:10:29Z | 250.1 | 1.00 1.13 1.59 | 3.96 2.79 2.18 |
| fine-cube_warm | finished | 2026-12-23T23:06:19Z | 2026-12-23T23:10:07Z | 228.1 | 1.00 1.13 1.59 | 3.95 2.71 2.14 |
| fine-gaps | finished | 2026-12-23T23:07:01Z | 2026-12-23T23:08:27Z | 85.5 | 2.62 1.53 1.71 | 3.72 2.19 1.93 |
| fine-heat_sink_upright | STOPPED on purpose | 2026-12-23T23:08:27Z | 2026-12-23T23:11:26Z | 179.6 | 3.72 2.19 1.93 | 3.99 3.00 2.29 |
| fine-heat_sink_blown | STOPPED on purpose | 2026-12-23T23:08:47Z | 2026-12-23T23:11:26Z | 159.6 | 3.80 2.31 1.97 | 3.99 3.00 2.29 |
| fine-step_back | finished | 2026-12-23T23:10:07Z | 2026-12-23T23:11:23Z | 75.6 | 3.95 2.71 2.14 | 3.99 3.00 2.29 |
| fine-cavity_lid | STOPPED on purpose | 2026-12-23T23:10:29Z | 2026-12-23T23:11:26Z | 57.6 | 3.96 2.79 2.18 | 3.99 3.00 2.29 |
| fine-channels | STOPPED on purpose | 2026-12-23T23:11:23Z | 2026-12-23T23:11:26Z | 3.6 | 3.99 3.00 2.29 | 3.99 3.00 2.29 |
| fine-block_in_channel | not started (run stopped) |  |  |  |  |  |
| fine-plates | not started (run stopped) |  |  |  |  |  |
| fine-small | not started (run stopped) |  |  |  |  |  |
| fine-closed_cabinet | not started (run stopped) |  |  |  |  |  |

## Quick set

52 rows, 2 marked MISS.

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
| ok | gap_narrow | Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | 1.89 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.8 |
| ok | plates_channel | Upright plates 4 mm apart, Ra' 7.9: Nusselt number | 0.293 | 0.3116 | -6.0 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 2.1 |
| ok | plates_channel | Upright plates 8 mm apart, Ra' 126.1: Nusselt number | 1.853 | 1.85 | +0.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 1.4 |
| ok | plates_channel | Upright plates 16 mm apart, Ra' 2017.4: Nusselt number | 4.152 | 3.95 | +5.1 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 1.0 |
| ok | plate_blown | Air along a plate, Re 3000: Nusselt number | 32.97 | 32.42 | +1.7 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 0.9 |
| ok | plate_blown | Air along a plate, Re 30000: Nusselt number | 101.7 | 102.5 | -0.8 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 1.0 |
| ok | step_back | Step, Re 800: eddy behind the step ends | 5.433 | 6.1 | -10.9 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 8.2 |
| ok | step_back | Step, Re 800: eddy at the top begins | 4.194 | 4.85 | -13.5 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | step_back | Step, Re 800: eddy at the top ends | 9.796 | 10.48 | -6.5 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | block_in_channel | Heated bar in a channel, Re 800: Nusselt number | 18.48 | 19.12 | -3.3 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled | 6.3 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 3000: Nusselt number | 24.64 | 40.17 | -38.7 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled; the solver's own words: "Settled: the air still moves a little, but the highest temperatures with it by 0.4 degrees at most. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 14.1 |
| **MISS** (not settled) | block_in_channel | Heated bar in a channel, Re 10000: Nusselt number | 47.82 | 79.01 | -39.5 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | NOT SETTLED; the solver's own words: "Not settled: the numbers were still moving when the calculation ended. Do not rely on them. Bar went up and down between 97.6 and 105.1 degrees. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 31.0 |
| ok | heat_sink_blown | Heat sink with 4 fins, air at 3.7 m/s: K/W | 1.692 | 1.48 | +14.3 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 6.1 |
| ok | heat_sink_blown | Heat sink with 4 fins: pressure drop in Pa | 9.027 | 9.3 | -2.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 0.0 |
| ok | heat_sink_blown | Heat sink with 7 fins, air at 3.7 m/s: K/W | 1.091 | 1.04 | +4.9 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 4.7 |
| ok | heat_sink_blown | Heat sink with 7 fins: pressure drop in Pa | 11.11 | 11.2 | -0.8 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 0.0 |
| ok | heat_sink_blown | The same with 7 fins: K/W against the measurement | 1.091 | 1.123 | -2.9 % | 25 % | measured: 8 % above the finer calculation, arXiv 2612.24937 (with 2 mm of plate and paste more; +-5 to 7 %) (original) | settled | 0.0 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: degrees above the room | 23.66 | 20.6 | +14.9 % | 15 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 25.6 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: W given to the air | 19.7 | 18.35 | +7.3 % | 15 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| ok | fan_and_grille | Fan against a grille: m3/h | 8.668 | 8.668 | -0.0 % | 1 % | hand calculation: fan line = grille loss (Idelchik) (formula) | settled | 0.3 |
| ok | fan_and_grille | Fan against a grille: Pa | 11.94 | 11.94 | +0.0 % | 1 % | the same (formula) | settled | 0.0 |
| ok | fan_and_grille | Slow air through a grille with 2 mm holes: Pa | 0.1086 | 0.1086 | -0.0 % | 1 % | Ishizuka's fit to his measurements, 40 (Re b^2 / (1 - b))^-0.63 (original) | settled | 0.3 |

## Fine

23 rows, 0 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | cavity_warm | Warm and cold side, square, Ra 1e+03: Nusselt number | 1.118 | 1.118 | -0.0 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 112.3 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+04: Nusselt number | 2.245 | 2.243 | +0.1 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 80.6 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+05: Nusselt number | 4.523 | 4.519 | +0.1 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 44.6 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+06: Nusselt number | 8.836 | 8.8 | +0.4 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 12.3 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+05: Nusselt number | 4.341 | 4.337 | +0.1 % | 1.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 123.8 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+06: Nusselt number | 8.668 | 8.641 | +0.3 % | 1.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 103.5 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | 13 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.1 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | 6.06 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.4 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | 3.62 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.6 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | 1.89 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.8 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 24 cells across: speed of the air (mm/s) | 6.183 | 6.165 | +0.3 % | 0.847 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 3.7 |
| ok | plates_channel | Upright plates 3 mm apart, Ra' 2.5: Nusselt number | 0.1002 | 0.1029 | -2.6 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 18.3 |
| ok | plates_channel | Upright plates 4 mm apart, Ra' 7.9: Nusselt number | 0.2917 | 0.3116 | -6.4 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 15.1 |
| ok | plates_channel | Upright plates 6 mm apart, Ra' 39.9: Nusselt number | 1.031 | 1.107 | -6.8 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 12.1 |
| ok | plates_channel | Upright plates 8 mm apart, Ra' 126.1: Nusselt number | 1.85 | 1.85 | -0.0 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 12.7 |
| ok | plates_channel | Upright plates 12 mm apart, Ra' 638.3: Nusselt number | 3.093 | 2.947 | +4.9 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 6.3 |
| ok | plates_channel | Upright plates 16 mm apart, Ra' 2017.4: Nusselt number | 4.115 | 3.95 | +4.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 8.0 |
| ok | plates_channel | Upright plates 24 mm apart, Ra' 10213.1: Nusselt number | 6.002 | 5.93 | +1.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 7.2 |
| stopped | fine-heat_sink_upright | Stopped on purpose; the rows after this one were not reached | | | | | | no result | 179.6 |
| ok | heat_sink_blown | Heat sink with 4 fins, air at 3.7 m/s: K/W | 1.622 | 1.48 | +9.6 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 54.7 degrees on average and goes up to 55.4. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 137.5 |
| ok | heat_sink_blown | Heat sink with 4 fins: pressure drop in Pa | 9.381 | 9.3 | +0.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 54.7 degrees on average and goes up to 55.4. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| stopped | fine-heat_sink_blown | Stopped on purpose; the rows after this one were not reached | | | | | | no result | 159.6 |
| ok | step_back | Step, Re 800: eddy behind the step ends | 5.929 | 6.1 | -2.8 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 75.3 |
| ok | step_back | Step, Re 800: eddy at the top begins | 4.689 | 4.85 | -3.3 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | step_back | Step, Re 800: eddy at the top ends | 10.38 | 10.48 | -1.0 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| stopped | fine-cavity_lid | Stopped on purpose; the rows after this one were not reached | | | | | | no result | 57.6 |
| stopped | fine-channels | Stopped on purpose; the rows after this one were not reached | | | | | | no result | 3.6 |
| not run | fine-block_in_channel | Not started, the run was stopped before | | | | | | no result | |
| not run | fine-plates | Not started, the run was stopped before | | | | | | no result | |
| not run | fine-small | Not started, the run was stopped before | | | | | | no result | |
| not run | fine-closed_cabinet | Not started, the run was stopped before | | | | | | no result | |

## Totals as printed

- quick: cavity_lid: 11.1 s
- quick: cavity_warm: 11.8 s
- quick: cube_warm: 7.2 s
- quick: channel_slow: 4.0 s
- quick: channel_fast: 3.6 s
- quick: wall_only: 0.2 s
- quick: radiation: 1.1 s
- quick: plate_upright: 4.7 s
- quick: gap_narrow: 1.8 s
- quick: plates_channel: 4.5 s
- quick: plate_blown: 1.9 s
- quick: step_back: 8.2 s
- quick: block_in_channel: 51.4 s
- quick: heat_sink_blown: 10.8 s
- quick: heat_sink_upright: 25.6 s
- quick: closed_cabinet: 0.0 s
- quick: fan_and_grille: 0.6 s
- quick: 50 of 52 within their tolerance, 148 s
- fine-cavity_warm: cavity_warm: 249.8 s
- fine-cavity_warm: 4 of 4 within their tolerance, 250 s
- fine-cube_warm: cube_warm: 227.3 s
- fine-cube_warm: 2 of 2 within their tolerance, 227 s
- fine-gaps: gap_narrow: 5.6 s
- fine-gaps: plates_channel: 79.7 s
- fine-gaps: 12 of 12 within their tolerance, 85 s
- fine-step_back: step_back: 75.3 s
- fine-step_back: 3 of 3 within their tolerance, 75 s
