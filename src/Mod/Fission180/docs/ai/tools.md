# Fission 180 AI tools

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fission 180 offers 277 tools to AI apps (through MCP, the built-in chat panel and the command line), listed here in the order tools/list gives them. All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units). Every tool that changes the design is one undo step named "AI: ..."; errors come back as plain sentences. Each tool has a reference page (reference/<tool>.md: every argument, the answer, the errors and a complete example with its real answer); the resource fission180://tools has every schema as JSON.

## All tools

| Tool | Title | Category | Fusion command | Kind | Needs |
|---|---|---|---|---|---|
| [`get_design`](fission180://docs/reference/get_design.md) | Get design | Inspect and measure | BROWSER (the design's bodies, sketches, parameters) and TIMELINE | read-only | nothing |
| [`screenshot`](fission180://docs/reference/screenshot.md) | Screenshot | View | File > Capture Image | read-only | an open design, the Fission 180 window |
| [`measure`](fission180://docs/reference/measure.md) | Measure | Inspect and measure | INSPECT > Measure | read-only | an open design |
| [`create_sketch`](fission180://docs/reference/create_sketch.md) | Create sketch | Sketch | SOLID > CREATE > Create Sketch | changes the design (one undo step) | nothing |
| [`extrude`](fission180://docs/reference/extrude.md) | Extrude | Create (SOLID) | SOLID > CREATE > Extrude | changes the design (one undo step) | an open design |
| [`revolve`](fission180://docs/reference/revolve.md) | Revolve | Create (SOLID) | SOLID > CREATE > Revolve | changes the design (one undo step) | an open design |
| [`fillet`](fission180://docs/reference/fillet.md) | Fillet | Modify | SOLID > MODIFY > Fillet | changes the design (one undo step) | a solid body |
| [`chamfer`](fission180://docs/reference/chamfer.md) | Chamfer | Modify | SOLID > MODIFY > Chamfer | changes the design (one undo step) | a solid body |
| [`hole`](fission180://docs/reference/hole.md) | Hole | Create (SOLID) | SOLID > CREATE > Hole | changes the design (one undo step) | a solid body |
| [`pattern`](fission180://docs/reference/pattern.md) | Pattern | Create (SOLID) | SOLID > CREATE > Pattern > Rectangular / Circular Pattern (features) | changes the design (one undo step) | a solid body |
| [`shell`](fission180://docs/reference/shell.md) | Shell | Modify | SOLID > MODIFY > Shell | changes the design (one undo step) | a solid body |
| [`set_parameter`](fission180://docs/reference/set_parameter.md) | Set parameter | Parameters | MODIFY > Change Parameters (User Parameters, +) | changes the design (one undo step) | nothing |
| [`undo`](fission180://docs/reference/undo.md) | Undo | Designs and files | Quick Access Toolbar > Undo (Ctrl+Z) | takes back the last undo step | an open design |
| [`redo`](fission180://docs/reference/redo.md) | Redo | Designs and files | Quick Access Toolbar > Redo (Ctrl+Y) | brings back the last undone step | an open design |
| [`save`](fission180://docs/reference/save.md) | Save | Designs and files | Quick Access Toolbar > Save | writes files | an open design |
| [`export`](fission180://docs/reference/export.md) | Export | Import and export | File > Export | writes files | an open design |
| [`plan_approach`](fission180://docs/reference/plan_approach.md) | Plan the approach | Help | (Fission 180's advice for AI models: the route, the questions, the cost) | read-only | nothing |
| [`ask_person`](fission180://docs/reference/ask_person.md) | Ask the person | Help | (the AI app's question form: MCP elicitation) | read-only | nothing |
| [`show_workspace`](fission180://docs/reference/show_workspace.md) | Show workspace | View | WORKSPACE menu (DESIGN, SIMULATION, MANUFACTURE, ANIMATION, GENERATIVE DESIGN, ELECTRONICS, DRAWING, VIEW) and the ribbon's tabs | read-only | an open design, the Fission 180 window |
| [`create_curve_sketch`](fission180://docs/reference/create_curve_sketch.md) | Create sketch of curves | Sketch | SOLID > CREATE > Create Sketch (lines, arcs, points) | changes the design (one undo step) | nothing |
| [`add_to_sketch`](fission180://docs/reference/add_to_sketch.md) | Add to sketch | Sketch | SKETCH > CREATE (Line, Rectangle, Circle, Arc, Polygon, Slot, Spline, Point) | changes the design (one undo step) | an open design |
| [`get_sketch`](fission180://docs/reference/get_sketch.md) | Get sketch | Sketch | BROWSER > Sketches (and the Sketch Palette) | read-only | an open design |
| [`sketch_constraint`](fission180://docs/reference/sketch_constraint.md) | Sketch constraint | Sketch | SKETCH > CONSTRAINTS | changes the design (one undo step) | an open design |
| [`sketch_autoconstrain`](fission180://docs/reference/sketch_autoconstrain.md) | AutoConstrain | Sketch | SKETCH > CONSTRAINTS > AutoConstrain | changes the design (one undo step) | an open design |
| [`sketch_dimension`](fission180://docs/reference/sketch_dimension.md) | Sketch dimension | Sketch | SKETCH > CREATE > Sketch Dimension (D) | changes the design (one undo step) | an open design |
| [`set_sketch_dimension`](fission180://docs/reference/set_sketch_dimension.md) | Set sketch dimension | Sketch | SKETCH > double-click a dimension (or MODIFY > Change Parameters, Model Parameters) | changes the design (one undo step) | an open design |
| [`sketch_delete`](fission180://docs/reference/sketch_delete.md) | Delete in sketch | Sketch | SKETCH > select > Delete | changes the design (one undo step), destructive | an open design |
| [`sketch_break_link`](fission180://docs/reference/sketch_break_link.md) | Break Link | Sketch | SKETCH > select projected curves > right-click > Break Link | changes the design (one undo step) | an open design |
| [`sketch_in_space`](fission180://docs/reference/sketch_in_space.md) | 3D Sketch | Sketch | SKETCH PALETTE > 3D Sketch, then Line, 3-Point Arc, Spline, Fillet, the constraints and Sketch Dimension | changes the design (one undo step) | an open design |
| [`sketch_polygon`](fission180://docs/reference/sketch_polygon.md) | Polygon | Sketch | SKETCH > CREATE > Polygon > Circumscribed / Inscribed Polygon | changes the design (one undo step) | an open design |
| [`sketch_trim`](fission180://docs/reference/sketch_trim.md) | Trim | Sketch | SKETCH > MODIFY > Trim (T) | changes the design (one undo step) | an open design |
| [`sketch_text`](fission180://docs/reference/sketch_text.md) | Text | Sketch | SKETCH > CREATE > Text | changes the design (one undo step) | an open design |
| [`sketch_draw`](fission180://docs/reference/sketch_draw.md) | Sketch tools | Sketch | SKETCH > CREATE (Midpoint Line, 3-Point Rectangle, 2-Point / 3-Point / 2-Tangent / 3-Tangent Circle, 3-Point / Tangent Arc, Edge Polygon, Slots, Ellipse, Conic Curve, Control / Fit Point Spline) | changes the design (one undo step) | an open design |
| [`sketch_modify`](fission180://docs/reference/sketch_modify.md) | Sketch modify | Sketch | SKETCH > MODIFY (Fillet, Chamfer, Offset, Extend, Break) and FINISH SKETCH > Toggle Construction (X) | changes the design (one undo step) | an open design |
| [`sketch_pattern`](fission180://docs/reference/sketch_pattern.md) | Sketch mirror / pattern / move | Sketch | SKETCH > CREATE > Mirror / Circular Pattern / Rectangular Pattern, MODIFY > Move/Copy | changes the design (one undo step) | an open design |
| [`sketch_project`](fission180://docs/reference/sketch_project.md) | Project / Include | Sketch | SKETCH > CREATE > Project / Include (Project, Intersect, Include 3D Geometry, Project to Surface, Isoparametric Curve, Intersection Curve, Spun Profile) | changes the design (one undo step) | an open design |
| [`sweep`](fission180://docs/reference/sweep.md) | Sweep | Create (SOLID) | SOLID > CREATE > Sweep | changes the design (one undo step) | an open design |
| [`loft`](fission180://docs/reference/loft.md) | Loft | Create (SOLID) | SOLID > CREATE > Loft | changes the design (one undo step) | an open design |
| [`rib`](fission180://docs/reference/rib.md) | Rib | Create (SOLID) | SOLID > CREATE > Rib | changes the design (one undo step) | a solid body |
| [`web`](fission180://docs/reference/web.md) | Web | Create (SOLID) | SOLID > CREATE > Web | changes the design (one undo step) | a solid body |
| [`emboss`](fission180://docs/reference/emboss.md) | Emboss | Create (SOLID) | SOLID > CREATE > Emboss | changes the design (one undo step) | a solid body |
| [`thread`](fission180://docs/reference/thread.md) | Thread | Create (SOLID) | SOLID > CREATE > Thread | changes the design (one undo step) | a solid body |
| [`primitive`](fission180://docs/reference/primitive.md) | Box / Cylinder / Sphere / Torus | Create (SOLID) | SOLID > CREATE > Box, Cylinder, Sphere, Torus | changes the design (one undo step) | nothing |
| [`coil`](fission180://docs/reference/coil.md) | Coil | Create (SOLID) | SOLID > CREATE > Coil | changes the design (one undo step) | nothing |
| [`pipe`](fission180://docs/reference/pipe.md) | Pipe | Create (SOLID) | SOLID > CREATE > Pipe | changes the design (one undo step) | an open design |
| [`gear`](fission180://docs/reference/gear.md) | Gear | Create (SOLID) | SOLID > CREATE > Gear | changes the design (one undo step) | nothing |
| [`rectangular_pattern`](fission180://docs/reference/rectangular_pattern.md) | Rectangular pattern | Create (SOLID) | SOLID > CREATE > Pattern > Rectangular Pattern | changes the design (one undo step) | a solid body |
| [`circular_pattern`](fission180://docs/reference/circular_pattern.md) | Circular pattern | Create (SOLID) | SOLID > CREATE > Pattern > Circular Pattern | changes the design (one undo step) | a solid body |
| [`pattern_on_path`](fission180://docs/reference/pattern_on_path.md) | Pattern on path | Create (SOLID) | SOLID > CREATE > Pattern > Pattern on Path | changes the design (one undo step) | a solid body |
| [`mirror`](fission180://docs/reference/mirror.md) | Mirror | Create (SOLID) | SOLID > CREATE > Mirror | changes the design (one undo step) | a solid body |
| [`pattern_components`](fission180://docs/reference/pattern_components.md) | Pattern components | Assemble | SOLID > CREATE > Pattern (Pattern Type: Components) | changes the design (one undo step) | an open design |
| [`insert_hardware`](fission180://docs/reference/insert_hardware.md) | Insert hardware | Assemble | INSERT > Hardware (McMaster-Carr / fasteners in Fusion) | changes the design (one undo step) | a solid body |
| [`press_pull`](fission180://docs/reference/press_pull.md) | Press pull | Modify | SOLID > MODIFY > Press Pull (Q) / Offset Face | changes the design (one undo step) | a solid body |
| [`fillet_sets`](fission180://docs/reference/fillet_sets.md) | Fillet / chamfer with sets | Modify | SOLID > MODIFY > Fillet / Chamfer (several selection sets, Chord Length, Variable) | changes the design (one undo step) | a solid body |
| [`rule_fillet`](fission180://docs/reference/rule_fillet.md) | Rule fillet | Modify | SOLID > MODIFY > Fillet (Type: Rule Fillet) | changes the design (one undo step) | a solid body |
| [`full_round_fillet`](fission180://docs/reference/full_round_fillet.md) | Full round fillet | Modify | SOLID > MODIFY > Fillet (Type: Full Round Fillet) | changes the design (one undo step) | a solid body |
| [`draft`](fission180://docs/reference/draft.md) | Draft | Modify | SOLID > MODIFY > Draft | changes the design (one undo step) | a solid body |
| [`scale`](fission180://docs/reference/scale.md) | Scale | Modify | SOLID > MODIFY > Scale | changes the design (one undo step) | an open design |
| [`combine`](fission180://docs/reference/combine.md) | Combine | Modify | SOLID > MODIFY > Combine | changes the design (one undo step) | an open design |
| [`split_body`](fission180://docs/reference/split_body.md) | Split body | Modify | SOLID > MODIFY > Split Body | changes the design (one undo step) | a solid body |
| [`split_face`](fission180://docs/reference/split_face.md) | Split face | Modify | SOLID > MODIFY > Split Face | changes the design (one undo step) | a solid body |
| [`silhouette_split`](fission180://docs/reference/silhouette_split.md) | Silhouette split | Modify | SOLID > MODIFY > Silhouette Split | changes the design (one undo step) | a solid body |
| [`replace_face`](fission180://docs/reference/replace_face.md) | Replace face | Modify | SOLID > MODIFY > Replace Face | changes the design (one undo step) | a solid body |
| [`delete_face`](fission180://docs/reference/delete_face.md) | Delete face | Modify | SOLID > MODIFY > Delete (faces) | changes the design (one undo step), destructive | a solid body |
| [`remove_bodies`](fission180://docs/reference/remove_bodies.md) | Remove | Modify | SOLID > MODIFY > Remove | changes the design (one undo step), destructive | an open design |
| [`delete_bodies`](fission180://docs/reference/delete_bodies.md) | Delete bodies | Modify | BROWSER > a body > Delete | changes the design (one undo step), destructive | an open design |
| [`move_copy`](fission180://docs/reference/move_copy.md) | Move / copy | Modify | SOLID > MODIFY > Move/Copy (M) | changes the design (one undo step) | an open design |
| [`align`](fission180://docs/reference/align.md) | Align | Modify | SOLID > MODIFY > Align | changes the design (one undo step) | a solid body |
| [`physical_material`](fission180://docs/reference/physical_material.md) | Physical material | Modify | SOLID > MODIFY > Physical Material | changes the design (one undo step) | an open design |
| [`list_materials`](fission180://docs/reference/list_materials.md) | List materials | Modify | SOLID > MODIFY > Physical Material / Appearance (libraries) | read-only | nothing |
| [`appearance`](fission180://docs/reference/appearance.md) | Appearance | Modify | SOLID > MODIFY > Appearance (A) / Texture Map Controls | changes the design (one undo step) | an open design |
| [`capture_design_history`](fission180://docs/reference/capture_design_history.md) | Capture design history | Timeline (history) | the design's menu: Capture Design History / Do Not Capture Design History | changes the design (one undo step), destructive | an open design |
| [`surface`](fission180://docs/reference/surface.md) | Surface | Surface | SURFACE > CREATE / MODIFY (Extrude, Revolve, Sweep, Loft, Patch, Ruled, Offset, Boundary Fill, Thicken, Trim, Untrim, Extend, Stitch, Unstitch, Reverse Normal) | changes the design (one undo step) | nothing |
| [`surface_modify`](fission180://docs/reference/surface_modify.md) | Surface modify | Surface | SURFACE > MODIFY (Fillet, Chamfer, Press Pull, Delete, Merge on surface bodies) | changes the design (one undo step) | an open design |
| [`construct_plane`](fission180://docs/reference/construct_plane.md) | Construction plane | Construct | SOLID > CONSTRUCT > (planes) | changes the design (one undo step) | an open design |
| [`construct_axis`](fission180://docs/reference/construct_axis.md) | Construction axis | Construct | SOLID > CONSTRUCT > (axes) | changes the design (one undo step) | an open design |
| [`construct_point`](fission180://docs/reference/construct_point.md) | Construction point | Construct | SOLID > CONSTRUCT > (points) | changes the design (one undo step) | an open design |
| [`new_component`](fission180://docs/reference/new_component.md) | New component | Assemble | ASSEMBLE > New Component | changes the design (one undo step) | nothing |
| [`components_from_bodies`](fission180://docs/reference/components_from_bodies.md) | Components from bodies | Assemble | BROWSER > a body > Create Components from Bodies | changes the design (one undo step) | an open design |
| [`move_to_component`](fission180://docs/reference/move_to_component.md) | Move into component | Assemble | BROWSER > drag a body or component onto a component (or Cut, Paste) | changes the design (one undo step) | an open design |
| [`find_bodies`](fission180://docs/reference/find_bodies.md) | Find bodies | Inspect and measure | SELECT > Select by Size, Select by Boundary | read-only | an open design |
| [`copy_component`](fission180://docs/reference/copy_component.md) | Copy / paste component | Assemble | Copy (Ctrl+C) a component, then Paste / Paste New | changes the design (one undo step) | an open design |
| [`activate`](fission180://docs/reference/activate.md) | Activate body / component | Assemble | BROWSER > a body or component > Activate | not an undo step: `undo` after it takes back the step before it; call it again to reverse it | an open design |
| [`new_body`](fission180://docs/reference/new_body.md) | New body | Assemble | BROWSER > Bodies > New Body | changes the design (one undo step) | nothing |
| [`joint`](fission180://docs/reference/joint.md) | Joint | Assemble | ASSEMBLE > Joint (J) | changes the design (one undo step) | an open design |
| [`edit_joint`](fission180://docs/reference/edit_joint.md) | Edit joint | Assemble | BROWSER > a joint > Edit Joint Limits / Edit Joint | changes the design (one undo step) | an open design |
| [`drive_joint`](fission180://docs/reference/drive_joint.md) | Drive joint | Assemble | ASSEMBLE > Drive Joints | changes the design (one undo step) | an open design |
| [`ground`](fission180://docs/reference/ground.md) | Ground / unground | Assemble | BROWSER > a component > Ground | changes the design (one undo step) | an open design |
| [`physical_properties`](fission180://docs/reference/physical_properties.md) | Physical properties | Inspect and measure | BROWSER > a body > Properties (INSPECT) | read-only | an open design |
| [`center_of_mass`](fission180://docs/reference/center_of_mass.md) | Center of mass | Inspect and measure | INSPECT > Center of Mass | read-only | a solid body |
| [`interference`](fission180://docs/reference/interference.md) | Interference | Inspect and measure | INSPECT > Interference | read-only | a solid body |
| [`section_analysis`](fission180://docs/reference/section_analysis.md) | Section analysis | Inspect and measure | INSPECT > Section Analysis | read-only | a solid body |
| [`get_timeline`](fission180://docs/reference/get_timeline.md) | Get timeline | Timeline (history) | TIMELINE (the bar at the bottom) | read-only | an open design |
| [`get_step`](fission180://docs/reference/get_step.md) | Get step | Timeline (history) | TIMELINE > double-click a step (the dialog's fields) | read-only | an open design |
| [`edit_step`](fission180://docs/reference/edit_step.md) | Edit step | Timeline (history) | TIMELINE > double-click a step > change its fields > OK | changes the design (one undo step) | an open design |
| [`roll_timeline`](fission180://docs/reference/roll_timeline.md) | Move history marker | Timeline (history) | TIMELINE > drag the history marker (and the playback buttons) | changes the design (one undo step) | an open design |
| [`suppress_step`](fission180://docs/reference/suppress_step.md) | Suppress / unsuppress | Timeline (history) | TIMELINE > right-click a step > Suppress Features | changes the design (one undo step) | an open design |
| [`delete_step`](fission180://docs/reference/delete_step.md) | Delete step | Timeline (history) | TIMELINE > right-click a step > Delete | changes the design (one undo step), destructive | an open design |
| [`move_step`](fission180://docs/reference/move_step.md) | Reorder step | Timeline (history) | TIMELINE > drag a step | changes the design (one undo step) | an open design |
| [`rename`](fission180://docs/reference/rename.md) | Rename | Timeline (history) | TIMELINE / BROWSER > right-click > Rename | changes the design (one undo step) | an open design |
| [`group_steps`](fission180://docs/reference/group_steps.md) | Group steps | Timeline (history) | TIMELINE > select steps > right-click > Group | changes the design (one undo step) | an open design |
| [`list_parameters`](fission180://docs/reference/list_parameters.md) | List parameters | Parameters | MODIFY > Change Parameters | read-only | an open design |
| [`delete_parameter`](fission180://docs/reference/delete_parameter.md) | Delete parameter | Parameters | MODIFY > Change Parameters > a user parameter > Delete | changes the design (one undo step), destructive | an open design |
| [`set_model_parameter`](fission180://docs/reference/set_model_parameter.md) | Set model parameter | Parameters | MODIFY > Change Parameters > Model Parameters | changes the design (one undo step) | an open design |
| [`new_design`](fission180://docs/reference/new_design.md) | New design | Designs and files | File > New Design | changes the open designs (not an undo step) | nothing |
| [`design_units`](fission180://docs/reference/design_units.md) | Design units | Designs and files | Browser > Document Settings > Units > Change Active Units | changes the open designs (not an undo step) | an open design |
| [`open_design`](fission180://docs/reference/open_design.md) | Open design | Designs and files | File > Open | changes which design is open or active, changes no design | nothing |
| [`save_as`](fission180://docs/reference/save_as.md) | Save as | Designs and files | File > Save As | writes files | an open design |
| [`close_design`](fission180://docs/reference/close_design.md) | Close design | Designs and files | File > Close | changes the open designs (not an undo step), destructive | nothing |
| [`list_designs`](fission180://docs/reference/list_designs.md) | List designs | Designs and files | the design tabs | read-only | nothing |
| [`switch_design`](fission180://docs/reference/switch_design.md) | Switch design | Designs and files | click a design tab | changes which design is open or active, changes no design | nothing |
| [`find_design`](fission180://docs/reference/find_design.md) | Find design | Designs and files | UTILITIES > Find Design (or right-click the component or the Derive) | changes the design (one undo step) | an open design |
| [`import_file`](fission180://docs/reference/import_file.md) | Insert file | Import and export | INSERT > Insert Mesh / Insert DXF / Insert STEP, and Insert into Current Design | changes the design (one undo step) | nothing |
| [`set_view`](fission180://docs/reference/set_view.md) | Set view | View | NAVIGATION BAR and VIEWCUBE (Home, Fit, Orbit, Look At) | read-only | an open design, the Fission 180 window |
| [`display_settings`](fission180://docs/reference/display_settings.md) | Display settings | View | NAVIGATION BAR > Display Settings (Visual Style, Environment, Effects) | read-only | an open design, the Fission 180 window |
| [`get_view`](fission180://docs/reference/get_view.md) | Get view | View | (the 3D view's camera) | read-only | an open design, the Fission 180 window |
| [`named_view`](fission180://docs/reference/named_view.md) | Named view | View | BROWSER > Named Views (New Named View, go to, delete) | changes the design (one undo step) | an open design |
| [`show_hide`](fission180://docs/reference/show_hide.md) | Show / hide | View | BROWSER > the eye icon (Show / Hide) | not an undo step: `undo` after it takes back the step before it; call it again to reverse it | an open design |
| [`get_help`](fission180://docs/reference/get_help.md) | Get help | Help | (Fission 180's documentation for AI models) | read-only | nothing |
| [`list_tools`](fission180://docs/reference/list_tools.md) | List tools | Help | (Fission 180's command list) | read-only | nothing |
| [`create_drawing`](fission180://docs/reference/create_drawing.md) | Create drawing | Drawings | File > New Drawing > From Design / From Animation | changes the design (one undo step) | a solid body |
| [`add_drawing_view`](fission180://docs/reference/add_drawing_view.md) | Add drawing view | Drawings | DRAWING > CREATE > Base / Projected / Auxiliary / Section / Detail / Break / Breakout Section / Exploded View | changes the design (one undo step) | a drawing |
| [`edit_drawing_view`](fission180://docs/reference/edit_drawing_view.md) | Edit drawing view | Drawings | DRAWING > MODIFY > Edit View (or double-click a view) | changes the design (one undo step) | a drawing |
| [`modify_drawing`](fission180://docs/reference/modify_drawing.md) | Move, rotate or delete on a drawing | Drawings | DRAWING > MODIFY > Move / Rotate / Delete (and Delete of a drawing in the browser) | changes the design (one undo step), destructive | a drawing |
| [`edit_title_block`](fission180://docs/reference/edit_title_block.md) | Edit title block | Drawings | DRAWING > MODIFY > Title Block (or double-click the title block) | changes the design (one undo step) | a drawing |
| [`drawing_sheet`](fission180://docs/reference/drawing_sheet.md) | Drawing sheet | Drawings | DRAWING > the Sheet Bar (+, right-click a sheet: New Sheet, Rename, Delete, Move, Sheet Settings, Document Settings) | changes the design (one undo step) | a drawing |
| [`add_drawing_dimension`](fission180://docs/reference/add_drawing_dimension.md) | Add drawing dimension | Drawings | DRAWING > DIMENSIONS > Dimension, Linear, Aligned, Angular, Radius, Diameter, Arc Length, Ordinate, Baseline, Chain | changes the design (one undo step) | a drawing |
| [`edit_drawing_dimension`](fission180://docs/reference/edit_drawing_dimension.md) | Edit drawing dimension | Drawings | DRAWING > DIMENSIONS > Edit Dimension (or double-click a dimension) | changes the design (one undo step) | a drawing |
| [`add_drawing_annotation`](fission180://docs/reference/add_drawing_annotation.md) | Add drawing annotation | Drawings | DRAWING > TEXT (Text, Leader, Hole and Thread Note, Bend Note) and TABLES (Table / Parts List, Hole Table, Bend Table, Revision Table, Configuration Table, Balloon), GEOMETRY > Center Mark on every circle | changes the design (one undo step) | a drawing |
| [`add_drawing_geometry`](fission180://docs/reference/add_drawing_geometry.md) | Add drawing geometry | Drawings | DRAWING > GEOMETRY > Center Mark, Centerline, Center Mark Pattern, Edge Extension | changes the design (one undo step) | a drawing |
| [`add_drawing_symbol`](fission180://docs/reference/add_drawing_symbol.md) | Add drawing symbol | Drawings | DRAWING > SYMBOLS > Surface Texture, Feature Control Frame, Datum Identifier, Welding Symbol, Revision Marker, Revision Cloud | changes the design (one undo step) | a drawing |
| [`edit_balloons`](fission180://docs/reference/edit_balloons.md) | Edit balloons | Drawings | DRAWING > TABLES > Renumber, Align Balloons | changes the design (one undo step) | a drawing |
| [`get_drawing`](fission180://docs/reference/get_drawing.md) | Get drawing | Drawings | BROWSER > Drawings (and what the sheets show) | read-only | a drawing |
| [`export_drawing`](fission180://docs/reference/export_drawing.md) | Export drawing | Drawings | DRAWING > EXPORT > Export PDF / DXF / DWG / CSV | writes files | a drawing |
| [`inspect_design`](fission180://docs/reference/inspect_design.md) | Inspect design | Inspect and measure | BROWSER + TIMELINE + Properties (everything at once) | read-only | nothing |
| [`query_geometry`](fission180://docs/reference/query_geometry.md) | Query geometry | Inspect and measure | Selection filters + INSPECT > Measure (on what a selector picks) | read-only | an open design |
| [`check_design`](fission180://docs/reference/check_design.md) | Check design | Inspect and measure | INSPECT > Interference + the timeline's warnings | read-only | an open design |
| [`check_print`](fission180://docs/reference/check_print.md) | Check for 3D printing | Inspect and measure | Fission 180's own check (Fusion shows overhangs when it slices) | read-only | a solid body |
| [`render`](fission180://docs/reference/render.md) | Render | View | File > Capture Image (returned to the AI as a picture) | read-only | an open design |
| [`diff_design`](fission180://docs/reference/diff_design.md) | Diff design | Inspect and measure | TIMELINE (compare before and after) | read-only | an open design |
| [`docs_search`](fission180://docs/reference/docs_search.md) | Search the documentation | Help | (Fusion's help search, for Fission 180) | read-only | nothing |
| [`docs_read`](fission180://docs/reference/docs_read.md) | Read documentation | Help | (Fusion's help page, for Fission 180) | read-only | nothing |
| [`examples_search`](fission180://docs/reference/examples_search.md) | Search examples | Help | (Fusion's sample designs, for Fission 180) | read-only | nothing |
| [`preserve_region`](fission180://docs/reference/preserve_region.md) | Preserve region | Simulation | SIMULATION > SETUP > SHAPE OPTIMIZATION > Preserve Region | changes the design (one undo step) | an open design |
| [`create_optimized_body`](fission180://docs/reference/create_optimized_body.md) | Create optimized body | Simulation | SIMULATION > RESULTS > SHAPE OPTIMIZATION > Create Body | changes the design (one undo step) | an open design |
| [`create_study`](fission180://docs/reference/create_study.md) | New simulation study | Simulation | SIMULATION > SETUP > STUDY > New Simulation Study | changes the design (one undo step) | a solid body (one with a lattice in it will do) |
| [`add_constraint`](fission180://docs/reference/add_constraint.md) | Structural constraint | Simulation | SIMULATION > SETUP > CONSTRAINTS > Structural Constraints | changes the design (one undo step) | an open design |
| [`add_load`](fission180://docs/reference/add_load.md) | Structural load | Simulation | SIMULATION > SETUP > LOADS > Structural Loads / Thermal Loads | changes the design (one undo step) | an open design |
| [`drop_test`](fission180://docs/reference/drop_test.md) | Drop test | Simulation | SIMULATION > SETUP > LOADS > Drop Test | changes the design (one undo step) | a solid body (one with a lattice in it will do) |
| [`local_mesh_control`](fission180://docs/reference/local_mesh_control.md) | Local mesh control | Simulation | SIMULATION > SETUP > MANAGE > Local Mesh Control | changes the design (one undo step) | an open design |
| [`set_study_material`](fission180://docs/reference/set_study_material.md) | Study material | Simulation | SIMULATION > SETUP > MATERIALS > Study Materials | changes the design (one undo step) | an open design |
| [`study_settings`](fission180://docs/reference/study_settings.md) | Study settings | Simulation | SIMULATION > SETUP > MANAGE > Settings | changes the design (one undo step) | an open design |
| [`load_case`](fission180://docs/reference/load_case.md) | Load case | Simulation | SIMULATION > SETUP browser > Load Case (right-click) | changes the design (one undo step) | an open design |
| [`precheck_study`](fission180://docs/reference/precheck_study.md) | Pre-check study | Simulation | SIMULATION > SETUP > SOLVE > Pre-check | read-only | an open design |
| [`solve_study`](fission180://docs/reference/solve_study.md) | Solve study | Simulation | SIMULATION > SETUP > SOLVE > Solve | changes the design (one undo step) | an open design |
| [`solve_configurations`](fission180://docs/reference/solve_configurations.md) | Solve configurations | Simulation | SIMULATION > SETUP > SOLVE > Solve Configurations | changes the design (one undo step), writes files | an open design |
| [`study_results`](fission180://docs/reference/study_results.md) | Study results | Simulation | SIMULATION > RESULTS (legend, Show Min / Max, Reaction Force, Results Details) | read-only | an open design |
| [`delete_study`](fission180://docs/reference/delete_study.md) | Delete study | Simulation | SIMULATION > browser > study > Delete | changes the design (one undo step), destructive | an open design |
| [`study_probe`](fission180://docs/reference/study_probe.md) | Probe results | Simulation | SIMULATION > RESULTS > INSPECT > Surface Probes / Point Probes / Slice Plane | read-only | an open design |
| [`study_report`](fission180://docs/reference/study_report.md) | Results report | Simulation | SIMULATION > RESULTS > RESULT TOOLS > Report | writes files | an open design |
| [`study_mesh`](fission180://docs/reference/study_mesh.md) | Generate mesh | Simulation | SIMULATION > SETUP > SOLVE > Generate Mesh (and DISPLAY > Show Mesh) | changes the design (one undo step) | an open design |
| [`study_setup`](fission180://docs/reference/study_setup.md) | Study setup | Simulation | SIMULATION > SETUP > Load Case Attributes / Contact Manager / Automatic Contacts / DOF View | read-only | an open design |
| [`edit_study_item`](fission180://docs/reference/edit_study_item.md) | Edit constraint or load | Simulation | SIMULATION > browser > constraint / load / mesh control > Edit / Suppress / Delete | changes the design (one undo step) | an open design |
| [`show_study_results`](fission180://docs/reference/show_study_results.md) | Show results | Simulation | SIMULATION > RESULTS (DEFORMATION, DISPLAY, Legend Min/Max, Slice Plane, Iso-surface, Animate, Compare, Finish Results) | read-only | an open design, the Fission 180 window |
| [`start_rebuild`](fission180://docs/reference/start_rebuild.md) | Start rebuild | Rebuild with a timeline | Browser: right-click a body > Rebuild with Timeline (AI)... (beyond Fusion) | changes the design (one undo step) | an open design |
| [`describe_reference`](fission180://docs/reference/describe_reference.md) | Describe reference | Rebuild with a timeline | Browser: right-click a body > Rebuild with Timeline (AI)... (beyond Fusion) | read-only | an open design, a rebuild going on (start_rebuild) |
| [`compare_to_reference`](fission180://docs/reference/compare_to_reference.md) | Compare to reference | Rebuild with a timeline | Rebuild > Compare with Reference (beyond Fusion) | read-only | an open design, a rebuild going on (start_rebuild) |
| [`finish_rebuild`](fission180://docs/reference/finish_rebuild.md) | Finish rebuild | Rebuild with a timeline | Rebuild > Finish Rebuild (beyond Fusion) | changes the design (one undo step), destructive | an open design, a rebuild going on (start_rebuild) |
| [`sheet_metal_rule`](fission180://docs/reference/sheet_metal_rule.md) | Sheet metal rule | Sheet metal | SHEET METAL > MODIFY > Sheet Metal Rules | changes the design (one undo step) | an open design |
| [`flange`](fission180://docs/reference/flange.md) | Flange | Sheet metal | SHEET METAL > CREATE > Flange | changes the design (one undo step) | an open design |
| [`lofted_flange`](fission180://docs/reference/lofted_flange.md) | Lofted flange | Sheet metal | SHEET METAL > CREATE > Lofted Flange | changes the design (one undo step) | an open design |
| [`bend`](fission180://docs/reference/bend.md) | Bend | Sheet metal | SHEET METAL > CREATE > Bend | changes the design (one undo step) | a solid body |
| [`hem`](fission180://docs/reference/hem.md) | Hem | Sheet metal | SHEET METAL > CREATE > Hem | changes the design (one undo step) | a solid body |
| [`join_by_bend`](fission180://docs/reference/join_by_bend.md) | Join by bend | Sheet metal | SHEET METAL > CREATE > Join by Bend | changes the design (one undo step) | a solid body |
| [`corner_closure`](fission180://docs/reference/corner_closure.md) | Corner closure | Sheet metal | SHEET METAL > MODIFY > Corner Closure | changes the design (one undo step) | a solid body |
| [`sheet_metal_fillet`](fission180://docs/reference/sheet_metal_fillet.md) | Sheet metal fillet | Sheet metal | SHEET METAL > MODIFY > Fillet | changes the design (one undo step) | a solid body |
| [`sheet_metal_chamfer`](fission180://docs/reference/sheet_metal_chamfer.md) | Sheet metal chamfer | Sheet metal | SHEET METAL > MODIFY > Chamfer | changes the design (one undo step) | a solid body |
| [`convert_to_sheet_metal`](fission180://docs/reference/convert_to_sheet_metal.md) | Convert to sheet metal | Sheet metal | SHEET METAL > MODIFY > Convert to Sheet Metal | changes the design (one undo step) | a solid body |
| [`unfold`](fission180://docs/reference/unfold.md) | Unfold | Sheet metal | SHEET METAL > MODIFY > Unfold | changes the design (one undo step) | a solid body |
| [`refold`](fission180://docs/reference/refold.md) | Refold | Sheet metal | SHEET METAL > MODIFY > Refold | changes the design (one undo step) | a solid body |
| [`rip`](fission180://docs/reference/rip.md) | Rip | Sheet metal | SHEET METAL > MODIFY > Rip | changes the design (one undo step) | a solid body |
| [`flat_pattern`](fission180://docs/reference/flat_pattern.md) | Create flat pattern | Sheet metal | SHEET METAL > CREATE > Create Flat Pattern | changes the design (one undo step) | a solid body |
| [`export_flat_pattern`](fission180://docs/reference/export_flat_pattern.md) | Export flat pattern DXF | Sheet metal | FLAT PATTERN > EXPORT > Export DXF | writes files | a solid body |
| [`plastic_rule`](fission180://docs/reference/plastic_rule.md) | Assign plastic rule | Plastic | PLASTIC > SETUP > Assign Plastic Rule / Manage Plastic Rules | changes the design (one undo step) | an open design |
| [`boss`](fission180://docs/reference/boss.md) | Boss | Plastic | PLASTIC > CREATE > Boss | changes the design (one undo step) | a solid body |
| [`boss_fastener`](fission180://docs/reference/boss_fastener.md) | Boss fastener | Plastic | PLASTIC > CREATE > Boss > Fastener: Create Component | changes the design (one undo step) | a solid body |
| [`rest`](fission180://docs/reference/rest.md) | Rest | Plastic | PLASTIC > CREATE > Rest | changes the design (one undo step) | a solid body |
| [`snap_fit`](fission180://docs/reference/snap_fit.md) | Snap fit | Plastic | PLASTIC > CREATE > Snap Fit | changes the design (one undo step) | a solid body |
| [`lip`](fission180://docs/reference/lip.md) | Lip | Plastic | PLASTIC > CREATE > Lip | changes the design (one undo step) | a solid body |
| [`design_advice`](fission180://docs/reference/design_advice.md) | Design advice | Plastic | PLASTIC > INSPECT > Design Advice | read-only | a solid body |
| [`cam_setup`](fission180://docs/reference/cam_setup.md) | New setup | Manufacture | MANUFACTURE > MILLING > SETUP > New Setup | changes the design (one undo step) | a solid body |
| [`cam_operation`](fission180://docs/reference/cam_operation.md) | New operation | Manufacture | MANUFACTURE > MILLING > 2D / 3D / DRILLING | changes the design (one undo step) | a solid body |
| [`cam_edit`](fission180://docs/reference/cam_edit.md) | Edit setup or operation | Manufacture | MANUFACTURE > browser > right-click > Edit / Suppress | changes the design (one undo step) | a solid body |
| [`cam_delete`](fission180://docs/reference/cam_delete.md) | Delete setup or operation | Manufacture | MANUFACTURE > browser > right-click > Delete | changes the design (one undo step), destructive | an open design |
| [`cam_generate`](fission180://docs/reference/cam_generate.md) | Generate toolpaths | Manufacture | MANUFACTURE > MILLING > ACTIONS > Generate | changes the design (one undo step) | a solid body |
| [`cam_simulate`](fission180://docs/reference/cam_simulate.md) | Simulate | Manufacture | MANUFACTURE > MILLING > ACTIONS > Simulate | read-only | a solid body |
| [`cam_post`](fission180://docs/reference/cam_post.md) | Post process | Manufacture | MANUFACTURE > MILLING > ACTIONS > Post Process | writes files | a solid body |
| [`cam_setups`](fission180://docs/reference/cam_setups.md) | Setups and operations | Manufacture | MANUFACTURE > browser > Setups | read-only | an open design |
| [`cam_tools`](fission180://docs/reference/cam_tools.md) | Tool library | Manufacture | MANUFACTURE > MILLING > MANAGE > Tool Library | read-only | nothing |
| [`cam_setup_sheet`](fission180://docs/reference/cam_setup_sheet.md) | Setup sheet | Manufacture | MANUFACTURE > MILLING > ACTIONS > Setup Sheet | writes files | a solid body |
| [`cam_tool_library`](fission180://docs/reference/cam_tool_library.md) | Change tool library | Manufacture | MANUFACTURE > MILLING > MANAGE > Tool Library (New Tool, Edit, Copy, Delete, New Library) | changes the design (one undo step), writes files, destructive | nothing |
| [`anim_storyboard`](fission180://docs/reference/anim_storyboard.md) | Storyboard | Animation | ANIMATION > STORYBOARD > New Storyboard (and a storyboard tab's right-click menu) | changes the design (one undo step) | an open design |
| [`anim_transform`](fission180://docs/reference/anim_transform.md) | Transform components | Animation | ANIMATION > TRANSFORM > Transform Components | changes the design (one undo step) | an open design |
| [`anim_explode`](fission180://docs/reference/anim_explode.md) | Auto explode | Animation | ANIMATION > TRANSFORM > Auto Explode: One Level / All Levels | changes the design (one undo step) | an open design |
| [`anim_manual_explode`](fission180://docs/reference/anim_manual_explode.md) | Manual explode | Animation | ANIMATION > TRANSFORM > Manual Explode | changes the design (one undo step) | an open design |
| [`anim_show_hide`](fission180://docs/reference/anim_show_hide.md) | Show / hide | Animation | ANIMATION > TRANSFORM > Show/Hide | changes the design (one undo step) | an open design |
| [`anim_restore_home`](fission180://docs/reference/anim_restore_home.md) | Restore home | Animation | ANIMATION > TRANSFORM > Restore Home | changes the design (one undo step) | an open design |
| [`anim_callout`](fission180://docs/reference/anim_callout.md) | Create callout | Animation | ANIMATION > ANNOTATION > Create Callout | changes the design (one undo step) | an open design |
| [`anim_storyboards`](fission180://docs/reference/anim_storyboards.md) | Storyboards and actions | Animation | ANIMATION > ANIMATION TIMELINE | read-only | an open design |
| [`anim_publish_video`](fission180://docs/reference/anim_publish_video.md) | Publish video | Animation | ANIMATION > PUBLISH > Publish Video | writes files | an open design, the Fission 180 window |
| [`anim_view`](fission180://docs/reference/anim_view.md) | View action | Animation | ANIMATION > VIEW > View | changes the design (one undo step) | an open design |
| [`anim_action`](fission180://docs/reference/anim_action.md) | Edit animation actions | Animation | ANIMATION > ANIMATION TIMELINE > action > Edit Start/End, drag, Copy, Paste, Paste Reversed, Delete | changes the design (one undo step) | an open design |
| [`scene_settings`](fission180://docs/reference/scene_settings.md) | Scene Settings | Render | RENDER > SETUP > Scene Settings | changes the design (one undo step) | an open design |
| [`render_lamp`](fission180://docs/reference/render_lamp.md) | Lamps | Render | RENDER > SETUP > Lamps | changes the design (one undo step) | an open design |
| [`render_picture`](fission180://docs/reference/render_picture.md) | Render | Render | RENDER > RENDER > Render | writes files | an open design |
| [`canvas_render`](fission180://docs/reference/canvas_render.md) | In-canvas Render | Render | RENDER > IN-CANVAS RENDER > In-canvas Render | writes files | an open design, the Fission 180 window |
| [`render_turntable`](fission180://docs/reference/render_turntable.md) | Turntable | Render | RENDER > RENDER > Turntable | writes files | an open design |
| [`print_part`](fission180://docs/reference/print_part.md) | 3D print | Import and export | UTILITIES > MAKE > 3D Print | writes files | an open design |
| [`export_everything`](fission180://docs/reference/export_everything.md) | Export everything | Import and export | UTILITIES > MAKE > Export Everything | writes files | an open design |
| [`as_built_joint`](fission180://docs/reference/as_built_joint.md) | As-built joint | Assemble | ASSEMBLE > As-built Joint | changes the design (one undo step) | an open design |
| [`joint_origin`](fission180://docs/reference/joint_origin.md) | Joint origin | Assemble | SOLID > CREATE > Joint Origin (and ASSEMBLE > Joint Origin) | changes the design (one undo step) | an open design |
| [`rigid_group`](fission180://docs/reference/rigid_group.md) | Rigid group | Assemble | ASSEMBLE > Rigid Group | changes the design (one undo step) | an open design |
| [`tangent_relationship`](fission180://docs/reference/tangent_relationship.md) | Tangent relationship | Assemble | ASSEMBLE > Tangent Relationship | changes the design (one undo step) | an open design |
| [`motion_link`](fission180://docs/reference/motion_link.md) | Motion link | Assemble | ASSEMBLE > Motion Link | changes the design (one undo step) | an open design |
| [`contact`](fission180://docs/reference/contact.md) | Contact sets | Assemble | ASSEMBLE > Enable Contact Sets / Enable All Contact / Disable Contact / New Contact Set | changes the design (one undo step) | an open design |
| [`position`](fission180://docs/reference/position.md) | Capture / revert position | Assemble | ASSEMBLE > Capture Position / Revert Position | changes the design (one undo step) | an open design |
| [`duplicate_with_joints`](fission180://docs/reference/duplicate_with_joints.md) | Duplicate with joints | Assemble | ASSEMBLE > Duplicate With Joints | changes the design (one undo step) | an open design |
| [`motion_study`](fission180://docs/reference/motion_study.md) | Motion study | Assemble | ASSEMBLE > Motion Study | changes the design (one undo step) | an open design |
| [`decal`](fission180://docs/reference/decal.md) | Decal | Import and export | INSERT > Decal | changes the design (one undo step) | an open design |
| [`canvas`](fission180://docs/reference/canvas.md) | Canvas | Import and export | INSERT > Canvas | changes the design (one undo step) | an open design |
| [`insert_svg`](fission180://docs/reference/insert_svg.md) | Insert SVG / DXF | Import and export | INSERT > Insert SVG (and Insert DXF with its placement) | changes the design (one undo step) | an open design |
| [`derive`](fission180://docs/reference/derive.md) | Derive | Import and export | SOLID > CREATE > Derive / INSERT > Insert Derive | changes the design (one undo step) | an open design |
| [`coordinate_system`](fission180://docs/reference/coordinate_system.md) | User coordinate system | Construct | SOLID > CONSTRUCT > User Coordinate System | changes the design (one undo step) | an open design |
| [`base_feature`](fission180://docs/reference/base_feature.md) | Base feature | Timeline (history) | SOLID > CREATE > Create Base Feature / Finish Base Feature | changes the design (one undo step) | an open design |
| [`compute_all`](fission180://docs/reference/compute_all.md) | Compute all | Timeline (history) | SOLID > MODIFY > Compute All (Ctrl+B) | changes the design (one undo step) | an open design |
| [`analysis`](fission180://docs/reference/analysis.md) | Surface analysis | Inspect and measure | INSPECT > Draft / Minimum Radius / Curvature Map / Accessibility / Zebra / Environmental Map / Curvature Comb / Isocurve Analysis | read-only | an open design |
| [`component_colors`](fission180://docs/reference/component_colors.md) | Component colors | Inspect and measure | INSPECT > Display Component Colors (Shift+N) / Component Color Swatch | changes the design (one undo step) | an open design |
| [`inspect_mesh`](fission180://docs/reference/inspect_mesh.md) | Inspect mesh | Mesh | MESH > PREPARE > Repair (its analysis), Properties of a mesh body | read-only | an open design |
| [`convert_mesh`](fission180://docs/reference/convert_mesh.md) | Convert mesh | Mesh | MESH > CONVERT > Convert Mesh | changes the design (one undo step) | an open design |
| [`mesh_prepare`](fission180://docs/reference/mesh_prepare.md) | Prepare mesh | Mesh | MESH > PREPARE > Repair, Generate Face Groups, Create Face Group, Combine Face Groups; MESH > MODIFY > Make Closed Mesh | changes the design (one undo step) | an open design |
| [`mesh_modify`](fission180://docs/reference/mesh_modify.md) | Modify mesh | Mesh | MESH > MODIFY > Remesh, Reduce, Plane Cut, Shell, Smooth, Move/Copy, Combine, Separate, Reverse Normal, Direct Edit, Erase and Fill, Delete Faces | changes the design (one undo step) | an open design |
| [`tessellate`](fission180://docs/reference/tessellate.md) | Tessellate | Mesh | MESH > CREATE > Tessellate | changes the design (one undo step) | an open design |
| [`mesh_section_sketch`](fission180://docs/reference/mesh_section_sketch.md) | Mesh section sketch | Mesh | MESH > CREATE > Create Mesh Section Sketch | changes the design (one undo step) | an open design |
| [`fit_mesh_section`](fission180://docs/reference/fit_mesh_section.md) | Fit curves to mesh section | Mesh | SKETCH > CREATE > Fit Curves to Mesh Section | changes the design (one undo step) | an open design |
| [`create_form`](fission180://docs/reference/create_form.md) | Create Form | Form (free shapes) | SOLID > CREATE > Create Form | changes the design (one undo step) | nothing |
| [`edit_form`](fission180://docs/reference/edit_form.md) | Edit Form | Form (free shapes) | Timeline: double-click a Form step | changes the design (one undo step) | an open design |
| [`get_form`](fission180://docs/reference/get_form.md) | Look at a form | Form (free shapes) | (the FORM workspace's view) | read-only | nothing |
| [`list_configurations`](fission180://docs/reference/list_configurations.md) | List configurations | Parameters | SOLID > CONFIGURE > Configuration Table | read-only | an open design |
| [`edit_configurations`](fission180://docs/reference/edit_configurations.md) | Edit configurations | Parameters | SOLID > CONFIGURE > Create Configured Design, Configuration Table; browser > Switch Configuration | changes the design (one undo step) | an open design |
| [`edit_theme_tables`](fission180://docs/reference/edit_theme_tables.md) | Edit theme tables | Parameters | SOLID > CONFIGURE > Configuration Table > right-click > Create Theme Table, Move to | changes the design (one undo step) | an open design |
| [`export_configurations`](fission180://docs/reference/export_configurations.md) | Export configurations | Import and export | SOLID > CONFIGURE > Export Configurations | writes files | an open design |
| [`export_configuration_table`](fission180://docs/reference/export_configuration_table.md) | Export the configuration table | Parameters | SOLID > CONFIGURE > Configuration Table > Spreadsheet > Export to a Spreadsheet | writes files | an open design |
| [`import_configuration_table`](fission180://docs/reference/import_configuration_table.md) | Import the configuration table | Parameters | SOLID > CONFIGURE > Configuration Table > Spreadsheet > Import from a Spreadsheet | changes the design (one undo step) | an open design |
| [`add_configuration_series`](fission180://docs/reference/add_configuration_series.md) | Add a series of configurations | Parameters | SOLID > CONFIGURE > Configuration Table > Add Series | changes the design (one undo step) | an open design |
| [`check_configurations`](fission180://docs/reference/check_configurations.md) | Check configurations | Parameters | SOLID > CONFIGURE > Configuration Table > Check All | read-only | an open design |
| [`repair_configuration_table`](fission180://docs/reference/repair_configuration_table.md) | Repair the configuration table | Parameters | SOLID > CONFIGURE > Configuration Table (of a design whose table is damaged) | changes the design (one undo step) | an open design |
| [`electronics_design`](fission180://docs/reference/electronics_design.md) | Electronics Design | Electronics | ELECTRONICS > New Electronics Design | changes the design (one undo step) | nothing |
| [`electronics_info`](fission180://docs/reference/electronics_info.md) | Electronics Info | Electronics | ELECTRONICS > Design Manager | read-only | an open design |
| [`electronics_library`](fission180://docs/reference/electronics_library.md) | Electronics Library | Electronics | ELECTRONICS > LIBRARY > Library | changes the design (one undo step) | nothing |
| [`electronics_part`](fission180://docs/reference/electronics_part.md) | Edit Own Part | Electronics | ELECTRONICS > LIBRARY > Create, Symbol, Footprint, Package, Connect | changes the design (one undo step) | an open design |
| [`electronics_library_files`](fission180://docs/reference/electronics_library_files.md) | Import, Export and Keep Parts | Electronics | ELECTRONICS > LIBRARY > More > Import, Export, Copy to My Library, Libraries on This Computer | changes the design (one undo step), writes files | nothing |
| [`electronics_schematic`](fission180://docs/reference/electronics_schematic.md) | Schematic | Electronics | ELECTRONICS > SCHEMATIC | changes the design (one undo step) | an open design |
| [`electronics_board`](fission180://docs/reference/electronics_board.md) | 2D PCB | Electronics | ELECTRONICS > 2D PCB | changes the design (one undo step) | an open design |
| [`electronics_check`](fission180://docs/reference/electronics_check.md) | ERC and DRC | Electronics | ELECTRONICS > VALIDATE > ERC, RULES > DRC | read-only | an open design |
| [`electronics_simulate`](fission180://docs/reference/electronics_simulate.md) | Simulate Circuit | Electronics | ELECTRONICS > SIMULATE > Simulate | read-only | an open design |
| [`electronics_picture`](fission180://docs/reference/electronics_picture.md) | Look at Schematic or Board | Electronics | ELECTRONICS > SCHEMATIC / 2D PCB | writes files | an open design |
| [`electronics_to_design`](fission180://docs/reference/electronics_to_design.md) | 3D PCB | Electronics | ELECTRONICS > 3D PCB | changes the design (one undo step) | an open design |
| [`electronics_export`](fission180://docs/reference/electronics_export.md) | Manufacturing Files | Electronics | ELECTRONICS > MANUFACTURING > Export | writes files | an open design |
| [`my_library`](fission180://docs/reference/my_library.md) | My Library | Import and export | INSERT > My Library, and Add to My Library in the browser | changes the design (one undo step) | nothing |
| [`lattice`](fission180://docs/reference/lattice.md) | Volumetric Lattice | Modify | SOLID > MODIFY > Volumetric Lattice | changes the design (one undo step) | an open design |
| [`generative_study`](fission180://docs/reference/generative_study.md) | Generative Study | Simulation | GENERATIVE DESIGN > STUDY > New Study | changes the design (one undo step) | an open design |
| [`generate_outcomes`](fission180://docs/reference/generate_outcomes.md) | Generate | Simulation | GENERATIVE DESIGN > GENERATE > Generate | changes the design (one undo step) | an open design, a solid body |
| [`list_outcomes`](fission180://docs/reference/list_outcomes.md) | Explore | Simulation | GENERATIVE DESIGN > EXPLORE > Explore | read-only | an open design |
| [`make_outcome`](fission180://docs/reference/make_outcome.md) | Make a Body of an Outcome | Simulation | GENERATIVE DESIGN > EXPLORE > Make a Body of It | changes the design (one undo step) | an open design, a solid body |
| [`code_part`](fission180://docs/reference/code_part.md) | Code | Create (SOLID) | SOLID > CREATE > Code | changes the design (one undo step) | nothing |
| [`import_partdown`](fission180://docs/reference/import_partdown.md) | Import Partdown | Import and export | File > Open, and INSERT > Insert STEP (a Partdown design) | changes the design (one undo step) | nothing |
| [`run_steps`](fission180://docs/reference/run_steps.md) | Run several steps | Timeline (history) | Several commands in a row, as one Undo step | changes the design (one undo step) | nothing |

## Help

- [`plan_approach`](fission180://docs/reference/plan_approach.md): Plan a job before you build: give the person's request in their own words (and the body, mesh, component or drawing it is about).
- [`ask_person`](fission180://docs/reference/ask_person.md): Ask the person questions as a form in the AI app (MCP elicitation), where the app can show one (Claude Code in a terminal does): the answer is what they filled in, or that they declined.
- [`get_help`](fission180://docs/reference/get_help.md): Read Fission 180's rules for AI tools: overview, approach (before you build: plan, ask, pick the cheapest tool), workspaces (where every workspace's tools are), selectors (how to pick faces and edges), picks (planes, axes, faces, edges, corners), body_picks, sketches (planes and coordinates), geometry (sketch shapes), curves (paths and rails), steps (ids), assemblies (components, joints, limits, gears), expressions (parameters in fields), workflow (how to build and check a part), checking (the tools that check your work with numbers and pictures), docs (where the documentation is and how to search it), code (the language of code_part), tools (every tool by category with its Fusion command).
- [`list_tools`](fission180://docs/reference/list_tools.md): Find tools: by goal in plain words (goal "round the edges", "make it hollow", "turn a mesh into a solid": the best tools first), by workspace (design, simulation, manufacture, animation, render, drawing; any: help, files, the view) or by category; each with its purpose, its Fusion command, whether it changes the design and whether it can run now (and why not).
- [`docs_search`](fission180://docs/reference/docs_search.md): Search Fission 180's documentation for AI models: the handbook (how Fission 180 works, Fusion's ideas mapped to Fission 180, coordinates, the timeline, undo, checking your work, failures and how to recover), the selector cookbook, tested recipes for common parts, one reference page per tool (every argument, errors, a real example) and Fission 180's own user documentation (cheat sheet, known issues, one Fusion parity spec per feature).
- [`docs_read`](fission180://docs/reference/docs_read.md): Read one document of Fission 180's documentation for AI models, or one section of it: path is what docs_search answers (handbook.md, recipes/bracket.md, reference/extrude.md, user/known-issues.md), optionally with #anchor for one section (or give section).
- [`examples_search`](fission180://docs/reference/examples_search.md): Find worked examples: recipes (tested sequences of tool calls that build a common part: bracket, enclosure with lid, shaft with keyway, gear pair, flange with bolt pattern, threaded fastener, snap-fit, sheet-like part, revolved knob, lofted handle, surface patch...) and golden models (about 450 small designs in Fission 180's design-step language, each with its measured volume and size: proof of what a feature does).

## Designs and files

- [`undo`](fission180://docs/reference/undo.md): Undo the last change in Fission 180 (each AI change is one undo step).
- [`redo`](fission180://docs/reference/redo.md): Redo the change undo took back (one AI call or one Fission 180 command at a time; a new change after an undo clears what could be redone).
- [`save`](fission180://docs/reference/save.md): Save the design.
- [`new_design`](fission180://docs/reference/new_design.md): Start a new, empty design (with one body) and make it the active one.
- [`design_units`](fission180://docs/reference/design_units.md): Change the units of the open design: what the person sees and types in every dialog, dimension and list, and what a length given as a text without a unit means.
- [`open_design`](fission180://docs/reference/open_design.md): Open a design (.FCStd) or a STEP / IGES / SAT file as a new design (its components and bodies kept).
- [`save_as`](fission180://docs/reference/save_as.md): Save the design under a new name (a full path ending in .FCStd); the design then lives there.
- [`close_design`](fission180://docs/reference/close_design.md): Close a design (default: the active one).
- [`list_designs`](fission180://docs/reference/list_designs.md): List the open designs: name, label, file, whether it has unsaved changes and which one is active.
- [`switch_design`](fission180://docs/reference/switch_design.md): Make another open design the active one (the tools then work on it).
- [`find_design`](fission180://docs/reference/find_design.md): Designs the active one inserts or derives from whose file is not where it was (moved or renamed outside Fission 180; list_designs shows them as designs_not_found).

## Inspect and measure

- [`get_design`](fission180://docs/reference/get_design.md): Describe the open Fission 180 design: its bodies (volume in mm3, bounding box in mm), the timeline steps with their ids (use these ids in profile, sketch and features arguments), the user parameters and the sketches with their areas.
- [`measure`](fission180://docs/reference/measure.md): Measure between two picks a and b of the current body or the origin: the minimum distance (mm) and, where it makes sense, the angle (degrees), like Fission 180's Measure tool; also the X / Y / Z distances, the two nearest points and what each pick is (length, area, radius...).
- [`find_bodies`](fission180://docs/reference/find_bodies.md): The shown bodies of a size (mm, between opposite corners of their box) and / or wholly inside a box, smallest first: the screws of an imported assembly, say.
- [`physical_properties`](fission180://docs/reference/physical_properties.md): Physical properties of bodies, as Fusion's Properties: volume (mm3), area (mm2), material and density, mass (g), centre of mass and bounding box (mm), number of faces, edges and solids, and whether the solid is valid.
- [`center_of_mass`](fission180://docs/reference/center_of_mass.md): The centre of mass of bodies together (Fusion's Center of Mass), weighted by their materials.
- [`interference`](fission180://docs/reference/interference.md): Find where bodies overlap (Fusion's Interference): every pair that overlaps with the overlapping volume (mm3) and where: places, the biggest first, each with its box (design coordinates), its thinnest side (about how far to move) and the faces of either body that bound it.
- [`section_analysis`](fission180://docs/reference/section_analysis.md): Cut the design with a plane to look inside (Fusion's Section Analysis): plane (a pick: an origin plane or a flat face), distance (offset, mm), x_angle / y_angle (tilt, degrees), flip.
- [`inspect_design`](fission180://docs/reference/inspect_design.md): Read the whole design as numbers, to check work before trusting a picture: every body (valid solid or not, volume mm3, area mm2, bounding box and size mm, centre of mass, number of solids, faces, edges and corners, material and mass, shown or hidden); every timeline step in order (id, name, kind, body, done or rolled back, suppressed, status and the error message when it failed, its main values; detail full adds every option as get_step shows them); user parameters; components and joints; construction geometry; sketches (closed areas, fully constrained); drawings; and what is selected in Fission 180 (window only).
- [`query_geometry`](fission180://docs/reference/query_geometry.md): List the faces, edges or corners (vertices) of a body or step that a selector picks, with facts about each: type (plane, cylinder.
- [`check_design`](fission180://docs/reference/check_design.md): Check that the design is sound, before saving or exporting it: every body is one valid, closed solid (invalid or open shapes, bodies made of several pieces, empty bodies), closed spaces inside a body (a hole or cut that does not come out), timeline steps that failed or warn (with the reason), steps left after the history marker, suppressed steps, sketches with conflicting constraints, and bodies that overlap (Fusion's Interference; interference: false skips it, it takes longest).
- [`check_print`](fission180://docs/reference/check_print.md): Can the bodies be 3D printed as they stand: which faces need support (they look down and lie flatter than angle from upright), which way up needs the least, how much stands on the bed, walls thinner than min_wall, separate pieces and closed hollows.
- [`diff_design`](fission180://docs/reference/diff_design.md): What changed in the design since: a snapshot id that inspect_design answered ("S3"), "last_change" (just before the latest change an AI made: what that change did), or a step id (the solid as it was right after that step, compared with now: what the later steps did).
- [`analysis`](fission180://docs/reference/analysis.md): INSPECT's analyses as numbers (nothing is left in the design).
- [`component_colors`](fission180://docs/reference/component_colors.md): Each component's colour for telling them apart (Fusion's Display Component Colors): on draws every component in its colour in the window (false: their own looks again); swatch shows the colour marks in the browser and timeline; cycle: components that take the next colour.

## Sketch

- [`create_sketch`](fission180://docs/reference/create_sketch.md): Create a sketch with closed shapes (and lines) in it, ready for extrude, revolve or hole.
- [`create_curve_sketch`](fission180://docs/reference/create_curve_sketch.md): Create a sketch of open curves and points: the paths, rails, guide curves and rib / web curves that sweep, loft, pipe, rib, web, pattern_on_path and split_body use, and points for holes and lofts.
- [`add_to_sketch`](fission180://docs/reference/add_to_sketch.md): Draw more in an existing sketch (Fusion: edit the sketch and draw): closed shapes (geometry, the same items as create_sketch, with their named dimensions) and open curves or points (curves, the same items as create_curve_sketch).
- [`get_sketch`](fission180://docs/reference/get_sketch.md): Read a sketch: its plane and placement (origin, x_axis, y_axis and normal: the side its offset counts, +Y for a sketch on XZ, as in Fusion; own_normal when the normal it is saved with differs, -Y on XZ; extrudes_toward: where a new extrude's positive distance goes, the normal unless an older extrude of it went the other way), every curve by index (type, points, radius, construction or not), every constraint by index (type, name, the curves it ties, its value for dimensions, driving or not, and for an unnamed dimension its parameter: the name Change Parameters and formulas use, d7), how many degrees of freedom are left (0: fully constrained, Fusion's padlock), the constraints that conflict or are redundant, and its closed areas (with a point inside each, for regions).
- [`sketch_constraint`](fission180://docs/reference/sketch_constraint.md): Add a geometric constraint to a sketch, as Fusion's Constraints panel: coincident (two points, or a point on a curve), horizontal / vertical (a line, or two points), parallel, perpendicular, tangent, equal, collinear (two lines), concentric (two circles or arcs), midpoint (a point and a line or arc), symmetric (two points or curves and the line they mirror about, third), fix / unfix (lock or free a curve or point), point_on (a point on a curve), curvature (Fusion's Curvature: a spline and a line join with matching curvature, G2; with an arc or spline G1 and the answer says so; smooth: plain tangent).
- [`sketch_autoconstrain`](fission180://docs/reference/sketch_autoconstrain.md): Find the constraints and dimensions a sketch still misses and add them in one step: ends that meet are joined, level and upright lines, smooth joints, equal circles and rows of holes are kept, then the sizes and places that are left get dimensions, until nothing can move.
- [`sketch_dimension`](fission180://docs/reference/sketch_dimension.md): Add a driving dimension to a sketch, like Fusion's Sketch Dimension: distance (between two points, a point and a line, or one line's length), distance_x / distance_y (horizontal / vertical), radius, diameter, angle (between two lines, or of one line to the x axis).
- [`set_sketch_dimension`](fission180://docs/reference/set_sketch_dimension.md): Change a sketch dimension: by its name (rectangles made by create_sketch with a name have <name>.width, <name>.height, <name>.x, <name>.y; circles <name>.diameter, <name>.x, <name>.y; any dimension also by the name Change Parameters gives it, d7, get_sketch's parameter) or by its index (get_sketch).
- [`sketch_delete`](fission180://docs/reference/sketch_delete.md): Delete curves and / or constraints of a sketch by their indexes (get_sketch).
- [`sketch_break_link`](fission180://docs/reference/sketch_break_link.md): Fusion's Break Link: projected (purple) curves become the sketch's own curves where they are (with the constraints on them; a curve that made no profile becomes a construction curve), kept 3D curves (Include 3D Geometry's, Project to Surface's, Isoparametric) the sketch's own 3D curves.
- [`sketch_in_space`](fission180://docs/reference/sketch_in_space.md): Draw and hold curves of a sketch that leave its plane: paths for sweep and pipe, rails for loft (a new sketch for them: create_curve_sketch with one point).
- [`sketch_polygon`](fission180://docs/reference/sketch_polygon.md): Add a regular polygon to a sketch, Fusion's way: center and point, where point is the middle of an edge (circumscribed, default) or a corner (inscribed).
- [`sketch_trim`](fission180://docs/reference/sketch_trim.md): Trim sketch curves, as clicking Trim at each point in turn: the curve nearest the point loses the piece between its neighbouring intersections.
- [`sketch_text`](fission180://docs/reference/sketch_text.md): Write text in a sketch (Fusion's sketch Text): its letters become areas you can extrude (profile: the text's id) or emboss.
- [`sketch_draw`](fission180://docs/reference/sketch_draw.md): The SKETCH tab's drawing tools beyond add_to_sketch's plain shapes, with the tools' own code and constraints (a slot stays a slot).
- [`sketch_modify`](fission180://docs/reference/sketch_modify.md): The SKETCH tab's MODIFY tools by their own code: fillet / chamfer: points at corners (where two curves meet), radius (fillet) or distance (chamfer; distance2 or angle (degrees) for unequal sides), each a dimension; extend: points on curves near the end to grow until it meets another curve; break: points on the pieces to split at their nearest crossings (trim removes a piece: sketch_trim); offset: curves (a chain of indexes), distance (mm; + outside a closed chain, whichever way it was drawn; on an open chain + is on the right going along the first picked curve from its start to its end; - the other side), both_sides; the answer names the offset's dimension (its index and its name, d7); its value stays above 0: for the other side, offset again with the other sign; toggle_construction: curves become construction (or back).
- [`sketch_pattern`](fission180://docs/reference/sketch_pattern.md): Repeat sketch curves with the SKETCH tab's own code; the copies stay tied to the originals (change one, they follow).
- [`sketch_project`](fission180://docs/reference/sketch_project.md): Bring model geometry into a sketch; it follows the model.

## Create (SOLID)

- [`extrude`](fission180://docs/reference/extrude.md): Extrude a sketch's areas into a solid (Fission 180's Extrude).
- [`revolve`](fission180://docs/reference/revolve.md): Revolve a sketch's areas around an axis (Fission 180's Revolve).
- [`hole`](fission180://docs/reference/hole.md): Drill holes into the part (Fission 180's Hole).
- [`pattern`](fission180://docs/reference/pattern.md): Repeat earlier steps (features: their ids, e.g.
- [`sweep`](fission180://docs/reference/sweep.md): Sweep a profile along a path (Fusion's Sweep).
- [`loft`](fission180://docs/reference/loft.md): Loft through profiles in order (Fusion's Loft).
- [`rib`](fission180://docs/reference/rib.md): Fusion's Rib: a thin wall from one open sketch curve; the rib grows in the sketch plane to the part, always joined to the part.
- [`web`](fission180://docs/reference/web.md): Fusion's Web: a thin wall from open sketch curves; the web grows out of the sketch plane, always joined to the part.
- [`emboss`](fission180://docs/reference/emboss.md): Emboss (raise) or deboss (sink) a sketch's areas onto faces of the part, wrapping them onto curved faces (Fusion's Emboss).
- [`thread`](fission180://docs/reference/thread.md): Put a thread on round faces (Fusion's Thread).
- [`primitive`](fission180://docs/reference/primitive.md): Make a box, cylinder, sphere or torus (Fusion's primitives) on an origin plane, a flat face or a construction plane, in that plane's own x / y frame; offset starts it that far above (a minus: below) the plane.
- [`coil`](fission180://docs/reference/coil.md): Make a coil (spring, helix) or a flat spiral (Fusion's Coil): plane and x / y of its centre, diameter, type rev_height (revolutions + height), rev_pitch, height_pitch or spiral; revolutions, height, pitch (mm per turn), angle (taper, degrees), clockwise; section circular | square | tri_ext | tri_int, section_position inside | center | outside, section_size (mm).
- [`pipe`](fission180://docs/reference/pipe.md): Make a pipe along a path (Fusion's Pipe): path {"sketch": id, "curve": i} (get_sketch's curve index, from 0) or {"sketch": id, "edge": n} (the sketch's n-th edge, from 1), with the curves joined to it end to end when chain is true (sharp corners too: mitred), or {"edges": edge selector} (edges of the part).
- [`gear`](fission180://docs/reference/gear.md): Make an involute gear (Fission 180's Gear tool): type spur | internal (a ring with teeth inside: rim) | rack (rack_size teeth or length with rack_length, rack_height); standard metric (module, mm) | english (diametral_pitch, teeth per inch); teeth, pressure_angle (14.5, 20 or 25 degrees), backlash, fillet (root fillet, mm), thickness, symmetric (both sides of the plane), hole (bore diameter, 0 none), plane, x / y (its centre), offset (mm along its axis), rotation (degrees about it; 0: a tooth points along its plane's +X, 180 / teeth: a gap does; meshing gears need a tooth facing a gap).
- [`rectangular_pattern`](fission180://docs/reference/rectangular_pattern.md): Fusion's Rectangular Pattern dialog: repeat features (step ids), faces or the whole body in rows.
- [`circular_pattern`](fission180://docs/reference/circular_pattern.md): Fusion's Circular Pattern dialog: repeat features, faces or the whole body around an axis: X | Y | Z, {"edge": selector} (a straight edge) or {"face": selector} (a round face's axis).
- [`pattern_on_path`](fission180://docs/reference/pattern_on_path.md): Fusion's Pattern on Path: repeat features, faces or the body along a sketch curve.
- [`mirror`](fission180://docs/reference/mirror.md): Fusion's Mirror: mirror features, faces or the whole body about a plane: XY | XZ | YZ or {"face": selector} (a flat face of the part).
- [`code_part`](fission180://docs/reference/code_part.md): Make a part from a short program, kept as one step of the timeline: best for parts with rules (rows, rings and honeycombs of features, shapes from formulas, families of sizes), where sketches would take many calls.

## Modify

- [`fillet`](fission180://docs/reference/fillet.md): Round edges of the current body with a radius (Fission 180's Fillet).
- [`chamfer`](fission180://docs/reference/chamfer.md): Bevel edges of the current body (Fission 180's Chamfer).
- [`shell`](fission180://docs/reference/shell.md): Hollow the current body out with a wall thickness (Fission 180's Shell).
- [`press_pull`](fission180://docs/reference/press_pull.md): Fusion's Press Pull: push or pull faces by a distance (mm, negative pushes in: it takes material away, so a hole's round face with -0.5 makes the hole 1 mm wider), or give edges (they get a fillet of that radius), or fillet_face (a face a fillet made: that fillet's radius becomes distance).
- [`fillet_sets`](fission180://docs/reference/fillet_sets.md): Fusion's Fillet or Chamfer dialog with several selection sets in one step (the "+" rows): each set picks edges / faces / features and has its own size.
- [`rule_fillet`](fission180://docs/reference/rule_fillet.md): Fusion's Rule Fillet: round every edge a rule finds, found again whenever the part changes.
- [`full_round_fillet`](fission180://docs/reference/full_round_fillet.md): Fusion's Full Round Fillet: each selector picks one centre face (the top of a rib, also a curved, tapered or drafted one, or a rim of one width between two flat sides); it is replaced by a round that touches both side faces.
- [`draft`](fission180://docs/reference/draft.md): Fusion's Draft: tilt faces by an angle for a mould.
- [`scale`](fission180://docs/reference/scale.md): Fusion's Scale: make the current body (or bodies: several step ids, one step; or a sketch: its curves and dimensions) bigger or smaller.
- [`combine`](fission180://docs/reference/combine.md): Fusion's Combine: join, cut or intersect bodies.
- [`split_body`](fission180://docs/reference/split_body.md): Fusion's Split Body: cut a body into pieces (new bodies).
- [`split_face`](fission180://docs/reference/split_face.md): Fusion's Split Face: split faces of a body with a tool, so they can be drafted or coloured on their own.
- [`silhouette_split`](fission180://docs/reference/silhouette_split.md): Fusion's Silhouette Split: split a body along its outline seen from a direction.
- [`replace_face`](fission180://docs/reference/replace_face.md): Fusion's Replace Face: move faces of a body onto a target (a plane or a face): faces (selector, of: the body's step), tangent_chain, target (a body pick: XY / XZ / YZ or {"face": selector, "of": id}).
- [`delete_face`](fission180://docs/reference/delete_face.md): Delete faces of the current body (Fusion: select faces, Delete): the gap heals, as when a fillet or a hole is removed.
- [`remove_bodies`](fission180://docs/reference/remove_bodies.md): Fusion's Remove: take bodies out of the design from this point of the timeline on (a timeline step: rolling back before it brings them back).
- [`delete_bodies`](fission180://docs/reference/delete_bodies.md): Delete bodies (picked in the browser, then Delete): they are gone from the whole history; what used them keeps working where it can.
- [`move_copy`](fission180://docs/reference/move_copy.md): Fusion's Move/Copy.
- [`align`](fission180://docs/reference/align.md): Fusion's Align (Objects: Bodies): move a body so that from (a face, edge or corner of it) lands on to (another face, edge, corner, plane or axis).
- [`physical_material`](fission180://docs/reference/physical_material.md): Give a body its physical material (Fusion's Physical Material): density for mass and the material's look.
- [`list_materials`](fission180://docs/reference/list_materials.md): List Fission 180's physical materials (key, name, density kg/m3, group) and appearances (key, name, colour), for physical_material and appearance.
- [`appearance`](fission180://docs/reference/appearance.md): Fusion's Appearance: colour a body, or some faces of it, without changing its material.
- [`lattice`](fission180://docs/reference/lattice.md): Fill a solid body (or a closed mesh body) with a lattice inside a solid skin: lighter parts for 3D printing.

## Surface

- [`surface`](fission180://docs/reference/surface.md): One of the SURFACE tab's tools (thin surface bodies with no volume; Thicken, Boundary Fill and Stitch make solids).
- [`surface_modify`](fission180://docs/reference/surface_modify.md): The SURFACE tab's Fillet, Chamfer, Press Pull, Delete and Merge on a surface body (open faces, no volume, made with the surface tool; for a solid use fillet, chamfer, press_pull and delete_face).

## Form (free shapes)

- [`create_form`](fission180://docs/reference/create_form.md): Make a free, smooth shape (Create Form, a T-spline-like body): a mouse, a handle, a bottle, a seat, anything that is pushed and pulled rather than drawn.
- [`edit_form`](fission180://docs/reference/edit_form.md): Change a form that create_form or a person made (the FORM workspace), by more edits on it; the steps after it follow.
- [`get_form`](fission180://docs/reference/get_form.md): What a form is like in numbers: size, volume, faces, thinnest wall, tightest bend, open rims, symmetry, what is wrong with it; with list, where its faces, edges or points lie on the smooth surface and which way they look (where: a rule as in a pick).

## Sheet metal

- [`sheet_metal_rule`](fission180://docs/reference/sheet_metal_rule.md): Add or change a sheet metal rule In This Design (Fusion's Sheet Metal Rules): thickness, bend radius, K factor, gaps and reliefs of every flange, bend and flat pattern of a body following it.
- [`flange`](fission180://docs/reference/flange.md): Fusion's Flange, the sheet metal body maker, in the active sheet metal rule's thickness.
- [`lofted_flange`](fission180://docs/reference/lofted_flange.md): Fusion's lofted flange: a sheet of the rule's thickness lofted between two profiles on separate planes (both open or both closed, lines and arcs only), like a square-to-round transition.
- [`bend`](fission180://docs/reference/bend.md): Fusion's Bend: bend the active flat sheet metal body along sketch lines that lie across its top or bottom face (draw them in a sketch on that face, or on its plane).
- [`hem`](fission180://docs/reference/hem.md): Fusion's Hem: fold sheet edges of the active sheet metal body back on themselves (safe edges, stiffening).
- [`join_by_bend`](fission180://docs/reference/join_by_bend.md): Fusion's Join by Bend: one bend joins two sheet metal bodies of the same thickness into one (the active body keeps the step; the other is used up).
- [`corner_closure`](fission180://docs/reference/corner_closure.md): Fusion's Corner Closure: close the open corner where two flanges of the active sheet metal body meet.
- [`sheet_metal_fillet`](fission180://docs/reference/sheet_metal_fillet.md): Fusion's sheet metal fillet: round the corners of the active sheet metal body's plates, i.e.
- [`sheet_metal_chamfer`](fission180://docs/reference/sheet_metal_chamfer.md): Fusion's sheet metal chamfer: chamfer the corners of the active sheet metal body's plates, i.e.
- [`convert_to_sheet_metal`](fission180://docs/reference/convert_to_sheet_metal.md): Fusion's Convert to Sheet Metal: the active solid body, one sheet of even thickness (made with Shell, Extrude, or imported) with flat walls and round bends, becomes a sheet metal body (its walls the flanges, its round faces the bends) that unfold, rip and the flat pattern work on.
- [`unfold`](fission180://docs/reference/unfold.md): Fusion's Unfold: lay some or all bends of the active sheet metal body flat in the timeline (the stationary face stays put), to cut holes and slots across the bends while they are flat; refold folds them back carrying the cuts.
- [`refold`](fission180://docs/reference/refold.md): Fusion's Refold: fold the bends an unfold laid flat back up, carrying the holes and slots cut while flat onto the walls and bends.
- [`rip`](fission180://docs/reference/rip.md): Fusion's Rip: open a closed or overlapping sheet (a tube, a box) of the active sheet metal body so it can be laid flat.
- [`flat_pattern`](fission180://docs/reference/flat_pattern.md): Fusion's Create Flat Pattern: lay a sheet metal body (body; default the active one) flat from a stationary face, every bend developed with the rule's K factor; the flat pattern follows later changes of the folded part (one per component).
- [`export_flat_pattern`](fission180://docs/reference/export_flat_pattern.md): Write a flat pattern as DXF for a laser or water-jet cutter (Fusion's Export DXF on the FLAT PATTERN tab): the outline and holes on their layers, the bend centre lines (up / down) and extent lines on theirs, with notes, in the design's units.

## Plastic

- [`plastic_rule`](fission180://docs/reference/plastic_rule.md): Assign a plastic rule to a component (Fusion's Assign Plastic Rule): the wall thickness, draft, radii, clearance and limits that Boss, Snap Fit, Lip, Rest and Design Advice start from, and the material the bodies get.
- [`boss`](fission180://docs/reference/boss.md): Fusion's Boss: screw bosses joining two halves of a plastic part (an enclosure and its lid).
- [`boss_fastener`](fission180://docs/reference/boss_fastener.md): Add the screws to an existing boss (the Boss dialog's Fastener > Create Component): a simple screw at every boss point in a component of its own, following the boss when it changes.
- [`rest`](fission180://docs/reference/rest.md): Fusion's Rest: a flat landing on a curved or sloping plastic wall (for a label, a switch, a PCB standoff).
- [`snap_fit`](fission180://docs/reference/snap_fit.md): Fusion's Snap Fit: a cantilever hook at each point between two bodies (a lid and its box) and the part it catches on the other body.
- [`lip`](fission180://docs/reference/lip.md): Fusion's Lip (Lip, Groove or Lip And Groove): a lip on the rim of one half of a plastic part and the matching groove in the other half, so the two locate and seal.
- [`design_advice`](fission180://docs/reference/design_advice.md): Fusion's Design Advice, read only: check plastic bodies for moulding problems against their plastic rule and say where: walls too thin or too thick (thickness), thickness that varies too much (variation), faces with too little draft for the pull direction (draft), knife edges (knife) and undercuts (undercut).

## Mesh

- [`inspect_mesh`](fission180://docs/reference/inspect_mesh.md): Read a mesh body before changing it (an STL / OBJ / 3MF from import_file, a tessellated body or a MESH step).
- [`convert_mesh`](fission180://docs/reference/convert_mesh.md): Make a solid body from a closed mesh body (MESH > Convert Mesh).
- [`mesh_prepare`](fission180://docs/reference/mesh_prepare.md): Get a mesh body ready, as the PREPARE dialogs do (one undo step, a step in the timeline).
- [`mesh_modify`](fission180://docs/reference/mesh_modify.md): Change a mesh body as a MODIFY dialog does (one undo and timeline step).
- [`tessellate`](fission180://docs/reference/tessellate.md): Make a mesh body from a solid body (MESH > Tessellate).
- [`mesh_section_sketch`](fission180://docs/reference/mesh_section_sketch.md): Make a sketch of where a plane cuts a mesh body (Create Mesh Section Sketch).
- [`fit_mesh_section`](fission180://docs/reference/fit_mesh_section.md): Put real curves on the section lines of a sketch made by mesh_section_sketch (Fit Curves to Mesh Section): the fewest lines, arcs and circles within tolerance, joined end to end, or one circle, ellipse or closed spline for each line.

## Construct

- [`construct_plane`](fission180://docs/reference/construct_plane.md): Make a construction plane (Fusion's CONSTRUCT menu) the way its dialog does; it follows what it is built on when the part changes and other tools can use it (sketch on a plane with create_sketch on, pick it with {"construct": id}).
- [`construct_axis`](fission180://docs/reference/construct_axis.md): Make a construction axis (Fusion's CONSTRUCT menu) the way its dialog does; it follows what it is built on when the part changes and other tools can use it (sketch on a plane with create_sketch on, pick it with {"construct": id}).
- [`construct_point`](fission180://docs/reference/construct_point.md): Make a construction point (Fusion's CONSTRUCT menu) the way its dialog does; it follows what it is built on when the part changes and other tools can use it (sketch on a plane with create_sketch on, pick it with {"construct": id}).
- [`coordinate_system`](fission180://docs/reference/coordinate_system.md): A user coordinate system (origin point and X / Y / Z axes) in the active body: a frame to sketch on (its XY plane), to measure from, or to attach things to.

## Assemble

- [`pattern_components`](fission180://docs/reference/pattern_components.md): Pattern a whole component (its copies are linked instances, as Fusion's): kind rectangular (direction, direction2: origin axes X / Y / Z; quantity, quantity2, distance, distance2, distribution extent | spacing) or circular (axis, quantity, angle, circular_type full | angle | symmetric).
- [`insert_hardware`](fission180://docs/reference/insert_hardware.md): Insert a standard part: on a flat face of the current body at at ([x, y, z], design coordinates; the hole it needs is made too), or into a hole that is there: any part of it, as in the dialog: edge (its rim, the edge of its countersink, a shaft's end) or wall (its wall, its countersink or chamfer, a shaft's side; at says where when the hole is open at both ends); onto (a screw put in by insert_hardware: its step id or its component's name): a nut or a washer goes onto it, at its end past the parts it holds and the washers on it, or a washer with stack: head under its head (the screw moves out by the washer's thickness), in the screw's size, jointed to it, similar: true on every screw of that insert; sketch + point ([x, y] in the sketch): on that sketch point along the sketch's normal (flip turns it round), its hole made when the point is on a face, jointed to the point.
- [`new_component`](fission180://docs/reference/new_component.md): Make a new, empty component (Fusion's New Component) with its own body, inside parent (a component id) or at the top of the design; it becomes the active component, so the next sketches and features go into it.
- [`components_from_bodies`](fission180://docs/reference/components_from_bodies.md): Put bodies into components of their own (one component per body), so joints can move them.
- [`move_to_component`](fission180://docs/reference/move_to_component.md): Move bodies or components into another component; they stay where they stand.
- [`copy_component`](fission180://docs/reference/copy_component.md): Copy a component and paste it: new false (default) makes a linked instance (it changes with the original, Fusion's Paste), new true an independent copy (Paste New); moved by dx / dy / dz (mm).
- [`activate`](fission180://docs/reference/activate.md): Make a body (by any step in it) or a component the one you work in: the next sketches and features go into it (Fusion's Activate Component).
- [`new_body`](fission180://docs/reference/new_body.md): Make a new, empty body in the active component and make it the active body: the next sketch and extrude go into it.
- [`joint`](fission180://docs/reference/joint.md): Fusion's Joint: the first component moves so that its snap point meets the second's.
- [`edit_joint`](fission180://docs/reference/edit_joint.md): Change a joint: its limits (Fusion's Edit Joint Limits: how far it turns or slides; drive_joint and drags stop there, a joint outside goes to the nearest one, and a motion link's other joint stops with it), or a joint's offset, angle and flip (an as-built joint has no offset; its flip makes a positive angle or slide go the other way, its parts stay).
- [`drive_joint`](fission180://docs/reference/drive_joint.md): Put a joint at an angle (degrees) and / or slide distance (mm), within its limits (edit_joint sets them); what hangs on it follows.
- [`ground`](fission180://docs/reference/ground.md): Ground a component (it never moves when joints solve) or unground it (ground: false).
- [`as_built_joint`](fission180://docs/reference/as_built_joint.md): Join two components WHERE THEY STAND NOW (nothing moves), Fusion's As-built Joint: for parts already modelled in place.
- [`joint_origin`](fission180://docs/reference/joint_origin.md): Put a joint origin on a component (Fusion's Joint Origin): a saved snap point with axes that moves with its geometry, for a joint where no edge or face gives the right point.
- [`rigid_group`](fission180://docs/reference/rigid_group.md): Lock two or more components together where they stand (Fusion's Rigid Group): they move as one when joints or drags move any of them.
- [`tangent_relationship`](fission180://docs/reference/tangent_relationship.md): Keep a face of one component touching a face of another while they move (Fusion's Tangent Relationship): a flat follower on a cam, a roller on a ramp.
- [`motion_link`](fission180://docs/reference/motion_link.md): Tie two joints' motions (Fusion's Motion Link): when the first moves values[0], the second moves values[1] (degrees for turning joints, mm for sliding ones): a gear pair [360, -720], a rack and pinion [360, 62.83].
- [`contact`](fission180://docs/reference/contact.md): Fusion's contact: with contact on, components stop where they touch when a joint is driven or dragged.
- [`position`](fission180://docs/reference/position.md): After components were moved by drive_joint or move_copy: capture keeps them where they are now (a Position step in the timeline, Fusion's Capture Position); revert puts them back where the last capture (or the joints) left them.
- [`duplicate_with_joints`](fission180://docs/reference/duplicate_with_joints.md): Copy jointed components to new places, joined there (Fusion's Duplicate With Joints): a screw (and its nut) into more holes.
- [`motion_study`](fission180://docs/reference/motion_study.md): Fusion's Motion Study: joints driven together over steps 0..100 by key values, kept in the design to play back (browser).

## Timeline (history)

- [`capture_design_history`](fission180://docs/reference/capture_design_history.md): Turn the timeline on or off for the design (Fusion's Capture Design History).
- [`get_timeline`](fission180://docs/reference/get_timeline.md): List the timeline in order: every step with its id, its name as the timeline shows it ("Extrude 2"), its kind, the body / component it belongs to, whether it is before the history marker (done) or after it (rolled_back), suppressed, its status (ok, warning, error, with the reason in plain words) and its main values (distance, radius, quantity...); plus where the history marker stands.
- [`get_step`](fission180://docs/reference/get_step.md): Read one step's definition, the way its dialog shows it when you double-click it: its kind and every option (distances, angles, operation, what it is built on), the formulas that drive values, its status and what it uses.
- [`edit_step`](fission180://docs/reference/edit_step.md): Change an existing step's options, as double-clicking it in the timeline: set {option: value} with the names get_step shows (extrude: distance, distance2, taper, direction, operation, through_all...; revolve: angle, type, direction, operation; fillet / chamfer: radius, distance...; hole: diameter, depth, extent, hole_type...; patterns: quantity, distance, angle...; shell, draft, scale, sweep, loft, rib, primitives, coil, pipe, gear, hardware, emboss, thread, surface, combine, split, move, align, construction planes...; sheet metal flange: height, angle, distance, position, datum, width_type...; bend, hem, corner closure, lofted flange, snap fit, lip, surface modify: the options get_step lists; flat pattern: face (a selector); joint: limits {angle: {min, max, rest}, slide: {...}}, offset, angle, flip).
- [`roll_timeline`](fission180://docs/reference/roll_timeline.md): Move the timeline's history marker: to start (an empty design), end, previous / next (one step), or after / before a step.
- [`suppress_step`](fission180://docs/reference/suppress_step.md): Suppress steps (they stay in the timeline but are skipped, as if they were not there) or bring them back (suppress: false).
- [`delete_step`](fission180://docs/reference/delete_step.md): Delete steps from the timeline (Fusion asks the same: steps that depend on them may break and are named in the answer).
- [`move_step`](fission180://docs/reference/move_step.md): Move a step before or after another one in the timeline.
- [`rename`](fission180://docs/reference/rename.md): Rename a timeline step, a body, a component, a sketch or a drawing (what the timeline and browser show; the id stays the same), or a user parameter (its formulas follow).
- [`group_steps`](fission180://docs/reference/group_steps.md): Group neighbouring timeline steps under one name (Fusion's timeline groups), or ungroup (ungroup: true with the group's id).
- [`base_feature`](fission180://docs/reference/base_feature.md): Fusion's base feature: start: the bodies made next (new_body first, or a tool with operation new_body) are NOT recorded step by step; finish: each becomes one base feature in the timeline (no parameters to edit later).
- [`compute_all`](fission180://docs/reference/compute_all.md): Compute every parameter and step of the design again from the start (Fusion's Compute All): after a design was opened with stale steps, or to find the steps that fail.
- [`run_steps`](fission180://docs/reference/run_steps.md): Run several tools in one call, in order, as one Undo step: the way to build a part you have planned (sketch, extrude, holes, fillets, then check_design and render).

## Parameters

- [`set_parameter`](fission180://docs/reference/set_parameter.md): Create or change a user parameter (Fission 180's Change Parameters).
- [`list_parameters`](fission180://docs/reference/list_parameters.md): List the design's parameters, as Change Parameters shows them: user parameters (name, formula, comment, value in mm or degrees; shown: what the person reads, for one in inches), parameters brought in by a Derive (read-only), and model parameters: every dimension in the design (each step's values and each sketch dimension: the step id, its label, its name when it is another (d7: a formula can use it), value, unit when it is not mm, and formula).
- [`delete_parameter`](fission180://docs/reference/delete_parameter.md): Delete a user parameter.
- [`set_model_parameter`](fission180://docs/reference/set_model_parameter.md): Change a model parameter: one value of a step (label as list_parameters shows it: "Distance", "Radius", "Set 1 Size", "Quantity"...) or a sketch dimension (its name or label).
- [`list_configurations`](fission180://docs/reference/list_configurations.md): The variants (configurations) of the design.
- [`edit_configurations`](fission180://docs/reference/edit_configurations.md): Make and change the variants of one design, kept in a table (Fusion's Configurations).
- [`edit_theme_tables`](fission180://docs/reference/edit_theme_tables.md): A theme table holds columns of the configuration table that change together (a finish: colour and roughness; a size class: width, height and screw): its rows are themes, and each configuration names the theme it uses instead of every value.
- [`export_configuration_table`](fission180://docs/reference/export_configuration_table.md): Write the configuration table to a spreadsheet (.xlsx, or .csv): a line per configuration, a column per aspect, theme tables spelled out, the unit of a size in its heading (length (mm)), formulas and sizes in another unit as text, the ID of each line last.
- [`import_configuration_table`](fission180://docs/reference/import_configuration_table.md): Read a spreadsheet (.xlsx, .csv) back into the configuration table: a column headed Configuration names the lines, the other headings are the table's columns as export_configuration_table writes them.
- [`add_configuration_series`](fission180://docs/reference/add_configuration_series.md): Many configurations in one call: a range of a size column (from, to, step, both ends in), a list of values of any column, and with several columns every combination of them (3 lengths x 2 materials: 6).
- [`check_configurations`](fission180://docs/reference/check_configurations.md): Build every configuration (or those named) aside, on a copy: the design is not touched and stays on the one it shows.
- [`repair_configuration_table`](fission180://docs/reference/repair_configuration_table.md): Put a damaged configuration table right (list_configurations answers configured: false and edit_configurations says it is damaged): every configuration, column and value that is whole is kept, the answer lists what is lost and what stands there instead.

## Import and export

- [`export`](fission180://docs/reference/export.md): Export the design's bodies to a file: format step (.step / .stp), stl or 3mf (for 3D printing).
- [`import_file`](fission180://docs/reference/import_file.md): Bring a file into the active design: STEP / IGES (one component with the file's structure, its bodies and colours), SAT (flat-faced bodies), STL / OBJ / 3MF / PLY / FBX / USD (a mesh body; unit: the file's unit; a 3MF, FBX or USD comes in at the unit it names), DXF or DWG (DWG with a free converter installed; its curves into a new sketch on sketch_plane XY | XZ | YZ, ready to extrude; a DXF that declares its unit keeps it, a unit-less one counts in unit, else in the design's unit), FCStd (another design's bodies as a component; configuration: which of its variants).
- [`print_part`](fission180://docs/reference/print_part.md): Fusion's 3D Print: the bodies as one mesh file for 3D printing.
- [`export_everything`](fission180://docs/reference/export_everything.md): Write the whole design in every open format at once (Fission 180's Export Everything): STEP (solids; a mesh body has none), STL, 3MF and OBJ of every shown body, a picture of the view (with the window) and a README saying what each file is, in folder (a full path; default: "<design>-export" beside the saved design file).
- [`decal`](fission180://docs/reference/decal.md): Stick a picture on a face (Fusion's Decal): a label, a logo.
- [`canvas`](fission180://docs/reference/canvas.md): Put a reference picture on a plane (Fusion's Canvas): a photo or drawing to sketch over.
- [`insert_svg`](fission180://docs/reference/insert_svg.md): Bring the curves of an SVG (or DXF) file into a sketch (Fusion's Insert SVG / Insert DXF), ready to extrude, emboss or cut: logos, outlines from a drawing program.
- [`derive`](fission180://docs/reference/derive.md): Fusion's Derive: copies of another design's bodies, sketches, construction planes, parameters or components that stay linked and update when that design is saved again (a part made from a master design).
- [`export_configurations`](fission180://docs/reference/export_configurations.md): Write configurations of the design to a file each, named <design>-<configuration>: all of them, or those named.
- [`my_library`](fission180://docs/reference/my_library.md): The person's own parts, kept for every design (a folder of theirs).
- [`import_partdown`](fission180://docs/reference/import_partdown.md): Bring a Partdown design into Fission 180 with its whole timeline: a component for each part, its sketches and features as steps, its parameters as user parameters, copies, mirror images and joints.

## Drawings

- [`create_drawing`](fission180://docs/reference/create_drawing.md): Make a 2D drawing of the design, kept in the design and updated with it.
- [`add_drawing_view`](fission180://docs/reference/add_drawing_view.md): Add a view.
- [`edit_drawing_view`](fission180://docs/reference/edit_drawing_view.md): Change a view as its dialog does: orientation (a base view; its projected views turn with it), style, tangent_edges, thread_edges, scale (its projected views follow; the title block's Scale follows the first base view), label (its text) and show_label, center_marks {holes, extrudes, cuts: true | false} (automated centre marks and lines that follow the design), storyboard (a base view's Representation: a storyboard's name, or Model for the design as it is), a section's depth_mode Full | Slice | Distance with depth and hatch, a broken view's gap, a breakout's depth / through_all or remove_breakout.
- [`modify_drawing`](fission180://docs/reference/modify_drawing.md): kind move: items (views, the parts list or bend table, text notes, balloons, symbols and dimensions' text) by [dx, dy] mm on the sheet, or one item to [x, y] (a view's middle; a note's place as at gave it); a view takes its dimensions, marks, balloons and the views projected from it along, a projected view slides along its line from its parent.
- [`edit_title_block`](fission180://docs/reference/edit_title_block.md): Type into the title block: values {field: text} with the fields Title, PartNumber, Description, Material, DrawnBy, Date, CheckedBy, ApprovedBy, Scale, Size, Sheet, Units, Revision.
- [`drawing_sheet`](fission180://docs/reference/drawing_sheet.md): A drawing's sheets: action add (a new empty sheet with the same size, standard and title block: at the end, or at index, called name; it numbers its title block 2 / 2...; with bodies it gets their automatic views, with dimensions true also their sizes: one call per part makes the workshop's sheets), rename (name), move (to index, 0 = first) or delete (the sheet and everything on it; the last sheet of a drawing stays: delete the drawing with modify_drawing) or settings (standard and / or sheet, the size of that one sheet; its views stay in place) or document_settings (of the whole drawing: text_height and line_width in mm on the paper, projection, precision, zeros, units, alternate_units; a dimension's own settings go first).
- [`add_drawing_dimension`](fission180://docs/reference/add_drawing_dimension.md): Dimension a drawing view.
- [`edit_drawing_dimension`](fission180://docs/reference/edit_drawing_dimension.md): Change dimensions' text as the Dimension dialog does: override (text instead of the value; "" gives the value back), prefix / suffix ("4x ", " THRU"), precision, tolerance none | symmetric | deviation | limits | fit with upper / lower (mm) or fit (ISO 286 "H7/g6", or one class "H7"), fit_member hole | shaft, fit_display class | class_and_tolerances | limits | fit, tol_precision, basic (boxed), reference (in parentheses), leading_zeros, trailing_zeros, show_units, alternate_units (else as the drawing's document_settings); at moves one dimension's text to [x, y] on the sheet; arrange (stack | align) spaces dimensions evenly from the first one, or puts them on its line.
- [`add_drawing_annotation`](fission180://docs/reference/add_drawing_annotation.md): Add to a drawing: kind text (lines at [x, y]), leader (view, pick: the edge its arrow is on, at: the text's place, text), hole_note (view, pick: a hole's or thread's circle; it writes size, depth or THRU, counterbore, thread and count itself), hole_table (a view looking into the holes: tag, X, Y, size of each; origin: the 0 corner, default bottom left), revision_table (revisions: [{description, by, date}] are added; one a sheet), configuration_table (a row for each configuration of the design), bend_note (a flat pattern view: along bends, default all), parts_list (with balloons; view: default the base view), bend_table (a flat pattern view), balloon (view, component: part number or body id), center_marks (on every circle) or sketch (your own shapes on the sheet, or in a view's own mm with view).
- [`add_drawing_geometry`](fission180://docs/reference/add_drawing_geometry.md): Construction lines on a view, as GEOMETRY's commands make them: center_mark (picks: circles / arcs; none: every circle without a mark), centerline (two parallel straight edges: a dash-dot line midway), center_mark_pattern (2+ holes of one pattern: a mark on each and the line or bolt circle through their centres) or edge_extension (two straight edges: thin lines to where they would meet, a point there that takes dimensions: a rounded corner's sharp corner).
- [`add_drawing_symbol`](fission180://docs/reference/add_drawing_symbol.md): A symbol on a view's edge (pick: {kind, near} in the view's own mm), placed at [x, y] on the sheet (default 12 mm out from the edge): surface_texture (texture basic | removal | no_removal, value "Ra 3.2", lay, all_around), feature_control_frame (GD&T: characteristic position, flatness, perpendicularity..., tolerance mm, diameter_zone, material M | L, datums ["A", "B"], second_row for a composite frame; without view and pick it stands alone), datum_identifier (letter, default the next free one), welding_symbol (weld, side arrow | other | both, weld_size, length, all_around, field, tail), or without pick revision_marker (at) and revision_cloud (at: its lower left corner, size), with revision, the letter (default the revision table's newest).
- [`edit_balloons`](fission180://docs/reference/edit_balloons.md): kind renumber: the balloon (its id or the number it shows) gets item number to; the row that had it takes the old one, the parts list sorts and every balloon of both rows shows its new number.
- [`get_drawing`](fission180://docs/reference/get_drawing.md): Describe drawings so you can check your work without a picture: each drawing's sheets (size, standard, units, title block) and on each: views (id, kind, orientation, scale, place and size on the sheet, label, style, what they show: bodies, flat pattern, storyboard; section line and depth, break, breakout, rotation), dimensions (type, value, the text written, what they measure), annotations (leaders, symbols, ordinates: kind and text), balloons (number, component), tables (rows), centre marks, centre lines.
- [`export_drawing`](fission180://docs/reference/export_drawing.md): Export a drawing: pdf (sheets all: every sheet in one PDF, or current: the given sheet; with or without the window), dxf (the sheet: frame, views on their own layers, dimensions, text; sheets all: one file per sheet, "name - Sheet 2.dxf"), dwg (each sheet's DXF turned into DWG by a converter on this computer: LibreDWG, the ODA File Converter or QCAD; without one it is refused: export dxf) or csv (a table as a spreadsheet file: table its id, default the parts list, else the bend table).

## View

- [`screenshot`](fission180://docs/reference/screenshot.md): Take a picture (PNG) of the design as Fission 180 shows it, to see what you built.
- [`show_workspace`](fission180://docs/reference/show_workspace.md): Show a workspace in the Fission 180 window so the person sees what you do: design (tab solid, surface, mesh, sheet_metal, plastic or utilities), simulation (tab setup or results; a study must exist: create_study), manufacture, animation, render, electronics (tab schematic, pcb, library or board_3d; a circuit must exist: electronics_design), drawing (the newest drawing, or drawing), view (only the visible bodies, full screen on black, for see-through XR glasses; it hides everything else, this chat too: only when the person asks) or flat_pattern (the open sheet metal body's flat pattern: flat_pattern makes one).
- [`set_view`](fission180://docs/reference/set_view.md): Turn the 3D view: orientation iso | home | front | back | top | bottom | left | right, fit (zoom so everything shows, default true), projection perspective | orthographic, or camera (a camera string get_view returned), or look_at: a face selector (the view looks straight at that face, Fusion's Look At).
- [`display_settings`](fission180://docs/reference/display_settings.md): How the 3D views look, remembered.
- [`get_view`](fission180://docs/reference/get_view.md): The 3D view's camera now (a string set_view takes back), its projection, and the saved named views of the design.
- [`named_view`](fission180://docs/reference/named_view.md): Named views kept in the design (Fusion's Named Views): action save (the current camera under name), go (turn the view to it), delete, list.
- [`show_hide`](fission180://docs/reference/show_hide.md): Show or hide bodies, components, sketches, construction geometry or drawings in the 3D view (they stay in the design).
- [`render`](fission180://docs/reference/render.md): Take a picture of the design and get the image itself (PNG), to look at what was built.

## Simulation

- [`preserve_region`](fission180://docs/reference/preserve_region.md): Material a shape_optimization study must leave as it is.
- [`create_optimized_body`](fission180://docs/reference/create_optimized_body.md): Put the shape a solved shape_optimization study found into the design.
- [`create_study`](fission180://docs/reference/create_study.md): Make a simulation study.
- [`add_constraint`](fission180://docs/reference/add_constraint.md): Hold part of the model in a study (Fusion's structural constraints).
- [`add_load`](fission180://docs/reference/add_load.md): Push on part of the model in a study (Fusion's structural loads).
- [`drop_test`](fission180://docs/reference/drop_test.md): Set an event study up as a fall from height (mm) onto a floor, one undo step; a new study of every body when there is none and none is named.
- [`local_mesh_control`](fission180://docs/reference/local_mesh_control.md): Make the mesh finer (smaller elements, size in mm) on picked faces, edges or whole bodies of a study, blending back into the study's element size: where the stress matters (a hole, a fillet in a corner).
- [`set_study_material`](fission180://docs/reference/set_study_material.md): Choose the material a body is made of in one study only (Fusion's Study Materials; the design keeps its own): material is a key of the material library (steel, stainless, iron, aluminium, aluminium_6061, copper, titanium, abs, pla, pet, nylon, polycarbonate, acetal, acrylic, polypropylene, ptfe, peek, wood, glass) or same_as_model to go back to the body's physical material.
- [`study_settings`](fission180://docs/reference/study_settings.md): Read or change a study's settings; with none given it answers them all.
- [`load_case`](fission180://docs/reference/load_case.md): Fusion's load cases: one study can hold several sets of constraints and loads (load cases) that share its bodies, materials, contacts and mesh; solve_study solves every one, study_results answers one at a time.
- [`precheck_study`](fission180://docs/reference/precheck_study.md): Check a study before solving it, like Fusion's Pre-check traffic light: ready (green), caution (yellow: it solves, but read the warnings) or cannot solve (red: what to fix), with every message as a sentence: missing constraints or loads, materials without the values a stress study needs, constraints or loads whose faces are gone, bodies that would fly away, bodies that overlap.
- [`solve_study`](fission180://docs/reference/solve_study.md): Solve a study on this computer (Gmsh meshes it, CalculiX solves it; Fusion solves in Autodesk's cloud): 2 to 20 s for a simple part at the default mesh, minutes for a fine mesh, adaptive refinement or a part of thousands of faces (study_mesh first tells the node count: about 1 s per 10,000 nodes); Fission 180 waits until it is done (timeout, seconds: then it gives up) and says how long it took.
- [`solve_configurations`](fission180://docs/reference/solve_configurations.md): Which size is strong enough: solve a study for every configuration of the design and compare them.
- [`study_results`](fission180://docs/reference/study_results.md): The results of a study's last solve as numbers: the minimum and maximum of every result (safety factor, von Mises, 1st / 3rd principal and the stress components in MPa, displacement in mm, strain) with where they are [x, y, z] mm, per body (material, largest stress and displacement, lowest safety factor), the reaction force at every constraint (N), the mesh, and the verdict in a sentence (lowest safety factor against target: "lowest safety factor 1.4 at (x, y, z) on Body1: below 2"; below 1 the part would bend for good), Solver Data (mesh quality, how long the solve took) and, after adaptive refinement, the Convergence Plot's numbers.
- [`delete_study`](fission180://docs/reference/delete_study.md): Delete a study with its constraints, loads, mesh controls and results (one undo step).
- [`study_probe`](fission180://docs/reference/study_probe.md): Read a solved study's results where you choose, as numbers (what Surface and Point Probes and a Slice Plane show a person): points [[x, y, z], ...] mm on or inside the part (each point's values, interpolated in its element, and how far it moves); on: picks (faces, edges, corners, whole bodies, like add_constraint's) with each one's minimum, maximum (with where) and mean; section: a plane through the part with the minimum and maximum on the cut.
- [`study_report`](fission180://docs/reference/study_report.md): Write a solved study's report as one HTML file (Fusion's Report): the design, the study's materials, constraints, loads, contacts and mesh, every result's minimum and maximum with where, per body, the reaction forces and the verdict against the safety factor target (target, default 3; upper, default 6: above it the part is stronger than needed).
- [`study_mesh`](fission180://docs/reference/study_mesh.md): Make a study's mesh now, without solving (Fusion's Generate Mesh): its nodes, elements, smallest and largest element edge (mm), worst aspect ratio and how long it took; no constraint or load needed.
- [`study_setup`](fission180://docs/reference/study_setup.md): Read a study's whole setup (Fusion's Load Case Attributes, Contact Manager and DOF View): every constraint, load and mesh control (id, kind, values, what it is on, status ok / suppressed / lost its faces), each body's study material, gravity, the bonded contacts (bodies closer than the contact tolerance are glued; quasi_static, event: every two bodies and how they meet, with the friction), bodies that overlap or touch only along an edge or at a corner, how each piece could still move (free_motions: empty when everything is held), and the last mesh.
- [`edit_study_item`](fission180://docs/reference/edit_study_item.md): Change a constraint, load or local mesh control of a study (what its browser row's Edit, Suppress and Delete do), one undo step.
- [`show_study_results`](fission180://docs/reference/show_study_results.md): Show a solved study's results in the window as the RESULTS tab does, so the person (and render / screenshot) sees them; the part is fitted when this opens them.
- [`generative_study`](fission180://docs/reference/generative_study.md): Make a generative study, or change one (study): parts found between the bodies to keep, drawn first as separate bodies (a boss round each bolt).
- [`generate_outcomes`](fission180://docs/reference/generate_outcomes.md): Work out the outcomes of a generative study on this computer: one for each way of making, objective and material.
- [`list_outcomes`](fission180://docs/reference/list_outcomes.md): The outcomes of a generative study: mass, safety factor, largest movement and stress of its Static Stress check, how well it can be made, whether it meets today's limits, and the recommended one with the reason.
- [`make_outcome`](fission180://docs/reference/make_outcome.md): Put an outcome into the design.

## Manufacture

- [`cam_setup`](fission180://docs/reference/cam_setup.md): Make a manufacturing setup (Fusion's New Setup): how the part sits on the milling machine and what stock it is cut from.
- [`cam_operation`](fission180://docs/reference/cam_operation.md): Add a milling or drilling operation to a setup and make its toolpath.
- [`cam_edit`](fission180://docs/reference/cam_edit.md): Change a setup or an operation (what a double-click on its browser row opens).
- [`cam_delete`](fission180://docs/reference/cam_delete.md): Delete an operation, or a setup with all its operations (one undo step).
- [`cam_generate`](fission180://docs/reference/cam_generate.md): Make the toolpaths that are missing or out of date (Fusion's Generate): after the design, a setup or an operation changed, cam_setups shows them as "stale" (needs regenerating).
- [`cam_simulate`](fission180://docs/reference/cam_simulate.md): Play a setup's toolpaths against its stock and answer the numbers (Fusion's Simulate without the pictures): machining time (s), cutting and rapid distances (mm), the stock's volume and the volume removed (mm3, within a few percent: a grid of columns), collisions (rapid moves into material: operation, G-code line, place in setup coordinates, depth mm), holder_collisions (the shoulder above the flutes, the shaft or the holder in material during any move: part, operation, G-code line, place, depth; the holder only when the tool has a holder diameter), and the stock compared with the model: gouges (the tool cut into the part: area, deepest, where, the operation) and stock_left_on_model (most and mean left above the part: a finishing pass needed?).
- [`cam_post`](fission180://docs/reference/cam_post.md): Write a setup's toolpaths as a G-code program for a controller (Fusion's Post Process) and check it.
- [`cam_setups`](fission180://docs/reference/cam_setups.md): Read the MANUFACTURE browser: every setup (id, name, stock and model boxes in its own coordinates, where its origin is in the design, warnings) with its operations in machining order: id, name, kind, tool, state (valid | stale: needs regenerating | empty: no toolpath yet | error | suppressed), the reason of an error, and the toolpath's numbers (cut_length, rapid_length mm, time_s, min_cut_z, bounds).
- [`cam_tools`](fission180://docs/reference/cam_tools.md): Read the Tool Library.
- [`cam_setup_sheet`](fission180://docs/reference/cam_setup_sheet.md): Write a setup's Setup Sheet (Fusion's): one HTML page for the person at the machine with the program, the work coordinate system and its origin, the stock and model sizes, every tool (number, type, diameter, flute length, flutes) and every operation in machining order (strategy, tool, spindle speed, feeds, stepdown, stepover, lowest Z, cutting length and time).
- [`cam_tool_library`](fission180://docs/reference/cam_tool_library.md): Change the Tool Library (Fusion's Tool Library dialog).

## Animation

- [`anim_storyboard`](fission180://docs/reference/anim_storyboard.md): Make or manage a storyboard, one animation of the design (Fusion's storyboard tabs under the ANIMATION TIMELINE).
- [`anim_transform`](fission180://docs/reference/anim_transform.md): Move and / or turn components in a storyboard (Fusion's Transform Components, by numbers), in design coordinates: first the turn of angle degrees about axis through pivot (default: the middle of the components), then the move [x, y, z] mm.
- [`anim_explode`](fission180://docs/reference/anim_explode.md): Fusion's Auto Explode: the components move apart, away from the largest one, which stays.
- [`anim_manual_explode`](fission180://docs/reference/anim_manual_explode.md): Fusion's Manual Explode: each picked component moves `distance` mm (times scale) along its axis.
- [`anim_show_hide`](fission180://docs/reference/anim_show_hide.md): Show or hide components from a moment of a storyboard on (Fusion's Show/Hide: the light-bulb action on the timeline).
- [`anim_restore_home`](fission180://docs/reference/anim_restore_home.md): Send components back to where the design has them (Fusion's Restore Home): an action that undoes what the storyboard did to them up to the playhead.
- [`anim_callout`](fission180://docs/reference/anim_callout.md): Pin a text to a point of the animation (Fusion's Create Callout): shown from `at` seconds on.
- [`anim_storyboards`](fission180://docs/reference/anim_storyboards.md): Read the animations.
- [`anim_publish_video`](fission180://docs/reference/anim_publish_video.md): Render storyboards to a video file, frame by frame from the 3D view (Fusion's Publish Video).
- [`anim_view`](fission180://docs/reference/anim_view.md): Record a camera move on a storyboard (what Fusion's View records while a person orbits and zooms): the camera ends at `at` looking from view (iso: Fusion's Home, from the front, right and top) or from direction [x, y, z] (up: the screen's up), turning, panning and zooming smoothly from where it was.
- [`anim_action`](fission180://docs/reference/anim_action.md): Change actions already on a storyboard, as the ANIMATION TIMELINE does with its bars: start / end / duration (seconds; Edit Start/End: one action; duration moves the end), shift (seconds, a drag: every action named moves, its length kept, never before 0), delete true, or copy_to (seconds: Copy and Paste: the actions again, the first starting there; reversed true: backwards, so an explode is put together again; onto: another component does what the copied one did).

## Render

- [`scene_settings`](fission180://docs/reference/scene_settings.md): Read or change what is around the design in its photo-like pictures (render_picture), saved in the design: environment (the light: studio softboxes, even white, strips of light tubes, dark studio, sunny day, overcast, evening sun; picture: the design's own, given with picture: a .hdr, .exr, panorama or photo, which is kept in the design), rotation (degrees the light is turned about the vertical, counter-clockwise from above), brightness (percent), background (color: one color; environment: the surroundings are seen), color, ground (the design stands on a floor that shows its shadow), reflections (the floor mirrors it), relief (the patterns of wood, knurl, carbon, leather.
- [`render_lamp`](fission180://docs/reference/render_lamp.md): Lamps placed in the scene of the design's photo-like pictures, besides scene_settings' environment (turn that down with its brightness, or use environment dark, to see them well).
- [`render_picture`](fission180://docs/reference/render_picture.md): Make a photo-like picture of the visible bodies with their appearances (path-traced on the person's computer: light, shadow, glass, metal) and save it as a PNG or JPEG file: for showing a design, not for checking it (render is quick and exact for that).
- [`canvas_render`](fission180://docs/reference/canvas_render.md): The photo-like picture in the window's 3D view itself, finer from second to second, as the person sees it: for trying light, colors and views together.
- [`render_turntable`](fission180://docs/reference/render_turntable.md): The design turning once round, as photo-like pictures: kind pictures (count of them, default 36, frame_00001.png.

## Electronics

- [`electronics_design`](fission180://docs/reference/electronics_design.md): Start an electronics design (a schematic and its board, always linked) in the open design, or open a KiCad project or an EAGLE design as one.
- [`electronics_info`](fission180://docs/reference/electronics_info.md): Read an electronics design: its parts, nets, sheets, the board's size and layers, what is not connected or routed yet.
- [`electronics_library`](fission180://docs/reference/electronics_library.md): Find and make electronic parts.
- [`electronics_part`](fission180://docs/reference/electronics_part.md): Change the electronic parts of a design's own, by a list of operations: one undo step, all or none.
- [`electronics_library_files`](fission180://docs/reference/electronics_library_files.md): Library files of KiCad and EAGLE.
- [`electronics_schematic`](fission180://docs/reference/electronics_schematic.md): Draw or change the schematic: ops is a list, done in order as one undo step; when one cannot be done nothing is changed.
- [`electronics_board`](fission180://docs/reference/electronics_board.md): Make or change the board: ops is a list, done in order as one undo step; when one cannot be done nothing is changed.
- [`electronics_check`](fission180://docs/reference/electronics_check.md): Check an electronics design: erc (the schematic: open pins, inputs nothing drives, outputs on each other, supplies nobody feeds), drc (the board: clearances, widths, holes, edges, silkscreen, parts on each other, what is not routed).
- [`electronics_simulate`](fission180://docs/reference/electronics_simulate.md): Calculate what the drawn circuit does (SPICE), before a board is made: voltages of all nets against GND and the parts' currents.
- [`electronics_picture`](fission180://docs/reference/electronics_picture.md): A picture of the schematic or the board, to see your own work: after every arrange and before every export.
- [`electronics_to_design`](fission180://docs/reference/electronics_to_design.md): Put the board with its parts into the 3D design as a component (outline, holes, thickness, a 3D model for each part), to measure it, joint it and build its case round it: then move_copy, joint, shell and the other tools take it like any component.
- [`electronics_export`](fission180://docs/reference/electronics_export.md): Write an electronics design's files into a folder: gerber (the copper, mask, silkscreen and outline layers with the drill files: what a board maker needs; zip true packs them into the one file most makers take), bom (the parts list, CSV), positions (where a machine puts the parts, CSV), drawing (both sides in real size, PDF, to print and lay the parts on), kicad (the whole project as KiCad files).

## Rebuild with a timeline

- [`start_rebuild`](fission180://docs/reference/start_rebuild.md): Start rebuilding a part that has no timeline as real, editable timeline steps (Auto Timeline): an imported STEP body, any solid body, or a mesh body (made into a solid first; an open or broken mesh, or one of more than 10,000 triangles whose faces cannot be fitted, is refused; for a mesh ask the person first: a solid without a timeline is one convert_mesh call).
- [`describe_reference`](fission180://docs/reference/describe_reference.md): What the reference of a rebuild is made of, read by Fission 180 from its faces: summary (volume, area, size, counts, the kinds of faces), base (the base shape: an extrude with its plane, profile and distance, a revolve, a box...), features (holes, counterbores, pockets, bosses, slots, fillets, chamfers, patterns, each with its numbers), plan (tool calls in Fusion's order: base, cuts and bosses, holes, patterns, chamfers, fillets last; send each step's args as they are, adjusting ids the answers give), unrecognized (faces it could not read, why), confidence (0..1) and notes.
- [`compare_to_reference`](fission180://docs/reference/compare_to_reference.md): How far the rebuilt body is from the reference, to call after every feature: match (common volume / union volume; 1 is identical), volume (reference, rebuilt, common, missing, extra in mm3), missing (material of the original the rebuild lacks) and extra (material the rebuild has and the original does not: a hole not cut yet is extra material shaped like a cylinder), each region with its volume, centre, box, kind, what it looks like ('a round hole about 6 mm across, 10 deep', 'a rounded edge, radius about 2', 'a block 10 x 5 x 3') and, when Fission 180 is sure, fix: the tool call that makes it (a Single Hole, a fillet of exactly those edges); groups (equal regions together, with one fix for all of them); faces (how many of the original's faces the rebuild matches by geometry, and the unmatched ones of each side with a description and a selector); deviation (how far the surfaces are apart, max and mean, mm); size_notes; done (match >= 0.999, every face of the original matched and none of the rebuild left over); and verdict: what to do next, in words.
- [`finish_rebuild`](fission180://docs/reference/finish_rebuild.md): Finish a rebuild: the rebuilt body takes the original's name (unless it was given one of its own meanwhile), component and place, with its timeline; the original (the featureless body or the mesh body) is deleted, or kept hidden as '<name> (original)' with keep_original: true; the reference is removed (keep_reference: true keeps it, hidden).

## Shared rules

<a id="help-overview"></a>

### overview

Fission 180 is a parametric CAD program (built on FreeCAD) that works like Autodesk Fusion. These tools build and change the design open in Fission 180 step by step in its timeline, with the same code as Fission 180's own dialogs; every change is one undo step (show_hide and activate are none). All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units). Faces and edges are picked with selectors that describe their geometry (get_help topic selectors), never by internal names. Steps, sketches, bodies and components are named by the ids the tools report and get_design / get_timeline list (for example 'Sketch1', 'Extrude2'). A body is named by any step in it (the step that made it, usually). Errors come back as plain sentences: read them, fix the arguments and try again; a size that does not fit (a fillet radius, a shell thickness, a draft angle...) is refused with the largest value that does, never built smaller in its place. Read-only tools (inspect_design, query_geometry, check_design, render, diff_design, get_design, get_timeline, get_step, measure, physical_properties...) never change anything. Before a job of more than one step, plan_approach gives the route, the questions to ask and the cost (get_help topic approach).

<a id="help-approach"></a>

### approach

Before you build (any job bigger than one step): 1. Call plan_approach with the person's words and the body, mesh or drawing it is about: it reads the design and answers the route (the tools in order, the cheapest that does the job), the questions to ask first and what is slow. 2. Ask its open questions in one message, with their defaults (ask_person shows them as a form where the AI app can; otherwise ask in your reply), and wait. Never ask what you can measure or read (sizes, units, what the design has: inspect_design, measure). 3. Before a step that takes minutes (a big study, a big mesh), say how long it will take. Then build: run_steps takes the steps you already know in one call (one undo step; it says which one failed). Pick the cheapest tool that does the job: a mesh becomes a solid with convert_mesh in one call (never copy it facet by facet into sketches); repeated features are drawn in one sketch and made in one call, or made once and patterned; holes with hole, threads with thread, screws with insert_hardware; change what exists with edit_step or set_model_parameter instead of building it again; name the key sizes with set_parameter. On big parts each check takes seconds: read the numbers an answer gives first.

<a id="help-workspaces"></a>

### workspaces

Workspaces, as in Fusion: DESIGN (the SOLID, SURFACE, MESH, SHEET METAL, PLASTIC and UTILITIES tabs), SIMULATION (stress, vibration, buckling and heat: create_study, add_constraint, add_load, solve_study), MANUFACTURE (milling: cam_setup, cam_operation, cam_post), ANIMATION (anim_storyboard, anim_explode, anim_publish_video), ELECTRONICS (electronics_design), GENERATIVE DESIGN (generative_study) and DRAWING (create_drawing, add_drawing_view, export_drawing). Every tool works from any workspace: never switch first. show_workspace shows one to the person; inspect_design says which is shown. To find a tool: list_tools with goal in plain words ("round the edges", "make it hollow", "turn a mesh into a solid") or with workspace; get_help topic tools lists them all.

<a id="help-selectors"></a>

### selectors

A selector picks edges or faces by their geometry, the way a person would click them (never by names like "Edge7"). It is an object; every filter is optional, they combine with AND and apply in this order:

  type: for edges line, circle, ellipse or bspline; for faces plane, cylinder, cone, sphere, torus, bspline or extrusion (the side of an extruded spline or ellipse).

  normal: [x, y, z] (faces only) flat faces whose outward normal points this way.

  parallel: [x, y, z] straight edges parallel to this direction (either sense).

  along: [x, y, z] (faces only) faces running along this direction: the side walls of a part extruded that way (flat, round or free-form).

  radius: a number (mm): circles, cylinders and spheres with this radius.

  on_faces: a face selector (edges only): the edges that bound the faces it picks.

  not_on_faces: a face selector (edges only): the edges that do NOT bound those faces.

  at: {"axis": "x" | "y" | "z", "value": "max" | "min" | a number in mm}, or a list of them: keeps the elements whose centre lies at the extreme (or at that coordinate) along the axis, among those the filters above kept; a list applies each condition in turn.

  loop: "outer" or "inner" (edges, with on_faces): only the outside outline of those faces, or only the edges round the openings in them (a box's inner rim).

  near: [x, y, z]: the one nearest to this point, among those the filters above kept (with count: that many).

  all: true: every edge or face (combine with nothing else except count).

  count: a whole number: the pick must contain exactly this many, or the tool fails instead of changing the wrong geometry. Always give it.

  any_of: [selector, ...]: the union of several selectors (each may have its own count).

  body: the id of the body the selector was made for (query_geometry's refs carry it): a tool that works on another body (the active one) refuses it instead of changing that body; activate this body first.

Examples: the 4 top edges of a box {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}; the top face {"normal": [0, 0, 1], "count": 1}; one specific edge {"type": "line", "parallel": [0, 1, 0], "at": [{"axis": "x", "value": 5}, {"axis": "z", "value": 5}], "count": 1}.

Selectors look at the current body as it is now; call get_design first to see its size.

Degenerated edges (a point kept as an edge where a revolved curve meets its axis, a sphere's pole, a cone's tip; no length) are never picked, not even by all. An edge whose curve FreeCAD cannot name gets its type from points along it (straight: line).

<a id="help-picks"></a>

### picks

A pick is one of {"plane": "XY"|"XZ"|"YZ"}, {"axis": "X"|"Y"|"Z"}, {"origin": true}, {"face": face selector}, {"edge": edge selector}, {"vertex": [x, y, z]} (a corner of the part), {"construct": id} (a construction plane, axis or point made earlier) or {"sketch": id} with "curve": i (get_sketch's index) or "at": [x, y] (the corner, end or point there, else the curve through it), neither for its one curve. Face and edge selectors must pick exactly one element of the current body.

<a id="help-body_picks"></a>

### body_picks

A body pick is "XY" | "XZ" | "YZ" (an origin plane), "X" | "Y" | "Z" (an origin axis), {"face": selector, "of": step id}, {"edge": selector, "of": step id}, {"vertex": {"at": ...}, "of": step id} (a corner: the vertex selector takes only "at" conditions) or {"body": step id} (a whole body). "of" names a step whose body the selector looks at; left out, the body you are working on.

<a id="help-sketches"></a>

### sketches

Sketch planes are the origin planes, as in Fusion: XY (Top: plus is +Z, sketch x/y are X/Y), XZ (Front: plus is +Y, away from someone looking at the front, sketch x/y are X/Z) and YZ (Right: plus is +X, sketch x/y are Y/Z). offset moves the sketch that way, and a positive extrude distance, box / cylinder / coil height, gear thickness, rib One Side or plane offset goes that way too (get_sketch's extrudes_toward tells). On XZ get_sketch's own_normal (-Y) is the normal the sketch is saved with: cuts and splits with a plane and a boss's sides use that one, as their dialogs do; holes drill into the part. Instead of a plane: face, a selector of exactly one flat face of the part; x/y are then the ones Fission 180 gives that face. Sketch on the face when the sketch must follow it (holes in a top face whose height may change); a plane with an offset gives plain coordinates and stays where it is.

<a id="help-geometry"></a>

### geometry

Each geometry item is an object with exactly one of: rect [x0, y0, x1, y1] (two opposite corners), center_rect [cx, cy, width, height], circle [cx, cy, radius], polyline [[x, y], ...] (at least 3 corners, always closed), polygon {center: [x, y], radius, sides, rotation} (its corners on that radius; degrees), slot [x1, y1, x2, y2, width] (the two points are the middles of its round ends), line [x0, y0, x1, y1] (one open line: it makes no area). Optional name: dimensions <name>.width, .height, .x, .y (rectangles) or <name>.diameter, .x, .y (circles). Shapes inside each other make separate areas (a circle in a rectangle: a ring and a disc); extrude and revolve without regions use the outer areas, with the shapes inside them as holes. A number may be a parameter or formula as a text (center_rect [0, 0, "box_l", "box_w"]): the dimensions of rect, center_rect, circle and slot then follow it. Also: ellipse [cx, cy, major, minor] (major radius along x, the larger), spline_loop [[x, y], ...] (a closed smooth curve through at least 3 points), segments [{line: [x0, y0, x1, y1]} | {arc: [cx, cy, r, a0, a1]} | {spline: [[x, y], ...], tangents: [[tx, ty], [tx, ty]]}, ...] (a closed chain of lines, arcs counter-clockwise from a0 to a1 degrees, and open splines; each piece starts where the one before ends).

<a id="help-curves"></a>

### curves

Curves (paths, rails, rib curves) are given as "<sketch id>" (every curve of that sketch), {"sketch": id, "at": [x, y]} (the curve through that sketch point and the curves joined smoothly to it, like Fusion's chain selection; "chain": false for that curve alone; "at" may also be a list of points; [x, y, z] picks one of the sketch's 3D curves, sketch_in_space) or {"edge": edge selector} (edges of the part as it is now).

<a id="help-steps"></a>

### steps

Steps, sketches, bodies and components are named by the ids the tools report and get_design / get_timeline list (for example 'Sketch1', 'Extrude2'). A body is named by any step in it (the step that made it, usually).

<a id="help-assemblies"></a>

### assemblies

Assemblies. All numbers are design coordinates (mm, degrees), also inside a component that stands elsewhere. 1. Every part that moves is a component of its own: new_component, then its sketch and steps (it is the active one), or operation new_component; components_from_bodies for bodies that are there. 2. ground the part that stays still. 3. as_built_joint where the parts stand in place already, joint to bring two together (faces against each other; flip turns the first over); limits as {angle: {min, max, rest}, slide: {...}}, a number or a parameter's name. edit_joint changes limits, offset, angle or flip later. A joint that cannot hold says which joints it fights with. 4. motion_link ties two joints (gears: the teeth the other way round, reversed; a rack: pi x module x teeth a turn; a screw: its pitch). 5. drive_joint moves it and answers what else moved; with interference, or motion_study with interference, what touches on the way. get_design lists each joint with its limits and where it stands. Gears: centres half the sum of the teeth x module apart; rotation turns one so that a tooth faces a gap (180 / teeth when both have a tooth on the line between them), offset puts it along its axis. A drawing: drawing_sheet with bodies (one part to a sheet) and dimensions, and one of the whole with a parts list.

<a id="help-expressions"></a>

### expressions

A length, angle or count given as a parameter's name or a formula follows it ("distance": "width / 2"). Value fields can follow a parameter: expressions {field: formula} (for example {"distance": "width / 2"}) keeps the field driven by that formula. User parameters are made with set_parameter; formulas use their names with + - * / ( ) and mm / deg units.

<a id="help-workflow"></a>

### workflow

0. A job of more than one step: plan_approach first, then ask its questions in one message. 1. inspect_design (or get_design, list_designs / new_design / open_design) to see what is there. 2. Build: create_sketch on a plane, then extrude / revolve / sweep / loft; primitive, coil, pipe, gear make solids directly; hole, thread, fillet, chamfer, shell, draft change the solid. 3. After every change check the numbers it answers (volumes, bounding boxes); diff_design since last_change says exactly what it did; query_geometry lists the faces / edges a selector picks (with a stable ref for each) before you fillet or chamfer them; check_design says whether the design is sound; render returns a picture (highlight shows what a selector picks). Trust the numbers first, the picture second. Every body and sketch you make must get a descriptive name (rename, right after the step that made it: "Base plate", "Bracket arm", "Hole sketch"): this is mandatory, and the next change is refused until they are named. 4. Name things with set_parameter and expressions so the design stays easy to change; edit_step and set_model_parameter change what exists; get_timeline shows the history and roll_timeline / suppress_step / move_step / delete_step change it. 5. undo takes back the last change. 6. save / save_as / export / export_drawing write files.

<a id="help-checking"></a>

### checking

Check your work with numbers before trusting a picture. inspect_design: every body (valid?, volume, area, bounding box, centre of mass, faces / edges / corners), every step (state, error message, values), parameters, components, joints, the selection; it answers a snapshot id. diff_design since that id, since last_change or since a step id: what changed (bodies, steps, parameters). query_geometry: the faces / edges / corners a selector picks with their facts (type, area / length, normal, axis, radius, centre) and a ref, a selector that picks exactly that element: give it to fillet / chamfer / shell / draft, or pick ({"face": ref}) to measure / create_sketch. check_design: invalid or open solids, bodies in several pieces, failed steps, overlapping bodies. measure: the distance / angle between two picks, or the size of one. render: a PNG picture (iso, front, top... or a direction), highlight marks faces / edges in orange; it works without the window too (renderer software).

<a id="help-docs"></a>

### docs

Fission 180's documentation for AI models is searchable: docs_search finds the sections that match a few words (with a snippet and a path#anchor), docs_read reads a document or one section, examples_search finds tested recipes and golden models by words, tool, op or tag. Start with handbook.md (how Fission 180 works, Fusion's ideas mapped to it, coordinates, undo, checking, recovering from failures), selectors.md (the selector cookbook) and recipes/index.md (step-by-step parts); reference/<tool>.md has every argument of a tool with a real example; user/ has Fission 180's documentation for people. Over MCP the same documents are resources fission180://docs/<path>, and fission180://handbook is all of them in one file.

<a id="help-code"></a>

### code

# The Code step's language



- It looks like Python and is a small language of its own: variables, + - * / // % **, comparisons, if, for, while, def with return, lists, dicts, comprehensions and f"{x:.2f}". No import, no classes, no files.

- Lengths are in mm unless the program says units("in"); angles are in degrees, in sin and cos too. Sizes of round things are diameters.

- a + b joins, a - b cuts, a & b keeps what both have. A shape never changes: part.move(z=5) gives a new one, so write part = part.move(z=5).

- The program ends with make(part): one solid in one piece (a program that only cuts or joins may make several).



## The program

- `param(name, value, unit="", min=None, max=None, choices=None, note="")`: A value that can be changed without touching the code: param("width", 60, "mm"). Units: mm, cm, m, in, ft, deg; leave the unit out for a count. True or False gives a tick box, a text a text box

- `units(name)`: The unit of every bare number below it: "mm" (also without this line), "cm", "m", "in" or "ft"

- `make(shape)`: This is the part. Used more than once, the pieces are joined

- `print(...)`: Shows values below the code, to look for a mistake

- `stop(why)`: Ends the program with this message as its error



## The design (as it is just before this step)

- `body(name)`: A body of the design, where it stands: body("Lid").size(), or cut it, join it. When it changes, the program runs again

- `sketch(name, flat=False)`: The area a sketch encloses, where it was drawn: .extrude goes along its normal. flat: laid on z = 0, in the sketch's own x and y. A sketch of one open line is a path



## Solids

- `box(width, depth, height)`: A block along x, y and z: centred on the z axis, standing on z = 0

- `cylinder(diameter, height)`: A round bar on the z axis, standing on z = 0

- `cone(bottom, top, height)`: Like a cylinder, with a diameter at the bottom and one at the top (0: a point)

- `sphere(diameter)`: A ball round (0, 0, 0)

- `torus(diameter, thickness)`: A ring round (0, 0, 0), lying flat: diameter of its middle line, thickness of the ring



## Threads, screws, nuts, gears, snaps

- `thread(size, length, inside=False, room=0, left=False)`: A threaded rod on z = 0, real threads. Sizes: "M6", "M6x0.75", "1/4-20". inside=True: what is cut away for a tapped hole. room: play for printing (0.1 on both parts)

- `screw_hole(size, depth, head="", fit="normal")`: To cut away: a screw's way through, z = 0 up to the depth, its head sunk in at the top. Heads: "flat", "socket", "button", "hex", "pan", "low", "cheese", "flange", or none. fit: "close", "normal", "loose"

- `nut_pocket(size, depth=None, room=None)`: To cut away: a hexagon nut's place on z = 0, a corner on the x axis. depth: the nut's height; room: 0.1 mm

- `gear(teeth, module, inside=False, room=0, angle=20)`: The outline of a gear, flat: .extrude(8), or .extrude(8, twist=15) for slanted teeth. module: the size of a tooth, in mm always; the diameter is teeth x module. inside=True: what is cut out of a ring for teeth inside. room: how much thinner each tooth is

- `snap(length, width, thick=None, catch=None, inside=False, room=None)`: A springy arm on z = 0, behind x = 0, its hook at the top along x. thick: a sixth of the length; catch, how far the hook reaches: half of thick. inside=True: the pocket it snaps into, room (0.1 mm) wider



## Flat shapes (they lie on z = 0)

- `rectangle(width, depth, round=0)`: Centred; round: radius of its corners

- `circle(diameter)`: Centred

- `ellipse(width, depth)`: Centred

- `slot(length, width)`: A strip along x with round ends, centred; length over all

- `regular_polygon(sides, diameter, flats=False)`: All sides alike, centred, a corner on the x axis. diameter: over the corners, or with flats=True from side to side (6 sides: a wrench size)

- `polygon(points, round=0, smooth=False)`: The outline through these points [(x, y), ...], closed by itself. round: radius of its corners; smooth: a curve through the points

- `text(words, size=10, font="plain", bold=False)`: Letters, size: height of a capital, from (0, 0) to the right. Fonts: "plain", "tech"

- `.offset(distance, round=False)`: Bigger all round (+) or smaller (-). round: arcs at corners



## Paths

- `line(points, round=0, smooth=False)`: A path through points (x, y) or (x, y, z). round: radius of its corners. It closes when the last point is the first one

- `arc(through, to)`: Only between the points of line and polygon: an arc from the point before, through one point, to another

- `helix(diameter, pitch, height, top=None, left=False)`: A coil's path, from (diameter / 2, 0, 0) up. top: its diameter at the top end

- `.thicken(width)`: A flat strip of this width along a flat path, with round ends



## From flat to solid

- `loft(shapes, straight=False)`: A solid through flat shapes at different heights (move them up first). straight: with flat sides between them

- `.extrude(height, taper=0, twist=0, both=False)` (of a flat): Pulls it straight up (a negative height: down). taper: the sides lean out (+) or in (-); twist: turned that much on the way up; both: half up, half down

- `.revolve(angle=360)` (of a flat): Turned round the z axis like on a lathe. In the flat shape x is the distance from the axis, y the height

- `.sweep(path)` (of a flat): Pushed along a path, stood across its start by itself: (0, 0) on the path, y up, x to the right seen along it. On a helix x points away from the axis and y along it (keep it lower than the pitch). On a path that starts straight up x and y stay x and y



## Join and cut

- `union(shapes)`: One shape of all in the list; the same as a + b + c

- `intersection(shapes)`: Only what all of them have in common; the same as a & b



## Place and repeat

- `.move(x=0, y=0, z=0)`: Moved that far

- `.turn(angle, axis="z", about=(0, 0, 0))`: Turned round an axis through a point (right-handed: +90 about z takes x to y)

- `.mirror(axis, at=0)`: Its mirror image: "x" swaps left and right. The shape itself is not kept: shape + shape.mirror("x")

- `.scale(x, y=None, z=None)`: Bigger or smaller from (0, 0, 0); one number for all three directions

- `.repeat(count, x=0, y=0, z=0)` (of a solid or flat): In a row: count of them with the first, each that far from the one before

- `.repeat_round(count, angle=360, axis="z", about=(0, 0, 0))` (of a solid or flat): In a circle: count of them with the first, spread over the angle



## Edges and walls

- `.fillet(radius, edges="all", near=None)`: Rounds edges

- `.chamfer(size, edges="all", near=None)`: Cuts edges off at 45 degrees

- `.shell(wall, open="", near=None)`: Hollow, with walls inside the shape. open: the faces to leave out ("top"); none: closed all round



## Measure

- `.size()`: How big it is

- `.low()`: The lowest x, y and z it reaches

- `.high()`: The highest x, y and z it reaches

- `.center()`: The middle between low and high

- `.volume()` (of a solid)

- `.area()` (of a solid or flat): Of a solid: all its faces

- `.length()` (of a path)



## Which edges, which faces

- `all`: every edge

- `top, bottom, left, right, front, back`: wholly on that side of the shape (front: the lowest y)

- `upright, level`: straight up; or all at one height

- `along x (y, z)`: straight, in that direction

- `straight, round, curved`: lines; circles and their arcs (a face: a cylinder); all that is not straight

- `outside, inside`: edges that stick out; edges in a corner between two walls

- `z=10, x>5, y<0`: wholly there (any of x, y, z; =, <, >)

- `not`: turns the next word round



Words after each other must all fit ("top round": the round edges on top); a comma means or ("top, bottom"). near=(x, y, z) takes only the nearest one of those that fit.



## Numbers and lists



abs, min, max, sum, round, int, float, str, len, list, range, sorted, reversed, enumerate, zip, any, all, sqrt, floor, ceil, sin, cos, tan, asin, acos, atan, atan2, hypot, pi; lists: .append, .extend, .insert, .pop, .index; dicts: .keys, .values, .items, .get; texts: .upper, .lower, .join, .split.



## A program



```

# A plate with a honeycomb of holes: light, and air goes through.

width = param("width", 100, "mm", min=30)

depth = param("depth", 60, "mm", min=30)

thick = param("thick", 3, "mm", min=0.4)

cell = param("cell", 10, "mm", min=4, note="From side to side of a hole")

wall = param("wall", 1.6, "mm", min=0.4)

frame = param("frame", 5, "mm", min=1)



step = cell + wall

row = step * sqrt(3) / 2

hole = regular_polygon(6, cell, flats=True).turn(30).extrude(thick)



part = rectangle(width, depth, round=4).extrude(thick)

rows = int((depth - 2 * frame - cell * 2 / sqrt(3)) / row) + 1

columns = int((width - 2 * frame - cell) / step) + 1



holes = []

for j in range(rows):

    count = columns - j % 2       # every other row has one less, so it lies between

    for i in range(count):

        x = (i - (count - 1) / 2) * step

        y = (j - (rows - 1) / 2) * row

        holes.append(hole.move(x=x, y=y))



print(len(holes), "holes")

make(part - holes)

```
