# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the DRAWING tab (wave 8, builder tips-sketch-drawing).

One entry per command id of the DRAWING tab (it shows while a drawing is the active tab). The
format is the one of docs/fission180/dev/briefs/tips.md: summary, what, steps, tips, picture
(a PNG in fission180/icons/tips/, made by tools/fission180/tip_pictures_drawing.py).

The texts describe what Fission 180 does (drawing_*.py on FreeCAD's TechDraw, read and tried),
in plain words for a beginner. Pure data: no FreeCAD, no Qt."""

from ..i18n import tr

TIPS = {
    # ------------------------------------------------------------------ CREATE
    "Fission180_DrawingBaseView": {
        "summary": tr("Place the first view of the design on the sheet."),
        "what": tr("Adds a flat view of the design, seen from the front, top, side or another way. "
        "The other views are made from it. The view follows the design when it changes."),
        "steps": [
            tr("Pick the Orientation, Style and Scale in the dialog."),
            tr("Move the view over the sheet and click to place it."),
            "Click OK.",
        ],
        "tips": [
            tr("Scale takes a list choice or a typed one, such as 1:2.5."),
            tr("Double-click the view later to change it."),
        ],
        "picture": "drawing_base_view.png",
    },
    "Fission180_DrawingProjectedView": {
        "summary": tr("Make top, side and isometric views from a view already on the sheet."),
        "what": tr("Makes views that line up with a parent view, seen from another side. Moving "
        "round the parent shows which view a click makes; beyond its corners you get "
        "isometric views."),
        "steps": [
            tr("Click the parent view (the base view)."),
            tr("Move above, below or beside it and click to place each view."),
            tr("Press Enter or Esc when done."),
        ],
        "tips": [
            tr("A projected view takes its parent's scale and style."),
        ],
        "picture": "drawing_projected_view.png",
    },
    "Fission180_DrawingAuxiliaryView": {
        "summary": tr("Show a slanted face at its true size, in a view square to it."),
        "what": tr("A face that slants away in the other views looks shorter than it is. The "
        "auxiliary view looks straight at it, square to one of its edges, so it shows the "
        "face's real shape and can be dimensioned."),
        "steps": [
            tr("Click the slanted edge on a view (the face seen edge-on)."),
            tr("Move away from the edge to the side to look from and click to place the view."),
            "Click OK.",
        ],
        "tips": [
            tr("The view stays lined up with its parent and takes its scale and style."),
            tr("Double-click it to change its Style or Scale."),
        ],
        "picture": "drawing_auxiliary_view.png",
    },
    "Fission180_DrawingSectionView": {
        "summary": tr("Cut a view along a line and show the cut faces, hatched."),
        "what": tr("Shows the inside of the part as if it were sawn along a line you draw on a "
        "view. The cut faces are hatched and the cut line gets arrows and letters (A-A). Use it "
        "for holes, pockets and walls hidden inside."),
        "steps": [
            tr("Click the view to cut."),
            tr("Click the points of the cut line, then Enter (or click the last point again)."),
            tr("Move to the side to look from and click to place the section."),
            tr("Set Label, Scale, Section Depth or Hatch in the dialog; OK."),
        ],
        "tips": [
            tr("More than two points bend the cut line (offset or aligned section)."),
        ],
        "picture": "drawing_section_view.png",
    },
    "Fission180_DrawingDetailView": {
        "summary": tr("Show a small area of a view larger, in a view of its own."),
        "what": tr("Draws a circle on a view and shows what is inside it again, at twice the "
        "scale or more. Use it for small grooves, threads and corners too small to "
        "dimension in the main view."),
        "steps": [
            tr("Click the view."),
            tr("Click the centre of the circle, then click to set its size."),
            tr("Move and click to place the detail view."),
            tr("Change Label or Scale in the dialog; OK."),
        ],
        "tips": [
            tr("The centre snaps to the centre of a hole or a rounded corner."),
        ],
        "picture": "drawing_detail_view.png",
    },
    "Fission180_DrawingBreakView": {
        "summary": tr("Leave out the middle of a long view so it fits on the sheet."),
        "what": tr("Shortens a long, even part (a shaft, a rail) by taking out a stretch in the "
        "middle and drawing break lines. The broken view stands in for the original, which "
        "is kept hidden."),
        "steps": [
            tr("Click the long view."),
            tr("Click the two ends of the stretch to leave out."),
            tr("Set the Gap in the dialog; OK."),
        ],
        "tips": [
            tr("Select the broken view and press Del to get the whole view back."),
        ],
        "picture": "drawing_break_view.png",
    },
    "Fission180_DrawingSketch": {
        "summary": tr("Draw lines, rectangles, circles and texts of your own."),
        "what": tr("Adds what the design does not show: a frame round a detail, a mark, a word on "
        "a view. A sketch on a view moves, grows and turns with it; one on the sheet stays "
        "where it is. It does not change the design."),
        "steps": [
            tr("Click the view to draw on, or an empty place of the sheet."),
            tr("Choose Line, Rectangle, Circle or Text and click the points."),
            tr("Move and Delete change what is drawn. Click OK."),
        ],
        "tips": [
            tr("Clicks near an end, a corner or a centre go exactly there; a nearly level line "
            "becomes level."),
            tr("Double-click a line of the sketch to go on with it."),
        ],
        "picture": "drawing_sketch.png",
    },
    "Fission180_DrawingBreakoutView": {
        "summary": tr("Take material away inside a boundary on a view, to show what lies inside."),
        "what": tr("Cuts a pocket into a view, inside a boundary you draw, down to a depth you set. "
        "Use it to show one hidden detail, such as a hole or pin, without a whole section "
        "view."),
        "steps": [
            tr("Click a base or projected view."),
            tr("Click the corners of a boundary round the area, then the first corner (or Enter)."),
            tr("Type the Depth, or press Default."),
            "Click OK.",
        ],
        "tips": [
            tr("Double-click inside the boundary later to change the depth or remove it."),
        ],
        "picture": "drawing_breakout_view.png",
    },
    "Fission180_DrawingExplodedView": {
        "summary": tr("Place a view of the design taken apart, from an animation storyboard."),
        "what": tr("Adds a view that shows each component where an Animation storyboard moves it "
        "to, with its trail lines. Use it for assembly instructions with a parts list and "
        "balloons."),
        "steps": [
            tr("Make a storyboard first in the ANIMATION workspace."),
            tr("Click Exploded View: Base View opens with the storyboard under Representation."),
            tr("Move the view over the sheet and click to place it; OK."),
        ],
        "tips": [
            tr("Projected views of it are exploded too."),
        ],
        "picture": "drawing_exploded_view.png",
    },
    # ------------------------------------------------------------------ MODIFY
    "Fission180_DrawingEditView": {
        "summary": tr("Change a view's settings: orientation, style, scale, label."),
        "what": tr("Opens the dialog of the selected view again: a base view's orientation, style "
        "and scale (its projected views turn with it), a section's depth, a broken view's gap. "
        "Cancel puts everything back."),
        "steps": [
            tr("Select a view on the sheet."),
            tr("Click Edit View (or just double-click the view)."),
            tr("Change the settings and click OK."),
        ],
        "tips": [
            tr("Drag a view's frame to move it."),
        ],
        "picture": "drawing_edit_view.png",
    },
    "Fission180_DrawingTitleBlockLayout": {
        "summary": tr("Lay out the title block your way and keep it as a template."),
        "what": tr("Lists the title block's fields with where each one sits and how big it is: "
        "change them, add your own (such as a project number) or delete some, and the "
        "sheet follows. Save as Template keeps the layout for new drawings."),
        "steps": [
            tr("Change a field's place or size, or click Add Field."),
            tr("Type a name and click Save as Template to use it again."),
            tr("Click OK. New drawings offer it in Create Drawing's Template list."),
        ],
        "tips": [
            tr("Fission 180's puts the original title block back."),
            tr("Double-click the title block to type what its fields say."),
        ],
        "picture": "drawing_title_block_layout.png",
    },
    "Fission180_DrawingDocumentSettings": {
        "summary": tr("Set the text height, decimals and units of the whole drawing."),
        "what": tr("What every sheet of the drawing shares: how high its text is, how many decimals "
        "its dimensions have, whether zeros and units show, a second unit in brackets, the line "
        "width and the projection. A dimension with settings of its own keeps them."),
        "steps": [
            tr("Click Document Settings (or right-click a sheet's tab)."),
            tr("Change a setting: the sheet shows it at once."),
            tr("Click OK. Tick the last box to start new drawings the same way."),
        ],
        "tips": [
            tr("Alternate units write millimetres and inches together: 25.4 [1]."),
            tr("Heights and widths are measured on the paper, whatever the scale of a view."),
        ],
        "picture": "drawing_title_block.png",
    },
    "Fission180_DrawingTitleBlock": {
        "summary": tr("Fill in the title block: title, part number, drawn by, and more."),
        "what": tr("The title block fills itself from the design (name, material, scale, date). "
        "This opens its fields to type in; a field you type keeps your text, the others keep "
        "following the design."),
        "steps": [
            tr("Click Title Block (or double-click the title block)."),
            tr("Type in the fields: the sheet shows them as you type."),
            "Click OK.",
        ],
        "tips": [
            tr("Fields you type show on every sheet of the drawing."),
            tr("Logo > Choose... puts a picture of your own in the title block."),
        ],
        "picture": "drawing_title_block.png",
    },
    "Fission180_DrawingMove": {
        "summary": tr("Move views, tables, notes or balloons by two clicks or typed distances."),
        "what": tr("Moves things on the sheet exactly. A view takes its dimensions, marks and "
        "balloons along, and a projected view stays lined up with its parent."),
        "steps": [
            tr("Click the views, tables, text or balloons to move, then Enter."),
            tr("Click the point to move from."),
            tr("Click where it goes, or type the X and Y Distance."),
            "Click OK.",
        ],
        "tips": [
            tr("A view can also be dragged by its frame."),
        ],
        "picture": "drawing_move.png",
    },
    "Fission180_DrawingRotate": {
        "summary": tr("Turn views on the sheet by an angle."),
        "what": tr("Turns the picked views about their middle, counter-clockwise by the angle you "
        "type. Use it to show a part along the sheet."),
        "steps": [
            tr("Click the views to turn."),
            tr("Type the Angle."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "drawing_rotate.png",
    },
    "Fission180_DrawingDelete": {
        "summary": tr("Delete what is selected on the sheet; a view takes its dimensions along."),
        "what": tr("Removes views, dimensions, notes, balloons or the parts list. A view takes its "
        "dimensions, balloons and the views made from it along, in one undo step."),
        "steps": [
            tr("Select the things to delete on the sheet."),
            tr("Press Del, or click Delete."),
        ],
        "tips": [
            tr("Ctrl+Z brings them back."),
        ],
        "picture": "drawing_delete.png",
    },
    # ------------------------------------------------------------------ GEOMETRY
    "Fission180_DrawingCenterline": {
        "summary": tr("Draw a centre line midway between two parallel edges."),
        "what": tr("Adds a dash-dot line halfway between two parallel edges, such as the sides of "
        "a hole or shaft seen from the side. It follows the edges when the design changes."),
        "steps": [
            tr("Click the first edge."),
            tr("Click the parallel edge: the centre line appears."),
        ],
        "tips": [],
        "picture": "drawing_centerline.png",
    },
    "Fission180_DrawingCenterMark": {
        "summary": tr("Mark the centre of circles and arcs with crossed dash-dot lines."),
        "what": tr("Draws a cross through the centre of each circle or arc you click, a little "
        "past its edge. Centre marks follow their hole and go when the hole goes."),
        "steps": [
            tr("Click circles or arcs on a view."),
            tr("Press Enter or Esc when done."),
        ],
        "tips": [
            tr("View dialogs can add centre marks to all holes at once."),
        ],
        "picture": "drawing_center_mark.png",
    },
    "Fission180_DrawingCenterMarkPattern": {
        "summary": tr("Centre marks on the holes of a pattern and the line or circle through them."),
        "what": tr("Marks every hole of a pattern and draws the line through their centres (holes "
        "in a row) or the bolt circle (holes on a circle). Use it for hole patterns."),
        "steps": [
            tr("Click the holes of one pattern in one view (again to let one go)."),
            tr("Press Enter."),
        ],
        "tips": [
            tr("Holes neither in a line nor on a circle are refused."),
        ],
        "picture": "drawing_center_mark_pattern.png",
    },
    "Fission180_DrawingEdgeExtension": {
        "summary": tr("Extend two edges to where they meet: the sharp corner of a round."),
        "what": tr("Draws thin lines from two edges to the point where they would meet, such as "
        "the sharp corner behind a rounded or chamfered one. Dimension to that point."),
        "steps": [
            tr("Click the first straight edge."),
            tr("Click the second edge: the lines meet at the corner."),
        ],
        "tips": [],
        "picture": "drawing_edge_extension.png",
    },
    # ------------------------------------------------------------------ DIMENSIONS
    "Fission180_DrawingDimension": {
        "summary": tr("Add a dimension; its kind follows what you pick."),
        "what": tr("An edge gives its length, a circle its diameter, an arc its radius, two "
        "parallel edges their distance and two edges at an angle the angle. The value follows "
        "the design when it changes."),
        "steps": [
            tr("Click an edge, a circle, or two edges or points of one view."),
            tr("Move the dimension where it reads well and click to place it."),
            tr("Pick the next thing, or press Esc to stop."),
        ],
        "tips": [
            tr("Double-click a dimension to add a tolerance or text."),
            tr("Isometric views cannot be dimensioned: use a flat view."),
        ],
        "picture": "drawing_dimension.png",
    },
    "Fission180_DrawingLinearDimension": {
        "summary": tr("Add a horizontal or vertical distance."),
        "what": tr("Measures straight across or straight up, even on a slanted edge. Use it when "
        "Dimension would choose the slanted (aligned) length."),
        "steps": [
            tr("Click an edge, or two points of one view."),
            tr("Move up or down for the across size, sideways for the upright size."),
            tr("Click to place it."),
        ],
        "tips": [],
        "picture": "drawing_linear_dimension.png",
    },
    "Fission180_DrawingAlignedDimension": {
        "summary": tr("Add a distance measured along a slanted edge or between two points."),
        "what": tr("Measures the true length along a slanted edge, or the straight distance "
        "between two points, with the dimension line parallel to it."),
        "steps": [
            tr("Click a slanted edge, or two points of one view."),
            tr("Click to place the dimension."),
        ],
        "tips": [],
        "picture": "drawing_aligned_dimension.png",
    },
    "Fission180_DrawingAngularDimension": {
        "summary": tr("Add the angle between two edges."),
        "what": tr("Measures the angle between two straight edges that are not parallel, such as "
        "a chamfer or a tapered side."),
        "steps": [
            tr("Click the first edge."),
            tr("Click the second edge."),
            tr("Click to place the angle."),
        ],
        "tips": [],
        "picture": "drawing_angular_dimension.png",
    },
    "Fission180_DrawingRadiusDimension": {
        "summary": tr("Add the radius of an arc or circle (R)."),
        "what": tr("Measures the radius of a rounded corner or an arc, written with an R. Use it "
        "for fillets and rounded ends."),
        "steps": [
            tr("Click an arc or circle."),
            tr("Click to place the dimension."),
        ],
        "tips": [],
        "picture": "drawing_radius_dimension.png",
    },
    "Fission180_DrawingDiameterDimension": {
        "summary": tr("Add the diameter of a circle or arc, with the diameter sign."),
        "what": tr("Measures across a hole, a shaft or a round boss, written with the diameter "
        "sign. Use it for holes and round parts."),
        "steps": [
            tr("Click a circle or arc."),
            tr("Click to place the dimension."),
        ],
        "tips": [],
        "picture": "drawing_diameter_dimension.png",
    },
    "Fission180_DrawingArcLengthDimension": {
        "summary": tr("Add the length measured along an arc."),
        "what": tr("Measures the length round the curve of an arc, with the arc sign over the "
        "value. Use it for bent strips and curved slots."),
        "steps": [
            tr("Click an arc."),
            tr("Click where the dimension goes."),
        ],
        "tips": [
            tr("A whole circle takes a diameter instead."),
        ],
        "picture": "drawing_arc_length_dimension.png",
    },
    "Fission180_DrawingOrdinateDimension": {
        "summary": tr("Measure many points from one origin, each value at the end of a leader."),
        "what": tr("Gives each point's distance from one origin corner, without dimension lines "
        "piling up. Use it for parts with many holes, such as a plate cut on a machine."),
        "steps": [
            tr("Click the origin: a corner, an edge's end or a circle's centre."),
            tr("Click a point to measure."),
            tr("Click where its value goes: up or down for across, sideways for up."),
            tr("Repeat for more points; Esc stops."),
        ],
        "tips": [],
        "picture": "drawing_ordinate_dimension.png",
    },
    "Fission180_DrawingBaselineDimension": {
        "summary": tr("Add dimensions all measured from one end of an existing dimension, stacked."),
        "what": tr("Each new dimension starts at the same end of a dimension already placed and "
        "stands a little further out. Use it when every size is measured from one edge."),
        "steps": [
            tr("Click an existing horizontal or vertical dimension near the end to start from."),
            tr("Click more points: corners, circle centres or edge ends."),
            tr("Press Esc when done."),
        ],
        "tips": [
            tr("Chain Dimension measures each from the point before instead."),
        ],
        "picture": "drawing_baseline_dimension.png",
    },
    "Fission180_DrawingChainDimension": {
        "summary": tr("Add dimensions one after the other along the line of an existing one."),
        "what": tr("Each new dimension starts where the last one ended, on the same line. Use it "
        "for a row of steps or holes measured one to the next."),
        "steps": [
            tr("Click an existing horizontal or vertical dimension near the end to start from."),
            tr("Click more points in order: corners, circle centres or edge ends."),
            tr("Press Esc when done."),
        ],
        "tips": [
            tr("Baseline Dimension measures each from the same start instead."),
        ],
        "picture": "drawing_chain_dimension.png",
    },
    "Fission180_DrawingEditDimension": {
        "summary": tr("Change a dimension's text, precision, tolerance or fit."),
        "what": tr("Opens the Dimension dialog: text before or after the value, an override, the "
        "precision, a tolerance (symmetric, deviation, limits or an ISO fit such as H7/g6), "
        "Basic and Reference. The sheet shows each change at once."),
        "steps": [
            tr("Select a dimension (or just double-click it)."),
            tr("Click Edit Dimension."),
            tr("Change the fields and click OK."),
        ],
        "tips": [
            tr("The symbol buttons type signs such as diameter, depth or counterbore."),
        ],
        "picture": "drawing_edit_dimension.png",
    },
    # ------------------------------------------------------------------ TEXT
    "Fission180_DrawingText": {
        "summary": tr("Write a note on the sheet."),
        "what": tr("Adds text anywhere on the sheet, such as general notes, finishes or "
        "instructions to the workshop."),
        "steps": [
            tr("Click two corners of the text box, or drag it open."),
            tr("Type the text in the dialog (Enter starts a new line)."),
            "Click OK.",
        ],
        "tips": [
            tr("Leader adds a note with an arrow pointing at an edge."),
        ],
        "picture": "drawing_text.png",
    },
    "Fission180_DrawingWeldingSymbol": {
        "summary": tr("Show how a joint is welded."),
        "what": tr("Draws the standard welding symbol on a joint: an arrow to the joint, a "
        "reference line with the weld's shape (fillet, groove, plug, spot), on the arrow "
        "side, the other side or both, its size and length, and marks for all around, a "
        "weld made on site and a note in the tail."),
        "steps": [
            tr("Click the edge of the joint the arrow points at."),
            tr("Click where the reference line starts."),
            tr("Choose the weld and the side, type the size and length, click OK."),
        ],
        "tips": [
            tr("Arrow side is drawn below the line, other side above it."),
            tr("Double-click the symbol to change it."),
        ],
        "picture": "drawing_welding_symbol.png",
    },
    "Fission180_DrawingHoleTable": {
        "summary": tr("List the holes of a view with their places and sizes."),
        "what": tr("Tags every hole a view looks into (A1, A2 for one size, B1 for the next) and "
        "lists them in a table: each tag with its X and Y from an origin you pick and what the "
        "hole is (size, depth, counterbore, thread). The table changes when the holes do."),
        "steps": [
            tr("Click the view that looks straight into the holes."),
            tr("Click the origin, such as a corner of the part."),
            tr("Click where the table goes, then OK."),
        ],
        "tips": [
            tr("Holes of the same size share a letter."),
            tr("Move takes the table elsewhere; Export CSV writes it to a file."),
        ],
        "picture": "drawing_hole_table.png",
    },
    "Fission180_DrawingConfigurationTable": {
        "summary": tr("List the design's configurations with their values."),
        "what": tr("One drawing for all the variants of a design: a row for each configuration and a "
        "column for each value you tick. A size typed as a formula shows its value. The table "
        "changes when the design's configuration table does."),
        "steps": [
            tr("Untick the columns you do not need and drag the others into order."),
            tr("Click where the table's top left corner goes, then OK."),
        ],
        "tips": [
            tr("Double-click the table to change its columns."),
            tr("CONFIGURE > Create Configured Design makes the configurations."),
        ],
        "picture": "drawing_configuration_table.png",
    },
    "Fission180_DrawingRevisionMarker": {
        "summary": tr("Mark where the drawing changed."),
        "what": tr("Puts a small triangle with a revision letter next to what changed, so the "
        "change can be found from the revision table's row with the same letter."),
        "steps": [
            tr("Click where the marker goes."),
            tr("Choose the revision (the newest is chosen), then OK."),
        ],
        "tips": [
            tr("The letters come from the sheet's revision table: add the revision there first."),
            tr("Drag the marker to move it."),
        ],
        "picture": "drawing_revision_marker.png",
    },
    "Fission180_DrawingRevisionCloud": {
        "summary": tr("Draw a cloud round what changed."),
        "what": tr("Draws a scalloped cloud round an area of the sheet, with the revision's "
        "letter in a triangle at its corner, so a change is easy to see."),
        "steps": [
            tr("Click one corner of the area."),
            tr("Click the opposite corner."),
            tr("Choose the revision, then OK."),
        ],
        "tips": [
            tr("Drag the cloud to move it; double-click it to change its revision."),
        ],
        "picture": "drawing_revision_cloud.png",
    },
    "Fission180_DrawingRevisionTable": {
        "summary": tr("Keep a list of the changes made to the drawing."),
        "what": tr("Puts a revision table in the sheet's top right corner: one row per change, "
        "with its letter, what changed, the date and who made it. The newest letter also goes "
        "into the title block's REV field."),
        "steps": [
            tr("Click Revision Table: the table appears with its first row."),
            tr("Type into the rows, or click Add Revision for the next change."),
            "Click OK.",
        ],
        "tips": [
            tr("Double-click the table on the sheet to add or change a row later."),
            tr("Move takes the table elsewhere on the sheet."),
        ],
        "picture": "drawing_revision_table.png",
    },
    "Fission180_DrawingHoleNote": {
        "summary": tr("Add a note that says what a hole or thread is."),
        "what": tr("Points at the edge of a hole and writes its size, how deep it goes (or THRU), "
        "its counterbore or countersink, its thread and how many holes the same Hole made "
        "(such as 4x). The note changes when you change the hole."),
        "steps": [
            tr("Click the edge of a hole (a circle) on a view."),
            tr("Click where the note goes."),
            "Click OK.",
        ],
        "tips": [
            tr("Use a view that looks straight into the hole, such as the Top view of a plate."),
            tr("Drag the note to move it; the arrow stays on the hole."),
        ],
        "picture": "drawing_hole_note.png",
    },
    "Fission180_DrawingLeader": {
        "summary": tr("Add a note with an arrow that points at an edge."),
        "what": tr("Draws an arrow on an edge with a line to your text. Use it to say something "
        "about one feature, such as a hole's thread or a surface finish."),
        "steps": [
            tr("Click the edge the arrow points at."),
            tr("Click where the text goes."),
            tr("Type the text and click OK."),
        ],
        "tips": [
            tr("Drag its text to move it; the arrow stays on the edge."),
        ],
        "picture": "drawing_leader.png",
    },
    "Fission180_DrawingBendNote": {
        "summary": tr("Label the bends of a flat pattern view: direction, angle and radius."),
        "what": tr("Writes each bend's note along its centre line on a flat pattern drawing, so "
        "the shop knows which way and how far to bend. Use it on sheet metal drawings."),
        "steps": [
            tr("Make a drawing of the flat pattern first."),
            tr("Click the bend centre lines (dash-dot) of the flat pattern view."),
            "Click OK.",
        ],
        "tips": [
            tr("Bend Table lists all bends in one table instead."),
        ],
        "picture": "drawing_bend_note.png",
    },
    # ------------------------------------------------------------------ SYMBOLS
    "Fission180_DrawingSurfaceTexture": {
        "summary": tr("Add a surface finish symbol: roughness and lay."),
        "what": tr("Adds the check-mark symbol that tells how smooth a surface must be (such as "
        "Ra 3.2) and whether material must be removed. Use it on faces that fit or seal."),
        "steps": [
            tr("Pick the Symbol and type the Roughness in the dialog."),
            tr("Click the edge of the surface."),
            tr("Click where the symbol goes (next to the edge, or away with a leader); OK."),
        ],
        "tips": [],
        "picture": "drawing_surface_texture.png",
    },
    "Fission180_DrawingFeatureControlFrame": {
        "summary": tr("Add a geometric tolerance (GD&T) frame with its datums."),
        "what": tr("Adds a framed tolerance such as flatness, position or perpendicularity, with "
        "the zone and the datum letters it refers to. Use it when a part's form or position "
        "must be checked."),
        "steps": [
            tr("Pick the Characteristic, Tolerance and datums in the dialog."),
            tr("Click an edge for the leader (or empty paper for a frame alone)."),
            tr("Click where the frame goes; OK."),
        ],
        "tips": [
            tr("Place Datum Identifiers first, so the frame can refer to them."),
        ],
        "picture": "drawing_feature_control_frame.png",
    },
    "Fission180_DrawingDatumIdentifier": {
        "summary": tr("Mark a feature as a datum (A, B, C...) for geometric tolerances."),
        "what": tr("Puts a datum letter in a box with a triangle on an edge. Feature control frames "
        "then measure from that feature."),
        "steps": [
            tr("Check the letter in the dialog (the next free one is offered)."),
            tr("Click the edge: the triangle stands on it."),
            tr("Click where the letter's box goes; OK."),
        ],
        "tips": [],
        "picture": "drawing_datum_identifier.png",
    },
    # ------------------------------------------------------------------ TABLES
    "Fission180_DrawingTable": {
        "summary": tr("Place a parts list of the components a view shows, with balloons."),
        "what": tr("Adds a table with one row per component (item, quantity, part number, "
        "description, material) and a numbered balloon on the view pointing at each part."),
        "steps": [
            tr("Click Table: the table follows the mouse."),
            tr("Click where its top left corner goes."),
        ],
        "tips": [
            tr("Same command as Parts List."),
        ],
        "picture": "drawing_table.png",
    },
    "Fission180_DrawingPartsList": {
        "summary": tr("List the components a view shows, numbered, with a balloon on each."),
        "what": tr("Adds the parts list: one row per component with item number, quantity, part "
        "number, description and material, and balloons on the view. Use it for assemblies."),
        "steps": [
            tr("Click Parts List: the table follows the mouse."),
            tr("Click where its top left corner goes."),
        ],
        "tips": [
            tr("Renumber and Align Balloons tidy the balloons afterwards."),
        ],
        "picture": "drawing_parts_list.png",
    },
    "Fission180_DrawingBendTable": {
        "summary": tr("Add a table of a flat pattern view's bends, with their labels."),
        "what": tr("Labels each bend of a flat pattern view and lists them in a table (direction, "
        "angle, radius, K-factor) at the top left of the sheet. Use it on sheet metal drawings."),
        "steps": [
            tr("Make a drawing of the flat pattern first."),
            tr("Select its flat pattern view if the sheet has several."),
            tr("Click Bend Table."),
        ],
        "tips": [
            tr("Export CSV writes the bend table for a spreadsheet."),
        ],
        "picture": "drawing_bend_table.png",
    },
    "Fission180_DrawingBalloon": {
        "summary": tr("Add a numbered balloon that points at a component."),
        "what": tr("Adds a balloon with the component's item number from the parts list, with a "
        "leader to the part. Use it for parts the automatic balloons missed."),
        "steps": [
            tr("Click an edge of a component on a view."),
            tr("Click where the balloon goes."),
            tr("Click the next component, or press Enter or Esc to end."),
        ],
        "tips": [
            tr("Make the parts list first (TABLES > Table)."),
        ],
        "picture": "drawing_balloon.png",
    },
    "Fission180_DrawingArrangeDimensions": {
        "summary": tr("Space dimensions evenly, or put them on one line."),
        "what": tr("Tidies dimensions that measure in the same direction (or angles about one "
        "corner). Stack puts them the same distance apart, the shortest nearest the part; "
        "Align puts them all on the base dimension's line."),
        "steps": [
            tr("Click the base dimension: it stays where it is."),
            tr("Click the others; they move at once."),
            tr("Choose Stack and its Spacing, or Align. Click OK."),
        ],
        "tips": [
            tr("Click one again to let it go."),
        ],
        "picture": "drawing_arrange_dimensions.png",
    },
    "Fission180_DrawingRenumber": {
        "summary": tr("Give balloons other item numbers; the parts list sorts to match."),
        "what": tr("Changes a balloon's item number; the two rows swap numbers and the parts list "
        "is sorted again. Use it to number parts in the order they are put together."),
        "steps": [
            tr("Type the Number in the dialog."),
            tr("Click the balloon that gets it."),
            tr("Click the next balloon for the next number; Enter or Esc to end."),
        ],
        "tips": [],
        "picture": "drawing_renumber.png",
    },
    "Fission180_DrawingAlignBalloons": {
        "summary": tr("Line balloons up on one level or upright line."),
        "what": tr("Puts the picked balloons in a tidy row or column, keeping their arrows on "
        "their parts."),
        "steps": [
            tr("Click two or more balloons."),
            tr("Press Enter."),
            tr("Click where their line goes."),
        ],
        "tips": [],
        "picture": "drawing_align_balloons.png",
    },
    # ------------------------------------------------------------------ EXPORT
    "Fission180_DrawingPrint": {
        "summary": tr("Print the drawing at its real size."),
        "what": tr("Opens your computer's print dialog for all sheets, the current one or some of "
        "them. A sheet on paper of its own size is printed 1:1, so a ruler on the paper reads "
        "what the drawing's scale says."),
        "steps": [
            tr("Click Print (Ctrl+P)."),
            tr("Choose the printer and the pages, then click Print."),
            tr("On smaller paper, choose Fit (smaller, nothing cut off) or 1:1."),
        ],
        "tips": [
            tr("An A3 sheet on an A4 printer: Fit prints it at 71 %."),
            tr("On Windows the sheets open in your PDF viewer: print there at Actual size."),
        ],
        "picture": "drawing_export_pdf.png",
    },
    "Fission180_DrawingExportPDF": {
        "summary": tr("Save the drawing as a PDF file to print or send."),
        "what": tr("Writes the sheets as one sharp PDF, each page its sheet's size. Its text can "
        "be searched and its layers (hidden edges, dimensions...) switched on and off in a "
        "PDF viewer."),
        "steps": [
            tr("Check the Name, the Sheets (all or current) and the Location."),
            tr("Leave Open the PDF afterwards ticked to see it."),
            tr("Click Export."),
        ],
        "tips": [],
        "picture": "drawing_export_pdf.png",
    },
    "Fission180_DrawingExportDXF": {
        "summary": tr("Save the drawing as a DXF file for CAD programs and laser cutters."),
        "what": tr("Writes each sheet as a DXF in millimetres with layers (visible, hidden, centre "
        "lines, dimensions, text...). Use it to send the drawing to another CAD program."),
        "steps": [
            tr("Check the Name, the Sheets and the Location."),
            tr("Click Export: one DXF per sheet."),
        ],
        "tips": [
            tr("For a part's outline to cut, Export a sketch as DXF instead."),
        ],
        "picture": "drawing_export_dxf.png",
    },
    "Fission180_DrawingExportDWG": {
        "summary": tr("Save the drawing as a DWG file (needs a DWG converter program)."),
        "what": tr("Writes each sheet as a DWG for AutoCAD users. It needs a converter on this "
        "computer (LibreDWG, the ODA File Converter or QCAD); without one the dialog offers a "
        "DXF instead."),
        "steps": [
            tr("Check the Name, the Sheets and the Location."),
            tr("Click Export (or Export DXF instead when no converter is found)."),
        ],
        "tips": [
            tr("Most programs that read DWG also read DXF."),
        ],
        "picture": "drawing_export_dwg.png",
    },
    "Fission180_DrawingExportCSV": {
        "summary": tr("Save the parts list (or a bend table) as a CSV file for a spreadsheet."),
        "what": tr("Writes a table of the drawing as rows and columns a spreadsheet opens. Use it "
        "to order parts or check a bill of materials."),
        "steps": [
            tr("Pick the Table (the one selected on the sheet comes first)."),
            tr("Check the Name and the Location."),
            tr("Click Export."),
        ],
        "tips": [
            tr("Make the parts list first: a drawing with no table says so."),
        ],
        "picture": "drawing_export_csv.png",
    },
}
