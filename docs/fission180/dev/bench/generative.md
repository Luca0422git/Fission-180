# Generative Design: real runs

Commit: `2d8758055f4fa69d4d926feaca5bad92595817d3` (`next/gen-f`), FreeCAD 1.1.4 without a window, `generative_real_check.one(name)` and `generative_bracket.main()`.
Machine: cloud container, 4 cores (Intel Xeon 2.10 GHz), 15 GB; two runs at a time, two cores each. No code was changed; a small wrapper outside the repository writes down every weight tried and lets the search wait 55 minutes instead of the check's own 15.

## Every run

| Run | State | ok | BAD | Outcome | Weight (g) | Safety factor | Finer mesh (before -> finer) | Weights tried | Verdict | Seconds (whole run) |
|---|---|---|---|---|---|---|---|---|---|---|
| mill | running | 0 | 0 | | | | |  | |  |
| cut | running | 0 | 0 | | | | |  | |  |
| print | waiting | 0 | 0 | | | | |  | |  |
| pair | waiting | 0 | 0 | | | | |  | |  |
| gravity | waiting | 0 | 0 | | | | |  | |  |
| bracket | waiting | 0 | 0 | | | | |  | |  |

## BAD lines in full

None so far.

## mill: what it printed

```
```

## cut: what it printed

```
```

## Kept files of runs with a BAD line

None.
