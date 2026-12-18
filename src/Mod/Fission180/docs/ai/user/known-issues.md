<!-- A copy of docs/fission180/known-issues.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Known issues in Fission 180 0.1.0-beta.4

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
  of the body again after every change; removing it needs a change inside FreeCAD and a full
  build, so it is planned for a full release, not a patch.
- **A design without components shows no Origin in the browser after its only body is
  deleted** (until you make the next body). A design with components keeps its Origin.
  *Workaround:* Undo the Delete, or start the next sketch: its body brings the Origin back.
- **English only.** Fission 180's own screens, menus and messages are in English; there are no
  translations yet.
- **The SHEET METAL and PLASTIC tabs** are still the least used so far. A few of Fusion's options
  are not there yet (for example Corner Closure's Smooth and Straight Line bend transitions
  and 3-bend corners, and a closed Brake Form lofted flange needs a Rip before it lays flat; a
  Lofted Flange is its own command, not a Type of the Flange dialog). Design Advice takes a few seconds on a big part
  (about 5 s for a plate with 400 holes) and runs again after each change to a checked body.
  The details are in [parity/sheet-metal.md](parity/sheet-metal.md),
  [parity/sheet-metal-flat.md](parity/sheet-metal-flat.md) and
  [parity/plastic-2.md](parity/plastic-2.md).
- **Simulation has Fusion's Static Stress study only.** A study can hold several load cases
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
- **The ANIMATION workspace is new in this beta.** As in Fusion it moves components (a design
  of plain bodies is offered Create Components from Bodies in one click). Publish Video's MP4
  is at most 4096 x 2304 pixels (what Windows' players play). *Workaround:* for a larger
  video choose AVI or PNG pictures.
- **The MANUFACTURE workspace is new in this beta** and mills only. 3D Adaptive Clearing uses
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
- **Big robots open slowly.** A 300-part VEX robot takes about half a minute to open on the
  test machine (it took over two minutes in beta 2). Much of what is left is FreeCAD building
  a small axis marker for every body, which needs a change to the compiled program. On such a
  robot the browser can take a second or so to catch up after Ctrl+Z.
  *Workaround:* none needed; once open, hovering, joints and Drive Joints are quick.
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
- **Had the VR test version (Experimental: VR)?** It does not find 0.1.0-beta.4.5.0 by itself.
  *Workaround:* Preferences > General > Updates > **Updates from: Fission 180**, OK, then
  **Update now** ([quick-update.md](quick-update.md), "The VR line ended").

## Not built (yet)

- **Not all of Fusion's features.** Fission 180 covers the Design workspace: sketches, solid and
  surface modeling, patterns, components and joints, mesh, drawings, 3D printing, and more;
  the Simulation workspace's Static Stress study; Animation; and Manufacture's milling. It
  does **not** have Render (scenes, environments, rendered pictures), sculpting (T-splines),
  the other simulation studies (thermal, vibration modes, buckling, nonlinear, event, shape
  optimization), turning, multi-axis or additive CAM, thread milling, electronics, Generative
  Design, or cloud collaboration. Some options inside the tools that do exist are shown greyed
  out with the reason. For example, the Fillet options Setback corners, Curvature (G2)
  continuity and Asymmetric radius, and the Chamfer corner types Miter and Blend, need work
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
- **Export DWG needs a converter program** (LibreDWG, the ODA File Converter or QCAD) installed
  on the computer; with one, each sheet is its own DWG. *Workaround:* without one, take the DXF
  the dialog offers: AutoCAD and other DWG programs open it.
- **Fusion's keyboard layout is copied, not all of it.** The cheat sheet lists what works:
  [cheat-sheet.md](cheat-sheet.md).

## Where Fission 180 still works differently from Fusion

- **One of the book's rounds cannot be built**: a small round on a face that ends at modeled
  threads (the Pizza Cutter's Wheel Bracket), on the edges the threads run out through.
  *Workaround:* leave the edges next to the threads out, or make the round before the threads.
  (The Tesla Turbine's inlet round builds since 0.1.0-beta.4.5.1.) One-face threads do not
  change it: on the bracket the shank's thread is a Thread-tool thread, and the edge of the flat
  on the shoulder where it runs out is refused alone, all the flat's edges together too, with
  the old faces and the new alike (measured 2026-12-18); the tapped hole's thread is a Hole's.
- **A Hole's modeled thread has one face per turn** on each flank and on its root (a
  Thread-tool thread has one face per flank, root and crest, as in Fusion; one longer than 24
  turns has a few). So do threads saved before 0.1.0-beta.4.5.1; a thread rounded or chamfered
  where it runs out (the blend is built on the shaft under the thread and the grooves cut again)
  can have one face per turn after the blend. *Workaround:* Offset Face and Press Pull take the whole thread with one click;
  an old thread gets one face per side when One Face Per Side is ticked in its properties
  (steps after it made on its faces may need their faces picked again).
  *Core change, for the next full build (group 2):* in `src/Mod/PartDesign/App/FeatureHole.cpp`,
  `FeatureHole::makeThread` sweeps the profile along `TopoShape().makeLongHelix(...)` (one edge
  per turn) with `BRepOffsetAPI_MakePipeShell`, giving one face per turn. Build it the way
  `src/Mod/Fission180/fission180/thread.py` does (proved there, 2026-12-18):
  1. For each corner (r, z) of the thread profile, one B-spline helix for the whole length:
     degree 11, knots every half turn with multiplicity 9 (C2), least-squares fitted to the
     helix (about 16 samples per span; 1e-9 of the radius). All corners use the same
     parameters (s = turns from the start), so their poles line up. A taper: the radius grows
     with s.
  2. Each side of the profile = the ruled surface between its two corners' helices
     (`Geom_BSplineSurface`, degree 1 across, the helix's knots along): exactly the swept
     side, ONE surface per side (per 24 turns at most).
  3. For the booleans, cut each surface into one face per turn, each starting at angle 0 (the
     cylinders' seam), and sew them (`BRepBuilderAPI_Sewing`) with the two end faces into the
     groove solid. A face of many turns made the booleans lose whole grooves (M33, M36).
  4. After the cut, join the faces that share a surface with
     `ShapeUpgrade_UnifySameDomain(shape, true, true, false)` and `KeepShapes(the vertices of
     the B-spline faces)`, so edges stay one turn long: BRepGProp samples an edge at 61 points
     at most, and an edge of many turns measures volumes wrong (13 % on 40 turns).
  5. The crest (the bored cylinder, cut by its seam once a turn): put each piece on a ruled
     surface between the helices where the crest meets the flanks (exactly on the cylinder,
     a little wider than the crest), same edges (`BRepTools_ReShape` / `replaceShape`), then
     step 4 joins them into one face.
  6. Keep holes saved before as they were (a property, as the Thread step's `OneFacePerSide`):
     later features refer to the old faces.
  Checks to port: `Fission180Tests/headless/thread_faces_check.py` (face counts, the face
  spans, volumes against the ISO 68-1 formula within 2e-5).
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
- **A Box, Cylinder, Sphere, Torus, Coil, Pipe or Gear that goes into two bodies cuts only the
  one it goes into most** (Revolve, Sweep, Loft and Extrude cut every body in their way).
  *Workaround:* make a second one for the other body, or use Extrude.
- **The AI tools' steps on the Front plane grow towards the front** (their help says so: a
  positive distance goes along -Y there); the dialogs go away from you. *Workaround:* ask the
  AI for the side you want ("towards the back", or a negative distance).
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
it before anything goes anywhere. More in the [README](../../README.md#reporting-problems-and-ideas).
