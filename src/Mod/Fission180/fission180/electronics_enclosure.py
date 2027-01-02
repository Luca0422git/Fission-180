# SPDX-License-Identifier: LGPL-2.1-or-later
"""A box for the circuit board: a base and a lid whose walls and cut-outs follow the board. No Qt.

    part = make(obj)                 Create Enclosure from Board: a component with the bodies "Base" and "Lid"; one undo step
    update(part) -> words            brings it up to date (it happens by itself, see below); sentences for the person
    enclosures(obj)                  the boxes of an electronics design
    openings(obj)                    [(footprint uid, its name, whether it gets a cut-out by itself)], for the dialog

The box is made of ordinary steps in the timeline: sketches seen from above and extrudes, whose heights are formulas of
user parameters (Case_Wall, Case_Clearance ...): change one in Change Parameters, or edit, add and remove steps as in any design.

    Base   Floor, Walls (up to Case_Split above the board), Lip Recess (the inner half of the wall's top), Standoffs under
           the mounting holes, each with a hole for a self-tapping screw
    Lid    Plate, Walls, Lip (goes into the recess)
    both   a cut-out for each connector that reaches the board's edge, through whichever half it meets

It stands in the board's own coordinates, so it fits where the board's component stands when it is made. When the outline, a
mounting hole or a connector changes, or a parameter, the sketches are drawn again in the same undo step. A cut-out that is
no longer needed is suppressed, not deleted, and comes back with its connector."""

import hashlib
import json
import math
import re
from dataclasses import dataclass, field

import FreeCAD as App

from . import components, electronics, extrude, log, parameters, shape_box, sketch_geometry, warn
from . import electronics_board3d as board3d
from .ecad import outline, units
from .i18n import tjoin, tr

MM = 1e6
CASE = "ElecCase"  # on the box's component: what it was made from and which steps are its own (JSON)
OPTION = "enclosures"  # in Link3D.options: the names of the boxes' components
CONNECTOR = re.compile(r"^(J|P|X|CN|CON|USB|SW|BT)\d", re.IGNORECASE)
REACH = 1.5  # mm: a connector this near to the edge reaches it
NEAR = 5.0  # mm: parts this near to the edge are offered for a cut-out
SMALLEST_MOUNT = 1.5  # mm
NOTCH = 6.0  # mm: the walls pass over notches of the board's edge that are narrower than this
MANY, FINE = 40, 0.05  # an outline of more pieces than this is drawn again, this near (mm)

VALUES = (  # name, comment, default (None: worked out from the board)
    ("Wall", tr("Thickness of the walls"), 2.0),
    ("Clearance", tr("Room between the board and the walls"), 1.0),
    ("Radius", tr("Radius of the outer corners"), 3.0),
    ("Floor", tr("Thickness of the base's floor"), 2.0),
    ("Lid", tr("Thickness of the lid's plate"), 2.0),
    ("Board", tr("Thickness of the circuit board"), None),
    ("Below", tr("Room under the board, the height of the standoffs"), None),
    ("Above", tr("Room over the board"), None),
    ("Split", tr("Height over the board where the lid begins"), None),
    ("Lip", tr("How deep the lid's lip goes into the base"), 1.5),
    ("Gap", tr("Play between the lip and the base"), 0.15),
    ("Opening", tr("Room around a connector in its cut-out"), 0.5),
    ("Standoff", tr("Diameter of the standoffs"), None),
    ("Screw", tr("Diameter of the screw holes in the standoffs"), None),
)


class EnclosureError(electronics.ElectronicsError):
    pass


@dataclass
class Opening:
    uid: str
    name: str
    corners: list  # mm, in the board's coordinates, from above
    low: float = 0.0
    high: float = 0.0


@dataclass
class Plan:
    """What the board asks for, worked out in mm in the coordinates of its component."""

    outer: object = None  # wires
    middle: object = None
    lip: object = None
    inner: object = None
    mounts: list = field(default_factory=list)  # (x, y, diameter)
    openings: list = field(default_factory=list)
    words: list = field(default_factory=list)


# ---------------------------------------------------------------------------------------------- reading the board
def enclosures(obj):
    names = electronics.read(obj).link.options.get(OPTION) or []
    found = [obj.Document.getObject(name) for name in names]
    return [one for one in found if components.is_component(one) and getattr(one, CASE, "") and _load(one)["of"] == obj.Name]


def board_of(part):
    """The electronics design a box is made for; None when that is gone (another one can have its name by now)."""
    obj = part.Document.getObject(_load(part)["of"])
    if obj is None or not electronics.is_design(obj):
        return None
    try:
        return obj if part in enclosures(obj) else None
    except electronics.Unreadable:
        return None


def _ours(doc, data, name):
    """The box's own object of that name: FreeCAD gives the name of a deleted sketch, step or body to the next one that is
    made, and what the person made is not drawn over."""
    one = doc.getObject(name) if name else None
    return one if one is not None and data.get("ids", {}).get(name, one.ID) == one.ID else None


def _edge_wire(design):
    import Part

    loops = [one for one in outline.loops(design.board) if one.closed and one.depth == 0]
    why = outline.problem(design.board)
    if why or not loops:
        raise EnclosureError(why or tr("The board has no outline yet: draw it first."))
    loop = max(loops, key=lambda one: abs(_area(one.ring)))
    return Part.Wire(Part.__sortEdges__(board3d._edges(loop, lambda p: board3d.spot(design, p[0], p[1]))))


def _area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, list(ring[1:]) + [ring[0]])) / 2


def _grown(wire, by, round_corners=False):
    """The wire moved outwards (inwards when negative)."""
    if abs(by) < 1e-9:
        return wire
    wires = []
    for join in (0, 2) if round_corners else (2, 0):  # (0: arcs, 2: sharp corners; some outlines allow only one of them)
        try:
            wires = [one for one in wire.makeOffset2D(by, join).Wires if one.isClosed()]
        except Exception:
            continue
        if wires:
            return max(wires, key=lambda one: one.BoundBox.DiagonalLength)
    raise EnclosureError(tr("Walls {distance} mm from this board's outline could not be worked out.", distance="%g" % abs(by)))


def _face(wire):
    import Part

    return Part.Face(wire)


def _plain(edge):
    """The board's edge as a box follows it: notches narrower than NOTCH are passed over, and a curve drawn as dozens of short
    lines is a few longer ones (within FINE). Never inside the board."""
    import Part

    out, board = edge, _face(edge)
    if len(edge.Edges) > MANY:
        ring = edge.discretize(Deflection=FINE / 5)[:-1]
        points = _thinned([(p.x, p.y) for p in ring], FINE)
        if len(points) > 2:
            made = Part.makePolygon([App.Vector(x, y, 0) for x, y in points + points[:1]])
            out = _grown(made, FINE)
    if len(out.Edges) > 4:
        try:
            closed = _grown(_grown(out, NOTCH / 2), -NOTCH / 2)
            if len(closed.Edges) < len(out.Edges):
                out = closed
        except EnclosureError:
            pass
    if out is not edge and (not out.isValid() or board.cut(_face(out)).Area > 1e-3):
        return edge
    return out


def _thinned(ring, error):
    """The corners of a closed ring that are needed to stay within `error` of it (Douglas and Peucker)."""
    far = max(range(len(ring)), key=lambda n: math.dist(ring[0], ring[n]))

    def halve(chain):
        a, b = chain[0], chain[-1]
        long = math.dist(a, b)
        off = [abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / long if long > 1e-9 else math.dist(a, p) for p in chain[1:-1]]
        if not off or max(off) <= error:
            return [a]
        n = off.index(max(off)) + 1
        return halve(chain[: n + 1]) + halve(chain[n:])

    return halve(ring[: far + 1]) + halve(ring[far:] + ring[:1])


def _inner(edge, clearance, radius):
    """The inside of the walls: `clearance` around the board, its corners rounded as far as the board's own corners leave room."""
    straight = _grown(edge, clearance)
    if radius < 1e-6:
        return straight, radius
    for r in (radius, min(radius, clearance), 0.0):
        if r < 1e-6:
            break
        try:
            made = _grown(_grown(straight, -r), r, True)
            if made.distToShape(edge)[0] >= min(clearance, 0.3) - 1e-6:
                return made, r
        except Exception:
            continue
    return straight, 0.0


def _exit(face, start, way):
    """How far one can go from `start` along `way` (length 1) until one leaves the face for the first time; 0 outside of it."""
    import Part

    long = face.BoundBox.DiagonalLength * 2 + (start - face.BoundBox.Center).Length + 10
    line = Part.makeLine(start, start + way * long)
    for piece in sorted(line.common(face).Edges, key=lambda e: min((v.Point - start).Length for v in e.Vertexes)):
        ends = [(v.Point - start).Length for v in piece.Vertexes]
        return max(ends) if min(ends) < 1e-6 else 0.0
    return 0.0


def _over(face, middle, way):
    """The same for a part whose middle is not on the board: how far the board reaches past it, 0 or less when the board lies
    behind it; None when the board is not that way at all."""
    import Part

    long = face.BoundBox.DiagonalLength * 2 + (middle - face.BoundBox.Center).Length + 10
    line = Part.makeLine(middle - way * long, middle + way * long)
    return max(((v.Point - middle).dot(way) for v in line.common(face).Vertexes), default=None)


def _boxes(obj, design, solids=None):
    """[(footprint, Placement on the board, its shape's box in its own frame)] of the parts with a body. `solids`: {uid: the
    pieces it is made of}, filled."""
    board = board3d.component_in(obj, design)
    if board is None:
        return []
    there, out = board3d.parts_in(board), []
    for fp in design.board.footprints:
        part = there.get(fp.uid)
        step = board3d._shape_step(part) if part is not None else None
        if step is not None and not step.Shape.isNull():
            out.append((fp, board3d.placement_of(design, fp), shape_box.exact(step.Shape)))
            if solids is not None:
                solids[fp.uid] = step.Shape
    return out


def _few(names):
    return tr("{names} and {count} more", names=", ".join(names[:3]), count=len(names) - 3) if len(names) > 3 else ", ".join(names)


def _touches(shape, place, box, x, y, radius):
    """Whether a round standoff at (x, y) meets a part under the board: its box first, then the part itself (a round one leaves
    the corners of its box free)."""
    import Part

    at = place.inverse().multVec(App.Vector(x, y, place.Base.z))
    if math.hypot(max(box.XMin - at.x, 0, at.x - box.XMax), max(box.YMin - at.y, 0, at.y - box.YMax)) > radius - 1e-6:
        return False
    low, high = _heights(place, box)
    post = Part.makeCylinder(radius, max(0.0, -low) + 1, App.Vector(x, y, low - 1))
    moved = shape.copy()
    moved.Placement = place.multiply(moved.Placement)
    return low < 0 and post.common(moved).Volume > 1e-3


def _past(solids, place, middle, way, edge):
    """[(low, high)] of the pieces of a part that stand out past the board's edge, `edge` from its middle: a socket's shell
    may hang lower there than the board's top."""
    out = []
    for one in solids.Solids:
        box = shape_box.exact(one)
        spots = [place.multVec(App.Vector(x, y, z)) for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax) for z in (box.ZMin, box.ZMax)]
        if max((p - middle).dot(way) for p in spots) > edge + 0.01:
            out.append((min(p.z for p in spots), max(p.z for p in spots)))
    return out


def _heights(place, box):
    ends = [place.multVec(App.Vector(box.Center.x, box.Center.y, z)).z for z in (box.ZMin, box.ZMax)]
    return min(ends), max(ends)


class _Edge:
    """The board's outline to measure parts against. What was found is kept: a board of 700 parts takes 14 s, and one moved
    part asks for all of them again."""

    def __init__(self, wire):
        self.face, self.known = _face(wire), {}
        self.sides = []
        for edge in wire.Edges:
            spots = [v.Point for v in edge.Vertexes] if edge.Curve.TypeId == "Part::GeomLine" else edge.discretize(Deflection=0.05)
            self.sides += [(a.x, a.y, b.x - a.x, b.y - a.y) for a, b in zip(spots, spots[1:])]

    def nearly(self, x, y):
        """How far (x, y) is from the outline, within about 0.1 mm."""
        best = math.inf
        for ax, ay, dx, dy in self.sides:
            long = dx * dx + dy * dy
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / long)) if long else 0.0
            best = min(best, math.hypot(ax + t * dx - x, ay + t * dy - y))
        return best


_EDGES = {}  # the outline's points -> _Edge, the last few


def _edge(wire):
    key = tuple(round(c, 6) for e in wire.OrderedEdges for t in (0.0, 0.5) for p in [e.valueAt(e.FirstParameter + t * (e.LastParameter - e.FirstParameter))] for c in (p.x, p.y))
    found = _EDGES.pop(key, None) or _Edge(wire)
    _EDGES[key] = found
    while len(_EDGES) > 4:
        del _EDGES[next(iter(_EDGES))]
    return found


def _at_edge(edge, place, box):
    """_measured, once for each place."""
    key = tuple(round(v, 6) for v in (*place.Base, *place.Rotation.Q, box.XMin, box.XMax, box.YMin, box.YMax))
    if key not in edge.known:
        if len(edge.known) > 20000:
            edge.known.clear()
        middle = place.multVec(App.Vector(box.Center.x, box.Center.y, 0))
        far = edge.nearly(middle.x, middle.y) > math.hypot(box.XLength, box.YLength) / 2 + NEAR + 0.2
        edge.known[key] = None if far else _measured(edge.face, place, box)
    return edge.known[key]


def _measured(face, place, box):
    """(how far the part's side is from the board's edge, the way out, half its depth that way, half its width) for the side
    that is nearest to the edge; the distance is negative when it stands over. None for a part that is far from the edge."""
    import Part

    found = []
    middle = place.multVec(App.Vector(box.Center.x, box.Center.y, 0))
    middle.z = 0
    if face.OuterWire.distToShape(Part.Vertex(middle))[0] > math.hypot(box.XLength, box.YLength) / 2 + NEAR:
        return None
    on = face.isInside(middle, 1e-6, False)
    for x, y in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        way = place.Rotation.multVec(App.Vector(x, y, 0))
        deep, wide = (box.XLength / 2, box.YLength / 2) if x else (box.YLength / 2, box.XLength / 2)
        out = _exit(face, middle, way) if on else _over(face, middle, way)
        if out is not None:
            found.append((out - deep, len(found), way, deep, wide, middle))
    if not found:
        return None
    gap, _n, way, deep, wide, middle = min(found, key=lambda one: one[:2])
    return gap, way, deep, wide, middle


def openings(obj, design=None):
    """[(uid, name, whether it reaches the edge as a connector)] of the parts that could have a cut-out: near the edge."""
    design = design or electronics.read(obj)
    face, out = _edge(_edge_wire(design)), []
    for fp, place, box in _boxes(obj, design):
        near = _at_edge(face, place, box)
        if near is not None and near[0] <= NEAR:
            out.append((fp.uid, fp.reference or fp.name, _wants(fp, near)))
    return sorted(out, key=lambda one: (not one[2], one[1]))


def _wants(fp, near):
    return near is not None and bool(near[0] < -0.2 or (near[0] <= REACH and CONNECTOR.match(fp.reference or "")))


def mounts(design):
    """[(x, y, diameter)] mm: the mounting holes. A footprint that is one hole, or is called so."""
    out = []
    for fp in design.board.footprints:
        holes = [pad for pad in fp.pads if pad.drill > 0]
        if not holes or len({pad.number for pad in fp.pads if pad.number}) > 1:
            continue
        big = max(holes, key=lambda pad: pad.drill)
        if big.drill / MM >= SMALLEST_MOUNT and ("mount" in fp.name.lower() or re.match(r"^(H|MH|MTG)\d", fp.reference or "") or not fp.in_bom) and not re.search("test", fp.name, re.IGNORECASE):
            x, y = outline.place.pad_position(fp, big)
            at = board3d.spot(design, x, y)
            out.append((at.x, at.y, big.drill / MM))
    return out


def _plan(obj, design, value, chosen):
    """`value`: the parameters; `chosen`: {uid: True/False} what the person decided about cut-outs."""
    edge = _edge_wire(design)
    wall, clearance = value["Wall"], value["Clearance"]
    if min(wall, value["Floor"], value["Lid"]) <= 0.05 or clearance < 0:
        raise EnclosureError(tr("The enclosure's walls, floor and lid need a thickness."))
    for name, words, _value in VALUES:
        if not abs(value[name]) <= units.FAR:  # (steps that far away have no shape: a box that is not there)
            raise EnclosureError(tr("{what}: {size} mm is more than an enclosure can have ({most} mm).", what=words, size="%g" % value[name], most=units.FAR))
    plan = Plan()
    asked = max(0.0, value["Radius"] - wall)
    plan.inner, got = _inner(_plain(edge), clearance, asked)
    if got < asked - 1e-6:
        plan.words.append(tr("The corners are rounded less than {radius} mm: the board's own corners need the room.", radius="%g" % value["Radius"]))
    square = value["Radius"] < 1e-6
    rounded = min(value["Radius"], got + wall)  # (as it is, not as it was asked: a cut-out went on through the wall opposite)
    plan.outer = _grown(plan.inner, wall, not square)
    plan.middle = _grown(plan.inner, wall / 2, not square)
    plan.lip = _grown(plan.inner, max(0.05, wall / 2 - value["Gap"]), not square)
    plan.mounts = mounts(design)
    face, outside = _edge(edge), _face(plan.outer)
    gap, top, tall = value["Opening"], board3d.top_of(design), []
    under = []
    there = {}
    boxes = _boxes(obj, design, there)
    for n, (fp, place, box) in enumerate(boxes):
        board3d._tick(0.05 * n / len(boxes), 1)
        low, high = _heights(place, box)
        if high > top + value["Above"] + 1e-6 or low < -value["Below"] - 1e-6:
            tall.append(fp.reference or fp.name)
        if fp.side == "back" and any(_touches(there[fp.uid], place, box, x, y, value["Standoff"] / 2) for x, y, _d in plan.mounts):
            under.append(fp.reference or fp.name)
        near = _at_edge(face, place, box)
        if near is None or not chosen.get(fp.uid, _wants(fp, near)):
            continue
        off, way, deep, wide, middle = near
        past = _past(there[fp.uid], place, middle, way, off + deep)  # (its pins go through the board, not through the wall)
        if fp.side != "back":
            low = min([top] + [one[0] for one in past])
        else:
            high = max([0.0] + [one[1] for one in past])
        side = App.Vector(-way.y, way.x, 0)
        half = wide + gap
        start = min(deep, off + deep) - rounded  # (a rounded corner of the walls reaches in that far)
        far = max([_exit(outside, middle + side * s, way) for s in (-half, 0.0, half)] + [deep]) + 1.0
        corners = [middle + way * a + side * b for a, b in ((start, -half), (far, -half), (far, half), (start, half))]
        plan.openings.append(Opening(fp.uid, fp.reference or fp.name, [(round(p.x, 6), round(p.y, 6)) for p in corners], round(low - gap, 6), round(high + gap, 6)))
    if under:
        plan.words.append(tr("A standoff touches {parts}: make the standoffs thinner, or move the part.", parts=_few(under)))
    if tall:
        plan.words.append(tr("The box is too low for {parts}: raise the room above or below the board.", parts=_few(tall)))
    if not plan.mounts:
        plan.words.append(tr("The board has no mounting holes, so the base has no standoffs."))
    return plan


# ----------------------------------------------------------------------------------------------- the parameters
def _started(obj, design):
    """The values that depend on the board, for a new box."""
    top = board3d.top_of(design)
    face = _edge(_edge_wire(design))
    boxes, found = [], _boxes(obj, design)
    for n, (fp, place, box) in enumerate(found):
        board3d._tick(0.05 * n / len(found), 1)
        boxes.append((fp, *_heights(place, box), _wants(fp, _at_edge(face, place, box))))
    high = max([one[2] for one in boxes if one[0].side != "back"], default=top) - top
    low = -min([one[1] for one in boxes], default=0.0)
    above = math.ceil(2 * (max(high, 3.0) + 1)) / 2
    middles = [(max(low_, top) + high_) / 2 - top for fp, low_, high_, wants in boxes if wants and fp.side != "back"]
    split = min(middles) if middles else above / 2
    holes = [d for _x, _y, d in mounts(design)] or [3.2]
    return {
        "Board": top, "Above": above, "Below": math.ceil(2 * (max(low, 2.0) + 1)) / 2,
        "Split": round(min(max(split, 1.0), above - 1.0), 2),
        "Standoff": round(2 * (max(holes) + 3)) / 2, "Screw": round((min(holes) - 0.2) * 0.83, 1),
    }  # fmt: skip


def _names(prefix):
    return {name: "%s_%s" % (prefix, name) for name, _words, _value in VALUES}


def free_prefix(doc):
    """"Case", or "Case2" ... where there are parameters of that name."""
    taken = {name.lower() for name in parameters.user_names(doc)}
    return next(p for p in ["Case"] + ["Case%d" % n for n in range(2, 9999)] if not any(one.lower() in taken for one in _names(p).values()))


def _read_values(doc, prefix):
    out = {}
    for name, full in _names(prefix).items():
        try:
            out[name] = float(parameters.value_of(doc, full))
        except Exception:
            raise EnclosureError(tr("The enclosure needs the parameter {name}, which is gone: bring it back in Change Parameters.", name=full)) from None
    return out


# --------------------------------------------------------------------------------------------------- the steps
def _curves(shape):
    from .electronics_sketch import _flat_curve

    out = []
    for wire in shape.Wires:
        out += [_flat_curve(edge) for edge in wire.OrderedEdges if edge.Length > 1e-5]
    return out


def _polygon(points):
    import Part

    spots = [App.Vector(x, y, 0) for x, y in points]
    return [Part.LineSegment(a, b) for a, b in zip(spots, spots[1:] + spots[:1])]


def _sketch(body, label):
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Label = label
    plane = next(one for one in body.Origin.OriginFeatures if "XY_Plane" in getattr(one, "Role", one.Name))
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    if App.GuiUp:
        sketch.ViewObject.Visibility = False
    return sketch


def _draw(sketch, curves):
    """The sketch's own curves are these now; each is fixed where it is. -> whether something changed. What the person drew
    besides (and turned into construction) stays."""
    import Sketcher

    old = list(sketch.Geometry)
    if len(old) == len(curves) and all(type(a) is type(b) for a, b in zip(old, curves)):
        changes = {n: b for n, (a, b) in enumerate(zip(old, curves)) if not sketch_geometry.same_curve(a, b, 1e-7)}
        if not changes:
            return False
        sketch_geometry.set_geometry(sketch, changes)
        return True
    if old:
        sketch.deleteAllGeometry()
    ids = sketch.addGeometry(curves, False)
    sketch.addConstraint([Sketcher.Constraint("Block", n) for n in ids])
    return True


def _sum(text, value):
    """"Below + Board - Lip" in mm."""
    return sum((-1 if sign == "-" else 1) * value[name] for sign, name in re.findall(r"([+-]?)\s*([A-Z]\w*)", text))


def _extrude(body, sketch, name, operation, start, distance, value, prefix, targets=None):
    """`start`, `distance`: formulas with the short names of the parameters, or numbers."""
    options = {"operation": operation, "start": "offset", "expressions": {}}
    for key, text in (("start_offset", start), ("distance", distance)):
        if isinstance(text, str):
            options[key] = _sum(text, value)
            options["expressions"][key] = re.sub(r"[A-Z]\w*", lambda got: "%s_%s" % (prefix, got[0]), text)
        else:
            options[key] = text
    if targets:
        options["bodies"] = list(targets)
    return extrude.make(body, sketch, options, name)


# no-tr: begin (names and formulas that are kept in the design)
STEPS = (  # key, body, sketch's label, step's name, operation, loops, start, distance
    ("floor", "base", "Outline", "Floor", "join", ("outer",), "-Below - Floor", "Floor"),
    ("walls", "base", "Walls", "Walls", "join", ("outer", "inner"), "-Below", "Below + Board + Split"),
    ("recess", "base", "Lip Recess", "Lip Recess", "cut", ("middle", "inner"), "Board + Split - Lip", "Lip"),
    ("plate", "lid", "Lid Outline", "Plate", "join", ("outer",), "Board + Above", "Lid"),
    ("lid_walls", "lid", "Lid Walls", "Lid Walls", "join", ("outer", "inner"), "Board + Split", "Above - Split"),
    ("lip", "lid", "Lip", "Lip", "join", ("lip", "inner"), "Board + Split - Lip + Gap", "Lip - Gap"),
)
# no-tr: end


def _load(part):
    return json.loads(getattr(part, CASE))


def _save(part, data):
    text = json.dumps(data, sort_keys=True)
    if getattr(part, CASE, None) != text:
        board3d._text(part, CASE, text)


def progress():
    """The window that says how far a big box is; its Cancel raises board3d.Stopped (the caller's open step has to go then)."""
    return board3d.progress(tr("Making the enclosure..."), tr("The enclosure was stopped. Nothing was changed."))


def make(obj, values=None, chosen=None, label=None):
    """`values`: {"Wall": 2.5, ...} (VALUES), the others are worked out; `chosen`: {footprint uid: True/False}."""
    if App.getActiveTransaction() is not None:
        return _make(obj, values, chosen, label)
    with progress():
        return _make(obj, values, chosen, label)


def _make(obj, values, chosen, label):
    doc = obj.Document
    if board3d.component(obj) is None:
        board3d.update(obj)
    design = electronics.read(obj)
    if board3d.component(obj) is None:
        raise EnclosureError(outline.problem(design.board) or tr("Make the 3D board first: the enclosure is built around it."))
    with electronics.edit(obj, tr("Create Enclosure"), ["design"]) as design:
        start = {name: value for name, _words, value in VALUES if value is not None}
        start.update(_started(obj, design))
        start.update(values or {})
        prefix = free_prefix(doc)
        known = parameters.dimension_entries(doc)
        for name, words, _value in VALUES:
            parameters.add_user(doc, _names(prefix)[name], "mm", "%.6g mm" % start[name], words, favorite=name in ("Wall", "Clearance", "Radius", "Above", "Split"), taken=known)
        board = board3d.component_in(obj, design)
        part = components.new_component(doc, label or "%s Enclosure" % design.name, components.container_of(board))  # no-tr
        part.Placement = board.Placement
        base, lid = components.new_body_in(doc, part, "Base"), components.new_body_in(doc, part, "Lid")
        data = {"of": obj.Name, "prefix": prefix, "base": base.Name, "lid": lid.Name, "steps": {}, "openings": {}, "chosen": dict(chosen or {}), "key": ""}
        board3d._text(part, CASE, json.dumps(data))
        design.link.options[OPTION] = [*(design.link.options.get(OPTION) or []), part.Name]
        _update(obj, design, part)
    watch()
    return part


def _key(plan, value):
    def spots(wire):
        return [[round(c, 5) for p in (e.valueAt(e.FirstParameter), e.valueAt((e.FirstParameter + e.LastParameter) / 2)) for c in (p.x, p.y)] for e in wire.OrderedEdges]

    return hashlib.sha1(json.dumps([
        [spots(one) for one in (plan.outer, plan.middle, plan.lip, plan.inner)], plan.mounts,
        [[o.uid, o.name, o.corners, o.low, o.high] for o in plan.openings], sorted(value.items()),
    ]).encode()).hexdigest()[:16]  # fmt: skip


def _update(obj, design, part):
    """Inside an undo step. -> sentences for the person."""
    with board3d.progress(tr("The enclosure follows..."), tr("Stopped. Nothing was changed."), cancel=electronics.undoes(obj)):
        before = _Before(part)
        try:
            return _work_out(obj, design, part)
        except board3d.Stopped:
            raise  # (offered only where the whole undo step goes)
        except Exception:
            before.back()
            raise


class _Before:
    """A box before it follows. An error in the middle puts it back: the board's own change stays, so the undo step cannot go."""

    def __init__(self, part):
        self.part, doc, data = part, part.Document, _load(part)
        self.text, self.steps = getattr(part, CASE), []
        self.param = _names(data["prefix"])["Board"]
        self.board = parameters.value_of(doc, self.param)
        self.bodies = [(body, list(body.Group), body.Tip) for body in (_ours(doc, data, data[half]) for half in ("base", "lid")) if body is not None]
        self.names = {one.Name for one in doc.Objects}
        for sketch, feature in ([_ours(doc, data, one) for one in pair] for pair in data["steps"].values()):
            drawn = (list(sketch.Geometry), list(sketch.Constraints)) if sketch is not None else None
            values = {name: getattr(feature, name) for name in feature.PropertiesList if feature.getTypeIdOfProperty(name) in _PLAIN} if feature is not None else {}
            self.steps.append((sketch, drawn, feature, values, bool(getattr(feature, "Suppressed", False))))

    def back(self):
        try:
            self._back()
        except Exception as exc:
            warn("enclosure: it could not be put back: %s" % exc)

    def _back(self):
        doc = self.part.Document
        for body, group, tip in self.bodies:
            for one in reversed([one for one in body.Group if one not in group]):
                body.removeObject(one)
            body.Tip = tip
        for name in reversed([one.Name for one in doc.Objects if one.Name not in self.names]):
            if doc.getObject(name) is not None:
                doc.removeObject(name)
        if abs(parameters.value_of(doc, self.param) - self.board) > 1e-9:
            parameters.set_user(doc, self.param, "%.6g mm" % self.board)
        for sketch, drawn, feature, values, off in self.steps:
            if sketch is not None and [one.Content for one in sketch.Geometry] != [one.Content for one in drawn[0]]:
                sketch.Constraints = []
                sketch.Geometry, sketch.Constraints = drawn
            if feature is not None:
                if bool(getattr(feature, "Suppressed", False)) != off:
                    _switch(feature, not off)
                for name, value in values.items():
                    if getattr(feature, name) != value:
                        setattr(feature, name, value)
        if getattr(self.part, CASE) != self.text:
            board3d._text(self.part, CASE, self.text)
        doc.recompute()


_PLAIN = {"App::Property" + one for one in ("String", "Length", "Distance", "Float", "Angle", "Bool", "Enumeration", "Integer")}


def _work_out(obj, design, part):
    doc, data = obj.Document, _load(part)
    prefix = data["prefix"]
    value = _read_values(doc, prefix)
    top = board3d.top_of(design)
    if abs(value["Board"] - top) > 1e-9:
        parameters.set_user(doc, _names(prefix)["Board"], "%.6g mm" % top)
        value["Board"] = top
    plan = _plan(obj, design, value, data.get("chosen") or {})
    key = _key(plan, value)
    if key == data["key"]:
        return plan.words
    base, lid = _ours(doc, data, data["base"]), _ours(doc, data, data["lid"])
    halves = {"base": base, "lid": lid}
    made, touched, seen = data["steps"], [], []

    def step(name, body, sketch_label, step_name, operation, curves, start, distance, targets=None):
        held = made.get(name)
        board3d._tick(0.05 + 0.25 * len(seen) / (len(STEPS) + 1 + len(plan.openings)), 1)
        seen.append(name)
        if held is None:
            sketch = _sketch(body, sketch_label)
            _draw(sketch, curves)
            sketch.recompute()
            feature = _extrude(body, sketch, step_name, operation, start, distance, value, prefix, targets)
            feature.Label = step_name
            made[name] = [sketch.Name, feature.Name]
            touched.extend((sketch, feature))
            return feature
        sketch, feature = (_ours(doc, data, one) for one in held)
        if sketch is not None and _draw(sketch, curves):
            touched.append(sketch)
        return feature

    for name, half, sketch_label, step_name, operation, loops, start, distance in STEPS:
        if halves[half] is None:
            continue
        curves = [curve for loop in loops for curve in _curves(getattr(plan, loop))]
        step(name, halves[half], sketch_label, step_name, operation, curves, start, distance)
    if base is not None:
        _standoffs(plan, value, base, step, made, doc, data)
        for one in plan.openings:
            _open(one, [b for b in (base, lid) if b is not None], step, made, doc, value, prefix)
    wanted = {"opening " + one.uid for one in plan.openings}
    for name in [name for name in made if name.startswith("opening ")]:
        _switch(_ours(doc, data, made[name][1]), name in wanted)
    data["key"] = key
    ids = data.setdefault("ids", {})
    for name in [data["base"], data["lid"]] + [name for pair in made.values() for name in pair]:
        one = doc.getObject(name)
        if one is not None:
            ids.setdefault(name, one.ID)
    _save(part, data)
    steps = [one for body in (base, lid) if body is not None for one in body.Group if one.isDerivedFrom("PartDesign::Feature")]
    for n, one in enumerate(steps):
        board3d._tick(0.3 + 0.7 * n / len(steps), 1)
        doc.recompute([one])
    doc.recompute()
    broken = [one.Label for pair in made.values() for one in [_ours(doc, data, pair[1])] if one is not None and not one.isValid()]
    if broken:
        plan.words.append(tr("These steps of the enclosure could not be worked out: {steps}.", steps=", ".join(broken)))
    return plan.words


def _switch(feature, on):
    """A step that is not needed now is suppressed, with its sketch left alone."""
    if feature is not None and "Suppressed" in feature.PropertiesList and bool(feature.Suppressed) == on:
        from . import timeline_ops

        doc = feature.Document
        with timeline_ops.inside(doc):  # (else it is an undo step of its own, and one undo takes back half)
            (timeline_ops.unsuppress if on else timeline_ops.suppress)(doc, [feature.Name])


def _standoffs(plan, value, base, step, made, doc, data):
    import Part

    if plan.mounts:
        up, curves = App.Vector(0, 0, 1), []
        for x, y, _d in plan.mounts:
            for wide in (value["Standoff"], value["Screw"]):
                curves.append(Part.Circle(App.Vector(x, y, 0), up, wide / 2))
        step("standoffs", base, "Standoffs", "Standoffs", "join", curves, "-Below", "Below")
    if "standoffs" in made:
        _switch(_ours(doc, data, made["standoffs"][1]), bool(plan.mounts))


def _open(one, bodies, step, made, doc, value, prefix):
    name = "opening " + one.uid
    label = "%s Opening" % one.name  # no-tr
    known = name in made
    feature = step(name, bodies[0], label, label, "cut", _polygon(one.corners), one.low, one.high - one.low, bodies)
    if known and feature is not None:
        if feature.Label != label:
            feature.Label = label
        profiles, options = extrude.read(feature)
        if abs(options["start_offset"] - one.low) > 1e-7 or abs(options["distance"] - (one.high - one.low)) > 1e-7:
            options.update(start="offset", start_offset=one.low, distance=one.high - one.low)
            extrude.update(feature, profiles, options)


NO_BOARD = tr("The enclosure's circuit board is no longer in the design.")


def update(part):
    """The box as the board and the parameters are now, one undo step. -> sentences for the person"""
    obj = board_of(part)
    if obj is None:
        return [NO_BOARD]
    with electronics.edit(obj, tr("Update Enclosure"), []) as design:
        return _update(obj, design, part)


def words(part):
    """What there is to say about a box as it is: parts it is too low for, a standoff in a part's way."""
    data = _load(part)
    obj = board_of(part)
    if obj is None:
        return [NO_BOARD]
    return _plan(obj, electronics.read(obj), _read_values(part.Document, data["prefix"]), data.get("chosen") or {}).words


def choose(part, chosen):
    """Which parts have a cut-out: {footprint uid: True/False}. One undo step."""
    obj = board_of(part)
    if obj is None:
        raise EnclosureError(NO_BOARD)
    with electronics.edit(obj, tr("Enclosure Openings"), []) as design:
        data = _load(part)
        data["chosen"] = {**(data.get("chosen") or {}), **chosen}
        _save(part, data)
        return _update(obj, design, part)


# ------------------------------------------------------------------------------------------------- following
SECTIONS = {"board", "board_footprints", "board_graphics"}
_BUSY = []


def _follow_case(obj, design, part):
    """A box that cannot follow stays as it was, and says why; it never refuses the board's own edit."""
    if obj in _BUSY:
        return
    _BUSY.append(obj)
    try:
        words = _update(obj, design, part)
    except board3d.Stopped:
        raise  # (the board's change goes with it: electronics.undoes)
    except (EnclosureError, extrude.ExtrudeError) as exc:
        words = [tr("The enclosure stays as it was: {error}", error=str(exc))]
    except Exception as exc:
        warn("enclosure: %s" % exc)
        words = [tr("The enclosure could not follow the board ({error}).", error=str(exc))]
    finally:
        _BUSY.remove(obj)
    if words != _SAID.get((obj.Document.Name, part.Name)):
        _SAID[obj.Document.Name, part.Name] = words
        if words:
            board3d._say(tjoin(" ", words))


_SAID = {}  # (what was said last is not said again for every move)


def _follow(obj, design, sections):
    if SECTIONS & set(sections):
        for part in enclosures(obj):
            _follow_case(obj, design, part)
    return None


class _Watch:
    """A parameter of a box that is changed: its sketches follow in the same undo step."""

    def slotChangedObject(self, obj, prop):
        try:
            if "_" not in prop or _BUSY:
                return
            doc = obj.Document
            if doc.Transacting or doc.Restoring or obj is not parameters.container(doc):
                return
            for design, _read in electronics.readable(doc):
                for part in enclosures(design):
                    if prop in _names(_load(part)["prefix"]).values():
                        _PENDING.setdefault(doc.Name, set()).add(part.Name)
        except Exception as exc:
            warn("enclosure: %s" % exc)

    def slotBeforeCloseTransaction(self, abort):
        for name in list(_PENDING):
            try:
                doc = App.listDocuments().get(name)
                if doc is None or (not abort and not doc.HasPendingTransaction):
                    continue
                names = _PENDING.pop(name)
                if not abort:
                    with electronics.closing(doc):
                        _take(doc, names)
            except Exception as exc:
                warn("enclosure: %s" % exc)

    def slotRecomputedDocument(self, doc):
        try:
            if doc.Name in _PENDING and not doc.HasPendingTransaction and App.getActiveTransaction() is None and not doc.RedoCount:
                _take(doc, _PENDING.pop(doc.Name))
        except Exception as exc:
            warn("enclosure: %s" % exc)

    def slotDeletedDocument(self, doc):
        try:
            _PENDING.pop(doc.Name, None)
        except Exception:
            pass


_PENDING, _WATCH = {}, []


def _take(doc, names):
    for part in [doc.getObject(name) for name in sorted(names)]:
        obj = board_of(part) if part is not None else None
        if obj is None or electronics.editing(obj):
            continue
        with electronics.edit(obj, tr("Update Enclosure"), []) as design:
            _follow_case(obj, design, part)


def watch():
    if not _WATCH:
        _WATCH.append(_Watch())
        App.addDocumentObserver(_WATCH[0])
        electronics.follow(_follow)
        log("enclosures follow their boards")
