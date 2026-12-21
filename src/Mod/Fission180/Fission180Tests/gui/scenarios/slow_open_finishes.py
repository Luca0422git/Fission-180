# SPDX-License-Identifier: LGPL-2.1-or-later
"""What Fission 180 does once a design has opened is done however long the file takes to read
(hunt 2026-12-21). Each of these looked again every 0.1 s (0.3 s) and gave up after 5 to 10 s,
so on a slow computer or a Quest a big design opened without: its looks and patterns, its
used-up bodies put away, its linked designs brought up to date, the steps of an older version
rebuilt, the body a rebuild goes on in.

A design that reads its file for 400 looks (a stand-in in front of the real one; the timers are
run by hand, so nothing waits): each must do its work at the 401st.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

LOOKS = 400


class Reading:
    """The design `doc` while its file is being read."""

    Restoring = True
    Recomputing = False
    Transacting = False

    def __init__(self, doc):
        self._doc = doc

    def __getattr__(self, name):
        return getattr(self._doc, name)


def design():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SlowOpen")
    body = doc.addObject("PartDesign::Body", "Body")
    body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()


def _waits(start, module, probe):
    """start() with the design still being read, its timers run by hand; how often module.probe
    was called by the time the reading is over, and how often it was looked."""
    from fission180.compat import QtCore

    doc = App.ActiveDocument
    looks, queue, calls = [0], [], []

    def the_document(name):
        looks[0] += 1
        return Reading(doc) if looks[0] <= LOOKS else doc

    real_probe = getattr(module, probe)
    real = (App.getDocument, App.listDocuments, QtCore.QTimer.singleShot)

    def noted(*args, **kwargs):
        calls.append(looks[0])
        return real_probe(*args, **kwargs)

    App.getDocument = the_document
    App.listDocuments = lambda: Listed(the_document, real[1]())
    QtCore.QTimer.singleShot = lambda _ms, fn: queue.append(fn)
    setattr(module, probe, noted)
    try:
        start()
        for _ in range(3 * LOOKS):
            if calls or not queue:
                break
            queue.pop(0)()
    finally:
        App.getDocument, App.listDocuments, QtCore.QTimer.singleShot = real
        setattr(module, probe, real_probe)
    return len(calls), looks[0]


class Listed(dict):
    """App.listDocuments() whose design is the one being read."""

    def __init__(self, get, docs):
        super().__init__(docs)
        self._get = get

    def get(self, name, default=None):
        return self._get(name) if name in self else default


def finishes():
    from fission180 import appearance, appearance_ui, bodies, bodies_gui, design_insert, rebuild
    from fission180 import upgrade

    name = App.ActiveDocument.Name
    for what, start, module, probe in (
        ("the used-up bodies", lambda: bodies_gui._opened(name), bodies, "sync_consumed"),
        ("a used-up body kept hidden", lambda: bodies_gui.keep_used_up_hidden(name), bodies, "keep_hidden"),
        ("the looks", lambda: appearance_ui._opened(name), appearance, "adopt_default"),
        ("the linked designs", lambda: design_insert._refresh_later(name), design_insert, "linked_components"),
        ("an older version's steps", lambda: upgrade._later(name), upgrade, "after_open"),
        ("the rebuild's body", lambda: rebuild._resume_later(name), rebuild, "active_references"),
    ):
        done, looked = _waits(start, module, probe)
        h.check("%s: done once the design is read" % what, done > 0, "gave up after %d looks" % looked)


h.run("slow_open_finishes", [design, finishes], paced_by="state")
