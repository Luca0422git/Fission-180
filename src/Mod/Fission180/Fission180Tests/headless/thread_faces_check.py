# SPDX-License-Identifier: LGPL-2.1-or-later
"""Modeled threads with one face per flank (known issue, 2026-12-18): run in real FreeCAD
without a window (Fission180Tests/unit/test_thread_faces_freecad.py runs it).

Fusion's modeled thread has one face per flank; Fission 180's had one per turn on each flank
and on the root (an M10 thread 15 mm long: 34 B-spline faces), so picking "the thread" face
by face took many clicks. Now the groove is screwed up the axis as a whole (thread.py,
_screw_groove), the crest's pieces are put on one surface (_onto_bands) and the faces of
each side joined (thread._join): 4 faces, as in Fusion.

  A  thread.build on plain shafts and holes: ISO, UNC, ISO pipe, NPT (taper), both hands, a
     shaft turned down / built up / at size, a hole bored / filled in / at size, an M3 40 mm
     long. Each: one valid solid; the flanks, the root and the crest are one face each (a few
     for more than TURNS_PER_FACE turns); each of these faces runs the whole thread (a pick
     of it is the whole flank); the volume is the one-face-per-turn thread's (the old build) within 2e-5,
     and the ISO 68-1 formula's (thread_core.class_removed_volume) within 2e-5.
  B  The Thread step (the AI's thread tool, as the dialog makes it) in a new design:
     OneFacePerSide on, four B-spline faces; a chamfer on its top edge and a fillet on its
     bottom edge (edges the grooves run out through) build, with the volume of the same
     steps on a one-face-per-turn thread; Offset Face -0.25 on an M33 thread (the book's
     Geocache screw) keeps one face per side and the old build's volume.
  C  A design saved before (fixtures/before_one_face_threads.FCStd, made by the old code):
     every step rebuilds valid, its threads keep one face per turn (OneFacePerSide off), so
     the chamfer, the fillet and the offset thread after them find their faces and keep their
     volumes.
  D  Time: the one-face M10 thread takes at most twice the old build's processor time + 0.5 s.
  E  The book's drag (Thread 1 before Chamfer 1) builds the thread's cutting tool once: the
     chamfer built again on the shaft under the thread reuses the Thread step's (thread.parts
     keeps it); the old code built it twice.

Prints "thread faces OK|BAD <what>" per check, "thread faces done <n>".
"""

import math
import os

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from fission180 import merge_faces, thread, thread_core, thread_tables

V = App.Vector
HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixtures", "before_one_face_threads.FCStd")
TOP = {"edges": {"at": {"axis": "z", "value": "max"}, "type": "circle", "count": 1}}
BOTTOM = {"edges": {"at": {"axis": "z", "value": "min"}, "type": "circle", "count": 1}}
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("thread faces %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _kinds(shape):
    out = {}
    for face in shape.Faces:
        name = face.Surface.__class__.__name__
        out[name] = out.get(name, 0) + 1
    return out


def _old(fn):
    """fn() with the old build (one face per turn)."""
    keep = thread.PER_TURN_FACES
    thread.PER_TURN_FACES = True
    try:
        return fn()
    finally:
        thread.PER_TURN_FACES = keep


def _part(designation, internal, radius, height=45.0):
    if internal:
        side = 4.0 * designation.diameter + 10.0
        base = Part.makeBox(side, side, height, V(-side / 2, -side / 2, 0)).cut(
            Part.makeCylinder(radius, height)
        )
    else:
        base = Part.makeCylinder(radius, height)
    face = [f for f in base.Faces if f.Surface.__class__.__name__ == "Cylinder"][0]
    return base, thread.Cylinder(face)


def _flank_runs_whole(shape, length, pitch):
    """Every B-spline face (a flank or the root) of the thread spans the thread's length
    along the axis (z) within a pitch and a half (the runout at each end), or, for a thread
    of more than TURNS_PER_FACE turns, its share of it."""
    spans = []
    for face in shape.Faces:
        if face.Surface.__class__.__name__ != "BSplineSurface":
            continue
        zs = [v.Point.z for v in face.Vertexes]
        for edge in face.Edges:
            zs.extend(p.z for p in edge.discretize(64))
        spans.append(max(zs) - min(zs))
    return spans


def case_shapes():
    cases = (
        # standard, size, internal, length, left hand, the cylinder: turned / bored / at /
        # small / big
        ("iso", "M10x1.5", False, 15.0, False, "turned"),
        ("iso", "M10x1.5", False, 15.0, True, "turned"),
        ("iso", "M10x1.5", True, 15.0, False, "bored"),
        ("iso", "M10x1.5", True, 15.0, True, "bored"),
        ("iso", "M10x1.5", True, 15.0, False, "big"),
        ("iso", "M10x1.5", True, 15.0, False, "at"),
        ("iso", "M6x1", False, 12.0, False, "small"),
        ("iso", "M6x1", False, 12.0, False, "at"),
        ("iso", "M33x3.5", False, 30.0, False, "turned"),
        ("iso", "M36x4", False, 30.0, False, "turned"),
        ("iso", "M3x0.5", False, 40.0, False, "turned"),
        ("ansi", "1/4-20 UNC", False, 15.0, False, "turned"),
        ("pipe", "G 1/2", False, 15.0, False, "turned"),
        ("pipe", "G 1/2", True, 15.0, False, "bored"),
        ("npt", "1/2-14 NPT", False, 15.0, False, "pipe"),
        ("npt", "1/2-14 NPT", True, 15.0, False, "pipe"),
    )
    for standard, size, internal, length, left, kind in cases:
        d = thread_tables.find(standard, size)
        wanted = thread.thread_class_for(d.standard, "", internal)
        if d.taper:
            radius = d.diameter / 2.0 if not internal else d.diameter / 2.0 * 0.8
            want = None
        else:
            zone = thread_tables.class_zone(d, wanted, internal)
            _major, limit = thread_core.class_radii(d.diameter, internal, zone)
            radius = {
                "turned": d.diameter / 2.0,
                "bored": limit * 0.95,
                "at": limit,
                "small": limit * 0.97,
                "big": limit * 1.05,
            }[kind]
            want = None
        base, cyl = _part(d, internal, radius)
        if not d.taper:
            want = base.Volume - thread_core.class_removed_volume(d, wanted, internal, radius,
                                                                  length)
        name = "%s %s %s %s %s" % (size, "inside" if internal else "outside",
                                   "left" if left else "right", kind, length)
        try:
            began = work_clock.start()
            new = thread.build(base, [cyl], d, [(0.0, length)], left)
            took = work_clock.since(began)
            old = _old(lambda: thread.build(base, [cyl], d, [(0.0, length)], left))
        except Exception as exc:
            _print(False, "%s: not built (%s)" % (name, exc))
            continue
        kinds = _kinds(new)
        turns = math.ceil((length + 2.0 * d.pitch) / d.pitch - 1e-9)
        pieces = int(math.ceil(turns / float(thread.TURNS_PER_FACE)))
        _print(new.isValid() and len(new.Solids) == 1, "%s: one valid solid" % name)
        _print(
            kinds.get("BSplineSurface", 0) == 4 * pieces,
            "%s: flanks, root and crest %d face(s) each (B-spline faces %d; the old build %d) in %.1f s"
            % (name, pieces, kinds.get("BSplineSurface", 0),
               _kinds(old).get("BSplineSurface", 0), took),
        )
        reach = length / pieces - 1.5 * d.pitch
        spans = sorted(_flank_runs_whole(new, length, d.pitch), reverse=True)
        if d.taper:
            # a taper thread's crest ends where its cone leaves the pipe: the flanks and the
            # root run the whole thread
            spans = spans[:3]
        _print(
            spans and min(spans) >= reach,
            "%s: each flank / root / crest face runs the whole thread (shortest %.2f of %.2f mm)"
            % (name, min(spans) if spans else 0.0, length / pieces),
        )
        _print(
            abs(new.Volume - old.Volume) <= 2e-5 * old.Volume,
            "%s: the old build's volume (%.4f, old %.4f)" % (name, new.Volume, old.Volume),
        )
        if want is not None:
            _print(
                abs(new.Volume - want) <= 2e-5 * want,
                "%s: the formula's volume (%.4f, formula %.4f)" % (name, new.Volume, want),
            )


def _host():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import headless

    return headless, headless.HeadlessHost(allow_overwrite=True)


def _call(headless, host, tool, args):
    answer = headless.call(tool, args, host)
    if answer["is_error"]:
        raise RuntimeError("%s: %s" % (tool, answer["text"]))


def _tip_volume(doc):
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][0]
    return body.Tip.Shape.Volume, body.Tip.Shape


def _blended(headless, host, name, one_face):
    """A design with the M10 thread, a chamfer at its top and a fillet at its bottom: (tip
    volume, tip shape, thread step) for a thread with one face per side or one per turn."""
    _call(headless, host, "new_design", {"name": name})
    _call(headless, host, "primitive",
          {"kind": "cylinder", "plane": "XY", "x": 0, "y": 0, "diameter": 10, "height": 20})
    _call(headless, host, "thread",
          {"faces": {"type": "cylinder", "radius": 5, "count": 1}, "modeled": True})
    doc = App.ActiveDocument
    step = [o for o in doc.Objects if thread.is_thread(o)][-1]
    if not one_face:
        step.OneFacePerSide = False
        doc.recompute()
    _call(headless, host, "chamfer", dict(TOP, distance=1.0))
    _call(headless, host, "fillet", dict(BOTTOM, radius=0.5))
    volume, shape = _tip_volume(doc)
    return volume, shape, step


def case_feature():
    headless, host = _host()
    try:
        v_new, s_new, step = _blended(headless, host, "thread_faces_new", True)
        v_old, _s_old, step_old = _blended(headless, host, "thread_faces_old", False)
    except Exception as exc:
        _print(False, "the chamfer and the fillet at the thread's ends: %s" % exc)
        return
    _print(bool(step.OneFacePerSide) and not step_old.OneFacePerSide,
           "a new Thread step has OneFacePerSide on")
    kinds = _kinds(step.Shape)
    _print(kinds.get("BSplineSurface", 0) == 4,
           "the Thread step's flanks, root and crest are 4 faces (%s)" % kinds)
    _print(s_new.isValid() and len(s_new.Solids) == 1,
           "chamfer 1 at the top and fillet 0.5 at the bottom build on it")
    # OpenCASCADE's check of booleans ran for minutes on a one-face thread (the Pizza
    # Cutter's bracket hung); Fission 180 checks it through thread.bop_check
    began = work_clock.start()
    try:
        thread.bop_check(step.Shape)
        checked = True
    except Exception as exc:
        checked = str(exc)[:80]
    took = work_clock.since(began)
    _print(checked is True and took < 10.0,
           "thread.bop_check of the Thread step: nothing wrong, in %.2f s (%s)" % (took, checked))
    _print(abs(v_new - v_old) <= 2e-5 * v_old,
           "with the one-face-per-turn thread's volume (%.4f, old %.4f)" % (v_new, v_old))
    # Offset Face on the thread: the book's Geocache screw
    try:
        _call(headless, host, "new_design", {"name": "thread_faces_offset"})
        _call(headless, host, "primitive",
              {"kind": "cylinder", "plane": "XY", "x": 0, "y": 0, "diameter": 33, "height": 16})
        _call(headless, host, "thread",
              {"faces": {"type": "cylinder", "radius": 16.5, "count": 1}, "modeled": True})
        doc = App.ActiveDocument
        step = [o for o in doc.Objects if thread.is_thread(o)][-1]
        step.FaceOffset = -0.25
        doc.recompute()
        moved = step.Shape.copy()
        step.OneFacePerSide = False
        doc.recompute()
        old = step.Shape.copy()
    except Exception as exc:
        _print(False, "Offset Face on an M33 thread: %s" % exc)
        return
    kinds = _kinds(moved)
    _print(moved.isValid() and kinds.get("BSplineSurface", 0) == 4,
           "Offset Face -0.25 on M33: one valid solid, flanks, root and crest 4 faces (%s)" % kinds)
    _print(abs(moved.Volume - old.Volume) <= 2e-5 * old.Volume,
           "Offset Face -0.25 on M33: the old build's volume (%.4f, old %.4f)"
           % (moved.Volume, old.Volume))


def case_saved_before():
    if not os.path.exists(FIXTURE):
        _print(False, "the fixture %s is there" % FIXTURE)
        return
    doc = App.openDocument(FIXTURE)
    try:
        saved = {o.Name: o.Shape.Volume for o in doc.Objects
                 if hasattr(o, "Shape") and o.TypeId.startswith("PartDesign::")
                 and not o.Shape.isNull() and o.Shape.Solids}
        threads = [o for o in doc.Objects if thread.is_thread(o)]
        _print(len(threads) == 2 and not any(t.OneFacePerSide for t in threads),
               "the saved design's threads keep one face per turn (OneFacePerSide off)")
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        broken = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
        _print(not broken, "every step of the saved design rebuilds (broken: %s)" % broken)
        for t in threads:
            count = _kinds(t.Shape).get("BSplineSurface", 0)
            _print(count > 9, "%s keeps its faces, one per turn (%d B-spline faces)"
                   % (t.Name, count))
        changed = []
        for name, volume in saved.items():
            obj = doc.getObject(name)
            if obj is None or obj.Shape.isNull() or not obj.Shape.Solids:
                changed.append(name)
            # (the saved M33 thread is itself 2.1e-6 off the exact volume, a thread made with
            # today's helices 1.0e-6: 2e-6 of it is the faces 0.00001 mm further out)
            elif abs(obj.Shape.Volume - volume) > 2e-6 * max(volume, 1.0):
                changed.append("%s %.4f -> %.4f" % (name, volume, obj.Shape.Volume))
        _print(not changed, "every step keeps its volume after the rebuild (changed: %s)"
               % changed)
        step, off = doc.getObject("Thread2"), []
        whole = step.BaseFeature.Shape
        for lay in thread.layouts(step):
            radius = whole.BoundBox.YLength / 2.0
            taken = thread_core.profile_volume(
                lay.corners, lay.pitch, lay.internal, lay.crest, radius, lay.length)
            off.append(abs(whole.Volume - step.Shape.Volume - taken) / whole.Volume)
        _print(off and max(off) <= 1.5e-6, "and it is the exact one (off by %s of it)" % off)
        blends = [o for o in doc.Objects
                  if o.TypeId in ("PartDesign::Chamfer", "PartDesign::Fillet")
                  or "Chamfer" in o.Name or "Fillet" in o.Name]
        _print(len(blends) >= 2 and all(o.Shape.isValid() for o in blends),
               "the chamfer and the fillet after the old thread are valid (%s)"
               % [o.Name for o in blends])
    finally:
        App.closeDocument(doc.Name)


def case_time():
    """By processor time: the old build spreads its 34 faces over the cores, the one long face of
    the new one cannot be spread, so by the clock the comparison depended on the free cores."""
    d = thread_tables.find("iso", "M10x1.5")
    base, cyl = _part(d, False, 5.0)

    def build():
        thread._PARTS[:] = []  # (thread.parts keeps what it built: time a build)
        thread.build(base, [cyl], d, [(0.0, 15.0)])

    new = old = math.inf
    for turn in range(5):
        new = min(new, work_clock.processor(build)[1])
        old = min(old, work_clock.processor(lambda: _old(build))[1])
        if turn and new <= 2.0 * old + 0.5:
            break
    _print(new <= 2.0 * old + 0.5,
           "an M10 thread 15 long builds in %.2f s (the old build %.2f s)" % (new, old))


def case_drag():
    """The book's drag: Thread 1 moved before Chamfer 1 (the chamfer is then built again on
    the shaft under the thread and the grooves cut again: fillet_robust). The thread's tool is
    built once for both (thread.parts keeps it); before, a second time for the chamfer."""
    from fission180 import timeline_ops as ops

    headless, host = _host()
    try:
        _call(headless, host, "new_design", {"name": "thread_faces_drag"})
        _call(headless, host, "primitive",
              {"kind": "cylinder", "plane": "XY", "x": 0, "y": 0, "diameter": 33, "height": 30})
        _call(headless, host, "chamfer", dict(TOP, distance=3.0))
        _call(headless, host, "thread",
              {"faces": {"type": "cylinder", "radius": 16.5, "count": 1}, "modeled": True})
    except Exception as exc:
        _print(False, "the drag's design: %s" % exc)
        return
    doc = App.ActiveDocument
    items = ops.timeline(doc).items
    moving = [i for i in items if i.display.startswith("Thread")][0]
    target = [i for i in items if i.display.startswith("Chamfer")][0]
    built = []
    inner = thread._parts

    def counted(*args, **kwargs):
        if len(args) > 7 and args[7]:  # grooves: a cutting tool is built
            built.append(1)
        return inner(*args, **kwargs)

    thread._PARTS[:] = []  # (nothing kept from the cases before)
    thread._parts = counted
    try:
        began = work_clock.start()
        ops.move(doc, moving.name, items.index(target))
        took = work_clock.since(began)
    except Exception as exc:
        _print(False, "the drag: %s" % exc)
        return
    finally:
        thread._parts = inner
    order = [i.display for i in ops.timeline(doc).items]
    tip = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][0].Tip
    _print(order[-2:] == [moving.display, target.display] and tip.Shape.isValid(),
           "the drag moves the thread before the chamfer, both build (%s)" % order)
    _print(len(built) == 1,
           "the drag builds the thread's tool once (%d times) in %.2f s" % (len(built), took))


def case_kept_cutter():
    """The groove's cutter is kept for the next thread of its kind: joining a thread's faces leaves it as it was (it
    moved the cutter's curves, so the next thread was cut with another one)."""
    d = thread_tables.find("iso", "M10x1.5")
    base, cyl = _part(d, False, d.diameter / 2.0)
    cut = thread.build(base, [cyl], d, [(0.0, 15.0)], False, refine=False)
    kept = [shape for shape in thread._PARTS[0][1][:2] if shape is not None]
    before = [shape.exportBrepToString() for shape in kept]
    thread._join(cut)
    pieces = [_kinds(shape).get("BSplineSurface", 0) for shape in (cut, merge_faces.unify_made([cut]))]
    _print(pieces[1] < pieces[0] / 2, "the general merge joins a thread's pieces too: %d faces, then %d" % tuple(pieces))
    _print(kept and before == [shape.exportBrepToString() for shape in kept], "the cutter kept for the next thread is as it was")


def main():
    for case in (case_kept_cutter, case_shapes, case_feature, case_saved_before, case_time, case_drag):
        try:
            case()
        except Exception as exc:
            _print(False, "%s raised %s" % (case.__name__, exc))
    print("thread faces done %d" % _checks["n"], flush=True)
