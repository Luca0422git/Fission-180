<!-- A copy of docs/fission180/parity/electronics.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: ELECTRONICS (Schematic, 2D PCB, 3D PCB, Library)

How Fusion's Electronics workspace behaves, for whoever builds ours. In scope since 2026-12-23 (Luca). Nothing here
is built yet: the last column says what to **build**, not what exists. Fusion Electronics grew out of EAGLE, so its
model (nets, layers, design rules, libraries) and much of its behaviour are EAGLE's.

**How far to trust this.** Researched 2026-12-23. Autodesk's sites cannot be opened from the sandbox (its network
settings refuse them), so every page below was read through search excerpts, never whole. A letter and number = said by that
page. **Guess** = from memory of Fusion / EAGLE, or our own choice where the pages are silent. Panel *order* is a guess
throughout. No wording of Autodesk's is copied.

Sources (help = help.autodesk.com/view/fusion360/ENU/?guid=..., blog = autodesk.com/products/fusion-360/blog/...,
support = autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/...):
- [A1] Electronics tool list, help LP-TOOL-LIST-ELECTRONICS (best single page; not clear which tool is on which tab)
- [A2] Keyboard shortcuts, help GUID-F0491540-0324-470A-B651-2238D0EFAC30; custom ones, help ECD-KEYBOARD-SHORTCUTS-TSK
- [A3] Start a design, help contextId=ECD-START; support How-to-link-a-board-to-a-schematic-in-Fusion-360
- [A4] Schematic tutorial, help ECD-TUT-SCHEMATIC-2, -3, -4; ECAD-CONECT-CMPNT-SCMTC-TSK; ECAD-MDFY-NET-CNECTN-TSK
- [A5] PCB tutorial, help ECD-TUT-PCB-3; ECD-ROUTE-MANUAL-CPT; ECD-VIAS-TSK; ECAD-RATSNEST-REF; ECD-FANOUT-ABOUT
- [A6] Pours, help ECD-POLYGON-POUR-CPT, ECD-POLYGON-POUR-OUTLINE-TSK, ECD-DESIGN-PREFERENCES-SUPPLY
- [A7] Design rules, help ECD-DESIGN-RULES, ECD-DESIGN-RULES-CATEGORIES-CPT, ECD-GENERAL-RULES-TSK, ECAD-DESIGN-RULE-CHECK-REF, ECD-DESIGN-PREFERENCES-ANNULAR-RING, ECD-DESIGN-PREFERENCES-LAYERS
- [A8] ERC, help ECD-RUN-ERC-TSK, ECD-CLI-E
- [A9] 3D PCB, help ECD-EDIT-3D-CPT, ECD-3D-HOLE-TSK; tutorial Fusion_ECAD_ecad_tutorials_mech_to_ecad_1
- [A10] Library, help ECD-LIBRY-OVRVIEW-CPT, ECD-CREATE-FTPRINT-TSK, ECD-PTH-PADS-TSK, ECD-CLI-P (pins, prefix, variants)
- [A11] Outputs, help ECD-PREP-MFG-DATA, ECD-CAM-EXPORT-DO, ECD-CAM-SUPPORT-CPT, ECD-EXPORT-ODB
- [A12] Panels, help ECAD-DSGN-MNGR-CPT, ECAD-INSPECTOR-CPT, ECD-TUT-INFO-FIND, ECD-ROTATE-CPT, ECD-MIRROR-CPT
- [A13] Autorouter, help ECD-AUTOROUTER-CPT; SPICE, help ECAD-SIM-SPICE-TSK, ECAD-VOLT-PROBE-ABOUT-CPT; KiCad import, help ECD-KICAD-IMPORTER
- [A14] Release notes 2026, help FIC-REL-NOTES-INC; blog october-2026 and november-2026 product updates
- [B1] blog fusion-electronics-getting-started; [B2] blog autodesk-fusion-electronics-pcb-design-constraints-re-imagined
- [B3] blog 3d-pcb-fusion-360-tutorial; using-edit-in-place-to-synchronize-between-ecad-and-mcad-designs
- [B4] blog how-to-export-gerber-and-odb-manufacturing-files-in-autodesk-fusion; [B5] blog interactive-routing-with-fusion-360-electronics
- [B6] blog place-component-panel-and-library-manager-interface; [B7] blog what-you-didnt-know-about-eagle-polygon-ranking
- [B8] blog january-27-2020-product-update-whats-new (the tabs); [B9] blog pcb-layers-in-autodesk-fusion-...
- [S1] support How-to-create-a-board-outline-for-a-PCB-in-Fusion-360; How-to-create-a-board-cutout-on-2D-PCB-in-Fusion-Electronics
- [S2] support How-to-create-Net-Classes-in-Fusion-Electronics; Fusion-360-changes-the-width-for-traces-when-manually-routing-...
- [S3] support Include-or-exclude-geometry-options-are-missing-when-pushing-to-3d-PCB-in-Fusion
- [S4] support How-to-add-new-sheet-to-schematic-in-Fusion-Electronics; [S5] support How-to-connect-the-pins-of-the-symbol-and-footprint-...; Changing-the-reference-designator-...
- [F1] forum td-p/10891569 (January 2022 update); [F2] forum td-p/11146908, td-p/8252676 (obstacle modes); [F3] forum td-p/13375096 (POWER pin); [F4] forum td-p/13166027 (a push that moved the board); [F5] forum td-p/9670705 (a second schematic is greyed out)
- [F6] forum td-p/11109666 (missing 3D packages); [F7] docs.circuithub.com/importing-a-project/fusion-360-support
- [F8] forum td-p/9356257, td-p/9290876, td-p/12865485, td-p/9516511 (link between schematic and board); [F9] community.element14.com "Overlaps pin - ERC"; [F10] forum td-p/10571836 (thermals); [F11] forum td-p/12115680 (board shape); [F12] forum td-p/9618547, td-p/9606595 (locked outline, order of pushes); [F13] forum td-p/9672147, td-p/9679036 (Move and obstacles); [F14] forum td-p/10024703, support How-to-include-both-SMD-and-THT-in-a-single-file-... (pick and place)
- [E1] EAGLE 9.5 manual, rikmed.com/downloads/manual_en.pdf; [E2] EAGLE help, web.mit.edu/xavid/arch/i386_rhel4/help (44 ERC, 83 ROUTE); [E3] EAGLE tutorial, egr.msu.edu/eceshop/pcb/V6_tutorial_en.pdf; [E4] bom.ulp copies on GitHub, jlcpcb.com help (centroid file)

## 1. The documents and how they are linked

| # | Fusion behaviour | Build | Src |
|---|---|---|---|
| D1 | File > New Electronics Design makes a container document. In it: New Schematic, Reference a Schematic, New PCB, Reference a PCB; then a 3D PCB. One schematic, one 2D PCB per electronics design | One container object in our file holding the schematic, the 2D PCB and the 3D PCB. No separate files to link by hand | A3; one of each: F5 |
| D2 | The container is what keeps schematic and board in step. While both are linked an edit on one side appears on the other; if they differ, the person is told and offered a synchroniser. Both documents must be **open** for it: edits made with one closed are the usual cause of "not consistent" | One netlist, two views of it: they cannot drift apart. A check is only needed after import | A3 B1 F8 |
| D3 | Switch to PCB Document (schematic) creates the board the first time and fills it with the footprints, connected by airwires; Switch to Schematic goes back | Same; the first switch makes the board | B1 A1 |
| D4 | First board: parts wait outside the outline, at the lower left, for placing | Same: in a grid left of the outline, none overlapping | E3 |
| D5 | Connections are changed in the schematic. On a linked board, nets cannot be drawn or renamed into new connections; moving, routing, value and name changes are allowed | Same: the board refuses with why and offers to switch to the schematic. (In Fusion, Name on a board's signal renames the net everywhere: a trap people report) | F8; the rest Guess |
| D6 | There is no compile step: what is deleted in the schematic goes from the board at once, traces of a deleted net included (people are surprised by it). On the board a part cannot be deleted, and a trace is taken back with Ripup, not Delete | Same, as **one undo step**, and say what went ("C3 and 4 traces removed"). `Del` on a trace does Ripup; on a part it refuses with why | F8 |
| D7 | Libraries are documents of their own; a placed part keeps a **copy** of its symbol and footprint in the design, updated only by Update Design from Libraries | Same: a design never breaks because a library changed or is missing | A1 E1 |
| D8 | Tabs along the top, one per open document; the browser of the electronics design lists its documents | Browser: the electronics design with Schematic (its sheets), 2D PCB, 3D PCB, Libraries used | Guess |
| D9 | The workspace is chosen by the document you are in, not in the workspace menu | "Electronics" in the workspace menu as well: a beginner looks there | Guess / ours |

**Panels round the canvas** (left, right, sometimes bottom) [A12, support How-to-persist-the-display-state-...]: Design Manager,
Inspector, Selection Filter, Sheets (schematic), Display Layers (guess: beside the canvas), command line, Errors.

| Panel | Behaviour | Src |
|---|---|---|
| Design Manager | View = Components, Signals (Nets in a schematic) or Groups; a row selects, highlights and zooms. With a signal chosen: Ripup, Quick Route, Fanout it. A component's position can be locked in the list. A Filter tab makes queries (Name = C* AND Value = 0.1uF) | A12 |
| Inspector | The chosen object's properties, editable; with several chosen, the ones they share: one edit changes all. This is how many values, widths, layers, isolate, rank are changed | A12 |
| Selection Filter | Tick boxes of what can be picked (components, traces, vias, pours, text...) | B1 |
| Command line | EAGLE's commands typed (ROUTE, MOVE R1, CHANGE WIDTH 0.3) | A2; ours: skip, the AI tools and search do this |

## 2. The ribbon

Tabs in Fusion, per editor: Schematic **Design, Document, Validate, Automate** [B8] (Library was added since [A1]; Simulate commands
exist, place unsure); 2D PCB **Design, Document, Rules DRC/ERC, Manufacturing, Automation, Library** [A1 A11 B1]; 3D PCB opens in the
**Design** workspace with its own drop-down and commands [A9 S3]; Library: a tab set per thing edited (component, symbol, footprint,
package) [A10]. We build **one tab per editor**, Fusion's Document, Validate / Rules, Manufacturing and Library tabs
becoming its last panels. What is not in the last column is greyed with why, or not there.

| Our tab | Panels, in order | First release |
|---|---|---|
| SCHEMATIC `elec_schematic` | SWITCH, PLACE, CONNECT, MODIFY, DOCUMENT, VALIDATE, SIMULATE, AUTOMATE, LIBRARY, SELECT | Switch to PCB; Place Component, Move; Net, Name, Label, Junction; Rotate, Mirror, Value, Replace; Line, Text; ERC, Errors |
| 2D PCB `elec_pcb` | SWITCH, PLACE, ROUTE, QUICK ROUTE, UNROUTE, COPPER POUR, MODIFY, DOCUMENT, RULES, MANUFACTURING, LIBRARY, SELECT | Board Shape, Move, Rotate, Flip; Route Manual, Via; Ripup x3; Copper Pour; Design Rules, DRC, Net Classes, Layer Stack; Export Gerber + drill, BOM, Pick and Place |
| 3D PCB `elec_pcb3d` | PCB, CREATE, MODIFY, INSPECT, SELECT (the last two as in SOLID) | Push to 2D PCB, 3D PCB Settings, PCB Hole, Move Component, Flip Component |
| LIBRARY `elec_library` | CREATE, SYMBOL, FOOTPRINT, PACKAGE, CONNECT | New Component / Symbol / Footprint / Package, Pin, SMD Pad, PTH Pad, Connect, Variant |

Every command of these tabs ends the tool in hand, as in the other workspaces (`electronics_canvas.Canvas.make_way`; until 2027-01-01 only a
command that is a tool itself did, so Delete or Align left Ripup in hand). Info, Display Layers, Show, Errors, Find and Grid Settings only look
and leave it; Rotate, Mirror and Flip turn a part that hangs on the pointer. Scenario `elec_tool_ends`.

The names are in `tools/fission180/data/fusion-menus.txt`, areas ELECTRONICS.

**Keys** [A2] (Windows; Cmd / Option on a Mac):

| Key | Does | Key | Does |
|---|---|---|---|
| `A` | Place Component | `U` | Ripup |
| `R` | Net in a schematic; **Route Manual** on a board | `Alt+Shift+P` | Ripup all pours |
| `Ctrl+R` / `Shift+R` | Route Differential Pair / Route Multiple | `Alt+V` | Via |
| `N` / `V` | Name / Value | `F` | Flip board (view from below) |
| `M` / `Del` | Move / Delete | `Ctrl+D` / `Ctrl+E` | DRC / ERC |
| `T` / `H` | Text / Hole | `Ctrl+1` / `Ctrl+2` | Go to schematic / board |
| `G` / `F6` | Grid / Zoom to Fit | `Ctrl+Up` / `Ctrl+Down` | Next layer up / down |
| `P` / `Shift+P` | SMD pad / SMD pad array (footprint editor) | `Space` while routing | Via and change layer [A5] |

Same letter, other meaning than in DESIGN (`A` Align, `R` rectangle, `H` hole, `F` fillet): keys must follow the editor.

## 3. Schematic

| # | Fusion behaviour | Build | Src |
|---|---|---|---|
| S1 | **Place Component** opens a panel, not a dialog: search (wildcards, attribute values), filters per library, a list, below it a preview of symbol, footprint and 3D, with links and attributes. Only libraries switched on in Library Manager are searched | Same panel | B6 A14 |
| S2 | The part hangs on the cursor; click places, and it **stays on the cursor for another** until Esc; right-click turns it 90 degrees while placing; middle-click mirrors | Same. The dialog has the angle and Mirror too | E1 / Guess |
| S3 | Name = the library's prefix + the lowest free number (R1, R2...); no prefix gives a neutral letter. Changing the prefix later renames nothing already placed. Renumber command exists | Same; names are unique, not case sensitive | S5 / Guess |
| S4 | A part with several gates (a quad op-amp) places its gates one after another; gates can be on different sheets under one name (U1A, U1B) | Data model from day one: part > gates, each gate has sheet, position, turn. UI later | E1 |
| S5 | **Net**: click starts, each click sets a corner, right-click changes the corner style, a click on a pin, a net or a bus **ends** it by itself; Esc or double-click ends it in the open | Same | E1 (auto-end documented) |
| S6 | A net that ends on another net gets a **junction** by itself; a crossing without a junction is **not** a connection | Same. The dot is the connection of crossing nets | E1 |
| S7 | Only Net connects. A Line on the schematic is decoration, and mistaking them is EAGLE's classic beginner error | Line is in DOCUMENT; ERC warns when a decoration line touches a pin | E1 |
| S8 | **Lying on each other is not connected.** Moving a part's pin onto a net connects; moving a net over a pin does not, and ERC then says that the wire overlaps the pin. Pins of two parts dropped on the same point connect (Guess) | Do it better: a net's end on a pin's end is connected, whichever was moved; a pin on the middle of a net gets a junction, shown at once. A KiCad file follows **KiCad's** rule (a pin on the middle of a wire can need a junction: docs.kicad.org, eeschema): check it against `kicad-cli`'s netlist | F9 E2 |
| S9 | A new net is named by itself (N$1, N$2...). **Same name = same net, on every sheet**: joining is by name alone, a label is only the visible name | Same. Joining two named nets asks which name stays | E1 |
| S10 | **Name** on a net renames: this segment, every segment on this sheet, or on all sheets. A name already used asks before it joins the two | Same three choices | E2 (62) |
| S11 | **Label** shows the net's name at the point clicked; its text is changed with Name, never by editing the label. An XREF label is an arrow with the nearest other sheet the net is on | Label first, XREF with sheets | A1 E1 |
| S12 | **Power symbols** are library parts with one pin of direction Sup; the net it touches takes that **pin's name** (GND, +5V). A part's Pwr pins that are not drawn connect by name to the Sup of that name | Same: a "Power" group in the panel (GND, +3V3, +5V, VCC...). Never on the BOM, no footprint | E1 A10 |
| S13 | **Move** on a part drags its nets along (rubber band); Rotate takes 0 / 90 / 180 / 270 and Mirror, set in its panel **before** the click | Same; also turn during Move | A12 |
| S14 | **Value** `V`; parts whose library has Value off warn that it is the library's name | Same | Guess |
| S15 | **Sheets**: a list of small previews; right-click in it: New, Delete, move; also from the bar's empty place | Same, in the browser and a sheet bar like Drawing's (reuse it) | S4 |
| S16 | Bus: a thick line whose name lists its nets (DATA[0..7],CLK); a net leaves it with one of those names; Break Out Bus does all at once | After the first release | A1 E1 |
| S17 | Modules and ports: a sub-schematic used several times, ports are its connections | Later; KiCad's hierarchical sheets map to it (A13 imports them as sheets, or as modules) | A1 A13 |
| S18 | Grid: 0.1 inch; symbols' pins must lie on it or nets do not meet them | Fixed 2.54 mm grid with 1.27 as Alt; an import that is off-grid still connects by touching points. KiCad's is 1.27 mm (50 mil) | E1 / Guess |

**ERC** (`Ctrl+E`, VALIDATE > ERC) runs at once and lists in the Errors panel: consistency errors (board and schematic differ), errors,
warnings, approved. Clicking a line zooms to it; Approve one or all, Disapprove; Refresh. An approved one stays approved in later runs; one that
no longer holds goes by itself [A8]. Known tests [E2, F3]:

| Finding | Kind |
|---|---|
| Outputs connected together (Out + Out, Out + OC, Out + Sup) | Error (kind: Guess) |
| Two supply names on one net (+5V short to GND) | Error (Guess) |
| NC pin connected | Error (Guess) |
| Input pin (In) with nothing on it; supply pin (Pwr) with no supply | Warning / error (Guess) |
| Net with only one pin; net with only inputs and nothing driving it | Warning (Guess) |
| Pwr pin on a net of another name (VDD on +3V3) | Warning: a frequent false alarm; approve [F3] |
| Nets that cross or lie too close without a junction | Warning |
| Part without a value; net named but with no pins; name used twice | Warning (Guess) |

Pin directions: NC, In, Out, IO (default), OC, Hiz, Pas, Pwr, Sup [A10]. KiCad has more (power output, open emitter, unspecified, free): keep KiCad's own word on the pin.

## 4. 2D PCB

### 4.1 Board outline and placing

| # | Fusion behaviour | Build | Src |
|---|---|---|---|
| P1 | The outline is lines, arcs or splines on the board outline layer (20), or drawn with the **Board Shape** tool of the DESIGN tab. It must close. A DXF can be inserted on that layer. Cut-outs are further closed contours drawn there with **Line** (a rectangle or polygon tool does not work for it) | Outline as closed loops: outer + holes. We accept rectangle and circle too. Say where a gap is | S1 E3 F11 |
| P2 | Preferred: from a sketch. SOLID > CREATE > Create PCB > **Create Associative PCB** (follows the sketch) or **Create Independent PCB** (a copy), pick the closed profile; then Push to 2D PCB or Link to 2D PCB. Origin and X axis can be picked since 2022. Sketch on XY, otherwise the board can come out mirrored | Same two choices in one dialog (Associative by default); turn the sketch's plane into the board's own X/Y ourselves so that no mirror can happen; inner loops become cut-outs, circles become holes | S1 B3 F1 |
| P3 | An outline that follows a sketch is **locked** in the 2D board (it can be unlocked in its properties, and then drifts). A sketch change must be pushed to 2D and from there to 3D again: people trip over it | Read-only in 2D, with "Edit Sketch" and "Break Link"; a sketch change reaches both boards in one go | F12 |
| P4 | Place: Move a footprint (`M`), Rotate (any angle on a board), **Flip** to the other side (parts are never just mirrored), Align, Lock | Same; right-click turns 90 degrees during Move. A locked part refuses with why | A12 A1 |
| P5 | Airwires follow live during a move, the nearest pads of a net; the ends of attached traces move along and stretch, which can make DRC errors (Guess). The obstacle mode counts for Move too: Push shoves traces and vias aside, locked ones stay, and a move can be blocked by traces until Ignore is chosen | Airwires live; Move never blocked; stretch the last segment, or take it back to an airwire where it would break a rule | B5 F13 |
| P6 | **Ratsnest** works out the shortest airwires, fills the pours, and says when nothing is left to do; it can hide or show airwires of chosen nets | Always live (minimum spanning tree per net, copper that touches is one node); the count "7 unrouted" in the status line | A5 E3 |

### 4.2 Route Manual

| # | Fusion behaviour | Build | Src |
|---|---|---|---|
| R1 | `R`, click an airwire, pad, via or trace: the trace starts at the nearest end; the airwire to the nearest target is shown; the net's other copper is highlighted | Same | A5 / Guess |
| R2 | Click fixes the corner; a click on the target pad **ends** that connection; then the tool waits for the next airwire. Esc drops the loose piece, Esc again leaves the tool | Same; Backspace takes the last corner back | E2 / Guess |
| R3 | Corner styles, changed by right-click (Shift+right-click backwards; Ctrl+right-click swaps a style with its partner): 0 = along X then Y, 1 = straight then 45, 2 = direct at any angle, 3 = 45 then straight, 4 = along Y then X, 5 = arc then straight, 6 = straight then arc, 7 = free arc | 1 and 3 toggled by right-click; 0, 2, 4 in the panel. Arcs later. Always an octilinear path in the default | E2 (83, 86) |
| R4 | Layer change: `Space` or middle-click, or another layer in the panel; the **via goes in at the last fixed corner / the click**, and routing goes on on the other layer. Shift+click ends with a via. Ctrl+click starts in the middle of a trace | Same. The via sits at the cursor, checked against the rules like a trace | A5 E2 |
| R5 | Width comes from the **net class**, never below the design rule's minimum (6 mil = 0.1524 mm); a number typed or chosen while routing overrides it; the panel also has via diameter, drill and shape, and miter radius (Guess) | Same order: typed > class > rule. The value box takes the width | S2 A5 |
| R6 | Clearance used while routing = the best matching rule's **Preferred** value; DRC judges by its **Minimum** | Same two numbers: this is why routed boards pass DRC | A7 |
| R7 | Obstacle modes: **Walkaround** (default in EAGLE 9.5), **Push** (shoves traces and vias away), **Ignore** (no help at all, may make DRC errors). Changed while routing, from the panel or the bar at the bottom ("Violators"; Push Vias can be off) | First: Stop at Obstacle (ours: the trace ends before the clearance) and Ignore, Walkaround next, Push last (greyed with why) | E1 B5 F2 F13 |
| R8 | Loop removal on: a new trace that makes the old one redundant takes the old one away | Same, on by default | E1 |
| R9 | Route Differential Pair: nets called X_P and X_N route together; Route Multiple: several airwires as a bundle | Later | A5 |

| Other routing | Behaviour | Src |
|---|---|---|
| Quick Route | Airwire, Signal, Multiple, Guided (you draw a rough path for a group), Smooth (tidies what is there); Autorouter is in the same menu. Only signal-based rules are obeyed by these | A5 A7 B5 |
| Ripup `U` | Trace or via back to an airwire, per segment; on a pour: shows only its outline. Ripup Connected, Ripup Part to Part, Unroute All, Ripup all pours | A1 A2 |
| Fanout | A short trace and a via from every pad of a device, or every pad of a signal | A5 |
| Miter / Split / Optimize / Slice | Round or bevel a corner; put a corner in a trace; drop needless corners; cut across traces | A1 |
| Via | Placed alone, asks for its net from what it lands on; moved to the nearest allowed place if it breaks a rule | A5 |
| Tune / Meander | Lengthens a trace to match | A7 (Meander); later |

### 4.3 Copper pours ("Copper Pour"; called Polygon Pour until October 2026 [A14])

| # | Fusion behaviour | Build | Src |
|---|---|---|---|
| Z1 | Draw a closed outline on a copper layer and give it a net; or **Pour from Outline** (the board's outline). It fills all free copper and joins its own net's pads. No net = it joins nothing | Same; the dialog asks Net (GND offered first), Layer, From board outline | A6 B1 |
| Z2 | After loading, an old board shows outlines until filled. Now: one toggle for the fill, and refilling says how many worked | Fill kept in the file; refilled after an edit in the background; marked "out of date" until then | A14 E3 |
| Z3 | **Isolate**: default 0 = use the rules; a larger number wins, a smaller is ignored | Same: max(isolate, rule, class) | A6 |
| Z4 | **Rank** 1 to 6, default 1: 1 is the strongest; a lower rank number cuts itself out of a higher one. Two pours of equal rank and different nets overlap: a DRC error | Same. KiCad's zone **priority is the other way round** (higher number wins): convert on the way in and out | A6 B7 |
| Z5 | **Orphans** off (default): islands without connection go away | Same | A6 |
| Z6 | **Thermals** on (default): pads join by spokes; the gap is a design preference (Supply), vias get none by default (Guess). The spoke's width follows the pad's size, at least the pour's Width and at most twice it | Four spokes, gap 10 mil (Guess), that width rule, and never wider than the pad: Fusion had shorts from spokes wider than their pad | A6 A10 F10 |
| Z7 | **Width** = the line that draws the edge: nothing thinner than it is filled, corners are as round as it. Style Solid, Hatch (with Spacing), Cutout (a hole in every pour of the layer) | Solid and Cutout; Hatch later. Keep the minimum width: slivers are what fabs reject | A6 |
| Z8 | A pour does not count its own net's traces as obstacles; restrict areas cut it on their layer | Same | A6 A14 |

### 4.4 Rules, classes, live DRC, layers

Since about 2024 Fusion's rules are **rows in categories**, not EAGLE's dialog with fixed tabs. The old tabs (Layers, Clearance, Distance, Sizes, Annular
Ring, Shapes, Supply, Masks, Misc) still show in parts of the help. We build the new form [A7 B2].

- **General rules**: one per category, for everything, cannot be scoped. **Custom rules**: scoped by net class, signal, differential pair, layer,
  component, via, pour...; always before general ones, checked by priority: the **first that matches** applies (put the strictest first).
- A category is *unary* (one object) or *binary* (two objects). Values: **Minimum** (below it: DRC error) and **Preferred** (what routing uses; not less than Minimum).
- **Net classes** are only groups now. New classes: name, nets, the plus button; every net starts in the default class. EAGLE's class had width, drill and a clearance matrix; Fusion's width still comes from the class [S2], spacing between classes from custom rules.

| Category [A7] | Kind | Our default | Default's source |
|---|---|---|---|
| Copper Clearance (different signals) | binary, min + preferred | min 6 mil, preferred 8 mil | Guess |
| Copper Width | unary, min + preferred | min 6 mil (0.1524 mm), preferred 10 mil | min: S2; preferred: Guess |
| Board Outline Clearance | binary | 40 mil in EAGLE; we use 0.3 mm | Guess (most fabs ask 0.2 to 0.3 mm) |
| Drill Size | unary | 0.35 mm | Guess (EAGLE) |
| Drill Clearance (hole to hole) | binary | 6 mil in EAGLE; we use 0.25 mm | Guess (fabs) |
| Annular Ring | unary, min only | 25 % of the drill; at least 10 mil pads, 8 mil vias, 4 mil micro vias; at most 20 mil | A7; max: Guess |
| Solder Mask Opening; Stencil Opening | unary, min only | mask 4 mil larger all round; paste 0 (= the pad) | EAGLE 4.1 and 5 manuals (user.eng.umd.edu/~neil/cots/eaglemanual.pdf) |
| Solder Mask to Silkscreen Clearance | binary | 0 = not checked, warning only | Guess |
| Via Restrict Clearance; restrict areas | binary | 0 | Guess |

Also found by DRC whatever the rules: overlap of two nets (short), airwire left (unrouted), trace of no net, stop-mask missing, outline not closed, part over the edge [partly A7, Guess].
In EAGLE a pad's copper = drill + 2 x ring unless the library gives a larger one: **the rule changes the pad**. We store real pad sizes (as KiCad does) and only check the ring.

- **Live DRC** runs by itself at the **end** of each edit, not during the drag; DRC (`Ctrl+D`, "Check Design Rules") checks everything. Both fill the Errors panel; a line shows the
  place and links to its rule; Approve as in ERC [A7]. Build: check only what is near the changed object live, everything on DRC, and always everything before an export.
- **Layer stack**: number of copper layers (2 or 4 usual, up to 64), copper weight, dielectrics (core / prepreg), finish, blind / buried spans [A7]. Our defaults (Guess): 2 layers, 1.6 mm board, 35 µm copper, 1 oz. The total sets the 3D board's thickness [A9].
- **Layer numbers** (EAGLE's, still in files): Top 1, inner **2 and 15** on a 4-layer board (not 2 and 3), Bottom 16, Pads 17, Vias 18, Unrouted 19, Dimension 20, tPlace / bPlace 21 / 22,
  tNames 25 / 26, tValues 27 / 28, tStop 29 / 30, tCream 31 / 32 (now Stencil Top / Bottom), tKeepout 39 / 40, tRestrict 41 / 42, vRestrict 43, Drills 44, Holes 45, Milling 46, tDocu 51 / 52 [B9; 19, 25 to 28, 39 to 43, 52: Guess].
  Names people see now: Copper Top, Soldermask Top, StencilTop, m1 BoardOutline, m6 Milling, d2 Document... Colours: top red, bottom blue, airwires yellow (Guess).

## 5. Library

| # | Fusion behaviour | Build | Src |
|---|---|---|---|
| L1 | A library holds **Components**, **Symbols**, **Footprints**, **Packages** (3D). A component joins a symbol with one or more footprints; each pairing is a **variant**, with an optional 3D package | Same four lists. This is KiCad's model turned round: there a symbol names one footprint and filters; importing makes a component with one variant | A10 |
| L2 | Public libraries are read-only; to change a part, copy it to a library of your own | Our bundled library is read-only too; "Copy to my library" | A10 |
| L3 | Content Manager panel lists the library's items; double-click opens one in its editor | Same, in the browser | A10 |
| L4 | New Component: add symbols (gates), New variant: choose a footprint and name it, **Connect**: a list of pins, a list of pads, pair them (one pin may have several pads); a green tick when all pins are paired | Same; "Connect by name" does all with equal names. A component that is not fully connected cannot be placed, and says why | S5 |
| L5 | Prefix (R, C, U...); Value on / off (on: the value is the person's, off: it is the component's name); description; attributes (MPN, manufacturer) | Same fields | S5 A10; value: Guess |
| L6 | Pin: direction, function (none, dot, clock, dot + clock), length, visible (off, pad, pin, both), swap level, turn 0 / 90 / 180 / 270. The **connecting end** is the one drawn with a ring | Same; lengths 0, 2.54, 5.08, 7.62 mm | A10; lengths: Guess |
| L7 | SMD pad (`P`): width, height, roundness, layer; PTH pad: drill, diameter, shape (round, square, octagon, long, offset); arrays of either, named in the order placed | Same; pad 1 square by default | A10 A2 |
| L8 | Package editor: a 3D design with the footprint shown; insert a STEP or model it, align it to the pads; **Align Package** since November 2026 | Pick a STEP or a body of ours; offset X Y Z, turn X Y Z; first guess: bounding box centred on the pads, bottom on the board | A14 S5 |
| L9 | **Package Generator**: choose a family, type the data sheet's sizes, Update Preview, Finish: footprint and 3D package together | Chip (0402 to 2512), SOT-23, SOIC, QFP, QFN, DIP, pin header, axial, radial, LED. Pad sizes by IPC-7351's published formulas, density level nominal. Fusion has about 50 families | A10 B8; count: a third party's page (Adom wiki) |
| L10 | Library Manager: which libraries are searched; Update Design from All Libraries | Same, later | A1 B6 |

Placing data the footprint needs: silkscreen outline, name (>NAME), value (>VALUE), a pin 1 mark, courtyard, origin at the middle of the body (pick and place takes the origin) [Guess].

## 6. 3D PCB and the link

| # | Fusion behaviour | Build | Src |
|---|---|---|---|
| T1 | **Push to 3D PCB** (from the 2D PCB) makes or updates a 3D board: board outline sketch, board body (thickness from the layer stack), each component's 3D package, copper and mask as pictures on the faces, not solids (faster) | Same: a component with a body and one component per part. Copper as a picture; "copper as bodies" an option later | A9 B3 |
| T2 | A part without a 3D package becomes a plain **box** the size of its footprint, and is listed with a warning | Same: grey box, 1 mm high (Guess), and the list | A9 F6 |
| T3 | 3D PCB Settings (PCB drop-down in the 3D PCB, not in the push dialog any more): what to include: copper, mask, silkscreen, components without a model... | One settings dialog, on the 3D side | S3 |
| T4 | On the 3D side (a hole made as an ordinary cut does not reach the 2D board, only PCB Hole and the outline do [F12]): Move (typed X, Y and angle), Flip 3D PCB Component, PCB Hole (At Point / From Sketch, diameter, distances), edit the outline sketch. **Push to 2D PCB** sends moves, flips, holes and outline back and opens the 2D board | Same | A9 A1 |
| T5 | Neither side changes by itself: **a push is a deliberate act**, both ways; a side that is behind is marked out of date | Luca asks that both sides *update*. Build: automatic when only one side changed; ask when both did. Never overwrite silently | A9; rule: ours |
| T6 | Move there takes X, Y and an angle: a part stays on the board's face, no Z, no tilt | Clamp to the board; refuse tilt with why (an ordinary Move/Copy or a joint could tilt it) | A1 |
| T7 | Moved parts take no traces with them: airwires come back in 2D | Same, "3 traces to redo" | Guess |
| T8 | The 3D PCB is a design like any other: inserted in an assembly, jointed, interference checked. In context edits: Edit in Place, then Sync Assembly Context | Insert as a linked component; joints on the board survive a push: keep the board's origin and the ids of the parts | B3 |
| T9 | Known trouble: a push that moved and turned the board and broke assemblies using it | A test: push twice, the board's placement and every joint unchanged | F4 |
| T10 | Copper lies on top of the board body; parts stand on the face of their side; bottom parts are turned over about the board's Y axis | X mirrored for the bottom side; the turn angle's sign flips. Test with an asymmetric connector at 0, 90 and 30 degrees, both sides | Guess |

## 7. Outputs

MANUFACTURING tab: CAM Preview (board seen as made), CAM Processor (jobs), Export Gerber, NC Drill, Assembly and Drawing Outputs (all at once, a ZIP), Export ODB++ [A11 B4].

| Output | Fusion | Build |
|---|---|---|
| Gerber | RS-274X by default, X2 offered; folders `GerberFiles`, `DrillFiles`, `Assembly` (names: Guess; subfolders per kind: B4) | X2 attributes in RS-274X files, 4.6 format, mm |
| Names | `copper_top_l1.gbr`, `copper_inner_l2.gbr`, `copper_bottom_l4.gbr`, `soldermask_top.gbr`, `solderpaste_top.gbr`, `silkscreen_top.gbr`, `profile.gbr` (upper / lower case varies) [B4 F7] | The same names, lower case, with `_bottom` |
| Drill | Excellon `.xln`, 3.3 format, no leading zeros [B4] | Metric, decimal points (no zero trouble); plated and not plated in two files, as fabs prefer (Guess) |
| BOM | Text from the schematic, `<design>.txt` [B4]; EAGLE's: by part, or by value with Qty, Value, Device, Package, Parts [E4] | CSV by value: Qty, Value, Component, Footprint, Parts, then attributes (MPN). Power symbols left out; "Do not populate" left out |
| Pick and place | `<design>_front.txt`, `_back.txt` [B4]; Name, X, Y, angle, value, package; through-hole parts are **left out** unless another script is run, units and side column are a steady complaint [E4 F14] | CSV front and back: Designator, X, Y, Layer, Rotation, Value, Footprint; option Include Through-Hole (on). The unit is in the header. mm, from the board's origin; angle counter-clockwise from above |
| ODB++ | .tgz / .zip / .tar [A11] | Greyed: later |
| Before export | The page advises: run DRC, look at the preview, ask the fab [A11] | DRC runs by itself (it can be skipped, which is said); errors stand in red beside the preview and never block. Pours are refilled for the files, the design stays as it is |
| Preview | CAM Preview: the board seen as made [A11] | The same window as the export: each file read back by a reader of its own (`ecad/gerber_read.py`), and the board put together from them, from above and below |
| Drawing | Assembly and drawing outputs | One PDF: both sides at 1:1 with a 50 mm line to measure (smaller only when A3 has no room; then it says so) |

Neither the layer stack nor the thickness is in Fusion's Gerbers [B4]: we write a small `README.txt` / Gerber job file.
Mask Gerbers are **negative by meaning** (drawn = opening). Silkscreen is cut where the mask opens (Guess). Compare each file with `kicad-cli`.

## 8. Later: autorouter, SPICE, import

| Feature | Behaviour | Src |
|---|---|---|
| Autorouter | Main Setup: preferred direction per layer (horizontal, vertical, diagonal, none, N/A = layer off), routing grid (min 0.02 mm, 50 mil in the old file), Effort (low, medium, high: more = more variants), TopRouter (gridless, fewer vias). Then a list of variants with % done and vias: Start, look at each, End Job keeps the chosen one. What is already routed stays | A13 |
| SPICE | Map parts to models, Add Model (asks to turn GND into node 0; ticks per part), Voltage Probe on nets (not on ground), Phase Probe (AC only), Source Setup by right-click; Simulate: Operating Point, DC Sweep, AC Sweep, Transient. Engine: ngspice (its libraries bear the name). Ours: own program, called when installed; licence to check | A13 |
| KiCad import | Project, schematic, board, symbol and footprint, version 7 or newer; several schematic files become sheets (recommended) or modules; grid settings are not taken over | A13 |
| Scripts | Run ULP, Run Script: ours are the AI tools and the code workspace | A1 |

## 9. What a builder gets wrong first

1. **Same name = same net**, over all sheets. Labels only show. Two "GND" symbols are connected with nothing drawn between them.
2. **Minimum and Preferred** are two numbers: route by one, judge by the other.
3. **Rank against priority**: Fusion's low number wins, KiCad's high number wins.
4. **Bottom side is seen through the board**: text is mirrored, the angle's sign changes. Gerber and pick and place each need their own check.
5. **Y points up** in Fusion, EAGLE and Gerber; **down** in KiCad's files. Convert once, at the file's edge, never in the core.
6. Inner layers of a 4-layer EAGLE board are **2 and 15**.
7. Units: libraries in inches (2.54 and 1.27 mm grids), modern chips in mm. Store whole nanometres as KiCad does: no rounding of touching ends.
8. One click-tool stays active until Esc (place, net, route), unlike DESIGN's dialogs with OK.
9. The key `R` is Net in one editor and Route in the next.
10. A placed part is a **copy** of the library's part.
11. Fusion's 2D and 3D boards are kept equal by hand, in the right order. That is its users' most frequent complaint in the forum threads found: the link is where we can be better, and where mistakes hurt most.
