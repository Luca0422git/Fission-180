<!-- A copy of docs/fission180/dev/next-release-notes.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Draft of the next release's CHANGELOG section

(Everything merged after 0.1.0-beta.4.5.3 until 2026-12-22 22:05 UTC. At the release: give it its version
number, move it to the top of `CHANGELOG.md`, check each line against the build, delete this file's text.)

**Two dozen gaps with Fusion closed, and an AI connector that makes far fewer mistakes.**

### The ones to try first

- **Configurations.** One design, several variants in a table: sizes, switched-off steps, what is shown,
  materials, colours. Click a row and the design becomes it. Inserting, drawing and exporting ask which one.
- **3D sketches with real sizes.** Dimensions, formulas, constraints, fillets and arcs work on 3D curves; pipes,
  sweeps and lofts along them follow.
- **Mechanisms that move.** Drag any part and everything joined to it follows, also in closed linkages. New:
  Tangent Relationship for cams, Lock on a joint, joint limits.
- **Edit In Place.** Change an inserted design inside the design that uses it; Finish saves it to its own file.
- **Later steps keep their edges and faces** after much bigger changes to an early step. What cannot be kept shows
  a yellow warning, and the rest of the step stays.
- **Typed numbers are safe.** In many boxes "1,5" was taken as 15 and "1,000" as 1. Now 1,5 is 1.5, and a number
  that can be read two ways is asked about. Sums, fractions and other units work in those boxes too.
- **Simulation:** more loads (bolts with preload, remote forces and moments, liquid pressure, point masses), rigid
  connectors, Simplify, and after every solve a check that the supports take what the loads give.
- **Long designs answer much faster.** Changing an early step of a 90-step design took 5 seconds and takes 1.2; with
  150 steps, 21 seconds became 3.
- Drawings of gears come up much faster (a view of four gears: 24 seconds became 4), and a design of 300 components
  opens in 12 seconds instead of 17.
- **Big meshes and big assemblies** draw, turn and open faster; long mesh steps can be stopped.
- **Threads you can print and screw together:** pick a looser fit for a modelled thread, and make a nut and bolt,
  or a jar and its lid, that turn on each other. Offset Face on a modelled thread changes its fit; it no longer
  freezes the program.
- **Designs in inches are in inches everywhere:** dialogs start with round inches, and messages, masses, materials,
  feeds, flat patterns and drawing DXFs follow the design's units.
- **Scans:** stand a scan square with two clicks, turn its section into lines and arcs you can extrude, cut it
  with Section Analysis, measure on it.
- **Claude and other AI apps** read about half as much before they start, build many steps in one call (one Undo
  takes them back), and are told what moved, what overlaps and what is still open.

### Added

**Sketch:** AutoConstrain, and Finish with AutoConstrain. Intersection Curve. Spun Profile. Redefine Sketch Plane.
Project to Surface with a preview. A finished sketch can show its dimensions. In a 3D sketch, drag the balls of the
manipulator to draw on a slanted plane.

**Solid and surface:** Loft follows any number of rails and can close smoothly; drag the balls on its profiles to take
out a twist; rails may run into one point. Patch takes inner curves and a Tangency Weight. Surface Extrude with a
taper from a slanted face. Hole goes through every shown body in its way (Bodies to Cut leaves one out), and a click
on a round edge puts it in the middle. Full Round Fillet takes side faces picked by hand. Loft and Emboss take a
sketch selected in the browser. Sizes of boxes, cylinders, spheres and tori in Change Parameters. Double-click a face
to edit the step that made it. Fillets and chamfers keep both pieces of an edge cut in two. Display Detail Control.
The part follows while you type in the box beside an arrow.

**Construct and parameters:** patterns and mirrors of construction planes, axes and points. User Coordinate System has
its own dialog. A text parameter can choose: `if(Length < 20 mm; 'Short'; 'Long')`. Change Parameters sorts, and lists
a pipe's sizes too. A configuration can give a whole component its material.

**Sheet metal:** pockets, counterbores and engraved text at their real depth in the flat pattern and its DXF.
Bend relief for flanges in notches and inside corners. Copies, mirrored components and split pieces stay sheet
metal. Rules can use your parameters. A flat pattern says when it may not fold, lies straight along its longest fold,
and its face can be changed in Edit Flat Pattern. Bend tables and bend notes give the radius in the drawing's units.

**Plastic:** bosses, snap fits, lips, rests and webs follow sloped and curved walls.

**Mesh:** Reduce and Remesh on the face groups you click; Shift+F shows the groups; Direct Edit has its own tab;
Move/Copy, copy and paste, Curvature Map; Insert Mesh opens PLY. Direct Edit, Erase and Fill and face groups answer
quickly on meshes with millions of triangles, and Undo no longer works a mesh step out again. A mesh that is too big for
Convert Mesh is refused with what to do about it; a scan of 4 million triangles, reduced first, now becomes a solid. A
mesh body can have a Physical Material.

**Assemble:** cut and paste into another component, copy a component into another open design, scale a whole
component, pin a component, mirrored and nested copies that follow, Save Copy As with its joints.

**Drawings:** Arrange Dimensions, Create Sketch on a sheet, configuration tables, threads seen from the side and
in sections, hole notes and tables that count patterns, balloons that keep off the parts list, templates. General
tolerance and surface finish in the title block. The number of a very short size stands beside it. Notes, balloons and
hole notes go along when the part grows.

**Manufacture:** four new finishing strategies: Scallop (even passes all over a surface), Pencil (inside corners),
Spiral and Radial (round shapes). Every command of Fusion's MILLING list is there now. Thread mills threads into
holes and onto bosses. Pockets take about half the time. Rest Machining, also for 2D and 3D Adaptive. A machining
boundary for 3D paths. Trace beside a line, 2D Contour on an open sketch line, 2D Chamfer on sketch lines. Letters
carved with a V tool. Your own operation templates and tool presets. Coolant and safer starts in the programs.

**Animation:** copy and paste of actions and storyboards, a timeline that zooms, animations for each configuration.

**Meta Quest:** sketching with a hand that is not perfectly still. The laser trembles about a third as much, a click
lands where you saw it, and a point caught on a guide, a direction or a curve stays there instead of jumping to and
fro. The last click of slots and rectangles goes onto the grid as well.

**Files:** opens and inserts FBX and USD, SAT with flat faces; exports FBX, USDA, SAT. DWG in and out once a free
converter is installed (Fission 180 says which). Out-of-Date button. Find Design for a part whose file you
moved. Close Others, Close All.

**The view:** environments that light the model; object shadow, ambient occlusion, ground reflection and
anti-aliasing; what your graphics card cannot draw switches itself off and says why. File > View shows or
hides each part of the window. Set Current View as Front.

**Getting around:** the S box finds a command by what it does. Ctrl+Tab goes through the tabs, and a dialog or a
sketch waits in its own tab. A drawing key such as L starts a sketch. Drop files on the window to open them. Tools
used in an empty design say in plain words what is missing.

### Fixed

- A design that goes down in the middle of a save is offered again; older recovery copies never go over newer work.
- Measure gives the right distance on parts that were moved, and the shortest one everywhere.
- A box selection finds the parts of moved components, and none in hidden ones.
- A new flange from a sketch on the Front plane goes to the same side as Extrude does.
- No more false warning when a hole reaches into a bend.
- A sheet metal step can be deleted, moved or switched off without breaking the ones after it.
- Flanges that meet at a corner no longer run into each other when the flat pattern is folded. Flanges in saved
  designs stay as they were until you edit them.
- A design you opened stays in front; Home stays when another tab is closed.
- The browser no longer tints a row the mouse is not on, and Home's tab icon changes with the look.
- Small lengths read in mm: 0.02 mm, not "20.00 µm", in every dialog.
- "1,000 N" in Simulation was 1 N.
- Simulate no longer reports a crash for holes drilled right through.
- DXF: mirrored shapes come in on the right side, blocks once; SVG files at their real size.
- Dragging a part in Animation, Simulation or Manufacture no longer moves it in the design.
- A part inserted from another design weighs what its own material weighs.
- Equal screws are one line in a parts list. A nut on a bolt inside a moving part goes along with it.
- Extruding to a tilted plane no longer freezes.
- A box, cylinder or other primitive moved to another plane in its dialog stays there; it went back to its old face,
  while the dialog showed the new plane.
- The first tapped hole in an inch design is 1/4-20 UNC.
- Manufacture warns when a Clearance, Retract or Feed Height lies inside the stock, where the tool would go at full
  speed.
- 3D Contour touches the wall within its Tolerance, and Climb means climb. Parallel obeys the Top Height and stays
  down between rows. Adaptive's Keep Tool Down no longer rushes through material.
- A drawing you only opened no longer counts as changed, and its numbers stay where they were.
- A scan with a lot of noise could come back as a solid with a hole missing. Now it is right, or it stays triangles and
  says so.
- Thickness refuses the walls that crashed or froze the program, and says what to change.
- 3D sketch: Curvature between a spline and an arc stays right when you change a size. On most home PCs the spline came
  out bent too much.
- Sketch: mirrors, patterns and circles inside each other keep their shape when you drag or change a size. Drawing a
  shape twice on the same spot leaves no hidden second one. A selection box takes 3D curves too.
- Clicks and keys are no longer lost while a design computes, and a quick typist loses no digits.
- Polygon: Tab after the size goes to the number of sides, Tab again to the angle.
- Shell works on twisted, tapered sweeps and on lofts from a square to a circle.
- Hole: X and Y are the design's own on parts drawn on the front or side plane.
- Extrude: rings drawn over a round face's edge, and openings in a face, can be picked.
- Split Body takes the origin plane you click. A double-click in the View workspace no longer opens a feature.
- Pattern on Path round a whole circle spreads the copies evenly; copies you left out stay left out when the quantity
  changes.
- Volume and mass of a round part scaled by different factors are right.
- Lofts along rails no longer ripple when their profiles are straight. Lofts in saved designs keep their shape.
- Center of Mass and mass of free-form bodies are exact.
- A look given to a body or face shows on every copy of its component.
- Extrude reacts much faster on outlines of lofted parts (23 seconds became 1 on a hard one).
- Joints come back when a configuration brings their body back.
- A Derive follows a parameter you rename in its design (renamed from this version on), and a sketch text copied into
  another design brings its parameters.
- Combine > Intersect could come out empty. Pictures of more than 60 megapixels were refused.
- A pattern asks before it builds many copies that lie over each other.
- A mirrored part pasted into another design comes in at the right place.
- Reduce comes to the number of faces you ask for, also on scans with millions of faces, and keeps their shape: it gave
  77,000 when you asked for 20,000. It leaves no stray faces that stop a mesh from becoming a solid.
- Erase and Fill closes a gap with even faces instead of thousands of slivers.
- A quick click while the window is busy no longer opens Select Other.
- Unstitch is no longer refused with "This cut would remove the whole body", and opens fast on big parts.

### For AI apps

<!-- CHECK FIRST: stopping a stuck step was never run on Windows (tools/fission180/windows_hang.sh). Without a green
     run there, switch it off on Windows and take the next line out. -->
- A step that takes too long can be stopped by the AI or by you, and its change is taken back; the program answers in
  the meantime. After a crash the design comes back up to the last finished step.
- A STEP file of 300 parts opens in 16 seconds instead of a minute; a drawing of 60 parts in half the time.
- Drawings of an assembly can be made without the window, with a PDF.
- It says which way a joint turns and which other bodies a cut touched; an open lid keeps its angle and closes
  properly after a size change. Recipes for a jar with a screw lid, a sheet metal box with a lid, and a box with a
  real hinge.
- Claude can give a thread extra play for printing, and tell in one step whether two threads screw together.
- Claude's copies, joint offsets, arcs and start offsets follow your parameters. In an inch design its answers are in
  inches.
- Joints with limits, configurations, 3D sketches, animations, display settings, drawings with every size a
  workshop needs, and pictures cut open.
- A hole that is not on the face it was asked on is refused; answers say which face, from where to where.
- "Make the holes fit M5" makes them fit M5.
- Claude's Hole goes through every shown body in its way, like the Hole dialog.
- When Claude rebuilds a part beside the original, a hole made too early is refused; it was drilled into the original.
- STL files with round parts come back as true cylinders and holes, equal domes as one dome and a pattern.
