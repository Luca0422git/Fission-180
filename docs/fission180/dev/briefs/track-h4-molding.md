# Track H4: Injection Molding, a fill estimate

Written before the code (2026-12-23). Our own Python with numpy and scipy (both ship in the program), Gmsh for the mesh; no
CalculiX, no new library, no GPL code. "Guess" marks what is our own choice. Fusion's names and numbers of materials come
from [../research/fusion-injection-molding.md](../research/fusion-injection-molding.md).

## What a person does

New Simulation Study > **Injection Molding**: **Setup Summary** opens (part, material, injection locations, temperatures, time, with
a mark on what is missing and an Edit for each). Choose the plastic (Study Materials: ABS, polypropylene, polystyrene; the others are
greyed because their viscosity is not known here). Click where the plastic comes in (**Injection Locations**: a point on a face, one or
several; none is chosen for the person). **Process Settings**: Injection Time (Automatic / Specified), Melt Temperature, Mold Surface
Temperature, highest pressure of the machine, which way the mold opens. Solve.

## What they get

- Words first: does it fill, how hard is it, how long, what to change. **"Estimate" stands with every result, the report and
  the AI answers**, with what was left out.
- Colours on the part: fill time, pressure at the end of fill, fill confidence, weld lines, last places to fill (air),
  wall thickness, cooling time. The time slider plays the front through the part.
- Numbers: injection pressure, clamp force, injection time, cooling time, mass, share filled.

## How it works inside

1. The study's Gmsh mesh of tetrahedra. One field gives the channel at every place: ∇²φ = -1 inside, φ = 0 on the
   walls (quadratic elements). It is the velocity profile of a slow melt, so its mean is h²/12 between plates and R²/8 in
   a round bar, without looking for "the thickness" first. The stress at the wall comes from the same field.
2. Pressure: ∇·(φ̄/η ∇p) = 0 in what is filled (gap-averaged, generalised Hele-Shaw flow). η is the plastic's Cross-WLF
   viscosity at the melt temperature, averaged over the profile exactly (Rabinowitsch), so thinning by shear counts.
3. The front: every corner of the mesh owns a piece of the volume. The melt goes in at a constant rate; pieces fill, the
   part of the mesh with melt grows. At 99 % the pressure is held instead of the rate (guess: a usual switch-over).
   Pressure above the machine's limit: the limit is held, the melt slows down, and may stop: a **short shot**.
4. Cold layer: the smaller of two textbook layers, a still melt cooling against the wall (it grows with time) and a
   flowing one (it stops growing). The melt gets thicker through it, and stands still below the plastic's ejection temperature.
   Shearing warms the melt: the pressure it has lost says by how much (one number, 1.33, was set against our own full solution of
   flow, conduction and shearing across a wall, `unit/molding_reference.py`).
5. After it: weld lines where fronts meet, last places by how much later they fill than their surroundings, cooling time
   of a plate with the local thickness, clamp force = pressure over the area seen along the opening direction.

It runs in a background thread and can be stopped. A place in the program: a `Side` of the solve like the heat studies,
with the solver step replaced.

## Left out (said in the program)

Runner, sprue and gate losses, packing, shrinkage, warping, sink marks, fibres, inertia and gravity (jetting), several bodies or inserts, cooling channels. Loads, constraints, contacts and
gravity have no place in this study: greyed with that reason.

## Proof

Against formulas, in unit tests (made-up meshes) and headless (real parts through Gmsh): pressure in a strip and in a disc
for a power-law melt; a round bar; two legs of different thickness (which is ahead, and how far); two gates (the
weld in the middle); a hole (weld behind it); cooling time of a plate; volume in = volume filled at all times; mass; a finer
mesh changes little. Every error is written in the parity page. No measured molding is compared: that is why it is an estimate, and the program says that a pressure can easily be off by 30 %.

## Guesses

Switch-over at 99 %; the limits of the confidence colours; the automatic injection time (the time with the least pressure for a
channel of the part's length and thickness, not faster than the plastic's shear rate allows); the opening direction when none is
chosen (the direction in which the part is seen largest).
