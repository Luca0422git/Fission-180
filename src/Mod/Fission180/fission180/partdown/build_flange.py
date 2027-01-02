# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bent walls of a Partdown part: the plate becomes a sheet metal body, the walls Fission's Flange (no Qt)."""

import math

import FreeCAD as App

from . import faces, values
from .build_lip import Lips
from .making import Cannot, mark
from ..i18n import tr

CONVERTED = ("flange",)


class Flanges(Lips):
    def _flange(self, step):
        from .. import sheetmetal_flange as flange

        for word, why in (
            ("wider", tr("wider: is not converted: Fission's Flange does not make a wall that is wider than its bend.")),
            ("miter", tr("miter: is not converted: Fission's Flange does not make a wall with leaning sides.")),
        ):
            if step.get(word) is not None:
                raise Cannot(why)
        tip = self._tip()
        angle, side = values.number(step.get("angle", 90)), 1
        if angle < 0:
            angle, side = -angle, -1
        edge, thick, way = self._edge_to_bend(step, tip.Shape, side)
        self._sheet_metal(step, thick)
        options = {"kind": "edge", "angle": angle, "extent": "distance", "position": "inside" if step.get("flush") else "adjacent"}
        texts = {"angle": self._signed(step["angle"], side, "deg")[1] if step.get("angle") is not None else None}
        if step.get("flush") and abs(angle - 90.0) > 1e-9:
            raise Cannot(tr("flush: with another angle than 90 degrees: the file does not say what is flush there."))
        self._length_of(step, options, texts, angle)
        if step.get("radius") is not None:
            options.update(override_bend_radius=True, bend_radius=values.number(step["radius"]))
            texts["bend_radius"] = self.formula(step["radius"])
        planes = self._width_of(step, tip.Shape.getElement(edge), way, options, texts)
        if options.get("width_type", "full") != "full" or step.get("relief") is not None:
            self._slots_of(step, options, texts)
        try:
            feature = flange.make(self.doc, "edge", [(tip, edge)], options, name=step["id"], offset_refs=planes)
        except (flange.FormError, ValueError) as exc:
            raise Cannot(str(exc))
        for key, text in texts.items():
            if text:
                self._bind(feature, "Angle" if key == "angle" else flange.LENGTHS[key][0], text)
        if step.get("corner") is not None:
            self._round_ends(step, feature)
        return feature

    def _edge_to_bend(self, step, shape, side):
        """(the edge that the wall is bent over, the NUM of the plate's thickness, the way out of the side)"""
        _name, face, out = faces.one_flat(step["face"], self.traces, shape)
        plate = {k: v for k, v in step["face"][0].items() if k in ("step", "copy", "index")}
        origin = self.steps.get(plate["step"], {})
        if origin.get("op") not in ("extrude", "flange"):
            raise Cannot(tr("a wall is bent from a side of an extrude or of another flange, and {step} is neither.", step=plate["step"]))
        both = {word: [shape.getElement(n) for n in faces.find([dict(plate, face=word)], self.traces, shape)] for word in ("start", "end")}
        rows = [[i for i, e in enumerate(shape.Edges, start=1) if any(e.isSame(o) for o in face.Edges)
                 and any(e.isSame(o) for f in both[word] for o in f.Edges)] for word in ("start", "end")]  # fmt: skip
        found = rows[1] if side > 0 else rows[0]
        if len(found) != 1 or type(shape.Edges[found[0] - 1].Curve).__name__ not in ("Line", "LineSegment"):
            raise Cannot(tr("{face} is not one straight side of the plate.", face=faces.said(step["face"][0])))
        if origin["op"] == "flange":
            return "Edge%d" % found[0], None, out
        across = faces.flat_way(both["end"][0])
        thick = abs((both["end"][0].CenterOfMass - both["start"][0].CenterOfMass).dot(across))
        height = origin.get("height")
        if height is None or abs(abs(values.number(height)) - thick) > 1e-6:
            height = thick
        elif values.number(height) < 0:
            height = values.num(values.minus(values.quantity(height)))
        return "Edge%d" % found[0], height, out

    def _sheet_metal(self, step, thick):
        """The part follows a sheet metal rule of its own, as thick as its plate."""
        from .. import sheetmetal, sheetmetal_core, sheetmetal_formulas

        if sheetmetal.is_sheet_metal_body(self.body):
            now = sheetmetal.rule_for_body(self.body)["thickness"]
            if thick is not None and abs(now - values.number(thick)) > 1e-6:
                raise Cannot(tr("this plate is {thickness} thick and the part's first one {first}: a sheet metal body has one thickness.", thickness="%g" % (values.number(thick),), first="%g" % (now,)))  # fmt: skip
            return
        taken = [r["name"] for r in sheetmetal.design_rules(self.doc)]
        name = sheetmetal_core.unique_name("%s (sheet)" % self.plan["title"], taken)
        rule = sheetmetal_core.make_rule(name, thickness=repr(values.number(thick)), bend_relief_shape="straight")
        if self.formula(thick):
            sheetmetal_formulas.put(self.doc, rule, "thickness", self.formula(thick))
        sheetmetal.save_rule(self.doc, rule)
        sheetmetal.make_sheet_metal_body(self.body, name)

    def _length_of(self, step, options, texts, angle):
        flat = step.get("flat")
        if flat is not None and flat is not False:
            length = step["length"] if flat is True else flat
            options["datum"] = "tangent"
        else:
            length = step["length"]
            options["datum"] = "outer"
            if abs(angle - 90.0) > 1e-9:
                raise Cannot(tr("a length on the outside with another angle than 90 degrees: the file does not say from which "
                             "point it is measured there. With flat: (the length of the flat part) it can be made."))  # fmt: skip
        options["height"], texts["height"] = values.number(length), self.formula(length)

    def _width_of(self, step, edge, out, options, texts):
        """How much of the side is bent; for a tab at a point the two planes that it ends at."""
        width, at, inset = step.get("width"), step.get("at"), step.get("inset")
        if inset is not None:
            if width is not None or at is not None:
                raise Cannot(tr("inset: together with width: or at: is not converted."))
            two = inset if isinstance(inset, list) else [inset, inset]
            if len(two) != 2:
                raise Cannot(tr("inset: takes one value, or two: left and right."))
            first, last = two if self._runs_right(edge, out) else two[::-1]
            options.update(width_type="two_offsets", distance1=values.number(first), width2=values.number(last))
            texts.update(distance1=self.formula(first), width2=self.formula(last))
        elif at is not None and width is None:
            raise Cannot(tr("at: needs the width: of the tab that it places."))
        elif at is not None:
            along = edge.tangentAt(edge.FirstParameter)
            planes = []
            for number, sign in ((1, -1.0), (2, 1.0)):
                half = values.product([("*", values.quantity(width)), ("*", values.plain(sign * 0.5))])
                spot = [values.num(values.total([("+", values.quantity(c)), ("+", values.times(half, k))]))
                        if abs(k) > 1e-9 else c for c, k in zip(at, along)]  # fmt: skip
                place = App.Placement(App.Vector(*(values.number(c) for c in spot)), App.Rotation(App.Vector(0, 0, 1), along))
                planes.append(self._datum("Plane", step, place, spot, ".plane%d" % number, "side %d" % number))  # no-tr
            options.update(width_type="two_offsets", distance1=0.0, width2=0.0)
            return [(plane, "") for plane in planes]
        elif width is not None:
            options.update(width_type="symmetric", width=values.number(width))
            texts["width"] = self.formula(width)
        return None

    def _runs_right(self, edge, out):
        """The edge begins on the left for somebody who looks at the wall's outer side while it stands up."""
        up = self._toward(edge, out)  # (the wall upright)
        right = up.cross(out)
        return (edge.Vertexes[-1].Point - edge.Vertexes[0].Point).dot(right) > 0

    def _toward(self, edge, out):
        """The way that the wall is bent to: square to the plate."""
        shape = self._tip().Shape
        for face in shape.ancestorsOfType(edge, type(shape.Faces[0])):
            way = faces.flat_way(face)
            if way is not None and abs(way.dot(out)) < 1e-6:
                return way
        raise Cannot(tr("the side does not stand square to the plate."))

    def _slots_of(self, step, options, texts):
        """The slots beside a bend that is shorter than its side."""
        from .. import sheetmetal

        rule = sheetmetal.rule_for_body(self.body)
        told = step.get("relief")
        width = rule["bend_relief_width"] if told is None else values.number(told)
        options.update(override_bend_relief=True, relief_shape="straight", relief_width=width,
                       relief_depth=rule["bend_relief_depth"], relief_remnant=0.0)  # fmt: skip
        texts["relief_width"] = self.formula(told) if told is not None else None
        if width > 0:
            size = {"width": "%g" % width, "depth": "%g" % rule["bend_relief_depth"]}
            if told is not None:
                self.note(step, tr("the file does not say how deep the slots beside its bend are: they are {width} wide and go {depth} into the plate.", **size))  # fmt: skip
            else:
                self.note(step, tr("the file does not say how wide and deep the slots beside its bend are: they are {width} wide and go {depth} into the plate.", **size))  # fmt: skip

    def _round_ends(self, step, wall):
        """The two corners at the free end of the wall, rounded: a Fillet of its own."""
        from .. import blend, fillet_core, fillet_sets

        self._compute(wall)
        parts = self._parts_of_wall(wall)
        tip = self._tip()
        ends = [i for i, e in enumerate(tip.Shape.Edges, start=1) if parts["top"] and any(e.isSame(o) for f in parts["top"] for o in f.Edges)
                and any(e.isSame(o) for f in parts["left"] + parts["right"] for o in f.Edges)]  # fmt: skip
        if len(ends) != 2:
            raise Cannot(tr("the two corners of the wall are not found."))
        spec, row = fillet_core.default_spec("fillet"), fillet_core.new_set("fillet")
        row.update(count=2, radius=values.number(step["corner"]), tangent_chain=False)
        spec["sets"] = [row]
        refs = ["Edge%d" % i for i in ends]
        try:
            fillet_sets.compute(tip.Shape, spec, refs)
            feature = fillet_sets.make(self.body, tip, spec, refs, name=step["id"] + "_corners")
        except blend.BlendError as exc:
            raise Cannot(tr("its corners: {error}", error=str(exc)))
        if self.formula(step["corner"]):
            self._bind(feature, "Size1", self.formula(step["corner"]))
        feature.Label = "%s (corners)" % step["title"]
        mark(feature, step["key"] + ".corners")
        self._compute(feature)

    # -- the names of its faces

    def trace_again(self, step, obj):
        if step["op"] != "flange":
            return super().trace_again(step, obj)
        found = self._parts_of_wall(obj)
        parts = {k: found[k] for k in ("start", "end", "bend", "relief") if found[k]}
        parts["sides"] = found["top"] + found["left"] + found["right"]
        return faces.Trace(parts=parts, pieces={(None, k, None): found[k] for k in ("top", "left", "right")})

    def _parts_of_wall(self, wall):
        """{part of a flange: its faces}, told by where they lie beside the edge that it is bent over."""
        from .. import sheetmetal, sheetmetal_flange as flange, sheetmetal_form as form

        before = wall.BaseFeature.Shape
        rule, options = sheetmetal.rule_for_body(self.body), flange.options_of(wall)
        thick = rule["thickness"]
        frame = form.edge_frame(before, wall.Edges[0][1][0].lstrip("?"), thick, bool(options["flip"]))
        turn = math.radians(options["angle"])
        up = frame.out * math.cos(turn) + frame.up * math.sin(turn)  # (along the wall, to its free end)
        outward = frame.out * math.sin(turn) - frame.up * math.cos(turn)
        right = up.cross(outward)
        out = {k: [] for k in ("start", "end", "bend", "relief", "top", "left", "right")}
        for face in wall.Shape.Faces:
            if faces.lies_on(face, before.Faces) and not self._grown(face, before):
                continue
            kind = type(face.Surface).__name__
            if kind == "Cylinder" and abs(abs(face.Surface.Axis.dot(frame.axis)) - 1.0) < 1e-6:
                out["bend"].append(face)
                continue
            point, way = faces.inside_point(face)
            for word, looks in (("start", outward), ("end", outward * -1.0), ("top", up), ("right", right), ("left", right * -1.0)):
                if way.dot(looks) > 1.0 - 1e-6:
                    reach = max((v.Point - frame.origin).dot(frame.up) for v in face.Vertexes)
                    beyond = max((v.Point - frame.origin).dot(frame.out) for v in face.Vertexes)
                    in_plate = reach < thick + 1e-6 and beyond < 1e-6
                    out["relief" if in_plate else word].append(face)
                    break
            else:
                if kind == "Plane":
                    out["relief"].append(face)
        return out

    @staticmethod
    def _grown(face, before):
        """A face that was there and is larger now: the side of the plate and of the wall in one."""
        return not any(face.Area < f.Area + 1e-6 and faces.lies_on(face, [f]) for f in before.Faces)

    def renamed(self, step, before, after):
        super().renamed(step, before, after)
        if step["op"] != "flange" or before is None:
            return
        rows = []
        for new in after.Faces:
            if faces.flat_way(new) is None:
                continue
            for old in before.Faces:
                if faces.flat_way(old) is not None and abs(new.Area - old.Area) > 1e-6 and (
                        new.BoundBox.intersect(old.BoundBox) and new.common(old).Area > 1e-6):
                    rows.append((old, new))
                    break
        self._add_names(rows)
