# SPDX-License-Identifier: LGPL-2.1-or-later
"""Display Settings > Effects with a Section Analysis, a component that was moved, and a
component outside the active one.

The parts: a grey plate 80 x 60 x 6 at the origin and a block 10 x 30 x 30 on it at (40, 15, 6)
inside a component. Under Theme the light falls along (-0.45, 0.55, -1). By hand:

  whole        the shadow reaches 0.45 * 30 = 13.5 left of x = 40: dark at (33, 30).
  cut at z 12  6 of the block are left: 0.45 * 6 = 2.7. Lit at (33, 30), dark at (38.5, 30). The
               shadow straight below (Ground Shadow) and the hidden edges are cut as well.
  moved        the component 20 to the right: dark at (53, 30), lit at (33, 30).
  see-through  another component active: the block is dimmed like glass and shades nothing.
"""

import FreeCAD as App

from Fission180Tests.gui import analysis_steps as a
from Fission180Tests.gui import harness as h

V = App.Vector
st = {}
NEAR, DARK, LIT, MOVED = V(38.5, 30, 6), V(33, 30, 6), V(72, 30, 6), V(53, 30, 6)


def ui():
    from fission180 import display_ui

    return display_ui


def shade(point):
    return sum(a.color_at(point))


def dark(point):
    return shade(point) < 0.65 * st["lit"]


def parts():
    from fission180 import components

    doc = App.newDocument("EffectsCut")
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length, plate.Width, plate.Height = 80, 60, 6
    holder = components.new_component(doc, "Holder")
    block = doc.addObject("Part::Box", "Block")
    block.Length, block.Width, block.Height = 10, 30, 30
    block.Placement.Base = V(40, 15, 6)
    holder.addObject(block)
    st["holder"] = holder.Name
    st["other"] = components.new_component(doc, "Other").Name
    doc.recompute()


def shadow():
    h.view().viewTop()
    h.fit(iso=False)
    h.view_drawn()
    st["lit"] = shade(LIT)
    ui().put("ObjectShadow", True)
    ui().apply_all()


shadow.done = lambda: dark(DARK)
shadow.done_what = "the whole block shades the plate"


def cut():
    from fission180 import section, section_ui

    doc = App.ActiveDocument
    st["cut"] = section.make(doc, (doc.Plate, "Face6"), {"distance": 6.0})
    section_ui.make_view(st["cut"])
    doc.recompute()
    h.check("the cut is at z = 12", abs(st["cut"].CutPlacement.Base.z - 12) < 1e-6)


cut.done = lambda: not dark(DARK)
cut.done_what = "what is cut away casts no shadow"


def cut_look():
    h.view_drawn()
    # an imported part in a component was left whole: section.clipped_objects took loose solids
    # at the root of the design only
    from fission180 import section_ui

    h.check("the block in its component is cut", section_ui._has_clips(App.ActiveDocument.Block))
    # (the effects drew a cut part hollow: its cut faces were not among what they draw)
    from fission180 import view_effects

    held = view_effects._BODIES[App.ActiveDocument.Name].group
    faces = st["cut"].ViewObject.Proxy.content
    h.check("the effects draw the cut faces too", held.findChild(faces) >= 0)
    h.check("6 mm of the block still do", dark(NEAR), (shade(NEAR), st["lit"]))
    h.shot("1-cut")


def styles():
    ui().put("GroundShadow", True)
    ui().put("VisualStyle", "Shaded with Hidden Edges")
    ui().apply_all()


styles.done = lambda: App.ActiveDocument.Name in ui()._STATE["nodes"]
styles.done_what = "the hidden edges and the ground shadow are drawn"


def clips():
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoClipPlane.getClassTypeId())
    search.setInterest(coin.SoSearchAction.ALL)
    search.apply(ui()._STATE["nodes"][App.ActiveDocument.Name])
    count = search.getPaths().getLength()
    # plate and block, once in the hidden edges and once in the ground shadow
    h.check("both are cut with the bodies", count == 4, count)
    ui().put("GroundShadow", False)
    ui().put("VisualStyle", ui().DEFAULTS["VisualStyle"])
    App.ActiveDocument.removeObject(st["cut"].Name)
    App.ActiveDocument.recompute()
    ui().apply_all()


clips.done = lambda: dark(DARK)
clips.done_what = "without the section the whole block shades again"


def move():
    App.ActiveDocument.getObject(st["holder"]).Placement.Base = V(20, 0, 0)
    App.ActiveDocument.recompute()


move.done = lambda: dark(MOVED) and not dark(DARK)
move.done_what = "the shadow went along with the component"


def live():
    """A drag moves the component on the screen only (no property written): the shadow keeps
    up from the same nodes."""
    from fission180 import view_effects

    holder = App.ActiveDocument.getObject(st["holder"])
    block = App.ActiveDocument.Block
    from pivy import coin

    turn = [n for n in view_effects.moves_of(block) if n.isOfType(coin.SoTransform.getClassTypeId())][0]
    turn.translation.setValue(0, 0, 0)
    h.view_drawn()
    h.check("a live move takes the shadow along", dark(DARK) and not dark(MOVED))
    base = holder.Placement.Base
    turn.translation.setValue(base.x, base.y, base.z)
    h.view_drawn()
    h.check("and back", dark(MOVED) and not dark(DARK))


def other():
    from fission180 import component_look, components

    doc = App.ActiveDocument
    components.set_active(doc.getObject(st["other"]), doc)
    component_look.update(doc)
    h.check("the block's component is dimmed", st["holder"] in component_look.ghosted(doc))


other.done = lambda: not dark(MOVED)
other.done_what = "the see-through block shades nothing"


def root():
    from fission180 import component_look, components

    h.shot("2-dimmed")
    components.set_active(None, App.ActiveDocument)
    component_look.update(App.ActiveDocument)


root.done = lambda: dark(MOVED)
root.done_what = "at the root it shades again"


def off():
    ui().reset()


off.done = lambda: not dark(MOVED)
off.done_what = "everything is off"

h.run(
    "display_effects_cut",
    [parts, shadow, cut, cut_look, styles, clips, move, live, other, root, off],
    paced_by="state",
)
