# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown's tube, sweep and loft (and the cuts of the same shapes) as Fission's Pipe, Coil, Sweep and Loft (no Qt).

A path is a sketch of its own: flat paths a sketch with the corners as points that have dimensions, a bend dimension and
tangent arcs; others 3D sketch curves (sketch3d.py) through points whose three numbers follow their formulas. `bend:` is
the radius of the middle line. A path along a spline is the language's curve through its points (ai/spline_fit.py)."""

import math

import FreeCAD as App
import Part

from .. import bodies
from . import faces, follow, sketches, values
from .making import Cannot, Helpers, mark, swept, turned_to, vector
from ..i18n import tr

CONVERTED = ("tube", "sweep", "loft")
MANY = 12  # corners of a path that all get their dimensions; of a longer one only those with a formula do
FLAT = (("xy", 2, 1.0), ("xz", 1, -1.0), ("yz", 0, 1.0))  # plane, the number that stays, its sign in `at`


def _number_is(a, b):
    return abs(values.number(a) - values.number(b)) < 1e-9 and values.formula(a) == values.formula(b)


class PathDrawing(sketches.Drawing):
    """An open or closed run of lines with round corners, or one spline, in a sketch."""

    def __init__(self, sketch, step, points, words, bend=None, spline=False, closed=False):
        self.sketch, self.step, self.words = sketch, step, words
        self.plain, self.curves, self.shown, self.held, self.notes = True, [], [], [], []
        self.plan = type("Plan", (), {"loops": []})()
        self.points, self.bend, self.spline, self.closed = points, bend, spline, closed

    def lay_out(self):
        if self.spline:
            self._one_spline()
        else:
            self._run()
        return self

    def _corner(self, i, place):
        """Point i of the path at its numbers: dimensions, or fixed when there are many bare ones."""
        point = self.points[i]
        if len(self.points) <= MANY or any(sketches.said(c) for c in point):
            self._at(place, point, "path", ("x%d" % (i + 1), "y%d" % (i + 1)))
        else:
            k = place[0] if isinstance(place[0], int) and place[1] == 1 and self._is_point(place[0]) else None
            if k is None:
                k = self._curve(Part.Point(App.Vector(*sketches._flat(point), 0)), True)
                self._hold("Coincident", [place, (k, 1)])
            self._hold("Block", [(k, 0)])

    def _is_point(self, k):
        return isinstance(self.curves[k][0], Part.Point)

    def _one_spline(self):
        flat = [sketches._flat(p) for p in self.points]
        k = self._curve(sketches.spline(flat, self.closed), False)
        self.shown.append(k)
        for i, point in enumerate(self.points):
            place = ("fit", k, i)
            if len(self.points) <= MANY or any(sketches.said(c) for c in point):
                self._at(place, point, "path", ("x%d" % (i + 1), "y%d" % (i + 1)))
            else:
                self._hold("Block", [place])
        if not self.closed:
            for end in (1, -2):
                self._hold("Block", [("pole", k, end)])

    def _run(self):
        flat = [App.Vector(*sketches._flat(p), 0) for p in self.points]
        n = len(flat)
        lines = n if self.closed else n - 1
        bend = sketches.val(self.bend) if self.bend is not None else 0.0
        bows = round_corners(flat, bend, self.closed)
        made = []
        for k in range(lines):
            a, b = bows.get(k), bows.get((k + 1) % n)
            made.append(self._curve(Part.LineSegment(a[2] if a else flat[k], b[0] if b else flat[(k + 1) % n]), False))
        first = None
        for i in range(n):
            before = made[(i - 1) % n] if i or self.closed else None
            after = made[i] if i < lines else None
            if before is None or after is None:  # (an end of the path)
                self._corner(i, (after, 1) if before is None else (before, 2))
                continue
            if i not in bows:
                self._hold("Coincident", [(before, 2), (after, 1)])
                self._corner(i, (after, 1))
                continue
            start, middle, end = bows[i]
            arc = self._curve(sketches._arc(start, middle, end), False)
            back = (self.curves[arc][0].StartPoint - start).Length > 1e-6
            corner = self._curve(Part.Point(flat[i]), True)
            self._hold("Tangent", [(before, 2), (arc, 2 if back else 1)])
            self._hold("Tangent", [(arc, 1 if back else 2), (after, 1)])
            self._hold("PointOnObject", [(corner, 1), (before, 0)])
            self._hold("PointOnObject", [(corner, 1), (after, 0)])
            self._corner(i, (corner, 1))
            if first is None:
                first = arc
                self._dimension("Radius", [(arc, 0)], self.bend, "bend")
            else:
                self._hold("Equal", [(first, 0), (arc, 0)])


def round_corners(points, bend, closed=False):
    """{number of a corner: (begin, middle, end) of the arc round it}; Cannot when there is no room."""
    out, n = {}, len(points)
    used = [0.0] * n  # how much of the line after each corner the bends take
    if bend <= 1e-9:
        return out
    for i in range(n) if closed else range(1, n - 1):
        p, a, b = points[i], points[i - 1] - points[i], points[(i + 1) % n] - points[i]
        a.normalize()
        b.normalize()
        turn = math.pi - math.acos(max(-1.0, min(1.0, a.dot(b))))
        if turn < 1e-7:
            continue  # (straight on)
        if math.pi - turn < 1e-6:
            raise Cannot(tr("the path turns straight back at its point {number}.", number=i + 1))
        size = bend * math.tan(turn / 2.0)
        used[i] += size
        used[i - 1] += size
        middle = (a + b).normalize()
        out[i] = (p + a * size, p + middle * (bend / math.cos(turn / 2.0) - bend), p + b * size)
    for i, taken in enumerate(used):
        long = (points[(i + 1) % n] - points[i]).Length
        if taken > long + 1e-7 and (closed or i < n - 1):
            raise Cannot(tr("the bends take {taken} mm of the stretch between the points {first} and {second} of the path, which is {length} mm long.", taken="%.4g" % (taken,), first=i + 1, second=(i + 1) % n + 1, length="%.4g" % (long,)))  # fmt: skip
    return out


class Along(Helpers):
    """The methods of build.Part_ for what runs along a path or through outlines."""

    # -- paths

    def _path(self, step, along, bend=None):
        """[(object, "EdgeN")] of a tube's or a sweep's path, drawn: (picks, is it closed, the points)."""
        from .. import sketch_area_fill

        sketch_area_fill.install()  # (it calls follow.refresh)
        spline = "spline" in along
        points = list(along["spline"] if spline else along["points"])
        for a, b in zip(points, points[1:]):
            if (vector(a) - vector(b)).Length < 1e-7:
                raise Cannot(tr("two points of the path in a row are the same."))
        if len(points) < 2:
            raise Cannot(tr("a path needs two points."))
        closed = len(points) > 3 and (vector(points[0]) - vector(points[-1])).Length < 1e-7
        if closed:
            points = points[:-1]
        elif spline and len(points) == 2:
            spline = False
        if not spline and len(points) > 2:
            if bend is None:
                raise Cannot(tr("the path has corners, and bend: does not say how round they are."))
            if closed and values.number(bend) > 0:
                raise Cannot(tr("a path with round corners that ends at its start is not converted yet: it does not say "
                             "whether that corner is round too."))  # fmt: skip
        flat = next(((plane, k, sign) for plane, k, sign in FLAT if all(_number_is(p[k], points[0][k]) for p in points)), None)
        if flat is None:
            return self._path_in_space(step, points, spline, closed, bend), closed, points
        plane, k, sign = flat
        at = points[0][k]
        sketch = self.body.newObject("Sketcher::SketchObject", step["id"] + "_path")
        self._place(sketch, {"on": plane, "at": at if sign > 0 else sketches.minus(at)})
        inside = [[c for i, c in enumerate(p) if i != k] for p in points]
        drawing = PathDrawing(sketch, step, inside, self.formula, bend, spline, closed).draw()
        sketch.recompute()
        self._own(sketch, step, ".path", "path")
        if spline:
            follow.attach(sketch, {"path": inside}, drawing, self.names)
        edges = [i for i, (_curve, construction) in enumerate(drawing.curves) if not construction]
        return [(sketch, "Edge%d" % (i + 1)) for i in range(len(edges))], closed, points

    def _path_in_space(self, step, points, spline, closed, bend):
        from .. import sketch3d, sketch3d_constrain

        if closed and not spline:
            raise Cannot(tr("a path with corners that ends at its start and is not flat is not converted yet."))
        sketch = self.body.newObject("Sketcher::SketchObject", step["id"] + "_path")
        self._place(sketch, {"on": "xy", "at": 0.0})
        ties = []
        for i, point in enumerate(points):
            texts = [self.formula(c) for c in point]
            if not any(texts):
                ties.append("")
                continue
            name = "%s%d" % (sketch3d.PLACE, i + 1)
            bodies.add_prop(sketch, "App::PropertyVector", name, "Fission180")
            setattr(sketch, name, vector(point))
            for axis, text in zip("xyz", texts):
                if text:
                    self._bind(sketch, "%s.%s" % (name, axis), text)
            ties.append(sketch3d.PLACE_TIE + name)
        at = [tuple(vector(p)) for p in points]
        self._own(sketch, step, ".path", "path")
        if spline:
            add = sketch3d.add_closed_spline if closed else sketch3d.add_spline
            curves, _n = add(sketch, at, ties)
            sketch3d.space_by_root(curves)
        else:
            flat = [App.Vector(*p) for p in at]
            bows = round_corners(flat, values.number(bend) if bend is not None else 0.0)
            for i in range(len(at) - 1):
                curves, _n = sketch3d.add_line(sketch, at[i], at[i + 1], ties[i], ties[i + 1])
            text = self._expression(bend) if bend is not None else None
            for i in bows:
                now = sketch3d_constrain.current(curves)
                spot = next(n for n, p in enumerate(now) if math.dist(p, at[i]) < 1e-7)
                sketch3d_constrain.fillet(curves, spot, values.number(bend), text)
        self.doc.recompute([curves])
        count = len(curves.Shape.Edges)
        if not count:
            raise Cannot(tr("the path cannot be drawn."))
        return [(curves, "Edge%d" % (i + 1)) for i in range(count)]

    # -- tube

    def _operation(self, step):
        if step["op"] != "cut":
            return "join"
        self._tip()
        return "intersect" if step.get("outside") else "cut"

    def _tube(self, step):
        from .. import pipe, primitives_core

        for word in ("guide", "to"):
            if step.get(word) is not None:
                raise Cannot(tr("a tube with {option}: is not converted yet.", option=word))
        if "helix" in step["along"]:
            return self._spring(step)
        options, texts = {"section": "circular", "operation": self._operation(step)}, {}
        self._sized_by(options, texts, "section_size", step["d"])
        if step.get("wall") is not None:
            if step.get("open") not in (None, "both"):
                raise Cannot(tr("a tube that is open at one end only is not converted yet."))
            options["hollow"] = True
            self._sized_by(options, texts, "thickness", step["wall"])
        options["expressions"] = texts
        path, _closed, _points = self._path(step, step["along"], step.get("bend"))
        try:
            feature = pipe.build(path, options, name=step["id"], body=self.body)
        except (primitives_core.PrimitiveError, pipe.FoldError) as exc:
            raise Cannot(str(exc))
        self._hide(path[0][0])
        return feature

    def _sized_by(self, options, texts, key, num, unit="mm"):
        options[key] = values.number(num)
        text = self.formula(num, unit)
        if text:
            texts[key] = text

    def _hide(self, obj):
        bodies.set_shown(obj, False)

    def _spring(self, step):
        """A wire wound round an axis: Fission's Coil, on a plane square to the axis."""
        from .. import coil, primitives_core

        helix = step["along"]["helix"]
        for word in ("pitch", "turns"):
            if isinstance(helix[word], list) and len(helix[word]) > 1:
                raise Cannot(tr("a helix whose pitch changes is not converted yet: Fission's Coil has one pitch."))
        if step.get("wall") is not None:
            raise Cannot(tr("a hollow coil is not converted yet: Fission's Coil is a solid wire."))
        if helix.get("d") is None or step.get("d") is None:
            raise Cannot(tr("the coil needs d: in helix() (how wide it is) and d: (how thick its wire is)."))
        options, texts = {"type": "rev_pitch", "section": "circular", "section_position": "center",
                          "round_wire": True, "operation": self._operation(step), "clockwise": helix.get("hand") != "left"}, {}  # fmt: skip
        self._sized_by(options, texts, "diameter", helix["d"])
        self._sized_by(options, texts, "section_size", step["d"])
        for word, key, unit in (("pitch", "pitch", "mm"), ("turns", "revolutions", "")):
            num = helix[word][0] if isinstance(helix[word], list) else helix[word]
            self._sized_by(options, texts, key, num, unit)
        options["expressions"] = texts
        try:
            return coil.make(self._across_axis(step, helix.get("about") or "z"), options, step["id"])
        except primitives_core.PrimitiveError as exc:
            raise Cannot(str(exc))

    def _across_axis(self, step, about):
        """The plane square to an axis, its x where the language starts to count."""
        if about == "y":  # (the origin's own plane there has its x the other way)
            return (self._datum("Plane", step, App.Placement(App.Vector(), turned_to(App.Vector(0, 1, 0), App.Vector(-1, 0, 0)))), "")
        if not isinstance(about, dict):
            return self._origin({"x": "YZ_Plane", "z": "XY_Plane"}[about])
        told = about["place"]
        if told.get("x") is None:
            raise Cannot(tr("a coil about a slanted axis needs x: in its place(), where it starts."))
        frame = self._told_frame(told)
        if frame.isIdentity() and not any(self.formula(c) for c in told["origin"]):
            return self._origin("XY_Plane")
        return (self._datum("Plane", step, frame, told["origin"]), "")

    def _told_frame(self, told):
        from .evaluate import right_angled

        axes = right_angled([values.number(c) for c in told["x"]], [values.number(c) for c in told["z"]])
        if axes is None:
            raise Cannot(tr("the x and the z of its place point the same way."))
        x, _y, z = (App.Vector(*v) for v in axes)
        return App.Placement(vector(told["origin"]), turned_to(z, x))

    # -- sweep

    def _sweep(self, step):
        from .. import loft, sweep

        if "helix" in step["along"]:
            return self._screwed(step)
        if step.get("d") is not None:
            raise Cannot(tr("d: is for a tube; a sweep takes its size from its sketch."))
        sketch, profile = self._profile(step)
        path, closed, points = self._path(step, step["along"], step.get("bend"))
        if (sketch.Placement.inverse().multVec(vector(points[0]))).z ** 2 > 1e-8:
            raise Cannot(tr("the path does not start in the plane of the sketch {sketch}.", sketch=step["sketch"]))
        first = self.shape() is None
        if step.get("wall") is not None and not first:
            raise Cannot(tr("wall: of a sweep is converted when the sweep is the first solid of its part only: "
                         "Fission's Shell would hollow the rest of the part too."))  # fmt: skip
        if (step.get("open") is None) != (step.get("wall") is None):
            raise Cannot(tr("wall: and open: go together: the line does not say which ends of the sweep are open.")
                         if step.get("open") is None else tr("open: needs wall:."))  # fmt: skip
        if step.get("to"):
            if step.get("guide") is not None:
                raise Cannot(tr("to: and guide: are two ways to say how the outline changes: a sweep has one of them."))
            end, last = self._profile({"sketch": step["to"]})
            options = {"operation": "join", "guide": "centerline"}
            feature = self._try(loft.make, loft.LoftError, profile + last, options, None, path, step["id"])
            self._hide(end)
        else:
            options, rails = {"operation": "join"}, None
            if step.get("guide") is not None:
                options.update(type="rail", scaling="scale")
                rails = self._guides(step, [step["guide"]])[0]
            feature = self._try(sweep.make, sweep.SweepError, profile, path, options, rails, step["id"])
        self._hide(path[0][0])
        return self._hollowed(step, feature)

    def _try(self, make, error, *args):
        try:
            return make(*args)
        except error as exc:
            raise Cannot(str(exc))

    def _screwed(self, step):
        """A sketch screwed round an axis from where it is drawn: FreeCAD's Helix with that sketch as its section."""
        helix = step["along"]["helix"]
        for word in ("pitch", "turns"):
            if isinstance(helix[word], list) and len(helix[word]) > 1:
                raise Cannot(tr("a helix whose pitch changes is not converted yet: FreeCAD's Helix has one pitch."))
        for word in ("wall", "guide", "to", "bend", "d"):
            if step.get(word) is not None:
                raise Cannot(tr("a sweep along a helix with {option}: is not converted yet.", option=word))
        if helix.get("d") is not None:
            raise Cannot(tr("the helix of a sweep has no d: the sketch says how far out it is."))
        sketch, profile = self._profile(step)
        if len(sketch.InternalShape.Faces) != len(profile):
            raise Cannot(tr("a sweep along a helix takes the whole sketch, and this one has areas that do not belong to it."))
        about = helix.get("about") or "z"
        if isinstance(about, dict):
            told = about["place"]
            z = vector(told["z"]).normalize()
            place = App.Placement(vector(told["origin"]), App.Rotation(App.Vector(0, 0, 1), z))
            axis = (self._datum("Line", step, place, told["origin"], ".axis", "axis"), [""])
        else:
            axis = (self._origin(about.upper() + "_Axis")[0], [""])
        feature = self.body.newObject("PartDesign::AdditiveHelix", step["id"])
        feature.Profile, feature.ReferenceAxis = (sketch, [""]), axis
        feature.HasBeenEdited = True
        feature.Mode = "pitch-turns-angle"
        feature.LeftHanded = helix.get("hand") == "left"
        feature.Refine = True
        for word, prop, unit in (("pitch", "Pitch", "mm"), ("turns", "Turns", "")):
            num = helix[word][0] if isinstance(helix[word], list) else helix[word]
            setattr(feature, prop, values.number(num))
            if self.formula(num, unit):
                self._bind(feature, prop, self.formula(num, unit))
        self._hide(sketch)
        return feature

    def _guides(self, step, lines):
        """[[(sketch, "EdgeN")]] of the smooth curves through the points of `guides:` or `guide:`."""
        out = []
        for i, points in enumerate(lines):
            own = dict(step, id="%s_guide%d" % (step["id"], i + 1), key="%s.guide%d" % (step["key"], i + 1))
            picks, _closed, _points = self._path(own, {"spline": points})
            self._hide(picks[0][0])
            out.append(picks)
        return out

    def _hollowed(self, step, feature):
        """The Shell that `wall:` asks for, a step of its own after the solid; the solid's own step without it."""
        from .. import shelling

        if step.get("wall") is None:
            return feature
        feature.Label = "%s (solid)" % step["title"]
        mark(feature, step["key"] + ".solid")
        self._compute(feature)
        trace = self._trace_through(step, feature)
        opened = {"both": ("start", "end"), "start": ("start",), "end": ("end",), None: ()}[step.get("open")]
        names = [n for word in opened for n in faces.find([{"step": "it", "face": word}], {"it": trace}, feature.Shape)]
        text = self.formula(step["wall"])
        options = {"inside": values.number(step["wall"]), "direction": "inside", "tangent": False, "shell_type": "sharp"}
        shell = self._try(lambda: shelling.make(self.body, feature, names, options, step["id"] + "_wall",
                                                formulas={"inside": text} if text else None), shelling.ShellError)  # fmt: skip
        self.traces[step["id"]] = trace
        return shell

    # -- loft

    def _loft(self, step):
        from .. import loft

        names = list(step.get("loft") or step["sketches"])
        guided = step.get("guides") or []
        for name in names:
            if len(self.regions.get(name) or ()) != 1:
                raise Cannot(tr("the sketch {sketch} has more than one area, and a loft goes through one of each.", sketch=name))
        profiles = [self._profile({"sketch": n})[1][0] for n in names]
        operation = self._operation(step)
        first = self.shape() is None
        if step.get("wall") is not None and (step["op"] == "cut" or not first):
            raise Cannot(tr("wall: of a loft is converted when the loft is the first solid of its part only: "
                         "Fission's Shell would hollow the rest of the part too."))  # fmt: skip
        options = {"operation": operation}
        for word, where, k in (("from", "start", 0), ("to", "end", -1)):
            if step.get(word) is not None:
                point = self._datum("Point", step, App.Placement(vector(step[word]), App.Rotation()), step[word],
                                    ".%s" % word, word)  # fmt: skip
                profiles.insert(0 if k == 0 else len(profiles), (point, ""))
        if len(profiles) < 2:
            raise Cannot(tr("a loft needs two outlines, or one and a point."))
        for word, where, k in (("leave", "start", 0), ("arrive", "end", -1)):
            if step.get(word) is not None:
                self._leaves(step, step[word], options, where, profiles, k)
        rails = [pick for picks in self._guides(step, guided) for pick in picks]
        if rails:
            options["guide"] = "rails"
        feature = self._try(loft.make, loft.LoftError, profiles, options, rails, None, step["id"])
        for name in names:
            self._hide(self.made[name])
        if step.get("wall") is None:
            return feature
        return self._hollowed(dict(step, open="both"), feature)  # (as a second loft cut out of it, on the same planes)

    def _leaves(self, step, told, options, where, profiles, k):
        """How the sides leave the first outline, or meet the last one."""
        if told in ("tangent", "curvature"):
            tip = self._tip()
            sketch = profiles[k][0]
            face = sketch.InternalShape.getElement(profiles[k][1][len("Internal"):]).copy()
            face.transformShape(sketch.Placement.toMatrix(), True)
            flat = [i for i, f in enumerate(tip.Shape.Faces, start=1)
                    if type(f.Surface).__name__ == "Plane" and abs(f.Area - face.Area) < 1e-4 * face.Area
                    and (f.CenterOfMass - face.CenterOfMass).Length < 1e-3]  # fmt: skip
            if not flat:
                raise Cannot(tr("the outline {sketch} is not the rim of a flat end of the part, whose walls it would go on.", sketch=sketch.Label))
            profiles[k] = (tip, "Face%d" % flat[0])
            options[where + "_condition"] = told
            return
        way = vector(told).normalize()
        point = profiles[k][1] == ""
        sketch = profiles[1 if k == 0 else -2][0] if point else profiles[k][0]
        normal = sketch.Placement.Rotation.multVec(App.Vector(0, 0, 1))
        if abs(abs(way.dot(normal)) - 1.0) > 1e-6:
            raise Cannot(tr("{option}: points another way than straight out of the outline, and Fission's Loft can only leave it square.", option={"start": "leave", "end": "arrive"}[where]))  # fmt: skip
        options[where + "_condition"] = "point_tangent" if point else "direction"
        if where == "start":
            note = tr("The file gives the direction of the sides at the start, not how far they keep to it. Fission's Loft "
                      "keeps to it with its weight 1: compare the shape, and change the weight if it should be another.")  # fmt: skip
        else:
            note = tr("The file gives the direction of the sides at the end, not how far they keep to it. Fission's Loft "
                      "keeps to it with its weight 1: compare the shape, and change the weight if it should be another.")  # fmt: skip
        self.note(step, note)

    # -- cuts of the same shapes

    def _cut_along(self, step):
        return self._tube(step) if step.get("along") else self._loft(step)

    # -- the names of their faces

    def trace_again(self, step, obj):
        """The Trace of a step of this file, from what stands in the design; None for any other step."""
        try:
            if step["op"] in ("tube", "cut") and step.get("along"):
                return self._trace_tube(step, obj)
            if step["op"] in ("sweep", "loft") or step.get("loft"):
                if step.get("wall") is not None:
                    obj = obj.BaseFeature
                return self._trace_through(step, obj)
        except (Cannot, faces.FaceError):
            raise
        except Exception as exc:
            from .. import warn

            warn("partdown: the faces of %s: %s" % (step["id"], exc))
        return None

    def _trace_tube(self, step, obj):
        """Its flat ends by where they are: at the ends of the path, or lowest and highest along the axis of a coil."""
        tool, cut = tool_of(obj), step["op"] == "cut"
        flat = [f for f in tool.Faces if type(f.Surface).__name__ == "Plane"]
        if "helix" in step["along"]:
            about = step["along"]["helix"].get("about") or "z"
            up = vector(about["place"]["z"]) if isinstance(about, dict) else App.Vector(*(float(about == c) for c in "xyz"))
            flat.sort(key=lambda f: f.CenterOfMass.dot(up))
            return swept(tool, flat[:1], flat[-1:], {}, cut)
        points = step["along"].get("points") or step["along"]["spline"]
        first, last = vector(points[0]), vector(points[-1])
        if (first - last).Length < 1e-7:
            return swept(tool, [], [], {}, cut)
        near = 0.05 * values.number(step["d"])
        ends = [[f for f in flat if f.CenterOfMass.distanceToPoint(p) < near] for p in (first, last)]
        return swept(tool, ends[0], ends[1], {}, cut)


    def _flat_profile(self, name):
        """The faces of a sketch's area where it stands, and its curves by the names of their pieces."""
        sketch, pieces = self.made[name], {}
        place = sketch.Placement.toMatrix()
        area = [sketch.InternalShape.getElement(sub[len("Internal"):]).copy() for sub, _p in self.regions[name]]
        for face in area:
            face.transformShape(place, True)
        for key, curve in self.drawn[name].pieces():
            edge = curve.toShape()
            edge.transformShape(place, True)
            pieces.setdefault(key, []).append(edge)
        return area, pieces

    def _trace_through(self, step, obj):
        """A sweep's or a loft's faces: its first outline's side, its last one's, and the sides by the pieces of the first."""
        tool, cut = tool_of(obj), step["op"] == "cut"
        names = [step["sketch"]] if step["op"] == "sweep" else list(step.get("loft") or step["sketches"])
        area, pieces = self._flat_profile(names[0])
        start = [] if step.get("from") else area
        if step["op"] == "sweep" and not step.get("to"):
            if "helix" in step["along"]:
                rest = [f for f in tool.Faces if type(f.Surface).__name__ == "Plane" and not faces.lies_on(f, area)
                        and abs(f.Area - sum(a.Area for a in area)) < 1e-4 * f.Area]  # fmt: skip
                return swept(tool, start, rest, pieces, cut)
            points = step["along"].get("points") or step["along"]["spline"]
            last = vector(points[-1])
            end = [f for f in tool.Faces if type(f.Surface).__name__ == "Plane" and not faces.lies_on(f, area)
                   and abs((last - f.CenterOfMass).dot(f.Surface.Axis)) < 1e-5]  # fmt: skip
        else:
            end = [] if step["op"] == "loft" and step.get("to") else self._flat_profile(step.get("to") if step["op"] == "sweep"
                                                                                        else names[-1])[0]  # fmt: skip
        return swept(tool, start, end, pieces, cut)


def tool_of(obj):
    """The solid that a step adds or takes away, in the body's coordinates."""
    if "AddSubShape" not in obj.PropertiesList:
        from .. import extrude, extrude_bodies, loft, pipe, primitives, sweep

        if pipe.is_pipe(obj):
            return obj.Proxy.tool(obj)
        if extrude.is_intersect(obj):
            profiles, options = extrude.read(obj)
            reach = [obj.BaseFeature.Shape.copy()] if obj.BaseFeature else []
            for shape in reach:
                shape.transformShape(primitives.body_placement(obj).toMatrix(), True)
            tool = extrude_bodies.tool_prism(profiles, options, reach)
        elif loft.is_loft(obj):
            tool = loft.tool_shape(*loft.read(obj))
        else:
            tool = sweep.tool_shape(*sweep.read(obj))
        tool.transformShape(primitives.body_placement(obj).inverse().toMatrix(), True)
        return tool
    tool = obj.AddSubShape.copy()
    if not obj.Placement.isIdentity():
        tool.transformShape(obj.Placement.toMatrix(), True)
    return tool
