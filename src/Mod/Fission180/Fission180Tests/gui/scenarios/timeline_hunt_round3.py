# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the timeline and browser hunt's second round left open (2026-12-18), only real input for
what is tested.

  E  The empty body that holds the design's Origin (the root's only body moved into a
     component A by its browser menu) is no body anywhere: not in the AI's get_design (nor
     its active body), the Properties panel's list, Export's bodies, a drawing's bodies and
     parts list, Animation's bodies to make components from, a box selection; Center of Mass
     of every visible body works (it stopped at it: "... has no solid").
  C  A Hardware part (an M3 screw in a plate's three holes, set-up through the modules):
     Suppress Features on Hardware 1 (its timeline menu) empties the screws in the other two
     holes (they were only hidden, their old solid behind the eye: in a Full Assembly
     drawing, the Properties' mass): no solid, in no export, drawing, Properties, Center of
     Mass, box selection or AI listing. Undo, Redo, Unsuppress: back exactly as they were.
  D  A construction plane on the plate dragged between the part's component step and its
     Hardware step goes after the Hardware step (they stay together); the component step
     dragged to the start takes its Hardware step along (or is refused with the reason),
     never leaving it behind.
  P  Suppress Features on the part's component step (it was greyed: Fusion suppresses a
     component through the timeline entry that made it): the part and all in it go (its
     Hardware step with it), the other two screws emptied; Undo, Redo; Unsuppress: back,
     the joints whole, nothing in the Report view.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
S = {}
SCREW = "M3 x 12 Socket Head Cap Screw"
HOST = {}


def doc():
    return App.ActiveDocument


def obj(key):
    return doc().getObject(S[key]) if S.get(key) else None


def ai(tool, **args):
    """The AI's answer to a tool call in the window, as JSON (None: not JSON)."""
    import json

    from fission180.ai import bridge, executor

    if "host" not in HOST:
        HOST["host"] = bridge.GuiHost()
    text = executor.run(tool, args, HOST["host"]).get("text", "")
    try:
        return json.loads(text[text.find("{") :])
    except ValueError:
        return None


def com_volume():
    """Center of Mass of every visible body: (volume, error)."""
    from fission180 import analysis

    d = doc()
    d.openTransaction("probe")
    try:
        probe = analysis.make_com(d)
        return analysis.measure_com(probe)[1], ""
    except Exception as exc:
        return None, str(exc)
    finally:
        d.abortTransaction()


def listings():
    """{where: names of the bodies it takes} for every list a person or the AI sees."""
    from fission180 import animation, bodies, drawing, export, properties_ui, selection_ui

    d = doc()
    Gui.Selection.clearSelection()
    found = {
        "export": [b.Name for b in export.exportable_bodies(d, meshes=False)],
        "drawing": [b.Name for b in drawing.design_bodies(d)],
        "parts list": [
            n
            for c in drawing.components_of(drawing.design_bodies(d))
            for n in [b.Name for b in c["bodies"]]
        ],
        "properties": [b.Name for b in properties_ui.targets_of_selection(d)[1]],
        "properties counted": [b.Name for b in properties_ui.gather(d, bodies.list_bodies(d))[3]],
        "animation": [b.Name for b in animation.loose_bodies(d)],
        "box selection": [c[0].Name for c in selection_ui._candidates(d)],
        "present": [b.Name for b in bodies.present_bodies(d)],
    }
    return found


def leaves_out(what, names):
    lists = listings()
    for where, found in lists.items():
        inside = [n for n in names if n in found]
        h.check("%s: not in %s" % (what, where), not inside, (inside, found))
    import json

    data = ai("get_design")
    text = json.dumps(data)
    h.check("%s: the AI's get_design answers" % what, data is not None)
    inside = [n for n in names if ('"%s"' % n) in text]
    h.check("%s: not in the AI's get_design" % what, not inside, inside)
    return data or {}


# -- E ---------------------------------------------------------------------------------------------
def e_setup():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("EmptyRoot")
    body = k.add_box(None, (0, 0, 20, 20), 10)
    a = k.new_component("A")
    k.add_box(a, (40, 0, 60, 20), 10)
    k.settle_design()
    S.update(r=body.Name, r_label=body.Label)
    h.fit()


def e_move():
    tree, pos = t.row_point(S["r_label"])
    ok = pos is not None and w.right_click_sub(tree.viewport(), pos, "Move to Component", "A")
    h.check("E Body1's menu > Move to Component > A", ok)


e_move.done = lambda: k.container_label(obj("r")) == "A"
e_move.done_what = "the body is in A"


def e_moved():
    from fission180 import bodies, components

    held = [b for b in components.bodies_in(doc(), None) if bodies.is_empty(b)]
    h.check("E an empty body holds the design's Origin", len(held) == 1, held)
    S["holder"] = held[0].Name if held else "?"
    components.set_active(None, doc())  # (the design active, as a reopened file has it)
    data = leaves_out("E the Origin's empty body", [S["holder"]])
    h.check(
        "E the AI: no active body", data.get("active_body", "?") is None, data.get("active_body")
    )
    volume, error = com_volume()
    h.check("E Center of Mass of every visible body works", volume is not None, error)
    c_setup()


# -- C ---------------------------------------------------------------------------------------------
def c_setup():
    import Part

    from fission180 import hardware, hardware_place, instances

    d = App.newDocument("HardwareRound3")
    d.openTransaction("Set-up")
    plate = d.addObject("PartDesign::Body", "Plate")
    shape = Part.makeBox(60, 20, 5, V(0, 40, 0))
    for x in (10, 30, 50):
        shape = shape.cut(Part.makeCylinder(1.7, 5, V(x, 50, 0)))
    source = d.addObject("Part::Feature", "PlateShape")
    source.Shape = shape
    base = plate.newObject("PartDesign::FeatureBase", "BaseFeature")
    base.BaseFeature = source
    d.recompute()
    rim = None
    for i, edge in enumerate(base.Shape.Edges):
        curve = getattr(edge, "Curve", None)
        if curve is not None and curve.TypeId == "Part::GeomCircle":
            if (V(curve.Center) - V(10, 50, 5)).Length < 1e-6:
                rim = "Edge%d" % (i + 1)
    pick = (base, rim, V(10, 50, 5))
    place = hardware.spot(*pick)
    more = [(base, sub, c) for sub, c in hardware_place.similar(base, place)]
    options = hardware.fit_to_place({"standard": "iso4762", "length": 12}, place)
    screw = hardware.make(d, pick, options, more=more)
    d.recompute()
    hardware.join(screw)
    d.commitTransaction()
    d.recompute()
    source.ViewObject.Visibility = False
    part = hardware.component_of(screw)
    S.update(screw=screw.Name, part=part.Name, plate=plate.Name)
    S["copies"] = [
        body.Name
        for occ in hardware.occurrences(screw)
        if occ is not part
        for _f, body in instances.copy_features(occ)
    ]
    S["volumes"] = volumes()
    h.fit()


def volumes():
    """{copy body: (volume, centre)} of the screws in the other two holes."""
    found = {}
    for name in S["copies"]:
        shape = doc().getObject(name).Shape
        if shape.isNull() or not shape.Solids:
            found[name] = None
        else:
            centre = shape.BoundBox.Center
            found[name] = (round(shape.Volume, 9), tuple(round(v, 9) for v in centre))
    return found


def empty_copies():
    from fission180 import instances

    out = []
    for name in S["copies"]:
        body = doc().getObject(name)
        holders = [body] + [f for f in doc().Objects if instances.copy_body(f) is body]
        out.append(all(o.Shape.isNull() or not o.Shape.Solids for o in holders))
    return out


def suppressed(title):
    return t.states().get(title, ("", "", None))[2]


def c_menu():
    t.report_problems()  # (from here on)
    h.check("C two screws in the other holes", len(S["copies"]) == 2, S["copies"])
    h.check("C ...with their solids", all(S["volumes"].values()), S["volumes"])
    t.menu("Hardware 1", "Suppress Features")


c_menu.done = lambda: suppressed("Hardware 1") is True
c_menu.done_what = "Hardware 1 suppressed"


def c_suppressed():
    h.check("C the other two screws hold no solid", empty_copies() == [True, True], volumes())
    leaves_out("C the emptied screws", S["copies"])
    volume, error = com_volume()
    plate = doc().getObject(S["plate"]).Shape.Volume
    h.check(
        "C Center of Mass weighs the plate only",
        volume is not None and abs(volume - plate) < 1e-6,
        (volume, plate, error),
    )
    t.undo()


c_suppressed.done = lambda: suppressed("Hardware 1") is False
c_suppressed.done_what = "Hardware 1 back"


def c_undone():
    h.check("C Undo: the two screws exactly as they were", volumes() == S["volumes"], volumes())
    t.redo()


c_undone.done = lambda: suppressed("Hardware 1") is True
c_undone.done_what = "Hardware 1 suppressed again"


def c_redone():
    h.check("C Redo: empty again", empty_copies() == [True, True], volumes())
    t.menu("Hardware 1", "Unsuppress Features")


c_redone.done = lambda: suppressed("Hardware 1") is False
c_redone.done_what = "Hardware 1 unsuppressed"


def broken():
    """Objects FreeCAD calls broken, and joint references it lost ("?" names: a joint on a
    copy's vertex while the copy was empty)."""
    found = [o.Name for o in doc().Objects if "Invalid" in o.State]
    for o in doc().Objects:
        if not o.Name.startswith("Joint"):
            continue
        for prop in [p for p in o.PropertiesList if p.startswith("Reference")]:
            value = getattr(o, prop, None)
            subs = value[1] if isinstance(value, tuple) and len(value) > 1 else []
            subs = [subs] if isinstance(subs, str) else list(subs or [])
            if any("?" in str(sub) for sub in subs):
                found.append("%s.%s %s" % (o.Name, prop, subs))
    return found


def c_back():
    h.check("C Unsuppress: exactly as they were", volumes() == S["volumes"], volumes())
    h.check("C ...the joints whole", not broken(), broken())
    present = listings()["export"]
    h.check("C ...exported again", all(n in present for n in S["copies"]), present)
    d_plane()


# -- P ---------------------------------------------------------------------------------------------
def p_menu():
    entries = dict(t.menu_entries(SCREW))
    h.check(
        "P Suppress Features on the part's component step",
        entries.get("Suppress Features") is True,
        entries,
    )
    t.menu(SCREW, "Suppress Features")


p_menu.done = lambda: suppressed(SCREW) is True
p_menu.done_what = "the component's step suppressed"


def p_suppressed():
    from fission180 import bodies

    part = doc().getObject(S["part"])
    own = bodies.body_of(doc().getObject(S["screw"]))
    h.check("P its Hardware step suppressed with it", suppressed("Hardware 1") is True)
    h.check("P the part not shown", not t.shown(part))
    h.check("P ...no solid in it", not bodies.has_solid(own))
    h.check("P the other two screws hold no solid", empty_copies() == [True, True], volumes())
    leaves_out("P the suppressed part", S["copies"] + [own.Name])
    t.undo()


p_suppressed.done = lambda: suppressed(SCREW) is False
p_suppressed.done_what = "the component back"


def p_undone():
    h.check("P Undo: the part shown", t.shown(doc().getObject(S["part"])))
    h.check("P Undo: the two screws exactly as they were", volumes() == S["volumes"], volumes())
    t.redo()


p_undone.done = lambda: suppressed(SCREW) is True
p_undone.done_what = "the component suppressed again"


def p_redone():
    h.check("P Redo: the part gone again", not t.shown(doc().getObject(S["part"])))
    h.check("P Redo: empty again", empty_copies() == [True, True], volumes())
    t.menu(SCREW, "Unsuppress Features")


p_redone.done = lambda: suppressed(SCREW) is False
p_redone.done_what = "the component unsuppressed"


def p_back():
    h.check("P Unsuppress: the part shown", t.shown(doc().getObject(S["part"])))
    h.check("P ...Hardware 1 too", suppressed("Hardware 1") is False)
    h.check("P ...the two screws exactly as they were", volumes() == S["volumes"], volumes())
    h.check("P ...the joints whole", not broken(), broken())
    problems = t.report_problems()
    h.check("nothing in the Report view", not problems, problems)


# -- D ---------------------------------------------------------------------------------------------
def d_plane():
    from fission180 import construct

    base = doc().getObject(S["plate"]).Tip
    top = None
    for i, face in enumerate(base.Shape.Faces):
        if abs(face.CenterOfMass.z - 5) < 1e-6 and face.Area > 100:
            top = "Face%d" % (i + 1)
    d = doc()
    d.openTransaction("Plane")
    plane = construct.make(
        doc().getObject(S["plate"]), "OffsetPlane", [(base, top)], {"distance": 15.0}
    )
    d.commitTransaction()
    d.recompute()
    S["plane_title"] = [x for x in t.titles() if x.startswith("Plane")][-1]
    S["plane"] = plane.Name
    h.fit()


def together():
    titles = t.titles()
    if SCREW not in titles or "Hardware 1" not in titles:
        return False
    return titles.index("Hardware 1") == titles.index(SCREW) + 1


def d_drag():
    h.check("D the part's two steps together", together(), t.titles())
    S["before"] = t.titles()
    t.drag_step(S["plane_title"], before_title="Hardware 1")


d_drag.done = lambda: t.titles() != S.get("before")
d_drag.done_what = "the plane moved"


def d_dragged():
    titles = t.titles()
    h.check("D dropped between them: the part's steps stay together", together(), titles)
    h.check(
        "D ...the plane right after the part",
        titles.index(S["plane_title"]) == titles.index("Hardware 1") + 1,
        titles,
    )
    S["before"] = titles
    t.drag_step(SCREW, before_title=titles[0])


def d_component():
    titles = t.titles()
    h.check(
        "D the component step dragged: its Hardware step still right after it", together(), titles
    )
    h.check("D no pop-up", not h.popups(), h.popups())


h.run(
    "timeline_hunt_round3",
    [e_setup, e_move, e_moved]
    + [c_menu, c_suppressed, c_undone, c_redone, c_back]
    + [d_drag, d_dragged, d_component]
    + [p_menu, p_suppressed, p_undone, p_redone, p_back],
    paced_by="state",
)
