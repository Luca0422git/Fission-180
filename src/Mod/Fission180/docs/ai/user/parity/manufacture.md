<!-- A copy of docs/fission180/parity/manufacture.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: MANUFACTURE workspace, milling (wave 7, builder cam)

Fusion's Manufacture workspace for 3-axis milling, built on FreeCAD 1.1.4's CAM engine
(`Mod/CAM`: `Path.Main.Job`, `Path.Op.*`, `Path.Dressup.*`, `Path.Post.*`) the way Simulation
is built on FEM: the person sees Fusion's workspace, names and dialogs, never FreeCAD's CAM
workbench. In scope since 2026-11-11 (Luca; the book's chapter 11, Wooden Longboard and
Electric Guitar). Code: `fission180/manufacture*.py`; tests: `test_manufacture_core.py` (51),
golden `cam_*.json` (2), scenarios `book_cam_*.py` (4); leads with tabs, G41 / G42 and the
rest stock: `test_manufacture_leads.py`, `headless/manufacture_leads_check.py` (real FreeCAD,
run by `test_manufacture_leads_freecad.py`), scenario `cam_contour_tabs_comp.py`.

Source tags: **A** = Autodesk Fusion help (found by search, read through search excerpts:
WebFetch cannot reach hosts from the sandbox), **F** = Autodesk forum, **T** = tutorial,
**B** = the book as the parity report quotes it, **G** = guess (from memory of Fusion, or
Fission 180's choice where the sources are silent).

Sources:
- [A1] Setup tab (milling and cutting) reference, help.autodesk.com/cloudhelp/ENU/Fusion-CAM/files/MFG-REF-SETUP-MILL.htm
- [A2] Stock tab reference, .../MFG-REF-SETUP-STOCK.htm
- [A3] Create a setup, .../MFG-CREATE-SETUP.htm; Setups for manufacturing, .../GUID-AC4E6A7A-6A9A-45F3-9CEE-AC6BA29AB49A.htm
- [A4] Activity 1: Create the setup (tutorials), .../GUID0BDA384D-600F-4DDB-9578-03B72EB7423D.htm
- [A5] Setting Machining Heights reference, .../GUID3EB12C22-C06B-4601-ABFE-7F1ECBABB9CE.htm; Clearance height, .../MFG-REF-CLEARANCE-HEIGHT.htm; Feed height, .../MFG-REF-FEED-HEIGHT.htm
- [A6] 2D Contour reference, .../GUID75B6821B-DE26-4E3B-AF10-4A54131CD9E4.htm; Tabs reference, .../MFG-REF-2D-CONTOUR-TABS.htm
- [A7] 2D Pocket reference, .../GUID67DC60DE-EE42-4BC4-B50D-B28D938D146E.htm; 2D Adaptive Clearing reference, .../GUIDA73542E9-ED9C-4BD9-A87D-3A0ECA8BEB41.htm
- [A8] Drilling Cycles reference, .../MFG-REF-DRILLING-CYCLES.htm; Generate a Drill toolpath, .../LP-STEP-IRONSTRATEGY_DRILL.htm
- [A9] Workflow: Milling, .../MFG-OVERVIEW-MILLING-WORKFLOW.htm; Milling overview, .../MFG-MILLING-OVERVIEW.htm
- [F1] forums.autodesk.com: "Origin Model Box Point is at TopCenter instead of BottomLeft" (the default box point is the top centre)
- [F2] forums.autodesk.com: 2D Contour tab positioning threads (by distance works per segment; manual points fail on splines)
- [F3] forums.autodesk.com: "Z raises up, nobody asked it to" (Top, Retract and Clearance offsets stack)
- [T1] medium.com/@arstein "Creating setups", "Overview of cutting operations and common settings"

## Behaviour

### The workspace

| # | Fusion behaviour | Fission 180 | Src |
|---|---|---|---|
| W1 | Manufacture is a workspace of the workspace switcher; the MILLING tab has SETUP, 2D, 3D, DRILLING, MULTI-AXIS, MODIFY, ACTIONS, INSPECT, MANAGE, SELECT; other tabs TURNING, ADDITIVE, INSPECTION, FABRICATION | "Manufacture" in the workspace menu; MILLING tab with SETUP, 2D, 3D, DRILLING, ACTIONS, MANAGE, INSPECT, SELECT. MULTI-AXIS, MODIFY and the other tabs are left out (FreeCAD has no 4/5-axis, lathe or additive engine) | A9 |
| W2 | No design timeline in Manufacture; the browser shows Setups with their operations in order | Same (the timeline is hidden as in Simulation; the browser shows Document Settings, Named Views, Setups) | G |
| W3 | An operation shows its state: valid toolpath, out of date (needs regenerating), error, suppressed; Generate rebuilds | Same: yellow row "Needs regenerating", red row with the reason as its tool tip, struck through when suppressed, "(generating...)" while FreeCAD's engine works | G |
| W4 | Right-click: Edit, Generate, Suppress, Duplicate, Delete, Simulate, Post Process, Setup Sheet... | Setup: Edit, Generate, Simulate, Post Process, Setup Sheet, Suppress, Duplicate, Rename, Delete. Operation: Edit, Generate, Simulate, Post Process, Suppress, Duplicate, Move Up, Move Down, Rename, Delete. Setups folder: New Setup, Generate All. Double-click edits | G |
| W5 | Picking an operation draws its toolpath: blue cutting moves, yellow rapids, green lead-in / lead-out and ramps, red plunges | Same colours. FreeCAD's engine does not mark lead-ins: every cutting move that also changes height (ramp, helix, lead arc that goes down) is green, a straight plunge red | G |
| W6 | Switching workspace never changes the design | Same: setups and operations are objects of their own, not timeline steps; the modelling keys (E, Q, F, Delete...) are off in Manufacture; scenarios check the body's volume throughout | G |
| W7 | Toolpaths are generated in the background with progress | Same: FreeCAD's CAM runs in a command-line FreeCAD of its own (`manufacture.Run`); the window stays usable | G |
| W8 | The part is changed after the toolpaths were made: setups and operations keep what was picked, and need regenerating | Same since track A (2026-12-23): the faces, edges and corners an operation or a setup stands on are kept as a step's are (`picks.OUTSIDE`), also behind a Press Pull, which numbers its faces anew: a contour round a hole was silently on the plate's straight edge after a hole was added to the first sketch. One that is gone is said ("1 of the picks is gone"), never another one (`outside_picks_check.py`) | G |

### Setup (SETUP > New Setup)

| # | Fusion behaviour | Fission 180 | Src |
|---|---|---|---|
| S1 | Tabs Setup, Stock, Post Process | Same | A1 A2 |
| S2 | Operation Type: Milling, Turning or mill/turn, Cutting, Additive | Milling; the others listed greyed with why | A1 |
| S3 | Model: the bodies to machine (default: the whole design) | Same (none picked = every solid body; click bodies to pick some) | A1 |
| S4 | WCS Orientation: Model orientation; Select Z axis/plane & X axis; Select Z axis/plane & Y axis; Select X & Y axes; Flip for each axis | Same four modes; a planar face gives its normal, a round face its axis, a straight edge its direction; Flip Z, Flip X. Any orientation works (the model is turned into the setup's coordinates before FreeCAD sees it) | A1 A4 T1 |
| S5 | WCS Origin: Model origin, Selected point, Stock box point, Model box point; the box points are white dots to click, the default is the stock's top centre | Same; the 27 dots are drawn on the box and clicked (or chosen in three drop-downs: Left / Middle / Right...) | A1 A4 F1 |
| S6 | The triad (X red, Y green, Z blue) and the see-through stock are shown on the model | Same, also while the dialog is open (they follow every change) | A4 |
| S7 | Stock modes: Fixed size box, Relative size box, Fixed / Relative size cylinder, Fixed size tube, From solid, From preceding setup | Relative size box, Fixed size box, From solid, From preceding setup (what the preceding setup's operations leave, from its simulation, as it lies now; its whole block while its toolpaths are not all up to date, and the setup says so), Relative size cylinder (round the model: as far as it reaches from the middle of its box, plus the Side Offset; Top and Bottom Offsets) and Fixed size cylinder (Diameter, Height, placed in Z as the fixed box), and Fixed size tube (Diameter, Inner Diameter, Height: the setup warns when the model reaches into its bore), along the setup's Z, X or Y (Axis; Top / Bottom Offsets past the + / - end, the Height its length, placed along that axis as the fixed box). FreeCAD's engine and Simulate get the round solid itself (Simulate from above: under a round stock lying down counts as material); a Face still clears its square box | A2 |
| S8 | Relative size box: No additional stock / Add stock to sides and top-bottom / Add stock to all sides; offsets may be negative; Round Up to Nearest | Same three modes (side, top, bottom; or six offsets); Round Up grows the sides evenly and the top. Defaults 1 mm side, 1 mm top, 0 bottom (G: Fusion's own defaults vary with its version). A stock that leaves the model outside warns where; offsets that leave no stock are refused | A2 |
| S9 | Fixed size box: width, depth, height and the model's position per axis (offset from a side, or centre) | Same | A2 G |
| S10 | Post Process tab: program name/number, comment, WCS offset | Same (WCS offset 1..6 = G54..G59 in the posted program) | A1 G |

### Operations

Every operation has Fusion's five tabs: Tool, Geometry, Heights, Passes, Linking. OK generates
the toolpath (in the background) and draws it.

| # | Fusion behaviour | Fission 180 | Src |
|---|---|---|---|
| O1 | Tool tab: Select opens the Tool Library; coolant; feed and speed (spindle speed, surface speed, cutting / lead-in / ramp / plunge feedrate, feed per tooth), filled from the tool | Same; surface speed and feed per tooth are shown, derived | A7 G |
| O2 | Geometry: pick contours / pocket faces / hole faces; a click on an edge takes the connected chain | Faces and edges of the setup's bodies; a click on an edge takes the whole closed loop at its height (the boundary of the flat face it bounds); a click on a picked element drops it | A6 G |
| O3 | 2D Contour picks its side by itself (outside an outer contour, inside a hole or pocket); the arrow flips it | The side is found by testing where the model has material next to the loop; "Machine the Other Side" flips it | A6 G |
| O4 | Tabs (2D Contour): rectangular or triangular, width, height, positioning by distance or by number, or at points | Shape, width, height, By distance / Number of tabs. Tabs at clicked points: not built | A6 F2 |
| O5 | Heights: Clearance, Retract, Feed, Top, Bottom, each From a reference (Retract height, Feed height, Top height, Model top, Stock top, Model bottom, Stock bottom, Selected contour(s), Origin (absolute)) plus an offset; drawn as coloured planes | Same references plus Hole top / Hole bottom for hole operations; five coloured planes over the stock and the Z of each beside its row. Defaults: Clearance = Retract + 10, Retract = Stock top + 5, Feed = Top + 5, Top = Stock top, Bottom = Selected contour(s) (Face: Model top; 3D: Model bottom; holes: Hole top / Hole bottom). Out of order (e.g. Retract below Feed) is refused with which and what to do. Dragging a plane in the canvas: not built | A5 F3 |
| O6 | Passes: tolerance, sideways compensation (left = climb / right = conventional), compensation type (in computer / in control / wear / inverse wear / off), stepover or optimal load, Multiple Depths with maximum roughing stepdown, finishing passes, Stock to Leave (radial, axial) | Same fields per strategy. 2D Contour: all five compensation types; In control, Wear and Inverse wear write G41 / G42 with the D register (the tool's number) on the linear lead-in and G40 on the linear lead-out (below). Tolerance is kept but FreeCAD's engine has its own fixed accuracy | A6 A7 G |
| O7 | Linking: lead-in / lead-out with radius, sweep and linear distance, entry positions, ramp type (plunge, helix, profile, zig-zag...), ramping angle, helical ramp diameter, stay-down | Lead-In, Lead-Out, Lead Radius, Lead Sweep, Linear Lead-In Distance, Entry Positions (2D Contour; the lead-out mirrors the lead-in), Ramp Type (Plunge, Helix, Profile, Zig-zag), Ramping Angle, Helical Ramp Diameter, Keep Tool Down | A6 A7 G |
| O8 | Drill: cycle types (drilling - rapid out, counterboring - dwell and rapid out, chip breaking - partial retract, deep drilling - full retract, tapping, reaming, boring...), pecking depth, dwell, Drill Tip Through Bottom with Break-Through Depth, Select Same Diameter | The first four cycles (G81, G82, G73, G83) and Reaming (G85, FreeCAD's feedRetractEnabled: fed back out to R); Tapping with a tap (the Tool Library's new Tap type: Pitch, Thread, Hand; the editor's Suggest gives it the spindle speed and speed x pitch) through FreeCAD's Tapping (G84; a left-hand tap G74 with the spindle reversed, M4), its feed one pitch a turn (Fission 180 writes speed x pitch onto the cycle after the engine: FreeCAD puts the tool controller's feed there; FreeCAD's Fanuc post multiplies a G84's F by S itself, so it gets the pitch; it writes Fanuc's rigid tapping, M29 S, before the cycle). Tapping is posted for Fanuc, Centroid and LinuxCNC only: LinuxCNC has no G84, so Fission 180 writes its rigid tapping G33.1 Z K (`tap_to_g331`; FreeCAD's post leaves out K, which is put back after it, `fix_g331`); Grbl, Marlin, Smoothieware and RepRapFirmware cannot keep the feed with the spindle (no plain-move version is safe) and FreeCAD's Mach3 / Mach4 and Masso G3 posts have no tapping of their own (they pass G84 on as it comes; their controllers' tapping could not be confirmed from that): refused with the reason. The checker reads G84 / G74 (fed in and back out; the feed over the spindle speed must be a tap's pitch, 0.1 to 7 mm; G84 with the spindle reversed or G74 with it forward is a problem), M29 (the spindle on for rigid tapping) and G33.1 (a pitch K). Boring (no G89, dwell then feed out, in FreeCAD's drilling) greyed with why. For Grbl, Marlin, Smoothieware and RepRapFirmware, which have no G73 / G85 (FreeCAD's Grbl and Marlin posts turn only G81 - G83 into moves), Fission 180 writes those two as plain G0 / G1 moves before the post (`manufacture_core.expand_cycles`: before, a chip-breaking G73 reached Grbl as is). Select Same Diameter adds every hole of that size. Holes of different depths are drilled each to its own bottom | A8 |

### Tool Library, Simulate, Post Process, Setup Sheet

| # | Fusion behaviour | Fission 180 | Src |
|---|---|---|---|
| T1 | Tool Library: Documents, Local, Fusion Library (vendor tools), Cloud; a table of tools with filters; New Tool, Edit, Copy, Delete; libraries made, renamed, deleted, imported and exported | Document (the tools the design's operations use), Local (the person's own, more can be made, renamed, deleted; Export writes any library's tools to a file of Fission 180's own, Import makes a new library of your own from one, from a FreeCAD .fctl library or a .fctb tool), Fission 180 Samples Metric / Inch (50 + 33 tools, read only: end mills, drills, chamfer and face mills, and taps: ISO metric coarse M3 to M12, UNC #6-32 to 1/2-13). No Autodesk or vendor data: the samples are generated from standard sizes with formula cutting data. Each sample but the face mills sits in an ER collet chuck by its shank (ER11 up to 7 mm, ER16 10, ER20 13, ER25 16, ER32 20, ER40 26; nut 19 / 28 / 34 / 42 / 50 / 63 mm; gripped over 80 % of the collet's length: `manufacture_core.ER_HOLDERS`, assumed typical values, not one maker's), so Simulate checks its holder | G |
| T2 | Tool editor tabs: General, Cutter, Shaft, Holder, Cutting Data, Post Processor | General, Cutter (with the shaft), Holder, Cutting Data (with Suggest), Post Processor (the number) | G |
| T3 | Simulate: play, step, speed, stock shown, tool shown, statistics (machining time, distance), collisions | Player with Play / Pause, Next Move, To End, Restart, a speed and a position slider; the stock is cut as a height field; machining time, cutting and rapid distance, volume removed; every rapid move into material is listed, and every move during which the shoulder above the flutes, the shaft or the holder is in material (`manufacture_sim.tool_parts`: the cutter's diameter up to the Shoulder Length, the Shaft Diameter up to the Length Below Holder, the holder's diameter above it; a holder without a diameter is not checked; a part only touching a wall beside it, within half a grid cell, is not counted). Clamps and the machine are not checked | G |
| T4 | Post Process: post, output folder, program name / number, comment, unit, Open NC file in editor | Same fields, with Split File and Safe Retracts (in Fusion: settings of the post); nine posts (below). The written file is read back by a checker and the result shown. Two different cutters with one tool number in the program are not posted (the machine would cut one's toolpath with the other: `manufacture_core.tool_number_clashes`); the refusal names both and their operations | G |
| T5 | Setup Sheet: HTML with tools, operations, times, stock | Same | G |
| T6 | NC Program (Autodesk Help: "NC Programs"): a browser object under NC Programs; Settings (name / number, comment, post, unit, output folder, file name) and Operations (operations of one or more setups); one file, each operation in its setup's work offset; edited and posted again | ACTIONS > NC Program and the browser's NC Programs folder (Edit, Post, Rename, Delete; double-click edits): the same Settings and an Operations tab of ticked operations from every setup; OK keeps it, Post keeps it and writes its file, checked as Post Process's. Each setup's operations run in its WCS Offset (G54...: FreeCAD's post puts the job's offset before every operation, so a later setup's own offset is the first line of each of its operations); where a setup has the same offset as the one before it the program stops there (M0, with a comment to set up the part: Fission 180's choice, so a turned part is never cut as if it had not been turned). Suppressed operations and setups are left out, deleted ones simply drop out; two cutters with one tool number are refused | G |

## Mapping onto FreeCAD's CAM

How it is kept: a setup and each operation are `App::FeaturePython` objects of Fission 180's own
(JSON options, picks as links to the bodies' faces and edges). Nothing of FreeCAD's CAM is
stored in the design. **Generate** writes the model (turned and moved into the setup's
coordinates, as BREP) and a job description to a temporary folder; `manufacture_engine.py`
builds a FreeCAD Job there, makes FreeCAD's operations and dress-ups, and returns each
toolpath as G-code (FreeCAD's units: mm, mm/s), which is kept on the operation with a
fingerprint of the model, the setup and the options.

| Fusion operation | FreeCAD | Notes |
|---|---|---|
| Face | `Path.Op.MillFace` (BoundaryShape Stock, ZigZag or Line) on the model's top faces | The tool's middle runs out to the stock's edge, as Fusion's passes do: ExtraOffset = the tool's radius + Pass Extension (FreeCAD keeps the whole tool inside the outline; with the edge only reaching the stock's edge its corners stayed uncut over the part, and a face mill as wide as the stock gave no toolpath: found by the beginner's run through, 2026-12-18). Saved Face toolpaths need regenerating |
| 2D Adaptive Clearing | `Path.Op.Adaptive` (Clearing, Inside) | Optimal Load = StepOver %; Keep Tool Down off = KeepToolDownRatio 0 (every link retracts) |
| 2D Pocket | `Path.Op.PocketShape` (Offset pattern) for the rounds, Fission 180's own ways between them (`manufacture_pocket.link`) | Down once a depth on a helix that fits (else along the round), sideways to the next round out; with Keep Tool Down off it lifts between rounds and goes down again where the depth is cut already. FreeCAD's ramp went down along every round: a 50 x 40 mm tray took 184 s, now 86 s |
| 2D Contour (closed) | `Path.Op.Profile` + `Dressup.Tags` (tabs) + Fission 180's leads and ramps | One Profile per loop, each with its side |
| Slot | `Path.Op.Slot` | FreeCAD's Slot reads only its first two picks (one: along it; two: from the middle of one to the other) and drops the rest: each pick is made its own Slot part, along it (before: four edges of a loop gave one diagonal cut; 2026-12-21 hunt) |
| Trace; Engrave with V-Carve off | `Path.Op.Engrave` | The tool's centre follows the picked curves at the Bottom Height |
| Engrave | Fission 180's own (`manufacture_vcarve`, on FreeCAD's Voronoi diagram) | Fusion's Engrave: the areas inside closed outlines carved with a chamfer mill (any angle, a flat tip too), the V's sides ending on the outline (within 0.015 mm, checked point by point), up to the surface in sharp corners, Multiple Depths in steps. A stroke wider than the tool cuts at the Bottom Height is followed at that depth inside its outline and its middle left, with a warning. FreeCAD's own Vcarve cuts only the middle line of such a stroke, and reads the depth only at the ends of each piece |
| 2D Chamfer | `Path.Op.Deburr` | Width and tip offset; FreeCAD works the depth out itself. Deburr reads the chamfer mill's `CuttingEdgeAngle` as the whole angle between its sides; Fission 180's Taper angle is one side's (as Fusion's): it gives FreeCAD twice that (before: a 90 degree mill driven as a 45 degree one, 0.7 mm too deep: the 2026-12-21 hunt). An inside corner (a pocket's floor, a step's foot) is refused with why: it cut into the wall (`manufacture._check_chamfer_edges`) |
| Bore, Circular | `Path.Op.Helix` on a circular edge of each hole | Pitch = StepDown; a tool as wide as the hole is refused before FreeCAD is asked. FreeCAD's Helix goes down to the hole's top and across to the helix's start at rapid speed: under the default 1 mm of stock above the part that was a rapid move into material (found by the beginner's run through, 2026-12-18). Below the Feed Height those moves are fed (`manufacture_core.feeds_below`), as Fusion feeds down from there; saved toolpaths need regenerating |
| Drill | `Path.Op.Drilling` with `Locations` (one FreeCAD operation per depth group) | G81 / G82 / G73 / G83. The cycle's R plane (and FreeCAD's Safe Height) is the Feed Height, or 1 mm over the stock when the Feed Height is inside it (a hole lower than the part's top, under stock: `manufacture_core.drill_start`, with a warning); FreeCAD's Tapping rapids to 3 mm over the hole whatever its heights: lifted (`lift_rapids`). A drill wider than the hole, a spot drill past its point in a narrower hole, and a blind hole that opens on the other side of the part are refused with why (2026-12-21 hunt) |
| 3D Adaptive Clearing | `Path.Op.Adaptive` with ModelAwareExperiment | FreeCAD marks it experimental: the dialog and the browser say so and point at Simulate (`manufacture_core.EXPERIMENTAL`). FreeCAD's gives no toolpath at all, not even for a pocket in the part, while the stock is less than about a sixth of the tool wider than the part (the flipped second setup of a part whose sides the first one finished: found by the beginner's run through, 2026-12-18); while it computes it is given a box half the tool plus 1 mm wider than the part (`manufacture_engine._wide_scan`, as 3D Contour), the real stock is put back for Simulate |
| 3D Pocket Clearing | `Path.Op.Pocket` | |
| 3D Parallel | `Path.Op.Surface` (OpenCAMLib, in the AppImage as `opencamlib`) | FreeCAD's drop cutter finds the tool's height every Sample Interval and cuts straight from one to the next: beside a pocket that straight line went down through the top of the wall (4 to 6 mm into a 60 x 40 block's wall with the sample 6 mm mills: found by the beginner's run through, 2026-12-18). A cut between two samples that is very steep, or much steeper than the cuts round it, stays at the higher of its two heights (across, then down; up, then across: `manufacture_core.wall_steps`); smooth slopes and the long cuts FreeCAD makes of a flat slope are kept. Saved Parallel toolpaths need regenerating. The Sample Interval is d / 12, at most 0.5 mm (`manufacture_core.parallel_sample`): at d / 6 a flat or bull nose mill crossing a dish's sharp rim cut up to 0.1 mm into it (2026-12-21 hunt) |
| 3D Contour | `Path.Op.Waterline` (OCL Dropcutter, BoundBox Stock, LayerMode Multi-pass with Multiple Depths) | The engine scans 1.5 x the tool's diameter + 2 mm round the part where the stock is narrower (`waterline_margin`; for its computing only, the stock put back after); grid step = the tool's diameter / 24, 0.1 to 0.5 mm (`waterline_sample`): then every point is moved onto the wall, within the Tolerance |
| Thread | `Path.Op.ThreadMilling` with a custom thread (one FreeCAD operation per diameter and depth) | Fission 180 works out the thread itself (`manufacture_thread`: the size table of the Thread tool, or a custom pitch and Pitch Diameter Offset) and hands FreeCAD the diameters that give it. Reason: for a boss FreeCAD allows for the tool tip's width the wrong way round (it takes it off the radius instead of adding it), so an M10 x 1.5 cut with a tip 0.06 mm wide came 0.104 mm too deep. Passes take equal areas. Right hand and climb in a hole: up and counterclockwise. Under the Feed Height the rapid moves beside the thread are fed, as for Bore. The thread must be reached: neck, tooth depth, pitch and tool width are checked first, with the reason |
| Scallop, Pencil, Spiral, Radial | Fission 180's own (`manufacture_surface` on `manufacture_drop`; numpy only) | FreeCAD's engine has no such strategies. `manufacture_drop` works out exactly how low a flat, bull nose or ball end mill can stand over every place (its rim, corner round and flat against the part's facets, edges and corners); the paths lie on that, within the Tolerance. **Radial**: passes from the Center Point, an Angular Step apart, between the Inner and the Outer Limit. **Spiral**: one spiral round the Center Point. **Scallop**: rings the same distance apart along the surface (measured over a net of tip positions, down walls too, closer in hollow faces), so the ridges stay under the Cusp Height (plus the Tolerance) everywhere; a strip in the middle wider than 0.8 of the Stepover gets a pass of its own. **Pencil**: where the tool touches two sides more than the Bitangency Angle apart; Overthickness looks with a thicker tool. All take the Machining Boundary, Stock to Leave, the Top and Bottom Height and Rest Machining, and go from pass to pass over the surface where the next one is within the tool's diameter. Without a boundary they stay over the part: its outer upright sides are 3D Contour's |

| Fusion option | FreeCAD property |
|---|---|
| Retract Height | ClearanceHeight (FreeCAD's travel height between cuts) |
| Feed Height | SafeHeight (where rapid turns into feed); Drill: RetractHeight (the R plane) |
| Clearance Height | no property: a rapid to it is added at the start and the end of the toolpath |
| Top / Bottom Height | StartDepth / FinalDepth (+ axial stock to leave) |
| Multiple Depths, Maximum Stepdown | StepDown (off: one step of the whole depth) |
| Stepover / Optimal Load | StepOver (% of the tool's diameter) |
| Sideways compensation | Profile: Direction CW (climb outside, conventional inside) / CCW; others: CutMode |
| Radial / Axial Stock to Leave | OffsetExtra, ExtraOffset, StockToLeave / FinalDepth raised |
| Tabs | Tags dress-up: Width, Height, Angle 90 (rectangular) or 45 (triangular), `generateTags(count)` |
| Lead-In / Lead-Out | 2D Contour with Ramp Type Plunge: Fission 180's own, on the finished path (`manufacture_leads`, tabs or not); with a ramp: the LeadInOut dress-up (Arc, RadiusIn / RadiusOut) |
| Compensation In control / Wear / Inverse wear | Profile with UseComp (the tool's centre, kept as the toolpath); `manufacture_leads` writes the program for the machine beside it: In control the part's own contour (the centre path moved back by the tool's radius, corners sharp again, checked against the centre path), Wear the centre path; G41 / G42 D<tool number> on the linear lead-in, G40 on the linear lead-out |
| Ramp Type | Fission 180's own (`manufacture_pocket`: along the path, there and back at the Ramping Angle; 2D Contour with leads: `manufacture_leads.ramp_moves`; also for Slot and Trace). FreeCAD's RampEntry went down a circle at 45 degrees whatever the angle, and never ended on a round Trace. Adaptive: HelixAngle, HelixDiameterLimit |
| Spindle speed, feedrates | a tool controller per operation: SpindleSpeed, HorizFeed, VertFeed |
| Tool | a FreeCAD tool bit made from the tool's `.fctb` content (endmill, ballend, bullnose, chamfer, drill shapes) |

Posts (FreeCAD's, by machine dialect): Grbl, LinuxCNC (EMC2), Mach3 / Mach4 Mill, Fanuc,
Marlin, Centroid, Smoothieware, RepRapFirmware (Duet), Masso G3. Each was run on a contour
and a drilling operation and read back by `manufacture_core.check_gcode` (2026-11-11).
FreeCAD 1.1.4's post processing keeps the job of every post in one list (its fixtures'
`_TempObject.InList`, a list of the class): a second program posted in the same FreeCAD
made the Fanuc post fail ("Cannot access attribute 'Proxy' of deleted object"); the engine
gives it a fresh list before each post (`manufacture_engine._fresh_fixtures`).
FreeCAD's Grbl and Marlin posts write a tool change as a comment only (`( M6 T2 )`): Fission 180
makes each change after the first a stop (M5, what to put in, M0; the post's M3 follows:
`manufacture_core.tool_change_stops`). FreeCAD's Marlin and RepRapFirmware posts write mm only
and stop with argparse's SystemExit on `--inches` (in Fission 180's own process that ended the
program): inches are refused with why (`units_refusal`), and the engine reports a post that
exits as an error (2026-12-21 hunt).
What the posts leave out is put right in `manufacture_post` (Grbl, LinuxCNC, Mach3 and Marlin
read line by line for two jobs each, 2026-12-22: `headless/manufacture_post_check.py`):
coolant (M7 / M8 / M9: it was never written), G94 and G91.1 at the start (a Mach3 set to absolute
arc centres), G64 P 0.025 mm for LinuxCNC (it rounds corners off at speed without), the tool up
before the spindle starts, sideways to an operation's beginning at the Clearance Height (it was
the Retract Height), Marlin's comments after ";" and a feed on its rapid moves (it has no other:
they ran at the last cutting feed), M5 before the stop between two setups, arcs too short for
the program's decimals as straight lines (they would be whole circles), and a header with each
tool and its lowest Z. **Split File** (one file for each tool; the setting is in Autodesk's Grbl
post) and **Safe Retracts** (Clearance Height, G28, G53) are in Post Process and NC Program.
Fusion's own posts could not be opened from here: their exact lines are not compared.
Left out, with what happened: heidenhain (fails inside FreeCAD 1.1.4: it looks for
`Path.Op.ProfileEdges`, which is gone), dynapath and generic (write an empty program),
snapmaker (ends FreeCAD without a program), opensbp (refuses a second tool), uccnc and
estlcam (never state the units).

The G-code checker (Fission 180's own, `check_gcode`): the units are stated (G20 / G21) before
the first move and are the ones asked for; the spindle is on with a speed before the first
cutting move; a feedrate is set before cutting; no sideways rapid below the top of the stock
(with Keep Tool Down a note, not a problem); nothing below the lowest height of the
toolpaths; every move inside the toolpaths' box; the spindle is stopped at the end; a missing
M2 / M30 is a note. Moves in machine coordinates (G28, G53) and incremental moves (G91) are
not followed.

## What cannot be mapped, and known gaps

- **3D Contour's accuracy**: FreeCAD's Waterline finds the walls on a grid of drop-cutter
  points, so its passes stand up to one grid step (0.1 to 0.5 mm: the tool's diameter / 24)
  outside the walls, never inside; Fusion's stay within the Tolerance. A finer grid costs
  time (0.1 mm: 2.4 s on a 60 x 40 block, 7 s round a 40 mm boss). For exact straight walls,
  finish with 2D Contour. Before 0.1.0-beta.4.0.3 it found no wall at all when the stock
  stood less than about a tool's diameter + 1 mm off the part (FreeCAD scans only inside the
  stock's outline), left up to 1 mm, and cut the whole wall in one pass at the bottom
  (LayerMode was left at FreeCAD's Single-pass); such toolpaths in saved designs say they
  need regenerating (`manufacture.KIND_VERSIONS`). FreeCAD 1.1.4's other algorithm,
  Experimental, stops with a TypeError ("object of type 'Part.Compound' has no len()").

- **Lead-ins with tabs** (the patch after 0.1.0-beta.4.5.0): FreeCAD's tabs find no contour
  in a path that already has lead-ins, and its lead-ins put on a path with tabs retract at
  every tab. So with Ramp Type Plunge (2D Contour's default) Fission 180 adds the leads itself
  on FreeCAD's finished path (`manufacture_leads.add_leads`), tabs or not: every depth pass
  (one closed loop, its tabs climbed over as FreeCAD made them) starts in the middle of its
  longest straight move, or where the person clicked (Entry Positions on the Linking tab:
  a click on the contour, kept as `linking.entry_points` in design coordinates; the pass
  starts at the place of the loop at its depth nearest the click, within the tool's radius
  + radial stock + 2 mm; a click more than 1 mm off the picked contour is refused, as tab
  points are; on a tab the pass starts at the tab's end), comes
  in along the Linear Lead-In Distance and the lead arc (Lead Radius over the Lead Sweep,
  tangent to the contour, on the side away from the part) at the Lead-In Feedrate, and leaves
  the same way mirrored at the cutting feed; between passes the tool lifts to the Feed Height
  and comes down again at the lead's start: at rapid speed to 0.5 mm above the depth the
  pass before cut at that very place (`RAPID_GAP`; only where a pass before started at the
  same place: a finishing pass, which starts elsewhere, feeds down), then at the Plunge
  Feedrate (or by the ramp). Fusion goes over
  a tab without leaving the contour, as here. A lead that does not fit (a hole smaller than
  it) is halved until it fits, or left out with a warning. A ramp (Helix, Profile,
  Zig-zag) goes down at the lead's start, before the lead (`manufacture_leads.ramp_moves`):
  a helix of the Helical Ramp Diameter beside the lead, or back and forth over the tool's
  diameter along the straight lead (Profile and Zig-zag alike: G, there is no contour there
  to follow), from the Top Height (or just above the cut before) at the Ramping Angle and
  the Ramp Feedrate; made smaller to fit, or straight down with a warning. With tabs too.
  A contour with no lead and no compensation in the control ramps along the contour
  (`manufacture_pocket.ramped`). Saved 2D Contour toolpaths need regenerating (`KIND_VERSIONS`).
- **Compensation In control / Wear / Inverse wear** (G41 / G42, same patch): Fusion's
  meanings (A, Compensation type: "In control" outputs the part's contour and the controller
  offsets by the tool's radius; "Wear" outputs the compensated path and the controller
  offsets by the wear only; "Inverse wear" the same with G41 / G42 swapped). The toolpath
  kept for the picture, Simulate and the statistics is always the tool's centre; the program
  for the machine is kept beside it (`Fission180CamProgram`) and is what Post Process sends.
  G41 when the tool works left of the path (climb), G42 right; D = the tool's number (G:
  Fusion's default diameter offset register). The machine turns compensation on along a
  straight move and off along one, so they need Lead-In and Lead-Out, a Linear Lead-In
  Distance of at least the tool's radius (default: the diameter) and, In control, a Lead
  Radius larger than the tool's radius (default: the diameter; the machine's own arc is
  the radius smaller). Each finishing pass (FreeCAD makes each its own loop) gets its own
  lead-in with G41 / G42 and lead-out with G40; In control its program is that pass's
  contour, the finishing stepover off the part. A ramp is done before the lead-in, while
  compensation is still off (the machine never ramps with it on). In control is checked when it
  is made: every point of the centre path must be the tool's radius from the program's
  contour and no point of the contour nearer (else an error, "use In computer"); a sharp
  corner beside a curve is refused the same way. Posts: FreeCAD's posts write the G41 / G42
  / G40 word as the line's command (the G1 is lost) and some drop the D word:
  `manufacture_leads.fix_posted` puts the G1 back and adds D from the tool in the spindle;
  LinuxCNC, Mach3 / Mach4 and Fanuc keep the D themselves (checked 2026-12-17) and are the
  ones offered; Grbl, Marlin, Smoothieware and RepRapFirmware have no cutter compensation
  and FreeCAD's Centroid and Masso G3 posts drop the D: they are refused with the reason.
  The checker reads it as a controller: G41 / G42 with a D register on a G1 move in X / Y,
  no rapid move, drilling cycle, tool change or program end while it is on, G40 on a G1
  move, never left on.
- **Tolerance** (workspaces-2): reaches the engine where FreeCAD has an accuracy to set:
  Face, 2D Pocket, 2D Contour and Pocket Clearing through `Path.Area`'s default accuracy and
  deflection (a third of the Tolerance each: measured on a contour around an ellipse, the
  toolpath is up to 2.35 times the accuracy away from the true path) and the job's
  `GeometryTolerance`; the two Adaptive operations through their `Tolerance` property (their
  default is 0.1 mm, Fusion's roughing default (G) and FreeCAD's own); Parallel and Contour
  through `LinearDeflection`. Slot, Trace, Engrave, 2D Chamfer, Bore and Circular follow the
  picked edges and circles exactly: their Tolerance field is greyed with that reason. A
  value outside 0.001 to 1 mm is refused. **Smoothing** is not built.
- **Lead-In Feedrate** (workspaces-2): FreeCAD's lead-in dress-up has no feed of its own and
  cuts the lead at the cutting feed. The engine now returns the path as it was before the
  leads were added; `manufacture_core.with_feeds` finds the lead-in moves (the sideways
  cutting moves that start at a place the path without leads never visits) and writes the
  Lead-In Feedrate onto them. A lead-out keeps the cutting feed (Fusion has a Lead-Out
  Feedrate field of its own, which defaults to the cutting feed: A; not built). The field is
  greyed when the operation has no lead-in (not a 2D Contour, Lead-In off, or tabs on).
- **Ramp Feedrate** (workspaces-2): Fission 180's ramps (2D Pocket, Pocket Clearing, 2D Contour,
  Slot, Trace with Ramp Type Helix / Profile / Zig-zag) go down at it; FreeCAD's
  Adaptive goes down its helix at the plunge feed and has no property for it, so
  `with_feeds` writes the Ramp Feedrate onto every cutting move that goes down while it moves
  sideways. Greyed where there is no ramp (Ramp Type Plunge, or an operation without one).
  Sources (A, Autodesk's HSM / Fusion CAM help, search excerpts 2026-11-11): Lead-in feedrate
  "Feed used when leading in to a cutting move", Lead-out feedrate "Feed used when leading
  out from a cutting move", Ramp feedrate "Feed used when doing helical ramps into stock",
  Plunge feedrate "Feed used when plunging into stock"; Tolerance "the tolerance used when
  linearizing geometry such as splines and ellipses. The tolerance is taken as the maximum
  chord distance" (help.autodesk.com: Feedrate Reference, About 2D Contour, About 2D Adaptive
  Clearing). The default tolerances (0.01 mm, roughing 0.1 mm) were not found written: G.
- **Feed Height above Retract Height**: FreeCAD has one travel height.
- **Tabs at points** (workspaces-2): Tab Positioning "At points" with a Tab Positions box:
  each click on the model's side or edge is a tab (a click on a tab takes it away, the X
  takes all), a cross marks each while the dialog is open. The point is brought onto the
  toolpath's contour for FreeCAD's tab dress-up (`Positions`); a point more than 1 mm from
  the picked contour is refused with how far off it is, and tabs that overlap are refused.
- **Stock From preceding setup** (workspaces-2; the rest since the patch after
  0.1.0-beta.4.5.0): what the preceding setup's operations leave, as Fusion does (A, Stock
  tab help): that setup's simulation played to the end (`manufacture.rest_stock`), made a
  solid of at most 48 x 48 boxes (`manufacture_sim.rest_boxes`: each cell first takes the
  highest of its neighbours, then each group of cells its highest, heights rounded up to
  0.01 mm: never less material than the simulation left, so FreeCAD's Adaptive never takes
  a place for cleared that is not), turned into the second setup's coordinates. FreeCAD's
  engine gets it as the job's stock; Simulate starts from it seen from above (a slot cut
  right through is open; what the first setup cut from the other side is under material and
  counts as material: three-axis from above cannot see it). While the preceding setup has no
  operation or a toolpath is missing or out of date, its whole block is used and the setup's
  warnings say so. Any change of the first setup's toolpaths or stock makes the second
  setup's toolpaths "need regenerating". The grid is up to 160 cells a side (it was 48 at
  first: 16 % more material than was left on a test block, 5 % now, 0.6 s), each run of cells
  of one height a box, so flat places stay a few big boxes and only the edges of the cuts
  are fine. Seen from above, the simulation cannot know what was already gone underneath:
  the result is cut by the setup's own stock (what the setup before it left, or a stock
  solid), so a third setup sees both the first setup's cuts and the second's.
- **Presets and the machine**: the Tool tab's Preset (Fusion's, which its libraries fill) works
  out speeds, feeds, stepdown and stepover for foam, softwood, hardwood, plywood / MDF, plastics,
  aluminum, brass or steel for any tool (`manufacture_core.STOCK_MATERIALS`; the next tool of the
  job keeps it). Setup > Machine (a kind of machine and its spindle range and fastest feedrate,
  not Fusion's machine library with its kinematics) keeps the speeds of picked tools in reach
  and has an operation that asks for more say so. Presets of one's own, as Fusion's: a tool has any
  number of named sets of cutting data beside its own (`presets` in the tool, `core.add_preset`):
  made, renamed and deleted in the tool editor's Cutting Data tab, or saved from an operation's
  Tool tab (Save...), which keeps them in the tool's library too when that is one of your own.
- **Operation templates** (`manufacture_templates`, `manufacture_templates_ui`): right-click an
  operation (or several picked ones) > Save as Template... keeps tool, heights, passes and linking
  under a name, without what was picked; right-click a setup > New from Template... makes them at
  its end, one undo step. Files: the tool library's folder, Templates/<name>.json. Not built:
  Fusion's Template Library window, shared templates, patterns of operations.
- **Sketch curves and texts as geometry** (Trace, Engrave, 2D Contour, 2D Pocket, 2D Adaptive,
  Slot; `manufacture_curves`): a click on a curve takes its chain, on a letter the whole text; a
  loop in a loop is an island (2D Pocket) or is cut from inside (2D Contour). The curves must lie
  level in the setup. The browser's Models folder (Fusion's) has an eye for every body and
  sketch: a sketch the design used is hidden there. A changed sketch makes its toolpaths out of
  date. 2D Contour along an open sketch line, Trace with Sideways Compensation (Left / Right: the
  tool beside the curve by its radius) and 2D Chamfer on sketch curves are Fission 180's own paths
  (`manufacture_side`): beside the curve, round outside corners on an arc, cut short where the tool
  does not fit. An open line is cut on its left as it was drawn, Machine the Other Side turns to its
  right; climb milling turns the way round, not the side (whether Fusion changes the side for
  conventional milling could not be confirmed). Compensation In Control is for closed contours.
- **Floors open on a side** (`manufacture_regions`): a step's floor grows over its open sides,
  never into a wall, for 2D Pocket and 2D Adaptive (the tool comes in from outside); 2D Contour
  follows its walls from inside. Loops picked at a pocket's rim work as loops at its floor.
- **Roughing and finishing passes** (2D Contour): Roughing Passes (Maximum Stepover, Number of
  Stepovers), Number of Finishing Passes, Finish Only at Final Depth, Repeat Finishing Pass, Use
  Even Stepdowns; 2D Pocket: finishing passes round its walls and islands with a lead-in and
  lead-out of their own (`manufacture_core.wall_passes / pocket_walls`).
- **Rest Machining** (2D Pocket, Geometry tab): the diameter of the tool before; what that tool
  could not reach of the floor is worked out from the floor's outline
  (`manufacture_regions.rest_region`), not from the operations before it. 2D Adaptive and the four
  3D operations (`manufacture_limits.Rest`, on a height field of the part): From Tool (its Diameter
  and Corner Radius: what an ideal pass of it leaves) or, 3D, From Operations Before (the simulation
  of those, and Ignore Less Than, 0.5 mm: a ball end mill's ridges are no rest). The toolpath is
  made whole and cut down to where this tool would take something; made again when an operation
  before it changes.
- **Machining Boundary** (3D Adaptive, Parallel, Contour): None, Bounding Box, Silhouette or
  Selection (flat faces, a closed run of edges, closed sketch curves; one in another is an island),
  Tool Containment (inside, center on it, outside), Additional Offset. Parallel and Contour are cut
  down to it (`manufacture_limits.kept`), 3D Adaptive's engine gets it as the area to clear. Which
  containment Fusion starts with could not be confirmed (Fission 180: center).
- **3D option by option** (2026-12-22, `headless/manufacture_options_check`): Parallel stays under a
  lower Top Height and goes on to the next row without going up; Contour's Climb is climb milling on
  bosses and in pockets (FreeCAD's rounds turn alike whichever side the material is on), and its
  rounds touch the part within the Tolerance (`manufacture_engine._exact_rounds`; FreeCAD's follow
  its grid: up to 0.11 mm off a dome, whatever the Tolerance); both go down at the Plunge Feedrate.
  Adaptive's Keep Tool Down crosses at the cutting feed (FreeCAD's rapid moves began in the last of
  the material); its helix gets narrower where the asked one does not fit (it left such areas out).
- **Dragging the height planes** and **patterns of operations**: not built.
- **Thread** (Fusion's 2D > Thread): one thread mill with one ring of teeth. Stepover (0: every
  pass takes the same amount), Repeat Finishing Pass and Do Multiple Threads (2 to 8 side by
  side: each turn climbs pitch x number, hole by hole, each thread turned on by 360 / number)
  are there. Fission 180's pitch is from one groove to the next; whether Fusion wants the lead
  there could not be confirmed. Simulate shows the groove itself (`manufacture_sim_thread`: the
  wall unrolled, cut by the moves; the part is not drawn meanwhile, its plain hole would cover
  it). Not built: tapered pipe threads (NPT), and thread mills with several rows of teeth that
  go round once.
- **Simulate**: Fission 180's own height-field model, not FreeCAD's simulator. FreeCAD 1.1.4 has
  two: `CAMSimulator` (OpenGL, needs a window of its own, gives no numbers) and the older
  `PathSimulator` (a voxel mesh, can be driven from Python, gives no volume and no collision
  report). The height field gives the removed volume and finds every rapid move into
  material, and every move during which the shoulder, the shaft or the holder is in material
  (checked before the cutter takes it away at each step); it cannot show undercuts
  (three-axis milling from above has none) and does not know clamps or the machine.
- **AI tools** (workspaces-2): `cam_setup`, `cam_operation` (every kind, a tool of a
  library or described by its sizes), `cam_edit`, `cam_delete`, `cam_generate`,
  `cam_simulate` (time, distances, volume removed, every rapid move into the stock),
  `cam_post` (the file and the checker's result), `cam_setups` (the browser as data) and
  `cam_tools` (the Tool Library). They run the same design steps as the golden models and the
  same `manufacture.py` as the dialogs.
- **TURNING, ADDITIVE, INSPECTION, FABRICATION, MULTI-AXIS**: out. FreeCAD 1.1.4 has no lathe
  operations in the AppImage, no 4 / 5-axis strategies, and 3D printing goes through File >
  3D Print.

## FreeCAD facts (what the engine needs)

- `Path.Main.Job.Create`, the stock creators and `PathUtils.findToolController` all use
  `FreeCAD.ActiveDocument`, and FreeCAD's Adaptive runs Qt's events while it computes: inside
  the window the engine would switch the active document under the panels. So with the window
  open it runs in `freecadcmd` (0.5 s to start; the plate's three operations take 1.1 s).
- `findToolController` asks the person when a job has more than one tool controller (an
  unbound variable without a window): `PathUtils.UserInput` is replaced by an object that
  answers with the operation's own controller.
- A new Drilling operation fills its Base with every hole it finds: Base is always set.
- Dress-ups must have "Dressup" in their object names (`Path.Dressup.Utils.baseOp` walks by
  name).
- A property with a setup-sheet expression (StartDepth, StepDown, ClearanceHeight...) is only
  changed after `setExpression(prop, None)`.
- Toolpath feeds are mm/s inside FreeCAD; the posts multiply by 60.
- A body's shape is often a compound: it has no `CenterOfMass` of its own.
- Hidden link properties (`App::PropertyLinkListHidden`) give no `InList` back reference.
