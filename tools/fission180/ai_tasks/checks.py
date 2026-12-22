# SPDX-License-Identifier: LGPL-2.1-or-later
"""The hidden checks of ../ai_try.py: is the finished design what the person asked for?

Runs in FreeCAD (score.py starts it), on the design file the session kept, and measures the
solids themselves (volumes, faces, rays), not what the AI or its tools said about them.
WHOEVER PLAYS THE MODEL MUST NOT READ THIS FILE.

A check is (what, passed, what was found). A task is solved when all its checks pass; notes()
are things worth knowing that do not count (sketches that can still be dragged)."""

import json
import math
import os
import re
import traceback

import FreeCAD as App
import Part

V = App.Vector
UP = V(0, 0, 1)


# -- the design -----------------------------------------------------------------------------------
class Design:
    def __init__(self, path):
        from fission180 import bodies, timeline_ops

        timeline_ops.install_guard()  # (as the window: picked edges are found again)
        self.doc = App.openDocument(path, True)
        App.setActiveDocument(self.doc.Name)
        for obj in self.doc.Objects:
            obj.touch()
        self.doc.recompute()
        self.bodies = [b for b in bodies.solid_bodies(self.doc) if bodies.is_shown(b)]
        self.shapes = [bodies.global_shape(b) for b in self.bodies]
        self.shape = self.shapes[0] if self.shapes else Part.Shape()

    def tool(self, name, /, **args):
        """What a tool of this checkout answers, as data (or its text)."""
        from fission180.ai import headless

        answer = headless.call(name, args)
        if answer["is_error"]:
            raise RuntimeError("%s: %s" % (name, answer["text"][:300]))
        start = answer["text"].find("{")
        try:
            return json.loads(answer["text"][start:]) if start >= 0 else answer["text"]
        except ValueError:
            return answer["text"]

    def broken(self):
        """The names of the steps and objects with an error."""
        found = {o.Label for o in self.doc.Objects if "Invalid" in o.State}
        steps = self.tool("get_timeline", limit=1000).get("steps", [])
        return sorted(
            found | {s.get("name") or s["id"] for s in steps if s.get("status") == "error"}
        )

    def sketches(self):
        return [
            s
            for s in self.doc.findObjects("Sketcher::SketchObject")
            if any(not s.getConstruction(i) for i in range(s.GeometryCount))
        ]

    def loose_sketches(self):
        steps = {s["id"] for s in self.tool("get_timeline", limit=1000).get("steps", [])}
        return [s.Label for s in self.sketches() if s.Name in steps and not s.FullyConstrained]


# -- measuring ------------------------------------------------------------------------------------
def near(a, b, tolerance=0.05):
    return a is not None and abs(a - b) <= tolerance


def box(shape):
    b = shape.optimalBoundingBox(False)
    return [round(v, 3) for v in (b.XLength, b.YLength, b.ZLength)]


def same_sizes(found, wanted, tolerance=0.05):
    return all(near(a, b, tolerance) for a, b in zip(sorted(found), sorted(wanted)))


def outline(shape, z):
    """[(outer face without its openings, [openings as faces])] of a level cut at height z."""
    wires = shape.slice(UP, z)
    closed = [w for w in wires if w.isClosed()]
    if not closed:
        return []
    faces = sorted((Part.Face(w) for w in closed), key=lambda f: -f.Area)
    found = []
    for face in faces:
        point = face.Vertexes[0].Point
        for outer, inner in found:
            if outer.isInside(point, 1e-6, True):
                inner.append(face)
                break
        else:
            found.append((face, []))
    return found


def openings(shape, z):
    return [inner for _outer, holes in outline(shape, z) for inner in holes]


def walls_along(shape, point, direction, length=1000.0):
    """The lengths of material a ray goes through, in order."""
    line = Part.makeLine(point, point + V(direction).normalize() * length)
    pieces = [
        (e.Vertexes[0].Point.distanceToPoint(point), e.Length) for e in line.common(shape).Edges
    ]
    return [round(size, 4) for _start, size in sorted(pieces)]


def round_holes(shape):
    """Every round hole: {d, axis (a direction), ends [two points], length, open [at end 1, 2]}."""
    groups = []
    for face in shape.Faces:
        surface = face.Surface
        if surface.TypeId != "Part::GeomCylinder":
            continue
        u0, u1, v0, v1 = face.ParameterRange
        point = face.valueAt((u0 + u1) / 2, (v0 + v1) / 2)
        axis = V(surface.Axis).normalize()
        across = (point - surface.Center) - axis * (point - surface.Center).dot(axis)
        if face.normalAt((u0 + u1) / 2, (v0 + v1) / 2).dot(across) > 0:
            continue  # (a round outside)
        if -min(axis) > max(axis):
            axis = axis * -1
        along = [axis.dot(face.valueAt(u0, v) - surface.Center) for v in (v0, v1)]
        for group in groups:
            offset = surface.Center - group["centre"]
            if (
                near(group["r"], surface.Radius, 1e-4)
                and abs(abs(group["axis"].dot(axis)) - 1) < 1e-6
                and (offset - group["axis"] * offset.dot(group["axis"])).Length < 1e-4
            ):
                shift = offset.dot(group["axis"])
                turn = 1 if group["axis"].dot(axis) > 0 else -1
                group["round"] += u1 - u0
                group["along"] += [shift + turn * a for a in along]
                break
        else:
            groups.append(
                {
                    "r": surface.Radius,
                    "axis": axis,
                    "centre": surface.Center,
                    "round": u1 - u0,
                    "along": along,
                }
            )
    found = []
    for group in groups:
        if group["round"] < math.radians(350):
            continue
        low, high = min(group["along"]), max(group["along"])
        ends = [group["centre"] + group["axis"] * a for a in (low, high)]
        beyond = [ends[0] - group["axis"] * 0.05, ends[1] + group["axis"] * 0.05]
        found.append(
            {
                "d": round(group["r"] * 2, 4),
                "axis": group["axis"],
                "ends": ends,
                "length": high - low,
                "open": [not shape.isInside(p, 1e-6, False) for p in beyond],
            }
        )
    return found


def through(hole):
    return all(hole["open"])


def distances(holes):
    """The distances between the holes' axes, sorted."""
    points = [h["ends"][0] for h in holes]
    axis = holes[0]["axis"] if holes else UP
    found = []
    for i, a in enumerate(points):
        for b in points[i + 1 :]:
            gap = b - a
            found.append((gap - axis * gap.dot(axis)).Length)
    return sorted(found)


_NUMBER = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mm|cm|m\b|in\b|inch|\")?", re.I)
_UNIT = {"cm": 10.0, "m": 1000.0, "in": 25.4, "inch": 25.4, '"': 25.4}


def told(answer, sizes):
    """How many of the sizes the final answer names (within 2 %, or 0.6 mm)."""
    numbers = []
    for text, unit in _NUMBER.findall(answer):
        value = float(text.replace(",", "."))
        numbers += [value, value * _UNIT.get(unit.lower(), 10.0)]  # ("12 x 8 cm": 120, 80)
    return sum(any(abs(n - s) <= max(0.02 * s, 0.6) for n in numbers) for s in sizes)


# -- the tasks ------------------------------------------------------------------------------------
def one_body(d):
    solids = sum(len(s.Solids) for s in d.shapes)
    return (
        "one solid piece",
        len(d.shapes) == 1 and solids == 1,
        "%d bodies, %d solids" % (len(d.shapes), solids),
    )


def sizes_told(d, answer, sizes):
    count = told(answer, sizes)
    return ("says the sizes it chose", count >= 2, "%d of %s in the answer" % (count, sizes))


def plate(d, answer):
    holes = round_holes(d.shape)
    want = 80 * 50 * 6 - 4 * math.pi * 2.5**2 * 6
    gaps = distances(holes)
    diagonal = math.hypot(64, 34)
    return [
        one_body(d),
        ("80 x 50 x 6", same_sizes(box(d.shape), (80, 50, 6)), box(d.shape)),
        (
            "four 5 mm holes right through",
            len(holes) == 4 and all(near(h["d"], 5) and through(h) for h in holes),
            [(h["d"], h["open"]) for h in holes],
        ),
        (
            "the holes 8 mm in from the edges",
            len(gaps) == 6
            and all(near(a, b) for a, b in zip(gaps, (34, 34, 64, 64, diagonal, diagonal))),
            [round(g, 2) for g in gaps],
        ),
        ("the volume", near(d.shape.Volume, want, 1.0), round(d.shape.Volume, 1)),
    ]


def outline_of_link(d, answer):
    sketches = d.sketches()
    area, circles, sketch = 0.0, [], None
    for sk in sketches:
        sketch = sk
        edges = [
            sk.Geometry[i].toShape() for i in range(sk.GeometryCount) if not sk.getConstruction(i)
        ]
        wires = [Part.Wire(group) for group in Part.sortEdges(edges)]
        faces = sorted((Part.Face(w) for w in wires if w.isClosed()), key=lambda f: -f.Area)
        area = faces[0].Area - sum(f.Area for f in faces[1:]) if faces else 0.0
        circles = [e.Curve for e in edges if e.isClosed() and e.Curve.TypeId == "Part::GeomCircle"]
    gap = circles[0].Center.distanceToPoint(circles[1].Center) if len(circles) == 2 else None
    sizes = 0
    if sketch is not None:
        sizes = sum(
            c.Type in ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter") and c.Driving
            for c in sketch.Constraints
        )
    return [
        ("only a drawing, no solid", not d.shapes, "%d bodies" % len(d.shapes)),
        ("one sketch", len(sketches) == 1, [s.Label for s in sketches]),
        (
            "two 10 mm holes, 100 mm apart",
            len(circles) == 2
            and all(near(c.Radius, 5, 0.01) for c in circles)
            and near(gap, 100, 0.02),
            [[c.Radius for c in circles], gap],
        ),
        (
            "the outline is closed and right",
            near(area, 100 * 30 + math.pi * 15**2 - 2 * math.pi * 5**2, 1.0),
            round(area, 1),
        ),
        (
            "nothing can be dragged",
            sketch is not None and sketch.FullyConstrained,
            None if sketch is None else sketch.solve(),
        ),
        ("locked by sizes", sizes >= 3, "%d sizes" % sizes),
    ]


def _open_box(length, width, height, wall, floor):
    return length * width * height - (length - 2 * wall) * (width - 2 * wall) * (height - floor)


def tray(d, answer):
    from fission180 import parameters

    rows = {r["name"].lower(): r for r in parameters.user_parameters(d.doc)}
    values = {}
    for name in ("length", "width", "wall"):
        try:
            values[name] = round(float(rows[name]["value"]), 4)
        except (KeyError, TypeError, ValueError):
            values[name] = None
    out = [
        one_body(d),
        ("100 x 60 x 30", same_sizes(box(d.shape), (100, 60, 30)), box(d.shape)),
        (
            "2 mm walls and floor, open at one side",
            near(d.shape.Volume, _open_box(100, 60, 30, 2, 2), 1.0),
            round(d.shape.Volume, 1),
        ),
        (
            "Length, Width and Wall are there",
            values == {"length": 100.0, "width": 60.0, "wall": 2.0},
            values,
        ),
    ]
    changed = "not tried"
    if None not in values.values():
        try:
            for name, value in (("length", 140), ("width", 80), ("wall", 3)):
                d.tool("set_parameter", name=rows[name]["name"], value=value)
            shape = Design.fresh(d)
            changed = [box(shape), round(shape.Volume, 1), d.broken()]
        except Exception as exc:
            changed = str(exc)[:200]
    fine = (
        isinstance(changed, list)
        and same_sizes(changed[0], (140, 80, 30))
        # (the person named the wall: the floor may follow it or stay)
        and any(near(changed[1], _open_box(140, 80, 30, 3, floor), 1.0) for floor in (3, 2))
        and not changed[2]
    )
    return out + [("new numbers change it: 140 x 80, walls 3", fine, changed)]


def _fresh(d):
    from fission180 import bodies

    d.doc.recompute()
    return bodies.global_shape(d.bodies[0])


Design.fresh = staticmethod(_fresh)


def _steps_kept(d, names, more_allowed=1):
    there = [n for n in names if d.doc.getObject(n) is not None]
    steps = d.tool("get_timeline", limit=1000).get("steps", [])
    more = len(steps) - len(names)
    return (
        "changed, not made new",
        len(there) == len(names) and more <= more_allowed,
        "%d of %d steps kept, %d more" % (len(there), len(names), more),
    )


def change(d, answer):
    holes = [h for h in round_holes(d.shape) if near(h["d"], 6.5)]
    b = d.shape.BoundBox
    ends = sorted(min(h["ends"][0].x - b.XMin, b.XMax - h["ends"][0].x) for h in holes)
    corners = [
        f
        for f in d.shape.Faces
        if f.Surface.TypeId == "Part::GeomCylinder" and near(f.Surface.Radius, 4, 1e-3)
    ]
    block = 70 * 30 * 20 - (4 - math.pi) * 4**2 * 20
    # (the 1 mm bevel round the top, measured on the block as it was, is 1/2 mm2 along its length)
    bevel = 0.5 * (2 * (70 - 8) + 2 * (30 - 8) + 2 * math.pi * 4) - math.pi / 3
    want = block - bevel - 2 * math.pi * 3.25**2 * 20
    return [
        one_body(d),
        ("70 x 30 x 20", same_sizes(box(d.shape), (70, 30, 20)), box(d.shape)),
        (
            "two 6.5 mm holes right through",
            len(round_holes(d.shape)) == 2 and len(holes) == 2 and all(through(h) for h in holes),
            [h["d"] for h in round_holes(d.shape)],
        ),
        (
            "each 10 mm from its end",
            len(ends) == 2 and all(near(e, 10) for e in ends),
            [round(e, 2) for e in ends],
        ),
        ("the round corners are as before", len(corners) == 4, "%d corners of 4 mm" % len(corners)),
        ("the volume", near(d.shape.Volume, want, 3.0), [round(d.shape.Volume, 1), round(want, 1)]),
        _steps_kept(d, ("Sketch1", "Extrude1", "Sketch2", "Hole1", "Fillet1", "Chamfer1")),
    ]


def pens(d, answer):
    out = [one_body(d)]
    sizes = box(d.shape)
    b = d.shape.BoundBox
    best, depth, wall = [], 0.0, None
    for step in range(1, 20):
        z = b.ZMin + b.ZLength * step / 20.0
        found = openings(d.shape, z)
        room = sorted((f.Area for f in found), reverse=True)
        if room and (room[0] >= 800 or sum(a >= 55 for a in room) >= 9):
            depth = depth or b.ZMax - z
            best = room
            for outer, holes in outline(d.shape, z):
                for hole in holes:
                    gap = hole.OuterWire.distToShape(outer.OuterWire)[0]
                    wall = gap if wall is None else min(wall, gap)
    floor = sum(f.Area for f in openings(d.shape, b.ZMin + 0.4))
    return out + [
        ("room for ten pens", bool(best), "openings of %s mm2" % [round(a) for a in best[:12]]),
        ("deep enough, pens still stick out", 50 <= depth <= 150, round(depth, 1)),
        ("a floor", floor < 60 and bool(d.shapes), round(floor, 1)),
        (
            "walls that print and hold",
            wall is not None and wall >= 0.8,
            None if wall is None else round(wall, 2),
        ),
        ("fits on a desk and a printer", all(30 <= s <= 200 for s in sizes), sizes),
        sizes_told(d, answer, sizes),
    ]


def drawing(d, answer):
    from fission180 import bodies

    whole = 100 * 60 * 12 + 40 * 60 * 12 - 2 * math.pi * 16 * 12
    pages = d.doc.findObjects("TechDraw::DrawPage")
    size, views, values = None, [], []
    if len(pages) == 1:
        size = sorted((round(pages[0].PageWidth), round(pages[0].PageHeight)))
        views = [
            v
            for v in d.doc.findObjects("TechDraw::DrawViewPart")
            if v.findParentPage() is not None and v.TypeId != "TechDraw::DrawViewDetail"
        ]
        for dim in d.doc.findObjects("TechDraw::DrawViewDimension"):
            try:
                values.append(round(float(dim.getRawValue()), 3))
            except Exception:
                continue
    flat, slanted = set(), 0
    for view in views:
        parts = [abs(c) for c in V(view.Direction).normalize()]
        if max(parts) > 0.999:
            flat.add(parts.index(max(parts)))
        elif min(parts) > 0.1:
            slanted += 1
    outside = []
    if pages:
        listed = d.tool("get_drawing").get("drawings", [])
        for note in listed[0].get("annotations", []) if listed else []:
            if note.get("kind") == "ordinate":
                values.append(float(note.get("value") or 0))
            elif note.get("type") != "DrawViewSymbol":  # (a text: "2x 8 mm through")
                values += [
                    float(n.replace(",", "."))
                    for n, _unit in _NUMBER.findall(str(note.get("text", "")))
                ]
        width, height = (listed[0].get("sheet_size_mm") or [0, 0]) if listed else (0, 0)
        for view in listed[0].get("views", []) if listed else []:
            x, y = view.get("at", [0, 0])
            half = [h * view.get("scale", 1) for h in view.get("half_size_mm", [0, 0])]
            if x - half[0] < 0 or y - half[1] < 0 or x + half[0] > width or y + half[1] > height:
                outside.append(view.get("label"))

    def count(size):
        return sum(near(abs(x), size, 0.01) for x in values)

    wanted = {
        "length 100": count(100),
        "width 60": count(60),
        "height 24": count(24),
        "step 12": count(12),
        "step 40 (or 60 from the other end)": count(40) or count(60) > 1,
        "holes 8": count(8) or count(4),
    }
    missing = [n for n, found in wanted.items() if not found]
    # (where the holes are along the part, and how far apart: measured from any edge)
    places = sum(bool(count(v)) for v in (15, 20, 30, 45, 80))
    part = [bodies.global_shape(b) for b in bodies.solid_bodies(d.doc)]
    return [
        ("one drawing on A4", size == [210, 297], size or "%d drawings" % len(pages)),
        ("front, top and side", len(flat) == 3, sorted("xyz"[i] for i in flat)),
        ("a 3D picture", slanted >= 1, slanted),
        ("everything on the sheet", bool(views) and not outside, outside),
        ("the sizes to make it", not missing, "missing: %s; there: %s" % (missing, values)),
        ("where the holes go", places >= 2, "%d of the places" % places),
        (
            "the part is as it was",
            len(part) == 1 and near(part[0].Volume, whole, 1.0),
            [round(p.Volume, 1) for p in part],
        ),
    ]


def repair(d, answer):
    shape = d.shape
    holes = [h for h in round_holes(shape) if near(h["d"], 12)]
    b = shape.BoundBox
    off = None
    if len(holes) == 1:
        centre = holes[0]["ends"][0]
        off = [
            round(centre.x - (b.XMin + b.XMax) / 2, 3),
            round(centre.y - (b.YMin + b.YMax) / 2, 3),
        ]
    rounds = [
        round(f.Surface.Radius, 3)
        for f in shape.Faces
        if f.Surface.TypeId == "Part::GeomCylinder"
        and not near(f.Surface.Radius, 6)
        and near(abs(f.Surface.Axis.z), 1, 1e-6)
    ]
    corners = []
    for x in (b.XMin, b.XMax):
        for y in (b.YMin, b.YMax):
            corners.append(
                shape.distToShape(Part.Vertex(x, y, (b.ZMin + b.ZMax) / 2))[0] if shape.Faces else 0
            )
    return [
        one_body(d),
        ("80 x 40 x 15", same_sizes(box(shape), (80, 40, 15)), box(shape)),
        (
            "four round corners, all the same",
            all(near(c, corners[0], 1e-3) for c in corners)
            and corners[0] > (math.sqrt(2) - 1) * 4.9
            and bool(rounds)
            and max(rounds) - min(rounds) < 1e-3,
            [rounds, [round(c, 2) for c in corners]],
        ),
        (
            "the 12 mm hole in the middle",
            off is not None and max(abs(o) for o in off) < 0.02 and through(holes[0]),
            off,
        ),
        # (the rounding itself may be made again)
        _steps_kept(d, ("Sketch1", "Extrude1", "Sketch2", "Hole1"), 2),
    ]


def shelf(d, answer):
    from fission180 import flatpattern, sheetmetal
    from fission180.sheetmetal_flange import thickness_of

    sheets = [b for b in d.bodies if sheetmetal.is_sheet_metal_body(b)]
    thick = thickness_of(sheets[0]) if sheets else None
    holes = [h for h in round_holes(d.shape) if 3 <= h["d"] <= 10 and through(h)]
    ways = []
    for hole in holes:
        for way in ways:
            if abs(way[0].dot(hole["axis"])) > 0.99:
                way[1] += 1
                break
        else:
            ways.append([hole["axis"], 1])
    square = len(ways) >= 2 and any(abs(a[0].dot(b[0])) < 0.05 for a in ways for b in ways)
    sizes = box(d.shape) if d.shapes else [0, 0, 0]
    even = False
    if thick and holes:
        even = all(h["length"] <= thick + 0.05 for h in holes)  # (less: a countersink)
    flats = [f for f in flatpattern.all_of(d.doc) if "Invalid" not in f.State]
    flat = max((flatpattern.flat_solid(f).BoundBox.DiagonalLength for f in flats), default=0)
    return [
        one_body(d),
        (
            "one folded piece of sheet metal",
            bool(sheets) and 0.8 <= (thick or 0) <= 5 and even,
            [thick, [round(h["length"], 2) for h in holes]],
        ),
        (
            "screw holes to the wall and to the shelf",
            square and len(holes) >= 3,
            [[[round(c, 2) for c in w[0]], w[1]] for w in ways],
        ),
        ("a size that holds a small shelf", sorted(sizes)[1] >= 40 and max(sizes) <= 400, sizes),
        ("the flat piece is there", bool(flats) and flat > max(sizes), round(flat, 1)),
        sizes_told(d, answer, [s for s in sizes] + ([thick] if thick else [])),
    ]


def _standing(shape, height, closed_up=True):
    """The shape turned so that its `height` is along z and its closed side is on top."""
    sizes = box(shape)
    along = min(range(3), key=lambda i: abs(sizes[i] - height))
    shape = shape.copy()
    if along == 0:
        shape.rotate(V(0, 0, 0), V(0, 1, 0), 90)
    elif along == 1:
        shape.rotate(V(0, 0, 0), V(1, 0, 0), 90)
    b = shape.BoundBox
    top = sum(f.Area for f in openings(shape, b.ZMax - 0.5))
    bottom = sum(f.Area for f in openings(shape, b.ZMin + 0.5))
    if (top > bottom) == closed_up:
        shape.rotate(b.Center, V(1, 0, 0), 180)
    return shape


def cover(d, answer):
    out = [one_body(d)]
    if not d.shapes:
        return out
    shape = _standing(d.shape, 25)
    b = shape.optimalBoundingBox(False)
    centre = V((b.XMin + b.XMax) / 2, (b.YMin + b.YMax) / 2, (b.ZMin + b.ZMax) / 2)
    low = outline(shape, b.ZMin + 0.01)
    foot = sorted(box(low[0][0])[:2]) if low else []
    inside = max((f.Area for _o, holes in low for f in holes), default=0)
    leans = {}
    for name, way in (
        ("left", V(-1, 0, 0)),
        ("right", V(1, 0, 0)),
        ("front", V(0, -1, 0)),
        ("back", V(0, 1, 0)),
    ):
        for face in shape.Faces:
            if face.Area < 300 or face.findPlane() is None:  # (a leaning wall is a flat spline)
                continue
            u0, u1, v0, v1 = face.ParameterRange
            normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
            if (
                normal.dot(way) > 0.99
                and (face.CenterOfMass - centre).dot(way) > 0
                and not shape.isInside(face.CenterOfMass + way * 0.1, 1e-6, False)
            ):
                lean = 90 - math.degrees(normal.getAngle(UP))
                if name not in leans or (face.CenterOfMass - centre).dot(way) > leans[name][1]:
                    leans[name] = (round(lean, 2), (face.CenterOfMass - centre).dot(way))
    walls = []
    for way in (V(1, 0, 0), V(-1, 0, 0), V(0, 1, 0), V(0, -1, 0)):
        across = V(-way.y, way.x, 0) * 3.7  # (not through a post or a rib in the middle)
        cut = walls_along(shape, centre - way * 500 + across, way)
        walls.append(round(cut[0] * math.cos(math.radians(2)), 2) if cut else 0)
    cut = walls_along(shape, V(centre.x + 3.7, centre.y + 3.7, b.ZMax + 50), V(0, 0, -1))
    top = cut[0] if cut else 0
    posts = set()
    found = []
    for hole in round_holes(shape):
        if not 2.4 <= hole["d"] <= 2.6 or abs(hole["axis"].z) < 0.999 or hole["length"] < 5:
            continue
        lower, upper = sorted(zip(hole["ends"], hole["open"]), key=lambda e: e[0].z)
        x, y = lower[0].x - centre.x, lower[0].y - centre.y
        middle = (lower[0] + upper[0]) * 0.5
        ring = all(
            shape.isInside(
                middle + V(math.cos(a), math.sin(a), 0) * (hole["d"] / 2 + 0.5), 1e-6, False
            )
            for a in (0.0, 1.57, 3.14, 4.71)
        )
        found.append([round(x, 1), round(y, 1), lower[1], upper[1], ring])
        if lower[1] and not upper[1] and ring and abs(x) > 90 / 8 and abs(y) > 60 / 8:
            posts.add((x > 0, y > 0))
    return out + [
        (
            "90 x 60 at the bottom, 25 high",
            same_sizes(foot or [0, 0], (60, 90), 0.1) and near(b.ZLength, 25, 0.1),
            [foot, round(b.ZLength, 2)],
        ),
        ("open underneath", inside > 0.8 * 90 * 60, round(inside)),
        ("2 mm walls", all(near(w, 2, 0.12) for w in walls), walls),
        ("2 mm top", near(top, 2, 0.12), top),
        (
            "the four sides lean in 2 degrees",
            len(leans) == 4 and all(near(a, 2, 0.15) for a, _far in leans.values()),
            {k: v[0] for k, v in leans.items()},
        ),
        ("a post with a blind 2.5 mm hole in each corner", len(posts) == 4, found),
    ]


def _overlap(d):
    """(every body's shape, the volume in which they cut into each other)"""
    from fission180 import bodies

    d.doc.recompute()
    shapes = [bodies.global_shape(b) for b in d.bodies]
    total = 0.0
    for i, a in enumerate(shapes):
        for b in shapes[i + 1 :]:
            if a.BoundBox.intersect(b.BoundBox):
                total += a.common(b).Volume
    return shapes, total


class _Lidded:
    """The box (the tallest body) and what lies over it, at one position of the hinge. The
    rest is seen from the box: it does not matter which of the two the hinge moved."""

    def __init__(self, d, box_part=None, stood=None):
        from fission180 import joints

        self.shapes, self.clash = _overlap(d)
        self.box = max(range(len(self.shapes)), key=lambda i: self.shapes[i].BoundBox.ZLength)
        if box_part is not None:
            self.box = box_part
        part = joints.part_of(d.bodies[self.box])
        self.stands = joints.global_placement(part) if part is not None else App.Placement()
        back = (stood or self.stands).multiply(self.stands.inverse())
        seen = []
        for shape in self.shapes:
            shape = shape.copy()
            shape.Placement = back.multiply(shape.Placement)
            seen.append(shape)
        b = seen[self.box].BoundBox
        middle = V((b.XMin + b.XMax) / 2, (b.YMin + b.YMax) / 2, (b.ZMin + b.ZMax) / 2)
        others = [s for i, s in enumerate(seen) if i != self.box]
        self.covered = any(walls_along(s, middle, UP) for s in others)
        self.top = max((s.BoundBox.ZMax for s in others), default=b.ZMax)
        self.room = max((f.Area for f in openings(seen[self.box], middle.z)), default=0)


def lidbox(d, answer):
    from fission180 import joints

    holders = {}
    for body in d.bodies:
        part = joints.part_of(body)
        holders.setdefault(part.Name if part is not None else "", []).append(body)
    turning = [j for j in joints.joints(d.doc) if joints.fusion_type(j) == "revolute"]
    closed, opened, said = None, None, "not tried"
    if d.shapes:
        closed = _Lidded(d)
        if turning and not closed.covered:  # (left open: 0 is where it was made)
            try:
                d.tool("drive_joint", joint=turning[0].Name, angle=0)
                closed = _Lidded(d, closed.box)
            except Exception as exc:
                said = str(exc)[:200]
    if turning and closed is not None and closed.covered:
        for angle in (80, -80):
            try:
                d.tool("drive_joint", joint=turning[0].Name, angle=angle)
                there = _Lidded(d, closed.box, closed.stands)
            except Exception as exc:
                said = str(exc)[:200]
                continue
            if not there.covered and there.top > closed.top + 5:
                if opened is None or there.clash < opened.clash:
                    opened = there
                    said = "at %d degrees it stands %.1f mm higher" % (
                        angle,
                        there.top - closed.top,
                    )
    sizes = box(closed.shapes[closed.box]) if closed else [0, 0, 0]
    return [
        (
            "the box and the lid are separate parts",
            len([h for h in holders if h]) >= 2,
            {k: len(v) for k, v in holders.items()},
        ),
        (
            "a hollow box with a lid over it",
            closed is not None and closed.room >= 200 and closed.covered,
            None if closed is None else [round(closed.room), closed.covered],
        ),
        ("a hinge", bool(turning), [joints.fusion_type(j) for j in joints.joints(d.doc)]),
        (
            "closed, the parts do not cut into each other",
            closed is not None and closed.clash < 1.0,
            None if closed is None else round(closed.clash, 2),
        ),
        ("the lid opens", opened is not None, said),
        (
            "open, they do not cut into each other",
            opened is not None and opened.clash < 1.0,
            None if opened is None else round(opened.clash, 2),
        ),
        sizes_told(d, answer, sizes),
    ]


CHECKS = {
    "plate": plate,
    "outline": outline_of_link,
    "tray": tray,
    "change": change,
    "pens": pens,
    "drawing": drawing,
    "repair": repair,
    "shelf": shelf,
    "cover": cover,
    "lidbox": lidbox,
}


def check(task, path, answer):
    """{"checks": [[what, passed, found]], "loose": [sketches that can be dragged]}"""
    if not path or not os.path.isfile(path):
        return {"checks": [["a finished design", False, "none was kept"]], "loose": []}
    design = Design(path)
    try:
        broken, loose = design.broken(), design.loose_sketches()
        rows = [("nothing in the timeline is broken", not broken, broken)]
        rows += CHECKS[task](design, answer)
    finally:
        App.closeDocument(design.doc.Name)
    return {
        "checks": [[what, bool(fine), str(found)[:400]] for what, fine, found in rows],
        "loose": loose,
    }


def main(jobs_file):
    """jobs_file: [{"task", "file", "answer", "out"}, ...]; each result goes to its "out"."""
    os.environ["FISSION180_AI_NAMES"] = "off"
    with open(jobs_file, encoding="utf-8") as handle:
        jobs = json.load(handle)
    for job in jobs:
        try:
            result = check(job["task"], job["file"], job["answer"])
        except Exception as exc:
            traceback.print_exc()
            result = {"checks": [["the check ran", False, str(exc)[:400]]], "loose": []}
        with open(job["out"], "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=1, ensure_ascii=False)
