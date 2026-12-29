<!-- A copy of docs/fission180/partdown.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Designs that Claude makes as text (Partdown)

When you ask Claude for a part or a machine in the Claude app, it can write the design as text files (`.part` for a part, `.asm` for an
assembly, often with `.txt` behind it). Fission 180 makes a real design of them: a component for each part, sketches, a timeline you
can edit, parameters, joints with their limits, colours and materials. It is not a finished block like a STEP file: change a parameter
or open a step, and the design follows. Versions 2 and 3 of the format are read (the first line of each file says which one it is).

## Bringing one in

You need the design's text files, in a folder or a `.zip`, together with the STEP, SVG and DXF files that they use. Then do one of these:

- **Drop** the folder or the `.zip` on Fission 180's window.
- **File > Open**: a new design. **INSERT > Insert STEP**: into the design that is open.
- In the **Data Panel**: upload it, then double-click its card.
- If Claude is connected to Fission 180 ([AI connectors](../../README.md)), just say "open this design in Fission 180". Claude hands the
  files over itself.

If something in it cannot be converted, a window says so first, with the file, the line and why, and nothing is built before you agree. A
large design with many curved faces takes some minutes; **Cancel** leaves everything as it was, and one **Ctrl+Z** takes the
whole import out again.

## When something cannot be converted

Fission 180 does not guess in silence. Where the text leaves something open that hardly changes the shape (how strongly a curve goes on
from the one before it), it picks the plain answer and a note names the line. A part with a line it cannot convert stops before that line and is marked as unfinished; the other parts come in.

**Tip:** put the design's STEP file into the same folder or `.zip`. A part that cannot be built then has its finished shape from there,
named "(no timeline)".

Not converted: sculpted shapes and other meshes (STL), surfaces that are described by points only, cams, and some rare options. The
window names each one it finds.

## Changing it yourself

Change parameters, sketches and steps as in any other design. One thing to know: a round or chamfer stays on the edges it was put on, as in
Fusion. When you raise a parameter that says how many holes there are, the new holes come without the rounds of the others. Change the
number in Claude's text and use Update from Partdown, or add the new edges to the round.

## When Claude has changed the design

1. Right-click the design at the top of the browser (or the component that you inserted): **Update from Partdown...**
2. Choose the changed files.
3. Look at the list. It shows what will change, what you changed yourself and will stay, and what was changed in both places: there
   you choose **Mine** or **The file's**.
4. OK. One **Ctrl+Z** takes the update back.

Sketches and steps that you added stay. A part that has steps of your own in it gets the new numbers, but no added or removed lines;
the list says so.
