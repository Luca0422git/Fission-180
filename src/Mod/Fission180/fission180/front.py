# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which way is Front in a design: the one place that answers it (no Qt).

Right-click the ViewCube > Set Current View as Front (viewcube_ui.set_front) keeps a turn with the
design; the cube's faces, Named Views, the Home view, the AI's front / top / iso..., its pictures,
the panes of Multiple Views and the base view of a drawing all mean that Front. The model and its
axes (X, Y, Z) stay as they are."""

import FreeCAD as App

from . import viewcube

KEY = "Fission180Front"  # in the design's properties (Document.Meta), saved with it
# the names people and the AI use -> the cube's
VIEWS = {"iso": viewcube.DEFAULT_HOME}


def frame_of(doc):
    """How the design's cube is turned against its axes (viewcube.STRAIGHT: not at all)."""
    try:
        text = doc.Meta.get(KEY) if doc is not None else None
    except Exception:
        text = None
    return viewcube.decode_frame(text)


def set_front(doc, camera_orientation, face="front"):
    """The view of a camera turned like that (a quaternion) is the design's `face` from now on,
    the other faces follow."""
    meta = dict(doc.Meta)
    meta[KEY] = viewcube.encode_frame(viewcube.frame_for(camera_orientation, face))
    doc.Meta = meta


def reset(doc):
    """Front is the one the axes give again. True when it was another."""
    meta = dict(doc.Meta)
    if meta.pop(KEY, None) is None:
        return False
    doc.Meta = meta
    return True


def direction(doc, vector):
    """A direction said by the cube (its Front looks from -Y) as one in the design."""
    frame = frame_of(doc)
    if frame == viewcube.STRAIGHT:
        return tuple(vector)
    turned = viewcube.rotate(frame, vector)
    return tuple(0.0 if abs(c) < 1e-12 else c for c in turned)


def orientation(doc, name):
    """The camera orientation of a named view: "front", "top"... or "iso"."""
    target = viewcube.target_orientation(VIEWS.get(name, name))
    return viewcube.out_of_frame(frame_of(doc), target)


def eye(doc, name):
    """(the direction a named view is seen from, what is up on the screen) in the design."""
    from .ai import render_core

    seen_from, up = render_core.VIEWS[name]
    return direction(doc, seen_from), direction(doc, up)


def turn(view, name, doc=None):
    """Turn a 3D view to a named view."""
    view.setCameraOrientation(orientation(doc if doc is not None else App.ActiveDocument, name))
