# SPDX-License-Identifier: LGPL-2.1-or-later
"""Assemblies built the way people build them, carelessly, in real FreeCAD without a window (the
stranger's test of 2026-12-22, hunt-reports/assembly-workflows.md):

    freecadcmd -c "from Fission180Tests.headless import assembly_workflows_check as c; c.main()"

  frame    60 components: a module of beams with a sub-assembly and screws, pasted three times,
           joined; a parameter, Undo, Redo, a rename, a copy made inside the original, saved and
           opened, the original deleted, Undo, all of it scaled
  lamp     drawn in place part on part (a post on the base's own face), hinged; an early step and a
           parameter changed, five Undos and Redos, put into one component, Paste New, a part deleted
  drawer   a slide, a Hardware screw, a pattern of the drawer by parameters, the first drawer deleted
  gripper  12 parts in files of their own, linked and joined; parts changed in their files, Get
           Latest; the project folder moved, a part's file moved, one deleted, Break Link

After every step: the joints hold, none lost its place, no step has an error.
Prints "[Fission 180] workflow ok|BAD <what>", then "[Fission 180] workflow done <n>".
"""

import os
import shutil
import tempfile

import FreeCAD as App

from Fission180Tests.headless.component_parity_check import _box, _errors, _extent, _face, _tree
from fission180 import component_pattern as cp
from fission180 import components, hardware, instances, joints, parameters, scale
from fission180 import design_insert as di

V = App.Vector
_count = [0]


def _say(ok, *what):
    _count[0] += 1
    text = " ".join(str(w) for w in what)
    print("[Fission 180] workflow %s %s" % ("ok" if ok else "BAD", text), flush=True)


def _note(*what):
    print("[Fission 180] workflow note", *what, flush=True)


def step(doc, name, f):
    doc.openTransaction(name)
    try:
        r = f()
    except Exception:
        doc.abortTransaction()
        raise
    doc.commitTransaction()
    doc.recompute()
    return r


def settle(g):
    joints.repair_references(g)
    joints.follow_geometry(g)
    if joints.needs_solve(g):
        joints.solve(g)
    g.recompute()
    instances.sync(g)
    g.recompute()
    return (all((joints.satisfied(j) for j in joints.joints(g))), joints.lost_joints(g), _errors(g))


OK = (True, [], [])


def pick(g, c, z):
    b = components.bodies_in(g, c)[0]
    p = joints.Pick(c, b, _face(b, z))
    return (p, [s for s in joints.snap_candidates(p) if s["kind"] == "centre"][0])


def reopen(g):
    path = os.path.join(tempfile.mkdtemp(), g.Name + ".FCStd")
    g.saveAs(path)
    App.closeDocument(g.Name)
    return App.openDocument(path)


def by(g, l):
    f = [c for c in components.list_components(g) if c.Label == l]
    return f[0] if len(f) == 1 else f


def frame():
    g = App.newDocument("Frame")
    g.UndoMode = 1
    parameters.add_user(g, "Side", "mm", "40")

    def beam(par, l, size, at):
        c = components.new_component(g, l, par)
        c.Placement.Base = V(*at)
        b, x = _box(g, c, size)
        x.setExpression("Width", "Parameters.Side")
        return c

    def module():
        m = components.new_component(g, "Module")
        for i in range(4):
            beam(m, "Leg%d" % (i + 1), (40, 40, 600), (i % 2 * 400, i // 2 * 400, 0))
        t = components.new_component(g, "Top", m)
        t.Placement.Base = V(0, 0, 600)
        for i in range(4):
            beam(t, "Rail%d" % (i + 1), (440, 40, 40), (0, i * 130, 0))
        plate = beam(t, "Plate", (440, 440, 5), (0, 0, 40))
        s = components.new_component(g, "Screw", t)
        s.Placement.Base = V(10, 10, 45)
        _box(g, s, (6, 6, 4))
        g.recompute()
        for k in range(3):
            i = instances.make_instance(s)
            i.Placement.Base = V(10 + 420 * ((k + 1) % 2), 10 + 420 * ((k + 1) // 2), 45)
        return m

    m = step(g, "module", module)
    ref = _tree(g, m)
    copies = [step(g, "Paste", lambda: instances.make_instance(m)) for _ in range(3)]
    for i, c in enumerate(copies):
        c.Placement = App.Placement(V(1000 * (i + 1), 0, 0), App.Rotation(V(0, 0, 1), 90 * i))
    g.recompute()
    _say(
        len(components.list_components(g)) >= 60,
        "frame components",
        len(components.list_components(g)),
    )
    for i, c in enumerate(copies):
        _say(
            all(
                (
                    k.replace(c.Label, m.Label, 1) in ref
                    and abs(v[0] - ref[k.replace(c.Label, m.Label, 1)][0]) < 0.001
                    for k, v in _tree(g, c).items()
                )
            )
            and len(_tree(g, c)) == len(ref),
            "copy whole",
            c.Label,
            len(_tree(g, c)),
            len(ref),
        )
    js = []
    for a, b in ((m, copies[0]), (copies[0], copies[1]), (copies[1], copies[2])):
        js.append(step(g, "rigid", lambda: joints.create_as_built_joint(g, "rigid", a, b)))
    _say(settle(g) == OK, "rigid joints", settle(g))
    step(g, "side", lambda: parameters.set_user(g, "Side", "50"))
    s = settle(g)
    v = [round(sum((x[0] for x in _tree(g, c).values()))) for c in [m] + copies]
    _say(s == OK and len(set(v)) == 1, "Side 50: all four the same", v, s)
    g.undo()
    g.recompute()
    settle(g)
    _say(abs(_tree(g, m)["Module/Leg1/Body1"][0] - 960000) < 0.001, "undo")
    g.redo()
    g.recompute()
    settle(g)
    step(g, "ren", lambda: setattr(m, "Label", "Unit"))
    settle(g)
    _say(
        sorted((c.Label for c in copies)) == ["Unit:2", "Unit:3", "Unit:4"],
        "rename",
        [c.Label for c in copies],
    )
    top = by(g, "Top")
    top = [c for c in ([top] if not isinstance(top, list) else top) if not components.is_holder(c)][
        0
    ]
    step(g, "inner copy", lambda: instances.make_instance(top))
    settle(g)
    n = [len(_tree(g, c)) for c in [m] + copies]
    _say(len(set(n)) == 1, "an inner copy shows in all", n)
    g = reopen(g)
    m = by(g, "Unit")
    s = settle(g)
    n = [len(_tree(g, by(g, l))) for l in ("Unit", "Unit:2", "Unit:3", "Unit:4")]
    _say(s == OK and len(set(n)) == 1, "reopened", s, n)
    g.UndoMode = 1
    where = _tree(g, by(g, "Unit:3"))
    components.remove(g, m)
    s = settle(g)
    _say(
        s == OK, "original deleted", s, sorted((c.Label for c in components.components_in(g, None)))
    )
    left = components.components_in(g, None)
    n = [len(_tree(g, c)) for c in left]
    _say(len(left) == 3 and len(set(n)) == 1, "three whole", n)
    inst = [c for c in left if instances.is_instance(c)]
    _say(len(inst) == 2, "two repeat one")
    g.undo()
    g.recompute()
    s = settle(g)
    _say(s == OK and len(components.components_in(g, None)) == 4, "undo of the delete", s)
    un = by(g, "Unit")
    b = scale.bodies_of_component(un)

    def sc():
        l = scale.make(b[0], b[0].Tip, None, {"uniform": True, "factor": 0.5})
        scale.sync_bodies(l, b[1:])
        return l

    step(g, "scale", sc)
    s = settle(g)
    v = [
        round(sum((x[0] for x in _tree(g, c).values()))) for c in components.components_in(g, None)
    ]
    _say(s[2] == [] and len(set(v)) == 1, "scaled: all four", v, s)
    App.closeDocument(g.Name)


def lamp():
    g = App.newDocument("Lamp")
    g.UndoMode = 1
    parameters.add_user(g, "Reach", "mm", "150")
    base = components.new_component(g, "Base")
    bb, bx = _box(g, base, (100, 100, 15))
    g.recompute()
    post = components.new_component(g, "Post")
    pb = components.new_body_in(g, post)
    ref = components.reference_binder(pb, bx, [_face(bb, 15)])
    g.recompute()
    pad = pb.newObject("PartDesign::Pad", "Pad")
    sk = pb.newObject("Sketcher::SketchObject", "Sk")
    import Part

    sk.AttachmentSupport = [(ref, "Face1")]
    sk.MapMode = "FlatFace"
    g.recompute()
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 8))
    pad.Profile = sk
    pad.Length = 200
    g.recompute()
    arm = components.new_component(g, "Arm")
    arm.Placement.Base = V(0, 0, 250)
    ab, ax = _box(g, arm, (150, 12, 12))
    ax.setExpression("Length", "Parameters.Reach")
    head = components.new_component(g, "Head")
    head.Placement.Base = V(200, 0, 250)
    _box(g, head, (40, 40, 30))
    g.recompute()
    _say(_errors(g) == [], "lamp drawn", _errors(g), _extent(pb))
    step(g, "g", lambda: joints.ground(base))
    step(g, "j1", lambda: joints.create_as_built_joint(g, "rigid", post, base))
    pp = joints.Pick(post, pb, _face(pb, 215.0))
    ps = [s for s in joints.snap_candidates(pp) if s["kind"] in ("circle", "centre")][0]

    def hinge():
        j = joints.create_joint(g, "revolute", *pick(g, arm, 0), pp, ps)
        joints.set_offset(j, x=60.0)
        joints.align(j, first=True)
        return j

    j2 = step(g, "j2", hinge)

    def tip():
        j = joints.create_joint(g, "revolute", *pick(g, head, 30), *pick(g, arm, 0))
        joints.align(j, first=True)
        return j

    j3 = step(g, "j3", tip)
    s = settle(g)
    _say(s == OK, "joined", s)
    step(g, "higher", lambda: setattr(bx, "Height", 25))
    s = settle(g)
    _say(
        s == OK and _extent(pb)[2] == 25.0,
        "base 25: post sits on it",
        s,
        _extent(pb),
        post.Placement.Base,
    )
    step(g, "reach", lambda: parameters.set_user(g, "Reach", "220"))
    s = settle(g)
    _say(s == OK, "reach 220", s)
    joints.drive(j2, angle=40)
    s = settle(g)
    _say(s == OK and abs(joints.value(j2)[0] - 40) < 0.001, "hinge 40", joints.value(j2), s)
    for _ in range(5):
        g.undo()
    g.recompute()
    s1 = settle(g)
    for _ in range(5):
        g.redo()
    g.recompute()
    s = settle(g)
    _say(s1[1:] == ([], []) and s == OK, "5 undo, 5 redo", s1, s)
    lampc = step(g, "top", lambda: components.new_component(g, "Desk lamp"))

    def intoit():
        for c in (base, post, arm, head):
            components.place(c, lampc)

    t = _extent(ab)
    step(g, "into", intoit)
    s = settle(g)
    _say(s == OK and _extent(ab) == t, "all moved into one component", s, _extent(ab), t)
    g = reopen(g)
    s = settle(g)
    _say(s == OK, "reopened", s)
    l = by(g, "Desk lamp")
    c = step(g, "paste new", lambda: instances.paste_new(l))
    s = settle(g)
    _say(s == OK and len(joints.joints(g)) == 6, "Paste New with joints", s, len(joints.joints(g)))
    _say(
        not [
            o.Label
            for o in components.reference_source and g.Objects
            if components.is_reference(o)
            and components.is_inside(o.getParentGeoFeatureGroup() or o, c)
            and (not components.is_inside(components.body_of(components.reference_source(o)[0]), c))
        ],
        "the copy's post is drawn on the copy's base",
    )
    g.UndoMode = 1
    components.remove(g, by(g, "Post") if not isinstance(by(g, "Post"), list) else by(g, "Post")[0])
    s = settle(g)
    _say(s[1] == [] and s[2] == [], "post deleted", s, len(joints.joints(g)))
    g.undo()
    g.recompute()
    s = settle(g)
    _say(s == OK and len(joints.joints(g)) == 6, "undo", s)
    App.closeDocument(g.Name)


def drawer():
    g = App.newDocument("Drawers")
    g.UndoMode = 1
    parameters.add_user(g, "Tall", "mm", "100")
    parameters.add_user(g, "Rows", "", "4")
    case = components.new_component(g, "Case")
    cb, cx = _box(g, case, (420, 320, 20))
    g.recompute()
    step(g, "g", lambda: joints.ground(case))
    d = components.new_component(g, "Drawer")
    d.Placement.Base = V(10, 0, 30)
    db, dx = _box(g, d, (400, 300, 90), "Front")
    handle = components.new_component(g, "Handle", d)
    handle.Placement.Base = V(150, -20, 40)
    hb, hx = _box(g, handle, (100, 20, 10))
    hole = db.newObject("PartDesign::SubtractiveCylinder", "Hole")
    hole.Radius = 2.2
    hole.Height = 400
    hole.Placement = App.Placement(V(200, -1, 45), App.Rotation(V(1, 0, 0), -90))
    g.recompute()
    slide = step(
        g, "slide", lambda: joints.create_as_built_joint(g, "slider", d, case, *pick(g, case, 20))
    )
    _say(settle(g) == OK, "drawer slides", settle(g))

    def rim():
        for i, e in enumerate(hole.Shape.Edges):
            c = getattr(e, "Curve", None)
            if c is not None and c.TypeId == "Part::GeomCircle" and (abs(c.Center.y) < 1e-06):
                return "Edge%d" % (i + 1)

    pk = (hole, rim(), V(200 + 10, 0, 30 + 45))

    def screw():
        o = hardware.fit_to_place({"standard": "iso4762", "length": 12}, hardware.spot(*pk))
        s = hardware.make(g, pk, o)
        g.recompute()
        hardware.join(s)
        return s

    sc = step(g, "Hardware", screw)
    part = hardware.component_of(sc)
    s = settle(g)
    _say(
        s == OK,
        "screw in",
        part.Label,
        s,
        components.container_of(part) and components.container_of(part).Label,
    )
    ax = {f.Role: f for f in case.Origin.OriginFeatures}

    def pat():
        return cp.build(
            "rectangular",
            {
                "pattern_type": "components",
                "objects": [(d, "")],
                "direction": (ax["Z_Axis"], ""),
                "quantity": 4,
                "distance": 100.0,
                "direction_type": "one",
                "distribution": "spacing",
                "expressions": {"quantity": "Rows", "distance": "Tall"},
            },
        )

    try:
        pt = step(g, "Pattern", pat)
    except Exception as e:
        _note("pat", repr(e))
        raise
    n = len(cp.copies(pt))
    s = settle(g)
    _say(n == 3 and s == OK, "4 drawers", n, s, _errors(g))
    ref = _tree(g, d)
    _say(
        all((len(_tree(g, c)) == len(ref) for c in cp.copies(pt))),
        "handles in every drawer",
        [len(_tree(g, c)) for c in cp.copies(pt)],
        len(ref),
    )
    step(g, "rows", lambda: parameters.set_user(g, "Rows", "6"))
    cp.follow_counts(g)
    g.recompute()
    s = settle(g)
    _say(len(cp.copies(pt)) == 5 and s == OK, "6 rows", len(cp.copies(pt)), s)
    joints.drive(slide, slide=-100)
    s = settle(g)
    y = [_extent(components.bodies_in(g, c)[0])[:3] for c in [d] + cp.copies(pt)]
    _note("open one drawer:", y)
    joints.drive(slide, slide=0)
    settle(g)
    step(g, "wider", lambda: setattr(hx, "Length", 140))
    settle(g)
    _say(
        all(
            (
                abs(v[0] - 28000) < 1e-06
                for c in [d] + cp.copies(pt)
                for k, v in _tree(g, c).items()
                if "Handle" in k
            )
        ),
        "handles 140 wide in all",
    )
    g = reopen(g)
    s = settle(g)
    d = by(g, "Drawer")
    pt = [o for o in g.Objects if cp.is_component_pattern(o)][0]
    _say(s == OK and len(cp.copies(pt)) == 5, "reopened", s, len(cp.copies(pt)))
    g.UndoMode = 1
    before = sorted((_extent(components.bodies_in(g, c)[0])[2] for c in [d] + cp.copies(pt)))
    components.remove(g, d)
    s = settle(g)
    left = [c for c in components.components_in(g, None) if c.Label != "Case"]
    after = sorted((_extent(components.bodies_in(g, c)[0])[2] for c in left))
    _say(s == OK and after == before[1:], "first drawer deleted: the others stay", s, after, before)
    g.undo()
    g.recompute()
    s = settle(g)
    _say(
        s == OK and len(cp.copies([o for o in g.Objects if cp.is_component_pattern(o)][0])) == 5,
        "undo",
        s,
    )
    lab = [c.Label for c in components.list_components(g)]
    _say(not [l for l in lab if l.endswith("001")], "names", sorted(set(lab)))


def gripper():
    root = tempfile.mkdtemp(prefix="grip ")
    D = os.path.join(root, "Project")
    os.makedirs(D + "/parts")
    sizes = {
        "Palm": (60, 40, 10),
        "Motor": (20, 20, 30),
        "Horn": (12, 12, 3),
        "FingerL": (10, 8, 50),
        "FingerR": (10, 8, 50),
        "PadL": (4, 8, 20),
        "PadR": (4, 8, 20),
        "GearL": (16, 16, 4),
        "GearR": (16, 16, 4),
        "Cover": (60, 40, 3),
        "Mount": (40, 40, 6),
        "Spacer": (8, 8, 12),
    }
    for n, s in sizes.items():
        d = App.newDocument(n)
        parameters.add_user(d, "Tall", "mm", str(s[2]))
        b, x = _box(d, None, s, n)
        x.setExpression("Height", "Parameters.Tall")
        if n == "Motor":
            c = components.new_component(d, "Shaft")
            c.Placement.Base = V(8, 8, 30)
            _box(d, c, (4, 4, 8))
        d.recompute()
        d.saveAs("%s/parts/%s.FCStd" % (D, n))
        App.closeDocument(d.Name)
    g = App.newDocument("Gripper")
    g.UndoMode = 1
    g.saveAs(D + "/Gripper.FCStd")
    comps = {}
    t = 0
    for i, n in enumerate(sizes):
        o = App.openDocument("%s/parts/%s.FCStd" % (D, n), True)
        App.setActiveDocument(g.Name)
        comps[n] = step(g, "Insert", lambda: di.insert_linked(g, o))
        comps[n].Placement.Base = V(80 * i, 0, 0)
        g.recompute()
    _note("time insert 12: %.2f" % (0 - t))

    def pk(n, z):
        c = comps[n]
        b = components.bodies_in(g, c)[0]
        p = joints.Pick(c, b, _face(b, z))
        return (p, [s for s in joints.snap_candidates(p) if s["kind"] == "centre"][0])

    def J(kind, a, za, b, zb, **o):

        def f():
            j = joints.create_joint(g, kind, *pk(a, za) + pk(b, zb))
            if o:
                joints.set_offset(j, **o)
            joints.align(j, first=True)
            return j

        j = step(g, "Joint", f)
        g.recompute()
        return j

    joints.ground(comps["Mount"])
    Js = [
        J("rigid", "Palm", 0, "Mount", 6),
        J("rigid", "Motor", 0, "Palm", 10, x=-15.0),
        J("rigid", "Spacer", 0, "Palm", 10, x=20.0),
        J("revolute", "GearL", 0, "Palm", 10, y=-10.0),
        J("revolute", "GearR", 0, "Palm", 10, y=10.0),
        J("rigid", "FingerL", 0, "GearL", 4),
        J("rigid", "FingerR", 0, "GearR", 4),
        J("rigid", "PadL", 0, "FingerL", 50),
        J("rigid", "PadR", 0, "FingerR", 50),
        J("rigid", "Cover", 0, "Spacer", 12),
    ]

    def sat():
        joints.repair_references(g)
        joints.follow_geometry(g)
        if joints.needs_solve(g):
            joints.solve(g)
        g.recompute()
        return (all((joints.satisfied(j) for j in joints.joints(g))), joints.lost_joints(g))

    _say(sat() == (True, []), "12 inserted, 10 joints", sat())
    z0 = comps["PadL"].Placement.Base.z
    _say(abs(z0 - (6 + 10 + 4 + 50)) < 1e-06, "PadL height", z0)
    g.save()
    for n, h in (("Palm", 18), ("FingerL", 70), ("Motor", 40)):
        d = [
            x
            for x in App.listDocuments().values()
            if x.Label == n or os.path.basename(x.FileName) == n + ".FCStd"
        ][0]
        _note("partial", n, getattr(d, "Partial", None))
        App.setActiveDocument(d.Name)
        parameters.set_user(d, "Tall", str(h))
        d.recompute()
        d.save()
    App.setActiveDocument(g.Name)
    _say(
        sorted((c.Label for c in di.linked_components(g) if di.out_of_date(c)))
        == ["FingerL", "Motor", "Palm"],
        "3 out of date",
    )
    t = 0
    for n in ("Palm", "FingerL", "Motor"):
        di.get_latest(comps[n])
    _note("time get latest: %.2f" % (0 - t))
    s = sat()
    _say(s == (True, []), "after Get Latest", s)
    _say(
        abs(comps["PadL"].Placement.Base.z - (6 + 18 + 4 + 70)) < 1e-06,
        "PadL follows",
        comps["PadL"].Placement.Base.z,
    )
    comps["Palm"].Label = "Hand"
    comps["GearL"].Label = "Left gear"
    g.recompute()
    di.get_latest(comps["Palm"])
    _say(comps["Palm"].Label == "Hand", "a rename stays", comps["Palm"].Label)
    g.save()
    names = [d for d in App.listDocuments()]
    for d in names:
        if d in App.listDocuments():
            App.closeDocument(d)
    E = os.path.join(root, "Moved elsewhere")
    shutil.move(D, E)
    g = App.openDocument(E + "/Gripper.FCStd")
    comps = {
        os.path.splitext(os.path.basename(getattr(c, di.LINKED_FILE)))[0]: c
        for c in di.linked_components(g)
    }
    _say(len(comps) == 12 and (not di.broken(g)), "folder moved: nothing broken", di.broken(g))
    s = sat()
    _say(s == (True, []), "folder moved: joints", s)
    _say(not any((di.out_of_date(c) for c in comps.values())), "folder moved: up to date")
    _say(
        [o.FileName for o in App.listDocuments().values() if D in o.FileName] == [],
        "links go to the new folder",
    )
    for d in list(App.listDocuments()):
        if d in App.listDocuments():
            App.closeDocument(d)
    os.makedirs(E + "/old")
    shutil.move(E + "/parts/GearL.FCStd", E + "/old/GearL.FCStd")
    os.remove(E + "/parts/Cover.FCStd")
    g = App.openDocument(E + "/Gripper.FCStd")
    comps = {
        os.path.splitext(os.path.basename(getattr(c, di.LINKED_FILE)))[0]: c
        for c in di.linked_components(g)
    }
    _note(
        "broken now",
        di.broken(g),
        [
            (c.Label, [round(b.Shape.Volume) for b in components.bodies_in(g, c, recursive=True)])
            for c in di.linked_components(g)
            if c.Label in di.broken(g)
        ],
    )
    g.recompute()
    s = sat()
    _say(s == (True, []), "one moved, one deleted: joints", s)
    _say(
        all(
            (
                b.Shape.Volume > 0
                for c in di.linked_components(g)
                for b in components.bodies_in(g, c, recursive=True)
            )
        ),
        "shapes kept",
    )
    di.get_latest(comps["GearL"])
    _say(
        comps["GearL"].Fission180LinkedFile == "old/GearL.FCStd" and di.broken(g) == ["Cover"],
        "the moved file is found",
        comps["GearL"].Fission180LinkedFile,
        di.broken(g),
    )
    try:
        di.get_latest(comps["Cover"])
        _say(False, "no reason")
    except ValueError as e:
        _say(True, "Get Latest says:", e)
    vol = components.bodies_in(g, comps["Cover"])[0].Shape.Volume
    step(g, "Break Link", lambda: di.break_link(comps["Cover"]))
    s = sat()
    _say(
        s == (True, [])
        and (not di.is_linked(comps["Cover"]))
        and (abs(components.bodies_in(g, comps["Cover"])[0].Shape.Volume - vol) < 1e-06),
        "Break Link keeps the solid",
        s,
    )
    os.makedirs(E + "/other")
    shutil.move(E + "/parts/Motor.FCStd", E + "/other/Motor.FCStd")
    g.save()
    for d in list(App.listDocuments()):
        if d in App.listDocuments():
            App.closeDocument(d)
    g = App.openDocument(E + "/Gripper.FCStd")
    _note("opened", di.on_opened(g))
    g.recompute()
    _say(di.broken(g) == [], "opened: Motor found by itself", di.broken(g))
    m = [c for c in di.linked_components(g) if c.Label == "Motor"][0]
    _say(
        [r.Label for r in di.linked_rows(m)] == ["Shaft"],
        "its Shaft still inside",
        [r.Label for r in di.linked_rows(m)],
    )
    s = sat()
    _say(s == (True, []), "and joints", s, _errors(g))
    _say(
        len(components.list_components(g)) == 13,
        "13 components",
        len(components.list_components(g)),
    )


def reread():
    """A linked design read again from its file: the copies find their bodies again, also two
    bodies of one name."""
    folder = tempfile.mkdtemp(prefix="fission180 reread ")
    part = App.newDocument("Pair")
    boxes = {}
    for label, size in (("Left", 10), ("Right", 20)):
        boxes[label] = _box(part, components.new_component(part, label), (size, size, size))[1]
    part.recompute()
    part.saveAs(os.path.join(folder, "Pair.FCStd"))
    g = App.newDocument("Holder")
    g.saveAs(os.path.join(folder, "Holder.FCStd"))
    comp = di.insert_linked(g, part)
    boxes["Left"].Height = 40
    part.recompute()
    part.save()
    di.get_latest(comp)
    found = {k: v[0] for k, v in _tree(g, comp).items()}
    wanted = {"Pair/Left/Body1": 4000.0, "Pair/Right/Body1": 8000.0}
    _say(found == wanted and not di.broken(g), "read again without a tab", found, di.broken(g))


def configured():
    """Two inserted configurations of one design (30 x 15 x 5 less the 4 x 4 x 5 hole: 2170), its
    file moved, then deleted: Break Link finds the moved one, and keeps the solid of the gone one."""
    from Fission180Tests.headless import configurations_check as cc

    folder = tempfile.mkdtemp(prefix="fission180 configured ")
    os.mkdir(os.path.join(folder, "parts"))
    source, _ids, wide, _single = cc._source(folder)
    path = source.FileName
    g = App.newDocument("Rack")
    g.saveAs(os.path.join(folder, "Rack.FCStd"))
    for gone in (False, True):
        comp = di.insert_linked(g, source, configuration=wide)
        g.recompute()
        before = sorted(round(b.Shape.Volume, 3) for b in di._bodies_of(comp))
        g.save()
        rack = g.FileName
        App.closeDocument(g.Name)
        App.closeDocument(source.Name)
        there = os.path.join(folder, "parts", os.path.basename(path))
        shutil.move(path, there)
        if gone:
            os.remove(there)
        g = App.openDocument(rack)
        comp = [c for c in components.list_components(g) if di.is_linked(c)][0]
        made = di.break_link(comp)
        g.recompute()
        after = sorted(round(b.Shape.Volume, 3) for b in made)
        what = "configuration, file %s: Break Link" % ("deleted" if gone else "moved")
        _say(before == after and 2170.0 in after, what, before, after, _errors(g))
        left = [p for p in comp.PropertiesList if p.startswith("Fission180Linked")]
        _say(not left and not _errors(g), "nothing of the link left", left, _errors(g))
        if not gone:
            _say(all(len(b.Group) > 1 for b in made), "with its steps", [len(b.Group) for b in made])
            shutil.move(there, path)
            source = App.openDocument(path)


def main(only=()):
    group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    before = group.GetBool("DuplicateLabels", False)
    group.SetBool("DuplicateLabels", True)
    try:
        for run in (frame, lamp, drawer, gripper, reread, configured):
            if only and run.__name__ not in only:
                continue
            try:
                run()
            except Exception as exc:
                import traceback

                traceback.print_exc()
                _say(False, "%s: %r" % (run.__name__, exc))
            for name in list(App.listDocuments()):
                if name in App.listDocuments():
                    App.closeDocument(name)
    finally:
        group.SetBool("DuplicateLabels", before)
    print("[Fission 180] workflow done %d" % _count[0], flush=True)
