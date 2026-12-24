# Air solver: benchmark record

**OUT OF DATE: see air-5.md.** First run, on an early solver; kept for comparison.

Commit benchmarked: `4d56ac83beeddc08246fe1cf2dfd75808e6a9a52` (`air_benchmarks.py`).
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB. Four jobs at a time, each pinned to one core (`taskset`), OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, 2 hours per job at most. Load averages are in the job table.

The script's own `main()` was started through a small wrapper outside the repository, which only writes down each row and the solver's progress as they come, so that a job that is stopped keeps its finished rows. Solver, cases and tolerances are untouched. Numbers are as the script prints them. "Seconds" is the time since the row before it: rows read from the same calculation show about 0. "Absolute": the published value is 0, so the difference is not a percentage. "Settled" is the flag the script judges by (`Result.steady`); where the solver's closing sentence (`Result.words`, which the script does not print) says something else than plainly settled, it is quoted behind it. The two can contradict each other.

Checked: the square duct rows of channel_slow (friction -0, Nusselt number 77.84) come out the same when the plain script is run without the wrapper. During that check the job fine-cube_warm was paused for 20 s (22:18:43 to 22:19:03 UTC), so that its seconds are 20 too many.

Jobs:

| Job | State | Started | Ended | Seconds | Load at start (1, 5, 15 min) | Load at end |
|---|---|---|---|---|---|---|
| quick | finished | 2026-12-23T22:17:14Z | 2026-12-23T22:20:45Z | 211.7 | 0.06 0.10 0.04 | 3.96 2.16 0.89 |
| fine-cavity_warm | finished | 2026-12-23T22:17:14Z | 2026-12-23T22:22:08Z | 294.2 | 0.06 0.10 0.04 | 4.11 2.65 1.17 |
| fine-cube_warm | finished | 2026-12-23T22:17:14Z | 2026-12-23T22:21:32Z | 258.5 | 0.06 0.10 0.04 | 4.20 2.48 1.06 |
| fine-gaps | finished | 2026-12-23T22:17:14Z | 2026-12-23T22:19:10Z | 116.7 | 0.06 0.10 0.04 | 3.61 1.44 0.54 |
| fine-heat_sink_upright | finished | 2026-12-23T22:19:10Z | 2026-12-23T22:45:18Z | 1568.2 | 3.61 1.44 0.54 | 3.99 2.87 2.09 |
| fine-heat_sink_blown | finished | 2026-12-23T22:20:45Z | 2026-12-23T22:25:07Z | 261.6 | 3.96 2.16 0.89 | 4.01 3.28 1.68 |
| fine-step_back | finished | 2026-12-23T22:21:32Z | 2026-12-23T22:22:02Z | 30.0 | 4.20 2.48 1.06 | 4.12 2.62 1.15 |
| fine-cavity_lid | finished | 2026-12-23T22:22:02Z | 2026-12-23T22:25:33Z | 211.0 | 4.12 2.62 1.15 | 4.00 3.33 1.74 |
| fine-channels | finished | 2026-12-23T22:22:08Z | 2026-12-23T22:24:35Z | 147.0 | 4.11 2.65 1.17 | 4.01 3.20 1.60 |
| fine-block_in_channel | finished | 2026-12-23T22:24:35Z | 2026-12-23T22:28:17Z | 223.0 | 4.01 3.20 1.60 | 3.23 3.32 2.01 |
| fine-plates | finished | 2026-12-23T22:25:07Z | 2026-12-23T22:26:29Z | 82.8 | 4.01 3.28 1.68 | 4.00 3.45 1.88 |
| fine-small | finished | 2026-12-23T22:25:33Z | 2026-12-23T22:25:35Z | 2.3 | 4.00 3.33 1.74 | 4.00 3.35 1.76 |
| fine-closed_cabinet | finished | 2026-12-23T22:25:35Z | 2026-12-23T22:28:30Z | 175.2 | 4.00 3.35 1.76 | 2.87 3.24 2.01 |

## Quick set

48 rows so far, 8 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | cavity_lid | Sliding lid, Re 100: largest speed difference on the middle line (part of the lid's speed) | 0.003445 | 0 | 0.0034 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 5.2 |
| ok | cavity_lid | Sliding lid, Re 400: largest speed difference on the middle line (part of the lid's speed) | 0.008173 | 0 | 0.0082 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 4.9 |
| ok | cavity_lid | Sliding lid, Re 1000: largest speed difference on the middle line (part of the lid's speed) | 0.01466 | 0 | 0.0147 (absolute) | 0.025 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 7.0 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+03: Nusselt number | 1.118 | 1.118 | -0.0 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 6.8 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+04: Nusselt number | 2.244 | 2.243 | +0.1 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 3.6 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+05: Nusselt number | 4.53 | 4.519 | +0.2 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 2.3 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+06: Nusselt number | 8.845 | 8.8 | +0.5 % | 2.5 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does." | 5.6 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+05: Nusselt number | 4.358 | 4.337 | +0.5 % | 3.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 4.0 |
| **MISS** | cube_warm | Warm and cold side, cube, Ra 1e+06: Nusselt number | 8.119 | 8.641 | -6.0 % | 3.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does." | 14.2 |
| ok | channel_slow | Two plates, Re 500: friction times Re | 95.26 | 96 | -0.8 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 1.3 |
| ok | channel_slow | Two plates, walls at one temperature: Nusselt number | 7.545 | 7.541 | +0.1 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_slow | Two plates, even heating: Nusselt number | 8.258 | 8.235 | +0.3 % | 2 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 1.2 |
| **MISS** | channel_slow | Square duct, Re 500: friction times Re | -0 | 56.91 | -100.0 % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled; the solver's own words: "Not settled: 200 % of the heat is unaccounted for. Do not rely on the numbers." | 21.3 |
| **MISS** | channel_slow | Square duct, walls at one temperature: Nusselt number | 77.84 | 2.976 | +2515.7 % | 2 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled; the solver's own words: "Not settled: 200 % of the heat is unaccounted for. Do not rely on the numbers." | 0.0 |
| ok | channel_fast | Two plates, Re 10000: friction factor | 0.03457 | 0.0292 | +18.4 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.3 |
| ok | channel_fast | Two plates, Re 10000: Nusselt number | 32.81 | 30.03 | +9.3 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 30000: friction factor | 0.02499 | 0.02219 | +12.6 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.1 |
| ok | channel_fast | Two plates, Re 30000: Nusselt number | 75.68 | 70.82 | +6.9 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 100000: friction factor | 0.01905 | 0.01642 | +16.0 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.3 |
| ok | channel_fast | Two plates, Re 100000: Nusselt number | 193.2 | 180.2 | +7.2 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| **MISS** | channel_fast | Square duct, Re 10000: friction factor | -0 | 0.03148 | -100.0 % | 20 % | Petukhov (1970) on the hydraulic diameter (formula) | settled; the solver's own words: "Not settled: 61 % of the heat is unaccounted for. Do not rely on the numbers. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down." | 8.6 |
| ok | channel_fast | Square duct, Re 10000: Nusselt number | 26.2 | 30.03 | -12.7 % | 25 % | Gnielinski (1976) (formula) | settled; the solver's own words: "Not settled: 61 % of the heat is unaccounted for. Do not rely on the numbers. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down." | 0.0 |
| ok | wall_only | Layered wall with an air film: W through it | 0.09972 | 0.09972 | +0.0 % | 0.1 % | resistances in a row (formula) | settled | 0.3 |
| ok | plate_upright | Upright plate 100 mm, 40 K warmer, Ra 3.1e+06: Nusselt number | 22.2 | 22.2 | -0.0 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 7.6 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | 13 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.2 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | 6.06 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.5 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | 3.62 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.5 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | 1.89 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 1.1 |
| ok | plates_channel | Upright plates 4 mm apart, Ra' 7.9: Nusselt number | 0.293 | 0.3116 | -6.0 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 3.0 |
| ok | plates_channel | Upright plates 8 mm apart, Ra' 126.1: Nusselt number | 1.853 | 1.85 | +0.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 2.0 |
| ok | plates_channel | Upright plates 16 mm apart, Ra' 2017.4: Nusselt number | 4.152 | 3.95 | +5.1 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 1.8 |
| ok | plate_blown | Air along a plate, Re 3000: Nusselt number | 32.97 | 32.42 | +1.7 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 1.4 |
| ok | plate_blown | Air along a plate, Re 30000: Nusselt number | 101.7 | 102.5 | -0.8 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 1.6 |
| **MISS** | step_back | Step, Re 800: eddy behind the step ends | 4.969 | 6.1 | -18.5 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 6.3 |
| **MISS** | step_back | Step, Re 800: eddy at the top begins | 3.785 | 4.85 | -22.0 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | step_back | Step, Re 800: eddy at the top ends | 9.459 | 10.48 | -9.7 % | 15 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | block_in_channel | Heated bar in a channel, Re 800: Nusselt number | 18.48 | 19.12 | -3.4 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled | 9.7 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 3000: Nusselt number | 24.64 | 40.17 | -38.7 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled; the solver's own words: "Settled: the air still moves a little, but the highest temperatures with it by 0.9 degrees at most. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 21.0 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 10000: Nusselt number | 47.73 | 79.01 | -39.6 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | NOT SETTLED; the solver's own words: "Not settled: the numbers were still moving when the calculation ended. Do not rely on them. Bar went up and down between 97.0 and 105.2 degrees. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 31.1 |
| ok | heat_sink_blown | Heat sink with 4 fins, air at 3.7 m/s: K/W | 1.692 | 1.48 | +14.3 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 7.6 |
| ok | heat_sink_blown | Heat sink with 4 fins: pressure drop in Pa | 9.027 | 9.3 | -2.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 0.0 |
| ok | heat_sink_blown | Heat sink with 7 fins, air at 3.7 m/s: K/W | 1.091 | 1.04 | +4.9 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 4.7 |
| ok | heat_sink_blown | Heat sink with 7 fins: pressure drop in Pa | 11.11 | 11.2 | -0.8 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | settled | 0.0 |
| ok | heat_sink_blown | The same with 7 fins: K/W against the measurement | 1.091 | 1.123 | -2.9 % | 25 % | measured: 8 % above the finer calculation, arXiv 2612.24937 (with 2 mm of plate and paste more; +-5 to 7 %) (original) | settled | 0.0 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: degrees above the room | 23.66 | 20.6 | +14.9 % | 15 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 20.5 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: W given to the air | 19.7 | 18.35 | +7.3 % | 15 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| ok | fan_and_grille | Fan against a grille: m3/h | 8.668 | 8.668 | -0.0 % | 1 % | hand calculation: fan line = grille loss (Idelchik) (formula) | settled | 0.3 |
| ok | fan_and_grille | Fan against a grille: Pa | 11.94 | 11.94 | +0.0 % | 1 % | the same (formula) | settled | 0.0 |

## Fine

65 rows so far, 14 marked MISS.

| | Benchmark | What | Ours | Published | Difference | Tolerance | Source (how read) | Settled | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| ok | cavity_warm | Warm and cold side, square, Ra 1e+03: Nusselt number | 1.118 | 1.118 | -0.0 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 150.6 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+04: Nusselt number | 2.245 | 2.243 | +0.1 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 79.0 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+05: Nusselt number | 4.523 | 4.519 | +0.1 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 46.8 |
| ok | cavity_warm | Warm and cold side, square, Ra 1e+06: Nusselt number | 8.837 | 8.8 | +0.4 % | 1 % | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 (copied) | settled | 17.0 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+05: Nusselt number | 4.341 | 4.337 | +0.1 % | 1.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | settled | 130.4 |
| ok | cube_warm | Warm and cold side, cube, Ra 1e+06: Nusselt number | 8.566 | 8.641 | -0.9 % | 1.5 % | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) (copied) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does." | 127.3 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | 13 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.3 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | 6.06 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.3 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | 3.62 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 0.8 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | 1.89 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 1.2 |
| ok | gap_narrow | Gap of 1 mm between warm plates, 24 cells across: speed of the air (mm/s) | 6.183 | 6.165 | +0.3 % | 0.847 % | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) (formula) | settled | 3.3 |
| ok | plates_channel | Upright plates 3 mm apart, Ra' 2.5: Nusselt number | 0.1002 | 0.1029 | -2.6 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 27.3 |
| ok | plates_channel | Upright plates 4 mm apart, Ra' 7.9: Nusselt number | 0.2917 | 0.3116 | -6.4 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 28.4 |
| ok | plates_channel | Upright plates 6 mm apart, Ra' 39.9: Nusselt number | 1.031 | 1.107 | -6.8 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 17.8 |
| ok | plates_channel | Upright plates 8 mm apart, Ra' 126.1: Nusselt number | 1.85 | 1.85 | -0.0 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 13.0 |
| ok | plates_channel | Upright plates 12 mm apart, Ra' 638.3: Nusselt number | 3.093 | 2.947 | +4.9 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 8.5 |
| ok | plates_channel | Upright plates 16 mm apart, Ra' 2017.4: Nusselt number | 4.115 | 3.95 | +4.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 7.3 |
| ok | plates_channel | Upright plates 24 mm apart, Ra' 10213.1: Nusselt number | 6.002 | 5.93 | +1.2 % | 15 % | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 (formula) | settled | 7.7 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: degrees above the room | 23.4 | 20.6 | +13.6 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 360.4 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 25 W: W given to the air | 19.67 | 18.35 | +7.2 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 25 mm, 125 W: degrees above the room | 83.46 | 71 | +17.5 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 399.7 |
| ok | heat_sink_upright | Upright heat sink, fins 25 mm, 125 W: W given to the air | 103 | 97.5 | +5.7 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 0.0 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 5 mm, 25 W: degrees above the room | 44.54 | 34.5 | +29.1 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 386.4 |
| ok | heat_sink_upright | Upright heat sink, fins 5 mm, 25 W: W given to the air | 15.06 | 15.55 | -3.1 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart (original) | settled | 0.0 |
| **MISS** | heat_sink_upright | Upright heat sink, fins 5 mm, 125 W: degrees above the room | 162.8 | 132 | +23.3 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 419.8 |
| ok | heat_sink_upright | Upright heat sink, fins 5 mm, 125 W: W given to the air | 78.22 | 81.5 | -4.0 % | 10 % | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart (original) | settled | 0.0 |
| ok | heat_sink_blown | Heat sink with 4 fins, air at 3.7 m/s: K/W | 1.622 | 1.48 | +9.6 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 54.7 degrees on average and goes up to 55.4. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 136.0 |
| ok | heat_sink_blown | Heat sink with 4 fins: pressure drop in Pa | 9.382 | 9.3 | +0.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 54.7 degrees on average and goes up to 55.4. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| ok | heat_sink_blown | Heat sink with 7 fins, air at 3.7 m/s: K/W | 1.047 | 1.04 | +0.7 % | 25 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 42.5 degrees on average and goes up to 43.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 125.4 |
| ok | heat_sink_blown | Heat sink with 7 fins: pressure drop in Pa | 11.1 | 11.2 | -0.9 % | 40 % | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 42.5 degrees on average and goes up to 43.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| ok | heat_sink_blown | The same with 7 fins: K/W against the measurement | 1.047 | 1.123 | -6.8 % | 25 % | measured: 8 % above the finer calculation, arXiv 2612.24937 (with 2 mm of plate and paste more; +-5 to 7 %) (original) | swings a little; the solver's own words: "Swings a little: the air never comes to rest, but its average does. Floor is at 42.5 degrees on average and goes up to 43.1. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 0.0 |
| **MISS** | step_back | Step, Re 800: eddy behind the step ends | 5.247 | 6.1 | -14.0 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 29.7 |
| **MISS** | step_back | Step, Re 800: eddy at the top begins | 4.061 | 4.85 | -16.3 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | step_back | Step, Re 800: eddy at the top ends | 10.16 | 10.48 | -3.1 % | 5 % | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) (copied) | settled | 0.0 |
| ok | cavity_lid | Sliding lid, Re 100: largest speed difference on the middle line (part of the lid's speed) | 0.004573 | 0 | 0.0046 (absolute) | 0.012 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 74.3 |
| ok | cavity_lid | Sliding lid, Re 400: largest speed difference on the middle line (part of the lid's speed) | 0.001756 | 0 | 0.0018 (absolute) | 0.012 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 62.1 |
| ok | cavity_lid | Sliding lid, Re 1000: largest speed difference on the middle line (part of the lid's speed) | 0.003392 | 0 | 0.0034 (absolute) | 0.012 (absolute) | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I (copied) | settled | 74.3 |
| ok | channel_slow | Two plates, Re 500: friction times Re | 95.89 | 96 | -0.1 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 5.3 |
| ok | channel_slow | Two plates, walls at one temperature: Nusselt number | 7.545 | 7.541 | +0.0 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 0.0 |
| ok | channel_slow | Two plates, even heating: Nusselt number | 8.239 | 8.235 | +0.0 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | settled | 6.0 |
| **MISS** | channel_slow | Square duct, Re 500: friction times Re | -0 | 56.91 | -100.0 % | 1 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | swings a little; the solver's own words: "Not settled: 200 % of the heat is unaccounted for. Do not rely on the numbers." | 109.7 |
| **MISS** | channel_slow | Square duct, walls at one temperature: Nusselt number | nan | 2.976 | +nan % | 1.5 % | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 (formula) | swings a little; the solver's own words: "Not settled: 200 % of the heat is unaccounted for. Do not rely on the numbers." | 0.0 |
| ok | channel_fast | Two plates, Re 10000: friction factor | 0.03627 | 0.0292 | +24.2 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 2.0 |
| ok | channel_fast | Two plates, Re 10000: Nusselt number | 32.21 | 30.03 | +7.3 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 30000: friction factor | 0.02539 | 0.02219 | +14.4 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 1.9 |
| ok | channel_fast | Two plates, Re 30000: Nusselt number | 74.13 | 70.82 | +4.7 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| ok | channel_fast | Two plates, Re 100000: friction factor | 0.01915 | 0.01642 | +16.6 % | 28 % | Dean, J. Fluids Eng. 100 (1978) 215 (formula) | settled | 2.7 |
| ok | channel_fast | Two plates, Re 100000: Nusselt number | 191.7 | 180.2 | +6.4 % | 20 % | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction (formula) | settled | 0.0 |
| **MISS** | channel_fast | Square duct, Re 10000: friction factor | -0 | 0.03148 | -100.0 % | 20 % | Petukhov (1970) on the hydraulic diameter (formula) | settled; the solver's own words: "Not settled: 64 % of the heat is unaccounted for. Do not rely on the numbers. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down." | 19.1 |
| ok | channel_fast | Square duct, Re 10000: Nusselt number | 25.53 | 30.03 | -15.0 % | 25 % | Gnielinski (1976) (formula) | settled; the solver's own words: "Not settled: 64 % of the heat is unaccounted for. Do not rely on the numbers. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down." | 0.0 |
| ok | block_in_channel | Heated bar in a channel, Re 800: Nusselt number | 18.05 | 19.12 | -5.6 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled | 26.5 |
| ok | block_in_channel | Heated bar in a channel, Re 1500: Nusselt number | 20.9 | 27.22 | -23.2 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | settled; the solver's own words: "Settled: the air still moves a little, but the highest temperatures with it by 0.8 degrees at most. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 38.0 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 3000: Nusselt number | 22.24 | 40.17 | -44.6 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | NOT SETTLED; the solver's own words: "Not settled: the numbers were still moving when the calculation ended. Do not rely on them. Bar went up and down between 180.3 and 192.2 degrees. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 49.7 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 6000: Nusselt number | 42.84 | 59.3 | -27.8 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | NOT SETTLED; the solver's own words: "Not settled: the numbers were still moving when the calculation ended. Do not rely on them. Bar went up and down between 100.7 and 119.8 degrees. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 57.6 |
| **MISS** | block_in_channel | Heated bar in a channel, Re 13000: Nusselt number | 79.05 | 91.56 | -13.7 % | 25 % | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) (original) | NOT SETTLED; the solver's own words: "Not settled: the numbers were still moving when the calculation ended. Do not rely on them. Bar went up and down between 68.4 and 72.3 degrees. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down. Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured heated bar warmed up to about 45 % less." | 50.2 |
| ok | plate_upright | Upright plate 100 mm, 10 K warmer, Ra 9.7e+05: Nusselt number | 16.19 | 16.8 | -3.6 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 26.1 |
| ok | plate_upright | Upright plate 100 mm, 40 K warmer, Ra 3.1e+06: Nusselt number | 22 | 22.2 | -0.9 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 26.3 |
| ok | plate_upright | Upright plate 100 mm, 80 K warmer, Ra 4.6e+06: Nusselt number | 24.93 | 24.49 | +1.8 % | 10 % | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 (formula) | settled | 24.3 |
| ok | plate_blown | Air along a plate, Re 3000: Nusselt number | 32.75 | 32.42 | +1.0 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 2.2 |
| ok | plate_blown | Air along a plate, Re 30000: Nusselt number | 101.7 | 102.5 | -0.8 % | 3 % | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 (formula) | settled | 2.3 |
| ok | wall_only | Layered wall with an air film: W through it | 0.09972 | 0.09972 | +0.0 % | 0.1 % | resistances in a row (formula) | settled | 0.3 |
| ok | fan_and_grille | Fan against a grille: m3/h | 8.668 | 8.668 | +0.0 % | 1 % | hand calculation: fan line = grille loss (Idelchik) (formula) | settled | 1.7 |
| ok | fan_and_grille | Fan against a grille: Pa | 11.94 | 11.94 | -0.0 % | 1 % | the same (formula) | settled | 0.0 |
| **MISS** | closed_cabinet | Closed cabinet, 100 W, bare: warmest middle board above the room (K) | 20.65 | 81 | -74.5 % | 25 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | settled | 87.3 |
| **MISS** | closed_cabinet | Closed cabinet, 100 W, black: warmest middle board above the room (K) | 20.64 | 59 | -65.0 % | 25 % | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) (original) | settled | 86.4 |

## Totals as printed

- quick: cavity_lid: 17.1 s
- quick: cavity_warm: 18.2 s
- quick: cube_warm: 18.3 s
- quick: channel_slow: 23.8 s
- quick: channel_fast: 12.2 s
- quick: wall_only: 0.3 s
- quick: plate_upright: 7.6 s
- quick: gap_narrow: 2.3 s
- quick: plates_channel: 6.8 s
- quick: plate_blown: 2.9 s
- quick: step_back: 6.3 s
- quick: block_in_channel: 61.8 s
- quick: heat_sink_blown: 12.3 s
- quick: heat_sink_upright: 20.5 s
- quick: closed_cabinet: 0.0 s
- quick: fan_and_grille: 0.3 s
- quick: 40 of 48 within their tolerance, 211 s
- fine-cavity_warm: cavity_warm: 293.4 s
- fine-cavity_warm: 4 of 4 within their tolerance, 293 s
- fine-cube_warm: cube_warm: 257.7 s
- fine-cube_warm: 2 of 2 within their tolerance, 258 s
- fine-gaps: gap_narrow: 5.9 s
- fine-gaps: plates_channel: 110.1 s
- fine-gaps: 12 of 12 within their tolerance, 116 s
- fine-heat_sink_upright: heat_sink_upright: 1566.3 s
- fine-heat_sink_upright: 4 of 8 within their tolerance, 1566 s
- fine-heat_sink_blown: heat_sink_blown: 261.4 s
- fine-heat_sink_blown: 5 of 5 within their tolerance, 261 s
- fine-step_back: step_back: 29.7 s
- fine-step_back: 1 of 3 within their tolerance, 30 s
- fine-cavity_lid: cavity_lid: 210.7 s
- fine-cavity_lid: 3 of 3 within their tolerance, 211 s
- fine-channels: channel_slow: 121.0 s
- fine-channels: channel_fast: 25.8 s
- fine-channels: 10 of 13 within their tolerance, 147 s
- fine-block_in_channel: block_in_channel: 222.0 s
- fine-block_in_channel: 2 of 5 within their tolerance, 222 s
- fine-plates: plate_upright: 76.7 s
- fine-plates: plate_blown: 4.5 s
- fine-plates: 5 of 5 within their tolerance, 81 s
- fine-small: wall_only: 0.3 s
- fine-small: fan_and_grille: 1.7 s
- fine-small: 3 of 3 within their tolerance, 2 s
- fine-closed_cabinet: closed_cabinet: 173.7 s
- fine-closed_cabinet: 0 of 2 within their tolerance, 174 s
