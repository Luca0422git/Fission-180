# Air solver: benchmark record, fifth run

Commit benchmarked: `f3cc2dc246d1efaad544e5636bb7717923220ddd` (`air_benchmarks.py`).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most. Load averages are in the job table.

The script's own `main()` was started through a small wrapper outside the repository, which only writes down each row and the solver's progress as they come, so that a job that is stopped keeps its finished rows. Solver, cases and tolerances are untouched. Numbers are as the script prints them. "Seconds" is the time since the row before it: rows read from the same calculation show about 0. "Absolute": the published value is 0, so the difference is not a percentage. "Settled" is the flag the script judges by (`Result.steady`); where the solver's closing sentence (`Result.words`, which the script does not print) says something else than plainly settled, it is quoted behind it. The two can contradict each other.

A row is also marked MISS, beyond what the script itself prints, when the solver's words and its state contradict each other or say "Not settled", and when our number is 0 or nan where the published one is not; the reason stands behind MISS.

Changed since air-4.md, as told by the coordinator: mirrored radiation is counted, thin first cells at outer walls, three cells through a board under a heat source, grille bars in the radiation, wide but even swings count as swings. New rows: a cube in a closed shell, and the groove between two fins. Swings means that the average stands still, not that the number is right: the tolerance judges.

## Rows that moved by more than 2 % against air-4.md (commit 7f77190b367)

Measured on our own number (new / old), not on the difference from the published one. 133 rows so far; 108 moved by 2 % or less.

- quick, Cube of emissivity 0.9 in a closed shell of 0.09: degrees above it: new row, not in air-4.md, 73.46
- quick, Cube of emissivity 0.2 in a closed shell of 0.2: degrees above it: new row, not in air-4.md, 117.5
- quick, Groove 10 mm wide and 25 mm deep in metal of emissivity 0.2: emissivity of its mouth: new row, not in air-4.md, 0.5635
- quick, Groove 10 mm wide and 25 mm deep in metal of emissivity 1.0: emissivity of its mouth: new row, not in air-4.md, 0.9825
- quick, Upright heat sink, fins 25 mm, 25 W: degrees above the room: 23.66 -> 22.17 (-6.3 %; published 20.6)
- quick, Upright heat sink, fins 25 mm, 25 W: W given to the air: 19.7 -> 18.46 (-6.3 %; published 18.35)
- quick, Closed cabinet, 100 W, bare: warmest middle board above the room (K): 90.76 -> 84.23 (-7.2 %; published 81)
- quick, Closed cabinet, 100 W, black: warmest middle board above the room (K): 74.66 -> 68.62 (-8.1 %; published 59)
- quick, Closed cabinet: a bare one is warmer than a black one by (K): 16.1 -> 15.61 (-3.1 %; published 22)
- fine, Closed cabinet, 100 W, bare: warmest middle board above the room (K): 87.51 -> 81.98 (-6.3 %; published 81)
- fine, Closed cabinet, 100 W, black: warmest middle board above the room (K): 71.45 -> 66.26 (-7.3 %; published 59)
- fine, Closed cabinet: a bare one is warmer than a black one by (K): 16.07 -> 15.73 (-2.1 %; published 22)
- fine, Upright heat sink, fins 25 mm, 25 W: degrees above the room: 23.4 -> 21.4 (-8.5 %; published 20.6)
- fine, Upright heat sink, fins 25 mm, 25 W: W given to the air: 19.67 -> 18.48 (-6.0 %; published 18.35)
- fine, Upright heat sink, fins 25 mm, 125 W: degrees above the room: 83.46 -> 77.29 (-7.4 %; published 71)
- fine, Upright heat sink, fins 25 mm, 125 W: W given to the air: 103 -> 96.98 (-5.9 %; published 97.5)
- fine, Upright heat sink, fins 5 mm, 25 W: degrees above the room: 44.54 -> 42.12 (-5.4 %; published 34.5)
- fine, Upright heat sink, fins 5 mm, 25 W: W given to the air: 15.06 -> 14.6 (-3.1 %; published 15.55)
- fine, Upright heat sink, fins 5 mm, 125 W: degrees above the room: 162.8 -> 152.9 (-6.1 %; published 132)
- fine, Upright heat sink, fins 5 mm, 125 W: W given to the air: 78.21 -> 75.29 (-3.7 %; published 81.5)
- fine, Two black squares face to face, the other: degrees above the room: 17.14 -> 16.75 (-2.3 %; published 16.73)
- fine, Cube of emissivity 0.9 in a closed shell of 0.09: degrees above it: new row, not in air-4.md, 73.5
- fine, Cube of emissivity 0.2 in a closed shell of 0.2: degrees above it: new row, not in air-4.md, 117.4
- fine, Groove 10 mm wide and 25 mm deep in metal of emissivity 0.2: emissivity of its mouth: new row, not in air-4.md, 0.5635
- fine, Groove 10 mm wide and 25 mm deep in metal of emissivity 1.0: emissivity of its mouth: new row, not in air-4.md, 0.9825

Jobs:

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| quick | finished | 2026-12-24T02:08:13Z | 2026-12-24T02:14:36Z | 383.6 | 0.18 0.05 0.01 | 4.00 2.93 1.39 |
| fine-closed_cabinet | finished | 2026-12-24T02:08:13Z | 2026-12-24T02:17:28Z | 555.2 | 0.18 0.05 0.01 | 4.00 3.41 1.84 |
| fine-heat_sink_upright | finished | 2026-12-24T02:08:13Z | 2026-12-24T02:25:56Z | 1063.5 | 0.18 0.05 0.01 | 1.02 1.81 1.78 |
| fine-cavity_warm | finished | 2026-12-24T02:08:13Z | 2026-12-24T02:11:26Z | 193.1 | 0.18 0.05 0.01 | 3.90 1.96 0.78 |
| fine-cube_warm | finished | 2026-12-24T02:11:26Z | 2026-12-24T02:14:06Z | 160.7 | 3.90 1.96 0.78 | 4.00 2.81 1.30 |
| fine-gaps | finished | 2026-12-24T02:14:06Z | 2026-12-24T02:15:19Z | 72.8 | 4.00 2.81 1.30 | 4.06 3.08 1.50 |
| fine-heat_sink_blown | finished | 2026-12-24T02:14:36Z | 2026-12-24T02:18:11Z | 214.6 | 4.00 2.93 1.39 | 4.00 3.50 1.94 |
| fine-step_back | finished | 2026-12-24T02:15:19Z | 2026-12-24T02:16:10Z | 51.3 | 4.06 3.08 1.50 | 4.02 3.24 1.65 |
| fine-cavity_lid | finished | 2026-12-24T02:16:10Z | 2026-12-24T02:18:34Z | 143.7 | 4.02 3.24 1.65 | 4.00 3.53 1.99 |
| fine-channels | finished | 2026-12-24T02:17:28Z | 2026-12-24T02:18:22Z | 54.3 | 4.00 3.41 1.84 | 4.00 3.51 1.96 |
| fine-block_in_channel | finished | 2026-12-24T02:18:11Z | 2026-12-24T02:21:40Z | 208.9 | 4.00 3.50 1.94 | 2.15 2.92 2.03 |
| fine-plates | finished | 2026-12-24T02:18:22Z | 2026-12-24T02:19:19Z | 57.3 | 4.00 3.51 1.96 | 3.56 3.48 2.05 |
| fine-small | finished | 2026-12-24T02:18:34Z | 2026-12-24T02:18:43Z | 9.2 | 4.00 3.53 1.99 | 4.00 3.54 2.01 |

## Quick set

59 rows, 2 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | cavity_lid | Sliding lid, Re 100: largest speed difference on the middle line (part of the lid's speed) | 0.003445 | 0 | 0.0034 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 3.6 |
| ok | cavity_lid | Sliding lid, Re 400: largest speed difference on the middle line (part of the lid's speed) | 0.008173 | 0 | 0.0082 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 3.3 |
| ok | cavity_lid | Sliding lid, Re 1000: largest speed difference on the middle line (part of the lid's speed) | 0.01466 | 0 | 0.0147 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 4.9 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+03: Nusselt number | 1.118 | 1.118 | -0.0 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 4.4 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+04: Nusselt number | 2.244 | 2.243 | +0.1 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 2.6 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+05: Nusselt number | 4.53 | 4.519 | +0.2 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 0.9 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+06: Nusselt number | 8.889 | 8.8 | +1.0 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 1.4 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+05: Nusselt number | 4.358 | 4.337 | +0.5 % | 3.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 2.8 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+06: Nusselt number | 8.793 | 8.641 | +1.8 % | 3.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 4.3 |
| ok | channel_slow | Two plates, Re 500: friction times Re | 95.26 | 96 | -0.8 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.7 |
| ok | channel_slow | Two plates, walls at one temperature: Nusselt number | 7.545 | 7.541 | +0.1 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_slow | Two plates, even heating: Nusselt number | 8.258 | 8.235 | +0.3 % | 2 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.6 |
| ok | channel_slow | Square duct, Re 500: friction times Re | 56.66 | 56.91 | -0.4 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 2.4 |
| ok | channel_slow | Square duct, walls at one temperature: Nusselt number | 3.007 | 2.976 | +1.0 % | 2 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 10000: friction factor | 0.03457 | 0.0292 | +18.4 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 0.8 |
| ok | channel_fast | Two plates, Re 10000: Nusselt number | 32.81 | 30.03 | +9.3 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 30000: friction factor | 0.02499 | 0.02219 | +12.6 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 0.9 |
| ok | channel_fast | Two plates, Re 30000: Nusselt number | 75.68 | 70.82 | +6.9 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 100000: friction factor | 0.01905 | 0.01642 | +16.0 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 0.9 |
| ok | channel_fast | Two plates, Re 100000: Nusselt number | 193.2 | 180.2 | +7.2 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Square duct, Re 10000: friction factor | 0.02673 | 0.03148 | -15.1 % | 20 % | Petukhov (1970) on the hydraulic diameter (formula) | settled | 1.1 |
| ok | channel_fast | Square duct, Re 10000: Nusselt number | 24.28 | 30.03 | -19.2 % | 25 % | Gnielinski (1976) (formula) | settled | 0.0 |
| ok | wall_only | Layered wall with an air film: W through it | 0.09972 | 0.09972 | +0.0 % | 0.1 % | resistances in a row (formula) | settled | 0.2 |
| ok | radiation | Cube in a room, radiation alone: degrees above it | 94.98 | 94.98 | +0.0 % | 1 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: e s A (T^4 - T0^4) (formula) | settled | 0.2 |
| ok | radiation | Two black squares face to face, the heated one: degrees above the room | 64.66 | 64.73 | -0.1 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 0.6 |
| ok | radiation | Two black squares face to face, the other: degrees above the room | 16.67 | 16.73 | -0.4 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 0.0 |
| ok | radiation | Cube of emissivity 0.9 in a closed shell of 0.09: degrees above it | 73.46 | 72.71 | +1.0 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces (formula) | settled | 0.7 |
| ok | radiation | Cube of emissivity 0.2 in a closed shell of 0.2: degrees above it | 117.5 | 117 | +0.4 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces (formula) | settled | 0.6 |
| ok | radiation | Groove 10 mm wide and 25 mm deep in metal of emissivity 0.2: emissivity of its mouth | 0.5635 | 0.6 | -6.1 % | 8 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces (formula) | settled | 0.2 |
| ok | radiation | Groove 10 mm wide and 25 mm deep in metal of emissivity 1.0: emissivity of its mouth | 0.9825 | 1 | -1.7 % | 8 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces (formula) | settled | 0.1 |
| ok | plate_upright | Upright plate 100 mm, 40 K warmer, Ra 3.1e+06: Nusselt number | 22.43 | 22.2 | +1.0 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 4.6 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | 13 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.1 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | 6.06 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.3 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | 3.62 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.6 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | 1.89 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.7 |
| ok | plates_channel | Upright plates 4 mm apart, Ra' 7.9: Nusselt number | 0.293 | 0.3116 | -6.0 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 2.1 |
| ok | plates_channel | Upright plates 8 mm apart, Ra' 126.1: Nusselt number | 1.854 | 1.85 | +0.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 1.3 |
| ok | plates_channel | Upright plates 16 mm apart, Ra' 2017.4: Nusselt number | 4.154 | 3.95 | +5.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 1.0 |
| ok | plate_blown | Air along a plate, Re 3000: Nusselt number | 33.08 | 32.42 | +2.0 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 0.8 |
| ok | plate_blown | Air along a plate, Re 30000: Nusselt number | 102 | 102.5 | -0.5 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 0.9 |
| ok | step_back | Step, Re 800: eddy behind the step ends | 5.433 | 6.1 | -10.9 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 8.0 |
| ok | step_back | Step, Re 800: eddy at the top begins | 4.194 | 4.85 | -13.5 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | step_back | Step, Re 800: eddy at the top ends | 9.796 | 10.48 | -6.5 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | block_in_channel | Heated bar in a channel, Re 800: Nusselt number | 18.48 | 19.12 | -3.3 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled | 6.3 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 3000: Nusselt number | 24.64 | 40.17 | -38.7 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled; the solver's own words: "Settled: the air still moves a little, but the highest temperatures with it by 0.4 degrees at most. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 13.3 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 10000: Nusselt number | 47.82 | 79.01 | -39.5 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | swings; the solver's own words: "Swings widely: the air never comes to rest, but its average and its highest values stay the same. Bar is at 100.6 degrees on average and goes up to 105.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 23.1 |
| ok | heat_sink_blown | Heat sink with 4 fins, air at 3.7 m/s: K/W | 1.692 | 1.48 | +14.3 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 4.2 |
| ok | heat_sink_blown | Heat sink with 4 fins: pressure drop in Pa | 9.027 | 9.3 | -2.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 0.0 |
| ok | heat_sink_blown | Heat sink with 7 fins, air at 3.7 m/s: K/W | 1.091 | 1.04 | +4.9 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 4.2 |
| ok | heat_sink_blown | Heat sink with 7 fins: pressure drop in Pa | 11.11 | 11.2 | -0.8 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 0.0 |
| ok | heat_sink_blown | The same with 7 fins: K/W against the measurement | 1.091 | 1.123 | -2.9 % | 25 % | measured: 8 % above the finer calculation, arXiv 2612.24937 (with 2 mm of plate and paste more; +-5 to 7 %) (original) | settled | 0.0 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: degrees above the room | 22.17 | 20.6 | +7.6 % | 15 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 33.4 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: W given to the air | 18.46 | 18.35 | +0.6 % | 15 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| ok | closed_cabinet | Closed cabinet, 100 W, bare: warmest middle board above the room (K) | 84.23 | 81 | +4.0 % | 25 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | swings; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Board 4 is at 113.6 degrees on average and goes up to 114.8. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Finer cells could still change the highest temperatures by about 29.2 degrees. That is too much to judge Board 1, Board 2, Board 3 and others: use a finer grid." | 63.4 |
| ok | closed_cabinet | Closed cabinet, 100 W, black: warmest middle board above the room (K) | 68.62 | 59 | +16.3 % | 25 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | swings; the solver's own words: "Swings widely: the air never comes to rest, but its average and its highest values stay the same. Board 4 is at 97.9 degrees on average and goes up to 99.4. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Finer cells could still change the highest temperatures by about 37.1 degrees. That is too much to judge Cabinet, Inside of the sheet, Board 1 and others: use a finer grid." | 176.3 |
| ok | closed_cabinet | Closed cabinet: a bare one is warmer than a black one by (K) | 15.61 | 22 | -29.1 % | 30 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | swings; the difference of two results, the worse state of the two: swings | 0.0 |
| ok | fan_and_grille | Fan against a grille: m3/h | 8.668 | 8.668 | -0.0 % | 1 % | hand calculation: fan line = grille loss (Idelchik) (formula) | settled | 0.2 |
| ok | fan_and_grille | Fan against a grille: Pa | 11.94 | 11.94 | +0.0 % | 1 % | the same (formula) | settled | 0.0 |
| ok | fan_and_grille | Slow air through a grille with 2 mm holes: Pa | 0.1086 | 0.1086 | -0.0 % | 1 % | Ishizuka's fit to his measurements, 40 (Re b^2 / (1 - b))^-0.63 (original) | settled | 0.2 |

## Fine

74 rows, 4 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | closed_cabinet | Closed cabinet, 100 W, bare: warmest middle board above the room (K) | 81.98 | 81 | +1.2 % | 25 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | swings; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Board 4 is at 112.0 degrees on average and goes up to 113.2. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Finer cells could still change the highest temperatures by about 7.7 degrees." | 272.1 |
| ok | closed_cabinet | Closed cabinet, 100 W, black: warmest middle board above the room (K) | 66.26 | 59 | +12.3 % | 25 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | swings; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Board 5 is at 96.1 degrees on average and goes up to 97.8. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Finer cells could still change the highest temperatures by about 6.9 degrees." | 282.6 |
| ok | closed_cabinet | Closed cabinet: a bare one is warmer than a black one by (K) | 15.73 | 22 | -28.5 % | 30 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | swings; the difference of two results, the worse state of the two: swings | 0.0 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: degrees above the room | 21.4 | 20.6 | +3.9 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 269.8 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: W given to the air | 18.48 | 18.35 | +0.7 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 125 W: degrees above the room | 77.29 | 71 | +8.9 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 253.9 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 125 W: W given to the air | 96.98 | 97.5 | -0.5 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 0.0 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 5 mm, 25 W: degrees above the room | 42.12 | 34.5 | +22.1 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 225.9 |
| ok | heat_sink_upright | Upright heat sink, fins 5 mm, 25 W: W given to the air | 14.6 | 15.55 | -6.1 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 5 mm, 125 W: degrees above the room | 152.9 | 132 | +15.8 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 313.4 |
| ok | heat_sink_upright | Upright heat sink, fins 5 mm, 125 W: W given to the air | 75.29 | 81.5 | -7.6 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 0.0 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+03: Nusselt number | 1.118 | 1.118 | -0.0 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 104.4 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+04: Nusselt number | 2.245 | 2.243 | +0.1 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 53.1 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+05: Nusselt number | 4.523 | 4.519 | +0.1 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 27.1 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+06: Nusselt number | 8.836 | 8.8 | +0.4 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 8.0 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+05: Nusselt number | 4.341 | 4.337 | +0.1 % | 1.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 80.2 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+06: Nusselt number | 8.668 | 8.641 | +0.3 % | 1.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 80.3 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | 13 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.2 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | 6.06 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.3 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | 3.62 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.5 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | 1.89 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.8 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 24 cells across: speed of the air (mm/s) | 6.183 | 6.165 | +0.3 % | 0.847 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 3.5 |
| ok | plates_channel | Upright plates 3 mm apart, Ra' 2.5: Nusselt number | 0.1002 | 0.1029 | -2.6 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 17.5 |
| ok | plates_channel | Upright plates 4 mm apart, Ra' 7.9: Nusselt number | 0.2917 | 0.3116 | -6.4 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 15.0 |
| ok | plates_channel | Upright plates 6 mm apart, Ra' 39.9: Nusselt number | 1.032 | 1.107 | -6.8 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 12.2 |
| ok | plates_channel | Upright plates 8 mm apart, Ra' 126.1: Nusselt number | 1.851 | 1.85 | +0.0 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 8.0 |
| ok | plates_channel | Upright plates 12 mm apart, Ra' 638.3: Nusselt number | 3.094 | 2.947 | +5.0 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 5.5 |
| ok | plates_channel | Upright plates 16 mm apart, Ra' 2017.4: Nusselt number | 4.117 | 3.95 | +4.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 4.7 |
| ok | plates_channel | Upright plates 24 mm apart, Ra' 10213.1: Nusselt number | 6.005 | 5.93 | +1.3 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 4.4 |
| ok | heat_sink_blown | Heat sink with 4 fins, air at 3.7 m/s: K/W | 1.622 | 1.48 | +9.6 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 54.7 degrees on average and goes up to 55.4. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 107.8 |
| ok | heat_sink_blown | Heat sink with 4 fins: pressure drop in Pa | 9.381 | 9.3 | +0.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 54.7 degrees on average and goes up to 55.4. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| ok | heat_sink_blown | Heat sink with 7 fins, air at 3.7 m/s: K/W | 1.047 | 1.04 | +0.7 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 42.5 degrees on average and goes up to 43.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 106.5 |
| ok | heat_sink_blown | Heat sink with 7 fins: pressure drop in Pa | 11.1 | 11.2 | -0.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 42.5 degrees on average and goes up to 43.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| ok | heat_sink_blown | The same with 7 fins: K/W against the measurement | 1.047 | 1.123 | -6.8 % | 25 % | measured: 8 % above the finer calculation, arXiv 2612.24937 (with 2 mm of plate and paste more; +-5 to 7 %) (original) | swings; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 42.5 degrees on average and goes up to 43.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| ok | step_back | Step, Re 800: eddy behind the step ends | 5.929 | 6.1 | -2.8 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 51.1 |
| ok | step_back | Step, Re 800: eddy at the top begins | 4.689 | 4.85 | -3.3 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | step_back | Step, Re 800: eddy at the top ends | 10.38 | 10.48 | -1.0 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | cavity_lid | Sliding lid, Re 100: largest speed difference on the middle line (part of the lid's speed) | 0.004573 | 0 | 0.0046 (absolute) | 0.012 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 49.7 |
| ok | cavity_lid | Sliding lid, Re 400: largest speed difference on the middle line (part of the lid's speed) | 0.001756 | 0 | 0.0018 (absolute) | 0.012 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 44.2 |
| ok | cavity_lid | Sliding lid, Re 1000: largest speed difference on the middle line (part of the lid's speed) | 0.003392 | 0 | 0.0034 (absolute) | 0.012 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 49.6 |
| ok | channel_slow | Two plates, Re 500: friction times Re | 95.89 | 96 | -0.1 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 3.2 |
| ok | channel_slow | Two plates, walls at one temperature: Nusselt number | 7.545 | 7.541 | +0.0 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_slow | Two plates, even heating: Nusselt number | 8.239 | 8.235 | +0.0 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 3.2 |
| ok | channel_slow | Square duct, Re 500: friction times Re | 57.34 | 56.91 | +0.7 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 40.0 |
| ok | channel_slow | Square duct, walls at one temperature: Nusselt number | 2.99 | 2.976 | +0.5 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 10000: friction factor | 0.03627 | 0.0292 | +24.2 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.2 |
| ok | channel_fast | Two plates, Re 10000: Nusselt number | 32.21 | 30.03 | +7.3 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 30000: friction factor | 0.02539 | 0.02219 | +14.4 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.0 |
| ok | channel_fast | Two plates, Re 30000: Nusselt number | 74.13 | 70.82 | +4.7 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 100000: friction factor | 0.01915 | 0.01642 | +16.6 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.6 |
| ok | channel_fast | Two plates, Re 100000: Nusselt number | 191.7 | 180.2 | +6.4 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Square duct, Re 10000: friction factor | 0.02723 | 0.03148 | -13.5 % | 20 % | Petukhov (1970) on the hydraulic diameter (formula) | settled | 3.9 |
| ok | channel_fast | Square duct, Re 10000: Nusselt number | 23.46 | 30.03 | -21.9 % | 25 % | Gnielinski (1976) (formula) | settled | 0.0 |
| ok | block_in_channel | Heated bar in a channel, Re 800: Nusselt number | 18.05 | 19.12 | -5.6 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled | 15.0 |
| ok | block_in_channel | Heated bar in a channel, Re 1500: Nusselt number | 21.01 | 27.22 | -22.8 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled | 25.7 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 3000: Nusselt number | 21.32 | 40.17 | -46.9 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | swings; the solver's own words: "Swings widely: the air never comes to rest, but its average and its highest values stay the same. Bar is at 194.1 degrees on average and goes up to 197.1. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 44.3 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 6000: Nusselt number | 41.97 | 59.3 | -29.2 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | swings; the solver's own words: "Swings widely: the air never comes to rest, but its average and its highest values stay the same. Bar is at 111.4 degrees on average and goes up to 118.2. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 57.3 |
| ok | block_in_channel | Heated bar in a channel, Re 13000: Nusselt number | 79.1 | 91.56 | -13.6 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | swings; the solver's own words: "Swings widely: the air never comes to rest, but its average and its highest values stay the same. Bar is at 70.7 degrees on average and goes up to 72.3. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 66.4 |
| ok | plate_upright | Upright plate 100 mm, 10 K warmer, Ra 9.7e+05: Nusselt number | 16.3 | 16.8 | -3.0 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 20.6 |
| ok | plate_upright | Upright plate 100 mm, 40 K warmer, Ra 3.1e+06: Nusselt number | 22.2 | 22.2 | -0.0 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 16.5 |
| ok | plate_upright | Upright plate 100 mm, 80 K warmer, Ra 4.6e+06: Nusselt number | 25.19 | 24.49 | +2.9 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 16.0 |
| ok | plate_blown | Air along a plate, Re 3000: Nusselt number | 32.8 | 32.42 | +1.2 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 1.9 |
| ok | plate_blown | Air along a plate, Re 30000: Nusselt number | 101.9 | 102.5 | -0.6 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 2.1 |
| ok | wall_only | Layered wall with an air film: W through it | 0.09972 | 0.09972 | +0.0 % | 0.1 % | resistances in a row (formula) | settled | 0.2 |
| ok | radiation | Cube in a room, radiation alone: degrees above it | 94.98 | 94.98 | +0.0 % | 1 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: e s A (T^4 - T0^4) (formula) | settled | 0.8 |
| ok | radiation | Two black squares face to face, the heated one: degrees above the room | 64.77 | 64.73 | +0.1 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 1.6 |
| ok | radiation | Two black squares face to face, the other: degrees above the room | 16.75 | 16.73 | +0.1 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares (formula) | settled | 0.0 |
| ok | radiation | Cube of emissivity 0.9 in a closed shell of 0.09: degrees above it | 73.5 | 72.71 | +1.1 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces (formula) | settled | 2.6 |
| ok | radiation | Cube of emissivity 0.2 in a closed shell of 0.2: degrees above it | 117.4 | 117 | +0.3 % | 2 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces (formula) | settled | 1.6 |
| ok | radiation | Groove 10 mm wide and 25 mm deep in metal of emissivity 0.2: emissivity of its mouth | 0.5635 | 0.6 | -6.1 % | 8 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces (formula) | settled | 0.2 |
| ok | radiation | Groove 10 mm wide and 25 mm deep in metal of emissivity 1.0: emissivity of its mouth | 0.9825 | 1 | -1.7 % | 8 % | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces (formula) | settled | 0.1 |
| ok | fan_and_grille | Fan against a grille: m3/h | 8.668 | 8.668 | +0.0 % | 1 % | hand calculation: fan line = grille loss (Idelchik) (formula) | settled | 1.0 |
| ok | fan_and_grille | Fan against a grille: Pa | 11.94 | 11.94 | -0.0 % | 1 % | the same (formula) | settled | 0.0 |
| ok | fan_and_grille | Slow air through a grille with 2 mm holes: Pa | 0.1086 | 0.1086 | +0.0 % | 1 % | Ishizuka's fit to his measurements, 40 (Re b^2 / (1 - b))^-0.63 (original) | settled | 0.9 |

## Totals as printed

- quick: cavity_lid: 11.8 s
- quick: cavity_warm: 9.3 s
- quick: cube_warm: 7.1 s
- quick: channel_slow: 3.6 s
- quick: channel_fast: 3.8 s
- quick: wall_only: 0.2 s
- quick: radiation: 2.5 s
- quick: plate_upright: 4.5 s
- quick: gap_narrow: 1.8 s
- quick: plates_channel: 4.3 s
- quick: plate_blown: 1.7 s
- quick: step_back: 8.0 s
- quick: block_in_channel: 42.7 s
- quick: heat_sink_blown: 8.3 s
- quick: heat_sink_upright: 33.4 s
- quick: closed_cabinet: 239.7 s
- quick: fan_and_grille: 0.4 s
- quick: 57 of 59 within their tolerance, 383 s
- fine-closed_cabinet: closed_cabinet: 554.7 s
- fine-closed_cabinet: 3 of 3 within their tolerance, 555 s
- fine-heat_sink_upright: heat_sink_upright: 1063.0 s
- fine-heat_sink_upright: 6 of 8 within their tolerance, 1063 s
- fine-cavity_warm: cavity_warm: 192.6 s
- fine-cavity_warm: 4 of 4 within their tolerance, 193 s
- fine-cube_warm: cube_warm: 160.5 s
- fine-cube_warm: 2 of 2 within their tolerance, 160 s
- fine-gaps: gap_narrow: 5.3 s
- fine-gaps: plates_channel: 67.3 s
- fine-gaps: 12 of 12 within their tolerance, 73 s
- fine-heat_sink_blown: heat_sink_blown: 214.3 s
- fine-heat_sink_blown: 5 of 5 within their tolerance, 214 s
- fine-step_back: step_back: 51.1 s
- fine-step_back: 3 of 3 within their tolerance, 51 s
- fine-cavity_lid: cavity_lid: 143.5 s
- fine-cavity_lid: 3 of 3 within their tolerance, 144 s
- fine-channels: channel_slow: 46.4 s
- fine-channels: channel_fast: 7.6 s
- fine-channels: 13 of 13 within their tolerance, 54 s
- fine-block_in_channel: block_in_channel: 208.7 s
- fine-block_in_channel: 3 of 5 within their tolerance, 209 s
- fine-plates: plate_upright: 53.1 s
- fine-plates: plate_blown: 4.0 s
- fine-plates: 5 of 5 within their tolerance, 57 s
- fine-small: wall_only: 0.2 s
- fine-small: radiation: 6.9 s
- fine-small: fan_and_grille: 1.9 s
- fine-small: 11 of 11 within their tolerance, 9 s
