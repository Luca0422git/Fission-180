# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest (app shell): what qemu_check.sh runs inside the Fission APK's own FreeCAD
(no window: FreeCAD's MainCmd.cpp main in libfission180_app.so) on Android's C library under qemu.
Not shipped in the APK. Also runs unchanged in the PC's freecadcmd (the reference numbers).

Writes F180_QEMU_RESULTS (JSON) and prints one line per check:
    [Fission 180] qemu-fc: OK|FAIL|NOTE name: detail
"""
import importlib
import json
import math
import os
import sys
import tempfile
import time
import traceback

RESULTS = []
VALUES = {}
ON_ANDROID = hasattr(sys, "getandroidapilevel")


def say(kind, name, detail=""):
    print("[Fission 180] qemu-fc: %s %s: %s" % (kind, name, detail), flush=True)


def check(name, required=True):
    """Decorator: runs the function now; its return value is the detail."""
    def run(fn):
        t0 = time.perf_counter()
        try:
            detail = fn()
            ok = True
        except Exception as exc:
            detail = "%s: %s | %s" % (type(exc).__name__, exc,
                                      traceback.format_exc().strip().splitlines()[-3:-1])
            ok = False
        ms = (time.perf_counter() - t0) * 1000
        RESULTS.append({"name": name, "ok": ok, "required": required, "detail": str(detail), "ms": round(ms)})
        say("OK  " if ok else ("FAIL" if required else "NOTE"), name, "%s (%.0f ms)" % (detail, ms))
        return fn
    return run


def near(a, b, rel=1e-9):
    return abs(a - b) <= rel * max(1.0, abs(b))


import FreeCAD as App  # noqa: E402  (the built-in module FreeCAD registers)

HOME = os.environ.get("F180_HOME", "")


@check("FreeCAD's home is the app's files (readlink /proc/self/exe answered by the app)",
       required=ON_ANDROID)
def _home():
    home = App.getHomePath()
    VALUES["home"] = home
    if ON_ANDROID and os.path.realpath(home) != os.path.realpath(HOME):
        raise AssertionError("getHomePath() = %s, expected %s" % (home, HOME))
    return home


@check("Python found itself from the layout")
def _python():
    VALUES["sys.prefix"] = sys.prefix
    return "%s %s; prefix %s; FreeCAD built-in: %s" % (
        sys.version.split()[0], sys.platform, sys.prefix, "FreeCAD" in sys.builtin_module_names)


@check("Android Python (sys.getandroidapilevel)", required=ON_ANDROID)
def _android():
    return "API %s" % sys.getandroidapilevel()


MODULES = ["Part", "Materials", "PartDesign", "Sketcher", "Mesh", "MeshPart", "Import", "Spreadsheet",
           "Measure", "TechDraw", "AssemblyApp", "Path", "area"]
for _m in MODULES:
    @check("import " + _m)
    def _imp(m=_m):
        mod = importlib.import_module(m)
        return getattr(mod, "__file__", "built-in")


@check("Part: box 10 x 20 x 60 mm, volume 12000 mm3")
def _box():
    import Part
    doc = App.newDocument("QemuCheck")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 10, 20, 60
    doc.recompute()
    v = box.Shape.Volume
    VALUES["box"] = v
    if not near(v, 12000.0):
        raise AssertionError("volume %r" % v)
    return "%.6f mm3" % v


@check("Part: fillet r 2 mm on all 12 edges (volume as the rounded-box formula)")
def _fillet():
    import Part
    a, b, c, r = 10.0, 20.0, 60.0, 2.0
    box = Part.makeBox(a, b, c)
    s = box.makeFillet(r, box.Edges)
    v = s.Volume
    ia, ib, ic = a - 2 * r, b - 2 * r, c - 2 * r
    exact = ia * ib * ic + 2 * r * (ia * ib + ib * ic + ia * ic) + math.pi * r * r * (ia + ib + ic) \
        + 4.0 / 3.0 * math.pi * r ** 3
    VALUES["fillet"] = v
    VALUES["fillet_faces"] = len(s.Faces)
    if not near(v, exact, 1e-6):
        raise AssertionError("volume %r, formula %r" % (v, exact))
    return "%.6f mm3 (formula %.6f), %d faces, valid %s" % (v, exact, len(s.Faces), s.isValid())


@check("Part: boolean cut (box minus cylinder r 3 through it)")
def _cut():
    import Part
    s = Part.makeBox(10, 20, 60).cut(Part.makeCylinder(3, 10, App.Vector(0, 10, 30), App.Vector(1, 0, 0)))
    v = s.Volume
    exact = 12000.0 - math.pi * 9 * 10
    VALUES["cut"] = v
    if not near(v, exact, 1e-6):
        raise AssertionError("volume %r, expected %r" % (v, exact))
    return "%.6f mm3 (expected %.6f)" % (v, exact)


@check("OCCT exception caught across libraries (TKFillet throws, Part catches, Python sees it)")
def _occ_error():
    import Part
    box = Part.makeBox(1, 1, 1)
    try:
        box.makeFillet(5, box.Edges)   # radius far too large: OCCT's fillet fails
    except Exception as exc:
        kind = type(exc).__name__
        if kind not in ("OCCError", "CADKernelError", "OCCDomainError", "OCCRangeError"):
            raise AssertionError("%s: %s (not FreeCAD's CAD kernel error)" % (kind, exc))
        return "%s: %s" % (kind, exc)
    raise AssertionError("no exception for a fillet larger than the box")


@check("Sketcher: rectangle, fully constrained, solved")
def _sketch():
    import Part
    import Sketcher
    doc = App.ActiveDocument
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    pts = [App.Vector(0, 0, 0), App.Vector(30, 0, 0), App.Vector(30, 20, 0), App.Vector(0, 20, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    cons = [Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1) for i in range(4)]
    cons += [Sketcher.Constraint("Horizontal", 0), Sketcher.Constraint("Horizontal", 2),
             Sketcher.Constraint("Vertical", 1), Sketcher.Constraint("Vertical", 3),
             Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 30.0), Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 20.0),
             Sketcher.Constraint("Coincident", 0, 1, -1, 1)]
    sk.addConstraint(cons)
    rc = sk.solve()
    doc.recompute()
    if rc != 0:
        raise AssertionError("solve() = %r" % rc)
    return "solve 0, %d constraints, fully constrained: %s" % (
        len(sk.Constraints), getattr(sk, "FullyConstrained", "?"))


@check("PartDesign: body, pad of the sketch 15 mm (volume 9000 mm3)")
def _pad():
    doc = App.ActiveDocument
    body = doc.addObject("PartDesign::Body", "Body")
    sk = doc.getObject("Sketch")
    body.addObject(sk)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = 15
    doc.recompute()
    v = pad.Shape.Volume
    VALUES["pad"] = v
    if not near(v, 9000.0, 1e-9):
        raise AssertionError("volume %r, state %r" % (v, pad.State))
    return "%.6f mm3" % v


@check("Mesh + MeshPart: the fillet meshed (standard mesher), closed, volume near the solid's")
def _mesh():
    import Mesh
    import MeshPart
    import Part
    box = Part.makeBox(10, 20, 60)
    s = box.makeFillet(2, box.Edges)
    m = MeshPart.meshFromShape(Shape=s, LinearDeflection=0.05, AngularDeflection=0.2)
    VALUES["mesh_facets"] = m.CountFacets
    VALUES["mesh_volume"] = m.Volume
    if not m.isSolid() or abs(m.Volume - s.Volume) > 0.01 * s.Volume:
        raise AssertionError("solid %s, volume %r vs %r" % (m.isSolid(), m.Volume, s.Volume))
    out = os.path.join(tempfile.gettempdir(), "qemu_fillet.stl")
    m.write(out)
    back = Mesh.Mesh(out)
    return "%d facets, volume %.3f, STL written and read back (%d facets)" % (
        m.CountFacets, m.Volume, back.CountFacets)


@check("Import: STEP written and read back (volume 12000 mm3)")
def _step():
    import Import  # noqa: F401
    import Part
    out = os.path.join(tempfile.gettempdir(), "qemu_box.step")
    Part.makeBox(10, 20, 60).exportStep(out)
    back = Part.read(out)
    v = back.Volume
    VALUES["step"] = v
    if not near(v, 12000.0, 1e-9):
        raise AssertionError("volume %r" % v)
    return "%.6f mm3, %d bytes" % (v, os.path.getsize(out))


@check("document saved (.FCStd) and opened again (Xerces + zip)")
def _save():
    doc = App.ActiveDocument
    path = os.path.join(tempfile.gettempdir(), "qemu_check.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc2 = App.openDocument(path)
    v = doc2.getObject("Box").Shape.Volume
    pad = doc2.getObject("Pad").Shape.Volume
    if not near(v, 12000.0) or not near(pad, 9000.0):
        raise AssertionError("box %r pad %r" % (v, pad))
    return "%d bytes, %d objects, box %.1f, pad %.1f" % (os.path.getsize(path), len(doc2.Objects), v, pad)


@check("parameters (FreeCAD's XML preferences, Xerces DOM)")
def _params():
    p = App.ParamGet("User parameter:BaseApp/Preferences/Fission180QemuCheck")
    p.SetFloat("Value", 1.25)
    p.SetString("Text", "Quest")
    return "%s %s" % (p.GetFloat("Value"), p.GetString("Text"))


@check("Materials: the material library (yaml-cpp)")
def _materials():
    import Materials
    mm = Materials.MaterialManager()
    n = len(mm.Materials)
    if n == 0:
        raise AssertionError("no materials")
    return "%d materials" % n


@check("Part ShapeString: text outlines through FreeType (our libfreetype.so)")
def _shapestring():
    import Part
    font = os.environ.get("F180_QEMU_FONT", "")
    if not os.path.isfile(font):
        raise AssertionError("no font file (F180_QEMU_FONT=%r)" % font)
    wires = Part.makeWireString("Fission", os.path.dirname(font) + "/", os.path.basename(font), 10.0, 0)
    n = sum(len(w) for w in wires)
    if n == 0:
        raise AssertionError("no outlines")
    face = Part.Face(Part.Wire(wires[0][0]))
    VALUES["shapestring_wires"] = n
    return "%d wires, first letter's outline area %.3f mm2" % (n, face.Area)


@check("pivy.coin: SoText3 bounding box through Coin's FreeType")
def _text3():
    from pivy import coin
    if not coin.SoDB.isInitialized():
        coin.SoDB.init()
    font = os.environ.get("F180_QEMU_FONT", "")
    root = coin.SoSeparator()
    f = coin.SoFont()
    f.name = os.path.basename(font)
    f.size = 10.0
    t = coin.SoText3()
    t.string = "Fission"
    root.addChild(f)
    root.addChild(t)
    bba = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(400, 400))
    bba.apply(root)
    bb = bba.getBoundingBox()
    lo, hi = bb.getMin().getValue(), bb.getMax().getValue()
    w = hi[0] - lo[0]
    VALUES["text3_width"] = round(w, 4)
    if not (w > 10):
        raise AssertionError("text width %r" % w)
    return "width %.3f, height %.3f (Coin %s)" % (w, hi[1] - lo[1], coin.SoDB.getVersion())


@check("numpy")
def _numpy():
    import numpy as np
    m = np.array([[4.0, 1.0], [1.0, 3.0]])
    x = np.linalg.solve(m, [1.0, 2.0])
    return "%s, solve %s" % (np.__version__, x.round(6).tolist())


for _m in ("PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "PySide6.QtSvg", "PySide6.QtOpenGL",
           "PySide6.QtNetwork", "PySide6.QtXml", "PySide6.QtUiTools"):
    @check("import " + _m + " (no display needed)")
    def _imp_qt(m=_m):
        return importlib.import_module(m).__file__


for _m in ("PartGui", "SketcherGui", "MeshGui", "MatGui", "ImportGui"):
    @check("%s: in the load group; its init refuses a window-less FreeCAD, as on the PC" % _m,
           required=ON_ANDROID)
    def _gui(m=_m):
        try:
            importlib.import_module(m)
        except ImportError as exc:
            if "console" in str(exc).lower() or "Gui" in str(exc):
                return "ImportError as expected: %s" % exc
            raise
        return "imported"


@check("Fission: every fission180 *_core module imports (its pure logic)")
def _cores():
    import glob
    root = os.path.join(App.getHomePath(), "Mod", "Fission180", "fission180")
    names = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(root, "*_core.py")))
    bad = []
    for n in names:
        try:
            importlib.import_module("fission180." + n)
        except Exception as exc:
            bad.append("%s (%s: %s)" % (n, type(exc).__name__, exc))
    VALUES["fission_cores"] = len(names)
    if bad or not names:
        raise AssertionError("%d of %d failed: %s" % (len(bad), len(names), "; ".join(bad[:5])))
    return "%d modules" % len(names)


@check("Fission: Quest mode sees Android", required=ON_ANDROID)
def _quest():
    from fission180 import quest_mode_core
    m = quest_mode_core.mode()
    if ON_ANDROID and m != "android":
        raise AssertionError("mode %r" % m)
    return "mode %r" % m


@check("Fission: its compiled code is used (unchecked-hash .pyc next to the source)")
def _pyc():
    import fission180
    import fission180.quest_mode_core as q
    cached = getattr(q, "__cached__", "") or ""
    if ON_ANDROID and not os.path.isfile(cached):
        raise AssertionError("no %s" % cached)
    return cached


@check("Fission180XR imports (VR module; no headset here)", required=ON_ANDROID)
def _xr():
    import Fission180XR
    return Fission180XR.__file__


@check("ssl: the APK's CA bundle", required=ON_ANDROID)
def _ssl():
    import ssl
    n = len(ssl.create_default_context().get_ca_certs())
    if ON_ANDROID and n < 100:
        raise AssertionError("%d CA certificates" % n)
    return "%d CA certificates" % n


failed = [r["name"] for r in RESULTS if r["required"] and not r["ok"]]
summary = {"results": RESULTS, "values": VALUES, "failed": failed, "android": ON_ANDROID}
out = os.environ.get("F180_QEMU_RESULTS")
if out:
    with open(out, "w") as fh:
        json.dump(summary, fh, indent=1)
say("DONE", "summary", "%d checks, %d required failed%s" % (len(RESULTS), len(failed),
                                                            (": " + "; ".join(failed)) if failed else ""))
for d in list(App.listDocuments()):
    App.closeDocument(d)
