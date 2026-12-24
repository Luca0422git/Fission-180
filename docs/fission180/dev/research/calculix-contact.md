# CalculiX and parts that slide on each other: what was measured

What CalculiX 2.23 (the one FreeCAD ships) does with contact, long ways and friction, measured for Quasi-Static Event
Simulation (2026-12-23). 10-node tetrahedra from Gmsh, irregular unless it says otherwise; one processor, SPOOLES (it has
no other solver). Units mm, N, MPa, s, t, mJ. E / h = Young's modulus over the size of the slave side's elements.
Its manual could not be read from where this was done: what cards do is known from trying them.

Rules made from this: `fission180/simulation_motion_core.contact_cards`, `fission180/simulation_contact_core.py`;
the solve: `fission180/simulation_quasi.py`, and `simulation_slow.py` (off); checks: `Fission180Tests/headless/sim_quasi_check.py`.

## Which contact

Block 10 x 10 x 5 pushed 20 mm over a plate under 1000 N, friction 0.3: the drag must be 300 N.

| `*CONTACT PAIR, TYPE=` | found | |
|---|---|---|
| NODE TO SURFACE | 300.2 to 301.6 N | right as far as it came: with CalculiX's own controls it had 37 to 41 % after 120 s |
| SURFACE TO SURFACE | 3200 to 4700 N carried, for 1000 N | wrong, with and without friction, at 5 and 50 E / h, 1 and 2 threads; never finished |
| MORTAR | 299.9 to 300.0 N, whole way, 109 s | right here, **wrong elsewhere**: next table |
| LINMORTAR, PGLINMORTAR | - | refused by this version |

MORTAR is not used, for it is wrong without saying so:

| Case | Found |
|---|---|
| One side with every node held | no force at all: a hook went through its catch, "converged" |
| Hook under a catch that can bend | 5 to 7 N at the start, before they touch |

**Used**: NODE TO SURFACE, looked at from both sides (two `*CONTACT PAIR` lines), `LINEAR` with 5 E / h and 0.001 as its
second number (Event Simulation 0.01), `*FRICTION` with a stick slope of 0.1 of that, and controls that wait longer before a try is given up
(`simulation_nonlinear_core.PATIENT`). From one side only, with the hook as slave, the catch's edge falls between two
nodes: the force jumped to 33 and 43 N where 0.3 N is right.

## A snap hook

Arm 20 long, 2 thick, 1 wide, nose 0.667 over the catch, ramps 30 and 45 degrees, edges rounded 0.3, friction 0.3.

**Static goes over the catch** with the contact as above (both sides, 5 E / h, the patient controls). Through the product, ABS
(E 2300), nose elements 0.5 mm; cut off by our own time limit at 1.58 of 2 steps (in, and most of the way out):

| | Bare formula | With the corrections below | Found |
|---|---|---|---|
| under the catch, in / out | 0.384 N | | 0.402 / 0.380 N, even to 1 % |
| half-way up the ramp, in | 0.204 N | 0.231 N | 0.232 N |
| half-way up the ramp, out | 0.356 N | 0.273 N | 0.280 N |

3368 rounds; 136 of 582 increments were tried in vain and took more than half of them. Earlier bare decks stopped at the crest
(contact looked at from one side only, or other controls).

**Whether it gets over is luck until the rounded edges are fine.** First 1.5 mm of the way, nose 0.5 mm, three sizes on the
rounded edges (as the nose, 0.15, 0.1 mm for a radius of 0.3), steps that grow to twice or 1.25 times:

| second number, stick slope | went through |
|---|---|
| 0.01, 0.1 (before) | 3 of 6: both with 0.1 mm, without one cut; one of two with 0.5; none with 0.15 |
| **0.001, 0.1** | 6 of 6, with 11 to 20 cuts at 0.5 mm, 2 to 4 at 0.15, none at 0.1 |
| 0.01, 0.01 | 4 of 6 |
| 0.001, 0.01 | stopped in the first |

Ten times more tolerance on the forces changed nothing, nor did leaving out the arm's side faces. So a rounded edge that a part
runs over gets elements of a third of its radius (`simulation_bends.py`).

**It can also settle in a state that is wrong.** Another hook (arm 30 x 1.6 x 1.5, undercut 0.9, ramps 25 and 50 degrees,
friction 0.15, polypropylene), its nose's edges still 0.5 mm: at the crest an increment of 0.012 mm "converged" with the nose
0.36 mm inside the catch, at half the right force. Nothing in the solver's files says so. Now every moment is measured: how deep a
node of one part lies in the other, as a share of the outer face next to it. Right results had at most 0.007, that one 1.5
and 3.7; the results end before the first above 0.3 (`simulation_meeting_core.deepest`).

**How stiff the contact is hardly matters for the forces, but for the work.** That hook with 0.1 mm on all rounded edges, bare deck,
up to 0.45 of 2 (just over the crest); the force across within 3 % of the formula in all three, along within 4 % but for the
two moments at the crest (up to 13 %):

| contact | cuts | rounds, wasted ones included |
|---|---|---|
| 5 E / h | 26 | 731 |
| 1 E / h | 13 | 411 |
| 0.2 E / h | 7 | 262 |

So the product tries 5 E / h, the same with shorter steps, then 1 and 0.2 E / h (`simulation_quasi.py`).

One processor or four: 29.5 s, 24.7 s with two, 23.3 s with four (on a machine with other work).

**The bare formula is not enough for a ramp** (P = 3 E I y / L^3, W = P (mu + tan a) / (1 - mu tan a)). Static run to half height,
E 1800, noses of 0.5, 0.25, 0.125 mm:

| Link | Off | Why, and how that was checked |
|---|---|---|
| bending force for the deflection, bare formula | +11.1, +10.8, +10.8 % | the force along the arm acts 1.5 mm above its axis. The same two forces as plain loads, without a catch, bend it as far (0.3487 mm for 0.3484; 0.3505 for 0.3503) |
| along / across, with the ramp as it stands bent | +2.5, -0.7, -0.3 % | its angle measured in the bent mesh: 31.4 degrees going in, the bent arm tilts it |

**With mass (`*DYNAMIC`), slowly** (E 1800, 1 E / h unless it says so; formula 0.300 N under the catch):

| | Outcome |
|---|---|
| plain | stops at the first touch, in balance (see below) |
| a carrier of `*MASS` elements in place of the prescribed movement | stops the same way: their energy is not in CalculiX's sum |
| ballast, 10 periods a way, smallest increment 1/100 of the largest | whole way, but it swings: 0.22 to 0.37 N, kinetic energy up to 24 % |
| ballast, 20 periods, 1/100 | whole way in and back, 0.278 to 0.343 N, kinetic energy at most 4.4 %; 1600 increments, 3728 rounds, 1147 s |
| the same, ballast x 100, smallest 1/20 (way in only) | hardly cheaper: 748 increments for 830 |
| ballast, 300 equal increments a way (`DIRECT`; way in only) | 875 rounds for 1921, same forces; **stops on the ramp at 5 E / h** |
| 180 or 120 equal ones | stop under the catch |
| equal ones without ballast | stop at the first touch |

Why it stops: at a new touch CalculiX compares its sum of energies with that at the start, and asks for shorter increments
when it is off. The work of a prescribed movement is not in that sum. The **ballast** is one free element far away, whose energy
is so large that the sum stays right in percent. It switches that check off, it does not repair it, so the energies and the forces
that stand alone have to be judged by us. After every touch the solver also goes down to its shortest increment and lets it grow
by 1 % at a time: that, not the ballast, sets the price.

One place on the ramp says little in these runs: the force swings from one 0.1 mm to the next. The slow way never ran a hook
through the product.

## A ring pressed on a shaft

Shaft 20, ring 40 outside, 20 long, 0.1 too tight, friction 0.15, steel, elastic, a quarter, 3 mm elements, 3522 nodes, 187 to
223 s, static, through the product. Lame's pressure times friction gives the push.

| In by (mm) | 3 | 6 | 9 | 12 | 15 | 18 | 20 |
|---|---|---|---|---|---|---|---|
| push, kN | 21.9 | 33.0 | **67.2** | 55.2 | 64.8 | 71.3 | 74.0 |
| formula, kN | 10.6 | 21.2 | 31.8 | 42.4 | 53.0 | 63.6 | 70.7 |

The end is 4.7 % off. The 67 kN at 9 mm is **not explained**, so this is no proof. Pressure and hoop stress were not compared.

## Not done

A ball on a flat (Hertz); a body held by nothing but contact and friction; explicit `*DYNAMIC` for the slow hook.
