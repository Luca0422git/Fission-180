<!-- A copy of docs/fission180/cheat-sheet.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Fission 180 cheat sheet: Fusion habits, Fission 180 answers

One page for someone who knows Fusion. Everything here is what Fission 180 does today (the parity
documents in `parity/` say where it still differs). Keys only work while the Fission 180
interface is on (it is on from the start in a Fission 180 build; in FreeCAD with the quick update,
pick **Fission180** in the workbench list first).

## Keys

| Fusion key | Fission 180 | Notes |
|---|---|---|
| `S` | Command search | Type a few letters, Enter runs the best match. It lists the commands of the workspace you are in; a greyed one says why it cannot run now |
| `Q` | Press Pull | Faces push/pull, edges fillet, a fillet face changes its radius |
| `E` | Extrude | In a sketch: finishes the sketch and extrudes the picked profile |
| `F` | Fillet | "+" adds a set with its own size; Type: Rule / Full Round; Radius Type: Chord Length / Variable |
| `H` | Hole | |
| `M` | Move / Copy | |
| `I` | Measure | |
| `Del` | Delete | Timeline step, body or sketch curve, with what depends on it |
| `F6` | Fit | Also a double-click of the middle mouse button |
| `Ctrl+Alt+V` | Show / hide the ViewCube | |
| `Ctrl+Z`, `Ctrl+Y` | Undo, Redo | One step per Fusion step where possible |
| `Ctrl+S`, `Ctrl+N`, `Ctrl+O` | Save, New design, Open | |
| `Ctrl+Tab`, `Ctrl+Shift+Tab` | Next / previous tab | In the order of the tabs |
| `Ctrl+]`, `Ctrl+[` | Next / previous workspace | |
| `Ctrl++`, `Ctrl+-` | Zoom in / out | |
| `V` | Show / hide what is selected | A face hides its body; press again and it is back |
| `Shift+J` | As-built Joint | |
| `Esc` | Stop the tool; a second Esc clears the selection | Never leaves a sketch |

Sketch keys (the SKETCH tab is open):

| Fusion key | Fission 180 | Notes |
|---|---|---|
| `L` | Line | Type the length, `Tab`, the angle, `Enter`. Click the first point to close; double-click the end to end the chain; `Esc` leaves the tool |
| `R` | 2-point rectangle | |
| `C` | Centre-diameter circle | Type the diameter |
| `D` | Sketch Dimension | Click a curve (or two), place, type, `Enter`; double-click a dimension to change it |
| `T` | Trim | Click the piece (it lights up red), or press and drag across several pieces |
| `O` | Offset | |
| `X` | Construction on / off | With nothing selected: new curves become construction |
| `P` | Project | |
| `M`, `Del`, `Ctrl+C/X/V` | Move/copy, delete, copy/cut/paste sketch curves | |
| hold `Ctrl` while placing a point | No snapping, no automatic constraints | |
| `Enter` | Completes the tool (with a value typed: draws the shape) | |

## Mouse (Fusion's default layout)

| Action | Fission 180 |
|---|---|
| Middle drag | Pan |
| `Shift` + middle drag | Orbit (constrained: turns and tilts, never rolls; Free Orbit in the navigation bar); a green dot shows the point it turns about |
| Wheel | Zoom at the pointer |
| Double middle click | Fit |
| `Ctrl` + `Shift` + middle drag | Zoom by dragging |
| `Shift` + middle click on the model | Set the orbit centre there (green dot) |
| Right-click | Marking menu: 8 commands around the pointer plus a list; while a command runs, **OK** at 3 o'clock and **Cancel** at 9 o'clock |
| ViewCube | Click a face, edge or corner; drag to orbit; right-click: Go Home, Orthographic / Perspective, Set Home |
| Click inside a closed sketch area | Picks the profile (`Shift` / `Ctrl` add); `E` or `Q` use it |

## Where things are

- **DESIGN** workspace, SOLID tab: CREATE, MODIFY, ASSEMBLE, CONSTRUCT, INSPECT, INSERT, SELECT
  groups in Fusion's order. Greyed entries say "Not available in Fission 180 yet".
- **FORM** tab appears after SOLID > CREATE > **Create Form** (clay: push and pull faces, then **Finish Form**
  makes a solid of it). First steps: [sculpting.md](sculpting.md).
- **SKETCH** tab appears while a sketch is open; **Finish Sketch** is in the ribbon, the palette
  and the right-click menu.
- **Browser** (left): bodies, sketches, construction, with eye toggles; right-click a body or
  component > **Opacity Control** to make it see-through; the row of the body under the mouse
  in the 3D view lights up. **Timeline** (bottom):
  every step; drag the marker, double-click a step to edit it, right-click for Delete /
  Suppress. **Navigation bar** (bottom centre): orbit mode, look at, pan, zoom, fit, display.
- **Data Panel** (`Ctrl` + `Alt` + `P`): your project folder's designs with pictures and
  versions; search, sort, click a design for its versions, what uses it and **Delete**; **drag
  a design into the 3D view of an open design to insert a copy of it**. On **Home**, a design's
  **...** button (or a right-click) has Delete too. Deleted designs go to the
  `.fission180-trash` folder of the project, so they can be taken back.
- **Fission 180 menu** (top left): FreeCAD's own menus, Change Parameters, Diagnostics (the text
  to send when something misbehaves).

## Configurations: one design, several variants

| In Fusion | In Fission 180 |
|---|---|
| Configure (the design becomes a configured one) | SOLID > CONFIGURE > **Create Configured Design**: the Configuration Table opens at the bottom |
| Add an aspect to the table | **Configure** in the table, or right-click a step, body or component > **Configure**: user parameters, sizes of steps and sketches, a step on or off, eyes, materials, appearances, which configuration an inserted design shows, sheet metal and plastic rules, a joint's limits and where it stands, a hole's and a thread's size, the words of a sketch's text, part number and description |
| Activate a row | Click in front of it. The design **is** that row then: what you change in the design goes into it, and into no other |
| Theme tables | Right-click a column > **Create Theme Table**: columns that change together, chosen by one name. Materials, appearances and rules have one from the start |
| Many configurations at once | The table > **Add Series**: a column from 50 to 200 in steps of 25 or a list, every combination with a second column, names like `Arm {length} {material}`; the count, names and values show before anything is added |
| Can every configuration be built? | The table > **Check All**: each one is built aside while you go on working; the list says which step fails and why, and the volume, mass and size of the others |
| The table in Excel, LibreOffice or Google Sheets | The table > **Spreadsheet** > Export (XLSX, or CSV), change it, then > Import: what changes and what cannot be read is listed first. A size is a number in the unit of its heading; a new line is a new configuration |
| A damaged table | **Configuration Table** offers Repair: what can be kept and what is lost is listed before anything is changed |
| Insert a configuration | Insert Component and pick the row; later right-click the component > **Switch Configuration** |
| A drawing of a configuration | Its dialog, and double-click a view, have a **Configuration** list; TABLES has the configuration table |
| Export one | FILE > Export writes the active one; **Export Configurations** writes all you tick, a file each |
| Which size is strong enough? (not in Fusion) | SIMULATION > SOLVE > **Solve Configurations**: solves the study for every row you tick and compares them in one table: mass, safety factor, stress, movement (or frequency, load factor, temperature), which are good enough and the lightest of those. **Show** makes a row the active one with its coloured results; **Export CSV** for Excel |
| A picture of every size (not in Fusion) | Workspace RENDER > **Render**: **Configurations** All or Choose...; all at the same scale, or each filling its picture. One file for each row |
| Does it get too hot? | SIMULATION > a study of type **Electronics Cooling** > COOLING > **Cooling**: watts and the highest temperature on every chip, Circuit Board on the board, Fan on its hole. The air is found by itself. The results list every part against its limit; **Cooling Results** draws the air ([electronics-cooling.md](electronics-cooling.md)) |
| How far does a part with a lattice bend? (not in Fusion) | SIMULATION > a **Static Stress** study: pick the faces of the solid you made the lattice in. The skin is solid, the inside as soft and light as its cells. Grey in the results = the lattice: its own stress is **not** worked out |
| It bends a lot, stays bent, or is rubber | SIMULATION > New Simulation Study > **Nonlinear Static Stress**: follows the part step by step. Settings > Load Curve > Comes on, then off again shows what stays bent; Study Materials > Advanced Properties how it yields ([nonlinear.md](nonlinear.md)) |
| How hard must I push the snap fit or the pin in, and does it survive? | SIMULATION > New Simulation Study > **Quasi-Static Event Simulation**: parts just before they touch, Fixed on one, Prescribed Translation on the other ([how](nonlinear.md#snap-fits-and-pressing-parts-together)) |
| Does it survive a fall, how hard is the hit? | SIMULATION > New Simulation Study > **Event Simulation**, then LOADS > **Drop Test** and the height. Coarse mesh and a short event first: it can take many minutes ([how](nonlinear.md#drops-and-impacts)) |
| Lattices of several densities (not in Fusion) | Right-click the lattice in the timeline > **Configure**: Cell Size, Solidity, Wall Thickness, Skin Thickness and the rest are columns; **Export Configurations** writes an STL or 3MF for each row |

- A row that cannot be built (a round too big for that size) says which step fails and why. It is not exported,
  inserted or drawn; the other rows are not touched by it.
- Deleting a step, body or parameter takes its column along; **Undo** brings both back with every row's values.
- A step that is off only because the step under it is off comes back with it, unless its own cell says Suppressed.

## Files

- Designs are FreeCAD documents (`.FCStd`), saved wherever you like (the NAS, a folder); no
  cloud, no account.
- Fusion's `.f3d` files cannot be opened. Export from Fusion as **STEP** (keeps solids) or
  **3MF / STL** (meshes) and insert that. Fission 180 exports STEP, STL, 3MF, OBJ, DXF, SVG.
- A design saved by Fission 180 opens in FreeCAD 1.1 too (its features are FreeCAD features).

## Not the same as Fusion (yet)

- Turning and multi-axis CAM, flow simulation and Fusion's cloud do not exist here.
- Where a dialog differs from Fusion's, the gap is listed at the end of the matching
  `docs/fission180/parity/*.md`; tell Luca's assistant what Fusion does and it gets built.
