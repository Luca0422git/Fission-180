# SPDX-License-Identifier: LGPL-2.1-or-later
"""Show All (the 3D view's right-click menu, and Simulation's): Fusion shows every body and
component of the design again. The document side, no Qt (the command is show_all_ui.py).

FreeCAD's own Show All Objects (Std_ShowObjects, which the menu ran until 2026-12-18) turned on
every object of the document: each step inside a body (PartDesign then draws the last one
turned on, which may be a step past the history marker), every sketch, the origin planes and
axes of each body, the bodies a Combine used up, the mesh steps a later step replaced.

What shows here, as in Fusion:
- every component (also inside others), not one the history marker hides (made after it);
- every body the design has (bodies.present_bodies: not one a step used up), by its solid
  (body_visibility.show_body: the body and its Tip), not one the marker hides;
- every mesh body (mesh.mesh_bodies: its newest step, not a used-up one, not rolled back).
Sketches, construction geometry, the origin, joints and canvases keep their own eyes
(**assumed**: Fusion's Show All is about bodies and components; their folders' eyes and the
Object Visibility settings show the rest)."""

ROLLED_HIDDEN = "Fission180RolledHidden"  # (timeline_ops) made after the history marker
ROLLED_BACK = "Fission180RolledBack"  # (timeline_ops) a mesh step after the marker


def _rolled(obj, hidden_parts):
    if getattr(obj, ROLLED_HIDDEN, False) or getattr(obj, ROLLED_BACK, False):
        return True
    try:
        from . import components

        return any(c.Name in hidden_parts for c in components.ancestors(obj))
    except Exception:
        return False


def _on(obj):
    try:
        vobj = obj.ViewObject
        return bool(vobj.Visibility) if vobj is not None else bool(obj.Visibility)
    except Exception:
        return True


def _show(obj):
    try:
        vobj = obj.ViewObject
        if vobj is not None:
            vobj.Visibility = True
        else:
            obj.Visibility = True
    except Exception:
        pass


def targets(doc):
    """(components, bodies, mesh bodies) Show All shows in `doc`, shown or not."""
    from . import bodies, components

    if doc is None:
        return [], [], []
    parts = components.list_components(doc)
    hidden_parts = {p.Name for p in parts if getattr(p, ROLLED_HIDDEN, False)}
    parts = [p for p in parts if not _rolled(p, hidden_parts)]
    solids = [b for b in bodies.present_bodies(doc) if not _rolled(b, hidden_parts)]
    try:
        from . import mesh

        meshes = [m for m in mesh.mesh_bodies(doc) if not _rolled(m, hidden_parts)]
    except Exception:
        meshes = []
    return parts, solids, meshes


def show_all(doc):
    """Show every component, body and mesh body of the design (targets). Returns the names
    of those that were hidden."""
    from . import body_visibility

    parts, solids, meshes = targets(doc)
    shown = []
    for part in parts:
        if not _on(part):
            _show(part)
            shown.append(part.Name)
    for body in solids:
        if not body_visibility.body_shown(body):
            body_visibility.show_body(body, True)
            shown.append(body.Name)
    for obj in meshes:
        if not _on(obj):
            _show(obj)
            shown.append(obj.Name)
    return shown
