# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MESH tab's steps in the design (no Qt): Repair (and Make Closed Mesh), Remesh, Reduce,
Smooth, Plane Cut, Separate, Combine, Reverse Normal, Shell, Erase and Fill, Delete Faces,
Generate Face Groups and Tessellate, each one timeline step, plus Create Mesh Section Sketch.
Spec and sources: docs/fission180/parity/mesh.md.

How a mesh body keeps its history (Fusion keeps one body and lists its features in the
timeline): every step is a Mesh::FeaturePython that reads the body as the step before left it
(its Source) and holds the body as it is after. The newest step is the body: it is the one
shown and listed in the browser's Bodies folder; the steps before it are used up
(bodies.CONSUMERS: hidden and out of the browser, like Combine's tool bodies). Every step of
a body carries the body's name as its Label (the browser, Export and the dialogs show
Labels); the timeline shows the step's own name (Fission180StepLabel; empty: "Repair 2"). The
bodies a step makes beside its own (Separate's pieces, Split Body's halves) are MeshPiece
objects that read their part from that step; the step itself is then used up by them.

Everything runs on FreeCAD's Mesh module (C++) where it has the tool (holes, normals,
non-manifolds, decimation, smoothing, plane trimming, set operations, offsets) and on
mesh_core (pure Python) where it has not.
"""

import math

from . import change_log, log, memory_back, warn
from . import mesh_core as core
from . import mesh_edit_core as edit_core
from .mesh_core import MeshError
from .i18n import known_text, tjoin, tr, trn


class _Lazy:
    def __init__(self, name):
        self._name = name

    def __getattr__(self, attr):
        import importlib

        module = importlib.import_module("." + self._name, __package__)
        return getattr(module, attr)


bodies = _Lazy("bodies")
insert = _Lazy("insert")
lattice = _Lazy("lattice")

STEP_TYPE = "Mesh::FeaturePython"
MESH_TYPES = ("Mesh::Feature", "Mesh::FeaturePython")
PROXY = "fission180.mesh.MeshStep"  # saved in files: keep the class name and module

# Fission180Type -> (object name, Fusion's name of the step)
KINDS = {
    "MeshRepair": ("Repair", tr("Repair")),
    "MeshRemesh": ("Remesh", tr("Remesh")),
    "MeshReduce": ("Reduce", tr("Reduce")),
    "MeshSmooth": ("Smooth", tr("Smooth")),
    "MeshScale": ("MeshScale", tr("Scale")),
    "MeshMove": ("MeshMove", tr("Move")),
    "MeshPlaneCut": ("PlaneCut", tr("Plane Cut")),
    "MeshSeparate": ("Separate", tr("Separate")),
    "MeshCombine": ("MeshCombine", tr("Combine")),
    "MeshReverseNormal": ("ReverseNormal", tr("Reverse Normal")),
    "MeshShell": ("MeshShell", tr("Shell")),
    "MeshEraseFill": ("EraseFill", tr("Erase And Fill")),
    "MeshDeleteFaces": ("DeleteFaces", tr("Delete Faces")),
    "MeshFaceGroups": ("FaceGroups", tr("Generate Face Groups")),
    "MeshDirectEdit": ("MeshBaseFeature", tr("Mesh Base Feature")),
    "MeshCreateFaceGroup": ("CreateFaceGroup", tr("Create Face Group")),
    "MeshCombineFaceGroups": ("CombineFaceGroups", tr("Combine Face Groups")),
    tr("Tessellate"): ("Tessellate", tr("Tessellate")),
    "Lattice": ("VolumetricLattice", tr("Volumetric Lattice")),  # lattice.py
}
PIECE = "MeshPiece"  # a body made beside a step's own (not a timeline step)
STEP_LABEL = "Fission180StepLabel"  # no-tr
WARNING = "Fission180Warning"
HOLD = set()  # "doc/name" of steps whose dialog has Preview off: they pass their body through
# "doc/name" of a Direct Edit step -> the edit its dialog previews (a move being dragged):
# shown on the body, not kept until the dialog commits it
PENDING = {}
ROLLED_BACK = "Fission180RolledBack"  # set by timeline_ops.follow_mesh_steps


def _key(obj):
    return "%s/%s" % (obj.Document.Name, obj.Name)


# ----------------------------------------------------------------------------- finding meshes
def is_mesh(obj):
    try:
        return obj is not None and obj.TypeId in MESH_TYPES
    except Exception:
        return False


def kind(obj):
    try:
        return getattr(obj, "Fission180Type", "") or ""
    except Exception:
        return ""


def is_step(obj):
    return kind(obj) in KINDS


def is_piece(obj):
    return kind(obj) == PIECE


def step_of(obj):
    """The step a body comes from: a piece's step, else the object itself."""
    if is_piece(obj):
        return getattr(obj, "Source", None)
    return obj


def rolled_back(obj):
    """True for a mesh step (or piece) the history marker stands before: at the marker it
    does not exist yet (timeline_ops.follow_mesh_steps)."""
    try:
        return bool(getattr(obj, ROLLED_BACK, False))
    except Exception:
        return False


def empty_piece(obj):
    """No body now, until its step makes it again: a suppressed step's own (what it was made of is
    the body then; a suppressed lattice was listed and exported beside its solid), or a piece its
    step does not make (it is suppressed or cannot be done, or the body has fewer shells)."""
    try:
        if is_mesh(obj) and bodies.is_suppressed(obj):
            return True
        return is_piece(obj) and obj.Mesh.CountFacets == 0
    except Exception:
        return False


def mesh_bodies(doc, include_hidden=True):
    """The mesh bodies of the design as the browser lists them: every mesh object no later
    step uses up (shown or not) and that exists at the history marker."""
    if doc is None:
        return []
    meshes = change_log.listed(doc, "meshes", lambda: [obj for obj in doc.Objects if is_mesh(obj)])
    if not meshes:
        return []
    used = bodies.consumed(doc)
    ends = [obj for obj in meshes if obj.Name not in used
            and not rolled_back(obj) and not empty_piece(obj)]
    if any(kind(obj) == LINKED_COPY for obj in ends):
        ends = _with_original(ends)
    return [obj for obj in ends if include_hidden or bodies.is_shown(obj)]


LINKED_COPY = "MeshInstanceCopy"  # a mesh body in a linked copy of its component (mesh_copies.py)


def _with_original(ends):
    """Without the linked copies whose original is no body now (a later step or the history marker took
    its place, until mesh_copies.sync has followed). One whose original was deleted stays."""
    names = {obj.Name for obj in ends}
    while True:
        gone = {o.Name for o in ends if o.Name in names and kind(o) == LINKED_COPY
                and o.Source is not None and o.Source.Name not in names}
        if not gone:
            return [o for o in ends if o.Name in names]
        names -= gone


def container_placement(obj):
    """Where the component a mesh body is in stands in the design (the identity: none)."""
    import FreeCAD as App

    try:
        parent = obj.getParentGeoFeatureGroup()
        if parent is not None:
            return parent.getGlobalPlacement()
    except Exception:
        pass
    return App.Placement()


def global_placement(obj):
    """Where a mesh body stands in the design: its own placement in its component's."""
    return container_placement(obj).multiply(obj.Placement)


def global_mesh(obj):
    """A copy of a mesh body's triangles where they are in the design (its placement and its
    component's built in), with no placement of its own."""
    mesh = insert.kernel_copy(obj)
    placement = global_placement(obj)
    if not placement.isIdentity():
        mesh.transform(placement.toMatrix())
    return mesh


def size_of(mesh):
    box = mesh.BoundBox
    return max(box.XLength, box.YLength, box.ZLength)


def topology(mesh):
    """(points as tuples, facets as tuples) of a FreeCAD mesh."""
    if mesh.CountFacets > FAST_READ:
        points, facets = _arrays(mesh)
        return list(map(tuple, points.tolist())), list(map(tuple, facets.tolist()))
    points, facets = mesh.Topology
    return [(p.x, p.y, p.z) for p in points], [tuple(f) for f in facets]


def signed_volume(mesh):
    """The volume the faces enclose, negative when they point inward. (FreeCAD's
    Mesh.Volume is always positive: it cannot tell an inside-out body.)"""
    return volume_and_area(mesh)[0]


def volume(mesh):
    """The volume a mesh encloses (positive), right wherever it stands: FreeCAD's
    Mesh.Volume adds up tetrahedra from the origin in single precision, so far away it is off
    (a 4,165 mm3 sphere 3 m from the origin read 4,778)."""
    return abs(volume_and_area(mesh)[0])


def area(mesh):
    """The area of a mesh's faces, in double precision about its middle (see volume)."""
    return volume_and_area(mesh)[1]


def volume_and_area(mesh):
    """(signed volume, area) of a FreeCAD mesh, in double precision about the middle of its
    box (numpy)."""
    import numpy as np

    if mesh is None or mesh.CountFacets == 0:
        return 0.0, 0.0
    # (a stand-in that only knows its numbers; asked of the type, as asking the mesh itself
    # builds the whole Topology, a second for a million faces)
    if not hasattr(type(mesh), "Topology") and not hasattr(mesh, "Topology"):
        return float(mesh.Volume), float(getattr(mesh, "Area", 0.0))
    return _volume_and_area(*_arrays(mesh))


def _volume_and_area(p, f):
    import numpy as np

    p = p - 0.5 * (p.min(axis=0) + p.max(axis=0))
    a, b, c = p[f[:, 0]], p[f[:, 1]], p[f[:, 2]]
    cross = np.cross(b - a, c - a)
    signed = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)
    return signed, float(0.5 * np.linalg.norm(cross, axis=1).sum())


def from_topology(points, facets):
    """A FreeCAD mesh of points and facets (lists, or numpy arrays)."""
    import FreeCAD as App
    import Mesh

    if not len(facets):
        return Mesh.Mesh()
    if len(facets) > FAST_READ:
        found = _mesh_by_file(points, facets)
        if found is not None:
            return found
    if hasattr(points, "tolist"):
        points = points.tolist()
    if hasattr(facets, "tolist"):
        facets = facets.tolist()
    return Mesh.Mesh(([App.Vector(*p) for p in points], [tuple(f) for f in facets]))


# ----------------------------------------------------------------------------- analysis
def analyze(mesh, self_intersections=False):
    """What Repair's analysis counts: holes, flipped faces, edges with more than two faces,
    separate shells, doubled and empty faces, and whether the mesh is closed."""
    info = {"facets": mesh.CountFacets, "points": mesh.CountPoints}
    if mesh.CountFacets == 0:
        info.update(closed=False, holes=0, shells=0)
        return info
    if mesh.CountFacets > core.BIG_MESH:
        return _analyze_big(mesh, info)
    points, facets = topology(mesh)
    open_edges, non_manifold = core.open_and_non_manifold_edges(facets)  # one pass
    info["holes"] = len(core.boundary_loops(facets, open_edges))
    info["open_edges"] = len(open_edges)
    info["non_manifold"] = len(non_manifold)
    try:
        info["flipped"] = int(mesh.countNonUniformOrientedFacets())
    except Exception:
        info["flipped"] = 0
    info["shells"] = int(mesh.countComponents())
    before = len(facets)
    info["duplicated"] = before - len(core.drop_degenerate([f for f in facets if len(set(f)) == 3]))
    info["degenerate"] = sum(1 for f in facets if core.facet_area(points, f) <= 1e-12)
    if self_intersections:
        try:
            info["self_intersections"] = len(mesh.getSelfIntersections())
        except Exception:
            info["self_intersections"] = 0
    info["closed"] = (
        info["holes"] == 0
        and info["open_edges"] == 0
        and info["non_manifold"] == 0
        and info["flipped"] == 0
    )
    info["volume"] = core.signed_volume(points, facets) if info["closed"] else None
    # closed but the faces point in: a slicer may print it as a hole
    _inside_out(mesh, info)
    return info


def _inside_out(mesh, info):
    """The analysis' "flat" (closed, but the faces lie on each other and enclose nothing),
    "inside_out": the closed body faces in, and "inside_out_parts": how many
    of its separate parts do when others do not."""
    size = size_of(mesh)
    info["flat"] = bool(info["closed"] and abs(info["volume"]) <= 1e-9 * size**3)
    info["inside_out"] = bool(info["closed"] and not info["flat"] and info["volume"] < 0)
    if info["closed"] and info["shells"] > 1:
        parts = list(mesh.getSeparateComponents())
        turn = len(_inside_out_parts(parts))
        info["flat"] = info["flat"] and all(volume(p) <= 1e-9 * size**3 for p in parts)
        info["inside_out"] = turn == len(parts)
        info["inside_out_parts"] = 0 if info["inside_out"] else turn
        if not turn:  # (the shells of the empty spaces inside it are no parts of their own)
            info["hollows"] = sum(1 for p in parts if signed_volume(p) < 0)


def _analyze_big(mesh, info):
    """The same analysis from FreeCAD's own checks and numpy, for a big mesh (the full one
    takes about 11 s for a million faces, this one 2 s): holes counted from the boundary wires,
    edges with more than two faces only found (True)."""
    import numpy as np

    solid = is_closed(mesh)
    holes = 0
    if not solid:
        try:
            import MeshPart

            holes = len(MeshPart.wireFromMesh(mesh))
        except Exception:
            holes = 1
    info["holes"] = holes
    info["open_edges"] = 0 if solid else max(1, holes)
    info["non_manifold"] = True if mesh.hasNonManifolds() else 0
    try:
        info["flipped"] = int(mesh.countNonUniformOrientedFacets())
    except Exception:
        info["flipped"] = 0
    info["shells"] = int(mesh.countComponents())
    points, facets = _arrays(mesh)
    empty = np.count_nonzero(
        (facets[:, 0] == facets[:, 1])
        | (facets[:, 1] == facets[:, 2])
        | (facets[:, 0] == facets[:, 2])
    )
    info["duplicated"] = int(len(facets) - empty - len(core._good_facets(facets)))
    a, b, c = (points[facets[:, k]] for k in range(3))
    twice = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    info["degenerate"] = int(np.count_nonzero(0.5 * twice <= 1e-12))
    info["closed"] = solid and not info["non_manifold"] and info["flipped"] == 0
    info["volume"] = _volume_and_area(points, facets)[0] if info["closed"] else None
    _inside_out(mesh, info)
    return info


def size_text(box):
    """"20 x 10 x 5 mm" of a bounding box, in the design's units."""
    sides = (box.XLength, box.YLength, box.ZLength)
    try:
        from . import design_units

        return " x ".join(design_units.length_text(side) for side in sides)
    except Exception:
        return "%.4g x %.4g x %.4g mm" % sides


BEING_CHECKED = "; " + tr("looking for problems...")


def analysis(obj, then=None):
    """analyze() of a mesh body. A big one is looked at beside the window (_Check): None until
    that is done, `then` is called after it. (For a million faces it held the window 2 s each
    time a dialog opened or its preview changed.)"""
    if obj.Mesh.CountFacets < NOTE_BIG:
        return analyze(obj.Mesh)
    found = checked(obj, then, details=True)
    if found is None:
        return None
    from . import mesh_fast_core as fast

    return fast.analysis(found)


def describe_body(obj, then=None):
    """One line for a dialog: faces, size, closed or what is wrong (see analysis)."""
    mesh = obj.Mesh  # (its size does not change when its component is only moved)
    if not container_placement(obj).Rotation.isIdentity():
        mesh = global_mesh(obj)
    box = mesh.BoundBox
    info = analysis(obj, then)
    text = trn("{n} face, {size}", "{n} faces, {size}", mesh.CountFacets, size=size_text(box))
    return text + health_words(info)


def health_words(info):
    """What stands behind a body's numbers: ", closed", or "; " and what is wrong with it (`info`: analysis())."""
    if info is None:
        return BEING_CHECKED
    problems = core.analysis_lines(info)
    if problems:
        return "; " + tjoin(", ", problems)
    if info.get("closed"):
        return ", " + tr("closed", about="state: a mesh without holes")
    return "; " + tr("not closed", about="state: a mesh with holes")


_HEALTH = {}
_HEALTH_WATCH = []  # the document observer that forgets a note when its mesh changes


class _HealthWatch:
    """Forgets browser_note's answer for a mesh body whose Mesh changes (an edit, undo,
    redo), is deleted or made again under its name, and for every body of a document that
    closes (a new one can reuse its name), undoes, redoes or is made. The note no longer
    needs the mesh's area added up on every browser read to tell a changed mesh."""

    slotChangedObjectProperties = ("Mesh", "FaceGroups")

    def slotChangedObject(self, obj, prop):
        try:
            if prop == "Mesh":
                _forget_note(obj.Document.Name, obj.Name)
            elif prop == "FaceGroups":
                _COUNTER[0] += 1
                _CHANGES[(obj.Document.Name, obj.Name, prop)] = _COUNTER[0]
        except Exception:
            pass

    def slotCreatedObject(self, obj):
        try:
            _forget_note(obj.Document.Name, obj.Name)
        except Exception:
            pass

    def slotDeletedObject(self, obj):
        try:
            _forget_note(obj.Document.Name, obj.Name)
        except Exception:
            pass

    def _forget_document(self, doc):
        try:
            name = doc.Name
            for key in [k for k in _HEALTH if k[0] == name]:
                _HEALTH.pop(key, None)
            _COUNTER[0] += 1
            _CHANGES[name] = _COUNTER[0]
        except Exception:
            _HEALTH.clear()
            _CHANGES.clear()

    def slotCreatedDocument(self, doc):
        self._forget_document(doc)

    def slotDeletedDocument(self, doc):
        self._forget_document(doc)
        memory_back.design_closed()

    def slotUndoDocument(self, doc):
        self._forget_document(doc)

    def slotRedoDocument(self, doc):
        self._forget_document(doc)

    def slotAbortTransaction(self, doc):
        self._forget_document(doc)


# (document, object) -> a number that is new each time that object's mesh changes, and document
# -> one that is new when it undoes, redoes, opens or closes (MeshStep.execute, _same_as_done)
_CHANGES = {}
_COUNTER = [0]


def _forget_note(doc_name, name):
    _HEALTH.pop((doc_name, name), None)
    _COUNTER[0] += 1
    _CHANGES[(doc_name, name)] = _COUNTER[0]


def _mesh_state(obj):
    """What tells one state of an object's mesh from another in this session, or None."""
    if not _health_watched():
        return None
    doc = obj.Document.Name
    return _CHANGES.get(doc, 0), _CHANGES.get((doc, obj.Name), 0)


def mesh_stamp(obj):
    """The same: also without the observer, from the mesh's numbers."""
    state = _mesh_state(obj)
    if state is None:
        mesh = obj.Mesh
        state = (mesh.CountFacets, mesh.CountPoints, round(mesh.Area, 9), mesh.BoundBox.ZMax)
    return state


def groups_stamp(obj):
    """What tells one state of an object's face groups from another."""
    if not _health_watched():
        return hash(tuple(getattr(obj, "FaceGroups", []) or []))
    doc = obj.Document.Name
    return _CHANGES.get(doc, 0), _CHANGES.get((doc, obj.Name, "FaceGroups"), 0)


def _health_watched():
    """True once the observer above is installed (then the area is not needed)."""
    if not _HEALTH_WATCH:
        try:
            import FreeCAD as App

            watch = _HealthWatch()
            App.addDocumentObserver(watch)
            _HEALTH_WATCH.append(watch)
        except Exception:
            return False
    return True


def browser_note(obj):
    """("warning", text) for a mesh body the browser should flag (Fusion puts a warning
    beside a mesh body that is not closed: its tip lists the problems, Repair fixes them),
    or None. Cached until the body's mesh changes (_HealthWatch): the browser refreshes
    often."""
    if not is_mesh(obj):
        return None
    failed = problem(obj)
    if failed:
        return ("warning", failed)
    try:
        mesh = obj.Mesh
        if mesh.CountFacets == 0:
            return None
        key = (obj.Document.Name, obj.Name)
        stamp = (mesh.CountFacets, mesh.CountPoints)
        if not _health_watched():
            stamp += (round(mesh.Area, 6),)  # (no observer: the area tells a changed mesh)
        cached = _HEALTH.get(key)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        if mesh.CountFacets >= NOTE_BIG:
            return _big_note(obj, key, stamp)
        note = None
        solid = is_closed(mesh)
        if not solid or mesh.hasNonManifolds() or mesh.countNonUniformOrientedFacets():
            import MeshPart

            parts = []
            holes = len(MeshPart.wireFromMesh(mesh))
            if holes:
                parts.append(trn("{n} hole", "{n} holes", holes))
            flipped = mesh.countNonUniformOrientedFacets()
            if flipped:
                parts.append(trn("{n} flipped face", "{n} flipped faces", flipped))
            if mesh.hasNonManifolds():
                parts.append(tr("edges with more than two faces"))
            note = (
                "warning",
                tr("Not closed ({problems}): right-click > Repair, or MESH > Repair.",
                   problems=tjoin(", ", parts or [tr("open edges")])),
            )
        elif signed_volume(mesh) < 0:
            note = (
                "warning",
                tr("Inside out (all the faces point inward): MESH > Reverse Normal, or Repair."),
            )
        elif mesh.countComponents() > 1:
            turned = len(_inside_out_parts(list(mesh.getSeparateComponents())))
            if turned:
                note = (
                    "warning",
                    trn("{n} of its separate parts is inside out (the faces point inward): "
                    "MESH > Repair.", "{n} of its separate parts are inside out (the faces point inward): "
                    "MESH > Repair.", turned),
                )
        if len(_HEALTH) > 500:
            _HEALTH.clear()
        _HEALTH[key] = (stamp, note)
        return note
    except Exception:
        return None


NOTE_BIG = 50000  # triangles: FreeCAD's checks took 5 s for a million, before the first picture
_CHECKING = {}  # (document, object) -> the running background check


class _Check:
    """What is wrong with one big mesh, worked out in a thread from copies of its numbers
    (mesh_fast_core.check); the browser and the dialogs show it when it is there."""

    def __init__(self, key, stamp, state, points, faces, details=False):
        import threading

        self.key, self.stamp, self.state = key, stamp, state
        self.points, self.faces, self.details = points, faces, details
        self.then = []  # called when the answer is there
        self.found = self.error = None
        self.thread = threading.Thread(target=self.run, name="Fission180MeshCheck", daemon=True)

    def run(self):
        try:
            from . import mesh_fast_core as fast

            self.found = fast.check(self.points, self.faces)
            if self.details:
                fast.look_closer(self.found, self.points, self.faces)
        except Exception as exc:
            self.error = exc
        self.points = self.faces = None


def _big_note(obj, key, stamp, details=False):
    """The note of a mesh of NOTE_BIG triangles or more: None until its check is done (with
    a window; without one the check runs at once)."""
    import FreeCAD as App

    from . import mesh_fast

    state = _mesh_state(obj)
    if key in _CHECKING:
        return None  # (if it is of the mesh before, checks_done has the browser ask again)
    numbers = mesh_fast.arrays(obj)
    if numbers is None:
        _HEALTH[key] = (stamp, None)
        return None
    check = _Check(key, stamp, state, *numbers, details)
    if not App.GuiUp:
        check.run()
        return _keep_note(check)
    _CHECKING[key] = check
    check.thread.start()
    _look_for_checks()
    return None


def _keep_note(check):
    if check.error is not None:
        log("mesh: %s could not be checked (%s)" % (check.key[1], check.error))
    from . import mesh_fast_core as fast

    text = fast.note(check.found) if check.found else None
    note = ("warning", text) if text else None
    if len(_HEALTH) > 500:
        _HEALTH.clear()
    _HEALTH[check.key] = (check.stamp, note, check.found)
    return note


def checked(obj, then=None, details=False):
    """mesh_fast_core.check's answer for a big mesh body, or None while it is being worked out
    (`then` is called when it is there). `details`: with what a dialog says and the browser does
    not (look_closer). FreeCAD's own check took 16 s for 4 million triangles, with the window
    frozen."""
    browser_note(obj)
    key = (obj.Document.Name, obj.Name)

    def answer():
        known = _HEALTH.get(key)
        if known is not None and len(known) > 2 and (not details or "degenerate" in known[2]):
            return known[2]
        return None

    if answer() is None and key not in _CHECKING:
        _big_note(obj, key, (obj.Mesh.CountFacets, obj.Mesh.CountPoints), details)
    if answer() is not None:
        return answer()
    if then is not None and key in _CHECKING and then not in _CHECKING[key].then:
        _CHECKING[key].then.append(then)
    return None


def checking(obj):
    return (obj.Document.Name, obj.Name) in _CHECKING


def watertight(obj, then=None):
    """Whether a big mesh body has no open edges: True, False, or None (see checked)."""
    found = checked(obj, then)
    return None if found is None else not found["open_edges"]


def _look_for_checks():
    from .compat import QtCore

    QtCore.QTimer.singleShot(100, checks_done)


def checks_done():
    """Takes in the background checks that are finished; the browser then reads the design
    again. True when none is left running."""
    try:
        import FreeCAD as App

        from . import doc_epoch

        for key, check in list(_CHECKING.items()):
            if check.thread.is_alive():
                continue
            _CHECKING.pop(key, None)
            doc = App.getDocument(key[0]) if key[0] in App.listDocuments() else None
            obj = doc.getObject(key[1]) if doc is not None else None
            if obj is not None:
                if _mesh_state(obj) == check.state:
                    _keep_note(check)
                doc_epoch.bump()
                for call in check.then:
                    call()
        if _CHECKING:
            _look_for_checks()
        else:
            memory_back.soon()
    except Exception as exc:
        log("mesh: %s" % exc)
    return not _CHECKING


# ----------------------------------------------------------------------------- the operations
def _orient_outward(mesh):
    """Turns the faces of a closed mesh outward, each of its parts by itself (one part of two
    could stay inside out); a hollow's inside wall keeps facing in."""
    try:
        mesh.harmonizeNormals()
    except Exception:
        pass
    try:
        if is_closed(mesh):
            _turn_outward(mesh)
    except Exception as exc:
        log("mesh: the faces could not be turned outward (%s)" % exc)


def _turn_outward(mesh):
    """_orient_outward of a closed mesh whose faces agree. True when it turned any."""
    import Mesh

    if mesh.countComponents() < 2:
        if signed_volume(mesh) >= 0:
            return False
        mesh.flipNormals()
        return True
    parts = list(mesh.getSeparateComponents())
    turn = _inside_out_parts(parts)
    if not turn:
        return False
    if len(turn) == len(parts):
        mesh.flipNormals()
        return True
    merged = Mesh.Mesh()
    for i, part in enumerate(parts):
        if i in turn:
            part.flipNormals()
        merged.addMesh(part)
    mesh.clear()
    mesh.addMesh(merged)
    return True


def _inside_out_parts(parts):
    """The parts to turn over so a closed mesh faces out: each outermost part that faces in,
    with everything inside it (an inside-out hollow body turns as a whole)."""
    volumes = [signed_volume(p) for p in parts]
    if all(v >= 0 for v in volumes):
        return set()
    around = _containers(parts, volumes)
    turn = set()
    for i, outside in enumerate(around):
        outermost = i if not outside else max(outside, key=lambda j: abs(volumes[j]))
        if volumes[outermost] < 0:
            turn.add(i)
    return turn


def _containers(parts, volumes=None):
    """For each part the indices of the closed parts it lies inside of."""
    volumes = volumes or [signed_volume(p) for p in parts]
    boxes = [p.BoundBox for p in parts]
    # (a box can only lie in one at least as big: the parts by their box's diagonal)
    order = sorted(range(len(parts)), key=lambda i: -boxes[i].DiagonalLength)
    found = [[] for _ in parts]
    for n, i in enumerate(order):
        box, probe = boxes[i], None
        for j in order[:n]:
            other = boxes[j]
            if (
                other.XMin > box.XMin or other.XMax < box.XMax
                or other.YMin > box.YMin or other.YMax < box.YMax
                or other.ZMin > box.ZMin or other.ZMax < box.ZMax
                or abs(volumes[j]) < abs(volumes[i])
                or not is_closed(parts[j])
            ):
                continue
            if probe is None:
                probe = tuple(parts[i].Points[0].Vector)
            if _inside(parts[j], probe):
                found[i].append(j)
    return found


def outward(mesh):
    """The closed mesh with every part facing out: itself, or a turned copy."""
    if mesh.countComponents() < 2 and signed_volume(mesh) >= 0:
        return mesh
    copy = mesh.copy()
    try:
        return copy if _turn_outward(copy) else mesh
    except Exception as exc:
        log("mesh: the faces could not be turned outward (%s)" % exc)
        return mesh


def _apart(mesh):
    """The separate pieces of a mesh, each with the hollows inside it (a shelled box, a lattice): a
    hollow by itself would be a body that is inside out. An open mesh: shell by shell."""
    parts = list(mesh.getSeparateComponents())
    if len(parts) < 2 or not is_closed(mesh) or _inside_out_parts(parts):
        return parts
    if all(signed_volume(p) >= 0 for p in parts):
        return parts
    pieces = []
    for outside, hollows in lumps(mesh):
        for hollow in hollows:
            outside.addMesh(hollow)
        pieces.append(outside)
    return pieces


def lumps(mesh):
    """The separate parts of a closed mesh that faces out: [(outer shell, [the shells of its
    hollows])] as meshes of one shell each."""
    parts = list(mesh.getSeparateComponents())
    volumes = [signed_volume(p) for p in parts]
    around = _containers(parts, volumes)
    found = {i: (parts[i], []) for i, v in enumerate(volumes) if v >= 0 or not around[i]}
    for i, outside in enumerate(around):
        if i in found:
            continue
        holders = [j for j in outside if j in found]
        if holders:  # the smallest part round it is the one it is a hollow of
            found[min(holders, key=lambda j: abs(volumes[j]))][1].append(parts[i])
    return list(found.values())


def _fill_holes(mesh, max_area=0.0):
    """Close every hole; returns how many were filled."""
    if is_closed(mesh):
        return 0
    before = len(core.boundary_loops(_arrays(mesh)[1]))
    if not before:
        return 0
    try:
        mesh.fillupHoles(2**31 - 1, 0, float(max_area))
    except Exception as exc:
        log("hole filling stopped: %s" % exc)
    after = len(core.boundary_loops(_arrays(mesh)[1]))
    if after:
        # FreeCAD skips holes it cannot flatten (bent rims): close those one by one
        import numpy as np

        points, facets = _arrays(mesh)
        extra = []
        for loop in core.boundary_loops(facets):
            try:
                extra += core.fill_loop(points, loop)
            except MeshError:
                continue
        if extra:
            mesh.clear()
            facets = np.vstack([facets, np.array(extra, dtype=np.int64)])
            rebuilt = from_topology(points, core.drop_degenerate(facets))
            mesh.addMesh(rebuilt)
            mesh.removeDuplicatedPoints()
        after = len(core.boundary_loops(_arrays(mesh)[1]))
    return before - after


TINY_SHELL = 0.01  # of the body's size: a loose piece smaller than this is a left-over


def _remove_tiny_shells(mesh):
    """Stitch and Remove drops small loose pieces, which are left-overs, not parts of the
    model: shells of under 0.1 % of the faces (at least 3 faces' worth) that are small too
    (a hundredth of the body) or are no closed part. A plain 3 mm cube beside a finely
    detailed ball is few faces, but a part: it stays. Returns how many went."""
    import Mesh

    if mesh.countComponents() < 2:
        return 0
    limit = max(3, int(mesh.CountFacets * 0.001))
    size = mesh.BoundBox.DiagonalLength
    parts = list(mesh.getSeparateComponents())

    def left_over(part):
        if part.CountFacets > limit:
            return False
        return part.BoundBox.DiagonalLength <= TINY_SHELL * size or not is_closed(part)

    keep = [p for p in parts if not left_over(p)]
    if len(keep) == len(parts) or not keep:
        return 0
    merged = Mesh.Mesh()
    for part in keep:
        merged.addMesh(part)
    mesh.clear()
    mesh.addMesh(merged)
    return len(parts) - len(keep)


def _inside(container, point):
    """Is `point` inside the closed `container` mesh (rays along three axes vote)."""
    import FreeCAD as App

    votes = 0
    for direction in ((1, 0.0001, 0.0002), (0.0003, 1, 0.0001), (0.0002, 0.0001, 1)):
        hits = container.foraminate(App.Vector(*point), App.Vector(*direction))
        # foraminate reports hits both ways along the line: count the ones ahead
        ahead = 0
        for xyz in hits.values():
            d = core.sub(tuple(xyz), point)
            if core.dot(d, direction) > 0:
                ahead += 1
        votes += ahead % 2
    return votes >= 2


def _drop_inner_shells(mesh):
    """Wrap's 'inner structures': shells lying wholly inside another closed shell."""
    import Mesh

    parts = mesh.getSeparateComponents()
    if len(parts) < 2:
        return 0
    closed = [p for p in parts if is_closed(p)]
    keep = []
    dropped = 0
    for part in parts:
        probe = tuple(part.Topology[0][0]) if part.CountPoints else None
        inner = False
        if probe is not None:
            for other in closed:
                if other is part or volume(other) < volume(part):
                    continue
                if _inside(other, probe):
                    inner = True
                    break
        if inner:
            dropped += 1
        else:
            keep.append(part)
    if dropped:
        merged = Mesh.Mesh()
        for part in keep:
            merged.addMesh(part)
        mesh.clear()
        mesh.addMesh(merged)
    return dropped


def _nothing_left(repair_type):
    return tr("Nothing is left after {repair}: this mesh cannot be repaired.", repair=known_text(repair_type))


def _nothing_to_repair(info):
    """A closed body of one shell facing out, no face doubled or empty."""
    return bool(
        info.get("closed")
        and info.get("shells") == 1
        and not info.get("inside_out")
        and not info.get("degenerate")
        and not info.get("duplicated")
    )


def repair_mesh(
    mesh,
    repair_type=core.DEFAULT_REPAIR,
    rebuild_type=core.DEFAULT_REBUILD,
    density=core.REBUILD_DENSITY[2],
    offset=0.0,
):
    """Repair. Returns (mesh, report dict). Close Holes turns flipped faces round and closes
    holes; Stitch and Remove also joins cracks, drops doubled, empty and non-manifold faces
    and tiny loose shells; Wrap also drops inner shells, faces inside the body and faces
    that cross each other; Rebuild makes a new closed surface from the inside (voxels)."""
    import Mesh

    if mesh.CountFacets == 0:
        raise MeshError(tr("The body has no faces to repair."))
    if not mesh.Area > 0.0:
        raise MeshError(tr("The body's faces have no area: there is no shape to repair."))
    if repair_type not in core.REPAIR_TYPES:
        raise MeshError(tr("Unknown repair type: {repair_type}", repair_type=repair_type))
    before = analyze(mesh)
    tick(0.15)
    work = mesh.copy()
    level = core.REPAIR_TYPES.index(repair_type)
    report = {"before": before}
    if level <= 1 and _nothing_to_repair(before):
        # (12-25 s for a million good faces, to change nothing)
        report.update(filled=0, after=before, advice=core.repair_advice(before, repair_type))
        return work, report
    if repair_type == "Rebuild":
        _orient_outward(work)
        points, facets = topology(work)
        tick(0.3)
        new_points, new_facets = aside(lambda _report: core.rebuild(points, facets, density, rebuild_type))
        tick(0.8)
        work = from_topology(new_points, new_facets)
        work.removeDuplicatedPoints()
        if rebuild_type == "Fast":
            work.smooth(Method="Taubin", Iteration=3)
        if rebuild_type == "Accurate" and abs(float(offset)) > 1e-12:
            work.offset(float(offset))
        _orient_outward(work)
    else:
        if level >= 1:  # Stitch and Remove
            work.removeDuplicatedPoints()
            work.removeDuplicatedFacets()
            tick(0.3)
            merged = 0
            if not is_closed(work):  # (else it has no open edge)
                points, facets = _arrays(work)
                near = 1e-4 * max(size_of(work), 1.0)
                welded, merged = core.weld_open_edges(points, facets, near)
                if merged:
                    work = from_topology(*core.compact(points, welded))
            report["stitched"] = merged
            work.fixDegenerations(1e-6)
            if work.CountFacets == 0:  # (an empty mesh crashes the next checks)
                raise MeshError(_nothing_left(repair_type))
            work.removeNonManifolds()
            tick(0.4)
            work.removeNonManifoldPoints()
            report["tiny_shells"] = _remove_tiny_shells(work)
            tick(0.5)
        if level >= 2:  # Wrap
            report["inner_shells"] = _drop_inner_shells(work)
            try:
                inner = list(work.getInternalFacets())
                if inner and len(inner) < work.CountFacets:
                    work.removeFacets(inner)
            except Exception:
                pass
            try:
                work.fixSelfIntersections()
            except Exception:
                pass
            tick(0.6)
            work.removeNonManifolds()
        _orient_outward(work)
        tick(0.7)
        report["filled"] = _fill_holes(work)
        tick(0.8)
        _orient_outward(work)
    if work.CountFacets == 0:
        raise MeshError(_nothing_left(repair_type))
    after = analyze(work)
    report["after"] = after
    report["advice"] = core.repair_advice(after, repair_type)
    return Mesh.Mesh(work), report


def reduce_mesh(
    mesh,
    target="Tolerance",
    tolerance=core.DEFAULT_TOLERANCE,
    proportion=core.DEFAULT_PROPORTION,
    face_count=None,
    reduce_type="Adaptive",
    version=None,
):
    """Reduce: fewer faces, within a deviation (Tolerance) or to a number of faces. version 1 (a
    step saved before 2026-12-22): FreeCAD's decimation alone, which can stop far above the
    number (77,174 for 20,000 of a scan of 4 million); 2: see _to_count."""
    fewer = _decimated if version == 1 else _to_count
    count = mesh.CountFacets
    if count < 8:
        raise MeshError(trn(
            "The body has only {n} face: there is nothing to reduce.",
            "The body has only {n} faces: there is nothing to reduce.",
            count,
        ))
    work = mesh.copy()
    wanted = core.reduce_target_count(count, target, proportion, face_count)
    if wanted is None:
        work = _reduce_within(mesh, float(tolerance))
    elif reduce_type == "Uniform" and is_closed(mesh):
        edge = math.sqrt(work.Area / (0.4330127018922193 * wanted))
        work = _uniform_checked(mesh, edge, sharp=True) or mesh.copy()
        for _ in range(3 if version != 1 else 0):
            if work.CountFacets >= wanted or near_count(work.CountFacets, wanted):
                break
            edge *= 0.97 * math.sqrt(work.CountFacets / wanted)  # (too few: smaller faces)
            work = _uniform_checked(mesh, edge, sharp=True) or mesh.copy()
        if work.CountFacets > wanted:
            work = fewer(work, int(wanted))
    else:
        work = fewer(work, int(wanted))
    _orient_outward(work)
    return work


REDUCE_VERSION = 2  # what a new Reduce step computes (reduce_mesh)
AT_MOST_TENTH = 200000  # faces: FreeCAD's decimation takes nine tenths of a bigger mesh at most
NEAR = 0.05  # of the number of faces asked for: this close is there


def near_count(got, wanted):
    return abs(got - wanted) <= max(1.0, NEAR * wanted)


def _to_count(mesh, wanted):
    """The mesh with `wanted` faces. FreeCAD's decimation is the quicker one, but on a big rough
    mesh it gives up far above the number, and what it leaves then is damaged (a scanned ball of
    a million faces came back 4 % smaller, more than 1.6 mm off): it takes the first part, where
    it is sound, and our own reducer goes on to the number (mesh_region_core; 0.2 mm off)."""
    import numpy as np

    from . import mesh_region_core as region

    count, closed = mesh.CountFacets, is_closed(mesh)
    first = wanted if count <= AT_MOST_TENTH else max(wanted, count // 10)
    work = _decimated(mesh.copy(), int(first))
    sound = near_count(work.CountFacets, first) and is_closed(work) == closed
    if sound and first == wanted:
        return work
    points, facets = _arrays(work if sound else mesh)

    def numbers(report):
        found = region.reduce_region(
            points, facets, np.ones(len(facets), dtype=bool), None, target=wanted, progress=report
        )[:2]
        keep = core.without_flaps(found[1])
        return found if keep is None else core.compact(found[0], found[1][keep])

    result = from_topology(*aside(numbers))
    if is_closed(result) != closed or not result.CountFacets:
        log("mesh Reduce: %d faces would tear the body" % wanted)
        return work  # (as near as FreeCAD's comes: the dialog says so)
    return result


REDUCE_STEPS = 8  # tries at most when FreeCAD's decimation strays too far (_reduce_within)
REDUCE_STATE = {"tries": 0}  # the last Reduce's decimations (for the tests: fewer is quicker)


def _decimated(mesh, *how):
    """mesh.decimate(*how), without the flaps it leaves: two faces back to back on the same three
    corners, hanging on an edge of the body. One of them in 77,176 faces made a ring of 4 million
    no closed body any more, and Convert Mesh refused it."""
    import numpy as np

    mesh.decimate(*how)
    points, facets = _arrays(mesh)
    keep = core.without_flaps(facets)
    if keep is None:
        return mesh
    log("mesh: %d faces lying back to back taken off" % (len(facets) - int(keep.sum())))
    used, facets = np.unique(facets[keep].reshape(-1), return_inverse=True)
    return from_topology(points[used], facets.reshape(-1, 3))


def _reduce_within(mesh, tolerance):
    """Reduce to a deviation of `tolerance` mm. FreeCAD's decimation takes the tolerance but
    on big meshes stops on its reduction factor alone (a 179,400-face sphere "within 0.01
    mm" came back 2.1 mm off, a fifth of its volume gone), so the result is measured
    (mesh_distance_core: each mesh's points within the tolerance of the other's surface)
    and, when it strays, fewer faces are taken off (a search over the faces kept)."""
    core.quadric_tolerance(tolerance)  # (refuses 0 and less)
    # (more than the body's own size asks for nothing more, and left no faces at all)
    tolerance = min(tolerance, mesh.BoundBox.DiagonalLength)
    quadric = core.quadric_tolerance(tolerance)
    check = _Deviation(mesh, tolerance)
    tick(0.1)
    work = mesh.copy()
    work = _decimated(work, quadric, 1.0)
    REDUCE_STATE["tries"] = 1
    if not check.strays(work):
        return work
    count = mesh.CountFacets
    good, bad = mesh.copy(), work.CountFacets
    for _ in range(REDUCE_STEPS):
        # (the faces to keep: twice the most that strayed until a try holds (the answer is
        # mostly just above it), then halfway on a log scale between the two; done once they
        # are within 10 %. The original's grid is kept between tries.)
        if good.CountFacets <= 1.1 * bad:
            break
        if good.CountFacets < count:
            keep = math.sqrt(float(bad) * good.CountFacets)
        else:
            keep = min(2.0 * bad, 0.5 * (bad + count))
        tick(min(0.95, 0.4 + 0.5 * REDUCE_STATE["tries"] / REDUCE_STEPS))
        trial = mesh.copy()
        trial = _decimated(trial, quadric, max(0.0, min(1.0, 1.0 - keep / count)))
        REDUCE_STATE["tries"] += 1
        if trial.CountFacets >= good.CountFacets or trial.CountFacets <= bad:
            break  # (FreeCAD's decimation will not land between them)
        if check.strays(trial):
            bad = trial.CountFacets
        else:
            good = trial
    log(
        "mesh Reduce: FreeCAD's decimation went past %.4g mm; %d -> %d faces within it"
        % (tolerance, count, good.CountFacets)
    )
    return good


class _Deviation:
    """Whether a reduced mesh lies farther than the tolerance from the original somewhere:
    its corners and face centres from the original's faces, and the original's corners (at
    most `most`, evenly picked) from its faces."""

    def __init__(self, original, tolerance, most=20000):
        from . import mesh_distance_core as distance

        self.tolerance = tolerance
        points, facets = _arrays(original)
        self.surface = aside(lambda _report: distance.Surface(points[facets], tolerance))
        self.points = points[:: max(1, len(points) // most)]

    def strays(self, reduced):
        from . import mesh_distance_core as distance

        points, facets = _arrays(reduced)
        if not len(facets):
            return True
        tris = points[facets]
        # (cheapest first: the result's corners, then its face centres, then the original's
        # corners, each stopping at the first point too far)
        return aside(
            lambda _report: self.surface.strays(points)
            or self.surface.strays(tris.mean(axis=1))
            or distance.Surface(tris, self.tolerance).strays(self.points)
        )


FAST_READ = 5000  # faces: a bigger mesh is read through a file in memory's format (_arrays)


def _arrays(mesh):
    """(points (n, 3), facets (m, 3)) of a FreeCAD mesh as numpy arrays."""
    import numpy as np

    if mesh.CountFacets > FAST_READ:
        found = _arrays_by_file(mesh)
        if found is not None:
            return found
    points, facets = mesh.Topology
    return (
        np.array([(p.x, p.y, p.z) for p in points], dtype=float).reshape(-1, 3),
        np.array(facets, dtype=np.int64).reshape(-1, 3),
    )


def is_closed(mesh):
    """mesh.isSolid(): whether no edge is open. (Asked of a big mesh through _bms, which has each
    face's neighbours: 0.15 s for a million faces, where isSolid sorts every edge, 1.5 s.)"""
    if mesh.CountFacets > FAST_READ:
        raw = _bms(mesh)
        if raw is not None:
            return bool((raw[1][:, 3:] != 0xFFFFFFFF).all())
    return mesh.isSolid()


def _arrays_by_file(mesh):
    """_arrays through FreeCAD's own mesh format (BMS: its points and faces as they lie in
    memory, the same single precision numbers): 0.1 s for a million faces, where Topology
    makes a Python object of every point and face (1 s, and 250 MB for a moment). None when
    it cannot be done (Topology is used then)."""
    import numpy as np

    raw = _bms(mesh) if mesh.Placement.isIdentity() else None  # (Topology has it built in)
    if raw is None:
        return None
    return raw[0].astype(float), raw[1][:, :3].astype(np.int64)


def _bms(mesh):
    """(points (n, 3), facets (m, 6): three corners, the three neighbours) of a FreeCAD mesh as it
    writes them itself, or None."""
    import os
    import tempfile

    import numpy as np

    path = None
    try:
        handle, path = tempfile.mkstemp(prefix="fission180-", suffix=".bms")
        os.close(handle)
        mesh.write(path)
        with open(path, "rb") as file:
            raw = file.read()
        magic, _version = np.frombuffer(raw, "<u4", 2, 0)
        n, m = (int(x) for x in np.frombuffer(raw, "<u4", 2, 264))
        if magic != 0xA0B0C0D0 or n != mesh.CountPoints or m != mesh.CountFacets:
            return None
        points = np.frombuffer(raw, "<f4", 3 * n, 272).reshape(-1, 3)
        return points, np.frombuffer(raw, "<u4", 6 * m, 272 + 12 * n).reshape(-1, 6)
    except Exception as exc:
        log("mesh: read the slow way (%s)" % exc)
        return None
    finally:
        if path is not None:
            try:
                os.unlink(path)
            except OSError:
                pass


def _mesh_by_file(points, facets):
    """from_topology through the same format, the other way: a second for two million faces, where
    Mesh.Mesh((points, facets)) takes a Python object for every point and face (9 s). FreeCAD
    takes what the file says about which faces are neighbours as it is, so only a mesh with
    nothing odd about it goes this way (each edge on one or two faces, no face with a corner
    twice, no number that is none); None for the others."""
    import os
    import tempfile

    import Mesh
    import numpy as np

    path = None
    try:
        p = np.asarray(points, dtype=float).reshape(-1, 3).astype("<f4")
        f = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
        if f.min() < 0 or f.max() >= len(p) or not np.isfinite(p).all():
            return None
        u, v = f.reshape(-1), f[:, (1, 2, 0)].reshape(-1)
        if (u == v).any():
            return None
        key = np.minimum(u, v) * len(p) + np.maximum(u, v)
        order = np.argsort(key, kind="stable")
        key = key[order]
        same = key[1:] == key[:-1]
        if (same[1:] & same[:-1]).any():
            return None  # (an edge on three faces)
        near = np.full(len(key), 0xFFFFFFFF, dtype="<u4")
        first, second = order[:-1][same], order[1:][same]
        near[first], near[second] = second // 3, first // 3
        near = near.reshape(-1, 3)
        # (two faces on the same three points: neighbours along more than one side)
        there = near != 0xFFFFFFFF
        if ((near == near[:, (1, 2, 0)]) & there).any():
            return None
        low, high = p.min(axis=0), p.max(axis=0)
        handle, path = tempfile.mkstemp(prefix="fission180-", suffix=".bms")
        with os.fdopen(handle, "wb") as file:
            file.write(np.array([0xA0B0C0D0, 0x010000], dtype="<u4").tobytes())
            file.write(b"MESH-" * 51 + b"\n")
            file.write(np.array([len(p), len(f)], dtype="<u4").tobytes())
            file.write(p.tobytes())
            file.write(np.hstack([f.astype("<u4"), near]).tobytes())
            box = (low[0], high[0], low[1], high[1], low[2], high[2])
            file.write(np.array(box, dtype="<f4").tobytes())
        result = Mesh.Mesh()
        result.read(path)
        if result.CountPoints != len(p) or result.CountFacets != len(f):
            return None
        return result
    except Exception as exc:
        log("mesh: made the slow way (%s)" % exc)
        return None
    finally:
        if path is not None:
            try:
                os.unlink(path)
            except OSError:
                pass


def _uniform_surface(mesh, edge, sharp=False):
    """A new closed surface of even triangles about `edge` long, on the old one."""
    points, facets = topology(mesh)
    size = size_of(mesh)
    density = core.clamp(size / max(edge, 1e-9), core.REBUILD_DENSITY[0], core.REBUILD_DENSITY[1])
    kind = "Preserve Sharp Edges" if sharp else "Accurate"  # no-tr
    new_points, new_facets = aside(
        lambda _report: core.rebuild(points, facets, density, kind, join=False)
    )
    work = from_topology(new_points, new_facets)
    work.removeDuplicatedPoints()
    return work


def _uniform_checked(mesh, edge, sharp=False):
    """_uniform_surface where it keeps the body: closed and within a tenth of its volume. Walls
    thinner than the new faces fell apart (a hollow ball with 1 mm walls came back open, at
    two thirds of its volume): then smaller faces are tried, else None."""
    want = volume(mesh)
    size = size_of(mesh)
    for turn, part in enumerate((1.0, 0.5, 0.25)):
        tick(0.1 + 0.2 * turn)
        if part < 1.0 and size / (edge * part) > 2.0 * core.REBUILD_DENSITY[1]:
            break
        try:
            work = _uniform_surface(mesh, edge * part, sharp=sharp)
        except MeshError:
            continue
        if is_closed(work) and abs(volume(work) - want) <= 0.1 * want:
            return work
    log("mesh: even faces do not hold this body's thin walls")
    return None


def remesh_mesh(
    mesh,
    remesh_type="Adaptive",
    density=core.REMESH_DENSITY,
    shape_preservation=core.SHAPE_PRESERVATION,
    sharp=False,
    boundaries=False,
    version=None,
):
    """Remesh: new faces of a size set by Density. Adaptive puts more, smaller faces where
    the shape bends; Uniform makes them all about the same size. Version 2 (from 2026-12-18):
    every new point put onto the original surface (the nearest point of its faces), then the
    volume the flatter faces lose put back along the normals (a 20 mm ball at Density 0.25
    lost 2.7 %, points 0.3 mm inside); version 1, FreeCAD's faces as they came, is kept for
    steps saved before."""
    version = REMESH_VERSION if version is None else version
    if mesh.CountFacets == 0:
        raise MeshError(tr("The body has no faces to remesh."))
    box = mesh.BoundBox
    diag = box.DiagonalLength
    edge = core.remesh_edge_length(diag, density)
    wanted = max(8, core.remesh_face_count(mesh.Area, edge))
    if wanted > 4000000:
        raise MeshError(tr("That Density would make {wanted} faces: use a lower Density.", wanted="%d" % (wanted),))
    closed = is_closed(mesh)
    if version >= 2 and closed:
        mesh = outward(mesh)  # (an inside-out ball came back 14 times as big)
    work = None
    if remesh_type == "Uniform" and closed:
        if version >= 2:
            work = _uniform_checked(mesh, edge, sharp=sharp)
        else:
            work = _uniform_surface(mesh, edge, sharp=sharp)
    if work is None:
        work = mesh.copy()
        if wanted > work.CountFacets:
            points, facets = topology(work)
            fine = edge if remesh_type == "Uniform" else edge * 0.5
            points, facets, _done = aside(
                lambda _report: core.split_long_edges(points, facets, fine, max_facets=4 * wanted)
            )
            work = from_topology(points, facets)
        tick(0.2)
        if work.CountFacets > wanted:
            work = _decimated(work, int(wanted))
        tick(0.5)
        rounds = int(round((1.0 - core.clamp(float(shape_preservation), 0.0, 1.0)) * 6))
        if rounds and not sharp and not (boundaries and not closed):
            work.smooth(Method="Taubin", Iteration=rounds)
    _orient_outward(work)
    if version >= 2:
        work = _onto_surface(mesh, work, edge, closed)
    return work


REMESH_VERSION = 2  # what a new Remesh step computes (remesh_mesh)


def _onto_surface(original, work, edge, closed):
    """The remeshed body's points put onto the original's surface (each the nearest point of
    the original's faces within half a face size), then, for a closed body, the original's
    volume given back along the normals (the new flat faces cut under a curved surface)."""
    from . import mesh_distance_core as distance

    points, facets = _arrays(original)
    if not len(facets):
        return work
    tick(0.6)
    mine, faces = _arrays(work)
    moved = aside(lambda _report: distance.nearest(mine, points[facets], max(0.5 * edge, 1e-6)))
    tick(0.9)
    if closed:
        want = signed_volume(original)
        moved = aside(lambda _report: core.keep_volume(moved, faces, want, as_array=True))
    result = from_topology(moved, faces)
    if closed and not is_closed(result):
        return work  # (never a broken body: as FreeCAD made it)
    return result


GROUPS_GONE = tr("The picked face groups are no longer on the body: pick them again.")


def _picked_faces(groups, chosen):
    """Which faces are in the chosen face groups (numpy, True / False per face)."""
    import numpy as np

    inside = np.isin(np.asarray(groups, dtype=np.int64), np.asarray(list(chosen), dtype=np.int64))
    if not inside.any():
        raise MeshError(GROUPS_GONE)
    return inside


def group_corners(body, chosen):
    """The corners (numpy, three per face) of a body's chosen face groups where it stands."""
    groups = list(getattr(body, "FaceGroups", []) or [])
    if not groups:
        return []
    points, facets = _arrays(global_mesh(body))
    if len(groups) != len(facets):
        return []
    return points[facets[_picked_faces(groups, chosen)]].reshape(-1, 3)


def reduce_groups(
    mesh,
    groups,
    chosen,
    target="Tolerance",
    tolerance=core.DEFAULT_TOLERANCE,
    proportion=core.DEFAULT_PROPORTION,
    face_count=None,
    reduce_type="Adaptive",
):
    """Reduce of the chosen face groups only: Proportion and Face Count count their faces; the
    faces of the other groups and the line between stay exactly as they are. Returns (mesh,
    face groups, info)."""
    from . import mesh_region_core as region

    inside = _picked_faces(groups, chosen)
    count = int(inside.sum())
    if count < 8:
        raise MeshError(trn(
            "The picked face groups have only {n} face: nothing to reduce.",
            "The picked face groups have only {n} faces: nothing to reduce.",
            count,
        ))
    points, facets = _arrays(mesh)
    wanted = core.reduce_target_count(count, target, proportion, face_count)
    core.quadric_tolerance(tolerance)  # (refuses 0 and less)
    limit = min(float(tolerance), mesh.BoundBox.DiagonalLength)

    def work(report):
        if wanted is not None:
            return region.reduce_region(points, facets, inside, groups, target=wanted,
                                        uniform=reduce_type == "Uniform", progress=report)
        return region.reduce_within(points, facets, inside, groups, limit, report)

    import numpy as np

    new_points, new_facets, tags = _in_background(work, tr("Reducing the face groups..."))
    result, tags = _region_mesh(mesh, new_points, new_facets, tags)
    left = int(np.isin(tags, list(chosen)).sum())
    return result, tags, tr("{before} -> {after} faces in the picked face groups, {total} in all", 
        before="%d" % (count,), after="%d" % (left,), total="%d" % (result.CountFacets,))


def remesh_groups(
    mesh,
    groups,
    chosen,
    remesh_type="Adaptive",
    density=core.REMESH_DENSITY,
    shape_preservation=core.SHAPE_PRESERVATION,
    sharp=False,
    boundaries=False,
):
    """Remesh of the chosen face groups only (see reduce_groups): the Density means the same face
    size as for the whole body. Returns (mesh, face groups, info)."""
    from . import mesh_region_core as region

    inside = _picked_faces(groups, chosen)
    count = int(inside.sum())
    points, facets = _arrays(mesh)
    edge = core.remesh_edge_length(mesh.BoundBox.DiagonalLength, density)
    wanted = core.remesh_face_count(_volume_and_area(points, facets[inside])[1], edge)
    if wanted > 4000000:
        raise MeshError(tr("That Density would make {wanted} faces: use a lower Density.", wanted="%d" % (wanted),))
    rounds = int(round((1.0 - core.clamp(float(shape_preservation), 0.0, 1.0)) * 6))

    def work(report):
        return region.remesh_region(
            points, facets, inside, groups, edge=edge, uniform=remesh_type == "Uniform",
            smooth_rounds=rounds, sharp=sharp, keep_open=boundaries, progress=report)

    import numpy as np

    result, tags = _region_mesh(mesh, *_in_background(work, tr("Remeshing the face groups...")))
    made = int(np.isin(tags, list(chosen)).sum())
    return result, tags, tr("{before} -> {after} faces in the picked face groups, {total} in all", 
        before="%d" % (count,), after="%d" % (made,), total="%d" % (result.CountFacets,))


def _region_mesh(before, points, facets, tags):
    """(FreeCAD mesh, face groups as a list) of a region changed; a closed body stays closed."""
    result = from_topology(points, facets)
    if result.CountFacets != len(facets) or (is_closed(before) and not is_closed(result)):
        raise MeshError(
            tr("The picked face groups could not be changed without opening the body: Repair it "
            "first, or pick bigger face groups.")
        )
    return result, tags.tolist()


SMOOTH_VERSION = 2  # what a new Smooth step computes (smooth_mesh)


def smooth_mesh(mesh, smoothness=core.DEFAULT_SMOOTHNESS, version=SMOOTH_VERSION):
    """Smooth the whole body. Version 2 (from 2026-12-18): Taubin's two steps (lambda 0.5,
    mu -0.53) on the mesh's own neighbours, then the volume the rounds took put back by
    moving every point along its normal (mesh_core.taubin_keep_volume): a sphere at 0.5
    keeps its volume, where FreeCAD's smoothing (version 1, still used by steps saved
    before) shrank it 13 %."""
    work = mesh.copy()
    rounds = core.smooth_iterations(smoothness)
    if not rounds:
        return work
    if version < 2:
        work.smooth(Method="Taubin", Iteration=rounds)
        return work
    points, facets = _arrays(work)
    moved = aside(lambda report: core.taubin_keep_volume(
        points, facets, rounds, as_array=True, progress=lambda done: report(0.1 + 0.7 * done)))
    return from_topology(moved, facets)


def scale_mesh(mesh, factors, about=core.SCALE_ABOUT[0], component=None):
    """Scale: the body made bigger or smaller by a factor along X, Y and Z (of its component,
    which stands at the placement `component`); `about` says which point stays in place."""
    import FreeCAD as App

    factors = [float(f) for f in factors]
    if not all(math.isfinite(f) and f > 0 for f in factors):
        raise MeshError(tr("The scale factor must be more than 0 (0.5 is half the size, 2 is double)."))
    if mesh.CountFacets == 0:
        raise MeshError(tr("The body has no faces to scale."))
    work = mesh.copy()
    if component is not None and not component.isIdentity():
        work.transform(component.inverse().toMatrix())
    box = work.BoundBox
    fixed = App.Vector()
    if about != "Origin":
        low = about == "Middle of its bottom"
        fixed = App.Vector(box.Center.x, box.Center.y, box.ZMin if low else box.Center.z)
    grow = App.Matrix()
    grow.move(-fixed)
    grow.scale(*factors)
    grow.move(fixed)
    work.transform(grow)
    if component is not None and not component.isIdentity():
        work.transform(component.toMatrix())
    return work


def reverse_mesh(mesh, groups=None, selected=None):
    """Reverse Normal: every face turned over, or only the faces of the chosen face groups."""
    if not selected or not groups:
        work = mesh.copy()
        work.flipNormals()
        return work
    import numpy as np

    points, facets = _arrays(mesh)
    which = np.isin(np.asarray(groups), list(selected))
    facets[which] = facets[which][:, ::-1]
    return from_topology(points, facets)


def shell_mesh(mesh, thickness):
    """Shell: the body hollowed with walls `thickness` thick (the inside wall faces in)."""
    thickness = float(thickness)
    if thickness <= 0:
        raise MeshError(tr("The wall must be thicker than 0 mm."))
    if not is_closed(mesh):
        raise MeshError(tr("Shell needs a closed body: Repair it first (PREPARE > Repair)."))
    box = mesh.BoundBox
    smallest = min(box.XLength, box.YLength, box.ZLength)
    if thickness * 2.0 >= smallest:
        raise MeshError(
            tr("A {thickness} mm wall does not fit: the body is {smallest} mm across at its thinnest. "
            "Try under {limit} mm.", thickness="%.2f" % (thickness,), smallest="%.2f" % (smallest,), limit="%.2f" % (smallest / 2.0,))
        )
    work = mesh.copy()
    _orient_outward(work)
    points, facets = _arrays(work)
    inner_points = aside(lambda _report: core.offset_points(points, facets, -thickness))
    inner_facets = facets
    tick(0.4)
    inner = from_topology(inner_points, facets)
    tick(0.5)
    if inner.hasSelfIntersections():
        # where the body has an inside crease (two round parts joined) the moved-in wall
        # folds over itself: what it encloses is the inside wall (the exact mesh booleans
        # untangle it), as in Fusion
        untangled = _untangle(inner_points, facets)
        if untangled is None:
            raise MeshError(
                tr("A {thickness} mm wall is too thick for this body: its inside wall would cross "
                "itself. Try a thinner wall.", thickness="%.2f" % (thickness),)
            )
        inner = _without_empty_parts(from_topology(*untangled))
        inner_points, inner_facets = _arrays(inner)
        if not is_closed(inner) or not inner.CountFacets:
            raise MeshError(tr("A {thickness} mm wall is too thick for this body.", thickness="%.2f" % (thickness),))
    tick(0.8)
    inside = core.signed_volume(inner_points, inner_facets)
    if inside <= 0 or inside >= core.signed_volume(points, facets):
        raise MeshError(tr("A {thickness} mm wall is too thick for this body.", thickness="%.2f" % (thickness),))
    inner.flipNormals()
    result = work.copy()
    result.addMesh(inner)
    return result


def _without_empty_parts(mesh):
    """The mesh without its closed parts that enclose (next to) nothing: a millionth of its
    box (folds of the moved-in wall lying flat on themselves)."""
    import Mesh

    parts = list(mesh.getSeparateComponents())
    if len(parts) < 2:
        return mesh
    box = mesh.BoundBox
    least = 1e-6 * max(box.XLength * box.YLength * box.ZLength, 1e-12)
    kept = [p for p in parts if volume(p) > least]
    if len(kept) == len(parts) or not kept:
        return mesh
    result = Mesh.Mesh()
    for part in kept:
        result.addMesh(part)
    return result


def _untangle(points, facets):
    """A closed surface that crosses itself as the one it encloses (mesh_boolean_core
    .untangle): (points, facets), the same when it does not cross itself after all (FreeCAD's
    check also counts faces that only nearly touch), None when that cannot be worked out."""
    from . import mesh_boolean_core

    try:
        found = mesh_boolean_core.untangle(points, facets)
    except Exception as exc:
        log("mesh: a surface that crosses itself could not be untangled (%s)" % exc)
        return None
    if found is None:
        return [tuple(p) for p in points], [tuple(f) for f in facets]
    return [tuple(p) for p in found[0].tolist()], [tuple(f) for f in found[1].tolist()]


def plane_cut_mesh(mesh, origin, normal, cut_type="Trim", fill=core.DEFAULT_FILL, flip=False):
    """Plane Cut. `normal` points to the side Trim removes (Flip removes the other side).
    Returns (kept mesh, other half or None, face groups or None). An inside-out body is cut
    as if it faced out and turned back after (the cut's fill faced the other way than the
    rest)."""
    if cut_type != "Split Faces" and is_closed(mesh):
        facing = outward(mesh)
        if facing is not mesh:
            kept, other, groups = plane_cut_mesh(facing, origin, normal, cut_type, fill, flip)
            if signed_volume(mesh) < 0:
                for half in (kept, other):
                    if half is not None:
                        half.flipNormals()
            return kept, other, groups
    import FreeCAD as App
    import numpy as np

    origin = tuple(origin)
    normal = core.unit(tuple(normal))
    if flip:
        normal = core.scale(normal, -1.0)
    points, facets = _arrays(mesh)
    height = (points - np.array(origin)) @ np.array(normal)  # above (+) or below the plane
    # (nearer than a mesh's own numbers are exact, single precision: a sliver of no volume)
    eps = max(1e-9, 5e-7 * mesh.BoundBox.DiagonalLength)
    if not (height > eps).any() or not (height < -eps).any():
        raise MeshError(
            tr("The plane does not cut the body: it lies wholly on one side. Move the plane "
            "onto the body (drag the arrow or type a Distance).")
        )
    if cut_type not in core.CUT_TYPES:
        raise MeshError(tr("Unknown cut type: {cut_type}", cut_type=cut_type))
    base, away = App.Vector(*origin), App.Vector(*normal)
    # FreeCAD's trimByPlane breaks where the plane runs exactly through the mesh's own
    # points (an edge in the plane: a 0/0 split, a sliver to (0, 0, 0) and points a little
    # off the plane; a 44,700-face ball cut at its equator stayed open). There the halves are
    # trimmed here instead (_trim: points on the plane used as they are).
    near = 1e-9 * max(size_of(mesh), 1e-9)  # a point this near the plane counts as on it
    if (np.abs(height) <= near).any():
        height[np.abs(height) <= near] = 0.0
        kept = _trim(points, facets, height)
        other = _trim(points, facets, -height)
    else:
        kept = mesh.copy()
        kept.trimByPlane(base, away)  # keeps the side the normal points away from
        kept.removeDuplicatedPoints()
        tick(0.2)
        other = mesh.copy()
        other.trimByPlane(base, -away)
        other.removeDuplicatedPoints()
    if cut_type == "Split Faces":
        merged, groups = _join_halves(kept, other, size_of(mesh))
        return merged, None, groups
    if fill != "No Fill":
        closed = is_closed(mesh)
        tick(0.35)
        kept = _capped(kept, origin, normal, fill, closed)
        tick(0.65)
        if cut_type == "Split Body":
            other = _capped(other, origin, core.scale(normal, -1.0), fill, closed)
    if kept.CountFacets == 0:
        raise MeshError(tr("Nothing is left on this side: use Flip to keep the other side."))
    return kept, (other if cut_type == "Split Body" else None), None


CUT_STATE = {"minimal_fallbacks": 0}  # (tests: the Minimal net was needed this often)


def _trim(points, facets, side):
    """The part of the mesh (numpy points and facets) below the plane, cut at it. `side`: each
    point's height over the plane, 0 for a point on it, which is used as it is; an edge
    across it gets one new point, shared by both its facets; facets in the plane are left out
    (the cut's fill closes it). (FreeCAD's trimByPlane where points lie on the plane: see
    plane_cut_mesh.)"""
    import numpy as np

    s = side[facets]
    whole = (s <= 0).all(axis=1) & (s < 0).any(axis=1)
    cut = (s < 0).any(axis=1) & (s > 0).any(axis=1)
    out_points = list(map(tuple, points.tolist()))
    made = {}

    def crossing(a, b):
        key = (a, b) if a < b else (b, a)
        found = made.get(key)
        if found is None:
            t = side[a] / (side[a] - side[b])
            pa, pb = out_points[a], out_points[b]
            out_points.append(tuple(float(pa[k] + t * (pb[k] - pa[k])) for k in range(3)))
            found = made[key] = len(out_points) - 1
        return found

    pieces, places = [], []  # the cut facets' parts, and the facet each comes from
    for index in np.flatnonzero(cut).tolist():
        tri = facets[index].tolist()
        poly = []
        for k in range(3):
            a, b = tri[k], tri[(k + 1) % 3]
            if side[a] <= 0:
                poly.append(a)
            if side[a] * side[b] < 0:
                poly.append(crossing(a, b))
        for k in range(1, len(poly) - 1):
            pieces.append((poly[0], poly[k], poly[k + 1]))
            places.append(index)
    out = np.concatenate([facets[whole], np.array(pieces, dtype=np.int64).reshape(-1, 3)])
    order = np.argsort(np.concatenate([np.flatnonzero(whole), np.array(places, dtype=np.int64)]),
                       kind="stable")
    return from_topology(*core.compact(np.array(out_points), core.drop_degenerate(out[order])))


def _capped(half, origin, normal, fill, closed):
    """The half with its cut filled. A Uniform fill that leaves a closed body open (seen where
    the plane runs exactly through a ring of the mesh's own points) is done again the
    Minimal way, which closes it (said in the log)."""
    work = half.copy()
    _cap(work, origin, normal, fill)
    if fill == "Uniform" and closed and not is_closed(work):
        again = half.copy()
        _cap(again, origin, normal, "Minimal")
        if is_closed(again):
            # (a net: no known cut needs it; said loudly so a test notices it being used)
            warn("Plane Cut: the Uniform fill left the cut open; filled the Minimal way")
            CUT_STATE["minimal_fallbacks"] += 1
            return again
    return work


def _join_halves(kept, other, size):
    """Split Faces: both halves as one mesh, the faces cut along the plane, each half a face
    group of its own."""
    p1, f1 = topology(kept)
    p2, f2 = topology(other)
    offset = len(p1)
    points = p1 + p2
    facets = f1 + [(a + offset, b + offset, c + offset) for a, b, c in f2]
    groups = [0] * len(f1) + [1] * len(f2)
    welded, _merged = core.weld_open_edges(points, facets, 1e-5 * max(size, 1.0))
    if len(welded) != len(facets):
        groups = None  # a face fell away while welding: the halves are not told apart
    points, welded = core.compact(points, welded)
    return from_topology(points, welded), groups


CAP_TRIANGLES = 1500  # about how many triangles a Uniform fill of a cut may add (_cap)
# a Uniform fill of a cut with more loops or corners than this is not left to FreeCAD's face
# mesher (minutes for a cut through a plate of holes): _triangulate_region
MESHER_LOOPS = 6
MESHER_CORNERS = 120


def _cap(mesh, origin, normal, fill):
    """Close the open edges a cut left on the plane (origin, normal: pointing out of `mesh`):
    Minimal uses only the cut's own points, Uniform adds even triangles inside. Islands and
    holes in the cut (a hollow part) are kept apart."""
    import numpy as np

    base, facets = _arrays(mesh)
    loops = core.boundary_loops(facets)
    if not loops:
        return
    points = core.PointList(base)
    size = max(float(np.linalg.norm(base.max(axis=0) - base.min(axis=0))), 1e-9)
    tol = 1e-5 * size
    on_plane = []
    for loop in loops:
        # FreeCAD's trimByPlane leaves points a little off the plane where it runs through a
        # ring of the mesh's own points (0.0175 mm on a 44,700-face ball cut at its equator:
        # the loop was taken as not on the plane and the cut stayed open). A loop within a
        # twentieth of its edges' length of the plane is the cut: its points go onto it.
        lengths = sorted(
            core.length(core.sub(points[a], points[b])) for a, b in zip(loop, loop[1:] + loop[:1])
        )
        reach = max(tol * 10, 0.05 * lengths[len(lengths) // 2]) if lengths else tol * 10
        off = [core.dot(core.sub(points[i], origin), normal) for i in loop]
        if all(abs(d) <= reach for d in off):
            for i, d in zip(loop, off):
                if d:
                    points[i] = core.sub(points[i], core.scale(normal, d))
            on_plane.append(loop)
    if not on_plane:
        return
    u, v = core.plane_basis(normal)
    flat = [[core.to_2d(points[i], origin, u, v) for i in loop] for loop in on_plane]
    regions = core.nest_loops_2d(flat)
    corners = []  # (2D point, mesh point index) of the cut's corners
    for loop, poly in zip(on_plane, flat):
        corners += list(zip(poly, loop))
    corner_points = [p for p, _i in corners]
    edge_len = []
    for loop in on_plane:
        for a, b in zip(loop, loop[1:] + loop[:1]):
            edge_len.append(core.length(core.sub(points[a], points[b])))
    edge_len.sort()
    spacing = edge_len[len(edge_len) // 2] if edge_len else size / 20.0
    # (wave 8, ai-mesh) a cut across a finely split face (edges of a few hundredths of a mm
    # where it crosses a fan of triangles) asked for a Uniform fill of 33,000 triangles: 60 s
    # for a 60 x 5 mm cut. The fill's own triangles are kept to about CAP_TRIANGLES.
    xs = [p[0] for poly in flat for p in poly]
    ys = [p[1] for poly in flat for p in poly]
    box_area = (max(xs) - min(xs)) * (max(ys) - min(ys)) if xs else 0.0
    spacing = max(spacing, math.sqrt(box_area / (0.4330127018922193 * CAP_TRIANGLES)))
    new_facets = []
    for outer, holes in regions:
        try:
            tri_points, tris = _triangulate_region(
                [flat[outer]] + [flat[h] for h in holes], fill, spacing
            )
        except Exception as exc:
            log("cut fill fell back to one hole at a time: %s" % exc)
            for index in [outer] + holes:
                try:
                    new_facets += _orient(core.fill_loop(points, on_plane[index]), points, normal)
                except MeshError:
                    pass
            continue
        index_of = {}
        extra = []  # (2D point, new point index) not on the cut's corners
        matched = core.match_points_2d(corner_points, tri_points, tol)
        for n, (x, y) in enumerate(tri_points):
            if n in matched:
                index_of[n] = corners[matched[n]][1]
                continue
            found = len(points)
            points.append(core.add(origin, core.add(core.scale(u, x), core.scale(v, y))))
            extra.append(((x, y), found))
            index_of[n] = found
        cap = [(index_of[a], index_of[b], index_of[c]) for a, b, c in tris]
        if extra:
            facets = _split_open_edges(points, facets, on_plane, extra, origin, u, v, tol)
        new_facets += _orient(cap, points, normal)
    mesh.clear()
    facets = np.vstack([facets, np.array(new_facets, dtype=np.int64).reshape(-1, 3)])
    mesh.addMesh(from_topology(*core.compact(points.array(), core.drop_degenerate(facets))))
    mesh.removeDuplicatedPoints()


def _orient(cap, points, normal):
    """Cap faces turned to face `normal`. The mesher winds all of one region's triangles the
    same way, so the region turns as a whole (a sliver's own normal could point anywhere)."""
    total = (0.0, 0.0, 0.0)
    for facet in cap:
        total = core.add(total, core.facet_normal(points, facet))
    if core.dot(total, normal) >= 0:
        return list(cap)
    return [(a, c, b) for a, b, c in cap]


def _split_open_edges(points, facets, loops, extra, origin, u, v, tol):
    """Uniform fill puts points along the cut's edges: the faces on those edges are split
    at them too, so no crack opens."""
    segments = []
    edges = []
    for loop in loops:
        for a, b in zip(loop, loop[1:] + loop[:1]):
            segments.append(
                (core.to_2d(points[a], origin, u, v), core.to_2d(points[b], origin, u, v))
            )
            edges.append((a, b))
    hits = core.segment_hits([p for p, _i in extra], segments, tol)
    if not hits:
        return facets
    by_edge = {}
    for seg, entries in hits.items():
        a, b = edges[seg]
        by_edge[(a, b)] = [extra[i][1] for _t, i in entries]
    import numpy as np

    cut = np.zeros(int(facets.max()) + 1, dtype=bool)
    cut[[i for edge in by_edge for i in edge]] = True
    out, rows = [], []
    for row in np.flatnonzero(cut[facets].sum(axis=1) > 1).tolist():
        facet = a, b, c = tuple(facets[row].tolist())
        for u_, v_ in ((a, b), (b, c), (c, a)):
            if (u_, v_) in by_edge:
                fan = core.fan_split(facet, (u_, v_), by_edge[(u_, v_)])
                out += fan
                rows += [row] * len(fan)
                break
    if not out:
        return facets
    # (each fan where its facet was)
    rest = np.ones(len(facets), dtype=bool)
    rest[rows] = False
    place = np.concatenate([np.flatnonzero(rest), rows])
    return np.vstack([facets[rest], np.array(out, dtype=np.int64)])[np.argsort(place, kind="stable")]


def _triangulate_region(polys, fill, spacing):
    """Triangles over one region of the cut (outer loop + its holes, in 2D): FreeCAD's face
    mesher on a flat face made from the loops. Returns (2D points, triangles)."""
    import FreeCAD as App
    import MeshPart
    import Part

    face = _region_face(polys)
    if face is None:
        wires = []
        for poly in polys:
            pts = [App.Vector(x, y, 0.0) for x, y in poly]
            wires.append(Part.makePolygon(pts + [pts[0]]))
        face = Part.makeFace(wires, "Part::FaceMakerBullseye")
    if face.isNull() or not face.Faces:
        raise MeshError(tr("The cut could not be made into a face."))
    corners = sum(len(poly) for poly in polys)
    if fill == "Uniform" and len(polys) <= MESHER_LOOPS and corners <= MESHER_CORNERS:
        cap = MeshPart.meshFromShape(Shape=face, MaxLength=float(spacing))
        pts, tris = cap.Topology
        return [(p.x, p.y) for p in pts], [tuple(t) for t in tris]
    pts, tris = face.tessellate(1e9)
    flat = [(p.x, p.y) for p in pts]
    tris = [tuple(t) for t in tris]
    if fill == "Uniform":
        # (wave 8, ai-mesh) a cut through many holes: FreeCAD's face mesher took minutes
        # (a plate of 80 holes); the fewest triangles, their long edges split at the middle
        # until none is longer than the spacing, is the same fill in a second
        points, tris, _done = core.split_long_edges(
            [(x, y, 0.0) for x, y in flat], tris, float(spacing), max_facets=2 * CAP_TRIANGLES
        )
        flat = [(p[0], p[1]) for p in points]
    return flat, tris


def _region_face(polys):
    """The flat face of one region of a cut (outer loop first, then its holes, in the XY
    plane) made directly: the outer loop counter-clockwise, the holes clockwise, cut out of
    it. None when that does not give the region's area (the caller's face maker then finds
    which loop lies in which). (wave 8, ai-mesh: FreeCAD's Bullseye face maker took 150 s for
    a cut through a plate of 425 holes; this, a fraction of a second.)"""
    import FreeCAD as App
    import Part

    try:
        wires = []
        expected = 0.0
        for k, poly in enumerate(polys):
            area = core.signed_area_2d(poly)
            pts = [App.Vector(x, y, 0.0) for x, y in poly]
            if (k == 0) != (area > 0):
                pts.reverse()
            wires.append(Part.makePolygon(pts + [pts[0]]))
            expected += abs(area) if k == 0 else -abs(area)
        face = Part.Face(Part.Plane(), wires[0])
        if len(wires) > 1:
            face.cutHoles(wires[1:])
        if face.isNull() or abs(face.Area - expected) > 1e-6 * max(abs(expected), 1.0):
            return None
        return face
    except Exception:
        return None


def separate_mesh(mesh, separate_type=core.SEPARATE_TYPES[0], groups=None, selected=None):
    """Separate: one mesh per shell, per face group, or one per chosen group plus the rest."""
    if separate_type == "Mesh Shells":
        parts = _apart(mesh)
        parts.sort(
            key=lambda m: (
                -m.CountFacets,
                round(m.BoundBox.XMin, 6),
                round(m.BoundBox.YMin, 6),
                round(m.BoundBox.ZMin, 6),
            )
        )
        if len(parts) < 2 and mesh.countComponents() > 1:
            raise MeshError(
                tr("The body is one piece: its other shells are the walls of the empty spaces inside "
                "it. There is nothing to separate.")
            )
        if len(parts) < 2:
            raise MeshError(
                tr("The body is one shell: there is nothing to separate. (Separate by face groups "
                "after Generate Face Groups, or use Plane Cut > Split Body.)")
            )
        return parts
    if not groups or core.group_count(groups) < 2:
        raise MeshError(
            tr("The body has one face group: use PREPARE > Generate Face Groups first, or "
            "separate by Mesh Shells.")
        )
    points, facets = topology(mesh)
    if len(groups) != len(facets):
        raise MeshError(tr("The face groups do not fit the body any more: generate them again."))
    if separate_type == "All Face Groups":
        buckets = {}
        for i, g in enumerate(groups):
            buckets.setdefault(g, []).append(facets[i])
        keys = sorted(buckets, key=lambda g: (-len(buckets[g]), g))
    else:
        chosen = set(selected or [])
        if not chosen:
            raise MeshError(tr("Pick the face groups to separate (click them on the body)."))
        buckets = {}
        for i, g in enumerate(groups):
            buckets.setdefault(g if g in chosen else -1, []).append(facets[i])
        keys = sorted(buckets, key=lambda g: (g == -1, -len(buckets[g]), g))
    parts = []
    for g in keys:
        parts.append(from_topology(*core.compact(points, buckets[g])))
    if len(parts) < 2:
        raise MeshError(tr("All the faces are in the chosen groups: pick fewer to separate."))
    return parts


def combine_meshes(target, tools, operation="Join"):
    """Combine: Join (one body, the overlap's inside walls gone), Cut, Intersect, or Merge
    (both kept as they are in one body)."""
    if operation not in core.COMBINE_OPERATIONS:
        raise MeshError(tr("Unknown operation: {operation}", operation=operation))
    if not tools:
        raise MeshError(tr("Pick the tool bodies to combine with."))
    result = target.copy()
    for tool in tools:
        if operation == "Merge":
            result.addMesh(tool)
            continue
        if not is_closed(result) or not is_closed(tool):
            raise MeshError(
                tr("{operation} needs closed bodies: Repair them first (or use Merge, which keeps them as "
                "they are).", operation=known_text(operation))
            )
        result = _boolean(result, tool, operation)
        if result.CountFacets == 0:
            if operation == "Intersect":
                raise MeshError(tr("The bodies do not overlap: Intersect leaves nothing."))
            if operation == "Cut":
                raise MeshError(tr("The tool covers the whole target: Cut leaves nothing."))
            raise MeshError(tr("Join gave nothing: check that both bodies are closed."))
    _orient_outward(result)
    return result


BOOLEAN_TRIES = 6  # facet orders tried before a Combine gives up (_boolean)

# Set by the window (mesh_progress.install): called once per Combine, it gives a function
# that is called with how far the Combine is (0..1), shows that, and raises
# mesh_boolean_core.Cancelled when Cancel was pressed; it may have a close(), and a
# run(work) that calls work(that function) on a worker thread while the window stays alive.
# None: no window.
PROGRESS = None
CANCELLED_WORDS = tr("Cancelled: the bodies were not combined.")


STOPPED = tr("Cancelled: the body is as it was.")


def _in_background(work, title, cancelled=STOPPED, here=False, leave=False):
    """work(report) with the window's progress and Cancel (PROGRESS), on a worker thread when
    there is a window: plain numbers only in `work`, no FreeCAD object. Cancel: MeshError.
    `here`: FreeCAD objects are made in it, so on this thread; the window answers at each
    report(how far, 0..1). `leave`: Cancel does not wait for the thread (mesh_progress.run)."""
    from .mesh_boolean_core import Cancelled

    progress = running = _RUNNING[0]
    try:
        if progress is None and PROGRESS is not None:
            progress = PROGRESS()
            progress.title = title
    except Exception as exc:
        log("mesh: no progress shown (%s)" % exc)
    try:
        if here:
            return work(progress or (lambda _fraction: None))
        if progress is not None and hasattr(progress, "run"):
            return progress.run(work, leave)
        return work(progress)
    except Cancelled:
        log("mesh: cancelled (%s)" % title.rstrip("."))
        raise MeshError(cancelled)
    finally:
        try:
            if progress is not running and hasattr(progress, "close"):
                progress.close()
        except Exception:
            pass


def _corefined(target, tool, operation):
    """The exact co-refinement of mesh_boolean_core, as a FreeCAD mesh; None when it gives no
    answer (logged). Cancel raises MeshError."""
    import time

    from . import mesh_boolean_core as boolean_core

    start = time.monotonic()
    progress = running = _RUNNING[0]
    try:
        if progress is None and PROGRESS is not None:
            progress = PROGRESS()
    except Exception as exc:
        log("mesh %s: no progress shown (%s)" % (operation, exc))
    try:
        points_a, facets_a = target.Topology
        points_b, facets_b = tool.Topology
        inputs = (
            [(p.x, p.y, p.z) for p in points_a],
            [tuple(f) for f in facets_a],
            [(p.x, p.y, p.z) for p in points_b],
            [tuple(f) for f in facets_b],
        )

        def work(report):  # (plain numbers only: it may run on another thread)
            return boolean_core.boolean(*inputs, operation, progress=report)

        if progress is not None and hasattr(progress, "run"):
            points, facets = progress.run(work)  # the window's: on a worker thread
        else:
            points, facets = work(progress)
    except boolean_core.Cancelled:
        log("mesh %s: cancelled" % operation)
        raise MeshError(CANCELLED_WORDS)
    except boolean_core.BooleanError as exc:
        log("mesh %s: the exact co-refinement gave no answer (%s)" % (operation, exc))
        return None
    except MeshError:
        raise
    except Exception as exc:  # a bug in it must not cost the user the other ways
        warn("mesh %s: the exact co-refinement failed (%r)" % (operation, exc))
        return None
    finally:
        try:
            if progress is not running and hasattr(progress, "close"):
                progress.close()
        except Exception:
            pass
    result = _from_triangles(points, facets)
    if len(facets) and not is_closed(result):
        log("mesh %s: the exact co-refinement's result did not close in FreeCAD" % operation)
        return None
    log(
        "mesh %s: combined exactly (%d + %d faces -> %d, %.2f s)"
        % (operation, target.CountFacets, tool.CountFacets, result.CountFacets,
           time.monotonic() - start)
    )
    return result


def _from_triangles(points, facets):
    """A FreeCAD mesh of numbered points and facets. As a topology when that keeps every
    facet (it drops facets at an edge more than two share: two bodies joined along an edge),
    else as loose triangles."""
    import FreeCAD as App
    import Mesh

    if not len(facets):
        return Mesh.Mesh()
    if len(facets) > FAST_READ:
        result = _mesh_by_file(points, facets)  # (None when an edge is on more than two faces)
        if result is not None and is_closed(result):
            return result
    vectors = [App.Vector(*p) for p in points.tolist()]
    tris = [tuple(f) for f in facets.tolist()]
    result = Mesh.Mesh((vectors, tris))
    if result.CountFacets != len(tris) or not is_closed(result):
        loose = Mesh.Mesh([[vectors[i] for i in t] for t in tris])
        if loose.CountFacets == len(tris) and is_closed(loose):
            return loose
    return result
# Touching bodies are combined as solids (OpenCASCADE, exact) instead: 1.2 s for 1,850 faces
# in all, 21 s for 18,000 (FreeCAD's mesh booleans: 0.3 s; measured 2026-11-13). Above this
# the window would freeze too long (Windows calls it "Not responding" after 5 s), so Combine
# says what to do instead.
EXACT_MAX_FACETS = 5000


def _boolean(target, tool, operation):
    """Join / Cut / Intersect of two closed meshes, as a closed mesh.

    First the exact co-refinement (mesh_boolean_core, _corefined): exact arithmetic, so faces
    in one plane, bodies that touch at a corner or an edge, and big round bodies are combined
    right, in seconds, also for bodies that cut themselves (two crossing spheres of 10,000
    faces each: under a second in plain Python; two boxes of 5,000+ faces sharing a face:
    about 2 s). Its result is checked to be closed. A result
    that looks as if nothing was done (a Cut that leaves the body whole, an empty Intersect, a
    Join of both volumes) while the bodies' boxes meet is worked out a second way: as solids
    when small (that answer is taken if the two disagree), else by FreeCAD's mesh booleans
    when no faces share a plane (logged; the exact answer is kept).

    When the co-refinement gives no answer (none known: a bug, or a body it cannot read), the
    ways used before it: bodies with faces in one plane that overlap (mesh_core.touching
    "plane") never reach FreeCAD's mesh booleans, which crash the whole program on them (a
    segfault in MeshCore's Delaunay step: a box and a cylinder standing on one floor): they
    are combined as exact solids (_exact_boolean), or refused when too big for that. Bodies
    where a corner or an edge of one lies on the other's face ("touch") are combined as exact
    solids when small enough, else by the mesh booleans, checked as below.

    FreeCAD's mesh booleans (MeshCore) depend on the order of the facets: the same two boxes
    with their facets in another order gave an open, wrong result about once in a hundred
    (Intersect 120 instead of 180 mm3, Cut 880 for 820: fix-2, the GitHub flake of
    mesh_separate_combine D; checked with 300 shuffles in freecadcmd). The order changes
    from run to run (the pieces of Separate, an STL file). So a result that is not closed is
    computed again with the facets in other orders (deterministic ones) and, for Join and
    Intersect, the operands swapped; still not closed: combined as exact solids when the
    bodies are small enough, else said, never a wrong body. A closed result as if nothing was
    done while the bodies' boxes meet is checked once with another order: MeshCore also gave
    a closed, uncut body once (CI 2026-12-15), and its answer for the same facets varies
    between runs."""
    # (how the two touch is only asked when the exact way leaves a question: looked for face by
    # face, 47 s for two bodies of a million, and not needed for nearly every Combine)
    small = target.CountFacets + tool.CountFacets <= EXACT_MAX_FACETS
    overlap = _boxes_meet(target, tool)
    # 1. the exact co-refinement (mesh_boolean_core): any size, touching or not
    result = _corefined(target, tool, operation)
    if result is not None:
        if not (overlap and _did_nothing(result, target, tool, operation)):
            return result
        # looks as if nothing happened while the boxes meet: worked out a second way
        second = None
        try:
            if small:
                second = _exact_boolean(target, tool, operation, tr("checked a second way"))
            elif _contact(target, tool) != "plane":
                second = _mesh_core_boolean(target, tool, operation)[0]
        except MeshError as exc:
            log("mesh %s: the second way gave no answer (%s)" % (operation, exc))
        if second is not None and not _did_nothing(second, target, tool, operation):
            if small:
                warn(
                    "mesh %s: the two ways disagree (nothing changed / changed): the solids' "
                    "answer is taken" % operation
                )
                return second
            log(
                "mesh %s: FreeCAD's mesh booleans changed the body where the exact way did "
                "not; the exact way's answer is kept" % operation
            )
        return result
    # 2. the ways used before it (it gave no answer: none known; a bug, a body it cannot read)
    contact = _contact(target, tool)
    if contact == "plane" or (contact and small):
        # (faces in one plane crash MeshCore; a corner on a face gives wrong bodies but has
        # not crashed it, so big touching bodies still try it below, checked as always)
        return _exact_boolean(target, tool, operation, core.contact_words(contact))
    result, err, unconfirmed = _mesh_core_boolean(target, tool, operation, overlap)
    if result is not None:
        return result
    if unconfirmed is not None:
        return unconfirmed  # (no other order gave a closed result: as before)
    if small:
        try:
            return _exact_boolean(
                target, tool, operation, tr("FreeCAD's mesh booleans gave a body with holes")
            )
        except MeshError as exc:
            warn("mesh %s: the exact way failed too (%s)" % (operation, exc))
    if err is not None:
        raise MeshError(tr("The bodies could not be combined ({error}).", error=str(err)))
    if contact:
        raise MeshError(
            tr("{operation}: {contact}, and FreeCAD's mesh booleans gave a body with holes. Move one body "
            "slightly, Reduce both bodies (the exact way takes {limit} faces at most), or use "
            "Merge.", operation=known_text(operation), contact=core.contact_words(contact), limit="%d" % (EXACT_MAX_FACETS,))
        )
    raise MeshError(
        tr("{operation} gave a body with holes (FreeCAD's mesh booleans fail on some shapes): try "
        "Repair on both bodies, or Merge.", operation=known_text(operation))
    )


def _mesh_core_boolean(target, tool, operation, overlap=True):
    """FreeCAD's mesh booleans, with the facets in other orders until a closed result:
    (result or None, the last exception or None, a closed result that looked as if nothing
    was done and no other order confirmed, or None)."""
    err = None
    unconfirmed = None  # a result that looks as if nothing was done, until another order agrees
    for attempt in range(BOOLEAN_TRIES):
        a, b = (
            (target, tool)
            if attempt == 0
            else (_reordered(target, attempt), _reordered(tool, attempt))
        )
        if attempt % 2 == 1 and operation in ("Join", "Intersect"):
            a, b = b, a  # (the same result either way round)
        try:
            if operation == "Join":
                result = a.unite(b)
            elif operation == "Cut":
                result = a.difference(b)
            else:
                result = a.intersect(b)
        except Exception as exc:
            err = exc
            continue
        # (a Join of two closed bodies is never empty: nothing back is a failure too)
        if (result.CountFacets == 0 and operation != "Join") or (
            result.CountFacets and is_closed(result)
        ):
            # A closed result as if nothing was done (Cut = the body uncut, Intersect empty,
            # Join = both volumes added) while the bodies' boxes meet is taken only when another
            # facet order gives it too: MeshCore's answer varies from run to run for the same
            # facets, and once gave a closed, uncut body for a Cut (CI 2026-12-15, Cut 1000 for
            # 880 in mesh_boolean_check). A real "nothing" comes back the same every time.
            if overlap and unconfirmed is None and _did_nothing(result, target, tool, operation):
                unconfirmed = result
                continue
            if attempt:
                log(
                    "mesh %s: computed again with the faces in another order (%d)"
                    % (operation, attempt)
                )
            return result, None, None
    return None, err, unconfirmed


def _boxes_meet(target, tool):
    """The two meshes' bounding boxes meet or overlap (so a boolean may change something)."""
    try:
        p, q = target.BoundBox, tool.BoundBox
        return (
            p.XMin <= q.XMax and q.XMin <= p.XMax and p.YMin <= q.YMax and q.YMin <= p.YMax
            and p.ZMin <= q.ZMax and q.ZMin <= p.ZMax
        )
    except Exception:
        return False


def _did_nothing(result, target, tool, operation):
    """The closed (or empty) result looks as if the boolean did nothing: Cut = the target's
    volume, Intersect = empty, Join = both volumes added (_boolean asks another facet order)."""
    try:
        if operation == "Intersect":
            return result.CountFacets == 0
        if result.CountFacets == 0:
            return False
        vol_a, vol_b, vol_r = volume(target), volume(tool), volume(result)
        tol = 1e-9 * max(1.0, abs(vol_a) + abs(vol_b))
        if operation == "Cut":
            return abs(vol_r - vol_a) <= tol
        if operation == "Join":
            return abs(vol_r - (vol_a + vol_b)) <= tol
    except Exception:
        pass
    return False


def _contact(target, tool):
    """How target and tool touch (mesh_core.touching: "plane", "touch") or None. Bodies
    whose bounding boxes do not meet are not looked at."""
    import FreeCAD as App

    box_a, box_b = target.BoundBox, tool.BoundBox
    both = App.BoundBox(box_a)
    both.add(box_b)
    farthest = max(
        abs(both.XMin),
        abs(both.YMin),
        abs(both.ZMin),
        abs(both.XMax),
        abs(both.YMax),
        abs(both.ZMax),
    )
    tolerance = core.contact_tolerance(both.DiagonalLength, farthest)
    grown = App.BoundBox(box_a)
    grown.enlarge(tolerance)
    if not grown.intersect(box_b):
        return None
    points_a, facets_a = topology(target)
    points_b, facets_b = topology(tool)
    return aside(
        lambda _report: core.touching(points_a, facets_a, points_b, facets_b, tolerance)
    )


def _mesh_solid(mesh):
    """A closed mesh as a solid of flat triangles (one face per facet), for _exact_boolean."""
    import Part

    tolerance = max(1e-4, 1e-5 * mesh.BoundBox.DiagonalLength)
    shape = Part.Shape()
    shape.makeShapeFromMesh(mesh.Topology, tolerance, True)
    solid = Part.makeSolid(shape)
    if solid.isNull() or not solid.Solids:
        raise MeshError(tr("A body does not close into a solid: Repair it first, or use Merge."))
    if solid.Volume < 0:
        solid.reverse()
    return solid


def _exact_boolean(target, tool, operation, why):
    """Join / Cut / Intersect computed on solids made of the meshes' triangles (OpenCASCADE:
    exact, and it does not crash on touching faces), then turned back into triangles. The
    faces keep their triangles; only the ones the other body cuts are split."""
    import time

    count = target.CountFacets + tool.CountFacets
    if count > EXACT_MAX_FACETS:
        raise MeshError(
            # (so big, only bodies with faces in one plane come here)
            trn(
                "{operation}: the bodies share a flat face, which FreeCAD's mesh booleans cannot combine safely, and at {n} face the exact way would take too long. Move one body slightly so the faces no longer line up, Reduce both bodies, or use Merge.",
                "{operation}: the bodies share a flat face, which FreeCAD's mesh booleans cannot combine safely, and at {n} faces the exact way would take too long. Move one body slightly so the faces no longer line up, Reduce both bodies, or use Merge.",
                count, operation=known_text(operation),
            )
        )
    start = time.time()
    try:
        first, second = _mesh_solid(target), _mesh_solid(tool)
        if operation == "Join":
            shape = first.fuse(second)
        elif operation == "Cut":
            shape = first.cut(second)
        else:
            shape = first.common(second)
    except MeshError:
        raise
    except Exception as exc:
        raise MeshError(
            tr("{operation}: {why}, and the bodies could not be combined as solids either ({error}). Move one "
            "body slightly, or use Merge.", operation=known_text(operation), why=why, error=str(exc))
        )
    if shape.isNull() or not shape.Faces:
        result = from_topology([], [])
    else:
        import Mesh

        points, triangles = shape.tessellate(max(1e-3, 1e-4 * shape.BoundBox.DiagonalLength))
        # (as triangles, not as a topology: a topology loses the facets at an edge that two
        # bodies only touch along, a box resting on its edge)
        result = Mesh.Mesh([[points[i] for i in t] for t in triangles])
        if not is_closed(result):
            raise MeshError(
                tr("{operation}: {why}, and combining them as solids gave a body with holes. Move one body "
                "slightly, or use Merge.", operation=known_text(operation), why=why)
            )
    log(
        "mesh %s: %s; combined as exact solids instead of with FreeCAD's mesh booleans "
        "(%d faces, %.1f s)" % (operation, why, result.CountFacets, time.time() - start)
    )
    return result


def _reordered(mesh, k):
    """The same mesh with its facets in another order (rotated by k parts of the list, each
    facet's corners rotated by k), for _boolean."""
    points, facets = topology(mesh)
    if not facets:
        return mesh.copy()
    shift = (k * len(facets)) // BOOLEAN_TRIES
    facets = facets[shift:] + facets[:shift]
    if k % 2:
        facets = list(reversed(facets))
    turn = k % 3
    facets = [f[turn:] + f[:turn] for f in facets]
    return from_topology(points, facets)


def _picked_indices(mesh, picks):
    points, facets = _arrays(mesh)
    quantum = max(1e-6 * size_of(mesh), 1e-9)
    found, lost = core.find_facets(points, facets, [tuple(p) for p in picks], quantum)
    return points, facets, found, lost


def _without_picked(mesh, picks):
    """(points, facets, a yes or no for each: it stays, how many picks were lost)."""
    if not picks:
        raise MeshError(tr("Pick the faces first (click them on the body)."))
    points, facets, found, lost = _picked_indices(mesh, picks)
    if not len(found):
        raise MeshError(tr("The picked faces are no longer on the body: pick them again."))
    if len(found) >= len(facets):
        raise MeshError(tr("That is every face of the body: use Delete on the body instead."))
    import numpy as np

    keep = np.ones(len(facets), dtype=bool)
    keep[found] = False
    return points, facets, keep, lost


def delete_faces_mesh(mesh, picks):
    """Delete (Direct Edit): the picked faces removed, the hole they leave left open."""
    points, facets, kept, lost = _without_picked(mesh, picks)
    return from_topology(*core.compact(points, facets[kept])), lost


FILL_VERSION = 2  # what a new Erase and Fill step computes (mesh_edit_core.patched: even)


def erase_fill_mesh(mesh, picks, fill="Uniform", density=core.ERASE_DENSITY, version=FILL_VERSION):
    """Erase and Fill: the picked faces removed and the gap they leave closed (Minimal: no
    new points; Uniform: even triangles, finer with a higher Density). Holes the body had
    before stay as they were."""
    points, facets, kept, lost = _without_picked(mesh, picks)
    mean = _volume_and_area(points, facets[kept])[1] / kept.sum() if fill == "Uniform" else None
    even = version >= 2 and fill == "Uniform"

    def made(even):
        return from_topology(*aside(
            lambda report: edit_core.patched(points, facets, kept, fill, density, mean, even, report)
        )[:2])

    result = made(even)
    if even and is_closed(mesh) and not is_closed(result):
        result = made(False)
    _orient_outward(result)
    return result, lost


GROUPS_VERSION = 2  # what a new Generate Face Groups step computes (face_groups_of)
# Accurate stops looking for round surfaces after this many reports of the fitting (200 tried
# faces each; about half a minute): a noisy scan of 100,000 faces has next to none
FITTING_REPORTS = 200


def face_groups_of(
    mesh,
    method="Fast",
    angle=core.ANGLE_THRESHOLD,
    min_size=core.MIN_GROUP_SIZE,
    tolerance=core.BOUNDARY_TOLERANCE,
    version=GROUPS_VERSION,
):
    """Generate Face Groups: one group number per face. Fast: faces whose normals turn less
    than `angle` share a group; Accurate: faces fitting one plane, cylinder, cone, sphere or
    torus (within `tolerance` of the body's size) share a group, the rest by angle. Version 2
    (from 2026-12-21) finds them as Convert Mesh does (mesh_fit_core); version 1, FreeCAD's
    search (a hole in several strips, no balls, minutes for a fine one), is kept for steps
    saved before: later steps know their groups by number."""
    points, facets = _arrays(mesh) if method != "Accurate" else topology(mesh)
    if method == "Accurate":
        deviation = max(float(tolerance), 1e-6) * size_of(mesh)
        found = _fitted_groups(points, facets, deviation) if version >= 2 else None
        groups, number = found or _segment_groups(
            mesh, len(facets), deviation, ("Plane",) if version >= 2 else ("Plane", "Cylinder", "Sphere")
        )
        rest = [i for i, g in enumerate(groups) if g < 0]
        if rest:
            sub = core.face_groups(points, [facets[i] for i in rest], angle, 0.0)
            for i, g in zip(rest, sub):
                groups[i] = number + g
        return _renumber(groups, points, facets)
    return aside(lambda _report: core.face_groups(points, facets, angle, min_size))


def _fitted_groups(points, facets, deviation):
    """([group or -1 per face], how many groups) of the surfaces Convert Mesh's fitting finds, or
    None when it fails or finds too little for the time it takes."""
    from . import mesh_fit_core
    from .mesh_boolean_core import Cancelled as Stopped

    def work(report):
        reports = [0]

        def progress(_fraction):
            reports[0] += 1
            report(min(0.95, 0.5 + 0.45 * reports[0] / FITTING_REPORTS))
            return reports[0] <= FITTING_REPORTS

        # (its flat pieces found at the fine tolerance of Convert Mesh, and the default
        # Boundary Tolerance is the fitting's own, 5e-5 of the size: with a looser one a ball
        # was taken for many strips of cylinders)
        report(0.1)
        fine = mesh_fit_core.Mesh(points, facets, None, 1e-4)
        report(0.5)
        return mesh_fit_core.segment(fine, None, 0.05 * deviation, progress)

    try:
        region, models, _tol, _mesh = aside(work)
    except Stopped:
        raise
    except mesh_fit_core.Cancelled:
        log("Generate Face Groups: too rough for round surfaces; flat areas and angles only")
        return None
    except Exception as exc:
        log("Generate Face Groups: the surfaces could not be fitted (%s)" % exc)
        return None
    number, count = {}, 0
    for r, model in enumerate(models):
        if model is not None:
            number[r] = count
            count += 1
    return [number.get(r, -1) for r in region.tolist()], count


def _segment_groups(mesh, count, deviation, surfaces):
    """_fitted_groups by FreeCAD's own search."""
    groups = [-1] * count
    number = 0
    for surface in surfaces:
        try:
            segments = mesh.getSegmentsOfType(surface, deviation, 3)
        except Exception:
            segments = []
        for segment in segments:
            free = [i for i in segment if groups[i] < 0]
            if len(free) < 3:
                continue
            for i in free:
                groups[i] = number
            number += 1
    return groups, number


def _renumber(groups, points, facets):
    area = {}
    for i, g in enumerate(groups):
        area[g] = area.get(g, 0.0) + core.facet_area(points, facets[i])
    order = sorted(area, key=lambda g: (-area[g], g))
    number = {g: n for n, g in enumerate(order)}
    return [number[g] for g in groups]


def tessellate_shape(shape, surface, normal_degrees, max_edge=0.0):
    """Tessellate: the triangles of a solid's faces (FreeCAD's mesher), one face group per
    face of the solid; with a Maximum Edge Length, longer edges are split (cracks never
    open: both faces on an edge split together)."""
    from . import whole_mesh

    if shape is None or shape.isNull() or not shape.Faces:
        raise MeshError(tr("The body has no faces to tessellate."))
    if surface <= 0 or normal_degrees <= 0:
        raise MeshError(tr("Surface and Normal Deviation must be more than 0."))
    mesh = whole_mesh.of(shape, surface, math.radians(float(normal_degrees)), segments=True)
    groups = [0] * mesh.CountFacets
    for n in range(mesh.countSegments()):
        for i in mesh.getSegment(n):
            groups[i] = n
    if max_edge and max_edge > 0:
        points, facets = topology(mesh)
        points, facets, _done, groups = core.split_long_edges(
            points, facets, float(max_edge), tags=groups
        )
        mesh = from_topology(points, facets)
    return mesh, groups


# ----------------------------------------------------------------------------- the step object
def _add(obj, kind_, name, group, doc, value=None, hidden=False):
    if name in obj.PropertiesList:
        return False
    obj.addProperty(kind_, name, group, doc, 4 if hidden else 0)
    if value is not None:
        setattr(obj, name, value)
    return True


def _enum(obj, name, group, doc, values, default):
    if _add(obj, "App::PropertyEnumeration", name, group, doc):
        setattr(obj, name, list(values))
        setattr(obj, name, default)


def ensure_properties(obj, step_kind):
    """The properties of a step of this kind (added once; files from older Fission 180 get the
    missing ones when opened)."""
    # no-tr: begin (what a property is for: written into the design)
    group = KINDS.get(step_kind, ("", "Mesh"))[1] if step_kind in KINDS else "Mesh"
    if step_kind == PIECE:
        group = "Mesh"
    bodies.mark(obj, step_kind)
    _add(
        obj,
        "App::PropertyString",
        STEP_LABEL,
        "Base",
        "The step's own name in the timeline",
        hidden=True,
    )
    _add(obj, "App::PropertyPlacement", CONTAINER_AT, "Base",
         "Where the step's component stood when its picks and plane were set", hidden=True)
    if step_kind == "Tessellate":
        _add(obj, "App::PropertyLink", "Source", group, "The solid body it is made from")
    elif step_kind == "Lattice":
        _add(obj, "App::PropertyLink", "Source", group, "The body it fills")
    else:
        _add(obj, "App::PropertyLink", "Source", group, "The mesh body as the step before left it")
    _add(obj, "App::PropertyString", "StepInfo", group, "What the step did", hidden=True)
    _add(
        obj,
        "App::PropertyIntegerList",
        "FaceGroups",
        "Mesh",
        "Face group of each face",
        hidden=True,
    )
    _add(
        obj,
        "App::PropertyColorList",
        "FaceColors",
        "Mesh",
        "Colour of each face (face groups)",
        hidden=True,
    )
    if step_kind == "MeshRepair":
        _enum(
            obj,
            "RepairType",
            group,
            "Close Holes .. Rebuild",
            core.REPAIR_TYPES,
            core.DEFAULT_REPAIR,
        )
        _enum(
            obj,
            "RebuildType",
            group,
            "How Rebuild builds the surface",
            core.REBUILD_TYPES,
            core.DEFAULT_REBUILD,
        )
        _add(
            obj,
            "App::PropertyInteger",
            "Density",
            group,
            "Rebuild cells along the longest side",
            core.REBUILD_DENSITY[2],
        )
        _add(obj, "App::PropertyDistance", "Offset", group, "Rebuild Accurate: offset", 0.0)
    elif step_kind == "MeshRemesh":
        # (a step saved before 2026-12-18 has none: 1, FreeCAD's faces as they came, a round
        # body a little smaller; new steps are 2: on the original surface, the volume kept)
        _add(obj, "App::PropertyInteger", "RemeshVersion", group,
             "1: as FreeCAD made it, 2: on the original surface, volume kept", 1, hidden=True)
        _add(obj, "App::PropertyIntegerList", "Groups", group, "Face groups (none: every face)")
        _enum(obj, "RemeshType", group, "Adaptive or Uniform", core.REMESH_TYPES, "Adaptive")
        _add(obj, "App::PropertyFloat", "Density", group, "0 coarse .. 1 fine", core.REMESH_DENSITY)
        _add(
            obj,
            "App::PropertyFloat",
            "ShapePreservation",
            group,
            "0 .. 1 (Adaptive)",
            core.SHAPE_PRESERVATION,
        )
        _add(obj, "App::PropertyBool", "PreserveSharpEdges", group, "Keep sharp edges", False)
        _add(obj, "App::PropertyBool", "PreserveBoundaries", group, "Keep open edges", False)
    elif step_kind == "MeshReduce":
        # (a step saved before 2026-12-22 has none: 1, so the design looks as it did)
        _add(obj, "App::PropertyInteger", "ReduceVersion", group,
             "1: FreeCAD's decimation alone, 2: comes to the number asked for", 1, hidden=True)
        _add(obj, "App::PropertyIntegerList", "Groups", group, "Face groups (none: every face)")
        _enum(obj, "Target", group, "What the reduction aims for", core.REDUCE_TARGETS, "Tolerance")
        _add(
            obj,
            "App::PropertyLength",
            "Tolerance",
            group,
            "Largest deviation allowed",
            core.DEFAULT_TOLERANCE,
        )
        _add(
            obj,
            "App::PropertyFloat",
            "Proportion",
            group,
            "Percent of the faces kept",
            core.DEFAULT_PROPORTION,
        )
        _add(obj, "App::PropertyInteger", "FaceCount", group, "Faces kept", 0)
        _enum(obj, "ReduceType", group, "Adaptive or Uniform", core.REDUCE_TYPES, "Adaptive")
    elif step_kind == "MeshSmooth":
        _add(obj, "App::PropertyFloat", "Smoothness", group, "0 .. 1", core.DEFAULT_SMOOTHNESS)
        _add(obj, "App::PropertyIntegerList", "Groups", group, "Face groups (none: every face)")
        # (a step saved before 2026-12-18 has none: it comes back as 1, FreeCAD's smoothing,
        # which shrinks the body, so the design looks as it did; new steps are 2)
        _add(obj, "App::PropertyInteger", "SmoothVersion", group,
             "1: FreeCAD's smoothing (shrinks), 2: keeps the volume", 1, hidden=True)
    elif step_kind == "MeshDirectEdit":
        _add(obj, "App::PropertyStringList", "Edits", group, "The edits, in order (one per line)")
    elif step_kind == "MeshCreateFaceGroup":
        _add(obj, "App::PropertyVectorList", "Picks", group, "Centres of the faces of the group")
    elif step_kind == "MeshCombineFaceGroups":
        _add(obj, "App::PropertyVectorList", "Picks", group, "A face of each group joined")
    elif step_kind == "MeshScale":
        _enum(obj, "ScaleType", group, "The same in all directions, or not",
              core.SCALE_TYPES, "Uniform")
        _enum(obj, "About", group, "What stays in place", core.SCALE_ABOUT, core.SCALE_ABOUT[0])
        _add(obj, "App::PropertyFloat", "Factor", group, "Uniform: 2 is double the size", 1.0)
        for axis in "XYZ":
            _add(obj, "App::PropertyFloat", "Factor" + axis, group,
                 "Non Uniform: along " + axis, 1.0)
    elif step_kind == "MeshMove":
        _add(obj, "App::PropertyPlacement", "MoveBy", group, "The whole movement")
        _add(obj, "App::PropertyVector", "Pivot", group, "The point it turns about", hidden=True)
        _add(obj, "App::PropertyBool", "KeepBody", group, "Create Copy: the body stays too", False)
    elif step_kind == "MeshPlaneCut":
        _enum(obj, "CutType", group, "Trim, Split Body or Split Faces", core.CUT_TYPES, "Trim")
        _enum(obj, "FillType", group, "How the cut is closed", core.FILL_TYPES, core.DEFAULT_FILL)
        _add(obj, "App::PropertyBool", "Flip", group, "Remove the other side", False)
        _add(obj, "App::PropertyLinkSubGlobal", "Plane", group, "The plane or flat face it cuts at")
        _add(
            obj,
            "App::PropertyPlacement",
            "PlaneFrame",
            group,
            "The plane picked (kept when the plane is gone)",
            hidden=True,
        )
        _add(obj, "App::PropertyDistance", "Distance", group, "Offset from the picked plane", 0.0)
        _add(obj, "App::PropertyAngle", "AngleX", group, "Tilt about the plane's first axis", 0.0)
        _add(obj, "App::PropertyAngle", "AngleY", group, "Tilt about the plane's second axis", 0.0)
    elif step_kind == "MeshSeparate":
        _enum(
            obj,
            "SeparateType",
            group,
            "By shells or face groups",
            core.SEPARATE_TYPES,
            "Mesh Shells",
        )
        _add(obj, "App::PropertyIntegerList", "Groups", group, "Chosen face groups")
        _add(obj, "App::PropertyBool", "KeepBody", group, "Keep the original body too", False)
    elif step_kind == "MeshCombine":
        _add(obj, "App::PropertyLinkList", "Tools", group, "The tool bodies")
        _enum(
            obj,
            "Operation",
            group,
            "Join, Cut, Intersect or Merge",
            core.COMBINE_OPERATIONS,
            "Join",
        )
        _add(obj, "App::PropertyBool", "KeepTools", group, "Keep the tool bodies", False)
    elif step_kind == "MeshReverseNormal":
        _add(obj, "App::PropertyIntegerList", "Groups", group, "Face groups (none: every face)")
    elif step_kind == "MeshShell":
        _add(obj, "App::PropertyLength", "Thickness", group, "Wall thickness", core.DEFAULT_SHELL)
    elif step_kind in ("MeshEraseFill", "MeshDeleteFaces"):
        _add(obj, "App::PropertyVectorList", "Picks", group, "Centres of the picked faces")
        if step_kind == "MeshEraseFill":
            # (a step saved before 2026-12-22 has none: 1, so the design looks as it did)
            _add(obj, "App::PropertyInteger", "FillVersion", group,
                 "Uniform: 1: long triangles cut up, 2: even ones", 1, hidden=True)
            _enum(obj, "FillType", group, "Uniform or Minimal", core.ERASE_FILL_TYPES, "Uniform")
            _add(
                obj,
                "App::PropertyFloat",
                "Density",
                group,
                "0 coarse .. 1 fine",
                core.ERASE_DENSITY,
            )
    elif step_kind == "MeshFaceGroups":
        # (a step saved before 2026-12-21 has none: 1; new steps are 2)
        _add(obj, "App::PropertyInteger", "GroupsVersion", group,
             "Accurate: 1: FreeCAD's search, 2: Convert Mesh's fitting", 1, hidden=True)
        _enum(obj, "Method", group, "Fast or Accurate", core.FACE_GROUP_METHODS, "Fast")
        _add(
            obj,
            "App::PropertyAngle",
            "AngleThreshold",
            group,
            "Fast: angle between groups",
            core.ANGLE_THRESHOLD,
        )
        _add(
            obj,
            "App::PropertyFloat",
            "MinimumGroupSize",
            group,
            "Fast: fraction of the area",
            core.MIN_GROUP_SIZE,
        )
        _add(
            obj,
            "App::PropertyFloat",
            "BoundaryTolerance",
            group,
            "Accurate: fraction of the size",
            core.BOUNDARY_TOLERANCE,
        )
    elif step_kind == "Tessellate":
        _enum(
            obj,
            "Refinement",
            group,
            "Low, Medium, High or Custom",
            core.TESSELLATE_REFINEMENTS,
            "Medium",
        )
        _add(
            obj,
            "App::PropertyLength",
            "SurfaceDeviation",
            group,
            "Largest gap to the surface",
            0.0508,
        )
        _add(
            obj, "App::PropertyAngle", "NormalDeviation", group, "Largest angle between faces", 15.0
        )
        _add(obj, "App::PropertyLength", "MaximumEdgeLength", group, "0: no limit", 0.0)
    elif step_kind == "Lattice":
        lattice.ensure_properties(obj, group, _add, _enum)
    elif step_kind == PIECE:
        _add(obj, "App::PropertyInteger", "Index", group, "Which piece of its step", 0)
    # no-tr: end


class MeshStep:
    """Saved in files as "fission180.mesh.MeshStep": keep the class name and its properties."""

    def __init__(self, obj, step_kind):
        obj.Proxy = self
        ensure_properties(obj, step_kind)

    def onDocumentRestored(self, obj):
        try:
            ensure_properties(obj, kind(obj))
        except Exception as exc:
            warn("mesh step %s: %s" % (obj.Label, exc))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads

    def execute(self, obj):
        step_kind = kind(obj)
        try:
            rebase(obj)
            asked = _asked(obj, step_kind)
            if asked is not None and _cache(obj).get("done") == (asked, _mesh_state(obj)):
                return  # (OK after a preview, or a step touched for nothing: as it is)
            _cache(obj).pop("done", None)
            result, groups, info = compute(obj, step_kind)
            _set_result(obj, result)
            made = _cache(obj).pop("made", None)
            if made is not None:
                _cache(obj)["shown"] = (_mesh_state(obj),) + made
            _set_groups(obj, groups)
            _note(obj, "")
            if obj.StepInfo != (info or ""):
                obj.StepInfo = info or ""
            _cache(obj)["info"] = info or ""
            if asked is not None:
                _cache(obj)["done"] = (asked, _mesh_state(obj))
        except MeshError as exc:
            _pass_through(obj)
            _note(obj, str(exc))
            if obj.StepInfo:  # (it told of the result there was before)
                obj.StepInfo = ""
        except Exception as exc:  # an unexpected failure: say it, never break the recompute
            warn("%s: %s" % (obj.Label, exc))
            _pass_through(obj)
            _note(obj, tr("This step could not be computed ({error}).", error=str(exc)))


# what a step writes itself, and what has no part in its result
_NOT_ASKED = {
    "Mesh", "FaceGroups", "FaceColors", "StepInfo", "Label", "Label2", "Visibility", "Proxy",
    "ExpressionEngine", STEP_LABEL, WARNING, "Source", "Tools", "Plane", "DrainUp",
}


def _asked(obj, step_kind):
    """Everything a step's result comes from: its values, the bodies it reads (which mesh, where,
    their face groups) and where its component stands. The same again: the same result. None:
    always worked out (a solid's Tessellate, a piece, which only copies)."""
    if step_kind in ("Tessellate", PIECE):
        return None

    def plain(value):
        if hasattr(value, "toMatrix"):
            return tuple(value.toMatrix().A)
        if hasattr(value, "Value"):
            return float(value.Value)
        if isinstance(value, (list, tuple)):
            return tuple(plain(v) for v in value)
        if hasattr(value, "x") and hasattr(value, "z"):
            return (value.x, value.y, value.z)
        return value if isinstance(value, (str, int, float, bool, type(None))) else repr(value)

    def body(source):
        if step_kind == "Lattice":
            return lattice.source_stamp(obj), lattice.is_draft(obj)
        state = _mesh_state(source)
        if state is None:
            raise LookupError("meshes are not watched")  # no-tr
        return source.Name, state, plain(global_placement(source)), groups_stamp(source)

    try:
        values = tuple(
            (name, plain(getattr(obj, name)))
            for name in sorted(obj.PropertiesList)
            if name not in _NOT_ASKED
        )
        read = [obj.Source] + (list(obj.Tools) if step_kind == "MeshCombine" else [])
        return (
            values,
            tuple(body(o) for o in read),
            cut_plane(obj) if step_kind == "MeshPlaneCut" else None,
            plain(container_placement(obj)),
            bool(bodies.is_suppressed(obj)),
            held(obj),
            repr(pending(obj)),
        )
    except Exception:
        return None


def _note(obj, text):
    if not text and WARNING not in obj.PropertiesList:
        return
    _add(
        obj, "App::PropertyString", WARNING, "Base", "Why the timeline shows a warning", hidden=True  # no-tr
    )
    if getattr(obj, WARNING) != text:
        setattr(obj, WARNING, text)
    _cache(obj)["problem"] = text


def problem(obj):
    """Why the step could not be done ('' when it could)."""
    return _said(obj, "problem", getattr(obj, WARNING, "") if obj is not None else "")


def step_info(obj):
    """What the step did, in one line ('' when it could not be done)."""
    return _said(obj, "info", obj.StepInfo)


def _said(obj, key, saved):
    """`saved` (a text of a step, plain English as the design keeps it) with its translation: the text as the
    step made it in this session, or looked up."""
    made = (getattr(getattr(obj, "Proxy", None), "_cache", None) or {}).get(key) if saved else None
    return made if made == saved and saved else known_text(saved)


CONTAINER_AT = "ContainerAt"


def rebase(obj):
    """Every step works in design coordinates: the body where its component stands, the picked
    faces and the cut's plane where they were picked. When the component has moved since
    (ContainerAt: where it stood), they move with it: picks, edits and the plane of a step stay
    on the body. (A step of an older file has no ContainerAt: its numbers count in the
    component, as if it had never moved.)"""
    if not is_step(obj) or CONTAINER_AT not in obj.PropertiesList:
        return
    now, then = container_placement(obj), getattr(obj, CONTAINER_AT)
    if now.isSame(then, 1e-9):
        return
    move = now.multiply(then.inverse())
    if "Picks" in obj.PropertiesList and len(obj.Picks):
        obj.Picks = [move.multVec(p) for p in obj.Picks]
    if "PlaneFrame" in obj.PropertiesList:
        obj.PlaneFrame = move.multiply(obj.PlaneFrame)
    if "MoveBy" in obj.PropertiesList:
        obj.MoveBy = move.multiply(obj.MoveBy).multiply(move.inverse())
        obj.Pivot = move.multVec(obj.Pivot)
    if "Edits" in obj.PropertiesList and len(obj.Edits):
        import FreeCAD as App

        set_direct_edits(obj, [
            edit_core.moved(
                edit,
                lambda p: tuple(move.multVec(App.Vector(*p))),
                lambda v: tuple(move.Rotation.multVec(App.Vector(*v))),
            )
            for edit in direct_edits(obj)
        ])
    setattr(obj, CONTAINER_AT, now)


def _set_result(obj, mesh):
    """The step's triangles, worked out in design coordinates, as its component has them."""
    import FreeCAD as App

    container = container_placement(obj)
    if not container.isIdentity():
        mesh = mesh.copy()
        mesh.transform(container.inverse().toMatrix())
    placement = App.Placement(obj.Placement)
    obj.Mesh = mesh
    if not placement.isIdentity():
        obj.Placement = placement  # setting the triangles resets the placement


def _set_groups(obj, groups):
    if hasattr(groups, "tolist"):
        groups = groups.tolist()
    groups = list(groups) if groups and core.group_count(groups) > 1 else []
    if list(obj.FaceGroups) == groups and len(obj.FaceColors) == len(groups):
        return
    obj.FaceGroups = groups
    obj.FaceColors = [tuple(c) for c in core.group_colors(groups)] if groups else []


def _pass_through(obj):
    """A step that cannot be done shows the body as it was before it (Fusion skips a failed
    feature); a piece shows nothing."""
    import Mesh

    try:
        source = getattr(obj, "Source", None)
        if is_piece(obj) or source is None or not is_mesh(source):
            if is_piece(obj) and source is not None and obj.Mesh.CountFacets:
                return  # keep what it had: its step is only changing
            if kind(obj) == "Lattice":  # (a solid body it cannot fill: the body as it is)
                _set_result(obj, lattice.skin_mesh(obj))
                return
            _set_result(obj, Mesh.Mesh())
            return
        _set_result(obj, global_mesh(source))
        _set_groups(obj, list(getattr(source, "FaceGroups", []) or []))
    except Exception:
        pass


def source_mesh(obj):
    return global_mesh(_source_body(obj))


def _source_body(obj):
    source = getattr(obj, "Source", None)
    if source is None or not bodies.alive(source):
        raise MeshError(tr("Its mesh body is gone (deleted?): edit the step and pick a body."))
    if not is_mesh(source):
        raise MeshError(tr("{body} is not a mesh body.", body=source.Label))
    return source


def _source_groups(obj):
    source = getattr(obj, "Source", None)
    return list(getattr(source, "FaceGroups", []) or []) if source is not None else []


def held(obj):
    try:
        return _key(obj) in HOLD
    except Exception:
        return False


def hold(obj, on):
    """A dialog with Preview off: the step shows its body unchanged until OK."""
    key = _key(obj)
    if on:
        HOLD.add(key)
    else:
        HOLD.discard(key)


# About how long a step takes, in seconds for a million faces (measured 2026-12-22): one that takes
# over a second shows the progress window from the start (compute)
SECONDS_A_MILLION = {
    "MeshRepair": 6.0, "MeshRemesh": 12.0, "MeshReduce": 5.0, "MeshSmooth": 7.0, "MeshShell": 6.0,
    "MeshScale": 0.2, "MeshMove": 0.2, "MeshReverseNormal": 0.2, "MeshSeparate": 2.0, "MeshPlaneCut": 8.0,
    "MeshFaceGroups": 8.0, "MeshEraseFill": 5.0, "MeshDeleteFaces": 1.0, "MeshCreateFaceGroup": 5.0,
    "MeshCombineFaceGroups": 5.0, "MeshCombine": 1.0,
}
_RUNNING = [None]  # the progress of the step being worked out, or None


def tick(fraction):
    """How far the step being worked out is (0..1): moves the progress window, and stops the step
    here when Cancel or Esc was pressed in it."""
    if _RUNNING[0] is not None:
        _RUNNING[0](fraction)


def aside(work):
    """work(report) of plain numbers (no FreeCAD object in it): while a step's progress window is
    up, on a worker thread, so the window answers and Cancel counts at once."""
    running = _RUNNING[0]
    if running is None:
        return work(lambda _fraction: None)
    if not hasattr(running, "run"):
        return work(running)
    return running.run(work, leave=True)


def compute(obj, step_kind):
    """(result mesh, face groups or None, info text) of a step, with the progress window for one
    that takes long (never while Direct Edit follows the mouse)."""
    from .mesh_boolean_core import Cancelled

    source = getattr(obj, "Source", None)
    count = source.Mesh.CountFacets if step_kind != "Tessellate" and is_mesh(source) else 0
    seconds = 1e-6 * count * SECONDS_A_MILLION.get(step_kind, 0.0)
    if step_kind == "Lattice":
        seconds = lattice.seconds(obj) or 0.0
    if (
        PROGRESS is None or seconds < 1.0 or _RUNNING[0] is not None or held(obj)
        or bodies.is_suppressed(obj)
    ):
        return _compute(obj, step_kind)
    progress = None
    try:
        progress = PROGRESS()
        progress.title = trn(
            "{step}: {n} face...",
            "{step}: {n} faces...",
            count, n=format(count, ","), step=KINDS[step_kind][1],
        )
        if step_kind == "Lattice":
            progress.title = tr("Working out the lattice...")
        if hasattr(progress, "show"):
            progress.show()
    except Exception as exc:
        log("mesh: no progress shown (%s)" % exc)
    _RUNNING[0] = progress
    try:
        return _compute(obj, step_kind)
    except Cancelled:
        log("%s: cancelled" % KINDS[step_kind][1])
        # (also stopped after a change of an earlier step: then the design goes on without the lattice)
        raise MeshError(lattice.STOPPED if step_kind == "Lattice" else STOPPED)
    finally:
        _RUNNING[0] = None
        if progress is not None and hasattr(progress, "close"):
            progress.close()


def _compute(obj, step_kind):
    if step_kind == PIECE:
        return _piece(obj)
    if step_kind == "Tessellate":
        return _tessellate(obj)
    if step_kind == "Lattice":
        return lattice.compute(obj)
    if step_kind == "MeshDirectEdit" and not (bodies.is_suppressed(obj) or held(obj)):
        _source_body(obj)
        return _direct_edit(obj)
    source = source_mesh(obj)
    if bodies.is_suppressed(obj) or held(obj):
        return source, _source_groups(obj), ""
    before = source.CountFacets
    if step_kind == "MeshRepair":
        result, report = repair_mesh(
            source, obj.RepairType, obj.RebuildType, obj.Density, float(obj.Offset)
        )
        info = [tr("{before} -> {after} faces.", before="%d" % before, after="%d" % result.CountFacets), report["advice"]]
        gone = report.get("tiny_shells") or 0
        if gone:
            info.append(trn("{n} tiny loose piece removed.", "{n} tiny loose pieces removed.", gone))
        return result, None, tjoin(" ", info)
    if step_kind in ("MeshRemesh", "MeshReduce") and list(obj.Groups):
        groups = _source_groups(obj)
        if not groups:
            raise MeshError(GROUPS_GONE)
        if step_kind == "MeshRemesh":
            return remesh_groups(source, groups, list(obj.Groups), obj.RemeshType, obj.Density,
                                 obj.ShapePreservation, obj.PreserveSharpEdges,
                                 obj.PreserveBoundaries)
        return reduce_groups(source, groups, list(obj.Groups), obj.Target, float(obj.Tolerance),
                             obj.Proportion, obj.FaceCount or None, obj.ReduceType)
    if step_kind == "MeshRemesh":
        result = remesh_mesh(
            source,
            obj.RemeshType,
            obj.Density,
            obj.ShapePreservation,
            obj.PreserveSharpEdges,
            obj.PreserveBoundaries,
            int(getattr(obj, "RemeshVersion", 1) or 1),
        )
        return result, None, tr("{before} -> {after} faces", before="%d" % (before,), after="%d" % (result.CountFacets,))
    if step_kind == "MeshReduce":
        result = reduce_mesh(
            source,
            obj.Target,
            float(obj.Tolerance),
            obj.Proportion,
            obj.FaceCount or None,
            obj.ReduceType,
            int(getattr(obj, "ReduceVersion", 1) or 1),
        )
        numbers = {"before": "%d" % before, "after": "%d" % result.CountFacets}
        info = tr("{before} -> {after} faces", **numbers)
        wanted = core.reduce_target_count(before, obj.Target, obj.Proportion, obj.FaceCount or None)
        if wanted is not None and not near_count(result.CountFacets, wanted):
            if int(getattr(obj, "ReduceVersion", 1) or 1) == 1:
                info = tr("{before} -> {after} faces. {wanted} were asked for: a new Reduce comes nearer.",
                          wanted="%d" % wanted, **numbers)
            else:
                info = tr("{before} -> {after} faces. {wanted} were asked for: that would damage this body.",
                          wanted="%d" % wanted, **numbers)
        return result, None, info
    if step_kind == "MeshSmooth":
        groups = _source_groups(obj)
        chosen = list(getattr(obj, "Groups", []) or [])
        if chosen and groups:
            return smooth_groups(source, groups, chosen, obj.Smoothness)
        version = int(getattr(obj, "SmoothVersion", 1) or 1)
        return smooth_mesh(source, obj.Smoothness, version), groups, trn("{n} face", "{n} faces", before)
    if step_kind == "MeshScale":
        one = obj.ScaleType == "Uniform"
        factors = [obj.Factor] * 3 if one else [obj.FactorX, obj.FactorY, obj.FactorZ]
        result = scale_mesh(source, factors, obj.About, container_placement(obj))
        return result, _source_groups(obj), size_text(result.BoundBox)
    if step_kind == "MeshMove":
        if source.CountFacets == 0:
            raise MeshError(tr("The body has no faces to move."))
        result = source.copy()
        result.transform(obj.MoveBy.toMatrix())
        return result, _source_groups(obj), size_text(result.BoundBox)
    if step_kind == "MeshCreateFaceGroup":
        return _create_face_group(obj, source)
    if step_kind == "MeshCombineFaceGroups":
        return _combine_face_groups(obj, source)
    if step_kind == "MeshPlaneCut":
        origin, normal = cut_plane(obj)
        kept, other, groups = plane_cut_mesh(
            source, origin, normal, obj.CutType, obj.FillType, obj.Flip
        )
        cache = _cache(obj)
        cache["pieces"] = [kept, other] if other is not None else []
        cache["pieces_at"] = container_placement(obj)
        return kept, groups, tr("{before} -> {after} faces", before="%d" % (before,), after="%d" % (kept.CountFacets,))
    if step_kind == "MeshSeparate":
        parts = separate_mesh(source, obj.SeparateType, _source_groups(obj), list(obj.Groups))
        _cache(obj)["pieces"] = parts
        _cache(obj)["pieces_at"] = container_placement(obj)
        return parts[0], None, trn("{n} body", "{n} bodies", len(parts))
    if step_kind == "MeshCombine":
        tools = [global_mesh(t) for t in obj.Tools if is_mesh(t)]
        result = combine_meshes(source, tools, obj.Operation)
        return result, None, trn("{n} face", "{n} faces", result.CountFacets)
    if step_kind == "MeshReverseNormal":
        groups = _source_groups(obj)
        return reverse_mesh(source, groups, list(obj.Groups)), groups, trn("{n} face", "{n} faces", before)
    if step_kind == "MeshShell":
        result = shell_mesh(source, float(obj.Thickness))
        return result, None, trn("{n} face", "{n} faces", result.CountFacets)
    if step_kind == "MeshDeleteFaces":
        result, lost = delete_faces_mesh(source, list(obj.Picks))
        return result, None, _lost_note(before - result.CountFacets, lost)
    if step_kind == "MeshEraseFill":
        result, lost = erase_fill_mesh(source, list(obj.Picks), obj.FillType, obj.Density,
                                       int(getattr(obj, "FillVersion", 1) or 1))
        return result, None, _lost_note(len(obj.Picks) - lost, lost)
    if step_kind == "MeshFaceGroups":
        groups = face_groups_of(
            source,
            obj.Method,
            float(obj.AngleThreshold),
            obj.MinimumGroupSize,
            obj.BoundaryTolerance,
            int(getattr(obj, "GroupsVersion", 1) or 1),
        )
        return source, groups, trn("{n} face group", "{n} face groups", core.group_count(groups))
    raise MeshError(tr("Unknown mesh step: {step_kind}", step_kind=step_kind))


def _lost_note(done, lost):
    return _with_lost(trn("{n} face", "{n} faces", done), lost)


def _with_lost(text, lost):
    """`text` and, when there are any, how many of the picked faces the step did not find."""
    if not lost:
        return text
    return tjoin("; ", [text, trn(
        "{n} picked face is gone (the body changed before this step)",
        "{n} picked faces are gone (the body changed before this step)",
        lost,
    )])


def _cache(obj):
    proxy = obj.Proxy
    if not hasattr(proxy, "_cache"):
        proxy._cache = {}
    return proxy._cache


# ----------------------------------------------------------------------------- Direct Edit
def edit_state(mesh, groups=None):
    """The mesh_edit_core working copy of a mesh (and its face groups)."""
    points, facets = _arrays(mesh) if mesh.CountFacets >= core.MANY_FACETS else topology(mesh)
    return edit_core.EditState(points, facets, groups)


def state_mesh(state):
    return from_topology(state.points, state.facets)


FEW_POINTS = 50000  # moved at most to be set one by one in a copy of the mesh


def _changed_mesh(obj, state):
    """state_mesh of a step. When it has the faces the step shows already (a move being dragged,
    a smoothing, a face group) it is a copy of that mesh with the points set that moved: 40 ms
    for a million faces, where a new mesh takes half a second."""
    cache = _cache(obj)
    shown = cache.get("shown")
    cache["made"] = (state.facets, state.points) if state.many() else None
    if (
        shown is not None and state.many() and shown[1] is state.facets
        and shown[0] == _mesh_state(obj)
        and obj.Placement.isIdentity() and container_placement(obj).isIdentity()
    ):
        import FreeCAD as App
        import numpy as np

        moved = np.flatnonzero((shown[2] != state.points).any(axis=1))
        if len(moved) <= FEW_POINTS:
            mesh = obj.Mesh.copy()
            for index, point in zip(moved.tolist(), state.points[moved].tolist()):
                mesh.setPoint(index, App.Vector(*point))
            return mesh
    return state_mesh(state)


def direct_edits(obj):
    """The edits a Direct Edit step keeps (dicts), in order; unreadable lines left out."""
    found = []
    for text in list(getattr(obj, "Edits", []) or []):
        edit = edit_core.decode(text)
        if edit is not None:
            found.append(edit)
    return found


def set_direct_edits(obj, edits):
    texts = [edit_core.encode(e) for e in edits]
    if list(obj.Edits) != texts:
        obj.Edits = texts


def pending(obj):
    try:
        return PENDING.get(_key(obj))
    except Exception:
        return None


def set_pending(obj, edit):
    """The edit a Direct Edit dialog previews (None: none). The caller recomputes."""
    key = _key(obj)
    if edit is None:
        PENDING.pop(key, None)
    else:
        PENDING[key] = edit


def facing(mesh):
    """The first face's direction: turned faces (Reverse Normal, Repair) keep every count, the
    area and the box. (One face copied out: 1 ms on 204,000 faces, mesh.Facets 40.)"""
    if not mesh.CountFacets:
        return None  # (a new step's mesh is empty: asked for its first face FreeCAD crashes)
    try:
        n = mesh.meshFromSegment([0]).Facets[0].Normal
        return (round(n[0], 6), round(n[1], 6), round(n[2], 6))
    except Exception:
        return None


def _stamp(mesh, groups):
    box = mesh.BoundBox
    return (
        facing(mesh),
        mesh.CountFacets,
        mesh.CountPoints,
        round(mesh.Area, 9),
        round(box.XMin, 9),
        round(box.YMax, 9),
        round(box.ZMax, 9),
        hash(tuple(groups)) if groups else 0,
    )


def _source_stamp(obj, source):
    """What tells one state of what a step works on from another: `source`, or its body."""
    body = getattr(obj, "Source", None)
    if source is not None or body is None or not _health_watched():
        return _stamp(source_mesh(obj) if source is None else source, _source_groups(obj))
    placement = tuple(global_placement(body).toMatrix().A)
    return body.Name, mesh_stamp(body), groups_stamp(body), placement


def replayed(obj, source, edits):
    """(state after `edits`, faces lost, edits skipped) on the body as the step before leaves
    it (`source`; None: read when it is needed). The state after the last replay is kept, so a
    new edit (or a move being dragged) plays only what is new. The state handed back may be the
    kept one: copy it before changing it (_direct_edit does)."""
    stamp = _source_stamp(obj, source)
    texts = tuple(edit_core.encode(e) for e in edits)
    cache = _cache(obj)
    tried = cache.pop("tried", None)
    if tried is not None and tried[:2] == (stamp, texts):
        cache["direct"] = tried  # (try_edit played it already)
    kept = cache.get("direct")
    if kept is not None and kept[0] == stamp and texts == kept[1]:
        # nothing new to play (a move being dragged is the pending edit): the kept state
        # itself, not two copies of every point and face (27 ms at 204k faces)
        return kept[2], kept[3], list(kept[4])
    if kept is not None and kept[0] == stamp and texts[: len(kept[1])] == kept[1]:
        state, lost, skipped = kept[2].copy(), kept[3], list(kept[4])
        rest = edits[len(kept[1]) :]
        offset = len(kept[1])
    else:
        source = source_mesh(obj) if source is None else source
        state, lost, skipped = edit_state(source, _source_groups(obj)), 0, []
        rest = edits
        offset = 0
    more_lost, more_skipped = edit_core.replay(state, rest)
    lost += more_lost
    skipped += [offset + i for i in more_skipped]
    cache["direct"] = (stamp, texts, state.copy(), lost, list(skipped))
    return state, lost, skipped


def try_edit(obj, edit):
    """Plays one more edit on what a Direct Edit step shows. Raises MeshError, which says why,
    when it cannot be done. What it makes is kept: the step that then gets the edit has it."""
    edits = direct_edits(obj)
    state, lost, skipped = replayed(obj, None, edits)
    state = state.copy()
    lost += edit_core.apply(state, edit)
    texts = tuple(edit_core.encode(e) for e in edits + [edit])
    _cache(obj)["tried"] = (_source_stamp(obj, None), texts, state, lost, list(skipped))


def forget_edits(obj):
    """The Direct Edit dialog closed: the step's kept states go (a later change plays its edits
    again)."""
    for key in ("direct", "tried", "shown", "made"):
        _cache(obj).pop(key, None)


def _direct_edit(obj, source=None):
    edits = direct_edits(obj)
    state, lost, skipped = replayed(obj, source, edits)
    extra = pending(obj)
    if extra is not None:
        state = state.copy()
        try:
            edit_core.apply(state, extra)
        except MeshError:
            pass
    info = trn("{n} edit, {count} faces", "{n} edits, {count} faces", len(edits), count="%d" % (len(state.facets),))
    info = _with_lost(info, lost)
    if skipped:
        info = tjoin("; ", [info, trn("{n} edit could not be done any more", "{n} edits could not be done any more",
                                      len(skipped))])
    return _changed_mesh(obj, state), state.result_groups(), info


def _create_face_group(obj, source):
    picks = [tuple(p) for p in obj.Picks]
    if not picks:
        raise MeshError(tr("Pick the faces of the new face group (click them on the body)."))
    state = edit_state(source, _source_groups(obj))
    which, lost = state.find(picks)
    if not len(which):
        raise MeshError(tr("The picked faces are no longer on the body: pick them again."))
    edit_core.new_group(state, which)
    count = core.group_count(state.groups)
    info = tr("{faces} faces in the new face group, {groups} face groups", faces="%d" % (len(which),), groups="%d" % (count,))
    return source, state.result_groups(), _with_lost(info, lost)


def groups_at(state, picks):
    """The face group of the face under each pick, in pick order (picks lost left out)."""
    found = []
    for pick in picks:
        which, _lost = state.find([pick])
        if len(which):
            group = int(state.groups[which[0]])
            if group not in found:
                found.append(group)
    return found


def _combine_face_groups(obj, source):
    groups = _source_groups(obj)
    if core.group_count(groups) < 2:
        raise MeshError(
            tr("The body has no face groups to combine: PREPARE > Generate Face Groups first "
            "(or Create Face Group).")
        )
    state = edit_state(source, groups)
    chosen = groups_at(state, [tuple(p) for p in obj.Picks])
    joined = edit_core.combine_groups(state.facets, state.groups, chosen)
    joined = edit_core.renumber(joined)
    return (
        source,
        joined,
        trn(
            "{n} face group combined, {groups} face groups",
            "{n} face groups combined, {groups} face groups",
            len(chosen), groups="%d" % (core.group_count(joined),),
        ),
    )


def smooth_groups(mesh, groups, chosen, smoothness):
    """Smooth on face groups: only the faces of the chosen groups are smoothed, their rim
    stays where it is."""
    state = edit_state(mesh, groups)
    if state.many():
        import numpy as np

        which = np.flatnonzero(np.isin(state.groups, list(chosen)))
    else:
        wanted = set(chosen)
        which = [i for i, g in enumerate(state.groups) if g in wanted]
    if not len(which):
        raise MeshError(tr("The picked face groups are no longer on the body: pick them again."))
    edit_core.smooth_facets(state, which, smoothness)
    return state_mesh(state), state.result_groups(), trn("{n} face smoothed", "{n} faces smoothed", len(which))


def insert_before_rolled(step):
    """Fusion adds a new step at the history marker and the steps after it build on it:
    a mesh step made while the marker stands before a later step of the same body becomes
    what that later step works on. Returns the steps that now read `step`."""
    source = getattr(step, "Source", None)
    if source is None or kind(step) == "Tessellate":
        return []
    moved = []
    for user in list(source.InList):
        if user is step or not is_step(user) or kind(user) == "Tessellate":
            continue
        if not rolled_back(user):
            continue
        if getattr(user, "Source", None) is source:
            user.Source = step
            moved.append(user)
        elif kind(user) == "MeshCombine" and source in list(user.Tools):
            user.Tools = [step if t is source else t for t in user.Tools]
            moved.append(user)
    if moved:
        log(
            "%s goes in at the history marker: %s now build%s on it"
            % (step.Label, ", ".join(u.Name for u in moved), "s" if len(moved) == 1 else "")
        )
    return moved


def _piece(obj):
    """A body made beside a step's own: piece `Index` of that step."""
    step = getattr(obj, "Source", None)
    if step is None or not bodies.alive(step):
        raise MeshError(tr("The step that made this body is gone."))
    if bodies.is_suppressed(step) or bodies.is_suppressed(obj) or held(step):
        import Mesh

        return Mesh.Mesh(), None, ""
    if problem(step):
        # the step cannot be done: the body whole, as it was before it (the old halves stayed)
        import Mesh

        whole = int(obj.Index) == 0
        return (global_mesh(step.Source) if whole else Mesh.Mesh()), None, ""
    pieces = _cache(step).get("pieces")
    if pieces is None:
        try:
            compute(step, kind(step))
        except MeshError:
            pieces = []
        pieces = _cache(step).get("pieces") or []
    index = int(obj.Index)
    if index >= len(pieces) or pieces[index] is None:
        import Mesh

        return Mesh.Mesh(), None, tr("Its step makes no such piece any more.")
    piece = pieces[index].copy()
    now, then = container_placement(step), _cache(step).get("pieces_at")
    if then is not None and not now.isSame(then, 1e-9):  # (the component moved since)
        piece.transform(now.multiply(then.inverse()).toMatrix())
    return piece, None, trn("{n} face", "{n} faces", piece.CountFacets)


def _tessellate(obj):
    source = getattr(obj, "Source", None)
    if source is None or not bodies.alive(source):
        raise MeshError(tr("Its solid body is gone (deleted?)."))
    shape = bodies.global_shape(source)
    if shape.isNull() or not shape.Faces:
        raise MeshError(tr("{body} has no faces to tessellate.", body=source.Label))
    surface, normal = tessellate_values(
        obj.Refinement, float(obj.SurfaceDeviation), float(obj.NormalDeviation)
    )
    mesh, groups = tessellate_shape(shape, surface, normal, float(obj.MaximumEdgeLength))
    return mesh, groups, trn(
        "{n} face, {groups} face groups",
        "{n} faces, {groups} face groups",
        mesh.CountFacets, groups="%d" % (core.group_count(groups),),
    )


def tessellate_values(refinement, surface, normal):
    """(surface deviation mm, normal deviation degrees) of a refinement preset."""
    from . import export

    if refinement in export.REFINEMENT:
        return export.REFINEMENT[refinement]
    return surface, normal


# ----------------------------------------------------------------------------- the cut plane
def plane_frame_of(reference):
    """(origin, normal, x axis or None) of a picked plane in the design: an origin plane, a
    construction plane, or a flat face (at the face's centre). None when it is none of those
    (or gone)."""
    import FreeCAD as App
    import Part

    if not reference:
        return None
    obj, subs = reference
    if obj is None:
        return None
    sub = subs[0] if isinstance(subs, (list, tuple)) and subs else (subs or "")
    if sub and sub.split(".")[-1].startswith("Face"):
        try:
            face = Part.getShape(obj, sub, needSubElement=True)
            if face.isNull() or face.ShapeType != "Face":
                return None
            if face.Surface.TypeId != "Part::GeomPlane":
                return None
            u0, u1, v0, v1 = face.ParameterRange
            normal = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
            return (tuple(face.CenterOfMass), tuple(normal), None)
        except Exception:
            return None
    try:
        placement = obj.getGlobalPlacement()
    except Exception:
        placement = obj.Placement
    rot = placement.Rotation
    normal = rot.multVec(App.Vector(0, 0, 1))
    u = rot.multVec(App.Vector(1, 0, 0))
    return (tuple(placement.Base), tuple(normal), tuple(u))


def cut_frame(obj):
    """The placement of a Plane Cut's plane: the picked plane (or the one remembered when it
    is gone), moved Distance along its normal, turned AngleX about its X axis and then AngleY
    about its Y axis (the frames the dialog's arrow and turning balls use)."""
    frame = None
    try:
        frame = plane_frame_of(obj.Plane)
    except Exception:
        frame = None
    if frame is not None:
        origin, normal, u = frame
        placement = frame_placement(origin, normal, u)
        if not placement.isSame(obj.PlaneFrame, 1e-12):
            obj.PlaneFrame = placement
    else:
        placement = obj.PlaneFrame
    return tilted_frame(placement, float(obj.Distance), float(obj.AngleX), float(obj.AngleY))


def cut_plane(obj):
    """(origin, normal) of a Plane Cut; the normal points to the side Trim removes."""
    import FreeCAD as App

    frame = cut_frame(obj)
    return tuple(frame.Base), core.unit(tuple(frame.Rotation.multVec(App.Vector(0, 0, 1))))


def frame_placement(origin, normal, u=None):
    import FreeCAD as App

    n = core.unit(normal)
    if u is None or abs(core.dot(core.unit(u), n)) > 1e-6:
        u, v = core.plane_basis(n)
    else:
        u = core.unit(u)
        v = core.cross(n, u)
    rot = App.Rotation(App.Vector(*u), App.Vector(*v), App.Vector(*n), "ZXY")
    return App.Placement(App.Vector(*origin), rot)


def tilted_frame(placement, distance, angle_x, angle_y):
    import FreeCAD as App

    moved = placement.multiply(App.Placement(App.Vector(0, 0, distance), App.Rotation()))
    turned = moved.multiply(App.Placement(App.Vector(), App.Rotation(App.Vector(1, 0, 0), angle_x)))
    return turned.multiply(App.Placement(App.Vector(), App.Rotation(App.Vector(0, 1, 0), angle_y)))


# ----------------------------------------------------------------------------- the look
ICONS = {
    "MeshRepair": "mesh_repair",
    "MeshRemesh": "mesh_remesh",
    "MeshReduce": "mesh_reduce",
    "MeshSmooth": "mesh_smooth",
    "MeshScale": "scale",
    "MeshMove": "move",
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
    "Tessellate": "mesh_tessellate",
    "Lattice": "lattice",
    PIECE: "insert_mesh",
    LINKED_COPY: "insert_mesh",
}


class MeshStepView:
    """How a mesh step is drawn: like an inserted mesh. FreeCAD gives a Python mesh feature
    no display mode of its own (nothing was drawn), so this one names "Shaded". Saved in
    files as "fission180.mesh.MeshStepView": keep the name."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getDefaultDisplayMode(self):
        return "Shaded"

    def getIcon(self):
        try:
            from . import ui_icon_path

            return ui_icon_path(ICONS.get(kind(self.Object), "insert_mesh"))
        except Exception:
            return ""

    def doubleClicked(self, vobj):
        try:
            from . import taskui

            taskui.edit_object(vobj.Object)
        except Exception as exc:
            warn("could not edit %s: %s" % (vobj.Object.Label, exc))
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def attach_view(obj):
    """Give a new step its look (GUI only)."""
    try:
        import FreeCAD as App

        if App.GuiUp and obj.ViewObject is not None:
            MeshStepView(obj.ViewObject)
            _shaded(obj)
    except Exception as exc:
        warn("mesh step look: %s" % exc)


def _shaded(obj):
    """Shown without the triangles' edges (GUI only)."""
    view = getattr(obj, "ViewObject", None)
    try:
        if view is not None and view.DisplayMode != "Shaded":
            view.DisplayMode = "Shaded"
    except Exception as exc:
        warn("mesh step look: %s" % exc)


# ----------------------------------------------------------------------------- making steps
def _container_of(obj):
    try:
        from . import components

        return components.container_of(obj)
    except Exception:
        return None


def new_step(doc, step_kind, source, label=None):
    """A new step on the body `source` (a mesh body; for Tessellate a solid body), named after
    the body. Not yet computed."""
    import FreeCAD as App

    name = KINDS[step_kind][0] if step_kind in KINDS else "MeshPiece"
    obj = doc.addObject(STEP_TYPE, name)
    MeshStep(obj, step_kind)
    if step_kind == "MeshSmooth":
        obj.SmoothVersion = SMOOTH_VERSION
    if step_kind == "MeshRemesh":
        obj.RemeshVersion = REMESH_VERSION
    if step_kind == "MeshReduce":
        obj.ReduceVersion = REDUCE_VERSION
    if step_kind == "MeshEraseFill":
        obj.FillVersion = FILL_VERSION
    if step_kind == "MeshFaceGroups":
        obj.GroupsVersion = GROUPS_VERSION
    obj.Source = source
    obj.Label = label or (source.Label if source is not None else name)
    attach_view(obj)
    container = _container_of(source) if source is not None else None
    if container is not None and hasattr(container, "addObject"):
        try:
            container.addObject(obj)
        except Exception:
            pass
    setattr(obj, CONTAINER_AT, container_placement(obj))
    _copy_look(source, obj)
    if step_kind == "Lattice":
        _shaded(obj)  # (its many small triangles' edges would be all one sees)
    place_at_marker(obj)
    if App.GuiUp:
        log("%s step added to %s" % (KINDS.get(step_kind, (name, name))[1], obj.Label))
    return obj


def place_at_marker(obj):
    """A step made while the timeline is rolled back goes in at the history marker (Fusion),
    not after the steps the marker stands before (where it would be rolled back at once)."""
    try:
        from . import timeline_ops

        timeline_ops.place_root_step(obj)
    except Exception as exc:
        log("timeline: %s stays at the end (%s)" % (obj.Label, exc))


def new_piece(doc, step, index, label):
    obj = doc.addObject(STEP_TYPE, "MeshPiece")
    MeshStep(obj, PIECE)
    obj.Source = step
    obj.Index = int(index)
    obj.Label = label
    bodies.add_prop(obj, "App::PropertyString", "Fission180Role", "Base")
    obj.Fission180Role = PIECE  # a helper: the timeline lists its step, not it
    attach_view(obj)
    container = _container_of(step)
    if container is not None and hasattr(container, "addObject"):
        try:
            container.addObject(obj)
        except Exception:
            pass
    _copy_look(step, obj)
    return obj


def pieces_of(step):
    """The pieces a step made, in order."""
    if step is None:
        return []
    found = [o for o in step.InList if is_piece(o) and getattr(o, "Source", None) is step]
    return sorted(found, key=lambda o: int(o.Index))


def piece_label(body_name, index):
    return body_name if index == 0 else "%s (%d)" % (body_name, index + 1)


def set_piece_count(step, count, body_name):
    """Make the step have `count` pieces (made or removed as needed). Returns the pieces."""
    doc = step.Document
    pieces = pieces_of(step)
    for extra in pieces[count:]:
        try:
            doc.removeObject(extra.Name)
        except Exception:
            pass
    pieces = pieces[:count]
    for index in range(len(pieces), count):
        pieces.append(new_piece(doc, step, index, piece_label(body_name, index)))
    return pieces


COLOURS = {"on": True}  # Display Mesh Face Groups (mesh_groups_ui keeps the choice)


def _copy_look(source, obj):
    """A new step looks like the body it changes."""
    try:
        import FreeCAD as App

        if not App.GuiUp or source is None or source.ViewObject is None:
            return
        src, dst = source.ViewObject, obj.ViewObject
        if dst is None:
            return
        for prop in ("ShapeAppearance", "DisplayMode", "Transparency"):
            if prop in src.PropertiesList and prop in dst.PropertiesList:
                try:
                    setattr(dst, prop, getattr(src, prop))
                except Exception:
                    pass
    except Exception:
        pass


def apply_colours(obj):
    """Show the face groups in colour (GUI): one colour per group, plain when there is one or
    while Display Mesh Face Groups (Shift+F) is off."""
    try:
        import FreeCAD as App

        if (
            not App.GuiUp
            or obj.ViewObject is None
            or "Coloring" not in obj.ViewObject.PropertiesList
        ):
            return
        want = COLOURS["on"] and bool(list(getattr(obj, "FaceColors", []) or []))
        if want and len(obj.FaceColors) != obj.Mesh.CountFacets:
            want = False
        if bool(obj.ViewObject.Coloring) != want:
            obj.ViewObject.Coloring = want
        elif want:
            obj.ViewObject.Coloring = True  # new colours of the same size: draw them again
    except Exception:
        pass


# ----------------------------------------------------------------------------- bodies used up
def _used_up(step):
    k = kind(step)
    source = getattr(step, "Source", None)
    if k == PIECE:
        return [source] if source is not None else []
    if k in ("MeshSeparate", "MeshMove") and getattr(step, "KeepBody", False):
        return []
    found = [source] if source is not None else []
    if k == "MeshCombine" and not getattr(step, "KeepTools", False):
        found += [t for t in step.Tools if t is not None]
    return found


def register_consumers():
    for k in list(KINDS) + [PIECE]:
        bodies.CONSUMERS[k] = _used_up


# ----------------------------------------------------------------------------- body history
def history(obj):
    """The objects that make up a mesh body and nothing else (its steps back to its first),
    newest first: what deleting the body takes away."""
    if obj is None:
        return []
    doc = obj.Document
    chosen = [obj]
    names = {obj.Name}
    changed = True
    while changed:
        changed = False
        for item in list(chosen):
            for link in _links(item):
                if link is None or link.Name in names or not is_mesh(link):
                    continue
                users = [
                    u
                    for u in link.InList
                    if u.TypeId not in ("App::Part", "App::DocumentObjectGroup") and kind(u) != LINKED_COPY
                ]
                if all(u.Name in names for u in users):
                    chosen.append(link)
                    names.add(link.Name)
                    changed = True
    _ = doc
    return chosen


def _links(obj):
    found = []
    source = getattr(obj, "Source", None)
    if source is not None:
        found.append(source)
    if kind(obj) == "MeshCombine":
        found += [t for t in getattr(obj, "Tools", []) if t is not None]
    return found


def delete_body(obj):
    """Delete a mesh body with the steps that made only it (the caller's undo step). Other
    bodies of the same Separate stay: their step is not the deleted body's alone."""
    doc = obj.Document
    for item in history(obj):
        if doc.getObject(item.Name) is not None:
            doc.removeObject(item.Name)


def rename_body(obj, text):
    """Rename a mesh body: every step of its history carries its name."""
    text = (text or "").strip()
    if not text:
        return False
    for item in history(obj):
        if item.Label != text:
            item.Label = text
    return True


class _ChainWatch:
    """A step deleted from the middle of a body's history: the step after it reads the body
    from the step before it (Fusion recomputes the later features on what is left). Done in
    the delete's own undo step, before FreeCAD drops the links."""

    def slotDeletedObject(self, obj):
        try:
            doc = obj.Document
            if (
                doc is None
                or getattr(doc, "Transacting", False)
                or getattr(doc, "Restoring", False)
            ):
                return
            if not is_mesh(obj) and not is_step(obj):
                return
            before = getattr(obj, "Source", None) if is_step(obj) else None
            for user in list(obj.InList):
                if not is_step(user) or getattr(user, "Source", None) is not obj:
                    continue
                if before is not None and is_mesh(before):
                    user.Source = before
            for user in list(obj.InList):
                if kind(user) == "MeshCombine" and obj in user.Tools:
                    user.Tools = [t for t in user.Tools if t is not obj]
        except Exception as exc:
            warn("mesh history: %s" % exc)


_WATCH = {"observer": None}


def install_watch():
    import FreeCAD as App

    if _WATCH["observer"] is None:
        _WATCH["observer"] = _ChainWatch()
        App.addDocumentObserver(_WATCH["observer"])


# ----------------------------------------------------------------------------- the section sketch
def _near_plane(mesh, origin, normal, eps):
    """(points, facets) of the triangles the plane touches, as topology() gives them: a million
    triangles hold a few thousand of those, and the section looks at each one by one."""
    import numpy as np

    P, F = _arrays(mesh)
    if not len(F):
        return [], []
    n = np.asarray(core.unit(normal), dtype=float)
    dist = (P - np.asarray(origin, dtype=float)) @ n
    at = dist[F]
    chosen = F[(at.min(axis=1) <= 2.0 * eps) & (at.max(axis=1) >= -2.0 * eps)]
    used, back = np.unique(chosen, return_inverse=True)
    return [tuple(p) for p in P[used].tolist()], [
        tuple(f) for f in back.reshape(-1, 3).tolist()
    ]


def section_polylines(mesh, origin, normal, tolerance):
    """Where the plane cuts the mesh, as simplified polylines ([[points]], closed ones end
    where they start)."""
    eps = max(size_of(mesh) * 1e-7, 1e-9)  # STL corners are single precision
    points, facets = _near_plane(mesh, origin, normal, eps)
    segments = core.plane_section_segments(points, facets, origin, normal, eps)
    lines = []
    for pts in core.chain_segments(segments, max(eps * 10.0, 1e-9)):
        if len(pts) < 2:
            continue
        closed = core.length(core.sub(pts[0], pts[-1])) <= tolerance
        if closed:
            body = pts[:-1]
            simple = core.simplify_polyline(body, tolerance, closed=True)
            if len(simple) >= 3:
                lines.append(simple + [simple[0]])
        else:
            simple = core.simplify_polyline(pts, tolerance)
            if len(simple) >= 2:
                lines.append(simple)
    return lines


# role -> (normal, x axis): FreeCAD's origin planes (the XZ plane faces -Y), as the Plane Cut
# and Section Sketch dialogs draw them (mesh_cut_ui.ORIGIN_PLANES)
ORIGIN_PLANES = {
    "XY": ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
    "XZ": ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0)),
    "YZ": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
}


def origin_frame(role):
    """The placement of an origin plane (XY, XZ, YZ) the cut dialogs use."""
    normal, x_axis = ORIGIN_PLANES[role]
    return frame_placement((0.0, 0.0, 0.0), normal, x_axis)


def section_sketch(doc, body, body_obj, frame, reference=None):
    """Create Mesh Section Sketch without the window (mesh_cut_ui.make_section_sketch runs it
    for the dialog; the AI's mesh_section_sketch too): a sketch in `body` on the plane
    `frame` (attached to the picked plane or face, else to the body's origin plane of the
    same direction), holding the section of the mesh body `body_obj` as fixed lines."""
    import FreeCAD as App

    target = None
    if reference is not None:
        obj, subs = reference
        sub = subs[0] if subs else ""
        resolved = obj
        short = sub
        if sub and "." in sub:
            try:
                resolved = obj.getSubObject(sub.rsplit(".", 1)[0] + ".", retType=1) or obj
            except Exception:
                resolved = obj
            short = sub.rsplit(".", 1)[1]
        target = (resolved, short)
    else:
        normal = frame.Rotation.multVec(App.Vector(0, 0, 1))
        for role in ORIGIN_PLANES:
            if normal.isEqual(origin_frame(role).Rotation.multVec(App.Vector(0, 0, 1)), 1e-9):
                for feature in body.Origin.OriginFeatures:
                    if (getattr(feature, "Role", "") or feature.Name).startswith(role + "_Plane"):
                        target = (feature, "")
                break
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Label = "Mesh Section %s" % body_obj.Label
    if target is not None:
        sketch.AttachmentSupport = [target]
        sketch.MapMode = "FlatFace"
        doc.recompute()
        attached = sketch.getGlobalPlacement()
        sketch.AttachmentOffset = attached.inverse().multiply(frame)
    else:
        sketch.MapMode = "Deactivated"
        sketch.Placement = body.getGlobalPlacement().inverse().multiply(frame)
    doc.recompute()
    section_into_sketch(sketch, global_mesh(body_obj))
    doc.recompute()
    return sketch


def section_into_sketch(sketch, mesh, fixed=True):
    """Put the section of `mesh` by the sketch's plane into the sketch as lines (fixed, like
    an inserted drawing). Returns the number of lines."""
    import FreeCAD as App
    import Part
    import Sketcher

    placement = (
        sketch.getGlobalPlacement() if hasattr(sketch, "getGlobalPlacement") else sketch.Placement
    )
    origin = tuple(placement.Base)
    normal = tuple(placement.Rotation.multVec(App.Vector(0, 0, 1)))
    tolerance = max(size_of(mesh) * 2e-4, 1e-4)
    lines = section_polylines(mesh, origin, normal, tolerance)
    if not lines:
        raise MeshError(tr("The plane does not cut the body: move it onto the body."))
    inverse = placement.inverse()
    geometry = []
    for polyline in lines:
        local = [inverse.multVec(App.Vector(*p)) for p in polyline]
        for a, b in zip(local, local[1:]):
            a2, b2 = App.Vector(a.x, a.y, 0), App.Vector(b.x, b.y, 0)
            if (a2 - b2).Length > 1e-7:
                geometry.append(Part.LineSegment(a2, b2))
    first = sketch.GeometryCount
    sketch.addGeometry(geometry, False)
    if fixed:
        sketch.addConstraint(
            [Sketcher.Constraint("Block", first + i) for i in range(len(geometry))]
        )
    return len(geometry)


# ----------------------------------------------------------------------------- standing square
def stand(movement, pivot, name, place, normal):
    """`movement` (App.Placement) with the flat area at `place`, facing `normal` on the unmoved
    body, laid on the ground (name "flat") or turned square to X or Y ("side"). It turns about
    the pivot; "flat" then moves up or down until the area is at Z 0."""
    import FreeCAD as App
    import numpy as np

    from . import mesh_orient_core

    V = App.Vector
    facing = np.array(tuple(movement.Rotation.multVec(V(*map(float, normal)))))
    if name == "flat":
        turn = mesh_orient_core.lay_down(facing)
    else:
        turn = mesh_orient_core.square_up(facing)
    matrix = App.Matrix()
    for row in range(3):
        for column in range(3):
            setattr(matrix, "A%d%d" % (row + 1, column + 1), float(turn[row][column]))
    rotation = App.Placement(matrix).Rotation
    centre = movement.multVec(pivot)
    found = App.Placement(centre - rotation.multVec(centre), rotation).multiply(movement)
    if name == "flat":
        height = found.multVec(V(*map(float, place))).z
        found = App.Placement(found.Base - V(0, 0, height), found.Rotation)
    return found


# ----------------------------------------------------------------------------- export
def exportable(doc, names=None, shown_only=True):
    """Mesh bodies for Export / 3D Print: the shown ones, or those named."""
    found = []
    for obj in mesh_bodies(doc):
        if names is not None and obj.Name not in names:
            continue
        if names is None and shown_only and not bodies.on_screen(obj):
            continue
        if obj.Mesh.CountFacets:
            found.append(obj)
    return found


try:
    register_consumers()
except Exception:  # pragma: no cover - bodies needs FreeCAD
    pass
