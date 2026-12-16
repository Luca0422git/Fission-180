# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180: pivy for the Quest, run on the Quest build of CPython 3.11 (Android's bionic under qemu).

Run by tools/fission180/android/deps/pivy/build.sh (qemu step). Prints one line per check, then
"N/M checks passed". Exercises what FreeCAD and Fission do with pivy.coin: build scene graphs and set
fields, read and write Open Inventor text, bounding boxes, ray picks (VR's laser), Python callbacks
called from C++ (sensors, SoCallback), Sb* maths, and C++ <-> pivy hand-over of nodes through SWIG's
runtime (FreeCAD's Base::Interpreter().createSWIGPointerObj / convertSWIGPointerObj), and the two
pivy fixes build.sh applies (pivy-typemaps-leak.patch: a str turned into an SbName / SbString leaks
nothing; pivy-cast-type-cache.patch: a returned node or field costs about as much as a cached type
query, not a scan of every SWIG type; docs/fission180/quest-native/efficiency/vr-frame.md E3-02).
No GL context: nothing here draws (drawing is W1's gl4es proof and the headset's job).
"""

import os
import sys
import tempfile
import time

EXPECT_EXT_SUFFIX = sys.argv[1] if len(sys.argv) > 1 else ".cpython-311.so"
results = []


def check(name, fn):
    t0 = time.perf_counter()
    try:
        detail = fn()
        results.append(True)
        print(f"[Fission 180] OK   {name}: {detail} ({time.perf_counter() - t0:.2f} s under qemu)")
    except Exception as exc:  # report every failure, keep checking
        results.append(False)
        print(f"[Fission 180] FAIL {name}: {type(exc).__name__}: {exc}")


coin = None


def import_pivy():
    global coin
    t0 = time.perf_counter()
    import pivy
    from pivy import coin as c
    coin = c
    took = time.perf_counter() - t0
    so = c._coin.__file__
    assert so.endswith("/_coin" + EXPECT_EXT_SUFFIX), so
    assert pivy.__version__ == "0.6.9", pivy.__version__
    version = c.SoDB.getVersion()
    assert version.split()[-1] == "4.0.9", version      # "SIM Coin 4.0.9"
    assert c.SoDB.isInitialized()
    import importlib.util
    pyc = importlib.util.cache_from_source(c.__file__)
    flags = int.from_bytes(open(pyc, "rb").read(8)[4:8], "little")
    assert flags == 1, f"{pyc}: flags {flags}"         # hash-based, never checked against the .py
    return (f"pivy {pivy.__version__}, Coin {version}, {os.path.basename(so)}, "
            f"coin.py from {os.path.basename(pyc)} (unchecked-hash); import took {took:.2f} s under qemu")


def scene_and_fields():
    root = coin.SoSeparator()
    tr = coin.SoTransform()
    tr.translation.setValue(10, 20, 30)
    tr.rotation.setValue(coin.SbVec3f(0, 0, 1), 0.5)
    mat = coin.SoMaterial()
    mat.diffuseColor.setValue(0.8, 0.2, 0.1)
    mat.transparency.setValue(0.25)
    coords = coin.SoCoordinate3()
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    coords.point.setValues(0, len(pts), pts)
    faces = coin.SoIndexedFaceSet()
    faces.coordIndex.setValues(0, 10, [0, 1, 2, 3, -1, 4, 5, 6, 7, -1])
    for n in (tr, mat, coords, faces):
        root.addChild(n)
    assert root.getNumChildren() == 4
    assert coords.point.getNum() == 8
    assert abs(coords.point[6][2] - 1.0) < 1e-6
    assert list(faces.coordIndex.getValues()) == [0, 1, 2, 3, -1, 4, 5, 6, 7, -1]
    assert abs(mat.transparency[0] - 0.25) < 1e-6
    t = tr.translation.getValue()
    assert (t[0], t[1], t[2]) == (10, 20, 30)
    sw = coin.SoSwitch()
    sw.whichChild = coin.SO_SWITCH_ALL
    assert sw.whichChild.getValue() == -3
    faces.setName("f180_faces")
    return "SoTransform/SoMaterial/SoCoordinate3/SoIndexedFaceSet fields set and read back"


def bounding_box():
    root = coin.SoSeparator()
    tr = coin.SoTranslation()
    tr.translation.setValue(5, 0, 0)
    cube = coin.SoCube()
    cube.width, cube.height, cube.depth = 2, 4, 6
    root.addChild(tr)
    root.addChild(cube)
    act = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(800, 600))
    act.apply(root)
    box = act.getBoundingBox()
    lo, hi = box.getMin().getValue(), box.getMax().getValue()
    assert [round(v, 4) for v in lo] == [4, -2, -3] and [round(v, 4) for v in hi] == [6, 2, 3], (lo, hi)
    return f"cube 2x4x6 at x=5: min {tuple(round(v, 3) for v in lo)} max {tuple(round(v, 3) for v in hi)}"


IV = b"""#Inventor V2.1 ascii
Separator {
  DEF f180_mat Material { diffuseColor 0 0.5 1 }
  Translation { translation 0 0 -10 }
  DEF f180_sphere Sphere { radius 3 }
}
"""


def read_iv():
    inp = coin.SoInput()
    inp.setBuffer(IV)
    root = coin.SoDB.readAll(inp)
    assert root is not None, "SoDB.readAll returned None"
    root.ref()
    sa = coin.SoSearchAction()
    sa.setName(coin.SbName("f180_sphere"))
    sa.setInterest(coin.SoSearchAction.FIRST)
    sa.apply(root)
    path = sa.getPath()
    assert path is not None
    sphere = path.getTail()
    assert sphere.getTypeId() == coin.SoSphere.getClassTypeId()
    assert abs(sphere.radius.getValue() - 3) < 1e-6
    sa.reset()
    sa.setType(coin.SoMaterial.getClassTypeId())
    sa.setInterest(coin.SoSearchAction.ALL)
    sa.apply(root)
    found = sa.getPaths().getLength()
    named = coin.SoNode.getByName("f180_mat")
    assert named is not None and named.isOfType(coin.SoMaterial.getClassTypeId())
    root.unref()
    return f"Inventor text read, sphere r=3 found by name, {found} material(s) by type"


def write_iv():
    root = coin.SoSeparator()
    c = coin.SoCone()
    c.bottomRadius = 1.5
    root.addChild(c)
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "out.iv")
        out = coin.SoOutput()
        assert out.openFile(f)
        coin.SoWriteAction(out).apply(root)
        out.closeFile()
        text = open(f).read()
    assert text.startswith("#Inventor V2.1 ascii") and "bottomRadius 1.5" in text, text[:200]
    return f"SoWriteAction wrote {len(text)} bytes of Inventor text"


def ray_pick():
    root = coin.SoSeparator()
    tr = coin.SoTranslation()
    tr.translation.setValue(0, 0, -5)
    cube = coin.SoCube()
    root.addChild(tr)
    root.addChild(cube)
    rp = coin.SoRayPickAction(coin.SbViewportRegion(800, 600))
    rp.setRay(coin.SbVec3f(0, 0, 10), coin.SbVec3f(0, 0, -1))
    rp.apply(root)
    pp = rp.getPickedPoint()
    assert pp is not None, "nothing picked"
    p = pp.getPoint().getValue()
    assert abs(p[2] - (-4.0)) < 1e-4, p
    tail = pp.getPath().getTail()
    assert tail.getTypeId() == coin.SoCube.getClassTypeId()
    return f"ray down -z hit the cube's front face at z={p[2]:.3f} (VR laser picking path)"


def python_callbacks():
    calls = []

    def on_change(data, sensor):
        calls.append(("sensor", data))

    node = coin.SoTranslation()
    sensor = coin.SoFieldSensor(on_change, "f180")
    sensor.attach(node.translation)
    node.translation.setValue(1, 2, 3)
    coin.SoDB.getSensorManager().processDelayQueue(True)

    def cb(data, action):
        if action.isOfType(coin.SoCallbackAction.getClassTypeId()):
            calls.append(("SoCallback", data))

    root = coin.SoSeparator()
    c = coin.SoCallback()
    c.setCallback(cb, 42)
    root.addChild(c)
    coin.SoCallbackAction().apply(root)
    sensor.detach()
    assert ("sensor", "f180") in calls and ("SoCallback", 42) in calls, calls
    return f"{len(calls)} Python callbacks called from Coin (SoFieldSensor, SoCallback)"


def sb_maths():
    r = coin.SbRotation(coin.SbVec3f(0, 0, 1), 3.141592653589793 / 2)
    v = r.multVec(coin.SbVec3f(1, 0, 0)).getValue()
    assert abs(v[0]) < 1e-6 and abs(v[1] - 1) < 1e-6, v
    m = coin.SbMatrix()
    m.setTransform(coin.SbVec3f(1, 2, 3), r, coin.SbVec3f(2, 2, 2))
    p = m.multVecMatrix(coin.SbVec3f(1, 0, 0)).getValue()
    assert [round(x, 5) for x in p] == [1, 4, 3], p
    a = coin.SbVec3f(1, 2, 3)
    b = coin.SbVec3f(4, 5, 6)
    assert abs(a.dot(b) - 32) < 1e-6
    c = a.cross(b).getValue()
    assert [round(x, 5) for x in c] == [-3, 6, -3]
    return "SbRotation, SbMatrix.setTransform, SbVec3f dot/cross"


def swig_interop():
    import f180_swigcheck as s
    capsule, ntypes = s.runtime_info()
    assert capsule == "swig_runtime_data4.type_pointer_capsule", capsule
    sep = s.make_separator()
    assert isinstance(sep, coin.SoSeparator), type(sep)
    cube = sep.getChild(0)
    assert cube.getName() == "f180_cube" and abs(cube.width.getValue() - 2.5) < 1e-6
    g = coin.SoGroup()
    for _ in range(3):
        g.addChild(coin.SoCube())
    name, children, refs = s.node_info(g)
    assert (name, children) == ("Group", 3), (name, children)
    name2, children2, _ = s.node_info(sep)
    assert (name2, children2) == ("Separator", 1)
    return (f"C++ (SWIG 4.3.1 external runtime, as FreeCAD's Base) -> pivy SoSeparator and pivy -> C++ "
            f"SoNode both work; capsule {capsule}, {ntypes} SWIG types shared")


def str_names_leak_nothing():
    # pivy-typemaps-leak.patch. Unpatched pivy 0.6.9 keeps one bytes object per str turned into an
    # SbName / SbString (1 Python block, 33 + len(name) bytes, per call) and disowns an SbName object
    # passed in (its C++ object is never freed). Counted, not timed.
    import gc
    t = coin.SoTransform()
    t.ref()
    sa = coin.SoSearchAction()
    mfn = coin.SoMFName()
    mfs = coin.SoMFString()
    cases = [
        ("getField(str)", lambda: t.getField("translation")),
        ("field as attribute", lambda: t.translation),
        ("setName(str)", lambda: t.setName("f180_name")),
        ("SoSearchAction.setName(str)", lambda: sa.setName("f180_name")),
        ("SoMFString.set1Value(str)", lambda: mfs.set1Value(0, "f180_text")),
        ("SoMFName.setValues([str, int])", lambda: mfn.setValues(0, 2, ["f180_name", 77])),
    ]
    n = 4000
    per = {}
    for name, fn in cases:
        for _ in range(100):
            fn()
        gc.collect()
        b0 = sys.getallocatedblocks()
        for _ in range(n):
            fn()
        gc.collect()
        per[name] = (sys.getallocatedblocks() - b0) / n
    leaking = {k: round(v, 3) for k, v in per.items() if v > 0.01}
    assert not leaking, f"Python blocks kept per call: {leaking}"
    nm = coin.SbName("translation")
    assert type(t.getField(nm)) is coin.SoSFVec3f
    assert nm.thisown, "an SbName passed in was disowned (its C++ object is never freed)"
    t.unref()
    worst = max(per.values())
    return (f"{len(cases)} kinds of call x {n}: at most {worst:.4f} Python blocks kept per call "
            f"(unpatched: 1); an SbName passed in stays owned by Python")


def autocast_types_and_cost():
    # pivy-cast-type-cache.patch: the same Python types as before, without a scan of every SWIG type
    # per returned node or field. Cost compared with coin.cast(field, "SoSFVec3f") (a query SWIG
    # itself caches) in the same process and thread CPU time: unpatched 31-63 times that (measured here
    # and under qemu), patched 2.6-5.6 (getField, getChild); the limit sits between, at 12.
    t = coin.SoTransform()
    t.ref()
    sep = coin.SoSeparator()
    sep.ref()
    sep.addChild(t)
    f = t.getField("translation")
    assert type(f) is coin.SoSFVec3f and type(t.translation) is coin.SoSFVec3f
    assert type(t.getField("rotation")) is coin.SoSFRotation
    assert type(sep.getChild(0)) is coin.SoTransform
    assert type(coin.cast(f, "SFVec3f")) is coin.SoSFVec3f and type(coin.cast(f, "SoSFVec3f")) is coin.SoSFVec3f
    assert type(coin.cast(t, "Transform")) is coin.SoTransform and type(coin.cast(t, "SoNode")) is coin.SoNode
    t.setName("f180_autocast")
    assert type(coin.SoNode.getByName("f180_autocast")) is coin.SoTransform
    sa = coin.SoSearchAction()
    sa.setName("f180_autocast")
    sa.apply(sep)
    path = sa.getPath()
    assert type(path) is coin.SoPath and type(path.getTail()) is coin.SoTransform
    assert type(path.getHead()) is coin.SoSeparator
    calc = coin.SoCalculator()
    calc.ref()
    calc.setName("f180_calc")
    assert type(coin.SoEngine.getByName("f180_calc")) is coin.SoCalculator
    assert type(calc.getField("a")) is coin.SoMFFloat
    calc.unref()

    def cpu_us(fn, n=1000):
        for _ in range(50):
            fn()
        best = None
        for _ in range(5):
            a = time.thread_time()
            for _ in range(n):
                fn()
            el = time.thread_time() - a
            best = el if best is None else min(best, el)
        return best / n * 1e6

    ref_us = cpu_us(lambda: coin.cast(f, "SoSFVec3f"))
    get_us = cpu_us(lambda: t.getField("translation"))
    child_us = cpu_us(lambda: sep.getChild(0))
    ratio = max(get_us, child_us) / ref_us
    sep.unref()
    t.unref()
    assert ratio < 12, f"getField {get_us:.1f} us, getChild {child_us:.1f} us = {ratio:.0f} x a cached cast ({ref_us:.1f} us)"
    return (f"nodes, fields, paths, engines autocast to the same types; getField(str) {get_us:.1f} us, "
            f"getChild {child_us:.1f} us, cached cast {ref_us:.1f} us (thread CPU under qemu: {ratio:.1f} x, "
            f"unpatched 31-63 x)")


for name, fn in [("import pivy.coin", import_pivy), ("scene graph and fields", scene_and_fields),
                 ("bounding box", bounding_box), ("read Inventor text", read_iv),
                 ("write Inventor text", write_iv), ("ray pick", ray_pick),
                 ("Python callbacks from C++", python_callbacks), ("Sb maths", sb_maths),
                 ("SWIG hand-over (FreeCAD's way)", swig_interop),
                 ("str names leak nothing", str_names_leak_nothing),
                 ("autocast: same types, no type-table scan", autocast_types_and_cost)]:
    if coin is None and name != "import pivy.coin":
        results.append(False)
        print(f"[Fission 180] FAIL {name}: pivy.coin did not import")
        continue
    check(name, fn)
print(f"[Fission 180] {sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
