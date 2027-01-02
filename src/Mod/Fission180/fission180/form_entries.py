# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the CREATE, SYMMETRY and UTILITIES entries of form_tools (no Qt, no FreeCAD): which boxes and
rows each dialog has, and the call into form_create, form_pipe, form_symmetry and form_utilities.

A primitive lies on the picked plane: X and Y count from the plane's origin along its axes, as a
sketch on it would."""

import numpy as np

from . import form_cage as fc, form_create as create, form_pipe, form_snap, form_symmetry as symmetry
from . import form_tools as ft, form_utilities as utilities
from .form_tools import Need, Option, Tool, check, choice, count, number
from .i18n import tjoin, tr, trn

FormError = fc.FormError
NEW, JOIN = tr("New Body"), tr("Join")
ONE_SIDE, TWO_SIDES, SYMMETRIC = tr("One Side"), tr("Two Sides"), tr("Symmetric")
SPACING = choice("spacing", tr("Spacing"), (tr("Uniform"), tr("Curvature")),
                 tip=tr("Curvature: more faces where the curve bends"))  # fmt: skip
OPERATION = choice("operation", tr("Operation"), (NEW, JOIN),
                   tip=tr("Join welds open edges to those of the form that they touch"))  # fmt: skip


# -------------------------------------------------------------------- shared
def frame(picks, x=0.0, y=0.0):
    """The 4 x 4 matrix of the picked plane, moved by x, y on it."""
    out = np.eye(4)
    if picks["plane"]:
        stand = np.asarray(picks["plane"][0].frame, dtype=float)
        out[:3, :3], out[:3, 3] = stand[:, 1:], stand[:, 0]
    out[:3, 3] += x * out[:3, 0] + y * out[:3, 1]
    return out


def lines(curves):
    """The picked curves as form_create.Lines, those that meet end to end as one."""
    found = []
    for one in curves:
        found.append(create.Line(one.points, one.corners, one.closed))
    if not found:
        raise FormError(tr("Pick the curves first."))
    size = max(float(np.ptp(np.vstack([line.points for line in found]), axis=0).max()), 1e-3)
    return form_pipe._chains(found, 1e-5 * size)[0]


def together(cage, new, values):
    """The new shape beside the form's others, or joined to them; picked after it: its faces."""
    n = len(cage.faces)
    if values.get("operation") == JOIN and n:
        out = create.joined(cage, new)
        if len(out.bodies()) > len(cage.bodies()):
            raise FormError(
                tr("The new shape does not touch an open edge of the form. Choose New Body.")
            )
        return out, {"faces": list(range(n, len(out.faces)))}
    return ft.join(cage, new), {"faces": list(range(n, n + len(new.faces)))}


def symmetry_rows(circular=True):
    kinds = (tr("None", about="no column, rule, symmetry, tolerance or material condition"), tr("Mirror", about="symmetry: two sides that are alike"), tr("Circular", about="symmetry: copies round an axis")) if circular else (tr("None", about="no column, rule, symmetry, tolerance or material condition"), tr("Mirror", about="symmetry: two sides that are alike"))
    rows = [choice("symmetry", tr("Symmetry"), kinds)]
    rows += [check(name + "_symmetry", label, name == "length", shown=lambda v: v["symmetry"] == "Mirror")
             for name, label in (("length", tr("Length Symmetry")), ("width", tr("Width Symmetry")),
                                 ("height", tr("Height Symmetry")))]  # fmt: skip
    if circular:
        rows.append(count("symmetric_faces", tr("Symmetric Faces"), 4, 2, 200,
                          shown=lambda v: v["symmetry"] == "Circular"))  # fmt: skip
    return rows


def wanted(values):
    if values["symmetry"] == "Circular":
        return {"circular": values["symmetric_faces"]}
    if values["symmetry"] == "Mirror":
        return {name: values[name + "_symmetry"] for name in ("length", "width", "height")}
    return None


def size(name, label, default, **more):
    return number(name, label, default, **more)


def faces(name, label, default, low=1):
    return count(name, label, default, low, create.MOST_FACES)


PLACE = [number("x", "X", 0.0, tip=tr("Its middle on the plane")), number("y", "Y", 0.0)]
PLANE = Need("plane", tr("Plane"), most=1, prompt=tr("Select a plane or a flat face"))
DIRECTION = choice("direction", tr("Direction"), (ONE_SIDE, SYMMETRIC))


def _primitive(key, title, options, make, circular=True, placed=("diameter",)):
    def run(cage, picks, values, context):
        new = make(values, wanted(values))
        return together(cage, create.place(new, frame(picks, values["x"], values["y"])), values)

    rows = PLACE + options + symmetry_rows(circular) + [OPERATION]
    ft.TOOLS[key] = Tool(title, [PLANE], rows, run, needs_cage=False, symmetric=False,
                         handles=_with_the_mouse("Placing", placed))  # fmt: skip


def _with_the_mouse(name, *more):
    """A class of form_create_ui, only looked up in the window."""

    def make(panel):
        from . import form_create_ui

        return getattr(form_create_ui, name)(panel, *more)

    return make


def _height(cage, picks, values, context):
    """Where the arrow of a height starts, and its way."""
    stand = frame(picks, values["x"], values["y"])
    return stand[:3, 3], stand[:3, 2]


def _way(values):
    return "symmetric" if values["direction"] == SYMMETRIC else "one_side"


_primitive("Box", tr("Box"), [
    size("length", tr("Length"), 40.0), faces("length_faces", tr("Length Faces"), 2),
    size("width", tr("Width"), 40.0), faces("width_faces", tr("Width Faces"), 2),
    size("height", tr("Height"), 20.0, handle=_height), faces("height_faces", tr("Height Faces"), 2), DIRECTION,
], lambda v, s: create.box(v["length"], v["width"], v["height"],
                           (v["length_faces"], v["width_faces"], v["height_faces"]), _way(v), s),
    circular=False, placed=("length", "width"))  # fmt: skip
_primitive("Plane", tr("Plane"), [
    size("length", tr("Length"), 40.0), faces("length_faces", tr("Length Faces"), 2),
    size("width", tr("Width"), 40.0), faces("width_faces", tr("Width Faces"), 2),
], lambda v, s: create.plane(v["length"], v["width"], (v["length_faces"], v["width_faces"]),
                             s and dict(s, height=False)),
    circular=False, placed=("length", "width"))  # fmt: skip
_primitive("Cylinder", tr("Cylinder"), [
    size("diameter", tr("Diameter"), 40.0), faces("diameter_faces", tr("Diameter Faces"), 8, 3),
    size("height", tr("Height"), 40.0, handle=_height), faces("height_faces", tr("Height Faces"), 4), DIRECTION,
], lambda v, s: create.cylinder(v["diameter"], v["height"], (v["diameter_faces"], v["height_faces"]),
                                _way(v), symmetry=s))  # fmt: skip
_primitive("Sphere", tr("Sphere"), [
    size("diameter", tr("Diameter"), 40.0), faces("longitude_faces", tr("Longitude Faces"), 8, 3),
    faces("latitude_faces", tr("Latitude Faces"), 8, 2),
], lambda v, s: create.sphere(v["diameter"], (v["longitude_faces"], v["latitude_faces"]), s))  # fmt: skip
_primitive("Torus", tr("Torus"), [
    size("diameter_1", tr("Diameter 1"), 40.0), faces("diameter_1_faces", tr("Diameter 1 Faces"), 8, 3),
    size("diameter_2", tr("Diameter 2"), 10.0), faces("diameter_2_faces", tr("Diameter 2 Faces"), 8, 3),
], lambda v, s: create.torus(v["diameter_1"], v["diameter_2"],
                             (v["diameter_1_faces"], v["diameter_2_faces"]), s),
    placed=("diameter_1",))  # fmt: skip
_primitive("Quadball", tr("Quadball"), [
    size("diameter", tr("Diameter"), 40.0), faces("span_faces", tr("Span Faces"), 2),
], lambda v, s: create.quadball(v["diameter"], v["span_faces"], s))  # fmt: skip


# -------------------------------------------------------------------- from sketches
def _pipe(cage, picks, values, context):
    found = lines(picks["curves"])
    ends = {"Open": "open", "Square": "square", "Spike": "spike"}
    sections = []
    if values["taper"]:
        for line in found:
            if not line.closed:
                sections += [
                    (line.points[0], values["diameter"]),
                    (line.points[-1], values["end_diameter"]),
                ]
    new = form_pipe.pipe(found, values["diameter"], values["segments"] or None, ends[values["end_type"]],
                         sections)  # fmt: skip
    return together(cage, new, values)


ft.TOOLS["Pipe"] = Tool(tr("Pipe"), [Need("curves", tr("Path"), prompt=tr("Select sketch curves or edges"))], [
    size("diameter", tr("Diameter"), 10.0),
    check("taper", tr("Another diameter at the end")),
    size("end_diameter", tr("End Diameter"), 10.0, shown=lambda v: v["taper"]),
    choice("end_type", tr("End Type"), (tr("Open", about="state: not closed"), tr("Square", about="a pipe's end: closed flat, cut straight across"), tr("Spike"))),
    count("segments", tr("Segments"), 0, 0, create.MOST_FACES, tip=tr("Faces along each line; 0: as it bends")),
    OPERATION,
], _pipe, needs_cage=False, symmetric=False)  # fmt: skip


def _face(cage, picks, values, context):
    """Simple: corners in the order picked: points of the form, or places clicked beside it, which the
    dialog keeps in the box "placed" as {"corners": [number or (x, y, z), ...]}. Edge: an open edge
    and two corners. Chain: open edges in a row and a corner beside each of their points."""
    corners_ = list((picks.get("placed") or {}).get("corners") or picks["points"])
    old, mode = cage if cage.faces else None, values["mode"]
    if mode == "Simple":
        return create.face(old, corners_)
    if not picks["edges"]:
        raise FormError(tr("Pick an open edge first."))
    if mode == "Edge":
        if len(corners_) != 2:
            raise FormError(tr("Click the two other corners."))
        a, b = picks["edges"][0]
        spots = [
            cage.points[c] if isinstance(c, (int, np.integer)) else np.array(c, dtype=float)
            for c in corners_
        ]
        near = lambda p, q: float(np.linalg.norm(cage.points[p] - spots[q]))  # noqa: E731
        if near(b, 0) + near(a, 1) > near(a, 0) + near(b, 1):
            corners_ = corners_[::-1]
        return create.edge_face(cage, (a, b), *corners_)
    row = _in_a_row(picks["edges"])
    if len(corners_) != len(row):
        raise FormError(trn("Click {n} corners, one beside each point of the edges.", "Click {n} corners, one beside each point of the edges.", len(row)))
    return create.chain_faces(cage, row, corners_)


def _in_a_row(edges):
    """The points of edges that form one chain, from one end to the other."""
    near = {}
    for a, b in edges:
        near.setdefault(a, []).append(b)
        near.setdefault(b, []).append(a)
    ends = [p for p, q in near.items() if len(q) == 1]
    row, last = [edges[0][0] if edges[0][0] in ends or not ends else min(ends)], None
    while True:
        more = [q for q in near[row[-1]] if q != last and q not in row]
        if not more:
            break
        last = row[-1]
        row.append(more[0])
    if len(ends) != 2 or len(row) != len(near):
        raise FormError(tr("The edges must follow each other in one row."))
    return row


ft.TOOLS["Face"] = Tool(tr("Face"), [
    Need("points", tr("Corners", about="the points of a new face"), least=0, prompt=tr("Click the corners")),
    Need("edges", tr("Edge"), least=0, prompt=tr("Select an open edge")),
], [choice("mode", tr("Mode"), (tr("Simple"), tr("Edge"), tr("Chain"))), *form_snap.ROWS], _face, needs_cage=False,
    symmetric=False, handles=_with_the_mouse("Corners"), settle=form_snap.settle)  # fmt: skip


def _distance(cage, picks, values, context):
    """The arrow of Extrude's distance: from the middle of the first curve, the way it goes."""
    line, way = picks["curves"][0], None
    for one in (*picks["plane"], *picks["curves"]):
        if way is None and one.frame is not None:
            way = np.asarray(one.frame, dtype=float)[:, 3]
    points = np.asarray(line.points, dtype=float)
    return None if way is None else ((points.min(axis=0) + points.max(axis=0)) / 2.0, way)


def _extrude(cage, picks, values, context):
    made, way = [], None
    for one in (*picks["plane"], *picks["curves"]):  # (the plane picked, else the sketch's own)
        if way is None and one.frame is not None:
            way = np.asarray(one.frame, dtype=float)[:, 3]
    d, n = values["distance"], values["front_faces"]
    if values["direction"] == SYMMETRIC:
        sides = [(d / 2.0, values["angle"], n), (d / 2.0, values["angle"], n)]
    else:
        sides = [(d, values["angle"], n)]
        if values["direction"] == TWO_SIDES:
            sides.append((values["distance_2"], values["angle_2"], values["front_faces_2"]))
    for line in lines(picks["curves"]):
        normal = line.normal() if way is None else way
        made.append(create.extrude(line, sides, normal, values["faces"], _spacing(values),
                                   values["keep_creases"]))  # fmt: skip
    return _all(cage, made, values)


def _all(cage, made, values):
    new = made[0]
    for one in made[1:]:
        new = create.added(new, one)[0]
    return together(cage, new, values)


def _spacing(values):
    return values["spacing"].lower()


CREASES = check("keep_creases", tr("Keep Creases"), tip=tr("Corners of the curve stay sharp"))
TWO = {"shown": lambda v: v["direction"] == TWO_SIDES}
ft.TOOLS["Extrude"] = Tool(tr("Extrude"), [
    Need("curves", tr("Profile"), prompt=tr("Select sketch curves")),
    Need("plane", tr("Direction"), least=0, most=1, prompt=tr("Select a plane (optional)")),
], [
    SPACING, faces("faces", tr("Faces"), 8), choice("direction", tr("Direction"), (ONE_SIDE, TWO_SIDES, SYMMETRIC)),
    number("distance", tr("Distance"), 20.0, handle=_distance), number("angle", tr("Angle"), 0.0, "deg"), faces("front_faces", tr("Front Faces"), 2),
    number("distance_2", tr("Distance 2"), 20.0, **TWO), number("angle_2", tr("Angle 2"), 0.0, "deg", **TWO),
    Option("front_faces_2", tr("Front Faces 2"), "count", 2, low=1, high=create.MOST_FACES, **TWO), CREASES, OPERATION,
], _extrude, needs_cage=False, symmetric=False)  # fmt: skip


def _axis(picks):
    stand = np.asarray(picks["axis"][0].frame, dtype=float)
    return stand[:, 0], stand[:, 3]


def _revolve(cage, picks, values, context):
    origin, way = _axis(picks)
    whole = values["type"] == "Full"
    around = (
        {"circular": values["symmetric_faces"]}
        if whole and values["symmetry"] == "Circular"
        else None
    )
    made = [create.revolve(line, origin, way, 360.0 if whole else values["angle"], values["revolve_faces"],
                           values["faces"], _spacing(values), values["direction"] == SYMMETRIC,
                           values["keep_creases"], around) for line in lines(picks["curves"])]  # fmt: skip
    return _all(cage, made, values)


PART = {"shown": lambda v: v["type"] == "Angle"}
ft.TOOLS["Revolve"] = Tool(tr("Revolve"), [
    Need("curves", tr("Profile"), prompt=tr("Select sketch curves")), Need("axis", tr("Axis"), most=1, prompt=tr("Select an axis")),
], [
    choice("type", tr("Type"), (tr("Full", about="extent type: a full turn"), tr("Angle"))), number("angle", tr("Angle"), 90.0, "deg", **PART),
    choice("direction", tr("Direction"), (ONE_SIDE, SYMMETRIC), **PART),
    SPACING, faces("faces", tr("Faces"), 6), faces("revolve_faces", tr("Revolve Faces"), 8),
    choice("symmetry", tr("Symmetry"), (tr("None", about="no column, rule, symmetry, tolerance or material condition"), tr("Circular", about="symmetry: copies round an axis")), shown=lambda v: v["type"] == "Full"),
    count("symmetric_faces", tr("Symmetric Faces"), 4, 2, 200,
          shown=lambda v: v["type"] == "Full" and v["symmetry"] == "Circular"), CREASES, OPERATION,
], _revolve, needs_cage=False, symmetric=False)  # fmt: skip


def _box(picks, name, kind="curves"):
    """What lies in one box of the dialog (a box left empty may not be there)."""
    return (picks.get(name) or {}).get(kind) or []


def _sweep(cage, picks, values, context):
    path = lines(_box(picks, "path"))
    if len(path) != 1:
        raise FormError(tr("The path must be one row of curves that meet end to end."))
    made = [create.sweep(line, path[0], values["faces"], values["path_faces"], _spacing(values),
                         values["orientation"].lower(), values["distance"], values["keep_creases"])
            for line in lines(_box(picks, "profile"))]  # fmt: skip
    return _all(cage, made, values)


ft.TOOLS["Sweep"] = Tool(tr("Sweep"), [
    Need("curves", tr("Profile"), "profile", prompt=tr("Select sketch curves")),
    Need("curves", tr("Path"), "path", prompt=tr("Select the path")),
], [
    number("distance", tr("Distance"), 1.0, "", low=0.001, high=1.0, tip=tr("How much of the path: 1 is all of it")),
    choice("orientation", tr("Orientation"), (tr("Perpendicular", about="how a profile stands while it follows a path"), tr("Parallel", about="how a profile stands while it follows a path"))), SPACING,
    faces("faces", tr("Faces"), 8), faces("path_faces", tr("Path Faces"), 8), CREASES, OPERATION,
], _sweep, needs_cage=False, symmetric=False)  # fmt: skip


def _loft(cage, picks, values, context):
    profiles = lines(_box(picks, "profiles"))
    if len(profiles) < 2:
        raise FormError(tr("Pick at least two profiles."))
    ends = []
    for name, line, sign in (("start", profiles[0], 1), ("end", profiles[-1], -1)):
        way = line.normal() if values[name] == "Direction" else None
        if way is not None and not values["closed"]:
            other = profiles[1] if name == "start" else profiles[-2]
            step = (other.points.mean(axis=0) - line.points.mean(axis=0)) * sign
            ends.append((way if float(way @ step) > 0 else -way, values[name + "_weight"]))
        else:
            ends.append(None)
    rails = lines(_box(picks, "rails")) if _box(picks, "rails") else ()
    new = create.loft(profiles, values["faces"], values["length_faces"], values["closed"], _spacing(values),
                      tuple(ends), rails, values["keep_creases"])  # fmt: skip
    return together(cage, new, values)


def _weight(name, label):
    return number(name + "_weight", label, 1.0, "", low=0.01, high=10.0,
                  shown=lambda v: v[name] == "Direction")  # fmt: skip


ft.TOOLS["Loft"] = Tool(tr("Loft"), [
    Need("curves", tr("Profiles"), "profiles", least=2, prompt=tr("Select the profiles in their order")),
    Need("curves", tr("Rails"), "rails", least=0, prompt=tr("Select rails")),
], [
    choice("start", tr("First Profile"), (tr("Free", about="end of a loft: nothing holds its direction"), tr("Direction"))), _weight("start", tr("Start Weight")),
    choice("end", tr("Last Profile"), (tr("Free", about="end of a loft: nothing holds its direction"), tr("Direction"))), _weight("end", tr("End Weight")),
    check("closed", tr("Closed")), faces("length_faces", tr("Length Faces"), 4), SPACING, faces("faces", tr("Width Faces"), 8),
    CREASES, OPERATION,
], _loft, needs_cage=False, symmetric=False)  # fmt: skip


# -------------------------------------------------------------------- SYMMETRY


def _mirror_internal(cage, picks, values, context):
    one, two = (_box(picks, n, "faces")[0] for n in ("first face", "second face"))  # no-tr
    sides = [_box(picks, n, "edges") for n in ("first edge", "second edge")]  # no-tr
    edges = tuple(s[0] for s in sides) if all(sides) else None
    out = symmetry.mirror_internal(cage, one, two, edges)
    return out, {"faces": [one, two], "note": tr("Both sides move alike now.")}


def _faces_and_edges(first, second):
    return [
        Need("faces", first, "first face", most=1, prompt=tr("Select a face")),  # no-tr
        Need("faces", second, "second face", most=1, prompt=tr("Select its match")),  # no-tr
        Need("edges", tr("Edge (optional)"), "first edge", 0, 1, tr("Select an edge")),  # no-tr
        Need("edges", tr("Matching Edge"), "second edge", 0, 1, tr("Select its match")),  # no-tr
    ]


def _circular_internal(cage, picks, values, context):
    one, two = (_box(picks, n, "faces")[0] for n in ("first face", "second face"))  # no-tr
    sides = [_box(picks, n, "edges") for n in ("first edge", "second edge")]  # no-tr
    edges = tuple(s[0] for s in sides) if all(sides) else None
    out, number_ = symmetry.circular_internal(cage, one, two, edges)
    return out, {"faces": [one, two], "note": trn("{n} alike parts move together now.", "{n} alike parts move together now.", number_)}


ft.TOOLS["MirrorInternal"] = Tool(tr("Mirror - Internal"), _faces_and_edges(tr("First Face"), tr("Second Face")), [],
                                  _mirror_internal, symmetric=False)  # fmt: skip
ft.TOOLS["CircularInternal"] = Tool(tr("Circular - Internal"), _faces_and_edges(tr("Face"), tr("Next Alike Face")), [],
                                    _circular_internal, symmetric=False)  # fmt: skip
WELD = check("weld", tr("Weld", about="verb: join open edges that meet"), True, tip=tr("Open edges that meet become one"))
TOLERANCE = number("tolerance", tr("Weld Tolerance"), 0.1, low=0.0, shown=lambda v: v.get("weld", True))
BODIES = Need("bodies", tr("Bodies"), prompt=tr("Select form bodies"))


def _one_each(picks):
    return [body[0] for body in picks["bodies"]]


def _copied(out, welds):
    text = (
        trn("{n} point was welded.", "{n} points were welded.", welds)
        if welds
        else tr("Nothing touched: the copies are bodies of their own.")
    )
    return out, {"note": text}


def _mirror_duplicate(cage, picks, values, context):
    stand = np.asarray(picks["plane"][0].frame, dtype=float)
    return _copied(*symmetry.mirror_duplicate(cage, stand[:, 0], stand[:, 3], _one_each(picks),
                                              values["weld"], values["tolerance"]))  # fmt: skip


def _circular_duplicate(cage, picks, values, context):
    origin, way = _axis(picks)
    return _copied(*symmetry.circular_duplicate(cage, origin, way, values["quantity"], _one_each(picks),
                                                values["weld"], values["tolerance"]))  # fmt: skip


ft.TOOLS["MirrorDuplicate"] = Tool(
    tr("Mirror - Duplicate"), [BODIES, Need("plane", tr("Mirror Plane"), most=1, prompt=tr("Select a plane"))],
    [WELD, TOLERANCE], _mirror_duplicate, symmetric=False)  # fmt: skip
ft.TOOLS["CircularDuplicate"] = Tool(
    tr("Circular - Duplicate"), [BODIES, Need("axis", tr("Axis"), most=1, prompt=tr("Select an axis"))],
    [count("quantity", tr("Quantity"), 3, 2, symmetry.MOST), WELD, TOLERANCE], _circular_duplicate,
    symmetric=False)  # fmt: skip
ft.TOOLS["ClearSymmetry"] = Tool(
    tr("Clear Symmetry"), [BODIES], [],
    lambda cage, picks, values, context: (symmetry.clear(cage, _one_each(picks)),
                                          {"note": tr("The sides move on their own again.")}),
    symmetric=False)  # fmt: skip
ft.TOOLS["IsolateSymmetry"] = Tool(
    tr("Isolate Symmetry"),
    [Need(("faces", "edges", "points"), tr("Faces, Edges, Points"), prompt=tr("Select faces or edges"))], [],
    lambda cage, picks, values, context: (symmetry.isolate(cage, picks), {
        k: picks[k] for k in ("faces", "edges", "points")}), symmetric=False)  # fmt: skip


# -------------------------------------------------------------------- UTILITIES
def _on_bodies(cage, picks, work):
    """(cage with `work` done to the picked bodies, what work said). The others keep their numbers
    first."""
    pieces = cage.bodies()
    chosen = {f for body in picks["bodies"] for f in body}
    mine = [f for piece in pieces if set(piece) & chosen for f in piece]
    rest = sorted(set(range(len(cage.faces))) - set(mine))
    if not rest:
        return work(cage)
    made, said = work(symmetry._part(cage, sorted(mine)))
    return create.added(symmetry._part(cage, rest), made)[0], said


def _repair(cage, picks, values, context):
    if values["auto_repair"]:
        out, said = _on_bodies(cage, picks, lambda c: utilities.repair(c, values["tolerance"]))
        return out, {"note": tjoin(" ", said)}
    found = utilities.look(symmetry._part(cage, sorted({f for b in picks["bodies"] for f in b})))
    whole = utilities.look(cage, False)
    text = tjoin(", ", [
        trn("{n} star point", "{n} star points", len(found["stars"])),
        trn("{n} T point", "{n} T points", len(found["tees"])),
        trn("{n} open edge", "{n} open edges", len(found["free"])),
    ]) + "."  # fmt: skip
    stars, tees, crossings = (len(found[k]) for k in ("error stars", "error tees", "crossings"))  # no-tr
    wrong = []
    if stars:
        wrong.append(trn("{n} point where parts only touch", "{n} points where parts only touch", stars))
    if tees:
        wrong.append(trn("{n} T point off its edge", "{n} T points off their edge", tees))
    if crossings:
        wrong.append(trn("{n} face that goes through another", "{n} faces that go through another", crossings))
    text += " " + (tr("To repair: {faults}.", faults=tjoin(", ", wrong)) if wrong else tr("Nothing to repair."))
    shown = (
        sorted(set(whole["error stars"] + whole["error tees"])) or whole["stars"] + whole["tees"]
    )
    return cage, {"points": shown, "note": text}


ft.TOOLS["RepairBody"] = Tool(tr("Repair Body"), [BODIES], [
    check("auto_repair", tr("Auto Repair"), tip=tr("Not ticked: it only shows what there is")),
    number("tolerance", tr("Weld Tolerance"), 0.01, low=0.0, shown=lambda v: v["auto_repair"]),
], _repair, symmetric=False)  # fmt: skip


def _uniform(cage, picks, values, context):
    return utilities.uniform(cage, _one_each(picks), values["convert_t_points"]), {}


ft.TOOLS["MakeUniform"] = Tool(tr("Make Uniform"), [BODIES], [
    check("convert_t_points", tr("Convert T Points"), tip=tr("Lines that end inside go on to the far side")),
], _uniform, symmetric=False)  # fmt: skip


def _convert(cage, picks, values, context):
    from . import form_convert

    made, said = [], []
    for one in picks["models"]:
        if hasattr(one.shape, "Facets"):
            points, triangles = one.shape.Topology
            new, odd = utilities.from_mesh([tuple(p) for p in points], triangles,
                                           values["crease_angle"] if values["keep_creases"] else None)  # fmt: skip
            if odd:
                said.append(trn("{n} face is not four-cornered.", "{n} faces are not four-cornered.", odd))
        else:
            new, found = form_convert.from_shape(one.shape, None, values["tolerance"] or None)
            said.append(found["note"])
        made.append(new)
    alone = {}
    for one in picks["model faces"]:
        alone.setdefault(one.name, []).append(one)
    for some in alone.values():
        import Part

        spacing = (values["length_faces"], values["width_faces"]) if values["by_number"] else None
        shape = (
            some[0].shape
            if len(some) == 1
            else Part.makeShell([f for o in some for f in o.shape.Faces])
        )
        new, found = form_convert.from_shape(shape, None, values["tolerance"] or None, spacing)
        said.append(found["note"])
        made.append(new)
    if not made:
        raise FormError(tr("Pick faces of a body, a body or a mesh."))
    out, after = _all(cage, made, dict(values, operation=NEW))
    return out, dict(after, note=tjoin(" ", dict.fromkeys(said)))


ft.TOOLS["Convert"] = Tool(tr("Convert"), [
    Need(("model faces", "models"), tr("Faces or Bodies"), "from", prompt=tr("Select faces or a body")),  # no-tr
], [
    number("tolerance", tr("Tolerance"), 0.0, low=0.0, tip=tr("How far the form may lie from the body; 0: by its size")),
    check("by_number", tr("Set the number of faces"), tip=tr("For one face with four sides")),
    faces("length_faces", tr("Length Faces"), 4), faces("width_faces", tr("Width Faces"), 4),
    check("keep_creases", tr("Keep a mesh's sharp edges")),
    number("crease_angle", tr("Sharp from"), 40.0, "deg", low=1.0, high=179.0, shown=lambda v: v["keep_creases"]),
], _convert, needs_cage=False, symmetric=False)  # fmt: skip
for _name in ("length_faces", "width_faces"):
    next(o for o in ft.TOOLS["Convert"].options if o.name == _name).shown = lambda v: v["by_number"]
