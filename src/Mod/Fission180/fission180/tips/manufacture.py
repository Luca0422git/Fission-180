# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the MANUFACTURE workspace's MILLING tab (wave 8, builder tips-workspaces).

One entry per ribbon command id: "summary" (the small tooltip), "what", "steps", "tips" and
"picture" (a file in fission180/icons/tips/, made by
tools/fission180/tip_pictures_manufacture.py). The texts describe what Fission 180's own dialogs
do (manufacture_ui.py, manufacture_setup_ui.py, manufacture_op_ui.py, manufacture_post_ui.py,
manufacture_simulate_ui.py, manufacture_tools_ui.py). Every operation dialog has the same five
tabs: Tool, Geometry, Heights, Passes, Linking.
"""

from ..i18n import tr

_OP_OK = tr("Click OK: the toolpath is worked out in the background and drawn on the part.")
_OP_TOOL = tr("Tool tab: click Select and pick a tool from the Tool Library.")
_NO_SETUP = tr("No setup yet? One is made for you, for the whole design.")

TIPS = {
    "Fission180_CamNewSetup": {
        "summary": tr("Say how the part sits on the machine: its origin, directions and stock."),
        "what": (
            tr("A setup is the start of every CNC job: which bodies to machine, where the "
            "machine's zero is (WCS), which way is up, and the block of stock the part is cut "
            "from. Operations are added to the active setup.")
        ),
        "steps": [
            tr("Click New Setup."),
            tr("Setup tab: pick the bodies (none = all) and set the WCS Orientation and Origin."),
            tr("Stock tab: Relative size box with extra stock around the part, or a Fixed size box."),
            tr("Post Process tab: the program name and number (optional)."),
            tr("Click OK: the axes and the see-through stock show on the part."),
        ],
        "tips": [
            tr("The white dots on the box are origin points you can click."),
        ],
        "picture": "cam_new_setup.png",
    },
    "Fission180_CamAdaptive2D": {
        "summary": tr("Clear a pocket with curved passes that keep an even load on the tool."),
        "what": (
            tr("Roughs out pockets and open areas at a fixed depth with smooth, curving passes "
            "that never bury the tool. It can cut deep and fast with a small width of cut, and "
            "is easy on tools.")
        ),
        "steps": [
            tr("Click 2D Adaptive Clearing."),
            _OP_TOOL,
            tr("Geometry tab: click the pocket's floor face (or its outline edge)."),
            tr("Passes tab: set Optimal Load and the stepdown."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_adaptive2d.png",
    },
    "Fission180_CamPocket2D": {
        "summary": tr("Clear a pocket with passes that follow its outline."),
        "what": (
            tr("Removes the material inside a pocket down to its floor, with passes that follow "
            "the pocket's shape, layer by layer. A simple choice for pockets with straight "
            "walls and a flat floor.")
        ),
        "steps": [
            tr("Click 2D Pocket."),
            _OP_TOOL,
            tr("Geometry tab: click the pocket's floor face (or its outline edge)."),
            tr("Passes tab: set Maximum Stepover and Multiple Depths."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_pocket2d.png",
    },
    "Fission180_CamFace": {
        "summary": tr("Mill the top of the stock flat, down to the top of the part."),
        "what": (
            tr("Skims the top of the raw stock so it is flat and at the part's top height, "
            "usually the first operation of a job. It needs no pick: it covers the stock.")
        ),
        "steps": [
            tr("Click Face."),
            tr("Tool tab: click Select and pick a face mill or a large flat end mill."),
            tr("Heights tab: check the Bottom (the model's top by default)."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_face.png",
    },
    "Fission180_CamContour2D": {
        "summary": tr("Cut along an outline, for example to cut the part free, with holding tabs."),
        "what": (
            tr("Runs the tool along an outline at its depth: outside the part's edge, or inside a "
            "hole or pocket. Fission 180 finds which side to cut on by itself. Tabs leave small "
            "bridges so the part does not come loose.")
        ),
        "steps": [
            tr("Click 2D Contour."),
            _OP_TOOL,
            tr("Geometry tab: click an edge of the outline (the whole loop is taken)."),
            tr("Tick Tabs and set their size and number, if needed."),
            _OP_OK,
        ],
        "tips": [
            tr("Machine the Other Side cuts on the other side of the outline."),
            _NO_SETUP,
        ],
        "picture": "cam_contour2d.png",
    },
    "Fission180_CamSlot": {
        "summary": tr("Mill along the middle of a slot with a tool as wide as the slot."),
        "what": (
            tr("Cuts a slot in one pass down its centre line, with a tool the width of the slot. "
            "Quick for keyways and simple slots.")
        ),
        "steps": [
            tr("Click Slot."),
            tr("Tool tab: pick a tool as wide as the slot."),
            tr("Geometry tab: click the slot's floor or its edge."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_slot.png",
    },
    "Fission180_CamTrace": {
        "summary": tr("Follow edges with the centre of the tool."),
        "what": (
            tr("Moves the centre of the tool exactly along the edges you pick, at their height. "
            "Use it for grooves, lettering made of lines, or marking lines on a part.")
        ),
        "steps": [
            tr("Click Trace."),
            _OP_TOOL,
            tr("Geometry tab: click the edges to follow."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_trace.png",
    },
    "Fission180_CamThread": {
        "summary": tr("Mill a thread into a hole or onto a boss."),
        "what": (
            tr("A small thread mill goes round in a spiral that rises one pitch a turn. One thread "
            "mill cuts many sizes, it works for large threads and for bosses, and a broken one "
            "does not stay stuck in the hole as a tap does.")
        ),
        "steps": [
            tr("Click Thread."),
            tr("Tool tab: click Select and pick a thread mill narrower than the hole."),
            tr("Geometry tab: click the round wall of the hole or boss."),
            tr("Passes tab: the thread is found from its size; choose another one if you like."),
            _OP_OK,
        ],
        "tips": [
            tr("The hole must be there first: drill it with the thread's tap drill."),
            _NO_SETUP,
        ],
        "picture": "cam_thread.png",
    },
    "Fission180_CamBore": {
        "summary": tr("Mill a hole to its exact size with a helix."),
        "what": (
            tr("Finishes a round hole by moving the tool in a spiral down its wall. Use it for "
            "holes too big for a drill or that must be accurate. The tool must be narrower "
            "than the hole.")
        ),
        "steps": [
            tr("Click Bore."),
            _OP_TOOL,
            tr("Geometry tab: click the round wall of the hole."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_bore.png",
    },
    "Fission180_CamCircular": {
        "summary": tr("Mill a round pocket or hole."),
        "what": (
            tr("Clears a round hole or pocket by going round in a helix, like Bore, for round "
            "openings larger than the tool.")
        ),
        "steps": [
            tr("Click Circular."),
            _OP_TOOL,
            tr("Geometry tab: click the round wall of the hole or pocket."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_circular.png",
    },
    "Fission180_CamEngrave": {
        "summary": tr("Engrave along edges with a pointed (chamfer) tool."),
        "what": (
            tr("Cuts a shallow V-shaped groove along the edges you pick, with a chamfer mill or "
            "a ball tool: lettering, logos and marks. The tool's centre follows the edges at "
            "the Bottom height.")
        ),
        "steps": [
            tr("Click Engrave."),
            tr("Tool tab: pick a chamfer mill."),
            tr("Geometry tab: click the edges or faces of the shapes."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_engrave.png",
    },
    "Fission180_CamChamfer2D": {
        "summary": tr("Break sharp edges with a chamfer mill."),
        "what": (
            tr("Runs a chamfer mill along the edges you pick to cut a small bevel, so the part "
            "has no sharp edges. Set the chamfer width; the depth is worked out for you.")
        ),
        "steps": [
            tr("Click 2D Chamfer."),
            tr("Tool tab: pick a chamfer mill."),
            tr("Geometry tab: click the edges to chamfer."),
            tr("Passes tab: set the chamfer width."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_chamfer2d.png",
    },
    "Fission180_CamAdaptive3D": {
        "summary": tr("Rough a 3D shape out of the stock in level steps."),
        "what": (
            tr("Removes most of the stock around a 3D shape, level by level, with adaptive "
            "passes that keep an even load on the tool. Follow it with Parallel or Contour to "
            "finish. It needs no pick: it works on the whole model.")
        ),
        "steps": [
            tr("Click Adaptive Clearing."),
            _OP_TOOL,
            tr("Passes tab: set Optimal Load, the stepdown and Stock to Leave."),
            _OP_OK,
        ],
        "tips": [
            tr("Leave some stock for the finishing pass."),
            _NO_SETUP,
        ],
        "picture": "cam_adaptive3d.png",
    },
    "Fission180_CamPocket3D": {
        "summary": tr("Clear 3D pockets level by level."),
        "what": (
            tr("Roughs out the pockets of a 3D shape with passes that follow each level's "
            "outline, step by step down to the floor.")
        ),
        "steps": [
            tr("Click Pocket Clearing."),
            _OP_TOOL,
            tr("Geometry tab: click the pocket faces."),
            tr("Passes tab: set the stepover and stepdown."),
            _OP_OK,
        ],
        "tips": [_NO_SETUP],
        "picture": "cam_pocket3d.png",
    },
    "Fission180_CamParallel": {
        "summary": tr("Finish a 3D shape with close, parallel passes."),
        "what": (
            tr("Runs a ball or bull nose tool in close parallel lines over the whole shape, "
            "following its surface, to give a smooth finish on gently curved areas. Use it "
            "after roughing.")
        ),
        "steps": [
            tr("Click Parallel."),
            tr("Tool tab: pick a ball end mill."),
            tr("Passes tab: set a small stepover for a smooth finish."),
            _OP_OK,
        ],
        "tips": [
            tr("Steep walls finish better with Contour."),
        ],
        "picture": "cam_parallel.png",
    },
    "Fission180_CamContour3D": {
        "summary": tr("Finish steep walls with passes at constant heights."),
        "what": (
            tr("Runs the tool around the shape at one height after another, like contour lines "
            "on a map, to finish steep and vertical walls. Use it after roughing.")
        ),
        "steps": [
            tr("Click Contour."),
            tr("Tool tab: pick a ball or bull nose end mill."),
            tr("Passes tab: set the stepdown between levels."),
            _OP_OK,
        ],
        "tips": [
            tr("Flat and gently sloped areas finish better with Parallel."),
        ],
        "picture": "cam_contour3d.png",
    },
    "Fission180_CamScallop": {
        "summary": tr("Finish a whole 3D shape with evenly spaced passes."),
        "what": (
            tr("Runs a ball end mill in rings the same distance apart, measured along the surface: "
            "steep walls get as many passes as flat areas, so the ridges between them are the "
            "same height everywhere. Use it after roughing.")
        ),
        "steps": [
            tr("Click Scallop."),
            tr("Tool tab: pick a ball end mill."),
            tr("Passes tab: set the Cusp Height (how high the ridges may be) or the stepover."),
            _OP_OK,
        ],
        "tips": [
            tr("A smaller Cusp Height is smoother and takes longer: a quarter of it takes twice "
            "as long."),
        ],
        "picture": "cam_scallop.png",
    },
    "Fission180_CamPencil": {
        "summary": tr("Clean the inside corners a finishing pass left."),
        "what": (
            tr("Finds every inside corner where the tool touches the part on two sides, and runs "
            "along it once. Use it last, with a small ball end mill.")
        ),
        "steps": [
            tr("Click Pencil."),
            tr("Tool tab: pick a ball end mill as big as the corners you want."),
            tr("Passes tab: add stepovers to clean beside the corner too."),
            _OP_OK,
        ],
        "tips": [
            tr("Nothing found? A corner rounder than the tool is no corner for it: pick a bigger "
            "tool or raise the Overthickness."),
        ],
        "picture": "cam_pencil.png",
    },
    "Fission180_CamSpiral": {
        "summary": tr("Finish a round 3D shape along one long spiral."),
        "what": (
            tr("Runs the tool over the shape on one spiral round a center point, without stops or "
            "marks from starting again. Best for round, gently curved shapes.")
        ),
        "steps": [
            tr("Click Spiral."),
            tr("Tool tab: pick a ball end mill."),
            tr("Geometry tab: pick the Center Point (nothing picked: the middle of the part)."),
            tr("Passes tab: set the stepover, and the limits if only a ring is wanted."),
            _OP_OK,
        ],
        "tips": [
            tr("Steep walls finish better with Scallop or Contour."),
        ],
        "picture": "cam_spiral.png",
    },
    "Fission180_CamRadial": {
        "summary": tr("Finish a round 3D shape with passes like spokes."),
        "what": (
            tr("Runs the tool over the shape in straight passes from a center point outwards, a "
            "small angle apart. Best for rings and shallow round shapes.")
        ),
        "steps": [
            tr("Click Radial."),
            tr("Tool tab: pick a ball end mill."),
            tr("Geometry tab: pick the Center Point (nothing picked: the middle of the part)."),
            tr("Passes tab: set the Angular Step and the Inner Limit."),
            _OP_OK,
        ],
        "tips": [
            tr("The passes are closest at the center and furthest apart at the outside: choose the "
            "Angular Step for the outside."),
        ],
        "picture": "cam_radial.png",
    },
    "Fission180_CamDrill": {
        "summary": tr("Drill holes, with pecking for deep ones."),
        "what": (
            tr("Drills the holes you pick, each to its own depth. Cycles: plain drilling, with a "
            "dwell at the bottom, chip breaking, or deep drilling that pulls the drill out to "
            "clear chips.")
        ),
        "steps": [
            tr("Click Drill."),
            tr("Tool tab: pick a drill of the hole's size."),
            tr("Geometry tab: click a hole's wall (Select Same Diameter adds the others)."),
            tr("Passes tab: pick the cycle and the pecking depth."),
            _OP_OK,
        ],
        "tips": [
            tr("Spot drill first for accurate holes."),
            _NO_SETUP,
        ],
        "picture": "cam_drill.png",
    },
    "Fission180_CamGenerate": {
        "summary": tr("Work out the toolpaths that are missing or out of date."),
        "what": (
            tr("Makes the toolpaths again for the operations you picked in the browser, or for "
            "every operation of the active setup that needs it (yellow rows). It runs in the "
            "background; the window stays usable.")
        ),
        "steps": [
            tr("Optionally pick operations in the browser."),
            tr("Click Generate."),
            tr("Wait for the rows to stop saying generating; red rows say what is wrong."),
        ],
        "tips": [
            tr("A change to the design marks toolpaths out of date."),
        ],
        "picture": "cam_generate.png",
    },
    "Fission180_CamSimulate": {
        "summary": tr("Watch the tool cut the stock, with the machining time."),
        "what": (
            tr("Plays the toolpaths with the tool moving and the stock being cut away, so you can "
            "check the result before machining. It shows the machining time and distances, "
            "and lists every rapid move that would crash into the stock.")
        ),
        "steps": [
            tr("Optionally pick operations in the browser (else the whole active setup plays)."),
            tr("Click Simulate."),
            tr("Click Play; drag the Position slider or use Next Move and To End."),
            tr("Read the statistics and the rapid moves list; click Close."),
        ],
        "tips": [
            tr("Speed sets how many machining seconds play per real second."),
        ],
        "picture": "cam_simulate.png",
    },
    "Fission180_CamPostProcess": {
        "summary": tr("Write the G-code program for your machine."),
        "what": (
            tr("Turns the toolpaths into the G-code your machine's controller reads (GRBL, "
            "LinuxCNC, Fanuc, Mach3 and more), saved as a file. The file is checked after it "
            "is written and the dialog says how it went.")
        ),
        "steps": [
            tr("Click Post Process."),
            tr("Pick the Post that matches your machine."),
            tr("Set the Output Folder, the Program Name/Number and the Unit."),
            tr("Click Post; tick Open NC file in editor to see the file."),
        ],
        "tips": [
            tr("Missing or out-of-date toolpaths are generated first, by themselves."),
            tr("Always check a program before it runs on a machine."),
        ],
        "picture": "cam_post_process.png",
    },
    "Fission180_CamNCProgram": {
        "summary": tr("Keep a program of operations from one or more setups, and post it."),
        "what": (
            tr("An NC Program is kept in the browser: its name or number, the post, the output "
            "folder and the file, and the operations it holds, from one setup or several. Each "
            "setup's operations run in its own work offset; where two setups share one, the "
            "program stops between them so the part can be turned.")
        ),
        "steps": [
            tr("Click NC Program."),
            tr("On Settings pick the Post, the Output Folder and the Name/Number."),
            tr("On Operations tick the operations to post."),
            tr("Click Post to write the file, or OK to keep it for later."),
        ],
        "tips": [
            tr("Double-click it under NC Programs in the browser to change it; right-click > Post "
            "writes it again after the toolpaths changed."),
            tr("Always check a program before it runs on a machine."),
        ],
        "picture": "cam_post_process.png",
    },
    "Fission180_CamSetupSheet": {
        "summary": tr("Make a page for the machine operator: tools, operations, times and stock."),
        "what": (
            tr("Writes a web page (HTML) about the setup: the stock size and origin, every "
            "operation with its tool, speeds and time, and the tool list. Print it for the "
            "person at the machine.")
        ),
        "steps": [
            tr("Click Setup Sheet."),
            tr("Set the Output Folder."),
            tr("Click Create; tick Open the file when done to see it."),
        ],
        "tips": [],
        "picture": "cam_setup_sheet.png",
    },
    "Fission180_CamToolLibrary": {
        "summary": tr("Browse, make and edit the cutting tools."),
        "what": (
            tr("Lists the tools of this design, your own Local libraries and Fission 180's "
            "sample tools (metric and inch). Make a New Tool, edit its cutter, holder and "
            "cutting data (Suggest fills speeds and feeds), or copy a sample to your library.")
        ),
        "steps": [
            tr("Click Tool Library."),
            tr("Pick a library on the left; filter by type or search."),
            tr("Click New Tool or Edit; fill in the Cutter and Cutting Data tabs."),
            tr("Click Close."),
        ],
        "tips": [
            tr("Sample tools are read-only: Copy To Local to change one."),
        ],
        "picture": "cam_tool_library.png",
    },
}
