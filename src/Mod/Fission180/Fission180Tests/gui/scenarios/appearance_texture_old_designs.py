# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design saved before patterns had a mapping version keeps its look exactly
(Fission180Tests/fixtures/before_mapping2_looks.FCStd, made by make_before_mapping2.py on
develop 1d2b2360: Oak with a typed Offset U 7.5, Offset V -3, Rotation 25, Scale 80 and a carbon
face; leather turned 15 with Planar X, offsets -4 / 6.5, Rotation -40, Scale 120).

  A  Open it: both bodies' patterns are drawn exactly where that code drew them (the same
     texture coordinates), and their looks stay unmarked (the first arithmetic).
  B  A new body in it, Oak dropped on it: it takes today's arithmetic (marked).
  C  Texture Map Controls on the old leather body (Planar X): Scale 60, then 120 again: it is
     drawn with today's arithmetic from the first change (marked), and back at 120 its pattern
     lies exactly where the old code drew it (the map was converted, nothing jumped); the
     untouched oak body still as it was. OK.
  D  Appearance, Faces, "Leather, black" on the oak body's front face: the body takes today's
     arithmetic, and its carbon top (the side it shows most) does not move. OK.
  E  Save, close, reopen: the leather body exactly as in the old file, marked.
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
        h.check("Scale shows 120", abs(p.scale.value() - 120.0) < 1e-6, p.scale.value())
        k.type_field(p.scale, "60")


def c_back():
    from fission180 import appearance_mapping

    d = data("Body001")
    h.check("changed: today's arithmetic", d.get("mapping") == appearance_mapping.VERSION and d["map"].get("scale") == 60.0, d)
    k.type_field(s.panel().scale, "120")


def c_same():
    ok, off = same("Body001")
    h.check("back at 120: exactly where the old code drew it", ok, off)
    ok, _off = same("Body")
    h.check("the untouched oak body still as it was", ok)
    h.task_button("OK")


def d_open():
    from fission180 import appearance_draw

    want = [tuple(p) for p in state["want"]["Body"]]
    state["top_ok"] = lambda: all(
        any(abs(uv[0] - w[0]) < 1e-5 and abs(uv[1] - w[1]) < 1e-5 for w in want)
        for point, uv, layer, _a in appearance_draw.drawn_points(by_name("Body").Tip)
        if abs(point[2] - 10.0) < 1e-6 and layer == 0  # (the carbon: "carbon" < "wood_oak")
    )
    h.check("before: the carbon top as the old code drew it", state["top_ok"]())
    h.click_empty()
    k.open_appearance()


def d_faces():
    from Fission180Tests.gui import blend_steps as b

    b.choose(k.panel().apply_to, "Faces")


def d_drop():
    k.drop_look("Leather, black", V(20, 0, 5))


def d_ok():
    h.task_button("OK")


def d_kept():
    from fission180 import appearance_mapping

    h.check("the oak body takes today's arithmetic", data("Body").get("mapping") == appearance_mapping.VERSION, data("Body"))
    from fission180 import appearance

    h.check("its carbon top did not move", state["top_ok"](), appearance.get_map(by_name("Body")))


def e_save():
    App.ActiveDocument.save()
    App.closeDocument(App.ActiveDocument.Name)


def e_reopen():
    App.openDocument(state["path"])
    h.fit()


def e_same():
    from fission180 import appearance_mapping

    ok, off = same("Body001")
    h.check("reopened: the leather body exactly as in the old file", ok, off)
    h.check("marked", data("Body001").get("mapping") == appearance_mapping.VERSION)


h.run(
    "appearance_texture_old_designs",
    [a_open, a_same]
    + b_new_body_steps()
    + [b_open, b_drop, b_ok, b_marked, c_open, c_click, c_scale, c_back, c_same]
    + [d_open, d_faces, d_drop, d_ok, d_kept, e_save, e_reopen, e_same],
    paced_by="state",
)
