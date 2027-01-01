# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Manufacture bug hunt of 2026-12-21 in real FreeCAD without a window (run by
Fission180Tests/unit/test_manufacture_hunt_freecad.py): a plate with a pocket, a through hole,
a blind hole, a dish and a boss on top (so the plate's top lies 6 mm under the part's top, under
the stock), every operation as a beginner would make it, simulated and compared with the part
column by column (the AI's cam_simulate comparison: no cut into the part, no rapid move into
the stock). Prints "hunt check BAD <what>" for every failed check and "hunt check done <n>"."""

import traceback

import FreeCAD as App

_count = [0]
_bad = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        _bad[0] += 1
    print(
        "hunt check %s %s%s"
        % ("ok" if ok else "BAD", what, (" (%s)" % (detail,)) if not ok and detail != "" else ""),
        flush=True,
    )


def main():
    try:
        _checks()
        many_bodies()
    except Exception as exc:
        traceback.print_exc()
        _print(False, "raised %s" % exc)
    print("hunt check done %d" % _count[0], flush=True)


def part_shape():
    import Part

    V = App.Vector
    s = Part.makeBox(80, 60, 20)
    s = s.cut(Part.makeBox(25, 20, 8, V(10, 10, 12)))  # a pocket, its floor at 12
    s = s.cut(Part.makeCylinder(4, 20, V(65, 45, 0)))  # a through hole, 8 mm
    s = s.cut(Part.makeCylinder(3, 10, V(65, 15, 10)))  # a blind hole, 6 mm, 10 deep
    s = s.cut(Part.makeSphere(8, V(30, 45, 20)))  # a dish
    s = s.fuse(Part.makeCylinder(5, 6, V(50, 30, 20)))  # a boss on top, to 26
    return s.removeSplitter()


def make_doc(shape, name="HuntCheck"):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = shape
    body.BaseFeature = base
    doc.recompute()
    return doc, body


def faces(shape, pred):
    return ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if pred(f)]


def many_bodies():
    """A design of many bodies: each is copied and measured once, not again for every operation
    that is opened, and one that changes or moves is seen."""
    import Part

    from fission180 import manufacture as cam

    doc, first = make_doc(Part.makeBox(10, 10, 10), "ManyBodies")
    for i in range(1, 12):
        part = doc.addObject("App::Part", "Part%d" % i)
        body = doc.addObject("PartDesign::Body", "Body%d" % i)
        base = doc.addObject("Part::Feature", "Base%d" % i)
        base.Shape = Part.makeCylinder(3, 10)
        body.BaseFeature = base
        part.addObject(body)
        part.Placement = App.Placement(
            App.Vector(20 * i, 0, 0), App.Rotation(App.Vector(0, 0, 1), 30)
        )
    doc.recompute()
    turned, plain = [], cam._oriented

    def counted(shape, rotation):
        turned.append(1)
        return plain(shape, rotation)

    cam._oriented = counted
    try:
        setup = cam.create_setup(doc)
        cam.setup_signature(setup)
        made = len(turned)
        for _ in range(3):
            cam._forget()
            box = cam.frame(setup).model_box
        _print(
            made <= 12 and len(turned) == made,
            "12 bodies are measured once (%d, %d)" % (made, len(turned)),
        )
        doc.Part11.Placement = App.Placement(App.Vector(300, 0, 0), App.Rotation())
        doc.recompute()
        before = cam.setup_signature(setup)
        cam._forget()
        far = cam.frame(setup)
        wide = far.model_box[3] - far.model_box[0]
        _print(
            abs(wide - 303.0) < 1e-5, "a moved body is measured again (%s, was %s)" % (wide, box)
        )
        ends = max(s.optimalBoundingBox(False).XMax for s in far.shapes)
        _print(abs(ends - far.model_box[3]) < 1e-5, "its shape is where its box is")
        doc.Base11.Shape = Part.makeCylinder(5, 10)
        doc.recompute()
        cam._forget()
        wide = cam.frame(setup).model_box[3] - cam.frame(setup).model_box[0]
        _print(abs(wide - 305.0) < 1e-5, "a changed body is measured again (%s)" % wide)
        _print(cam.setup_signature(setup) != before, "and its toolpaths are out of date")
    finally:
        cam._oriented = plain
        App.closeDocument(doc.Name)


def simulate(cam, setup, ops):
    """(statistics, playback, the comparison with the part: gouges and what is left)."""
    from fission180.ai import workspaces_core as wc

    play = cam.playback(setup, ops)
    play.finish()
    stock = play.stock
    triangles = []
    for shape in cam.frame(setup).shapes:
        points, tris = shape.tessellate(max(0.01, 0.25 * stock.cell))
        triangles += [[tuple(points[i]) for i in t] for t in tris]
    model = wc.model_heights(stock.box, stock.cell, stock.nx, stock.ny, triangles)
    compared = wc.compare_stock(
        stock.heights, model, stock.box, stock.cell, max(0.05, 0.25 * stock.cell)
    )
    return play.statistics(), play, compared


def _made(cam, setup, kind, refs, options, what):
    op = cam.add_operation(setup, kind, refs, options)
    errors = cam.generate([op])
    _print(not errors, what + ": made", errors)
    return op


def _checks():
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc, body = make_doc(part_shape())
    shape = body.Shape
    setup = cam.create_setup(doc, {"stock": {"mode": "relative", "side": 3, "top": 1, "bottom": 0}})
    floor = faces(shape, lambda f: abs(f.BoundBox.ZMin - 12) < 1e-6 and f.BoundBox.ZLength < 1e-6)
    holes = faces(
        shape,
        lambda f: f.Surface.__class__.__name__ == "Cylinder"
        and f.BoundBox.XLength < 9
        and f.BoundBox.XMin > 55,
    )
    _print(len(floor) == 1 and len(holes) == 2, "the part's floor and holes", (floor, holes))
    hole_refs = [(body, h) for h in holes]

    # -- 1. Drill under the stock: the cycle starts over the stock, with why ------------------
    op = _made(cam, setup, "drill", hole_refs, {"tool": core.make_tool("drill", 5)}, "drill")
    stats, play, compared = simulate(cam, setup, [op])
    _print(stats["collisions"] == 0, "drill: no rapid move into the stock", play.collisions[:2])
    _print(compared["gouges"]["cells"] == 0, "drill: nothing cut into the part", compared["gouges"])
    warnings = (cam.result(op) or {}).get("warnings") or []
    _print(
        any("inside the stock" in w and "drilled from 1 mm" in w for w in warnings),
        "drill: says the Feed Height is inside the stock",
        warnings,
    )
    _print(
        any("goes 27 mm deep into material" in w and "25 mm long" in w for w in warnings),
        "drill: says its flutes are too short for the stock and the hole",
        warnings,
    )
    cam.delete_operation(op)

    # -- 2. Tapping: no rapid to 3 mm over the hole (FreeCAD's own) -----------------------------
    op = _made(
        cam,
        setup,
        "drill",
        hole_refs,
        {"tool": core.make_tool("tap", 6, pitch=1.0), "passes": {"cycle": "tapping"}},
        "tapping",
    )
    stats, play, _c = simulate(cam, setup, [op])
    _print(stats["collisions"] == 0, "tapping: no rapid move into the stock", play.collisions[:2])
    cam.delete_operation(op)

    # -- 3. a drill or a spot drill wider than the hole ----------------------------------------
    for tool, expect in (
        (core.make_tool("drill", 7), "The drill (7 mm) is wider than the 6 mm hole"),
        (core.make_tool("spot", 10), "past its 5 mm point it cuts the hole 10 mm wide"),
    ):
        op = cam.add_operation(setup, "drill", hole_refs, {"tool": tool})
        errors = cam.generate([op])
        _print(expect in (errors.get(op.Name) or ""), "refused: " + expect, errors)
        cam.delete_operation(op)
    op = _made(
        cam,
        setup,
        "drill",
        hole_refs,
        {
            "tool": core.make_tool("spot", 10),
            "heights": {"bottom": {"from": "hole_top", "offset": -2.0}},
        },
        "a wide spot drill 2 mm deep",
    )
    _s, _p, compared = simulate(cam, setup, [op])
    _print(compared["gouges"]["cells"] == 0, "spot drill: the holes stay their size", compared)
    cam.delete_operation(op)

    # -- 3b. Simulate after a quick change: the new moves, not the old (same second, same
    # length of text: Z-17 -> Z-18) ---------------------------------------------------------
    blind = [h for h in holes if shape.getElement(h).BoundBox.ZMin > 5]
    op = _made(cam, setup, "drill", [(body, blind[0])], {"tool": core.make_tool("drill", 5)}, "a")
    before = min(p[2] for s_ in cam.segments(op) for p in s_["points"])
    data = cam.operation_data(op)
    options = core.merge(data["options"], {"heights": {"bottom": {"offset": -1.0}}})
    cam.update_operation(op, options=options)
    cam.generate([op])
    after = min(p[2] for s_ in cam.segments(op) for p in s_["points"])
    _print(
        abs(after - (before - 1.0)) < 1e-6,
        "Simulate's moves follow a toolpath made again at once",
        (before, after),
    )
    cam.delete_operation(op)

    # -- 4. 2D Chamfer: the mill's whole angle, and no chamfer of an inside corner -------------
    top_edges = [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, 1)
        if abs(e.BoundBox.ZMin - 20) < 1e-6
        and e.BoundBox.ZLength < 1e-6
        and 9 < e.BoundBox.XMin < 36
        and e.BoundBox.YMax < 31
    ]
    _print(len(top_edges) == 4, "the pocket's top edges", top_edges)
    op = _made(
        cam,
        setup,
        "chamfer2d",
        [(body, e) for e in top_edges],
        {"tool": core.make_tool("chamfer", 6)},
        "2D chamfer on the pocket's top edges",
    )
    _s, _p, compared = simulate(cam, setup, [op])
    # (the chamfer cuts the edge on purpose: 0.5 mm wide, so no deeper than that)
    deepest = compared["gouges"]["deepest_mm"]
    _print(deepest < 0.3, "2D chamfer: no deeper than its 0.5 mm chamfer", compared["gouges"])
    lows = [
        float(c.Parameters["Z"])
        for c in __import__("Path").Path(cam.toolpath(op)).Commands
        if c.Name == "G1" and "Z" in c.Parameters
    ]
    fr = cam.frame(setup)
    plate_top = fr.model_box[5] - 6.0  # (the boss stands 6 mm over the plate)
    _print(
        lows and abs(min(lows) - (plate_top - 1.0)) < 1e-3,
        "2D chamfer: the tip 1 mm under the edge (0.5 width + 0.5 tip offset)",
        (min(lows) if lows else None, plate_top),
    )
    cam.delete_operation(op)
    op = cam.add_operation(
        setup, "chamfer2d", [(body, f) for f in floor], {"tool": core.make_tool("chamfer", 6)}
    )
    errors = cam.generate([op])
    _print(
        "inside corner" in (errors.get(op.Name) or ""),
        "2D chamfer of the pocket's floor: refused with why",
        errors,
    )
    cam.delete_operation(op)

    # -- 5. a setup turned over: what opens on the other side is refused --------------------
    flipped = cam.create_setup(
        doc, {"wcs": {"flip_z": True}, "stock": {"side": 3, "top": 1, "bottom": 1}}
    )
    blind = [h for h in holes if shape.getElement(h).BoundBox.ZMin > 5]
    through = [h for h in holes if h not in blind]
    for refs, options, expect, what in (
        ([(body, blind[0])], {}, "opens on the other side", "Drill of a blind hole from below"),
        (
            [(body, floor[0])],
            None,
            "faces away from the tool",
            "2D Pocket of a floor seen from below",
        ),
    ):
        kind = "drill" if options is not None else "pocket2d"
        tool = core.make_tool("drill" if kind == "drill" else "flat", 5 if kind == "drill" else 6)
        op = cam.add_operation(flipped, kind, refs, {"tool": tool})
        errors = cam.generate([op])
        _print(expect in (errors.get(op.Name) or ""), "refused: " + what, errors)
        cam.delete_operation(op)
    op = _made(
        cam,
        flipped,
        "drill",
        [(body, through[0])],
        {"tool": core.make_tool("drill", 5), "geometry": {"same_diameter": True}},
        "Drill of the through hole from below",
    )
    stats, play, compared = simulate(cam, flipped, [op])
    _print(
        compared["gouges"]["cells"] == 0 and stats["collisions"] == 0,
        "the through hole from below: nothing cut into the part",
        compared["gouges"],
    )
    _metric_posts(cam, core, flipped)
    _no_view_in_front(cam, core, setup, body, floor)
    _tool_change_stop(cam, core, setup, body, floor)
    App.closeDocument(doc.Name)
    _preceding_after_quick_change(cam, core)
    _tool_library(core)
    _parallel_rim(cam, core)
    _picks_gone(cam, core)
    _slot_every_edge(cam, core)
    _contour_sides(cam, core)
    _low_heights(cam, core)


def _contour_sides(cam, core):
    """2D Contour: one edge of the outline (an open edge) with the Bottom at the edge: a plain
    reason (before: FreeCAD's "Profile.ERROR: Check edge selection and Final Depth
    requirements"); 2 mm lower it is cut on the waste side. Machine the Other Side on the
    whole outline: refused (before: a 20 mm deep cut all round the part)."""
    doc, body = make_doc(part_shape(), "HuntSides")
    shape = body.Shape
    one = [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, 1)
        if abs(e.BoundBox.ZMin - 20) < 1e-6 and e.BoundBox.ZLength < 1e-6 and e.BoundBox.YMax < 1e-6
    ]
    bottom = faces(shape, lambda f: abs(f.BoundBox.ZMax) < 1e-6)
    setup = cam.create_setup(doc, {"stock": {"side": 6, "top": 1}})
    long_mill = core.make_tool(
        "flat", 6, flute_length=30, shoulder_length=31, body_length=40, overall_length=60
    )
    for refs, options, expect, what in (
        ([(body, one[0])], {}, "not a whole loop", "one edge, Bottom at the edge"),
        (
            [(body, bottom[0])],
            {"geometry": {"flip_side": True}},
            "Machine the Other Side",
            "the outline with Machine the Other Side",
        ),
    ):
        op = cam.add_operation(setup, "contour2d", refs, dict(options, tool=long_mill))
        errors = cam.generate([op])
        _print(expect in (errors.get(op.Name) or ""), "2D Contour refused: " + what, errors)
        cam.delete_operation(op)
    op = _made(
        cam,
        setup,
        "contour2d",
        [(body, one[0])],
        {"tool": long_mill, "heights": {"bottom": {"from": "selection", "offset": -2.0}}},
        "2D Contour of one edge, 2 mm down",
    )
    _s, _p, compared = simulate(cam, setup, [op])
    _print(compared["gouges"]["cells"] == 0, "one edge: cut on the waste side", compared["gouges"])
    App.closeDocument(doc.Name)


def _slot_every_edge(cam, core):
    """Slot along the four top edges of a pocket: every edge is followed (before: FreeCAD's
    Slot read the first two picks only, from the middle of one to the other: a diagonal)."""
    doc, body = make_doc(part_shape(), "HuntSlot")
    shape = body.Shape
    edges = [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, 1)
        if abs(e.BoundBox.ZMin - 20) < 1e-6
        and e.BoundBox.ZLength < 1e-6
        and 9 < e.BoundBox.XMin < 36
        and e.BoundBox.YMax < 31
    ]
    setup = cam.create_setup(doc, {"stock": {"side": 3, "top": 1}})
    op = _made(
        cam, setup, "slot", [(body, e) for e in edges], {"tool": core.make_tool("flat", 3)}, "slot"
    )
    cuts = [p for sg in cam.segments(op) if sg["kind"] != "rapid" for p in sg["points"]]
    xs = [p[0] for p in cuts]
    ys = [p[1] for p in cuts]
    fr = cam.frame(setup)
    lo = fr.placement.inverse().multVec(App.Vector(10, 10, 0))
    hi = fr.placement.inverse().multVec(App.Vector(35, 30, 0))
    _print(
        len(edges) == 4
        and abs(min(xs) - min(lo.x, hi.x)) < 1e-3
        and abs(max(xs) - max(lo.x, hi.x)) < 1e-3
        and abs(min(ys) - min(lo.y, hi.y)) < 1e-3
        and abs(max(ys) - max(lo.y, hi.y)) < 1e-3,
        "Slot follows each of the four picked edges",
        (edges, min(xs), max(xs), min(ys), max(ys)),
    )
    App.closeDocument(doc.Name)


def _picks_gone(cam, core):
    """A design change takes the picked faces away: Generate says so (before: "Nothing is
    selected: click a face", though the person had picked one)."""
    import Part

    doc, body = make_doc(part_shape(), "HuntGone")
    shape = body.Shape
    floor = faces(shape, lambda f: abs(f.BoundBox.ZMin - 12) < 1e-6 and f.BoundBox.ZLength < 1e-6)
    holes = faces(
        shape, lambda f: f.Surface.__class__.__name__ == "Cylinder" and f.BoundBox.XMin > 55
    )
    setup = cam.create_setup(doc, {"stock": {"side": 3, "top": 1}})
    pocket = _made(
        cam, setup, "pocket2d", [(body, floor[0])], {"tool": core.make_tool("flat", 6)}, "pocket"
    )
    drill = _made(
        cam,
        setup,
        "drill",
        [(body, h) for h in holes],
        {"tool": core.make_tool("drill", 5)},
        "drill",
    )
    doc.getObject("Base").Shape = Part.makeBox(80, 60, 20)
    doc.recompute()
    errors = cam.generate([pocket, drill])
    _print(
        all("is gone (the design changed)" in (errors.get(o.Name) or "") for o in (pocket, drill)),
        "picks a design change took away: said so",
        errors,
    )
    App.closeDocument(doc.Name)


def _parallel_rim(cam, core):
    """Parallel with a flat or bull nose mill over a dish: the straight cut between two of the
    drop cutter's heights went 0.09 mm into the dish's sharp rim (heights every d / 6)."""
    import Part

    V = App.Vector
    shape = Part.makeBox(60, 40, 20)
    wedge = Part.Face(
        Part.makePolygon([V(-1, -1, 20), V(25, -1, 20), V(-1, -1, 8), V(-1, -1, 20)])
    ).extrude(V(0, 42, 0))
    shape = shape.cut(wedge).cut(Part.makeSphere(10, V(42, 20, 26))).removeSplitter()
    doc, _body = make_doc(shape, "HuntRim")
    setup = cam.create_setup(doc, {"stock": {"side": 2, "top": 1}})
    for tool, angle in (("flat", 45.0), ("bull", 0.0), ("bull", 45.0)):
        op = _made(
            cam,
            setup,
            "parallel",
            [],
            {"tool": core.make_tool(tool, 6), "passes": {"pass_angle": angle}},
            "Parallel %s %g degrees" % (tool, angle),
        )
        _s, _p, compared = simulate(cam, setup, [op])
        _print(
            compared["gouges"]["cells"] == 0,
            "Parallel %s %g degrees: nothing cut into the dish's rim" % (tool, angle),
            compared["gouges"],
        )
        cam.delete_operation(op)
    App.closeDocument(doc.Name)


def _metric_posts(cam, core, setup):
    """Post Process with Marlin or RepRapFirmware in inches: FreeCAD's posts write mm only and
    stop on --inches with argparse's SystemExit, which (in Fission 180's own process, as the AI
    tools post) ended the program."""
    for post in core.METRIC_ONLY_POSTS:
        try:
            cam.post_process(setup, post, "in")
            said = "posted"
        except cam.CamError as exc:
            said = str(exc)
        _print("millimetres only" in said, "%s in inches: refused with why" % post, said)
    refuse = core.units_refusal
    core.units_refusal = lambda post, units: None  # (as if the check were not there)
    try:
        try:
            cam.post_process(setup, "marlin", "in")
            said = "posted"
        except cam.CamError as exc:
            said = str(exc)
        except SystemExit:
            said = "SystemExit"
        _print("refused its options" in said, "a post that exits: an error, not the end", said)
    finally:
        core.units_refusal = refuse
    post = cam.post_process(setup, "marlin", "mm")
    _print(not post["check"].get("problems"), "Marlin in millimetres still posts", post["check"])


def _no_view_in_front(cam, core, setup, body, floor):
    """2D Adaptive made in Fission 180's own process (as the AI tools do) while no 3D view is in front, Home say: FreeCAD's
    adaptive clearing wanted to draw into it and failed (2026-12-31)."""
    import FreeCAD
    import Path.Op.Adaptive as adaptive

    class Window:
        GuiUp = 1

        def __getattr__(self, name):
            return getattr(FreeCAD, name)

    real, adaptive.FreeCAD = adaptive.FreeCAD, Window()  # (here without a window: it then asks for FreeCADGui's view)
    try:
        op = cam.add_operation(setup, "adaptive2d", [(body, f) for f in floor], {"tool": core.make_tool("flat", 6, number=2)})
        errors = cam.generate([op])
        cut = ((cam.result(op) or {}).get("stats") or {}).get("cut_length") or 0.0
        _print(not errors and cut > 100.0, "2D Adaptive with no 3D view in front", errors or cut)
        _print(isinstance(adaptive.FreeCAD, Window), "FreeCAD's own adaptive clearing is as it was afterwards")
        cam.delete_operation(op)
    finally:
        adaptive.FreeCAD = real


def _tool_change_stop(cam, core, setup, body, floor):
    """Grbl: a program with two tools stops for the second (before: the change was only the
    comment "( M6 T2 )" and the face mill went on into the pocket)."""
    face = _made(cam, setup, "face", [], {"tool": core.make_tool("face", 50, number=1)}, "T1 Face")
    pocket = _made(
        cam,
        setup,
        "pocket2d",
        [(body, f) for f in floor],
        {"tool": core.make_tool("flat", 6, number=2)},
        "T2 2D Pocket",
    )
    lines = cam.post_process(setup, "grbl", "mm", ops=[face, pocket])["gcode"].splitlines()
    stops = [i for i, line in enumerate(lines) if line.strip() == "M0"]
    _print(
        len(stops) == 1
        and lines[stops[0] - 2] == "M5"
        and "put in T2 6 mm flat end mill" in lines[stops[0] - 1]
        and lines[stops[0] + 1].startswith("G0 Z")  # (up, before the spindle turns)
        and lines[stops[0] + 2].startswith("M3"),
        "Grbl: the program stops for T2 and starts the spindle again",
        lines[stops[0] - 3 : stops[0] + 3] if stops else "no M0",
    )
    cam.delete_operation(face)
    cam.delete_operation(pocket)


def _tool_library(core):
    """Tool Library > Import of files that are not quite tool libraries: a plain reason, not an
    AttributeError the window only logged; names in any language kept."""
    import json
    import os
    import tempfile

    from fission180 import manufacture_tools as lib

    before = os.environ.get("FISSION180_TOOL_LIBRARY")
    os.environ["FISSION180_TOOL_LIBRARY"] = tempfile.mkdtemp()
    folder = tempfile.mkdtemp()
    try:
        for name, data, expect in (
            ("entries.fctl", {"tools": [1, "x", None]}, "holds no tool"),
            ("export.json", {"kind": lib.EXPORT_KIND, "tools": [[1], "abc"]}, "holds no tool"),
            ("bit.fctb", {"shape": "endmill.fcstd", "parameter": [1, 2]}, "not readable"),
        ):
            path = os.path.join(folder, name)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
            try:
                lib.import_library(path)
                said = "imported"
            except core.CamError as exc:
                said = str(exc)
            except Exception as exc:
                said = "%s: %s" % (type(exc).__name__, exc)
            _print(expect in said, "Import %s: a plain reason" % name, said)
        key = lib.new_library("Fr\u00e4sen f\u00fcr Alu")
        _print(key == "local:Fr\u00e4sen f\u00fcr Alu", "a library name keeps its letters", key)
        _print(lib.new_library("a/b:c*?") == "local:abc", "what a file name cannot hold goes", key)
    finally:
        if before is None:
            os.environ.pop("FISSION180_TOOL_LIBRARY", None)
        else:
            os.environ["FISSION180_TOOL_LIBRARY"] = before


def _low_heights(cam, core):
    """A Feed Height 3 mm inside the stock, of every operation: the ones whose tool goes down to
    it at rapid speed say so, and no other (Simulate counts the rapid moves into the stock). A
    Retract and a Clearance Height in there: always said."""
    import Part

    from fission180 import manufacture_check

    V = App.Vector
    shape = Part.makeBox(60, 40, 12).cut(Part.makeBox(30, 20, 5, V(10, 10, 7)))
    doc, body = make_doc(shape.cut(Part.makeCylinder(4, 12, V(50, 20, 0))), "HuntHeights")
    shape = body.Shape
    floor = faces(shape, lambda f: abs(f.CenterOfMass.z - 7) < 1e-6)
    hole = faces(shape, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
    lines = [
        (i, e.CenterOfMass)
        for i, e in enumerate(shape.Edges, 1)
        if e.Curve.TypeId == "Part::GeomLine"
    ]
    foot = ["Edge%d" % i for i, c in lines if abs(c.z) < 1e-6]
    rim = ["Edge%d" % i for i, c in lines if abs(c.z - 12) < 1e-6 and 5 < c.x < 45 and 5 < c.y < 35]
    flat, ball = core.make_tool("flat", 6), core.make_tool("ball", 6)
    chamfer = core.make_tool("chamfer", 6)
    setup = cam.create_setup(doc, {"stock": {"mode": "relative", "side": 3, "top": 4, "bottom": 0}})
    low = {"top": {"from": "model_top", "offset": 0}, "feed": {"from": "top", "offset": 1}}
    for kind, refs, tool in (
        ("face", [], flat),
        ("pocket2d", floor, flat),
        ("adaptive2d", floor, flat),
        ("contour2d", foot, flat),
        ("slot", floor, flat),
        ("trace", rim, flat),
        ("engrave", rim, chamfer),
        ("chamfer2d", rim, chamfer),
        ("bore", hole, core.make_tool("flat", 4)),
        ("circular", hole, core.make_tool("flat", 4)),
        ("thread", hole, core.make_tool("thread", 4)),
        ("pocket3d", floor, flat),
        ("adaptive3d", [], flat),
        ("parallel", [], ball),
        ("contour3d", [], ball),
        ("scallop", [], ball),
        ("pencil", [], ball),
        ("spiral", [], ball),
        ("radial", [], ball),
    ):
        op = _made(
            cam, setup, kind, [(body, r) for r in refs], {"tool": tool, "heights": low}, kind
        )
        play = cam.playback(setup, [op])
        play.finish()
        said = [w for w in cam.result(op).get("warnings") or [] if "inside the stock" in w]
        _print(
            bool(said) == bool(play.collisions),
            "%s: a Feed Height inside the stock is said when the tool goes there fast" % kind,
            (said, play.collisions[:1]),
        )
        if kind not in ("pocket2d", "parallel"):
            cam.delete_operation(op)
            continue
        heights = {
            "retract": {"from": "stock_top", "offset": -1},
            "clearance": {"from": "stock_top", "offset": -0.5},
        }
        cam.update_operation(
            op, options=core.merge(cam.op_data(op)["options"], {"heights": heights})
        )
        said = " ".join(cam.plan(op)["warnings"])
        _print(
            "Clearance Height (-0.5 mm)" in said and "Retract Height (-1 mm)" in said,
            "%s: a Clearance and a Retract Height in there are said" % kind,
            said,
        )
        cam.generate([op])
        most, manufacture_check.MOST_MOVES = manufacture_check.MOST_MOVES, 0
        try:
            wrong, _said = manufacture_check.before_posting([(setup, [op])])
        finally:
            manufacture_check.MOST_MOVES = most
        _print(
            any("Clearance Height (-0.5 mm)" in w for w in wrong),
            "%s: Post Process stops for them when the program is too long to play" % kind,
            wrong,
        )
        cam.delete_operation(op)
    App.closeDocument(doc.Name)


def _preceding_after_quick_change(cam, core):
    """CI, intermittent (Fission180Tests/headless/workspace_tools.py): Setup2 "From preceding
    setup" was sometimes 11 mm thick, not 10. Setup1's Face was simulated, the stock's top
    raised from 1 to 2 mm and the Face made again: its new toolpath differs only in its Z
    (the same length of text). Made within the same second as the first (a fast machine),
    Simulate replayed the old 1 mm facing from its cache. Here the clock stands still."""
    import Part

    doc, body = make_doc(Part.makeBox(100, 60, 10), "HuntPreceding")
    clock = cam.time.time
    cam.time.time = lambda: 1000000.0
    try:
        s1 = cam.create_setup(
            doc, {"stock": {"mode": "relative", "side": 2, "top": 1, "bottom": 0}}
        )
        face = _made(cam, s1, "face", [], {"tool": core.make_tool("flat", 10)}, "Setup1's Face")
        simulate(cam, s1, [face])  # (its moves are read and kept)
        cam.update_setup(s1, {"stock": {"top": 2}})
        errors = cam.generate(cam.needing(s1))
        _print(not errors, "Setup1's Face made again", errors)
        s2 = cam.create_setup(doc, {"stock": {"mode": "preceding"}, "wcs": {"flip_z": True}})
        box = cam.frame(s2).stock_box
        _print(
            abs((box[5] - box[2]) - 10.0) < 1e-3,
            "Setup2 from preceding setup: what Setup1's new Face leaves (10 mm, not 11)",
            box,
        )
    finally:
        cam.time.time = clock
        App.closeDocument(doc.Name)
