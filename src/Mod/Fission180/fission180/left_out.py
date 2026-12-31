# SPDX-License-Identifier: LGPL-2.1-or-later
"""What FreeCAD leaves out of a recompute because it builds on a step in error, and has no shape of its own.

FreeCAD skips everything that depends on a failed step and says so nowhere. timeline_ops gives the bodies the
shape they have without that step, and computes the steps and sketches on them; the analyses, sections, decals and
drawing views of such a body still showed how it was before the change, or nothing ("No interference"). They are
worked out here, once the bodies are right (the end of timeline_ops.settle). No GUI code."""

import FreeCAD as App

from . import warn


def users(objs):
    """What stands on `objs` and is worked out from them without a shape: Fission 180's own objects (no joints:
    joints.py follows its parts itself) and the views of a drawing."""
    from . import joints

    behind = {}
    for obj in objs:
        if obj.Name not in behind:
            behind.update({u.Name: u for u in obj.InListRecursive})
    return [u for u in behind.values() if _reads(u) and not joints.is_joint(u)]


def _reads(obj):
    if "Shape" in obj.PropertiesList:
        return False
    if obj.TypeId == "App::FeaturePython":
        return bool(getattr(obj, "Fission180Type", "")) and hasattr(getattr(obj, "Proxy", None), "execute")
    return obj.TypeId.startswith("TechDraw::DrawView") and "Source" in obj.PropertiesList


def catch_up(doc, red, changed):
    """`red`: the steps in error ({name: object}). changed: a body got another shape after the recompute, so
    all that stands on them is worked out; else only what was left out. Returns the labels."""
    found = [u for u in users(list(red.values())) if changed or "Touched" in u.State]
    if not found:
        return []
    order = {o.Name: i for i, o in enumerate(doc.TopologicalSortedObjects)}
    from . import undo_fast
    from .timeline_ops import _users_first

    found.sort(key=lambda o: order.get(o.Name, 0), reverse=_users_first(doc, list(order)))
    done, views = [], []
    for obj in found:
        try:
            if obj.TypeId.startswith("TechDraw::"):
                views.append(obj)
                if App.GuiUp:
                    continue  # (drawn in TechDraw's own time)
            with undo_fast.late(obj):
                obj.recompute()
            obj.purgeTouched()
            done.append(obj.Label)
        except Exception as exc:
            warn("%s, beside a step in error: %s" % (obj.Label, exc))
    if views and App.GuiUp:
        from . import drawing_exploded, drawing_ui

        done += [v.Label for v in views]
        now = [v for v in views if not _on_a_sheet_nobody_sees(v)]
        if now:
            drawing_exploded.STALE.update((doc.Name, v.Name) for v in now)
            drawing_ui.recompute_stale(doc.Name)
    return done


def _on_a_sheet_nobody_sees(view):
    """Then the view is drawn when somebody looks at its sheet (drawing_late), as without a red step."""
    from . import drawing, drawing_late

    page = drawing.page_of(view)
    if page is None or not drawing.kind(page) or not drawing_late.put_off(page, names=[view.Name]):
        return False
    view.purgeTouched()
    return True
