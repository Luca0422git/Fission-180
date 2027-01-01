# SPDX-License-Identifier: LGPL-2.1-or-later
"""What each tool says about itself in tools/list: one or two sentences.

An AI pays for every character of the tool list, in every conversation. So the list carries
these short texts, and the tool's whole description (its define() call: every rule, every
option of the dialog) is where the AI meets it when it needs it:
  * get_help with the tool's name: the full description, every argument, the examples;
  * a call whose arguments are not right: the answer adds the full rule of each argument it
    names (wire.rules_text);
  * docs/ai/reference/<tool>.md, which docs_read reads.

Writing one: what the tool does and when to take it, then only the rules an AI gets wrong
without being told (which way a distance goes, what must exist first, what is refused). What
an argument's own description says is not repeated. The words an AI would search for come
first: Claude's tool search matches them. A tool without an entry here gets the start of its
full description (wire.short), so a new tool works at once: add its line before the size
test (test_ai_wire) says the list grew too big.

Pure data: no FreeCAD, no Qt.
"""

from .. import study_kinds

_SF = "Sizes left out follow the design's plastic rule and keep following it."
_ANIM = "The action ENDS at `at` seconds; at 0 sets how the storyboard starts."
_SHEET_EDGE = (
    "A sheet edge is a straight top or bottom edge next to a side face as thick as the sheet."
)

BRIEF = {
    # -- the first sixteen --------------------------------------------------------------------
    "get_design": "The open design in short: bodies (volume, box), steps with their ids, user "
    "parameters, sketches. inspect_design says more (valid, errors, snapshot).",
    "screenshot": "A picture of the Fission 180 window's 3D view (needs the window). render "
    "also works without it.",
    "measure": "Distance and angle between two picks a and b (X / Y / Z distances, nearest "
    "points), or the size of a alone (length, radius, area). Each picks one element; a alone may "
    "pick two: from one to the other.",
    "create_sketch": "Draw closed shapes in a new sketch, for extrude, revolve, hole, "
    "emboss... Shapes inside each other: the inner one is a hole. Sketch on a plane (+ offset), "
    "or on a flat face when it must follow the part. Repeated features: draw them all in one "
    "sketch. A number may be a parameter's name or a formula. Each geometry item has exactly "
    "one shape; every shape comes fully locked.",
    "extrude": "Extrude a sketch's areas (or a flat face) into a solid, or cut with it. "
    "distance goes along the plane's plus side (XY +Z, XZ +Y, YZ +X); flip goes the other way: "
    "a cut from a sketch on top of the part needs flip: true. Without regions the outer areas "
    "are used and shapes inside them are holes. A join or cut acts on the shown bodies it "
    "reaches, in the active component and in others: bodies names which; a cut that reaches none "
    "is refused.",
    "revolve": "Revolve a sketch's areas (or a flat face) round an axis: X, Y, Z, sketch_h / "
    'sketch_v (the sketch\'s own axes), {"sketch": id, "at": [x, y]} (its line there), '
    '{"sketch": id, "construction": [[x1, y1], [x2, y2]]} or {"edge": selector}.',
    "fillet": "Round edges with one radius. Pick by edges, faces (their sharp edges) and / or "
    "features (step ids). Several radii, variable, chord or asymmetric: fillet_sets. A radius "
    "that does not fit is refused with the largest that does.",
    "chamfer": "Bevel edges: distance (equal), distance + distance2, or distance + angle. Pick "
    "edges as for fillet.",
    "hole": "Drill holes into the part: from a sketch with a circle at each centre (of any "
    "size: diameter or size counts; the posts' own sketch will do), or one hole with face + at. depth or "
    "through_all. Counterbore, countersink, tapped, clearance and pipe-thread holes: hole_type, "
    "tap_type, size (M6x1, 1/4-20 UNC) and fastener.",
    "pattern": "Repeat steps (features) in rows (rectangular: direction, spacing) or around an "
    "axis (circular: axis, angle). count includes the original. Patterns of faces or bodies: "
    "rectangular_pattern, circular_pattern, pattern_on_path, mirror.",
    "shell": "Hollow the current body to a wall thickness, removing (opening) faces; body: "
    "true hollows it closed.",
    "set_parameter": 'Create or change a user parameter: a number or a formula ("width / 4"). '
    "Everything that uses it updates.",
    "undo": "Undo the last change (each AI change is one undo step).",
    "redo": "Redo what undo took back.",
    "save": "Save the design where it is, or at path (full path, .FCStd). Replacing another "
    "file must be confirmed by the person.",
    "export": "Export bodies to a file: step, iges, brep, stl, stl_ascii, obj, 3mf, or dxf "
    "(one sketch or flat face). The answer lists what the file does not keep.",
    # -- how to work --------------------------------------------------------------------------
    "plan_approach": "Call this first for any job bigger than one step (a new part, a mesh to "
    "a solid, make it editable, will it break, mill, print, draw, animate). Give the person's "
    "words; it reads the open design and answers the route (tools in order, the cheapest that "
    "does the job), the questions to ask the person first with defaults, and what is slow. "
    "Read-only, well under a second.",
    "ask_person": "Ask the person questions in a form of the AI app, where it can show one; "
    "elsewhere it answers at once that you should ask in your reply (always fine to do).",
    "show_workspace": "Show a workspace in the window so the person sees what you do. Never "
    "needed to call a tool. view hides everything but the bodies: only when the person asks.",
    # -- sketch -------------------------------------------------------------------------------
    "create_curve_sketch": "A sketch of open curves and points: paths, rails and rib / web "
    "curves for sweep, loft, pipe, rib, web, pattern_on_path, split_body; points for holes. "
    "Closed areas: create_sketch.",
    "add_to_sketch": "Draw more in an existing sketch: closed shapes (geometry, items as in "
    "create_sketch), open curves and points (curves), or construction lines. Coordinates are "
    "the sketch's own x / y. What is built from it updates.",
    "get_sketch": "Read a sketch: plane, curves and constraints by index (from 0), dimensions, "
    "degrees of freedom, conflicts, closed areas with a point inside each (for regions), "
    "projected and kept curves. Those indexes are what the other sketch tools take.",
    "sketch_constraint": "Add a geometric constraint to sketch curves (by index, with the "
    "point that matters): coincident, horizontal, vertical, parallel, perpendicular, tangent, "
    "equal, midpoint, symmetric (third item: the mirror line)... A conflicting one is not "
    "added.",
    "sketch_dimension": "Add a driving dimension to a sketch: distance (two points, point and "
    "line, or one line's length), distance_x / _y, radius, diameter, angle. value or "
    "expression. A name without a dot (slot_width) can be used in formulas.",
    "set_sketch_dimension": "Change a sketch dimension by name (base.width, d7) or index. "
    "value or expression; an empty expression removes the formula.",
    "sketch_delete": "Delete curves, constraints, projected or kept 3D curves of a sketch by "
    "index (get_sketch). Later indexes move down.",
    "sketch_break_link": "Break Link: projected and kept 3D curves become the sketch's own "
    "and stop following the model. Indexes move.",
    "sketch_polygon": "Add a regular polygon to a sketch by its centre and a point (an edge's "
    "middle when circumscribed, else a corner).",
    "sketch_trim": "Trim sketch curves: each point removes the piece of curve nearest it, up "
    "to its neighbouring crossings. Indexes can move.",
    "sketch_text": "Write text in a sketch; its letters are areas to extrude or emboss "
    "(profile: the text's id).",
    "sketch_draw": "More sketch drawing tools, by the points you would click, in order: "
    "midpoint_line [middle, end]; rectangle_3point [corner, corner, far side]; circle_2point; "
    "circle_3point; circle_2tangent / circle_3tangent: lines + [a point near it]; arc_3point "
    "[start, on it, end]; tangent_arc: from + [end]; edge_polygon [p1, p2, side] + sides; "
    "slot_* [first, second] + width; arc_slot [end, on the arc, end] / arc_slot_center_point "
    "[centre, start, end] + width; conic [start, end, apex] + rho; ellipse [centre, major end, "
    "minor end]; splines: their points. Sizes given become dimensions.",
    "sketch_modify": "Change sketch curves: fillet / chamfer (points at corners), extend "
    "(points near the end), break (points on pieces), offset (curves, distance: + outside a "
    "closed chain, right of an open one), toggle_construction (curves). Indexes can move.",
    "sketch_pattern": "Repeat sketch curves (by index), tied to the originals: mirror (line), "
    "rectangular, circular (center) or move_copy (dx, dy, rotate about about).",
    "sketch_project": "Bring model geometry into a sketch; it follows the model. project: "
    "edges, faces or body flattened (they make profiles); include_3d: reference curves left in "
    "space; intersect: where the plane cuts them; project_to_surface: sketch curves onto "
    "faces; isoparametric: U / V curves of a face.",
    # -- create -------------------------------------------------------------------------------
    "sweep": "Sweep a profile (sketch or flat face) along a path; type rail adds a guide "
    "rail, surface a guide surface. distance is the share of the path, 0..1.",
    "loft": 'Loft through profiles in order: {"profile": sketch id}, {"profile": id, '
    '"region": [x, y]}, {"face": selector} or a sketch point {"point": {"sketch": id, "at": '
    "[x, y]}} (first or last only), with rails or a centerline.",
    "rib": "Rib: a thin wall from an open sketch curve, growing in the sketch plane until it "
    "meets the part; always joined.",
    "web": "Web: a thin wall from open sketch curves, growing out of the sketch plane until "
    "it meets the part; always joined.",
    "emboss": "Raise (emboss) or sink (deboss) a sketch's areas or text on faces, wrapped "
    "round curved ones.",
    "thread": "Thread on cylinder faces (a shaft or a hole). The size comes from the face "
    "unless given. modeled: true cuts the real groove, false is cosmetic. To print it: "
    "clearance 0.1 on both parts, or 0.2 on one (a looser fit, mm).",
    "primitive": "Box, cylinder, sphere or torus in one call, on an origin plane, a flat face "
    "or a construction plane; offset starts it above that plane. box: x, y (first corner), length, width, height; cylinder / sphere: x, y (centre), "
    "diameter. A negative height goes below the plane.",
    "coil": "Coil: spring, helix or flat spiral, by revolutions / height / pitch.",
    "pipe": 'Pipe along a path: {"sketch": id, "curve": i} (get_sketch index) or {"edges": '
    "selector}; solid or hollow.",
    "gear": "Involute gear: spur, internal or rack; metric module or english " "diametral_pitch.",
    "code_part": "Make a part from a short program, kept as one step: for parts with rules (rows, rings, "
    "honeycombs, formulas, families of sizes). Its own small language, close to Python: read get_help topic "
    "code once first. param(...) values stay changeable (values, set_model_parameter).",
    "rectangular_pattern": "Rectangular Pattern of steps, faces or bodies in one or two "
    "directions. quantity counts the original; distance is the whole span (extent) or between "
    "copies (spacing).",
    "circular_pattern": "Circular Pattern of steps, faces or bodies round an axis: X, Y, Z, "
    '{"edge": selector} or {"face": selector} (a round face). quantity counts the original.',
    "pattern_on_path": 'Pattern on Path: repeat along a sketch curve, {"sketch": id} or '
    '{"sketch": id, "curve": i}.',
    "mirror": 'Mirror steps, faces or bodies about XY, XZ, YZ or {"face": selector}.',
    "pattern_components": "Pattern a whole component (linked copies), in rows or round an "
    "origin axis.",
    "insert_hardware": "Insert standard hardware as its own component: screws, nuts, washers, "
    "O-rings, bearings, retaining rings, pins, keys, standoffs, heat-set inserts, magnets. "
    "Where: face + at (its hole is made too), an existing hole (edge or wall; size and seat "
    "come from it), onto a screw (nut, washer), or sketch + point; similar: true does every "
    "alike hole. standard, e.g. iso4762 (socket head), iso7380 (button), iso10642 "
    "(countersunk), iso4017 (hex), iso4032 (nut), iso7089 (washer), asme_shcs, bearing, "
    'insert. size "3" = M3, "1/4", "6202". All: get_help.',
    # -- modify -------------------------------------------------------------------------------
    "press_pull": "Press Pull / Offset Face: push or pull faces by distance (negative pushes "
    "in, and makes a hole wider: -0.5 on its round face is 1 mm more across), or round edges, "
    "or change a fillet through its face.",
    "fillet_sets": "Fillet or chamfer several edge groups with their own sizes in one step; "
    "also chord length, variable radius (start, end, points) and asymmetric fillets.",
    "rule_fillet": "Rule Fillet: round every edge a rule finds, found again when the part "
    "changes: all edges of faces / features, or those between two groups.",
    "full_round_fillet": "Full Round Fillet: replace each centre face picked (a rib's top) by "
    "a round touching both side faces.",
    "draft": "Tilt faces for a mould. plane: the fixed plane, its outward side the pull "
    "direction; a positive angle narrows the part toward it.",
    "scale": "Scale bodies or a sketch by factor, or bodies by factors [x, y, z], about the "
    "origin or a corner.",
    "combine": "Combine: join, cut or intersect bodies (step ids). It uses the tool bodies as "
    "they stand at its place in the timeline.",
    "split_body": 'Split a body into pieces with XY | XZ | YZ, {"construct": id}, {"face": '
    'selector, "of": step id}, {"body": step id} or {"sketch": id, "curve": i}.',
    "split_face": "Split faces of a body with a plane, face, edge or body, e.g. to draft or "
    "colour the parts apart.",
    "silhouette_split": "Split a body, or only its faces, along its outline seen from a "
    "direction.",
    "replace_face": "Move faces of a body onto a target plane or face.",
    "delete_face": "Delete faces and heal the gap (takes away a fillet, a hole, a boss).",
    "remove_bodies": "Remove bodies from here on in the timeline (a step; the history before "
    "keeps them).",
    "delete_bodies": "Delete bodies from the whole history.",
    "move_copy": "Move or copy bodies, faces or components: free (dx, dy, dz, rx, ry, rz), "
    "translate, rotate (axis, angle, pivot), point_to_point, point_to_position.",
    "align": 'Move a body so that its pick "from" lands on "to" (faces, edges, corners, '
    "planes, axes).",
    "physical_material": "Give a body its physical material (density, look): steel, "
    "aluminium_6061, abs, pla... (list_materials).",
    "list_materials": "List the physical materials (density) and appearances (colour).",
    "appearance": "Colour a body or some faces without changing its material: look (a library "
    "key) or color [r, g, b]. When faces have looks of their own, keep_face_looks must be "
    "given.",
    "capture_design_history": "Timeline off (on: false freezes every body into one step) or "
    "on again.",
    # -- surface ------------------------------------------------------------------------------
    "surface": "SURFACE tab tools: surface extrude, revolve, sweep, loft, patch, ruled, "
    "offset, trim, untrim, extend, stitch, thicken, boundary_fill, reverse_normal. refs / "
    "refs2 / refs3 are the dialog's selection boxes in order (profile; path, axis or tools; "
    "rails). options are the dialog's fields: distance, taper, angle, thickness, operation, "
    "continuity, ruled_type, extend_type, tolerance...; each kind's list: get_help topic "
    "surface.",
    "surface_modify": "Fillet, chamfer, press_pull, delete_face or merge on a surface body "
    "(open faces, no volume). On a solid use fillet, chamfer...",
    # -- construct ----------------------------------------------------------------------------
    "construct_plane": "Construction plane that follows the part. preset and its refs: "
    "OffsetPlane (plane or flat face; distance), PlaneAtAngle (line; angle), TangentPlane "
    "(round face), Midplane (two planes / faces), PlaneTwoEdges, PlaneThreePoints, "
    "PlaneAtPoint (face, point), PlaneAlongPath (edge; fraction).",
    "construct_axis": "Construction axis that follows the part. preset and its refs: "
    "AxisCylinder (round face or edge), AxisNormal (face, point), AxisTwoPlanes, "
    "AxisTwoPoints, AxisEdge (straight edge).",
    "construct_point": "Construction point that follows the part. preset and its refs: "
    "PointVertex, PointTwoEdges, PointThreePlanes, PointCenter (round edge or ball), "
    "PointEdgePlane, PointAlongPath (edge; fraction).",
    "coordinate_system": "User coordinate system in the active body: a frame to sketch on, "
    "measure from or attach to; on: a pick it follows.",
    # -- assemble -----------------------------------------------------------------------------
    "new_component": "Make a new empty component with its own body and make it active: the "
    "next sketches and features go into it (the first solid fills that body; new_body too).",
    "components_from_bodies": "Put each body into a component of its own, so joints can move "
    "it.",
    "copy_component": "Copy a component: a linked copy, or new: true for an independent one. dx, dy, "
    "dz with a parameter follow it.",
    "activate": "Make a body or component the one you work in. Not an undo step.",
    "new_body": "Make a new empty body in the active component and make it active.",
    "joint": "Joint: the first component moves so its snap point meets the second's. Parts "
    "already in place: as_built_joint. type rigid, revolute, slider, cylindrical, pinslot, "
    "planar, ball.",
    "edit_joint": "Set a joint's limits (how far it turns or slides), offset, angle or flip.",
    "drive_joint": "Move a joint to an angle and / or slide, within its limits.",
    "tangent_relationship": "Keep a face of one component touching a face of another while they "
    "move (follower on a cam). First give the cam a revolute joint, the follower a slider.",
    "move_to_component": "Move bodies or components into a component (left out: the top level). "
    "They stay in place.",
    "find_bodies": "Bodies of a size (mm, corner to corner of their box) and / or inside a box, "
    "smallest first: an imported assembly's screws.",
    "list_configurations": "The design's variants (configurations): names, the active one, values.",
    "edit_configurations": "Make and change the design's variants (configurations), a table: "
    "create, add_columns (what differs), add, set, activate... (rules: get_help).",
    "edit_theme_tables": "Columns of the configuration table that change together, as named "
    "themes: make, add_theme, use...",
    "export_configurations": "Write each configuration to its own file.",
    "add_configuration_series": "Many configurations at once: a range (from, to, step), a list, every "
    "combination of columns, named by a pattern.",
    "check_configurations": "Build every configuration aside: which fail and why, volume, mass, size.",
    "repair_configuration_table": "A damaged configuration table: keep what is whole, say what is lost.",
    "export_configuration_table": "The configuration table as a spreadsheet (.xlsx, .csv).",
    "import_configuration_table": "Read that spreadsheet back; preview: true only tells what changes.",
    "run_steps": "Several tools in one call and one Undo step: the way to build a planned part. "
    'An earlier step: its name, its id or "$2". A failing step stops the run (what came before '
    'stands, unless on_error "undo"). Not in it: deleting, undo, get_help.',
    "sketch_autoconstrain": "Add the constraints and dimensions a sketch still misses, in one "
    "step: for one drawn with add_to_sketch or taken from an SVG / DXF, before extruding.",
    "sketch_in_space": "Draw and hold 3D curves of a sketch: paths for sweep and pipe, rails for "
    "loft. Order: curves, fillets, handles, constraints, dimensions, values, move, delete. "
    "Names: p0 point, l0 line, a0 arc, s0 spline, O, X, XY (get_sketch curves_3d).",
    "ground": "Ground a component (joints never move it), or ground: false.",
    "as_built_joint": "Join two components where they stand (nothing moves). position (all "
    "but rigid): the joint's origin and axis, on one of them.",
    "joint_origin": "Put a joint origin (a saved snap point with axes) on a component.",
    "rigid_group": "Lock components together where they stand.",
    "motion_link": "Tie two joints' motions: when the first moves values[0] the second moves "
    "values[1] (degrees or mm): gears [360, -720], a screw [360, 1.5] with the same joint "
    "twice.",
    "contact": "Let components stop where they touch when a joint is driven: off, sets or " "all.",
    "position": "After components were moved: capture keeps them there (a step), revert puts "
    "them back.",
    "duplicate_with_joints": "Copy jointed components (a screw and its nut) to new places, "
    "joined there.",
    "motion_study": "Drive joints together over steps 0..100 by key values and read where "
    "components go; nothing stays moved.",
    # -- inspect ------------------------------------------------------------------------------
    "physical_properties": "Volume, area, mass, density, centre of mass, box of bodies.",
    "center_of_mass": "The centre of mass of bodies together.",
    "interference": "Which bodies overlap, and by how much (mm3); the smallest gap of those that "
    "do not. Two threads: whether they screw together, the play, the angle.",
    "section_analysis": "Cut the design with a plane and answer the cut's area and the volume "
    "kept; nothing stays.",
    "inspect_design": "Read the whole design as numbers: every body (valid, volume, box, "
    "faces, material), every step (state, error, values), parameters, components, joints, "
    "sketches, selection, and a snapshot id for diff_design. Trust it before a picture.",
    "query_geometry": "List the faces, edges or corners a selector picks, with facts (type, "
    "area / length, centre, normal, axis, radius) and a ref for each: a selector that picks "
    'exactly that one, for edges, faces, face; as a pick: {"face": ref}.',
    "check_design": "Is the design sound? Invalid or open solids, bodies in several pieces, "
    "closed voids, failed or suppressed steps, sketch conflicts, overlapping bodies. Call it "
    "at the end, before saving or exporting.",
    "check_print": "Can it be 3D printed as it stands: faces that need support, the best way up, "
    "thin walls, loose pieces, closed hollows.",
    "render": "A picture of the design (works without the window). highlight marks what a "
    "selector picks in orange. Numbers from inspect_design and query_geometry are more "
    "exact.",
    "diff_design": 'What changed since "last_change", a snapshot id (S3) or a step id: '
    "bodies, steps, parameters.",
    "analysis": "Analyses as numbers: draft, minimum_radius, curvature_map, accessibility, "
    "zebra, environment_map, curvature_comb, isocurve. Big parts: seconds, accessibility and "
    "pictures longer.",
    "component_colors": "Colour each component in the window to tell them apart (display "
    "only) and answer the colours.",
    # -- timeline -----------------------------------------------------------------------------
    "get_timeline": "The timeline in order: every step's id, name, kind, body, status (with "
    "the error), main values, and where the history marker stands.",
    "get_step": "One step's definition: every option with its value and formula. edit_step "
    "takes these names.",
    "edit_step": "Change an existing step: set {option: value} with the names get_step shows "
    "(hole {diameter: 6.6}; a joint: {limits: {angle: {min: 0, max: 90}}}, offset, flip). "
    "The steps after it update; what breaks is named. Better than building it again.",
    "roll_timeline": "Move the history marker: new features go in there. Move it back to the "
    "end when done.",
    "suppress_step": "Skip steps without deleting them, or bring them back.",
    "delete_step": "Delete steps; what depends on them may break and is named.",
    "move_step": "Move a step before or after another one.",
    "rename": "Rename a body, sketch, step, component, drawing or user parameter. Every body "
    "and sketch you make needs a descriptive name.",
    "group_steps": "Group neighbouring steps under one name, or ungroup.",
    "base_feature": "start: bodies made next are not recorded step by step; finish: each "
    "becomes one base feature.",
    "compute_all": "Compute the whole design again; names each step that fails.",
    # -- parameters ---------------------------------------------------------------------------
    "list_parameters": "User parameters and model parameters (each step's values and sketch "
    "dimensions, with the name formulas use: d7).",
    "delete_parameter": "Delete a user parameter (refused while a formula uses it).",
    "set_model_parameter": "Change one value of a step or a sketch dimension, to a number or a "
    "formula with user parameters.",
    # -- designs and files --------------------------------------------------------------------
    "new_design": "Start a new, empty design in units (in for inches: what the person sees).",
    "design_units": "Change the open design's units (mm, cm, m, in, ft): no size changes.",
    "open_design": "Open a .FCStd, STEP or IGES file as a design.",
    "save_as": "Save the design under a new name (full path, .FCStd).",
    "close_design": "Close a design. Unsaved changes are refused unless discard_changes.",
    "list_designs": "The open designs: name, file, unsaved changes, which is active.",
    "switch_design": "Make another open design the active one.",
    "import_file": "Bring a file into the active design: STEP / IGES (components, bodies), "
    "STL / OBJ / 3MF (a mesh body), DXF (a sketch on sketch_plane), FCStd (a component). The "
    "answer lists what did not come in.",
    "import_partdown": "Open a Partdown design (CAD as text: *.part.txt, *.asm.txt) with its timeline. Send ALL its "
    "files unchanged, not *.mesh.txt. update: its text changed since (dry_run first).",
    "print_part": "3D Print: bodies to 3MF / STL / OBJ, or to the person's slicer.",
    "export_everything": "Write the design in every open format at once (STEP, STL, 3MF, OBJ, "
    "a picture, a README) into a folder.",
    "decal": "Stick a picture on a face (a label, a logo): only the look changes.",
    "canvas": "Put a reference picture on a plane to sketch over.",
    "insert_svg": "Bring an SVG's or DXF's curves into a sketch.",
    "derive": "Linked copies of another saved design's bodies, sketches, parameters or "
    "components, updated when that design is saved. Not linked: import_file.",
    # -- view ---------------------------------------------------------------------------------
    "set_view": "Turn the 3D view: a standard view, look_at a face, or a saved camera.",
    "get_view": "The 3D view's camera, projection and named views.",
    "named_view": "Save, go to, delete or list named views.",
    "show_hide": "Show or hide bodies, components, sketches, construction geometry or "
    "drawings. Not an undo step.",
    # -- help ---------------------------------------------------------------------------------
    "get_help": "The rules. With a tool's name as topic: that tool's full description, every "
    "argument and examples (call it before using a tool with many options, or after an "
    "error). Other topics: approach, workspaces, selectors, picks, sketches, geometry, "
    "curves, expressions, workflow, checking, tools.",
    "list_tools": 'Find tools: by goal in plain words ("round the edges", "make it hollow", '
    '"turn a mesh into a solid"), workspace or category; the best first, with what each '
    "does.",
    "docs_search": "Search Fission 180's documentation: handbook, selector cookbook, tested "
    "recipes, a reference page per tool, user docs. Before guessing how something behaves.",
    "docs_read": "Read a document or one section that docs_search found; long ones in pages.",
    "examples_search": "Find worked examples: recipes (tested tool calls for a bracket, "
    "enclosure with lid, shaft, gears, snap-fit, threaded fastener...) and golden models. Read "
    "one with docs_read.",
    # -- drawing ------------------------------------------------------------------------------
    "create_drawing": "Make a 2D drawing that follows the design. automatic: true lays out "
    "base, projected and isometric views; else base_view and projected. Slow "
    "on big designs (about 15 s a view of 1,000 faces).",
    "add_drawing_view": "Add a view: base, projected (parent, direction), auxiliary, section "
    "(parent, line: 2 or more points), detail (parent, center, radius), break (parent, start, "
    "end), breakout (parent, boundary) or exploded. Points on a view are its own mm "
    "(get_drawing edges).",
    "edit_drawing_view": "Change a view: orientation, style, scale, label, centre marks, "
    "section depth, hatch... Move or turn it: modify_drawing.",
    "modify_drawing": "move, rotate or delete items of a drawing (ids from get_drawing). A "
    "view takes its dimensions and marks along; a drawing's id deletes it all.",
    "edit_title_block": "Type into the title block: Title, PartNumber, Description, Material, "
    "DrawnBy, Date, CheckedBy, ApprovedBy, Scale, Size, Sheet, Units, Revision. Or a general "
    "tolerance and surface finish as a note over it.",
    "drawing_sheet": "Add, rename, move or delete a drawing's sheets. A part's workshop sheet: "
    "add, bodies, dimensions: true.",
    "add_drawing_dimension": "Dimension a view; without type it follows from the picks: a "
    "line (length), circle, arc, two lines / points. A pick is {kind: line | circle | arc | "
    "vertex, near: [x, y]} in the view's own mm (get_drawing edges). Isometric views cannot "
    "be dimensioned. type auto (no picks): every size a workshop needs.",
    "edit_drawing_dimension": "Change dimensions' text: override, prefix, suffix, precision, "
    "tolerance, fit, basic, reference, place.",
    "add_drawing_annotation": "Add text, a leader, bend_note, parts_list, bend_table, balloon "
    "or center_marks to a drawing.",
    "add_drawing_geometry": "Construction lines on a view: center_mark, centerline, "
    "center_mark_pattern or edge_extension.",
    "add_drawing_symbol": "Surface texture, GD&T feature control frame or datum on a view's "
    "edge.",
    "edit_balloons": "Renumber a balloon, or align balloons on one line.",
    "get_drawing": "Read drawings: sheets, views, dimensions, annotations, tables. edges: "
    "true (with view) lists a view's lines and circles for picks; picture: true a PNG of the "
    "sheet.",
    "export_drawing": "Export a drawing: pdf, dxf, dwg or csv (a table).",
    # -- simulate -----------------------------------------------------------------------------
    "create_study": "Make a study: "
    + study_kinds.short_text()
    + "; then add_constraint (where it is held), add_load, solve_study, study_results. "
    "A lattice counts as a softer solid: pick faces of the solid it came from.",
    "add_constraint": "Hold part of the model in a study: fixed, pin (round faces), frictionless, displacement, remote"
    + ("; %s: prescribed_translation, prescribed_rotation" % ", ".join(study_kinds.moving()) if study_kinds.moving() else "")
    + ". The part must not be free to move or spin"
    + study_kinds.when("event", " (in an event it may fly)")
    + ".",
    "add_load": "Push on part of the model: force (N), pressure (MPa), moment (N mm), bearing (N, round faces), "
    "remote_force (N at point), remote_moment (N mm), hydrostatic (kg/m3). Several picks share a force "
    "unless per_entity. Heat: applied_temperature, heat_source (W), convection, radiation, internal_heat (W)."
    + study_kinds.when("electronics_cooling", " Cooling: part_heat (a chip), fan, vent, circuit_board.")
    + study_kinds.when("event", " linear_velocity (vector in mm/s), angular_velocity: a {body}'s speed when an event starts.")
    + study_kinds.when("injection_molding", " injection_location (point): where molten plastic comes in."),
    "local_mesh_control": "Finer mesh on picked faces, edges or bodies of a study.",
    "set_study_material": "Choose a body's material in one study only: steel, stainless, aluminium_6061, abs, pla, petg... "
    "or same_as_model; or as 3D-printed (infill, walls); how it yields"
    + ("; rigid or not" if study_kinds.moving() else "")
    + ".",
    "study_settings": "Read or change a study's settings: mesh size, gravity, contacts, safety "
    "basis, refinement, modes, how the load comes on"
    + (", friction" if study_kinds.moving() else "")
    + study_kinds.when("event", ", how long an event is followed")
    + ".",
    "drop_test": "Drop a part onto a hard floor in an event study (a new one when there is none): bodies start just above the "
    "floor with the speed of the fall; only the hit is followed. It lands as it stands: turn it first for a "
    "corner, the worst case. Then set_study_material, mesh_size, solve_study.",
    "load_case": "Load cases of a study: list, new, clone, rename, delete, activate.",
    "precheck_study": "Check a study before solving: ready, caution or cannot solve, and what "
    "to fix.",
    "solve_study": "Solve a study on this computer: seconds for a simple part, minutes for thousands of faces "
    + study_kinds.when("event", "or an event ")
    + "(study_mesh tells the size first).",
    "solve_configurations": "Solve a study for every configuration: mass and main numbers of each, the worst, and the lightest "
    "that is strong enough.",
    "study_results": "A solved study's numbers: lowest safety factor, largest stress and displacement with where, reactions"
    + study_kinds.when("quasi_static", ", the force it takes to push a part in")
    + study_kinds.when("event", ", how hard and how long a hit is")
    + "; frequencies, load factors or temperatures; the verdict.",
    "delete_study": "Delete a study with everything in it.",
    "study_probe": "Results at points, on picks or on a section plane of a solved study.",
    "study_report": "Write a solved study's report as an HTML file.",
    "study_mesh": "Make a study's mesh without solving: nodes, elements, quality.",
    "study_setup": "Read a study's setup: constraints, loads, materials, contacts, and how "
    "the part could still move (free_motions).",
    "edit_study_item": "Change, suppress or delete a constraint, load or mesh control of a "
    "study.",
    "show_study_results": "Show a solved study's results in the window: which result, "
    "deformation, slice, animation, compare.",
    # -- rebuild ------------------------------------------------------------------------------
    "start_rebuild": "Auto Timeline: rebuild a part without a timeline (an imported STEP, a "
    "solid, a small mesh) as editable steps. It freezes the part as the reference and makes "
    "an empty body; then describe_reference, build, compare_to_reference after every feature, "
    "finish_rebuild. A mesh to a plain solid is one convert_mesh call.",
    "describe_reference": "The features of a rebuild's reference and a plan of tool calls to "
    "send as they are.",
    "compare_to_reference": "How far a rebuild is from its reference: match, missing and extra "
    "material, often with the call that fixes it, and the verdict. After every feature.",
    "finish_rebuild": "Finish a rebuild: the new body takes the original's name and place. "
    "Refused while it is not done.",
    # -- sheet metal --------------------------------------------------------------------------
    "sheet_metal_rule": "Add, change or delete a sheet metal rule (thickness, bend radius, K "
    "factor, reliefs), make it active, or give it to bodies. Library rules: Steel, Stainless "
    "Steel, Aluminum, Copper, each (mm) or (in).",
    "flange": "Sheet metal Flange. base: a sketch's closed areas become a flat plate; "
    "contour: an open chain of lines and arcs becomes a bent strip; edge: a wall bent up from "
    "each sheet edge of the active body (height, angle). Thickness comes from the rule. "
    + _SHEET_EDGE,
    "lofted_flange": "Lofted sheet between two profiles on separate planes (both open or both "
    "closed), e.g. square to round. Only forming brake can be laid flat.",
    "bend": "Bend the active flat sheet along sketch lines across its top or bottom face; "
    "stationary: a point on that face on the side that stays.",
    "hem": "Fold sheet edges back on themselves: flat, open, rolled, teardrop, rope, double. "
    + _SHEET_EDGE,
    "join_by_bend": "Join two sheet metal bodies of the same thickness with one bend between "
    "two sheet edges.",
    "corner_closure": "Close the open corner between two flanges; dominant / submissive: an "
    "edge of each flange's end there.",
    "sheet_metal_fillet": "Round corners of sheet metal plates: only edges straight through "
    'the sheet\'s thickness ({"type": "line", "parallel": [0, 0, 1]} on an XY plate).',
    "sheet_metal_chamfer": "Chamfer corners of sheet metal plates: only edges straight "
    "through the sheet's thickness.",
    "convert_to_sheet_metal": "Turn a solid of even thickness with round bends into sheet "
    "metal. Sharp inside corners are refused: fillet them first.",
    "unfold": "Lay bends flat in the timeline to cut across them, then refold.",
    "refold": "Fold the unfolded bends back up with the cuts.",
    "rip": "Open a closed sheet (a tube, a box) so it can be laid flat: along an edge, "
    "through a face or between two points.",
    "flat_pattern": "Lay a sheet metal body flat from a stationary face: size and every bend. "
    "export_flat_pattern writes the DXF.",
    "export_flat_pattern": "Write a flat pattern as DXF for a laser or water-jet cutter.",
    # -- plastic ------------------------------------------------------------------------------
    "plastic_rule": "Give the design a plastic rule (wall thickness, draft, radii, clearance) "
    "that boss, rest, snap_fit, lip and design_advice follow. rule: Default (mm), ABS 2 mm, "
    "ABS 1.5 mm, PC 2 mm, PC/ABS 2 mm, PP 1.5 mm, PA66 1.5 mm, POM 1.5 mm, HIPS 2 mm, HDPE 2 "
    "mm, PBT 1.8 mm, PMMA 2.5 mm, TPE 1.5 mm, FDM PLA 2 mm, FDM PETG 2 mm or the design's.",
    "boss": "Screw bosses joining two halves of a plastic part, at points of a sketch on the "
    "parting plane between them. Posts of one part: circles, extrude to the wall, hole. " + _SF,
    "boss_fastener": "Add screws to a boss, in a component of their own.",
    "rest": "A flat landing on a curved or sloping plastic wall (for a label, a switch). " + _SF,
    "snap_fit": "Cantilever snap hooks between two bodies (a lid and its box) and what they "
    "catch on, at points of a sketch on the parting plane. " + _SF,
    "lip": "A lip on one half's rim and the matching groove in the other. edges: the rim's "
    "edges round the flat parting face. " + _SF,
    "design_advice": "Check plastic bodies for moulding problems: walls too thin or thick, "
    "too little draft, knife edges, undercuts. Read-only.",
    # -- manufacture --------------------------------------------------------------------------
    "cam_setup": "Milling setup: the stock and the work coordinate system. Defaults: stock 1 "
    "mm larger, origin at its top centre, Z up. Then cam_operation, cam_simulate, cam_post.",
    "cam_operation": "Add a milling or drilling operation to a setup and make its toolpath. "
    "face needs no pick; pockets: the floor face; contour2d: a face or edges with chain; "
    "drill, bore, circular: the hole's wall. 3D finish: scallop, then pencil for the corners.",
    "cam_edit": "Change a setup or an operation: only what changes (tool, options, picks, "
    "stock, wcs, order, suppressed). Its arguments are those of cam_setup and "
    "cam_operation.",
    "cam_delete": "Delete an operation, or a setup with its operations.",
    "cam_generate": "Make toolpaths that are missing or out of date.",
    "cam_simulate": "Play a setup's toolpaths against its stock: time, collisions, gouges, "
    "stock left. No collisions and no gouges is what a safe program has.",
    "cam_post": "Write a setup's G-code for a controller and check it. A program must still "
    "be checked before it runs on a machine: tell the person.",
    "cam_setups": "Read the setups and their operations: state, reason of an error, toolpath "
    "numbers.",
    "cam_tools": "Read the tool libraries, or one library's tools with their ids.",
    "cam_setup_sheet": "Write a setup's sheet for the machinist (HTML): tools, operations, "
    "stock, origin.",
    "cam_tool_library": "Add, edit, delete or copy tools in a library; make or delete a "
    "library. Sample libraries never change.",
    # -- animation ----------------------------------------------------------------------------
    "anim_storyboard": "Make, duplicate, reverse, rename, delete or activate a storyboard (an "
    "animation). It moves display copies of components; the design never changes. Plain bodies "
    "cannot move: components_from_bodies first.",
    "anim_transform": "Move and / or turn components in a storyboard. " + _ANIM,
    "anim_explode": "Auto Explode: components move away from the largest one. " + _ANIM,
    "anim_manual_explode": "Move picked components along axes they are given. " + _ANIM,
    "anim_show_hide": "Show or hide components from a moment of a storyboard on.",
    "anim_restore_home": "Send components back to where the design has them. " + _ANIM,
    "anim_callout": "Pin a text to a point of the animation from `at` seconds on.",
    "anim_storyboards": "Read the storyboards, or one storyboard's actions in time order.",
    "anim_publish_video": "Render storyboards to a video: mp4, avi or png frames. Needs the "
    "window.",
    "anim_view": "Record a camera move that ends at `at` seconds.",
    "anim_action": "Change actions of a storyboard: start, end, shift or delete.",
    # -- render -------------------------------------------------------------------------------
    "scene_settings": "Read or change the light, background, floor and camera of the design's "
    "photo-like pictures. No arguments: read.",
    "render_picture": "Make a photo-like picture (PNG) of the visible bodies: seconds (draft) to "
    "minutes. Set appearances and scene_settings first. To check your own work use render.",
    "render_lamp": "Lamps for the photo-like pictures: add, change, remove, list soft boxes and spots, "
    "aimed at a point of the design.",
    "render_turntable": "Photo-like pictures (36) or a video of the design turning once round. Takes "
    "long: only_time says how long first.",
    "canvas_render": "The photo-like picture in the window's 3D view, finer by the second: start, "
    "status, pause, resume, save, stop. Needs the window.",
    # -- electronics --------------------------------------------------------------------------
    "electronics_design": "Start an electronics design (circuit: a schematic and its PCB, linked), open a KiCad or EAGLE design as one, "
    "rename or delete one. Then electronics_schematic, electronics_board, electronics_check, electronics_export. Recipe: docs_read "
    "recipes/first-circuit-board.md.",
    "electronics_info": "Read a circuit and its board by names (R1, U1.VCC, GND): summary with open pins and unrouted nets, or "
    "parts, nets, pins, tracks, rules. Board places: mm, y up.",
    "electronics_library": "Find electronic parts (resistor, LED, connector, chip), show one's pins and pads, or make one: a "
    "package family with sizes, a box with your pins; numbers from its data sheet, never from memory.",
    "electronics_schematic": "Draw or change the schematic: ops, one undo step, all or none. Whole circuit: place every part "
    "with nets {pin: net}; without `at` it is laid out and wired for you. Also connect / disconnect pins, no_connect, wire, "
    "label, name_net, move, set (value, footprint, name, fields, fitted), delete, sheet, arrange, number, text, swap (pins or units), "
    "replace, bus D[0..7], breakout. The board follows. mm from the sheet's lower left, y up.",
    "electronics_board": "Make or change the PCB: ops, one undo step, all or none. Usual: outline, arrange, pour GND on B.Cu, "
    "autoroute, then electronics_check. outline / cutout: size, points or diameter; hole; layers count; place refs at, by, "
    "angle, side; lock; route from pad to pad or along points; via; pour; keepout; unroute; rules (the maker's smallest); "
    "net_class; text; draw; delete; stitch pours; slice, split, miter (at a corner, radius) traces. mm, y up. Parts come from the schematic.",
    "electronics_check": "ERC (the circuit's rules) and DRC (clearances, holes, edges, unrouted) with place and remedy of each "
    "finding. No error may be left before the board is ordered.",
    "electronics_simulate": "What the drawn circuit does (SPICE): analysis op (at rest), tran (over time), dc (a supply swept), "
    "ac (over frequency); supplies for nets whose name tells no voltage; a verdict on each part against its limits. Changes nothing.",
    "electronics_export": "The files a board maker needs: gerber with drill (zip: one file), bom, positions for the machine, a drawing in real size; "
    "or the design as a KiCad project.",
    "electronics_part": "Change a design's own electronic parts: ops, one undo step, all or none. Fission 180's own parts never "
    "change: copy one first. A new part: electronics_library make.",
    "electronics_library_files": "Look into or import a KiCad / EAGLE library or a part website's zip, export parts, keep some in "
    "My Library, list or switch the libraries on this computer.",
    "electronics_picture": "A picture of the schematic or the board: look at your work after each arrange and before export.",
    "electronics_to_design": "The circuit board with its parts as a component of the 3D design; enclosure: a box and lid round it too. Both follow the board.",
    "my_library": "The person's own parts, kept for every design: search (look here before drawing a bought part), insert a copy, "
    "add a STEP, IGES or FCStd file or a component. supplier, number, link and license: only what is stated, never a guess.",
    # -- form ---------------------------------------------------------------------------------
    "create_form": "Make a free, smooth shape by pushing and pulling (Create Form, T-spline-like): "
    "mouse, handle, bottle, seat. Closed: a solid; open: a surface body. Flat, round or straight parts: "
    "sketch + extrude instead. Start with few faces. Recipe: docs_read recipes/form-shapes.md.",
    "edit_form": "More edits on a form (create_form's or a person's); the steps after it follow.",
    "get_form": "A form's size, volume, open rims, symmetry and problems; list: where its faces, "
    "edges or points lie; about: what an edit takes.",
    # -- mesh ---------------------------------------------------------------------------------
    "inspect_mesh": "Read a mesh body first: triangles, closed or what is wrong, the shapes "
    "it is made of, and the next call to make.",
    "convert_mesh": "Make a solid from a closed mesh body in one call (Convert Mesh), so "
    "fillet, hole, combine work on it. prismatic: true flat and round faces; organic: smooth "
    "free-form ones; faceted: a face per triangle. Open meshes: mesh_prepare repair first. "
    "For an editable timeline: start_rebuild.",
    "mesh_prepare": "Get a mesh ready: repair (close holes, fix flipped faces), make_closed, "
    "generate_face_groups, create_face_group, combine_face_groups.",
    "mesh_modify": "Change a mesh body: remesh, reduce (fewer triangles), plane_cut, shell, "
    "smooth, combine, separate, reverse_normal, erase_and_fill, delete_faces, direct_edit.",
    "tessellate": "Make a mesh body from a solid (the solid is used up). To write an STL use "
    "export.",
    "lattice": "Fill a body with a lattice inside a solid skin: light parts for 3D printing. "
    "It becomes a mesh body: make fillets and holes first.",
    "mesh_section_sketch": "A sketch of where a plane cuts a mesh body, to trace. Redraw it "
    "with a few clean curves before you extrude.",
}

# Arguments whose own description is long, in a line. "tool.argument" or, for the same argument
# of several tools, "argument" (used when the full text starts the same way: wire.py).
_REFS = (
    'picks, in order: {"face" | "edge": selector}, {"vertex": [x, y, z]}, {"plane": "XY"}, '
    '{"axis": "X"}, {"origin": true}, {"construct": id}, {"sketch": id, "curve": i | "at": [x, y]}'
)
ARGS = {
    "import_partdown.files": "{name: text}",
    "import_partdown.path": "or a folder, .zip, file",
    "import_partdown.more": "more files follow",
    "import_partdown.batch": "",
    "import_partdown.main": "",
    "import_partdown.dry_run": "",
    "import_partdown.insert": "into the open design",
    "import_partdown.expected": "",
    "import_partdown.step_path": "",
    "import_partdown.update": "design, or its component",
    "import_partdown.choices": "{id: file or mine}",
    "my_library.search": "words, a size or a part number",
    "my_library.part": "insert, edit: name or key",
    "my_library.at": "insert: [x, y, z]",
    "my_library.path": "add: a full path",
    "my_library.component": "add: a component or body, id or name",
    "my_library.name": "add, edit: its name",
    "my_library.category": "Fasteners/Metric",
    "my_library.number": "the supplier's",
    "my_library.words": "to find it by",
    "electronics_part.checked_with": "data sheet and page of its sizes and pins",
    "electronics_part.source": "who made it",
    "electronics_part.prefix": "R, U",
    "electronics_part.card": "spice: the .model or .subckt text",
    "electronics_part.package": "{\"family\": \"soic\", \"sizes\": {...}}",
    "electronics_library_files.path": "",
    "electronics_library_files.names": "only these parts",
    "electronics_library_files.license": "as its maker states it",
    "electronics_library_files.source": "",
    "electronics_library_files.into": "",
    "electronics_library_files.category": "",
    "electronics_library_files.supplier": "",
    "electronics_library_files.number": "",
    "electronics_library_files.replace": "same names",
    "electronics_library_files.name": "of the export",
    "electronics_library_files.on": "searched or not",
    "electronics_library_files.forget": "off the list",
    "electronics_board.angle": "degrees, counter-clockwise",
    "electronics_board.refs": '["R1", "D1"]',
    "electronics_board.points": '[x, y]...; route: [x, y, "B.Cu"]: a via there',
    "electronics_board.from": 'a pad, "R1.1"',
    "electronics_board.to": "the other pad",
    "electronics_board.nets": "",
    "electronics_board.layer": "F.Cu, In1.Cu, F.SilkS",
    "electronics_board.annular": "the ring round a hole",
    "electronics_board.pad": "hole: its copper ring",
    "electronics_board.footprint": 'replace: "R_0603"',
    "electronics_board.width": "of a track, line, gap",
    "electronics_schematic.refs": '["R1", "D1"]',
    "electronics_schematic.pins": '"R1.1", "U1.VCC"',
    "electronics_schematic.angle": "0, 90, 180, 270",
    "electronics_schematic.unit": "which gate",
    "electronics_schematic.fitted": "false: not on the board (DNP)",
    "electronics_schematic.part": "of the library",
    "electronics_schematic.sheet": "(default: the first)",
    "electronics_part.pads": '[{"number", "at": [x, y], "size": [w, h], "kind": smd|thru|npth, "drill"}]; connect: {pin: [pads]}',
    "electronics_part.shape": "circle: middle, edge; arc: 3 points",
    "electronics_schematic.shape": "circle: middle, edge; arc: 3 points",
    "electronics_board.shape": "circle: middle, edge; arc: 3 points",
    "electronics_part.description": "",
    "electronics_part.category": "",
    "electronics_part.value": "",
    "electronics_part.license": "as its maker says",
    "electronics_part.datasheet": "address or file",
    "electronics_part.by_name": "connect: pins and pads of one name",
    "electronics_part.body": "model: of this design",
    "electronics_part.none": "model: away",
    "electronics_part.keep": "pins: the others stay",
    "electronics_schematic.value": "4.7k, 100nF",
    "electronics_schematic.nets": '{pin: net}, {"1": "+5V"}',
    "electronics_part.fields": '{"MPN": "..."}',
    "electronics_part.footprint": "package: one that is there",
    "electronics_part.courtyard": "outline: outside it, mm (0.25)",
    "electronics_part.name": "the new name",
    "electronics_part.file": "model: a STEP file",
    "electronics_library.name": "make: its name",
    "electronics_library.footprint": "make: one that is there",
    "electronics_library.symbol": "make: one there, R",
    "electronics_library.source": "make: where sizes and pins are from",
    "electronics_library.prefix": "make: R, U, J",
    "electronics_library.value": "",
    "electronics_library.description": "make: what it is",
    "electronics_library.words": "all must fit",
    "electronics_library.sizes": "by name: mm and counts",
    "electronics_picture.sheet": "(default: the first)",
    "electronics_picture.nets": "drawn bright",
    "electronics_picture.path": "also a PNG here",
    "lattice.body": "(default: the only one)",
    "lattice.lattice": "change this one (its id)",
    "lattice.fill": "hollow: the closed hollow of a shelled body",
    "lattice.cell_sizes": "along x, y and z",
    "lattice.solidity": "percent filled",
    "lattice.thickness": "instead: of walls or struts",
    "lattice.blend": "radius where walls meet the skin (mm)",
    "lattice.drain": "a hole into each closed empty space (lets resin out); {}: 3 mm",
    "lattice.diameter": "0: no holes",
    "lattice.faces": "face selector (default: from below)",
    "lattice.at": "[x, y, z] to be near",
    "lattice.skin": "the solid wall round it (mm); 0: none",
    "lattice.open_faces": "without that wall: face selector",
    "lattice.skin_on": "only to change one back",
    "lattice.within": "from_skin: how deep",
    "lattice.grade": "a changing density",
    "lattice.kind": "none: even",
    "lattice.to_solidity": "percent at its end",
    "lattice.to_thickness": "mm at its end",
    "lattice.axis": "along: from low to high",
    "lattice.start": "between_faces: where solidity is met: face selector {normal: [0,0,1], count: 1}",
    "lattice.end": "between_faces: where to_solidity is met: face selector",
    "lattice.name": "the mesh body's name",
    "lattice.estimate": "only count the triangles",
    "edit_configurations.name": "create, add: the row's name; rename: the new one",
    "add_load.on": "picks; convection, radiation: {body} is all of its outside",
    "create_form.edits": "[{do: tool, ...its dialog's rows}], in order, all or none. Shapes: box, plane, "
    "cylinder (open ends), sphere, torus, quadball: length, width, height, diameter = the smooth body's "
    "size, length_faces..., plane, x, y, symmetry: mirror (width_symmetry: true: left = right along Y) | "
    "circular (symmetric_faces); pipe, extrude, revolve, sweep, loft (curves: sketch id or [[x, y, z], "
    "...]; axis). Shaping: move {pick, by: [x, y, z] | out: mm | to: {z: 12}, turn: [3 degrees], scale, "
    "soft: mm}; pull_out (the same with new faces: limbs, necks); reach {through: [[place on it, place "
    "its surface must pass], ...]} for exact sizes. Tools: insert_edge, subdivide, bridge, fill_hole, "
    "thicken, crease, bevel_edge, slide_edge, smooth, flatten, delete, mirror_internal, "
    "mirror_duplicate, convert...: get_form about: name lists its rows. "
    'pick by place on the smooth surface: {"faces" | "edges" | "points": [[x, y, z], ...]} the nearest '
    'ones, or {"box": [x0, y0, z0, x1, y1, z1], "facing": [x, y, z]}, edges also {"loop" | "ring" | "rim": '
    '[x, y, z]} or {"around": those faces}, {"bodies": "all"}, or "last". Two boxes: each by its name.',
    "edit_form.edits": "as create_form",
    "primitive.plane": '"XY" | "XZ" | "YZ", {"face": selector} or {"construct": plane id}',
    "primitive.x": "",
    "primitive.y": "",
    "create_curve_sketch.face": 'instead of plane: face selector, e.g. {"normal": [0, 0, 1], '
    '"count": 1}',
    "create_curve_sketch.on": "instead of plane: a construction plane's id",
    "edit_joint.limits": "{angle: {min, max, rest}, slide}: null switches one off, one left out "
    "stays; a number or a parameter",
    "edit_joint.offset": "",
    "components_from_bodies.parent": 'or "top"',
    "print_part.path": "the file or its folder (full path; default: beside the design, else "
    "the person's Documents)",
    "drive_joint.interference": "say what overlaps there and at three places on the way",
    "mesh_modify.op": "",
    "mesh_modify.thickness": "shell",
    "mesh_modify.keep_tools": "combine",
    "mesh_modify.flip": "plane_cut: keep the other side",
    "mesh_modify.direction": "move: along the normal or an axis",
    "mesh_modify.angle": "move: turned about the direction",
    "motion_study.interference": "",
    "create_drawing.parts_list": "with balloons",
    "create_drawing.dimensions": "sizes on every view (one part)",
    "create_drawing.label": "",
    "create_drawing.base_view": "",
    "create_drawing.projected": "",
    "drawing_sheet.name": "",
    "drawing_sheet.bodies": "add: the parts it shows",
    "drawing_sheet.dimensions": "add: with their sizes",
    "drawing_sheet.standard": "settings",
    "drawing_sheet.sheet": "settings: A4..A0 (ISO), A..E (ASME)",
    "drawing_sheet.precision": "lengths",
    "drawing_sheet.angular_precision": "",
    "drawing_sheet.alternate_precision": "",
    "drawing_sheet.alternate_units": "25.4 [1]",
    "drawing_sheet.show_units": "",
    "add_drawing_dimension.view": "",
    "create_drawing.sheet": "A4..A0 (ISO), A..E (ASME)",
    "create_drawing.bodies": "default: every visible body",
    "drawing_sheet.leading_zeros": "",
    "drawing_sheet.trailing_zeros": "",
    "hole.concentric": "a round edge: the hole sits at its centre and stays there",
    "hole.fastener": "clearance: the fastener it is for",
    "more_faces": "with faces: faces of other bodies that move too",
    "create_sketch.face": "instead of plane: a face selector (one flat face). With plane + "
    "offset too: drawn in the plane's axes, and it follows the face",
    "create_sketch.geometry": "the shapes",
    "add_to_sketch.geometry": "closed shapes, items as in create_sketch",
    "control_spline": "{control_points: [[x, y], ...], degree, knots, multiplicities, weights, "
    "periodic}",
    "segments": "a closed chain of {line: [x0, y0, x1, y1]} | {arc: [cx, cy, r, a0, a1]} | "
    "{spline: [[x, y], ...], tangents} | {control_spline}",
    "extrude.regions": "a point [x, y] in each area to use",
    "revolve.regions": "a point [x, y] in each area to use",
    "sweep.regions": "a point [x, y] in each area to use",
    "extrude.operation": "",
    "edit_step.keep_through": "holes that went through still do",
    "set_parameter.keep_through": "holes that went through still do",
    "set_sketch_dimension.keep_through": "holes that went through still do",
    "set_sketch_dimension.constraint": "its name: base.width, d7",
    "set_sketch_dimension.index": "or its index",
    "set_sketch_dimension.expression": "a formula",
    "edit_step.also": "more steps that get the same set",
    "sketch_text.path": "write along this curve instead (index from get_sketch)",
    "construct_plane.refs": _REFS,
    "construct_axis.refs": _REFS,
    "construct_point.refs": _REFS,
    "construct_plane.points": "per ref: the clicked point, or null",
    "construct_axis.points": "per ref: the clicked point, or null",
    "construct_point.points": "per ref: the clicked point, or null",
    "sketch_text.spacing": "percent",
    "sketch_text.angle": "",
    "sketch_text.sketch": "",
    "construct_plane.distance": "OffsetPlane",
    "construct_axis.fraction": "0..1 along a path",
    "construct_axis.distance": "",
    "construct_axis.angle": "",
    "construct_point.distance": "",
    "construct_point.angle": "",
    "sketch_text.height": "font size (mm); capitals are 0.7 of it",
    "sketch_text.corner": "bottom left [x, y]",
    "sketch_text.width": "frame, 0: fits the text",
    "sketch_text.frame_height": "0: fits the text",
    "sketch_text.text": "",
    "sketch_text.font": "",
    "extrude.to": 'where it stops: {"plane": "XY"}, {"face": selector (, "of": step id)}, '
    '{"construct": id} or {"step": id}',
    "extrude.to2": "side two: as to",
    "extrude.start_from": "start object: as to",
    "bodies_auto": '"auto" (every body it passes through) or step ids',
    "hole.flip": "drill the way an extrude of the sketch goes (left out: into the part)",
    "shell.bodies": 'several bodies: [{"body": step id, "faces": selector}]',
    "overwrite": "",
    "plan_approach.target": "the body, mesh, component, drawing or study it is about (id or "
    "name)",
    "curve_index": "index from get_sketch; -1 x axis, -2 y axis; the origin: -1 with point "
    "start",
    "projected": "projected curves, by index in get_sketch's projected",
    "sketch_xyz": "[x, y, z], z off the sketch's plane",
    "study": "default: the newest",
    "storyboard": "default: the active one",
    "playhead": "seconds (0: the scratch zone)",
    "kept": "kept 3D curves, by name in get_sketch's kept_curves",
    "sketch_project.work": "include_3d: ids of construction points / axes",
    "sketch_project.linked": "false: a copy that does not follow the model",
    "operation": "auto: what the dialog would pick",
    "expressions": "{field: formula}",
    "plane_or_face": '"XY" | "XZ" | "YZ" or {"face": selector}',
    "plane_face_construct": '"XY" | "XZ" | "YZ", {"face": selector} or {"construct": id}',
    "pipe.path": "",
    "pattern_bodies": "several bodies: a step id in each",
    "insert_hardware.onto": "a screw it goes onto (nut, washer): step id or component",
    "insert_hardware.sink_head": "counterbore / countersink for the head",
    "fillet_sets.points": "variable: [[position 0..1, radius(, run)], ...]",
    "appearance.keep_face_looks": "keep faces' own looks (true) or cover them (false)",
    "surface.refs": 'references: {"sketch": id, "at": [x, y]} (a curve, chained), {"sketch": '
    'id}, {"plane": "XY"}, {"axis": "Z"}, {"step": id (, "faces" | "edges": selector)}',
    "surface.refs2": "as refs",
    "surface.refs3": "as refs",
    "snap": "default: the nearest to point, else the centre",
    "get_help.topic": "",
    "get_help.tool": "",
    "add_drawing_view.side": "1 or -1: the side it looks from",
    "near": "[x, y] in the view's own mm (get_drawing edges)",
    "edit_drawing_view.label": "",
    "edit_drawing_view.show_label": "",
    "edit_drawing_view.through_all": "breakout",
    "edit_drawing_view.depth": "section Distance / breakout (mm)",
    "edit_drawing_view.depth_mode": "section",
    "edit_drawing_view.hatch": "section",
    "edit_drawing_view.remove_breakout": "",
    "edit_drawing_view.center_marks": "automatic, on these rounds",
    "edit_drawing_dimension.prefix": "",
    "edit_drawing_dimension.suffix": "",
    "edit_drawing_dimension.lower": "",
    "edit_drawing_dimension.tol_precision": "",
    "edit_drawing_dimension.alternate_precision": "",
    "edit_drawing_dimension.basic": "boxed: theoretically exact",
    "edit_drawing_dimension.reference": "in parentheses",
    "add_drawing_symbol.view": "",
    "add_drawing_symbol.texture": "",
    "add_drawing_symbol.lay": "",
    "add_drawing_symbol.weld": "",
    "add_drawing_symbol.weld_size": 'e.g. "5", "a4"',
    "add_drawing_symbol.length": 'the weld\'s, e.g. "50-100"',
    "add_drawing_symbol.revision": "its letter",
    "add_drawing_symbol.letter": "the datum's",
    "inspect_design.snapshot": "false: keep no snapshot",
    "query_geometry.select": "a selector (default all; vertices: at / all / count only)",
    "docs_search.scope": "all, recipes, reference, user, examples or a document path",
    "docs_read.path": "handbook.md, recipes/bracket.md#anchor, golden/<id>",
    "study_settings.by": "its loads swing (default) or what holds it",
    "study_settings.g": "holding: at most (1 = 9.81 m/s2)",
    "study_settings.shake": "modal: swinging at one frequency; false: off",
    "study_settings.heat_over_time": "thermal; false: off",
    "study_settings.start_temperature": "°C (20)",
    "study_settings.duration": "seconds (600)",
    "study_settings.moments": "kept (20)",
    "study_settings.frequency_range": "modal: Hz (0: no limit)",
    "study_settings.stress_free_temperature": "thermal_stress: °C",
    "study_results.load_case": "its name (default: the active one)",
    "study_results.mode": "modal / buckling: which one",
    "study_results.time": "nonlinear: 0..1 of the way"
    + study_kinds.when("quasi_static", "; quasi_static: in steps")
    + "; else s after the start",
    "study_results.reaches": "heat over time: also when it reaches this (°C)",
    "study_results.at_hz": "solved with shake: the swing at these frequencies",
    "study_probe.mode": "as study_results",
    "study_probe.time": "as study_results",
    "study_probe.reaches": "as study_results",
    "study_probe.at_hz": "as study_results",
    "show_study_results.mode": "as study_results",
    "show_study_results.time": "as study_results",
    "study_settings.steps": "nonlinear: moments kept (10)",
    "study_settings.load_curve": "nonlinear: ramp, unload or [[time 0..1, share], ...]",
    "add_load.curve": "nonlinear: as study_settings load_curve; study: that one"
    + study_kinds.when("quasi_static", "; quasi_static: time in steps")
    + study_kinds.when("event", "; event: in s"),
    "add_constraint.curve": "of a movement: as add_load",
    "edit_study_item.curve": "as add_load; null: the study's",
    "set_study_material.behaviour": "nonlinear: {model: auto | elastic | plastic | curve | neo_hooke | "
    "mooney, yield, tangent, c10, c01, d1, table}"
    + ("; %s also rigid" % ", ".join(study_kinds.moving()) if study_kinds.moving() else ""),
    "add_constraint.y": "",
    "add_constraint.z": "",
    "study_report.title": "",
    "study_report.target": "safety factor",
    "study_report.upper": "above it: stronger than needed",
    "study_report.path": "the file or its folder (a full path)",
    "study_probe.on": "read the results over these",
    "show_study_results.result": "",
    "show_study_results.deformation": "",
    "create_study.type": "",
    "create_study.bodies": "default: every solid body",
    "create_study.copy_of": "a study to copy (id or name)",
    "add_constraint.kind": "",
    "add_load.kind": "",
    "study_report.author": "",
    "study_report.approver": "",
    "study_report.summary": "for the cover",
    "edit_study_item.radial": "",
    "edit_study_item.axial": "",
    "edit_study_item.tangential": "",
    "edit_study_item.per_entity": "",
    "edit_study_item.flip": "",
    "edit_study_item.label": "",
    "edit_study_item.delete": "",
    "edit_study_item.item": "its id or label",
    "show_study_results.mesh": "",
    "show_study_results.loads": "",
    "show_study_results.min_max": "",
    "show_study_results.wireframe": "coloured lines",
    "show_study_results.undeformed_model": "as a ghost",
    "show_study_results.view": "",
    "render_turntable.view": "",
    "render_turntable.kind": "",
    "render_turntable.quality": "",
    "render_turntable.count": "pictures in one turn",
    "render_turntable.direction": "[x, y, z], instead of view",
    "render_turntable.up": "[x, y, z] (default: Z)",
    "render_turntable.zoom": "2: twice as close",
    "render_turntable.only_time": "say how long it would take, make nothing",
    "render_turntable.timeout": "seconds",
    "render_picture.view": "",
    "render_picture.quality": "",
    "render_picture.direction": "[x, y, z], instead of view",
    "render_picture.up": "[x, y, z] (default: Z)",
    "render_picture.zoom": "2: twice as close",
    "render_picture.timeout": "seconds",
    "canvas_render.action": "",
    "canvas_render.timeout": "seconds",
    "render_lamp.action": "",
    "render_lamp.kind": "soft box or spot",
    "scene_settings.picture": "a file (full path) as the surroundings: light and background",
    "scene_settings.camera": "",
    "scene_settings.aspect": "view: as the 3D view",
    "study_settings.element_order": "",
    "study_settings.axis": "of the cylinder",
    "study_settings.thin_walls": "",
    "study_settings.penetration": "separation / rough",
    "add_load.limit": "force: within this radius of point",
    "add_load.per_entity": "each pick gets all of it",
    "edit_study_item.magnitude": "",
    "edit_study_item.suppressed": "left out of the solve",
    "edit_study_item.direction": "",
    "edit_study_item.vector": "[x, y, z]",
    "edit_study_item.options": "as add_load",
    "study_report.pictures": "of the results (needs the window)",
    "show_study_results.legend_range": "[min, max], null: its own",
    "study_settings.simplify": "left out: [{step: id}, {face: selector, of: body}]",
    "study_settings.remove_rigid_body_modes": "",
    "study_settings.contact_type": "",
    "study_settings.contacts": "",
    "study_settings.bodies": "",
    "study_settings.damping": "% (2)",
    "study_settings.modes": "modal / buckling: how many",
    "study_settings.safety_basis": "",
    "study_settings.friction": "separation only"
    + ("; %s: of all bodies (0.1)" % ", ".join(study_kinds.moving()) if study_kinds.moving() else ""),
    "study_settings.keep_results": "",
    "study_settings.mesh_size": "% of the model size",
    "study_settings.mesh_size_mm": "0: use mesh_size",
    "study_settings.curved_elements": "",
    "study_settings.gravity": "",
    "study_settings.gravity_direction": "[x, y, z]",
    "study_settings.offset_search": "offset_bonded: gaps up to this",
    "study_settings.adaptive_refinement": "finer until the peak stress settles",
    "penetration": "separation / rough: which body is kept out of the other",
    "study_probe.section": '{"axis": "x"} or {"normal": [x, y, z]}, with "offset" (mm) or '
    '"point"',
    "reference": "the rebuild (default: the active body's)",
    "flange.edges": "edge: an edge selector, or points [x, y, z], one on each edge",
    "flange.datum": "height is: outer over all, inner from the inside, tangent above the bend",
    "flange.position": "inside: outer size stays; outside: a thickness bigger; adjacent: bend on",
    "sheet_edges": "an edge selector, or points [x, y, z], one on each edge",
    "sheet_edge": "an edge selector (one edge) or a point [x, y, z] on it",
    "plastic_value": "or text: Thickness, a parameter",
    "boss.side1": "head side, only what differs: shape, diameter, wall, draft, hole (simple | "
    "counterbore | countersink), hole_diameter, hole_depth, extent, step, clearance, ribs, "
    "rib_count, rib_thickness... (all: get_help topic boss)",
    "boss.side2": "thread side, as side1",
    "cam_setup.stock": '{"mode": "relative", "side", "top", "bottom" (mm)} | "fixed" (width, '
    'depth, height) | "solid" (stock_body) | "rel_cylinder" | "fix_cylinder" (diameter, '
    'height) | "fix_tube" | "preceding" (what the setup before leaves); all fields: get_help '
    "topic cam_setup",
    "cam_setup.wcs": '{"orientation": "model" | "z_x" | "z_y" | "x_y" with picks z / x, '
    'flip_z, flip_x; "origin": "stock_point" | "model_point" with box_point [-1..1 each], '
    '"model_origin" | "selected" with point}',
    "cam_setup.post": "{program, comment, wcs_offset: 1 = G54 ... 6 = G59}",
    "cam_setup.bodies": "bodies or components to machine (default: all)",
    "cam_operation.tool": '{"library": "sample:mm" | "sample:in" | "local:<name>" | '
    '"document", "id"} (cam_tools) or {"type": flat | ball | bull | face | chamfer | drill | '
    'spot | tap, "diameter", flutes, cutting {spindle_speed, cutting_feed, stepdown...}}',
    "cam_operation.options": "only what differs from the defaults, in {feeds, geometry {tabs}, heights {top, "
    "bottom: {from, offset}}, passes {stepdown, stepover, stock_to_leave, cycle...}, linking {lead_in, "
    "ramp...}}; all fields: get_help topic cam_operation",
    "cam_setup.machine": "{min_spindle, max_spindle (rpm), max_feed (mm/min)}",
    "cam_operation.sketch": "a sketch: its curves and texts are the geometry",
    "cam_operation.of": "the body picked on",
    "cam_operation.chain": "edges: the whole loop of each",
    "cam_operation.generate": "",
    "cam_operation.label": "",
    "cam_edit.tool": "as cam_operation",
    "cam_edit.faces": "an operation's, picked again: as cam_operation",
    "cam_edit.edges": "as faces",
    "cam_edit.sketch": "as cam_operation",
    "cam_edit.of": "as cam_operation",
    "cam_edit.chain": "as cam_operation",
    "cam_edit.machine": "as cam_setup",
    "cam_edit.bodies": "",
    "cam_edit.suppressed": "",
    "cam_edit.generate": "",
    "cam_post.post": "the controller",
    "cam_post.units": "",
    "cam_post.program": "",
    "cam_post.comment": "",
    "cam_post.path": "the G-code file or its folder (a full path)",
    "cam_post.split": "a file for each tool",
    "cam_post.retract": "how the tool goes up between tools",
    "cam_tool_library.library": "default local:Local",
    "cam_tool_library.id": "",
    "cam_edit.options": "as cam_operation",
    "cam_edit.stock": "as cam_setup",
    "cam_edit.wcs": "as cam_setup",
    "cam_edit.post": "as cam_setup",
    "mesh_prepare.faces": "as mesh_modify",
    "mesh_modify.plane": "plane_cut: XY, XZ, YZ or a construction plane",
    "mesh_modify.distance": "plane_cut: along the plane's normal",
    "mesh_modify.angle_x": "plane_cut: tilt",
    "mesh_modify.angle_y": "plane_cut: tilt",
    "mesh_modify.fill": "of the cut; erase_and_fill: uniform | minimal",
    "mesh_modify.proportion": "reduce: percent kept",
    "mesh_modify.face_count": "reduce: how many stay",
    "mesh_modify.tolerance": "reduce: largest deviation",
    "mesh_modify.tools": "combine: the other mesh bodies",
    "mesh_modify.groups": "face groups it is limited to",
    "mesh_modify.keep_body": "separate / move: the original stays too",
    "analysis.direction": "draft, accessibility: X, Y, Z, [x, y, z], a plane, {face} or {edge}",
    "insert_svg.unit": "DXF: the unit its numbers count in",
    "mesh_body": "id or name (default: the only one)",
    "mesh_faces": '{"groups": [n]} (from inspect_mesh) | {"points": [[x, y, z]]} | {"ray": {"from", '
    '"direction"}} | {"box": [x0, y0, z0, x1, y1, z1]} | {"all": true}; + "facing": {"normal", "within"}',
    # (simulation)
    "show_study_results.animate": "the bending, or the moments",
    "edit_study_item.z": "",
    "edit_study_item.y": "",
    "study_results.results": "default: all",
    "study_probe.results": "",
    "study_settings.step_intervals": "quasi_static: results kept per step (10)",
    "study_settings.molding": "injection_molding: {injection_time s, melt_temperature, mold_temperature °C (0: automatic), "
    "max_pressure MPa (180), opening: auto | x | y | z}",
    "study_settings.event_duration": "event: s it is followed (0.001): only the hit",
    "study_settings.event_intervals": "event: results kept (20)",
    "study_settings.event_damping": "event: Rayleigh [alpha 1/s, beta s]",
    "drop_test.study": "default: the newest event study, or a new one",
    "drop_test.height": "of the fall",
    "drop_test.direction": "[x, y, z] of the fall (default: -Z)",
    "drop_test.floor": "a body to fall on (default: a plate is made)",
    "drop_test.event_duration": "s the hit is followed (0.001)",
    "study_settings.hz": "(50)",
    "study_settings.direction": "holding",
    "study_settings.replace_with_primitives": "",
    "study_settings.size": "mm: [x, y, z], [diameter, height] or [diameter]; 0: round the bodies",
    "study_settings.contact_tolerance": "closer bodies touch",
    "study_settings.preload": "modal: under its loads",
    "add_constraint.on": "",
    "add_constraint.x": "fixed: held (true); displacement: mm, null: free",
    "add_constraint.radial": "pin: the hole keeps its size",
    "add_constraint.axial": "pin: no sliding",
    "add_constraint.tangential": "pin: no turning",
    "add_constraint.label": "",
    "add_constraint.options": "connectors"
    + (", prescribed_rotation" if study_kinds.moving() else ""),
    "add_load.magnitude": "",
    "add_load.direction": "force, moment",
    "add_load.vector": "[x, y, z]",
    "add_load.point": "remote_force: it acts from here; hydrostatic: on the fluid's surface; with limit",
    "add_load.options": "loads by mass, heat"
    + study_kinds.when("event", ", angular_velocity {velocity rad/s, axis, point}"),
    "add_load.flip": "",
    "add_load.label": "",
    "local_mesh_control.on": "",
    "local_mesh_control.size": "",
    "local_mesh_control.label": "",
    "create_study.label": "",
    "set_study_material.body": "",
    "set_study_material.safety_basis": "",
    "set_study_material.printed": "3D-printed; {}: the usual settings",
    "set_study_material.walls": "",
    "set_study_material.direction": "up on the printer [x, y, z]",
    "load_case.action": "",
    "load_case.name": "the new name",
    "solve_study.timeout": "seconds"
    + study_kinds.when("event", " (event: 7200)"),
    "solve_configurations.target": "safety or load factor, Hz or °C asked of the part",
    "solve_configurations.timeout": "seconds",
    "solve_configurations.csv": "write a CSV file (full path)",
    "solve_configurations.solve": "false: read the kept table",
    "study_mesh.timeout": "seconds",
    "study_mesh.show": "draw it on the model",
    "study_setup.contact_tolerance": "try another",
    "study_report.more_studies": "in the same report",
    "edit_study_item.study": "",
    "edit_study_item.on": "where it acts now",
    "edit_study_item.point": "",
    "edit_study_item.x": "x, y, z as add_constraint",
    "edit_study_item.size": "of a mesh control",
    "show_study_results.slice": "{axis | normal, offset | point, flip, style: clip | slice}, null: none",
    "show_study_results.iso_surface": "at this value (true: half way, null: none)",
    "show_study_results.compare": "studies side by side",
    "show_study_results.finish": "back to SETUP",
}

# (what only one study type has: there once such a study can be made)
for _kind, _names in (
    ("quasi_static", ("study_settings.step_intervals",)),
    ("injection_molding", ("study_settings.molding",)),
    (
        "event",
        (
            "drop_test",
            "study_settings.event_duration",
            "study_settings.event_intervals",
            "study_settings.event_damping",
            "drop_test.study",
            "drop_test.height",
            "drop_test.direction",
            "drop_test.floor",
            "drop_test.event_duration",
        ),
    ),
):
    if not study_kinds.available(_kind):
        for _name in _names:
            BRIEF.pop(_name, None)
            ARGS.pop(_name, None)
