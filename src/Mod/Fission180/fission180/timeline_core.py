# SPDX-License-Identifier: LGPL-2.1-or-later
"""The design timeline as data: one row of steps for the whole design, like Fusion.

Pure Python (no FreeCAD, no Qt) so it is unit tested outside FreeCAD.

Input: one dict per step, in the order of its own body (PartDesign keeps a body's
steps in ``Body.Group``), plus each body's Tip:

    {"name", "label", "type_id", "body" (body name or None), "key" (creation order),
     "suppressed" (bool), "error" (str), "warning" (str), "deps" ([names it uses])}

FreeCAD keeps one history per body; Fusion shows one timeline for the design. The
bodies' lists are merged by creation order (``key``), never changing the order
inside a body, so the merged row is always a valid FreeCAD history.

The history marker is FreeCAD's ``Body.Tip``: a step is active when it is at or
before its body's Tip. Only solid steps can be a Tip, so by the Tips alone the marker
sits just before the first rolled-back solid step (or at the end). Fusion's marker can
also stand before a sketch or plane that comes after the last active solid step: the
name of the step right after the marker (``marker_before``) says so; it is ignored when
it does not fit the Tips (after an undo, say). Before the first solid step every body
has no Tip (an empty design, like Fusion's timeline rolled to the beginning).

A Hardware part (INSERT > Hardware...) is two steps here, its component's and its Hardware
step right after it; Fusion's inserted part is one. The marker never stands between them:
by the Tips alone (its Hardware step rolled back) it goes before both, and a marker put
right after the component step (dropped there, Roll History Marker Here) goes after both.
"""

import functools
import heapq
import re
from dataclasses import dataclass, field
from .i18n import tfmt, tjoin, tr

# kind -> (Fusion's name for the step, icon in icons/ui)
KINDS = {
    "sketch": (tr("Sketch"), "sk_rectangle"),
    "extrude": (tr("Extrude"), "extrude"),
    "revolve": (tr("Revolve"), "revolve"),
    "sweep": (tr("Sweep"), "sweep"),
    "loft": (tr("Loft"), "loft"),
    "rib": (tr("Rib"), "rib"),
    "web": (tr("Web"), "web"),
    "emboss": (tr("Emboss"), "emboss"),
    "hole": (tr("Hole"), "hole"),
    "thread": (tr("Thread"), "thread"),
    "box": (tr("Box"), "box"),
    "cylinder": (tr("Cylinder"), "cylinder"),
    "sphere": (tr("Sphere"), "sphere"),
    "torus": (tr("Torus"), "torus"),
    "coil": (tr("Coil"), "coil"),
    "pipe": (tr("Pipe"), "pipe"),
    "code": (tr("Code"), "code"),
    "gear": (tr("Gear"), "gear"),
    "hardware": (tr("Hardware"), "hardware"),  # INSERT > Hardware... (hardware.py)
    "primitive": (tr("Primitive"), "box"),
    "pattern_rect": (tr("Rectangular Pattern"), "pattern_rect"),
    "pattern_circ": (tr("Circular Pattern"), "pattern_circ"),
    "pattern_path": (tr("Pattern on Path"), "pattern_rect"),
    "pattern": (tr("Pattern"), "pattern_rect"),
    "mirror": (tr("Mirror"), "mirror"),
    "thicken": (tr("Thicken"), "thicken"),
    "fillet": (tr("Fillet"), "fillet"),
    "chamfer": (tr("Chamfer"), "chamfer"),
    "shell": (tr("Shell"), "shell"),
    "draft": (tr("Draft"), "draft"),
    "scale": (tr("Scale"), "scale"),
    "combine": (tr("Combine"), "combine"),
    "split_body": (tr("Split Body"), "split_body"),
    "split_face": (tr("Split Face"), "split_face"),
    "move": (tr("Move"), "move"),
    "component_move": (tr("Move"), "move"),  # a captured move of a component (Capture Position)
    "presspull": (tr("Press Pull"), "press_pull"),
    "offset_face": (tr("Offset Face"), "offset_face"),
    "replace_face": (tr("Replace Face"), "replace_face"),
    "delete_face": (tr("Delete Face"), "delete"),
    "plane": (tr("Plane"), "offset_plane"),
    "axis": (tr("Axis"), "axis"),
    "point": (tr("Point"), "point"),
    "ucs": (tr("Coordinate System"), "ucs"),
    "derive": (tr("Derive"), "derive"),
    "decal": (tr("Decal"), "decal"),
    "insert_mesh": (tr("Insert Mesh"), "insert_mesh"),
    "convert_mesh": (tr("Convert Mesh"), "convert_mesh"),
    "mesh_repair": (tr("Repair"), "mesh_repair"),
    "mesh_remesh": (tr("Remesh"), "mesh_remesh"),
    "mesh_reduce": (tr("Reduce"), "mesh_reduce"),
    "mesh_smooth": (tr("Smooth"), "mesh_smooth"),
    "mesh_scale": (tr("Scale"), "scale"),
    "mesh_move": (tr("Move"), "move"),
    "mesh_plane_cut": (tr("Plane Cut"), "mesh_plane_cut"),
    "mesh_separate": (tr("Separate"), "mesh_separate"),
    "mesh_combine": (tr("Combine"), "mesh_combine"),
    "mesh_reverse_normal": (tr("Reverse Normal"), "mesh_reverse_normal"),
    "mesh_shell": (tr("Shell"), "mesh_shell"),
    "mesh_erase_fill": (tr("Erase And Fill"), "mesh_erase_fill"),
    "mesh_delete_faces": (tr("Delete Faces"), "mesh_delete_faces"),
    "mesh_face_groups": (tr("Generate Face Groups"), "mesh_face_groups"),
    "mesh_direct_edit": (tr("Mesh Base Feature"), "mesh_direct_edit"),
    "mesh_create_group": (tr("Create Face Group"), "mesh_create_group"),
    "mesh_combine_groups": (tr("Combine Face Groups"), "mesh_combine_groups"),
    "tessellate": (tr("Tessellate"), "mesh_tessellate"),
    "lattice": (tr("Volumetric Lattice"), "lattice"),
    "insert_step": (tr("Insert STEP"), "insert_step"),
    "base": (tr("Base Feature"), "base_feature"),
    "form": (tr("Form"), "form_create"),
    "generated": (tr("Generative Design"), "gen_outcome"),
    "shape_optimized": (tr("Shape Optimization"), "sim_shape"),
    "form_cut": (tr("Cut to the Original"), "combine"),
    "remove": (tr("Remove", about="takes a body out of the design from this step on"), "remove"),
    "align": (tr("Align"), "align"),
    "silhouette_split": (tr("Silhouette Split"), "silhouette_split"),
    "component": (tr("Component"), "new_component"),
    "group": (tr("Group", about="noun: timeline steps in a folder"), "folder"),
    "joint": (tr("Joint"), "joint"),
    "as_built_joint": (tr("As-Built Joint"), "joint_asbuilt"),
    "joint_origin": (tr("Joint Origin"), "joint_origin"),
    "rigid_group": (tr("Rigid Group"), "rigid_group"),
    "position": (tr("Position"), "position"),
    "motion_link": (tr("Motion Link"), "motion_link"),
    "tangent": (tr("Tangent Relationship"), "tangent_relationship"),
    "other": (tr("Feature"), "workspace_design"),
}

KIND_BY_TYPEID = {
    "Sketcher::SketchObject": "sketch",
    "App::Part": "component",  # a component's creation (Fusion shows it in the timeline)
    "PartDesign::Pad": "extrude",
    "PartDesign::Pocket": "extrude",  # Fusion calls cut extrudes "Extrude" too
    "PartDesign::Revolution": "revolve",
    "PartDesign::Groove": "revolve",
    "PartDesign::Hole": "hole",
    "PartDesign::Fillet": "fillet",
    "PartDesign::Chamfer": "chamfer",
    "PartDesign::Draft": "draft",
    "PartDesign::Thickness": "shell",
    "PartDesign::Mirrored": "mirror",
    "PartDesign::LinearPattern": "pattern_rect",
    "PartDesign::PolarPattern": "pattern_circ",
    "PartDesign::MultiTransform": "pattern",
    "PartDesign::Scaled": "scale",
    "PartDesign::AdditiveLoft": "loft",
    "PartDesign::SubtractiveLoft": "loft",
    "PartDesign::AdditivePipe": "sweep",
    "PartDesign::SubtractivePipe": "sweep",
    "PartDesign::AdditiveHelix": "coil",
    "PartDesign::SubtractiveHelix": "coil",
    "PartDesign::AdditiveBox": "box",
    "PartDesign::SubtractiveBox": "box",
    "PartDesign::AdditiveCylinder": "cylinder",
    "PartDesign::SubtractiveCylinder": "cylinder",
    "PartDesign::AdditiveSphere": "sphere",
    "PartDesign::SubtractiveSphere": "sphere",
    "PartDesign::AdditiveTorus": "torus",
    "PartDesign::SubtractiveTorus": "torus",
    "PartDesign::Boolean": "combine",
    "PartDesign::FeatureBase": "base",
    "PartDesign::Plane": "plane",
    "PartDesign::Line": "axis",
    "PartDesign::Point": "point",
    "PartDesign::CoordinateSystem": "ucs",
    "PartDesign::ShapeBinder": "derive",
    "PartDesign::SubShapeBinder": "derive",
    "Part::DatumPlane": "plane",
    "Part::DatumLine": "axis",
    "Part::DatumPoint": "point",
    "Part::Box": "box",
    "Part::Cylinder": "cylinder",
    "Part::Sphere": "sphere",
    "Part::Torus": "torus",
    "Part::Helix": "coil",
    "Part::Extrusion": "extrude",
    "Part::Revolution": "revolve",
    "Part::Loft": "loft",
    "Part::Sweep": "sweep",
    "Part::Fillet": "fillet",
    "Part::Chamfer": "chamfer",
    "Part::Thickness": "shell",
    "Part::Mirroring": "mirror",
    "Part::Fuse": "combine",
    "Part::Cut": "combine",
    "Part::Common": "combine",
    "Part::MultiFuse": "combine",
    "Part::MultiCommon": "combine",
}

# Fission 180's own Python features report "Fission180::<Fission180Type>".
KIND_BY_FISSION180_TYPE = {
    "Code": "code",
    "PressPull": "presspull",
    "FilletSets": "fillet",
    "ChamferSets": "chamfer",
    "Extrude": "extrude",
    "OffsetFace": "offset_face",
    "ReplaceFace": "replace_face",
    "SplitBody": "split_body",
    "SplitFace": "split_face",
    "RectangularPattern": "pattern_rect",
    "CircularPattern": "pattern_circ",
    "PatternOnPath": "pattern_path",
    "DeleteFace": "delete_face",
    "Move": "move",
    "MoveCopy": "move",
    "ComponentMove": "component_move",
    "InsertMesh": "insert_mesh",
    "ConvertMesh": "convert_mesh",
    "MeshRepair": "mesh_repair",
    "MeshRemesh": "mesh_remesh",
    "MeshReduce": "mesh_reduce",
    "MeshSmooth": "mesh_smooth",
    "MeshScale": "mesh_scale",
    "MeshMove": "mesh_move",
    "MeshPlaneCut": "mesh_plane_cut",
    "MeshSeparate": "mesh_separate",
    "MeshCombine": "mesh_combine",
    "MeshReverseNormal": "mesh_reverse_normal",
    "MeshShell": "mesh_shell",
    "MeshEraseFill": "mesh_erase_fill",
    "MeshDeleteFaces": "mesh_delete_faces",
    "MeshFaceGroups": "mesh_face_groups",
    "MeshDirectEdit": "mesh_direct_edit",
    "MeshCreateFaceGroup": "mesh_create_group",
    "MeshCombineFaceGroups": "mesh_combine_groups",
    "Tessellate": "tessellate",
    "Lattice": "lattice",
    "InsertSTEP": "insert_step",
    "Joint": "joint",
    "AsBuiltJoint": "as_built_joint",
    "JointOrigin": "joint_origin",
    "RigidGroup": "rigid_group",
    "Position": "position",
    "MotionLink": "motion_link",
    "Tangent": "tangent",
    "BaseFeature": "base",
    "Form": "form",
    "Generated": "generated",
    "ShapeOptimized": "shape_optimized",
    "FormCut": "form_cut",  # voxel_form.py
    "Remove": "remove",
    "Align": "align",
    "SilhouetteSplit": "silhouette_split",
    "MoveFace": "move",  # Move/Copy of faces (modify-2, move_face.py)
    "MirroredPart": "mirror",  # a mirrored component pasted into another design (mirrored_part.py)
    "SketchScale": "scale",  # Scale of sketches (modify-2, scale.py)
}

# The SURFACE tools' steps (names and icons live in surface_core.py, also pure Python).
from . import surface_core as _surface_core  # noqa: E402

KINDS.update(_surface_core.TIMELINE_KINDS)
KIND_BY_FISSION180_TYPE.update(_surface_core.TIMELINE_BY_TYPE)

# Steps that are not a solid: they never carry the history marker (FreeCAD's Tip).
NON_SOLID_KINDS = {
    "sketch",
    "plane",
    "axis",
    "point",
    "ucs",
    "derive",
    "decal",
    "group",
    "component",
    "insert_mesh",
    "joint",
    "as_built_joint",
    "joint_origin",
    "rigid_group",
    "position",
    "motion_link",
    "tangent",
    "component_move",
}


def _words(camel):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", camel).strip()


def classify(type_id):
    """Kind of a step from its FreeCAD TypeId (or "Fission180::<Type>")."""
    kind = KIND_BY_TYPEID.get(type_id)
    if kind:
        return kind
    if type_id.startswith("Fission180::"):
        name = type_id.split("::", 1)[1]
        if name in KIND_BY_FISSION180_TYPE:
            return KIND_BY_FISSION180_TYPE[name]
        low = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()
        if low in KINDS:
            return low
        return "other"
    if type_id.startswith(("PartDesign::Additive", "PartDesign::Subtractive")):
        return "primitive"
    return "other"


def title_base(type_id, kind):
    """Fusion's name for the step ("Extrude", "Press Pull", ...)."""
    if kind == "other" and type_id.startswith("Fission180::"):
        return _words(type_id.split("::", 1)[1]) or KINDS["other"][0]
    return KINDS.get(kind, KINDS["other"])[0]


def icon_for(kind):
    return KINDS.get(kind, KINDS["other"])[1]


def is_solid(kind):
    return kind not in NON_SOLID_KINDS


# (a design's names are asked at every read of the browser and the timeline)
@functools.lru_cache(maxsize=20000)
def _strip(text):
    return re.sub(r"[\s_]*\d+$", "", text or "").strip().lower()


@functools.lru_cache(maxsize=20000)
def is_default_label(label, name):
    """True while the user has not renamed the step: FreeCAD's labels are the object
    name with a number ("Pad", "Pad001"); a renamed step shows its own name."""
    if not label or label == name:
        return True
    return _strip(label) == _strip(name)


@dataclass(frozen=True)
class Item:
    index: int
    name: str
    label: str
    type_id: str
    kind: str
    title: str  # "Extrude 2": Fusion's name, numbered per kind
    display: str  # what the timeline calls it: the title, or the user's own name
    body: object  # body name or None (a step outside any body)
    solid: bool
    state: str  # "done" | "rolled_back"
    suppressed: bool = False
    status: str = "ok"  # "ok" | "warning" | "error"
    message: str = ""
    key: float = 0.0
    deps: tuple = field(default=())
    group: str = ""  # timeline group id ("" = not in a group)
    group_name: str = ""
    component: str = ""  # the component the step belongs to ("" = the root)
    component_name: str = ""
    locked: bool = False  # a fully constrained sketch: Fusion's padlock on its icon

    @property
    def icon(self):
        return icon_for(self.kind)


@dataclass(frozen=True)
class Timeline:
    items: tuple
    marker: int  # slot of the history marker: number of steps before it
    tips: dict  # body name -> tip name (or None)
    before: str = ""  # the step right after the marker, when it stands before a sketch

    @property
    def at_end(self):
        return self.marker >= len(self.items)

    def names(self):
        return [i.name for i in self.items]

    def find(self, name):
        for item in self.items:
            if item.name == name:
                return item
        return None


def merge(features):
    """Merge per-body step lists into one row by creation order.

    A body's own order is never changed. Each step is ranked by the smallest key
    from it to the end of its body (so a step inserted at the marker while rolled
    back stays at the marker), then the lists are merged like sorted lists."""
    sequences = {}
    order = []
    for f in features:
        body = f.get("body")
        if body not in sequences:
            sequences[body] = []
            order.append(body)
        sequences[body].append(f)
    if None in sequences:
        # Steps outside the bodies (components, their moves, joints...) form no chain: each
        # stands where its own key puts it (a component made while the timeline is rolled
        # back goes in at the marker, before older steps of its kind).
        sequences[None].sort(key=lambda f: float(f.get("key", 0)))
    effective = {}
    for body, seq in sequences.items():
        low = None
        for f in reversed(seq):
            key = float(f.get("key", 0))
            low = key if low is None else min(low, key)
            effective[id(f)] = low
    # (a heap of the lists' heads: looking at every body for every step took 0.7 s of each second
    # in an assembly of 500 components)
    ranks = {body: rank for rank, body in enumerate(order)}

    def head(body, i):
        f = sequences[body][i]
        return (effective[id(f)], float(f.get("key", 0)), ranks[body], i, body)

    heads = [head(body, 0) for body in order]
    heapq.heapify(heads)
    merged = []
    while heads:
        _low, _key, _rank, i, body = heads[0]
        merged.append(sequences[body][i])
        if i + 1 < len(sequences[body]):
            heapq.heapreplace(heads, head(body, i + 1))
        else:
            heapq.heappop(heads)
    return merged


@functools.lru_cache(maxsize=20000)
def label_number(label, name):
    """The number of FreeCAD's default label ("Extrude" 0, "Extrude003" 3), None for a
    label the user typed. Only its order counts: FreeCAD counts every object it ever
    made (cancelled previews too), but within one kind of label the numbers follow the
    order the steps were made in, and Fission 180 keeps a step's label when it rebuilds it
    as another kind (an extrude turned into a cut: a new object)."""
    if not is_default_label(label, name):
        return None
    m = re.search(r"(\d+)$", label or "")
    return int(m.group(1)) if m else 0


@functools.lru_cache(maxsize=20000)
def _ai_named(label):
    """True for the AI tools' names (Sketch1, Sketch12: ai/ops/core.py), a series of its own
    beside FreeCAD's (Sketch, Sketch001, Sketch002): their numbers say nothing about which of
    the two was made first."""
    return re.search(r"(?<!\d)[1-9]\d?$", label or "") is not None


def _numbers(rows, kinds):
    """Fusion's step numbers ("Extrude 3"): steps of a kind are numbered in the order
    they were made (``created``: FreeCAD's object ID), so moving a step or adding one at
    the rolled-back marker renames nothing. A step rebuilt as another kind is a new
    object; among default labels of one kind and series the label order decides (it is
    kept)."""
    bases = [title_base(f["type_id"], k) for f, k in zip(rows, kinds)]
    groups = {}
    for i in range(len(rows)):
        groups.setdefault(bases[i], []).append(i)
    numbers = [0] * len(rows)
    for members in groups.values():
        order = sorted(
            members, key=lambda i: (float(rows[i].get("created", rows[i].get("key", 0))), i)
        )
        stems = {}
        for pos, i in enumerate(order):
            label = rows[i].get("label", rows[i]["name"])
            n = label_number(label, rows[i]["name"])
            if n is not None:
                stems.setdefault((_strip(label), _ai_named(label)), []).append((pos, n, i))
        for entries in stems.values():
            positions = [pos for pos, _n, _i in entries]
            by_label = sorted(entries, key=lambda e: (e[1], e[0]))
            for pos, (_p, _n, i) in zip(positions, by_label):
                order[pos] = i
        for rank, i in enumerate(order, 1):
            numbers[i] = rank
    return numbers


def _status(f):
    if f.get("error"):
        return "error", f["error"]
    if f.get("warning"):
        return "warning", f["warning"]
    return "ok", ""


def _part_pair(first, second):
    """True for a Hardware part's component step (``first``) followed by its own Hardware
    step: one inserted part. Rows (dicts) or Items."""

    def get(row, key):
        return row.get(key) if isinstance(row, dict) else getattr(row, key, None)

    if get(first, "type_id") != "App::Part":
        return False
    second_type = get(second, "type_id") or ""
    if classify(second_type) != "hardware":
        return False
    return bool(get(first, "name")) and get(second, "component_name") == get(first, "name")


class Last:
    """What build() worked out the last time of one design: most changes move no step, and few steps say anything new
    (the marker goes to an edited step and back at every dialog)."""

    def __init__(self):
        self.features = None
        self.arranged = None  # what _arrange said of them
        self.items = {}  # step -> (its row of the features, its Item)


def _arranged_by(f):
    """All that _arrange looks at in a row."""
    return f["name"], f.get("body"), f.get("key"), f.get("created"), f.get("label"), f["type_id"]


def _arrange(features):
    """(which row of `features` stands where, the kinds, which are solid steps, the names' numbers)"""
    rows = merge(features)
    place = {id(f): i for i, f in enumerate(features)}
    kinds = [classify(f["type_id"]) for f in rows]
    # A step outside any body has no Tip: it never rolls back.
    solid = [is_solid(k) and f.get("body") is not None for f, k in zip(rows, kinds)]
    return [place[id(f)] for f in rows], kinds, solid, _numbers(rows, kinds)


def build(features, tips, marker_before=None, last=None):
    """The whole timeline. ``tips``: {body name: tip name or None}; ``marker_before``:
    the step right after the marker when it stands before a sketch/plane (see above); ``last``:
    the design's Last, to work out only what changed (nobody writes into `features` afterwards)."""
    was = last.features if last is not None else None
    if was is None or len(was) != len(features) or any(
        f is not g and _arranged_by(f) != _arranged_by(g) for f, g in zip(features, was)
    ):
        arranged = _arrange(features)
    else:
        arranged = last.arranged
    order, kinds, solid, numbers = arranged
    rows = [features[i] for i in order]
    items_before = last.items if last is not None else {}
    if last is not None:
        last.features, last.arranged, last.items = features, arranged, {}
    positions = {}
    for f in rows:
        inside = positions.setdefault(f.get("body"), {})
        inside.setdefault(f["name"], len(inside))
    active = {}
    for i, f in enumerate(rows):
        if not solid[i]:
            continue
        body = f.get("body")
        tip = tips.get(body, "<none>")
        inside = positions.get(body, {})
        if tip == "<none>" or (tip is not None and tip not in inside):
            active[i] = True  # no information: the step is computed
        elif tip is None:
            active[i] = False
        else:
            active[i] = inside[f["name"]] <= inside[tip]
    inactive = [i for i in active if not active[i]]
    marker = min(inactive) if inactive else len(rows)
    if 0 < marker < len(rows) and _part_pair(rows[marker - 1], rows[marker]):
        marker -= 1  # the part is not there yet: its component goes back with it
    before = ""
    if marker_before:
        names = [f["name"] for f in rows]
        last_active = max([i for i in active if active[i]], default=-1)
        k = names.index(marker_before) if marker_before in names else -1
        if last_active < k < marker:  # only sketches/planes between: a valid spot
            marker, before = k, marker_before

    items = []
    for i, f in enumerate(rows):
        kind = kinds[i]
        if solid[i]:
            state = "done" if active[i] else "rolled_back"
        elif f.get("body") is None:
            # Outside the bodies only a component, a captured move of one and a pattern of
            # components roll back with the marker ("rolls"): Fusion hides a component made
            # after the marker and puts a moved one back. The rest never rolls back.
            state = "rolled_back" if (f.get("rolls") and i >= marker) else "done"
        else:
            state = "done" if i < marker else "rolled_back"
        base = title_base(f["type_id"], kind)
        title = tfmt("{kind} {number}", kind=base, number=numbers[i])
        before_it = items_before.get(f["name"])
        if before_it is not None and before_it[0] is f:
            item = before_it[1]
            if (item.index, item.state, item.title) == (i, state, title):
                items.append(item)
                last.items[f["name"]] = before_it
                continue
        label = f.get("label", f["name"])
        display = title if is_default_label(label, f["name"]) else label
        if f.get("own_label") and label:
            display = label  # a component step is called by the component's name
        status, message = _status(f)
        items.append(
            Item(
                index=i,
                name=f["name"],
                label=label,
                type_id=f["type_id"],
                kind=kind,
                title=title,
                display=display,
                body=f.get("body"),
                solid=solid[i],
                state=state,
                suppressed=bool(f.get("suppressed")),
                status=status,
                message=message,
                key=float(f.get("key", 0)),
                deps=tuple(f.get("deps", ())),
                group=f.get("group") or "",
                group_name=f.get("group_name") or "",
                component=f.get("component") or "",
                component_name=f.get("component_name") or "",
                locked=bool(f.get("locked")),
            )
        )
        if last is not None:
            last.items[f["name"]] = f, items[-1]
    return Timeline(tuple(items), marker, dict(tips), before)


def display_names(rows):
    """{name: what the timeline calls the step} for ``rows`` (build()'s input dicts).
    Steps are numbered per kind, so the rows of a few kinds (the browser's sketches and
    construction) get the same names as in the whole timeline."""
    kinds = [classify(f["type_id"]) for f in rows]
    names = {}
    for f, kind, number in zip(rows, kinds, _numbers(rows, kinds)):
        label = f.get("label", f["name"])
        title = tfmt("{kind} {number}", kind=title_base(f["type_id"], kind), number=number)
        names[f["name"]] = title if is_default_label(label, f["name"]) else label
    return names


def tooltip(item):
    """Hover text: the step's name, its component, then why it is red/yellow or off."""
    lines = [item.display]
    if item.display != item.title and item.kind != "component":
        lines.append(item.title)
    if item.kind == "component":
        lines.append(tr("Component (its bodies and sketches are in the browser)"))
    if item.component:
        lines.append(tr("In component: {component}", component=item.component))
    if item.suppressed:
        lines.append(tr("Suppressed"))
    elif item.state == "rolled_back":
        lines.append(tr("After the history marker (not computed)"))
    if item.locked:
        lines.append(tr("Fully constrained"))
    if item.status == "error":
        lines.append(tr("Error: {message}", message=item.message))
    elif item.status == "warning":
        lines.append(tr("Warning: {message}", message=item.message))
    return tjoin("\n", lines)


def signature(timeline, extra=None):
    """Cheap value to compare between refreshes to detect any change."""
    return (
        extra,
        timeline.marker,
        timeline.before,
        tuple(
            (
                i.name,
                i.display,
                i.kind,
                i.state,
                i.suppressed,
                i.status,
                i.message,
                i.group,
                i.locked,
                i.component_name,  # whose timeline lists it (a step claimed on OK)
            )
            for i in timeline.items
        ),
        tuple(sorted({(i.group, i.group_name) for i in timeline.items if i.group})),
    )


# -- groups ----------------------------------------------------------------------------
def segments(timeline, expanded=()):
    """What the timeline row shows: ("step", item) and ("group", id, name, [items],
    open). A group is a run of neighbouring steps with the same group id; it shows
    as one folder unless it is open (in ``expanded``) or the marker is inside it."""
    out = []
    items = list(timeline.items)
    i = 0
    while i < len(items):
        item = items[i]
        if not item.group:
            out.append(("step", item))
            i += 1
            continue
        j = i
        while j < len(items) and items[j].group == item.group:
            j += 1
        run = items[i:j]
        marker_inside = i < timeline.marker < j
        opened = item.group in expanded or marker_inside
        out.append(("group", item.group, item.group_name or "Group", run, opened))
        i = j
    return out


def can_group(timeline, names):
    """Fusion groups neighbouring steps that are not in a group yet. Returns
    (ok, reason)."""
    if len(names) < 2:
        return False, tr("Select two or more neighbouring steps (Shift+click).")
    index = {item.name: k for k, item in enumerate(timeline.items)}
    picks = sorted(index[n] for n in names if n in index)
    if len(picks) != len(names):
        return False, tr("Unknown step.")
    if picks != list(range(picks[0], picks[-1] + 1)):
        return False, tr("Only neighbouring steps can be grouped.")
    if any(timeline.items[k].group for k in picks):
        return False, tr("Some of these steps are already in a group.")
    return True, ""


def new_group_id(timeline):
    used = {i.group for i in timeline.items if i.group}
    n = 1
    while "g%d" % n in used:
        n += 1
    return "g%d" % n


def new_group_name(timeline):
    names = {i.group_name for i in timeline.items if i.group}
    n = 1
    while "Group %d" % n in names:  # no-tr
        n += 1
    return "Group %d" % n  # no-tr (kept in the design, a person's to change: English)


def groups_after_move(timeline, plan):
    """{name: group id} if the moved step's group changes: dragged out of its group
    it leaves it; dropped between two steps of a group it joins that group."""
    by_name = {i.name: i for i in timeline.items}
    order = list(plan.order)
    if plan.name not in by_name or plan.name not in order:
        return {}
    k = order.index(plan.name)
    item = by_name[plan.name]
    before = by_name[order[k - 1]].group if k > 0 else ""
    after = by_name[order[k + 1]].group if k + 1 < len(order) else ""
    if before and before == after and before != item.group:
        return {plan.name: before}
    if item.group and item.group not in (before, after):
        return {plan.name: ""}
    return {}


# -- the history marker ------------------------------------------------------------
def _solid_indexes(timeline):
    return [i for i, item in enumerate(timeline.items) if item.solid]


def tips_for_count(timeline, count):
    """{body: tip} so that the first ``count`` solid steps of the row are active. A body without a
    solid step in the row is left out, its Tip stays: the body of a component's copy with a joint
    origin in it lost its Tip here, and each step edited left the copies empty (2026-12-28)."""
    solids = _solid_indexes(timeline)
    active = set(solids[:count])
    tips = {}
    for i, item in enumerate(timeline.items):
        if item.body is None or not item.solid:
            continue
        tips.setdefault(item.body, None)
        if i in active:
            tips[item.body] = item.name
    return tips


def active_count(timeline):
    """How many solid steps are before the marker."""
    return len([i for i in _solid_indexes(timeline) if i < timeline.marker])


def _consistent(timeline):
    """True when exactly the solids before the marker are active."""
    for i in _solid_indexes(timeline):
        if (timeline.items[i].state == "done") != (i < timeline.marker):
            return False
    return True


def tips_for_slot(timeline, slot):
    """{body: tip} for the marker dropped after ``slot`` steps (before the first solid
    step: no body has a Tip, the design is empty). None when nothing would change."""
    solids = _solid_indexes(timeline)
    if not solids:
        return None
    count = len([i for i in solids if i < slot])
    if count == active_count(timeline) and _consistent(timeline):
        return None
    return tips_for_count(timeline, count)


def tips_for_item(timeline, index):
    """'Roll History Marker Here': the marker goes right after step ``index``."""
    return tips_for_slot(timeline, index + 1)


def marker_for_slot(timeline, slot):
    """(tips or None, marker_before or None) for the marker dropped after ``slot``
    steps: the Tips for the solid steps before it, and the step right after it when it
    stands before a sketch/plane that follows the last of those. tips is None when the
    Tips stay as they are (only marker_before may change). A design without solid steps
    (mesh bodies only) has no Tips to set: the note alone places the marker there."""
    items = timeline.items
    if 0 < slot < len(items) and _part_pair(items[slot - 1], items[slot]):
        slot += 1  # right after a Hardware part's component step: after the part
    solids = _solid_indexes(timeline)
    if not solids:
        if 0 <= slot < len(timeline.items):
            return None, timeline.items[slot].name
        return None, None
    count = len([i for i in solids if i < slot])
    last = solids[count - 1] if count else -1
    nxt = solids[count] if count < len(solids) else len(timeline.items)
    before = timeline.items[slot].name if last < slot < nxt else None
    tips = tips_for_count(timeline, count)
    if count == active_count(timeline) and _consistent(timeline):
        tips = None
    return tips, before


def tips_for_step(timeline, where):
    """Playback buttons: "start" | "prev" | "next" | "end". None if nowhere to go."""
    solids = _solid_indexes(timeline)
    if not solids:
        return None
    current = active_count(timeline)
    if where == "start":
        count = 0  # Fusion's Move to Beginning: an empty design
    elif where == "end":
        count = len(solids)
    elif where == "prev":
        count = current - 1
    elif where == "next":
        count = current + 1
    else:
        raise ValueError("unknown step %r" % where)  # no-tr
    if count < 0 or count > len(solids):
        return None
    if count == current and _consistent(timeline):
        return None
    return tips_for_count(timeline, count)


def can_roll_forward(timeline):
    return not timeline.at_end


def shown_while_sketching(chain, at):
    """The step whose solid a body shows while a sketch of it is open. Fusion shows the
    design as it is at the sketch's place in the timeline: the end for a new sketch (every
    edit made so far), the steps before it for a sketch edited from the timeline. ``chain``:
    the body's history from its Tip back, [(name, timeline index or None, uses_sketch)];
    ``at``: the sketch's timeline index (None: not in the timeline, only what uses the
    sketch is left out). The newest step that does not use the sketch and comes before
    it; None when no solid exists there yet (the body shows nothing)."""
    for name, index, uses_sketch in chain:
        if uses_sketch:
            continue
        if at is not None and index is not None and index > at:
            continue
        return name
    return None


def place_at_marker(old, new, tip, note, solids):
    """Where a new step goes in its body: Fusion adds it at the history marker.

    ``old``/``new``: the body's step names before and after FreeCAD put a new one in
    (``Body.addObject``: right before the next solid step after the Tip, at the end when
    the body has no Tip); ``tip``: the body's Tip name (None: none); ``note``: the step the
    marker stands right before (``marker_before``), if any; ``solids``: names of solid
    steps. Returns the body's new order, or None when the step already is at the marker
    or was not put in by FreeCAD's default rule (Fission 180 placed it on purpose).

    Two places differ from FreeCAD's rule: with no Tip while the body has solid steps
    (the marker before them all) FreeCAD put the step after every rolled-back step; with
    the marker standing before a sketch or plane, after that sketch."""
    if len(new) != len(old) + 1:
        return None
    added = [n for n in new if n not in old]
    if len(added) != 1:
        return None
    name = added[0]
    at = new.index(name)
    if new[:at] + new[at + 1 :] != list(old):
        return None
    if tip is not None and tip not in old:
        return None  # a Tip FreeCAD does not know: leave it alone
    start = old.index(tip) + 1 if tip is not None else 0
    following = next((i for i in range(start, len(old)) if old[i] in solids), len(old))
    default = following if tip is not None else len(old)
    if at != default:
        return None
    target = None
    if note and note in old and start <= old.index(note) < following:
        target = old.index(note)
    elif tip is None and following < len(old):
        target = following
    if target is None or target >= at:
        return None
    return list(old[:target]) + [name] + list(old[target:])


# -- reordering ----------------------------------------------------------------------
@dataclass(frozen=True)
class MovePlan:
    ok: bool
    reason: str
    order: tuple = ()  # all names in the new row order
    body_orders: dict = field(default_factory=dict)  # body -> names in new body order
    keys: dict = field(default_factory=dict)  # name -> new creation-order key
    marker_count: int = 0  # solid steps before the marker after the move
    marker_at_end: bool = True
    name: str = ""  # the step that moves


def plan_move(timeline, name, slot):
    """Move step ``name`` so that ``slot`` steps of the row are before it (``slot``
    counts positions in the row as it is now, 0..len). Refuses moves that put a step
    before something it uses, like Fusion. Returns a MovePlan."""
    items = list(timeline.items)
    moving = timeline.find(name)
    if moving is None:
        return MovePlan(False, tr("Unknown step."))
    pair = part_pair_of(timeline, name)
    if pair:  # a Hardware part's two steps move as one, like Fusion's one step
        return _plan_pair_move(timeline, pair, slot)
    old = moving.index
    others = [i for i in items if i.name != name]
    # Slot in the list without the moving step.
    target = slot if slot <= old else slot - 1
    target = max(0, min(target, len(others)))
    target = _past_pair(others, target)
    new_items = others[:target] + [moving] + others[target:]
    order = tuple(i.name for i in new_items)
    if order == tuple(i.name for i in items):
        return MovePlan(False, "", order, name=name)
    pos = {n: k for k, n in enumerate(order)}
    titles = {i.name: i.display for i in items}
    for item in new_items:
        for dep in item.deps:
            if dep in pos and pos[dep] > pos[item.name]:
                if item.name == name:
                    reason = tr(
                        "{step} uses {other}, so it cannot come before it.",
                        step=titles[name],
                        other=titles[dep],
                    )
                else:
                    reason = tr(
                        "{step} uses {other}, so {other} cannot move after it.",
                        step=titles[item.name],
                        other=titles[name],
                    )
                return MovePlan(False, reason, order, name=name)
    body_orders = {}
    for item in new_items:
        if item.body is not None:
            body_orders.setdefault(item.body, []).append(item.name)
    body_orders = {b: tuple(v) for b, v in body_orders.items()}
    keys = _keys_for(new_items, name)
    # Keep the marker between the same steps: the moving step is before it when it
    # lands left of where the marker was.
    before_marker = [i for i in items[: timeline.marker] if i.name != name]
    marker_slot = len(before_marker)  # in the list without the moving step
    lands_before = target < marker_slot or (target == marker_slot and timeline.at_end)
    count = len([i for i in before_marker if i.solid])
    if moving.solid and lands_before:
        count += 1
    return MovePlan(
        True,
        "",
        order,
        body_orders,
        keys,
        marker_count=count,
        marker_at_end=timeline.at_end,
        name=name,
    )


def group_members(timeline, gid):
    """The steps of timeline group ``gid``, in row order."""
    return [i for i in timeline.items if gid and i.group == gid]


def marker_in_group(timeline, gid):
    """True when the history marker stands between two steps of group ``gid`` (the group is
    then shown open and cannot be collapsed or dragged as a whole: Fusion rolls the marker
    to before or after a collapsed group, never into it)."""
    members = group_members(timeline, gid)
    if not members:
        return False
    return members[0].index < timeline.marker <= members[-1].index


def plan_group_move(timeline, gid, slot):
    """Move every step of timeline group ``gid`` together so that ``slot`` steps of the row
    (as it is now, 0..len) are before the group; the steps keep their order and their group.
    Refused like a single step's move (a step before something it uses, either way), and
    also when the marker is inside the group or the drop is inside another group. Returns a
    MovePlan (``name``: the group's first step)."""
    items = list(timeline.items)
    block = group_members(timeline, gid)
    if not block:
        return MovePlan(False, tr("Unknown group."))
    title = block[0].group_name or tr("The group")
    start, end = block[0].index, block[-1].index + 1
    if [i.index for i in block] != list(range(start, end)):
        return MovePlan(False, tr("{group} is not one run of steps.", group=title))
    if start < timeline.marker < end:
        return MovePlan(
            False,
            tr("The history marker is inside {group}. Move the marker before or after the group "
            "first, then drag the group.", group=title),
        )
    if start <= slot <= end:
        return MovePlan(False, "", tuple(i.name for i in items), name=block[0].name)
    others = items[:start] + items[end:]
    target = slot if slot <= start else slot - len(block)
    target = max(0, min(target, len(others)))
    target = _past_pair(others, target)
    if 0 < target < len(others):
        left, right = others[target - 1], others[target]
        if left.group and left.group == right.group:
            return MovePlan(
                False,
                tr(
                    "{group} cannot go inside {other} (a group cannot hold another group).",
                    group=title,
                    other=left.group_name or tr("another group"),
                ),
                name=block[0].name,
            )
    return _plan_block(timeline, block, others, target, title)


def part_pair_of(timeline, name):
    """[component step, Hardware step] when ``name`` is either step of a Hardware part (one
    inserted part: Fusion's one step), else []."""
    items = timeline.items
    for i in range(len(items) - 1):
        if _part_pair(items[i], items[i + 1]) and name in (items[i].name, items[i + 1].name):
            return [items[i], items[i + 1]]
    return []


def _past_pair(others, target):
    """A drop between a Hardware part's two steps goes after the part (they stay together)."""
    if 0 < target < len(others) and _part_pair(others[target - 1], others[target]):
        return target + 1
    return target


def _plan_pair_move(timeline, block, slot):
    items = list(timeline.items)
    start, end = block[0].index, block[-1].index + 1
    if start <= slot <= end:
        return MovePlan(False, "", tuple(i.name for i in items), name=block[0].name)
    others = items[:start] + items[end:]
    target = slot if slot <= start else slot - len(block)
    target = _past_pair(others, max(0, min(target, len(others))))
    return _plan_block(timeline, block, others, target, block[0].display)


def _plan_block(timeline, block, others, target, title):
    """The MovePlan for a run of steps (``block``) put at ``target`` of the row without them
    (``others``): refused when a step would come before something it uses."""
    items = list(timeline.items)
    new_items = others[:target] + block + others[target:]
    order = tuple(i.name for i in new_items)
    pos = {n: k for k, n in enumerate(order)}
    titles = {i.name: i.display for i in items}
    inside = {i.name for i in block}
    for item in new_items:
        for dep in item.deps:
            if (
                dep not in pos
                or pos[dep] < pos[item.name]
                or (dep in inside) == (item.name in inside)
            ):
                continue
            if item.name in inside:
                reason = tr(
                    "{step} uses {other}, so {moved} cannot come before it.",
                    step=titles[item.name],
                    other=titles[dep],
                    moved=title,
                )
            else:
                reason = tr(
                    "{step} uses {other}, so {moved} cannot move after it.",
                    step=titles[item.name],
                    other=titles[dep],
                    moved=title,
                )
            return MovePlan(False, reason, order, name=block[0].name)
    body_orders = {}
    for item in new_items:
        if item.body is not None:
            body_orders.setdefault(item.body, []).append(item.name)
    body_orders = {b: tuple(v) for b, v in body_orders.items()}
    keys = _block_keys(new_items, [i.name for i in block])
    before_marker = [i for i in items[: timeline.marker] if i.name not in inside]
    marker_slot = len(before_marker)
    lands_before = target < marker_slot or (target == marker_slot and timeline.at_end)
    count = len([i for i in before_marker if i.solid])
    if lands_before:
        count += len([i for i in block if i.solid])
    return MovePlan(
        True,
        "",
        order,
        body_orders,
        keys,
        marker_count=count,
        marker_at_end=timeline.at_end,
        name=block[0].name,
    )


def _block_keys(new_items, names):
    """Creation-order keys for a run of steps that moved together (``names``, in order):
    new keys for them alone, evenly between the steps before and after them, when that
    gives ``new_items``' order; otherwise _keys_for's general answer."""
    wanted = [i.name for i in new_items]
    rows = [{"name": i.name, "body": i.body, "key": i.key} for i in new_items]
    if [r["name"] for r in merge(rows)] == wanted:
        return {}
    at = wanted.index(names[0])
    lo = max([i.key for i in new_items[:at]], default=None)
    hi = min([i.key for i in new_items[at + len(names) :]], default=None)
    if lo is None and hi is not None:
        lo = 0.0
    if hi is None and lo is not None:
        hi = lo + 1.0
    if lo is not None and hi is not None and lo < hi:
        step = (hi - lo) / (len(names) + 1)
        keys = {n: lo + step * (k + 1) for k, n in enumerate(names)}
        trial = [dict(r, key=keys[r["name"]]) if r["name"] in keys else r for r in rows]
        if all(v > 0 for v in keys.values()) and [r["name"] for r in merge(trial)] == wanted:
            return keys
    return _keys_for(new_items)


def _keys_for(new_items, moved=None):
    """Creation-order keys that make merge() give exactly ``new_items``' order (only
    needed when steps of different bodies change places). Prefer a new key for the
    moved step alone; otherwise make keys grow along the row, changing only the steps
    that are out of order."""
    wanted = [i.name for i in new_items]
    rows = [{"name": i.name, "body": i.body, "key": i.key} for i in new_items]
    if [r["name"] for r in merge(rows)] == wanted:
        return {}
    if moved in wanted:
        k = wanted.index(moved)
        lo = max([i.key for i in new_items[:k]], default=None)
        hi = min([i.key for i in new_items[k + 1 :]], default=None)
        if lo is None and hi is not None:
            key = hi / 2.0
        elif hi is None and lo is not None:
            key = lo + 0.5
        elif lo is not None and lo < hi:
            key = (lo + hi) / 2.0
        else:
            key = None
        if key is not None and key > 0:
            trial = [dict(r, key=key) if r["name"] == moved else r for r in rows]
            if [r["name"] for r in merge(trial)] == wanted:
                return {moved: key}
    keys = [i.key for i in new_items]
    changed = {}
    prev = None
    for k, item in enumerate(new_items):
        if prev is None or keys[k] > prev:
            prev = keys[k]
            continue
        # next step that keeps its key and is above prev
        nxt = None
        for j in range(k + 1, len(new_items)):
            if keys[j] > prev:
                nxt = (j, keys[j])
                break
        if nxt is None:
            value = prev + 0.5
        else:
            value = prev + (nxt[1] - prev) / (nxt[0] - k + 1)
        keys[k] = value
        changed[item.name] = value
        prev = value
    return changed


@dataclass(frozen=True)
class _Row:
    name: str
    body: object
    key: float


def keys_to_go_before(rows, name, before):
    """Creation-order keys that put step ``name`` right before step ``before`` in merge()'s
    row, everything else in the same order (``rows``: build()'s input dicts, with name, body
    and key). {} when it is before it already or either is unknown. Used when a step is added
    while the history marker stands right before a step outside the bodies: by its creation
    order the new step would come after that step (Fusion adds it at the marker)."""
    merged = merge(rows)
    names = [r["name"] for r in merged]
    if name not in names or before not in names or names.index(name) < names.index(before):
        return {}
    others = [r for r in merged if r["name"] != name]
    at = [r["name"] for r in others].index(before)
    wanted = others[:at] + [merged[names.index(name)]] + others[at:]
    items = [_Row(r["name"], r.get("body"), float(r.get("key", 0))) for r in wanted]
    return _keys_for(items, name)


def rebased(old_timeline, plan):
    """Solid steps whose previous solid in their body changes with the move: their
    edges/faces must still exist on the new base."""

    def previous(order_names, body_of):
        result = {}
        last = {}
        for n in order_names:
            item = body_of.get(n)
            if item is None or not item.solid:
                continue
            result[n] = last.get(item.body)
            last[item.body] = n
        return result

    by_name = {i.name: i for i in old_timeline.items}
    before = previous(old_timeline.names(), by_name)
    after = previous(plan.order, by_name)
    return {n: after[n] for n in after if after[n] != before.get(n)}


# The geometry kernel's (OpenCASCADE's) own failure messages, which FreeCAD passes on as a
# step's reason: a person who sees "BRep_API: command not done" in the timeline's tool tip or
# in Compute All's list learns nothing. Matched in lower case.
KERNEL_FAILURES = (
    "command not done",  # no-tr
    "stdfail_notdone",
    "brepalgoapi",
    "brepfilletapi",
    "standard_constructionerror",
    "standard_failure",
    "standard_domainerror",
    "standard_nullobject",
    "gp_vectorwithnullmagnitude",
    "occ error",  # no-tr
)


def kernel_reason(text, type_id="", label=""):
    """A plain sentence for a step the geometry kernel refused (one of KERNEL_FAILURES in
    FreeCAD's reason), or None when the reason is not one of those. For a fillet or a chamfer
    the usual cause is a size too big for its edges."""
    low = (text or "").lower()
    if not any(failure in low for failure in KERNEL_FAILURES):
        return None
    what = "%s %s" % (type_id or "", label or "")
    if re.search(r"fillet|chamfer|blend|round", what, re.IGNORECASE):
        if re.search(r"chamfer", what, re.IGNORECASE):
            return tr(
                "The geometry kernel could not cut a chamfer on these edges at this size: it is usually "
                "too big for one of the edges or faces next to them. Edit it: try a smaller size "
                "or fewer edges."
            )
        return tr(
            "The geometry kernel could not round these edges at this size: it is usually "
            "too big for one of the edges or faces next to them. Edit it: try a smaller size "
            "or fewer edges."
        )
    return tjoin(" ", [
        tr("The geometry kernel could not build this step with these values."),
        what_to_try(what) or tr("Edit it and change a size, or check the sketch or faces it uses."),
    ])  # fmt: skip


# What to do about a step that failed without a reason of its own, by its kind (the words of its
# FreeCAD type and its name): the usual cause, then the way out.
TRY = (
    (r"fillet|chamfer|blend|round", tr("It is usually too big for one of the edges or faces next to them. Edit it: try "
     "a smaller size or fewer edges.")),
    (r"thickness|shell", tr("The wall is usually too thick for a round or a narrow place of the body. Edit it: try a "
     "thinner wall, or put the rounds after the shell.")),
    (r"draft", tr("The angle is usually too steep: the faces meet before the end of the part. Edit it: try a smaller "
     "angle or fewer faces.")),
    (r"hole", tr("Edit it: try a smaller diameter or depth, or click its place again.")),
    (r"thread", tr("Edit it: try another size, or Modeled off, which only draws the thread.")),
    (r"loft", tr("Edit it: check the order of the profiles, or give both ends the same number of corners.")),
    (r"pipe|sweep", tr("The path usually bends more tightly than the profile is wide. Edit it: try a smaller profile or "
     "a wider bend in the path.")),
    (r"helix|coil", tr("The turns usually run into each other. Edit it: try a thinner section or a larger pitch.")),
    (r"revol|groove", tr("Edit it: check that the profile lies on one side of the axis.")),
    (r"pattern|mirror", tr("Edit it: try fewer copies or another distance, or Compute Option: Identical.")),
    (r"boolean|combine", tr("Faces that lie almost on each other are the usual cause. Move one of the bodies by a "
     "tenth of a millimetre.")),
    (r"split", tr("Edit it: check that the cutting plane or face goes all the way through the body.")),
    (r"pad|pocket|extrude", tr("Edit it: check the distance and the taper angle, and that the sketch's lines do not cross.")),
)  # fmt: skip


def what_to_try(kind):
    """What to do about a failed step whose kind these words say, or ""."""
    for words, said in TRY:
        if re.search(words, kind, re.IGNORECASE):
            return said
    return ""
