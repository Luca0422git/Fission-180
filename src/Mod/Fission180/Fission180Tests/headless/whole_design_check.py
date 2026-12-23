# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whole designs whose first sketch or configuration changes (gaps G-01, G-05, G-66; real FreeCAD, no window).

    freecadcmd -c "from Fission180Tests.headless import whole_design_check as c; c.main()"
    FISSION180_WHOLE=ten,rows

  ten    an assembly of ten: a base with a post and eight holes in two patterns, a screw jointed into each
         hole and a lid on the post, all as components. The base's first sketch: longer, a corner cut off, a hole
         before all others, its right side an arc, thicker; the pattern to three and back; its rounds off;
         undone and redone, saved and opened again. Where each screw stands is worked out with the numbers of
         the drawing
  rows   the parts of edits_kept_check.py with a table of configurations (sizes of the first sketch and Extrude, steps
         switched off, the count of a pattern): 14 random switches between the rows, now and then undone; after each the
         part is the one built from the start with that row's values, step by step

Prints "whole ok|BAD <what>" and "whole done <n>"."""

import os
import random
import shutil
import tempfile
import traceback

import FreeCAD as App
import Part as P

from Fission180Tests.headless import edits_kept_check as ek
from Fission180Tests.headless import hard_edits as hard
from Fission180Tests.headless.edits_kept_check import DOWN, UP, chamfer, circle, disc, extrude, face, fillet, line, rect, sketch

V = App.Vector
_count = [0]


def _say(ok, what, detail=""):
    _count[0] += 1
    print("\nwhole %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


# -- an assembly of ten --------------------------------------------------------------------------------
PITCH = 24


def _base(p):
    w, h = p["w"], p["h"]
    corners = [(0, 0), (w, 0), (0, 60)]
    return [
        sketch("s1", "XY", [rect("base", 0, 0, w, 60)]), extrude("e1", "s1", h, "new_body"),
        fillet("f1", {"any_of": [line(UP, x=x, y=y) for x, y in corners]}, 5),
        sketch("s2", "XY", [disc("post", 45, 30, 7)], h, face(UP, z=h)), extrude("e2", "s2", 18),
        sketch("s3", "XY", [disc("bolt", 10, 10, 2.5)], h, face(UP, z=h)), extrude("e3", "s3", 60, "cut", flip=True),
        {"op": "rectangular_pattern", "id": "p1", "features": ["e3"], "direction": "X", "quantity": 4,
         "distance": PITCH, "distribution": "spacing", "direction2": "Y", "quantity2": 2, "distance2": 40,
         "distribution2": "spacing"},
        chamfer("c1", circle(7, z=h + 18), 1),
        fillet("f2", circle(7, z=h), 1.5),
    ]  # fmt: skip


def _pin(doc, label, r, long_, head):
    from fission180 import components

    body = components.new_body_in(doc, None, label=label + " body")
    s = body.newObject("Sketcher::SketchObject", "Turned")
    s.AttachmentSupport = [(next(f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"), "")]
    s.MapMode = "FlatFace"
    s.addGeometry(P.Circle(V(), V(0, 0, 1), r), False)
    pad = body.newObject("PartDesign::Pad", "Shank")
    pad.Profile, pad.Length = s, long_
    body.Tip = pad
    doc.recompute()
    part = components.from_bodies(doc, [body], label=label)[0]
    part.Placement = App.Placement(V(200 + 9 * r, head, 40), App.Rotation(V(1, 0, 0), 20))
    return part


def _round_pick(part, r, at, tell):
    """(pick, snap) of the round edge of radius r nearest to `at` (in the part's own place)."""
    from fission180 import joints

    body = [o for o in part.Group if o.TypeId == "PartDesign::Body"][0]
    best = None
    for i, e in enumerate(body.Shape.Edges, 1):
        if isinstance(e.Curve, P.Circle) and abs(e.Curve.Radius - r) < 1e-6:
            far = (e.Curve.Center - at).Length
            if best is None or far < best[0]:
                best = (far, i)
    if best is None or best[0] > 1e-3:
        raise ValueError("no rim for %s" % tell)
    pick = joints.Pick(part, body, "Edge%d" % best[1])
    return pick, next(s for s in joints.snap_candidates(pick) if s["kind"] == "circle")


def _settle(doc):
    from fission180 import joints, timeline_ops

    timeline_ops.recompute(doc)
    if joints.repair_references(doc):
        doc.recompute()
    joints.note_lost(doc)
    joints.follow_geometry(doc)
    if joints.needs_solve(doc):
        joints.solve(doc)


def _undo(doc, redo=False):
    hard.undo(doc, redo)
    _settle(doc)


def ten():
    from fission180 import components, joints, timeline_ops

    p = {"w": 90, "h": 10}
    b = hard.build("Ten", _base(p))
    doc = b.doc
    b.run({"op": "components_from_bodies", "id": "k", "bodies": ["e1"], "label": "Base"})
    base = b.objects["k"]
    joints.ground(base)
    places = [(10 + PITCH * i, 10 + 40 * j) for j in range(2) for i in range(4)]
    for n, (x, y) in enumerate(places):
        screw = _pin(doc, "Screw %d" % (n + 1), 2.4, 20, 12 * n)
        doc.openTransaction("Joint")
        made = joints.create_joint(doc, "rigid", *_round_pick(screw, 2.4, V(0, 0, 0), "a screw"),
                                   *_round_pick(base, 2.5, V(x, y, p["h"]), (x, y)))  # fmt: skip
        joints.align(made, first=True)
        doc.commitTransaction()
    lid = _pin(doc, "Lid", 20, 3, -30)
    made = joints.create_joint(doc, "revolute", *_round_pick(lid, 20, V(0, 0, 0), "the lid"),
                               *_round_pick(base, 6, V(45, 30, p["h"] + 18), "the post"))  # fmt: skip
    joints.align(made, first=True)
    parts = {o.Label.split(":")[0]: o.Name for o in doc.Objects if components.is_component(o)}
    _say(len(parts) == 10 and "Screw 8" in parts, "ten components", sorted(parts))

    def stands(what, p, holes=8):
        doc = b.doc
        _settle(doc)
        off, said = {}, 0
        for n, (x, y) in enumerate(places):
            here = doc.getObject(parts["Screw %d" % (n + 1)]).getGlobalPlacement().multVec(V())
            joint = [j for j in joints.joints(doc) if j.Reference1 and
                     joints.part_of(j.Reference1[0]) is not None
                     and parts["Screw %d" % (n + 1)] in (j.Reference1[0].Name, joints.part_of(j.Reference1[0]).Name)][0]
            told = timeline_ops.problem(joint)[1]
            far = (here - V(x, y, p["h"])).Length
            there = x < 10 + PITCH * (holes // 2) - 1
            if there and (far > 1e-4 or told):
                off["Screw %d" % (n + 1)] = (round(far, 3), told)
            elif not there:
                said += bool(told)
                if not told:
                    off["Screw %d" % (n + 1)] = "its hole is gone and it says nothing"
        here = doc.getObject(parts["Lid"]).getGlobalPlacement().multVec(V())
        far = (here - V(45, 30, p["h"] + 18)).Length
        if far > 1e-4:
            off["Lid"] = round(far, 3)
        red = {k: timeline_ops.problem(o)[1] for k, o in b.objects.items() if timeline_ops.problem(o)[0] == "error"}
        _say(not off and not red, "ten: %s" % what, (off, red))

    def drawn(corners=None, hole=None, arc=False):
        s = b.objects["s1"]

        def change():
            if hole:
                s.addGeometry(P.Circle(V(*hole[:2]), V(0, 0, 1), hole[2]), False)
            if corners or arc:
                for i in reversed(range(len(s.Constraints))):
                    s.delConstraint(i)
                right = next(i for i, g in enumerate(s.Geometry) if hasattr(g, "StartPoint")
                             and abs(g.StartPoint.x - 90) < 1e-6 and abs(g.EndPoint.x - 90) < 1e-6)  # fmt: skip
                if arc:
                    s.delGeometry(right)
                    s.addGeometry(P.Arc(V(90, 0, 0), V(100, 30, 0), V(90, 60, 0)), False)
                else:  # the far corner cut off
                    geos = list(s.Geometry)
                    top = next(i for i, g in enumerate(geos) if hasattr(g, "StartPoint")
                               and abs(g.StartPoint.y - 60) < 1e-6 and abs(g.EndPoint.y - 60) < 1e-6)  # fmt: skip
                    geos[right].StartPoint, geos[right].EndPoint = V(90, 0, 0), V(90, 57, 0)
                    geos[top].StartPoint = V(87, 60, 0)
                    s.Geometry = geos
                    s.addGeometry(P.LineSegment(V(90, 57, 0), V(87, 60, 0)), False)

        return change

    def wide(value):
        return lambda: b.objects["s1"].setDatum("base.width", App.Units.Quantity("%r mm" % float(value)))

    def run(**step):
        return lambda: b.run(dict(step))

    stands("put together", p)
    for what, act, q, holes in (
        ("the base longer", wide(150), p, 8),
        ("a corner cut off", drawn(corners=True), p, 8),
        ("a hole before all others", drawn(hole=(80, 30, 4)), p, 8),
        ("its right side an arc", drawn(arc=True), p, 8),
        ("thicker", lambda: ek.edit_extrude("e1", distance=22)(b, None), dict(p, h=22), 8),
        ("three in a row", run(op="pattern_edit", target="p1", set={"quantity": 3}), p, 6),
        ("the rounds off", run(op="suppress", target="f1"), p, 8),
    ):
        with timeline_ops.joined(b.doc, what):
            act()
            timeline_ops.recompute(b.doc)
        stands(what, q, holes)
        steps = 0
        while b.doc.UndoCount and steps < 1:
            _undo(b.doc)
            steps += 1
        stands(what + ", undone", p)
        _undo(b.doc, True)
        stands(what + ", redone", q, holes)
        _undo(b.doc)
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "ten.FCStd")
    names = {k: o.Name for k, o in b.objects.items()}
    b.doc.saveAs(path)
    App.closeDocument(b.doc.Name)
    b.doc = App.openDocument(path)
    b.doc.UndoMode = 1
    b.objects = {k: b.doc.getObject(n) for k, n in names.items()}
    stands("opened again", p)
    with timeline_ops.joined(b.doc, "longer"):
        wide(140)()
        drawn(hole=(120, 30, 4))()
        timeline_ops.recompute(b.doc)
    stands("opened again, longer and a hole", p)
    App.closeDocument(b.doc.Name)
    shutil.rmtree(folder, ignore_errors=True)


# -- configurations -------------------------------------------------------------------------------------
def _sizes(doc, b, columns):
    """{value: column id}. columns: {value: (step, what)}: a named size of a sketch, "Length", "off"."""
    from fission180 import configurations as conf

    wanted, order = [], []
    for value, (step, what) in columns.items():
        obj = b.objects[step]
        if what == "off":
            wanted.append(conf.aspect_for(doc, "suppress", obj))
        else:
            hit = [a["aspect"] for a in conf.aspects(doc) if a["aspect"].get("object") == obj.Name
                   and a["aspect"].get("kind") == "model" and _is_size(obj, a["aspect"], what)]  # fmt: skip
            if len(hit) != 1:
                raise ValueError("%s.%s: %s" % (step, what, [a["label"] for a in conf.aspects(doc)]))
            wanted.append(hit[0])
        order.append(value)
    return dict(zip(order, conf.add_columns(doc, wanted)))


def _is_size(obj, aspect, what):
    if obj.TypeId == "Sketcher::SketchObject":
        index = obj.getIndexByName(what) if hasattr(obj, "getIndexByName") else None
        names = [c.Name for c in obj.Constraints]
        index = names.index(what) if what in names else index
        return aspect["path"] in (".Constraints[%s]" % index, "Constraints.%s" % what, ".Constraints.%s" % what)
    return aspect["path"].split(".")[-1] == what


ROWS = {  # part: (steps(p), its columns, the values of its rows)
    "plate": (ek.plate, {"w": ("s1", "base.width"), "d": ("s1", "base.height"), "h": ("e1", "Length"), "f1": ("f1", "off"),
                         "f2": ("f2", "off")},
              [{}, {"w": 150}, {"w": 100, "d": 80, "h": 22}, {"f1": True}, {"f2": True, "w": 130}]),
    "box": (ek.box, {"w": ("s1", "base.width"), "d": ("s1", "base.height"), "h": ("e1", "Length"), "c1": ("c1", "off")},
            [{}, {"w": 180}, {"d": 110, "h": 50}, {"c1": True, "w": 120}, {"h": 24}]),
    "wheel": (ek.wheel, {"r": ("s1", "rim.diameter"), "f2": ("f2", "off"), "c1": ("c1", "off")},
              [{}, {"r": 60}, {"f2": True}, {"c1": True, "r": 50}]),
}  # fmt: skip


def rows(seed=5):
    from fission180 import configurations as conf

    for name, (steps, columns, values) in ROWS.items():
        rnd = random.Random("%s %s" % (name, seed))
        fresh = {}

        def want(k):
            if k not in fresh:
                p = {n: v for n, v in values[k].items() if v is not True}
                made = [s for s in steps(p) if not values[k].get(s["id"])]
                f = hard.build("Fresh", made)
                fresh[k] = hard.look(f)
                hard.shut(f)
            return fresh[k]

        b = hard.build("Rows", steps({}))
        doc = b.doc
        conf.create(doc)
        ids = _sizes(doc, b, columns)
        first = conf.load(doc)["rows"][0]["id"]
        table = [first] + conf.add_rows(doc, len(values) - 1)
        for row, given in zip(table[1:], values[1:]):
            conf.set_cells(doc, [(row, ids[v], True if x is True else "%g mm" % (2 * x if v == "r" else x)) for v, x in given.items()])
        now = 0

        def right(what, k):
            off = {v for v, x in values[k].items() if x is True}
            bad = hard.compare(hard.look(b), want(k), off)
            _say(not bad, "rows %s: %s" % (name, what), bad[:4])

        right("as made", 0)
        for step in range(14):
            new = rnd.choice([k for k in range(len(values)) if k != now])
            said = conf.activate(doc, table[new])
            right("%d: row %d after row %d" % (step, new, now), new)
            if said:
                _say(False, "rows %s: it says" % name, said)
            if rnd.random() < 0.3:
                hard.undo(doc)
                right("%d: undone" % step, now)
            else:
                now = new
        hard.shut(b)


def main():
    from fission180 import picks, undo_fast

    picks.install()
    undo_fast.install()
    only = [n for n in os.environ.get("FISSION180_WHOLE", "").split(",") if n]
    for name, fn in (("ten", ten), ("rows", rows)):
        if only and name not in only:
            continue
        try:
            fn()
        except Exception as exc:
            traceback.print_exc()
            _say(False, name, "%s: %s" % (type(exc).__name__, exc))
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
    print("\nwhole done %d" % _count[0], flush=True)
