# SPDX-License-Identifier: LGPL-2.1-or-later
"""Deleting one automatically projected edge of a face deletes only that one, as in Fusion
(known issue until 0.1.0-beta.4.5.x: "deleting one automatically projected edge of a face
removes all of them"; sketch_auto_project.delete_projected, sketch_mode.delete_in_sketch).

A 40 x 30 x 10 block. Create Sketch on its top face: the face's four edges are projected
(Auto project). A line is drawn (L) from the projected corner (0, 0) (snapped: joined to it).

A  The bottom projected edge (y = 0) clicked and Del: it goes; the other three stay, each
   linked to its own edge; the line still starts on the corner, now joined to the left edge.
B  Ctrl+Z: the four are back (one step); Ctrl+Y: three again.
C  The right edge (x = 40) clicked and deleted with the ribbon's Delete (Fission180_Delete,
   what the marking menu and Modify > Delete run): only it goes, two stay.
D  Finish Sketch: they are not put back; the block made taller: the two stay, on the top
   face (still linked); saved, closed and opened: still two.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = {}
Z = 10.0


def g(x, y, z=None):
    return V(x, y, Z if z is None else z)


def doc():
    return App.ActiveDocument


def sketch():
    return doc().getObject(s["sk"])


def projected(sk=None):
    return list((sk or sketch()).ExternalGeo)[2:]


def lies_on(sk, x=None, y=None):
    """The projected lines along x = `x` or y = `y` (sketch coordinates)."""
    out = []
    for c in projected(sk):
        if c.TypeId != "Part::GeomLineSegment":
            continue
        a, b = c.StartPoint, c.EndPoint
        if x is not None and abs(a.x - x) < 1e-6 and abs(b.x - x) < 1e-6:
            out.append(c)
        if y is not None and abs(a.y - y) < 1e-6 and abs(b.y - y) < 1e-6:
            out.append(c)
    return out


def edge_links(sk):
    """The plain sub-element names the sketch's projected curves come from."""
    import Sketcher

    from fission180 import sketch_external as ext

    pad = doc().getObject("Extrude")
    out = []
    for c in projected(sk):
        ref = Sketcher.ExternalGeometryFacade(c).Ref
        out.append(ext.plain_sub(pad, ext._sub_of(ref, pad.Name)))
    return out


def selected():
    return sorted(
        n.rsplit(".", 1)[-1] for sel in Gui.Selection.getSelectionEx() for n in sel.SubElementNames
    )


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("ProjectedDeleteOne")
    body = d.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(d.getObject("XY_Plane"), "")]
    sk.MapMode = "FlatFace"
    h.draw_rectangle(sk, 0, 0, 40, 30)
    pad = body.newObject("PartDesign::Pad", "Extrude")
    pad.Profile = sk
    pad.Length = Z
    d.recompute()
    sk.Visibility = False
    h.fit()


def create_sketch():
    h.ribbon("Create Sketch")


def click_top():
    h.click(g(33, 24))


def ready():
    sk = h.in_sketch()
    s["sk"] = sk.Name if sk is not None else None
    h.check("sketch open on the top face", sk is not None)
    if sk is None:
        return
    st.s["sk"] = sk
    h.check("the face's four edges are projected (Auto project)", len(projected()) == 4)


def line_key():
    h.press("l")


def line_first():
    px = si.mm_per_pixel(sketch())
    st.click(V(2 * px, 1.5 * px, 0))  # 2.5 px off the projected corner (0, 0)


def line_second():
    st.click(V(12, 8, 0))


def line_made():
    st.esc()
    sk = sketch()
    h.check("a line drawn", len(sk.Geometry) == 1, len(sk.Geometry))
    line = sk.Geometry[0]
    h.check("...from the corner exactly", line.StartPoint.Length < 1e-9, line.StartPoint)
    joined = [
        c for c in sk.Constraints if c.Type == "Coincident" and c.First == 0 and c.Second < -2
    ]
    h.check("...joined to the projected corner", len(joined) == 1, [c.Type for c in sk.Constraints])


def corner_joined(sk):
    """The line's start is joined (Coincident) to a projected curve's end that lies at the
    corner: (True, which projected curve)."""
    for c in sk.Constraints:
        if c.Type == "Coincident" and c.First == 0 and c.Second < -2:
            curve = list(sk.ExternalGeo)[-c.Second - 1]
            at = curve.StartPoint if int(c.SecondPos) == 1 else curve.EndPoint
            return at.Length < 1e-6, curve
    return False, None


# -- A --------------------------------------------------------------------------------------
def a_select():
    Gui.Selection.clearSelection()
    st.click(V(25, 0, 0))


def a_selected():
    names = selected()
    h.check(
        "A one projected edge selected",
        len(names) == 1 and names[0].startswith("ExternalEdge"),
        names,
    )


def a_delete():
    h.press(QtCore.Qt.Key_Delete)


def a_deleted():
    sk = sketch()
    h.check("A Del: three projected edges stay", len(projected()) == 3, len(projected()))
    h.check("A ...the bottom one (y = 0) is gone", lies_on(sk, y=0.0) == [])
    h.check(
        "A ...the other three are there",
        len(lies_on(sk, y=30.0)) == 1
        and len(lies_on(sk, x=0.0)) == 1
        and len(lies_on(sk, x=40.0)) == 1,
    )
    links = edge_links(sk)
    h.check(
        "A ...each linked to its own edge of the block",
        all(name.startswith("Edge") for name in links) and len(set(links)) == 3,
        links,
    )
    ok, curve = corner_joined(sk)
    h.check(
        "A the line still starts on the corner, joined to the left edge",
        ok
        and curve is not None
        and abs(curve.StartPoint.x) < 1e-6
        and abs(curve.EndPoint.x) < 1e-6,
        [(c.Type, c.First, c.Second) for c in sk.Constraints],
    )
    st.sketch_ok("A")


# -- B --------------------------------------------------------------------------------------
def b_undo():
    st.undo()


def b_undone():
    sk = sketch()
    h.check("B Ctrl+Z: the four are back", len(projected()) == 4, len(projected()))
    links = edge_links(sk)
    h.check("B ...from the face, as before", all(n.startswith("Face") for n in links), links)
    h.check("B ...the line on the corner", corner_joined(sk)[0])


def b_redo():
    st.redo()


def b_redone():
    h.check("B Ctrl+Y: three again", len(projected()) == 3, len(projected()))


# -- C --------------------------------------------------------------------------------------
def c_select():
    Gui.Selection.clearSelection()
    st.click(V(40, 15, 0))


def c_delete():
    h.check("C one projected edge selected", len(selected()) == 1, selected())
    Gui.runCommand("Fission180_Delete")  # (the ribbon's / the marking menu's Delete)


def c_deleted():
    sk = sketch()
    h.check("C two stay", len(projected()) == 2, len(projected()))
    h.check("C ...the right one (x = 40) is gone", lies_on(sk, x=40.0) == [])
    h.check(
        "C ...the top and left ones stay",
        len(lies_on(sk, y=30.0)) == 1 and len(lies_on(sk, x=0.0)) == 1,
    )
    st.sketch_ok("C")


# -- D --------------------------------------------------------------------------------------
def d_finish():
    h.ribbon("Finish Sketch")


def d_finished():
    h.check("D left the sketch", h.in_sketch() is None)
    h.check("D Finish Sketch did not put them back", len(projected()) == 2, len(projected()))


def d_taller():
    pad = doc().getObject("Extrude")
    doc().openTransaction("taller")
    pad.Length = 12
    doc().commitTransaction()
    doc().recompute()


def d_taller_check():
    sk = sketch()
    h.check("D a taller block: still two", len(projected()) == 2, len(projected()))
    h.check(
        "D ...the sketch is on the top face", abs(sk.Placement.Base.z - 12) < 1e-6, sk.Placement
    )
    h.check(
        "D ...the top and left ones stay",
        len(lies_on(sk, y=30.0)) == 1 and len(lies_on(sk, x=0.0)) == 1,
    )


def d_save():
    path = os.path.join(tempfile.mkdtemp(prefix="f180-projected-one-"), "projected.FCStd")
    s["path"] = path
    doc().saveAs(path)
    App.closeDocument(doc().Name)


def d_reopen():
    App.openDocument(s["path"])


d_reopen.done = (
    lambda: App.ActiveDocument is not None and App.ActiveDocument.getObject("Extrude") is not None
)
d_reopen.done_what = "the saved design is open"


def d_reopened():
    doc().recompute()
    h.check("D saved and opened: still two", len(projected()) == 2, len(projected()))


h.run(
    "sketch_projected_delete_one",
    si.watched(
        [
            new_design,
            create_sketch,
            click_top,
            ready,
            line_key,
            line_first,
            line_second,
            line_made,
            a_select,
            a_selected,
            a_delete,
            a_deleted,
            b_undo,
            b_undone,
            b_redo,
            b_redone,
            c_select,
            c_delete,
            c_deleted,
            d_finish,
            d_finished,
            d_taller,
            d_taller_check,
            d_save,
            d_reopen,
            d_reopened,
        ]
    ),
    paced_by="state",
)
