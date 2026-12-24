# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the ELECTRONICS workspace. SCHEMATIC below is the tab of the schematic (electronics_sch_ui.py, electronics_sim_ui.py and
the commands of electronics_ui.py that stand on it); each other tab adds a dict of its own to TIPS.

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
        "The arrow keys move what is chosen by one step of the grid.",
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
         "Click nets with Voltage Probe to see their curves."],
        "simulate", "Parts whose behaviour is not known are listed and left out: Add Model gives them one.",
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
        "Resistors, capacitors, inductors, diodes, transistors and op-amps have a model. Give another part a kind with its values, or the "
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

TIPS = dict(SCHEMATIC)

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
TIPS.update(BOARD3D)
