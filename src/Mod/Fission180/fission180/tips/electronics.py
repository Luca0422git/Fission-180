# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the ELECTRONICS workspace. SCHEMATIC below is the tab of the schematic (electronics_sch_ui.py, electronics_sim_ui.py and
the commands of electronics_ui.py that stand on it); BOARD is the 2D PCB's
(electronics_pcb_ui.py, the files' and the maker's windows), BOARD_3D the 3D PCB's, LIBRARY the library editor's.

One entry per ribbon command id: "summary" (the small tooltip), "what", "steps", "tips" and "picture" (a file in
fission180/icons/tips/, made by tools/fission180/tip_pictures_electronics.py). The texts describe what Fission 180's own
commands do."""

from ..i18n import tr


def _tip(summary, what, steps, picture, *tips):
    return {"summary": summary, "what": what, "steps": list(steps), "tips": list(tips), "picture": "elec_%s.png" % picture}


SCHEMATIC = {
    # ------------------------------------------------------------------ SWITCH
    "Fission180_NewElectronicsDesign": _tip(
        tr("Start a circuit in this design: a schematic and a circuit board that belong together."),
        tr("The schematic says how the parts are connected, the 2D PCB where they sit and where the copper runs, the 3D PCB shows the board "
        "in your design. All of it is in one file, and a change on one side reaches the others."),
        [tr("Click New Electronics Design: the schematic opens in a tab of its own."), tr("Place the parts and connect their pins."),
         tr("Switch to PCB Document brings them to the board.")],
        "new", tr("It stands in the browser under Electronics: a double click opens its schematic, board or library."),
        tr("One design can hold several circuits."),
    ),
    "Fission180_ElecSwitchPCB": _tip(
        tr("Go to the circuit board that belongs to this schematic."),
        tr("The first time the schematic's parts come to the board, side by side, joined by thin lines (airwires) that show what has to be "
        "connected. After that the board follows every change of the schematic by itself."),
        [tr("Click Switch to PCB Document (Ctrl+2)."), tr("Draw the board's outline with Board Shape."), tr("Move the parts onto it and route the airwires.")],
        "switch_pcb", tr("Ctrl+1 goes back to the schematic."), tr("A part chosen on one side lights up on the other."),
    ),
    "Fission180_ElecSwitchSchematic": _tip(
        tr("Go to the schematic that belongs to this board."),
        tr("The schematic opens in its own tab, or comes to the front when it is open. What you change there reaches the board by itself."),
        [tr("Click Switch to Schematic Document (Ctrl+1)."), tr("Change the circuit."), tr("Ctrl+2 goes back to the board.")],
        "switch_sch", tr("A part chosen on one side lights up on the other."),
    ),
    "Fission180_Elec3DPCB": _tip(
        tr("Show the board with its parts in the design's 3D view."),
        tr("The board is a component of your design: its real thickness, its outline and a 3D model of every part that has one. A case built "
        "round it follows when the outline or a connector moves."),
        [tr("Give the board an outline in the 2D PCB."), tr("Click 3D PCB: the board shows in the 3D view."), tr("Build the case round it as usual.")],
        "board3d", tr("The 3D board follows the 2D board by itself."),
    ),
    # ------------------------------------------------------------------ PLACE
    "Fission180_ElecSchPlace": _tip(
        tr("Find a part in the library and place it on the sheet."),
        tr("The Place panel lists the parts by kind, with a picture of the symbol and of the footprint (its pads on the board). The part hangs on "
        "the pointer until you click; each click places another one with the next free number."),
        [tr("Click Place Component (A)."), tr("Type part of its name, for example resistor 0805."), tr("Press Enter, or click Place."),
         tr("Right click or R turns it, a click places it."), tr("Esc ends it.")],
        "place", tr("GND, +5V and other supplies are in the same list: type gnd."), tr("A pin placed on another pin is joined to it."),
    ),
    "Fission180_ElecSchMove": _tip(
        tr("Move what is chosen; its wires follow and stay connected."),
        tr("Parts, wires, labels, names and values can be moved. The wires stretch along with right angles, so no connection is lost, and the "
        "picture shows the result while you move."),
        [tr("Click a part, or drag a window round several."), tr("Click Move (M), then click where to take hold."), tr("Click the new place.")],
        "move", tr("Dragging a part does the same without the command."), tr("While moving, a right click turns it."),
        tr("The arrow keys move what hangs on the pointer by one step of the grid."),
    ),
    # ------------------------------------------------------------------ CONNECT
    "Fission180_ElecSchNet": _tip(
        tr("Connect pins with wires: everything joined together is one net."),
        tr("Click a pin, then the pin or wire it goes to. The wire finds a way with right angles that keeps off other pins; a click in between "
        "puts down a corner where you want one."),
        [tr("Click Net (R)."), tr("Click the first pin."), tr("Click corners if you want some."), tr("Click the other pin, or a wire: that ends it.")],
        "net", tr("Right click takes another way round the corner."), tr("A double click ends the wire in the open."), tr("Backspace takes back the last corner."),
    ),
    "Fission180_ElecSchName": _tip(
        tr("Name a net or a part."),
        tr("A net's name shows as a label on it. Nets of the same name are one net, also without a wire between them and on another sheet. "
        "Without a name of your own a net gets one from its pins."),
        [tr("Click Name (N)."), tr("Click a net or a part."), tr("Type the name and press Enter.")],
        "name", tr("Name supplies clearly: GND, +5V, VBAT."), tr("The Inspector says whether the name goes to this piece, this sheet or the whole net."),
    ),
    "Fission180_ElecSchLabel": _tip(
        tr("Show a net's name on the sheet, or join nets by a name."),
        tr("A label on a wire or a pin gives it the net's name. Two labels with the same name join their nets on every sheet: that saves long wires "
        "across the drawing."),
        [tr("Click Label."), tr("Move to a net; right click or R turns the label."), tr("Click: a net without a name asks for one.")],
        "label", tr("The Inspector's Counts makes a label count on this sheet only."),
    ),
    "Fission180_ElecSchJunction": _tip(
        tr("Join two nets where their wires cross."),
        tr("Wires that only cross are not connected. A junction, the round dot, makes them one net. Where a wire ends on another one the dot comes "
        "by itself."),
        [tr("Click Junction."), tr("Click the place where the two wires cross.")],
        "junction", tr("No dot, no connection: look for it when a net does not do what you expect."),
    ),
    "Fission180_ElecSchNoConnect": _tip(
        tr("Mark a pin that stays open on purpose."),
        tr("The cross tells the check (ERC) and whoever reads the schematic that nothing was forgotten here. The pin is left out of the "
        "check's list from then on."),
        [tr("Click No Connect."), tr("Click each pin that is not used."), tr("Click a cross again to take it away.")],
        "no_connect", tr("In the Errors list, Mark as Unused does the same for one pin."),
    ),
    "Fission180_ElecSchNetBreakout": _tip(
        tr("Give every open pin of a part a short wire with a name."),
        tr("For chips with many pins: instead of drawing long wires you work with names. Each open pin gets a short wire and a label "
        "made of the part's and the pin's name, such as U1_OUT; connected pins are left as they are."),
        [tr("Click Net Breakout."), tr("Click the part."), tr("Give the same names to the pins they go to.")],
        "net_breakout", tr("N changes a label's name."),
    ),
    "Fission180_ElecSchBus": _tip(
        tr("Draw several nets as one thick line."),
        tr("A bus is a bundle of nets, for example D[0..7] for eight data lines. It keeps the drawing readable; the single nets come out of it "
        "with their names."),
        [tr("Click Bus."), tr("Click corner by corner; a double click ends it."), tr("Name it with N, for example D[0..7]."), tr("Take the nets out with Bus Breakout.")],
        "bus", tr("The name says what is in it: D[0..7] is D0 to D7."),
    ),
    "Fission180_ElecSchBusBreakout": _tip(
        tr("Bring the single nets out of a bus, each with its name."),
        tr("One click draws a short wire with a label for every net of the bus. Then you connect the wires to the pins."),
        [tr("Name the bus first, for example D[0..3]."), tr("Click Bus Breakout."), tr("Click the bus where its first net comes out.")],
        "bus_breakout", tr("Members you do not need can be deleted."),
    ),
    "Fission180_ElecSchModule": _tip(
        tr("A box on the sheet with a page of its own behind it."),
        tr("Put a part of the circuit that belongs together, a supply or an amplifier, on a page of its own. On the sheet above it is one box "
        "whose pins (ports) are what goes in and out."),
        [tr("Click Module."), tr("Click two opposite corners of the box."), tr("Type its name."), tr("Double-click the box to open its page.")],
        "module", tr("A box can be copied: the same circuit is used twice then."),
    ),
    "Fission180_ElecSchPort": _tip(
        tr("Lead a net out of a module, to a pin on its box."),
        tr("A port on a module's page appears as a pin on the module's box on the sheet above. There you connect it like the pin of a part."),
        [tr("Open the module's page with a double click on its box."), tr("Click Port, then the net."), tr("Type the port's name and press Enter.")],
        "port", tr("On ordinary sheets you need no ports: nets join by their names."),
    ),
    "Fission180_ElecSchClass": _tip(
        tr("Put a net into a net class: its own widths and clearances on the board."),
        tr("A class such as Power gives its nets wider traces and larger vias. Set here in the schematic, it counts on the board from the "
        "next change on."),
        [tr("Click Class, then a net."), tr("Choose a class, or New Class and type a name."), tr("Set its widths in the 2D PCB under Net Classes.")],
        "class", tr("Right-click a net > Class does the same."),
    ),
    # ------------------------------------------------------------------ MODIFY
    "Fission180_ElecSchRotate": _tip(
        tr("Turn what is chosen by 90 degrees."),
        tr("The wires follow and stay connected. Names and values stay readable: they are not turned upside down."),
        [tr("Choose one or several parts."), tr("Click Rotate.")], "rotate", tr("While a part hangs on the pointer a right click turns it."),
    ),
    "Fission180_ElecSchMirror": _tip(
        tr("Turn what is chosen over, left to right."),
        tr("Handy when the pins of a part look the wrong way. Only the drawing changes: the part on the board is not mirrored."),
        [tr("Choose one or several parts."), tr("Click Mirror.")], "mirror", tr("Texts stay readable."),
    ),
    "Fission180_ElecSchAlign": _tip(
        tr("Bring parts into line, or onto the grid."),
        tr("Lines up parts, labels and boxes by their left, right, top or bottom, or by their middle. The wires follow."),
        [tr("Choose two or more things."), tr("Click Align."), tr("Choose the side in the menu.")],
        "align", tr("To the Grid helps with parts from another program whose pins lie beside the grid."),
    ),
    "Fission180_ElecSchValue": _tip(
        tr("Change a part's value: 330, 100n, NE555."),
        tr("The value is what you order: ohms for a resistor, farads for a capacitor, the type for a chip. It goes to the board, into the parts "
        "list and into the simulation."),
        [tr("Click a part."), tr("Click Value (V)."), tr("Type the value and press Enter.")],
        "value", tr("4k7 is 4700 ohms, 100n is 0.1 microfarad."), tr("With several parts chosen the Inspector changes them all at once."),
    ),
    "Fission180_ElecSchAttribute": _tip(
        tr("The further fields of a part: part number, maker, your own."),
        tr("What you write here goes into the parts list (BOM), so that whoever orders or assembles knows exactly which part is meant."),
        [tr("Click Attribute, then a part."), tr("Type into the table in the Inspector."), tr("The last row adds a field of your own.")],
        "attribute", tr("Several parts chosen: one edit changes all."),
    ),
    "Fission180_ElecSchReplace": _tip(
        tr("Put another part from the library in the place of one."),
        tr("The new part keeps the place, the name and the connections: pins of the same number or name get the same nets."),
        [tr("Click Replace, then the part."), tr("Choose the new part in the Place panel."), tr("Press Enter, or click Place.")],
        "replace", tr("This is how a resistor gets another size: 0805 to 0603."),
    ),
    "Fission180_ElecSchGateSwap": _tip(
        tr("Two units of one part change places."),
        tr("Some chips hold the same thing several times, for example two amplifiers. When their traces cross on the board, "
        "swapping the two is easier than routing round."),
        [tr("Click Gate Swap."), tr("Click one unit, for example U1A."), tr("Click the other unit of the same part, U1B.")],
        "gate_swap", tr("The board's airwires change with it."),
    ),
    "Fission180_ElecSchRenumber": _tip(
        tr("Number all parts anew, from the left to the right."),
        tr("After much adding and deleting the numbers have gaps. This gives the parts R1, R2 and so on in the order in which you read the sheet; the board "
        "takes the new names over."),
        [tr("Click Renumber Designators."), tr("Check the new names; Ctrl+Z brings the old ones back.")],
        "renumber", tr("Do it before you order: the numbers are printed on the board."),
    ),
    "Fission180_ElecSchPinSwap": _tip(
        tr("Let two pins of a part change places, and their nets with them."),
        tr("Many parts have pins that do the same: the inputs of a gate, the ends of a resistor, the free pins of a controller. Where two nets cross on the "
        "board, swapping such pins can uncross them."),
        [tr("Look in the data sheet whether the part allows it."), tr("Click Pin Swap."), tr("Click the end of one pin, then the end of the other.")],
        "pin_swap", tr("Only pins of the same kind can be swapped."), tr("For whole gates of a chip there is Gate Swap."), tr("Update Design from All Libraries draws the part as its library has it: it tells which pins moved back."),
    ),
    "Fission180_ElecSchSplit": _tip(
        tr("Put a corner into a wire and lead it another way."),
        tr("One end of the wire stays as it is, the other part moves over with right angles. What the wire is joined to stays the same: a place where it "
        "would touch another net is refused."),
        [tr("Click Split."), tr("Click the wire where the corner should be."), tr("Click where it should go.")],
        "sch_split", tr("A right click takes the other end along instead."), tr("Hold Shift for a slanted wire straight to the pointer."),
    ),
    "Fission180_ElecSchMiter": _tip(
        tr("Cut the corner of a wire off, or make it a corner again."),
        tr("The corner becomes a short slanted piece. It is only the drawing: the net stays the same."),
        [tr("Click Miter."), tr("Click the corner of a wire."), tr("Click the slanted piece to get the corner back.")],
        "sch_miter",
    ),
    "Fission180_ElecSchOptimize": _tip(
        tr("Put this sheet's wires in order; no connection changes."),
        tr("Needless corners go, pieces in one line become one wire, and dots stand where three wires meet. If anything would be connected "
        "differently afterwards, nothing is done."),
        [tr("Click Optimize."), tr("The line under the sheet says how many wires changed.")],
        "optimize", tr("Useful for schematics that come from another program."),
    ),
    "Fission180_ElecSchDelete": _tip(
        tr("Take away what is chosen, from the board too."),
        tr("A part that goes from the schematic goes from the board as well, with traces that lead nowhere then. A line under the sheet says "
        "what went. Undo brings all of it back at once."),
        [tr("Choose what is to go."), tr("Click Delete (Del).")], "delete", tr("A chosen name or value is only hidden: its part keeps it."),
    ),
    # ------------------------------------------------------------------ DOCUMENT
    "Fission180_ElecSchLine": _tip(
        tr("Draw a line: decoration, it connects nothing."),
        tr("For frames and notes on the sheet. Lines that connect pins are nets: use Net for those."),
        [tr("Click Line."), tr("Click corner by corner."), tr("A double click or Enter ends it.")], "line", tr("Solid, dashes or dots: the Inspector has it."),
    ),
    "Fission180_ElecSchText": _tip(
        tr("Write on the sheet."),
        tr("Say what a part of the circuit does, which jumper to set, what current flows. A text connects nothing."),
        [tr("Click Text (T)."), tr("Click where it goes."), tr("Type and press Enter; \\n begins a new line.")],
        "text", tr("Double-click a text to change it."), tr("${TITLE} or a variable of the project is filled in when it is shown."),
    ),
    "Fission180_ElecSchArc": _tip(
        tr("Draw an arc: decoration."), tr("For drawings and notes on the sheet; it connects nothing."),
        [tr("Click Arc."), tr("Click its two ends."), tr("Click a point in between that it goes through.")], "arc", tr("Solid, dashes or dots: the Inspector has it."),
    ),
    "Fission180_ElecSchCircle": _tip(
        tr("Draw a circle: decoration."), tr("For drawings and notes on the sheet; it connects nothing."),
        [tr("Click Circle."), tr("Click the middle."), tr("Click a point on the circle.")], "circle", tr("Solid, dashes or dots: the Inspector has it."),
    ),
    "Fission180_ElecSchRectangle": _tip(
        tr("Draw a rectangle: decoration."), tr("A frame round parts that belong together makes a sheet easier to read. It connects nothing."),
        [tr("Click Rectangle."), tr("Click two opposite corners.")], "rectangle", tr("Write into it with Text: Power supply, Sensor..."),
    ),
    "Fission180_ElecSchPolygon": _tip(
        tr("Draw a closed shape: decoration."), tr("For drawings and notes on the sheet; it connects nothing."),
        [tr("Click Polygon Shape."), tr("Click corner by corner."), tr("A double click or Enter closes it.")], "polygon", tr("Solid, dashes or dots: the Inspector has it."),
    ),
    # ------------------------------------------------------------------ VALIDATE
    "Fission180_ElecSchERC": _tip(
        tr("Check the schematic: open pins, outputs joined together, missing supplies."),
        tr("ERC means electrical rules check. It reads the whole schematic, all sheets, and lists what is probably a mistake. The places are "
        "marked on the sheet."),
        [tr("Click ERC (Ctrl+E)."), tr("Click a line in the list: the sheet goes there."), tr("Repair it, or click the button the list offers."),
         tr("Approve what is meant so.")],
        "erc", tr("Nothing feeds the net: click Add Power Flag where the power comes in."), tr("Live checks again after every change."),
    ),
    "Fission180_ElecSchErrors": _tip(
        tr("Show what the check found."),
        tr("The list of the last ERC, errors first. What you approved stays in the list under a heading of its own and is not counted."),
        [tr("Click Errors."), tr("Click a line to go there."), tr("Approve takes a line off the list, Disapprove puts it back.")],
        "errors", tr("Some lines have a button that puts them right."),
    ),
    # ------------------------------------------------------------------ SIMULATE
    "Fission180_ElecSimulate": _tip(
        tr("Work the circuit out: at rest, over time or over frequency."),
        tr("Computes voltages and currents before you build anything. At rest the voltages stand beside the nets; over time or frequency "
        "they are curves under the sheet."),
        [tr("Give the circuit a GND and a supply."), tr("Click Simulate: the panel opens."), tr("Choose what to work out, then click Simulate in the panel."),
         tr("Read the verdict: which part gets more than it stands. A click on a line shows the part.")],
        "simulate", tr("Microcontrollers and other parts without a model are left out: the verdict says so, with what the ERC finds about them."),
    ),
    "Fission180_ElecSimVoltage": _tip(
        tr("Click nets to see their voltage, or parts to see their current."),
        tr("Each net you click gets a curve of its own colour in the plot under the sheet."),
        [tr("Click Voltage Probe."), tr("Click a net, or a part."), tr("Click Simulate: the curves show.")],
        "probe_v", tr("Right-click a curve in the plot to remove it."),
    ),
    "Fission180_ElecSimPhase": _tip(
        tr("Click nets whose phase you want to see over frequency."),
        tr("Shows by how much a signal lags behind the source at each frequency. It belongs to the analysis over frequency, for filters and "
        "amplifiers."),
        [tr("Choose Over frequency in the Simulate panel."), tr("Click Phase Probe, then a net."), tr("Click Simulate.")], "probe_phase",
        tr("Use it together with Voltage Probe on the same net."),
    ),
    "Fission180_ElecSimSource": _tip(
        tr("Say what supplies the circuit: steady, sine or square."),
        tr("A supply symbol such as +5V is a steady source by itself. For a signal, choose a net and say what comes in there."),
        [tr("Click Source Setup."), tr("Click the net the signal comes in at."), tr("Choose the kind and type its values.")],
        "source", tr("Text of your own in SPICE's language works too."),
    ),
    "Fission180_ElecSimModel": _tip(
        tr("Say what a part does in the simulation."),
        tr("The usual parts have a model, also regulators, the NE555 and simple logic gates. Give another part a kind with its values, or the "
        "SPICE text its maker offers."),
        [tr("Click Add Model, then a part."), tr("Choose its kind, or paste the maker's text."), tr("Say which pin of the part is which end of the model.")],
        "model", tr("The model stays with the part and is saved with the design."),
    ),
    # ------------------------------------------------------------------ AUTOMATE, LIBRARY
    "Fission180_ElecSchScript": _tip(
        tr("Run a file with a list of operations: parts, nets and connections in one step."),
        tr("The file is JSON: a list such as place, connect and name, the same ones the assistant works with. All of it is one step of Undo. If one "
        "operation cannot be done, nothing is changed and you read why."),
        [tr("Click Run Script."), tr("Choose the .json file."), tr("Read under the sheet what was done.")],
        "script", tr("The operations are those of the assistant's tool electronics_schematic (docs/ai)."),
    ),
    "Fission180_ElecLibrary": _tip(
        tr("Look at and edit symbols, footprints and parts."),
        tr("A part in the library is a symbol for the schematic, a footprint for the board and a 3D model. Here you make parts that are "
        "missing, from their data sheet, or bring in a KiCad library."),
        [tr("Click Open Library Manager."), tr("Choose a library, then a part."), tr("Look at its symbol, footprint and 3D model, or edit a copy.")],
        "library", tr("Compare a footprint with the data sheet before you order a board."),
    ),
    # ------------------------------------------------------------------ SELECT
    "Fission180_ElecSchSelect": _tip(
        tr("Leave the tool and choose things."),
        tr("A click chooses one thing, a window everything in it. What is chosen can be moved, turned, copied and changed in the Inspector."),
        [tr("Click Select, or press Esc."), tr("Click a part or a net, or drag a window."), tr("Ctrl and click adds one or takes it away.")],
        "select", tr("A window drawn from right to left takes everything it touches."),
    ),
    "Fission180_ElecSchInfo": _tip(
        tr("What is chosen: its name, its value, its pins and their nets."),
        tr("Opens the Inspector. There you read and change what is chosen; with nothing chosen it shows the sheet's paper and title block."),
        [tr("Click a part or a net."), tr("Click Info.")], "info", tr("Several parts chosen: one edit changes all of them."),
    ),
    "Fission180_ElecSchFind": _tip(
        tr("Find a part or a net and light it."),
        tr("Lists every part and every net of the whole design. A click goes to its sheet and lights it up."),
        [tr("Click Show (Ctrl+F)."), tr("Type part of a name: R1, GND, NE555."), tr("Click a line to go there.")], "find",
        tr("The list switches between components and nets at the top."),
    ),
    "Fission180_ElecSchGrid": _tip(
        tr("The grid that things snap to."),
        tr("Pins and wires meet on the grid of 0.1 inch (2.54 mm): that is what most parts are drawn on. A finer grid is for texts and lines."),
        [tr("Click Grid Settings."), tr("Choose the step."), tr("Choose whether the grid shows.")], "grid", tr("Keep 0.1 inch for parts and nets, or pins will not meet."),
    ),
    "Fission180_ElecSchLayers": _tip(
        tr("Choose which kinds of things show on the sheet."),
        tr("Hide names, notes, the frame or the marks to see the rest better. Only this window changes, nothing in the design."),
        [tr("Click Display Layers."), tr("Click a kind to hide or show it.")], "layers", tr("Show All brings everything back."),
    ),
}
BOARD = {
    # ------------------------------------------------------------------ SWITCH
    "Fission180_ElecPush3DOptions": _tip(
        tr("Show the 3D board and choose what is on it."),
        tr("The 3D board follows the 2D PCB by itself. Here you say how much of it shows: traces and print as a picture, copper as bodies, parts "
        "from your own 3D models."),
        [tr("Click Push to 3D PCB with Options: the 3D view comes to the front."), tr("Tick what the board shows, then click OK.")],
        "push3d_options", tr("Copper as bodies takes longer to build: use it for what is exported or simulated."),
    ),
    "Fission180_ElecPcbUpdate": _tip(
        tr("Bring what is new in the schematic to the board, after a look at the list."),
        tr("A window lists new parts, parts that are gone, other packages, values and nets. What you placed and routed stays where it is. "
        "The board follows most changes by itself; this shows what is still open."),
        [tr("Click Update from Schematic."), tr("Read the list."), tr("Click Update.")],
        "update", tr("Ctrl+Z takes the whole update back."),
    ),
    "Fission180_ElecImport": _tip(
        tr("Bring a KiCad or EAGLE design, or a library, into this design."),
        tr("Schematic, board, rules and libraries come in together and can be edited here. The files on your disk are not changed. What "
        "Fission 180 does not know in a KiCad file it keeps, and it tells you so."),
        [tr("Click Import Electronics."), tr("Choose the project or schematic file."), tr("Read the notes, then work on as usual.")],
        "import", tr("A .kicad_sym, .kicad_mod or .lbr file adds parts to the design's library."),
    ),
    "Fission180_ElecExportKiCad": _tip(
        tr("Write the electronics design as a KiCad project."),
        tr("The folder gets the schematic, the board, the rules and the libraries as KiCad's own files. Someone with KiCad can go on "
        "with it, or you check the board there."),
        [tr("Click Export KiCad Project."), tr("Choose a folder."), tr("Open the .kicad_pro file in KiCad.")],
        "export_kicad", tr("Files that are there already are only replaced after you agree."),
    ),
    # ------------------------------------------------------------------ PLACE
    "Fission180_ElecPcbShape": _tip(
        tr("Draw the board's outline or a cutout, or take it from a sketch."),
        tr("The outline is where the board is cut. A rectangle, a circle or any polygon can be drawn. Taken from a sketch, the outline follows it: change the "
        "sketch and the board changes."),
        [tr("Click Board Shape."), tr("Choose the shape and the corner radius in the Inspector."), tr("Click a corner, then the opposite one, or type 40 x 30.")],
        "board_shape", tr("Makes: A cutout gives a hole inside the board."), tr("From a Sketch... takes a closed sketch of the design."),
    ),
    "Fission180_ElecPcbMove": _tip(
        tr("Move parts on the board; their airwires and traces follow."),
        tr("A click picks a part up, the next click puts it down on the grid. The airwires show while you move which way is short. "
        "What comes too close to something else is marked at once."),
        [tr("Press M, or drag a part directly."), tr("Right-click turns it by 90 degrees."), tr("Click where it goes.")],
        "pcb_move", tr("The middle mouse button turns the part over to the other side."), tr("While it hangs on the pointer the arrow keys move it by a step of the grid."),
    ),
    "Fission180_ElecPcbHole": _tip(
        tr("Make a hole for a screw, bare or with a ring of copper."),
        tr("Each click makes a hole. It goes through the board in the 3D view too, and into the drill file."),
        [tr("Click Hole."), tr("Type the size in the Inspector: 3.2 mm for M3."), tr("Click where the hole goes.")],
        "pcb_hole", tr("With a copper ring the hole can carry a signal, often GND."),
    ),
    "Fission180_ElecPcbLock": _tip(
        tr("Keep what is chosen where it is."),
        tr("A locked part, trace or via cannot be moved by accident. A second click on Lock frees it again."),
        [tr("Click the part, or drag a window over several."), tr("Click Lock."), tr("Click it again to unlock.")],
        "pcb_lock", tr("Lock connectors that have to meet the case."), tr("The filter in the Layers panel can keep locked things out of a click."),
    ),
    "Fission180_ElecPcbLockAll": _tip(
        tr("Keep every part where it is, or free them all."),
        tr("Good when the parts stand right and only traces are drawn. When all parts are locked already, the same button unlocks them."),
        [tr("Place all parts."), tr("Click Lock All."), tr("Click it again to move parts.")], "pcb_lock_all",
    ),
    # ------------------------------------------------------------------ ROUTE
    "Fission180_ElecPcbRoute": _tip(
        tr("Draw a trace by hand, from pad to pad."),
        tr("The trace starts at a pad and goes round what is in its way, always at the distance the rules ask for. The airwire shows where it has to "
        "go. On the last pad it ends by itself."),
        [tr("Press R and click a pad."), tr("Click the corners."), tr("Space changes the layer with a via."), tr("Click the pad it goes to.")],
        "route", tr("Backspace takes the last corner back; type a number for another width."), tr("Push in the Inspector moves other traces aside."),
        tr("/ or a right click lets the corner go the other way."),
    ),
    "Fission180_ElecPcbPair": _tip(
        tr("Draw the two traces of a pair of signals side by side."),
        tr("Fast signals such as USB travel on two traces that keep the same gap and should be equally long. The Inspector shows both lengths and the "
        "difference while you draw."),
        [tr("Name the two nets alike but for the end: D+ and D-, or CLK_P and CLK_N."), tr("Click the pad of one of them."), tr("Click the corners."),
         tr("Click a pad at the other end.")],
        "pcb_pair", tr("Width and gap come from the net class; type others in the Inspector."), tr("It ends in the open too: press Enter."),
    ),
    "Fission180_ElecPcbMultiple": _tip(
        tr("Draw several traces beside each other in one go."),
        tr("For a bus or a ribbon of signals: the traces run in parallel at the distance the rules ask for and turn their corners together."),
        [tr("Click Route Multiple."), tr("Click the pads the traces begin at, then press Enter."), tr("Click the corners."), tr("Click a pad at the other end.")],
        "pcb_multiple", tr("Backspace takes the last corner back."),
    ),
    "Fission180_ElecPcbVia": _tip(
        tr("Put a via: a small plated hole that joins the layers."),
        tr("It takes the net of what it lands on. When the place is a little too near to other copper it moves aside, and when there is no "
        "room it says what is in the way."),
        [tr("Click Via (Alt+V)."), tr("Click on a trace, a pad or a pour.")],
        "via", tr("Size and signal are in the Inspector."), tr("While you route, Space puts the via by itself."),
    ),
    "Fission180_ElecPcbStitch": _tip(
        tr("Join the pours of a net on both sides with a grid of vias."),
        tr("Usual for GND: current and heat find short ways between top and bottom. Vias go only where there is room by the rules."),
        [tr("Make a pour of the same net on both layers."), tr("Click Via Stitching."), tr("Choose the signal and the distance, then OK.")],
        "stitch", tr("2 to 5 mm is a usual distance."),
    ),
    "Fission180_ElecPcbFanout": _tip(
        tr("Give every surface pad of a part a short trace and a via."),
        tr("For chips whose pads are to reach an inner layer or the back: each pad with a net gets its way through the board. What would come too close to "
        "something else is left out and told."),
        [tr("Click the part, or several."), tr("Click Fanout Device."), tr("Say how far from its pad a via may be, then click OK.")],
        "fanout", tr("Pads that are connected already can stay as they are."),
    ),
    "Fission180_ElecPcbFanoutNet": _tip(
        tr("Give every surface pad of one signal a short trace and a via."),
        tr("Useful for a supply that has a layer of its own: all its pads go down to the pour in one step."),
        [tr("Click Fanout Signal."), tr("Choose the signal, for example GND."), "Click OK."],
        "fanout_net", tr("Make the pour first: the vias join it when it is filled."),
    ),
    "Fission180_ElecPcbRatsnest": _tip(
        tr("Fill the pours again and count what is still to be routed."),
        tr("An airwire is a thin line between two pads that belong together and have no copper between them yet. The number left to route also "
        "stands at the lower right."),
        [tr("Click Ratsnest."), tr("Read how many connections are open."), tr("Follow the thin lines to find them.")], "ratsnest",
    ),
    # ------------------------------------------------------------------ QUICK ROUTE
    "Fission180_ElecPcbQuickWire": _tip(
        tr("Click one airwire and it is routed for you."),
        tr("The way is looked for on all copper layers and keeps to the rules. When there is none it says so and changes nothing."),
        [tr("Click QuickRoute Airwire."), tr("Click a thin line.")], "quick_wire", tr("Ctrl+Z takes it back."),
    ),
    "Fission180_ElecPcbQuickNet": _tip(
        tr("Click one airwire and its whole net is routed."),
        tr("All open connections of that signal are routed one after the other. What is routed already stays as it is."),
        [tr("Click QuickRoute Signal."), tr("Click any airwire of the net.")], "quick_net", tr("Do supplies first, by hand or with a pour."),
    ),
    "Fission180_ElecPcbQuickMany": _tip(
        tr("Route several signals in one go."),
        tr("The router finds ways for the signals you pick and leaves the others open. What is routed already stays as it is."),
        [tr("Click QuickRoute Multiple."), tr("Click an airwire of each signal; a second click takes it out again."), tr("Press Enter.")],
        "quick_many", tr("Choose parts first, and all their signals are routed at once."),
    ),
    "Fission180_ElecPcbAuto": _tip(
        tr("Let Fission 180 look for traces for everything that is open."),
        tr("It works on the whole board, or on the nets of what is chosen. Traces that are there stay. Good for simple boards; on a crowded one it says "
        "what it could not route."),
        [tr("Place the parts and route what matters by hand."), tr("Click Autorouter."), tr("Choose the layers and click Route."), tr("Run DRC afterwards.")],
        "autorouter", tr("Stop keeps what is found so far, Cancel keeps nothing."), tr("Better places for the parts help more than anything else."),
    ),
    # ------------------------------------------------------------------ UNROUTE
    "Fission180_ElecPcbRipup": _tip(
        tr("Take a piece of a trace or a via back."),
        tr("The connection becomes an airwire again and can be routed anew."),
        ["Press U.", tr("Click the trace or the via.")], "ripup", tr("Shift+click takes all of it from pad to pad, Ctrl+click the whole net."),
        tr("With traces chosen first, those go at once."),
    ),
    "Fission180_ElecPcbRipupNet": _tip(
        tr("Take all traces and vias of one net back."), tr("Every piece of that signal goes and its airwires come back. Pours stay."),
        [tr("Click Ripup Connected."), tr("Click any trace of the net.")], "ripup_net",
    ),
    "Fission180_ElecPcbRipupPath": _tip(
        tr("Take one connection back, from pad to pad."), tr("All pieces and vias between two pads go together; the rest of the net stays."),
        [tr("Click Ripup Part to Part."), tr("Click a trace of the connection.")], "ripup_path",
    ),
    "Fission180_ElecPcbRipupAll": _tip(
        tr("Take all traces and vias off the board."), tr("Parts, outline and pours stay where they are. Good for a fresh start after the parts were placed anew."),
        [tr("Click Ripup All."), tr("Route again, by hand or with the Autorouter.")], "ripup_all", tr("Ctrl+Z brings everything back."),
    ),
    # ------------------------------------------------------------------ COPPER POUR
    "Fission180_ElecPcbPour": _tip(
        tr("Fill an area with the copper of a net."),
        tr("The copper flows round other pads and traces with the distance the rules ask for, and joins the pads of its own net. Usual for GND, so that it "
        "needs hardly any traces."),
        [tr("Click Copper Pour."), tr("Choose the signal and the layers, then OK."), tr("Click the corners; Enter closes the area.")],
        "pour", tr("Thermals join a pad with thin spokes: easier to solder."), tr("With a pour chosen, the same button opens its settings."),
    ),
    "Fission180_ElecPcbPourOutline": _tip(
        tr("Fill the whole board with the copper of a net."),
        tr("The pour is as large as the board's outline and stays away from its edge as the rules ask."),
        [tr("Click Copper Pour from Outline."), tr("Choose the signal, often GND, and the layers."), "Click OK."],
        "pour_outline", tr("GND on both sides with Via Stitching is a good habit."),
    ),
    "Fission180_ElecPcbKeepout": _tip(
        tr("Mark an area where no copper, vias or parts may go."),
        tr("You choose what is not allowed there and on which layers. Pours leave the area free, the check reports the rest."),
        [tr("Click Copper Pour Cutout."), tr("Tick what is not allowed, then OK."), tr("Click the corners; Enter closes the area.")],
        "keepout", tr("The space round an antenna is the usual reason."),
    ),
    # ------------------------------------------------------------------ MODIFY
    "Fission180_ElecPcbRotate": _tip(
        tr("Turn what is chosen by 90 degrees."), tr("Several parts turn together about their common middle. While a part is on the pointer it turns there."),
        [tr("Click the part, or drag a window over several."), tr("Click Rotate.")], "pcb_rotate", tr("The Inspector takes any angle: type 45."),
    ),
    "Fission180_ElecPcbFlip": _tip(
        tr("Put what is chosen on the other side of the board."),
        tr("A part from the top goes to the bottom, mirrored as it is in reality, with its texts. Traces go to the layer on the other side."),
        [tr("Click the part."), tr("Click Flip.")], "pcb_flip", tr("Parts on both sides cost more to have assembled."),
    ),
    "Fission180_ElecPcbAlignLeft": _tip(
        tr("Line things up at their left edges."), tr("They all move to the leftmost one, only sideways."),
        [tr("Drag a window over the parts."), tr("Click Align Left.")], "align_left",
    ),
    "Fission180_ElecPcbAlignRight": _tip(
        tr("Line things up at their right edges."), tr("They all move to the rightmost one, only sideways."),
        [tr("Drag a window over the parts."), tr("Click Align Right.")], "align_right",
    ),
    "Fission180_ElecPcbAlignTop": _tip(
        tr("Line things up at their top edges."), tr("They all move to the highest one, only up and down."),
        [tr("Drag a window over the parts."), tr("Click Align Top.")], "align_top",
    ),
    "Fission180_ElecPcbAlignBottom": _tip(
        tr("Line things up at their bottom edges."), tr("They all move to the lowest one, only up and down."),
        [tr("Drag a window over the parts."), tr("Click Align Bottom.")], "align_bottom",
    ),
    "Fission180_ElecPcbAlignColumn": _tip(
        tr("Put the middles of things one below the other."), tr("They move sideways until all their middles stand in one column."),
        [tr("Drag a window over the parts."), tr("Click Align in a Column.")], "align_column",
    ),
    "Fission180_ElecPcbAlignRow": _tip(
        tr("Put the middles of things side by side."), tr("They move up and down until all their middles stand in one row."),
        [tr("Drag a window over the parts."), tr("Click Align in a Row.")], "align_row",
    ),
    "Fission180_ElecPcbSpreadX": _tip(
        tr("Spread three or more things evenly from left to right."), tr("The outer two stay, those between get the same distance."),
        [tr("Drag a window over the parts."), tr("Click Distribute Across.")], "spread_x",
    ),
    "Fission180_ElecPcbSpreadY": _tip(
        tr("Spread three or more things evenly from top to bottom."), tr("The outer two stay, those between get the same distance."),
        [tr("Drag a window over the parts."), tr("Click Distribute Down.")], "spread_y",
    ),
    "Fission180_ElecPcbArray": _tip(
        tr("Repeat holes, vias or drawings in rows, or round a middle."),
        tr("Rows and columns with a distance, or a number of copies round a point. Parts of the schematic cannot be repeated here: add them there."),
        [tr("Choose what is repeated."), tr("Click Array."), tr("Type how many and how far apart, then OK.")], "array",
    ),
    "Fission180_ElecPcbName": _tip(
        tr("Name what is chosen, or see its net."),
        tr("Parts of the schematic are named there and the board follows. A trace shows its net in the Inspector, where another one can be chosen."),
        [tr("Click one part or one trace."), "Press N."], "pcb_name",
    ),
    "Fission180_ElecPcbValue": _tip(
        tr("Type another value for a part."), tr("The text on the board is typed over where it stands."),
        [tr("Click the part."), tr("Press V and type, for example 330.")], "pcb_value",
    ),
    "Fission180_ElecPcbSplit": _tip(
        tr("Give a trace a corner."), tr("The piece becomes two that meet where you click. Drag either one to make the trace go another way."),
        [tr("Click Split."), tr("Click on the trace where it gets a corner."), tr("Press Esc, then drag a piece.")], "split",
    ),
    "Fission180_ElecPcbSlice": _tip(
        tr("Draw a line across traces: each one it crosses is cut in two."),
        tr("Without a gap the halves stay joined and can go their own ways, for example over to another width. With a gap the traces are cut open, and "
        "airwires show what is to be routed again."),
        [tr("Click Slice."), tr("Type a gap in the Inspector, or leave 0."), tr("Click on one side of the traces, then on the other.")],
        "pcb_slice", tr("Only traces on layers that show are cut."), tr("Optimize joins halves without a gap again."),
    ),
    "Fission180_ElecPcbReplace": _tip(
        tr("Give parts another footprint: a smaller resistor, another package."),
        tr("Place, turn, name and value stay, and so do the nets. Traces stay where they are: where they no longer reach a pad an airwire shows it."),
        [tr("Choose one part, or several alike."), tr("Click Replace."), tr("Type a few letters, such as 0603, and choose the footprint."), tr("Click Replace in the window.")],
        "pcb_replace", tr("The schematic's part gets the new footprint too."), tr("Only footprints with the same pins are listed."),
    ),
    "Fission180_ElecPcbMiter": _tip(
        tr("Cut off or round the corner of a trace."),
        tr("The corner becomes a slanted piece or an arc of the size you type. The trace stays connected."),
        [tr("Click Miter."), tr("Choose Straight or Rounded and the size in the Inspector."), tr("Click the corners, one after the other.")],
        "pcb_miter",
    ),
    "Fission180_ElecPcbOptimize": _tip(
        tr("Take pieces of a trace that go straight on together."),
        tr("After much changing a straight trace can be made of many pieces. They become one, so that a click takes all of it. The copper stays the same."),
        [tr("Choose traces, or nothing for the whole board."), tr("Click Optimize.")],
        "pcb_optimize",
    ),
    "Fission180_ElecPcbDelete": _tip(
        tr("Delete what is chosen."),
        tr("Traces and vias go back to airwires, drawings, pours and holes go. A part of the schematic is deleted there, and the board follows."),
        [tr("Choose it."), tr("Press Del.")], "pcb_delete", tr("Del on a part's name or value hides that text."),
    ),
    # ------------------------------------------------------------------ DOCUMENT
    "Fission180_ElecPcbLine": _tip(
        tr("Draw lines on the silkscreen or another layer."), tr("The silkscreen is the print on the board. Layer and line width are in the Inspector."),
        [tr("Click Line."), tr("Click the points."), tr("Press Enter to end.")], "pcb_line", tr("Type a number for the length of a piece."),
    ),
    "Fission180_ElecPcbText": _tip(
        tr("Write on the silkscreen or another layer."), tr("Good for a name, a version or what a pin is for. Text on the bottom is mirrored, so that it reads right from "
        "below."),
        ["Press T.", tr("Choose layer and height in the Inspector."), tr("Click the place and type.")], "pcb_text", tr("Text under 1 mm is hard to print and to read."),
    ),
    "Fission180_ElecPcbArc": _tip(
        tr("Draw an arc through three points."), tr("Start, a point on the arc, end. Layer and line width are in the Inspector."),
        [tr("Click Arc."), tr("Click the start."), tr("Click a point on the arc, then its end.")], "pcb_arc",
    ),
    "Fission180_ElecPcbCircle": _tip(
        tr("Draw a circle on the silkscreen or another layer."), tr("It is a drawing, not a hole: for that take Hole."),
        [tr("Click Circle."), tr("Click the middle."), tr("Click a point on it, or type the diameter.")], "pcb_circle", tr("Filled makes a dot of it."),
    ),
    "Fission180_ElecPcbRectangle": _tip(
        tr("Draw a rectangle on the silkscreen or another layer."), tr("It can be empty or filled. Layer and line width are in the Inspector."),
        [tr("Click Rectangle."), tr("Click two opposite corners, or type 20 x 10 after the first.")], "pcb_rectangle",
    ),
    "Fission180_ElecPcbPolygon": _tip(
        tr("Draw a closed shape with any corners."), tr("It can be empty or filled. For copper that belongs to a net take Copper Pour."),
        [tr("Click Polygon Shape."), tr("Click the corners."), tr("Press Enter, or click the first corner again.")], "pcb_polygon",
    ),
    # ------------------------------------------------------------------ RULES
    "Fission180_ElecPcbDimension": _tip(
        tr("Draw a dimension: a line with arrows and the distance."),
        tr("For the drawing of the board and for the person who makes the case. It measures between two places; ends of traces, pads and corners are caught."),
        [tr("Click Dimension."), tr("Click the first place, then the second."), tr("Click where the line goes.")],
        "pcb_dimension", tr("Straight, Horizontal or Vertical and the layer are in the Inspector."), tr("On the layer Drawings it is not printed on the board."),
    ),
    "Fission180_ElecPcbRules": _tip(
        tr("Say what your board maker can make."),
        tr("Least distances, trace widths and holes. Routing, pours and the check all keep to these numbers. The makers list them on their websites."),
        [tr("Click Design Rules."), tr("Type the maker's numbers."), tr("Click OK, then run DRC.")], "rules", tr("Findings sets what is an error, a warning or nothing."),
    ),
    "Fission180_ElecPcbDrc": _tip(
        tr("Check the whole board against the rules."),
        tr("It finds copper that is too close, open connections, holes too near to the edge and more. Each finding is marked on the board and "
        "listed in the Errors panel."),
        [tr("Click DRC (Ctrl+D)."), tr("Click a finding to go there."), tr("Repair it and check again.")], "drc", tr("Always check before you order."),
    ),
    "Fission180_ElecPcbErrors": _tip(
        tr("Show the list of the last check."), tr("A click on a line goes to the place on the board. A finding that is all right can be accepted."),
        [tr("Click Errors."), tr("Click a finding.")], "pcb_errors",
    ),
    "Fission180_ElecPcbClasses": _tip(
        tr("Give groups of nets their own widths and distances."),
        tr("A class holds trace width, clearance and via size. Each net is in one class, and all others are in the first. New traces take the width of "
        "their class."),
        [tr("Click Net Classes."), tr("Click New Class and type its values."), tr("Choose the class beside each net."), "Click OK."], "classes",
        tr("0.5 mm for supplies is a good habit."),
    ),
    "Fission180_ElecPcbStack": _tip(
        tr("Choose two or more copper layers and how thick the board is."),
        tr("Four layers give room for a GND and a supply plane inside; they cost more. The 3D board takes the thickness over."),
        [tr("Click Layer Stack Manager."), tr("Choose the number of layers."), tr("Type the thickness, usually 1.6 mm, then OK.")], "stack",
    ),
    # ------------------------------------------------------------------ MANUFACTURING
    "Fission180_ElecCamPreview": _tip(
        tr("Look at the files for the board maker before they are written."),
        tr("Every layer shows as the maker will read it. This is the best way to see a missing hole or a text in the wrong place."),
        [tr("Click CAM Preview."), tr("Click a layer; Ctrl+click shows several over each other."), tr("Read the notes on the left.")], "cam_preview",
    ),
    "Fission180_ElecFabrication": _tip(
        tr("Write the files a board maker needs: Gerber, drill, parts list, places and a drawing."),
        tr("The window shows every file and what the checks say. The zip is what you upload at the maker."),
        [tr("Run DRC first."), tr("Click the command and choose your maker."), tr("Choose the folder and click Save Files.")], "fabrication",
        tr("Parts list and places are only needed when the maker also solders."),
    ),
    "Fission180_ElecBom": _tip(
        tr("List all parts to buy."), tr("Equal parts share a line with their quantity. The columns can be those your assembler asks for."),
        [tr("Click Bill of Materials."), tr("Choose the columns."), tr("Click Save... or Copy.")], "bom", tr("Fill in MPN in the schematic and it shows here."),
    ),
    "Fission180_ElecPositions": _tip(
        tr("List where each part sits, for the machine that places them."), tr("Each line has the part's name, its place, its angle and its side."),
        [tr("Click Pick-and-Place List."), tr("Choose the columns of your assembler."), tr("Click Save...")], "positions",
        tr("Only needed when the maker also solders the parts."),
    ),
    # ------------------------------------------------------------------ SELECT
    "Fission180_ElecPcbSelect": _tip(
        tr("Back to choosing with the pointer."), tr("Click a part, a trace or a via, or drag a window over several. Shift adds to what is chosen."),
        [tr("Click Select, or press Esc."), tr("Click what you want to change.")], "pcb_select", tr("A double click on a trace takes all of it."),
    ),
    "Fission180_ElecPcbInfo": _tip(
        tr("Show everything about what is chosen, to read or to change."), tr("Place, angle and side of a part, net and width of a trace. With nothing chosen it tells about the "
        "board."),
        [tr("Click a part or a trace."), tr("Click Info."), tr("Type a new value in a line.")], "pcb_info",
    ),
    "Fission180_ElecPcbShow": _tip(
        tr("Find a part or a net by its name."), tr("The board moves to the part. A net lights up with all its pads and traces."),
        [tr("Click Show."), tr("Type R1 or GND and press Enter.")], "pcb_show", tr("Esc puts the net out again."),
    ),
    "Fission180_ElecPcbMeasure": _tip(
        tr("Measure between two places on the board."), tr("The middles of pads and vias, ends of traces and corners of the outline are taken exactly."),
        [tr("Click Measure."), tr("Click the first place, then the second.")], "measure",
    ),
    "Fission180_ElecPcbGrid": _tip(
        tr("Choose the grid that parts, traces and drawings snap to."),
        tr("A coarse grid keeps parts in line, a fine one is for narrow places. Pads are caught wherever they are."),
        [tr("Click Grid Settings."), tr("Choose a step.")],
        "pcb_grid", tr("Hold Alt for the finer grid while you move."),
    ),
    "Fission180_ElecPcbLayers": _tip(
        tr("Choose which layers show, and in which colour."), tr("Click a layer's name to work on it: new traces go there. The panel also sets what a click takes."),
        [tr("Click Display Layers."), tr("Tick what you want to see.")], "pcb_layers",
    ),
    "Fission180_ElecPcbBelow": _tip(
        tr("See the board from the other side."), tr("As if you turned it over on the table: the bottom's texts read right. Nothing on the board changes."),
        ["Press F.", tr("Press F again for the top.")], "below",
    ),
}
LIBRARY = {
    "Fission180_ElecLibComponent": _tip(
        tr("Make a part of your own: symbol, footprint, 3D model and data."),
        tr("The symbol is what you see in the schematic, the footprint the pads on the board. The part belongs to this design; Export takes it to others."),
        [tr("Click Create New Component."), tr("Type its name and prefix, then click Make It."), tr("Fill in the pins, then choose a footprint.")], "lib_component",
        tr("The data sheet has everything you need: pin table and pad sizes."),
    ),
    "Fission180_ElecLibSymbol": _tip(
        tr("Make a new part, starting with its symbol."), tr("Type the pins in the table and the box draws itself round them."),
        [tr("Click Create New Symbol."), tr("Type the part's name."), tr("Type number, name, kind and side of each pin.")], "lib_symbol",
        tr("The kind matters: the ERC uses it."),
    ),
    "Fission180_ElecLibFootprint": _tip(
        tr("Give the part its pads."), tr("The Package Generator makes them from the sizes in the data sheet. You can also take a footprint of the library, or put "
        "pad by pad."),
        [tr("Choose your part."), tr("Click Create New Footprint."), tr("Choose one of the three ways.")], "lib_footprint",
    ),
    "Fission180_ElecLibPackage": _tip(
        tr("Give the part its 3D model."), tr("A STEP file, a body of this design, or the shape the Package Generator made."),
        [tr("Choose your part."), tr("Click Create New Package."), tr("Choose where the model comes from.")], "lib_package",
        tr("Many makers offer STEP files of their parts."),
    ),
    "Fission180_ElecLibGenerator": _tip(
        tr("Make footprint and 3D shape from the package's sizes."), tr("Choose the family, such as SOIC or QFN, and a ready-made size, or type the numbers of the data sheet. The picture "
        "follows as you type."),
        [tr("Click Package Generator."), tr("Choose the family and size."), tr("Compare with the data sheet."), tr("Click Make Footprint.")], "lib_generator",
    ),
    "Fission180_ElecLibUpdateAll": _tip(
        tr("Bring the placed parts up to date with their library."),
        tr("Every part on the sheet and on the board gets the symbol, the package and the data its library has now. Place, name, value and traces stay as they are."),
        [tr("Change your part in the library."), tr("Click Update Design from All Libraries."), tr("Read what it says: pins at a new place need their wire drawn anew."),
         tr("Run the ERC and the DRC.")],
        "lib_update_all", tr("Fission 180's own parts are brought to their present version too."),
    ),
    "Fission180_ElecLibPin": _tip(
        tr("Put a pin on the symbol by hand."), tr("Each click makes the next one, numbered on. In the table on the right the box draws itself instead."),
        [tr("Click Pin."), tr("Press R to turn it."), tr("Click where a wire will end.")], "lib_pin",
    ),
    "Fission180_ElecLibPinArray": _tip(
        tr("Make several pins at once, numbered on."), tr("Count, first number, kind and side are asked. The names are typed in the table afterwards."),
        [tr("Click Pin Array."), tr("Type the count and choose the side."), "Click OK."], "lib_pin_array",
    ),
    "Fission180_ElecLibPadSMD": _tip(
        tr("Put pads for a part that sits on the surface."), tr("Each click makes the next one, numbered on. Its size is in the panel on the right."),
        ["Press P.", tr("Type width and height from the data sheet."), tr("Click where the pads go.")], "lib_pad_smd", tr("R turns the pad."),
    ),
    "Fission180_ElecLibPadSMDArray": _tip(
        tr("Make one or two rows of pads at once."), tr("Pitch is the distance from the middle of one pad to the next. Two rows are numbered as on a chip: down one side, up the other."),
        [tr("Press Shift+P."), tr("Type pads, pitch and sizes."), "Click OK."], "lib_pad_smd_array",
    ),
    "Fission180_ElecLibPadPTH": _tip(
        tr("Put pads with a plated hole, for parts with legs."), tr("The hole should be 0.2 to 0.3 mm wider than the leg. Each click makes the next pad."),
        [tr("Click PTH Pad."), tr("Type pad size and hole in the panel."), tr("Click where the pads go.")], "lib_pad_pth",
    ),
    "Fission180_ElecLibPadPTHArray": _tip(
        tr("Make one or two rows of pads with holes."), tr("2.54 mm is the pitch of pin headers and breadboards."),
        [tr("Click PTH Pad Array."), tr("Type pads, pitch and hole."), "Click OK."], "lib_pad_pth_array",
    ),
    "Fission180_ElecLibHole": _tip(
        tr("Make a hole without copper, for a peg or a screw."), tr("It has no number and joins no pin."),
        [tr("Click Hole."), tr("Type its size in the panel."), tr("Click where it goes.")], "lib_hole",
    ),
    "Fission180_ElecLibAlign": _tip(
        tr("Bring the 3D model onto the pads."), tr("The model shows from above, from the front and from the side, over the footprint."),
        [tr("Click Align Package."), tr("Drag the model in a view, or type its place and angle."), tr("Check that the legs stand on the pads.")], "lib_align",
    ),
    "Fission180_ElecLibConnect": _tip(
        tr("Say which pin of the symbol goes to which pad."), tr("Pins and pads with the same number are joined already. A wrong pair here is a wrong board, so compare "
        "with the data sheet."),
        [tr("Click Connect."), tr("Click the pad of the pin that is marked."), tr("Go on until no pin is open.")], "lib_connect",
        tr("Shift+click adds a further pad to the same pin."),
    ),
    "Fission180_ElecLibVariant": _tip(
        tr("Make the same part in another package."), tr("The new part has the same symbol and data. You choose its footprint."),
        [tr("Choose your part."), tr("Click New Variant and type its name."), tr("Choose the other footprint.")], "lib_variant",
    ),
    "Fission180_ElecLibPrefix": _tip(
        tr("Set the letters before the part's number."), tr("R for resistors, C for capacitors, U for chips, J for connectors. The schematic numbers new parts with it."),
        [tr("Click Prefix."), tr("Type the letters.")], "lib_prefix",
    ),
    "Fission180_ElecLibAttribute": _tip(
        tr("Add manufacturer, part number and fields of your own."), tr("They go along to the schematic and into the parts list."),
        [tr("Click Attribute."), tr("Type the manufacturer and the part number (MPN).")], "lib_attribute",
    ),
}


BOARD3D = {  # the 3D PCB tab (electronics_board3d_ui.py, electronics_enclosure_ui.py)
    "Fission180_ElecPush2D": _tip(
        tr("Go to the 2D board; what was moved in 3D is there already."),
        tr("A part or an outline changed in the 3D view changes the 2D board in the same undo step, and the other way round, so there is "
        "nothing to send. This opens the 2D board so that you can go on routing."),
        [tr("Move a part in the 3D view."), tr("Click Push to 2D PCB: its footprint has moved, with its airwires.")],
        "push2d", tr("Where the board stands in an assembly never changes the 2D board."),
    ),
    "Fission180_ElecLinkOutline": _tip(
        tr("Let the board's outline follow a sketch or a flat face."),
        tr("For a board that is there already: its edge is taken from the sketch and follows it from then on. Closed curves inside the outline "
        "become cut-outs. The same dialog breaks the link; the board then keeps its shape."),
        [tr("Click Link to 2D PCB."), tr("Click a sketch or a flat face in the 3D view."), tr("Click OK. To undo the link, open it again and click Break Link.")],
        "link_outline", tr("Dragging an edge on the 2D board changes the linked sketch too, where the sketch's constraints allow it."),
    ),
    "Fission180_ElecLinkAgain": _tip(
        tr("Restore a broken link between the board's outline and its sketch."),
        tr("After Break Link the board keeps its shape while the sketch goes its own way. This links them again: the board takes the shape the "
        "sketch has now."),
        [tr("Click Re-associate Derived Outline."), tr("Look at the board: its edge is the sketch's again. Undo takes it back.")],
        "link_outline", tr("Only for a link that was broken and whose sketch is still there. For another sketch use Link to 2D PCB."),
    ),
    "Fission180_Elec3DSettings": _tip(
        tr("Choose what the 3D board shows and where 3D models are found."),
        tr("Parts of KiCad libraries name their 3D models as files: say here which folder they are in. Parts without a file get Fission 180's own "
        "shape, or a plain body of their size."),
        [tr("Click 3D PCB Settings."), tr("Choose the folder of the 3D models, when you have one."), tr("Tick what the board shows, then click OK.")],
        "settings3d", tr("Traces, pads and print are a picture on the board: they cost nothing and are not exported."),
        tr("Copper as bodies is for measuring to a trace; it is slow on a large board."),
    ),
    "Fission180_ElecHole3D": _tip(
        tr("Put a hole for a screw through the board."),
        tr("The hole is on the 2D board too, where traces and copper pours keep away from it. An ordinary Hole or Extrude in the 3D view would "
        "not reach the 2D board."),
        [tr("Click the board where the hole goes, then click PCB Hole."), tr("Type X, Y and the diameter."), tr("Give it a copper ring, or leave 0 for a bare hole. Click OK.")],
        "hole3d", tr("3.2 mm is for an M3 screw, 2.7 for M2.5, 2.2 for M2."), tr("Create Enclosure from Board puts a standoff under it."),
    ),
    "Fission180_ElecEnclosure": _tip(
        tr("Make a box with a lid around the board; its cut-outs follow the connectors."),
        tr("Makes a base with a standoff under every mounting hole and a lid that fits into it, with cut-outs for the connectors at the board's edge. "
        "Move a connector or change the outline and the box follows. It is made of ordinary sketches and extrudes: add your own."),
        [tr("Click Create Enclosure from Board."), tr("Set the walls, the room around the board and the corner radius."),
         tr("Untick parts that need no cut-out."), tr("Click OK. Click the enclosure and the command again to change it.")],
        "enclosure", tr("Its sizes are user parameters (Case_Wall, Case_Clearance): Change Parameters works too."),
        tr("Hide the lid in the browser to see inside."),
    ),
    "Fission180_ElecMovePart": _tip(
        tr("Move or turn a part on the board in the 3D view."),
        tr("Opens Move for the parts you picked. The footprint goes along on the 2D board, and its traces show as airwires where they no longer "
        "reach. A part stays on the board's surface."),
        [tr("Click a part of the board."), tr("Click Move Component."), tr("Drag an arrow or type the distance, then click OK.")],
        "part_move", tr("A locked part does not move: unlock it on the 2D board."),
    ),
    "Fission180_ElecFlipPart": _tip(
        tr("Put a part on the other side of the board."),
        tr("The part goes to the back (or back to the front) at the same place, turned over as a real one would be. Its footprint and its "
        "copper change sides on the 2D board."),
        [tr("Click a part of the board."), tr("Click Flip Component.")], "part_flip", tr("Its traces stay on their layer: route them again, or add a via."),
    ),
}
TIPS = {**SCHEMATIC, **BOARD, **BOARD3D, **LIBRARY}
