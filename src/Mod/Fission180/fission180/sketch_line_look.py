# SPDX-License-Identifier: LGPL-2.1-or-later
"""A finished sketch's lines can be seen on the dark 3D view.

FreeCAD draws a sketch that is not open in its near-black part edge colour. On Fission 180's
dark background a closed shape still showed by its blue area, but one that is not closed (a
beginner's first mistake) was simply gone after Finish Sketch (2026-12-21). Its lines are drawn
in the colours they have in the open sketch: blue while something can still move, white when it
is fully constrained. In Neon Lights the blue's place is taken by a paler shade of the primary:
the primary itself is the colour of the bodies' outlines, and a sketch on a part must not look
like the part's edges.

Only what is drawn changes (the colour of Coin's LineMaterial / PointMaterial nodes): the
sketch's own LineColor, the file and Undo are not touched, and a colour somebody chose (light
enough to be seen) is left alone. FreeCAD writes the colour anew now and then (a change of the
property); a sensor on it puts ours back before the redraw. The light look keeps FreeCAD's
dark lines. Never lets an exception out.
"""

from . import change_log, warn

_PAINTED = change_log.Kept(errors=False)  # the sketches that have their colour since they last changed
NODES = ("LineMaterial", "PointMaterial")
DARK = 0.3  # brightest channel of a line colour that cannot be seen on the dark view
_STATE = {"on": False, "observer": None, "gui_observer": None, "sensors": {}, "pending": set(), "armed": False}


def colour_of(sketch):
    """(r, g, b) this sketch's lines are drawn with, or None: FreeCAD's own colour stays."""
    from . import neon_scene_core, sketch_mode, theme

    if not _STATE["on"] or theme.is_light():
        return None
    if max(sketch.ViewObject.LineColor[:3]) > DARK:
        return None
    full = bool(getattr(sketch, "FullyConstrained", False)) and sketch.GeometryCount > 0
    if not full and neon_scene_core.neon_live():
        text = neon_scene_core.sketch_hex(theme.palette())["DONE"].lstrip("#")
    else:
        text = sketch_mode.look(sketch_mode.WHITE if full else sketch_mode.BLUE).lstrip("#")
    return tuple(int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def _materials(vobj):
    """The materials FreeCAD draws the sketch's lines and points with."""
    from pivy import coin

    found = []
    for name in NODES:
        search = coin.SoSearchAction()
        search.setName(name)
        search.setInterest(coin.SoSearchAction.FIRST)
        search.setSearchingAll(True)
        search.apply(vobj.RootNode)
        path = search.getPath()
        if path is not None:
            found.append((name, path.getTail()))
    return found


def paint(sketch):
    """Draw the sketch's lines in the colour they should have now."""
    vobj = sketch.ViewObject
    if vobj is None or "LineColor" not in vobj.PropertiesList:
        return
    wanted = colour_of(sketch)
    key = (sketch.Document.Name, sketch.Name)
    held = _STATE["sensors"].get(key, {})
    if wanted is None and not held:
        return
    for name, node in _materials(vobj):
        rgb = wanted
        if rgb is None:
            rgb = tuple((vobj.LineColor if name == "LineMaterial" else vobj.PointColor)[:3])
        now = node.diffuseColor.getValues()
        if len(now) != 1 or max(abs(a - b) for a, b in zip(now[0].getValue(), rgb)) > 0.004:
            node.diffuseColor.setValue(*rgb)
        if wanted is not None:
            _hear(key, name, node)


def _hear(key, name, node):
    held = _STATE["sensors"].setdefault(key, {})
    address = _address(node)
    if name in held and held[name][1] == address and _attached(held[name][0]):
        return
    _let_go(held.pop(name, None))
    from pivy import coin

    sensor = coin.SoFieldSensor(_changed, key)
    sensor.attach(node.diffuseColor)
    held[name] = (sensor, address)


def _changed(key, _sensor):
    try:
        import FreeCAD as App

        if not _STATE["on"] or key[0] not in App.listDocuments():
            return
        sketch = App.getDocument(key[0]).getObject(key[1])
        if sketch is not None:
            paint(sketch)
    except Exception as exc:
        warn("sketch lines: %s" % exc)


def _address(node):
    try:
        return int(node.this)
    except Exception:
        return id(node)


def _attached(sensor):
    try:
        return sensor.getAttachedField() is not None
    except Exception:
        return False


def _let_go(held):
    if held is None:
        return
    try:
        held[0].detach()
    except Exception:
        pass


def _forget(match):
    for key in [k for k in _STATE["sensors"] if match(k)]:
        for held in _STATE["sensors"].pop(key).values():
            _let_go(held)


# -- when ------------------------------------------------------------------------------------
def schedule(doc):
    try:
        _STATE["pending"].add(doc.Name)
    except Exception:
        return
    if not _STATE["armed"]:
        _STATE["armed"] = True
        from .compat import QtCore

        QtCore.QTimer.singleShot(0, _run)


def _run():
    _STATE["armed"] = False
    names, _STATE["pending"] = _STATE["pending"], set()
    try:
        import FreeCAD as App
        from pivy import coin  # noqa: F401  (FreeCAD hands out Coin nodes once pivy is loaded)

        for name in names:
            if name not in App.listDocuments():
                continue
            doc = App.getDocument(name)
            if getattr(doc, "Restoring", False) or getattr(doc, "Recomputing", False):
                schedule(doc)
                continue
            # (a colour FreeCAD writes over ours is put right by the sensor: _changed)
            for sketch in _PAINTED.due(doc, doc.findObjects("Sketcher::SketchObject")):
                paint(sketch)
    except Exception as exc:
        warn("sketch lines: %s" % exc)


def repaint_all():
    """Every sketch of every design again, at once (the look was switched; or a save in Neon
    Lights draws its preview picture in the Dark colours right after this)."""
    _PAINTED.forget()
    _STATE["pending"].update(_open_names())
    armed, _STATE["armed"] = _STATE["armed"], True
    _run()
    _STATE["armed"] = armed or bool(_STATE["pending"])


def _open_names():
    import FreeCAD as App

    return set(App.listDocuments())


class _Watch:
    def slotCreatedObject(self, obj):
        try:
            if obj.TypeId.startswith("Sketcher::"):
                schedule(obj.Document)
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        schedule(doc)

    def slotFinishRestoreDocument(self, doc):
        schedule(doc)

    def slotUndoDocument(self, doc):
        schedule(doc)

    def slotRedoDocument(self, doc):
        schedule(doc)

    def slotDeletedObject(self, obj):
        try:
            for held in _STATE["sensors"].pop((obj.Document.Name, obj.Name), {}).values():
                _let_go(held)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            name = doc.Name
            _forget(lambda key: key[0] == name)
        except Exception:
            pass


class _GuiWatch:
    def slotResetEdit(self, vobj):
        """Finish Sketch: FreeCAD shows the finished sketch's own display again."""
        try:
            _PAINTED.forget(vobj.Object.Document.Name, [vobj.Object.Name])
            schedule(vobj.Object.Document)
        except Exception:
            pass


def enable():
    """Fission 180's interface is on."""
    try:
        import FreeCAD as App
        import FreeCADGui as Gui

        _STATE["on"] = True
        if _STATE["observer"] is None:
            _STATE["observer"] = _Watch()
            App.addDocumentObserver(_STATE["observer"])
            _STATE["gui_observer"] = _GuiWatch()
            Gui.addDocumentObserver(_STATE["gui_observer"])
        repaint_all()
    except Exception as exc:
        warn("sketch lines: %s" % exc)


def disable():
    """Off: FreeCAD's own colours again."""
    _STATE["on"] = False
    try:
        import FreeCAD as App
        import FreeCADGui as Gui

        if _STATE["observer"] is not None:
            App.removeDocumentObserver(_STATE["observer"])
            Gui.removeDocumentObserver(_STATE["gui_observer"])
            _STATE["observer"] = _STATE["gui_observer"] = None
        for doc_name, name in list(_STATE["sensors"]):
            sketch = App.getDocument(doc_name).getObject(name) if doc_name in App.listDocuments() else None
            if sketch is not None:
                paint(sketch)
    except Exception as exc:
        warn("sketch lines: %s" % exc)
    _forget(lambda key: True)
