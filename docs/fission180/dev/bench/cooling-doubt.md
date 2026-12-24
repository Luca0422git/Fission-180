# Is the doubt that a cooling study states wide enough?

Commit: `d46fee07fe54eeb9080b0af417b38a753306f1c7` (`next/gen-e`), `Fission180Tests/headless/cooling_check.py` in FreeCAD 1.1.4 without a window, `COOLING_ONLY` one case, `COOLING_CELLS` the grid, a FreeCAD of its own for each run.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; four runs at a time, each pinned to one core, OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1. Nothing in the code was changed; a small wrapper outside the repository writes down what each solve returned and allows a solve 40 minutes (the check's own limit is 25).

The doubt is the number the chip itself carries (`unsure`), which is what the program compares with its limit. The sentence "The temperatures may be off by about ..." gives the largest doubt of all parts, so it can be larger. Temperatures in degrees C, the chip's hottest place; differences in K. Where the air swings, that is the average over the swing.

## Outside the doubt

- **grilles, 23040 cells: the chip is 2.80 K above the finest grid's, the doubt says 1.60 K: outside the doubt, shown too hot, the safe side.**
- **fan, 31552 cells: the chip is 5.06 K above the finest grid's, the doubt says 4.37 K: outside the doubt, shown too hot, the safe side.**
- **fan, 57600 cells: the chip is 5.22 K above the finest grid's, the doubt says 4.39 K: outside the doubt, shown too hot, the safe side.**

## Distance to the finest grid

| Case | Cells | Chip | Finest grid's chip | Distance | Stated doubt | | Direction | Not judged |
|---|---|---|---|---|---|---|---|---|
| closed | 23040 | 98.81 | 97.38 (497904 cells) | +1.43 | 2.99 | inside | shown too hot, the safe side | no |
| closed | 55440 | 97.91 | 97.38 (497904 cells) | +0.53 | 3.28 | inside | shown too hot, the safe side | no |
| closed | 198000 | 97.57 | 97.38 (497904 cells) | +0.19 | 3.41 | inside | shown too hot, the safe side | no |
| grilles | 23040 | 91.18 | 88.38 (481600 cells) | +2.80 | 1.60 | **OUTSIDE** | shown too hot, the safe side | no |
| grilles | 58480 | 88.54 | 88.38 (481600 cells) | +0.16 | 3.38 | inside | shown too hot, the safe side | no |
| grilles | 198000 | 88.49 | 88.38 (481600 cells) | +0.11 | 3.41 | inside | shown too hot, the safe side | no |
| vents | 28672 | 95.88 | 95.02 (498560 cells) | +0.87 | 10.15 | inside | shown too hot, the safe side | no |
| vents | 55860 | 95.27 | 95.02 (498560 cells) | +0.26 | 3.00 | inside | shown too hot, the safe side | no |
| vents | 190588 | 95.09 | 95.02 (498560 cells) | +0.07 | 2.54 | inside | shown too hot, the safe side | no |
| fan | 31552 | 68.71 | 63.66 (497280 cells) | +5.06 | 4.37 | **OUTSIDE** | shown too hot, the safe side | no |
| fan | 57600 | 68.87 | 63.66 (497280 cells) | +5.22 | 4.39 | **OUTSIDE** | shown too hot, the safe side | no |
| fan | 198400 | 64.65 | 63.66 (497280 cells) | +1.00 | 3.97 | inside | shown too hot, the safe side | no |

The finest grid is not the truth either: it carries a doubt of its own. closed: 2.80 K at 497904 cells; grilles: 1.45 K at 481600 cells; vents: 2.45 K at 498560 cells; fan: 3.87 K at 497280 cells.

## Every run

| Case | Asked for | Real cells | Seconds (the solve) | State | Chip | Its doubt | What the result says | Shown for the chip | The case's own check |
|---|---|---|---|---|---|---|---|---|---|
| closed | 12000 | 23040 | 22 | settled | 98.81 | 2.99 | The temperatures may be off by about 3 °C because of the grid. | Too hot | ok |
| closed | 60000 | 55440 | 20 | settled | 97.91 | 3.28 | The temperatures may be off by about 4.1 °C because of the grid. | Too hot | ok |
| closed | 200000 | 198000 | 42 | settled | 97.57 | 3.41 | The temperatures may be off by about 5 °C because of the grid. | Too hot | ok |
| closed | 500000 | 497904 | 93 | settled | 97.38 | 2.80 | The temperatures may be off by about 2.8 °C because of the grid. | Too hot | ok |
| grilles | 12000 | 23040 | 30 | settled | 91.18 | 1.60 | The temperatures may be off by about 1.6 °C because of the grid. | Too hot | ok |
| grilles | 60000 | 58480 | 51 | settled | 88.54 | 3.38 | The temperatures may be off by about 3.4 °C because of the grid. | Too hot | ok |
| grilles | 200000 | 198000 | 110 | settled | 88.49 | 3.41 | The temperatures may be off by about 3.4 °C because of the grid. | Too hot | ok |
| grilles | 500000 | 481600 | 188 | settled | 88.38 | 1.45 | The temperatures may be off by about 2.2 °C because of the grid. | Too hot | ok |
| vents | 12000 | 28672 | 22 | settled | 95.88 | 10.15 | The temperatures may be off by about 10 °C because of the grid. | Too hot | ok |
| vents | 60000 | 55860 | 22 | settled | 95.27 | 3.00 | The temperatures may be off by about 3 °C because of the grid. | Too hot | ok |
| vents | 200000 | 190588 | 53 | settled | 95.09 | 2.54 | The temperatures may be off by about 2.5 °C because of the grid. | Too hot | ok |
| vents | 500000 | 498560 | 122 | settled | 95.02 | 2.45 | The temperatures may be off by about 2.5 °C because of the grid. | Too hot | ok |
| fan | 12000 | 31552 | 57 | settled | 68.71 | 4.37 | The temperatures may be off by about 4.4 °C because of the grid. | Close to its limit | ok |
| fan | 60000 | 57600 | 73 | settled | 68.87 | 4.39 | The temperatures may be off by about 4.4 °C because of the grid. | Close to its limit | ok |
| fan | 200000 | 198400 | 225 | swings | 64.65 | 3.97 | The temperatures may be off by about 4 °C because of the grid. | Close to its limit | ok |
| fan | 500000 | 497280 | 488 | swings | 63.66 | 3.87 | The temperatures may be off by about 3.9 °C because of the grid. | Stays cool enough | ok |

## Jobs

| Run | State | Started | Ended | Seconds |
|---|---|---|---|---|
| closed-12000 | finished | 2026-12-24T02:55:40Z | 2026-12-24T02:56:12Z | 32.3 |
| closed-60000 | finished | 2026-12-24T02:56:12Z | 2026-12-24T02:56:34Z | 21.2 |
| closed-200000 | finished | 2026-12-24T02:56:43Z | 2026-12-24T02:57:26Z | 42.7 |
| closed-500000 | finished | 2026-12-24T02:57:47Z | 2026-12-24T02:59:21Z | 93.6 |
| grilles-12000 | finished | 2026-12-24T02:55:40Z | 2026-12-24T02:56:20Z | 40.1 |
| grilles-60000 | finished | 2026-12-24T02:56:13Z | 2026-12-24T02:57:05Z | 51.9 |
| grilles-200000 | finished | 2026-12-24T02:56:47Z | 2026-12-24T02:58:37Z | 110.4 |
| grilles-500000 | finished | 2026-12-24T02:57:59Z | 2026-12-24T03:01:07Z | 188.8 |
| vents-12000 | finished | 2026-12-24T02:55:40Z | 2026-12-24T02:56:12Z | 32.3 |
| vents-60000 | finished | 2026-12-24T02:56:20Z | 2026-12-24T02:56:43Z | 22.6 |
| vents-200000 | finished | 2026-12-24T02:57:05Z | 2026-12-24T02:57:59Z | 53.9 |
| vents-500000 | finished | 2026-12-24T02:58:37Z | 2026-12-24T03:00:40Z | 122.9 |
| fan-12000 | finished | 2026-12-24T02:55:40Z | 2026-12-24T02:56:47Z | 66.8 |
| fan-60000 | finished | 2026-12-24T02:56:34Z | 2026-12-24T02:57:47Z | 73.5 |
| fan-200000 | finished | 2026-12-24T02:57:26Z | 2026-12-24T03:01:12Z | 226.0 |
| fan-500000 | finished | 2026-12-24T02:59:21Z | 2026-12-24T03:07:29Z | 488.5 |
