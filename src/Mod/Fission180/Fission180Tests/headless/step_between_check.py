# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step between the part and a tool that picked a face or edge of the part (a hole cut into the
bottom, then a sketch on the side): the hole is suppressed, deleted, or dragged behind the tool,
and the tool stays where it was, as in Fusion. In real FreeCAD without a window
(Fission180Tests/unit/test_step_between_freecad.py runs it); every design is built with the AI
tools (the dialogs' own code). FISSION180_STEP_BETWEEN_CASES runs some cases only.

Prints "step between OK|BAD <what>" and "step between done <n>"."""

import math
import os
import tempfile
import traceback

os.environ.setdefault("FISSION180_AI_NAMES", "off")

_state = {"n": 0, "run": None, "text": ""}


def _plane(normal, axis, value):
    return {"type": "plane", "normal": normal, "at": {"axis": axis, "value": value}, "count": 1}


def _edge(parallel, **at):
    return {"type": "line", "parallel": parallel, "count": 1,
            "at": [{"axis": a, "value": v} for a, v in at.items()]}


TOP, BOTTOM = _plane([0, 0, 1], "z", 20), _plane([0, 0, -1], "z", 0)
RIGHT, LEFT = _plane([1, 0, 0], "x", 80), _plane([-1, 0, 0], "x", 0)
POST = {"type": "cylinder", "radius": 5, "count": 1}


def _print(ok, what):
    _state["n"] += 1
    print("step between %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _call(tool_name, **args):
    """The id the tool made (True without one), None when it refused."""
    from fission180.ai import headless
    from Fission180Tests.headless import runner

    answer = headless.call(tool_name, args, _state["run"].host)
    _state["text"] = answer["text"]
    return None if answer["is_error"] else (runner._ids_from(answer) or True)


def _doc():
    import FreeCAD as App

    return App.ActiveDocument


def _ops():
    from fission180 import timeline_ops

    return timeline_ops


def _volume():
    return sum(b.Shape.Volume for b in _doc().Objects
               if b.TypeId == "PartDesign::Body" and not b.Shape.isNull())


def _red():
    return ["%s: %s" % (o.Label, o.getStatusString()) for o in _doc().Objects if "Invalid" in o.State]


def _off(names):
    return [n for n in names if _doc().getObject(n) is None or _ops().is_suppressed(_doc().getObject(n))]


def _said(names):
    notes = [getattr(_doc().getObject(n), "Fission180Warning", "") for n in names]
    return [note for note in notes if note]


def _steps():
    return [o.Name for o, _body in _ops().steps(_doc())]


def _judge(what, want, tools):
    got, red, off, said = _volume(), _red(), _off(tools), _said(tools)
    _print(abs(got - want) < 0.05 and not red and not off and not said,
           "%s: %.2f mm3 (by hand %.2f)%s" % (what, got, want, "".join(
               " %s %s" % pair for pair in (("red", red), ("off", off), ("said", said)) if pair[1])))


# -- the part and the steps in between ------------------------------------------------------------
def _extrude(shape, distance, offset=0, **more):
    sketch = _call("create_sketch", plane="XY", offset=offset, geometry=[shape])
    return sketch and _call("extrude", profile=sketch, distance=distance, **more)


def _block():
    _extrude({"rect": [0, 0, 80, 50]}, 20)
    _extrude({"circle": [60, 25, 5]}, 15, offset=20)


def _case():
    _extrude({"rect": [0, 0, 80, 50]}, 20)
    _call("shell", faces=TOP, thickness=2)


HOLE = math.pi * 4 * 1.5  # a blind hole 4 wide and 1.5 deep, with a flat end
# the block without a hole, walls 3 mm thick inside, open at the right (with the hole the inside
# goes round it)
SHELLED = 80 * 50 * 20 + math.pi * 25 * 15 - 77 * 44 * 14 - math.pi * 4 * 15


def _hole():
    return _call("hole", face=BOTTOM, at=[12, 12, 0], diameter=4, depth=1.5)


def _cut():
    return _extrude({"circle": [12, 38, 2]}, 1.5, operation="cut")


# -- the tools (what they pick is nowhere near the hole) -------------------------------------------
def _sketch_on_face():
    sketch = _call("create_sketch", face=RIGHT, geometry=[{"circle": [25, 10, 3]}])
    return sketch and _call("extrude", profile=sketch, distance=5)


def _extrude_to_face():
    sketch = _call("create_sketch", plane="XY", offset=40, geometry=[{"circle": [40, 40, 3]}])
    return sketch and _call("extrude", profile=sketch, to={"face": TOP}, flip=True)


def _emboss():
    sketch = _call("create_sketch", plane="YZ", offset=90, geometry=[{"rect": [20, 5, 30, 12]}])
    return sketch and _call("emboss", sketch=sketch, faces=RIGHT, depth=1)


def _pattern_edge():
    cut = _extrude({"circle": [40, 8, 2]}, 5, offset=20)
    return cut and _call("rectangular_pattern", features=[cut], quantity=3, distance=10,
                         direction={"edge": _edge([0, 1, 0], x=80, z=20)}, distribution="spacing")


def _circular():
    cut = _extrude({"circle": [68, 25, 1.5]}, -5, offset=20, operation="cut")
    return cut and _call("circular_pattern", features=[cut], axis={"face": POST}, quantity=4)


def _mirror_plane():
    cut = _extrude({"circle": [75, 45, 2]}, 5, operation="cut")
    return cut and _call("mirror", features=[cut], plane={"face": RIGHT})


def _on_block(**tools):
    return [(name, _block, tool) for name, tool in tools.items()]


TOOLS = _on_block(
    sketch_on_a_face=_sketch_on_face,
    extrude_up_to_a_face=_extrude_to_face,
    extrude_of_a_face=lambda: _call("extrude", face=RIGHT, distance=5),
    draft_from_a_face=lambda: _call("draft", plane={"face": TOP}, faces=RIGHT, angle=3),
    fillet_of_several_sizes=lambda: _call("fillet_sets", sets=[
        {"edges": _edge([0, 0, 1], x=80, y=0), "radius": 4},
        {"edges": _edge([0, 0, 1], x=80, y=50), "radius": 2}]),
    rule_fillet=lambda: _call("rule_fillet", faces=RIGHT, radius=2),
    fillet=lambda: _call("fillet", edges=_edge([0, 0, 1], x=80, y=0), radius=4),
    shell=lambda: _call("shell", faces=RIGHT, thickness=3),
    thread=lambda: _call("thread", faces=POST, modeled=True),
    hole=lambda: _call("hole", face=RIGHT, at=[80, 25, 10], diameter=6, depth=8, references=[
        {"edge": _edge([0, 1, 0], x=80, z=20), "distance": 10}]),
    emboss=_emboss,
    pattern_along_an_edge=_pattern_edge,
    pattern_round_a_face=_circular,
    mirror_at_a_face=_mirror_plane,
) + [
    ("lip", _case, lambda: _call("lip", rim="inner", type="lip", face=TOP, of=next(
        o.Name for o in _doc().Objects if o.TypeId == "PartDesign::Body"))),
    ("boss", _case, lambda: _call("boss", points=[[50, 25]], plane="XY", offset=12)),
]


def tools_after_a_hole():
    for name, part, tool in TOOLS:
        _call("new_design")
        part()
        hole = _hole()
        had = set(_steps())
        if hole is None or tool() is None or _red():
            _print(False, "%s: not built: %s %s" % (name, _state["text"][:160], _red()))
            continue
        made = [n for n in _steps() if n not in had]
        ops, doc, volume = _ops(), _doc(), _volume()
        alone = SHELLED if name == "shell" else volume + HOLE
        ops.suppress(doc, [hole])
        _judge("%s, the hole before it suppressed" % name, alone, made)
        ops.unsuppress(doc, [hole])
        _judge("%s, and on again" % name, volume, made)
        ops.delete(doc, [hole])
        _judge("%s, the hole before it deleted" % name, alone, made)
        doc.undo()
        _judge("%s, and undone" % name, volume, made)
        if _call("move_step", step=hole, after=made[-1]) is None:
            _print(False, "%s, the hole moved behind it: %s" % (name, _state["text"][:160]))
            continue
        _judge("%s, the hole moved behind it" % name, alone - HOLE, made)


def after_reopening():
    """The same in a saved design just opened (nothing is kept from the session that made it), with
    two steps deleted at once."""
    import FreeCAD as App

    for name, part, tool in TOOLS[:6]:
        _call("new_design")
        part()
        steps = [_hole(), _cut()]
        had = set(_steps())
        tool()
        made = [n for n in _steps() if n not in had]
        volume = _volume()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "between.FCStd")
            _doc().saveAs(path)
            App.closeDocument(_doc().Name)
            App.setActiveDocument(App.openDocument(path).Name)
            _ops().delete(_doc(), steps)
            # (the profile of a deleted Extrude stays: Fusion too)
            _judge("%s, opened again, a hole and a cut deleted" % name, volume + 2 * HOLE, made)
            App.closeDocument(_doc().Name)


def made_by_the_step():
    """What the step in between really made goes with it."""
    _call("new_design")
    _block()
    step = _extrude({"rect": [5, 5, 25, 25]}, 6, offset=20)
    had = set(_steps())
    sketch = _call("create_sketch", face=_plane([0, 0, 1], "z", 26), geometry=[{"circle": [15, 15, 4]}])
    _call("extrude", profile=sketch, distance=5)
    made = [n for n in _steps() if n not in had]
    volume, ops, doc = _volume(), _ops(), _doc()
    alone = volume - 2400 - math.pi * 16 * 5
    _print(_call("move_step", step=step, after=made[-1]) is None and "uses" in _state["text"],
           "a sketch on its own top: it cannot be moved behind it: %s" % _state["text"][:120])
    ops.suppress(doc, [step])
    _print(_off(made) == made and not _red() and abs(_volume() - alone) < 0.05,
           "...and it goes off with it: %s %.2f (by hand %.2f)" % (_off(made), _volume(), alone))
    ops.unsuppress(doc, [step])
    _judge("...and comes back with it", volume, made)
    ops.delete(doc, [step])
    _print("stays where it was" in " ".join(_said(made)) and not _red(),
           "...deleted, the sketch says it lost its face: %s" % _said(made))

    # of four edges, two on the step that goes: the round goes on with the others, and says so
    _call("new_design")
    _block()
    step = _extrude({"rect": [5, 0, 25, 20]}, 6, offset=20)
    round_ = _call("fillet", radius=2, edges={
        "type": "line", "parallel": [0, 0, 1], "at": [{"axis": "y", "value": 0}], "count": 4})
    volume = _volume()
    _ops().delete(_doc(), [step])
    want = volume - 2400 + (4 - math.pi) * 12
    _print(abs(_volume() - want) < 0.05 and not _red() and "goes on with the others" in " ".join(_said([round_])),
           "a fillet of four edges, two of them gone: %.2f (by hand %.2f) %s %s"
           % (_volume(), want, _red(), _said([round_])))


def projected_edges():
    """A sketch with an edge of the part projected: the hole before it goes, the edge stays."""
    for how in ("deleted", "moved"):
        _call("new_design")
        _block()
        hole = _hole()
        sketch = _doc().getObject(_call("create_sketch", face=RIGHT, geometry=[{"circle": [25, 10, 3]}]))
        base = _doc().getObject(hole)
        name = next("Edge%d" % (i + 1) for i, e in enumerate(base.Shape.Edges)
                    if (e.CenterOfMass - _vector(80, 50, 10)).Length < 1e-6)
        sketch.addExternal(base.Name, name)
        _doc().recompute()
        extrude = _call("extrude", profile=sketch.Name, distance=5)
        volume = _volume()
        if how == "deleted":
            _ops().delete(_doc(), [hole])
            volume += HOLE
        elif _call("move_step", step=hole, after=extrude) is None:
            _print(False, "a sketch with a projected edge: %s" % _state["text"][:160])
        _judge("a sketch with a projected edge, the hole %s" % how, volume, [sketch.Name, extrude])
        links = [(o, s) for o, subs in sketch.ExternalGeometry for s in subs]
        there = [o.Shape.getElement(s).CenterOfMass for o, s in links if o is not None]
        _print(len(there) == 1 and (there[0] - _vector(80, 50, 10)).Length < 1e-6,
               "...its edge is still the same edge: %s" % [(o.Name, s) for o, s in links])


def _vector(*xyz):
    import FreeCAD as App

    return App.Vector(*xyz)


CASES = [tools_after_a_hole, after_reopening, made_by_the_step, projected_edges]


def main():
    from Fission180Tests.headless import runner

    _state["run"] = runner.Run(tempfile.mkdtemp(prefix="step_between_"))
    only = [n for n in os.environ.get("FISSION180_STEP_BETWEEN_CASES", "").split(",") if n]
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        try:
            case()
        except Exception:
            _print(False, "%s raised: %s" % (case.__name__, traceback.format_exc()[-600:]))
    print("step between done %d" % _state["n"], flush=True)
