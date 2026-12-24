# The strength check on saved bodies, its tests and the rods (24 December 2026)

One cloud machine: 4 cores, 14 GB free, FreeCAD 1.1.4. The corner filling (old / flat / fill) is in `../2026-12-24-corners.txt`.
Commits of `next/gen-c-trial`: 641468b380e, ebf61731aaf, a841faaba50 (broken), ec3e8e33b1a (its mend).

| Body | 641468b380e | ec3e8e33b1a |
|---|---|---|
| cut | amber, 1.38 to 2.21 | not run |
| mill3, 38.96 g | red weak, 0.847 to 1.45 | red weak, 0.847 to 1.45 |
| bracket (1.1 asked) | amber, 0.882 to 1.11 | not run |
| pair | amber, 1.66 to 2.09 | not run |
| cut2 | amber, 1.54 to 2.37 | not run |
| free4-43g | amber, 1.98 to 2.58 | amber, 1.98 to 2.58 |
| free5-40g ("free5") | not run | red weak, 1.05 to 1.84 |
| free5-46g ("free6") | amber, 1.76 to 2.28 | amber, 1.76 to 2.07 |

The 43.29 g form at ebf61731aaf: green, safety factor 2.59. No body made or planned a mesh of over 200,000 nodes; most memory 3.8 GB.

Tests (headless `shape_study_check`): ebf61731aaf check, creases, hidden green (103 checks). a841faaba50 creases, corner, hidden RED: a second method
`Skin._pieces` replaced the first; `check` alone did not see it. ec3e8e33b1a check, creases, corner, hidden green (126 checks).

Rods, counted MPa on meshes 1, 2, 3 against the smooth truth:

| Rod | Truth | Counted | Commit |
|---|---|---|---|
| 4 x 4, 1 facet | 84.1 | 89.6, 103.7, 103.1 | ebf61731aaf |
| 4 x 4, 2 facets | 84.1 | 76.99, 85.26, 86.29 | ec3e8e33b1a |
| 4 x 4, 3 facets | 84.1 | 77.82, 83.58, 84.06 | ec3e8e33b1a |
| 2.5 x 5, 1 facet | 113.8 (given, not run here) | 112.9, 136.4, 132.1 | ebf61731aaf |
| 5 x 2.5, 1 facet | 71.78 | 73.67, 81.09, 80.81 | ebf61731aaf |

4 x 4 with 3 facets stays 0.6 % and 0.05 % under the truth on meshes 2 and 3; the truth itself rose 0.5 % between its last two meshes.

`judge.py` ran as a copy with three additions that change no number: the made nodes before each solve, the body's weight, and a stop above
200,000 nodes (never needed). At ec3e8e33b1a the slow count of nodes nobody looked at was left out.
