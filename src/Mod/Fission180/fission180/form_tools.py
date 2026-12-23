# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the registry every tool of the FORM tab plugs into (no Qt, no FreeCAD).

A tool is one entry; the dialog, the live preview, OK, Cancel, Undo and the AI connector come from
it (form_ui):

    from . import form_tools as ft

    def _crease(cage, picks, values, context):
        return crease(cage, picks["edges"]), {"edges": picks["edges"]}

    ft.TOOLS["Crease"] = ft.Tool("Crease", ["edges"], [], _crease)

Write such lines at the end of your own form_*.py: load() imports every form_*.py of the package
that is no window code (_ui, _view, _pick), so nothing else has to know your file. The names
(TOOLS' keys) are ENTRIES' below; an entry of the ribbon without a tool says that it is not there yet.

run(cage, picks, values, context) -> Cage, or (Cage, after)
    cage     the whole visit's cage: ALL the form bodies of the visit are pieces of this one Cage
             (cage.bodies()), so Bridge or Weld between two bodies is nothing special. Never change
             it, return a new one. A tool that makes a body returns join(cage, new_cage).
    picks    {"points": [...], "edges": [(a, b), ...], "faces": [...], "bodies": [[face, ...], ...],
             "curves": [Outside, ...], ...}: every kind of KINDS is always there, in the order it was
             picked, over all boxes of the dialog. A box with a name of its own (Need(name=...)) is
             there too: picks["side one"] is such a dict of that box alone.
    values   {option's name: value}: lengths in mm, angles in degrees, counts as int.
    context  a Context.
    after    {"points", "edges", "faces"}: what is picked afterwards, numbers of the NEW cage;
             "note": a sentence for the dialog (how many were made, what was left out); "paint": (places
             -> colours, the faces they are for): colours for the preview; "covers": names of bodies
             that would hide the result: out of sight meanwhile, and after OK.
    What cannot be done raises form_cage.FormError with a sentence a person understands: the dialog
    shows it and keeps the last good picture. run is called on every change of a value or a pick,
    always with the cage from before the dialog, so it has to be quick and must not remember."""

import importlib
import os

from . import form_cage as fc

# What a selection box takes. The first four are the form's own; the others are outside it (Outside).
OWN_KINDS = ("points", "edges", "faces", "bodies")
KINDS = OWN_KINDS + (
    "curves",  # a sketch's curve, or an edge of a solid or surface body
    "model faces",  # a face of a solid or surface body
    "models",  # a whole solid, surface or mesh body
    "plane",  # a flat face, a construction plane or an origin plane
    "axis",  # a straight edge, a sketch line, a construction axis or an origin axis
)
ALIASES = {"body": "bodies", "sketch curves": "curves", "vertices": "points"}

TOOLS = {}


class Need:
    """One selection box. kinds: one of KINDS or several. name: how `run` finds this box alone
    (needed with two boxes of the same kind). least / most: how many picks make it full. chain: for
    curves: a click takes all curves joined to the one clicked (True), that one alone (False), or as
    the option of this name says (a string: Fusion's Chain Selection). prompt: the words in the box
    while it is empty. shown(values): whether the box is there for these values (None: always)."""

    def __init__(self, kinds, label=None, name=None, least=1, most=None, prompt=None, chain=True,
                 shown=None):  # fmt: skip
        kinds = (kinds,) if isinstance(kinds, str) else tuple(kinds)
        self.kinds = tuple(ALIASES.get(k, k) for k in kinds)
        wrong = [k for k in self.kinds if k not in KINDS]
        if wrong or not self.kinds:
            raise ValueError("no such kind to pick: %s" % ", ".join(wrong))
        self.name = name or " or ".join(self.kinds)
        self.label = label or self.name.capitalize()
        self.least, self.most, self.chain = int(least), most, chain
        self.prompt = prompt or "Select " + " or ".join(self.kinds)
        self.shown = shown

    def is_shown(self, values):
        return self.shown is None or bool(self.shown(values))

    def full(self, picks):
        return sum(len(picks.get(k, ())) for k in self.kinds) >= self.least


class Option:
    """One row of the dialog. kind: number, count, choice or check. shown(values): whether the row
    is there for these values (None: always). handle: a number's arrow in the 3D view: "arrow": on
    the picks, out of the surface; or a function (cage, picks, values, context) -> (origin, direction)
    in the form's coordinates (a third entry: how many mm 1 is, for a number that is a part of the way), or
    None (no arrow now). A tool with handles of another kind has Tool.handles."""

    def __init__(self, name, label, kind, default, unit="", choices=(), low=None, high=None,
                 shown=None, handle=None, tip=""):  # fmt: skip
        self.name, self.label, self.kind, self.default = name, label, kind, default
        self.unit, self.choices, self.low, self.high = unit, tuple(choices), low, high
        self.shown, self.handle, self.tip = shown, handle, tip

    def is_shown(self, values):
        return self.shown is None or bool(self.shown(values))

    def clean(self, value):
        """The value as `run` gets it; one that is none of this option's raises FormError."""
        if self.kind == "check":
            return bool(value)
        if self.kind == "choice":
            if value not in self.choices:
                raise fc.FormError("%s is one of: %s." % (self.label, ", ".join(self.choices)))
            return value
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise fc.FormError("%s needs a number." % self.label) from None
        if number != number or number in (float("inf"), float("-inf")):
            raise fc.FormError("%s needs a number." % self.label)
        if self.kind == "count":
            if number != int(number):
                raise fc.FormError("%s needs a whole number." % self.label)
            number = int(number)
        ends = " %s" % self.unit if self.unit else ""
        if self.low is not None and number < self.low:
            raise fc.FormError("%s has to be at least %g%s." % (self.label, self.low, ends))
        if self.high is not None and number > self.high:
            raise fc.FormError("%s can be at most %g%s." % (self.label, self.high, ends))
        return number


def number(name, label, default=0.0, unit="mm", **more):
    return Option(name, label, "number", float(default), unit=unit, **more)


def count(name, label, default=1, low=1, high=1000, **more):
    return Option(name, label, "count", int(default), low=low, high=high, **more)


def choice(name, label, choices, default=None, **more):
    return Option(name, label, "choice", default or choices[0], choices=choices, **more)


def check(name, label, default=False, **more):
    return Option(name, label, "check", bool(default), **more)


class Tool:
    """One tool. title: the dialog's. needs: its selection boxes (a string is a box of that kind).
    options: its rows. run: see above.
    begin(cage, picks, context) -> {option: value}: values worked out from the picks when they
        change, until the person sets that value (a size to start with).
    handles: a class (form_ui.Handles) for handles, clicks and drags of its own.
    needs_cage: False for a tool that makes a body out of nothing (Box): it opens on an empty form.
    changes: False for a tool that only looks (it leaves no undo step).
    symmetric: on a form with a symmetry the tool is done to every partner of the picks too
        (form_symmetry.apply, called here: `run` need not know). As a rule for a tool with one
        selection box; False for one that sees to it itself or has nothing to do with it (the
        SYMMETRY tools). vectors, places, matrices: the options that are a direction, a place or a
        move: they are turned with the partner.
    uneven(values) -> what to try instead when the result would not be alike on every side of a form with
        a symmetry ("" for the usual sentence).
    settle(cage before, cage after, values, context) -> cage: a last touch to the result, once, also
        with a symmetry (form_snap.settle).
    slow: what a tool that takes seconds is doing, in words: a small window says it, with a bar and Cancel
        (context.tick(0..1), which the tool calls now and then; what it raises ends the work). It has to remember
        its answer in context.kept: OK asks once more."""

    def __init__(self, title, needs, options, run, begin=None, handles=None, needs_cage=True,
                 changes=True, symmetric=None, vectors=(), places=(), matrices=(), settle=None, uneven=None,
                 slow=""):  # fmt: skip
        self.title, self.run, self.begin, self.handles = title, run, begin, handles
        self.settle, self.uneven, self.slow = settle, uneven, slow
        self.needs = [n if isinstance(n, Need) else Need(n) for n in needs]
        names = [n.name for n in self.needs]
        if len(set(names)) != len(names):
            raise ValueError("%s: two selection boxes have the same name" % title)
        self.options, self.needs_cage, self.changes = list(options), needs_cage, changes
        self.symmetric = len(self.needs) == 1 if symmetric is None else bool(symmetric)
        self.turned = {"vectors": vectors, "places": places, "matrices": matrices}

    def defaults(self):
        return {o.name: o.default for o in self.options}

    def waiting(self, boxes):
        """The first box that is not full, or None. boxes: {need's name: picks}."""
        for need in self.needs:
            if not need.full(boxes.get(need.name, {})):
                return need
        return None

    def __call__(self, cage, boxes, values=None, context=None):
        """Run it as the dialog and the AI connector do: (new cage, what is picked after). boxes:
        {need's name: {"edges": [...]}}, or one such dict of kinds when there is one box."""
        boxes = self._boxes(boxes)
        need = self.waiting(boxes)
        if need is not None:
            raise fc.FormError("%s: %s first." % (self.title, need.prompt[:1].lower() + need.prompt[1:]))
        whole = dict(self.defaults(), **(values or {}))
        unknown = sorted(set(whole) - {o.name for o in self.options})
        if unknown:
            raise fc.FormError("%s has no setting called %s." % (self.title, ", ".join(unknown)))
        for option in self.options:
            if option.is_shown(whole):
                whole[option.name] = option.clean(whole[option.name])
        context = context or Context()
        if cage.symmetry and self.symmetric:
            from . import form_symmetry

            try:
                given = form_symmetry.apply(lambda c, p, v: self.run(c, p, v, context), cage,
                                            together(boxes), whole, **self.turned)  # fmt: skip
            except form_symmetry.Uneven:
                better = self.uneven(whole) if self.uneven else ""
                if better:
                    raise fc.FormError(better) from None
                raise
        else:
            given = self.run(cage, together(boxes), whole, context)
        new, after = given if isinstance(given, tuple) else (given, {})
        if self.settle is not None:
            new = self.settle(cage, new, whole, context)
        return new, dict(empty_picks(), **(after or {}))

    def _boxes(self, given):
        given = dict(given or {})
        if self.needs and all(k in KINDS for k in given) and not any(
                isinstance(v, dict) for v in given.values()):  # fmt: skip
            if len(self.needs) == 1:
                return {self.needs[0].name: dict(empty_picks(), **given)}
            split = {}  # (each kind to the first box that takes it)
            for kind, picked in given.items():
                for need in self.needs:
                    if kind in need.kinds:
                        split.setdefault(need.name, empty_picks())[kind] = list(picked)
                        break
            return split
        return {name: dict(empty_picks(), **picks) for name, picks in given.items()}


class Context:
    """What a tool may ask besides the cage. doc: the FreeCAD document (None in tests). names: the
    form bodies' names, one for each of cage.bodies(). view: the way the person looks (a unit
    vector) or None. placement: where the form's own coordinates stand in the design (a FreeCAD
    Placement; None: they are the design's). kind: what the person sees of a point: "surface", or
    "control" in Box and Control Frame Display. kept: what form_modify read of the other bodies, for
    the next time. All places are in the form's own coordinates."""

    def __init__(self, doc=None, names=(), view=None, placement=None, kind="surface", kept=None):
        self.kind, self.kept = kind, {} if kept is None else kept
        self.doc, self.names, self.view, self.placement = doc, list(names), view, placement
        self.tick = None  # how far a slow tool is (Tool.slow)


class Outside:
    """Something picked outside the form (form_outside makes them), all in the form's coordinates.

    kind: one of KINDS. shape: its Part shape (a Mesh for a mesh body). label: how it is called.
    curves: points: the places along it, close enough together to read the curve from; corners: the
        numbers of the places where it has a corner; closed: it ends where it starts (the first
        place is not repeated); frame: the sketch's plane, or None.
    plane, axis, model faces that are flat: frame: a 3 x 4 array, the origin and three unit axes
        in its columns: X, Y and Z (a plane's normal, an axis' direction).
    name, sub: the object and its element in the document (sub "": all of it)."""

    def __init__(self, kind, shape=None, label="", points=(), corners=(), closed=False, frame=None,
                 name="", sub=""):  # fmt: skip
        self.kind, self.shape, self.label, self.points = kind, shape, label, points
        self.corners, self.closed, self.frame = tuple(corners), closed, frame
        self.name, self.sub = name, sub

    def __eq__(self, other):
        return isinstance(other, Outside) and (self.kind, self.name, self.sub) == (
            other.kind, other.name, other.sub)  # fmt: skip

    def __hash__(self):
        return hash((self.kind, self.name, self.sub))


def empty_picks():
    return {kind: [] for kind in KINDS}


def together(boxes):
    """`run`'s picks: every kind over all the boxes, and each box under its name."""
    out = empty_picks()
    for picks in boxes.values():
        for kind in KINDS:
            for one in picks.get(kind, ()):
                if one not in out[kind]:
                    out[kind].append(one)
    for name, picks in boxes.items():
        if name not in KINDS:
            out[name] = picks
    return out


# ---------------------------------------------------------------- several bodies in one cage
def join(*cages):
    """One cage with the bodies of all of them, the first one's numbers as they were: what a tool
    that makes a body returns."""
    points, faces, creases, corners, tees, frozen, symmetry, knots = [], [], [], [], {}, [], [], {}
    for cage in cages:
        n = len(points)
        points += cage.points.tolist()
        faces += [tuple(i + n for i in face) for face in cage.faces]
        creases += [(a + n, b + n) for a, b in cage.creases]
        corners += [i + n for i in cage.corners]
        tees.update({k + n: (a + n, b + n) for k, (a, b) in cage.tees.items()})
        frozen += [i + n for i in cage.frozen]
        symmetry += [s for s in cage.symmetry if s not in symmetry]
        knots.update({(a + n, b + n): k for (a, b), k in cage.knots.items()})
    return fc.Cage(points, faces, creases, corners, tees, frozen, symmetry, knots)


def part(cage, faces):
    """(the cage of these faces alone, {old point: new point}). Of the symmetries only those of the
    bodies these faces are of."""
    symmetry = cage.symmetry
    if symmetry:
        from . import form_symmetry

        wanted = set(faces)
        own = {k for one in form_symmetry.clusters(cage) if one.faces & wanted for k in one.entries}
        symmetry = [s for k, s in enumerate(symmetry) if k in own]
    keep = [cage.faces[f] for f in faces]
    used = {i for face in keep for i in face}
    used |= {p for p, (a, b) in cage.tees.items() if a in used and b in used}
    sides = {fc.edge(a, face[(i + 1) % len(face)]) for face in keep for i, a in enumerate(face)}
    alone = fc.Cage(
        cage.points, keep, [e for e in cage.creases if e in sides],
        [i for i in cage.corners if i in used],
        {k: v for k, v in cage.tees.items() if k in used and v in sides},
        [i for i in cage.frozen if i in used], symmetry,
        {e: k for e, k in cage.knots.items() if e in sides},
    )  # fmt: skip
    return fc.compact(alone)


# ---------------------------------------------------------------- the ribbon's entries
# (key, group, title, icon, tip), in Fusion's order. The command is "Fission180_Form" + key.
ENTRIES = (
    ("Box", "CREATE", "Box", "A box of clay: a rectangle on a plane, its height, faces along each side"),
    ("Plane", "CREATE", "Plane", "A flat sheet of clay on a plane"),
    ("Cylinder", "CREATE", "Cylinder", "A cylinder of clay, without its ends"),
    ("Sphere", "CREATE", "Sphere", "A ball of clay with two poles"),
    ("Torus", "CREATE", "Torus", "A ring of clay"),
    ("Quadball", "CREATE", "Quadball", "A ball of clay made of four-cornered faces only"),
    ("Pipe", "CREATE", "Pipe", "Clay along sketch lines, joined where they meet"),
    ("Face", "CREATE", "Face", "One face, corner by corner"),
    ("Extrude", "CREATE", "Extrude", "Clay from a sketch curve, straight along a distance"),
    ("Revolve", "CREATE", "Revolve", "Clay from a sketch curve turned about an axis"),
    ("Sweep", "CREATE", "Sweep", "Clay from a sketch curve along a path"),
    ("Loft", "CREATE", "Loft", "Clay through two or more sketch curves"),
    ("WrapMesh", "CREATE", "Wrap Mesh", "Clay laid around a scan and pulled onto it"),
    ("EditForm", "MODIFY", "Edit Form", "Push, pull, turn and scale faces, edges and points"),
    ("Sculpt", "MODIFY", "Sculpt", "Brushes for the clay: grab, inflate, smooth, flatten, pinch"),
    ("InsertEdge", "MODIFY", "Insert Edge", "A new edge beside the picked ones"),
    ("Subdivide", "MODIFY", "Subdivide", "The picked faces cut into smaller ones"),
    ("InsertPoint", "MODIFY", "Insert Point", "New points on edges, joined across the faces"),
    ("MergeEdge", "MODIFY", "Merge Edge", "Two open rims joined into one edge"),
    ("Bridge", "MODIFY", "Bridge", "Faces from one opening to another, or through a body"),
    ("FillHole", "MODIFY", "Fill Hole", "An open rim closed with faces"),
    ("EraseFill", "MODIFY", "Erase And Fill", "Faces or edges taken out and the gap closed"),
    ("WeldVertices", "MODIFY", "Weld Vertices", "Two or more points made one"),
    ("UnweldEdges", "MODIFY", "UnWeld Edges", "The faces on both sides of an edge taken apart"),
    ("Crease", "MODIFY", "Crease", "The picked edges made sharp"),
    ("UnCrease", "MODIFY", "UnCrease", "The picked edges made smooth again"),
    ("BevelEdge", "MODIFY", "Bevel Edge", "An edge replaced by two, with faces between them"),
    ("SlideEdge", "MODIFY", "Slide Edge", "An edge moved along the faces beside it"),
    ("Smooth", "MODIFY", "Smooth", "The picked points evened out"),
    ("Cylindrify", "MODIFY", "Cylindrify", "The picked faces made round about an axis"),
    ("Pull", "MODIFY", "Pull", "The picked points onto another body's surface"),
    ("Flatten", "MODIFY", "Flatten", "The picked points into one plane"),
    ("Straighten", "MODIFY", "Straighten", "The picked points into one line"),
    ("Match", "MODIFY", "Match", "An open rim onto a sketch curve or an edge"),
    ("Interpolate", "MODIFY", "Interpolate", "The surface through the points, or the points on it"),
    ("Thicken", "MODIFY", "Thicken", "A sheet of clay given a thickness"),
    ("Freeze", "MODIFY", "Freeze", "The picked edges and faces held where they are"),
    ("UnFreeze", "MODIFY", "UnFreeze", "Held edges and faces free again"),
    ("Delete", "MODIFY", "Delete", "The picked faces, edges or points taken out (Del)"),
    ("MirrorInternal", "SYMMETRY", "Mirror - Internal", "Two sides of one body move alike"),
    ("CircularInternal", "SYMMETRY", "Circular - Internal", "Equal parts about an axis move alike"),
    ("MirrorDuplicate", "SYMMETRY", "Mirror - Duplicate", "A mirrored copy that moves alike"),
    ("CircularDuplicate", "SYMMETRY", "Circular - Duplicate", "Copies about an axis that move alike"),
    ("ClearSymmetry", "SYMMETRY", "Clear Symmetry", "The sides move on their own again"),
    ("IsolateSymmetry", "SYMMETRY", "Isolate Symmetry", "The picked faces leave the symmetry"),
    ("DisplayMode", "UTILITIES", "Display Mode", "Box, Control Frame or Smooth (Alt+1, 2, 3)"),
    ("Analysis", "UTILITIES", "Clay Analysis", "Thin walls, tight bends or the distance from a mesh in colours"),
    ("RepairBody", "UTILITIES", "Repair Body", "Star points, T points and crossings found and put right"),
    ("MakeUniform", "UTILITIES", "Make Uniform", "Every face the same share of the surface"),
    ("Convert", "UTILITIES", "Convert", "Faces or meshes into clay, clay into a body"),
    ("BetterPerformance", "UTILITIES", "Enable Better Performance", "Quicker, less exact drawing"),
)  # fmt: skip
TITLES = {key: title for key, _group, title, _tip in ENTRIES}
# (these are the workspace's own work, not tools of the registry)
OWN = ("EditForm", "Sculpt", "Analysis", "DisplayMode", "BetterPerformance")


def missing():
    """The ribbon's entries nobody has plugged a tool into yet."""
    return [key for key, *_rest in ENTRIES if key not in TOOLS and key not in OWN]


_LOADED = {"done": False}
NOT_TOOLS = ("_ui.py", "_view.py", "_pick.py", "_edit.py", "_mouse.py", "_look.py", "_visit.py", "_draft.py",
             "_outside.py", "_tools.py", "_shell.py", "_shell_after.py")  # fmt: skip


def load(warn=None):
    """Import every module that may hold tools, once. One that cannot be imported is said and left out."""
    if _LOADED["done"]:
        return TOOLS
    _LOADED["done"] = True
    for name in sorted(os.listdir(os.path.dirname(os.path.abspath(__file__)))):
        if not name.startswith("form_") or not name.endswith(".py") or name.endswith(NOT_TOOLS):
            continue
        try:
            importlib.import_module("." + name[:-3], __package__)
        except Exception as exc:
            if warn is None:
                raise
            warn("Form: %s cannot be loaded: %s" % (name, exc))
    return TOOLS


# ---------------------------------------------------------------- the example: Crease, UnCrease
def crease(cage, edges, on=True):
    """The edges sharp (on) or smooth again. Picked afterwards: the same edges."""
    picked, there = {fc.edge(*e) for e in edges}, cage.edges()
    if not picked:
        raise fc.FormError("Select the edges first.")
    if any(e not in there for e in picked):
        raise fc.FormError("An edge that was picked is not there any more.")
    new = cage.copy()
    new.creases = new.creases | picked if on else new.creases - picked
    return new


def _crease(cage, picks, values, context):
    return crease(cage, picks["edges"]), {"edges": picks["edges"]}


def _uncrease(cage, picks, values, context):
    if not any(fc.edge(*e) in cage.creases for e in picks["edges"]):
        raise fc.FormError("None of these edges is a crease.")
    return crease(cage, picks["edges"], False), {"edges": picks["edges"]}


# (setdefault: a tool of the same name in its owner's file counts)
TOOLS.setdefault("Crease", Tool("Crease", ["edges"], [], _crease))
TOOLS.setdefault("UnCrease", Tool("UnCrease", ["edges"], [], _uncrease))


def _box(cage, picks, values, context):
    """A stand-in until form_create's Box is there: round the origin."""
    size = [values[k] for k in ("length", "width", "height")]
    new = fc.box(*size, [values[k] for k in ("length_faces", "width_faces", "height_faces")])
    first = len(cage.faces)
    return join(cage, new), {"faces": list(range(first, first + len(new.faces)))}


TOOLS.setdefault("Box", Tool(
    "Box", [],
    [number("length", "Length", 40, low=0.01), number("width", "Width", 40, low=0.01),
     number("height", "Height", 40, low=0.01), count("length_faces", "Length Faces", 2, high=100),
     count("width_faces", "Width Faces", 2, high=100),
     count("height_faces", "Height Faces", 2, high=100)],
    _box, needs_cage=False))  # fmt: skip
