# Fusion Event Simulation and Quasi-static Event Simulation: behaviour spec for Fission 180

Black-box documentation research, done 2026-12-23, for outline §7.18. It covers the **dynamic**
Event Simulation (drops, impacts) and the **Quasi-static** Event Simulation (snap fits, pressing).
Command names, labels and defaults are recorded as facts; the wording and icons in Fission 180 are
our own. What all studies share (browser, Pre-check, legend, mesh) is in `fusion-simulation.md`.

**Source tags** (same system, but the numbers are local to this file): **A[n]** Autodesk help,
support article, blog or class handout; **F[n]** Autodesk forum, often Autodesk staff; **T[n]** other
published source; **C** calculated here; **G** guess, or a recommended Fission 180 choice.
**G (mem)** is from memory and was not found in a source. A row with an A or F tag is confirmed by
that source; a row with only G is not a Fusion fact.

**Research limits.** help.autodesk.com and autodesk.com cannot be opened from here, so every fact
comes from search summaries of the cited pages (98 searches), not from the pages themselves.
Exact capital letters, the order of fields, and curves that Fusion shows only as pictures are
not confirmed. §8 lists what is still open.

## 1. The two studies side by side

| Topic | Dynamic Event Simulation | Quasi-static Event Simulation | Src |
|---|---|---|---|
| For | Short events where speed and mass matter: drops, impacts, a club hitting a ball | Slow events with large bending, changing contact and yielding: snap fits, pressing, crushing | A[1] A[2] A[16] |
| Solver | Autodesk Explicit (central difference); not Nastran | The same solver, run so slowly that inertia hardly matters | A[3] F[1] |
| Older form | One study type with a **Movement** choice: *Dynamic (considers inertia)* | *Quasi-static (no inertia)*. Now a separate tile in New Study | A[4] A[5] A[2] |
| Length of the event | You set **Total Event Duration** | You do not set one. The solver finds it | A[1] A[2] |
| Curve axis | Real time in seconds; must end at the Total Event Duration | **Steps**; pseudo-time | A[1] A[6] A[7] |
| Velocities | Initial Linear / Angular Velocity | Not available | A[8] |
| Prescribed motion | Displacement or velocity; rotation as angle, velocity or acceleration | Displacement or angle only | A[9] A[10] A[11] |
| Damping | Rayleigh, optional | No Damping tab | A[12] |
| Results only here | Velocity, Acceleration | none | A[13] |
| Held-down rule | Loose bodies are allowed. Pre-check's rigid-body warnings can be ignored | Same solver, so the same (G) | A[14] |
| Cost in Fusion | 6 tokens, cloud, at most 12 hours | same (G: the page lists only "Event Simulation") | A[15] A[17] |

## 2. Study Settings

Opened from the gear in New Study, from Manage > Settings, or by right-clicking the study (A[12]).

| Tab | Field | Default | Study | Src | Notes |
|---|---|---|---|---|---|
| General | **Total Event Duration** | **0.001 s** | Dynamic | A[1] | All curves must have the same length. |
| General | **Number of Result Intervals** | Not found. 20 is used in two examples, 12 in the snap-fit tutorial | Dynamic | A[1] A[18] A[19] A[20] | Only sets how many snapshots are saved, not the solver step (A[21] F[2]). *n* intervals give *n* + 1 sets: start plus *n* (A[20]). |
| General | **Number of Result Intervals per Step** | **10** | Quasi-static | A[2] A[7] | 3 steps × 25 intervals = 75 results (A[6]). |
| General | Remove rigid body modes, Contact Tolerance | not found | both | G | Probably absent; an explicit solver does not need the first. |
| Mesh | Size (model-based or absolute) | as in Static Stress (G) | both | A[2] A[20] | Built at solve time if not made. Tutorials use absolute sizes. |
| Mesh | Element Order, Curved Mesh Elements | **Parabolic**, curved on (2018 handout) | both | A[18] A[22] | Autodesk's own example reports Tet10 elements. |
| Damping | **Rayleigh Damping** checkbox; mass factor **Alpha**, stiffness factor **Beta** | Off. Values not found | Dynamic | A[12] A[17] F[3] | Beta shortens the time step, Alpha does not (A[23]). Beta above 0.002 is named as a likely cause of hitting the time limit (A[17]). |
| Result Output | Checkboxes for which results to save | not found | both | A[12] A[13] | Must be ticked **before** solving. A user missed Reactions because it was off (F[4]). |
| none | Time step, mass scaling | automatic | both | F[2] A[24] | No setting was found for either. An Autodesk article shows automatic mass scaling in the solver log, limited to about 1 % added mass in its example (A[24]). |

**How quasi-static finds the duration.** Confirmed: it repeats the run, normally 2 trials, rarely 3
or 4 (A[7]). The first trial lasts about 1000 stable time steps; the next is chosen from the energy
history so that kinetic energy stays under **2 % of internal energy** (time-averaged). Snap-through
tends to need a third trial (F[5], Autodesk staff). All curves are stretched to that duration (A[4]).
Autodesk's sister product aims for 1 %, lengthens by 5 to 20 times per trial, and replaces each
straight ramp by an **S-shaped** one with zero speed at both ends (A[25], Inventor Nastran). Whether
Fusion does the same is not confirmed.

## 3. Constraints, loads and time curves

### 3.1 Constraints

| Command | Behaviour | Src |
|---|---|---|
| **Fixed** (Structural Constraints) | On a rigid body, one click takes the whole body and offers **Ux Uy Uz Rx Ry Rz**, all on by default. On a flexible body: Ux Uy Uz. | A[9] A[14] |
| Pin, Frictionless, Prescribed Displacement, Remote | Offered for structural studies in general; not confirmed for event studies | A[26] G |
| **Prescribed Translation** | Targets **faces, edges, vertices or rigid bodies**. Object Type starts on Faces. Constraint Type: Displacement (both studies) or Velocity (dynamic). Direction Type: Components (x, y, z) among others. One to three axes; each switched-on axis has a Magnitude. | A[9] A[10] A[27] |
| | An axis switched on with **0 is held**; an axis switched off is free. | A[9] |
| | **OK stays disabled until a multiplier curve is defined.** | A[27] |
| **Prescribed Rotation** | **Rigid bodies only.** Constraint Type: Angle, Rotational Velocity, Rotational Acceleration; quasi-static: Angle only. Then pick an axis component. A user reports that the axis position cannot be chosen (F[6]); through the centre of mass is G. | A[11] F[6] |
| **Rigid Bodies** (own panel in Setup) | Pick bodies. They move and turn but do not deform: 6 degrees of freedom at the centre of gravity, still meshed, still in contact, no stress or strain. Rigid elements do not limit the time step. | A[28] A[29] A[24] |

Prescribed movements are **constraints, not loads**, in Fusion's browser and toolbar (A[10]).

### 3.2 Loads

| Command | Behaviour | Src |
|---|---|---|
| **Transient Loads** | One dialog. Pick faces or edges, then type: **Transient Force** or **Transient Pressure**; direction type (force only; pressure is always normal to the face); magnitude; **Time Dependent** checkbox; Multiplier Curve icon. | A[30] A[31] |
| Without Time Dependent | Full load at time 0, then constant: a sudden shock (factor 2, see R9). | A[32] |
| Label in quasi-static | The checkbox is called **Step Dependent** on the quasi-static help page | A[2] |
| Moment, Bearing, Remote, Hydrostatic | Not found for event studies | G: grey them |
| **Initial Linear Velocity** | Dynamic only. Several bodies; a body can have only one. X, Y, Z components in global axes; own unit choice. | A[8] A[33] |
| **Initial Angular Velocity** | Dynamic only. Bodies, magnitude, **Location Reference** (axis position: an edge or round body), **Direction Reference** (a face), flip. | A[8] A[34] |
| **Gravity** | One old accepted forum answer says it is **on by default** in Event Simulation. The drop-test article nevertheless tells the user to switch it on. | F[7] A[21] |
| Point mass | Usable in both studies; its weight needs gravity | A[35] |

### 3.3 Multiplier curve dialog

| Item | Behaviour | Src |
|---|---|---|
| Opened by | Curve icon at the bottom of the prescribed-movement or load dialog | A[2] A[30] |
| Dynamic columns | **Time** and **Multiplier**, one row per point, straight lines between points | A[14]; interpolation from the older Simulation Mechanical editor (T[1]) |
| Quasi-static | A curve over **steps**. Default **1 step, linear 0 to 1**. Load, then unload = 2 steps. | A[32] |
| Below the plot | An equation type with constants can be chosen | A[30] |
| Value used | magnitude × multiplier | A[14] |
| Different numbers of steps | The highest count is used; shorter curves have their last step stretched linearly | A[6] |
| Example, dynamic | Pusher at 41 000 mm/s: (0, 1), (0.0005, 1), (0.001, 0) | A[14] |
| Example, quasi-static | -1.60 mm: step 1 to full, step 2 back to 1.2 mm (multiplier 0.75) | A[10] |
| Add/delete row, CSV import | Exists in Simulation Mechanical (Time, Multiplier); Fusion not confirmed | T[1] G |

## 4. Contacts and materials

| Topic | Behaviour | Src |
|---|---|---|
| **Global Contacts** dialog | **Global Separation Contact: on. Default Friction Coefficient** (value not found; tutorial types 0.3). **Proximity Bonded Contact: off**; when on it has a Proximity Distance and overrides separation. **Allow Self Contact: on.** Button **Generate**. | A[36] A[37] A[14] F[8] |
| Scope | Pairs are **between bodies**, never between picked faces | A[10] |
| Not automatic | The user must run Global Contacts. Without it, bodies pass through each other. | A[38] F[9] A[39] |
| **Contacts Manager** | A **matrix** of all body pairs, including each body with itself. Click cells to suppress pairs and save time. | A[40] A[14] |
| Bonded pair | A bonded pair can be changed to Separation (named fix when parts pass through) | A[39] |
| Manual face contacts, Sliding, Rough | Not found for event studies. One forum reply suggests a manual contact for self-contact. | G; F[10] |
| Materials | Study Materials, with the "Fusion Nonlinear Material Library". Plastic (yielding) and hyperelastic (2-constant Mooney-Rivlin, user-made) work. **Nonlinear > Elastic is not supported.** Hollow-sphere check uses perfect plasticity. | A[1] A[41] A[42] A[43] |
| **Element Deletion Criteria** (Manage) | Pick bodies; Negative Volume, Effective Strain, Equivalent Plastic Strain, Principal Strain, each strain with a limit. Off unless set (G). Autodesk's projectile sample uses 25 %. | A[44] F[1] |
| Strain-rate effects, restitution setting | Not found | G: neither exists |

## 5. Results

| Topic | Behaviour | Src |
|---|---|---|
| Both studies | Stress, Displacement, Strain (incl. plastic), Contact forces, Reactions, Applied loads | A[13] |
| Dynamic only | Velocity, Acceleration | A[13] |
| Safety factor | Not in the event result list | A[13]; absence is G |
| Deformation | Shown at actual size | `fusion-simulation.md` A[51] |
| **Step** slider | Next to the legend. Shows step **numbers**, not time; fractions are interpolated; arrows go to whole steps. Users ask for time instead. | A[45] F[11] F[12] |
| **2D chart** button | Opens **Transient Results Plot**: maximum of the chosen result over the steps; a blue marker; **Synchronize** links it to the slider. | A[19] A[46] |
| Animate | Event results can be animated; at most 100 steps. Tutorial advises fixing the legend range first. | A[47] A[48] |
| Reaction curves | Weak spot. Old posts: only node by node, no summed curve, no total contact force; exported to a spreadsheet. **Reactions of a fixed rigid body come out as 0** (confirmed by staff). | F[5] F[13] F[14] |
| Energies | Only as text in Solver Data: kinetic, internal, viscous, external work, total per increment. Total = kinetic + internal + viscous - external work; it should stay constant. No built-in plot. | F[15] F[16] |

A total-force curve and an energy chart would therefore be a deliberate improvement: push-in force
over depth is the number a snap-fit user wants, and the energy ratio shows if a run can be trusted.

## 6. Typical set-ups, step by step

| | Snap fit, dynamic (A[20] A[9] A[49] A[50]) | Crushing a billet, quasi-static (A[51] A[52] A[10] A[48]) | Rolling, dynamic (A[14] A[53] A[34] A[29]) | Drop test, dynamic (A[21]) |
|---|---|---|---|---|
| 1 Study | Duration **0.006 s**, **12** intervals, mesh **3 mm** absolute | **10** intervals per step, mesh **0.25 mm** | Duration = slab length ÷ roller surface speed = 100 / 54 978 = 0.0018, rounded to **0.002 s** | About 0.001 s: model **only the impact**, never the fall |
| 2 Rigid | Stationary half | Base plate | Roller, pusher | Floor (G) |
| 3 Fixed | Rigid half, all six | Base all six; symmetry faces; top plate only free in Y | Pusher free in X; roller held in X Y Z | Floor (G) |
| 4 Drive | Prescribed Translation -10 mm Z on the front face, X and Y on at 0; curve slows at the end and holds 1 ms | Prescribed Translation -1.60 mm Y, 2 steps (down, back to 1.2 mm) | Pusher velocity curve; roller 314.159 rad/s | Gravity on |
| 5 Start | Initial Linear Velocity 3000 mm/s, so the part does not jump from rest | none | Initial velocities equal to the prescribed ones | v = √(2 g × fall); gap = v × duration / 50 |
| 6 Contact | Global Contacts: separation | Global Contacts; suppress self-contact | Friction 0.3; suppress needless pairs | Separation |
| 7 Mesh | Local 1 mm on the locking fingers | none | none | none |
| 8 Look at | Displacement, von Mises, bending stress along the arm | Strain, Displacement, animation | Strain | Stress over time (G) |

- **Ball or projectile:** Initial Linear Velocity on the ball, Global Contacts, plastic materials,
  element deletion 25 % if it should break (F[1]).
- **Press fit:** no Fusion tutorial was found, only a request for a press-fit study (F[17]). G: hub
  fixed at its base, lead-in chamfer, Prescribed Translation on the shaft, friction 0.1 to 0.2,
  quasi-static, 1 step.
- Forum advice for snap fits: start at 0.002 to 0.005 s (F[18] F[19]); refine at the root until the
  force stops changing (F[20]). Holding the pushed-in part and then pulling back is one curve (F[19]).

**Limits and typical failures**

| Symptom | Cause and cure | Src |
|---|---|---|
| Over 12 hours, refused before solving | Shorter event, coarser *smallest* element, Beta 0, less Alpha, quarter model | A[17] F[21] |
| Slow | Time = duration ÷ time step; the step follows the smallest element ÷ sound speed (1 mm steel: 0.193 µs, C) | A[24] F[2] |
| Nothing hits | Bodies start too far apart for the duration. Start them nearly touching. | A[54] F[22] |
| Bodies pass through each other | No Global Contacts, or pair is Bonded | F[9] A[39] |
| Quasi-static: "no internal energy" error | No load path: no contact, a big gap, or no load | F[23] |
| Quasi-static takes long | It is 2 to 4 runs. For speed, use a dynamic study with a short event. | F[24] |
| Stress peaks at the start | Load or motion switched on suddenly. Give a ramp or a matching initial velocity. | A[49] A[32] |

## 7. Textbook reference problems

All numbers were calculated in python (C). Units N, mm, tonne, s, MPa; g = 9.81 m/s². Steel: E 210 000 MPa,
ν 0.3, ρ 7850 kg/m³. The formulas are standard; the tag says if a source for them was found.

| # | Problem and formula | Input | Expected | Study | Src |
|---|---|---|---|---|---|
| R1a | Snap arm, undercut y = 0.67 ε L²/h (exact for a thin beam: 2/3) | L 20, h 2, b 6, Es 1800, ε 0.02 | y = 2.680 (exact 2.667) mm | QS | T[2]; formula G (mem), passes R1c |
| R1b | Deflection force P = b h² Es ε / (6 L) | same | P = 7.200 N (3 E I y / L³ at y = 2.667 gives the same) | QS | same |
| R1c | Mating force W = P (µ + tan α) / (1 - µ tan α) | µ 0.3; α 30° / 45° / 60° | factor 1.061 / 1.857 / 4.230; W = 7.640 / 13.37 / 30.46 N; locks at α ≥ 73.30° | QS | T[2] T[3] |
| R1d | Bayer example: arm tapering to h/2, y = 1.09 ε L²/h | L 19, b 9.5, y 2.4, ε 0.02, Es 1815, µ 0.6, α 30° | h = 3.279; P = 32.53 N; factor 1.801; W = 58.59 N. Guide prints 32.5, 1.8, 58.5 | QS | T[2] confirms L, µ, α, P, W; the other inputs are G (mem) |
| R2 | Press fit, solid shaft, same material (Lamé): p = (Δ/d) E (D² - d²)/(2 D²); F = µ p π d L | d 20, D 40, L 20, Δ 0.02 on diameter, µ 0.15 | p = 78.75 MPa; hoop at bore 131.3; von Mises at bore 183.8; F full 14 840 N, half in 7422 N; hub outside grows 0.0100 mm | QS | T[4] |
| R3a | Block sliding to rest: s = v²/(2 a), a = F_f/m | 0.1 kg, pressed with 1000 N, µ 0.3, 1 m/s | F_f 300 N; stops after 0.3333 ms and 0.1667 mm | Dyn | G (mem) |
| R3b | Same block pushed with 500 N | 1 ms | a = 2000 m/s²; 2.000 m/s; 1.000 mm. At 250 N it must not move | Dyn | G (mem) |
| R3c | Block pushed slowly | 1 kg, only gravity, µ 0.3 | reaction 2.943 N, constant | QS | G (mem) |
| R4 | Elastic bar against a rigid wall: σ = ρ c v, contact 2L/c, c = √(E/ρ) | steel, L 100, 10 × 10, **ν = 0**, 5 m/s | c 5172 m/s; σ 203.0 MPa; force 20 300 N; contact 38.67 µs; greatest shortening 0.09667 mm; leaves at -5 m/s | Dyn | T[5] |
| R5 | Same bar, perfectly plastic, faster than σy/(ρ c) | σy 250 MPa | above 6.157 m/s the wall stress stays at 250 MPa | Dyn | G (mem) |
| R6 | Mass dropped on a spring: factor 1 + √(1 + 2h/δ) | 1 kg, k 100 N/mm, h 100 | hits at 1.401 m/s; δst 0.0981; factor 46.16; δmax 4.529 mm; F 452.9 N, 5.037 ms after touching | Dyn | T[6] |
| R7 | Mass dropped mid-span on a simple beam, δst = m g L³/(48 E I) | 1 kg, h 20, steel 10 × 10, L 200 | k 1050 N/mm; factor 66.44; δmax 0.6207 mm; F 651.8 N; σ 195.5 MPa. With beam mass (17/35): 64.08, 0.5987 mm, 188.6 MPa | Dyn | T[6]; 17/35 is G (mem) |
| R8a | Free fall t = √(2H/g), v = √(2 g H) | 1 m; 0.29 m | 0.4515 s, 4.429 m/s; 0.2432 s, 2.385 m/s (a forum user typed 2.38 for 290 mm, F[22]) | Dyn | A[21] |
| R8b | Bounce: height e² H, time in the air 2 e √(2H/g) | e 0.9, H 1 m | 0.8100 m, 0.8127 s | any | G (mem) |
| R8c | **Fusion's own check 02**: body thrown up | v0y 3.2174 ft/s (980.7 mm/s); 0.2 s, 20 intervals | peak 49.03 mm at 0.1000 s (step 10), back at 0.2000 s; Fusion lists 0 % error | Dyn | A[19] |
| R9 | Suddenly applied load: factor 2; after a straight ramp t_r: 1 + \|sin(π t_r/T)\|/(π t_r/T) | steel bar L 100, 100 MPa end load, ν = 0 | static 0.04762 mm, peak 0.09524 mm at 38.67 µs, T 77.34 µs. Ramp t_r/T of 0.5, 1, 1.5, 5.5, 10.5: 1.637, 1.000, 1.212, 1.058, 1.030. The ramp formula is for one mass on a spring | Dyn | T[6]; ramp G (mem) |
| R10 | Hertz impact: δ = (15 m v²/(16 √R E*))^0.4; F = 4/3 E* √R δ^1.5; t = 2.943 δ/v | steel ball R 10 (32.88 g), 0.1 m/s, **rigid** floor, E* 230 800 | δ 0.002820 mm; F 145.7 N; contact radius 0.1679 mm; p0 2467 MPa; t 83.01 µs | Dyn | T[7] |
| | same, steel floor, E* 115 400 | 0.1 m/s; 1 m/s | δ 0.003721, F 110.4 N, t 109.5 µs; δ 0.02348, F 1750 N, t 69.11 µs | Dyn | T[7] |
| R11 | Ball energy: kinetic + internal - external work constant; equal balls swap speeds | the ball of R10 at 1 m/s | 16.44 mJ before and after, elastic; only a little stays as vibration | Dyn | F[15] |
| R12 | Taylor bar, copper, 80 µs | L 32.4, R 3.2, 227 m/s, ρ 8930, E 117 000, ν 0.35, σy 400, hardening 100 | start 9.308 g, 239.8 J. Final length 21.66, foot radius 7.02 mm (Kamoulakos 1990, NAFEMS / DYNA3D, frictionless wall): **second-hand, from search results; the paper itself was not seen**. Run once through the product (2026-12-24, usual mesh, 1344 nodes, 74 s): results only to 12 of 80 µs, so not compared | Dyn | T[8] for the inputs |
| R13 | **Fusion's own check 01**: thick sphere, pressure inside, no hardening. First yield p = 2/3 σy (1 - a³/b³); all plastic p = 2 σy ln(b/a) | a 2 in, b 4 in, E 30e6 psi, ν 0.29, σy 36 000 psi, 1/16 model | 21 000 psi (144.8 MPa), bore moves 0.02835 mm; 49 910 psi (344.1 MPa), bore moves 0.3108 mm. Fusion lists errors of 0.19 % and -3.14 % | Dyn, QS | A[19] A[43]; formulas G (mem) |

**Notes for the tests**

- **R1:** the formulas are for a thin beam on a stiff wall. A real clip on a soft wall bends more
  easily; BASF adds a factor for that (T[3]). Test with a rigid base and L/h ≥ 10. First natural
  period of this arm (ρ 1200): 1.011 ms, so a quasi-static run should last well over 10 ms.
- **R2:** the formula ignores the peaks at both hub ends (T[4]). Read the pressure at mid-length.
- **R4, R9:** ν = 0 and side faces free, otherwise the bar is not a one-dimensional problem. The step
  in stress will ring; compare the plateau average, the contact time and the total force.
- **R10:** linear elastic material only; real steel would yield at this pressure. The contact radius
  is 0.17 mm, so the mesh there must be about 0.03 mm, or use a softer or larger ball. T[7] prints
  2.868 (M²/(R V E²))^0.2; this is the same formula, since 2.943 × (15/16)^0.4 = 2.868.
- **R12:** Abaqus publishes the same bar with σy 314 MPa and no hardening (T[8]); do not mix the two.
- **Good first set:** R8c, R6, R4, R9, R3 (dynamic) and R1, R2, R13 (quasi-static). They cover
  gravity, contact, waves, friction, plasticity and energy, and none needs a fine mesh.

## 8. Not confirmed

| Question | Best guess for Fission 180 (G) |
|---|---|
| Default friction coefficient | 0.1, shown in the dialog |
| Default Number of Result Intervals (dynamic) | 20 |
| Alpha and Beta defaults | both 0, box unticked |
| Which Result Output boxes start ticked | all on; include Reactions |
| Is gravity on in a new event study? | Dynamic: on, shown in the browser. Quasi-static: off |
| Column titles in the quasi-static curve table | Step and Multiplier |
| Does Fusion smooth ramps (S-curve)? | Smooth quasi-static ramps, keep dynamic curves exactly as typed |
| Structural constraints and loads beyond §3 | Fixed, Frictionless, Prescribed Translation / Rotation only; grey the rest with the reason |
| Rotation axis of Prescribed Rotation | let the user pick an edge or round face; default through the centre of mass |
| Exact layout, icons, tab order | needs screenshots from Luca's Fusion: both Settings dialogs, Global Contacts, Prescribed Translation and the curve dialog |

## References

FS = https://help.autodesk.com/cloudhelp/ENU/Fusion-Simulate/files ; FV = https://help.autodesk.com/view/fusion360/ENU/?guid= ; SUP = https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles ; AU = https://static.au-uw2-prd.autodesk.com ; FO = https://forums.autodesk.com/t5

- A[1] FS/PRE-HOW-TO.htm · [2] FS/EVENTSIM-QUASISTATIC-TASK.htm · [3] FS/SIM-QUASiSTATIC-THEORY-CONCEPT.htm · [4] Fusion blog, https://www.autodesk.com/products/fusion-360/blog/?p=13263 · [5] FV EVENTSIM-INITIAL-VEL-CONCEPT · [6] FS/EVENTSIM-QS-MULTISTEP-CURVE-CONCEPT.htm · [7] FS/SIM-QUASISTATIC-ANALYSIS-CONCEPT.htm · [8] FS/EVENTSIM-INITIAL-VEL-CONCEPT.htm · [9] FS/GUID-B14DCA9A-B8A1-46A4-BB7E-AC6C334AC96F.htm · [10] FS/SIM-TUT-10-QS-PRESC-TRNSLN-CNTCTS.htm
- A[11] FS/SIM-PRESC-ROTATION-CONSTRAINTS-TASK.htm · [12] FS/GUID-6C601D7C-4329-4E4C-BFFF-DF4B1089EEA9.htm · [13] FS/SIM-EVENT-SIM-RESULTS-CONCEPT.htm · [14] FS/EVENTSIM-TUT-2-3-CONSTRAINTS.htm and EVENTSIM-TUT-2-6-ROLLER.htm · [15] https://help.autodesk.com/cloudhelp/ENU/Fusion-CloudCredits/files/GUID-97268379-A0C4-4426-8929-2FB3F3FB439C.htm · [16] FS/SIM-EVENT-SIM-STUDY-CONCEPT.htm · [17] SUP/Fusion-360-Simulation-Event-Simulation-fails-with-error-message-This-Event-Simulation-model-will-exceed-the-allocated-Tech-Preview-run-time-limit-of-12-hours.html
- A[18] AU/MFG323727-L_Class_Handout_MFG323727L_Ebot_NdipAgbor.pdf · [19] FS/GUID-3134F9C7-CBC9-4D39-BB88-E265880FBF66.htm (check 02) and GUID-825BE7D0-DA38-4185-8476-A2B7AFEA8AD5.htm · [20] FS/GUID-7D8E4F72-0F74-4DBF-A204-AF3FCB44FE3A.htm · [21] SUP/How-to-create-a-drop-test-using-Event-Simulation-in-Fusion-360.html · [22] AU/Class_Handout_MFG322235_Lee_Taylor.pdf · [23] AU/Class_Presentation_IM501270_Enhance_a_Generative_Design_Model_with_Event_Simulation_in_Autodesk_Fusion_360-IM501270.pdf · [24] SUP/Explicit-Dynamic-analysis-run-time-is-long-in-Nastran.html
- A[25] (Inventor Nastran) https://help.autodesk.com/cloudhelp/2026/ENU/NINCAD-SelfTraining/files/GUID-A7A2B970-91D0-4E4B-BE81-F5D6E27DEFA0.htm · [26] FS/SIM-STRUCTURAL-CONSTRAINTS-CONCEPT.htm · [27] FS/SIM-PRESCRIBED-MOVEMENT-CONCEPT.htm · [28] FV EVENTSIM-QS-RIGID-BODIES-CPT · [29] FS/EVENTSIM-TUT-2-2-RIGID-BODY.htm · [30] FS/GUID-C124B6DA-E0FE-4EF0-BB5C-3CA26F2891FB.htm · [31] FS/SIM-FORCE-LOAD-CONCEPT.htm, SIM-PRESSURE-LOAD-CONCEPT.htm · [32] FS/SIM-TRANSIENT-LOADS-CONCEPT.htm, EVENTSIM-DYN-MULTIPLIER-CURVE-CONCEPT.htm, EVENTSIM-MULTIPLIER-CURVE-CONCEPT.htm
- A[33] FS/SIM-INITIAL-LINEAR-VEL-TASK.htm · [34] FS/EVENTSIM-TUT-2-5-ROLLER.htm · [35] FS/SIM-POINT-MASS-CONCEPT.htm · [36] FS/EVENT-SIM-GLOBAL-CONTACTS-CONCEPT.htm · [37] FS/PRE-EVENT-SIM-CONTACTS.htm · [38] FS/SIM-CONTACT-TYPES.htm · [39] SUP/Dynamic-event-simulation-models-pass-through-one-another-in-Fusion.html · [40] FS/SIM-EVENT-SIM-CONTACT-MANAGER-CONCEPT.htm, SIM-EVENT-SIM-CONTACT-MGR-TASK.htm · [41] FS/GUID-9168B607-25C9-4F54-B22F-C984C7D7080F.htm · [42] FS/SIM-HYPERELASTIC-MATERIALS-CONCEPT.htm · [43] FS/GUID-42F00CE0-5125-4876-B37E-459C339A6A4E.htm (check 01)
- A[44] FS/SIM-ELEMENT-DELETION-TASK.htm, SIM-ELEMENT-DELETION-CPT.htm · [45] FV GUID-F5EEE116-956B-47AE-89B5-EDB73708344E · [46] FS/GUID-FA2A41EA-51FB-4ED8-93B0-237CF7B9BF1D.htm · [47] FV SIM-ANIMATE-CONCEPT · [48] FS/SIM-TUT-10-QS-SLVE-RSLTS.htm · [49] FS/GUID-C15DC2D9-C71A-45C4-A561-DC6A40D35388.htm · [50] https://app.learn-one.autodesk.com/learn/ondemand/tutorial/event-simulation-overview · [51] FS/SIM-TUT-10-QS-NEW.htm · [52] FS/SIM-TUT-10-QS-CONSTRAINTS.htm · [53] FS/EVENTSIM-TUT-2-1-NEW-STUDY.htm · [54] FS/SIM-DYN-ES-RED-DURATN-CONCEPT.htm
- F (FO/fusion-design-validate-document/ unless noted): [1] getting-to-know-the-event-simulation-study-type-in-fusion-360/td-p/6681378 · [2] event-simulations-time-step/m-p/8300252 · [3] damping-in-fusion-360/td-p/8354582 · [4] FO/fusion-support-forum/event-simulation-not-working-as-expected/td-p/7460972 · [5] reaction-force-0-when-it-shouldn-t-be/td-p/10185490 · [6] event-simulation-prescribed-rotation-defines-an-arbitrary/td-p/12012544 · [7] event-simulation-friction/td-p/6718380 · [8] simulation-how-to-go-about-this/td-p/6726847 (one of several threads in that search) · [9] event-simulation-body-passes-through/td-p/9453820 · [10] FO/fusion-support-forum/body-goes-through-itself-when-simulating/td-p/12692460 · [11] FO/fusion-360-ideastation-archived/plot-load-in-event-simulation/m-p/6911515 · [12] FO/fusion-support/transient-results-plot-window-curve-display-bug/td-p/7054901
- F[13] FO/fusion-360-design-validate/fusion-360-event-simulation-reaction-forces/td-p/7442270 · [14] simulation-total-force-from-contact-surface/td-p/9877911 · [15] simulation-is-pretending-to-work/td-p/8824885 · [16] FO/fusion-support-forum/event-simulation-for-vertical-load-test/td-p/7055526 · [17] FO/fusion-360-ideastation-archived/shrink-fit-press-fit-calculation/idi-p/8683790 · [18] food-seed-clip-closed-event-simulation/td-p/6775704 · [19] quick-start-for-event-simulation/td-p/6680654 · [20] displacement-simulation-with-load/td-p/9968681 · [21] simulation-help-run-time/m-p/9004116 · [22] dynamic-event-stimulation/m-p/12834801 · [23] FO/fusion-support-forum/having-issues-with-dynamic-event-and-quasi-static-simulations/td-p/13872265 · [24] FO/fusion-360-design-validate/simulation-event-simulation/td-p/9607044
- T[1] Simulation Mechanical 2017, Load Curve Editor: https://help.autodesk.com/cloudhelp/2017/ENU/SimMech-UsersGuide/files/GUID-6CBDB5E4-1227-4F6A-B204-CDD96594105B.htm · [2] Bayer/Covestro, Snap-Fit Joints for Plastics: https://fab.cba.mit.edu/classes/S62.12/people/vernelle.noel/Plastic_Snap_fit_design.pdf · [3] BASF Snap-Fit Design Manual (W = P tan(α + β), µ = tan β): https://www.scribd.com/doc/267851914/Snap-Fit-Design-Manual · [4] press fit F = π µ p d l: https://mdpi.com/2076-3417/11/23/11428 ; Autodesk Inventor press-fit formulas: https://help.autodesk.com/cloudhelp/2026/ENU/Inventor-Help/files/GUID-6411393F-5391-467D-8234-D14DD8B5348C.htm ; end peaks: https://msp.org/jomms/2018/13-3/jomms-v13-n3-p03-s.pdf
- T[5] bar on rigid wall, 2L/c and ρ c v A: https://arxiv.org/pdf/2606.01355 · [6] impact factor, 2 at h = 0: https://www.mechref.org/mf/Impact · [7] Hertz impact: found in a sphere-plane collision paper in the search results, probably https://arxiv.org/pdf/1306.4952 ; F-δ law: https://arxiv.org/pdf/1706.07541 ; original to check: Johnson, Contact Mechanics, ch. 11 · [8] Taylor bar inputs: https://arxiv.org/pdf/2602.15149 ; Abaqus version: https://abaqus-docs.mit.edu/2017/English/SIMACAEBMKRefMap/simabmk-c-rodimpact.htm
