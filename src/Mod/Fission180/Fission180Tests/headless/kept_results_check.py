# SPDX-License-Identifier: LGPL-2.1-or-later
"""Work kept for later gives the same answers as working it out again (the efficiency fixes
of 2026-12, docs/fission180/quest-native/efficiency). Real FreeCAD, no window; run by
Fission180Tests/unit/test_kept_results_freecad.py. Prints "kept check BAD <what>" for every
failed check and "kept check done <n>" at the end.

com           Center of Mass of every body (analysis.measure_com keeps each body's volumes and
              centres while its solid is the same): three bodies, one in a moved component;
              one box made longer, the component moved, a body deleted, an analysis of picked
              bodies: every time exactly (bit for bit) the numbers of a fresh measure, and the
              unchanged bodies were not measured again
interference  analysis.interference with each box worked out once: the same pairs and volumes
flat          flatpattern._bend_axis reads one face by its name: the same axis as from the list
              of every face, for every face of a bent part (and none past the last face)
text_frame    text.read_frame / geo_indices find the frame lines in one pass: the same frame
              and indices as one geo_index per line, with frame lines deleted and added again
text_merge    text._merge_overlaps with each letter's box worked out once: the same faces
trim          Trim / Break keep where other curves cross the hovered curve: sketch_build.piece
              with the kept cuts gives the same pieces; the tool's cuts() works them out once
              per curve and again after the sketch changed (changed / undone / a new snapshot)
neon          Neon Lights writes a body's outline and Hologram colours only when they change:
              applied again with the same colours, the body's scene is not touched (Coin's node
              id stays: its drawing cache is kept); with other colours, the fields follow
anim          the ANIMATION workspace reads its design key only when doc_epoch's count moved:
              every change the key reads (a component's place, label, visibility, a new or
              deleted component, the storyboards, undo / redo) moves the count; board()'s key is
              the first part of the full key; the kept home keys follow a Placement change
live          the live pictures of Shell and Press Pull built with their shortcuts (edge boxes
              tested in Python, face keys and offset moves kept, hashCode before isSame) equal
              the pictures built the long way, array for array, on a holed plate and a
              cylinder
"""

import FreeCAD as App

from fission180 import analysis

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("kept check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _vec(v):
    return (v.x, v.y, v.z)


# -- Center of Mass -------------------------------------------------------------------------------
def _box_body(doc, name, size, at, parent=None):
    body = doc.addObject("PartDesign::Body", name)
    if parent is not None:
        parent.addObject(body)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = size
    body.Placement = App.Placement(V(*at), App.Rotation(V(0, 0, 1), 15))
    return body, box


def _fresh(obj, copy=False):
    """What measure_com gives when it keeps nothing: every body measured. `copy`: of a copy of each, as it
    was read until 2026-12-29 (its places come out of other sums: the last digit differs)."""
    targets = analysis._targets(obj)
    return analysis.center_of_mass(
        [analysis.solid_of(o, copy) for o in targets], [analysis.density_of(o) for o in targets]
    )


def _near(centre, volume, other, other_volume):
    return (centre - other).Length < 1e-9 and abs(volume - other_volume) < 1e-9 * abs(other_volume)


def _same(obj, what):
    proxy = obj.Proxy
    centre, volume = analysis.measure_com(obj)
    proxy._measured = None  # forget, then the old way
    fresh_centre, fresh_volume = _fresh(obj)
    ok = _vec(centre) == _vec(fresh_centre) and volume == fresh_volume
    _print(
        ok,
        "com %s: %r %r == %r %r" % (what, _vec(centre), volume, _vec(fresh_centre), fresh_volume),
    )
    copied = _fresh(obj, copy=True)
    _print(
        _near(centre, volume, *copied),
        "com %s, of copies: %r %r == %r %r" % (what, _vec(centre), volume, _vec(copied[0]), copied[1]),
    )
    analysis.measure_com(obj)  # (kept again for the next step)


def com():
    doc = App.newDocument("KeptCom")
    try:
        part = doc.addObject("App::Part", "Part")
        part.Placement = App.Placement(V(5, -7, 3), App.Rotation(V(1, 0, 0), 30))
        a, box_a = _box_body(doc, "A", (10, 20, 30), (0, 0, 0))
        b, box_b = _box_body(doc, "B", (5, 5, 5), (40, 0, 0))
        c, _box_c = _box_body(doc, "C", (7, 3, 11), (0, 50, 0), parent=part)
        obj = analysis.make_com(doc)
        doc.recompute()
        _print(analysis.all_bodies(obj), "com of every body")
        _same(obj, "first")
        kept = dict(obj.Proxy._measured)
        _print(len(kept) == 3, "com keeps three bodies: %s" % sorted(kept))
        # One body changes: the two others are not measured again
        box_a.Length = 12
        doc.recompute()
        analysis.follow(doc)
        now = obj.Proxy._measured
        _print(
            now[(doc.Name, "B")][2] is kept[(doc.Name, "B")][2]
            and now[(doc.Name, "C")][2] is kept[(doc.Name, "C")][2]
            and now[(doc.Name, "A")][2] is not kept[(doc.Name, "A")][2],
            "com measures only the changed body again",
        )
        fresh_centre, fresh_volume = _fresh(obj)
        _print(
            _vec(obj.Position) == _vec(fresh_centre) and obj.Volume == fresh_volume,
            "com follow after a change: %r == %r" % (_vec(obj.Position), _vec(fresh_centre)),
        )
        _same(obj, "a box longer")
        # The component moves: its body is measured again, where it now is
        kept = dict(obj.Proxy._measured)
        part.Placement = App.Placement(V(-20, 4, 0), App.Rotation(V(0, 1, 0), 45))
        doc.recompute()
        analysis.follow(doc)
        now = obj.Proxy._measured
        _print(
            now[(doc.Name, "C")][2] is not kept[(doc.Name, "C")][2]
            and now[(doc.Name, "A")][2] is kept[(doc.Name, "A")][2],
            "com measures the body of a moved component again",
        )
        _same(obj, "component moved")
        # A body moved by its own placement
        b.Placement = App.Placement(V(3, 3, 3), App.Rotation())
        doc.recompute()
        _same(obj, "body moved")
        # A body deleted: it is gone from the kept numbers too
        doc.removeObject(b.Name)
        doc.recompute()
        analysis.follow(doc)
        _print((doc.Name, "B") not in obj.Proxy._measured, "com forgets a deleted body")
        _same(obj, "body deleted")
        # An analysis of picked bodies
        picked = analysis.make_com(doc, [a])
        doc.recompute()
        _same(picked, "picked")
        box_a.Height = 3
        doc.recompute()
        _same(picked, "picked, changed")
        _same(obj, "every body, changed")
        # A body without a solid: the same error as before
        empty = doc.addObject("PartDesign::Body", "Empty")
        analysis.set_bodies(picked, [empty])
        doc.recompute()
        try:
            analysis.measure_com(picked)
            error = None
        except analysis.AnalysisError as exc:
            error = str(exc)
        _print(error == "Empty has no solid.", "com error unchanged: %r" % error)
    finally:
        App.closeDocument(doc.Name)


def interference():
    import Part

    boxes = [
        ("a", Part.makeBox(10, 10, 10)),
        ("b", Part.makeBox(10, 10, 10, V(5, 5, 5))),
        ("c", Part.makeBox(4, 4, 4, V(30, 0, 0))),
        ("d", Part.makeBox(4, 4, 4, V(34, 0, 0))),  # touches c
        ("e", Part.makeBox(2, 2, 2, V(8, 8, 8))),  # inside a and b
    ]
    for coincident in (False, True):
        found = analysis.interference(boxes, coincident)
        got = [(la, lb, round(v, 9)) for la, lb, v, _s in found]
        want = [("a", "b", 125.0), ("a", "e", 8.0), ("b", "e", 8.0)]
        if coincident:
            want.append(("c", "d", 0.0))
        _print(got == want, "interference %s: %r" % (coincident, got))


def flat():
    import Part

    from fission180 import flatpattern

    part = Part.makeBox(40, 30, 2).fuse(Part.makeCylinder(3, 30, V(40, 0, 3), V(0, 1, 0)))
    part = part.cut(Part.makeCylinder(4, 10, V(10, 10, -2)))
    count = len(part.Faces)
    for number in range(1, count + 2):
        try:  # the old way: the list of every face
            surface = part.Faces[number - 1].Surface
            c, a = surface.Center, surface.Axis
            old = (c.x, c.y, c.z), (a.x, a.y, a.z)
        except Exception:
            old = None
        new = flatpattern._bend_axis(part, {"face": number})
        _print(new == old, "flat face %d of %d: %r == %r" % (number, count, new, old))


def _old_read_frame(sketch, ids):
    """text.read_frame before 2026-12 (one geo_index and one Geometry read per line)."""
    from fission180 import text, text_core

    if not ids or len(ids) != 4:
        return None
    lines = []
    for gid in ids:
        index = text.geo_index(sketch, gid)
        if index is None:
            return None
        geo = sketch.Geometry[index]
        if not hasattr(geo, "StartPoint") or geo.TypeId != "Part::GeomLineSegment":
            return None
        lines.append(geo)
    bottom, right, top, left = lines
    bl = (bottom.StartPoint.x, bottom.StartPoint.y)
    br = (bottom.EndPoint.x, bottom.EndPoint.y)
    tr = (top.StartPoint.x, top.StartPoint.y)
    tl = (top.EndPoint.x, top.EndPoint.y)
    return text_core.frame_from_corners(bl, br, tr, tl)


def text_frame():
    import Part

    from fission180 import text

    doc = App.newDocument("KeptText")
    try:
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        lines = []
        for i in range(30):
            x, y = (i % 6) * 12.0, (i // 6) * 12.0
            pts = [V(x, y, 0), V(x + 10, y, 0), V(x + 10, y + 10, 0), V(x, y + 10, 0)]
            lines += [Part.LineSegment(pts[k], pts[(k + 1) % 4]) for k in range(4)]
        sk.addGeometry(lines[:60], False)
        ids = text.add_frame(sk, (0.0, 200.0), 0.3, 80.0, 20.0)
        sk.addGeometry(lines[60:], False)
        sk.addGeometry(Part.Circle(V(5, 5, 0), V(0, 0, 1), 2), True)
        doc.recompute()

        def same(what, frame_ids):
            old = _old_read_frame(sk, frame_ids)
            new = text.read_frame(sk, frame_ids)
            _print(new == old, "text_frame %s: %r == %r" % (what, new, old))
            asked = list(frame_ids or []) + [0, None, 999999] + list(frame_ids or [])[:2]
            one_by_one = [text.geo_index(sk, gid) for gid in asked]
            _print(
                text.geo_indices(sk, asked) == one_by_one,
                "text_frame %s indices: %r" % (what, one_by_one),
            )

        same("whole", ids)
        _print(text.read_frame(sk, ids) is not None, "text_frame found")
        same("none", [])
        same("three", ids[:3])
        same("turned", [ids[1], ids[2], ids[3], ids[0]])
        same(
            "a circle for a line", [ids[0], ids[1], sk.getGeometryId(sk.GeometryCount - 1), ids[3]]
        )
        sk.delGeometries([0, 5, 17])  # curves before the frame go: its indices move
        same("indices moved", ids)
        _print(text.move_frame(sk, ids, 3.0, -2.0), "text_frame moved")
        same("after a move", ids)
        top = text.geo_index(sk, ids[2])
        sk.delGeometry(top)  # a frame line gone
        same("a line gone", ids)
        _print(not text.move_frame(sk, ids, 1.0, 1.0), "text_frame no move without a line")
        text.remove_frame(sk, ids)
        same("removed", ids)
        new_ids = text.add_frame(sk, (5.0, 5.0), 0.0, 40.0, 10.0)
        same("added again", new_ids)
        _print(text.set_frame(sk, new_ids, (6.0, 4.0), 0.1, 30.0, 12.0), "text_frame set")
        same("after set", new_ids)
    finally:
        App.closeDocument(doc.Name)


def _old_merge_overlaps(faces):
    """text._merge_overlaps before 2026-12 (both boxes worked out for every pair)."""
    from fission180 import text

    def overlap(a, b):
        ba, bb = a.BoundBox, b.BoundBox
        return not (
            ba.XMax < bb.XMin - text.TOL
            or bb.XMax < ba.XMin - text.TOL
            or ba.YMax < bb.YMin - text.TOL
            or bb.YMax < ba.YMin - text.TOL
        )

    if len(faces) < 2:
        return faces
    groups = []
    for face in faces:
        hits = [
            g for g in groups if any(overlap(face, o) and text._area_overlap(face, o) for o in g)
        ]
        if not hits:
            groups.append([face])
            continue
        merged = [face]
        for g in hits:
            merged += g
            groups.remove(g)
        groups.append(merged)
    out = []
    for group in groups:
        if len(group) == 1:
            out.append(group[0])
            continue
        fused = group[0].fuse(group[1:]).removeSplitter()
        out += list(fused.Faces)
    return out


def text_merge():
    import Part

    from fission180 import text

    faces = []
    for i in range(12):  # letters side by side, some pairs overlapping, one inside another
        faces.append(
            Part.Face(
                Part.makePolygon(
                    [
                        V(i * 6.0, 0, 0),
                        V(i * 6.0 + 5 + (i % 3 == 0) * 3, 0, 0),
                        V(i * 6.0 + 5, 7, 0),
                        V(i * 6.0, 7, 0),
                        V(i * 6.0, 0, 0),
                    ]
                )
            )
        )
    faces.append(
        Part.Face(Part.makePolygon([V(1, 1, 0), V(3, 1, 0), V(3, 3, 0), V(1, 3, 0), V(1, 1, 0)]))
    )
    faces.append(
        Part.Face(
            Part.makePolygon(  # an underline through all of them
                [V(-1, -0.5, 0), V(80, -0.5, 0), V(80, 0.5, 0), V(-1, 0.5, 0), V(-1, -0.5, 0)]
            )
        )
    )
    for what, given in (("letters", faces[:12]), ("all", faces), ("two", faces[:2])):
        old = _old_merge_overlaps(list(given))
        new = text._merge_overlaps(list(given))
        key = lambda out: [(round(f.Area, 9), _vec(f.CenterOfMass)) for f in out]  # noqa: E731
        _print(key(new) == key(old), "text_merge %s: %d faces == %d" % (what, len(new), len(old)))
    try:
        spec = dict(text.default_spec(), text="Fission 180 AVAWAY", height=5.0, width=150.0)
        spec["font"] = text.default_family()
        plan = text.plan(spec, None)
        letters = []
        for g in plan.glyphs:
            if not g.shape.faces:
                continue
            m = text._matrix(g.transform)
            wires = [w.transformGeometry(m) for w in g.shape.wires]
            letters += text.make_faces([w for w in wires if w.isClosed()])
    except Exception as exc:
        letters = []
        print("kept check (no font here: %s)" % exc, flush=True)
    if letters:
        old = _old_merge_overlaps(list(letters))
        new = text._merge_overlaps(list(letters))
        key = lambda out: [(round(f.Area, 9), _vec(f.CenterOfMass)) for f in out]  # noqa: E731
        _print(key(new) == key(old), "text_merge font: %d faces == %d" % (len(new), len(old)))


def trim():
    import Part

    from fission180 import sketch_build as build
    from fission180 import sketch_modify_tools as tools

    doc = App.newDocument("KeptTrim")
    try:
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        for k in range(6):
            x = k * 30.0
            pts = [V(x, 0, 0), V(x + 20, 0, 0), V(x + 20, 20, 0), V(x, 20, 0)]
            for i in range(4):
                sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
        line = sk.addGeometry(Part.LineSegment(V(-5, 10, 0), V(200, 10, 0)))
        circle = sk.addGeometry(Part.Circle(V(50, 10, 0), V(0, 0, 1), 12))
        doc.recompute()
        for geo in (line, circle, 0, 5):
            cuts = build.intersections(sk, geo)
            for x in (-4.0, 12.0, 41.0, 55.0, 133.0, 199.0):
                point = (x, 10.0 if geo != 0 else 0.0)
                old, new = build.piece(sk, geo, point), build.piece(sk, geo, point, cuts)
                _print(new == old, "trim piece of %d at %g: %r == %r" % (geo, x, new, old))

        class Tool:  # what _CurveTool.cuts reads: the sketch and its geometry snapshot
            def __init__(self):
                self.sketch = sk
                self.snapshot = object()

            def geometry(self):
                return self.snapshot

        tool = Tool()
        asked = []
        real = build.intersections
        build.intersections = lambda s, g: asked.append(g) or real(s, g)
        try:
            first = tools._CurveTool.cuts(tool, line)
            again = tools._CurveTool.cuts(tool, line)
            tools._CurveTool.cuts(tool, circle)
            _print(first is again and asked == [line, circle], "trim cuts once per curve")
            tool.snapshot = object()  # the sketch changed: a new snapshot
            tools._CurveTool.cuts(tool, line)
            _print(asked == [line, circle, line], "trim cuts again after a change")
            tool._cuts = None  # (what changed() / undone() do)
            tools._CurveTool.cuts(tool, line)
            _print(asked == [line, circle, line, line], "trim cuts again after changed()")
        finally:
            build.intersections = real
    finally:
        App.closeDocument(doc.Name)


def neon():
    from pivy import coin

    from fission180 import neon_palette, neon_view
    from fission180 import neon_view_core as core

    def colours_of(material, names):
        return [tuple(round(c, 6) for c in getattr(material, n)[0].getValue()) for n in names]

    for hologram in (False, True):
        palette = {"primary": "#22d3ee", "outline": "#22d3ee", "background": "#05070d"}
        style = {"hologram": hologram, "rim": False, "colours": core.colours(palette, hologram)}
        root = coin.SoSeparator()
        edge = coin.SoSeparator()
        edge.setName("Edge")
        flat = coin.SoSeparator()
        flat.setName("FlatRoot")
        root.addChild(edge)
        root.addChild(flat)
        neon_view._apply_outline(edge, style["colours"]["edge"])
        neon_view._apply_hologram(flat, style)
        before = root.getNodeId()
        neon_view._apply_outline(edge, style["colours"]["edge"])
        neon_view._apply_hologram(flat, style)
        _print(
            root.getNodeId() == before, "neon %s: the same colours again touch nothing" % hologram
        )
        _index, material = neon_view._find_child(edge, neon_view.EDGE_NODE)
        want = tuple(round(c, 6) for c in neon_palette.rgb01(style["colours"]["edge"]))
        _print(
            colours_of(material, ("diffuseColor", "emissiveColor")) == [want, want]
            and material.isOverride(),
            "neon %s: outline colour %r" % (hologram, want),
        )
        other = core.colours({"primary": "#ff3b6b", "outline": "#ff3b6b"}, hologram)
        neon_view._apply_outline(edge, other["edge"])
        want = tuple(round(c, 6) for c in neon_palette.rgb01(other["edge"]))
        _print(
            root.getNodeId() != before
            and colours_of(material, ("diffuseColor", "emissiveColor")) == [want, want],
            "neon %s: a new colour is written %r" % (hologram, want),
        )
        if hologram:
            _index, glass = neon_view._find_child(flat, neon_view.HOLO_NODE)
            got = colours_of(
                glass, ("diffuseColor", "ambientColor", "specularColor", "emissiveColor")
            )
            rgb = lambda name: tuple(  # noqa: E731
                round(c, 6) for c in neon_palette.rgb01(style["colours"][name])
            )
            _print(
                got == [rgb("glass"), rgb("glass"), rgb("glow"), rgb("glass_glow")]
                and abs(glass.transparency[0] - core.HOLOGRAM_TRANSPARENCY) < 1e-6
                and glass.transparency.getNum() == 1
                and glass.isOverride(),
                "neon hologram glass: %r" % got,
            )


def anim():
    from fission180 import animation, animation_ui, animation_view, doc_epoch
    from fission180 import animation_core as core

    doc_epoch.install()
    doc = App.newDocument("KeptAnim")
    try:
        doc.UndoMode = 1
        parts = []
        for i in range(4):
            p = doc.addObject("App::Part", "Part%d" % i)
            p.Placement = App.Placement(V(i * 10, 0, 0), App.Rotation(V(0, 0, 1), 10 * i))
            parts.append(p)

        def run(data):
            board = animation._board(data, animation.FIRST)
            core.record_transform(board, parts[0].Name, (10, 0, 0), (0, 0, 1), 30.0, (0, 0, 0), 1)

        animation.change(doc, "Setup", run)
        doc.recompute()
        _print(
            animation_ui._board_key(doc) == animation_ui._data_key(doc)[:3],
            "anim board key is the full key's first part",
        )
        state = animation_view._Shown()
        homes = lambda: [animation_view._home_key(state, c) for c in parts]  # noqa: E731
        fresh = lambda: [animation_view._key(c.Placement) for c in parts]  # noqa: E731
        _print(homes() == fresh(), "anim home keys")

        def change(what, fn):
            before = (animation_ui._epoch(doc), animation_ui._data_key(doc))
            fn()
            after = (animation_ui._epoch(doc), animation_ui._data_key(doc))
            _print(
                after[1] != before[1] and after[0] != before[0],
                "anim %s: the key changed and so did the count" % what,
            )
            _print(homes() == fresh(), "anim %s: home keys follow" % what)

        def placed():
            doc.openTransaction("Move")
            parts[1].Placement = App.Placement(V(3, 4, 5), App.Rotation())
            doc.commitTransaction()

        change("Placement", placed)
        change("Label", lambda: setattr(parts[2], "Label", "Arm"))
        change("Visibility", lambda: setattr(parts[3], "Visibility", False))
        change("a new component", lambda: doc.addObject("App::Part", "Part9"))
        change("a deleted component", lambda: doc.removeObject("Part9"))

        def storyboards(data):
            board = animation._board(data, animation.FIRST)
            core.record_transform(board, parts[1].Name, (0, 5, 0), (0, 0, 1), 0.0, (0, 0, 0), 2)

        change("the storyboards", lambda: animation.change(doc, "More", storyboards))
        change("undo", doc.undo)
        change("redo", doc.redo)
    finally:
        App.closeDocument(doc.Name)


def live():
    import Part

    from fission180 import live_core, live_shapes

    class SlowFaces(live_shapes.Faces):
        """Faces as before 2026-12: BoundBox.isInside per point and edge, key() every time."""

        def key(self, shape):
            return (shape.hashCode(), str(shape.Orientation))

        def boundary(self, face):
            out = []
            for edge in face.Edges:
                pts, box = self.polyline(edge)
                ends = [(live_shapes._tuple(v.Point), v) for v in edge.Vertexes]
                out.append((edge, pts, box, ends))
            return out

        def on(self, p, face, bounds):
            found = [face]
            reach = self.deflection * 1.5 + self.tol * 10.0
            vec = App.Vector(*p)
            for edge, pts, box, ends in bounds:
                if not box.isInside(vec):
                    continue
                at_vertex = False
                faces = []
                for q, vertex in ends:
                    if live_core.norm(live_core.sub(p, q)) <= self.tol * 100.0:
                        faces += self.faces_of_vertex(vertex)
                        at_vertex = True
                if at_vertex or live_core.near_polyline(p, pts, reach):
                    faces += self.faces_of_edge(edge)
                for f in faces:
                    if not any(f.isSame(g) for g in found):
                        found.append(f)
            return found

    class SlowShell(live_shapes.ShellPicture):
        def _is_opened(self, face):
            return any(face.isSame(f) for f in self.opened)

        def _offset_move(self, rows):
            return live_core.offset_move(rows)

    class SlowOffset(live_shapes.OffsetPicture):
        def _is_moved(self, face):
            return any(face.isSame(f) for f in self.moved)

        def _offset_move(self, rows):
            return live_core.offset_move(rows)

    def slow(make):
        kept = live_shapes.Faces
        live_shapes.Faces = SlowFaces
        try:
            return make()
        finally:
            live_shapes.Faces = kept

    def arrays(pic):
        names = ("points", "pa", "pb", "pg", "triangles", "line_points", "la", "lb", "lg", "lines")
        return [getattr(pic, n) for n in names]

    plate = Part.makeBox(130, 60, 5)
    holes = [
        Part.makeCylinder(1.5, 5, V(10 + 10 * i, 15 + 30 * j, 0))
        for i in range(12)
        for j in range(2)
    ]
    plate = plate.cut(Part.makeCompound(holes)).removeSplitter()
    top = "Face%d" % (1 + max(range(len(plate.Faces)), key=lambda i: plate.Faces[i].CenterOfMass.z))
    cylinder = Part.makeCylinder(10, 20)
    cases = [
        (
            "plate shell inside",
            lambda c: c(plate, [top], "inside"),
            live_shapes.ShellPicture,
            SlowShell,
        ),
        (
            "plate shell both",
            lambda c: c(plate, [top], "both"),
            live_shapes.ShellPicture,
            SlowShell,
        ),
        (
            "cylinder shell",
            lambda c: c(cylinder, ["Face3"], "outside"),
            live_shapes.ShellPicture,
            SlowShell,
        ),
        ("plate press pull", lambda c: c(plate, [top]), live_shapes.OffsetPicture, SlowOffset),
        (
            "hole wall press pull",
            lambda c: c(plate, ["Face7"]),
            live_shapes.OffsetPicture,
            SlowOffset,
        ),
        (
            "cylinder press pull",
            lambda c: c(cylinder, ["Face1"]),
            live_shapes.OffsetPicture,
            SlowOffset,
        ),
    ]
    for what, make, fast_cls, slow_cls in cases:
        fast = make(fast_cls)
        before = slow(lambda: make(slow_cls))
        _print(
            arrays(fast) == arrays(before) and len(fast.points) > 0,
            "live %s: %d points, %d triangles" % (what, len(fast.points), len(fast.triangles)),
        )


def main():
    for case in (com, interference, flat, text_frame, text_merge, trim, neon, anim, live):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s" % (case.__name__, exc))
    print("kept check done %d" % _count[0], flush=True)
