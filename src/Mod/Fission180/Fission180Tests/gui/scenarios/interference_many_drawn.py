# SPDX-License-Identifier: LGPL-2.1-or-later
"""Many overlaps are drawn while the window lives (2026-12-29: it stood still for minutes after the list was there).

A comb of plates crosses a comb of bars. With no time given at once: the list is there first, the red overlaps
follow, all of them; Cancel in the middle of the drawing ends it and leaves nothing. A thin curved overlap is not
drawn with a hundred times too many triangles. A body with a red step is named in the dialog."""

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plastic_steps

V = App.Vector
S = {}
COUNT = 12


def comb(doc, name, along):
    parts = []
    for i in range(COUNT):
        size = (2, 100, 10) if along else (100, 2, 10)
        parts.append(Part.makeBox(*size, V(8 * i, -2, 0) if along else V(-2, 8 * i, 5)))
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.Compound(parts)
    return obj


def design():
    doc = App.newDocument("Combs")
    S["two"] = [comb(doc, "Plates", True), comb(doc, "Bars", False)]
    doc.recompute()


def view():
    return S["panel"].target.ViewObject.Proxy


def drawn():
    """(triangles drawn, pieces of the scene)."""
    from pivy import coin

    look = coin.SoSearchAction()
    look.setType(coin.SoIndexedFaceSet.getClassTypeId())
    look.setInterest(coin.SoSearchAction.ALL)
    look.apply(view().content)
    paths = look.getPaths()
    return sum(coin.cast(paths[i].getTail(), "SoIndexedFaceSet").coordIndex.getNum() // 4 for i in range(paths.getLength()))


def compute():
    from fission180 import interference_ui

    S["kept"] = interference_ui.AT_ONCE_S, interference_ui.SLICE_S
    interference_ui.AT_ONCE_S, interference_ui.SLICE_S = 0.0, 0.0  # (nothing at once: one look a slice)
    Gui.Selection.clearSelection()
    for obj in S["two"]:
        Gui.Selection.addSelection(obj)
    S["panel"] = interference_ui.start()
    S["panel"].compute.click()
    h.check("the list is there first", len(S["panel"].rows()) == 1, S["panel"].rows())
    h.check("the overlaps are still being drawn", view().drawing is not None and drawn() == 0, drawn())
    interference_ui.SLICE_S = S["kept"][1]


def all_there():
    h.check("every overlap is drawn", drawn() == COUNT * COUNT * 12, drawn())


all_there.ready = lambda: view().drawing is None


def cancelled():
    from fission180 import interference_ui

    interference_ui.SLICE_S = 0.0
    S["panel"].compute.click()
    S["view"], S["drawing"] = view(), view().drawing
    h.check("drawn again", S["drawing"] is not None)
    plastic_steps.cancel()


def ended():
    left = sum(1 for _ in S["drawing"]["pieces"])
    S["view"]._draw(S["drawing"])
    h.check("Cancel in the middle of it leaves no analysis", not [o for o in App.ActiveDocument.Objects if hasattr(o, "Overlap")])
    h.check("... and nothing more was drawn", left >= 0 and not S["drawing"]["ready"], len(S["drawing"]["ready"]))


ended.ready = lambda: not Gui.Control.activeDialog()


def thin():
    from fission180 import interference_ui

    interference_ui.AT_ONCE_S, interference_ui.SLICE_S = S["kept"]
    path = Part.BSplineCurve()
    path.interpolate([V(0, 0, 0), V(8, 3, 1), V(15, -2, 4), V(22, 4, 6), V(30, 0, 2)])
    edge = path.toShape()
    ring = Part.Wire(Part.makeCircle(0.3, V(0, 0, 0), path.tangent(path.FirstParameter)[0]))
    rod = Part.Wire(edge).makePipeShell([ring], True, True)
    points, triangles = interference_ui._triangles(rod)
    h.check("a thin curved overlap has few triangles", 0 < len(triangles) < 15000, len(triangles))
    ends = max(p.x for p in points), min(p.x for p in points)
    h.check("... from end to end", ends[0] > 29.8 and ends[1] < 0.2, ends)


def red_step():
    from fission180 import analysis, interference_ui

    doc = App.ActiveDocument
    body = doc.addObject("PartDesign::Body", "Cover")
    block = body.newObject("PartDesign::AdditiveBox", "Block")
    block.Length = block.Width = block.Height = 20
    rounding = body.newObject("PartDesign::Fillet", "Rounding")
    rounding.Base, rounding.Radius = (block, ["Edge1"]), 1.0
    doc.recompute()
    rounding.Radius = 1000.0
    doc.recompute()
    h.check("the rounding is red", "Invalid" in rounding.State, rounding.State)
    Gui.Selection.clearSelection()
    for obj in (body, S["two"][1]):
        Gui.Selection.addSelection(obj)
    panel = S["panel"] = interference_ui.start()
    panel.compute.click()
    h.check("compared all the same", len(panel.rows()) == 1 and not analysis.left_out(panel.target), panel.rows())
    h.check("the body with the red step is named", "Cover has a red step" in panel.message.text(), panel.message.text())
    plastic_steps.cancel()


def closed():
    h.check("no pop-ups at the end", not h.popups(), h.popups())


closed.ready = lambda: not Gui.Control.activeDialog()

h.run(
    "interference_many_drawn",
    [design, compute, all_there, cancelled, ended, thin, red_step, closed],
    paced_by="state",
)
