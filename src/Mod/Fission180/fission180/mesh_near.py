# SPDX-License-Identifier: LGPL-2.1-or-later
"""The mesh body whose faces are being picked in a MESH dialog, ready to be asked
(mesh_near_core.Near): read once from the triangles the display holds, kept until its mesh or its
place changes, let go when the dialog closes."""

from . import mesh

_KEPT = {}  # (document, object) -> (stamp, Near): the body picked on, and the step's own


def _place(obj):
    return tuple(mesh.global_placement(obj).toMatrix().A)


def of(obj):
    """The faces of a mesh body where they are in the design, numbered as in its mesh; None for
    a body without any."""
    key = (obj.Document.Name, obj.Name)
    stamp = (mesh.mesh_stamp(obj), _place(obj))
    kept = _KEPT.get(key)
    if kept is not None and kept[0] == stamp:
        return kept[1]
    found = _read(obj)
    if kept is None and len(_KEPT) > 1:
        _KEPT.pop(next(iter(_KEPT)))
    _KEPT[key] = (stamp, found)
    return found


def _read(obj):
    import numpy as np

    from . import mesh_fast, mesh_near_core

    if not obj.Mesh.CountFacets:
        return None
    points, faces = mesh_fast.arrays(obj)
    placement = mesh.global_placement(obj)
    if not placement.isIdentity():
        # (rounded as FreeCAD rounds the points of a mesh it moves: mesh.global_mesh)
        a = np.array(placement.toMatrix().A).reshape(4, 4)
        points = (points.astype(float) @ a[:3, :3].T + a[:3, 3]).astype(np.float32)
    return mesh_near_core.Near(points, faces, lambda: mesh_fast.order_of(obj))


def groups_of(obj):
    """The face group number of each face, an array (empty: the body has no groups)."""
    import numpy as np

    near = of(obj)
    stamp = mesh.groups_stamp(obj)
    kept = getattr(near, "groups", None)
    if kept is None or kept[0] != stamp:
        found = np.array(getattr(obj, "FaceGroups", []) or [], dtype=np.int64)
        if len(found) != len(near.faces):
            found = found[:0]
        kept = near.groups = (stamp, found)
    return kept[1]


def drop():
    """Nothing is being picked any more: the memory goes back."""
    _KEPT.clear()
