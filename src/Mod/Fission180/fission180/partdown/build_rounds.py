# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets of a Partdown part whose radius changes or that lie between faces, chamfers with two sizes (no Qt)."""

import FreeCAD as App
import Part

from . import faces, values
from .build_flange import Flanges
from .making import Cannot
from ..i18n import tr, trn

ON = 1e-6  # mm: a point lies on an edge


def places(shape, names, chain, points):
    """[(place 0..1 along the edges, index of the point)] in their order; Cannot for a point beside the edges."""
    from .. import blend, fillet_sets

    info, out = blend.ShapeInfo(shape), []
    if fillet_sets.run_count(info, names, chain) != 1:
        raise Cannot(tr("a radius that changes needs one edge, or edges that go on from each other."))
    edges = [shape.getElement(n) for n in fillet_sets.set_edges(info, names, chain)]
    for i, point in enumerate(points):
        spot = App.Vector(*(values.number(c) for c in point))
        beside = min(edge.distToShape(Part.Vertex(spot))[0] for edge in edges)
        if beside > ON:
            raise Cannot(tr("the point [{point}] does not lie on the edge: it is {distance} mm beside it.",
                point=", ".join(values.digits(c) for c in spot), distance=values.digits(round(beside, 4))))  # fmt: skip
        out.append((fillet_sets.position_of(info, names, spot, chain)[1], i))
    return sorted(out)


def size_names(obj, step):
    """{path: names of the properties that have this number of a fillet or chamfer line} (a list for several numbers)."""
    from .. import fillet_sets

    spec = fillet_sets.read_spec(obj)
    rows = range(1, len(spec.get("sets", [])) + 1)
    if step.get("full") is not None:
        return {}
    if step.get("between") is not None:
        return {"r": ("Size1",)}
    size, first = step["size"], tuple("Size%d" % k for k in rows)
    if not isinstance(size, list):
        return dict({"size": first}, **({"angle": tuple("Angle%d" % k for k in rows)} if step.get("angle") is not None else {}))
    if step["op"] == "chamfer":
        return {"size": [first, tuple("SizeB%d" % k for k in rows)]}
    base, _spec, names = fillet_sets.read(obj)[:3]
    order, props = places(base.Shape, names, spec["sets"][0]["tangent_chain"], step["at"]), {}
    for k, (_place, i) in enumerate(order):
        props[i] = ("StartRadius1",) if k == 0 else ("EndRadius1",) if k == len(order) - 1 else ("PointRadius1_%d" % k,)
    if len(size) <= 3:
        return {"size": [props[i] for i in range(len(size))]}
    return {"size.%d" % i: props[i] for i in range(len(size))}


class Rounds(Flanges):
    def _rounds(self, step, kind):
        """The step of a fillet or chamfer that one size on each edge does not say; None for a plain one."""
        if step.get("between") is not None:
            return self._full_round(step) if step.get("full") is not None else self._between_two(step)
        if kind == "fillet" and isinstance(step["size"], list):
            return self._changing(step)
        if kind == "chamfer" and (isinstance(step["size"], list) or step.get("angle") is not None or step.get("along") is not None):
            return self._uneven(step)
        if kind == "chamfer" and step.get("run_on") is False:
            self._runs_on(step)
        return None

    # -- fillets

    def _changing(self, step):
        """A radius that changes between points of the edge: Fission's Variable fillet."""
        from .. import fillet_core

        tip = self._tip()
        names = faces.edges(step["edges"], self.traces, tip.Shape)
        chain = step.get("run_on") is not False
        rows = [(place, step["size"][i], step["at"][i]) for place, i in places(tip.Shape, names, chain, step["at"])]
        if len(rows) < 2 or rows[0][0] > 1e-6 or rows[-1][0] < 1 - 1e-6:
            raise Cannot(tr("the radius is given for a part of the edge only: the file does not say what it is outside its first "
                         "and last point. Give one for each end."))  # fmt: skip
        spec, row = fillet_core.default_spec("fillet"), fillet_core.new_set("fillet")
        row.update(count=len(names), tangent_chain=chain, radius_type="variable", radius=values.number(rows[0][1]),
                   start=values.number(rows[0][1]), end=values.number(rows[-1][1]),
                   points=[[at, values.number(size)] for at, size, _p in rows[1:-1]])  # fmt: skip
        texts = {"StartRadius1": rows[0][1], "EndRadius1": rows[-1][1]}
        texts.update({"PointRadius1_%d" % k: size for k, (_at, size, _p) in enumerate(rows[1:-1], start=1)})
        if any(values.formula(c) for _at, _size, point in rows[1:-1] for c in point):
            self.note(step, tr("The points between the ends stay at their share of the edge's length when a parameter changes."))
        return self._blend(step, spec, [row], names, texts)

    def _blend(self, step, spec, rows, names, texts, check=None):
        from .. import blend, fillet_core, fillet_sets

        spec["sets"], tip = rows, self._tip()
        try:
            shape = fillet_sets.compute(tip.Shape, spec, names)
            if check is not None:
                check(shape)
            feature = fillet_sets.make(self.body, tip, spec, names, name=step["id"])
        except (blend.BlendError, fillet_core.SetError) as exc:
            raise Cannot(str(exc))
        for prop, num in texts.items():
            text = self.formula(num, "deg") if prop.startswith("Angle") else self.formula(num)
            if text:
                self._bind(feature, prop, text)
        return feature

    def _one_face(self, terms, word):
        names = faces.find(terms, self.traces, self._tip().Shape)
        if len(names) != 1:
            if word == "full:":
                raise Cannot(trn(
                    "full: means {n} face, and one is needed.",
                    "full: means {n} faces, and one is needed.",
                    len(names),
                ))
            raise Cannot(trn(
                "each side of between: means {n} face, and one is needed.",
                "each side of between: means {n} faces, and one is needed.",
                len(names),
            ))
        return names[0]

    def _two_faces(self, step):
        if len(step["between"]) != 2:
            raise Cannot(tr("between: needs two faces."))
        return [self._one_face(terms, "between:") for terms in step["between"]]

    def _full_round(self, step):
        """The whole face between two others becomes round, at the radius that fits: Fission's Full Round Fillet."""
        from .. import fillet_core

        one, other = self._two_faces(step)
        spec, row = fillet_core.default_spec("fillet"), fillet_core.new_set("fillet", "full_round")
        spec["mode"], row["count"], row["chain"] = "full_round", 3, False
        return self._blend(step, spec, [row], [one, self._one_face(step["full"], "full:"), other], {})

    def _between_two(self, step):
        """A round that touches two faces. Where they meet it is the fillet of their edge; what lies between them is
        taken away first (a Delete Face of its own), so that they meet."""
        from .. import delete, fillet_core

        tip = self._tip()
        one, other = self._two_faces(step)
        near = App.Vector(*(values.number(c) for c in step["near"])) if step.get("near") else None
        names, gone = self._way_between(tip.Shape, one, other, near)
        marks = [tip.Shape.getElement(n) for n in (one, other)]
        if gone:
            try:
                obj = delete.delete_faces(tip, gone)
            except ValueError as exc:
                raise Cannot(tr("what lies between the two faces cannot be taken away: {error}", error=str(exc)))
            self._own(obj, step, ".between", "between the faces")  # no-tr
            self._compute(obj)
            tip = self._tip()
            names = self._edges_where(tip.Shape, marks)
            if not names:
                raise Cannot(tr("the two faces do not meet without what lies between them."))
        spec, row = fillet_core.default_spec("fillet"), fillet_core.new_set("fillet")
        row.update(count=len(names), radius=values.number(step["r"]))
        check = (lambda shape: self._touches(shape, tip.Shape, marks)) if gone else None
        return self._blend(step, spec, [row], names, {"Size1": step["r"]}, check)

    @staticmethod
    def _edges_where(shape, marks):
        """The edges where the faces on two surfaces meet."""
        from .build_faces import same_surface

        sides = [[f for f in shape.Faces if same_surface(f, mark)] for mark in marks]
        out = []
        for i, edge in enumerate(shape.Edges, start=1):
            if all(any(e.isSame(edge) for f in side for e in f.Edges) for side in sides):
                out.append("Edge%d" % i)
        return out

    def _way_between(self, shape, one, other, near):
        """(edges where the two faces meet, []) or ([], the faces that lie between them)."""
        edges = shape.Edges
        a, b = shape.getElement(one), shape.getElement(other)
        shared = [i for i, e in enumerate(edges, start=1)
                  if any(x.isSame(e) for x in a.Edges) and any(x.isSame(e) for x in b.Edges)]  # fmt: skip
        if shared:
            runs = []
            for n in shared:  # (edges with a corner in common are one place)
                on = [run for run in runs if any(x.isSame(y) for m in run for x in edges[m - 1].Vertexes for y in edges[n - 1].Vertexes)]
                runs = [run for run in runs if run not in on] + [sum(on, []) + [n]]
            if len(runs) > 1:
                if near is None:
                    raise Cannot(trn(
                        "the two faces meet in {n} place: near: has to say which.",
                        "the two faces meet in {n} places: near: has to say which.",
                        len(runs),
                    ))
                runs.sort(key=lambda run: min(edges[n - 1].distToShape(Part.Vertex(near))[0] for n in run))
            return ["Edge%d" % n for n in runs[0]], []
        ways = [faces.flat_way(f) for f in (a, b)]
        if None in ways or ways[0].cross(ways[1]).Length < 1e-7:
            raise Cannot(tr("the two faces do not meet, and one of them is curved or they are parallel. For the whole top of a "
                         "wall write full: with that top."))  # fmt: skip
        along = ways[0].cross(ways[1]).normalize()
        found = self._chains(shape, one, other, along)
        if not found:
            raise Cannot(tr("there is no way from one of the two faces to the other along the round."))
        if near is not None:
            spot = Part.Vertex(near)
            found.sort(key=lambda way: min(shape.getElement(n).distToShape(spot)[0] for n in way))
        elif len(found) > 1:
            raise Cannot(trn(
                "the two faces have {n} way between them: near: has to say which.",
                "the two faces have {n} ways between them: near: has to say which.",
                len(found),
            ))
        return [], found[0]

    @staticmethod
    def _chains(shape, one, other, along):
        """The shortest rows of faces from one face to another, over edges that run the way of the round."""
        beside = {}
        for i, face in enumerate(shape.Faces, start=1):
            for edge in face.Edges:
                if type(edge.Curve).__name__ in ("Line", "LineSegment") and edge.tangentAt(edge.FirstParameter).cross(along).Length < 1e-7:
                    beside.setdefault(edge.hashCode(), []).append(("Face%d" % i, edge))
        steps = {}
        for rows in beside.values():
            for name, edge in rows:
                steps.setdefault(name, set()).update(n for n, e in rows if n != name and e.isSame(edge))
        ways = [[one]]
        for _far in range(6):
            ways = [way + [n] for way in ways for n in sorted(steps.get(way[-1], ())) if n not in way]
            done = [way[1:-1] for way in ways if way[-1] == other]
            if done:
                return done
        return []

    @staticmethod
    def _touches(after, before, marks):
        """The round has to touch the two faces where they were before what lay between them was taken away."""
        news = [f for f in after.Faces if not faces.lies_on(f, before.Faces)]
        for mark in marks:
            for face in news:
                for edge in face.Edges:
                    middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                    way = faces.flat_way(mark)
                    if way is not None and abs((middle - mark.CenterOfMass).dot(way)) < 1e-6 and (
                            mark.distToShape(Part.Vertex(middle))[0] > 1e-5):  # fmt: skip
                        raise Cannot(tr("the round is too small to reach over what lies between the two faces."))

    # -- chamfers

    def _uneven(self, step):
        """A chamfer with two sizes, or a size and an angle: along: says on which faces the first size lies."""
        from .. import blend, fillet_core, fillet_sets

        tip = self._tip()
        size, two = step["size"], isinstance(step["size"], list)
        if step.get("along") is None:
            raise Cannot(tr("the chamfer has an angle and no along:, which says the faces that it is measured from."))
        if two and step.get("angle") is not None:
            raise Cannot(tr("the chamfer has two sizes and an angle: one is too much."))
        if step.get("run_on") is False:
            self._runs_on(step)
        info = blend.ShapeInfo(tip.Shape)
        names = fillet_sets._expand(info, faces.edges(step["edges"], self.traces, tip.Shape))
        along = set(faces.find(step["along"], self.traces, tip.Shape))
        rows, picks, texts = [], [], {}
        turned = {name: self._other_side(info, name, along) for name in names}
        for flip in (False, True):
            mine = [name for name in names if turned[name] is flip]
            if not mine:
                continue
            row, k = fillet_core.new_set("chamfer"), len(rows) + 1
            row.update(count=len(mine), flip=flip, chamfer_type="two" if two else "angle",
                       distance=values.number(size[0] if two else size))  # fmt: skip
            texts["Size%d" % k] = size[0] if two else size
            if two:
                row["distance2"], texts["SizeB%d" % k] = values.number(size[1]), size[1]
            else:
                row["angle"], texts["Angle%d" % k] = values.number(step["angle"]), step["angle"]
            rows.append(row)
            picks += mine
        return self._blend(step, fillet_core.default_spec("chamfer"), rows, picks, texts)

    @staticmethod
    def _other_side(info, name, along):
        """Whether Fission measures the first size of this edge on the other face than along: says."""
        from .. import blend

        frame = info.frame(name)
        beside = [next("Face%d" % i for i, f in enumerate(info.shape.Faces, start=1) if f.isSame(face)) for face in frame["faces"]]
        if len([n for n in beside if n in along]) != 1:
            raise Cannot(tr("along: has to name one of the two faces at each edge, so that the first size has its side."))
        return beside[blend.reference_face(info, name)] not in along

    def _runs_on(self, step):
        """run_on: false is no more than what is picked, and Fission's Chamfer always runs on: only where that is the same."""
        from .. import blend, fillet_sets

        shape = self._tip().Shape
        names = faces.edges(step["edges"], self.traces, shape)
        if set(fillet_sets._expand(blend.ShapeInfo(shape), names)) != set(names):
            raise Cannot(tr("run_on: false: Fission's Chamfer always runs on along edges that continue smoothly."))
