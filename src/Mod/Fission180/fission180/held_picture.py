# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D view shows some bodies as they were while they are computed anew over several turns, and then all of it in one go.

A person turns, pans and zooms the view while a value typed in a dialog is worked out, so it has to go on being drawn; but
half of the design in its new shape and half in the old one is no picture to look at (rest_in_turns.py). FreeCAD writes a
step's new triangles into the display it has at once, and a step that is made shows nothing until it is computed. hold()
puts a copy of what a body shows in its place, under the display root it has; what FreeCAD writes meanwhile is not drawn,
and does not ask for a new picture either. release() puts FreeCAD's own nodes back.

A click in the view would find the face it points at in the old picture and look it up in the new shape: `finish` is called
before it (it brings all to its end and releases). VR's laser calls finish_now() itself, before it works out what it hits.

Never lets an exception out: without the copy a step is drawn as soon as it is computed, as ever."""

import functools

from . import bodies, warn

_holding = []  # the Held that hold a picture now


def finish_now():
    """Something is about to be picked in the 3D view: every picture held is brought to its end first. Never raises."""
    for held in list(_holding):
        try:
            held.finish()
        except Exception as exc:
            warn("what waits for its picture: %s" % exc)


class Held:
    def __init__(self, finish):
        self.finish = finish
        self._still = {}  # name of the body (or of a step in none) -> _Still
        self._clicks = None

    def __len__(self):
        return len(self._still)

    def hold(self, doc, names, but=None):
        """The bodies of the steps `names` keep their picture until release(), but for the one of the step `but`. Those
        that have one from before keep that."""
        import FreeCAD as App

        if not App.GuiUp or not names:
            return
        own = bodies.body_of(but)
        for name in names:
            try:
                obj = doc.getObject(name)
                shown = bodies.body_of(obj) or obj
                if shown is None or shown is own or shown is but or shown.Name in self._still:
                    continue
                still = _still(shown)
                if still is not None:
                    self._still[shown.Name] = still
            except Exception as exc:
                warn("the picture of %s: %s" % (name, exc))
        if self._still and self._clicks is None:
            self._clicks = _click_filter()()
            _holding.append(self)

    def release(self):
        still, self._still = self._still, {}
        for one in still.values():
            try:
                one.release()
            except Exception as exc:
                warn("the picture of a body: %s" % exc)
        clicks, self._clicks = self._clicks, None
        if self in _holding:
            _holding.remove(self)
        if clicks is not None:
            clicks.remove()


def _still(obj):
    """What the 3D view shows of `obj`, held; None when it shows nothing of its own."""
    vobj = getattr(obj, "ViewObject", None)
    if vobj is None or not vobj.Visibility or not vobj.isDerivedFrom("PartGui::ViewProviderPartExt"):
        return None
    if vobj.SwitchNode.whichChild.getValue() < 0:
        return None
    if getattr(vobj, "DisplayModeBody", "") == "Through":  # (a body that shows its steps, each with a root of its own)
        return _Still(vobj, [copy for copy in map(_copy_of_step, obj.Group) if copy is not None])
    return _Still(vobj, _copies(vobj))


def _copies(vobj):
    """Copies of what `vobj` itself shows. (FreeCAD keeps the points beside the display modes, under the root.)"""
    from pivy import coin

    modes = vobj.SwitchNode
    points = [node for node in _children(vobj.RootNode) if node.isOfType(coin.SoCoordinate3.getClassTypeId())]
    return [node.copy() for node in points + [modes.getChild(modes.whichChild.getValue())]]


def _copy_of_step(step):
    """A copy of all that a body shows of `step`; of the step before for one that is new and not computed yet."""
    from pivy import coin

    vobj = getattr(step, "ViewObject", None)
    modes = getattr(vobj, "SwitchNode", None)
    which = -1 if modes is None else modes.whichChild.getValue()
    if which < 0:
        return None
    before = getattr(step, "BaseFeature", None)
    if before is not None and hasattr(step, "Shape") and step.Shape.isNull():
        vobj, modes = before.ViewObject, before.ViewObject.SwitchNode
    copy = coin.SoSeparator()
    for node in _children(vobj.RootNode):
        copy.addChild((modes.getChild(which) if _same(node, modes) else node).copy())
    return copy


def _children(node):
    return [node.getChild(i) for i in range(node.getNumChildren())]


def _same(one, other):
    return int(one.this) == int(other.this)


class _Still:
    def __init__(self, vobj, copies):
        from pivy import coin

        self.root, self.modes = vobj.RootNode, vobj.SwitchNode
        self.which = self.modes.whichChild.getValue()
        self.own = self.modes.getChild(self.which)
        self.copy = coin.SoSeparator()
        for node in copies:
            self.copy.addChild(node)
        places = [n for n in _children(self.root) if n.isOfType(coin.SoTransform.getClassTypeId())]
        self.place = places[0] if places else None
        self.there = self.place.copy() if places else None
        self._kept = [n for n in (self.root, self.modes, self.own, self.copy, self.place, self.there) if n is not None]
        for node in self._kept:
            node.ref()
        self.root.enableNotify(False)
        self.modes.replaceChild(self.which, self.copy)
        if self.place is not None:
            self.root.replaceChild(self.place, self.there)

    def release(self):
        try:
            if self.modes.findChild(self.copy) >= 0:
                self.modes.replaceChild(self.copy, self.own)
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
        def __init__(self):
            super().__init__()
            # (the second press of a double click has a name of its own)
            self.presses = QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick
            QtWidgets.QApplication.instance().installEventFilter(self)

        def remove(self):
            QtWidgets.QApplication.instance().removeEventFilter(self)

        def eventFilter(self, obj, event):
            try:
                if event.type() in self.presses and event.button() == QtCore.Qt.LeftButton and _in_a_view(obj):
                    finish_now()
            except Exception as exc:
                warn("a click while a preview is computed: %s" % exc)
            return False

    return Clicks


def _in_a_view(obj):
    import FreeCADGui as Gui

    from .compat import QtWidgets

    if not isinstance(obj, QtWidgets.QWidget):
        return False
    views = Gui.getMainWindow().centralWidget()
    # (a view in a window of its own, "Undocked", is not among them)
    return obj.inherits("QOpenGLWidget") or views is not None and views.isAncestorOf(obj)
