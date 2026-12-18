# SPDX-License-Identifier: LGPL-2.1-or-later
"""The curvature comb of a sketch spline (Fusion: right-click a spline > Toggle Curvature
Display; its Setup Curvature Display sets the comb's Density, the number of teeth, and Scale,
their length: Autodesk help "Analyze curvature of edges" and the sketch spline help). The
drawing in the open sketch is sketch_curvature_ui.py; this is the comb itself, with the math of
INSPECT's Curvature Comb (analysis_core: comb_params, comb_gain, comb_tooth): a tooth at each
of `density` points along the curve, pointing away from the centre of curvature, as long as
the curvature there (the tallest a quarter of the curve's size at Scale 1).

No GUI code: the tests and the overlay use it.
"""

DENSITY = 30  # (INSPECT's Curvature Comb starts with these)
SCALE = 1.0
DENSITY_RANGE = (2, 100)
SCALE_RANGE = (0.05, 20.0)


def comb(curve, density=DENSITY, scale=SCALE):
    """The comb of Part curve `curve` (sketch coordinates): {"teeth": [((x, y), (x, y))] from
    the curve to the tip, "tips": [(x, y)] (the line joining the tips), "peak": the largest
    curvature (1/mm)}."""
    from . import analysis_core as core

    first, last = curve.FirstParameter, curve.LastParameter
    samples = []
    for t in core.comb_params(first, last, density):
        p = curve.value(t)
        point = (p.x, p.y, p.z)
        k, to_centre = 0.0, (0.0, 0.0, 0.0)
        try:
            k = abs(float(curve.curvature(t)))
            if k > 1e-9:
                c = curve.centerOfCurvature(t)
                to_centre = core.unit(core.sub((c.x, c.y, c.z), point))
            else:
                k = 0.0
        except Exception:
            k = 0.0
        samples.append((point, to_centre, k))
    try:
        reference = curve.toShape().BoundBox.DiagonalLength
    except Exception:
        reference = 1.0
    every = [k for _p, _c, k in samples]
    gain = core.comb_gain(every, reference, scale)
    teeth, tips = [], []
    for point, to_centre, k in samples:
        tip = core.comb_tooth(point, to_centre, k, gain)
        teeth.append(((point[0], point[1]), (tip[0], tip[1])))
        tips.append((tip[0], tip[1]))
    return {"teeth": teeth, "tips": tips, "peak": max(every or [0.0])}


def curve_through(points, size=None):
    """A smooth curve through a polyline of sketch points (the spline as FreeCAD draws it
    while one of its points is dragged), for the comb to follow the drag. None when there are
    too few points."""
    import FreeCAD as App
    import Part

    pts = []
    for x, y in points:
        if not pts or abs(x - pts[-1][0]) + abs(y - pts[-1][1]) > 1e-9:
            pts.append((x, y))
    if len(pts) < 4:
        return None
    vectors = [App.Vector(x, y, 0) for x, y in pts]
    if size is None:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        size = max(1e-6, max(xs) - min(xs) + max(ys) - min(ys))
    curve = Part.BSplineCurve()
    try:
        curve.approximate(Points=vectors, DegMin=3, DegMax=5, Tolerance=size * 1e-5)
    except Exception:
        try:
            curve.interpolate(vectors)
        except Exception:
            return None
    return curve


def clamp_density(value):
    return int(max(DENSITY_RANGE[0], min(DENSITY_RANGE[1], int(round(float(value))))))


def clamp_scale(value):
    return max(SCALE_RANGE[0], min(SCALE_RANGE[1], float(value)))
