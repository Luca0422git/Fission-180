# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design saved before patterns had a mapping version keeps its look exactly
(Fission180Tests/fixtures/before_mapping2_looks.FCStd, made by make_before_mapping2.py on
develop 1d2b2360: Oak with a typed Offset U 7.5, Offset V -3, Rotation 25, Scale 80 and a carbon
face; leather turned 15 with Planar X, offsets -4 / 6.5, Rotation -40, Scale 120).

  A  Open it: both bodies' patterns are drawn exactly where that code drew them (the same
     texture coordinates), and their looks stay unmarked (the first arithmetic).
  B  A new body in it, Oak dropped on it: it takes today's arithmetic (marked).
  C  Texture Map Controls on the old leather body, Scale typed: from that change on it is
     drawn with today's arithmetic (marked); the untouched oak body still as it was.
  D  Save, close, reopen: the oak body still exactly as in the old file.
"""

import json
import os
import shutil

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import looks_steps as k

V = App.Vector
HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "..", "..", "fixtures")
state = {}


def by_name(name):
    obj = App.ActiveDocument.getObject(name) if App.ActiveDocument else None
    return obj


def data(name):
    from fission180 import appearance

    return appearance.get(by_name(name))


def same(name):
    """(identical, how far off at most) of a body's drawn texture coordinates and the old
    code's."""
    now = sorted(k.pattern_uvs(by_name(name).Tip))
    want = sorted(tuple(p) for p in state["want"][name])
    if len(now) != len(want):
        return False, ("count", len(now), len(want))
    off = max(max(abs(a[0] - b[0]), abs(a[1] - b[1])) for a, b in zip(now, want))
    return off < 1e-5, off


def a_open():
    import FreeCADGui as Gui

    Gui.activateWorkbench("Fission180Workbench")
    with open(os.path.join(FIXTURES, "before_mapping2_looks.json")) as handle:
        state["want"] = json.load(handle)
    path = os.path.join(h.OUT_DIR, "before_mapping2_looks.FCStd")
    shutil.copyfile(os.path.join(FIXTURES, "before_mapping2_looks.FCStd"), path)
    state["path"] = path
    App.openDocument(path)
    h.fit()


def a_same():
    for name in ("Body", "Body001"):
        ok, off = same(name)
        h.check("%s drawn exactly as the old code drew it" % name, ok, off)
        h.check("%s stays unmarked (the first arithmetic)" % name, "mapping" not in data(name), data(name).get("mapping"))
    h.click_empty()
    h.shot("A-old-design")


def b_new_body_steps():
    return s.box_steps("box3", (0, 50, 30, 70), 8, V(6, 44, 0), new_body=True)


def b_open():
    h.fit()
    h.click_empty()
    k.open_appearance()


def b_drop():
    state["new"] = s.bodies()[-1].Name
    k.drop_look("Oak", V(15, 60, 8))


def b_ok():
    h.task_button("OK")


def b_marked():
    from fission180 import appearance_mapping

    h.check("the new body takes today's arithmetic", data(state["new"]).get("mapping") == appearance_mapping.VERSION, data(state["new"]))
    ok, _off = same("Body")
    h.check("the old oak body still as it was", ok)


def c_open():
    h.click_empty()
    s.menu("MODIFY", "Texture Map Controls")


def c_click():
    h.click(V(75, 10, 15))


def c_scale():
    p = s.panel()
    if h.check("Texture Map Controls on the leather body", p is not None and getattr(p, "body", None) is by_name("Body001")):
        k.type_field(p.scale, "60")


def c_ok():
    h.task_button("OK")


def c_marked():
    from fission180 import appearance_mapping

    d = data("Body001")
    h.check("changed: today's arithmetic", d.get("mapping") == appearance_mapping.VERSION and d["map"].get("scale") == 60.0, d)
    ok, _off = same("Body")
    h.check("the untouched oak body still as it was", ok)


def d_save():
    App.ActiveDocument.save()
    App.closeDocument(App.ActiveDocument.Name)


def d_reopen():
    App.openDocument(state["path"])
    h.fit()


def d_same():
    ok, off = same("Body")
    h.check("reopened: the oak body exactly as in the old file", ok, off)
    h.check("still unmarked", "mapping" not in data("Body"))


h.run(
    "appearance_texture_old_designs",
    [a_open, a_same]
    + b_new_body_steps()
    + [b_open, b_drop, b_ok, b_marked, c_open, c_click, c_scale, c_ok, c_marked, d_save, d_reopen, d_same],
    paced_by="state",
)
