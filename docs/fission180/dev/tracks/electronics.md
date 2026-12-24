# Electronics: what works, what does not, what is next

For Luca, 24 December 2026. Branch `next/electronics` (it holds 0.1.0-beta.6.0; `develop` and `Release` were not touched, no build was made). For the
release after 6.0. How to use it: [`docs/fission180/electronics.md`](../../electronics.md).

## Five minutes to see it

1. Workspace button (left end of the ribbon) > **ELECTRONICS** > **New Electronics Design**.
2. `A`, type `led`, place it. The same with a resistor and a `header 1x02`. `R` joins their pins, `N` names a wire (`+5V`, `GND`).
3. **SIMULATE > Simulate** says in a sentence whether the LED lights and whether anything gets too much.
4. `Ctrl+2`: the board. **PLACE > Board Shape**, type `30 x 20`; **Move** the parts in; **QUICK ROUTE > Autorouter**.
5. **SWITCH > Push to 3D PCB**, then **CREATE > Create Enclosure from Board**. Move the connector in 2D: its opening goes with it.
6. **MANUFACTURING > Export Gerber...**: what the window shows is read back from the finished files.

## Pictures

Made by the program itself while I walked through it (`elec_long_walk`).

| | |
|---|---|
| ![Simulate: a sentence says that the light blinks, below it the signal over three seconds](pictures/electronics-simulate.jpg) | ![The board: twelve parts, traces laid by the autorouter, a ground pour, the rule check found nothing](pictures/electronics-board.jpg) |
| **Simulate** says in words what happens | **The board**, routed by the autorouter |
| ![The enclosure: a box with a lid](pictures/electronics-enclosure.jpg) | ![The board as a photo: green, with its parts and traces](pictures/electronics-render.jpg) |
| **The enclosure** made from the board | **Render** makes a photo-like picture of it |

## What works

| | What you can do |
|---|---|
| **Schematic** | Parts, wires, names, supplies, buses, several sheets and sheets in sheets, variants, a rule check that says what is wrong in words. |
| **Simulation** | Our own: at rest, over time, frequencies. A verdict in words ("D1 blinks: 1.4 times a second"), what gets too much current, voltage or heat. |
| **Board** | Outline by hand or from a sketch, 2 and 4 layers, live rule check, routing by hand (goes round or pushes aside), pairs, several traces at once, pours, net classes, an autorouter. |
| **3D** | The board with its parts is a component of the design and follows both ways. An enclosure whose openings follow the parts. |
| **Files for the maker** | Gerber, drill, parts list, placing list, a drawing. Before saving it says what would make a dead board: an LED turned round, a part missing, a supply that nothing feeds. |
| **Libraries** | Built-in parts (all ours, free to use), your own parts with a 3D model, and **My Library** for electronic and mechanical parts together: files from part websites, KiCad and EAGLE libraries, STEP files. |
| **Other programs** | KiCad 5 to 10 read, KiCad 9 and 10 written; EAGLE read. What we do not understand is kept and told, never dropped. |
| **AI** | Every step has a tool for Claude and other AI apps. |

All of it can be undone and survives save and reopen.

## How it was checked

- **Against KiCad 10**, 29 designs of other people, nine comparisons ([electronics-vs-kicad](electronics-vs-kicad.md)): nets (4,810), drill
  holes (12,425), positions (3,970) and parts list lines (1,243) are all the same. Of the rule checks' findings 2,612 and 4,486 are the
  same, 29 and 133 differ; each kind has its written cause, and none known is a fault of ours. KiCad ran as a separate program; nothing of it is in Fission 180.
- **The simulator** beside ngspice on 14 circuits; the parts' pins and limits beside 48 data sheets ([electronics-parts](electronics-parts.md)).
- **Two reviews by helpers who had not written the code**: "nobody loses work" and "is the made board right?". They found about 45
  faults, some of them crashes; all but the ones below are repaired and have a test.
- **One walk from an empty design to the reopened file**, by mouse and keys in the real window (`elec_long_walk`).
- **All of the program's own tests**, on the code as it is now: 8,208 unit tests, all 296 files that start FreeCAD, and 362 tests in the real
  window (of about 1,350: all of Electronics, and copying, undo, timeline, saving, drawings, simulation, milling, animation, rendering, the looks).
  The rest of the window tests run when it is joined to `develop`.

## What does not work

**You will notice**

- **The simulator does not run programs.** Microcontrollers, memories, sensors, crystals, relays and shift registers are left out; the panel
  says which. You can give a part a SPICE model from its maker.
- **The autorouter is simple.** It is right for boards like the examples. On two dense boards of other people it joined 119 of 122 and 180 of
  181; what stays open is listed, with a click to go there.
- **Pairs such as USB** keep their width and gap and change the layer together; their length is shown, not evened out by itself.
- **Files with traces on them:** renders and USDZ only. STEP, STL, 3MF, OBJ and FBX show the board and the parts without copper.
- **Grey, with the reason and what to use instead in the tooltip:** Export ODB++, Meander, QuickRoute Guided and Smooth, Design Preferences,
  Reference a Schematic / a PCB, Insert Electronic Design, Run ULP, and in the library Finish and Add Part.
- **Large boards** (hundreds of parts): the full rule check can take minutes. It shows how far it is and can be stopped.

- **Library changes that reach no old part:** a part placed before you gave it only another 3D model in My Library does not
  notice it; place it again. A box copied without its board follows none (it says so).

**Told apart from KiCad on purpose**

- Texts have our own letter shapes. Bar codes on a board are kept, but not drawn.
- KiCad 4 boards are not read (save them once in a newer KiCad).

**Not tried, because it cannot be done here**

- Windows (only Linux here): folders and file names there, dropping files on the window.
- A real order. The files are the same as KiCad's, but nobody has made a board from them. The column names for PCBWay and Seeed are guesses.
- A real download from McMaster-Carr or a part website (no access to them); tried with files built the same way.
- Some data sheets could not be opened from here; [electronics-parts](electronics-parts.md) lists the parts whose limits come from memory.

## What only you can try

1. Drop a STEP file from McMaster-Carr and a zip from a part website (SnapMagic, Ultra Librarian) on the window.
2. Upload `...-gerbers.zip` on a board maker's page and look at its preview. No need to order.

## What I would do next

1. Make one real board, the blinker, and measure it.
2. Length matching for pairs and buses, then more than 4 layers in the window.
3. The left-out chips in the simulator (shift registers first), and a simple square wave "as if" for microcontrollers with one click.
4. A stronger autorouter.

## For the session that releases it

Join `next/electronics` to `develop` (it holds develop's 407fc7f0). It needs no full build of its own: all of it is
Python and data, no core patch. The words for the changelog: [electronics-changelog.md](electronics-changelog.md).

## Licenses

All code is our own (LGPL, like the rest). Nothing of KiCad, LibrePCB or Freerouting is copied or bundled. The built-in parts are drawn
by us from public measurements and free to use in your own boards. The list: [`third-party.md`](../../third-party.md).
