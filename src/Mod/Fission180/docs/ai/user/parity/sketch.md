<!-- A copy of docs/fission180/parity/sketch.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: the SKETCH workspace (outline 7.5)

Source: Fusion's documented behaviour and everyday use. Not yet checked against Luca's own
screen captures (outline 2.4). Implemented in `src/Mod/Fission180/fission180/sketch_*.py` on top of
FreeCAD 1.1.4's Sketcher. Status: **first pass + QA pass, not yet signed off**.

## 3D curves held by constraints and dimensions (gap G-63, branch parity/sketch-3d, 2026-12-22)

Why Fission 180 solves these itself, how, and the limits: `docs/fission180/dev/hunt-reports/sketch-3d.md`.
Sources: the method names of Fusion's programming interface (addCoincidentToSurface,
addLineOnPlanarSurface, addLineParallelToPlanarSurface, addPerpendicularToSurface,
addDistanceBetweenLineAndPlanarSurfaceDimension), seen in search results only (Autodesk's help
cannot be opened from the sandbox); the forum on Extrude ("always perpendicular to the plane the
sketch is on": Sweep is the way along a line). **Guess** where marked. All of it with 3D Sketch on in the
palette, in a sketch that has 3D curves.

| Fusion | Fission 180 |
|---|---|
| A 3D line takes typed values | Boxes at the line: length, angle in the drawing plane (from its first axis), rise out of that plane; Tab goes on, Enter places. Typed values hold: a Length; Parallel to an axis when it runs along one; else the angle (**Guess**: Fusion's own boxes) |
| Sketch Dimension on 3D curves | D: a line's length; two points (right-click: Aligned, Along X, Y or Z); a point and a line, plane or face; two parallel lines; the angle of two lines or of a line and a plane; an arc's radius, a circle's diameter. Its box takes formulas and `Name = value`; Change Parameters lists it; a size set already is driven (in brackets); right-click > Toggle Driven |
| Constraints in 3D | Coincident (points, a point on a line, arc, plane or face, a line on a flat one), Parallel and Perpendicular (lines, planes, flat faces, edges), Horizontal/Vertical (along the nearest of X, Y, Z: **Guess**), Collinear, Tangent (at shared ends; a line touching a circle), Equal, Midpoint, Concentric, Fix/Unfix. The sketch's planes are the small squares at the first pick. One that cannot be, or says a thing again, is refused, names what is in its way and lights it |
| Fillet between 3D lines | MODIFY > Fillet on the corner: move or type the radius. Tangent at both ends, a radius dimension, the corner kept as a point. A flat sketch line at the corner becomes a 3D line first (a flat curve cannot end where a 3D arc says) |
| Arcs | CREATE > Arc > 3-Point Arc: start, end, a point on it or the radius typed. On the sketch plane it is an ordinary sketch arc |
| Tangent handles of a 3D spline | Pick the spline or one of its points: grey handles; drag a dot and the handle is made; Delete on its end takes it away. A handle can be constrained and dimensioned like a line |
| Moving a point | Its triad: arrows, three plane squares, the point itself (as seen); typed distance, Tab for the next axis. What is constrained follows; a held point says so |
| Fully constrained | The palette's "left to define" and the padlock count the 3D curves |
| Sweep, pipe and loft rail along them | As before, and they follow every dimension. Extrude has no direction in Fusion: Sweep with Orientation Parallel along the 3D line does it |

Second round (2026-12-22):

| Fusion | Fission 180 |
|---|---|
| Symmetry between 3D curves | CONSTRAINTS > Symmetry: two points, lines or arcs, then the line or the plane between them (about a line: turned half round it) |
| Curvature at a 3D spline's end | CONSTRAINTS > Curvature: the spline and the line, arc or spline it joins; it starts along it and bent as much |
| Intersection Curve ("intersecting the selected sketch geometry with the selected faces or other sketch geometry"; not two curves of one sketch: Autodesk help) | Built by branch parity/sketch (`sketch_intersection.py`, its own section); here also: a plane as what it meets, and a part moved later |
| Spun Profile (geometry, axis, tolerance, flip: Autodesk help) | CREATE > Project / Include > Spun Profile: bodies, Next, the axis (one of the sketch's own, an edge, a round face, another sketch's line). Purple curves that close a profile; follows the body (`sketch_spun.py`). An axis beside the plane is always moved onto it. Bodies only: single faces are not offered. A line of the open sketch itself cannot be the axis |
| Project to Surface, Along Vector: an edge, a face, a sketch line or a construction line gives the direction (Autodesk API `Sketch.projectToSurface`) | The panel's Direction button; without it the sketch's normal. The result is drawn before OK |
| A part moved after the sketch: "the projected geometry will compute before the component is moved" (Autodesk staff, forum) | What a sketch takes from another component follows its changes, not its later moves; included again, it is taken where the part is now (`sketch_places.py`) |
| Offset of a curve on a curved face, or in a 3D sketch | Neither in Fusion (Autodesk: Offset takes flat sketch curves only) nor here |

Files: `sketch3d_solve_core.py` (solver), `sketch3d_constrain.py` (document), `sketch3d_marks.py` (what is
drawn, the value box), `sketch3d_tools.py` (the tools); AI tool `sketch_in_space`. Tests:
`test_sketch3d_solve_core`, `sketch3d_constrain_check.py`, scenarios `sketch3d_typed`,
`sketch3d_constraints`, `sketch3d_shapes`, `sketch3d_uses`.
## AutoConstrain, Intersection Curve, sizes on projected edges, Suppress (2026-12-22)

Autodesk's pages could not be opened from the sandbox; what they say is taken from search excerpts
(**Excerpt**). **Guess** where nothing said it.

| Fusion | Source | Fission 180 |
|---|---|---|
| CONSTRAINTS > AutoConstrain: result tiles, each with how many constraints and dimensions it adds and whether the sketch is fully constrained then | Excerpt: Autodesk help "Automatically constrain and dimension your sketch" | `sketch_autoconstrain_ui.py`: a panel with one to three results (Sizes then places; Symmetric, when the drawing is; Measured from the datum), the one with the fewest dimensions first and lit; results that say the same are shown once |
| The result is seen before it is accepted | Same | The lit result is drawn over the sketch (sizes with their values, a word on each curve it holds, a dot where points are joined). Nothing is in the sketch until OK, one undo step |
| The datum: a point selected first, or set from a tile | Same (More > Set Datum) | A point selected first, or a click on a point while the panel is open; a click elsewhere: the origin again. A picked datum gets its own place from the origin (**Guess**) |
| Modify Geometry, with a tolerance (slider and custom) | Same | A box (off) and a number, 0.1 mm, up to 5: nearly level lines, ends that nearly meet...; never more than a tenth of a curve's own size. When the drawing has such places the panel says so |
| Finish with AutoConstrain in the Finish Sketch menu: closes the sketch and runs it | Same | FINISH SKETCH > Finish with AutoConstrain: the results are chosen while the sketch is still open, OK closes it. Nothing missing: it just finishes |
| Which relations and sizes it picks | Not published | Fission 180's own rules (`sketch_autoconstrain_core.py`), tried in FreeCAD's solver on a hidden copy: only what takes freedom away and moves nothing is kept. What the sketch has stays |
| Splines | Not found | Their ends are held, the middle stays free; the panel names the spline. "Fix splines and ellipses in place" holds the whole curve (**Guess**) |
| Project / Include > Intersection Curve: the 3D curve of a sketch curve with curves of another sketch, or faces; two curves meet where each is stretched along its sketch's normal; not both in one sketch | Excerpt: Autodesk help "Project and include geometry in sketches"; Forum "Intersection Curve from two splines", "Project a sketch along a curve to another plane" | `sketch_intersection.py`: an "Intersection Curves" object of the sketch (as Project to Surface's), linked to both; one curve can be deleted or freed (Break Link). Drawn as soon as both are picked. Edited by a double-click in the browser (**Guess**: how Fusion edits it was not found) |
| A size between things that cannot move is a driven dimension | Autodesk (over-constrained sketches) | Two parallel projected edges take one too (they were refused) |
| A size from a projected edge stays on its own side of it, however far the edge moves | What Fusion does; no page found (**Guess** for a circle that touches the edge: the same) | `sketch_sides.py`: a hole 12 mm inside a plate's right edge is 12 mm inside a plate half as wide too. FreeCAD's solver took the nearest of the two places, outside. Dragged across the edge by hand, it stays there |
| A size from an edge of a whole projected face stays on that edge when holes or corners come and go in the face | The same | `projected_curves.py`: known by what made the edge, not by its number in the face |
| A size whose projected edge is gone | Fusion keeps the sketch and warns (forum: "cached geometry") | The sketch stays as it is, yellow: "2 sizes or ties went with an edge of the part that is gone...". Undo, or a size given again, ends it. When the edge comes back while the design is open, so does the size, with its formula |
| Suppress turns off the steps that lose what they refer to | Autodesk (Suppress Features); **Guess** for the face under a Move | A sketch or plane stays on when its face is there without the suppressed step: always for a Move or a Scale (whatever stands on the faces and edges they carried); for another step when the part before it has the same flat face and every edge the sketch projected. The very face a Press Pull moved: the sketch goes back to where the face was, and returns with the step |

Tests: units `test_sketch_autoconstrain_core`, `test_sketch_autoconstrain_freecad`,
`test_sketch_intersection_freecad`, `test_projected_dimensions_freecad`, `test_sizes_kept_freecad`,
`test_suppress_sketch_freecad`; scenarios `sketch_autoconstrain`, `sketch_intersection_curve`.

## Careless clicks (2026-12-22, `hunt-reports/sketch-workflows.md`)

| Fusion | Source | Fission 180 |
|---|---|---|
| Ctrl+Z inside a tool ends the tool first, then undoes | Autodesk forum (excerpt) | On purpose not the same: the shape begun goes, the tool stays, finished shapes are untouched; a line chain loses its last line |
| Which thing a click beside several takes | **Guess** | A sketch curve before an axis it crosses, up to 10 pixels off; a curve before a grid crossing farther away; a point before a dimension's line |
| A typed circle size | **Guess** | Written beside the circle |

Tests: scenarios `stranger_*`, unit `test_sketch_infer_core`, headless `sketch_profiles_check`.

## Include 3D Geometry keeps its place in space (Luca, 2026-12-17)

Luca: "when I'm making a 3D sketch, it would be cool to be able to project a surface that's
outside the original sketch plane. That way I can connect two faces together in a sketch."
Reproduced in FreeCAD 1.1.4 without Fission 180: a sketch on XY, FreeCAD's Project tool (what
Include 3D Geometry ran, as reference curves) on a top edge 10 mm up and on a slanted chamfer
face: the edge came in at z = 0, the face as its flat shadow. Sources: Fusion's documented
Project / Include menu (research notes: "Include 3D Geometry (edges, work geometry, sketch
curves brought in as 3D)") and its 3D Sketch box ("lines and splines take points off the
sketch plane by snapping to body vertices"). **Guess** where marked.

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| Include 3D Geometry brings picked edges and vertices into the sketch where they are in space, linked (purple, they follow the model), no profile; Project flattens onto the sketch plane | Both flattened: Include 3D Geometry ran FreeCAD's Project tool with reference curves | A click on an edge, a corner or a face (its edges; **Guess** that Fusion takes a face) that leaves the sketch plane is taken before FreeCAD's tool sees it (`sketch_tools_ui._Include3DClicks`) and kept where it is, in the sketch's **Included Curves** (`sketch_include3d.py`): a companion of the sketch like Project to Surface's Projected Curves (listed under the sketch, shown, hidden and deleted with it, part of its timeline step, hidden by Show Projected Geometries, saved and opened again), a parametric feature linking the picked elements, drawn in the projected purple a hair in front of the part so it shows over the edge it came from. Faces, edges and corners of other bodies and components too (linked directly). One undo step per click; the same element again adds nothing. A face gives its outline (no seam line, no pole). Project (P) still flattens |
| (Geometry in the sketch plane) | Reference curves of the sketch (FreeCAD's external geometry) | Unchanged: FreeCAD's tool takes the click, the sketch's own reference curves, no profile (**Guess**: Fusion may let included curves in the plane make profiles; Fission 180 kept what it did) |
| Include 3D Geometry needs no 3D Sketch box (the box is for the line and spline tools) | (no 3D) | Same: works with the box off. With 3D Sketch on, 3D Line and 3D Spline snap to the included curves' ends, middles and centres, and to their edges; a point placed on an included point is tied to it (`sketch3d_core.include_tie`; the 3D curves link the Included Curves, so they recompute after them): a 3D line joins a point of one face to a point of another and follows them when the part changes |
| Included geometry follows the model | FreeCAD's naming loses some elements when a part changes, for its own projections too (an upright edge or a top corner of a pad made taller: "?Edge5", see Known gaps) | An element whose name FreeCAD lost is found again where it was (since 2026-12-18 by the rule every step uses, `refind.py`: the same kind, facing the same way, and only when there is no doubt which one it is; before, the element at its old number, which after a renumbering could be another one); otherwise its curves stay where they were (as FreeCAD keeps a lost projection), with a line in the Report view; picked again, it is linked again in its place (ties kept) |
| The AI tool (`sketch_project`, kind `include_3d`) | Flattened | The same rule: what leaves the sketch plane comes in at its place (the answer says how many, "in its Included Curves") |

### Second round (Luca's rule of 2026-12-17: every gap found gets fixed)

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| A sketch edited from the timeline: the timeline rolls back to it, so only what was made before the sketch exists, and anything shown can be projected or included | The GUI already showed the sketch's body as it is at the sketch (`sketch_ui.show_design_at`), so a click took the step before the sketch. But Include 3D Geometry refused an element of a step built on the sketch ("built on this sketch") even when that element was older; and the AI tool took its selectors on the body's newest step: on Sketch2 of Extrude1 > Sketch2 > Extrude2 it saw the boss's seam line as a fifth upright edge, include_3d refused the front face ("Extrude2 is built on this sketch") and project failed (a cycle through Extrude2) | `sketch_external.at_sketch`: an element of a step of the sketch's own body made after the sketch's place (one that uses the sketch, or comes later in the timeline), or of the body itself, is taken from the step shown at the sketch (`sketch_external.design_step`, moved there from `sketch_ui` so the AI tools use it) when it is there unchanged; otherwise refused with a sentence ("... is made or changed after this sketch in the timeline, so it does not exist yet where the sketch is"). The AI's `_model_picks` take the sketch's own body as it is at the sketch: include_3d links Extrude1, project works |
| A click on one sketch curve selects it; Delete deletes that curve only | Included curves could only go all together (their row in the browser): FreeCAD's open sketch selects nothing but its own curves, a click on an included curve cleared the selection; and FreeCAD's Delete, given one, would delete the whole object | `sketch_curve_picks.py`: while no tool runs, a click on an included curve or corner (or on a 3D curve, or a 3D point that stands alone), when nothing of the sketch itself is under the pointer, is taken before FreeCAD sees it and selects it (plain click replaces, Ctrl toggles, Shift adds; worked out on the screen, as the part's own edge lies under an included curve). Delete (the key, Modify > Delete, the marking menu: `sketch_mode.delete_in_sketch`) deletes the selected ones only, one undo step "Delete Sketch Curves": a face loses one edge, its other edges stay, each linked on its own; a 3D point tied to the deleted curve keeps its place, free; the other ties follow the new numbers. 3D curves too (`sketch3d.remove_curves`, the one rule `sketch3d_core.without` that the 3D Sketch's own Delete of a picked 3D line or point also uses: points no other curve uses go with them; with 3D Sketch on, 3D lines, splines and points are picked by the 3D Sketch layer itself) |
| Right-click > Break Link on projected or included geometry: the curves stay where they are and no longer follow the model | Not built | The sketch's right-click menu offers **Break Link** while included curves are selected (a right-click on one selects it first): one undo step; each becomes the sketch's own 3D curve where it is (`sketch_include3d.break_links`): a line, an exact arc or circle (3D Curves' new `Arcs`, through three points), any other curve a spline through points along it (closed and smooth for a closed curve; within 0.002 mm), a corner a 3D point that stands alone (`LonePoints`). A 3D point tied to it keeps its place and is shared with the new curve (Fusion keeps them joined) |
| Include 3D Geometry takes work points and work axes | Clicks went through construction points and axes to what is behind | A construction or origin point or axis under the pointer is included whole (linked: it follows when the construction moves): a point; an axis as a line across the solid of its body as FreeCAD draws it, a tenth past each end (50 mm each way with no solid). In the sketch plane: the sketch's own reference curve (FreeCAD's). A plane: still looked through (**Guess**: Fusion's Include 3D Geometry brings nothing in for a plane). The AI: include_3d `work` (ids) |
| Project's flat (purple) curves: Break Link | No Break Link (deleting one edge of a projected face alone came on `develop` the same day: `sketch_auto_project.delete_projected`) | Break Link (the same right-click menu; a right-click on a projected curve selects it): `sketch_external.take_curves` splits a face's link into one link per edge (`sketch_auto_project.split_link`), then each taken curve becomes the sketch's own curve where it is, with the constraints on it (a construction curve when it made no profile: Include 3D Geometry's reference curves in the plane), and no longer follows; the face's other edges stay projected. One undo step |
| (Show Projected Geometries off while including) | A new Included Curves object showed anyway until the next sketch change | Hidden at once |

Not built in the second round (the third round below built the first three): single curves
of Project to Surface's and Isoparametric Curve's objects deleted one by one; the AI tools for
deleting one included curve or Break Link; other bodies made later in the timeline still showed
while an earlier sketch was open and could be included. Still not built: dimensions and
constraints to included curves (FreeCAD's solver is flat); 2D sketch tools snapping to included
points off the plane (**Guess**: Fusion's 2D tools stay on the sketch plane).

### Third round (2026-12-18)

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| A sketch edited from the timeline: the whole timeline rolls back to it, every body and component shows as it was there, and what was made later cannot be picked | Only the sketch's own body showed the step at the sketch (`sketch_ui.show_design_at`); other bodies showed their newest step (a Chamfer made after the sketch), bodies, components, sketches and construction geometry made later showed, and a click on them included them | While the sketch is open (`sketch_external.rolled_away`, through the sketch's TempoVis, so Finish Sketch, or opening another sketch, puts every object back as it was shown): every other body shows the step it had at the sketch's place (`design_step(sketch, body)`, also for a multi-body extrude's hidden steps), nothing when it had none yet; a body a later step uses up (a later Combine's tool) shows again; components, sketches, construction geometry and other steps made after it are not drawn (a component made later from a body that was there before stays). Picks match: an element of another body's later step is taken from its step at the sketch when it is there unchanged, anything else made later is refused with the reason (`at_sketch`, `later`: also construction points and axes); the AI's selectors on `of` take that body as it was at the sketch ("Nothing solid of Body2 exists yet where Sketch7 is in the timeline ... Use a sketch made after it, or move Sketch7 after it"). A body the person hid stays hidden. **Guess**: a captured component move made after the sketch is not undone while it is open (Fusion would) |
| A sketch's own curves are drawn while it is open, whatever made them | FreeCAD's edit hides everything that depends on the sketch, so a sketch opened again drew none of its 3D, included, Project to Surface or Isoparametric curves | Drawn while it is open (`sketch_companions.show_while_open`; their eye no longer follows the sketch object FreeCAD hides while it is open); Show Projected Geometries still hides the projected ones |
| Delete one projected curve of Project to Surface or Isoparametric Curve; Break Link on it | Only the whole object (its row in the browser) | A click selects one curve (`sketch_curve_picks`), Delete deletes only it, right-click > Break Link makes it the sketch's own 3D curve where it is (`sketch_surface_curves.py`, one undo step each). The object keeps, hidden, how many curves each source gave and which were taken out: the others stay and follow; a Project to Surface source whose curves all went leaves its list; one piece of a curve Along Vector cut in two can go alone; changing the object's settings (another type or direction; another direction, mode, distance or count) brings every curve back; the last one deleted takes the object; saved and opened again they stay out |
| (Show Projected Geometries off) | A click where a hidden included curve was still selected it | Hidden curves are not picked |
| The AI: delete one projected or included curve, Break Link | Not offered | `get_sketch` lists the projected curves (`projected`: index, type, what they come from, whether they make profiles) and the kept 3D curves (`kept_curves`, named `IncludedCurves.Edge2`); `sketch_delete` takes `projected` and `kept`; the new tool `sketch_break_link` (projected become the sketch's own curves, kept the sketch's own 3D curves) |
| An included axis is as long as the solid it is drawn across, and follows it | Sized by its body's newest step (also one made after the sketch), and not recomputed when another body changed (nothing tied the curves to it) | Sized by its body as it is at the sketch's place (`sketch_include3d.size_step`), and linked to that step (hidden `SizedBy`), so a change of it lengthens or shortens the axis; when the step at the sketch's place becomes another one (the timeline changed), the link follows (`follow_sizes`, after every recompute, `timeline_ops.settle`) |

Tests (real FreeCAD 1.1.4): headless `sketch_include3d_more_check` (unit
`test_sketch_include3d_more_freecad`, 74 checks: the timeline places of later bodies,
components, sketches and construction geometry, each body's step at the sketch, what is shown
and hidden while it is open, picks taken from the earlier step or refused, the AI's `of`;
Project to Surface curves deleted one at a time with undo / redo, following their sketch
curves, Break Link, Along Vector's two pieces, Isoparametric circles deleted, settings bringing
them back, the last one taking the object, an older object set up again; the AI's get_sketch,
sketch_delete and sketch_break_link and their refusals; included axes sized at the sketch and
following the sketch's own body and another body; save / reopen); scenario
`sketch3d_include_more` (real clicks: an earlier sketch opened from the timeline shows the
design as it was there, a click where a later body stands brings nothing, another body's face
comes from its earlier step, Esc / Ctrl+Z / Ctrl+Y keep the view, Finish Sketch and opening
another sketch put every object back exactly; a Project to Surface curve clicked and deleted,
undo / redo; an Isoparametric circle broken from its link with a right-click; hidden curves not
picked; a sketch opened again draws its 3D, included and projected curves).

Tests (real FreeCAD 1.1.4): headless `sketch_include3d_check` (unit
`test_sketch_include3d_freecad`, 59 checks: in or out of the plane, every curve exactly where its
source edge is in a moved and turned component, a pocket built on the sketch refused, a 3D
line tied to two included points, the part made taller and the file reopened: curves and line
follow, lost names found again or kept, the AI tool, an older design opens as it was); unit
`test_sketch3d_core.Include3D`; scenarios `sketch3d_include` (real clicks: two faces of two
bodies at 10 and 25 mm, 3D Sketch off; an edge in the plane still the sketch's reference
curve; 3D Line from a corner of one to a corner of the other, tied; browser, eye, the purple
showing over the part's edges; the part made taller and Ctrl+Z) and `sketch_options` (the
upright edge, Show Projected Geometries). Second round: headless `sketch_include3d_edit_check`
(unit `test_sketch_include3d_edit_freecad`, 66 checks: the timeline, the AI on an earlier
sketch, one curve deleted with ties kept or freed and undo / redo, a 3D line tied to an included point following it while the sketch is open (`sketch3d.follow_sketch`), Break Link of a line, a
circle, an ellipse and a corner, work points and axes (and the AI's `work`), 3D curves
deleted, save / reopen, Project's flat curves: one deleted and one broken with their
constraints); unit `test_sketch3d_core.ClosedCurves`; scenario `sketch3d_include_edit` (real
clicks: a construction point and axis included, a click selects one included curve and
Delete deletes it, Ctrl+Z / Ctrl+Y, a right-click > Break Link, the parts changed, an earlier
sketch edited from the browser includes its body's face, save / reopen, P then one projected
edge deleted and one broken from its link).

## Wave 7, sketch-c: the merged sketch area and what was left open (branch `sf/book-sketch-c`, 2026-11-11)

Sources: **Autodesk** (help, blog, API reference, a community manager on the forum),
**Forum** (other forum answers), **Book** (the report quoting the book), **Guess**.

| Fusion | Source | Fission 180 |
|---|---|---|
| A dimension from a point, line or circle centre to a centerline is the diameter, written with the diameter sign | Autodesk help "Sketches in Fusion"; Forum "Make a diameter-dimension in a sketch" | Inside the one Sketch Dimension tool (`sketch_dimension_tool._centerline_diameter`): a Distance to a hidden mirror point, drawn with the sign (`sketch_dimension_signs.py`). Revolve takes the centerline as its axis (sketch-a) |
| Right-click before placing a dimension: Aligned, Horizontal or Vertical; the dimension keeps that orientation | Autodesk blog "Mastering Sketch Dimensions: 5 Essential Right-Click Tricks", "QUICK TIP: Aligned Dimensions" | The three entries lead the right-click list while a length follows the pointer (`Dimension.force`); a radius, an angle or a distance to a line has no such entries |
| `Width = 12` typed in a dimension names that dimension; the name "does not show in the original sketch where it was created but will appear in the parameter table" | Autodesk support article (search excerpt); Autodesk tutorial ("L1=20") | The dimension that made the name keeps being it: a number or formula typed into it later sets the parameter (`sketch_named_dimensions.py`); the box says so. A dimension that only uses a parameter is unlinked by a number (Guess: as any formula) |
| A parameter name typed into a value box while drawing; `Name=value` makes the parameter (Autodesk's lesson "Create parameter based sketches": L1=20 typed into the rectangle's box) | Book (Metric Bolt, Drone); Autodesk forum "Parameter on the fly feature not working with sketch tools" (it is meant to work); Autodesk | Every drawing box: Fission 180's own (a bare name, no "="), and FreeCAD's Line / Rectangle / Circle / Arc / Ellipse / Slot / Polygon boxes through a text box over them (`sketch_field_names.py`). Any letter typed into an empty box starts a name, an existing parameter's or a new one (`Width=5mm`, also `Hgt=Wid/2`); in FreeCAD's boxes only a letter that started an existing parameter did until 2026-12-18 (known issue: the first `Width=5mm` of a design ran as tool keys). The rule: `sketch_draw_core.letter_starts_name` / `field_key_starts_name` (unit tested); scenarios `sketch_value_new_params` (Line, 2-Point and Center Rectangle, Center Diameter Circle, 3-Point Rectangle; the Parameters dialog; undo; save and open), `book_sketch_c_names` |
| Snap to Grid is on by default; the pointer goes from one grid crossing to the next | Lynda / LinkedIn Learning, "Snap to grid and incremental move": "By default, Snap to Grid is enabled ... it snaps to the grid's intersection" | `sketch_infer` setting `GridSnapFull` (on): every free point lands on the nearest crossing of the lines drawn |
| The snap follows the minor lines | Autodesk forum: "major lines at 5 mm with 20 subdivisions in order to snap your sketch geometry every .25 mm" | The lines FreeCAD draws are the minor lines (major / subdivisions; adaptive: the finest drawn) |
| Sketch geometry comes before the grid | Autodesk forum "Points won't snap to grid if placed on a line": "the line is in the sketch and has snap priority over the grid" | An end, middle, centre, crossing, curve, guide or typed value is taken first; the grid only places what is left free |
| How far a click moves: to the nearest crossing, however far (the sources above); how far apart Fusion's adaptive grid draws its lines on the screen: **not confirmed** (the claim "Fusion's lines are closer on the screen" of book-sketch-c has no source) | Checked again 2026-12-18 (known issue "Snap moves a click up to half a grid spacing"): the move to the nearest crossing is Fusion's, so it stays. FreeCAD's adaptive grid draws its lines 15 to 75 screen pixels apart (`GridSizePixelThreshold` 15 times Minor Subdivisions 5), so a click can move by up to about 37 pixels just after the grid gets coarser. Not changed: a finer grid is a guess and moves where every older scenario's clicks land. Once Fusion's spacing is known it is one preference (Sketcher's `GridSizePixelThreshold`, which `sketch_infer._grid_size` already reads, so the snap follows what is drawn) |
| "Auto project edges on reference": snapping, constraining or dimensioning to an edge or corner of the model projects it (purple); with it off nothing outside the sketch can be snapped to | Autodesk forum "Can no longer snap to geometry when drawing a sketch", "How do I turn object snap on?" | `sketch_reference.py`: the click of a drawing tool (FreeCAD's and Fission 180's own), the picks of the constraint tools and of Sketch Dimension; same body, another body or another component (`sketch_external.project_across`). Preference Design > "Auto project edges on reference". A seam (where a round face meets itself, or two faces of one surface meet: the Saturn V's thruster) is no edge, as in Fusion: not drawn, a click there is a click on the face and projects nothing; P on a round face adds its outline without its seam (2026-12-18, `seam_lines`). P on one of two faces of one surface (the Saturn V's half cones) brings in the outline of the whole face Fusion shows, not each half with the join down its middle (FreeCAD's own projection of the half did: `seam_edges.outline`, `sketch_mode.seam_click`, and for another body `sketch_project_across`); Project, Include 3D Geometry and Intersect take a click on a seam as one on its face. Whether Fusion's Project of a curved face also adds its silhouette (FreeCAD's does, for a face it projects whole) is not known here: Autodesk's pages were out of reach |
| ...its default | **Not confirmed.** Forum, 2019: a moderator "suspected the last update changed that setting to default to off"; the book parity report (Opus's memory): "off by default". No Autodesk page states it | **On** (the book's steps dimension and snap to model edges, and Sketch Dimension projected already). One line in `prefs_core.py` / `sketch_reference.enabled` to flip |
| "Scale entire sketch at first dimension": "the sketch geometry is automatically scaled when the first dimension is added" | Autodesk API reference (`isSketchScaledWithFirstDimension`); Forum "Tip: scaling SVG import to precise dimensions" | `sketch_first_dimension.py`: the value typed into the box of the dimension Sketch Dimension has just placed scales everything about the sketch origin when it is the sketch's first size and nothing is fixed, projected or a spline. Preference Design > "Scale entire sketch at first dimension" |
| ...its default | **Not confirmed.** Forum threads of people surprised by it ("No auto-fit after first dimension", "Dimension entry zoom out": a community manager: "this option will disable the auto-scaling"); a 2019 course switches it on by hand | **On** |
| The view fits when the scaled sketch leaves the canvas | Autodesk community manager, "No auto-fit after first dimension" | `SketchSession.show_all_if_outside` |

### Decisions for Luca

- **The grid snap** is now Fusion's (every free point on a crossing of the lines drawn). FreeCAD's
  adaptive grid draws its lines 15 to 75 pixels apart, so a click can move by up to half of
  that; Fusion's lines are closer on the screen. Untick Snap in the Sketch Palette for none.
  The scenarios written before run with sketch-a's 8 pixel pull (`GridSnapFull` off, set in
  the test harness); `book_sketch_c_grid` tests the default.
- **The two preference defaults** above are on; Fusion's are not documented. Say the word
  and they are flipped (the scenarios written before run with "Scale entire sketch" off).

### Not built, or still different (sketch-c)

| Fusion | Why not |
|---|---|
| A sketch pattern's glyph next to the original instance; double-click it to edit (Autodesk help "Create a rectangular sketch pattern": "double-click the Rectangular Pattern glyph next to the original instance") | Built (2026-12-18): section "A sketch pattern stays a pattern" below, its second table |
| A slot's end onto an arc's middle; the origin when a later point passes over it | Not reproduced or changed in this session (the midpoint snap itself is narrow now: a middle is taken within about 5 pixels, and FreeCAD's own "within a twentieth of the line's length" rule no longer applies; Guess for the pixel number) |
| World axis colours in a sketch on the Front / Right plane | Not looked at |
| A sketch made before wave 7 keeps FreeCAD's helper circles and labels | Not built: only new shapes are tidied |
| One edge of an Auto-projected face deleted | FreeCAD removes the face's whole reference: all its edges go (they stay deleted). What it needs: re-add the kept edges as edge references and carry their constraints over |
| The control frame follows a control point during the drag | It is redrawn at the release: the sketch's own curves change only then; during the drag only FreeCAD's Coin points move |
| A spline's points on the grid | FreeCAD's spline tool keeps its own grid rule (a fifth of the spacing): a point moved after its click breaks the finished spline (sketch-a's trap) |
| A hover mark on a model edge before it is projected | The edge is projected at the click; nothing lights up on the hover |

## Wave 7: the book parity report, drawing / snapping / selecting / display / undo (branch `sf/book-sketch-a`, 2026-11-11)

Source: `docs/fission180/dev/research/book-parity-report.txt` (Opus 5.5 working through
*Mastering Autodesk Fusion, 2nd ed.* in 0.1.0-beta.3.3.9 with real mouse and keyboard). Every
item was reproduced in FreeCAD 1.1.4 with input through the X server itself (the XTEST
extension, `Fission180Tests/gui/x_input.py`: keys really held, Qt working out the double-click)
before anything was changed. Evidence labels: **Autodesk** (help, blog, API reference, staff
on the forum), **Forum**, **Course**, **Book** (the report quoting the book), **Guess**.
autodesk.com is only readable through search excerpts from the sandbox.

| Fusion (evidence) | Fission 180 before | Fission 180 now |
|---|---|---|
| A plain click selects, replacing the selection; Ctrl adds what is not selected and removes what is; Shift only adds (**Autodesk** "Selection in Fusion"; `parity/selection.md`) | FreeCAD's sketch toggles on every click: a plain click on a second curve added it; **Ctrl+click selected nothing** (reproduced) | `sketch_select.py`: FreeCAD still handles the click (its drag starts with the same press); right after it the selection is set to Fusion's result, read from FreeCAD's own selection messages (what its selection says is lit under the pointer can be stale). Ctrl+click: the view shows a pointing hand while a button is down, which Fission 180 took for a running tool; the release then went through the inference's "Ctrl frees the point" path with the pick radius shrunk to nothing (`SketchSession.drawing_cursor`). While a tool runs its clicks are the tool's (a constraint tool started first still takes two plain clicks). `book_sketch_a_select` |
| A double-click on a curve selects its chain, also in a command's selection (**Course** "Selecting sketch chained entities"; **Book**: Circular Pattern, "double-click a line of the triangle") | Outside a tool it worked (the report's "selects and deselects" was inside Circular Pattern: the second click of the double-click was a click like the first) | `DrawTool.chain_double_click`: in the Objects selection of the patterns, Mirror, Move/Copy and Scale a double-click takes the chain; one more click drops one curve |
| Grid snap: the pointer snaps to the grid's intersections; it only acts on "free" points, an inference to other geometry wins (**Course** Lynda "Snap grid incremental move"; **Autodesk** community manager). Grid Settings: Major Grid Spacing and Minor Subdivisions (**Autodesk**) | Fixed 50 mm / 5 gave FreeCAD a line every **50** mm (FreeCAD's `GridSize` is the distance between two lines); FreeCAD snaps a coordinate within a fifth of the spacing of a line: a click 8 mm (40 px) off the X axis landed on it (reproduced: this is the report's "snap is far too strong") | `sketch_grid.py`: Fixed is major / subdivisions (a line every 10 mm). A grid line pulls within `GridSnapPixels` (8) on the screen and never more than FreeCAD's fifth of the spacing (`sketch_infer_core.grid_snap`, `grid_capped`): a coarse grid pulls no harder than a fine one. **The report's claim that Fusion "places them where clicked" is not what the sources say**: Fusion's snap puts every free point on a grid intersection. Fission 180 keeps a snap by nearness (FreeCAD's grid lines are 15 to 75 px apart, a full snap to them would jump by centimetres); documented difference. A spline's points and tools the inference does not know keep FreeCAD's own rule. `book_sketch_a_line` A, B |
| An inch design's grid is in inches (**Guess**, follows from the design's units) | Metric: 10 mm, 2 mm, 50 mm | The adaptive grid starts from one inch in a design in inches or feet (1 in, 0.2 in, 5 in); `sketch_grid.spacing_for` (unit tested; applied when the sketch opens) |
| Lines are inferred level, upright, perpendicular, parallel, tangent; **no 45 degree inference**, and nothing a snap shows becomes a dimension (**Autodesk** blog "Mastering sketch constraints", **Forum**) | A line within 4 degrees of 45 snapped there (Luca's wish, 2026-10-16) and got a driving **Angle** constraint: the next dimension came out driven "(13 mm)", Parallel was refused as redundant (reproduced) | The snap stays (exactly 45 degrees, its glyph); nothing is added after the click (`DiagonalConstraint`, off). `book_sketch_a_line` C: two such lines take a Parallel |
| Line: "the line continues from point to point until you click an existing sketch object or the check"; the tool stays on (**Forum**, an Autodesk answer: "this was a UI choice") | The same since 3.2.1; a line through the bare origin goes on. **The report expected the chain to go on over existing geometry: Fusion ends it there** (in the report the origin was also the polygon's centre: existing geometry) | Unchanged, and no longer silent: "Line: this chain ends on the geometry it met. Click to start the next line." `book_sketch_a_line` E |
| Line: "pause over an end point, then click and drag to create an arc segment tangent to the previous segment" (**Autodesk** help "Create lines in a sketch", blog "Sketching tangent arcs") | Built since 2026-10-13, but a press that came inside the double-click time after the click (a hand does not wait) was a double-click: it ended the chain (reproduced: "no arc") | The press on the chain's end goes to the arc gesture; only a release without a drag ends the chain. The chain's point follows the arc's end. `book_sketch_a_line` D |
| Undo inside a sketch takes back one thing at a time (**Forum**: "you can undo all the changes"); whether one Undo too many leaves the sketch: **Guess** (the report says Fusion stays in the sketch) | Ctrl+Z past the sketch's first step deleted the sketch (camera turned away, Redo brought the curves back but not the open sketch); Ctrl+Y with nothing to redo **finished the sketch** (found here); one Ctrl+Z took back a line's constraints and left the line | The step that made the sketch (or, editing an old sketch, the design's last step) is put back at once and the sketch stays open, with a note (`SketchSession._count_undo`, `_back_into_sketch`). FreeCAD's "Add Auto-Constraints" step goes with the shape's step for every tool: one Ctrl+Z per drawn line. Undo / Redo with nothing to do never "make way" by finishing what is open (`commands.NOTHING_TO`). `book_sketch_a_undo` |
| A finished sketch stays shown until a feature uses it (**Book**) | Hidden when its making had been undone and redone while it was open (FreeCAD brings it back hidden and "restores" that at Finish Sketch) | `sketch_mode._show_finished`: a sketch shown when it was opened is shown after Finish Sketch. `book_sketch_a_undo` F, G |
| A polygon shows its lines (**Guess**: no source found; SolidWorks shows a construction circle); an ellipse is made of a centre, a major axis and a point, its axes drawn as construction lines (**Autodesk** help "Sketch ellipses", **Forum**); a fit point spline shows the curve and its fit points, a control point spline its control frame (**Autodesk** help) | A hexagon: two dashed circles, a dashed spoke, a cloud of "= 14, 15, 16" labels; a fit point spline: its control polygon, control circles, "= 37, 39, 41"; an ellipse: two focus points, its rotation left free | `sketch_draw_helpers.py`: helper constraints go to the sketch's virtual space (not drawn, still solved); a circumscribed polygon's corner circle and spoke and a fit point spline's control circles to FreeCAD's hidden visual layer (the circle one dimensions stays, with the polygon's centre). FreeCAD's control polygon is off; `sketch_mode.ControlFrames` draws the frame of control point splines. An ellipse loses its focus points and one drawn level or upright is held so (the book's ellipse is then fully defined by its dimensions). Hidden curves are left out of Fission 180's snapping. `book_sketch_a_shapes` |
| "Auto project geometry on active sketch plane" and "Auto project edges on reference" (**Autodesk** API `FusionProductPreferences`; forum: the first projects all edges of the face a sketch is made on, the second projects an edge when one snaps to it). Defaults: not stated by any source found (**Guess**: the first off, the second on) | One preference under another name; deleted Auto-projected edges came back at Finish Sketch; Del on four selected projected edges raised three errors | The preference is called "Auto project geometry on active sketch plane" (default still on: Luca's wish of 2026-10-16). Deleted edges stay deleted (`sketch_auto_project.auto_curves_left`); Del removes each reference once (`sketch_mode._delete_projected`). "Auto project edges on reference" is **not built** (see below). `book_sketch_a_project` |
| Linetype Normal / Construction / **Centerline**: "the centerline geometry still contributes to the sketch profile"; a dimension between a profile and a centerline is a diameter; Revolve takes the one centerline as its axis (**Autodesk** help "Sketches in Fusion"; **Forum** "Make a diameter-dimension in a sketch", "Very basic Revolve questions") | No centerline: radii instead of diameters; a construction line opened the profile | `sketch_centerline.py`: a centerline is a normal line (profiles close on it: **the brief's "like construction" was wrong, the help says it bounds profiles**) listed in a hidden property and drawn on FreeCAD's dashed layer; the palette's Linetype has a Centerline button (selected lines, or the lines drawn from now on). A dimension to it becomes the diameter (a hidden mirror point across the centerline and a Distance to it). Revolve takes it as its axis by itself. `book_sketch_a_centerline` |
| The things to dimension are picked, then a click places the dimension (**Autodesk** help "Sketch dimensions"); the sketch's axes are no sketch curves (**Guess**) | FreeCAD's tool took a placement click on an axis or on another line for one more pick: a length became an angle (reproduced) | While a dimension follows the pointer, a click on an axis (one thing picked) or on anything (two picked) places it (`sketch_select_core.places_dimension`). `book_sketch_a_dimension` |
| Fit frames the design (**Autodesk**) | The Layout Grid (four view heights wide) was framed too: every Fit zoomed out further, a sketch-only design ended 24 m tall (reproduced through the grid's node) | The grid sits in FreeCAD's `SoSkipBoundingGroup` (`grid_ui.draw`). `book_sketch_a_fit` |

Settings added (`BaseApp/Preferences/Mod/Fission180/SketchInference`): `GridSnapPixels` (8; 0 =
FreeCAD's rule alone), `DiagonalConstraint` (off).

### Not built, or still different (wave 7)

| Fusion | Why not |
|---|---|
| Grid snap puts every free point on a grid intersection | Built by sketch-c (the section above) |
| "Scale entire sketch at first dimension" (preference, said to be on by default) | Built by sketch-c (the section above) |
| "Auto project edges on reference": snapping to an edge of the part projects it | Built by sketch-c (the section above) |
| A centerline dimension shows the diameter sign | Built by sketch-c (the section above) |
| A deleted single edge of an Auto-projected face | FreeCAD removes the face's whole reference (all its edges go); they stay deleted |
| The control frame follows a control point while it is dragged | It is redrawn when the drag ends (the sketch's curves change only then) |
| World axis colours in a sketch (the vertical axis blue on the Front plane) | Not built; both sketch axes are drawn in one grey in 3.3.10 |
| The midpoint snap as narrow as Fusion's triangle; a slot's end onto an arc's middle | Not changed in this wave (the snap reach is 8 px for every snap point) |

## Values past what fits stop at the limit (Luca's decision, 2026-10-21)

**This deliberately differs from Fusion.** Fusion refuses a value that does not fit (a
radius too big, a wall too thick, an angle too steep) with an error, and the dialog waits
until a smaller value is typed. Luca (2026-10-21): "limit edits to stop at that limit, so if
I want to chamfer something to the max I can quickly drag it without having to type
whatever obscure value the error spits out", and "add the functionality to any tool that
can give that sort of error". So in Fission 180 (shared helper `fission180/value_limits.py`):

- an arrow (or disc) dragged past the limit stops there, like the end of a slider; the
  preview shows that result and a blue note under the message says "Largest that fits
  here: 3.47 mm" ("Furthest that fits here" for a limit on the other side: a push into the
  part, a negative angle); OK works at once;
- a plain number typed past the limit is set to it and the note says so: "5 mm does not
  fit: limited to 3.47 mm" (the box keeps what is being typed and shows the limit once it
  is left);
- the limit is found once (a time-budgeted bisection), rounded toward the safe side to the
  box's precision (0.01 mm, 0.1 deg) and built once more to be sure; it is kept for the
  inputs it was found for (the part, the picks, the other values), so a drag never runs a
  search on every mouse move;
- a value from a formula or parameter ("width / 2") is never rewritten: the dialog keeps
  the explanation, with "Largest that fits here: ..." added, and OK waits.

In sketch mode: Fillet (the radius: the pointer far out or a typed number; Enter makes the
largest fillet that fits and the text by the pointer says so) and Chamfer between two
lines (Distance and Distance 2). Not held: the chamfer's angle and a chamfer between a
line and an arc (their refusals stay). `sketch2_fillet` B updated. Offset (2026-11-02):
an inner offset wider than the curves allow stops at the largest that fits (section
"Sketch Offset with Fusion's OFFSET panel").

**The largest sketch fillet or chamfer takes the curve whole** (2026-10-22, integration
fixes). In a sketch the limit is where the fillet or chamfer reaches the far end of a curve.
It is worked out exactly (not rounded to the box's precision, which left a sliver: a 30 mm
equal chamfer on a 17.1132 mm side was held at 17.11 and left a line of 0.003 mm), and a
value within the box's precision of it (0.01 mm) counts as that largest one too. The chamfer
line or fillet arc ends at the used-up curve's far end, joined to whatever met it there.
The note says "30 mm does not fit: limited to 17.11 mm" (typed) or "Largest that fits here:
17.11 mm" (pointer). A sketch that was fully constrained stays so; the chamfer's dimension
on the used-up side is a reference (the side fixes it). Scenarios `modeling2_sketch` (2),
`sketch2_fillet` (B). Since 2026-12-15 a used-up level or upright line goes, as in Fusion
(no construction line is left: section "Luca's sketch of 2026-12-15"); until then it
stayed whole as a construction line, and it still does when it is neither level nor
upright, or carries a parallel, perpendicular, equal or angle constraint (saying that
without it needs the line), and for a used-up arc.

## Luca's sketch of 2026-12-15: twin lines, construction legs, the fillet clamp

Source: Luca's sketch "Sketch" (design Untitled), read live with get_sketch: lines 0 and 4
one line twice ((50,0)-(100,0)), construction lines 7/11, 8/12, 9/14, 10/13 in identical
pairs, normal/construction pairs 25/28 and 26/27; fillets asked for R2 at the top
(y 220-224) came out R1.980075 with 0.02-0.04 mm stub lines (29, 31, 32, 34, 39), ends at
y = 219.999849 against 220.0 and an Angle of -179.995665 degrees on line 30 where
Horizontal was meant. Fusion's fillet leaves no construction lines, only the arc and a
virtual corner point. Headless `sketch_twins_check` (unit `test_sketch_twins_freecad`, 114
checks on shapes like his), unit `test_sketch_used_up`, `test_sketch_mirror_core.Twins`,
`test_sketch_fillet_core.SeveralCorners`; scenario `modeling2_sketch` (2) updated.

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| A sketch fillet leaves the arc tangent to the trimmed curves (and a virtual corner point), no construction lines | A fillet (or chamfer) that used a line up (the largest radius, or two fillets meeting on a side) left the line whole as a construction "leg" from the meeting point to the old corner | `sketch_used_up.dissolve`: a used-up level or upright line goes; its ends are taken over by what stays there (the arc's end, the next curve's end, the corner point), which stay level / upright to each other; an arc tangent to its end keeps its centre square to that direction; two arcs meeting on a used-up side are tangent to each other; its length dimension measures between those points (name and formula kept). Anything already said is left out (no redundant constraint). A line it cannot speak for (slanted, parallel, equal, an angle) stays as before |
| Two fillets on one side: their arcs meet in one point when the side is used up (no stub) | `largest_shared` kept 1 % of a shared side back: R2 on a 4 mm side became R1.98 (R1.980075 on his drifted one) and left 0.02-0.04 mm stubs; the near-degenerate stubs let the solver drift ends by 1e-4 mm | Exact: a radius that fits (to rounding, `sketch_fillet_core.EXACT`) is kept exactly as asked; past it, the exact limit, a round number when it is one (`exact_limit`: 2, not 1.99999999998); the used-up side goes. The panel's note says "Largest that fits here: 2.00 mm" |
| Mirror makes copies of the objects about the mirror line | A curve already symmetric about the line (the bottom (50,0)-(100,0) about x = 75), or one whose counterpart was there already, got a copy on top of it: a twin (a normal copy on a construction counterpart: a normal/construction pair) | `SketchMirror._landed` (`sketch_mirror_core.twin_of`, within a micron): no copy of such a curve; it is tied to its counterpart (Symmetric, checked), one that is its own image keeps its ends symmetric (a point, a circle's centre: on the line); a construction counterpart under a normal copy becomes normal |
| A rectangle drawn on an existing edge shares it (**Guess**: no second line in the profile) | FreeCAD's rectangle and the 3-Point Rectangle drew their side as a second line over the edge (with Coincident ties at both ends: redundant) | `sketch_used_up.absorb` after FreeCAD's 2-Point / Center Rectangle (`sketch_infer._absorb_twins`, glued to its undo step) and the 3-Point Rectangle (`DrawTool.absorbs_twins`): a side the edge holds whole goes, the corners sit on the edge (on its ends where they meet them), level / parallel / perpendicular move to the edge, a length to the corners. Never a normal side onto a construction line |
| Parallel to a level line is level | Offset of a fixed (Block) original turned Parallel into an Angle measured off the original (a hair off level: -179.9957 degrees) | `sketch_offset_build._absolute`: Horizontal / Vertical for a level / upright original |
| A line drawn along an existing line does not lie on top of it (**Guess**, as the rectangle: one line per stretch of an edge) | The Line tool (FreeCAD's line with Fission 180's chain), the Midpoint Line, the Edge Polygon and the AI's `add_to_sketch` / `sketch_draw` lines and rectangles drew a second line over the stretch they shared with a line already there | `sketch_used_up.merge` (after the shape, glued to its undo step; the AI: in the call's step): a new line the older line holds whole goes (as the rectangle's side); one running on past an end of it is cut back to that end in place (`sketch_modify_tools.cut_back`, Trim's cut back: its constraints stay, its length dimension measures from the point that stays), joined there and kept in line with it (Parallel only where the solver needs it); one running past both ends keeps its two pieces outside it. Lines of one kind only: a normal line never gives way to a construction one, and a construction line along an edge is a guide of its own (as Trim keeps it); a rectangle's construction side the edge holds whole still goes. Left as drawn (and said, for the AI) when a cut would drop one of its dimensions, it holds equal / symmetric ties, or the sketch would come out worse (a redundant or conflicting constraint, a curve moved). Headless `sketch_loose_ends_check`, scenario `sketch_rectangle_on_edge` (C, D) |
| Paste always adds: the copy lands on its original, then it is placed | Before this fix (dev-next only, never released): Ctrl+V after the Line or a rectangle tool had run added nothing, because the twin rule took the copy, lying on its original, for a line the tool had drawn there (the last command run was still Line); an AI copy or pattern onto a line already there went the same way | `sketch_infer._absorb_twins` merges only what the drawing tool itself committed (`tool_commit`: committed while the inference sees the tool running); Ctrl+V ends that tool's record first (`sketch_mode.paste`), as FreeCAD's paste ends the tool. Headless `sketch_paste_check` (unit `test_sketch_paste_freecad`), scenarios `sketch_qa` (E), `sketch_paste_move` (B), `ai_sketch_open` (B) |
| Trim, by the AI too | The AI's `sketch_trim` ran FreeCAD's own trim: on Luca's twin pair it tied the new end to the twin (redundant), deleted and re-added the line's constraints and left the twin whole | `sketch_modify_tools.trim_at`: the curve picked as a click picks it (the drawn one of two on top of each other), trimmed by the click's own code (`trim_piece`: twins too, each new end tied only where the solver accepts it, refused rather than leave a redundant or conflicting constraint); the answer says what each curve is now. Headless `sketch_loose_ends_check` |
| A chamfer's angle is in degrees | The AI's sketch chamfer (`sketch_modify` kind chamfer) passed its angle (degrees, as the catalogue says) to the tool as radians: 45 was refused ("between 0 and 90 degrees") | Converted to radians as the panel's Angle box does. The 3D chamfer took degrees already (checked) |

Not changed here: a copy that only partly overlaps an existing line (a line across the
mirror line off-centre: still copied); `create_sketch`'s own shapes (a new sketch: nothing
there before them); a Midpoint Line only partly along an existing line (its middle is tied
symmetric to its own ends) stays as drawn.

### The independent verifier's round (2026-12-16): the tab at R2, free legs, one numbering, a D's two corners

Source: the verifier's checks on Luca's tab (a 60 x 220 profile with a 4 mm tab, fully
dimensioned, DoF 0), an AI polyline and a D shape (a line and an arc that start together and
end together). Headless `sketch_fillet_tab_check` (unit
`test_sketch_fillet_tab_freecad`), unit `test_sketch_used_up.FreeLeg`,
`test_sketch_explain_core`, scenario `sketch_bad_constraints` (A, B, C).

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| The fillet radius typed is the radius made, and its dimension drives; a dimension the sketch now fixes otherwise is driven (shown in brackets, not driving) (**Guess** from Fusion's driven dimensions; a used-up line's own dimension goes with the line) | R2 on the tab's 3 or 4 corners uses its 4 mm sides up, and their dimensions then said the radius again: the AI refused it ("The sketch became invalid (conflicting constraints)", it was a redundancy), the Fillet tool's OK made it with the Radius redundant (#33). R1.9, or 2 corners, worked | The radius drives: one Radius, the other arcs Equal to it; each dimension they now fix (the tab's width and heights) becomes a reference, with its value shown (`sketch_used_up.let_drive`: a dimension is redundant when switching it off leaves the degrees of freedom as they were; FreeCAD names one constraint of a redundant set, so its count cannot tell). The pointer and the AI's answer name them ("Dimensions #14 (4 mm), #15 (4 mm), #16 (4 mm) are now references: the radius sets them"); a formula on one no longer drives it (FreeCAD keeps none on a reference) and that is said too. Only when no dimension gives way does an Equal go or the radius become a reference (as before); and a radius held at the largest that fits (R3 typed, R2 made) is no radius anyone asked for: the dimensions keep driving and the radius follows them (a reference), as before. The AI and the tool make the same sketch. Chosen over dropping the dimensions: they measured between the old corner points, which stay, so the value stays readable |
| A refusal says what is wrong | Every invalid sketch was "conflicting constraints" to the AI | `sketch_actions._invalid`: conflicting, redundant, partly redundant or broken, with the constraints' numbers from 0 and in words |
| No construction lines after a fillet | A used-up side with no Horizontal / Vertical (an AI polyline, an AI polygon) stayed as a construction leg ("it holds more than a direction") | It goes too (`sketch_used_up.plan_why`): the arc that runs along it sets its direction, a second arc there is tangent to the first, and the old corner points that only marked where it crossed the next curve (a construction point tied to it and one other curve, nothing else) go with it. It stays, and the pointer, the AI's answer and the log say why, where that would drop a real constraint: parallel / perpendicular / equal / an angle / a tangent to another curve, or an old corner point a dimension measures from or that lies on a circle (a Fission polygon's corner): only the line keeps that point where its sides met. A shape rounded all round (every side of a hexagon used up) goes too (a line that stays is tried again once the others went) |
| One numbering on screen | FreeCAD's Sketch Edit line "Redundant constraints: (34)", counted from 1, next to the palette's "Redundant constraint #33" | FreeCAD's Sketch Edit box with that line is hidden while the palette is there (`sketch_palette.SOLVER_LINE`; without the line it was two bare icons, Update and settings, under the palette all the time). The palette's note says all that line said, from 0: conflicting, broken, redundant, partly redundant constraints (a click: in words beside the pointer, highlighted), "The solver found no solution", "N left to define" (a click selects the curves and points that can still move, as FreeCAD's link did) or "Fully constrained". FreeCAD's "Empty sketch" is not repeated |
| Sketch Fillet rounds either corner where two curves meet, a D's (a line and an arc joined at both ends) too, in any order (Autodesk "Sketch modification tools": pick a vertex, or two curves) | A D drawn the natural way (the line up, then the arc round to the right: both start at the bottom corner) could be rounded at its bottom corner only, or at the top once the bottom was rounded: at the top first, the Fillet tool said "the sketch did not take the fillet (the report says why)" and the AI refused ("FreeCAD's sketch fillet only rounds the corner where they start"); a crescent of two arcs the same. FreeCAD's fillet takes the first joint of the two curves it finds, start to start first. Found while checking it: a lens of two equal arcs got the fillet asked for at one tip at the other tip (the arcs were pulled there); a clockwise arc (mirrored, imported) could not be filleted ("Not able to fillet"); and in the Fillet tool a click on a D's second corner dropped the first (the two corners are of the same two curves) | Every corner, in either order, by clicks or by the AI, one at a time or together (`sketch_fillet_tool`): the two curves go to FreeCAD's fillet in the order that finds the corner asked for; when they start together and end together, the start of one is moved 1e-6 mm along its own line or circle for FreeCAD's joint search only (`part_starts`; the fillet is the same, the start joined again after); FreeCAD's arc is put where the preview showed it when it lies elsewhere (`settle`); a clockwise arc is first turned anticlockwise (the same arc; its constraints and the solver read it the same: `anticlockwise`); the tool tells corners apart by where they are. Exactly the radius asked for, tangent, the line's own dimensions kept (measured from the old corner points), nothing redundant, the degrees of freedom not more, one undo step. Headless `sketch_arc_fillet_check` (`d_shape`, `twice`; unit `test_sketch_arc_fillet_freecad`), scenario `sketch_fillet_corners` (F, G). Not changed: a fillet at a slot's smooth joint is refused, as before (there is no corner). A corner of a line and an arc tied to another point (Coincident with the origin) lost that tie: fixed the same day (below, "The sketch Chamfer on a D, and corners tied to other points") |

Not changed: FreeCAD's fillet drops the Equal constraints of the lines it trims
(`SketchObject.cpp`, "Equal length constraints are dicey ... let the user notice the
underconstraint"), so a Fission polygon's sides lose their Equal at a filleted corner (the
degrees of freedom go up); that was so before. The sketch Chamfer keeps its own rule: a
chamfer distance the sketch already fixes is the reference (one corner at a time; nothing is
left redundant).

### The sketch Chamfer on a D, and corners tied to other points (2026-12-16)

Found while fixing the sketch Fillet on D shapes (the row above). Source: the verifier's D (the
line (0,-8) up to (0,8), the arc about (6,0), R10, both drawn from the bottom corner: they start
together and end together), a rectangle and a D pinned at a corner. Headless
`sketch_chamfer_d_check` (`clicks`, `both`; unit `test_sketch_chamfer_d_freecad`: 71 of 352
checks fail on the code before, all 366 pass now) and `sketch_corner_pins_check` (unit
`test_sketch_corner_pins_freecad`: every tie, fillet and chamfer, AI and tool, dragged
afterwards; 73 of 443 checks fail before, all 521 pass now), scenarios `sketch_chamfer_panel` (J, K) and `sketch_fillet_corners` (H).

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| Sketch Chamfer cuts the corner picked (Autodesk "Add chamfers to sketch geometry": a vertex, or two lines; Fission 180 also cuts a line and an arc, sketch-2), so either corner of a D, in any order | A click told the Chamfer tool which two curves meet, not which corner: on the verifier's D a click on the bottom corner cut the top one, and a click on its second corner dropped the first (corners were compared by their curves). Only the AI said which corner it meant (`corner_hint`) | The point clicked picks the corner (`sketch_chamfer_tool._set_corner`, `sketch_chamfer_core.line_arc_corner(near=)`), a corner point selected before the command too; corners are compared by where they are (`_same_corner`): a click on the other corner moves the chamfer there, on the picked one drops it, and the hover shows which (red: a click drops it; lit: a click picks it). Each corner in either order, every type, exactly as asked, nothing redundant, the degrees of freedom not more, one undo step; both corners in one AI call |
| A Distance and angle chamfer keeps its angle (**Guess**: Fusion keeps a chamfer's dimensions) | The angle is FreeCAD's Angle named by the line's far end (the end only says which way the line runs). Cutting that end later (a chamfer or fillet at the line's other corner: the D's other corner, a rectangle's side) deleted it, in Fission 180's own cut of a line and an arc and in FreeCAD's fillet of two lines (`transferFilletConstraints`): one more degree of freedom | Kept as it was (`sketch_fillet_tool.end_angle`, through `from_corner`; `hold_end_angles` / `angles_back` around FreeCAD's fillet of two lines). An angle dimensioned at a corner of two lines stays through a fillet there too |
| A corner tied to another point or curve keeps that tie on its virtual corner after a fillet or chamfer (**Guess** from Fusion keeping references to the virtual sketch point) | FreeCAD's fillet of a line and an arc (`SketchObject::fillet`: `delConstraintOnPoint`) and Fission 180's own chamfer of them deleted every tie of the corner; only distance dimensions moved to the old corner point (2026-12-15). A D pinned to the origin at its corner came loose: 2 more degrees of freedom, it could be dragged off the origin. Two lines joined only through the origin (each end Coincident with it) got that tie twice on FreeCAD's corner point: redundant (the AI refused: "it would leave the sketch invalid"; the tool left it flagged) | The ties go on the old corner point (a construction point on both curves), as the distances do (`sketch_fillet_tool.from_corner`, `readd_at_corner`): Coincident with another point, PointOnObject on another curve, a point-to-point Horizontal / Vertical, Symmetric (the set FreeCAD's fillet of two lines keeps on its corner point). Two ends tied to one point keep one tie (`same_tie`; `drop_repeated_ties` on FreeCAD's corner point). The point is made before FreeCAD's fillet, so the corner stays held while FreeCAD solves (a pinned D free to slide along its line had slid 1e-5 mm). The degrees of freedom as before, nothing redundant; dragged, the corner stays on the origin, the line or the point |

Not changed: a D with nothing tied or dimensioned at the corner still moves about 1e-5 mm while
FreeCAD's fillet solves it (it is free to move; FreeCAD's solver, as before).

### The independent verifier's round on 0.1.0-beta.4.4.2: Mirror onto curves there, a trimmed twin

Source: the verifier's checks on 0.1.0-beta.4.4.2 (a 60 x 20 rectangle mirrored onto its own
other side; an outline with a level top and bottom; a rectangle's bottom with a twin, trimmed
at a line across). Headless `sketch_twins_check` (mirror onto the rectangle's other side, an
outline's other half, a side the dimensions hold, a mirror that cannot be tied) and
`trim_twins_check` (J: three kinds of twin, by a click on either line and by the AI, a middle
piece), unit `test_sketch_mirror_core.TiesToCurvesThereAlready`,
`test_sketch_trim_core.TwinKeptOnItsEdge`.

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| A mirror image that lands on a curve already there is tied symmetric to it: dragging one side moves the other (**Guess** from Fusion's Symmetry constraints between a mirror's copies and originals) | No copy (no twins since 4.4.2), but no tie either: the left side of a rectangle (Horizontal / Vertical) mirrored about its centre line left DoF 6 at 6 and the answer was just "Done"; on an outline with a level top and bottom 1 tie of 3 was kept. A Symmetric of two points on a level line about an upright line says the line is level a second time (FreeCAD: redundant beside its Horizontal), and every tie that did not fit was dropped. 4.4.1 made a tied twin copy instead | `sketch_mirror_link.link`: the ties are tried one by one, each kept only when the solver takes it with nothing redundant and it takes a degree of freedom away, until the sketch has lost what all of FreeCAD's own ties together would take (a redundant one counted once). First FreeCAD's own: a Symmetric of each pair of mirrored points (an Equal for arcs and circles); a point on the mirror line: joined to its image and held on the line (PointOnObject). Then, for a Symmetric that did not fit, an Equal of the two lines (with the other ends Symmetric that mirrors them; not for a line along the mirror line, where an Equal holds nothing across it). Last, FreeCAD's constraint substitution: the Symmetric takes the place of the Horizontal / Vertical / Parallel / Perpendicular it says again (the line between the two points first; never a dimension, a named constraint or one on the mirror line); that line stays level, the Symmetric says so. A curve that is its own image the same way. The rectangle: DoF 6 -> 5, the top's Horizontal replaced by the Symmetric of the top corners; the outline: 12 -> 8 (Symmetric, Equal, Symmetric for the bottom's Horizontal). The pointer and the AI's answer say it: "Curve 1 was already there (the mirror image of curve 3), so no copy was made: tied symmetric (Symmetric); a Horizontal that would now say the same twice was taken out", or "already held symmetric by the sketch's own constraints", or "could not be tied" |
| Trim of an edge with a curve lying along it: the edge the user sees is trimmed and stays where it was (**Guess**: Fusion leaves no twins) | Both lines were cut, but a twin that was held on the edge (tied to both corners, or by a Horizontal and one corner, or one end on the edge) was afterwards held only by its new end on the line across: it could swing or lift off the edge (DoF 2 -> 4; the same trim without the twin 2 -> 3) | `sketch_modify_tools.trim_piece`: before the cut, which of the lines lying along each other the sketch holds on one another (`_held_pairs`: tying one onto the other would take nothing away); after it, what is left of them that still lies along each other is tied again where it can now leave: the loose one onto the one the solver fixes (or the one tied most to other curves: `sketch_trim_core.anchor_first`), its ends PointOnObject on that line (an arc: centre, ends, radius), only ties the solver takes with nothing redundant (`_keep_twins_on`). The edge's own new end stays tied to the line across only. A twin tied to both corners: DoF 2 -> 3, as without it; one with a Horizontal and one corner: 3 -> 4 (+1, as without it; its far end was free before and stays so); a shorter twin: 4 -> 4 (its start slid along the edge before, it is on the line across now). Dragging the twin's new end moves it along with the edge, never off it |

### A sketch pattern stays a pattern: edit it after OK; splines and ellipses tied (2026-12-17)

Source: the known issue "A sketch pattern cannot be edited after OK. Its copies stay tied to the
original, but there is no pattern to double-click and change. Copies of splines and ellipses are
placed but not tied." Headless `sketch_pattern_edit_check` (unit
`test_sketch_pattern_edit_freecad`: quantity 4 -> 6 -> 4, a line drawn from a copy's corner,
Ctrl+Z / Ctrl+Y, the original's dimension, Suppression, a circular pattern 4 -> 6 -> 3, a spline's
pole and an ellipse's size followed, save and reopen, a sketch saved before), unit
`test_sketch_pattern_core.EditAfterOK` / `SplinesAndConicsAreTied`, scenario
`sketch_pattern_edit` (real double-click on a copy, Quantity 6, OK, Ctrl+Z, Edit Pattern, Cancel;
since 2026-12-18 on the glyph, below).

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| A sketch Rectangular / Circular Pattern stays a pattern: its dialog opens again with the same objects, quantity, distances or angle and suppressed instances, and OK updates the copies (Autodesk help "Create a rectangular sketch pattern": edit from the pattern's glyph). Opening it by a **double-click on a copy** and by **right-click > Edit Pattern** on a copy are **Guesses** (the help names only the glyph; Autodesk's sites are blocked from here) | After OK the pattern was gone: ordinary curves and hidden ties; to change the quantity the copies had to be deleted and the pattern made again (or undone) | `sketch_pattern_record.py`: OK keeps the pattern in a hidden property of the sketch (`Fission180SketchPatterns`, one JSON record per pattern: kind, the dialog's values, the left-out copies, the directions or the centre, and the originals, each instance's copies and the hidden spokes by geometry id, so deleting other curves does not lose them; saved in the file, undone with its step). A double-click on a copy (`sketch_select.select_chain` asks first) or **Edit Pattern** in the right-click menu (`Fission180_SketchEditPattern`) starts the same tool on the record (`sketch_pattern_tool.edit`): the same panel, filled in, with the copies OK will delete shown struck out. OK (`_rebuild`, one undo step): the copies of instances still made stay the same curves, put exactly where their instance is now (so a line drawn from a copy's corner follows it), the ties of all are made again, instances no longer made (or left out) are deleted, new ones are added. Patterns the AI makes are kept the same way. A sketch saved before has no records: its copies stay as they are, nothing to edit |
| Copies of splines and ellipses follow the original (**Guess**: Fusion's pattern keeps every instance a copy of the original) | Placed but not tied: free to move, a later change of the original left them behind | Tied through FreeCAD's helper curves of the spline or conic (`sketch_pattern_ties`): a spline's control points (centre tied, Equal for the weight; the copy's own weight constraints taken off), an ellipse's or hyperbola's major axis (both ends) and minor axis (Equal), a parabola's focal axis, a conic arc's ends by one distance each (an end can only slide along its curve: `sketch_pattern_core.single_tie`). A spline or conic without those helpers gets them, hidden. Joined points are tied once by their freedom (`tie_groups`: a line ending on a spline's end follows the spline, no tie twice). DoF unchanged by the pattern, nothing redundant |

Not built here: a pattern of a pattern's copies is a pattern of its own (it is not taken in).

#### The glyph, Mirror, direction lines, trims, other Objects, older patterns (2026-12-18)

Source: the main session's follow-up list on the first round (every gap found gets fixed).
Headless `sketch_pattern_edit_check` (106 checks: the cases above and `direction_line_turns`,
`objects_change`, `trimmed_copy`, `old_design_recognised`, `mirror_edit`), unit
`test_sketch_pattern_core.EditCopyByCopy` / `OlderPatternsRecognised`,
`test_sketch_pattern_glyphs`, scenario `sketch_pattern_edit` (real double-clicks on the glyph, on a
copy, on the mirror's glyph; the right-click menu on the glyph).

| Fusion | Fission 180 before (the first round) | Fission 180 now |
|---|---|---|
| A pattern shows a glyph next to the original (Rectangular) or at its centre (Circular); double-click it to edit (Autodesk help, above). A double-click on a curve selects its chain (Course; the book) | No glyph; a double-click on a copy opened the pattern (a **Guess**) instead of selecting its chain | `sketch_pattern_glyphs.py`: Fission 180's own glyph (a frame with four squares; with six dots; with two triangles for a Mirror), its size kept on the screen, in the constraint glyphs' colour, hidden with Show Constraints and while a tool runs: beside the originals' lower left corner, beside the centre point, on the mirror line. A double-click on it opens the pattern (`SketchSession.glyph_clicked`), the right-click menu on it has Edit Pattern (`sketch_marking`); a double-click on a copy selects its chain again |
| Sketch Mirror (**Guess**: the help names no edit of a sketch mirror; kept as the patterns are, as the main session asked) | Not kept: curves and Symmetric constraints | `sketch_mirror_tool`: OK keeps it (record kind "mirror": Objects, Mirror Line, each copy or the curve its image landed on). Its glyph (or Edit Pattern) opens the MIRROR panel filled in; OK (`_rebuild`): the copies of Objects that stay keep their curves when the line is the same, an Object taken out loses its copy (or its ties to the curve there), one put in is mirrored; another Mirror Line mirrors them all again (new curves) |
| A rectangular pattern along a line follows the line (**Guess**: Fusion's pattern constraint is relative to its directions) | Tied by X and Y distances: turning the line left the copies | Along the sketch's axes still X and Y distances; along a line: hidden "legs" from each original point (one per direction) at a fixed angle to the direction line and of the pattern's length (`sketch_pattern_ties.Legs`): turn the line and the copies turn with it; DoF unchanged |
| (A trimmed copy: not documented; **Guess**) | The edit put the copy back whole over the trimmed one, the trim's piece stayed | A copy that is no longer its original moved (trimmed, extended) stays as it is while its instance keeps its place; when the instance moves it is made again whole, and the pieces the trim split off it go (`_changed_copies`) |
| (Other Objects in an edit: not documented; **Guess**) | Every copy made again: new curves, what was tied to them lost | Copy by copy (`sketch_pattern_core.object_plan`): copies of Objects that stay keep their curves and ties; an Object taken out loses its copies; one put in gets a copy in every instance |
| (Older patterns) | Patterns made before 4.5.1 could not be edited | Recognised from their hidden ties (`sketch_pattern_record.legacy`: X and Y distances between the same point of two curves of one kind, or the circular pattern's spokes and angles; a side tied only through its corners joined in) when every copy is exactly its original moved or turned and the dialog's values give exactly those places (Spacing; Full or Angle; gaps as Suppression); nothing is written until an edit's OK. One with a spline or ellipse (their copies were not tied then), along a slanted line or with copies to both sides is not offered: it stays as it is. Older mirrors are not recognised (their Symmetric constraints look like anyone's) |

### The second sketch bug hunt (2026-12-18): Trim and Break on splines and ellipses

Source: a bug hunt over splines, ellipses, conics, Text, Offset, Fillet / Chamfer, Trim,
Extend, Break and the solver's messages. Headless `sketch_hunt_check` (unit
`test_sketch_hunt_freecad`), scenario `sketch_trim_curves`.

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| Trim removes the piece of a spline or ellipse between the curves crossing it (Autodesk "Trim or extend sketch geometry") | Every piece was refused: "this piece cannot be removed without moving 10 other curve(s)": the curve's own control circles, fit points and axes (FreeCAD makes them anew or deletes them) were counted as other curves | `sketch_modify_tools._trim_piece` leaves the cut curve's own helpers out of the "nothing else moves" check |
| A trimmed or broken fit point spline keeps its fit points; an ellipse keeps its axes and their dimensions (**Guess** for the ellipse: Fusion's axes are construction lines of their own) | (once trimmed) what was left had no fit points or control points (nothing to drag) and an ellipse arc no axes; the dimensions on the axes went without a word (the ellipse's size came free). FreeCAD's split (Break) deleted a spline's points and left an ellipse's axes as loose dimensioned construction lines | `_helpers_before` / `_helpers_after`: each piece gets the helpers the curve had (`exposeInternalGeometry`), shown or hidden as they were (a fit point spline's control circles stay hidden), no focus points where Fission 180 had deleted them; the constraints on the old axes come back on the first piece, and axes Break left loose are tied to it again |
| A click on an ellipse's half trims that half | FreeCAD's trim stops at the ellipse's own axis ends: three quarters were left (once trimming worked), and an ellipse nothing crosses lost a quarter instead of going | `_trim_freecad` trims again what is left inside the piece (`_left_in_piece`); a closed spline or ellipse nothing crosses twice is deleted whole, as the preview shows |
| A curve's role (an ellipse's axis, a spline's control point) is known whatever happened before | After a trim that was taken back (refused), the helpers' own mark of their role read "None": the next trim or tidy found no fit points or axes | `sketch_draw_helpers.aligned_to` reads the role from the InternalAlignment constraint when the curve's own mark is lost |
| The AI's answer to a trim names the pieces | A spline's new control circles were listed as "curve 5 is the rest of it, a circle round..." | Helpers are left out; a curve FreeCAD makes anew "was cut and made anew" |
| Offset takes lines, arcs and circles (Fission 180's rule, see Known gaps) | The AI's `sketch_modify` offset of a chain with a spline left the spline out without a word: an open loop | Refused with the reason and the curve, as the Offset tool refuses it; since 0.1.0-beta.4.5.3 (the 2026-12-20 report: "splines cannot be offset at all") the AI's offset makes it, fixed in place (see Known gaps) |
| Offset's distance: + is outside a closed chain (**Guess** from the panel: Fusion's arrow starts outside a closed loop; Flip for inside) | (the AI's text) "+ on the side the chain turns to", which for a closed chain read as inside; the build put + outside | `sketch_modify`'s text: + outside a closed chain whichever way it was drawn, on an open chain on the right going along the first picked curve. The answer names the offset's dimension (index and d-name, the 2026-12-20 report had to provoke an error to learn "d169"); `set_sketch_dimension` takes the d-name and refuses a value or formula of 0 or less on an offset's dimension, saying to offset again with the other sign (a negative formula left the sketch failing to solve; in the program the dimension takes it, see "Sketch Offset with Fusion's OFFSET panel"); `get_sketch` lists each unnamed dimension's d-name as `parameter`. `sketch_hunt_check.case_offset_sign_and_dimension` |

Checked and found as they should be: Fillet and Chamfer (equal, two distances, distance and
angle) at the corners of a fully dimensioned rectangle (still fully defined, nothing redundant)
and Offset of that loop with its fillet and chamfers; a Chamfer where a line runs on smoothly
into an arc is refused ("there is no corner"); the solver's refusals name the constraints in
the way (a Horizontal on an upright side names the dimension it conflicts with; a dimension
that disagrees with another names it and offers to change it; one already true names the
constraint that makes it so); a conic's middle piece trims to two conics with their points;
construction toggle of a spline (its points go with it), Fix and Unfix of a spline; Explode
Text (the extrude of the text follows the letters, same volume; one undo brings the text back).
Not changed then (done in round 3, below): a closed fit point spline open at its first point;
Extend and Fillet of a spline.

### Round 3 of the sketch bug hunt (2026-12-18): Extend and Fillet of splines, the curvature comb, closed splines

Source: Autodesk help "Sketch modification tools" (Extend lengthens geometry to the nearest
extended intersection), the Fusion API (every spline has an extend method; a closed fitted
spline is also periodic; Open/Close Spline Curve on a fit point spline), Autodesk help
"Analyze curvature of edges" (right-click a sketch curve > Toggle Curvature Display, a Setup
Curvature Display dialog with Density, the teeth, and Scale, their length; the same command
hides it), Autodesk forum (a sketch fillet between a spline and a line works in the UI; a Break
of a spline "left two connected splines"). Headless `sketch_spline_check` (unit
`test_sketch_spline_freecad`), scenario `sketch_spline_tools`.

| Fusion | Fission 180 before | Fission 180 now |
|---|---|---|
| Extend lengthens a spline to the next curve | Refused: "only lines and arcs grow" | `sketch_spline_edit.extend`: the spline goes on as its last piece goes on (that span's polynomial continued: the old part does not move, the curvature runs on smoothly; **Guess** how Fusion's own continuation bends), to the nearest curve ahead, and stays on it (PointOnObject). The same spline: geometry id, control points, fit points, tangent handles and every constraint on them kept (moved with it). An end held by a constraint is refused with the reason |
| Sketch Fillet rounds the corner of a spline and a line or arc | Refused: "only lines, arcs and circles can be filleted" | `sketch_spline_edit.fillet`, from the FILLET tool and the AI: the arc's centre where the curves' offsets by the radius cross, tangent to both exactly (FreeCAD's own fillet of a spline is approximate: its arc missed the spline and the solver moved the line); the spline cut back as the same curve with its points and handles; what tied the corner is kept on the old corner point. Two splines: refused with the reason (**Guess**, not built) |
| A spline's tangent handles stay through Trim, Extend, Break and Fillet | (the handles are new, 2026-12-18) Trim and Break left the handle line loose: FreeCAD's trim and split remake the spline's poles | `_helpers_before` / `_helpers_after` and `sketch_spline_edit.attach_handles` put each handle back on the two poles beside its fit point on the piece that has it (the raised knot is kept); one whose fit point was cut away goes |
| Right-click a spline > Toggle Curvature Display: its curvature comb, Density and Scale set in a dialog; the same command hides it | Not built (INSPECT's Curvature Comb works on a body's edges only) | `sketch_curvature_ui`: the right-click entry, the comb (INSPECT's comb math), the CURVATURE DISPLAY box with Density and Scale (the comb changes at once). It follows the spline while one of its points is dragged (read from FreeCAD's own drawing of the spline during the drag). It lasts while the sketch is open: **Guess**, Fusion may keep it with the curve |
| A fit point spline closed by a click on its first point is closed and smooth all round (the API: a closed spline is periodic) | FreeCAD's tool left it open at that point with a kink (a Coincident between its last and first fit points); the AI's ended there too | `sketch_spline_edit.close_smooth` (the tool, right after it makes the spline) and the AI's `sketch_draw`: periodic, through the same fit points; what tied the first fit point to other curves stays |

Not changed, for Luca: a Break of a spline or an ellipse gives pieces that are separate curves
joined where they were cut (a spline's pieces each with their own points, about double the
degrees of freedom). The one source found (Autodesk forum: a Break of a spline "left two
connected splines") says Fusion's pieces are separate too; nothing says Fusion keeps them one
curve, so they are not tied further. Fusion's Open/Close Spline Curve (right-click) is not built.

## Luca's fourth round (patch 0.1.0-beta.3.3.4, `develop`, 2026-11-06)

Source: Luca on 0.1.0-beta.3.3.3 (four screenshots: Trim on a rectangle's top under a
control-point spline that ends on the line 15 mm short of the corner; after the trim the
line's new end sits left of the spline's end, the spline's last segment at another angle):
"THIS IS SUPPOSED TO BE CAD. IT HAS TO BE ACCURATE"; the check then Trim; "spline just does
not snap"; the Feature Options' selected type was orange. Scenario
`sketch_trim_after_spline` (his steps, on the Fission 180 AppImage), headless
`trim_accuracy_check` (unit `test_trim_accuracy_freecad`).

| Fusion (source) | Fission 180 before | Fission 180 now |
|---|---|---|
| Trim removes the piece between the crossing curves and moves nothing else (Autodesk "Trim or extend sketch geometry") | FreeCAD's `trim` stops at every curve, a spline's control-point circles too: the line was cut at the end pole's circle (x = 44 for a spline ending at 45) and its new end tied PointOnObject to that circle; the solve then moved the spline (reproduced headless on the AppImage) | Lines, arcs, circles: `sketch_modify_tools._trim_exact` splits at the piece's exact ends with FreeCAD's `split` (exact, its constraint transfer), deletes the piece (FreeCAD's delete keeps corners joined), joins each end left to the crossing curve: Coincident on that curve's end when it ends there (`cut_at`), else PointOnObject, the stale PointOnObject dropped. Other curves: FreeCAD's trim + leftovers. Every trim: `snapshot` / `moved_curves` (by geometry tag; a spline's knot points FreeCAD makes anew are matched by place) to 1e-6 mm, else `TrimRefused` (the undo step is aborted, a note says so). 40 headless checks: spline ending on the line, corner to corner, fit spline, circle between lines, dimensioned line |
| Spline points snap like every sketch point (ends, midpoints, centres, intersections, inference lines) | FreeCAD's spline tools were not in `sketch_infer_core.TOOLS`: no Fission 180 snap, dot or guide; only FreeCAD's 5-pixel pick | Kind "spline" (every click a point, no direction); a spline started another way is told by FreeCAD's spline panel; after each click the point / control circle centre is moved exactly onto the snap (`_spline_exact`, in the spline's undo step; no constraint of ours then: FreeCAD adds its own at the end, two would be redundant); once the spline exists its ends that snapped onto something get the right tie (`_spline_ties`: Coincident on a point, FreeCAD's PointOnObject on a line through it dropped; checked, redundant ones not added). A spline's control circles are no snap target for any tool (their quadrants and crossings mean nothing; a fit point snapped onto one broke FreeCAD's next spline) |
| Fusion's palette colours: blue for the current choice | The selected type was orange (#f5a142) | The theme's blue (#3fa9f5) |
| Any tool replaces the running one | Not reproduced (the ribbon button, T and the right-click menu start Trim after the check, with FreeCAD's tool making the spline and with Fission 180 making it) | `sketch_draw.run` and `give_way` also stop FreeCAD's tool when its spline panel shows (its pointer may not be on the view) |

## Luca's third round (patch 0.1.0-beta.3.3.3, `develop`, 2026-11-05)

Source: Luca on 0.1.0-beta.3.3.2 (Windows): OK in the right-click menu still lost the spline
and left its orange points; the green check vanished when the pointer went onto it (only
after that did OK work); no box selection in Mirror; Select in the toolbar closed the sketch;
"make some unique icons for the different sketch tools".

| Fusion (source) | Fission 180 before | Fission 180 now |
|---|---|---|
| OK in the marking menu, the check, Enter and Finish Sketch make the spline being drawn | "A spline is being drawn" was asked again at OK time from signs that can change meanwhile (the 3D view's cursor, the last recorded command, FreeCAD's tool panel); when one said no, the tool was ended as a cancel and the points stayed | `_spline_from` (the curve count at the spline's first click) and its loose points are the sure sign (`SketchSession.spline_drawn`); every exit (finish_tool, give_way, escape, Finish Sketch) uses it. Safety net `rescue_spline` (the check's 100 ms timer): no spline tool, no panel, no own tool for 3 ticks while its points are loose: the spline is made from them (one point: removed). Scenario `sketch_spline_luca` K (the tool forced unrecognised), L (FreeCAD's tool stopped behind Fission 180's back) |
| The check stays by the last point until clicked | Its place came from counted presses while the spline tool was recognised | Anchored on the spline's last loose point in the sketch. Scenario `sketch_spline_luca` J (pointer resting on it for 5 ticks) |
| A three-point fit spline's points are its own | FreeCAD 1.1.4 ties the middle point of a three-point spline with PointOnObject (no knot there), not InternalAlignment: it counted as loose (and could be taken into the next spline) | `sketch_spline.on_a_spline`; unit `test_sketch_spline` |
| Box selection: left to right takes what is fully inside, right to left what the box touches (Autodesk "Select objects") | The Mirror tool took the mouse: dragging did nothing | `sketch_mirror_core.boxed` (screen pixels, unit tested) with `sketch_select_core.box_plan` (Shift adds, Ctrl toggles); a dashed box shows. Scenario `sketch_mirror_dialog` H |
| Select ends the running command, the sketch stays open | Select closed the open dialog the way Finish does: the sketch was left | In a sketch, Select ends the tool and any pick in wait only. Scenario `sketch_mirror_dialog` I |
| Each tool type has its own icon | One icon per family | 22 original icons (`tools/fission180/icons_sketch_types.py`): the shape and, in blue, the points clicked; used in the ribbon, menus, marking menu and Feature Options (now icon and name). Fusion's icons are not copied |

## Luca's second round (patch 0.1.0-beta.3.3.2, `develop`, 2026-11-04)

Source: Luca on 0.1.0-beta.3.3.1, two screenshots (Trim on a rectangle's top under a
control-point spline: the red piece stops short of the corner; fit points left in orange
over a rectangle). Everything below was reproduced or checked on the released Fission 180
AppImage itself (not only on stock FreeCAD), scenario `sketch_spline_luca`.

| Fusion (source) | Fission 180 before | Fission 180 now |
|---|---|---|
| The spline being drawn is made by the green check / OK / Finish Sketch, however it was started | "A spline is being drawn" came from the last recorded command: the command search did not record, FreeCAD's own menus do not; then the green check belonged to the Line chain left on from before (its click ended the "chain", the spline went) and Finish Sketch dropped it; fit points stayed. Not reproduced on Linux with the menus: the state that loses it is how the tool was started | `_spline_tool()` also reads FreeCAD's tool panel (TaskSketcherTool shown, header "B-Spline ..."); the check prefers the spline over a Line chain; `_commit_spline` checks a spline came of FreeCAD's Esc, else `sketch_spline.plan/build` make it from the loose points (fit points: interpolated; control circles: their poles), ends re-joined, the points removed, FreeCAD's tool stopped and restarted; Esc removes the points of a cancelled spline even when they were outside its undo step (`_spline_from`: the curve count at its first click). Search records what it runs. Unit `test_sketch_spline`; scenario `sketch_spline_luca` F, F2, G, H |
| Trim removes the piece between real curves (Autodesk "Trim or extend sketch geometry") | Pieces were cut at every curve, a spline's control-point circles too (FreeCAD's construction helpers: Fusion's spline has none): 1 mm of the rectangle's top stayed at each corner; the preview (Fission 180's) and the trim (FreeCAD's `trim`) also disagreed | `sketch_build.internal_geometry` (InternalAlignment helpers) are neither cutters nor targets for Trim, Extend, Break; `trim_piece` removes what FreeCAD's trim left inside the previewed piece. `sketch_spline_luca` C |
| Command search finds a tool by its menu name | Only FreeCAD's command names: "Control Point Spline" ran "Toggle B-Spline Control Point Weight" | Fission 180's menu entries are listed by their labels; a full-phrase match ranks first (`search_core.score`). Unit `test_search_core` |
| Sketch Mirror: the MIRROR panel, Objects then Mirror Line, OK; Symmetry constraints (Autodesk "Mirror sketch geometry") | Click curves, Enter, then FreeCAD's Symmetry tool for the line, no panel | `sketch_mirror_tool.py` (panel, picks, preview, OK / Enter / Cancel / Esc); `SketchObject.addSymmetric`, copied constraints other than Coincident / InternalAlignment dropped, Symmetric / Equal ties as FreeCAD's own `addSymmetryConstraints` pairs (`sketch_mirror_core.ties`, unit tested), redundant ones left out. Preselected curves = Objects, Mirror Line active (**Guess**). Scenario `sketch_mirror_dialog` |
| Sketch Palette Feature Options: switch rectangle / circle (arc, polygon, slot, spline) types while the tool runs (Autodesk "Create rectangles", "Create circles", Sketch Palette reference) | None | `sketch_palette.FeatureOptions` from the SKETCH > CREATE submenus (`sketch_feature_options`, unit tested): the types as buttons, the current one lit, a click ends the running tool and starts that type. Fusion's own type icons are not copied: the type names are shown. Scenario `sketch_feature_options` |

## Luca's polish list (patch 0.1.0-beta.3.3.1, `develop`, 2026-11-04)

Source: Luca's message of 2026-11-04 with a screenshot of Fission 180 (a control-point spline
over a profile, a line drawn down at 90 degrees onto the bottom line: no mark at the corner).

| Fusion (source) | Fission 180 before | Fission 180 now |
|---|---|---|
| Finish Sketch (the green check) while a spline is drawn: the spline is made, as with Enter (Luca: "it should also work when pressing the checkmark ok") | Every SKETCH command first ends the running tool (`give_way`, "another tool replaces it"), which drops a half-drawn spline as Esc does; and the spline test (`_spline_tool`) asked whether the *last* command was a spline tool, which by then was Finish Sketch. The spline vanished, its poles / fit points stayed in the sketch as loose construction circles and points | Finish Sketch does not give way (`_SketchCommand.gives_way`); `finish_sketch` runs `finish_tool` first (Fusion's OK): FreeCAD's spline is made from the points clicked, Fission 180's own tool makes what it can (`on_finish`: conic, Offset, Project to Surface, 3D Spline). `recent.running_tool()` looks past Finish Sketch (recorded before it runs). Scenario `sketch_spline_ok` G (fails on the old code: 4 loose circles) |
| One Ctrl+Z takes a spline back | Two: FreeCAD records the constraints of the spline's ends as their own step "Add Auto-Constraints" after "Add Sketch B-Spline" | That step is undone / redone with the spline step before it (`sketch_mode._glued_next`, only after a spline: FreeCAD's Line keeps its two steps, as before). `sketch_spline_ok` A - E |
| The green check beside the last point, OK in the right-click menu, Enter, a click on the first point (closed): each makes the spline | Worked (checked again: a spline from one line end to another, both ends joined) | Unchanged. `sketch_spline_ok` A - F |
| A right angle the sketch keeps shows a symbol at the corner (Fusion's Perpendicular glyph; Luca: "Sketch lines are still missing 90 degree markings where they connect at 90 degrees") | FreeCAD draws its Perpendicular icon in the middle of each line; a corner held by Horizontal + Vertical (an upright line on a level one, also what the Line tool gives) shows nothing at the corner | Fission 180's own square corner mark (the one shown while drawing at 90 degrees), 10 screen pixels (at most 40 % of the shorter line), in the constraint glyphs' colour, at every corner where two lines touch (shared end, or one's end on the other's middle: on the longer side) and a Perpendicular, or Horizontal on one and Vertical on the other, holds 90 degrees that the sketch has now; redrawn on zoom; hidden with Show Constraints (`sketch_right_angles.py`). The constraints are unchanged (Horizontal / Vertical stay: whether Fusion's Line gives Perpendicular instead stays **Unconfirmed**, Inference table). **Guess**: the mark's look (Fusion's glyph is its own artwork). Unit `test_sketch_right_angles`, scenario `sketch_right_angle_marks` |
| A sketch tool shows its picture beside the pointer (Luca: "the cut tool doesnt have one") | FreeCAD's tools have their pointer pictures; Fission 180's own tools (`sketch_draw.DrawTool`: Trim, Extend, Break, Fillet, Chamfer, Offset, 2-Point / tangent circles, Tangent Arc, Midpoint Line, 3-Point Rectangle, Edge Polygon, slots, Conic, Project to Surface, Collinear, Concentric, Midpoint, Curvature, 3D Line / Spline, Isoparametric Curve) showed Qt's bare cross | FreeCAD's layout (32 x 32, crosshair centred at 8, 8 in FreeCAD's crosshair colour, the picture bottom right) with the tool's own ribbon picture and a soft shadow (`sketch_cursor.py`). A tool still tells its own pointer from a FreeCAD tool's (`sketch_cursor.is_own`: the picture's cache key), so L, C, D... started over it still take over. The pick-first commands (Mirror, patterns, Move/Copy, Scale) keep the arrow while curves are picked. Scenario `sketch_tool_cursor` |

## Luca's sketch fixes (patch 0.1.0-beta.3.2.1, `develop`, 2026-11-02)

Source: Luca's list "fission180 sketch fixes" with screenshots of his Fusion (the Offset
dialog; a corner hovered with the sketch Fillet: a white dot on the corner and the fillet's
arc; a line being drawn with its length and angle boxes).

| Fusion (source) | Fission 180 before | Fission 180 now |
|---|---|---|
| In a value box while drawing, the arrow keys move the typing cursor (Luca) | Fission 180's own tools' boxes (Fillet, Chamfer, 3-Point Rectangle, slots, circles, polygon...) never take the keyboard and had no cursor: Left / Right went on to FreeCAD's 3D view, which pans with the arrow keys. FreeCAD's own fields (Line, Rectangle) and the dimension box were right | A caret is drawn in the box being typed into (`sketch_draw.ValueBox`); Left / Right / Home / End move it, Backspace / Delete take out the character before / after it, typing goes in at the caret; Up / Down are kept off the view while typing. An arrow in a box that shows the pointer's value starts editing that value. Scenario `sketch_value_box_keys` (also checks FreeCAD's Line and Rectangle fields and the dimension box) |
| Any tool replaces the one running (Luca: Rectangle, then Offset, stays Rectangle) | Offset, Mirror, the patterns, Move/Copy, Scale and the constraints ended only Fission 180's own tools; FreeCAD's Rectangle went on taking the clicks | `SketchSession.give_way()`: the running tool ends first, Fission 180's or FreeCAD's, keeping what is selected. Scenario `sketch_tool_switch` |
| Any **command** ends the running sketch tool (Luca 2027-01-01: "clicking on measure doesnt override the tool thats currently selected. that needs to happen with ALL tools") | Only the sketch's own commands ended it: Measure, Change Parameters, Properties, My Library, Window / Freeform / Paint Selection, Invert Selection and Select All left it on under them, and no tool ended Measure in a sketch | `commands.make_way_for`: every command ends it, and Measure, unless `beside_tool.py` names it (what only looks: views, styles, filters, show and hide; Toggle Construction). Checked with a sweep of the tab's 116 tools while Fillet, Line, Mirror, 2-Point Rectangle, Project and Measure ran. Scenario `tool_ends_running`, unit `test_beside_tool` |
| Sketch Fillet: several corners in one go, one radius (Luca: "does not let me select multiple edges") | One corner (or two curves) per fillet | After the first corner, clicks on more corners add them; Enter (or a click away from the corners) makes them all in one undo step "Fillet": the first gets the Radius dimension, the others are **Equal** to it (**Guess**: Fusion's constraint between fillets made together is not documented). With several corners the pointer no longer sizes the radius (it travels from corner to corner): it holds at the last fillet's radius (else a fifth of the shortest side) until a value is typed. Two corners on one line may use it up between them, never more: a radius past that stops at the largest that fits (`sketch_fillet_core.largest_shared`, exact since 2026-12-15: the two arcs then meet in one point and the line goes; it kept 1 % of the line until then, which left stubs). Corner points selected before Fillet are all taken. Enter with nothing typed makes the fillet(s) at the radius shown (it ended the tool before) |
| A corner under the pointer shows: a dot on it and the fillet's arc (Luca's screenshot) | A small cyan square at the corner and one of its two curves lit | Both curves of the corner light up, the arc it would get shows (the last radius made, else the guess) and the snap dot sits on the corner. Scenario `sketch_fillet_corners` |
| A dot where the point snaps (Luca: "there should be a dot at the end of the snap point") | Glyphs only (end square, middle triangle...), none when FreeCAD snapped onto a curve | A white dot with a dark rim, a few screen pixels wide, where the point lands: on an end, middle, centre, quadrant or crossing (with the glyph), on a curve (FreeCAD's own snap onto it: Fission 180 shows where), on a line or curve the inferred direction meets; in FreeCAD's tools (`sketch_infer.Overlay`) and Fission 180's (`DrawTool.show_dot`). Tools that pick curves (Trim, Extend, Break, the pick-two constraints, Project to Surface) show none; Fillet and Chamfer only on a corner. Exact look of Fusion's dot: **Guess** from the screenshot. Scenario `sketch_snap_dot` (screen pixels) |
| A line drawn at 90 degrees from the line it starts on, onto a curve, keeps the 90 degrees (Luca) | On a curve the point was left to FreeCAD: the line ended where the pointer touched the curve, a degree or two off, without Perpendicular | The direction the line would snap to in free space (perpendicular to the line it starts on, level, upright, 45 degrees) is kept up to the curve under the pointer: the end goes where that direction meets it (exactly on an arc's circle), with the Perpendicular / Horizontal / Vertical / 45 degree constraint and the end kept on the curve (`sketch_infer_core.direction_meets_curve`). The ending-on-a-line-at-90-degrees rule stays (the nearer of the two wins). Unit tests `DirectionOntoACurve`, scenario `sketch_line_perpendicular_to_curve` |

## Sketch, part 2: chain selection, Project to Surface in the sketch, 3D Sketch, fillet and chamfer with arcs, the text frame, Slice (branch `sf/sketch-2`, 2026-10-16)

Researched before building. Autodesk's hosts cannot be opened from the sandbox, so the
**Autodesk** rows come from web-search excerpts of these pages: Fusion help "Create a 3D
sketch" (SKT-CREATE-3D-SKETCH), "Add chamfers to sketch geometry", "Sketch modification
tools", "Create construction geometry in a sketch"; the Autodesk tech tip "When and why to
turn on Allow 3D sketching of lines and splines"; the Fusion API (SketchLines.addDistanceChamfer
/ addAngleChamfer take two SketchLines). **Forum**: Autodesk Community threads ("chain
select": a consultant's answer, double-click a curve of the chain; "Fusion will accommodate
moves off the sketch plane, and convert automatically to 3d, if you have 3d ticked";
"3D spline point: select it, Move, the manipulator handles") and the Fusion course
"Selecting sketch chained entities" (LinkedIn Learning). **Guess**: no source found; to be
checked in Luca's Fusion.

| Fusion (source) | Fission 180 |
|---|---|
| A double-click on a sketch curve selects the chain of curves joined to it, without a window (Forum, course) | Same (`sketch_select.py`, rule in `sketch_select_core.py`): the curves reached through shared end points, branches too, of the clicked curve's line type (normal, construction, projected: **Guess**); a circle alone. Added to the selection. FreeCAD 1.1.4's own double-click "wire" selection never fired under Fission 180 (checked with real double-clicks), so Fission 180 finds the curve itself |
| A box in the sketch: window to the right, crossing to the left; a plain box replaces the selection, Shift adds, Ctrl toggles (as on the part: `parity/selection.md`) | FreeCAD's sketch box does window / crossing by direction but only added: before FreeCAD sees the release Fission 180 clears the selection (plain) or puts it aside and toggles afterwards (Ctrl) |
| Sketch Fillet: a vertex, two lines, two arcs (or a line and an arc), then the radius (Autodesk "Sketch modification tools") | Fission 180's own Fillet (`sketch_fillet_tool.py`, maths `sketch_fillet_core.py`): a corner point or two curves (lines, arcs, circles), the pointer gives the radius (the arc passes as far from the corner as the pointer is), the R box takes a typed one, Enter or a click makes it; FreeCAD's sketch fillet trims (a corner of two lines keeps its point, construction, with its constraints); a Radius dimension. A radius past what fits stops at the largest that fits and the text by the pointer says so (Luca, 2026-10-21; Fusion refuses it). It picks curves itself: FreeCAD's own fillet tool never saw a click on CI (CI #123-#126); `modeling2_sketch` uses it now |
| Sketch Chamfer: "a vertex, or two lines" (Autodesk); the API's chamfers are line methods | Lines as before, and **Fission 180 goes further**: a line and an arc (the corner point, or the two curves), all three types. The setback on the arc is the straight distance from the old corner (what a dimension between the points shows); Distance and angle: on the line, the angle between the line and the chamfer. The old corner stays as a construction point on both curves (where the line meets the arc's circle) with the values as dimensions from it; the constraints that were on the corner point go (FreeCAD's fillet of curves does the same). Two arcs: refused, "a chamfer needs a line" |
| Project / Include: the edges come in as purple linked curves that follow the source when it changes (Autodesk "Project and include geometry") | Unchanged, now checked: FreeCAD's external geometry in the sketch, purple; widening the block moves the projected line along (`sketch2_project` A, B). **Limit found**: stock FreeCAD 1.1.4 loses some references when the source changes: after widening a padded rectangle, its vertical edges and corners at the moved side ("missing element reference", "Failed to project external geometry"; the projected curve stays where it was). Reproduced headless without Fission 180 (`Pad.Edge2`, `Edge5`, four vertices of twelve edges and eight vertices); the top and bottom edges follow |
| Project to Surface: the curves are in the sketch (Fusion's sketches hold 3D curves) | The "Projected Curves" object now belongs to its sketch (`sketch_companions.py`): listed under the sketch in the browser (a row of its own, eye, Delete), shown and hidden with the sketch (the eye, Finish Sketch, Suppress, the history marker), hidden by Show Projected Geometries while the sketch is open, no timeline step of its own (the sketch's step is theirs, as in Fusion), deleted with the sketch (one undo step), saved with the file; older files' Projected Curves are adopted by the sketch whose curves they project |
| 3D Sketch box in the Sketch Palette; with it, lines and splines can leave the sketch plane; "the 3D Sketch Manipulator appears at the origin once a sketch tool is picked; click one of its planes to sketch on it; its origin moves to the last point placed" (Autodesk "Create a 3D sketch"; tech tip; Forum) | Built on Fission 180's own sketch handler (`sketch3d_ui.py`): the palette's 3D Sketch box; Line (L) and CREATE > Spline > Fit Point Spline then draw in 3D. The manipulator (three small squares, XY blue, YZ red, ZX green, the active one filled) sits at the last point (the sketch origin at first); a click on a square makes that plane the drawing plane through that point. A point lands on a 3D point already drawn, a point of the flat sketch (tied: it follows it), a corner or an edge of the design, or the grid of the drawing plane (within a fifth of the spacing, as the sketch's own snap); Ctrl: exactly under the pointer. Line: points chain, a click on the first point closes, Esc / Enter ends; Spline: points, Enter or OK makes it, Esc drops it. One undo step per line / spline. A line whose two ends lie on the sketch plane is an ordinary sketch line, joined (Coincident) to the sketch points at its ends, level / upright when it is, so it makes profiles ("Fusion will accommodate moves off the sketch plane, and convert automatically to 3d": Forum); a 3D line starting where a sketch line ends is tied to that end (and is drawn following it while the sketch is open: a dimension or a drag that moves the end moves the 3D line at once; before the bug hunt of 2026-12-17 it stayed where the end had been until Finish Sketch; its stored place follows too, in the same undo step, so deleting that sketch line leaves the 3D end where it is now instead of where it was first drawn; scenario `sketch3d_follow`). A sketch that has 3D curves opens with the box checked (**Guess**) |
| Moving a point of a 3D sketch: select it, Move, the manipulator's arrows (Forum, tech tip) | A click on a 3D point (no tool running) shows a triad (three arrows along the sketch's X, Y, Z): drag an arrow to slide the point along it, or type a distance (along the arrow used last, Z at first) and Enter: it moves that far from where it was; one undo step "Move 3D Point"; Esc hides the triad |
| Deleting a 3D line, spline or point: select it, Delete (Fusion's sketch Delete) | A click on a 3D line or spline (no tool running) picks it, drawn in the selection blue; Delete (or Backspace) deletes it, with any end point no other curve uses; with a 3D point picked (its triad), Delete deletes the point and every 3D curve through it. One undo step ("Delete 3D Line" / "Delete 3D Spline" / "Delete 3D Point"); Esc drops the pick. Before (bug hunt 2026-12-17) a click on a 3D line picked nothing and Delete did nothing: only Ctrl+Z straight away took a wrong line back. Scenario `sketch3d_delete`; unit `test_sketch3d_core.DeleteCurves` |
| (Where the 3D curves live) | FreeCAD's sketches are flat (every curve of a Sketcher sketch lies in its plane), so the 3D curves are a "3D Curves" object of the sketch (`sketch3d.py`, a companion like Projected Curves: same browser, visibility, timeline and delete rules), in the sketch's coordinates (they move with the sketch). Sweep takes its edges as a path (`sketch2_3d` F: a tube up a 3D line) |
| Text: drag a corner of the text's frame to resize it; the letters keep their height (Forum; T17 of `parity/text-emboss.md`) | Same (`text_ui.TextLayer`): a press on a corner of a text's frame and a drag: the opposite corner stays, the frame keeps its angle, the letters are laid out again; one undo step "Resize Text Frame". A dimension that holds the size wins (the reason by the pointer) |
| Window / crossing selection takes construction planes and axes too (**Guess**: the Work Geometry filter covers window selection like the other kinds) | Same (`selection_ui._work_elements`): the planes, axes and points that are shown (an origin's only while its origin is shown), as the view draws them at rest (FreeCAD draws an origin plane as a quadrant square, the whole square only while lit up: a box that passes over it measures the square it showed); see-through, so no visibility test. Selected by their path, as a click selects them: Create Sketch then uses the boxed plane |
| Sketch Palette: Linetype, Look At, Sketch Grid, Snap, Slice, Show Profile / Points / Dimensions / Constraints / Projected Geometries, 3D Sketch (Autodesk) | All there. Checked again: Slice keeps only what lies behind the sketch plane as seen (a pick in the middle of a block reaches the sketch plane, not the top face; seen from below the other half stays) (`sketch2_palette`). Not built: the Linetype's Centerline (below) |

Tests (real FreeCAD 1.1.4, real input): `sketch2_select` (chains of a rectangle, an open
chain, a circle; plain / Shift / crossing / Ctrl boxes; empty space; the Line tool's own
double-click), `sketch2_fillet` (line-arc fillet, corner fillet with a refusal, the three
chamfer types with a line and an arc, two arcs refused, undo / redo, save / reopen with
the fx dimension following), `sketch2_text_frame`, `sketch2_box_planes`, `sketch2_project`,
`sketch2_3d` (lines off the plane through the manipulator, the triad typed and dragged,
undo / redo, a 3D spline, a triangle on the sketch plane that is a profile and a 3D line
tied to its corner, the browser and the eye, a sweep along a 3D line, save / reopen,
3D Sketch off), `sketch2_palette` (no sketch open, Slice both ways, 3D Sketch in a moved
component: a sketch line on the plane, a 3D line from its end); unit tests `test_sketch_select_core.py`, `test_sketch_fillet_core.py`,
`test_sketch3d_core.py`, `test_sketch_chamfer_core.LineAndArc`,
`test_browser_core` (curves under their sketch), `test_selection_core` (work geometry boxed).

## Sketch, part 3: snapping, 45 degrees, glyphs, Auto project, profiles on faces, z-fighting (branch `sf/sketch-3`, 2026-10-16)

Luca's list (CI #131's quick update): "When sketching on a face of a body, the edges of the
face should already be projected" (F8); "Projected edges should have the same snap points as
sketch elements (endpoint, midpoint)", "lines are often not connected because it's slightly
off the corner", "circles and arcs ... should show their middle ... and you should be able to
snap to them" (F5); "Sketching lines should have snap points at 90 and 45 degree angles (and
all flipsides)" (F6: always on, Ctrl = no snaps, his choice); "the little sketch icons for the
midpoint etc. from Fusion, the triangle for the midpoint" (F7); "When lines are connected to a
projection on a face, any shape that is sketched will not be selectable to extrude; only the
whole face" (F9); "Faces that are sketched on have z-fighting" (F10).

Sources (autodesk.com only through search excerpts from the sandbox): **Autodesk**:
[Fusion API, FusionProductPreferences](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/FusionProductPreferences.htm)
(isAutoProjectGeometry: "Auto project geometry on active sketch plane";
isAutoProjectEdgesOnReference), [Cannot snap to circle quadrant in Autodesk Fusion](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Cannot-snap-to-circle-quadrant-in-Autodesk-Fusion.html),
[Mastering sketch constraints](https://www.autodesk.com/products/fusion-360/blog/mastering-sketch-constraints-autodesk-fusion-tutorial/);
**Course**: [Product Design Online, Learn Fusion 360 in 30 days, day 17 (the 12 sketch
constraints)](https://productdesignonline.com/day-17-of-learn-fusion-360-in-30-days-for-complete-beginners-2023-edition-learn-all-12-fusion-360-sketch-constraints/)
(the midpoint triangle glyph); **Forum**: [Help with unwanted auto projected geometry](https://forums.autodesk.com/t5/fusion-design-validate-document/help-with-unwanted-auto-projected-geometry/td-p/7742224),
[Beginner needs help with pink/purple sketches to become faces](https://forums.autodesk.com/t5/fusion-design-validate-document/beginner-needs-help-with-pink-purple-sketches-to-become-faces/td-p/8455824).
**Guess**: no source found.

| Fusion (source) | Fission 180 |
|---|---|
| A sketch can snap to end points, midpoints (the triangle glyph; Shift brings hidden midpoints) and centres of sketch curves (Autodesk blog, Course) | One snap engine for every tool (`sketch_infer_core.snap_points`, unit tested): ends, middles of lines and arcs, centres of circles, arcs and ellipses, ends of conic arcs and splines, sketch points and the origin. Within `SnapPixels` (8 screen pixels, never less than FreeCAD's own pick radius) the point lands exactly there. FreeCAD's tools (Line, Rectangle, Circle, ...): the pointer FreeCAD gets is moved onto the snap point (`sketch_infer.Inference._plan`), so FreeCAD lights it up and adds its own Coincident / Symmetric; after the click Fission 180 makes the point exact and adds what FreeCAD did not (`_snap_constraints`). Fission 180's own tools (`sketch_draw.DrawTool.snap`) the same. Shift for hidden midpoints: not built (every midpoint is offered) |
| A point clicked on an arc's middle (its triangle) gets a Midpoint constraint: it stays at the middle when the arc changes (Fusion's Midpoint takes lines and arcs; the snap giving it: **Guess**, as for a line's middle) | Every drawing tool (FreeCAD's through `sketch_infer._snap_constraints`, Fission 180's through `sketch_draw.DrawTool.snap_constraints`): the point is put on the arc and held at its middle (`sketch_arc_middle.hold`: two hidden helper lines, the spoke from the centre to the point and the chord between the arc's ends, Perpendicular; the arc's ends Symmetric about the spoke would be redundant on a half circle. FreeCAD draws none of its constraints (all in the virtual space); Fission 180 draws Fusion's midpoint glyph, a small triangle beside the point away from the arc's centre, with the right-angle marks (`sketch_right_angles`: constraint colour, selection colour while selected, hidden with Show Constraints; Fusion's exact look: **Guess**); a click on it selects the midpoint (`sketch_select`). Delete on the triangle, the arc, the point or the arc's centre takes all of it in one step (`sketch_mode.delete_in_sketch`; the AI's `sketch_delete` the same). Trim, Extend, Break and Fillet of the arc (also the AI's) let the point go first and hold it again only where it is still at the middle of a piece (Break at two crossings either side of it); else the point stays where it was, on the arc (**Guess**: Fusion's rule for a trimmed curve's midpoint is not documented). Midpoints made before (a visible construction line and four constraints) get this form when their sketch is opened for editing (one undo step "Update midpoints"). Until 0.1.0-beta.4.5.0 the point was only put on the arc and slid along it (the Carabiner's slot end). FreeCAD's Line tool started on a solid arc could tie the line's far end to the arc (and the line tangent to it) wherever the second click was, its tangency guess having a tolerance that grows with the zoom (`seekTangentAutoConstraint`); the sketch then failed to solve and the arc shrank: such constraints of FreeCAD's on a new line's ends are left out and the arc put back (`sketch_infer._spurious_ties`) |
| Projected geometry snaps like sketch geometry; snapping to a model corner auto-projects it (Autodesk preference "Auto project edges on reference") | Projected (purple) curves give the same snap points (geo -3, -4, ...). Snapping to an edge of the part that is not projected: not built (FreeCAD only picks projected curves while drawing) |
| No direct snap to a circle's quadrant (Autodesk support article: draw a construction line through the centre) | **Beyond Fusion** (Luca asked): the 0 / 90 / 180 / 270 degree points of circles and arcs snap (the point is put exactly there and kept on the circle: PointOnObject). Where two curves cross (lines, circles, arcs) the point lands on the crossing and is kept on both (two PointOnObject); Fusion shows an intersection glyph (an X): **Guess** that it snaps there |
| (A scaled Windows screen) | The cause of "slightly off the corner": FreeCAD's pick radius counts device pixels, Fission 180 counted screen (logical) pixels and left the snap to FreeCAD within 5 of them: on a 150 % screen FreeCAD reached only 3.3, so between 3.3 and 5 pixels nothing snapped and the line ended a hair beside the corner (on the projected line, PointOnObject). Reproduced with `QT_SCALE_FACTOR=1.5` (a click 4 px off a projected corner: the line started at (0.297, 0)); fixed: `sketch_snaps` and `sketch_projected_profiles` pass at 150 % too |
| Lines are inferred level and upright (and perpendicular, parallel, tangent); no 45 degree inference (Autodesk blog, Forum) | **Beyond Fusion** (Luca: "always on, Ctrl = no snaps"): a line (a slot's centre line, a Midpoint Line) within `DiagonalDegrees` (4) of 45, 135, 225 or 315 degrees snaps there; after the click an Angle constraint (from the sketch's X axis) holds it. Level / upright and perpendicular come first. Ctrl frees the point as before |
| Glyphs while drawing: the midpoint triangle (Course), an intersection X (Guess), the constraint glyphs after the click | Fission 180's own pictograms at the snap point while the pointer is there, in the guide colour: end / coincident = a small square, middle = a small triangle, centre = a circle with a dot, quadrant = a diamond, crossing = an X, 45 degrees = a small arc from level to the line with "45". Fusion's exact look is not documented (**Guess**); after the click FreeCAD's constraint glyphs take over |
| "Auto project geometry on active sketch plane": a new sketch on a face gets the face's edges projected; the option exists in Preferences, off by default today (Autodesk API, Forum) | Preferences > General > Design > Sketch: "Auto project geometry on active sketch plane" (Fusion's name since wave 7), **on** by default (Luca's wish). Create Sketch on a flat face projects the face's edges as purple, profile-making curves (`sketch_auto_project.py`, one external reference to the face). The face is taken from the step the sketch hangs on (the earliest step with that face, `sketch_ui._earliest`): suppressing a later hole leaves the sketch alone (referencing the hole's face broke the sketch: fixsketch_hole D); edges a later step added (that hole) are projected with P |
| Deleting one projected curve deletes that one (Forum "Help with unwanted auto projected geometry": the projected curves are the person's to delete) | FreeCAD deletes a projected curve by removing its link, and a face's link (Auto project, P on a face) carries every edge: one Delete took all of them. Now (`sketch_auto_project.delete_projected`) a face's link is first split into one link per edge (each curve stays, its constraints move to the curve of its own edge, Auto project's ids follow), then only the selected curves go, one undo step; Del, the marking menu's and the ribbon's Delete all go through it (`sketch_mode.delete_in_sketch`). The deleted ones are remembered (the sketch's hidden `Fission180AutoProjectedGone`): when the design before the sketch changes the face (a step before it cuts a corner: more edges), the face is projected again as for a whole face (the constraints move to the new curves) and the new curves lying along a deleted one are deleted again; a change that only moves the face (a taller block) projects nothing again, the curves follow their edges (`follow` / `_follow_split`; **Guess**: Fusion's behaviour after a partial delete is not documented). Scenario `sketch_projected_delete_one`, headless `sketch_points_check` I |
| Projected geometry is purple and bounds profiles together with sketch lines (Forum) | Same (FreeCAD's "defining" external geometry). P on an edge or face already in the sketch adds nothing (FreeCAD failed on a face linked twice: "Link to Face5 already exists"); P on a face whose outline is in but not a later hole adds only the hole's edge (`sketch_mode.projection_refused`) |
| A shape drawn against projected edges is a profile of its own (Forum) | Same: the root cause of "only the whole face" was the end a hair off the projected corner (the loop never closed); with exact snapping and Coincident at the corner the drawn area is its own profile (`sketch_projected_profiles`, goldens `sketch_face_projected_corner` / `_rest`) |
| With Auto project on, the face around what is drawn is a profile too: a click there picks that profile, E right after drawing takes nothing by itself (Guess, follows from the projected outline making profiles) | Fission 180's choice, so the face keeps working as before: an area that only the face's own edges bound (the curves Auto project made, ids kept in the sketch's hidden `Fission180AutoProjected`) is the face's: it is not shaded or offered as a profile, and a click there takes the face (Press Pull / Extrude of the face, `sketch_area_pick` lets the click through, `profile_pick` leaves it out). Areas drawn against the projected edges (a rectangle from a projected corner, a U onto the edges) and areas of curves projected with P stay profiles. Extrude and Revolve still take by themselves the areas inside the one area the drawn curves close on their own (a circle on a face: the disc; a rectangle from a face's edge; a rectangle over a rim split by its inner edges: every piece inside it), as without the projected edges (`extrude.taken_by_itself`). A drawn shape that crosses a projected edge is split into two profiles there (as in Fusion) |
| Sketch faces drawn cleanly on the face they lie on | A finished sketch's areas (FreeCAD's SoSketchFaces) and Extrude's shaded profiles are drawn with a polygon offset in front of the faces (factor -1, units -1; FreeCAD pushes faces back by +1): no more z-fighting in commands or after a zoom. The front shift that lets a click pick a sketch area on a face is brought up to date after a wheel zoom too |

Settings (`BaseApp/Preferences/Mod/Fission180/SketchInference`): `SnapPixels` (8), `DiagonalDegrees`
(4; 0 = off), `AutoProject` (on, also in Preferences).

Tests: `sketch_snaps` (projected corner, projected middle, circle quadrant and centre, arc
middle, crossing, Fission 180's Midpoint Line, Ctrl, undo / redo; also run at 150 %),
`sketch_projected_profiles` (Auto project, a rectangle from the projected corner, lines onto
projected edges, three areas, E takes the drawn one, a click adds another, undo / redo; also at
150 %), `sketch_glyphs` (glyphs added), `sketch_face_zfight` (screen pixels over a sketched
face: idle, after a wheel zoom, at a slant, inside Fillet and Extrude; the sandbox's software
renderer never showed the stripes, so it guards the drawing); unit tests `test_sketch_infer_core` (SnapPoints, Crossings,
SnapAfterTheClick, Diagonal, Glyphs); goldens `sketch_face_projected_corner`,
`sketch_face_projected_rest`.

## A sketch on a face of an edited part (fix, branch `sf/fix-sketch-face`, 2026-10-16)

Luca (CI #117's quick update): "sketching on an edited object will revert it to a previous
state, making it impossible to sketch on edited faces". Cause: Create Sketch hangs a sketch on
the earliest step that already has the clicked flat face (`hole.earliest_face`, made for the
hole QA), and FreeCAD's sketch "Show support" showed that step while the sketch was open; a
PartDesign body draws one step at a time, so the part was drawn as its first extrude (no
fillet, hole, join, shell, draft, Press Pull, Offset Face, the move undone). Researched before
the fix; autodesk.com cannot be opened from the sandbox, so the rows come from web-search
excerpts. **Forum**: Autodesk Community threads named in the row. **Guess**: no source found.

| Fusion (source) | Fission 180 |
|---|---|
| A new feature, a sketch too, goes in at the history marker: at the end of the timeline unless the marker was rolled back (Forum: Autodesk's Jeff Strater and Phil Eichmiller in "Are revisions to Timeline inserted or appended?") | Same (`timeline_ops.MarkerInserts`, unchanged) |
| While a new sketch is open the design is the one at the marker: every edit made so far stays (follows from the row above; Fusion never draws another state) | Same since this fix: FreeCAD's "Show support" is off for every sketch Fission 180 opens (`sketch_ui.open_sketch`) and `sketch_ui.show_design_at` draws the body's step at the sketch's place (the Tip for a new sketch), through the sketch's TempoVis so Finish Sketch puts every step back. Also for sketches opened elsewhere (`sketch_mode._start`) |
| Editing a sketch rolls the design back to where the sketch was made: later features are not computed, a component moved after the sketch shows where it was, it cannot be avoided (Forum: Autodesk staff in "sketches and bodies are disappearing during edit sketch" (to prevent circular references) and in "Component keeps reverting to an earlier shape when I start a sketch") | The body draws its newest step that comes before the sketch in the timeline and does not use it (`timeline_core.shown_while_sketching`, unit tested); FreeCAD already hides the steps that use the sketch. Only the drawing rolls back, the marker stays where it is. Not done: other bodies' later steps stay drawn |
| A sketch on a face keeps its face when an unrelated later step is suppressed or deleted (Guess, from Fusion's face naming; the hole QA) | Unchanged: the sketch hangs on the earliest step that already has the flat face (a hole drilled in it later, a fillet on its edges, a join that made it larger do not count). Its extrude still builds on the body's newest step |
| A sketch on a planar face has its origin at the component's origin projected onto the plane; moving the body along that plane does not take the sketch along, only projected geometry follows (Forum: "Sketch Origin from Offset plane problem\bug"; "Constrain extrusion to origin": keep a part and its sketches in a component to move them together) | FreeCAD's flat-face attachment does the same (the origin projected onto the plane), whichever step the sketch hangs on |
| A sketch on a face of a moved part is on the moved face: an edit of the move that lifts or tilts the part takes the sketch along (Guess: the sketch's plane is the face) | `earliest_face` never goes back past a step that moves the whole solid (Move/Copy, Align, Scale): the sketch hangs on that step (before: on the face before the move, and the boss sank into the part when the move was edited to lift it). Suppressing that move then takes the sketch along, as for a sketch on a Press Pull face (Fission 180's suppress rule) |
| A sketch on a copied body belongs to that body (Guess) | `earliest_face` stays inside the body: a copy's first step, not the copy step outside the body |

Tests: scenarios `fixsketch_fillet` (fillet, chamfer, the front face, undo / redo, edit from
the timeline, suppress), `fixsketch_presspull` (Offset Face, Press Pull, undo / redo, save and
reopen, edit after reopening), `fixsketch_move` (Move, the Move edited to lift the part,
undo / redo, Create Copy), `fixsketch_join` (the first extrude edited, a Join, top and front
faces, undo / redo, edit), `fixsketch_shell_draft` (Shell, Draft, undo / redo, edit),
`fixsketch_hole` (Hole, Project of the hole's edge while sketching, suppress, edit, undo /
redo); unit tests `test_timeline_core.ShownWhileSketchingTests`.

## Wave 4: sketch Chamfer, the fillet radius, typed line angles (branch `sf/modeling-2`, 2026-10-14)

Researched before building. Autodesk's hosts cannot be opened from the sandbox, so the
**Autodesk** rows come from web-search excerpts of the Fusion help pages "Add chamfers to
sketch geometry" and "Create lines in a sketch". **Forum**: Autodesk Community threads
"Sketching a line an controlling it's angle", "Constrain angle of one sketch line to another"
and "Sketching angles question". **Guess**: no source found; Fission 180's choice, to be checked
in Luca's Fusion.

| Fusion (source) | Fission 180 |
|---|---|
| SKETCH > MODIFY > Chamfer, with a type: Equal distance, Distance and angle, Two distances (Autodesk) | Fission 180's own tool (`sketch_chamfer_tool.py`, the maths in `sketch_chamfer_core.py`): while it runs a "Chamfer Type" box sits at the top left of the 3D view; the last type is remembered (Guess) |
| Pick the corner: the two lines, or the point where they meet (Autodesk) | Click a point where exactly two lines meet, or click the two lines on the parts that stay (lines that do not touch are cut back to where their extensions cross). Lines or a corner point selected before the command count. Parallel lines, a point where more lines meet, an arc: refused with the reason beside the pointer |
| Drag, or type the values; Enter (Autodesk) | The pointer gives the size as it moves (Equal distance: the chamfer runs through the pointer). Value boxes beside the corner: D (Equal distance), D and A (Distance and angle; A starts at the angle that cuts both lines back equally, 45 degrees in a square corner), D1 and D2 (Two distances, D1 on the first line picked). Tab moves between them, Enter makes the chamfer, the tool waits for the next corner, Esc ends it. A chamfer longer than a line was refused with the reason; since Luca's decision of 2026-10-21 it is held at the largest that fits, which takes that line whole (see the top of this page) |
| The values stay as sketch dimensions (Autodesk; their exact form: Guess) | FreeCAD's sketch chamfer trims the lines and keeps the old corner as a construction point (the constraints that were on the corner move to it); the values become dimensions from that point: the distance to the chamfer's end on each line, and for Distance and angle the angle between the first line and the chamfer. Equal distance: the second distance is an expression of the first (fx), so a new value in the first moves both. One undo step per chamfer |
| Sketch Fillet: pick a corner or two curves, type the radius (Autodesk) | Unchanged, now checked by a scenario: FreeCAD's fillet, then the radius box opens on a new Radius dimension |
| A typed line angle is measured from the sketch's X axis (its positive side), not from the previous line: to get an angle between two lines users add an angular dimension afterwards, or type 180 minus the angle when the line before is level (Forum, three threads; no Autodesk page found that says otherwise) | Same: FreeCAD's line tool measures the typed angle anticlockwise from the X axis, its value box shows that angle with an arc from the X axis, and the typed angle becomes an Angle dimension from the X axis. Checked with a chain whose second line is typed at 135 degrees |

Tests: scenario `modeling2_sketch` (the three types with their dimensions, a chamfer too long
held at the largest that fits (it takes the side whole),
the command without a sketch, undo / redo, the fillet radius, two typed line angles, the plate
extruded, save / reopen with the fx dimension still following), unit tests
`test_sketch_chamfer_core.py`.

## The floating green check (branch `sf/polish-2`, 2026-10-16)

Sources: **Autodesk** help "Create lines in a sketch" (click the Check icon to finish the line
set, then start another line or press Enter to leave the tool); **Autodesk** sketch basics
course (click the green check mark or double-click the end point to end the current chain and
stay in the Line command; Esc leaves it); **Forum** "Sketching issue" (a user: a green tick
appears where the next line would go; clicking it ends the chain). **Guess**: where exactly it
sits (20 px right of and 22 px below the chain's last point, so FreeCAD's length box above
the new line does not cover it), its look (Fission 180's own round green check), and that the
splines show it too once they have two points.

| Fusion | Fission 180 |
|---|---|
| A green check beside the chain being drawn; a click ends the chain, the Line tool stays on | Same (`sketch_check.FloatingCheck`, one per open sketch): shown while the Line chain has a line and goes on from its end; a click ends the chain (`LineChain.break_chain`, as the double-click does): no line from the old end, the tool waits for a new first point. It follows the point when the view turns or zooms, never takes the keyboard, and goes with Esc, Enter, the next tool or Finish Sketch. |
| The same check while a spline is drawn | Fit Point / Control Point Spline: shown beside the last point once two are placed; a click makes the spline from the points so far and the tool stays on for the next one. |
| (Fission 180's own multi-click tools: 3-point rectangle, slots, conic, ...) | No check: they end by themselves after their last click (Enter / OK finish them as before). |

Scenario `polish2_sketch_check` (the check beside the end, on top of the view, following a
zoom; a click ends the chain and the tool stays on; a new chain; Ctrl+Z; Esc; a spline;
Finish Sketch).

## Sketch Offset with Fusion's OFFSET panel (2026-11-02)

Luca (2026-11-02): "sketching an offset does not have a dialog box. usually you could select
if you want chain select or not. theres no option for that. so its always chain select. what
if i just want to offset 1 line?", with a screen capture of Fusion's OFFSET panel: Curves
(Select), Chain Selection (ticked), Direction (One Side), Flip, OK (greyed until curves are
picked), Cancel. Fission 180's Offset was FreeCAD's offset tool started on the whole chain of
the clicked curve, with round corners (its switch to sharp corners did not take).

Sources: Autodesk's hosts cannot be opened from the sandbox (help.autodesk.com and
forums.autodesk.com are outside its network), so the **Autodesk** rows come from web-search
excerpts of Fusion help "Offset sketch geometry" (SKT-OFFSET), the Fusion API reference
(Sketch.offset, SketchOffsetDimension, OffsetConstraint) and the support article "Cannot
select lines / edges to Offset in a Fusion sketch"; **Forum**: Autodesk Community threads
"Negative offset in sketch not working" (Fusion added Flip so the side changes without a
negative value), "Offset multiple sketch curves", "offset editing", "Sketch offset dimension
value"; **Luca**: his capture; **Guess**: no source found, Fission 180's choice.

| Fusion (source) | Fission 180 |
|---|---|
| MODIFY > Offset, key O; the OFFSET panel: Curves (Select), Chain Selection, Direction, Flip, OK / Cancel (Luca; Autodesk) | Same: Fission 180's own tool (`sketch_offset_tool.py`, command in `sketch_offset_ui.py`, maths in `sketch_offset_core.py`, constraints in `sketch_offset_build.py`). The panel sits at the top of the sketch panel, above the SKETCH PALETTE (where Fission 180's other sketch panels sit); its buttons never take the keyboard (Esc, Enter and typed values stay with the 3D view) |
| Pick a sketch curve, a chain of connected curves or a profile; Chain Selection on: one click takes the connected chain; off: each click takes just that curve; several curves can be picked (Autodesk; Luca) | Same: clicks on the sketch's curves (projected ones too) pick them; Chain Selection uses the double-click chain rule (curves of the same line type joined end to end). A click on a picked curve drops it (with Chain Selection on, its chain) (Guess: Fusion's selection toggle); the x drops all; the panel counts them. The picks are yellow, what a click would add lights up, what it would drop is red. Curves selected before O are the picks, as they are (no chain added: Guess). Lines, arcs and circles |
| (Is Chain Selection remembered?) | Remembered between sessions, like the palette's options; Direction for the session (Guess) |
| Drag or type the distance; a value box in the canvas (Autodesk) | The offset follows the pointer: it runs through the pointer, on the pointer's side. A click (or a press-drag) off the curves keeps that distance; a number typed goes into the box by the pointer, or into Distance in the panel. A plain number is in the design's units. The distance has a sign (reported 2026-12-31: "it has no negative"): above 0 is the side the arrow starts on (outside a closed chain, on the right going along an open one), below 0 the other side (inside), in both boxes, for numbers, units, parameters and formulas. Arrow, pointer and press-drag go through 0 into the negative and back in one run; the number never counts up again on the other side. The first distance before the pointer moves: the last one used, above 0 (Guess) |
| Direction One Side / Symmetric (both sides, one distance) (Luca's capture; Autodesk also lists Two Sides) | One Side and Symmetric. Two Sides: gap |
| Flip changes the side (Forum) | Same: the offset goes to the other side by changing the sign of the distance shown (5 mm becomes -5 mm, `Gap * 2` becomes `-(Gap * 2)`), so the number and the side never contradict each other; greyed for Symmetric. Symmetric has no sides: only the size counts (-4 is shown and made as 4) and its arrow stops at 0. 0 is no offset: nothing is shown, OK is greyed and the panel and the note by the pointer say why |
| OK / Enter makes it, Cancel / Esc makes nothing (Autodesk) | Same; one undo step "Offset"; OK in the right-click menu too. O again, or another sketch tool, ends Offset without making anything (Guess) |
| Corners stay sharp: a rectangle offset outwards is a bigger rectangle (Luca) | Same: neighbouring offset lines and arcs are cut or extended to where they meet; smooth joints (a slot, rounded corners) stay smooth; an open chain's ends stay square to the original's ends |
| Splines, ellipses and conics are offset too, alone or in a chain (Autodesk) | Same since 2026-12-21 (they were refused): `sketch_offset_free.py` keeps the exact offset (the curve moved along its normals), neighbours are cut or extended to where they meet (a spline runs straight on, an arc of an ellipse along its ellipse), and `sketch_offset_build.fitted` puts a spline through its points, within 0.01 mm all along. A distance past the tightest bend on that side, or one whose offset would cross itself, is held at the largest that fits. See Known gaps: it is fixed in place |
| After OK: the offset curves, an offset dimension and an offset constraint; editing the dimension moves the offset; deleting the glyph unlinks them (Autodesk; Forum) | The offset keeps one dimension (its text just beyond the offset): a double-click, a new value, and the whole offset moves (both sides for Symmetric). Less than 0 typed there puts the offset that far on the other side of where it is now, in the same undo step; the dimension then shows the size, as a dimension in a sketch has no sign, and a message says so (`sketch_offset_side.py`; Guess). Past what fits there, held by other dimensions, or an offset changed since (a curve deleted or cut): refused with the reason. Other dimensions refuse less than 0 as before. Underneath, unseen (FreeCAD's "virtual space"): each offset line is Parallel to its original, an arc or circle shares its centre, short construction lines square to the originals are Equal to the one that carries the dimension (FreeCAD's own offset uses such lines), corners meet. Fixed (Fix/Unfix, FreeCAD's Block) originals get the same ties by their position (FreeCAD 1.1.4 calls a sketch over-constrained when any constraint names a blocked curve). Originals whose own size is free: FreeCAD's solver may share a new distance between them and the offset (give them sizes, as typed values do) |
| A value past what fits (this page's top) | An inner offset wider than the curves allow stops at the largest that fits; the note by the pointer says so ("-20 mm does not fit: limited to -14.99 mm"); Fusion refuses it |

Tests: scenario `sketch_offset_dialog` (real clicks: Chain Selection off and one line of a
rectangle; on and the whole rectangle with sharp corners and the exact typed distance; the
dimension changed by a double-click moves the whole offset; picks dropped; Cancel; Symmetric
on a circle; Flip; Esc; a line selected first; O again; one Ctrl+Z per offset; an inner
offset held at the largest that fits), `sketch_offset_sign` (real keys and drags: -3 typed,
the arrow through 0 and back in steps, a press-drag through 0, Flip, 0, Symmetric, units,
formulas and a parameter below 0, the finished dimension put on the other side),
`sketch_modify` (O, a click, 3: a rectangle 3 mm
out, sharp corners), `sketch_qa` C (Offset waits for a pick, Esc ends it); unit
`test_sketch_offset_core.py`. Splines and ellipses: scenario `sketch_offset_spline`, headless
`sketch_offset_smooth_check.py` (measured against OpenCASCADE), unit `test_sketch_offset_core.py`.
The other side of a finished offset: headless `sketch_offset_side_check.py` (unit
`test_sketch_offset_side_freecad.py` runs it).

## What the user does (and what Fission 180 does)

| Fusion | Fission 180 |
|---|---|
| Create Sketch: the origin planes appear; click a plane or a flat face; the camera turns to look at it | Same (`sketch_ui.py`). A curved face or an edge is refused with the reason next to the mouse and does not stay selected. An edge or corner of the part in front of an origin square hides it (as a face does), and a click on an edge takes the flat face under the mouse there (Fusion's Create Sketch only takes planes and flat faces, so the edge is not a candidate). Before (found by the Pi 5 case test): a click on the 2 mm rim of a shelled box met an edge lying on the XZ square, the square took the click and the sketch landed on XZ. A sketch's curve or a construction line only hides a square it lies in front of. `pi5_case` (the lid sketch) |
| SKETCH tab; Finish Sketch (ribbon, palette, right click) always works, also with a tool running or a value being typed; the camera goes back | Same (`sketch_mode.finish_sketch`) |
| L: lines joined end to end; type the length and Enter (the pointer gives the direction), or the length, Tab, the angle, Enter; the typed length becomes a dimension; a click on the first point closes the shape and the next click starts a new chain | Same: FreeCAD's line tool (on-screen Length/Angle) joined end to end by `sketch_line.py`; one Enter after a value finishes the shape (FreeCAD alone would move to the next field) |
| Ending a line (Luca, 2026-10-13: "no way to end a line"): Esc exits the Line command; the green check or a double-click on the end point ends the chain and stays in the Line tool; a line that ends on existing geometry ends the chain too; Enter completes the tool; right-click: OK / Cancel (Autodesk's sketch basics course, the Create Lines help, forum answers) | Same (`sketch_end_line` scenario): Esc stops the tool; a double-click on the point the chain goes on from, or a line ending on another curve or point, ends the chain and the tool waits for a new first point (the origin and axes do not count); Enter with nothing typed completes the tool (with a value typed it still draws the shape); the right-click menu shows OK at 3 o'clock and Cancel at 9 o'clock while any tool runs: OK ends the tool and keeps what was drawn, Cancel is Esc. Fusion's floating green check: section "The floating green check" (polish-2) |
| R 2-point rectangle, C centre-diameter circle (type the diameter), polygons (6 sides, sides in the panel, size typed) | Same. Circumscribed polygon: the typed size is the radius of the circle it is drawn around (what the preview shows) |
| D: click a curve (or two), place, a value box opens; Enter keeps it, Esc keeps the measured value | Same (`DimensionEditor`). Refuses 0, negative sizes, text and wrong units with the reason in the box; takes expressions (`10+15*2`, `=Parameters.w`). A plain number is in the design's units and the box shows them, like Fusion (a design in inches: "1.5" is 1.5 in; the boxes of Fission 180's own tools too: beta 3 VEX QA) |
| A dimension on a size that is already set: Fusion offers a driven dimension | Made a driven dimension at once (no pop-up), with a message; the sketch never ends up over-constrained |
| Double-click a dimension to change it | Same (also radius/diameter); a driven dimension says it cannot be changed |
| T trim, O offset, X construction, P project, Include 3D Geometry, Mirror/patterns with nothing selected | Same (first pass). T is Fission 180's Trim (press and drag across pieces) since `sf/sketch-tools`; O is Fission 180's Offset with its OFFSET panel (Chain Selection, One Side / Symmetric, Flip, sharp corners) since 2026-11-02 (section "Sketch Offset with Fusion's OFFSET panel") |
| A constraint tool clicked with a selection that does not fit (Parallel with one line) starts and waits for picks | Same (`sketch_tools_ui._Constraint`); FreeCAD alone only noted "Wrong selection" |
| Fix/Unfix with curves selected fixes them where they are | Same: FreeCAD's Block on curves, Lock on points |
| Sketch fillet: click a corner, type the radius | Same: the radius box opens on a new radius dimension |
| Esc stops the tool, a second Esc clears the selection; Esc never leaves the sketch | Same, also with the keyboard in the side panel (after a palette click) or in FreeCAD's value field next to the pointer, right after typing a value |
| E in a sketch: finishes it and starts Extrude with the profile | Same, also with a drawing tool still running, when no value box is shown (before the first click, after a closed loop, after Esc); once a value box is shown its letters go into it, E too (the row on a tool's key below) |
| M moves/copies sketch curves, Del deletes sketch curves, Ctrl+C/Ctrl+X/Ctrl+V copy/cut/paste (the copy hangs on the mouse) | Same (keys handled by the sketch view while a sketch is open) |
| A tool's key (L, C, R, D, T...) switches tools at any time, also halfway through a shape; but while a value box is shown the keys go to it (Autodesk's lesson types L1=20 into the rectangle's box: L is Line's key). Which wins halfway through a shape is not documented (**uncertain**) | Before the first click, or after Esc, a tool's key switches tools. Once a value box is shown (FreeCAD's field or Fission 180's own box), a letter typed into it starts a parameter's name (a new one too) and Esc closes that text box first; after a value typed, letters are a unit ("12 mm"). Until 2026-12-18 a letter that started no existing parameter switched tools from FreeCAD's field (`sketch_qa_keys` R4) |
| Right click: the marking menu with sketch tools and Finish Sketch; OK and Cancel while a command is active | Same (`sketch_marking.py`): Repeat, Delete, Line, Undo, Finish Sketch, Circle, Sketch Dimension, Rectangle; list: Redo, Trim, Offset, Project, Move/Copy, Normal/Construction, Fit, Look At. While a tool runs, OK (3 o'clock) and Cancel (9 o'clock) replace Line and Sketch Dimension. Also after switching to another program and back (Luca saw the part menu there, 2026-10-12), and only in the open sketch's own view: another design's view gives the part menu |
| The dimension box closes when you click elsewhere, finish the sketch or start another dimension | Same; a value that cannot be set (text, or the dimension was undone while the box was open) closes the box and says why. No box is ever left over the part (Luca saw "Invalid constraint index" boxes stay, 2026-10-12) |
| Click inside a closed area of the open sketch: the profile is selected (Shift / Ctrl add, click again drops; Esc, empty space or a curve drop); E / Q extrude the selected | Same (`sketch_areas.py`, Luca R1); the area under the mouse lights up; the picked ones are a stronger blue |
| After Finish Sketch, profiles are shaded, light up and can be clicked; E / Q take them | Same, with FreeCAD's sketch areas (MakeInternals on while Fission 180 is on; older sketches get them when opened); the light-up and selection are FreeCAD's yellow / green |
| SKETCH PALETTE: Linetype (construction), Look At, Sketch Grid, Snap, Slice, Show Profile/Points/Dimensions/Constraints/Projected Geometries | Same (`sketch_palette.py`). Linetype turns orange while new curves are construction (X with nothing selected), and every new sketch starts with normal lines. FreeCAD's constraint/element lists are hidden |
| Closed areas shaded light blue (also where curves cross) | Same (`sketch_regions.py`) |
| Ctrl+Z after Finish Sketch takes the last sketch change back with its effect on the part (one press) | Same: FreeCAD's separate "Sketch recompute" step is undone/redone together with the change before it |
| Editing a sketch features depend on; the part follows. A profile broken by the edit: the feature fails, the user is told | Same; the message next to the mouse names the feature and says to edit again or Ctrl+Z (no FreeCAD balloon) |
| No pop-ups | FreeCAD's notification balloons are off while Fission 180 is on (its messages stay in its list and the Report view) |

## Inference while drawing (`sketch_infer.py`, 2026-10-12)

Built in Python on top of FreeCAD's own line tool (no C++ change, ships in a quick update).
Evidence labels as in `reports/Fusion sketching ViewCube and navigation.md`: **Autodesk**,
**Forum** (old forum posts / tutorials), **Unconfirmed** (to check in real Fusion).

| Fusion (evidence) | Fission 180 | Status |
|---|---|---|
| Holding Ctrl turns off all snapping and automatic constraints while drawing (Autodesk staff on the forum, tutorial) | Same, in every sketch drawing tool: the Ctrl point lands exactly where the mouse is, no coincident/on-curve/level/upright constraint for it, no grid snap. FreeCAD alone gave Ctrl the opposite job (5-degree angle steps) and still jumped to a point under the mouse | Matches |
| Ctrl only frees the point being placed; the line's start keeps what it snapped to (follows from "while picking") | Same: Ctrl on the second click keeps the start's coincident | Matches |
| Hover a point to "acquire" it; at most 3 are kept; the points of the lines drawn in the current command count automatically (Forum, about 2016) | Same: the last 3 hovered points plus every point of the lines drawn since L started (the line's own start excepted: its level/upright snap covers it) | Matches the old forum rule; **Unconfirmed** for today's Fusion (hover time, how many) |
| A dashed guide shows when the pointer lines up with an acquired point (Forum, video titles); colour blue or green, dash pattern and length unknown (Unconfirmed) | A dashed light-cyan guide (Fission 180's own colour) from the acquired point to the pointer, horizontal or vertical; the point snaps onto it within 6 pixels; two guides meet at their crossing; a guide also meets a level/upright/perpendicular direction. The other coordinate keeps the grid snap | Behaviour matches; look **Unconfirmed** |
| What a click on a guide adds (Unconfirmed: no source) | A Vertical/Horizontal constraint between the two points (Fusion's H/V constraint takes two points), like Onshape. Parameter `GuideConstraint` (default on); off: the point is only placed exactly on the guide | **Unconfirmed**, an option |
| A line close to level or upright snaps and gets Horizontal/Vertical (Autodesk); tolerance not published | Within 4 degrees (FreeCAD alone: 2), parameter `HVDegrees` | Tolerance **Unconfirmed** |
| Perpendicular inferred when a new line starts from, or ends on, another line at about 90 degrees (Forum 2015) | Same, within 4 degrees (`PerpendicularDegrees`): snaps to exactly 90, a small right-angle mark at the corner while drawing, a Perpendicular constraint after the click. A line ending on another line goes to the foot of the perpendicular (on that line) | Matches; tolerance **Unconfirmed** |
| Perpendicular beat Vertical in 2015 (Forum idea post) | Level/upright wins (FreeCAD adds it); no Perpendicular on top of it (it would be redundant) | **Unconfirmed** which wins today |
| Parallel to a separate line: no source shows it | Off by default; parameter `Parallel` turns it on (to a line hovered in this command, within 3 degrees, `ParallelDegrees`) | **Unconfirmed** |
| Fusion does not infer from construction lines (Forum) | No perpendicular/parallel to construction lines (they still snap points, like FreeCAD) | Matches |
| One Ctrl+Z per drawn line | Ctrl+Z takes back Fission 180's inferred constraints together with FreeCAD's automatic ones (one step, "Inferred Constraints" glued to the step before); the line itself is FreeCAD's separate step, as for every line | Close: one more press than Fusion (FreeCAD's own two steps) |
| Guides for the points of every drawing tool (Unconfirmed which tools Fusion guides) | 2026-10-13 (`sf/sketch-feel`): rectangle corners (2-point and centre), circle centre and rim point, centre-point arc centre and start, 3-point circle and arc, polygon centre and corner, slot centres. After the click the point is put exactly on the guide and a Vertical / Horizontal point-to-point constraint is added in the same glued step; a point that is no vertex of the shape (a circle's rim) is only snapped. The slot's centre line also gets level / upright / perpendicular (on the slot's side line). The curves a new constraint refers to are held still (a temporary Block) while the shape is made exact | Behaviour **Unconfirmed**; not yet: the centre-point arc's end-angle click and the slot's width click |
| A small glyph beside the line while it snaps level or upright (Autodesk) | Fission 180's own mark near the pointer's end (short stroke under or beside the line) in the guide colour; after the click FreeCAD's glyph takes over. FreeCAD's cursor hint icons cannot be switched off (`Gui::ToolHandler::addCursorTail` has no switch) | Look **Unconfirmed** |
| Press-and-drag from the end of the line being drawn makes a tangent arc (Autodesk) | Same: press on the start of the line being drawn (the end of the last curve) and drag more than 6 px (`DragPixels`): an arc tangent to that curve follows the pointer with Fission 180's preview and a tangent mark; release places its end (snapped to a sketch point, a guide crossing or the grid; Ctrl frees it); the chain goes on from there. Works from a line's and from an arc's end. Arc + Tangent + the end's constraints are one undo step "Tangent arc". A plain click (< 6 px) still does what it did. Setting `TangentArc` (on) | From an arc's end, the snapping, the threshold and the one undo step **Unconfirmed** |
| Fixed geometry green; fully defined black (white on dark) (Autodesk) | Blocked curves and locked points (Fix / Unfix) are painted green (`#4ad66d`) after each of FreeCAD's recolourings (`sketch_mode.FixedColour`); fully constrained stays white. Selection (`#3b5bdb`, the value FreeCAD's own packs write) and hover (`#246eab`) colours are pinned while Fission 180 is on so a selected or hovered line is never the free blue (FreeCAD's Light theme hovers in green); given back when Fission 180 is off. They are FreeCAD-wide: part selection and hover use them too | Shades **Unconfirmed**; a Block on a construction line is green (FreeCAD alone: orange) |
| Undo while the line tool draws | Review fix 2026-10-13: FreeCAD's tool keeps the point it was started on across undo and would join the next line to itself (solver failure). Fission 180 stops and restarts the line tool after every undo / redo and goes on from the newest remaining end, or says "Line: click where to start."; a self-joined Coincident is removed and logged | Matches (no corruption) |

Settings live in FreeCAD's parameters at `BaseApp/Preferences/Mod/Fission180/SketchInference`
(`Enabled`, `CtrlFree`, `GuideConstraint`, `GuidePixels`, `MaxHovered`, `HVDegrees`,
`PerpendicularDegrees`, `Parallel`, `ParallelDegrees`); there is no dialog yet.

How it works (and its limits): FreeCAD computes the snapped point in C++ from the mouse
pixel. Fission 180's filter on the 3D view swallows each mouse event and gives FreeCAD a copy
moved to the pixel nearest to the guide, so FreeCAD's own tool draws the preview and
places the point there; after the click the point is moved exactly onto the guide and the
constraint is added. Limits found while building it:

- A pixel is about 0.1-0.3 mm, so the preview is within half a pixel of the guide; the
  finished geometry is exact (the constraint and an exact move after the click).
- FreeCAD's grid snap stays on for that copy unless it would pull the point off the guide
  (a guide from a point just off a grid line, perpendicular, parallel): then Fission 180
  snaps the free coordinate to the same grid itself (FreeCAD's grid spacing is
  recomputed in Python from the camera, as `ViewProviderGridExtension` does).
- A length typed into FreeCAD's field wins: when the line's end is no longer on the
  guide, the guide is not shown and nothing is added; a level/upright/perpendicular
  direction still applies (also for a line finished with Enter).
- Cost: about 2 ms per mouse move on a 400-curve sketch (8 ms right after a change).
- FreeCAD's click jumps to a point marker under the mouse before any snapping
  (`ViewProviderSketch::mouseButtonPressed` uses the picked point's position): for Ctrl,
  Fission 180 shrinks the view's pick radius for that click.
- Guides: not for the centre-point arc's end-angle click and the slot's width click (the
  point placed is not at the pointer); 3-point circle / arc and circle rim points get the
  snap but no constraint and no exact move after the click (within half a pixel).
- `_check_preview` hides a guide when FreeCAD's preview is more than 3 px away; for circles
  with a radius over about 500 mm the 50-segment preview can exceed that.
- A tangent arc is also offered at a chain's first point when it sits on existing curves
  (tangent to the newest curve ending there). After Ctrl+Z of a tangent arc the Line tool
  waits for a new first point. A drag within 1 degree of the tangent makes no arc.
- FreeCAD's own hint icons for its constraints still follow the cursor; Fission 180's marks
  (guide, right angle, level / upright, tangent) are drawn in the scene.
- Pressing or releasing Ctrl without moving the mouse changes nothing until the next move
  or click.
- A C++ version (`SnapManager::snap`, `DrawSketchHandler::seekAutoConstraint`) would give
  sub-pixel previews and FreeCAD's single undo step; it is not needed for the behaviour.

Scenario `sketch_infer` (all real mouse moves and clicks): Ctrl, guides (also on a sketch
on the XZ plane), perpendicular from and onto a slanted line, level within 4 degrees,
parallel off/on, a typed length beating a guide, undo/redo. 2026-10-13: `sketch_infer_tools`
(guides in every tool, undo, cost under 2 ms per move on a 400-curve sketch),
`sketch_glyphs`, `sketch_tangent_arc`, `sketch_colours` (screen pixels), `sketch_infer_undo`
(undo while drawing, L again mid-line, Leave, a turned plane in a tilted view, a tool started
outside Fission 180). Unit tests `test_sketch_infer_core.py`. Settings added: `TangentArc`,
`DragPixels` (6).

## The remaining sketch tools and constraints (branch `sf/sketch-tools`, 2026-10-13)

Researched before building. Autodesk's own hosts cannot be opened from the sandbox, so
the **Autodesk** rows come from web-search summaries of these pages (titles as Autodesk
names them): Fusion help "Create midpoint lines in a sketch", "Create rectangles",
"Create circles in a sketch", "Create arcs in a sketch", "Create polygons", "Create
slots in a sketch" and "Slots in sketches", "Create conic curves in sketches" and "Conic
curves in sketches", "Project to surface", "Create splines in a sketch", "Trim or extend
sketch geometry", "Add chamfers to sketch geometry", "Project and include geometry in
sketches", "Add a collinear / concentric / midpoint / curvature constraint to a sketch";
the Fusion API reference (SketchCircles.addByTwoTangents / addByThreeTangents with a hint
point, SketchLines.addEdgePolygon, Sketch.addCenterPointSlot, SketchConicCurves.add with
0 < rho < 1, SketchCurve.breakCurve); Autodesk's shortcut table and the blog "15+
Essential Fusion Shortcuts"; the Autodesk support article on wrapping a sketch onto a
surface. **Forum** rows: Autodesk Community threads ("3-Tangent Circle Sketch Tool":
lines only; "Is there a way to specify tangency direction/side": the click picks the
quadrant; "Sketching bug: Escape and Return behave differently for Lines and Splines":
Esc cancels a spline in progress, Enter commits it; "Find sketch objects centre point";
"Curvature constraint unable to select geometry"). **Guess**: no source found; Fission 180's
choice, to be checked in Luca's Fusion.

### New drawing tools

| Tool | Fusion (source) | Fission 180 |
|---|---|---|
| Midpoint Line | Click the middle, then the end (or type the length and angle, then click); the line is symmetric about the first click; repeats; Enter ends (Autodesk) | Fission 180's own tool (`sketch_draw_tools.MidpointLine`): length and angle boxes, a level/upright line snaps and gets Horizontal/Vertical, a first click on a point or curve puts the line's middle on it (Symmetric, FreeCAD's form of Fusion's midpoint constraint); in empty space a point is left at the middle (Guess: keeps the middle to dimension from) |
| 3-Point Rectangle | First corner, second corner (length and direction), third point (width); length and width can be typed; repeats; Enter ends (Autodesk) | Fission 180's own tool: length and angle boxes for the first side, a width box; four lines with coincident corners, one Perpendicular and two Parallel (it stays a rectangle at any angle); typed values become dimensions. (FreeCAD's rectangle has a "3 corners" mode, but it makes a parallelogram through the third click: `DrawSketchHandlerRectangle.h`, checked in FreeCAD 1.1.4) |
| 2-Point Circle | Two clicks are the ends of a diameter; a typed diameter becomes a dimension; repeats (Autodesk) | Fission 180's own tool: diameter box; a click on a point or curve makes the circle pass through it |
| 2-Tangent Circle | Pick 2 lines, then type the radius and/or click: the click picks which of the possible circles (the quadrant) (Autodesk; API hint point; Forum) | Fission 180's own tool: two line clicks (selected lines count), the circle in the pointer's quadrant follows the mouse, radius box; Tangent to both lines, a typed radius becomes a dimension |
| 3-Tangent Circle | Pick 3 lines (lines only: Forum, Autodesk staff); the circle nearest the pointer (API hint point) | Fission 180's own tool: three line clicks, then the circle of the possible ones (incircle and excircles; two between parallel lines) whose centre is nearest the pointer follows it; a click places it; Tangent to all three |
| Tangent Arc | Click an end point of existing geometry (the arc starts tangent there), click the end or type a radius; repeat; Enter ends (Autodesk). The Line tool's press-and-drag arc is the other way in (Autodesk blog) | Fission 180's own tool: first click on the end of a line or arc, the arc follows the pointer, radius box, Tangent at the start, the far end snaps like any point |
| Edge Polygon | Click the two ends of one edge (or type its length and angle), set the number of sides, click the side the polygon goes to (Autodesk) | Fission 180's own tool: edge length, angle and sides boxes (U / J change the sides, as the other polygons), the third click picks the side; equal sides on a construction circle like Fission 180's other polygons |
| Overall Slot | Click the two ends of the slot (overall length; distance and angle can be typed), then click or type the width (Autodesk) | Fission 180's slot tool, overall mode: length, angle and width boxes; a construction line along the overall length |
| Center Point Slot | Click the slot's centre, then an arc centre, then the width (click, or type the diameter of the ends) (Autodesk; API: width, half length, angle; a construction centre line) | Fission 180's slot tool, centre-point mode: the clicked centre sits on the middle of a construction centre line |
| Conic Curve | Click the start, the end, the apex; drag the rho handle or type rho (0 < rho < 1; elliptical below 0.5, parabolic at 0.5, hyperbolic above); Enter; guidelines from the ends to the apex give tangency (Autodesk; API) | Fission 180's own tool: an exact rational quadratic B-spline (poles start, apex, end; apex weight rho/(1-rho), held by a Weight constraint), two construction guidelines from the ends to the apex; after the apex the curve's shoulder follows the pointer (along the line from the chord's middle to the apex) and a click sets rho, or type it in the rho box (0.5 to start), Enter |
| Project to Surface | Pick faces, then sketch curves / edges / points; Projection type Closest Point or Along Vector; OK (Autodesk) | Fission 180's own tool with a small panel above the sketch palette (Faces and Curves counts, Projection Type, Next, OK, Cancel): click faces, Next (or Enter), click sketch curves or body edges, OK (or Enter); Esc cancels. The result is a "Projected Curves" object of the sketch (3D curves that follow their faces and curves when the design recomputes): FreeCAD sketches are flat, so the curves cannot live in the sketch itself; since sketch-2 they belong to it (browser, visibility, timeline step, delete: section "Sketch, part 2"). An origin or construction plane or axis drawn in front of the part is looked through: a click takes the face, edge or corner behind it, as Project (P) does (`sketch_project_tool.first_through_glyphs`; before, the plane took the click and nothing was picked; scenario `construction_click_through` B) |

### New constraints

| Constraint | Fusion (source) | Fission 180 |
|---|---|---|
| Collinear | Click two lines; they come onto one line; a badge shows (Autodesk) | Tangent between the two lines (in FreeCAD's solver a line-line tangency is exactly collinear) |
| Concentric | Click two circles / arcs / ellipses; their centres meet (Autodesk) | Coincident between the two centres |
| Midpoint | Click a point, then a line (or the other way); the point goes to the line's middle (Autodesk; Autodesk blog) | Symmetric (the line's two ends about the point); for an arc: the point on the arc, held at its middle by two hidden helper lines (centre to point, square to the chord between the arc's ends), shown and deleted as one constraint (`sketch_arc_middle`; until 0.1.0-beta.4.5.0 a visible construction line and four constraints, whose Symmetric is redundant on a half circle) |
| Curvature (G2) | Pick a spline and a curve chained to it; smooth G2 join (Autodesk); in practice spline-to-spline (Forum) | FreeCAD's solver has no curvature constraint (19 constraint types in `Sketcher/App/Constraint.h`, none for curvature; no curvature class in `planegcs/Constraints.h`). Spline + line: exact G2 (tangent end to end plus the spline's third pole on the line: curvature 0 at the joint, checked in FreeCAD). Spline + arc / circle / spline: Tangent (G1) and a note saying so |
| The pick flow (all four) | Start the command, click the two things, the constraint is added, the command waits for the next pair; with two fitting things selected first it applies at once; Esc ends (Autodesk "select the geometry to constrain"; the rest Guess) | Same, with a hint next to the pointer for each click; a wrong pick says why and waits |

### FreeCAD's tools under the SKETCH tab: the audit

| Tool | Fusion (source) | FreeCAD 1.1.4 as it was | Fission 180 now |
|---|---|---|---|
| 2-Point / Center Rectangle | Repeats until Enter / Esc; width and height boxes; H/V sides, coincident corners; the centre one has a centre point (Autodesk; Forum) | Same (continuous mode, value boxes, H/V; centre point + Symmetric) | Unchanged |
| Center Diameter / 3-Point Circle | Diameter box; repeats (Autodesk) | Same (FreeCAD's circle box shows the diameter) | Unchanged |
| 3-Point / Center Point Arc | Start, end, a point on the arc / centre, start, end (Autodesk) | Same order | Unchanged |
| Ellipse | Centre, major axis, minor axis (Autodesk) | Same order; FreeCAD also adds its axis lines and foci as construction | Unchanged (the foci are FreeCAD's) |
| Center to Center Slot | Click the two arc centres, then click or **type the width** (the diameter of the ends) (Autodesk) | The third value box is the end **radius**: typing 10 made a 20 mm wide slot | Fission 180's slot tool, centre-to-centre mode: a width box; a typed width becomes the ends' diameter dimension |
| Three Point Arc Slot | The two end centres, a point on the centre arc, the width (Autodesk) | Not in FreeCAD: the menu ran the centre-point arc slot | Fission 180's own tool: width box; outer and inner arcs and two end caps, concentric, joined tangent end to end (a construction centre arc would be redundant for FreeCAD's solver, so there is none) |
| Center Point Arc Slot | Centre, start, end, width (Autodesk; Inventor help for the same tool) | Same clicks | Unchanged |
| Fit Point / Control Point Spline | Click points; Enter or the check commits the spline; Esc cancels the spline in progress (Autodesk; Forum) | Right click or Esc commits; Fission 180's Enter ("complete the tool") dropped the spline. FreeCAD's command runner also closes the spline tool's undo step right after the tool starts, so the points clicked were in no undo step (Ctrl+Z after a spline undid the step before it) | Enter and OK in the right-click menu make the spline and end the tool; Esc cancels the spline in progress (nothing of it stays); the finished spline is one Ctrl+Z (Fission 180 reopens the step at the first click) |
| Point | Click points; repeats (Autodesk) | Same | Unchanged |
| Fillet | Pick a corner or two curves, type the radius (Autodesk) | Radius from the mouse | Unchanged (Fission 180 already opens the radius box) |
| Chamfer | Pick a corner or two lines, drag or type the distance; Equal distance / Distance and angle / Two distances (Autodesk) | Distance from the mouse, no dimension | Fission 180's Chamfer (2026-10-14, section at the top) |
| Trim | Hover shows the piece, a click deletes it back to the nearest intersections, **press and drag across several pieces trims each one**, a curve with no intersection is deleted (Autodesk) | Click trims; no drag | Fission 180's Trim (T): a click trims as FreeCAD's trim does, a press-drag trims every piece the pointer crosses (one undo step) |
| Extend | Hover previews, **one click** extends to the nearest (extended) intersection; nothing in range: nothing happens (Autodesk) | Two steps: click the curve, then drag its end and click again | Fission 180's Extend: hover preview, one click extends the clicked end to the nearest curve it meets; the end gets a point-on-curve constraint |
| Break | Click a curve: it is broken at the intersections nearest to the click into 2 or 3 pieces, joined by constraints (Autodesk API breakCurve; Autodesk help) | FreeCAD's Split: the curve is split at the clicked point | Fission 180's Break: at the nearest intersections on each side of the click (2 or 3 pieces, coincident joints; a circle becomes two arcs joined at both cuts); a curve with no intersection says so |
| Sketch Dimension, Toggle Construction, Intersect | D / X / Intersect as Fusion (Autodesk) | Same (D: Fission 180's value box since 2026-10-10) | Unchanged |

### Keys (Autodesk shortcut table)

Fusion's sketch defaults: L Line, R 2-Point Rectangle, C Center Diameter Circle, D Sketch
Dimension, T Trim, O Offset, P Project, X Normal/Construction (and, everywhere, E Extrude,
Q Press Pull, M Move/Copy, S the toolbox). No other sketch tool has a default key. T runs
Fission 180's Trim and P Fission 180's Project (`config.PREFERRED`).

## Spline tangent handles (design 2026-12-18, built 2026-12-18)

Fusion (behaviour only; Autodesk help "Fit Point Spline", tech tips; **Guess** where marked):
a fit point spline shows a **tangent handle** at each fit point when the spline is selected:
a short line through the fit point, along the curve's tangent, with a dot at each end. Dragging
a dot turns the handle (the tangent's direction) and lengthens or shortens it (its
**magnitude**: a longer handle carries the curve further along the tangent before it bends).
A handle that was touched stays shown and behaves as a sketch line: it can be dimensioned (its
angle, its length), constrained (Horizontal, Vertical, Parallel, Collinear / Tangent to another
curve) and deleted (the fit point goes back to a free tangent). Every change is one undo step.

What FreeCAD's solver can hold (measured headless in FreeCAD 1.1.4, a cubic interpolating
spline through (0,0), (20,15), (40,0), (60,10), its internal geometry exposed, its fit points
blocked):

| Model | Result |
|---|---|
| A construction line centred on the fit point (Symmetric) with TangentViaPoint to the spline at the fit point | Accepted and solved, but the line only follows the spline: an Angle on it is a **conflict**, a drag of its end moves the fit points (solve -3). The spline as FreeCAD's interpolation tool makes it is C2 (every interior knot simple): with its fit points fixed the tangent there is fully set, a handle has nothing to move |
| The fit point's knot raised to multiplicity 2 (`BSplineCurve.insertKnot(u, 1)`, the shape unchanged) | The curve is C1 there: the two poles beside the knot lie on the tangent with the fit point between them (cross product 0, opposite sides) |
| A construction line between those two poles (Coincident to their centres) | Solves, no conflict, no redundancy. **Angle 30 deg on it: the spline's tangent at the fit point is exactly 30 deg**, the fit points do not move. **A length on it**: solves; the curve near the fit point follows (the magnitude) |

So the design (direction **and** magnitude in FreeCAD's own solver, no core change):

1. **Activate a handle** (the first drag of its dot, or right-click the fit point > Tangent
   Handle): raise the spline's knot at that fit point to multiplicity 2 (Sketcher's own knot
   multiplicity change: the shape stays), then add a construction line between the two poles
   beside it, joined to their centres. The magnitude relation is then exact and needs no
   Fission-side maths: for a cubic, the derivative at the knot is 3 (P_b - P_a) / (span of
   the two knot intervals), so the handle's length is the tangent's magnitude times a
   constant of the knots. One undo step "Tangent Handle".
2. **Show** (Fusion's look): while the spline is selected, an inactive handle of each fit point
   is drawn as a thin line along the tangent with two dots (no geometry until it is used); an
   active one is the construction line itself (FreeCAD draws it; its dots are the poles'
   centres, the control circles stay hidden as Fission already hides them).
3. **Drag**: a dot of an active handle is a point of a sketch line: FreeCAD's own drag moves it
   under the solver (the fit point stays, the curve follows). One undo step per drag.
4. **Dimension / constrain**: the handle is an ordinary construction line: Sketch Dimension
   gives its angle (to an axis or a line) and its length; Horizontal / Vertical / Parallel /
   Collinear with another line make the spline leave the fit point along that line (Fusion's
   "tangent to"); Tangent to an arc: Tangent between the handle and the arc at the fit point.
5. **Delete** the handle: the line goes; the knot stays doubled (the shape does not jump).
   **Guess**: Fusion returns to a free tangent; reducing the multiplicity back would move the
   curve, so Fission keeps the shape.
6. Older splines (simple knots) get the knot raised only when a handle is activated; nothing
   changes in a file by opening it.

**Built** (`sketch_spline_handle.py`, the overlay, drag and menu in `sketch_spline_handle_ui.py`):
the handles of a selected fit point spline show as thin blue lines along the tangent with a dot
at each end; a press on a dot and a drag makes the handle (if it was not) and moves its end,
the fit points held still while dragging (temporary Block constraints, taken out before the
undo step closes), one undo step "Tangent Handle"; right-click a fit point (or with it
selected) > Tangent Handle makes it. At an end of the spline the fit point is the end pole: the
handle is centred on it as in Fusion (one end joined to the next pole, the line Symmetric about
the end pole; until 2026-12-18 round 6 it ran from the end along the first pole leg). Deleting a
handle keeps the curve's shape (the knot stays doubled) (**Guess**: what Fusion does could not
be confirmed from here). Not built:
a handle's own glyph when the spline is not selected; Fusion's look of a dragged handle's dots
(Fission's square dots).

Tests written with it: unit (which poles flank a fit point, from knots and multiplicities);
scenario with real input: a fit point spline drawn by clicks, its fit point's handle dragged
(direction and length change, the fit points stay), Ctrl+Z, a 30 deg angle dimension on the
handle (the tangent reads 30), Collinear with a line, save and reopen. They fail on the old
code (no handle). Done: unit `test_sketch_spline_handle`, scenario `sketch_spline_handles` (the drag, Ctrl+Z / Ctrl+Y, right-click > Tangent Handle, an Angle on the handle, save and reopen).

## Known gaps

| Fusion | Why not yet |
|---|---|
| Shift to force a midpoint; guides for the arc's end-angle click and the slot's width click | Not built (`sketch_infer.py`) |
| A typed line angle measured from the previous line, if a newer Fusion does that (the forum threads found are from 2016 to 2020 and say: from the X axis) | Fission 180 measures it from the X axis, as those threads describe |
| Chamfer and Fillet: a drag arrow on the corner | The pointer gives the size as it moves (no arrow to drag); a line and an arc work since sketch-2 |
| Project to Surface: the projected curves inside the sketch itself | FreeCAD sketches are flat: the curves are a "Projected Curves" object that belongs to the sketch (sketch-2: listed under it, shown, hidden and deleted with it, part of its step); they cannot be dimensioned or constrained from the sketch, and Break Link is not built |
| Include 3D Geometry off the sketch plane: the curves inside the sketch itself, dimensions to them | An "Included Curves" object of the sketch (section "Include 3D Geometry keeps its place in space"): one curve can be selected, deleted or broken from the link (Project to Surface's and Isoparametric curves too, and by the AI), work points and axes are included; not dimensioned or constrained from the sketch (FreeCAD's solver is flat) |
| Conic: dragging the rho handle of a finished conic, rho shown as rho | After the click the curve keeps FreeCAD's Weight constraint (w = rho / (1 - rho)) on the apex pole; its pole circles show while the sketch is open |
| Curvature (G2) between a spline and an arc, circle or other spline | FreeCAD's solver has no curvature constraint: those get Tangent (G1) and a note; G2 only with a line |
| 2-Tangent / 3-Tangent Circle tangent to arcs and circles | Lines only (Fusion's 3-Tangent Circle is lines only too: Forum) |
| Guides (inference) for the width click of the slots and the 3-Point Rectangle, the conic's rho | Not built (as for FreeCAD's tools above) |
| Fusion's constraint glyph look | FreeCAD's glyphs, recoloured (no red) |
| 3D Sketch: the manipulator's rotation handles (turn the drawing plane), the plane cycled by a key | Drag one of the manipulator's three balls: 5 degrees a step, a click straightens (**Guess**); no key cycles the plane |
| 3D Sketch: a spline whose points all lie on the sketch plane, drawn with the box checked, is a curve of the sketch | It is a 3D curve (no profile); turn 3D Sketch off for a flat spline (lines on the plane are sketch lines) |
| Sketch double-click chain for curves touching across line types | The chain keeps to the clicked curve's line type (Guess) |
| Shift to show hidden midpoints | Every midpoint is offered (no hidden ones) |
| Snapping to an edge or corner of the part that is not projected projects it (Autodesk "Auto project edges on reference") | Built in wave 7 (sketch-c, `sketch_reference.py`) |
| A rectangle drawn over a projected rounded outline (FreeCAD 1.1.4 limit) | Fixed 2026-10-18: FreeCAD's sketch areas (WireJoiner, "tight bound") make no area where an arc ends tangent on the middle of a line (a sharp rectangle over a rounded outline lost the big area). Right after FreeCAD computes a sketch, `sketch_area_fill.py` adds the areas Fission 180's own region finder sees (`sketch_regions`) to its InternalShape; FreeCAD's own areas keep their numbers. Extrude's "could not make an area" message stays as a safety net |
| Every closed area is a profile, also where a line crosses a circle inside another area (a line across a face to find its middle and a circle on it: each half of the circle is a profile) | FreeCAD 1.1.4 made no area at all for this layout (the whole sketch lost its areas; Extrude took the face; Luca 2026-10-18). `sketch_area_fill.py` adds them as above. Golden `sketch_face_line_through_circle`, `_half`, `sketch_line_through_circle_overhang`; scenario `sketch_line_through_circle` (real clicks: line, circle on its middle, E, a click in each half) |
| Rectangles drawn side by side in one sketch, a shared side drawn twice (an L of three) | FreeCAD 1.1.4's area maker gives up on lines drawn over each other and printed a red "Condition failed" and "Failed to make face for sketch" on every compute, for areas Fission 180 then added right. Since 2026-12-18 a sketch whose lines lie over each other (`sketch_area_fill.overlapping_lines`, checked when its geometry changes), or whose areas FreeCAD made none of, gets all its areas from Fission 180 (`Fission180Areas`, MakeInternals off): FreeCAD no longer tries, nothing red. Check `extrude_whole_sketches_check` (no such line in the run) |
| Auto project from a face changed by a later step (a fillet on its edges, a hole in it) | The outline is the face of the step the sketch hangs on (stable when the later step is suppressed): a fillet's rounded corners or a later hole are not in it; P adds them |
| Fusion's exact glyph pictures | Fission 180's own (Guess) |
| Offset: Direction Two Sides (a distance for each side) | Not built: One Side and Symmetric are |
| Offset of splines, ellipses and conics: they follow the original and keep a dimension | Made (since 2026-12-21, also in chains with lines and arcs), but fixed in place (Block): no dimension, and it does not follow later edits of the original, as FreeCAD's solver has no "at a distance from a spline". The OFFSET panel says so. Offset again after a change |
| Offset: the offset glyph (delete it to unlink), right-click "Add Offset Dimension" | Not built: one dimension and unseen constraints; the arrow, the pointer (or a press-drag) gives the distance |
| Offset: an inner offset whose curves would cross each other further away (a narrow notch closing up) | Only a curve that turns over or vanishes is caught (held at the largest that fits); crossings between far apart curves are not trimmed |
