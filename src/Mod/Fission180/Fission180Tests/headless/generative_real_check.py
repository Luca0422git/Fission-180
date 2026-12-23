# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generative Design from the study to the body in the design with the real optimizer, mesher and Static Stress study (no
stand-ins), in real FreeCAD, no window. Prints "generative real BAD <what>" for every failed check and "generative real
done <n>" at the end. Takes minutes; run by Fission180Tests/unit/test_generative_real_freecad.py.

Two bosses 60 mm apart with a tool's room between them (generative_check.design): one bolted, the other pushed down and aside,
in aluminium, freely shaped, for a 3D print and for milling."""

import os
import sys
import tempfile
import time

import FreeCAD as App
import Part

from fission180 import bodies, generative as gen, generative_core as core
from fission180 import simulation as sim
from Fission180Tests.headless import generative_check as gc

V = App.Vector
_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    print("generative real %s %s %s" % ("ok" if ok else "BAD", what, detail), flush=True)


def studied(name="Real", **settings):
    doc, left, right, away = gc.design(name)
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    gc.loaded(study, left, right)
    case = sim.add_load_case(study, "Aside")
    sim.add_item(study, "constraint", "fixed", [gc.hole(left)], None, None, case)
    sim.add_item(study, "load", "force", [gc.hole(right)], {"magnitude": 300.0, "direction": "vector", "vector": [0, 1, 0]}, None, case)
    gen.change_settings(study, dict({"detail": "draft", "materials": ["aluminium_6061"]}, **settings))
    return doc, study, left, right, away


def worked(study, limit=900):
    start = time.time()
    run = gen.generate(study)
    said = [""]

    def tell():
        now = run.now.words if run.now is not None else ""
        if now != said[0]:
            said[0] = now
            print("  %5.1f s  %s" % (time.time() - start, now), flush=True)

    run.wait(limit, tell)
    for task in run.tasks:
        print("generative real task", core.way_text(task.wish["making"]), task.wish["goal"], task.state, task.words, "%.0f s" % (time.time() - start), flush=True)
    return run


def looked_at(study, row, away, keep):
    obj = study.Document.getObject(row["name"])
    shape = gen.solid_of(obj)
    print("generative real", {k: row.get(k) for k in ("title", "mass", "safety", "movement", "stress", "state", "why", "make")}, flush=True)
    check(shape.isValid() and len(shape.Solids) == 1 and shape.isClosed(), "%s: one valid closed solid" % row["title"], "%d faces" % len(shape.Faces))
    space = gen.Space(study)
    inside = sum(s.common(shape).Volume for s in space.taken)
    check(inside < 1e-3, "%s: the avoided body and the holes are free" % row["title"], "%.2g mm3 inside" % inside)
    lacking = sum(s.cut(shape).Volume for s in space.keep)
    check(lacking < 1e-3 * sum(s.Volume for s in space.keep), "%s: the kept bodies are in it" % row["title"], "%.3g mm3 missing" % lacking)
    return obj


def put_into_the_design(doc, obj, kind, keep, away):
    before = [(b.Name, b.Shape.Volume, len(b.Shape.Faces)) for b in keep + [away]]
    start = time.time()
    try:
        body = gen.create(obj, kind)
    except gen.GenerativeError as exc:
        check(False, "a %s of %s" % (kind, obj.Label), str(exc))
        return None
    took = time.time() - start
    solid = bodies.global_shape(body)
    check(solid.isValid() and len(solid.Solids) == 1, "a %s of %s in the design" % (kind, obj.Label),
          "%.1f s, %.0f mm3 (the outcome: %.0f)" % (took, solid.Volume, gen.solid_of(obj).Volume))  # fmt: skip
    check(before == [(b.Name, b.Shape.Volume, len(b.Shape.Faces)) for b in keep + [away]], "the kept and avoided bodies are as they were")
    space = gen.Space(gen.studies(doc)[0])
    inside = sum(s.common(solid).Volume for s in space.taken)
    lacking = sum(s.cut(solid).Volume for s in space.keep)
    check(inside < 1e-2 and lacking < 1e-2, "in the %s too the holes are free and the kept bodies whole" % kind, "%.3g %.3g" % (inside, lacking))
    check(abs(solid.Volume / gen.solid_of(obj).Volume - 1) < (0.001 if kind == "solid" else 0.08), "it weighs what the outcome does")
    name = body.Name
    doc.undo()
    check(doc.getObject(name) is None, "one Undo takes it away")
    doc.redo()
    check(doc.getObject(name) is not None and doc.getObject(name).Shape.isValid(), "Redo brings it back")
    return doc.getObject(name)


def main(ways=None, goals=None, forms=True):
    ways = ways or {"free": {"on": True}}
    doc, study, left, right, away = studied(ways=ways, **(goals or {}))
    run = worked(study)
    rows = gen.rows(study)
    check(len(rows) == len(run.tasks), "every outcome is there", "%d of %d" % (len(rows), len(run.tasks)))
    for row in rows:
        obj = looked_at(study, row, away, [left, right])
    if rows:
        obj = doc.getObject(rows[0]["name"])
        put_into_the_design(doc, obj, "solid", [left, right], away)
        if forms:
            put_into_the_design(doc, obj, "form", [left, right], away)
        path = os.path.join(tempfile.mkdtemp(), "generative.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        again = gen.rows(gen.studies(doc)[0])
        check([(r["title"], r["mass"], r["stale"]) for r in again] == [(r["title"], r["mass"], False) for r in rows], "saved and opened again", "%.2f MB" % (os.path.getsize(path) / 1e6))
        keep = os.environ.get("FISSION180_GENERATIVE_KEEP")
        if keep:
            import shutil

            shutil.copy(path, keep)
        os.remove(path)
    print("generative real done %d" % _count[0], flush=True)
