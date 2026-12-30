# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the window draws of a body with a red step is the body without that step (2026-12-29).

The same design as headless/red_step_users_check.py, changed once with a rounding that fails and once without that
rounding: analyses, sections, the overlap, decals and drawing views draw the same, and Measure and the body's
Properties read the same. The drawing's sheet is seen by nobody at first: beside a red step it waits as it does without
one (2026-12-30: there it was drawn at each change), and is right when it is read. Then once more with the sheet in front."""

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.headless import red_step_users_check as same

S = {}


def views(made):
    from fission180 import com_ui, decal_ui, interference_ui, section_ui, surface_analysis as sa, surface_analysis_ui

    interference_ui.make_view(made["interference"])
    com_ui.make_view(made["centre"])
    section_ui.make_view(made["section"])
    for kind in sa.KINDS:
        surface_analysis_ui.make_view(made[kind])
    if "decal" in made:
        decal_ui.ViewProviderDecal(made["decal"].ViewObject)
    for name in ("body", "other"):
        made[name].ViewObject.Visibility = True  # (the cut made of the two hid them)


def drawn(made):
    """{what: the box it is drawn in}."""
    from pivy import coin

    out = {}
    look = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(400, 400))
    for key, obj in made.items():
        proxy = getattr(getattr(obj, "ViewObject", None), "Proxy", None)
        root = getattr(proxy, "content", None) or getattr(proxy, "root", None)
        if root is None or key == "centre":  # (its marker is as big as the zoom makes it)
            continue
        look.apply(root)
        box = look.getBoundingBox()
        out[key] = None if box.isEmpty() else tuple(round(v, 2) for c in (box.getMin(), box.getMax()) for v in c.getValue())
    return out


def idle():
    """The window has done what it does after a recompute, and TechDraw has drawn the views, but those that wait."""
    from fission180 import drawing_exploded, drawing_late, drawing_ui, timeline_ops

    if timeline_ops._guard["observer"]._pending or drawing_ui.hlr_busy() or drawing_exploded.STALE:
        return False
    if drawing_late._drawing or any(drawing_late.waiting(p) and drawing_late.seen(p) for p in [S["made"]["page"]]):
        return False
    return not h.busy()


class Drawn:
    """Which views TechDraw really drew."""

    names = []

    def slotRecomputedObject(self, obj):
        from fission180 import drawing, drawing_late

        if drawing.is_view(obj) and not drawing_late.held():
            self.names.append(obj.Name)


def make(name, red):
    doc, made = same.design(name)
    views(made)
    S["made"] = made
    S["red"] = red


def change():
    S["before"] = drawn(S["made"])
    if not S["red"]:
        same.without(S["made"])
        S["made"]["block"].ViewObject.Visibility = True  # (hidden while the rounding stood on it)
    if S["red"]:
        S["made"]["rounding"].Radius = 1000.0
    S["made"]["block"].Length = 30
    Drawn.names.clear()
    App.ActiveDocument.recompute()  # (nothing else: the window does the rest itself)


def read():
    from fission180 import drawing_late

    design = "beside a red step" if S["red"] else "without one"
    waits = drawing_late._waits.get(drawing_late._key(S["made"]["page"]), ())
    h.check("a sheet nobody sees waits, %s" % design, not Drawn.names and {"BaseView", "ProjectedView"} <= set(waits), (Drawn.names, waits))
    h.check("it is drawn when it is read, %s" % design, drawing_late.ready(S["made"]["page"]) and "BaseView" in Drawn.names, Drawn.names)
    left = [o.Name for o in App.ActiveDocument.Objects if "Touched" in o.State and "Invalid" not in o.State
            and not o.TypeId.startswith("TechDraw::")]  # fmt: skip  (a view drawn by itself stays marked)
    h.check("nothing waits for another recompute", not left, left)
    facts = same.facts(S["made"])
    facts.update({"drawn " + k: v for k, v in drawn(S["made"]).items()})
    S["Red" if S["red"] else "Plain"] = facts


def to_sheet():
    """The sheet in front, as a double click on it does."""
    from fission180 import drawing_ui

    drawing_ui.open_drawing(S["made"]["page"])


def change_seen():
    from fission180 import drawing_late

    h.check("the sheet is seen", drawing_late.seen(S["made"]["page"]))
    Drawn.names.clear()
    S["made"]["block"].Length = 26
    App.ActiveDocument.recompute()


def read_seen():
    facts = S["Red" if S["red"] else "Plain"]
    for name in ("front", "side"):
        facts[name + " in sight"] = same.view_box(S["made"][name])
    h.check("the sheet in front was drawn", "BaseView" in Drawn.names, Drawn.names)


def with_red():
    App.addDocumentObserver(S.setdefault("drawn", Drawn()))
    make("Red", True)


def plain():
    make("Plain", False)


def compared():
    App.removeDocumentObserver(S["drawn"])
    red, want = S["Red"], S["Plain"]
    h.check("the view in sight shows the last change", want["front in sight"][:2] == [-13.0, 13.0], want["front in sight"])
    there = [k for k, v in want.items() if k.startswith("drawn ") and v]
    h.check("things are drawn", len(there) >= 8, there)
    for key in want:
        h.check("%s is right beside a red step" % key, red.get(key) == want[key], (red.get(key), "should be", want[key]))


def again(step, name):
    def run():
        step()

    run.__name__ = name
    return run


changed, looked, changed_plain, looked_plain = again(change, "changed"), again(read, "looked"), again(change, "changed_plain"), again(read, "looked_plain")
seen, changed_seen, looked_seen = again(to_sheet, "seen"), again(change_seen, "changed_seen"), again(read_seen, "looked_seen")
seen_plain, changed_seen_plain, looked_seen_plain = (
    again(to_sheet, "seen_plain"), again(change_seen, "changed_seen_plain"), again(read_seen, "looked_seen_plain")
)  # fmt: skip
red = [changed, looked, seen, changed_seen, looked_seen]
without = [changed_plain, looked_plain, seen_plain, changed_seen_plain, looked_seen_plain]
for one in red + without:
    one.ready = idle
h.run("red_step_analyses", [with_red, *red, plain, *without, compared], paced_by="state")
