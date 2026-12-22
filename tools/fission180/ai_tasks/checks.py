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


def bounds(shape):
    """The box it really fills. (FreeCAD's BoundBox can be too big round a thread: 17.7 mm for a
    lid 15 mm high, whose opening was then looked for beside it.)"""
    return shape.optimalBoundingBox(False)


def box(shape):
    b = bounds(shape)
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
    b = bounds(d.shape)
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
    b = bounds(d.shape)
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
    b = bounds(shape)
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
    flat = max((bounds(flatpattern.flat_solid(f)).DiagonalLength for f in flats), default=0)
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
    b = bounds(shape)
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
            if bounds(a).intersect(bounds(b)):
                total += a.common(b).Volume
    return shapes, total


class _Lidded:
    """The box (the tallest body) and what lies over it, at one position of the hinge. The
    rest is seen from the box: it does not matter which of the two the hinge moved."""

    def __init__(self, d, box_part=None, stood=None):
        from fission180 import joints

        self.shapes, self.clash = _overlap(d)
        self.box = max(range(len(self.shapes)), key=lambda i: bounds(self.shapes[i]).ZLength)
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
        b = bounds(seen[self.box])
        middle = V((b.XMin + b.XMax) / 2, (b.YMin + b.YMax) / 2, (b.ZMin + b.ZMax) / 2)
        others = [s for i, s in enumerate(seen) if i != self.box]
        self.covered = any(walls_along(s, middle, UP) for s in others)
        self.top = max((bounds(s).ZMax for s in others), default=b.ZMax)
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


def _teeth(shape, centre, radius, angle):
    """Where the material begins along a line up at this radius and angle, and how long it is."""
    b = bounds(shape)
    turn = math.radians(angle)
    start = V(centre.x + radius * math.cos(turn), centre.y + radius * math.sin(turn), b.ZMin - 5)
    line = Part.makeLine(start, start + UP * (b.ZLength + 10))
    pieces = []
    for edge in line.common(shape).Edges:
        zs = [v.Point.z - b.ZMin for v in edge.Vertexes]
        pieces.append((min(zs), max(zs) - min(zs)))
    return sorted(pieces)


def jar(d, answer):
    out = [one_body(d)]
    if not d.shapes:
        return out
    shape = _standing(d.shape, min(box(d.shape)))  # (open side down)
    b = shape.optimalBoundingBox(False)
    centre = V((b.XMin + b.XMax) / 2, (b.YMin + b.YMax) / 2, 0)
    down = walls_along(shape, V(centre.x + 1.3, centre.y + 0.7, b.ZMax + 50), V(0, 0, -1))
    top = down[0] if down else 0
    room = b.ZLength - top
    # M64 x 4: 59.67 to 64 mm; a lid for a printer may have some more room
    ridges = {a: _teeth(shape, centre, 31.0, a) for a in (0, 90)}
    inside = {a: [p for p in found if p[0] + p[1] < room - 0.01] for a, found in ridges.items()}
    pitch, turns = [], None
    for found in inside.values():
        whole = max((size for _z, size in found if size < 3.5), default=0)
        middles = [z + size / 2 for z, size in found if near(size, whole)]  # (no run-out)
        pitch += [b - a for a, b in zip(middles, middles[1:])]
        if turns is None:
            turns = middles
        elif turns and middles:
            turns = (middles[0] - turns[0]) % 4  # (a quarter of a turn: up 1 of 4 mm)
    right = isinstance(turns, float) and near(turns, 1, 0.1)
    deep = _teeth(shape, centre, 31.8, 0)
    # (only up to the roof: the last ridge runs into it, and the roof was counted as thread)
    groove = sum(min(z + size, room) - z for z, size in deep if z < room) < 0.92 * room
    neck = _teeth(shape, centre, 29.5, 0)
    free = neck[0][0] if neck else 0
    level = outline(shape, b.ZMin + b.ZLength / 2)
    radii = []
    if level:
        for point in level[0][0].OuterWire.discretize(1440):
            radii.append(math.hypot(point.x - centre.x, point.y - centre.y))
    middle = (max(radii) + min(radii)) / 2 if radii else 0
    grips = sum(a <= middle < b for a, b in zip(radii, radii[1:] + radii[:1]))
    return out + [
        ("closed at the top, 3 mm thick", len(down) >= 1 and near(top, 3), down),
        ("room for 12 mm of the neck", free >= 11.95, [round(free, 2), round(room, 2)]),
        (
            "a real right-hand M64 x 4 thread",
            len(pitch) >= 1 and all(near(p, 4, 0.05) for p in pitch) and right and groove,
            [[round(p, 3) for p in pitch], turns, groove],
        ),
        (
            "walls of 2.5 mm or more, and not a block",
            bool(radii) and min(radii) - 32 >= 2.45 and max(radii) <= 45,
            [round(min(radii), 2), round(max(radii), 2)] if radii else None,
        ),
        (
            "grooves or ribs all around",
            grips >= 8 and max(radii) - min(radii) >= 0.3,
            "%d around, %.2f mm deep" % (grips, max(radii) - min(radii) if radii else 0),
        ),
    ]


def _middle(shape):
    """The middle of what it weighs (a compound has none of its own)."""
    whole = sum(s.Volume for s in shape.Solids)
    middle = V()
    for solid in shape.Solids:
        middle += solid.CenterOfMass * (solid.Volume / whole)
    return middle


def _parts_of(d):
    from fission180 import joints

    return [joints.part_of(b) for b in d.bodies]


def _seen_from(parts, base):
    """How each part stands, seen from parts[base]."""
    from fission180 import joints

    back = joints.global_placement(parts[base]).inverse()
    return [back.multiply(joints.global_placement(p)) for p in parts]


def _turned(before, after):
    """How far a part turned, in degrees, and how far its origin went."""
    way = after.multiply(before.inverse())
    angle = math.degrees(way.Rotation.Angle) % 360
    return min(angle, 360 - angle), way.Base.Length


def _turning(d):
    from fission180 import joints

    kinds = ("revolute", "cylindrical")
    return [j for j in joints.joints(d.doc) if joints.fusion_type(j) in kinds]


def hinge(d, answer):
    from fission180 import joints

    volumes = sorted(round(s.Volume, 1) for s in d.shapes)
    holes = [h for s in d.shapes for h in round_holes(s) if h["d"] < 5.9]
    as_it_was = (1696.5, 6449.3, 7616.5)  # (both leaves less 42.4 mm3 for the wider holes)
    out = [
        (
            "the leaves and the pin, nothing else",
            len(volumes) == 3 and all(near(a, b, 1.0) for a, b in zip(volumes, as_it_was)),
            volumes,
        ),
        (
            "four 5 mm screw holes right through",
            len(holes) == 4 and all(near(h["d"], 5) and through(h) for h in holes),
            [h["d"] for h in holes],
        ),
    ]
    turning = _turning(d)
    said, ends, stays, clash, limits = "no hinge", None, False, None, None
    if len(volumes) == 3 and turning and None not in _parts_of(d):
        joint = turning[0]
        limits = joints.limits(joint)["angle"]
        low, high = limits["min"], limits["max"]
        if low is None or high is None:
            low, high = 0, 180
        parts = _parts_of(d)
        pin, small, large = sorted(range(3), key=lambda i: d.shapes[i].Volume)
        clash, ends, stays = 0.0, [], True
        first = None
        try:
            for step in range(9):
                d.tool("drive_joint", joint=joint.Name, angle=low + (high - low) * step / 8.0)
                shapes, cut = _overlap(d)
                clash = max(clash, cut)
                seen = _seen_from(parts, large)
                first = first or seen
                # (the pin goes with one leaf: either may be the one that stays)
                loose = [_turned(a, b)[0] > 0.1 for a, b in zip(first, seen)]
                if step and not loose[small]:
                    stays = False
                if step in (0, 8):
                    way = _middle(shapes[small]) - _middle(shapes[pin])
                    other = _middle(shapes[large]) - _middle(shapes[pin])
                    ends.append(round(math.degrees(way.getAngle(other))))
            said = "leaves %s degrees apart at the two ends" % ends
        except Exception as exc:
            said, stays = str(exc)[:200], False
    grounded = [p.Label for p in joints.parts(d.doc) if joints.is_grounded(p)]
    return out + [
        ("a leaf that turns round the pin", bool(turning) and stays, said),
        ("one leaf stays where it is", bool(grounded), grounded),
        (
            "it stops lying flat and closed",
            limits is not None
            and None not in (limits["min"], limits["max"])
            and near(limits["max"] - limits["min"], 180, 1)
            and ends is not None
            and len(ends) == 2
            and max(ends) > 120
            and min(ends) < 60,
            [limits, ends],
        ),
        ("it never cuts into itself", clash is not None and clash < 1.0, clash),
    ]


def inches(d, answer):
    from fission180 import design_units

    inch = 25.4
    out = [one_body(d)]
    if not d.shapes:
        return out
    sizes = [round(s / inch, 4) for s in box(d.shape)]
    shape = d.shape.copy()
    thin = min(range(3), key=lambda i: sizes[i])
    if thin == 0:
        shape.rotate(V(0, 0, 0), V(0, 1, 0), 90)
    elif thin == 1:
        shape.rotate(V(0, 0, 0), V(1, 0, 0), 90)
    if bounds(shape).XLength < bounds(shape).YLength:
        shape.rotate(V(0, 0, 0), UP, 90)
    holes = [h for h in round_holes(shape) if near(h["d"], 17 / 64 * inch, 0.02) and through(h)]
    b = bounds(shape)
    left = sum(h["ends"][0].x for h in holes) / len(holes) if holes else 0
    if left > (b.XMin + b.XMax) / 2:  # (the holes to the left)
        shape.rotate(b.Center, UP, 180)
        b = bounds(shape)
        holes = [h for h in round_holes(shape) if near(h["d"], 17 / 64 * inch, 0.02)]
    z = (b.ZMin + b.ZMax) / 2

    def full(x, y):
        return shape.isInside(V(b.XMin + x * inch, b.YMin + y * inch, z), 1e-6, False)

    # seen from below the plate is its own mirror image: then the cut corner is at the bottom
    corner = {True: [], False: []}
    for up in (True, False):

        def at(x, y, up=up):
            return full(x, y if up else 2.5 - y)

        corner[up] = [
            not at(3.74, 2.26 + 0.01) and at(3.74, 2.24),  # the bevel's middle: x + y = 6
            at(3.97, 1.97) and at(3.47, 2.47),
            not at(3.98, 0.02) and at(3.86, 0.16) and not at(3.87, 0.13),  # the round one
        ]
    fine = [up for up, found in corner.items() if all(found)]
    places = sorted(
        (round((h["ends"][0].x - b.XMin) / inch, 3), round((h["ends"][0].y - b.YMin) / inch, 3))
        for h in holes
    )
    slots = [
        [round(v / inch, 3) for v in (bounds(f).XMin - b.XMin, bounds(f).XMax - b.XMin)]
        + [round(v / inch, 3) for v in (bounds(f).YMin - b.YMin, bounds(f).YMax - b.YMin)]
        + [round(f.Area / inch**2, 4)]
        for f in openings(shape, z)
        if f.Area > 0.1 * inch**2
    ]
    slot_area = (1.25 - 0.3125) * 0.3125 + math.pi * 0.15625**2
    slot = (2.125, 3.375, 1.09375, 1.40625, slot_area)
    area = 10 - 0.125 - 0.25 * (1 - math.pi / 4) - slot_area - 2 * math.pi * (17 / 128) ** 2
    return out + [
        ("4 x 2 1/2 x 3/8 in", same_sizes(sizes, (4, 2.5, 0.375), 0.001), sizes),
        (
            "the two holes in their places",
            places == [(0.5, 0.75), (0.5, 1.75)],
            [places, "%d of 17/64 in" % len(holes)],
        ),
        (
            "the slot in its place",
            len(slots) == 1 and all(near(a, w, 0.002) for a, w in zip(slots[0], slot)),
            slots,
        ),
        ("one corner cut off, the one below it round", bool(fine), corner),
        (
            "the volume",
            near(shape.Volume / inch**3, area * 0.375, 0.002),
            [round(shape.Volume / inch**3, 4), round(area * 0.375, 4)],
        ),
        ("the design counts in inches", design_units.length_unit(d.doc) == "in", None),
    ]


def tinbox(d, answer):
    from fission180 import flatpattern, sheetmetal
    from fission180.sheetmetal_flange import thickness_of

    sheets = [i for i, b in enumerate(d.bodies) if sheetmetal.is_sheet_metal_body(b)]
    parts = {p.Name for p in _parts_of(d) if p is not None}
    thick = [round(thickness_of(d.bodies[i]) or 0, 3) for i in sheets]
    out = [
        (
            "two parts of 1 mm sheet",
            len(d.shapes) == 2 and len(sheets) == 2 and len(parts) == 2 and thick == [1, 1],
            "%d bodies, %d of sheet metal, %d parts, %s mm"
            % (len(d.shapes), len(sheets), len(parts), thick),
        )
    ]
    if len(d.shapes) != 2:
        return out
    low = min((0, 1), key=lambda i: abs(max(box(d.shapes[i])) - 120))
    tin, lid = d.shapes[low], d.shapes[1 - low]
    up = min(range(3), key=lambda i: abs(box(tin)[i] - 40))
    way = V(*[1 if i == up else 0 for i in range(3)])
    a, b = tin.optimalBoundingBox(False), lid.optimalBoundingBox(False)
    if (b.Center - a.Center).dot(way) < 0:
        way = way * -1
    # from the middle of the box out: the lid first meets its top, down the box's floor, and at
    # half its height one wall on each side
    middle = a.Center
    above = [walls_along(s, middle, way) for s in (tin, lid)]
    below = [walls_along(s, middle, way * -1) for s in (tin, lid)]
    walls, room, hang = [], [], []
    high = (V(a.XMax, a.YMax, a.ZMax) if max(way) > 0 else V(a.XMin, a.YMin, a.ZMin)).dot(way)
    lip = middle + way * (high - middle.dot(way) - 5)  # (5 mm under the box's edge)
    for i in range(3):
        if i == up:
            continue
        for turn in (1, -1):
            out_way = V(*[turn if k == i else 0 for k in range(3)])
            walls.append(walls_along(tin, middle, out_way))
            line = Part.makeLine(lip, lip + out_way * 500)
            mine = [e for e in line.common(tin).Edges]
            theirs = [e for e in line.common(lid).Edges]
            if len(mine) == 1 and len(theirs) == 1:
                far = max((v.Point - lip).Length for v in mine[0].Vertexes)
                close = min((v.Point - lip).Length for v in theirs[0].Vertexes)
                room.append(round(close - far, 3))
    size = box(lid)[up]
    lid_top = max(V(*p).dot(way) for p in ((b.XMin, b.YMin, b.ZMin), (b.XMax, b.YMax, b.ZMax)))
    clash = tin.common(lid).Volume
    flats = [f for f in flatpattern.all_of(d.doc) if "Invalid" not in f.State]
    spread = sorted(
        round(max(box(flatpattern.flat_solid(f)))) for f in flats if flatpattern.flat_solid(f)
    )
    return out + [
        ("the box is 120 x 80 x 40", same_sizes(box(tin), (120, 80, 40)), box(tin)),
        (
            "the box is open at the top, with a floor and four sides",
            above[0] == [] and below[0] == [1] and walls == [[1]] * 4,
            [above[0], below[0], walls],
        ),
        (
            "the lid fits round the box, with a little room",
            len(room) == 4 and all(0 < r <= 0.51 for r in room),
            room,
        ),
        (
            "the lid lies on the box, its sides 12 mm down",
            above[1] == [1]
            and below[1] == []
            and 11 <= size <= 13.1
            and 0.99 <= lid_top - high <= 2.1
            and clash < 60,  # (lying flat on the edge, its bends overlap it by 25 mm3)
            [above[1], size, round(lid_top - high, 3), round(clash, 2)],
        ),
        (
            "the flat shape of both",
            len(spread) == 2
            and 190 <= spread[1] <= 200
            and 15 <= spread[0] - max(box(lid)) <= 27,
            spread,
        ),
    ]


def winch(d, answer):
    parts = _parts_of(d)
    names = {p.Name for p in parts if p is not None}
    sizes = [sorted(box(s)) for s in d.shapes]
    out = [
        (
            "six parts",
            len(d.shapes) == 6 and len(names) == 6,
            "%d bodies in %d parts" % (len(d.shapes), len(names)),
        )
    ]
    if len(d.shapes) != 6 or len(names) != 6:
        return out

    def rounds(shape, radius):
        return [
            f.Surface
            for f in shape.Faces
            if f.Surface.TypeId == "Part::GeomCylinder" and near(f.Surface.Radius, radius, 0.01)
        ]

    plates = [i for i, s in enumerate(sizes) if same_sizes(s, (8, 80, 120))]
    drums = [i for i, s in enumerate(d.shapes) if rounds(s, 20) and near(sizes[i][1], 40, 1)]
    shafts = [
        i
        for i, s in enumerate(d.shapes)
        if rounds(s, 5) and near(sizes[i][0], 10) and near(sizes[i][1], 10) and sizes[i][2] > 76
    ]
    out.append(
        (
            "a base plate, a 10 mm shaft and a 40 mm drum",
            len(plates) == 1 and len(drums) == 1 and len(shafts) == 1,
            [sizes, plates, drums, shafts],
        )
    )
    if not (len(plates) == len(drums) == len(shafts) == 1):
        return out
    base, drum, shaft = plates[0], drums[0], shafts[0]
    others = [i for i in range(6) if i not in (base, drum, shaft)]
    axis = V(rounds(d.shapes[shaft], 5)[0].Axis).normalize()
    middle = bounds(d.shapes[shaft]).Center

    def along(i):
        b = bounds(d.shapes[i])
        ends = [V(b.XMin, b.YMin, b.ZMin).dot(axis), V(b.XMax, b.YMax, b.ZMax).dot(axis)]
        return min(ends), max(ends)

    # the uprights are the two that touch the base plate, the crank is the one that is left
    touch = [i for i in others if d.shapes[i].distToShape(d.shapes[base])[0] < 0.01]
    crank = [i for i in others if i not in touch]
    gap, high, held = None, None, False
    if len(touch) == 2 and len(crank) == 1:
        first, second = sorted(touch, key=along)
        gap = round(along(second)[0] - along(first)[1], 3)
        thin = min(range(3), key=lambda i: box(d.shapes[base])[i])
        flat = bounds(d.shapes[base])
        faces = [(flat.XMin, flat.XMax), (flat.YMin, flat.YMax), (flat.ZMin, flat.ZMax)][thin]
        high = round(min(abs(middle[thin] - f) for f in faces), 3)
        reach, outside, wound = along(shaft), along(crank[0]), along(drum)
        held = (
            reach[0] <= along(first)[0] + 0.01
            and reach[1] >= along(second)[1] - 0.01
            and (outside[0] >= along(second)[1] - 0.01 or outside[1] <= along(first)[0] + 0.01)
            and wound[0] >= along(first)[1] - 0.01
            and wound[1] <= along(second)[0] + 0.01
        )
    thick = [round(along(i)[1] - along(i)[0], 2) for i in touch]
    clash = _overlap(d)[1]
    out += [
        (
            "two uprights of 8 mm, 60 mm between them",
            near(gap, 60) and all(near(t, 8) for t in thick),
            [gap, thick],
        ),
        ("the shaft 50 mm above the base plate", near(high, 50), high),
        ("the drum between the uprights, the crank outside", held, None),
    ]
    turning = _turning(d)
    said, turned = "nothing turns", False
    if turning and len(crank) == 1:
        try:
            before = _seen_from(parts, base)
            stood = _middle(d.shapes[crank[0]])
            d.tool("drive_joint", joint=turning[0].Name, angle=90)
            shapes, cut = _overlap(d)
            now = [_turned(a, b)[0] for a, b in zip(before, _seen_from(parts, base))]
            d.tool("drive_joint", joint=turning[0].Name, angle=180)
            clash = max(clash, cut, _overlap(d)[1])
            went = (_middle(shapes[crank[0]]) - stood).Length
            turned = (
                all(near(now[i], 90, 0.5) for i in (shaft, drum, crank[0]))
                and all(now[i] < 0.1 for i in touch)
                and went > 2
            )
            said = {parts[i].Label: round(now[i], 1) for i in range(6)}
        except Exception as exc:
            said = str(exc)[:200]
    pages = d.doc.findObjects("TechDraw::DrawPage")
    size = sorted((round(pages[0].PageWidth), round(pages[0].PageHeight))) if pages else None
    listed, view = [], False
    for sheet in d.tool("get_drawing").get("drawings", []) if pages else []:
        view = view or bool(sheet.get("views"))
        for note in sheet.get("annotations", []):
            if note.get("kind") == "parts_list":
                listed += note.get("rows", [])
    return out + [
        ("the crank turns shaft and drum", turned, said),
        ("nothing cuts into anything", clash < 1.0, round(clash, 2)),
        ("a drawing on A4", size == [210, 297] and view, size),
        (
            "a list of the six parts on it",
            sum(int(r.get("Qty") or 0) for r in listed) == 6,
            [[r.get("Qty"), r.get("PartNumber")] for r in listed],
        ),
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
    "jar": jar,
    "hinge": hinge,
    "inches": inches,
    "tinbox": tinbox,
    "winch": winch,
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
