# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch point comes before the lines of the dimensions drawn over it.

FreeCAD draws a diameter right through the middle of its circle, in front of everything, and
takes what is in front: the middle of any circle with a size could not be picked or dragged,
the press took hold of the dimension instead (the stranger's cam, 2026-12-22). A
point is the smallest thing there, so it wins, as the end of a line wins over the line.

While the pointer is within the pick radius of a point, the constraints and dimensions of the
open sketch let the mouse through (but for a dimension's own text written over the point): an SoPickStyle before FreeCAD's "ConstraintGroup" node, and
one after it that gives the rest its own style back. Anywhere else on them (their text, their
arrows, a constraint's sign beside the point) nothing changes."""

from . import warn


class PointFirst:
    def __init__(self, session):
        self.session = session
        self.style = None
        self.failed = False

    def moved(self, obj, event):
        """A mouse event over the view, before FreeCAD sees it."""
        if self.failed:
            return
        try:
            from pivy import coin

            near = self._on_point(obj, event)
            if self.style is None and not near:
                return
            if self.style is None or self.style.getRefCount() < 2:
                self._put_in(coin)  # (the first time, or FreeCAD made its nodes again)
            if self.style is None:
                return
            want = coin.SoPickStyle.UNPICKABLE if near else coin.SoPickStyle.SHAPE
            if self.style.style.getValue() != want:
                self.style.style = want
        except Exception as exc:
            self.failed = True  # (said once, not at every move)
            warn("sketch points before dimensions: %s" % exc)

    def _on_point(self, obj, event):
        from . import sketch_infer as infer
        from . import sketch_infer_core as core

        session = self.session
        if session.infer is None:
            return False
        view = infer._ViewMap(session, obj, event.position())
        if not view.ok:
            return False
        reach = infer._pick_pixels(view.ratio) * view.px
        if core.nearest_vertex(view.raw, session.infer._geometry()[0], reach) is None:
            return False
        from . import sketch_dimension_tool

        # (a dimension's own text over the point: a press or a double-click there means it)
        return sketch_dimension_tool.dimension_at(session, event.position()) is None

    def _put_in(self, coin):
        from . import sketch_mode

        self.style = None
        root = sketch_mode.edit_root(self.session.view, {})
        group, parent = sketch_mode.find_node(root, "ConstraintGroup")
        if group is None:
            return
        style, back = coin.SoPickStyle(), coin.SoPickStyle()
        index = parent.findChild(group)
        parent.insertChild(back, index + 1)
        parent.insertChild(style, index)
        self.style = style
