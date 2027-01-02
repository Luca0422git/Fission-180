# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Tangent Relationship (ASSEMBLE): a face of one component stays tangent to a face of
another while they move: a flat follower on a cam, a roller on a ramp. The document side
(no Qt; the dialog is tangent_ui.py, the moving mechanism.py).
Spec: docs/fission180/parity/joints.md, "Tangent Relationship".

A picked face takes the faces that run on tangentially from it along (a cam's outline is often
several faces). A Touch measures how far two such sets of faces are apart, as a signed gap: 0
where they touch, below 0 where one is inside the other, and which way they would have to
move. It follows the touching point from place to place on the faces themselves (quick), and
asks the geometry kernel for the nearest points where that does not do (the first time, and
where the touching point runs off a face)."""

import FreeCAD as App

from . import kernel_offset
from . import bodies, joints, joints_core as core, warn
from .i18n import tr

try:
    import numpy as np
except Exception:  # pragma: no cover (numpy comes with every FreeCAD build)
    np = None

NAME = "Tangent"
TITLE = tr("Tangent Relationship")
TOUCHING = 1e-4  # mm: as near as the joints' own check (joints.satisfied)


# -- the step ------------------------------------------------------------------------------------
class TangentProxy:
    """A tangent relationship. Saved as "fission180.tangent.TangentProxy": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        # (global: a body inside a component is linked from a step at the root)
        for name in ("Side1", "Side2"):
            bodies.add_prop(obj, "App::PropertyLinkSubGlobal", name, "Tangent", hidden=False)
        bodies.add_prop(obj, "App::PropertyBool", "Flip", "Tangent", hidden=False)
        if not obj.hasExtension("App::SuppressibleExtensionPython"):
            obj.addExtension("App::SuppressibleExtensionPython")
        joints.mark_rolling(obj)

    def onDocumentRestored(self, obj):
        self.setup(obj)

    def execute(self, obj):
        _TOUCHES.pop((obj.Document.Name, obj.Name), None)

    def onChanged(self, obj, prop):
        if prop in ("Side1", "Side2", "Flip"):
            try:
                _TOUCHES.pop((obj.Document.Name, obj.Name), None)
            except Exception:
                pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def is_tangent(obj):
    try:
        return getattr(obj, joints.TYPE_PROP, "") == NAME
    except Exception:
        return False


def tangents(doc):
    """The tangent relationships of a design, oldest first."""
    return sorted((o for o in joints._python_objects(doc) if is_tangent(o)), key=lambda o: o.ID)


def body_of(obj, index):
    """The body (or solid) side `index` (0 or 1) is on, or None."""
    side = obj.Side1 if index == 0 else obj.Side2
    return side[0] if side else None


def faces_of(obj, index):
    side = obj.Side1 if index == 0 else obj.Side2
    return [s.split(".")[-1] for s in side[1]] if side else []


def part(obj, index):
    """The component side `index` is on, or None."""
    body = body_of(obj, index)
    return joints.part_of(body) if body is not None else None


def lost(obj):
    """True when a side lost its face (deleted, or not found again after an edit)."""
    for index in (0, 1):
        body, names = body_of(obj, index), faces_of(obj, index)
        if body is None or not names:
            return True
        try:
            count = len(body.Shape.Faces)
            if any("?" in n or not 1 <= int(n[4:]) <= count for n in names):
                return True
        except Exception:
            return True
    return False


def active(doc):
    """The relationships that hold now (not suppressed, rolled back or lost)."""
    found = []
    for obj in tangents(doc):
        if getattr(obj, "Suppressed", False) or joints.rolled_back(obj) or lost(obj):
            continue
        one, other = part(obj, 0), part(obj, 1)
        if one is not None and other is not None and one is not other:
            found.append(obj)
    return found


def _check(pick1, pick2):
    for pick in (pick1, pick2):
        if pick is None or not str(pick.element).startswith("Face"):
            raise joints.JointError(tr("Pick a face on each of two components."))
    if pick1.part is pick2.part:
        raise joints.JointError(
            tr("Both faces are on {component}. Pick a face of another component.", component=pick1.part.Label)
        )
    if joints._related(pick1.part, pick2.part):
        inner = pick1.part if joints.part_within(pick1.part, pick2.part) else pick2.part
        raise joints.JointError(
            tr("{component} is inside the other component: pick faces of two separate components.", component=inner.Label)
        )


def create(doc, pick1, pick2, flip=False):
    """A tangent relationship between two picked faces (joints.Pick); nothing moves yet (see
    bring_together). The caller holds the undo step."""
    _check(pick1, pick2)
    joints.joint_group(doc, create=True)
    obj = doc.addObject("App::FeaturePython", "Tangent")
    obj.Label = "%s %d" % (TITLE, core.label_number([t.Label for t in tangents(doc)], TITLE))
    TangentProxy(obj)
    bodies.mark(obj, NAME)
    joints.place_step(obj)
    set_sides(obj, pick1, pick2, flip)
    return obj


def set_sides(obj, pick1, pick2, flip=False):
    _check(pick1, pick2)
    obj.Side1 = (pick1.obj, [pick1.element])
    obj.Side2 = (pick2.obj, [pick2.element])
    obj.Flip = bool(flip)


def describe(obj):
    names = [p.Label for p in (part(obj, 0), part(obj, 1)) if p is not None]
    return tr("Tangent: {components}", components=" - ".join(names)) if names else tr("Tangent")


# -- the faces -----------------------------------------------------------------------------------
def _matrix(plc):
    m = plc.toMatrix()
    return np.array(
        [
            [m.A11, m.A12, m.A13, m.A14],
            [m.A21, m.A22, m.A23, m.A24],
            [m.A31, m.A32, m.A33, m.A34],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )


def _own_faces(obj, index):
    """The picked face and those that run on from it, in the frame of the side's component."""
    from . import decal

    body = body_of(obj, index)
    shape = bodies.global_shape(body)
    faces = []
    for name in faces_of(obj, index):
        for face in decal.chained(shape, shape.getElement(name)):
            if not any(face.isSame(f) for f in faces):
                faces.append(face)
    back = joints.global_placement(part(obj, index)).inverse()
    out = []
    for face in faces:
        moved = face.copy()
        moved.Placement = back * moved.Placement
        out.append(moved)
    return out


class _Skin:
    """One face for the quick way: points and outward normals by its parameters."""

    def __init__(self, face):
        self.face = face
        self.range = face.ParameterRange
        surface = face.Surface
        self._grid = None
        self.turn = []  # how much a whole turn of each parameter is (0: it does not turn)
        for index, test in enumerate(("isUPeriodic", "isVPeriodic")):
            try:
                ends = surface.bounds()[2 * index : 2 * index + 2]
                self.turn.append(ends[1] - ends[0] if getattr(surface, test)() else 0.0)
            except Exception:
                self.turn.append(0.0)

    def at(self, u, v):
        p, n = self.face.valueAt(u, v), self.face.normalAt(u, v)
        return np.array([p.x, p.y, p.z]), np.array([n.x, n.y, n.z])

    def grid(self):
        """Spots all over the face: [(u, v)]."""
        if self._grid is None:
            a, b, c, d = self.range
            self._grid = [
                (a + (b - a) * (i + 0.5) / 16.0, c + (d - c) * (k + 0.5) / 4.0)
                for i in range(16)
                for k in range(4)
            ]
        return self._grid

    def inside(self, u, v):
        """(u, v) in the face's own range (whole turns taken off), or None outside it."""
        out = []
        for value, low, high, turn in (
            (u, self.range[0], self.range[1], self.turn[0]),
            (v, self.range[2], self.range[3], self.turn[1]),
        ):
            slack = 1e-6 * max(1.0, high - low)
            if turn > 0.0:
                value -= turn * np.floor((value - low + slack) / turn)
            if not low - slack <= value <= high + slack:
                return None
            out.append(value)
        return out


class Touch:
    """How far the faces of side 2 are from those of side 1 (see the top of this file).
    Everything is in component 1's frame; `rel` is component 2 seen from component 1."""

    def __init__(self, obj):
        import Part

        self.flip = bool(obj.Flip)
        self.faces1, self.faces2 = _own_faces(obj, 0), _own_faces(obj, 1)
        self.one = Part.makeCompound(self.faces1)
        self.margin, inner = self._drawn_in(self.faces2, 1.0 if self.flip else -1.0)
        self.other = Part.makeCompound(inner)
        self.skins1 = [_Skin(f) for f in self.faces1]
        self.skins2 = [_Skin(f) for f in self.faces2]
        box = self.one.BoundBox
        self.size = max(1.0, 0.5 * box.DiagonalLength)
        self.seed = None  # (skin 1, skin 2, u1, v1, u2, v2) of the last touching point
        self.asked = None  # (rel, gap) gap_now last worked out
        self.normal = None  # the last direction from 1 to 2

    @staticmethod
    def _drawn_in(faces, sign, most=1.0):
        """The faces drawn back from the other side a little, so that faces that touch, or
        have run into each other a little, still have a distance."""
        size = min(f.BoundBox.DiagonalLength for f in faces)
        margin = min(most, max(0.02, 0.05 * size))
        for face in faces:
            radius = getattr(face.Surface, "Radius", None)
            if radius:
                margin = min(margin, 0.4 * float(radius))
        for _ in range(5):
            try:
                out = [kernel_offset.offset(f, sign * margin, 1e-5) for f in faces]
                if all(not s.isNull() and s.Faces for s in out):
                    return margin, out
            except Exception:
                pass
            margin *= 0.3
        raise joints.JointError(tr("These faces cannot be kept tangent: pick simpler ones."))

    # -- the kernel's nearest points ------------------------------------------------------------
    def nearest(self, rel):
        """(gap, the point on side 1, the direction from 1 to 2), over all of both sides."""
        if self.flip:
            return self._same_way(rel)
        plc = App.Placement(App.Matrix(*[float(v) for v in rel.ravel()]))
        self.other.Placement = plc
        far, points, _info = self.one.distToShape(self.other)
        if far < 1e-9 or not points:
            self.seed = None
            if self.normal is None:
                self.normal = self._first_normal(rel)
            return -self.margin, self._middle(rel), self.normal
        p, q = points[0]
        p, q = np.array([p.x, p.y, p.z]), np.array([q.x, q.y, q.z])
        normal = (q - p) / far
        self.normal = normal
        self._plant(rel, p, q - normal * self.margin)
        return far - self.margin, p, normal

    def _same_way(self, rel):
        """nearest() with Flip on: the place where both faces look the same way (a follower's
        face at the far side of its cam). The kernel's nearest points are no help there: the
        quick way starts from the spots, on a grid over both, that look the same way most."""
        spots1 = [(s, uv) + s.at(*uv) for s in self.skins1 for uv in s.grid()]
        spots2 = [(s, uv) + s.at(*uv) for s in self.skins2 for uv in s.grid()]
        normals = np.array([x[3] for x in spots2]) @ rel[:3, :3].T
        points = np.array([x[2] for x in spots2]) @ rel[:3, :3].T + rel[:3, 3]
        tries = []
        for skin, uv, p, n in spots1:
            facing = normals @ n
            away = points - p
            beside = np.linalg.norm(away - np.outer(away @ n, n), axis=1) / self.size
            k = int(np.argmin((1.0 - facing) * 10.0 + beside))
            tries.append((float((1.0 - facing[k]) * 10.0 + beside[k]), skin, uv, spots2[k]))
        tries.sort(key=lambda t: t[0])
        for _score, skin, uv, (other, uv2, _q, _m) in tries[:4]:
            self.seed = (skin, other, uv[0], uv[1], uv2[0], uv2[1])
            got = self.follow(rel, anywhere=True)
            if got is not None:
                return got
        self.seed = None
        raise joints.JointError(
            tr("These faces cannot touch from the other side: untick Flip, or pick others.")
        )

    def _first_normal(self, rel):
        skin = self.skins2[0]
        r = skin.range
        _p, n = skin.at(0.5 * (r[0] + r[1]), 0.5 * (r[2] + r[3]))
        n = rel[:3, :3] @ n
        return n if self.flip else -n

    def _middle(self, rel):
        c = self.other.BoundBox.Center
        return np.array([c.x, c.y, c.z])

    def _plant(self, rel, p, q):
        """Where the quick way starts next time: the faces the nearest points are on."""
        import Part

        found = []
        back = rel[:3, :3].T @ (q - rel[:3, 3])
        for skins, point in ((self.skins1, p), (self.skins2, back)):
            spot = App.Vector(*[float(v) for v in point])
            best = skins[0]
            if len(skins) > 1:
                vertex = Part.Vertex(spot)
                best = min(skins, key=lambda s: s.face.distToShape(vertex)[0])
            found.append((best, best.face.Surface.parameter(spot)))
        (one, a), (other, b) = found
        self.seed = (one, other, a[0], a[1], b[0], b[1])

    # -- the quick way ----------------------------------------------------------------------------
    def follow(self, rel, anywhere=False):
        """The touching point moved on from the last one: both faces' normals along the line
        between the two points (Newton's method on the faces' own parameters). None where it
        runs off a face or does not settle."""
        if self.seed is None:
            return None
        one, other, *x = self.seed
        x = np.array(x)
        rot, shift = rel[:3, :3], rel[:3, 3]

        def read(x):
            p, n = one.at(x[0], x[1])
            q, m = other.at(x[2], x[3])
            return p, n, rot @ q + shift, rot @ m

        p, n, q, m = read(x)
        side = np.eye(3)[int(np.argmin(np.abs(n)))]
        t1 = np.cross(n, side)
        t1 = t1 / np.linalg.norm(t1)
        t2 = np.cross(n, t1)

        def miss(p, n, q, m):
            # (across the first normal: turned with it, so the four stay independent)
            a = t1 - n * (n @ t1)
            b = t2 - n * (n @ t2)
            r = q - p
            return np.array([r @ a, r @ b, (m @ a) * self.size, (m @ b) * self.size])

        f = miss(p, n, q, m)
        for _ in range(12):
            if float(np.abs(f).max()) < 1e-9 * self.size:
                break
            rows = np.empty((4, 4))
            for i in range(4):
                h = 1e-6 * max(1.0, abs(x[i]))
                y = x.copy()
                y[i] += h
                rows[:, i] = (miss(*read(y)) - f) / h
            u, s, vt = np.linalg.svd(rows)
            good = s > 1e-5 * max(s[0], 1e-12)
            x = x - vt[good].T @ ((u[:, good].T @ f) / s[good])
            p, n, q, m = read(x)
            f = miss(p, n, q, m)
        if float(np.abs(f).max()) > 1e-7 * self.size:
            return None
        a, b = one.inside(x[0], x[1]), other.inside(x[2], x[3])
        if a is None or b is None:
            return None
        facing = float(n @ m)
        if (facing > 0.0) != self.flip:
            return None
        gap = float((q - p) @ n)
        if abs(gap) > 4.0 * self.margin and not anywhere:
            return None
        self.seed = (one, other, a[0], a[1], b[0], b[1])
        self.normal = n
        return gap, p, n

    def gap(self, rel):
        try:
            got = self.follow(rel)
        except Exception:
            got = None
        return got if got is not None else self.nearest(rel)


_TOUCHES = {}  # (document, relationship) -> (what it was made from, Touch)


def touch(obj):
    """The relationship's Touch, kept while its faces stay as they are (a rebuild of either
    body forgets it: TangentProxy.execute; this looks for the rest)."""
    key = (obj.Document.Name, obj.Name)
    made_of = [bool(obj.Flip)]
    for index in (0, 1):
        body = body_of(obj, index)
        shape, names = body.Shape, tuple(faces_of(obj, index))
        back = shape.Placement.inverse()  # (moved is not changed)
        made_of += [body.Name, names, len(shape.Faces), len(shape.Edges)]
        for name in names:
            face = shape.getElement(name)
            made_of.append(round(face.Area, 7))
            made_of += [round(v, 6) for v in back.multVec(face.CenterOfMass)]
        if body is not part(obj, index):  # where the body stands in its component
            made_of.append(tuple(joints._plc_list(body.Placement)))
    known = _TOUCHES.get(key)
    if known is None or known[0] != made_of:
        known = (made_of, Touch(obj))
        _TOUCHES[key] = known
    return known[1]


def gap_now(obj):
    """How far apart (mm, below 0: into each other) the two sides stand in the document."""
    one = _matrix(joints.global_placement(part(obj, 0)))
    other = _matrix(joints.global_placement(part(obj, 1)))
    rel = np.linalg.inv(one) @ other
    known = touch(obj)
    # (asked after every solve: where neither has moved against the other, nothing changed)
    if known.asked is None or float(np.abs(known.asked[0] - rel).max()) > 1e-12:
        known.asked = (rel, known.nearest(rel)[0])
    return known.asked[1]


def broken(doc):
    """The active relationships whose faces do not touch now."""
    found = []
    for obj in active(doc):
        try:
            if abs(gap_now(obj)) > TOUCHING:
                found.append(obj)
        except Exception as exc:
            warn("%s: %s" % (obj.Label, exc))
    return found


# -- the first time: the components come together --------------------------------------------------
def _spot(obj, index):
    """(point, outward normal) at the middle of the picked face, in design coordinates."""
    body = body_of(obj, index)
    face = bodies.global_shape(body).getElement(faces_of(obj, index)[0])
    r = face.ParameterRange
    u, v = 0.5 * (r[0] + r[1]), 0.5 * (r[2] + r[3])
    return face.valueAt(u, v), face.normalAt(u, v)


def bring_together(obj, points=(None, None)):
    """A new (or edited) relationship: component 1 comes to component 2 and touches it. A free
    component turns so that the faces look at each other (`points`: where they were clicked);
    one held by joints goes where its joints let it. Returns the solver's code (0: it
    touches)."""
    from . import mechanism

    doc = obj.Document
    one, other = part(obj, 0), part(obj, 1)
    if joints.is_grounded(one) and joints.is_grounded(other):
        raise joints.JointError(
            tr(
                "{component} and {other} are both grounded: unground one of them (right-click it in the browser).",
                component=one.Label,
                other=other.Label,
            )
        )
    moving = 0 if _free(one, obj) else (1 if _free(other, obj) else None)
    if moving is not None:
        spots = []
        for index in (0, 1):
            p, n = _spot(obj, index)
            if points[index] is not None:
                p, n = _normal_near(obj, index, points[index]) or (p, n)
            spots.append((p, n))
        (p, n), (q, m) = spots[moving], spots[1 - moving]
        want = m if obj.Flip else m * -1.0
        turn = App.Rotation(n, want)
        about = App.Placement(p, App.Rotation()) * App.Placement(App.Vector(), turn)
        about = about * App.Placement(p * -1.0, App.Rotation())
        along = m * (q - p).dot(m)
        move = App.Placement(along, App.Rotation()) * about
        target = part(obj, moving)
        joints.set_global_placement(target, move * joints.global_placement(target))
    if moving is not None:
        return mechanism.settle(doc, moving=part(obj, moving))
    # component 1 comes to component 2, which stays; where that cannot be, both move
    before = joints.placements(doc)
    if not joints.is_grounded(one):
        if mechanism.settle(doc, still=other) == 0 and not joints.broken_joints(doc):
            return 0
        joints.apply_placements(doc, before)
    return mechanism.settle(doc)


def _normal_near(obj, index, point):
    try:
        body = body_of(obj, index)
        face = bodies.global_shape(body).getElement(faces_of(obj, index)[0])
        u, v = face.Surface.parameter(App.Vector(point))
        return face.valueAt(u, v), face.normalAt(u, v)
    except Exception:
        return None


def _free(part_, but):
    """Nothing holds the component: no ground, no joint, no other tangent relationship."""
    if joints.is_grounded(part_):
        return False
    if any(joints.part1(j) is part_ or joints.part2(j) is part_ for j in _links(part_.Document)):
        return False
    return not any(
        t is not but and (part(t, 0) is part_ or part(t, 1) is part_)
        for t in active(part_.Document)
    )


def _links(doc):
    return joints.active_links(doc)


# -- deleting -------------------------------------------------------------------------------------
def of_part(target):
    """The relationships with a face on `target` (a component, or a body in one)."""
    out = []
    for obj in tangents(target.Document):
        for index in (0, 1):
            body = body_of(obj, index)
            if body is target or (body is not None and joints.part_within(body, target)):
                out.append(obj)
                break
    return out


def without_a_side(doc):
    """Relationships whose body is gone."""
    return [t for t in tangents(doc) if body_of(t, 0) is None or body_of(t, 1) is None]


