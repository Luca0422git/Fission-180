# CalculiX and parts that slide on each other: what was measured

What CalculiX 2.23 (the one FreeCAD ships) does with contact, long ways and friction, measured for Quasi-Static Event
Simulation (2026-12-23). 10-node tetrahedra from Gmsh, irregular unless it says otherwise; one processor, SPOOLES (it has
no other solver). Units mm, N, MPa, s, t, mJ. E / h = Young's modulus over the size of the slave side's elements.
Its manual could not be read from where this was done: what cards do is known from trying them.

Rules made from this: `fission180/simulation_motion_core.contact_cards`, `fission180/simulation_contact_core.py`;
the solve: `fission180/simulation_quasi.py`; checks: `Fission180Tests/headless/sim_quasi_check.py`.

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

**Static goes over the catch and back** with the contact as above. Through the product, ABS (E 2300), every rounded edge 0.1 mm, all
120 moments kept; off the formula with the corrections below, on the ramp half-way up and under the catch:

| nose, undercut | ramp in | under it in | ramp out | under it out | tries |
|---|---|---|---|---|---|
| 0.5, 0.667 | -2.1 % | -2.1 % | +2.5 % | +0.4 % | the first; 2734 s, 10 012 nodes |
| 0.4, 0.667 | -3.5 % | -2.2 % | +2.5 % | +0.3 % | first stopped at 1.30 of 2, second ended by hand, third (1 E / h) through; 4690 s |
| 0.5, 0.6 | -3.2 % | -2.0 % | +1.8 % | +0.2 % | first stopped at 0.83 of 2, second ended by hand, third (1 E / h) through; 4148 s |
| **the other hook below, forecast before its first solve** | -0.8 % | -0.1 % | +2.6 % | +1.0 % | the first; 6909 s, 12 743 nodes |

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

The same on the meshes of the table above, where both tries have the moment: across within 0.3 and 1.7 %. **At 5 E / h the solver also
settled on a wrong moment**: undercut 0.6, at 1.3 mm 0.117 N along the arm, 0.049 at the next; right is 0.042 and 0.079, and 1 E / h
gave 0.041 and 0.081. (Whether the depth test would have seen it was not tried.) So parts at least ten times as long as thick start with 1 E / h, others with 5, then
shorter steps, then softer (`simulation_quasi.py`); and a force that leaves its neighbours and comes back by more than 8 % of the
largest is named (`simulation_meeting_core.strays`): that one stood out by 15 %, no right one by more than 5.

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
| ballast, 20 periods, 1/100 | whole way in and back, 0.278 to 0.343 N, kinetic energy at most 4.4 %; 1600 increments, 3728 rounds, 1147 s |
| ballast, 300 equal increments a way (`DIRECT`; way in only) | 875 rounds for 1921, same forces; **stops on the ramp at 5 E / h** |

Why it stops: at a new touch CalculiX compares its sum of energies with that at the start, and asks for shorter increments
when it is off. The work of a prescribed movement is not in that sum. The **ballast** is one free element far away, whose energy
is so large that the sum stays right in percent. It switches that check off, it does not repair it, so the energies and the forces
that stand alone have to be judged by us. It never ran a hook through the product, and with
the static way through it was taken out again (2026-12-24).

## A ring pressed on a shaft

Shaft 20, ring 40 outside, 20 long, 0.1 too tight, friction 0.15, steel, elastic, a quarter, 3 mm elements. Lame's pressure
times friction gives the push: 70.7 kN when it is in.

**A whole element in one increment is too much.** The push stood out once: 67.2 kN at 9 mm, with 33.0 at 6 and 55.2 at 12. In that
increment the shaft had moved 3 mm, one element. With at most 0.75 mm the same bare deck has no such moment, and took 103 s. So an
increment takes a part no farther than a third of the larger elements that touch (`simulation_contact_core.longest`).
On the way in the push still lies about 11 kN above Lame's line and meets it at the end: ring and shaft beyond the contact hold on
too. The shaft at rest half-way in, the overlap put on at once, presses with 46.0 kN of push where Lame gives 35.3; moving it had 48.2.

## Not done

A ball on a flat (Hertz); a body held by nothing but contact and friction; explicit `*DYNAMIC` for the slow hook.
