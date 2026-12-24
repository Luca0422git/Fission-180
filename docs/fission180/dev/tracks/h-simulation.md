# The remaining simulation studies

Branch `next/simulation` (made from `track/all`). For Luca. Nothing of it is in `develop` or `Release`.
**This report is being written while the work goes on: state of 2026-12-24, 06:10 UTC.** The last lines to be filled in are marked "open".

| Study | State |
|---|---|
| Nonlinear Static Stress | **Switched on.** Every check passes |
| Quasi-Static Event Simulation | Every check of parts that slide, press and turn passes. Open: two more snap hooks of five, a warning for a moment whose force jumps, the pressed ring. A second hook, forecast before its first solve, came out within 2.6 % |
| Event Simulation | Ten of eleven cases pass in one run. Open: the energy of a dropped cube (6 % lost, 5 % allowed), and a drop that never lands must not read as "survived" |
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

The checks are in `Fission180Tests/headless/sim_nonlinear_check.py` (20 cases) and `sim_quasi_check.py` (10 cases); all of
them, the contact checks (27), the AI's checks and the windows passed together on commit 5d9a82546. The nonlinear ones, the
contacts and the AI's checks passed again on 8e9f982ac, after the corrections for round faces and long shafts and with the guard
against parts that lie inside each other (13 quasi-static cases by then).

## A fault in the Static Stress that is out already

With three parts that touch each other and contacts of different types, Static Stress could cut the wrong two parts loose. In one case it
**showed 0 N on a block that carries 13,333 N, and said nothing.** All parts Bonded, or only two parts, were always right.
Repaired here (commit 9e16838c9). Luca, 2026-12-23: it goes out with this update, beta.6.0 is not held for it.

## Three faults in every study that is out already, repaired here

- **Old results that still said they were up to date** (found and repaired by the session of `next/generative`, commit 63e7e5836): after a
  change that is the same on both sides of a part's middle, such as two holes moved apart. Results saved earlier stay valid.
- **A good headline above old results**: only a line below said "out of date". Now the headline itself starts with "Out of date, solve
  again" (Results Details, the legend, the report).
- **A changed part taken for the one before it**, rarely: contacts, wall thickness, stand-ins and picks remembered shapes by a memory address that
  is used again. In a forced loop 1 of 400 changes that kept the outer size (found by the session of `next/generative`; three more places here).

## Decided without asking

1. A round face set to Sliding that turns more than 5° shows a little stress that is not there (about 8 MPa on steel, less on softer
   materials; tried at 1, 5 and 25 mm radius). The result says so; on a coarse mesh the program refuses instead of showing more. Elements
   it chose itself are made finer before the solve, so that nobody is refused who set nothing (17 fits tried, two with a hole across). Separation shows up to 19 MPa on a steel
   shaft; there it is only said.
2. When a mesh element is crushed to under half its volume, the moments from there on are left out, and the result says so.
3. The parts' own damping, the time steps and the contact's stiffness are chosen by the program, not asked for.
