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

## Electronics Cooling with the real solver, `next/gen-try` 8fe97d1d

All 19 cases of `headless/cooling_check.py`: 18 green, one red. `through_a_part`, last check: it wants the chip hotter behind a 0.06 mm sleeve
than behind a 1 mm one; the program gives 63.4 and 75.9 °C. The same on 028a130b (which brought the check), 97197ce8, 6fae0036, 905051ed and
11df2a65: red since it was written. That commit also began to count thin sheets as drawn, so 63.4 below 75.9 is probably right and the
comparison is the wrong way round; not mended here. The file prints "cooling ok" for a case even after a BAD line: count the BAD lines.

## Generative Design's real searches, `next/gen-try` 157dc973c54 (`headless/generative_real_check.py`, the 900 s limit raised from outside)

| Search | Outcome | Tries | Weight | Safety factor, 2 asked | Verdict |
|---|---|---|---|---|---|
| reach | the cutter's rule | - | - | - | green, 6 checks, 77 s |
| pair | unrestricted | 1 | 47.38 g | 2.45 | meets the limits; form 2.51 |
| pair | 3D print, up +Z | 1 | 48.51 g | 2.31 | meets the limits; form 2.32 |

pair: 28 checks green, 3090 s beside other work. No try failed; both are decided at the edge of what is held.

print (3D print, up +Z, lightest with a safety factor of 2), alone on the machine: green, 21 checks, 2378 s. The result is try 2.

| Try | Weight | Safety factor, mesh by mesh | Verdict | Decided by |
|---|---|---|---|---|
| 1 | 53.9 g | 2.62, 2.58 | holds | edge of what is held |
| 2 | 45.97 g | 2.30, 2.31, 2.31 | holds, taken; form 2.31 at 45.84 g | edge of what is held |
| 3 | 39.17 g | 1.71, 1.41 | too weak | a 99 degree crease of the skin at (50.7, -8.9, 0), on the kept body Right |

A first run beside pair was killed for memory after 44 minutes. In it try 3 had no memory for its finer mesh (5.2 GB asked, 4.9 free), stayed at
1.71, and the search went on to a fourth try (42.63 g): too little free memory changes the way a search takes, not only its time.
