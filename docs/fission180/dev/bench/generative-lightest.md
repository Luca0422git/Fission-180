# Generative Design: real runs, the new search for the lightest part (trial)

Commit: `933f58b7555d3cab6548b336995bdfe750407965` (`next/gen-f`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| cut | running | 0 | 0 | | | | |  | |  |
| free | running | 0 | 0 | | | | |  | |  |

## Where each weight tried has its highest stress

| Run | Body | Safety factor (estimate) | Weight (g) | Highest stress, place and distance to a kept body |
|---|---|---|---|---|

## Every check of a body

make: which of the bodies made (`make-N` in the kept inputs). Stress is the one that decided. Seconds: from start to end, and what its solves took. Held rims, those at the deciding place first: how much the rim's stress grew on the finer mesh (times), and how much of it counts (share).

| Run | make | State | Weight (g) | Safety factor | Stress (MPa) | At | Evenness of its element | Solves | Seconds (solving) | Held rims |
|---|---|---|---|---|---|---|---|---|---|---|

## Editable forms

None yet.

## Bodies left out, refused, or repeated, and what the search did then

None yet.

## BAD lines in full

None so far.

## cut: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
[Fission 180] Generative Study 1: outcome 1, the estimate on cubes sees no part that is strong enough; it starts with half of the space and the study decides: Even the whole part only reaches a safety factor of about 1.8, not 2.6: use a stronger material, a smaller load or more room.
[Fission 180] Generative Study 1: outcome 1, a search for 40 g
KEPT inputs of make-1
```

## free: what it printed

```
[Fission 180] Generative Study 1: 1 outcomes to work out
[Fission 180] Generative Study 1: outcome 1, a search for the objective
```

## Kept files of runs with a BAD line

None.
