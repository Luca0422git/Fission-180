# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every size of every family of the hardware library built (its shortest length), in real
FreeCAD without a window (Fission180Tests/unit/test_hardware_sizes_freecad.py runs it): one
sound solid, from the bottom to the top the standard's table gives (measured on its edges),
as wide as the table says, and of the volume worked out by hand. The heads of button head
screws were 7 to 11 % too low until 2026-12-22 (the socket cut the dome's top off).

Prints one "hardware sizes BAD <what>" for each that is not right and "hardware sizes done <n>"."""

import math
import traceback

WIDTHS = ("dk", "D", "d2", "outside", "diameter")  # the table's name for the widest place


def _points(shape):
    for edge in shape.Edges:
        if edge.Length > 1e-6:  # (the tip of a cone or a ball is an edge of no length)
            for point in edge.discretize(48):
                yield point


def _width(kind, dims):
    from fission180 import hardware_core as core

    if kind == "ring":
        return max(core.ring_diameters(dims))
    if kind in ("pin", "setscrew"):
        return dims["d"]
    return next((dims[name] for name in WIDTHS if name in dims), None)


def _wrong(kind, options, variant):
    from fission180 import hardware_core as core
    from fission180 import hardware_shapes as shapes

    solid = shapes.raw_solid(core.with_defaults(options))
    dims = core.dims(options["standard"], options["size"], variant)
    found = []
    if not solid.isValid() or len(solid.Solids) != 1:
        found.append("not one sound solid")
    wanted = core.volume(options)
    if wanted is not None and abs(solid.Volume - wanted) > 2e-4 * wanted:
        found.append("volume %.4f, by hand %.4f" % (solid.Volume, wanted))
    if kind == "oring":
        return found  # (a ring's edges are only its seams: the volume says both diameters)
    points = list(_points(solid))
    low, high = core.extent(options)
    ends = min(p.z for p in points), max(p.z for p in points)
    if abs(ends[0] - low) > 2e-3 or abs(ends[1] - high) > 2e-3:
        found.append("from %.3f to %.3f, the table %.3f to %.3f" % (ends + (low, high)))
    width = _width(kind, dims)
    across = 2 * max(math.hypot(p.x, p.y) for p in points)
    if width is not None and abs(across - width) > 0.01 * width + 1e-3:
        found.append("%.3f across, the table %.3f" % (across, width))
    return found


def main():
    from fission180 import hardware_core as core

    built = 0
    for kind, _label in core.KINDS:
        for system, _label in core.SYSTEMS:
            for entry in core.standards(kind, system):
                standard = entry if isinstance(entry, str) else entry[0]
                for size in core.sizes(standard):
                    for variant in ("open", "zz", "2rs") if kind == "bearing" else (None,):
                        options = {"standard": standard, "size": size}
                        if core.has_length(standard):
                            options["length"] = core.lengths(standard, size)[0]
                        if variant:
                            options["variant"] = variant
                        built += 1
                        try:
                            found = _wrong(kind, options, variant)
                        except Exception:
                            found = [traceback.format_exc().replace("\n", " | ")[-300:]]
                        if found:
                            name = "%s %s %s" % (standard, size, variant or "")
                            print(
                                "hardware sizes BAD %s: %s" % (name, "; ".join(found)), flush=True
                            )
    print("hardware sizes done %d" % built, flush=True)
