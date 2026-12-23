# SPDX-License-Identifier: LGPL-2.1-or-later
"""New things in designs that an older Fission 180 opened and saved, in real FreeCAD, no window; run by
Fission180Tests/unit/test_older_version_freecad.py. fixtures/saved_by_beta5_*.FCStd were made by this version
and then really opened, changed and saved by 0.1.0-beta.5.0 (upgrade check, 2026-12-23):

    table   an arm on a hinge, columns for its angle and its maximum (which beta.5.0 does not have) and for
            the base's thickness; in beta.5.0 the row Up was made active and the row Third added
    code    a plate 60 x 40 x 10 with an 8 mm pin hole cut by a code part; in beta.5.0 made 16 thick
    form, scene   opened, computed and saved by it

Prints "older version BAD <what>" for every failed check and "older version done <n>" at the end."""

import json
import math
import os
import shutil
import tempfile
import traceback

import FreeCAD as App

from Fission180Tests.headless import configurations_more_check as mc
from fission180 import adopt, parameters
from fission180 import configurations as conf
from fission180 import configurations_core as core
from fission180 import configurations_repair as repair

_count = [0]
m = mc.m
FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("older version BAD %s %s" % (what, detail), flush=True)
    return ok


mc.check = m.check = check


def opened(name):
    path = os.path.join(tempfile.mkdtemp(), "Design.FCStd")
    shutil.copy(os.path.join(FIXTURES, "saved_by_beta5_%s.FCStd" % name), path)
    m.call("open_design", path=path)
    return App.ActiveDocument


def rows():
    return {c["name"]: list(c["values"].values()) for c in m.table()["configurations"]}


def the_table():
    doc = opened("table")
    wanted = {"Cols": ["0 deg", "10 mm", ""], "Up": ["90 deg", "25 mm", "120 deg"], "Third": ["0 deg", "25 mm", ""]}
    check(rows() == wanted, "every value is there", rows())
    note = m.table().get("note", "")
    check("made Up the active" in note and "as in Cols" in note, "said what is not taken along", note)
    check(mc.middle("Arm") == [22.5, 0, 12.5], "opening moves nothing", mc.middle("Arm"))
    m.reopened("Again")
    check(rows() == wanted and m.table().get("note") == note, "saved and opened: the same", rows())
    m.edit("activate", configuration="Up")
    check(mc.middle("Arm") == [0, 22.5, 12.5] and "note" not in m.table(), "Up is all there", mc.middle("Arm"))
    m.call("undo")
    check(mc.middle("Arm") == [22.5, 0, 12.5] and m.table().get("note") == note, "undone")
    m.edit("activate", configuration="Third")
    check(mc.middle("Arm") == [22.5, 0, 12.5] and rows() == wanted, "another one first", rows())
    m.edit("activate", configuration="Up")
    check(mc.middle("Arm") == [0, 22.5, 12.5], "then Up", mc.middle("Arm"))
    # what is written: nothing an older version takes for something else
    data = json.loads(conf.store(App.ActiveDocument).Table)
    kinds = {c["kind"] for c in data["columns"]} | {c["kind"] for t in data["themes"] for c in t["columns"]}
    check(not kinds & set(core.LATER), "the new columns stand apart", kinds)
    check(all(set(r["cells"]) <= {c["id"] for c in data["columns"]} for r in data["rows"]), "and their cells")
    # damaged as well: the columns that stand apart are read too
    store = conf.store(App.ActiveDocument)
    store.Table = store.Table[:-30]
    found = repair.repair(App.ActiveDocument)
    check(rows() == wanted, "repaired: all of it", (rows(), found.lost))
    App.closeDocument(App.ActiveDocument.Name)
    return doc


def the_code_part():
    doc = opened("code")
    thick = 60 * 40 * 16 - math.pi * 16 * 16
    check(m.same(m.volume(), thick), "16 thick, the hole through it", (m.volume(), thick))
    check(not parameters.broken_problems(doc), "nothing is red", parameters.broken_problems(doc))
    pad = [o for o in doc.Objects if o.TypeId == "PartDesign::Pad"][0]
    m.call("set_model_parameter", step=pad.Name, label="Distance", value=20)
    check(m.same(m.volume(), 60 * 40 * 20 - math.pi * 16 * 20), "alive: it follows", m.volume())
    check(adopt.adopt(doc) == [], "nothing is left to bring back")
    App.closeDocument(doc.Name)


def the_form_and_the_scene():
    from fission180 import form, render

    doc = opened("form")
    (step,) = [o for o in doc.Objects if getattr(o, "Fission180Type", "") == "Form"]
    check(isinstance(step.Proxy, form.FormStep), "the form is alive", step.Proxy)
    before = step.Shape.Volume
    step.touch()
    doc.recompute()
    check("Up-to-date" in step.State and m.same(step.Shape.Volume, before), "computed anew: the same", step.State)
    told = json.loads(m.call("get_form", form=step.Name)) if before else {}
    check(bool(told), "its cage can be read", told)
    App.closeDocument(doc.Name)
    doc = opened("scene")
    check(isinstance(render.store(doc).Proxy, render.SceneProxy), "the scene settings are alive")
    App.closeDocument(doc.Name)


def off_and_on_again():
    """Whole parts, their first steps switched off and on one after the other: each time the part it was,
    to the face. (The case for a Pi went wrong in beta.5.0 and here: a chamfer on another edge, silently.)"""
    from Fission180Tests.golden import runner
    from Fission180Tests.golden.builder import Builder
    from fission180 import timeline_ops

    models = {model["id"]: model for model in runner.load_models(text_filter="deep_edit_")}
    for name in ("deep_edit_pi5_case", "deep_edit_flange", "deep_edit_motor_bracket"):
        builder = Builder(App.newDocument(name))
        for step in models[name]["steps"]:
            if step["op"] != "check":
                builder.run(step)
        doc = builder.doc
        measure = lambda: [(round(b.Shape.Volume, 3), len(b.Shape.Faces)) for b in doc.findObjects("PartDesign::Body")]
        was = measure()
        steps = [s.Name for s, _body in timeline_ops.steps(doc) if timeline_ops.can_suppress(s)][:7]
        for step in steps:
            timeline_ops.suppress(doc, [step])
            timeline_ops.unsuppress(doc, [step])
            check(measure() == was, "%s: %s off and on" % (name, step), (measure(), was))
        App.closeDocument(doc.Name)


def main():
    for part in (the_table, the_code_part, the_form_and_the_scene, off_and_on_again):
        try:
            part()
        except Exception:
            check(False, part.__name__, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("older version done %d" % _count[0], flush=True)
