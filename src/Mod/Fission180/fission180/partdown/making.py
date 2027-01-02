# SPDX-License-Identifier: LGPL-2.1-or-later
"""What everything that builds a Partdown step has in common (no Qt)."""

import FreeCAD as App
import Part

from .. import bodies
from . import faces, values
from .now import KEY
from ..i18n import tr

# why no surface through points is made
BETWEEN = tr("the file gives points of the surface, not how it runs between them, and Fission's could run another way there.")


class Cannot(ValueError):
    """A line that cannot be built in Fission; the message says why."""


def mark(obj, key):
    """The line of the file that a step came from."""
    bodies.add_prop(obj, "App::PropertyString", KEY, "Fission180")
    setattr(obj, KEY, key)


def vector(point):
    """A point of three NUMs, where it is now."""
    return App.Vector(*(values.number(c) for c in point))


def turned_to(z, x):
    """The rotation whose own z and x point these ways."""
    return App.Rotation(x, z.cross(x), z, "ZXY")


class Helpers:
    """Planes, axes and points that a step stands on: construction of its own, marked with the step's line."""

    def _own(self, obj, step, suffix, words):
        """A construction or sketch made for a step: named and marked as its own, never the step itself."""
        obj.Label = "%s (%s)" % (step["title"], words)
        mark(obj, step["key"] + suffix)
        bodies.set_shown(obj, False)
        return obj

    def _datum(self, kind, step, place, origin=None, suffix=".plane", words="plane"):
        """A construction at `place` (coordinates of the body); `origin`: the NUMs of its place, whose formulas it follows."""
        obj = self.body.newObject("PartDesign::" + kind, step["id"] + "_" + words)
        obj.AttachmentSupport = [self._origin("XY_Plane")]
        obj.MapMode = {"Plane": "FlatFace", "Line": "ObjectZ", "Point": "ObjectOrigin"}[kind]
        obj.AttachmentOffset = place
        for axis, num in zip("xyz", origin or ()):
            text = self.formula(num)
            if text:
                self._bind(obj, "AttachmentOffset.Base." + axis, text)
        self._own(obj, step, suffix, words)
        self.doc.recompute([obj])
        return obj

    def _expression(self, num, unit="mm"):
        """The formula of a number as FreeCAD's own expression text, or None."""
        from .. import parameters, parameters_core

        text = self.formula(num, unit)
        return parameters_core.to_freecad(text, parameters.user_names(self.doc)) if text else None

    def note(self, step, reason):
        """Something about a line that a person should know, though it was built."""
        self.findings.append((step, reason))


def _onward(row, edges, sides):
    """The side faces that carry on `row` (they begin at `edges`), section after section, to the end of the way."""
    found, begin = list(row), list(edges)
    while row:
        cross = []
        for face in row:
            for edge in face.Edges:
                if edge.Degenerated or edge.isSeam(face) or any(edge.isSame(e) for other in row if other is not face
                                                                for e in other.Edges):  # fmt: skip
                    continue
                middle = Part.Vertex(edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0))
                if any(middle.distToShape(b)[0] < 1e-4 for b in begin):
                    continue  # (where this section begins)
                if not _touches(edge, begin):
                    cross.append(edge)
        next_ = [f for f in sides if not any(f.isSame(o) for o in found) and any(e.isSame(c) for e in f.Edges for c in cross)]
        found += next_
        row, begin = next_, cross
    return found


def _touches(edge, begin):
    """The edge starts or ends on an edge where the section begins: it runs along the way, not across it."""
    return any(v.distToShape(b)[0] < 1e-6 for v in edge.Vertexes for b in begin)


def swept(tool, start, end, pieces, cut=False):
    """The Trace of a solid that runs from the faces `start` to the faces `end`; `pieces` {name: [edges at its start]}."""
    begins = [f for f in tool.Faces if start and faces.lies_on(f, start)]
    ends = [f for f in tool.Faces if end and faces.lies_on(f, end) and not any(f.isSame(b) for b in begins)]
    sides = [f for f in tool.Faces if not any(f.isSame(o) for o in begins + ends)]
    named = {}
    for key, edges in pieces.items():
        spots = [Part.Vertex(e.valueAt((e.FirstParameter + e.LastParameter) / 2.0)) for e in edges]
        named[key] = _onward([f for f in sides if any(f.distToShape(s)[0] < 1e-4 for s in spots)], edges, sides)
    parts = {"sides": sides, "start": begins, "end": ends}
    if cut:
        parts.update(walls=sides, mouth=begins, floor=ends)
    return faces.Trace({k: v for k, v in parts.items() if v}, named)
