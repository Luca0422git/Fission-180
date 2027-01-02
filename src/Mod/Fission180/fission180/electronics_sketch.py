# SPDX-License-Identifier: LGPL-2.1-or-later
"""The board's outline follows a sketch of the design, and the sketch follows the outline. No Qt.

    link(obj, sketch)       Create Associative PCB: the sketch's closed curves are the board's edge, inner ones cut-outs
    copy(obj, sketch)       Create Independent PCB: the same once, without a link
    unlink(obj)             the outline stays as it is and is the board's own again
    linked(obj)             the sketch, or None
    sketch_of_face(...)     a face's edges as a new sketch

The sketch's own X and Y are the board's (y up there, down on the board), its origin is the board point Link3D.origin, and a
3D board made from it lies on the sketch's plane: a sketch on any plane, seen from its front, never comes out mirrored.

Each curve is one drawn thing on Edge.Cuts, whose uid is worked out from the curve's own number in the sketch (which it
keeps when others are deleted): so the outline keeps what hangs on it, and an edit on the board finds its curve.

Sketch -> board: when an undo step in which the sketch changed is closed, the outline is taken over in the same step (a
sketch that is open for a moment is left until it is closed again). Board -> sketch: in the same step too (electronics.follow):
the changed curves are held where the board has them, the others and the dimensions follow; what the sketch cannot do
(a dimension with a formula, a constraint, a curve used by a later step) refuses the edit and says why."""

import math
import uuid

import FreeCAD as App

from . import electronics, electronics_board3d, log, sketch_geometry, warn
from .ecad import board_ops, model, outline
from .i18n import tjoin, tr

MM = 1e6
EDGE = "Edge.Cuts"
NAMESPACE = uuid.UUID("5f0b6c1e-3c1e-4f5e-9a53-0d6a3c3b8e11")
UIDS = "outline_uids"  # in Link3D.options: the drawn things that came from the sketch
SIZES = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")
CLOSE = 2e-6  # mm


class OutlineError(electronics.ElectronicsError):
    pass


def is_sketch(obj):
    return obj is not None and obj.isDerivedFrom("Sketcher::SketchObject")


ID = "outline_id"  # in Link3D.options: the sketch's own number in the document, which no other gets


def sketch_in(doc, design):
    """The sketch the outline follows, or None. FreeCAD gives the name of a deleted sketch to the next one somebody draws: that
    one is not the outline."""
    sketch = doc.getObject(design.link.outline) if design.link.outline else None
    return sketch if is_sketch(sketch) and design.link.options.get(ID, sketch.ID) == sketch.ID else None


def linked(obj):
    return sketch_in(obj.Document, electronics.read(obj))


# ---------------------------------------------------------------------------------------------- reading a sketch
def _uid(sketch, number, part=0):
    return str(uuid.uuid5(NAMESPACE, "%s/%s/%s" % (sketch.Name, number, part)))


def _number(sketch, index):
    try:
        return sketch.getGeometryId(index)
    except Exception:
        return index


def _simple(geo):
    """A sketch curve as pieces in mm: lines, arcs and circles as they are, anything else as arcs within 5 micrometres."""
    kind = geo.TypeId
    if kind == "Part::GeomPoint":
        return []
    if kind == "Part::GeomLineSegment":
        return [("line", geo.StartPoint, geo.EndPoint)]
    if kind == "Part::GeomArcOfCircle":
        return [("arc", geo.StartPoint, geo.value((geo.FirstParameter + geo.LastParameter) / 2), geo.EndPoint)]
    if kind == "Part::GeomCircle":
        return [("circle", geo.Center, geo.value(0.0))]
    curve = geo.toNurbs() if hasattr(geo, "toNurbs") else geo
    out = []
    for one in curve.toBiArcs(0.005):
        if one.TypeId == "Part::GeomLineSegment" or not hasattr(one, "Radius"):
            out.append(("line", one.StartPoint, one.EndPoint))
        else:
            out.append(("arc", one.StartPoint, one.value((one.FirstParameter + one.LastParameter) / 2), one.EndPoint))
    return out


def curves_of(sketch):
    """[(uid, curve's index, piece in mm, whether it is that curve as a whole)] of the sketch's real curves."""
    out = []
    for index, geo in enumerate(sketch.Geometry):
        if sketch.getConstruction(index):
            continue
        pieces = _simple(geo)
        number = _number(sketch, index)
        for part, piece in enumerate(pieces):
            whole = len(pieces) == 1 and geo.TypeId in ("Part::GeomLineSegment", "Part::GeomArcOfCircle", "Part::GeomCircle")
            out.append((_uid(sketch, number, part), index, piece, whole))
    return out


def _to_board(design, v):
    ox, oy = design.link.origin
    return ox + round(v.x * MM), oy - round(v.y * MM)


def _to_sketch(design, p):
    ox, oy = design.link.origin
    return App.Vector((p[0] - ox) / MM, (oy - p[1]) / MM, 0)


def graphics_of(design, sketch):
    out = []
    for uid, _index, piece, _whole in curves_of(sketch):
        pts = [_to_board(design, v) for v in piece[1:]]
        kind = piece[0]
        if kind == "arc" and board_ops.arc_circle(*pts) is None:
            kind, pts = "line", [pts[0], pts[2]]
        if pts[0] != pts[-1] or kind == "circle":
            out.append(model.Graphic(kind, pts, 50_000, layer=EDGE, uid=uid))
    return out


def problem(sketch):
    """Why this sketch cannot be a board's outline ("" when it can)."""
    if not is_sketch(sketch):
        return tr("Pick a sketch with a closed outline.")
    test = model.new_design()
    made = graphics_of(test, sketch)
    if not made:
        return tr("The sketch {sketch} has no lines yet (construction lines do not count).", sketch=sketch.Label)
    why = outline.problem(model.Board(graphics=made))
    if not why and any(not one.closed for one in outline.loops(model.Board(graphics=made))):
        why = tr("It is not closed.")
    if why:
        return tr("The sketch {sketch} is no board outline: {why}", sketch=sketch.Label, why=why)
    return ""


# ------------------------------------------------------------------------------------------- sketch -> board
def _take(design, sketch):
    """The outline as the sketch has it. -> whether anything changed; raises OutlineError when it is no outline."""
    why = problem(sketch)
    if why:
        raise OutlineError(why)
    made = graphics_of(design, sketch)
    old = set(design.link.options.get(UIDS, ()))
    before = {one.uid: one for one in design.board.graphics if one.layer == EDGE}
    same = old == {one.uid for one in made} and all(
        one.uid in before and before[one.uid].kind == one.kind and [tuple(p) for p in before[one.uid].points] == one.points for one in made
    )
    if same:
        return False
    for one in made:  # (its width stays)
        if one.uid in before:
            one.width = before[one.uid].width
    design.board.graphics[:] = [one for one in design.board.graphics if one.uid not in old and one.uid not in {m.uid for m in made}] + made
    design.link.options[UIDS] = sorted(one.uid for one in made)
    if design.link.outline == sketch.Name:
        design.link.options.setdefault(ID, sketch.ID)  # (a design of before it was kept)
    board_ops.stale(design)
    return True


def _place_new_board(obj, design, sketch):
    """A board that has no 3D board yet gets one on the sketch's plane."""
    if not design.link.component:
        if design.link.origin == [0, 0]:
            design.link.origin = [100_000_000, 100_000_000]  # (the board's own drawing starts at 0, 0: room on every side)
        part = electronics_board3d.board_component(obj, design)
        part.Placement = sketch.getGlobalPlacement()


def link(obj, sketch, name=tr("Create Associative PCB")):
    """The board's outline follows `sketch` from now on; a 3D board is made on the sketch's plane when there is none."""
    why = problem(sketch)
    if why:
        raise OutlineError(why)
    electronics_board3d.read_ahead(obj)
    watch()
    with electronics.edit(obj, name) as design:
        _place_new_board(obj, design, sketch)
        _clear(design)
        design.link.outline = sketch.Name
        design.link.options["sketch_label"], design.link.options[ID] = sketch.Label, sketch.ID
        design.link.options.pop(BEFORE, None)
        design.link.options.pop("%s_id" % BEFORE, None)
        _take(design, sketch)
    if App.GuiUp:
        electronics_board3d.paint(obj.Document)


def copy(obj, sketch, name=tr("Create Independent PCB")):
    """The board's outline is the sketch's as it is now; later changes of either leave the other alone."""
    why = problem(sketch)
    if why:
        raise OutlineError(why)
    electronics_board3d.read_ahead(obj)
    with electronics.edit(obj, name) as design:
        _place_new_board(obj, design, sketch)
        _clear(design)
        _take(design, sketch)
        _own(design)
    if App.GuiUp:
        electronics_board3d.paint(obj.Document)


def _clear(design):
    """What was the outline goes (cut-outs too: the sketch has them)."""
    design.link.outline = ""
    design.link.options.pop(UIDS, None)
    design.link.options.pop(ID, None)
    design.board.graphics[:] = [one for one in design.board.graphics if one.layer != EDGE]


BEFORE = "outline_before"  # (the sketch whose link was broken: before())


def _own(design):
    """The outline's things become the board's own: with uids of their own, so that a later link does not take them."""
    held = set(design.link.options.pop(UIDS, ()))
    for one in design.board.graphics:
        if one.uid in held:
            one.uid = model.new_uid()
    if design.link.outline:
        design.link.options[BEFORE] = design.link.outline
        design.link.options["%s_id" % BEFORE] = design.link.options.pop(ID, None)
    design.link.outline = ""
    design.link.options.pop("sketch_label", None)


def own(design):
    """For a copy of a design: its outline follows no sketch, and there is none to go back to."""
    _own(design)
    for key in (BEFORE, "%s_id" % BEFORE):
        design.link.options.pop(key, None)


def unlink(obj):
    with electronics.edit(obj, tr("Break Link to Sketch"), ["design", "board_graphics"]) as design:
        _own(design)


def before(obj):
    """The sketch the outline followed until its link was broken, when it is still there."""
    design = electronics.read(obj)
    sketch = obj.Document.getObject(design.link.options.get(BEFORE) or "") if not design.link.outline else None
    return sketch if is_sketch(sketch) and design.link.options.get("%s_id" % BEFORE) in (None, sketch.ID) else None


def link_again(obj):
    """The outline follows that sketch again, as the sketch is now."""
    sketch = before(obj)
    if sketch is None:
        raise OutlineError(tr("There is no broken link to a sketch to restore. Link to 2D PCB links the outline to any sketch."))
    link(obj, sketch, tr("Re-associate Derived Outline"))
    return sketch


def sketch_of_face(shape_object, face_name):
    """A new sketch with the edges of a flat face, on its plane (it does not follow the face). -> the sketch"""
    from . import bodies, component_move

    doc = shape_object.Document
    face = bodies.global_shape(shape_object).getElement(face_name)
    normal = face.normalAt(0, 0)
    middle = face.CenterOfMass
    body = bodies.new_body(doc, "Board outline")  # no-tr (a name in the design)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Label = "Board outline"  # no-tr
    x_axis = App.Vector(1, 0, 0) if abs(normal.x) < 0.9 else App.Vector(0, 1, 0)
    turn = App.Rotation(x_axis - normal * x_axis.dot(normal), App.Vector(), normal, "ZXY")
    there = App.Placement(middle, turn)
    around = component_move.container_placement(body)
    sketch.Placement = body.Placement.inverse().multiply(around.inverse()).multiply(there)
    back = there.inverse()
    for wire in face.Wires:
        for edge in wire.OrderedEdges:
            flat = edge.copy()
            flat.transformShape(back.toMatrix(), True)
            sketch.addGeometry(_flat_curve(flat), False)
    return sketch


def _flat_curve(edge):
    import Part

    curve, first, last = edge.Curve, edge.FirstParameter, edge.LastParameter
    at = [edge.valueAt(t) for t in (first, (first + last) / 2, last)]
    for v in at:
        v.z = 0
    if isinstance(curve, Part.Line):
        return Part.LineSegment(at[0], at[2])
    if isinstance(curve, Part.Circle):
        if edge.isClosed():
            return Part.Circle(App.Vector(curve.Center.x, curve.Center.y, 0), App.Vector(0, 0, 1), curve.Radius)
        return Part.ArcOfCircle(*at)
    out = Part.BSplineCurve()
    out.interpolate([App.Vector(p.x, p.y, 0) for p in edge.discretize(33)])
    return out


# ------------------------------------------------------------------------------------------- board -> sketch
def _pieces_now(design, uids):
    return {one.uid: one for one in design.board.graphics if one.layer == EDGE and one.uid in uids}


def _paired(old, new):
    """{uid: the new thing in its place} for an outline drawn anew with as many lines and arcs in the same arrangement (a
    bigger rectangle for a smaller one): so the sketch keeps its dimensions. {} when it is another shape."""
    if len(old) != len(new) or sorted(one.kind for one in old) != sorted(one.kind for one in new):
        return {}

    def middles(things):
        spots = [(p[1] if one.kind == "arc" else ((p[0][0] + p[-1][0]) / 2, (p[0][1] + p[-1][1]) / 2)) for one in things for p in (one.points,)]
        xs, ys = [p[0] for p in spots], [p[1] for p in spots]
        wide, high = max(xs) - min(xs) or 1, max(ys) - min(ys) or 1
        return [((x - min(xs)) / wide, (y - min(ys)) / high) for x, y in spots]

    out, free = {}, list(zip(new, middles(new)))
    for one, spot in zip(old, middles(old)):
        near = min((pair for pair in free if pair[0].kind == one.kind), key=lambda pair: math.dist(spot, pair[1]), default=None)
        if near is None or math.dist(spot, near[1]) > 0.2:
            return {}
        free.remove(near)
        pts = [tuple(p) for p in near[0].points]
        way = (one.points[-1][0] - one.points[0][0]) * (pts[-1][0] - pts[0][0]) + (one.points[-1][1] - one.points[0][1]) * (pts[-1][1] - pts[0][1])
        near[0].points = pts[::-1] if way < 0 and one.kind != "circle" else pts
        near[0].uid = one.uid
        out[one.uid] = near[0]
    return out


def _moved_apart(one, want):
    return one.kind != want.kind or [tuple(p) for p in one.points] != [tuple(p) for p in want.points]


def _curve_like(graphic, design):
    import Part

    pts = [_to_sketch(design, p) for p in graphic.points]
    if graphic.kind == "line":
        return Part.LineSegment(*pts)
    if graphic.kind == "arc":
        return Part.ArcOfCircle(*pts)
    if graphic.kind == "circle":
        return Part.Circle(pts[0], App.Vector(0, 0, 1), (pts[1] - pts[0]).Length)
    raise OutlineError(tr("a curve of this kind cannot be put into the sketch"))


def _formulas(sketch):
    """{index of a constraint: its formula}"""
    out = {}
    for path, text in sketch.ExpressionEngine:
        path = path.lstrip(".")
        if not path.startswith("Constraints"):
            continue
        rest = path[len("Constraints") :]
        if rest.startswith("["):
            out[int(rest[1:].split("]")[0])] = text
        else:
            name = rest.lstrip(".")
            for index, one in enumerate(sketch.Constraints):
                if one.Name == name:
                    out[index] = text
    return out


def _give(design, sketch):
    """The sketch as the board's outline is. Raises OutlineError with the reason when it cannot be."""
    import Sketcher

    curves = {uid: (index, piece, whole) for uid, index, piece, whole in curves_of(sketch)}
    want = {one.uid: one for one in graphics_of(design, sketch)}
    now = _pieces_now(design, set(want))
    more = [one for one in design.board.graphics if one.layer == EDGE and one.uid not in want]
    if more:
        now.update(_paired([want[uid] for uid in want if uid not in now], more))
        taken = {id(one) for one in now.values()}
        more = [one for one in more if id(one) not in taken]
    gone = [uid for uid in want if uid not in now]
    changed = [uid for uid in now if _moved_apart(now[uid], want[uid])]
    if not (more or gone or changed):
        return False
    label = sketch.Label
    for uid in changed + gone:
        if not curves[uid][2]:
            raise OutlineError(tr("The board's outline follows the sketch {sketch}, and this edge is a free curve there: change it in the sketch.", sketch=label))
    if gone:
        _delete(sketch, sorted({curves[uid][0] for uid in gone}), label)
        curves = {uid: (index, piece, whole) for uid, index, piece, whole in curves_of(sketch)}
    count = len(sketch.Geometry)
    if changed:
        _hold(sketch, {curves[uid][0]: _curve_like(now[uid], design) for uid in changed})
    for one in more:
        for piece in outline.pieces_of(one):
            sketch.addGeometry(_curve_like(model.Graphic(piece[0], list(piece[1:])), design), False)
    if more:
        _join(sketch, count, Sketcher)
        sketch.solve()
    kept = {uid: now[uid] for uid in changed}
    after = {one.uid: one for one in graphics_of(design, sketch)}
    for uid, one in kept.items():
        if uid not in after or any(max(abs(a[0] - b[0]), abs(a[1] - b[1])) > 1000 for a, b in zip(_ends(one), _ends(after[uid]))):
            raise OutlineError(_cannot(sketch))
    options = design.link.options
    design.board.graphics[:] = [one for one in design.board.graphics if one.layer != EDGE]
    options[UIDS] = []
    _take(design, sketch)
    return True


def _ends(graphic):
    pts = [tuple(p) for p in graphic.points]
    if graphic.kind == "circle":
        return [pts[0], (round(math.dist(*pts)), 0)]
    return sorted([pts[0], pts[-1]])


def _delete(sketch, indices, label):
    """Curves the board's editor deleted. Not when a dimension or a later step stands on them."""
    for one in sketch.Constraints:
        if one.Type in SIZES and {one.First, one.Second, one.Third} & set(indices):
            raise OutlineError(tr("The board's outline follows the sketch {sketch}, and a dimension there belongs to this edge: change it in the sketch.", sketch=label))
    sketch.delGeometries(list(indices))


def _join(sketch, first, sketcher):
    """New curves whose ends meet are joined, as drawing them does."""
    ends = []
    for index, geo in enumerate(sketch.Geometry):
        if hasattr(geo, "StartPoint") and not sketch.getConstruction(index):
            ends += [(index, 1, geo.StartPoint), (index, 2, geo.EndPoint)]
    made = []
    for n, (i, a, p) in enumerate(ends):
        for j, b, q in ends[n + 1 :]:
            if max(i, j) >= first and i != j and (p - q).Length < 1e-5:
                made.append(sketcher.Constraint("Coincident", i, a, j, b))
    if made:
        sketch.addConstraint(made)


def _corners(geo):
    return [geo.StartPoint, geo.EndPoint] if hasattr(geo, "StartPoint") else []


def _cannot(sketch):
    formulas = _formulas(sketch)
    if formulas:
        return tr("The board's outline follows the sketch {sketch}, and a dimension there is worked out by a formula ({formula}): change it in the sketch.",
                  sketch=sketch.Label, formula=next(iter(formulas.values())))
    return tr("The board's outline follows the sketch {sketch}, and a constraint there holds this edge: change it in the sketch.", sketch=sketch.Label)


def _hold(sketch, changes):
    """`changes` {curve: its new shape}: they are held there while the sketch solves; the dimensions take the new sizes."""
    import Sketcher

    formulas = _formulas(sketch)
    loose = [index for index, one in enumerate(sketch.Constraints) if one.Type in SIZES and one.Driving and one.IsActive and index not in formulas]
    for index in loose:
        sketch.setDriving(index, False)
    before = sketch.Geometry
    sketch_geometry.set_geometry(sketch, changes)
    first = len(sketch.Constraints)
    ends = [p for index in changes for p in _corners(before[index])]
    still = [index for index, geo in enumerate(before) if index not in changes and geo.TypeId != "Part::GeomPoint"
             and not any((p - q).Length < 1e-6 for p in _corners(geo) for q in ends)]  # fmt: skip
    held = False
    for also in [still] + ([[]] if still and not formulas else []):  # (first: nothing moves but what hangs on the changed curves)
        sketch.addConstraint([Sketcher.Constraint("Block", index) for index in list(changes) + also])
        held = sketch.solve() == 0
        sketch.delConstraints(list(range(first, len(sketch.Constraints))))
        if held:
            break
    if held:
        for index in loose:
            sketch.setDriving(index, True)
        held = sketch.solve() == 0
    if not held:
        raise OutlineError(_cannot(sketch))


def _follow(obj, design, sections):
    """Inside every undo step that changes the board."""
    if not design.link.outline or not {"board_graphics", "design"} & set(sections) or obj in _TAKING:
        return None
    sketch = sketch_in(obj.Document, design)
    if sketch is None:
        return None  # (the sketch was deleted: the outline stays; Unlink or another sketch puts it right)
    if _give(design, sketch):
        return ["design", "board_graphics"]
    return None


# --------------------------------------------------------------------------------------------- watching sketches
_TAKING = []
_CHANGED = {}  # document name -> names of sketches whose curves changed in the open undo step


class _Watch:

    slotChangedObjectProperties = ("Geometry",)

    def slotChangedObject(self, obj, prop):
        if prop != "Geometry":
            return
        try:
            doc = obj.Document
            if not doc.Transacting and not doc.Restoring and doc.Name in _LINKED and obj.Name in _LINKED[doc.Name]:
                _CHANGED.setdefault(doc.Name, set()).add(obj.Name)
        except Exception as exc:
            warn("board outline: %s" % exc)

    def slotBeforeCloseTransaction(self, abort):
        for name in list(_CHANGED):
            try:
                doc = App.listDocuments().get(name)
                if doc is None or (not abort and not doc.HasPendingTransaction):
                    continue
                names = _CHANGED.pop(name)
                if not abort:
                    with electronics.closing(doc):
                        take_sketches(doc, names)
            except Exception as exc:
                warn("board outline: %s" % exc)

    def slotRecomputedDocument(self, doc):
        """Changed without an undo step (leaving a sketch, a script): taken over at the end of the recompute."""
        try:
            if doc.Name not in _CHANGED or doc.HasPendingTransaction or App.getActiveTransaction() is not None or doc.RedoCount:
                return
            take_sketches(doc, _CHANGED.pop(doc.Name))
        except Exception as exc:
            warn("board outline: %s" % exc)

    def slotDeletedDocument(self, doc):
        try:
            _CHANGED.pop(doc.Name, None)
            _LINKED.pop(doc.Name, None)
        except Exception:
            pass


_WATCH = []
_LINKED = {}  # document name -> the sketches that are some board's outline


def watch():
    if not _WATCH:
        _WATCH.append(_Watch())
        App.addDocumentObserver(_WATCH[0])
        electronics.follow_first(_follow)


def know(obj, design):
    """electronics tells of each design it reads or writes."""
    if design.link.outline:
        watch()
        _LINKED.setdefault(obj.Document.Name, set()).add(design.link.outline)


def take_sketches(doc, names):
    """The boards whose outline is one of these sketches follow. -> sentences the person was told"""
    words = []
    for obj, design in electronics.readable(doc):
        if design.link.outline not in names or electronics.editing(obj):
            continue
        sketch = sketch_in(doc, design)
        if sketch is None:
            continue
        _TAKING.append(obj)
        try:
            with electronics.edit(obj, tr("Board Outline"), ["design", "board", "board_graphics", "board_zones"]) as design:
                _take(design, sketch)
        except OutlineError as exc:
            words.append(tjoin(" ", [str(exc), tr("The board keeps its outline until then.")]))
        finally:
            _TAKING.remove(obj)
    for one in words:
        log("board outline: %s" % one)
    return words
