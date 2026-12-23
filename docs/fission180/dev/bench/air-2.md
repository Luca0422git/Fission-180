# Air solver: benchmark record, second run

**OUT OF DATE: see air-4.md.** Kept for comparison; the solver has changed since (moving air balanced exactly, thin sheet walls no longer left out of the grid).

Commit benchmarked: `ecf9da2942c7560980627be6f7b0798c5d0c29ff` (`air_benchmarks.py`).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most. Load averages are in the job table.

The script's own `main()` was started through a small wrapper outside the repository, which only writes down each row and the solver's progress as they come, so that a job that is stopped keeps its finished rows. Solver, cases and tolerances are untouched. Numbers are as the script prints them. "Seconds" is the time since the row before it: rows read from the same calculation show about 0. "Absolute": the published value is 0, so the difference is not a percentage. "Settled" is the flag the script judges by (`Result.steady`); where the solver's closing sentence (`Result.words`, which the script does not print) says something else than plainly settled, it is quoted behind it. The two can contradict each other.

A row is also marked MISS, beyond what the script itself prints, when the solver's words and its state contradict each other or say "Not settled", and when our number is 0 or nan where the published one is not; the reason stands behind MISS.

Cases that changed between the two commits: the step (step_back) now has the published inlet, without a channel in front of the step, so its rows compare two different set-ups; new are the radiation rows and "Slow air through a grille with 2 mm holes".

## Rows that moved by more than 1 % against air.md

Measured on our own number (new / old), not on the difference from the published one. 121 rows so far; 94 moved by 1 % or less.

- quick, Warm and cold side, cube, Ra 1e+06: Nusselt number: 8.119 -> 8.793 (+8.3 %; published 8.641)
- quick, Square duct, Re 500: friction times Re: -0 -> 56.66 (no percentage: the old number was 0 or nan; published 56.91)
- quick, Square duct, walls at one temperature: Nusselt number: 77.84 -> 3.007 (-96.1 %; published 2.976)
- quick, Square duct, Re 10000: friction factor: -0 -> 0.02673 (no percentage: the old number was 0 or nan; published 0.03148)
- quick, Square duct, Re 10000: Nusselt number: 26.2 -> 24.28 (-7.4 %; published 30.03)
- quick, Cube in a room, radiation alone: degrees above it: new row, not in air.md, 94.98
- quick, Two black squares face to face, the heated one: degrees above the room: new row, not in air.md, 64.72
- quick, Two black squares face to face, the other: degrees above the room: new row, not in air.md, 16.91
- quick, Step, Re 800: eddy behind the step ends: 4.969 -> 5.374 (+8.2 %; published 6.1) (the case itself changed)
- quick, Step, Re 800: eddy at the top begins: 3.785 -> 4.137 (+9.3 %; published 4.85) (the case itself changed)
- quick, Step, Re 800: eddy at the top ends: 9.459 -> 9.803 (+3.6 %; published 10.48) (the case itself changed)
- quick, Heated bar in a channel, Re 10000: Nusselt number: 47.73 -> 46.75 (-2.0 %; published 79.01)
- quick, Slow air through a grille with 2 mm holes: Pa: new row, not in air.md, 0.1086
- fine, Warm and cold side, cube, Ra 1e+06: Nusselt number: 8.566 -> 8.668 (+1.2 %; published 8.641)
- fine, Step, Re 800: eddy behind the step ends: 5.247 -> 5.451 (+3.9 %; published 6.1) (the case itself changed)
- fine, Step, Re 800: eddy at the top begins: 4.061 -> 4.25 (+4.7 %; published 4.85) (the case itself changed)
- fine, Step, Re 800: eddy at the top ends: 10.16 -> 10.53 (+3.7 %; published 10.48) (the case itself changed)
- fine, Square duct, Re 500: friction times Re: -0 -> 57.34 (no percentage: the old number was 0 or nan; published 56.91)
- fine, Square duct, walls at one temperature: Nusselt number: nan -> 2.99 (no percentage: the old number was 0 or nan; published 2.976)
- fine, Square duct, Re 10000: friction factor: -0 -> 0.02723 (no percentage: the old number was 0 or nan; published 0.03148)
- fine, Square duct, Re 10000: Nusselt number: 25.53 -> 23.46 (-8.1 %; published 30.03)
- fine, Heated bar in a channel, Re 3000: Nusselt number: 22.24 -> 21.89 (-1.6 %; published 40.17)
- fine, Heated bar in a channel, Re 6000: Nusselt number: 42.84 -> 41.38 (-3.4 %; published 59.3)
- fine, Cube in a room, radiation alone: degrees above it: new row, not in air.md, 94.98
- fine, Two black squares face to face, the heated one: degrees above the room: new row, not in air.md, 64.96
- fine, Two black squares face to face, the other: degrees above the room: new row, not in air.md, 17.14
- fine, Slow air through a grille with 2 mm holes: Pa: new row, not in air.md, 0.1086

Jobs:

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| quick | finished | 2026-12-23T22:41:05Z | 2026-12-23T22:44:01Z | 176.5 | 1.00 1.18 1.43 | 3.96 2.54 1.93 |
| fine-cavity_warm | finished | 2026-12-23T22:41:05Z | 2026-12-23T22:45:39Z | 273.9 | 1.00 1.18 1.43 | 4.06 2.96 2.14 |
| fine-cube_warm | finished | 2026-12-23T22:41:05Z | 2026-12-23T22:44:38Z | 212.8 | 1.00 1.18 1.43 | 3.98 2.70 2.01 |
| fine-gaps | finished | 2026-12-23T22:44:01Z | 2026-12-23T22:45:42Z | 100.7 | 3.96 2.54 1.93 | 4.06 2.98 2.15 |
| fine-heat_sink_upright | finished | 2026-12-23T22:44:38Z | 2026-12-23T23:07:01Z | 1343.4 | 3.98 2.70 2.01 | 2.62 1.53 1.71 |
| fine-heat_sink_blown | finished | 2026-12-23T22:45:17Z | 2026-12-23T22:49:13Z | 236.2 | 3.99 2.87 2.09 | 4.00 3.50 2.53 |
| fine-step_back | finished | 2026-12-23T22:45:39Z | 2026-12-23T22:45:56Z | 16.8 | 4.06 2.96 2.14 | 4.04 3.03 2.18 |
| fine-cavity_lid | finished | 2026-12-23T22:45:42Z | 2026-12-23T22:48:38Z | 176.2 | 4.06 2.98 2.15 | 4.00 3.44 2.48 |
| fine-channels | finished | 2026-12-23T22:45:56Z | 2026-12-23T22:46:55Z | 59.3 | 4.04 3.03 2.18 | 4.02 3.19 2.29 |
| fine-block_in_channel | finished | 2026-12-23T22:46:55Z | 2026-12-23T22:49:52Z | 177.0 | 4.02 3.19 2.29 | 3.92 3.55 2.59 |
| fine-plates | finished | 2026-12-23T22:48:38Z | 2026-12-23T22:49:49Z | 70.7 | 4.00 3.44 2.48 | 4.00 3.56 2.59 |
| fine-small | finished | 2026-12-23T22:49:13Z | 2026-12-23T22:49:21Z | 7.2 | 4.00 3.50 2.53 | 4.00 3.52 2.55 |
| fine-closed_cabinet | finished | 2026-12-23T22:49:21Z | 2026-12-23T22:51:43Z | 142.3 | 4.00 3.52 2.55 | 2.30 3.07 2.52 |

## Quick set

52 rows so far, 2 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | cavity_lid | Sliding lid, Re 100: largest speed difference on the middle line (part of the lid's speed) | 0.003445 | 0 | 0.0034 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 4.0 |
| ok | cavity_lid | Sliding lid, Re 400: largest speed difference on the middle line (part of the lid's speed) | 0.008173 | 0 | 0.0082 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 4.2 |
| ok | cavity_lid | Sliding lid, Re 1000: largest speed difference on the middle line (part of the lid's speed) | 0.01466 | 0 | 0.0147 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 7.1 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+03: Nusselt number | 1.118 | 1.118 | -0.0 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 7.0 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+04: Nusselt number | 2.244 | 2.243 | +0.1 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 3.8 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+05: Nusselt number | 4.53 | 4.519 | +0.2 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 1.4 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+06: Nusselt number | 8.889 | 8.8 | +1.0 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 2.0 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+05: Nusselt number | 4.358 | 4.337 | +0.5 % | 3.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 3.7 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+06: Nusselt number | 8.793 | 8.641 | +1.8 % | 3.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 5.6 |
| ok | channel_slow | Two plates, Re 500: friction times Re | 95.26 | 96 | -0.8 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 1.0 |
| ok | channel_slow | Two plates, walls at one temperature: Nusselt number | 7.545 | 7.541 | +0.1 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_slow | Two plates, even heating: Nusselt number | 8.258 | 8.235 | +0.3 % | 2 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 1.3 |
| ok | channel_slow | Square duct, Re 500: friction times Re | 56.66 | 56.91 | -0.4 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 3.5 |
| ok | channel_slow | Square duct, walls at one temperature: Nusselt number | 3.007 | 2.976 | +1.0 % | 2 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 10000: friction factor | 0.03457 | 0.0292 | +18.4 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.4 |
| ok | channel_fast | Two plates, Re 10000: Nusselt number | 32.81 | 30.03 | +9.3 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 30000: friction factor | 0.02499 | 0.02219 | +12.6 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.4 |
| ok | channel_fast | Two plates, Re 30000: Nusselt number | 75.68 | 70.82 | +6.9 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 100000: friction factor | 0.01905 | 0.01642 | +16.0 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.5 |
| ok | channel_fast | Two plates, Re 100000: Nusselt number | 193.2 | 180.2 | +7.2 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Square duct, Re 10000: friction factor | 0.02673 | 0.03148 | -15.1 % | 20 % | Petukhov (1970) on the hydraulic diameter (formula) | settled | 1.6 |
| ok | channel_fast | Square duct, Re 10000: Nusselt number | 24.28 | 30.03 | -19.2 % | 25 % | Gnielinski (1976) (formula) | settled | 0.0 |
| ok | wall_only | Layered wall with an air film: W through it | 0.09972 | 0.09972 | +0.0 % | 0.1 % | resistances in a row (formula) | settled | 0.2 |
| ok | radiation | Cube in a room, radiation alone: degrees above it | 94.98 | 94.98 | +0.0 % | 1 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: e s A (T^4 - T0^4) (formula) | settled | 0.7 |
| ok | radiation | Two black squares face to face, the heated one: degrees above the room | 64.72 | 64.73 | -0.0 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 0.9 |
| ok | radiation | Two black squares face to face, the other: degrees above the room | 16.91 | 16.73 | +1.1 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 0.0 |
| ok | plate_upright | Upright plate 100 mm, 40 K warmer, Ra 3.1e+06: Nusselt number | 22.2 | 22.2 | -0.0 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 5.8 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | 13 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.2 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | 6.06 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.5 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | 3.62 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.8 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | 1.89 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 1.1 |
| ok | plates_channel | Upright plates 4 mm apart, Ra' 7.9: Nusselt number | 0.293 | 0.3116 | -6.0 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 3.4 |
| ok | plates_channel | Upright plates 8 mm apart, Ra' 126.1: Nusselt number | 1.853 | 1.85 | +0.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 2.1 |
| ok | plates_channel | Upright plates 16 mm apart, Ra' 2017.4: Nusselt number | 4.152 | 3.95 | +5.1 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 1.6 |
| ok | plate_blown | Air along a plate, Re 3000: Nusselt number | 32.97 | 32.42 | +1.7 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 1.3 |
| ok | plate_blown | Air along a plate, Re 30000: Nusselt number | 101.7 | 102.5 | -0.8 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 1.5 |
| ok | step_back | Step, Re 800: eddy behind the step ends | 5.374 | 6.1 | -11.9 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 7.1 |
| ok | step_back | Step, Re 800: eddy at the top begins | 4.137 | 4.85 | -14.7 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | step_back | Step, Re 800: eddy at the top ends | 9.803 | 10.48 | -6.5 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | block_in_channel | Heated bar in a channel, Re 800: Nusselt number | 18.48 | 19.12 | -3.3 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled | 9.5 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 3000: Nusselt number | 24.63 | 40.17 | -38.7 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled; the solver's own words: "Settled: the air still moves a little, but the highest temperatures with it by 0.4 degrees at most. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 20.2 |
| **MISS** (not settled) | block_in_channel | Heated bar in a channel, Re 10000: Nusselt number | 46.75 | 79.01 | -40.8 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | NOT SETTLED; the solver's own words: "Not settled: 3 % of the air is unaccounted for. Do not rely on the numbers. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 35.6 |
| ok | heat_sink_blown | Heat sink with 4 fins, air at 3.7 m/s: K/W | 1.692 | 1.48 | +14.3 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 5.9 |
| ok | heat_sink_blown | Heat sink with 4 fins: pressure drop in Pa | 9.027 | 9.3 | -2.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 0.0 |
| ok | heat_sink_blown | Heat sink with 7 fins, air at 3.7 m/s: K/W | 1.091 | 1.04 | +4.9 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 6.1 |
| ok | heat_sink_blown | Heat sink with 7 fins: pressure drop in Pa | 11.11 | 11.2 | -0.8 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 0.0 |
| ok | heat_sink_blown | The same with 7 fins: K/W against the measurement | 1.091 | 1.123 | -2.9 % | 25 % | measured: 8 % above the finer calculation, arXiv 2612.24937 (with 2 mm of plate and paste more; +-5 to 7 %) (original) | settled | 0.0 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: degrees above the room | 23.66 | 20.6 | +14.9 % | 15 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 20.8 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: W given to the air | 19.7 | 18.35 | +7.3 % | 15 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| ok | fan_and_grille | Fan against a grille: m3/h | 8.668 | 8.668 | -0.0 % | 1 % | hand calculation: fan line = grille loss (Idelchik) (formula) | settled | 0.2 |
| ok | fan_and_grille | Fan against a grille: Pa | 11.94 | 11.94 | +0.0 % | 1 % | the same (formula) | settled | 0.0 |
| ok | fan_and_grille | Slow air through a grille with 2 mm holes: Pa | 0.1086 | 0.1086 | -0.0 % | 1 % | Ishizuka's fit to his measurements, 40 (Re b^2 / (1 - b))^-0.63 (original) | settled | 0.2 |

## Fine

69 rows so far, 12 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | cavity_warm | Warm and cold side, square, Ra 1e+03: Nusselt number | 1.118 | 1.118 | -0.0 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 151.4 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+04: Nusselt number | 2.245 | 2.243 | +0.1 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 71.9 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+05: Nusselt number | 4.523 | 4.519 | +0.1 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 38.2 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+06: Nusselt number | 8.836 | 8.8 | +0.4 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 12.2 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+05: Nusselt number | 4.341 | 4.337 | +0.1 % | 1.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 102.7 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+06: Nusselt number | 8.668 | 8.641 | +0.3 % | 1.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 109.8 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | 13 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.1 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | 6.06 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.4 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | 3.62 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.6 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | 1.89 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 1.2 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 24 cells across: speed of the air (mm/s) | 6.183 | 6.165 | +0.3 % | 0.847 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 4.1 |
| ok | plates_channel | Upright plates 3 mm apart, Ra' 2.5: Nusselt number | 0.1002 | 0.1029 | -2.6 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 28.2 |
| ok | plates_channel | Upright plates 4 mm apart, Ra' 7.9: Nusselt number | 0.2917 | 0.3116 | -6.4 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 26.2 |
| ok | plates_channel | Upright plates 6 mm apart, Ra' 39.9: Nusselt number | 1.031 | 1.107 | -6.8 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 13.9 |
| ok | plates_channel | Upright plates 8 mm apart, Ra' 126.1: Nusselt number | 1.85 | 1.85 | -0.0 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 8.6 |
| ok | plates_channel | Upright plates 12 mm apart, Ra' 638.3: Nusselt number | 3.093 | 2.947 | +4.9 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 7.5 |
| ok | plates_channel | Upright plates 16 mm apart, Ra' 2017.4: Nusselt number | 4.115 | 3.95 | +4.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 5.0 |
| ok | plates_channel | Upright plates 24 mm apart, Ra' 10213.1: Nusselt number | 6.002 | 5.93 | +1.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 4.7 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: degrees above the room | 23.4 | 20.6 | +13.6 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 323.7 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: W given to the air | 19.67 | 18.35 | +7.2 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 25 mm, 125 W: degrees above the room | 83.46 | 71 | +17.5 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 347.4 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 125 W: W given to the air | 103 | 97.5 | +5.7 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 0.0 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 5 mm, 25 W: degrees above the room | 44.54 | 34.5 | +29.1 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 328.9 |
| ok | heat_sink_upright | Upright heat sink, fins 5 mm, 25 W: W given to the air | 15.06 | 15.55 | -3.1 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 5 mm, 125 W: degrees above the room | 162.8 | 132 | +23.3 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 343.1 |
| ok | heat_sink_upright | Upright heat sink, fins 5 mm, 125 W: W given to the air | 78.21 | 81.5 | -4.0 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 0.0 |
| ok | heat_sink_blown | Heat sink with 4 fins, air at 3.7 m/s: K/W | 1.622 | 1.48 | +9.6 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 54.7 degrees on average and goes up to 55.4. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 118.0 |
| ok | heat_sink_blown | Heat sink with 4 fins: pressure drop in Pa | 9.382 | 9.3 | +0.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 54.7 degrees on average and goes up to 55.4. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| ok | heat_sink_blown | Heat sink with 7 fins, air at 3.7 m/s: K/W | 1.047 | 1.04 | +0.7 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 42.5 degrees on average and goes up to 43.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 118.0 |
| ok | heat_sink_blown | Heat sink with 7 fins: pressure drop in Pa | 11.1 | 11.2 | -0.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 42.5 degrees on average and goes up to 43.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| ok | heat_sink_blown | The same with 7 fins: K/W against the measurement | 1.047 | 1.123 | -6.8 % | 25 % | measured: 8 % above the finer calculation, arXiv 2612.24937 (with 2 mm of plate and paste more; +-5 to 7 %) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 42.5 degrees on average and goes up to 43.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| **MISS** | step_back | Step, Re 800: eddy behind the step ends | 5.451 | 6.1 | -10.6 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 16.6 |
| **MISS** | step_back | Step, Re 800: eddy at the top begins | 4.25 | 4.85 | -12.4 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | step_back | Step, Re 800: eddy at the top ends | 10.53 | 10.48 | +0.5 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | cavity_lid | Sliding lid, Re 100: largest speed difference on the middle line (part of the lid's speed) | 0.004573 | 0 | 0.0046 (absolute) | 0.012 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 60.4 |
| ok | cavity_lid | Sliding lid, Re 400: largest speed difference on the middle line (part of the lid's speed) | 0.001756 | 0 | 0.0018 (absolute) | 0.012 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 60.6 |
| ok | cavity_lid | Sliding lid, Re 1000: largest speed difference on the middle line (part of the lid's speed) | 0.003392 | 0 | 0.0034 (absolute) | 0.012 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 54.9 |
| ok | channel_slow | Two plates, Re 500: friction times Re | 95.89 | 96 | -0.1 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 3.1 |
| ok | channel_slow | Two plates, walls at one temperature: Nusselt number | 7.545 | 7.541 | +0.0 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_slow | Two plates, even heating: Nusselt number | 8.239 | 8.235 | +0.0 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 3.4 |
| ok | channel_slow | Square duct, Re 500: friction times Re | 57.34 | 56.91 | +0.7 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 44.6 |
| ok | channel_slow | Square duct, walls at one temperature: Nusselt number | 2.99 | 2.976 | +0.5 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 10000: friction factor | 0.03627 | 0.0292 | +24.2 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.3 |
| ok | channel_fast | Two plates, Re 10000: Nusselt number | 32.21 | 30.03 | +7.3 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 30000: friction factor | 0.02539 | 0.02219 | +14.4 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.0 |
| ok | channel_fast | Two plates, Re 30000: Nusselt number | 74.13 | 70.82 | +4.7 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 100000: friction factor | 0.01915 | 0.01642 | +16.6 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.5 |
| ok | channel_fast | Two plates, Re 100000: Nusselt number | 191.7 | 180.2 | +6.4 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Square duct, Re 10000: friction factor | 0.02723 | 0.03148 | -13.5 % | 20 % | Petukhov (1970) on the hydraulic diameter (formula) | settled | 4.2 |
| ok | channel_fast | Square duct, Re 10000: Nusselt number | 23.46 | 30.03 | -21.9 % | 25 % | Gnielinski (1976) (formula) | settled | 0.0 |
| ok | block_in_channel | Heated bar in a channel, Re 800: Nusselt number | 18.05 | 19.12 | -5.6 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled | 20.8 |
| ok | block_in_channel | Heated bar in a channel, Re 1500: Nusselt number | 21.01 | 27.22 | -22.8 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled | 26.9 |
| **MISS** (not settled) | block_in_channel | Heated bar in a channel, Re 3000: Nusselt number | 21.89 | 40.17 | -45.5 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | NOT SETTLED; the solver's own words: "Not settled: 3 % of the air is unaccounted for. Do not rely on the numbers. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 42.0 |
| **MISS** (not settled) | block_in_channel | Heated bar in a channel, Re 6000: Nusselt number | 41.38 | 59.3 | -30.2 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | NOT SETTLED; the solver's own words: "Not settled: 2 % of the air is unaccounted for. Do not rely on the numbers. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 41.5 |
| **MISS** (not settled) | block_in_channel | Heated bar in a channel, Re 13000: Nusselt number | 78.94 | 91.56 | -13.8 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | NOT SETTLED; the solver's own words: "Not settled: 3 % of the air is unaccounted for. Do not rely on the numbers. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 45.5 |
| ok | plate_upright | Upright plate 100 mm, 10 K warmer, Ra 9.7e+05: Nusselt number | 16.19 | 16.8 | -3.6 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 26.3 |
| ok | plate_upright | Upright plate 100 mm, 40 K warmer, Ra 3.1e+06: Nusselt number | 22 | 22.2 | -0.9 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 22.0 |
| ok | plate_upright | Upright plate 100 mm, 80 K warmer, Ra 4.6e+06: Nusselt number | 24.93 | 24.49 | +1.8 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 18.0 |
| ok | plate_blown | Air along a plate, Re 3000: Nusselt number | 32.75 | 32.42 | +1.0 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 2.0 |
| ok | plate_blown | Air along a plate, Re 30000: Nusselt number | 101.7 | 102.5 | -0.8 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 2.1 |
| ok | wall_only | Layered wall with an air film: W through it | 0.09972 | 0.09972 | +0.0 % | 0.1 % | resistances in a row (formula) | settled | 0.3 |
| ok | radiation | Cube in a room, radiation alone: degrees above it | 94.98 | 94.98 | +0.0 % | 1 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: e s A (T^4 - T0^4) (formula) | settled | 1.9 |
| ok | radiation | Two black squares face to face, the heated one: degrees above the room | 64.96 | 64.73 | +0.4 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 2.2 |
| **MISS** | radiation | Two black squares face to face, the other: degrees above the room | 17.14 | 16.73 | +2.5 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 0.0 |
| ok | fan_and_grille | Fan against a grille: m3/h | 8.668 | 8.668 | +0.0 % | 1 % | hand calculation: fan line = grille loss (Idelchik) (formula) | settled | 1.3 |
| ok | fan_and_grille | Fan against a grille: Pa | 11.94 | 11.94 | -0.0 % | 1 % | the same (formula) | settled | 0.0 |
| ok | fan_and_grille | Slow air through a grille with 2 mm holes: Pa | 0.1086 | 0.1086 | +0.0 % | 1 % | Ishizuka's fit to his measurements, 40 (Re b^2 / (1 - b))^-0.63 (original) | settled | 1.2 |
| **MISS** | closed_cabinet | Closed cabinet, 100 W, bare: warmest middle board above the room (K) | 20.65 | 81 | -74.5 % | 25 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | settled | 72.8 |
| **MISS** | closed_cabinet | Closed cabinet, 100 W, black: warmest middle board above the room (K) | 20.64 | 59 | -65.0 % | 25 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | settled | 69.2 |

## Totals as printed

- quick: cavity_lid: 15.3 s
- quick: cavity_warm: 14.2 s
- quick: cube_warm: 9.3 s
- quick: channel_slow: 5.8 s
- quick: channel_fast: 5.8 s
- quick: wall_only: 0.2 s
- quick: radiation: 1.6 s
- quick: plate_upright: 5.8 s
- quick: gap_narrow: 2.6 s
- quick: plates_channel: 7.1 s
- quick: plate_blown: 2.8 s
- quick: step_back: 7.1 s
- quick: block_in_channel: 65.2 s
- quick: heat_sink_blown: 12.0 s
- quick: heat_sink_upright: 20.8 s
- quick: closed_cabinet: 0.0 s
- quick: fan_and_grille: 0.4 s
- quick: 50 of 52 within their tolerance, 176 s
- fine-cavity_warm: cavity_warm: 273.7 s
- fine-cavity_warm: 4 of 4 within their tolerance, 274 s
- fine-cube_warm: cube_warm: 212.5 s
- fine-cube_warm: 2 of 2 within their tolerance, 213 s
- fine-gaps: gap_narrow: 6.4 s
- fine-gaps: plates_channel: 94.1 s
- fine-gaps: 12 of 12 within their tolerance, 101 s
- fine-heat_sink_upright: heat_sink_upright: 1343.1 s
- fine-heat_sink_upright: 4 of 8 within their tolerance, 1343 s
- fine-heat_sink_blown: heat_sink_blown: 236.0 s
- fine-heat_sink_blown: 5 of 5 within their tolerance, 236 s
- fine-step_back: step_back: 16.6 s
- fine-step_back: 1 of 3 within their tolerance, 17 s
- fine-cavity_lid: cavity_lid: 175.9 s
- fine-cavity_lid: 3 of 3 within their tolerance, 176 s
- fine-channels: channel_slow: 51.1 s
- fine-channels: channel_fast: 7.9 s
- fine-channels: 13 of 13 within their tolerance, 59 s
- fine-block_in_channel: block_in_channel: 176.7 s
- fine-block_in_channel: 2 of 5 within their tolerance, 177 s
- fine-plates: plate_upright: 66.3 s
- fine-plates: plate_blown: 4.1 s
- fine-plates: 5 of 5 within their tolerance, 70 s
- fine-small: wall_only: 0.3 s
- fine-small: radiation: 4.2 s
- fine-small: fan_and_grille: 2.5 s
- fine-small: 6 of 7 within their tolerance, 7 s
- fine-closed_cabinet: closed_cabinet: 142.0 s
- fine-closed_cabinet: 0 of 2 within their tolerance, 142 s
