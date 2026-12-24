# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design of an older version with a solved study and a toolpath, both up to date, is opened: they are kept with what
tells a changed part today (shape_print), and the design does not count as changed: no star, nothing to undo, no question
when it is closed. Two holes moved apart: both out of date. Undo: up to date again."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from fission180 import manufacture as cam
from fission180 import manufacture_core as core
from fission180 import shape_print
from fission180 import simulation as sim
from Fission180Tests.gui import harness as h
from Fission180Tests.headless import same_size_check as same

state = {}


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    state["other"] = App.newDocument("Other").Name
    doc, body = same.design(same.plate([(-10, 0), (10, 0)]), "OldResults")
    study = same._study(doc, body)
    sim._save(study, sim.RESULT_PROP, {"signature": sim._fingerprint(study)[2], "min_safety": 2.45})
    setup = cam.create_setup(doc, {"stock": {"mode": "relative", "side": 3, "top": 1, "bottom": 0}})
    face = cam.add_operation(setup, "face", [], {"tool": core.make_tool("flat", 10)})
    h.check("the toolpath is made", not cam.generate([face]))
    res = cam.result(face)
    cam.bodies.save_meta(face, cam.RESULT_PROP, dict(res, fingerprint=shape_print.without(res["fingerprint"])))
    state["path"] = os.path.join(tempfile.mkdtemp(), "OldResults.FCStd")
    doc.saveAs(state["path"])
    App.closeDocument(doc.Name)


def open_it():
    state["doc"] = App.openDocument(state["path"]).Name


def parts():
    doc = App.getDocument(state["doc"])
    setup = cam.setups(doc)[0]
    return doc, doc.getObject("Body"), sim.studies(doc)[0], cam.operations(setup)[0], setup


def caught_up():
    doc, _body, study, op, setup = parts()
    saved = cam.bodies.load_meta(study, sim.RESULT_PROP)["signature"]
    return saved == sim.signature(study) and "." in cam.result(op)["fingerprint"]


def opened():
    doc, body, study, op, setup = parts()
    h.check("kept as today's", caught_up())
    h.check("the study is in date", not sim.out_of_date(study))
    h.check("the toolpath is up to date", cam.state(op, setup) == "valid", cam.state(op, setup))
    h.check("the design does not count as changed", not Gui.getDocument(doc.Name).Modified)
    h.check("nothing to undo", not doc.UndoNames, doc.UndoNames)


def moved():
    doc, body, study, op, setup = parts()
    doc.openTransaction("Move holes")
    same.put(body, same.plate([(-38, 0), (38, 0)]))
    doc.commitTransaction()
    h.check("moved: the study is out of date", sim.out_of_date(study))
    h.check("moved: the toolpath is out of date", cam.state(op, setup) == "stale", cam.state(op, setup))


def back():
    doc, body, study, op, setup = parts()
    doc.undo()
    h.check("undone: the study is in date", not sim.out_of_date(study))
    h.check("undone: the toolpath is up to date", cam.state(op, setup) == "valid", cam.state(op, setup))


def wait_caught_up():
    h.wait_for(caught_up, "the results are kept as today's")


h.run("old_results_reopened", [setup, open_it, wait_caught_up, opened, moved, back], paced_by="state")
