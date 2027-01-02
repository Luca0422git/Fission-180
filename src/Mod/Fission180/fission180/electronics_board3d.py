# SPDX-License-Identifier: LGPL-2.1-or-later
"""The circuit board in the 3D design (docs/fission180/parity/electronics.md, sections 1 and 6). No Qt.

    report = update(obj)            makes the board's component, or brings it up to date; one undo step
    component(obj)                  the board's component (App::Part), None before the first update
    part_of(obj, footprint uid)     the component of a part
    footprint_at(component)         (electronics design, footprint uid) of a part's component, or None

The board is a component like any other: jointed, moved, inserted, exported. An update never touches its placement
or its joints. In it are the body "Board" (outline, cut-outs and holes at the stack's thickness: its underside is on the
component's XY plane, the board point Link3D.origin on its origin, y up) and one component for each part, so that a part can
be measured, hidden or jointed to. Each body holds one step, its shape; equal parts share one, so 300 parts are a few
seconds the first time, and later only what changed is done.

Once the board is there it follows by itself: every edit of the electronics design that changes it changes the 3D
board in the same undo step (electronics.follow), a moved part in a few milliseconds. Fusion pushes by hand; a push nobody
made is what people trip over most. Designs without a 3D board pay nothing.

A part's 3D model is footprint.models: "fission:..." (ecad.parts.packages3d) or a STEP file (KiCad's
${KICAD9_3DMODEL_DIR} is the folder in the settings, model_folder()). For a file that is not here Fission 180's own shape of
that package stands on the footprint's pads when its name says what it is (ecad.parts.known3d); what is left becomes
a plain body of the outline it is drawn with (ecad.parts.drawn3d), or a box of the courtyard. All are counted in report.words and in the component's property ElecNotes."""

import contextlib
import hashlib
import json
import math
import os
import re
import time

import FreeCAD as App

from . import bodies, components, doc_epoch, electronics, log, timeline_ops, warn
from .ecad import board_ops, model, outline, place, store
from .ecad.parts import drawn3d, known3d
from .i18n import known_text, tfmt, tjoin, tr, trn

MM = 1e6
UID = "ElecPart"  # on a part's component: the footprint's uid
KEY = "ElecKey"  # on the step that holds a part's shape, or the board's: what it was made from
COLORS = "ElecColors"  # on the same step: [["#rrggbb", opacity, how many faces], ...] in the faces' order
WORDS = "ElecWords"  # on the same step: what is missing of the 3D model
PLACED = "ElecPlaced"  # on a part's component: where the last update put it
COPPER = "ElecCopper"  # on the body with the copper: what it was made from
STATE = "ElecState"  # on the board's component: which state of the design it shows (see _sync_parts)
NOTES = "ElecNotes"  # on the board's component: what could not be shown as it is
OWNER = "ElecOwner"  # on the board's component: the electronics design's name
SECTIONS = {"design", "board", "board_footprints", "board_graphics", "board_vias"}  # what the bodies depend on (copper: all)
PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
FOLDER = "ElecModelFolder"

MASKS = {"green": "#1d6b3c", "red": "#9a1f24", "blue": "#1c3f8f", "black": "#1c1c1e", "white": "#e8e8e4", "yellow": "#c9a51c", "purple": "#4b2470"}
BASE, PLATED = "#c4b06a", "#d2a74a"  # the board's own material at its edge; a plated hole
SMALL_VIA = 500_000  # nm: vias with a smaller hole are not cut out of the body (option "vias": all are)


class Report:
    """What an update did. `words`: sentences for the person."""

    def __init__(self):
        self.made = self.moved = self.changed = self.removed = 0
        self.board = False  # its body was made anew
        self.words = []

    def __bool__(self):
        return bool(self.board or self.made or self.moved or self.changed or self.removed)


# ------------------------------------------------------------------------------------------------ finding
def component(obj):
    return component_in(obj, electronics.read(obj))


def component_in(obj, design):
    """The board's component is the one that says so itself: FreeCAD gives the name of a deleted board to the next component
    somebody makes, and that one is not ours to fill or to delete."""
    part = obj.Document.getObject(design.link.component) if design.link.component else None
    return part if components.is_component(part) and getattr(part, OWNER, "") == obj.Name else None


def parts_in(board):
    """{footprint uid: component} of the board's component. (A copy the person made of one is not the footprint's: the
    oldest is.)"""
    out = {}
    for one in board.Group:
        if one.TypeId == "App::Part" and getattr(one, UID, ""):
            out.setdefault(getattr(one, UID), one)
    return out


def part_of(obj, uid):
    board = component(obj)
    return parts_in(board).get(uid) if board is not None else None


def owner_of(board):
    """The electronics design whose board this component is, or None."""
    name = getattr(board, OWNER, "")
    obj = board.Document.getObject(name) if name else None
    if obj is None or not electronics.is_design(obj):
        return None
    try:
        return obj if electronics.read(obj).link.component == board.Name else None
    except electronics.Unreadable:
        return None


def footprint_at(part):
    """(electronics design, footprint uid) of a part's component, None for any other."""
    uid = getattr(part, UID, "")
    if not uid:
        return None
    board = part.getParentGeoFeatureGroup()
    obj = owner_of(board) if board is not None else None
    return (obj, uid) if obj is not None else None


# --------------------------------------------------------------------------------------- where things are
def top_of(design):
    """The height of the board's upper side in mm (its underside is at 0)."""
    return design.board.thickness / MM


def spot(design, x, y, z=0.0):
    """A board point in the component, mm, y up."""
    ox, oy = design.link.origin
    return App.Vector((x - ox) / MM, -(y - oy) / MM, z)


def board_point(design, vector):
    """The other way round: whole nm on the board."""
    ox, oy = design.link.origin
    return round(vector.x * MM + ox), round(-vector.y * MM + oy)


def placement_of(design, fp):
    """Where a footprint's part stands in the board's component. A package is drawn as seen from the front, z off the
    board; one on the back is that turned over about the footprint's x axis, as its pads are (board_ops.turn_over)."""
    turn = App.Rotation(App.Vector(0, 0, 1), fp.angle)
    if fp.side == "back":
        return App.Placement(spot(design, fp.x, fp.y), turn.multiply(App.Rotation(App.Vector(1, 0, 0), 180)))
    return App.Placement(spot(design, fp.x, fp.y, top_of(design)), turn)


def _same_place(a, b):
    return (a.Base - b.Base).Length < 1e-6 and abs(sum(x * y for x, y in zip(a.Rotation.Q, b.Rotation.Q))) > 1 - 1e-12


# ------------------------------------------------------------------------------------------ the board's shape
def _edges(loop, at):
    import Part

    out = []
    for piece in loop.pieces:
        pts = [at(p) for p in piece[1:]]
        if piece[0] == "circle":
            out.append(Part.Circle(pts[0], App.Vector(0, 0, 1), (pts[1] - pts[0]).Length).toShape())
        elif piece[0] == "curve":
            curve = Part.BezierCurve()
            curve.setPoles(pts)
            out.append(curve.toShape())
        elif piece[0] == "arc" and (pts[1] - pts[0]).cross(pts[2] - pts[0]).Length > 1e-9:
            out.append(Part.Arc(*pts).toShape())
        else:
            out.append(Part.makeLine(pts[0], pts[-1]))
    return out


def _drill_wire(design, hole):
    import Part

    middle = spot(design, hole.x, hole.y)
    up = App.Vector(0, 0, 1)
    if hole.width == hole.height:
        return Part.Wire([Part.Circle(middle, up, hole.width / 2 / MM).toShape()])
    wide, high = hole.width / MM, hole.height / MM
    turn = App.Rotation(up, hole.angle + (0 if wide > high else 90))
    r, half = min(wide, high) / 2, abs(wide - high) / 2

    def at(x, y):
        return middle + turn.multVec(App.Vector(x, y, 0))

    return Part.Wire([
        Part.makeLine(at(-half, -r), at(half, -r)), Part.Arc(at(half, -r), at(half + r, 0), at(half, r)).toShape(),
        Part.makeLine(at(half, r), at(-half, r)), Part.Arc(at(-half, r), at(-half - r, 0), at(-half, -r)).toShape(),
    ])  # fmt: skip


def _reach(hole):
    return max(hole.width, hole.height) / 2


def _sort_holes(loops, holes):
    """(holes well inside the board, holes that touch an edge or each other): only the second kind needs a boolean."""
    cell = 4_000_000
    grid = {}
    cutting = set()
    for loop in loops:
        for (ax, ay), (bx, by) in zip(loop.ring, loop.ring[1:]):
            steps = max(1, int(max(abs(bx - ax), abs(by - ay)) / cell) + 1)
            for k in range(steps + 1):
                at = (int((ax + (bx - ax) * k / steps) // cell), int((ay + (by - ay) * k / steps) // cell))
                grid.setdefault(at, set()).add((ax, ay, bx, by))
    placed = {}
    for n, hole in enumerate(holes):
        cx, cy, r = int(hole.x // cell), int(hole.y // cell), _reach(hole)
        wide = int(r // cell) + 1
        for i in range(cx - wide, cx + wide + 1):
            for j in range(cy - wide, cy + wide + 1):
                for edge in grid.get((i, j), ()):
                    if n not in cutting and _off(hole.x, hole.y, *edge) <= r + 1000:
                        cutting.add(n)
                for other in placed.get((i, j), ()):
                    if (holes[other].x - hole.x) ** 2 + (holes[other].y - hole.y) ** 2 <= (_reach(holes[other]) + r + 1000) ** 2:
                        cutting.update((n, other))
        placed.setdefault((cx, cy), []).append(n)
    return [h for n, h in enumerate(holes) if n not in cutting], [holes[n] for n in sorted(cutting)]


def _off(x, y, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    long = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / long)) if long else 0.0
    return ((x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2) ** 0.5


def shows(design, what):
    """3D PCB Settings: what the 3D board has besides its body and parts, any of "print", "vias" and "copper"."""
    design.link.copper = "copper" in what
    for name, on in (("vias", "vias" in what), ("plain", "print" not in what)):
        if on:
            design.link.options[name] = True
        else:
            design.link.options.pop(name, None)


def board_shape(design):
    """(shape, colours, words): the bare board; (None, [], [why]) without a closed outline."""
    import Part

    found = outline.loops(design.board)
    why = outline.problem(design.board)
    whole = [one for one in found if one.closed]
    if why or not whole:
        return None, [], [why]
    high = top_of(design)
    everything = bool(design.link.options.get("vias"))
    holes = [h for h in outline.holes(design.board) if everything or not h.via or h.width >= SMALL_VIA]
    plain, cutting = _sort_holes(whole, holes)
    solids = []
    for n, loop in enumerate(whole):
        if loop.depth % 2:
            continue
        inside = [one for one in whole[n + 1 :] if one.depth == loop.depth + 1 and board_ops.inside(loop.ring, *outline._inner(one))]
        mine = [h for h in plain if board_ops.inside(loop.ring, h.x, h.y) and not any(board_ops.inside(one.ring, h.x, h.y) for one in inside)]
        wires = [Part.Wire(_edges(one, lambda p: spot(design, *p))) for one in [loop] + inside]
        wires += [_drill_wire(design, h) for h in mine]
        face = Part.makeFace(wires, "Part::FaceMakerBullseye")
        solids += face.extrude(App.Vector(0, 0, high)).Solids
    shape = solids[0] if len(solids) == 1 else Part.Compound(solids)
    if cutting:
        tools = []
        for h in cutting:
            rod = Part.Face(_drill_wire(design, h)).extrude(App.Vector(0, 0, high + 2))
            rod.translate(App.Vector(0, 0, -1))
            tools.append(rod)
        shape = shape.cut(tools)
        left = shape.Solids
        shape = left[0] if len(left) == 1 else Part.Compound(left)
    return shape, _board_colors(design, shape, holes), []


def _mask(design, name):
    color = next((one.color for one in design.board.stack if one.name == name and one.color), "")
    if re.fullmatch(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", color):
        return color[:7].lower()
    return MASKS.get(color.lower(), MASKS["green"])


def _board_colors(design, shape, holes):
    high = top_of(design)
    plated = {}
    for h in holes:
        if h.plated:
            at = spot(design, h.x, h.y)
            plated.setdefault((round(at.x), round(at.y)), []).append((at.x, at.y, _reach(h) / MM))
    out = []
    for face in shape.Faces:
        box = face.BoundBox
        if box.ZLength < 1e-6:
            out.append((_mask(design, "F.Mask" if box.ZMin > high / 2 else "B.Mask"), 1.0))
            continue
        x, y = (box.XMin + box.XMax) / 2, (box.YMin + box.YMax) / 2
        ring = any(abs(x - px) <= r + 1e-3 and abs(y - py) <= r + 1e-3
                   for i in (-1, 0, 1) for j in (-1, 0, 1) for px, py, r in plated.get((round(x) + i, round(y) + j), ()))  # fmt: skip
        small = max(box.XLength, box.YLength) < 8
        out.append((PLATED if ring and small else BASE, 1.0))
    return out


# --------------------------------------------------------------------------------------------- the packages
def _solid(one):
    """A record of packages3d as a shape."""
    import Part

    V = App.Vector
    if one.shape == "box":
        w, d, h = one.size
        made = Part.makeBox(w, d, h, V(-w / 2, -d / 2, 0))
        if one.round:
            upright = [e for e in made.Edges if abs(e.tangentAt(e.FirstParameter).z) > 0.99]
            made = made.makeFillet(min(one.round, min(w, d) / 2 - 1e-3), upright)
    elif one.shape == "cylinder":
        axis = {"x": V(1, 0, 0), "y": V(0, 1, 0), "z": V(0, 0, 1)}[one.axis]
        start = V(0, 0, 0) if one.axis == "z" else axis * (-one.height / 2)
        made = Part.makeCylinder(one.radius, one.height, start, axis)
    elif one.shape == "cone":
        made = Part.makeCone(one.radius, one.radius2, one.height)
    elif one.shape == "ball":
        made = Part.makeSphere(one.radius)
    elif one.shape in ("extrude", "revolve"):
        pts = one.points if one.points[0] != one.points[-1] else one.points[:-1]
        put, along, back = {
            "z": (lambda a, b: V(a, b, 0), V(0, 0, one.height), 0.0),
            "y": (lambda a, b: V(a, -one.height / 2, b), V(0, one.height, 0), 0.0),
            "x": (lambda a, b: V(-one.height / 2, a, b), V(one.height, 0, 0), 0.0),
        }["y" if one.shape == "revolve" else one.axis]
        if one.shape == "revolve":
            put = lambda a, b: V(a, 0, b)  # noqa: E731
        corners = [put(*p) for p in pts]
        face = Part.Face(Part.makePolygon(corners + corners[:1]))
        made = face.revolve(V(0, 0, 0), V(0, 0, 1), 360) if one.shape == "revolve" else face.extrude(along)
    else:
        raise ValueError("no shape %s" % one.shape)  # no-tr
    if made.ShapeType != "Solid":
        made = made.Solids[0]
    if made.Volume < 0:
        made.reverse()
    made.Placement = App.Placement(V(*one.at), App.Rotation(V(0, 0, 1), one.turn))
    return made


def model_folder():
    """The folder of KiCad's 3D models, chosen by the person ("" when none is)."""
    return App.ParamGet(PARAMS).GetString(FOLDER, "")


def set_model_folder(path):
    App.ParamGet(PARAMS).SetString(FOLDER, path or "")


def resolve(path, doc=None):
    """A model's file on this computer: ${KICAD9_3DMODEL_DIR} and its older names are model_folder(), ${KIPRJMOD} and a
    path without a folder start at the design's own file; a .wrl's STEP file of the same name. "" when it is not there.
    "design:..." is a shape kept in the design (electronics_library.Kept)."""
    if path.startswith("design:"):
        from . import electronics_library

        return electronics_library.kept(doc, path) or ""
    beside = os.path.dirname(doc.FileName) if doc is not None and doc.FileName else ""
    text = path.replace("\\", "/")

    def variable(found):
        name = found.group(1)
        if name == "KIPRJMOD":
            return beside or "/-"
        value = model_folder() if re.fullmatch(r"KICAD\d*_3DMODEL_DIR|KISYS3DMOD", name) else os.environ.get(name, "")
        return value or "/-"

    text = re.sub(r"\$\{(\w+)\}|\$\((\w+)\)", lambda m: variable(re.match(r"\W*(\w+)", m.group(0))), text)
    if not os.path.isabs(text):
        text = os.path.join(beside or "/-", text)
    stem, ending = os.path.splitext(text)
    if ending.lower() in (".step", ".stp"):
        tries = [text]
    else:
        tries = [stem + one for one in (".step", ".stp", ".STEP", ".stpz")[:3]]
    return next((one for one in tries if os.path.isfile(one)), "")


_FILES = {}  # (file, its stamp) -> (shape, colours): a STEP file is read once


def _file_key(path):
    from . import step_import

    if path.startswith("design:"):  # (another shape has another name)
        return str(path), ""

    return path, step_import.file_stamp(path)


def _read_file(path):
    """(shape, [(colour, opacity)]) of a STEP file; reads it only outside of an undo step (the reader opens a document)."""
    import Part

    from . import step_import

    if path.startswith("design:"):
        return path.read()
    key = _file_key(path)
    if key not in _FILES:
        solids, colors = [], []

        def walk(nodes):
            for node in nodes:
                for shape, found, _surface, _name in node["pieces"]:
                    solids.append(shape)
                    count = len(shape.Faces)
                    found = found if len(found) == count else (found[:1] or [(0.55, 0.55, 0.58)]) * count
                    colors.extend(("#%02x%02x%02x" % tuple(round(255 * c) for c in one[:3]), 1.0) for one in found)
                walk(node["children"])

        tops, _notes = step_import.read(path)
        walk(tops)
        _FILES[key] = (Part.Compound(solids), colors)
    return _FILES[key]


def _files_of(design, doc):
    paths = {m.path for fp in design.board.footprints for m in fp.models if not m.hidden and not m.path.startswith("fission:")}
    return {path: resolve(path, doc) for path in paths}


def read_ahead(obj):
    """Reads the STEP files the board needs and that were not read yet, outside of any undo step."""
    for path in set(_files_of(electronics.read(obj), obj.Document).values()):
        if path:
            try:
                _read_file(path)
            except Exception as exc:
                log("3D board: %s: %s" % (path, exc))


def _moved(shape, one):
    """A model's shape as Model3D says: scaled, turned about x, y, z by the negative angles, then moved."""
    if [round(s, 9) for s in one.scale] != [1, 1, 1]:
        grow = App.Matrix()
        grow.scale(*one.scale)
        shape = shape.transformGeometry(grow)
    rx, ry, rz = one.rotate
    turn = App.Rotation(App.Vector(0, 0, 1), -rz).multiply(App.Rotation(App.Vector(0, 1, 0), -ry)).multiply(App.Rotation(App.Vector(1, 0, 0), -rx))
    shape = shape.copy()
    shape.Placement = App.Placement(App.Vector(*one.offset), turn).multiply(shape.Placement)
    return shape


def courtyard(fp):
    """(x1, y1, x2, y2) mm, y up, of the room a footprint takes, as seen from the front."""
    layer = "B.CrtYd" if fp.side == "back" else "F.CrtYd"
    boxes = [board_ops.graphic_box(one, texts=False) for one in fp.graphics if one.layer == layer]
    if not boxes:
        flat = fp.copy()
        flat.x = flat.y = flat.angle = 0
        boxes = [board_ops.pad_box(flat, pad) for pad in flat.pads]
    box = board_ops.join_boxes([one for one in boxes if one])
    if box is None:
        return None
    x1, y1, x2, y2 = (v / MM for v in box)
    return (x1, y1, x2, y2) if fp.side == "back" else (x1, -y2, x2, -y1)  # (the back's is mirrored already)


def wanted(fp):
    """Whether the footprint is a thing with a body: not a bare hole, a mark or a logo."""
    return bool(fp.fitted and (any(not m.hidden for m in fp.models) or fp.path or (fp.in_bom and not fp.board_only and fp.pads)))


OURS, DRAWN, BOXED = "ours", "drawn", "box"  # WORDS of a part whose own 3D model is not here (else a sentence)


def _models(fp, files):
    """(the models to show, OURS when they stand in for ones that are not here)."""
    if not any(not m.hidden and (m.path.startswith("fission:") or files.get(m.path)) for m in fp.models):
        own = known3d.model(fp)
        if own is not None:
            return [own], OURS
    return fp.models, ""


def package_key(fp, files):
    """What tells one package's shape from another: its models (a file with its stamp), or the box that stands for them."""
    parts = []
    models, stands_in = _models(fp, files)
    for one in models:
        if one.hidden:
            continue
        path = one.path
        if not path.startswith("fission:"):
            path = files.get(path, "")
            path = "|".join(_file_key(path)) if path else ""
        if path:
            parts.append([path + stands_in] + [round(float(v), 6) for v in list(one.offset) + list(one.scale) + list(one.rotate)] + [one.opacity])
    if not parts:
        drawn = None if known3d.bare(fp.name) else drawn3d.solids(fp)
        parts = ["drawn", repr(drawn)] if drawn else ["box", drawn3d.kind(fp.name, fp.reference)[1]] + [round(v, 3) for v in courtyard(fp) or ()]
    return hashlib.sha1(json.dumps(parts).encode()).hexdigest()[:16]


def package_shape(fp, files):
    """(shape, colours, words: OURS, DRAWN, BOXED or a sentence)."""
    import Part

    from .ecad.parts import packages3d

    solids, colors, words = [], [], []
    models, stands_in = _models(fp, files)
    for one in models:
        if one.hidden:
            continue
        try:
            if one.path.startswith("fission:"):
                for record in packages3d.solids(one.path):
                    made = _solid(record)
                    solids.append(_moved(made, one))
                    colors += [(record.color, record.opacity * one.opacity)] * len(made.Faces)
            elif files.get(one.path):
                shape, found = _read_file(files[one.path])
                solids += _moved(shape, one).Solids
                colors += [(color, one.opacity) for color, _o in found]
            else:
                words.append(BOXED)
        except Exception as exc:
            words.append(tr("its 3D model could not be made ({error})", error=str(exc)))
    if not solids:
        if known3d.bare(fp.name):
            return None, [], ""  # (a test point, a hole: there is nothing on the board)
        try:
            for record in drawn3d.solids(fp) or ():
                made = _solid(record)
                solids.append(made)
                colors += [(record.color, record.opacity)] * len(made.Faces)
        except Exception as exc:  # (an outline that crosses itself)
            log("no body from the drawing of %s: %s" % (fp.name, exc))
            solids, colors = [], []
        if solids:
            return Part.Compound(solids), colors, tjoin("; ", [one for one in words if one != BOXED] + [tr("a plain body shows it")]) if set(words) - {BOXED} else DRAWN
        box = courtyard(fp)
        if box is None:
            return None, [], tjoin("; ", [one for one in words if one != BOXED])
        x1, y1, x2, y2 = box
        high = max(0.5, min(3.0, 0.4 * min(x2 - x1, y2 - y1)))
        solids = [Part.makeBox(max(x2 - x1, 0.1), max(y2 - y1, 0.1), high, App.Vector(x1, y1, 0))]
        colors = [(drawn3d.kind(fp.name, fp.reference)[1], 1.0)] * 6
        return Part.Compound(solids), colors, tjoin("; ", [one for one in words if one != BOXED] + [tr("a plain box shows its room")]) if set(words) - {BOXED} else BOXED
    return Part.Compound(solids), colors, stands_in or tjoin("; ", [tr("one of its 3D models is not on this computer") if one == BOXED else one for one in words])


# ----------------------------------------------------------------------------------------------- the document
def _text(obj, name, value):
    value = store.whole(value)
    if name not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", name, "Fission180", "", 4 | 8)
    if getattr(obj, name) != value:
        setattr(obj, name, value)


def _runs(colors):
    out = []
    for color, opacity in colors:
        if out and out[-1][:2] == [color, opacity]:
            out[-1][2] += 1
        else:
            out.append([color, opacity, 1])
    return json.dumps(out, separators=(",", ":"))


def _put_shape(step, key, shape, colors, words=""):
    step.Shape = shape
    _text(step, KEY, key)
    _text(step, COLORS, _runs(colors))
    _text(step, WORDS, words)


def _body(doc, label):
    """A body with one step that holds a shape as it is given: (body, step)."""
    body = doc.addObject("PartDesign::Body", "Body")
    body.Label = store.whole(label)
    step = doc.addObject("PartDesign::Feature", "ElecShape")
    bodies.hide_from_timeline(step)
    body.Group = [step]
    body.Tip = step
    return body, step


def _show_shape(body, step):
    """The body has its one step's shape, without working out the whole design for it (350 parts: 5 s less)."""
    body.Shape = step.Shape
    for one in (step, body):
        one.purgeTouched()


def _worked_out(body, step, fresh):
    if len(body.Group) == 1:
        _show_shape(body, step)
    else:  # (the person worked on it: its own steps follow)
        fresh += [one for one in body.Group if one.isDerivedFrom("PartDesign::Feature")] + [body]


def _shape_step(part):
    """The step of a part's (or the board's) body that holds the shape."""
    for body in [part] if part.TypeId == "PartDesign::Body" else [one for one in part.Group if one.TypeId == "PartDesign::Body"]:
        for step in body.Group:
            if getattr(step, KEY, ""):
                return step
    return None


def _new_component(doc, label):
    part = doc.addObject("App::Part", "Component")
    part.Label = store.whole(label)
    components.mark(part)
    if App.GuiUp:
        try:
            part.Origin.ViewObject.Visibility = False
        except Exception:
            pass
    return part


def _call(part, name, design, wants):
    """A part's component is called as the part. Where another thing of the document has that name (a second circuit's U1), the
    design's name tells them apart: FreeCAD's own way is "U001". `wants`: {component: its part's name} of this board."""
    if part.Label == name:
        return
    label, number = name, 1
    while True:
        holders = [one for one in part.Document.getObjectsByLabel(label) if one.Name != part.Name]
        for one in [one for one in holders if one.Name in wants and wants[one.Name] != label]:  # (R1 and R2 change names: its turn comes)
            one.Label = one.Name
            holders.remove(one)
        if not holders:
            break
        if number == 1 and label == name and design.name and not any(one.Name in wants for one in holders):
            label = name = "%s (%s)" % (name, design.name)
            continue
        number += 1
        label = "%s %d" % (name, number)
    if part.Label != label:
        part.Label = label


def _place(part, placement):
    if PLACED not in part.PropertiesList:
        part.addProperty("App::PropertyPlacement", PLACED, "Fission180", "", 4 | 8)
    if not _same_place(getattr(part, PLACED), placement):
        setattr(part, PLACED, placement)
    if not _same_place(part.Placement, placement):
        part.Placement = placement
        return True
    return False


_BUSY = []
_PROGRESS = []  # the window that shows how far an update is
AFTER_MS = 2000  # how long the work may take before it shows


class Stopped(electronics.ElectronicsError):
    """The person pressed Cancel: nothing was changed."""


@contextlib.contextmanager
def progress(text, stopped=tr("Stopped. Nothing was changed."), cancel=True):
    """Work that calls _tick: when it takes longer than two seconds a window says how far it is; its Cancel raises Stopped from
    _tick. Inside another one it is a part of that. `cancel` False: there is no way back from here, so no button."""
    if not App.GuiUp or _PROGRESS:
        yield
        return
    import FreeCADGui as Gui

    from .progress_window import ProgressWindow

    views = Gui.getMainWindow().centralWidget()
    drawn = views is not None and views.updatesEnabled()
    window = ProgressWindow(text, cancel=tr("Cancel") if cancel else None, after_ms=AFTER_MS, width=360)
    window.next_look, window.stopped = 0, stopped
    _PROGRESS.append(window)
    try:
        if drawn:
            views.setUpdatesEnabled(False)  # (the 3D view was drawn again for each look at the window)
        with doc_epoch.hold():
            yield
    finally:
        if drawn:
            views.setUpdatesEnabled(True)
        _PROGRESS.remove(window)
        window.close()


def _tick(done, count):
    for window in _PROGRESS:
        if time.monotonic() < window.next_look:
            return  # (drawing the window for each part costs more than the part)
        window.next_look = time.monotonic() + 0.5
        window.set(done / max(count, 1))
        window.pump()
        if window.cancelled():
            raise Stopped(window.stopped)


def update(obj):
    """Makes the board's component, or brings everything in it up to date. One undo step; none when nothing changed. When it
    takes longer than two seconds a window says how far it is; its Cancel raises Stopped."""
    with progress(tr("Making the 3D board..."), tr("The 3D board was stopped. Nothing was changed.")):
        return _update_all(obj)


def _update_all(obj):
    read_ahead(obj)
    for key in [key for key in _SEEN if key[0] == obj.Document.Name]:
        del _SEEN[key]  # (everything is looked at: a model's file may have changed)
    report = Report()
    with electronics.edit(obj, "3D PCB", ["design"]) as design:
        _BUSY.append(obj)
        try:
            _take(obj, design, report)
            _sync(obj, design, report)
        finally:
            _BUSY.remove(obj)
    paint(obj.Document)
    for one in report.words:
        log("3D board: %s" % one)
    return report


def board_component(obj, design):
    doc = obj.Document
    board = component_in(obj, design)
    if board is not None:
        return board
    if not design.link.component or design.link.origin == [0, 0]:
        box = board_ops.join_boxes(outline.box(one) for one in outline.loops(design.board)) or board_ops.bounds(design)
        if box is not None:
            design.link.origin = [int(box[0]), int(box[3])]  # (the outline's lower left corner)
    board = components.new_component(doc, "%s PCB" % design.name)
    _text(board, OWNER, obj.Name)
    design.link.component = board.Name
    return board


def _sync(obj, design, report):
    """The component as the design is now, inside the open undo step."""
    doc = obj.Document
    board = board_component(obj, design)
    before = list(board.Group)
    group, fresh = list(before), []
    files = _files_of(design, doc)
    _sync_board(doc, board, design, group, fresh, report)
    _sync_parts(doc, board, design, files, group, fresh, report)
    _sync_copper(doc, design, group, fresh, report)
    if group != before:
        board.Group = group
    notes = json.dumps(report.words)
    _TOLD[store.whole(notes)] = list(report.words)
    while len(_TOLD) > 12:
        _TOLD.pop(next(iter(_TOLD)))
    _text(board, NOTES, notes)
    if fresh:
        doc.recompute(fresh)
    if report.made or not before:
        _settled(board)
    return board


def _settled(board):
    """Components and origins hold nothing to work out, but new ones wait for a recompute ("touched"): the next Undo
    then builds the whole design again, a design saved like that is worked out again when it is opened, and one that it is linked
    into works it out in the open design, which then counts as changed."""
    parts = [board] + [one for one in board.Group if one.TypeId == "App::Part"]
    for part in parts + [one for part in parts for one in part.Group if one.TypeId == "PartDesign::Body"]:
        for one in [part] + ([part.Origin] + list(part.Origin.OutListRecursive) if part.Origin is not None else []):
            if not {"Invalid", "Error"} & set(one.State):
                one.purgeTouched()


def _sync_board(doc, board, design, group, fresh, report):
    whole = outline.loops(design.board)
    key = hashlib.sha1(json.dumps([
        [[one.pieces, one.closed] for one in whole],
        [[h.x, h.y, h.width, h.height, h.angle, h.plated, h.via] for h in outline.holes(design.board)],
        design.board.thickness, _mask(design, "F.Mask"), _mask(design, "B.Mask"), design.link.origin, bool(design.link.options.get("vias")),
    ]).encode()).hexdigest()[:16]  # fmt: skip
    body = next((one for one in group if one.TypeId == "PartDesign::Body" and COPPER not in one.PropertiesList and _shape_step(one) is not None), None)
    step = _shape_step(body) if body is not None else None
    if step is not None and getattr(step, KEY) == key:
        return
    try:
        shape, colors, words = board_shape(design)
    except Exception as exc:
        shape, colors, words = None, [], [tr("The board's body could not be made: {error}", error=str(exc))]
    if shape is None:
        report.words += [tjoin(" ", [w, tr("The 3D board stays as it was.")]) if step is not None else w for w in words]
        return
    report.board = True
    if step is None:
        body, step = _body(doc, "Board")
        group.append(body)
    _put_shape(step, key, shape, colors)
    _worked_out(body, step, fresh)


def copper_shape(design):
    """The copper of both sides as thin solids: traces, pads and filled pours in one, the holes left out."""
    import Part

    from .ecad import items, poly

    drilled = poly.union([poly.grown_chain(one.shape) for one in items.holes(design.board)])
    high, solids = top_of(design), []
    everything = items.everything(design.board)
    for layer, bottom, up in (("F.Cu", high, 1), ("B.Cu", 0.0, -1)):
        thick = next((one.thickness for one in design.board.stack if one.name == layer and one.thickness), 35_000) / MM
        chains = [poly.grown_chain(one.shape) for one in everything if one.layer == layer]
        for polygon in poly.difference(poly.union(chains), drilled) if chains else ():
            wires = [Part.makePolygon([spot(design, *p, bottom) for p in list(ring) + [ring[0]]]) for ring in polygon]
            solids += Part.makeFace(wires, "Part::FaceMakerBullseye").extrude(App.Vector(0, 0, up * thick)).Solids
    return Part.Compound(solids) if solids else None


def _sync_copper(doc, design, group, fresh, report):
    """The body "Copper", for those who asked for it (3D PCB Settings)."""
    body = next((one for one in group if one.TypeId == "PartDesign::Body" and COPPER in one.PropertiesList), None)
    if not design.link.copper:
        if body is not None:
            group.remove(body)
            step = _shape_step(body)
            doc.removeObject(body.Name)
            if step is not None:
                doc.removeObject(step.Name)
        return
    board = design.board
    key = hashlib.sha1(json.dumps([[one.to_dict() for one in those] for those in (board.footprints, board.tracks, board.vias, board.zones, board.graphics)]
                                  + [board.thickness, design.link.origin]).encode()).hexdigest()[:16]  # fmt: skip
    if body is not None and getattr(body, COPPER) == key:
        return
    shape = copper_shape(design)
    if shape is None:
        return
    if body is None:
        body, step = _body(doc, "Copper")
        group.append(body)
    _text(body, COPPER, key)
    _put_shape(_shape_step(body) or step, key, shape, [("#c98a4b", 1.0)] * len(shape.Faces))
    fresh += list(body.Group) + [body]


_SEEN = {}  # (document, STATE's text) -> {uid: what a footprint's part was made from}: the last few updates


def _signature(fp):
    """All of a footprint that its part in 3D depends on."""
    return (fp.x, fp.y, fp.angle, fp.side, fp.reference, fp.name, fp.fitted, fp.path, fp.in_bom, fp.board_only, bool(fp.pads),
            tuple((m.path, tuple(m.offset), tuple(m.scale), tuple(m.rotate), m.hidden, m.opacity) for m in fp.models))  # fmt: skip


def _sync_parts(doc, board, design, files, group, fresh, report):
    """All parts, or only those that changed since the last update when that is known (STATE follows an Undo)."""
    now = {fp.uid: _signature(fp) for fp in design.board.footprints}
    common = [files, design.link.origin, design.board.thickness]
    state = hashlib.sha1(json.dumps([common, sorted(now.items())]).encode()).hexdigest()[:16]
    before = getattr(board, STATE, "")
    seen = _SEEN.get((doc.Name, before)) if before else None
    if seen is not None and state == before:
        report.words += _said(seen[2])
        return
    changed = None
    if seen is not None and seen[1] == common:
        changed = {uid for uid in set(now) | set(seen[0]) if now.get(uid) != seen[0].get(uid)}
    words = dict(seen[2]) if changed is not None else {}
    for uid in changed or ():
        words.pop(uid, None)
    watch_off = contextlib.nullcontext() if changed is not None else timeline_ops.adding(doc)
    with watch_off:
        _sync_these(doc, board, design, files, group, fresh, report, changed, words)
    report.words += _said(words)
    _text(board, STATE, state)
    _SEEN[doc.Name, state] = (now, common, words)
    while len(_SEEN) > 12:
        _SEEN.pop(next(iter(_SEEN)))


def _names(names):
    return tr("{names} and {count} more", names=", ".join(names[:8]), count=len(names) - 8) if len(names) > 8 else ", ".join(names)


def _said(words):
    """The sentences for {uid: (the part's name, what is to say about it)}."""
    groups = {}
    for name, text in words.values():
        groups.setdefault(text, []).append(name)
    ours, drawn, boxes = (groups.pop(one, []) for one in (OURS, DRAWN, BOXED))
    out = []
    if ours or drawn or boxes:
        many = len(ours) + len(drawn) + len(boxes)
        stands = [trn("{n} shows Fission 180's own shape", "{n} show Fission 180's own shape", len(ours))] if ours else []
        stands += [trn("{n} shows a plain body of the size it is drawn", "{n} show a plain body of the size it is drawn", len(drawn))] if drawn else []
        stands += [trn("{n} is a plain box ({names})", "{n} are plain boxes ({names})", len(boxes), names=_names(boxes))] if boxes else []
        # ("...: 2 show Fission 180's own shape, 1 is a plain box (U3).")
        out.append(trn("The 3D models of {n} part are not on this computer: {what}.", "The 3D models of {n} parts are not on this computer: {what}.", many, what=tjoin(", ", stands)))
    return out + [tfmt("{names}: {text}.", names=_names(names), text=known_text(text)) for text, names in groups.items()]


def _sync_these(doc, board, design, files, group, fresh, report, changed, said):
    """`changed`: the uids to look at, None for all. `said`: {uid: (name, words)}, filled."""
    there = parts_in(board)
    shapes = {}  # package key -> (shape, colours as text, words), taken from a part that has it
    asked = set(there) if changed is None or changed - set(there) else changed  # (a new part: from any part there)
    for part in (there[uid] for uid in asked if uid in there):
        step = _shape_step(part)
        if step is not None and getattr(step, KEY) not in shapes and not step.Shape.isNull():
            shapes[getattr(step, KEY)] = (step.Shape, json.loads(getattr(step, COLORS)), getattr(step, WORDS, ""))
    names = {fp.uid: store.whole(fp.reference or fp.name or "Part") for fp in design.board.footprints}
    wants = {part.Name: names.get(uid, "") for uid, part in there.items()}
    keep = set()
    for at, fp in enumerate(design.board.footprints):
        if changed is None:
            _tick(at, len(design.board.footprints))
        if changed is not None and fp.uid not in changed:
            keep.add(fp.uid)
            continue
        if not wanted(fp):
            continue
        name = names[fp.uid]
        key = package_key(fp, files)
        if key not in shapes:
            shape, colors, words = package_shape(fp, files)
            shapes[key] = (shape, [[c, o, 1] for c, o in colors], words)
        shape, colors, words = shapes[key]
        if words:
            said[fp.uid] = (name, words)
        if shape is None:
            continue
        colors = [(c, o) for c, o, count in colors for _ in range(count)]
        keep.add(fp.uid)
        part = there.get(fp.uid)
        step = _shape_step(part) if part is not None else None
        if part is None or step is None:
            if part is not None:  # (somebody emptied it)
                group.remove(part)
                components.remove(doc, part, _top=False)
            part = _new_component(doc, "Component")
            _call(part, name, design, wants)
            bodies.hide_from_timeline(part)
            _text(part, UID, fp.uid)
            body, step = _body(doc, fp.name or "Body1")
            _put_shape(step, key, shape, colors, words)
            _show_shape(body, step)
            part.Group = [body]
            _place(part, placement_of(design, fp))
            part.purgeTouched()
            group.append(part)
            report.made += 1
            continue
        _call(part, name, design, wants)
        if getattr(step, KEY) != key:
            _put_shape(step, key, shape, colors, words)
            body = step.getParentGeoFeatureGroup()
            _worked_out(body, step, fresh)
            report.changed += 1
        if _place(part, placement_of(design, fp)):
            report.moved += 1
            if all(one is board for one in part.InList):  # (nothing else follows it: nothing to work out)
                part.purgeTouched()
    for uid, part in there.items():
        if uid not in keep and part in group:
            group.remove(part)
            components.remove(doc, part, _top=False)
            report.removed += 1


# ------------------------------------------------------------------------------- a part moved in 3D (3D -> 2D)
def read_place(design, fp, placement):
    """(x, y, angle, side, words): what a footprint is after its part was put at `placement` in the board's component. A
    part lies flat on one of the board's sides: a lift or a tilt is not taken over, and said."""
    x, y = board_point(design, placement.Base)
    out = placement.Rotation.multVec(App.Vector(0, 0, 1))
    along = placement.Rotation.multVec(App.Vector(1, 0, 0))
    if abs(out.z) < 0.5 and App.Vector(along.x, along.y, 0).Length < 0.5:  # (stood on end: no angle to read)
        return x, y, fp.angle, fp.side, tr("a part lies flat on the board, so it was not turned")
    side = fp.side if abs(out.z) < 1e-6 else "front" if out.z > 0 else "back"
    angle = math.degrees(math.atan2(along.y, along.x))
    if abs((angle - fp.angle + 180) % 360 - 180) < 1e-6:
        angle = fp.angle
    said = ""
    height = placement_of(design, fp).Base.z if side == fp.side else None
    if abs(out.z) < 1 - 1e-9:
        said = tr("a part lies flat on the board, so the tilt was not kept")
    elif height is not None and abs(placement.Base.z - height) > 1e-4:
        said = tr("a part sits on the board, so its height was not kept")
    return x, y, board_ops.tidy(round(angle, 6)), side, said


def _take(obj, design, report, only=None):
    """What the person moved in 3D goes to the board, inside an edit. `only`: names of components to look at."""
    board = component_in(obj, design)
    if board is None:
        return []
    moved = []
    for uid, part in parts_in(board).items():
        if only is not None and part.Name not in only:
            continue
        if PLACED not in part.PropertiesList or _same_place(part.Placement, getattr(part, PLACED)):
            continue
        fp = next((one for one in design.board.footprints if one.uid == uid), None)
        if fp is None:
            continue
        x, y, angle, side, said = read_place(design, fp, part.Placement)
        try:
            board_ops.move_to(design, uid, x, y, angle, side)
        except board_ops.BoardError as exc:
            said = str(exc)
        if said:
            report.words.append(tfmt("{part}: {text}", part=part.Label, text=said if said.endswith(".") else said + "."))
        _place(part, placement_of(design, fp))
        moved.append(part)
    if moved:
        from . import joints

        joints.accept_places(obj.Document, moved)
    return moved


BOARD = ["board", "board_footprints", "board_tracks", "board_vias", "board_zones", "board_graphics"]
_MOVED = {}  # document name -> names of parts whose Placement changed in the open undo step


class _Watch:
    """A part's component that is moved (Move, a drag, a joint) takes its footprint along, in the same undo step."""

    slotChangedObjectProperties = ("Placement",)

    def slotChangedObject(self, obj, prop):
        if prop != "Placement":
            return
        try:
            if obj.TypeId == "App::Part" and getattr(obj, UID, "") and not _BUSY and PLACED in obj.PropertiesList:
                doc = obj.Document
                if not doc.Transacting and not doc.Restoring:
                    _MOVED.setdefault(doc.Name, set()).add(obj.Name)
        except Exception as exc:
            warn("3D board: %s" % exc)

    def slotBeforeCloseTransaction(self, abort):
        if not _MOVED:
            return
        for name in list(_MOVED):
            try:
                doc = App.listDocuments().get(name)
                names = _MOVED.pop(name, ())
                if doc is not None and not abort and doc.HasPendingTransaction:
                    with electronics.closing(doc):
                        take_moves(doc, names)
            except Exception as exc:
                warn("3D board, a moved part: %s" % exc)

    def slotDeletedDocument(self, doc):
        try:
            _MOVED.pop(doc.Name, None)
        except Exception:
            pass


_WATCH = []


def _told(obj, _sections):
    """After an Undo or a Redo too: the print on the board follows."""
    if App.GuiUp and electronics.read(obj).link.component:
        _late_paint(obj.Document)


def watch():
    if not _WATCH:
        electronics.watch(_told)
        _WATCH.append(_Watch())
        App.addDocumentObserver(_WATCH[0])


def take_moves(doc, names):
    """The components `names` were moved: their footprints follow. -> the sentences the person was told."""
    owners = {}
    for name in names:
        part = doc.getObject(name)
        found = footprint_at(part) if part is not None else None
        if found is not None and not _same_place(part.Placement, getattr(part, PLACED)):
            owners.setdefault(found[0].Name, set()).add(name)
    words = []
    for owner, those in owners.items():
        obj = doc.getObject(owner)
        if electronics.editing(obj):
            continue
        report = Report()
        with electronics.edit(obj, "Move", BOARD) as design:
            _take(obj, design, report, those)
        words += report.words
    if words:
        _say(tjoin(" ", words))
    return words


def _say(text):
    if App.GuiUp:
        from . import commands

        commands.tell(text)
    else:
        log(text)


_TOLD = {}  # the text in NOTES -> its sentences with their translations: the last few (the design holds the English)


def notes(obj):
    """What the 3D board could not show as it is: the sentences of the last update."""
    board = component(obj)
    kept = getattr(board, NOTES, "") if board is not None else ""
    return list(_TOLD.get(kept) or ()) or [known_text(one) for one in json.loads(kept or "[]")]


def _follow(obj, design, sections):
    """Inside every undo step that changes the electronics design (electronics.follow)."""
    if design.link.component and not _BUSY:
        _late_paint(obj.Document)
    if obj in _BUSY or not design.link.component or not (SECTIONS & set(sections) or design.link.copper):
        return None
    if component_in(obj, design) is None:
        return None  # (the person deleted the 3D board: it comes back when they ask for it)
    before = design.link.to_dict()
    report = Report()
    _sync(obj, design, report)
    return ["design"] if design.link.to_dict() != before else None


electronics.follow(_follow)


# ------------------------------------------------------------------------------------------------- colours
def _late_paint(doc):
    if App.GuiUp:
        from .compat import QtCore

        name = doc.Name
        if name not in _PAINT:
            _PAINT.add(name)
            QtCore.QTimer.singleShot(0, lambda: _paint_now(name))


_PAINT = set()  # documents whose board is painted in a moment


def _paint_now(name):
    _PAINT.discard(name)
    paint(App.listDocuments().get(name))


def face_looks(step, faces):
    """[the look of each face] of a step of the 3D board, as paint() gives them to the view; None for any other step."""
    text = getattr(step, COLORS, "")
    if not text:
        return None
    from . import appearance

    out = []
    try:
        for color, opacity, count in json.loads(text):
            rgb = tuple(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
            out += [appearance.custom(rgb, 0.4, 1 - opacity)] * count
    except Exception as exc:
        warn("3D board, colours of %s: %s" % (step.Label, exc))
    return out if len(out) == faces else None


def paint(doc):
    """The packages' and the board's colours on screen (a design made without a window has none yet)."""
    if not App.GuiUp or doc is None:
        return
    from . import appearance

    materials, lists = {}, {}
    for step in doc.findObjects("PartDesign::Feature"):
        text = getattr(step, COLORS, "")
        if not text:
            continue
        try:
            vobj, body = step.ViewObject, step.getParentGeoFeatureGroup()
            if step.Shape.isNull() or appearance.get(body).get("body"):
                continue  # (the person gave it a look of its own)
            if text not in lists:
                lists[text] = []
                for color, opacity, count in json.loads(text):
                    if (color, opacity) not in materials:
                        rgb = tuple(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
                        materials[color, opacity] = appearance.material_of(appearance.custom(rgb, 0.4, 1 - opacity))
                    lists[text] += [materials[color, opacity]] * count
            if len(step.Shape.Faces) == len(lists[text]) and not appearance._same_materials(list(vobj.ShapeAppearance), lists[text]):
                vobj.ShapeAppearance = lists[text]
        except Exception as exc:
            warn("3D board, colours: %s" % exc)
    from .compat import QtCore

    name = doc.Name
    many = any(len(design.board.footprints) > 60 for _obj, design in electronics.readable(doc))
    if not many:
        _print(name)
    elif name not in _PRINTS:  # (the picture of a big board takes a second: after the last of some quick moves)
        _PRINTS[name] = timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: _print(name))
        timer.start(700)
    else:
        _PRINTS[name].start(700)


_PRINTS = {}  # document name -> the timer that makes its boards' print


def _print(name):
    from . import electronics_board3d_look, electronics_ui

    try:
        _PRINTS.pop(name, None)
        doc = App.listDocuments().get(name)
        if doc is None or electronics_ui.flat_in_front():
            return
        for obj, design in electronics.readable(doc):
            if design.link.component:
                electronics_board3d_look.refresh(obj)
    except Exception as exc:
        warn("3D board, the print on it: %s" % exc)
