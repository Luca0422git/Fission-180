<!-- A copy of docs/fission180/parity/selection.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: selection (outline 7.14 "Selection")

Built 2026-10-13 on branch `sf/selection`: `src/Mod/Fission180/fission180/selection_core.py`
(the rules and the box maths, no Qt, unit tested) and `selection_ui.py` (the mouse filter on
the 3D view, the box drawn over it, the Select Other list, the filter gate, the commands).
Scenarios with real input: `selection_box`, `selection_dialogs`, `selection_filters`,
`selection_other`, `selection_sketch` (172 checks). Status: **first pass, researched from
Autodesk's pages and forum answers, not yet checked against Luca's Fusion**.

Evidence labels: **Autodesk** (help page or Autodesk blog), **Forum** (an answer on the
Autodesk forums, often by Autodesk staff), **Guess** (nothing found; Fission 180's own choice).

## What Fusion does (the behaviour spec, with sources)

| Behaviour | Evidence |
|---|---|
| Click selects; a click on empty space clears the selection | Autodesk, [Selection in Fusion](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-SELECTION.htm) |
| **Ctrl** (Cmd on a Mac) adds what is not selected and removes what is; **Shift** only adds (a second click never removes) | Autodesk, same page; Autodesk, [Select multiple components](https://www.autodesk.com/products/fusion-360/blog/select-multiple-components-fusion-360-tutorial/) ("hold Ctrl to unselect") |
| **Window selection** (the default, key **1**): drag left to right and only what is entirely inside the box is selected; drag right to left and everything the box crosses or encloses is selected | Autodesk, [Select multiple objects with selection modes](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-SELECTION-MODES.htm) |
| **Freeform selection** (key **2**): an irregular shape drawn by hand; the same direction rule | Autodesk, same page |
| **Paint selection** (key **3**): everything the pointer passes over with the button down; always a "crossing" selection | Autodesk, same page and [3 ways to select an area](https://www.autodesk.com/products/fusion-360/blog/tip-tuesday-3-ways-to-select-an-area-in-fusion-360/) |
| The two boxes look different: a 2014 tip shows the inclusion preview orange and the crossing one yellow; a user compares it to AutoCAD's solid / dashed outline ("Fusion 360 and AutoCAD do both") | Autodesk (2014 blog), Forum (Bambu Lab forum, not Autodesk); the exact current look is **Guess** |
| A box outside a command takes **faces and edges**, not whole bodies and not every vertex (Autodesk limited window selection of vertices for speed); inside Fillet / Chamfer a box picks edges for the command | Forum, [Faces selection](https://forums.autodesk.com/t5/fusion-support/faces-selection/m-p/9629981) (moderator), [Can't select edges with mouse window](https://forums.autodesk.com/t5/fusion-design-validate-document/can-t-select-edges-with-mouse-window/td-p/5887526) (Jeff Strater, Autodesk), [Window selection isn't selecting vertex](https://forums.autodesk.com/t5/fusion-design-validate-document/window-selection-isn-t-selecting-vertex/td-p/8099370) (Autodesk) |
| **Select Other**: press and hold the left button on the model for about a second without moving; a list of everything under the pointer appears, ordered front to back; moving over a row selects (shows) the matching item on the model; a Parents tab lists the body / component the item belongs to | Autodesk, [How to use Select Other](https://www.autodesk.com/products/fusion-360/blog/quick-tip-how-to-use-select-other/); Forum, [How can I hide a face](https://forums.autodesk.com/t5/fusion-360-support/how-can-i-hide-a-face-faces/td-p/7442678) (reaches a face behind a body) |
| **Selection Filters** (Select menu): a checklist of what can be selected: Bodies, Body Faces, Body Edges, Body Vertices, Components, Sketch Curves, Sketch Points, Work Geometry (planes, axes, points), Joint Origins, Canvas, and more; unchecked kinds cannot be selected | Autodesk, [Use selection filters](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-SELECTION-FILTERS.htm) |
| The filters also bite inside commands ("cannot select faces, edges, sketches" with Body priority stuck on) | Forum, [Select Body Priority is stuck ON](https://forums.autodesk.com/t5/fusion-support/select-body-priority-is-stuck-on-cannot-select-faces-edges/td-p/9203674) |
| **Select Through**: when checked, a window or freeform box also takes hidden objects; unchecked, only objects not obscured by others can be selected. People are told to turn it on to reach hidden geometry | Autodesk, same filters page; Forum, [Select Hidden Edge for Fillet](https://forums.autodesk.com/t5/fusion-design-validate-document/select-hidden-edge-for-fillet/m-p/5051132). It starts checked: Autodesk support, "How to select only visible faces in Autodesk Fusion" ("Fusion by default has the select through selection filter enabled"; wave 7, replay-b) |
| **Selection Priority**: Select Body / Face / Edge / Component Priority; one at a time; choosing one checks that filter and unchecks all the others; clicking the active one again removes the filter | Autodesk, [Use selection priority filters](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-SELECTION-PRIORITY-FILTERS.htm) |
| With Body priority a click on a face selects (and a box takes) the whole body | Autodesk, same page |
| With Body priority the whole body lights up under the pointer, also inside a command that takes bodies and for bodies inside components (Luca 2026-10-16: "when using a tool and selection is set to 'body', the whole body should be highlighted when hovering over it. not just the face") | Luca; Autodesk (same page: the priority decides what is picked); the highlight itself **Guess** |
| **Tangent Chain** is an option of Fillet, Chamfer and Press Pull (on by default in Fillet / Chamfer): one edge brings the edges tangent to it | Autodesk, [Tangent chain reference](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-REF-TANGENT-CHAIN.htm) |
| In a sketch, a double-click on a curve selects the connected chain of curves, without a window | Forum / course, [Selecting sketch chained entities](https://origin-www.lynda.com/Fusion-360-tutorials/Selecting-sketch-chained-entities/2810401/2884089-4.html); Forum, [chain select](https://forums.autodesk.com/t5/fusion-360-ideastation-archived/chain-select/idi-p/6717640) ("double clicking a curve that's part of a chain") |
| Esc clears the selection when no command runs (a single Esc inside a command keeps its picks) | Forum, [How to exit orbit without deselecting](https://forums.autodesk.com/t5/fusion-support-forum/how-to-exit-orbit-without-deselecting/m-p/12320285) (Autodesk community manager); outside a command: **Guess** |
| Component Drag (Select menu): a drag on a component moves it; off, a drag draws the box | Autodesk, [Select multiple components](https://www.autodesk.com/products/fusion-360/blog/select-multiple-components-fusion-360-tutorial/) |
| Inside a command only what the command takes can be picked (Fillet: edges and faces, Shell: faces); the pointer picks what the command takes under it, so the corner at the end of a short edge does not stop a Fillet from taking the edge | Autodesk, [Use selection filters](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-SELECTION-FILTERS.htm) (commands restrict what can be selected); the short-edge case is **Guess** (follows from the restriction) |

## What Fission 180 does

| Fusion | Fission 180 |
|---|---|
| Click, Ctrl toggles, Shift adds, empty space clears | FreeCAD's own click (it selects on the release; Ctrl toggles). Shift is Fission 180's: a Shift click on something not selected is handed to FreeCAD as a Ctrl click (adds); on something selected it is swallowed (kept); on empty space it keeps the selection. `selection_box` F, `selection_filters` C |
| Window / crossing box | A press on the model or on empty space followed by a move of more than 5 px draws Fission 180's box over the view (a see-through widget, `RubberBand`): **solid blue** when the drag goes to the right (window), **dashed green** to the left (crossing). The release selects what the box takes (through `Gui.Selection`, so every dialog's observer gets the picks) and never reaches FreeCAD, which would select what is under the pointer. A window takes an element whose every screen point lies inside; a crossing box takes one with a point inside, a boundary piece touched, or the box inside the element's own outline. Faces and edges of visible bodies and loose Part features, curves of visible sketches not being edited; vertices only when faces and edges are filtered off; whole bodies with the Body priority. `selection_box` A-F |
| Freeform (2) and Paint (3) | The same filter: the lasso is the drag's path (points closer than 3 px dropped); paint selects what is under the pointer at every move (a crossing selection), a plain stroke replaces the selection at its first pick and adds from then on. `selection_box` I, J |
| Keys 1 / 2 / 3 | Taken before FreeCAD's own 1 / 2 / 3 (front / top / right view) with a ShortcutOverride, only while no command and no sketch is open (digits are values there). Remembered in `Mod/Fission180/SelectionMode` |
| Modifiers on a box | Plain: replaces; Shift: adds; Ctrl: toggles each element; inside a command a plain box adds (commands collect picks). `selection_box` F, `selection_dialogs` |
| Select Through | On at first, as in Fusion (see above; wave 7, replay-b). Off: an element counts only when the view shows it (FreeCAD's pick at one of its sample points lands on it, or within 0.2 % of the part's size of it). On: hidden faces and edges too; a box inside a command hands the faces the view shows first (`_shown_faces_first`), and Extrude takes from a window only faces in its profiles' plane, never an end (wave 7, fix-6). `selection_box` A, H; `selection_dialogs` B, D, D2; `selection_sketch` D |
| Select Other | A left press that stays within 5 px for FreeCAD's `LongPressTimeout` (1 s) opens Fission 180's list (`SelectOtherMenu`, a QMenu) at the pointer: everything FreeCAD picks along the ray (`getObjectsInfo`), nearest first, the faces an edge bounds added after it, then a separator and the bodies they belong to (Fusion's Parents tab, as rows). Hovering a row highlights it (`setPreselection`); a click selects it with the press's modifiers; Esc or a click elsewhere closes it; the release of the held button selects nothing. Only what the filters allow is listed; nothing opens on empty space, on a handle, or in a sketch. FreeCAD's own long-press "Clarify Selection" menu is turned off while Fission 180 is on (`EnableLongPressClarifySelection`, kept and given back by `theme.py`). Also the Select Other entry of the SELECT menu. `selection_other` |
| Selection Filters | SELECT > Selection Filters: Select Through, Bodies, Body Faces, Body Edges, Body Vertices, Sketch Curves, Sketch Points, Work Geometry, Components, Joint Origins, Canvases, Decals. Each is a tick that flips on its own. The filters are a FreeCAD selection gate (`FilterGate`): a filtered kind does not light up under the mouse and a click on it selects nothing (a note by the pointer says which filter is off). A dialog that installs its own gate gets it combined with the filters (`Gui.Selection.addSelectionGate` / `removeSelectionGate` are wrapped while Fission 180 is on), so the filters bite inside commands as in Fusion; when the dialog removes its gate the filter gate comes back. Whole objects picked in the browser or the timeline are never refused. Remembered in `Mod/Fission180/SelectionFiltersOff` and `SelectThrough`; Fission 180 off: FreeCAD's own selection, nothing filtered. `selection_filters` B, D, E, F |
| Selection Priority | SELECT > Selection Priority: Body / Face / Edge / Component. A preset: that kind on, the others off; the active one clicked again puts every filter back. With the Body priority a click on a face selects the whole body (Fission 180 takes the click: FreeCAD's gate would refuse the face), the body lights up under the mouse, a box takes bodies, Ctrl + click drops one. `selection_filters` C, `selection_dialogs` E |
| Body priority hover (view-3, 2026-10-16) | The whole body lights up under the pointer outside and inside commands (Shell, Move, Combine...; also while a command holds FreeCAD's edit mode: Coil, Pipe, a construction; not in a sketch). A mouse callback of the view does it: FreeCAD runs it right after its own preselection of the same move (`SoFCUnifiedSelection::handleEvent` preselects, then traverses its children, among them the view's `SoEventCallback`), so the body is lit again before the view is drawn: steady (before, a timer lit it after FreeCAD had cleared it on every move: it blinked). Bodies inside components are lit and clicked through their path (`Part.Body001.`), loose solids (STEP) too (`analysis.body_of`, plus a loose solid inside a component). `selection_filters` G, H |
| A gate FreeCAD dropped (view-3) | A FreeCAD command written in C++ puts in its own selection gate, which silently replaces Fission 180's filter gate, and takes it away when it ends, leaving none (Python cannot read the active gate). Fission 180 notices it on the next mouse move: something the filters refuse got preselected while no command is open; the filter gate is put back (`selection_ui._gate_lost`, logged). `selection_filters` I |
| Esc | With no command and no sketch open, Esc clears the selection; while a box is being dragged, Esc cancels it (the release then selects nothing). Inside a sketch Esc stays the Sketcher's. `selection_box` G |
| Tangent Chain | Already there: Fillet / Chamfer always follow tangent edges (the kernel cannot stop at one), Press Pull has the Tangent Chain box (`parity/fillet.md`, `parity/extrude-presspull.md`) |
| A drag on a handle | A press on one of the open dialog's handles (their screen extents, `taskui.BoxCarrier`) or on a `handles3d` handle just pressed is the handle's drag: no box, no Select Other. FreeCAD's edit modes (a sketch, a datum, Move's manipulator) get the mouse untouched. `selection_dialogs` C, `extrude_presspull_qa` |
| In a sketch | Fission 180's box, Select Other and mode keys stay out: FreeCAD's Sketcher draws its own box (window to the right, crossing to the left, 1.1.4). Since sketch-2 (`sketch_select.py`): a plain box replaces the selection, Shift adds, Ctrl toggles (FreeCAD's only added), and a double-click on a curve selects its chain (the curves joined end to end, of its line type). `selection_sketch`, `sketch2_select` |
| In a sketch: clicks (wave 7, the book parity report) | A plain click on a curve, point or dimension makes it the selection (FreeCAD's sketch added it to what was selected), Ctrl+click adds or removes (it selected nothing: the view's pointing-hand cursor during a press was taken for a running tool), Shift+click only adds; a click on empty space clears. Read from FreeCAD's own selection messages after its click (`sketch_select.py`, `sketch_select_core.click_plan`). A double-click inside a sketch command's Objects selection (the patterns, Mirror, Move/Copy, Scale) takes the chain (`sketch_draw.DrawTool.chain_double_click`). While a tool runs, its clicks are the tool's. `book_sketch_a_select` (real input through the X server) |
| Construction planes, axes, points | Since sketch-2: a window takes the planes, axes and points that are shown (an origin's only while the origin is shown), measured as FreeCAD draws them at rest; a crossing box touching one takes it; whole objects, selected by their path like a click; the Work Geometry filter applies. `sketch2_box_planes` |
| A click a command's own gate refuses | Since the Pi 5 case test (2026-10-16): when an open command's gate refuses what is nearest the pointer, Fission 180 selects the first thing under the pointer it takes (`getObjectsInfo`, front to back; for a refused corner an edge first), with the click's modifiers (a plain click on a pick drops it). FreeCAD's own pick can also meet a refused corner while `getObjectInfo` reports the edge: when a click inside a command made no selection event at all (`_EventCount`), Fission 180 takes the edge under the pointer the same way. Before, the click selected nothing: the corners of the 2 mm edges of a lid could not be rounded. A refused face, edge or corner also gives the click to a sketch point (else curve) the command takes at the same depth (`_sketch_on`, wave 7, fix-6): a sketch point lying on a face is as near the eye as the face, FreeCAD found either one first (by the camera's float rounding and where in the pixel the click landed), and Hole From Sketch, which takes points only, got nothing. `pi5_case` (lid corners), `replay_manufacture` (Hole From Sketch) |
| A construction plane or axis in front of the part, in a command that does not take it | The click goes through it to what the command takes behind it (`_behind_glyphs`, with the point it was hit at: Hole drills where the click was), and the hover lights that face, edge or corner as FreeCAD lights what is under the pointer (`_behind_hover`, right after FreeCAD's own preselection of the move). Joint and Joint Origin put the planes aside instead (`planes_aside`). Known issue "Construction geometry can be in the way" (2026-12-18). Scenarios `construction_click_through`, `construction_click_through_draft`, `construction_click_through_hole_thread` |
| Select Other leaves nothing behind (2026-12-18) | The list opens while the button is held, so the release goes to the list, not to the 3D view: when the list closes, FreeCAD gets the release it missed (one that selects nothing) and a plain move; FreeCAD's pointing hand stayed on the view, and a sketch tool started without moving the mouse (Project, P) was not seen running and did nothing. The same move follows every release Fission 180 keeps from FreeCAD (a box, a list, a Component Drag): that release carries Ctrl, which FreeCAD took as held. `select_other_then_project` (Qt's events and real X input) |
| No seam lines (known issue "Seam lines", fixed 2026-12-18) | Fusion draws no line where a round face meets itself (a cylinder's or a sphere's seam) nor where two faces of one surface meet, and such a line is no edge. Fission 180 (`seam_edges.py` finds them, `seam_view.py`): they are not drawn in the 3D view (a sensor on FreeCAD's line set shrinks their lines to no length, so every other edge keeps its name), so they are not hovered or picked: the pointer there is on the face (only right at a seam's end, where it meets a round edge, can the shrunk line still be under the pointer: a click there in a sketch counts as the face too). A window box takes no seam either, the dashed edges of the "with Hidden Edges" styles leave them out, and in a sketch they are never projected (a click there is a click on the face: `sketch_project_across._element_of`; P on a round face adds its outline, not its seam). Kept: tangent edges between different surfaces (a fillet's boundaries) and the lines a Split Face drew. A part of more than 300 edges gets its seams a moment after its last change (0.3 s), not at every step of a drag. Since 2026-12-18 (second round): Select Other lists no seam, a click FreeCAD's pick would give to a seam's shrunk spot selects what else is there (the round edge, the corner, the face: `selection_ui._info_at` / `_click`), and a seam picked in the 3D view anyway (a click FreeCAD handles alone) is swapped for its face (`seam_view._Picks`; a script may still select any edge). Faces of a loft or sweep that are two patches of one smooth surface (a centerline loft of two circles: two half tubes) join without a line too: they meet with the same normal and the same bending all along the edge; a round between two free-form faces changes the bending there and keeps its lines. `seam_lines`, `seam_edges_check` |

## Facts found on the way

- FreeCAD's click pick (`SoFCUnifiedSelection`) prefers a corner within the pick radius to
  the edge under the pointer, while `view.getObjectInfo` at the same pixel reports the edge.
  When a selection gate refuses the corner, FreeCAD selects nothing on that click. Seen on a
  2 mm edge (about 10 px on the screen, both corners within 5 px).

- FreeCAD selects on the **release** of the left button (`SoFCUnifiedSelection`), so a box
  drag only has to swallow the release; the press goes on to FreeCAD and to every handle.
- FreeCAD 1.1.4 has a long-press "Clarify Selection" menu of its own (`LongPressTimeout`
  1 s, cancelled at 5 px); in the Revit navigation style (Fission 180's) it opens without Ctrl.
- `Gui.Selection.addSelection(doc, "Body", "Pad.Face6")` is stored as the feature's
  `Face6`; `setPreselection(body, "")` highlights a whole body.
- A `SoRayPickAction` made from Python finds things only right after FreeCAD's own pick
  (`getObjectsInfo`); the next one finds nothing. Not relied on: the handle test uses the
  handles' own screen extents, Select Other uses `getObjectsInfo`.
- A rectangle drawn around the top face of a box in the isometric view also fully contains
  the two vertical edges hanging below its leftmost and rightmost corners: a window takes
  them too (Fusion would as well; they are inside).
- A mouse event Quarter does not accept is handed on by Qt to the viewer widget around the
  drawing area, where the same filter sees it a second time: the filter only acts on the
  drawing area's own events.
- Under xvfb, X now and then sends a move with no button while the left button is held
  (a new view appearing under the pointer, a cursor move): a move without the button does
  not end a box while `QApplication.mouseButtons()` still says the button is down.
- A dialog may replace its arrow while a drag runs (the preview recomputes), so whether a
  Coin dragger holds the event grab at the first move says nothing: the handle test is
  made at the press, from the handles' own screen extents (`extrude_presspull_qa` P3
  turned into a box before that).

## Selection Sets (branch `feat/selection-sets-external`, 2026-12-18)

Sources: **Autodesk** help "Create a selection set" and the Fusion browser's Selection Sets
folder (titles only: help.autodesk.com is not reachable from the sandbox; the workflow below is
how Fusion is used: select things, right-click > Create Selection Set, the set appears in the
browser, a click on it selects the same things again, its right-click menu updates, renames or
deletes it). **Guess**: the folder's place in the browser, the set's tooltip, the wording of the
messages, and that Update takes what is selected at the moment of the right-click.

| Fusion | Fission 180 |
|---|---|
| Select things, right-click > Create Selection Set | The 3D view's right-click list has **Create Selection Set** under its other rows while something is selected (not while a command is open: its list is OK / Cancel). The browser's right-click menu of a component or a body has it too (a set of the selected rows). Also the command `Fission180_CreateSelectionSet`. One undo step "Create Selection Set". Faces, edges and corners are kept on their body (a face picked on a body's step belongs to the body); bodies, components, sketches and planes picked whole are kept whole. |
| The browser's Selection Sets folder | A **Selection Sets** folder at the top of the design's row (after Named Views), open by default; each set a row with the Select icon, called Selection Set1, Selection Set2... Its tooltip says what it holds ("2 faces, 1 body"). A set is no step of the timeline and has no eye. |
| A click on a set selects its things again | A click on its row clears the selection and selects its things in the 3D view (through their component path). |
| Right-click > Update / Rename / Delete | **Update Selection Set** puts what the 3D view had selected when the right button went down into the set (the right-click itself selects the row); Rename (also F2 or a slow second click); Delete (also the Delete key). Each is one undo step. |
| The set follows the model | The things are kept in FreeCAD's element-mapped links (`App::PropertyLinkSubListGlobal`): a face renumbered by a later hole or boss is still the same face. An element FreeCAD loses track of is found again by what it was (`joints.element_signature`: its kind, place and size). A deleted body leaves the set; undo puts it back. Saved with the design. |

Code: `selection_sets.py` (the document side, no Qt: `create`, `update`, `members`,
`describe`), `selection_sets_ui.py` (the right-click entry, `reselect`, the undo steps),
`browser_core.py` (the folder, the `selection_set` menu), `browser_ui.py` (a click reselects;
the 3D selection taken at the right button's press for Update). Tests: headless
`selection_external_check.py` (a set through later steps, a lost edge, no timeline step, a
deleted body, save and open again, Update and its undo; unit wrapper
`test_selection_external_freecad`); scenario `selection_sets_browser` (real clicks on faces,
the right-click list, browser clicks, Update, F2, save and open again, Delete, Ctrl+Z / Ctrl+Y,
a component's menu; 52 checks).

## Gaps and guesses (check in real Fusion)

- Selection Sets: where Fusion puts the folder, whether a set can be dragged onto or out of,
  and whether its right-click menu has more (Fusion may offer to select the set's things
  inside a command too); a set of things in another design (an external component's faces)
  is kept like any other, but is not checked yet.

- The box's colours and the dashed outline (Fission 180: solid blue / dashed green).
- Whether a box outside a command takes vertices at all (Fission 180: only with faces and
  edges filtered off) and sketch curves (Fission 180: yes, when Sketch Curves is on).
- Select Other's exact list (Fusion shows a dialog with a Parents tab; Fission 180 one list
  with the bodies after a separator) and its radius for nearby edges (Fission 180: twice
  FreeCAD's pick radius, 10 px).
- Esc outside a command clearing the selection (Fission 180: yes).
- Component Drag is built by the joints work (wave 4, `joints_drag.py`, spec in
  `parity/joints.md` "Dragging components"): a plain drag that starts on a component moves
  it along its joints instead of drawing a box; SELECT > Component Drag turns it off.
- The Components filter and priority and the Joint Origins, Canvases and Decals filters are built.
  (The sketch double-click chain and window selection of planes and axes: sketch-2.)
- **Decals, a difference on purpose:** a click on a decal takes the face under it, so the face can be
  worked on. With Body Faces off and Decals on the click takes the decal. Fusion takes the decal
  first (its users ask on the forum how to get past it; read in search excerpts).
  `menus_by_clicks` F1.
- Whether Fusion's window takes construction planes and axes (Guess: yes, under the Work
  Geometry filter), and whether its sketch double-click chain crosses into construction
  curves (Guess: no).
- A box drag that starts on a shaded sketch area while Extrude waits also picks that area
  (FreeCAD's area picker acts on the press, which Fission 180 does not hold back).
- With filters on, FreeCAD shows its "forbidden" cursor over a filtered element (its gate
  behaviour); Fusion shows nothing.
- Body priority hover: tools with their own pickers draw their own hover over it (Extrude's
  shaded sketch areas, Revolve's axis lines); the body is lit as FreeCAD's preselection under
  them. A body found only through Select Other's Parents rows is still selected by its own
  name (not through its component's path).
- A FreeCAD C++ gate that replaced Fission 180's is only noticed when the pointer passes over
  something the filters refuse (nothing else shows that the gate is gone).
