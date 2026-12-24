# CalculiX and parts that slide on each other: what was measured

What CalculiX 2.23 (the one FreeCAD ships) does with contact, long ways and friction, measured for Quasi-Static Event Simulation
(2026-12-23). 10-node tetrahedra from Gmsh, irregular unless it says otherwise; one processor, SPOOLES (it has no other solver). Units mm,
N, MPa, s, t, mJ. E / h = Young's modulus over the size of the slave side's elements. Its manual could not be read here: what cards do is
known from trying them.

Rules made from this: `fission180/simulation_motion_core.contact_cards`, `fission180/simulation_contact_core.py`; the solve:
`fission180/simulation_quasi.py`; checks: `Fission180Tests/headless/sim_quasi_check.py`.

## Which contact

Block 10 x 10 x 5 pushed 20 mm over a plate under 1000 N, friction 0.3: the drag must be 300 N.

| `*CONTACT PAIR, TYPE=` | found | |
|---|---|---|
| NODE TO SURFACE | 300.2 to 301.6 N | right as far as it came: with CalculiX's own controls it had 37 to 41 % after 120 s |
| SURFACE TO SURFACE | 3200 to 4700 N carried, for 1000 N | wrong, with and without friction, at 5 and 50 E / h, 1 and 2 threads; never finished |
| MORTAR | 299.9 to 300.0 N, whole way, 109 s | right here, **wrong elsewhere**: next table |
| LINMORTAR, PGLINMORTAR | - | refused by this version |

MORTAR is not used, for it is wrong without saying so: with every node of one side held there was no force at all (a hook went
through its catch, "converged"), and a hook under a catch that can bend had 5 to 7 N before they touched.

**Used**: NODE TO SURFACE, looked at from both sides (two `*CONTACT PAIR` lines), `LINEAR` with 5 E / h and 0.001 as its second number
(Event Simulation 0.01), `*FRICTION` with a stick slope of 0.1 of that, and controls that wait longer before a try is given up
(`simulation_nonlinear_core.PATIENT`). From one side only, with the hook as slave, the catch's edge falls between two nodes: the force
jumped to 33 and 43 N where 0.3 N is right.

## A snap hook

Arm 20 long, 2 thick, 1 wide, nose 0.667 over the catch, ramps 30 and 45 degrees, edges rounded 0.3, friction 0.3.

**Static goes over the catch and back** with the contact as above. Through the product, ABS (E 2300), every rounded edge 0.1 mm, all
120 moments kept, 1 E / h unless it says 5; off the formula with the corrections below, on the ramp half-way up and under the catch:

| nose, undercut | ramp in | under it in | ramp out | under it out | tries |
|---|---|---|---|---|---|
| 0.5, 0.667 | -2.2 % | -2.2 % | +2.3 % | +0.3 % | the first; 1717 s, 10 012 nodes (5 E / h: the first too, 2734 s) |
| 0.4, 0.667 | -3.5 % | -2.2 % | +2.5 % | +0.3 % | the first; 1739 s (5 E / h stopped at 1.30 of 2) |
| 0.3, 0.667 | -4.5 % | -2.1 % | +2.8 % | +0.4 % | 5 E / h, the first; 3288 s |
| 0.3, 0.667 | -3.2 % | -2.5 % | **-17.1 %** | 0.0 % | the third; 3558 s. One moment is wrong: 0.156 N at 4.8 mm on the way out for about 0.244, and half-way up lies beside it. |
| 0.5, 0.6 | -3.2 % | -2.0 % | +1.8 % | +0.2 % | the first; 1650 s (5 E / h stopped at 0.83 of 2) |
| 0.5, 0.75 | -5.5 % | -2.5 % | +2.5 % | +0.2 % | the first; 1534 s (5 E / h: the first too, 2903 s; -5.3, -2.4, +2.3, +0.3) |
| **the other hook below, forecast before its first solve** | -2.0 % | -0.2 % | +2.6 % | +0.9 % | the first; 3596 s, 12 743 nodes (5 E / h, its first solve ever: the first, 6909 s; -0.8, -0.1, +2.6, +1.0) |

All six once more on one version (e51f6307c, 2026-12-24): the numbers above, five at the first try. Force along the arm is printed without
its sign: the dip to 0.02 N at 2.2 mm on the way out is in every run, there it turns from friction that holds back to the ramp that pushes out.
How far a moment lies off every line through its neighbours: 4 to 8 % of the largest force in the five good runs, 17 % for the wrong moment (limit 12).

The bare formula would be 30 and 20 % off on the ramp out. Single moments of the small force along the arm under the catch lie up
to 31 % off (0.008 for 0.011 N). About 25 rounds for every element of the rounded edge that the hook goes along.

**Whether it gets over is luck until the rounded edges are fine.** First 1.5 mm of the way, nose 0.5 mm, three sizes on the
rounded edges (as the nose, 0.15, 0.1 mm for a radius of 0.3), steps that grow to twice or 1.25 times:

| second number, stick slope | went through |
|---|---|
| 0.01, 0.1 (before) | 3 of 6: both with 0.1 mm, without one cut; one of two with 0.5; none with 0.15 |
| **0.001, 0.1** | 6 of 6, with 11 to 20 cuts at 0.5 mm, 2 to 4 at 0.15, none at 0.1 |
| 0.01, 0.01; 0.001, 0.01 | 4 of 6; stopped in the first |

Ten times more tolerance on the forces changed nothing, nor did leaving out the arm's side faces. So a rounded edge that a part
runs over gets elements of a third of its radius (`simulation_bends.py`).

**It can also settle in a state that is wrong.** Another hook (arm 30 x 1.6 x 1.5, undercut 0.9, ramps 25 and 50 degrees, friction 0.15,
polypropylene), its nose's edges still 0.5 mm: at the crest an increment of 0.012 mm "converged" with the nose 0.36 mm inside the catch,
at half the right force. Nothing in the solver's files says so. Now every moment is measured: how deep a node of one part lies in the
other, as a share of the outer face next to it. Right results had at most 0.007, that one 1.5 and 3.7; the results end before the first
above 0.3 (`simulation_meeting_core.deepest`).

**How stiff the contact is hardly matters for the forces, but for the work.** That hook with 0.1 mm on all rounded edges, bare deck,
up to 0.45 of 2 (just over the crest); the force across within 3 % of the formula in all three, along within 4 % but for the
two moments at the crest (up to 13 %):

| contact | cuts | rounds, wasted ones included |
|---|---|---|
| 5 E / h | 26 | 731 |
| 1 E / h | 13 | 411 |
| 0.2 E / h | 7 | 262 |

The same on the meshes of the table above, where both tries have the moment: across within 0.3 and 1.7 %. **At 5 E / h the solver also
settled on a wrong moment**: undercut 0.6, at 1.3 mm 0.117 N along the arm, 0.049 at the next; right is 0.042 and 0.079, and 1 E / h gave
0.041 and 0.081. So parts at least ten times as long as thick, and those with small elements on rounded edges, start with 1 E / h, others
with 5, then shorter steps, then softer (`simulation_quasi.py`); and a force that lies in a dent, more than 12 % of the largest off every line through its neighbours, or that leaves its neighbours and comes back by more than 8 % of
the largest is named (`simulation_meeting_core.strays`): that one stood out by 15 %, no right one by more than 5.

**The bare formula is not enough for a ramp** (P = 3 E I y / L^3, W = P (mu + tan a) / (1 - mu tan a)). Static run to half height,
E 1800, noses of 0.5, 0.25, 0.125 mm:

| Link | Off | Why, and how that was checked |
|---|---|---|
| bending force for the deflection, bare formula | +11.1, +10.8, +10.8 % | the force along the arm acts 1.5 mm above its axis. The same two forces as plain loads, without a catch, bend it as far (0.3487 mm for 0.3484; 0.3505 for 0.3503) |
| along / across, with the ramp as it stands bent | +2.5, -0.7, -0.3 % | its angle measured in the bent mesh: 31.4 degrees going in, the bent arm tilts it |

**With mass (`*DYNAMIC`), slowly** (E 1800, 1 E / h unless it says so; formula 0.300 N under the catch):

| | Outcome |
|---|---|
| ballast, 20 periods, 1/100 | whole way in and back, 0.278 to 0.343 N, kinetic energy at most 4.4 %; 1600 increments, 3728 rounds, 1147 s |

Without ballast it stops at the first touch, in balance: there CalculiX compares its sum of energies with that at the start, without the work of a prescribed movement. The
**ballast**, one free element far away with much energy, switches that check off, it does not repair it. With the static way through, this
way was taken out of the product (2026-12-24).

## A ring pressed on a shaft

Shaft 20, ring 40, 20 long, 0.1 too tight, friction 0.15, steel, elastic, a quarter, 3 mm elements. Push when it is in, by Lame: 70.7 kN.

**Not reliable on the way in, so refused for now** (`simulation_contact_core.pressed_in`). In its place, without friction, it is right:
pressure -4.2 %, hoop +1.5 % (2 mm; 3 mm: -6.2, +1.1; the usual 4.1: -8.1, -2.9). What was found, one after the other:

- A whole element in one increment is too much: 67.2 kN at 9 mm, between 33.0 and 55.2. So at most a third (`longest`).
- Still 101.7 kN at 4.5 mm, between 25.0 and 30.0 (2 mm elements). In balance, 0.02 % left over, 6 rounds: no loose limit. A node on the
  sharp edge of the bore and one of the shaft that had just passed it held each other. With the contact written one way: no such moment.
- Bore rounded by 1 mm at the entrance: 5 E / h, with h from the small elements there, crept by 0.02 mm. A fifth of it: even up to 20.6 mm
  (71.7 kN; at rest 72.0), push / pressing force 0.150 to 0.154. Then 60.6: two nodes past the **sharp exit** press on the ring's end face.
- Another ring (16 / 24, 12 long, 0.04 tight), forecast first, entrance rounded: +2.2, +0.3 % against the shaft at rest; 3 % too much at the
  exit. **Both ends rounded**: no jump, nothing at the exit, in either ring, and half-way +2.5 %. But the first ring misses two limits: 5.03 %
  above the shaft at rest half-way (limit 5; 4.9 with sharp edges), and 6.2 % beside its neighbours right after the first touch (limit 6).

## Not done

Where the 5 % half-way come from; the third ring (`RING_THREE`), its forecast written down and never solved; the contact written one way;
a ball on a flat (Hertz); a body held by nothing but contact and friction; explicit `*DYNAMIC` for the slow hook.
