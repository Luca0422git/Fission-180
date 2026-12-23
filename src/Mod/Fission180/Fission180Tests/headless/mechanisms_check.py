# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ten mechanisms built the way a person builds them, in real FreeCAD without a window: every
part a component with a sketch and an extrude, the joints made on picked holes and faces in a
careless order from wherever the parts lie; then driven, dragged, limited, linked, studied,
undone, saved, opened again and resized in a sketch, each time compared with places worked out by
hand.

    freecadcmd -c "from Fission180Tests.headless import mechanisms_check as c; c.main()"

Prints "mechanisms OK|BAD <check> <detail>" and "mechanisms done <count>".
Fission180Tests/unit/test_mechanisms_freecad.py runs it. Report:
docs/fission180/dev/hunt-reports/mechanisms.md."""

import math
import os
import tempfile
import time
import traceback

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from Fission180Tests.headless.mechanism_check import Drag

V = App.Vector
COUNT = [0]
Z = V(0, 0, 1)


def check(name, ok, detail=""):
    COUNT[0] += 1
    print("mechanisms %s %s %s" % ("OK" if ok else "BAD", name, "" if ok else detail), flush=True)
    return ok


def J():
    from fission180 import joints

    return joints


# -- the parts -------------------------------------------------------------------------------------
def design(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    return doc


def component(doc, label, draw, height, at=None, turn=0.0, z=0.0):
    """A component with one body: a sketch on XY (`draw(sketch)` puts lines, circles and named
    dimensions in it) extruded `height`; laid down `at`, turned `turn` degrees."""
    from fission180 import components

    body = doc.addObject("PartDesign::Body", "Body")
    body.Label = label + " body"
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Label = label + " sketch"
    draw(sketch)
    doc.recompute()
    pad = body.newObject("PartDesign::Pad", "Extrude")
    pad.Profile = sketch
    pad.Length = height
    doc.recompute()
    part = components.from_bodies(doc, [body], label=label)[0]
    part.Placement = App.Placement(V(*(at or (0, 0)), z), App.Rotation(Z, turn))
    doc.recompute()
    return part


def box_lines(sk, x0, y0, x1, y1):
    """A rectangle whose sides stay level and upright; its lines' numbers (low, right, top, left)."""
    import Sketcher

    n = sk.GeometryCount
    corners = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sk.addGeometry(Part.LineSegment(a, b), False)
    for k in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", n + k, 2, n + (k + 1) % 4, 1))
        sk.addConstraint(Sketcher.Constraint("Horizontal" if k % 2 == 0 else "Vertical", n + k))
    for name, k, axis, value in (
        ("low", 0, "DistanceY", y0),
        ("left", 3, "DistanceX", x0),
        ("top", 2, "DistanceY", y1),
        ("right", 1, "DistanceX", x1),
    ):
        c = sk.addConstraint(Sketcher.Constraint(axis, -1, 1, n + k, 1, value))
        sk.renameConstraint(c, name)
    return n


def hole(sk, x, y, r, name=None):
    import Sketcher

    n = sk.addGeometry(Part.Circle(V(x, y, 0), Z, r), False)
    sk.addConstraint(Sketcher.Constraint("Radius", n, r))
    cx = sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, n, 3, x))
    sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, n, 3, y))
    if name:
        sk.renameConstraint(cx, name)
    return n


def bar(doc, label, length, at=None, turn=0.0, z=0.0, middle=False, height=4.0):
    """A bar with a hole at its origin and one at `length` along X (the sketch's dimension
    "length"), 5 mm of material round them; `middle`: a hole half way too."""

    def draw(sk):
        box_lines(sk, -5, -5, length + 5, 5)
        hole(sk, 0, 0, 2)
        hole(sk, length, 0, 2, "length")
        sk.setExpression("Constraints.right", "Constraints.length + 5 mm")
        if middle:
            hole(sk, length / 2.0, 0, 2, "half")
            sk.setExpression("Constraints.half", "Constraints.length / 2")

    return component(doc, label, draw, height, at, turn, z)


def disc(doc, label, radius, at=None, turn=0.0, z=0.0, height=6.0):
    """A wheel with a hole of radius 2 in its middle."""

    def draw(sk):
        hole(sk, 0, 0, radius, "middle")
        hole(sk, 0, 0, 2)

    return component(doc, label, draw, height, at, turn, z)


def plate(doc, label, x0, y0, x1, y1, holes=(), at=None, turn=0.0, z=0.0, height=4.0):
    def draw(sk):
        box_lines(sk, x0, y0, x1, y1)
        for k, (x, y) in enumerate(holes):
            hole(sk, x, y, 2, "hole%d" % (k + 1))

    return component(doc, label, draw, height, at, turn, z)


def sketch_of(part):
    return [o for o in part.OutListRecursive if o.TypeId == "Sketcher::SketchObject"][0]


def body_of(part):
    return [o for o in part.Group if o.TypeId == "PartDesign::Body"][0]


# -- picking -----------------------------------------------------------------------------------------
def rim(part, x, y=0.0, top=True, z=None):
    """(pick, snap) of the round edge about (x, y) of the part, on its top or its underside (or at the
    height `z`): what a click on the hole's edge gives."""
    joints = J()
    body = body_of(part)
    shape = body.Shape
    level = shape.BoundBox.ZMax if top else shape.BoundBox.ZMin
    level = level if z is None else z
    best = None
    for i, edge in enumerate(shape.Edges, 1):
        if edge.Curve.TypeId != "Part::GeomCircle":
            continue
        c = edge.Curve.Center
        if abs(c.z - level) < 1e-6 and math.hypot(c.x - x, c.y - y) < 1e-6:
            if best is None or edge.Curve.Radius < best[0]:
                best = (edge.Curve.Radius, "Edge%d" % i)
    pick = joints.Pick(part, body, best[1])
    return pick, [s for s in joints.snap_candidates(pick) if s["kind"] == "circle"][0]


def face(part, way, kind="centre"):
    """(pick, snap) of the flat face that looks along `way` (the part's own directions)."""
    joints = J()
    body = body_of(part)
    best = None
    for i, f in enumerate(body.Shape.Faces, 1):
        if f.Surface.TypeId == "Part::GeomPlane" and (f.normalAt(0, 0) - V(*way)).Length < 1e-6:
            far = f.CenterOfMass.dot(V(*way))
            if best is None or far > best[0]:
                best = (far, "Face%d" % i)
    pick = joints.Pick(part, body, best[1])
    snaps = joints.snap_candidates(pick)
    return pick, ([s for s in snaps if s["kind"] == kind] or snaps)[0]


def joint(doc, kind, one, other, **more):
    """The Joint dialog's own steps: component 1 comes to component 2; OK. A code that is not 0
    is what the dialog would refuse OK with."""
    joints = J()
    doc.openTransaction("Joint")
    made = joints.create_joint(doc, kind, *one, *other, **more)
    code = joints.align(made, first=True)
    doc.recompute()
    doc.commitTransaction()
    if code != 0:
        check("%s: %s can be made" % (doc.Name, made.Label), False, joints.solve_message(code))
    joints.save_baseline(doc)
    return made


def after_rebuild(doc):
    """What Fission does a moment after a rebuild (joints_ui.Watch)."""
    joints = J()
    doc.recompute()
    if joints.repair_references(doc):
        doc.recompute()
    lost = joints.lost_joints(doc)
    joints.follow_geometry(doc)
    code = joints.solve(doc) if joints.needs_solve(doc) else 0
    return code == 0 and not lost


def resize(doc, part, **values):
    """Dimensions of the part's sketch changed, as a person edits them, one undo step."""
    sk = sketch_of(part)
    doc.openTransaction("Edit Sketch")
    for name, value in values.items():
        sk.setDatum(name, App.Units.Quantity("%g mm" % value))
    good = after_rebuild(doc)
    doc.commitTransaction()
    return good


# -- measuring ---------------------------------------------------------------------------------------
def at(part, x, y=0.0, z=0.0):
    return J().global_placement(part).multVec(V(x, y, z))


def heading(part, way=(1, 0, 0)):
    """Degrees the part's X points at, seen from above."""
    d = J().global_placement(part).Rotation.multVec(V(*way))
    return math.degrees(math.atan2(d.y, d.x))


def apart(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def flat(p, q):
    return math.hypot(p.x - q.x, p.y - q.y)


def called(doc, label):
    return next(o for o in doc.Objects if o.Label == label and o.TypeId == "App::Part")


def named(doc, label):
    return next(j for j in J().joints(doc) if j.Label == label)


class Mechanism:
    """What every mechanism goes through. `truth(doc)`: [(what, measured, expected)] for where it
    stands now, worked out by hand from the driving part's place."""

    def __init__(self, name, doc, truth, driver, tol=0.01):
        self.name, self.doc, self.truth, self.driver, self.tol = name, doc, truth, driver, tol

    def stands(self, where):
        joints = J()
        wrong = [t for t in self.truth(self.doc) if not abs(t[1] - t[2]) <= self.tol]
        broken = [j.Label for j in joints.broken_joints(self.doc)]
        return check("%s: %s" % (self.name, where), not wrong and not broken, (wrong[:4], broken))

    def drive(self, values, slide=False):
        """Drive Joints, value after value, from one dialog."""
        joints = J()
        joint = named(self.doc, self.driver)
        path = joints.loop_path(joint)
        wrong, slowest = [], 0.0
        for value in values:
            began = work_clock.start()
            got = joints.drive_until_contact(
                joint, **({"slide": value} if slide else {"angle": value}), path=path
            )
            slowest = max(slowest, work_clock.since(began))
            reads = got[1] if slide else got[0]
            if abs(reads - value) > 1e-3:
                wrong.append((value, reads))
            wrong += [
                (value,) + tuple(t)
                for t in self.truth(self.doc)
                if not abs(t[1] - t[2]) <= self.tol
            ]
        check("%s: driven to %d values" % (self.name, len(values)), not wrong, wrong[:4])
        check("%s: a drive takes less than 0.3 s" % self.name, slowest < 0.3, slowest)
        return self

    def drag(self, part, point, way, eye=None):
        """The part pressed at `point` (its own coordinates) and dragged through `way` (moves);
        then Undo and Redo."""
        joints = J()
        doc = self.doc
        first = joints.placements(doc)
        steps = doc.UndoCount
        drag = Drag(part, joints.global_placement(part).multVec(V(*point)), eye)
        start, wrong = joints.global_placement(part).multVec(V(*point)), []
        for move in way:
            drag.to(start + V(*move))
            wrong += [t for t in self.truth(doc) if not abs(t[1] - t[2]) <= self.tol]
        drag.drop()
        moved = _far(first, joints.placements(doc))
        check("%s: dragged by hand" % self.name, not wrong and moved > 0.5, (moved, wrong[:4]))
        check(
            "%s: a drag's move takes less than 0.15 s" % self.name,
            drag.slowest < 0.15,
            drag.slowest,
        )
        check("%s: one undo step" % self.name, doc.UndoCount == steps + 1, doc.UndoCount - steps)
        after = joints.placements(doc)
        doc.undo()
        check("%s: Undo" % self.name, _far(first, joints.placements(doc)) < 1e-6)
        doc.redo()
        check("%s: Redo" % self.name, _far(after, joints.placements(doc)) < 1e-6)
        doc.undo()
        return self

    def reopen(self):
        joints = J()
        path = os.path.join(tempfile.mkdtemp(), self.name.replace(" ", "_") + ".FCStd")
        before = joints.placements(self.doc)
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.doc.UndoMode = 1
        far = _far(before, joints.placements(self.doc))
        check("%s: opened again it stands as it was" % self.name, far < 1e-6, far)
        after_rebuild(self.doc)
        self.stands("opened again")
        return self


def _far(a, b):
    """The largest difference between two joints.placements (x, y, z and a quaternion, of which
    q and -q are the same turn: a file is opened with either)."""
    most = 0.0
    for n in a:
        if n == J().ANGLES_KEY or n not in b:
            continue
        p, q = a[n], b[n]
        sign = -1.0 if sum(x * y for x, y in zip(p[3:], q[3:])) < 0 else 1.0
        most = max([most] + [abs(x - y) for x, y in zip(p[:3], q[:3])])
        most = max([most] + [abs(x - sign * y) for x, y in zip(p[3:], q[3:])])
    return most


def rocker_angle(ground, crank, rod, rocker, turned, side):
    """The rocker's angle of a four-bar linkage (law of cosines), `side` +1 or -1 of the line
    from the crank's pin to the rocker's pivot."""
    t = math.radians(turned)
    px, py = crank * math.cos(t), crank * math.sin(t)
    dx, dy = ground - px, -py
    d = math.hypot(dx, dy)
    along = (rod**2 - rocker**2 + d * d) / (2 * d)
    up = side * math.sqrt(max(0.0, rod**2 - along**2))
    qx, qy = px + (dx * along - dy * up) / d, py + (dy * along + dx * up) / d
    return math.degrees(math.atan2(qy, qx - ground)), (qx, qy)


# -- 1 the four-bar linkage --------------------------------------------------------------------------
def four_bar():
    joints = J()
    doc = design("FourBar")
    # laid down anywhere, some turned
    base = bar(doc, "Base", 60)
    crank = bar(doc, "Crank", 20, (-40, 50), 25, 11)
    rod = bar(doc, "Rod", 50, (90, 40), -70, 3)
    rocker = bar(doc, "Rocker", 40, (10, -60), 110, -9)
    # careless: the rod onto the crank first, then the rocker, the ground last
    joint(doc, "revolute", rim(rod, 0, top=False), rim(crank, 20))
    joint(doc, "revolute", rim(rocker, 0, top=False), rim(base, 60))
    joint(doc, "revolute", rim(crank, 0, top=False), rim(base, 0))
    joints.ground(base)
    joint(doc, "revolute", rim(rod, 50, top=False), rim(rocker, 40))
    side = [0.0]

    def truth(d):
        sizes = [
            sketch_of(called(d, n)).getDatum("length").Value
            for n in ("Base", "Crank", "Rod", "Rocker")
        ]
        c, r = called(d, "Crank"), called(d, "Rocker")
        turned = heading(c)
        options = {s: rocker_angle(*sizes, turned, s)[0] for s in (1.0, -1.0)}
        now = heading(r)
        if not side[0]:
            side[0] = min(options, key=lambda s: apart(options[s], now))
        return [("rocker", apart(now, options[side[0]]), 0.0)]

    m = Mechanism("four-bar", doc, truth, "Revolute 3")
    m.stands("it goes together")
    m.drive([30, 90, 180, 270, 360, 700, 0, -100, 0])
    m.drag(rod, (25, 0, 4), [(-3, 2, 0), (-8, 6, 0), (-12, 3, 0)])
    m.drag(crank, (20, 0, 4), [(-5, 5, 0), (-20, 10, 0), (-40, 0, 0)])
    limited = named(doc, "Revolute 3")
    now = joints.value(limited)[0]
    joints.set_limits(limited, angle={"min": now - 20, "max": now + 35, "rest": None})
    got = joints.drive_until_contact(limited, angle=now + 90)[0]
    check("four-bar: its limit holds", abs(got - now - 35) < 1e-3, got - now)
    m.stands("at its limit")
    joints.set_limits(limited, angle={"min": None, "max": None, "rest": None})
    joints.drive(limited, angle=now)
    before = joints.placements(doc)
    check("four-bar: the rod made longer", resize(doc, called(doc, "Rod"), length=55))
    m.stands("the rod made longer")
    doc.undo()
    after_rebuild(doc)
    check("four-bar: Undo of that", _far(before, joints.placements(doc)) < 1e-3)
    check("four-bar: the base made shorter", resize(doc, called(doc, "Base"), length=56))
    m.stands("the base made shorter")
    m.reopen()
    m.drive([40, 200, 0])


# -- 2 the crank and slider ----------------------------------------------------------------------------
def slider_crank():
    joints = J()
    doc = design("SliderCrank")
    block = plate(doc, "Block", -10, -8, 10, 8, [(0, 0)], (20, -70), 90, 13)
    rod = bar(doc, "Rod", 50, (70, 60), 200)
    crank = bar(doc, "Crank", 20, (-50, -40), 60, -3)
    base = plate(doc, "Base", -30, -20, 90, 20, [(0, 0)])
    joint(doc, "revolute", rim(rod, 50, top=False), rim(block, 0))
    joint(doc, "revolute", rim(rod, 0, top=False), rim(crank, 20))
    joint(doc, "slider", face(block, (0, 0, -1)), face(base, (0, 0, 1)), axes={"slide": "x"})
    joints.ground(base)
    joint(doc, "revolute", rim(crank, 0, top=False), rim(base, 0))

    def truth(d):
        r = sketch_of(called(d, "Crank")).getDatum("length").Value
        rod_ = sketch_of(called(d, "Rod")).getDatum("length").Value
        t = math.radians(heading(called(d, "Crank")))
        b = at(called(d, "Block"), 0)
        half = math.sqrt(rod_**2 - (r * math.sin(t)) ** 2)
        way = 1.0 if b.x > r * math.cos(t) else -1.0
        return [
            ("piston", b.x, r * math.cos(t) + way * half),
            ("on its line", b.y, 0.0),
            ("on the base", b.z, 4.0),
        ]

    m = Mechanism("slider-crank", doc, truth, "Revolute 3")
    m.stands("it goes together")
    m.drive([45, 90, 200, 360, 0])
    joints.drive(named(doc, "Revolute 3"), angle=100)  # (away from the end of the stroke)
    m.drag(block, (5, 0, 4), [(-5, 0, 0), (8, 2, 0), (4, 0, 0)])
    m.drag(crank, (20, 0, 4), [(-5, 5, 0), (-20, 10, 0)])
    joints.drive(named(doc, "Revolute 3"), angle=0)
    slide = named(doc, "Slider 1")
    now = joints.value(slide)[1]
    joints.set_limits(slide, slide={"min": now - 4, "max": now + 6, "rest": None})
    joints.drive_until_contact(named(doc, "Revolute 3"), angle=170)
    got = joints.value(slide)[1]
    check(
        "slider-crank: the piston's limit stops the crank", now - 4.001 <= got <= now + 6.001, got
    )
    m.stands("at the limit")
    joints.set_limits(slide, slide={"min": None, "max": None, "rest": None})
    joints.drive(named(doc, "Revolute 3"), angle=0)
    check("slider-crank: the crank made longer", resize(doc, crank, length=26))
    m.stands("the crank made longer")
    m.reopen()
    m.drive([100, 0])


# -- 3 the scissor lift --------------------------------------------------------------------------------
def scissor_lift():
    """Two stages of crossed bars of 60, seen from the side: the platform stays level at
    2 x 60 sin(angle)."""
    joints = J()
    doc = design("ScissorLift")
    base = plate(doc, "Base", -10, -10, 80, 0, [], z=0)
    foot = bar(doc, "Foot", 10, (0, 0), 0)
    joints.ground(base)
    joint(doc, "rigid", face(foot, (0, 0, -1)), face(base, (0, 0, 1)), offset={"x": 0, "y": 5})
    a1 = bar(doc, "A1", 60, (-20, 60), 30, middle=True)
    b1 = bar(doc, "B1", 60, (100, 10), 150, 20, middle=True)
    a2 = bar(doc, "A2", 60, (30, 100), 35, 5, middle=True)
    b2 = bar(doc, "B2", 60, (90, 90), 140, 0, middle=True)
    top = plate(doc, "Platform", -10, -5, 80, 5, [(0, 0)], (0, 150), 0, 30)
    level = (rim(foot, 0), {"z": 4.0})
    joint(doc, "revolute", rim(b1, 30, top=False), rim(a1, 30))
    joint(doc, "revolute", rim(b2, 30, top=False), rim(a2, 30))
    joint(doc, "revolute", rim(a1, 0, top=False), rim(foot, 0))
    joint(doc, "pinslot", rim(b1, 0, top=False), level[0], offset=level[1], axes={"slide": "x"})
    joint(doc, "revolute", rim(a2, 0, top=False), rim(b1, 60))
    joint(doc, "revolute", rim(b2, 0, top=False), rim(a1, 60), offset={"z": 8.0})
    joint(doc, "revolute", rim(top, 0, top=False), rim(b2, 60))
    joint(
        doc, "pinslot", rim(a2, 60), rim(top, 0, top=False), offset={"z": 4.0}, axes={"slide": "x"}
    )

    def truth(d):
        size = sketch_of(called(d, "A1")).getDatum("length").Value
        t = math.radians(heading(called(d, "A1")))
        foot_, hole_ = at(called(d, "Foot"), 0), at(called(d, "Platform"), 0)
        return [
            ("height", hole_.y - foot_.y, 2 * size * math.sin(t)),
            ("straight above", hole_.x, foot_.x),
            ("level", apart(heading(called(d, "Platform")), 0.0), 0.0),
        ]

    m = Mechanism("scissor lift", doc, truth, "Revolute 3")
    m.stands("it goes together")
    m.drive([10, 25, -15, 0])
    m.drag(top, (40, 0, 4), [(0, 5, 0), (0, 20, 0), (0, -15, 0)])
    for one in (a1, b1, a2, b2):
        resize(doc, one, length=64)
    m.stands("all four bars made longer")
    m.reopen()
    m.drive([12, 0])


# -- 4 the parallel gripper ------------------------------------------------------------------------------
def gripper():
    """Two parallelograms geared together: both jaws stay upright and open by the same amount."""
    joints = J()
    doc = design("Gripper")
    base = plate(doc, "Base", -40, -10, 40, 10, [(-30, 0), (-10, 0), (10, 0), (30, 0)])
    joints.ground(base)
    arms = {}
    for name, turn, where in (
        ("L outer", 104, (-90, 10)),
        ("L inner", 98, (-60, 70)),
        ("R inner", 81, (60, 60)),
        ("R outer", 77, (90, 20)),
    ):
        arms[name] = bar(doc, name, 40, where, turn, 9)
    left = plate(doc, "Left jaw", -25, -5, 5, 40, [(0, 0), (-20, 0)], (-60, 90), 4, 2)
    right = plate(doc, "Right jaw", -5, -5, 25, 40, [(0, 0), (20, 0)], (80, 80), -6, 2)
    joint(doc, "revolute", rim(left, 0, top=False), rim(arms["L inner"], 40))
    joint(doc, "revolute", rim(arms["L inner"], 0, top=False), rim(base, -10))
    joint(doc, "revolute", rim(arms["L outer"], 0, top=False), rim(base, -30))
    joint(doc, "revolute", rim(left, -20, top=False), rim(arms["L outer"], 40))
    joint(doc, "revolute", rim(arms["R inner"], 0, top=False), rim(base, 10))
    joint(doc, "revolute", rim(arms["R outer"], 0, top=False), rim(base, 30))
    joint(doc, "revolute", rim(right, 0, top=False), rim(arms["R inner"], 40))
    joint(doc, "revolute", rim(right, 20, top=False), rim(arms["R outer"], 40))
    start = {n: heading(arms[n]) for n in ("L inner", "R inner")}
    doc.openTransaction("Motion Link")
    joints.create_motion_link(
        doc, named(doc, "Revolute 2"), named(doc, "Revolute 5"), 360.0, 360.0, reverse=True
    )
    doc.commitTransaction()

    def truth(d):
        li, ri = heading(called(d, "L inner")), heading(called(d, "R inner"))
        jaw_l, jaw_r = called(d, "Left jaw"), called(d, "Right jaw")
        t = math.radians(li)
        return [
            ("left jaw upright", apart(heading(jaw_l), 0), 0.0),
            ("right jaw upright", apart(heading(jaw_r), 0), 0.0),
            ("geared", apart(li - start["L inner"], -(ri - start["R inner"])), 0.0),
            ("left jaw", at(jaw_l, 0).x, -10 + 40 * math.cos(t)),
            ("left jaw's height", at(jaw_l, 0).y, 40 * math.sin(t)),
        ]

    m = Mechanism("gripper", doc, truth, "Revolute 2")
    m.stands("it goes together")
    m.drive([10, 25, -8, 0])
    m.drag(left, (0, 30, 4), [(2, 0, 0), (6, 0, 0), (-10, 2, 0)])
    m.reopen()
    m.drive([15, 0])


# -- 5 the gear train with a rack ------------------------------------------------------------------------
def gear_train():
    joints = J()
    doc = design("GearTrain")
    wheels = [
        disc(doc, "Gear %d" % (k + 1), r, where, turn)
        for k, (r, where, turn) in enumerate(
            ((10, (90, 9), 0), (20, (-50, 30), 40), (15, (0, 80), 9))
        )
    ]
    rack = plate(doc, "Rack", -40, -4, 40, 4, [], (0, -60), 0, 12, 6)
    base = plate(doc, "Base", -20, -40, 90, 40, [(0, 0), (30, 0), (65, 0)])
    joints.ground(base)
    for wheel, x in zip(wheels, (0, 30, 65)):
        joint(doc, "revolute", rim(wheel, 0, top=False), rim(base, x))
    joint(
        doc,
        "slider",
        face(rack, (0, 0, -1)),
        face(base, (0, 0, 1)),
        axes={"slide": "x"},
        offset={"y": -19.0},
    )
    g = [named(doc, "Revolute %d" % k) for k in (1, 2, 3)]
    slide = named(doc, "Slider 1")
    joints.create_motion_link(doc, g[0], g[1], 360.0, 180.0, reverse=True)
    joints.create_motion_link(doc, g[1], g[2], 360.0, 480.0, reverse=True)
    joints.create_motion_link(doc, g[2], slide, 360.0, 2 * math.pi * 15)
    zero = at(rack, 0).x

    def truth(d):
        a, b, c = (joints.value(named(d, "Revolute %d" % k))[0] for k in (1, 2, 3))
        moved = abs(at(called(d, "Rack"), 0).x - zero)
        return [
            ("gear 2", b, -a / 2.0),
            ("gear 3", c, -b * 4.0 / 3.0),
            ("rack", moved, abs(math.radians(c) * 15)),
        ]

    m = Mechanism("gear train", doc, truth, "Revolute 1")
    m.stands("it goes together")
    m.drive([90, 360, 725, -200, 0])
    m.drag(wheels[1], (15, 0, 6), [(-3, 6, 0), (-12, 10, 0)])
    joints.set_limits(slide, slide={"min": -20.0, "max": 20.0, "rest": None})
    got = joints.drive_until_contact(g[0], angle=720)[0]
    # 20 mm of the rack: 20 / 15 radians of gear 3, 2/3 of gear 1's turn
    want = math.degrees(20 / 15.0) * 1.5
    check(
        "gear train: the rack's end stops the first gear", abs(abs(got) - want) < 1e-3, (got, want)
    )
    said = joints.past_limits(g[0], 720.0)
    check("gear train: ...and it says which joint", "Slider 1" in said, said)
    joints.set_limits(slide, slide={"min": None, "max": None, "rest": None})
    joints.drive(g[0], angle=0)
    check("gear train: a hole of the base moved", resize(doc, base, hole3=70))
    third = at(wheels[2], 0)
    check(
        "gear train: its gear went along", abs(third.x - 70) < 1e-6 and abs(third.y) < 1e-6, third
    )
    m.reopen()
    zero = at(called(m.doc, "Rack"), 0).x
    m.drive([-30, 90, 0])


# -- 6 the worm drive ------------------------------------------------------------------------------------
def worm_drive():
    """A worm on the base's side and a wheel on its top, their axes square to each other: 30 turns
    for one."""
    joints = J()
    doc = design("Worm")
    base = plate(doc, "Base", -40, -30, 40, 30, [(0, 0)], height=40)
    wheel = disc(doc, "Wheel", 25, (80, 20), 15, 7)
    worm = disc(doc, "Worm", 6, (-70, 10), 80, 30, 50)
    joints.ground(base)
    joint(doc, "revolute", rim(worm, 0, top=False), face(base, (0, -1, 0)))
    joint(doc, "revolute", rim(wheel, 0, top=False), rim(base, 0))
    first, second = named(doc, "Revolute 1"), named(doc, "Revolute 2")
    joints.create_motion_link(doc, first, second, 360.0, 12.0)
    begin = [heading(wheel)]

    def truth(d):
        a, b = joints.value(named(d, "Revolute 1"))[0], joints.value(named(d, "Revolute 2"))[0]
        axis = J().global_placement(called(d, "Worm")).Rotation.multVec(Z)
        return [
            ("the wheel", b, a / 30.0),
            ("really turned", apart(heading(called(d, "Wheel")), begin[0] + b), 0.0),
            ("the worm's axis", abs(axis.y), 1.0),
        ]

    m = Mechanism("worm drive", doc, truth, "Revolute 1")
    m.stands("it goes together")
    m.drive([360, 3600, 5000, -720, 0])
    m.drag(wheel, (20, 0, 6), [(-2, 5, 0), (-8, 14, 0)])
    joints.drive(second, angle=10)
    check("worm drive: driven by its wheel", abs(joints.value(first)[0] - 300) < 1e-6)
    joints.drive(second, angle=0)
    m.reopen()
    m.drive([100, 0])


# -- 7 the Oldham coupling and the universal joint ---------------------------------------------------------
def oldham():
    """Two shafts 8 mm beside each other: the second turns exactly as the first, the middle disc
    runs round the circle through both axes."""
    joints = J()
    doc = design("Oldham")
    base = plate(doc, "Base", -30, -30, 40, 30, [(0, 0), (8, 0)])
    one = disc(doc, "One", 20, (60, 40), 20)
    # (all three turned alike, so that the two slides stand square to each other)
    middle = disc(doc, "Middle", 20, (-60, 30), 20, 11)
    other = disc(doc, "Other", 20, (50, -50), 20, 25)
    joints.ground(base)
    joint(doc, "revolute", rim(one, 0, top=False), rim(base, 0))
    joint(doc, "slider", face(middle, (0, 0, -1)), face(one, (0, 0, 1)), axes={"slide": "x"})
    joint(doc, "revolute", rim(other, 0, top=False), rim(base, 8), offset={"z": 12.0})
    joint(doc, "slider", face(other, (0, 0, -1)), face(middle, (0, 0, 1)), axes={"slide": "y"})
    lead = [heading(other) - heading(one)]

    def truth(d):
        c = at(called(d, "Middle"), 0)
        return [
            (
                "turns alike",
                apart(heading(called(d, "Other")) - heading(called(d, "One")), lead[0]),
                0,
            ),
            ("the middle disc", math.hypot(c.x - 4, c.y), 4.0),
            ("its height", c.z, 10.0),
        ]

    m = Mechanism("Oldham coupling", doc, truth, "Revolute 1")
    m.stands("it goes together")
    m.drive([20, 90, 185, 360, -50, 0])
    m.drag(one, (18, 0, 6), [(-2, 6, 0), (-15, 16, 0)])
    m.reopen()
    m.drive([33, 0])


def universal_joint():
    """Two shafts at 30 degrees, joined by a cross: tan(second) = tan(first) / cos(30), the known
    unevenness of a single universal joint."""
    joints = J()
    doc = design("Universal")
    lean = math.radians(30)
    base = plate(doc, "Base", -30, -30, 30, 30, z=-60)
    cross = plate(doc, "Cross", -10, -10, 10, 10, z=-10, height=20)
    first = plate(doc, "First", -12, -12, 12, 12, z=-40, height=10)
    second = plate(doc, "Second", -12, -12, 12, 12, z=30, height=10)
    second.Placement = App.Placement(V(), App.Rotation(V(0, 1, 0), 30)) * second.Placement
    doc.recompute()
    joints.ground(base)
    for a, b, where in (
        (first, base, face(first, (0, 0, -1))),
        (cross, first, face(cross, (1, 0, 0))),
        (second, base, face(second, (0, 0, 1))),
        (second, cross, face(cross, (0, 1, 0))),
    ):
        doc.openTransaction("As-Built Joint")
        joints.create_as_built_joint(doc, "revolute", a, b, *where)
        code = joints.solve(doc)
        doc.commitTransaction()
        if code:
            check("universal joint: it can be made", False, joints.solve_message(code))
    joints.save_baseline(doc)

    def truth(d):
        a = math.radians(heading(called(d, "First")))
        r = J().global_placement(called(d, "Second")).Rotation
        tilt = App.Rotation(V(0, 1, 0), 30)
        x = tilt.inverted().multVec(r.multVec(V(1, 0, 0)))
        got = math.atan2(x.y, x.x)
        # the first shaft's pin p = (cos a, sin a, 0), the second's square to it and to its own
        # shaft d = (sin b, 0, cos b): d x p, which is (-sin a, cos b cos a) seen along d
        want = math.atan2(math.sin(a), math.cos(lean) * math.cos(a))
        return [("second shaft", apart(math.degrees(got), math.degrees(want)), 0.0)]

    m = Mechanism("universal joint", doc, truth, "Revolute 1", tol=0.02)
    m.stands("it goes together")
    m.drive([30, 60, 90, 135, 180, 300, 360, 0])
    m.drag(first, (11, 0, 10), [(-1, 4, 0), (-8, 10, 0)])
    m.reopen()
    m.drive([45, 0])


# -- 8 the door on its hinge -------------------------------------------------------------------------------
def door_hinge():
    joints = J()
    doc = design("Door")
    frame = plate(doc, "Frame", -20, -5, 20, 5, [(0, 0)])
    door = bar(doc, "Door", 80, (30, 60), 130, 20)
    joints.ground(frame)
    hinge = joint(doc, "revolute", rim(door, 0, top=False), rim(frame, 0), offset={"z": 2.0})
    closed = heading(door)
    doc.openTransaction("Edit Joint Limits")
    joints.set_limits(hinge, angle={"min": 0.0, "max": 110.0, "rest": 0.0})
    doc.commitTransaction()

    def truth(d):
        a = joints.value(named(d, "Revolute 1"))[0]
        door_ = called(d, "Door")
        return [
            ("the angle", min(apart(heading(door_), closed + s * a) for s in (1, -1)), 0.0),
            ("the gap under it", at(door_, 0).z, 6.0),
        ]

    m = Mechanism("door", doc, truth, "Revolute 1")
    m.stands("it goes together, 2 mm above the frame")
    m.drive([30, 110, 0])
    for asked, want in ((200.0, 110.0), (-40.0, 0.0)):
        got = joints.drive_until_contact(hinge, angle=asked)[0]
        check("door: asked for %g it stops at %g" % (asked, want), abs(got - want) < 1e-9, got)
    joints.drive(hinge, angle=0)
    tip = joints.global_placement(door).multVec(V(80, 0, 4))
    hub = joints.global_placement(door).multVec(V(0, 0, 4))
    drag = Drag(door, tip)
    side = 1.0
    joints.drive(hinge, angle=1.0)
    side = 1.0 if apart(heading(door), closed + 1) < 0.5 else -1.0
    joints.drive(hinge, angle=0)
    for a in (20, 50, 80):
        t = math.radians(closed + side * a)
        drag.to(hub + V(80 * math.cos(t), 80 * math.sin(t), 0))
    check("door: dragged open to 80", abs(joints.value(hinge)[0] - 80) < 0.05, joints.value(hinge))
    drag.drop()
    check("door: let go it falls shut (Rest 0)", abs(joints.value(hinge)[0]) < 1e-6)
    # the other way round: the door hung upside down (Flip) keeps its hinge
    doc.openTransaction("Edit Joint")
    data = joints.offsets(hinge)
    data["flip"] = not data["flip"]
    joints._set_json(hinge, joints.PROPS["offset"], data)
    code = joints.align(hinge)
    doc.commitTransaction()
    up = joints.global_placement(door).Rotation.multVec(Z).z
    check("door: Flip turns it over on its hinge", code == 0 and abs(up + 1) < 1e-9, (code, up))
    doc.undo()
    check("door: Undo of Flip", joints.global_placement(door).Rotation.multVec(Z).z > 0.99)
    check("door: made wider", resize(doc, door, length=95))
    m.stands("made wider")
    m.reopen()
    m.drive([45, 0])


# -- 9 the telescopic slide in three stages ------------------------------------------------------------------
def telescope():
    joints = J()
    doc = design("Telescope")
    rails = [
        plate(doc, "Stage %d" % k, -40, -10 + k, 40, 10 - k, [], (30 * k, 50 * k), 0, 9 * k)
        for k in range(4)
    ]
    joints.ground(rails[0])
    for one, other in ((rails[3], rails[2]), (rails[1], rails[0]), (rails[2], rails[1])):
        joint(doc, "slider", face(one, (0, 0, -1)), face(other, (0, 0, 1)), axes={"slide": "x"})
    order = [named(doc, "Slider %d" % k) for k in (2, 3, 1)]  # the stages from the ground out
    for one in order:
        doc.openTransaction("Edit Joint Limits")
        joints.set_limits(one, slide={"min": 0.0, "max": 60.0, "rest": None})
        doc.commitTransaction()

    def truth(d):
        values = [joints.value(named(d, "Slider %d" % k))[1] for k in (2, 3, 1)]
        x = [at(called(d, "Stage %d" % k), 0).x for k in range(4)]
        total = abs(x[3] - x[0])
        return [("how far it is out", total, abs(sum(values)))] + [
            ("stage %d on its rail" % k, at(called(d, "Stage %d" % k), 0).y, 0.0) for k in (1, 2, 3)
        ]

    m = Mechanism("telescope", doc, truth, "Slider 2")
    m.stands("it goes together")
    m.drive([10, 60, 0], slide=True)
    way = 1.0
    joints.drive(order[0], slide=1.0)
    way = 1.0 if at(rails[1], 0).x > 0 else -1.0
    joints.drive(order[0], slide=0.0)
    m.drag(rails[3], (30, 0, 4), [(way * 20, 0, 0), (way * 100, 5, 0), (way * 170, 0, 0)])
    drag = Drag(rails[3], at(rails[3], 30, 0, 4))
    drag.to(at(rails[3], 30, 0, 4) + V(way * 400, 0, 0))
    out = abs(at(rails[3], 0).x)
    check("telescope: pulled further than it goes, 180 mm", abs(out - 180) < 0.01, out)
    drag.session.cancel()
    # linked, every stage goes the same way out
    joints.create_motion_link(doc, order[0], order[1], 10.0, 10.0)
    joints.create_motion_link(doc, order[1], order[2], 10.0, 10.0)
    m.drive([25, 0], slide=True)
    joints.drive(order[0], slide=20.0)
    values = [round(joints.value(j)[1], 6) for j in order]
    check("telescope: linked, all three go out alike", values == [20.0, 20.0, 20.0], values)
    data = {
        "joints": [j.Name for j in order],
        "keys": {order[0].Name: [[0, 0.0], [100, 60.0]], order[1].Name: [], order[2].Name: []},
    }
    joints.drive(order[0], slide=0.0)
    start = joints.placements(doc)
    joints.study_pose(doc, data, 50)
    check("telescope: a study at step 50 has it 90 mm out", abs(abs(at(rails[3], 0).x) - 90) < 0.01)
    joints.apply_placements(doc, start)
    m.reopen()
    m.drive([30, 0], slide=True)


# -- 10 the belt drive ---------------------------------------------------------------------------------------
def belt_drive():
    """Three pulleys on one belt (motion links the same way round); a study turns two of them that
    are not linked against each other."""
    joints = J()
    doc = design("Belt")
    base = plate(doc, "Base", -30, -30, 130, 30, [(0, 0), (50, 0), (100, 0)])
    joints.ground(base)
    pulleys = [
        disc(doc, "Pulley %d" % (k + 1), r, (200, 40 * k), 10 * k)
        for k, r in enumerate((20, 10, 15))
    ]
    for pulley, x in zip(pulleys, (0, 50, 100)):
        joint(doc, "revolute", rim(pulley, 0, top=False), rim(base, x))
    p = [named(doc, "Revolute %d" % k) for k in (1, 2, 3)]
    one = joints.create_motion_link(doc, p[0], p[1], 360.0, 720.0)
    joints.create_motion_link(doc, p[1], p[2], 360.0, 240.0)

    def truth(d):
        a, b, c = (joints.value(named(d, "Revolute %d" % k))[0] for k in (1, 2, 3))
        return [("pulley 2", b, 2 * a), ("pulley 3", c, a * 20 / 15.0)]

    m = Mechanism("belt drive", doc, truth, "Revolute 1")
    m.stands("it goes together")
    m.drive([45, 400, -90, 0])
    m.drag(pulleys[2], (12, 0, 6), [(-2, 6, 0), (-12, 10, 0)])
    doc.openTransaction("Edit Motion Link")
    joints.set_motion_link(one, p[0], p[1], 360.0, 720.0, reverse=True)
    doc.commitTransaction()
    joints.drive(p[0], angle=30)
    check("belt drive: crossed (Reverse)", abs(joints.value(p[1])[0] + 60) < 1e-6)
    joints.drive(p[0], angle=0)
    doc.undo()
    m.stands("Undo of Reverse")
    m.reopen()
    m.drive([60, 0])


CASES = (
    four_bar,
    slider_crank,
    scissor_lift,
    gripper,
    gear_train,
    worm_drive,
    oldham,
    universal_joint,
    door_hinge,
    telescope,
    belt_drive,
)


def main(only=None):
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        began = time.time()
        try:
            case()
        except Exception:
            check(case.__name__ + " ran", False, traceback.format_exc())
        print("mechanisms time %s %.1f s" % (case.__name__, time.time() - began), flush=True)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("mechanisms done %d" % COUNT[0], flush=True)
