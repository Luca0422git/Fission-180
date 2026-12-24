# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the ELECTRONICS workspace. SCHEMATIC below is the tab of the schematic (electronics_sch_ui.py, electronics_sim_ui.py and
the commands of electronics_ui.py that stand on it); BOARD is the 2D PCB's
(electronics_pcb_ui.py, the files' and the maker's windows), BOARD_3D the 3D PCB's, LIBRARY the library editor's.

One entry per ribbon command id: "summary" (the small tooltip), "what", "steps", "tips" and "picture" (a file in
fission180/icons/tips/, made by tools/fission180/tip_pictures_electronics.py). The texts describe what Fission 180's own
commands do."""


def _tip(summary, what, steps, picture, *tips):
    return {"summary": summary, "what": what, "steps": list(steps), "tips": list(tips), "picture": "elec_%s.png" % picture}


SCHEMATIC = {
    # ------------------------------------------------------------------ SWITCH
    "Fission180_NewElectronicsDesign": _tip(
        "Start a circuit in this design: a schematic and a circuit board that belong together.",
        "The schematic says how the parts are connected, the 2D PCB where they sit and where the copper runs, the 3D PCB shows the board "
        "in your design. All of it is in one file, and a change on one side reaches the others.",
        ["Click New Electronics Design: the schematic opens in a tab of its own.", "Place the parts and connect their pins.",
         "Switch to PCB Document brings them to the board."],
        "new", "It stands in the browser under Electronics: a double click opens its schematic, board or library.",
        "One design can hold several circuits.",
    ),
    "Fission180_ElecSwitchPCB": _tip(
        "Go to the circuit board that belongs to this schematic.",
        "The first time the schematic's parts come to the board, side by side, joined by thin lines (airwires) that show what has to be "
        "connected. After that the board follows every change of the schematic by itself.",
        ["Click Switch to PCB Document (Ctrl+2).", "Draw the board's outline with Board Shape.", "Move the parts onto it and route the airwires."],
        "switch_pcb", "Ctrl+1 goes back to the schematic.", "A part chosen on one side lights up on the other.",
    ),
    "Fission180_ElecSwitchSchematic": _tip(
        "Go to the schematic that belongs to this board.",
        "The schematic opens in its own tab, or comes to the front when it is open. What you change there reaches the board by itself.",
        ["Click Switch to Schematic Document (Ctrl+1).", "Change the circuit.", "Ctrl+2 goes back to the board."],
        "switch_sch", "A part chosen on one side lights up on the other.",
    ),
    "Fission180_Elec3DPCB": _tip(
        "Show the board with its parts in the design's 3D view.",
        "The board is a component of your design: its real thickness, its outline and a 3D model of every part that has one. A case built "
        "round it follows when the outline or a connector moves.",
        ["Give the board an outline in the 2D PCB.", "Click 3D PCB: the board shows in the 3D view.", "Build the case round it as usual."],
        "board3d", "The 3D board follows the 2D board by itself.",
    ),
    # ------------------------------------------------------------------ PLACE
    "Fission180_ElecSchPlace": _tip(
        "Find a part in the library and place it on the sheet.",
        "The Place panel lists the parts by kind, with a picture of the symbol and of the footprint (its pads on the board). The part hangs on "
        "the pointer until you click; each click places another one with the next free number.",
        ["Click Place Component (A).", "Type part of its name, for example resistor 0805.", "Press Enter, or click Place.",
         "Right click or R turns it, a click places it.", "Esc ends it."],
        "place", "GND, +5V and other supplies are in the same list: type gnd.", "A pin placed on another pin is joined to it.",
    ),
    "Fission180_ElecSchMove": _tip(
        "Move what is chosen; its wires follow and stay connected.",
        "Parts, wires, labels, names and values can be moved. The wires stretch along with right angles, so no connection is lost, and the "
        "picture shows the result while you move.",
        ["Click a part, or drag a window round several.", "Click Move (M), then click where to take hold.", "Click the new place."],
        "move", "Dragging a part does the same without the command.", "While moving, a right click turns it.",
        "The arrow keys move what hangs on the pointer by one step of the grid.",
    ),
    # ------------------------------------------------------------------ CONNECT
    "Fission180_ElecSchNet": _tip(
        "Connect pins with wires: everything joined together is one net.",
        "Click a pin, then the pin or wire it goes to. The wire finds a way with right angles that keeps off other pins; a click in between "
        "puts down a corner where you want one.",
        ["Click Net (R).", "Click the first pin.", "Click corners if you want some.", "Click the other pin, or a wire: that ends it."],
        "net", "Right click takes another way round the corner.", "A double click ends the wire in the open.", "Backspace takes back the last corner.",
    ),
    "Fission180_ElecSchName": _tip(
        "Name a net or a part.",
        "A net's name shows as a label on it. Nets of the same name are one net, also without a wire between them and on another sheet. "
        "Without a name of your own a net gets one from its pins.",
        ["Click Name (N).", "Click a net or a part.", "Type the name and press Enter."],
        "name", "Name supplies clearly: GND, +5V, VBAT.", "The Inspector says whether the name goes to this piece, this sheet or the whole net.",
    ),
    "Fission180_ElecSchLabel": _tip(
        "Show a net's name on the sheet, or join nets by a name.",
        "A label on a wire or a pin gives it the net's name. Two labels with the same name join their nets on every sheet: that saves long wires "
        "across the drawing.",
        ["Click Label.", "Move to a net; right click or R turns the label.", "Click: a net without a name asks for one."],
        "label", "The Inspector's Counts makes a label count on this sheet only.",
    ),
    "Fission180_ElecSchJunction": _tip(
        "Join two nets where their wires cross.",
        "Wires that only cross are not connected. A junction, the round dot, makes them one net. Where a wire ends on another one the dot comes "
        "by itself.",
        ["Click Junction.", "Click the place where the two wires cross."],
        "junction", "No dot, no connection: look for it when a net does not do what you expect.",
    ),
    "Fission180_ElecSchNoConnect": _tip(
        "Mark a pin that stays open on purpose.",
        "The cross tells the check (ERC) and whoever reads the schematic that nothing was forgotten here. The pin is left out of the "
        "check's list from then on.",
        ["Click No Connect.", "Click each pin that is not used.", "Click a cross again to take it away."],
        "no_connect", "In the Errors list, Mark as Unused does the same for one pin.",
    ),
    "Fission180_ElecSchNetBreakout": _tip(
        "Give every open pin of a part a short wire with a name.",
        "For chips with many pins: instead of drawing long wires you work with names. Each open pin gets a short wire and a label "
        "made of the part's and the pin's name, such as U1_OUT; connected pins are left as they are.",
        ["Click Net Breakout.", "Click the part.", "Give the same names to the pins they go to."],
        "net_breakout", "N changes a label's name.",
    ),
    "Fission180_ElecSchBus": _tip(
        "Draw several nets as one thick line.",
        "A bus is a bundle of nets, for example D[0..7] for eight data lines. It keeps the drawing readable; the single nets come out of it "
        "with their names.",
        ["Click Bus.", "Click corner by corner; a double click ends it.", "Name it with N, for example D[0..7].", "Take the nets out with Bus Breakout."],
        "bus", "The name says what is in it: D[0..7] is D0 to D7.",
    ),
    "Fission180_ElecSchBusBreakout": _tip(
        "Bring the single nets out of a bus, each with its name.",
        "One click draws a short wire with a label for every net of the bus. Then you connect the wires to the pins.",
        ["Name the bus first, for example D[0..3].", "Click Bus Breakout.", "Click the bus where its first net comes out."],
        "bus_breakout", "Members you do not need can be deleted.",
    ),
    "Fission180_ElecSchModule": _tip(
        "A box on the sheet with a page of its own behind it.",
        "Put a part of the circuit that belongs together, a supply or an amplifier, on a page of its own. On the sheet above it is one box "
        "whose pins (ports) are what goes in and out.",
        ["Click Module.", "Click two opposite corners of the box.", "Type its name.", "Double-click the box to open its page."],
        "module", "A box can be copied: the same circuit is used twice then.",
    ),
    "Fission180_ElecSchPort": _tip(
        "Lead a net out of a module, to a pin on its box.",
        "A port on a module's page appears as a pin on the module's box on the sheet above. There you connect it like the pin of a part.",
        ["Open the module's page with a double click on its box.", "Click Port, then the net.", "Type the port's name and press Enter."],
        "port", "On ordinary sheets you need no ports: nets join by their names.",
    ),
    "Fission180_ElecSchClass": _tip(
        "Put a net into a net class: its own widths and clearances on the board.",
        "A class such as Power gives its nets wider traces and larger vias. Set here in the schematic, it counts on the board from the "
        "next change on.",
        ["Click Class, then a net.", "Choose a class, or New Class and type a name.", "Set its widths in the 2D PCB under Net Classes."],
        "class", "Right-click a net > Class does the same.",
    ),
    # ------------------------------------------------------------------ MODIFY
    "Fission180_ElecSchRotate": _tip(
        "Turn what is chosen by 90 degrees.",
        "The wires follow and stay connected. Names and values stay readable: they are not turned upside down.",
        ["Choose one or several parts.", "Click Rotate."], "rotate", "While a part hangs on the pointer a right click turns it.",
    ),
    "Fission180_ElecSchMirror": _tip(
        "Turn what is chosen over, left to right.",
        "Handy when the pins of a part look the wrong way. Only the drawing changes: the part on the board is not mirrored.",
        ["Choose one or several parts.", "Click Mirror."], "mirror", "Texts stay readable.",
    ),
    "Fission180_ElecSchAlign": _tip(
        "Bring parts into line, or onto the grid.",
        "Lines up parts, labels and boxes by their left, right, top or bottom, or by their middle. The wires follow.",
        ["Choose two or more things.", "Click Align.", "Choose the side in the menu."],
        "align", "To the Grid helps with parts from another program whose pins lie beside the grid.",
    ),
    "Fission180_ElecSchValue": _tip(
        "Change a part's value: 330, 100n, NE555.",
        "The value is what you order: ohms for a resistor, farads for a capacitor, the type for a chip. It goes to the board, into the parts "
        "list and into the simulation.",
        ["Click a part.", "Click Value (V).", "Type the value and press Enter."],
        "value", "4k7 is 4700 ohms, 100n is 0.1 microfarad.", "With several parts chosen the Inspector changes them all at once.",
    ),
    "Fission180_ElecSchAttribute": _tip(
        "The further fields of a part: part number, maker, your own.",
        "What you write here goes into the parts list (BOM), so that whoever orders or assembles knows exactly which part is meant.",
        ["Click Attribute, then a part.", "Type into the table in the Inspector.", "The last row adds a field of your own."],
        "attribute", "Several parts chosen: one edit changes all.",
    ),
    "Fission180_ElecSchReplace": _tip(
        "Put another part from the library in the place of one.",
        "The new part keeps the place, the name and the connections: pins of the same number or name get the same nets.",
        ["Click Replace, then the part.", "Choose the new part in the Place panel.", "Press Enter, or click Place."],
        "replace", "This is how a resistor gets another size: 0805 to 0603.",
    ),
    "Fission180_ElecSchGateSwap": _tip(
        "Two units of one part change places.",
        "Some chips hold the same thing several times, for example two amplifiers. When their traces cross on the board, "
        "swapping the two is easier than routing round.",
        ["Click Gate Swap.", "Click one unit, for example U1A.", "Click the other unit of the same part, U1B."],
        "gate_swap", "The board's airwires change with it.",
    ),
    "Fission180_ElecSchRenumber": _tip(
        "Number all parts anew, from the left to the right.",
        "After much adding and deleting the numbers have gaps. This gives the parts R1, R2 and so on in the order in which you read the sheet; the board "
        "takes the new names over.",
        ["Click Renumber Designators.", "Check the new names; Ctrl+Z brings the old ones back."],
        "renumber", "Do it before you order: the numbers are printed on the board.",
    ),
    "Fission180_ElecSchPinSwap": _tip(
        "Let two pins of a part change places, and their nets with them.",
        "Many parts have pins that do the same: the inputs of a gate, the ends of a resistor, the free pins of a controller. Where two nets cross on the "
        "board, swapping such pins can uncross them.",
        ["Look in the data sheet whether the part allows it.", "Click Pin Swap.", "Click the end of one pin, then the end of the other."],
        "pin_swap", "Only pins of the same kind can be swapped.", "For whole gates of a chip there is Gate Swap.", "Update Design from All Libraries draws the part as its library has it: it tells which pins moved back.",
    ),
    "Fission180_ElecSchSplit": _tip(
        "Put a corner into a wire and lead it another way.",
        "One end of the wire stays as it is, the other part moves over with right angles. What the wire is joined to stays the same: a place where it "
        "would touch another net is refused.",
        ["Click Split.", "Click the wire where the corner should be.", "Click where it should go."],
        "sch_split", "A right click takes the other end along instead.", "Hold Shift for a slanted wire straight to the pointer.",
    ),
    "Fission180_ElecSchMiter": _tip(
        "Cut the corner of a wire off, or make it a corner again.",
        "The corner becomes a short slanted piece. It is only the drawing: the net stays the same.",
        ["Click Miter.", "Click the corner of a wire.", "Click the slanted piece to get the corner back."],
        "sch_miter",
    ),
    "Fission180_ElecSchOptimize": _tip(
        "Put this sheet's wires in order; no connection changes.",
        "Needless corners go, pieces in one line become one wire, and dots stand where three wires meet. If anything would be connected "
        "differently afterwards, nothing is done.",
        ["Click Optimize.", "The line under the sheet says how many wires changed."],
        "optimize", "Useful for schematics that come from another program.",
    ),
    "Fission180_ElecSchDelete": _tip(
        "Take away what is chosen, from the board too.",
        "A part that goes from the schematic goes from the board as well, with traces that lead nowhere then. A line under the sheet says "
        "what went. Undo brings all of it back at once.",
        ["Choose what is to go.", "Click Delete (Del)."], "delete", "A chosen name or value is only hidden: its part keeps it.",
    ),
    # ------------------------------------------------------------------ DOCUMENT
    "Fission180_ElecSchLine": _tip(
        "Draw a line: decoration, it connects nothing.",
        "For frames and notes on the sheet. Lines that connect pins are nets: use Net for those.",
        ["Click Line.", "Click corner by corner.", "A double click or Enter ends it."], "line", "Solid, dashes or dots: the Inspector has it.",
    ),
    "Fission180_ElecSchText": _tip(
        "Write on the sheet.",
        "Say what a part of the circuit does, which jumper to set, what current flows. A text connects nothing.",
        ["Click Text (T).", "Click where it goes.", "Type and press Enter; \\n begins a new line."],
        "text", "Double-click a text to change it.", "${TITLE} or a variable of the project is filled in when it is shown.",
    ),
    "Fission180_ElecSchArc": _tip(
        "Draw an arc: decoration.", "For drawings and notes on the sheet; it connects nothing.",
        ["Click Arc.", "Click its two ends.", "Click a point in between that it goes through."], "arc", "Solid, dashes or dots: the Inspector has it.",
    ),
    "Fission180_ElecSchCircle": _tip(
        "Draw a circle: decoration.", "For drawings and notes on the sheet; it connects nothing.",
        ["Click Circle.", "Click the middle.", "Click a point on the circle."], "circle", "Solid, dashes or dots: the Inspector has it.",
    ),
    "Fission180_ElecSchRectangle": _tip(
        "Draw a rectangle: decoration.", "A frame round parts that belong together makes a sheet easier to read. It connects nothing.",
        ["Click Rectangle.", "Click two opposite corners."], "rectangle", "Write into it with Text: Power supply, Sensor...",
    ),
    "Fission180_ElecSchPolygon": _tip(
        "Draw a closed shape: decoration.", "For drawings and notes on the sheet; it connects nothing.",
        ["Click Polygon Shape.", "Click corner by corner.", "A double click or Enter closes it."], "polygon", "Solid, dashes or dots: the Inspector has it.",
    ),
    # ------------------------------------------------------------------ VALIDATE
    "Fission180_ElecSchERC": _tip(
        "Check the schematic: open pins, outputs joined together, missing supplies.",
        "ERC means electrical rules check. It reads the whole schematic, all sheets, and lists what is probably a mistake. The places are "
        "marked on the sheet.",
        ["Click ERC (Ctrl+E).", "Click a line in the list: the sheet goes there.", "Repair it, or click the button the list offers.",
         "Approve what is meant so."],
        "erc", "Nothing feeds the net: click Add Power Flag where the power comes in.", "Live checks again after every change.",
    ),
    "Fission180_ElecSchErrors": _tip(
        "Show what the check found.",
        "The list of the last ERC, errors first. What you approved stays in the list under a heading of its own and is not counted.",
        ["Click Errors.", "Click a line to go there.", "Approve takes a line off the list, Disapprove puts it back."],
        "errors", "Some lines have a button that puts them right.",
    ),
    # ------------------------------------------------------------------ SIMULATE
    "Fission180_ElecSimulate": _tip(
        "Work the circuit out: at rest, over time or over frequency.",
        "Computes voltages and currents before you build anything. At rest the voltages stand beside the nets; over time or frequency "
        "they are curves under the sheet.",
        ["Give the circuit a GND and a supply.", "Click Simulate: the panel opens.", "Choose what to work out, then click Simulate in the panel.",
         "Read the verdict: which part gets more than it stands. A click on a line shows the part."],
        "simulate", "Microcontrollers and other parts without a model are left out: the verdict says so, with what the ERC finds about them.",
    ),
    "Fission180_ElecSimVoltage": _tip(
        "Click nets to see their voltage, or parts to see their current.",
        "Each net you click gets a curve of its own colour in the plot under the sheet.",
        ["Click Voltage Probe.", "Click a net, or a part.", "Click Simulate: the curves show."],
        "probe_v", "Right-click a curve in the plot to remove it.",
    ),
    "Fission180_ElecSimPhase": _tip(
        "Click nets whose phase you want to see over frequency.",
        "Shows by how much a signal lags behind the source at each frequency. It belongs to the analysis over frequency, for filters and "
        "amplifiers.",
        ["Choose Over frequency in the Simulate panel.", "Click Phase Probe, then a net.", "Click Simulate."], "probe_phase",
        "Use it together with Voltage Probe on the same net.",
    ),
    "Fission180_ElecSimSource": _tip(
        "Say what supplies the circuit: steady, sine or square.",
        "A supply symbol such as +5V is a steady source by itself. For a signal, choose a net and say what comes in there.",
        ["Click Source Setup.", "Click the net the signal comes in at.", "Choose the kind and type its values."],
        "source", "Text of your own in SPICE's language works too.",
    ),
    "Fission180_ElecSimModel": _tip(
        "Say what a part does in the simulation.",
        "The usual parts have a model, also regulators, the NE555 and simple logic gates. Give another part a kind with its values, or the "
        "SPICE text its maker offers.",
        ["Click Add Model, then a part.", "Choose its kind, or paste the maker's text.", "Say which pin of the part is which end of the model."],
        "model", "The model stays with the part and is saved with the design.",
    ),
    # ------------------------------------------------------------------ AUTOMATE, LIBRARY
    "Fission180_ElecSchScript": _tip(
        "Run a file with a list of operations: parts, nets and connections in one step.",
        "The file is JSON: a list such as place, connect and name, the same ones the assistant works with. All of it is one step of Undo. If one "
        "operation cannot be done, nothing is changed and you read why.",
        ["Click Run Script.", "Choose the .json file.", "Read under the sheet what was done."],
        "script", "The operations are those of the assistant's tool electronics_schematic (docs/ai).",
    ),
    "Fission180_ElecLibrary": _tip(
        "Look at and edit symbols, footprints and parts.",
        "A part in the library is a symbol for the schematic, a footprint for the board and a 3D model. Here you make parts that are "
        "missing, from their data sheet, or bring in a KiCad library.",
        ["Click Open Library Manager.", "Choose a library, then a part.", "Look at its symbol, footprint and 3D model, or edit a copy."],
        "library", "Compare a footprint with the data sheet before you order a board.",
    ),
    # ------------------------------------------------------------------ SELECT
    "Fission180_ElecSchSelect": _tip(
        "Leave the tool and choose things.",
        "A click chooses one thing, a window everything in it. What is chosen can be moved, turned, copied and changed in the Inspector.",
        ["Click Select, or press Esc.", "Click a part or a net, or drag a window.", "Ctrl and click adds one or takes it away."],
        "select", "A window drawn from right to left takes everything it touches.",
    ),
    "Fission180_ElecSchInfo": _tip(
        "What is chosen: its name, its value, its pins and their nets.",
        "Opens the Inspector. There you read and change what is chosen; with nothing chosen it shows the sheet's paper and title block.",
        ["Click a part or a net.", "Click Info."], "info", "Several parts chosen: one edit changes all of them.",
    ),
    "Fission180_ElecSchFind": _tip(
        "Find a part or a net and light it.",
        "Lists every part and every net of the whole design. A click goes to its sheet and lights it up.",
        ["Click Show (Ctrl+F).", "Type part of a name: R1, GND, NE555.", "Click a line to go there."], "find",
        "The list switches between components and nets at the top.",
    ),
    "Fission180_ElecSchGrid": _tip(
        "The grid that things snap to.",
        "Pins and wires meet on the grid of 0.1 inch (2.54 mm): that is what most parts are drawn on. A finer grid is for texts and lines.",
        ["Click Grid Settings.", "Choose the step.", "Choose whether the grid shows."], "grid", "Keep 0.1 inch for parts and nets, or pins will not meet.",
    ),
    "Fission180_ElecSchLayers": _tip(
        "Choose which kinds of things show on the sheet.",
        "Hide names, notes, the frame or the marks to see the rest better. Only this window changes, nothing in the design.",
        ["Click Display Layers.", "Click a kind to hide or show it."], "layers", "Show All brings everything back.",
    ),
}
BOARD = {
    # ------------------------------------------------------------------ SWITCH
    "Fission180_ElecPush3DOptions": _tip(
        "Show the 3D board and choose what is on it.",
        "The 3D board follows the 2D PCB by itself. Here you say how much of it shows: traces and print as a picture, copper as bodies, parts "
        "from your own 3D models.",
        ["Click Push to 3D PCB with Options: the 3D view comes to the front.", "Tick what the board shows, then click OK."],
        "push3d_options", "Copper as bodies takes longer to build: use it for what is exported or simulated.",
    ),
    "Fission180_ElecPcbUpdate": _tip(
        "Bring what is new in the schematic to the board, after a look at the list.",
        "A window lists new parts, parts that are gone, other packages, values and nets. What you placed and routed stays where it is. "
        "The board follows most changes by itself; this shows what is still open.",
        ["Click Update from Schematic.", "Read the list.", "Click Update."],
        "update", "Ctrl+Z takes the whole update back.",
    ),
    "Fission180_ElecImport": _tip(
        "Bring a KiCad or EAGLE design, or a library, into this design.",
        "Schematic, board, rules and libraries come in together and can be edited here. The files on your disk are not changed. What "
        "Fission 180 does not know in a KiCad file it keeps, and it tells you so.",
        ["Click Import Electronics.", "Choose the project or schematic file.", "Read the notes, then work on as usual."],
        "import", "A .kicad_sym, .kicad_mod or .lbr file adds parts to the design's library.",
    ),
    "Fission180_ElecExportKiCad": _tip(
        "Write the electronics design as a KiCad project.",
        "The folder gets the schematic, the board, the rules and the libraries as KiCad's own files. Someone with KiCad can go on "
        "with it, or you check the board there.",
        ["Click Export KiCad Project.", "Choose a folder.", "Open the .kicad_pro file in KiCad."],
        "export_kicad", "Files that are there already are only replaced after you agree.",
    ),
    # ------------------------------------------------------------------ PLACE
    "Fission180_ElecPcbShape": _tip(
        "Draw the board's outline or a cutout, or take it from a sketch.",
        "The outline is where the board is cut. A rectangle, a circle or any polygon can be drawn. Taken from a sketch, the outline follows it: change the "
        "sketch and the board changes.",
        ["Click Board Shape.", "Choose the shape and the corner radius in the Inspector.", "Click a corner, then the opposite one, or type 40 x 30."],
        "board_shape", "Makes: A cutout gives a hole inside the board.", "From a Sketch... takes a closed sketch of the design.",
    ),
    "Fission180_ElecPcbMove": _tip(
        "Move parts on the board; their airwires and traces follow.",
        "A click picks a part up, the next click puts it down on the grid. The airwires show while you move which way is short. "
        "What comes too close to something else is marked at once.",
        ["Press M, or drag a part directly.", "Right-click turns it by 90 degrees.", "Click where it goes."],
        "pcb_move", "The middle mouse button turns the part over to the other side.", "While it hangs on the pointer the arrow keys move it by a step of the grid.",
    ),
    "Fission180_ElecPcbHole": _tip(
        "Make a hole for a screw, bare or with a ring of copper.",
        "Each click makes a hole. It goes through the board in the 3D view too, and into the drill file.",
        ["Click Hole.", "Type the size in the Inspector: 3.2 mm for M3.", "Click where the hole goes."],
        "pcb_hole", "With a copper ring the hole can carry a signal, often GND.",
    ),
    "Fission180_ElecPcbLock": _tip(
        "Keep what is chosen where it is.",
        "A locked part, trace or via cannot be moved by accident. A second click on Lock frees it again.",
        ["Click the part, or drag a window over several.", "Click Lock.", "Click it again to unlock."],
        "pcb_lock", "Lock connectors that have to meet the case.", "The filter in the Layers panel can keep locked things out of a click.",
    ),
    "Fission180_ElecPcbLockAll": _tip(
        "Keep every part where it is, or free them all.",
        "Good when the parts stand right and only traces are drawn. When all parts are locked already, the same button unlocks them.",
        ["Place all parts.", "Click Lock All.", "Click it again to move parts."], "pcb_lock_all",
    ),
    # ------------------------------------------------------------------ ROUTE
    "Fission180_ElecPcbRoute": _tip(
        "Draw a trace by hand, from pad to pad.",
        "The trace starts at a pad and goes round what is in its way, always at the distance the rules ask for. The airwire shows where it has to "
        "go. On the last pad it ends by itself.",
        ["Press R and click a pad.", "Click the corners.", "Space changes the layer with a via.", "Click the pad it goes to."],
        "route", "Backspace takes the last corner back; type a number for another width.", "Push in the Inspector moves other traces aside.",
        "/ or a right click lets the corner go the other way.",
    ),
    "Fission180_ElecPcbPair": _tip(
        "Draw the two traces of a pair of signals side by side.",
        "Fast signals such as USB travel on two traces that keep the same gap and should be equally long. The Inspector shows both lengths and the "
        "difference while you draw.",
        ["Name the two nets alike but for the end: D+ and D-, or CLK_P and CLK_N.", "Click the pad of one of them.", "Click the corners.",
         "Click a pad at the other end."],
        "pcb_pair", "Width and gap come from the net class; type others in the Inspector.", "It ends in the open too: press Enter.",
    ),
    "Fission180_ElecPcbMultiple": _tip(
        "Draw several traces beside each other in one go.",
        "For a bus or a ribbon of signals: the traces run in parallel at the distance the rules ask for and turn their corners together.",
        ["Click Route Multiple.", "Click the pads the traces begin at, then press Enter.", "Click the corners.", "Click a pad at the other end."],
        "pcb_multiple", "Backspace takes the last corner back.",
    ),
    "Fission180_ElecPcbVia": _tip(
        "Put a via: a small plated hole that joins the layers.",
        "It takes the net of what it lands on. When the place is a little too near to other copper it moves aside, and when there is no "
        "room it says what is in the way.",
        ["Click Via (Alt+V).", "Click on a trace, a pad or a pour."],
        "via", "Size and signal are in the Inspector.", "While you route, Space puts the via by itself.",
    ),
    "Fission180_ElecPcbStitch": _tip(
        "Join the pours of a net on both sides with a grid of vias.",
        "Usual for GND: current and heat find short ways between top and bottom. Vias go only where there is room by the rules.",
        ["Make a pour of the same net on both layers.", "Click Via Stitching.", "Choose the signal and the distance, then OK."],
        "stitch", "2 to 5 mm is a usual distance.",
    ),
    "Fission180_ElecPcbFanout": _tip(
        "Give every surface pad of a part a short trace and a via.",
        "For chips whose pads are to reach an inner layer or the back: each pad with a net gets its way through the board. What would come too close to "
        "something else is left out and told.",
        ["Click the part, or several.", "Click Fanout Device.", "Say how far from its pad a via may be, then click OK."],
        "fanout", "Pads that are connected already can stay as they are.",
    ),
    "Fission180_ElecPcbFanoutNet": _tip(
        "Give every surface pad of one signal a short trace and a via.",
        "Useful for a supply that has a layer of its own: all its pads go down to the pour in one step.",
        ["Click Fanout Signal.", "Choose the signal, for example GND.", "Click OK."],
        "fanout_net", "Make the pour first: the vias join it when it is filled.",
    ),
    "Fission180_ElecPcbRatsnest": _tip(
        "Fill the pours again and count what is still to be routed.",
        "An airwire is a thin line between two pads that belong together and have no copper between them yet. The number left to route also "
        "stands at the lower right.",
        ["Click Ratsnest.", "Read how many connections are open.", "Follow the thin lines to find them."], "ratsnest",
    ),
    # ------------------------------------------------------------------ QUICK ROUTE
    "Fission180_ElecPcbQuickWire": _tip(
        "Click one airwire and it is routed for you.",
        "The way is looked for on all copper layers and keeps to the rules. When there is none it says so and changes nothing.",
        ["Click QuickRoute Airwire.", "Click a thin line."], "quick_wire", "Ctrl+Z takes it back.",
    ),
    "Fission180_ElecPcbQuickNet": _tip(
        "Click one airwire and its whole net is routed.",
        "All open connections of that signal are routed one after the other. What is routed already stays as it is.",
        ["Click QuickRoute Signal.", "Click any airwire of the net."], "quick_net", "Do supplies first, by hand or with a pour.",
    ),
    "Fission180_ElecPcbQuickMany": _tip(
        "Route several signals in one go.",
        "The router finds ways for the signals you pick and leaves the others open. What is routed already stays as it is.",
        ["Click QuickRoute Multiple.", "Click an airwire of each signal; a second click takes it out again.", "Press Enter."],
        "quick_many", "Choose parts first, and all their signals are routed at once.",
    ),
    "Fission180_ElecPcbAuto": _tip(
        "Let Fission 180 look for traces for everything that is open.",
        "It works on the whole board, or on the nets of what is chosen. Traces that are there stay. Good for simple boards; on a crowded one it says "
        "what it could not route.",
        ["Place the parts and route what matters by hand.", "Click Autorouter.", "Choose the layers and click Route.", "Run DRC afterwards."],
        "autorouter", "Stop keeps what is found so far, Cancel keeps nothing.", "Better places for the parts help more than anything else.",
    ),
    # ------------------------------------------------------------------ UNROUTE
    "Fission180_ElecPcbRipup": _tip(
        "Take a piece of a trace or a via back.",
        "The connection becomes an airwire again and can be routed anew.",
        ["Press U.", "Click the trace or the via."], "ripup", "Shift+click takes all of it from pad to pad, Ctrl+click the whole net.",
        "With traces chosen first, those go at once.",
    ),
    "Fission180_ElecPcbRipupNet": _tip(
        "Take all traces and vias of one net back.", "Every piece of that signal goes and its airwires come back. Pours stay.",
        ["Click Ripup Connected.", "Click any trace of the net."], "ripup_net",
    ),
    "Fission180_ElecPcbRipupPath": _tip(
        "Take one connection back, from pad to pad.", "All pieces and vias between two pads go together; the rest of the net stays.",
        ["Click Ripup Part to Part.", "Click a trace of the connection."], "ripup_path",
    ),
    "Fission180_ElecPcbRipupAll": _tip(
        "Take all traces and vias off the board.", "Parts, outline and pours stay where they are. Good for a fresh start after the parts were placed anew.",
        ["Click Ripup All.", "Route again, by hand or with the Autorouter."], "ripup_all", "Ctrl+Z brings everything back.",
    ),
    # ------------------------------------------------------------------ COPPER POUR
    "Fission180_ElecPcbPour": _tip(
        "Fill an area with the copper of a net.",
        "The copper flows round other pads and traces with the distance the rules ask for, and joins the pads of its own net. Usual for GND, so that it "
        "needs hardly any traces.",
        ["Click Copper Pour.", "Choose the signal and the layers, then OK.", "Click the corners; Enter closes the area."],
        "pour", "Thermals join a pad with thin spokes: easier to solder.", "With a pour chosen, the same button opens its settings.",
    ),
    "Fission180_ElecPcbPourOutline": _tip(
        "Fill the whole board with the copper of a net.",
        "The pour is as large as the board's outline and stays away from its edge as the rules ask.",
        ["Click Copper Pour from Outline.", "Choose the signal, often GND, and the layers.", "Click OK."],
        "pour_outline", "GND on both sides with Via Stitching is a good habit.",
    ),
    "Fission180_ElecPcbKeepout": _tip(
        "Mark an area where no copper, vias or parts may go.",
        "You choose what is not allowed there and on which layers. Pours leave the area free, the check reports the rest.",
        ["Click Copper Pour Cutout.", "Tick what is not allowed, then OK.", "Click the corners; Enter closes the area."],
        "keepout", "The space round an antenna is the usual reason.",
    ),
    # ------------------------------------------------------------------ MODIFY
    "Fission180_ElecPcbRotate": _tip(
        "Turn what is chosen by 90 degrees.", "Several parts turn together about their common middle. While a part is on the pointer it turns there.",
        ["Click the part, or drag a window over several.", "Click Rotate."], "pcb_rotate", "The Inspector takes any angle: type 45.",
    ),
    "Fission180_ElecPcbFlip": _tip(
        "Put what is chosen on the other side of the board.",
        "A part from the top goes to the bottom, mirrored as it is in reality, with its texts. Traces go to the layer on the other side.",
        ["Click the part.", "Click Flip."], "pcb_flip", "Parts on both sides cost more to have assembled.",
    ),
    "Fission180_ElecPcbAlignLeft": _tip(
        "Line things up at their left edges.", "They all move to the leftmost one, only sideways.",
        ["Drag a window over the parts.", "Click Align Left."], "align_left",
    ),
    "Fission180_ElecPcbAlignRight": _tip(
        "Line things up at their right edges.", "They all move to the rightmost one, only sideways.",
        ["Drag a window over the parts.", "Click Align Right."], "align_right",
    ),
    "Fission180_ElecPcbAlignTop": _tip(
        "Line things up at their top edges.", "They all move to the highest one, only up and down.",
        ["Drag a window over the parts.", "Click Align Top."], "align_top",
    ),
    "Fission180_ElecPcbAlignBottom": _tip(
        "Line things up at their bottom edges.", "They all move to the lowest one, only up and down.",
        ["Drag a window over the parts.", "Click Align Bottom."], "align_bottom",
    ),
    "Fission180_ElecPcbAlignColumn": _tip(
        "Put the middles of things one below the other.", "They move sideways until all their middles stand in one column.",
        ["Drag a window over the parts.", "Click Align in a Column."], "align_column",
    ),
    "Fission180_ElecPcbAlignRow": _tip(
        "Put the middles of things side by side.", "They move up and down until all their middles stand in one row.",
        ["Drag a window over the parts.", "Click Align in a Row."], "align_row",
    ),
    "Fission180_ElecPcbSpreadX": _tip(
        "Spread three or more things evenly from left to right.", "The outer two stay, those between get the same distance.",
        ["Drag a window over the parts.", "Click Distribute Across."], "spread_x",
    ),
    "Fission180_ElecPcbSpreadY": _tip(
        "Spread three or more things evenly from top to bottom.", "The outer two stay, those between get the same distance.",
        ["Drag a window over the parts.", "Click Distribute Down."], "spread_y",
    ),
    "Fission180_ElecPcbArray": _tip(
        "Repeat holes, vias or drawings in rows, or round a middle.",
        "Rows and columns with a distance, or a number of copies round a point. Parts of the schematic cannot be repeated here: add them there.",
        ["Choose what is repeated.", "Click Array.", "Type how many and how far apart, then OK."], "array",
    ),
    "Fission180_ElecPcbName": _tip(
        "Name what is chosen, or see its net.",
        "Parts of the schematic are named there and the board follows. A trace shows its net in the Inspector, where another one can be chosen.",
        ["Click one part or one trace.", "Press N."], "pcb_name",
    ),
    "Fission180_ElecPcbValue": _tip(
        "Type another value for a part.", "The text on the board is typed over where it stands.",
        ["Click the part.", "Press V and type, for example 330."], "pcb_value",
    ),
    "Fission180_ElecPcbSplit": _tip(
        "Give a trace a corner.", "The piece becomes two that meet where you click. Drag either one to make the trace go another way.",
        ["Click Split.", "Click on the trace where it gets a corner.", "Press Esc, then drag a piece."], "split",
    ),
    "Fission180_ElecPcbSlice": _tip(
        "Draw a line across traces: each one it crosses is cut in two.",
        "Without a gap the halves stay joined and can go their own ways, for example over to another width. With a gap the traces are cut open, and "
        "airwires show what is to be routed again.",
        ["Click Slice.", "Type a gap in the Inspector, or leave 0.", "Click on one side of the traces, then on the other."],
        "pcb_slice", "Only traces on layers that show are cut.", "Optimize joins halves without a gap again.",
    ),
    "Fission180_ElecPcbReplace": _tip(
        "Give parts another footprint: a smaller resistor, another package.",
        "Place, turn, name and value stay, and so do the nets. Traces stay where they are: where they no longer reach a pad an airwire shows it.",
        ["Choose one part, or several alike.", "Click Replace.", "Type a few letters, such as 0603, and choose the footprint.", "Click Replace in the window."],
        "pcb_replace", "The schematic's part gets the new footprint too.", "Only footprints with the same pins are listed.",
    ),
    "Fission180_ElecPcbMiter": _tip(
        "Cut off or round the corner of a trace.",
        "The corner becomes a slanted piece or an arc of the size you type. The trace stays connected.",
        ["Click Miter.", "Choose Straight or Rounded and the size in the Inspector.", "Click the corners, one after the other."],
        "pcb_miter",
    ),
    "Fission180_ElecPcbOptimize": _tip(
        "Take pieces of a trace that go straight on together.",
        "After much changing a straight trace can be made of many pieces. They become one, so that a click takes all of it. The copper stays the same.",
        ["Choose traces, or nothing for the whole board.", "Click Optimize."],
        "pcb_optimize",
    ),
    "Fission180_ElecPcbDelete": _tip(
        "Delete what is chosen.",
        "Traces and vias go back to airwires, drawings, pours and holes go. A part of the schematic is deleted there, and the board follows.",
        ["Choose it.", "Press Del."], "pcb_delete", "Del on a part's name or value hides that text.",
    ),
    # ------------------------------------------------------------------ DOCUMENT
    "Fission180_ElecPcbLine": _tip(
        "Draw lines on the silkscreen or another layer.", "The silkscreen is the print on the board. Layer and line width are in the Inspector.",
        ["Click Line.", "Click the points.", "Press Enter to end."], "pcb_line", "Type a number for the length of a piece.",
    ),
    "Fission180_ElecPcbText": _tip(
        "Write on the silkscreen or another layer.", "Good for a name, a version or what a pin is for. Text on the bottom is mirrored, so that it reads right from "
        "below.",
        ["Press T.", "Choose layer and height in the Inspector.", "Click the place and type."], "pcb_text", "Text under 1 mm is hard to print and to read.",
    ),
    "Fission180_ElecPcbArc": _tip(
        "Draw an arc through three points.", "Start, a point on the arc, end. Layer and line width are in the Inspector.",
        ["Click Arc.", "Click the start.", "Click a point on the arc, then its end."], "pcb_arc",
    ),
    "Fission180_ElecPcbCircle": _tip(
        "Draw a circle on the silkscreen or another layer.", "It is a drawing, not a hole: for that take Hole.",
        ["Click Circle.", "Click the middle.", "Click a point on it, or type the diameter."], "pcb_circle", "Filled makes a dot of it.",
    ),
    "Fission180_ElecPcbRectangle": _tip(
        "Draw a rectangle on the silkscreen or another layer.", "It can be empty or filled. Layer and line width are in the Inspector.",
        ["Click Rectangle.", "Click two opposite corners, or type 20 x 10 after the first."], "pcb_rectangle",
    ),
    "Fission180_ElecPcbPolygon": _tip(
        "Draw a closed shape with any corners.", "It can be empty or filled. For copper that belongs to a net take Copper Pour.",
        ["Click Polygon Shape.", "Click the corners.", "Press Enter, or click the first corner again."], "pcb_polygon",
    ),
    # ------------------------------------------------------------------ RULES
    "Fission180_ElecPcbDimension": _tip(
        "Draw a dimension: a line with arrows and the distance.",
        "For the drawing of the board and for the person who makes the case. It measures between two places; ends of traces, pads and corners are caught.",
        ["Click Dimension.", "Click the first place, then the second.", "Click where the line goes."],
        "pcb_dimension", "Straight, Horizontal or Vertical and the layer are in the Inspector.", "On the layer Drawings it is not printed on the board.",
    ),
    "Fission180_ElecPcbRules": _tip(
        "Say what your board maker can make.",
        "Least distances, trace widths and holes. Routing, pours and the check all keep to these numbers. The makers list them on their websites.",
        ["Click Design Rules.", "Type the maker's numbers.", "Click OK, then run DRC."], "rules", "Findings sets what is an error, a warning or nothing.",
    ),
    "Fission180_ElecPcbDrc": _tip(
        "Check the whole board against the rules.",
        "It finds copper that is too close, open connections, holes too near to the edge and more. Each finding is marked on the board and "
        "listed in the Errors panel.",
        ["Click DRC (Ctrl+D).", "Click a finding to go there.", "Repair it and check again."], "drc", "Always check before you order.",
    ),
    "Fission180_ElecPcbErrors": _tip(
        "Show the list of the last check.", "A click on a line goes to the place on the board. A finding that is all right can be accepted.",
        ["Click Errors.", "Click a finding."], "pcb_errors",
    ),
    "Fission180_ElecPcbClasses": _tip(
        "Give groups of nets their own widths and distances.",
        "A class holds trace width, clearance and via size. Each net is in one class, and all others are in the first. New traces take the width of "
        "their class.",
        ["Click Net Classes.", "Click New Class and type its values.", "Choose the class beside each net.", "Click OK."], "classes",
        "0.5 mm for supplies is a good habit.",
    ),
    "Fission180_ElecPcbStack": _tip(
        "Choose two or more copper layers and how thick the board is.",
        "Four layers give room for a GND and a supply plane inside; they cost more. The 3D board takes the thickness over.",
        ["Click Layer Stack Manager.", "Choose the number of layers.", "Type the thickness, usually 1.6 mm, then OK."], "stack",
    ),
    # ------------------------------------------------------------------ MANUFACTURING
    "Fission180_ElecCamPreview": _tip(
        "Look at the files for the board maker before they are written.",
        "Every layer shows as the maker will read it. This is the best way to see a missing hole or a text in the wrong place.",
        ["Click CAM Preview.", "Click a layer; Ctrl+click shows several over each other.", "Read the notes on the left."], "cam_preview",
    ),
    "Fission180_ElecFabrication": _tip(
        "Write the files a board maker needs: Gerber, drill, parts list, places and a drawing.",
        "The window shows every file and what the checks say. The zip is what you upload at the maker.",
        ["Run DRC first.", "Click the command and choose your maker.", "Choose the folder and click Save Files."], "fabrication",
        "Parts list and places are only needed when the maker also solders.",
    ),
    "Fission180_ElecBom": _tip(
        "List all parts to buy.", "Equal parts share a line with their quantity. The columns can be those your assembler asks for.",
        ["Click Bill of Materials.", "Choose the columns.", "Click Save... or Copy."], "bom", "Fill in MPN in the schematic and it shows here.",
    ),
    "Fission180_ElecPositions": _tip(
        "List where each part sits, for the machine that places them.", "Each line has the part's name, its place, its angle and its side.",
        ["Click Pick-and-Place List.", "Choose the columns of your assembler.", "Click Save..."], "positions",
        "Only needed when the maker also solders the parts.",
    ),
    # ------------------------------------------------------------------ SELECT
    "Fission180_ElecPcbSelect": _tip(
        "Back to choosing with the pointer.", "Click a part, a trace or a via, or drag a window over several. Shift adds to what is chosen.",
        ["Click Select, or press Esc.", "Click what you want to change."], "pcb_select", "A double click on a trace takes all of it.",
    ),
    "Fission180_ElecPcbInfo": _tip(
        "Show everything about what is chosen, to read or to change.", "Place, angle and side of a part, net and width of a trace. With nothing chosen it tells about the "
        "board.",
        ["Click a part or a trace.", "Click Info.", "Type a new value in a line."], "pcb_info",
    ),
    "Fission180_ElecPcbShow": _tip(
        "Find a part or a net by its name.", "The board moves to the part. A net lights up with all its pads and traces.",
        ["Click Show.", "Type R1 or GND and press Enter."], "pcb_show", "Esc puts the net out again.",
    ),
    "Fission180_ElecPcbMeasure": _tip(
        "Measure between two places on the board.", "The middles of pads and vias, ends of traces and corners of the outline are taken exactly.",
        ["Click Measure.", "Click the first place, then the second."], "measure",
    ),
    "Fission180_ElecPcbGrid": _tip(
        "Choose the grid that parts, traces and drawings snap to.",
        "A coarse grid keeps parts in line, a fine one is for narrow places. Pads are caught wherever they are.",
        ["Click Grid Settings.", "Choose a step."],
        "pcb_grid", "Hold Alt for the finer grid while you move.",
    ),
    "Fission180_ElecPcbLayers": _tip(
        "Choose which layers show, and in which colour.", "Click a layer's name to work on it: new traces go there. The panel also sets what a click takes.",
        ["Click Display Layers.", "Tick what you want to see."], "pcb_layers",
    ),
    "Fission180_ElecPcbBelow": _tip(
        "See the board from the other side.", "As if you turned it over on the table: the bottom's texts read right. Nothing on the board changes.",
        ["Press F.", "Press F again for the top."], "below",
    ),
}
LIBRARY = {
    "Fission180_ElecLibComponent": _tip(
        "Make a part of your own: symbol, footprint, 3D model and data.",
        "The symbol is what you see in the schematic, the footprint the pads on the board. The part belongs to this design; Export takes it to others.",
        ["Click Create New Component.", "Type its name and prefix, then click Make It.", "Fill in the pins, then choose a footprint."], "lib_component",
        "The data sheet has everything you need: pin table and pad sizes.",
    ),
    "Fission180_ElecLibSymbol": _tip(
        "Make a new part, starting with its symbol.", "Type the pins in the table and the box draws itself round them.",
        ["Click Create New Symbol.", "Type the part's name.", "Type number, name, kind and side of each pin."], "lib_symbol",
        "The kind matters: the ERC uses it.",
    ),
    "Fission180_ElecLibFootprint": _tip(
        "Give the part its pads.", "The Package Generator makes them from the sizes in the data sheet. You can also take a footprint of the library, or put "
        "pad by pad.",
        ["Choose your part.", "Click Create New Footprint.", "Choose one of the three ways."], "lib_footprint",
    ),
    "Fission180_ElecLibPackage": _tip(
        "Give the part its 3D model.", "A STEP file, a body of this design, or the shape the Package Generator made.",
        ["Choose your part.", "Click Create New Package.", "Choose where the model comes from."], "lib_package",
        "Many makers offer STEP files of their parts.",
    ),
    "Fission180_ElecLibGenerator": _tip(
        "Make footprint and 3D shape from the package's sizes.", "Choose the family, such as SOIC or QFN, and a ready-made size, or type the numbers of the data sheet. The picture "
        "follows as you type.",
        ["Click Package Generator.", "Choose the family and size.", "Compare with the data sheet.", "Click Make Footprint."], "lib_generator",
    ),
    "Fission180_ElecLibUpdateAll": _tip(
        "Bring the placed parts up to date with their library.",
        "Every part on the sheet and on the board gets the symbol, the package and the data its library has now. Place, name, value and traces stay as they are.",
        ["Change your part in the library.", "Click Update Design from All Libraries.", "Read what it says: pins at a new place need their wire drawn anew.",
         "Run the ERC and the DRC."],
        "lib_update_all", "Fission 180's own parts are brought to their present version too.",
    ),
    "Fission180_ElecLibPin": _tip(
        "Put a pin on the symbol by hand.", "Each click makes the next one, numbered on. In the table on the right the box draws itself instead.",
        ["Click Pin.", "Press R to turn it.", "Click where a wire will end."], "lib_pin",
    ),
    "Fission180_ElecLibPinArray": _tip(
        "Make several pins at once, numbered on.", "Count, first number, kind and side are asked. The names are typed in the table afterwards.",
        ["Click Pin Array.", "Type the count and choose the side.", "Click OK."], "lib_pin_array",
    ),
    "Fission180_ElecLibPadSMD": _tip(
        "Put pads for a part that sits on the surface.", "Each click makes the next one, numbered on. Its size is in the panel on the right.",
        ["Press P.", "Type width and height from the data sheet.", "Click where the pads go."], "lib_pad_smd", "R turns the pad.",
    ),
    "Fission180_ElecLibPadSMDArray": _tip(
        "Make one or two rows of pads at once.", "Pitch is the distance from the middle of one pad to the next. Two rows are numbered as on a chip: down one side, up the other.",
        ["Press Shift+P.", "Type pads, pitch and sizes.", "Click OK."], "lib_pad_smd_array",
    ),
    "Fission180_ElecLibPadPTH": _tip(
        "Put pads with a plated hole, for parts with legs.", "The hole should be 0.2 to 0.3 mm wider than the leg. Each click makes the next pad.",
        ["Click PTH Pad.", "Type pad size and hole in the panel.", "Click where the pads go."], "lib_pad_pth",
    ),
    "Fission180_ElecLibPadPTHArray": _tip(
        "Make one or two rows of pads with holes.", "2.54 mm is the pitch of pin headers and breadboards.",
        ["Click PTH Pad Array.", "Type pads, pitch and hole.", "Click OK."], "lib_pad_pth_array",
    ),
    "Fission180_ElecLibHole": _tip(
        "Make a hole without copper, for a peg or a screw.", "It has no number and joins no pin.",
        ["Click Hole.", "Type its size in the panel.", "Click where it goes."], "lib_hole",
    ),
    "Fission180_ElecLibAlign": _tip(
        "Bring the 3D model onto the pads.", "The model shows from above, from the front and from the side, over the footprint.",
        ["Click Align Package.", "Drag the model in a view, or type its place and angle.", "Check that the legs stand on the pads."], "lib_align",
    ),
    "Fission180_ElecLibConnect": _tip(
        "Say which pin of the symbol goes to which pad.", "Pins and pads with the same number are joined already. A wrong pair here is a wrong board, so compare "
        "with the data sheet.",
        ["Click Connect.", "Click the pad of the pin that is marked.", "Go on until no pin is open."], "lib_connect",
        "Shift+click adds a further pad to the same pin.",
    ),
    "Fission180_ElecLibVariant": _tip(
        "Make the same part in another package.", "The new part has the same symbol and data. You choose its footprint.",
        ["Choose your part.", "Click New Variant and type its name.", "Choose the other footprint."], "lib_variant",
    ),
    "Fission180_ElecLibPrefix": _tip(
        "Set the letters before the part's number.", "R for resistors, C for capacitors, U for chips, J for connectors. The schematic numbers new parts with it.",
        ["Click Prefix.", "Type the letters."], "lib_prefix",
    ),
    "Fission180_ElecLibAttribute": _tip(
        "Add manufacturer, part number and fields of your own.", "They go along to the schematic and into the parts list.",
        ["Click Attribute.", "Type the manufacturer and the part number (MPN)."], "lib_attribute",
    ),
}


BOARD3D = {  # the 3D PCB tab (electronics_board3d_ui.py, electronics_enclosure_ui.py)
    "Fission180_ElecPush2D": _tip(
        "Go to the 2D board; what was moved in 3D is there already.",
        "A part or an outline changed in the 3D view changes the 2D board in the same undo step, and the other way round, so there is "
        "nothing to send. This opens the 2D board so that you can go on routing.",
        ["Move a part in the 3D view.", "Click Push to 2D PCB: its footprint has moved, with its airwires."],
        "push2d", "Where the board stands in an assembly never changes the 2D board.",
    ),
    "Fission180_ElecLinkOutline": _tip(
        "Let the board's outline follow a sketch or a flat face.",
        "For a board that is there already: its edge is taken from the sketch and follows it from then on. Closed curves inside the outline "
        "become cut-outs. The same dialog breaks the link; the board then keeps its shape.",
        ["Click Link to 2D PCB.", "Click a sketch or a flat face in the 3D view.", "Click OK. To undo the link, open it again and click Break Link."],
        "link_outline", "Dragging an edge on the 2D board changes the linked sketch too, where the sketch's constraints allow it.",
    ),
    "Fission180_ElecLinkAgain": _tip(
        "Restore a broken link between the board's outline and its sketch.",
        "After Break Link the board keeps its shape while the sketch goes its own way. This links them again: the board takes the shape the "
        "sketch has now.",
        ["Click Re-associate Derived Outline.", "Look at the board: its edge is the sketch's again. Undo takes it back."],
        "link_outline", "Only for a link that was broken and whose sketch is still there. For another sketch use Link to 2D PCB.",
    ),
    "Fission180_Elec3DSettings": _tip(
        "Choose what the 3D board shows and where 3D models are found.",
        "Parts of KiCad libraries name their 3D models as files: say here which folder they are in. Parts without a file get Fission 180's own "
        "shape, or a plain body of their size.",
        ["Click 3D PCB Settings.", "Choose the folder of the 3D models, when you have one.", "Tick what the board shows, then click OK."],
        "settings3d", "Traces, pads and print are a picture on the board: they cost nothing and are not exported.",
        "Copper as bodies is for measuring to a trace; it is slow on a large board.",
    ),
    "Fission180_ElecHole3D": _tip(
        "Put a hole for a screw through the board.",
        "The hole is on the 2D board too, where traces and copper pours keep away from it. An ordinary Hole or Extrude in the 3D view would "
        "not reach the 2D board.",
        ["Click the board where the hole goes, then click PCB Hole.", "Type X, Y and the diameter.", "Give it a copper ring, or leave 0 for a bare hole. Click OK."],
        "hole3d", "3.2 mm is for an M3 screw, 2.7 for M2.5, 2.2 for M2.", "Create Enclosure from Board puts a standoff under it.",
    ),
    "Fission180_ElecEnclosure": _tip(
        "Make a box with a lid around the board; its cut-outs follow the connectors.",
        "Makes a base with a standoff under every mounting hole and a lid that fits into it, with cut-outs for the connectors at the board's edge. "
        "Move a connector or change the outline and the box follows. It is made of ordinary sketches and extrudes: add your own.",
        ["Click Create Enclosure from Board.", "Set the walls, the room around the board and the corner radius.",
         "Untick parts that need no cut-out.", "Click OK. Click the enclosure and the command again to change it."],
        "enclosure", "Its sizes are user parameters (Case_Wall, Case_Clearance): Change Parameters works too.",
        "Hide the lid in the browser to see inside.",
    ),
    "Fission180_ElecMovePart": _tip(
        "Move or turn a part on the board in the 3D view.",
        "Opens Move for the parts you picked. The footprint goes along on the 2D board, and its traces show as airwires where they no longer "
        "reach. A part stays on the board's surface.",
        ["Click a part of the board.", "Click Move Component.", "Drag an arrow or type the distance, then click OK."],
        "part_move", "A locked part does not move: unlock it on the 2D board.",
    ),
    "Fission180_ElecFlipPart": _tip(
        "Put a part on the other side of the board.",
        "The part goes to the back (or back to the front) at the same place, turned over as a real one would be. Its footprint and its "
        "copper change sides on the 2D board.",
        ["Click a part of the board.", "Click Flip Component."], "part_flip", "Its traces stay on their layer: route them again, or add a via.",
    ),
}
TIPS = {**SCHEMATIC, **BOARD, **BOARD3D, **LIBRARY}
