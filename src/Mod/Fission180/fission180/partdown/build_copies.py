# SPDX-License-Identifier: LGPL-2.1-or-later
"""Copies of features in a Partdown part (repeat, spin, mirror), revolves about a moved axis and shells (no Qt)."""

import FreeCAD as App
import Part

from . import faces, sized, values
from .build_places import level
from .build_shaping import Shaping
from .making import Cannot, mark
from .now import KEY
from ..i18n import tr, trn

CONVERTED = ("revolve", "repeat", "spin", "mirror", "shell")
WITH = (".drill", ".solid")  # the steps that a line makes before the one that has its name


def oneself(points):
    """The points without those that say the place of the one before again."""
    out = []
    for point in points:
        spot = [values.number(c) for c in point]
        if not out or max(abs(a - values.number(b)) for a, b in zip(spot, out[-1])) > 1e-9:
            out.append(point)
    return out


class Copies(Shaping):
    def renamed(self, step, before, after):
        super().renamed(step, before, after)
        if step["op"] in ("repeat", "spin", "mirror"):
            trace = self.traces[step["id"]]
            trace.of, trace.moves = step["of"], lambda: self._moves(step)

    def _moves(self, step):
        """What moves the originals of a line to each of its copies, as the pattern stands now."""
        from .. import pattern

        image = [o for o in self.body.Group if getattr(o, KEY, "") == step["key"] + ".image"]
        kind, options = pattern.read(image[0] if image else self.made[step["id"]])
        return pattern.all_placements(kind, pattern.with_defaults(options))

    # -- revolve

    def _turned(self, step, operation):
        from .. import revolve

        sketch, profile = self._profile(step)
        axis = {"x": "H_Axis", "y": "V_Axis"}.get(step["axis"])
        if axis is None:
            raise Cannot(tr("a revolve goes about the x or the y of its sketch, not about {axis}.", axis=step["axis"]))
        about = (sketch, axis)
        if step.get("at") and (values.number(step["at"]) or self.formula(step["at"])):
            about = (self._moved_axis(step, sketch), "")
        options = {"operation": operation}
        if step.get("angle"):
            options.update(extent="partial", angle=values.number(step["angle"]))
        return revolve.make(profile, about, options, step["id"])

    def _moved_axis(self, step, sketch):
        """An axis of its own beside the sketch's: `at` along x from the y axis, along y from the x axis."""
        line = self.body.newObject("PartDesign::Line", step["id"] + "_axis")
        line.AttachmentSupport = [(sketch, "")]
        line.MapMode = "ObjectZ"
        along, aside = (App.Vector(0, 1, 0), "x") if step["axis"] == "y" else (App.Vector(1, 0, 0), "y")
        base = App.Vector()
        setattr(base, aside, values.number(step["at"]))
        line.AttachmentOffset = App.Placement(base, App.Rotation(App.Vector(0, 0, 1), along))
        text = self.formula(step["at"])
        if text:
            self._bind(line, "AttachmentOffset.Base." + aside, text)
        self._own(line, step, ".axis", "axis")
        self.doc.recompute([line])
        return line

    def _revolve(self, step):
        return self._turned(step, "join")

    # -- copies

    def _seeds(self, step, but=()):
        found = []
        for name in step["of"]:
            obj = self.made.get(name)
            if obj is None or self.steps[name]["op"] == "sketch":
                raise Cannot(tr("{name}, which it copies, was not built.", name=name))
            for other in self.body.Group:
                if getattr(other, KEY, "") in [self.steps[name]["key"] + w for w in WITH]:
                    found.append((other, ""))
            if name in but:
                continue
            if is_thread(obj) and not obj.Modeled:
                self.note(step, tr("The copies of the threaded holes of {name} have their size, not the drawing of the thread.", name=name))
                continue
            found.append((obj, ""))
        return found

    def _copied(self, kind, step, options, texts, but=()):
        from .. import pattern

        options.update(pattern_type="features", objects=self._seeds(step, but), expressions=texts)
        try:
            return pattern.build(kind, options, name=step["id"])
        except pattern.PatternError as exc:
            raise Cannot(str(exc))

    def _count(self, step, options, texts):
        options["quantity"] = int(round(values.number(step["count"])))
        if options["quantity"] < 2:
            raise Cannot(tr("a pattern of one copy makes nothing."))
        text = self.formula(step["count"], "")
        if text:
            texts["quantity"] = text

    def _line(self, step, origin, way):
        """An axis of its own through a point, in a direction told in numbers."""
        line = self.body.newObject("PartDesign::Line", step["id"] + "_axis")
        z = App.Vector(*(values.number(c) for c in way))
        x = list(level(z.normalize()))
        self._at(line, self._told_frame({"origin": origin, "z": way, "x": x}), origin, way, x)
        self._own(line, step, ".axis", "axis")
        self.doc.recompute([line])
        return (line, "")

    def _repeat(self, step):
        if step.get("at"):
            return self._at_points(step)
        by, texts = [values.number(c) for c in step["by"]], {}
        used = [i for i, c in enumerate(by) if abs(c) > 1e-9 or values.formula(step["by"][i])]
        if not any(by):
            raise Cannot(tr("a repeat by nothing puts every copy on the original."))
        if len(used) == 1:
            k = used[0]
            way, far = self._origin(("X_Axis", "Y_Axis", "Z_Axis")[k]), step["by"][k]
        else:
            way = self._line(step, [0, 0, 0], step["by"])
            squares = [("+", values.product([("*", values.quantity(c))] * 2)) for c in step["by"] if values.number(c) or values.formula(c)]
            far = values.num(values.call("sqrt", [values.total(squares)]))
        options = {"direction": way, "distance": values.number(far), "distribution": "spacing"}
        self._count(step, options, texts)
        if self.formula(far):
            texts["distance"] = self.formula(far)
        return self._copied("rectangular", step, options, texts)

    def _at_points(self, step):
        """Copies at single points: a Pattern on Path with one at every point of a path through them."""
        points = oneself(step["at"])
        if sized.any_said((step.get("layout") or {}).get("count")):
            rows = self._in_rows(step["layout"])
            if rows is not None:
                return self._rows(step, rows)
            self.note(step, trn("There stays {n} copy when a parameter says another number: change the text and use Update from Partdown.",
                                "There stay {n} copies when a parameter says another number: change the text and use Update from Partdown.",
                                len(points)))  # fmt: skip
        if len(points) < 2:
            raise Cannot(tr("a repeat at one point is the original alone."))
        curves = self._path_in_space(step, points, False, False, None)[0][0]
        options = {"path": (curves, ""), "distribution": "points", "start_point": 0.0}
        return self._copied("path", step, options, {})

    def _in_rows(self, layout):
        """[(way, how many, how far apart)] of a row or a grid whose number follows a parameter, None for a ring."""
        if layout["kind"] == "row":
            ends = [[values.quantity(c) for c in layout[k]] for k in ("from", "to")]
            way = [values.num(values.total([("+", b), ("-", a)])) for a, b in zip(*ends)]
            return [(way + [0] * (3 - len(way)), layout["count"], "extent")]
        if layout["kind"] == "grid":
            counts, steps = layout["count"], layout["step"]
            ways = ([steps[0], 0, 0], [0, steps[1], 0])
            return [(way, count, "spacing") for way, count in zip(ways, counts) if values.number(count) > 1 or self.formula(count, "")]
        return None

    def _rows(self, step, rows):
        """Copies along one or two directions, as many as the parameters say."""
        options, texts = {"distribution": rows[0][2]}, {}
        for (way, count, _kind), end in zip(rows, ("", "2")):
            used = [i for i, c in enumerate(way) if abs(values.number(c)) > 1e-9 or values.formula(c)]
            if len(used) == 1:
                line, far = self._origin(("X_Axis", "Y_Axis", "Z_Axis")[used[0]]), way[used[0]]
            else:
                line = self._line(step, [0, 0, 0], way)
                squares = [("+", values.product([("*", values.quantity(way[i]))] * 2)) for i in used]
                far = values.num(values.call("sqrt", [values.total(squares)]))
            options.update({"direction" + end: line, "distance" + end: values.number(far),
                            "quantity" + end: int(round(values.number(count)))})  # fmt: skip
            for key, num, unit in (("distance", far, "mm"), ("quantity", count, "")):
                if self.formula(num, unit):
                    texts[key + end] = self.formula(num, unit)
        if options["quantity"] * options.get("quantity2", 1) < 2:
            raise Cannot(tr("a pattern of one copy makes nothing."))
        return self._copied("rectangular", step, options, texts)

    def _spin(self, step):
        about = step.get("about") or "z"
        if isinstance(about, dict):
            if not about.get("place"):
                raise Cannot(tr("a spin about this axis is not converted yet."))
            axis = self._line(step, about["place"]["origin"], about["place"]["z"])
        else:
            axis = self._origin({"x": "X_Axis", "y": "Y_Axis", "z": "Z_Axis"}[about])
        options, texts = {"axis": axis}, {}
        self._count(step, options, texts)
        if step.get("step"):
            turns = values.product([("*", values.quantity(step["step"])), ("*", values.total([
                ("+", values.quantity(step["count"])), ("-", values.plain(1))]))])  # fmt: skip
            angle = values.num(turns)
            if abs(values.number(angle)) > 360.0 + 1e-9:
                raise Cannot(tr("its copies go round by more than one turn ({angle} degrees).", angle="%.6g" % (values.number(angle)),))
            if self.formula(angle, "deg"):
                texts["angle"] = self.formula(angle, "deg")
            options.update(circular_type="angle", angle=values.number(angle))
        return self._copied("circular", step, options, texts)

    def _mirror(self, step):
        plane = step["across"]
        if isinstance(plane, str):
            plane = {"on": plane, "at": 0}
        ref, _way = self._plane(step, plane)
        # (a mirrored thread keeps its hand: it is cut again on the mirrored rod or hole)
        turns = [n for n in step["of"] if is_thread(self.made.get(n))]
        if not self._seeds(step, turns):
            return self._threads_again(step, turns, ref)
        feature = self._copied("mirror", step, {"plane": ref}, {}, turns)
        if not turns:
            return feature
        self.doc.recompute([self.body])
        mark(feature, step["key"] + ".image")
        feature.Label = "%s (image)" % step["title"]
        return self._threads_again(step, turns, ref)

    def _threads_again(self, step, turns, plane):
        """The threads of the lines `turns` on the mirrored faces, with the hand that they have. The last one."""
        from .. import pattern, thread

        point, normal = pattern.plane_of(plane)
        for i, one in enumerate(turns):
            old = self.made[one]
            base, names = old.Faces
            tip = self._tip()
            wanted = [base.Shape.getElement(n).mirror(point, normal) for n in names]
            found = ["Face%d" % (i + 1) for i, f in enumerate(tip.Shape.Faces) if any(same_rod(f, w) for w in wanted)]
            if not found:
                raise Cannot(tr("the rod or hole on which {thread} would lie is not there: copy it in the same line.", thread=one))
            options = thread.read(old)
            new = thread.make(self.body, tip, found, options, step["id"] + ("_%d" % (i + 1) if i + 1 < len(turns) else ""))
            self.doc.recompute([self.body])
            if i + 1 < len(turns):
                new.Label = "%s (%d)" % (step["title"], i + 1)
                mark(new, step["key"] + ".turns%d" % (i + 1))
            if options["modeled"] and not options["full_length"]:
                here = App.Vector(middle_of(old)) - point
                there = point + here - normal * (2 * here.dot(normal))
                if (middle_of(new) - there).Length > options.get("pitch", 1.0) or not new.Shape.isValid():
                    thread.apply(new, tip, found, dict(options, from_end=not options["from_end"]))
                    self.doc.recompute([self.body])
                    if (middle_of(new) - there).Length > options.get("pitch", 1.0):
                        raise Cannot(tr("the mirrored thread of {thread} does not come to its end.", thread=one))
        return new

    # -- shell

    def _shell(self, step):
        from .. import shelling

        tip = self._tip()
        names = faces.find(step["open"], self.traces, tip.Shape) if step.get("open") else []
        thick = []
        for told, wall in step.get("except") or []:
            olds = [tip.Shape.getElement(n) for n in faces.find(told, self.traces, tip.Shape)]
            thick.append((olds, wall))
        options = {"inside": values.number(step["wall"]), "direction": "inside", "tangent": False,
                   "shell_type": "rounded" if step.get("inside") == "round" else "sharp"}  # fmt: skip
        text = self.formula(step["wall"])
        try:
            feature = shelling.make(self.body, tip, names, options, step["id"], formulas={"inside": text} if text else None)
        except shelling.ShellError as exc:
            raise Cannot(str(exc))
        for i, (olds, wall) in enumerate(thick):
            feature = self._thicker(step, i + 1, olds, wall, tip.Shape)
        return feature

    def _thicker(self, step, number, olds, wall, before):
        """A wall that is thicker than the others: its inner faces moved further in, a step of its own."""
        from .. import presspull

        self.doc.recompute([self.body])
        first = self.body.Tip
        more = values.num(values.total([("+", values.quantity(wall)), ("-", values.quantity(step["wall"]))]))
        if abs(values.number(more)) < 1e-9 and not self.formula(more):
            return first
        far = values.number(step["wall"])
        inner = []
        for i, face in enumerate(first.Shape.Faces):
            if not faces.lies_on(face, before.Faces) and any(behind(face, old, far) for old in olds):
                inner.append("Face%d" % (i + 1))
        if not inner:
            raise Cannot(tr("the hollow does not lie behind the faces that get a wall of {wall}.", wall="%g" % (values.number(wall)),))
        feature = presspull.make(self.body, first, inner, values.number(more), "%s_wall%d" % (step["id"], number), "OffsetFace")
        if self.formula(more):
            self._bind(feature, "Distance", self.formula(more))
        feature.Label = "%s (wall %d)" % (step["title"], number)
        mark(feature, step["key"] + ".wall%d" % number)
        return feature


def is_thread(obj):
    return getattr(obj, "Fission180Type", "") == "Thread"


def behind(face, old, far):
    """`face` runs `far` mm behind the face `old`, looking the other way."""
    try:
        point, normal = faces.inside_point(face)
        gap, spots, _infos = old.distToShape(Part.Vertex(point))
        if abs(gap - far) > 1e-4:
            return False
        u, v = old.Surface.parameter(spots[0][0])
        return old.normalAt(u, v).dot(normal) < -1.0 + 1e-4
    except Exception:
        return False


def same_rod(one, other):
    """Two round faces on the same cylinder, one of them along the other."""
    a, b = one.Surface, other.Surface
    if type(a).__name__ != "Cylinder" or type(b).__name__ != "Cylinder" or abs(a.Radius - b.Radius) > 1e-6:
        return False
    if abs(abs(a.Axis.dot(b.Axis)) - 1.0) > 1e-9 or (b.Center - a.Center).cross(a.Axis).Length > 1e-6:
        return False
    along = [sorted(v.Point.dot(a.Axis) for v in f.Vertexes) for f in (one, other)]
    return min(along[0][-1], along[1][-1]) - max(along[0][0], along[1][0]) > 1e-6


def middle_of(obj):
    """The middle of what a thread takes away or changes."""
    return obj.BaseFeature.Shape.cut(obj.Shape).CenterOfGravity

