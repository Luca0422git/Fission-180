# Edits of early steps, there and back, each on its own design: later steps must find their edges and
# faces again and the part must be the same as before (FUZZ_SCRIPT of timeline-undo-window-fuzz.py;
# FUZZ_VAR: now, reopen = saved and opened first, undo = undone and redone in between).
VAR = os.environ.get("FUZZ_VAR", ""); WHICH = [w for w in os.environ.get("FUZZ_CASES", "").split(",") if w]
BIG = {"normal": [0, 0, 1], "at": {"axis": "z", "value": 0}, "count": 1}
def make(w=80, d=50, h=12, r=6, taper=0, x=20):
    ai("new_design", name="R")
    ai("create_sketch", plane="XY", geometry=[{"rect": [0, 0, w, d], "name": "base"}])
    ai("extrude", profile="Sketch1", distance=h)
    if taper: ai("edit_step", step="Extrude1", set={"taper": taper})
    ai("fillet", edges={"type": "line", "parallel": [0, 0, 1], "count": 4}, radius=4)
    ai("create_sketch", face=TOP, geometry=[{"circle": [x, 25, r], "name": "b"}])
    ai("extrude", profile="Sketch2", distance=15)
    ai("fillet", edges={"type": "circle", "radius": r, "at": {"axis": "z", "value": "max"}, "count": 1}, radius=1.5)
    ai("hole", face={"normal": [0, 0, 1], "at": {"axis": "z", "value": h}, "count": 1}, at=[60, 25, h], diameter=7, depth=6)
    ai("chamfer", edges={"type": "circle", "radius": 3.5, "at": {"axis": "z", "value": h}, "count": 1}, distance=0.5)
    if not taper:
        ai("create_sketch", face={"normal": [1, 0, 0], "at": {"axis": "x", "value": "max"}, "count": 1}, geometry=[{"circle": [25, 6, 2]}])
        ai("extrude", profile="Sketch3", distance=5, operation="join")
    settle(.1)
def body(): return {i.name: (i.status, shape_sig(App.ActiveDocument.getObject(i.name))) for i in items()}
def dim(c, v, s="Sketch1"): return ai("set_sketch_dimension", sketch=s, constraint=c, value=v)[1]
def ed(s, **k): return ai("edit_step", step=s, set=k)[1]
def ins_at(): W().roll_here("Fillet1"); settle(.1); ai("primitive", kind="cylinder", plane="XY", x=40, y=40, diameter=6, height=60, operation="cut"); settle(.1); W().step("end"); settle(.2)
def ins_un(): W().delete(["Primitive1"])
def sup(n, on): W().select([n]); W().suppress_selected(on)
_rn = [0]
def RN(): _rn[0] += 1; return _rn[0]
def ro():
    d = App.ActiveDocument; p = "/tmp/rf_%s_%d_%d.FCStd" % (VAR, os.getpid(), RN()); d.saveAs(p); App.closeDocument(d.Name); settle(); App.openDocument(p); settle(.6)
CASES = [("insert cut", ins_at, ins_un, None),
 ("taper 5", lambda: ed("Extrude1", taper=5), lambda: ed("Extrude1", taper=0), None),
 ("taper -5", lambda: ed("Extrude1", taper=-5), lambda: ed("Extrude1", taper=0), None),
 ("fillet r 8", lambda: ed("Fillet1", radius=8), lambda: ed("Fillet1", radius=4), None),
 ("sup fillet", lambda: sup("Fillet1", True), lambda: sup("Fillet1", False), None),
 ("sup boss", lambda: sup("Extrude2", True), lambda: sup("Extrude2", False), None),
 ("width 100", lambda: dim("base.width", 100), lambda: dim("base.width", 80), dict(w=100)),
 ("width 66", lambda: dim("base.width", 66), lambda: dim("base.width", 80), dict(w=66)),
 ("depth 90", lambda: dim("base.height", 90), lambda: dim("base.height", 50), None),
 ("height 30", lambda: ed("Extrude1", distance=30), lambda: ed("Extrude1", distance=12), None),
 ("height 7", lambda: ed("Extrude1", distance=7), lambda: ed("Extrude1", distance=12), None),
 ("boss x 30", lambda: dim("b.x", 30, "Sketch2"), lambda: dim("b.x", 20, "Sketch2"), dict(x=30)),
 ("rename", lambda: ops_.rename(App.ActiveDocument, "Extrude1", "Base"), lambda: ops_.rename(App.ActiveDocument, "Extrude1", "Extrude1"), None)]
from fission180 import timeline_ops as ops_
def reds(): return {i.display: i.message[:70] for i in items() if i.status != "ok"}
def dif(a, b):
    k = sorted((k for k in {**a, **b} if a.get(k) != b.get(k)), key=lambda n: int(n[-1]) + (n not in a or n not in b))
    return k + [(a.get(k[0]), b.get(k[0]))] if k else []
for name, there, back, kw in CASES:
    if WHICH and not any(w in name for w in WHICH): continue
    for dn in list(App.listDocuments()): App.closeDocument(dn)
    settle(.1); make()
    if reds() or len(items()) != 10: say("SETUP", [(i.name, i.status) for i in items()])
    if VAR == "reopen": ro()
    start = body(); r0 = reds(); u = App.ActiveDocument.UndoCount
    there(); settle(.1); got = body(); r1 = reds()
    if VAR == "undo":
        n = App.ActiveDocument.UndoCount - u
        for _ in range(n): undo()
        if dif(start, body()): say("BAD undone", name, dif(start, body()), reds())
        for _ in range(n): redo()
        if dif(got, body()): say("BAD redone", name, dif(got, body()), reds())
    back(); settle(.1); r2 = reds(); d2 = dif(start, body()); d1 = []
    if kw is not None: make(**kw); d1 = dif(body(), got)
    say(("ok   " if not (r1 or r2 or d2 or d1) else "BAD  ") + name, "| red at start", r0, "| red there", r1, "| red back", r2, "| back differs", d2, "| from fresh differs", d1)
