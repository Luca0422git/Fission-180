# The Form workspace: the plan, and who builds what (2026-12-22)

Luca, 2026-12-22, asked whether the Form workspace should be built: "are you working on this? if you arent,
go for it". Fusion's Form: a body is pushed and pulled like clay by the faces, edges and points of a cage;
Finish Form makes it an ordinary solid (closed) or surface (open) body. 48 commands, none there yet
(`docs/fission180/parity-checklist.md`, the last list). It is no longer out of scope.

Read `docs/fission180/dev/parity-brief.md` first: its rules hold (branch, `[skip ci]` in every commit, push
every 30 minutes, report in `docs/fission180/dev/hunt-reports/<your branch's last word>.md`, no fixed waits, plain
sentences for people). Base commit: the one your first message names, not `origin/develop`.

## How it works

- **The cage** (`form_cage.py`, there): control points, faces of four corners as a rule, creases, held
  corners, T points, frozen points, symmetry. Tools are functions `tool(cage, picks, numbers) -> Cage`:
  a new cage each time, the old one untouched; what cannot be done raises `FormError` with a plain sentence.
  Picks are numbers of points and faces, and `edge(a, b)` for edges. A tool that changes what is there also
  says what is picked after it: `-> (Cage, {"points": [...], "edges": [...], "faces": [...]})`; write which in
  its docstring. `cage.problems()` is `[]` for every cage a tool returns: every test asserts it.
- **The surface** (`form_subdiv.py`, there): Catmull-Clark = the cubic B-spline surface of a T-spline away
  from star points. `Refined(cage, levels)`: small faces with every point on the surface itself, which of
  the cage's faces each belongs to, the cage's lines along the surface; `places(points)` draws a drag
  without working out what is joined to what again.
- **The body** (`form_brep.py`): `shape(cage)` -> a Part solid (closed) or shell (open).
- **The step** (`form.py`): a FeaturePython in a PartDesign Body like the Mesh Base Feature
  (`mesh.py`), the cage in an `App::PropertyString` (`cage.to_text()`), so that it survives save and open,
  undo, copy, configurations and components as every step does. Several form bodies made in one visit are
  several Bodies whose steps share one entry in the timeline as Fusion's one Form does (look how other
  commands that make several bodies do it).
- numpy only: no scipy (the Quest's package has none).

## Who builds what (one owner a file; ask for a change in a file of another in your report, or add a new
## file beside it)

**A, `form/solid`: the surface and the solid.** `form_subdiv.py`, `form_brep.py`, `form.py` (the step), T
points, `form_check.py`.
1. `form_brep.shape(cage)` : blocks of ordinary faces become ONE B-spline face as big as a rectangle of
   the cage allows (a box of 2 x 2 x 2 faces must not give 300 faces); round star points a construction
   whose neighbours share their edge curve exactly (Peters' "Patching Catmull-Clark Meshes", or
   Loop and Schaefer's bicubic patches after a refinement: read, choose, write down why), creases as real
   edges, rims and corners. Closed and valid, tight tolerances (1e-4 mm or better), the volume within 1e-4
   of the limit surface, smooth across the faces (measure the angle along every shared edge: aim below
   0.1 degrees, say what you reach). A fillet, shell, split, boolean, section, STEP export and a sketch
   on a flattened face work on it. Speed: 100 faces below 1 s, 1,000 below 5 s.
2. `form.py`: the step, rebuilt from its text; the solid's faces keep their names when the cage's points
   move (steps after it hold on to them); a cage that crosses itself is kept and said plainly, never lost.
3. T points: a line of the cage that ends in the middle of a neighbour. The surface stays what the
   T-spline's would be (extend the line by exact knot insertion when working out the surface, the person
   never sees the extension). `Refined`, `shape` and all tests with them.
4. Exact knot insertion along a whole row and as a T (C's Insert Edge "Exact" uses it):
   `form_subdiv.insert(cage, edges, at) -> Cage` with the surface unchanged to 1e-6 where that is possible.
5. Speed of `Refined`: a cage of 2,000 faces drags at 30 pictures a second on one core.

**B, `form/window`: the workspace.** `form_ui.py` (Create Form, Finish Form, the FORM tab as a contextual tab
like DIRECT MESH EDITING, the timeline's Edit, undo steps inside the form, Cancel), `form_view.py` (the
drawing), `form_pick.py`, `form_edit_ui.py` (Edit Form), the ribbon entries of ALL 48 commands in
`ribbon_config.py` (group and order as Fusion's), their icons (own drawings, in the style of the others),
the browser's folder, the right-click ring.
1. The view: the smooth body with the cage's lines on it, and Display Mode Box / Control Frame / Smooth
   (Alt+1 / 2 / 3), hidden points, light and dark themes, highlight on hover, several bodies.
2. Picking: points, edges, faces and whole bodies in one mode, Ctrl / Shift adds, window and lasso,
   double-click an edge takes its loop, Grow / Shrink / Loop / Ring / Invert, Select Next as Fusion has them.
3. Edit Form as Fusion's: the manipulator with arrows, planes, turn rings, scale handles; Transform Mode,
   Coordinate Space, Selection Filter, Soft Modification, number boxes, Alt + drag to extrude faces and
   edges, Symmetry shown on the other side; 30 pictures a second with 500 faces.
4. Each tool of C and D plugs in through one small registry: `form_tools.TOOLS[name] = Tool(title, needs,
   options, run)` (`form_tools.py`: write it FIRST, within your first hour, push it, with one example (Crease)
   working from the ribbon to the timeline). `needs`: what is picked ("faces", "edges", "points", "body",
   "sketch curves"); `options`: the dialog's rows (number, choice, check, count) with defaults; `run(cage, picks,
   values, context) -> (Cage, picks)`. The dialog, live preview, Undo and Cancel come from it. C and D write
   entries, not dialogs; a tool with handles of its own adds a class beside its entry.
5. VR is not part of this (Create Form says so there).

**C, `form/modify`: the MODIFY tools.** `form_modify.py` and `form_modify_*.py`: Insert Edge (Simple /
Exact, one or both sides, at a place), Subdivide (Simple / Exact / Specify), Insert Point, Merge Edge, Bridge
(with twist, number of faces), Fill Hole (Reduced Star / Fill Star / Collapse), Erase and Fill, Weld Vertices
(Vertex to Vertex / to Midpoint / Weld to Tolerance), UnWeld Edges, Crease, UnCrease, Bevel Edge, Slide Edge, Smooth,
Cylindrify where Fusion has it, Pull (to a body's surface: Surface Points / Control Points), Flatten, Straighten,
Match (a rim to a sketch curve or an edge, G0 / G1 / G2), Interpolate, Thicken (Sharp / Smooth / No Edge),
Freeze, UnFreeze, Delete. Pure functions with tests first, then their `form_tools` entries when B's registry is there.

**D, `form/create`: the shapes, symmetry, utilities and the AI connector.** `form_create.py`: Box, Plane,
Cylinder, Sphere, Torus, Quadball, Pipe (along sketch lines, with sections), Face, Extrude, Revolve, Sweep, Loft with
their sizes, faces along each side, Symmetry in the dialog, New Body / Join; `form_symmetry.py`: Mirror and
Circular, Internal and Duplicate, Clear, Isolate: `apply(tool)` makes the tool act on every partner;
`form_utilities.py`: Repair Body (finds and shows star points, T points, crossings; fixes), Make Uniform,
Convert (a solid's or surface's faces, a quad mesh or a triangle mesh into a form; a form into a solid),
Enable Better Performance. AI connector: few tools with much reach (`create_form`, `edit_form` with a list of
edits, `get_form`), a recipe page (a mouse, a handle, a bottle), under `test_ai_wire`'s limit (never raise it),
each answer saying what is where in plain numbers; a person's step and the AI's step are the same step.

## Order

A and B start with what the others wait for (A: `shape()` for cages without star points, then star
points; B: `form_tools.py`). C and D begin with pure functions, which need nobody. Every two hours: `git fetch`,
merge the other three `form/*` branches into yours when they moved, run your tests. The parent merges all
four at the end, and before that whenever a report says a part is whole.

## Research

Write down how Fusion does it before each part, with the source (Autodesk's help, its blog and forum; what
you could not confirm is marked Guess): `docs/fission180/parity/form-<part>.md`. Copy the behaviour, never wording,
pictures or code. The T-spline papers and the patents' texts may be read; the last T-spline patents are for
their own refinement method: use Catmull-Clark, B-spline knot insertion and Peters / Loop-Schaefer, which
are published methods, and write the source above the code.

## Done

A person who knows Fusion makes, only with clicks: a computer mouse (box, pull, crease, mirror), a bottle
with a handle (cylinder, extrude, bridge), a chair shell (plane, thicken), a knob; finishes the form; fillets
an edge, cuts a sketch out of it, prints it; opens the form again from the timeline, pulls a face, and the
steps after it follow. Each of the four is a scenario (B, with C's and D's tools), and each is done once
through the AI connector (D).
