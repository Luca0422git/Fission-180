<!-- A copy of docs/fission180/parity/simulation.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Simulation workspace (outline 7.18)

Fusion's Simulation workspace: first its linear studies, Static Stress (beta 3), and since
2026-12-23 Modal Frequencies, Structural Buckling, Thermal and Thermal Stress (their own section,
"Modal, buckling and thermal studies", says where they part from the rest); then Nonlinear Static Stress,
Quasi-Static Event Simulation and Event Simulation ("Nonlinear studies"). Fusion's behaviour with
sources: `docs/fission180/dev/research/fusion-simulation.md`. Plan: `docs/fission180/plan-beta3.md`.
Fission 180 solves on the person's own computer (FreeCAD's FEM module: Gmsh meshes, CalculiX
solves); Fusion has solved Static Stress only in Autodesk's cloud since September 2022, so local
solving with Cancel at any time is a deliberate **(Fission 180)** difference.

Each builder writes only its own section (beta3-common.md).

## Engine

(builder sim-core, branch `sf/sim-core`.) The study, its items, the solve and the numbers, under
the SETUP and RESULTS tabs: `fission180/simulation_core.py` (rules, no FreeCAD; unit tests
`Fission180Tests/unit/test_simulation_core.py`), `fission180/simulation.py` (the document side:
studies in the design, FreeCAD's FEM objects, Gmsh / Netgen and CalculiX in a background
thread), the AI tools (`fission180/ai/catalog/simulate_tools.py`,
`fission180/ai/actions/simulate_actions.py`), the accuracy benchmarks and engine checks
(`Fission180Tests/headless/sim_benchmarks.py`, `run_tests.sh --only sim`, also in `base`).
Source tags as in the research file: A = Autodesk help / Learn / AU, F = forum, T = tutorial
or exported report, G = guess (Fission 180's choice where the sources are silent).

### Behaviour

| # | Fusion behaviour | Fission 180 engine | Src |
|---|---|---|---|
| E1 | Static Stress: linear, small deflections, elastic material, loads that do not change, no inertia | CalculiX linear static (`*STATIC`, geometric nonlinearity off); the limits sentence is in the New Study description and the AI tools' text | A[1] A[2] |
| E2 | Study Materials: "(Same as Model)" = the body's physical material; another material for this study only; E, Poisson's ratio, density, yield and ultimate strength | Same; FreeCAD cards that lack a value a stress study needs (Steel-Generic's yield strength, Aluminum-Generic's, PMMA / PEEK's Poisson's ratio) are filled from handbook values and marked `filled`; a material without E or Poisson's ratio is refused; gravity on a material without density is refused | A[9] A[29] |
| E3 | Safety factor = yield / von Mises (default) or ultimate / 1st principal, shown capped at 15 | Same, per node, each body with its own material's strength (two glued materials: each its own); on the ultimate basis a node pushed together harder than it is pulled divides by the 3rd principal stress in size (**(Fission 180)**: Fusion's help names only the 1st, which is 0 in compression, so a bar crushed at 100 MPa read 15, "very strong"; Rankine's maximum normal stress theory, on the safe side for brittle materials, QA case safety_basis). **The lower strength counts**: a card whose yield strength is above its ultimate one (PLA 35.9 over 26.4 MPa; ABS, PET, polycarbonate, acetal, rubbers, silicone, polystyrene foam, leather; a material typed that way) breaks before it yields, so "yield" divides the ultimate strength there, and Study Materials, Results Details, Solver Data, the report and the AI say so; a study solved before that is out of date | A[30] F[89]; compression G |
| E4 | Fixed: Ux, Uy, Uz on by default; turning some off is a roller | Same: a `*BOUNDARY` per held direction on every node of the faces / edges / corners | A[13] A[11] |
| E5 | Pin: cylindrical faces; Radial + Axial on, Tangential off | Same; radial, axial and tangential are node equations along each node's own radial / axial / tangential direction (`*EQUATION`), so the hole keeps its size and place but may turn | A[14] F[91] |
| E6 | Frictionless: no movement normal to the face, free to slide | Same, on any face (each node's own normal): symmetry planes, smooth supports; benchmark: half model = full model within 0.2 % | A[15] |
| E7 | Prescribed Displacement: Ux / Uy / Uz values | Same (`*BOUNDARY` with the value); its reaction is the force it takes (benchmark within 0.6 %) | A[16] |
| E8 | Force: normal to a face by default, or a vector; several picks share the total by area; Force Per Entity gives each the whole force; on faces it becomes an equivalent pressure | Same; the node shares are FreeCAD's consistent ones for a uniform load (6-node triangles: corners 0, mid-sides a third), normalised so the total is exact; edges by length, corners equally. Per Entity counts the person's picks (a picked face the model splits where a glued body touches it is still one entity). **(Fission 180)** refused with a sentence: a shared force over picks of different kinds (faces and corners: the total was counted twice; faces and edges: the edges were left out) and along the normal on edges, corners or a curved face (a round face's "normal" was an arbitrary direction; Fusion's help speaks of planar faces); QA engine checks "a force's picks", "along the normal of a curved face" | A[19] A[18]; the refusals G |
| E9 | Pressure: normal to the faces | Same (FreeCAD's element-face pressure, exact on curved faces); negative or Flip pulls | A[20] |
| E10 | Moment: about the face normal or a vector; several faces | About the normal of its first face (a flat one: a curved first face is refused, see E8) or a vector; spread over the picked faces as forces growing with the distance from their middle (the faces turn as a whole but stay deformable, like a distributing coupling); several faces share it about their common middle unless per entity; benchmark: shaft torsion within 1.4 % at the default mesh, 0.2 % finer | A[21] A[18]; how several faces share it is G (research 10 Q8) |
| E11 | Bearing Load: cylindrical faces, pushes only, parabolic | Same: on the half of the faces that looks against the load, a parabola over the angle, scaled so the total along the load is exact; benchmark: the reaction balances it within 0.05 % | A[22]; Sim Mech A[83] |
| E12 | Remote Force: a force acting from a point, carried to the faces | The force plus the moment of its lever arm, spread like E10; benchmark: cantilever tip within 0.7 % of beam theory with the lever | A[23] |
| E13 | Gravity: off by default, standard gravity, a direction | Same (9806.65 mm/s2; FreeCAD's self weight, `*DLOAD GRAV`); benchmark: a hanging bar within 0.3 % | A[26] A[24] |
| E14 | Remove rigid body modes: for a model held by nothing whose loads balance | Each piece that no constraint holds is held statically determinate at three of its nodes (the 3-2-1 rule), so balanced loads give no reaction; the pre-check warns as research 9.6 says; benchmark: a plate with a hole pulled at both ends | A[40] A[6] |
| E15 | Automatic contacts: bodies within 0.1 mm bonded at solve time | Same: the study's solids are split where they touch or come within the tolerance (FreeCAD's general fuse with that fuzzy value), so the mesh is shared and they are glued, each piece keeping its own body and material (the fuse's own history); `contacts(study)` lists the pairs (remembered per geometry: the pre-check runs after every command); benchmark: two materials 0.05 mm apart in series within 0.3 % | A[33] A[34] T[106] T[107] |
| E16 | Contact types: Bonded, Offset Bonded, Separation, Sliding, Rough, No Contact; the Automatic Contacts' type, changed per pair in the Contact Manager | **(0.1.0-beta.4.5.1)** all six (`simulation_core.CONTACT_TYPES`). Offset Bonded: bodies farther apart than the contact tolerance but within the search distance (Study Settings > Contacts, 1 mm by default; `simulation.near_pairs`) are listed in the Contact Manager with their gap, where only Offset Bonded can be chosen (or it is the automatic type); the faces of each body within the search distance of the other are tied with CalculiX's `*TIE` (`simulation_io.tie_cards`: the side with more nodes tied to the other's element faces, position tolerance = the search distance, ADJUST=NO so the gap is kept and rigid; nodes a constraint holds are left out). Hand check: two 10 mm steel blocks 0.5 mm apart pressed 0.01 mm: 39 798 N (hand 40 000 N, 0.5 %), the gap does not close; pushed sideways within 0.3 % of the same blocks Bonded; a 2 mm gap is out of reach. The touching faces stay shared in the model (E15); for a pair that is not Bonded the mesh is cut apart there (`simulation_io.split_contacts`: each node of the second body gets a twin at the same place). Separation (friction coefficient, 0 by default) and Rough (friction without limit) are CalculiX's node-to-face penalty contact (500 x E / element size; its face-to-face contact gave forces that did not balance with 10-node elements), solved in increments; Sliding is an equation per node and its twin along the contact's normal (linear: they move together across it, freely along it); No Contact is nothing. The pre-check warns that a body held only through such a contact needs constraints. Benchmarks against hand calculations (two 10 mm steel blocks pressed or pulled 0.01 mm, 40 000 N): Separation / Rough pressed 39 979 N (0.05 %), pulled 0 N; Sliding 40 000 N both ways and no sideways force; Rough sideways within 1.5 % of Bonded; No Contact 0 | A[33] A[35]; per-pair friction for Separation G |
| E17 | Mesh: parabolic tetrahedra, average size 10 % of the model size, curved elements, minimum size, turn angle, adjacent size ratio, aspect ratio, Scale Mesh Size Per Part | Gmsh: second order, size = % of the bounding-box diagonal (or a length), curved mid-side nodes (an element that turns inside out at a tight curve, which CalculiX refuses, is made straight-sided before the solve and a note says how many; Gmsh's own repair took minutes on a big part; if CalculiX still refuses one, the mesh is made again straight-sided), the minimum, elements per turn = 360 / turn angle, local controls grow at the adjacent ratio, the statistics count elements over the aspect ratio (a note when they go far past it: a thin wall met by large elements); when Gmsh's surface mesh crosses itself (a wall thinner than the elements) it meshes again with elements half as big, at most twice, with a note; per part: each body's own size (Gmsh size fields); **(Fission 180, 0.1.0-beta.4.5.1)** Size elements to thin walls (Settings > Mesh, on): a body whose elements would be more than 3 times its wall thickness 2 V / A (the thin-wall note's threshold) gets elements twice its thickness (a Gmsh size field), the whole model kept under about 120 000 nodes (`simulation_core.thin_wall_sizes`): the clamped 2.5 mm plate went from 10.5 % to 1.8 % off plate theory at the default mesh; one Gmsh thread, so the same study always gives the same mesh | A[37] T[107]; Inventor A[81]; thin walls G |
| E18 | Generate Mesh before solving; mesh made at solve time otherwise | `Job(study, mesh_only=True)` keeps the mesh next to the last results (`mesh_object`, `mesh_summary`: nodes, elements, smallest / largest element edge, worst aspect ratio, out of date) | A[38] |
| E19 | Local Mesh Control: faces / edges / a body, one size per control, blends into the global size | Same (a study item of category "mesh"; Gmsh Distance + Threshold fields, a Constant field for bodies) | A[38] |
| E20 | Adaptive mesh refinement: None by default; Low to High or custom (number of refinements, convergence tolerance %, portion of elements refined %, the result judged); convergence plots | Same settings (`adaptive`: level none / low (2 solves, 10 %, 10 %) / medium (4, 5 %, 10 %) / high (6, 2 %, 15 %) / custom; result von Mises, displacement, 1st or 3rd principal): solve, halve the size of the elements where the result changes the most across them (a Gmsh post-processing view as the size field), solve again, until the extreme changes by less than the tolerance or the solves are used up; every pass is kept in the summary (the convergence plot's data) and a note gives the values; engine check: the plate with a hole without a local control goes from 8.0 % off Kt to 4.1 % | A[39] A[76] A[71] |
| E21 | Pre-check: green / yellow / red with messages; rigid body motion is the classic failure | The sentences of research 9.6 and more: a piece held but not completely is named with how it could still move ("could still turn about an axis along Y through (10, 5, 5)"), found before meshing from the constraints alone; bodies that would fly away; overlapping bodies; a face constrained twice; picks that are gone; gravity without density; linear elements (much too stiff in bending: a cantilever bends 0.082 mm instead of 0.200 at the default size); a study material no longer in the materials | A[42] A[41] F[92]-F[95] |
| E22 | A load or constraint whose faces were removed is flagged | A pick FreeCAD loses after an edit ("?Face5") is found again by its shape (the same face, all its pieces, or where it moved) and the study solves; only a face that is really gone is refused | A[28] |
| E23 | Solve: Job Status with phases; Cancel during some phases | Stages model, mesh, input, solve, results; Gmsh, Netgen and CalculiX in a background thread, and (0.1.0-beta.4.5.1) reading the mesh, writing CalculiX's input and working out the results too (`simulation_io.py`, plain Python and numpy); what touches the design (FreeCAD's mesh and result objects) is made in turns of about 0.04 s, so the window answers throughout (the longest turn on a 156 000-node study: 0.23 s, was 2.2 s; engine check "a big study is handed over without freezing the window"); Cancel at any stage stops the program; a failed or cancelled solve keeps the last results and leaves no objects or temporary files; nothing a solve makes is in the undo history | A[43] A[44]; **(Fission 180)** local and always cancellable |
| E24 | (Fusion meshes in the cloud) | Gmsh fails: Netgen (FreeCAD's) meshes the same model in a FreeCAD of its own, in the background, and a note says so; both fail: a sentence naming the bodies of the faces Gmsh reported | **(Fission 180)** |
| E25 | Results: von Mises, principal, components, displacement, strain, reaction force | Every node's values (FreeCAD's result object), the safety factor per node, min / max with where, per body (two components' "Body1" kept apart: "Body1 (Bracket)"), and the reaction force of every constraint, node by node: CalculiX's force at each held node less the loads acting right at it (gravity of the elements touching it, a pressure or force on a face meeting the held one, worked out from the solver input as CalculiX applies them), a node two constraints hold shared along the directions each holds (CalculiX's totals over node sets left those loads out, 7.4 % of a bracket's weight held at its 6 mm wall plate, and counted a shared node in both sets); the reactions add up to the loads (QA engine checks) | A[48] A[58] |
| E26 | Results out of date when the design or study changed | A fingerprint of the bodies' shapes (size, box, centre of mass) and places (their own and their component's), the settings (not Keep results in the file), materials and items, taken when the solve starts (a change made while it runs leaves the results out of date; a hole moved along a plate or a bar turned about its axis, which keep the size and the box, also do). A study with no bodies chosen takes the design's bodies, shown or hidden (not the tools a Combine used up): turning a body's eye off no longer makes its results out of date or leaves it out of the next solve (it went by the eyes) | F[85] A[65]; research 1.6 |
| E27 | Results kept with the design (in Fusion's cloud) | Saved in the design file and back after reopening; Keep results in the file off keeps only the numbers (about 10 MB less per 25 000 nodes) | G |
| E28 | CalculiX's own messages | Sentences: not held enough, distorted elements, constraints that cannot both hold, out of memory, a material problem; a solve that "worked" while moving the model by more than its own size is refused as not held enough | G |

### AI tools

`create_study`, `add_constraint`, `add_load`, `local_mesh_control`, `set_study_material`,
`study_settings`, `precheck_study`, `solve_study` (the window keeps painting while it solves),
`study_results` (min / max / where per result
and per body, reactions, and the verdict "Lowest safety factor 1.27 at (6.121, 26.13, 10) mm on
Body1: below 2."), `delete_study`; picks by the same selectors as every other tool; the recipe
`docs/ai/recipes/static-stress.md` (a bracket held at its holes, 1 kN, solve, thicken, solve
again) runs in the docs runner.

### Known gaps (engine)

- **Offset Bonded** (glued across a gap): the gap is rigid (CalculiX's `*TIE` ties each node
  to the face across from it in every direction, not a rotation): fine for a gap small
  against the parts, as Fusion means it. A node a constraint holds is left untied (CalculiX
  cannot tie a held direction). It needs the Gmsh mesh (Netgen's has no face groups: a note
  says it was left out).
- **Contact Pressure** comes from CalculiX's contact output (`*CONTACT FILE`; FreeCAD's frd
  reader skips it, `simulation_io.read_contact` reads it). Its node-to-face contact loads a
  10-node element's face mostly through the mid-edge nodes: a corner node takes the mean of the
  mid-edge contact nodes beside it (`contact_corners`), and the two twin nodes at one place add
  up (`contact_array`: Symmetric is two contact pairs that each carry part of the load). Hand
  check: two 20 x 20 mm steel blocks pressed with 40 000 N: 100.0 to 100.25 MPa over the whole
  face (force / area 100 MPa). Sliding (equations) and Bonded have no contact pressure.
- **Contacts other than Bonded need the Gmsh mesh**: when Gmsh fails and Netgen meshes the
  model, the mesh has no groups telling the bodies' elements apart, so every contact is solved
  as Bonded, with a note. The cut goes between a contact's first body (with the bodies glued
  to it) and its second (with the bodies glued to that one), so where three bodies meet along
  an edge the third stays with its own side (engine check "three bodies along one edge").
- **Penetration Type** (Separation, Rough): Symmetric (default, two CalculiX node-to-face
  pairs) or Unsymmetric (one), per pair in the Contact Manager; pressed blocks 39 989 N and
  39 979 N against 40 000 N.
- **Held through a contact**: Bonded, Rough and Separation with friction make one piece of
  the two bodies; Sliding and Separation without friction hold a neighbour only along the
  contact's normal (from a piece held completely), so the pre-check names a body that could
  still slide off and DOF View shows how (engine check "held only through a frictionless
  contact").
- **Contact pressure results** are not shown (CalculiX's contact output is not requested).
- **Load cases** (0.1.0-beta.4.5.1): a study holds several; each its own constraints, loads
  and gravity (a New Load Case starts without gravity, Clone copies it; a study saved before
  keeps its gravity in its first case), sharing the bodies, materials, contacts and mesh;
  solved one after the other on the same mesh, a result object and a summary per case; the
  pre-check checks every case and names the one at fault; the Report has a part per case.
  Adaptive refinement judges the active case. Engine checks: a cantilever's two cases
  against beam theory (0.3 % each), gravity per case (rho g L in one case, only the pull in
  the other), a report with both cases' loads and reactions.
- **Remote constraint**: built with fields of our own choice (Fusion's are not documented):
  `docs/fission180/dev/hunt-reports/simulation-depth.md`, as are Hydrostatic Pressure, Remote Moment and
  Limit Target.
- **Moment on several faces**: Fusion's sources disagree (shared vs per face, research 10 Q8);
  Fission 180 shares it about the faces' common middle by default and offers per entity.
- **Mesh settings without a Gmsh equivalent**: the adjacent size ratio only shapes how local
  controls grow back; the aspect ratio is reported (worst element, how many over the limit),
  not enforced while meshing (Gmsh optimises quality its own way).
- **Curved elements at tight curves**: where a coarse mesh would turn a curved element inside
  out, Fission 180 makes that element straight-sided (Gmsh's own repair, which keeps the faces
  curved, took minutes on a big part). The face there becomes a little flat: a coarse round
  shaft in torsion is 1.2 % too soft at the default mesh (0.01 % at the finer one). A finer mesh
  or a local mesh control on the curved faces avoids it; the solve's notes say how many.
- **Thin walls at the default size**: before 0.1.0-beta.4.5.1 a 2.5 mm clamped plate at the
  default size bent 10.5 % too little and a 1 mm tube met 20 mm elements. Size elements to
  thin walls (on by default) now gives a body whose elements would be more than 3 times its
  wall thickness (2 V / A) elements twice its thickness, with the whole model kept under about
  120 000 nodes (a solid bar keeps its mesh): a big thin part (a 300 x
  300 x 1 mm sheet) then keeps larger elements, and the thin-wall note (elements more than 3
  times the wall) still tells when that happens. Off, the study meshes as before (the engine
  check "a thin tube at the default mesh" runs that way). A body that is thin in one place
  and thick elsewhere is sized by its average wall: a Local Mesh Control on the thin wall
  still helps there.
- **Big parts**: since 0.1.0-beta.4.5.1 the mesh is read, the solver input written and the
  results worked out in the background; the window's turns are at most about 0.25 s on a
  156 000-node part. Building the model (the general fuse of many touching bodies) and
  mapping many picked faces onto it still run on the window's thread. A 300 000-node mesh
  (20 stacked plates with 500 holes) needs over 6 GB in CalculiX: the solve's message warns
  when a mesh is that big.
- **Stress at a fixed edge**: a fixed constraint is perfectly rigid, so the stress right at its
  edge grows as the mesh gets finer (a singularity, the same in Fusion). The recipe explains it.
- **A pressure on a face partly covered by a glued body** acts on the uncovered part only: the
  bodies share their faces in Fission 180's model, and the covered part is inside it (1 MPa on a
  100 x 100 mm plate top that a glued 20 x 20 mm block covers: 9600 N; a shared Force on the
  same face spreads over all of it: 10 000 N). Fusion meshes the bodies apart, so its pressure
  would cover the whole face (G). Not changed: a pressure cannot reach a glued interface.

## Setup

(builder sim-ui, branch `sf/sim-ui`.) The SIMULATION workspace switch, the SETUP tab's
commands and dialogs, the study tree in the browser and the glyphs on the model. Code:
`simulation_ui.py` (switch, commands), `simulation_dialogs.py`, `simulation_panels.py`,
`simulation_solve_dialog.py`, `simulation_browser.py` (+ hooks marked "SIMULATION workspace" in
`browser_ui.py`), `simulation_glyphs.py`, `simulation_setup_core.py` (rules, unit tested in
`test_simulation_setup_core.py`); icons `tools/fission180/icons_simulation.py`. Source tags as in
the research file: A = Autodesk help / Learn / AU, F = forum, T = tutorial or exported report,
G = guess (the Fission 180 choice when the sources are silent).

### Behaviour

| # | Fusion behaviour | Fission 180 | Src |
|---|---|---|---|
| S1 | Workspace drop-down lists Simulation; the same design's toolbar, browser and canvas switch | Workspace button > Simulation: SETUP / RESULTS replace the design's tabs, the button says SIMULATION | A[71] |
| S2 | No design timeline in Simulation | The timeline hides while SIMULATION shows, comes back in DESIGN | G (mem), research 1.4 |
| S3 | First visit without a study: the New Study dialog opens by itself; with studies the active one | Same (the last active study, else the newest) | T[104]; G |
| S4 | Each open document keeps its own workspace | Each design remembers it; switching design tabs shows that design's workspace; closing a design forgets it (a SETUP dialog of it ends without touching it, and its undo step is closed: it no longer went on in the next design nor held a solve there; its Solve, Pre-check, Load Case Attributes and Contact Manager windows close with it); a reopened design opens in DESIGN | G (mem) |
| S5 | Leaving: Design in the same drop-down; studies and results stay | Same; the command or sketch open is finished first (as when a command starts), the selection is cleared | A[71] A[65] |
| S6 | New Study: study types as pictures, the picked one described, Settings gear, Create Study | Tiles of all 11 types; nine can be made (Static Stress, Modal Frequencies, Structural Buckling, Thermal, Thermal Stress, Nonlinear Static Stress, Quasi-Static Event Simulation, Event Simulation, Injection Molding as an estimate); the others greyed "Not in Fission 180 yet"; the gear opens Study Settings for the new study; the limits sentence (linear, isotropic, a guide) | A[79] A[6]; outline 7.18 |
| S7 | Study named "Study 1 - Static Stress", renamed in the browser | Same (the engine numbers it); F2 / Rename in the browser | G (mem) |
| S8 | Study Settings: General (Remove rigid body modes, off), Mesh (Average Element Size 10 %, Parabolic, curved, turn angle, adjacent ratio, aspect ratio, minimum size, Scale Mesh Size Per Part), Adaptive Mesh Refinement (None), contacts tolerance | All of these, plus an absolute element size and "keep the results in the design file"; Adaptive Mesh Refinement: None / Low / Medium / High (their numbers shown) / Custom (refinements, convergence tolerance, portion refined, the result watched) | A[6] A[37] A[39] T[107] |
| S9 | Study Materials: a row per body, "(Same as Model)" default, a material for this study only, safety factor on Yield (default) or Ultimate; double-click shows the properties | A row per body (a body inside a component named "<component> / <body>": a design of inserted parts has a "Body1" in every component; the same in the browser's Simulation Model; VEX journey) with In Study, the model's material and the study material; the properties used (E, nu, density, yield, UTS) shown, saying which value Fission 180 filled in where FreeCAD's card had none; the basis is per study (see gaps) | A[9] A[29] A[30] |
| S10 | Structural Constraints: one dialog, Type Fixed / Pin / Frictionless / Prescribed Displacement | Same; picks with the type's filter (Pin: round faces only); Fixed Ux Uy Uz toggles (on), Pin Radial / Axial on, Tangential off, Prescribed Displacement per-axis values | A[7] A[13] A[14] A[15] A[16] |
| S11 | Structural Loads: Force (Normal / Angle / Vector, Flip, Force Per Entity), Pressure, Moment (Normal / Angle / Vectors), Bearing Load, Remote Force | Same; Vector force typed as Fx, Fy, Fz (Normal, Angle and Vector carry the direction over); Angle: About X, Y, Z (degrees) from the first picked face's normal, turned about X, then Y, then Z (the engine solves the vector it gives; the turns are kept beside it so Edit, Load Case Attributes and Clone Study show Angle again); Moment Normal / Angle / Vector with per entity; Bearing direction (a default that runs along the picked hole's axis is turned across it, and a direction along the axis is refused with a sentence); Remote Force point; every value field takes a unit (100 N, 0.5 kN, 2 MPa, 10 lbf, 2 N m) | A[18] A[19]-A[23] |
| S12 | Glyphs on the model for each load and constraint | Cones (Fixed), pins (Pin), balls (Frictionless), arrows (Force, Displacement, Bearing), short arrows (Pressure), a curved arrow (Moment), a big arrow (gravity), green dots (local mesh); same screen size at any zoom; never picked; only in SIMULATION; a lighter live preview while picking | G (mem) |
| S13 | Gravity: off in a new study; Toggle Gravity On / Off; Edit Gravity (Normal from a face or edge, or angles; Flip) | LOADS > Toggle Gravity On/Off (a tick shows the state); the browser's Gravity row: Edit Gravity (on/off, Vector or Normal from a flat face / straight edge, Flip, magnitude in m/s^2) | A[26] A[28] |
| S14 | Automatic contacts made at solve time; Automatic Contacts dialog (tolerance, contact type, Generate); Contact Manager (a type per pair) | Same (0.1 mm, Bonded); Generate lists the pairs with their gap and type (a pair's own type wins); Contact Manager: Body 1, Body 2, Type (Automatic, or Fusion's types), Friction (Separation only), Penetration, Gap, then the pairs with a gap within Offset Bonded's search distance (only Offset Bonded for them, the others greyed with why); OK is one undo step, Esc / Cancel change nothing (scenarios `sim_contacts`, `sim_offset_bonded`); Study Settings > Contacts sets the automatic type and the Offset Bonded Search Distance too; Manual Contacts and connectors greyed | A[33] A[34] A[35]; T[106] |
| S15 | Mesh made at solve time; Generate Mesh to preview; Local Mesh Control (faces / edges / Body Selection, Fine-Coarse slider or Length) | Same; Generate Mesh shows the mesh on the model (DISPLAY > Show Mesh toggles it; never drawn over the design in DESIGN, nor for another study), its node and element counts on the Mesh row; Local Mesh Control with Body Selection, slider and Length (starts at the study's element size) | A[37] A[38] |
| S16 | Pre-check: a traffic-light icon (green / yellow / red) and a list of messages | The Pre-check button's icon follows the active study (green, yellow, red), its tooltip and the Pre-check list give the engine's sentences; Solve from the list (greyed when red); a red list also has Repair (see S17) | A[42] F[92] |
| S17 | Solve dialog: the studies, "Solve 1 Study"; Job Status with progress per phase, Cancel during some phases; Job Status lists completed and failed solves | The design's studies with their light, ticked, "Solve N Studies"; it says it solves on this computer; a red study is refused with its sentences and has a **Repair** button next to it, which closes the dialog and takes the person to the first thing to fix, told why: the Edit dialog of a load or constraint that lost its faces, Structural Constraints when nothing holds the model, DOF View when a body is not held, Study Materials for a material that lacks a value or a load on a body left out of the study, else the Pre-check list; progress by stage, elapsed time, Cancel at any stage (only Close once it ended; a cancelled or failed solve shows the stage it stopped at); a body of the study deleted while it solves stops it with a sentence naming the body; setup changes are refused while it solves (told why), Undo still works (the results then come out of date); studies solved one after another; the window stays usable; the progress window (Job Status, also opened any time from SOLVE > Job Status) lists this session's earlier solves and meshes with their time and result, and a solved one's row shows its results on a double-click, its design brought to the front in SIMULATION (Fusion's action per completed solve); the rows name each study from its own design, whichever design is in front | A[42] A[43] A[44]; **(Fission 180)** local; what Repair opens is G |
| S18 | Results open on the RESULTS tab when the solve ends | Handed over to `simulation_results_ui.show(study)` (sim-results), else the RESULTS tab; only when the design is in front in SIMULATION: a person who went on working in DESIGN (or another design) while it solved stays there and is told where the results are | A[8]; G (mem) |
| S19 | Out of date when the design or study changed after the solve | "Results (out of date)" row, yellow; a setup change made during the solve also makes it out of date | F[85] A[65] |
| S20 | MANAGE: Settings, Local Mesh Control, Load Case Attributes | Same; Load Case Attributes lists every load and constraint with place, size, direction and status (OK / lost / suppressed) | A[28] A[49] |
| S21 | DISPLAY: DOF View shows which bodies can still move | A toggle: arrows over the model show each way a piece can still move (three slides and three turns for a piece nothing holds; the slides and turns its constraints leave free for one held in part, e.g. a turn about a held edge, from the engine's not-held analysis); those bodies are selected and named with how they can move; the arrows follow the setup until DOF View is switched off (or the workspace left) | F[92] |
| S22 | Browser: Simulation Model, the study (Study Materials, Load Case with Constraints and Loads and Gravity, Contacts, Mesh, Results); Clone Study; Edit / Suppress / Delete; double-click | Same tree (bodies under the model, with Exclude from Study / Include in Study); Activate, Settings, Clone Study, Rename, Delete on a study; Edit (bold), Suppress / Unsuppress, Rename, Delete on an item; double-click: activate a study, edit an item, open Study Materials / Gravity / Contact Manager / Mesh settings / Results; Delete and F2 keys (several rows picked with Ctrl are deleted together, one undo step); a click on a constraint's or load's row lights up what it is on, and a new Structural Constraints / Loads dialog does not start on those faces (only on faces picked in the view); deleting a study whose mesh shows hides it first, so Undo brings it back unshown | A[28] A[46] A[45]; G (mem) |
| S23 | Undo | Adding, editing, deleting, suppressing, renaming items; settings; materials; gravity; studies (new, clone, delete): one undo step each; Esc / Cancel leave nothing; a solve or a mesh is never in the undo history | outline 2.2 |
| S24 | A model not held enough fails | CalculiX's "singular" error turns into the engine's sentence; a solve that "worked" with the model moving more than half its size (a mechanism) is not shown as results: the progress says it is not held enough | A[41]; outline 0.8 |
| S25 | SETUP groups in workflow order (STUDY, SIMPLIFY, MATERIALS, CONSTRAINTS, LOADS, CONTACTS, DISPLAY, MANAGE, SOLVE, INSPECT, SELECT), each with its big button | Same order and members (research 9.2); every group shows a big button; original icons for every entry; on / off buttons (Ux, Uy, Uz, Flip Direction, Body Selection) look on when on | A[4]; G (mem) for the order |
| S26 | Every value field takes a unit override; Simulation follows the document's units (Document Settings > Units) | Same: the fields, the browser's texts, Load Case Attributes, Study Materials' properties and the mesh / contact lengths show N, MPa, N mm and the design's length in a metric design (N m in metres), lbf, psi, lbf in and inches in an inch design (lbf ft and feet in feet); a bare number is in the unit shown, a typed unit wins; the engine keeps N, MPa, mm, and a field left unchanged keeps its exact value | A[23] A[67] F[99] |
| S27 | In Simulation the right-click marking menu offers the setup's commands; the design's keys do nothing (the design is changed in Design) | The marking menu's ring: Repeat (the last setup command only), Study Materials, Structural Loads, Undo, Structural Constraints, Pre-check, Solve, Settings (OK / Cancel while a dialog is open); its list: Redo, Generate Mesh, Local Mesh Control, DOF View, Hide / Show All / Fit / Look At, orbit centre. Delete, E, Q, F, H, M, J, A, Ctrl+C / Ctrl+V, Ctrl+B and the sketch keys are off while SIMULATION shows (Delete made a Delete Face step from a face picked in the view); the browser still deletes a study item with Delete | G (mem); outline 2.2 |
| S28 | A load or constraint whose faces were removed is flagged (Load Case Attributes' status icon) | The browser row is marked with "Lost what it was on: edit it and pick again", the pre-check is red, Load Case Attributes says "Lost its faces"; Edit shows the picks as the design is now (a face the engine found again by its shape, under its new name), leaves out the gone ones and says how many to pick again | A[28] |

### Scenarios (real clicks, `Fission180Tests/gui/scenarios/sim_setup_*.py`)

| Scenario | Paths |
|---|---|
| `sim_setup_bracket` | enter, New Study, the Pre-check list red with Repair, which opens Structural Constraints: Fixed at the holes, Force on the arm, Pre-check green, Solve, results handed over, leave (tabs, timeline, browser, nothing leaked), enter again |
| `sim_setup_dialogs` | Esc on New Study, the gear's settings, a refusal (nothing holds), Esc / Cancel in the item dialogs, Study Materials + undo / redo, Settings + undo, gravity on, Edit Gravity (Flip; Normal from a side face; Normal from a straight edge), contacts, Load Case Attributes, undo / redo of a constraint |
| `sim_setup_browser` | solve, Edit Load from the browser, out of date, solve again from the Results row (the progress lists the earlier solve), double-click edit + Cancel, Suppress / Unsuppress, F2 rename + undo, Delete key + undo, Clone Study, Activate, delete a study, a design change makes it out of date; the arm deleted and made again (Force 1's face found again by its shape), solved: up to date at once |
| `sim_setup_documents` | two glued bodies (Automatic Contacts, Contact Manager), DOF View on (both free, six arrows) and off once the base is fixed, Exclude / Include, solve with a result per body, design tabs keep their workspaces, save / close / reopen with the study and results (none of it in DESIGN's browser or timeline after reopening); "Keep the results in the design file" off: reopened with the summary only, still up to date; another design's tab clicked during a solve: it stays in front, the progress names the study, a double-click on its row brings its design forward on RESULTS |
| `sim_setup_kinds` | every constraint and load type (Pin filter and defaults, Moment with a unit, vector force components, pressure flip, prescribed displacement), Bearing Load (round faces only, its direction turned across the hole) and Remote Force (its point), Local Mesh Control with Body Selection, Generate Mesh + Show Mesh (not drawn in DESIGN), Cancel a solve |
| `sim_setup_workspace` | entering with a sketch open, leaving with a dialog open, Esc, a second study (undo / redo of it), Solve dialog with two studies (one refused), undo while results show, leaving from RESULTS, leaving for DESIGN during a solve (not taken back when it ends), the design closed during a solve (the solver stops, the progress window says the study is gone, a new design opens in DESIGN) |
| `sim_setup_components` | an empty design, moved components, a model held by one edge (DOF View: it can still turn about the edge, one turning arrow; not held enough) |
| `sim_setup_glyphs` | the glyphs rendered off screen: drawn, hidden on request, same screen size after a zoom, gone in DESIGN; DOF View's arrows drawn over the model and gone when it is off |
| `sim_setup_canvas` | the right-click marking menu in SIMULATION (the setup's commands, none of the design's; Structural Loads from the ring; Repeat Structural Loads), Delete and E on a face picked in the view change nothing, the design's ring and keys back in DESIGN |
| `sim_setup_lost` | a design change takes a load's face away: its row marked with the reason, pre-check red, Load Case Attributes "Lost its faces"; Solve: "Cannot solve" with Repair, Solve refused; Repair opens Edit Load (told why), which says the face is gone; a new pick, OK: fine again; the Fixed deleted: Repair opens Structural Constraints, a hole picked: not red; the body deleted: the study stays, red, Repair opens the Pre-check list (no solid body); SOLVE > Job Status with nothing solved says so; DOF View and Generate Mesh say there is no solid body |
| `sim_setup_mesh` | Generate Mesh, an absolute 3 mm size (the Mesh row out of date, a finer mesh), Adaptive Mesh Refinement Low solved in several passes, a second study held by nothing with two balanced forces (the view turned to reach the far end): red, then Remove rigid body modes: solved; SOLVE > Job Status lists the session's meshes and solves, a double-click shows Study 1's results |
| `sim_setup_more` | Frictionless on a side face, Force Per Entity on two faces, Moment by Angle (its axis out of the face) then Vector (carried over) about a typed axis, gravity along a typed vector, Local Mesh Control edited from the browser + undo, a Force by Angle (About X 30: turned, kept, shown again by Edit and Load Case Attributes, carried to Vector, kept by Clone Study) |
| `sim_setup_two` | two bodies 0.5 mm apart: red (the top held by nothing), Solve > Repair switches DOF View on with the top named; no contact at 0.1 mm, bonded with the tolerance typed as 1 mm (kept), DOF View: held through the contact, Clone Study with Aluminium for one body, In Study unticked + undo, "Solve 2 Studies": both solved, each body in its study's material; Top excluded with a force on it: red, Repair opens Study Materials (told why), Top ticked In Study: not red |
| `sim_setup_during` | while a study solves: Undo (the solve goes on; the results come out of date), Edit Load and Generate Mesh refused with a sentence, Cancel (the stage it stopped at says cancelled) and Solve again at once, the bracket deleted in DESIGN (the solve stops with a sentence naming it; red afterwards) |
| `sim_setup_odd` | odd actions: Delete on the study with Structural Loads open (the dialog ends first, no New Study dialog, Undo), leaving for DESIGN with Study Materials open, deleting a meshed study (Show Mesh off, Undo brings it back unshown), an empty name refused, Delete refused while it solves (told why), a new load dialog not starting on the faces a row lit up, Ctrl+Z in a pick dialog, DOF View on / off, Edit Gravity + Esc, designs closed with Structural Loads or Settings open (no undo step left open, no error, the next design's Generate Mesh runs), two rows Ctrl-picked and deleted in one undo step, the only constraint suppressed: Repair says so, the Solve dialog and Load Case Attributes closing with their design |
| `sim_setup_units` | Document Settings > Units: Inch from the SIMULATION browser; a force typed as 50 (lbf) kept as 222.4 N, the browser and Load Case Attributes in lbf, Edit + OK changes nothing, psi, inches for Local Mesh Control, the mesh size and the contact tolerance (0.1 mm kept exactly); back to Millimeter |
| `sim_contacts` | Contact Manager: Automatic (Bonded), Separation with friction 0.2, OK (one undo step: Undo / Redo), Sliding then Esc (nothing changed); Automatic Contacts: Rough as the study's type, Generate keeps the pair's own type; the pair back to Automatic (Rough); a Fixed and a 500 N force: solved, a result per body, the reactions take the 500 N |
| `sim_load_cases` | Right-click Load Case 1 > New Load Case (active; Undo / Redo), a Fixed and a 300 N load into it, Rename to Lifted in the row, Solve: the legend's Load Case selector lists both, Load Case 1 chosen there shows its results (Lifted / 1.125, beam theory) without making the study out of date, a double-click on Lifted in the browser brings its results back, Delete Load Case takes its items |

### Known gaps

- **Simplify**: simulation models of their own are not built (see
  "Simplify" below for what is).
- **Load cases**: New / Clone / Rename / Delete / Activate from the Load Case row's right-click
  menu (double-click activates); the SETUP commands add to the active case; gravity is shared.
- **Manual Contacts** joins two whole bodies wherever they meet, not two single faces.
  The contact types themselves are in Automatic Contacts and the Contact Manager.
- The Job Status list of earlier solves covers this session only (Fusion's cloud keeps its
  jobs). What Fusion's Repair opens is not known (research 3.10 names the button only):
  Fission 180's goes to the first thing that stops the solve.
- **Glyph look**: Fission 180's own (Fusion's are unknown here; research 3.12 is G). xvfb shows no
  3D on the screen, but FreeCAD's off-screen picture does: `sim_setup_glyphs` renders the view
  with and without them and checks their colours.
- **Engine issues found while building the UI** (reported to sim-core in
  `docs/fission180/sessions/beta3-sim-ui.md`): fixed by sim-core since: a whole-body pick dropped by
  the engine's link list, a model held by one edge that "solved" with 1e10 mm of movement (now
  "not held enough" in the pre-check; the UI still refuses such results:
  `simulation_solve_dialog.loose_result`), the result summary keyed bodies by label (two
  components' "Body1" shared one entry), the result fingerprint was taken when the solve ended,
  and "Keep the results in the design file" made results look out of date. The last two were
  closed by the sim QA (`docs/fission180/sessions/beta3-sim-qa.md`): the engine turns a Bearing
  Load's default across its hole (and refuses a direction along it), and stops a solve whose
  body was deleted with a sentence, for every caller (the AI, scripts), not only the dialog.

## Global loads, point masses and connectors

`simulation_extras_core.py` (the mechanics, no FreeCAD), `simulation_extras.py` (the model of a
study), `simulation_extras_ui.py` (the dialogs), checked by `Fission180Tests/headless/sim_extras_check.py`
(real FreeCAD and CalculiX) and `sim_extra_loads` (real clicks). help.autodesk.com could not be
opened here: Fusion's side comes from search excerpts of its help and forum.

| Fusion | Fission 180 | Checked against |
|---|---|---|
| LOADS > Linear Global Load: an acceleration of the whole model (one per study) | Magnitude (m/s^2, or `5 g`) and a direction (typed, or a face or edge); adds to gravity. The arrow is the way the material is pushed, like gravity's: Fusion's own sense was not found, and the dialog says which it is | A bar under its own acceleration: root stress 7.729 MPa, rho a L 7.747; its end moves rho a L^2 / 2E within 0.03 %; the reaction is m a |
| LOADS > Angular Global Load: velocity and acceleration about an axis | Both, about a picked round face or edge, or a typed point and direction. Velocity pulls outwards (rho w^2 r); acceleration leaves the material behind (-rho a x r) | A thin ring: 75.13 MPa, rho w^2 r^2 75.10; a thick ring inside 77.66 (77.65), outside 72.65 (72.65); a solid disc's middle 8.137 (8.147); the moment to speed it up exact |
| LOADS > Point Mass (Auto): a body replaced by its mass | The bodies leave the study; their mass, at their centre of mass, pulls on the picked faces | The weight exact; the part bends exactly as under a Remote Force of m g |
| LOADS > Point Mass (Manual) | A mass at a point on the picked faces | The same |
| CONSTRAINTS > Rigid Body Connector: Rigid Body, Interpolation | An anchor and the faces, edges or corners joined to it; x, y, z can be left free; Interpolation moves a corner by the average of the picks | A lever on it: the tip moves 0.2311 mm, by hand 0.2320; Interpolation within 0.03 % |
| CONSTRAINTS > Bolt Connector: with a nut or in a threaded hole, preload as a force or a torque | The hole's edge under the head, then the nut's edge or the threaded hole; the diameter from the hole or typed; six steels; washers (they lengthen the bolt); preload none, axial or torque (F = T / (K d)). Reaction Force and the report list each bolt's axial force, shear, moment and stress | Preload 5000 N exact; under 5000 N more 5517.3 N, P + F kb / (kb + kj) 5518.5; once the joint opens the whole load, exact; without a preload in a gap, a round cantilever, exact |

The bolt is a beam between two rigid circles. In a threaded hole its length ends at the middle
of the threaded face (Fission 180's choice). The preload is put on in a step of its own, before
the loads. Give the parts a Separation contact: with a Bonded one the joint cannot open, so
past that point the bolt's force comes out too small.

### Simplify

Fusion's Simplify is a tab of its own that edits a copy of the design (a simulation model).
Fission 180 has one dialog, and keeps what the study does without in the study
(`simulation_simplify.py`): the design's shape is healed without those faces each time the
study needs it, so later design changes reach the study by themselves.

| Fusion | Fission 180 |
|---|---|
| Remove components and bodies | The bodies, ticked or not (the same list as Study Materials > In Study) |
| Remove Features (small rounds, holes, chamfers... by relative size, a count) | The design's steps, ticked to leave them out; and **Find**: every hole, boss and round with a diameter up to a size (a blind hole's floor with it), on imported bodies too. Chamfers and flat pockets are not found by size: tick their step or click their faces |
| Remove Faces | Click faces |
| Esc / Finish Simplify | Cancel / OK (one undo step); a Simplify row under the study: double-click edits, Suppress solves with everything again |
| Replace with Primitives | Its own dialog (2026-12-22, `simulation_primitives.py`): click bodies, Shape (Box, Cylinder, Sphere), sizes from the smallest shape round the bodies until one is typed; for a cylinder the axis (best fit: X, Y, Z or a cylindrical face's own). One primitive stands for all the picked bodies, with the first one's study material; loads on a place it covers stay, others are refused in words. Follows the design. Simplify's Replaced list takes one out again. Not there: grips in the view, Components with Replace all occurrences, moving the primitive |
| Several simulation models | Not built |

What goes is drawn red, in the dialog and in SETUP. Constraints and loads stay on the design's
faces: a face that grows over a hole taken off is loaded whole; a load on something taken off
is refused in the pre-check. What cannot be healed is refused with its name. Checked by
`sim_extras_check` (a bar with two holes and a round bends as the plain bar within 0.2 %) and
the `sim_simplify` scenario.

Not built: a point mass's rotary inertia (it acts as a point under an angular acceleration);
Remote constraint; Fusion's bolt washers do not spread the head's pressure here.

## Results

(builder sim-results, branch `sf/sim-results`, 2026-10-26/27.) Fusion's RESULTS tab of a
Static Stress study. Files (`src/Mod/Fission180/fission180/`):

| File | What it holds |
|---|---|
| `simulation_results_core.py` | the rules, no FreeCAD / Qt, unit tested: Fusion's result list (type + component), units, the colour map texture and legend, the safety factor targets and their sentence, deformation and animation, the outer surface of the tetrahedral mesh (10-node faces split in 4, facing out; mesh and outline edges), a ray against it (probes), a level set through it (the slice plane and the iso-surface, in numpy), a point found in it with its weights (Point Probes), Solver Data's rows, the convergence plot's data, the HTML report |
| `simulation_results.py` | the document side, no Qt: a study's results as arrays (kept per solve), strain components, values and displacement at any point inside the part, Results Details' numbers, the report's data |
| `simulation_results_view.py` | the drawing: Fission 180's own Coin nodes (never document objects), the legend, the tags and the animation bar floating over the 3D view |
| `simulation_results_ui.py` | when the results show (the RESULTS tab watcher), `show(study)` for sim-ui's Solve dialog, `hide()`, Compare, the 23 commands |
| `simulation_results_panels.py` | Surface Probes, Point Probes, Slice Plane, Iso-surface, Results Details, Legend Min/Max, Compare, Report, Reaction Force, Solver Data, Convergence Plot, Save Animation, a solve from out-of-date results when sim-ui's Solve is missing |

Shared files: `ribbon_config.py` (the RESULTS tab's groups: commands, icons, ticks),
`tools/fission180/icons_simresults.py` (23 icons), `docs/fission180/parity-checklist.md`
(regenerated). No FreeCAD core change. Sources as in the research file (**A** Autodesk, **F**
forum, **T** tutorial / exported report, **G** guess); four WebSearch excerpts this session:
Autodesk's Results details help (three states against a Lower and an Upper target, "reducing the
Upper Target can ... give a false positive"), an Autodesk Learn video (default targets "three
... lower limit and six is the upper limit"), Autodesk's legend help (result drop-down, a second
drop-down for direction or type, units, legend options with colour bands), guided results
("suggestions for steps you can take"); later: Autodesk's Point probes help (probes "can be
relocated internally", "global coordinates", the first place "picked from any visible surface
including slice planes and iso-surfaces", "fixed in the global coordinate system, however the
displacement is honored in the scene") and an AU handout (moved "using the grips or x, y and z
inputs"); no Fusion source on the iso-surface's dialog was found (Autodesk Flow Design's iso
surface: a Value slider over the result, an opacity); an Autodesk blog excerpt on adaptive
mesh refinement (it "unlocks 2D convergence plots" of the von Mises stress, displacement, 1st
and 3rd principal stress; where the plot opens was not found).

### What shows, when

| Fusion | Fission 180 | Src |
|---|---|---|
| After a solve the canvas shows the results, Safety Factor first, with min / max tags | sim-ui's Solve dialog calls `simulation_results_ui.show(study)`: the SIMULATION workspace's RESULTS tab, Safety Factor, min / max tags | A[80] A[71] |
| The RESULTS tab exists once there are results | The RESULTS tab shows only while the active study (sim-ui's) has results; selecting it shows them, SETUP / DESIGN / another document puts them away | A[49], G (mem) |
| The deformed shape is Adjusted by default | Adjusted (largest movement = 5 % of the model's bounding-box diagonal) | A[51], research Q9 |
| (Fusion keeps results in its cloud) | Display only: Fission 180's own Coin nodes; the design's bodies are hidden on the 3D view only (their Coin switch, never Visibility): nothing in the undo history, the file, the modified mark or the study's out-of-date fingerprint (checked in the scenarios) | Fission 180 |
| Results tied to a design version: "out of date" when the design changed; solve again | The legend warns "out of date" with **Solve Again** (sim-ui's Solve dialog), Results Details and the report say it too; Undo of the change clears it | F[85] A[65] |
| Finish Results returns to SETUP | Same; the bodies show again | G (mem) |
| A body's eye in the browser hides it on the results too (to see the results of the parts inside) | The browser's eye of a study body off: its elements are left out of the drawn result (the surfaces of the bodies left are drawn, slices and iso-surfaces too; the min / max tags mark the bodies shown), the colour scale stays the whole study's; on again: back. (sim-core counts a hidden body out of a study without its own body list, so the results say they are out of date meanwhile.) | G (mem) |
| (results not saved) | A study whose results were not kept with the design (sim-core's Keep results off) has no RESULTS tab; `show()` says to solve again | Fission 180 |

### The legend and the result list

| Fusion | Fission 180 | Src |
|---|---|---|
| Legend: result drop-down, a second drop-down for the component, a unit drop-down, legend options | Same, at the top left of the 3D view: Safety Factor / Stress / Displacement / Strain, then the component; units MPa, kPa, Pa, psi, ksi or mm, cm, m, in (none for the safety factor and strain), first in **the design's units** (Document Settings > Units: an inch or foot design shows inches and psi, a cm design cm; it follows a change at once), then the one chosen | A[77] A[49] A[67], Autodesk legend help; place G |
| Result types | Safety Factor; Stress: Von Mises, 1st / 3rd Principal, Normal XX / YY / ZZ, Shear XY / YZ / ZX; Displacement: Total, X, Y, Z; Strain: Equivalent, 1st / 3rd Principal, Normal XX / YY / ZZ, Shear XY / YZ / ZX (worked out from the solve's strain tensor; a shear strain is the angle a right corner changes by, shear stress / G: twice the tensor's; **Guess** that Fusion's is the same); **(0.1.0-beta.4.5.1)** Contact Pressure, offered when the study has a Separation or Rough contact (scenarios `sim_contacts`, `sim_load_cases`) | A[48], components G (A[82] Inventor) |
| A vertical colour bar with min and max | Max above, Min below the bar, 9 values (the safety factor every 1.5); colours blue - cyan - green - yellow - red drawn with a colour map texture, so the colours between two nodes follow the map; a 10-node element's face is drawn with its quadratic shape functions (16 small triangles), so a coarse mesh shows its field smoothly | G (mem) |
| Safety factor capped at 15; no legend min / max for it | Scale 0 .. 15, red low, blue high | F[89] F[90] T[107] |
| Legend options: colour transitions (bands) | "..." > Smooth Colours / Colour Bands (9 bands) | Autodesk legend help |
| Legend Min/Max (legacy viewer: RESULT TOOLS > Legend Min/Max; not for the safety factor); the colour bar's sliders: drag the top or the bottom of the legend to narrow the range, hiding what is beyond | RESULT TOOLS > Legend Min/Max and the legend's "..." menu: Min and Max in the legend's unit, Reset; **the colour bar's two ends have handles**: drag one and let go to narrow the range, double-click the bar for the result's own range; values beyond take the end colours, or are **drawn grey** with "..." > Grey Outside the Range (Fission 180's grey for Fusion's hiding); the legend shows the result's own min / max and says the colours' range; none of it for the safety factor | A[53] F[90], web excerpts (Fusion blog, AU handout) |
| Results Details button next to the Load Case selector | The "i" button in the legend; the Load Case selector above it with several load cases (0.1.0-beta.4.5.1) | A[61] |

### RESULTS tab commands

| Group: Fusion | Fission 180 | Src |
|---|---|---|
| RESULT TOOLS: Animate (legacy dialog with steps; online viewer: bar at the bottom of the canvas, speed 0.25x - 2x, up to 100 frames, play once / loop / mirror loop, save .webm) | Animate: a bar at the bottom left of the 3D view: Play / Stop, 0.25x - 2x, 10 - 100 steps, Play Once / Loop / Mirror Loop, **Save...** (an animated GIF, an MP4 video or a WebP: one picture of the 3D view per step, at the speed chosen, looping as chosen, the legend drawn in; Pillow, which FreeCAD bundles), Close; undeformed to the chosen scale (Adjusted when Undeformed is chosen) | A[52]; GIF / MP4 / WebP instead of .webm: G |
| RESULT TOOLS: Results Details | The lowest safety factor against the Lower / Upper targets (3 / 6) in a sentence with advice (Fission 180's words; it names the body it is in when the study has several), the targets editable, **Show the target bands on the model** (the newer viewer's guided bands: below / meets / above), per body: material, strength (yield or ultimate), max von Mises, min safety factor (in its band's colour: below / meets / above), max displacement, in the legend's units (an inch design: psi / ksi and inches); every result's min / max; the mesh; the limits of the study; the deformation scale at the bottom | Autodesk help (Results details), Learn video, A[54] A[71] A[51] |
| RESULT TOOLS: Report (General, Properties, Studies; Preview / Save; HTML) | Report: General (title, author, logo, cover picture, summary), Properties (project, approved by, revision), Studies (this design's studies with results, the one shown ticked: one report can cover several), pictures or not, file; **Preview** (the report in the web browser, nothing saved; the dialog stays open), Save / Save and Open (the web browser). One HTML page: the cover, then per study the sentence, the limits, settings, materials with strengths, constraints and loads with their faces, contacts, mesh (and the adaptive refinement's solves), every result's min / max, per body (in the legend's units), the reaction force at each constraint, a picture of the loads and constraints and three of the results with their legend drawn in (and the convergence chart of a study solved with adaptive refinement) | A[62] T[107] |
| Convergence plots after a solve with adaptive mesh refinement (2D, of the result judged: von Mises, displacement, 1st or 3rd principal) | RESULT TOOLS > **Convergence Plot** (greyed for a study solved without adaptive refinement): the judged result's highest value (the 3rd principal's lowest) at each solve on a chart, over a band showing the tolerance around the last solve; a table with each solve's nodes, elements, value and the change from the solve before (the engine's own rule: % of the larger of the two); a sentence: converged within the tolerance, or not and what to do (allow more refinements); the report's mesh section has the same table. Its place in the ribbon is Fission 180's | A[71] A[76], web excerpt (Autodesk blog: "2D convergence plots"); place G |
| RESULT TOOLS: Compare (up to 4 studies; the canvas splits into views; Finish closes it; no probes in the legacy Compare) | Compare: tick 2 to 4 of the design's studies with results; **the 3D view splits in panes** (two studies: two side by side; three or four: four panes, Navigation bar > Viewports' layouts), each study's result in its own pane, starting from the view's camera, **the panes turning together** (turn, pan or zoom one, the others follow); each pane's tag names its study with its min and max (and says when the study is out of date); an empty fourth pane says so; **one colour scale** and one deformation scale (the same colour is the same value; a bigger bend looks bigger: Fission 180's choice) with one legend; the legend's result and unit, DEFORMATION and Show Mesh work on all; probes, slices and the rest rest meanwhile; **Finish Compare** under the legend, Compare again, FINISH RESULTS, SETUP, another design, Viewports > Single View or a solve that ends (its study's results then show) end it and put the view back as it was (a view that cannot be split shows the studies side by side in it) | A[61] F[86], G |
| DEFORMATION: Undeformed, Actual, Adjusted x 0.5, Adjusted, x 2, x 5 | Same, ticked in the menu; also in Results Details | A[51] |
| DISPLAY: Mesh, Wireframe | Show Mesh (element edges); **Undeformed Model** (the unloaded shape see-through: the web viewer's "Show Undeformed model"); **Wireframe** (the mesh's edges in the result's colours, no faces; probes, slices and Compare work with it; Autodesk's help names the toggle but not its look, so the colours are Fission 180's); **Loads and Constraints** (sim-ui's glyphs on the results, off by default) | A[49] A[68], G |
| INSPECT: Surface Probes (hovering shows the value under the mouse, a click places a tag; as many as wanted) | The value under the mouse follows it over the result (a lighter tag, gone off the model); a click: a tag with the value of the node under the mouse; as many as wanted; they read the result chosen in the legend; Remove (the one chosen in the list), Clear All; Esc / Close keeps them | A[55], web excerpt |
| INSPECT: Show Min/Max | Toggle (on by default) | A[80] A[57] |
| INSPECT: Measure | Fission 180's Measure works on the design's bodies, which the results hide: opening it from RESULTS brings SETUP back with the model shown (and says so) | G |
| INSPECT: Reaction Force | A table: the force each constraint takes (X, Y, Z, total), from the solve (sim-core's `summary["reactions"]`), and while it is open a tag on each constraint's faces with its total | A[48] A[58] |
| INSPECT: Slice Plane (legacy: Shaded, Mesh Lines, Vectors, Clipping; online: Section, Slice) | A plane across X, Y or Z, **on one of the design's construction planes** ("On Offset Plane 1"), or **parallel to a face clicked on the result** (any direction; half way across the part, the half away from the face kept so the cut looks at you), position (field, slider, or the plane's drag arrow), Flip; **Cut the result away** (clipping, the cut face coloured with the values inside) or **Slice alone** (the cut face inside the whole result drawn see-through); **Mesh lines on the cut** (the legacy Mesh Lines style: where the plane crosses the elements, to judge the mesh inside); **Displacement arrows on the cut** (the legacy Vectors style: arrows the way the material moves, longer where it moves more, coloured like the result there, evenly spread); a probe on the cut face reads the value inside; OK / Cancel / Remove Slice | A[56] |
| INSPECT: Point Probes (values inside the part; first placed on any visible surface, slice planes and iso-surfaces included; moved by grips or X, Y, Z; global coordinates, drawn with the displacement) | Point Probes: a click on the result, a slice's cut face or the iso-surface puts a probe there (inside surfaces first when the result is see-through); the value under the mouse while it moves; the chosen probe (the newest, or the one chosen in the table) has **grips**: three drag arrows along X, Y and Z; a table P1, P2... with X, Y, Z on the unloaded part (typed to move it, a unit allowed: "0.5 in") and the value of the result in the legend; outside the part it says so; the tag (a diamond) moves with the part as drawn (Deformation, Animate); Remove, Clear All; Close keeps them; the value is interpolated in the mesh (a node's own value at a node) | A[55], web excerpts |
| INSPECT: Iso-surface | Iso-surface: the surface inside the part where the result shown has one value, in the legend's colour of that value, the result see-through around it (cut by a clipping slice too); value field (legend unit) and slider between the result's lowest and highest (half way to start); the legend's result moves it to that result; a value nothing reaches says so; OK / Cancel (puts back what was there) / Remove Iso-surface | G (Flow Design's iso surface as the model) |
| INSPECT: Solver Data | Solver Data: when the study was solved and how long each step took (model, mesh, solver input, CalculiX, reading the results), the safety factor's basis; the mesh: nodes, degrees of freedom (3 per node), elements, order, element size, smallest / largest element edge, worst aspect ratio, elements over the limit, mesher; the adaptive refinement's solves; the solve's messages; Copy (as text) | A[57]; contents G |
| MANAGE | sim-ui's (shared with SETUP) | A[49] |
| FINISH RESULTS | Finish Results | G (mem) |
| Right click on the results (the marking menu) | The RESULTS tab's own ring (sim QA): Repeat (the last RESULTS command), Surface Probes, Show Min/Max, Undo, Animate, Results Details, Finish Results, Report; its list: Redo, Slice Plane, Reaction Force, Show Mesh, Fit, Look At, the orbit centre (it showed SETUP's ring) | G (sim-results' note) |

### Known gaps (Results)

- **Compare's legends**: Fusion shows a legend in each study's view; Fission 180's panes share one
  legend and one colour scale (the same colour is the same value in every pane). With three
  studies the fourth pane stays empty (Fusion's layout for three was not found). Fusion's legacy
  Compare locks the deformation scale to Adjusted (F[86]); Fission 180's DEFORMATION changes it for
  every study at once.
- **Saving the animation as .webm**: Fission 180 saves an MP4 (its own writer; a loop is played
  three times), an animated GIF or a WebP.
- **The Vectors slice style** shows the displacement's arrows (what Fusion draws for a stress
  result there was not found: principal stress directions are not drawn).
- **The online viewer's threshold sliders**: the legend's handles narrow the range and Grey
  Outside the Range greys what is beyond; Fusion hides it (a grey part keeps the shape readable).
- **Contact pressure / force results**: not shown (CalculiX's contact output is not
  requested); Bonded contacts have none.
- **Load case selector**: the legend's drop-down (shown with several load cases) switches the
  results and the active load case.
- **Report**: no result steps (Static Stress has one); the pictures use the camera as it is
  when Save is pressed (each load case's pictures are drawn from its own results).
- **Point Probes' grips**: three separate arrows (X, Y, Z), not Fusion's one triad
  manipulator.
- **Iso-surface**: one at a time, of the result shown in the legend, in one colour (Fusion's
  own colouring of iso-surfaces was not found); several values at once are not offered.
- **Solver Data**: CalculiX's own output (its log) is not kept by the engine, so it is not shown;
  the timings, mesh statistics and the engine's messages are.
- **Reaction Moment** (a result type in Fusion's list): in the Reaction Force window, about the
  middle of what each constraint holds; not a plot of its own.
- **Convergence Plot's place**: where Fusion opens its convergence plots was not found;
  Fission 180 puts it in RESULT TOOLS (greyed for a study solved without adaptive refinement).
- **The legend's place** (top left of the 3D view) and the safety factor's colours (0 .. 15,
  red low) are guesses (research section 10, questions 1 and 6): a screenshot of Luca's Fusion
  would settle them.

## Modal, buckling and thermal studies

(track/e-simulation, 2026-12-23; spec `docs/fission180/dev/briefs/track-e.md`.) They share the setup, the mesh, the
materials, the contacts, the browser, the results tab and the report with Static Stress.
`fission180/simulation_studies_core.py` (no FreeCAD: what each type takes, CalculiX's tables, the words),
`fission180/simulation_studies.py` (the solves; `simulation.Job` calls it where the types part),
`material.thermal_values` (conductivity and expansion).

### Behaviour

| # | Fusion behaviour | Fission 180 | Src |
|---|---|---|---|
| M1 | Modal Frequencies: natural frequencies and shapes of the model as it is held | CalculiX `*FREQUENCY`; each mode is a result set, chosen in the legend ("Mode 1: 204.4 Hz"); a shape has no unit, its largest movement is 1; Results Details lists every mode with its period and the share of the mass that swings in X, Y and Z | A |
| M2 | A part that nothing holds has modes at about 0 Hz | Found by their shape (a movement and a turn bend nothing), not by a small number; named "0 Hz (moves freely)"; they do not use up the Number of Modes **(Fission 180)**; the first real vibration is shown first | A; count G |
| M3 | Number of Modes, Frequency Range, Compute Preloaded Modes | In Settings (the gear of New Study); 8 modes at first, at most 100. A range that ends before it starts is an error in the pre-check | A; 8 is G |
| M4 | Loads change the frequencies only when the modes are preloaded | The same: a static step first, the frequencies on its stresses; loads in a study without preload get a warning. Loads that would buckle the part: said, no frequency is shown | A |
| M5 | Point masses swing along | A `*MASS` node tied to its faces, with its lever; needs no gravity | A |
| B1 | Structural Buckling: load factors (the loads times this buckle the model) and shapes | Static first (held, balanced, the largest stress), then `*BUCKLE`; 3 modes at first. CalculiX finds only factors above 1 of the loads it is given and skips lower ones without a word: Fission 180 writes the loads tiny, finds the first factor, writes them again so that it is 1.5, and the two must agree | A; the way G |
| B2 | Below 1 the model buckles | In red: "The model BUCKLES under these loads: it carries only 0.49 times them". Also said: when the material yields first, when the loads turned round would buckle it sooner, when only those would | A; words own |
| T1 | Thermal: steady temperatures and heat flux | CalculiX `*HEAT TRANSFER, STEADY STATE`, in kelvin inside; Temperature, Heat Flux (and X, Y, Z), Thermal Gradient. Constraints and forces are greyed: only heat moves | A |
| T2 | Thermal Loads: Applied Temperature, Heat Source, Convection, Radiation, Internal Heat | The same five in LOADS > Thermal Loads. Heat Source: watts in all, or per area; on faces, edges or corners. °C, K, °F, W, BTU/h, W/(m² K), BTU/(h ft² °F) are taken; an inch design shows °F and BTU | A |
| T3 | (not found) | Each load's heat in or out is added up and held against the rest: "2.22 W go in, and leave again through Convection 1"; an amber word when they differ by more than 2 % **(Fission 180)** | - |
| T4 | A model needs something that sets its temperature | The pre-check names each part that is not joined to one (an Applied Temperature, Convection or Radiation) | A |
| T5 | Contacts | Parts that touch pass heat freely; No Contact stops it | G |
| S1 | Thermal Stress: the static stress of those temperatures, with forces | The heat is solved first, then the static study with those temperatures on every node; safety factor, reactions and forces checked as in Static Stress, Temperature and Heat Flux beside them | A |
| S3 | (not found) | Heat goes through a Bolt Connector's shank: k A / L between the mean temperatures under its head and its nut (thermal stress only; steel 50, stainless 15, aluminium 167, titanium 6.7 W/(m K)); a note says how much. The threads and the joint itself resist nothing, so a real bolt carries less | own |
| S2 | Stress-free temperature | In Settings, 25 °C at first | A; 25 is G |
| K1 | Material values | Conductivity and expansion of the physical material, shown in Study Materials. Where a material has none the study says which and does not solve: nothing is made up. The library's own rows that are based on another card (lead on copper) have their own values (`material.THERMAL`) | own |

Both read-only and writing AI tools take the types: `create_study` (type), `add_load` (the five thermal kinds),
`study_settings`, `study_results`, `study_probe`, `show_study_results` (mode), `study_report`; recipe
`docs/ai/recipes/heat-and-vibration.md`.

### Proof

`Fission180Tests/headless/sim_modes_check.py` and `sim_heat_check.py` (run by `unit/test_sim_studies_freecad.py`), at
the study's default mesh where nothing else is said, 2026-12-23:

| Case | Formula | Fission 180 | Off |
|---|---|---|---|
| Steel cantilever 200 x 20 x 10 mm: 1st bending, the stiff way, 2nd bending (Hz) | 203.2, 406.4, 1273 | 204.4, 405.6, 1268 | +0.6, -0.2, -0.4 % |
| The same held by nothing: 1st bending after six free modes (Hz) | 1293 | 1283 | -0.8 % |
| Slim cantilever, 20 mm then 5 mm mesh (Hz) | 30.48 | 30.63, 30.52 | +0.5, +0.1 % |
| 0.5 kg on the cantilever's end, and 60 mm beyond it (Hz) | 74.24, 54.02 | 74.62, 52.61 | +0.5, -2.6 % |
| Pressed, pulled with half its buckling load (Hz) | 144.6, 250.4 | 147.9, 245.9 | +2.3, -1.8 % |
| Euler's column: free at one end, pinned at both, held and pinned, held at both (kN) | 20.56, 82.25, 168.2, 329 | 20.7, 80.53, 165.3, 322.5 | +0.6, -2.1, -1.8, -2.0 % |
| 5 times what the column carries (factor) | 0.2 | 0.2013 | +0.6 % |
| Square plate pressed from two sides (kN) | 28.92 | 28.91 | 0.0 % |
| Wall: heat (W), three layers: heat and joints, air on both sides | 2000, 0.4981 | 2000, 0.4981 | 0.0 % |
| Fin in air: heat (W), its end (°C) | 7.739, 40.29 | 7.732, 40.30 | -0.1, 0.0 % |
| Plate that only glows its heat away (°C) | 501.8 | 501.8 | 0.0 % |
| Bar held at both ends, 100 °C warmer (MPa); free to grow (mm) | -240, 0.12 | -240, 0.12 | 0.0 % |
| Strip of two metals, heated (Timoshenko, 1/m) | 0.08295 | 0.08324 | +0.4 % |
| Tube, 100 °C inside and 20 °C outside: stress at the inner and the outer wall (MPa) | 183.7, 90.5 | 177.3, 91.6 | -3.5, +1.1 % |
| Tube with nothing holding it: 1st twisting (Hz) | 15600 | 15610 | 0.0 % |

Euler's column is a line without thickness, so a slimmer one comes nearer: pinned at both ends 2.1 % off at 20 times
as long as thick, 0.9 % at 40 times and 0.4 % at 80 times. What Static Stress solves, every type solves: twelve shapes with
holes, fillets and tubes at three mesh sizes in all five types, 180 of 180 (`sim_shapes_check.py`, by hand: half an hour);
in 11 of the 36 meshes curved elements that turned inside out were made straight first. In the window: `sim_study_types.py`, `simres_study_types.py`.

### Load cases and mesh refinement

(track/e2-simulation, 2026-12-23.) Every type has **load cases** as Static Stress has: solved one after the other on the same
mesh (`Side.begin` / `gather`), each with its own modes, temperatures or moments. The legend lists them
("Winter, Mode 1: 204.4 Hz"), the report has a part for each. **Adaptive mesh refinement** watches the lowest
frequency (Modal; finer where that shape is stressed most), the range of the temperatures or the heat flux (Thermal), the
stresses or the heat flux (Thermal Stress); not in Buckling and not with Heat over Time.

Proof (`headless/sim_cases_check.py`): every case gives, node by node, what the study gives with that case alone, in all five
ways to solve, and its formula. Refined from a mesh far too coarse: a thin strip's hum 1.57 % off, then 0.76, then 0.74 %.

### Published benchmarks (track/e-check, 2026-12-23)

`Fission180Tests/headless/sim_published_check.py`: 31 cases, each on a coarse and a finer mesh; the finer one is held to the
published value (run by `unit/test_sim_studies_freecad.py`). "NAFEMS" values were checked against the solver makers' public
pages that quote them, the others are formulas of the books named.

| Case | Published | Off, coarse mesh | Off, finer mesh |
|---|---|---|---|
| NAFEMS FV12, free thin plate, modes 7 to 12 (Hz) | 1.622 to 7.416 | +1.0 to +4.7 % | -0.4 to +0.3 % |
| NAFEMS FV16, thin plate held on one side, modes 1 to 6 (Hz) | 0.421 to 6.555 | +0.9 to +13 % | -0.3 to +1.4 % |
| NAFEMS FV32, tapered membrane, modes 1 to 6 (Hz) | 44.623 to 391.44 | +0.2 to +0.4 % | 0.0 to +0.1 % |
| NAFEMS FV52, thick plate on its lower edges, modes 4 to 9 (Hz) | 45.897 to 206.19 | -3.9 to 0 % | -4.2 to 0 % (1) |
| Clamped disc, three modes (Leissa) | 246 to 840 Hz | +2.1 to +5.7 % | +0.5 % |
| Beams on two pins, held and pinned, held at both ends (Blevins) | 113 to 257 Hz | -0.1 to +0.3 % | -0.1 to +0.1 % |
| Rod lengthwise and twisting; free ring; Lame's cube | formula | -0.3 to +0.4 % | -0.4 to +0.2 % |
| Plates pressed: both ways, 3 : 1, one side free (Timoshenko) | k = 2, 4, 1.44 | +3.2 to +4.2 % | -0.2 to +0.3 % |
| Plate clamped all round | k = 10.07 | **+17 %** (elements 12 times as long as the plate is thick) | +2.0 % |
| Ring pressed from outside; pole under its own weight (Greenhill) | formula | -2.1, +0.3 % | -2.1, +0.1 % |
| Deep cantilever tipping over; thin tube pressed on its ends | formula | +4.4, +6.7 % | +2.4, -1.7 % (2) |
| NAFEMS T2, glowing bar: 927.0 K; NAFEMS T4, cooled plate: 18.25 °C | - | 0.0, +0.4 % | 0.0, 0.0 % |
| ISO 10211 case 2, wall with a thermal bridge: 9.5 W/m | - | +0.1 % | -0.1 % |
| Square with one hot side, hollow ball, pipe off the middle, insulated pipe, hot wire, round fin, air with radiation | formula | at most 0.1 % | at most 0.1 % |
| Bar between walls, flat wall, warm disc, strip of two metals 1 : 3 | formula | at most 0.1 % | at most 0.3 % |
| Hollow ball, hot inside: stress inside, outside | 195.9, 78.4 MPa | -7.5, +2.4 % | -3.3, +0.7 % |
| Warm sleeve on a rod; bolt in a flange that grows more | 91.6 MPa; 17.5 kN | +4.3, +0.6 % | +1.4, +0.6 % |

(1) The published value is the thin plate's formula; this plate is a tenth as thick as wide and held on its lower edges only.
A frequency below it is right, and another program's page gives 44.09 Hz for the first mode (here 44.02).
(2) With Poisson's ratio 0, as the formula has no held ends: with 0.3 the tube swells between them and buckles 6.5 % sooner.

A coarse mesh makes a thin part seem stiffer: hum higher, carry more. The default mesh follows thin walls; a size typed by
hand with "thin walls" off does not.

### Coarse meshes on thin walls (track E2, 2026-12-23)

Off, in %, against a fine mesh, with "Size elements to thin walls" off:

| Part (mm) | Study | Element size: off |
|---|---|---|
| Plate 200 x 200 x 2, held all round | Static | 8: 0.9; 12: 2.4; 20: 10.8; 30: 39 |
| The same 4 thick | Static | 12: 1.7; 20: 6.1; 30: 13 |
| Plate 400 x 400 x 3, held all round | Static | 15: 1.2; 25: 3.4; 40: 14 |
| Open box 120 x 80 x 40, 2 thick | Static; Modal (worst of 8) | 8: 8; 12: 22; 20: 39; Modal 8: 5; 12: 20 |
| Tube 30 across, 1.5 thick | Static; Modal (worst of 8) | 8: 10; Modal 8: 33 |
| Ribbed plate, angle, strips, plate held at one end | Static | at most 4, at up to 24 times the wall |
| Angle, plate held at one end | Modal (worst of 8) | 12: 5, 2.7; 20: 6, 10 |

What counts is whether a wall is held or joined to others round its edge. The pre-check works out
300 x (size / span)^2.1 x (size / wall)^0.85 % for such walls (a third of it in Modal and Buckling for the others), says it from
4.5 % on, and names the size at which it is 3 % (`simulation_core.too_stiff`). The housing at that size is within 5 %. It takes one wall
thickness for the whole body (2 V / A): a thin wall on a thick block is not seen. Narrow strips are left out; their higher
modes (7th, 8th) can still be 10 % high.

### Known gaps

- **Symmetry planes** in Modal and Buckling hide the modes that differ on the two sides: a warning and a note say so.
- **Adaptive refinement in Buckling, a safety factor** (but in Thermal Stress): greyed with the reason.
- **Separation and Rough contacts, a bolt's preload** in Modal and Buckling: contacts that open have no single
  stiffness (the pre-check says so); a bolt counts with its stiffness, a note says that its tightening is left out.
- **Heat**: over time only in a Thermal study (next section); no radiation from face to face, no resistance in a contact, no value that changes with the
  temperature; a Rigid Body Connector passes no heat.
- **Pressure on a round wall in Buckling**: CalculiX keeps the pressure's direction while the wall bends; the true factor can
  be a quarter lower. The pre-check says so.
- **Many modes on a small mesh** (50 and more) take minutes: CalculiX's search, not Fission 180's work around it.

## Heat over time

(track/e2-simulation, 2026-12-23; spec `docs/fission180/dev/briefs/track-e2.md`. **(Fission 180)**: Fusion's Thermal study is
steady.) Rules `simulation_time_core.py`, solve `simulation_time.py`, window `simulation_time_ui.py` and
`simulation_time_settings.py`.

- **Settings** of a Thermal study: Heat over Time, Start Temperature (20 °C), Duration (10 min), Number of Moments (20,
  at most 100). The loads are whole from the start on and stay the same. No way out for the heat is needed then.
- **Solve**: `*HEAT TRANSFER, DIRECT` with CalculiX's iterative solver, 4 and then 8 steps from one moment to the next;
  the two together give the value shown (Richardson) and what the steps leave uncertain (a note above 5 %). The message
  says how far it is. Density and specific heat come from the material (`material.SPECIFIC_HEAT` where a card has none or
  another material's); one without is refused by the pre-check.
- **Results**: every moment is a result set ("t5"), the last one shown first. A bar in the view: Play and the time slider;
  one colour range for all moments. RESULT > INSPECT > Heat Curve: the clicked points over the time, with when each and
  the whole part reach a temperature. Said in words: the range at the moment shown, the heat taken up since the
  start, whether it has settled and if not about when. A mesh too coarse for a sudden start is said.
- **AI**: `study_settings` heat_over_time, `study_results` and `study_probe` time and reaches, `show_study_results` time.

Proof (`headless/sim_time_check.py`, `study_calls.py`), every node at every moment against the series solution
that Heisler's charts are drawn from:

| Case | Off, at most, in % of the whole difference |
|---|---|
| Wall 40 mm in air on both sides, Biot 1 | 0.06 |
| Steel wall 20 mm whose faces are put at 100 °C at once | 0.33 |
| Long round bar, Biot 2 | 0.48 |
| Ball, Biot 1 | 0.30 |
| Small block as one lump: temperatures; time to 60 °C; time until settled | 0.01; 0.12; 0.16 |
| The same by radiation alone: time to its last temperature | 0.07 |
| 5 W for 2 minutes with no way out: heat in it, 600 J | 0.00 |

Known gaps: loads that change with time; the stress over time; melting; values that change with temperature. 20 moments of a
mesh of 10,000 nodes take about a minute and 10 MB in the file.

## Injection Molding: a fill estimate

(next/simulation-molding, 2026-12-23; spec `docs/fission180/dev/briefs/track-h4-molding.md`; Fusion's names and the plastics' numbers:
`docs/fission180/dev/research/fusion-injection-molding.md`.) Rules, plastics and sentences `simulation_molding_core.py`, the flow
`simulation_molding_flow.py` (numpy and SciPy, our own; no CalculiX), the study `simulation_molding.py`, the window
`simulation_molding_ui.py`.

- **What it is**: a quick estimate of how molten plastic fills one part, called an estimate wherever a result shows (legend, Results
  Details, report, AI). A pressure or a cooling time can easily be off by 30 %.
- **Setup**: Setup Summary opens with a new study. LOADS > Injection Locations: click where the melt comes in (more than one is fine; X, Y, Z for an
  exact place; it moves along when the part grows). MANAGE > Process Settings: Injection Time Automatic (the time with the least pressure,
  0.05 to 10 s) or Specified, Melt Temperature, Mold Surface Temperature, Maximum Injection Pressure (180 MPa), Mold Opens Along.
  Structural and thermal loads, constraints, contacts and gravity are greyed: only plastic moves.
- **Results**: Fill Time, Fill Confidence, Injection Pressure, Solidified Plastic, Time to Ejection Temperature, Weld Lines, Air Traps, Wall
  Thickness; the time slider plays the melt through the part (grey: not there yet). In words: whether it fills, time, pressure, clamp force,
  weight, cooling, weld lines, where it fills last and what would make it easier. The clamp force is what the melt presses **while it fills**; the
  packing after that is not estimated and presses 2 to 10 times harder, so the range that molders count with stands beside it (2 to 5 US tons on a
  square inch of the area seen along the opening). A hollow that is closed all round is told: no mold makes it. A part that does not fill gets no clamp force. Mold Opens Along, Automatic: X, Y or Z
  where the part is seen largest; a component that is turned: square to its largest flat side.
- **Plastics**: ABS, polypropylene and polystyrene, typical values of a kind of plastic, not of a grade; every other material is greyed in Study
  Materials because no sourced viscosity is here.

| Plastic | Viscosity (Cross-WLF) | The rest |
|---|---|---|
| ABS | J. Polymers 2013, 720209 | data sheet of Terluran GP-22 |
| Polypropylene | PP505P, PAMM 2024, 202400101 | LyondellBasell's primer; ejection temperature 95 °C and diffusivity 0.083 mm²/s of molders' cooling tables |
| Polystyrene | Styron 615, University of Michigan | data sheet of Styrolution PS 158N |

  These numbers were read in search results, not in the papers themselves: check them there before relying on one. Limits of shear stress and
  shear rate: Moldex3D's published table.
- **Which grade** (the review, 2026-12-23; melt flow rates of the constants worked out for the standard's die, without its entry loss): the ABS constants
  give 20.0 cm³/10 min at 220 °C and 10 kg, the data sheet of Terluran GP-22 says 19: an ordinary molding grade. PP505P gives 3.1 g/10 min, its data sheet
  2.0: stiff-flowing, ordinary molding grades have 10 to 25. Styron 615 is confirmed in a second paper; its constants give 42 g/10 min at 200 °C and
  5 kg, the grade's entry on lookpolymers.com says 14: easy-flowing either way, ordinary grades have 4 to 10. So Study Materials, the results, the report
  and an AI's answers say that an ordinary polypropylene needs roughly 0.6 times the pressure and an ordinary polystyrene roughly 1.3 times (the data
  sheets' melt flow rates to the power of the melt's n). No ordinary grade could take their place: every published set found contradicts its own melt flow
  rate or is no ordinary grade: Styron 678 (Fluids 2020, 84, and a thesis) 123 instead of 10 to 11; PS 143E (eXPRESS Polymer Letters 2012, 417) 24 instead of
  10; the polypropylene of Wang's PVT chapter (InTech) 81 instead of 45. As a check of the rough factors, at the middle settings on four plates: PS 143E
  needs 0.98 to 1.34 times the pressure of Styron 615, Wang's polypropylene (45 g/10 min) 0.35 to 0.48 times that of PP505P on the three long
  ones (0.14 on a short thick one, where pressures are small); the rule gives 0.44.
- The first cooling values of polypropylene (5.5 s for 2 mm, less than ABS) were wrong: 8.2 s now.
- **AI**: `create_study` type injection_molding, `add_load` injection_location with point, `study_settings` molding, `study_results` (molding: every
  number, weld lines and air traps with where; time), `study_probe`, `study_report`.

Proof against closed formulas, on Fission 180's own meshes (`headless/sim_molding_check.py`):

| Case | Formula | Fission 180 | Off |
|---|---|---|---|
| Strip 100 x 50 x 2 mm, power-law melt: pressure (MPa) | 10.06 | 10.40 | +3.3 % |
| The same, a Newtonian melt | 6.155 | 6.264 | +1.8 % |
| The same, ABS at 240 °C, walls as hot (Rabinowitsch) | 17.98 | 18.53 | +3.0 % |
| The same with elements of 8, 4 and 2.5 mm | 10.06 | 10.36, 10.40, 10.24 | +3.0, +3.3, +1.7 % |
| Strip with 10 MPa held: how far the melt is (as MPa) | 10 | 10.09 to 10.35 | +0.9 to +3.5 % |
| 3 mm wall, then 2 mm: elements of 4 mm; of 1.2 mm | 7.491 | 7.683; 7.536 | +2.6; +0.6 % |
| Disc filled from its middle: pressure | 5.651 | 6.008 | +6.3 % |
| Disc: the front after 0.5, 1 and 2 s (mm) | 39.94, 56.45, 79.81 | 39.36, 56.31, 79.71 | -1.5, -0.3, -0.1 % |
| Clamp force of the strip; of the disc (kN) | 25.14; 46.09 | 24.97; 44.87 | -0.7; -2.6 % |
| Round bar, 4 mm thick, elements of 0.6 mm: power law; Newtonian (MPa) | 9.153; 15.92 | 9.30; 16.67 | +1.6; +4.7 % |
| The same, elements of 1.2 mm | 9.153; 15.92 | 9.490; 17.52 | +3.7; +10.0 % |
| Two legs of 3 and 2 mm: how much further the thick one is | 1.5 | 1.517 | +1.1 % |
| Two gates: pressure (MPa); where the fronts meet (mm) | 3.864; 50 | 4.040; 50.02 | +4.6; 0.0 % |
| Cooling of a 2 mm wall: ABS (s) | 8.059 | 8.058 | 0.0 % |
| Melt that went in = volume that is full | | | 0.0 % |

The power-law formulas leave out that the melt also sticks to the narrow sides of the strip, which adds about 2.5 % there (the Newtonian formula
counts it). A coarse round bar is a polygon: 1.2 mm elements make its section 5.4 % smaller, which is over half of the +10 %.

**With cooling** no formula exists. Against a full numerical solution across the wall (`unit/molding_reference.py`: flow, conduction and
shearing), 864 cases: ways of 60 to 350 mm in ABS, PP and PS, walls of 0.6 to 3 mm, coldest, middle and hottest settings (one number was set, 1.33,
on 150 mm ways at the middle settings). That solution first kept its heat wrongly (it lost 3 to 12 % of it, which put it up to 13 °C off at the
wall); the review corrected it against two independent ones, and the figures are therefore worse than the ones that first stood here:

| Injection time | Off | On average |
|---|---|---|
| a tenth of Automatic | +2 to +44 % | +16 % |
| 0.3 times Automatic | -5 to +30 % | +10 % |
| Automatic | -17 to +14 % | 0 % |
| 1.5 times Automatic | -23 to +10 % | -4 % |
| 2 times | -28 to +6 % | -7 % |
| 3 times | -38 to +2 % | -13 % |
| 5 times | -59 to -4 % | -20 % |
| 8 times | -70 to -9 % | -28 % |
| 20 times | -90 to -13 % | -39 % |

So from 1.5 times Automatic the study itself says "at least" with its pressure, and how much too low that can be, by how slow the fill is (about
27 % at 2 times, 47 % at 5 times, 78 % at 20 times; 13 of the 468 cases from 2 times on were further off, by up to 13 points: short ways in thick,
hot walls, mostly at pressures under 10 MPa): in the
headline, the sentences, Results Details, the report, Solve Configurations and an AI's answers. How far each plastic flows per millimetre of wall comes out inside
the ranges molders use (ABS 200 to 250, PP 250 to 350, PS about 250).

**How much the mesh changes**: a plate of 120 x 80 x 2 mm settles, 19.7, 19.7 and 18.5 MPa with elements of 8, 4 and 2 mm. An open tray (100 x 60 x 30 mm,
2 mm walls, one rib) does not: 23.2, 27.3, 22.4 and 25.4 MPa with 8, 4, 2 and 1.4 mm (18,000 to 129,000 nodes), about 10 % to either side of the middle, up and down
without getting closer. Its clamp force goes with it, 66 to 80 kN; its filling time (0.92 to 1.0 s) and cooling (11.5 to 11.7 s) hardly move. A finer mesh is
therefore no surer than the automatic one, and two versions of a part that differ by less than 20 % in pressure cannot be told apart.

**Weld lines** are told where melt that went round an opening of the part, or that came in at two places, meets again at 45° or more. None
where there is nothing to go round: a huge plate, a short shot, a strip, a cube, a box with a rib and a boss give 0; a frame exactly 1, two gates 1,
the box with a hole in its floor 1, behind the hole. Fronts that close behind a thick rim without an opening are not told.

Known gaps: runner, sprue and gate losses, packing, shrinkage, warping, sink marks, fibres, jetting, cooling channels, several bodies or inserts; no
measured molding was compared. Walls less than four times as wide as thick are said to be rough. Parts of 75,000 nodes take about half a minute.

## Shaking at a frequency

(track/e2-simulation, 2026-12-23. **(Fission 180)**: Fusion's modal study gives the frequencies only.) Rules
`simulation_shake_core.py`, solve `simulation_shake.py`, window `simulation_shake_ui.py`.

- **Settings** of a Modal Frequencies study: Shake at a Frequency, Frequency (50 Hz), What Shakes (the loads swing to and fro with
  their sizes as the largest of the swing; or what holds the part shakes, by so many g along X, Y or Z), Damping (2 %, the same
  for every vibration). The part must be held. With Compute Preloaded Modes the loads stand still on it (a tightened
  wire) and only the holding can shake. Gravity and Angular Global Loads do not swing: said.
- **Solve**: the modes up to twice the frequency (at most 100) with their stress, and the same push at rest; the
  swinging is each mode's answer as a mass on a spring with a damper, plus what the modes left out give at rest.
- **Results**: "Shaking at 50 Hz" is shown first, then "The same at rest" and the modes. Displacement is how far a place
  swings to each side, Stress its highest von Mises stress in a swing. In words: how many times as far as at rest, the nearest
  own vibration, a warning within 20 % of it, that swinging stress breaks parts early. RESULT > INSPECT > Shake Curve: picked
  points over the frequency, and how far at any other frequency without a new solve.
- **AI**: `study_settings` shake, `study_results` and `study_probe` at_hz.

Proof (`headless/sim_shake_check.py`, `study_calls.py`):

| Case | Formula | Fission 180 | Off |
|---|---|---|---|
| Strip pulled by 100 N and 400 N, one end clamped, the other pinned: its hum (Hz) | 227.7, 421.1 | 228.0, 421.7 | +0.15, +0.14 % |
| 2 kg on a strip, 5 % damping, pushed at 0.5, 0.9, 1, 1.1, 2 times its frequency (times as far as at rest) | 1.330, 4.757, 10, 4.218, 0.3326 | 1.330, 4.756, 10, 4.218, 0.3326 | 0.0 % |
| Its holding shaken by 1 g at its frequency (mm) | 0.1972 | 0.1999 | +1.4 % |
| Cantilever 300 mm pushed at its end at 45, 200, 330 Hz (mm) | 0.3566, 0.05825, 0.009825 | 0.3530, 0.05857, 0.009969 | -1.0, +0.6, +1.5 % |
| A skew push at 310 Hz against CalculiX's own `*STEADY STATE DYNAMICS`: every place | 2.242 | 2.242 | 0.0 % |

Known gaps: one damping for all vibrations; no start or end of a shaking (only the steady swing), no random shaking, no fatigue life.

## Nonlinear studies

(next/simulation, 2026-12-23; spec `docs/fission180/dev/briefs/track-h.md`, sources
`docs/fission180/dev/research/fusion-nonlinear.md`; for people: [nonlinear.md](../nonlinear.md).) **Nonlinear Static
Stress**: the load comes on in steps, and the part is followed as it changes. Rules and sentences
`simulation_nonlinear_core.py` (no FreeCAD), the solve `simulation_nonlinear.py` (`simulation.Job` calls it, as Heat over Time);
setup, mesh, contacts, browser, results tab and report are those of Static Stress.

### Behaviour

| # | Fusion behaviour | Fission 180 |
|---|---|---|
| N1 | Number of Steps | The number of even moments the results are kept at (10; at most 100 kept), and every corner of a load curve; the solver takes its own, smaller steps between them |
| N2 | Load curves in the study's settings and on a load | Study: comes on evenly; comes on, then off again; a table of time (0 to 1) and share of the load. A load or a Prescribed Displacement can have a table of its own. Gravity and the Linear and Angular Global Load follow the study's |
| N3 | Advanced Properties of a study material | From the material, Elastic, yields with a Tangent Modulus, stress-strain table (true stress over plastic strain), Neo-Hookean, Mooney-Rivlin. "From the material": rubber for a card softer than 100 MPa with a Poisson's ratio from 0.45, yielding for one with a yield strength, elastic for the rest **(Fission 180)** |
| N4 | (nothing is kept of a solve that stops) | A solve that stops keeps what it reached and says how far that is, and what it often means: the part gives way, snaps over or loses its contact **(Fission 180)** |
| N5 | - | Every moment is a result set ("40 % of the load", "Back to 50 %", "Load off"); drawn at true size; a result of its own, **Strain: Equivalent Plastic**, is what stays **(Fission 180)** |

### What CalculiX does with each card, measured

- **Large movements**: `*STEP, NLGEOM` with `*STATIC`, its results at `*TIME POINTS`. The limit on the forces left over is a tenth of
  CalculiX's own (`*CONTROLS, PARAMETERS=FIELD` 0.0005): with 0.5 % a strip's first step was 0.7 % off, with this 0.04 %, at no more
  work. Steps may grow after 7 rounds and to twice their size: a strip rolled up took 238 rounds for 340.
- **A solve that stops** is tried once more, with four times as many stops and wider limits on what is left over (2 %). On a strip
  rolled up by a moment that came to 145 degrees in place of 97, as near the formula as before (0.02 %). What the better of the two
  reached is kept.
- **Equations** (`*EQUATION`) keep the directions of the start: right for small movements, wrong once a face turns. So a Pin, a Remote
  constraint, a Moment and a Remote Force hold or turn their face by `*RIGID BODY`: the face is **one stiff piece**. A moment as
  forces that keep their direction was 70 % off after a quarter turn.
- **Pressure** follows the face as it turns; a Force keeps its direction. `*CLOAD` refuses one direction of a node that is loaded along two
  curves: there the two are added up into a curve of their own.
- **Yielding**: `*PLASTIC` with the true stress over the plastic strain, isotropic hardening. The Tangent Modulus (over the whole
  strain) is turned into the slope over the plastic strain. Left out, it is the line from the yield strength to the tensile
  strength at the card's strain at break; without that strain it is level.
- **Rubber**: `*HYPERELASTIC`, NEO HOOKE and MOONEY-RIVLIN. CalculiX's D1 is 2 / bulk modulus, Fusion's is half the bulk modulus.

### Proof

`Fission180Tests/headless/sim_nonlinear_check.py`, 2026-12-23 (steel unless said; one load each):

| Case | Formula | Fission 180 | Off |
|---|---|---|---|
| Strip 200 x 2 x 1 mm, force at its end 1, 3 and 5 EI/L2 (Bisshopp and Drucker; Mattiasson): its end down, of its length | 0.3017, 0.6033, 0.7138 | 0.3014, 0.6028, 0.7134 | -0.1 % |
| The same: its end inward, of its length | 0.0564, 0.2544, 0.3876 | 0.0563, 0.2541, 0.3873 | -0.1 % |
| Strip 100 x 4 x 1 mm rolled by a moment to 30 and 60 degrees: along | 0.9549, 0.8270 | 0.9551, 0.8278 | 0.0, +0.1 % |
| The same: up | 0.2559, 0.4775 | 0.2551, 0.4762 | -0.3 % |
| Lever on a pin turned by 38.4 degrees: its end (mm) | -10.836, 31.084 | -10.836, 31.084 | 0.0 % |
| Beam bent to 1.375 times its first yield: turn of its end (Chakrabarty) | 0.02993 | 0.02952 | -1.4 % |
| Let go again: the turn that stays (off in % of the full turn) | 0.00930 | 0.00893 | -1.2 % |
| Let go again: stress left at its surface (MPa; off in % of the yield strength) | 93.75 | 90.14 | -1.4 % |
| Bar stretched by 2.625 %, yield 250 MPa, tangent modulus 2000 MPa: true stress (MPa) | 300 | 300.2 | +0.1 % |
| The same: permanent strain; the force (N) | 0.02475; 29240 | 0.02485; 29259 | +0.4; +0.1 % |
| Thick ball 10 / 20 mm, pressure inside (Hill): gives way at (MPa) | 332.7 | 330.5 | -0.7 % |
| The same at 279 MPa: the outside moves (mm) | 0.006540 | 0.006584 | +0.7 % |
| Neo-Hookean block to 0.75, 1.5 and 2 times its length: force (N) | -102.8, 105.6, 175 | -102.7, 105.5, 174.8 | at most 0.1 % |
| Mooney-Rivlin block, the same | -109.6, 98.52, 157.5 | -109.6, 98.47, 157.4 | at most 0.1 % |
| Two loads with a curve each: what holds the part at the end (N) | 2 | 2 | 0.0 % |
| Steel on aluminium, pressed with 100 MPa through a smooth contact: how much shorter (mm) | 0.05354 | 0.05370 | +0.3 % |
| Two leaves of a spring that slide on each other: how far the tip goes down (mm) | 0.4688 | 0.4619 | -1.5 % |

The beam is 1.4 % off because the end face the moment turns cannot change its shape, which stiffens the beam next to it. A part
that nothing holds is refused with a sentence. Through the AI's tools: `sim_nonlinear_ai_check.py`.

### Known gaps

- **A strip one element thick rolled by a moment** is followed to about 70 degrees; then CalculiX finds no balance and the study says
  how far it came.
- **A face with a Moment, a Remote Force, a Remote constraint or a Pin does not change its own shape** (above). Where most of the face
  is held by something else too, or each face takes the whole moment, the moment is put on as forces that keep their direction: past
  about 10 degrees they push less than asked, and a note says so.
- **Hardening comes from the library's data**: one straight line to the tensile strength, at best. A real curve is typed as a table.
- **Not in the study**: lattices, 3D-printed bodies, Rigid Body and Bolt Connectors (errors in the pre-check), adaptive
  refinement, thermal loads. Nothing tears, creeps or cracks; no kinematic hardening: a part bent to and fro many times is not
  followed right.
- **A large permanent strain taken in few steps comes out a little small** (an error of about half the strain of one stride): on a bar
  stretched for good by 2.5 % the movement that stays was 1.5 % off with 4 steps, 1.0 % with 20 and 0.4 % with 80.
- **Of the strain only the size is kept** at every moment, with the plastic part: no components, no principal strains.
- **Contacts that open and slide** use Separation and Rough as Static Stress does; checked for a pressed and a sliding contact
  (above), not under large movements.

### Quasi-Static Event Simulation

(2026-12-23; research `docs/fission180/dev/research/fusion-event.md`; rules `simulation_motion_core.py`, the solve
`simulation_motion.py`, on top of Nonlinear Static Stress's.) Bodies that move and meet, slowly: nothing has mass here.

| # | Fusion behaviour | Fission 180 |
|---|---|---|
| Q1 | Prescribed Translation, Prescribed Rotation, with a curve | The same: X, Y, Z in mm (left out = free, 0 = held there) on faces, edges, corners or whole bodies; an angle about an axis, for rigid bodies only. The curve counts **steps** (step 1 runs from 0 to 1, up to 20). Without one: evenly over step 1, then it stays |
| Q2 | Number of Result Intervals | Results kept in every step (10); named "Step 1.5" |
| Q3 | Contacts, one friction for all | Every two bodies can meet, slide and part, whether they touch at the start or not: nothing has to be generated. Friction 0.1 for all; the Contact Manager gives one pair a friction of its own, glues it (Bonded, only where they touch at the start) or switches it off (No Contact) |
| Q4 | Rigid bodies | A rigid body moves and turns but does not bend. Two rigid bodies pass through each other |
| Q5 | - | Every body needs a constraint, or is glued to one that has it: refused before the solve, with its name |
| Q6 | - | **The largest force it takes** at every constraint, with its step: what it takes to push a part in and pull it out **(Fission 180)** |

**In CalculiX**: `*CONTACT PAIR, TYPE=NODE TO SURFACE` with `*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR`, its stiffness 5 times Young's
modulus over the size of the elements that touch; `*FRICTION` with a tenth of that before it slides. The finer side's nodes are kept out of the other side's
faces, never those of a rigid body, and a second line looks at the same contact the other way round. The faces of bodies that touch are kept apart (not shared, as in the other studies), so they can open.

Proof, `Fission180Tests/headless/sim_quasi_check.py`:

| Case | Formula | Fission 180 | Off |
|---|---|---|---|
| Block dragged under 1000 N, friction 0.3: the drag | 300 N | 300.05 N | +0.02 % |
| ... what the floor carries | 1000 N | 1000 N | 0.00 % |
| Rigid block dragged under 2000 N, friction 0.2: the drag | 400 N | 400 N | 0.00 % |
| Rigid pin bends a post by 2 mm: the force | 3 E I d / L^3 = 87.79 N | 88.72 N | +1.06 % |
| Bar turned by 90 degrees: where its end is | -40, 40 mm | -40, 40 mm | 0.00 % |
| Two halves (steel, aluminium) pressed together by 0.02 mm: the force | 5124.6 N | 5178.1 N | +1.04 % |
| ... contact pressure, on both | 51.25 MPa | 51.97 MPa | +1.42 % |
| Two halves glued, bent by 1 mm: the force | 62.5 N | 63.23 N | +1.16 % |
| Snap hook (20 mm, nose edges 0.5 mm) in and out: four forces | the beam as it stands bent, `calculix-contact.md` | | -2.2, -2.2, +2.3, +0.3 % |
| ... nose edges 0.4 mm; 0.3; undercut 0.6; 0.75 | | | at most 3.5; 4.5; 3.2; 5.3 % |
| Another hook (30 mm), forecast written down first | | | -2.0, -0.2, +2.6, +0.9 % |
| Shaft in its place in a ring 0.1 mm too small: pressure | Lame, 375 MPa | 359.2 MPa | -4.2 % |
| ... the ring's inside pulled round | 625 MPa | 634.5 MPa | +1.5 % |
| Ring pressed on a shaft: the push on the way in | Lame, friction | **not reliable, refused** | |

Through the AI's tools: `sim_quasi_ai_check.py`.

**A false balance is left out**: before contacts were looked at from both sides, a pin going back was lost by the solver, which then
settled with one mesh element squashed to 1 % of its volume (150 000 MPa in a post that was let go). Moments from the first one on
where an element has less than half its volume are no results: they are left out and the result says so
(`simulation_nonlinear_core.volumes_left`).

**Known gaps**: no speeds, no mass (Event Simulation); no Remote constraints and loads, Point Masses, Rigid Body and Bolt Connectors (refused, with what to do instead);
nothing cracks or wears; a hook that catches on a sharp edge can stop the solve, which then keeps what it reached.

### Event Simulation

(2026-12-23; research `docs/fission180/dev/research/fusion-event.md`; rules `simulation_event_core.py`, the
solve `simulation_event.py`, on top of the Quasi-Static one's.) The same bodies that move and meet, now with mass and speed.

| # | Fusion behaviour | Fission 180 |
|---|---|---|
| V1 | Total Event Duration, Number of Result Intervals | The same: 0.001 s and 20 at first (1 µs to 10 s) |
| V2 | Initial Linear Velocity, Initial Angular Velocity | The same, on whole bodies |
| V3 | Rayleigh damping, Alpha and Beta | The same, off at first. Beta is left out, with a note, where the solver's explicit way cannot take it |
| V4 | Results over time: Velocity, Acceleration, stress, strain | The same |
| V5 | Solved in Autodesk's cloud | On this computer: it can take many minutes |
| V6 | - | **Drop Test**: a height gives the speed, a stiff floor and gravity in one step **(Fission 180)** |
| V7 | - | **The highest force and when**, the force over the whole hit, and the energies as a check of the solve **(Fission 180)** |

Proof, `Fission180Tests/headless/sim_event_check.py`, through a study as a person makes it:

| Case | Formula | Fission 180 | Off |
|---|---|---|---|
| Body thrown up at 980.7 mm/s: how high; its acceleration | 49.033 mm; 9806.6 mm/s2 | 49.033; 9806.6 | 0.00 % |
| Block thrown and turned: its angle; its way | 1 rad; 10 mm | 0.99985; 10 | -0.02; 0.00 % |
| Load at once on a bar: its stretch after 2 L / c (twice the slow load's) | 0.09524 mm | 0.09324 mm | -2.1 % |
| ... after 4 L / c | 0 mm | 0.00236 mm | 2.5 % of the largest |
| ... the mean force on its hold; energy lost | 10000 N; 0 % | 9991.7 N; 0.4 % | -0.08 % |
| Bar flies against a wall at 5 m/s: the pressure while it touches, rho c v | 203.01 MPa | 203.03 MPa | +0.01 % |
| ... how long it touches, 2 L / c | 38.67 µs | 38.51 µs | -0.4 % |
| ... the push, 2 m v; how fast it comes back | 0.785 N s; 5000 mm/s | 0.77467; 4872 | -1.3; -2.6 % |
| Bar dropped upright from 1 m (Drop Test): speed; force while it touches | 4428.7 mm/s; 17981 N | 4428.7; 17996 | 0.00; +0.08 % |
| ... the push; energy lost | 0.6953 N s; 0 % | 0.68395; 1.6 % | -1.6 % |
| The same bar in library steel (E 200000, nu 0.3) through the AI's `drop_test`: how long it touches | 39.75 µs | 40.89 µs | +2.9 % |
| ... the push, 2 m v | 0.6997 N s | 0.7042 N s | +0.6 % |
| 1 kg lands on a beam | `fusion-event.md` part 7 | **open**: not solved after 900 s | |
| Ball bounces (Hertz); rigid block that spins; bar past its yield strength; block slides to rest; driven parts | `fusion-event.md` part 7 | **open** | |

Pressure and force are means over the middle of the touch, on one coarse mesh each. The very first peak of a hard, flat hit reads up to a third too high
(`dev/research/calculix-dynamics.md`); the AI's answers say so.

**Known gaps**: no parts that break (Fusion's element deletion), no material that is stronger when it is hit fast, no air. No Remote constraints and loads,
Point Masses, Rigid Body and Bolt Connectors, as in the Quasi-Static study. How long an event has to be is not worked out beforehand (when the first hit
comes is, and moments are written often there): the result says when a held rigid
body is still pushed on at its end.

### In the window

- **Nonlinear Static Stress**: steps and load curve in Study Settings (`simulation_steps_settings.py`), a curve on a load, the behaviour
  of a material under Study Materials; in the results the slider of the moments, true size, **Step Curve** (`simulation_steps_ui.py`:
  the result at clicked points, or the force of a constraint) and the list of moments in Results Details and the report.
- **The event studies** (`simulation_motion_ui.py`): CONSTRAINTS > Rigid Bodies, Prescribed Translation, Prescribed Rotation; LOADS > Initial
  Linear Velocity, Initial Angular Velocity (Event Simulation only). A rigid body lights up whole and the dialog says it is held
  whole. Automatic Contacts opens **Global Contacts** (one friction), the Contact Manager lists the pairs. What a study has no use
  for is greyed with its reason.
- **Event Simulation** (`simulation_event_ui.py`): LOADS > **Drop Test (Fission 180)**: height, floor (a new plate or a clicked body) and
  length of the event; it says how fast the parts hit. Velocity and Acceleration in the legend, in m/s and g (ft/s in an inch
  design); Step Curve over the time draws the force of a hit at every time it was kept, and the energies.

GUI scenarios: `simres_nonlinear.py`, `simres_quasi_static.py`, `simres_event.py`.

### For an AI

`create_study` type nonlinear_static, `study_settings` steps and load_curve, `set_study_material` behaviour, `add_load` /
`add_constraint` / `edit_study_item` curve (one undo step each). `study_results` answers every moment, followed_to, yields_at and
the results at `time` (0 to 1 of the way); `study_probe` a place's results at every moment; `show_study_results` time. Asked for a strain
component they say that only the equivalent one is kept. `plan_approach` names the study when a question is about large bending,
yielding or rubber, and Static Stress's own answers point to it. The types offered follow `simulation_core.STUDY_TYPES`
(`fission180/ai/study_kinds.py`).

`create_study` type quasi_static: `add_constraint` prescribed_translation / prescribed_rotation with a curve in steps, `set_study_material` behaviour
`{model: rigid}`, `study_settings` friction, step_intervals and contacts (separation with its friction, bonded, no_contact; contact_type is refused).
`study_results` time counts steps; forces has every constraint's force over the moments, the largest and when. What is specific to them is in `ai/actions/simulate_steps.py`, by `nl.stepped`, for the event studies too.

`drop_test` (height, direction, floor, event_duration) sets a whole drop up in one undo step, with the study when there is none. By hand: `create_study` type
event, `add_load` linear_velocity / angular_velocity, `study_settings` event_duration, event_intervals, event_damping and friction. `study_results` answers forces
(over the time, the highest and when), contact (when a rigid, fixed body is touched and for how long), the energies in mJ, velocity and acceleration. `plan_approach` says when Static Stress with a braking load is enough
and how to keep the solve short. Through the AI's tools: `sim_event_ai_check.py`.

## A study solved for every configuration

(track/together, 2026-12-23; spec `docs/fission180/dev/briefs/track-together.md`, part 1. Fusion has no such command:
**(Fission 180)** throughout.) SOLVE > Solve Configurations, the AI tool `solve_configurations`;
`simulation_configurations_core.py` (which is the worst, the answer in words, the CSV), `simulation_configurations.py`
(the solves), `simulation_configurations_ui.py` (the window).

- Every ticked configuration is made in a **hidden copy** of the design (`configurations.Variants`) and solved there by
  the ordinary `simulation.Job`, one after the other. The design keeps its active configuration, whatever happens, and
  has nothing to undo. Progress over all of them; Cancel and Esc stop at any moment; what is finished is kept.
- One table: mass, and by the study's type safety factor, largest stress and movement (Thermal Stress: the hottest
  too); lowest frequency; load factor; hottest and coldest. With load cases: the worst of them, named.
- **What is asked** of the part (safety factor or load factor 3 at first, a frequency, a highest temperature) is kept
  with the study. The answer names those that reach it, and the lightest of those. A result that is not to be
  trusted (forces that do not balance, a part that moves far) never counts as good enough.
- A configuration that cannot be built or solved keeps its row and says why.
- The table is saved in the design (`Fission180SimConfigurations` on the study). **Out of date is found out, not
  guessed**: the copy is switched to the row again and the study's fingerprint compared; nothing is solved for that.
- Greyed, with the reason, in a design without configurations.

| Case (a row each, the study's default mesh) | Formula | Fission 180 | Off |
|---|---|---|---|
| Cantilever 100 x 10 mm, 100 N, 10, 20 and 5 mm deep: movement (mm, Timoshenko) | 0.2016, 0.02578, 1.603 | 0.1994, 0.0257, 1.585 | -1.1, -0.3, -1.2 % |
| its largest stress (MPa, 6 F L / b h2) | 60, 15, 240 | 58.7, 15.0, 226.9 | -2.2, +0.1, -5.4 % |
| Clamped bar 200 x 20 mm, 10, 5 and 40 mm deep: lowest frequency (Hz) | 203.2, 101.6, 406.4 | 204.5, 102.3, 408.8 | +0.6, +0.7, +0.6 % |
| Euler's column 200 x 10 mm, 5, 8 and 10 mm deep, 1000 N: load factor | 1.285, 5.264, 10.28 | 1.290, 5.281, 10.31 | +0.4, +0.3, +0.3 % |
| 5 W along a bar of 50, 100 and 200 mm: the hot end (°C) | 70, 120, 220 | 70, 120, 220 | 0.0 % |
| A free bar, 80 °C warmer, 100 mm, 200 mm, 100 mm of aluminium (mm) | 0.0970, 0.1925, 0.1866 | 0.0970, 0.1925, 0.1866 | 0.0 % |

Each row of the first one is also the same, to 0.05 %, as a design built afresh with that row's value and solved by
itself. Checks: `Fission180Tests/headless/sim_configurations_check.py` (run by `unit/test_sim_configurations_freecad.py`),
window: `sim_configurations.py`.

**Left out**: pictures of the results per row (Show makes a row the active one and solves it as usual), several studies at
once, two rows at a time, working on the design while it solves (the window is in front).

## Benchmarks

(builder sim-core.) `Fission180Tests/headless/sim_benchmarks.py`, run by
`tools/fission180/run_tests.sh --only sim` (and `--only base`): every case through the same engine
as the workspace and the AI tools, in real FreeCAD 1.1.4 with Gmsh 4.15 and CalculiX 2.23, at
the study's default mesh and at a finer one, against the hand calculation, with CalculiX on one
thread (so the times compare between runs; a solve uses all cores but one otherwise). Steel is
FreeCAD's Steel-Generic (E = 200 GPa, nu = 0.3, 7900 kg/m3); every hand calculation reads E,
nu and the density from the study material, so the formulas and the solve use the same values.
The evidence outline 0.8 asks for; acceptance of outline 7.18 ("golden studies match hand
calculations within a few percent").

Run of 2026-10-26 (report `sim-benchmarks.json` in the output folder, from `--only base`):
50 accuracy checks and 88 engine checks, all PASS; the whole run takes about two minutes.

| Case | Check | Hand calculation | Default mesh: Fission 180 (error) | Finer mesh: Fission 180 (error) | Tolerance | Nodes (default / finer) | Seconds (default / finer) | Result |
|---|---|---|---|---|---|---|---|---|
| **cantilever**: Cantilever 100 x 10 x 10 mm, steel, 100 N at the tip | tip deflection (mm) | 0.2 | 0.1995 (0.27 %) | 0.2005 (0.25 %) | 3 % | 459 / 3953 | 0.71 / 1.41 | PASS |
|  | bending stress / (M c / I), top face 20-80 mm | 1 | 1 (0.01 %) | 1 (0.01 %) | 3 % | 459 / 3953 | 0.71 / 1.41 | PASS |
|  | reaction at the fixed end (N) | 100 | 100 (0.00 %) | 100 (0.00 %) | 1 % | 459 / 3953 | 0.71 / 1.41 | PASS |
| **plate_hole**: Plate 200 x 100 x 5 mm with a 20 mm hole, 10 MPa tension both ends, Remove rigid body modes | max 1st principal stress at the hole (MPa), Kt 2.506 on the net section | 31.33 | 32.04 (2.26 %) | 31.99 (2.12 %) | 5 % | 7174 / 30674 | 3.16 / 18.73 | PASS |
| **thick_cylinder**: Thick ring, inner 20 / outer 40 mm, 10 MPa inside; quarter model on Frictionless planes | hoop stress at the bore (MPa), Lame | 16.67 | 16.65 (0.10 %) | 16.67 (0.00 %) | 3 % | 800 / 7949 | 0.58 / 3.63 | PASS |
|  | bore growth (mm), Lame plane strain | 0.001907 | 0.00191 (0.18 %) | 0.001907 (0.03 %) | 3 % | 800 / 7949 | 0.58 / 3.63 | PASS |
| **symmetry_half**: Half cantilever on a Frictionless symmetry plane against the full model | half model tip deflection = full model's (mm) | 0.1995 | 0.1995 (0.02 %) | 0.2005 (0.02 %) | 2 % | 441 / 2541 | 0.27 / 0.78 | PASS |
|  | half model max von Mises = full model's (MPa) | 59.08 | 59.2 (0.20 %) | 59.91 (1.10 %) | 4 % | 441 / 2541 | 0.27 / 0.78 | PASS |
| **bonded_bars**: Steel and aluminium bars glued end to end (one 0.05 mm apart), 10 kN pull | end of the bars moves (mm), two springs in series | 0.0965 | 0.09625 (0.26 %) | 0.09631 (0.20 %) | 3 % | 459 / 4377 | 0.4 / 1.54 | PASS |
|  | stress in both bars (MPa) = F / A | 100 | 100 (0.00 %) | 100 (0.00 %) | 3 % | 459 / 4377 | 0.4 / 1.54 | PASS |
|  | the two bodies are glued (one contact found) | 1 | 1 (0.00 %) | 1 (0.00 %) | 0 % | 459 / 4377 | 0.4 / 1.54 | PASS |
| **torsion**: Round shaft 20 mm x 100 mm twisted by 10 N m at its end (a Moment) | von Mises on the surface, 30-70 mm (MPa) = sqrt(3) T r / J | 11.03 | 11.18 (1.39 %) | 11.04 (0.15 %) | 3 % | 488 / 4446 | 0.27 / 1.6 | PASS |
|  | rim turns (mm) = T L r / (G J) | 0.008276 | 0.008374 (1.18 %) | 0.008277 (0.01 %) | 3 % | 488 / 4446 | 0.27 / 1.6 | PASS |
| **hanging_bar**: Steel bar 20 x 20 x 200 mm hanging from its top, gravity only | stress at the top (MPa) = rho g L | 0.01549 | 0.01545 (0.28 %) | 0.01547 (0.17 %) | 3 % | 457 / 2385 | 0.28 / 0.81 | PASS |
|  | the bottom drops (mm) = rho g L^2 / 2E | 7.75e-06 | 7.76e-06 (0.14 %) | 7.76e-06 (0.14 %) | 3 % | 457 / 2385 | 0.28 / 0.81 | PASS |
|  | the hold carries the weight (N) = rho g V | 6.198 | 6.198 (0.00 %; 6.149 before QA's reaction fix) | 6.198 (0.00 %; 6.171 before) | 1 % | 457 / 2385 | 0.28 / 0.81 | PASS |
| **remote_force**: Cantilever with 100 N acting 50 mm beyond its tip (a Remote Force) | tip deflection (mm) = F L^3 / 3EI + F a L^2 / 2EI | 0.35 | 0.3477 (0.67 %) | 0.3491 (0.24 %) | 3 % | 459 / 3953 | 0.24 / 1.46 | PASS |
|  | reaction (N) | 100 | 100 (0.00 %) | 100 (0.00 %) | 1 % | 459 / 3953 | 0.24 / 1.46 | PASS |
| **prescribed**: Cantilever whose tip is pushed down 0.2 mm (a Prescribed Displacement) | force it takes (N) = 3 E I d / L^3 | 100 | 100.6 (0.56 %) | 100 (0.04 %) | 3 % | 459 / 3953 | 0.31 / 1.24 | PASS |
|  | the tip moved 0.2 mm | 0.2 | 0.2006 (0.28 %) | 0.2006 (0.28 %) | 1 % | 459 / 3953 | 0.31 / 1.24 | PASS |
| **pinned_beam**: Beam 420 x 20 x 10 mm on two pins 400 mm apart, 1 N/mm on top | middle of the span drops (mm), bending + shear | 0.2508 | 0.2495 (0.51 %) | 0.2504 (0.18 %) | 3 % | 701 / 2254 | 0.33 / 0.8 | PASS |
|  | the pins carry the load (N) | 420 | 420 (0.00 %) | 420 (0.00 %) | 1 % | 701 / 2254 | 0.33 / 0.8 | PASS |
| **bearing_lug**: Lug fixed at its foot, 1 kN bearing load in its 10 mm hole | the foot holds the load (N, along it) | 1000 | 1000 (0.00 %) | 1000 (0.00 %) | 1 % | 1535 / 9563 | 0.49 / 4.39 | PASS |
|  | nothing sideways (N) | 0 | 3.11e-12 (0.00 %) | 0.05364 (0.05 %) | 1 % | 1535 / 9563 | 0.49 / 4.39 | PASS |
| **hollow_sphere**: Hollow steel ball, outer 40 / inner 36 mm, 10 MPa inside, held by nothing (Remove rigid body modes) | hoop stress at the bore (MPa), Lame for a sphere | 45.35 | 45.74 (0.86 %) | 45.41 (0.12 %) | 3 % | 1881 / 10130 | 0.79 / 4.34 | PASS |

| Engine check | What is checked | Checks | Result |
|---|---|---|---|
| cancel at every stage | cancelled, temporary folder gone, last results and objects kept, before each of: model, model's second turn, mesh, input, input's second turn, solve, results, results' second turn, results' last turn | 27 | PASS |
| a failed solve keeps the last results | refused: nothing holds it; results kept; now out of date; back in date; not held enough: a sentence; results still kept | 6 | PASS |
| Generate Mesh | mesh statistics; results kept next to the new mesh; the newest mesh is shown; mesh summary not stale; mesh summary stale after a mesh setting; a solve replaces the Generate Mesh run; nothing left needing a recompute after the solve | 7 | PASS |
| save and reopen | file size: 910 kB with results, 12 kB without (3953 nodes); reopened: results back; reopened: same summary, not out of date; reopened: items and picks; without results: the numbers stay; without results: not out of date (keeping them changes nothing); without results: solve again to see them; solved again after reopening | 8 | PASS |
| a body in a moved component | same bend as unmoved; the tip is where the component put it; reaction 100 N | 3 | PASS |
| two components' bodies with the same name | both named Body1, two rows: Body1 (Bracket), Body1 (Plate); each row is its own body (bends 0.2 mm, as one cantilever) | 2 | PASS |
| a body whose middle is a hole, glued to another | each piece of the model belongs to its own plate; each plate keeps its material in the results | 2 | PASS |
| a design saved while it solves | a running job's run is not taken for left over; reopened: the half-made run is in the file; the next solve removes it and solves | 3 | PASS |
| undo steps opened while it solves | solved; every step undone: the results stay (9 turns) | 2 | PASS |
| a study material that is gone | the body's own material is used, and the pre-check warns | 1 | PASS |
| a thin plate at a fine mesh | solved; the tip bends between plate and beam theory (2.696 .. 2.963 mm): 2.843 mm | 2 | PASS |
| a thin tube at the default mesh | solved; a note: the elements were made smaller; a note: stretched elements across the wall | 3 | PASS |
| a change while it solves | solved; out of date: the load changed while it solved; solved again: up to date | 3 | PASS |
| a deleted body | a load on a body the study leaves out: refused, naming both; the pre-check names the load that lost its face; the solve refuses with that sentence | 3 | PASS |
| a solve is no undo step | the undo list did not grow with the solve; no undo step left open; undo takes the setup back; redo brings it back with its results | 4 | PASS |
| Netgen when Gmsh fails | solved with Netgen; a note says so; Netgen's mesh bends the same (3 %) | 3 | PASS |
| adaptive mesh refinement | several solves; each solve on a finer mesh; the peak stress ends nearer Kt: first 8.0 % off, last 4.1 % (within 5 %); a note says so | 4 | PASS |
| contacts and loose bodies | 0.05 mm apart is glued, 0.55 mm is not; C would fly away: an error naming it; A and D overlap: a warning; B moved 1 mm away: no longer glued; moved back: glued again; B made shorter, 1 mm off A: not glued | 5 | PASS |

How to read it: "Default" is the study's default mesh (10 % of the model size) except where the
case says otherwise; "finer" is the size in the case's own row. Stresses are read away from a
fixed constraint's edge where the formula is for the material inside (beam theory, torsion),
and at the peak where the formula is for the peak (Kt at the hole, Lame at the bore).

### QA's own hand calculations (sim-engine-qa)

The engine's QA wrote its own cases, independent of the builder's: every formula with its
source next to it in `Fission180Tests/headless/sim_accuracy_qa.py` (run by `run_tests.sh --only
sim` after the builder's benchmarks), at the default and a finer mesh, a few through the AI
tools (their answers only), and engine checks for numbers that would be wrong without a word.
Run of 2026-10-27 (`sim-accuracy-qa.json`): 205 checks (162 accuracy rows, 43 engine checks), 0 failed. A row marked "warned" is outside its
tolerance at the default mesh and the solve says why (a thin wall met by large elements); the
finer mesh is within it. Steel is Steel-Generic, aluminium Aluminum-Generic (E read from the
study material).

| Case | Check | Hand calculation | Default mesh: Fission 180 (error) | Finer mesh: Fission 180 (error) | Tolerance | Result |
|---|---|---|---|---|---|---|
| **ss_beam_centre**: Simply supported beam 200 x 10 x 20 mm (pin and roller lines under its ends), 1 kN on a line across the top at mid span (a force on an edge) | mid-span deflection (mm) = P L^3 / 48EI + P L / 4kGA | 0.1288 | 0.1289 (0.074 %) | 0.1298 (0.754 %) | 3 % | PASS |
|  | bottom bending stress / (M c / I), x 30-70 and 130-170 mm (M = P x / 2) | 1 | 1.002 (0.205 %) | 0.9999 (0.009 %) | 3 % | PASS |
|  | pin line carries half (N, z) | 500 | 500 (0 %) | 500 (0 %) | 0.5 % | PASS |
|  | roller line carries half (N, z) | 500 | 500 (0 %) | 500 (0 %) | 0.5 % | PASS |
| **ss_beam_pressure**: Simply supported beam 200 x 10 x 20 mm under 0.5 MPa on its top (5 N/mm) | mid-span deflection (mm) = 5wL^4/384EI + wL^2/8kGA | 0.08004 | 0.08045 (0.519 %) | 0.08121 (1.469 %) | 3 % | PASS |
|  | bottom bending stress / (M c / I), x 30-70 and 130-170 mm (M = w x (L - x) / 2) | 1 | 1.002 (0.192 %) | 1.003 (0.336 %) | 3 % | PASS |
|  | the supports carry the load (N) = q b L | 1000 | 1000 (0 %) | 1000 (0 %) | 0.5 % | PASS |
| **symmetry_beam**: Half of the centre-loaded beam on a Frictionless symmetry plane at mid span against the full beam (the line load on the plane's top edge, halved) | half model's mid-span deflection = the full model's (mm) | 0.1289 | 0.1294 (0.375 %) | 0.13 (0.147 %) | 1 % | PASS |
|  | half model's bending stress ratio = the full model's (x 30-70 mm) | 1.002 | 1.001 (0.171 %) | 0.9998 (0.027 %) | 1 % | PASS |
|  | half model's support carries half the load (N) = full model's pin line | 500 | 500 (0 %) | 500 (0 %) | 0.5 % | PASS |
| **cantilever_edge_vertex**: Cantilever 100 x 10 x 10 mm loaded on an edge (100 N), on two corners (shared, then per corner) | edge load: tip deflection (mm) = FL^3/3EI + FL/kGA | 0.2015 | 0.1989 (1.324 %) | 0.1999 (0.812 %) | 3 % | PASS |
|  | edge load: the fixed end holds 100 N | 100 | 100 (0 %) | 100 (0 %) | 0.5 % | PASS |
|  | two corners sharing 100 N: tip deflection (mm) | 0.2015 | 0.1989 (1.324 %) | 0.1999 (0.815 %) | 3 % | PASS |
|  | two corners sharing 100 N: the fixed end holds 100 N | 100 | 100 (0 %) | 100 (0 %) | 0.5 % | PASS |
|  | 100 N per corner (Force Per Entity): the fixed end holds 200 N | 200 | 200 (0 %) | 200 (0 %) | 0.5 % | PASS |
|  | 100 N per corner: tip deflection twice the shared one (mm) | 0.4031 | 0.3977 (1.324 %) | 0.3998 (0.814 %) | 3 % | PASS |
| **stepped_bar**: Stepped bar pulled by 5 kN: steel 20 x 20 x 100 mm glued to aluminium 10 x 10 x 100 mm | the end moves (mm) = F L1/E1A1 + F L2/E2A2 | 0.07768 | 0.07769 (0.017 %) | 0.07798 (0.389 %) | 2 % | PASS |
|  | steel bar stress (MPa) = F / A1, x 30-70 mm | 12.5 | 12.5 (0.004 %) | 12.5 (0.006 %) | 2 % | PASS |
|  | aluminium bar stress (MPa) = F / A2, x 130-170 mm | 50 | 49.99 (0.013 %) | 50 (0.001 %) | 2 % | PASS |
|  | materials not swapped: end movement far from the swapped value 0.04286 mm | 1 | 1 (0 %) | 1 (0 %) | 0 % | PASS |
|  | per-body rows name each body's material (steel part) | Steel-Generic | Steel-Generic (0 %) | Steel-Generic (0 %) | 0 % | PASS |
|  | per-body rows name each body's material (aluminium part) | Aluminum-Generic | Aluminum-Generic (0 %) | Aluminum-Generic (0 %) | 0 % | PASS |
|  | the hold takes the pull (N) | 5000 | 5000 (0 %) | 5000 (0 %) | 0.5 % | PASS |
| **clamped_plate**: Circular plate, radius 50 mm, 2.5 mm thick, clamped at its rim, 0.1 MPa on top | centre deflection (mm) = q a^4 / 64D + q a^2 / 4 kappa G t | 0.03451 | 0.03089 (10.52 %) warned | 0.03422 (0.853 %) | 5 % | PASS (default: warned) |
|  | bottom bending stress / plate theory, r < 0.4 a | 1 | 0.9382 (6.182 %) warned | 0.9959 (0.414 %) | 5 % | PASS (default: warned) |
|  | the rim holds the load (N) = q pi a^2 | 785.4 | 785.4 (0.006 %) | 785.4 (0 %) | 0.5 % | PASS |
| **tube_torsion**: Tube 30 / 24 mm across, 150 mm long, held at one end, twisted by 50 N m (a Moment, N mm) | von Mises on the outer surface (MPa) = sqrt(3) T r / J | 27.67 | 25.92 (6.319 %) warned | 27.67 (0.004 %) | 3 % | PASS (default: warned) |
|  | the free end's rim turns (mm) = T L r / (G J) | 0.03115 | 0.03027 (2.819 %) | 0.03115 (0.004 %) | 3 % | PASS |
|  | the held end takes no force (N): a moment only | 0 | 0.0001046 (0 %) | 3.13e-05 (0 %) | 0.5 % | PASS |
| **gravity_bracket**: Steel L bracket held at its wall face with an aluminium block glued on it, gravity alone | the wall holds the weight (N, z) = g sum(rho V) | 2.226 | 2.226 (0 %) | 2.226 (0 %) | 0.2 % | PASS |
|  | nothing sideways (N) | 0 | 8.748e-08 (0 %) | 1.885e-07 (0 %) | 0.2 % | PASS |
|  | the arm's tip goes down, not up (sign of its z movement) | -1 | -1 (0 %) | -1 (0 %) | 0 % | PASS |
| **gravity_sideways**: The same bracket with gravity along -Y: the wall holds the weight along +Y | the weight = Inspect's mass 0.216144 kg x 9.80665 m/s2 (N) | 2.12 | 2.12 (0 %) | 2.12 (0 %) | 0.2 % | PASS |
|  | the wall holds the weight along +Y (N) | 2.12 | 2.12 (0 %) | 2.12 (0 %) | 0.2 % | PASS |
|  | nothing along Z (N) | 0 | 8.347e-10 (0 %) | 5.418e-09 (0 %) | 0.2 % | PASS |
| **shaft_bearing**: Shaft 20 mm across, 120 mm long, held at one end, 500 N bearing load on its last 20 mm | free end deflection (mm), distributed load on the journal | 0.1631 | 0.1599 (1.967 %) | 0.1613 (1.128 %) | 3 % | PASS |
|  | the held end takes the load (N, z) | 500 | 500 (0 %) | 500 (0 %) | 0.5 % | PASS |
|  | nothing sideways (N) | 0 | 0.000316 (0 %) | 0.08346 (0.083 %) | 0.5 % | PASS |
| **pinned_link**: Link 100 x 20 x 5 mm with two 8 mm holes 80 mm apart: one on a Pin (tangential held too), a 2 kN bearing load pulling the other along the link | stress in the middle (MPa) = F / (w t) | 20 | 20 (0.019 %) | 20 (0.005 %) | 2 % | PASS |
|  | x 30..70 mm stretches (mm) = F 40 / (E w t) | 0.004 | 0.004003 (0.069 %) | 0.003991 (0.227 %) | 3 % | PASS |
|  | the pin takes the pull (N, -x) | -2000 | -2000 (0 %) | -2000 (0 %) | 0.5 % | PASS |
|  | nothing across (N) | 0 | 1.292e-05 (0 %) | 4.721e-06 (0 %) | 0.5 % | PASS |
| **inch_cantilever**: Cantilever 1 x 1 x 12 in, 100 lbf at its end (an inch-sized part; numbers in mm, N, MPa) | tip deflection (mm) = 25.4 x F L^3 / 3EI [in] | 0.6052 | 0.6023 (0.481 %) | 0.6054 (0.023 %) | 3 % | PASS |
|  | top stress / (0.00689 x M c / I [psi]), 20-80 % of the length (24.82 MPa at mid) | 1 | 1 (0.004 %) | 1 (0.001 %) | 3 % | PASS |
|  | reaction (N) = 100 lbf | 444.8 | 444.8 (0 %) | 444.8 (0 %) | 0.5 % | PASS |
| **scale_1000mm**: The 100 mm cantilever made 10 times bigger (1000 x 100 x 100 mm, 10 kN): the same stress, 10 times the deflection | tip deflection (mm) = F L^3 / 3EI | 2 | 1.995 (0.256 %) | 2.005 (0.245 %) | 3 % | PASS |
|  | bending stress / (M c / I), top face 20-80 % | 1 | 0.9996 (0.039 %) | 1 (0.001 %) | 3 % | PASS |
|  | reaction (N) | 1e+04 | 1e+04 (0 %) | 1e+04 (0 %) | 0.5 % | PASS |
| **scale_1mm**: The 100 mm cantilever made 100 times smaller (1 x 0.1 x 0.1 mm, 0.01 N): the same stress, a hundredth of the deflection | tip deflection (mm) = F L^3 / 3EI | 0.002 | 0.001995 (0.254 %) | 0.002002 (0.101 %) | 3 % | PASS |
|  | bending stress / (M c / I), top face 20-80 % | 1 | 0.9997 (0.028 %) | 0.9991 (0.091 %) | 3 % | PASS |
|  | reaction (N) | 0.01 | 0.01 (0 %) | 0.01 (0 %) | 0.5 % | PASS |
| **safety_basis**: Bar 20 x 20 x 100 mm, 100 MPa in tension and in compression: safety factor on yield (207 MPa / von Mises) and on ultimate (345 MPa / largest principal stress) | pulled 100 MPa, yield basis: lowest safety factor = 207 / 100 | 2.07 | 2.07 (0.001 %) | 2.07 (0.001 %) | 1 % | PASS |
|  | pulled 100 MPa, ultimate basis: lowest safety factor = 345 / 100 | 3.45 | 3.45 (0.001 %) | 3.45 (0.001 %) | 1 % | PASS |
|  | pushed 100 MPa, yield basis: lowest safety factor = 207 / 100 | 2.07 | 2.07 (0.001 %) | 2.07 (0.001 %) | 1 % | PASS |
|  | pushed 100 MPa, ultimate basis: lowest safety factor = 345 / 100 | 3.45 | 3.45 (0.001 %) | 3.45 (0.001 %) | 1 % | PASS |
| **shared_vs_per_entity**: Simply supported beam, 1 kN on two top faces of 60 and 140 mm: shared by area, then per face (Force Per Entity) | shared: the pin line takes 500 N | 500 | 500 (0 %) | 500 (0 %) | 0.5 % | PASS |
|  | shared: deflection at x = 60 mm = an even load's (mm) | 0.06513 | 0.06558 (0.681 %) | 0.06632 (1.826 %) | 3 % | PASS |
|  | per face: the pin line takes 1200 N | 1200 | 1200 (0 %) | 1200 (0 %) | 0.5 % | PASS |
|  | per face: the roller line takes 800 N | 800 | 800 (0 %) | 800 (0 %) | 0.5 % | PASS |
| **directions**: Which way things push: pressure into the face, a normal force into the face, Flip, a negative pressure, a moment about the face's normal (right-hand rule), gravity | pressure pushes into the face: the tip goes down | -1 | -1 (0 %) | -1 (0 %) | 0 % | PASS |
|  | a negative pressure pulls: the tip goes up | 1 | 1 (0 %) | 1 (0 %) | 0 % | PASS |
|  | Flip on a pressure pulls: the tip goes up | 1 | 1 (0 %) | 1 (0 %) | 0 % | PASS |
|  | a normal force on the top face pushes into it: down | -1 | -1 (0 %) | -1 (0 %) | 0 % | PASS |
|  | a normal force on the end face pushes into it (mm): shortens by F L / E A | -0.005 | -0.004979 (0.417 %) | -0.004982 (0.355 %) | 3 % | PASS |
|  | Flip on a force along -Z: the tip goes up | 1 | 1 (0 %) | 1 (0 %) | 0 % | PASS |
|  | a moment about the end face's normal (+X) turns the top edge to -Y | -1 | -1 (0 %) | -1 (0 %) | 0 % | PASS |
|  | gravity along -Z: the tip goes down | -1 | -1 (0 %) | -1 (0 %) | 0 % | PASS |
| **moved_component**: The cantilever inside a component moved by (120, -40, 35) mm and turned 37 degrees about (1, 1, 0.3): the same numbers as unmoved | largest displacement = unmoved (mm) | 0.09977 | 0.0997 (0.075 %) | 0.1002 (0.049 %) | 1 % | PASS |
|  | unmoved: top stress along the part / (-F/A + M c / I), x 20-80 mm | 1 | 0.9994 (0.057 %) | 1 (0.001 %) | 3 % | PASS |
|  | moved and turned: top stress along the part / (-F/A + M c / I), x 20-80 mm | 1 | 1 (0 %) | 0.9999 (0.01 %) | 3 % | PASS |
|  | reaction = unmoved (N) | 111.8 | 111.8 (0 %) | 111.8 (0 %) | 0.2 % | PASS |
|  | reaction turned with the part (N off (100, 0, 50) in its axes) | 0 | 6.782e-05 (0 %) | 6.586e-06 (0 %) | 0.5 % | PASS |

Finer mesh nearer the hand calculation (every check off by more than 1 % at the default):

| Case | Check | Error default -> finer | Result |
|---|---|---|---|
| cantilever_edge_vertex | edge load: tip deflection (mm) = FL^3/3EI + FL/kGA | 1.324 % -> 0.812 % | PASS |
| cantilever_edge_vertex | two corners sharing 100 N: tip deflection (mm) | 1.324 % -> 0.815 % | PASS |
| cantilever_edge_vertex | 100 N per corner: tip deflection twice the shared one (mm) | 1.324 % -> 0.814 % | PASS |
| clamped_plate | centre deflection (mm) = q a^4 / 64D + q a^2 / 4 kappa G t | 10.52 % -> 0.853 % | PASS |
| clamped_plate | bottom bending stress / plate theory, r < 0.4 a | 6.182 % -> 0.414 % | PASS |
| tube_torsion | von Mises on the outer surface (MPa) = sqrt(3) T r / J | 6.319 % -> 0.004 % | PASS |
| tube_torsion | the free end's rim turns (mm) = T L r / (G J) | 2.819 % -> 0.004 % | PASS |
| shaft_bearing | free end deflection (mm), distributed load on the journal | 1.967 % -> 1.128 % | PASS |

Through the AI tools (study_results' answers only):

| Case | Check | Hand calculation | Fission 180 (error) | Tolerance | Result |
|---|---|---|---|---|---|
| ai_cantilever | tip deflection (mm) = F L^3 / 3EI | 0.2 | 0.1995 (0.27 %) | 3 % | PASS |
| ai_cantilever | reaction (N) | 100 | 100 (0 %) | 0.5 % | PASS |
| ai_cantilever | lowest safety factor = yield / largest von Mises | 3.504 | 3.504 (0 %) | 0.5 % | PASS |
| ai_cantilever | units named mm, N, MPa | 1 | 1 (0 %) | 0 % | PASS |
| ai_pressure_gravity | 1 MPa on top: tip deflection (mm) = wL^4/8EI + wL^2/2kGA | 0.7577 | 0.747 (1.402 %) | 3 % | PASS |
| ai_pressure_gravity | 1 MPa on 1000 mm2: reaction (N) = 1000 | 1000 | 1000 (0 %) | 0.5 % | PASS |
| ai_pressure_gravity | gravity: reaction (N) = rho V g | 0.7747 | 0.7747 (0 %) | 0.2 % | PASS |
| ai_moment_units | 10000 N mm: the rim turns (mm) = T L r / GJ | 0.008276 | 0.008277 (0.013 %) | 3 % | PASS |
| ai_out_of_date | in date right after the solve | 0 | 0 (0 %) | 0 % | PASS |
| ai_out_of_date | OUT OF DATE after the box grew to 120 mm | 1 | 1 (0 %) | 0 % | PASS |

| Engine check | What is checked | Checks | Result |
|---|---|---|---|
| picks follow their faces through edits | as made: the end (x = 100) bends 0.1998 mm (beam theory 0.2; 2394 nodes); made 140 mm long: the end (x = 140) bends 0.5472 mm (beam theory 0.5488; 1238 nodes); with a slot through its middle: the end (x = 140) bends 0.593 mm (beam theory 0.5883; 1410 nodes); then 120 mm long again: the end (x = 120) bends 0.3689 mm (beam theory 0.3659; 1932 nodes); with the end's top edge rounded: the end (x = 120) bends 0.3689 mm (beam theory 0.3659; 2442 nodes) | 5 | PASS |
| materials stay with their bodies in any order | stretch 0.013379 mm = sum of F L / E A (0.013429); each body's row names its own material | 2 | PASS |
| a thin wall at the default mesh is not silently wrong | default mesh: centre deflection 0.03089 mm vs plate theory 0.03451 (10.5 % off); warned: True; a solid cantilever at the default mesh: no thin-wall note | 2 | PASS |
| reactions add up to the loads | reaction (0.0, -30.0, 194.1196) + applied (0.0, 30.0, -194.1196) = (2e-05, -0.0, -1e-05) (N) | 1 | PASS |
| a force's picks | shared over a face and a corner: refused; shared over a face and an edge: refused; along the normal on an edge: refused; per entity on a face and a corner: the hold takes 2 x 100 N (200); per entity on a plate's top that a glued block splits, and the block's roof: the hold takes 2 x 1000 N (2000) | 5 | PASS |
| reactions of two holds that share an edge, linear elements | Wall + Foot + loads = (-2e-06, 0.0, 0.0) N (loads (0.0, 30.0, -2.1196)) | 1 | PASS |
| reactions on sliding planes | Cut X holds (-2000.1, -0.01458, -4.5955e-13) N (statics (-2000, 0, 0)); Cut Y holds (-0.01458, -2000.1, -1.7967e-13) N (statics (0, -2000, 0)); Ends holds (0.23459, 0.23459, -2.5275e-05) N (statics (0, 0, 0)) | 3 | PASS |
| the bodies of a study of the whole design | eye off: the same bodies; eye off: not out of date; a new body is in the study; a new body hidden is still in it; a body a Combine used up is not | 5 | PASS |
| nothing asks for a recompute after a solve | after the solve; after Keep results in the file off and on; after a study material; after a load changed; those changes leave the results out of date | 5 | PASS |
| along the normal of a curved face | force along a round face's normal: refused; moment along a round face's normal: refused; a force along a vector on it: taken | 3 | PASS |
| out of date after a change that keeps the size | solved: in date; the hole moved from x 30 to 60: out of date; the bar solved: in date; the bar turned a quarter about its axis: out of date | 4 | PASS |
| bodies that touch only along an edge or at a corner | touching along an edge: warned; touching at a corner: warned; a cube on a cube's face: no such warning; a pin in its hole: no such warning | 4 | PASS |
| results kept in and dropped from the file | kept: reopened with its results and the same numbers, in date; dropped: reopened with the numbers only, in date, says solve again; reopened, then the part changed: out of date | 3 | PASS |

### The bracket journey (sim QA, real clicks: `journey_sim_bracket*.py`)

An L-bracket drawn, extruded, drilled, filleted and made PLA in DESIGN, then studied in
SIMULATION with the mouse and keyboard only: base 60 x 40 x 5, upright arm 5 thick and 40
high, two 6 mm bolt holes fixed, 50 N across the top of the arm (hand numbers and why each
band in `Fission180Tests/gui/journey_sim_steps.py`):

| What | Fission 180 | By hand | Band |
|---|---|---|---|
| Largest movement (the arm's top) | 2.091 mm | 0.47 (arm) + 1.62 (base plate turning) = 2.09 mm | 1.0 .. 3.2 |
| Highest von Mises (a bolt hole's edge) | 18.08 MPa | 16.1 MPa across the bolt line, raised by the hole | 12 .. 60 |
| Safety factor (PLA: 26.4 MPa, the lower of its strengths) | 1.460 | 26.4 / 18.08 | exact |
| Surface Probe on the arm, z 14.2 | 7.38 MPa | 6 M / (b t^2) = 7.74 MPa | 0.80 .. 1.10 (a wide arm: plane strain) |
| The arm 5 -> 7 mm from the timeline: the probe | 3.86 MPa, ratio 0.523 | (5/7)^2 = 0.510; 3.95 MPa | 0.45 .. 0.58 |
| Reaction at the holes | 50, 0, 0 N | 50 N | exact |

### Big parts

A 300 x 200 x 10 mm plate with 120 counterbored holes (366 faces), pressure on its top face,
fixed at one end, solved through `Job` as the Solve dialog does (CalculiX on 2 threads, the
machine shared with five other builds):

| Mesh | Nodes / elements | Gmsh | CalculiX | Whole solve | Longest pause of the window (model / mesh / input / results turn) | Notes |
|---|---|---|---|---|---|---|
| 10 % (the default) | 131 174 / 73 561 | 11 s | 84 s | 112 s | 1.3 / 3.2 / 2.6 / 3.3 s | 286 curved elements made straight-sided; max von Mises 253.4 MPa, max displacement 3.012 mm |
| 2.5 % | 142 756 / 80 047 | 9 s | 106 s | 134 s | 1.7 / 2.8 / 3.1 / 3.0 s | none made straight; 261.1 MPa, 3.031 mm |

Before this build: the same 2.5 % solve froze the window for 84 s writing the input and for
almost 10 minutes reading the results; earlier in this build, with Gmsh's own repair of curved
elements, the default mesh took 268 s in Gmsh (375 s in all) and the window paused up to 7-12 s
while the input was written and the results read (now split over two and three turns). The
times vary by about a fifth from run to run on this shared machine.

The window stays usable: Gmsh and CalculiX run in the background thread, and so do the
reading of the solver's result file and the check of the curved elements; the work on the
document is split in turns of at most about 3 s, so a timer keeps ticking. (The 84 s: FreeCAD
searched the mesh by geometry for the nodes of each picked face; Fission 180 reads them from Gmsh's
groups. The 10 minutes: the scaffold read the whole displacement list once per node.)

## 3D-printed bodies

(track/e2-simulation, 2026-12-23. **(Fission 180)**: Fusion has no such row.) Rules and numbers
`simulation_print_core.py`, solve `simulation_print.py`, window `simulation_print_ui.py`.

- **Study Materials**, under the table, for the chosen body: 3D-printed (an estimate), Infill, Walls and their width, Top and
  Bottom layers and their height, Up on the Printer (X, Y, Z; the AI also a slanted one). Lengths are in the design's
  units; "0.45 mm" can be typed in an inch design. Brown outlines on the body show how the layers lie, an arrow what was up.
- **Solve**: each element is a mix of solid print (what lies within the walls or top layers of the surface) and
  infill, softer across the layers than along them; its weight and heat follow. All study types but Nonlinear Static Stress and the event studies.
- **Safety factor**: the lower of two: the plastic itself (von Mises, or 1st principal with Ultimate), and the layers coming apart
  (pull across and shear along them, against the strength across). Vibration and buckling compare with the weaker one.
- **Said everywhere**: the legend, Results Details, the report, the AI's answers: ESTIMATE. Metals get a warning.
- **AI**: `set_study_material` printed.

The numbers, all for FDM prints:

| What | Value | From |
|---|---|---|
| Stiffness of a full print along its layers | 0.7 x the material's | PLA 2.3 to 2.4 GPa (Prusament data sheet), 2.65 GPa (Materials 2025, 18, 3262) of the card's 3.64 |
| Across them | 0.8 x that | up to 25 % between print directions (NSF PAR 10087301) |
| Strength across the layers | PLA 0.33, PETG 0.38, ABS 0.35, nylon 0.47, others 0.33 x along | 17 of 51 and 18 of 47 MPa (Prusament); CNC Kitchen; PA6-CF |
| Infill of density r: stiffness | 0.651 r^1.74 | PLA gyroid, Biomimetics 11, 774 |
| Infill: strength | 0.3 r^1.5 | Gibson and Ashby, Cellular Solids |

**How they were read**: the sandbox could not open the papers' own pages; the values come from what search results quoted from
them. Someone with a browser should check them once against the originals.

Proof (`headless/sim_print_check.py`):

| Case | Expected | Fission 180 | Off |
|---|---|---|---|
| Full print pulled along, across, at 45 degrees to its layers (MPa) | 2548, 2038, 2067 | 2548, 2038, 2067 | 0.0 % |
| **Published**: PLA at 25 % infill, its stiffness as a share of the full print's (Materials 2025, 18, 3262) | 0.471 measured | 0.505 | +7 % |
| The same, its weight | 0.60 measured | 0.606 | +1 % |
| Hollow bar that bends, 2.6 mm of skin (box formula, mm) | 0.555 | 0.587 | +6 % |
| The same with 1 mm of top layers, the mesh Fission 180 makes | 0.912 | 1.027 | +13 % (said) |
| Weight held, hum, heat through infill, heat taken up, heat stress | formulas | | 0 to 0.2 % |

The published test's number of walls is not known here (2 were taken). Elements larger than the walls
smear them inwards, so a thin-walled print bends too much, at most (37 bars without walls, against a sandwich beam)
16 % with elements 1.6 times the skin, 34 % at 2.5, 46 % at 4, 68 % at 8 and 82 % at 12 times: automatic sizes follow the walls up to 40,000 elements,
and a note says how far off it can be. The colours of the safety factor are grainy by about 10 % for the same reason.

## A lattice in a study

(track/together, 2026-12-23; spec `docs/fission180/dev/briefs/track-together.md`, part 4. Fusion's Volumetric Lattice has
to become a mesh or a solid with every wall before it can be simulated: **(Fission 180)** throughout.) No command of its own:
a Static Stress study takes a body with a lattice like any other; `simulation_lattice.py` (what the study takes, the skin
and the inside), `simulation_lattice_ui.py` (what SIMULATION draws), `lattice_stiffness.py` with its table
`lattice_stiffness_data.py` (made by `tools/fission180/make_lattice_stiffness.py`).

- The study works with the **solid the lattice was made in**: its faces are there to be picked, and SIMULATION draws it in
  the lattice's place (the design is not changed: no eye is switched, nothing to undo).
- The **skin** is the study's material. The **inside** is one block of a softer, lighter material with the stiffness of
  the cells along their own axes (CalculiX's `*ELASTIC, TYPE=ENGINEERING CONSTANTS` and `*ORIENTATION`; a turned lattice is
  turned there too). How much is filled is measured on the lattice's triangles, so the weight is that of the file you print.
- **The stress in the lattice's walls is not worked out.** The inside has no stress and no safety factor: grey in the
  results and in a slice, no number at a probe. The pre-check, Results Details and the report say so; the verdict is that
  of the solid part only, and never "strong enough" for the whole.
- **Taken**: the whole body, a skin on All Faces of a tenth of a cell or more, Even density of 10 % or more, Uniform cells;
  **thick enough**: Cross from 2 cells across, X-Cell from 3, Octet and Schwarz P from 1, the other shapes from half a cell
  (a strut that ends in a skin nearby cannot turn there, so a flat block is stiffer; "across" is measured on the body, so
  an L of thin walls is thin); a **Blend Distance** up to an eighth of a cell, from 1 cell across, not with Cross, and only while
  the rounds leave the walls 45 % of their material (read off the triangles). **Drain Holes** count in the weight and in the
  stiffness of the inside; the skin beside them is weaker than the colors show, which is said.
  **Refused, with the reason**: everything else of these, no skin, open faces, graded, long cells, a closed hollow, a lattice
  in a mesh body, every other study type. Adaptive Mesh Refinement is left out with a note.
- A changed solidity, cell, skin or angle makes the results out of date; Solve Configurations solves each row's lattice.
- **How right it is**: 82 blocks of real lattices (all 7 shapes, 12 to 55 % filled, half a cell to 3 cells across, straight and
  turned, with blends and drain holes, pressed and pushed aside: 164 numbers) with every wall there: 121 within 6 %, 148
  within 10 %, all within 14.5 %. We say "about 15 %". What is refused was up to 26 % off, with no skin up to 40 %. (`tools/fission180/measure_real_lattice.py` makes the
  numbers again; `dev/tracks/together.md` says how they were checked.)
- Not in it: buckling of the thin walls, and what a printer makes of them.
