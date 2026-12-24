"""The timeline and Undo fuzzer in the real window (see timeline-undo.md). Start FreeCAD on a virtual
screen with this file, the module linked into its profile (as tools/fission180/run_tests.sh does), and:
FUZZ_OUT (the file the findings go to: lines "FZ BAD ..."), FUZZ_SEED, FUZZ_DESIGN (part, bodies,
comps, mix), FUZZ_T (seconds), FUZZ_KINDS (which actions), FUZZ_WATCH (steps to follow),
FUZZ_SCRIPT (a file of steps to run instead: build(), T(name, action), undo(), redo(), sig())."""
import os, random, sys, tempfile, time, traceback, faulthandler
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
faulthandler.enable(sys.__stderr__)
SEED = int(os.environ.get("FUZZ_SEED", "1")); N = int(os.environ.get("FUZZ_N", "60"))
DESIGN = os.environ.get("FUZZ_DESIGN", "part"); LIMIT = float(os.environ.get("FUZZ_T", "100"))
R = random.Random(SEED); BAD = []; HOST = {}
T0 = time.time()
OUT = open(os.environ["FUZZ_OUT"], "w")

def say(*a):
    OUT.write("FZ " + " ".join(str(x) for x in a) + "\n"); OUT.flush()
def bad(w):
    BAD.append(w); say("BAD seed=%d %s: %s" % (SEED, DESIGN, w))

def ai(tool, /, **args):
    from fission180.ai import bridge, executor
    if "h" not in HOST: HOST["h"] = bridge.GuiHost()
    a = executor.run(tool, args, HOST["h"])
    if a.get("is_error"): say("  ai", tool, "ERR", a["text"][:160].replace("\n", " "))
    return a.get("text", ""), a.get("is_error")

def settle(t=0.12):
    """Events until the design rests: deferred settle, after_undo, polls done."""
    from fission180 import timeline_ops as ops
    app = QtWidgets.QApplication.instance()
    end = time.time() + t; hard = time.time() + 30
    while time.time() < end and time.time() < hard:
        n = seq()
        app.processEvents(QtCore.QEventLoop.AllEvents, 20)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        if seq() != n: end = time.time() + t
        time.sleep(0.003)
class Obs:
    n = 0
    def slotRecomputedDocument(self, d): Obs.n += 1
    def slotUndoDocument(self, d): Obs.n += 1
def seq(): return Obs.n

def r3(x): 
    x = round(x, 3); return 0.0 if x == 0 else x
def shape_sig(o):
    s = getattr(o, "Shape", None)
    if s is None: return None
    if s.isNull(): return "null"
    try:
        b = s.BoundBox
        if s.Solids: 
            c = s.Solids[0].CenterOfMass if len(s.Solids)==1 else s.CenterOfGravity
            return (r3(s.Volume), len(s.Faces), len(s.Solids), r3(c.x), r3(c.y), r3(c.z))
        return ("len", r3(s.Length), len(s.Edges))
    except Exception as e: return "err %s" % e

def sig(doc):
    from fission180 import timeline_ops as ops
    out = {}
    for o in doc.Objects:
        d = {}
        t = o.TypeId
        st = list(o.State)
        d["err"] = ("Invalid" in st or "Error" in st) and not ops.is_suppressed(o) and t not in ("PartDesign::Body", "PartDesign::FeatureBase")
        if t.startswith(("PartDesign::", "Sketcher::", "Part::", "App::Part")) :
            d["shape"] = shape_sig(o) if t != "App::Part" else None
            p = o.Placement
            d["pl"] = tuple(r3(v) for v in (*p.Base, *p.Rotation.toEuler())) if hasattr(o, "Placement") else None
            if t in ("PartDesign::Body","App::Part"): d["tip"] = getattr(getattr(o,"Tip",None),"Name",None); d["group"] = tuple(x.Name for x in o.Group)
            d["vis"] = bool(o.ViewObject.Visibility) if o.ViewObject else None
            d["label"] = o.Label
        out[o.Name] = d
    tl = ops.timeline(doc)
    out["@tl"] = {"steps": tuple((i.name, i.suppressed, i.state, i.status, i.group, i.display, i.body) for i in tl.items), "note": ops.marker_note(doc)}
    from fission180 import timeline_ui
    w = timeline_ui.widget(); w.refresh()
    out["@ui"] = {"titles": tuple(w.all_titles())}
    return out

def diff(a, b):
    out = []
    for k in sorted(set(a) | set(b)):
        if k not in a: out.append("+%s" % k); continue
        if k not in b: out.append("-%s" % k); continue
        for f in a[k]:
            if a[k][f] != b[k].get(f):
                x, y = a[k][f], b[k].get(f)
                if f == "steps":
                    x = [i for i in x if i not in y]; y = [i for i in b[k][f] if i not in a[k][f]]
                out.append("%s.%s: %s -> %s" % (k, f, x, y))
    return "; ".join(out)

TOP = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
def build():
    ai("new_design", name="Fuzz")
    if DESIGN == "part":
        ai("set_parameter", name="h", value=12, unit="mm")
        ai("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 80, 50], "name": "base"}])
        ai("extrude", profile="Sketch1", distance="h")
        ai("set_model_parameter", step="Extrude1", label="Distance", expression="h")
        ai("create_sketch", face=TOP, geometry=[{"circle": [20, 25, 6]}])
        ai("extrude", profile="Sketch2", distance=15)
        ai("fillet", edges={"type": "circle", "radius": 6, "at": {"axis": "z", "value": "max"}, "count": 1}, radius=1.5)
        ai("hole", face={"normal": [0, 0, 1], "at": {"axis": "z", "value": 12}, "count": 1} , at=[60, 25, 12], diameter=8, depth=6)
        ai("rectangular_pattern", features=["Extrude2"], direction="X", quantity=2, distance=20, distribution="spacing")
        ai("construct_plane", preset="OffsetPlane", refs=[{"plane": "XY"}], distance=25)
        ai("fillet", edges={"type": "line", "parallel": [0, 0, 1], "at": {"axis": "z", "value": 6}, "count": 4}, radius=4)
        ai("chamfer", edges={"type": "line", "at": {"axis": "z", "value": "min"}, "count": 4}, distance=1)
    elif DESIGN == "bodies":
        ai("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 60, 40], "name": "base"}])
        ai("extrude", profile="Sketch1", distance=10)
        ai("primitive", kind="box", plane="XY", x=40, y=10, length=40, width=20, height=20, operation="new_body")
        ai("primitive", kind="cylinder", plane="XY", x=-30, y=0, diameter=10, height=30, operation="new_body")
        ai("move_copy", bodies=["Primitive2"], move_type="translate", dx=5)
        ai("combine", target="Extrude1", tools=["Primitive1"], operation="cut", keep_tools=True)
        ai("mirror", bodies=["Primitive2"], plane="YZ")
        ai("create_sketch", plane="XY", geometry=[{"circle": [30, 20, 5]}])
        ai("extrude", profile="Sketch2", distance=30, operation="cut")
        ai("shell", faces=TOP, thickness=2)
        ai("split_body", body="Extrude1", tool="XZ")
    elif DESIGN == "comps":
        ai("new_component", label="Base")
        ai("create_sketch", plane="XY", geometry=[{"rect": [-30, -30, 30, 30]}])
        ai("extrude", profile="Sketch1", distance=10)
        ai("new_component", label="Wheel")
        ai("create_sketch", plane="XY", offset=20, geometry=[{"circle": [30, 0, 10]}])
        ai("extrude", profile="Sketch2", distance=5)
        ai("fillet", edges={"type": "circle", "radius": 10, "count": 2}, radius=1)
        ai("pattern_components", component="Wheel", kind="circular", axis="Z", quantity=3)
        ai("move_copy", components=["Base"], move_type="translate", dz=-5)
        ai("position", action="capture")
    elif DESIGN == "mix":
        ai("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 60, 40], "name": "base"}])
        ai("extrude", profile="Sketch1", distance=20)
        ai("draft", plane="XY", faces={"along": [0, 0, 1], "type": "plane", "count": 4}, angle=3)
        ai("shell", faces=TOP, thickness=3)
        ai("press_pull", faces={"normal": [0, 0, -1], "at": {"axis": "z", "value": "min"}, "count": 1}, distance=4)
        ai("create_sketch", plane="XZ", geometry=[{"rect": [70, 0, 80, 10]}])
        ai("revolve", profile="Sketch2", axis="Z", angle=90)
        ai("primitive", kind="cylinder", plane="XY", x=-40, y=0, diameter=10, height=30, operation="new_body")
        ai("thread", faces={"type": "cylinder", "radius": 5, "count": 1}, modeled=False)
        ai("chamfer", edges={"type": "circle", "radius": 5, "at": {"axis": "z", "value": "max"}, "count": 1}, distance=1)
    settle(0.5)

def items(): 
    from fission180 import timeline_ops as ops
    return ops.timeline(App.ActiveDocument).items

def do_op():
    from fission180 import timeline_ui, timeline_ops as ops
    w = timeline_ui.widget(); w.refresh(force=True)
    its = items()
    if not its: return None
    it = R.choice(its); n = it.name
    kinds = os.environ.get("FUZZ_KINDS", "move move move suppress suppress unsuppress delete roll roll end group ungroup gmove gsup rename step edit edit param dim add add").split()
    k = R.choice(kinds)
    groups = sorted({i.group for i in its if i.group})
    try:
        if k == "move":
            slot = R.randint(0, len(its)); return "move %s->%d" % (n, slot), w.move_step(n, slot)
        if k == "suppress": w.select([n]); return "suppress %s" % n, w.suppress_selected(True)
        if k == "unsuppress":
            s = [i.name for i in its if i.suppressed]
            if not s: return None
            m = R.choice(s); w.select([m]); return "unsuppress %s" % m, w.suppress_selected(False)
        if k == "delete":
            m = [n] if R.random() < .7 else R.sample([i.name for i in its], min(2, len(its)))
            return "delete %s" % m, w.delete(m)
        if k == "roll": return "roll %s" % n, w.roll_here(n)
        if k == "end": return "end", w.step("end")
        if k == "step":
            q = R.choice(["start", "prev", "next"]); return "step " + q, w.step(q)
        if k == "group":
            a = R.randint(0, len(its) - 1); b = min(len(its), a + R.randint(2, 4)); names = [i.name for i in its[a:b]]
            return "group %s" % names, ops.group(App.ActiveDocument, names)
        if k in ("ungroup", "gmove", "gsup"):
            if not groups: return None
            g = R.choice(groups)
            if k == "ungroup": return "ungroup " + g, w.ungroup(g)
            if k == "gsup": 
                on = R.random() < .5; return "gsup %s %s" % (g, on), w.suppress_group(g, on)
            slot = R.randint(0, len(its)); return "gmove %s->%d" % (g, slot), w.move_group(g, slot)
        if k == "rename": t = "N%d" % R.randint(0, 99); return "rename %s %s" % (n, t), ops.rename(App.ActiveDocument, n, t)
        if k == "edit":
            v = R.choice([1, 2, 3, 5, 8, 14, 22])
            key = R.choice(["distance", "radius", "thickness", "angle", "diameter", "depth", "quantity"])
            if n.startswith(("Sketch", "Plane")): return None
            for key in ("distance", "radius", "thickness", "quantity", "diameter", "angle"):
                t, e = ai("edit_step", step=n, set={key: v})
                if not e: break
                if "no setting" not in t and "cannot" not in t and "has no" not in t: pass
            return "edit %s %s=%s" % (n, key, v), t[:80]
        if k == "param": v = R.choice([4, 8, 12, 20]); return "param h=%d" % v, ai("set_parameter", name="h", value=v, unit="mm")[0][:60]
        if k == "dim": v = R.choice([40, 60, 80, 100]); return "dim base.width=%d" % v, ai("set_sketch_dimension", sketch="Sketch1", constraint="base.width", value=v)[0][:60]
        if k == "add":
            z = R.randint(0, 20); 
            if R.random() < .5:
                x, y = R.randint(5, 70), R.randint(5, 40)
                return "add prim", ai("primitive", kind="cylinder", plane="XY", x=x, y=y, diameter=6, height=30, operation=R.choice(["join", "cut", "new_body"]))[0][:60]
            return "add sketch", ai("create_sketch", plane="XY", offset=z, geometry=[{"circle": [20, 20, 5]}])[0][:60]
    except ops.TimelineError as e: return "%s %s" % (k, n), "refused: %s" % e
    except Exception as e:
        bad("%s %s raised %s" % (k, n, traceback.format_exc()[-600:])); return "%s %s" % (k, n), "raised"

WATCH = os.environ.get("FUZZ_WATCH", "")
def watch(w):
    for n in WATCH.split():
        o = App.ActiveDocument.getObject(n)
        if o: say("    >", w, n, shape_sig(o), "on", o.BaseFeature.Name if getattr(o, "BaseFeature", None) else None, shape_sig(o.BaseFeature) if getattr(o, "BaseFeature", None) else None, getattr(o, "Base", None) and o.Base[1], o.State)
def undo():
    t = App.ActiveDocument.UndoNames[:1]; Gui.runCommand("Std_Undo"); settle(); watch("undo %s" % t)
def redo():
    t = App.ActiveDocument.RedoNames[:1]; Gui.runCommand("Std_Redo"); settle(); watch("redo %s" % t)

def open_step(doc, when):
    if doc.HasPendingTransaction or App.getActiveTransaction():
        bad("open undo step %s after %s (undo %s)" % (App.getActiveTransaction(), when, doc.UndoNames[:2]))
        App.closeActiveTransaction(False)
        if doc.HasPendingTransaction: doc.commitTransaction()

def W():
    from fission180 import timeline_ui
    w = timeline_ui.widget(); w.refresh(force=True); return w
def T(name, fn, pairs=1):
    """do fn, undo, redo: compare"""
    a = sig(App.ActiveDocument); u0 = list(App.ActiveDocument.UndoNames)
    try: ans = fn()
    except Exception as e: ans = "RAISED %s" % e
    settle(); b = sig(App.ActiveDocument); u1 = list(App.ActiveDocument.UndoNames)
    say("%s | %s | undo +%d %s" % (name, str(ans)[:150], len(u1) - len(u0), u1[:max(0, len(u1)-len(u0))])); open_step(App.ActiveDocument, name)
    say("   did: " + diff(a, b)[:700])
    k = len(u1) - len(u0)
    for _ in range(pairs):
        if not k: break
        for _i in range(k): undo()
        say("   undo: " + (diff(a, sig(App.ActiveDocument))[:900] or "same"))
        for _i in range(k): redo()
        say("   redo: " + (diff(b, sig(App.ActiveDocument))[:900] or "same"))
def main():
    try:
        Gui.activateWorkbench("Fission180Workbench"); settle(0.5)
        App.addDocumentObserver(Obs())
        if os.environ.get("FUZZ_SCRIPT"):
            exec(compile(open(os.environ["FUZZ_SCRIPT"]).read(), os.environ["FUZZ_SCRIPT"], "exec"), globals()); say("DONE"); os._exit(0)
        build()
        doc = App.ActiveDocument
        for i in items(): say("  step", i.name, i.display, i.status)
        say("built %.1f" % (time.time() - T0), "undo", doc.UndoNames)
        hist = [(None, sig(doc))]; at = 0; seen = set()
        for n in range(N):
            if time.time() - T0 > LIMIT: say("time up at op", n); break
            doc = App.ActiveDocument
            u0 = doc.UndoCount; names0 = list(doc.UndoNames)
            t = time.time(); res = do_op()
            if res is None: continue
            name, ans = res; settle(); dt = time.time() - t
            now = sig(doc); u1 = doc.UndoCount
            say(n, name, "|", str(ans)[:120].replace("\n", " "), "| undo %d->%d %.1fs" % (u0, u1, dt))
            open_step(doc, name); watch(name)
            d = diff(hist[at][1], now)
            st = now["@tl"]["steps"]; old = {i[0] for i in hist[at][1]["@tl"]["steps"]}
            if name.startswith("add") and "Done" in str(ans):
                late = [i[0] for i in st if i[0] not in old and i[2] != "done"]
                if late: bad("%s: new step after the marker: %s in %s" % (name, late, [(i[5], i[2]) for i in st]))
            back = [i for i, x in enumerate(st) if x[2] == "rolled_back"]
            if back and any(x[2] == "done" and x[6] for x in st[back[0]:]) and not any(x[2] == "done" and x[6] for x in hist[at][1]["@tl"]["steps"][next((i for i, x in enumerate(hist[at][1]["@tl"]["steps"]) if x[2] == "rolled_back"), 999):]):
                bad("%s: done after rolled back: %s" % (name, [(i[0], i[2], i[6]) for i in st]))
            k = u1 - u0
            if u0 == u1 == 100 and doc.UndoNames != names0:
                k = 1
            if k == 0:
                if d: bad("%s changed the design with no undo step: %s" % (name, d[:900])); hist = [(None, now)]; at = 0
                continue
            if k > 1: bad("%s made %d undo steps %s" % (name, k, doc.UndoNames[:k]))
            if not d: say("  EMPTY? %s left an undo step but nothing I compare changed" % name)
            if doc.RedoCount: bad("redo left after %s" % name)
            del hist[at + 1:]
            for _ in range(max(0, k - 1)): hist.append((name + " (part)", None))
            hist.append((name, now)); at = len(hist) - 1
            if R.random() < 0.75:
                back = R.randint(1, min(at, 4)) if at else 0
                path = [-1] * back + [1] * R.randint(0, back)
                if R.random() < .3: path += [-1, 1]
                for s in path:
                    if at + s < 0 or at + s >= len(hist): continue
                    if s < 0 and not doc.UndoCount or s > 0 and not doc.RedoCount: bad("nothing to %s at %s" % (s, hist[at][0])); break
                    (undo if s < 0 else redo)()
                    what = hist[at][0] if s < 0 else hist[at + 1][0]
                    at += s
                    now = sig(doc); open_step(doc, "undo/redo")
                    if hist[at][1] is None: hist[at] = (hist[at][0], now); continue
                    d = diff(hist[at][1], now)
                    if d:
                        bad("%s of [%s] differs: %s" % ("UNDO" if s < 0 else "REDO", what, d[:1200])); hist[at] = (hist[at][0], now)
            # keep the design alive: too many red steps -> go back
            red = sum(1 for i in items() if i.status == "error")
            if red > 3 or len(items()) < 4:
                say("  too broken (%d red): going back" % red)
                while at > 0 and doc.UndoCount and (sum(1 for i in items() if i.status == "error") > 1 or len(items()) < 5):
                    undo(); at -= 1
                    if hist[at][1] is None: continue
                    d = diff(hist[at][1], sig(doc))
                    if d: bad("UNDO of [%s] differs: %s" % (hist[at + 1][0], d[:1200])); hist[at] = (hist[at][0], sig(doc))
        # save + reopen
        doc = App.ActiveDocument; s1 = sig(doc)
        path = os.path.join(tempfile.gettempdir(), "gf_%s_%d.FCStd") % (DESIGN, SEED)
        doc.saveAs(path); settle(); d = diff(s1, sig(doc))
        if d: bad("save changed: " + d[:800])
        if at > 0 and doc.UndoCount:
            undo(); d = diff(hist[at-1][1] or sig(doc), sig(doc)); 
            if d: bad("UNDO across save [%s]: %s" % (hist[at][0], d[:800]))
            redo(); d = diff(s1, sig(doc))
            if d: bad("REDO across save: %s" % d[:800])
        s1 = sig(doc); doc.save(); App.closeDocument(doc.Name); settle()
        doc = App.openDocument(path); settle(0.6); d = diff(s1, sig(doc))
        if d: bad("REOPEN differs: " + d[:1200])
        doc.recompute(None, True); settle(0.4); d = diff(s1, sig(doc))
        if d: bad("REOPEN + recompute all differs: " + d[:1200])
    except Exception:
        bad("fuzzer raised " + traceback.format_exc())
    say("DONE seed=%d %s bad=%d %.0fs" % (SEED, DESIGN, len(BAD), time.time() - T0))
    sys.stdout.flush(); os._exit(0)
QtCore.QTimer.singleShot(3000, main)
