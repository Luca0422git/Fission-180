<!-- A copy of docs/fission180/electronics.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Electronics: from a circuit to a board you can order

A circuit board starts as a drawing of how the parts are connected (the **schematic**), becomes a plan of where they sit and
where the copper runs (the **2D PCB**), and ends as a few files that a board maker turns into the real thing. Fission 180
keeps all of it in one design: put a part into the schematic and it is on the board; move it on the board and it moves in 3D, next to
the case you draw for it.

It works the way Fusion's Electronics workspace does. No internet, no account and no other program are needed.

## Half an hour: a lamp with an LED

Three parts: a connector for 5 volts, a resistor, an LED. The resistor keeps the current small: (5 V - 2 V) / 330 ohm is
about 9 mA, right for a small LED.

### 1. The schematic

1. Open the **workspace button** at the left end of the ribbon and choose **ELECTRONICS**. Click **New Electronics Design**: the tab
   **Electronics Schematic** opens beside your 3D view. To give it a name, right-click **Electronics** in the browser, **Rename**: `Lamp`.
2. **PLACE > Place Component** (key `A`). Type `header 1x02` in the search, choose *Pin header 1x02*, **Place**, and click on the left
   side of the sheet. That is the connector, `J1`. **Esc** puts the tool away.
3. The same with `resistor 0805` and `led 0805`, to the right of it. While a part hangs on the pointer, `R` turns it.
   (0805 is a size: 2 x 1.25 mm, still good to solder by hand.)
4. Click the resistor, then **MODIFY > Value** (key `V`): `330`.
5. **CONNECT > Net** (key `R`): click pin 1 of the connector, then one end of the resistor. Click the other end of the
   resistor, then the LED's **A** (the triangle's wide side). Click the LED's **K**, then pin 2 of the connector.
6. Give the nets names: **CONNECT > Name** (key `N`), click the wire at pin 1: `+5V`; the one at pin 2: `GND`. Nets
   of the same name are one net, also without a wire between them and on another sheet.
7. **VALIDATE > ERC** (`Ctrl+E`) checks the circuit: *Nothing found*. In a circuit with chips, or with supply symbols from the library,
   it will say that nothing feeds +5V and GND: the current comes in through the connector, which it cannot know. Click such a
   line, then **Add Power Flag** under the list: that says "power comes in here".

### 2. The board

8. **SWITCH > Switch to PCB Document** (`Ctrl+2`). The three parts are there, joined by thin lines, the **airwires**: they
   show what has to be connected.
9. **PLACE > Board Shape**: click a corner, type `30 x 20`, **Enter**. (Or click **From a Sketch...** in the Inspector on the right:
   then the board follows a sketch of your design, and a case drawn from the same sketch always fits.)
10. **PLACE > Move** (key `M`): drag the parts onto the board, the connector to an edge. A right click turns the part. Turn them
    until the airwires are short and do not cross.
11. **ROUTE > Route Manual** (key `R`): click a pad, then corner by corner to the pad at the airwire's other end. The trace keeps
    its distance from everything else by itself. When something is in the way: `Space` makes a **via**, a small copper hole, and you go
    on below on the other side. **QUICK ROUTE > Autorouter** does what is left, or all of it.
12. **COPPER POUR > Copper Pour from Outline**, signal `GND`, **Bottom** ticked and **Top** not: the whole back becomes ground. Most boards have that.
13. **RULES > DRC** (`Ctrl+D`) looks for what a maker cannot make: gaps too narrow, traces too thin, and airwires you forgot.
    Click a line and the board shows the place. Go on when no error is left.

### 3. In 3D

14. **SWITCH > Push to 3D PCB**: the board with its parts stands in your design as a component. From now on it follows by itself: move the
    connector in 2D and it moves in 3D.
    **CREATE > Create Enclosure from Board** makes a case round it, a box and a lid. Tick the parts that need an opening, such as the
    connector; the openings follow when the part moves. Or build your own case round the board as usual.
    A copy of the board (**Paste New**, Insert, Save Copy As) has a circuit of its own. Pick the box together with the board: the copied
    box then follows the copied board, with sizes of its own in Change Parameters. A box copied alone follows no board.
    Traces, pads and names are a picture on the board. You see it in the 3D view, in a picture made in **RENDER**, and in a
    **USDZ** file (to look at the board on a phone). STEP, 3MF, STL and OBJ hold shapes only; the export says so.

### 4. The files for the maker

15. In the 2D PCB (or the 3D PCB), **MANUFACTURING > Export Gerber, NC Drill, Assembly and Drawing Outputs**. A window opens:
    - On the left: your **board maker** (it sets how the columns of the two lists are called; "Any board house" is always right
      for the board itself) and **which files** you want.
    - Below that: **what the checks still find.** In red stands what keeps the board from being made or from working, such as a
      connection without copper, a part of the schematic that is not on the board, or a supply that nothing feeds. The other
      lines are worth a look before you pay: findings that somebody accepted, rules that are switched off, a net's name that may
      be mistyped. You can save all the same; nothing is hidden and nothing is blocked. Under it is what the
      maker's order page will ask: size, layers, thickness, the narrowest trace, the smallest hole.
    - On the right: **the board as it will come back**, from above and from below, and every single layer. These pictures are
      read back from the finished files, so you see what the maker sees. Ctrl+click puts several layers over each other.
16. Choose the **folder**, then **Save Files**. The line below says how many files went where; **Open Folder** shows them.
    `...-gerbers.zip` is the one file you upload at the maker's. ("One zip with everything" packs all of it, lists and drawing
    too, into one file: good for sending to a friend.)

**Before you order:** print the file `...-drawing.pdf` without "fit to page" and lay your parts on it. It shows both sides in real
size, and a line of 50 mm to check your printer with. That finds most mistakes for nothing.

The two lists also have a place of their own in the same menu, as tables to look at first:

- **Bill of Materials**: which parts to buy and how many. Copy it into a spreadsheet, or save it.
- **Pick-and-Place List**: where each part sits and how it is turned. Only for a maker who also solders the parts on.
  How the makers call their columns is our best guess where the window says so: compare with the sample on their website.

## What is what

| Word | What it is |
|---|---|
| **Symbol** | a part in the schematic: what its pins do |
| **Footprint** (package) | the same part on the board: its pads and its size |
| **Net** | everything that is connected with each other, with a name: `GND`, `+5V`, `LED_A` |
| **Airwire** | a connection that has no copper yet |
| **Trace** | copper that connects; wider for more current |
| **Via** | a copper hole that leads from one side to the other |
| **Pour** | an area filled with the copper of one net, mostly ground |
| **ERC, DRC** | the checks of the schematic (is the circuit sensible) and of the board (can it be made) |
| **Gerber, drill** | the files a maker needs: a picture of every layer, and a list of the holes |

## Good to know

- **The library** has the usual parts: resistors, capacitors, LEDs, transistors, regulators, connectors, some chips. What
  is missing you [bring in](#bring-in-a-part), or make from its data sheet ([A part of your own](#a-part-of-your-own)). Check the size of the pads against the data sheet
  before you order: a footprint that is a little wrong is the most common reason for a board that does not work.
- **Each side undoes the other:** `Ctrl+Z` in the schematic also takes back what it did to the board.
- **Larger circuits** go on several sheets: the **+** beside the sheet's tab at the bottom makes one, the small arrow at the left lists
  them all. A net called `OUT` on one sheet is the same net as `OUT` on another.
- **A pin that stays open on purpose** gets a cross: **CONNECT > No Connect**, or click its line in the ERC list, then **Mark as Unused**.
- **Try the circuit before you build it:** see [Does my circuit work?](#does-my-circuit-work)
- **Tidy the drawing:** **MODIFY > Split** gives a wire a bend: click it and lay the bend where you want it. **Miter** cuts off a corner,
  and a click on the slanted piece makes it square again. **Pin Swap** lets two pins of a part change places (click one, then the other):
  the board follows, and the pins' names and numbers stay with them, so it is for pins that do the same job.
- **Wider traces for one net:** right-click the net in the schematic, **Class**. The board takes it over.
- **Title block:** click an empty place on the sheet; title, date and revision are in the Inspector. `${NAME}` stands for a variable of the
  project, as in KiCad.
- **When a trace is in the way:** while Route Manual runs, the Inspector's **Obstacles** says what happens. *Walkaround* goes round it,
  *Push* moves the other traces and vias aside.
- **USB and other pairs** (two nets called alike but for `+` and `-`, or `_P` and `_N`): **ROUTE > Route Differential Pair** (`Ctrl+R`),
  click a pad of one of them, then the pads at the other end. Both traces run side by side; the line under the board says how long each is and
  by how much they differ (the skew). Width and gap come from the net class. **Space** gives each a via, side by side, and both go on
  on the other side; **Shift+Space** puts one via behind the other, so that the two change places. Where the pads at the end are the
  other way round, the click there makes such a crossing by itself, if there is room.
- **Several traces beside each other:** **ROUTE > Route Multiple** (`Shift+R`), click their pads one after the other, press **Enter**,
  then click where they go. **Space** changes the layer here too.
- **What the Autorouter leaves open:** its window stays then and lists the connections (a click goes there), names the pads that no trace
  gets out of, and says what to try. Vias of a fanout that nothing uses in the end go away again.
- **Several signals at once:** **QUICK ROUTE > QuickRoute Multiple**, click an airwire of each, press Enter. With parts chosen first, all
  their signals are routed.
- **Cut traces:** **MODIFY > Slice**, click on one side of the traces and then on the other. The **Gap** in the Inspector opens them; with 0
  they stay joined.
- **Something is grey?** Rest the pointer on it: the tooltip says what it waits for, or what to use instead.
- **A part in another size:** choose it on the board, **MODIFY > Replace**. The list shows what has the same pins; the schematic is told.
- **Distances on the drawing:** **DOCUMENT > Dimension**, click two places and then where the line goes. It is for people to read,
  and is not made in copper.
- **More layers:** RULES > Layer Stack Manager, 2 or 4 copper layers.
- **Net classes** (RULES > Net Classes) give a group of nets wider traces: 0.5 mm for supplies is a good habit.
- **In a headset**, on the Quest too, a schematic or a board is a large screen in the room, worked with the laser: the trigger clicks and drags, **A** is the
  right click, **B** is Esc, the right thumbstick zooms, the left one moves the page, the tools are on **Y**. The grips move the screen and make it as large as
  you like: useful for small pins.
- **Mains voltage** is not for a first board. The checks here know distances, not what keeps a person safe.

## Does my circuit work?

Two checks answer it together, before you pay for a board.

1. **VALIDATE > ERC** looks at the **wiring**: a chip without a supply, a pin nobody connected, two outputs on one net. It knows
   every part, also microcontrollers. It does not calculate anything.
2. **SIMULATE > Simulate** **calculates** the circuit. Click it once for the panel, then **Simulate** in the panel. Nets called `+5V`,
   `3V3` or `+12V` have their supply already; give others one with **Add a supply at...**. *At rest* suits a lamp. A circuit
   that switches on and off by itself (a 555, a 74HC14 with a resistor and a capacitor, two transistors that take turns) starts with
   *Over time*, some blinks long.
3. Read the **verdict** at the top of the panel. It holds every part against what it stands, and says what to change:

   | It says | It means |
   |---|---|
   | *D1: 60 mA, it is made for 30 mA. A larger resistor helps: about 150 ohm in place of 47 (R1).* | the part gets too much: change it |
   | *R1: 0.4 W, a 0805 takes 0.125 W* | the resistor gets too hot: a larger size, or more ohms |
   | *D1 stays dark: 0 mA* | no harm, but it will not light: is it the wrong way round, is a switch open? |
   | *D1 blinks: 1.4 times a second, 5 mA while it is on* | what the lamp does over time |
   | *At rest cannot show whether D1 blinks... Click here to see it over time (3 s)* | click it: *Over time* is set and calculated |
   | *U1 was not simulated... Its wiring: 1 finding* | nobody calculated this part; below it stands what the ERC finds about it |
   | *J1, J2: connectors, nothing to simulate* | nothing to do about them |
   | *Not known of C1: what voltage it takes* | write it behind the value, such as `10u/16V`, and it is checked |
   | *Nothing exceeds a limit that is known.* | none of the parts that were calculated gets too much |

   **Click a line** and the part shows on the sheet; click a finding below a part and the ERC's list opens at it.
4. **Buttons and switches** are listed in the panel. Choose **Open** or **Closed**, and it calculates again.
5. For the curves click **Voltage Probe** and a net or a part.

**What this cannot tell you.** *Nothing exceeds a limit* is not the same as *it works*: compare the voltages with what you
expect. Left out are microcontrollers (their program is not run; give a net a square wave to stand in for a pin that
switches), memories, sensors, crystals, relays and chips that remember something, such as shift registers. Simple logic gates, the
74HC14, the NE555, op amps, comparators and the usual voltage regulators take part. To a part
that was left out you can give a SPICE model from its maker: click its line. Heat, noise, the board's copper and the
differences between two parts of the same kind are not in it either. The limits come from data sheets
([the list](dev/tracks/electronics-parts.md#what-the-parts-stand)); check the ones that matter with the sheet of the part you buy.

## Bring in a part

What is not among Fission 180's own parts, you can bring in. Whatever you place is copied into your design, with its footprint and
its 3D model: the design opens on any computer, also without the library.

**From KiCad, when it is installed.** There is nothing to do. `Place Component` (`A`) finds KiCad's own parts, more than 20,000 of
them, as soon as you type. The first time it needs a few seconds to read them. Nothing is copied from KiCad except the parts you place.

**From a website.** Many part makers and part websites offer a download for KiCad or EAGLE, mostly a zip.

1. Download the part for KiCad 6 or newer, or for EAGLE, with its 3D model (STEP) when there is one. Leave the zip packed.
2. Drop it on the window while your electronics design is open, or choose `LIBRARY > Open Library Manager`, then `More > Import Library...`.
3. Choose under `Into`: **This design**, or **My Library** if you will want it in other designs too.
4. Look at it once: do the pads fit the data sheet, does the 3D model stand on them? When the files do not say where the 3D model
   stands, Fission 180 puts it over the middle of the pads and tells you.

**From your own library.** My Library holds parts for all your designs. A part of a design goes in with `More > Copy to My Library`
in the Library tab. `Place Component` lists My Library at the top. When you change a part there, `Update Design from All Libraries`
brings the change into a design that uses it. A part you edited in the design itself stays as you made it. My Library is an ordinary folder with
KiCad files: you can copy it, back it up, and open it in KiCad. What you remove or replace moves to the folder `.fission180-trash` beside it.

**From other libraries.** `Libraries...` beside `Place` shows which ones are searched. Untick what you do not need; the arrow opens a
library so you can untick parts of it. `Add File` and `Add Folder` take in a `.kicad_sym`, an EAGLE `.lbr`, or a folder of them: a
team's, or a collection you downloaded. They stay where they are and are never changed. If a folder is not there, for example on
an unplugged drive, the list says so and everything else goes on working.

My Library is one place for electronic and mechanical parts: **INSERT > My Library...** shows both ([more about it](my-library.md)). An
electronic part goes from there onto your schematic. In a design without electronics it goes in as a component with its 3D model, for
example to build a case around a connector.

**The license** is shown with each part. "Not stated" means that its files say nothing: look where you got it before you pass it on.

## A part of your own

In the schematic's or the board's ribbon: `LIBRARY > Open Library Manager`. On the left is the list of all parts: yours under "In this design", then Fission 180's.

1. **New Part.** Give it a name and the letter its numbers begin with (`U` for a chip, `J` for a connector).
2. **Symbol.** Type the pins into the table: number, name, kind (input, output, power...), side. The box draws itself around them. You can
   also paste a whole table from a data sheet. Move a pin or draw something by hand and the box stops drawing itself; `Draw Box Again` brings it back.
3. **Footprint.** `Package Generator` makes it from the sizes in the data sheet, with its 3D model. Or take one that exists, or place
   the pads one by one.
4. **Connect.** Says which pin goes to which pad. `Connect by Name` does all that have the same number. What is missing is listed.
5. **3D model.** The generator's, a STEP file, or a body you drew in the same design. Move and turn it until it sits on the pads. It is
   kept in your design; the STEP file is no longer needed.
6. **License and source.** Write down where the drawing is from. Left empty, the part shows "not stated".
7. `Place` hangs it on the pointer in the schematic.

**Change one of Fission 180's parts:** choose it, then `Edit a Copy`. The original stays as it is.

**Parts you have placed already** do not change by themselves. `Update Placed` brings the newer drawing to the schematic and the board. Then
look at the wires and traces, for they stay where they were. The message names every pin that has left its wire; for the board run the DRC.

**There is no Save button.** Every step is in your design at once, and `Ctrl+Z` takes it back.

**Give parts to somebody:** `More > Export as KiCad Library` writes KiCad files, with the 3D models as STEP.

Not possible yet: a part with several symbols, such as a chip with four amplifiers drawn one by one. You can bring one in
from a KiCad library, but not make one here.

**May I sell what I make with them?** Yes. The parts that come with Fission 180 are free to use in your own designs, also in things
you sell, and you need not name Fission 180. The exact words: [parts-license.md](parts-license.md). Parts you bring in from other
libraries keep the terms their authors gave them.

## Files of KiCad and EAGLE

**Open one.** `File > Open`, or drag the file (or the project's folder) onto the window. You get a new design with the schematic
in front, or the board when you chose the board's file. The other files of the project come along by themselves.

| Program | Files | Good to know |
|---|---|---|
| KiCad 6 to 10 | `.kicad_pro`, `.kicad_sch`, `.kicad_pcb` | sheets, rules, net classes and the project's own libraries come along |
| KiCad 5 and older | `.pro`, `.sch`, `.kicad_pcb`, libraries `.lib` | schematic and board. A board of KiCad 4 or older is not read: save it once in a newer KiCad. Exporting writes new files in today's format, the old ones stay |
| EAGLE 6 and newer, Fusion | `.sch`, `.brd` | both files of the same name in one folder belong together |

**Put one into the design you have open.** `File > Import Electronics`. The circuit board then stands next to the case
you draw for it. It is one step of Undo.

**A library** (`.kicad_sym`, `.kicad_mod`, EAGLE's `.lbr`): the same command opens the Library tab and shows what is in the file. Mark
what you want, and say which license it has and where it is from. `Place Component` offers the parts at once. A part of the same
name stays as it is unless you tick `Replace`.

**A part from a website**, or a library that all your designs use: see [Bring in a part](#bring-in-a-part).

**Go back to KiCad.** `File > Export KiCad Project`, then choose a folder. When files are there already, you see which ones would be
replaced, and nothing is written before you say so. Export into the folder the project came from and the files that did not
change are left alone. The files are for KiCad 9, or for KiCad 10 when the design uses something only KiCad 10 has.

**Nothing gets lost in silence.** After opening, importing or exporting, a card in the corner lists in plain words what is worth
knowing: what Fission 180 does not understand and keeps for KiCad, what cannot be written, which files were missing. The whole
list is in the Report view.

A big project takes a few seconds. A small window shows how far it is, and `Cancel` stops it.

## Let the AI do it

Ask the assistant in plain words: *"Make me a board with an NE555 that blinks an LED once a second, for a 9 V battery, 30 x 40 mm."*
It draws the schematic, places and routes the board, checks both, and shows you pictures. Every step it takes is one step of
Undo, and everything it made can be changed by hand. It can do what the ribbon and the menus do, down to cutting a trace or swapping
two pins. Some things stay yours: say which parts you really have, approve a finding of ERC or DRC, take a part out of My Library, and
look at the result before you order.
