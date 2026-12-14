# SPDX-License-Identifier: LGPL-2.1-or-later
"""The faster ways of the efficiency sweep (2026-12-14) give the same answers as the slow ways
they replaced, in real FreeCAD without a window. The slow ways are kept here, word for word,
as the reference. Fission180Tests/unit/test_faster_same_freecad.py runs it.

- Shell's arrows (shelling.arrow_spots): the rim's faces found by edge hash (S11-01).
- Minimum Radius' sharp inner edges (surface_analysis.sharp_concave_edges): faces by edge
  hash, the answer kept per shape (S14-05).
- Faces and solids counted, not listed (countElement) (S01-07, S14-14).
- The browser's note on a mesh body follows every change of its mesh (S08-13).
- Copies of components follow their source, only the ones whose inputs changed are built
  again (instances.follow, S07-01).
- A Direct Edit's replay hands back the kept state when nothing is new (S08-03).

    freecadcmd -c "from Fission180Tests.headless import faster_same_check as c; c.main()"
"""

import math

CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def _bad(text):
    print("[Fission 180] faster same BAD %s" % text, flush=True)


def _plate(nx, ny):
    import FreeCAD as App
    import Part

    box = Part.makeBox(200, 200, 20)
    cuts = [
        Part.makeBox(8, 12, 13, App.Vector(8 + i * 16, 8 + j * 24, 8))
        for i in range(nx)
        for j in range(ny)
    ]
    return box.cut(Part.makeCompound(cuts)).removeSplitter() if cuts else box


def _cup():
    import FreeCAD as App
    import Part

    outer = Part.makeCylinder(20, 30)
    return outer.cut(Part.makeCylinder(15, 30, App.Vector(0, 0, 5)))


def _rounded_block():
    """A block with a slot across its top, one outer edge rounded."""
    import FreeCAD as App
    import Part

    block = Part.makeBox(40, 30, 20).cut(Part.makeBox(20, 30, 10, App.Vector(10, 0, 10)))
    return block.makeFillet(2.0, [block.Edges[0]])


# -- Shell's arrows (S11-01) ---------------------------------------------------------------
def _old_arrow_spots(shape, names, options, toward=None):
    """shelling.arrow_spots before the edge hash (its face branch)."""
    from fission180 import shelling

    direction = options.get("direction", "inside")
    inside = direction in ("inside", "both")
    outside = direction in ("outside", "both")
    spots = []
    solid = shelling.solid_of(shape)
    opening = shape.getElement(names[0])
    best = None
    for edge in opening.Edges:
        for i, face in enumerate(solid.Faces, start=1):
            if "Face%d" % i in names or not any(e.isSame(edge) for e in face.Edges):
                continue
            for fraction in shelling.RIM_SPOTS:
                t = edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * fraction
                mid = edge.valueAt(t)
                try:
                    wall = shelling._normal_at(face, mid)
                    up = shelling._normal_at(opening, mid)
                except Exception:
                    continue
                if wall.Length < 0.5 or up.Length < 0.5:
                    continue
                score = wall.dot(toward) if toward is not None else 0.0
                if best is None or score > best[0] + 1e-9:
                    best = (score, mid, wall, up)
    if best is not None:
        _score, mid, wall, up = best
        if inside:
            spots.append({"what": "inside", "point": mid, "direction": -wall, "lift": up})
        if outside:
            spots.append({"what": "outside", "point": mid, "direction": wall, "lift": up})
    return spots


def _same_spots(a, b):
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if x["what"] != y["what"]:
            return False
        for key in ("point", "direction", "lift"):
            if (x[key] - y[key]).Length > 0.0:
                return False
    return True


@case
def shell_arrows_as_before():
    import FreeCAD as App

    from fission180 import shelling

    views = (None, App.Vector(0.3, -0.4, 0.86), App.Vector(-1, 0.2, -0.1))
    tried = 0
    for label, shape in (("box", _plate(0, 0)), ("4 pockets", _plate(2, 2)), ("cup", _cup())):
        count = len(shape.Faces)
        picks = [["Face%d" % i] for i in range(1, count + 1)] + [["Face1", "Face2"]]
        for names in picks:
            for direction in ("inside", "outside", "both"):
                for toward in views:
                    old = _old_arrow_spots(shape, names, {"direction": direction}, toward)
                    new = shelling.arrow_spots(shape, names, {"direction": direction}, toward)
                    tried += 1
                    if not _same_spots(old, new):
                        _bad("shell arrows on %s %s %s %s" % (label, names, direction, toward))
    if tried < 100:
        _bad("shell arrows: only %d cases" % tried)


# -- Minimum Radius' sharp inner edges (S14-05) ----------------------------------------------
def _old_sharp_edges(shape, crease_degrees=1.0):
    """surface_analysis.sharp_concave_edges before the edge hash."""
    import Part

    from fission180 import surface_analysis as sa

    if shape.isNull():
        return []
    faces = list(shape.Faces)
    size = max(shape.BoundBox.DiagonalLength, 1e-6)
    eps = size * 1e-4
    limit = math.cos(math.radians(crease_degrees))
    found = []
    for edge in shape.Edges:
        try:
            if edge.Length < eps:
                continue
            owners = [f for f in faces if any(e.isSame(edge) for e in f.Edges)]
            if len(owners) != 2:
                continue
            t = 0.5 * (edge.FirstParameter + edge.LastParameter)
            point = edge.valueAt(t)
            n1 = sa._face_normal_at(owners[0], point)
            n2 = sa._face_normal_at(owners[1], point)
            if n1 is None or n2 is None or n1.dot(n2) >= limit:
                continue
            tangent = edge.tangentAt(t)
            into = n1.cross(tangent)
            if into.Length < 1e-12:
                continue
            into.normalize()
            probe = Part.Vertex(point + into * (eps * 10.0))
            if owners[0].distToShape(probe)[0] > eps * 5.0:
                into = into * -1.0
            if n2.dot(into) > 1e-6:
                found.append(sa.polyline(edge, size))
        except Exception:
            continue
    return found


@case
def sharp_edges_as_before_and_kept():
    import FreeCAD as App

    from fission180 import surface_analysis as sa

    doc = App.newDocument("FasterSameSharp")
    try:
        owner = doc.addObject("Part::Feature", "Owner")
        shapes = (_plate(2, 2), _rounded_block(), _cup(), _plate(0, 0))
        for i, shape in enumerate(shapes):
            owner.Shape = shape
            for crease in (1.0, 30.0):
                old = _old_sharp_edges(owner.Shape, crease)
                new = sa.sharp_concave_edges(owner, crease)
                if new != old:
                    _bad(
                        "sharp edges of shape %d (crease %g): %d, before %d"
                        % (i, crease, len(new), len(old))
                    )
                again = sa.sharp_concave_edges(owner, crease)
                if again != old:
                    _bad("sharp edges of shape %d asked again differ" % i)
                if again:
                    again[0].append((1e9, 1e9, 1e9))  # a caller changing its answer
                    if sa.sharp_concave_edges(owner, crease) != old:
                        _bad("a changed answer changed the kept one (shape %d)" % i)
        if not _old_sharp_edges(shapes[0]):
            _bad("the pocketed plate has no sharp inner edges: the check checks nothing")
        # the same owner with another shape: not the kept answer
        owner.Shape = shapes[0]
        first = sa.sharp_concave_edges(owner)
        owner.Shape = shapes[3]
        if sa.sharp_concave_edges(owner) != _old_sharp_edges(shapes[3]):
            _bad("a new shape got the old shape's sharp edges")
        if first == _old_sharp_edges(shapes[3]):
            _bad("the two shapes have the same sharp edges: the check checks nothing")
    finally:
        App.closeDocument(doc.Name)


# -- counted, not listed (S01-07, S14-14) ------------------------------------------------------
@case
def counts_as_lists():
    import Part

    shapes = [
        _plate(2, 2),
        _cup(),
        Part.makeCompound([_plate(0, 0), _cup()]),
        _plate(0, 0).Shells[0],
        Part.makeCompound([_plate(0, 0).Faces[0], _plate(0, 0).Faces[1]]),
        Part.makeCompound([]),
        Part.makeCompound([_cup(), _cup()]),  # the same solid twice
    ]
    for i, shape in enumerate(shapes):
        for kind, listed in (("Face", shape.Faces), ("Solid", shape.Solids)):
            if shape.countElement(kind) != len(listed):
                _bad(
                    "shape %d: countElement(%s) %d, listed %d"
                    % (i, kind, shape.countElement(kind), len(listed))
                )


# -- the browser's note on a mesh body (S08-13) ---------------------------------------------------
@case
def mesh_note_follows_the_mesh():
    import FreeCAD as App
    import Mesh

    from fission180 import mesh

    def flipped(m):
        points, facets = m.Topology
        return Mesh.Mesh((points, [(a, c, b) for a, b, c in facets]))

    def holed(m):
        points, facets = m.Topology
        return Mesh.Mesh((points, [tuple(f) for f in facets[1:]]))

    def note(obj):
        found = mesh.browser_note(obj)
        return found[1] if found else None

    closed = Mesh.createBox(10, 10, 10)
    name = "FasterSameMesh"
    doc = App.newDocument(name)
    try:
        obj = doc.addObject("Mesh::Feature", "Mesh")
        obj.Mesh = closed
        if note(obj) is not None:
            _bad("a closed box is flagged: %s" % note(obj))
        obj.Mesh = flipped(closed)  # the same counts and area
        if "Inside out" not in str(note(obj)):
            _bad("the box turned inside out is not flagged: %s" % note(obj))
        obj.Mesh = holed(closed)
        if "Not closed" not in str(note(obj)):
            _bad("the box with a hole is not flagged: %s" % note(obj))
        obj.Mesh = closed
        if note(obj) is not None:
            _bad("the box closed again stays flagged: %s" % note(obj))
        # undo and redo of a mesh change
        doc.UndoMode = 1
        doc.openTransaction("flip")
        obj.Mesh = flipped(closed)
        doc.commitTransaction()
        if "Inside out" not in str(note(obj)):
            _bad("flipped in a transaction: %s" % note(obj))
        doc.undo()
        if note(obj) is not None:
            _bad("after undo (closed again): %s" % note(obj))
        doc.redo()
        if "Inside out" not in str(note(obj)):
            _bad("after redo (inside out again): %s" % note(obj))
        # deleted and made again under the same name
        doc.removeObject("Mesh")
        again = doc.addObject("Mesh::Feature", "Mesh")
        again.Mesh = closed
        if again.Name != "Mesh" or note(again) is not None:
            _bad("a new closed mesh of the same name: %s %s" % (again.Name, note(again)))
    finally:
        App.closeDocument(doc.Name)
    doc = App.newDocument(name)  # the same name: a new design
    try:
        obj = doc.addObject("Mesh::Feature", "Mesh")
        obj.Mesh = holed(closed)
        if "Not closed" not in str(note(obj)):
            _bad("a new design of the same name has the old note: %s" % note(obj))
    finally:
        App.closeDocument(doc.Name)


# -- copies of components follow their source (S07-01) ----------------------------------------
def _block(body, name, size):
    import FreeCAD as App
    import Part

    V = App.Vector
    sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(size, 0, 0), V(size, size / 2.0, 0), V(0, size / 2.0, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", name + "Pad")
    pad.Profile = sketch
    pad.Length = 5
    body.Tip = pad
    return pad


def _global_box(feature):
    from fission180 import instances

    body = instances.copy_body(feature)
    shape = feature.Shape.copy()
    if body is not None:
        shape.transformShape(body.getGlobalPlacement().toMatrix(), True)
    b = shape.BoundBox
    return tuple(round(v, 6) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax))


@case
def copies_follow_as_touching_all():
    import FreeCAD as App

    from fission180 import components, instances

    V = App.Vector
    doc = App.newDocument("FasterSameCopies")
    try:
        arm = components.new_component(doc, "Arm")
        finger = components.new_component(doc, "Finger", arm)
        finger.Placement = App.Placement(V(30, 0, 0), App.Rotation())
        _block(components.new_body_in(doc, arm), "Base", 20)
        _block(components.new_body_in(doc, finger), "Tip", 10)
        doc.recompute()
        copy = instances.make_instance(arm, placement=App.Placement(V(0, 100, 0), App.Rotation()))
        doc.recompute()
        features = instances.copy_features(copy)
        if len(features) != 2:
            _bad("the copy of the arm has %d copy features, not 2" % len(features))
            return
        instances.follow(doc)  # every copy built from its inputs once
        built = {f.Name: f.Proxy._built_from for f, _b in features}
        if any(v is None for v in built.values()):
            _bad("a copy has no record of what it was built from")
        # nothing moved: nothing built again
        instances.follow(doc)
        rebuilt = [f.Name for f, _b in features if f.Proxy._built_from is not built[f.Name]]
        if rebuilt:
            _bad("nothing moved, yet built again: %s" % rebuilt)
        # the finger moved inside the arm without a recompute (a Motion Study frame)
        boxes = []
        for angle in (20.0, 45.0, -30.0):
            finger.Placement = App.Placement(V(30, 0, 0), App.Rotation(V(0, 0, 1), angle))
            # only the finger's copy is out of date (follow touches it; FreeCAD may build
            # others again by itself: the arm holds the finger)
            stale = [f.Name for f, _b in features if not instances._up_to_date(f)]
            moved = [f.Name for f, _b in features if f.Source.getParentGeoFeatureGroup() is finger]
            if stale != moved:
                _bad("turned %g: out of date %s, not only the finger's %s" % (angle, stale, moved))
            instances.follow(doc)
            fast = {f.Name: _global_box(f) for f, _b in features}
            for feature, _body in features:  # the old way: every copy built again
                feature.touch()
            doc.recompute()
            every = {f.Name: _global_box(f) for f, _b in features}
            if fast != every:
                _bad("turned %g: copies %s, touching all %s" % (angle, fast, every))
            if not all(instances._up_to_date(f) for f, _b in features):
                _bad("turned %g: a copy is out of date after follow" % angle)
            boxes.append(fast[moved[0]] if moved else None)
        if len(set(boxes)) != 3:
            _bad("the finger's copy did not move with the finger: %s" % boxes)
    finally:
        App.closeDocument(doc.Name)


# -- Direct Edit's replay (S08-03) --------------------------------------------------------------
class _Step:
    """What mesh._direct_edit reads of a Direct Edit step."""

    class _Doc:
        Name = "FasterSameDirect"

    Document = _Doc()
    Name = "DirectEdit"
    Source = None

    def __init__(self):
        self.Proxy = type("Proxy", (), {})()
        self.Edits = []


@case
def direct_edit_replay_as_before():
    import Mesh

    from fission180 import mesh
    from fission180 import mesh_edit_core as edit_core

    source = Mesh.createSphere(10.0, 24)
    first = mesh.edit_state(source)
    picks = first.centres([0, 1, 2, 40])
    edits = [
        {"op": "move", "picks": picks[:2], "vector": [0.0, 0.0, 1.5]},
        {"op": "delete", "picks": picks[3:]},
    ]
    step = _Step()
    step.Edits = [edit_core.encode(e) for e in edits]
    drag = {"op": "move", "picks": first.centres([100, 101]), "vector": [0.5, 0.0, 0.0]}

    def reference(with_drag):
        """The old way: every edit played on a new copy of the body."""
        state = mesh.edit_state(source)
        edit_core.replay(state, list(edits) + ([drag] if with_drag else []))
        return mesh.state_mesh(state)

    def topology(m):
        points, facets = m.Topology
        return [tuple(p) for p in points], [tuple(f) for f in facets]

    try:
        for round_ in range(3):
            result, _groups, _info = mesh._direct_edit(step, source)
            if topology(result) != topology(reference(False)):
                _bad("Direct Edit without a drag, round %d" % round_)
            mesh.set_pending(step, drag)
            result, _groups, _info = mesh._direct_edit(step, source)
            mesh.set_pending(step, None)
            if topology(result) != topology(reference(True)):
                _bad("Direct Edit with a move being dragged, round %d" % round_)
        if topology(reference(True)) == topology(reference(False)):
            _bad("the drag changes nothing: the check checks nothing")
        kept = mesh._cache(step)["direct"][2]
        state, _lost, _skipped = mesh.replayed(step, source, mesh.direct_edits(step))
        if state is not kept:
            _bad("nothing new: the kept state was copied")
    finally:
        mesh.set_pending(step, None)


def main():
    done = 0
    for fn in CASES:
        try:
            fn()
            done += 1
        except Exception as exc:
            import traceback

            _bad("%s raised %s\n%s" % (fn.__name__, exc, traceback.format_exc()))
    print("[Fission 180] faster same done %d" % done, flush=True)
