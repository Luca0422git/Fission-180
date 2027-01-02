<!-- A copy of docs/fission180/known-issues.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Known issues in Fission 180

This is a beta: it works, but it is not finished. These are the things you are most likely to
run into, each with what you can do about it. The list is kept short on purpose and is updated
with every release (see [CHANGELOG.md](../../CHANGELOG.md)). Not on the list? Please report it:
**Help > Report a Problem** in Fission 180, or the
[Issues page](https://github.com/Luca0422git/Fission-180/issues).

**Save often.** If Fission 180 closes unexpectedly, Home offers to bring back unsaved work the next
time you start it, but treat that as a safety net, not a plan.

## Things that look or feel unfinished

- **After you let go of a Move on a big part, the exact result takes a moment** (about 2.5 s
  on a part of 600 faces, about 16 s on a 3,000-face solid). Dragging itself is live, and the
  part stays where you dropped it meanwhile. Most of the wait is FreeCAD drawing a hidden copy
  of the body again after every change; removing it needs a change inside FreeCAD that is not
  made yet.
- **A design without components shows no Origin in the browser after its only body is
  deleted** (until you make the next body). A design with components keeps its Origin.
  *Workaround:* Undo the Delete, or start the next sketch: its body brings the Origin back.
- **The new things of 0.1.0-beta.6.0** (sculpting, lattices, Render, Code, the new studies, big configuration tables)
  are checked by a great many automatic tests, on Windows too, but hardly any person has used them yet. *Workaround:* save
  often, and tell us what looks wrong.
- **A lattice is a mesh body.** Fillet, Shell, Hole and drawings do not work on it: do them first, then the lattice; the step
  stays in the timeline, so the solid under it can still be changed. Blend Distance is a true round up to about an eighth of the
  cell and can make four times the triangles (the dialog says how many). In a 2.5D X-Cell, pipes too slim for a drain hole stay
  closed; the dialog says how many. For resin choose another cell.
- **Shell on a sculpted part** is refused where a step has added material to the form, or where the opened face has a rounded
  edge; the reason is said. *Workaround:* Shell first, then add.
- **Render works on the processor, not on the graphics card**, so a big picture takes minutes. Knurls and other reliefs turn the
  light; the outline stays smooth. An ordinary photo as surroundings gives soft light: use an `.hdr` file for hard shadows.
- **Code** cannot name a single face or edge of a body, only the body, and threads take some seconds the first time. Of OpenSCAD
  files the common part is read; what is not (hull, minkowski, included files) is listed with its line.
- **A configuration table as CSV** loses what a spreadsheet changes by itself: the part number 007 comes back as 7 (the list
  before the import shows it). *Workaround:* use the Excel file (.xlsx).
- **The translations are made by AI** and nobody who grew up with the languages has read them all yet: some sentences are stiff or
  wrong. Anyone can correct them, without knowing how to code: [languages.md](languages.md). FreeCAD's own windows are translated by
  FreeCAD (not into Hindi: they stay English there), and the documentation is in English.
- **The SHEET METAL and PLASTIC tabs** are still the least used so far. A few of Fusion's options
  are not there yet (for example Corner Closure's Smooth and Straight Line bend transitions
  and 3-bend corners, and a closed Brake Form lofted flange needs a Rip before it lays flat; a
  Lofted Flange is its own command, not a Type of the Flange dialog). Design Advice takes a few seconds on a big part
  (about 5 s for a plate with 400 holes) and runs again after each change to a checked body.
  The details are in [parity/sheet-metal.md](parity/sheet-metal.md),
  [parity/sheet-metal-flat.md](parity/sheet-metal-flat.md) and
  [parity/plastic-2.md](parity/plastic-2.md).
- **Electronics** ([electronics.md](electronics.md)): the circuit simulator does not run programs, so microcontrollers, memories, sensors,
  crystals, relays and shift registers are left out of it (the panel names them; *workaround:* a SPICE model from the part's maker). The
  autorouter is simple and leaves some connections of a dense board open (it lists them). Traces show in the window, in Render and in
  USDZ, not in STEP, STL, 3MF, OBJ or FBX. On a board with hundreds of parts the full rule check can take minutes. Export ODB++, Meander,
  Run ULP and a few more are grey and say what to use instead.
- **Simulation has nine of Fusion's study types**: Static Stress, Modal Frequencies, Structural
  Buckling, Thermal, Thermal Stress, Nonlinear Static Stress, Quasi-Static
  Event Simulation, Event Simulation and Injection Molding (an estimate). Structural Buckling has no adaptive mesh refinement. A
  Thermal study finds the temperatures after a long time, or over time (Study Settings > Heat over Time)
  under loads that stay the same; the stress over time is not worked out. Parts that touch pass it freely, and
  faces that glow (Radiation) do it to their surroundings, not to each other. A buckling factor is that
  of a perfectly straight part: real ones give way earlier, so 3 or more is a usual margin. Many modes
  (50 and more) of a small part take minutes.
- **Nonlinear Static Stress** ([nonlinear.md](nonlinear.md)) follows a part that bends far, yields or is made of rubber.
  Nothing tears or cracks in it: it says how far the material is stretched, you judge whether it holds. When the
  solver finds no balance any more it keeps what it reached and says how far that is; a thin strip rolled up by a moment
  is followed to about 70 degrees. A face with a Moment, a Remote Force, a Remote constraint or a Pin on it moves as one stiff piece. How much stronger
  a metal gets past its yield point comes from the material library, where it has the data. Lattices, 3D-printed bodies,
  Rigid Body Connectors and Bolt Connectors cannot be in it.
- **Quasi-Static Event Simulation** ([Snap fits and pressing parts together](nonlinear.md#snap-fits-and-pressing-parts-together))
  is for parts that are pushed together slowly: drops and blows are for the next one. It takes minutes, a snap fit from half an hour
  to a few hours. Nothing cracks or wears. A round part pressed into a round hole that is too small for it is refused on the way in: draw it in its
  place and move it by 0 mm. Tapered fits are not recognised. Two rigid bodies pass
  through each other. A hook that catches on a sharp edge can stop the solve early: it keeps what it reached and says how far
  that is. Remote constraints and loads, Point Masses and connectors cannot be in it.
- **Event Simulation** ([Drops and impacts](nonlinear.md#drops-and-impacts)) follows a drop or a blow over a few thousandths of a second. It
  can take many minutes: Fusion solves it in Autodesk's cloud, Fission 180 on this computer. Nothing tears or cracks in it, a
  material is not stronger or more brittle when it is hit fast, and the air is left out: it does not promise that a part survives a fall. Rubber is slow (hours)
  and rough, and parts that are squashed flat at high speed stop the solve early.
  The acceleration of a single point jumps about; go by the force, and when something hard lands flat not by its very first peak, which reads up to a third too high. Long events (a heavy part on a soft one, many milliseconds) take
  far longer: a test with 1 kg on a beam was not done after 15 minutes. Some of its checks against formulas are still open
  ([parity/simulation.md](parity/simulation.md)).
- **Shape Optimization is careful, so its card is often yellow** ([shape-optimization.md](shape-optimization.md)): a part that comes out just
  as strong as you asked mostly has one steep corner, where the new skin runs into a flat face or into a body it has to go round. The
  stress there has no exact number, so the card says "close to the limit" or "somewhere between" two numbers, and does not promise anything.
  Many such parts would hold. *Workaround:* let 5 to 10 % more stay and solve again, or round that corner with a fillet.
- **Checking a new shape can take long**: up to four times, each time with smaller elements. A big part takes ten minutes and more and several
  GB of memory. One that would need more than 200,000 mesh nodes is not looked at that closely, and the card says so. *Workaround:*
  Detail: Coarse for the first tries.
- **Electronics Cooling is a good guide, not a measurement**: it finds the state after a long time, parts that touch
  pass heat perfectly (no solder, paste or thin gap), a board is one even plate, a fan blows straight. It works on
  two grids and says how far the temperatures may be off; the Fast grid can be 10 °C and more off in a tight case, and in
  slots and between fins only a few mm apart it lets too much air through, which makes parts look cooler than they are (it says
  so). Use Normal or Fine before you trust a chip that is close to its limit. A part that
  stands alone in a fan's air may really be cooler than shown (a measured bar warmed up to about 47 % less), so "too hot" may be too
  strict there. Parts may really be warmer than shown in narrow gaps with few cells, at a gap under 0.03 mm between round
  or slanted faces (it counts as touching), in fast air between plates (5 to 9 %), and behind a grille without its Hole Size. Air behind a fan can keep swinging: a little is said and judged on its highest value, more counts as not settled. When it
  says that the airflow did not settle, do not use its numbers ([electronics-cooling.md](electronics-cooling.md)).
- **A part with a lattice in a study is a softer solid**: Static Stress says how far it bends (right to
  about 15 %), and the stress in its skin and in the solid parts round it. It does **not** say whether the
  lattice's own thin walls hold: they are grey in the results, and no answer calls such a part strong
  enough. It needs a skin on all faces, the same Solidity everywhere, cells as long as they are
  wide, a body some cells thick (Cross 2, X-Cell 3, the others 1 or half a one) and a small Blend Distance (none with
  Cross); the other studies, and other lattices, say why they cannot. *Workaround:* smaller cells, or Gyroid.
- **3D-printed bodies in a study are an estimate** (Study Materials > 3D-printed): the infill's pattern and the
  printer's quality are not known, the numbers come from published tests of other prints, and a print with
  walls thinner than the mesh's elements bends too much, 16 to 80 % by the elements' size (a note says how much).
- **Static Stress**: a study can hold several load cases
  (right-click a Load Case in the browser: New Load Case), each with its own gravity. Bodies
  that touch are glued (Bonded) unless you pick
  another contact type: Separation, Sliding, Rough, No Contact and Offset Bonded (glued across a
  gap of up to the search distance, 1 mm by default) work (Automatic Contacts for every pair,
  Contact Manager for one pair); Contact Pressure is a result type for Separation and Rough
  contacts. Separation and Rough take longer to solve (the
  solver works in steps); the pre-check names a body that only a frictionless contact holds
  (it could still slide off). Its numbers are checked
  against hand calculations, but they are only as good as the setup and the mesh: the default
  mesh now makes a thin-walled body's elements about twice as big as its walls are thick (a
  thin plate is about 2 % off plate theory), but a big thin part stops at about 120,000 nodes and
  can then still come out a little too stiff (Fission 180 says so in a note; a finer mesh or a
  Local Mesh Control on the wall fixes it). A very fine mesh (over about 150,000 nodes) takes
  minutes and a lot of memory; the solve's message warns first.
  *Workaround:* start coarse, then refine where the colours change most (Local Mesh Control)
  and compare.
- **The ANIMATION workspace** moves components, as in Fusion (a design
  of plain bodies is offered Create Components from Bodies in one click). Publish Video's MP4
  is at most 4096 x 2304 pixels (what Windows' players play). *Workaround:* for a larger
  video choose AVI or PNG pictures.
- **The MANUFACTURE workspace** mills only, and most of its paths were only tried in the simulation,
  not on a real machine. 3D Adaptive Clearing uses
  a FreeCAD feature FreeCAD itself calls experimental (its dialog says so). Compensation "In
  control", "Wear" and "Inverse wear" (G41 / G42) are written by the LinuxCNC, Mach3 / Mach4
  and Fanuc post processors only (Grbl, Marlin, Smoothieware and RepRapFirmware have no cutter
  compensation; FreeCAD's Centroid and Masso G3 posts leave out its D register). Stock From
  preceding setup is what that setup's simulation leaves, a little rounded up (never less
  material than there is). *Workaround:*
  simulate 3D Adaptive before running it; for the other posts use compensation In computer.
- **Auto Timeline needs an AI** (Fission 180's chat with your own key, or an AI app connected to
  Fission 180), and it reads blocks, plates, turned parts, holes, pockets, bosses, fillets and
  chamfers. Free-form shapes (lofts, sweeps, sculpted surfaces) and threads are listed as "not
  read" for you or the AI to build by hand, and a mesh over 10,000 triangles is refused.
  *Workaround:* MESH > Reduce, or export the mesh coarser, and build the free-form parts
  yourself; Stop Rebuild (UTILITIES > AI) gives a rebuild up.
- **Big designs take a while to open.** A design of 300 components takes about 12 seconds on the
  test machine. On such a design the browser can take a second or so to catch up after Ctrl+Z.
  *Workaround:* none needed; once open, hovering, joints and Drive Joints are quick.
- **Object shadow, ambient occlusion, ground reflection and anti-aliasing** (new in 0.1.0-beta.5.0)
  were tried on computers without a graphics card only. What your card cannot draw switches itself
  off and says why. *Workaround:* if the 3D view looks wrong or gets slow, switch them off in
  Display Settings > Effects (the bar under the 3D view), and tell us which card you have.
- **Esc cannot stop the very first long calculation of a design while a dialog is open** (Fission 180
  does not know yet that it will be a long one); it can from the second on.
- **Some steps of the book still take a while** (Fusion: seconds). The 25-groove knurl takes
  about 11 seconds on the test machine when you press OK (it took 18.5 there before; about
  12 to 30 seconds on a home computer, where it took 20 to 50), with a progress window and
  Cancel: almost all of it is one calculation of the geometry kernel, the 50 crossing grooves;
  dragging a modeled thread before its chamfer takes a few seconds (the chamfer is built
  again on the shaft under the thread and the grooves cut again: 2.6 seconds for the book's
  M33 screw on the test machine, 10 to 25 before 0.1.0-beta.4.5.1), with a wait cursor and a
  line in the status bar saying so.
- **Convert Mesh on a very noisy scan keeps some areas as triangles**: Prismatic fits planes,
  cylinders, cones, spheres and tori, Organic also smooth free-form faces; an area that does
  not fit well (small round features under heavy noise) stays small flat triangles while the
  rest keeps its fitted faces, and such a scan takes longer (up to a few seconds per 1,000
  triangles). Organic makes free-form areas B-spline patches, not Fusion's single T-spline
  body. Designs converted before 0.1.0-beta.4.5.1 keep their flat faces (so the steps after
  them still find their faces): convert the mesh again to get round faces. *Workaround:* for
  an editable part, rebuild the main shapes with sketches and features (an AI can do it: ask
  it to "rebuild this with a timeline").
- **Some AI checks on very big designs still take 5 to 25 seconds the first time** (checking a
  1,700-face part: about 7 s on the test machine; comparing a Relic-sized rebuild: about 25 s,
  4.5 to 4.9 s when the AI compares again and nothing changed; Design Advice on 1,700 faces:
  about 17 s, was 46). The window keeps drawing and shows the AI's working line with Stop: the long
  single geometry calculations of a big part (its validity check, the compare's split) now run
  in a separate program while the window keeps answering.
- **Claude Desktop may give up on a call after about a minute** (reported by other users of
  Claude Desktop; not something Fission 180 controls). Fission 180 then tells the AI honestly
  what was done or not done; ask the AI to carry on.
- **VR is a beta** (UTILITIES > UTILITY > **VR (beta)**, new in 0.1.0-beta.4.5.0). It has been
  tested with a Meta Quest 3 through Virtual Desktop on Windows only. SteamVR, Quest Link and
  Windows Mixed Reality headsets are not tested yet (they may work: please tell us). On Linux it
  needs an X11 desktop; under Wayland it does not start. Its own known limits (passthrough,
  sketch icons drawn small in the headset, ...) are in [vr-view.md](vr-view.md).
- **Not on the Quest, phones and tablets:** Simulation, Generative Design, Render, printing a drawing and DWG files.
  A design that uses them opens there and keeps them. *Workaround:* do that part on the PC.
- **Manufacture on the Quest is new.** Its toolpaths, simulation and G-code were checked in a simulated headset and with Android's libraries in an
  emulator, not timed on a real Quest. *Workaround:* if a toolpath of a big part takes too long there, make it on the PC; the design is the same.
- **Had the VR test version (Experimental: VR)?** It does not find 0.1.0-beta.4.5.0 by itself.
  *Workaround:* Preferences > General > Updates > **Updates from: Fission 180**, OK, then
  **Update now** ([quick-update.md](quick-update.md), "The VR line ended").
- **Designs from Claude (Partdown files):** sculpted shapes and other meshes, surfaces described by points only, bevel gears, cams, threads
  whose pitch changes and some rare options are not converted. The import names each such line; a STEP file in the same folder or
  `.zip` gives that part its finished shape without a timeline. How far a Ball or Planar joint may move is said, but not
  kept. A large design takes some minutes to come in ([how it works](partdown.md)).

## Not built (yet)

- **Not all of Fusion's features.** Fission 180 covers the Design workspace: sketches, solid and
  surface modeling, patterns, components and joints, mesh, drawings, 3D printing, and more;
  the Form workspace (sculpting: [sculpting.md](sculpting.md));
  the Simulation workspace's Static Stress, Modal Frequencies, Structural Buckling,
  Thermal, Thermal Stress, Nonlinear Static Stress, Quasi-Static Event Simulation, Event Simulation,
  Shape Optimization ([shape-optimization.md](shape-optimization.md)), Electronics Cooling
  ([electronics-cooling.md](electronics-cooling.md)) and Injection Molding (an estimate) studies; Generative Design
  ([generative-design.md](generative-design.md)); Render ([render.md](render.md));
  Animation; Manufacture's milling; and Electronics ([electronics.md](electronics.md)). It does **not** have
  turning, multi-axis or additive CAM, or cloud collaboration. Some options inside the tools that do exist are shown greyed
  out with the reason. For example, the Fillet options Setback corners and Curvature (G2)
  continuity, and the Chamfer corner types Miter and Blend, need work
  that OpenCASCADE (FreeCAD's geometry engine) does not do yet.
- **No `.f3d` files.** Fusion's own file format is closed, so Fission 180 cannot open it. *Workaround:*
  in Fusion, export **STEP** (solid parts) or **3MF / STL** (meshes) and open it from Home (Open...) or
  use INSERT > Insert STEP. You get the shapes, not Fusion's timeline.
- **No macOS version.** Windows 10/11 (64-bit) and Linux (x86-64) only.
- **Cloud accounts.** Fission 180 does not sign in to Dropbox, OneDrive or Google Drive. A "cloud
  place" is the folder your own cloud app keeps in sync. *Workaround:* install the cloud app and
  pick its folder under Home > Connect a cloud or NAS.
- **Components.** New Component cannot start an External component (an empty one saved as its
  own design): save a design and use INSERT > Insert into Current Design, which links it (Get
  Latest brings its changes; Break Link makes it part of this design). A part inside a pattern's
  copy moves with the pattern, as in Fusion, whose component patterns are always instances: use
  Paste New for a copy of its own. Details: [parity/components.md](parity/components.md).
- **Some sketch patterns made before 0.1.0-beta.4.5.1 cannot be edited**, and no older sketch
  Mirror can. An older pattern gets its glyph (double-click it to edit) when Fission 180 can tell
  exactly what it was; one with a spline or ellipse, along a slanted line or with copies to both
  sides of the original stays as it is. *Workaround:* delete its copies and pattern again.
- **Drawings.** An exploded view shows the end of its storyboard, as Fusion's does: for another
  stage, make a storyboard that ends at that stage. A title block layout is edited as a list of
  fields (MODIFY > Title Block Layout), not drawn freehand on the sheet.
- **DWG files need a converter program** (LibreDWG, the ODA File Converter or QCAD) installed
  on the computer, to open one and to export one; with one, each sheet is its own DWG. This was
  not tried with every version of these programs: tell us if yours does not work. *Workaround:* without one, take the DXF
  the dialog offers: AutoCAD and other DWG programs open it.
- **Fusion's keyboard layout is copied, not all of it.** The cheat sheet lists what works:
  [cheat-sheet.md](cheat-sheet.md).

## Where Fission 180 still works differently from Fusion

- **A round where a modeled thread runs out** (the Pizza Cutter's Wheel Bracket, the rim of a
  modeled tapped hole) is built on the part as it is under the thread, and the grooves are cut
  through it again, as if the round had been made first. It takes a few seconds. *Not possible*
  when a later step added material where the grooves were cut, or a step between is a kind that
  cannot be built again without the thread (a shell, a draft, a pattern of faces): make the
  round before that step.
- **A Hole's modeled thread has one face per turn** on each flank and on its root (a
  Thread-tool thread has one face per flank, root and crest, as in Fusion; one longer than 24
  turns has a few). So do threads saved before 0.1.0-beta.4.5.1; a thread rounded or chamfered
  where it runs out (the blend is built on the shaft under the thread and the grooves cut again)
  can have one face per turn after the blend. *Workaround:* Offset Face and Press Pull take the whole thread with one click;
  an old thread gets one face per side when One Face Per Side is ticked in its properties
  (steps after it made on its faces may need their faces picked again).
- **The flat end of a loft or of a sculpted body, pulled out by Press Pull, goes straight on**, with a
  small edge where it starts; Fusion lets the sides run on as they were (OpenCASCADE never finishes
  that sum). The dialog says so. Pushing in is exact. Deleting such an end, or a rounding round it, may
  be refused after a minute (there is a Cancel). *Workaround:* change the loft or the form itself (double
  click its step), or delete the rounding's step in the timeline.
- **Shell on a sculpted body: do it right after the form.** Where the form bends more tightly than the
  wall is thick there is no wall; the dialog names the thickest that goes. After a hole or a rounding
  Shell is often refused (the dialog says so and what helps), and on a form with a sharp line that runs
  out into a smooth face a curved face cannot be taken away. Where many sharp lines meet, the wall can be
  up to a tenth of its thickness off; the timeline says it then. *Workaround:* drag the marker at the end
  of the timeline back to just after the form, make the Shell there, and drag the marker to the end again.
- **Symmetric patterns count differently.** A sketch pattern's Quantity is all the instances (5
  gives 5, as in the book); a pattern of features, bodies or components counts each side (3
  gives 5; Fusion's rule there is not documented). *Workaround:* for 5 in all, type 3.
- **Two sketch preferences are on although Fusion's default is not known:** "Auto project edges
  on reference" (a click on a model edge while you draw projects it) and "Scale entire sketch at
  first dimension" (not when the sketch has a spline, a fixed curve or anything projected).
  *Workaround:* switch either off in Preferences > General > Design; tell us Fusion's default.
- **In sketches, Snap moves a free click to the nearest grid crossing** (as Fusion's Snap to
  Grid does), and the grid that adapts to the zoom can draw its lines up to 75 pixels apart, so
  a click can move by up to half that. Fusion's grid may be finer on the screen (not confirmed).
  *Workaround:* zoom in (the grid gets finer) or untick Snap.
- **A step made on a body of another component before 0.1.0-beta.4.5.1** stays in that
  component's timeline (new ones go to the active component's, as in Fusion). *Workaround:*
  activate that component, or the design's top row, to see the step.
- **Appearances are drawn, not rendered**: the 3D view shows a look's colour, shine and pattern
  (in its colours), but no relief, reflections or open holes in a mesh; a pattern other than
  wood can still show a seam at a sharp edge between two faces (over rounded edges it runs
  on; Fusion's Box and Automatic seam at sharp edges too). *Workaround:* Texture Map Controls:
  drag its handles, or try Cylindrical or Planar.
- **Joint limits' Flip** puts the limits on the other side of the joint's zero; Autodesk's help
  only says it "swaps" them. If Fusion does something else with two limits on, tell us.

## Things to watch out for

- **Check every CNC program before it runs on a machine**: simulate it, read the G-code, and make
  the first run in the air above the part. Fission 180 cannot know your machine or clamps, and
  Simulate checks the holder only when the tool has a holder diameter and the right Length
  Below Holder (Tool Library > Edit), and not against clamps or the machine.
- **Hardware sizes come from the published standards**, and a few families were not checked
  against a second source (ISO 7040 lock nuts, ISO 2338 pins, set screw points, inch low and
  flat head socket screws, jam nuts): check a size on the supplier's sheet before ordering.
- **Designs made before 0.1.0-beta.4** keep what they had: sketches already extruded on the
  Front plane and planes offset from it keep their old side, and older sketches still show
  FreeCAD's helper circles and labels on polygons, splines and ellipses.
- **Windows warns about the installer** ("Windows protected your PC") because it is not signed
  with a paid certificate. It is normal; the exact clicks are in
  [smartscreen.md](smartscreen.md).
- **Your antivirus may flag Fission 180 by mistake** (same reason; see the same page).
- **Linux: AI keys are not encrypted** unless your system's key store is available to Fission 180
  (see [privacy.md](privacy.md)). Fission 180 says so next to the key field. Use a key with a
  spending limit you are comfortable with.
- **A design file whose faces were renamed by a big edit.** After a large change to an early step
  (a sketch made bigger or given a hole, an extrude made taller), FreeCAD can lose the name of a
  face or edge a later step is attached to. Fission 180 finds it again by what it is and where it
  was (the same kind of face or edge, facing the same way, with the same kind of faces beside it)
  and says so in the Report view ("... found again"). When it cannot tell for sure which one it
  was (the hole under a fillet was taken away, or replaced by two holes), it does not guess: the
  timeline marks the step and says to pick its face or edge again (for a sketch whose projected
  edge was lost: to delete that curve and project the edge again). It does not mean the file is
  damaged.
- **Designs in a folder that a backup program syncs (for example Documents with OneDrive or
  Google Drive backup).** Some of these folders refuse FreeCAD's normal way of saving a file.
  Fission 180 works around it by saving directly in those folders. If a save ever seems to do
  nothing, check the folder for a file ending in `.FCStd.` and a long code (a half-finished
  save) and tell us which backup program you use.
- **Updating by "Update now"** is the part least tested on other people's computers. If an
  update fails, Fission 180 keeps a backup of your previous version
  (see [quick-update.md](quick-update.md)) and the manual way (download the new installer)
  always works.

## Reporting something that is not on this list

Help > Report a Problem puts everything useful (version, Windows or Linux version, graphics card,
recent Fission 180 messages) in one place, with your name and folders removed, and lets you look at
it before anything goes anywhere. More in the [README](../../README.md#tell-us-what-broke).
