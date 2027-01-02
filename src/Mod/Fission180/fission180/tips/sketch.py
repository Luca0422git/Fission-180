# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the SKETCH tab (wave 8, builder tips-sketch-drawing).

One entry per command id of the SKETCH tab that no earlier tab has (Create Sketch, Measure and
the other INSPECT / INSERT / SELECT commands are in tips/solid.py). The format is the one of
docs/fission180/dev/briefs/tips.md: summary, what, steps, tips, picture (a PNG in
fission180/icons/tips/, made by tools/fission180/tip_pictures_sketch.py).

The texts describe what Fission 180 does (read from the sketch_*.py tools and tried), in plain
words for a beginner. Pure data: no FreeCAD, no Qt."""

from ..i18n import tr

TIPS = {
    # ------------------------------------------------------------------ CREATE: lines
    "Fission180_SketchLine": {
        "summary": tr("Draw straight lines joined end to end; type a length and angle as you go."),
        "what": tr("Draws lines one after the other, each starting where the last one ended. Use it "
        "for any outline made of straight pieces. A click on the first point closes the shape, "
        "and a closed shape becomes a profile you can extrude."),
        "steps": [
            tr("Click where the first line starts."),
            tr("Click the end of the line, or type the length, Tab, the angle, Enter."),
            tr("Keep clicking: each line starts at the end of the last one."),
            tr("Click the first point again to close the shape, or press Esc to stop."),
        ],
        "tips": [
            tr("Press and drag from the end of the last line to draw a tangent arc."),
            tr("Hold Ctrl while you click to place a point without snapping."),
            tr("A line close to level or upright snaps and gets Horizontal or Vertical."),
        ],
        "picture": "sketch_line.png",
    },
    "Fission180_SketchMidpointLine": {
        "summary": tr("Draw a line from its middle outwards: both halves stay the same length."),
        "what": tr("Draws a line whose middle is the first point you click; the line grows the same "
        "way on both sides. Use it for a line centred on a point, such as a centre line through "
        "the origin."),
        "steps": [
            tr("Click where the middle of the line goes."),
            tr("Click one end, or type the length, Tab, the angle, Enter."),
            tr("The tool stays on for the next line; Esc stops it."),
        ],
        "tips": [
            tr("A first click on a point or curve keeps the line's middle on it."),
        ],
        "picture": "sketch_midpoint_line.png",
    },
    # ------------------------------------------------------------------ CREATE: rectangles
    "Sketcher_CreateRectangle": {
        "summary": tr("Draw a rectangle from two opposite corners."),
        "what": tr("Draws a level rectangle from one corner to the opposite corner. Its sides stay "
        "horizontal and vertical, so it is the quickest start for a plate or a box."),
        "steps": [
            tr("Click the first corner."),
            tr("Click the opposite corner, or type the width, Tab, the height, Enter."),
            tr("The tool stays on for the next rectangle; Esc stops it."),
        ],
        "tips": [
            tr("Typed values become dimensions you can change later."),
            tr("Start on the origin so the rectangle is tied to it."),
        ],
        "picture": "sketch_rect_2pt.png",
    },
    "Fission180_SketchRectangle3Point": {
        "summary": tr("Draw a rectangle at any angle: one side by two clicks, then its width."),
        "what": tr("Draws a rectangle that can be turned to any angle. The first two clicks give "
        "one side (its length and direction), the third gives the width. It stays a rectangle "
        "when you drag it later."),
        "steps": [
            tr("Click the first corner."),
            tr("Click the second corner, or type the length, Tab, the angle, Enter."),
            tr("Click to set the width, or type it and press Enter."),
        ],
        "tips": [
            tr("Use 2-Point Rectangle when the sides should be level and upright."),
        ],
        "picture": "sketch_rect_3pt.png",
    },
    "Sketcher_CreateRectangle_Center": {
        "summary": tr("Draw a rectangle from its centre outwards to a corner."),
        "what": tr("Draws a level rectangle centred on the first click. Use it for a shape that "
        "must sit centred on the origin or on a point, such as a plate around a hole."),
        "steps": [
            tr("Click the centre of the rectangle."),
            tr("Click a corner, or type the width, Tab, the height, Enter."),
            tr("The tool stays on for the next rectangle; Esc stops it."),
        ],
        "tips": [
            tr("Click the origin first: the rectangle stays centred on it."),
        ],
        "picture": "sketch_rect_center.png",
    },
    # ------------------------------------------------------------------ CREATE: circles
    "Sketcher_CreateCircle": {
        "summary": tr("Draw a circle from its centre; type the diameter."),
        "what": tr("Draws a circle around a centre point. It is the usual way to sketch a hole, "
        "a boss or a round plate: the closed circle is a profile for Extrude."),
        "steps": [
            tr("Click the centre."),
            tr("Click a point on the circle, or type the diameter and press Enter."),
            tr("The tool stays on for the next circle; Esc stops it."),
        ],
        "tips": [
            tr("A typed diameter becomes a dimension."),
            tr("Start on a corner or the origin to tie the circle to it."),
        ],
        "picture": "sketch_circle_center.png",
    },
    "Fission180_SketchCircle2Point": {
        "summary": tr("Draw a circle across two points: the ends of its diameter."),
        "what": tr("Draws a circle whose diameter goes from the first click to the second. Use it "
        "when you know where the circle's edge must touch on two sides."),
        "steps": [
            tr("Click one end of the diameter."),
            tr("Click the other end, or type the diameter and press Enter."),
        ],
        "tips": [
            tr("A click on a point or a curve makes the circle pass through it."),
        ],
        "picture": "sketch_circle_2pt.png",
    },
    "Sketcher_Create3PointCircle": {
        "summary": tr("Draw a circle through three points."),
        "what": tr("Draws the one circle that passes through three points you click. Use it to "
        "fit a circle to existing corners or points."),
        "steps": [
            tr("Click the first point on the circle."),
            tr("Click the second point."),
            tr("Click the third point: the circle is made."),
        ],
        "tips": [
            tr("Click existing points so the circle stays tied to them."),
        ],
        "picture": "sketch_circle_3pt.png",
    },
    "Fission180_SketchCircle2Tangent": {
        "summary": tr("Draw a circle that touches two lines."),
        "what": tr("Draws a circle tangent to two lines. Several circles fit between two lines; "
        "the side you click picks the one you want. Use it for a round that fills a corner."),
        "steps": [
            tr("Click the first line."),
            tr("Click the second line."),
            tr("Move to the side the circle goes and click, or type the radius and press Enter."),
        ],
        "tips": [
            tr("Lines selected before you start count as the first two clicks."),
            tr("Lines only: for arcs and circles use Tangent on a normal circle."),
        ],
        "picture": "sketch_circle_2tan.png",
    },
    "Fission180_SketchCircle3Tangent": {
        "summary": tr("Draw a circle that touches three lines."),
        "what": tr("Draws a circle tangent to three lines, such as the circle inside a triangle. "
        "Each gap between the lines holds one such circle: the one nearest the pointer is "
        "shown, and a click places it."),
        "steps": [
            tr("Click the first line."),
            tr("Click the second line."),
            tr("Click the third line."),
            tr("Move near the circle you want and click."),
        ],
        "tips": [
            tr("Works with lines only, as in Fusion."),
        ],
        "picture": "sketch_circle_3tan.png",
    },
    # ------------------------------------------------------------------ CREATE: arcs
    "Fission180_SketchArc3Point": {
        "summary": tr("Draw an arc through its start, its end and a point on it."),
        "what": tr("Draws an arc from a start point to an end point; the third click sets how far "
        "it bulges. Use it to join two points with a curve."),
        "steps": [
            tr("Click the start of the arc."),
            tr("Click the end of the arc."),
            tr("Move to bend it and click a point the arc passes through."),
        ],
        "tips": [
            tr("Start and end on existing points to join them."),
        ],
        "picture": "sketch_arc_3pt.png",
    },
    "Sketcher_CreateArc": {
        "summary": tr("Draw an arc around a centre: centre, start, end."),
        "what": tr("Draws an arc of a circle around the point you click first. Use it when you know "
        "where the centre must be, such as a rounded end around a hole."),
        "steps": [
            tr("Click the centre."),
            tr("Click the start of the arc (this also sets its radius)."),
            tr("Move round and click the end of the arc."),
        ],
        "tips": [
            tr("The arc runs the way you move the pointer round the centre."),
        ],
        "picture": "sketch_arc_center.png",
    },
    "Fission180_SketchTangentArc": {
        "summary": tr("Draw an arc that continues a line or arc smoothly from its end."),
        "what": tr("Starts an arc at the end of a line or arc and keeps it tangent there, so the "
        "two join without a corner. Use it for slots, hooks and rounded paths."),
        "steps": [
            tr("Click the end of a line or arc to start from."),
            tr("Click where the arc ends, or type the radius and press Enter."),
        ],
        "tips": [
            tr("The Line tool does the same: press and drag from the end of the last line."),
        ],
        "picture": "sketch_arc_tangent.png",
    },
    # ------------------------------------------------------------------ CREATE: polygons
    "Fission180_PolygonCircumscribed": {
        "summary": tr("Draw a regular polygon around a circle: centre, then the middle of an edge."),
        "what": tr("Draws a polygon with equal sides whose edges touch a construction circle. The "
        "size you type goes from the centre to the middle of an edge (half the size across "
        "the flats). Use it for a hexagon nut or bolt head."),
        "steps": [
            tr("Click the centre."),
            tr("Click the middle of an edge, or type the size and press Enter."),
            tr("Change the number of sides in the panel, or with U and J."),
        ],
        "tips": [
            tr("It starts with 6 sides."),
            tr("Inscribed Polygon is sized to its corners instead."),
        ],
        "picture": "sketch_poly_circ.png",
    },
    "Fission180_PolygonInscribed": {
        "summary": tr("Draw a regular polygon inside a circle: centre, then a corner."),
        "what": tr("Draws a polygon with equal sides whose corners lie on a construction circle. "
        "The size you type goes from the centre to a corner. Use it when a corner must reach a "
        "point."),
        "steps": [
            tr("Click the centre."),
            tr("Click a corner, or type the size and press Enter."),
            tr("Change the number of sides in the panel, or with U and J."),
        ],
        "tips": [
            tr("It starts with 6 sides."),
            tr("Circumscribed Polygon is sized to the middle of its edges instead."),
        ],
        "picture": "sketch_poly_insc.png",
    },
    "Fission180_SketchPolygonEdge": {
        "summary": tr("Draw a regular polygon from one of its edges."),
        "what": tr("Draws a polygon with equal sides from the two ends of one edge. Use it when one "
        "side must sit on a given line, such as a hexagon standing on a base."),
        "steps": [
            tr("Click one end of the edge."),
            tr("Click the other end, or type the length, Tab, the angle, Enter."),
            tr("Click the side the polygon goes to."),
        ],
        "tips": [
            tr("U and J, or a typed number, change the number of sides."),
        ],
        "picture": "sketch_poly_edge.png",
    },
    "Sketcher_CreateEllipseByCenter": {
        "summary": tr("Draw an ellipse: its centre, the end of its long axis, then its width."),
        "what": tr("Draws an oval curve from its centre and its two half axes. Use it for oval "
        "holes, handles and soft outlines."),
        "steps": [
            tr("Click the centre."),
            tr("Click the end of the long axis (its length and direction)."),
            tr("Click to set the width of the short axis."),
        ],
        "tips": [
            tr("An ellipse drawn level or upright is held that way."),
        ],
        "picture": "sketch_ellipse.png",
    },
    # ------------------------------------------------------------------ CREATE: slots
    "Fission180_SketchSlotCenter": {
        "summary": tr("Draw a slot from the centres of its two round ends, then its width."),
        "what": tr("Draws a straight slot: two straight sides joined by half circles. You click "
        "where the centres of the round ends go. Use it for a slot a pin or bolt slides in."),
        "steps": [
            tr("Click the centre of one end."),
            tr("Click the centre of the other end, or type the length, Tab, the angle, Enter."),
            tr("Click to set the width, or type it and press Enter."),
        ],
        "tips": [
            tr("The width is the diameter of the round ends."),
        ],
        "picture": "sketch_slot_cc.png",
    },
    "Fission180_SketchSlotOverall": {
        "summary": tr("Draw a slot from its overall length, end to end, then its width."),
        "what": tr("Draws a straight slot whose two clicks are its outer ends, so the length you "
        "give is the whole slot. Use it when the slot's total length is what matters."),
        "steps": [
            tr("Click one outer end of the slot."),
            tr("Click the other end, or type the length, Tab, the angle, Enter."),
            tr("Click to set the width, or type it and press Enter."),
        ],
        "tips": [
            tr("Center to Center Slot measures between the centres of the ends instead."),
        ],
        "picture": "sketch_slot_overall.png",
    },
    "Fission180_SketchSlotCenterPoint": {
        "summary": tr("Draw a slot around its middle: the middle, one end's centre, then the width."),
        "what": tr("Draws a straight slot centred on the first click; it grows the same both ways. "
        "Use it for a slot that must stay centred on a point or on the origin."),
        "steps": [
            tr("Click the middle of the slot."),
            tr("Click the centre of one end, or type the length, Tab, the angle, Enter."),
            tr("Click to set the width, or type it and press Enter."),
        ],
        "tips": [],
        "picture": "sketch_slot_cp.png",
    },
    "Fission180_SketchSlotArc3Point": {
        "summary": tr("Draw a curved slot through three points of its centre arc, then its width."),
        "what": tr("Draws a slot bent along an arc: the two centres of its ends and a point on the "
        "arc between them. Use it for a slot that lets a part turn, such as an adjusting slot."),
        "steps": [
            tr("Click the centre of one end."),
            tr("Click the centre of the other end."),
            tr("Click a point the slot's centre arc passes through."),
            tr("Click to set the width, or type it and press Enter."),
        ],
        "tips": [
            tr("Center Point Arc Slot starts from the arc's centre instead."),
        ],
        "picture": "sketch_slot_arc3.png",
    },
    "Sketcher_CreateArcSlot": {
        "summary": tr("Draw a curved slot around a centre: centre, start, end, then the width."),
        "what": tr("Draws a slot bent round a centre point, like a slot on a dial. Use it when you "
        "know the centre the slot turns about."),
        "steps": [
            tr("Click the centre the slot turns about."),
            tr("Click the start of the slot (this sets its radius)."),
            tr("Move round and click the end of the slot."),
            tr("Click to set the width."),
        ],
        "tips": [],
        "picture": "sketch_slot_arccp.png",
    },
    # ------------------------------------------------------------------ CREATE: splines, more
    "Fission180_SketchFitSpline": {
        "summary": tr("Draw a smooth curve that passes through every point you click."),
        "what": tr("Draws a free-form curve through the points you click. Use it for organic "
        "shapes, handles and outlines that are not lines or arcs. Drag a point later to "
        "reshape it."),
        "steps": [
            tr("Click the first point of the curve."),
            tr("Click more points: the curve passes through each one."),
            tr("Press Enter or the green check to make the curve; Esc drops it."),
        ],
        "tips": [
            tr("Control Point Spline pulls the curve towards its points instead."),
        ],
        "picture": "sketch_spline_fit.png",
    },
    "Sketcher_CreateBSpline": {
        "summary": tr("Draw a smooth curve pulled towards the points you click."),
        "what": tr("Draws a curve shaped by control points: the curve starts and ends on the end "
        "points and is pulled towards the ones between. Use it for very smooth, even curves."),
        "steps": [
            tr("Click the first control point."),
            tr("Click more control points."),
            tr("Press Enter or the green check to make the curve; Esc drops it."),
        ],
        "tips": [
            tr("The control frame shows while the sketch is open: drag a point to reshape."),
            tr("Fit Point Spline goes through its points instead."),
        ],
        "picture": "sketch_spline_ctrl.png",
    },
    "Fission180_SketchConic": {
        "summary": tr("Draw a conic curve: start, end, the apex it bends towards, then its fullness."),
        "what": tr("Draws a smooth curve between two points that bends towards an apex point. Its "
        "fullness (rho, between 0 and 1) goes from flat to sharp. Use it for soft, exact "
        "blends such as the shoulder of a bottle."),
        "steps": [
            tr("Click the start of the curve."),
            tr("Click its end."),
            tr("Click the apex, where the curve's end directions meet."),
            tr("Move to shape it and click, or type rho and press Enter."),
        ],
        "tips": [
            tr("rho 0.5 is a parabola; less is flatter, more is fuller."),
        ],
        "picture": "sketch_conic.png",
    },
    "Sketcher_CreatePoint": {
        "summary": tr("Place sketch points, to snap to, dimension from or centre a hole on."),
        "what": tr("Places single points in the sketch. Points do not make profiles; they mark "
        "places, such as the centres of holes for the Hole command."),
        "steps": [
            tr("Click where the point goes."),
            tr("Click again for more points; Esc stops."),
        ],
        "tips": [
            tr("Hole drills a hole at each sketch point you pick (From Sketch)."),
        ],
        "picture": "sketch_point.png",
    },
    "Fission180_SketchText": {
        "summary": tr("Write text in the sketch, in a frame or along a curve, to extrude or emboss."),
        "what": tr("Adds text with a font, height and angle. Letters are closed shapes, so after "
        "Finish Sketch you can Extrude or Emboss them into the part. Use it for labels, "
        "logos and numbers."),
        "steps": [
            tr("Click two corners of the text's frame (or pick a curve for Text On Path)."),
            tr("Type the text in the TEXT panel."),
            tr("Pick the Font, Height and Typeface (bold, italic)."),
            tr("Click OK, then Finish Sketch and Extrude or Emboss."),
        ],
        "tips": [
            tr("Double-click the text later to change it."),
            tr("SOLID > CREATE > Text starts a sketch on a face with this dialog."),
        ],
        "picture": "sketch_text.png",
    },
    # ------------------------------------------------------------------ CREATE: copies
    "Fission180_SketchMirror": {
        "summary": tr("Mirror sketch curves about a line; the copies stay symmetric."),
        "what": tr("Makes a mirror copy of curves on the other side of a line. The copy stays "
        "symmetric when you change the original. Use it to draw half a shape and mirror the "
        "rest."),
        "steps": [
            tr("Pick the curves to mirror (click them or drag a box)."),
            tr("Click Select next to Mirror Line, then click the line to mirror about."),
            "Click OK.",
        ],
        "tips": [
            tr("A construction line or a sketch axis makes a good mirror line."),
        ],
        "picture": "sketch_mirror.png",
    },
    "Fission180_SketchCircularPattern": {
        "summary": tr("Copy sketch curves around a centre point."),
        "what": tr("Repeats curves around a centre, evenly over a full turn or an angle. Use it "
        "for bolt circles, spokes and teeth."),
        "steps": [
            tr("Pick the curves to repeat (click them or drag a box)."),
            tr("Click Select next to Center Point, then click the centre."),
            tr("Set the Quantity and Full, Angle or Symmetric (with Total Angle)."),
            tr("Drag the disc to turn it if you like, then OK."),
        ],
        "tips": [
            tr("Suppression: click a copy to leave it out."),
        ],
        "picture": "sketch_pattern_circ.png",
    },
    "Fission180_SketchRectangularPattern": {
        "summary": tr("Copy sketch curves in rows and columns."),
        "what": tr("Repeats curves along one or two directions with a set count and spacing. Use "
        "it for a grid of holes or a row of slots."),
        "steps": [
            tr("Pick the curves to repeat (click them or drag a box)."),
            tr("Set Quantity and Distance for each direction (the sketch's X and Y at first)."),
            tr("Drag the arrows to space them, or click a line for another direction."),
            tr("Click OK or press Enter."),
        ],
        "tips": [
            tr("Suppression: click a copy to leave it out."),
        ],
        "picture": "sketch_pattern_rect.png",
    },
    # ------------------------------------------------------------------ CREATE: project / include
    "Fission180_SketchProject": {
        "summary": tr("Bring edges or faces of the part into the sketch as linked curves."),
        "what": tr("Projects edges, or the outline of faces, onto the sketch as purple curves that "
        "follow the part when it changes. Use them to snap to, dimension from or build "
        "profiles on the part's outline."),
        "steps": [
            tr("Click Project (or press P) in an open sketch."),
            tr("Click edges or faces of the part."),
            tr("Click Done, or press Esc, when finished."),
        ],
        "tips": [
            tr("Edges of other bodies and components can be projected too."),
            tr("Delete removes only the projected curves you selected; right-click one and choose "
            "Break Link to keep it where it is as the sketch's own curve."),
        ],
        "picture": "sketch_project.png",
    },
    "Fission180_SketchIntersect": {
        "summary": tr("Bring in the curves where the sketch plane cuts through the part."),
        "what": tr("Adds the lines where the sketch's plane slices faces of the part. Use it on a "
        "sketch through the middle of a part, to draw against its cross-section."),
        "steps": [
            tr("In an open sketch, choose Project / Include > Intersect."),
            tr("Click faces or edges of the part that the sketch plane passes through."),
            tr("Click Done, or press Esc, when finished."),
        ],
        "tips": [],
        "picture": "sketch_intersect.png",
    },
    "Fission180_SketchInclude3D": {
        "summary": tr("Bring part edges, corners or faces into the sketch where they are in space."),
        "what": tr("Brings edges, corners or faces (their edges) of the part, and construction "
        "points and axes, into the sketch as reference curves that stay where they are in space "
        "and follow the part: they make no profiles. With 3D Sketch on, 3D lines and splines "
        "snap to their ends, middles and centres, so a line can join a point on one face to a "
        "point on another."),
        "steps": [
            tr("In an open sketch, choose Project / Include > Include 3D Geometry."),
            tr("Click edges, corners or faces of the part, or construction points and axes."),
            tr("Click Done, or press Esc, when finished."),
        ],
        "tips": [
            tr("Use Project instead to flatten the curves onto the sketch plane, where they make "
            "profiles."),
            tr("Curves off the sketch plane are listed under the sketch as Included Curves."),
            tr("Click one included curve and press Delete to remove only that one; right-click it "
            "and choose Break Link to keep it where it is without following the part."),
        ],
        "picture": "sketch_include3d.png",
    },
    "Fission180_SketchProjectToSurface": {
        "summary": tr("Wrap sketch curves or edges onto faces of the part as 3D curves."),
        "what": tr("Projects curves onto curved or flat faces, either to the closest point or along "
        "a direction. The result is a set of 3D curves that belongs to the sketch and follows "
        "the faces. Use it for paths on a curved part."),
        "steps": [
            tr("Click the faces to project onto, then Next (or Enter)."),
            tr("Click sketch curves or body edges to project."),
            tr("Pick the Projection Type, then OK (or Enter)."),
        ],
        "tips": [
            tr("Along Vector goes square to the sketch; press Direction and click an edge, an axis, a "
            "sketch line, a flat face or a plane to go another way."),
            tr("The curves are drawn as soon as both are picked, before OK."),
        ],
        "picture": "sketch_project_surface.png",
    },
    "Fission180_SketchSpunProfile": {
        "summary": tr("Draw the outline a body sweeps when it is spun about an axis."),
        "what": tr("Works out how far the body reaches from the axis at every height and brings that "
        "outline into the sketch as purple curves with a closed profile. Use it for turning, or to "
        "cut the room a turning part needs out of the part around it."),
        "steps": [
            tr("In a sketch that holds the axis, click the bodies, then Next (or Enter)."),
            tr("Click the axis: one of the sketch's two axes, a straight edge or a round face."),
            tr("Tick Flip for the other side of the axis; OK (or Enter)."),
        ],
        "tips": [
            tr("Tolerance is how far the outline may lie from the body where it is no line or arc."),
            tr("The outline follows when the body changes."),
        ],
        "picture": "sketch_spun_profile.png",
    },
    "Fission180_SketchIsoparametricCurve": {
        "summary": tr("Draw a face's U or V curve through the place you click."),
        "what": tr("Adds a curve that runs along a face's own grid lines (U or V) through the point "
        "you click, or several spread evenly. Use it to split or guide work on a curved face."),
        "steps": [
            tr("In an open sketch, click a face of the part."),
            tr("Pick Direction U or V in the panel."),
            tr("Choose Single (with its Distance) or Distributed (with a Count)."),
            tr("Click OK or press Enter."),
        ],
        "tips": [
            tr("A click on another face moves the curves there."),
        ],
        "picture": "sketch_isocurve.png",
    },
    "Fission180_SketchIntersectionCurve": {
        "summary": tr("Make the 3D curve where two sketch curves, or a sketch curve and a face, meet."),
        "what": tr("Stretches a sketch curve straight out of its sketch and keeps the curve where it meets "
        "a curve of another sketch, stretched the same way, or a face. A side view and a top view "
        "of a bent wire give the wire: a path for Sweep or Pipe."),
        "steps": [
            tr("Draw the two views in two sketches on planes at an angle, then open a third sketch."),
            tr("Click the curves of the first sketch, then Next (or Enter)."),
            tr("Click the curves of the other sketch, faces or a plane."),
            tr("Click OK or press Enter."),
        ],
        "tips": [
            tr("The curve follows both sketches when they change."),
            tr("Double-click Intersection Curves in the browser to change what was picked."),
        ],
        "picture": "sketch_intersection_curve.png",
    },
    "Fission180_SketchDimension": {
        "summary": tr("Set a size: click a line, circle or two things, place it, type the value."),
        "what": tr("Adds a dimension that drives the sketch: the curves move to match the value. A "
        "line gives its length, a circle its diameter, an arc its radius, two lines their "
        "distance or angle. Dimensions keep your design to size."),
        "steps": [
            tr("Click a line, circle or arc, or two points or lines."),
            tr("Click where the dimension goes."),
            tr("Type the value and press Enter."),
        ],
        "tips": [
            tr("Type a name such as Width = 12 to make a parameter."),
            tr("Right-click before placing: Aligned, Horizontal or Vertical."),
            tr("A size already set gives a driven dimension (in brackets)."),
        ],
        "picture": "sketch_dimension.png",
    },
    # ------------------------------------------------------------------ MODIFY
    "Fission180_SketchFillet": {
        "summary": tr("Round sketch corners with arcs of a radius you set."),
        "what": tr("Replaces sharp corners between curves with tangent arcs. The radius is a "
        "dimension you can change later. Use it before Extrude so the part has rounded "
        "corners from the start."),
        "steps": [
            tr("Click the corners to round (or two curves); click again to drop one."),
            tr("Drag the arrow or type the Radius."),
            tr("Click OK or press Enter."),
        ],
        "tips": [
            tr("A radius too big to fit stops at the largest that fits."),
        ],
        "picture": "sketch_fillet.png",
    },
    "Fission180_SketchChamfer": {
        "summary": tr("Cut a sketch corner off with a straight line."),
        "what": tr("Replaces a corner with a short straight line. Equal distance, Distance and "
        "angle, or Two distances set its size. Use it for bevelled outlines."),
        "steps": [
            tr("Pick the Chamfer Type in the panel."),
            tr("Click the corner, or its two lines."),
            tr("Drag the arrows or type the values."),
            "Click OK.",
        ],
        "tips": [
            tr("A line and an arc can be chamfered too."),
        ],
        "picture": "sketch_chamfer.png",
    },
    "Fission180_SketchOffset": {
        "summary": tr("Draw a copy of curves at a set distance, inside or outside."),
        "what": tr("Makes a parallel copy of a chain of curves a set distance away, keeping sharp "
        "corners sharp. Use it for walls, gaskets and rims. The distance stays a dimension "
        "(for lines, arcs and circles)."),
        "steps": [
            tr("Click the curves to offset (Chain Selection takes the joined ones)."),
            tr("Drag, or type the distance: less than 0 is the other side (inside a closed shape)."),
            tr("Pick One Side or Symmetric; Flip to change the side."),
            "Click OK.",
        ],
        "tips": [
            tr("The offset of a spline or an ellipse stays as made: change the original, then "
            "offset it again."),
        ],
        "picture": "sketch_offset.png",
    },
    "Fission180_SketchTrim": {
        "summary": tr("Remove the piece of a curve between the curves that cross it."),
        "what": tr("Deletes the part of a curve between its nearest crossings, so overlapping "
        "shapes become one clean outline. A curve that crosses nothing is deleted."),
        "steps": [
            tr("Move over a curve: the piece that would go lights up."),
            tr("Click it to remove it."),
            tr("Or press and drag across several pieces to trim them all."),
        ],
        "tips": [
            tr("Extend does the opposite: it lengthens a curve to the next one."),
        ],
        "picture": "sketch_trim.png",
    },
    "Fission180_SketchExtend": {
        "summary": tr("Lengthen a line or arc to the next curve it would meet."),
        "what": tr("Stretches the end of a line or arc until it meets the next curve, and keeps it "
        "on that curve. Use it to close small gaps so a shape becomes a profile."),
        "steps": [
            tr("Move near the end of the line or arc to extend: a preview shows."),
            tr("Click to extend it."),
        ],
        "tips": [
            tr("With no curve in its way, it says so and changes nothing."),
        ],
        "picture": "sketch_extend.png",
    },
    "Fission180_SketchBreak": {
        "summary": tr("Cut a curve into pieces where other curves cross it."),
        "what": tr("Splits a curve at the crossings nearest the click, into two or three pieces "
        "that stay joined. Use it when you need to change or delete one piece only."),
        "steps": [
            tr("Click the curve near the piece you want separate."),
            tr("It is broken at the crossings on each side of the click."),
        ],
        "tips": [
            tr("A circle becomes two arcs."),
        ],
        "picture": "sketch_break.png",
    },
    "Fission180_SketchFitSection": {
        "summary": tr("Draw real curves on the section of a scan."),
        "what": tr("A mesh section is a jagged line of many short steps. This puts true lines, "
        "arcs, circles, ellipses or splines on it, joined end to end, that you can dimension "
        "and extrude. Use it to rebuild a scanned part as a real one."),
        "steps": [
            tr("Make the section first: MESH > CREATE > Create Mesh Section Sketch."),
            tr("Edit that sketch and start this command."),
            tr("Choose the Fit Curve Type: Lines and Arcs suits most made parts."),
            tr("Click a section line (Line, Arc and Open Spline: click its start and its end)."),
            tr("Raise Fit Tolerance for fewer, smoother curves; Max Deviation says how close."),
            tr("Click OK, finish the sketch and extrude it."),
        ],
        "tips": [
            tr("The section line turns into a construction line, so only the new curves extrude."),
        ],
        "picture": "sketch_fit_mesh_section.png",
    },
    "Fission180_SketchScale": {
        "summary": tr("Make sketch curves bigger or smaller about a point."),
        "what": tr("Scales curves by a factor around a base point: 2 doubles them, 0.5 halves "
        "them. Use it to resize a drawn shape without changing each dimension."),
        "steps": [
            tr("Pick the curves (click them or drag a box)."),
            tr("Pick the base point."),
            tr("Drag the arrow or type the Scale Factor (2, 0.5 or 50%)."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "sketch_scale.png",
    },
    "Fission180_SketchMove": {
        "summary": tr("Move, turn or copy sketch curves."),
        "what": tr("Moves curves and points in the sketch with arrows and a turn handle, or by "
        "typed distances and an angle. Tick Create Copy to keep the originals. Use it to "
        "place a shape you drew in the wrong spot."),
        "steps": [
            tr("Pick the curves (click them or drag a box)."),
            tr("Drag the arrows or the turn handle, or type X / Y Distance and Angle."),
            tr("Tick Create Copy to move copies instead."),
            tr("Click OK or press Enter."),
        ],
        "tips": [
            tr("Move Type Point to Point: click a point to move from, then one to move to."),
        ],
        "picture": "sketch_move.png",
    },
    # ------------------------------------------------------------------ CONSTRAINTS
    "Fission180_SketchCoincident": {
        "summary": tr("Make two points meet, or put a point on a curve."),
        "what": tr("Ties points together so they stay joined, or keeps a point on a line or "
        "circle. Use it to close gaps so a shape becomes a profile."),
        "steps": [
            tr("Click the first point."),
            tr("Click the second point, or a curve."),
        ],
        "tips": [
            tr("Select both first: the constraint is added at once."),
        ],
        "picture": "sketch_coincident.png",
    },
    "Fission180_SketchCollinear": {
        "summary": tr("Put two lines on one straight line."),
        "what": tr("Makes two lines line up on the same straight line, even with a gap between "
        "them. Use it for the two sides of a cut-out that must stay in line."),
        "steps": [
            tr("Click the first line."),
            tr("Click the second line."),
        ],
        "tips": [],
        "picture": "sketch_collinear.png",
    },
    "Fission180_SketchConcentric": {
        "summary": tr("Give circles, arcs or ellipses the same centre."),
        "what": tr("Moves two round curves so they share one centre. Use it for a ring, a "
        "counterbore or a boss around a hole."),
        "steps": [
            tr("Click the first circle, arc or ellipse."),
            tr("Click the second one."),
        ],
        "tips": [],
        "picture": "sketch_concentric.png",
    },
    "Fission180_SketchMidpoint": {
        "summary": tr("Put a point at the middle of a line or arc."),
        "what": tr("Keeps a point at the exact middle of a line or arc. Use it to centre a shape "
        "on an edge."),
        "steps": [
            tr("Click the point."),
            tr("Click the line or arc."),
        ],
        "tips": [],
        "picture": "sketch_midpoint.png",
    },
    "Fission180_SketchFix": {
        "summary": tr("Lock curves or points where they are; click a fixed one to free it."),
        "what": tr("Fixes curves or points in place, so nothing moves them. Fixed curves turn "
        "green. Use it sparingly: dimensions are usually the better way to hold a shape."),
        "steps": [
            tr("Click the curves or points to fix (or select them first)."),
            tr("Click a fixed one again to free it."),
        ],
        "tips": [],
        "picture": "sketch_fix.png",
    },
    "Fission180_SketchParallel": {
        "summary": tr("Make lines parallel to each other."),
        "what": tr("Keeps two or more lines pointing the same way. Use it for the sides of a "
        "slot or a strip that must stay parallel."),
        "steps": [
            tr("Click the first line."),
            tr("Click the second line."),
        ],
        "tips": [
            tr("Select several lines first: all become parallel."),
        ],
        "picture": "sketch_parallel.png",
    },
    "Fission180_SketchPerpendicular": {
        "summary": tr("Make two lines meet at a right angle."),
        "what": tr("Keeps two lines, or a line and a curve, at 90 degrees. Use it for square "
        "corners on a shape drawn at an angle."),
        "steps": [
            tr("Click the first line."),
            tr("Click the second line or curve."),
        ],
        "tips": [],
        "picture": "sketch_perpendicular.png",
    },
    "Fission180_SketchHorizontalVertical": {
        "summary": tr("Make a line, or two points, level or upright: whichever is nearest."),
        "what": tr("Makes a line horizontal or vertical, whichever it is closer to. Two points "
        "line up level or one above the other."),
        "steps": [
            tr("Click a line."),
            tr("Or click one point, then the other."),
        ],
        "tips": [],
        "picture": "sketch_horizontal.png",
    },
    "Fission180_SketchTangent": {
        "summary": tr("Make two curves touch smoothly, without a corner."),
        "what": tr("Makes a line and an arc, or two arcs or circles, touch at one point and run "
        "the same way there. Use it for smooth joins such as the round end of a slot."),
        "steps": [
            tr("Click the first curve."),
            tr("Click the second curve."),
        ],
        "tips": [],
        "picture": "sketch_tangent.png",
    },
    "Fission180_SketchCurvature": {
        "summary": tr("Join a spline to a curve with an extra-smooth (curvature) join."),
        "what": tr("Joins a spline to the curve at its end without a visible kink, smoother than "
        "Tangent. Use it for show surfaces. With a line the join is truly curvature-smooth; "
        "with an arc or spline it is tangent, and a note says so."),
        "steps": [
            tr("Click the spline."),
            tr("Click the curve joined to its end."),
        ],
        "tips": [],
        "picture": "sketch_curvature.png",
    },
    "Fission180_SketchEqual": {
        "summary": tr("Make lines the same length, or circles and arcs the same size."),
        "what": tr("Gives lines equal lengths, or circles and arcs equal radii. One dimension then "
        "sizes them all. Use it for rows of holes or the sides of a square."),
        "steps": [
            tr("Click the first line or circle."),
            tr("Click the second one."),
        ],
        "tips": [
            tr("Dimension one of them: the others follow."),
        ],
        "picture": "sketch_equal.png",
    },
    "Fission180_SketchSymmetry": {
        "summary": tr("Make two points, lines, circles or arcs mirror each other about a line."),
        "what": tr("Keeps two things the same distance from a line, on either side of it. Use it "
        "for shapes that must stay centred on an axis."),
        "steps": [
            tr("Click the first point, line, circle or arc."),
            tr("Click the second one."),
            tr("Click the line to mirror about."),
        ],
        "tips": [],
        "picture": "sketch_symmetry.png",
    },
    "Fission180_SketchAutoConstrain": {
        "summary": tr("Find the constraints and dimensions a sketch still misses, and add them in one go."),
        "what": tr("Looks at what you drew (corners, level lines, smooth joints, rows of holes) and offers "
        "one or more results that pin the sketch down. Each says how many constraints and "
        "dimensions it adds; the lit one is drawn, and nothing changes until OK."),
        "steps": [
            tr("Draw the shape, then click AutoConstrain in the CONSTRAINTS menu."),
            tr("Click a result to see its sizes on the sketch."),
            tr("Click a point of the sketch to measure from it (the datum), or keep the origin."),
            tr("Click OK or press Enter; then change any size you like."),
        ],
        "tips": [
            tr("Lines not quite level? Tick Modify Geometry and set how far they may move."),
            tr("A spline's middle stays free: tick Fix splines and ellipses in place to hold it."),
        ],
        "picture": "sketch_autoconstrain.png",
    },
    # ------------------------------------------------------------------ FINISH SKETCH
    "Fission180_FinishAutoConstrain": {
        "summary": tr("Give the sketch what it still misses, then close it."),
        "what": tr("Runs AutoConstrain, and closes the sketch with its OK. Use it when a drawing is ready "
        "and you want its sizes to stay put before you extrude it."),
        "steps": [
            tr("Click the result you want."),
            tr("Click OK or press Enter: it is added and the sketch closes."),
        ],
        "tips": [
            tr("When nothing is missing it is the same as Finish Sketch."),
        ],
        "picture": "sketch_autoconstrain.png",
    },
    "Fission180_FinishSketch": {
        "summary": tr("Close the sketch and go back to the 3D model."),
        "what": tr("Ends the sketch, also with a tool still running, and turns the view back. "
        "The sketch's closed shapes are then profiles for Extrude, Revolve and the other "
        "commands."),
        "steps": [
            tr("Click Finish Sketch (ribbon or SKETCH PALETTE), or right-click > Finish Sketch."),
            tr("Pick a profile and press E to extrude it."),
        ],
        "tips": [
            tr("Double-click the sketch in the timeline to edit it again."),
            tr("E right away finishes the sketch and starts Extrude."),
        ],
        "picture": "sketch_finish.png",
    },
    "Sketcher_ToggleConstruction": {
        "summary": tr("Turn curves into construction lines (dashed helpers), or back."),
        "what": tr("Construction curves are dashed helpers: you can snap to and dimension them, "
        "but they never make profiles. With nothing selected, new curves are drawn as "
        "construction until you press it again."),
        "steps": [
            tr("Select the curves to change."),
            tr("Press X or click Toggle Construction."),
        ],
        "tips": [
            tr("The palette's Linetype turns orange while new curves are construction."),
        ],
        "picture": "sketch_construction.png",
    },
}
