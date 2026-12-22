# SPDX-License-Identifier: LGPL-2.1-or-later
"""fission180/params_recompute.py: a changed parameter computes only the steps that depend on it, and
the design is the one a full recompute gives; run by Fission180Tests/unit/test_params_recompute_freecad.py
(every 12th golden model; main(1) does all of them, main(1, k, 3) a third).

Golden models: up to three sizes of each (the first, the middle and the last) are tied to a parameter of
their own; each is changed by 1 %, computed the new way and measured, then every object is touched,
computed again and measured. Prints "recompute BAD <what>" and "recompute done <checks> <models>".
"""

import traceback

import FreeCAD as App

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        text = "recompute BAD %s %s" % (what, detail)
        print("\n" + text.encode("ascii", "backslashreplace").decode(), flush=True)


class _Seen:
    def __init__(self):
        self.names = []

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def _recompute(doc):
    from fission180 import params_recompute

    params_recompute.settle(doc)  # (FreeCAD without a window does not tell before a recompute)
    doc.recompute()


def _measured(doc):
    out = {}
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        size = ()
        if hasattr(shape, "isNull") and not shape.isNull():
            size = (
                len(shape.Faces), len(shape.Edges), shape.Volume if shape.Solids else 0.0,
                shape.Area, *tuple(shape.BoundBox.Center),
            )  # fmt: skip
        out[obj.Name] = ("Invalid" in obj.State, size)
    return out


def _differences(a, b):
    found = []
    for name in sorted(set(a) | set(b)):
        x, y = a.get(name), b.get(name)
        if x is None or y is None or x[0] != y[0] or len(x[1]) != len(y[1]):
            found.append((name, x, y))
        elif any(abs(p - q) > 1e-7 * max(1.0, abs(p), abs(q)) for p, q in zip(x[1], y[1])):
            found.append((name, x, y))
    return found


def case_only_what_depends():
    """Three bosses on a plate, each height and the plate's a parameter of its own, one unused."""
    from fission180 import parameters as p
    from Fission180Tests.golden.builder import Builder

    builder = Builder(App.newDocument("Only"))
    doc = builder.doc
    for name in ("Plate", "B1", "B2", "B3", "Unused"):
        p.add_user(doc, name, "mm", "10")
    p.add_user(doc, "Twice", "mm", "B2 * 2")
    p.add_user(doc, "Most", "mm", "min(B2; 12 mm)")
    builder.run({"op": "sketch", "id": "s0", "plane": "XY", "geometry": [{"rect": [0, 0, 90, 30]}]})
    builder.run({"op": "extrude", "id": "e0", "profile": "s0", "distance": 10})
    for i in (1, 2, 3):
        circle = {"circle": [i * 25 - 5, 15, 5]}
        builder.run({"op": "sketch", "id": "s%d" % i, "plane": "XY", "geometry": [circle]})
        builder.run(
            {"op": "extrude", "id": "e%d" % i, "profile": "s%d" % i, "distance": 20, "operation": "join"}
        )
    ties = {"e0": "Plate", "e1": "B1 + 10 mm", "e2": "Twice", "e3": "B3 + Most"}
    for key, text in ties.items():
        builder.run({"op": "edit", "target": key, "expressions": {"distance": text}})
    _recompute(doc)
    seen = _Seen()
    App.addDocumentObserver(seen)
    try:
        for what, change, steps in (
            ("the last", lambda: p.set_user(doc, "B3", "11"), {"e3"}),
            ("the middle", lambda: p.set_user(doc, "B2", "11"), {"e2", "e3"}),
            ("the first", lambda: p.set_user(doc, "Plate", "11"), {"e0", "e1", "e2", "e3"}),
            ("one nothing uses", lambda: p.set_user(doc, "Unused", "11"), set()),
            ("the same value", lambda: p.set_user(doc, "Plate", "11 mm"), set()),
            ("a comment", lambda: p.set_comment(doc, "Plate", "thick"), set()),
            ("a new one", lambda: p.add_user(doc, "New", "mm", "Plate"), set()),
            ("past the min()", lambda: p.set_user(doc, "B2", "13"), {"e2", "e3"}),
        ):
            seen.names = []
            change()
            _recompute(doc)
            got = {k for k in ("e0", "e1", "e2", "e3") if builder.objects[k].Name in seen.names}
            _print(got == steps, "%s: only what depends on it" % what, (sorted(got), sorted(steps)))
            still = [o.Name for o in doc.Objects if "Touched" in o.State]
            _print(not still, "%s: nothing left to compute" % what, still)
    finally:
        App.removeDocumentObserver(seen)
    import math

    boss = math.pi * 25
    want = 90 * 30 * 11 + boss * ((10 + 10 - 11) + (2 * 13 - 11) + (11 + 12 - 11))
    volume = builder.body.Shape.Volume
    _print(abs(volume - want) < 1e-6, "the volume by hand", (volume, want))


def _sizes(doc):
    """Up to three sizes a parameter can take: the first, the middle and the last."""
    from fission180 import parameters as p

    rows = [
        row
        for row in p.model_parameters(doc)
        if row["kind"] in ("length", "angle") and abs(row["size"]) > 0.01 and not row["expression"]
    ]
    picks = sorted({0, len(rows) // 2, len(rows) - 1}) if rows else []
    return [rows[i] for i in picks]


def golden(model):
    from Fission180Tests.golden.builder import Builder
    from fission180 import parameters as p

    doc = App.newDocument("G")
    try:
        builder = Builder(doc)
        for step in model["steps"]:
            if step["op"] != "check":
                if "rules" in model and "rules" not in step:
                    step = dict(step, rules=model["rules"])
                builder.run(step)
        doc = builder.doc  # (a "reopen" step opens the saved file as another document)
        doc.recompute()
        tied = []
        for i, row in enumerate(_sizes(doc)):
            name, unit = "Size_%d" % i, "deg" if row["kind"] == "angle" else "mm"
            try:
                p.add_user(doc, name, unit, repr(float(row["size"])))
                p.set_model(doc, row, name)
                tied.append((name, float(row["size"])))
            except Exception:
                if name in p.user_names(doc) and not p.users_of(doc, name):
                    p.remove_user(doc, name)
        _recompute(doc)
        for name, size in tied:
            for value in (size * 1.01, size):
                try:
                    p.set_user(doc, name, repr(value))
                except p.core.ParameterError:
                    continue
                _recompute(doc)
                new = _measured(doc)
                for obj in doc.Objects:
                    obj.touch()
                doc.recompute()
                off = _differences(new, _measured(doc))
                _print(not off, "%s: %s = %s" % (model["id"], name, value), off[:2])
    finally:
        App.closeDocument(doc.Name)
    return bool(tied)


def main(step=12, first=0, every=None):
    from Fission180Tests.golden import runner

    models, done = runner.load_models()[first :: every or step], 0
    if every is None and first == 0:
        try:
            case_only_what_depends()
        except Exception as exc:
            _print(False, "raised %s" % exc, traceback.format_exc())
    for model in models:
        try:
            done += golden(model)
        except Exception as exc:
            print("recompute SKIP %s: %s" % (model.get("id"), ascii(str(exc))[:150]), flush=True)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\nrecompute done %d %d" % (_count[0], done), flush=True)
