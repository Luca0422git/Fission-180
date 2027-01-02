# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft, split, cuts by a plane, rib and thicken of a Partdown part (no Qt)."""

import math

import FreeCAD as App
import Part

from . import faces, sketches, values
from .build_along import PathDrawing
from .build_holes import Holes
from .making import BETWEEN, Cannot, turned_to, vector
from .now import ROLE
from ..i18n import tr

CONVERTED = ("draft", "split", "rib", "thicken")
LOOKS = {"xy": App.Vector(0, 0, 1), "xz": App.Vector(0, -1, 0), "yz": App.Vector(1, 0, 0)}


class Shaping(Holes):
    # -- planes

    def _plane(self, step, plane, suffix=".plane"):
        """((object, face name) of a plane that a line names, the way it looks): an origin plane, a face, or a
        construction plane of its own that follows the numbers."""
        on = plane["on"]
        if on in ROLE and not (plane.get("at") and (values.number(plane["at"]) or self.formula(plane["at"]))):
            return self._origin(ROLE[on]), LOOKS[on]
        if on == "face":
            tip = self._tip()
            name, _face, way = faces.one_flat(plane["face"], self.traces, tip.Shape)
            return (tip, name), way
        obj = self.body.newObject("PartDesign::Plane", step["id"] + "_plane")
        if on in ROLE:
            x = App.Vector(*(plane["x"]))
            place = App.Placement(vector(plane["origin"]), turned_to(LOOKS[on], x))
            far = [plane["at"] if k > 0 else sketches.minus(plane["at"]) if k else 0 for k in LOOKS[on]]
            self._at(obj, place, far)
        elif on == "mid":
            self._between(obj, step, plane)
        else:
            self._on_frame(obj, step, plane["frame"], matters=False)
        self._own(obj, step, suffix, "plane")
        self.doc.recompute([obj])
        return (obj, ""), obj.Placement.Rotation.multVec(App.Vector(0, 0, 1))

    # -- draft

    def _draft(self, step):
        from .. import drafting

        tip = self._tip()
        names = faces.find(step["faces"], self.traces, tip.Shape)
        plane, way = self._plane(step, step["from"])
        for name in names:
            face = tip.Shape.getElement(name)
            if self._leans(face, way):
                raise Cannot(tr("{face} leans already, and the line does not say whether its angle is added to that.", face=faces.said(step["faces"][0])))
        options = {"angle": values.number(step["angle"]), "tangent": False, "draft_type": "fixed", "angle_mode": "absolute",
                   "sides": "symmetric" if step.get("both") else "one"}  # fmt: skip
        options["flip"] = drafting.pull_direction(plane).dot(way) < 0
        try:
            drafting.check(tip.Shape, plane, names, options, into=tip)
            return drafting.make(self.body, tip, plane, names, options, step["id"], self.formula(step["angle"], "deg") or "")
        except drafting.DraftError as exc:
            raise Cannot(str(exc))

    def _leans(self, face, way):
        """A face that does not run along `way` already."""
        u0, u1, v0, v1 = face.ParameterRange
        for k in (0.31, 0.5, 0.83):
            normal = face.normalAt(u0 + (u1 - u0) * k, v0 + (v1 - v0) * k)
            if abs(normal.dot(way)) > 1e-6:
                return True
        return False

    def renamed(self, step, before, after):
        """The faces that a step moved keep their names: the surfaces they lie on now are added to those of the
        lines that made them."""
        if step["op"] != "draft" or before is None:
            return
        olds = [before.getElement(n) for n in faces.find(step["faces"], self.traces, before)]
        self._keep_names(olds, [f for f in after.Faces if not faces.lies_on(f, before.Faces)], values.number(step["angle"]) + 2.0)

    def _keep_names(self, olds, news, turned):
        """`olds`: the faces before; `news`: faces that are not where one was. Each gets the names of the nearest old
        one that looks about the same way (at most `turned` degrees apart)."""
        rows = []
        for face in news:
            point, normal = faces.inside_point(face)
            spot, found = Part.Vertex(point), []
            for old in olds:
                try:
                    far, points, _infos = old.distToShape(spot)
                    u, v = old.Surface.parameter(points[0][0])
                    if math.degrees(old.normalAt(u, v).getAngle(normal)) <= turned:
                        found.append((far, old))
                except Exception:
                    continue
            if found:
                rows.append((min(found, key=lambda row: row[0])[1], face))
        self._add_names(rows)

    def _add_names(self, rows):
        """[(a face before, a face now)]: the new one has the names of the old one too."""
        for trace in self.traces.values():
            trace.all()
            for group in [trace.parts, trace.pieces] + trace.each:
                for surfaces in group.values():
                    surfaces += [new for old, new in rows if faces.lies_on(old, surfaces)]
            for old, new in rows:
                way = next((w for one, w in trace.looked if faces.lies_on(old, [one])), None) or faces.flat_way(old)
                if way is not None:
                    trace.looked.append((new, way))

    # -- everything on one side of a plane

    def _beside(self, step, plane, half=None):
        """A cut of everything above a plane, or below it where `half` (a NUM) is 1."""
        from .. import extrude, sketch_area_fill

        tip = self._tip()
        sketch_area_fill.install()
        sketch = self.body.newObject("Sketcher::SketchObject", step["id"] + "_side")
        self._place(sketch, plane, step, matters=False)
        self._own(sketch, step, ".side", "side")
        box = tip.Shape.BoundBox
        far = math.ceil((box.DiagonalLength + (box.Center - sketch.Placement.Base).Length) / 10.0) * 100.0
        square = {"id": "side", "kind": "rect", "width": 2 * far, "height": 2 * far, "center": [0, 0]}
        sketches.draw(sketch, {"id": sketch.Name, "op": "sketch", "plane": plane, "shapes": [square], "names": {}, "area": "side"},
                      self.formula)  # fmt: skip
        extrude.adopt_fusion_side(sketch)
        sketch.recompute()
        extrude.ensure_regions(sketch)
        way = values.num(values.product([("*", values.plain(far)), ("*", values.plus(values.plain(1), values.minus(
            values.times(values.quantity(half), 2))))])) if half is not None else far  # fmt: skip
        distance, text = self._signed(way, self._side(sketch))
        options = {"operation": "cut", "bodies": None, "apart": True, "extent": "distance", "distance": distance,
                   "expressions": {"distance": text} if text else {}}  # fmt: skip
        feature = extrude.make(self.body, [(sketch, "InternalFace1")], options, step["id"])
        self.traces[step["id"]] = self._trace_beside(sketch, far)
        return feature

    def _trace_beside(self, sketch, far):
        face = Part.makePlane(2 * far, 2 * far, App.Vector(-far, -far, 0))
        face.transformShape(sketch.Placement.toMatrix(), True)
        return faces.Trace({"floor": [face]})

    def _split(self, step):
        if step.get("surface"):
            raise Cannot(tr("split along a surface: {reason}", reason=BETWEEN))
        half = values.number(step["half"])
        if half not in (0, 1):
            raise Cannot(tr("half: is 0 (below the plane) or 1 (above it)."))
        return self._beside(step, step["by"], step["half"])

    def _cut_side(self, step):
        """cut(above:) and cut(below:)"""
        return self._beside(step, step["above"]) if step.get("above") else self._beside(step, step["below"], 1)

    # -- rib

    def _rib(self, step):
        from .. import rib

        self._tip()
        points = step["points"]
        sketch = self.body.newObject("Sketcher::SketchObject", step["id"] + "_line")
        self._place(sketch, step["on"], step)
        PathDrawing(sketch, step, points, self.formula, 0).draw()
        sketch.recompute()
        self._own(sketch, step, ".line", "line")
        flat = [App.Vector(*(values.number(c) for c in p), 0) for p in points]
        chord = flat[-1] - flat[0]
        if chord.Length < 1e-9:
            raise Cannot(tr("the line of a rib ends where it starts."))
        square = App.Vector(-chord.y, chord.x, 0).normalize()
        options = {"kind": "rib", "thickness": values.number(step["thickness"]), "thickness_side": "symmetric", "depth_type": "to_next"}
        toward = None
        if step.get("toward"):
            told = App.Vector(*(values.number(c) for c in step["toward"]), 0)
            toward = told.normalize() if told.Length > 1e-9 else told
            if abs(abs(toward.dot(square)) - 1.0) > 1e-9:
                raise Cannot(tr("a rib that grows another way than square to its line is not converted yet: Fission's Rib cannot."))
        elif len(points) > 2:
            raise Cannot(tr("a rib from a line with corners needs toward: which way it grows."))
        refs = [(sketch, "Edge%d" % (i + 1)) for i in range(len(points) - 1)]
        try:
            before = self.shape()
            feature = rib.build(refs, options, step["id"])
            if toward is not None:
                self.doc.recompute([self.body])
                grown = feature.Shape.cut(before)
                middle = sketch.Placement.multVec((flat[0] + flat[-1]) * 0.5)
                if not grown.Solids or (grown.CenterOfGravity - middle).dot(sketch.Placement.Rotation.multVec(toward)) < 0:
                    rib.build(refs, dict(options, flip=True), feature=feature)
        except rib.RibError as exc:
            raise Cannot(str(exc))
        text = self.formula(step["thickness"])
        if text:
            self._bind(feature, "Thickness", text)
        return feature

    # -- thicken

    def _thicken(self, step):
        """A layer on some faces in place of the solid: a Shell that leaves every other face open."""
        from .. import shelling

        tip = self._tip()
        side = step.get("side")
        if side not in ("outside", "inside"):
            if side == "both":
                raise Cannot(tr("thicken needs side: outside or inside here: how thick each side of `both` is, is not told."))
            raise Cannot(tr("thicken needs side: outside or inside here."))
        names = faces.find(step["faces"], self.traces, tip.Shape)
        open_ = ["Face%d" % (i + 1) for i in range(len(tip.Shape.Faces)) if "Face%d" % (i + 1) not in names]
        if not open_:
            raise Cannot(tr("a layer on every face of the solid is a shell without an opening: write it as one."))
        if not self._square(tip.Shape, names):
            raise Cannot(tr("the faces beside the layer do not stand square on it, and how its rim lies there is not told."))
        options = {side: values.number(step["thickness"]), "direction": side, "tangent": False, "shell_type": "sharp"}
        text = self.formula(step["thickness"])
        try:
            return shelling.make(self.body, tip, open_, options, step["id"], formulas={side: text} if text else None)
        except shelling.ShellError as exc:
            raise Cannot(str(exc))

    def _square(self, shape, names):
        """Every other face that meets these stands square on them."""
        picked = [shape.getElement(n) for n in names]
        others = [f for i, f in enumerate(shape.Faces, start=1) if "Face%d" % i not in names]
        for face in picked:
            for edge in face.Edges:
                if edge.Degenerated:
                    continue
                for other in others:
                    if not any(edge.isSame(e) for e in other.Edges):
                        continue
                    for k in (0.2, 0.5, 0.8):
                        at = edge.valueAt(edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * k)
                        a, b = (f.normalAt(*f.Surface.parameter(at)) for f in (face, other))
                        if abs(a.dot(b)) > 1e-6:
                            return False
        return True


