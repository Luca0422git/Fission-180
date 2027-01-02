# SPDX-License-Identifier: LGPL-2.1-or-later
"""Display Detail Control: how finely the 3D view draws the curved faces of a body (Fusion's
browser right-click). The menu is display_detail_ui.py.

The 3D view draws triangles. Adaptive is what FreeCAD does by itself: as fine as the body's size
asks for, and finer for a body made from a form: its gloss runs over soft curves without an edge to
hide in, and came out jagged (2026-12-24). Low, Medium and High are fixed: Low draws a heavy part with far fewer triangles, High
makes a big circle round again when it is looked at from near. The shape, measurements, exports
and the design's steps are the same with each.

Stored in the design: `Fission180Detail` on the body or component. A body's own choice wins, else
the nearest component's; a choice on a component takes back the ones inside it. What draws is
FreeCAD's Deviation (% of the size) and AngularDeflection (degrees) on the views of the body and
its steps: apply() puts them there, and bodies_gui.sync() calls it after every recompute, undo and
redo, so a new step is drawn like the others.

As in opacity.py the property is added before the undo step opens: undoing the first choice gives
it its empty value back."""

import math

import FreeCAD as App

from . import bodies, change_log, components, log, warn
from . import transactions
from .i18n import tr

PROP = "Fission180Detail"
ADAPTIVE = "adaptive"
# name -> (Deviation in % of the size, AngularDeflection in degrees)
FIXED = {"low": (1.0, 45.0), "medium": (0.1, 15.0), "high": (0.03, 5.0)}
LEVELS = (ADAPTIVE,) + tuple(FIXED)
# Adaptive for a body made from a form: (up to so many faces, (Deviation, AngularDeflection)). A chair's shell takes
# 0.2 s instead of 0.05 to draw; one with more faces has smaller ones, which show the gloss better by themselves.
FORMS = ((60, (0.05, 15.0)), (400, (0.1, 15.0)))
_SHOWN = {}  # document name -> names of the bodies apply() gave a fixed detail last time


# -- reading --------------------------------------------------------------------------------------
def supports(obj):
    return bodies.is_body(obj) or components.is_component(obj)


def own(obj):
    """The choice made on `obj` itself, "" when none was."""
    value = getattr(obj, PROP, "")
    return value if value in LEVELS else ""


def shown(obj):
    """The detail `obj` is drawn with: its own, else that of the nearest component with one."""
    for one in [obj] + components.ancestors(obj):
        if own(one):
            return own(one)
    return ADAPTIVE


def bodies_of(obj):
    """The bodies a choice on `obj` is for."""
    if components.is_component(obj):
        return components.bodies_in(obj.Document, obj, recursive=True)
    return [obj]


def mesh_as(body, tolerance, angle):
    """(tolerance in mm, angle in radians) for something drawn just over the body's faces (a
    decal): never coarser than the body itself, which would come through it."""
    try:
        if shown(body) not in FIXED:
            return tolerance, angle
        deviation, degrees = FIXED[shown(body)]
        box = body.Shape.BoundBox
        size = (box.XLength + box.YLength + box.ZLength) / 300.0 * deviation
        return min(tolerance, max(size, 1e-3)), min(angle, math.radians(degrees))
    except Exception:
        return tolerance, angle


# -- changing -------------------------------------------------------------------------------------
def _ensure(obj):
    if PROP not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyString",
            PROP,
            "Fission180",
            "Display Detail Control: adaptive, low, medium or high",  # no-tr
            4 | 8,  # hidden, and an output: how it is drawn never makes the design recompute
        )


def set_detail(objects, level):
    """Draw bodies / components with a detail, one undo step. Returns the objects changed."""
    if level not in LEVELS:
        raise ValueError(tr("There is no detail '{level}'.", level=level))
    objects = [o for o in objects if bodies.alive(o) and supports(o)]
    if not objects:
        return []
    doc = objects[0].Document
    inside = []  # their own choices: the component's is for them now
    for obj in objects:
        _ensure(obj)
        if components.is_component(obj):
            held = bodies_of(obj) + _components_in(obj)
            inside += [o for o in held if own(o) and o not in objects]
    changed = [o for o in objects if own(o) != level]
    if changed or inside:
        doc.openTransaction("Display Detail")  # no-tr
        try:
            for obj in inside:
                setattr(obj, PROP, "")
            for obj in changed:
                setattr(obj, PROP, level)
            _decals(doc, objects)
        except Exception:
            transactions.close(doc, abort=True)
            raise
        transactions.close(doc)
        log("display detail %s: %s" % (level, ", ".join(o.Label for o in objects)))
    apply(doc)
    return changed or inside


def _components_in(component):
    found = components.list_components(component.Document)
    return [c for c in found if c is not component and components.is_inside(c, component)]


def _decals(doc, objects):
    """The decals on these bodies are drawn anew, as finely as the body (mesh_as)."""
    from . import decal

    names = {b.Name for obj in objects for b in bodies_of(obj)}
    for one in decal.decals(doc):
        if one.Body is not None and one.Body.Name in names:
            try:
                decal.build(one)
            except Exception as exc:
                warn("display detail: %s: %s" % (one.Label, exc))


# -- on screen ------------------------------------------------------------------------------------
def adaptive():
    """FreeCAD's own (Deviation, AngularDeflection) for a new shape: its preferences, with what
    ViewProviderPartExt::loadParameter takes when they are not set."""
    prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Part")
    return prefs.GetFloat("MeshDeviation", 0.2), prefs.GetFloat("MeshAngularDeflection", 28.65)


def has_form(body):
    from . import form

    return any(form.is_form(step) for step in body.Group)


def by_itself(body):
    """The (Deviation, AngularDeflection) of a body nobody chose a detail for."""
    plain = adaptive()
    if not has_form(body):
        return plain
    faces = body.Shape.countElement("Face")
    for most, finer in FORMS:
        if faces <= most:
            return tuple(min(pair) for pair in zip(plain, finer))
    return plain


def _views(body):
    """The view objects that draw the body: its own and its steps' (FreeCAD shows a body through
    the step at its end)."""
    found = [body.ViewObject]
    for step in body.Group:
        if not step.isDerivedFrom("Part::Part2DObject"):  # (a sketch is no solid)
            found.append(step.ViewObject)
    return [v for v in found if v is not None and hasattr(v, "Deviation")]


def _show(body, values):
    deviation, angle = values
    for view in _views(body):
        try:
            if abs(float(view.Deviation) - deviation) > 1e-9:
                view.Deviation = deviation
            if abs(float(view.AngularDeflection) - angle) > 1e-9:
                view.AngularDeflection = angle
        except Exception:
            continue


def apply(doc):
    """Every body is drawn with its detail (with the window only). A body nobody chose one for,
    nor for a component it is in, is left as it is, unless it is made from a form."""
    if not App.GuiUp or doc is None:
        return
    try:
        everything = bodies.list_bodies(doc)
        before = _SHOWN.get(doc.Name, ())
        chosen = before or any(own(o) for o in everything + components.list_components(doc))
        if not chosen:
            from . import form

            for body in everything if any(form.is_form(step) for step in change_log.typed(doc)) else ():
                if has_form(body):
                    _show(body, by_itself(body))
            return
        now = set()
        for body in everything:
            level = shown(body)
            if level in FIXED:
                now.add(body.Name)
                _show(body, FIXED[level])
            elif body.Name in before or own(body) or has_form(body):
                _show(body, by_itself(body))
        _SHOWN[doc.Name] = now
    except Exception as exc:
        warn("display detail: %s" % exc)


def forget(doc_name):
    _SHOWN.pop(doc_name, None)


def opened(doc):
    """A design is open: its forms are drawn finely also when an older Fission 180 saved it (0.1.0-beta.6.0 drew
    them like any body). It does not count as changed."""
    if not App.GuiUp:
        return
    try:
        import FreeCADGui as Gui

        gdoc = Gui.getDocument(doc.Name)
        was = gdoc.Modified
        apply(doc)
        if not was and gdoc.Modified:
            gdoc.Modified = False
    except Exception as exc:
        warn("display detail: %s" % exc)


def copied(doc, objs):
    """Copies came from a design that may never have been open in a window: the same for them."""
    if any(own(o) or (o.TypeId == "PartDesign::Body" and has_form(o)) for o in objs):
        opened(doc)


def install():
    from . import doc_opened

    doc_opened.on_opened(opened)
    doc_opened.on_copied(copied)
