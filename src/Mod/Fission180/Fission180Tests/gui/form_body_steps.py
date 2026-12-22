# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a person does with a form's body once it is finished, with real clicks: a fillet on an edge, a
sketch cut out of it, a file for the printer, the form opened again from the timeline, a face pulled,
and the steps after it following. Used by the scenarios form_body_*."""

import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

V = App.Vector


def look_from(name):
    """The view turned (what the view cube does) and the whole design in it."""
    if name == "below":  # (the cube's corner between front, right and bottom)
        back = V(1, -1, -0.8).normalize()
        across = V(0, 0, 1).cross(back).normalize()
        h.view().setCameraOrientation(App.Rotation(across, back.cross(across), back, "ZXY").Q)
    else:
        getattr(h.view(), name)()
    h.fit(iso=False)


def clean():
    """Nothing picked, the design seen from the home corner."""
    f.session().clear()
    h.fit()


def solid():
    """The form's body, as it is after all its steps."""
    return f.steps_made()[0].getParentGeoFeatureGroup()


def wrong_steps():
    """Steps with an error or a warning."""
    from fission180 import form

    return [
        (o.Label, form.problem(o), o.getStatusString())
        for o in App.ActiveDocument.Objects
        if "Invalid" in o.State or "Error" in o.State or form.problem(o)
    ]


def nearest_edge(where):
    """The place on the body's edges nearest to a place (a flat face's rim is one edge all round)."""
    import Part

    found = [e.distToShape(Part.Vertex(*where)) for e in solid().Shape.Edges]
    return min(found, key=lambda one: one[0])[1][0][0]


def after(name, edge, radius, rect, depth, pull, view="viewIsometric", hole=None):
    """Steps: Finish Form; a fillet of `radius` on the edge nearest to `edge`; a rectangle (x0, y0,
    x1, y1) on the XY plane cut `depth` deep; 3D Print to a file; the form again from the timeline,
    `pull(keep)` in it (the cage's own steps), Finish Form."""
    keep = {}

    def finish():
        h.ribbon("Finish Form")

    def finished():
        h.check("one solid", len(f.steps_made()) == 1 and solid().Shape.isValid()
                and len(solid().Shape.Solids) == 1, wrong_steps())  # fmt: skip
        keep["form"] = solid().Shape.Volume
        h.fit()
        h.shot("finished")

    def fillet():
        look_from(view)
        Gui.Selection.clearSelection()
        h.ribbon("Fillet")

    def fillet_pick():
        h.click_edge(nearest_edge(edge))

    def fillet_type():
        panel = b.blend_panel()
        h.check("an edge picked", panel is not None and len(panel.refs) == 1, panel and panel.refs)
        b.type_into(b.task_spinboxes()[0], "%g" % radius)

    def fillet_ok():
        h.caught_up(b.blend_panel())
        h.shot("fillet")
        h.task_button("OK")

    def filleted():
        keep["fillet"] = solid().Shape.Volume
        h.check("rounded", solid().Shape.isValid() and abs(keep["fillet"] - keep["form"]) > 0.05,
                (keep["form"], keep["fillet"]))  # fmt: skip
        h.check("nothing wrong after the fillet", not wrong_steps(), wrong_steps())

    def sketch():
        h.fit()
        h.ribbon("Create Sketch")

    def sketch_plane():
        from Fission180Tests.gui import plane_input

        plane_input.click_square("XY_Plane")

    def draw():
        sk = h.in_sketch()
        if h.check("a sketch on XY", sk is not None):
            h.draw_rectangle(sk, *rect)

    def draw_done():
        h.ribbon("Finish Sketch")

    def cut():
        h.fit()
        h.press("e")

    def cut_values():
        panel = b.active_panel()
        b.type_into(panel.distance.widget, "%g" % depth)
        b.choose(panel.operation, "Cut")

    def cut_ok():
        h.caught_up(b.active_panel())
        h.shot("cut")
        h.task_button("OK")

    def cut_made():
        keep["cut"] = solid().Shape.Volume
        h.check("cut out", solid().Shape.isValid() and keep["cut"] < keep["fillet"] - 1,
                (keep["fillet"], keep["cut"]))  # fmt: skip
        h.check("nothing wrong after the cut", not wrong_steps(), wrong_steps())
        h.fit()
        h.shot("cut_made")

    def print_open():
        keep["file"] = os.path.join(i.OUT, name + ".3mf")
        os.makedirs(i.OUT, exist_ok=True)
        if os.path.exists(keep["file"]):
            os.remove(keep["file"])
        i.record_exports(save_path=keep["file"])
        i.ribbon_tab("UTILITIES")
        h.ribbon("3D Print")

    def print_ok():
        from fission180 import export_ui

        d = export_ui.PrintDialog.last
        if h.check("3D Print dialog", d is not None and d.isVisible()):
            b.choose(d.send_to, "Save file only")
            i.dialog_button(d, "OK")

    def printed():
        if h.check("a file for the printer", os.path.isfile(keep["file"])):
            volume, facets, closed = i.read_mesh_volume(keep["file"])
            h.check("watertight, the body's volume", closed and abs(volume / keep["cut"] - 1) < 0.01,
                    (volume, keep["cut"], facets, closed))  # fmt: skip
        i.ribbon_tab("SOLID")

    def again():
        s.timeline_double_click(f.steps_made()[0])

    def again_open():
        h.check("the form is open again", f.session() is not None and f.tab() == ("form", ["form"]))
        keep["cage"] = f.cage().to_text()
        f.session().clear()
        h.fit()
        h.ribbon("Edit Form")

    def pulled():
        h.check("another cage", f.cage().to_text() != keep["cage"])
        h.shot("pulled_again")
        h.task_button("OK")

    def followed():
        now = solid().Shape
        h.check("closed again", f.session() is None and len(f.steps_made()) == 1)
        h.check("the body followed", abs(now.Volume - keep["cut"]) > 5, (keep["cut"], now.Volume))
        h.check("still one good solid", now.isValid() and len(now.Solids) == 1, len(now.Solids))
        h.check("fillet and cut are still there, nothing wrong", not wrong_steps()
                and now.Volume < f.steps_made()[0].Shape.Volume - 1, wrong_steps())  # fmt: skip
        h.fit()
        h.shot("followed")
        b.no_popups(name)

    steps = [finish, finished, fillet, fillet_pick, fillet_type, fillet_ok, filleted, sketch, sketch_plane,
             draw, draw_done, cut, cut_values, cut_ok, cut_made, print_open, print_ok, printed, again,
             again_open, *pull, pulled, finish, followed]  # fmt: skip
    return steps
