# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch tools that hold and round 3D curves: Sketch Dimension, the constraints, Fillet
and the 3-Point Arc while 3D Sketch is on (the palette's box) in a sketch with 3D curves.

They are the same commands as in the flat sketch (D, the CONSTRAINTS group, MODIFY >
Fillet): sketch_draw.run asks instead() which tool a command means now. What is picked is looked for
in space: 3D points and curves, the flat sketch's points and lines (they are fixed here: the
3D curve goes to them), the sketch's axes, planes and origin, and faces, straight edges
and corners of the design. Picks that are all flat go to the flat tool.

Fusion takes in a 3D sketch, besides the flat constraints: a point or a line on a face, a line
parallel to a face or square to it, distances and angles to them (its API's
addCoincidentToSurface, addLineOnPlanarSurface, addLineParallelToPlanarSurface,
addPerpendicularToSurface, addDistanceBetweenLineAndPlanarSurfaceDimension). A plane of the
sketch is picked on the small squares of the manipulator at the first pick.

Horizontal/Vertical makes a 3D line run along the nearest of the sketch's X, Y and Z.
Never lets an exception out of an event handler (warn() and carry on).
"""

import math

import FreeCAD as App

from . import log, warn
from . import sketch3d, sketch3d_constrain as constrain
from . import sketch3d_core as core
from . import sketch3d_marks as marks
from . import sketch3d_solve_core as solver
from . import sketch3d_ui as ui
from . import sketch_draw as draw
from . import transactions
from .i18n import tfmt, tjoin, tr

POINT, LINE, ARC, SPLINE, PLANE, FACE = "point", "line", "arc", "spline", "plane", "face"
WORDS = {
    POINT: tr("that is a point"),
    LINE: tr("that is a line"),
    ARC: tr("that is an arc"),
    SPLINE: tr("that is a spline"),
    PLANE: tr("that is a plane"),
    FACE: tr("that is a face"),
}


class Item:
    """One thing a click can pick. ref: the solver's name for it, or None for an element of the
    design not linked yet (model = (object, sub))."""

    def __init__(self, kind, ref=None, model=None, flat=None, shape=(), point=None):
        self.kind = kind
        self.ref = ref
        self.model = model
        self.flat = flat  # (geo, pos) of the flat sketch
        self.shape = list(shape)  # a polyline to light up (sketch points)
        self.point = point

    @property
    def is_flat(self):
        return self.flat is not None

    def same(self, other):
        return (self.ref, self.model) == (other.ref, other.model)

    def __repr__(self):
        return "Item(%s, %s)" % (self.kind, self.ref or self.model)


class Pick3D(ui.Line3D):
    """Base: picks things in space, one after the other."""

    flat_class = None  # the flat tool of this command
    takes_faces = False
    takes_planes = False
    title = ""

    def __init__(self, session):
        super().__init__(session)
        self.items = []
        self.cursor = None  # widget position of the pointer

    # -- the picture ------------------------------------------------------------------------------
    def prompt(self):
        return "click"

    def fields(self):
        return []

    def _show_manipulator(self):
        """The sketch's planes as small squares at the first pick, when a plane can be next."""
        try:
            first = self.items[0] if self.items else None
            if self.takes_planes and first is not None and not first.is_flat:
                at = first.point or (first.shape[0] if first.shape else (0.0, 0.0, 0.0))
                self.manipulator.show(at, None)
            else:
                self.manipulator.remove()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def snap3d(self, v, pos, ctrl=False):
        self.cursor = pos
        return ui.Snap3D((0.0, 0.0, 0.0), on="plane", free=True)

    # -- what is under the pointer --------------------------------------------------------------------
    def curves(self):
        return sketch3d.curves_of(self.sketch)

    def candidates(self, pos):
        """[Item] under widget pixel `pos`, best first: points, then curves (of two
        that lie on each other as seen, the flat one: the sketch seen from above works as ever),
        a plane's square, a face or edge of the design."""
        v = ui.View3D(self.session)
        here = (pos.x(), pos.y())
        reach = draw.pick_pixels()
        points, lines = [], []

        def point(at, item):
            s = v.screen(at)
            d = math.hypot(s[0] - here[0], s[1] - here[1])
            if d <= reach:
                item.point = at
                points.append((d + (0.0 if item.is_flat else 0.5), item))

        def curve(poly, item):
            found = core.polyline_nearest(here, poly, [v.screen(p) for p in poly])
            if found is not None and found[0] <= reach:
                item.shape = poly
                lines.append((found[0] + (0.0 if item.is_flat else 0.5), item))

        obj = self.curves()
        if obj is not None:
            at = sketch3d.resolved_points(obj, self.sketch)
            ties = list(obj.PointTies)
            for i, p in enumerate(at):
                if i < len(ties) and ties[i].startswith("v:"):
                    continue  # (tied to a point of the sketch: that one is picked)
                point(p, Item(POINT, "p%d" % i))
            layer = ui.layer(self.session)
            for (kind, n), poly in layer.curve_polylines():
                name = {"line": ("l", LINE), "arc": ("a", ARC), "spline": ("s", SPLINE)}[kind]
                curve(poly, Item(name[1], "%s%d" % (name[0], n)))
            for n, text in enumerate(getattr(obj, sketch3d.ARCS, []) or []):
                got = solver.circle(*(at[i] for i in core.parse_spline(text)))
                if got is not None:
                    point(got[0], Item(POINT, "c%d" % n))
            for n, (fit, end) in enumerate(
                solver.handle_pairs(list(obj.Splines), constrain.handles(obj))
            ):
                other = core.sub(core.mul(at[fit], 2.0), at[end])
                curve([other, at[end]], Item(LINE, "h%d" % n))
        geometry = self.geometry()
        for (geo, p), (x, y) in geometry.verts:
            if (geo, p) == (-1, 1):
                point((0.0, 0.0, 0.0), Item(POINT, "O", flat=(-1, 1)))
            elif geo >= 0:
                ref = "g%d:%d" % (self.sketch.getGeometryId(geo), p)
                point((x, y, 0.0), Item(POINT, ref, flat=(geo, p)))
        seen = set()
        for geo, _curve in geometry.hits:
            if geo in seen or geo < 0:
                continue
            seen.add(geo)
            if self.type_of(geo) == draw.LINE_TYPE:
                poly = [(x, y, 0.0) for x, y in geometry.curve_points(geo, 48)]
                ref = "g%d" % self.sketch.getGeometryId(geo)
                curve(poly, Item(LINE, ref, flat=(geo, 0)))
        for ref, flat, d in (("X", (-1, 0), (1.0, 0.0, 0.0)), ("Y", (-2, 0), (0.0, 1.0, 0.0))):
            far = 60.0 * v.mm_per_px((0.0, 0.0, 0.0))
            curve([core.mul(d, -far), core.mul(d, far)], Item(LINE, ref, flat=flat))
        out = [i for _d, i in sorted(points, key=lambda t: t[0])]
        out += [i for _d, i in sorted(lines, key=lambda t: t[0])]
        if self.takes_planes and self.items:
            plane = self.manipulator.plane_at(pos)
            if plane is not None:
                out.insert(0, Item(PLANE, plane, shape=self._square(plane)))
        if self.takes_faces and not any(not i.is_flat for i in out):
            found = self._of_design(v, pos)
            if found is not None:
                out.append(found)
        return out

    def _square(self, plane):
        pts = self.manipulator.corners.get(plane) or []
        return pts + pts[:1]

    def _of_design(self, v, pos):
        """A face, straight edge, corner or plane of the design under the pointer."""
        try:
            info = v.view.getObjectInfo(v.coin(pos))
        except Exception:
            info = None
        if not info:
            return None
        obj = self.sketch.Document.getObject(info.get("Object", ""))
        sub = str(info.get("Component", ""))
        from . import sketch_companions, sketch_include3d

        if obj is None or obj is self.sketch:
            return None
        if obj.TypeId in sketch_include3d.PLANE_TYPES:
            return Item(PLANE, model=(obj, ""))
        if sketch_companions.owner(obj) is self.sketch and obj is self.curves():
            return None
        if not sub.startswith(("Face", "Edge", "Vertex")):
            return None
        shape = sketch_include3d.element(obj, sub)
        if shape is None:
            return None
        shape.transformShape(v.inverse.toMatrix())
        what = constrain.shape_ref(shape)
        if what is None:
            return None
        kind = {"plane": PLANE, "surface": FACE, "line": LINE, "point": POINT}[what[0]]
        item = Item(kind, model=(obj, sub))
        if kind == POINT:
            item.point = what[1]
        else:
            edges = shape.Edges if shape.ShapeType == "Face" else [shape]
            line = max(edges, key=lambda e: e.Length)
            item.shape = [(p.x, p.y, p.z) for p in line.discretize(24)]
        return item

    def item_at(self, pos):
        found = self.candidates(pos)
        for item in found:
            if not any(item.same(p) for p in self.items) and self.fits(self.items, item):
                return item
        return None

    def fits(self, items, item):
        return True

    # -- the mouse -----------------------------------------------------------------------------------------
    def moved(self, snap):
        hover = self.item_at(self.cursor) if self.cursor is not None else None
        lit = [i for i in self.items] + ([hover] if hover is not None else [])
        self.preview.show(
            picked=[i.shape for i in lit if i.kind != POINT and i.shape],
            points=[i.point for i in lit if i.kind == POINT and i.point],
            marks=self.extra_lines(hover),
        )
        self._show_manipulator()

    def extra_lines(self, hover):
        return []

    def show_dot(self, snap):
        pass

    def pressed(self, snap, view):
        self._closed_box = False
        if self.session.editor is not None:  # (a value box still open keeps its value)
            self.session.close_editor(commit=True)
            self._geometry = None
            self._closed_box = True

    def released(self, press_snap, snap, moved):
        self.cursor = self.press_pos
        item = self.item_at(self.press_pos)
        if item is not None:
            self.take(item)
        elif self.items or not self._hand_over():
            self.clicked_nothing()

    def _hand_over(self):
        """A first click on something only the flat tool knows (a sketch circle, a projected
        curve): the flat tool takes over with that click. True when it did."""
        v = ui.View3D(self.session)
        origin, d = v.ray(self.press_pos)
        at = core.ray_plane(origin, d, (0.0, 0.0, 0.0), "XY")
        if self.flat_class is None or at is None or self.candidates(self.press_pos):
            return False
        px = v.mm_per_px(at)
        if self.geometry().curve_at((at[0], at[1]), draw.pick_pixels() * px) is None:
            return False
        flat = self.flat_class
        pos = self.press_pos
        self.stop()
        tool = flat(self.session)
        tool.start()
        tool.press_pos = pos
        snap = tool.snap((at[0], at[1]), px)
        tool.pressed(snap, None)
        tool.released(snap, snap, 0)
        return True

    def take(self, item):
        raise NotImplementedError

    def clicked_nothing(self):
        if not getattr(self, "_closed_box", False):
            self.say(self.prompt())

    def start_with(self, items):
        """What was picked before the command (Fusion takes it)."""
        for item in items:
            if self.active and self.fits(self.items, item):
                self.take(item)

    def reset(self):
        self.items = []
        self._geometry = None
        self.preview.clear()
        self._show_manipulator()
        self._tell()

    def undone(self):
        self._geometry = None
        self.items = []
        self.preview.clear()
        self._show_manipulator()

    def flat_tool(self):
        """The flat tool of this command, not started, to do what is all flat."""
        tool = self.flat_class(self.session)
        tool.hint = self.hint
        return tool

    def refs(self, items):
        """The solver's names of the picks (elements of the design are linked: inside the undo
        step)."""
        obj = self.curves()
        return [i.ref or constrain.reference(obj, *i.model) for i in items]

    def in_step(self, work):
        """work() as one undo step; a refusal is said and leaves nothing. Returns what work gave,
        or None."""
        doc = self.doc
        doc.openTransaction(self.title)
        try:
            out = work()
        except Exception as exc:
            transactions.close(doc, abort=True)
            obj = self.curves()
            if obj is not None:
                obj.recompute()
            if isinstance(exc, ValueError):
                self.say(str(exc))
                ui.layer(self.session).marks.light(getattr(exc, "culprits", ()))
            else:
                warn("%s: %s" % (self.title, exc))
                self.say(tr("that could not be done. Nothing was changed."))
            return None
        transactions.close(doc)
        self._geometry = None
        ui.layer(self.session).changed()
        return out


# -- Sketch Dimension --------------------------------------------------------------------------------------
AXES_FORCED = {
    tr("Aligned"): None,
    tr("Along X"): "X",
    tr("Along Y"): "Y",
    tr("Along Z"): "Z",
}


class Dimension3D(Pick3D):
    title = tr("Sketch Dimension")
    command = "Fission180_SketchDimension"
    takes_faces = True
    takes_planes = True

    def __init__(self, session):
        super().__init__(session)
        self.along = None  # "X" / "Y" / "Z": two points measured along an axis
        self.last_number = None  # the dimension placed last (tests)

    def prompt(self):
        if not self.items:
            return tr("click a line, arc or point to dimension.")
        c = self._constraint()
        if c is not None:
            size = self._size(c)
            if len(self.items) > 1:
                said = tr("{size}: click to place it.", size=size)
            else:
                said = tr("{size}: click to place it, or click a second thing.", size=size)
            if self.can_force():
                said = tjoin(" ", [said, tr("Right-click: Aligned or along X, Y, Z.")])
            return said
        return tr("click the second point, line, plane or face.")

    def fits(self, items, item):
        if item.kind == SPLINE:
            return False
        if not items:
            return item.kind in (POINT, LINE, ARC)
        if len(items) > 1:
            return False
        first = items[0]
        if first.kind == ARC and item.kind == ARC:
            return True
        return not (first.kind == POINT and item.kind == POINT and _same_spot(first, item))

    def can_force(self):
        if not self.items or any(i.model for i in self.items):
            return False
        if len(self.items) == 1:
            return self.items[0].kind == LINE and self.items[0].ref[0] == "l"
        return all(i.kind == POINT for i in self.items)

    def force(self, name):
        if name not in AXES_FORCED or not self.can_force():
            self.say(tr("{direction}: pick a 3D line or two points first.", direction=name))
            return False
        self.along = AXES_FORCED[name]
        self._tell()
        return True

    def take(self, item):
        self.items.append(item)
        self._tell()
        self._show_manipulator()

    def clicked_nothing(self):
        if not self.items:
            super().clicked_nothing()
            return
        self.place(self.press_pos)

    # -- which dimension -------------------------------------------------------------------------------
    def _spec(self, refs):
        """The Constraint for the picks (refs: their names), or None while one is missing."""
        obj = self.curves()
        items = self.items
        m = self._model(refs)
        ends = None
        if len(items) == 1:
            kind, ref = items[0].kind, refs[0]
            if kind == ARC:
                closed = core.is_closed(getattr(obj, sketch3d.ARCS)[int(ref[1:])])
                return solver.Constraint(solver.DIAMETER if closed else solver.RADIUS, [ref])
            if kind == LINE and ref[0] in "lh":
                ends = ["p%d" % i for i in m.points_in(ref)]
            if kind == POINT and ref != "O":
                ends = ["O", ref]  # a point alone: from the origin, as the flat tool
        elif all(i.kind == POINT for i in items):
            ends = refs
        if ends is not None:
            if self.along:
                got = ends + [self.along]
                return solver.Constraint(solver.DISTANCE, got + [solver.side(m, got)])
            return solver.Constraint(solver.LENGTH, ends)
        if len(items) < 2:
            return None
        refs = ["c" + r[1:] if i.kind == ARC else r for i, r in zip(items, refs)]
        kinds = [POINT if i.kind == ARC else i.kind for i in items]
        if kinds == [POINT, POINT]:
            return solver.Constraint(solver.LENGTH, refs)
        if kinds[0] != POINT and kinds[1] == POINT:
            refs, kinds = refs[::-1], kinds[::-1]
        if kinds[0] == POINT:
            tail = [solver.side(m, refs)] if kinds[1] in (PLANE, FACE) else []
            return solver.Constraint(solver.DISTANCE, refs + tail)
        if kinds[1] == FACE:
            raise ValueError(tr("pick a point to measure to a round face."))
        la = m.line_of(refs[0])
        d1 = solver.unit(la[1]([m.points[i] for i in la[0]])[1])
        if kinds[1] == PLANE:
            n = m.plane_of(refs[1])[1]
            if abs(core.dot(d1, n)) < 1e-6:
                got = ["p%d" % m.points_in(refs[0])[0], refs[1]] if m.points_in(refs[0]) else None
                if got is None:
                    raise ValueError(tr("one of the two has to be a 3D curve."))
                return solver.Constraint(solver.DISTANCE, got + [solver.side(m, got)])
            return solver.Constraint(solver.ANGLE, refs + [solver.side(m, refs)])
        lb = m.line_of(refs[1])
        d2 = solver.unit(lb[1]([m.points[i] for i in lb[0]])[1])
        if core.length(core.cross(d1, d2)) < 1e-6:
            if not m.points_in(refs[0]):
                refs = refs[::-1]
            return solver.Constraint(
                solver.DISTANCE, ["p%d" % m.points_in(refs[0])[0], refs[1]]
            )
        return solver.Constraint(solver.ANGLE, refs + solver.rays(m, refs))

    def _model(self, refs):
        obj = self.curves()
        m = constrain.model(obj, self.sketch, sketch3d.resolved_points(obj, self.sketch))
        m.outside.update(constrain._outside(obj, self.sketch, [solver.Constraint("length", refs)]))
        for item, ref in zip(self.items, refs):
            if ref == "?" or ref.startswith("?"):
                shape = _design_shape(self.sketch, *item.model)
                m.outside[ref] = constrain.shape_ref(shape) if shape is not None else None
        return m

    def _constraint(self):
        """The dimension for the picks as they are, without linking anything (the prompt, the
        preview), or None."""
        try:
            return self._spec([i.ref or "?%d" % n for n, i in enumerate(self.items)])
        except Exception:
            return None

    def _size(self, c):
        m = self._model([i.ref or "?%d" % n for n, i in enumerate(self.items)])
        value = solver.measure(m, c)
        if c.kind == solver.ANGLE:
            return tr("{value} deg", value="%.1f" % math.degrees(value))
        return draw._length_text(value)

    def extra_lines(self, hover):
        if hover is not None or not self.items or self.cursor is None:
            return []
        c = self._constraint()
        if c is None:
            return []
        try:
            m = self._model([i.ref or "?%d" % n for n, i in enumerate(self.items)])
            _l, _t, middle = solver.layout(m, c)
            c.label = marks.offset_at(ui.View3D(self.session), self.cursor, middle)
            return solver.layout(m, c)[0]
        except Exception:
            return []

    def moved(self, snap):
        super().moved(snap)
        self._tell()

    def place(self, pos):
        if all(i.is_flat for i in self.items):
            self._place_flat(pos)
            return

        def work():
            refs = self.refs(self.items)
            c = self._spec(refs)
            if c is None:
                raise ValueError(self.prompt())
            if c.kind != solver.ANGLE and abs(solver.measure(self._model(refs), c)) <= 1e-7:
                raise ValueError(
                    tr("a dimension cannot be 0. To make them meet use Coincident; to line them "
                    "up, Horizontal/Vertical or Collinear.")
                )
            obj = self.curves()
            c.label = marks.label_for(self.session, obj, c, pos)
            return constrain.add(obj, c)

        made = self.in_step(work)
        self.along = None
        self.reset()
        if made is None:
            return
        number, note = made
        self.last_number = number
        if note:
            self.say(note)
            return
        marks.open_editor(self.session, number)

    def _place_flat(self, pos):
        tool = self.flat_tool()
        tool.picks = [i.flat for i in self.items]
        tool.step = len(tool.picks)
        self.reset()
        origin, d = ui.View3D(self.session).ray(pos)
        at = core.ray_plane(origin, d, (0.0, 0.0, 0.0), "XY")
        if at is not None:
            tool.place((at[0], at[1]))
        self._geometry = None


def _design_shape(sketch, obj, sub):
    from . import sketch_include3d

    if obj.TypeId in sketch_include3d.PLANE_TYPES:
        import Part

        from . import construct

        base, normal = construct.plane_of((obj, ""))[:2]
        shape = Part.makePlane(1, 1, App.Vector(base), App.Vector(normal))
    else:
        shape = sketch_include3d.element(obj, sub)
    if shape is not None:
        shape.transformShape(sketch.getGlobalPlacement().inverse().toMatrix())
    return shape


def _same_spot(a, b):
    return bool(a.point and b.point) and core.length(core.sub(a.point, b.point)) <= 1e-7


# -- the constraints ---------------------------------------------------------------------------------------------
class Constrain3D(Pick3D):
    """A constraint of the CONSTRAINTS group on 3D curves. `build(items, refs)` gives the
    solver's Constraint."""

    needs = 2
    first = (POINT, LINE, ARC)
    second = (POINT, LINE, ARC)
    asks = tr("click two curves.")
    works_on = tr("it works on two curves")

    def steps(self):
        return self.needs

    def prompt(self):
        if not self.items:
            return self.asks
        return tr("click the second one.")

    def fits(self, items, item):
        if not items:
            return item.kind in self.first
        if item.kind not in self.second:
            return False
        kinds = {items[0].kind, item.kind}
        return self.pair(kinds, items[0].kind, item.kind)

    def pair(self, kinds, a, b):
        return True

    def clicked_nothing(self):
        found = self.candidates(self.press_pos)
        if found and not getattr(self, "_closed_box", False):
            that_is = WORDS[found[0].kind]
            self.say(tfmt("{works_on}; {that_is}.", works_on=self.works_on, that_is=that_is))
            return
        super().clicked_nothing()

    def take(self, item):
        self.items.append(item)
        if len(self.items) < self.needs:
            self._tell()
            self._show_manipulator()
            return
        items, self.items = self.items, []
        if all(i.is_flat for i in items):
            self._flat(items)
        else:
            made = self.in_step(lambda: self.constrain(items))
            if made is not None and made[1]:
                self.say(made[1])
        self.reset()

    def constrain(self, items):
        obj = self.curves()
        c = self.build(items, self.refs(items))
        return constrain.add(obj, c)

    def _flat(self, items):
        tool = self.flat_tool()
        groups = tool.plan([i.flat for i in items])
        if not groups:
            self.say(self.works_on + ".")
            return
        outcome = tool.apply(groups)
        if outcome is not None and (outcome.text or outcome.note):
            self.say(outcome.text or outcome.note)

    def _model(self):
        obj = self.curves()
        return constrain.model(obj, self.sketch, sketch3d.resolved_points(obj, self.sketch))


def _moving_last(items, refs):
    """The thing that can move last: what was picked second moves, unless it is fixed (flat,
    or of the design)."""
    fixed = [i.is_flat or i.model is not None or i.kind in (PLANE, FACE) for i in items]
    if fixed[1] and not fixed[0]:
        return items[::-1], refs[::-1]
    return items, refs


class Coincident3D(Constrain3D):
    title = tr("Coincident")
    command = "Fission180_SketchCoincident"
    asks = tr("click a point and a point, curve, plane or face; or a line and a plane or flat face.")
    works_on = tr("it works on a point and a point, curve, plane or face; or a line and a plane or flat face")
    takes_faces = takes_planes = True
    first = (POINT, LINE, ARC, PLANE, FACE)
    second = (POINT, LINE, ARC, PLANE, FACE)

    def pair(self, kinds, a, b):
        return POINT in kinds or kinds == {LINE, PLANE}

    def build(self, items, refs):
        kinds = [i.kind for i in items]
        if kinds == [POINT, POINT]:
            items, refs = _moving_last(items, refs)
        elif kinds[1] == POINT or kinds[0] in (PLANE, FACE):
            refs = refs[::-1]
        if refs[0] == refs[1]:
            raise ValueError(tr("Coincident: that is one and the same point."))
        return solver.Constraint(solver.COINCIDENT, refs)


class Parallel3D(Constrain3D):
    title = tr("Parallel")
    command = "Fission180_SketchParallel"
    asks = tr("click two lines, or a line and a plane or flat face.")
    works_on = tr("it works on two lines, or a line and a plane or flat face")
    takes_faces = takes_planes = True
    first = (LINE,)
    second = (LINE, PLANE)
    kind = solver.PARALLEL

    def build(self, items, refs):
        if items[1].kind == LINE:
            items, refs = _moving_last(items, refs)
        return solver.Constraint(self.kind, refs)


class Perpendicular3D(Parallel3D):
    title = tr("Perpendicular")
    command = "Fission180_SketchPerpendicular"
    kind = solver.PERPENDICULAR


class Collinear3D(Parallel3D):
    title = tr("Collinear")
    command = "Fission180_SketchCollinear"
    asks = tr("click two lines.")
    works_on = tr("it works on two lines")
    takes_planes = False
    second = (LINE,)
    kind = solver.COLLINEAR


class Along3D(Constrain3D):
    """Horizontal/Vertical: along the nearest of the sketch's axes, Z too."""

    title = tr("Horizontal/Vertical")
    command = "Fission180_SketchHorizontalVertical"
    asks = tr("click a line.")
    works_on = tr("it works on a line")
    needs = 1
    first = (LINE,)

    def build(self, items, refs):
        a, b = items[0].shape[0], items[0].shape[-1]
        d = core.sub(b, a)
        axis = max(core.AXIS_DIRECTIONS, key=lambda k: abs(core.dot(d, core.AXIS_DIRECTIONS[k])))
        return solver.Constraint(solver.PARALLEL, [refs[0], axis])


class Tangent3D(Constrain3D):
    title = tr("Tangent")
    command = "Fission180_SketchTangent"
    asks = tr("click a line and an arc, two arcs, or a spline and the curve it joins.")
    works_on = tr("it works on a line and an arc, two arcs, or a spline and the curve it joins")
    first = second = (LINE, ARC, SPLINE)

    def pair(self, kinds, a, b):
        return ARC in kinds or SPLINE in kinds

    def build(self, items, refs):
        items, refs = _moving_last(items, refs)
        obj = self.curves()
        ends = [self._ends(obj, i, r) for i, r in zip(items, refs)]
        for (p, _ref), a in ((pair, 0) for pair in ends[0]):
            for q, _r in ends[1]:
                if core.length(core.sub(p, q)) <= 1e-6:
                    own = [
                        self._direction(obj, i, r, p) for i, r in zip(items, refs)
                    ]
                    return solver.Constraint(solver.TANGENT, own)
        if SPLINE in (items[0].kind, items[1].kind):
            raise ValueError(tr("Tangent: a spline can be tangent where it starts or ends on the curve."))
        if items[0].kind == items[1].kind == ARC:
            raise ValueError(tr("Tangent: two arcs can be tangent where they share an end."))
        return solver.Constraint(solver.TANGENT, refs)

    def _ends(self, obj, item, ref):
        if item.kind == ARC and core.is_closed(getattr(obj, sketch3d.ARCS)[int(ref[1:])]):
            return []
        return [(item.shape[0], ref), (item.shape[-1], ref)] if item.shape else []

    def _direction(self, obj, item, ref, at):
        """The name of the curve's direction at its end `at`."""
        start = core.length(core.sub(item.shape[0], at)) <= 1e-6
        if item.kind == ARC:
            return "t%s%s" % (ref[1:], "s" if start else "e")
        if item.kind == SPLINE:
            n = int(ref[1:])
            count = len(core.parse_spline(obj.Splines[n]))
            return "h%d" % constrain.add_handle(obj, n, 0 if start else count - 1)
        return ref


class Equal3D(Constrain3D):
    title = tr("Equal")
    command = "Fission180_SketchEqual"
    asks = tr("click two 3D lines, or two arcs or circles.")
    works_on = tr("it works on two 3D lines, or two arcs or circles")
    first = second = (LINE, ARC)

    def pair(self, kinds, a, b):
        return a == b

    def build(self, items, refs):
        if any(r[0] not in "la" for r in refs):
            raise ValueError(tr("Equal: both have to be 3D curves (dimension it to match a flat one)."))
        return solver.Constraint(solver.EQUAL, refs)


class Midpoint3D(Constrain3D):
    title = tr("Midpoint")
    command = "Fission180_SketchMidpoint"
    asks = tr("click a point and a 3D line or arc.")
    works_on = tr("it works on a point and a 3D line or arc")
    first = second = (POINT, LINE, ARC)

    def pair(self, kinds, a, b):
        return POINT in kinds and len(kinds) == 2

    def build(self, items, refs):
        if items[0].kind != POINT:
            refs = refs[::-1]
        if refs[1][0] not in "la":
            raise ValueError(tr("Midpoint: the line has to be a 3D line."))
        return solver.Constraint(solver.MIDPOINT, refs)


class Concentric3D(Constrain3D):
    title = tr("Concentric")
    command = "Fission180_SketchConcentric"
    asks = tr("click two arcs or circles.")
    works_on = tr("it works on two arcs or circles")
    first = second = (ARC,)

    def build(self, items, refs):
        return solver.Constraint(solver.CONCENTRIC, ["c" + r[1:] for r in refs])


class Symmetry3D(Constrain3D):
    """Two points, lines, arcs or circles, then the line or plane between them. About a line the
    second one is the first turned half round it (on the sketch plane that is the flat
    sketch's Symmetry), about a plane its mirror image."""

    title = tr("Symmetry")
    command = "Fission180_SketchSymmetry"
    works_on = tr("it works on two points, lines or arcs, then the line or plane between them")
    takes_faces = takes_planes = True
    needs = 3
    first = (POINT, LINE, ARC)

    def prompt(self):
        return (
            tr("click the first point, line or arc."),
            tr("click the one that mirrors it."),
            tr("click the line or plane between them."),
        )[min(len(self.items), 2)]

    def fits(self, items, item):
        if not items:
            return item.kind in self.first
        if len(items) == 1:
            return item.kind == items[0].kind
        return item.kind in (LINE, PLANE)

    def build(self, items, refs):
        if all(r[0] not in "plac" for r in refs[:2]):
            raise ValueError(tr("Symmetry: one of the two has to be a 3D curve or point."))
        if items[1].is_flat or items[1].model is not None:
            refs = [refs[1], refs[0], refs[2]]
        if items[0].kind == LINE and any(r[0] != "l" for r in refs[:2]):
            raise ValueError(tr("Symmetry: both lines have to be 3D lines."))
        m = self._model()
        m.outside.update(constrain._outside(self.curves(), self.sketch, [solver.Constraint("", refs)]))
        flag = [solver.CROSSED] if solver.crossed(m, refs) else []
        return solver.Constraint(solver.SYMMETRIC, refs + flag)


class Curvature3D(Constrain3D):
    title = tr("Curvature")
    command = "Fission180_SketchCurvature"
    asks = tr("click a spline and the line, arc or spline it joins.")
    works_on = tr("it works on a spline and the line, arc or spline it joins")
    first = second = (SPLINE, LINE, ARC)

    def pair(self, kinds, a, b):
        return SPLINE in kinds

    def build(self, items, refs):
        return solver.Constraint(
            solver.CURVATURE, constrain.bend_refs(self.curves(), self.sketch, refs)
        )


class Fix3D(Constrain3D):
    title = tr("Fix/Unfix")
    command = "Fission180_SketchFix"
    asks = tr("click a point or a curve.")
    works_on = tr("it works on a point or a curve")
    needs = 1
    first = (POINT, LINE, ARC, SPLINE)

    def build(self, items, refs):
        ref = refs[0]
        if ref[0] == "s":
            text = self.curves().Splines[int(ref[1:])]
            return solver.Constraint(solver.FIX, ["p%d" % i for i in core.parse_spline(text)])
        return solver.Constraint(solver.FIX, ["p%d" % i for i in self._model().points_in(ref)])


# -- Fillet ---------------------------------------------------------------------------------------------------------
class Fillet3D(Pick3D):
    """Rounds the corner of two 3D lines (or a 3D line and a sketch line): click the corner,
    then move to size it or type the radius; a click or Enter makes it."""

    title = tr("Fillet")
    command = "Fission180_SketchFillet"
    last_radius = None

    def __init__(self, session):
        super().__init__(session)
        self.corner = None  # {"point", "a", "b", "lines"} once picked
        self.radius = 0.0

    def prompt(self):
        if self.corner is None:
            return tr("click the corner where two lines meet.")
        return tr("move to size it or type the radius; click or Enter makes it.")

    def fields(self):
        return [draw.Field("radius", draw.LENGTH, "R")] if self.corner is not None else []

    def fits(self, items, item):
        return self.corner is None and item.kind == POINT and self._corner(item) is not None

    def _corner(self, item):
        """The two lines that meet at a point: [("3d", number) | ("flat", geo), its far end]."""
        at = item.point
        if at is None:
            return None
        found = []
        obj = self.curves()
        if obj is not None:
            pts = sketch3d.resolved_points(obj, self.sketch)
            for n, (a, b) in enumerate(core.pairs(list(obj.Lines))):
                for near, far in ((a, b), (b, a)):
                    if core.length(core.sub(pts[near], at)) <= 1e-6:
                        found.append((("3d", n), pts[far], near))
        for geo, g in enumerate(self.sketch.Geometry):
            if g.TypeId != draw.LINE_TYPE or self.sketch.getConstruction(geo):
                continue
            ends = [(p.x, p.y, 0.0) for p in (g.StartPoint, g.EndPoint)]
            for near, far in (ends, ends[::-1]):
                if core.length(core.sub(near, at)) <= 1e-6:
                    found.append((("flat", geo), far, None))
        return found if len(found) == 2 else None

    def take(self, item):
        corner = self._corner(item)
        if all(what[0] == "flat" for what, _far, _i in corner):
            # both flat: the flat Fillet takes over, with this corner picked
            geo, at = corner[0][0][1], item.point
            g = self.sketch.Geometry[geo]
            pos = 1 if core.length(core.sub((g.StartPoint.x, g.StartPoint.y, 0.0), at)) <= 1e-6 else 2
            flat = self.flat_class
            self.stop()
            tool = flat(self.session)
            tool.start()
            tool.use_selection([(geo, pos)])
            return
        self.corner = {"at": item.point, "lines": corner}
        lengths = [core.length(core.sub(far, item.point)) for _w, far, _i in corner]
        self.radius = Fillet3D.last_radius or round(min(lengths) / 4.0, 1) or min(lengths) / 4.0
        self.sized = False
        self.boxes.set_fields(self.fields())
        self._show(self.radius)
        self._tell()

    def _arc(self, radius):
        (_w1, a, _i1), (_w2, b, _i2) = self.corner["lines"]
        return solver.fillet(self.corner["at"], a, b, radius)

    def _from_pointer(self):
        """The radius whose arc starts beside the pointer (along the nearer line), or None."""
        v = ui.View3D(self.session)
        origin, d = v.ray(self.cursor)
        at = self.corner["at"]
        best = None
        for _w, far, _i in self.corner["lines"]:
            u = solver.unit(core.sub(far, at))
            t = core.closest_on_axis(origin, d, at, u)
            if t is None or t <= 0:
                continue
            s = v.screen(core.add(at, core.mul(u, t)))
            off = math.hypot(s[0] - self.cursor.x(), s[1] - self.cursor.y())
            if best is None or off < best[0]:
                best = (off, t)
        if best is None:
            return None
        ways = [solver.unit(core.sub(far, at)) for _w, far, _i in self.corner["lines"]]
        r = best[1] * math.tan(solver.angle_between(*ways) / 2)
        step = 10.0 ** math.floor(math.log10(max(v.mm_per_px(at) * 4, 1e-6)))
        return max(step, round(r / step) * step)

    def moved(self, snap):
        if self.corner is None:
            super().moved(snap)
            return
        r = self._from_pointer()
        if r is not None:
            try:
                self._arc(r)
                self.radius = r
            except ValueError:
                pass  # (too big for its lines: the largest so far stays)
        self._show(self.radius)

    def _show(self, radius):
        start, middle, end, centre = self._arc(radius)
        field = self.boxes.field("radius")
        if field is not None:
            field.value, field.anchor = radius, middle
            self.boxes.refresh()
        self.preview.show(curves=[_arc_line(start, middle, end)], guides=[[centre, start], [centre, end]])

    def released(self, press_snap, snap, moved):
        if self.corner is None:
            super().released(press_snap, snap, moved)
            return
        self.make_it()

    def _click(self, snap):
        if self.corner is not None:
            self.make_it()

    def enter_without_values(self):
        if self.corner is None:
            return False
        self.make_it()
        return True

    def make_it(self):
        if not self.boxes.take():
            return
        field = self.boxes.field("radius")
        radius = field.typed if field.typed is not None else self.radius
        formula = field.formula if field.typed is not None else None
        try:
            self._arc(radius)
        except ValueError as exc:
            field.typed = field.formula = None
            self.say(str(exc))
            return
        corner = self.corner
        made = self.in_step(lambda: (self._round(corner, radius, formula),))
        if made is None:
            return
        Fillet3D.last_radius = radius
        self.reset()

    def _round(self, corner, radius, formula):
        flat = sorted((w[1] for w, _f, _i in corner["lines"] if w[0] == "flat"), reverse=True)
        for geo in flat:
            constrain.take_flat_line(self.sketch, geo)
        obj = self.curves()
        pts = sketch3d.resolved_points(obj, self.sketch)
        near = min(range(len(pts)), key=lambda i: core.length(core.sub(pts[i], corner["at"])))
        return constrain.fillet(obj, near, radius, formula)

    def reset(self):
        self.corner = None
        self.boxes.set_fields([])
        super().reset()

    def undone(self):
        self.corner = None
        self.boxes.set_fields([])
        super().undone()


def _arc_line(a, m, b, n=32, closed=False):
    """A polyline along the arc from a through m to b."""
    got = solver.circle(a, m, b)
    if got is None:
        return [a, b]
    centre, normal = got[0], solver.unit(got[1])
    u = core.sub(a, centre)
    w = core.cross(normal, u)
    d = core.sub(b, centre)
    turn = math.atan2(core.dot(d, w), core.dot(d, u))
    turn = 2 * math.pi if closed else turn + (2 * math.pi if turn <= 0 else 0.0)
    return [
        core.add(
            centre,
            core.add(core.mul(u, math.cos(turn * k / n)), core.mul(w, math.sin(turn * k / n))),
        )
        for k in range(n + 1)
    ]


# -- 3-Point Arc -----------------------------------------------------------------------------------------------------
class Arc3D(ui.Line3D):
    """An arc whose points may leave the sketch plane: start, end, then a point it goes through
    (or its radius typed)."""

    title = tr("3D Arc")
    command = "Fission180_SketchArc3Point"

    def prompt(self):
        plane = self._plane_name()
        if not self.chain:
            return tr("click the start of the arc (on the {plane}, or a point or curve).", plane=plane)
        if len(self.chain) == 1:
            return tr("click the end of the arc (on the {plane}).", plane=plane)
        return tr("click a point the arc goes through, or type its radius.")

    def fields(self):
        return [draw.Field("radius", draw.LENGTH, "R")] if len(self.chain) == 2 else []

    def _through(self, point):
        """The middle of the arc for the pointer at `point`: through it, or with the typed
        radius on its side."""
        a, b = self.chain[0][0], self.chain[1][0]
        got = solver.circle(a, point, b)
        if got is None:
            return None
        field = self.boxes.field("radius")
        centre = got[0]
        typed = field.typed if field is not None else None
        if typed is None:
            return solver.arc_middle(centre, a, b, point)
        chord = core.sub(b, a)
        half = core.length(chord) / 2
        if typed < half:
            raise ValueError(tr("the radius must be at least {least} mm here.", least="%.4g" % half))
        middle = core.mul(core.add(a, b), 0.5)
        out = core.sub(point, middle)
        out = core.sub(out, core.mul(chord, core.dot(out, chord) / core.dot(chord, chord)))
        rise = core.length(out)
        up = typed - math.sqrt(max(0.0, typed * typed - half * half))
        up = 2 * typed - up if rise > half else up
        return core.add(middle, core.mul(solver.unit(out), up))

    def moved(self, snap):
        if len(self.chain) < 2:
            super().moved(snap)
            return
        a, b = self.chain[0][0], self.chain[1][0]
        line = [a, b]
        try:
            middle = self._through(snap.point)
            if middle is not None:
                line = _arc_line(a, middle, b)
                field = self.boxes.field("radius")
                field.value = core.length(core.sub(solver.circle(a, middle, b)[0], a))
                field.anchor = middle
        except ValueError:
            pass
        self.preview.show(curves=[line], points=[a, b])
        self._show_manipulator()

    def place(self, snap):
        if len(self.chain) < 2:
            if self.chain and core.length(core.sub(snap.point, self.chain[0][0])) <= 1e-9:
                return
            self.chain.append((snap.point, snap.tie))
            self._after_point()
            return
        if not self.boxes.take():
            return
        try:
            middle = self._through(snap.point)
        except ValueError as exc:
            self.boxes.field("radius").typed = None
            self.say(str(exc))
            return
        if middle is None:
            self.say(tr("these three points are on one line: click beside it."))
            return
        field = self.boxes.field("radius")
        (a, tie_a), (b, tie_b) = self.chain
        doc = self.doc
        doc.openTransaction(self.title)
        try:
            if core.on_sketch_plane([a, middle, b], 1e-7):
                self.flat.append(self._flat_arc(a, middle, b))
            else:
                made = sketch3d.add_arc(self.sketch, a, middle, b, ties=[tie_a, "", tie_b])
                if field.typed is not None:
                    n = len(getattr(made[0], sketch3d.ARCS)) - 1
                    hold(made[0], solver.RADIUS, ["a%d" % n], field.formula)
                self.made.append(made)
        except Exception as exc:
            transactions.close(doc, abort=True)
            warn("%s: %s" % (self.title, exc))
            self.say(tr("the arc could not be made. Nothing was added."))
            self.chain = []
            self._after_point()
            return
        transactions.close(doc)
        self._geometry = None
        self.chain = []
        ui.layer(self.session).changed()
        self._after_point()

    def _flat_arc(self, a, m, b):
        """An arc on the sketch plane is an ordinary sketch arc, joined to the points its ends
        are on."""
        import Part
        import Sketcher

        sketch = self.sketch
        ends = [self._vertex_at(a), self._vertex_at(b)]
        geo = sketch.addGeometry(
            Part.Arc(App.Vector(*a[:2], 0), App.Vector(*m[:2], 0), App.Vector(*b[:2], 0)), False
        )
        ties = []
        for p, key in ((a, ends[0]), (b, ends[1])):
            if key is None:
                continue
            start = sketch.getPoint(geo, 1)
            pos = 1 if math.hypot(start.x - p[0], start.y - p[1]) <= 1e-6 else 2
            ties.append(Sketcher.Constraint("Coincident", geo, pos, key[0], key[1]))
        self._add_checked(ties)
        sketch.solve()
        return geo


def hold(obj, kind, refs, formula=None):
    """A dimension or constraint for a value typed while drawing; what does not fit (or says a
    thing again) is left out. Inside the caller's undo step."""
    from . import parameters

    c = solver.Constraint(kind, refs)
    try:
        verdict = constrain.judge(obj, solver.Constraint(kind, refs))
        if verdict.what != solver.OK:
            return None
        number, _note = constrain.add(obj, c)
        if formula and c.name:
            parameters.set_expression(obj, c.name, formula)
            constrain.settle(obj)
        return number
    except ValueError as exc:
        log("3D Sketch: not held as typed: %s" % exc)
        return None


# -- which tool a command means ---------------------------------------------------------------------------------------
TOOLS = {
    "Fission180_SketchDimension": Dimension3D,
    "Fission180_SketchCoincident": Coincident3D,
    "Fission180_SketchParallel": Parallel3D,
    "Fission180_SketchPerpendicular": Perpendicular3D,
    "Fission180_SketchCollinear": Collinear3D,
    "Fission180_SketchHorizontalVertical": Along3D,
    "Fission180_SketchTangent": Tangent3D,
    "Fission180_SketchEqual": Equal3D,
    "Fission180_SketchMidpoint": Midpoint3D,
    "Fission180_SketchConcentric": Concentric3D,
    "Fission180_SketchFix": Fix3D,
    "Fission180_SketchSymmetry": Symmetry3D,
    "Fission180_SketchCurvature": Curvature3D,
    "Fission180_SketchFillet": Fillet3D,
}


def instead(session, tool_class, selection):
    """The 3D tool to run in place of a flat one, or None: 3D Sketch is on, the sketch has 3D
    curves, and nothing flat was selected for the flat tool."""
    found = TOOLS.get(getattr(tool_class, "command", ""))
    if found is None or issubclass(tool_class, Pick3D) or selection or not ui.is_on(session):
        return None
    obj = sketch3d.curves_of(session.sketch)
    if obj is None or not (obj.Lines or obj.Splines or getattr(obj, sketch3d.ARCS, None)):
        return None
    if found.flat_class is not tool_class:
        found.flat_class = tool_class
    return found


def picked_before(session):
    """[Item] of the 3D point or curve picked before a command starts."""
    layer = ui.layer(session, create=False)
    if layer is None:
        return []
    out = []
    if layer.triad is not None:
        out.append(Item(POINT, "p%d" % layer.triad.index, point=layer.triad.point()))
    elif layer.picked is not None:
        kind, n = layer.picked
        poly = dict(layer.curve_polylines()).get(layer.picked)
        if poly:
            letter, word = {"line": ("l", LINE), "arc": ("a", ARC), "spline": ("s", SPLINE)}[kind]
            out.append(Item(word, "%s%d" % (letter, n), shape=poly))
    return out
