# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY: all its tools under one name, and their entries of the FORM tab (no Qt; FreeCAD only
where a tool looks at a body of the design).

Each is `tool(cage, picks, numbers) -> (Cage, {"points": [...], "edges": [...], "faces": [...]})`:
the new cage and what is picked after it; the cage it got stays as it was. What cannot be done
raises FormError with a sentence for the person. How Fusion does each:
docs/fission180/parity/form-modify.md."""

import numpy as np

from . import form_cage as fc, form_check, form_knots, form_snap, form_tools as ft
from .form_modify_base import picked
from .form_modify_edges import (
    beside, bevel_edge, crease, freeze, slide_edge, thicken, uncrease, unfreeze)  # fmt: skip
from .form_modify_join import (
    bridge, delete, erase_and_fill, fill_hole, merge_edge, unweld_edges, weld_vertices)  # fmt: skip
from .form_modify_lines import insert_edge, insert_point, subdivide
from .form_modify_shape import (
    Triangles, cylindrify, flatten, interpolate, match, pull, smooth, straighten)  # fmt: skip
from .i18n import tr

__all__ = [
    "Triangles", "bevel_edge", "bridge", "crease", "cylindrify", "delete", "erase_and_fill",
    "fill_hole", "flatten", "freeze", "insert_edge", "insert_point", "interpolate", "match",
    "merge_edge", "pull", "slide_edge", "smooth", "straighten", "subdivide", "thicken", "uncrease",
    "unfreeze", "unweld_edges", "weld_vertices"]  # fmt: skip

MODES = (tr("Simple"), tr("Exact"))
KINDS = (tr("Control Points"), tr("Surface Points"))
FILLS = (tr("Reduced Star"), tr("Fill Star"), tr("Collapse"))


def _kind(values):
    return "surface" if values["kind"] == KINDS[1] else "control"


def _still_alike(given):
    """After a tool with several boxes: symmetries the form no longer has are dropped."""
    cage, after = given
    if cage.symmetry:
        from . import form_symmetry

        cage = form_symmetry.kept(cage)
    return cage, after


def _tool(key, needs, options, run, **more):
    def drawn(cage, picks, values, context):
        """The tool's answer, with a note when lines that end in T points run round the form too often
        for their exact surface."""
        out = run(cage, picks, values, context)
        if out[0].tees and "note" not in out[1] and form_knots.plain(out[0]).nearly:
            out[1]["note"] = (tr("Many lines end inside the form now, so its surface is drawn a little simpler. "
                              "Pick whole loops to avoid that."))  # fmt: skip
        return out

    ft.TOOLS[key] = ft.Tool(ft.TITLES[key], needs, options, drawn, **more)


# -------------------------------------------------------------------- lines and faces
def _both_sides(values):
    """What to try when a line would come on one side only of an edge in the middle of the symmetry."""
    if values["side"] == "Both":
        return ""
    return (tr("The edge lies in the middle of the form's symmetry, so a line on one side of it would not be "
            "the same on every side. Set Insertion Side to Both, or clear the symmetry first."))  # fmt: skip


_tool("InsertEdge", ["edges"], [
    ft.choice("mode", tr("Insertion Mode"), MODES),
    ft.choice("side", tr("Insertion Side"), (tr("Single"), tr("Both"))),
    ft.number("at", tr("Insertion Location"), 0.5, unit="", low=-1, high=1,
              tip=tr("A part of the way to the neighbouring edge; below 0: on the other side")),
    *form_snap.ROWS,
], lambda c, p, v, _x: insert_edge(c, p["edges"], v["at"], v["side"].lower(), v["mode"].lower()),
      settle=form_snap.settle, uneven=_both_sides)  # fmt: skip

_tool("Subdivide", ["faces"], [
    ft.choice("mode", tr("Insertion Mode"), MODES),
    ft.count("length", tr("Length Faces"), 2, high=20),
    ft.count("width", tr("Width Faces"), 2, high=20),
    *form_snap.ROWS,
], lambda c, p, v, _x: subdivide(c, p["faces"], v["length"], v["width"], v["mode"].lower()),
      settle=form_snap.settle)  # fmt: skip


def places_in_order(cage, picks, places=()):
    """insert_point's places from picked edges and points: where each edge was clicked (places: the
    clicks in their order, ("edges", edge, at) or ("points", point, 0)), else its middle. Without the
    order, the next one is always one that shares a face with the last."""
    todo = [("edges", fc.edge(*e), 0.5) for e in picks["edges"]] + [("points", p, 0) for p in picks["points"]]
    names = [t[:2] for t in todo]
    clicked = [tuple(t) for t in places if tuple(t)[:2] in names]
    if sorted(map(repr, names)) == sorted(repr(t[:2]) for t in clicked):
        todo = clicked
    elif len(todo) > 2 and picks["points"] and picks["edges"]:
        at, edges = cage.around(), cage.edges()
        faces = [set(edges.get(t[1], ())) if t[0] == "edges" else set(at[t[1]]) for t in todo]
        order = [min(range(len(todo)), key=lambda i: sum(bool(faces[i] & f) for f in faces))]
        while len(order) < len(todo):
            left = [i for i in range(len(todo)) if i not in order]
            order.append(next((i for i in left if faces[i] & faces[order[-1]]), left[0]))
        todo = [todo[i] for i in order]
    ends = {}
    for e in cage.edges():
        for p in e:
            ends.setdefault(p, e)
    return [(t[1], t[2]) if t[0] == "edges" else (ends[t[1]], float(ends[t[1]][1] == t[1])) for t in todo]


class Clicks:
    """Insert Point's clicks: remembers the ray of each and, once the dialog has the edge it met,
    where along the edge that was (its middle takes hold, as in Fusion)."""

    def __init__(self, panel):
        self.panel, self.ray, self.places = panel, None, []

    def clicked(self, origin, way):
        self._take()  # (the click before: its edge is picked by now, and its ray is still here)
        self.ray = np.array(origin, dtype=float).reshape(3), np.array(way, dtype=float).reshape(3)
        return False  # (the click picks the edge)

    def moved(self, _origin, _way):
        return False

    def update(self):
        if self._take():
            self.panel.schedule()

    def _take(self):
        """Where the picks that are new were clicked; True when that changed anything."""
        picks = self.panel.picks()
        now = [("edges", e) for e in picks["edges"]] + [("points", p) for p in picks["points"]]
        places = [t for t in self.places if t[:2] in now]
        for kind, one in now:
            if (kind, one) not in [t[:2] for t in places]:
                places.append((kind, one, self._along(one) if kind == "edges" else 0))
        if places == self.places:
            return False
        self.places = places
        self.panel.values["places"] = tuple(places)
        return True

    def _along(self, e):
        look = self.panel.session.base.look
        if self.ray is None or look is None or e not in look.chain_of:
            return 0.5
        origin, way = self.ray
        line = look.points[look.chain_of[e]]
        fine = np.linspace(0, len(line) - 1, 40 * (len(line) - 1) + 1)
        spots = np.stack([np.interp(fine, np.arange(len(line)), line[:, d]) for d in range(3)], axis=1)
        off = np.linalg.norm(np.cross(spots - origin, way / np.linalg.norm(way)), axis=1)
        at = float(fine[int(np.argmin(off))]) / (len(line) - 1)
        return 0.5 if abs(at - 0.5) < 0.06 else min(max(at, 0.02), 0.98)

    def remove(self):
        pass


_tool("InsertPoint", [ft.Need(("edges", "points"), least=2, prompt=tr("Click places on edges"))], [
    ft.choice("mode", tr("Insertion Mode"), MODES), *form_snap.ROWS,
    ft.Option("places", "", "check", False, shown=lambda _values: False),
], lambda c, p, v, _x: insert_point(c, places_in_order(c, p, v["places"] or ()), v["mode"].lower()),
    handles=Clicks, symmetric=False, settle=form_snap.settle)  # fmt: skip


# -------------------------------------------------------------------- joining and opening
_tool("MergeEdge", [ft.Need("edges", tr("Edge Group One"), "group one"),  # no-tr
                    ft.Need("edges", tr("Edge Group Two"), "group two")], [  # no-tr
    ft.check("creases", tr("Maintain Crease Edges")),
], lambda c, p, v, _x: _still_alike(merge_edge(c, p["group one"]["edges"], p["group two"]["edges"],
                                               v["creases"])))  # fmt: skip


def _side(picks):
    return {k: picks[k] for k in ("faces", "edges") if picks[k]}


def _bridge(cage, picks, values, _context):
    curve = np.array(line_through(picks["curves"])[0]) if picks["curves"] else None
    return _still_alike(bridge(cage, _side(picks["side one"]), _side(picks["side two"]), values["faces"],
                               values["twists"], curve, values["shift"], values["creases"]))  # fmt: skip


_tool("Bridge", [ft.Need(("faces", "edges"), tr("Side One"), "side one"),  # no-tr
                 ft.Need(("faces", "edges"), tr("Side Two"), "side two"),  # no-tr
                 ft.Need("curves", tr("Follow Curve"), "follow", least=0, prompt=tr("Select a curve (optional)"))], [
    ft.count("faces", tr("Faces"), 1, high=200, tip=tr("How many faces lie between the two sides")),
    ft.count("twists", tr("Twists"), 0, low=-20, high=20, tip=tr("Whole turns on the way")),
    ft.count("shift", tr("Start Edge"), 0, low=-1000, high=1000,
             tip=tr("Turns which edge of one side meets which of the other")),
    ft.check("creases", tr("Maintain Crease Edges"), True),
], _bridge)  # fmt: skip

_FILL = [
    ft.choice("mode", tr("Fill Hole Mode"), FILLS),
    ft.check("weld", tr("Weld Center Vertices"), True, shown=lambda v: v["mode"] == "Collapse"),
    ft.check("creases", tr("Maintain Crease Edges")),
]
_FILL_NAMES = dict(zip(FILLS, ("reduced", "star", "collapse")))


def _fill_hole(cage, picks, values, _context):
    """Each picked edge's hole, one after the other."""
    new, left, creases = [], [fc.edge(*e) for e in picks["edges"]], len(cage.creases)
    while left:
        cage, after = fill_hole(cage, left.pop(0), _FILL_NAMES[values["mode"]], values["creases"], values["weld"])
        new += after["faces"]
        rim = set(cage.rim())
        left = [e for e in left if e in rim]
    after = picked(faces=new)
    if len(cage.creases) < creases:
        after["note"] = tr("The creases round the hole go. Maintain Crease Edges keeps them.")
    return cage, after


def _fill_alike(values):
    """What fills a hole the same way on every side."""
    if values["mode"] != FILLS[0]:
        return ""
    return tr("Reduced Star does not come out the same on every side of this form. Choose Fill Star or Collapse.")


_tool("FillHole", [ft.Need("edges", prompt=tr("Select an edge of the hole"))], _FILL, _fill_hole,
      uneven=_fill_alike)  # fmt: skip
_tool("EraseFill", ["faces"], _FILL, lambda c, p, v, _x: erase_and_fill(
    c, p["faces"], _FILL_NAMES[v["mode"]], v["creases"], v["weld"]), uneven=_fill_alike)  # fmt: skip

_WELDS = {tr("Vertex To Vertex"): "vertex", tr("Vertex To Midpoint"): "midpoint",
          tr("Weld To Tolerance"): "tolerance"}  # fmt: skip
_tool("WeldVertices", [ft.Need("points", least=2)], [
    ft.choice("mode", tr("Weld Mode"), tuple(_WELDS)),
    ft.number("tolerance", tr("Tolerance"), 0.1, low=0, shown=lambda v: v["mode"] == "Weld To Tolerance"),
], lambda c, p, v, _x: weld_vertices(c, p["points"], _WELDS[v["mode"]], v["tolerance"]))  # fmt: skip
_tool("UnweldEdges", ["edges"], [], lambda c, p, _v, _x: unweld_edges(c, p["edges"]))
_tool("Delete", [ft.Need(("faces", "edges", "points"))], [],
      lambda c, p, _v, _x: delete(c, p["faces"], p["edges"], p["points"]))  # fmt: skip


# -------------------------------------------------------------------- edges
def _same_picks(tool):
    """The tool on edges and points, which stay picked as they were."""
    return lambda c, p, _v, _x: (tool(c, p["edges"], p["points"])[0],
                                 {"edges": p["edges"], "points": p["points"]})  # fmt: skip


_tool("Crease", [ft.Need(("edges", "points"), prompt=tr("Select edges"))], [], _same_picks(crease))
_tool("UnCrease", [ft.Need(("edges", "points"), prompt=tr("Select edges"))], [], _same_picks(uncrease))
_tool("BevelEdge", ["edges"], [
    ft.number("at", tr("Bevel Location"), 0.5, unit="", low=0.001, high=0.999,
              handle=lambda c, p, _v, _x: beside(c, p["edges"]), tip=tr("A part of the way to the neighbouring edges")),
    ft.count("segments", tr("Segments"), 1, high=50),
], lambda c, p, v, _x: bevel_edge(c, p["edges"], v["at"], v["segments"]))  # fmt: skip


def _slide(cage, picks, values, _context):
    if values["at"] == 0:  # (nothing moved yet)
        return cage, picked(edges=[fc.edge(*e) for e in picks["edges"]])
    return slide_edge(cage, picks["edges"], values["at"])


_tool("SlideEdge", ["edges"], [
    ft.number("at", tr("Slide Location"), 0, unit="", low=-1, high=1,
              handle=lambda c, p, v, _x: beside(c, p["edges"], v["at"] < 0), tip=tr("A part of the way to the neighbouring edge; below 0: to the other side")),
], _slide)  # fmt: skip


# -------------------------------------------------------------------- moving points
_tool("Smooth", ["faces"], [
    ft.number("rate", tr("Smoothing Rate"), 0.5, unit="", low=0, high=1),
], lambda c, p, v, _x: smooth(c, p["faces"], v["rate"]))  # fmt: skip
_tool("Cylindrify", ["faces"], [
    ft.check("auto", tr("Auto Feature Selection"), True, tip=tr("Takes all faces round the strut or hole")),
], lambda c, p, v, _x: cylindrify(c, p["faces"], v["auto"]))  # fmt: skip


class BodyTarget:
    """A solid's, surface's or mesh's own surface as a target of Pull and Match: closest(places). Its
    triangles say which face is nearest, that face itself where."""

    def __init__(self, shape):
        if hasattr(shape, "Topology"):  # a mesh
            points, sides = shape.Topology
            self.faces, self.of = None, None
        else:
            points, sides, self.of, self.faces = [], [], [], list(shape.Faces)
            size = max(shape.BoundBox.DiagonalLength, 1e-6)
            for n, face in enumerate(self.faces):
                some, corners = face.tessellate(size / 500)
                sides += [tuple(i + len(points) for i in c) for c in corners]
                self.of += [n] * len(corners)
                points += some
        if not sides:
            raise fc.FormError(tr("The picked body has no surface."))
        self.triangles = Triangles([tuple(p) for p in points], sides, self.of)

    def closest(self, places):
        spots, ways = self.triangles.closest(places)
        if self.faces is None:
            return spots, ways
        import FreeCAD as App
        import Part

        for i, (x, n) in enumerate(zip(np.asarray(places, dtype=float), self.triangles.found)):
            face, here = self.faces[n], App.Vector(*x)
            near = face.distToShape(Part.Vertex(here))[1][0][0]
            spots[i] = tuple(near)
            ways[i] = tuple(face.normalAt(*face.Surface.parameter(near)))
        return spots, ways


def _looks(obj):
    """What changes when the body's surface or its place does."""
    from . import mesh, shape_id

    at = tuple(obj.getGlobalPlacement().toMatrix().A)
    if mesh.is_mesh(obj):
        box = obj.Mesh.BoundBox
        return obj.Name, at, obj.Mesh.CountPoints, obj.Mesh.CountFacets, box.XMin, box.YMin, box.ZMin, box.DiagonalLength
    return obj.Name, at, shape_id.of(obj.Shape)


def targets_in_sight(context):
    """A BodyTarget for every solid, surface and mesh body the person sees, in the form's coordinates (the
    form's own body is out of sight while it is edited). Those that did not change are read once: a scan
    of a million triangles takes seconds."""
    if context.doc is None:
        return []
    from . import bodies, form_outside, mesh

    there = [b for b in bodies.present_bodies(context.doc) if bodies.is_shown(b)]
    there += [m for m in mesh.mesh_bodies(context.doc, include_hidden=False) if m not in there]
    known, now = dict(context.kept), {}
    for obj in there:
        key = _looks(obj)
        if key not in known:
            one = form_outside.read(obj, "", ("models",), context.placement)
            try:
                known[key] = None if one is None else BodyTarget(one.shape)
            except fc.FormError:  # (a body with nothing in it)
                known[key] = None
        now[key] = known[key]
    context.kept.clear()
    context.kept.update(now)
    return [target for target in now.values() if target is not None]


def _pull(cage, picks, values, context):
    auto = values["target"] == "Auto"
    targets = targets_in_sight(context) if auto else [BodyTarget(one.shape) for one in picks["models"]]
    if not targets:
        raise fc.FormError(tr("There is no other body in sight to pull to.") if auto
                           else tr("Select the bodies to pull to."))  # fmt: skip
    return pull(cage, picks["points"], targets, _kind(values))


_tool("Pull", [ft.Need("points"), ft.Need("models", tr("Target Bodies"), "target", least=0,
                                          prompt=tr("Select bodies or meshes"),
                                          shown=lambda v: v["target"] != "Auto")], [
    ft.choice("target", tr("Target"), (tr("Auto"), tr("Select Targets")),
              tip=tr("Auto: the nearest place on any body in sight")),
    ft.choice("kind", tr("Pull Type"), KINDS, KINDS[1]),
], lambda *a: _still_alike(_pull(*a)))  # fmt: skip

_FLAT = {tr("Fit", about="where the points lie best"): "fit", tr("Select Plane"): "plane",
         tr("Select Parallel Plane"): "parallel"}  # fmt: skip


def _flatten(cage, picks, values, _context):
    plane = None
    if picks["plane"]:
        frame = np.asarray(picks["plane"][0].frame)
        plane = frame[:, 0], frame[:, 3]
    return _still_alike(flatten(cage, picks["points"], _FLAT[values["direction"]], plane, _kind(values)))


_tool("Flatten", [ft.Need("points"),
                  ft.Need("plane", tr("Plane"), "plane", least=0, most=1, prompt=tr("Select a plane"),
                          shown=lambda v: v["direction"] != "Fit")], [
    ft.choice("direction", tr("Direction"), tuple(_FLAT)),
    ft.choice("kind", tr("Flatten Type"), KINDS),
], _flatten)  # fmt: skip

_STRAIGHT = {tr("Fit", about="where the points lie best"): "fit", tr("Select Line"): "line",
             tr("Select Parallel Line"): "parallel", tr("Select Two Points"): "points"}  # fmt: skip


def _straighten(cage, picks, values, _context):
    way, line = _STRAIGHT[values["direction"]], None
    if way == "points":
        two = picks["two points"]["points"]
        if len(two) != 2:
            raise fc.FormError(tr("Select the two points the line runs through."))
        line = cage.points[two[0]], cage.points[two[1]]
    elif picks["axis"]:
        frame = np.asarray(picks["axis"][0].frame)
        line = frame[:, 0], frame[:, 3]
    return _still_alike(straighten(cage, picks["to straighten"]["points"], way, line, _kind(values)))


_tool("Straighten", [ft.Need("points", tr("Points"), "to straighten"),  # no-tr
                     ft.Need("axis", tr("Line"), "line", least=0, most=1, prompt=tr("Select a line"),
                             shown=lambda v: "Line" in v["direction"]),
                     ft.Need("points", tr("Two Points"), "two points", least=0, most=2,  # no-tr
                             prompt=tr("Select two points"),
                             shown=lambda v: v["direction"] == "Select Two Points")], [
    ft.choice("direction", tr("Direction"), tuple(_STRAIGHT)),
    ft.choice("kind", tr("Straighten Type"), KINDS),
], _straighten)  # fmt: skip


def line_through(curves):
    """(places, closed) of picked curves joined end to end; a closed one ends where it began."""
    rows = [np.asarray(c.points, dtype=float) for c in curves]
    if len(rows) == 1:
        closed = bool(curves[0].closed)
        return (np.vstack([rows[0], rows[0][:1]]) if closed else rows[0]), closed
    if any(c.closed for c in curves):
        raise fc.FormError(tr("One of these curves is closed by itself: pick that one alone."))
    line, left = rows.pop(0), rows
    size = max(float(np.ptp(np.vstack([line, *left]), axis=0).max()), 1e-9)
    while left:
        ways = [(np.linalg.norm(a[0] - b[0]), i, flip, end) for i, row in enumerate(left)
                for end in (False, True) for flip in (False, True)
                for a in [line[::-1] if end else line] for b in [row[::-1] if flip else row]]  # fmt: skip
        gap, i, flip, end = min(ways)
        if gap > 1e-4 * size:
            raise fc.FormError(tr("The curves do not hang together end to end."))
        row = left.pop(i)
        row = row[::-1] if flip else row
        line = np.vstack([line if end else line[::-1], row[1:]])
    closed = bool(np.linalg.norm(line[0] - line[-1]) < 1e-4 * size)
    if closed:
        line[-1] = line[0]
    return line, closed


def faces_beside(curves, doc):
    """The faces of bodies the picked edges belong to, as targets in the form's coordinates: for each
    edge up to two; [] for a sketch's curve."""
    from . import surface

    out = []
    for curve in curves:
        obj = doc.getObject(curve.name) if doc is not None and curve.name else None
        if obj is None or obj.isDerivedFrom("Sketcher::SketchObject") or not curve.sub.startswith("Edge"):
            continue
        into = curve.shape.Placement.multiply(surface.element_of(obj, curve.sub).Placement.inverse())
        edge = obj.Shape.getElement(curve.sub)
        for n, face in enumerate(obj.Shape.Faces, 1):
            if any(edge.isSame(e) for e in face.Edges):
                face = surface.element_of(obj, "Face%d" % n)
                face.Placement = into.multiply(face.Placement)
                out.append(BodyTarget(face))
    return out


_GAPS = {tr("Connected (G0)"): "G0", tr("Tangent (G1)"): "G1", tr("Curvature (G2)"): "G2"}


def _match(cage, picks, values, context):
    places, _closed = line_through(picks["curves"])
    how = _GAPS[values["continuity"]]
    more = (values["uniform"], values["weight"], values["flip"], values["alternate"])
    if how == "G0":
        return _still_alike(match(cage, picks["edges"], places, how, None, *more))
    best, why = None, None
    for face in faces_beside(picks["curves"], context.doc) or [None]:
        try:  # (of the two faces at an edge the one the form leaves with the least change)
            made = match(cage, picks["edges"], places, how, face, *more)
        except fc.FormError as err:
            why = why or err
            continue
        change = float(abs(made[0].points - cage.points).sum())
        if best is None or change < best[0]:
            best = change, made
    if best is None:
        raise why
    return _still_alike(best[1])


_LATER = {"shown": lambda v: v["continuity"] != "Connected (G0)"}
_tool("Match", [ft.Need("edges", tr("Form Edges"), "rim"),
                ft.Need("curves", tr("Match Edges"), "match", prompt=tr("Select curve or edge"))], [
    ft.choice("continuity", tr("Continuity"), tuple(_GAPS)),
    ft.number("weight", tr("Tangency Weight"), 1, unit="", low=0.01, high=100, **_LATER),
    ft.check("alternate", tr("Alternate Tangent"), **_LATER),
    ft.check("uniform", tr("Uniform Spacing"), True),
    ft.check("flip", tr("Flip")),
], _match)  # fmt: skip


# -------------------------------------------------------------------- whole bodies
def _faces_of(bodies):
    return sorted({n for body in bodies for n in body})


def _interpolate(cage, picks, values, _context):
    return interpolate(cage, _kind(values), {p for n in _faces_of(picks["bodies"]) for p in cage.faces[n]})


_tool("Interpolate", ["bodies"], [ft.choice("kind", tr("Interpolate Type"), KINDS)], _interpolate)

MOST_LOOKED_AT = 600  # faces: a larger form is not looked over while a value is being typed
_THICK = {tr("Sharp"): "sharp", tr("Soft"): "soft", tr("No Edge"): "none"}


def _thicken(cage, picks, values, _context):
    direction = None
    if values["direction"] == "Axis":
        if not picks["axis"]:
            raise fc.FormError(tr("Select the axis to thicken along."))
        direction = np.asarray(picks["axis"][0].frame)[:, 3]
    chosen = _faces_of(picks["bodies"])
    made, after = _still_alike(thicken(cage, values["thickness"], _THICK[values["kind"]], direction, chosen))
    if len(made.faces) <= MOST_LOOKED_AT and form_check.crossings(made) and not form_check.crossings(cage):
        after["note"] = (tr("The walls run through each other in tight places. Choose a smaller thickness, "
                         "or pull those places wider."))  # fmt: skip
    return made, after


_tool("Thicken", [ft.Need("bodies", tr("Form Body")),
                  ft.Need("axis", tr("Axis"), "axis", least=0, most=1, prompt=tr("Select an axis"),
                          shown=lambda v: v["direction"] == "Axis")], [
    ft.number("thickness", tr("Thickness"), 2, handle="arrow"),
    ft.choice("kind", tr("Thicken Type"), tuple(_THICK)),
    ft.choice("direction", tr("Direction"), (tr("Normal", about="direction: straight out of the surface"), tr("Axis"))),
], _thicken)  # fmt: skip


# -------------------------------------------------------------------- Freeze
_tool("Freeze", [ft.Need(("faces", "edges"))], [], lambda c, p, _v, _x: freeze(c, (), p["edges"], p["faces"]))


def _unfreeze(cage, picks, _values, _context):
    everything = not (picks["edges"] or picks["faces"])
    return unfreeze(cage, (), picks["edges"], picks["faces"], everything)


_tool("UnFreeze", [ft.Need(("faces", "edges"), least=0, prompt=tr("Select, or OK for all"))], [],
      _unfreeze)  # fmt: skip
