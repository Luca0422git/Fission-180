# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generative Design: a study that asks for a part, and the outcomes Fission 180 finds for it.
Spec: docs/fission180/dev/briefs/next-generative.md; the arithmetic: generative_core.py; the window: generative_ui.py.

- A **study** is a simulation study object (simulation.py, Static Stress: its constraints, loads, load cases and gravity, and the
  picks that survive edits) with one property more, PROP. `simulation.studies()` leaves it out, `studies()` here has it. Its
  bodies (SimBodies) are the ones to KEEP; the bodies to AVOID and the STARTING shape are links of its own.
- An **outcome** (App::FeaturePython, "GenOutcome") keeps the numbers (OUT_PROP), the surface to look at (MESH_PROP, text), the
  cage of an editable form (CAGE_PROP) and the
  solid that was checked (SOLID_PROP, a Part shape). It is no body: nothing of the design sees it until `create` makes one of it.
- `Run` works the outcomes out, one after the other: `poll()` from a timer. The design is read once, at the start; the
  long work is in a thread of its own; what is found is written when no command's undo step is open, and is no undo step.

What does the work comes from the other pieces, through ENGINE (the tests put a stand-in there).
"""

import copy
import json
import math
import os
import shutil
import tempfile
import threading
import time
import zlib

import FreeCAD as App

from . import bodies, change_log, log, merge_faces, transactions, warn
from . import generative_core as core
from . import shape_study_core
from .i18n import english, tfmt, tjoin, tr, trn
from .saved_words import known_words

PROP = "Fission180Generative"  # on a study, JSON: generative_core.settings
AVOID, START = "GenAvoid", "GenStart"
OUTCOME = "GenOutcome"  # Fission180Type
OUT_PROP = "Fission180Outcome"  # JSON: the numbers
MESH_PROP = "Fission180OutcomeMesh"  # generative_core.pack
SOLID_PROP = "Fission180OutcomeSolid"  # Part shape
CAGE_PROP = "Fission180OutcomeCage"  # form_cage text: the outcome as an editable form, "" where none came out (its row says why)
SPACE_PROP = "Fission180OutcomeSpace"  # Part shape: where material may be ...
KEPT_PROP = "Fission180OutcomeKept"  # ... and the kept bodies, as they were: a form is cut to the one and gets the other
STUDY_LINK = "GenStudy"

GenerativeError = core.GenerativeError


def _sim():
    from . import simulation

    return simulation


# -- why it may not work here ----------------------------------------------------------------------
_PROBLEM = {}


def how_long(study):
    """core.how_long of the study as it is now."""
    chosen = settings(study)
    try:
        return core.how_long(core.plan(chosen, materials(study)), rows(study), core.step_for(Space(study).box, chosen))
    except GenerativeError:  # (the pre-check says why)
        return ""


def problem():
    """Why outcomes cannot be worked out on this computer, or None."""
    if "text" not in _PROBLEM:
        _PROBLEM["text"] = _find_problem()
    return _PROBLEM["text"]


def _find_problem():
    try:
        import numpy  # noqa: F401
        import scipy.sparse.linalg  # noqa: F401
    except Exception:
        return tr("Generative Design needs SciPy, which this copy of Fission 180 does not have (a headset or a phone).")
    try:
        for name in ("gmsh", "ccx"):
            _sim()._binary(name)
    except Exception as exc:
        return tr("Every outcome is checked with a Static Stress study, and that cannot run here: {error}", error=exc)
    return None


# -- the saved outcome (module and class names are written into files: never rename) ----------------
class OutcomeProxy:
    """An outcome of a generative study. Saved as "fission180.generative.OutcomeProxy"."""

    def __init__(self, obj):
        obj.Proxy = self
        OutcomeProxy.ensure(obj)

    @staticmethod
    def ensure(obj, opened=False):
        bodies.add_prop(obj, "App::PropertyString", OUT_PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyString", MESH_PROP, "Fission180")
        bodies.add_prop(obj, "Part::PropertyPartShape", SOLID_PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyString", CAGE_PROP, "Fission180")
        bodies.add_prop(obj, "Part::PropertyPartShape", SPACE_PROP, "Fission180")
        bodies.add_prop(obj, "Part::PropertyPartShape", KEPT_PROP, "Fission180")
        if not opened:  # (one that came without it, from another version, would look like one whose study is gone, and be taken out)
            bodies.add_prop(obj, "App::PropertyLinkHidden", STUDY_LINK, "Fission180")

    def onDocumentRestored(self, obj):
        OutcomeProxy.ensure(obj, opened=True)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


# -- studies ---------------------------------------------------------------------------------------
def is_study(obj):
    try:
        return PROP in obj.PropertiesList
    except Exception:
        return False


def studies(doc):
    if doc is None:
        return []
    return [s for s in _sim().studies(doc, True) if is_study(s)]


def create_study(doc, label=None, keep=(), avoid=(), start=None):
    """A new generative study (inside the caller's undo step)."""
    if doc is None:
        raise GenerativeError(tr("Open a design first."))
    used = {s.Label for s in studies(doc)}
    number = 1
    while "Generative Study %d" % number in used:  # no-tr (a name that the design keeps)
        number += 1
    study = _sim().create_study(doc, "static_stress", label or "Generative Study %d" % number)  # no-tr
    bodies.add_prop(study, "App::PropertyString", PROP, "Fission180")
    bodies.add_prop(study, "App::PropertyLinkListHidden", AVOID, "Fission180")
    bodies.add_prop(study, "App::PropertyLinkHidden", START, "Fission180")
    study.__setattr__(PROP, json.dumps(core.settings(), sort_keys=True))
    if keep or avoid or start is not None:
        set_space(study, keep, avoid, start)
    _sim()._clean(study)
    return study


def settings(study):
    return core.settings(bodies.load_meta(study, PROP))


def change_settings(study, changes):
    new = core.settings(settings(study), changes)
    for key in new["materials"]:
        _material(key)  # (one that is not there is refused)
    bodies.save_meta(study, PROP, new)
    _sim()._clean(study)
    return new


def _there(body, doc):
    try:
        return body is not None and body.Document is doc and bodies.has_solid(body)
    except Exception:
        return False


def kept(study):
    """The bodies to keep, in the design's order. Never "every body" when none was chosen."""
    found = [b for b in (getattr(study, "SimBodies", None) or []) if _there(b, study.Document)]
    return sorted(found, key=lambda b: b.ID)


def avoided(study):
    return [b for b in (getattr(study, AVOID, None) or []) if _there(b, study.Document)]


def starting(study):
    body = getattr(study, START, None)
    return body if _there(body, study.Document) else None


SAME = object()


def set_space(study, keep=SAME, avoid=SAME, start=SAME):
    """Which bodies are kept, avoided and started from. A body has one part to play: the last one given."""
    doc = study.Document
    keep_now = kept(study) if keep is SAME else list(keep)
    avoid_now = avoided(study) if avoid is SAME else list(avoid)
    start_now = starting(study) if start is SAME else start
    for body in keep_now + avoid_now + ([start_now] if start_now is not None else []):
        if not _there(body, doc):
            raise GenerativeError(tr("{body} has no solid in this design.", body=getattr(body, "Label", "That")))  # no-tr
    fresh = ({b.Name for b in keep_now} if keep is not SAME else set(), {b.Name for b in avoid_now} if avoid is not SAME else set())
    if fresh[0] & fresh[1]:
        raise GenerativeError(tr("{body} cannot be kept and avoided at once.", body=doc.getObject(sorted(fresh[0] & fresh[1])[0]).Label))
    if keep is not SAME:
        avoid_now = [b for b in avoid_now if b.Name not in fresh[0]]
        start_now = None if start is SAME and start_now is not None and start_now.Name in fresh[0] else start_now
    if avoid is not SAME:
        keep_now = [b for b in keep_now if b.Name not in fresh[1]]
        start_now = None if start is SAME and start_now is not None and start_now.Name in fresh[1] else start_now
    if start_now is not None and any(b is start_now for b in keep_now + avoid_now):
        if start is SAME:
            start_now = None
        else:
            keep_now = [b for b in keep_now if b is not start_now]
            avoid_now = [b for b in avoid_now if b is not start_now]
    before = {b.Name for b in kept(study)}
    study.SimBodies = keep_now
    setattr(study, AVOID, avoid_now)
    setattr(study, START, start_now)
    _sim()._clean(study)
    gone = before - {b.Name for b in keep_now}
    if gone:  # (a load on a body that is no longer kept has nothing to act on: the pre-check says so)
        log("%s: %s no longer kept" % (study.Label, ", ".join(sorted(gone))))


def delete_study(study):
    doc = study.Document
    stop(study)
    for row in outcomes(study):
        doc.removeObject(row.Name)
    _sim().delete_study(study)


def clone_study(study, label=None):
    """The same questions once more, without the outcomes."""
    copy = _sim().clone_study(study, label)
    bodies.add_prop(copy, "App::PropertyString", PROP, "Fission180")
    bodies.add_prop(copy, "App::PropertyLinkListHidden", AVOID, "Fission180")
    bodies.add_prop(copy, "App::PropertyLinkHidden", START, "Fission180")
    setattr(copy, PROP, getattr(study, PROP))
    set_space(copy, kept(study), avoided(study), starting(study))
    if label is None:
        used = {s.Label for s in studies(study.Document) if s is not copy}
        number = 1
        while "Generative Study %d" % number in used:  # no-tr (a name that the design keeps)
            number += 1
        copy.Label = "Generative Study %d" % number
    _sim()._clean(copy)
    return copy


# -- materials -------------------------------------------------------------------------------------
def _material(key):
    from . import material

    row = material.entry(key)
    if row is None:
        raise GenerativeError(tr("There is no material {material}.", material="%r" % (key,)))
    _name, props = _sim().card(material.material_of(row))
    return dict(_plain_props(props), key=key, name=row["label"])


def _strength(study, row):
    """What the safety factor of the study divides for this material (MPa), None when that is not known: its yield strength or its
    ultimate one, as the study says, and the lower one of a material that breaks before it yields."""
    from . import simulation_core

    sim, keep = _sim(), kept(study)
    basis = sim.body_basis(study, keep[0]) if keep else "yield"
    return simulation_core.strength(row, basis)


def _plain_props(props):
    names = ("youngs_mpa", "poisson", "density", "yield_mpa", "ultimate_mpa")
    return {k: (None if props.get(k) is None or props[k] != props[k] else float(props[k])) for k in names}


def materials(study):
    """[{"key", "name", "youngs_mpa", "poisson", "density" kg/m3, "yield_mpa", "ultimate_mpa"}] the outcomes are made of: the ones
    chosen in the study, else the kept bodies' own (one each, no doubles)."""
    chosen = settings(study)["materials"]
    if chosen:
        out = []
        for key in chosen:
            try:
                out.append(_material(key))
            except GenerativeError as exc:
                log("%s: %s" % (study.Label, exc))
        return out
    found, sim = {}, _sim()
    for body in kept(study):
        name, props = sim.model_material(body)
        label = sim.material_label(name)
        found.setdefault(label, dict(_plain_props(props), key="own:" + name, name=label, library=_library_key(body)))
    return list(found.values())


def _library_key(body):
    """The key in the material list of what this body is made of (one that was given none counts as the default); "" for a material that
    only this design has."""
    from . import material

    return material.key_of(body) or (material.default_key() if (bodies.material_name(body) or "Default") == "Default" else "")


# -- the space -------------------------------------------------------------------------------------
def _box_of(shapes):
    box = App.BoundBox()
    for shape in shapes:
        try:
            b = shape.optimalBoundingBox(False, False)
        except Exception:
            b = shape.BoundBox
        box.add(b)
    return [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]


ROUND, SLOPE, STRAIGHT = "round", "slope", "straight"  # how the free room in front of a face opens outwards
# (Any shape has slopes on every side: 45 g asked for, 0.197 mm and 2.46 with them, 47.1 g; 0.226 mm and 1.80 in a print's room, 44.9 g;
# 0.247 mm and 2.14 with rounds, 45.1 g; one body each, 2026-12-24.)
OPENS = {core.FREE: SLOPE, core.PRINT: SLOPE, core.CUT: STRAIGHT}  # for these ways of making; milling: ROUND


SHUT = (tr("No bolt or pin gets straight into a hole of {bodies}: new material stands in front of it on every side it opens to. Draw a body where the "
        "bolt goes in, and choose it as one to avoid."))


class _Rooms:
    """How the rooms in front of faces are for one way of making. opens: ROUND, SLOPE, STRAIGHT; lean: degrees, a SLOPE's; foot: mm
    that a ROUND one goes on flat beside the face, level with it (a cutter's radius, or a cube: only the exact cut gives a clean edge
    there); along: the axis of a cut (0, 1, 2) or None; up: a print's build direction or None."""

    def __init__(self, making=None, lean=45.0):
        making = making or {"way": core.FREE}
        self.opens, self.lean, self.foot = OPENS.get(making["way"], ROUND), lean if making["way"] == core.PRINT else 45.0, 0.0
        self.along = "xyz".index(making["along"]) if making["way"] == core.CUT else None
        if making["way"] == core.MILL:
            self.foot = 0.525 * making["tool"]
        self.sides, self.rounds = None, None  # (the space's box, a cube), these rooms with rounds (front): set by Space
        self.more = 0.0  # cubes: a little wider, where a strip of material would stay between a room and something else
        self.ways = [App.Vector(*core.SIDE_VECTORS[w]) for w in making["ways"]] if making["way"] == core.MILL else []
        up = making["up"] if making["way"] == core.PRINT else None
        self.up = App.Vector(*core.SIDE_VECTORS[up]) if up else None
        self.key = (self.opens, self.lean, self.foot, self.along, up)

    def foot_of(self, line, out, wide, turn, foot=None):
        """`foot` (this room's own, or the one given) for the outline `line` of a face that looks along `out`, or a little more: neither the round (`turn` mm, at the end of
        `wide`) nor what stands behind the room may be a strip along a side or in a corner of the space. (Eight faces 0.05 mm wide came
        of a round that began just before it: a strip in the finished part, and flat elements in the study, 2026-12-24.)"""
        import Part

        foot = self.foot if foot is None else foot
        if self.sides is None:
            return foot
        (box, cube), level, found = self.sides, line.CenterOfMass.dot(out), []
        axes = [i for i in range(3) if abs(out[i]) < 0.5]
        if len(axes) != 2 or max(abs(out[i]) for i in range(3)) < 0.9999:
            return foot  # (a slanted face)
        middle = line.CenterOfMass
        for a in (box[axes[0]], None, box[axes[0] + 3]):
            for b in (box[axes[1]], None, box[axes[1] + 3]):
                if a is None and b is None:
                    continue
                one, two = App.Vector(middle), App.Vector(middle)
                for axis, side in zip(axes, (a, b)):
                    one[axis], two[axis] = (box[axis], box[axis + 3]) if side is None else (side, side)
                for end in (one, two):
                    end += out * (level - end.dot(out))
                mark = Part.Vertex(one) if (one - two).Length < 1e-9 else Part.makeLine(one, two)
                found.append(line.distToShape(mark)[0])
        shares = [d - extra for d in found for extra in (wide - turn, wide)]
        moved = True
        while moved:
            moved = False
            for end in sorted(shares):
                if 0 < end - foot < 0.3 * cube:
                    foot, moved = end + 0.01, True
        return foot

    def side_of(self, at, out):
        """How far the space's side is from a place along `out`, mm; None where it is not known, or `out` is slanted."""
        axis = max(range(3), key=lambda i: abs(out[i]))
        if self.sides is None or abs(out[axis]) < 0.9999:
            return None
        return self.sides[0][axis + 3] - at[axis] if out[axis] > 0 else at[axis] - self.sides[0][axis]

    def deep_of(self, at, out, deep):
        """`deep`, or up to the space's side where only a thin layer would be left between."""
        if self.sides is None:
            return deep
        box, cube = self.sides
        axis = max(range(3), key=lambda i: abs(out[i]))
        left = (box[axis + 3] - at[axis] if out[axis] > 0 else at[axis] - box[axis]) - deep
        return deep + left + 0.01 if abs(out[axis]) > 0.9999 and 0 < left < 0.3 * cube else deep

    def through(self, room, out):
        """`room`, open up to the space's side where a cutter comes from there. (Its far end had material over it, which the cutter cannot
        reach under, and nobody gets a bolt in: 4.7 % of a holder's surface, 2026-12-24.)"""
        if self.sides is None or not any(out.dot(way) > 0.9999 for way in self.ways):
            return room
        box, axis = self.sides[0], max(range(3), key=lambda i: abs(out[i]))
        level = max(v.Point.dot(out) for v in room.Vertexes)
        more = (box[axis + 3] if out[axis] > 0 else -box[axis]) - level
        ends = [f for f in room.Faces if all(abs(v.Point.dot(out) - level) < 1e-6 for v in f.Vertexes)]
        return room.fuse([f.extrude(out * (more + 0.01)) for f in ends]) if more > 0 and ends else room

    def front(self):
        """The rooms in front of a flat face that is held or loaded. A slope there is a steep one (it widens by a quarter of its depth):
        what grew beside the face stood on its edge in a notch, right where the hold ends, and a part of 20 g fell from 3.59 to 1.37,
        2026-12-24. So any shape has rounds there."""
        return self if self.up is not None or self.opens != SLOPE else self.rounds

    def of(self, out):
        """How a room that opens along `out` is. (What stands round one that opens upwards hangs over nothing, so it is round for a
        print too: a slope left a sharp corner along the edge of the kept body, 233 MPa in a body of 39 g, 2026-12-24.)"""
        return ROUND if self.up is not None and out.dot(self.up) > 0.7 else self.opens


WASHER = 4.0  # an end face that reaches no farther from its hole than so many times the hole's radius is all contact face
TIGHT = 0.4  # of its depth: the round at the foot of a room, and no wider. (Wide rooms took the material beside the bolt, and the whole
# part was stressed most there: 69.7 g for what 52.9 g did, 2026-12-24)
HEAD = 2.0  # a bolt's head and washer: so many times as wide as the hole


def _holes(shapes, box, how=None, outs=None, bores=None):
    """([solid cylinders], [solids]): what fills the round holes of the kept bodies and stands out of them on both sides by
    a diameter, so that nothing grows into a bolt's or a pin's place; and the room at the holes' mouths (_mouth)."""
    import Part

    found, heads = [], []
    for shape in shapes:
        for face in shape.Faces:
            surface = face.Surface
            if not isinstance(surface, Part.Cylinder):
                continue
            u0, u1, v0, v1 = face.ParameterRange
            at = face.valueAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))
            axis, centre = App.Vector(surface.Axis).normalize(), surface.Center
            foot = centre + axis * (at - centre).dot(axis)
            if face.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1)).dot(at - foot) > 0:
                continue  # (a boss, not a hole)
            ends = [(v.Point - centre).dot(axis) for v in face.Vertexes] or [v0, v1]
            row = [centre, axis, surface.Radius, min(ends), max(ends), abs(u1 - u0)]
            for other in found:  # (the two halves of one hole; a stepped hole's steps stay apart)
                if (
                    abs(other[2] - row[2]) < 1e-6
                    and abs(abs(other[1].dot(axis)) - 1) < 1e-9
                    and (centre - other[0]).cross(axis).Length < 1e-6
                ):
                    turn = 1.0 if other[1].dot(axis) > 0 else -1.0
                    shift = (centre - other[0]).dot(other[1])
                    ends = [shift + turn * row[3], shift + turn * row[4]]
                    if min(ends) <= other[4] + 1e-6 and max(ends) >= other[3] - 1e-6:
                        other[3], other[4] = min(other[3], *ends), max(other[4], *ends)
                        other[5] += row[5]
                        break
            else:
                found.append(row)
    out = []
    for centre, axis, radius, low, high, turn in found:
        if turn < math.pi * 1.2:
            continue  # (a rounded inside corner is no hole)
        out.append(
            Part.makeCylinder(radius, high - low + 4 * radius, centre + axis * (low - 2 * radius), axis)
        )
        mouths = []
        if bores is not None:
            bores.append((centre + axis * (0.5 * (low + high)), radius, mouths))
        for end, way in ((low, -1.0), (high, 1.0)):
            mouth = centre + axis * end
            if any(s.isInside(mouth + axis * (way * 0.01 * radius), 1e-6, True) for s in shapes):
                continue  # (the bottom of a hole that does not go through)
            mouths.append((tuple(mouth), tuple(axis * way)))
            rooms = _mouth(shapes, mouth, axis * way, radius, how)
            heads += rooms
            if outs is not None:
                outs += [axis * way] * len(rooms)
    return out, heads


def _outline(line, out, turn=0.0):
    """The outline of a flat face (Part.Wire) as [("line", from, to) | ("arc", middle, radius, from, angle)], anticlockwise seen against
    `out`; angle: radians, below 0 for an arc that is hollow. turn: mm, its sharp outside corners are rounded by that much."""
    import Part

    face = Part.Face(line)
    if face.normalAt(*[0.5 * (a + b) for a, b in zip(face.ParameterRange[::2], face.ParameterRange[1::2])]).dot(out) < 0:
        face = face.reversed()
    middle, rows = line.CenterOfMass, []
    for edge in line.OrderedEdges:
        ends = [edge.valueAt(q) for q in (edge.FirstParameter, edge.LastParameter)]
        ends = ends if edge.Orientation == "Forward" else ends[::-1]
        if isinstance(edge.Curve, Part.Line):
            rows.append(["line"] + ends)
        elif isinstance(edge.Curve, Part.Circle):
            sweep = (edge.LastParameter - edge.FirstParameter) * (1.0 if edge.Curve.Axis.dot(out) > 0 else -1.0) * (1.0 if edge.Orientation == "Forward" else -1.0)
            rows.append(["arc", edge.Curve.Center, edge.Curve.Radius, ends[0], sweep])
        else:  # (a free curve: in pieces that turn little)
            points = edge.discretize(24)
            points = points if edge.Orientation == "Forward" else points[::-1]
            rows += [["line", a, b] for a, b in zip(points, points[1:])]

    def way(row, end):
        if row[0] == "line":
            return (row[2] - row[1]).normalize()
        at = App.Rotation(out, math.degrees(row[4]) if end else 0.0).multVec(row[3] - row[1])
        return out.cross(at).normalize() * (1.0 if row[4] > 0 else -1.0)

    def end_of(row):
        return row[2] if row[0] == "line" else row[1] + App.Rotation(out, math.degrees(row[4])).multVec(row[3] - row[1])

    # (the way round, by the area it encloses)
    points = [p for row in rows for p in ([row[1]] if row[0] == "line" else [row[1] + App.Rotation(out, math.degrees(row[4]) * k / 8).multVec(row[3] - row[1]) for k in range(8)])]
    if sum(((a - middle).cross(b - middle)).dot(out) for a, b in zip(points, points[1:] + points[:1])) < 0:
        rows = [["line", r[2], r[1]] if r[0] == "line" else ["arc", r[1], r[2], end_of(r), -r[4]] for r in reversed(rows)]
    done = []
    for i, row in enumerate(rows):
        last = rows[i - 1]
        angle = math.atan2(way(last, True).cross(way(row, False)).dot(out), way(last, True).dot(way(row, False))) if len(rows) > 1 else 0.0
        corner = end_of(last)
        if angle > 1e-4:  # (an outside corner: an arc of radius 0, or of `turn` between two straight sides)
            cut = turn * math.tan(0.5 * angle) if row[0] == last[0] == "line" and angle < 3.0 else 0.0
            done.append(["arc", corner, 0.0, corner, angle, cut])
        done.append(list(row))
    for i, row in enumerate(done):
        if row[0] == "arc" and len(row) == 6:
            cut, one, two = row.pop(), done[i - 1], done[(i + 1) % len(done)]
            if cut > 0:
                a, b = way(one, True), way(two, False)
                begin = row[1] - a * cut
                one[2], two[1] = begin, row[1] + b * cut
                row[1:4] = [begin + out.cross(a) * turn, turn, begin]
    return done


def _rounded(points, turns):
    """The corners [(aside, up)] of a room's profile as Part edges in the plane x (aside), z (up), each rounded with its radius, or less
    where its sides are short."""
    import Part

    at = [App.Vector(x, 0, z) for x, z in points]
    edges, begin = [], at[0]
    for i in range(1, len(at)):
        if i == len(at) - 1 or not turns[i]:
            end, arc = at[i], None
        else:
            a, b = (at[i - 1] - at[i]), (at[i + 1] - at[i])
            half = 0.5 * a.getAngle(b)
            # (half of a side that has a round at its other end too: two that meet leave no strip between them)
            cut = min(turns[i] / math.tan(half), a.Length * (0.5 if turns[i - 1] else 1.0), b.Length * (0.5 if turns[i + 1] else 1.0))
            a, b = a.normalize(), b.normalize()
            end, after, middle = at[i] + a * cut, at[i] + b * cut, (a + b).normalize()
            radius = cut * math.tan(half)
            arc = Part.Arc(end, at[i] + middle * (radius / math.sin(half) - radius), after).toShape()
        if (end - begin).Length > 1e-7:
            edges.append(Part.makeLine(begin, end))
        begin = end
        if arc is not None:
            edges.append(arc)
            begin = after
    return edges


_ROOMS = {}  # _placed's key, the profile -> (the room, where it stands): both ends of each boss, and every way of making, have the same few
MANY = 60


def _placed(rows, out):
    """(a key of the outline `rows` (_outline) wherever it stands, the matrix from its own axes to the design's)."""
    found = []
    for i, first in enumerate(rows):
        x = first[2] - first[1] if first[0] == "line" else first[3] - first[1]
        if x.Length < 1e-7:
            continue
        at, x = first[1], x.normalize()
        y, key = out.cross(x), []
        for row in rows[i:] + rows[:i]:
            key.append(row[0])
            for value in row[1:]:
                key += [round((value - at).dot(way), 7) + 0.0 for way in (x, y, out)] if isinstance(value, App.Vector) else [round(value, 9) + 0.0]
        found.append((tuple(key), App.Matrix(x.x, y.x, out.x, at.x, x.y, y.y, out.y, at.y, x.z, y.z, out.z, at.z, 0, 0, 0, 1)))
    return min(found, key=lambda f: repr(f[0]))


def _swept(line, out, points, turns, turn=0.0):
    """_make_room, or a copy of the room that was made for the same outline and profile elsewhere (one takes 0.2 s, and a study with three ways
    of making has twelve and more)."""
    outline, stands = _placed(_outline(line, out, turn), out)
    key = outline, tuple((round(x, 9), round(z, 9)) for x, z in points), tuple(round(t, 9) for t in turns)
    if key not in _ROOMS:
        while len(_ROOMS) >= MANY:
            _ROOMS.pop(next(iter(_ROOMS)))
        _ROOMS[key] = _make_room(line, out, points, turns, turn), stands
    room, there = _ROOMS[key]
    room = room.copy()
    room.transformShape(stands.multiply(there.inverse()), True)
    return room


def _make_room(line, out, points, turns, turn=0.0):
    """The room over the outline `line` that is as wide beside it as its profile says (_rounded), all the way round. Its sides are
    planes, cylinders, cones and tori that go over into each other: a corner in a room is a notch in the part. (Two slopes met in an edge
    of 60 degrees under a boss, and the stress there had no end: 2.53, 1.73, 1.37, 1.14 on ever finer meshes, 2026-12-24.)"""
    import Part

    rows, high = _outline(line, out, turn), points[-1][1]
    side = _rounded(points, turns)
    edges = []
    for row in rows:
        if row[0] == "line":
            edges.append(Part.makeLine(row[1], row[2]))
        elif row[2] > 0:
            if abs(row[4]) > 2 * math.pi - 1e-6:
                edges.append(Part.makeCircle(row[2], row[1], out))
                continue
            spin = [App.Rotation(out, math.degrees(row[4]) * k).multVec(row[3] - row[1]) for k in (0.5, 1.0)]
            edges.append(Part.Arc(row[3], row[1] + spin[0], row[1] + spin[1]).toShape())
    parts = [Part.Face(Part.Wire(edges)).extrude(out * high)]

    def profile(at, aside, back):
        """The profile's face at a point of the outline; back: mm that it reaches the other way."""
        corners = [App.Vector(-back, 0, 0)] + ([App.Vector(0, 0, 0)] if back else [])
        lines = [Part.makeLine(a, b) for a, b in zip(corners, corners[1:])] + side
        closing = [App.Vector(points[-1][0], 0, high), App.Vector(-back, 0, high), App.Vector(-back, 0, 0)]
        lines += [Part.makeLine(a, b) for a, b in zip(closing, closing[1:]) if (a - b).Length > 1e-7]
        flat = Part.Face(Part.Wire(lines))
        third = out.cross(aside)
        flat.transformShape(App.Matrix(aside.x, third.x, out.x, at.x, aside.y, third.y, out.y, at.y, aside.z, third.z, out.z, at.z, 0, 0, 0, 1), True)
        return flat

    widest = max(x for x, _z in points)
    for i, row in enumerate(rows):
        if row[0] == "line":
            along = row[2] - row[1]
            if along.Length > 1e-7:
                parts.append(profile(row[1], App.Vector(along).cross(out).normalize(), 0.0).extrude(along))
            continue
        if row[4] < 0:
            if widest < 0.98 * row[2]:  # (else what is beside it fills the hollow)
                parts.append(profile(row[3], (row[1] - row[3]).normalize(), 0.0).revolve(row[1], out, math.degrees(row[4])))
            continue
        if row[2] > 0:
            first = (row[3] - row[1]).normalize()
        else:
            before = rows[i - 1]
            first = (before[2] - before[1]).cross(out).normalize() if before[0] == "line" else (before[1] + App.Rotation(out, math.degrees(before[4])).multVec(before[3] - before[1]) - before[1]).normalize() * (1.0 if before[4] > 0 else -1.0)
        parts.append(profile(row[1] + first * row[2], first, row[2]).revolve(row[1], out, math.degrees(row[4])))
    parts = [part if part.Volume > 0 else part.reversed() for part in parts]
    room = parts[0].fuse(parts[1:], 1e-6) if len(parts) > 1 else parts[0]
    room = merge_faces.refined(room)
    if len(room.Solids) != 1 or not room.isValid() or not parts[0].Volume * (1 - 1e-9) <= room.Volume <= sum(part.Volume for part in parts) * (1 + 1e-6):
        raise ValueError("no sound body")  # no-tr
    return room.Solids[0]


LEVEL = 2.5  # cubes: the radius of the round in which a slope leaves a face's level. (It began at the face's edge, a notch of 45 degrees
# there, and that decided the weight of a part: 44.1 g 1.87, 46.8 g 1.91 of 2, 2026-12-24.)


def _open_room(line, out, deep, wide, how, strip=False, slope=False, clear=None):
    """The room in front of a flat face with the outline `line` (Part.Wire), `deep` along `out` (unit vector). What grows beside
    it must not meet the face in a sharp notch, where a part breaks first: the room gets wider by `wide`, in a round that starts level with
    the face, or by a slope that prints without supports and leaves the face's level in a round (LEVEL). Cutting knows only straight sides (_Rooms). strip: a slope starts a cube beside
    the face, level with it, where that prints too (on a face that looks sideways). slope: a slope for every way of making. clear: (a
    place, mm round it that the rounded corners of the outline must leave free). Up to the space's side, where that is near."""
    import Part

    face, deep = Part.Face(line), how.deep_of(line.CenterOfMass, out, deep)
    if how.opens == STRAIGHT or wide <= 0:
        return how.through(face.extrude(out * deep), out)
    side, cube = how.side_of(line.CenterOfMass, out), how.sides[1] if how.sides else 0.25 * deep
    sideways = how.up is not None and abs(out.dot(how.up)) < 0.7
    opened = side is not None and (side <= deep + 0.3 * cube or any(out.dot(way) > 0.9999 for way in how.ways))
    try:
        turn = 0.0
        if how.of(out) == ROUND and not slope:
            wide = max(wide, 2.25 * cube) if how.sides else wide  # (a round of less than two cubes is a corner to them)
            turn_ = 0.9 * min(wide, deep)
            far = how.foot_of(line, out, wide, turn_) + wide
            points, turns = [(0.0, 0.0), (far, 0.0), (far, deep)], [0, turn_, 0.4 * deep]
            points[2] = (far, max(deep, side + 1.0)) if opened else points[2]
            turns[2] = 0.0 if opened else min(turns[2], deep - turn_, 2.0 * cube)
        else:
            lean = 1.0 / math.tan(math.radians(max(how.lean, 45.0)))
            steep = min(wide / deep, lean)
            # (A print goes level beside the face too, but not where that would be a ceiling: there its slope starts at the face's edge.)
            level = how.up is None or out.dot(how.up) > -0.7
            foot = how.foot_of(line, out, steep * deep, steep * deep) if strip and sideways else 0.0
            half = 0.5 * deep + how.more * cube
            points, turns = [(0.0, 0.0)], [0]
            onward = steep < 0.99 * lean or sideways or opened and side <= 1.5 * half  # (a slope all the way: a ceiling must lean)
            high = side + 1.0 if opened else deep
            if foot or level:  # (the strip beside the face stays flat: the round begins after it)
                part = math.tan(0.5 * (0.5 * math.pi - math.atan(steep)))
                most = 0.5 * half * math.hypot(steep, 1.0) / part
                if foot:
                    bend = min(2.0 * cube, most)
                    foot += bend * part
                else:
                    foot = how.foot_of(line, out, steep * ((side if opened else deep) if onward else half), 0.0, min(LEVEL * cube, most) * part)
                    bend = foot / part
                points.append((foot, 0.0))
                turns.append(bend)
            if onward:
                points.append((foot + steep * high, high))
                turns.append(0.0 if opened else min(1.5 * cube, 0.4 * deep))
            else:  # (then straight on: what a slope that goes on takes is lost to the part)
                points += [(foot + steep * half, half), (foot + steep * half, side + 1.0 if opened else deep)]
                turns += [2.0 * cube, 0.0 if opened else min(2.0 * cube, 0.3 * deep)]
            if not foot:  # (the corners of the outline are rounded, by little of a face that carries a load)
                turn = 2.0 * cube if clear else min(2.0 * cube, math.sqrt(0.005 * face.Area))
                while clear and turn > 0.05 * cube and _corner_near(line, out, turn, *clear):
                    turn *= 0.7
        points.append((0.0, points[-1][1]))
        turns.append(0)
        shortest = min([e.Length for e in line.Edges], default=0.0)
        for less in (1.0, 0.5, 0.25):
            try:
                return _swept(line, out, points, turns, min(turn, 0.45 * shortest) * less)
            except Exception as exc:
                why = exc
        raise why
    except Exception as exc:
        log("the room in front of a face has straight sides: %s" % exc)
    return how.through(face.extrude(out * deep), out)


def _corner_near(line, out, turn, at, free):
    """True when an outline with corners rounded by `turn` comes nearer to a place than `free`, and it did not with sharp ones."""
    import Part

    spot = Part.Vertex(at)
    if line.distToShape(spot)[0] < free:
        return False
    return any(row[0] == "arc" and row[2] == turn and (row[1] - at).Length + turn < free for row in _outline(line, out, turn))


def _mouth(shapes, mouth, out, radius, how=None):
    """What stays free in front of a hole's end, as deep as the hole is wide: a bolt's head or a washer sits there, or the part
    beside it. On a boss that is all of its end face, on a larger face a ring round the hole. (What grew on an end face came down
    to the hole or to the head's room in slivers, and there the check found the highest stress of the whole part,
    2026-12-23.)"""
    import Part

    how, room = how or _Rooms(), None
    deep = how.deep_of(mouth, out, 2.0 * radius)
    side = out.cross(App.Vector(1, 0, 0) if abs(out.x) < 0.9 else App.Vector(0, 1, 0)).normalize() * radius
    rim = Part.Vertex(mouth + side)
    for face in (f for s in shapes for f in s.Faces):
        if not isinstance(face.Surface, Part.Plane) or face.normalAt(0, 0).dot(out) < 0.9999 or face.distToShape(rim)[0] > 1e-3 * radius:
            continue
        line = face.OuterWire
        if max((p - mouth).Length for p in line.discretize(Number=60) + [v.Point for v in line.Vertexes]) <= WASHER * radius:
            room = _open_room(line, out, deep, TIGHT * deep if how.of(out) == ROUND else deep, how, clear=(mouth, HEAD * radius))
        break
    if room is None and how.opens == STRAIGHT:
        room = Part.makeCylinder(HEAD * radius, deep, mouth, out)
    if room is None:  # (a round that starts flush with the larger face would end what grows on it in an edge like a knife's)
        room = _open_room(Part.Wire(Part.makeCircle(HEAD * radius, mouth, out)), out, deep, deep, how, slope=True)
    return [s for s in room.cut(shapes).Solids if s.Volume > 0]


def _on(item):
    """[(body, face's name)] an item is on as the design is now: a face that got another number, or moved, is found again."""
    return [(bodies.body_of(obj) or obj, name) for obj, names, _moved in _sim().resolve_picks(item) for name in names]


def _in_front(study, keep, how=None, outs=None):
    """The room in front of every flat face that is held or loaded, as deep as the face is wide: another part sits there, so
    nothing grows over it (and the Static Stress check finds the face again)."""
    sim, out, done, how = _sim(), [], set(), how or _Rooms({"way": core.CUT, "along": "z"})
    for item in sim.items(study):
        if item.Suppressed:
            continue
        for body, sub in _on(item):
            if not sub.startswith("Face") or (body.Name, sub) in done:
                continue
            done.add((body.Name, sub))
            try:
                face = bodies.global_shape(body, copy=False).getElement(sub)
                if type(face.Surface).__name__ != "Plane":
                    continue
                deep = math.sqrt(face.Area)
                room = _open_room(face.OuterWire, face.normalAt(0, 0), deep, 0.25 * deep, how.front(), strip=True)
                rooms = [s for s in room.cut(keep).Solids if s.Volume > 0]
                out += rooms
                if outs is not None:
                    outs += [face.normalAt(0, 0)] * len(rooms)
            except Exception as exc:
                warn("the room in front of %s of %s: %s" % (sub, body.Label, exc))
    return out


def coverable(study, space):
    """[(item's label, words for the face, body's label, share)]: how much of each held or loaded face new material can grow over in
    `space`, for those where that is more than nothing. The search holds and loads the face as it is; in the finished part what is covered
    is gone, and the check would press on the rest alone (a bracket held at the outside of its bolts' rings: a safety factor of 0.29 where
    the search had made 1.1, 2026-12-24)."""
    from . import shape_study_check

    out, done, index, room = [], {}, _sim()._model_index(space.shape), None
    for item in _sim().items(study):
        if item.Suppressed:
            continue
        for body, sub in _on(item):
            if not sub.startswith(("Face", "Edge")):
                continue
            if (body.Name, sub) not in done:
                face = bodies.global_shape(body, copy=False).getElement(sub)
                if sub.startswith("Edge"):  # (it is gone where anything touches it: a wall that goes on in the same plane has no edge)
                    room = room or space.shape.cut(space.keep)
                    done[body.Name, sub] = ("an edge", body.Label, sum(e.Length for e in face.common(room).Edges) / max(face.Length, 1e-12))  # no-tr
                else:
                    bare = sum(space.shape.getElement(n).Area for n in shape_study_check.on_shape(space.shape, face, index))
                    done[body.Name, sub] = (_face_words(face), body.Label, 1.0 - bare / max(face.Area, 1e-12))
            if done[body.Name, sub][2] > 0.01:
                out.append((item.Label,) + done[body.Name, sub])
    return list(dict.fromkeys(out))


def _listed(names):
    return names[0] if len(names) == 1 else tr("{list} and {last}", list=", ".join(names[:-1]), last=names[-1])


ON = {  # coverable's words -> the same with the bodies it is of
    "an edge": tr("an edge of {bodies}"),
    "the inside of a hole": tr("the inside of a hole of {bodies}"),
    "the round outside": tr("the round outside of {bodies}"),
    "a flat face": tr("a flat face of {bodies}"),
    "a curved face": tr("a curved face of {bodies}"),
}


def _face_words(face):
    import Part

    if isinstance(face.Surface, Part.Cylinder):
        u0, u1, v0, v1 = face.ParameterRange
        at = face.valueAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))
        axis = App.Vector(face.Surface.Axis).normalize()
        foot = face.Surface.Center + axis * (at - face.Surface.Center).dot(axis)
        return "the inside of a hole" if face.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1)).dot(at - foot) < 0 else "the round outside"  # no-tr
    return "a flat face" if isinstance(face.Surface, Part.Plane) else "a curved face"  # no-tr


def lost_faces(shape, setup):
    """[(item's label, share, "face" or "edge")] of the setup's faces and edges of which less than LEFT is still there in the finished body `shape`: there the study
    does not press on what was asked, so its answer is no verdict."""
    from . import shape_study_check

    out, index = [], None
    for item in getattr(setup, "items", None) or []:
        if item["category"] not in ("constraint", "load"):
            continue
        for element in item["elements"]:
            if element.ShapeType == "Vertex":
                continue
            index, size = index or _sim()._model_index(shape), "Area" if element.ShapeType == "Face" else "Length"
            left = sum(getattr(shape.getElement(n), size) for n in shape_study_check.on_shape(shape, element, index)) / max(getattr(element, size), 1e-12)
            if left < LEFT:
                out.append((item["label"], left, "face" if size == "Area" else "edge"))
    return list(dict.fromkeys(out))


LEFT = 0.75  # of a held or loaded face: less than that in the finished part, and the study says nothing about what was asked
COVERED = 0.25  # of such a face: more than that open to new material, and Generate does not start


def strips(space, width):
    """[(mm wide, [x, y, z])] of the space's faces narrower than `width` that no kept or avoided body has itself: they end up in the finished part."""
    import Part

    def wide(face):
        return 2.0 * face.Area / face.Length if face.Length else 0.0

    own, out = [f for s in space.keep + space.avoid for f in s.Faces if wide(f) < width], []
    for face in space.shape.Faces:
        if wide(face) < width:
            at = face.valueAt(*[0.5 * (a + b) for a, b in zip(face.ParameterRange[::2], face.ParameterRange[1::2])])
            if not any(f.distToShape(Part.Vertex(at))[0] < 1e-3 for f in own):
                out.append((wide(face), [round(c, 2) for c in at]))
    return sorted(out)


def _without(space, taken):
    """`space` less the solids `taken`. One by one and watched: cut with all at once, two faces that nearly lie on each other took the
    whole space away and left the kept bodies alone (2026-12-24)."""
    full = space.Volume
    for one in taken:
        most = one.Volume * (1 + 1e-4) + 1e-6 * full
        for loose in (0.0, 1e-5, 1e-4, 1e-3):
            cut = space.cut([one], loose) if loose else space.cut(one)
            left = cut.Volume
            if -1e-6 * full <= full - left <= most:
                break
            log("a cut in the space went wrong (%.4g mm3 gone, the body has %.4g), once more with a tolerance" % (full - left, one.Volume))
        else:
            raise GenerativeError(tr("The space could not be made: an avoided body, or what stays free in front of a face, cannot be cut out of it. Change the margin a little."))
        space, full = cut, left
    return space


NO_OFFSET = tr("The clearance round {body} ({clearance} mm) is kept by the grid's cubes, because its shape has no exact offset; it is measured on the finished part.")


def _grown(solid, clear):
    """All places nearer to `solid` than `clear`, or None where OpenCASCADE has no such body. It gives none where a hole closes: the hole
    is filled first (all of it is that near). And it may give a wrong one that calls itself valid, so the distance is measured."""
    import Part

    def tried(shape, join):
        try:
            grown = shape.makeOffsetShape(clear, 1e-4, join=join)
            if grown.isNull() or not grown.Shells:
                return None
            grown = grown if grown.Solids else Part.Solid(grown.Shells[0])
            if not grown.isValid() or grown.Volume <= shape.Volume or len(grown.Shells) != len(shape.Shells):
                return None
            return grown if min(shell.distToShape(shape)[0] for shell in grown.Shells) > 0.999 * clear else None
        except Exception:
            return None

    def filled():
        plugs = []
        for face in solid.Faces:
            surface = face.Surface
            if isinstance(surface, Part.Cylinder) and surface.Radius <= clear * (1 + 1e-9):
                u0, u1, v0, v1 = face.ParameterRange
                middle = face.valueAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))
                axis = App.Vector(surface.Axis).normalize()
                foot = surface.Center + axis * (middle - surface.Center).dot(axis)
                if face.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1)).dot(middle - foot) < 0:
                    ends = [(v.Point - surface.Center).dot(axis) for v in face.Vertexes]
                    plugs.append(Part.makeCylinder(surface.Radius, max(ends) - min(ends), surface.Center + axis * min(ends), axis))
        if not plugs:
            return None
        whole = merge_faces.refined(solid.fuse(plugs))
        return whole.Solids[0] if whole.isValid() and len(whole.Solids) == 1 else None

    for make in (lambda: solid, filled):
        try:
            shape = make()
        except Exception:
            shape = None
        for join in (0, 2) if shape is not None else ():
            grown = tried(shape, join)
            if grown is not None:
                return grown
    return None


CORNER = 0.3, 1.5  # of a sheet's thickness, and cubes: the radius that a cut part's inside corners round an avoided body get, whichever is more


def _cut_round(solid, axis, low, high, clear, radius):
    """What stays free round an avoided body in a part that is cut from the sheet low..high across `axis`: the same outline all the way
    through, `clear` mm away from the body everywhere, with no outside corner sharper than `radius`: that is an inside corner of the part.
    (The body's own corner, 90 degrees all through the sheet, broke first at every weight: 58 g 1.46 of 2, 2026-12-24.) As a cutter leaves
    it: a little wider beside the faces (generative_mill.ROUND), so the corner itself is all but touched. None: it is round enough as it is
    and nothing more is to stay free, or it is not in the sheet. Raises ValueError where no such outline can be made."""
    import Part

    from .generative_mill import ROUND as JUST

    share = JUST + 0.02  # (a corner that lay exactly on the round cut it in two)
    out = App.Vector(*[1.0 if i == axis else 0.0 for i in range(3)])
    size, at = [2.0 * solid.BoundBox.DiagonalLength + 1.0] * 3, solid.BoundBox.Center
    at = [at[i] - 0.5 * size[i] for i in range(3)]
    size[axis], at[axis] = high - low, low
    part = solid.common(Part.makeBox(*size, App.Vector(*at)))
    if not part.Solids or part.Volume <= 1e-9 * solid.Volume:
        return None

    def prism(faces):
        return [f.extrude(out * (high - low)) for f in faces]

    def lacks(faces):
        """mm3 of the body in the sheet that the outline does not have."""
        return part.cut(prism(faces)).Volume if faces else part.Volume

    def aside(faces, by, join=0):
        """The outline wider by `by` (below 0: narrower); what is too narrow for that is gone."""
        found = []
        for f in faces:
            try:
                found += [g for g in f.makeOffset2D(by, join).Faces if g.Area > 0]
            except Exception:
                if by > 0:
                    raise ValueError("no offset")  # no-tr
        if len(found) < 2:
            return found
        return merge_faces.refined(found[0].fuse(found[1:])).Faces

    line = None
    for height in (0.5, 0.25, 0.75):
        wires = part.slice(out, low + height * (high - low))
        try:
            line = Part.makeFace(wires, "Part::FaceMakerBullseye").Faces if wires else []
        except Exception:
            line = []
        for f in line:
            f.translate(out * (low - f.CenterOfMass.dot(out)))
        if line and lacks(line) <= 1e-6 * part.Volume:
            break
    else:  # (its outline is not the same at every height: what it covers seen along the cut)
        import TechDraw

        line = []
        for one in part.Solids:
            f = Part.Face(TechDraw.findShapeOutline(one, 1, out))
            f.translate(out * (low - f.CenterOfMass.dot(out)))
            line.append(f)
        line = aside(line, 1e-3)  # (it is seen in facets)
        if lacks(line) > 1e-6 * part.Volume:
            raise ValueError("no outline")  # no-tr
    before = sum(f.Area for f in line)
    if clear > 0:
        line = aside(line, clear)
    lone = all(len(f.Edges) == 1 for f in line)  # (a round pin leaves no corner, however thin it is)
    if not lone:
        again = aside(aside(line, -radius), radius)
        if sum(f.Area for f in again) < (1.0 - 1e-4) * sum(f.Area for f in line):
            wider = [aside(aside(line, (share - 1.0) * radius), radius), aside(line, radius)]  # (the second: narrower than such a round)
            line = next((w for w in wider if w and lacks(w) <= 1e-6 * part.Volume), None)
            if line is None:
                raise ValueError("no round outline")  # no-tr
    if clear <= 0 and abs(sum(f.Area for f in line) - before) < 1e-6 * before:
        return None
    room = Part.Compound(prism(line))
    if not room.isValid() or lacks(line) > 1e-6 * part.Volume:
        raise ValueError("no sound room")  # no-tr
    return room


SHARP = tr("{body} has a shape that a cut part cannot be led round in a curve here: a sharp corner of it stays sharp in the part, and may be where the part breaks first.")
WIDER = (0.0, 0.2, 0.45, 0.8)  # cubes


class Space:
    """Where the part may be: .keep, .avoid (Part solids), .start, .box, .shape (everything material may be in, kept
    bodies included), .notes. making: the way of making whose rooms in front of faces it has (_Rooms). Made on the caller's thread."""

    def __init__(self, study, making=None):
        found, wrong = [], None
        for more in WIDER:  # (a room can meet another body in a strip too: with a little more room beside the face it does not)
            try:
                cube = self._make(study, making, more)
            except GenerativeError as exc:
                wrong = wrong or exc
                continue
            found.append((len(strips(self, 0.1 * cube)), more))
            if not found[-1][0]:
                return
        if not found:
            raise wrong
        if min(found)[1] != WIDER[-1] or found[-1][1] != WIDER[-1]:
            self._make(study, making, min(found)[1])

    def _make(self, study, making, more):
        """All of it, with `more` cubes of extra room beside each face. Gives a cube's size."""
        import Part

        chosen = settings(study)
        how = _Rooms(making, chosen["ways"][core.PRINT]["angle"])
        self.notes = []
        self.kept_names = [b.Label for b in kept(study)]
        self.keep = [bodies.global_shape(b) for b in kept(study)]
        if not self.keep:
            raise GenerativeError(tr("Choose the bodies to keep first (DESIGN SPACE > Keep)."))
        self.avoid = [bodies.global_shape(b) for b in avoided(study)]
        body = starting(study)
        self.start = bodies.global_shape(body) if body is not None else None
        self.box = _box_of(self.keep + ([self.start] if self.start is not None else []))
        if self.start is None:
            margin = core.margin_of(self.box, chosen)
            self.box = [v - margin if i < 3 else v + margin for i, v in enumerate(self.box)]
        self.planes = [None, None, None]
        middle = _box_of(self.keep)
        for axis in range(3):
            if not chosen["mirror"][axis]:
                continue
            place = chosen["planes"][axis]
            place = 0.5 * (middle[axis] + middle[axis + 3]) if place is None else place
            self.planes[axis] = place
            if not self.box[axis] < place < self.box[axis + 3]:
                raise GenerativeError(
                    tr("The symmetry plane across {axis} lies outside the space.", axis=core.AXES[axis].upper())
                )
            half = max(place - self.box[axis], self.box[axis + 3] - place)
            self.box[axis], self.box[axis + 3] = place - half, place + half
        if how.opens != STRAIGHT:
            how.foot = max(how.foot, core.step_for(self.box, chosen)) + more * core.step_for(self.box, chosen)
        how.sides, how.more = (self.box, core.step_for(self.box, chosen)), more
        how.rounds = copy.copy(how)
        how.rounds.opens = ROUND
        self.sheet, self.layer = "", None  # (axis, low, high) of the sheet a cut part comes from
        slab = self._one_sheet(how.along, middle) if how.along is not None else []
        self.outs = []  # which way each room in front of a face opens
        self.bores = []  # (the middle of a kept body's hole, its radius, [(mouth, which way it opens)])
        self.holes, heads = _holes(self.keep, self.box, how, self.outs, self.bores) if chosen["holes"] else ([], [])
        space = self.start
        if space is None:
            low = App.Vector(*self.box[:3])
            space = Part.makeBox(*[self.box[i + 3] - self.box[i] for i in range(3)], low)
        taken, own = list(self.holes) + heads + _in_front(study, self.keep, how, self.outs) + slab + self.avoid, [b.Label for b in avoided(study)]
        clear, self.wide = chosen["clearance"], []  # (number, label, shape) of the avoided bodies round which only the cubes keep the clearance
        if clear > 0:
            for shape, label in zip(self.avoid, own):
                grown = [_grown(s, clear) for s in shape.Solids]
                taken += [g for g in grown if g is not None]
                if None in grown:
                    self.wide.append((len(self.wide), label, Part.Compound([s for s, g in zip(shape.Solids, grown) if g is None])))
                    self.notes.append(tr(NO_OFFSET, body=label, clearance=core.fmt(clear, 4)))  # no-tr
        self.taken = taken
        first = len(self.holes) + len(self.outs)
        self.beside = range(first, first + len(slab))  # (of .taken: what is above and under the sheet a cut part comes from)
        # (what the person drew of the space's sides: its corners in the part are theirs to round. Those of the rooms made here are not.)
        drawn = [f for s in taken[first + len(slab):] + ([self.start] if self.start is not None else []) for f in s.Faces]
        self.drawn = Part.Compound(drawn) if drawn else None
        self.avoided = {len(taken) - len(own) + i: label for i, label in enumerate(own)} if clear <= 0 else {}
        if self.layer is not None:  # (after `drawn`: these corners are made here)
            taken += self._cut_rooms(own, clear, core.step_for(self.box, chosen), more)
        self.shape = _without(space, taken).fuse(self.keep)
        if self.shape.isNull() or not self.shape.Volume > 0:
            raise GenerativeError(tr("The space is empty: the avoided bodies take all of it."))
        solids = self.shape.Solids
        if len(solids) > 1:  # (crumbs in the corners that nothing can reach)
            whole = [s for s in solids if any(s.BoundBox.intersect(k.BoundBox) and any(s.isInside(v.Point, 1e-6, True) for v in k.Vertexes[:4]) for k in self.keep)]
            if 0 < len(whole) < len(solids):
                self.shape = whole[0] if len(whole) == 1 else Part.Compound(whole)
        return core.step_for(self.box, chosen)

    def _cut_rooms(self, labels, clear, cube, more):
        """The rooms round the avoided bodies that give a cut part round inside corners there (_cut_round)."""
        axis, low, high = self.layer
        out, radius = [], max(CORNER[0] * (high - low), (CORNER[1] + more) * cube)
        for shape, label in zip(self.avoid, labels):
            try:
                out += [room for room in (_cut_round(one, axis, low, high, clear, radius) for one in shape.Solids) if room is not None]
            except Exception as exc:
                log("no round corners in the sheet round %s: %s" % (label, exc))
                self.notes.append(tr(SHARP, body=label))  # no-tr
        return out

    def _one_sheet(self, axis, middle):
        """A part that is cut comes from one sheet: as thick as what the kept bodies share along the cut, level with their faces.
        Returns what of the box round them is outside of the sheet."""
        import Part

        boxes = [_box_of([shape]) for shape in self.keep]
        low, high = max(b[axis] for b in boxes), min(b[axis + 3] for b in boxes)
        if high - low < 0.02 * (middle[axis + 3] - middle[axis]):
            raise GenerativeError(
                tr("The kept bodies share no thickness along {axis}, so no one sheet can be cut to join them. Choose another cutting direction.", axis=core.AXES[axis].upper()))
        self.sheet = tr("It is cut from one sheet {thickness} mm thick: as thick as what the kept bodies share along {axis}.", thickness=core.fmt(high - low, 4), axis=core.AXES[axis].upper())
        out = [label for label, box in zip(self.kept_names, boxes) if max(low - box[axis], box[axis + 3] - high) > core.LEVEL * (middle[axis + 3] - middle[axis])]
        if out:
            self.sheet = ""
            self.notes.append(trn("{bodies} stands out of the sheet that the kept bodies share along {axis}, {thickness} mm thick: no one cut makes such a part, so what is cut along {axis} will not be recommended. Make them equally high, or choose another way of making.", "{bodies} stand out of the sheet that the kept bodies share along {axis}, {thickness} mm thick: no one cut makes such a part, so what is cut along {axis} will not be recommended. Make them equally high, or choose another way of making.", len(out), bodies=_listed(out), axis=core.AXES[axis].upper(), thickness=core.fmt(high - low, 4)))
        self.layer = (axis, low, high)
        a, b = middle[axis], middle[axis + 3]
        if self.planes[axis] is not None:  # (the box stays the same on both sides of a symmetry plane)
            half = max(self.planes[axis] - a, b - self.planes[axis])
            a, b = self.planes[axis] - half, self.planes[axis] + half
        self.box[axis], self.box[axis + 3] = a, b
        out = []
        for a, b in ((a, low), (high, b)):
            if b - a > 1e-6 * (high - low):
                size, at = [self.box[i + 3] - self.box[i] for i in range(3)], list(self.box[:3])
                size[axis], at[axis] = b - a, a
                out += [s for s in Part.makeBox(*size, App.Vector(*at)).cut(self.keep).Solids if s.Volume > 0]
        return out


def _tessellated(shape, step):
    import numpy as np

    points, triangles = shape.tessellate(max(min(0.05 * step, 0.2), 0.005))
    return np.array([(p.x, p.y, p.z) for p in points], float).reshape(-1, 3), np.array(triangles, np.int64).reshape(-1, 3)


# -- before it runs --------------------------------------------------------------------------------
def precheck(study, spaces=None):
    """[("error" | "warning", sentence)]: an error stops Generate. spaces: a dict that gets the spaces it made, by their rooms' key."""
    from . import shape_setup, simulation_core

    out, sim = [], _sim()
    chosen = settings(study)
    keep = kept(study)
    if not keep:
        out.append(("error", tr("Choose the bodies to keep (DESIGN SPACE > Keep): what the part must have, such as the bosses round its bolts.")))
    out += [("error", text) for text in core.missing(chosen)]
    names = {b.Name for b in keep}
    cases = sim.load_cases(study)
    lost = {i.Name for i in sim.lost_items(study)}
    for case in cases:
        where = (lambda text, name=case["label"]: tfmt("{case}: {text}", case=name, text=text)) if len(cases) > 1 else (lambda text: text)
        found = {"constraint": 0, "load": 0}
        for item in sim.items(study, case=case["id"]):
            if item.Suppressed:
                continue
            data = sim.item_data(item)
            if item.Name in lost:
                out.append(("error", tr("{item}: what it was on is gone. Edit it and pick again, or delete it.", item=item.Label)))
                continue
            cannot = shape_setup.refusal(data["category"], data["kind"], data.get("options") or {})
            if cannot:
                out.append(("error", shape_study_core.fill(shape_setup.NOT_USED, item=item.Label, reason=cannot)))
            on = {bodies.body_of(o).Name for o, _s in sim._picks(item.References) if bodies.body_of(o) is not None}
            if on and not on <= names:
                out.append(("error", tr("{item} is on a body that is not kept: only kept bodies can be held and loaded.", item=item.Label)))
            found[data["category"]] = found.get(data["category"], 0) + 1
        gravity = sim.case_gravity(study, case["id"])
        if not found["constraint"]:
            out.append(("error", where(tr("Nothing holds the part: add a constraint to a face of a kept body."))))
        if not found["load"]:
            if gravity.get("on"):
                out.append(("warning", where(tr("Only its own weight loads the part."))))
            else:
                out.append(("error", where(tr("Nothing loads the part: add a load to a face of a kept body."))))
    rows = materials(study) if keep else []
    for m in rows:  # (without them neither the search nor the Static Stress check can be done, or the weight means nothing)
        out += [("error", text) for text in simulation_core.material_problems(m["name"], m)]
        if not (m["density"] or 0.0) > 0:
            out.append(("error", tr("{material} has no density, so no weight is known: choose another study material.", material=m["name"])))
    if chosen["light"]["on"]:
        weak = [m["name"] for m in rows if not _strength(study, m)]
        if weak:
            out.append(("error", tr("{materials}: no strength is known, so a safety factor means nothing. Choose another material, or the stiffest part alone.", materials=", ".join(weak))))
    elif chosen["stiff"]["on"]:
        weak = [m["name"] for m in rows if not _strength(study, m)]
        if weak:
            out.append(("warning", tr("{materials}: no strength is known, so no safety factor can be found. A part of it is never called strong enough, nor recommended.", materials=", ".join(weak))))
    out += [("warning", simulation_core.BREAKS_FIRST % (m["name"], tr("The safety factor"))) for m in rows if simulation_core.breaks_first(m)]
    if chosen["materials"] and len(rows) < len(chosen["materials"]):
        out.append(("warning", tr("A material this study uses is no longer in the list.")))
    if keep and not any(level == "error" for level, _t in out):
        out += _space_checks(study, chosen, keep, spaces)
    return out


def _space_checks(study, chosen, keep, made=None):
    out = []
    try:
        shapes = [(b.Label, bodies.global_shape(b, copy=False)) for b in keep]
        away = [(b.Label, bodies.global_shape(b, copy=False)) for b in avoided(study)]
        for label, shape in shapes:
            for other, bad in away:
                if shape.BoundBox.intersect(bad.BoundBox):
                    common = shape.common(bad).Volume
                    if common > 1e-6 * shape.Volume:
                        out.append(("error", tr("{body} (kept) and {other} (avoided) overlap: one place cannot be both.", body=label, other=other)))
        body = starting(study)
        if body is not None:
            first = bodies.global_shape(body, copy=False)
            for label, shape in shapes:
                if first.distToShape(shape)[0] > 1e-4:
                    out.append(("error", tr("The starting shape does not touch {body}: it has to reach every kept body.", body=label)))
        ways = {_Rooms(making).key: making for making in reversed(core.makings(chosen))}  # (each has free room of its own shape)
        spaces = [Space(study, making) for making in ways.values()] or [Space(study)]
        if made is not None:
            made.update(zip(ways, spaces))
        space = spaces[-1]
        out += [("warning", text) for text in dict.fromkeys(text for one in spaces for text in one.notes)]
        step = core.step_for(space.box, chosen)
        for label, shape in shapes:
            box = shape.BoundBox
            if min(box.XLength, box.YLength, box.ZLength) < 1.5 * step:
                out.append(
                    ("warning", tr("{body} is thinner than two cubes of the grid ({size} mm each): choose a finer detail or a thicker body.", body=label, size=core.fmt(step, 2)))
                )
        covered = {}  # (item, words for the face) -> {body: share}: one line for each item, not for each of its faces
        for one in spaces:
            for item, words, label, share in coverable(study, one):
                row = covered.setdefault((item, words, share > COVERED), {})
                row[label] = max(share, row.get(label, 0.0))
        for (item, words, much), row in covered.items():
            on, share = tr(ON[words], bodies=_listed(list(row))), max(round(100 * max(row.values())), 1)  # no-tr (marked above)
            if much:
                out.append(("error", tr("{item} is on {place}, and new material can grow over {share} % of it. Pick a face that stays free, such as the inside of the hole, or put an avoided body in front of it.", item=item, place=on, share="%d" % (share,))))
            else:
                out.append(("warning", tr("{item} is on {place}: new material can grow over {share} % of it.", item=item, place=on, share="%d" % (share,))))
        apart = [sum(any(s.distToShape(k)[0] < 1e-6 for _l, k in shapes) for s in one.shape.Solids) > 1 for one in spaces]
        if len(shapes) > 1 and any(apart):
            out.append(("error", tr("The avoided bodies cut the kept ones off from each other: no part can join them.")))
        for axis in range(3):
            if space.planes[axis] is not None and not _mirrored(shapes, axis, space.planes[axis]):
                out.append(
                    ("warning", tr("The kept bodies are not the same on both sides of the symmetry plane across {axis}: what grows between them will be.", axis=core.AXES[axis].upper()))
                )
    except GenerativeError as exc:
        out.append(("error", str(exc)))
    except Exception as exc:
        warn("generative pre-check: %s" % exc)
        out.append(("warning", tr("The space could not be checked: {error}", error=exc)))
    return out


def _mirrored(shapes, axis, place):
    normal = App.Vector(*[1.0 if i == axis else 0.0 for i in range(3)])
    rows = []
    for _label, shape in shapes:
        for solid in shape.Solids:
            c = solid.CenterOfMass
            rows.append(([c.x, c.y, c.z], solid.Volume))
    for middle, size in rows:
        other = list(middle)
        other[axis] = 2 * place - other[axis]
        if not any(
            abs(volume - size) < 1e-3 * size and math.dist(where, other) < 1e-2 * max(1.0, size ** (1 / 3))
            for where, volume in rows
        ):
            return False
    return bool(normal)


# -- what the outcomes depend on -------------------------------------------------------------------
def fingerprint(study):
    """A key of everything every outcome of the study depends on (the way of making, the objective and the material are
    the outcome's own)."""
    sim, chosen = _sim(), settings(study)
    start = starting(study)
    parts = [
        [sim._shape_key(sim._shape_facts(b)) for b in kept(study)],
        [sim._shape_key(sim._shape_facts(b)) for b in avoided(study)],
        sim._shape_key(sim._shape_facts(start)) if start is not None else None,
        {k: chosen[k] for k in ("mirror", "thinnest", "detail", "holes")},
        # (what is set but does nothing now makes no outcome out of date)
        [place if on else None for on, place in zip(chosen["mirror"], chosen["planes"])],
        chosen["margin"] if start is None else None,
        chosen["clearance"] if avoided(study) else None,
        [sim.body_basis(study, b) for b in kept(study)],
    ]
    for case in sim.load_cases(study):
        gravity = sim.case_gravity(study, case["id"])
        parts.append([case["id"], gravity if gravity.get("on") else None])
        parts += [sim._item_key(i) for i in sim.items(study, case=case["id"]) if not i.Suppressed]
    return "%08x" % zlib.crc32(json.dumps(parts, sort_keys=True, default=str).encode())


def _material_key(row):
    return "%08x" % zlib.crc32(json.dumps({k: row.get(k) for k in ("youngs_mpa", "poisson", "density", "yield_mpa", "ultimate_mpa")}, sort_keys=True).encode())


# -- outcomes --------------------------------------------------------------------------------------
_OUTCOMES = change_log.Chosen(lambda obj: bodies.kind(obj) == OUTCOME)  # (asked for at every look at the workspace)


def outcomes(study):
    """The outcome objects of a study, in the order they were made."""
    if study is None:
        return []
    found = [o for o in _OUTCOMES.of(study.Document) if getattr(o, STUDY_LINK, None) is study]
    return sorted(found, key=lambda o: row_number(o))


def row_number(obj):
    return int(bodies.load_meta(obj, OUT_PROP).get("number", 0))


_NEEDED = ("making", "goal", "material", "material_from", "material_key", "state", "mass", "make")


def orphans(doc):
    """The outcomes whose study is gone: Undo of New Study leaves them, so that Redo has them again. (One that does not say at all which
    study it is of is none of them.)"""
    return [o for o in doc.Objects if bodies.kind(o) == OUTCOME and STUDY_LINK in o.PropertiesList and getattr(o, STUDY_LINK) not in doc.Objects]


def drop_orphans(doc):
    """Once a design is opened (doc_opened): megabytes that nobody can see or delete do not stay in the file for good. Only where there
    is nothing to undo or redo: a Redo that links to an object that is gone ended FreeCAD, and Undo of a deleted study did not bring it
    back (2026-12-24)."""
    try:
        gone = [] if doc.UndoCount or doc.RedoCount else [o for o in orphans(doc) if getattr(o, STUDY_LINK) is None]
        window = None
        if gone and App.GuiUp:
            import FreeCADGui as Gui

            window = Gui.getDocument(doc.Name)
        clean = window is not None and not window.Modified
        for obj in gone:
            doc.removeObject(obj.Name)
        if clean:  # (nobody is asked to save what they did not change)
            window.Modified = False
        if gone:
            log("%d outcomes of a study that is gone were taken out of the design" % len(gone))
    except Exception as exc:
        warn("outcomes without a study: %s" % exc)


def rows(study, now=None):
    """The outcomes as plain rows for the lists: generative_core's words ("state", "mass" kg, "safety", "movement" mm, "stress" MPa,
    "make", "goal", "making", "material", "title", "number", "stale", "cases", "notes", "why") and "name", the object's."""
    found = outcomes(study)
    if not found:
        return []
    now = now or fingerprint(study)
    here, chosen = {m["key"]: _material_key(m) for m in materials(study)}, settings(study)
    out = []
    for obj in found:
        row = bodies.load_meta(obj, OUT_PROP)
        if any(row.get(k) is None for k in _NEEDED) or not isinstance(row["make"], dict) or "level" not in row["make"] or "words" not in row["make"]:
            warn("%s cannot be read from the file: Generate again, or delete it" % obj.Label)
            continue
        row["name"] = obj.Name
        row["title"] = obj.Label
        row["stale"], row["stale_why"] = row.get("signature") != now, core.CHANGED
        if not row["stale"] and here.get(row["material_from"]) != row["material_key"]:
            row.update(stale=True, stale_why=tr("{material} is not a material of this study any more, or its values were changed. Generate again.", material=row["material"]))
        try:
            core.in_words(row)
            row = core.judged(row, chosen)
        except Exception as exc:  # (damaged numbers: it stays in the list, and nothing is claimed for it)
            warn("%s: %s: %s" % (row["title"], type(exc).__name__, exc))
            row.update(stale=True, stale_why=tr("It cannot be read well from the file. Generate again."))
        out.append(row)
    try:
        core.say_heavy_prints(out)
    except Exception as exc:  # (damaged numbers again: the lists go without the sentence)
        warn("no comparison of the prints' weights: %s: %s" % (type(exc).__name__, exc))
    return out


def row_of(obj):
    study = getattr(obj, STUDY_LINK, None)
    return next((r for r in rows(study) if r["name"] == obj.Name), None) if study is not None else None


def mesh_of(obj):
    """(points, triangles) of an outcome, mm in design coordinates; None for one without a body."""
    text = getattr(obj, MESH_PROP, "")
    return core.unpack(text) if text else None


def solid_of(obj):
    shape = getattr(obj, SOLID_PROP, None)
    return shape if shape is not None and not shape.isNull() else None


def delete_outcome(obj):
    obj.Document.removeObject(obj.Name)


# -- working them out ------------------------------------------------------------------------------
def _optimize(problem_, options, progress):
    """In a FreeCAD beside this one: a thread of this program would make the window stutter and be slower itself."""
    from . import own_process, shape_opt_core, voxel_core

    return own_process.run(shape_opt_core.optimize, problem_, options, progress=progress, stopped=voxel_core.Stopped)


class _Made:
    """The body of a try: .points, .triangles, .facts; `read()` on the caller's thread gives .shape."""

    def __init__(self, row):
        with open(row["solid"], encoding="utf-8") as handle:
            self.text = handle.read()
        self.points, self.triangles, self.facts, self.free = row["points"], row["triangles"], row["facts"], row["free"]
        self.shape = None

    def read(self):
        self.shape, self.text = _from_text(self.text), ""


def _solid(grid, density, shape, keep, volume, known, progress, rule=None):
    """shape, keep: BREP texts. Runs in the run's thread; the cutting is done in a FreeCAD beside this one."""
    from . import os_files, shape_study_make

    folder = tempfile.mkdtemp(prefix="%s%d_" % (FOLDER, os.getpid()))
    try:
        row = shape_study_make.made(
            folder, grid, density, shape, keep, volume, known, tell=lambda share=None, words=None: progress(None, words), rule=rule
        )
        return _Made(row)
    except _sim().SimulationError as exc:  # (so the FreeCAD beside this one says that no sound solid came out)
        raise _voxel_error()(str(exc)) from exc
    finally:
        os_files.drop_folder(folder)


FOLDER = "fission180_generative_"  # and the number of the program that made it


def _sweep():
    """The folders of a Fission 180 that was killed."""
    from . import crashlog_core, os_files

    try:
        top = tempfile.gettempdir()
        for name in os.listdir(top):
            if name.startswith(FOLDER):
                owner, path = name[len(FOLDER):].partition("_")[0], os.path.join(top, name)
                if not crashlog_core.pid_alive(owner) if owner.isdigit() and "_" in name[len(FOLDER):] else time.time() - os.path.getmtime(path) > 86400:
                    os_files.drop_folder(path)
    except OSError as exc:
        log("old folders of Generative Design could not be looked for: %s" % exc)


def _setup(study, keep, material_row, step):
    """What holds and loads the kept bodies, in the design's own axes (the directions of making and the symmetry are)."""
    from . import shape_setup

    key = material_row["key"]
    if not key.startswith("own:"):
        return shape_setup.setup_of(study, keep, material=key, step=0.5 * step, square=False)
    first = [b for b in keep if _sim().model_material(b)[0] == key[4:]]
    return shape_setup.setup_of(study, first + [b for b in keep if b not in first], step=0.5 * step, square=False)


def _cases(setup, grid, solid):
    from . import shape_setup

    return shape_setup.cases_of(setup, grid, solid)


def _check(shape, setup, element_size=0.0, like=None, fine=(), rib=None):
    """like: the first check's result, when the same body is solved again with other elements. fine: [([x, y, z], mm)] places that need
    elements 0.4 times that long, besides those where the stress is high. rib: ([x, y, z], mm) the thinnest one: what the study says there
    comes in the result's "rib" (_at_rib)."""
    from . import shape_study_check

    if fine:
        like.close = list(like.close) + list(fine)  # (Answer: finer_mesh() makes the mesh finer there too)
    check = shape_study_check.Check(shape, setup, element_size, like=like)
    if rib is not None:
        done = check._done

        def with_rib(rows, job):  # (while the solved study is still there)
            done(rows, job)
            check.result["rib"] = _at_rib(job.study, check.result.sizes, *rib)
            log("shape check: the thinnest rib, %s mm at %s: elements of %s mm, safety factor %s there" % (
                core.fmt(rib[1], 3), ", ".join(core.fmt(v, 3) for v in rib[0]), core.fmt(check.result["rib"]["size"], 3), core.fmt(check.result["rib"]["safety"], 3)))

        check._done = with_rib
    return check


def _at_rib(study, sizes, at, rib):
    """{"mm", "size": how long the elements' edges are there, mm, "safety": the lowest safety factor within a rib's thickness and an element}."""
    import numpy as np

    out = {"mm": rib, "size": None, "safety": None}
    if sizes is None or not len(sizes.points):
        return out
    far = np.linalg.norm(sizes.points - np.asarray(at, float), axis=1)
    out["size"] = float(np.median(sizes.edge[far <= max(float(far.min()) * 1.001, 0.6 * rib)]))
    lowest, reach = [], rib + out["size"]
    for case in _sim().load_cases(study):
        found = _sim().results(study, case["id"])
        if found is None:
            return out
        near = [v for p, v in zip(found.points, found.values("safety")) if p is not None and v is not None and v == v and math.dist(tuple(p), at) <= reach]
        lowest += near
        if not near:
            return out
    out["safety"] = float(min(lowest)) if lowest else None
    return out


def _form(made, shape, keep, step, tell):
    from . import generative_form

    return generative_form.cage_of(made, shape, keep, step, tell)


WHOLE = 0.98  # of the whole space's weight: no body may get heavier than that by thicker ribs

ENGINE = {"optimize": _optimize, "solid": _solid, "setup": _setup, "cases": _cases, "check": _check, "form": _form}

WAITING, WORKING, DONE = "waiting", "working", "done"


COMING = tr("The editable form is still being made. The solid can be used already.")
NO_RIBS = tr("No editable form was made: its ribs would be too thin to be judged as well.")
NOT_FINISHED = tr("The editable form was not finished. Generate again to get one.")
NOT_MADE = tr("The editable form was cancelled before it was made. Generate again to get one.")


class Task:
    """One outcome of a run: .wish (generative_core.plan's row), .state WAITING / WORKING / DONE / "failed" / "cancelled", .share 0..1,
    .words what it is doing, .outcome the object made."""

    def __init__(self, wish, number):
        self.wish = wish
        self.number = number
        self.state = WAITING
        self.share = 0.0
        self.words = tr("Waiting")
        self.stopped = False
        self.outcome = None
        self.tries = []
        self.blind = False  # the search's own estimate said that nothing here is strong enough: a part of half the space all the same
        self.start = None  # kg: what the stiffest part without a target mass began with
        self.settled = False  # the tries are over, the best one is being measured
        self.refused = []  # bodies that did not come out sound or could not be checked (core.after_refusal's rows): tries that failed
        self.later = None  # its solid is in the design and its editable form still to come: {"best", "box", "seconds"}
        self.notes = []
        self.view = None  # the newest density on the way there (generative_view draws it)
        self.seconds = 0.0

    title = property(lambda self: tfmt("{way}, {material}", way=core.way_text(self.wish["making"]), material=self.wish["material"]["name"]))


RUNS = {}  # document name -> its newest Run


def run_of(study):
    """The run that works for this study now, or None."""
    run = RUNS.get(study.Document.Name)
    return run if run is not None and run.study_name == study.Name and run.state == WORKING and run._alive() else None


def busy():
    """The run that is working in any design, or None."""
    return next((r for r in RUNS.values() if r.state == WORKING), None)


def stop(study):
    run = run_of(study)
    if run is not None:
        run.cancel()


def generate(study, only=None):
    """Start working the study's outcomes out: a Run to poll. only: keys of the plan (None = all)."""
    reason = problem()
    if reason:
        raise GenerativeError(reason)
    other = busy()
    if other is not None and not other._alive():  # (its design was closed: it ends at its next safe place)
        other.wait(30)
        other = busy()
    if other is not None:
        raise GenerativeError(tr("{other} is still being worked out: wait for it, or cancel it.", other=other.label))
    spaces = {}
    bad = [text for level, text in precheck(study, spaces) if level == "error"]
    if bad:
        raise GenerativeError(tjoin(" ", bad))
    _sweep()
    _sim().repair_picks(study)  # (as a simulation does before it solves)
    run = Run(study, only, spaces)
    RUNS[study.Document.Name] = run
    return run


class Run:
    """The outcomes of one Generate. poll() from a timer (or wait()); .state "working" / "done" / "cancelled"; .tasks."""

    def __init__(self, study, only=None, spaces=None):
        """spaces: the ones that were just made for the pre-check (precheck), not to make them all again."""
        spaces = spaces or {}
        self.study = study
        self.study_name = study.Name
        self.doc = study.Document
        self.doc_name = study.Document.Name
        self.label = study.Label
        self.state = WORKING
        self.started = time.time()
        self.chosen = settings(study)
        self.space = spaces.get(_Rooms().key) or Space(study)
        self.signature = fingerprint(study)
        found = materials(study)
        wishes = core.plan(self.chosen, found)
        if only is not None:
            wishes = [w for w in wishes if w["key"] in only]
        if not wishes:
            raise GenerativeError(tr("There is nothing to work out."))
        old = {bodies.load_meta(o, OUT_PROP).get("key"): row_number(o) for o in outcomes(study)}
        last = max(old.values(), default=0)
        self.tasks = []
        for wish in wishes:
            number = old.get(wish["key"])
            if number is None:
                last += 1
                number = last
            self.tasks.append(Task(wish, number))
        keep = kept(study)
        step = core.step_for(self.space.box, self.chosen)
        self.strengths = {m["key"]: _strength(study, m) for m in found}
        self.setups = {m["key"]: ENGINE["setup"](study, keep, m, step) for m in found}
        for setup in self.setups.values():
            setup.limits = self.space.drawn
        for setup in self.setups.values():
            refused = list(getattr(setup, "refused", None) or [])
            if refused:
                raise GenerativeError(tjoin(" ", refused))
        self.step = step
        self.kept_volume = sum(s.Volume for s in self.space.keep)
        self.places = {}  # how the free rooms open -> the space with them and what is made of it
        for making in (t.wish["making"] for t in self.tasks):
            key = _Rooms(making).key
            if key in self.places:
                continue
            space = spaces.get(key) or (Space(study, making) if key != _Rooms().key else self.space)
            self.places[key] = {
                "space": space,
                "meshes": {
                    "keep": [_tessellated(s, step) for s in space.keep],
                    "avoid": [_tessellated(s, step) for s in space.taken],
                    "start": _tessellated(space.start, step) if space.start is not None else None,
                },
                "whole_volume": max(space.shape.Volume, self.kept_volume),
                "texts": (space.shape.exportBrepToString(), [s.exportBrepToString() for s in space.keep]),
                "ground": None,  # (grid, design, keep) once made: the same for every outcome made this way ...
            }
        self._take_place(self.tasks[0])
        self.milled = {}  # and for milling, where the avoided bodies need a round cutter's room: making's key -> design
        self.now = None  # the task being worked on
        self._thread = None
        self._box = {}
        self._check = None
        self._ready = None  # (task, row, mesh, solid) waiting for a moment without an open undo step
        log("%s: %d outcomes to work out" % (self.label, len(self.tasks)))

    def _take_place(self, task):
        """The space as this outcome's way of making needs it: .space, .meshes, .whole_volume, .texts (one outcome at a time)."""
        self.place = self.places[_Rooms(task.wish["making"]).key]
        for name in ("space", "meshes", "whole_volume", "texts"):
            setattr(self, name, self.place[name])
        thin = strips(self.space, 0.1 * self.step)
        if thin:
            log("%s: the space has %d faces like strips, the first %s mm wide at %s" % (self.label, len(thin), core.fmt(thin[0][0], 2), thin[0][1]))

    # -- what the person does
    def cancel(self, task=None):
        for one in self.tasks if task is None else [task]:
            if one.state in (WAITING, WORKING) or one.later:  # (one with its solid in the design loses only its form)
                one.stopped = True
                if one.state == WAITING:
                    one.state, one.words = "cancelled", tr("Cancelled")

    share = property(lambda self: sum(t.share if t.later or t.state in (WAITING, WORKING) else 1.0 for t in self.tasks) / len(self.tasks))

    def only_forms(self):
        """Every outcome's solid is in the design, and only their editable forms are still being made."""
        return self.state == WORKING and any(t.later for t in self.tasks) and all(t.later or t.state not in (WAITING, WORKING) for t in self.tasks)

    def _alive(self):
        try:
            return self.doc_name in App.listDocuments() and bodies.alive(self.study) and self.study.Name == self.study_name
        except Exception:
            return False

    # -- the turns
    def poll(self):
        if self.state != WORKING:
            return self.state
        if not self._alive():
            for one in self.tasks:
                one.stopped = True
            if self._thread is not None and self._thread.is_alive():
                return self.state
            if self._check is not None:
                self._check.cancel()
            self.state = "cancelled"
            return self.state
        try:
            self._turn()
        except Exception as exc:
            if self.now is not None:
                self._lost(self.now, exc)
            else:
                warn("generative design: %s" % exc)
                self.state = "failed"
        return self.state

    def _lost(self, task, exc):
        """Something broke on the way: what was found before it is kept, else the outcome failed."""
        if task.later is not None:  # (its solid is in the design: only the form is lost)
            warn("generative design, outcome %d, its form: %s: %s" % (task.number, type(exc).__name__, exc))
            if self._check is not None:
                self._check.cancel()
            broke, task.later["broke"] = task.later.get("broke"), True
            if not broke:
                self._without_form(task, tr("The editable form could not be made ({name}). Make a solid body of it.", name=type(exc).__name__))
            else:
                task.later, task.state = None, DONE
                self._leave(task)
            return
        answers, check = self._box.get("answers"), self._check
        if (answers or task.tries) and not (task.settled or task.stopped):
            warn("generative design, outcome %d, a later try: %s: %s" % (task.number, type(exc).__name__, exc))
            try:
                if check is not None:
                    self._check = None
                    check.cancel()
                if answers:  # (the check with a finer mesh)
                    asked = core.asked_of(task.wish["goal"])
                    self._judge(task, shape_study_core.together(answers, *asked, str(exc) or type(exc).__name__), None)
                else:
                    task.notes.append(tr("Another try broke off: {error}", error=known_words(str(exc)) or type(exc).__name__))
                    self._settle(task)
                return
            except Exception as again:
                exc = again
        self._fail(task, exc)

    def wait(self, timeout=None, idle=None):
        end = None if timeout is None else time.time() + timeout
        while self.poll() == WORKING:
            if end is not None and time.time() > end:
                self.cancel()
                end = None
            if idle is not None:
                idle()
            if self._thread is not None:
                self._thread.join(0.05)
            else:
                time.sleep(0.01)
        return self.state

    def _turn(self):
        if self._ready is not None:
            if self._ready[0].stopped and not self._ready[0].later:  # (cancelled while it waited for the open command)
                task, self._ready = self._ready[0], None
                self._cancelled(task)
                return
            self._write()
            return
        task = self.now
        if task is None:
            task = next((t for t in self.tasks if t.state == WAITING), None) or next((t for t in self.tasks if t.later), None)
            if task is not None and task.later:  # (the forms come last: a form takes ten minutes and more, and every solid can be used meanwhile)
                self._form_of(task)
                return
            if task is None:
                self.state = DONE if any(t.state == DONE for t in self.tasks) else "cancelled" if all(t.state == "cancelled" for t in self.tasks) else DONE
                log("%s: %s in %.0f s" % (self.label, ", ".join(t.state for t in self.tasks), time.time() - self.started))
                return
            self.now, task.state, task.started = task, WORKING, time.time()
            self._take_place(task)
            self._start(task)
            return
        if self._thread is not None:
            if self._thread.is_alive():
                return
            self._thread = None
            error = self._box.pop("error", None)
            if isinstance(error, _voxel_error()) and not (task.stopped or task.settled) and (self._box.get("mass") or task.refused and not task.tries):
                if self._refused(task, error):  # (the shape was found, but no sound solid came of it)
                    return
                if not task.tries:
                    self._settle(task, self._unchecked(task))
                    return
            if isinstance(error, _voxel_error()) and not (task.tries or self._box.get("mass") or task.blind or task.stopped) and task.wish["goal"]["goal"] == core.LIGHT:
                # (the search guesses the strength on cubes, off by two at holes: only the real study may say no)
                task.blind = True
                log("%s: outcome %d, the estimate on cubes sees no part that is strong enough; it starts with half of the space and the study decides: %s" % (self.label, task.number, error))
                weight = (task.wish["material"]["density"] or 0.0) * 1e-9
                self._start(task, {"mass": 0.5 * (self.kept_volume + self.whole_volume) * weight, "shape": None})
                return
            if error is not None and task.tries and not (task.stopped or task.settled):
                # (nothing stronger or lighter can be made: the best of the tries before stays, with what the check found)
                known = isinstance(error, (_voxel_error(), GenerativeError))
                (log if known else warn)("%s: outcome %d, no other try: %s" % (self.label, task.number, error))  # no-tr
                lighter, why = any(t["good"] for t in task.tries), known_words(str(error))
                if known:
                    task.notes.append(tr("Another try with less weight was not possible: {error}", error=why) if lighter else tr("Another try was not possible: {error}", error=why))
                else:
                    task.notes.append(tr("Another try with less weight was not possible.") if lighter else tr("Another try was not possible."))
                self._settle(task)
                return
            if error is not None:
                raise error
            if task.stopped:
                self._cancelled(task)
                return
            if "measured" in self._box:
                if self._box.get("form"):  # (it is a little off the body that was checked: it gets a check of its own)
                    task.words = tr("Checking the form with a Static Stress study")
                    self._box["part"] = _from_text(self._box["form"]["shape"])
                    self._look(task, self._box["part"])
                else:
                    self._finish(task)
                return
            same = _repeats(task, self._box)
            if same is not None:  # (no try of its own: the study would say about the same again)
                same.setdefault("stuck", []).append(self._box["wanted"])
                again = _the_same(task, self._box)
                if again is not None and self._box["wanted"] < again["mass"]:
                    again["floor"] = True  # (this shape gets no lighter: no weight below it is asked for again)
                log("%s: outcome %d, shape %d: %s g were asked for and nothing new came out (%s g was checked)" % (
                    self.label, task.number, self._box["shape"], core.fmt(1e3 * self._box["wanted"], 4), core.fmt(1e3 * same["mass"], 4)))
                again = self._next(task)
                if again is None:
                    self._settle(task)
                else:
                    self._start(task, again)
                return
            task.words, task.share = tr("Checking it with a Static Stress study"), max(task.share, 0.7)
            if hasattr(self._box["made"], "read"):
                self._box["made"].read()
            self._look(task, self._box["made"].shape)
            return
        if self._check is not None:
            if task.stopped:
                self._check.cancel()
            state = self._check.poll()
            if state == "running":
                return
            check, self._check = self._check, None
            if task.stopped or state == "cancelled":
                self._cancelled(task)
                return
            found = (getattr(check, "result", None) or {}) if state == "done" else {}  # (as it is: it knows its elements' sizes, Answer)
            if "part" in self._box:
                form = self._box["form"]
                again, found, form["broke"] = self._enough(task, self._box["part"], form.setdefault("answers", []), found, check, "the form")  # no-tr
                if again:
                    return
                form["found"] = found
                if lost_faces(self._box["part"], self.setups[task.wish["material"]["key"]]):
                    self._box["form"], self._box["no_form"] = None, tr("The form lost part of a face that is held or loaded. Make a solid body of it.")
                self._finish(task)
                return
            answers = self._box.setdefault("answers", [])
            gone = lost_faces(self._box["made"].shape, self.setups[task.wish["material"]["key"]]) if found and not answers else []
            if gone:  # (no try that failed for its strength: no study of what was asked)
                found, check = {}, None
                item, share = gone[0][0], "%d" % round(100 * gone[0][1])
                self._judge(task, found, tr("Only {percent} % of the face that {item} is on is left in this part, so its strength is not known for what was asked.", percent=share, item=item)
                            if gone[0][2] == "face" else
                            tr("Only {percent} % of the edge that {item} is on is left in this part, so its strength is not known for what was asked.", percent=share, item=item))
                return
            again, found, _broke = self._enough(task, self._box["made"].shape, answers, found, check)
            if not again:
                self._judge(task, found, check)

    def _may_be_thin(self, task, result):
        """Nobody asked for thick ribs: a part of any shape with thinner ones than the search likes is a part like the others, and the note
        says it. (45.95 g held with 2.54 on three meshes and was thrown away for 48.73 g, 2026-12-24.) A print's and a cutter's limits stay limits."""
        return bool(getattr(result, "only_thin", False)) and task.wish["making"]["way"] == core.FREE and not self.chosen["thinnest"]

    def _stood_there(self, at, thick):
        """Whether the wall at a place is a kept body's own: the person drew it so thin."""
        import Part

        spot = Part.Vertex(*[float(v) for v in at])
        return any(k.distToShape(spot)[0] < 0.6 * thick for k in self.space.keep)

    def _rib(self, task):
        """([x, y, z], mm): the thinnest rib of the body that is checked, when its study has to show it well enough; else None."""
        best = getattr(self, "_best", None) or {}
        result, made = self._box.get("result") or best.get("density"), self._box.get("made") or best.get("made")
        facts = getattr(made, "facts", None) or {}
        rib, at = facts.get("thinnest"), facts.get("thinnest_at")
        if not rib or at is None or not self._may_be_thin(task, result) or self._stood_there(at, rib):
            return None
        return [float(v) for v in at], float(rib)

    def _look(self, task, shape, size=0.0, like=None, fine=()):
        """Begins a Static Stress check of `shape`."""
        setup = self.setups[task.wish["material"]["key"]]
        setup.asked = core.asked_of(task.wish["goal"])[0] or None  # (outcomes of one material share it; core._raised: a higher one later)
        self._check = ENGINE["check"](shape, setup, size, like=like, fine=fine, rib=self._rib(task))

    def _enough(self, task, shape, answers, found, check, what="it"):
        """After a check of `shape`: (True, None, "") when a finer one was begun, else (False, the answer of all of them, why the last one
        gave none or ""). answers: the ones before; a narrow pass is none until finer meshes say so too."""
        asked, failed = core.asked_of(task.wish["goal"]), None
        if found and (not answers or found.get("safety") is not None):
            answers.append(found)
            if shape_study_core.once_more(answers, *asked):
                task.words = {
                    ("it", 1): tr("Close to the limit: checking it once more with a finer mesh"),
                    ("it", 2): tr("Close to the limit: checking it a third time with a finer mesh"),
                    ("it", 3): tr("Close to the limit: checking it a last time with a finer mesh"),
                    ("the form", 1): tr("Close to the limit: checking the form once more with a finer mesh"),
                    ("the form", 2): tr("Close to the limit: checking the form a third time with a finer mesh"),
                    ("the form", 3): tr("Close to the limit: checking the form a last time with a finer mesh"),
                }[what, min(len(answers), 3)]
                size = shape_study_core.FINER * (found.get("element") or found.get("usual") or self.step)
                self._look(task, shape, size, found)
                return True, None, ""
            rib = self._rib(task)
            if rib is not None and core.rough_rib(answers, asked[0]) and len(answers) < shape_study_core.MESHES and shape_study_core.verdict(found, *asked)[0] == shape_study_core.GOOD:
                task.words = tr("Its ribs are thin: checking it with a finer mesh") if what == "it" else tr("Its ribs are thin: checking the form with a finer mesh")
                size = 0.75 * rib[1] * 0.6 ** (len(answers) - 1)  # (a mesh comes out about 1.4 times as coarse as it was asked for)
                self._look(task, shape, found.get("element") or 0.0, found, [(rib[0], size)])
                return True, None, ""
        else:
            failed = getattr(check, "message", "") or ""
        if len(answers) > 1 or answers and failed is not None:
            log("%s: outcome %d, %s checked with finer meshes: safety factors %s%s" % (
                self.label, task.number, what, ", ".join(core.fmt(a["safety"], 3) for a in answers), "" if failed is None else ", then no answer: %s" % failed))
            found = shape_study_core.together(answers, *asked, failed)
        coarse = core.rough_rib(answers, asked[0]) if failed is None else ""
        if coarse:
            found = dict(found, coarse=coarse)
        return False, found, failed or ""

    def _start(self, task, new=None):
        """The long work of one try in a thread of its own. new: None = the first; else core.next_try's row."""
        base = new.get("base") if new else None  # {"shape", "density"}
        had = task.tries + task.refused
        base = base or next((t for t in had if new and t["shape"] == new["shape"]), None)
        self._box = {"base": base, "wanted": new and new["mass"], "shape": base["shape"] if base else 1 + len({t["shape"] for t in had})}
        setup = self.setups[task.wish["material"]["key"]]
        self._thread = threading.Thread(target=self._work, args=(task, new and new["mass"], setup, self._box), daemon=True)
        self._thread.start()

    def _work(self, task, mass, setup, box):
        try:
            import numpy as np

            from . import voxel_core

            if self.place["ground"] is None:
                task.words = tr("Filling the space with cubes")
                self.place["ground"] = self._cubes()
            grid, design, keep = self.place["ground"]
            rule = self._rule(task.wish["making"])
            if task.wish["making"]["way"] == core.MILL:
                key = (tuple(rule.ways), rule.tool)
                if key not in self.milled:
                    room = rule.free(grid)
                    self.milled[key] = design if room is None else design & ~(room > 0)
                design = self.milled[key]
            elif task.wish["making"]["way"] == core.CUT:
                design = core.through(design, keep, "xyz".index(task.wish["making"]["along"]))
            material = task.wish["material"]
            problem_ = voxel_core.Problem(
                grid,
                design,
                keep,
                e=material["youngs_mpa"],
                nu=material["poisson"] or 0.3,
                density=(material["density"] or 1000.0) * 1e-12,
                yield_=self.strengths[material["key"]],
            )
            # (on the kept bodies alone: a face held can lie inside the space, with room for material on both sides)
            problem_.cases = ENGINE["cases"](setup, grid, keep)
            if self.space.start is None:  # (all that is no space is a place that stays free; round a starting shape it is just air)
                problem_.clear = ~(self.place["ground"][1] | keep)
            off = (self.kept_volume - float(keep.sum()) * grid.cell_volume) * problem_.density
            options = _options(voxel_core, task.wish, self.chosen, self.space.planes, off, mass and min(mass, 0.9999e3 * (problem_.mass + off)))
            number = len(task.tries) + len(task.refused) + 1
            # (up to three tries: the bar never runs back)
            first = 0.0 if number == 1 else task.share

            def progress(share, words="", density=None, *_more):
                if share is not None:  # (None: the share the bar has)
                    part = 0.02 + 0.58 * float(share)
                    task.share = part if number == 1 else first + (0.95 - first) * 0.6 * float(share)
                task.words = core.short_words(words) or tr("Finding the shape")
                if number > 1:
                    from . import simulation_core

                    task.words = tr("Try {number}: {doing}", number="%d" % (number,), doing=simulation_core.after_colon(task.words))
                if density is not None:
                    task.view = (grid, density)
                return not task.stopped

            if box["base"] is not None:  # (the same shape, its ribs evenly thicker or thinner: only another body)
                result = box["base"]["density"]
            else:
                log("%s: outcome %d, a search for %s" % (self.label, task.number, "%s g" % core.fmt(1e3 * mass, 4) if mass else "the objective"))
                result = ENGINE["optimize"](problem_, options, progress)
                result = self._strong_enough(task, mass, problem_, result, design, off, progress)
            if task.stopped:
                return
            task.words = tr("Making a smooth body")
            # (the kept bodies exactly, not as cubes, and what grew between them)
            volume = self.kept_volume + float(np.asarray(result.density)[design].sum()) * grid.cell_volume
            if mass and box["base"] is not None:
                volume = mass / (problem_.density * 1e3)
            box["result"], box["mass"], box["whole"] = result, volume * problem_.density * 1e3, self.whole_volume * problem_.density * 1e3
            box["searched"] = (box["base"] or {}).get("searched") or box["mass"]  # (what the search itself gave)
            box["made"] = ENGINE["solid"](
                grid, result.density, self.texts[0], self.texts[1], volume, problem_.solid, progress, *([rule] if rule else [])
            )
        except BaseException as exc:
            if type(exc).__name__ != "Stopped":
                box["error"] = exc
            else:
                task.stopped = True

    def _strong_enough(self, task, mass, problem_, result, design, off, progress):
        """The stiffest part without a target mass starts at 30 % of the space. Where the search's own estimate says that this cannot
        hold the safety factor, the search is made once more with what should. (The real study judges the body all the same.)"""
        goal, strength, high = task.wish["goal"], problem_.yield_, getattr(result, "highest", None)
        if goal["goal"] != core.STIFF or goal.get("mass") or mass or task.tries or task.stopped:
            return result
        weight = problem_.density * 1e3

        def mass_of(one):
            return (self.kept_volume + float(one.density[design].sum()) * problem_.grid.cell_volume) * weight

        task.start = mass_of(result)
        if not (strength and high):
            return result
        row = {"mass": task.start, "found": strength / high, "moved": None, "shape": 1}
        new = core.mass_for(goal, [row], self.kept_volume * weight, WHOLE * self.whole_volume * weight)
        if new is None:
            return result
        log("%s: outcome %d, %s g is estimated to give a safety factor of %s where %s is asked: searching for %s g" % (
            self.label, task.number, core.fmt(1e3 * task.start, 4), core.fmt(strength / high, 3), core.fmt(goal["safety"], 3), core.fmt(1e3 * new, 4)))
        from . import voxel_core

        options = _options(voxel_core, task.wish, self.chosen, self.space.planes, off, min(new, 0.9999e3 * (problem_.mass + off)))
        return ENGINE["optimize"](problem_, options, progress)

    def _rule(self, making):
        """What has to hold for the final surface too: a round cutter's reach, one outline all through, bare kept bodies."""
        if making["way"] == core.CUT:
            from .generative_mill import Outline

            return Outline(making["along"], [mesh for i, mesh in enumerate(self.meshes["avoid"]) if i not in self.space.beside])
        from .generative_mill import Rule

        if making["way"] != core.MILL:
            return Rule([], 0.0)  # (no skin on the kept bodies' own faces: generative_mill.bare)
        # (the kept bodies' holes are drilled: they stay as they are. A room that opens towards the tool is cut as it is: made as much
        # wider as a corner needs, it took the ribs' edge away beside the face and left a groove all round it, 2026-12-24)
        rule, first = Rule(making["ways"], making["tool"], making.get("depth")), len(self.space.holes)
        open_ = [any(out[axis] * sign > 0.999 for axis, sign in rule.ways) for out in self.space.outs]
        return Rule(making["ways"], making["tool"], making.get("depth"), [
            mesh for i, mesh in enumerate(self.meshes["avoid"][first:]) if i >= len(open_) or not open_[i]])

    def _cubes(self):
        """(grid, design, keep) of the space."""
        import numpy as np

        from . import voxel_core, voxelize_core

        box, h = self.space.box, self.step
        count = [max(int(math.ceil((box[i + 3] - box[i]) / h - 1e-6)), 1) for i in range(3)]
        for i in range(3):  # (a symmetry plane lies between two cubes)
            if self.space.planes[i] is not None and count[i] % 2:
                count[i] += 1
        origin = [0.5 * (box[i] + box[i + 3]) - 0.5 * count[i] * h for i in range(3)]
        grid = voxel_core.Grid(origin, h, count)
        design = np.ones(grid.shape, bool)
        if self.meshes["start"] is not None:
            design &= voxelize_core.fill(grid, *self.meshes["start"]) >= 0.5
        for i, (points, triangles) in enumerate(self.meshes["avoid"]):
            cells, thin = _cells(voxelize_core.fill(grid, points, triangles))
            design &= ~cells
            if thin and i in self.space.avoided:
                self.space.notes.append(tr("{body} is thinner than the grid's cubes ({size} mm): a gap of a cube's width stays free there.", body=self.space.avoided[i], size=core.fmt(h, 2)))
        if self.space.layer is not None:  # (the grid's outermost cubes stand out of the space by up to a half: a layer of them lay on a tall kept body)
            axis, low, high = self.space.layer
            at = (grid.origin[axis] + h * (np.arange(grid.shape[axis]) + 0.5)).reshape([-1 if a == axis else 1 for a in range(3)])
            design &= (at > low) & (at < high)
        for _number, _label, shape in self.space.wide:
            from scipy import ndimage

            # (from a cube's middle to the body: its own half and that of the first cube the body touches come off, and it may get a little thicker)
            touched = voxelize_core.fill(grid, *_tessellated(shape, h)) > 1e-6
            if touched.any():
                design &= h * ndimage.distance_transform_edt(~touched) > self.chosen["clearance"] + ROUGHLY * h
        keep = np.zeros(grid.shape, bool)
        for (points, triangles), label in zip(self.meshes["keep"], self.space.kept_names):
            cells, thin = _cells(voxelize_core.fill(grid, points, triangles))
            if not cells.any():
                raise GenerativeError(tr("{body} is smaller than the grid's cubes ({size} mm): choose a finer detail.", body=label, size=core.fmt(h, 2)))
            if thin:
                self.space.notes.append(
                    tr("{body} is thinner than the grid's cubes ({size} mm): the search took it for thicker than it is. The Static Stress check has it as it is; a finer Detail finds a better part.", body=label, size=core.fmt(h, 2)))
            keep |= cells
        return grid, design & ~keep, keep

    def _refused(self, task, why, made=None):
        """The body of this turn is a try that failed: it is not sound, or (made: it is there) no study could be made of it. True when
        another one is being made."""
        box, weight = self._box, (task.wish["material"]["density"] or 0.0) * 1e-9
        mass = box.get("mass") or box["wanted"]
        task.refused.append({"shape": box["shape"], "mass": mass, "searched": box.get("searched") or mass, "density": box.get("result"),
                             "made": made, "why": str(why)})  # fmt: skip
        again = core.after_refusal(task.wish["goal"], task.tries, task.refused, self.kept_volume * weight, WHOLE * self.whole_volume * weight)
        log("%s: outcome %d, %s g of shape %d is left out: %s Next: %s" % (
            self.label, task.number, core.fmt(1e3 * mass, 4), box["shape"], why,
            "%s g, %s" % (core.fmt(1e3 * again["mass"], 4), "the same shape" if again["shape"] else "another shape") if again else "none"))
        if again is None:
            return False
        task.words = tr("That body did not come out well, trying another one")
        self._start(task, again)
        return True

    def _unchecked(self, task):
        """What is left when no body got through a study: the last sound one, not checked. VoxelError where none is sound."""
        row = next((r for r in reversed(task.refused) if r["made"] is not None), None)
        if row is None:
            raise _voxel_error()(task.refused[-1]["why"])
        return {"good": False, "result": {}, "made": row["made"], "density": row["density"], "why": row["why"]}

    def _next(self, task):
        """core.next_try's row for the tries so far, or None."""
        weight = (task.wish["material"]["density"] or 0.0) * 1e-9
        again = core.next_try(task.wish["goal"], task.tries, self.kept_volume * weight, WHOLE * self.whole_volume * weight, task.refused, not self.chosen["thinnest"])
        if again is not None:
            log("%s: outcome %d, next: %s g, %s" % (
                self.label, task.number, core.fmt(1e3 * again["mass"], 4), "the same shape" if again["shape"] else "another shape"))
        return again

    def _no_lighter(self, task, best, form=None):
        """[] or [why the lightest part got no lighter]."""
        weight = (task.wish["material"]["density"] or 0.0) * 1e-9
        words = core.no_lighter(task.wish["goal"], task.tries, best, task.refused, self.kept_volume * weight, None, not self.chosen["thinnest"], form)
        body = core.decided(task.tries) if task.wish["goal"]["goal"] == core.LIGHT and best["good"] else ""
        if body:
            more = tr("Its strength hardly changes with its weight: {body}, a body you keep, decides it. Thicker there helps.", body=body)
            words = tjoin(" ", [words, more]) if words else more
        return [words] if words else []

    def _no_stronger(self, task):
        weight = (task.wish["material"]["density"] or 0.0) * 1e-9
        return core.no_stronger(task.wish["goal"], task.tries, task.refused, WHOLE * self.whole_volume * weight)

    def _judge(self, task, found, check):
        """The real study's answer: another try, or the outcome."""
        box, goal = self._box, task.wish["goal"]
        if found:
            row = {"shape": box["shape"], "wanted": box["wanted"], "found": found.get("safety"), "moved": found.get("movement"), "mass": found.get("mass")}
            row["good"] = core.good(goal, found)
            row["doubt"] = shape_study_core.only_by_a_bound(found, *core.asked_of(goal))  # (a crease nobody can judge: it is not said that it failed)
            row["reason"] = core.unsure(found, goal)
            row["unsure"] = found.get("safety") is not None and shape_study_core.verdict(found, *core.asked_of(goal))[0] == shape_study_core.UNKNOWN  # (no pass, though its number is no fail)
            row["met"] = getattr(box["result"], "met", None) is not False or self._may_be_thin(task, box["result"])  # (the way of making, on its cubes)
            row["missed"] = "" if row["met"] else core.first_part(str((list(getattr(box["result"], "notes", None) or []) or [""])[0]))
            row.update(found=found.get("safety"), result=found, made=box["made"], density=box["result"], searched=box.get("searched"))
            row["decides"] = self._decides(found)
            row["apart"] = _apart(found, box["result"])
            facts, missed = getattr(box["made"], "facts", None) or {}, _missed(box["made"])
            if missed and row["mass"] and missed > facts["volume"]:  # (it gets no heavier; a little heavier than asked says nothing yet)
                row["stuck"] = [row["mass"] * missed / facts["volume"]]
            elif row["mass"] and (facts.get("shift") or 0.0) > self.step:  # (moved out by more than a cube already)
                row["stuck"] = [1.05 * row["mass"]]
            high = getattr(box["result"], "highest", None)
            log("%s: outcome %d, body %d of shape %d: safety factor %s (estimate %s), movement %s mm (estimate %s), %s g" % (
                self.label, task.number, len(task.tries) + 1, box["shape"], core.fmt(found.get("safety"), 3),
                core.fmt(self.strengths[task.wish["material"]["key"]] / high if high and self.strengths[task.wish["material"]["key"]] else None, 3),
                core.fmt(found.get("movement"), 4), core.fmt(getattr(box["result"], "movement", None), 4), core.fmt(1e3 * (found.get("mass") or 0.0), 4)))
            shape = box["result"]  # (of the search this body's shape came from: 0.8 and more is usual on simple parts)
            log("%s: outcome %d, its search: efficiency %s, too thin %s, met %s%s" % (
                self.label, task.number, core.fmt(getattr(shape, "efficiency", None), 3), core.fmt(getattr(shape, "thin", None), 3),
                getattr(shape, "met", None), "".join(": " + str(n) for n in getattr(shape, "notes", None) or ())))
            log("%s: outcome %d, its highest stress, %s MPa, is at %s%s" % (
                self.label, task.number, core.fmt(found.get("stress"), 4), ", ".join(core.fmt(c, 3) for c in found.get("at") or ()), self._beside(found.get("at"))))
            flaw = (getattr(box["made"], "facts", None) or {}).get("needles")
            if flaw:  # (the study may find more stress there than there is)
                log("%s: outcome %d, the solid of this body has %s" % (self.label, task.number, flaw))
            row["answers"] = [shape_study_core.kept(a) for a in box.get("answers") or [found]]
            task.tries.append(row)
            again = self._next(task) if found.get("safety") is not None else None  # (no strength to compare with: no weight changes that)
            if again is not None:
                safety = shape_study_core.shown(found.get("safety"), core.asked_of(goal)[0])
                task.words = (tr("It holds, trying a lighter one: a safety factor of {safety} was found", safety=safety) if row["good"] else
                              tr("Trying again: the check found a safety factor of {safety}", safety=safety))
                self._start(task, again)
                return
            best = None
        else:
            why = check if isinstance(check, str) else getattr(check, "message", "") or tr("the study did not solve")
            often = not task.tries and any(r["made"] is not None for r in task.refused)  # (two in a row: it is not the body)
            if often:
                task.refused.append({"shape": box["shape"], "mass": box["mass"], "density": box["result"], "made": box["made"], "why": str(why)})
            elif self._refused(task, why, box["made"]):
                return
            best = None if task.tries else self._unchecked(task)
        self._settle(task, best)

    def _settle(self, task, best=None):
        """The tries are over: the lightest one that passed the real study, or the strongest when none did."""
        if best is None:
            fine = [t for t in task.tries if t["good"]]
            fine = [t for t in fine if t["met"]] or fine
            best = min(fine, key=lambda t: t["mass"] or 0.0) if fine else max(task.tries, key=lambda t: t["found"] or 0.0)
        self._best, task.settled = best, True
        task.words, task.share = tr("Measuring how well it can be made"), max(task.share, 0.96)
        self._box = {}
        self._thread = threading.Thread(target=self._measure, args=(task, best, self._box), daemon=True)
        self._thread.start()

    def _measure(self, task, best, box):
        try:
            made = best["made"]
            making = task.wish["making"]
            given = self.meshes["keep"] + self.meshes["avoid"][: len(self.space.holes)]  # (their holes are drilled)
            box["make"] = core.makeability(made.points, made.triangles, making, given)
            if making["way"] != core.FREE:  # (the solid's flat pieces are a little off the fine mesh: the worse one counts)
                solid = core.makeability(*_tessellated(made.shape, self.step), making, given)
                log("%s: outcome %d, out of reach or hanging: mesh %s %%, solid %s %%, the kept bodies' own %s %%" % (
                    (self.label, task.number) + tuple(core.fmt(100 * v, 3) for v in (box["make"]["share"], solid["share"], solid["kept"]))))
                box["make"] = max(box["make"], solid, key=lambda m: m["share"])
            box["text"] = core.pack(made.points, made.triangles)
            box["volume"] = core.volume(made.points, made.triangles)
            box["near"] = self._too_near(made.shape)
            box["shut"] = core.shut_holes(made.points, made.triangles, self.meshes["keep"], self._bores())
            # (a doubt about the solid is often one about its flat pieces: the form has none)
            thin = not best["good"] and (best.get("result") or {}).get("coarse")  # (a form's ribs are as thin as the solid's)
            box["no_form"] = COMING if best["good"] or best.get("unsure") and not thin else NO_RIBS if thin else (
                tr("A form is made only of a part that keeps the limits. Make a solid body of it."))
        except BaseException as exc:
            box["error"] = exc
        box["measured"] = True

    def _form_of(self, task):
        """Goes on with an outcome whose solid is in the design: its editable form."""
        self.now, task.state, task.later["began"] = task, WORKING, time.time()
        self._take_place(task)
        self._best, self._box = task.later["best"], dict(task.later["box"])
        if task.stopped:
            self._without_form(task, NOT_MADE)
            return
        task.words, task.share = tr("Making the editable form"), 0.97
        self._thread = threading.Thread(target=self._form, args=(task, self._best, self._box), daemon=True)
        self._thread.start()

    def _form(self, task, best, box):
        try:
            box["form"], box["no_form"] = self._laid(task, best)
            if box["form"]:
                laid, making = _from_text(box["form"]["shape"]), task.wish["making"]
                box["form"]["near"] = self._too_near(laid)
                if making["way"] != core.FREE:
                    given = self.meshes["keep"] + self.meshes["avoid"][: len(self.space.holes)]
                    box["form"]["make"] = core.makeability(*_tessellated(laid, self.step), making, given)
        except BaseException as exc:
            box["error"] = exc

    def _without_form(self, task, why):
        """Ends the form's step before its time: the outcome keeps all that was found of its solid. A form that was made stays, not checked."""
        form = self._box.get("form")
        if form and task.stopped:
            answers = form.get("answers") or []
            form["broke"] = core.CANCELLED
            form["found"] = shape_study_core.together(answers, *core.asked_of(task.wish["goal"]), form["broke"]) if answers else {}
        else:
            self._box["form"], self._box["no_form"] = None, why
        self._finish(task)

    def _bores(self):
        """core.shut_holes' bores, each with the name of the kept body it is in."""
        import Part

        def body_at(middle, radius, mouths):
            spot = Part.Vertex(*(middle if not mouths else mouths[0][0]))
            return min(zip(self.space.keep, self.space.kept_names), key=lambda k: k[0].distToShape(spot)[0])[1]

        return [(body_at(*bore), bore[1], bore[2]) for bore in self.space.bores]

    def _too_near(self, shape):
        """Where only the cubes kept the clearance: why the finished part is no pass, "" when it stays as far away as was asked."""
        out, asked = [], self.chosen["clearance"]
        for _number, label, body in self.space.wide:
            own = min(k.distToShape(body)[0] for k in self.space.keep)  # (a kept body stands where it was drawn)
            far = min([f.distToShape(body)[0] for f in shape.Faces], default=0.0)
            if far < min(asked, own) - 0.01 * asked:
                out.append(tr("It comes within {distance} mm of {body}, and {asked} mm were to stay free.", distance=core.fmt(far, 3), body=label, asked=core.fmt(asked, 3)))
        return tjoin(" ", out)

    def _laid(self, task, best):
        """(the outcome as an editable form, generative_form.cage_of's row, or None; why there is none)."""
        try:
            return ENGINE["form"](best["made"], self.texts[0], self.texts[1], self.step, lambda *_a: not task.stopped), ""
        except Exception as exc:
            if not isinstance(exc, ValueError):
                warn("%s: outcome %d, no form: %s: %s" % (self.label, task.number, type(exc).__name__, exc))
            log("%s: outcome %d, no form: %s" % (self.label, task.number, exc))
            return None, tr("No editable form came out of this part: it has thin or crowded places. Make a solid body of it.")

    def _finish(self, task):
        from . import voxel_body_core

        best, box, wish = self._best, self._box, task.wish
        found, material = best["result"], wish["material"]
        judged = shape_study_core.verdict(found, *core.asked_of(wish["goal"]))[0] if found and found.get("safety") is not None else shape_study_core.UNKNOWN
        # (what is too weak is that, however its check ended: "Not checked" stood over "Weaker than you asked for", 2026-12-24)
        state = core.BELOW if judged == shape_study_core.WEAK else core.UNCHECKED if judged == shape_study_core.UNKNOWN or (
            found.get("once") is not None or found.get("rising")) else (core.MEETS if best["good"] else core.BELOW)
        unmade = ""  # why it is not to be recommended though it holds
        if box["make"]["level"] == 2:
            unmade = core.not_made_words(wish["making"], box["make"])
        elif box.get("near"):
            unmade = box["near"]
        elif not best.get("met", True):
            missed = list(getattr(best["density"], "notes", None) or [])[:1]  # (what was missed comes first)
            unmade = tjoin(" ", [tr("Strong enough, but the search could not keep everything that was asked, so it is not recommended.")] + [str(n) for n in missed])
        if state == core.MEETS and unmade:
            state = core.UNMADE
        notes = task.notes + ([best["apart"]] if best.get("apart") else []) + list(getattr(best["density"], "notes", None) or []) + list(found.get("notes") or []) + self.space.notes
        grown = [str(n) for n in (getattr(best["made"], "facts", None) or {}).get("notes") or []]  # (an opening that grew shut, ...)
        grown = [n for n in grown if not n.startswith(voxel_body_core.OFF)] + _off(best)
        held = None  # the form, where it holds and the solid does not
        if box.get("form") and state != core.MEETS:
            had = box["form"].get("found") or {}
            part = dict(box["form"], safety=had.get("safety"), movement=had.get("movement"), mass=had.get("mass"), coarse=had.get("coarse") or "")
            held = part if (core.taken({"state": state, "met": best.get("met", True), "make": box["make"], "goal": wish["goal"], "form": part, "title": ""}) or {}).get("take") == core.FORM else None
        weights = _weights(task, state, best)
        grew = [] if weights and wish["goal"]["goal"] == core.STIFF else _thickened(best)
        hollow = shape_study_core.hollow(int((getattr(best["made"], "facts", None) or {}).get("hollows") or 0))
        notes = ([self.space.sheet] if self.space.sheet else []) + weights + self._no_lighter(task, best, held) + _left_out(task) + grew + ([hollow] if hollow else []) + grown + notes
        if box.get("shut"):
            notes = [tr(SHUT, bodies=_listed(box["shut"]))] + notes  # no-tr
        why = ""
        if state == core.UNCHECKED:
            why = shape_study_core.verdict(found, *core.asked_of(wish["goal"]))[1] if found else tr("The Static Stress check could not be done: {error}", error=best.get("why", ""))
        elif state == core.BELOW:
            why = tjoin(" ", [x for x in (core.below(wish["goal"], found), self._no_stronger(task), self._heavier(task), self._weakest(found)) if x])
        elif state == core.UNMADE:
            why = unmade
        row = {
            "met": best.get("met", True) and not box.get("near"),
            "unmade": unmade,
            "answers": best.get("answers") or [],  # (of each mesh it was checked on: other limits judge it by them, core.judged)
            "broke": found.get("once") or "",
            "coarse": found.get("coarse") or "",
            "key": wish["key"],
            "number": task.number,
            "making": wish["making"],
            "goal": wish["goal"],
            "material": material["name"],
            "material_from": material["key"],
            "material_key": _material_key(material),
            "library": material.get("library") or "",
            "signature": self.signature,
            "state": state,
            "why": why,
            "volume": found.get("volume") or box["volume"],
            "mass": found.get("mass") or box["volume"] * (material["density"] or 0.0) * 1e-9,
            "safety": found.get("safety"),
            "movement": found.get("movement"),
            "stress": found.get("stress"),
            "at": found.get("at"),
            "cases": found.get("cases") or [],
            "make": box["make"],
            "notes": list(dict.fromkeys(str(n) for n in notes)),
            "tries": len(task.tries),
            "triangles": len(best["made"].triangles),
            "seconds": task.later["seconds"] if task.later else round(time.time() - task.started, 1),
            "form_seconds": round(time.time() - task.later["began"], 1) if task.later and not task.stopped else None,
            "cube": self.step,
        }
        form = box.get("form")
        row["no_form"] = box.get("no_form", "")
        if form:
            had = form.get("found") or {}
            row["form"] = {"safety": had.get("safety"), "movement": had.get("movement"), "mass": had.get("mass"), "make": form.get("make"), "broke": form.get("broke", ""), "coarse": had.get("coarse") or "", "near": form.get("near") or "",
                           "answers": [shape_study_core.kept(a) for a in form.get("answers") or []]}
        self._ready = (task, row, box["text"], best["made"].shape, form["cage"] if form else "")
        self._write()

    def _beside(self, at):
        """" (0.05 mm from Left)": how far a place is from the nearest kept body's surface, for the log."""
        import Part

        if not at:
            return ""
        place = Part.Vertex(App.Vector(*at))
        far, label = min((min(f.distToShape(place)[0] for f in shape.Faces), label) for label, shape in zip(self.space.kept_names, self.space.keep))
        return " (%s mm from the surface of %s)" % (core.fmt(far, 2), label)  # no-tr

    def _heavier(self, task):
        """What target mass may hold, when the one asked for did not."""
        goal, weight = task.wish["goal"], (task.wish["material"]["density"] or 0.0) * 1e-9
        if goal["goal"] != core.STIFF or not goal.get("mass"):
            return ""
        mass = core.mass_for(goal, task.tries, self.kept_volume * weight, WHOLE * self.whole_volume * weight)
        return tr("Too weak at this target mass: try about {mass} g, or leave the target mass open.", mass=core.fmt(1e3 * mass, 2)) if mass else ""

    def _weakest(self, found):
        """Where the stress is highest, when that is at a body the search may not change."""
        label = self._decides(found)
        return tr("The highest stress is at {body}, a body you keep: made thicker or bigger it carries more.", body=label) if label else ""

    def _decides(self, found):
        """The kept body at which the stress is highest, "" when it is not at one."""
        import Part

        at = found.get("at")
        if not at or found.get("safety") is None:
            return ""
        place = Part.Vertex(App.Vector(*at))
        for label, shape in zip(self.space.kept_names, self.space.keep):
            if shape.isInside(place.Point, 1e-3, True) or shape.distToShape(place)[0] < 0.02 * self.step:
                return label
        return ""

    def _write(self):
        """The outcome into the design, once no command's undo step is open (it would be taken back with it)."""
        task, row, text, shape, cage = self._ready
        if App.getActiveTransaction() or getattr(self.doc, "HasPendingTransaction", False):
            task.words = tr("Finished: waiting for the open command to close")
            return
        self._ready = None
        obj = next((o for o in outcomes(self.study) if bodies.load_meta(o, OUT_PROP).get("key") == row["key"]), None)
        if obj is None and task.later:  # (deleted while its form was made: it stays deleted)
            task.later, task.state, task.words = None, DONE, tr("Deleted")
            self._leave(task)
            return
        if obj is None:
            obj = self.doc.addObject("App::FeaturePython", OUTCOME)
            OutcomeProxy(obj)
            bodies.mark(obj, OUTCOME)
            bodies.hide_from_timeline(obj)
            setattr(obj, STUDY_LINK, self.study)
            obj.Label = _label(self.doc, obj, "Outcome %d" % row["number"])
        setattr(obj, MESH_PROP, text or "")
        if shape is not None:
            setattr(obj, SOLID_PROP, shape)
        setattr(obj, CAGE_PROP, cage or "")
        setattr(obj, SPACE_PROP, _from_text(self.texts[0]) if cage else _nothing())
        setattr(obj, KEPT_PROP, _together(self.texts[1]) if cage else _nothing())
        bodies.save_meta(obj, OUT_PROP, row)
        _sim()._clean(obj)
        task.outcome, task.state = obj, DONE
        coming = row["no_form"] == COMING
        task.share = 0.9 if coming else 1.0
        task.later = {"best": self._best, "box": self._box, "seconds": row["seconds"]} if coming else None
        task.words = tjoin(". ", [x for x in (core.state_text(row), tr("The editable form comes later") if coming else core.form_head(row)) if x])
        self._leave(task)

    def _leave(self, task):
        task.seconds = time.time() - task.started
        task.view = None
        if not task.later:
            task.tries = []
        self.now, self._thread, self._check, self._box, self._best = None, None, None, {}, None

    def _cancelled(self, task):
        if task.later:
            self._without_form(task, NOT_MADE)
            return
        task.state, task.words = "cancelled", tr("Cancelled")
        self._leave(task)

    def _fail(self, task, exc):
        """An outcome that could not be worked out: the reason stays in the list; an older outcome stays as it was."""
        words = known_words(str(exc)) or type(exc).__name__
        if not isinstance(exc, ValueError):  # (VoxelError, GenerativeError: sentences for the person)
            warn("generative design, outcome %d: %s: %s" % (task.number, type(exc).__name__, exc))
            words = tr("It could not be worked out ({error}).", error=words)
        if self._check is not None:
            try:
                self._check.cancel()
            except Exception:
                pass
        task.state, task.words = "failed", words
        self._leave(task)


ROUGHLY = 1.5  # cubes


def _cells(share):
    """(cubes that count as this body, whether it is too thin for them). share: how full each cube is. A wall thinner than a cube
    fills none by half: then every cube it runs through counts, so that it is not there for nothing."""
    cells, whole = share >= 0.5, float(share.sum())
    if not whole > 0 or float(share[cells].sum()) >= 0.6 * whole:
        return cells, False
    return share > 0.02, True


def _label(doc, obj, text):
    used = {o.Label for o in doc.Objects if o is not obj}
    out, n = text, 1
    while out in used:
        n += 1
        out = "%s (%d)" % (text, n)
    return out


def _apart(found, result):
    """A sentence when the real study and the optimizer's estimate are far apart in how far the part moves (a rib nearly cut
    through?), or "". (The highest stress alone sits in one corner and is the real study's to say: the next try answers it.)"""
    from . import shape_study_core

    return shape_study_core.disagree({"movement": found.get("movement")}, {"movement": getattr(result, "movement", None)})


def _missed(made):
    """The volume (mm3) that was asked for when the body missed it by more than 1 %, else None. (The mesher moves the surface out by
    1.5 cubes at most, and a window closes at once or not at all: then another body than the one asked for comes out.)"""
    facts = getattr(made, "facts", None) or {}
    volume, asked = facts.get("volume"), facts.get("asked")
    return asked if volume and asked and abs(volume / asked - 1.0) > 0.01 else None


def _off(best):
    """[] or a sentence: how far the body's weight is from the one it was made for, when that matters."""
    from .voxel_body_core import MATTERS

    facts = getattr(best["made"], "facts", None) or {}
    volume, asked, now = facts.get("volume"), facts.get("asked"), best.get("mass")
    if not (volume and asked and now) or abs(volume / asked - 1.0) <= MATTERS:
        return []
    return [tr("It was to weigh {asked} g and came out with {mass} g: this shape gets no closer to it.", asked=core.fmt(1e3 * now * asked / volume, 3), mass=core.fmt(1e3 * now, 3))]


def _the_same(task, box):
    """The try of the same shape whose body came out once more (as heavy to half a percent, what the mesher misses a volume by), or None."""
    volume = (getattr(box.get("made"), "facts", None) or {}).get("volume")
    for one in task.tries if volume and box.get("base") is not None else ():
        before = (getattr(one["made"], "facts", None) or {}).get("volume") if one["shape"] == box["shape"] and one["mass"] else None
        if before and abs(volume / before - 1.0) < 0.005:
            return one
    return None


def _repeats(task, box):
    """The try a body made thicker or thinner says nothing new after, else None: what came out is that body once more, or no lighter than
    the lightest that holds. What came out decides, not what was asked for. (A sound body of 45.39 g was thrown away because 44.89 g had
    been asked for, and the search ended at 46.2 g, 2026-12-24.)"""
    mine = [t for t in task.tries if t["shape"] == box["shape"] and t["mass"]]
    if box.get("base") is None or not mine:
        return None
    volume = (getattr(box["made"], "facts", None) or {}).get("volume")
    held = [(getattr(t["made"], "facts", None) or {}).get("volume") for t in task.tries if t["good"]]
    if _the_same(task, box) or volume and held and all(held) and volume > 0.995 * min(held):
        return min(mine, key=lambda t: abs(t["mass"] - box["wanted"]))
    return None


def _weights(task, state, best):
    """[] or a sentence: a light part is the lightest of the weights tried, and no lighter than that is claimed."""
    if task.wish["goal"]["goal"] == core.STIFF and not task.wish["goal"].get("mass"):
        first, now = task.start, best.get("mass")
        if first and now and now > 1.02 * first:
            before, after = core.fmt(1e3 * first, 3), core.fmt(1e3 * now, 3)
            return [tjoin(" ", [
                tr("No target mass was given."),
                tr("With 30 % of the space, {before} g, it was too weak, so it was made heavier until it held: it has {after} g.", before=before, after=after) if best.get("good") else
                tr("With 30 % of the space, {before} g, it was too weak, so it was made heavier: it has {after} g.", before=before, after=after)])]
        return []
    if task.wish["goal"]["goal"] != core.LIGHT or state not in (core.MEETS, core.UNMADE):
        return []
    count = len(task.tries)
    if count == 1:
        return [tr("Only this weight was tried; a finer Detail may find a lighter one.")]
    if any(t["good"] and (t["mass"] or 0.0) < (best.get("mass") or 0.0) for t in task.tries):
        return [trn(
            "{n} weight was tried and this is the lightest of them that holds and can be made as asked; a finer Detail may find a lighter one.",
            "{n} weights were tried and this is the lightest of them that holds and can be made as asked; a finer Detail may find a lighter one.",
            count,
        )]
    return [trn(
        "{n} weight was tried and this is the lightest of them that holds; a finer Detail may find a lighter one.",
        "{n} weights were tried and this is the lightest of them that holds; a finer Detail may find a lighter one.",
        count,
    )]


def _left_out(task):
    """[] or a sentence: the bodies that failed before any study could judge them."""
    count = len(task.refused)
    if not count or not task.tries:
        return []
    return [trn("One more body did not come out sound or could not be checked, and is left out.",
                "{n} more bodies did not come out sound or could not be checked, and are left out.", count)]


def _thickened(best):
    """[] or a sentence: how much weight the ribs gained (lost) after the search. (Not beside _weights' own two weights: the part named
    two different gains in a row, 70 % and 15 %, 2026-12-24.)"""
    was, now = best.get("searched"), best.get("mass")
    if not was or not now or abs(now / was - 1.0) < 0.01:
        return []
    if not best.get("wanted"):  # (what the way of making and the rounds beside the kept bodies need)
        return []
    before, after = core.fmt(1e3 * was, 3), core.fmt(1e3 * now, 3)
    if best.get("good"):
        return [tr("Its ribs were made evenly thicker after the search, until the Static Stress study was content: from {before} g to {after} g.", before=before, after=after) if now > was else
                tr("Its ribs were made evenly thinner after the search, until the Static Stress study was content: from {before} g to {after} g.", before=before, after=after)]
    return [tr("Its ribs were made evenly thicker after the search: from {before} g to {after} g.", before=before, after=after) if now > was else
            tr("Its ribs were made evenly thinner after the search: from {before} g to {after} g.", before=before, after=after)]


def _voxel_error():
    from .voxel_core import VoxelError

    return VoxelError


def _options(voxel_core, wish, chosen, planes, off=0.0, mass=None):
    """voxel_core.Options for one outcome. off: tonne that the kept bodies weigh more than their cubes.
    mass: kg, for another search: the stiffest part of that weight."""
    making, goal = wish["making"], wish["goal"]
    make = None
    if making["way"] == core.PRINT:
        make = voxel_core.Print(up=core.SIDE_VECTORS[making["up"]], angle=making["angle"])
    elif making["way"] == core.MILL:
        # (the person says where the tool stands, the optimizer which way it goes)
        ways = [tuple(-c + 0.0 for c in core.SIDE_VECTORS[w]) for w in making["ways"]]
        make = voxel_core.Mill(ways=ways, tool=making["tool"], depth=making["depth"])
    elif making["way"] == core.CUT:
        make = voxel_core.Cut(way=core.SIDE_VECTORS["+" + making["along"]])
    more = {}
    if mass:
        more = {"goal": voxel_core.STIFF, "mass": mass * 1e-3 - off}
    elif goal["goal"] == core.LIGHT:
        # (it aims where every try does, a little above what was asked)
        more = {"goal": voxel_core.LIGHT, "safety": core.OVER * goal["safety"], "movement": goal["movement"] / core.UNDER if goal.get("movement") else None}
    else:
        more = {"goal": voxel_core.STIFF, "part": 0.3}
        if goal.get("mass"):
            if goal["mass"] * 1e-3 - off <= 0:
                raise GenerativeError(tr("The target mass is less than the kept bodies weigh."))
            more["mass"] = goal["mass"] * 1e-3 - off
    middle = [0.0 if p is None else p for p in planes]
    if any(chosen["mirror"]):
        more["planes"] = middle
    return voxel_core.Options(mirror=chosen["mirror"], thinnest=chosen["thinnest"], make=make, **more)


# -- the chosen one in the design ------------------------------------------------------------------
def create(obj, kind="solid", hide_kept=True, check=False):
    """create_now as one undo step."""
    body = transactions.step(obj.Document, tr("Design from {outcome}", outcome=obj.Label), lambda: create_now(obj, kind, hide_kept, check))
    log("%s made from %s" % (body.Label, obj.Label))
    return body


def create_now(obj, kind="solid", hide_kept=True, check=False):
    """The outcome as a body of the design (inside the caller's undo step): "solid", or "form" (one to push and pull). The
    kept bodies are in it, so they are hidden; neither they nor the avoided ones are changed. check: also the Static Stress
    study the outcome was checked with, on the new body, to open and solve. Returns the body."""
    study, shape, doc = getattr(obj, STUDY_LINK, None), solid_of(obj), obj.Document
    if shape is None:
        raise GenerativeError(tr("{outcome} has no body.", outcome=obj.Label))
    if kind not in ENGINE_CREATE:
        raise GenerativeError("A body is one of solid, form.")  # no-tr
    if kind == "form" and no_form(obj):
        raise GenerativeError(tfmt("{outcome}: {reason}", outcome=obj.Label, reason=no_form(obj)))
    row = (row_of(obj) if study is not None else None) or bodies.load_meta(obj, OUT_PROP)
    here = kept(study) if study is not None else []
    give = _its_material(row, here)
    _studies_stay(doc)
    body = ENGINE_CREATE[kind](doc, shape, obj)
    give(body)
    if hide_kept:
        from . import body_visibility

        start = starting(study) if study is not None else None
        for other in here + ([start] if start is not None else []):
            body_visibility.show_body(other, False)
    if check and kind == "solid" and here:
        from . import shape_study_check

        rows = [m for m in materials(study) if m["key"] == row["material_from"] and _material_key(m) == row["material_key"]]
        if not rows:
            raise GenerativeError(tr("{outcome} was made of {material}, which is not a material of the study any more: Generate again.", outcome=obj.Label, material=row["material"]))
        setup = _setup(study, here, rows[0], core.step_for(Space(study).box, settings(study)))
        shape_study_check.make_study(doc, body, setup, "Check of %s" % body.Label)  # no-tr (a name that the design keeps)
    return body


def _its_material(row, here):
    """What gives a new body the material the outcome was checked with. (It was the first kept body's: steel's safety factor on a body of
    ABS, 2026-12-24.)"""
    from . import material

    key = row.get("material_from", "")
    key = row.get("library", "") if key.startswith("own:") else key
    if key and material.entry(key):
        return lambda body: material.assign(body, key)
    for other in here:  # (a material that only this design has)
        name, props = _sim().model_material(other)
        if "own:" + name == row.get("material_from") and _material_key(_plain_props(props)) == row.get("material_key"):
            def copy(body, mat=other.ShapeMaterial):
                for one in [body] + list(body.Group):
                    if "ShapeMaterial" in one.PropertiesList:
                        one.ShapeMaterial = mat
            return copy
    raise GenerativeError(tr("{outcome} was made of {material}, and that material is not there any more: Generate again.", outcome=row.get("title", tr("This outcome")), material=row.get("material", tr("a material"))))


MARKS = {core.BELOW: "below its limits", core.UNMADE: "not as asked", core.UNCHECKED: "not checked"}  # no-tr (behind the name of a body, which the design keeps)


def _misses(row, kind):
    """[("form", "base" or "it", state, why)] of what is made of an outcome and does not meet the limits: the form's own first, then the solid's, which the
    form is laid on."""
    found = [("form", *core.form_state(row))] if kind == "form" and core.form_state(row) else []
    if found and (core.taken(dict(row, stale=False)) or {}).get("take") == core.FORM:
        return []  # (its own check says that it holds: a doubt about the solid is none about the form)
    found.append(("base" if found else "it", row["state"], row.get("why") or ""))
    return [f for f in found if f[1] != core.MEETS]


def _body_name(obj, kind="solid"):
    """The new body's name, with what is wrong with it: the body is still there when the outcome is long gone."""
    row = row_of(obj) if getattr(obj, STUDY_LINK, None) is not None else None
    wrong = list(dict.fromkeys(english(core.CLOSE_TO).lower() if state == core.UNCHECKED and core.close_words(why) else MARKS[state]
                               for _what, state, why in _misses(row, kind) if state in MARKS)) if row else []
    if row and row["stale"]:
        wrong.append("out of date")  # no-tr
    return "Design from %s%s" % (obj.Label, " (%s)" % ", ".join(wrong) if wrong else "")  # no-tr


def warning(row, spoken=lambda text: text, kind="solid"):
    """What a person has to know who makes a body of this outcome, "" when nothing is wrong with it."""
    said = {"form": tr("The form does not meet what was asked: {reason}"), "base": tr("The solid it was laid on does not meet what was asked: {reason}"),
            "it": tr("It does not meet what was asked: {reason}")}
    out = [shape_study_core.fill(said[what], reason=spoken(why or core.state_text(dict(row, state=state, why="")))) for what, state, why in _misses(row, kind)]
    if row["stale"]:
        out.append(tr("It is out of date: {reason}", reason=spoken(row.get("stale_why") or core.CHANGED)))
    elif kind == "solid" and out and (core.taken(row) or {}).get("take") == core.FORM:
        out.append(tr("Its editable form does: make that one instead."))
    return tjoin(" ", out)


def _studies_stay(doc):
    """A study of the whole design (no bodies chosen) keeps the bodies it has now: the new one stands in the place of some of them, and
    would join them there."""
    sim = _sim()
    for study in sim.studies(doc):
        try:
            if not (getattr(study, "SimBodies", None) or []):
                now = sorted(sim.design_bodies(doc), key=lambda b: b.ID)
                if now:
                    study.SimBodies = now
                    sim._clean(study)
        except Exception as exc:
            warn("%s keeps its bodies: %s" % (study.Label, exc))


def _like(obj):
    """The kept body whose component a new body goes into: the first one's when all are in the same, else none."""
    study = getattr(obj, STUDY_LINK, None)
    here = kept(study) if study is not None else []
    from . import shape_study_body

    places = {getattr(shape_study_body._container(b), "Name", "") for b in here}
    return here[0] if len(places) == 1 else None


def _as_solid(doc, shape, obj):
    from . import shape_study_body

    return shape_study_body.body_from(doc, shape, _body_name(obj), _like(obj), "solid", step=STEP_TYPE)


def _as_form(doc, shape, obj):
    from . import generative_form

    try:
        return generative_form.make(doc, obj, getattr(obj, CAGE_PROP), getattr(obj, SPACE_PROP), getattr(obj, KEPT_PROP), _like(obj))
    except _voxel_error() as exc:
        raise GenerativeError(tjoin(" ", [known_words(str(exc)), tr("Make a solid body of it.")]))


def cut_ahead(obj):
    """work(tell) for a thread, before create(obj, "form"): the long part of it. None when there is nothing to do."""
    from . import generative_form

    if no_form(obj) or solid_of(obj) is None:
        return None  # (create() says why)
    work = generative_form.ahead(getattr(obj, CAGE_PROP), getattr(obj, SPACE_PROP), getattr(obj, KEPT_PROP), _like(obj))

    def said(tell):
        try:
            return work(tell)
        except _voxel_error() as exc:
            raise GenerativeError(tjoin(" ", [known_words(str(exc)), tr("Make a solid body of it.")]))
        except Exception as exc:
            warn("the form is cut in the window: %s" % exc)  # (create() does it, and says what is wrong)

    return said


def no_form(obj):
    """Why no editable form can be made of this outcome, "" when one can."""
    if getattr(obj, CAGE_PROP, ""):
        return ""
    why, study = bodies.load_meta(obj, OUT_PROP).get("no_form"), getattr(obj, STUDY_LINK, None)
    if why == COMING and (study is None or run_of(study) is None):  # (the program was closed meanwhile)
        return NOT_FINISHED
    return known_words(why) or tr("It was worked out before forms could be made of it: Generate again.")


def _nothing():
    import Part

    return Part.Shape()


def _from_text(brep):
    out = _nothing()
    out.importBrepFromString(brep)
    return out


def _together(breps):
    import Part

    return Part.Compound([s for text in breps for s in _from_text(text).Solids])


STEP_TYPE = "Generated"  # Fission180Type of the solid's step
ENGINE_CREATE = {"solid": _as_solid, "form": _as_form}
