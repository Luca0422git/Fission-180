# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quicker ways to find things give what the slower ones gave, in real FreeCAD without a window
(run by Fission180Tests/unit/test_lookups_freecad.py; efficiency, wave 2):

- a circular sketch pattern's hidden spokes, worked out from one read of the sketch and added
  in one call: the same lines, indices and constraints as one by one (sketch_pattern_ties,
  S14-11);
- 3D Sketch ties resolved from one read of the sketch's geometry ids (sketch3d, S12-16);
- the mesh bodies asked from FreeCAD's own type filter (opacity._meshes, S09-15).

Each check prints "lookups OK <name>" or "lookups FAIL <name>: <what>"; the run ends with
"lookups done <count>".
"""

import traceback

import FreeCAD as App

V = App.Vector
RESULTS = []


def _out(name, ok, detail=""):
    RESULTS.append((name, ok))
    if ok:
        print("lookups OK %s" % name, flush=True)
    else:
        print("lookups FAIL %s: %s" % (name, str(detail)[:1500]), flush=True)


def _close(doc):
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


# -- S14-11: a circular pattern's spokes ----------------------------------------------------------
def _pattern_sketch(name, extra):
    """A rectangle (4 lines, picked), an arc and a circle (picked), a point (the centre) and
    `extra` unrelated short lines; the copies of the picked curves added as the tool adds them."""
    import Part
    import Sketcher

    doc = App.newDocument(name)
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    geos = [Part.LineSegment(V(i * 1.0, 100, 0), V(i * 1.0 + 0.5, 100, 0)) for i in range(extra)]
    base = len(geos)
    pts = [(10, 0), (20, 0), (20, 5), (10, 5)]
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        geos.append(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    geos.append(Part.ArcOfCircle(Part.Circle(V(30, 2, 0), V(0, 0, 1), 3), 0.2, 2.0))
    geos.append(Part.Circle(V(-12, 6, 0), V(0, 0, 1), 1.5))
    sk.addGeometry(geos, False)
    sk.addConstraint(
        [Sketcher.Constraint("Coincident", base + i, 2, base + (i + 1) % 4, 1) for i in range(4)]
    )
    centre = sk.addGeometry(Part.Point(V(1, 1, 0)), False)
    doc.recompute()
    picked = list(range(base, base + 6))
    return doc, sk, picked, centre


def _pattern_build(sk, picked, centre, moves):
    from fission180 import sketch_pattern_ties as ties

    geos = sk.Geometry
    first = len(geos)
    copies = []
    for m in moves:
        for g in picked:
            copies.append(geos[g].copy())
    sk.addGeometry(copies, False)
    count = len(picked)
    mappings = [{g: first + m * count + k for k, g in enumerate(picked)} for m in range(len(moves))]
    return ties.build(sk, picked, moves, mappings, (centre, 1))


def _constraint_rows(constraints):
    out = []
    for c in constraints:
        row = [c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, c.Third, c.ThirdPos]
        try:
            row.append(round(float(c.Value), 12))
        except Exception:
            row.append(None)
        out.append(tuple(row))
    return out


def _geometry_rows(sk):
    out = []
    for i, g in enumerate(sk.Geometry):
        row = [g.TypeId, bool(sk.getConstruction(i))]
        for name in ("StartPoint", "EndPoint", "Center"):
            p = getattr(g, name, None)
            if p is not None:
                row.append((p.x, p.y, p.z))
        out.append(tuple(row))
    return out


def _one_by_one():
    """sketch_pattern_ties.Spokes as it was: each point read from the sketch, each line added
    on its own (the reference)."""
    import math

    import Part

    from fission180 import sketch_pattern_ties as ties

    class OneByOne(ties.Spokes):
        def __init__(self, sketch, centre_item, centre):
            self.sketch = sketch
            self.centre_item = tuple(centre_item)
            self.centre = centre
            self.of_original = {}
            self.lines = []

        def _line(self, to_item):
            p = ties._point(self.sketch, to_item[0], to_item[1])
            line = Part.LineSegment(V(self.centre[0], self.centre[1], 0), V(p[0], p[1], 0))
            index = self.sketch.addGeometry(line, True)
            self.lines.append(index)
            return index

        def at_centre(self, item):
            p = ties._point(self.sketch, item[0], item[1])
            return math.hypot(p[0] - self.centre[0], p[1] - self.centre[1]) <= ties.AT_CENTRE

        def add(self):
            return self.lines

    return OneByOne


def check_spokes_as_one_by_one():
    from fission180 import sketch_pattern_core as core
    from fission180 import sketch_pattern_ties as ties

    for extra, count in ((0, 6), (40, 12)):
        moves = core.circular_moves((1.0, 1.0), count, 360.0, "full")
        doc_a, sk_a, picked, centre = _pattern_sketch("lookups_spokes_new", extra)
        doc_b, sk_b, picked_b, centre_b = _pattern_sketch("lookups_spokes_old", extra)
        real = ties.Spokes
        try:
            new = _pattern_build(sk_a, picked, centre, moves)
            ties.Spokes = _one_by_one()
            old = _pattern_build(sk_b, picked_b, centre_b, moves)
        finally:
            ties.Spokes = real
        try:
            same = (
                _constraint_rows(new[0]) == _constraint_rows(old[0])
                and list(new[1]) == list(old[1])
                and new[2:] == old[2:]
                and _geometry_rows(sk_a) == _geometry_rows(sk_b)
            )
            _out(
                "circular pattern (%d copies, %d other curves): the same spokes, indices and "
                "ties" % (count, extra),
                same and len(new[1]) > 0,
                (len(new[0]), len(old[0]), new[1][:6], old[1][:6]),
            )
        finally:
            _close(doc_a)
            _close(doc_b)


# -- S12-16: 3D Sketch ties ----------------------------------------------------------------------
def check_sketch3d_ties():
    import Part

    from fission180 import sketch3d

    doc = App.newDocument("lookups_sketch3d")
    try:
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        for i in range(12):
            sk.addGeometry(Part.LineSegment(V(i, 0, 0), V(i, 5, 0)), False)
        for i in (2, 5, 6):  # ids no longer follow the indices
            sk.delGeometry(i)
        doc.recompute()
        ids = [sk.getGeometryId(i) for i in range(len(sk.Geometry))]

        def old_index(geo_id):
            for i in range(len(sk.Geometry)):
                if sk.getGeometryId(i) == geo_id:
                    return i
            return None

        wanted = ids + [max(ids) + 7, -3]
        _out(
            "geo_index: the same indices",
            [sketch3d.geo_index(sk, g) for g in wanted] == [old_index(g) for g in wanted],
        )
        table = sketch3d.geo_indexes(sk)
        _out(
            "geo_indexes: what geo_index finds for every id",
            all(table.get(g) == sketch3d.geo_index(sk, g) for g in wanted),
        )
        refs = ["v:%d:1" % ids[0], "v:%d:2" % ids[4], "", "v:999999:1", "x", "v:%d:2" % ids[-1]]
        obj = type(
            "Curves",
            (),
            {"Points": [V(9, 9, 9)] * len(refs), "PointTies": refs},
        )()
        old = []
        for ref, p in zip(refs, obj.Points):
            found = sketch3d.resolve(sk, ref)
            old.append(found if found is not None else (p.x, p.y, p.z))
        _out("resolved_points: the same points", sketch3d.resolved_points(obj, sk) == old)
    finally:
        _close(doc)


# -- S09-15: mesh bodies by type ------------------------------------------------------------------
def check_meshes_by_type():
    import Mesh
    import Part

    from fission180 import mesh, opacity

    doc = App.newDocument("lookups_meshes")
    try:
        box = doc.addObject("Part::Feature", "Box")
        box.Shape = Part.makeBox(1, 1, 1)
        first = doc.addObject("Mesh::Feature", "MeshA")
        first.Mesh = Mesh.createBox(1, 1, 1)
        doc.addObject("Part::Feature", "Between").Shape = Part.makeBox(2, 2, 2)
        second = doc.addObject("Mesh::FeaturePython", "MeshB")
        second.Mesh = Mesh.createSphere(1.0, 8)
        third = doc.addObject("Mesh::Feature", "MeshC")
        third.Mesh = Mesh.createBox(2, 1, 1)
        doc.recompute()
        old = [o.Name for o in doc.Objects if mesh.is_mesh(o)]
        new = [o.Name for o in opacity._meshes(doc)]
        _out("mesh bodies: the same ones in the same order", new == old and len(new) == 3, new)
    finally:
        _close(doc)


CHECKS = [check_spokes_as_one_by_one, check_sketch3d_ties, check_meshes_by_type]


def main():
    for check in CHECKS:
        try:
            check()
        except Exception:
            _out(check.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("lookups done %d" % len(CHECKS), flush=True)
