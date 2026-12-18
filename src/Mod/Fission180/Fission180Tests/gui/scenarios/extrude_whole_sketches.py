# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude without a taper: sketches whose loops share a side, extruded together, build the
solid of their areas (Fusion: touching profiles are one region). Until 2026-12-17 two whole
sketches side by side (a design step's more_profiles) went into FreeCAD's Pad / Pocket as one
face whose outline ran up the shared side and back down: a Pad of 10 faces that
OpenCASCADE's check calls self-intersecting, a Pocket that cut nothing, an L of three sketches
14 faces. Now their binder keeps each sketch's lines and the Pad / Pocket get proper faces.

  W1  Two sketches (10 x 10 and 15 x 10 beside it) clicked in the browser (Ctrl for the
      second), E, 10 mm, OK: a 25 x 10 x 10 block, 2500 mm3, 6 faces, check clean.
  W2  A 40 x 40 x 10 box and two such sketches on its top, cut 4 deep by a design step
      (more_profiles, whole sketches): 15000 mm3 left, 11 faces, check clean.
  W3  An L of three sketches extruded 10 by a design step: 3500 mm3, 8 faces, check clean.
  W4  W3's extrude double-clicked in the timeline: 12 typed, OK: 4200 mm3, 8 faces.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as b
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import draft_perf_parts as parts
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

S = {}
TWO = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]},
    {"op": "sketch", "id": "s2", "plane": "XY", "geometry": [{"rect": [10, 0, 25, 10]}]},
]
POCKET = [
    {"op": "sketch", "id": "b1", "plane": "XY", "geometry": [{"rect": [-10, -10, 30, 30]}]},
    {"op": "extrude", "id": "e1", "profile": "b1", "distance": 10},
    {
        "op": "sketch",
        "id": "s1",
        "plane": "XY",
        "offset": 10,
        "geometry": [{"rect": [0, 0, 10, 10]}],
    },
    {
        "op": "sketch",
        "id": "s2",
        "plane": "XY",
        "offset": 10,
        "geometry": [{"rect": [10, 0, 25, 10]}],
    },
    {
        "op": "extrude",
        "id": "c1",
        "profile": "s1",
        "more_profiles": ["s2"],
        "distance": 4,
        "flip": True,
        "operation": "cut",
    },
]
ELL = TWO + [
    {"op": "sketch", "id": "s3", "plane": "XY", "geometry": [{"rect": [0, 10, 10, 20]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "more_profiles": ["s2", "s3"], "distance": 10},
]


def panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def checked(shape):
    try:
        shape.check(True)
        return True
    except Exception:
        return False


def solid_is(label, shape, volume, faces):
    if not h.check("%s: a solid" % label, shape is not None and not shape.isNull()):
        return
    h.check(
        "%s: %g mm3, %d faces" % (label, volume, faces),
        abs(shape.Volume - volume) < 1e-6 * volume and len(shape.Faces) == faces,
        (shape.Volume, len(shape.Faces)),
    )
    h.check("%s: OpenCASCADE's check finds nothing" % label, checked(shape))


def fresh(name, steps):
    for doc in list(App.listDocuments()):
        try:
            App.closeDocument(doc)
        except Exception:
            pass
    doc = App.newDocument(name)
    error = ""
    builder = None
    try:
        builder = parts.build(doc, steps)
    except Exception as exc:
        error = str(exc)
    S["doc"], S["builder"] = doc, builder
    h.fit()
    return error


def step_object(key):
    builder = S.get("builder")
    return builder.objects.get(key) if builder is not None else None


# -- W1: picked in the browser ---------------------------------------------------------------
def build_two():
    h.check("W1: the sketches are made", not fresh("WholeSketches", TWO))
    Gui.Selection.clearSelection()


def pick_in_browser():
    sketches = [step_object("s1"), step_object("s2")]
    if not h.check("W1: two sketches", all(s is not None for s in sketches)):
        return
    b.click_browser_row(sketches[0].Label)
    b.click_browser_row(sketches[1].Label, QtCore.Qt.ControlModifier)


pick_in_browser.done = lambda: len(Gui.Selection.getSelection()) == 2
pick_in_browser.done_what = "both sketches selected in the browser"


def press_e():
    h.press("e")


press_e.done = lambda: panel() is not None
press_e.done_what = "the Extrude dialog is open"


def set_distance():
    p = panel()
    names = sorted({obj.Name for obj, _sub in p.profiles}) if p is not None else []
    h.check("W1: both sketches are the profile", len(names) == 2, p and p.profiles)
    ui.type_into(p.distance.widget, "10")


set_distance.done = lambda: (
    panel() is not None
    and panel().target is not None
    and abs(panel().target.Shape.BoundBox.ZLength - 10.0) < 1e-6
)
set_distance.done_what = "the extrusion is 10 high"


def ok_two():
    p = panel()
    S["target"] = p.target if p is not None else None
    h.task_button("OK")


def made_two():
    h.check("W1: OK closed it", panel() is None and not Gui.Control.activeDialog())
    target = S.get("target")
    solid_is("W1", target.Shape if target is not None else None, 2500.0, 6)


# -- W2, W3: design steps with whole sketches ------------------------------------------------
def pocket():
    error = fresh("WholeSketchesPocket", POCKET)
    h.check("W2: the design steps build", not error, error)
    cut = step_object("c1")
    body = cut.getParentGeoFeatureGroup() if cut is not None else None
    solid_is("W2", body.Shape if body is not None else None, 15000.0, 11)


def ell():
    error = fresh("WholeSketchesL", ELL)
    h.check("W3: the design steps build", not error, error)
    feat = step_object("e1")
    S["ell"] = feat
    solid_is("W3", feat.Shape if feat is not None else None, 3500.0, 8)


def edit_ell():
    feat = S.get("ell")
    titles = [i.display for i in t.tl().items() if feat is not None and i.name == feat.Name]
    if h.check("W4: the extrude is in the timeline", bool(titles), t.titles()):
        t.double_click(titles[0])


edit_ell.done = lambda: panel() is not None and panel().target is not None
edit_ell.done_what = "the extrude is open for editing"


def type_twelve():
    p = panel()
    h.check("W4: no red message", not p.message.text().startswith("⚠"), p.message.text())
    ui.type_into(p.distance.widget, "12")


type_twelve.done = lambda: (
    panel() is not None
    and panel().target is not None
    and abs(panel().target.Shape.BoundBox.ZLength - 12.0) < 1e-6
)
type_twelve.done_what = "the extrusion is 12 high"


def ok_ell():
    p = panel()
    S["target"] = p.target if p is not None else None
    h.task_button("OK")


def made_ell():
    h.check("W4: OK closed it", panel() is None and not Gui.Control.activeDialog())
    target = S.get("target")
    solid_is("W4", target.Shape if target is not None else None, 4200.0, 8)


h.run(
    "extrude_whole_sketches",
    [
        build_two,
        pick_in_browser,
        press_e,
        set_distance,
        ok_two,
        made_two,
        pocket,
        ell,
        edit_ell,
        type_twelve,
        ok_ell,
        made_ell,
    ],
    paced_by="state",
)
