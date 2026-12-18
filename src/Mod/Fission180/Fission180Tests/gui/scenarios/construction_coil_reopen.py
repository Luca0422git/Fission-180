# SPDX-License-Identifier: LGPL-2.1-or-later
"""A coil's section triangle stays hidden after the design is saved and opened again.

The coil sweeps a small section (CoilSection, a hidden helper) round its axis. It was hidden
while the design was open and saved hidden, but showed again right after the design was
opened (replay-d: "a coil's small section triangle can show at the coil's start").

Setup (made in code, what is tested is the opening): a coil on XY with a triangle section
(tri_ext), d20, 4 turns, 20 high. Its section is hidden. Saved, closed.
Path O1: the file opened again: the section is still hidden (its eye and the App side), the
coil (the body) shows, and the design is not marked as changed by it.
Path O2: Ctrl+S, closed, opened again: still hidden.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

st = {}


def doc():
    return App.ActiveDocument


def section():
    from fission180 import coil

    found = [o for o in doc().Objects if isinstance(getattr(o, "Proxy", None), coil.CoilSection)]
    return found[0] if found else None


def state(obj):
    vobj = obj.ViewObject
    return {
        "obj.Visibility": obj.Visibility,
        "vobj.Visibility": vobj.Visibility,
        "ShowInTree": vobj.ShowInTree if "ShowInTree" in vobj.PropertiesList else None,
    }


def hidden(obj):
    return obj is not None and not obj.Visibility and not obj.ViewObject.Visibility


def setup():
    from fission180 import coil

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("CoilReopen")
    body = d.addObject("PartDesign::Body", "Body")
    xy = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    options = {
        "diameter": 20,
        "type": "rev_height",
        "revolutions": 4,
        "height": 20,
        "section": "tri_ext",
        "section_position": "inside",
        "section_size": 2,
    }
    coil.make((xy, ""), options)
    d.recompute()
    h.fit()
    sec = section()
    h.check("the coil has its section", sec is not None, [o.Name for o in d.Objects])
    h.check("the section is hidden while the design is open", hidden(sec), sec and state(sec))
    h.check("the coil is a solid", h.solid_volume() > 1.0, h.solid_volume())
    st["folder"] = tempfile.mkdtemp(prefix="fission180-coil-reopen-")
    st["path"] = os.path.join(st["folder"], "CoilReopen.FCStd")
    d.saveAs(st["path"])
    App.closeDocument(d.Name)


def o1_open():
    App.openDocument(st["path"])
    h.fit()


def o1_hidden():
    sec = section()
    h.check("the section is there", sec is not None)
    if sec is None:
        return
    h.check("the section is still hidden after opening", hidden(sec), state(sec))
    h.check("the coil shows", h.body().ViewObject.Visibility)
    h.check("the design is not marked as changed", not Gui.ActiveDocument.Modified)
    h.shot("1-reopened")


def o2_save_close():
    doc().save()
    App.closeDocument(doc().Name)


def o2_open():
    App.openDocument(st["path"])
    h.fit()


def o2_hidden():
    sec = section()
    h.check("saved, opened again: still hidden", hidden(sec), sec and state(sec))


h.run(
    "construction_coil_reopen",
    [setup, o1_open, o1_hidden, o2_save_close, o2_open, o2_hidden],
    paced_by="state",
)
