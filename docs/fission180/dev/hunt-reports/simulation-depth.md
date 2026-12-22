# Parity report: the SIMULATION workspace in depth (simulation-depth)

Branch `parity/configurations`. The question: dialog by dialog, what does Fusion document for its
Simulation workspace that ours has not, has thinner, or gets wrong? How Fusion does it, with a source
for each line: `docs/fission180/dev/research/fusion-simulation.md`. What was already there:
`docs/fission180/parity/simulation.md`. The rule for the order: a result that looks fine while a
support, a load or a unit is wrong comes first, then what a person meets most often.

Scope: the outline (7.18) allows the **Static Stress** study only. The ten other study types Fusion
lists stay greyed, on purpose.

## Next

Nothing open. What is left on purpose, and why:

- A pressure on a face that a glued body partly covers acts on the part that is free: a pressure cannot reach what is
  covered. The results say so. (What Fusion does was not found.)
- Manual Contacts are between two bodies, wherever they meet, not between two faces: no source says Fusion's are;
  Split Body gives each part of a body a contact of its own.
- Compare has one legend for all studies: the same colour is the same value everywhere, and each study's tag has its
  own least and largest value.
- Thermal stress, buckling and modal frequencies: the outline allows Static Stress only.

Closed in the closing round (2026-12-22): **shear strains** (Strain > Shear XY, YZ, ZX: shear stress / G at every
node, `sim_depth.shear_strain`); **the animation as a video** (MP4 beside GIF and WebP; Fusion's .webm would need
another encoder).

## Faults: a result that looked fine and was not

H = `headless/sim_depth.py` (real FreeCAD and CalculiX, every number worked out by hand), G = the
scenario `sim_new_loads` (real clicks), U = unit tests without FreeCAD.

| # | What happened | Now | Check |
|---|---|---|---|
| 1 | "1,000 N" typed was **1 N**, "5 MN" was 5 mN; kg taken for a force | "1,000" is refused with a question (1000 or 1.0?), MN is meganewton, kg points to kgf. Same rule for material strengths and density. Sums such as "100 + 50 N" work | U `test_simulation_setup_core`, H |
| 2 | Nothing compared the loads asked for with what the supports took | After every solve the two are added up, force and moment, from the design itself (not from the mesh). More than 2 % apart: the result says so in red, the safety factor is no longer called fine, and the report and the AI say it too | H A, U `test_simulation_balance` |
| 3 | A part that moved a third of its own length got no word (a linear study is wrong there) | A note above 10 % of the size, a doubt above 20 % | H, U |
| 4 | Bodies the active configuration hides were still in the study and made it stiffer | Left out | H |
| 5 | A load given as an **Angle from a face** kept its old direction when its component was turned: the results balanced and were wrong | It turns with the face, in the solve, the arrows, Load Case Attributes and the AI | H H (failed before) |
| 6 | Study Materials' OK, with a body hidden by its eye, fixed the list of bodies: one added later was silently not in the study | The list stays open as long as every body is ticked | G D |
| 7 | Offset Bonded touching a support: the reaction could be thousands of N off (CalculiX adds its glue forces) | The stresses are right; a note says the reaction is not | H |

| 8 | "Linear" elements: the pre-check warned, but the result called the safety factor fine with a bending stress **75 % too low** | The result, the report and the AI say it is not to be trusted | H I |

Found in my own new code before it was finished: two of the four sides of an element listed their
middle points in the wrong order, so a load that differs over a face landed up to 0.15 mm beside its
place. A new unit test (`test_simulation_io.FaceLoads`) looks at all four sides; it fails on the old
order.

## What was missing or thinner

| # | Option | Ours before | Now | Check against a hand calculation |
|---|---|---|---|---|
| 1 | Reaction Force: units, moments | N only, forces only | the design's units, the moment about the middle of what each constraint holds, a table of what the loads give, and a sentence whether they match; opens wide enough for every column | H A; G E: 0.4707 N and 6.28 N mm, 100 N and 1000 N mm |
| 2 | Safety factor basis | one per study | per body, as Fusion's rows; one box still sets all; results, report, pre-check and the AI follow | H G: yield / von Mises and ultimate / 1st principal in one study; G D with Undo and Redo |
| 3 | Force: **Limit Target** | not there | a circle of a radius about a point of the face, for Angle or Vector; refused when it misses the face | H F: 50 N at x 80: 4000 N mm; half over the edge: 4 r / (3 pi) in from it |
| 4 | **Hydrostatic Pressure** | greyed | density, which way is down, a point of the surface (starts at the top of the picked faces); nothing above the surface; refused when all is dry | H F: density x g x h² / 2 x width = 4.903 N at a third of the height; half full a quarter of it |
| 5 | **Remote Moment** | greyed | built. No point is asked for: a pure moment turns the same wherever its axis stands | H F: 800 N mm |
| 6 | **Manual Contacts** | greyed | a type, two bodies clicked in the 3D view, friction, penetration; bodies with a gap can only be glued (Offset Bonded), any other type is refused with the distance. The pair is in the Contact Manager with the others | `sim_manual_contacts` (25 checks) |
| 7 | **Remote** constraint | greyed | faces held as a whole from a point: Ux Uy Uz, Rx Ry Rz, the point. **The fields are our own choice**, those of Remote Force and Remote Moment put together: no source gives Fusion's | the table below; H K; `sim_remote_bearing` |
| 8 | Bearing Load by **Reference** and **Angle** | a vector only | a flat face or a straight edge gives the direction and it follows them; an angle counts from straight across the hole; a lost face is refused | H J; `sim_remote_bearing` |
| 9 | Report | no solve notes, fixed units | prints the solve's notes and the design's units | U `test_simulation_results_core` |
| 10 | AI | - | the new loads, the basis per body, `loads_total`, `loads_arrived`, and the same doubts a person sees | `ai_workspace_simulate` |

Looked at and left alone, because it already does what the sources say: New Study, Study Settings (all
tabs), Fixed / Pin / Frictionless / Prescribed Displacement, Pressure, Moment, Bearing Load, Remote
Force, gravity, the six contact types with their manager, local mesh control, adaptive refinement with its
convergence plot, load cases, the legend with its range, min / max, surface and point probes, slice
planes, deformation scale, animation, Compare, Results Details.

## Against closed formulas

`headless/sim_formulas.py`, run by `unit/test_sim_formulas_freecad.py`: steel, a bar 200 x 10 x 10 mm unless
the row says otherwise. "Default mesh" is what a new study has (elements of 10 % of the size, 10 nodes
each: parabolic); "finer" is 4 %. In brackets how far from the formula.

| Case | Unit | Formula | Default mesh | Finer mesh | 4-node elements |
|---|---|---|---|---|---|
| Force at the tip: sag, F L^3 / 3 E I | mm | 1.6 | 1.591 (-0.6 %) | 1.594 (-0.4 %) | 0.6307 (-60.6 %) |
| Force at the tip: stress, F (L - x) c / I | MPa | 60 | 59.97 (-0.1 %) | 60 (-0.0 %) | 14.98 (-75.0 %) |
| Own weight at 100 g: sag, q L^4 / 8 E I | mm | 0.9297 | 0.9228 (-0.7 %) | 0.9252 (-0.5 %) | 0.3745 (-59.7 %) |
| Hydrostatic, full: sag, q L^4 / 30 E I | mm | 0.6276 | 0.6223 (-0.8 %) | 0.6243 (-0.5 %) | 0.2569 (-59.1 %) |
| Hydrostatic, full: stress, q (L - x)^3 c / 6 L I | MPa | 9.807 | 9.792 (-0.1 %) | 9.798 (-0.1 %) | 2.464 (-74.9 %) |
| Hydrostatic, half full: sag, q a^4 / 30 E I + q a^3 (L - a) / 24 E I | mm | 0.04413 | 0.04357 (-1.3 %) | 0.0438 (-0.8 %) | 0.01878 (-57.4 %) |
| Remote Moment, bending: sag, M L^2 / 2 E I | mm | 2.4 | 2.388 (-0.5 %) | 2.391 (-0.4 %) | 0.913 (-62.0 %) |
| Remote Moment, bending: stress, M c / I | MPa | 120 | 120 (-0.0 %) | 120 (-0.0 %) | 30.01 (-75.0 %) |
| Remote Moment, twist of a shaft: angle, T L / G J | rad | 0.008276 | 0.008303 (+0.3 %) | 0.008277 (+0.0 %) | 0.004985 (-39.8 %) |
| Remote Moment, twist: von Mises on the skin, sqrt(3) T r / J | MPa | 55.13 | 55.5 (+0.7 %) | 55.62 (+0.9 %) | 23.39 (-57.6 %) |
| Limit Target at mid length: sag at the tip, F a^2 (3 L - a) / 6 E I | mm | 1 | 0.9918 (-0.8 %) | 0.9949 (-0.5 %) | 0.4115 (-58.9 %) |
| Remote Force 50 mm past the tip: sag, F L^3 / 3 E I + F d L^2 / 2 E I | mm | 2.2 | 2.188 (-0.5 %) | 2.192 (-0.4 %) | 0.859 (-61.0 %) |
| Point Mass of 10 kg, 50 mm past the tip, with gravity: sag | mm | 2.167 | 2.155 (-0.5 %) | 2.159 (-0.4 %) | 0.8461 (-61.0 %) |
| Remote constraint, all held: sag, F L^3 / 3 E I | mm | 1.6 | 1.603 (+0.2 %) | 1.603 (+0.2 %) | 0.6472 (-59.6 %) |
| Remote hinges beyond both ends: sag in the middle | mm | 1.3 | 1.3 (+0.0 %) | 1.301 (+0.1 %) | 0.4662 (-64.1 %) |
| Remote hinge: its share of the load, F / 2 | N | 200 | 200 (+0.0 %) | 200 (-0.0 %) | 200 (+0.0 %) |
| Remote hinge: where its force acts, moment / force | mm | 50 | 50 (-0.0 %) | 50 (+0.0 %) | 50 (-0.0 %) |
| Bearing Load in a bar's hole: stress at mid length, F / A | MPa | 10 | 10 (-0.0 %) | 10 (-0.0 %) | 10 (+0.0 %) |
| Bearing Load: stretch of 100 mm, F l / E A | mm | 0.005 | 0.005 (+0.0 %) | 0.005 (+0.0 %) | 0.005 (+0.0 %) |
| Two leaves, Bonded: they bend as one, F L^3 / 3 E (8 I) | mm | 0.64 | 0.6379 (-0.3 %) | 0.6378 (-0.3 %) | 0.3816 (-40.4 %) |
| Two leaves, Sliding: each on its own, F L^3 / 3 E (2 I) | mm | 2.56 | 2.546 (-0.6 %) | 2.545 (-0.6 %) | 0.7163 (-72.0 %) |
| Two leaves, Separation: each on its own, F L^3 / 3 E (2 I) | mm | 2.56 | 2.544 (-0.6 %) | 2.543 (-0.6 %) | 0.7197 (-71.9 %) |
| Two pressed blocks, Separation: they shorten by F 2 h / E A | mm | 0.02 | 0.02 (+0.0 %) | 0.02 (+0.0 %) | 0.02 (+0.0 %) |
| Two pressed blocks: contact pressure, F / A | MPa | 100 | 100.2 (+0.2 %) | 100.2 (+0.2 %) | 99.97 (-0.0 %) |

- **With 10-node elements, the default, every row is within 1.5 %.** The bars bend a little too little (0.4
  to 1.3 %): a rigid support holds the end from getting thinner, which the formula knows nothing of.
- **With 4-node elements bending and twisting are 40 to 75 % off.** That is what these elements are (one stress in each,
  one or two of them across the bar), in Fusion too, and why 10 nodes are the default. Fixed as far as it can
  be: see fault 8. Pure pulling and pressing is exact with them.
- Pulling, twisting, global loads, spinning rings, plates, thick cylinders, pins and bolts are in the older
  suites (`sim_benchmarks`, `sim_accuracy_qa`, `sim_extras_check`): 256, 228 and 124 checks.

## A first-time person's walk

The bracket is open; Workspace > Simulation, a study, a material, hold it, push on it, solve, read the
result (scenario `sim_first_walk`, real clicks). **12 clicks**, with one mistake on the way (OK before
anything was picked). No dead end was left; what was in the way:

| What | Before | Now |
|---|---|---|
| After Create Study | nothing said what to do | "Next: CONSTRAINTS, to click where the part is held.", then "Next: LOADS ...", then "Ready: SOLVE ...". Said once each, for a first study only |
| Study Materials | the box to choose the material was past the edge of the panel | in sight; with one body the two columns that cannot be used are not shown |
| OK without a pick | "Fixed needs at least one pick." | "Click where the Fixed goes first: a face, an edge or a corner." |
| A material's values | "FreeCAD's card has none: ...", "2e5 MPa" | "a typical value: this material came without one", "200000 MPa" |
| "5 kg" as a force | (already good) | "kg is a mass, not a force: 5 kgf is what it weighs, or type newtons." |
| Solve too early | (already good) | says what is missing, and Repair opens the right dialog |

## Together with the other helper's work

Global loads, point masses, connectors and Simplify came in with the merge. The check of loads against
reactions knows them now, so they raise no false alarm:

- a global load is reckoned from each body's mass, middle and moments of inertia (a turning part pushes
  harder further out); a point mass at its own place, with gravity and the global loads;
- a part with holes taken off by Simplify is weighed and loaded as it is solved (it was not at first:
  1 MPa on the top gave 1945 N instead of 2000 N, and a big hole would have raised a false doubt);
- a tightened bolt with no other load leaves 0.0005 N of rounding at the supports: allowed for.

Every solve in `headless/sim_extras_check.py` is now also held against this check (124 checks, none bad).
A new kind of load that pushes or pulls has to be added to `simulation_balance.meant()`.

## Choices, and what to look at

- The limits (2 % between loads and reactions; 10 % and 20 % for movement) are mine. No source gives
  Fusion's.
- Hydrostatic Pressure's fields: the sources only say that the pressure grows with depth.
- Remote Moment: Fusion shows X, Y, Z of a point. We leave them out because they change nothing.
- One basis for all bodies is still the study's setting, so older designs keep their results. Setting it
  again makes every body the same.
- A vector load stays as typed when a part is turned, as a global direction should.

Not confirmed about Fusion: its own check of loads against reactions, the fields of Hydrostatic Pressure,
and whether an Angle follows its face. A look at the real program would settle them.

## Tests run

Last round (merged from c93328c1; formulas, Remote, Bearing Load, first walk):

- `sim depth done 75`, `formulas done 24`: none BAD. `--only sim`: 256 and 228 checks, 0 failed.
- 51 scenarios (all of simulation, its journeys, the AI's, typed numbers, looking without changing): PASS.
- Unit tests without FreeCAD: 7096, all pass. `--only golden`: 726 pass, 2 xfail.
- `--only headless`: 3 failed (sketch_autoconstrain), 27 recorded AI examples out of date, 5 in the AI agent
  run: **the same list on c93328c1 without this branch**.
- Not run: the whole scenario list, Windows.

The round before, on the branch with the other helpers' work merged in (their commit fddbf981):

- `sim depth done 59`, `extras check done 124`, `configurations check done 212`, `animation depth done
  55`, component parity 81: none BAD.
- `--only sim`: 256 benchmark checks and 228 accuracy checks, 0 failed (run on the merge itself, before
  Manual Contacts and the Simplify fix).
- All 72 scenarios about simulation, configurations and animation, `workspaces_look_only` and the two
  drawing reopen ones: PASS on the merge. After the last code change 15 of them and their neighbours
  again (contacts, new loads, extra loads, Simplify, setup, inserted designs, workspaces, AI): PASS.
- Unit tests without FreeCAD, with the documents generated: 7011 run, **5 red, and the same 5 are red on
  fddbf981 without this branch**: test_ai_docs_contract (move_to_component has no example),
  test_ai_docs_library (find_bodies, move_to_component), test_ai_wire (the AI's tool list is too long:
  200 characters of it are from here, 200 were over before), test_parity (fewer than 50 open gaps
  left), test_theme_identity.
- `--only golden`: 725 pass, 2 xfail, 1 error (pattern_adjust_hole_to_slope); `--only headless`: 3 failed
  (sketch_autoconstrain), 4 in the AI agent run (construct_plane on a sketch point), 20 recorded AI
  examples out of date. **All of these are the same on fddbf981.** Three more examples were out of date
  because of this branch; they were recorded again.
- Not run: the whole scenario list, the unit tests that need FreeCAD, Windows, a real headset.

## Change list

- New: Hydrostatic Pressure, Remote Moment, and Limit Target (a force on a round spot of a face).
- New: the Remote constraint: hold faces from a point away from them.
- New: a Bearing Load can take its direction from a face or an edge, or from an angle.
- New: for a first study Fission 180 says what to do next. The material box is in sight.
- New: results made with "Linear" elements say that they are not to be trusted.
- New: Manual Contacts: click two bodies and choose whether they are glued, slide or may open.
- New: Study Materials: the safety factor can go by yield strength for one body and by ultimate
  strength for another.
- New: Reaction Force also shows moments, what the loads give, and whether the two match.
- New: after every solve Fission 180 checks that the supports take what the loads give, and says so
  when they do not. It also says when a part moves too far for this kind of study.
- Fixed: "1,000 N" was read as 1 N, and "MN" as millinewton. Fission 180 now asks what you mean.
- Fixed: a load set by an angle from a face turns with the part.
- Fixed: parts your active configuration hides are no longer in the simulation.
