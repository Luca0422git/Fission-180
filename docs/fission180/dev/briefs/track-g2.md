# Track G, second version: the short spec

First version: `briefs/track-g.md`, `tracks/g.md`. The rules above all stay: **the program is never given to Python, and
opening a design runs nothing.** Four parts, in this order, each whole before the next.

## 1. A program that sees the design

```
lid = body("Lid")
w, d, h = lid.size()
part = box(w + 4, d + 4, 3).move(x=lid.center()[0], y=lid.center()[1], z=lid.high()[2])
part -= sketch("Outline").extrude(10)
make(part)
```

- `body("Lid")` is that body as a solid, where it stands: `.size()`, `.low()`, `.high()`, `.center()`, `.volume()` say its size and
  place, and it can be joined, cut, moved and measured as every other solid. The body itself is not changed or used up.
- `sketch("Outline")` is the area its lines enclose, as a flat shape where it was drawn (a hole in it stays a hole);
  `flat=True` lays it on z = 0 in the sketch's own x and y.
- Both are read **as they are just before this step in the timeline**. A body made after it, or used up by a Combine
  before it, is not there, and the message says which of the two.
- **When it runs again.** The step is linked to what it read, so a change there makes FreeCAD compute the step. It first
  compares what it sees now with what it saw at its last run (numbers taken from the corners, edges and faces). Only when
  that is another, or the text or a value is, does the program run. Opening computes nothing; a full rebuild finds the
  same numbers and runs nothing.
- **Names.** A body or sketch that is renamed is renamed in the program too, where its name stands there in quotes. One that is
  deleted turns the step red: which line, which name. Undo brings it back.
- Inside: the program's process asks for a shape by name through a file and gets that one shape back: it never has the
  design itself, and no file of the computer.

## 2. Words most small prints need

All sizes from the tables the ordinary commands use; names as people write them (`"M4"`, `"M6x0.75"`, `"1/4-20 UNC"`).

- `thread("M6", 12)`: a threaded rod; `thread("M6", 12, inside=True)`: what is cut away for a tapped hole. `room`: play for printing.
- `screw_hole("M4", 6, head="flat")`: the hole for a screw through 6 mm, its head sunk in at the top. Heads as in Hole.
- `nut_pocket("M4")`: the place of a hexagon nut, `room` wider all round.
- `gear(24, 2)`: the outline of a gear with 24 teeth of module 2, flat: `.extrude(8)`, or with `twist` a helical one.
- `snap(12, 6)`: a hook that snaps in, and with `inside=True` the place it snaps into.

Proof: the volume beside the same thing made with Thread, Hole, Fasteners, Gear and Snap Fit, and the tables' own numbers.

## 3. Help while typing

A list of the words that fit pops up under the keyboard's place (after a dot only what goes with a dot; the program's own
names, values and defs too; in the quotes of `body(` and `sketch(` the names in the design; in the quotes for edges the edge
words). Up, Down, Enter or Tab take one, Esc closes only the list, Ctrl+Space asks for it. The bracket's partner is marked, a
bracket without one is red. One line below the box says what the word at the keyboard does and which value is next.

## 4. Your own programs

- **Save as...** keeps the program under a name in a folder of Fission 180's settings; it is then in "Start from", with
  the examples. Import and Export: a plain text file (`.f180code`). Nothing in the folder runs by itself.
- **An OpenSCAD file** is translated into a program of ours, as text one can read and change: cube, cylinder, sphere,
  square, circle, polygon, translate, rotate, scale, mirror, union, difference, intersection, linear_extrude,
  rotate_extrude, module, function, for, if, variables. What it could not read stands in a list with its lines and as comments
  in the program. Round things become round, not `$fn` flats (said once), but `$fn` below 9 is meant as a polygon.
  Nothing of OpenSCAD's code is used; its public manual is.

## Left out

Hull and Minkowski sums (no exact way in the kernel). Sketches made by a program. Faces and edges by name from the design.
One program using another. A program that changes the body it looked at.
