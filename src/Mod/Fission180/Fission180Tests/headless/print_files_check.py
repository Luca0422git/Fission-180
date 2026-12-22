# SPDX-License-Identifier: LGPL-2.1-or-later
"""Files for the 3D printer, read back as a slicer reads them (never-lose-work, 2026-12-22): in
real FreeCAD without a window; the readers here are this file's own (struct, zipfile, ElementTree),
not Fission 180's.

The parts, volumes by hand:
  Plate   100 x 60 x 10 with a hole of radius 8 through it: 60000 - 640 pi = 57989.38
  Ball    a sphere of radius 12.5: 4/3 pi 12.5^3 = 8181.23
  "Rör & <2>"  a tube 20 / 16 round, 30 high, turned 30 degrees about X and 1234.5678 mm away:
          pi (100 - 64) 30 = 3392.92

For 3MF, STL (binary and ASCII) and OBJ, at Low, Medium and High, in millimetres and inches, one
file and one file a body: every triangle's edge is met once the other way round (watertight), the
volume times the unit is the part's (flat triangles are inside the curve by no more than the
surface deviation allows), every part stands where it is, a 3MF says names and unit. The 3MF's
numbers are the mesh's very numbers (FreeCAD's writer rounded them to 6 digits).

Prints "print files ok|BAD <what>" and "print files done <n>". Run by
Fission180Tests/unit/test_print_files_freecad.py."""

import math
import os
import re
import shutil
import struct
import tempfile
import zipfile
from collections import Counter
from xml.etree import ElementTree

count = [0]
FACTOR = {"Millimeter": 1.0, "Inch": 25.4}
CORE = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"


def check(what, ok, detail=""):
    count[0] += 1
    print("print files %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail))


# -- the readers: [(name, [((x, y, z), (x, y, z), (x, y, z)) ...])], unit or None ------------------
def read_stl(path):
    with open(path, "rb") as handle:
        data = handle.read()
    if len(data) >= 84 and len(data) == 84 + 50 * struct.unpack("<I", data[80:84])[0]:
        rows = [struct.unpack("<12f", data[84 + 50 * i : 132 + 50 * i]) for i in range((len(data) - 84) // 50)]
        return [("", [(r[3:6], r[6:9], r[9:12]) for r in rows])], None
    points = [tuple(map(float, m)) for m in re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data.decode("ascii"))]
    return [("", list(zip(points[0::3], points[1::3], points[2::3])))], None


def read_obj(path):
    points, parts = [], []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            word = line.split()
            if not word:
                continue
            if word[0] == "v":
                points.append(tuple(map(float, word[1:4])))
            elif word[0] in ("g", "o"):
                parts.append((line[2:].strip(), []))
            elif word[0] == "f":
                if not parts:  # (one body alone: no group line)
                    parts.append(("", []))
                parts[-1][1].append(tuple(points[int(w.split("/")[0]) - 1] for w in word[1:4]))
    return parts, None


def read_3mf(path):
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        assert {"[Content_Types].xml", "_rels/.rels"} <= set(archive.namelist())
        root = ElementTree.fromstring(archive.read("3D/3dmodel.model"))
    made = {}
    for thing in root.iter(CORE + "object"):
        points = [tuple(float(v.get(a)) for a in "xyz") for v in thing.iter(CORE + "vertex")]
        made[thing.get("id")] = (
            thing.get("name"),
            [tuple(points[int(t.get(a))] for a in ("v1", "v2", "v3")) for t in thing.iter(CORE + "triangle")],
        )
    return [made[i.get("objectid")] for i in root.iter(CORE + "item")], root.get("unit")


def read(path):
    return {".stl": read_stl, ".obj": read_obj, ".3mf": read_3mf}[os.path.splitext(path)[1]](path)


# -- the measures ----------------------------------------------------------------------------------
def volume(triangles):
    total = 0.0
    for (ax, ay, az), (bx, by, bz), (cx, cy, cz) in triangles:
        total += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)
    return total / 6.0


def open_edges(triangles):
    """Edges not met exactly once the other way round (points by their numbers)."""
    edges = Counter()
    for a, b, c in triangles:
        edges.update(((a, b), (b, c), (c, a)))
    return sum(1 for (a, b), n in edges.items() if n != 1 or edges.get((b, a)) != 1)


def box(triangles):
    points = [p for t in triangles for p in t]
    return [min(p[i] for p in points) for i in range(3)] + [max(p[i] for p in points) for i in range(3)]


def main():
    import FreeCAD as App
    import Part

    from fission180 import export

    folder = tempfile.mkdtemp(prefix="fission180-print-files-")
    doc = App.newDocument("Print")
    turn = App.Rotation(App.Vector(1, 0, 0), 30)
    tube = Part.makeCylinder(10, 30).cut(Part.makeCylinder(8, 30))
    plate = Part.makeBox(100, 60, 10).cut(Part.makeCylinder(8, 10, App.Vector(50, 30, 0)))
    parts = []  # (body, volume, area of its curved faces)
    for label, shape, place, exact, curved in (
        ("Plate", plate, App.Placement(), 60000 - 640 * math.pi, 160 * math.pi),
        ("Ball", Part.makeSphere(12.5), App.Placement(App.Vector(0, 0, 80), App.Rotation()), 4 / 3 * math.pi * 12.5**3, 625 * math.pi),
        ("Rör & <2>", tube, App.Placement(App.Vector(1234.5678, -20, 5), turn), 1080 * math.pi, 1080 * math.pi),
    ):
        holder = doc.addObject("Part::Feature", "Solid")
        holder.Shape = shape
        body = doc.addObject("PartDesign::Body", "Body")
        body.Label = label
        body.BaseFeature = holder
        body.Placement = place
        parts.append((body, exact, curved))
    doc.recompute()
    bodies = [p[0] for p in parts]
    try:
        for level in ("Low", "Medium", "High"):
            deviation = export.refinement_values(level)[0]
            for fmt in ("3MF", "STL (Binary)", "STL (ASCII)", "OBJ"):
                for unit in ("Millimeter", "Inch"):
                    if unit == "Inch" and level != "Medium":
                        continue
                    what = "%s %s %s" % (fmt, level, unit)
                    one = os.path.join(folder, what.replace(" ", "_") + export.extension_of(fmt))
                    export.export_mesh_files(doc, bodies, fmt, one, level=level, unit=unit)
                    many = export.export_mesh_files(doc, bodies, fmt, os.path.join(folder, "Many" + one[-4:]), level=level, unit=unit, per_body=True)
                    f = FACTOR[unit]
                    found, says = read(one)
                    if fmt == "3MF":
                        check(what + ": the unit", says == unit.lower(), says)
                    if fmt in ("3MF", "OBJ"):
                        check(what + ": the names", [n for n, _t in found] == [b.Label for b in bodies], [n for n, _t in found])
                    everything = [t for _n, ts in found for t in ts]
                    check(what + ": watertight", open_edges(everything) == 0, open_edges(everything))
                    exact = sum(p[1] for p in parts)
                    slack = sum(p[2] for p in parts) * deviation
                    off = volume(everything) * f**3 - exact
                    check(what + ": the volume", abs(off) <= slack + 1e-6 * exact, (off, slack))
                    check(what + ": a file for each body", len(many) == 3, many)
                    for (body, exact, curved), (path, _count) in zip(parts, many):
                        got, _unit = read(path)
                        triangles = [t for _n, ts in got for t in ts]
                        want = body.Shape.optimalBoundingBox(False, False)
                        want = [want.XMin, want.YMin, want.ZMin, want.XMax, want.YMax, want.ZMax]
                        gap = max(abs(a * f - b) for a, b in zip(box(triangles), want))
                        off = volume(triangles) * f**3 - exact
                        good = open_edges(triangles) == 0 and abs(off) <= curved * deviation + 1e-6 * exact
                        check("%s: %s alone, whole, in its place" % (what, body.Label), good and gap <= deviation + 1e-3, (open_edges(triangles), off, gap))
        # -- every number of a 3MF is the mesh's own
        mesh = export.body_mesh(bodies[2])
        path = os.path.join(folder, "Exact.3mf")
        export.export_mesh_files(doc, [bodies[2]], "3MF", path)
        got = [p for t in read(path)[0][0][1] for p in t]
        want = [p for facet in mesh.Facets for p in facet.Points]
        worst = max(abs(a - b) for p, q in zip(got, want) for a, b in zip(p, q))
        check("3MF: a point 1234.5678 mm away is exact", worst < 1e-5, worst)
    finally:
        App.closeDocument(doc.Name)
        shutil.rmtree(folder, ignore_errors=True)
    print("print files done %d" % count[0])


if __name__ == "__main__":
    main()
