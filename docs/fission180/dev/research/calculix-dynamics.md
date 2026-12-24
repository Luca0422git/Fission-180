# CalculiX and short events: what was measured

What CalculiX 2.23 (the one FreeCAD ships) does with drops and impacts, measured before Event Simulation
was written (2026-12-23). Meshes: 10-node tetrahedra from Gmsh, irregular, unless it says otherwise.
Units mm, N, s, t. The rules made from this: `fission180/simulation_event_core.py`; the numbers again:
`Fission180Tests/headless/sim_event_solver_check.py` (`EVENT_SOLVER_MORE=1` for all of it).

## The two ways

| | implicit `*DYNAMIC` | explicit `*DYNAMIC,EXPLICIT` |
|---|---|---|
| step | ours: 50 while sound goes there and back (2 L / c) | the solver's: 0.18 x smallest height / speed of sound |
| cost | 0.19 s of processor per pass at 1700 nodes, 0.57 s at 3700; about 2.2 passes per step | 7 to 9 us per element and step |
| good for | throws, slow swinging, few contacts | impacts; it has no balance to miss |
| output | `*TIME POINTS` are met exactly | `*TIME POINTS` write at **every** step; `FREQUENCY=n` works |
| `.sta` file | one line per increment | stays empty: how far it is stands in the `.dat` |

More than two processors hardly help on models this small. Nothing bigger than 3700 nodes was timed the
implicit way: the cost of big models is a guess from those two.

## Against formulas

Off = found / formula - 1. "x 5" = contact stiffness 5 E / h.

| case | formula | implicit | explicit |
|---|---|---|---|
| free fall: way, speed, energy | v t + g t2 / 2 | 0.0001 % | 0.0001 % |
| free fall, rigid body | same | 0.0001 % | speed 0.0001 %, energy -0.5 %, very slow |
| block turning at 1000 rad/s, 0.1 rad per step | angle 2.0 rad | -0.4 % | |
| the same, rigid | 2.0 rad | 0.00 % | |
| bar at a wall, 5 m/s, x 5: pressure | rho c v = 203 MPa | -0.1 % | -0.3 % |
| ... contact time | 2 L / c = 38.7 us | -0.2 % | -0.2 % |
| ... speed away | 5 m/s | -3.0 % | -2.5 % |
| ... energy | kept | -2.3 % | -1.0 % |
| ... first peak over the pressure | none | +31 % | +10 % |
| load at once on a bar, largest stretch | 2 x slow | -2.2 % | -1.8 % |
| load at once on a cantilever | 1.965 x slow (its modes added up) | -1.9 % | -1.8 % |
| soft ball on a floor (Hertz): force | 329.5 N | +0.9 % | +1.1 % |
| ... time it touches | 0.168 ms | -3.4 % | -2.3 % |
| ... speed away, energy | kept | -0.1 % | 0.0 % |
| block sliding to rest, mu 0.3: way | v2 / (2 mu g) | 0.0 % (even mesh) | +0.1 to +0.9 % |
| ... drag / weight | mu | not measured | -1.1 % |

A bar whose far end is **driven** at 5 m/s into the wall (exact: rho c v until 2 L / c, then three times
that, as the wave comes back doubled):

| way | 203 MPa | 609 MPa | |
|---|---|---|---|
| explicit | +0.9 % | -0.1 % | 4 s |
| implicit | | | stopped: a step of no length (see below); without that, the impact rule |
| implicit with ballast | | | 86 % of the way in 600 s, nearly all at the smallest step |

The overshoot at the first touch is the contact spring's: with 50 E / h it is 86 %, with 0.5 E / h none,
but then the bar stays 6 to 7 % too long at the wall. 5 E / h is the middle that keeps all four numbers.
A peak force read in the first few steps of a hard, flat hit is therefore too high by up to a third.

## Cards that work

- **One step for the whole event.** Cut in several `*STEP`s, the implicit way gains up to 39 % energy at
  each start and fails; the explicit way moves right but its internal energy is added up again each time.
- Implicit: `*DYNAMIC` with `dt, T, dt/4, dt`, the solver's own damping (ALPHA -0.05), `*STEP,NLGEOM`.
  Its **impact rule**: while bodies touch it holds every step at the smallest one allowed (1184 steps for
  300 planned; dt/20 or less creeps). `*DYNAMIC,DIRECT` with `dt, T` and `FREQUENCY=n` keeps the steps
  (301 steps, 5 s for 39 s, same movement; the bar at the wall as good as before) or stops at once.
- Friction's sticking stiffness, as a share of the one across: **implicit 0.01** (with 0.1 a sliding block finds
  no balance when it comes to rest), **explicit 1.0**. There the nodes chatter, and every touch winds that
  spring up again: with 0.01 a block went 23 % too far. The way until rest, off v2 / (2 mu g), 4 decks each:

  | mu | explicit 0.1 | explicit 0.3 | explicit 1.0 | implicit 0.01, where it did not stop |
  |---|---|---|---|---|
  | 0.1 | 0.0 to 0.1 % | 0.0 to 0.2 % | 0.0 to 0.2 % | 0.0 % |
  | 0.3 | 0.1 to 0.6 % | 0.1 to 0.5 % | 0.1 to 0.5 % | 0.4 % (one deck) |
  | 0.6 | 3.1 to 6.4 % | 1.6 to 3.4 % | 1.1 to 3.0 % | none |

  With 1.0 every node carries mu x its pressure. What is left at 0.6 is the block's own shaking, which near
  the end is faster than its slide and turns the friction aside.
- Contact: `*SURFACE BEHAVIOR,PRESSURE-OVERCLOSURE=LINEAR` with `5 E/h, 0.001`,
  `*CONTACT PAIR,TYPE=NODE TO SURFACE`. Without the second number open contacts pull with 3 MPa.
- Speeds at the start: `*INITIAL CONDITIONS,TYPE=VELOCITY`, before the step; no empty step first. A rigid
  body needs them on its nodes, its reference node, and its turning node (there: rad/s).
- Output: everything printed or filed shares one frequency or list of times; the last card given wins.
- Energies: the solver says them at every step on its output when ELSE or ELKE is asked for.
- The energy that is lost is told as a share of the largest energy of the event. (As a share of what there
  was up to that moment, the load at once reads 5 % in its third step, for 4 mJ of the 920 it comes to.)
- Accelerations are not written: they are taken from the speeds of the moments around.

## The explicit way's energies

The solver's own sum swings by 7 % and more after a hit, also in free flight. A cube (10 mm steel, 500 mm):

| sum of the energies, free after the hit | explicit | implicit |
|---|---|---|
| the solver's (mass spread evenly) | -7.3 to +0.4 % | -0.4 to -1.0 % |
| mass in the nodes: 1/36 of an element's per corner, 4/27 per middle node | -0.6 to -1.4 % | +0.1 to +2.2 % |

The explicit way moves the mass in the nodes, so that is the sum that stays, and the one shown. Neither ALPHA
nor a ten times shorter step changes the swing. The implicit way's loss is ALPHA's: 1.0 %, with a quarter of
the step 0.1 %, with ALPHA 0 none. **Friction's heat is told too low** (6.6 mJ where the block lost 25.7).

## What does not work

- After a stop the files hold one more set: the attempt that found **no balance** (a block 1.6 mm up in the
  air). Only what is not later than the `.sta` file's last good increment is a result.
- Blocks that slide under a sudden weight, or barely press, on Gmsh's meshes: the implicit way stops or
  creeps, with ballast, softer contact, other ALPHA or longer patience too. The explicit way follows them.
- Mass scaling (a third number after `*DYNAMIC,EXPLICIT`): 4 to 11 times as quick, but it scales every
  element, and "artificial energy" came to 40 times what there was.

- A contact surface given as nodes (`TYPE=NODE`) in place of element faces: the solver does not know the
  area behind a node. The bar at the wall: first peak +94 % the implicit way, blown apart the explicit way.
- `SURFACE TO SURFACE` contact: the implicit way finds no balance, the explicit one makes energy (3.5 x).
- `MASSLESS` contact: refuses a held floor.
- 4-node tetrahedra in bending: a cantilever moved 0.92 instead of 1.965. Always 10-node ones.
- The solver's own free choice of the implicit step (no largest step): the load at once gave 1.77 for 2.
- `*DYNAMIC,DIRECT` with `*TIME POINTS`: an error (`FREQUENCY` works).
- ALPHA -0.3: no steadier, and it loses more energy.
- Driven parts that meet others, the implicit way: the work of a given movement is not in the solver's
  energies ("external work" reads 0). Its impact rule sees a balance that is off and cuts the step without
  end (a snap hook, and the bar above). Ballast, a heavy slow element far away with an energy of its
  own, gets past it; for short hits the explicit way needs nothing of the kind.
- Implicit steps that add up to a `*TIME POINTS` time exactly: a rounding error (1e-17 s) is left, the solver
  takes a step of that length, and once in a while the forces run away. The steps are made 1.001 x as long.
- Coarse implicit steps with a hard contact (2 L / c in 12 steps): no balance.

## Not measured yet

Two soft bodies hitting each other, damping cards, rubber the explicit way, implicit models
above 3700 nodes. What the study does with them stands in the headless checks when it is proven there.
