# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tooltips of the SURFACE tab (builder tips-solid, wave 8).

Only the SURFACE tab's own commands are here: the commands it shares with the SOLID tab
(Create Sketch, Press Pull, Fillet, Thicken, Boundary Fill, Split Body...) have their one
entry in tips/solid.py, the tab they appear in first. Same format as tips/solid.py; the texts
describe Fission 180's own dialogs (surface_ui.py, surfmod_ui.py). Pictures are made by
tools/fission180/tip_pictures_surface.py.

A surface body is a skin with no inside: it has area but no volume. Thicken or Stitch makes
a solid from it. Pure data: no FreeCAD, no Qt.
"""

from ..i18n import tr

TIPS = {
    # ------------------------------------------------------------------ CREATE
    "Fission180_SurfaceExtrude": {
        "summary": tr("Pushes sketch curves out into a surface: a thin skin with no caps and no "
        "inside."),
        "what": tr("Works with open curves too: a line becomes a flat wall, a curve a curved one. Use "
        "surfaces to shape parts that are hard to make as solids, then Thicken or Stitch them. "
        "One Side, Two Sides or Symmetric, a Distance and a taper angle."),
        "steps": [
            tr("Sketch the curves (open or closed)."),
            tr("On the SURFACE tab click Extrude."),
            tr("Click the curves (Chain Selection takes the joined ones)."),
            tr("Drag the arrow or type the Distance."),
            tr("Click OK: a new surface body appears."),
        ],
        "tips": [
            tr("The SOLID tab's Extrude makes a solid from a closed area instead."),
        ],
        "picture": "surface_extrude.png",
    },
    "Fission180_SurfaceRevolve": {
        "summary": tr("Turns sketch curves around an axis into a surface (a lampshade, a funnel)."),
        "what": tr("Sweeps open or closed curves round a line, a part edge or an origin axis, as far "
        "as an angle (Partial), To an object or a Full turn. The result is a surface body."),
        "steps": [
            tr("Sketch the curve next to the line it turns about."),
            tr("On the SURFACE tab click Revolve and click the curve."),
            tr("Click the axis: a sketch line, an edge or an origin axis."),
            tr("Type the Angle or drag the handle, then click OK."),
        ],
        "tips": [],
        "picture": "surface_revolve.png",
    },
    "Fission180_SurfaceSweep": {
        "summary": tr("Carries sketch curves along a path to make a surface."),
        "what": tr("The profile curve follows the path; Path + Guide Rail lets a second curve steer "
        "it and Path + Guide Surface keeps its angle to faces. Twist and taper as for the solid "
        "Sweep."),
        "steps": [
            tr("Sketch the profile curve and the path."),
            tr("On the SURFACE tab click Sweep."),
            tr("Click the profile, then the Path box and the path."),
            tr("Set Distance, Twist or Taper if needed, then click OK."),
        ],
        "tips": [],
        "picture": "surface_sweep.png",
    },
    "Fission180_SurfaceLoft": {
        "summary": tr("Makes a smooth surface through two or more curves, in the order you click "
        "them."),
        "what": tr("Each curve (open or closed) is a section the skin passes through. Rails or a "
        "centerline guide the sides; end conditions set how it starts and ends."),
        "steps": [
            tr("Sketch the section curves on their planes."),
            tr("On the SURFACE tab click Loft."),
            tr("Click the curves in order."),
            tr("Optionally click the Rails box and pick guide curves, then click OK."),
        ],
        "tips": [],
        "picture": "surface_loft.png",
    },
    "Fission180_Patch": {
        "summary": tr("Fills a closed loop of edges or curves with a surface, like a lid on an "
        "opening."),
        "what": tr("Closes a hole in a surface body or makes a skin inside a loop of sketch curves. "
        "Continuity Connected just meets the edges; Tangent or Curvature blends smoothly into the "
        "faces around them."),
        "steps": [
            tr("On the SURFACE tab click Patch."),
            tr("Click the edges or curves of the closed loop (Chain Selection helps)."),
            tr("Choose the Continuity: Connected, Tangent or Curvature."),
            "Click OK.",
        ],
        "tips": [
            tr("Interior Rails / Points push the patch through extra curves or points."),
        ],
        "picture": "surface_patch.png",
    },
    "Fission180_Ruled": {
        "summary": tr("Makes a straight band leaving edges at a distance and an angle."),
        "what": tr("From each edge picked, a strip of the Distance goes out: Tangent to the face, "
        "Normal to it, or along a Direction you pick, turned by the Angle. Use it for flanges and "
        "run-offs on surface models."),
        "steps": [
            tr("On the SURFACE tab click Ruled."),
            tr("Click the edges."),
            tr("Choose the Type: Tangent, Normal or Direction."),
            tr("Type the Distance and the Angle, then click OK."),
        ],
        "tips": [],
        "picture": "surface_ruled.png",
    },
    "Fission180_SurfaceOffset": {
        "summary": tr("Makes a new surface at a distance from faces, keeping their shape."),
        "what": tr("Copies faces of a solid or a surface outward or inward by the Distance as a new "
        "surface body. Sharp Offset keeps corners sharp; Rounded Offset rounds them."),
        "steps": [
            tr("On the SURFACE tab click Offset."),
            tr("Click the faces (Chain Selection takes the joined ones)."),
            tr("Drag the arrow or type the Distance."),
            tr("Choose Sharp or Rounded Offset, then click OK."),
        ],
        "tips": [],
        "picture": "surface_offset.png",
    },
    # ------------------------------------------------------------------ MODIFY
    "Fission180_Trim": {
        "summary": tr("Cuts surfaces with a tool and removes the pieces you click."),
        "what": tr("Pick a trimming tool (a surface, a plane, a sketch curve or a body): the surfaces "
        "it crosses fall into pieces; click the pieces to remove and they turn red."),
        "steps": [
            tr("On the SURFACE tab click Trim."),
            tr("Click the trimming tool."),
            tr("Click the pieces to remove (click a red one again to keep it)."),
            "Click OK.",
        ],
        "tips": [
            tr("Untrim brings the trimmed-away part of a face back."),
        ],
        "picture": "surface_trim.png",
    },
    "Fission180_Untrim": {
        "summary": tr("Removes holes or the outer boundary of a surface's faces, filling them back "
        "in."),
        "what": tr("Type All Edges, Internal Edges or External Edges untrims every loop of that kind "
        "on the faces you pick; Manual takes the loops you click. Extend pushes the outer "
        "boundary further out."),
        "steps": [
            tr("On the SURFACE tab click Untrim."),
            tr("Choose the Type."),
            tr("Click the faces (or, with Manual, an edge of each loop)."),
            "Click OK.",
        ],
        "tips": [
            tr("Keep Copy keeps the surface as it was in a body of its own."),
        ],
        "picture": "surface_untrim.png",
    },
    "Fission180_SurfaceExtend": {
        "summary": tr("Carries a surface on past its outside edges by a distance."),
        "what": tr("Click open edges of a surface body and type how far: Natural follows the "
        "surface's own shape, Tangent goes straight on, Perpendicular turns square to it."),
        "steps": [
            tr("On the SURFACE tab click Extend."),
            tr("Click the open edges to extend."),
            tr("Drag the arrow or type the Distance."),
            tr("Choose the Extend Type, then click OK."),
        ],
        "tips": [],
        "picture": "surface_extend.png",
    },
    "Fission180_Stitch": {
        "summary": tr("Joins surface bodies at their shared edges; a closed result becomes a solid."),
        "what": tr("Pick the surface bodies that meet: they become one body. When they close off a "
        "volume the body becomes a solid (the edges that join turn green). Tolerance sets how "
        "large a gap may be closed."),
        "steps": [
            tr("On the SURFACE tab click Stitch."),
            tr("Click the surface bodies to join."),
            tr("Raise the Tolerance if small gaps stay open."),
            "Click OK.",
        ],
        "tips": [
            tr("Unstitch takes the faces apart again."),
        ],
        "picture": "surface_stitch.png",
    },
    "Fission180_Unstitch": {
        "summary": tr("Takes faces out of a body, each one a surface body of its own."),
        "what": tr("Click faces of a solid or of a surface body: they come apart along their edges "
        "and can be moved, replaced or deleted one by one. A solid that loses a face becomes a "
        "surface."),
        "steps": [
            tr("On the SURFACE tab click Unstitch."),
            tr("Click the faces (or bodies) to take apart."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "surface_unstitch.png",
    },
    "Fission180_ReverseNormal": {
        "summary": tr("Turns a surface over, so its front side points the other way."),
        "what": tr("A surface has a front and a back. Thicken, Offset and the analyses use the front; "
        "reverse it when they go the wrong way."),
        "steps": [
            tr("On the SURFACE tab click Reverse Normal."),
            tr("Click the surface bodies to turn over."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "surface_reverse_normal.png",
    },
    "Fission180_SurfaceMerge": {
        "summary": tr("Merges faces next to each other on one surface body into one face."),
        "what": tr("Faces that lie on the same surface (like the pieces Split Face leaves) become one "
        "face again, so the next tool sees one face."),
        "steps": [
            tr("On the SURFACE tab click Merge."),
            tr("Click the faces next to each other."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "surface_merge.png",
    },
}
