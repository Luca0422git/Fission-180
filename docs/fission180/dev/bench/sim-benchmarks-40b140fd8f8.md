# Static Stress accuracy benchmarks

FreeCAD 1.1.4, Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39, CalculiX on 1 thread(s). 50 checks: PASS

| Case | Mesh | Check | Hand calculation | Fission 180 | Error % | Tolerance % | Nodes | Solve (s) | Result |
|---|---|---|---|---|---|---|---|---|---|
| cantilever | default | tip deflection (mm) | 0.2 | 0.1995 | 0.27 | 3 | 459 | 1.08 | PASS |
| cantilever | default | bending stress / (M c / I), top face 20-80 mm | 1 | 1 | 0.009 | 3 | 459 | 1.08 | PASS |
| cantilever | default | reaction at the fixed end (N) | 100 | 100 | 0 | 1 | 459 | 1.08 | PASS |
| cantilever | fine | tip deflection (mm) | 0.2 | 0.2005 | 0.251 | 3 | 3953 | 1.09 | PASS |
| cantilever | fine | bending stress / (M c / I), top face 20-80 mm | 1 | 1 | 0.013 | 3 | 3953 | 1.09 | PASS |
| cantilever | fine | reaction at the fixed end (N) | 100 | 100 | 0 | 1 | 3953 | 1.09 | PASS |
| plate_hole | default | max 1st principal stress at the hole (MPa), Kt 2.506 on the net section | 31.33 | 32.09 | 2.437 | 5 | 17061 | 5.64 | PASS |
| plate_hole | fine | max 1st principal stress at the hole (MPa), Kt 2.506 on the net section | 31.33 | 31.99 | 2.12 | 5 | 30674 | 13.91 | PASS |
| thick_cylinder | default | hoop stress at the bore (MPa), Lame | 16.67 | 16.65 | 0.102 | 3 | 800 | 0.38 | PASS |
| thick_cylinder | default | bore growth (mm), Lame plane strain | 0.001907 | 0.00191 | 0.177 | 3 | 800 | 0.38 | PASS |
| thick_cylinder | fine | hoop stress at the bore (MPa), Lame | 16.67 | 16.67 | 0.003 | 3 | 7949 | 3.06 | PASS |
| thick_cylinder | fine | bore growth (mm), Lame plane strain | 0.001907 | 0.001907 | 0.028 | 3 | 7949 | 3.06 | PASS |
| symmetry_half | default | half model tip deflection = full model's (mm) | 0.1995 | 0.2 | 0.272 | 2 | 731 | 0.31 | PASS |
| symmetry_half | default | half model max von Mises = full model's (MPa) | 59.08 | 58.69 | 0.663 | 4 | 731 | 0.31 | PASS |
| symmetry_half | fine | half model tip deflection = full model's (mm) | 0.2005 | 0.2005 | 0.023 | 2 | 2541 | 0.64 | PASS |
| symmetry_half | fine | half model max von Mises = full model's (MPa) | 60.58 | 59.91 | 1.098 | 4 | 2541 | 0.64 | PASS |
| bonded_bars | default | end of the bars moves (mm), two springs in series | 0.0965 | 0.09625 | 0.26 | 3 | 459 | 0.28 | PASS |
| bonded_bars | default | stress in both bars (MPa) = F / A | 100 | 100 | 0 | 3 | 459 | 0.28 | PASS |
| bonded_bars | default | the two bodies are glued (one contact found) | 1 | 1 | 0 | 0 | 459 | 0.28 | PASS |
| bonded_bars | fine | end of the bars moves (mm), two springs in series | 0.0965 | 0.09631 | 0.195 | 3 | 4377 | 1.14 | PASS |
| bonded_bars | fine | stress in both bars (MPa) = F / A | 100 | 100 | 0.001 | 3 | 4377 | 1.14 | PASS |
| bonded_bars | fine | the two bodies are glued (one contact found) | 1 | 1 | 0 | 0 | 4377 | 1.14 | PASS |
| torsion | default | von Mises on the surface, 30-70 mm (MPa) = sqrt(3) T r / J | 11.03 | 11.18 | 1.388 | 3 | 488 | 0.33 | PASS |
| torsion | default | rim turns (mm) = T L r / (G J) | 0.008276 | 0.008374 | 1.184 | 3 | 488 | 0.33 | PASS |
| torsion | fine | von Mises on the surface, 30-70 mm (MPa) = sqrt(3) T r / J | 11.03 | 11.04 | 0.151 | 3 | 4446 | 1.16 | PASS |
| torsion | fine | rim turns (mm) = T L r / (G J) | 0.008276 | 0.008277 | 0.012 | 3 | 4446 | 1.16 | PASS |
| hanging_bar | default | stress at the top (MPa) = rho g L | 0.01549 | 0.01545 | 0.277 | 3 | 457 | 0.24 | PASS |
| hanging_bar | default | the bottom drops (mm) = rho g L^2 / 2E | 7.747e-06 | 7.758e-06 | 0.138 | 3 | 457 | 0.24 | PASS |
| hanging_bar | default | the hold carries the weight (N) = rho g V | 6.198 | 6.198 | 0 | 1 | 457 | 0.24 | PASS |
| hanging_bar | fine | stress at the top (MPa) = rho g L | 0.01549 | 0.01547 | 0.172 | 3 | 2385 | 0.64 | PASS |
| hanging_bar | fine | the bottom drops (mm) = rho g L^2 / 2E | 7.747e-06 | 7.758e-06 | 0.138 | 3 | 2385 | 0.64 | PASS |
| hanging_bar | fine | the hold carries the weight (N) = rho g V | 6.198 | 6.198 | 0 | 1 | 2385 | 0.64 | PASS |
| remote_force | default | tip deflection (mm) = F L^3 / 3EI + F a L^2 / 2EI | 0.35 | 0.3477 | 0.666 | 3 | 459 | 0.24 | PASS |
| remote_force | default | reaction (N) | 100 | 100 | 0 | 1 | 459 | 0.24 | PASS |
| remote_force | fine | tip deflection (mm) = F L^3 / 3EI + F a L^2 / 2EI | 0.35 | 0.3491 | 0.245 | 3 | 3953 | 1.01 | PASS |
| remote_force | fine | reaction (N) | 100 | 100 | 0 | 1 | 3953 | 1.01 | PASS |
| prescribed | default | force it takes (N) = 3 E I d / L^3 | 100 | 100.6 | 0.557 | 3 | 459 | 0.3 | PASS |
| prescribed | default | the tip moved 0.2 mm | 0.2 | 0.2006 | 0.28 | 1 | 459 | 0.3 | PASS |
| prescribed | fine | force it takes (N) = 3 E I d / L^3 | 100 | 100 | 0.035 | 3 | 3953 | 0.93 | PASS |
| prescribed | fine | the tip moved 0.2 mm | 0.2 | 0.2006 | 0.279 | 1 | 3953 | 0.93 | PASS |
| pinned_beam | default | middle of the span drops (mm), bending + shear | 0.2508 | 0.2504 | 0.178 | 3 | 2173 | 0.64 | PASS |
| pinned_beam | default | the pins carry the load (N) | 420 | 420 | 0 | 1 | 2173 | 0.64 | PASS |
| pinned_beam | fine | middle of the span drops (mm), bending + shear | 0.2508 | 0.2504 | 0.176 | 3 | 2254 | 0.68 | PASS |
| pinned_beam | fine | the pins carry the load (N) | 420 | 420 | 0 | 1 | 2254 | 0.68 | PASS |
| bearing_lug | default | the foot holds the load (N, along it) | 1000 | 1000 | 0 | 1 | 1535 | 0.4 | PASS |
| bearing_lug | default | nothing sideways (N) | 0 | 1.438e-06 | 0 | 1 | 1535 | 0.4 | PASS |
| bearing_lug | fine | the foot holds the load (N, along it) | 1000 | 1000 | 0 | 1 | 9563 | 2.8 | PASS |
| bearing_lug | fine | nothing sideways (N) | 0 | 0.05364 | 0.054 | 1 | 9563 | 2.8 | PASS |
| hollow_sphere | default | hoop stress at the bore (MPa), Lame for a sphere | 45.35 | 45.46 | 0.251 | 3 | 4931 | 2.38 | PASS |
| hollow_sphere | fine | hoop stress at the bore (MPa), Lame for a sphere | 45.35 | 45.41 | 0.124 | 3 | 10130 | 3.6 | PASS |

## Engine checks

| Check | | Result |
|---|---|---|
| cancel at every stage | cancel before model: cancelled | PASS |
| cancel at every stage | cancel before model: temporary folder gone | PASS |
| cancel at every stage | cancel before model: last results and objects kept | PASS |
| cancel at every stage | cancel before model's second turn: cancelled | PASS |
| cancel at every stage | cancel before model's second turn: temporary folder gone | PASS |
| cancel at every stage | cancel before model's second turn: last results and objects kept | PASS |
| cancel at every stage | cancel before mesh: cancelled | PASS |
| cancel at every stage | cancel before mesh: temporary folder gone | PASS |
| cancel at every stage | cancel before mesh: last results and objects kept | PASS |
| cancel at every stage | cancel before input: cancelled | PASS |
| cancel at every stage | cancel before input: temporary folder gone | PASS |
| cancel at every stage | cancel before input: last results and objects kept | PASS |
| cancel at every stage | cancel before input's second turn: cancelled | PASS |
| cancel at every stage | cancel before input's second turn: temporary folder gone | PASS |
| cancel at every stage | cancel before input's second turn: last results and objects kept | PASS |
| cancel at every stage | cancel before solve: cancelled | PASS |
| cancel at every stage | cancel before solve: temporary folder gone | PASS |
| cancel at every stage | cancel before solve: last results and objects kept | PASS |
| cancel at every stage | cancel before results: cancelled | PASS |
| cancel at every stage | cancel before results: temporary folder gone | PASS |
| cancel at every stage | cancel before results: last results and objects kept | PASS |
| cancel at every stage | cancel before results' mesh: cancelled | PASS |
| cancel at every stage | cancel before results' mesh: temporary folder gone | PASS |
| cancel at every stage | cancel before results' mesh: last results and objects kept | PASS |
| cancel at every stage | cancel before results' objects: cancelled | PASS |
| cancel at every stage | cancel before results' objects: temporary folder gone | PASS |
| cancel at every stage | cancel before results' objects: last results and objects kept | PASS |
| cancel at every stage | cancel before results' last turn: cancelled | PASS |
| cancel at every stage | cancel before results' last turn: temporary folder gone | PASS |
| cancel at every stage | cancel before results' last turn: last results and objects kept | PASS |
| a failed solve keeps the last results | refused: nothing holds it | PASS |
| a failed solve keeps the last results | results kept | PASS |
| a failed solve keeps the last results | now out of date | PASS |
| a failed solve keeps the last results | back in date | PASS |
| a failed solve keeps the last results | not held enough: a sentence | PASS |
| a failed solve keeps the last results | results still kept | PASS |
| Generate Mesh | mesh statistics | PASS |
| Generate Mesh | results kept next to the new mesh | PASS |
| Generate Mesh | the newest mesh is shown | PASS |
| Generate Mesh | mesh summary not stale | PASS |
| Generate Mesh | mesh summary stale after a mesh setting | PASS |
| Generate Mesh | a solve replaces the Generate Mesh run | PASS |
| Generate Mesh | nothing left needing a recompute after the solve | PASS |
| save and reopen | file size: 892 kB with results, 13 kB without (3953 nodes) | PASS |
| save and reopen | reopened: results back | PASS |
| save and reopen | reopened: same summary, not out of date | PASS |
| save and reopen | reopened: items and picks | PASS |
| save and reopen | without results: the numbers stay | PASS |
| save and reopen | without results: not out of date (keeping them changes nothing) | PASS |
| save and reopen | without results: solve again to see them | PASS |
| save and reopen | solved again after reopening | PASS |
| a body in a moved component | same bend as unmoved | PASS |
| a body in a moved component | the tip is where the component put it | PASS |
| a body in a moved component | reaction 100 N | PASS |
| two components' bodies with the same name | both named Body1, two rows: Body1 (Bracket), Body1 (Plate) | PASS |
| two components' bodies with the same name | each row is its own body (bends 0.2 mm, as one cantilever) | PASS |
| a body whose middle is a hole, glued to another | each piece of the model belongs to its own plate | PASS |
| a body whose middle is a hole, glued to another | each plate keeps its material in the results | PASS |
| a design saved while it solves | a running job's run is not taken for left over | PASS |
| a design saved while it solves | reopened: the half-made run is in the file | PASS |
| a design saved while it solves | the next solve removes it and solves | PASS |
| saved in the headset's app in between | the material alone is left | PASS |
| saved in the headset's app in between | the next solve takes it away | PASS |
| saved in the headset's app in between | and solves | PASS |
| undo steps opened while it solves | solved | PASS |
| undo steps opened while it solves | every step undone: the results stay (10 turns) | PASS |
| a study material that is gone | the body's own material is used, and the pre-check warns | PASS |
| a thin plate at a fine mesh | solved | PASS |
| a thin plate at a fine mesh | the tip bends between plate and beam theory (2.696 .. 2.963 mm): 2.843 mm | PASS |
| a thin tube at the default mesh | solved | PASS |
| a thin tube at the default mesh | a note: the elements were made smaller | PASS |
| a thin tube at the default mesh | a note: stretched elements across the wall | PASS |
| a thin plate at the default mesh | default mesh: 0.03388 mm, plate theory 0.03451 mm (-1.8 %, within 3 %), no thin-wall note (5758 nodes) | PASS |
| a thin plate at the default mesh | thin walls off: the coarse mesh is too stiff (-10.5 %) and the note says so | PASS |
| a change while it solves | solved | PASS |
| a change while it solves | out of date: the load changed while it solved | PASS |
| a change while it solves | solved again: up to date | PASS |
| a deleted body | a load on a body the study leaves out: refused, naming both | PASS |
| a deleted body | the pre-check names the load that lost its face | PASS |
| a deleted body | the solve refuses with that sentence | PASS |
| a solve is no undo step | the undo list did not grow with the solve | PASS |
| a solve is no undo step | no undo step left open | PASS |
| a solve is no undo step | undo takes the setup back | PASS |
| a solve is no undo step | redo brings it back with its results | PASS |
| Netgen when Gmsh fails | solved with Netgen | PASS |
| Netgen when Gmsh fails | a note says so | PASS |
| Netgen when Gmsh fails | Netgen's mesh bends the same (3 %) | PASS |
| CalculiX stops without a reason: solved again with SPOOLES | solved on the second try | PASS |
| CalculiX stops without a reason: solved again with SPOOLES | it bends as with CalculiX's own choice (3 %) | PASS |
| CalculiX stops without a reason: solved again with SPOOLES | two stops, then solved on the third try | PASS |
| CalculiX stops without a reason: solved again with SPOOLES | a stop that keeps happening fails with CalculiX's words | PASS |
| CalculiX stops without a reason: solved again with SPOOLES | ... after three tries | PASS |
| CalculiX stops without a reason: solved again with SPOOLES | five Windows crashes, then solved | PASS |
| adaptive mesh refinement | several solves | PASS |
| adaptive mesh refinement | each solve on a finer mesh | PASS |
| adaptive mesh refinement | the peak stress ends nearer Kt: first 7.7 % off, last 3.6 % (within 5 %) | PASS |
| adaptive mesh refinement | a note says so | PASS |
| contacts and loose bodies | 0.05 mm apart is glued, 0.55 mm is not | PASS |
| contacts and loose bodies | C would fly away: an error naming it | PASS |
| contacts and loose bodies | A and D overlap: a warning | PASS |
| contacts and loose bodies | B moved 1 mm away: no longer glued; moved back: glued again | PASS |
| contacts and loose bodies | B made shorter, 1 mm off A: not glued | PASS |
| contacts: separation, sliding, rough, no contact | separation: the pair has the type | PASS |
| contacts: separation, sliding, rough, no contact | separation pressed 0.01 mm: 39990 N (hand: 40000 N, within 0.5 %) | PASS |
| contacts: separation, sliding, rough, no contact | separation pulled 0.01 mm: 0 N (hand: 0 N: the block lifts off, no pull) | PASS |
| contacts: separation, sliding, rough, no contact | sliding: the pair has the type | PASS |
| contacts: separation, sliding, rough, no contact | sliding pressed 0.01 mm: 40000 N (hand: 40000 N, within 0.5 %) | PASS |
| contacts: separation, sliding, rough, no contact | sliding pulled 0.01 mm: 40000 N (hand: 40000 N: it never opens) | PASS |
| contacts: separation, sliding, rough, no contact | rough: the pair has the type | PASS |
| contacts: separation, sliding, rough, no contact | rough pressed 0.01 mm: 39990 N (hand: 40000 N, within 0.5 %) | PASS |
| contacts: separation, sliding, rough, no contact | rough pulled 0.01 mm: 0 N (hand: 0 N: the block lifts off, no pull) | PASS |
| contacts: separation, sliding, rough, no contact | no_contact: the pair has the type | PASS |
| contacts: separation, sliding, rough, no contact | no_contact pressed 0.01 mm: 0 N (hand: 0 N, within 0.5 %) | PASS |
| contacts: separation, sliding, rough, no contact | no_contact pulled 0.01 mm: 0 N (hand: 0 N: the block lifts off, no pull) | PASS |
| contacts: separation, sliding, rough, no contact | bonded pressed and moved sideways: solved | PASS |
| contacts: separation, sliding, rough, no contact | bonded: a sideways force (5304 N) | PASS |
| contacts: separation, sliding, rough, no contact | sliding slides: no sideways force (1.81e-05 N; bonded 5304 N) | PASS |
| contacts: separation, sliding, rough, no contact | separation slides: no sideways force (0.0778 N; bonded 5304 N) | PASS |
| contacts: separation, sliding, rough, no contact | rough holds like bonded (5237 N against 5304 N, within 5 %) | PASS |
| contacts: a body pulled off its contact | pulled with 100 N: refused with the contact named | PASS |
| contacts: a body pulled off its contact | pushed with 100 N: 0.0004981 mm (hand: 0.0005 mm, within 6 %) | PASS |
| results of a load case made or deleted after the solve | one case solved | PASS |
| results of a load case made or deleted after the solve | a new case is not in the report | PASS |
| results of a load case made or deleted after the solve | the solved case's constraint is | PASS |
| results of a load case made or deleted after the solve | both solved | PASS |
| results of a load case made or deleted after the solve | both in the report | PASS |
| results of a load case made or deleted after the solve | deleted: one left | PASS |
| results of a load case made or deleted after the solve | deleted: one in the report | PASS |
| a body in two pieces | one piece held by nothing: said so | PASS |
| a body in two pieces | both held: no error | PASS |
| a body in two pieces | and it solves | PASS |
| contacts: friction and the contact manager's settings | automatic: bonded | PASS |
| contacts: friction and the contact manager's settings | the study's automatic type: sliding | PASS |
| contacts: friction and the contact manager's settings | the pair's own: separation, friction 0.3 | PASS |
| contacts: friction and the contact manager's settings | Clone Study keeps it | PASS |
| contacts: friction and the contact manager's settings | rough has no friction coefficient to set | PASS |
| contacts: friction and the contact manager's settings | an unknown type refused with its sentence | PASS |
| contacts: friction and the contact manager's settings | offset bonded on touching bodies: glued (Bonded through the shared mesh) | PASS |
| contacts: friction and the contact manager's settings | None: back to the automatic type | PASS |
| contacts: friction and the contact manager's settings | the pre-check says what a sliding contact needs | PASS |
| several load cases in one study | one load case to begin with | PASS |
| several load cases in one study | New Load Case: Load Case 2, active | PASS |
| several load cases in one study | each case its own items | PASS |
| several load cases in one study | solved | PASS |
| several load cases in one study | Load Case 1: tip 0.1995 mm, beam theory 0.2000 (-0.3 %, within 3 %) | PASS |
| several load cases in one study | Load Case 1: Fixed 1 takes 100 N | PASS |
| several load cases in one study | Load Case 2: tip 0.5984 mm, beam theory 0.6000 (-0.3 %, within 3 %) | PASS |
| several load cases in one study | Load Case 2: Fixed 2 takes 300 N | PASS |
| several load cases in one study | a result object per case | PASS |
| several load cases in one study | Load Case 1 active: its results shown | PASS |
| several load cases in one study | switching cases leaves the results up to date | PASS |
| several load cases in one study | Clone Load Case copies its items | PASS |
| several load cases in one study | a new case makes the results out of date | PASS |
| several load cases in one study | deleting a case takes its items | PASS |
| several load cases in one study | a study keeps one load case | PASS |
| contacts: penetration type | symmetric pressed: 39990 N (hand 40000, within 0.5 %) | PASS |
| contacts: penetration type | symmetric pulled: 7.3e-13 N (lets go) | PASS |
| contacts: penetration type | unsymmetric pressed: 39979 N (hand 40000, within 0.5 %) | PASS |
| contacts: penetration type | unsymmetric pulled: 4 N (lets go) | PASS |
| contacts: contact pressure | pressed: solved | PASS |
| contacts: contact pressure | pressed: pressure on 466 of the 466 contact-face nodes | PASS |
| contacts: contact pressure | pressed: median 100.17 MPa (hand force / area 100.00, within 2 %) | PASS |
| contacts: contact pressure | pressed: mean 100.17 MPa (within 3 %; reaction / area 99.97) | PASS |
| contacts: contact pressure | pressed: none away from the contact | PASS |
| contacts: contact pressure | pressed: summary max 100.25 MPa (within 10 % of the hand value) | PASS |
| contacts: contact pressure | bonded: solved | PASS |
| contacts: contact pressure | bonded: no Contact Pressure result | PASS |
| contacts: offset bonded | 0.5 mm gap: a pair within the search distance, not touching | PASS |
| contacts: offset bonded | glued across it | PASS |
| contacts: offset bonded | the pre-check holds B through A (nothing loose) | PASS |
| contacts: offset bonded | solved | PASS |
| contacts: offset bonded | pressed 0.01 mm: 39798 N (hand 40000, within 2 %) | PASS |
| contacts: offset bonded | the gap does not close: A's top -0.00496, B's bottom -0.00504 mm (hand -0.005) | PASS |
| contacts: offset bonded | pushed sideways: 15135.39240767 N against Bonded 15167.03517309 N (within 5 %) | PASS |
| contacts: offset bonded | 2 mm gap: outside the 1 mm search distance | PASS |
| contacts: offset bonded | 2 mm gap: not glued | PASS |
| contacts: three bodies along one edge | A-B, A-C separation, B-C bonded | PASS |
| contacts: three bodies along one edge | solved | PASS |
| contacts: three bodies along one edge | no node of A is B's or C's | PASS |
| contacts: three bodies along one edge | B and C share their whole joint face (115 nodes), the line all three meet on (13) too | PASS |
| contacts: three bodies along one edge | pressed 0.01 mm: 39990 N (hand 40000, within 0.5 %) | PASS |
| held only through a frictionless contact | bonded: B held through A | PASS |
| held only through a frictionless contact | rough: B held through A | PASS |
| held only through a frictionless contact | separation (friction 0.3): B held through A | PASS |
| held only through a frictionless contact | sliding: the pre-check says B can still slide | PASS |
| held only through a frictionless contact | sliding: DOF View: slides in X and Y, turns about Z | PASS |
| held only through a frictionless contact | separation (friction 0): the pre-check says B can still slide | PASS |
| held only through a frictionless contact | separation (friction 0): DOF View: slides in X and Y, turns about Z | PASS |
| held only through a frictionless contact | sliding with B's sides on frictionless planes: held | PASS |
| held only through a frictionless contact | and it solves | PASS |
| a report covering several load cases | a part per load case, the one shown first | PASS |
| a report covering several load cases | Load Case 1's part: Force 1 (100 N), Fixed 1 takes 100.0 N | PASS |
| a report covering several load cases | Turned's part: Force 2 (300 N), Fixed 2 takes 300.0 N | PASS |
| a report covering several load cases | the contacts line is honest | PASS |
| gravity per load case | Clone Load Case keeps gravity | PASS |
| gravity per load case | switched off in Pulled only | PASS |
| gravity per load case | a New Load Case starts without gravity | PASS |
| gravity per load case | solved | PASS |
| gravity per load case | Load Case 1: top stress 0.01545 MPa = rho g L 0.01549 (within 3 %) | PASS |
| gravity per load case | Pulled: top stress 0.05000 MPa = 20 N / 400 mm2 (no weight in it) | PASS |
| gravity per load case | Pulled: the supports take 20 N (20.000) | PASS |
| a load case with nothing to hold it is named by the pre-check | one case: ready | PASS |
| a load case with nothing to hold it is named by the pre-check | the second case is named | PASS |
| a load case with nothing to hold it is named by the pre-check | the solve refuses with it | PASS |
| a study solved before thin-wall sizing is not out of date | saved without the setting: the same fingerprints | PASS |
| a study solved before thin-wall sizing is not out of date | switched off: both change | PASS |
| a study solved before thin-wall sizing is not out of date | on again: as before | PASS |
| a big study is handed over without freezing the window | solved | PASS |
| a big study is handed over without freezing the window | 156502 nodes: the longest turn on the window's thread 0.47 s (model; at most 0.60 s) | PASS |
