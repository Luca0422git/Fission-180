# SPDX-License-Identifier: LGPL-2.1-or-later
"""A fillet or chamfer that OpenCASCADE never comes back from.

Some sizes send it round and round for ever, and FreeCAD with it: the whole of a rod's end at the rod's own radius, a
bevel that runs far past a free-form face, a round 0.001 mm beside the radius of the arc it runs along. There is no one
place in it where that happens and no telling beforehand which size it is: 5.0 mm never ends where 4.99 and 5.01 come
back. But nearly every blend is surely none of these (`harmless`): what it takes away lies on the two faces next to the
edge, and those bend less than it does. The others are tried in the program beside this one first (`made`,
tries_outside), and one that does not come back there does not fit. Where there is no such program (a headset) they are
made here, as they always were.

`harmless` is found by trying, not by proof: of 23,125 sizes on 900 made-up parts, most of them large, it vouches for
7,134, and none of the 33 without an end or with more than 4 s of work is among them. Of the sizes that fit it does not
vouch for one in seven: those take their own time twice, once.

A dialog has all of a size tried there in one question (`question`, `heard`, `told`), with its window alive. FreeCAD's
own Fillet and Chamfer steps are looked at in every recompute, right after what they stand on was computed (_Watch): one
that OpenCASCADE does not come back from is not computed, and is a step in error with the reason in words until its
size, or what it stands on, is another one. No GUI code."""

import contextlib
import json
import math

import FreeCAD as App

from . import blend, edge_faces, edge_kind, failed_steps, log, shape_read, tries_outside
from .i18n import known_text, tr

AT = (0.02, 0.2, 0.4, 0.6, 0.8, 0.98)  # the places of an edge that are looked at
SHARE = 0.95  # of the radius a face bends with, or of the way along the edge
FEW = 2  # at so many of the places a blend may land beside the face (a slanted end of an edge)
PATIENCE = [None]  # seconds of work, else as _patience says
_KNOWN = []  # [_Near] of the last parts, newest first


class _Side:
    """A face beside an edge."""

    def __init__(self, face):
        known = edge_faces.big(face)
        self.face = face
        self.surface = known.surface if known is not None else shape_read.of("Surface", "Face")(face)
        self.flat = self.surface.TypeId == "Part::GeomPlane"
        self.boxes = known.boxes() if known is not None else None

    def bend(self, point, into):
        """1 / radius of the face at `point`, in the direction `into`."""
        if self.flat:
            return 0.0
        u, v = self.surface.parameter(point)
        most, least = self.surface.curvature(u, v, "Max"), self.surface.curvature(u, v, "Min")
        if abs(most - least) < 1e-9:
            return abs(most)
        along, across = self.surface.curvatureDirections(u, v)
        return abs(most * into.dot(along) ** 2 + least * into.dot(across) ** 2)

    def holds(self, edge, start, point, bend):
        """Is `point`, on the way from `start` on `edge` into the face, on the face? (Beside it by what the face bends.)"""
        near = 1e-5 + 0.6 * bend * (point - start).Length ** 2
        if self.flat and self.boxes is not None and self._free(edge, start, point):
            return True
        import Part

        if self.boxes is None:
            u, v = self.surface.parameter(point)
            if (self.surface.value(u, v) - point).Length <= near and self.face.isPartOfDomain(u, v):
                return True
        return self.face.distToShape(Part.Vertex(point))[0] <= near

    def _free(self, edge, start, point):
        """No other edge of the face lies between the two points (a face with hundreds of edges)."""
        low = [min(a, b) for a, b in zip(start, point)]
        high = [max(a, b) for a, b in zip(start, point)]
        return not any(
            box[0] <= high[0]
            and low[0] <= box[1]
            and box[2] <= high[1]
            and low[1] <= box[3]
            and box[4] <= high[2]
            and low[2] <= box[5]
            and not other.isSame(edge)
            for other, box in self.boxes
        )


class _Near:
    """What lies next to a few edges of a part. (blend.ShapeInfo goes over all of the part first, which takes longer than
    many a fillet: a design with a hundred of them was computed a quarter slower.)"""

    def __init__(self, shape):
        self.shape = shape
        self._beside, self._sharp, self._chains, self._strips = {}, {}, {}, {}

    def beside(self, name):
        """(the edge, its faces, how it runs in each)"""
        if name not in self._beside:
            edge = blend.element(self.shape, name)
            faces = blend.faces_of(self.shape, edge) if edge is not None else []
            self._beside[name] = edge, faces, [blend.orientation_in(face, edge) for face in faces]
        return self._beside[name]

    def sharp(self, name):
        if name not in self._sharp:
            edge, faces, ways = self.beside(name)
            self._sharp[name] = edge is not None and blend.frame(self.shape, edge, faces, ways) is not None
        return self._sharp[name]

    def edge_name(self, edge):
        return "Edge%d" % edge_faces.edge_number(self.shape, edge)

    def chain(self, number):
        """It, and the numbers of the edges that go on from it smoothly: OpenCASCADE takes them along."""
        if number not in self._chains:
            name = "Edge%d" % number
            around = self.beside(name)[0].isClosed()  # (a whole circle ends nowhere)
            names = [name] if around else blend.tangent_chain(self, name)
            self._chains[number] = [int(name[4:]) for name in names]
        return self._chains[number]

    def strip(self, number):
        if number not in self._strips:
            self._strips[number] = _Strip(self.shape, *self.beside("Edge%d" % number))
        return self._strips[number]


class _Strip:
    """The two faces along an edge, for all sizes."""

    def __init__(self, shape, edge, faces, ways):
        self.edge, self.asked = edge, {}
        self.sides = [_Side(face) for face in faces]
        if all(side.flat for side in self.sides) and edge_kind.type_id(edge) == "Part::GeomLine":
            middle = blend.frame(shape, edge, faces, ways)
            first, last = edge.FirstParameter, edge.LastParameter
            self.frames = [
                middle and dict(middle, point=edge.valueAt(first + (last - first) * place)) for place in AT
            ]
        else:
            self.frames = [blend.frame(shape, edge, faces, ways, place) for place in AT]
        self.bends = [
            [side.bend(frame["point"], into) for side, into in zip(self.sides, frame["into"])] if frame else None
            for frame in self.frames
        ]

    def harmless(self, kind, a, b):
        key = (kind, round(a, 12), round(b, 12))
        if key not in self.asked:
            self.asked[key] = not self.why_not(kind, a, b)
        return self.asked[key]

    def why_not(self, kind, a, b):
        """What is wrong with a "fillet" of the radii `a` and `b` (at its ends), a "chamfer" of these two distances or
        an "angle" one (distance, degrees); "" when nothing is."""
        if None in self.frames or len(self.sides) != 2:
            return "corner"  # (smooth somewhere, or no corner at all)
        if kind == "fillet":
            return self._why_not(kind, a, a) or (a != b and self._why_not(kind, b, b)) or ""
        # (which of the two distances goes on which face is the kernel's to say)
        return self._why_not(kind, a, b, 0) or (a != b and self._why_not(kind, a, b, 1)) or ""

    def _widths(self, kind, a, b, first, gamma):
        """How far from the edge the blend lands on the two faces, or None."""
        if kind == "fillet":
            return (a / math.tan(gamma / 2.0),) * 2 if gamma > 1e-3 else None
        if kind == "angle":
            turn = math.radians(b)
            far = math.sin(turn + gamma)
            if far < 1e-3:
                return None
            b = a * math.sin(turn) / far
        return (b, a) if first else (a, b)

    def _why_not(self, kind, a, b, first=0):
        lines = ([], [])
        for frame, bends in zip(self.frames, self.bends):
            widths = self._widths(kind, a, b, first, frame["gamma"])
            if widths is None:
                return "thin"
            if max(bends) * max(widths + ((a,) if kind == "fillet" else ())) > SHARE:
                return "bent"
            for line, into, width in zip(lines, frame["into"], widths):
                line.append(frame["point"] + into * width)
        points = [frame["point"] for frame in self.frames]
        for line in lines:
            for here, there, landed, lands in zip(points, points[1:], line, line[1:]):
                step = there - here
                if step.Length > 1e-9 and (lands - landed).dot(step) < (1.0 - SHARE) * step.dot(step):
                    return "folds"  # (it shrinks to a point: the rim of a rod at the rod's radius)
        for number, (side, line) in enumerate(zip(self.sides, lines)):
            beside, left = 0, len(AT)
            for start, point, bends in zip(points, line, self.bends):
                if beside + left <= FEW:
                    break
                left -= 1
                beside += not side.holds(self.edge, start, point, bends[number])
            if beside > FEW:
                return "off"
        return ""


def _near(shape):
    for number, near in enumerate(_KNOWN):
        if near.shape.isSame(shape) and near.shape.Orientation == shape.Orientation:
            _KNOWN.insert(0, _KNOWN.pop(number))
            return near
    _KNOWN.insert(0, _Near(shape))
    del _KNOWN[3:]
    return _KNOWN[0]


def harmless(kind, shape, items):
    """True when OpenCASCADE surely comes back from this blend of `shape` along `items`, (edge number, a, b) each
    (_Strip.why_not). It takes the edges that go on smoothly from those along."""
    near = _near(shape)
    try:
        sizes = {number: (a, b) for index, a, b in reversed(items) for number in near.chain(index)}
        sizes.update((index, (a, b)) for index, a, b in items)
        return all(near.strip(number).harmless(kind, float(a), float(b)) for number, (a, b) in sizes.items())
    except Exception:
        return False  # (it cannot be told)


# -- one run of OpenCASCADE ------------------------------------------------------------------------
def _patience(shape):
    """Seconds of work until a run counts as one without an end. The longest that came to a blend took under 3, on parts
    of up to 60 faces."""
    return PATIENCE[0] or min(60.0, 15.0 + 0.05 * len(shape.Faces))


def named(kind, shape, items, flip=False):
    """The same text for the same run in both programs: the sizes, the edges and what lies next to them. A change
    elsewhere on the part does not ask again."""
    near = _near(shape)
    every, faces, words = shape.Edges, [], [kind, "flip" if flip else "", repr([tuple(item) for item in items])]
    try:
        numbers = list(dict.fromkeys(number for index, _a, _b in items for number in [index] + near.chain(index)))
    except Exception:
        numbers, faces = [index for index, _a, _b in items], shape.Faces  # (nothing is known of an edge: all of the part)
    for number in numbers:
        edge = every[number - 1]
        ends = [vertex.Point for vertex in edge.Vertexes]
        words.append("%d %s %s" % (number, _text(edge.Length), " ".join(_text(*point) for point in ends)))
        around = blend.faces_of(shape, edge)
        around += [face for vertex in edge.Vertexes for face in edge_faces.around(shape, vertex, "Face")]
        faces = faces + [face for face in around if not any(face.isSame(known) for known in faces)]
    for face in faces:
        words.append("%s %s %s" % (face.Surface.TypeId, _text(face.Area), _text(*face.CenterOfMass)))
    return " | ".join(words)


def _text(*numbers):
    """(What is nothing but noise differs between the two programs.)"""
    return ",".join("%.9g" % (round(number, 7) + 0.0) for number in numbers)


def made(kind, shape, items, work, within=None):
    """work(), one run of OpenCASCADE along `items` ((edge number, a, b) each), tried in the program beside this one
    first when it may not come back. fillet_sets.KernelError, as from any run it refuses: it does not. `within`: the
    seconds of work that a search's sizes are worth (one that takes longer may still be made for a person)."""
    if harmless(kind, shape, items):
        return work()
    items = [[int(index), float(a), float(b)] for index, a, b in items]
    question = [__name__, "tried", [shape], [kind, items]]
    try:
        key = ("" if within is None else "within %g s: " % within) + named(kind, shape, items)  # no-tr
        return tries_outside.vetted(key, question, work, within or _patience(shape))
    except tries_outside.Fatal:
        from . import fillet_sets

        raise fillet_sets.KernelError(tr("OpenCASCADE never comes back from it"))


def round_edges(shape, edges, radius):
    """shape.makeFillet(radius, edges) as made() does it."""
    items = [(edge_faces.edge_number(shape, edge), radius, radius) for edge in edges]
    return made("fillet", shape, items, lambda: shape.makeFillet(radius, edges))


def tried(shapes, kind, items):
    """In the program beside this one: made only to see that OpenCASCADE comes back from it."""
    from . import fillet_sets

    try:
        fillet_sets._kernel_once(kind, shapes[0], items)
    except Exception:
        pass


# -- all of a dialog's size in one question ----------------------------------------------------------
GAVE_UP = tr("This size is too big here, or one that FreeCAD's geometry kernel gives up on.")
WHOLE = "all of it: "  # no-tr (how a key begins)
_TOLD = []  # [[shape, key, None while it is asked, else "" (it fits) or why it does not]], newest first


def _whole(kind, spec, groups, refs2, route_only):
    return WHOLE + json.dumps([kind, spec, groups, refs2, bool(route_only)], sort_keys=True)


def question(kind, shape, base, spec, groups, refs2, features, features2, route_only, search=False):
    """(key, tries_outside.ask()'s arguments): fillet_sets.check_blend with these arguments, in the program beside this
    one. None when that has said it already, or cannot say it: a rule by features (their steps are here). `search`: one of a
    search's sizes, not the one the person gave."""
    from . import browser_core, fillet_robust

    if features or features2:
        return None
    key = _whole(kind, spec, groups, refs2, route_only)
    if any(known[1] == key and known[2] is not None and known[0].isSame(shape) for known in _TOLD):
        return None
    try:
        with fillet_robust.source(base):
            threads = fillet_robust.thread_facts(shape, _all_along(shape, groups, refs2), 2.0 * _largest(spec))
    except Exception as exc:
        log("the threads under a part cannot be told: %s" % exc)
        return None
    doc = App.ActiveDocument
    unit = browser_core.doc_length_unit(doc) if doc is not None else "mm"
    patience = tries_outside.RISK_S[0] if search else _patience(shape)
    _TOLD.insert(0, [shape, key, None])
    del _TOLD[64:]
    arguments = [kind, spec, groups, refs2, bool(route_only), unit, patience] + ([threads[1]] if threads else [])
    # (a size the person gave is worth the time it takes: the window lives, and Cancel ends it)
    return key, (__name__, "checked", [shape] + ([threads[0]] if threads else []), arguments, None if search else 600.0)


def _all_along(shape, groups, refs2):
    """The picked edges and faces, and the edges that go on from them smoothly."""
    names = [name for group in list(groups) + [refs2] for name in group]
    near = _near(shape)
    for name in [name for name in names if name.startswith("Edge")]:
        names += ["Edge%d" % number for number in near.chain(int(name[4:]))]
    return list(dict.fromkeys(names))


def _largest(spec):
    """The largest number in it."""
    if isinstance(spec, dict):
        spec = list(spec.values())
    if isinstance(spec, (list, tuple)):
        return max((_largest(one) for one in spec), default=0.0)
    return abs(float(spec)) if isinstance(spec, (int, float)) else 0.0


def checked(shapes, kind, spec, groups, refs2, route_only, unit, patience, threads=None):
    """question() in the other program: raises why it does not fit."""
    from . import fillet_robust, fillet_sets

    PATIENCE[0], blend.UNIT[0] = patience, unit
    info = blend.info_of(shapes[0])
    known = fillet_robust.given(shapes[0], shapes[1], threads) if threads else contextlib.nullcontext()
    with known:
        fillet_sets.check_blend(kind, info, None, spec, groups, refs2, [], [], route_only)


def heard(key, answer):
    """What a question (tries_outside.no_wait's list) came to. False: nobody could say, it is tried here."""
    if not key.startswith(WHOLE):
        return tries_outside.heard(key, answer)
    for known in _TOLD:
        if known[1] == key and known[2] is None and answer.fits is not None:
            known[2] = "" if answer.fits else known_text(answer.why) or GAVE_UP
            return True
    return False


def told(kind, shape, spec, groups, refs2, features, features2, route_only):
    """Why a size does not fit, as the program beside this one said a moment ago; "" when it fits or is not known."""
    if not _TOLD or features or features2:
        return ""
    key = _whole(kind, spec, groups, refs2, route_only)
    return next((known[2] or "" for known in _TOLD if known[1] == key and known[0].isSame(shape)), "")


# -- FreeCAD's own steps -----------------------------------------------------------------------------
STEPS = {"PartDesign::Fillet": "fillet", "PartDesign::Chamfer": "chamfer"}
SIZES = {"fillet": ("Radius",), "chamfer": ("Size", "Size2"), "angle": ("Size", "Angle")}


def _never_ends(kind, size):
    if kind == "fillet":
        return tr(
            "FreeCAD's geometry kernel never finishes this fillet of {size}, so it was not made. "
            "Use a slightly smaller or larger size.",
            size=size,
        )
    return tr(
        "FreeCAD's geometry kernel never finishes this chamfer of {size}, so it was not made. "
        "Use a slightly smaller or larger size.",
        size=size,
    )


def _now(step, prop):
    """The number `prop` of `step` has once it is computed: what its formula gives now, else what it holds."""
    value = next((step.evalExpression(text) for path, text in step.ExpressionEngine if path.lstrip(".") == prop), None)
    value = getattr(step, prop) if value is None else value
    return float(getattr(value, "Value", value))


def _of(step):
    """(kind, shape, items, flip) of FreeCAD's own `step` as it is about to be computed, or None."""
    kind = STEPS[step.TypeId]
    if not step.Base or step.Base[0] is None:
        return None
    shape = step.Base[0].Shape
    if shape.isNull() or not shape.Solids:
        return None
    if kind == "chamfer":
        way = blend.chamfer_type_option(step.ChamferType)
        kind = "angle" if way == "angle" else kind
        first = _now(step, "Size")
        sizes = first, first if way == "equal" else _now(step, SIZES[kind][1])
    else:
        sizes = (_now(step, "Radius"),) * 2
    if min(sizes) <= 0:
        return None  # (FreeCAD says so)
    if step.UseAllEdges or not all(sub.startswith("Edge") for sub in step.Base[1]):
        info = blend.info_of(shape)
        names = ["Edge%d" % n for n in range(1, len(info.edges) + 1)]
        if not step.UseAllEdges:
            picked = [info.face_edges(sub)[0] if sub.startswith("Face") else [sub] for sub in step.Base[1]]
            names = [name for some in picked for name in some]
    else:
        info, names = _near(shape), step.Base[1]
    if not all(name.startswith("Edge") for name in names):
        return None  # (a pick that is lost)
    names = [name for name in dict.fromkeys(names) if info.sharp(name)]
    return kind, shape, [(int(name[4:]),) + sizes for name in names], kind != "fillet" and bool(step.FlipDirection)


def comes_back(step):
    """"" when OpenCASCADE comes back from FreeCAD's own `step` as it is about to be computed, else why it is not to be."""
    found = _of(step)
    if found is None or not found[2] or harmless(*found[:3]):
        return ""
    kind, shape, items, flip = found
    if not shape.Placement.isIdentity():  # (the step works on the part before it was put in its place)
        import Part

        shape = Part.Shape(shape)
        shape.Placement = App.Placement()
        harmless(kind, shape, items)
    if kind == "angle" or flip and items[0][1] != items[0][2]:
        props = {"ChamferType": step.ChamferType, "FlipDirection": bool(flip)}
        props.update(zip(SIZES[kind], items[0][1:]))
        ask = [__name__, "stepped", [shape], [step.TypeId, [index for index, _a, _b in items], props]]
    else:  # (the very run Python makes)
        ask = [__name__, "tried", [shape], [kind, [list(item) for item in items]]]
    try:
        tries_outside.vetted(named(kind, shape, items, flip), ask, lambda: None, _patience(shape))
        return ""
    except tries_outside.Fatal:
        return _never_ends(kind, blend.size_text(items[0][1], step.Document))


def stepped(shapes, type_id, numbers, props):
    """In the program beside this one: FreeCAD's own step, for what Python cannot ask of it."""
    doc = App.newDocument("Fission180Blend", "blend", True, True)
    try:
        doc.UndoMode = 0
        holder = doc.addObject("Part::Feature", "Solid")
        holder.Shape = shapes[0]
        body = doc.addObject("PartDesign::Body", "Body")
        base = body.newObject("PartDesign::FeatureBase", "Base")
        base.BaseFeature = holder
        base.recompute()
        step = body.newObject(type_id, "Blend")
        step.Base = (base, ["Edge%d" % number for number in numbers])
        for prop, value in props.items():
            setattr(step, prop, value)
        step.recompute()
    finally:
        App.closeDocument(doc.Name)


class _Watch:
    """Document observer, after picks.Keeper: what a step has picked is put right already.

    A step that is not to be computed has no edges from look() until FreeCAD is through with it (`held`): then it fails
    at once. Nobody may see it so. FreeCAD computes nothing else, no timer runs (_Still: the recovery copy), a save
    has the edges (slotStartSaveDocument), and all that reads the picks once a recompute is over comes after
    give_back()."""

    def __init__(self):
        self.held = {}  # (design, step) -> (what it stands on, its picks, UseAllEdges)
        self.saved = {}  # design -> the steps that were held when a save of it began
        self.still = _Still()

    def look(self, step):
        """FreeCAD's own `step` is about to be computed."""
        key = (step.Document.Name, step.Name)
        if key in self.held:
            self.put_back(key)
        try:
            failed_steps.not_tried(step, "")
            why = comes_back(step)
            if why:
                failed_steps.not_tried(step, why)
                log("%s: %s" % (step.Label, why))
        except tries_outside.Later:
            why = "It is being tried."  # no-tr (a dialog, which makes it again when that is heard)
        except Exception as exc:
            log("%s: not looked at before it is computed: %s" % (step.Label, exc))
            return
        if why:
            self.hold(step)

    def hold(self, step):
        # (without an edge FreeCAD refuses it at once, and tries it again like any step in error)
        self.still.begin()
        self.held[(step.Document.Name, step.Name)] = (step.Base[0], list(step.Base[1]), step.UseAllEdges)
        with _unnoticed():
            step.UseAllEdges = False
            step.Base = (step.Base[0], [])

    def put_back(self, key):
        doc = App.listDocuments().get(key[0])
        step = doc.getObject(key[1]) if doc is not None else None
        try:
            if step is not None:
                base, picks, every = self.held[key]
                with _unnoticed():
                    step.Base = (base, picks)
                    step.UseAllEdges = every
        finally:
            del self.held[key]
            if not self.held:
                self.still.end()

    def give_back(self, name):
        """All steps of the design have their edges again. Which ones had not."""
        keys = [key for key in self.held if key[0] == name]
        for key in keys:
            try:
                self.put_back(key)
            except Exception as exc:
                log("%s: its picks could not be put back: %s" % (key[1], exc))
        return keys

    def slotBeforeRecomputeDocument(self, doc):
        try:
            steps = [step for type_id in STEPS for step in doc.findObjects(type_id) if "Touched" in step.State]
            wait = _behind_touched(steps) if steps else ()
            for step in steps:
                if step.Name not in wait:
                    self.look(step)
        except Exception as exc:
            log("fillets and chamfers: not looked at before they are computed: %s" % exc)

    def slotRecomputedObject(self, obj):
        try:
            if obj.TypeId in STEPS and (obj.Document.Name, obj.Name) in self.held:
                self.put_back((obj.Document.Name, obj.Name))
            if not obj.Document.Recomputing:
                return  # (it alone was computed: who is computed next is not known, and nobody says when that is over)
            for user in {user.Name: user for user in obj.InList if user.TypeId in STEPS}.values():
                self.look(user)
        except Exception as exc:
            log("fillets and chamfers: not looked at before they are computed: %s" % exc)

    def slotRecomputedDocument(self, doc):
        self.give_back(doc.Name)

    def slotStartSaveDocument(self, doc, _name):
        if self.held:
            self.saved[doc.Name] = self.give_back(doc.Name)

    def slotFinishSaveDocument(self, doc, _name):
        for _design, name in self.saved.pop(doc.Name, ()):
            try:
                step = doc.getObject(name)
                if step is not None and doc.Recomputing:
                    self.hold(step)
            except Exception as exc:
                log("%s: not held again after the save: %s" % (name, exc))

    def slotDeletedDocument(self, doc):
        self.saved.pop(doc.Name, None)
        for key in [key for key in self.held if key[0] == doc.Name]:
            del self.held[key]
        if not self.held:
            self.still.end()


class _Still:
    """No timer runs meanwhile: FreeCAD's progress bar lets events through between two steps, and the recovery copy is
    one that says nothing beforehand."""

    def __init__(self):
        self.hold = None

    def begin(self):
        if self.hold is not None or not App.GuiUp:
            return
        from . import in_pieces_ui
        from .compat import QtWidgets

        self.hold = in_pieces_ui._hold_class()()
        QtWidgets.QApplication.instance().installEventFilter(self.hold)

    def end(self):
        hold, self.hold = self.hold, None
        if hold is not None:
            from .compat import QtWidgets

            QtWidgets.QApplication.instance().removeEventFilter(hold)


def _behind_touched(steps):
    """The names of all that `steps` are made from, and theirs, that something not computed yet comes before."""
    users, touched, work = {}, [], list(steps)
    known = {step.Name for step in steps}
    while work:
        obj = work.pop()
        if "Touched" in obj.State:
            touched.append(obj.Name)
        for below in obj.OutList:
            if below.Document != obj.Document:
                continue  # (another design is not computed now)
            users.setdefault(below.Name, []).append(obj.Name)
            if below.Name not in known:
                known.add(below.Name)
                work.append(below)
    found = set()
    while touched:
        for name in users.get(touched.pop(), ()):
            if name not in found:
                found.add(name)
                touched.append(name)
    return found


@contextlib.contextmanager
def _unnoticed():
    """What changes in the picks here is no picking (pattern_copies)."""
    from . import pattern_copies, picks

    with picks.paused(), pattern_copies.own_change():
        yield


_watch = {"observer": None}


def install():
    """Watch every document (once)."""
    if _watch["observer"] is None:
        _watch["observer"] = _Watch()
        App.addDocumentObserver(_watch["observer"])


def give_back(doc):
    """A recompute of `doc` is over (picks.Keeper, before it notes what the steps have picked)."""
    if _watch["observer"] is not None:
        _watch["observer"].give_back(doc.Name)


@contextlib.contextmanager
def watched(step):
    """Around the computing of one step by itself (step.recompute()), of which nobody hears beforehand."""
    watch = _watch["observer"]
    if watch is None or step.TypeId not in STEPS:
        yield
        return
    watch.look(step)
    try:
        yield
    finally:
        if (step.Document.Name, step.Name) in watch.held:
            watch.put_back((step.Document.Name, step.Name))
