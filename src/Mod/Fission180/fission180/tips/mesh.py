# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the MESH tab (wave 8, builder tips-workspaces).

One entry per ribbon command id: "summary" (the small tooltip), "what", "steps", "tips" and
"picture" (a file in fission180/icons/tips/, made by tools/fission180/tip_pictures_mesh.py).
The texts describe what Fission 180's own dialogs do (mesh_ui.py, mesh_cut_ui.py,
mesh_groups_ui.py, mesh_pick_ui.py, mesh_direct_ui.py, insert_ui.py), in plain words.
Insert Mesh is on the SOLID tab's INSERT group too, so its entry lives in tips/solid.py.
"""

from ..i18n import tr

TIPS = {
    "Fission180_MeshTessellate": {
        "summary": tr("Turn a solid body into a mesh body made of small triangles."),
        "what": (
            tr("Makes a mesh body from a solid body, so the MESH tools (Repair, Smooth, Reduce...) "
            "can work on it. Each face of the solid becomes a face group. The solid is used "
            "up by the step; Ctrl+Z brings it back.")
        ),
        "steps": [
            tr("Click Tessellate, then click the solid body."),
            tr("Pick a Refinement: Low, Medium or High (higher means more, smaller triangles)."),
            tr("Read the Number of Triangles in the dialog."),
            "Click OK.",
        ],
        "tips": [
            tr("Typing a deviation or a Maximum Edge Length switches Refinement to Custom."),
            tr("To 3D print a solid you do not need this: UTILITIES > 3D Print takes solids."),
        ],
        "picture": "mesh_tessellate.png",
    },
    "Fission180_MeshSectionSketch": {
        "summary": tr("Make a sketch of the outline where a plane cuts through a mesh body."),
        "what": (
            tr("Puts the line where a plane slices a mesh body into a new sketch, as fixed "
            "lines. Use it to rebuild a scanned or downloaded part as a real solid: extrude "
            "the section, or draw clean lines and arcs over it.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Click a plane: an origin square, a construction plane or a flat face."),
            tr("Drag the arrow or type a Distance to move the cut; the section shows on the part."),
            tr("Click OK: a sketch named Mesh Section appears."),
        ],
        "tips": [
            tr("A closed section can be extruded straight away."),
            tr("The lines are fixed (green): draw your own lines over them for clean shapes."),
        ],
        "picture": "mesh_section_sketch.png",
    },
    "Fission180_MeshCreateFaceGroup": {
        "summary": tr("Paint over faces of a mesh body to make them one face group."),
        "what": (
            tr("A face group is an area of a mesh body that other tools pick as one piece, like a "
            "face of a solid. The faces you paint over become a new face group, drawn in its "
            "own colour. It is a step in the timeline.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Click or drag over the faces: each click takes the faces within the Brush Size."),
            tr("Ctrl+click takes faces off again."),
            "Click OK.",
        ],
        "tips": [
            tr("Generate Face Groups makes all the groups at once from the shape."),
            tr("Direct Edit can do the same as one of its edits."),
        ],
        "picture": "mesh_create_face_group.png",
    },
    "Fission180_MeshFaceGroups": {
        "summary": tr("Split a mesh body into face groups by the way its faces point."),
        "what": (
            tr("Finds the flat and round areas of a mesh body and makes each one a face group, "
            "drawn in its own colour. Do this before Convert Mesh (prismatic) or before "
            "picking areas to smooth, separate or turn round.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Pick a Method: Fast (by the angle between faces) or Accurate (fits planes, "
            "cylinders, spheres)."),
            tr("Tick Preview to see the groups and read how many there are."),
            "Click OK.",
        ],
        "tips": [
            tr("Fast: a larger Angle Threshold makes fewer, bigger groups."),
        ],
        "picture": "mesh_face_groups.png",
    },
    "Fission180_MeshCombineFaceGroups": {
        "summary": tr("Join face groups of a mesh body that touch into one face group."),
        "what": (
            tr("Merges two or more face groups that share an edge into a single face group, for "
            "example when Generate Face Groups split one area in two. Groups that do not touch "
            "are refused with the reason.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Click two or more face groups that touch (a click on a picked one drops it)."),
            tr("Click OK: they show in one colour."),
        ],
        "tips": [
            tr("The body needs face groups first: PREPARE > Generate Face Groups."),
        ],
        "picture": "mesh_combine_face_groups.png",
    },
    "Fission180_MeshRepair": {
        "summary": tr("Fix a broken mesh: close holes, turn flipped faces, stitch cracks, rebuild."),
        "what": (
            tr("Scans and downloads often have holes or faces the wrong way round, so they cannot "
            "be printed or converted: Repair fixes them. The types go from gentle to strong: "
            "Close Holes, Stitch and Remove (the default), Wrap, Rebuild. The dialog lists the "
            "problems before and after.")
        ),
        "steps": [
            tr("Click the mesh body (or right-click it in the browser > Repair)."),
            tr("Pick a Repair Type; start with Stitch and Remove."),
            tr("Tick Preview and read the After line: closed, or what to try next."),
            "Click OK.",
        ],
        "tips": [
            tr("A yellow warning beside a body in the browser means it needs a repair."),
            tr("Rebuild makes a new closed surface; a higher Density keeps more detail."),
        ],
        "picture": "mesh_repair.png",
    },
    "Fission180_MeshRemesh": {
        "summary": tr("Rebuild the triangles of a mesh body, evenly sized or finer where needed."),
        "what": (
            tr("Replaces the triangles of a mesh body with new ones: Uniform gives triangles of a "
            "similar size, Adaptive puts small ones where there is detail. Use it to clean up "
            "long thin triangles before smoothing or converting.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Pick a Remesh Type: Adaptive or Uniform."),
            tr("Set Density (higher means smaller triangles)."),
            tr("Tick Preview to check, then click OK."),
        ],
        "tips": [
            tr("Preserve Sharp Edges keeps creases crisp."),
            tr("A body with face groups: click some of them to remesh only those."),
            tr("Big meshes can take a while: leave Preview off until the values are set."),
        ],
        "picture": "mesh_remesh.png",
    },
    "Fission180_MeshReduce": {
        "summary": tr("Use fewer triangles on a mesh body while keeping its shape."),
        "what": (
            tr("Lowers the number of triangles of a heavy mesh so it is quicker to work with or "
            "to convert. Choose by Tolerance (how far the shape may move), Proportion (the "
            "percent kept) or an exact Face Count.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Pick a Reduce Target: Tolerance, Proportion or Face Count."),
            tr("Type the value; Preview shows the result."),
            "Click OK.",
        ],
        "tips": [
            tr("Reduce a big scan before Convert Mesh: the solid gets far fewer faces."),
            tr("A body with face groups: click some of them to reduce only those."),
        ],
        "picture": "mesh_reduce.png",
    },
    "Fission180_MeshPlaneCut": {
        "summary": tr("Trim a mesh body with a plane, or split it in two, closing the cut."),
        "what": (
            tr("Cuts a mesh body where a plane crosses it. Trim keeps one side, Split Body makes "
            "two bodies, Split Faces only cuts the faces along the plane. Fill Type closes the "
            "open cut so the body stays closed.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Click a plane or a flat face."),
            tr("Drag the arrow (or type a Distance) and turn the handles to place the cut."),
            tr("Pick the Type and Fill Type; tick Flip to keep the other side."),
            "Click OK.",
        ],
        "tips": [
            tr("A plane that misses the body is refused: move it onto the part."),
        ],
        "picture": "mesh_plane_cut.png",
    },
    "Fission180_MeshShell": {
        "summary": tr("Hollow out a closed mesh body, leaving walls of a set thickness."),
        "what": (
            tr("Makes a closed mesh body hollow with an even wall inside, for example to save "
            "material and printing time. The wall is the surface moved inward by the "
            "Thickness.")
        ),
        "steps": [
            tr("Click the closed mesh body."),
            tr("Type the Thickness of the wall."),
            tr("Tick Preview to check, then click OK."),
        ],
        "tips": [
            tr("A wall too thick for the part is refused with the thickest that fits."),
            tr("Open bodies cannot be shelled: Repair them first."),
        ],
        "picture": "mesh_shell.png",
    },
    "Fission180_MeshMove": {
        "summary": tr("Move, turn or copy a mesh body, or stand a scan square."),
        "what": (
            tr("Moves the body with arrows and turn handles or typed values. A scan comes in at "
            "any angle: click a flat face of it to lay that face on the ground, then a side "
            "to turn it square to X or Y.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Click Flat Face, then the flat area that should lie on the ground."),
            tr("Click Side Face, then a flat side: it turns to face X or Y."),
            tr("Or drag the arrows and handles, or type the distances and angles."),
            "Click OK.",
        ],
        "tips": [
            tr("Center puts it over the origin, Move to Ground on the ground plane."),
            tr("M does the same when a mesh body is selected."),
        ],
        "picture": "mesh_move.png",
    },
    "Fission180_MeshScale": {
        "summary": tr("Make a mesh body bigger or smaller by a factor."),
        "what": (
            tr("Uniform scales the whole body by one factor: 2 is double the size, 0.5 is half. "
            "Non Uniform has a factor of its own along X, Y and Z. Stays in Place says which "
            "point does not move.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Type the Scale Factor (or pick Non Uniform and type X, Y and Z Scale)."),
            tr("Pick what Stays in Place, then click OK."),
        ],
        "tips": [
            tr("A file that came in much too big or too small has the wrong unit: double-click "
            "Insert Mesh in the timeline and choose another Unit Type."),
        ],
        "picture": "solid_scale.png",
    },
    "Fission180_MeshSmooth": {
        "summary": tr("Smooth rough, bumpy or creased areas of a mesh body."),
        "what": (
            tr("Evens out the surface of a mesh body, for example the noise of a 3D scan. "
            "Smoothness goes from 0 (a little) to 1 (a lot). With face groups you can smooth "
            "only some areas; their edges stay where they are.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Optionally click face groups in the Face Groups box (all faces when none)."),
            tr("Set Smoothness and tick Preview."),
            "Click OK.",
        ],
        "tips": [
            tr("Too much smoothing shrinks small details: go up a little at a time."),
        ],
        "picture": "mesh_smooth.png",
    },
    "Fission180_MeshCombine": {
        "summary": tr("Join, cut, intersect or merge two or more mesh bodies."),
        "what": (
            tr("Works like Combine for solids, on mesh bodies: Join adds the tools to the target, "
            "Cut takes them away, Intersect keeps the overlap, Merge puts them together as "
            "they are. The tools are used up unless Keep Tools is ticked.")
        ),
        "steps": [
            tr("Click the Target Body."),
            tr("Click the Tool Bodies."),
            tr("Pick an Operation: Join, Cut, Intersect or Merge."),
            "Click OK.",
        ],
        "tips": [
            tr("Join, Cut and Intersect need closed bodies: Repair first, or use Merge."),
        ],
        "picture": "mesh_combine.png",
    },
    "Fission180_MeshSeparate": {
        "summary": tr("Split a mesh body into one body per loose piece or per face group."),
        "what": (
            tr("Makes several mesh bodies from one: one per separate shell (pieces that do not "
            "touch), one per face group, or only the face groups you pick. The pieces are named "
            "after the body, biggest first.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Pick a Separate Type: Mesh Shells, All Face Groups or Select Face Groups."),
            tr("For Select Face Groups, click the groups."),
            "Click OK.",
        ],
        "tips": [
            tr("Tick Keep Body to keep the original as well."),
        ],
        "picture": "mesh_separate.png",
    },
    "Fission180_MeshReverseNormal": {
        "summary": tr("Turn the faces of a mesh body inside out (flip their normals)."),
        "what": (
            tr("Every mesh face has an outside. When a body shows up inside out (dark, or flagged "
            "in the browser), Reverse Normal turns its faces round: the whole body, or only "
            "the face groups you pick.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Optionally click face groups (all faces when none are picked)."),
            "Click OK.",
        ],
        "tips": [
            tr("Single faces: Direct Edit > Reverse Normal."),
            tr("Repair also turns faces that disagree with their neighbours."),
        ],
        "picture": "mesh_reverse_normal.png",
    },
    "Fission180_MeshDirectEdit": {
        "summary": tr("Pick single faces of a mesh body and delete, fill, move or smooth them."),
        "what": (
            tr("Opens a dialog and a ribbon tab with edit buttons: Delete, Erase and Fill, "
            "Create Face Group, Reverse Normal, Move, Smooth. All edits made in one session "
            "become one step in the timeline, Mesh Base Feature.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Paint over faces (or use Window or Free Form selection)."),
            tr("Click an edit button: Delete, Move, Smooth..."),
            tr("Repeat for other faces; Remove Last Edit takes one back."),
            tr("Click Finish Direct Editing."),
        ],
        "tips": [
            tr("Shift+Up / Shift+Down grow or shrink the picked faces."),
            tr("Move shows arrows and turn handles: drag one, or type a value."),
            tr("Esc or Cancel leaves the body as it was."),
        ],
        "picture": "mesh_direct_edit.png",
    },
    "Fission180_MeshDirectGroup": {
        "summary": tr("Makes the picked faces of the mesh one face group."),
        "what": tr("Face groups can be picked as one later, for example to smooth only them."),
        "steps": [
            tr("Paint over the faces."),
            tr("Click Create Face Group."),
        ],
        "tips": [],
        "picture": "mesh_create_face_group.png",
    },
    "Fission180_MeshDirectMove": {
        "summary": tr("Moves or turns the picked faces with arrows and turn handles."),
        "what": tr("The faces around them stretch, so the body stays in one piece."),
        "steps": [
            tr("Paint over the faces."),
            tr("Click Move, then drag an arrow or a turn handle, or type a value."),
            tr("Click Apply Move."),
        ],
        "tips": [],
        "picture": "mesh_direct_edit.png",
    },
    "Fission180_MeshDirectEraseFill": {
        "summary": tr("Takes the picked faces away and closes the gap."),
        "what": tr("Use it on a spike or a bump: the area is closed with new, even faces."),
        "steps": [
            tr("Paint over the bad faces."),
            tr("Click Erase And Fill."),
        ],
        "tips": [],
        "picture": "mesh_erase_fill.png",
    },
    "Fission180_MeshDirectDelete": {
        "summary": tr("Takes the picked faces away and leaves the hole open."),
        "what": tr("Erase And Fill closes the hole at once instead."),
        "steps": [
            tr("Paint over the faces."),
            tr("Click Delete (or press Del)."),
        ],
        "tips": [],
        "picture": "mesh_delete_faces.png",
    },
    "Fission180_MeshDirectSmooth": {
        "summary": tr("Smooths the picked faces; their rim stays where it is."),
        "what": tr("Smoothness in the dialog says how much."),
        "steps": [
            tr("Paint over the faces."),
            tr("Click Smooth."),
        ],
        "tips": [],
        "picture": "mesh_smooth.png",
    },
    "Fission180_MeshDirectReverse": {
        "summary": tr("Turns the picked faces over."),
        "what": tr("Use it on faces that show their inside."),
        "steps": [
            tr("Paint over the faces."),
            tr("Click Reverse Normal."),
        ],
        "tips": [],
        "picture": "mesh_reverse_normal.png",
    },
    "Fission180_MeshDirectGrow": {
        "summary": tr("Picks one more ring of faces around the picked ones."),
        "what": tr("A quick way to a bigger area."),
        "steps": [
            tr("Pick faces on the body first."),
            tr("Click Grow (or press Shift+Up)."),
        ],
        "tips": [],
        "picture": "mesh_direct_edit.png",
    },
    "Fission180_MeshDirectShrink": {
        "summary": tr("Drops the outermost ring of the picked faces."),
        "what": tr("The opposite of Grow."),
        "steps": [
            tr("Pick faces on the body first."),
            tr("Click Shrink (or press Shift+Down)."),
        ],
        "tips": [],
        "picture": "mesh_direct_edit.png",
    },
    "Fission180_MeshDirectInvert": {
        "summary": tr("Picks every face that is not picked, and drops the picked ones."),
        "what": tr("Pick the small part to keep, then invert."),
        "steps": [
            tr("Pick faces on the body first."),
            tr("Click Invert (or press Alt+N)."),
        ],
        "tips": [],
        "picture": "mesh_direct_edit.png",
    },
    "Fission180_MeshDirectExpandGroups": {
        "summary": tr("Picks the whole face groups the picked faces are in."),
        "what": tr("The body needs face groups for it."),
        "steps": [
            tr("Pick faces on the body first."),
            tr("Click Expand To Face Group (or press Alt+G)."),
        ],
        "tips": [],
        "picture": "mesh_direct_edit.png",
    },
    "Fission180_MeshDirectExpandConnected": {
        "summary": tr("Picks everything joined to the picked faces."),
        "what": tr("Use it to take one loose part of a mesh."),
        "steps": [
            tr("Pick faces on the body first."),
            tr("Click Expand To Connected (or press Alt+C)."),
        ],
        "tips": [],
        "picture": "mesh_direct_edit.png",
    },
    "Fission180_MeshDirectClear": {
        "summary": tr("Picks nothing."),
        "what": tr("A click beside the body does the same."),
        "steps": [
            tr("Pick faces on the body first."),
            tr("Click Clear Selection."),
        ],
        "tips": [],
        "picture": "mesh_direct_edit.png",
    },
    "Fission180_MeshDirectFinish": {
        "summary": tr("Closes Direct Edit and keeps the edits as one timeline step."),
        "what": tr("Double-click the step in the timeline to change the edits later."),
        "steps": [
            tr("Make your edits."),
            tr("Click Finish Direct Editing."),
        ],
        "tips": [],
        "picture": "mesh_direct_edit.png",
    },
    "Fission180_MeshEraseFill": {
        "summary": tr("Erase faces of a mesh body and fill the gap with new, smooth faces."),
        "what": (
            tr("Removes a bad area of a mesh body (a spike, a bump, a scanned clamp) and closes "
            "the hole it leaves with new faces. Uniform fills with even faces, Minimal with "
            "the fewest.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Click the faces to erase: each click takes the faces within the Brush Size."),
            tr("Pick the fill Type: Uniform or Minimal."),
            "Click OK.",
        ],
        "tips": [
            tr("Ctrl+click takes faces off; Clear Faces starts again."),
        ],
        "picture": "mesh_erase_fill.png",
    },
    "Fission180_MeshDeleteFaces": {
        "summary": tr("Delete faces of a mesh body, leaving the hole open."),
        "what": (
            tr("Removes the faces you pick from a mesh body. The hole stays open (the browser "
            "flags it): use it to cut away a part of a scan you do not need, then close the "
            "edge with Repair or keep it open on purpose.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Click the faces to delete: each click takes the faces within the Brush Size."),
            "Click OK.",
        ],
        "tips": [
            tr("Erase and Fill removes faces and closes the hole in one go."),
        ],
        "picture": "mesh_delete_faces.png",
    },
    "Fission180_MeshMakeClosed": {
        "summary": tr("Rebuild a broken mesh as a closed (watertight) body."),
        "what": (
            tr("Wraps a new closed surface around a mesh with holes or gaps, so it can be printed "
            "or converted to a solid. It is Repair with Rebuild (Accurate) chosen; fine "
            "detail can get softer.")
        ),
        "steps": [
            tr("Click the mesh body."),
            tr("Set Density (higher keeps more detail but is slower)."),
            tr("Tick Preview and read the After line."),
            "Click OK.",
        ],
        "tips": [
            tr("Try Repair's gentler types first: they keep the original faces."),
        ],
        "picture": "mesh_make_closed.png",
    },
    "Fission180_ConvertMesh": {
        "summary": tr("Turn a mesh body into a solid body you can model on."),
        "what": (
            tr("Makes a solid from a closed mesh body so Fillet, Hole, Extrude and the other "
            "SOLID tools work on it. Faceted makes one flat face per triangle; Prismatic merges "
            "flat areas into single faces (a box gets 6 faces). Parametric follows the mesh "
            "when it changes.")
        ),
        "steps": [
            tr("Click the mesh body (or right-click it in the browser > Convert Mesh)."),
            tr("Pick a Method: Prismatic for parts with flat sides, Faceted otherwise."),
            tr("Pick Operation: Parametric or Base Feature."),
            tr("Click OK: the new body is named after the mesh, with (solid)."),
        ],
        "tips": [
            tr("The mesh must be closed: Repair it first when the dialog says so."),
            tr("Over 10,000 triangles takes a while: Reduce the mesh first."),
        ],
        "picture": "mesh_convert.png",
    },
}
