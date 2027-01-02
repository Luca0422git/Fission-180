# SPDX-License-Identifier: LGPL-2.1-or-later
"""Builds one planned Partdown part (plan.py) as real Fission steps in a body (no Qt).

One step of the timeline for each line of the file, with the line's name and its comment. What a
line cannot say in Fission is not guessed: Cannot is raised with the reason, and the part stops before it.

Which way things go: the language extrudes along the sketch plane's own direction (xy +Z, xz -Y, yz +X, a
face outward) and cuts the other way. A Fission sketch on the front plane counts +Y as plus, so there every distance
gets the other sign. `down` turns both round."""

import FreeCAD as App
import Part

from .. import bodies, failed_steps, log, warn
from . import (
    build_along,
    build_copies,
    build_faces,
    build_flange,
    build_holes,
    build_import,
    build_lip,
    build_places,
    build_shaping,
    faces,
    follow,
    now,
    rims,
    sketches,
    touching,
    values,
)
from .making import BETWEEN, Cannot, mark
from .now import KEY, QUIET, ROLE
from .text import Trouble
from ..i18n import tfmt, tjoin, tr


def comment(param):
    """What stands beside a parameter: its label, and its range."""
    words = [param.get("label") or param.get("note") or ""]
    low, high = param.get("min"), param.get("max")
    if low is not None or high is not None:
        words.append("%s to %s" % tuple("..." if v is None else values.digits(values.number(v)) for v in (low, high)))  # no-tr
    return " | ".join(w for w in words if w)


def helper_of_import(obj):
    """Something that Fission made for a step and that no timeline shows."""
    return not hasattr(obj, KEY) and getattr(obj, "Fission180Timeline", True) is False


class Names:
    """The user parameters of a part: its own names -> Fission's. `others`: {"lid.wall": (Fission's name,
    unit)} for the names of other parts that it reads."""

    def __init__(self, doc, part, prefix, others=None):
        self.doc, self.rename, self.units = doc, {}, {}
        self.prefix = prefix
        for own, (name, unit) in (others or {}).items():
            self.rename[own], self.units[own] = name, unit
        for param in part["params"]:
            self._add(param, part)

    def _add(self, param, part):
        from .. import parameters

        own, unit = param["id"], param.get("unit") or ""
        taken = set(parameters.user_names(self.doc))
        name = own
        if name in taken or not _allowed(name):
            name = "%s_%s" % (self.prefix, own)
        n = 2
        while name in taken or not _allowed(name):
            name, n = "%s_%s_%d" % (self.prefix, own, n), n + 1
        num = param["value"] if not param.get("formula") else {"value": param["value"], "formula": param["formula"]}
        text = self.text(num, unit) or values.expression(values.number(num), unit)
        parameters.add_user(self.doc, name, unit, text, comment(param), not param.get("let"))
        self.rename[own], self.units[own] = name, unit

    @classmethod
    def known(cls, doc, part, table):
        """The names of a part that is in the design already: {own name: [Fission's name, unit]}."""
        names = cls.__new__(cls)
        names.doc, names.prefix = doc, part["id"].split(".")[0]
        names.rename = {own: new for own, (new, _unit) in table.items()}
        names.units = {own: unit for own, (_new, unit) in table.items()}
        return names

    def text(self, num, unit):
        """The formula of a number as Fission says it, or None for a bare number."""
        if not values.formula(num):
            return None
        return values.expression(num, unit, self.rename, self.units)


def _allowed(name):
    from .. import parameters_core

    try:
        parameters_core.check_name(name, existing=set())
        return True
    except Exception:
        return False


# the lines of a file that Part_ has a method for ("_extrude" for extrude); its other methods are helpers
CONVERTED = ("sketch", "extrude", "cut", "import", "fillet",
             "chamfer", "offset") + build_along.CONVERTED + build_holes.CONVERTED + build_shaping.CONVERTED + build_copies.CONVERTED + build_faces.CONVERTED + build_lip.CONVERTED + build_flange.CONVERTED  # fmt: skip

WHY_NOT = {
    "skin": BETWEEN,
    "sew": BETWEEN,
    "fill": tr("the file does not say how high the new face stands or how it runs, and Fission's Patch could make another one."),
}


class Part_(build_import.Imports):
    """The builder of one part. `sources(id)` gives the body another part of the design was built as,
    `larger(body, gap, names)` a body like it with every face moved outward (`names`: whose formula the gap has),
    `files(told, into)` the solid of a STEP file, `placed(body, told, names)` a copy moved and resized.
    `stopped(exc)`: is that Cancel, and nothing wrong with a line?"""

    def __init__(self, doc, part, body, names=None, sources=None, larger=None, tell=None, files=None, placed=None, stopped=None):
        self.doc, self.plan, self.body = doc, part, body
        self.sources, self.larger, self.files, self.placed = sources, larger, files, placed
        self.tell = tell or (lambda text: None)
        self.stopped = stopped or (lambda exc: False)
        self.names = names or Names(doc, part, part["id"].split(".")[0])
        self.steps = {s["id"]: s for s in part["steps"]}
        self.made, self.traces, self.drawn = {}, {}, {}
        self.regions = {}
        self.findings = []
        self.failed = None  # (step, reason)
        self.loose = None  # the step whose solid only touches the ones before it

    def run(self):
        for i, step in enumerate(self.plan["steps"]):
            if self.plan.get("stop_at") is not None and i >= self.plan["stop_at"]:
                self.failed = (step, step.get("cannot") or tr("the file could not be read from here."))
                break
            if step.get("off"):
                continue
            self.tell(step)
            try:
                self.step(step)
            except Exception as exc:
                if self.stopped(exc):  # (Cancel, while this line built a larger copy of another part: no failed line)
                    raise
                if not isinstance(exc, (Cannot, faces.FaceError, sketches.SketchError, Trouble)):
                    import traceback

                    log("partdown %s line %s: %s" % (step["file"], step["line"], traceback.format_exc()))
                reason = str(exc) or type(exc).__name__
                if self.loose is not None:  # (OpenCASCADE often cannot join anything to such a pair)
                    cause = tr(
                        "Line {line} before it is a likely cause: {step} only touches the solid there.",
                        line=self.loose["line"],
                        step=self.loose["id"],
                    )
                    reason = tjoin(" ", [reason, cause])
                self.failed = (step, reason)
                self._take_back(step)
                break
        return self

    def resume(self, made):
        """The builder of a part that is in the design already (`made`: {key: object}): it knows what each step made."""
        before = None
        for step in self.plan["steps"]:
            obj = made.get(step["key"])
            if obj is None or step["op"] in QUIET:
                continue
            self.made[step["id"]] = obj
            if step["op"] == "sketch":
                self.drawn[step["id"]] = sketches.Drawing(None, rims.whole(obj, step), self.formula, plain=True).lay_out()
                self.regions[step["id"]] = sketches.regions(obj, step)
                continue
            if self._is_pushed(step):
                self.traces[step["id"]] = self._pushed_faces(step, obj)
            else:
                self.traces[step["id"]] = self.trace_again(step, obj) or faces.Trace(before=before, after=obj.Shape)
            self.renamed(step, before, obj.Shape)
            before = obj.Shape
        return self

    def _is_pushed(self, step):
        return bool(step["op"] in ("extrude", "cut") and step.get("sketch") and not step.get("axis") and not step.get("wrap"))

    def _take_back(self, step):
        """The step that failed goes out of the timeline again."""
        for obj in self.half:
            try:
                if obj.TypeId != "PartDesign::Body":
                    bodies.remove_step(obj)
                else:
                    self.doc.removeObject(obj.Name)
            except Exception as exc:
                warn("partdown: %s not taken out: %s" % (step["id"], exc))
        self.half = []
        self.made.pop(step["id"], None)

    def _new_in_body(self, known):
        """What a line made in the body so far, the last first: a step, its path, its planes. known: what was there before."""
        return [o for o in reversed(self.body.Group) if o.Name not in known]

    # -- one line

    def step(self, step):
        op = step["op"]
        self.half = []
        if op in QUIET:
            return
        make = getattr(self, "_" + op) if op in CONVERTED else None
        if make is None:
            raise Cannot(
                tfmt("{feature}: {reason}", feature=op, reason=WHY_NOT[op])
                if op in WHY_NOT
                else tr("{feature} is not converted yet.", feature=op)
            )
        before = self.shape()
        known = {o.Name for o in self.doc.Objects}
        try:
            obj = make(step)
        except Exception:
            self.half = self._new_in_body(known)
            raise
        if obj is None:  # (a line that says to do nothing as its numbers stand)
            self.traces[step["id"]] = faces.Trace(before=before, after=before)
            return
        self.made[step["id"]] = obj
        obj.Label = step["title"]
        if step.get("note"):
            obj.Label2 = step["note"]
        mark(obj, step["key"])
        if op != "sketch":
            self.half = self._new_in_body(known)  # (one that is made and then does not compute goes out again too)
            self._compute(obj)
            self._put_away(known)
            if touching.look(self, step, obj, before):
                self.traces.pop(step["id"], None)  # (its faces are new ones)
                if self._is_pushed(step):
                    self.traces[step["id"]] = self._pushed_faces(step, obj)
            if step["id"] not in self.traces:
                self.traces[step["id"]] = self.trace_again(step, obj) or faces.Trace(before=before, after=self.shape())
            self.renamed(step, before, self.shape())
        self.half = []

    def _put_away(self, known):
        """The sketches that a step took go out of view, as after a command of Fission's own; known: what was there before."""
        for obj in self.doc.Objects:
            if obj.Name not in known:
                for used in obj.OutList:
                    if used.isDerivedFrom("Sketcher::SketchObject"):
                        bodies.set_shown(used, False)

    def shape(self):
        tip = self.body.Tip
        return tip.Shape if tip is not None and not tip.Shape.isNull() else None

    def _tip(self):
        tip = self.body.Tip
        if tip is None or tip.Shape.isNull() or not tip.Shape.Solids:
            raise Cannot(tr("there is no solid yet."))
        return tip

    def _compute(self, obj):
        self.doc.recompute([self.body])  # (what stands on the body waits for its last step)
        state = list(obj.State)
        if "Invalid" in state or "Error" in state or obj.Shape.isNull() or not obj.Shape.Solids:
            why = failed_steps.why(obj).strip()
            if why in ("", "Valid", "Touched"):
                raise Cannot(tr("the step does not build."))
            raise Cannot(tr("the step does not build: {reason}", reason=why))

    def formula(self, num, unit="mm"):
        return self.names.text(num, unit)

    def _signed(self, num, sign, unit="mm"):
        """(value, formula or None) of a number, turned round for sign -1."""
        text = self.formula(num, unit)
        if text and sign < 0:
            text = "-(%s)" % text
        return sign * values.number(num), text

    def _bind(self, obj, path, text):
        from .. import parameters, parameters_core

        expr = parameters_core.to_freecad(text, parameters.user_names(self.doc))
        parameters.set_expression(obj, path, expr)

    # -- sketches

    def _sketch(self, step):
        from .. import extrude, sketch_area_fill

        sketch_area_fill.install()  # (before its first areas: they would get other numbers later)
        sketch = self.body.newObject("Sketcher::SketchObject", step["id"])
        self._place(sketch, step["plane"], step)
        if rims.asked(step):
            rims.one_piece(faces.find(step["plane"]["face"], self.traces, self._tip().Shape))
        drawing = sketches.draw(sketch, step, self.formula)
        self.drawn[step["id"]] = drawing
        extrude.adopt_fusion_side(sketch)
        sketch.MakeInternals = True
        sketch.recompute()
        if "Invalid" in list(sketch.State):
            raise Cannot(tr("the sketch cannot be solved."))
        self.regions[step["id"]] = sketches.regions(sketch, step)
        follow.attach(sketch, step, drawing, self.names)
        now.remember(sketch, drawing)
        return sketch

    def _place(self, sketch, plane, step=None, matters=True):
        """(`matters`: something in the sketch depends on which way its x points)"""
        on = plane["on"]
        if on in ROLE:
            origin = next(f for f in self.body.Origin.OriginFeatures if f.Role == ROLE[on])
            sketch.AttachmentSupport = (origin, [""])
            sketch.MapMode = "FlatFace"
            at = plane.get("at") or 0.0
            sketch.AttachmentOffset = App.Placement(App.Vector(0, 0, values.number(at)), App.Rotation())
            if self.formula(at):
                self._bind(sketch, "AttachmentOffset.Base.z", self.formula(at))
            return
        if on == "mid":
            return self._between(sketch, step, plane)
        if on == "frame":
            return self._on_frame(sketch, step, plane["frame"], matters=matters)
        if build_places.local(plane["face"]):
            return self._on_local(sketch, step, plane, step["op"] == "sketch")
        tip = self._tip()
        name, face, way = faces.one_flat(plane["face"], self.traces, tip.Shape)
        if build_places.slopes(way):
            return self._on_slope(sketch, step, plane, tip, name, way, matters)
        wanted = self._on_face(face, way, plane.get("origin"))
        sketch.AttachmentSupport = [(tip, name)]
        sketch.MapMode = "FlatFace"
        sketch.positionBySupport()
        sketch.AttachmentOffset = sketch.Placement.inverse().multiply(wanted)
        if abs(way.y - 1.0) < 1e-9:
            from .. import extrude

            extrude.mark_front(sketch)

    def _on_face(self, face, way, origin=None):
        """Where the language puts x, y and [0, 0] on a flat face."""
        x = build_places.level(way)
        start = App.Vector(*(values.number(c) for c in origin)) if origin else App.Vector()
        start = start + way * (face.CenterOfMass - start).dot(way)
        return App.Placement(start, App.Rotation(x, way.cross(x), way, "ZXY"))

    # -- extrude and cut

    def _profile(self, step):
        name = step["sketch"]
        sketch = self.made.get(name)
        if sketch is None:
            raise Cannot(tr("its sketch {name} was not built.", name=name))
        return sketch, [(sketch, sub) for sub, _point in self.regions[name]]

    def _side(self, sketch):
        """+1 when Fission counts along the sketch's own direction, -1 when against it."""
        from .. import extrude

        return 1.0 if extrude.fusion_side(sketch) > 0 else -1.0

    def _extrude(self, step):
        return self._pushed(step, "join", 1.0)

    def _cut(self, step):
        if step.get("import"):
            return self._cut_import(step)
        if step.get("above") or step.get("below"):
            return self._cut_side(step)
        if step.get("axis"):
            return self._turned(step, "intersect" if step.get("outside") else "cut")
        if step.get("along") or step.get("loft"):
            return self._cut_along(step)
        if not step.get("sketch"):
            raise Cannot(tr("cut with a surface: {reason}", reason=BETWEEN))
        self._tip()
        return self._pushed(step, "intersect" if step.get("outside") else "cut", -1.0)

    def _pushed(self, step, operation, way):
        from .. import extrude

        if step.get("wrap"):
            return self._wrapped(step)
        if step.get("upright"):
            raise Cannot(tr("upright: is not converted yet."))
        sketch, profile = self._profile(step)
        side = self._side(sketch) * way * (-1.0 if step.get("down") else 1.0)
        options, formulas = {"operation": operation, "bodies": None, "apart": True}, {}
        size = step.get("height", step.get("depth"))
        if step.get("to"):
            tip = self._tip()
            name = faces.find(step["to"], self.traces, tip.Shape)
            options.update(extent="to_object", extent_object=(tip, name[0]), distance=side)
        elif size is None:
            # right through: inward from a face, on both sides of a plane
            if self.steps[step["sketch"]]["plane"]["on"] == "face":
                options.update(extent="all", distance=side)
            else:
                options.update(direction="two_sides", extent="all", extent2="all")
        else:
            value, text = self._signed(size, side)
            options.update(extent="distance", distance=value)
            if step.get("both"):
                options.update(direction="symmetric", measurement="whole", distance=abs(value))
                text = self.formula(size)
            if text:
                formulas["distance"] = text
        if step.get("from"):
            value, text = self._signed(step["from"], side)
            options.update(start="offset", start_offset=value)
            if text:
                formulas["start_offset"] = text
        if step.get("draft"):
            options["taper"] = -values.number(step["draft"])
            if self.formula(step["draft"], "deg"):
                formulas["taper"] = "-(%s)" % self.formula(step["draft"], "deg")
        options["expressions"] = formulas
        feature = extrude.make(self.body, profile, options, step["id"])
        if step.get("draft"):
            try:
                self._compute(feature)  # (how its sides lean is told by what it made)
            except Cannot:
                if size is not None or step.get("to"):
                    raise
                raise Cannot(tr("right through, Fission's cut runs far past the part, and with this draft its sides meet "
                             "on the way. With depth: it can be made."))  # fmt: skip
        self.traces[step["id"]] = self._pushed_faces(step, feature)
        return feature

    def _pushed_faces(self, step, obj):
        """The surfaces an extrude or cut leaves: its two ends and its walls, by the pieces of the sketch."""
        sketch = self.made[step["sketch"]]
        side = self._side(sketch) * (-1.0 if step["op"] == "cut" else 1.0) * (-1.0 if step.get("down") else 1.0)
        place = sketch.Placement
        along = place.Rotation.multVec(App.Vector(0, 0, 1)) * self._side(sketch) * side
        size = step.get("height", step.get("depth"))
        begin = values.number(step["from"]) if step.get("from") else 0.0
        kept = begin  # (where a draft keeps the size of the sketch)
        if size is None:
            begin, size = -1e4, 2e4
        else:
            size = values.number(size)
            if step.get("both"):
                begin -= size / 2.0
        profile = [sketch.InternalShape.getElement(sub[len("Internal"):]).copy() for sub, _p in
                   self.regions[step["sketch"]]]  # fmt: skip
        for face in profile:
            face.transformShape(place.toMatrix(), True)
        start = [f.translated(along * begin) for f in profile]
        end = [f.translated(along * (begin + size)) for f in profile]
        pieces, sides, curves = {}, [], []
        for key, curve in self.drawn[step["sketch"]].pieces():
            edge = curve.toShape()
            edge.transformShape(place.toMatrix(), True)
            wall = edge.translated(along * begin).extrude(along * size)
            pieces.setdefault(key, []).extend(wall.Faces)
            curves.append((key, edge.translated(along * kept)))
            sides += wall.Faces
        cut = step["op"] == "cut"
        through = step.get("height", step.get("depth")) is None
        parts = {"walls" if cut else "sides": sides}
        if not through:
            parts["floor" if cut else "end"] = end
            parts["mouth" if cut else "start"] = start
        elif step.get("to"):
            parts["mouth" if cut else "start"] = profile
        if step.get("draft"):
            return self._leaned(parts, curves, build_along.tool_of(obj), place.Base + along * kept, along)
        return faces.Trace(parts, pieces)

    @staticmethod
    def _leaned(parts, curves, tool, kept, along):
        """The Trace of a step with draft, its sides as they lean. The solid keeps its size in the plane through `kept`:
        every side begins there, on its piece of the sketch (`curves`), or in the corner between two."""

        def off(point):
            return abs((point - kept).dot(along))

        pieces, sides, ends = {}, [], {}
        for face in tool.Faces:
            way, point = faces.flat_way(face), face.Vertexes[0].Point
            if way is not None and abs(way.dot(along)) > 1.0 - 1e-9:
                for word in ("start", "end", "mouth", "floor"):
                    if word in parts and abs((parts[word][0].Vertexes[0].Point - point).dot(along)) < faces.NEAR:
                        ends.setdefault(word, []).append(face)
                continue
            if all(off(v.Point) > faces.NEAR for v in face.Vertexes):
                continue  # (the end, where the step goes up to a face)
            sides.append(face)
            for edge in (e for e in face.Edges if not e.Degenerated):
                first, long = edge.FirstParameter, edge.LastParameter - edge.FirstParameter
                spots = [edge.valueAt(first + long * k) for k in (0.25, 0.5, 0.75)]
                if any(off(p) > faces.NEAR for p in spots):
                    continue
                for key, curve in curves:
                    if all(Part.Vertex(p).distToShape(curve)[0] < faces.NEAR for p in spots):
                        pieces.setdefault(key, []).append(face)
        parts.update(ends)
        parts["walls" if "walls" in parts else "sides"] = sides
        return faces.Trace(parts, pieces)

    # -- frames on the built part

    def frame(self, step):
        """The placement of a frame on a face or an axis of the finished part."""
        shape = self._tip().Shape
        if step.get("axis"):
            if not step.get("at"):
                raise Cannot(tr("axis() needs at: the face that the frame lies on."))
            axis, on = self._axis_of(step, shape)
            _name, face, way = faces.one_flat(step["at"], self.traces, shape)
            if abs(axis.dot(way)) < 1e-9:
                raise Cannot(tr("the axis does not cross the face it is counted from."))
            at = on + axis * ((face.CenterOfMass - on).dot(way) / axis.dot(way))
            z = axis if axis.dot(way) > 0 else axis * -1.0
        elif step.get("face"):
            _name, face, z = faces.one_flat(step["face"], self.traces, shape)
            told = [values.number(c) for c in step.get("at") or (0.0, 0.0)]
            if len(told) == 2:
                at = self._on_face(face, z).multVec(App.Vector(*told, 0))
            else:
                at = App.Vector(*told)
                at = at + z * (face.CenterOfMass - at).dot(z)
        else:
            raise Cannot(tr("this frame is not converted yet."))
        return App.Placement(at, App.Rotation(App.Vector(0, 0, 1), z))

    # -- copies of steps

    def _origin(self, role):
        return (next(f for f in self.body.Origin.OriginFeatures if f.Role == role), "")

    # -- edges and faces

    def _dressed(self, step, kind):
        from .. import blend, fillet_core, fillet_sets

        special = self._rounds(step, kind)
        if special is not None:
            return special
        tip = self._tip()
        refs = faces.edges(step["edges"], self.traces, tip.Shape)
        spec = fillet_core.default_spec(kind)
        row = fillet_core.new_set(kind)
        size = step["size"]
        row["tangent_chain"] = step.get("run_on") is not False
        row["count"] = len(refs)
        row["radius" if kind == "fillet" else "distance"] = values.number(size)
        spec["sets"] = [row]
        try:
            fillet_sets.compute(tip.Shape, spec, refs)
            feature = fillet_sets.make(self.body, tip, spec, refs, name=step["id"])
        except blend.BlendError as exc:
            raise Cannot(str(exc))
        text = self.formula(size)
        if text:
            self._bind(feature, "Size1", text)
        return feature

    def _fillet(self, step):
        return self._dressed(step, "fillet")

    def _chamfer(self, step):
        return self._dressed(step, "chamfer")

    def _offset(self, step):
        from .. import presspull

        tip = self._tip()
        names = faces.find(step["faces"], self.traces, tip.Shape)
        value, text = self._signed(step["by"], 1.0)
        feature = presspull.make(self.body, tip, names, value, step["id"], "OffsetFace")
        if step.get("within"):
            name = step["within"]
            sketch, plan = self.made.get(name), self.steps[name]
            if sketch is None:
                raise Cannot(tr("its sketch {name} was not built.", name=name))
            both = step.get("both") or plan["plane"]["on"] == "face"
            side = 0 if both else (-1 if step.get("down") else 1)
            presspull.stay_within(feature, sketch, [sub for sub, _point in self.regions[name]], side)
        if text:
            self._bind(feature, "Distance", text)
        self._compute(feature)
        self._go_along(step, [tip.Shape.getElement(n) for n in names], feature, value)
        return feature

    def _go_along(self, step, old, feature, distance):
        """The moved faces keep their names (block.top is where it went); the step's own are the new walls."""
        from .. import presspull_within

        try:
            moved = presspull_within.caps(old, distance)
        except Exception:
            return  # (then they are the step's, as all that is new)
        for trace in self.traces.values():
            trace.all()
            for lists in (trace.parts, trace.pieces):
                for word, surfaces in lists.items():
                    more = [cap for face, cap in zip(old, moved) if faces.lies_on(face, surfaces)]
                    if len(moved) != len(old):
                        more = moved if any(faces.lies_on(face, surfaces) for face in old) else []
                    lists[word] = list(surfaces) + more
        new = faces.Trace(before=feature.BaseFeature.Shape, after=feature.Shape).all()
        self.traces[step["id"]] = faces.Trace({"new": [f for f in new if not faces.lies_on(f, moved)]})
