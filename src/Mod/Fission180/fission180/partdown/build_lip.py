# SPDX-License-Identifier: LGPL-2.1-or-later
"""Lips and grooves of a Partdown part (no Qt)."""


import Part

from . import faces, values
from .build_faces import FaceSteps
from .making import Cannot, mark
from ..i18n import tr

CONVERTED = ("lip",)


def rows_of(edges):
    """[(name, edge)] as the rows that hang together, end to end."""
    rows = []
    for name, edge in edges:
        ends = [v.Point for v in edge.Vertexes]
        touching = [row for row in rows if any((p - q).Length < 1e-6 for _n, _e, those in row for p in ends for q in those)]
        rows = [row for row in rows if row not in touching] + [[r for row in touching for r in row] + [(name, edge, ends)]]
    return [[(name, edge) for name, edge, _ends in row] for row in rows]


def _middle(edge):
    return edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)


def same_edge(one, other):
    return abs(one.Length - other.Length) < 1e-5 and (_middle(one) - _middle(other)).Length < 1e-5 and (
        one.CenterOfMass - other.CenterOfMass).Length < 1e-5  # fmt: skip


def goes_round_a_corner(face, row):
    """Two edges of the row meet in a sharp corner that the face lies around (more than half a turn)."""
    ends = []
    for _name, edge in row:
        for at, sign in ((edge.FirstParameter, 1.0), (edge.LastParameter, -1.0)):
            ends.append((edge.valueAt(at), edge.tangentAt(at) * sign))
    for i, (point, way) in enumerate(ends):
        for other, back in ends[i + 1:]:
            into = way + back
            if (other - point).Length > 1e-6 or into.Length < 1e-3 or into.Length > 2.0 - 1e-9:
                continue
            if face.distToShape(Part.Vertex(point - into.normalize() * 0.01))[0] < 1e-6:
                return True
    return False


class Lips(FaceSteps):
    def _lip(self, step):
        """The strip of a flat face beside some others, raised or cut in: Fission's Lip. One step for each row of edges
        that hangs together: the first is the line's own, the others are marked .row2 and so on."""
        if abs(values.number(step["height"])) < 1e-9:
            self.note(step, tr("its height is 0 now, so there is no step for it: when the height changes, import the file again."))
            return None
        shape = self._tip().Shape
        face_name, face, way = faces.one_flat(step["face"], self.traces, shape)
        beside = [f for f in faces.find(step["along"], self.traces, shape) if f != face_name]
        walls = [shape.getElement(n) for n in beside]
        edges = [("Edge%d" % i, e) for i, e in enumerate(shape.Edges, start=1)
                 if any(e.isSame(o) for o in face.Edges) and any(e.isSame(o) for w in walls for o in w.Edges)]  # fmt: skip
        if not edges:
            raise Cannot(tr("the faces after along: do not meet that face."))
        rows = rows_of(edges)
        if any(goes_round_a_corner(face, row) for row in rows):
            self.note(step, tr("where it goes round a sharp corner, the strip has a square corner; the file does not say how it looks there."))
        made = [self._one_lip(step, self._tip(), face_name, [name for name, _edge in rows[0]])]
        try:
            for number, row in enumerate(rows[1:], start=2):
                self._compute(made[-1])
                tip = self._tip()
                on, names = self._again(tip.Shape, face, way, [edge for _name, edge in row])
                made.append(self._one_lip(step, tip, on, names))
                mark(made[-1], "%s.row%d" % (step["key"], number))
                made[-1].Label = "%s (%d)" % (step["title"], number)
            if len(made) > 1:
                self._compute(made[-1])
        except Exception:
            from .. import bodies

            for obj in reversed(made[1:]):
                bodies.remove_step(obj)
            raise
        return made[0]

    def _again(self, shape, face, way, edges):
        """(the face, the edges) by their names after another strip was made on the same face."""
        for i, now in enumerate(shape.Faces, start=1):
            if type(now.Surface).__name__ != "Plane" or not faces.lies_on(now, [face]):
                continue
            names = ["Edge%d" % k for edge in edges for k, e in enumerate(shape.Edges, start=1)
                     if same_edge(e, edge) and any(e.isSame(o) for o in now.Edges)]  # fmt: skip
            if len(names) == len(edges):
                return "Face%d" % i, names
        raise Cannot(tr("two of its strips run into each other."))

    def _one_lip(self, step, tip, face, names):
        from .. import plastic_lip

        up = values.number(step["height"]) > 0
        width, tall = ("lip_width", "lip_height") if up else ("groove_width", "groove_depth")
        options = {"type": "lip" if up else "groove", "guide": "pull", "rim_face": face, "linked": [], "inner_draft": 0.0,
                   "outer_draft": 0.0, "tip_radius": 0.0, "root_radius": 0.0, "clearance": 0.0, "clearance_height": 0.0,
                   width: values.number(step["width"]), tall: abs(values.number(step["height"]))}  # fmt: skip
        try:
            feature = plastic_lip.make(tip, names, options, name=step["id"])
        except plastic_lip.LipError as exc:
            raise Cannot(str(exc))
        for key, text in ((width, self.formula(step["width"])), (tall, self._signed(step["height"], 1 if up else -1)[1])):
            if text:
                self._bind(feature, plastic_lip.PROP_OF[key], text)
        return feature
