# SPDX-License-Identifier: LGPL-2.1-or-later
"""What hangs on a design besides its timeline, on the things people make (person_parts.py), after their first
sketch was changed (real FreeCAD, no window): the colour of a face, a picture stuck on it (decal), the
load and the fixed face of a study, a selection set, a section, a milled contour, a pin jointed to a rim,
the dimensions of a drawing.

    freecadcmd -c "from Fission180Tests.headless import hanging_check as h; h.main()"
    FISSION180_HANGING=pipe_flange        only these parts
    FISSION180_HANGING_EDITS=drag,arc     only these edits
    FISSION180_HANGING_OLD=1              the contours as a design made before 0.1.0-beta.7.0.6 has them: nobody
                                          noted where their edges are

Each thing is put on a face or an edge picked by where it is (a selector). After the edit the same selector
picks it on the same part built from the start: that is where the thing has to be, and what the dimension
has to say. A face that is not there any more has to be lost, not swapped for another. Prints "hanging BAD
<part>/<edit> <moment>: <what>" and "hanging done <looks> bad <n>"."""

import os
import shutil
import tempfile
import time
import traceback

import FreeCAD as App
import Part as P

from Fission180Tests.headless import hard_edits as hard
from Fission180Tests.headless import person_parts as pp
from Fission180Tests.headless.edits_kept_check import BACK, DOWN, UP, X, Y, circle, face, line
from Fission180Tests.headless.hard_parts import near
from Fission180Tests.headless.person_edits import Bench, Outline, fresh

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PICTURE = os.path.join(HERE, "fixtures", "canvas.png")
V = App.Vector
RED = {"name": "Red", "color": [1.0, 0.0, 0.0], "shininess": 0.5, "transparency": 0.0}
LEFT = [-1, 0, 0]
# the side of the outline a face comes from: swapped for an arc or pulled askew it is that side still, and a
# set, a look, a joint keep it; what needs a flat face (a decal, a load, a section) says that it is gone, or keeps it
SIDES = {
    "enclosure": {"back": "back", "right": "right"}, "pipe_flange": {"front": "front"},
    "shelf_bracket": {"shelf": "shelf", "wall": "wall", "end": "toe"}, "carriage": {"right": "right", "back": "back"},
    "motor_mount": {"left": "left"}, "valve_body": {"end": "right", "back": "back"},
    "wheel": {"web": "web", "end": "end", "low": "under"},
}  # fmt: skip

# part: (faces, edges) by name
ON = {
    "pipe_flange": (
        {"end": face(UP, z=30), "rim": near(face(UP, z=8), 40, 40, 8), "front": face(BACK, y=0)},
        {"bore": circle(12, z=30), "bolt": circle(3.3, y=12, z=0), "low": line(X, y=0, z=0)},
    ),
    "enclosure": (
        {"floor": near(face(UP, z=2), 30, 30, 2), "back": face(Y, y=60), "right": face(X, x=90)},
        {"rim": line(Y, x=2, z=30), "screw": circle(1.25, x=12, y=12, z=10), "low": line(X, y=0, z=0)},
    ),
    "shelf_bracket": (
        {"shelf": face(UP, z=5), "wall": face(X, x=5), "end": face(X, x=70)},
        {"screw": circle(2.5, y=8, x=3.5), "toe": line(Y, x=70, z=0), "back": line(Y, x=0, z=60)},
    ),
    "wheel": (
        {"web": face(UP, z=6), "end": near(face(UP, z=16), 8, 0, 16), "low": face(DOWN, z=0)},
        {"light": near(circle(4, z=0), 21, 0, 0), "inside": circle(27, z=10), "hub": circle(11, z=16)},
    ),
    "carriage": (
        {"pocket": face(UP, z=4), "top": face(UP, z=10), "right": face(X, x=100), "back": face(Y, y=80)},
        {"screw": circle(4.75, x=15, y=15, z=10), "eye": circle(8, z=0), "side": line(Y, x=100, z=10)},
    ),
    "motor_mount": (
        {"plate": face(UP, z=5), "wall": face(BACK, y=38), "back": face(Y, y=42), "left": face(LEFT, x=0)},
        {"screw": circle(1.6, x=7, y=7, z=0), "pilot": circle(11.2, z=5), "side": line(Y, x=42, z=0)},
    ),
    "valve_body": (
        {"end": face(X, x=60), "back": face(Y, y=40), "bonnet": face(UP, z=48)},
        {"flow": circle(8, x=0), "tap": circle(2, x=12, y=0), "side": line(Y, x=60, z=0)},
    ),
    "tool_rack": (
        {"top": face(UP, z=12), "ledge": face(BACK, y=28), "back": face(Y, y=34)},
        {"tool": circle(5, x=15, z=0), "last": circle(5, x=123, z=0), "side": line(Y, x=150, z=0)},
    ),
}


def _pick(shape, spec):
    """(name, element) of the one element a selector picks, or None."""
    from fission180.ai.ops import selectors

    kind = "faces" if spec["type"] == "plane" else "edges"
    try:
        names = selectors.select(shape, spec, kind)
    except Exception:
        return None
    return (names[0], shape.getElement(names[0])) if len(names) == 1 else None


def _like(element):
    """What is compared: the kind, the middle, the size."""
    if element is None:
        return None
    size = element.Area if element.ShapeType == "Face" else element.Length
    curve = element.Surface if element.ShapeType == "Face" else element.Curve
    middle = curve.Center if isinstance(curve, P.Circle) else element.CenterOfMass
    return type(curve).__name__, middle, size


def _named(shape, name):
    """_like() of an element by its name; a name that is nobody's is not where anything should be."""
    try:
        return _like(shape.getElement(name))
    except Exception:
        return "no such %s" % name, V(9e9, 0, 0), 0.0


def _same(a, b, side=False):
    if a is None or b is None:
        return a is b
    if side:  # (what a red step would have cut out of it is another matter)
        return a[0] == b[0] and (a[1] - b[1]).Length < 0.05 * b[2] ** 0.5
    return a[0] == b[0] and (a[1] - b[1]).Length < 2e-3 and abs(a[2] - b[2]) <= 1e-4 * max(1.0, b[2])


class Hung:
    """The things hung on a built part."""

    def __init__(self, b, name):
        from fission180 import appearance, decal, manufacture, picks, section, selection_sets, simulation

        self.b, self.doc, self.name = b, b.doc, name
        self.body = b.objects["s1"].getParentGeoFeatureGroup()
        shape, faces, edges = self.body.Shape, *ON[name]
        self.faces = {k: _pick(shape, spec) for k, spec in faces.items()}
        self.edges = {k: _pick(shape, spec) for k, spec in edges.items()}
        for k, had in {**self.faces, **self.edges}.items():
            if had is None:
                raise ValueError("%s: no %s to hang on" % (name, k))
        doc, body, self.things = b.doc, self.body, {}
        tip = body.Tip
        study = simulation.create_study(doc, study_bodies=[body])
        for i, (k, (sub, element)) in enumerate(self.faces.items()):
            look = dict(RED, name="Look %s" % k, color=[i / 7.0, 0.5, 1.0 - i / 7.0])
            appearance.set_faces(body, tip, [sub], look)
            self.things["look", k] = look
            where = _inside(element)
            self.things["decal", k] = decal.make(body, sub, where, PICTURE, (40, 20))
            decal.set_options(self.things["decal", k], Scale=0.05) if hasattr(
                self.things["decal", k], "Scale"
            ) else None
            self.things["force", k] = simulation.add_item(
                study, "load", "force", [(body, sub)], {"magnitude": 10.0}
            )
            self.things["fixed", k] = simulation.add_item(study, "constraint", "fixed", [(body, sub)])
            self.things["section", k] = section.make(doc, (body, sub))
            self.things["set", k] = selection_sets.create(doc, [(body, sub)])
        setup = manufacture.create_setup(doc, None, [body])
        for k, (sub, element) in self.edges.items():
            self.things["set", k] = selection_sets.create(doc, [(body, sub)])
            try:
                self.things["contour", k] = manufacture.add_operation(setup, "contour2d", [(body, sub)])
            except manufacture.CamError:
                pass
            else:
                if picks.PICKS not in self.things["contour", k].PropertiesList:
                    raise ValueError("where the edge of a new contour is was not noted")
        self._draw()
        self._pins()
        doc.recompute()
        if os.environ.get("FISSION180_HANGING_OLD"):
            for (what, _k), thing in self.things.items():
                if what == "contour" and picks.PICKS in thing.PropertiesList:
                    thing.removeProperty(picks.PICKS)
                    thing.purgeTouched()
        self.names = {key: getattr(o, "Name", None) for key, o in self.things.items()}

    def _pins(self):
        """A pin of its own, jointed rigidly to every face and round edge."""
        from fission180 import joints

        for k, (sub, element) in {**self.faces, **self.edges}.items():
            if element.ShapeType == "Edge" and not isinstance(element.Curve, P.Circle):
                continue
            box = self.doc.addObject("PartDesign::Body", "Pin")
            box.newObject("PartDesign::AdditiveCylinder", "PinShape").Radius = 1
            self.doc.recompute()
            foot = next("Face%d" % i for i, f in enumerate(box.Shape.Faces, 1)
                        if isinstance(f.Surface, P.Plane) and f.CenterOfMass.z < 1e-6)  # fmt: skip
            one = joints.Pick(joints.part_of(box), box, foot)
            other = joints.Pick(joints.part_of(self.body), self.body, sub)
            kind = "circle" if element.ShapeType == "Edge" else "centre"

            def snap(pick, kind=kind):
                snaps = joints.snap_candidates(pick)
                return ([s for s in snaps if s["kind"] == kind] or snaps)[0]

            made = joints.create_joint(self.doc, "rigid", one, snap(one, "centre"), other, snap(other))
            joints.align(made, first=True)
            self.things["joint", k] = made

    def _draw(self):
        from fission180 import drawing, drawing_annot, drawing_track

        doc, body = self.doc, self.body
        self.page = page = drawing.create_drawing(doc, [body], label="Sheet")
        ways = [("Top", 100.0), ("Bottom", 250.0), ("Front", 400.0), ("Right", 550.0), ("Left", 700.0)]
        views = [drawing.add_base_view(page, [body], x, 150.0, orientation=o, scale=1.0) for o, x in ways]
        doc.recompute()
        for k, (sub, element) in self.edges.items():
            round_ = isinstance(element.Curve, P.Circle)
            for view in views:
                hit = None
                for name, info in drawing_annot.elements(view):
                    if info["kind"] != ("circle" if round_ else "line"):
                        continue
                    src = drawing_track.core.decode(drawing_track.source_of(view, name) or "") or {}
                    if src.get("element") == sub:
                        hit = name
                        break
                if hit is None:
                    continue
                kind = "Diameter" if round_ else "Distance"
                at = drawing.view_position(view)
                self.things["size", k] = drawing.add_dimension(view, [hit], kind, (at[0], at[1] + 60))
                break

    def settle(self):
        from fission180 import decal, drawing, drawing_track, joints, timeline_ops

        for _ in range(2):
            timeline_ops.recompute(self.doc)
            if joints.repair_references(self.doc):  # (joints_ui.Watch, a moment after a rebuild)
                self.doc.recompute()
            joints.note_lost(self.doc)
            joints.follow_geometry(self.doc)
            if joints.needs_solve(self.doc):
                joints.solve(self.doc)
            for obj in decal.decals(self.doc):  # (decal_ui's watch)
                if decal.stale(obj):
                    obj.touch()
                    obj.recompute()
            drawing.refresh(self.page)
            drawing_track.follow_page(self.page)
        self.doc.recompute()

    def again(self):
        """After an Undo, a Redo or a reopening: the objects by their names."""
        self.body = self.b.objects["s1"].getParentGeoFeatureGroup()
        for key, name in self.names.items():
            if name:
                self.things[key] = self.doc.getObject(name)

    def now(self):
        """{(what, on what): what it is on now (_like) or None when it is lost, or the text it says}"""
        from fission180 import appearance, appearance_faces, decal, selection_sets, simulation, timeline_ops

        out, body, shape = {}, self.body, self.body.Shape
        looks = appearance_faces.looks(body, appearance.get(body)["faces"]).get(body.Tip.Name) or []
        coloured = body.Tip.Shape
        for (what, k), thing in self.things.items():
            if what == "look":
                on = [i for i, look in enumerate(looks) if look and look.get("name") == thing["name"]]
                out[what, k] = [_like(coloured.Faces[i]) for i in on]
            elif what == "decal":
                name, _how = _decal_on(decal, thing, shape)
                out[what, k] = [_named(shape, name)] if name else []
            elif what in ("force", "fixed"):
                found = simulation.resolve_picks(thing)
                out[what, k] = [_named(shape, s) for _o, subs, _m in found for s in subs if s]
            elif what == "set":
                out[what, k] = [_named(shape, s) for _o, s in selection_sets.members(thing) if s]
            elif what in ("section", "contour"):
                if what == "section" and thing.Problem:  # (it stays where it was and says why)
                    out[what, k] = []
                    continue
                link = thing.Plane if what == "section" else thing.References
                link = link[0] if isinstance(link, list) else link
                subs = link[1] if isinstance(link[1], (list, tuple)) else [link[1]]
                good = [s for s in subs if s and not s.split(".")[-1].startswith("?")]
                out[what, k] = [_named(link[0].Shape, s.split(".")[-1]) for s in good]
            elif what == "joint":
                sub = thing.Reference2[1][0].split(".")[-1]
                lost = sub.startswith("?") or bool(timeline_ops.problem(thing)[1])
                out[what, k] = [] if lost else [_named(shape, sub)]
            elif what == "size":
                shown = bool(thing.Visibility) and "Invalid" not in thing.State
                out[what, k] = [round(float(thing.getRawValue()), 3)] if shown else []
        out["said"] = {
            key: timeline_ops.problem(o)[1] for key, o in self.things.items() if hasattr(o, "Name")
        }
        return out


def _inside(f):
    """A point well inside a face: the middle of its largest triangle."""
    points, triangles = f.tessellate(0.1)
    t = max(triangles, key=lambda t: (points[t[1]] - points[t[0]]).cross(points[t[2]] - points[t[0]]).Length)
    return (points[t[0]] + points[t[1]] + points[t[2]]) / 3.0


def _decal_on(decal, obj, shape):
    """The face the decal is on, as it finds it itself (its FaceName is only the name of then)."""
    if "Invalid" in obj.State:
        return None, None
    name, _face, how = decal.follow(obj, shape)
    return name, how


def _reopened(hung, bench):
    doc = hung.doc
    folder = tempfile.mkdtemp()
    try:
        path = os.path.join(folder, "hung.FCStd")
        doc.saveAs(path)
        steps = {k: o.Name for k, o in bench.b.objects.items() if hard._alive(o)}
        page = hung.page.Name
        App.closeDocument(doc.Name)
        bench.b.doc = hung.doc = App.openDocument(path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    hung.doc.UndoMode = 1
    bench.b.objects = {k: hung.doc.getObject(n) for k, n in steps.items()}
    hung.page = hung.doc.getObject(page)
    hung.again()


class Judge:
    def __init__(self):
        self.looks = self.bad = 0

    def look(self, part, title, moment, hung, want):
        got = hung.now()
        if moment == "hung":
            hung.__dict__["first"] = got
        before = hung.__dict__["first"]
        for (what, k), have in [(key, v) for key, v in got.items() if key != "said"]:
            self.looks += 1
            right, fine = want[k], None
            if right is None and what != "decal" and want.get(("side", k)) and have:
                right = want["side", k]
                if what != "size":
                    fine = len(have) == 1 and _same(have[0], right[:3], side=True)
            if what == "size":
                fine = (have == [] and right is None) or (title == "middle" and have == before.get((what, k)))
                # (its edge was bevelled: the view draws a line of that length at the same place)
                fine = fine or (
                    right is not None and len(have) == 1 and abs(have[0] - right[3]) < 2e-3
                )
                text = "says %s, should say %s" % (have, right and round(right[3], 3))
            else:
                fine = fine or (right is None and not have) or (
                    right is not None and len(have) == 1 and _same(have[0], right[:3])
                )
                text = "on %s instead of %s" % (_words(have), _words([right[:3]] if right else []))
            if not fine:
                self.bad += 1
                said = got["said"].get((what, k)) or "nothing"
                kind = "LOST" if not have else "WRONG"
                print("\nhanging BAD %s/%s %s: %s %s of %s %s (it says: %s)" % (
                    part, title, moment, kind, what, k, text, said[:140]), flush=True)  # fmt: skip


def _words(found):
    return "; ".join("%s at (%s) size %.4g" % (
        t, ", ".join("%.4g" % (v + 0.0) for v in c), s) for t, c, s in found) or "nothing"  # fmt: skip


def _want(part, p):
    """{face or edge: (_like..., what a dimension of it says)} on the part built from the start."""
    b, _gone = fresh(part, p)
    shape = b.objects["s1"].getParentGeoFeatureGroup().Shape
    out = {}
    for specs in ON[part.name]:
        for k, spec in specs.items():
            hit = _pick(shape, _moved_to(part, p, spec))
            side = SIDES.get(part.name, {}).get(k)
            if side and specs is ON[part.name][0]:
                wall = _side_face(part, p, shape, side)
                out["side", k] = _like(wall) + (0.0,) if wall is not None else None
            if hit is None:
                out[k] = None
                if k == "side":  # (every edge called "side" runs along the right side of its outline)
                    z = next(a["value"] for a in spec["at"] if a["axis"] == "z")
                    out["side", k] = _side_edge(part, p, shape, "right", z)
                continue
            element = hit[1]
            curve = getattr(element, "Curve", None)
            size = 2 * curve.Radius if isinstance(curve, P.Circle) else getattr(element, "Length", 0.0)
            out[k] = _like(element) + (size,)
    hard.shut(b)
    return out


def _side_face(part, p, shape, side):
    """The face of the finished part on the wall that the side of the outline makes: the one through the
    middle of the side's curve, at one of some depths. Nothing of the program is asked."""
    curve = Outline(part.corners(p), p).pieces().get(side)
    if curve is None or part.name == "wheel":
        return None
    edge, box = curve.toShape(), shape.BoundBox
    for along in (0.5, 0.31, 0.77, 0.12, 0.93):
        spot = edge.valueAt(edge.FirstParameter + along * (edge.LastParameter - edge.FirstParameter))
        for deep in (0.5, 0.2, 0.8, 0.05, 0.95):
            if part.plane == "XZ":
                at = V(spot.x, box.YMin + deep * box.YLength, spot.y)
            else:
                at = V(spot.x, spot.y, box.ZMin + deep * box.ZLength)
            hits = [f for f in shape.Faces if f.distToShape(P.Vertex(at))[0] < 1e-6]
            if len(hits) == 1:
                return hits[0]
    return None


def _side_edge(part, p, shape, side, z):
    """The edge at the height z that runs along the side of the outline, and how far its ends are apart."""
    curve = Outline(part.corners(p), p).pieces().get(side)
    if curve is None:
        return None
    line_ = curve.toShape().translated(V(0, 0, z))
    for e in shape.Edges:
        a, b = e.FirstParameter, e.LastParameter
        spots = [e.valueAt(a + k * (b - a)) for k in (0.0, 0.3, 0.5, 0.8, 1.0)]
        if e.Length > 2 and all(line_.distToShape(P.Vertex(spot))[0] < 1e-5 for spot in spots):
            return _like(e) + ((spots[0] - spots[-1]).Length,)
    return None


def _moved_to(part, p, spec):
    """The selector where a dragged side is now."""
    spec = dict(spec, at=[dict(a) for a in spec.get("at", ())])
    for one in p.get("s1", ()):
        if one[0] != "drag":
            continue
        for a in spec["at"]:
            i = {"x": 0, "y": 1, "z": 1 if part.plane == "XZ" else 2}[a["axis"]]
            at = [c for c in part.corners(p) if c[0] == one[1]][0]
            after = part.corners(p)[([c[0] for c in part.corners(p)].index(one[1]) + 1) % len(part.corners(p))]
            if i < 2 and one[2 + i] and at[1 + i] == after[1 + i] == a["value"]:
                a["value"] += one[2 + i]
    return spec


def main():
    from fission180 import doc_epoch, picks, undo_fast

    picks.install()
    doc_epoch.install()  # (as in the program: it tells what a change reached)
    undo_fast.install()
    judge, since = Judge(), time.time()
    names, edits = hard._list("FISSION180_HANGING"), hard._list("FISSION180_HANGING_EDITS")
    share, shares = (int(x) for x in os.environ.get("FISSION180_HANGING_PART", "1/1").split("/"))
    for part in [q for q in pp.PARTS if q.name in ON and (not names or q.name in names)][share - 1 :: shares]:
        base = dict(part.values)
        for title, values in [("nothing", {})] + part.edits:
            if edits and title not in edits:
                continue
            p = dict(base, **values)
            bench = Bench(part)
            try:
                was, want = _want(part, base), _want(part, p)
                bench.start(base)
                hung = Hung(bench.b, part.name)
                judge.look(part.name, title, "hung", hung, was)
                if title == "nothing":
                    continue
                for moment, act, right in (
                    ("edited", lambda: bench.edit(p, title), want),
                    ("undone", bench.undo, was),
                    ("redone", lambda: bench.undo(True), want),
                    ("reopened", lambda: _reopened(hung, bench), want),
                ):
                    act()
                    hung.again()
                    hung.settle()
                    before = judge.bad
                    judge.look(part.name, title, moment, hung, right)
                    if judge.bad > before and moment != "edited":
                        break
            except Exception as exc:
                traceback.print_exc()
                judge.bad += 1
                print("\nhanging BAD %s/%s: TEST %s: %s" % (part.name, title, type(exc).__name__, exc), flush=True)
            finally:
                for doc in list(App.listDocuments()):
                    App.closeDocument(doc)
        print("\nhanging part %s %.0f s" % (part.name, time.time() - since), flush=True)
    print("\nhanging done %d bad %d in %.0f s" % (judge.looks, judge.bad, time.time() - since), flush=True)
