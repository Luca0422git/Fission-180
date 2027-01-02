# SPDX-License-Identifier: LGPL-2.1-or-later
"""The holes and the threads of a Partdown part (no Qt): Fission's Hole on a sketch of its places, its Thread."""

import math

import FreeCAD as App
import Part

from . import faces, follow, now, sized, sketches, values
from .build_places import Places, local, mixed, slopes
from .making import Cannot, mark, vector
from .now import KEY
from ..i18n import tr, trn


def tables_rows(tables, standard):
    for size in tables.sizes(standard):
        for row in tables.designations(standard, size):
            yield row


def _same_thread(label, name):
    """"M8x1.0" is "M8x1", "1/4-20 UNC" is "1/4-20"."""

    def parts(text):
        text = text.lower().replace(" ", "x").replace("-", "x").lstrip("m")
        out = []
        for word in text.split("x"):
            try:
                out.append(round(float(word), 6))
            except ValueError:
                if "/" in word or word.startswith("#"):
                    out.append(word.lstrip("#"))
        return out

    return parts(label) == parts(name)


CONVERTED = ("hole", "thread")


class Holes(Places):
    def _hole(self, step):
        """A Hole on a sketch of its places (a circle for each, with their dimensions)."""
        from .. import hole

        tip = self._tip()
        if step.get("draft"):
            return self._leaning_hole(step, tip)
        options, size, pipe = self._hole_options(step)
        texts = options["expressions"]
        sketch, circles = self._hole_places(step, tip, size)
        lift = self._above(step, sketch, circles, options, tip.Shape) if step.get("frame") else 0.0
        if lift:
            self._raise(step, sketch, options, texts, lift)
        feature = hole.make_from_sketch(self.body, sketch, [], options, step["id"])
        self.traces[step["id"]] = self._hole_faces(circles, options, lift)
        if pipe is not None:
            feature = self._pipe_thread(step, feature, *pipe)
        return feature

    def _hole_options(self, step):
        """(the options of Fission's Hole, the size of its circle, (row, left-handed) of a pipe thread or None)."""
        from .. import thread_tables

        options, texts = {"placement": "sketch"}, {}

        def put(key, num, unit="mm"):
            options[key] = values.number(num)
            text = self.formula(num, unit)
            if text:
                texts[key] = text

        size, pipe = step.get("d"), None
        if step.get("thread"):
            found, left = self._thread_row(step["thread"], thread_tables)
            size = found.drill
            if found.standard == "pipe":  # (Fission's Hole has no G thread, its Thread has)
                pipe = (found, left)
                put("diameter", size)
            else:
                options.update(tap_type="tapped", standard=found.standard, size=found.size, designation=found.label,
                               direction="left" if left else "right")  # fmt: skip
                if step.get("thread_depth"):
                    options["full_tap"] = False
                    put("tap_depth", step["thread_depth"])
        else:
            put("diameter", size)
        if step.get("depth"):
            options["extent"] = "distance"
            put("depth", step["depth"])
        else:
            options["extent"] = "all"
        options["drill_point"] = "angle" if step.get("point") else "flat"
        if step.get("point"):
            put("drill_angle", step["point"], "deg")
        if step.get("counterbore_d"):
            options["hole_type"] = "counterbore"
            put("cbore_diameter", step["counterbore_d"])
            put("cbore_depth", step["counterbore_depth"])
        if step.get("countersink_d"):
            options["hole_type"] = "countersink"
            put("csink_diameter", step["countersink_d"])
            put("csink_angle", step.get("countersink_angle", 90.0), "deg")
        options["expressions"] = texts
        return options, size, pipe

    def _hole_places(self, step, tip, size, way_of=None):
        """The sketch with a circle where each hole is: (the sketch, [Part circles in the part])."""
        sketch = self.body.newObject("Sketcher::SketchObject", step["id"] + "_places")
        points = step["at"]
        plain = isinstance(points, dict) or any(len(p) == 2 and any(values.number(c) or self.formula(c) for c in p) for p in points)
        if step.get("frame"):
            self._on_frame(sketch, step, step["frame"], matters=plain)
            plane = {"on": "frame", "frame": step["frame"]}
        else:
            plane = {"on": "face", "face": step["faces"]}
            self._place(sketch, plane, step, matters=plain)
        self._own(sketch, step, ".places", "places")
        place = sketch.Placement
        counted = sized.any_said((step.get("layout") or {}).get("count"))
        flat = counted and not local(step.get("faces")) and all(len(p) == 2 for p in points)
        if counted and not flat:
            self.note(step, trn("There stays {n} hole when a parameter says another number: change the text and use Update from Partdown.",
                                "There stay {n} holes when a parameter says another number: change the text and use Update from Partdown.",
                                len(points)))  # fmt: skip
        if isinstance(points, dict):
            points = [self._from_faces(points["from"], place, tip.Shape)]
        elif step.get("faces") and not local(step["faces"]) and slopes(place.Rotation.multVec(App.Vector(0, 0, 1))) and any(len(p) == 3 for p in points):
            return sketch, self._spots(step, sketch, points, size)
        if local(step.get("faces")):
            points = self._local_points(step, points)
        else:
            points = [self._flat_point(p, place) for p in points]
        circles = [{"id": "place_%d" % (i + 1), "kind": "circle", "d": size, "center": p} for i, p in enumerate(points)]
        area = circles[0]["id"] if len(circles) == 1 else {"+": [c["id"] for c in circles]}
        if flat:  # (as many as the parameter says: follow.py)
            circles = [{"id": "place", "kind": "circle", "d": size},
                       {"id": "places", "kind": "repeat", "of": "place", "at": points, "layout": step["layout"]}]  # fmt: skip
            area = "places"
        places = {"id": sketch.Name, "op": "sketch", "plane": plane, "shapes": circles, "names": {}, "area": area}
        drawing = sketches.draw(sketch, places, self.formula)
        sketch.recompute()
        if flat:
            follow.attach(sketch, places, drawing, self.names)
            now.remember(sketch, drawing)
        return sketch, [self._ring(sketch, c) for _key, c in drawing.pieces()]

    def _ring(self, sketch, circle):
        place = sketch.Placement
        return Part.Circle(place.multVec(circle.Center), place.Rotation.multVec(App.Vector(0, 0, 1)), circle.Radius)

    def _spots(self, step, sketch, points, size):
        """Circles round points of the part, each moved straight onto a face that slopes: they stay with the points
        when the face tilts."""
        import Sketcher

        circles = []
        for i, point in enumerate(points):
            if len(point) == 2:
                raise Cannot(tr("some of its places have two numbers and some three."))
            name = "point" if len(points) == 1 else "point %d" % (i + 1)  # no-tr
            spot = self._datum("Point", step, App.Placement(vector(point), App.Rotation()), point, ".point%d" % (i + 1), name)
            sketch.addExternal(spot.Name, "")
            seen = sketch.ExternalGeo[-1]
            geo = sketch.addGeometry(Part.Circle(App.Vector(seen.X, seen.Y, 0), App.Vector(0, 0, 1), values.number(size) / 2.0))
            sketch.addConstraint(Sketcher.Constraint("Coincident", geo, 3, -len(sketch.ExternalGeo), 1))
            row = sketch.addConstraint(Sketcher.Constraint("Diameter", geo, values.number(size)))
            text = self.formula(size)
            if text:
                self._bind(sketch, "Constraints[%d]" % row, text)
            circles.append(geo)
        sketch.recompute()
        if "Invalid" in sketch.State:
            raise Cannot(tr("the sketch of its places cannot be solved."))
        return [self._ring(sketch, sketch.Geometry[g]) for g in circles]

    def _above(self, step, sketch, circles, options, shape):
        """How far above its frame a hole has to begin: 0 when nothing of the part is there."""
        wide = max(options.get(k, 0.0) for k in ("cbore_diameter", "csink_diameter")) / 2.0
        far = 2.0 * shape.BoundBox.DiagonalLength
        for circle in circles:
            r = max(wide, circle.Radius)
            if Part.makeCylinder(r, far, circle.Center, circle.Axis).common(shape).Volume > 1e-6:
                break
        else:
            return 0.0
        if step.get("countersink_d"):
            raise Cannot(tr("a countersink on a frame with the part's material above it is not told: how wide the hole is there."))
        return 10.0 * math.ceil(far / 10.0)

    def _raise(self, step, sketch, options, texts, lift):
        """The hole begins outside the part, and its depths count from there."""
        for path, _text in list(sketch.ExpressionEngine):
            if path.startswith(("AttachmentOffset", ".AttachmentOffset")):
                sketch.setExpression(path, None)
        self._on_frame(sketch, step, step["frame"], lift, matters=False)
        self.doc.recompute([sketch])
        for key, word in (("depth", "depth"), ("cbore_depth", "counterbore_depth"), ("tap_depth", "thread_depth")):
            if key in options and step.get(word):
                num = mixed([1.0], [step[word]], lift)
                options[key] = values.number(num)
                texts.pop(key, None)
                if self.formula(num):
                    texts[key] = self.formula(num)
        self.note(step, tr("The part goes on above the frame of this hole, and the hole goes through that too: it begins {height} mm "
                        "above the frame, and its depth counts from there.", height="%g" % (lift),))  # fmt: skip

    def _leaning_hole(self, step, tip):
        """A hole that is wider at its mouth: a cut of a circle with a taper."""
        from .. import extrude, sketch_area_fill

        for word in ("thread", "point", "counterbore_d", "countersink_d", "thread_depth"):
            if step.get(word):
                raise Cannot(tr("a hole with draft: and {option}: is not converted yet.", option=word))
        if not step.get("depth"):
            raise Cannot(tr("a hole with draft: needs its depth: how wide it is, is told at its floor."))
        if step.get("frame"):
            raise Cannot(tr("a hole with draft: at a frame is not converted yet."))
        angle = values.quantity(step["draft"])
        wider = values.product([("*", values.plain(2)), ("*", values.quantity(step["depth"])), ("*", _tangent(angle))])
        mouth = values.num(values.plus(values.quantity(step["d"]), wider))
        sketch_area_fill.install()
        sketch, circles = self._hole_places(step, tip, mouth)
        extrude.ensure_regions(sketch)
        subs = [(sketch, "InternalFace%d" % (i + 1)) for i in range(len(sketch.InternalShape.Faces))]
        if len(subs) != len(circles):
            raise Cannot(tr("its holes overlap at their mouths."))
        side = -self._side(sketch)
        depth, text = self._signed(step["depth"], side)
        options = {"operation": "cut", "bodies": None, "apart": True, "extent": "distance", "distance": depth,
                   "taper": -values.number(step["draft"]), "expressions": {}}  # fmt: skip
        if text:
            options["expressions"]["distance"] = text
        if self.formula(step["draft"], "deg"):
            options["expressions"]["taper"] = "-(%s)" % self.formula(step["draft"], "deg")
        feature = extrude.make(self.body, subs, options, step["id"])
        each = []
        for circle in circles:
            into, far = circle.Axis * -1.0, values.number(step["depth"])
            cone = Part.makeCone(circle.Radius, values.number(step["d"]) / 2.0, far, circle.Center, into)
            each.append({"walls": [f for f in cone.Faces if type(f.Surface).__name__ == "Cone"],
                         "floor": [f for f in cone.Faces if (f.CenterOfMass - circle.Center).dot(into) > far - 1e-6]})  # fmt: skip
        trace = self.traces[step["id"]] = faces.Trace({word: [f for row in each for f in row[word]] for word in each[0]})
        trace.each = each
        return feature

    def _pipe_thread(self, step, feature, row, left):
        """The thread itself, a step of its own after its holes: recorded and drawn, not cut."""
        from .. import thread

        mark(feature, step["key"] + ".drill")
        feature.Label = "%s (drill)" % step["title"]
        self._compute(feature)
        found = faces.find([{"step": step["id"], "face": "walls"}], self.traces, feature.Shape)
        # (its counterbore is another cylinder)
        found = [n for n in found if thread.is_cylinder(feature.Shape.getElement(n))
                 and abs(feature.Shape.getElement(n).Surface.Radius - row.drill / 2.0) < 1e-6]  # fmt: skip
        options = {"standard": row.standard, "size": row.size, "designation": row.label, "modeled": False,
                   "direction": "left" if left else "right"}  # fmt: skip
        if step.get("thread_depth"):
            options.update(full_length=False, length=values.number(step["thread_depth"]))
            if self.formula(step["thread_depth"]):
                options["expressions"] = {"length": self.formula(step["thread_depth"])}
            mouth = thread.cylinder_of(feature.Shape, found[0])
            sketch = feature.Profile[0]
            start = (sketch.Placement.Base - mouth.base).dot(mouth.axis)
            options["from_end"] = abs(start - mouth.z1) < abs(start - mouth.z0)
        try:
            return thread.make(self.body, feature, found, options, step["id"])
        except thread.ThreadError as exc:
            raise Cannot(str(exc))

    def _thread_row(self, name, tables):
        """(The row of Fission's thread tables for "M4", "M8x1", "1/4-20", "G1/4", is it left-handed)."""
        words = name.split()
        left = any(w.upper() == "LH" for w in words)
        name = " ".join(w for w in words if w.upper() != "LH")
        if name[:1] in "Gg":
            found = next((r for r in tables.designations("pipe", name[1:].strip())), None)
            if found is not None:
                return found, left
            raise Cannot(tr("Fission has no pipe thread {name}.", name=name))
        for standard in ("iso", "ansi"):
            found = tables.find(standard, name)
            if found is None:
                rows = tables.designations(standard, name) or (
                    tables.designations(standard, name[1:]) if name[:1] in "Mm" else [])  # fmt: skip
                found = next((r for r in rows if "x" not in name.lower() and "-" not in name), None) or next(
                    (r for r in tables_rows(tables, standard) if _same_thread(r.label, name)), None)  # fmt: skip
            if found is not None:
                return found, left
        raise Cannot(tr("Fission has no thread {name}: its Hole takes standard sizes only.", name=name))

    def _flat_point(self, point, place):
        """A point of a face as two numbers of its sketch (three numbers: the foot of its perpendicular)."""
        if len(point) == 2:
            return point
        sides = [place.Rotation.multVec(App.Vector(*v)) for v in ((1, 0, 0), (0, 1, 0))]
        return [mixed(list(side), point, -side.dot(place.Base)) for side in sides]

    def _from_faces(self, told, place, shape):
        """The point a distance from each of two faces, inside the part."""
        rows, back = [], place.inverse()
        for terms, num in ((told[0], told[1]), (told[2], told[3])):
            _name, face, way = faces.one_flat(terms, self.traces, shape)
            on, out = back.multVec(face.CenterOfMass), back.Rotation.multVec(way)
            if math.hypot(out.x, out.y) < 1e-6:
                raise Cannot(tr("a distance is counted from a face beside the hole."))
            rows.append((out.x, out.y, out.x * on.x + out.y * on.y - values.number(num)))
        (a, b, e), (c, d, f) = rows
        size = a * d - b * c
        if abs(size) < 1e-9:
            raise Cannot(tr("the two faces that the hole is measured from are parallel."))
        return [(e * d - b * f) / size, (a * f - e * c) / size]

    def _hole_faces(self, circles, options, lift=0.0):
        """The Trace of holes: the walls and the floors of all of them and of each."""
        each = [self._one_hole(circle, options, lift) for circle in circles]
        trace = faces.Trace({word: [f for row in each for f in row[word]] for word in each[0]})
        trace.each = each
        return trace

    def _one_hole(self, circle, options, lift):
        mouth, into, r = circle.Center + circle.Axis * lift, circle.Axis * -1.0, circle.Radius
        depth = options["depth"] if options["extent"] == "distance" else 1e4

        def tube(radius, far):
            return [f for f in Part.makeCylinder(radius, far, mouth, into).Faces if type(f.Surface).__name__ == "Cylinder"]

        def disc(radius, far):
            return Part.Face(Part.Wire([Part.makeCircle(radius, mouth + into * far, into)]))

        def cone(wide, narrow, begin, far):
            return [f for f in Part.makeCone(wide, narrow, far, mouth + into * begin, into).Faces if type(f.Surface).__name__ == "Cone"]

        parts = {"walls": tube(r, depth)}
        if options["extent"] == "distance":
            parts["floor"] = [disc(r, depth)]
            if options.get("drill_point") == "angle":
                parts["floor"] = cone(r, 0.0, depth, r / math.tan(math.radians(options["drill_angle"] / 2.0)))
        if "cbore_diameter" in options:
            parts["counterbore_wall"] = tube(options["cbore_diameter"] / 2.0, options["cbore_depth"])
            parts["counterbore_floor"] = [disc(options["cbore_diameter"] / 2.0, options["cbore_depth"])]
        if "csink_diameter" in options and options["csink_diameter"] / 2.0 > r + 1e-9:
            wide = options["csink_diameter"] / 2.0
            parts["countersink"] = cone(wide, r, 0.0, (wide - r) / math.tan(math.radians(options["csink_angle"] / 2.0)))
        return parts

    def trace_again(self, step, obj):
        if step["op"] != "hole" or step.get("draft") or step.get("frame"):
            return super().trace_again(step, obj)
        try:
            sketch = next(o for o in self.body.Group if getattr(o, KEY, "") == step["key"] + ".places")
            options, _size, _pipe = self._hole_options(step)
            rings = [self._ring(sketch, g) for i, g in enumerate(sketch.Geometry)
                     if g.TypeId == "Part::GeomCircle" and not sketch.getConstruction(i)]  # fmt: skip
            return self._hole_faces(rings, options)
        except Exception as exc:
            from .. import warn

            warn("partdown: the faces of %s: %s" % (step["id"], exc))
        return None

    # -- threads that are cut

    def _thread(self, step):
        """Fission's Thread, modeled, with the pitch and the groove that the file tells."""
        from .. import thread, thread_tables

        tip = self._tip()
        names = faces.find(step["faces"], self.traces, tip.Shape)
        names = [n for n in names if thread.is_cylinder(tip.Shape.getElement(n))]
        if not names:
            raise Cannot(tr("none of those faces is the side of a rod or the wall of a hole."))
        options = {"standard": thread_tables.CUSTOM, "modeled": True, "expressions": {},
                   "direction": "left" if step.get("hand") == "left" else "right"}  # fmt: skip
        texts = options["expressions"]
        for word, key, unit in (("pitch", "pitch", "mm"), ("depth", "groove_depth", "mm"), ("angle", "groove_angle", "deg"),
                                ("root", "groove_root", "mm")):  # fmt: skip
            if step.get(word) is not None:
                options[key] = values.number(step[word])
                if self.formula(step[word], unit):
                    texts[key] = self.formula(step[word], unit)
        if step.get("root") is not None and not values.number(step["root"]):
            raise Cannot(tr("a groove with a sharp root is not converted yet: Fission's Thread needs a flat one."))
        try:
            rods = [thread.cylinder_of(tip.Shape, n) for n in names]
            if step.get("length") is not None:
                if not step.get("from"):
                    raise Cannot(tr("length: without from: does not say at which end the thread is."))
                self._thread_span(step, options, rods, tip.Shape)
            elif step.get("from"):
                self._thread_end(step, rods, tip.Shape)  # (it names a face at one of the ends, or it is refused)
            return thread.make(self.body, tip, names, options, step["id"])
        except thread.ThreadError as exc:
            raise Cannot(str(exc))

    def _thread_end(self, step, rods, shape):
        """(whether it starts at the far end of the faces, how much of them is missing there: a chamfer)"""
        found = set()
        ends = faces.find(step["from"], self.traces, shape)
        for rod in rods:
            gaps = []
            for name in ends:
                face = shape.getElement(name)
                z = (face.CenterOfMass - rod.base).dot(rod.axis)
                gaps += [(abs(z - rod.z0), False), (abs(z - rod.z1), True)]
            gap, far = min(gaps)
            if gap > rod.length / 2.0:
                raise Cannot(tr("from: names no face at an end of the thread."))
            found.add((round(gap, 6), far))
        if len(found) != 1:
            raise Cannot(tr("the threads do not start alike: give each a line of its own."))
        return found.pop()

    def _thread_span(self, step, options, rods, shape):
        gap, far = self._thread_end(step, rods, shape)
        length = mixed([1.0], [step["length"]], -gap)
        if values.number(length) <= 0:
            raise Cannot(tr("the thread is not longer than the chamfer that it starts behind."))
        options.update(full_length=False, length=values.number(length), from_end=far)
        if self.formula(length):
            options["expressions"]["length"] = self.formula(length)


def _tangent(angle):
    """tan of an angle that has lost its unit on the way (a NUM counts degrees)."""
    return values.call("tan", [values.Quantity(angle.value, 1, 0, None if angle.fixed else angle.tree)])
