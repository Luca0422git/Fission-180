# SPDX-License-Identifier: LGPL-2.1-or-later
"""What goes where in the Fusion-style browser. Pure Python, unit tested.

Input: one dict per document object
    {"name", "label", "type_id", "visible", "body" (name of its body or None), "role",
     "fission180_type" (optional), "error"/"warning" (optional reason), "suppressed" (bool),
     "display" (optional: the timeline's name for it, "Sketch 2", shown instead of "label"),
     "empty" (optional, bodies: nothing solid in it yet, so no row)}
Output: a tree of nodes
    {"key", "label", "icon", "kind", "object" (name or None), "visible" (bool or None),
     "active" (bool), "status" ("ok"|"warning"|"error"|"suppressed"), "tip", "children": [...]}

Fusion's browser shows the design's structure, not its history (that is the
timeline): Document Settings, Named Views, Analysis (once there is one), Origin,
Bodies, Sketches, Construction. Modeling features (extrudes, fillets...) are not
listed. A folder appears once it has something in it, like in Fusion.
"""

from .i18n import tr

NAMED_VIEWS = [
    (tr("Top", about="view"), "Std_ViewTop"),
    (tr("Front", about="view"), "Std_ViewFront"),
    (tr("Right", about="view"), "Std_ViewRight"),
    (tr("Home", about="view"), "Std_ViewHome"),
]

# Fusion's unit choices -> FreeCAD unit schema (index in App.Units / Document.UnitSystem)
UNITS = [
    ("mm", tr("Millimeter"), 0),  # Standard (mm, kg, s, deg)
    ("cm", tr("Centimeter"), 4),  # Building Euro (cm, m2, m3)
    ("m", tr("Meter"), 9),  # Meter decimal (m, m2, m3)
    ("in", tr("Inch"), 3),  # Imperial decimal (in, lb)
    ("ft", tr("Foot"), 7),  # Imperial for Civil Eng (ft, lb, mph)
]

CONSTRUCTION_TYPES = {
    "PartDesign::Plane",
    "PartDesign::Line",
    "PartDesign::Point",
    "PartDesign::CoordinateSystem",
    "Part::DatumPlane",
    "Part::DatumLine",
    "Part::DatumPoint",
}
SKETCH_TYPES = {"Sketcher::SketchObject"}
# A sketch's curves kept beside it (sketch_companions.py), listed under the sketch.
CURVES_ICONS = {"ProjectedCurves": "sk_project", "Sketch3DCurves": "sk_spline"}
BODY_TYPES = {"PartDesign::Body"}
COMPONENT_TYPES = {"App::Part"}
# Fusion lists mesh bodies beside solid bodies (Bodies folder) and canvases (reference
# images) in a Canvases folder of their own.
MESH_TYPES = {"Mesh::Feature", "Mesh::FeaturePython"}
CANVAS_TYPES = {"Image::ImagePlane"}
# A drawing of the design (drawing.py): Fusion keeps drawings as files of their own;
# Fission 180 keeps them in the design, listed in a Drawings folder (double-click opens one).
DRAWING_TYPES = {"TechDraw::DrawPage"}
ORIGIN_ROLES = ("Origin", "X_Axis", "Y_Axis", "Z_Axis", "XY_Plane", "XZ_Plane", "YZ_Plane")
ORIGIN_LABELS = {
    "Origin": "O",
    "X_Axis": "X",
    "Y_Axis": "Y",
    "Z_Axis": "Z",
    "XY_Plane": "XY",
    "XZ_Plane": "XZ",
    "YZ_Plane": "YZ",
}


def unit_label(schema):
    """'mm' for FreeCAD unit schema 0, ... (None if it is not one of Fusion's)."""
    for short, _long, index in UNITS:
        if index == schema:
            return short
    return None


# millimetres in one of each of Fusion's length units
MM_PER_UNIT = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}


def doc_length_unit(doc):
    """The length unit of a design's units (Change Active Units: "mm", "cm", "m", "in",
    "ft"; "mm" for a unit system that is not one of Fusion's). Fusion reads a plain number
    typed in a dialog in the design's units: "1.5" in an inch design is 1.5 in."""
    try:
        schema = list(doc.getEnumerationsOfProperty("UnitSystem")).index(doc.UnitSystem)
    except Exception:
        return "mm"
    return unit_label(schema) or "mm"


def plain_length(number, doc):
    """A plain number typed for a length, in millimetres (see doc_length_unit)."""
    return float(number) * MM_PER_UNIT.get(doc_length_unit(doc), 1.0)


# the decimals a sketch's value box shows a length with, in each of Fusion's units
LENGTH_DIGITS = {"mm": 2, "cm": 3, "m": 4, "in": 3, "ft": 4}


def length_text(mm, doc, digits=None):
    """A length (mm) as a value box of the design shows it: in the design's units ("25.4 mm",
    "1 in", "0.182 in"), the trailing zeros dropped. Fusion's sketch boxes show the design's
    units; Fission 180's showed millimetres in an inch design (beta 3 VEX QA)."""
    unit = doc_length_unit(doc)
    places = LENGTH_DIGITS.get(unit, 2) if digits is None else digits
    text = ("%." + str(places) + "f") % (float(mm) / MM_PER_UNIT.get(unit, 1.0))
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("-0", ""):
        text = "0"
    return "%s %s" % (text, unit)


# The icon of each kind of analysis in the Analysis folder (Section is the default).
ANALYSIS_ICONS = {
    "CenterOfMassAnalysis": "center_of_mass",
    "InterferenceAnalysis": "interference",
    "ZebraAnalysis": "zebra",
    "DraftAnalysis": "draft_analysis",
    "CurvatureCombAnalysis": "curvature",
    "CurvatureMapAnalysis": "curvature_map",
    "IsocurveAnalysis": "isocurve",
    "AccessibilityAnalysis": "accessibility",
    "MinimumRadiusAnalysis": "min_radius",
    "EnvironmentMapAnalysis": "environment_map",  # surface-3 (wave 6)
}


def is_analysis(obj):
    kind = obj.get("fission180_type") or ""
    return "Analysis" in kind or "Section" in kind


# (what _folders lists by its Fission180Type, whatever the object is)
LISTED_KINDS = frozenset(("Decal", "DrawingSheet", "DrawingProfile", "DrawingDepth", "DrawingBreak", "JointOrigin",
                          "SelectionSet", "ContactSet", "MotionStudy", "FlatPattern"))  # fmt: skip


def only_in_the_timeline(type_id, kind):
    """A step that changes a body's solid (an extrude, a fillet): the timeline lists it, the browser never does."""
    if not type_id.startswith("PartDesign::") or type_id in BODY_TYPES or type_id in CONSTRUCTION_TYPES:
        return False
    return kind not in LISTED_KINDS and kind not in JOINT_TYPES and not is_analysis({"fission180_type": kind})


def _node(key, label, icon, kind, obj=None, visible=None, children=None, **extra):
    node = {
        "key": key,
        "label": label,
        "icon": icon,
        "kind": kind,
        "object": obj,
        "visible": visible,
        "active": False,
        "status": "ok",
        "tip": "",
        "children": children or [],
    }
    node.update(extra)
    return node


def _folder(key, label, items):
    """A folder's eye shows 'visible' if any child is visible (Fusion behaviour)."""
    states = [c["visible"] for c in items if c["visible"] is not None]
    visible = any(states) if states else None
    return _node(key, label, "folder", "folder", visible=visible, children=items)


def _status(obj):
    if obj.get("suppressed"):
        return "suppressed", tr("Suppressed in the timeline")
    if obj.get("error"):
        return "error", obj["error"]
    if obj.get("warning"):
        return "warning", obj["warning"]
    return "ok", ""


def _item(prefix, obj, icon, kind, **extra):
    status, tip = _status(obj)
    return _node(
        prefix + obj["name"],
        obj.get("display") or obj["label"],  # Fusion: the timeline's name ("Sketch 2")
        icon,
        kind,
        obj["name"],
        obj["visible"],
        status=status,
        tip=tip,
        object_label=obj["label"],  # FreeCAD's label ("Sketch001")
        **extra,
    )


JOINT_TYPES = {
    "Joint": "joint",
    "AsBuiltJoint": "joint",
    "RigidGroup": "rigid_group",
    "Tangent": "tangent",
    "MotionLink": "motion_link",  # in the Joints folder (Fusion)
}
JOINT_ICONS = {
    "rigid": "joint",
    "revolute": "joint_revolute",
    "slider": "joint_slider",
    "cylindrical": "joint_cylindrical",
    "pinslot": "joint_pinslot",
    "planar": "joint_planar",
    "ball": "joint_ball",
}


def _origin_node(obj):
    role = obj["role"]
    icon = "point" if role == "Origin" else ("offset_plane" if role.endswith("Plane") else "axis")
    return _node(
        "origin:" + obj["name"],
        ORIGIN_LABELS[role],
        icon,
        "origin",
        obj["name"],
        obj["visible"],
        role=role,
    )


def _folders(objects, active_body, component):
    """The folders of one component (``component``: its name, None for the root): Analysis
    (root only), Origin, Bodies, Sketches, Construction, in Fusion's order, each only once
    it has something in it. ``objects``: the rows that belong to this component."""
    bodies, sketches, construction, origin, analysis, canvases = [], [], [], [], [], []
    decals = []
    joints, joint_origins = [], []
    contacts, studies = [], []  # Fusion's Contacts and Motion Studies folders
    selection_sets = []  # Fusion's Selection Sets folder (the design's own, at the top)
    drawings = []
    flat_patterns = []  # sheet metal Flat Pattern nodes (one per component, like Fusion)
    features = []  # what a body without history was made with (direct_features.py)
    sketch_curves = []  # (owner sketch, node): a sketch's Projected Curves and 3D curves
    body_names = {o["name"] for o in objects if o["type_id"] in BODY_TYPES}
    if component is None:
        # Fusion's design has one origin. FreeCAD gives every body its own: show the active
        # body's, else the first body's (a reopened file has no active body yet).
        origin_body = active_body if active_body in body_names else None
        if origin_body is None:
            owners = [
                o["body"]
                for o in objects
                if o.get("role") in ORIGIN_ROLES and o["body"] in body_names
            ]
            origin_body = owners[0] if owners else None
    for obj in objects:
        type_id = obj["type_id"]
        fission180_type = obj.get("fission180_type") or ""
        if obj.get("owner_sketch"):
            icon = CURVES_ICONS.get(fission180_type, "sk_project")
            sketch_curves.append(
                (obj["owner_sketch"], _item("curves:", obj, icon, "sketch_curves"))
            )
            continue
        if type_id in BODY_TYPES:
            if obj.get("empty"):
                # Fusion has no body until its first solid feature (Extrude's New Body): the
                # body Fission 180 makes to hold a new design's first sketch is not listed (its
                # sketches are, under Sketches; its origin is the design's Origin)
                continue
            grounded = bool(obj.get("grounded"))
            # A surface body (surface.py) has its own icon, like Fusion's browser; a sheet
            # metal body (sheetmetal.py) a bent sheet, its rule in the tooltip.
            icon = "ground" if grounded else ("surface_body" if obj.get("surface") else "box")
            if not grounded and obj.get("sheet_metal"):
                icon = "sheet_metal_body"
            if obj.get("pinned"):
                icon = "pinned"
            node = _item(
                "body:",
                obj,
                icon,
                "body",
                active=obj["name"] == active_body,
                grounded=grounded,
                pinned=bool(obj.get("pinned")),
                unselectable=obj.get("selectable") is False,
            )
            if node["active"]:
                node["tip"] = node["tip"] or tr("Active body: new features go here")
            if obj.get("sheet_metal"):
                node["tip"] = (node["tip"] + "; " if node["tip"] else "") + (
                    tr("Sheet metal, rule: {rule}", rule=obj["sheet_metal"])
                )
            if grounded or obj.get("pinned"):
                node["tip"] = (
                    node["tip"] + "; " if node["tip"] else ""
                ) + (
                    tr("Pinned: it cannot move") if obj.get("pinned") else tr("Grounded: it cannot move")
                )
            bodies.append(node)
            for one in obj.get("features") or []:
                row = _node(
                    "direct_feature:%s:%d" % (obj["name"], one["id"]),
                    one["title"],
                    one["icon"],
                    "direct_feature",
                    obj["name"],
                    feature=one["id"],
                    editable=one["editable"],
                )
                row["tip"] = tr("In {body}. A click picks its faces", body=node["label"])
                features.append(row)
        elif type_id in MESH_TYPES:
            if obj.get("empty"):
                continue  # a half or part its step does not make now
            bodies.append(
                _item(
                    "mesh:",
                    obj,
                    "insert_mesh",
                    "mesh_body",
                    unselectable=obj.get("selectable") is False,
                )
            )
        elif type_id in CANVAS_TYPES:
            canvases.append(_item("canvas:", obj, "canvas", "canvas"))
        elif fission180_type == "Decal":  # a picture on a face (decal.py), under its component
            node = _item("decal:", obj, "decal", "decal")
            if obj.get("copy_in"):  # the same decal, listed in a copy of its component
                node["key"] += "@" + obj["copy_in"]
                node["tip"] = node["tip"] or obj.get("describe") or ""
            decals.append(node)
        elif fission180_type in ("DrawingSheet", "DrawingProfile", "DrawingDepth"):
            pass  # a further sheet of a drawing, a section's cut line or depth (drawing.py)
        elif type_id in DRAWING_TYPES:
            if component is None:
                node = _item("drawing:", obj, "dw_base_view", "drawing")
                node["visible"] = None  # no eye: a drawing opens in its own tab
                drawings.append(node)
        elif fission180_type in JOINT_TYPES:
            kind = JOINT_TYPES[fission180_type]
            icon = (
                kind
                if kind in ("rigid_group", "motion_link")
                else "tangent_relationship"
                if kind == "tangent"
                else JOINT_ICONS.get(obj.get("joint_type"), "joint")
            )
            if fission180_type == "AsBuiltJoint":
                icon = "joint_asbuilt"
            if obj.get("locked"):
                icon = "joint_locked"
            node = _item(
                "joint:",
                obj,
                icon,
                kind,
                joint_type=obj.get("joint_type"),
                locked=bool(obj.get("locked")),
            )
            if obj.get("describe"):
                node["tip"] = node["tip"] or obj["describe"]
            joints.append(node)
        elif fission180_type == "JointOrigin":
            joint_origins.append(_item("joint_origin:", obj, "joint_origin", "joint_origin"))
        elif fission180_type == "SelectionSet":
            if component is None:
                node = _item("selection_set:", obj, "select", "selection_set")
                node["visible"] = None  # nothing to show or hide: a click selects its things
                if obj.get("describe"):
                    node["tip"] = node["tip"] or obj["describe"]
                selection_sets.append(node)
        elif fission180_type == "ContactSet":
            node = _item("contact_set:", obj, "contact_set", "contact_set")
            node["visible"] = None  # nothing to show or hide
            contacts.append(node)
        elif fission180_type == "MotionStudy":
            if component is None:
                node = _item("motion_study:", obj, "motion_study", "motion_study")
                node["visible"] = None
                studies.append(node)
        elif fission180_type == "DrawingBreak":
            pass  # a drawing's break lines (drawing.py): part of the drawing, not the design
        elif fission180_type == "FlatPattern":
            # Fusion's Flat Pattern node under its component (sheet metal, flatpattern.py)
            node = _item("flat_pattern:", obj, "flat_pattern", "flat_pattern")
            node["visible"] = None  # it opens in its own environment (FLAT PATTERN tab)
            if obj.get("describe"):
                node["tip"] = node["tip"] or obj["describe"]
            flat_patterns.append(node)
        elif type_id in SKETCH_TYPES and obj.get("helper") == "HoleSketch":
            # the sketch Fission 180 keeps for a Single Hole's point: Fusion's hole has no
            # sketch row (book parity report: 'each single Hole adds a "Hole 1 Sketch" row
            # under Sketches'). The hole is edited from the timeline.
            pass
        elif type_id in SKETCH_TYPES:
            # Fusion: a padlock on the icon of a fully constrained sketch
            sketches.append(
                _item("sketch:", obj, "sk_rectangle", "sketch", locked=bool(obj.get("locked")))
            )
        elif type_id in CONSTRUCTION_TYPES:
            icon = {"Plane": "offset_plane", "Line": "axis", "Point": "point"}.get(
                type_id.split("::")[1].replace("Datum", ""), "ucs"
            )
            construction.append(_item("construct:", obj, icon, "construction"))
        elif is_analysis(obj):
            icon = ANALYSIS_ICONS.get(fission180_type, "section")
            analysis.append(_item("analysis:", obj, icon, "analysis"))
        elif obj.get("role") in ORIGIN_ROLES:
            if component is None:
                if origin_body is not None and obj["body"] == origin_body:
                    origin.append(_origin_node(obj))
            elif not obj.get("body"):
                origin.append(_origin_node(obj))  # the component's own origin
    for owner, node in sketch_curves:
        # Fusion keeps them in the sketch: a row under the sketch's own
        holder = next((n for n in sketches if n["object"] == owner), None)
        if holder is not None:
            holder["children"].append(node)
        else:
            sketches.append(node)
    origin.sort(key=lambda n: ORIGIN_ROLES.index(n["role"]))
    folders = []
    if selection_sets and component is None:
        folders.append(_folder("selection_sets", tr("Selection Sets"), selection_sets))
    if studies and component is None:  # Fusion: at the top of the browser
        folders.append(_folder("motion_studies", tr("Motion Studies"), studies))
    if analysis and component is None:
        folders.append(_folder("analysis", tr("Analysis"), analysis))
    suffix = "" if component is None else ":" + component
    if origin:
        folders.append(_folder("origin" + suffix, tr("Origin"), origin))
    if bodies:
        folders.append(_folder("bodies" + suffix, tr("Bodies"), bodies))
    if features:
        folders.append(_folder("features" + suffix, tr("Features"), features))
    if joints:
        folders.append(_folder("joints" + suffix, tr("Joints"), joints))
    if joint_origins:
        folders.append(_folder("joint_origins" + suffix, tr("Joint Origins"), joint_origins))
    if contacts:
        folders.append(_folder("contacts" + suffix, tr("Contacts"), contacts))
    if sketches:
        folders.append(_folder("sketches" + suffix, tr("Sketches"), sketches))
    if construction:
        folders.append(_folder("construction" + suffix, tr("Construction"), construction))
    if canvases:
        folders.append(_folder("canvases" + suffix, tr("Canvases"), canvases))
    if decals:
        folders.append(_folder("decals" + suffix, tr("Decals"), decals))
    folders.extend(flat_patterns)
    if drawings:
        folders.append(_folder("drawings", tr("Drawings"), drawings))
    return folders


def _component_nodes(by_component, parent, active_body, active_component, seen):
    """The component rows inside ``parent`` (a component name, None for the root), each
    with its folders and its own components, in the order they were made."""
    nodes = []
    for obj in by_component.get(parent, []):
        if obj["type_id"] not in COMPONENT_TYPES or obj["name"] in seen:
            continue
        seen.add(obj["name"])
        name = obj["name"]
        children = _folders(by_component.get(name, []), active_body, name)
        children += _component_nodes(by_component, name, active_body, active_component, seen)
        icon = "sm_component" if obj.get("sheet_metal_component") else "new_component"
        if obj.get("linked"):
            # an external component (Fusion's link icon): inserted from another design
            icon = "update_available" if obj.get("out_of_date") else "insert_component"
        if obj.get("pinned"):
            icon = "pinned"
        node = _item(
            "component:",
            obj,
            # a Sheet Metal component (sheetmetal_component.py) shows a bent sheet
            icon,
            "component",
            active=name == active_component,
            children=children,
            grounded=bool(obj.get("grounded")),  # the menu then offers Unground
            pinned=bool(obj.get("pinned")),
            unselectable=obj.get("selectable") is False,
        )
        if node["active"]:
            node["tip"] = node["tip"] or tr("Active component: new sketches and bodies go here")
        if obj.get("pinned"):
            node["tip"] = (node["tip"] + "; " if node["tip"] else "") + tr("Pinned: it cannot move")
        if obj.get("linked"):
            if obj.get("in_place"):
                note = tr(
                    "Linked to {design}: edited in place (Finish Edit In Place over the view saves it there)",
                    design=obj["linked"],
                )
            elif obj.get("out_of_date"):
                note = tr(
                    "Linked to {design}: out of date (right-click > Get Latest)", design=obj["linked"]
                )
            else:
                note = tr("Linked to {design}", design=obj["linked"])
            node["tip"] = (node["tip"] + "; " if node["tip"] else "") + note
        nodes.append(node)
    return nodes


def build(
    doc_label,
    objects,
    units="mm",
    active_body=None,
    views=(),
    active_component=None,
    settings_extra=(),
):
    """The whole browser tree for a document. ``views``: names of saved named views;
    ``active_component``: name of the active component (None: the root is active). Each
    row may carry "component": the name of the component it is in (None: the root).
    ``settings_extra``: more rows under Document Settings, (key, label, icon, kind, tip)
    (the design's sheet metal rule, wave 6)."""
    by_component = {}
    for obj in objects:
        by_component.setdefault(obj.get("component"), []).append(obj)
    folders = _folders(by_component.get(None, []), active_body, None)
    components = _component_nodes(by_component, None, active_body, active_component, set())
    settings = _node(
        "settings",
        tr("Document Settings"),
        "tl_settings",
        "settings",
        children=[
            _node(
                "settings:units",
                tr("Units: {units}", units=units),
                "units",
                "units",
                tip=tr("Click to change the units of this design"),
            ),
        ]
        + [_node(k, label, icon, kind, tip=tip) for k, label, icon, kind, tip in settings_extra],
    )
    named = [
        _node("view:" + label, label.upper(), "nav_lookat", "view", command)
        for label, command in NAMED_VIEWS
    ]
    named += [_node("saved_view:" + name, name, "nav_lookat", "saved_view", name) for name in views]
    children = [settings, _node("views", tr("Named Views"), "folder", "views", children=named)]
    children += folders
    children += components  # Fusion lists the components after the root's own folders
    # (wave 7) a design that holds components is an assembly: Fusion's stacked icon
    root = _node(
        "document",
        doc_label,
        "assembly" if components else "document",
        "document",
        children=children,
    )
    root["active"] = active_component is None  # the root component's activate mark
    if root["active"] and components:
        root["tip"] = tr("Active component (root): new sketches and bodies go here")
    return root


def signature(tree):
    """Cheap value to compare between refreshes."""
    return (
        tree["key"],
        tree["label"],
        tree["visible"],
        tree["active"],
        tree["status"],
        tree["tip"],
        tree.get("icon"),
        tree.get("locked", False),
        tree.get("unselectable", False),
        tuple(signature(c) for c in tree["children"]),
    )


def row_changes(have, want):
    """How the rows with the keys `have` become those of `want`: (the places in `have` of those that go, the places
    in `want` of those that come), each from the first on; the others stay in their order. None when they do not, or
    when a key is there twice: then all of them are made again."""
    old, new = set(have), set(want)
    if len(old) != len(have) or len(new) != len(want):
        return None
    if [k for k in have if k in new] != [k for k in want if k in old]:
        return None
    return [i for i, k in enumerate(have) if k not in new], [i for i, k in enumerate(want) if k not in old]


def walk(tree):
    yield tree
    for child in tree["children"]:
        yield from walk(child)


def find(tree, key):
    for node in walk(tree):
        if node["key"] == key:
            return node
    return None


def node_for_object(tree, name, body_of=None):
    """Key of the node that shows object ``name``: itself (sketch, body, plane...),
    else its body (a feature lives in the timeline, its result in the body)."""
    for node in walk(tree):
        if node["object"] == name and node["kind"] not in ("view", "saved_view"):
            return node["key"]
    if body_of:
        for node in walk(tree):
            if node["kind"] == "body" and node["object"] == body_of:
                return node["key"]
    return None


def hover_row(tree, chain):
    """Key of the row a hover in the 3D view lights up: `chain` holds the names of what is
    under the mouse, outermost first (a component, the body in it, the step whose face it
    is); the innermost one with a row of its own wins (the body over its component). A
    step has no row: browser_ui puts its body's name after it. None when nothing has one."""
    rows = RowIndex.of(tree).rows
    for name in reversed(list(chain)):
        if name in rows:
            return rows[name]
    return None


def shown_row(tree, key, is_open):
    """The row that shows `key`: itself, or the outermost closed folder / component above
    it (its row is hidden inside). `is_open(key)` says whether a row is expanded."""
    above = RowIndex.of(tree).path_to(key)
    if above is None:
        return None
    for parent in above:
        if not is_open(parent):
            return parent
    return key


class RowIndex:
    """What hover_row and shown_row look up in a tree, made once per tree instead of on
    every hover in the 3D view (each walked the whole tree: ~2-3 ms on a robot's 5,000
    rows, every 30 ms while the mouse or a VR pointer moves). browser_ui never changes a
    tree once it is built (a change in the design builds a new one), so the index of the
    last tree asked about is kept and made again only for another tree."""

    _last = None

    def __init__(self, tree):
        self.tree = tree
        self.rows = {}  # object name -> key of its first row (walk order), as hover_row
        self._above = {}  # key -> keys above its first row (walk order), as path_to finds
        self._add(tree, ())

    def _add(self, node, above):
        # the order of walk(): a row, then each of its children with what is inside it
        if node["object"] and node["kind"] not in ("view", "saved_view", "folder"):
            self.rows.setdefault(node["object"], node["key"])
        self._above.setdefault(node["key"], above)
        if node["children"]:
            inside = above + (node["key"],)  # (one tuple shared by all its children)
            for child in node["children"]:
                self._add(child, inside)

    @classmethod
    def of(cls, tree):
        index = cls._last
        if index is None or index.tree is not tree:
            index = cls._last = cls(tree)
        return index

    def path_to(self, key):
        """path_to(tree, key): keys of the folders above the first row with ``key``,
        outermost first; None when no row has it."""
        above = self._above.get(key)
        return None if above is None else list(above)


def second_click(key, kind, last_click, selected, on_name, renamable):
    """Whether a plain left click on row `key` (of `kind`) is the second click that renames
    it in place, like Fusion's browser and Windows Explorer: the click before it in the
    browser was a plain click on this same row, the row is still the only one selected, and
    this click is on its name (not its eye, icon, expand arrow or activate ring).
    `selected`: keys of the selected rows; `renamable`: the kinds that can be renamed. The
    browser waits the double-click time before it opens the field (a double-click edits)."""
    return (
        bool(on_name)
        and key is not None
        and key == last_click
        and list(selected) == [key]
        and kind in renamable
    )


def path_to(tree, key, _path=None):
    """Keys of the folders above ``key`` (to expand them), or None if not found."""
    _path = _path or []
    if tree["key"] == key:
        return _path
    for child in tree["children"]:
        found = path_to(child, key, _path + [tree["key"]])
        if found is not None:
            return found
    return None


# What the right-click menu offers per kind of node, in Fusion's order. The UI
# leaves out entries that do not apply (e.g. no Delete for an origin plane).
# What a row's menu keeps while a command's dialog is open: only what changes what is seen
# or what can be picked, never the design, the selection or the command (wave 7).
# no-tr: begin
WHILE_COMMAND = (
    "Show/Hide",
    "Selectable/Unselectable",
    "Opacity Control",
    "Find in Window",
    "Show All Components",
    "Show All Bodies",
    "Show All Sketches",
    "Hide All Sketches",
    "Show Profile",
    "Show Dimensions",
)
# no-tr: end


def while_command(entries):
    """The entries of a row's menu that stay while a command's dialog is open, in their
    order, without separators left at an end or doubled."""
    kept = []
    for entry in entries:
        if entry == "-":
            if kept and kept[-1] != "-":
                kept.append(entry)
        elif entry in WHILE_COMMAND:
            kept.append(entry)
    while kept and kept[-1] == "-":
        kept.pop()
    return kept


MENUS = {
    "form_body": [tr("Rename"), tr("Delete"), "-", "Show/Hide", tr("Find in Window")],  # form_browser_ui
    "selection_set": [tr("Update Selection Set"), "-", tr("Rename"), tr("Delete")],
    "document": [
        tr("Activate"),
        tr("New Component"),
        tr("Paste"),
        tr("Paste New"),
        "-",
        tr("Show All Components"),
        tr("Show All Bodies"),
        tr("Show All Sketches"),
        tr("Hide All Sketches"),
        "-",
        # (replay-g) Fusion: "Select any component in the browser, right-click it, and select
        # Create Drawing"; the design's own row is its top component: the whole assembly.
        tr("Create Drawing"),
        "-",
        # (on every body of the design; Properties: of the whole design)
        tr("Physical Material"),
        tr("Appearance"),
        tr("Properties"),
        "-",
        tr("Update from Partdown..."),  # (a design that came from Partdown files: partdown_ui)
        tr("Rename"),
        "-",
        # Fusion's switch between a parametric and a direct design; the browser shows the
        # entry that switches ("Do Not Capture Design History" while history is captured).
        "Capture Design History",  # no-tr
    ],
    "units": [tr("Change Active Units")],
    "sheet_metal_rule": [tr("Sheet Metal Rules")],
    "plastic_rule": [tr("Assign Plastic Rule"), tr("Manage Plastic Rules")],
    "settings": [tr("Change Active Units")],
    "views": [tr("New Named View")],
    "view": [tr("Go to View")],
    "saved_view": [tr("Go to View"), "-", tr("Rename"), tr("Delete")],
    "folder": ["Show/Hide"],
    # a design without history: fillets, chamfers and holes can be edited (direct_features.py)
    "direct_feature": [tr("Edit Feature"), "-", tr("Rename"), tr("Dissolve"), tr("Delete")],
    "origin": ["Show/Hide", "-", tr("Create Sketch")],
    "component": [
        tr("Activate"),
        tr("New Component"),
        "-",
        tr("Ground to Parent"),  # (Fusion's name since 2024; "Unground From Parent" when it is)
        tr("Pin", about="a component: hold it where it is"),  # (the old Ground: fixed in the design itself; "Unpin" when it is)
        tr("Rigid Group"),  # (starts with the selected components)
        "-",
        tr("Move/Copy"),  # (wave 7: Fusion's component menu has it; Move opens on the component)
        tr("Copy"),
        tr("Cut", about="clipboard: cut and paste"),  # (Paste then moves it into the component pasted into)
        tr("Paste"),
        tr("Paste New"),
        "-",
        tr("Create Drawing"),  # (wave 7: the DRAWING workspace's Create Drawing)
        tr("Properties"),  # (wave 7: shown when the Properties command exists)
        tr("Cycle Component Color"),  # (wave 7, library-2: while component colours show)
        "-",
        "Show/Hide",
        tr("Selectable/Unselectable"),
        tr("Opacity Control"),
        tr("Display Detail Control"),
        tr("Isolate"),
        tr("Find in Window"),
        tr("Find in Timeline"),
        tr("Create Selection Set"),  # (Fusion: of the selected rows; selection_sets_ui)
        "-",
        # (on every body of the component, as Fusion's component menu)
        tr("Physical Material"),
        tr("Appearance"),
        tr("Remove Appearance Override"),
        tr("Texture Map Controls"),  # (on its first body with a pattern)
        tr("Save As Mesh"),
        tr("Save Copy As"),  # (the component as a design of its own: save_copy_ui)
        tr("Add to My Library"),  # (a copy for other designs: my_library_ui)
        tr("Edit In Place"),
        tr("Finish Edit In Place"),
        tr("Open"),
        tr("Find Design"),  # (only while its design is not found)
        tr("Get Latest"),
        tr("Update from Partdown..."),  # (a component that came from Partdown files)
        tr("Switch Configuration"),  # (a configuration of a configured design)
        tr("Break Link"),
        "-",
        tr("Configure"),  # (a configured design: configurations_ui)
        tr("Move to Component"),
        tr("Rename"),
        tr("Remove", about="takes a body out of the design from this step on"),
        tr("Delete"),
    ],
    "body": [
        tr("Activate Body"),
        tr("Create Components from Bodies"),
        tr("Rebuild with Timeline (AI)..."),  # (beta 3, at-tools: rebuild_ui)
        "-",
        tr("Ground to Parent"),  # (Fusion's name since 2024; "Unground From Parent" when it is)
        tr("Pin", about="a component: hold it where it is"),
        "-",
        tr("Move/Copy"),  # (as on a component's row: Move opens on the body)
        tr("Copy"),
        tr("Cut", about="clipboard: cut and paste"),  # (Paste then moves it into the component pasted into)
        tr("Paste"),
        "-",
        "Show/Hide",
        tr("Selectable/Unselectable"),
        tr("Opacity Control"),
        tr("Display Detail Control"),
        tr("Isolate"),
        tr("Find in Window"),
        tr("Find in Timeline"),
        tr("Create Selection Set"),
        "-",
        # (the Physical Material and Appearance commands, on the selected bodies)
        tr("Physical Material"),
        tr("Appearance"),
        tr("Remove Appearance Override"),  # (its Appearance and face looks: the material's shows)
        tr("Texture Map Controls"),  # (how its pattern lies on it)
        tr("Save As Mesh"),
        tr("Add to My Library"),
        tr("Properties"),  # (wave 7, looks: Fission180_Properties on this body)
        "-",
        tr("Configure"),  # (a configured design: configurations_ui)
        tr("Move to Component"),
        tr("Rename"),
        tr("Remove", about="takes a body out of the design from this step on"),
        tr("Delete"),
    ],
    "joint": [
        tr("Edit Joint"),
        tr("Edit Joint Limits"),
        tr("Drive Joints"),
        tr("Lock"),  # (Unlock while it is locked)
        tr("Animate Joint"),
        tr("Animate Joint Relationships"),
        "-",
        "Show/Hide",
        tr("Suppress"),
        tr("Find in Timeline"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "rigid_group": [
        tr("Edit Rigid Group"),
        "-",
        tr("Suppress"),
        tr("Find in Timeline"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "tangent": [
        tr("Edit Tangent Relationship"),
        "-",
        tr("Suppress"),
        tr("Find in Timeline"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "motion_link": [
        tr("Edit Motion Link"),
        "-",
        tr("Suppress"),
        tr("Find in Timeline"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "contact_set": [
        tr("Edit Contact Set"),
        "-",
        tr("Suppress"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "motion_study": [
        tr("Edit Motion Study"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "joint_origin": [
        tr("Edit Joint Origin"),
        "-",
        "Show/Hide",
        tr("Find in Timeline"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "sketch": [
        tr("Edit Sketch"),
        tr("Redefine Sketch Plane"),
        "-",
        tr("Save As DXF"),
        "-",
        tr("Show Profile"),  # (ticked while on: sketch_show)
        tr("Show Dimensions"),
        "Show/Hide",
        tr("Look At"),
        tr("Find in Window"),
        tr("Find in Timeline"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "sketch_curves": [tr("Edit Feature"), "-", "Show/Hide", tr("Find in Window"), "-", tr("Delete")],
    "construction": [
        tr("Edit Feature"),
        "-",
        "Show/Hide",
        tr("Find in Window"),
        tr("Find in Timeline"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "mesh_body": [
        tr("Convert Mesh"),
        tr("Repair"),
        tr("Rebuild with Timeline (AI)..."),  # (beta 3, at-tools: rebuild_ui)
        tr("Edit Feature"),
        "-",
        "Show/Hide",
        tr("Selectable/Unselectable"),
        tr("Opacity Control"),
        tr("Find in Window"),
        tr("Find in Timeline"),
        "-",
        tr("Physical Material"),
        tr("Properties"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "canvas": [
        tr("Edit Canvas"),
        tr("Calibrate"),
        "-",
        "Show/Hide",
        tr("Find in Window"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "analysis": [tr("Edit Feature"), "-", "Show/Hide", "-", tr("Rename"), tr("Delete")],
    "decal": [
        tr("Edit Decal"),
        "-",
        "Show/Hide",
        tr("Find in Window"),
        tr("Find in Timeline"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "drawing": [tr("Open Drawing"), tr("Document Settings"), "-", tr("Rename"), tr("Delete")],
    "flat_pattern": [
        tr("Open Flat Pattern"),
        tr("Edit Flat Pattern"),
        tr("Export DXF"),
        "-",
        tr("Show/Hide Bend Lines"),
        tr("Show/Hide Bend Extents"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
}


def menu_for(node):
    """Right-click entries for a node ("-" is a separator)."""
    entries = list(MENUS.get(node["kind"], []))
    if node["kind"] == "folder" and node["visible"] is None:
        entries = []
    if node["kind"] == "direct_feature" and not node.get("editable"):
        entries = entries[2:]
    return entries


# -- several rows selected ---------------------------------------------------------------------
def menu_targets(node, selected):
    """The rows a right-click entry acts on (Fusion): every selected row when the clicked row
    is one of them, else the clicked row alone (the browser selects it first). ``selected``:
    the selected rows' nodes."""
    rows = [n for n in selected if n]
    if node["key"] in [n["key"] for n in rows]:
        return rows
    return [node]


def eye_rows(rows):
    """The rows an eye or Show / Hide changes together: those with an eye, components first,
    outer ones before the ones inside them (a hidden component remembers what it hid and
    shows it again with its own eye), then the others in their order. ``rows``: nodes with
    a "depth" (folders above them) where known."""
    shown = [n for n in rows if n.get("visible") is not None]
    parts = sorted([n for n in shown if n["kind"] == "component"], key=lambda n: n.get("depth", 0))
    return parts + [n for n in shown if n["kind"] != "component"]


def with_depth(tree, nodes):
    """Copies of nodes with their "depth" (how many rows are above them) for eye_rows."""
    out = []
    for n in nodes:
        path = path_to(tree, n["key"]) if tree is not None else None
        copy = dict(n)
        copy["depth"] = len(path) if path else 0
        out.append(copy)
    return out


def tree_items(tree):
    """Every item of a Qt tree widget, a parent before its children, top to bottom: the order
    Qt's QTreeWidgetItemIterator gives. Walked by hand because PySide keeps each iterator alive
    as a child of the tree, so one made per walk stayed in memory for the whole session and
    made removing rows slower and slower (memory E5-07). Duck-typed: anything with
    topLevelItemCount / topLevelItem and items with childCount / child."""
    stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount() - 1, -1, -1)]
    while stack:
        item = stack.pop()
        yield item
        stack.extend(item.child(j) for j in range(item.childCount() - 1, -1, -1))
