# SPDX-License-Identifier: LGPL-2.1-or-later
"""One part designed, looked at, drawn, milled and written to files (STEP, IGES, STL, 3MF, OBJ, USD, DXF, SAT, G-code)
by an AI app through the real MCP server, in the window. run_tests.sh's run_gui_languages runs it in English and in a
program where nothing is (FreeCAD in German too, 1,5 for 1.5): every answer, file and design must be the same
(docs/fission180/dev/languages-neutral.md). Here: only the calls that are wrong on purpose fail, and no answer holds a
translated word."""

import json
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests import saved_design
from Fission180Tests.gui import ai_design_steps as ai
from Fission180Tests.gui import harness as h
from Fission180Tests.headless import languages_check


def start():
    expected = os.environ.get("FISSION180_TEST_FREECAD_IN")  # (run_gui_languages: this window is a German one)
    if expected:
        h.check("FreeCAD's own language is %s" % expected, Gui.getLocale() == expected, Gui.getLocale())
        point = str(QtCore.QLocale().decimalPoint())
        h.check("... and its numbers have a point, as everywhere in Fission 180 (number_signs.py)", point == ".", point)
        names = App.newDocument("Names", temp=True)
        body = names.addObject("PartDesign::Body", "Body")
        labels = [o.Label for o in body.Origin.OriginFeatures]
        App.closeDocument(names.Name)
        h.check("... but not its names in a design", "XY-plane" in labels, labels)
    ai.start()
    ai.offers("create_sketch", "export", "cam_post")


def session():
    kept = os.environ.get("FISSION180_KEEP_DESIGNS")
    place = os.path.join(kept, "languages_ai_files") if kept else tempfile.mkdtemp()
    said = languages_check.session(place, ai.call)
    wrong = [row for row in said if row[2]]
    h.check("only the three wrong calls fail", len(wrong) == 3, [row[:2] for row in wrong])
    words = [(row[0], saved_design.PSEUDO.findall(row[1])[:3]) for row in said if saved_design.PSEUDO.search(row[1])]
    h.check("no answer holds a translated word", not words, words)
    with open(os.path.join(place, "answers.json"), "w", encoding="utf-8") as stream:
        json.dump(said, stream, indent=1)


session.timeout_s = 300


def stop():
    ai.stop()


h.run("languages_ai", [start, session, stop], paced_by="state")
