# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paste always adds (2026-12-16, sketch_qa E on dev-next: Ctrl+C, Ctrl+V of a line added
nothing). Run in real FreeCAD without a window by Fission180Tests/unit/test_sketch_paste_freecad.py.
Prints "paste check OK|BAD <what>" per check and "paste check done <n>" at the end.

The sketch's inference (sketch_infer.Inference) looks at every step committed in an open sketch
(sketch_mode: FreeCAD's document signal, commit_signal, then _apply from a timer). Since the
twin rule of 2026-12-15 (a Line or rectangle side drawn along a line already there gives up the
stretch they share: _absorb_twins, sketch_used_up.merge) it took any new line for the drawing
tool's shape whenever the last command run was Line or a rectangle (recent.last(), which stays
so long after the tool has ended). FreeCAD's paste puts the copy exactly on its original before
Move/Copy places it, so the copy went at once: the paste added nothing.

Here the inference runs on a stand-in for the sketch session (the sketch, its document, no
view), each step committed as FreeCAD commits it and handed to commit_signal / _apply as the
document signal and the timer do:

paste_after_line    Line was the last command, its tool ended (Esc); the copy of the top side
                    pasted on top of it stays: 5 lines, two on one place (Move/Copy then places
                    it). A line the Line tool then draws along the bottom side still goes (the
                    rule holds for the tool), and the pasted copy is still there.
paste_after_rect    the same after FreeCAD's 2-Point Rectangle.
drawn_twin          a line the Line tool commits wholly on the top side goes (that side is the
                    edge), as before: the twin rule for the tool is unchanged.
paste_mid_shape     the Line tool running with its first click placed, then Ctrl+V (paste ends
                    the tool's record first, as sketch_mode.paste does): the copy stays where it
                    was pasted (neither merged nor moved to the click).
"""

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
LINE = "Part::GeomLineSegment"
PASTE_STEP = "Paste in Sketcher"  # FreeCAD's Sketcher_Paste
LINE_STEP = "Add sketch line"  # FreeCAD's line tool
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("paste check %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


class _Chain:
    """sketch_line.LineChain, not running."""

    active = False


class _Session:
    """What sketch_infer.Inference reads of sketch_mode.SketchSession here."""

    def __init__(self, doc, sketch):
        self.doc = doc
        self.sketch = sketch
        self.closed = False
        self.line = _Chain()
        self.gl = None

    def drawing_cursor(self):
        return False

    def _spline_panel_shown(self):
        return False


def _outline(name):
    """A 100 x 20 outline, corners (0, 0) and (100, 20), each side level / upright."""
    doc = App.newDocument(name)
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    p = [V(0, 0, 0), V(100, 0, 0), V(100, 20, 0), V(0, 20, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]), False)
    cons = [Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1) for i in range(4)]
    cons += [
        Sketcher.Constraint(kind, i)
        for i, kind in enumerate(("Horizontal", "Vertical", "Horizontal", "Vertical"))
    ]
    sk.addConstraint(cons)
    doc.recompute()
    sk.solve()
    return doc, sk


def _inference(doc, sk, last_command):
    from fission180 import recent, sketch_infer

    recent.record(last_command, last_command)
    return sketch_infer.Inference(_Session(doc, sk))


def _commit(infer, doc, step, work):
    """`work` in one committed step, then the inference's look at it: the document signal
    (commit_signal) and the timer it starts (_apply), run here by hand."""
    doc.openTransaction(step)
    work()
    doc.commitTransaction()
    infer._queued = True  # (the timer commit_signal would start: _apply is run below instead)
    infer.commit_signal("commit")
    infer._apply()


def _paste(sk, source):
    """What FreeCAD's Sketcher_Paste does with one copied line: the same line again, with its
    own Horizontal, on top of the original."""
    g = sk.Geometry[source]
    new = sk.addGeometry(Part.LineSegment(V(g.StartPoint), V(g.EndPoint)), False)
    sk.addConstraint(Sketcher.Constraint("Horizontal", new))
    sk.solve()
    return new


def _on_top(sk, a, b, tol=1e-9):
    ga, gb = sk.Geometry[a], sk.Geometry[b]
    same = (ga.StartPoint - gb.StartPoint).Length + (ga.EndPoint - gb.EndPoint).Length
    swapped = (ga.StartPoint - gb.EndPoint).Length + (ga.EndPoint - gb.StartPoint).Length
    return min(same, swapped) <= tol


def _lines(sk):
    return sum(1 for g in sk.Geometry if g.TypeId == LINE)


def _clean(sk):
    sk.solve()
    return not any(
        list(getattr(sk, name, []) or [])
        for name in ("RedundantConstraints", "ConflictingConstraints", "MalformedConstraints")
    )


def _pasted_stays(case, last_command):
    doc, sk = _outline(case)
    infer = _inference(doc, sk, last_command)
    _commit(infer, doc, PASTE_STEP, lambda: _paste(sk, 2))
    _print(_lines(sk) == 5, "%s: the paste added a line (lines %d, want 5)" % (case, _lines(sk)))
    _print(
        sk.GeometryCount == 5 and _on_top(sk, 2, 4),
        "%s: the copy lies on its original, to be placed by Move/Copy" % case,
    )
    _print(_clean(sk), "%s: the sketch solves cleanly" % case)
    _print(infer.seen == sk.GeometryCount, "%s: the inference counted the paste" % case)
    return doc, sk, infer


def paste_after_line():
    doc, sk, infer = _pasted_stays("paste_after_line", "Fission180_SketchLine")
    # the Line tool draws next (its pointer seen on the view: Inference._plan sets tool_on),
    # a line wholly on the bottom side: it goes, the pasted copy stays
    infer.tool_on = True
    _commit(
        infer,
        doc,
        LINE_STEP,
        lambda: sk.addGeometry(Part.LineSegment(V(20, 0, 0), V(60, 0, 0)), False),
    )
    _print(
        sk.GeometryCount == 5,
        "paste_after_line: a line the tool drew on the bottom side went, the copy stayed "
        "(curves %d, want 5)" % sk.GeometryCount,
    )
    _print(
        sk.GeometryCount == 5 and _on_top(sk, 2, 4),
        "paste_after_line: the pasted copy is still on its original",
    )
    _print(_clean(sk), "paste_after_line: the sketch solves cleanly after the tool's line")
    App.closeDocument(doc.Name)


def paste_after_rect():
    doc, _sk, _infer = _pasted_stays("paste_after_rect", "Sketcher_CreateRectangle")
    App.closeDocument(doc.Name)


def drawn_twin():
    doc, sk = _outline("drawn_twin")
    infer = _inference(doc, sk, "Fission180_SketchLine")
    infer.tool_on = True  # (the Line tool runs: Inference._plan saw its pointer)
    _commit(
        infer,
        doc,
        LINE_STEP,
        lambda: sk.addGeometry(Part.LineSegment(V(30, 20, 0), V(70, 20, 0)), False),
    )
    _print(
        sk.GeometryCount == 4,
        "drawn_twin: the line the tool drew on the top side went (curves %d, want 4)"
        % sk.GeometryCount,
    )
    _print(_clean(sk), "drawn_twin: the sketch solves cleanly")
    App.closeDocument(doc.Name)


def paste_mid_shape():
    from fission180 import sketch_infer_core as core

    doc, sk = _outline("paste_mid_shape")
    infer = _inference(doc, sk, "Fission180_SketchLine")
    # the Line tool runs and its first click was placed at (50, 50) (_remember_press)
    infer.tool_on = True
    infer.kind = "line"
    infer.current = {"points": [(core.Result((50.0, 50.0)), 0.1)]}
    infer.reset()  # (sketch_mode.paste: FreeCAD's paste ends the tool)
    _commit(infer, doc, PASTE_STEP, lambda: _paste(sk, 2))
    _print(
        sk.GeometryCount == 5 and _on_top(sk, 2, 4),
        "paste_mid_shape: the copy stays where it was pasted (curves %d)" % sk.GeometryCount,
    )
    _print(not infer.pending, "paste_mid_shape: no half-drawn shape is applied to the copy")
    App.closeDocument(doc.Name)


def main():
    for case in (paste_after_line, paste_after_rect, drawn_twin, paste_mid_shape):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s ran to its end (%s)" % (case.__name__, exc))
            for doc in list(App.listDocuments()):
                try:
                    App.closeDocument(doc)
                except Exception:
                    pass
    print("paste check done %d" % _checks["n"], flush=True)
