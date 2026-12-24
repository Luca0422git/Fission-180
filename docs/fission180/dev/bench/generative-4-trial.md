# Generative Design: real runs, round 4 as a TRIAL (not the proof)

Commit: `68702e0ff1965f8f03d0c1f880897717ef1871c2` (`next/round4-trial`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| bracket | running | 16 | 0 | | | | |  | |  |
| mill | running | 0 | 0 | | | | |  | |  |
| cut | waiting | 0 | 0 | | | | |  | |  |
| print | waiting | 0 | 0 | | | | |  | |  |
| pair | waiting | 0 | 0 | | | | |  | |  |
| gravity | waiting | 0 | 0 | | | | |  | |  |
| free | waiting | 0 | 0 | | | | |  | |  |

## Where each weight tried has its highest stress

| Run | Body | Safety factor (estimate) | Weight (g) | Highest stress, place and distance to a kept body |
|---|---|---|---|---|

## Every check of a body

make: which of the bodies made (`make-N` in the kept inputs). Stress is the one that decided. Seconds: from start to end, and what its solves took. Held rims, worst load case first: how much the rim's stress grew on the finer mesh (times), and how much of it counts (share).

| Run | make | State | Weight (g) | Safety factor | Stress (MPa) | At | Evenness of its element | Solves | Seconds (solving) | Held rims |
|---|---|---|---|---|---|---|---|---|---|---|

## Editable forms

None yet.

## Bodies left out, refused, or repeated, and what the search did then

None yet.

## BAD lines in full

None so far.

## bracket: what it printed

```
generative ok bracket: round faces
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: a bolt hole's radius
generative ok bracket: its area
generative ok bracket: the pin hole's radius
generative ok bracket: its area
generative ok bracket: the pin hole's radius
generative ok bracket: its area
generative ok bracket: between the two bolts in front
generative ok bracket: between the two behind
generative ok bracket: between the lugs' middles
BENCH face of Bolt 1: radius 5.1625 mm, area 291.93 mm2
BENCH face of Bolt 2: radius 5.1625 mm, area 291.93 mm2
BENCH face of Bolt 3: radius 5.1625 mm, area 291.93 mm2
BENCH face of Bolt 4: radius 5.1625 mm, area 291.93 mm2
BENCH face of Lug 1: radius 9.5250 mm, area 718.17 mm2
BENCH face of Lug 2: radius 9.5250 mm, area 718.17 mm2
bracket materials [{'youngs_mpa': 114000.0, 'poisson': 0.33000001311302185, 'density': 4430.0, 'yield_mpa': 910.0, 'ultimate_mpa': 975.5, 'key': 'titanium', 'name': 'Titanium'}]
bracket precheck []
[Fission 180] Generative Study 1: 2 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
```

## mill: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
KEPT inputs of make-1
```

## Kept files of runs with a BAD line

None.
