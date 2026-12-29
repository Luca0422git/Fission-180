# SPDX-License-Identifier: LGPL-2.1-or-later
"""The graphics card keeps each solid body's picture (draw_cache): the view must look exactly as
without it. A small assembly (a plate, eight posts in a moved component, a see-through cover, a
sphere) is drawn both ways, in the same view, and the pictures are compared pixel by pixel:

  A  as it opens              B  turned
  C  a post selected          D  a colour changed
  E  a post made longer       F  the cover solid, then see-through again
  G  another component active (the posts dimmed)
  H  cut by a Section Analysis
and with all effects of Display Settings on (they draw the bodies a second and third time).

Kept are the solid bodies only: not the cover, not a dimmed post, nothing while a section cuts.

  J  on a headset or phone (draw_cache._tight) as much is kept as there is room for: the same picture; what
     is hidden, a design that is closed and turning it off make room again."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h

V = App.Vector
st = {}


def cache():
    from fission180 import draw_cache

    return draw_cache


def on():
    from pivy import coin

    return {
        o.Name
        for o in cache().drawn(App.ActiveDocument)
        if o.ViewObject.RootNode.renderCaching.getValue() == coin.SoSeparator.ON
    }


def picture():
    gl = h.gl_widget()
    p = gl.mapToGlobal(gl.rect().topLeft())
    for _i in range(3):
        h.view_drawn()  # (made in the first, used in the next ones)
    return (
        QtWidgets.QApplication.primaryScreen()
        .grabWindow(0, p.x(), p.y(), gl.width(), gl.height() - 60)
        .toImage()
    )


def same(name):
    """The view with the bodies kept, and drawn afresh: equal."""
    cache().set_roots(App.ActiveDocument)
    kept = picture()
    cache()._STATE["on"] = False
    try:
        cache().set_roots(App.ActiveDocument)
        h.check("%s: nothing is kept when it is off" % name, not on(), on())
        plain = picture()
    finally:
        cache()._STATE["on"] = True
        cache().set_roots(App.ActiveDocument)
    wrong = 0
    if kept != plain:
        for y in range(0, kept.height(), 2):
            for x in range(0, kept.width(), 2):
                a, b = kept.pixelColor(x, y), plain.pixelColor(x, y)
                if abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue()) > 9:
                    wrong += 1
    h.check("%s: the picture is the same" % name, wrong == 0, "%d of the pixels looked at differ" % wrong)


def parts():
    from fission180 import components

    doc = App.newDocument("Kept")
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length, plate.Width, plate.Height = 80, 60, 6
    holder = components.new_component(doc, "Posts")
    for i in range(8):
        post = doc.addObject("Part::Cylinder", "Post%d" % i)
        post.Radius, post.Height = 4, 20 + i
        post.Placement.Base = V(10 + 18 * (i % 4), 12 + 30 * (i // 4), 0)
        holder.addObject(post)
    holder.Placement.Base = V(0, 0, 6)
    st["holder"] = holder.Name
    st["other"] = components.new_component(doc, "Other").Name
    cover = doc.addObject("Part::Box", "Cover")
    cover.Length, cover.Width, cover.Height = 30, 60, 40
    cover.ViewObject.Transparency = 60
    ball = doc.addObject("Part::Sphere", "Ball")
    ball.Radius = 9
    ball.Placement.Base = V(70, 30, 45)
    ball.ViewObject.ShapeColor = (0.8, 0.6, 0.1)
    doc.recompute()
    h.fit()


SOLID = {"Plate", "Ball"} | {"Post%d" % i for i in range(8)}
parts.done = lambda: on() == SOLID
parts.done_what = "the solid bodies, not the see-through one, to be kept"


def a_open():
    same("A as it opens")
    h.shot("A")


def b_turned():
    h.view().setCameraOrientation(App.Rotation(V(0.3, 0.2, 1), 140).multiply(h.view().getCameraOrientation()))
    h.fit(iso=False)
    same("B turned")


def c_selected():
    Gui.Selection.addSelection(App.ActiveDocument.Name, "Post1", "Face1")
    Gui.Selection.addSelection(App.ActiveDocument.Name, "Ball")
    same("C selected")
    Gui.Selection.clearSelection()
    same("C selected and cleared")


def d_colour():
    App.ActiveDocument.Post2.ViewObject.ShapeColor = (0.1, 0.7, 0.2)
    same("D a colour changed")


def e_longer():
    App.ActiveDocument.Post3.Height = 34
    App.ActiveDocument.recompute()
    same("E a post made longer")


def f_cover():
    App.ActiveDocument.Cover.ViewObject.Transparency = 0
    same("F the cover solid")
    App.ActiveDocument.Cover.ViewObject.Transparency = 60
    # (nobody told the cache: still kept, a see-through body must be drawn right all the same)
    h.check("F still kept for the moment", "Cover" in on(), on())
    kept = picture()
    cache().set_roots(App.ActiveDocument)
    h.check("F then not any more", "Cover" not in on(), on())
    h.check("F the same picture either way", kept == picture())


def g_active():
    from fission180 import component_look, components

    doc = App.ActiveDocument
    components.set_active(doc.getObject(st["other"]), doc)
    component_look.update(doc)


g_active.done = lambda: on() == {"Plate", "Ball"} or on() == set()
g_active.done_what = "the dimmed posts not to be kept"


def g_look():
    from fission180 import component_look, components

    same("G another component active")
    components.set_active(None, App.ActiveDocument)
    component_look.update(App.ActiveDocument)


g_look.done = lambda: on() == SOLID
g_look.done_what = "all solid bodies to be kept again"


def h_effects():
    from fission180 import display_ui

    for name in ("ObjectShadow", "AmbientOcclusion", "GroundPlane", "GroundReflection"):
        display_ui.put(name, True)
    display_ui.apply_all()


def h_effects_look():
    same("with all effects")
    from fission180 import display_ui

    display_ui.reset()


def i_section():
    from fission180 import section, section_ui

    doc = App.ActiveDocument
    cut = section.make(doc, (doc.Plate, "Face6"), {"distance": 10.0})
    section_ui.make_view(cut)
    doc.recompute()
    st["cut"] = cut.Name


i_section.done = lambda: on() == set()
i_section.done_what = "nothing to be kept while a section cuts"


def i_look():
    h.shot("H-section")
    App.ActiveDocument.removeObject(st["cut"])
    App.ActiveDocument.recompute()


i_look.done = lambda: on() == SOLID
i_look.done_what = "the bodies to be kept again without the section"



def j_headset():
    dc, doc = cache(), App.ActiveDocument
    tight, most = dc._tight, dc.ALL
    count = {o.Name: dc._triangles(o) for o in dc.drawn(doc) if o.Name in SOLID}
    try:
        dc._tight = lambda: True
        same("J on a headset")
        h.check("J all solid bodies are kept there too", on() == SOLID, on())
        h.check("J their triangles are counted", dc._KEPT == {doc.Name: count}, (dc._KEPT, count))
        dc.ALL = sum(count.values()) - 1
        same("J with too little room")
        left = SOLID - on()
        h.check("J one of them has no room", len(left) == 1, left)
        doc.Ball.ViewObject.Visibility = False
        dc.set_roots(doc, left)
        h.check("J a hidden body makes room for it", on() == SOLID - {"Ball"}, on())
        doc.Ball.ViewObject.Visibility = True
        dc.set_roots(doc, {"Ball"})
        h.check("J ... which is then not there any more", on() == SOLID - {"Ball"}, on())
        other = App.newDocument("OtherKept")
        other.addObject("Part::Box", "Box")
        other.recompute()
        dc.ALL = sum(count.values()) + 11
        dc.set_roots(doc)
        dc.set_roots(other)
        h.check("J another design has what is left", dc._KEPT.get(other.Name) == {}, dc._KEPT)
        dc.ALL += 1
        dc.set_roots(other)
        h.check("J ... if it is enough", dc._KEPT.get(other.Name) == {"Box": 12}, dc._KEPT)
        App.closeDocument(other.Name)
        h.check("J closed, it takes none", list(dc._KEPT) == [doc.Name], dc._KEPT)
    finally:
        dc._tight, dc.ALL = tight, most
        dc._KEPT.clear()
        App.setActiveDocument(doc.Name)
        Gui.ActiveDocument = Gui.getDocument(doc.Name)
        dc.set_roots(doc)
    h.check("J a PC keeps them all", on() == SOLID and not dc._KEPT, (on(), dc._KEPT))


h.run(
    "draw_cache_pictures",
    [
        parts,
        a_open,
        b_turned,
        c_selected,
        d_colour,
        e_longer,
        f_cover,
        g_active,
        g_look,
        h_effects,
        h_effects_look,
        i_section,
        i_look,
        j_headset,
    ],
    paced_by="state",
)
