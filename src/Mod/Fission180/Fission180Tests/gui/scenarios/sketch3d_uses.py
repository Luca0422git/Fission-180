# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D curves held by dimensions as a pipe's path, a sweep's path and a loft's rail, and what
was built on them following an edit of the sketch (gap G-63), real input only.

The sketch: up 30 from the origin, 20 along X, rounded by a fillet of 6: a path of
30 - 6 + 20 - 6 + 3 pi = 38 + 3 pi mm.

  A  CREATE > Pipe, a click on the 3D line: the path is the whole chain; Section Size 4, OK:
     a rod of pi 2^2 times the path
  B  the sketch opened from the timeline; a double-click on the 30: 40; Finish Sketch: the rod
     is 10 longer
  C  Ctrl+Z, Ctrl+Y of that edit with the sketch closed: the rod goes with it
  D  a Sweep of a circle along the same path in another body (the steps under the dialog)
  E  a loft between two circles with a 3D line as its rail: it follows the rail's end
"""

import math

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import primitive_input as pi
from Fission180Tests.gui import sketch3d_steps as t3
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

s = st.s
V = App.Vector
PATH = 38 + 3 * math.pi


def setup():
    from fission180 import sketch3d_constrain as con
    from fission180.sketch3d_solve_core import Constraint

    t3.look(110.0, V(10, 0, 15))
    t3.three_d_on()
    t3.drawn([((0, 0, 0), (0, 0, 30)), ((0, 0, 30), (20, 0, 30))])
    obj = t3.curves()
    doc = App.ActiveDocument
    doc.openTransaction("hold")
    for kind, *refs in (("parallel", "l0", "Z"), ("parallel", "l1", "X"),
                        ("length", "p0", "p1"), ("length", "p1", "p2")):
        con.add(obj, Constraint(kind, refs))
    con.fillet(obj, 1, 6.0)
    doc.commitTransaction()
    t3.layer().changed()


def a_finish():
    h.shot("A-sketch")
    h.ribbon("Finish Sketch")


def a_pipe():
    h.check("A the path is as long as worked out", abs(t3.curves().Shape.Length - PATH) < 1e-6,
            t3.curves().Shape.Length)
    pi.menu("Pipe")


def pipe_panel():
    from fission180 import pipe_ui

    p = pipe_ui.PipePanel.last
    return p if p is not None and not p._closed else None


def a_path():
    h.check("A clicked the 3D line", h.click_edge(V(0, 0, 12)))


def a_size():
    p = pipe_panel()
    h.check("A the whole chain is the path", p is not None and len(p.path) == 3, p and p.path)
    if p is not None:
        si.type_into(p.size.widget, "4", enter=False)


def a_ok():
    h.task_button("OK")


def rod(length):
    """A rod of radius 2 along the path (its corner is round: area times length)."""
    return math.pi * 4 * length


def a_check():
    v = h.solid_volume()
    h.check("A the rod", abs(v - rod(PATH)) < 1e-3 * v, (v, rod(PATH)))
    si.timeline_double_click("Sketch 1")


def b_open():
    h.check("B the sketch is open", h.in_sketch() is not None)
    number = [n for n, c in enumerate(t3.cons()) if "|Length1" in c][0]
    si.double_click_widget(h.gl_widget(), t3.mark_pixel(number))


def b_type():
    st.keys("40\n")


def b_finish():
    h.check("B 40", t3.value("Length1") == 40, t3.cons())
    h.ribbon("Finish Sketch")


def b_check():
    v = h.solid_volume()
    h.check("B the rod is 10 longer", abs(v - rod(PATH + 10)) < 1e-3 * v, (v, rod(PATH + 10)))
    h.shot("B-longer")
    st.undo()


def c_undone():
    v = h.solid_volume()
    h.check("C Ctrl+Z: as before", abs(v - rod(PATH)) < 1e-3 * v, (v, t3.value("Length1")))
    if h.in_sketch() is not None:
        h.ribbon("Finish Sketch")


def c_redo():
    st.redo()


def c_redone():
    v = h.solid_volume()
    h.check("C Ctrl+Y: longer again", abs(v - rod(PATH + 10)) < 1e-3 * v, (v, t3.value("Length1")))
    if h.in_sketch() is not None:
        h.ribbon("Finish Sketch")


def _circle(doc, body, name, z, r):
    import Part

    sk = doc.addObject("Sketcher::SketchObject", name)
    body.addObject(sk)
    sk.Placement.Base = V(0, 0, z)
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), r))
    return sk


def d_sweep():
    from fission180 import sweep

    doc = App.ActiveDocument
    body = doc.addObject("PartDesign::Body", "SweepBody")
    sk = _circle(doc, body, "SweepCircle", 0, 1)
    doc.recompute()
    refs = [(t3.curves(), "Edge%d" % (n + 1)) for n in range(3)]
    sweep.make([(sk, "")], refs, {})
    doc.recompute()
    v = body.Shape.Volume
    want = math.pi * t3.curves().Shape.Length
    h.check("D the sweep", abs(v - want) < 1e-3 * want, (v, want))
    con_value("Length2", "30")
    want = math.pi * t3.curves().Shape.Length
    h.check("D it follows the other length", abs(body.Shape.Volume - want) < 1e-3 * want,
            (body.Shape.Volume, want))


def con_value(name, text):
    from fission180 import sketch3d_constrain as con

    obj = t3.curves()
    n = [k for k, c in enumerate(con.constraints(obj)) if c.name == name][0]
    con.set_value(obj, n, text)
    App.ActiveDocument.recompute()


def e_loft():
    """A slanted 3D line as a rail: the loft from a circle to a smaller one, straight sides."""
    from fission180 import loft, sketch3d
    from fission180 import sketch3d_constrain as con
    from fission180.sketch3d_solve_core import Constraint

    doc = App.ActiveDocument
    body = doc.addObject("PartDesign::Body", "LoftBody")
    low = _circle(doc, body, "Low", 0, 10)
    high = _circle(doc, body, "High", 20, 6)
    guide = doc.addObject("Sketcher::SketchObject", "Guide")
    body.addObject(guide)
    doc.recompute()
    obj, _n = sketch3d.add_line(guide, (10, 0, 0), (6, 0, 20))
    con.add(obj, Constraint("fix", ["p0"]))
    con.add(obj, Constraint("distance", ["p1", "Z"]))
    feature = loft.make([(low, ""), (high, "")], {}, [(obj, "Edge1")])
    doc.recompute()
    want = math.pi * 20 / 3 * (100 + 60 + 36)  # a cone's frustum
    v = body.Shape.Volume
    h.check("E the loft along the 3D rail", feature.isValid() and abs(v - want) < 5e-3 * want, (v, want))


h.run(
    "sketch3d_uses",
    si.watched(
        st.start_steps("Sketch3DUses")
        + [
            setup, a_finish, a_pipe, a_path, a_size, a_ok, a_check, b_open, b_type, b_finish,
            b_check, c_undone, c_redo, c_redone, d_sweep, e_loft,
        ]
    ),
    paced_by="state",
)
