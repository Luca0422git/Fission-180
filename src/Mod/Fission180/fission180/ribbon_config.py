# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ribbon (tabs, groups, menus) as plain data. Pure Python, unit tested.

Layout, order and keyboard shortcuts follow Fusion's stock Design workspace
(captured from the owner's screenshots, docs/fission180/parity/ui-shell.md).
Labels are generic CAD terms; vendor-specific and out-of-scope entries
(cloud part catalogs, form/sculpt, PCB) are left out on purpose.

An item's command is:
  "Name"            a FreeCAD/Fission180 command
  "Name#2"          entry 2 of a FreeCAD drop-down command (e.g. primitives)
  ("A", "B")        first one that exists in the running FreeCAD
  None              not available in Fission 180 yet: shown greyed out, like
                    Fusion greys out unavailable commands. The menus double as
                    a visible parity to-do list.
"""

SEP = None  # separator line inside a menu


def item(label, command, icon=None, key="", note="", checked=None, toggle=None):
    """One menu entry. key = Fusion's shortcut, shown at the right of the menu.
    checked = "module:function" in the fission180 package that says whether the entry is the
    current choice (a tick in the menu, e.g. the orbit mode; the ticked entries of one menu
    are one exclusive choice). toggle = the same, for an entry that is on or off by itself
    (a selection filter): its tick does not untick the others."""
    entry = {"label": label, "command": command, "icon": icon, "key": key, "note": note}
    if checked:
        entry["checked"] = checked
    if toggle:
        entry["toggle"] = toggle
    return entry


def sub(label, items, icon=None, note=""):
    """A submenu (shown with a little arrow; in the navigation bar, a drop-down button)."""
    return {"label": label, "submenu": items, "icon": icon, "note": note}


def group(gid, title, big, items):
    """big: labels of the items shown as large toolbar icons, in order."""
    return {"id": gid, "title": title, "big": big, "items": items}


INTERIM = "Interim: until Fission 180 has a unified Revolve dialog, cutting is a separate command."

# ---------------------------------------------------------------- SOLID tab
SOLID_CREATE = group(
    "create",
    "CREATE",
    ["Create Sketch", "Create Form", "Extrude", "Revolve", "Hole", "Rectangular Pattern", "Mirror"],
    [
        item("Create Sketch", "Fission180_NewSketch", "sketch_create"),
        item(
            "Create Form",
            "Fission180_CreateForm",
            "form_create",
            note="Push and pull a body like clay, then turn it into an ordinary body.",
        ),
        item(
            "Derive",
            "Fission180_Derive",
            "derive",
            note="Bodies, sketches, planes and parameters into another design, linked.",
        ),
        SEP,
        item(
            "Extrude",
            "Fission180_Extrude",
            "extrude",
            "E",
            note="Join, cut or new body in one dialog; drag into the part to cut.",
        ),
        item("Revolve", ("Fission180_Revolve", "PartDesign_Revolution"), "revolve"),
        item("Sweep", ("Fission180_Sweep", "PartDesign_AdditivePipe"), "sweep"),
        item("Loft", ("Fission180_Loft", "PartDesign_AdditiveLoft"), "loft"),
        item("Rib", "Fission180_Rib", "rib"),
        item("Web", "Fission180_Web", "web"),
        item("Emboss", "Fission180_Emboss", "emboss"),
        item(
            "Text",
            "Fission180_FaceText",
            "sk_text",
            note="Click a face or plane and type; Finish Sketch, then Extrude or Emboss it.",
        ),
        SEP,
        item("Hole", ("Fission180_Hole", "PartDesign_Hole"), "hole", "H"),
        item("Thread", "Fission180_Thread", "thread"),
        SEP,
        item("Box", ("Fission180_Box", "PartDesign_CompPrimitiveAdditive#0"), "box"),
        item("Cylinder", ("Fission180_Cylinder", "PartDesign_CompPrimitiveAdditive#1"), "cylinder"),
        item("Sphere", ("Fission180_Sphere", "PartDesign_CompPrimitiveAdditive#2"), "sphere"),
        item("Torus", ("Fission180_Torus", "PartDesign_CompPrimitiveAdditive#5"), "torus"),
        item("Coil", ("Fission180_Coil", "PartDesign_AdditiveHelix"), "coil"),
        item("Gear", "Fission180_Gear", "gear"),
        item("Pipe", "Fission180_Pipe", "pipe"),
        item(
            "Code",
            "Fission180_Code",
            "code",
            note="A part written as a short program: its numbers can be changed, later steps go on from it.",
        ),
        SEP,
        sub(
            "Pattern",
            [
                item(
                    "Rectangular Pattern",
                    ("Fission180_RectangularPattern", "PartDesign_LinearPattern"),
                    "pattern_rect",
                ),
                item(
                    "Circular Pattern",
                    ("Fission180_CircularPattern", "PartDesign_PolarPattern"),
                    "pattern_circ",
                ),
                item("Pattern on Path", "Fission180_PatternOnPath", "pattern_rect"),
            ],
        ),
        item("Mirror", ("Fission180_Mirror", "PartDesign_Mirrored"), "mirror"),
        SEP,
        item("Thicken", "Fission180_Thicken", "thicken"),
        item("Boundary Fill", "Fission180_BoundaryFill", "boundary_fill"),
        SEP,
        item(
            "Create Base Feature",
            "Fission180_CreateBaseFeature",
            "base_feature",
            note="Direct edits kept as one base feature per body, not as single steps.",
        ),
        item("Finish Base Feature", "Fission180_FinishBaseFeature", "finish_sketch"),
        sub(
            "Create PCB",
            [
                item("Create Associative PCB", "Fission180_ElecAssociativePCB", "elec_outline_link"),
                item("Create Independent PCB", "Fission180_ElecIndependentPCB", "elec_board_shape"),
            ],
        ),
        item("Joint Origin", "Fission180_JointOrigin", "joint_origin"),
    ],
)

SOLID_MODIFY = group(
    "modify",
    "MODIFY",
    ["Press Pull", "Fillet", "Chamfer", "Shell", "Combine", "Split Body", "Scale", "Move/Copy"],
    [
        item(
            "Press Pull",
            "Fission180_PressPull",
            "press_pull",
            "Q",
            note="Faces: push/pull. Edges: fillet. A fillet face: change its radius.",
        ),
        item("Fillet", ("Fission180_Fillet", "PartDesign_Fillet"), "fillet", "F"),
        item("Chamfer", ("Fission180_Chamfer", "PartDesign_Chamfer"), "chamfer"),
        SEP,
        item("Shell", ("Fission180_Shell", "PartDesign_Thickness"), "shell"),
        item("Draft", ("Fission180_Draft", "PartDesign_Draft"), "draft"),
        item("Scale", "Fission180_Scale", "scale"),
        item("Combine", ("Fission180_Combine", "PartDesign_Boolean"), "combine"),
        item(
            "Volumetric Lattice",
            "Fission180_VolumetricLattice",
            "lattice",
            note="Fills a body with a lattice inside a solid skin: a mesh body, for 3D printing.",
        ),
        item("Offset Face", "Fission180_OffsetFace", "offset_face"),
        item("Replace Face", "Fission180_ReplaceFace", "replace_face"),
        item("Split Face", "Fission180_SplitFace", "split_face"),
        item("Split Body", "Fission180_SplitBody", "split_body"),
        item("Silhouette Split", "Fission180_SilhouetteSplit", "silhouette_split"),
        SEP,
        item("Move/Copy", ("Fission180_Move", "Std_TransformManip"), "move", "M"),
        item("Align", "Fission180_Align", "align"),  # Fusion gives Align no key; A is Appearance
        item("Delete", ("Fission180_Delete", "Std_Delete"), "delete", "Del"),
        item("Remove", "Fission180_Remove", "remove"),
        SEP,
        item("Physical Material", ("Fission180_PhysicalMaterial", "Std_SetMaterial"), "material"),
        item("Appearance", ("Fission180_Appearance", "Std_SetAppearance"), "appearance", "A"),
        item(  # owner: looks (wave 7)
            "Texture Map Controls",
            "Fission180_TextureMapControls",
            "appearance",
            note="How a textured look's pattern lies on a body: projection, turn, size.",
        ),
        item(
            "Manage Materials",
            ("Fission180_ManageMaterials", "Material_Edit"),
            "material",
            note="The material libraries: Physical and Appearance, favourites, your own.",
        ),
        SEP,
        item("Change Parameters", "Fission180_ChangeParameters", "parameters"),
        item(
            "Compute All",
            ("Fission180_ComputeAll", "Std_Refresh"),
            "compute",
            "Ctrl+B",
            note="Every parameter and step computed again; the steps that fail are listed.",
        ),
    ],
)

CONSTRUCT = group(
    "construct",
    "CONSTRUCT",
    ["Offset Plane"],
    [
        item("User Coordinate System", "Fission180_Construct_UCS", "ucs"),
        SEP,
        item(
            "Offset Plane",
            "Fission180_Construct_OffsetPlane",
            "offset_plane",
        ),
        item("Plane at Angle", "Fission180_Construct_PlaneAtAngle", "plane_angle"),
        item("Tangent Plane", "Fission180_Construct_TangentPlane", "tangent_plane"),
        item("Midplane", "Fission180_Construct_Midplane", "midplane"),
        item("Plane Tangent to Face at Point", "Fission180_Construct_PlaneAtPoint", "tangent_plane"),
        item("Plane Through Two Edges", "Fission180_Construct_PlaneTwoEdges", "plane_two_edges"),
        item(
            "Plane Through Three Points",
            "Fission180_Construct_PlaneThreePoints",
            "plane_three_points",
        ),
        item("Plane Along Path", "Fission180_Construct_PlaneAlongPath", "plane_along_path"),
        SEP,
        item("Axis Through Cylinder/Cone/Torus", "Fission180_Construct_AxisCylinder", "axis"),
        item("Axis Perpendicular to Face at Point", "Fission180_Construct_AxisNormal", "axis"),
        item("Axis Through Two Planes", "Fission180_Construct_AxisTwoPlanes", "axis"),
        item("Axis Through Two Points", "Fission180_Construct_AxisTwoPoints", "axis_two_points"),
        item("Axis Through Edge", "Fission180_Construct_AxisEdge", "axis_edge"),
        SEP,
        item("Point at Vertex", "Fission180_Construct_PointVertex", "point"),
        item("Point Through Two Edges", "Fission180_Construct_PointTwoEdges", "point"),
        item("Point Through Three Planes", "Fission180_Construct_PointThreePlanes", "point"),
        item("Point at Center of Circle/Sphere/Torus", "Fission180_Construct_PointCenter", "point"),
        item("Point at Edge and Plane", "Fission180_Construct_PointEdgePlane", "point"),
        item("Point Along Path", "Fission180_Construct_PointAlongPath", "point"),
    ],
)

INSPECT = group(
    "inspect",
    "INSPECT",
    ["Measure", "Section Analysis"],
    [
        item("Measure", ("Fission180_Measure", "Std_Measure"), "measure", "I"),
        item("Interference", "Fission180_Interference", "interference"),
        item("Curvature Comb Analysis", "Fission180_CurvatureCombAnalysis", "curvature"),
        item("Zebra Analysis", "Fission180_ZebraAnalysis", "zebra"),
        item("Draft Analysis", "Fission180_DraftAnalysis", "draft_analysis"),
        item("Curvature Map Analysis", "Fission180_CurvatureMapAnalysis", "curvature_map"),
        item("Isocurve Analysis", "Fission180_IsocurveAnalysis", "isocurve"),
        item("Accessibility Analysis", "Fission180_AccessibilityAnalysis", "accessibility"),
        item("Minimum Radius Analysis", "Fission180_MinimumRadiusAnalysis", "min_radius"),
        item(
            "Environmental Map Analysis", "Fission180_EnvironmentMapAnalysis", "environment_map"
        ),  # owner: surface-3
        SEP,
        item(
            "Section Analysis",
            ("Fission180_SectionAnalysis", "Part_SectionCut", "Std_ToggleClipPlane"),
            "section",
        ),
        item("Center of Mass", "Fission180_CenterOfMass", "center_of_mass"),
        item(
            "Display Component Colors",
            "Fission180_ComponentColors",
            "component_colors",
            "Shift+N",
            toggle="component_colors_ui:is_on",
        ),
        item(  # owner: looks (wave 7); also in the timeline's Settings menu, as in Fusion
            "Component Color Swatch",
            "Fission180_ComponentColorSwatch",
            "component_colors",
            toggle="component_colors_ui:swatch_on",
        ),
        item(
            "Display Mesh Face Groups",
            "Fission180_MeshShowFaceGroups",
            "mesh_face_groups",
            "Shift+F",
            note="The face groups of mesh bodies in colours of their own, or not.",
            toggle="mesh_groups_ui:groups_shown",
        ),
        item(  # owner: looks (wave 7); Fusion: right-click a component or a body
            "Properties",
            "Fission180_Properties",
            "material",
            note="Mass, volume, area, centre of mass and size of what is selected.",
        ),
    ],
)

INSERT = group(
    "insert",
    "INSERT",
    ["Insert Component", "Canvas", "Insert Mesh"],
    [
        item("Decal", "Fission180_Decal", "decal", note="A picture on a face, flat or curved."),
        item("Canvas", "Fission180_InsertCanvas", "canvas", note="A reference image on a plane."),
        item("Insert SVG", "Fission180_InsertSVG", "insert_svg", note="SVG curves into a sketch."),
        item("Insert DXF", "Fission180_InsertDXF", "insert_dxf", note="DXF curves into a sketch."),
        item(
            "Insert Mesh",
            "Fission180_InsertMesh",
            "insert_mesh",
            note="An STL, OBJ, 3MF or PLY file as a mesh body.",
        ),
        SEP,
        item(
            "Insert Component",
            "Fission180_InsertDesign",
            "insert_component",
            note="Another design as a component linked to its file (Break Link: a copy)",
        ),
        item(
            "Insert Derive",
            "Fission180_InsertDerive",
            "derive",
            note="Bodies, sketches, planes and parameters of a saved design, linked.",
        ),
        # Fusion brings STEP files in through its Data Panel (upload, then Insert into the
        # design); Fission 180 has no cloud panel, so the file is picked straight away.
        item(
            "Insert STEP",
            "Fission180_InsertSTEP",
            "insert_step",
            note="A STEP or IGES file as a component: its parts, copies, names, colours.",
        ),
        SEP,
        item(
            "Hardware...",
            "Fission180_Hardware",
            "hardware",
            note="A standard part (screws, O-rings, bearings ... metric or inch) and its hole.",
        ),
        item(
            "Insert Catalogue Part...",
            "Fission180_InsertCataloguePart",
            "catalogue_part",
            note="A supplier's website in your browser; the STEP you download comes in.",
        ),
        item(
            "My Library...",
            "Fission180_MyLibrary",
            "my_library",
            note="Your own parts, for every design: found by name, size or part number.",
        ),
    ],
)

# Fusion's CONFIGURE panel, between ASSEMBLE and CONSTRUCT (gap G-66, configurations_ui.py)
CONFIGURE = group(
    "configure",
    "CONFIGURE",
    ["Create Configured Design"],
    [
        item(
            "Create Configured Design",
            "Fission180_CreateConfiguredDesign",
            "configure",
            note="One design in several variants, kept in a table.",
        ),
        item("Configuration Table", "Fission180_ConfigurationTable", "configuration_table"),
        # (Fission 180's own: Fusion exports the active configuration only)
        item("Export Configurations", "Fission180_ExportConfigurations", "export"),
    ],
)

ASSEMBLE = group(
    "assemble",
    "ASSEMBLE",
    ["New Component"],
    [
        item("New Component", ("Fission180_NewComponent", "Std_Part"), "new_component"),
        item(
            "Joint",
            "Fission180_Joint",
            "joint",
            "J",
            note="Click a snap point on each component; component 1 moves onto component 2.",
        ),
        item("As-built Joint", "Fission180_AsBuiltJoint", "joint_asbuilt"),
        item("Joint Origin", "Fission180_JointOrigin", "joint_origin"),
        item("Rigid Group", "Fission180_RigidGroup", "rigid_group"),
        item(
            "Tangent Relationship",
            "Fission180_TangentRelationship",
            "tangent_relationship",
            note="Keep a face of one component touching a face of another (a cam's follower).",
        ),
        # owner: vex (beta 3): Fusion's Duplicate With Joints (a jointed screw into more holes)
        item(
            "Duplicate With Joints",
            "Fission180_DuplicateWithJoints",
            "duplicate_joints",
            note="Copy a jointed component (a screw and its nut) to new places, joined there.",
        ),
        SEP,
        item("Drive Joints", "Fission180_DriveJoints", "drive_joints"),
        item(
            "Motion Link",
            "Fission180_MotionLink",
            "motion_link",
            note="Tie two joints: when one moves, the other follows by a ratio (gear and rack).",
        ),
        SEP,
        # Fusion's contact choices: one of the three is on (joints_motion_ui.py)
        item(
            "Enable Contact Sets",
            "Fission180_EnableContactSets",
            "contact_set",
            checked="joints_motion_ui:contact_sets_on",
        ),
        item(
            "Enable All Contact",
            "Fission180_EnableAllContact",
            "contact_set",
            checked="joints_motion_ui:contact_all_on",
        ),
        item(
            "Disable Contact",
            "Fission180_DisableContact",
            "contact_set",
            checked="joints_motion_ui:contact_off",
        ),
        item("New Contact Set", "Fission180_NewContactSet", "contact_set"),
        SEP,
        item(
            "Motion Study",
            "Fission180_MotionStudy",
            "motion_study",
            note="Joint values at steps 0 to 100, played back.",
        ),
        SEP,
        # Fusion shows these in a POSITION panel that appears once a component was moved;
        # here they stay in the menu and are greyed while nothing moved (parity/joints.md).
        item("Capture Position", "Fission180_CapturePosition", "position"),
        item("Revert Position", "Fission180_RevertPosition", "position"),
    ],
)

# Fusion's SELECT menu (parity/selection.md): the select tool, the three box modes with
# their 1 / 2 / 3 keys, the filters (each on or off), the priorities (one at a time; the
# active one clicked again clears it), Select Other (also a long press on the model).
SELECT = group(
    "select",
    "SELECT",
    ["Select"],
    [
        item(
            "Select",
            "Fission180_Select",
            "select",
            note="Click to select; drag a box (left to right: fully inside, right to left: "
            "touched); hold the button on the model for Select Other",
        ),
        SEP,
        item(
            "Window Selection",
            "Fission180_SelectWindow",
            "select_window",
            "1",
            note="A box: left to right takes what is fully inside, right to left what it touches",
            checked="selection_ui:is_window",
        ),
        item(
            "Freeform Selection",
            "Fission180_SelectFreeform",
            "select_freeform",
            "2",
            note="A free shape drawn around things; the direction works like the box",
            checked="selection_ui:is_freeform",
        ),
        item(
            "Paint Selection",
            "Fission180_SelectPaint",
            "select_paint",
            "3",
            note="Drag over things: everything the pointer passes is selected",
            checked="selection_ui:is_paint",
        ),
        SEP,
        sub(
            "Selection Filters",
            [
                item(
                    "Select Through",
                    "Fission180_SelectThrough",
                    "select_through",
                    note="A box also takes what is hidden behind other faces",
                    toggle="selection_ui:is_select_through",
                ),
                SEP,
                item(
                    "Bodies",
                    "Fission180_SelectFilterBodies",
                    "select_body",
                    toggle="selection_ui:bodies_on",
                ),
                item(
                    "Body Faces",
                    "Fission180_SelectFilterFaces",
                    "select_face",
                    toggle="selection_ui:faces_on",
                ),
                item(
                    "Body Edges",
                    "Fission180_SelectFilterEdges",
                    "select_edge",
                    toggle="selection_ui:edges_on",
                ),
                item(
                    "Body Vertices",
                    "Fission180_SelectFilterVertices",
                    "select_vertex",
                    toggle="selection_ui:vertices_on",
                ),
                item(
                    "Sketch Curves",
                    "Fission180_SelectFilterSketchCurves",
                    "select_sketch",
                    toggle="selection_ui:sketch_curves_on",
                ),
                item(
                    "Sketch Points",
                    "Fission180_SelectFilterSketchPoints",
                    "select_sketch",
                    toggle="selection_ui:sketch_points_on",
                ),
                item(
                    "Work Geometry",
                    "Fission180_SelectFilterWorkGeometry",
                    "select_work",
                    toggle="selection_ui:work_geometry_on",
                ),
                item(
                    "Components",
                    "Fission180_SelectFilterComponents",
                    "new_component",
                    toggle="selection_ui:components_on",
                ),
                item(
                    "Joint Origins",
                    "Fission180_SelectFilterJointOrigins",
                    "joint_origin",
                    toggle="selection_ui:joint_origins_on",
                ),
                item(
                    "Canvases",
                    "Fission180_SelectFilterCanvases",
                    "canvas",
                    toggle="selection_ui:canvases_on",
                ),
                item(
                    "Decals",
                    "Fission180_SelectFilterDecals",
                    "decal",
                    toggle="selection_ui:decals_on",
                ),
            ],
            "select_filter",
        ),
        sub(
            "Selection Priority",
            [
                item(
                    "Select Body Priority",
                    "Fission180_SelectPriorityBody",
                    "select_body",
                    note="Only whole bodies; the active priority clicked again clears the filter",
                    toggle="selection_ui:is_body_priority",
                ),
                item(
                    "Select Face Priority",
                    "Fission180_SelectPriorityFace",
                    "select_face",
                    note="Only faces of bodies",
                    toggle="selection_ui:is_face_priority",
                ),
                item(
                    "Select Edge Priority",
                    "Fission180_SelectPriorityEdge",
                    "select_edge",
                    note="Only edges of bodies",
                    toggle="selection_ui:is_edge_priority",
                ),
                item(
                    "Select Component Priority",
                    "Fission180_SelectPriorityComponent",
                    "new_component",
                    note="Only whole components: a click on a body selects its component",
                    toggle="selection_ui:is_component_priority",
                ),
            ],
            "select_priority",
        ),
        sub(
            "Selection Tools",
            [
                item(
                    "Invert Selection",
                    "Fission180_InvertSelection",
                    "select",
                    note="Everything of the same kind that is not selected, instead of what is",
                ),
                item(
                    "Select By Size",
                    "Fission180_SelectBySize",
                    "measure",
                    note="The bodies between a smallest and a largest size",
                ),
                item(
                    "Select By Boundary",
                    "Fission180_SelectByBoundary",
                    "select_window",
                    note="The bodies inside or outside a box, a cylinder or a sphere",
                ),
            ],
            "select_filter",
        ),
        SEP,
        item(
            "Select Other",
            "Fission180_SelectOther",
            "select_other",
            note="Everything under the pointer, front to back (or hold the left button there)",
        ),
        item("Select All", "Std_SelectAll", "select"),
        SEP,
        item(
            "Component Drag",
            "Fission180_ComponentDrag",
            "component_drag",
            note="Dragging a component moves it along its joints (untick: a drag draws a box)",
            toggle="joints_drag:enabled",
        ),
    ],
)

# ---------------------------------------------------------------- SURFACE tab
SURFACE_CREATE = group(
    "s_create",
    "CREATE",
    ["Extrude", "Loft", "Patch", "Thicken"],
    [
        # Fusion's SURFACE > CREATE (parity/surface.md, dev/research/fusion-surface.md): the
        # surface versions of Extrude, Revolve, Sweep, Loft; Patch, Ruled, Offset; Pattern and
        # Mirror of surface bodies; Thicken and Boundary Fill at the end.
        item("New Component", ("Fission180_NewComponent", "Std_Part"), "new_component"),
        item("Create Sketch", "Fission180_NewSketch", "sketch_create"),
        item("Create Base Feature", "Fission180_CreateBaseFeature", "base_feature"),
        item("Derive", "Fission180_Derive", "derive"),
        SEP,
        item("Extrude", "Fission180_SurfaceExtrude", "surface_extrude"),
        item("Revolve", "Fission180_SurfaceRevolve", "surface_revolve"),
        item("Sweep", "Fission180_SurfaceSweep", "surface_sweep"),
        item("Loft", "Fission180_SurfaceLoft", "surface_loft"),
        item("Patch", "Fission180_Patch", "patch"),
        item("Ruled", "Fission180_Ruled", "ruled"),
        item("Offset", "Fission180_SurfaceOffset", "surface_offset"),
        SEP,
        sub(
            "Pattern",  # owner: surface-4 (makes the pattern tools take surface bodies)
            [
                item(
                    "Rectangular Pattern",
                    ("Fission180_RectangularPattern", "PartDesign_LinearPattern"),
                    "pattern_rect",
                ),
                item(
                    "Circular Pattern",
                    ("Fission180_CircularPattern", "PartDesign_PolarPattern"),
                    "pattern_circ",
                ),
                item("Pattern on Path", "Fission180_PatternOnPath", "pattern_rect"),
            ],
        ),
        item("Mirror", ("Fission180_Mirror", "PartDesign_Mirrored"), "mirror"),  # owner: surface-4
        SEP,
        item("Thicken", "Fission180_Thicken", "thicken"),
        item("Boundary Fill", "Fission180_BoundaryFill", "boundary_fill"),
    ],
)
SURFACE_MODIFY = group(
    "s_modify",
    "MODIFY",
    ["Trim", "Extend", "Stitch"],
    [
        # Fusion's SURFACE > MODIFY: the SOLID tools that also work on surface bodies (owner
        # surface-4 makes them take surface bodies), then the surface tools (owner surface-3).
        item("Press Pull", "Fission180_PressPull", "press_pull", "Q"),  # owner: surface-4
        item("Fillet", ("Fission180_Fillet", "PartDesign_Fillet"), "fillet", "F"),  # owner: surface-4
        item("Chamfer", ("Fission180_Chamfer", "PartDesign_Chamfer"), "chamfer"),  # owner: surface-4
        SEP,
        item("Trim", "Fission180_Trim", "trim"),
        item("Untrim", "Fission180_Untrim", "untrim"),
        item("Extend", "Fission180_SurfaceExtend", "surface_extend"),
        item("Stitch", "Fission180_Stitch", "stitch"),
        item("Unstitch", "Fission180_Unstitch", "unstitch"),
        item("Reverse Normal", "Fission180_ReverseNormal", "reverse_normal"),
        item("Merge", "Fission180_SurfaceMerge", "surfmod_merge"),  # owner: surface-4
        SEP,
        item("Replace Face", "Fission180_ReplaceFace", "replace_face"),
        item("Split Face", "Fission180_SplitFace", "split_face"),
        item("Split Body", "Fission180_SplitBody", "split_body"),  # owner: surface-4
        item("Silhouette Split", "Fission180_SilhouetteSplit", "silhouette_split"),
        item("Scale", "Fission180_Scale", "scale"),  # owner: surface-4
        item("Combine", ("Fission180_Combine", "PartDesign_Boolean"), "combine"),
        SEP,
        item("Move/Copy", ("Fission180_Move", "Std_TransformManip"), "move", "M"),  # owner: surface-4
        item("Align", "Fission180_Align", "align"),  # owner: surface-4
        item("Delete", ("Fission180_Delete", "Std_Delete"), "delete", "Del"),  # owner: surface-4
        SEP,
        item("Physical Material", ("Fission180_PhysicalMaterial", "Std_SetMaterial"), "material"),
        item("Appearance", ("Fission180_Appearance", "Std_SetAppearance"), "appearance", "A"),
        item("Manage Materials", ("Fission180_ManageMaterials", "Material_Edit"), "material"),
        SEP,
        item("Change Parameters", "Fission180_ChangeParameters", "parameters"),
        item("Compute All", ("Fission180_ComputeAll", "Std_Refresh"), "compute", "Ctrl+B"),
    ],
)

# ---------------------------------------------------------------- SHEET METAL tab
# Wave 6 (docs/fission180/plan-sheet-metal-plastic-surface.md; Fusion's behaviour with sources in
# docs/fission180/dev/research/fusion-sheet-metal.md). A new command stays None (greyed) until
# its builder wires it; "# owner:" names that builder. Repeated SOLID commands are the very
# same entries as on the SOLID tab (_same), so they look and run the same.


def _same(grp, label):
    """The entry labelled label in grp (or one of its submenus): the same dict."""
    for entry in grp["items"]:
        if entry and entry.get("label") == label:
            return entry
        for inner in (entry or {}).get("submenu") or []:
            if inner and inner.get("label") == label:
                return inner
    raise KeyError(label)


SHEET_METAL_CREATE = group(
    "sm_create",
    "CREATE",
    ["Create Sketch", "Flange", "Bend", "Hem", "Create Flat Pattern"],
    [
        _same(ASSEMBLE, "New Component"),
        _same(SOLID_CREATE, "Create Sketch"),
        SEP,
        item("Flange", "Fission180_Flange", "sm_flange"),  # owner: sm-forming
        # owner: sm-more
        item("Lofted Flange", "Fission180_SheetMetalLoftedFlange", "sm_lofted_flange"),
        item("Bend", "Fission180_SheetMetalBend", "sm_bend"),  # owner: sm-more
        item("Hem", "Fission180_SheetMetalHem", "sm_hem"),  # owner: sm-more
        item("Join by Bend", "Fission180_SheetMetalJoinBend", "sm_join_bend"),  # owner: sm-more
        SEP,
        item(
            "Create Flat Pattern",
            "Fission180_CreateFlatPattern",
            "sm_flat_pattern",
            note="Lay the sheet metal part flat from a top or bottom face (FLAT PATTERN tab).",
        ),  # owner: sm-flat
        SEP,
        _same(SOLID_CREATE, "Extrude"),
        _same(SOLID_CREATE, "Hole"),
        _same(SOLID_CREATE, "Pattern"),
        _same(SOLID_CREATE, "Mirror"),
        _same(SOLID_CREATE, "Derive"),
    ],
)
SHEET_METAL_MODIFY = group(
    "sm_modify",
    "MODIFY",
    ["Press Pull", "Unfold", "Refold", "Rip", "Sheet Metal Rules"],
    [
        _same(SOLID_MODIFY, "Press Pull"),
        item("Fillet", "Fission180_SheetMetalFillet", "sm_fillet"),  # owner: sm-more (solid too)
        item("Chamfer", "Fission180_SheetMetalChamfer", "sm_chamfer"),  # owner: sm-more (solid too)
        SEP,
        item(
            "Unfold", "Fission180_Unfold", "sm_unfold", note="Lay bends flat to cut across them."
        ),  # owner: sm-flat
        item(
            "Refold", "Fission180_Refold", "sm_refold", note="Fold the unfolded bends back."
        ),  # owner: sm-flat
        item(
            "Rip", "Fission180_Rip", "sm_rip", note="Open a closed sheet: a face, an edge or a line."
        ),  # owner: sm-flat
        # owner: sm-more
        item("Corner Closure", "Fission180_SheetMetalCornerClosure", "sm_corner_closure"),
        item(
            "Convert to Sheet Metal",
            "Fission180_ConvertToSheetMetal",
            "sm_convert",
            note="Make a solid of even thickness sheet metal.",
        ),  # owner: sm-flat
        SEP,
        _same(SOLID_MODIFY, "Combine"),
        _same(SOLID_MODIFY, "Replace Face"),
        _same(SOLID_MODIFY, "Split Face"),
        _same(SOLID_MODIFY, "Split Body"),
        _same(SOLID_MODIFY, "Move/Copy"),
        _same(SOLID_MODIFY, "Align"),
        _same(SOLID_MODIFY, "Delete"),
        SEP,
        _same(SOLID_MODIFY, "Physical Material"),
        _same(SOLID_MODIFY, "Appearance"),
        _same(SOLID_MODIFY, "Manage Materials"),
        SEP,
        item("Sheet Metal Rules", "Fission180_SheetMetalRules", "sm_rules"),  # owner: sm-forming
        _same(SOLID_MODIFY, "Change Parameters"),
        _same(SOLID_MODIFY, "Compute All"),
    ],
)

# ---------------------------------------------------------------- FLAT PATTERN tab (contextual)
# Shown alone while a flat pattern is open (sm-flat, flatpattern_ui.py): Fusion's Export DXF
# sits left of the green Finish Flat Pattern check.
FLAT_PATTERN_MODIFY = group(
    "fp_modify",
    "MODIFY",
    ["Edit Flat Pattern"],
    [
        item(
            "Edit Flat Pattern",
            "Fission180_EditFlatPattern",
            "sm_flat_pattern",
            note="Lay it from another top or bottom face of the part.",
        ),
    ],
)
FLAT_PATTERN_EXPORT = group(
    "fp_export",
    "EXPORT",
    ["Export DXF", "Export STEP"],
    [
        item(
            "Export DXF",
            "Fission180_FlatPatternExportDXF",
            "fp_export_dxf",
            note="The flat pattern as DXF for a laser or water-jet cutter, bend lines on layers.",
        ),
        item(
            "Export STEP",
            "Fission180_FlatPatternExportSTEP",
            "fp_export_step",
            note="The flat pattern as a STEP solid at full size, for CAM or another CAD.",
        ),
    ],
)
FINISH_FLAT_PATTERN = group(
    "fp_finish",
    "FINISH FLAT PATTERN",
    ["Finish Flat Pattern"],
    [
        item(
            "Finish Flat Pattern",
            "Fission180_FinishFlatPattern",
            "fp_finish",
            note="Back to the folded part.",
        ),
    ],
)

# ---------------------------------------------------------------- FORM tab
# The contextual tab while a form is open (form_ui): Fusion shows it instead of the design's tabs.
# The tools themselves are form_tools' entries; one nobody made yet is greyed.
FORM_CREATE = group(
    "form_create",
    "CREATE",
    ["Box", "Cylinder", "Quadball", "Pipe", "Face"],
    [
        item("Create Sketch", "Fission180_NewSketch", "sketch_create"),
        SEP,
        item("Box", "Fission180_FormBox", "form_box",
             note="A box of clay: a rectangle on a plane, its height, faces along each side."),
        item("Plane", "Fission180_FormPlane", "form_plane",
             note="A flat sheet of clay on a plane."),
        item("Cylinder", "Fission180_FormCylinder", "form_cylinder",
             note="A cylinder of clay, without its ends."),
        item("Sphere", "Fission180_FormSphere", "form_sphere",
             note="A ball of clay with two poles."),
        item("Torus", "Fission180_FormTorus", "form_torus",
             note="A ring of clay."),
        item("Quadball", "Fission180_FormQuadball", "form_quadball",
             note="A ball of clay made of four-cornered faces only."),
        SEP,
        item("Pipe", "Fission180_FormPipe", "form_pipe",
             note="Clay along sketch lines, joined where they meet."),
        item("Face", "Fission180_FormFace", "form_face",
             note="One face, corner by corner."),
        SEP,
        item("Extrude", "Fission180_FormExtrude", "form_extrude",
             note="Clay from a sketch curve, straight along a distance."),
        item("Revolve", "Fission180_FormRevolve", "form_revolve",
             note="Clay from a sketch curve turned about an axis."),
        item("Sweep", "Fission180_FormSweep", "form_sweep",
             note="Clay from a sketch curve along a path."),
        item("Loft", "Fission180_FormLoft", "form_loft",
             note="Clay through two or more sketch curves."),
        SEP,
        item("Wrap Mesh", "Fission180_FormWrapMesh", "form_wrap_mesh",
             note="Clay laid around a scan and pulled onto it."),
    ],
)
FORM_MODIFY = group(
    "form_modify",
    "MODIFY",
    ["Edit Form", "Sculpt", "Insert Edge", "Subdivide", "Crease", "Bridge", "Thicken"],
    [
        item("Edit Form", "Fission180_FormEditForm", "form_edit_form",
             note="Push, pull, turn and scale faces, edges and points."),
        item("Sculpt", "Fission180_FormSculpt", "form_sculpt",
             note="Brushes for the clay: grab, inflate, smooth, flatten, pinch."),
        SEP,
        item("Insert Edge", "Fission180_FormInsertEdge", "form_insert_edge",
             note="A new edge beside the picked ones."),
        item("Subdivide", "Fission180_FormSubdivide", "form_subdivide",
             note="The picked faces cut into smaller ones."),
        item("Insert Point", "Fission180_FormInsertPoint", "form_insert_point",
             note="New points on edges, joined across the faces."),
        item("Merge Edge", "Fission180_FormMergeEdge", "form_merge_edge",
             note="Two open rims joined into one edge."),
        item("Bridge", "Fission180_FormBridge", "form_bridge",
             note="Faces from one opening to another, or through a body."),
        item("Fill Hole", "Fission180_FormFillHole", "form_fill_hole",
             note="An open rim closed with faces."),
        item("Erase And Fill", "Fission180_FormEraseFill", "form_erase_fill",
             note="Faces or edges taken out and the gap closed."),
        item("Weld Vertices", "Fission180_FormWeldVertices", "form_weld_vertices",
             note="Two or more points made one."),
        item("UnWeld Edges", "Fission180_FormUnweldEdges", "form_unweld_edges",
             note="The faces on both sides of an edge taken apart."),
        SEP,
        item("Crease", "Fission180_FormCrease", "form_crease",
             note="The picked edges made sharp."),
        item("UnCrease", "Fission180_FormUnCrease", "form_un_crease",
             note="The picked edges made smooth again."),
        item("Bevel Edge", "Fission180_FormBevelEdge", "form_bevel_edge",
             note="An edge replaced by two, with faces between them."),
        item("Slide Edge", "Fission180_FormSlideEdge", "form_slide_edge",
             note="An edge moved along the faces beside it."),
        SEP,
        item("Smooth", "Fission180_FormSmooth", "form_smooth",
             note="The picked points evened out."),
        item("Cylindrify", "Fission180_FormCylindrify", "form_cylindrify",
             note="The picked faces made round about an axis."),
        item("Pull", "Fission180_FormPull", "form_pull",
             note="The picked points onto another body's surface."),
        item("Flatten", "Fission180_FormFlatten", "form_flatten",
             note="The picked points into one plane."),
        item("Straighten", "Fission180_FormStraighten", "form_straighten",
             note="The picked points into one line."),
        SEP,
        item("Match", "Fission180_FormMatch", "form_match",
             note="An open rim onto a sketch curve or an edge."),
        item("Interpolate", "Fission180_FormInterpolate", "form_interpolate",
             note="The surface through the points, or the points on it."),
        item("Thicken", "Fission180_FormThicken", "form_thicken",
             note="A sheet of clay given a thickness."),
        SEP,
        item("Freeze", "Fission180_FormFreeze", "form_freeze",
             note="The picked edges and faces held where they are."),
        item("UnFreeze", "Fission180_FormUnFreeze", "form_un_freeze",
             note="Held edges and faces free again."),
        SEP,
        item("Delete", "Fission180_FormDelete", "form_delete", "Del",
             note="The picked faces, edges or points taken out (Del)."),
    ],
)
FORM_SYMMETRY = group(
    "form_symmetry",
    "SYMMETRY",
    ["Mirror - Internal", "Circular - Internal"],
    [
        item("Mirror - Internal", "Fission180_FormMirrorInternal", "form_mirror_internal",
             note="Two sides of one body move alike."),
        item("Circular - Internal", "Fission180_FormCircularInternal", "form_circular_internal",
             note="Equal parts about an axis move alike."),
        SEP,
        item("Mirror - Duplicate", "Fission180_FormMirrorDuplicate", "form_mirror_duplicate",
             note="A mirrored copy that moves alike."),
        item("Circular - Duplicate", "Fission180_FormCircularDuplicate", "form_circular_duplicate",
             note="Copies about an axis that move alike."),
        SEP,
        item("Clear Symmetry", "Fission180_FormClearSymmetry", "form_clear_symmetry",
             note="The sides move on their own again."),
        item("Isolate Symmetry", "Fission180_FormIsolateSymmetry", "form_isolate_symmetry",
             note="The picked faces leave the symmetry."),
    ],
)
FORM_UTILITIES = group(
    "form_utilities",
    "UTILITIES",
    ["Clay Analysis", "Repair Body", "Convert"],
    [
        sub(
            "Display Mode",
            [
                item("Box", "Fission180_FormDisplayBox", "form_display_box", "Alt+1",
                     note="The cage itself.", checked="form_ui:shows_box"),
                item("Control Frame", "Fission180_FormDisplayFrame", "form_display_frame", "Alt+2",
                     note="The smooth body with the cage round it.", checked="form_ui:shows_frame"),
                item("Smooth", "Fission180_FormDisplaySmooth", "form_display_smooth", "Alt+3",
                     note="The smooth body with the cage's lines on it.", checked="form_ui:shows_smooth"),
            ],
            "form_display_mode",
        ),
        SEP,
        item("Clay Analysis", "Fission180_FormAnalysis", "form_analysis",
             note="Thin walls, tight bends or the distance from a mesh in colours, while you shape."),
        item("Repair Body", "Fission180_FormRepairBody", "form_repair_body",
             note="Star points, T points and crossings found and put right."),
        item("Make Uniform", "Fission180_FormMakeUniform", "form_make_uniform",
             note="Every face the same share of the surface."),
        item("Convert", "Fission180_FormConvert", "form_convert",
             note="Faces or meshes into clay, clay into a body."),
        SEP,
        item("Enable Better Performance", "Fission180_FormBetterPerformance", "form_better_performance",
             note="Quicker, less exact drawing.", toggle="form_ui:is_quick"),
    ],
)
FORM_FINISH = group(
    "form_finish",
    "FINISH FORM",
    ["Finish Form"],
    [
        item("Finish Form", "Fission180_FormFinish", "form_finish",
             note="The clay becomes ordinary bodies, one step in the timeline."),
        item("Cancel Form", "Fission180_FormCancel", "form_cancel",
             note="The design as it was before this form was opened."),
    ],
)

FORM_MARKING_MENU = [
    item("Repeat", "__repeat__", "compute"),
    item("Delete", "Fission180_FormDelete", "form_delete", "Del"),
    item("Insert Edge", "Fission180_FormInsertEdge", "form_insert_edge"),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item("Edit Form", "Fission180_FormEditForm", "form_edit_form"),
    item("Crease", "Fission180_FormCrease", "form_crease"),
    item("Create Sketch", "Fission180_NewSketch", "sketch_create"),
    item("Finish Form", "Fission180_FormFinish", "form_finish"),
]
FORM_MARKING_LIST = [
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
    item("Subdivide", "Fission180_FormSubdivide", "form_subdivide"),
    item("Bridge", "Fission180_FormBridge", "form_bridge"),
    item("Fill Hole", "Fission180_FormFillHole", "form_fill_hole"),
    SEP,
    item("Show as Box", "Fission180_FormDisplayBox", "form_display_box", "Alt+1"),
    item("Show Control Frame", "Fission180_FormDisplayFrame", "form_display_frame", "Alt+2"),
    item("Show Smooth", "Fission180_FormDisplaySmooth", "form_display_smooth", "Alt+3"),
    SEP,
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item("Cancel Form", "Fission180_FormCancel", "form_cancel"),
]

# ---------------------------------------------------------------- PLASTIC tab
# Wave 6 (Fusion's behaviour with sources in docs/fission180/dev/research/fusion-plastic.md).
PLASTIC_SETUP = group(
    "p_setup",
    "SETUP",
    ["Assign Plastic Rule"],
    [
        item("Assign Plastic Rule", "Fission180_AssignPlasticRule", "pl_assign"),  # owner: plastic-1
        item(
            "Manage Plastic Rules", "Fission180_ManagePlasticRules", "pl_manage"
        ),  # owner: plastic-1
    ],
)
PLASTIC_CREATE = group(
    "p_create",
    "CREATE",
    ["Create Sketch", "Extrude", "Boss", "Snap Fit", "Lip", "Rest"],
    [
        _same(ASSEMBLE, "New Component"),
        _same(SOLID_CREATE, "Create Sketch"),
        SEP,
        _same(SOLID_CREATE, "Extrude"),
        _same(SOLID_CREATE, "Revolve"),
        _same(SOLID_CREATE, "Sweep"),
        _same(SOLID_CREATE, "Loft"),
        _same(SOLID_CREATE, "Rib"),
        _same(SOLID_CREATE, "Web"),
        _same(SOLID_CREATE, "Emboss"),
        _same(SOLID_CREATE, "Hole"),
        _same(SOLID_CREATE, "Thread"),
        SEP,
        item("Boss", "Fission180_Boss", "pl_boss"),  # owner: plastic-1
        item("Snap Fit", "Fission180_SnapFit", "pl_snap_fit"),  # owner: plastic-2
        item("Lip", "Fission180_Lip", "pl_lip"),  # owner: plastic-2
        item("Rest", "Fission180_Rest", "pl_rest"),  # owner: plastic-1
        SEP,
        _same(SOLID_CREATE, "Thicken"),
        _same(SOLID_CREATE, "Mirror"),
        _same(SOLID_CREATE, "Pattern"),
    ],
)
PLASTIC_MODIFY = group(
    "p_modify",
    "MODIFY",
    ["Press Pull", "Fillet", "Shell", "Draft", "Combine"],
    [
        _same(SOLID_MODIFY, "Press Pull"),
        _same(SOLID_MODIFY, "Fillet"),
        item("Rule Fillet", "Fission180_RuleFillet", "pl_rule_fillet"),  # owner: plastic-1
        _same(SOLID_MODIFY, "Chamfer"),
        SEP,
        _same(SOLID_MODIFY, "Shell"),
        _same(SOLID_MODIFY, "Draft"),
        _same(SOLID_MODIFY, "Scale"),
        _same(SOLID_MODIFY, "Combine"),
        _same(SOLID_MODIFY, "Offset Face"),
        _same(SOLID_MODIFY, "Replace Face"),
        _same(SOLID_MODIFY, "Split Face"),
        _same(SOLID_MODIFY, "Split Body"),
        _same(SOLID_MODIFY, "Silhouette Split"),
        SEP,
        _same(SOLID_MODIFY, "Move/Copy"),
        _same(SOLID_MODIFY, "Align"),
        _same(SOLID_MODIFY, "Delete"),
        SEP,
        _same(SOLID_MODIFY, "Physical Material"),
        _same(SOLID_MODIFY, "Appearance"),
        _same(SOLID_MODIFY, "Manage Materials"),
        SEP,
        _same(SOLID_MODIFY, "Change Parameters"),
        _same(SOLID_MODIFY, "Compute All"),
    ],
)
# INSPECT with the plastic manufacturability check (Fusion's Design Advice) at its end.
PLASTIC_INSPECT = group(
    "p_inspect",
    "INSPECT",
    INSPECT["big"],
    INSPECT["items"]
    + [
        SEP,
        item("Design Advice", "Fission180_DesignAdvice", "pl_design_advice"),  # owner: plastic-2
    ],
)

# ---------------------------------------------------------------- MESH tab
MESH_CREATE = group(
    "m_create",
    "CREATE",
    ["Insert Mesh", "Tessellate"],
    [
        item("Insert Mesh", "Fission180_InsertMesh", "insert_mesh"),
        item(
            "Tessellate",
            ("Fission180_MeshTessellate", "Mesh_FromPartShape"),
            "mesh_tessellate",
            note="A solid body into a mesh body, at a refinement; its faces become face groups.",
        ),
        item(
            "Create Mesh Section Sketch",
            "Fission180_MeshSectionSketch",
            "mesh_section",
            note="A sketch of where a plane cuts a mesh body.",
        ),
    ],
)
MESH_PREPARE = group(
    "m_prepare",
    "PREPARE",
    ["Generate Face Groups", "Repair"],
    [
        item(
            "Create Face Group",
            "Fission180_MeshCreateFaceGroup",
            "mesh_create_group",
            note="Faces you paint over become one face group.",
        ),
        item("Generate Face Groups", "Fission180_MeshFaceGroups", "mesh_face_groups"),
        item(
            "Combine Face Groups",
            "Fission180_MeshCombineFaceGroups",
            "mesh_combine_groups",
            note="Face groups that touch become one.",
        ),
        item(
            "Repair",
            ("Fission180_MeshRepair", "Mesh_Evaluation"),
            "mesh_repair",
            note="Close holes, turn flipped faces round, stitch cracks, or rebuild it closed.",
        ),
    ],
)
MESH_MODIFY = group(
    "m_modify",
    "MODIFY",
    ["Remesh", "Reduce", "Plane Cut"],
    [
        item("Remesh", ("Fission180_MeshRemesh", "Mesh_RemeshGmsh"), "mesh_remesh"),
        item("Reduce", ("Fission180_MeshReduce", "Mesh_Decimating"), "mesh_reduce"),
        item(
            "Plane Cut",
            ("Fission180_MeshPlaneCut", "Mesh_TrimByPlane"),
            "mesh_plane_cut",
            note="Trim or split a mesh body with a plane, the cut closed.",
        ),
        item("Shell", "Fission180_MeshShell", "mesh_shell"),
        item("Smooth", ("Fission180_MeshSmooth", "Mesh_Smoothing"), "mesh_smooth"),
        item("Move/Copy", "Fission180_MeshMove", "move"),
        item(
            "Scale Mesh",
            "Fission180_MeshScale",
            "scale",
            note="A mesh body bigger or smaller by a factor, the same all round or per direction.",
        ),
        SEP,
        item("Combine", ("Fission180_MeshCombine", "Mesh_Union"), "mesh_combine"),
        item("Separate", ("Fission180_MeshSeparate", "Mesh_SplitComponents"), "mesh_separate"),
        item(
            "Reverse Normal",
            ("Fission180_MeshReverseNormal", "Mesh_FlipNormals"),
            "mesh_reverse_normal",
        ),
        item(
            "Direct Edit",
            "Fission180_MeshDirectEdit",
            "mesh_direct_edit",
            note="Pick single faces of a mesh body: delete, fill, group, turn, move, smooth.",
        ),
        SEP,
        item("Erase and Fill", "Fission180_MeshEraseFill", "mesh_erase_fill"),
        item("Delete Faces", "Fission180_MeshDeleteFaces", "mesh_delete_faces"),
        item(
            "Make Closed Mesh",
            "Fission180_MeshMakeClosed",
            "mesh_repair",
            note="Rebuild a closed (watertight) body from a broken mesh (Repair > Rebuild).",
        ),
    ],
)
# DIRECT MESH EDITING, the contextual tab while Direct Edit is open (mesh_direct_ui)
MESH_DIRECT_PREPARE = group(
    "md_prepare", "PREPARE", ["Create Face Group"],
    [item("Create Face Group", "Fission180_MeshDirectGroup", "mesh_create_group",
          note="The picked faces become one face group.")],
)
MESH_DIRECT_MODIFY = group(
    "md_modify", "MODIFY", ["Move", "Erase And Fill", "Delete"],
    [
        item("Move", "Fission180_MeshDirectMove", "move",
             note="Move or turn the picked faces with arrows and turn handles."),
        item("Erase And Fill", "Fission180_MeshDirectEraseFill", "mesh_erase_fill",
             note="The picked faces go and the gap is closed."),
        item("Delete", "Fission180_MeshDirectDelete", "mesh_delete_faces",
             note="The picked faces go, the hole stays open."),
        item("Smooth", "Fission180_MeshDirectSmooth", "mesh_smooth",
             note="The picked faces smoothed; their rim stays."),
        item("Reverse Normal", "Fission180_MeshDirectReverse", "mesh_reverse_normal",
             note="The picked faces turned over."),
    ],
)
MESH_DIRECT_SELECT = group(
    "md_select", "SELECT", ["Expand To Face Group"],
    [
        item("Grow", "Fission180_MeshDirectGrow", "select", note="Shift+Up"),
        item("Shrink", "Fission180_MeshDirectShrink", "select", note="Shift+Down"),
        item("Invert", "Fission180_MeshDirectInvert", "select", note="Alt+N"),
        item("Expand To Face Group", "Fission180_MeshDirectExpandGroups", "mesh_face_groups",
             note="Alt+G"),
        item("Expand To Connected", "Fission180_MeshDirectExpandConnected", "select", note="Alt+C"),
        item("Clear Selection", "Fission180_MeshDirectClear", "select"),
    ],
)
MESH_DIRECT_FINISH = group(
    "md_finish", "FINISH DIRECT EDITING", ["Finish Direct Editing"],
    [item("Finish Direct Editing", "Fission180_MeshDirectFinish", "finish_sketch",
          note="Keep the edits as one step in the timeline.")],
)
MESH_CONVERT = group(
    "m_convert",
    "CONVERT",
    ["Convert Mesh"],
    [
        item(
            "Convert Mesh",
            ("Fission180_ConvertMesh", "Part_ShapeFromMesh"),
            "convert_mesh",
            note="A mesh body into a solid body: faceted, or prismatic (flat faces merged).",
        ),
    ],
)

# ---------------------------------------------------------------- UTILITIES tab
UTIL_MAKE = group(
    "u_make",
    "MAKE",
    ["3D Print", "Export"],
    [
        item(
            "3D Print",
            "Fission180_3DPrint",
            "print_3d",
            note="Send the bodies straight to your slicer (or save a 3MF / STL file).",
        ),
        item(
            "Export",
            ("Fission180_Export", "Std_Export"),
            "export",
            note="STEP with components, IGES, STL, 3MF, OBJ; a sketch as DXF.",
        ),
        item(
            "Export Everything",
            "Fission180_ExportEverything",
            "export_all",
            note="The whole design as STEP + STL + 3MF + a picture, in a folder beside it.",
        ),
    ],
)
UTIL_ADDINS = group(
    "u_addins",
    "ADD-INS",
    ["Scripts and Add-Ins"],
    [
        item(
            "Scripts and Add-Ins",
            ("Fission180_ScriptsAddIns", "Std_DlgMacroExecute"),
            "parameters",
            "Shift+S",
            note="Run, create and edit scripts and add-ins; Run on Startup.",
        ),
        item("Add-on Manager", "Std_AddonMgr", "new_component"),
    ],
)
# Fission 180's own: the AI panel (Luca, 2026-10-19: reachable from an open design) and
# FreeCAD's own workbenches (his pass-through: a bug of Fission 180 never stops a project)
UTIL_AI = group(
    "u_ai",
    "AI",
    ["AI"],
    [
        item("AI", "Fission180_AIPanel", "ai_panel", note="Chat, your AIs, AI control on / off"),
        item("Add an AI App", "Fission180_AddAI", "ai", note="Claude Desktop, Gemini CLI, others"),
        item("AI Chat", "Fission180_AIChat", "ai"),
        item("AI Activity", "Fission180_AIActivity", "ai"),
        # owner: at-tools (beta 3, Auto Timeline: rebuild_ui)
        SEP,
        item(
            "Rebuild with Timeline (AI)...",
            "Fission180_RebuildWithTimeline",
            "rebuild_ai",
            note="An AI rebuilds the selected body (an imported STEP, a mesh) as timeline "
            "steps, checked against the original",
        ),
        item(
            "Compare with Reference",
            "Fission180_CompareReference",
            "rebuild_compare",
            note="How far the rebuild is: missing material red, extra green",
        ),
        item(
            "Finish Rebuild",
            "Fission180_FinishRebuild",
            "rebuild_finish",
            note="The rebuild takes the original's name and place",
        ),
        item(  # (beta 3 QA: a rebuild could only be taken back with Undo)
            "Stop Rebuild...",
            "Fission180_StopRebuild",
            "cancel",
            note="Give the rebuild up: the original is shown again",
        ),
    ],
)
UTIL_FREECAD = group(
    "u_freecad",
    "FREECAD",
    ["FreeCAD Tools"],
    [
        item(
            "FreeCAD Tools",
            "Fission180_FreeCADTools",
            "freecad_tools",
            note="FreeCAD's own workbenches; your designs stay open.",
        ),
    ],
)
UTIL_UTILITY = group(
    "u_utility",
    "UTILITY",
    ["Preferences", "VR (beta)"],
    [
        item(
            "Preferences",
            ("Fission180_Preferences", "Std_DlgPreferences"),
            "tl_settings",
            note="Navigation, units of new designs, design history, materials, graphics.",
        ),
        item(
            "Project and Recovery Settings",
            "Fission180_FilesSettings",
            "folder",
            note="Project folder, recovery copies, version descriptions, git",
        ),
        SEP,
        item("Version History", "Fission180_VersionHistory", "document"),
        item("Recover Documents", "Fission180_RecoverDocuments", "document"),
        item(
            "Find Design",
            "Fission180_FindDesign",
            "document",
            note="Inserted or derived designs whose file is not where it was",
        ),
        item("Save As", "Fission180_SaveAs", "qa_save"),
        SEP,
        item("Fission 180 Diagnostics", "Fission180_Diagnostics", "compute"),
        item(
            "Report a Problem",
            "Fission180_ReportProblem",
            "document",
            note="Tell us what went wrong; you see the whole report before anything is sent",
        ),
        item("Command Search", "Fission180_CommandSearch", "nav_zoom", "S"),
        SEP,
        # VR (beta): the design in a VR headset (vr_view, vr_beta; also View's VR button)
        item(
            "VR (beta)",
            "Fission180_VR",
            "workspace_view",
            note="The design in your VR headset at true size; again to end VR. A beta: tested with "
            "a Meta Quest 3 through Virtual Desktop on Windows",
        ),
    ],
)

# ---------------------------------------------------------------- SKETCH tab (contextual)
SKETCH_CREATE = group(
    "k_create",
    "CREATE",
    ["Circle", "Line", "Spline", "2-Point Rectangle", "Mirror", "Sketch Dimension"],
    [
        item("Line", "Fission180_SketchLine", "sk_line", "L"),
        item("Midpoint Line", "Fission180_SketchMidpointLine", "sk_line_mid"),
        sub(
            "Rectangle",
            [
                item("2-Point Rectangle", "Sketcher_CreateRectangle", "sk_rect_2pt", "R"),
                item("3-Point Rectangle", "Fission180_SketchRectangle3Point", "sk_rect_3pt"),
                item("Center Rectangle", "Sketcher_CreateRectangle_Center", "sk_rect_center"),
            ],
            "sk_rectangle",
        ),
        sub(
            "Circle",
            [
                item("Center Diameter Circle", "Sketcher_CreateCircle", "sk_circle_center", "C"),
                item("2-Point Circle", "Fission180_SketchCircle2Point", "sk_circle_2pt"),
                item("3-Point Circle", "Sketcher_Create3PointCircle", "sk_circle_3pt"),
                item("2-Tangent Circle", "Fission180_SketchCircle2Tangent", "sk_circle_2tan"),
                item("3-Tangent Circle", "Fission180_SketchCircle3Tangent", "sk_circle_3tan"),
            ],
            "sk_circle",
        ),
        sub(
            "Arc",
            [
                item(
                    "3-Point Arc",
                    ("Fission180_SketchArc3Point", "Sketcher_Create3PointArc"),
                    "sk_arc_3pt",
                ),
                item("Center Point Arc", "Sketcher_CreateArc", "sk_arc_center"),
                item("Tangent Arc", "Fission180_SketchTangentArc", "sk_arc_tangent"),
            ],
            "sk_arc",
        ),
        sub(
            "Polygon",
            [
                item("Circumscribed Polygon", "Fission180_PolygonCircumscribed", "sk_poly_circ"),
                item("Inscribed Polygon", "Fission180_PolygonInscribed", "sk_poly_insc"),
                item("Edge Polygon", "Fission180_SketchPolygonEdge", "sk_poly_edge"),
            ],
            "sk_polygon",
        ),
        item("Ellipse", "Sketcher_CreateEllipseByCenter", "sk_ellipse"),
        sub(
            "Slot",
            [
                item(
                    "Center to Center Slot",
                    ("Fission180_SketchSlotCenter", "Sketcher_CreateSlot"),
                    "sk_slot_cc",
                ),
                item("Overall Slot", "Fission180_SketchSlotOverall", "sk_slot_overall"),
                item("Center Point Slot", "Fission180_SketchSlotCenterPoint", "sk_slot_cp"),
                item("Three Point Arc Slot", "Fission180_SketchSlotArc3Point", "sk_slot_arc3"),
                item("Center Point Arc Slot", "Sketcher_CreateArcSlot", "sk_slot_arccp"),
            ],
            "sk_slot",
        ),
        sub(
            "Spline",
            [
                item(
                    "Fit Point Spline",
                    ("Fission180_SketchFitSpline", "Sketcher_CreateBSplineByInterpolation"),
                    "sk_spline_fit",
                ),
                item("Control Point Spline", "Sketcher_CreateBSpline", "sk_spline_ctrl"),
            ],
            "sk_spline",
        ),
        item("Conic Curve", "Fission180_SketchConic", "sk_conic"),
        item("Point", "Sketcher_CreatePoint", "sk_point"),
        item("Text", "Fission180_SketchText", "sk_text"),
        SEP,
        item("Mirror", "Fission180_SketchMirror", "sk_mirror"),
        item("Circular Pattern", "Fission180_SketchCircularPattern", "sk_pattern_circ"),
        item("Rectangular Pattern", "Fission180_SketchRectangularPattern", "sk_pattern_rect"),
        SEP,
        sub(
            "Project / Include",
            [
                item("Project", "Fission180_SketchProject", "sk_project", "P"),
                item(
                    "Intersect",
                    ("Fission180_SketchIntersect", "Sketcher_Intersection"),
                    "sk_intersect",
                ),
                item("Include 3D Geometry", "Fission180_SketchInclude3D", "sk_project"),
                item("Project to Surface", "Fission180_SketchProjectToSurface", "sk_project"),
                item("Spun Profile", "Fission180_SketchSpunProfile", "sk_spun"),
                item(
                    "Isoparametric Curve", "Fission180_SketchIsoparametricCurve", "isocurve"
                ),  # owner: surface-3
                item("Intersection Curve", "Fission180_SketchIntersectionCurve", "sk_intersect"),
            ],
        ),
        item("Fit Curves to Mesh Section", "Fission180_SketchFitSection", "mesh_section"),
        item(
            "Sketch Dimension",
            ("Fission180_SketchDimension", "Sketcher_Dimension"),
            "sk_dimension",
            "D",
        ),
    ],
)
SKETCH_MODIFY = group(
    "k_modify",
    "MODIFY",
    ["Fillet", "Trim", "Offset", "Extend"],
    [
        item("Fillet", ("Fission180_SketchFillet", "Sketcher_CreateFillet"), "sk_fillet"),
        item("Chamfer", ("Fission180_SketchChamfer", "Sketcher_CreateChamfer"), "sk_chamfer"),
        item("Offset", "Fission180_SketchOffset", "sk_offset", "O"),
        item("Trim", ("Fission180_SketchTrim", "Sketcher_Trimming"), "sk_trim", "T"),
        item("Extend", ("Fission180_SketchExtend", "Sketcher_Extend"), "sk_extend"),
        item("Break", ("Fission180_SketchBreak", "Sketcher_Split"), "sk_break"),
        item("Sketch Scale", "Fission180_SketchScale", "sk_scale"),
        item("Move/Copy", "Fission180_SketchMove", "sk_move", "M"),
        SEP,
        # Fusion's sketch MODIFY menu ends with Change Parameters too (wave 7, shell)
        _same(SOLID_MODIFY, "Change Parameters"),
    ],
)
SKETCH_CONSTRAINTS = group(
    "k_constraints",
    "CONSTRAINTS",
    ["Fix/Unfix", "Coincident", "Tangent", "Equal", "Parallel", "Perpendicular"],
    [
        item("Coincident", "Fission180_SketchCoincident", "c_coincident"),
        item("Collinear", "Fission180_SketchCollinear", "c_collinear"),
        item("Concentric", "Fission180_SketchConcentric", "c_concentric"),
        item("Midpoint", "Fission180_SketchMidpoint", "c_midpoint"),
        item("Fix/Unfix", "Fission180_SketchFix", "c_fix"),
        item("Parallel", "Fission180_SketchParallel", "c_parallel"),
        item("Perpendicular", "Fission180_SketchPerpendicular", "c_perpendicular"),
        item("Horizontal/Vertical", "Fission180_SketchHorizontalVertical", "c_horizontal"),
        item("Tangent", "Fission180_SketchTangent", "c_tangent"),
        item("Curvature", "Fission180_SketchCurvature", "c_smooth"),
        item("Equal", "Fission180_SketchEqual", "c_equal"),
        item("Symmetry", "Fission180_SketchSymmetry", "c_symmetric"),
        SEP,
        item("AutoConstrain", "Fission180_SketchAutoConstrain", "c_auto"),
    ],
)
FINISH_SKETCH = group(
    "k_finish",
    "FINISH SKETCH",
    ["Finish Sketch"],
    [
        item("Finish Sketch", "Fission180_FinishSketch", "finish_sketch"),
        item("Finish with AutoConstrain", "Fission180_FinishAutoConstrain", "finish_sketch"),
        item("Toggle Construction", "Sketcher_ToggleConstruction", "sk_line", "X"),
    ],
)

# ---------------------------------------------------------------- DRAWING tab (contextual)
# Fusion's DRAWING workspace toolbar (Autodesk "Drawing workspace reference"); it shows
# while a drawing's tab is the active one (drawing_ui.py), like the SKETCH tab.
DRAWING_CREATE = group(
    "d_create",
    "CREATE",
    ["Base View", "Projected View", "Section View", "Detail View"],
    [
        item(
            "Base View",
            "Fission180_DrawingBaseView",
            "dw_base_view",
            note="The first view of the design: orientation, style and scale; click to place it.",
        ),
        item(
            "Projected View",
            "Fission180_DrawingProjectedView",
            "dw_projected_view",
            note="Move round the base view and click: top, side and isometric views.",
        ),
        item(
            "Auxiliary View",
            "Fission180_DrawingAuxiliaryView",
            "dw_projected_view",
            note="Click a slanted edge of a view, then place a view square to it.",
        ),
        item(
            "Section View",
            "Fission180_DrawingSectionView",
            "dw_section_view",
            note="Click a view, draw the cut line with two clicks, then place the section.",
        ),
        item(
            "Detail View",
            "Fission180_DrawingDetailView",
            "dw_detail_view",
            note="Click the centre and the size of a circle on a view, then place it larger.",
        ),
        item(
            "Break View",
            "Fission180_DrawingBreakView",
            "dw_break_view",
            note="Click a long view, then the two ends of the part to leave out.",
        ),
        item(
            "Create Sketch",
            "Fission180_DrawingSketch",
            "sketch_create",
            note="Lines, rectangles, circles and texts of your own on the sheet or on a view.",
        ),
        SEP,
        item(
            "Breakout Section View",
            "Fission180_DrawingBreakoutView",
            "dw_section_view",
            note="Click a view, then a closed boundary around what should show inside.",
        ),
        item(
            "Exploded View",
            "Fission180_DrawingExplodedView",
            "dw_base_view",
            note="A view of an animation storyboard's end: the design taken apart.",
        ),
    ],
)
DRAWING_MODIFY = group(
    "d_modify",
    "MODIFY",
    ["Delete"],
    [
        item(
            "Edit View", "Fission180_DrawingEditView", "dw_base_view", note="Or double-click a view"
        ),
        item(
            "Title Block",
            "Fission180_DrawingTitleBlock",
            "dw_title_block",
            note="Or double-click the title block",
        ),
        item(
            "Title Block Layout",
            "Fission180_DrawingTitleBlockLayout",
            "dw_title_block",
            note="The title block's fields: where they are, how big; save it as a template.",
        ),
        item(
            "Document Settings",
            "Fission180_DrawingDocumentSettings",
            "dw_title_block",
            note="Or right-click a sheet's tab, or the drawing in the browser",
        ),
        SEP,
        item(
            "Move",
            "Fission180_DrawingMove",
            "move",
            note="Pick views, tables, text or balloons, then two points (or drag a view).",
        ),
        item(
            "Rotate",
            "Fission180_DrawingRotate",
            "move",
            note="Pick views, then type the angle.",
        ),
        item("Delete", "Fission180_DrawingDelete", "delete", "Del"),
    ],
)
DRAWING_GEOMETRY = group(
    "d_geometry",
    "GEOMETRY",
    ["Center Mark", "Centerline"],
    [
        item("Centerline", "Fission180_DrawingCenterline", "dw_centerline"),
        item("Center Mark", "Fission180_DrawingCenterMark", "dw_center_mark"),
        item(
            "Center Mark Pattern",
            "Fission180_DrawingCenterMarkPattern",
            "dw_center_mark",
            note="Click the holes of a pattern, Enter: marks and the line or circle through them.",
        ),
        item(
            "Edge Extension",
            "Fission180_DrawingEdgeExtension",
            "dw_centerline",
            note="Click two edges: they reach to where they would meet (a rounded corner).",
        ),
    ],
)
DRAWING_DIMENSIONS = group(
    "d_dimensions",
    "DIMENSIONS",
    ["Dimension"],
    [
        item(
            "Dimension",
            "Fission180_DrawingDimension",
            "dw_dimension",
            "D",
            note="Pick an edge, a circle or two things; the right kind of dimension follows.",
        ),
        SEP,
        item("Linear Dimension", "Fission180_DrawingLinearDimension", "dw_dimension"),
        item("Aligned Dimension", "Fission180_DrawingAlignedDimension", "dw_dimension"),
        item("Angular Dimension", "Fission180_DrawingAngularDimension", "dw_dimension"),
        item("Radius Dimension", "Fission180_DrawingRadiusDimension", "dw_dimension"),
        item("Diameter Dimension", "Fission180_DrawingDiameterDimension", "dw_dimension"),
        item("Arc Length Dimension", "Fission180_DrawingArcLengthDimension", "dw_dimension"),
        SEP,
        item(
            "Ordinate Dimension",
            "Fission180_DrawingOrdinateDimension",
            "dw_dimension",
            note="Click the origin, then each point and where its value goes.",
        ),
        item(
            "Baseline Dimension",
            "Fission180_DrawingBaselineDimension",
            "dw_dimension",
            note="Click a dimension, then more points: each one from the same start.",
        ),
        item(
            "Chain Dimension",
            "Fission180_DrawingChainDimension",
            "dw_dimension",
            note="Click a dimension, then more points: each one from the point before.",
        ),
        SEP,
        item(
            "Arrange Dimensions",
            "Fission180_DrawingArrangeDimensions",
            "dw_dimension",
            note="Click the dimension that stays, then the ones to space evenly from it.",
        ),
        item(
            "Edit Dimension",
            "Fission180_DrawingEditDimension",
            "dw_dimension",
            note="Or double-click a dimension: text, tolerance, fits, basic, reference.",
        ),
    ],
)
DRAWING_TEXT = group(
    "d_text",
    "TEXT",
    ["Text"],
    [
        item("Text", "Fission180_DrawingText", "dw_text", note="Click two corners, then type."),
        item(
            "Leader",
            "Fission180_DrawingLeader",
            "dw_text",
            note="Click an edge, then where the text goes; type the text.",
        ),
        item(
            "Hole and Thread Note",
            "Fission180_DrawingHoleNote",
            "dw_text",
            note="Click a hole's edge, then where the note goes: size, depth, thread, count.",
        ),
        item(
            "Bend Note",
            "Fission180_DrawingBendNote",
            "dw_text",
            note="Click bend centre lines of a flat pattern view: direction, angle and radius.",
        ),  # owner: sm-flat
    ],
)
DRAWING_SYMBOLS = group(
    "d_symbols",
    "SYMBOLS",
    ["Surface Texture"],
    [
        item("Surface Texture", "Fission180_DrawingSurfaceTexture", "dw_symbol"),
        item(
            "Feature Control Frame",
            "Fission180_DrawingFeatureControlFrame",
            "dw_symbol",
            note="GD&T: characteristic, tolerance and datums; click an edge, then the place.",
        ),
        item("Datum Identifier", "Fission180_DrawingDatumIdentifier", "dw_symbol"),
        item(
            "Welding Symbol",
            "Fission180_DrawingWeldingSymbol",
            "dw_symbol",
            note="Click the joint's edge, then the line's start: type, side, size, length.",
        ),
        item(
            "Revision Marker",
            "Fission180_DrawingRevisionMarker",
            "dw_symbol",
            note="Click next to what changed: a triangle with the revision's letter.",
        ),
        item(
            "Revision Cloud",
            "Fission180_DrawingRevisionCloud",
            "dw_symbol",
            note="Click two corners round what changed: a cloud with the revision's letter.",
        ),
    ],
)
DRAWING_TABLES = group(
    "d_tables",
    "TABLES",
    ["Table", "Balloon"],
    [
        item(
            "Table",
            "Fission180_DrawingTable",
            "dw_table",
            note="A parts list of the components a view shows, with balloons.",
        ),
        item(
            "Parts List",
            "Fission180_DrawingPartsList",
            "dw_table",
            note="The components a view shows, numbered, with a balloon on each.",
        ),
        item(
            "Bend Table",
            "Fission180_DrawingBendTable",
            "dw_table",
            note="The bends of a flat pattern view, with their identifiers.",
        ),  # owner: sm-flat
        item(
            "Hole Table",
            "Fission180_DrawingHoleTable",
            "dw_table",
            note="Click a view, the origin, then the place: every hole with a tag, X, Y, size.",
        ),
        item(
            "Configuration Table",
            "Fission180_DrawingConfigurationTable",
            "dw_table",
            note="A row for each configuration, with the columns you pick (a tabulated drawing).",
        ),
        item(
            "Revision Table",
            "Fission180_DrawingRevisionTable",
            "dw_table",
            note="The sheet's revisions in its top right corner: type what changed, when, by whom.",
        ),
        item(
            "Balloon",
            "Fission180_DrawingBalloon",
            "dw_balloon",
            note="Click a component on a view, then where the balloon goes.",
        ),
        item(
            "Renumber",
            "Fission180_DrawingRenumber",
            "dw_balloon",
            note="Type the number, click the balloon that gets it; the parts list sorts.",
        ),
        item(
            "Align Balloons",
            "Fission180_DrawingAlignBalloons",
            "dw_balloon",
            note="Click balloons, Enter, click where their line goes.",
        ),
    ],
)
DRAWING_EXPORT = group(
    "d_export",
    "EXPORT",
    ["Export PDF", "Export DXF"],
    [
        item("Print", "Fission180_DrawingPrint", "dw_print", "Ctrl+P"),
        item("Export PDF", "Fission180_DrawingExportPDF", "dw_export_pdf"),
        item("Export DXF", "Fission180_DrawingExportDXF", "dw_export_dxf"),
        item(
            "Export DWG",
            "Fission180_DrawingExportDWG",
            "export",
            note="Needs a DWG converter program on this computer; a DXF otherwise.",
        ),
        item(
            "Export CSV",
            "Fission180_DrawingExportCSV",
            "export",
            note="The parts list (or a bend table) as a file for a spreadsheet.",
        ),
    ],
)

# -- SIMULATION workspace (beta 3, outline 7.18) ------------------------------------------------
# Fusion's SETUP and RESULTS tabs (docs/fission180/dev/research/fusion-simulation.md, 3.1 and 5.13;
# group order partly a guess there). Scaffold: every command None (greyed) until its builder
# wires it; "# owner:" says who. Entries Fusion has that Fission 180 will not build in beta 3 keep
# None and say so in their note.
SIM_ICON = "workspace_simulation"  # placeholder until sim-ui / sim-results draw their icons
_SIM_LATER = "Not in Fission 180 yet"
SIM_STUDY = group(
    "sim_study",
    "STUDY",
    ["New Simulation Study"],
    [
        item("New Simulation Study", "Fission180_SimNewStudy", "sim_new_study"),  # owner: sim-ui
    ],
)
SIM_SIMPLIFY = group(
    "sim_simplify",
    "SIMPLIFY",
    ["Simplify"],
    [
        item("Simplify", "Fission180_SimSimplify", "sim_simplify"),
        item("Replace with Primitives", "Fission180_SimReplacePrimitives", "sim_primitives"),
    ],
)
SIM_MATERIALS = group(
    "sim_materials",
    "MATERIALS",
    ["Study Materials"],
    [
        item("Study Materials", "Fission180_SimStudyMaterials", "sim_materials"),  # owner: sim-ui
        item(
            "Manage Physical Materials", ("Fission180_ManageMaterials", "Material_Edit"), "material"
        ),
    ],
)
SIM_CONSTRAINTS = group(
    "sim_constraints",
    "CONSTRAINTS",
    ["Structural Constraints"],
    [
        item("Structural Constraints", "Fission180_SimConstraints", "sim_constraints"),  # sim-ui
        SEP,
        item("Bolt Connector", "Fission180_SimBoltConnector", "sim_bolt"),
        item("Rigid Body Connector", "Fission180_SimRigidConnector", "sim_rigid_connector"),
        SEP,
        item("Rigid Bodies", "Fission180_SimRigidBodies", "sim_rigid_bodies"),
        item("Prescribed Translation", "Fission180_SimPrescribedTranslation", "sim_translation"),
        item("Prescribed Rotation", "Fission180_SimPrescribedRotation", "sim_rotation"),
    ],
)
SIM_LOADS = group(
    "sim_loads",
    "LOADS",
    ["Structural Loads"],
    [
        item("Structural Loads", "Fission180_SimLoads", "sim_loads"),  # owner: sim-ui
        item("Thermal Loads", "Fission180_SimThermalLoads", "sim_heat_flux"),
        item("Injection Locations", "Fission180_SimInjectionLocations", "sim_injection"),
        item(
            "Toggle Gravity On/Off",
            "Fission180_SimGravity",
            "sim_gravity",
            toggle="simulation_ui:gravity_on",
        ),  # owner: sim-ui
        SEP,
        item("Linear Global Load", "Fission180_SimLinearLoad", "sim_global_linear"),
        item("Angular Global Load", "Fission180_SimAngularLoad", "sim_global_angular"),
        SEP,
        item("Point Mass (Auto)", "Fission180_SimPointMassAuto", "sim_point_mass_auto"),
        item("Point Mass (Manual)", "Fission180_SimPointMassManual", "sim_point_mass_manual"),
        SEP,
        item("Initial Linear Velocity", "Fission180_SimLinearVelocity", "sim_linear_velocity"),
        item("Initial Angular Velocity", "Fission180_SimAngularVelocity", "sim_angular_velocity"),
        item("Drop Test", "Fission180_SimDropTest", "sim_drop_test"),
    ],
)
SIM_COOLING = group(
    "sim_cooling",
    "COOLING",
    ["Cooling"],
    [
        item(
            "Cooling",
            "Fission180_SimCooling",
            "sim_cooling",
            note="Electronics Cooling: heat sources, fans, vents, circuit boards (cooling_ui.py)",
        ),
        item("Airflow Settings", "Fission180_SimAirflow", "sim_airflow"),
    ],
)
# (this group and SIMR_SHAPE show only in a study of their type: simulation_own.show_groups)
SIM_SHAPE = group(
    "sim_shape",
    "SHAPE OPTIMIZATION",
    ["Preserve Region", "Shape Criteria"],
    [
        item("Preserve Region", "Fission180_SimPreserveRegion", "sim_preserve"),
        item("Symmetry", "Fission180_SimShapeSymmetry", "sim_shape_symmetry"),
        item("Shape Criteria", "Fission180_SimShapeCriteria", "sim_shape_criteria"),
    ],
)
SIM_CONTACTS = group(
    "sim_contacts",
    "CONTACTS",
    ["Automatic Contacts"],
    [
        item("Automatic Contacts", "Fission180_SimAutoContacts", "sim_contacts"),  # owner: sim-ui
        item("Manual Contacts", "Fission180_SimManualContacts", "sim_manual_contacts"),
        item(
            "Contact Manager", "Fission180_SimContactManager", "sim_contact_manager"
        ),  # owner: sim-ui
    ],
)
SIM_DISPLAY = group(
    "sim_display",
    "DISPLAY",
    ["DOF View"],
    [
        item(
            "DOF View", "Fission180_SimDOFView", "sim_dof", toggle="simulation_ui:dof_on"
        ),  # owner: sim-ui
        item(
            "Show Mesh",
            "Fission180_SimShowMesh",
            "sim_mesh",
            toggle="simulation_solve_dialog:mesh_shown",
        ),  # owner: sim-ui
    ],
)
SIM_MANAGE = group(
    "sim_manage",
    "MANAGE",
    ["Settings"],
    [
        item("Settings", "Fission180_SimSettings", "sim_settings"),  # owner: sim-ui
        item("Local Mesh Control", "Fission180_SimLocalMesh", "sim_local_mesh"),  # owner: sim-ui
        item("Load Case Attributes", "Fission180_SimAttributes", "sim_attributes"),  # sim-ui
        item("Process Settings", "Fission180_SimProcessSettings", "sim_process"),
    ],
)
SIM_SOLVE = group(
    "sim_solve",
    "SOLVE",
    ["Pre-check", "Solve"],
    [
        item("Setup Summary", "Fission180_SimSetupSummary", "sim_precheck"),
        item("Pre-check", "Fission180_SimPrecheck", "sim_precheck"),  # owner: sim-ui
        item("Solve", "Fission180_SimSolve", "sim_solve"),  # owner: sim-ui
        item("Solve Configurations", "Fission180_SimSolveConfigurations", "sim_solve_configurations"),
        item("Generate Mesh", "Fission180_SimGenerateMesh", "sim_mesh"),  # owner: sim-ui
        item("Job Status", "Fission180_SimJobStatus", "sim_job_status"),  # owner: sim-ui
    ],
)
SIM_SOLVE["one"] = "Solve"  # (the icon that stays on a narrow window)
# The right-click marking menu in the SIMULATION workspace (Fusion's offers the setup's
# commands there, not the design's; the places are Fission 180's choice). No Delete: in
# SIMULATION the design is not changed (a study item is deleted from the browser).
# owner: sim-ui (simulation_ui.open_marking_menu)
SIM_MARKING_MENU = [
    item("Repeat", "__repeat__", "compute"),
    item("Study Materials", "Fission180_SimStudyMaterials", "sim_materials"),
    item("Structural Loads", "Fission180_SimLoads", "sim_loads"),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item("Structural Constraints", "Fission180_SimConstraints", "sim_constraints"),
    item("Pre-check", "Fission180_SimPrecheck", "sim_precheck"),
    item("Solve", "Fission180_SimSolve", "sim_solve"),
    item("Settings", "Fission180_SimSettings", "sim_settings"),
]
SIM_MARKING_LIST = [
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
    item("Generate Mesh", "Fission180_SimGenerateMesh", "sim_mesh"),
    item("Local Mesh Control", "Fission180_SimLocalMesh", "sim_local_mesh"),
    item("DOF View", "Fission180_SimDOFView", "sim_dof"),
    SEP,
    item("Hide", "Std_HideSelection", "nav_display"),
    item("Show All", ("Fission180_ShowAll", "Std_ShowObjects"), "nav_display"),
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item("Look At", ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item("Set Orbit Center", "Fission180_SetOrbitCenter", "orbit_center"),
    item("Reset Orbit Center", "Fission180_ResetOrbitCenter", "orbit_center"),
]
# The right-click ring while the RESULTS tab shows (sim QA): the result tools Fusion offers
# there instead of SETUP's (simulation_ui.open_marking_menu picks it by the tab)
SIMR_MARKING_MENU = [
    item("Repeat", "__repeat__", "compute"),
    item("Surface Probes", "Fission180_SimResultsProbes", "simr_probe"),
    item(
        "Show Min/Max",
        "Fission180_SimResultsMinMax",
        "simr_minmax",
        toggle="simulation_results_ui:minmax_on",
    ),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item(
        "Animate",
        "Fission180_SimResultsAnimate",
        "simr_animate",
        toggle="simulation_results_ui:animation_on",
    ),
    item("Results Details", "Fission180_SimResultsDetails", "simr_details"),
    item("Finish Results", "Fission180_SimResultsFinish", "simr_finish"),
    item("Report", "Fission180_SimResultsReport", "simr_report"),
]
SIMR_MARKING_LIST = [
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
    item("Slice Plane", "Fission180_SimResultsSlice", "simr_slice"),
    item("Reaction Force", "Fission180_SimResultsReactions", "simr_reaction"),
    item(
        "Show Mesh", "Fission180_SimResultsMesh", "simr_mesh", toggle="simulation_results_ui:mesh_on"
    ),
    SEP,
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item("Look At", ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item("Set Orbit Center", "Fission180_SetOrbitCenter", "orbit_center"),
    item("Reset Orbit Center", "Fission180_ResetOrbitCenter", "orbit_center"),
]
SIMR_SHAPE = group(
    "simr_shape",
    "SHAPE OPTIMIZATION",
    ["Create Body", "Shape Criteria"],
    [
        item("Create Body", "Fission180_SimShapeCreate", "sim_shape_create"),
        item("Create Mesh Body", "Fission180_SimShapeCreateMesh", "sim_shape_create"),
        SEP,
        item("Shape Criteria", "Fission180_SimShapeCriteria", "sim_shape_criteria"),
    ],
)
SIMR_TOOLS = group(
    "simr_tools",
    "RESULT TOOLS",
    ["Animate", "Results Details", "Report"],
    [
        item(
            "Animate",
            "Fission180_SimResultsAnimate",
            "simr_animate",
            toggle="simulation_results_ui:animation_on",
        ),  # owner: sim-results
        item("Results Details", "Fission180_SimResultsDetails", "simr_details"),  # owner: sim-results
        item(
            "Convergence Plot",
            "Fission180_SimResultsConvergence",
            "simr_convergence",
            note="Only for a study solved with adaptive mesh refinement (Settings)",
        ),  # owner: sim-results
        item(
            "Legend Min/Max",
            "Fission180_SimResultsRange",
            "simr_range",
            note="The values the legend's colours run between (not for the safety factor)",
        ),  # owner: sim-results
        item(
            "Compare",
            "Fission180_SimResultsCompare",
            "simr_compare",
            toggle="simulation_results_ui:comparing",
            note="Two to four studies in split views on one colour scale",
        ),  # owner: sim-results
        item("Report", "Fission180_SimResultsReport", "simr_report"),  # owner: sim-results
    ],
)
_SIMR_DEFORM = "simulation_results_ui:deform_"  # owner: sim-results (the ticked scale)
SIMR_DEFORMATION = group(
    "simr_deformation",
    "DEFORMATION",
    [],
    [
        item(
            "Undeformed",
            "Fission180_SimResultsUndeformed",
            "simr_deform_none",
            checked=_SIMR_DEFORM + "undeformed",
        ),
        item(
            "Actual",
            "Fission180_SimResultsActual",
            "simr_deform_actual",
            checked=_SIMR_DEFORM + "actual",
        ),
        item(
            "Adjusted x 0.5",
            "Fission180_SimResultsAdjustedHalf",
            "simr_deform_half",
            checked=_SIMR_DEFORM + "adjusted_half",
        ),
        item(
            "Adjusted",
            "Fission180_SimResultsAdjusted",
            "simr_deform_adjusted",
            checked=_SIMR_DEFORM + "adjusted",
        ),
        item(
            "Adjusted x 2",
            "Fission180_SimResultsAdjusted2",
            "simr_deform_x2",
            checked=_SIMR_DEFORM + "adjusted_2",
        ),
        item(
            "Adjusted x 5",
            "Fission180_SimResultsAdjusted5",
            "simr_deform_x5",
            checked=_SIMR_DEFORM + "adjusted_5",
        ),
    ],
)
SIMR_DISPLAY = group(
    "simr_display",
    "DISPLAY",
    ["Show Mesh"],
    [
        item(
            "Show Mesh",
            "Fission180_SimResultsMesh",
            "simr_mesh",
            toggle="simulation_results_ui:mesh_on",
        ),  # owner: sim-results
        item(
            "Wireframe",
            "Fission180_SimResultsWire",
            "simr_wireframe",
            toggle="simulation_results_ui:wire_on",
        ),
        item(
            "Undeformed Model",
            "Fission180_SimResultsGhost",
            "simr_ghost",
            toggle="simulation_results_ui:ghost_on",
        ),  # owner: sim-results
        item(
            "Loads and Constraints",
            "Fission180_SimResultsLoads",
            "simr_loads",
            toggle="simulation_results_ui:loads_on",
            note="The loads and constraints drawn on the results (with the SETUP tab's glyphs)",
        ),  # owner: sim-results
    ],
)
SIMR_COOLING = group(
    "simr_cooling",
    "COOLING",
    ["Cooling Results"],
    [
        item(
            "Cooling Results",
            "Fission180_SimResultsCooling",
            "simr_cooling",
            note="Electronics Cooling: every part against its limit, fans, vents, the air on a cut (cooling_ui.py)",
        ),
    ],
)
SIMR_INSPECT = group(
    "simr_inspect",
    "INSPECT",
    ["Surface Probes", "Slice Plane"],
    [
        item("Surface Probes", "Fission180_SimResultsProbes", "simr_probe"),  # owner: sim-results
        item(
            "Show Min/Max",
            "Fission180_SimResultsMinMax",
            "simr_minmax",
            toggle="simulation_results_ui:minmax_on",
        ),  # owner: sim-results
        item(
            "Reaction Force",
            "Fission180_SimResultsReactions",
            "simr_reaction",
            note="The force each constraint takes (when the solve worked them out)",
        ),  # owner: sim-results
        item("Slice Plane", "Fission180_SimResultsSlice", "simr_slice"),  # owner: sim-results
        SEP,
        item(
            "Point Probes", "Fission180_SimResultsPointProbes", "simr_point_probe"
        ),  # owner: sim-results
        item("Iso-surface", "Fission180_SimResultsIso", "simr_iso"),  # owner: sim-results
        item(
            "Heat Curve",
            "Fission180_SimResultsHeatCurve",
            "simr_heat_curve",
            note="Fission 180's own: Fusion's Thermal study has no time",
        ),
        item(
            "Shake Curve",
            "Fission180_SimResultsShakeCurve",
            "simr_shake_curve",
            note="Fission 180's own: how far points swing at every frequency",
        ),
        item(
            "Step Curve",
            "Fission180_SimResultsStepCurve",
            "simr_step_curve",
            note="a result or a reaction force over the steps of a nonlinear study",
        ),
        item(
            "Solver Data", "Fission180_SimResultsSolverData", "simr_solver_data"
        ),  # owner: sim-results
        SEP,
        item("Measure", ("Fission180_Measure", "Std_Measure"), "measure"),
    ],
)
SIMR_FINISH = group(
    "simr_finish",
    "FINISH RESULTS",
    ["Finish Results"],
    [
        item("Finish Results", "Fission180_SimResultsFinish", "simr_finish"),  # owner: sim-results
    ],
)

TABS = [
    {
        "id": "solid",
        "title": "SOLID",
        # Fusion's order: CREATE, (AUTOMATE), MODIFY, ASSEMBLE, CONFIGURE, CONSTRUCT,
        # INSPECT, INSERT, SELECT (wave 7: ASSEMBLE stood after INSERT)
        "groups": [
            SOLID_CREATE,
            SOLID_MODIFY,
            ASSEMBLE,
            CONFIGURE,
            CONSTRUCT,
            INSPECT,
            INSERT,
            SELECT,
        ],
    },
    {
        "id": "surface",
        "title": "SURFACE",
        "groups": [
            SURFACE_CREATE,
            SURFACE_MODIFY,
            ASSEMBLE,
            CONFIGURE,
            CONSTRUCT,
            INSPECT,
            INSERT,
            SELECT,
        ],
    },
    {
        "id": "mesh",
        "title": "MESH",
        "groups": [
            MESH_CREATE,
            MESH_PREPARE,
            MESH_MODIFY,
            MESH_CONVERT,
            CONSTRUCT,
            INSPECT,
            SELECT,
        ],
    },
    {
        "id": "sheet_metal",
        "title": "SHEET METAL",
        "groups": [
            SHEET_METAL_CREATE,
            SHEET_METAL_MODIFY,
            ASSEMBLE,
            CONFIGURE,
            CONSTRUCT,
            INSPECT,
            INSERT,
            SELECT,
        ],
    },
    {
        "id": "plastic",
        "title": "PLASTIC",
        "groups": [
            PLASTIC_SETUP,
            PLASTIC_CREATE,
            PLASTIC_MODIFY,
            ASSEMBLE,
            CONFIGURE,
            CONSTRUCT,
            PLASTIC_INSPECT,
            INSERT,
            SELECT,
        ],
    },
    {
        "id": "utilities",
        "title": "UTILITIES",
        "groups": [UTIL_MAKE, UTIL_ADDINS, UTIL_AI, UTIL_FREECAD, UTIL_UTILITY],
    },
    {
        "id": "sketch",
        "title": "SKETCH",
        "contextual": True,
        "groups": [
            SKETCH_CREATE,
            SKETCH_MODIFY,
            SKETCH_CONSTRAINTS,
            INSPECT,
            INSERT,
            SELECT,
            FINISH_SKETCH,
        ],
    },
    {
        "id": "drawing",
        "title": "DRAWING",
        "contextual": True,
        "groups": [
            DRAWING_CREATE,
            DRAWING_MODIFY,
            DRAWING_GEOMETRY,
            DRAWING_DIMENSIONS,
            DRAWING_TEXT,
            DRAWING_SYMBOLS,
            DRAWING_TABLES,
            DRAWING_EXPORT,
        ],
    },
    {
        "id": "mesh_direct",
        "title": "DIRECT MESH EDITING",
        "contextual": True,
        "groups": [MESH_DIRECT_PREPARE, MESH_DIRECT_MODIFY, MESH_DIRECT_SELECT, MESH_DIRECT_FINISH],
    },
    {
        "id": "form",
        "title": "FORM",
        "contextual": True,
        "groups": [
            FORM_CREATE,
            FORM_MODIFY,
            FORM_SYMMETRY,
            FORM_UTILITIES,
            CONSTRUCT,
            INSPECT,
            INSERT,
            SELECT,
            FORM_FINISH,
        ],
    },
    {
        "id": "flat_pattern",
        "title": "FLAT PATTERN",
        "contextual": True,
        "groups": [
            FLAT_PATTERN_MODIFY,
            INSPECT,
            SELECT,
            FLAT_PATTERN_EXPORT,
            FINISH_FLAT_PATTERN,
        ],
    },
    {
        "id": "sim_setup",
        "title": "SETUP",
        "contextual": True,
        "groups": [
            SIM_STUDY,
            SIM_SIMPLIFY,
            SIM_MATERIALS,
            SIM_CONSTRAINTS,
            SIM_LOADS,
            SIM_COOLING,
            SIM_SHAPE,
            SIM_CONTACTS,
            SIM_DISPLAY,
            SIM_MANAGE,
            SIM_SOLVE,
            INSPECT,
            SELECT,
        ],
    },
    {
        "id": "sim_results",
        "title": "RESULTS",
        "contextual": True,
        "groups": [
            SIMR_SHAPE,
            SIMR_TOOLS,
            SIMR_DEFORMATION,
            SIMR_DISPLAY,
            SIM_MANAGE,
            SIMR_COOLING,
            SIMR_INSPECT,
            SELECT,
            SIMR_FINISH,
        ],
    },
]

# -- MANUFACTURE workspace (wave 7, cam: milling on FreeCAD's CAM engine) -----------------------
# Fusion's MILLING tab: SETUP, 2D, 3D, DRILLING, ACTIONS, MANAGE (MULTI-AXIS, and the TURNING,
# ADDITIVE, INSPECTION and FABRICATION tabs, are left out: docs/fission180/parity/
# manufacture.md). Entries Fusion has that FreeCAD's engine cannot make are greyed with why.
# owner: cam (manufacture_ui.py); the tab is added to TABS here, in a block of its own.
CAM_SETUP = group(
    "cam_setup",
    "SETUP",
    ["New Setup"],
    [
        item("New Setup", "Fission180_CamNewSetup", "cam_setup"),
    ],
)
CAM_2D = group(
    "cam_2d",
    "2D",
    ["2D Adaptive Clearing", "2D Pocket", "Face", "2D Contour"],
    [
        item("2D Adaptive Clearing", "Fission180_CamAdaptive2D", "cam_adaptive2d"),
        item("2D Pocket", "Fission180_CamPocket2D", "cam_pocket2d"),
        item("Face", "Fission180_CamFace", "cam_face"),
        item("2D Contour", "Fission180_CamContour2D", "cam_contour2d"),
        item("Slot", "Fission180_CamSlot", "cam_slot"),
        item("Trace", "Fission180_CamTrace", "cam_trace"),
        item("Thread", "Fission180_CamThread", "cam_thread"),
        item("Bore", "Fission180_CamBore", "cam_bore"),
        item("Circular", "Fission180_CamCircular", "cam_circular"),
        item("Engrave", "Fission180_CamEngrave", "cam_engrave"),
        item("2D Chamfer", "Fission180_CamChamfer2D", "cam_chamfer2d"),
    ],
)
CAM_3D = group(
    "cam_3d",
    "3D",
    ["Adaptive Clearing", "Pocket Clearing", "Parallel", "Contour"],
    [
        item("Adaptive Clearing", "Fission180_CamAdaptive3D", "cam_adaptive3d"),
        item("Pocket Clearing", "Fission180_CamPocket3D", "cam_pocket3d"),
        item("Parallel", "Fission180_CamParallel", "cam_parallel"),
        item("Contour", "Fission180_CamContour3D", "cam_contour3d"),
        item("Scallop", "Fission180_CamScallop", "cam_scallop"),
        item("Pencil", "Fission180_CamPencil", "cam_pencil"),
        item("Spiral", "Fission180_CamSpiral", "cam_spiral"),
        item("Radial", "Fission180_CamRadial", "cam_radial"),
    ],
)
CAM_DRILLING = group(
    "cam_drilling",
    "DRILLING",
    ["Drill"],
    [
        item("Drill", "Fission180_CamDrill", "cam_drill"),
    ],
)
CAM_ACTIONS = group(
    "cam_actions",
    "ACTIONS",
    ["Generate", "Simulate", "Post Process"],
    [
        item("Generate", "Fission180_CamGenerate", "cam_generate"),
        item("Simulate", "Fission180_CamSimulate", "cam_simulate"),
        item("Post Process", "Fission180_CamPostProcess", "cam_post"),
        item("NC Program", "Fission180_CamNCProgram", "cam_post"),
        item("Setup Sheet", "Fission180_CamSetupSheet", "cam_sheet"),
    ],
)
CAM_MANAGE = group(
    "cam_manage",
    "MANAGE",
    ["Tool Library"],
    [
        item("Tool Library", "Fission180_CamToolLibrary", "cam_tools"),
    ],
)
TABS.append(
    {
        "id": "cam_milling",
        "title": "MILLING",
        "contextual": True,
        "groups": [
            CAM_SETUP,
            CAM_2D,
            CAM_3D,
            CAM_DRILLING,
            CAM_ACTIONS,
            CAM_MANAGE,
            INSPECT,
            SELECT,
        ],
    }
)
# The right-click marking menu in the MANUFACTURE workspace (manufacture_ui.open_marking_menu):
# the workspace's own commands; nothing that changes the design.
CAM_MARKING_MENU = [
    item("Repeat", "__repeat__", "compute"),
    item("New Setup", "Fission180_CamNewSetup", "cam_setup"),
    item("2D Contour", "Fission180_CamContour2D", "cam_contour2d"),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item("2D Pocket", "Fission180_CamPocket2D", "cam_pocket2d"),
    item("Generate", "Fission180_CamGenerate", "cam_generate"),
    item("Simulate", "Fission180_CamSimulate", "cam_simulate"),
    item("Post Process", "Fission180_CamPostProcess", "cam_post"),
]
CAM_MARKING_LIST = [
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
    item("Face", "Fission180_CamFace", "cam_face"),
    item("Drill", "Fission180_CamDrill", "cam_drill"),
    item("Tool Library", "Fission180_CamToolLibrary", "cam_tools"),
    SEP,
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item("Look At", ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item("Set Orbit Center", "Fission180_SetOrbitCenter", "orbit_center"),
    item("Reset Orbit Center", "Fission180_ResetOrbitCenter", "orbit_center"),
]

# Right-click on a drawing's sheet (drawing_menu_ui.py puts Edit ... of the thing under the mouse
# on top of the list). Which commands Fusion's ring holds there could not be looked up.
DRAWING_MARKING_MENU = [
    item("Repeat", "__repeat__", "compute"),
    item("Dimension", "Fission180_DrawingDimension", "dw_dimension", "D"),
    item("Projected View", "Fission180_DrawingProjectedView", "dw_projected_view"),
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
    item("Text", "Fission180_DrawingText", "dw_text"),
    item("Center Mark", "Fission180_DrawingCenterMark", "dw_center_mark"),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item("Delete", "Fission180_DrawingDelete", "delete", "Del"),
]
DRAWING_MARKING_LIST = [
    item("Arrange Dimensions", "Fission180_DrawingArrangeDimensions", "dw_dimension"),
    item("Create Sketch", "Fission180_DrawingSketch", "sketch_create"),
    item("Move", "Fission180_DrawingMove", "move"),
    item("Base View", "Fission180_DrawingBaseView", "dw_base_view"),
    SEP,
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
]

# -- ANIMATION workspace (wave 7, animation: storyboards, exploded views, Publish Video) --------
# Fusion's ANIMATION toolbar: STORYBOARD, TRANSFORM, ANNOTATION, VIEW, PUBLISH
# (docs/fission180/parity/animation.md). owner: animation (animation_ui.py); the tab is added
# to TABS here, in a block of its own.
ANIM_STORYBOARD = group(
    "anim_storyboard",
    "STORYBOARD",
    ["New Storyboard"],
    [
        item("New Storyboard", "Fission180_AnimNewStoryboard", "anim_storyboard"),
    ],
)
ANIM_TRANSFORM = group(
    "anim_transform",
    "TRANSFORM",
    ["Transform Components", "Auto Explode: One Level", "Auto Explode: All Levels"],
    [
        item("Transform Components", "Fission180_AnimTransform", "anim_transform"),
        item("Restore Home", "Fission180_AnimRestoreHome", "anim_home"),
        SEP,
        item("Auto Explode: One Level", "Fission180_AnimExplodeOne", "anim_explode_one"),
        item("Auto Explode: All Levels", "Fission180_AnimExplodeAll", "anim_explode_all"),
        item("Manual Explode", "Fission180_AnimManualExplode", "anim_explode_manual"),
        SEP,
        item("Show/Hide", "Fission180_AnimShowHide", "anim_showhide"),
    ],
)
ANIM_ANNOTATION = group(
    "anim_annotation",
    "ANNOTATION",
    ["Create Callout"],
    [
        item("Create Callout", "Fission180_AnimCallout", "anim_callout"),
    ],
)
ANIM_VIEW = group(
    "anim_view",
    "VIEW",
    ["View"],
    [
        item(
            "View",
            "Fission180_AnimView",
            "anim_view",
            note="On: orbiting, panning and zooming with the playhead past the scratch zone "
            "is recorded as a View action. Off: the view is yours.",
            toggle="animation_ui:recording",
        ),
    ],
)
ANIM_PUBLISH = group(
    "anim_publish",
    "PUBLISH",
    ["Publish Video"],
    [
        item("Publish Video", "Fission180_AnimPublishVideo", "anim_publish"),
    ],
)
TABS.append(
    {
        "id": "anim_animation",
        "title": "ANIMATION",
        "contextual": True,
        "groups": [
            ANIM_STORYBOARD,
            ANIM_TRANSFORM,
            ANIM_ANNOTATION,
            ANIM_VIEW,
            ANIM_PUBLISH,
            SELECT,
        ],
    }
)
# The right-click marking menu in the ANIMATION workspace (animation_ui.open_marking_menu):
# the workspace's own commands; nothing that changes the design's geometry.
ANIM_MARKING_MENU = [
    item("Repeat", "__repeat__", "compute"),
    item("Transform Components", "Fission180_AnimTransform", "anim_transform"),
    item("Show/Hide", "Fission180_AnimShowHide", "anim_showhide"),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item("Auto Explode: One Level", "Fission180_AnimExplodeOne", "anim_explode_one"),
    item("Restore Home", "Fission180_AnimRestoreHome", "anim_home"),
    item("Create Callout", "Fission180_AnimCallout", "anim_callout"),
    item("Publish Video", "Fission180_AnimPublishVideo", "anim_publish"),
]
ANIM_MARKING_LIST = [
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
    item("Auto Explode: All Levels", "Fission180_AnimExplodeAll", "anim_explode_all"),
    item("Manual Explode", "Fission180_AnimManualExplode", "anim_explode_manual"),
    item("New Storyboard", "Fission180_AnimNewStoryboard", "anim_storyboard"),
    SEP,
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item("Look At", ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item("Set Orbit Center", "Fission180_SetOrbitCenter", "orbit_center"),
    item("Reset Orbit Center", "Fission180_ResetOrbitCenter", "orbit_center"),
]

# -- RENDER workspace (track F: photo-like pictures, docs/fission180/render.md) -------------------
# Fusion's RENDER toolbar: SETUP, IN-CANVAS RENDER, RENDER. owner: render_ui.py; the tab is added
# to TABS here, in a block of its own.
RENDER_SETUP = group(
    "rnd_setup",
    "SETUP",
    ["Appearance", "Scene Settings"],
    [
        item("Appearance", ("Fission180_Appearance", "Std_SetAppearance"), "appearance", "A"),
        item("Scene Settings", "Fission180_RenderScene", "render_scene"),
        item("Lamps", "Fission180_RenderLamps", "render_lamps"),
        item("Decal", "Fission180_Decal", "decal", note="A picture on a face, flat or curved."),
        _same(SOLID_MODIFY, "Texture Map Controls"),
    ],
)
RENDER_CANVAS = group(
    "rnd_canvas",
    "IN-CANVAS RENDER",
    ["In-canvas Render"],
    [
        item("In-canvas Render", "Fission180_RenderCanvas", "render_canvas"),
    ],
)
RENDER_RENDER = group(
    "rnd_render",
    "RENDER",
    ["Render"],
    [
        item("Render", "Fission180_RenderPicture", "render_picture"),
        item("Turntable", "Fission180_RenderTurntable", "render_turntable"),
    ],
)
TABS.append(
    {
        "id": "rnd_render",
        "title": "RENDER",
        "contextual": True,
        "groups": [RENDER_SETUP, RENDER_CANVAS, RENDER_RENDER, SELECT],
    }
)
# The right-click marking menu in the RENDER workspace (render_ui.open_marking_menu)
RENDER_MARKING_MENU = [
    item("Repeat", "__repeat__", "compute"),
    item("Render", "Fission180_RenderPicture", "render_picture"),
    item("Scene Settings", "Fission180_RenderScene", "render_scene"),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item("Appearance", ("Fission180_Appearance", "Std_SetAppearance"), "appearance", "A"),
    item("Decal", "Fission180_Decal", "decal"),
    item("Look At", ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
]
RENDER_MARKING_LIST = [
    item("In-canvas Render", "Fission180_RenderCanvas", "render_canvas"),
    item("Lamps", "Fission180_RenderLamps", "render_lamps"),
    item("Turntable", "Fission180_RenderTurntable", "render_turntable"),
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
    _same(SOLID_MODIFY, "Texture Map Controls"),
    SEP,
    item("Set Orbit Center", "Fission180_SetOrbitCenter", "orbit_center"),
    item("Reset Orbit Center", "Fission180_ResetOrbitCenter", "orbit_center"),
]

# -- GENERATIVE DESIGN workspace (docs/fission180/generative-design.md) ------------------------------
# owner: generative_ui.py. The constraints and loads are the Simulation's own dialogs.
GEN_STUDY = group(
    "gen_study",
    "STUDY",
    ["New Study"],
    [
        item("New Study", "Fission180_GenNewStudy", "gen_new_study"),
        item("Study Settings", "Fission180_GenSettings", "sim_settings"),
    ],
)
GEN_SPACE = group(
    "gen_space",
    "DESIGN SPACE",
    ["Keep", "Avoid"],
    [
        item("Keep", "Fission180_GenKeep", "gen_keep"),
        item("Avoid", "Fission180_GenAvoid", "gen_avoid"),
        item("Starting Shape", "Fission180_GenStart", "gen_start"),
        item("Symmetry", "Fission180_GenSymmetry", "gen_symmetry"),
        SEP,
        item("Preview Space", "Fission180_GenPreviewSpace", "gen_space", toggle="generative_ui:space_on"),
    ],
)
GEN_CONDITIONS = group(
    "gen_conditions",
    "CONDITIONS",
    ["Structural Constraints", "Structural Loads"],
    [
        item("Structural Constraints", "Fission180_GenConstraints", "sim_constraints"),
        item("Structural Loads", "Fission180_GenLoads", "sim_loads"),
        item("New Load Case", "Fission180_GenLoadCase", "sim_loadcase"),
        item("Gravity", "Fission180_GenGravity", "sim_gravity"),
    ],
)
GEN_CRITERIA = group(
    "gen_criteria",
    "CRITERIA",
    ["Objective", "Ways of Making"],
    [
        item("Objective", "Fission180_GenObjective", "gen_objective"),
        item("Ways of Making", "Fission180_GenWays", "gen_ways"),
    ],
)
GEN_MATERIALS = group(
    "gen_materials",
    "MATERIALS",
    ["Study Materials"],
    [
        item("Study Materials", "Fission180_GenMaterials", "sim_materials"),
        item("Manage Physical Materials", ("Fission180_ManageMaterials", "Material_Edit"), "material"),
    ],
)
GEN_GENERATE = group(
    "gen_generate",
    "GENERATE",
    ["Pre-check", "Generate"],
    [
        item("Pre-check", "Fission180_GenPrecheck", "sim_precheck"),
        item("Generate", "Fission180_GenGenerate", "gen_generate"),
    ],
)
GEN_GENERATE["one"] = "Generate"  # (the icon that stays on a narrow window)
GEN_EXPLORE = group(
    "gen_explore",
    "EXPLORE",
    ["Explore"],
    [item("Explore", "Fission180_GenExplore", "gen_explore")],
)
TABS.append(
    {
        "id": "gen_design",
        "title": "GENERATIVE DESIGN",
        "contextual": True,
        "groups": [
            GEN_STUDY, GEN_SPACE, GEN_CONDITIONS, GEN_CRITERIA, GEN_MATERIALS, GEN_GENERATE, GEN_EXPLORE, INSPECT, SELECT,
        ],
    }
)  # fmt: skip
GEN_MARKING_MENU = [  # (generative_ui.open_marking_menu)
    item("Repeat", "__repeat__", "compute"),
    item("Generate", "Fission180_GenGenerate", "gen_generate"),
    item("Structural Loads", "Fission180_GenLoads", "sim_loads"),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item("Structural Constraints", "Fission180_GenConstraints", "sim_constraints"),
    item("Keep", "Fission180_GenKeep", "gen_keep"),
    item("Avoid", "Fission180_GenAvoid", "gen_avoid"),
    item("Explore", "Fission180_GenExplore", "gen_explore"),
]
GEN_MARKING_LIST = [
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
    item("Objective", "Fission180_GenObjective", "gen_objective"),
    item("Ways of Making", "Fission180_GenWays", "gen_ways"),
    item("Study Materials", "Fission180_GenMaterials", "sim_materials"),
    item("Preview Space", "Fission180_GenPreviewSpace", "gen_space"),
    item("Pre-check", "Fission180_GenPrecheck", "sim_precheck"),
    SEP,
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item("Look At", ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
]
# -- ELECTRONICS workspace (docs/fission180/parity/electronics.md, section 2; electronics_ui.py) ---------------
# One tab for each editor; the ribbon shows the one of the window in front. To add a command: write its class
# into the COMMANDS of an electronics_*_ui.py, then put its name here in place of None (a command that is None is shown
# greyed: "not available yet"). `key`: works while that editor is in front, by itself (electronics_ui.EditorTab runs
# the entry with that key), also for a letter that means something else in Design. One entry on one line, so that
# branches join. "big" lists the labels shown as large icons.
ELEC_SCH_SWITCH = group(
    "elec_sch_switch",
    "SWITCH",
    ["Switch to PCB Document", "3D PCB"],
    [
        item("Switch to PCB Document", "Fission180_ElecSwitchPCB", "elec_pcb", "Ctrl+2"),
        item("3D PCB", "Fission180_Elec3DPCB", "elec_pcb3d", note="The board with its parts, in the design's 3D view"),
        SEP,
        item("New Electronics Design", "Fission180_NewElectronicsDesign", "elec_new"),
        item("Import Electronics", "Fission180_ElecImport", "elec_import"),
        item("Export KiCad Project", "Fission180_ElecExportKiCad", "elec_export_kicad"),
        item("Reference a Schematic", None, note="A design holds its schematic itself. Import Electronics brings one in from a file."),
    ],
)
ELEC_SCH_PLACE = group(
    "elec_sch_place",
    "PLACE",
    ["Place Component", "Move"],
    [
        item("Place Component", "Fission180_ElecSchPlace", "elec_place", "A"),
        item("Move", "Fission180_ElecSchMove", "move", "M"),
        item("Insert Electronic Design", None, note="One electronics design cannot stand inside another yet. Copy and Paste takes parts and wires over."),
    ],
)
ELEC_SCH_CONNECT = group(
    "elec_sch_connect",
    "CONNECT",
    ["Net", "Name", "Label", "Junction"],
    [
        item("Net", "Fission180_ElecSchNet", "elec_net", "R"),
        item("Name", "Fission180_ElecSchName", "elec_name", "N"),
        item("Label", "Fission180_ElecSchLabel", "elec_label"),
        item("Junction", "Fission180_ElecSchJunction", "elec_junction"),
        item("No Connect", "Fission180_ElecSchNoConnect", "elec_no_connect"),
        item("Net Breakout", "Fission180_ElecSchNetBreakout", "elec_net_breakout"),
        SEP,
        item("Bus", "Fission180_ElecSchBus", "elec_bus"),
        item("Bus Breakout", "Fission180_ElecSchBusBreakout", "elec_bus_breakout"),
        item("Module", "Fission180_ElecSchModule", "elec_module"),
        item("Port", "Fission180_ElecSchPort", "elec_port"),
    ],
)
ELEC_SCH_MODIFY = group(
    "elec_sch_modify",
    "MODIFY",
    ["Rotate", "Mirror", "Value"],
    [
        item("Rotate", "Fission180_ElecSchRotate", "elec_rotate"),
        item("Mirror", "Fission180_ElecSchMirror", "mirror"),
        item("Align", "Fission180_ElecSchAlign", "elec_align"),
        SEP,
        item("Value", "Fission180_ElecSchValue", "elec_value", "V"),
        item("Attribute", "Fission180_ElecSchAttribute", "elec_attribute"),
        item("Replace", "Fission180_ElecSchReplace", "elec_replace"),
        item("Pin Swap", "Fission180_ElecSchPinSwap", "elec_pin_swap"),
        item("Gate Swap", "Fission180_ElecSchGateSwap", "elec_gate_swap"),
        SEP,
        item("Miter", "Fission180_ElecSchMiter", "elec_miter"),
        item("Split", "Fission180_ElecSchSplit", "elec_split"),
        item("Optimize", "Fission180_ElecSchOptimize", "elec_optimize"),
        item("Renumber Designators", "Fission180_ElecSchRenumber", "elec_renumber"),
        item("Delete", "Fission180_ElecSchDelete", "delete", "Del"),
    ],
)
ELEC_SCH_DOCUMENT = group(
    "elec_sch_document",
    "DOCUMENT",
    ["Line", "Text"],
    [
        item("Line", "Fission180_ElecSchLine", "sk_line"),
        item("Text", "Fission180_ElecSchText", "sk_text", "T"),
        item("Arc", "Fission180_ElecSchArc", "sk_arc"),
        item("Circle", "Fission180_ElecSchCircle", "sk_circle"),
        item("Rectangle", "Fission180_ElecSchRectangle", "sk_rectangle"),
        item("Polygon Shape", "Fission180_ElecSchPolygon", "sk_polygon"),
    ],
)
ELEC_SCH_VALIDATE = group(
    "elec_sch_validate",
    "VALIDATE",
    ["ERC", "Errors"],
    [
        item("ERC", "Fission180_ElecSchERC", "elec_erc", "Ctrl+E"),
        item("Errors", "Fission180_ElecSchErrors", "elec_errors"),
        item("Class", "Fission180_ElecSchClass", "elec_classes"),
    ],
)
ELEC_SCH_SIMULATE = group(
    "elec_sch_simulate",
    "SIMULATE",
    ["Simulate", "Voltage Probe"],
    [
        item("Add Model", "Fission180_ElecSimModel", "elec_model"),
        item("Voltage Probe", "Fission180_ElecSimVoltage", "elec_probe_v"),
        item("Phase Probe", "Fission180_ElecSimPhase", "elec_probe_phase"),
        item("Source Setup", "Fission180_ElecSimSource", "elec_source"),
        item("Simulate", "Fission180_ElecSimulate", "elec_simulate"),
    ],
)
ELEC_SCH_AUTOMATE = group(
    "elec_sch_automate",
    "AUTOMATE",
    ["Run Script"],
    [
        item("Run ULP", None, note="ULP is EAGLE's own script language. Run Script runs Python here."),
        item("Run Script", "Fission180_ElecSchScript", "elec_script"),
    ],
)
ELEC_SCH_LIBRARY = group(
    "elec_sch_library",
    "LIBRARY",
    ["Open Library Manager"],
    [
        item("Open Library Manager", "Fission180_ElecLibrary", "elec_library"),
        item("Update Design from All Libraries", "Fission180_ElecLibUpdateAll", "elec_update"),
    ],
)
ELEC_SCH_SELECT = group(
    "elec_sch_select",
    "SELECT",
    [],
    [
        item("Select", "Fission180_ElecSchSelect", "select"),
        item("Info", "Fission180_ElecSchInfo", "elec_info"),
        item("Show", "Fission180_ElecSchFind", "elec_find"),
        item("Grid Settings", "Fission180_ElecSchGrid", "elec_grid"),
        item("Display Layers", "Fission180_ElecSchLayers", "elec_layers"),
    ],
)
TABS.append(
    {
        "id": "elec_schematic",
        "title": "SCHEMATIC",
        "contextual": True,
        "groups": [
            ELEC_SCH_SWITCH,
            ELEC_SCH_PLACE,
            ELEC_SCH_CONNECT,
            ELEC_SCH_MODIFY,
            ELEC_SCH_DOCUMENT,
            ELEC_SCH_VALIDATE,
            ELEC_SCH_SIMULATE,
            ELEC_SCH_AUTOMATE,
            ELEC_SCH_LIBRARY,
            ELEC_SCH_SELECT,
        ],
    }
)
ELEC_PCB_SWITCH = group(
    "elec_pcb_switch",
    "SWITCH",
    ["Switch to Schematic Document", "Push to 3D PCB", "Update from Schematic"],
    [
        item("Switch to Schematic Document", "Fission180_ElecSwitchSchematic", "elec_schematic", "Ctrl+1"),
        item("Push to 3D PCB", "Fission180_Elec3DPCB", "elec_pcb3d", note="The 3D board follows by itself: this shows it"),
        item("Push to 3D PCB with Options", "Fission180_ElecPush3DOptions", "elec_settings"),
        SEP,
        item("Update from Schematic", "Fission180_ElecPcbUpdate", "elec_update"),
        item("New Electronics Design", "Fission180_NewElectronicsDesign", "elec_new"),
        item("Import Electronics", "Fission180_ElecImport", "elec_import"),
        item("Export KiCad Project", "Fission180_ElecExportKiCad", "elec_export_kicad"),
        item("Reference a PCB", None, note="A design holds its board itself. Import Electronics brings one in from a file."),
    ],
)
ELEC_PCB_PLACE = group(
    "elec_pcb_place",
    "PLACE",
    ["Board Shape", "Move"],
    [
        item("Board Shape", "Fission180_ElecPcbShape", "elec_board_shape"),
        item("Move", "Fission180_ElecPcbMove", "move", "M"),
        item("Hole", "Fission180_ElecPcbHole", "elec_hole", "H"),
        item("Lock", "Fission180_ElecPcbLock", "elec_lock"),
        item("Lock All", "Fission180_ElecPcbLockAll", "elec_lock_all"),
    ],
)
ELEC_PCB_ROUTE = group(
    "elec_pcb_route",
    "ROUTE",
    ["Route Manual", "Via", "Ratsnest"],
    [
        item("Route Manual", "Fission180_ElecPcbRoute", "elec_route", "R"),
        item("Route Differential Pair", "Fission180_ElecPcbPair", "elec_pair", "Ctrl+R"),
        item("Route Multiple", "Fission180_ElecPcbMultiple", "elec_multiple", "Shift+R"),
        item("Via", "Fission180_ElecPcbVia", "elec_via", "Alt+V"),
        item("Via Stitching", "Fission180_ElecPcbStitch", "elec_stitch"),
        SEP,
        item("Fanout Device", "Fission180_ElecPcbFanout", "elec_fanout"),
        item("Fanout Signal", "Fission180_ElecPcbFanoutNet", "elec_fanout_net"),
        item("Meander", None, note="Traces are not lengthened by themselves yet. Route Differential Pair shows the lengths; draw the bends with Route Manual."),
        item("Ratsnest", "Fission180_ElecPcbRatsnest", "elec_ratsnest"),
    ],
)
ELEC_PCB_QUICK = group(
    "elec_pcb_quick",
    "QUICK ROUTE",
    ["Autorouter"],
    [
        item("QuickRoute Airwire", "Fission180_ElecPcbQuickWire", "elec_quick_wire"),
        item("QuickRoute Signal", "Fission180_ElecPcbQuickNet", "elec_quick_net"),
        item("QuickRoute Multiple", "Fission180_ElecPcbQuickMany", "elec_quick_many"),
        item("QuickRoute Guided", None, note="The router cannot follow a sketched path yet. Route Manual goes where you click and round what is in its way."),
        item("QuickRoute Smooth", None, note="Finished traces are not laid anew yet. Ripup Connected and then QuickRoute Signal finds a fresh way."),
        SEP,
        item("Autorouter", "Fission180_ElecPcbAuto", "elec_autorouter"),
    ],
)
ELEC_PCB_UNROUTE = group(
    "elec_pcb_unroute",
    "UNROUTE",
    ["Ripup"],
    [
        item("Ripup", "Fission180_ElecPcbRipup", "elec_ripup", "U"),
        item("Ripup Connected", "Fission180_ElecPcbRipupNet", "elec_ripup_net"),
        item("Ripup Part to Part", "Fission180_ElecPcbRipupPath", "elec_ripup_path"),
        item("Ripup All", "Fission180_ElecPcbRipupAll", "elec_ripup_all"),
    ],
)
ELEC_PCB_POUR = group(
    "elec_pcb_pour",
    "COPPER POUR",
    ["Copper Pour"],
    [
        item("Copper Pour", "Fission180_ElecPcbPour", "elec_pour"),
        item("Copper Pour from Outline", "Fission180_ElecPcbPourOutline", "elec_pour_outline"),
        item("Copper Pour Cutout", "Fission180_ElecPcbKeepout", "elec_keepout"),
    ],
)
ELEC_PCB_MODIFY = group(
    "elec_pcb_modify",
    "MODIFY",
    ["Rotate", "Flip"],
    [
        item("Rotate", "Fission180_ElecPcbRotate", "elec_rotate"),
        item("Flip", "Fission180_ElecPcbFlip", "elec_flip"),
        item("Align Left", "Fission180_ElecPcbAlignLeft", "elec_align_left"),
        item("Align Right", "Fission180_ElecPcbAlignRight", "elec_align_right"),
        item("Align Top", "Fission180_ElecPcbAlignTop", "elec_align_top"),
        item("Align Bottom", "Fission180_ElecPcbAlignBottom", "elec_align_bottom"),
        item("Align in a Column", "Fission180_ElecPcbAlignColumn", "elec_align_column"),
        item("Align in a Row", "Fission180_ElecPcbAlignRow", "elec_align_row"),
        item("Distribute Across", "Fission180_ElecPcbSpreadX", "elec_spread_x"),
        item("Distribute Down", "Fission180_ElecPcbSpreadY", "elec_spread_y"),
        item("Array", "Fission180_ElecPcbArray", "elec_array"),
        SEP,
        item("Name", "Fission180_ElecPcbName", "elec_name", "N"),
        item("Value", "Fission180_ElecPcbValue", "elec_value", "V"),
        item("Replace", "Fission180_ElecPcbReplace", "elec_replace"),
        SEP,
        item("Miter", "Fission180_ElecPcbMiter", "elec_miter"),
        item("Split", "Fission180_ElecPcbSplit", "elec_split"),
        item("Optimize", "Fission180_ElecPcbOptimize", "elec_optimize"),
        item("Slice", "Fission180_ElecPcbSlice", "elec_slice"),
        item("Delete", "Fission180_ElecPcbDelete", "delete", "Del"),
    ],
)
ELEC_PCB_DOCUMENT = group(
    "elec_pcb_document",
    "DOCUMENT",
    ["Line", "Text"],
    [
        item("Line", "Fission180_ElecPcbLine", "sk_line"),
        item("Text", "Fission180_ElecPcbText", "sk_text", "T"),
        item("Arc", "Fission180_ElecPcbArc", "sk_arc"),
        item("Circle", "Fission180_ElecPcbCircle", "sk_circle"),
        item("Rectangle", "Fission180_ElecPcbRectangle", "sk_rectangle"),
        item("Polygon Shape", "Fission180_ElecPcbPolygon", "elec_polygon"),
        item("Dimension", "Fission180_ElecPcbDimension", "elec_dimension"),
    ],
)
ELEC_PCB_RULES = group(
    "elec_pcb_rules",
    "RULES",
    ["Design Rules", "DRC"],  # (22 icons in all: one too many for a window 1538 wide)
    [
        item("Design Rules", "Fission180_ElecPcbRules", "elec_rules"),
        item("DRC", "Fission180_ElecPcbDrc", "elec_erc", "Ctrl+D"),
        item("Errors", "Fission180_ElecPcbErrors", "elec_errors"),
        item("Net Classes", "Fission180_ElecPcbClasses", "elec_classes"),
        item("Layer Stack Manager", "Fission180_ElecPcbStack", "elec_stack"),
        item("Design Preferences", None, note="There is no window of that name: see Grid Settings, Display Layers and Design Rules."),
    ],
)
ELEC_PCB_MANUFACTURING = group(
    "elec_pcb_manufacturing",
    "MANUFACTURING",
    ["Export Gerber, NC Drill, Assembly and Drawing Outputs"],
    [
        item("CAM Preview", "Fission180_ElecCamPreview", "elec_cam_preview"),
        item("CAM Processor", "Fission180_ElecFabrication", "elec_gerber", note="The window with all files for the board maker"),
        item("Export Gerber, NC Drill, Assembly and Drawing Outputs", "Fission180_ElecFabrication", "elec_gerber"),
        item("Export ODB++", None, note="This format is not written yet. Board makers take the Gerber and drill files as well."),
        SEP,
        item("Bill of Materials", "Fission180_ElecBom", "elec_bom"),
        item("Pick-and-Place List", "Fission180_ElecPositions", "elec_positions"),
    ],
)
ELEC_PCB_LIBRARY = group(
    "elec_pcb_library",
    "LIBRARY",
    ["Open Library Manager"],
    [
        item("Open Library Manager", "Fission180_ElecLibrary", "elec_library"),
        item("Update Design from All Libraries", "Fission180_ElecLibUpdateAll", "elec_update"),
    ],
)
ELEC_PCB_SELECT = group(
    "elec_pcb_select",
    "SELECT",
    ["Select", "View from Below"],
    [
        item("Select", "Fission180_ElecPcbSelect", "select"),
        item("Info", "Fission180_ElecPcbInfo", "elec_info"),
        item("Show", "Fission180_ElecPcbShow", "elec_show"),
        item("Measure", "Fission180_ElecPcbMeasure", "elec_measure"),
        item("Grid Settings", "Fission180_ElecPcbGrid", "elec_grid"),
        item("Display Layers", "Fission180_ElecPcbLayers", "elec_layers"),
        item("View from Below", "Fission180_ElecPcbBelow", "elec_below", "F"),
    ],
)
TABS.append(
    {
        "id": "elec_pcb",
        "title": "2D PCB",
        "contextual": True,
        "groups": [
            ELEC_PCB_SWITCH,
            ELEC_PCB_PLACE,
            ELEC_PCB_ROUTE,
            ELEC_PCB_QUICK,
            ELEC_PCB_UNROUTE,
            ELEC_PCB_POUR,
            ELEC_PCB_MODIFY,
            ELEC_PCB_DOCUMENT,
            ELEC_PCB_RULES,
            ELEC_PCB_MANUFACTURING,
            ELEC_PCB_LIBRARY,
            ELEC_PCB_SELECT,
        ],
    }
)
ELEC_3D_PCB = group(
    "elec_3d_pcb",
    "PCB",
    ["New Electronics Design", "Schematic", "2D PCB"],
    [
        item("New Electronics Design", "Fission180_NewElectronicsDesign", "elec_new"),
        item("Import Electronics", "Fission180_ElecImport", "elec_import"),
        item("Export KiCad Project", "Fission180_ElecExportKiCad", "elec_export_kicad"),
        item("Schematic", "Fission180_ElecSwitchSchematic", "elec_schematic", "Ctrl+1"),
        item("2D PCB", "Fission180_ElecSwitchPCB", "elec_pcb", "Ctrl+2"),
        SEP,
        item("Push to 2D PCB", "Fission180_ElecPush2D", "elec_push2d", note="The 2D board has followed already: this shows it"),
        item("Link to 2D PCB", "Fission180_ElecLinkOutline", "elec_outline_link"),
        item("3D PCB Settings", "Fission180_Elec3DSettings", "elec_settings"),
        item("Re-associate Derived Outline", "Fission180_ElecLinkAgain", "elec_outline_link"),
    ],
)
ELEC_3D_CREATE = group(
    "elec_3d_create",
    "CREATE",
    ["Create Sketch", "PCB Hole", "Create Enclosure from Board"],
    [
        _same(SOLID_CREATE, "Create Sketch"),
        item("PCB Hole", "Fission180_ElecHole3D", "elec_hole"),
        item("Create Enclosure from Board", "Fission180_ElecEnclosure", "elec_enclosure", note="A box and a lid whose cut-outs follow the board (Fission 180's own)"),
    ],
)
ELEC_3D_MODIFY = group(
    "elec_3d_modify",
    "MODIFY",
    ["Move Component", "Flip Component"],
    [
        item("Move Component", "Fission180_ElecMovePart", "elec_part_move"),
        item("Flip Component", "Fission180_ElecFlipPart", "elec_part_flip"),
    ],
)
TABS.append(
    {
        "id": "elec_pcb3d",
        "title": "3D PCB",
        "contextual": True,
        "groups": [ELEC_3D_PCB, ELEC_3D_CREATE, ELEC_3D_MODIFY, ELEC_PCB_MANUFACTURING, INSPECT, SELECT],
    }
)
ELEC_LIB_CREATE = group(
    "elec_lib_create",
    "CREATE",
    ["Create New Component", "Create New Symbol", "Create New Footprint"],
    [
        item("Create New Component", "Fission180_ElecLibComponent", "elec_place"),
        item("Create New Symbol", "Fission180_ElecLibSymbol", "elec_symbol"),
        item("Create New Footprint", "Fission180_ElecLibFootprint", "elec_footprint"),
        item("Create New Package", "Fission180_ElecLibPackage", "elec_package"),
        item("Package Generator", "Fission180_ElecLibGenerator", "elec_package"),
    ],
)
ELEC_LIB_SYMBOL = group(
    "elec_lib_symbol",
    "SYMBOL",
    ["Pin"],
    [
        item("Pin", "Fission180_ElecLibPin", "elec_pin"),
        item("Pin Array", "Fission180_ElecLibPinArray", "elec_array"),
    ],
)
ELEC_LIB_FOOTPRINT = group(
    "elec_lib_footprint",
    "FOOTPRINT",
    ["SMD Pad", "PTH Pad"],
    [
        item("SMD Pad", "Fission180_ElecLibPadSMD", "elec_pad_smd", "P"),
        item("SMD Pad Array", "Fission180_ElecLibPadSMDArray", "elec_array", "Shift+P"),
        item("PTH Pad", "Fission180_ElecLibPadPTH", "elec_pad_pth"),
        item("PTH Pad Array", "Fission180_ElecLibPadPTHArray", "elec_array"),
        item("Hole", "Fission180_ElecLibHole", "elec_hole"),
    ],
)
ELEC_LIB_PACKAGE = group(
    "elec_lib_package",
    "PACKAGE",
    ["Align Package"],
    [
        item("Align Package", "Fission180_ElecLibAlign", "elec_package"),
        item("Finish", None, note="Every step is in the design at once: there is nothing to finish."),
    ],
)
ELEC_LIB_CONNECT = group(
    "elec_lib_connect",
    "CONNECT",
    ["Connect"],
    [
        item("Add Part", None, note="A part has one symbol here. One with several units can be taken in from a KiCad library."),
        item("Connect", "Fission180_ElecLibConnect", "elec_connect"),
        item("New Variant", "Fission180_ElecLibVariant", "elec_replace"),
        item("Prefix", "Fission180_ElecLibPrefix", "elec_name"),
        item("Attribute", "Fission180_ElecLibAttribute", "elec_attribute"),
    ],
)
TABS.append(
    {
        "id": "elec_library",
        "title": "LIBRARY",
        "contextual": True,
        "groups": [ELEC_LIB_CREATE, ELEC_LIB_SYMBOL, ELEC_LIB_FOOTPRINT, ELEC_LIB_PACKAGE, ELEC_LIB_CONNECT],
    }
)
# Fusion's File menu (the application menu), in its order; cloud-only entries (upload,
# share, recover documents) are left out. Shown first by the quick-access Menu button,
# above FreeCAD's own menus (ribbon_ui).
# Fusion's File menu (the app bar's Menu button opens it, FreeCAD's own menus below).
FILE_MENU = [
    item("Home", "Fission180_Home", "qa_home", note="Recent designs, New design, Open"),
    SEP,
    item("New Design", "Fission180_NewDesign", "qa_new", "Ctrl+N"),
    item(
        "New Electronics Design",
        "Fission180_NewElectronicsDesign",
        "elec_new",
        note="A schematic and a circuit board, linked, in this design",
    ),
    item(
        "New Drawing",
        "Fission180_NewDrawing",
        "dw_new",
        note="From Design: views of this design on a sheet",
    ),
    item(
        "New Drawing From Animation",
        "Fission180_NewDrawingFromAnimation",
        "dw_new",
        note="An exploded drawing of one of the design's animation storyboards",
    ),
    item(
        "New Drawing Template",
        "Fission180_NewDrawingTemplate",
        "dw_title_block",
        note="A title block of your own, offered to every new drawing",
    ),
    item("Open", ("Fission180_Open", "Std_Open"), "qa_open", "Ctrl+O"),
    item(
        "Upload",
        "Fission180_Upload",
        "folder",
        note="Copy designs or STEP / IGES files into the folder the Data Panel shows",
    ),
    item("Recover Documents", "Fission180_RecoverDocuments", "document"),
    SEP,
    item("Save", ("Fission180_Save", "Std_Save"), "qa_save", "Ctrl+S"),
    item("Save As", ("Fission180_SaveAs", "Std_SaveAs"), "qa_save"),
    item(
        "Save As Latest",
        "Fission180_SaveAsLatest",
        "qa_save",
        note="An older version, opened from Version History, becomes the newest",
    ),
    item("Version History", "Fission180_VersionHistory", "document"),
    SEP,
    item("Export", ("Fission180_Export", "Std_Export"), "export"),
    item("3D Print", "Fission180_3DPrint", "print_3d"),
    item("Export Everything", "Fission180_ExportEverything", "export_all"),
    item("Export KiCad Project", "Fission180_ElecExportKiCad", "elec_export_kicad", note="The electronics design for KiCad 9 or 10"),
    item("Print", "Fission180_DrawingPrint", "dw_print", "Ctrl+P", note="A drawing's sheets"),
    item("Capture Image", ("Fission180_CaptureImage", "Std_ViewScreenShot"), "canvas"),
    SEP,
    item("Insert Mesh", "Fission180_InsertMesh", "insert_mesh"),
    item("Insert STEP", "Fission180_InsertSTEP", "insert_step"),
    item("Insert SVG", "Fission180_InsertSVG", "insert_svg"),
    item("Insert DXF", "Fission180_InsertDXF", "insert_dxf"),
    item("Canvas", "Fission180_InsertCanvas", "canvas"),
    item("Insert Design", "Fission180_InsertDesign", "insert_component"),
    item("Import Electronics", "Fission180_ElecImport", "elec_import", note="A KiCad or EAGLE design or library into this design"),
    SEP,
    item("Project and Recovery Settings", "Fission180_FilesSettings", "folder"),
    item(
        "Connect a Cloud or NAS",
        "Fission180_ConnectPlace",
        "folder",
        note="Keep designs in your Dropbox, OneDrive, Google Drive or NAS folder",
    ),
    SEP,
    item("AI Panel", "Fission180_AIPanel", "ai_panel", note="Chat, your AIs, AI control on / off"),
    item("Add an AI App", "Fission180_AddAI", "ai", note="Claude Desktop, Gemini CLI, others"),
    item("AI Activity", "Fission180_AIActivity", "ai"),
    item("AI Chat", "Fission180_AIChat", "ai", note="Chat with an AI that builds here"),
    SEP,
    item("FreeCAD Tools", "Fission180_FreeCADTools", "freecad_tools", note="FreeCAD's workbenches"),
]

# Its View submenu (ribbon_ui adds it at the end; kept apart: VR and the Quest have no such panels).
FILE_VIEW_MENU = sub(
    "View",
    [
        item(label, command, None, key, toggle="layout_ui:" + shown)
        for label, command, key, shown in (
            ("Show Data Panel", "Fission180_DataPanel", "Ctrl+Alt+P", "data_panel_shown"),
            ("Show Browser", "Fission180_ToggleBrowser", "Ctrl+Alt+B", "browser_shown"),
            ("Show Text Commands", "Fission180_TextCommands", "Ctrl+Alt+C", "text_commands_shown"),
            (
                "Show Navigation Bar",
                "Fission180_ToggleNavigationBar",
                "Ctrl+Alt+N",
                "navigation_bar_shown",
            ),
            ("Show ViewCube", "Fission180_ToggleViewCube", "Ctrl+Alt+V", "viewcube_shown"),
            ("Show Timeline", "Fission180_ToggleTimeline", None, "timeline_shown"),
        )
    ]
    + [SEP, item("Reset to Default Layout", "Fission180_ResetLayout", None, "Ctrl+Alt+R")],
    "nav_display",
)

# Quick-access buttons at the top left, like Fusion's application bar.
QUICK_ACCESS = [
    item(
        "Home",
        "Fission180_Home",
        "qa_home",
        note="Recent designs, New design, Open (Fusion's Home icon, at the far left)",
    ),
    item(
        "Data Panel",
        "Fission180_DataPanel",
        "folder",
        "Ctrl+Alt+P",
        note="The project folder's designs with thumbnails (Fusion's Data Panel)",
    ),
    item("Menu", "__menu__", "qa_menu", note="All FreeCAD menus"),
    item("New", ("Fission180_NewDesign", "Std_New"), "qa_new", "Ctrl+N"),
    item("Open", ("Fission180_Open", "Std_Open"), "qa_open", "Ctrl+O"),
    item(
        "Save",
        ("Fission180_Save", "Std_Save"),
        "qa_save",
        "Ctrl+S",
        note="Every save is a version: v1, v2, ... with a description",
    ),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
]

# Navigation bar floating at the bottom centre of the 3D view. Orbit is a drop-down with
# Fusion's two orbit modes (the tick shows the current one; orbit_ui.py).
NAV_BAR = [
    sub(
        "Orbit",
        [
            item(
                "Constrained Orbit",
                "Fission180_OrbitConstrained",
                "nav_orbit",
                note="Turns about the up axis and tilts; never rolls",
                checked="orbit_ui:is_constrained",
            ),
            item(
                "Free Orbit",
                "Fission180_OrbitFree",
                "nav_orbit",
                note="Tumbles in any direction, rolling included",
                checked="orbit_ui:is_free",
            ),
        ],
        "nav_orbit",
        note="Shift + middle mouse button",
    ),
    item("Look At", ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    item("Pan", "Fission180_Pan", "nav_pan", note="Drag to move the view (or the middle button)"),
    sub(
        "Zoom",
        [
            item("Zoom", "Fission180_Zoom", "nav_zoom", note="Drag up or down (or the wheel)"),
            item("Zoom Window", "Fission180_ZoomWindow", "nav_zoom_window"),
        ],
        "nav_zoom",
    ),
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    sub(
        "Display Settings",
        [
            sub(
                "Visual Style",
                [
                    item(
                        "Shaded",
                        "Fission180_StyleShaded",
                        "nav_display",
                        checked="display_ui:is_shaded",
                    ),
                    item(
                        "Shaded with Hidden Edges",
                        "Fission180_StyleShadedHidden",
                        "nav_display",
                        checked="display_ui:is_shaded_hidden",
                    ),
                    item(
                        "Shaded with Visible Edges Only",
                        "Fission180_StyleShadedVisible",
                        "nav_display",
                        checked="display_ui:is_shaded_visible",
                    ),
                    item(
                        "Wireframe",
                        "Fission180_StyleWireframe",
                        "nav_display",
                        checked="display_ui:is_wireframe",
                    ),
                    item(
                        "Wireframe with Hidden Edges",
                        "Fission180_StyleWireframeHidden",
                        "nav_display",
                        checked="display_ui:is_wireframe_hidden",
                    ),
                    item(
                        "Wireframe with Visible Edges Only",
                        "Fission180_StyleWireframeVisible",
                        "nav_display",
                        checked="display_ui:is_wireframe_visible",
                    ),
                ],
                "nav_display",
            ),
            sub(
                "Environment",
                [
                    item("Theme", "Fission180_EnvTheme", None, checked="display_ui:is_env_theme"),
                    item(
                        "Photo Booth",
                        "Fission180_EnvPhotoBooth",
                        None,
                        checked="display_ui:is_env_photo_booth",
                    ),
                    item(
                        "River Rubicon",
                        "Fission180_EnvRiverRubicon",
                        None,
                        checked="display_ui:is_env_river_rubicon",
                    ),
                    item(
                        "Dark Sky",
                        "Fission180_EnvDarkSky",
                        None,
                        checked="display_ui:is_env_dark_sky",
                    ),
                    item(
                        "Infinity Pool",
                        "Fission180_EnvInfinityPool",
                        None,
                        checked="display_ui:is_env_infinity_pool",
                    ),
                    item(
                        "Grey Room",
                        "Fission180_EnvGreyRoom",
                        None,
                        checked="display_ui:is_env_grey_room",
                    ),
                    item(
                        "Tranquility Blue",
                        "Fission180_EnvTranquilityBlue",
                        None,
                        checked="display_ui:is_env_tranquility_blue",
                    ),
                    item(
                        "Cool Light",
                        "Fission180_EnvCoolLight",
                        None,
                        checked="display_ui:is_env_cool_light",
                    ),
                    item(
                        "Rim Highlights",
                        "Fission180_EnvRimHighlights",
                        None,
                        checked="display_ui:is_env_rim_highlights",
                    ),
                    item(
                        "Soft Light",
                        "Fission180_EnvSoftLight",
                        None,
                        checked="display_ui:is_env_soft_light",
                    ),
                    item(
                        "Sharp Highlights",
                        "Fission180_EnvSharpHighlights",
                        None,
                        checked="display_ui:is_env_sharp_highlights",
                    ),
                    item(
                        "Warm Light",
                        "Fission180_EnvWarmLight",
                        None,
                        checked="display_ui:is_env_warm_light",
                    ),
                ],
                "nav_display",
            ),
            sub(
                "Effects",
                [
                    item(
                        "Ground Plane",
                        "Fission180_GroundPlane",
                        None,
                        toggle="display_ui:ground_plane_on",
                    ),
                    item(
                        "Ground Shadow",
                        "Fission180_GroundShadow",
                        None,
                        toggle="display_ui:ground_shadow_on",
                    ),
                    item(
                        "Ground Reflection",
                        "Fission180_GroundReflection",
                        None,
                        toggle="display_ui:ground_reflection_on",
                    ),
                    item(
                        "Object Shadow",
                        "Fission180_ObjectShadow",
                        None,
                        toggle="display_ui:object_shadow_on",
                    ),
                    item(
                        "Ambient Occlusion",
                        "Fission180_AmbientOcclusion",
                        None,
                        toggle="display_ui:ambient_occlusion_on",
                    ),
                    item(
                        "Anti-Aliasing",
                        "Fission180_AntiAliasing",
                        None,
                        toggle="display_ui:anti_aliasing_on",
                    ),
                ],
                "nav_display",
            ),
            sub(
                "Object Visibility",
                [
                    item(
                        "Show All", "Fission180_ShowAllObjects", None, toggle="display_ui:all_shown"
                    ),
                    SEP,
                    item(
                        "Origins", "Fission180_ShowOrigins", None, toggle="display_ui:shows_origins"
                    ),
                    item(
                        "Analysis",
                        "Fission180_ShowAnalysis",
                        None,
                        toggle="display_ui:shows_analysis",
                    ),
                    item("Joints", "Fission180_ShowJoints", None, toggle="display_ui:shows_joints"),
                    item(
                        "Joint Origins",
                        "Fission180_ShowJointOrigins",
                        None,
                        toggle="display_ui:shows_joint_origins",
                    ),
                    item(
                        "Sketches",
                        "Fission180_ShowSketches",
                        None,
                        toggle="display_ui:shows_sketches",
                    ),
                    item(
                        "Construction Planes",
                        "Fission180_ShowConstructionPlanes",
                        None,
                        toggle="display_ui:shows_planes",
                    ),
                    item(
                        "Construction Axes",
                        "Fission180_ShowConstructionAxes",
                        None,
                        toggle="display_ui:shows_axes",
                    ),
                    item(
                        "Construction Points",
                        "Fission180_ShowConstructionPoints",
                        None,
                        toggle="display_ui:shows_points",
                    ),
                    item(
                        "Canvases",
                        "Fission180_ShowCanvases",
                        None,
                        toggle="display_ui:shows_canvases",
                    ),
                    item(
                        "Mesh Bodies",
                        "Fission180_ShowMeshBodies",
                        None,
                        toggle="display_ui:shows_meshes",
                    ),
                ],
                "nav_display",
            ),
            sub(
                "Camera",
                [
                    item(
                        "Orthographic",
                        "Fission180_CameraOrthographic",
                        None,
                        checked="display_ui:is_orthographic",
                    ),
                    item(
                        "Perspective",
                        "Fission180_CameraPerspective",
                        None,
                        checked="display_ui:is_perspective",
                    ),
                    item(
                        "Perspective with Ortho Faces",
                        "Fission180_CameraOrthoFaces",
                        None,
                        checked="display_ui:is_ortho_faces",
                    ),
                ],
                "nav_display",
            ),
            item("Ground Plane Offset", "Fission180_GroundPlaneOffset", "nav_display"),
            SEP,
            item(
                "Enter Full Screen",
                "Fission180_FullScreen",
                "nav_fit",
                "Ctrl+Shift+F",
                toggle="layout_ui:full_screen",
            ),
        ],
        "nav_display",
    ),
    sub(
        "Grid and Snaps",
        [
            item("Layout Grid", "Fission180_LayoutGrid", "nav_grid", toggle="grid_ui:layout_grid_on"),
            item(
                "Layout Grid Lock",
                "Fission180_LayoutGridLock",
                "nav_grid",
                toggle="grid_ui:grid_locked",
            ),
            item("Snap to Grid", "Fission180_SnapToGrid", "grid_snap", toggle="grid_ui:snap_on"),
            item("Grid Settings", "Fission180_GridSettings", "nav_grid"),
            SEP,
            item(
                "Incremental Move",
                "Fission180_IncrementalMove",
                "increment",
                toggle="grid_ui:incremental_on",
            ),
            item("Set Increments", "Fission180_SetIncrements", "increment"),
        ],
        "nav_grid",
    ),
    sub(
        "Viewports",
        [
            item(
                "Single View",
                "Fission180_ViewportSingle",
                "view_single",
                checked="viewports_ui:is_single",
            ),
            item(
                "Two Views Horizontal",
                "Fission180_ViewportTwoHorizontal",
                "view_two_h",
                checked="viewports_ui:is_two_h",
            ),
            item(
                "Two Views Vertical",
                "Fission180_ViewportTwoVertical",
                "view_two_v",
                checked="viewports_ui:is_two_v",
            ),
            item(
                "Multiple Views",
                "Fission180_ViewportMultiple",
                "nav_viewports",
                "Shift+1",
                checked="viewports_ui:is_multiple",
            ),
        ],
        "nav_viewports",
    ),
]


# Right-click marking menu: 8 slots around the cursor, clockwise from the top
# (N, NE, E, SE, S, SW, W, NW), then a list underneath. "__repeat__" repeats the
# last command. NOTE: positions are a first guess; confirm against Fusion
# (docs/fission180/parity/ui-shell.md).
MARKING_MENU = [
    item("Repeat", "__repeat__", "compute"),
    item("Delete", ("Fission180_Delete", "Std_Delete"), "delete", "Del"),
    item("Press Pull", "Fission180_PressPull", "press_pull", "Q"),
    item("Undo", "Std_Undo", "qa_undo", "Ctrl+Z"),
    item("Move/Copy", ("Fission180_Move", "Std_TransformManip"), "move", "M"),
    item("Hole", ("Fission180_Hole", "PartDesign_Hole"), "hole", "H"),
    item("Create Sketch", "Fission180_NewSketch", "sketch_create"),
    item("Extrude", "Fission180_Extrude", "extrude", "E"),
]

MARKING_LIST = [
    item("Redo", "Std_Redo", "qa_redo", "Ctrl+Y"),
    item("Fillet", ("Fission180_Fillet", "PartDesign_Fillet"), "fillet", "F"),
    item("Measure", ("Fission180_Measure", "Std_Measure"), "measure", "I"),
    SEP,
    item("Hide", "Std_HideSelection", "nav_display"),
    item("Show All", ("Fission180_ShowAll", "Std_ShowObjects"), "nav_display"),
    item("Fit", ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item("Look At", ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item("Find in Browser", "Fission180_FindInBrowser", "folder"),
    item("Find in Window", "Fission180_FindInWindow", "nav_zoom"),
    item("Select Other", "Fission180_SelectOther", "select_other"),
    SEP,
    item("Set Orbit Center", "Fission180_SetOrbitCenter", "orbit_center"),
    item("Reset Orbit Center", "Fission180_ResetOrbitCenter", "orbit_center"),
]


def iter_items(entries):
    """Every item (not separators or submenus) in a list, depth first."""
    for entry in entries:
        if entry is SEP:
            continue
        if "submenu" in entry:
            yield from iter_items(entry["submenu"])
        else:
            yield entry


def all_items():
    seen = set()
    for tab in TABS:
        for grp in tab["groups"]:
            if id(grp) in seen:
                continue
            seen.add(id(grp))
            yield from iter_items(grp["items"])
    yield from iter_items(QUICK_ACCESS)
    yield from iter_items(NAV_BAR)
    yield from iter_items([e for e in MARKING_MENU if e["command"] != "__repeat__"])
    yield from iter_items(MARKING_LIST)


def find(grp, label):
    """The item (or submenu) with this label in a group, searching submenus too."""
    for entry in grp["items"]:
        if entry is SEP:
            continue
        if entry["label"] == label:
            return entry
        if "submenu" in entry:
            for inner in iter_items(entry["submenu"]):
                if inner["label"] == label:
                    return inner
    return None


def command_names(command):
    """All command names a slot may resolve to (without the #index suffix)."""
    if command is None:
        return ()
    names = (command,) if isinstance(command, str) else tuple(command)
    return tuple(n.split("#")[0] for n in names)
