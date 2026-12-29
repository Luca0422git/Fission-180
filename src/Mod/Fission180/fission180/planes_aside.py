# SPDX-License-Identifier: LGPL-2.1-or-later
"""Construction planes step aside for a dialog that picks bodies or components.

A construction plane is drawn as a large see-through rectangle, often right in front of the
parts (the offset plane a sketch was made on stays visible, as in Fusion). FreeCAD gives a
click to whatever is drawn in front, so a click on a part "through" such a plane took the
plane: As-built Joint took the plane's component instead of the part clicked, Physical
Material and Appearance took nothing (found replaying the book's final project: the Switch's
offset plane stood in front of the Pommel).

Fusion's commands only see what they can use: a plane is not a body, so the pointer goes
through it to the body behind. Here: while such a dialog is open, the visible planes are
unpickable in the 3D view (the pick style nodes FreeCAD draws them under) and get their
pick style back when the dialog closes. The browser still selects them.

The same goes for construction and origin axes (a line drawn across the part), and for
Joint and Joint Origin, whose snaps are faces, edges and corners of the parts (known issue
"Construction geometry can be in the way": J took a construction plane in front of the part
as the joint origin). A joint origin's own planes and axes stay clickable: they are the
joint origin, a snap of its own.

    held = planes_aside.hold(doc)      # when the dialog (or its body box) starts to pick
    planes_aside.release(doc, held)    # when it ends; safe to call twice
"""

import FreeCAD as App

from . import warn


PLANES = ("PartDesign::Plane", "Part::DatumPlane", "App::Plane")
AXES = ("PartDesign::Line", "Part::DatumLine", "App::Line")


def is_plane(obj):
    """A construction plane or an origin plane (not a body, not a sketch)."""
    try:
        return obj.isDerivedFrom("PartDesign::Plane") or obj.isDerivedFrom("App::Plane")
    except Exception:
        return False


def in_the_way(obj):
    """A construction or origin plane or axis: drawn over the parts, never a part itself.
    A plane or axis of a joint origin (a coordinate system that is not an Origin) is not:
    picking it picks the joint origin."""
    try:
        kind = obj.TypeId
    except Exception:
        return False
    if kind not in PLANES and kind not in AXES:
        return False
    if not kind.startswith("App::"):
        return True  # a construction plane or axis (CONSTRUCT)
    try:
        return any(parent.TypeId == "App::Origin" for parent in obj.InList)
    except Exception:
        return False


def _pick_styles(vobj):
    """The pick style nodes of a plane's view (FreeCAD draws a plane under several: the
    innermost one decides, so all of them are switched)."""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoPickStyle.getClassTypeId())
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(vobj.RootNode)
    paths = search.getPaths()
    return [paths[i].getTail() for i in range(paths.getLength())]


def hold(doc):
    """Make every construction and origin plane and axis of the design (in_the_way)
    unpickable in the 3D view; returns what to give back to release(): [(node, the style it
    had), ...]. (A plane's Selectable switch is not enough: FreeCAD 1.1.4 still gives the
    click to a plane switched off, checked.)"""
    held = []
    if not App.GuiUp or doc is None:
        return held
    try:
        from pivy import coin
    except Exception:
        return held
    for obj in doc.Objects:
        if not in_the_way(obj):
            continue
        try:
            vobj = obj.ViewObject
            if vobj is None:
                continue
            for node in _pick_styles(vobj):
                field = node.style  # (looked up once: pivy is slow at it, and there are a thousand)
                style = field.getValue()
                if style != coin.SoPickStyle.UNPICKABLE:
                    # a Coin reference keeps the node alive until release(): a plane deleted
                    # meanwhile takes its view with it, and writing to a deleted node crashes
                    # FreeCAD (pickpanel.Looks does the same)
                    node.ref()
                    field.setValue(coin.SoPickStyle.UNPICKABLE)
                    held.append((node, style))
        except Exception as exc:
            warn("planes aside: %s" % exc)
    return held


def release(doc, held):
    """The planes hold() switched can be clicked again. `held` is emptied."""
    if not held:
        return
    pairs = list(held)
    del held[:]
    for node, style in pairs:
        try:
            node.style.setValue(style)
        except Exception as exc:
            warn("planes aside: %s" % exc)
        try:
            node.unref()
        except Exception:
            pass
