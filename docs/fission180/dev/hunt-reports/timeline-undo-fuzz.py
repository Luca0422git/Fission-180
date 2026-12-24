"""Timeline + Undo fuzzer (headless). Every op: undo must give back the state before it, redo
the state after it. Prints FUZZ BAD lines."""
import json
import os
import random
import sys
import time
import traceback

import FreeCAD as App

from fission180.ai import headless
from fission180 import timeline_ops as ops

HOST = headless.HeadlessHost(allow_overwrite=True)
SEED = int(os.environ.get("FUZZ_SEED", "1"))
N = int(os.environ.get("FUZZ_N", "60"))
R = random.Random(SEED)
BAD = []


def call(tool, args=None):
    a = headless.call(tool, args or {}, HOST)
    return a["text"], bool(a["is_error"])


def bad(what):
    BAD.append(what)
    print("FUZZ BAD seed=%d %s" % (SEED, what), flush=True)


def sig(doc):
    out = []
    for o in doc.Objects:
        if o.TypeId == "PartDesign::Body":
            s = o.Shape
            out.append(("body", o.Name, round(s.Volume, 3) if not s.isNull() else None, o.Tip.Name if o.Tip else None))
    try:
        tl = ops.timeline(doc)
        out.append(("steps", tuple((i.name, i.suppressed, i.state, i.status, i.group, i.display) for i in tl.items)))
    except Exception as exc:
        out.append(("tlerr", str(exc)))
    errs = sorted(o.Name for o in doc.Objects if ("Invalid" in o.State or "Error" in str(o.State)) and not getattr(o, "Suppressed", False))
    out.append(("err", tuple(errs)))
    return out


def build():
    call("new_design", {"name": "Fuzz"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 80, 50]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    call("create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"circle": [20, 25, 6]}]})
    call("extrude", {"profile": "Sketch2", "distance": 15})
    call("create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"circle": [60, 25, 5]}]})
    t, e = call("extrude", {"profile": "Sketch3", "distance": 10, "flip": True, "operation": "cut"})
    if e:
        print("cut:", t[:200])
    t, e = call("fillet", {"edges": {"type": "line", "parallel": [0, 0, 1], "count": 5}, "radius": 3})
    if e:
        print("fillet:", t[:300])
    t, e = call("chamfer", {"edges": {"type": "circle", "radius": 6, "count": 2}, "distance": 1})
    if e:
        print("chamfer:", t[:300])


def step_names(doc):
    return [i.name for i in ops.timeline(doc).items]


def random_op(doc):
    names = step_names(doc)
    if not names:
        return None
    kind = R.choice(["move", "move", "suppress", "delete", "roll", "edit", "group", "rename", "recompute"])
    n = R.choice(names)
    if kind == "move":
        other = R.choice(names)
        where = R.choice(["after", "before"])
        return ("move_step", {"step": n, where: other})
    if kind == "suppress":
        return ("suppress_step", {"steps": [n], "suppress": R.choice([True, False])})
    if kind == "delete":
        return ("delete_step", {"steps": [n]})
    if kind == "roll":
        return ("roll_timeline", R.choice([{"after": n}, {"before": n}, {"to": "end"}]))
    if kind == "edit":
        obj = doc.getObject(n)
        if obj is not None and hasattr(obj, "Length"):
            return ("edit_step", {"step": n, "set": {"distance": R.choice([0.5, 5, 12, 30, 0, -3])}})
        if obj is not None and hasattr(obj, "Radius"):
            return ("edit_step", {"step": n, "set": {"radius": R.choice([0.5, 1, 2, 4, 50])}})
        return ("edit_step", {"step": n, "set": {"distance": 7}})
    if kind == "group":
        i = names.index(n)
        return ("group_steps", {"steps": names[i : i + 2], "name": "G%d" % R.randint(0, 99)})
    if kind == "rename":
        return ("rename", {"target": n, "name": "R%d" % R.randint(0, 99)})
    return ("roll_timeline", {"to": "end"})


def main():
    try:
        build()
        doc = App.ActiveDocument
        print("built", step_names(doc), [sig(doc)[0]], flush=True)
        for i in range(N):
            doc = App.ActiveDocument
            op = random_op(doc)
            if op is None:
                break
            before = sig(doc)
            undo_before = len(doc.UndoNames)
            t0 = time.time()
            text, err = call(*op)
            dt = time.time() - t0
            if dt > 10:
                bad("slow %s %.1fs" % (op, dt))
            if doc.HasPendingTransaction:
                u0 = list(doc.UndoNames)
                doc.commitTransaction()
                bad("open transaction after %s: committed as %r (undo was %r)" % (op, doc.UndoNames[:2], u0[:2]))
            after = sig(doc)
            print("%d %s err=%s %s | %s" % (i, op, err, text[:100].replace("\n", " "), dt), flush=True)
            if err or after == before:
                if after != before:
                    bad("refused op changed state: %s\n  %s\n  %s" % (op, before, after))
                continue
            if len(doc.UndoNames) <= undo_before and undo_before < 20 and op[0] not in ("rename",):
                bad("op %s left no undo step (%d->%d)" % (op, undo_before, len(doc.UndoNames)))
            if R.random() < 0.6:
                t, e = call("undo")
                if doc.HasPendingTransaction:
                    bad("open transaction after undo of %s" % (op,))
                u = sig(doc)
                if u != before:
                    bad("undo of %s: state differs\n  before %s\n  undone %s" % (op, before, u))
                t, e = call("redo")
                r = sig(doc)
                if r != after:
                    bad("redo of %s: state differs\n  after  %s\n  redone %s" % (op, after, r))
        # save / reopen / undo across it
        path = "/tmp/claude-0/s/115833287967/scratchpad/fuzz/fuzz_%d.FCStd" % SEED
        doc = App.ActiveDocument
        s1 = sig(doc)
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        d2 = App.openDocument(path)
        d2.recompute()
        s2 = sig(d2)
        if [x for x in s1 if x[0] != "err"] != [x for x in s2 if x[0] != "err"]:
            bad("reopen differs\n  %s\n  %s" % (s1, s2))
    except Exception:
        traceback.print_exc()
        bad("raised")
    print("FUZZ DONE seed=%d bad=%d" % (SEED, len(BAD)), flush=True)


main()
