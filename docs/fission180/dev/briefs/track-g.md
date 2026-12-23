# Track G: modeling with code, the short spec

Outline: `docs/fission180/feature-outline.md` 7.27. Rules: `docs/fission180/dev/briefs/tracks.md`. Fission 180's own: Fusion has
scripts, but none that stays in the timeline as a step, so nothing here is copied and there is nothing to compare it with.

## What a person does

SOLID > CREATE > **Code**. A window opens with an editor, a list of ready examples and a preview in the design. They pick an
example or write a few lines, see the part, change a number in the list below the code, press OK.

```
width = param("width", 60, "mm")
holes = param("holes", 4)
plate = rectangle(width, 40, round=5).extrude(6)
hole = cylinder(5, 6).move(x=width / 2 - 8)
make(plate.fillet(1, "top") - hole.repeat_round(holes, axis="z"))
```

## What they get

One step "Code" in the timeline that makes a real solid: a new body, or joined to / cut from / intersected with bodies, as
the other CREATE commands offer. Fillet, Hole, Pattern, drawings, STEP and STL go on from it. Each `param` is a value of
the step: in its dialog, in Change Parameters, and it can be a formula of the design's own parameters.
The AI connector has the same as `code_part`, and the language's help as a topic of `get_help`.

## The language

Python's look, small, ours. Numbers, text, True/False, lists, tuples, dicts, `if`, `for`, `while`, `def`, comprehensions,
f-strings, arithmetic. Shapes: made by functions (`box`, `cylinder`, `polygon`, `text`...), changed by methods
(`.extrude`, `.move`, `.fillet`...), joined with `+`, cut with `-`, common part with `&`. `make(shape)` says what the part is.

- **Millimetres and degrees.** A bare number is a millimetre, in an inch design too, unless the program says `units("in")`:
  the text then means the same part in every design, also when a design's units are changed or the text is copied.
  A new program in an inch design starts with that line.
- **Edges and faces in words**: `"top"`, `"upright"`, `"round z=10"`, `"left, right"`, `"not bottom"`, and `near=(x, y, z)`. Words that
  fit nothing are an error with the line; never another edge.
- One table (`code_words.py`) holds every word with its arguments and one line of help. The interpreter calls by it, the
  dialog's help and the AI's help are printed from it.

## Inside

- **Never Python's exec, eval or import.** `ast` reads the text, our own interpreter walks it: a list of allowed kinds of
  nodes, names only from our table and the program, methods only from our table (nothing is looked up on Python objects),
  no names with `__`. Budgets: steps, size of lists, texts and numbers, depth, number of shapes, time.
- **It runs in a process of its own** (a command-line FreeCAD, as long calculations already do): one that hangs or crashes
  in OpenCASCADE is ended after a time limit, the window goes on, Esc and Cancel stop it. Where there is no such
  program (Quest, Android) it runs here, with the budgets looked at between two operations.
- The step (`PartDesign::FeaturePython`, `code_step.CodeFeature`) keeps the text, the values and the finished solid.
  Opening a design runs nothing. The program runs again only when its text or a value changed; when an earlier step changed,
  the stored solid is joined or cut again.
- Later steps find their edges again by the program's own machinery (`picks.py`), as after every step without element names; one
  that cannot be found is red and says so.
- Several bodies: the pieces of the other CREATE commands (`primitives.build_step`, `primitive_bodies`).

## Left out, first

Files, network, other people's libraries, Python itself. Reading the design's own shapes from code. Hull and Minkowski sums
(no exact way in the kernel). Threads. Sketches made by code.

## Proof

Volumes by hand formulas for every shape word; STEP and STL written and read back; random programs against the same part made
by the ordinary commands; attacks on the interpreter (escapes, memory, time, depth); a value changed under a fillet and a
hole; undo, redo, save and open, suppress, roll back, copy, a moved and turned component, inches; the AI tool in the
headless run.
