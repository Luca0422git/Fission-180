# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a sketch, a hole or a copy stands in a Partdown part when that is not one of the three planes or a level
face: a face that slopes, the plane between two faces, a frame (no Qt).

What stands on a face is attached to the face and to a point (the part's origin, or the one that the file tells), so its
zero stays where the perpendicular from that point meets the face, also when a parameter tilts or moves the face."""

import math

import FreeCAD as App

from . import faces, values
from .build_along import Along
from .making import Cannot, turned_to, vector
from ..i18n import tr, trn

UP = App.Vector(0, 0, 1)
FAR = 1e-9


def level(way):
    """The x of a sketch on a plane that looks `way`: as the language has it for the six directions; else level, to the
    right for one who looks at the plane from outside (which is the rule those four upright ones follow too)."""
    word = next((w for w, v in faces.TOWARD.items() if v.dot(way) > 1.0 - 1e-9), None)
    if word is not None:
        return App.Vector(*faces.ACROSS[word])
    return UP.cross(way).normalize()


def slopes(way):
    return not any(v.dot(way) > 1.0 - 1e-9 for v in faces.TOWARD.values())


def local(terms):
    """The faces are named as those of one copy, with places as on its original."""
    return any(t.get("local") for t in terms or [])


def mixed(factors, nums, more=0.0):
    """factor * num + ... + more as a NUM, with the formulas."""
    terms = []
    for factor, num in zip(factors, nums):
        factor = 0.0 if abs(factor) < 1e-12 else round(factor) if abs(factor - round(factor)) < 1e-12 else factor
        if factor and (values.number(num) or values.formula(num)):
            quantity = values.quantity(num)
            terms.append(("+" if factor > 0 else "-", values.times(quantity, abs(factor))))
    if abs(more) > 1e-12 or not terms:
        terms.append(("+" if more >= 0 else "-", values.plain(abs(more))))
    return values.num(values.total(terms))


class Places(Along):
    def _upon(self, obj, support, wanted, step, origin=None, suffix=".zero"):
        """`obj` on a flat face or plane (`support`), its place there `wanted` (its origin: the foot of the
        perpendicular from the part's origin, or from the point `origin`)."""
        spot = self._origin("Origin")
        if origin is not None:
            place = App.Placement(vector(origin), App.Rotation())
            spot = (self._datum("Point", step, place, origin, suffix, "point"), "")
        obj.AttachmentSupport = [support, spot]
        obj.MapMode = "TangentPlane"
        obj.positionBySupport()
        obj.AttachmentOffset = App.Placement(App.Vector(), obj.Placement.Rotation.inverted().multiply(wanted.Rotation))
        return obj

    def _at(self, obj, place, origin, z=None, x=None, lift=0.0):
        """`obj` at a place that the file tells in numbers, with their formulas. (`lift`: so much further along z)"""
        obj.AttachmentSupport = [self._origin("XY_Plane")]
        obj.MapMode = "ObjectZ" if obj.TypeId == "PartDesign::Line" else "FlatFace"
        along = place.Rotation.multVec(UP)
        obj.AttachmentOffset = App.Placement(place.Base + along * lift, place.Rotation)
        if any(self.formula(c, "") for v in (z, x) if v for c in v):
            self._bind_place(obj, origin, z, x, lift)
            return obj
        for k, axis in enumerate("xyz"):
            text = self.formula(mixed([1.0], [origin[k]], along[k] * lift))
            if text:
                self._bind(obj, "AttachmentOffset.Base." + axis, text)
        return obj

    def _bind_place(self, obj, origin, z, x, lift):
        """The whole place as one expression: the directions have formulas too."""
        from .. import parameters

        def part(num, unit):
            text = self._expression(num, unit)
            return "%.17g" % values.number(num) if text is None else "(%s)%s" % (text, " / (1 mm)" if unit else "")

        def way(nums):
            return "vector(%s)" % "; ".join(part(c, "") for c in nums)

        out = "vnormalize(%s)" % way(z)
        up = "vnormalize(vcross(%s; %s))" % (out, way(x))  # no-tr
        rows = ("vcross(%s; %s)" % (up, out), up, out)
        cells = []
        for k in range(3):
            unit = "vector(%s)" % "; ".join("1" if i == k else "0" for i in range(3))
            row = ["vdot(%s; %s)" % (r, unit) for r in rows]
            cells += row + ["%s + %.17g * %s" % (part(origin[k], "mm"), lift, row[2])]
        parameters.set_expression(obj, "AttachmentOffset", "placement(matrix(%s; 0; 0; 0; 1))" % "; ".join(cells))  # no-tr

    # -- planes for a sketch

    def _on_slope(self, sketch, step, plane, tip, name, way, matters=True):
        """A sketch on a face that slopes."""
        self._upon(sketch, (tip, name), App.Placement(App.Vector(), turned_to(way, level(way))), step, plane.get("origin"))
        if matters:
            self.note(step, tr("The file does not say which way a sketch lies on a face that slopes. It lies with its x level "
                            "and its y up the slope, as on an upright face."))  # fmt: skip

    def _on_local(self, sketch, step, plane, drawn=True):
        """A sketch on a face of a copy, lying on it as one on the same face of the original lies there."""
        if len(plane["face"]) != 1 or not plane["face"][0].get("copy"):
            raise Cannot(tr("local() needs one face of one copy."))
        term, tip = plane["face"][0], self._tip()
        moves = faces.moves_of(term, self.traces)
        if drawn and any(isinstance(m, tuple) for m in moves):
            raise Cannot(tr("which way round a sketch lies on a mirrored face is not told exactly enough."))
        place, start = self._original_place(term, plane.get("origin"))
        x = faces.turned(place.Rotation.multVec(App.Vector(1, 0, 0)), moves)
        name, _face, way = faces.one_flat(plane["face"], self.traces, tip.Shape)
        spot = self._carried(term, start or [0, 0, 0])
        wanted = App.Placement(App.Vector(), turned_to(way, x))
        self._upon(sketch, (tip, name), wanted, step, spot if start or any(values.number(c) or values.formula(c) for c in spot) else None)
        turning = any(values.formula(c) for copy in term["copy"] for c in self._turn_of(copy))
        if turning and not self._turns_along(sketch, term, place):
            raise Cannot(tr("a sketch or hole on a copy that a param turns is not converted yet."))

    def _original_place(self, term, origin):
        """(Where a sketch on the face of the original lies, its origin in NUMs)"""
        plain = {k: v for k, v in term.items() if k not in ("copy", "local")}
        _name, face, way = faces.one_flat([plain], self.traces, self._tip().Shape)
        return self._on_face(face, way, origin), origin

    def _turn_of(self, copy):
        """The NUMs by which a spin turns its copies."""
        step = self.steps[copy["step"]]
        return [step[k] for k in ("count", "step") if step.get(k) is not None] if step["op"] == "spin" else []

    def _turns_along(self, sketch, term, place):
        """The copy's face has its own x turned with it: what lies on it turns with it too."""
        tip = self._tip()
        plain = {k: v for k, v in term.items() if k not in ("copy", "local")}
        name, _face, _way = faces.one_flat([plain], self.traces, tip.Shape)
        first, kept = (tip, name), (sketch.AttachmentSupport, sketch.AttachmentOffset)
        try:
            sketch.AttachmentSupport, sketch.AttachmentOffset = [first, self._origin("Origin")], App.Placement()
            sketch.positionBySupport()
            raw = sketch.Placement.Rotation.inverted().multiply(place.Rotation)
        finally:
            sketch.AttachmentSupport, sketch.AttachmentOffset = kept
            sketch.positionBySupport()
        return raw.isSame(kept[1].Rotation, 1e-7)

    def _carried(self, term, point):
        """A point of the original after the moves of its copy, with the formulas."""
        for copy in reversed(term["copy"]):
            step, k = self.steps[copy["step"]], int(values.number(copy.get("index") or 0)) + 1
            if step["op"] == "repeat" and step.get("by"):
                point = [values.num(values.plus(values.quantity(p), values.times(values.quantity(b), k))) for p, b in zip(point, step["by"])]
            elif step["op"] == "repeat":
                first, there = step["at"][0], step["at"][k]
                point = [values.num(values.total([("+", values.quantity(p)), ("+", values.quantity(t)), ("-", values.quantity(f))]))
                         for p, t, f in zip(point, there, first)]  # fmt: skip
            elif step["op"] == "mirror":
                point = self._mirrored(point, step["across"], copy)
            else:
                point = self._spun(point, step, k)
        return point

    def _mirrored(self, point, plane, copy):
        plane = {"on": plane} if isinstance(plane, str) else plane
        move = self.traces[copy["step"]].moves()[0]
        far = -2.0 * (App.Vector(*(values.number(c) for c in point)) - move[1]).dot(move[2])
        k = {"xy": 2, "xz": 1, "yz": 0}.get(plane["on"])
        if k is None:  # (a face or a plane between faces: its place is not a formula)
            return [mixed([1.0], [p], far * w) for p, w in zip(point, move[2])]
        at = values.quantity(plane.get("at") or 0)
        at = values.minus(at) if plane["on"] == "xz" else at
        point = list(point)
        point[k] = values.num(values.plus(values.times(at, 2), values.minus(values.quantity(point[k]))))
        return point

    def _spun(self, point, step, k):
        """The point turned k times about the spin's axis."""
        about = step.get("about") or "z"
        origin, way = [0, 0, 0], {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}.get(about if isinstance(about, str) else "")
        if way is None:
            origin, way = about["place"]["origin"], App.Vector(*(values.number(c) for c in about["place"]["z"])).normalize()
            if any(values.formula(c) for c in about["place"]["z"]):
                raise Cannot(tr("a sketch or hole on a copy that is spun about a direction with a param is not converted yet."))
        if step.get("step") is not None:
            angle = values.times(values.quantity(step["step"]), k)
        else:
            angle = values.product([("*", values.plain(360 * k)), ("/", values.quantity(step["count"]))])
        turn = math.radians(values.number(values.num(angle)))
        cos, sin = self._wave("cos", angle, turn), self._wave("sin", angle, turn)
        out = []
        for i in range(3):
            terms = [("+", values.quantity(origin[i]))]
            for j in range(3):
                off = values.plus(values.quantity(point[j]), values.minus(values.quantity(origin[j])))
                if abs(off.value) < 1e-12 and values.formula(values.num(off)) is None:
                    continue
                same, cross = way[i] * way[j], {(0, 1): -way[2], (0, 2): way[1], (1, 0): way[2], (1, 2): -way[0],
                                                (2, 0): -way[1], (2, 1): way[0]}.get((i, j), 0.0)  # fmt: skip
                even = (1.0 if i == j else 0.0) - same
                for factor, wave in ((same, None), (even, cos), (cross, sin)):
                    if abs(factor) > 1e-12:
                        product = values.times(off, factor)
                        terms.append(("+", product if wave is None else values.product([("*", product), ("*", wave)])))
            out.append(values.num(values.total(terms)))
        return out

    def _wave(self, name, angle, turn):
        if values.formula(values.num(angle)) is None:
            return values.plain(getattr(math, name)(turn))
        return values.Quantity(getattr(math, name)(turn), 0, 0, ("call", name, (angle.tree,)))

    def _local_points(self, step, points):
        """The places of holes on a copy, told as on the original: two numbers each for the sketch on the copy."""
        term = step["faces"][0]
        place, _start = self._original_place(term, None)
        flipped = sum(isinstance(m, tuple) for m in faces.moves_of(term, self.traces)) % 2
        out = []
        for point in points:
            flat = self._flat_point(point, place)
            if flipped and len(point) == 2 and (values.number(point[1]) or values.formula(point[1])):
                raise Cannot(tr("which way the second number counts on a mirrored face is not told exactly enough: three numbers say it."))
            out.append([flat[0], mixed([-1.0], [flat[1]])] if flipped else flat)
        return out

    def _between(self, sketch, step, plane):
        """A sketch halfway from one face to another: it looks towards the second."""
        from .. import construct

        tip = self._tip()
        (a, one, _way), (b, two, looks) = (faces.one_flat(terms, self.traces, tip.Shape) for terms in plane["faces"])
        gap = (two.CenterOfMass - one.CenterOfMass).dot(looks)
        if one.normalAt(0, 0).cross(two.normalAt(0, 0)).Length > 1e-7:
            raise Cannot(tr("the plane between two faces that are not parallel is not told."))
        if abs(gap) < 1e-7:
            raise Cannot(tr("the two faces lie in one plane."))
        way = looks if gap > 0 else looks * -1.0
        try:
            datum = construct.make(self.body, "Midplane", [(tip, a), (tip, b)])
        except construct.ConstructError as exc:
            raise Cannot(str(exc))
        self._own(datum, step, ".middle", "middle")
        self.doc.recompute([datum])
        self._upon(sketch, (datum, ""), App.Placement(App.Vector(), turned_to(way, level(way))), step)
        if slopes(way):
            self.note(step, tr("The file does not say which way a sketch lies on a plane that slopes. Its x is level."))

    # -- frames

    def _axis_of(self, step, shape):
        """(direction, a point) of the axis that a frame lies on; of several holes the one that step["nth"] says."""
        rows = [row for name in step["axis"] for row in self._rounds_of(name)]
        nth = step.get("nth")
        if nth is not None and nth >= len(rows):
            raise Cannot(trn(
                "{steps} makes {n} hole here, not {number}.",
                "{steps} makes {n} holes here, not {number}.",
                len(rows), steps=" + ".join(step["axis"]), number=nth + 1,
            ))
        term = rows[nth or 0] if rows else {"step": step["axis"][0]}
        for name in faces.find([term], self.traces, shape):
            surface = shape.getElement(name).Surface
            if type(surface).__name__ in ("Cylinder", "Cone"):
                return surface.Axis, surface.Center
        raise Cannot(tr("{step} has no round face to take an axis from.", step=step["axis"][0]))

    def _rounds_of(self, name):
        """What names each of the holes that a step made, in the order of the file."""
        step, trace = self.steps[name], self.traces.get(name)
        if step["op"] == "hole" and trace is not None and trace.each:
            return [{"step": name, "index": k} for k in range(len(trace.each))]
        if step["op"] in ("repeat", "spin", "mirror") and trace is not None and trace.moves:
            return [dict(row, copy=[{"step": name, "index": k}] + row.get("copy", []))
                    for k in range(len(trace.moves())) for of in step["of"] for row in self._rounds_of(of)]  # fmt: skip
        return [{"step": name}]

    def _on_frame(self, obj, step, name, lift=0.0, matters=True):
        """A sketch at a frame of this part, as far as the part is built. `lift`: moved so far along its z."""
        told = self.steps[name]
        if told.get("spin"):
            raise Cannot(tr("{name} is a set of frames, and here one is needed.", name=name))
        unsure = tr("The file does not say which way the x of {name} points. It lies level.", name=name)
        if told.get("place"):
            place = told["place"]
            z = [values.number(c) for c in place["z"]]
            x = place.get("x") if place.get("x_given") else None
            if x is None:
                x = list(level(App.Vector(*z).normalize()))
                if matters and slopes(App.Vector(*z).normalize()):
                    self.note(step, unsure)
            frame = self._told_frame({"origin": place["origin"], "z": place["z"], "x": x})
            return self._at(obj, frame, place["origin"], place["z"], x, lift)
        tip = self._tip()
        if told.get("axis"):
            return self._on_axis(obj, step, told, tip, lift, matters and unsure)
        face_name, _face, way = faces.one_flat(told["face"], self.traces, tip.Shape)
        across = self._across(told, way)
        if told.get("x") is None and slopes(way) and matters:
            self.note(step, unsure)
        at = told.get("at") or [0, 0]
        self._upon(obj, (tip, face_name), App.Placement(App.Vector(), turned_to(way, across)), step,
                   at if len(at) == 3 else None)  # fmt: skip
        turn = obj.AttachmentOffset.Rotation
        if len(at) == 2:
            # (the two numbers count along the face's own x and y, whatever x the frame is given)
            own = turned_to(way, level(way))
            back = obj.Placement.multiply(obj.AttachmentOffset.inverse()).Rotation.inverted()
            sides = [back.multVec(own.multVec(App.Vector(*v))) for v in ((1, 0, 0), (0, 1, 0))]
            spots = [mixed([s[k] for s in sides], at) for k in range(2)]
        else:
            spots = [0, 0]
        obj.AttachmentOffset = App.Placement(App.Vector(*(values.number(c) for c in spots), lift), turn)
        for axis, num in zip("xy", spots):
            if self.formula(num):
                self._bind(obj, "AttachmentOffset.Base." + axis, self.formula(num))
        return obj

    def _across(self, told, way):
        """The x of a frame on a face or an axis: the one that is told (as near as it can lie), else the usual one."""
        if told.get("x") is None:
            return level(way)
        x = vector(told["x"])
        x = x - way * x.dot(way)
        if x.Length < 1e-7:
            raise Cannot(tr("the x of {name} points straight out of its face.", name=told["id"]))
        return x.normalize()

    def _on_axis(self, obj, step, told, tip, lift, unsure):
        """At the middle of the round edge that a hole or a rod has on a face."""
        name, face, way = faces.one_flat(told["at"], self.traces, tip.Shape)
        surfaces = self._round_faces(told["axis"], tip.Shape)
        if len({(round(s.Center.cross(s.Axis).x, 5), round(s.Center.cross(s.Axis).y, 5), round(s.Center.cross(s.Axis).z, 5))
                for s in surfaces}) > 1:  # fmt: skip
            raise Cannot(tr("{step} has several axes, and here one frame is needed.", step=told["axis"][0]))
        axis, on = surfaces[0].Axis, surfaces[0].Center
        found = None
        for i, edge in enumerate(tip.Shape.Edges, start=1):
            if type(edge.Curve).__name__ != "Circle" or abs(edge.Curve.Axis.dot(axis)) < 1.0 - 1e-9:
                continue
            middle = edge.Curve.Center
            if (middle - on).cross(axis).Length < 1e-6 and abs((middle - face.CenterOfMass).dot(way)) < 1e-6:
                found = "Edge%d" % i
                break
        if found is None:
            raise Cannot(tr("no round edge of {step} lies on {face}.", step=told["axis"][0], face=faces.said(told["at"][0])))
        if told.get("x") is None and slopes(way) and unsure:
            self.note(step, unsure)
        obj.AttachmentSupport = [(tip, found)]
        obj.MapMode = "Concentric"
        obj.positionBySupport()
        wanted = App.Placement(obj.Placement.Base + way * lift, turned_to(way, self._across(told, way)))
        obj.AttachmentOffset = obj.Placement.inverse().multiply(wanted)
        return obj

    def _round_faces(self, names, shape):
        found = [shape.getElement(f).Surface for f in faces.find([{"step": n} for n in names], self.traces, shape)]
        found = [s for s in found if type(s).__name__ in ("Cylinder", "Cone")]
        if not found:
            raise Cannot(tr("{step} has no round face to take an axis from.", step=names[0]))
        return found
