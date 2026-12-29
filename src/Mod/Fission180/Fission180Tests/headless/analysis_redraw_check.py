# SPDX-License-Identifier: LGPL-2.1-or-later
"""A coloured surface analysis drawn again with nothing changed keeps its picture, and every
change draws exactly what a fresh drawing draws; zebra stripes come out the same from the
kept arrays (fission180/surface_analysis_ui.py, efficiency S14-01 / S14-16). In real FreeCAD
without a window (run by Fission180Tests/unit/test_analysis_redraw_freecad.py): the view
provider draws into its own Coin nodes, given a stand-in for the analysis' view object. Each
check prints one line:

    redraw OK <name>
    redraw FAIL <name>: <what was found>

and the run ends with "redraw done <count>".
"""

import traceback
import types

import FreeCAD as App

V = App.Vector
RESULTS = []


def _out(name, ok, detail=""):
    RESULTS.append((name, ok))
    if ok:
        print("redraw OK %s" % name, flush=True)
    else:
        print("redraw FAIL %s: %s" % (name, str(detail)[:1500]), flush=True)


class _Shown:
    """The analysis as its view provider sees it in the app: shown (headless it has no view
    object of its own)."""

    def __init__(self, obj):
        self.__dict__["_obj"] = obj
        self.__dict__["ViewObject"] = types.SimpleNamespace(Visibility=True)

    def __getattr__(self, name):
        return getattr(self.__dict__["_obj"], name)

    def __setattr__(self, name, value):
        setattr(self.__dict__["_obj"], name, value)


def _provider():
    from pivy import coin

    from fission180 import surface_analysis_ui as ui

    proxy = ui.ViewProviderSurfaceAnalysis.__new__(ui.ViewProviderSurfaceAnalysis)
    proxy.content = coin.SoSeparator()
    proxy.cache = {}
    proxy.drawn = None
    proxy.stripes = []
    proxy.curves = []
    proxy.sharp_edges = []
    return proxy


def _fields(node):
    """What a Coin node draws, as plain values (its type and its fields that matter)."""
    name = node.getTypeId().getName().getString()
    out = [name]
    for field in (
        "diffuseColor",
        "point",
        "vector",
        "coordIndex",
        "normalIndex",
        "materialIndex",
        "translation",
        "rotation",
        "transparency",
    ):
        try:
            values = getattr(node, field).getValues()
        except Exception:
            try:
                values = [getattr(node, field).getValue()]
            except Exception:
                continue
        flat = []
        for v in values:
            try:
                flat.append(tuple(float(x) for x in v.getValue()))
            except Exception:
                flat.append(v)
        out.append((field, flat))
    try:
        for i in range(node.getNumChildren()):
            out.append(_fields(node.getChild(i)))
    except Exception:
        pass
    return out


def _picture(proxy):
    return _fields(proxy.content)


def _first_child(proxy):
    try:
        return int(proxy.content.getChild(0).this)
    except Exception:
        return None


def _fresh(obj):
    """What a view provider with nothing kept draws for `obj` now."""
    proxy = _provider()
    proxy.redraw(obj)
    return _picture(proxy)


class _Count:
    """Calls of sa.<name> counted while active (the colour functions)."""

    def __init__(self, names):
        from fission180 import surface_analysis as sa

        self.sa = sa
        self.real = {n: getattr(sa, n) for n in names}
        self.n = 0
        for n, fn in self.real.items():
            setattr(sa, n, self._wrap(fn))

    def _wrap(self, fn):
        def counted(*args, **kwargs):
            self.n += 1
            return fn(*args, **kwargs)

        return counted

    def undo(self):
        for n, fn in self.real.items():
            setattr(self.sa, n, fn)


COLOR_FUNCTIONS = ["draft_colors", "map_colors", "radius_colors", "access_colors"]


def _analysis(doc, kind, owner):
    from fission180 import surface_analysis as sa

    obj = sa.make(doc, kind)
    sa.set_targets(obj, [(owner, [])])
    doc.recompute()
    return _Shown(obj)


def _check_kind(doc, kind, owner, changes, label):
    """Draw, draw again unchanged (kept: same nodes, no colours worked out), then each change:
    drawn anew exactly as a fresh drawing, and kept again after it."""
    obj = _analysis(doc, kind, owner)
    proxy = _provider()
    count = _Count(COLOR_FUNCTIONS)
    try:
        proxy.redraw(obj)
        first = _first_child(proxy)
        _out("%s: drawn" % label, first is not None and count.n == 1, count.n)
        _out("%s: drawn as fresh" % label, _picture(proxy) == _fresh(obj))
        count.n = 0
        proxy.redraw(obj)
        _out(
            "%s: unchanged keeps its nodes and colours" % label,
            _first_child(proxy) == first and count.n == 0,
            (count.n, first, _first_child(proxy)),
        )
        for what, change, recolours in changes:
            change(obj)
            doc.recompute()
            count.n = 0
            proxy.redraw(obj)
            worked = count.n
            fresh = _fresh(obj)
            _out(
                "%s: %s draws what a fresh drawing draws" % (label, what),
                _picture(proxy) == fresh and (worked > 0) == recolours,
                (worked, recolours),
            )
            again = _first_child(proxy)
            count.n = 0
            proxy.redraw(obj)
            _out(
                "%s: %s, then unchanged: kept" % (label, what),
                _first_child(proxy) == again and count.n == 0,
                count.n,
            )
    finally:
        count.undo()
    return obj


def _set(name, value):
    def change(obj):
        setattr(obj, name, value)

    return change


def check_draft():
    import Part

    doc = App.newDocument("redraw_draft")
    try:
        comp = doc.addObject("App::Part", "Component")
        box = doc.addObject("Part::Feature", "Box")
        box.Shape = Part.makeBox(20, 10, 5)
        comp.addObject(box)
        other = doc.addObject("Part::Feature", "Other")
        other.Shape = Part.makeBox(3, 3, 3, V(40, 0, 0))
        doc.recompute()

        def unrelated(obj):
            other.Shape = Part.makeBox(4, 3, 3, V(40, 0, 0))

        def reshaped(obj):
            box.Shape = Part.makeBox(20, 12, 5)

        def moved(obj):
            comp.Placement = App.Placement(V(5, 0, 0), App.Rotation())

        def turned(obj):
            comp.Placement = App.Placement(V(5, 0, 0), App.Rotation(V(1, 0, 0), 30))

        _check_kind(
            doc,
            "DraftAnalysis",
            box,
            [
                ("an unrelated body changed", unrelated, False),
                ("opacity 40", _set("Opacity", 40), False),
                ("draft start 2 deg", _set("DraftStart", 2.0), True),
                ("tolerance zone", _set("ToleranceZone", True), True),
                ("flipped", _set("Flip", True), True),
                ("the body reshaped", reshaped, True),
                ("its component moved", moved, False),
                ("its component turned", turned, True),
            ],
            "draft",
        )
    finally:
        App.closeDocument(doc.Name)


def check_accessibility():
    import Part

    doc = App.newDocument("redraw_access")
    try:
        shape = Part.makeBox(20, 10, 6).cut(Part.makeCylinder(2, 6, V(10, 5, 0)))
        box = doc.addObject("Part::Feature", "Plate")
        box.Shape = shape
        doc.recompute()
        _check_kind(
            doc,
            "AccessibilityAnalysis",
            box,
            [
                ("opacity 70", _set("Opacity", 70), False),
                ("both directions", _set("AccessMode", "Both Directions"), True),
            ],
            "accessibility",
        )
    finally:
        App.closeDocument(doc.Name)


def check_curvature_and_radius():
    import Part

    doc = App.newDocument("redraw_curvature")
    try:
        # an L (a sharp inner edge) with a round hole (a concave face) and a rounded post
        solid = Part.makeBox(20, 20, 5).fuse(Part.makeBox(5, 20, 15))
        solid = solid.fuse(Part.makeCylinder(3, 9, V(14, 10, 5))).removeSplitter()
        solid = solid.cut(Part.makeCylinder(2, 5, V(14, 4, 0)))
        body = doc.addObject("Part::Feature", "Rounded")
        body.Shape = solid
        doc.recompute()
        from fission180 import surface_analysis as sa

        types_ = list(sa.ENUMS.get("MapType", [])) if hasattr(sa, "ENUMS") else []
        other_type = next((t for t in types_ if t != "Gaussian"), None)
        changes = [("map scale 2", _set("MapScale", 2.0), True)]
        if other_type:
            changes.append(("map type %s" % other_type, _set("MapType", other_type), True))
        _check_kind(doc, "CurvatureMapAnalysis", body, changes, "curvature map")
        obj = _check_kind(
            doc,
            "MinimumRadiusAnalysis",
            body,
            [
                ("tool radius 3", _set("ToolRadius", 3.0), True),
                ("include sharp curves", _set("IncludeSharpCurves", True), False),
            ],
            "minimum radius",
        )
        proxy = _provider()
        proxy.redraw(obj)
        lines = proxy.sharp_edges
        proxy.redraw(obj)
        _out(
            "minimum radius: kept picture keeps its sharp edges",
            proxy.sharp_edges is lines and len(lines) > 0,
            len(lines),
        )
    finally:
        App.closeDocument(doc.Name)


def _old_texcoords(obj, proxy):
    """The zebra's texture coordinates as restripe worked them out before (lists converted
    on every call, the box from sa.global_box each time)."""
    from fission180 import analysis_core as core
    from fission180 import surface_analysis as sa
    from fission180 import surface_analysis_ui as ui

    rot = obj.LockedView.Rotation
    d = rot.multVec(V(0, 0, -1))
    r = rot.multVec(V(1, 0, 0))
    u = rot.multVec(V(0, 1, 0))
    height = float(obj.LockedHeight)
    box = None
    for name, m, rotation, _node in proxy.stripes:
        owner = obj.Document.getObject(name)
        b = sa.global_box(owner, sa.parent_placement(owner))
        box = b if box is None else box.united(b)
    radius = max(0.75 * box.DiagonalLength, 0.9 * height)
    repeats = int(core.clamp(int(obj.Repeats), 1, 100))
    out = []
    for name, m, rotation, _node in proxy.stripes:
        owner = obj.Document.getObject(name)
        frame = sa.parent_placement(owner)
        local = frame.inverse().multVec(box.Center)
        values = core.zebra_parameters(
            m.points,
            m.normals,
            ui._rel(rotation, ui._vec(d)),
            ui._rel(rotation, ui._vec(r)),
            ui._rel(rotation, ui._vec(u)),
            ui._vec(local),
            radius,
            obj.Direction == "Vertical",
        )
        out.append(_as_drawn([(v * repeats, 0.5) for v in values]))
    return out


def _as_drawn(points):
    """Texture points as a Coin node keeps them (single precision)."""
    from pivy import coin

    node = coin.SoTextureCoordinate2()
    node.point.setValues(0, len(points), points)
    return [tuple(float(x) for x in p.getValue()) for p in node.point.getValues()]


def _texcoords(proxy):
    return [
        [tuple(float(x) for x in p.getValue()) for p in node.point.getValues()]
        for _n, _m, _r, node in proxy.stripes
    ]


def check_zebra():
    import Part

    doc = App.newDocument("redraw_zebra")
    try:
        comp = doc.addObject("App::Part", "Component")
        comp.Placement = App.Placement(V(3, -2, 1), App.Rotation(V(0, 1, 1), 25))
        body = doc.addObject("Part::Feature", "Wavy")
        body.Shape = Part.makeCylinder(5, 12).fuse(Part.makeSphere(6, V(0, 0, 12)))
        comp.addObject(body)
        doc.recompute()
        obj = _analysis(doc, "ZebraAnalysis", body)
        obj.LockStripes = True
        obj.LockedView = App.Placement(V(), App.Rotation(V(1, 1, 0), 50))
        obj.LockedHeight = 40.0
        from fission180 import surface_analysis as sa

        proxy = _provider()
        boxes = _Count(["global_box"])
        try:
            proxy.redraw(obj)  # draws and stripes (locked camera)
            want = _old_texcoords(obj, proxy)
            got = _texcoords(proxy)
            _out("zebra: the same stripes from kept arrays", got == want and len(got) == 1)
            boxes.n = 0
            proxy.restripe(obj)
            proxy.restripe(obj)
            _out("zebra: the moved body's box is measured once", boxes.n == 0, boxes.n)
            _out("zebra: the same stripes again", _texcoords(proxy) == want)
            kept = getattr(proxy, "arrays", {})
            _out(
                "zebra: arrays kept for the striped mesh",
                any(entry[0] is proxy.stripes[0][1] for entry in kept.values()),
            )
            comp.Placement = App.Placement(V(-4, 2, 0), App.Rotation(V(1, 0, 0), 60))
            doc.recompute()
            proxy.restripe(obj)
            want = _old_texcoords(obj, proxy)
            _out(
                "zebra: its component moved: the same stripes as before", _texcoords(proxy) == want
            )
            body.Shape = Part.makeCylinder(5, 14)
            doc.recompute()
            proxy.redraw(obj)
            want = _old_texcoords(obj, proxy)
            _out("zebra: the body reshaped: the same stripes as before", _texcoords(proxy) == want)
            _out(
                "zebra: only the striped mesh's arrays are kept",
                len(proxy.arrays) <= 1
                and all(entry[0] is proxy.stripes[0][1] for entry in proxy.arrays.values()),
                len(proxy.arrays),
            )
        finally:
            boxes.undo()
        _ = sa
    finally:
        App.closeDocument(doc.Name)


def check_inputs_listed():
    """Every analysis option the colour functions read is in the kept colours' key."""
    import inspect

    from fission180 import surface_analysis as sa
    from fission180 import surface_analysis_ui as ui

    read = set()
    for name in COLOR_FUNCTIONS:
        source = inspect.getsource(getattr(sa, name))
        for prop in [p for _t, p, _tip, _d in sum(sa.PROPS.values(), [])]:
            if "obj.%s" % prop in source:
                read.add(prop)
    missing = sorted(read - set(ui.COLOR_OPTIONS))
    _out("colour options: every one read is in the key", not missing, missing)


def check_many_changes_ask_once():
    """Many things taken out at once (an Undo) look for the design's analyses once, not once each."""
    from fission180 import surface_analysis as sa
    from fission180 import surface_analysis_ui as ui

    doc = App.newDocument("analysis_many_changes")
    asked, was, timer = [], sa.analyses, ui.QtCore.QTimer
    waiting = ui._PENDING["docs"]
    watch = ui._DocWatch()
    try:
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        analysis = _analysis(doc, "DraftAnalysis", box)
        doc.addObject("App::DocumentObjectGroup", "Other")
        _out("the analyses of a design", [o.Name for o in sa.analyses(doc)] == [analysis.Name], sa.analyses(doc))
        sa.analyses = lambda d, kind=None: asked.append(1) or was(d, kind)
        ui.QtCore.QTimer = types.SimpleNamespace(singleShot=lambda *_a: None)  # (the drawing itself is not asked for)
        for _i in range(5):
            watch.slotDeletedObject(box)
            watch.slotChangedObject(box, "Visibility")
        _out("many changes look once for the analyses", len(asked) == 1 and doc.Name in waiting, asked)
    finally:
        sa.analyses, ui.QtCore.QTimer = was, timer
        waiting.discard(doc.Name)
        ui._PENDING["armed"] = False
        App.closeDocument(doc.Name)


CHECKS = [
    check_many_changes_ask_once,
    check_inputs_listed,
    check_draft,
    check_accessibility,
    check_curvature_and_radius,
    check_zebra,
]


def main():
    for check in CHECKS:
        try:
            check()
        except Exception:
            _out(check.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("redraw done %d" % len(CHECKS), flush=True)
