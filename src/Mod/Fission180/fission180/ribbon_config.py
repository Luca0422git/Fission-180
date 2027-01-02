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

from .i18n import tr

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
    """big: labels of the items shown as large toolbar icons, in order (looked up, never shown: no tr())."""
    return {"id": gid, "title": title, "big": big, "items": items}


INTERIM = "Interim: until Fission 180 has a unified Revolve dialog, cutting is a separate command."  # no-tr

# ---------------------------------------------------------------- SOLID tab
SOLID_CREATE = group(
    "create",
    tr("CREATE"),
    ["Create Sketch", "Create Form", "Extrude", "Revolve", "Hole", "Rectangular Pattern", "Mirror"],  # no-tr
    [
        item(tr("Create Sketch"), "Fission180_NewSketch", "sketch_create"),
        item(
            tr("Create Form"),
            "Fission180_CreateForm",
            "form_create",
            note=tr("Push and pull a body like clay, then turn it into an ordinary body."),
        ),
        item(
            tr("Derive"),
            "Fission180_Derive",
            "derive",
            note=tr("Bodies, sketches, planes and parameters into another design, linked."),
        ),
        SEP,
        item(
            tr("Extrude"),
            "Fission180_Extrude",
            "extrude",
            "E",
            note=tr("Join, cut or new body in one dialog; drag into the part to cut."),
        ),
        item(tr("Revolve"), ("Fission180_Revolve", "PartDesign_Revolution"), "revolve"),
        item(tr("Sweep"), ("Fission180_Sweep", "PartDesign_AdditivePipe"), "sweep"),
        item(tr("Loft"), ("Fission180_Loft", "PartDesign_AdditiveLoft"), "loft"),
        item(tr("Rib"), "Fission180_Rib", "rib"),
        item(tr("Web"), "Fission180_Web", "web"),
        item(tr("Emboss"), "Fission180_Emboss", "emboss"),
        item(
            tr("Text"),
            "Fission180_FaceText",
            "sk_text",
            note=tr("Click a face or plane and type; Finish Sketch, then Extrude or Emboss it."),
        ),
        SEP,
        item(tr("Hole"), ("Fission180_Hole", "PartDesign_Hole"), "hole", "H"),
        item(tr("Thread"), "Fission180_Thread", "thread"),
        SEP,
        item(tr("Box"), ("Fission180_Box", "PartDesign_CompPrimitiveAdditive#0"), "box"),
        item(tr("Cylinder"), ("Fission180_Cylinder", "PartDesign_CompPrimitiveAdditive#1"), "cylinder"),
        item(tr("Sphere"), ("Fission180_Sphere", "PartDesign_CompPrimitiveAdditive#2"), "sphere"),
        item(tr("Torus"), ("Fission180_Torus", "PartDesign_CompPrimitiveAdditive#5"), "torus"),
        item(tr("Coil"), ("Fission180_Coil", "PartDesign_AdditiveHelix"), "coil"),
        item(tr("Gear"), "Fission180_Gear", "gear"),
        item(tr("Pipe"), "Fission180_Pipe", "pipe"),
        item(
            tr("Code"),
            "Fission180_Code",
            "code",
            note=tr("A part written as a short program: its numbers can be changed, later steps go on from it."),
        ),
        SEP,
        sub(
            tr("Pattern"),
            [
                item(
                    tr("Rectangular Pattern"),
                    ("Fission180_RectangularPattern", "PartDesign_LinearPattern"),
                    "pattern_rect",
                ),
                item(
                    tr("Circular Pattern"),
                    ("Fission180_CircularPattern", "PartDesign_PolarPattern"),
                    "pattern_circ",
                ),
                item(tr("Pattern on Path"), "Fission180_PatternOnPath", "pattern_rect"),
            ],
        ),
        item(tr("Mirror"), ("Fission180_Mirror", "PartDesign_Mirrored"), "mirror"),
        SEP,
        item(tr("Thicken"), "Fission180_Thicken", "thicken"),
        item(tr("Boundary Fill"), "Fission180_BoundaryFill", "boundary_fill"),
        SEP,
        item(
            tr("Create Base Feature"),
            "Fission180_CreateBaseFeature",
            "base_feature",
            note=tr("Direct edits kept as one base feature per body, not as single steps."),
        ),
        item(tr("Finish Base Feature"), "Fission180_FinishBaseFeature", "finish_sketch"),
        sub(
            tr("Create PCB"),
            [
                item(tr("Create Associative PCB"), "Fission180_ElecAssociativePCB", "elec_outline_link"),
                item(tr("Create Independent PCB"), "Fission180_ElecIndependentPCB", "elec_board_shape"),
            ],
        ),
        item(tr("Joint Origin"), "Fission180_JointOrigin", "joint_origin"),
    ],
)

SOLID_MODIFY = group(
    "modify",
    tr("MODIFY"),
    ["Press Pull", "Fillet", "Chamfer", "Shell", "Combine", "Split Body", "Scale", "Move/Copy"],  # no-tr
    [
        item(
            tr("Press Pull"),
            "Fission180_PressPull",
            "press_pull",
            "Q",
            note=tr("Faces: push/pull. Edges: fillet. A fillet face: change its radius."),
        ),
        item(tr("Fillet"), ("Fission180_Fillet", "PartDesign_Fillet"), "fillet", "F"),
        item(tr("Chamfer"), ("Fission180_Chamfer", "PartDesign_Chamfer"), "chamfer"),
        SEP,
        item(tr("Shell"), ("Fission180_Shell", "PartDesign_Thickness"), "shell"),
        item(tr("Draft"), ("Fission180_Draft", "PartDesign_Draft"), "draft"),
        item(tr("Scale"), "Fission180_Scale", "scale"),
        item(tr("Combine"), ("Fission180_Combine", "PartDesign_Boolean"), "combine"),
        item(
            tr("Volumetric Lattice"),
            "Fission180_VolumetricLattice",
            "lattice",
            note=tr("Fills a body with a lattice inside a solid skin: a mesh body, for 3D printing."),
        ),
        item(tr("Offset Face"), "Fission180_OffsetFace", "offset_face"),
        item(tr("Replace Face"), "Fission180_ReplaceFace", "replace_face"),
        item(tr("Split Face"), "Fission180_SplitFace", "split_face"),
        item(tr("Split Body"), "Fission180_SplitBody", "split_body"),
        item(tr("Silhouette Split"), "Fission180_SilhouetteSplit", "silhouette_split"),
        SEP,
        item(tr("Move/Copy"), ("Fission180_Move", "Std_TransformManip"), "move", "M"),
        item(tr("Align"), "Fission180_Align", "align"),  # Fusion gives Align no key; A is Appearance
        item(tr("Delete"), ("Fission180_Delete", "Std_Delete"), "delete", "Del"),  # no-tr
        item(tr("Remove", about="takes a body out of the design from this step on"), "Fission180_Remove", "remove"),
        SEP,
        item(tr("Physical Material"), ("Fission180_PhysicalMaterial", "Std_SetMaterial"), "material"),
        item(tr("Appearance"), ("Fission180_Appearance", "Std_SetAppearance"), "appearance", "A"),
        item(  # owner: looks (wave 7)
            tr("Texture Map Controls"),
            "Fission180_TextureMapControls",
            "appearance",
            note=tr("How a textured look's pattern lies on a body: projection, turn, size."),
        ),
        item(
            tr("Manage Materials"),
            ("Fission180_ManageMaterials", "Material_Edit"),
            "material",
            note=tr("The material libraries: Physical and Appearance, favourites, your own."),
        ),
        SEP,
        item(tr("Change Parameters"), "Fission180_ChangeParameters", "parameters"),
        item(
            tr("Compute All"),
            ("Fission180_ComputeAll", "Std_Refresh"),
            "compute",
            "Ctrl+B",  # no-tr
            note=tr("Every parameter and step computed again; the steps that fail are listed."),
        ),
    ],
)

CONSTRUCT = group(
    "construct",
    tr("CONSTRUCT"),
    ["Offset Plane"],  # no-tr
    [
        item(tr("User Coordinate System"), "Fission180_Construct_UCS", "ucs"),
        SEP,
        item(
            tr("Offset Plane"),
            "Fission180_Construct_OffsetPlane",
            "offset_plane",
        ),
        item(tr("Plane at Angle"), "Fission180_Construct_PlaneAtAngle", "plane_angle"),
        item(tr("Tangent Plane"), "Fission180_Construct_TangentPlane", "tangent_plane"),
        item(tr("Midplane"), "Fission180_Construct_Midplane", "midplane"),
        item(tr("Plane Tangent to Face at Point"), "Fission180_Construct_PlaneAtPoint", "tangent_plane"),
        item(tr("Plane Through Two Edges"), "Fission180_Construct_PlaneTwoEdges", "plane_two_edges"),
        item(
            tr("Plane Through Three Points"),
            "Fission180_Construct_PlaneThreePoints",
            "plane_three_points",
        ),
        item(tr("Plane Along Path"), "Fission180_Construct_PlaneAlongPath", "plane_along_path"),
        SEP,
        item(tr("Axis Through Cylinder/Cone/Torus"), "Fission180_Construct_AxisCylinder", "axis"),
        item(tr("Axis Perpendicular to Face at Point"), "Fission180_Construct_AxisNormal", "axis"),
        item(tr("Axis Through Two Planes"), "Fission180_Construct_AxisTwoPlanes", "axis"),
        item(tr("Axis Through Two Points"), "Fission180_Construct_AxisTwoPoints", "axis_two_points"),
        item(tr("Axis Through Edge"), "Fission180_Construct_AxisEdge", "axis_edge"),
        SEP,
        item(tr("Point at Vertex"), "Fission180_Construct_PointVertex", "point"),
        item(tr("Point Through Two Edges"), "Fission180_Construct_PointTwoEdges", "point"),
        item(tr("Point Through Three Planes"), "Fission180_Construct_PointThreePlanes", "point"),
        item(tr("Point at Center of Circle/Sphere/Torus"), "Fission180_Construct_PointCenter", "point"),
        item(tr("Point at Edge and Plane"), "Fission180_Construct_PointEdgePlane", "point"),
        item(tr("Point Along Path"), "Fission180_Construct_PointAlongPath", "point"),
    ],
)

INSPECT = group(
    "inspect",
    tr("INSPECT"),
    ["Measure", "Section Analysis"],  # no-tr
    [
        item(tr("Measure"), ("Fission180_Measure", "Std_Measure"), "measure", "I"),
        item(tr("Interference"), "Fission180_Interference", "interference"),
        item(tr("Curvature Comb Analysis"), "Fission180_CurvatureCombAnalysis", "curvature"),
        item(tr("Zebra Analysis"), "Fission180_ZebraAnalysis", "zebra"),
        item(tr("Draft Analysis"), "Fission180_DraftAnalysis", "draft_analysis"),
        item(tr("Curvature Map Analysis"), "Fission180_CurvatureMapAnalysis", "curvature_map"),
        item(tr("Isocurve Analysis"), "Fission180_IsocurveAnalysis", "isocurve"),
        item(tr("Accessibility Analysis"), "Fission180_AccessibilityAnalysis", "accessibility"),
        item(tr("Minimum Radius Analysis"), "Fission180_MinimumRadiusAnalysis", "min_radius"),
        item(
            tr("Environmental Map Analysis"), "Fission180_EnvironmentMapAnalysis", "environment_map"
        ),  # owner: surface-3
        SEP,
        item(
            tr("Section Analysis"),
            ("Fission180_SectionAnalysis", "Part_SectionCut", "Std_ToggleClipPlane"),
            "section",
        ),
        item(tr("Center of Mass"), "Fission180_CenterOfMass", "center_of_mass"),
        item(
            tr("Display Component Colors"),
            "Fission180_ComponentColors",
            "component_colors",
            "Shift+N",  # no-tr
            toggle="component_colors_ui:is_on",
        ),
        item(  # owner: looks (wave 7); also in the timeline's Settings menu, as in Fusion
            tr("Component Color Swatch"),
            "Fission180_ComponentColorSwatch",
            "component_colors",
            toggle="component_colors_ui:swatch_on",
        ),
        item(
            tr("Display Mesh Face Groups"),
            "Fission180_MeshShowFaceGroups",
            "mesh_face_groups",
            "Shift+F",  # no-tr
            note=tr("The face groups of mesh bodies in colours of their own, or not."),
            toggle="mesh_groups_ui:groups_shown",
        ),
        item(  # owner: looks (wave 7); Fusion: right-click a component or a body
            tr("Properties"),
            "Fission180_Properties",
            "material",
            note=tr("Mass, volume, area, centre of mass and size of what is selected."),
        ),
    ],
)

INSERT = group(
    "insert",
    tr("INSERT"),
    ["Insert Component", "Canvas", "Insert Mesh"],  # no-tr
    [
        item(tr("Decal"), "Fission180_Decal", "decal", note=tr("A picture on a face, flat or curved.")),
        item(tr("Canvas"), "Fission180_InsertCanvas", "canvas", note=tr("A reference image on a plane.")),
        item(tr("Insert SVG"), "Fission180_InsertSVG", "insert_svg", note=tr("SVG curves into a sketch.")),
        item(tr("Insert DXF"), "Fission180_InsertDXF", "insert_dxf", note=tr("DXF curves into a sketch.")),
        item(
            tr("Insert Mesh"),
            "Fission180_InsertMesh",
            "insert_mesh",
            note=tr("An STL, OBJ, 3MF or PLY file as a mesh body."),
        ),
        SEP,
        item(
            tr("Insert Component"),
            "Fission180_InsertDesign",
            "insert_component",
            note=tr("Another design as a component linked to its file (Break Link: a copy)"),
        ),
        item(
            tr("Insert Derive"),
            "Fission180_InsertDerive",
            "derive",
            note=tr("Bodies, sketches, planes and parameters of a saved design, linked."),
        ),
        # Fusion brings STEP files in through its Data Panel (upload, then Insert into the
        # design); Fission 180 has no cloud panel, so the file is picked straight away.
        item(
            tr("Insert STEP"),
            "Fission180_InsertSTEP",
            "insert_step",
            note=tr("A STEP or IGES file as a component: its parts, copies, names, colours."),
        ),
        SEP,
        item(
            tr("Hardware..."),
            "Fission180_Hardware",
            "hardware",
            note=tr("A standard part (screws, O-rings, bearings ... metric or inch) and its hole."),
        ),
        item(
            tr("Insert Catalogue Part..."),
            "Fission180_InsertCataloguePart",
            "catalogue_part",
            note=tr("A supplier's website in your browser; the STEP you download comes in."),
        ),
        item(
            tr("My Library..."),
            "Fission180_MyLibrary",
            "my_library",
            note=tr("Your own parts, for every design: found by name, size or part number."),
        ),
    ],
)

# Fusion's CONFIGURE panel, between ASSEMBLE and CONSTRUCT (gap G-66, configurations_ui.py)
CONFIGURE = group(
    "configure",
    tr("CONFIGURE"),
    ["Create Configured Design"],  # no-tr
    [
        item(
            tr("Create Configured Design"),
            "Fission180_CreateConfiguredDesign",
            "configure",
            note=tr("One design in several variants, kept in a table."),
        ),
        item(tr("Configuration Table"), "Fission180_ConfigurationTable", "configuration_table"),
        # (Fission 180's own: Fusion exports the active configuration only)
        item(tr("Export Configurations"), "Fission180_ExportConfigurations", "export"),
    ],
)

ASSEMBLE = group(
    "assemble",
    tr("ASSEMBLE"),
    ["New Component"],  # no-tr
    [
        item(tr("New Component"), ("Fission180_NewComponent", "Std_Part"), "new_component"),
        item(
            tr("Joint"),
            "Fission180_Joint",
            "joint",
            "J",
            note=tr("Click a snap point on each component; component 1 moves onto component 2."),
        ),
        item(tr("As-built Joint"), "Fission180_AsBuiltJoint", "joint_asbuilt"),
        item(tr("Joint Origin"), "Fission180_JointOrigin", "joint_origin"),
        item(tr("Rigid Group"), "Fission180_RigidGroup", "rigid_group"),
        item(
            tr("Tangent Relationship"),
            "Fission180_TangentRelationship",
            "tangent_relationship",
            note=tr("Keep a face of one component touching a face of another (a cam's follower)."),
        ),
        # owner: vex (beta 3): Fusion's Duplicate With Joints (a jointed screw into more holes)
        item(
            tr("Duplicate With Joints"),
            "Fission180_DuplicateWithJoints",
            "duplicate_joints",
            note=tr("Copy a jointed component (a screw and its nut) to new places, joined there."),
        ),
        SEP,
        item(tr("Drive Joints"), "Fission180_DriveJoints", "drive_joints"),
        item(
            tr("Motion Link"),
            "Fission180_MotionLink",
            "motion_link",
            note=tr("Tie two joints: when one moves, the other follows by a ratio (gear and rack)."),
        ),
        SEP,
        # Fusion's contact choices: one of the three is on (joints_motion_ui.py)
        item(
            tr("Enable Contact Sets"),
            "Fission180_EnableContactSets",
            "contact_set",
            checked="joints_motion_ui:contact_sets_on",
        ),
        item(
            tr("Enable All Contact"),
            "Fission180_EnableAllContact",
            "contact_set",
            checked="joints_motion_ui:contact_all_on",
        ),
        item(
            tr("Disable Contact"),
            "Fission180_DisableContact",
            "contact_set",
            checked="joints_motion_ui:contact_off",
        ),
        item(tr("New Contact Set"), "Fission180_NewContactSet", "contact_set"),
        SEP,
        item(
            tr("Motion Study"),
            "Fission180_MotionStudy",
            "motion_study",
            note=tr("Joint values at steps 0 to 100, played back."),
        ),
        SEP,
        # Fusion shows these in a POSITION panel that appears once a component was moved;
        # here they stay in the menu and are greyed while nothing moved (parity/joints.md).
        item(tr("Capture Position"), "Fission180_CapturePosition", "position"),
        item(tr("Revert Position"), "Fission180_RevertPosition", "position"),
    ],
)

# Fusion's SELECT menu (parity/selection.md): the select tool, the three box modes with
# their 1 / 2 / 3 keys, the filters (each on or off), the priorities (one at a time; the
# active one clicked again clears it), Select Other (also a long press on the model).
SELECT = group(
    "select",
    tr("SELECT"),
    ["Select"],
    [
        item(
            tr("Select"),
            "Fission180_Select",
            "select",
            note=tr("Click to select; drag a box (left to right: fully inside, right to left: "
            "touched); hold the button on the model for Select Other"),
        ),
        SEP,
        item(
            tr("Window Selection"),
            "Fission180_SelectWindow",
            "select_window",
            "1",
            note=tr("A box: left to right takes what is fully inside, right to left what it touches"),
            checked="selection_ui:is_window",
        ),
        item(
            tr("Freeform Selection"),
            "Fission180_SelectFreeform",
            "select_freeform",
            "2",
            note=tr("A free shape drawn around things; the direction works like the box"),
            checked="selection_ui:is_freeform",
        ),
        item(
            tr("Paint Selection"),
            "Fission180_SelectPaint",
            "select_paint",
            "3",
            note=tr("Drag over things: everything the pointer passes is selected"),
            checked="selection_ui:is_paint",
        ),
        SEP,
        sub(
            tr("Selection Filters"),
            [
                item(
                    tr("Select Through"),
                    "Fission180_SelectThrough",
                    "select_through",
                    note=tr("A box also takes what is hidden behind other faces"),
                    toggle="selection_ui:is_select_through",
                ),
                SEP,
                item(
                    tr("Bodies"),
                    "Fission180_SelectFilterBodies",
                    "select_body",
                    toggle="selection_ui:bodies_on",
                ),
                item(
                    tr("Body Faces"),
                    "Fission180_SelectFilterFaces",
                    "select_face",
                    toggle="selection_ui:faces_on",
                ),
                item(
                    tr("Body Edges"),
                    "Fission180_SelectFilterEdges",
                    "select_edge",
                    toggle="selection_ui:edges_on",
                ),
                item(
                    tr("Body Vertices"),
                    "Fission180_SelectFilterVertices",
                    "select_vertex",
                    toggle="selection_ui:vertices_on",
                ),
                item(
                    tr("Sketch Curves"),
                    "Fission180_SelectFilterSketchCurves",
                    "select_sketch",
                    toggle="selection_ui:sketch_curves_on",
                ),
                item(
                    tr("Sketch Points"),
                    "Fission180_SelectFilterSketchPoints",
                    "select_sketch",
                    toggle="selection_ui:sketch_points_on",
                ),
                item(
                    tr("Work Geometry"),
                    "Fission180_SelectFilterWorkGeometry",
                    "select_work",
                    toggle="selection_ui:work_geometry_on",
                ),
                item(
                    tr("Components"),
                    "Fission180_SelectFilterComponents",
                    "new_component",
                    toggle="selection_ui:components_on",
                ),
                item(
                    tr("Joint Origins"),
                    "Fission180_SelectFilterJointOrigins",
                    "joint_origin",
                    toggle="selection_ui:joint_origins_on",
                ),
                item(
                    tr("Canvases"),
                    "Fission180_SelectFilterCanvases",
                    "canvas",
                    toggle="selection_ui:canvases_on",
                ),
                item(
                    tr("Decals"),
                    "Fission180_SelectFilterDecals",
                    "decal",
                    toggle="selection_ui:decals_on",
                ),
            ],
            "select_filter",
        ),
        sub(
            tr("Selection Priority"),
            [
                item(
                    tr("Select Body Priority"),
                    "Fission180_SelectPriorityBody",
                    "select_body",
                    note=tr("Only whole bodies; the active priority clicked again clears the filter"),
                    toggle="selection_ui:is_body_priority",
                ),
                item(
                    tr("Select Face Priority"),
                    "Fission180_SelectPriorityFace",
                    "select_face",
                    note=tr("Only faces of bodies"),
                    toggle="selection_ui:is_face_priority",
                ),
                item(
                    tr("Select Edge Priority"),
                    "Fission180_SelectPriorityEdge",
                    "select_edge",
                    note=tr("Only edges of bodies"),
                    toggle="selection_ui:is_edge_priority",
                ),
                item(
                    tr("Select Component Priority"),
                    "Fission180_SelectPriorityComponent",
                    "new_component",
                    note=tr("Only whole components: a click on a body selects its component"),
                    toggle="selection_ui:is_component_priority",
                ),
            ],
            "select_priority",
        ),
        sub(
            tr("Selection Tools"),
            [
                item(
                    tr("Invert Selection"),
                    "Fission180_InvertSelection",
                    "select",
                    note=tr("Everything of the same kind that is not selected, instead of what is"),
                ),
                item(
                    tr("Select By Size"),
                    "Fission180_SelectBySize",
                    "measure",
                    note=tr("The bodies between a smallest and a largest size"),
                ),
                item(
                    tr("Select By Boundary"),
                    "Fission180_SelectByBoundary",
                    "select_window",
                    note=tr("The bodies inside or outside a box, a cylinder or a sphere"),
                ),
            ],
            "select_filter",
        ),
        SEP,
        item(
            tr("Select Other"),
            "Fission180_SelectOther",
            "select_other",
            note=tr("Everything under the pointer, front to back (or hold the left button there)"),
        ),
        item(tr("Select All"), "Std_SelectAll", "select"),
        SEP,
        item(
            tr("Component Drag"),
            "Fission180_ComponentDrag",
            "component_drag",
            note=tr("Dragging a component moves it along its joints (untick: a drag draws a box)"),
            toggle="joints_drag:enabled",
        ),
    ],
)

# ---------------------------------------------------------------- SURFACE tab
SURFACE_CREATE = group(
    "s_create",
    tr("CREATE"),
    ["Extrude", "Loft", "Patch", "Thicken"],
    [
        # Fusion's SURFACE > CREATE (parity/surface.md, dev/research/fusion-surface.md): the
        # surface versions of Extrude, Revolve, Sweep, Loft; Patch, Ruled, Offset; Pattern and
        # Mirror of surface bodies; Thicken and Boundary Fill at the end.
        item(tr("New Component"), ("Fission180_NewComponent", "Std_Part"), "new_component"),
        item(tr("Create Sketch"), "Fission180_NewSketch", "sketch_create"),
        item(tr("Create Base Feature"), "Fission180_CreateBaseFeature", "base_feature"),
        item(tr("Derive"), "Fission180_Derive", "derive"),
        SEP,
        item(tr("Extrude"), "Fission180_SurfaceExtrude", "surface_extrude"),
        item(tr("Revolve"), "Fission180_SurfaceRevolve", "surface_revolve"),
        item(tr("Sweep"), "Fission180_SurfaceSweep", "surface_sweep"),
        item(tr("Loft"), "Fission180_SurfaceLoft", "surface_loft"),
        item(tr("Patch"), "Fission180_Patch", "patch"),
        item(tr("Ruled"), "Fission180_Ruled", "ruled"),
        item(tr("Offset"), "Fission180_SurfaceOffset", "surface_offset"),
        SEP,
        sub(
            tr("Pattern"),  # owner: surface-4 (makes the pattern tools take surface bodies)
            [
                item(
                    tr("Rectangular Pattern"),
                    ("Fission180_RectangularPattern", "PartDesign_LinearPattern"),
                    "pattern_rect",
                ),
                item(
                    tr("Circular Pattern"),
                    ("Fission180_CircularPattern", "PartDesign_PolarPattern"),
                    "pattern_circ",
                ),
                item(tr("Pattern on Path"), "Fission180_PatternOnPath", "pattern_rect"),
            ],
        ),
        item(tr("Mirror"), ("Fission180_Mirror", "PartDesign_Mirrored"), "mirror"),  # owner: surface-4
        SEP,
        item(tr("Thicken"), "Fission180_Thicken", "thicken"),
        item(tr("Boundary Fill"), "Fission180_BoundaryFill", "boundary_fill"),
    ],
)
SURFACE_MODIFY = group(
    "s_modify",
    tr("MODIFY"),
    ["Trim", "Extend", "Stitch"],
    [
        # Fusion's SURFACE > MODIFY: the SOLID tools that also work on surface bodies (owner
        # surface-4 makes them take surface bodies), then the surface tools (owner surface-3).
        item(tr("Press Pull"), "Fission180_PressPull", "press_pull", "Q"),  # owner: surface-4
        item(tr("Fillet"), ("Fission180_Fillet", "PartDesign_Fillet"), "fillet", "F"),  # owner: surface-4
        item(tr("Chamfer"), ("Fission180_Chamfer", "PartDesign_Chamfer"), "chamfer"),  # owner: surface-4
        SEP,
        item(tr("Trim"), "Fission180_Trim", "trim"),
        item(tr("Untrim"), "Fission180_Untrim", "untrim"),
        item(tr("Extend"), "Fission180_SurfaceExtend", "surface_extend"),
        item(tr("Stitch"), "Fission180_Stitch", "stitch"),
        item(tr("Unstitch"), "Fission180_Unstitch", "unstitch"),
        item(tr("Reverse Normal"), "Fission180_ReverseNormal", "reverse_normal"),
        item(tr("Merge"), "Fission180_SurfaceMerge", "surfmod_merge"),  # owner: surface-4
        SEP,
        item(tr("Replace Face"), "Fission180_ReplaceFace", "replace_face"),
        item(tr("Split Face"), "Fission180_SplitFace", "split_face"),
        item(tr("Split Body"), "Fission180_SplitBody", "split_body"),  # owner: surface-4
        item(tr("Silhouette Split"), "Fission180_SilhouetteSplit", "silhouette_split"),
        item(tr("Scale"), "Fission180_Scale", "scale"),  # owner: surface-4
        item(tr("Combine"), ("Fission180_Combine", "PartDesign_Boolean"), "combine"),
        SEP,
        item(tr("Move/Copy"), ("Fission180_Move", "Std_TransformManip"), "move", "M"),  # owner: surface-4
        item(tr("Align"), "Fission180_Align", "align"),  # owner: surface-4
        item(tr("Delete"), ("Fission180_Delete", "Std_Delete"), "delete", "Del"),  # owner: surface-4 # no-tr
        SEP,
        item(tr("Physical Material"), ("Fission180_PhysicalMaterial", "Std_SetMaterial"), "material"),
        item(tr("Appearance"), ("Fission180_Appearance", "Std_SetAppearance"), "appearance", "A"),
        item(tr("Manage Materials"), ("Fission180_ManageMaterials", "Material_Edit"), "material"),
        SEP,
        item(tr("Change Parameters"), "Fission180_ChangeParameters", "parameters"),
        item(tr("Compute All"), ("Fission180_ComputeAll", "Std_Refresh"), "compute", "Ctrl+B"),  # no-tr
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
    tr("CREATE"),
    ["Create Sketch", "Flange", "Bend", "Hem", "Create Flat Pattern"],  # no-tr
    [
        _same(ASSEMBLE, "New Component"),  # no-tr
        _same(SOLID_CREATE, "Create Sketch"),  # no-tr
        SEP,
        item(tr("Flange"), "Fission180_Flange", "sm_flange"),  # owner: sm-forming
        # owner: sm-more
        item(tr("Lofted Flange"), "Fission180_SheetMetalLoftedFlange", "sm_lofted_flange"),
        item(tr("Bend"), "Fission180_SheetMetalBend", "sm_bend"),  # owner: sm-more
        item(tr("Hem"), "Fission180_SheetMetalHem", "sm_hem"),  # owner: sm-more
        item(tr("Join by Bend"), "Fission180_SheetMetalJoinBend", "sm_join_bend"),  # owner: sm-more
        SEP,
        item(
            tr("Create Flat Pattern"),
            "Fission180_CreateFlatPattern",
            "sm_flat_pattern",
            note=tr("Lay the sheet metal part flat from a top or bottom face (FLAT PATTERN tab)."),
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
    tr("MODIFY"),
    ["Press Pull", "Unfold", "Refold", "Rip", "Sheet Metal Rules"],  # no-tr
    [
        _same(SOLID_MODIFY, "Press Pull"),  # no-tr
        item(tr("Fillet"), "Fission180_SheetMetalFillet", "sm_fillet"),  # owner: sm-more (solid too)
        item(tr("Chamfer"), "Fission180_SheetMetalChamfer", "sm_chamfer"),  # owner: sm-more (solid too)
        SEP,
        item(
            tr("Unfold"), "Fission180_Unfold", "sm_unfold", note=tr("Lay bends flat to cut across them.")
        ),  # owner: sm-flat
        item(
            tr("Refold"), "Fission180_Refold", "sm_refold", note=tr("Fold the unfolded bends back.")
        ),  # owner: sm-flat
        item(
            tr("Rip"), "Fission180_Rip", "sm_rip", note=tr("Open a closed sheet: a face, an edge or a line.")
        ),  # owner: sm-flat
        # owner: sm-more
        item(tr("Corner Closure"), "Fission180_SheetMetalCornerClosure", "sm_corner_closure"),
        item(
            tr("Convert to Sheet Metal"),
            "Fission180_ConvertToSheetMetal",
            "sm_convert",
            note=tr("Make a solid of even thickness sheet metal."),
        ),  # owner: sm-flat
        SEP,
        _same(SOLID_MODIFY, "Combine"),
        _same(SOLID_MODIFY, "Replace Face"),  # no-tr
        _same(SOLID_MODIFY, "Split Face"),  # no-tr
        _same(SOLID_MODIFY, "Split Body"),  # no-tr
        _same(SOLID_MODIFY, "Move/Copy"),
        _same(SOLID_MODIFY, "Align"),
        _same(SOLID_MODIFY, "Delete"),
        SEP,
        _same(SOLID_MODIFY, "Physical Material"),  # no-tr
        _same(SOLID_MODIFY, "Appearance"),
        _same(SOLID_MODIFY, "Manage Materials"),  # no-tr
        SEP,
        item(tr("Sheet Metal Rules"), "Fission180_SheetMetalRules", "sm_rules"),  # owner: sm-forming
        _same(SOLID_MODIFY, "Change Parameters"),  # no-tr
        _same(SOLID_MODIFY, "Compute All"),  # no-tr
    ],
)

# ---------------------------------------------------------------- FLAT PATTERN tab (contextual)
# Shown alone while a flat pattern is open (sm-flat, flatpattern_ui.py): Fusion's Export DXF
# sits left of the green Finish Flat Pattern check.
FLAT_PATTERN_MODIFY = group(
    "fp_modify",
    tr("MODIFY"),
    ["Edit Flat Pattern"],  # no-tr
    [
        item(
            tr("Edit Flat Pattern"),
            "Fission180_EditFlatPattern",
            "sm_flat_pattern",
            note=tr("Lay it from another top or bottom face of the part."),
        ),
    ],
)
FLAT_PATTERN_EXPORT = group(
    "fp_export",
    tr("EXPORT"),
    ["Export DXF", "Export STEP"],
    [
        item(
            tr("Export DXF"),
            "Fission180_FlatPatternExportDXF",
            "fp_export_dxf",
            note=tr("The flat pattern as DXF for a laser or water-jet cutter, bend lines on layers."),
        ),
        item(
            tr("Export STEP"),
            "Fission180_FlatPatternExportSTEP",
            "fp_export_step",
            note=tr("The flat pattern as a STEP solid at full size, for CAM or another CAD."),
        ),
    ],
)
FINISH_FLAT_PATTERN = group(
    "fp_finish",
    tr("FINISH FLAT PATTERN"),
    ["Finish Flat Pattern"],  # no-tr
    [
        item(
            tr("Finish Flat Pattern"),
            "Fission180_FinishFlatPattern",
            "fp_finish",
            note=tr("Back to the folded part."),
        ),
    ],
)

# ---------------------------------------------------------------- FORM tab
# The contextual tab while a form is open (form_ui): Fusion shows it instead of the design's tabs.
# The tools themselves are form_tools' entries; one nobody made yet is greyed.
FORM_CREATE = group(
    "form_create",
    tr("CREATE"),
    ["Box", "Cylinder", "Quadball", "Pipe", "Face"],
    [
        item(tr("Create Sketch"), "Fission180_NewSketch", "sketch_create"),
        SEP,
        item(tr("Box"), "Fission180_FormBox", "form_box",
             note=tr("A box of clay: a rectangle on a plane, its height, faces along each side.")),
        item(tr("Plane"), "Fission180_FormPlane", "form_plane",
             note=tr("A flat sheet of clay on a plane.")),
        item(tr("Cylinder"), "Fission180_FormCylinder", "form_cylinder",
             note=tr("A cylinder of clay, without its ends.")),
        item(tr("Sphere"), "Fission180_FormSphere", "form_sphere",
             note=tr("A ball of clay with two poles.")),
        item(tr("Torus"), "Fission180_FormTorus", "form_torus",
             note=tr("A ring of clay.")),
        item(tr("Quadball"), "Fission180_FormQuadball", "form_quadball",
             note=tr("A ball of clay made of four-cornered faces only.")),
        SEP,
        item(tr("Pipe"), "Fission180_FormPipe", "form_pipe",
             note=tr("Clay along sketch lines, joined where they meet.")),
        item(tr("Face"), "Fission180_FormFace", "form_face",
             note=tr("One face, corner by corner.")),
        SEP,
        item(tr("Extrude"), "Fission180_FormExtrude", "form_extrude",
             note=tr("Clay from a sketch curve, straight along a distance.")),
        item(tr("Revolve"), "Fission180_FormRevolve", "form_revolve",
             note=tr("Clay from a sketch curve turned about an axis.")),
        item(tr("Sweep"), "Fission180_FormSweep", "form_sweep",
             note=tr("Clay from a sketch curve along a path.")),
        item(tr("Loft"), "Fission180_FormLoft", "form_loft",
             note=tr("Clay through two or more sketch curves.")),
        SEP,
        item(tr("Wrap Mesh"), "Fission180_FormWrapMesh", "form_wrap_mesh",
             note=tr("Clay laid around a scan and pulled onto it.")),
    ],
)
FORM_MODIFY = group(
    "form_modify",
    tr("MODIFY"),
    ["Edit Form", "Sculpt", "Insert Edge", "Subdivide", "Crease", "Bridge", "Thicken"],  # no-tr
    [
        item(tr("Edit Form"), "Fission180_FormEditForm", "form_edit_form",
             note=tr("Push, pull, turn and scale faces, edges and points.")),
        item(tr("Sculpt"), "Fission180_FormSculpt", "form_sculpt",
             note=tr("Brushes for the clay: grab, inflate, smooth, flatten, pinch.")),
        SEP,
        item(tr("Insert Edge"), "Fission180_FormInsertEdge", "form_insert_edge",
             note=tr("A new edge beside the picked ones.")),
        item(tr("Subdivide"), "Fission180_FormSubdivide", "form_subdivide",
             note=tr("The picked faces cut into smaller ones.")),
        item(tr("Insert Point"), "Fission180_FormInsertPoint", "form_insert_point",
             note=tr("New points on edges, joined across the faces.")),
        item(tr("Merge Edge"), "Fission180_FormMergeEdge", "form_merge_edge",
             note=tr("Two open rims joined into one edge.")),
        item(tr("Bridge"), "Fission180_FormBridge", "form_bridge",
             note=tr("Faces from one opening to another, or through a body.")),
        item(tr("Fill Hole"), "Fission180_FormFillHole", "form_fill_hole",
             note=tr("An open rim closed with faces.")),
        item(tr("Erase And Fill"), "Fission180_FormEraseFill", "form_erase_fill",
             note=tr("Faces or edges taken out and the gap closed.")),
        item(tr("Weld Vertices"), "Fission180_FormWeldVertices", "form_weld_vertices",
             note=tr("Two or more points made one.")),
        item(tr("UnWeld Edges"), "Fission180_FormUnweldEdges", "form_unweld_edges",
             note=tr("The faces on both sides of an edge taken apart.")),
        SEP,
        item(tr("Crease"), "Fission180_FormCrease", "form_crease",
             note=tr("The picked edges made sharp.")),
        item(tr("UnCrease"), "Fission180_FormUnCrease", "form_un_crease",
             note=tr("The picked edges made smooth again.")),
        item(tr("Bevel Edge"), "Fission180_FormBevelEdge", "form_bevel_edge",
             note=tr("An edge replaced by two, with faces between them.")),
        item(tr("Slide Edge"), "Fission180_FormSlideEdge", "form_slide_edge",
             note=tr("An edge moved along the faces beside it.")),
        SEP,
        item(tr("Smooth"), "Fission180_FormSmooth", "form_smooth",
             note=tr("The picked points evened out.")),
        item(tr("Cylindrify"), "Fission180_FormCylindrify", "form_cylindrify",
             note=tr("The picked faces made round about an axis.")),
        item(tr("Pull"), "Fission180_FormPull", "form_pull",
             note=tr("The picked points onto another body's surface.")),
        item(tr("Flatten"), "Fission180_FormFlatten", "form_flatten",
             note=tr("The picked points into one plane.")),
        item(tr("Straighten"), "Fission180_FormStraighten", "form_straighten",
             note=tr("The picked points into one line.")),
        SEP,
        item(tr("Match"), "Fission180_FormMatch", "form_match",
             note=tr("An open rim onto a sketch curve or an edge.")),
        item(tr("Interpolate"), "Fission180_FormInterpolate", "form_interpolate",
             note=tr("The surface through the points, or the points on it.")),
        item(tr("Thicken"), "Fission180_FormThicken", "form_thicken",
             note=tr("A sheet of clay given a thickness.")),
        SEP,
        item(tr("Freeze"), "Fission180_FormFreeze", "form_freeze",
             note=tr("The picked edges and faces held where they are.")),
        item(tr("UnFreeze"), "Fission180_FormUnFreeze", "form_un_freeze",
             note=tr("Held edges and faces free again.")),
        SEP,
        item(tr("Delete"), "Fission180_FormDelete", "form_delete", "Del",  # no-tr
             note=tr("The picked faces, edges or points taken out (Del).")),
    ],
)
FORM_SYMMETRY = group(
    "form_symmetry",
    tr("SYMMETRY"),
    ["Mirror - Internal", "Circular - Internal"],  # no-tr
    [
        item(tr("Mirror - Internal"), "Fission180_FormMirrorInternal", "form_mirror_internal",
             note=tr("Two sides of one body move alike.")),
        item(tr("Circular - Internal"), "Fission180_FormCircularInternal", "form_circular_internal",
             note=tr("Equal parts about an axis move alike.")),
        SEP,
        item(tr("Mirror - Duplicate"), "Fission180_FormMirrorDuplicate", "form_mirror_duplicate",
             note=tr("A mirrored copy that moves alike.")),
        item(tr("Circular - Duplicate"), "Fission180_FormCircularDuplicate", "form_circular_duplicate",
             note=tr("Copies about an axis that move alike.")),
        SEP,
        item(tr("Clear Symmetry"), "Fission180_FormClearSymmetry", "form_clear_symmetry",
             note=tr("The sides move on their own again.")),
        item(tr("Isolate Symmetry"), "Fission180_FormIsolateSymmetry", "form_isolate_symmetry",
             note=tr("The picked faces leave the symmetry.")),
    ],
)
FORM_UTILITIES = group(
    "form_utilities",
    tr("UTILITIES"),
    ["Clay Analysis", "Repair Body", "Convert"],  # no-tr
    [
        sub(
            tr("Display Mode"),
            [
                item(tr("Box", about="how a form is drawn"), "Fission180_FormDisplayBox", "form_display_box", "Alt+1",
                     note=tr("The cage itself."), checked="form_ui:shows_box"),
                item(tr("Control Frame"), "Fission180_FormDisplayFrame", "form_display_frame", "Alt+2",
                     note=tr("The smooth body with the cage round it."), checked="form_ui:shows_frame"),
                item(tr("Smooth", about="how a form is drawn"), "Fission180_FormDisplaySmooth", "form_display_smooth", "Alt+3",
                     note=tr("The smooth body with the cage's lines on it."), checked="form_ui:shows_smooth"),
            ],
            "form_display_mode",
        ),
        SEP,
        item(tr("Clay Analysis"), "Fission180_FormAnalysis", "form_analysis",
             note=tr("Thin walls, tight bends or the distance from a mesh in colours, while you shape.")),
        item(tr("Repair Body"), "Fission180_FormRepairBody", "form_repair_body",
             note=tr("Star points, T points and crossings found and put right.")),
        item(tr("Make Uniform"), "Fission180_FormMakeUniform", "form_make_uniform",
             note=tr("Every face the same share of the surface.")),
        item(tr("Convert"), "Fission180_FormConvert", "form_convert",
             note=tr("Faces or meshes into clay, clay into a body.")),
        SEP,
        item(tr("Enable Better Performance"), "Fission180_FormBetterPerformance", "form_better_performance",
             note=tr("Quicker, less exact drawing."), toggle="form_ui:is_quick"),
    ],
)
FORM_FINISH = group(
    "form_finish",
    tr("FINISH FORM"),
    ["Finish Form"],  # no-tr
    [
        item(tr("Finish Form"), "Fission180_FormFinish", "form_finish",
             note=tr("The clay becomes ordinary bodies, one step in the timeline.")),
        item(tr("Cancel Form"), "Fission180_FormCancel", "form_cancel",
             note=tr("The design as it was before this form was opened.")),
    ],
)

FORM_MARKING_MENU = [
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("Delete"), "Fission180_FormDelete", "form_delete", "Del"),  # no-tr
    item(tr("Insert Edge"), "Fission180_FormInsertEdge", "form_insert_edge"),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("Edit Form"), "Fission180_FormEditForm", "form_edit_form"),
    item(tr("Crease"), "Fission180_FormCrease", "form_crease"),
    item(tr("Create Sketch"), "Fission180_NewSketch", "sketch_create"),
    item(tr("Finish Form"), "Fission180_FormFinish", "form_finish"),
]
FORM_MARKING_LIST = [
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    item(tr("Subdivide"), "Fission180_FormSubdivide", "form_subdivide"),
    item(tr("Bridge"), "Fission180_FormBridge", "form_bridge"),
    item(tr("Fill Hole"), "Fission180_FormFillHole", "form_fill_hole"),
    SEP,
    item(tr("Show as Box"), "Fission180_FormDisplayBox", "form_display_box", "Alt+1"),  # no-tr
    item(tr("Show Control Frame"), "Fission180_FormDisplayFrame", "form_display_frame", "Alt+2"),  # no-tr
    item(tr("Show Smooth"), "Fission180_FormDisplaySmooth", "form_display_smooth", "Alt+3"),  # no-tr
    SEP,
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item(tr("Cancel Form"), "Fission180_FormCancel", "form_cancel"),
]

# ---------------------------------------------------------------- PLASTIC tab
# Wave 6 (Fusion's behaviour with sources in docs/fission180/dev/research/fusion-plastic.md).
PLASTIC_SETUP = group(
    "p_setup",
    tr("SETUP", about="group with rules, looks and scene"),
    ["Assign Plastic Rule"],  # no-tr
    [
        item(tr("Assign Plastic Rule"), "Fission180_AssignPlasticRule", "pl_assign"),  # owner: plastic-1
        item(
            tr("Manage Plastic Rules"), "Fission180_ManagePlasticRules", "pl_manage"
        ),  # owner: plastic-1
    ],
)
PLASTIC_CREATE = group(
    "p_create",
    tr("CREATE"),
    ["Create Sketch", "Extrude", "Boss", "Snap Fit", "Lip", "Rest"],  # no-tr
    [
        _same(ASSEMBLE, "New Component"),  # no-tr
        _same(SOLID_CREATE, "Create Sketch"),  # no-tr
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
        item(tr("Boss"), "Fission180_Boss", "pl_boss"),  # owner: plastic-1
        item(tr("Snap Fit"), "Fission180_SnapFit", "pl_snap_fit"),  # owner: plastic-2
        item(tr("Lip"), "Fission180_Lip", "pl_lip"),  # owner: plastic-2
        item(tr("Rest"), "Fission180_Rest", "pl_rest"),  # owner: plastic-1
        SEP,
        _same(SOLID_CREATE, "Thicken"),
        _same(SOLID_CREATE, "Mirror"),
        _same(SOLID_CREATE, "Pattern"),
    ],
)
PLASTIC_MODIFY = group(
    "p_modify",
    tr("MODIFY"),
    ["Press Pull", "Fillet", "Shell", "Draft", "Combine"],  # no-tr
    [
        _same(SOLID_MODIFY, "Press Pull"),  # no-tr
        _same(SOLID_MODIFY, "Fillet"),
        item(tr("Rule Fillet"), "Fission180_RuleFillet", "pl_rule_fillet"),  # owner: plastic-1
        _same(SOLID_MODIFY, "Chamfer"),
        SEP,
        _same(SOLID_MODIFY, "Shell"),
        _same(SOLID_MODIFY, "Draft"),
        _same(SOLID_MODIFY, "Scale"),
        _same(SOLID_MODIFY, "Combine"),
        _same(SOLID_MODIFY, "Offset Face"),  # no-tr
        _same(SOLID_MODIFY, "Replace Face"),  # no-tr
        _same(SOLID_MODIFY, "Split Face"),  # no-tr
        _same(SOLID_MODIFY, "Split Body"),  # no-tr
        _same(SOLID_MODIFY, "Silhouette Split"),  # no-tr
        SEP,
        _same(SOLID_MODIFY, "Move/Copy"),
        _same(SOLID_MODIFY, "Align"),
        _same(SOLID_MODIFY, "Delete"),
        SEP,
        _same(SOLID_MODIFY, "Physical Material"),  # no-tr
        _same(SOLID_MODIFY, "Appearance"),
        _same(SOLID_MODIFY, "Manage Materials"),  # no-tr
        SEP,
        _same(SOLID_MODIFY, "Change Parameters"),  # no-tr
        _same(SOLID_MODIFY, "Compute All"),  # no-tr
    ],
)
# INSPECT with the plastic manufacturability check (Fusion's Design Advice) at its end.
PLASTIC_INSPECT = group(
    "p_inspect",
    tr("INSPECT"),
    INSPECT["big"],
    INSPECT["items"]
    + [
        SEP,
        item(tr("Design Advice"), "Fission180_DesignAdvice", "pl_design_advice"),  # owner: plastic-2
    ],
)

# ---------------------------------------------------------------- MESH tab
MESH_CREATE = group(
    "m_create",
    tr("CREATE"),
    ["Insert Mesh", "Tessellate"],  # no-tr
    [
        item(tr("Insert Mesh"), "Fission180_InsertMesh", "insert_mesh"),
        item(
            tr("Tessellate"),
            ("Fission180_MeshTessellate", "Mesh_FromPartShape"),
            "mesh_tessellate",
            note=tr("A solid body into a mesh body, at a refinement; its faces become face groups."),
        ),
        item(
            tr("Create Mesh Section Sketch"),
            "Fission180_MeshSectionSketch",
            "mesh_section",
            note=tr("A sketch of where a plane cuts a mesh body."),
        ),
    ],
)
MESH_PREPARE = group(
    "m_prepare",
    tr("PREPARE"),
    ["Generate Face Groups", "Repair"],  # no-tr
    [
        item(
            tr("Create Face Group"),
            "Fission180_MeshCreateFaceGroup",
            "mesh_create_group",
            note=tr("Faces you paint over become one face group."),
        ),
        item(tr("Generate Face Groups"), "Fission180_MeshFaceGroups", "mesh_face_groups"),
        item(
            tr("Combine Face Groups"),
            "Fission180_MeshCombineFaceGroups",
            "mesh_combine_groups",
            note=tr("Face groups that touch become one."),
        ),
        item(
            tr("Repair"),
            ("Fission180_MeshRepair", "Mesh_Evaluation"),
            "mesh_repair",
            note=tr("Close holes, turn flipped faces round, stitch cracks, or rebuild it closed."),
        ),
    ],
)
MESH_MODIFY = group(
    "m_modify",
    tr("MODIFY"),
    ["Remesh", "Reduce", "Plane Cut"],  # no-tr
    [
        item(tr("Remesh"), ("Fission180_MeshRemesh", "Mesh_RemeshGmsh"), "mesh_remesh"),
        item(tr("Reduce"), ("Fission180_MeshReduce", "Mesh_Decimating"), "mesh_reduce"),
        item(
            tr("Plane Cut"),
            ("Fission180_MeshPlaneCut", "Mesh_TrimByPlane"),
            "mesh_plane_cut",
            note=tr("Trim or split a mesh body with a plane, the cut closed."),
        ),
        item(tr("Shell"), "Fission180_MeshShell", "mesh_shell"),
        item(tr("Smooth"), ("Fission180_MeshSmooth", "Mesh_Smoothing"), "mesh_smooth"),
        item(tr("Move/Copy"), "Fission180_MeshMove", "move"),
        item(
            tr("Scale Mesh"),
            "Fission180_MeshScale",
            "scale",
            note=tr("A mesh body bigger or smaller by a factor, the same all round or per direction."),
        ),
        SEP,
        item(tr("Combine"), ("Fission180_MeshCombine", "Mesh_Union"), "mesh_combine"),
        item(tr("Separate"), ("Fission180_MeshSeparate", "Mesh_SplitComponents"), "mesh_separate"),
        item(
            tr("Reverse Normal"),
            ("Fission180_MeshReverseNormal", "Mesh_FlipNormals"),
            "mesh_reverse_normal",
        ),
        item(
            tr("Direct Edit"),
            "Fission180_MeshDirectEdit",
            "mesh_direct_edit",
            note=tr("Pick single faces of a mesh body: delete, fill, group, turn, move, smooth."),
        ),
        SEP,
        item(tr("Erase and Fill"), "Fission180_MeshEraseFill", "mesh_erase_fill"),
        item(tr("Delete Faces"), "Fission180_MeshDeleteFaces", "mesh_delete_faces"),
        item(
            tr("Make Closed Mesh"),
            "Fission180_MeshMakeClosed",
            "mesh_repair",
            note=tr("Rebuild a closed (watertight) body from a broken mesh (Repair > Rebuild)."),
        ),
    ],
)
# DIRECT MESH EDITING, the contextual tab while Direct Edit is open (mesh_direct_ui)
MESH_DIRECT_PREPARE = group(
    "md_prepare", tr("PREPARE"), ["Create Face Group"],  # no-tr
    [item(tr("Create Face Group"), "Fission180_MeshDirectGroup", "mesh_create_group",
          note=tr("The picked faces become one face group."))],
)
MESH_DIRECT_MODIFY = group(
    "md_modify", tr("MODIFY"), ["Move", "Erase And Fill", "Delete"],  # no-tr
    [
        item(tr("Move"), "Fission180_MeshDirectMove", "move",
             note=tr("Move or turn the picked faces with arrows and turn handles.")),
        item(tr("Erase And Fill"), "Fission180_MeshDirectEraseFill", "mesh_erase_fill",
             note=tr("The picked faces go and the gap is closed.")),
        item(tr("Delete"), "Fission180_MeshDirectDelete", "mesh_delete_faces",
             note=tr("The picked faces go, the hole stays open.")),
        item(tr("Smooth"), "Fission180_MeshDirectSmooth", "mesh_smooth",
             note=tr("The picked faces smoothed; their rim stays.")),
        item(tr("Reverse Normal"), "Fission180_MeshDirectReverse", "mesh_reverse_normal",
             note=tr("The picked faces turned over.")),
    ],
)
MESH_DIRECT_SELECT = group(
    "md_select", tr("SELECT"), ["Expand To Face Group"],  # no-tr
    [
        item(tr("Grow"), "Fission180_MeshDirectGrow", "select", note="Shift+Up"),  # no-tr
        item(tr("Shrink"), "Fission180_MeshDirectShrink", "select", note="Shift+Down"),  # no-tr
        item(tr("Invert"), "Fission180_MeshDirectInvert", "select", note="Alt+N"),  # no-tr
        item(tr("Expand To Face Group"), "Fission180_MeshDirectExpandGroups", "mesh_face_groups",
             note="Alt+G"),  # no-tr
        item(tr("Expand To Connected"), "Fission180_MeshDirectExpandConnected", "select", note="Alt+C"),  # no-tr
        item(tr("Clear Selection"), "Fission180_MeshDirectClear", "select"),
    ],
)
MESH_DIRECT_FINISH = group(
    "md_finish", tr("FINISH DIRECT EDITING"), ["Finish Direct Editing"],  # no-tr
    [item(tr("Finish Direct Editing"), "Fission180_MeshDirectFinish", "finish_sketch",
          note=tr("Keep the edits as one step in the timeline."))],
)
MESH_CONVERT = group(
    "m_convert",
    tr("CONVERT"),
    ["Convert Mesh"],  # no-tr
    [
        item(
            tr("Convert Mesh"),
            ("Fission180_ConvertMesh", "Part_ShapeFromMesh"),
            "convert_mesh",
            note=tr("A mesh body into a solid body: faceted, or prismatic (flat faces merged)."),
        ),
    ],
)

# ---------------------------------------------------------------- UTILITIES tab
UTIL_MAKE = group(
    "u_make",
    tr("MAKE"),
    ["3D Print", "Export"],
    [
        item(
            tr("3D Print"),
            "Fission180_3DPrint",
            "print_3d",
            note=tr("Send the bodies straight to your slicer (or save a 3MF / STL file)."),
        ),
        item(
            tr("Export"),
            ("Fission180_Export", "Std_Export"),
            "export",
            note=tr("STEP with components, IGES, STL, 3MF, OBJ; a sketch as DXF."),
        ),
        item(
            tr("Export Everything"),
            "Fission180_ExportEverything",
            "export_all",
            note=tr("The whole design as STEP + STL + 3MF + a picture, in a folder beside it."),
        ),
    ],
)
UTIL_ADDINS = group(
    "u_addins",
    tr("ADD-INS"),
    ["Scripts and Add-Ins"],  # no-tr
    [
        item(
            tr("Scripts and Add-Ins"),
            ("Fission180_ScriptsAddIns", "Std_DlgMacroExecute"),
            "parameters",
            "Shift+S",  # no-tr
            note=tr("Run, create and edit scripts and add-ins; Run on Startup."),
        ),
        item(tr("Add-on Manager"), "Std_AddonMgr", "new_component"),
    ],
)
# Fission 180's own: the AI panel (Luca, 2026-10-19: reachable from an open design) and
# FreeCAD's own workbenches (his pass-through: a bug of Fission 180 never stops a project)
UTIL_AI = group(
    "u_ai",
    tr("AI"),
    ["AI"],
    [
        item(tr("AI"), "Fission180_AIPanel", "ai_panel", note=tr("Chat, your AIs, AI control on / off")),
        item(tr("Add an AI App"), "Fission180_AddAI", "ai", note=tr("Claude Desktop, Gemini CLI, others")),
        item(tr("AI Chat"), "Fission180_AIChat", "ai"),
        item(tr("AI Activity"), "Fission180_AIActivity", "ai"),
        # owner: at-tools (beta 3, Auto Timeline: rebuild_ui)
        SEP,
        item(
            tr("Rebuild with Timeline (AI)..."),
            "Fission180_RebuildWithTimeline",
            "rebuild_ai",
            note=tr("An AI rebuilds the selected body (an imported STEP, a mesh) as timeline "
            "steps, checked against the original"),
        ),
        item(
            tr("Compare with Reference"),
            "Fission180_CompareReference",
            "rebuild_compare",
            note=tr("How far the rebuild is: missing material red, extra green"),
        ),
        item(
            tr("Finish Rebuild"),
            "Fission180_FinishRebuild",
            "rebuild_finish",
            note=tr("The rebuild takes the original's name and place"),
        ),
        item(  # (beta 3 QA: a rebuild could only be taken back with Undo)
            tr("Stop Rebuild..."),
            "Fission180_StopRebuild",
            "cancel",
            note=tr("Give the rebuild up: the original is shown again"),
        ),
    ],
)
UTIL_FREECAD = group(
    "u_freecad",
    "FREECAD",
    ["FreeCAD Tools"],  # no-tr
    [
        item(
            tr("FreeCAD Tools"),
            "Fission180_FreeCADTools",
            "freecad_tools",
            note=tr("FreeCAD's own workbenches; your designs stay open."),
        ),
    ],
)
UTIL_UTILITY = group(
    "u_utility",
    tr("UTILITY"),
    ["Preferences", "VR (beta)"],
    [
        item(
            tr("Preferences"),
            ("Fission180_Preferences", "Std_DlgPreferences"),
            "tl_settings",
            note=tr("Navigation, units of new designs, design history, materials, graphics."),
        ),
        item(
            tr("Project and Recovery Settings"),
            "Fission180_FilesSettings",
            "folder",
            note=tr("Project folder, recovery copies, version descriptions, git"),
        ),
        SEP,
        item(tr("Version History"), "Fission180_VersionHistory", "document"),
        item(tr("Recover Documents"), "Fission180_RecoverDocuments", "document"),
        item(
            tr("Find Design"),
            "Fission180_FindDesign",
            "document",
            note=tr("Inserted or derived designs whose file is not where it was"),
        ),
        item(tr("Save As"), "Fission180_SaveAs", "qa_save"),
        SEP,
        item(tr("Fission 180 Diagnostics"), "Fission180_Diagnostics", "compute"),
        item(
            tr("Report a Problem"),
            "Fission180_ReportProblem",
            "document",
            note=tr("Tell us what went wrong; you see the whole report before anything is sent"),
        ),
        item(tr("Command Search"), "Fission180_CommandSearch", "nav_zoom", "S"),
        SEP,
        # VR (beta): the design in a VR headset (vr_view, vr_beta; also View's VR button)
        item(
            tr("VR (beta)"),
            "Fission180_VR",
            "workspace_view",
            note=tr("The design in your VR headset at true size; again to end VR. A beta: tested with "
            "a Meta Quest 3 through Virtual Desktop on Windows"),
        ),
    ],
)

# ---------------------------------------------------------------- SKETCH tab (contextual)
SKETCH_CREATE = group(
    "k_create",
    tr("CREATE"),
    ["Circle", "Line", "Spline", "2-Point Rectangle", "Mirror", "Sketch Dimension"],  # no-tr
    [
        item(tr("Line"), "Fission180_SketchLine", "sk_line", "L"),
        item(tr("Midpoint Line"), "Fission180_SketchMidpointLine", "sk_line_mid"),
        sub(
            tr("Rectangle"),
            [
                item(tr("2-Point Rectangle"), "Sketcher_CreateRectangle", "sk_rect_2pt", "R"),
                item(tr("3-Point Rectangle"), "Fission180_SketchRectangle3Point", "sk_rect_3pt"),
                item(tr("Center Rectangle"), "Sketcher_CreateRectangle_Center", "sk_rect_center"),
            ],
            "sk_rectangle",
        ),
        sub(
            tr("Circle"),
            [
                item(tr("Center Diameter Circle"), "Sketcher_CreateCircle", "sk_circle_center", "C"),
                item(tr("2-Point Circle"), "Fission180_SketchCircle2Point", "sk_circle_2pt"),
                item(tr("3-Point Circle"), "Sketcher_Create3PointCircle", "sk_circle_3pt"),
                item(tr("2-Tangent Circle"), "Fission180_SketchCircle2Tangent", "sk_circle_2tan"),
                item(tr("3-Tangent Circle"), "Fission180_SketchCircle3Tangent", "sk_circle_3tan"),
            ],
            "sk_circle",
        ),
        sub(
            tr("Arc"),
            [
                item(
                    tr("3-Point Arc"),
                    ("Fission180_SketchArc3Point", "Sketcher_Create3PointArc"),
                    "sk_arc_3pt",
                ),
                item(tr("Center Point Arc"), "Sketcher_CreateArc", "sk_arc_center"),
                item(tr("Tangent Arc"), "Fission180_SketchTangentArc", "sk_arc_tangent"),
            ],
            "sk_arc",
        ),
        sub(
            tr("Polygon"),
            [
                item(tr("Circumscribed Polygon"), "Fission180_PolygonCircumscribed", "sk_poly_circ"),
                item(tr("Inscribed Polygon"), "Fission180_PolygonInscribed", "sk_poly_insc"),
                item(tr("Edge Polygon"), "Fission180_SketchPolygonEdge", "sk_poly_edge"),
            ],
            "sk_polygon",
        ),
        item(tr("Ellipse"), "Sketcher_CreateEllipseByCenter", "sk_ellipse"),
        sub(
            tr("Slot"),
            [
                item(
                    tr("Center to Center Slot"),
                    ("Fission180_SketchSlotCenter", "Sketcher_CreateSlot"),
                    "sk_slot_cc",
                ),
                item(tr("Overall Slot"), "Fission180_SketchSlotOverall", "sk_slot_overall"),
                item(tr("Center Point Slot"), "Fission180_SketchSlotCenterPoint", "sk_slot_cp"),
                item(tr("Three Point Arc Slot"), "Fission180_SketchSlotArc3Point", "sk_slot_arc3"),
                item(tr("Center Point Arc Slot"), "Sketcher_CreateArcSlot", "sk_slot_arccp"),
            ],
            "sk_slot",
        ),
        sub(
            tr("Spline"),
            [
                item(
                    tr("Fit Point Spline"),
                    ("Fission180_SketchFitSpline", "Sketcher_CreateBSplineByInterpolation"),
                    "sk_spline_fit",
                ),
                item(tr("Control Point Spline"), "Sketcher_CreateBSpline", "sk_spline_ctrl"),
            ],
            "sk_spline",
        ),
        item(tr("Conic Curve"), "Fission180_SketchConic", "sk_conic"),
        item(tr("Point"), "Sketcher_CreatePoint", "sk_point"),
        item(tr("Text"), "Fission180_SketchText", "sk_text"),
        SEP,
        item(tr("Mirror"), "Fission180_SketchMirror", "sk_mirror"),
        item(tr("Circular Pattern"), "Fission180_SketchCircularPattern", "sk_pattern_circ"),
        item(tr("Rectangular Pattern"), "Fission180_SketchRectangularPattern", "sk_pattern_rect"),
        SEP,
        sub(
            tr("Project / Include"),
            [
                item(tr("Project", about="sketch: project geometry"), "Fission180_SketchProject", "sk_project", "P"),
                item(
                    tr("Intersect", about="sketch: the curves where the sketch plane cuts the part"),
                    ("Fission180_SketchIntersect", "Sketcher_Intersection"),
                    "sk_intersect",
                ),
                item(tr("Include 3D Geometry"), "Fission180_SketchInclude3D", "sk_project"),
                item(tr("Project to Surface"), "Fission180_SketchProjectToSurface", "sk_project"),
                item(tr("Spun Profile"), "Fission180_SketchSpunProfile", "sk_spun"),
                item(
                    tr("Isoparametric Curve"), "Fission180_SketchIsoparametricCurve", "isocurve"
                ),  # owner: surface-3
                item(tr("Intersection Curve"), "Fission180_SketchIntersectionCurve", "sk_intersect"),
            ],
        ),
        item(tr("Fit Curves to Mesh Section"), "Fission180_SketchFitSection", "mesh_section"),
        item(
            tr("Sketch Dimension"),
            ("Fission180_SketchDimension", "Sketcher_Dimension"),
            "sk_dimension",
            "D",
        ),
    ],
)
SKETCH_MODIFY = group(
    "k_modify",
    tr("MODIFY"),
    ["Fillet", "Trim", "Offset", "Extend"],
    [
        item(tr("Fillet"), ("Fission180_SketchFillet", "Sketcher_CreateFillet"), "sk_fillet"),
        item(tr("Chamfer"), ("Fission180_SketchChamfer", "Sketcher_CreateChamfer"), "sk_chamfer"),
        item(tr("Offset"), "Fission180_SketchOffset", "sk_offset", "O"),
        item(tr("Trim"), ("Fission180_SketchTrim", "Sketcher_Trimming"), "sk_trim", "T"),
        item(tr("Extend"), ("Fission180_SketchExtend", "Sketcher_Extend"), "sk_extend"),
        item(tr("Break"), ("Fission180_SketchBreak", "Sketcher_Split"), "sk_break"),
        item(tr("Sketch Scale"), "Fission180_SketchScale", "sk_scale"),
        item(tr("Move/Copy"), "Fission180_SketchMove", "sk_move", "M"),
        SEP,
        # Fusion's sketch MODIFY menu ends with Change Parameters too (wave 7, shell)
        _same(SOLID_MODIFY, "Change Parameters"),  # no-tr
    ],
)
SKETCH_CONSTRAINTS = group(
    "k_constraints",
    tr("CONSTRAINTS"),
    ["Fix/Unfix", "Coincident", "Tangent", "Equal", "Parallel", "Perpendicular"],
    [
        item(tr("Coincident"), "Fission180_SketchCoincident", "c_coincident"),
        item(tr("Collinear"), "Fission180_SketchCollinear", "c_collinear"),
        item(tr("Concentric"), "Fission180_SketchConcentric", "c_concentric"),
        item(tr("Midpoint"), "Fission180_SketchMidpoint", "c_midpoint"),
        item(tr("Fix/Unfix"), "Fission180_SketchFix", "c_fix"),
        item(tr("Parallel"), "Fission180_SketchParallel", "c_parallel"),
        item(tr("Perpendicular"), "Fission180_SketchPerpendicular", "c_perpendicular"),
        item(tr("Horizontal/Vertical"), "Fission180_SketchHorizontalVertical", "c_horizontal"),
        item(tr("Tangent"), "Fission180_SketchTangent", "c_tangent"),
        item(tr("Curvature"), "Fission180_SketchCurvature", "c_smooth"),
        item(tr("Equal"), "Fission180_SketchEqual", "c_equal"),
        item(tr("Symmetry"), "Fission180_SketchSymmetry", "c_symmetric"),
        SEP,
        item(tr("AutoConstrain"), "Fission180_SketchAutoConstrain", "c_auto"),
    ],
)
FINISH_SKETCH = group(
    "k_finish",
    tr("FINISH SKETCH"),
    ["Finish Sketch"],  # no-tr
    [
        item(tr("Finish Sketch"), "Fission180_FinishSketch", "finish_sketch"),
        item(tr("Finish with AutoConstrain"), "Fission180_FinishAutoConstrain", "finish_sketch"),
        item(tr("Toggle Construction"), "Sketcher_ToggleConstruction", "sk_line", "X"),
    ],
)

# ---------------------------------------------------------------- DRAWING tab (contextual)
# Fusion's DRAWING workspace toolbar (Autodesk "Drawing workspace reference"); it shows
# while a drawing's tab is the active one (drawing_ui.py), like the SKETCH tab.
DRAWING_CREATE = group(
    "d_create",
    tr("CREATE"),
    ["Base View", "Projected View", "Section View", "Detail View"],  # no-tr
    [
        item(
            tr("Base View"),
            "Fission180_DrawingBaseView",
            "dw_base_view",
            note=tr("The first view of the design: orientation, style and scale; click to place it."),
        ),
        item(
            tr("Projected View"),
            "Fission180_DrawingProjectedView",
            "dw_projected_view",
            note=tr("Move round the base view and click: top, side and isometric views."),
        ),
        item(
            tr("Auxiliary View"),
            "Fission180_DrawingAuxiliaryView",
            "dw_projected_view",
            note=tr("Click a slanted edge of a view, then place a view square to it."),
        ),
        item(
            tr("Section View"),
            "Fission180_DrawingSectionView",
            "dw_section_view",
            note=tr("Click a view, draw the cut line with two clicks, then place the section."),
        ),
        item(
            tr("Detail View"),
            "Fission180_DrawingDetailView",
            "dw_detail_view",
            note=tr("Click the centre and the size of a circle on a view, then place it larger."),
        ),
        item(
            tr("Break View"),
            "Fission180_DrawingBreakView",
            "dw_break_view",
            note=tr("Click a long view, then the two ends of the part to leave out."),
        ),
        item(
            tr("Create Sketch"),
            "Fission180_DrawingSketch",
            "sketch_create",
            note=tr("Lines, rectangles, circles and texts of your own on the sheet or on a view."),
        ),
        SEP,
        item(
            tr("Breakout Section View"),
            "Fission180_DrawingBreakoutView",
            "dw_section_view",
            note=tr("Click a view, then a closed boundary around what should show inside."),
        ),
        item(
            tr("Exploded View"),
            "Fission180_DrawingExplodedView",
            "dw_base_view",
            note=tr("A view of an animation storyboard's end: the design taken apart."),
        ),
    ],
)
DRAWING_MODIFY = group(
    "d_modify",
    tr("MODIFY"),
    ["Delete"],
    [
        item(
            tr("Edit View"), "Fission180_DrawingEditView", "dw_base_view", note=tr("Or double-click a view")
        ),
        item(
            tr("Title Block"),
            "Fission180_DrawingTitleBlock",
            "dw_title_block",
            note=tr("Or double-click the title block"),
        ),
        item(
            tr("Title Block Layout"),
            "Fission180_DrawingTitleBlockLayout",
            "dw_title_block",
            note=tr("The title block's fields: where they are, how big; save it as a template."),
        ),
        item(
            tr("Document Settings"),
            "Fission180_DrawingDocumentSettings",
            "dw_title_block",
            note=tr("Or right-click a sheet's tab, or the drawing in the browser"),
        ),
        SEP,
        item(
            tr("Move"),
            "Fission180_DrawingMove",
            "move",
            note=tr("Pick views, tables, text or balloons, then two points (or drag a view)."),
        ),
        item(
            tr("Rotate"),
            "Fission180_DrawingRotate",
            "move",
            note=tr("Pick views, then type the angle."),
        ),
        item(tr("Delete"), "Fission180_DrawingDelete", "delete", "Del"),  # no-tr
    ],
)
DRAWING_GEOMETRY = group(
    "d_geometry",
    tr("GEOMETRY"),
    ["Center Mark", "Centerline"],  # no-tr
    [
        item(tr("Centerline"), "Fission180_DrawingCenterline", "dw_centerline"),
        item(tr("Center Mark"), "Fission180_DrawingCenterMark", "dw_center_mark"),
        item(
            tr("Center Mark Pattern"),
            "Fission180_DrawingCenterMarkPattern",
            "dw_center_mark",
            note=tr("Click the holes of a pattern, Enter: marks and the line or circle through them."),
        ),
        item(
            tr("Edge Extension"),
            "Fission180_DrawingEdgeExtension",
            "dw_centerline",
            note=tr("Click two edges: they reach to where they would meet (a rounded corner)."),
        ),
    ],
)
DRAWING_DIMENSIONS = group(
    "d_dimensions",
    tr("DIMENSIONS"),
    ["Dimension"],
    [
        item(
            tr("Dimension"),
            "Fission180_DrawingDimension",
            "dw_dimension",
            "D",
            note=tr("Pick an edge, a circle or two things; the right kind of dimension follows."),
        ),
        SEP,
        item(tr("Linear Dimension"), "Fission180_DrawingLinearDimension", "dw_dimension"),
        item(tr("Aligned Dimension"), "Fission180_DrawingAlignedDimension", "dw_dimension"),
        item(tr("Angular Dimension"), "Fission180_DrawingAngularDimension", "dw_dimension"),
        item(tr("Radius Dimension"), "Fission180_DrawingRadiusDimension", "dw_dimension"),
        item(tr("Diameter Dimension"), "Fission180_DrawingDiameterDimension", "dw_dimension"),
        item(tr("Arc Length Dimension"), "Fission180_DrawingArcLengthDimension", "dw_dimension"),
        SEP,
        item(
            tr("Ordinate Dimension"),
            "Fission180_DrawingOrdinateDimension",
            "dw_dimension",
            note=tr("Click the origin, then each point and where its value goes."),
        ),
        item(
            tr("Baseline Dimension"),
            "Fission180_DrawingBaselineDimension",
            "dw_dimension",
            note=tr("Click a dimension, then more points: each one from the same start."),
        ),
        item(
            tr("Chain Dimension"),
            "Fission180_DrawingChainDimension",
            "dw_dimension",
            note=tr("Click a dimension, then more points: each one from the point before."),
        ),
        SEP,
        item(
            tr("Arrange Dimensions"),
            "Fission180_DrawingArrangeDimensions",
            "dw_dimension",
            note=tr("Click the dimension that stays, then the ones to space evenly from it."),
        ),
        item(
            tr("Edit Dimension"),
            "Fission180_DrawingEditDimension",
            "dw_dimension",
            note=tr("Or double-click a dimension: text, tolerance, fits, basic, reference."),
        ),
    ],
)
DRAWING_TEXT = group(
    "d_text",
    tr("TEXT"),
    ["Text"],
    [
        item(tr("Text"), "Fission180_DrawingText", "dw_text", note=tr("Click two corners, then type.")),
        item(
            tr("Leader"),
            "Fission180_DrawingLeader",
            "dw_text",
            note=tr("Click an edge, then where the text goes; type the text."),
        ),
        item(
            tr("Hole and Thread Note"),
            "Fission180_DrawingHoleNote",
            "dw_text",
            note=tr("Click a hole's edge, then where the note goes: size, depth, thread, count."),
        ),
        item(
            tr("Bend Note"),
            "Fission180_DrawingBendNote",
            "dw_text",
            note=tr("Click bend centre lines of a flat pattern view: direction, angle and radius."),
        ),  # owner: sm-flat
    ],
)
DRAWING_SYMBOLS = group(
    "d_symbols",
    tr("SYMBOLS"),
    ["Surface Texture"],  # no-tr
    [
        item(tr("Surface Texture"), "Fission180_DrawingSurfaceTexture", "dw_symbol"),
        item(
            tr("Feature Control Frame"),
            "Fission180_DrawingFeatureControlFrame",
            "dw_symbol",
            note=tr("GD&T: characteristic, tolerance and datums; click an edge, then the place."),
        ),
        item(tr("Datum Identifier"), "Fission180_DrawingDatumIdentifier", "dw_symbol"),
        item(
            tr("Welding Symbol"),
            "Fission180_DrawingWeldingSymbol",
            "dw_symbol",
            note=tr("Click the joint's edge, then the line's start: type, side, size, length."),
        ),
        item(
            tr("Revision Marker"),
            "Fission180_DrawingRevisionMarker",
            "dw_symbol",
            note=tr("Click next to what changed: a triangle with the revision's letter."),
        ),
        item(
            tr("Revision Cloud"),
            "Fission180_DrawingRevisionCloud",
            "dw_symbol",
            note=tr("Click two corners round what changed: a cloud with the revision's letter."),
        ),
    ],
)
DRAWING_TABLES = group(
    "d_tables",
    tr("TABLES"),
    ["Table", "Balloon"],
    [
        item(
            tr("Table"),
            "Fission180_DrawingTable",
            "dw_table",
            note=tr("A parts list of the components a view shows, with balloons."),
        ),
        item(
            tr("Parts List"),
            "Fission180_DrawingPartsList",
            "dw_table",
            note=tr("The components a view shows, numbered, with a balloon on each."),
        ),
        item(
            tr("Bend Table"),
            "Fission180_DrawingBendTable",
            "dw_table",
            note=tr("The bends of a flat pattern view, with their identifiers."),
        ),  # owner: sm-flat
        item(
            tr("Hole Table"),
            "Fission180_DrawingHoleTable",
            "dw_table",
            note=tr("Click a view, the origin, then the place: every hole with a tag, X, Y, size."),
        ),
        item(
            tr("Configuration Table"),
            "Fission180_DrawingConfigurationTable",
            "dw_table",
            note=tr("A row for each configuration, with the columns you pick (a tabulated drawing)."),
        ),
        item(
            tr("Revision Table"),
            "Fission180_DrawingRevisionTable",
            "dw_table",
            note=tr("The sheet's revisions in its top right corner: type what changed, when, by whom."),
        ),
        item(
            tr("Balloon"),
            "Fission180_DrawingBalloon",
            "dw_balloon",
            note=tr("Click a component on a view, then where the balloon goes."),
        ),
        item(
            tr("Renumber"),
            "Fission180_DrawingRenumber",
            "dw_balloon",
            note=tr("Type the number, click the balloon that gets it; the parts list sorts."),
        ),
        item(
            tr("Align Balloons"),
            "Fission180_DrawingAlignBalloons",
            "dw_balloon",
            note=tr("Click balloons, Enter, click where their line goes."),
        ),
    ],
)
DRAWING_EXPORT = group(
    "d_export",
    tr("EXPORT"),
    ["Export PDF", "Export DXF"],
    [
        item(tr("Print"), "Fission180_DrawingPrint", "dw_print", "Ctrl+P"),  # no-tr
        item(tr("Export PDF"), "Fission180_DrawingExportPDF", "dw_export_pdf"),
        item(tr("Export DXF"), "Fission180_DrawingExportDXF", "dw_export_dxf"),
        item(
            tr("Export DWG"),
            "Fission180_DrawingExportDWG",
            "export",
            note=tr("Needs a DWG converter program on this computer; a DXF otherwise."),
        ),
        item(
            tr("Export CSV"),
            "Fission180_DrawingExportCSV",
            "export",
            note=tr("The parts list (or a bend table) as a file for a spreadsheet."),
        ),
    ],
)

# -- SIMULATION workspace (beta 3, outline 7.18) ------------------------------------------------
# Fusion's SETUP and RESULTS tabs (docs/fission180/dev/research/fusion-simulation.md, 3.1 and 5.13;
# group order partly a guess there). Scaffold: every command None (greyed) until its builder
# wires it; "# owner:" says who. Entries Fusion has that Fission 180 will not build in beta 3 keep
# None and say so in their note.
SIM_ICON = "workspace_simulation"  # placeholder until sim-ui / sim-results draw their icons
_SIM_LATER = "Not in Fission 180 yet"  # no-tr
SIM_STUDY = group(
    "sim_study",
    tr("STUDY"),
    ["New Simulation Study"],  # no-tr
    [
        item(tr("New Simulation Study"), "Fission180_SimNewStudy", "sim_new_study"),  # owner: sim-ui
    ],
)
SIM_SIMPLIFY = group(
    "sim_simplify",
    tr("SIMPLIFY"),
    ["Simplify"],
    [
        item(tr("Simplify"), "Fission180_SimSimplify", "sim_simplify"),
        item(tr("Replace with Primitives"), "Fission180_SimReplacePrimitives", "sim_primitives"),
    ],
)
SIM_MATERIALS = group(
    "sim_materials",
    tr("MATERIALS"),
    ["Study Materials"],  # no-tr
    [
        item(tr("Study Materials"), "Fission180_SimStudyMaterials", "sim_materials"),  # owner: sim-ui
        item(
            tr("Manage Physical Materials"), ("Fission180_ManageMaterials", "Material_Edit"), "material"
        ),
    ],
)
SIM_CONSTRAINTS = group(
    "sim_constraints",
    tr("CONSTRAINTS", about="simulation: what holds the part"),
    ["Structural Constraints"],  # no-tr
    [
        item(tr("Structural Constraints"), "Fission180_SimConstraints", "sim_constraints"),  # sim-ui
        SEP,
        item(tr("Bolt Connector"), "Fission180_SimBoltConnector", "sim_bolt"),
        item(tr("Rigid Body Connector"), "Fission180_SimRigidConnector", "sim_rigid_connector"),
        SEP,
        item(tr("Rigid Bodies"), "Fission180_SimRigidBodies", "sim_rigid_bodies"),
        item(tr("Prescribed Translation"), "Fission180_SimPrescribedTranslation", "sim_translation"),
        item(tr("Prescribed Rotation"), "Fission180_SimPrescribedRotation", "sim_rotation"),
    ],
)
SIM_LOADS = group(
    "sim_loads",
    tr("LOADS"),
    ["Structural Loads"],  # no-tr
    [
        item(tr("Structural Loads"), "Fission180_SimLoads", "sim_loads"),  # owner: sim-ui
        item(tr("Thermal Loads"), "Fission180_SimThermalLoads", "sim_heat_flux"),
        item(tr("Injection Locations"), "Fission180_SimInjectionLocations", "sim_injection"),
        item(
            tr("Toggle Gravity On/Off"),
            "Fission180_SimGravity",
            "sim_gravity",
            toggle="simulation_ui:gravity_on",
        ),  # owner: sim-ui
        SEP,
        item(tr("Linear Global Load"), "Fission180_SimLinearLoad", "sim_global_linear"),
        item(tr("Angular Global Load"), "Fission180_SimAngularLoad", "sim_global_angular"),
        SEP,
        item(tr("Point Mass (Auto)"), "Fission180_SimPointMassAuto", "sim_point_mass_auto"),
        item(tr("Point Mass (Manual)"), "Fission180_SimPointMassManual", "sim_point_mass_manual"),
        SEP,
        item(tr("Initial Linear Velocity"), "Fission180_SimLinearVelocity", "sim_linear_velocity"),
        item(tr("Initial Angular Velocity"), "Fission180_SimAngularVelocity", "sim_angular_velocity"),
        item(tr("Drop Test"), "Fission180_SimDropTest", "sim_drop_test"),
    ],
)
SIM_COOLING = group(
    "sim_cooling",
    tr("COOLING"),
    ["Cooling"],
    [
        item(
            tr("Cooling"),
            "Fission180_SimCooling",
            "sim_cooling",
            note=tr("Electronics Cooling: heat sources, fans, vents, circuit boards"),
        ),
        item(tr("Airflow Settings"), "Fission180_SimAirflow", "sim_airflow"),
    ],
)
# (this group and SIMR_SHAPE show only in a study of their type: simulation_own.show_groups)
SIM_SHAPE = group(
    "sim_shape",
    tr("SHAPE OPTIMIZATION"),
    ["Preserve Region", "Shape Criteria"],  # no-tr
    [
        item(tr("Preserve Region"), "Fission180_SimPreserveRegion", "sim_preserve"),
        item(tr("Symmetry"), "Fission180_SimShapeSymmetry", "sim_shape_symmetry"),
        item(tr("Shape Criteria"), "Fission180_SimShapeCriteria", "sim_shape_criteria"),
    ],
)
SIM_CONTACTS = group(
    "sim_contacts",
    tr("CONTACTS"),
    ["Automatic Contacts"],  # no-tr
    [
        item(tr("Automatic Contacts"), "Fission180_SimAutoContacts", "sim_contacts"),  # owner: sim-ui
        item(tr("Manual Contacts"), "Fission180_SimManualContacts", "sim_manual_contacts"),
        item(
            tr("Contact Manager"), "Fission180_SimContactManager", "sim_contact_manager"
        ),  # owner: sim-ui
    ],
)
SIM_DISPLAY = group(
    "sim_display",
    tr("DISPLAY"),
    ["DOF View"],
    [
        item(
            tr("DOF View"), "Fission180_SimDOFView", "sim_dof", toggle="simulation_ui:dof_on"
        ),  # owner: sim-ui
        item(
            tr("Show Mesh"),
            "Fission180_SimShowMesh",
            "sim_mesh",
            toggle="simulation_solve_dialog:mesh_shown",
        ),  # owner: sim-ui
    ],
)
SIM_MANAGE = group(
    "sim_manage",
    tr("MANAGE"),
    ["Settings"],
    [
        item(tr("Settings"), "Fission180_SimSettings", "sim_settings"),  # owner: sim-ui
        item(tr("Local Mesh Control"), "Fission180_SimLocalMesh", "sim_local_mesh"),  # owner: sim-ui
        item(tr("Load Case Attributes"), "Fission180_SimAttributes", "sim_attributes"),  # sim-ui
        item(tr("Process Settings"), "Fission180_SimProcessSettings", "sim_process"),
    ],
)
SIM_SOLVE = group(
    "sim_solve",
    tr("SOLVE"),
    ["Pre-check", "Solve"],
    [
        item(tr("Setup Summary"), "Fission180_SimSetupSummary", "sim_precheck"),
        item(tr("Pre-check"), "Fission180_SimPrecheck", "sim_precheck"),  # owner: sim-ui
        item(tr("Solve"), "Fission180_SimSolve", "sim_solve"),  # owner: sim-ui
        item(tr("Solve Configurations"), "Fission180_SimSolveConfigurations", "sim_solve_configurations"),
        item(tr("Generate Mesh"), "Fission180_SimGenerateMesh", "sim_mesh"),  # owner: sim-ui
        item(tr("Job Status"), "Fission180_SimJobStatus", "sim_job_status"),  # owner: sim-ui
    ],
)
SIM_SOLVE["one"] = "Solve"  # (the icon that stays on a narrow window)
# The right-click marking menu in the SIMULATION workspace (Fusion's offers the setup's
# commands there, not the design's; the places are Fission 180's choice). No Delete: in
# SIMULATION the design is not changed (a study item is deleted from the browser).
# owner: sim-ui (simulation_ui.open_marking_menu)
SIM_MARKING_MENU = [
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("Study Materials"), "Fission180_SimStudyMaterials", "sim_materials"),
    item(tr("Structural Loads"), "Fission180_SimLoads", "sim_loads"),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("Structural Constraints"), "Fission180_SimConstraints", "sim_constraints"),
    item(tr("Pre-check"), "Fission180_SimPrecheck", "sim_precheck"),
    item(tr("Solve"), "Fission180_SimSolve", "sim_solve"),
    item(tr("Settings"), "Fission180_SimSettings", "sim_settings"),
]
SIM_MARKING_LIST = [
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    item(tr("Generate Mesh"), "Fission180_SimGenerateMesh", "sim_mesh"),
    item(tr("Local Mesh Control"), "Fission180_SimLocalMesh", "sim_local_mesh"),
    item(tr("DOF View"), "Fission180_SimDOFView", "sim_dof"),
    SEP,
    item(tr("Hide"), "Std_HideSelection", "nav_display"),
    item(tr("Show All"), ("Fission180_ShowAll", "Std_ShowObjects"), "nav_display"),
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item(tr("Look At"), ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item(tr("Set Orbit Center"), "Fission180_SetOrbitCenter", "orbit_center"),
    item(tr("Reset Orbit Center"), "Fission180_ResetOrbitCenter", "orbit_center"),
]
# The right-click ring while the RESULTS tab shows (sim QA): the result tools Fusion offers
# there instead of SETUP's (simulation_ui.open_marking_menu picks it by the tab)
SIMR_MARKING_MENU = [
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("Surface Probes"), "Fission180_SimResultsProbes", "simr_probe"),
    item(
        tr("Show Min/Max"),
        "Fission180_SimResultsMinMax",
        "simr_minmax",
        toggle="simulation_results_ui:minmax_on",
    ),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(
        tr("Animate"),
        "Fission180_SimResultsAnimate",
        "simr_animate",
        toggle="simulation_results_ui:animation_on",
    ),
    item(tr("Results Details"), "Fission180_SimResultsDetails", "simr_details"),
    item(tr("Finish Results"), "Fission180_SimResultsFinish", "simr_finish"),
    item(tr("Report"), "Fission180_SimResultsReport", "simr_report"),
]
SIMR_MARKING_LIST = [
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    item(tr("Slice Plane"), "Fission180_SimResultsSlice", "simr_slice"),
    item(tr("Reaction Force"), "Fission180_SimResultsReactions", "simr_reaction"),
    item(
        tr("Show Mesh"), "Fission180_SimResultsMesh", "simr_mesh", toggle="simulation_results_ui:mesh_on"
    ),
    SEP,
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item(tr("Look At"), ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item(tr("Set Orbit Center"), "Fission180_SetOrbitCenter", "orbit_center"),
    item(tr("Reset Orbit Center"), "Fission180_ResetOrbitCenter", "orbit_center"),
]
SIMR_SHAPE = group(
    "simr_shape",
    tr("SHAPE OPTIMIZATION"),
    ["Create Body", "Shape Criteria"],  # no-tr
    [
        item(tr("Create Body"), "Fission180_SimShapeCreate", "sim_shape_create"),
        item(tr("Create Mesh Body"), "Fission180_SimShapeCreateMesh", "sim_shape_create"),
        SEP,
        item(tr("Shape Criteria"), "Fission180_SimShapeCriteria", "sim_shape_criteria"),
    ],
)
SIMR_TOOLS = group(
    "simr_tools",
    tr("RESULT TOOLS"),
    ["Animate", "Results Details", "Report"],  # no-tr
    [
        item(
            tr("Animate"),
            "Fission180_SimResultsAnimate",
            "simr_animate",
            toggle="simulation_results_ui:animation_on",
        ),  # owner: sim-results
        item(tr("Results Details"), "Fission180_SimResultsDetails", "simr_details"),  # owner: sim-results
        item(
            tr("Convergence Plot"),
            "Fission180_SimResultsConvergence",
            "simr_convergence",
            note=tr("Only for a study solved with adaptive mesh refinement (Settings)"),
        ),  # owner: sim-results
        item(
            tr("Legend Min/Max"),
            "Fission180_SimResultsRange",
            "simr_range",
            note=tr("The values the legend's colours run between (not for the safety factor)"),
        ),  # owner: sim-results
        item(
            tr("Compare"),
            "Fission180_SimResultsCompare",
            "simr_compare",
            toggle="simulation_results_ui:comparing",
            note=tr("Two to four studies in split views on one colour scale"),
        ),  # owner: sim-results
        item(tr("Report"), "Fission180_SimResultsReport", "simr_report"),  # owner: sim-results
    ],
)
_SIMR_DEFORM = "simulation_results_ui:deform_"  # owner: sim-results (the ticked scale)
SIMR_DEFORMATION = group(
    "simr_deformation",
    tr("DEFORMATION"),
    [],
    [
        item(
            tr("Undeformed"),
            "Fission180_SimResultsUndeformed",
            "simr_deform_none",
            checked=_SIMR_DEFORM + "undeformed",
        ),
        item(
            tr("Actual"),
            "Fission180_SimResultsActual",
            "simr_deform_actual",
            checked=_SIMR_DEFORM + "actual",
        ),
        item(
            tr("Adjusted x 0.5"),
            "Fission180_SimResultsAdjustedHalf",
            "simr_deform_half",
            checked=_SIMR_DEFORM + "adjusted_half",
        ),
        item(
            tr("Adjusted"),
            "Fission180_SimResultsAdjusted",
            "simr_deform_adjusted",
            checked=_SIMR_DEFORM + "adjusted",
        ),
        item(
            tr("Adjusted x 2"),
            "Fission180_SimResultsAdjusted2",
            "simr_deform_x2",
            checked=_SIMR_DEFORM + "adjusted_2",
        ),
        item(
            tr("Adjusted x 5"),
            "Fission180_SimResultsAdjusted5",
            "simr_deform_x5",
            checked=_SIMR_DEFORM + "adjusted_5",
        ),
    ],
)
SIMR_DISPLAY = group(
    "simr_display",
    tr("DISPLAY"),
    ["Show Mesh"],  # no-tr
    [
        item(
            tr("Show Mesh"),
            "Fission180_SimResultsMesh",
            "simr_mesh",
            toggle="simulation_results_ui:mesh_on",
        ),  # owner: sim-results
        item(
            tr("Wireframe"),
            "Fission180_SimResultsWire",
            "simr_wireframe",
            toggle="simulation_results_ui:wire_on",
        ),
        item(
            tr("Undeformed Model"),
            "Fission180_SimResultsGhost",
            "simr_ghost",
            toggle="simulation_results_ui:ghost_on",
        ),  # owner: sim-results
        item(
            tr("Loads and Constraints"),
            "Fission180_SimResultsLoads",
            "simr_loads",
            toggle="simulation_results_ui:loads_on",
            note=tr("The loads and constraints drawn on the results (with the SETUP tab's glyphs)"),
        ),  # owner: sim-results
    ],
)
SIMR_COOLING = group(
    "simr_cooling",
    tr("COOLING"),
    ["Cooling Results"],  # no-tr
    [
        item(
            tr("Cooling Results"),
            "Fission180_SimResultsCooling",
            "simr_cooling",
            note=tr("Electronics Cooling: every part against its limit, fans, vents, the air on a cut"),
        ),
    ],
)
SIMR_INSPECT = group(
    "simr_inspect",
    tr("INSPECT"),
    ["Surface Probes", "Slice Plane"],  # no-tr
    [
        item(tr("Surface Probes"), "Fission180_SimResultsProbes", "simr_probe"),  # owner: sim-results
        item(
            tr("Show Min/Max"),
            "Fission180_SimResultsMinMax",
            "simr_minmax",
            toggle="simulation_results_ui:minmax_on",
        ),  # owner: sim-results
        item(
            tr("Reaction Force"),
            "Fission180_SimResultsReactions",
            "simr_reaction",
            note=tr("The force each constraint takes (when the solve worked them out)"),
        ),  # owner: sim-results
        item(tr("Slice Plane"), "Fission180_SimResultsSlice", "simr_slice"),  # owner: sim-results
        SEP,
        item(
            tr("Point Probes"), "Fission180_SimResultsPointProbes", "simr_point_probe"
        ),  # owner: sim-results
        item(tr("Iso-surface"), "Fission180_SimResultsIso", "simr_iso"),  # owner: sim-results
        item(
            tr("Heat Curve"),
            "Fission180_SimResultsHeatCurve",
            "simr_heat_curve",
            note=tr("Fission 180's own: Fusion's Thermal study has no time"),
        ),
        item(
            tr("Shake Curve"),
            "Fission180_SimResultsShakeCurve",
            "simr_shake_curve",
            note=tr("Fission 180's own: how far points swing at every frequency"),
        ),
        item(
            tr("Step Curve"),
            "Fission180_SimResultsStepCurve",
            "simr_step_curve",
            note=tr("a result or a reaction force over the steps of a nonlinear study"),
        ),
        item(
            tr("Solver Data"), "Fission180_SimResultsSolverData", "simr_solver_data"
        ),  # owner: sim-results
        SEP,
        item(tr("Measure"), ("Fission180_Measure", "Std_Measure"), "measure"),
    ],
)
SIMR_FINISH = group(
    "simr_finish",
    tr("FINISH RESULTS"),
    ["Finish Results"],  # no-tr
    [
        item(tr("Finish Results"), "Fission180_SimResultsFinish", "simr_finish"),  # owner: sim-results
    ],
)

TABS = [
    {
        "id": "solid",
        "title": tr("SOLID"),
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
        "title": tr("SURFACE"),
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
        "title": tr("MESH"),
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
        "title": tr("SHEET METAL"),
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
        "title": tr("PLASTIC"),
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
        "title": tr("UTILITIES"),
        "groups": [UTIL_MAKE, UTIL_ADDINS, UTIL_AI, UTIL_FREECAD, UTIL_UTILITY],
    },
    {
        "id": "sketch",
        "title": tr("SKETCH"),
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
        "title": tr("DRAWING"),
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
        "title": tr("DIRECT MESH EDITING"),
        "contextual": True,
        "groups": [MESH_DIRECT_PREPARE, MESH_DIRECT_MODIFY, MESH_DIRECT_SELECT, MESH_DIRECT_FINISH],
    },
    {
        "id": "form",
        "title": tr("FORM"),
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
        "title": tr("FLAT PATTERN"),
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
        "title": tr("SETUP"),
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
        "title": tr("RESULTS"),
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
    tr("SETUP", about="machining: how the part lies on the machine"),
    ["New Setup"],  # no-tr
    [
        item(tr("New Setup"), "Fission180_CamNewSetup", "cam_setup"),
    ],
)
CAM_2D = group(
    "cam_2d",
    "2D",
    ["2D Adaptive Clearing", "2D Pocket", "Face", "2D Contour"],  # no-tr
    [
        item(tr("2D Adaptive Clearing"), "Fission180_CamAdaptive2D", "cam_adaptive2d"),
        item(tr("2D Pocket"), "Fission180_CamPocket2D", "cam_pocket2d"),
        item(tr("Face", about="machining operation"), "Fission180_CamFace", "cam_face"),
        item(tr("2D Contour"), "Fission180_CamContour2D", "cam_contour2d"),
        item(tr("Slot", about="machining operation"), "Fission180_CamSlot", "cam_slot"),
        item(tr("Trace", about="machining operation"), "Fission180_CamTrace", "cam_trace"),
        item(tr("Thread", about="machining operation"), "Fission180_CamThread", "cam_thread"),
        item(tr("Bore"), "Fission180_CamBore", "cam_bore"),
        item(tr("Circular", about="machining operation"), "Fission180_CamCircular", "cam_circular"),
        item(tr("Engrave"), "Fission180_CamEngrave", "cam_engrave"),
        item(tr("2D Chamfer"), "Fission180_CamChamfer2D", "cam_chamfer2d"),
    ],
)
CAM_3D = group(
    "cam_3d",
    "3D",
    ["Adaptive Clearing", "Pocket Clearing", "Parallel", "Contour"],  # no-tr
    [
        item(tr("Adaptive Clearing"), "Fission180_CamAdaptive3D", "cam_adaptive3d"),
        item(tr("Pocket Clearing"), "Fission180_CamPocket3D", "cam_pocket3d"),
        item(tr("Parallel", about="machining operation"), "Fission180_CamParallel", "cam_parallel"),
        item(tr("Contour"), "Fission180_CamContour3D", "cam_contour3d"),
        item(tr("Scallop"), "Fission180_CamScallop", "cam_scallop"),
        item(tr("Pencil"), "Fission180_CamPencil", "cam_pencil"),
        item(tr("Spiral"), "Fission180_CamSpiral", "cam_spiral"),
        item(tr("Radial"), "Fission180_CamRadial", "cam_radial"),
    ],
)
CAM_DRILLING = group(
    "cam_drilling",
    tr("DRILLING"),
    ["Drill"],
    [
        item(tr("Drill"), "Fission180_CamDrill", "cam_drill"),
    ],
)
CAM_ACTIONS = group(
    "cam_actions",
    tr("ACTIONS"),
    ["Generate", "Simulate", "Post Process"],  # no-tr
    [
        item(tr("Generate"), "Fission180_CamGenerate", "cam_generate"),
        item(tr("Simulate"), "Fission180_CamSimulate", "cam_simulate"),
        item(tr("Post Process"), "Fission180_CamPostProcess", "cam_post"),
        item(tr("NC Program"), "Fission180_CamNCProgram", "cam_post"),
        item(tr("Setup Sheet"), "Fission180_CamSetupSheet", "cam_sheet"),
    ],
)
CAM_MANAGE = group(
    "cam_manage",
    tr("MANAGE"),
    ["Tool Library"],  # no-tr
    [
        item(tr("Tool Library"), "Fission180_CamToolLibrary", "cam_tools"),
    ],
)
TABS.append(
    {
        "id": "cam_milling",
        "title": tr("MILLING"),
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
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("New Setup"), "Fission180_CamNewSetup", "cam_setup"),
    item(tr("2D Contour"), "Fission180_CamContour2D", "cam_contour2d"),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("2D Pocket"), "Fission180_CamPocket2D", "cam_pocket2d"),
    item(tr("Generate"), "Fission180_CamGenerate", "cam_generate"),
    item(tr("Simulate"), "Fission180_CamSimulate", "cam_simulate"),
    item(tr("Post Process"), "Fission180_CamPostProcess", "cam_post"),
]
CAM_MARKING_LIST = [
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    item(tr("Face", about="machining operation"), "Fission180_CamFace", "cam_face"),
    item(tr("Drill"), "Fission180_CamDrill", "cam_drill"),
    item(tr("Tool Library"), "Fission180_CamToolLibrary", "cam_tools"),
    SEP,
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item(tr("Look At"), ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item(tr("Set Orbit Center"), "Fission180_SetOrbitCenter", "orbit_center"),
    item(tr("Reset Orbit Center"), "Fission180_ResetOrbitCenter", "orbit_center"),
]

# Right-click on a drawing's sheet (drawing_menu_ui.py puts Edit ... of the thing under the mouse
# on top of the list). Which commands Fusion's ring holds there could not be looked up.
DRAWING_MARKING_MENU = [
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("Dimension"), "Fission180_DrawingDimension", "dw_dimension", "D"),
    item(tr("Projected View"), "Fission180_DrawingProjectedView", "dw_projected_view"),
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    item(tr("Text"), "Fission180_DrawingText", "dw_text"),
    item(tr("Center Mark"), "Fission180_DrawingCenterMark", "dw_center_mark"),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("Delete"), "Fission180_DrawingDelete", "delete", "Del"),  # no-tr
]
DRAWING_MARKING_LIST = [
    item(tr("Arrange Dimensions"), "Fission180_DrawingArrangeDimensions", "dw_dimension"),
    item(tr("Create Sketch"), "Fission180_DrawingSketch", "sketch_create"),
    item(tr("Move"), "Fission180_DrawingMove", "move"),
    item(tr("Base View"), "Fission180_DrawingBaseView", "dw_base_view"),
    SEP,
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
]

# -- ANIMATION workspace (wave 7, animation: storyboards, exploded views, Publish Video) --------
# Fusion's ANIMATION toolbar: STORYBOARD, TRANSFORM, ANNOTATION, VIEW, PUBLISH
# (docs/fission180/parity/animation.md). owner: animation (animation_ui.py); the tab is added
# to TABS here, in a block of its own.
ANIM_STORYBOARD = group(
    "anim_storyboard",
    tr("STORYBOARD"),
    ["New Storyboard"],  # no-tr
    [
        item(tr("New Storyboard"), "Fission180_AnimNewStoryboard", "anim_storyboard"),
    ],
)
ANIM_TRANSFORM = group(
    "anim_transform",
    tr("TRANSFORM"),
    ["Transform Components", "Auto Explode: One Level", "Auto Explode: All Levels"],  # no-tr
    [
        item(tr("Transform Components"), "Fission180_AnimTransform", "anim_transform"),
        item(tr("Restore Home"), "Fission180_AnimRestoreHome", "anim_home"),
        SEP,
        item(tr("Auto Explode: One Level"), "Fission180_AnimExplodeOne", "anim_explode_one"),
        item(tr("Auto Explode: All Levels"), "Fission180_AnimExplodeAll", "anim_explode_all"),
        item(tr("Manual Explode"), "Fission180_AnimManualExplode", "anim_explode_manual"),
        SEP,
        item(tr("Show/Hide"), "Fission180_AnimShowHide", "anim_showhide"),
    ],
)
ANIM_ANNOTATION = group(
    "anim_annotation",
    tr("ANNOTATION"),
    ["Create Callout"],  # no-tr
    [
        item(tr("Create Callout"), "Fission180_AnimCallout", "anim_callout"),
    ],
)
ANIM_VIEW = group(
    "anim_view",
    tr("VIEW"),
    ["View"],
    [
        item(
            tr("View"),
            "Fission180_AnimView",
            "anim_view",
            note=tr("On: orbiting, panning and zooming with the playhead past the scratch zone "
            "is recorded as a View action. Off: the view is yours."),
            toggle="animation_ui:recording",
        ),
    ],
)
ANIM_PUBLISH = group(
    "anim_publish",
    tr("PUBLISH"),
    ["Publish Video"],  # no-tr
    [
        item(tr("Publish Video"), "Fission180_AnimPublishVideo", "anim_publish"),
    ],
)
TABS.append(
    {
        "id": "anim_animation",
        "title": tr("ANIMATION"),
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
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("Transform Components"), "Fission180_AnimTransform", "anim_transform"),
    item(tr("Show/Hide"), "Fission180_AnimShowHide", "anim_showhide"),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("Auto Explode: One Level"), "Fission180_AnimExplodeOne", "anim_explode_one"),
    item(tr("Restore Home"), "Fission180_AnimRestoreHome", "anim_home"),
    item(tr("Create Callout"), "Fission180_AnimCallout", "anim_callout"),
    item(tr("Publish Video"), "Fission180_AnimPublishVideo", "anim_publish"),
]
ANIM_MARKING_LIST = [
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    item(tr("Auto Explode: All Levels"), "Fission180_AnimExplodeAll", "anim_explode_all"),
    item(tr("Manual Explode"), "Fission180_AnimManualExplode", "anim_explode_manual"),
    item(tr("New Storyboard"), "Fission180_AnimNewStoryboard", "anim_storyboard"),
    SEP,
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item(tr("Look At"), ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item(tr("Set Orbit Center"), "Fission180_SetOrbitCenter", "orbit_center"),
    item(tr("Reset Orbit Center"), "Fission180_ResetOrbitCenter", "orbit_center"),
]

# -- RENDER workspace (track F: photo-like pictures, docs/fission180/render.md) -------------------
# Fusion's RENDER toolbar: SETUP, IN-CANVAS RENDER, RENDER. owner: render_ui.py; the tab is added
# to TABS here, in a block of its own.
RENDER_SETUP = group(
    "rnd_setup",
    tr("SETUP", about="group with rules, looks and scene"),
    ["Appearance", "Scene Settings"],  # no-tr
    [
        item(tr("Appearance"), ("Fission180_Appearance", "Std_SetAppearance"), "appearance", "A"),
        item(tr("Scene Settings"), "Fission180_RenderScene", "render_scene"),
        item(tr("Lamps"), "Fission180_RenderLamps", "render_lamps"),
        item(tr("Decal"), "Fission180_Decal", "decal", note=tr("A picture on a face, flat or curved.")),
        _same(SOLID_MODIFY, "Texture Map Controls"),  # no-tr
    ],
)
RENDER_CANVAS = group(
    "rnd_canvas",
    tr("IN-CANVAS RENDER"),
    ["In-canvas Render"],  # no-tr
    [
        item(tr("In-canvas Render"), "Fission180_RenderCanvas", "render_canvas"),
    ],
)
RENDER_RENDER = group(
    "rnd_render",
    tr("RENDER"),
    ["Render"],
    [
        item(tr("Render"), "Fission180_RenderPicture", "render_picture"),
        item(tr("Turntable"), "Fission180_RenderTurntable", "render_turntable"),
    ],
)
TABS.append(
    {
        "id": "rnd_render",
        "title": tr("RENDER"),
        "contextual": True,
        "groups": [RENDER_SETUP, RENDER_CANVAS, RENDER_RENDER, SELECT],
    }
)
# The right-click marking menu in the RENDER workspace (render_ui.open_marking_menu)
RENDER_MARKING_MENU = [
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("Render"), "Fission180_RenderPicture", "render_picture"),
    item(tr("Scene Settings"), "Fission180_RenderScene", "render_scene"),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("Appearance"), ("Fission180_Appearance", "Std_SetAppearance"), "appearance", "A"),
    item(tr("Decal"), "Fission180_Decal", "decal"),
    item(tr("Look At"), ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
]
RENDER_MARKING_LIST = [
    item(tr("In-canvas Render"), "Fission180_RenderCanvas", "render_canvas"),
    item(tr("Lamps"), "Fission180_RenderLamps", "render_lamps"),
    item(tr("Turntable"), "Fission180_RenderTurntable", "render_turntable"),
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    _same(SOLID_MODIFY, "Texture Map Controls"),  # no-tr
    SEP,
    item(tr("Set Orbit Center"), "Fission180_SetOrbitCenter", "orbit_center"),
    item(tr("Reset Orbit Center"), "Fission180_ResetOrbitCenter", "orbit_center"),
]

# -- GENERATIVE DESIGN workspace (docs/fission180/generative-design.md) ------------------------------
# owner: generative_ui.py. The constraints and loads are the Simulation's own dialogs.
GEN_STUDY = group(
    "gen_study",
    tr("STUDY"),
    ["New Study"],  # no-tr
    [
        item(tr("New Study"), "Fission180_GenNewStudy", "gen_new_study"),
        item(tr("Study Settings"), "Fission180_GenSettings", "sim_settings"),
    ],
)
GEN_SPACE = group(
    "gen_space",
    tr("DESIGN SPACE"),
    ["Keep", "Avoid"],
    [
        item(tr("Keep"), "Fission180_GenKeep", "gen_keep"),
        item(tr("Avoid"), "Fission180_GenAvoid", "gen_avoid"),
        item(tr("Starting Shape"), "Fission180_GenStart", "gen_start"),
        item(tr("Symmetry"), "Fission180_GenSymmetry", "gen_symmetry"),
        SEP,
        item(tr("Preview Space"), "Fission180_GenPreviewSpace", "gen_space", toggle="generative_ui:space_on"),
    ],
)
GEN_CONDITIONS = group(
    "gen_conditions",
    tr("CONDITIONS"),
    ["Structural Constraints", "Structural Loads"],  # no-tr
    [
        item(tr("Structural Constraints"), "Fission180_GenConstraints", "sim_constraints"),
        item(tr("Structural Loads"), "Fission180_GenLoads", "sim_loads"),
        item(tr("New Load Case"), "Fission180_GenLoadCase", "sim_loadcase"),
        item(tr("Gravity"), "Fission180_GenGravity", "sim_gravity"),
    ],
)
GEN_CRITERIA = group(
    "gen_criteria",
    tr("CRITERIA"),
    ["Objective", "Ways of Making"],  # no-tr
    [
        item(tr("Objective"), "Fission180_GenObjective", "gen_objective"),
        item(tr("Ways of Making"), "Fission180_GenWays", "gen_ways"),
    ],
)
GEN_MATERIALS = group(
    "gen_materials",
    tr("MATERIALS"),
    ["Study Materials"],  # no-tr
    [
        item(tr("Study Materials"), "Fission180_GenMaterials", "sim_materials"),
        item(tr("Manage Physical Materials"), ("Fission180_ManageMaterials", "Material_Edit"), "material"),
    ],
)
GEN_GENERATE = group(
    "gen_generate",
    tr("GENERATE"),
    ["Pre-check", "Generate"],
    [
        item(tr("Pre-check"), "Fission180_GenPrecheck", "sim_precheck"),
        item(tr("Generate"), "Fission180_GenGenerate", "gen_generate"),
    ],
)
GEN_GENERATE["one"] = "Generate"  # (the icon that stays on a narrow window)
GEN_EXPLORE = group(
    "gen_explore",
    tr("EXPLORE"),
    ["Explore"],
    [item(tr("Explore"), "Fission180_GenExplore", "gen_explore")],
)
TABS.append(
    {
        "id": "gen_design",
        "title": tr("GENERATIVE DESIGN"),
        "contextual": True,
        "groups": [
            GEN_STUDY, GEN_SPACE, GEN_CONDITIONS, GEN_CRITERIA, GEN_MATERIALS, GEN_GENERATE, GEN_EXPLORE, INSPECT, SELECT,
        ],
    }
)  # fmt: skip
GEN_MARKING_MENU = [  # (generative_ui.open_marking_menu)
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("Generate"), "Fission180_GenGenerate", "gen_generate"),
    item(tr("Structural Loads"), "Fission180_GenLoads", "sim_loads"),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("Structural Constraints"), "Fission180_GenConstraints", "sim_constraints"),
    item(tr("Keep"), "Fission180_GenKeep", "gen_keep"),
    item(tr("Avoid"), "Fission180_GenAvoid", "gen_avoid"),
    item(tr("Explore"), "Fission180_GenExplore", "gen_explore"),
]
GEN_MARKING_LIST = [
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    item(tr("Objective"), "Fission180_GenObjective", "gen_objective"),
    item(tr("Ways of Making"), "Fission180_GenWays", "gen_ways"),
    item(tr("Study Materials"), "Fission180_GenMaterials", "sim_materials"),
    item(tr("Preview Space"), "Fission180_GenPreviewSpace", "gen_space"),
    item(tr("Pre-check"), "Fission180_GenPrecheck", "sim_precheck"),
    SEP,
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item(tr("Look At"), ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
]
# -- ELECTRONICS workspace (docs/fission180/parity/electronics.md, section 2; electronics_ui.py) ---------------
# One tab for each editor; the ribbon shows the one of the window in front. To add a command: write its class
# into the COMMANDS of an electronics_*_ui.py, then put its name here in place of None (a command that is None is shown
# greyed: "not available yet"). `key`: works while that editor is in front, by itself (electronics_ui.EditorTab runs
# the entry with that key), also for a letter that means something else in Design. One entry on one line, so that
# branches join. "big" lists the labels shown as large icons.
ELEC_SCH_SWITCH = group(
    "elec_sch_switch",
    tr("SWITCH"),
    ["Switch to PCB Document", "3D PCB"],  # no-tr
    [
        item(tr("Switch to PCB Document"), "Fission180_ElecSwitchPCB", "elec_pcb", "Ctrl+2"),  # no-tr
        item(tr("3D PCB"), "Fission180_Elec3DPCB", "elec_pcb3d", note=tr("The board with its parts, in the design's 3D view")),
        SEP,
        item(tr("New Electronics Design"), "Fission180_NewElectronicsDesign", "elec_new"),
        item(tr("Import Electronics"), "Fission180_ElecImport", "elec_import"),
        item(tr("Export KiCad Project"), "Fission180_ElecExportKiCad", "elec_export_kicad"),
        item(tr("Reference a Schematic"), None, note=tr("A design holds its schematic itself. Import Electronics brings one in from a file.")),
    ],
)
ELEC_SCH_PLACE = group(
    "elec_sch_place",
    tr("PLACE"),
    ["Place Component", "Move"],  # no-tr
    [
        item(tr("Place Component"), "Fission180_ElecSchPlace", "elec_place", "A"),
        item(tr("Move"), "Fission180_ElecSchMove", "move", "M"),
        item(tr("Insert Electronic Design"), None, note=tr("One electronics design cannot stand inside another yet. Copy and Paste takes parts and wires over.")),
    ],
)
ELEC_SCH_CONNECT = group(
    "elec_sch_connect",
    tr("CONNECT"),
    ["Net", "Name", "Label", "Junction"],
    [
        item(tr("Net"), "Fission180_ElecSchNet", "elec_net", "R"),
        item(tr("Name"), "Fission180_ElecSchName", "elec_name", "N"),
        item(tr("Label"), "Fission180_ElecSchLabel", "elec_label"),
        item(tr("Junction"), "Fission180_ElecSchJunction", "elec_junction"),
        item(tr("No Connect"), "Fission180_ElecSchNoConnect", "elec_no_connect"),
        item(tr("Net Breakout"), "Fission180_ElecSchNetBreakout", "elec_net_breakout"),
        SEP,
        item(tr("Bus"), "Fission180_ElecSchBus", "elec_bus"),
        item(tr("Bus Breakout"), "Fission180_ElecSchBusBreakout", "elec_bus_breakout"),
        item(tr("Module"), "Fission180_ElecSchModule", "elec_module"),
        item(tr("Port"), "Fission180_ElecSchPort", "elec_port"),
    ],
)
ELEC_SCH_MODIFY = group(
    "elec_sch_modify",
    tr("MODIFY"),
    ["Rotate", "Mirror", "Value"],
    [
        item(tr("Rotate"), "Fission180_ElecSchRotate", "elec_rotate"),
        item(tr("Mirror"), "Fission180_ElecSchMirror", "mirror"),
        item(tr("Align"), "Fission180_ElecSchAlign", "elec_align"),
        SEP,
        item(tr("Value"), "Fission180_ElecSchValue", "elec_value", "V"),
        item(tr("Attribute"), "Fission180_ElecSchAttribute", "elec_attribute"),
        item(tr("Replace"), "Fission180_ElecSchReplace", "elec_replace"),
        item(tr("Pin Swap"), "Fission180_ElecSchPinSwap", "elec_pin_swap"),
        item(tr("Gate Swap"), "Fission180_ElecSchGateSwap", "elec_gate_swap"),
        SEP,
        item(tr("Miter"), "Fission180_ElecSchMiter", "elec_miter"),
        item(tr("Split"), "Fission180_ElecSchSplit", "elec_split"),
        item(tr("Optimize"), "Fission180_ElecSchOptimize", "elec_optimize"),
        item(tr("Renumber Designators"), "Fission180_ElecSchRenumber", "elec_renumber"),
        item(tr("Delete"), "Fission180_ElecSchDelete", "delete", "Del"),  # no-tr
    ],
)
ELEC_SCH_DOCUMENT = group(
    "elec_sch_document",
    tr("DOCUMENT"),
    ["Line", "Text"],
    [
        item(tr("Line"), "Fission180_ElecSchLine", "sk_line"),
        item(tr("Text"), "Fission180_ElecSchText", "sk_text", "T"),
        item(tr("Arc"), "Fission180_ElecSchArc", "sk_arc"),
        item(tr("Circle"), "Fission180_ElecSchCircle", "sk_circle"),
        item(tr("Rectangle"), "Fission180_ElecSchRectangle", "sk_rectangle"),
        item(tr("Polygon Shape"), "Fission180_ElecSchPolygon", "sk_polygon"),
    ],
)
ELEC_SCH_VALIDATE = group(
    "elec_sch_validate",
    tr("VALIDATE"),
    ["ERC", "Errors"],
    [
        item(tr("ERC"), "Fission180_ElecSchERC", "elec_erc", "Ctrl+E"),  # no-tr
        item(tr("Errors"), "Fission180_ElecSchErrors", "elec_errors"),
        item(tr("Class", about="net class"), "Fission180_ElecSchClass", "elec_classes"),
    ],
)
ELEC_SCH_SIMULATE = group(
    "elec_sch_simulate",
    tr("SIMULATE"),
    ["Simulate", "Voltage Probe"],  # no-tr
    [
        item(tr("Add Model"), "Fission180_ElecSimModel", "elec_model"),
        item(tr("Voltage Probe"), "Fission180_ElecSimVoltage", "elec_probe_v"),
        item(tr("Phase Probe"), "Fission180_ElecSimPhase", "elec_probe_phase"),
        item(tr("Source Setup"), "Fission180_ElecSimSource", "elec_source"),
        item(tr("Simulate"), "Fission180_ElecSimulate", "elec_simulate"),
    ],
)
ELEC_SCH_AUTOMATE = group(
    "elec_sch_automate",
    tr("AUTOMATE"),
    ["Run Script"],  # no-tr
    [
        item(tr("Run ULP"), None, note=tr("ULP is EAGLE's own script language. Run Script runs Python here.")),
        item(tr("Run Script"), "Fission180_ElecSchScript", "elec_script"),
    ],
)
ELEC_SCH_LIBRARY = group(
    "elec_sch_library",
    tr("LIBRARY"),
    ["Open Library Manager"],  # no-tr
    [
        item(tr("Open Library Manager"), "Fission180_ElecLibrary", "elec_library"),
        item(tr("Update Design from All Libraries"), "Fission180_ElecLibUpdateAll", "elec_update"),
    ],
)
ELEC_SCH_SELECT = group(
    "elec_sch_select",
    tr("SELECT"),
    [],
    [
        item(tr("Select"), "Fission180_ElecSchSelect", "select"),
        item(tr("Info"), "Fission180_ElecSchInfo", "elec_info"),
        item(tr("Show", about="find a part or a net and light it up"), "Fission180_ElecSchFind", "elec_find"),
        item(tr("Grid Settings"), "Fission180_ElecSchGrid", "elec_grid"),
        item(tr("Display Layers"), "Fission180_ElecSchLayers", "elec_layers"),
    ],
)
TABS.append(
    {
        "id": "elec_schematic",
        "title": tr("SCHEMATIC"),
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
    tr("SWITCH"),
    ["Switch to Schematic Document", "Push to 3D PCB", "Update from Schematic"],  # no-tr
    [
        item(tr("Switch to Schematic Document"), "Fission180_ElecSwitchSchematic", "elec_schematic", "Ctrl+1"),  # no-tr
        item(tr("Push to 3D PCB"), "Fission180_Elec3DPCB", "elec_pcb3d", note=tr("The 3D board follows by itself: this shows it")),
        item(tr("Push to 3D PCB with Options"), "Fission180_ElecPush3DOptions", "elec_settings"),
        SEP,
        item(tr("Update from Schematic"), "Fission180_ElecPcbUpdate", "elec_update"),
        item(tr("New Electronics Design"), "Fission180_NewElectronicsDesign", "elec_new"),
        item(tr("Import Electronics"), "Fission180_ElecImport", "elec_import"),
        item(tr("Export KiCad Project"), "Fission180_ElecExportKiCad", "elec_export_kicad"),
        item(tr("Reference a PCB"), None, note=tr("A design holds its board itself. Import Electronics brings one in from a file.")),
    ],
)
ELEC_PCB_PLACE = group(
    "elec_pcb_place",
    tr("PLACE"),
    ["Board Shape", "Move"],  # no-tr
    [
        item(tr("Board Shape"), "Fission180_ElecPcbShape", "elec_board_shape"),
        item(tr("Move"), "Fission180_ElecPcbMove", "move", "M"),
        item(tr("Hole"), "Fission180_ElecPcbHole", "elec_hole", "H"),
        item(tr("Lock"), "Fission180_ElecPcbLock", "elec_lock"),
        item(tr("Lock All"), "Fission180_ElecPcbLockAll", "elec_lock_all"),
    ],
)
ELEC_PCB_ROUTE = group(
    "elec_pcb_route",
    tr("ROUTE"),
    ["Route Manual", "Via", "Ratsnest"],  # no-tr
    [
        item(tr("Route Manual"), "Fission180_ElecPcbRoute", "elec_route", "R"),
        item(tr("Route Differential Pair"), "Fission180_ElecPcbPair", "elec_pair", "Ctrl+R"),  # no-tr
        item(tr("Route Multiple"), "Fission180_ElecPcbMultiple", "elec_multiple", "Shift+R"),  # no-tr
        item(tr("Via"), "Fission180_ElecPcbVia", "elec_via", "Alt+V"),  # no-tr
        item(tr("Via Stitching"), "Fission180_ElecPcbStitch", "elec_stitch"),
        SEP,
        item(tr("Fanout Device"), "Fission180_ElecPcbFanout", "elec_fanout"),
        item(tr("Fanout Signal"), "Fission180_ElecPcbFanoutNet", "elec_fanout_net"),
        item(tr("Meander"), None, note=tr("Traces are not lengthened by themselves yet. Route Differential Pair shows the lengths; draw the bends with Route Manual.")),
        item(tr("Ratsnest"), "Fission180_ElecPcbRatsnest", "elec_ratsnest"),
    ],
)
ELEC_PCB_QUICK = group(
    "elec_pcb_quick",
    tr("QUICK ROUTE"),
    ["Autorouter"],
    [
        item(tr("QuickRoute Airwire"), "Fission180_ElecPcbQuickWire", "elec_quick_wire"),
        item(tr("QuickRoute Signal"), "Fission180_ElecPcbQuickNet", "elec_quick_net"),
        item(tr("QuickRoute Multiple"), "Fission180_ElecPcbQuickMany", "elec_quick_many"),
        item(tr("QuickRoute Guided"), None, note=tr("The router cannot follow a sketched path yet. Route Manual goes where you click and round what is in its way.")),
        item(tr("QuickRoute Smooth"), None, note=tr("Finished traces are not laid anew yet. Ripup Connected and then QuickRoute Signal finds a fresh way.")),
        SEP,
        item(tr("Autorouter"), "Fission180_ElecPcbAuto", "elec_autorouter"),
    ],
)
ELEC_PCB_UNROUTE = group(
    "elec_pcb_unroute",
    tr("UNROUTE"),
    ["Ripup"],
    [
        item(tr("Ripup"), "Fission180_ElecPcbRipup", "elec_ripup", "U"),
        item(tr("Ripup Connected"), "Fission180_ElecPcbRipupNet", "elec_ripup_net"),
        item(tr("Ripup Part to Part"), "Fission180_ElecPcbRipupPath", "elec_ripup_path"),
        item(tr("Ripup All"), "Fission180_ElecPcbRipupAll", "elec_ripup_all"),
    ],
)
ELEC_PCB_POUR = group(
    "elec_pcb_pour",
    tr("COPPER POUR"),
    ["Copper Pour"],  # no-tr
    [
        item(tr("Copper Pour"), "Fission180_ElecPcbPour", "elec_pour"),
        item(tr("Copper Pour from Outline"), "Fission180_ElecPcbPourOutline", "elec_pour_outline"),
        item(tr("Copper Pour Cutout"), "Fission180_ElecPcbKeepout", "elec_keepout"),
    ],
)
ELEC_PCB_MODIFY = group(
    "elec_pcb_modify",
    tr("MODIFY"),
    ["Rotate", "Flip"],
    [
        item(tr("Rotate"), "Fission180_ElecPcbRotate", "elec_rotate"),
        item(tr("Flip", about="turn a part over to the other side of the board"), "Fission180_ElecPcbFlip", "elec_flip"),
        item(tr("Align Left"), "Fission180_ElecPcbAlignLeft", "elec_align_left"),
        item(tr("Align Right"), "Fission180_ElecPcbAlignRight", "elec_align_right"),
        item(tr("Align Top"), "Fission180_ElecPcbAlignTop", "elec_align_top"),
        item(tr("Align Bottom"), "Fission180_ElecPcbAlignBottom", "elec_align_bottom"),
        item(tr("Align in a Column"), "Fission180_ElecPcbAlignColumn", "elec_align_column"),
        item(tr("Align in a Row"), "Fission180_ElecPcbAlignRow", "elec_align_row"),
        item(tr("Distribute Across"), "Fission180_ElecPcbSpreadX", "elec_spread_x"),
        item(tr("Distribute Down"), "Fission180_ElecPcbSpreadY", "elec_spread_y"),
        item(tr("Array"), "Fission180_ElecPcbArray", "elec_array"),
        SEP,
        item(tr("Name"), "Fission180_ElecPcbName", "elec_name", "N"),
        item(tr("Value"), "Fission180_ElecPcbValue", "elec_value", "V"),
        item(tr("Replace"), "Fission180_ElecPcbReplace", "elec_replace"),
        SEP,
        item(tr("Miter"), "Fission180_ElecPcbMiter", "elec_miter"),
        item(tr("Split"), "Fission180_ElecPcbSplit", "elec_split"),
        item(tr("Optimize"), "Fission180_ElecPcbOptimize", "elec_optimize"),
        item(tr("Slice"), "Fission180_ElecPcbSlice", "elec_slice"),
        item(tr("Delete"), "Fission180_ElecPcbDelete", "delete", "Del"),  # no-tr
    ],
)
ELEC_PCB_DOCUMENT = group(
    "elec_pcb_document",
    tr("DOCUMENT"),
    ["Line", "Text"],
    [
        item(tr("Line"), "Fission180_ElecPcbLine", "sk_line"),
        item(tr("Text"), "Fission180_ElecPcbText", "sk_text", "T"),
        item(tr("Arc"), "Fission180_ElecPcbArc", "sk_arc"),
        item(tr("Circle"), "Fission180_ElecPcbCircle", "sk_circle"),
        item(tr("Rectangle"), "Fission180_ElecPcbRectangle", "sk_rectangle"),
        item(tr("Polygon Shape"), "Fission180_ElecPcbPolygon", "elec_polygon"),
        item(tr("Dimension"), "Fission180_ElecPcbDimension", "elec_dimension"),
    ],
)
ELEC_PCB_RULES = group(
    "elec_pcb_rules",
    tr("RULES"),
    ["Design Rules", "DRC"],  # (22 icons in all: one too many for a window 1538 wide) # no-tr
    [
        item(tr("Design Rules"), "Fission180_ElecPcbRules", "elec_rules"),
        item(tr("DRC"), "Fission180_ElecPcbDrc", "elec_erc", "Ctrl+D"),  # no-tr
        item(tr("Errors"), "Fission180_ElecPcbErrors", "elec_errors"),
        item(tr("Net Classes"), "Fission180_ElecPcbClasses", "elec_classes"),
        item(tr("Layer Stack Manager"), "Fission180_ElecPcbStack", "elec_stack"),
        item(tr("Design Preferences"), None, note=tr("There is no window of that name: see Grid Settings, Display Layers and Design Rules.")),
    ],
)
ELEC_PCB_MANUFACTURING = group(
    "elec_pcb_manufacturing",
    tr("MANUFACTURING"),
    ["Export Gerber, NC Drill, Assembly and Drawing Outputs"],  # no-tr
    [
        item(tr("CAM Preview"), "Fission180_ElecCamPreview", "elec_cam_preview"),
        item(tr("CAM Processor"), "Fission180_ElecFabrication", "elec_gerber", note=tr("The window with all files for the board maker")),
        item(tr("Export Gerber, NC Drill, Assembly and Drawing Outputs"), "Fission180_ElecFabrication", "elec_gerber"),
        item(tr("Export ODB++"), None, note=tr("This format is not written yet. Board makers take the Gerber and drill files as well.")),
        SEP,
        item(tr("Bill of Materials"), "Fission180_ElecBom", "elec_bom"),
        item(tr("Pick-and-Place List"), "Fission180_ElecPositions", "elec_positions"),
    ],
)
ELEC_PCB_LIBRARY = group(
    "elec_pcb_library",
    tr("LIBRARY"),
    ["Open Library Manager"],  # no-tr
    [
        item(tr("Open Library Manager"), "Fission180_ElecLibrary", "elec_library"),
        item(tr("Update Design from All Libraries"), "Fission180_ElecLibUpdateAll", "elec_update"),
    ],
)
ELEC_PCB_SELECT = group(
    "elec_pcb_select",
    tr("SELECT"),
    ["Select", "View from Below"],  # no-tr
    [
        item(tr("Select"), "Fission180_ElecPcbSelect", "select"),
        item(tr("Info"), "Fission180_ElecPcbInfo", "elec_info"),
        item(tr("Show", about="find a part or a net and light it up"), "Fission180_ElecPcbShow", "elec_show"),
        item(tr("Measure"), "Fission180_ElecPcbMeasure", "elec_measure"),
        item(tr("Grid Settings"), "Fission180_ElecPcbGrid", "elec_grid"),
        item(tr("Display Layers"), "Fission180_ElecPcbLayers", "elec_layers"),
        item(tr("View from Below"), "Fission180_ElecPcbBelow", "elec_below", "F"),
    ],
)
TABS.append(
    {
        "id": "elec_pcb",
        "title": tr("2D PCB"),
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
    tr("PCB"),
    ["New Electronics Design", "Schematic", "2D PCB"],  # no-tr
    [
        item(tr("New Electronics Design"), "Fission180_NewElectronicsDesign", "elec_new"),
        item(tr("Import Electronics"), "Fission180_ElecImport", "elec_import"),
        item(tr("Export KiCad Project"), "Fission180_ElecExportKiCad", "elec_export_kicad"),
        item(tr("Schematic"), "Fission180_ElecSwitchSchematic", "elec_schematic", "Ctrl+1"),  # no-tr
        item(tr("2D PCB"), "Fission180_ElecSwitchPCB", "elec_pcb", "Ctrl+2"),  # no-tr
        SEP,
        item(tr("Push to 2D PCB"), "Fission180_ElecPush2D", "elec_push2d", note=tr("The 2D board has followed already: this shows it")),
        item(tr("Link to 2D PCB"), "Fission180_ElecLinkOutline", "elec_outline_link"),
        item(tr("3D PCB Settings"), "Fission180_Elec3DSettings", "elec_settings"),
        item(tr("Re-associate Derived Outline"), "Fission180_ElecLinkAgain", "elec_outline_link"),
    ],
)
ELEC_3D_CREATE = group(
    "elec_3d_create",
    tr("CREATE"),
    ["Create Sketch", "PCB Hole", "Create Enclosure from Board"],  # no-tr
    [
        _same(SOLID_CREATE, "Create Sketch"),  # no-tr
        item(tr("PCB Hole"), "Fission180_ElecHole3D", "elec_hole"),
        item(tr("Create Enclosure from Board"), "Fission180_ElecEnclosure", "elec_enclosure", note=tr("A box and a lid whose cut-outs follow the board (Fission 180's own)")),
    ],
)
ELEC_3D_MODIFY = group(
    "elec_3d_modify",
    tr("MODIFY"),
    ["Move Component", "Flip Component"],  # no-tr
    [
        item(tr("Move Component"), "Fission180_ElecMovePart", "elec_part_move"),
        item(tr("Flip Component"), "Fission180_ElecFlipPart", "elec_part_flip"),
    ],
)
TABS.append(
    {
        "id": "elec_pcb3d",
        "title": tr("3D PCB"),
        "contextual": True,
        "groups": [ELEC_3D_PCB, ELEC_3D_CREATE, ELEC_3D_MODIFY, ELEC_PCB_MANUFACTURING, INSPECT, SELECT],
    }
)
ELEC_LIB_CREATE = group(
    "elec_lib_create",
    tr("CREATE"),
    ["Create New Component", "Create New Symbol", "Create New Footprint"],  # no-tr
    [
        item(tr("Create New Component"), "Fission180_ElecLibComponent", "elec_place"),
        item(tr("Create New Symbol"), "Fission180_ElecLibSymbol", "elec_symbol"),
        item(tr("Create New Footprint"), "Fission180_ElecLibFootprint", "elec_footprint"),
        item(tr("Create New Package"), "Fission180_ElecLibPackage", "elec_package"),
        item(tr("Package Generator"), "Fission180_ElecLibGenerator", "elec_package"),
    ],
)
ELEC_LIB_SYMBOL = group(
    "elec_lib_symbol",
    tr("SYMBOL"),
    ["Pin"],
    [
        item(tr("Pin"), "Fission180_ElecLibPin", "elec_pin"),
        item(tr("Pin Array"), "Fission180_ElecLibPinArray", "elec_array"),
    ],
)
ELEC_LIB_FOOTPRINT = group(
    "elec_lib_footprint",
    tr("FOOTPRINT"),
    ["SMD Pad", "PTH Pad"],
    [
        item(tr("SMD Pad"), "Fission180_ElecLibPadSMD", "elec_pad_smd", "P"),
        item(tr("SMD Pad Array"), "Fission180_ElecLibPadSMDArray", "elec_array", "Shift+P"),  # no-tr
        item(tr("PTH Pad"), "Fission180_ElecLibPadPTH", "elec_pad_pth"),
        item(tr("PTH Pad Array"), "Fission180_ElecLibPadPTHArray", "elec_array"),
        item(tr("Hole"), "Fission180_ElecLibHole", "elec_hole"),
    ],
)
ELEC_LIB_PACKAGE = group(
    "elec_lib_package",
    tr("PACKAGE"),
    ["Align Package"],  # no-tr
    [
        item(tr("Align Package"), "Fission180_ElecLibAlign", "elec_package"),
        item(tr("Finish"), None, note=tr("Every step is in the design at once: there is nothing to finish.")),
    ],
)
ELEC_LIB_CONNECT = group(
    "elec_lib_connect",
    tr("CONNECT"),
    ["Connect"],
    [
        item(tr("Add Part"), None, note=tr("A part has one symbol here. One with several units can be taken in from a KiCad library.")),
        item(tr("Connect"), "Fission180_ElecLibConnect", "elec_connect"),
        item(tr("New Variant"), "Fission180_ElecLibVariant", "elec_replace"),
        item(tr("Prefix"), "Fission180_ElecLibPrefix", "elec_name"),
        item(tr("Attribute"), "Fission180_ElecLibAttribute", "elec_attribute"),
    ],
)
TABS.append(
    {
        "id": "elec_library",
        "title": tr("LIBRARY"),
        "contextual": True,
        "groups": [ELEC_LIB_CREATE, ELEC_LIB_SYMBOL, ELEC_LIB_FOOTPRINT, ELEC_LIB_PACKAGE, ELEC_LIB_CONNECT],
    }
)
# Fusion's File menu (the application menu), in its order; cloud-only entries (upload,
# share, recover documents) are left out. Shown first by the quick-access Menu button,
# above FreeCAD's own menus (ribbon_ui).
# Fusion's File menu (the app bar's Menu button opens it, FreeCAD's own menus below).
FILE_MENU = [
    item(tr("Home"), "Fission180_Home", "qa_home", note=tr("Recent designs, New design, Open")),
    SEP,
    item(tr("New Design"), "Fission180_NewDesign", "qa_new", "Ctrl+N"),  # no-tr
    item(
        tr("New Electronics Design"),
        "Fission180_NewElectronicsDesign",
        "elec_new",
        note=tr("A schematic and a circuit board, linked, in this design"),
    ),
    item(
        tr("New Drawing"),
        "Fission180_NewDrawing",
        "dw_new",
        note=tr("From Design: views of this design on a sheet"),
    ),
    item(
        tr("New Drawing From Animation"),
        "Fission180_NewDrawingFromAnimation",
        "dw_new",
        note=tr("An exploded drawing of one of the design's animation storyboards"),
    ),
    item(
        tr("New Drawing Template"),
        "Fission180_NewDrawingTemplate",
        "dw_title_block",
        note=tr("A title block of your own, offered to every new drawing"),
    ),
    item(tr("Open"), ("Fission180_Open", "Std_Open"), "qa_open", "Ctrl+O"),  # no-tr
    item(
        tr("Upload"),
        "Fission180_Upload",
        "folder",
        note=tr("Copy designs or STEP / IGES files into the folder the Data Panel shows"),
    ),
    item(tr("Recover Documents"), "Fission180_RecoverDocuments", "document"),
    SEP,
    item(tr("Save"), ("Fission180_Save", "Std_Save"), "qa_save", "Ctrl+S"),  # no-tr
    item(tr("Save As"), ("Fission180_SaveAs", "Std_SaveAs"), "qa_save"),
    item(
        tr("Save As Latest"),
        "Fission180_SaveAsLatest",
        "qa_save",
        note=tr("An older version, opened from Version History, becomes the newest"),
    ),
    item(tr("Version History"), "Fission180_VersionHistory", "document"),
    SEP,
    item(tr("Export"), ("Fission180_Export", "Std_Export"), "export"),
    item(tr("3D Print"), "Fission180_3DPrint", "print_3d"),
    item(tr("Export Everything"), "Fission180_ExportEverything", "export_all"),
    item(tr("Export KiCad Project"), "Fission180_ElecExportKiCad", "elec_export_kicad", note=tr("The electronics design for KiCad 9 or 10")),
    item(tr("Print"), "Fission180_DrawingPrint", "dw_print", "Ctrl+P", note=tr("A drawing's sheets")),  # no-tr
    item(tr("Capture Image"), ("Fission180_CaptureImage", "Std_ViewScreenShot"), "canvas"),
    SEP,
    item(tr("Insert Mesh"), "Fission180_InsertMesh", "insert_mesh"),
    item(tr("Insert STEP"), "Fission180_InsertSTEP", "insert_step"),
    item(tr("Insert SVG"), "Fission180_InsertSVG", "insert_svg"),
    item(tr("Insert DXF"), "Fission180_InsertDXF", "insert_dxf"),
    item(tr("Canvas"), "Fission180_InsertCanvas", "canvas"),
    item(tr("Insert Design"), "Fission180_InsertDesign", "insert_component"),
    item(tr("Import Electronics"), "Fission180_ElecImport", "elec_import", note=tr("A KiCad or EAGLE design or library into this design")),
    SEP,
    item(tr("Project and Recovery Settings"), "Fission180_FilesSettings", "folder"),
    item(
        tr("Connect a Cloud or NAS"),
        "Fission180_ConnectPlace",
        "folder",
        note=tr("Keep designs in your Dropbox, OneDrive, Google Drive or NAS folder"),
    ),
    SEP,
    item(tr("AI Panel"), "Fission180_AIPanel", "ai_panel", note=tr("Chat, your AIs, AI control on / off")),
    item(tr("Add an AI App"), "Fission180_AddAI", "ai", note=tr("Claude Desktop, Gemini CLI, others")),
    item(tr("AI Activity"), "Fission180_AIActivity", "ai"),
    item(tr("AI Chat"), "Fission180_AIChat", "ai", note=tr("Chat with an AI that builds here")),
    SEP,
    item(tr("FreeCAD Tools"), "Fission180_FreeCADTools", "freecad_tools", note=tr("FreeCAD's workbenches")),
]

# Its View submenu (ribbon_ui adds it at the end; kept apart: VR and the Quest have no such panels).
FILE_VIEW_MENU = sub(
    tr("View"),
    [
        item(label, command, None, key, toggle="layout_ui:" + shown)
        for label, command, key, shown in (
            (tr("Show Data Panel"), "Fission180_DataPanel", "Ctrl+Alt+P", "data_panel_shown"),
            (tr("Show Browser"), "Fission180_ToggleBrowser", "Ctrl+Alt+B", "browser_shown"),
            (tr("Show Text Commands"), "Fission180_TextCommands", "Ctrl+Alt+C", "text_commands_shown"),
            (
                tr("Show Navigation Bar"),
                "Fission180_ToggleNavigationBar",
                "Ctrl+Alt+N",
                "navigation_bar_shown",
            ),
            (tr("Show ViewCube"), "Fission180_ToggleViewCube", "Ctrl+Alt+V", "viewcube_shown"),
            (tr("Show Timeline"), "Fission180_ToggleTimeline", None, "timeline_shown"),
        )
    ]
    + [SEP, item(tr("Reset to Default Layout"), "Fission180_ResetLayout", None, "Ctrl+Alt+R")],
    "nav_display",
)

# Quick-access buttons at the top left, like Fusion's application bar.
QUICK_ACCESS = [
    item(
        tr("Home"),
        "Fission180_Home",
        "qa_home",
        note=tr("Recent designs, New design, Open (Fusion's Home icon, at the far left)"),
    ),
    item(
        tr("Data Panel"),
        "Fission180_DataPanel",
        "folder",
        "Ctrl+Alt+P",  # no-tr
        note=tr("The project folder's designs with thumbnails (Fusion's Data Panel)"),
    ),
    item(tr("Menu"), "__menu__", "qa_menu", note=tr("All FreeCAD menus")),
    item(tr("New"), ("Fission180_NewDesign", "Std_New"), "qa_new", "Ctrl+N"),  # no-tr
    item(tr("Open"), ("Fission180_Open", "Std_Open"), "qa_open", "Ctrl+O"),  # no-tr
    item(
        tr("Save"),
        ("Fission180_Save", "Std_Save"),
        "qa_save",
        "Ctrl+S",  # no-tr
        note=tr("Every save is a version: v1, v2, ... with a description"),
    ),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
]

# Navigation bar floating at the bottom centre of the 3D view. Orbit is a drop-down with
# Fusion's two orbit modes (the tick shows the current one; orbit_ui.py).
NAV_BAR = [
    sub(
        tr("Orbit"),
        [
            item(
                tr("Constrained Orbit"),
                "Fission180_OrbitConstrained",
                "nav_orbit",
                note=tr("Turns about the up axis and tilts; never rolls"),
                checked="orbit_ui:is_constrained",
            ),
            item(
                tr("Free Orbit"),
                "Fission180_OrbitFree",
                "nav_orbit",
                note=tr("Tumbles in any direction, rolling included"),
                checked="orbit_ui:is_free",
            ),
        ],
        "nav_orbit",
        note=tr("Shift + middle mouse button"),
    ),
    item(tr("Look At"), ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    item(tr("Pan"), "Fission180_Pan", "nav_pan", note=tr("Drag to move the view (or the middle button)")),
    sub(
        tr("Zoom"),
        [
            item(tr("Zoom"), "Fission180_Zoom", "nav_zoom", note=tr("Drag up or down (or the wheel)")),
            item(tr("Zoom Window"), "Fission180_ZoomWindow", "nav_zoom_window"),
        ],
        "nav_zoom",
    ),
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    sub(
        tr("Display Settings"),
        [
            sub(
                tr("Visual Style"),
                [
                    item(
                        tr("Shaded"),
                        "Fission180_StyleShaded",
                        "nav_display",
                        checked="display_ui:is_shaded",
                    ),
                    item(
                        tr("Shaded with Hidden Edges"),
                        "Fission180_StyleShadedHidden",
                        "nav_display",
                        checked="display_ui:is_shaded_hidden",
                    ),
                    item(
                        tr("Shaded with Visible Edges Only"),
                        "Fission180_StyleShadedVisible",
                        "nav_display",
                        checked="display_ui:is_shaded_visible",
                    ),
                    item(
                        tr("Wireframe"),
                        "Fission180_StyleWireframe",
                        "nav_display",
                        checked="display_ui:is_wireframe",
                    ),
                    item(
                        tr("Wireframe with Hidden Edges"),
                        "Fission180_StyleWireframeHidden",
                        "nav_display",
                        checked="display_ui:is_wireframe_hidden",
                    ),
                    item(
                        tr("Wireframe with Visible Edges Only"),
                        "Fission180_StyleWireframeVisible",
                        "nav_display",
                        checked="display_ui:is_wireframe_visible",
                    ),
                ],
                "nav_display",
            ),
            sub(
                tr("Environment"),
                [
                    item(tr("Theme"), "Fission180_EnvTheme", None, checked="display_ui:is_env_theme"),
                    item(
                        tr("Photo Booth"),
                        "Fission180_EnvPhotoBooth",
                        None,
                        checked="display_ui:is_env_photo_booth",
                    ),
                    item(
                        tr("River Rubicon"),
                        "Fission180_EnvRiverRubicon",
                        None,
                        checked="display_ui:is_env_river_rubicon",
                    ),
                    item(
                        tr("Dark Sky"),
                        "Fission180_EnvDarkSky",
                        None,
                        checked="display_ui:is_env_dark_sky",
                    ),
                    item(
                        tr("Infinity Pool"),
                        "Fission180_EnvInfinityPool",
                        None,
                        checked="display_ui:is_env_infinity_pool",
                    ),
                    item(
                        tr("Grey Room"),
                        "Fission180_EnvGreyRoom",
                        None,
                        checked="display_ui:is_env_grey_room",
                    ),
                    item(
                        tr("Tranquility Blue"),
                        "Fission180_EnvTranquilityBlue",
                        None,
                        checked="display_ui:is_env_tranquility_blue",
                    ),
                    item(
                        tr("Cool Light"),
                        "Fission180_EnvCoolLight",
                        None,
                        checked="display_ui:is_env_cool_light",
                    ),
                    item(
                        tr("Rim Highlights"),
                        "Fission180_EnvRimHighlights",
                        None,
                        checked="display_ui:is_env_rim_highlights",
                    ),
                    item(
                        tr("Soft Light"),
                        "Fission180_EnvSoftLight",
                        None,
                        checked="display_ui:is_env_soft_light",
                    ),
                    item(
                        tr("Sharp Highlights"),
                        "Fission180_EnvSharpHighlights",
                        None,
                        checked="display_ui:is_env_sharp_highlights",
                    ),
                    item(
                        tr("Warm Light"),
                        "Fission180_EnvWarmLight",
                        None,
                        checked="display_ui:is_env_warm_light",
                    ),
                ],
                "nav_display",
            ),
            sub(
                tr("Effects"),
                [
                    item(
                        tr("Ground Plane"),
                        "Fission180_GroundPlane",
                        None,
                        toggle="display_ui:ground_plane_on",
                    ),
                    item(
                        tr("Ground Shadow"),
                        "Fission180_GroundShadow",
                        None,
                        toggle="display_ui:ground_shadow_on",
                    ),
                    item(
                        tr("Ground Reflection"),
                        "Fission180_GroundReflection",
                        None,
                        toggle="display_ui:ground_reflection_on",
                    ),
                    item(
                        tr("Object Shadow"),
                        "Fission180_ObjectShadow",
                        None,
                        toggle="display_ui:object_shadow_on",
                    ),
                    item(
                        tr("Ambient Occlusion"),
                        "Fission180_AmbientOcclusion",
                        None,
                        toggle="display_ui:ambient_occlusion_on",
                    ),
                    item(
                        tr("Anti-Aliasing"),
                        "Fission180_AntiAliasing",
                        None,
                        toggle="display_ui:anti_aliasing_on",
                    ),
                ],
                "nav_display",
            ),
            sub(
                tr("Object Visibility"),
                [
                    item(
                        tr("Show All"), "Fission180_ShowAllObjects", None, toggle="display_ui:all_shown"
                    ),
                    SEP,
                    item(
                        tr("Origins"), "Fission180_ShowOrigins", None, toggle="display_ui:shows_origins"
                    ),
                    item(
                        tr("Analysis"),
                        "Fission180_ShowAnalysis",
                        None,
                        toggle="display_ui:shows_analysis",
                    ),
                    item(tr("Joints"), "Fission180_ShowJoints", None, toggle="display_ui:shows_joints"),
                    item(
                        tr("Joint Origins"),
                        "Fission180_ShowJointOrigins",
                        None,
                        toggle="display_ui:shows_joint_origins",
                    ),
                    item(
                        tr("Sketches"),
                        "Fission180_ShowSketches",
                        None,
                        toggle="display_ui:shows_sketches",
                    ),
                    item(
                        tr("Construction Planes"),
                        "Fission180_ShowConstructionPlanes",
                        None,
                        toggle="display_ui:shows_planes",
                    ),
                    item(
                        tr("Construction Axes"),
                        "Fission180_ShowConstructionAxes",
                        None,
                        toggle="display_ui:shows_axes",
                    ),
                    item(
                        tr("Construction Points"),
                        "Fission180_ShowConstructionPoints",
                        None,
                        toggle="display_ui:shows_points",
                    ),
                    item(
                        tr("Canvases"),
                        "Fission180_ShowCanvases",
                        None,
                        toggle="display_ui:shows_canvases",
                    ),
                    item(
                        tr("Mesh Bodies"),
                        "Fission180_ShowMeshBodies",
                        None,
                        toggle="display_ui:shows_meshes",
                    ),
                ],
                "nav_display",
            ),
            sub(
                tr("Camera"),
                [
                    item(
                        tr("Orthographic"),
                        "Fission180_CameraOrthographic",
                        None,
                        checked="display_ui:is_orthographic",
                    ),
                    item(
                        tr("Perspective"),
                        "Fission180_CameraPerspective",
                        None,
                        checked="display_ui:is_perspective",
                    ),
                    item(
                        tr("Perspective with Ortho Faces"),
                        "Fission180_CameraOrthoFaces",
                        None,
                        checked="display_ui:is_ortho_faces",
                    ),
                ],
                "nav_display",
            ),
            item(tr("Ground Plane Offset"), "Fission180_GroundPlaneOffset", "nav_display"),
            SEP,
            item(
                tr("Enter Full Screen"),
                "Fission180_FullScreen",
                "nav_fit",
                "Ctrl+Shift+F",
                toggle="layout_ui:full_screen",
            ),
        ],
        "nav_display",
    ),
    sub(
        tr("Grid and Snaps"),
        [
            item(tr("Layout Grid"), "Fission180_LayoutGrid", "nav_grid", toggle="grid_ui:layout_grid_on"),
            item(
                tr("Layout Grid Lock"),
                "Fission180_LayoutGridLock",
                "nav_grid",
                toggle="grid_ui:grid_locked",
            ),
            item(tr("Snap to Grid"), "Fission180_SnapToGrid", "grid_snap", toggle="grid_ui:snap_on"),
            item(tr("Grid Settings"), "Fission180_GridSettings", "nav_grid"),
            SEP,
            item(
                tr("Incremental Move"),
                "Fission180_IncrementalMove",
                "increment",
                toggle="grid_ui:incremental_on",
            ),
            item(tr("Set Increments"), "Fission180_SetIncrements", "increment"),
        ],
        "nav_grid",
    ),
    sub(
        tr("Viewports"),
        [
            item(
                tr("Single View"),
                "Fission180_ViewportSingle",
                "view_single",
                checked="viewports_ui:is_single",
            ),
            item(
                tr("Two Views Horizontal"),
                "Fission180_ViewportTwoHorizontal",
                "view_two_h",
                checked="viewports_ui:is_two_h",
            ),
            item(
                tr("Two Views Vertical"),
                "Fission180_ViewportTwoVertical",
                "view_two_v",
                checked="viewports_ui:is_two_v",
            ),
            item(
                tr("Multiple Views"),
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
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("Delete"), ("Fission180_Delete", "Std_Delete"), "delete", "Del"),  # no-tr
    item(tr("Press Pull"), "Fission180_PressPull", "press_pull", "Q"),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("Move/Copy"), ("Fission180_Move", "Std_TransformManip"), "move", "M"),
    item(tr("Hole"), ("Fission180_Hole", "PartDesign_Hole"), "hole", "H"),
    item(tr("Create Sketch"), "Fission180_NewSketch", "sketch_create"),
    item(tr("Extrude"), "Fission180_Extrude", "extrude", "E"),
]

MARKING_LIST = [
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    item(tr("Fillet"), ("Fission180_Fillet", "PartDesign_Fillet"), "fillet", "F"),
    item(tr("Measure"), ("Fission180_Measure", "Std_Measure"), "measure", "I"),
    SEP,
    item(tr("Hide"), "Std_HideSelection", "nav_display"),
    item(tr("Show All"), ("Fission180_ShowAll", "Std_ShowObjects"), "nav_display"),
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item(tr("Look At"), ("Fission180_LookAt", "Std_AlignToSelection"), "nav_lookat"),
    SEP,
    item(tr("Find in Browser"), "Fission180_FindInBrowser", "folder"),
    item(tr("Find in Window"), "Fission180_FindInWindow", "nav_zoom"),
    item(tr("Select Other"), "Fission180_SelectOther", "select_other"),
    SEP,
    item(tr("Set Orbit Center"), "Fission180_SetOrbitCenter", "orbit_center"),
    item(tr("Reset Orbit Center"), "Fission180_ResetOrbitCenter", "orbit_center"),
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
