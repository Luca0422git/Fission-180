# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D view shows some steps as they were while they are computed anew over several turns, and then all of it in one go.

A person turns, pans and zooms the view while a value typed in a dialog is worked out, so it has to go on being drawn; but
half of the design in its new shape and half in the old one is no picture to look at (rest_in_turns.py). FreeCAD writes a
step's new triangles into the display it has at once. hold() puts a copy of what that shows in its place, under the
same display root and also for the copies of a component, which share it; what FreeCAD writes meanwhile is not drawn,
and does not ask for a new picture either. release() puts FreeCAD's own nodes back.

A click in the view would find the face it points at in the old picture and look it up in the new shape: `finish` is called
before it (it brings all to its end and releases).

Never lets an exception out: without the copy the step is drawn as soon as it is computed, as ever."""

import functools

from . import warn


class Held:
    def __init__(self, finish):
        self._finish = finish
        self._still = {}  # name of the step -> _Still
        self._clicks = None

    def __len__(self):
        return len(self._still)

    def hold(self, doc, names):
        """The steps `names` keep their picture until release(). Those that have one from before keep that."""
        import FreeCAD as App

        if not App.GuiUp:
            return
        for name in names:
            try:
                if name not in self._still:
                    still = _still(doc.getObject(name))
                    if still is not None:
                        self._still[name] = still
            except Exception as exc:
                warn("the picture of %s: %s" % (name, exc))
        if self._still and self._clicks is None:
            self._clicks = _click_filter()(self._finish)

    def release(self):
        still, self._still = self._still, {}
        for one in still.values():
            try:
                one.release()
            except Exception as exc:
                warn("the picture of a step: %s" % exc)
        clicks, self._clicks = self._clicks, None
        if clicks is not None:
            clicks.remove()


def _still(obj):
    """What the 3D view shows of `obj`, held; None when it shows nothing of its own."""
    vobj = getattr(obj, "ViewObject", None)
    if vobj is None or not vobj.Visibility or not vobj.isDerivedFrom("PartGui::ViewProviderPartExt"):
        return None
    if getattr(vobj, "DisplayModeBody", "") == "Through":
        return None  # (a body shows its steps, and each has a picture of its own)
    modes = vobj.SwitchNode
    which = modes.whichChild.getValue()
    if which < 0:
        return None
    return _Still(vobj.RootNode, modes.getChild(which))


class _Still:
    def __init__(self, root, group):
        from pivy import coin

        self.root, self.group = root, group
        self.own = [group.getChild(i) for i in range(group.getNumChildren())]
        above = [root.getChild(i) for i in range(root.getNumChildren())]
        points = [node for node in above if node.isOfType(coin.SoCoordinate3.getClassTypeId())]
        self.place = next((node for node in above if node.isOfType(coin.SoTransform.getClassTypeId())), None)
        copies = [node.copy() for node in points + [group]]  # (the points stand above the group: the copy brings its own)
        self.there = self.place.copy() if self.place is not None else None
        self._kept = [node for node in [root, group, self.place, self.there] + self.own + copies if node is not None]
        for node in self._kept:
            node.ref()
        root.enableNotify(False)
        group.removeAllChildren()
        for node in copies:
            group.addChild(node)
        if self.place is not None:
            root.replaceChild(self.place, self.there)

    def release(self):
        try:
            self.group.removeAllChildren()
            for node in self.own:
                self.group.addChild(node)
            if self.place is not None and self.root.findChild(self.there) >= 0:
                self.root.replaceChild(self.there, self.place)
        finally:
            self.root.enableNotify(True)
            self.root.touch()
            for node in self._kept:
                node.unref()


@functools.lru_cache(maxsize=1)
def _click_filter():
    from .compat import QtCore, QtWidgets

    class Clicks(QtCore.QObject):
        def __init__(self, finish):
            super().__init__()
            self.finish = finish
            self.press = QtCore.QEvent.MouseButtonPress
            QtWidgets.QApplication.instance().installEventFilter(self)

        def remove(self):
            QtWidgets.QApplication.instance().removeEventFilter(self)
            self.finish = None

        def eventFilter(self, obj, event):
            try:
                if event.type() == self.press and event.button() == QtCore.Qt.LeftButton and _in_a_view(obj):
                    self.finish()
            except Exception as exc:
                warn("a click while a preview is computed: %s" % exc)
            return False

    return Clicks


def _in_a_view(obj):
    import FreeCADGui as Gui

    from .compat import QtWidgets

    views = Gui.getMainWindow().centralWidget()
    return isinstance(obj, QtWidgets.QWidget) and views is not None and views.isAncestorOf(obj)
