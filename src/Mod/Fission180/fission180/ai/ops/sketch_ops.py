# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design steps for Fusion's sketch tools, built with the same Fission 180 code the
SKETCH tab uses (registered on core.Builder when the package is imported).

  {"op": "sketch_polygon", "sketch": "s1", "center": [x, y], "point": [x, y],
   "sides": 6, "circumscribed": true, "diameter": 5.5, "name": "nut"}
      Circumscribed / Inscribed Polygon (fission180/sketch_polygon.py): `point` is the
      middle of an edge (circumscribed) or a corner (inscribed); "diameter" dimensions
      the polygon's circle (across flats for circumscribed, across corners otherwise),
      named "<name>.diameter" for a later `edit`.

  {"op": "sketch_trim", "sketch": "s1", "points": [[x, y], ...]}
      Trim (T) clicked at each point in turn, by the click's own code
      (fission180/sketch_modify_tools.trim_at): the curve through the point (the drawn one
      of two on top of each other) loses the piece between its neighbouring intersections;
      a curve lying along it (a twin) loses it too; each new end is tied to the curve that
      crosses there only when the solver accepts it, and a trim that would leave a redundant
      or conflicting constraint or move another curve is refused. The answer says what was
      trimmed. Sketches left invalid are repaired the way the SKETCH tab does
      (fission180/sketch_fix.py).
"""

import FreeCAD as App
import Sketcher

from .core import Builder, BuildError


def _sketch(builder, step):
    name = step["sketch"]
    sketch = builder.objects.get(name)
    if sketch is None or builder.ops.get(name) != "sketch":
        raise BuildError(
            "%s: 'sketch' must name an earlier sketch step, got %r" % (step["op"], name)
        )
    return sketch


def op_sketch_polygon(self, step):
    from fission180 import sketch_polygon

    sketch = _sketch(self, step)
    circumscribed = bool(step.get("circumscribed", True))
    center = App.Vector(step["center"][0], step["center"][1], 0)
    point = App.Vector(step["point"][0], step["point"][1], 0)
    ids = sketch_polygon.add_polygon(sketch, step["sides"], center, point, circumscribed)
    if "diameter" in step:
        # the circle to dimension: the one touching the edges (circumscribed) or the
        # one through the corners (inscribed)
        corner, edge = sketch_polygon.circle_indices(ids, step["sides"], circumscribed)
        circle = edge if circumscribed else corner
        index = sketch.addConstraint(
            Sketcher.Constraint("Diameter", circle, float(step["diameter"]))
        )
        if step.get("name"):
            sketch.renameConstraint(index, step["name"] + ".diameter")
    self.doc.recompute()
    if "Invalid" in list(sketch.State):
        raise BuildError("sketch_polygon made %r invalid" % step["sketch"])
    return sketch


def op_sketch_trim(self, step):
    # 2026-12-15: this ran FreeCAD's own trim (sketch.trim), so a line with a twin on top of it
    # got its new end tied to the twin (a redundant constraint), its constraints deleted and
    # added again, and the twin stayed whole; now the same code as a click of Trim
    from fission180 import sketch_fix
    from fission180 import sketch_modify_tools as trim

    sketch = _sketch(self, step)
    for x, y in step["points"]:
        try:
            said = trim.trim_at(sketch, (float(x), float(y)))
        except trim.TrimRefused as exc:
            raise BuildError("sketch_trim at [%g, %g]: %s" % (x, y, exc))
        except Exception as exc:
            raise BuildError("sketch_trim: could not trim at [%g, %g]: %s" % (x, y, exc))
        sketch_fix.repair(sketch)
        sketch.solve()
        notes = getattr(self, "notes", None)
        if notes is not None:
            notes.append(said)
    self.doc.recompute()
    if "Invalid" in list(sketch.State) or sketch.MalformedConstraints:
        raise BuildError(
            "sketch_trim left %r invalid: %s" % (step["sketch"], sketch.MalformedConstraints)
        )
    return sketch


Builder.op_sketch_polygon = op_sketch_polygon
Builder.op_sketch_trim = op_sketch_trim
