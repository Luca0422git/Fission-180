# The remaining simulation studies

Branch `next/simulation` (made from `track/all`). For Luca. Nothing of it is in `develop` or `Release`.
**This report is being written while the work goes on: state of 2026-12-24, 01:45 UTC.** The last lines to be filled in are marked "open".

| Study | State |
|---|---|
| Nonlinear Static Stress | **Switched on.** Every check passes |
| Quasi-Static Event Simulation | Every check of parts that slide, press and turn passes. Open: snap hook, pressed ring, strips lying flush on each other |
| Event Simulation | Open: several cases still to be proven. The windows, Drop Test and AI tools are done |
| Injection Molding (an estimate) | **Switched on.** What it can and cannot tell: [h4-molding.md](h4-molding.md) |

A study that is not switched on stands greyed in the list, with the reason.

## What works, with proof

Each row: what the textbook says against what the program shows, through the whole program (setup, mesh, solver, results).

| Nonlinear Static Stress | Formula | Shown | Off |
|---|---|---|---|
| Strip bent far (5 EI/L²): down / length | 0.7138 | 0.71337 | -0.06 % |
| Strip rolled up to 59°: height / length | 0.47746 | 0.47617 | -0.27 % |
| Beam bent 1.375 x past its first yield, let go: stress left, MPa | 93.75 | 90.14 | -1.44 % |
| Bar stretched 2.6 %: force, N | 29,240 | 29,259 | +0.07 % |
| Thick ball: pressure at which it gives way, MPa | 332.7 | 331.0 | -0.53 % |
| Rubber pulled to twice its length, N | 175 | 174.84 | -0.09 % |
| Steel pressed on aluminium: contact pressure, MPa | 100 | 100.3 | +0.30 % |
| Two strips that slide on each other, end loaded, mm | 0.4688 | 0.4619 | -1.47 % |

| Quasi-Static Event Simulation | Formula | Shown | Off |
|---|---|---|---|
| Block dragged under 1000 N, friction 0.3, N | 300 | 300.49 | +0.16 % |
| Bar turned by 90°: its end, mm | 40 | 40 | 0.00 % |
| Two halves pressed 0.02 mm, N | 5124.6 | 5178.1 | +1.04 % |
| Pin that bends a post 2 mm, N | 87.79 | 88.51 | +0.82 % |

The checks are in `Fission180Tests/headless/sim_nonlinear_check.py` (19 cases) and `sim_quasi_check.py` (10 cases); all of
them, the contact checks (27), the AI's checks and the windows passed together on commit 5d9a82546.

## A fault in the Static Stress that is out already

With three parts that touch each other and contacts of different types, Static Stress could cut the wrong two parts loose. In one case it
**showed 0 N on a block that carries 13,333 N, and said nothing.** All parts Bonded, or only two parts, were always right.
Repaired as one commit that stands alone, **9e16838c9** on `next/simulation-review`: it can be taken into a release before the rest.

## Decided without asking

1. A round face set to Sliding that turns more than 5° shows a little stress that is not there (about 8 MPa on steel, less on softer
   materials). The result says so; on a coarse mesh the program refuses instead of showing more. Separation shows up to 19 MPa on a steel
   shaft; there it is only said.
2. When a mesh element is crushed to under half its volume, the moments from there on are left out, and the result says so.
3. The parts' own damping, the time steps and the contact's stiffness are chosen by the program, not asked for.
