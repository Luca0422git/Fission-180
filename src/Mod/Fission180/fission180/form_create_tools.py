# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the CREATE, SYMMETRY and UTILITIES entries of form_tools (no Qt, no FreeCAD): which boxes and
rows each dialog has, and the call into form_create, form_pipe, form_symmetry and form_utilities.

A primitive lies on the picked plane: X and Y count from the plane's origin along its axes (`axes`:
level lines run along the first one), as a sketch on it would."""

import math

import numpy as np

from . import form_cage as fc, form_create as create, form_pipe, form_symmetry as symmetry
from . import form_tools as ft, form_utilities as utilities
from .form_tools import Need, Option, Tool, check, choice, count, number

FormError = fc.FormError
NEW, JOIN = "New Body", "Join"
ONE_SIDE, TWO_SIDES, SYMMETRIC = "One Side", "Two Sides", "Symmetric"
SPACING = choice("spacing", "Spacing", ("Uniform", "Curvature"),
                 tip="Curvature: more faces where the curve bends")  # fmt: skip
OPERATION = choice("operation", "Operation", (NEW, JOIN),
                   tip="Join welds open edges to those of the form that they touch")  # fmt: skip


# -------------------------------------------------------------------- shared
def axes(normal):
    """(x, normal) of a plane's own axes: x is level, and along X on a level plane."""
    normal = create._unit(normal)
    if abs(normal[2]) > 1 - 1e-9:
        return np.array([1.0, 0.0, 0.0]), normal
    return create._unit(np.cross((0.0, 0.0, 1.0), normal)), normal


def frame(picks, x=0.0, y=0.0):
    """The 4 x 4 matrix of the picked plane (none: XY), moved by x, y on it."""
    origin, normal = np.zeros(3), np.array([0.0, 0.0, 1.0])
    if picks["plane"]:
        points = np.asarray(picks["plane"][0].points, dtype=float)
        origin, normal = points[0], points[1] - points[0]
    along, normal = axes(normal)
    return create.turned_matrix(origin + x * along + y * np.cross(normal, along), along, normal)


def lines(curves):
    """The picked curves as form_create.Lines, those that meet end to end as one."""
    found = []
    for one in curves:
        points = np.asarray(one.points, dtype=float).reshape(-1, 3)
        if one.closed and len(points) > 1 and np.linalg.norm(points[0] - points[-1]) < 1e-7:
            points = points[:-1]
        found.append(create.Line(points, corners(points, one.closed), one.closed))
    if not found:
        raise FormError("Pick the curves first.")
    size = max(float(np.ptp(np.vstack([line.points for line in found]), axis=0).max()), 1e-3)
    return form_pipe._chains(found, 1e-5 * size)[0]


def corners(points, closed):
    """The numbers of the places where a row of points turns by more than 15 degrees at once."""
    steps = np.diff(np.vstack([points, points[:1]]) if closed else points, axis=0)
    ways = steps / np.maximum(np.linalg.norm(steps, axis=1), 1e-300)[:, None]
    turn = np.einsum("ij,ij->i", ways, np.roll(ways, -1, axis=0))
    sharp = [k + 1 for k in np.nonzero(turn[:-1] < math.cos(math.radians(15)))[0].tolist()]
    if closed and turn[-1] < math.cos(math.radians(15)):
        sharp = [0] + sharp
    return sharp


def together(cage, new, values):
    """The new shape beside the form's others, or joined to them; picked after it: its faces."""
    n = len(cage.faces)
    if values.get("operation") == JOIN and n:
        out = create.joined(cage, new)
        if len(out.bodies()) > len(cage.bodies()):
            raise FormError(
                "The new shape does not touch an open edge of the form. Choose New Body."
            )
        return out, {"faces": list(range(n, len(out.faces)))}
    return ft.join(cage, new), {"faces": list(range(n, n + len(new.faces)))}


def symmetry_rows(circular=True):
    kinds = ("None", "Mirror", "Circular") if circular else ("None", "Mirror")
    rows = [choice("symmetry", "Symmetry", kinds)]
    rows += [check(name + " symmetry", name.capitalize() + " Symmetry", name == "length",
                   shown=lambda v: v["symmetry"] == "Mirror") for name in ("length", "width", "height")]  # fmt: skip
    if circular:
        rows.append(count("symmetric faces", "Symmetric Faces", 4, 2, 200,
                          shown=lambda v: v["symmetry"] == "Circular"))  # fmt: skip
    return rows


def wanted(values):
    if values["symmetry"] == "Circular":
        return {"circular": values["symmetric faces"]}
    if values["symmetry"] == "Mirror":
        return {name: values[name + " symmetry"] for name in ("length", "width", "height")}
    return None


def size(name, label, default, **more):
    return number(name, label, default, **more)


def faces(name, label, default, low=1):
    return count(name, label, default, low, create.MOST_FACES)


PLACE = [number("x", "X", 0.0, tip="Its middle on the plane"), number("y", "Y", 0.0)]
PLANE = Need("plane", "Plane", most=1, prompt="Select a plane or a flat face")
DIRECTION = choice("direction", "Direction", (ONE_SIDE, SYMMETRIC))


def _primitive(key, title, options, make, circular=True):
    def run(cage, picks, values, context):
        new = make(values, wanted(values))
        return together(cage, create.place(new, frame(picks, values["x"], values["y"])), values)

    rows = PLACE + options + symmetry_rows(circular) + [OPERATION]
    ft.TOOLS[key] = Tool(title, [PLANE], rows, run, needs_cage=False, symmetric=False)


def _way(values):
    return "symmetric" if values["direction"] == SYMMETRIC else "one_side"


_primitive("Box", "Box", [
    size("length", "Length", 40.0), faces("length faces", "Length Faces", 2),
    size("width", "Width", 40.0), faces("width faces", "Width Faces", 2),
    size("height", "Height", 20.0), faces("height faces", "Height Faces", 2), DIRECTION,
], lambda v, s: create.box(v["length"], v["width"], v["height"],
                           (v["length faces"], v["width faces"], v["height faces"]), _way(v), s),
    circular=False)  # fmt: skip
_primitive("Plane", "Plane", [
    size("length", "Length", 40.0), faces("length faces", "Length Faces", 2),
    size("width", "Width", 40.0), faces("width faces", "Width Faces", 2),
], lambda v, s: create.plane(v["length"], v["width"], (v["length faces"], v["width faces"]),
                             s and dict(s, height=False)), circular=False)  # fmt: skip
_primitive("Cylinder", "Cylinder", [
    size("diameter", "Diameter", 40.0), faces("diameter faces", "Diameter Faces", 8, 3),
    size("height", "Height", 40.0), faces("height faces", "Height Faces", 4), DIRECTION,
], lambda v, s: create.cylinder(v["diameter"], v["height"], (v["diameter faces"], v["height faces"]),
                                _way(v), symmetry=s))  # fmt: skip
_primitive("Sphere", "Sphere", [
    size("diameter", "Diameter", 40.0), faces("longitude faces", "Longitude Faces", 8, 3),
    faces("latitude faces", "Latitude Faces", 8, 2),
], lambda v, s: create.sphere(v["diameter"], (v["longitude faces"], v["latitude faces"]), s))  # fmt: skip
_primitive("Torus", "Torus", [
    size("diameter 1", "Diameter 1", 40.0), faces("diameter 1 faces", "Diameter 1 Faces", 8, 3),
    size("diameter 2", "Diameter 2", 10.0), faces("diameter 2 faces", "Diameter 2 Faces", 8, 3),
], lambda v, s: create.torus(v["diameter 1"], v["diameter 2"],
                             (v["diameter 1 faces"], v["diameter 2 faces"]), s))  # fmt: skip
_primitive("Quadball", "Quadball", [
    size("diameter", "Diameter", 40.0), faces("span faces", "Span Faces", 2),
], lambda v, s: create.quadball(v["diameter"], v["span faces"], s))  # fmt: skip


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
                    (line.points[-1], values["end diameter"]),
                ]
    new = form_pipe.pipe(found, values["diameter"], values["segments"] or None, ends[values["end type"]],
                         sections)  # fmt: skip
    return together(cage, new, values)


ft.TOOLS["Pipe"] = Tool("Pipe", [Need("curves", "Path", prompt="Select sketch lines, curves or edges")], [
    size("diameter", "Diameter", 10.0),
    check("taper", "Another diameter at the end"),
    size("end diameter", "End Diameter", 10.0, shown=lambda v: v["taper"]),
    choice("end type", "End Type", ("Open", "Square", "Spike")),
    count("segments", "Segments", 0, 0, create.MOST_FACES, tip="Faces along each line; 0: as it bends"),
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
        raise FormError("Pick an open edge first.")
    if mode == "Edge":
        if len(corners_) != 2:
            raise FormError("Click the two other corners.")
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
        raise FormError("Click %d corners, one beside each point of the edges." % len(row))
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
        raise FormError("The edges must follow each other in one row.")
    return row


ft.TOOLS["Face"] = Tool("Face", [
    Need("edges", "Edge", least=0, prompt="Select an open edge, or click the corners"),
    Need("points", "Corners", least=0, prompt="Click the corners"),
], [choice("mode", "Mode", ("Simple", "Edge", "Chain"))], _face, needs_cage=False, symmetric=False)  # fmt: skip


def _extrude(cage, picks, values, context):
    made, way = [], None
    if picks["plane"]:
        points = np.asarray(picks["plane"][0].points, dtype=float)
        way = points[1] - points[0]
    d, n = values["distance"], values["front faces"]
    if values["direction"] == SYMMETRIC:
        sides = [(d / 2.0, values["angle"], n), (d / 2.0, values["angle"], n)]
    else:
        sides = [(d, values["angle"], n)]
        if values["direction"] == TWO_SIDES:
            sides.append((values["distance 2"], values["angle 2"], values["front faces 2"]))
    for line in lines(picks["curves"]):
        normal = line.normal() if way is None else way
        if normal is not None:  # (the way the plane looks, not the way the line was drawn)
            k = int(np.argmax(abs(np.round(normal, 9))))
            normal = -normal if way is None and normal[k] < 0 else normal
        made.append(create.extrude(line, sides, normal, values["faces"], _spacing(values),
                                   values["keep creases"]))  # fmt: skip
    return _all(cage, made, values)


def _all(cage, made, values):
    new = made[0]
    for one in made[1:]:
        new = create.added(new, one)[0]
    return together(cage, new, values)


def _spacing(values):
    return values["spacing"].lower()


CREASES = check("keep creases", "Keep Creases", tip="Corners of the curve stay sharp")
TWO = {"shown": lambda v: v["direction"] == TWO_SIDES}
ft.TOOLS["Extrude"] = Tool("Extrude", [
    Need("curves", "Profile", prompt="Select sketch curves"),
    Need("plane", "Direction", least=0, most=1, prompt="Select a plane the shape leaves (a straight line needs it)"),
], [
    SPACING, faces("faces", "Faces", 8), choice("direction", "Direction", (ONE_SIDE, TWO_SIDES, SYMMETRIC)),
    number("distance", "Distance", 20.0), number("angle", "Angle", 0.0, "deg"), faces("front faces", "Front Faces", 2),
    number("distance 2", "Distance 2", 20.0, **TWO), number("angle 2", "Angle 2", 0.0, "deg", **TWO),
    Option("front faces 2", "Front Faces 2", "count", 2, low=1, high=create.MOST_FACES, **TWO), CREASES, OPERATION,
], _extrude, needs_cage=False, symmetric=False)  # fmt: skip


def _axis(picks):
    points = np.asarray(picks["axis"][0].points, dtype=float)
    return points[0], points[1] - points[0]


def _revolve(cage, picks, values, context):
    origin, way = _axis(picks)
    whole = values["type"] == "Full"
    around = (
        {"circular": values["symmetric faces"]}
        if whole and values["symmetry"] == "Circular"
        else None
    )
    made = [create.revolve(line, origin, way, 360.0 if whole else values["angle"], values["revolve faces"],
                           values["faces"], _spacing(values), values["direction"] == SYMMETRIC,
                           values["keep creases"], around) for line in lines(picks["curves"])]  # fmt: skip
    return _all(cage, made, values)


PART = {"shown": lambda v: v["type"] == "Angle"}
ft.TOOLS["Revolve"] = Tool("Revolve", [
    Need("curves", "Profile", prompt="Select sketch curves"), Need("axis", "Axis", most=1, prompt="Select an axis"),
], [
    choice("type", "Type", ("Full", "Angle")), number("angle", "Angle", 90.0, "deg", **PART),
    choice("direction", "Direction", (ONE_SIDE, SYMMETRIC), **PART),
    SPACING, faces("faces", "Faces", 6), faces("revolve faces", "Revolve Faces", 8),
    choice("symmetry", "Symmetry", ("None", "Circular"), shown=lambda v: v["type"] == "Full"),
    count("symmetric faces", "Symmetric Faces", 4, 2, 200,
          shown=lambda v: v["type"] == "Full" and v["symmetry"] == "Circular"), CREASES, OPERATION,
], _revolve, needs_cage=False, symmetric=False)  # fmt: skip


def _box(picks, name, kind="curves"):
    """What lies in one box of the dialog (a box left empty may not be there)."""
    return (picks.get(name) or {}).get(kind) or []


def _sweep(cage, picks, values, context):
    path = lines(_box(picks, "path"))
    if len(path) != 1:
        raise FormError("The path must be one row of curves that meet end to end.")
    made = [create.sweep(line, path[0], values["faces"], values["path faces"], _spacing(values),
                         values["orientation"].lower(), values["distance"], values["keep creases"])
            for line in lines(_box(picks, "profile"))]  # fmt: skip
    return _all(cage, made, values)


ft.TOOLS["Sweep"] = Tool("Sweep", [
    Need("curves", "Profile", "profile", prompt="Select sketch curves"),
    Need("curves", "Path", "path", prompt="Select the path"),
], [
    number("distance", "Distance", 1.0, "", low=0.001, high=1.0, tip="How much of the path: 1 is all of it"),
    choice("orientation", "Orientation", ("Perpendicular", "Parallel")), SPACING,
    faces("faces", "Faces", 8), faces("path faces", "Path Faces", 8), CREASES, OPERATION,
], _sweep, needs_cage=False, symmetric=False)  # fmt: skip


def _loft(cage, picks, values, context):
    profiles = lines(_box(picks, "profiles"))
    if len(profiles) < 2:
        raise FormError("Pick at least two profiles.")
    ends = []
    for name, line, sign in (("start", profiles[0], 1), ("end", profiles[-1], -1)):
        way = line.normal() if values[name] == "Direction" else None
        if way is not None and not values["closed"]:
            other = profiles[1] if name == "start" else profiles[-2]
            step = (other.points.mean(axis=0) - line.points.mean(axis=0)) * sign
            ends.append((way if float(way @ step) > 0 else -way, values[name + " weight"]))
        else:
            ends.append(None)
    rails = lines(_box(picks, "rails")) if _box(picks, "rails") else ()
    new = create.loft(profiles, values["faces"], values["length faces"], values["closed"], _spacing(values),
                      tuple(ends), rails, values["keep creases"])  # fmt: skip
    return together(cage, new, values)


def _weight(name):
    return number(name + " weight", name.capitalize() + " Weight", 1.0, "", low=0.01, high=10.0,
                  shown=lambda v: v[name] == "Direction")  # fmt: skip


ft.TOOLS["Loft"] = Tool("Loft", [
    Need("curves", "Profiles", "profiles", least=2, prompt="Select the profiles in their order"),
    Need("curves", "Rails", "rails", least=0, prompt="Select rails"),
], [
    choice("start", "First Profile", ("Free", "Direction")), _weight("start"),
    choice("end", "Last Profile", ("Free", "Direction")), _weight("end"),
    check("closed", "Closed"), faces("length faces", "Length Faces", 4), SPACING, faces("faces", "Width Faces", 8),
    CREASES, OPERATION,
], _loft, needs_cage=False, symmetric=False)  # fmt: skip


# -------------------------------------------------------------------- SYMMETRY


def _mirror_internal(cage, picks, values, context):
    one, two = (_box(picks, n, "faces")[0] for n in ("first face", "second face"))
    sides = [_box(picks, n, "edges") for n in ("first edge", "second edge")]
    edges = tuple(s[0] for s in sides) if all(sides) else None
    out = symmetry.mirror_internal(cage, one, two, edges)
    return out, {"faces": [one, two], "note": "Both sides move alike now."}


def _faces_and_edges(first, second):
    return [
        Need("faces", first, "first face", most=1, prompt="Select a face"),
        Need("faces", second, "second face", most=1, prompt="Select the face that matches it"),
        Need("edges", "Edge (optional)", "first edge", 0, 1, "Select an edge of the first face"),
        Need("edges", "Matching Edge", "second edge", 0, 1, "Select the edge that matches it"),
    ]


def _circular_internal(cage, picks, values, context):
    one, two = (_box(picks, n, "faces")[0] for n in ("first face", "second face"))
    sides = [_box(picks, n, "edges") for n in ("first edge", "second edge")]
    edges = tuple(s[0] for s in sides) if all(sides) else None
    out, number_ = symmetry.circular_internal(cage, one, two, edges)
    return out, {"faces": [one, two], "note": "%d alike parts move together now." % number_}


ft.TOOLS["MirrorInternal"] = Tool("Mirror - Internal", _faces_and_edges("First Face", "Second Face"), [],
                                  _mirror_internal, symmetric=False)  # fmt: skip
ft.TOOLS["CircularInternal"] = Tool("Circular - Internal", _faces_and_edges("Face", "Next Alike Face"), [],
                                    _circular_internal, symmetric=False)  # fmt: skip
WELD = check("weld", "Weld", True, tip="Open edges that meet become one")
TOLERANCE = number("tolerance", "Weld Tolerance", 0.1, low=0.0, shown=lambda v: v.get("weld", True))
BODIES = Need("bodies", "Bodies", prompt="Select form bodies")


def _one_each(picks):
    return [body[0] for body in picks["bodies"]]


def _copied(out, welds):
    text = (
        "%d points were welded." % welds
        if welds
        else "Nothing touched: the copies are bodies of their own."
    )
    return out, {"note": text}


def _mirror_duplicate(cage, picks, values, context):
    points = np.asarray(picks["plane"][0].points, dtype=float)
    return _copied(*symmetry.mirror_duplicate(cage, points[0], points[1] - points[0], _one_each(picks),
                                              values["weld"], values["tolerance"]))  # fmt: skip


def _circular_duplicate(cage, picks, values, context):
    origin, way = _axis(picks)
    return _copied(*symmetry.circular_duplicate(cage, origin, way, values["quantity"], _one_each(picks),
                                                values["weld"], values["tolerance"]))  # fmt: skip


ft.TOOLS["MirrorDuplicate"] = Tool(
    "Mirror - Duplicate", [BODIES, Need("plane", "Mirror Plane", most=1, prompt="Select a plane")],
    [WELD, TOLERANCE], _mirror_duplicate, symmetric=False)  # fmt: skip
ft.TOOLS["CircularDuplicate"] = Tool(
    "Circular - Duplicate", [BODIES, Need("axis", "Axis", most=1, prompt="Select an axis")],
    [count("quantity", "Quantity", 3, 2, symmetry.MOST), WELD, TOLERANCE], _circular_duplicate,
    symmetric=False)  # fmt: skip
ft.TOOLS["ClearSymmetry"] = Tool(
    "Clear Symmetry", [BODIES], [],
    lambda cage, picks, values, context: (symmetry.clear(cage, _one_each(picks)),
                                          {"note": "The sides move on their own again."}),
    symmetric=False)  # fmt: skip
ft.TOOLS["IsolateSymmetry"] = Tool(
    "Isolate Symmetry",
    [Need(("faces", "edges", "points"), "Faces, Edges, Points", prompt="Select what leaves the symmetry")], [],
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
    if values["auto repair"]:
        out, said = _on_bodies(cage, picks, lambda c: utilities.repair(c, values["tolerance"]))
        return out, {"note": " ".join(said)}
    found = utilities.look(symmetry._part(cage, sorted({f for b in picks["bodies"] for f in b})))
    whole = utilities.look(cage, False)
    text = "%d star points, %d T points, %d open edges." % tuple(
        len(found[k]) for k in ("stars", "tees", "free")
    )
    wrong = ["%d %s" % (len(found[k]), what) for k, what in (
        ("error stars", "points where parts only touch"), ("error tees", "T points off their edge"),
        ("crossings", "faces that go through another")) if found[k]]  # fmt: skip
    text += " To repair: %s." % ", ".join(wrong) if wrong else " Nothing to repair."
    shown = (
        sorted(set(whole["error stars"] + whole["error tees"])) or whole["stars"] + whole["tees"]
    )
    return cage, {"points": shown, "note": text}


ft.TOOLS["RepairBody"] = Tool("Repair Body", [BODIES], [
    check("auto repair", "Auto Repair", tip="Not ticked: it only shows what there is"),
    number("tolerance", "Weld Tolerance", 0.01, low=0.0, shown=lambda v: v["auto repair"]),
], _repair, symmetric=False)  # fmt: skip


def _uniform(cage, picks, values, context):
    return utilities.uniform(cage, _one_each(picks), values["convert t points"]), {}


ft.TOOLS["MakeUniform"] = Tool("Make Uniform", [BODIES], [
    check("convert t points", "Convert T Points", tip="Lines that end inside go on to the far side"),
], _uniform, symmetric=False)  # fmt: skip


def _convert(cage, picks, values, context):
    from . import form_convert

    made, said = [], []
    for one in picks["models"]:
        if hasattr(one.shape, "Facets"):
            points, triangles = one.shape.Topology
            new, odd = utilities.from_mesh([tuple(p) for p in points], triangles,
                                           values["crease angle"] if values["keep creases"] else None)  # fmt: skip
            if odd:
                said.append("%d faces are not four-cornered." % odd)
        else:
            new, found = form_convert.from_shape(one.shape, None, values["tolerance"] or None)
            said.append(found["note"])
        made.append(new)
    alone = {}
    for one in picks["model faces"]:
        alone.setdefault(one.name, []).append(one)
    for some in alone.values():
        import Part

        spacing = (values["length faces"], values["width faces"]) if values["by number"] else None
        shape = (
            some[0].shape
            if len(some) == 1
            else Part.makeShell([f for o in some for f in o.shape.Faces])
        )
        new, found = form_convert.from_shape(shape, None, values["tolerance"] or None, spacing)
        said.append(found["note"])
        made.append(new)
    if not made:
        raise FormError("Pick faces of a body, a body or a mesh.")
    out, after = _all(cage, made, dict(values, operation=NEW))
    return out, dict(after, note=" ".join(dict.fromkeys(said)))


ft.TOOLS["Convert"] = Tool("Convert", [
    Need(("model faces", "models"), "Faces or Bodies", "from", prompt="Select faces of a body, a body or a mesh"),
], [
    number("tolerance", "Tolerance", 0.0, low=0.0, tip="How far the form may lie from the body; 0: by its size"),
    check("by number", "Set the number of faces", tip="For one face with four sides"),
    faces("length faces", "Length Faces", 4), faces("width faces", "Width Faces", 4),
    check("keep creases", "Keep a mesh's sharp edges"),
    number("crease angle", "Sharp from", 40.0, "deg", low=1.0, high=179.0, shown=lambda v: v["keep creases"]),
], _convert, needs_cage=False, symmetric=False)  # fmt: skip
for _name in ("length faces", "width faces"):
    next(o for o in ft.TOOLS["Convert"].options if o.name == _name).shown = lambda v: v["by number"]
