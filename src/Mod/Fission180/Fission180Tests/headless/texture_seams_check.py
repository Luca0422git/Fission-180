# SPDX-License-Identifier: LGPL-2.1-or-later
"""Patterns meet without a seam (known issue "wood grain can show seams on a free-form
face"): on real solids, every spot two triangles share shows the same spot of the pattern
(appearance_draw.mapped, the arithmetic the 3D view draws with). Run in FreeCAD without a
window by Fission180Tests/unit/test_texture_seams_freecad.py. Prints "seams OK <name>" or
"seams FAIL <name>: <what>" per check and "seams done <count>" at the end."""

import math
import time
import traceback

RESULTS = []
OAK = (0.72, 0.56, 0.36)


def _out(name, ok, detail=""):
    RESULTS.append((name, ok))
    print(
        "seams %s %s%s" % ("OK" if ok else "FAIL", name, "" if ok else ": %s" % detail), flush=True
    )


def _display(shape, deflection=0.3):
    """(points, corner indices, triangles per face) as FreeCAD's view draws a solid: each
    face its own points, three corners and a -1 per triangle."""
    points, corners, parts = [], [], []
    for face in shape.Faces:
        verts, tris = face.tessellate(deflection)
        base = len(points)
        points += [(v.x, v.y, v.z) for v in verts]
        for a, b, c in tris:
            corners += [base + a, base + b, base + c, -1]
        parts.append(len(tris))
    return points, corners, parts


def _faces_of(display):
    """The face number of every corner mapped (every face taken)."""
    out = []
    for index, count in enumerate(display[2]):
        out += [index] * (3 * count)
    return out


def _worst(shape, texture, across_faces, options=None):
    """The largest gap (in repeats, whole repeats apart counting as none) between two
    corners at the same spot: across faces (across_faces) or inside one face."""
    from fission180 import appearance_draw

    display = _display(shape)
    kinds = appearance_draw._face_kinds(shape)
    box = appearance_draw.body_box(shape)
    group = {"texture": texture, "scale": 100.0, "rotation": 0.0, "faces": None, "map": options}
    points, uvs, _normals = appearance_draw.mapped(group, display, kinds, box)
    faces = _faces_of(display)
    seen = {}
    worst = 0.0
    for point, uv, face in zip(points, uvs, faces):
        key = tuple(round(c, 4) for c in point)
        for other_uv, other_face in seen.get(key, ()):
            if (other_face != face) != across_faces:
                continue
            for a, b in zip(uv, other_uv):
                gap = abs(a - b) % 1.0
                worst = max(worst, min(gap, 1.0 - gap))
        seen.setdefault(key, []).append((uv, face))
    return worst


def check_board_wood_meets_itself():
    """A board in oak (Automatic): its top, sides and ends meet in the same wood."""
    import Part

    board = Part.makeBox(40, 30, 10)
    worst = _worst(board, "wood_oak", across_faces=True)
    _out("board_wood_meets_itself", worst < 1e-5, "a %.3f repeat jump at an edge" % worst)


def check_dowel_wood_meets_its_ends():
    """A turned dowel (a cylinder and its two ends) in walnut: no seam at its rims."""
    import Part

    dowel = Part.makeCylinder(6, 70)
    worst = _worst(dowel, "wood_wavy", across_faces=True)
    _out("dowel_wood_meets_its_ends", worst < 1e-5, "a %.3f repeat jump at a rim" % worst)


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
    _out("free_form_face_has_no_seam_inside", worst < 1e-5, "a %.3f repeat jump inside" % worst)


def check_free_form_face_wood_too():
    face = _bump()
    worst = _worst(face, "wood_oak", across_faces=False)
    _out("free_form_face_wood_too", worst < 1e-5, "a %.3f repeat jump inside" % worst)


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
        worst < 1e-5 and any("BSpline" in k for k in kinds),
        "a %.3f repeat jump inside (%s)" % (worst, kinds),
    )


def check_big_part_is_quick():
    """A part of some 20 000 triangles with curved faces maps in well under a second per
    pattern (the 3D view draws a big part's pattern a moment after its last change)."""
    import Part

    from fission180 import appearance_draw

    solid = Part.makeBox(80, 60, 20)
    solid = solid.makeFillet(5.0, solid.Edges)
    display = _display(solid, 0.02)
    triangles = sum(display[2])
    kinds = appearance_draw._face_kinds(solid)
    box = appearance_draw.body_box(solid)
    times = {}
    for texture in ("wood_oak", "leather"):
        group = {"texture": texture, "scale": 100.0, "rotation": 0.0, "faces": None, "map": None}
        start = time.perf_counter()
        appearance_draw.mapped(group, display, kinds, box)
        times[texture] = time.perf_counter() - start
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
