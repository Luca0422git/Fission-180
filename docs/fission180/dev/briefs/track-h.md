# Track H: the studies that follow a model step by step (spec)

Luca, 2026-12-23: "Build the remaining simulation studies": Nonlinear Static Stress, Quasi-Static Event
Simulation, Event Simulation, and Injection Molding as an estimate. For the release after beta.6.0, on
`next/simulation`. Rules: `tracks.md`. Injection Molding has its own spec: `track-h4-molding.md`.

What Fusion does: `../research/fusion-nonlinear.md`, `../research/fusion-event.md`. How the solver was
measured: `../research/calculix-contact.md`, `../research/calculix-dynamics.md`.

## What the three share

One engine (`simulation_nonlinear.py`, rules in `simulation_nonlinear_core.py`), one kind of result: a
row of **moments** ("t0" ... "tN"), each a result set of its own on one mesh, shown with the slider that
Heat over Time has. The summary of a solve:

| Key | What |
|---|---|
| `moments` | `[{number, seconds, share, label, falling, off, displacement, von_mises, plastic, safety, reactions {label: [x, y, z]}}]` |
| `spans` | `{result: [lowest, highest]}` over all moments: one color scale for the whole movement |
| `stepped` | the study type; `end`, `reached` (the time it could be followed to) |
| `yields_at`, `can_yield`, `contact`, `tries` | for the sentences (`nl.sentences`, `nl.short`) |

- Large movement is what these studies mean: no switch for it (Fusion has none).
- A solve that stops early **keeps what it reached** and says how far it came (Fusion returns nothing).
- The results are drawn at **true size** (Actual) by default.
- Extra result: **Equivalent Plastic Strain** (`plastic_strain`), under Strain. Ours: Fusion shows none here.
- Safety factor as in Static Stress: yield strength / von Mises stress. First shown: Displacement.
- No adaptive refinement; no lattices, 3D-printed bodies, Rigid or Bolt Connectors (a sentence says so).

## H1. Nonlinear Static Stress

| Where | What | Key |
|---|---|---|
| Study Settings > General | **Number of Steps**, 10 (1 to 1000; at most 100 are kept) | `steps` |
| the same, "Load curve" (ours) | Comes on evenly / Comes on, then off again / Table | `load_curve`, `load_table` |
| a load's or Prescribed Displacement's dialog (ours) | "Follows the study" or its own table | item data `curve` (`steps.set_item_curve`) |
| Study Materials | **Advanced Properties** per body: From the material, Elastic, Elasto-Plastic (Bi-linear), Plastic (table), Neo-Hookean, Mooney-Rivlin | study data `behaviours` (`steps.set_choice`) |

- Numbers: Yield Strength and Tangent Modulus; or true stress against plastic strain; or C10, C01, D1
  (D1 = 2/K; a person who comes from Fusion is told that Fusion's D1 is K/2).
- "From the material": a metal or plastic with a yield strength yields there. How much stronger it gets
  comes from its tensile strength and its strain at break when the library has both, else it stretches at
  the same stress. A very soft, nearly incompressible material is a rubber. The study says which.
- Pins, Remotes, Moments and Remote Forces make their face one stiff piece, which then turns as far as it
  likes. A note says so.

Proof (headless `sim_nonlinear_check.py`): the elastica, a strip rolled by a moment, a lever on a pin, a
beam bent past yield and let go, a bar with a tangent modulus, a thick ball's collapse pressure, rubber
pulled and pressed; with contact: Hertz, a pressed-on ring, a block that slides.

## H2. Quasi-Static Event Simulation

The same engine with inertia off, for parts that meet and slide: a snap hook, a pressed-in pin.
Settings > General: Number of Result Intervals (10, per step). Prescribed Translation (Displacement along
an axis, its curve) and Prescribed Rotation (angle). Contacts: Global Contacts with one friction value,
found with Generate; parts that do not touch yet can meet. Steps come from the curves.
Proof: snap hook against the beam formula, press fit against Lamé, friction against μN.

## H3. Event Simulation

The same with inertia: Total Event Duration (0.001 s), Number of Result Intervals, Initial Linear and
Angular Velocity, rigid bodies as walls and floors, damping. Results get Velocity and Acceleration. A
helper makes a **drop test** (height -> speed `sqrt(2 g h)`, the part just above the floor).
Proof: a bar hitting a wall (stress ρcv, contact time 2L/c), a dropped ball against Hertz, a mass on a
spring, energy kept.

## Never faked

A type is greyed with its reason until its own proof is green: `STUDY_TYPES` in `simulation_core.py`. What
a study cannot take (an item, a material, a body) stops the solve with a sentence that names it. What is
only approximate is a note in the results.
