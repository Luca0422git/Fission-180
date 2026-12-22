# SPDX-License-Identifier: LGPL-2.1-or-later
"""Patterns meet without a seam (known issue "wood grain can show seams on a free-form
face"): on real solids, every spot two triangles share shows the same spot of the pattern
(appearance_draw.mapped, the arithmetic the 3D view draws with). Run in FreeCAD without a
window by Fission180Tests/unit/test_texture_seams_freecad.py. Prints "seams OK <name>" or
"seams FAIL <name>: <what>" per check and "seams done <count>" at the end."""

import math
import traceback

from Fission180Tests.headless import work_clock

RESULTS = []
COMPARED = {"pairs": 0}  # how many shared points the last _worst() compared
OAK = (0.72, 0.56, 0.36)


def _out(name, ok, detail=""):
    RESULTS.append((name, ok))
    print(
        "seams %s %s%s" % ("OK" if ok else "FAIL", name, "" if ok else ": %s" % detail), flush=True
    )


def _display(shape, deflection=0.3):
    """(points, corner indices, triangles per face) as FreeCAD's view draws a solid: each
    face its own points, three corners and a -1 per triangle; and the face's normal at each
    point (FreeCAD's view has the same: smooth over a curved face)."""
    points, corners, parts, normals = [], [], [], []
    shape.tessellate(deflection)  # (one mesh for the solid: faces share their edges' points)
    for face in shape.Faces:
        verts, tris = face.tessellate(deflection)
        base = len(points)
        for v in verts:
            points.append((v.x, v.y, v.z))
            try:
                n = face.normalAt(*face.Surface.parameter(v))
                normals.append((n.x, n.y, n.z))
            except Exception:
                normals.append((0.0, 0.0, 0.0))
        for a, b, c in tris:
            corners += [base + a, base + b, base + c, -1]
        parts.append(len(tris))
    return (points, corners, parts), normals


def _worst(shape, texture, across_faces, options=None, deflection=0.3):
    """The largest jump where two triangles meet (across two faces, or inside one): in each
    layer the pattern drawn (its spot, in repeats, whole repeats apart counting as none) and
    how strongly it shows (0..1; a layer missing on one side shows 0 there)."""
    from fission180 import appearance_draw

    display, normals = _display(shape, deflection)
    kinds = appearance_draw._face_kinds(shape)
    whole = appearance_draw._whole_rounds(shape)
    box = appearance_draw.body_box(shape)
    group = {"texture": texture, "scale": 100.0, "rotation": 0.0, "faces": None, "map": options}
    layers = appearance_draw.mapped(group, display, kinds, box, normals, whole)
    records = {}  # point -> [(face, layer, uv, alpha)]
    for number, layer in enumerate(layers):
        alphas = layer["alphas"]
        for index, (point, uv) in enumerate(zip(layer["points"], layer["uvs"])):
            key = tuple(round(c, 4) for c in point)
            alpha = 1.0 if alphas is None else alphas[index]
            face = layer["faces"][index // 3]
            records.setdefault(key, []).append((face, number, uv, alpha))
    worst = 0.0
    COMPARED["pairs"] = 0

    def compare(uva, aa, uvb, ab):
        COMPARED["pairs"] += 1
        gap_worst = abs(aa - ab)
        if uva is not None and uvb is not None and min(aa, ab) > 0.01:
            for x, y in zip(uva, uvb):
                gap = abs(x - y) % 1.0
                gap_worst = max(gap_worst, min(gap, 1.0 - gap))
        return gap_worst

    for items in records.values():
        if across_faces:
            by_face = {}
            for face, number, uv, alpha in items:
                by_face.setdefault(face, {})[number] = (uv, alpha)
            faces = list(by_face)
            for i in range(len(faces)):
                for j in range(i + 1, len(faces)):
                    la, lb = by_face[faces[i]], by_face[faces[j]]
                    for number in set(la) | set(lb):
                        uva, aa = la.get(number, (None, 0.0))
                        uvb, ab = lb.get(number, (None, 0.0))
                        worst = max(worst, compare(uva, aa, uvb, ab))
        else:
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    fa, na, uva, aa = items[i]
                    fb, nb, uvb, ab = items[j]
                    if fa == fb and na == nb:
                        worst = max(worst, compare(uva, aa, uvb, ab))
    return worst


def check_board_wood_meets_itself():
    """A board in oak (Automatic): its top, sides and ends meet in the same wood."""
    import Part

    board = Part.makeBox(40, 30, 10)
    worst = _worst(board, "wood_oak", across_faces=True)
    _out("board_wood_meets_itself", worst < 1e-5 and COMPARED["pairs"] >= 8, "a %.3f repeat jump at an edge" % worst)


def check_dowel_wood_meets_its_ends():
    """A turned dowel (a cylinder and its two ends) in walnut: no seam at its rims."""
    import Part

    dowel = Part.makeCylinder(6, 70)
    worst = _worst(dowel, "wood_wavy", across_faces=True)
    _out("dowel_wood_meets_its_ends", worst < 1e-5 and COMPARED["pairs"] >= 20, "a %.3f repeat jump at a rim" % worst)


def _bump(size=40.0, rows=7):
    import Part
    import FreeCAD as App

    grid = []
    for i in range(rows):
        row = []
        for j in range(rows):
            x, y = size * i / (rows - 1), size * j / (rows - 1)
            row.append(App.Vector(x, y, 6.0 * math.sin(x / 9.0) * math.cos(y / 11.0)))
        grid.append(row)
    surface = Part.BSplineSurface()
    surface.interpolate(grid)
    return surface.toShape()


def check_free_form_face_has_no_seam_inside():
    """A free-form (B-spline) face in leather: one projection for the whole face."""
    face = _bump()
    worst = _worst(face, "leather", across_faces=False)
    _out("free_form_face_has_no_seam_inside", worst < 1e-5 and COMPARED["pairs"] >= 50, "a %.3f repeat jump inside" % worst)


def check_free_form_face_wood_too():
    face = _bump()
    worst = _worst(face, "wood_oak", across_faces=False)
    _out("free_form_face_wood_too", worst < 1e-5 and COMPARED["pairs"] >= 50, "a %.3f repeat jump inside" % worst)


def check_lofted_tube_has_no_seam_inside():
    """A lofted tube (circle to ellipse: free-form faces all round) in carbon weave."""
    import FreeCAD as App
    import Part

    low = Part.Wire([Part.makeCircle(10, App.Vector(0, 0, 0))])
    high = Part.Wire([Part.Ellipse(App.Vector(0, 0, 40), 14, 7).toShape()])
    tube = Part.makeLoft([low, high], False, False)
    kinds = [f.Surface.TypeId for f in tube.Faces]
    worst = _worst(tube, "carbon", across_faces=False)
    _out(
        "lofted_tube_has_no_seam_inside",
        worst < 1e-5 and COMPARED["pairs"] >= 50 and any("BSpline" in k for k in kinds),
        "a %.3f repeat jump inside (%s)" % (worst, kinds),
    )


def check_filleted_box_patterns_run_over_the_rounds():
    """A box with rounded edges and corners in leather and in carbon weave (Automatic): the
    pattern runs from the top over the rounds onto the sides without a jump (the three
    projections blend where the rounds turn; before, each face had its own plane)."""
    import Part

    solid = Part.makeBox(40, 30, 10)
    solid = solid.makeFillet(3.0, solid.Edges)
    worst, pairs = 0.0, []
    for name in ("leather", "carbon"):
        worst = max(worst, _worst(solid, name, across_faces=True))
        pairs.append(COMPARED["pairs"])
    _out(
        "filleted_box_patterns_run_over_the_rounds",
        worst < 0.02 and min(pairs) >= 100,
        "a jump of %.3f (spot in repeats, or strength) where a round meets a face, %s points"
        % (worst, pairs),
    )


def check_sharp_box_keeps_its_faces_whole():
    """A sharp box in leather: every face shows the pattern fully (no blend on a face that
    looks along an axis), one layer per side looked along."""
    import Part

    from fission180 import appearance_draw

    box = Part.makeBox(40, 30, 10)
    display, normals = _display(box)
    group = {"texture": "leather", "scale": 100.0, "rotation": 0.0, "faces": None, "map": None}
    layers = appearance_draw.mapped(
        group, display, appearance_draw._face_kinds(box), appearance_draw.body_box(box),
        normals, appearance_draw._whole_rounds(box),
    )
    ok = len(layers) == 6 and all(layer["alphas"] is None for layer in layers)
    _out("sharp_box_keeps_its_faces_whole", ok, [(l["key"], l["alphas"] is None) for l in layers])


def check_big_part_is_quick():
    """A part of some 20 000 triangles with curved faces maps in well under a second per
    pattern (the 3D view draws a big part's pattern a moment after its last change)."""
    import Part

    from fission180 import appearance_draw

    solid = Part.makeBox(80, 60, 20)
    solid = solid.makeFillet(5.0, solid.Edges)
    display, normals = _display(solid, 0.02)
    triangles = sum(display[2])
    kinds = appearance_draw._face_kinds(solid)
    whole = appearance_draw._whole_rounds(solid)
    box = appearance_draw.body_box(solid)
    times = {}
    for texture in ("wood_oak", "leather"):
        group = {"texture": texture, "scale": 100.0, "rotation": 0.0, "faces": None, "map": None}
        start = work_clock.start()
        appearance_draw.mapped(group, display, kinds, box, normals, whole)
        times[texture] = work_clock.since(start)
    per_k = max(times.values()) / max(1, triangles) * 1000.0
    _out(
        "big_part_is_quick",
        triangles > 5000 and per_k < 0.1,
        "%d triangles, %s s (%.3f s per 1000)" % (triangles, times, per_k),
    )
    print("seams info %d triangles mapped in %s s" % (triangles, times), flush=True)


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("check_") and callable(fn):
            try:
                fn()
            except Exception as exc:
                _out(name[len("check_"):], False, "%s\n%s" % (exc, traceback.format_exc()))
    print("seams done %d" % len(RESULTS), flush=True)
