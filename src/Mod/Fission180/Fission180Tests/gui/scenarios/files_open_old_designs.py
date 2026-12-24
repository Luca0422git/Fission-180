# SPDX-License-Identifier: LGPL-2.1-or-later
"""Designs saved by older versions open in the window as a beginner opens them (files bug
hunt, 2026-12-18). The headless legacy check reads them without a window; here the views
are restored too (their Python classes were saved as "sciforge.<module>.<Class>").

For each of fixtures/before_rename_box.FCStd (a body only), before_rename_lip_and_groove.FCStd
(SciForge's own Lip step) and pattern_bodies_v1.FCStd (an old pattern), copied to a folder
with a space and an accent in its name:
  - it opens with no error in the Report view and no pop-up;
  - the part is drawn: its bodies show, the sketches its steps used are hidden. The two
    SciForge designs were saved without a window (no GuiDocument.xml): FreeCAD then hid
    every body and showed its sketches (opened_look.py); showing them does not mark the
    design as changed (the old pattern is rebuilt on opening and says so:
    fixpattern_old_file);
  - every timeline step is fine (none red);
  - the views of Fission 180's own steps have their Python side (their icons, double-click);
  - saved again under a new name and opened again, it is the same.

And a design with a component inside a component, saved without a window (as the AI's headless
server does): the components' own eyes are on too. They stayed off (drawing hunt 2026-12-22): the
parts were not drawn, and an exploded view of a storyboard, which starts with the design's eyes,
came out empty.
"""

import os
import shutil
import tempfile
import zipfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(os.path.dirname(os.path.dirname(HERE)), "fixtures")
DESIGNS = ["before_rename_box", "before_rename_lip_and_groove", "pattern_bodies_v1"]
st = {"folder": None, "volumes": {}}


def doc():
    return App.ActiveDocument


def volume():
    best = 0.0
    for obj in doc().Objects:
        shape = getattr(obj, "Shape", None)
        if obj.TypeId == "PartDesign::Body" and shape is not None and not shape.isNull():
            best = max(best, shape.Volume)
    return best


def python_views_missing():
    """Objects with a Python step whose view lost its Python side."""
    missing = []
    for obj in doc().Objects:
        if "Proxy" not in obj.PropertiesList or obj.Proxy is None:
            continue
        vobj = obj.ViewObject
        if vobj is None or "Proxy" not in vobj.PropertiesList:
            continue
        if vobj.Proxy is None and getattr(obj, "Fission180Timeline", True):
            missing.append(obj.Name)
    return missing


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    st["folder"] = tempfile.mkdtemp(prefix="fission180 old désigns ")
    for name in DESIGNS:
        shutil.copy(os.path.join(FIXTURES, name + ".FCStd"), st["folder"])


def steps_for(name):
    def opened():
        App.openDocument(os.path.join(st["folder"], name + ".FCStd"))
        h.fit()

    def looks():
        d = doc()
        h.check("%s: opened" % name, d is not None and d.FileName.endswith(name + ".FCStd"))
        h.check("%s: no pop-up" % name, not h.popups(), h.popups())
        v = volume()
        h.check("%s: a solid" % name, v > 1.0, v)
        st["volumes"][name] = v
        from fission180 import body_visibility, opened_look

        bodies = [o for o in d.Objects if o.TypeId == "PartDesign::Body" and o.Shape.Volume > 1.0]
        h.check(
            "%s: its parts show" % name,
            bodies and all(body_visibility.body_shown(b) for b in bodies),
            [(b.Name, b.ViewObject.Visibility, b.Tip.ViewObject.Visibility) for b in bodies],
        )
        used = [s for b in bodies for s in opened_look._used_sketches(b)]
        h.check(
            "%s: the sketches its steps used are hidden" % name,
            not any(s.ViewObject.Visibility for s in used),
            [(s.Name, s.ViewObject.Visibility) for s in used],
        )
        if name.startswith("before_rename"):
            # (an old pattern is rebuilt on opening and says so: fixpattern_old_file)
            h.check("%s: not marked as changed" % name, not Gui.ActiveDocument.Modified)
        states = t.states()
        bad = {k: v for k, v in states.items() if v[1] != "ok"}
        h.check("%s: every timeline step is fine" % name, not bad, bad)
        h.check("%s: views of the steps whole" % name, not python_views_missing(), python_views_missing())
        h.shot("%s-opened" % name)

    def save_again():
        path = os.path.join(st["folder"], name + " sävéd.FCStd")
        doc().saveAs(path)
        App.closeDocument(doc().Name)
        App.openDocument(path)
        h.fit()

    def same():
        v = volume()
        h.check("%s: saved and opened again: the same" % name, abs(v - st["volumes"][name]) < 1e-6, v)
        states = t.states()
        bad = {k: v for k, v in states.items() if v[1] != "ok"}
        h.check("%s: saved and opened again: steps fine" % name, not bad, bad)
        App.closeDocument(doc().Name)

    return [opened, looks, save_again, same]


def component_design():
    """A block in a component in a component, its file without the window's part."""
    from fission180 import components, move

    d = App.newDocument("Assembly")
    outer = components.new_component(d, "Outer")
    inner = components.new_component(d, "Inner", outer)
    body = components.new_body_in(d, inner, "Block")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    tool = components.new_body_in(d, inner, "Tool")  # (hidden on purpose, as an AI hides what only cuts)
    tool.newObject("PartDesign::AdditiveBox", "ToolBox")
    away = components.new_component(d, "Away", outer)
    components.new_body_in(d, away, "Spare").newObject("PartDesign::AdditiveBox", "SpareBox")
    d.recompute()
    tool.ViewObject.Visibility = away.ViewObject.Visibility = False
    copied = move._copy(body, "Copied")  # (the solid that the new body begins with: a body draws it itself)
    d.recompute()
    st["hidden"] = [tool.Name, away.Name, copied.Name]
    st["parts"] = [outer.Name, inner.Name, body.Name, box.Name]
    whole = os.path.join(st["folder"], "whole.FCStd")
    d.saveAs(whole)
    App.closeDocument(d.Name)
    st["bare"] = os.path.join(st["folder"], "assembly.FCStd")
    with zipfile.ZipFile(whole) as old, zipfile.ZipFile(st["bare"], "w") as new:
        for name in old.namelist():
            if name != "GuiDocument.xml":
                new.writestr(name, old.read(name))
    App.openDocument(st["bare"])


def component_looks():
    from fission180 import animation

    d = doc()
    eyes = {n: d.getObject(n).ViewObject.Visibility for n in st["parts"]}
    h.check("a component design saved without a window: every eye is on", all(eyes.values()), eyes)
    off = {n: d.getObject(n).ViewObject.Visibility for n in st["hidden"]}
    h.check("what was hidden on purpose stays hidden", not any(off.values()), off)
    starts = animation.design_eyes(d)
    h.check("a storyboard starts with its components shown", all(on for n, on in starts.items() if n not in off), starts)
    h.check("the component design: not marked as changed", not Gui.ActiveDocument.Modified)
    App.closeDocument(d.Name)


STEPS = [setup]
for _name in DESIGNS:
    STEPS += steps_for(_name)
STEPS += [component_design, component_looks]

h.run("files_open_old_designs", STEPS, paced_by="state")
