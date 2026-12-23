# CalculiX and parts that slide on each other: what was measured

What CalculiX 2.23 (the one FreeCAD ships) does with contact, long ways and friction, measured for Quasi-Static Event
Simulation (2026-12-23). 10-node tetrahedra from Gmsh, irregular unless it says otherwise; one processor, SPOOLES (it has
no other solver). Units mm, N, MPa, s, t, mJ. E / h = Young's modulus over the size of the slave side's elements.
Its manual could not be read from where this was done: what cards do is known from trying them.

Rules made from this: `fission180/simulation_motion_core.contact_cards`, `fission180/simulation_contact_core.py`;
the solve: `fission180/simulation_slow.py`; checks: `Fission180Tests/headless/sim_quasi_check.py`.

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

**Used**: NODE TO SURFACE, looked at from both sides (two `*CONTACT PAIR` lines), `LINEAR` with 5 E / h and 0.01 as its
second number, `*FRICTION` with a stick slope of 0.1 of that, and controls that wait longer before a try is given up
(`simulation_nonlinear_core.PATIENT`). From one side only, with the hook as slave, the catch's edge falls between two
nodes: the force jumped to 33 and 43 N where 0.3 N is right.

## A snap hook

Arm 20 long, 2 thick, 1 wide, E 1800, nose 0.667 over the catch, ramps 30 and 45 degrees, edges rounded 0.3, friction
0.3; 2300 nodes, nose elements 0.5 mm. The beam formula gives 0.300 N under the catch.

**Static: no run went over the catch and back.** The increments shrink to 0.0004 of the way at the crest, without friction
too: a hook that jumps has no balance for a moment.

**With mass (`*DYNAMIC`), slowly:**

| | Outcome |
|---|---|
| plain | stops at the first touch, in balance (see below) |
| a carrier of `*MASS` elements in place of the prescribed movement | stops the same way: their energy is not in CalculiX's sum |
| with a ballast, 20 periods a way, smallest increment 1/4 of the largest | stops where the hook lets go |
| 10 periods, smallest 1/100 | whole way, but it swings: 0.22 to 0.37 N under the catch, kinetic energy up to 24 % |
| 20 periods, 1/100 | **whole way in and back**, no lone peak, kinetic energy at most 4.4 % of the most strain energy |
| the same with 5 % mass damping | no better |

Why it stopped: at a new touch CalculiX compares its sum of energies with that at the start, and asks for shorter increments
when it is off. The work of a prescribed movement is not in that sum. The **ballast** is one free element far away, whose energy
is so large that the sum stays right in percent. It switches that check off, it does not repair it. So Fission 180 judges for
itself: kinetic against strain energy of the parts, and forces that stand alone (`simulation_contact_core.judge`).

The run that went the whole way, contact stiffness 1 E / h (the product has 5):

| | Formula | Found | Off |
|---|---|---|---|
| under the catch, going in: mean (moments) | 0.300 N | 0.314 N (0.296 to 0.343) | +4.8 % |
| under the catch, going out: mean (moments) | 0.300 N | 0.299 N (0.278 to 0.337) | -0.4 % |
| half-way up the ramp, in | 0.159 N | 0.109 N | **-32 %** |
| half-way up the ramp, out | 0.279 N | 0.260 N | -7 % |

The ramp is one or two elements high here, and its force goes up and down from one 0.1 mm to the next (0.135, 0.076, 0.085,
0.121, 0.160, 0.156 N), so one place says little; 0.25 mm elements gave 0.129 N on the way in (-19 %). **Open** until
finer meshes have been run.

Time: 1147 s, 1600 increments, 3728 rounds, 0.3 s a round. Every increment converged at once; CalculiX's own
impact rule kept them short. **Open**: how to make that cheaper.

**How slowly**: the slowest swing of the parts as they are held (`*FREQUENCY`, 1 s: 414 Hz here, sideways, for the arm is
narrower than thick; 822 Hz in its own plane). The run above went by 822 Hz; the product takes the lowest.

## A ring pressed on a shaft

Shaft 20, ring 40 outside, 20 long, 0.1 too tight, friction 0.15, steel, elastic, a quarter, 3 mm elements, 3522 nodes, 187 to
223 s, static, through the product. Lame's pressure times friction gives the push.

| In by (mm) | 3 | 6 | 9 | 12 | 15 | 18 | 20 |
|---|---|---|---|---|---|---|---|
| push, kN | 21.9 | 33.0 | **67.2** | 55.2 | 64.8 | 71.3 | 74.0 |
| formula, kN | 10.6 | 21.2 | 31.8 | 42.4 | 53.0 | 63.6 | 70.7 |

The end is 4.7 % off. The 67 kN at 9 mm is **not explained**, so this is no proof. Pressure and hoop stress were not compared.

## Not done

A ball on a flat (Hertz); a body held by nothing but contact and friction; the hook with 5 E / h; explicit
`*DYNAMIC` for the slow hook.
