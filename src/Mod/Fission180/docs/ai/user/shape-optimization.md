<!-- A copy of docs/fission180/shape-optimization.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Shape Optimization: take away what a part does not need

**Not available yet**: the study is still greyed out in Fission 180 while the parts it makes are checked for strength.

You say where a part is held, what pushes on it and how light it should get. Fission 180 works out where material is really
needed, takes the rest away and gives you a smooth, closed body to print or go on with. Every new part is then checked with an
ordinary Static Stress study, and you see the numbers beside those of the part you started from.

## Make one

1. Draw the part **too big and too simple**: a plain block that fills all the room there is. The program can only take
   material away, never add any. Give it a physical material (MODIFY > Physical Material).
2. Workspace > **Simulation**, **New Simulation Study**, **Shape Optimization**.
3. **Structural Constraints**: click the faces that are held. **Structural Loads**: click the faces that are pushed or
   pulled, and type how hard. The same dialogs as in a Static Stress study.
4. **Shape Criteria**: how much of the weight may stay (30 % at first). Choose **Detail: Coarse** for a first look.
5. **Solve**. You see the material go away on the part, then the new part is checked. Coarse takes some minutes, Medium and Fine a
   good deal longer. Cancel stops it.
6. The RESULTS tab shows the new shape inside the old one, and a table: the original, your target, the new part.
7. **Create Body** puts it into the design. The original is hidden, not changed; Undo takes it all back.

## Areas that must stay

Faces that are held or loaded stay by themselves. For everything else (the wall round a bolt hole, a face something sits on) use
**Preserve Region**:

- **Faces**: click them and type how deep the material under them stays.
- **Cylinder**, **Box**, **Sphere**: click a hole, an edge or a corner; the shape goes round it. Leave the fields empty and
  the size is taken from what you clicked.

The shape is built from small cubes, so an area thinner than a cube keeps one whole layer of them. The result says so.

## Green, amber or red

Every new part is checked by itself. The colour says what you may do with it:

- **Green**: the new part reaches the safety factor you wanted (2 at first). Use it.
- **Amber**: it may well hold, but something is not certain, or the shape is not a good one. The card says what. Also
  amber: a result that is out of date.
- **Red**: too weak, moves too far, or not checked at all. Do not use it.

For amber and red nearly always the same helps: **let a bit more material stay** and solve again. The card often offers it with one
click, for example "Try again with 45 % of the weight".

A part that only just passes is checked again, up to three more times, each time with a finer net of small elements. The lowest number
counts. So a part that seems to pass at first may still turn out red, and the check can take longer than the shape itself.

### What the amber sentences mean

Amber is common, above all when the part comes out just as strong as you asked. Mostly it is **one steep corner**: a place where the new
skin runs into a flat face, a hole you keep, or a body it has to go round. In a real part such a corner is a little round; in the
calculation it is sharp, and there the stress has no exact number. So the card says "Close to the limit" or gives two numbers, a careful one and
a plain one, instead of a promise. What to do, the easiest first:

1. **Let 5 to 10 % more stay**, or ask for a little more safety, and solve again. The new shape has other corners.
2. **Look where it is**: the card or a note under it names the place. If it is a corner you drew, put a fillet there in the original. If the skin runs into a
   face or a hole that stays, a **Preserve Region** round it moves the corner away from where the part works hardest.
3. **Round it afterwards**: Create Body, a fillet on that corner, then an ordinary Static Stress study on the result.
4. Amber still? Then print one and load it more than it will ever be loaded. The part may well hold; the program just cannot promise it.

| The card says | What to do |
|---|---|
| "This shape is poor" | Strong enough, but the same weight could do much more. Let more stay, or choose a finer **Detail** |
| "Close to the limit ... could not be checked on a finer mesh" | It passed once, narrowly, and nothing confirms it. Let a bit more stay |
| "Close to the limit ... it still got worse with every finer mesh" | The closer one looks, the harder some spot works. Let a bit more stay |
| "The check is settled at safety factor 2.6 ..., but a small inside corner elsewhere is still measured too coarsely" | It is probably strong enough, but one tiny corner could not be seen well. Let a bit more stay, or another Detail |
| "somewhere between 1.80 and 2.53" | The most common one. 1.80 is the careful number, 2.53 the plain one, and the truth lies between. The number comes from a sharp corner: see above |
| "at a sharp inside corner of the part itself" | You drew a corner without a rounding. Put a **fillet** on it in the original and solve again: the part gets stronger, and the number can be trusted |
| "where the new skin runs into a round face" | The same, but the new shape made the corner, for example at a round boss that stays. Let a bit more stay, or put a **fillet** on that corner of the new body and check it again |
| "this computer hasn't enough free memory for a finer look" | Close other programs and solve again. The card says how much is needed |
| "a mesh with small enough elements would be bigger than this check makes" | The body is too big or too detailed for an exact look. Let a bit more stay, or choose a coarser **Detail** |
| "nobody can judge the stress in one inside corner" | A hair-thin face lies beside a very big one there. Solve again with another **Detail** or a slightly different weight |

Two things to know about them. Where small faces of very different size meet, the check is stricter than it has to be, so a good
part can come out amber. And a green card can still miss a sharp corner that you drew, when its own number is far from the limit: round
every inside corner that carries load.

### What the red sentences mean

- **"Too weak"** or **"Weaker than you asked for"**: let more stay. "Between 0.9 and 1.7, wanted 2" means that the careful number and the
  plain one both miss it.
- **"It moves too far"**: only when you typed a length at **May move** in Shape Criteria. Strong enough, but it bends more than that.
- **"The new body has not been checked"**: the card says why, and there is no strength number. One reason can be a mesher that got stuck: it
  is stopped after ten minutes, tried once more another way, and then given up. Try another Detail or a slightly different weight.
- **"Do not rely on it yet"**: the check and the estimate the shape was worked out by are far apart, often because a rib is nearly cut
  through. Try a finer Detail.
- If the part you started from is already too weak, taking material away cannot help. It says that too.

### Other notes on the card

- **"Right at the edge of what Fixed 1 holds ..."**: the study holds a bolt hole perfectly stiff, a real bolt gives a little. The number
  just at that edge depends on the mesh, so it counts with at most a tenth more than the highest stress beside it, unless two meshes
  agree about it. Check the bolt and what it presses on separately.
- **"The highest stress is in a crease between two flat faces of the new skin"**: your part is rounder there than its flat faces, so the
  mean around that place counts, not one point. That is cautious: the real stress is up to a quarter lower.
- **"This is the best of 5 tries"** (Lightest): no try passed the check, and you get the strongest one. The card says what most likely
  works: the stiffest part at a certain weight, or a higher safety factor in Shape Criteria. Each try has other small faces, so its
  number can jump, and a heavier try is not always the stronger one.
- **Too strong after too weak**: once both are known, the card offers the weight between them.
- **"Too little for cubes of ... mm"**: the shape is built from small cubes, and the thinnest rib needs two of them side by side. So little
  material cannot reach the loads. Let more stay, or choose a finer Detail.

A body you create from a result that is not green is called "(too weak)", "(moves too far)", "(poor shape)", "(not as asked)" or "(not checked)" in the browser, so
nobody mistakes it for a finished part later.

The colours on the shape show how hard each place works. They are an estimate; the numbers in the table are from the check.

## Symmetry

**Symmetry** makes both sides of a middle plane the same, for one, two or three planes. Use it when the part may be mounted either
way round, or simply because it looks better.

## How it will be made

**Made** in Shape Criteria:

| Choice | What it does |
|---|---|
| Any way | The best shape. A 3D printer needs supports for it |
| 3D printed without supports | No underside is flatter than your printer can do. Say which side is up |
| Milled | The cutter reaches every place from the sides you tick |
| Cut through | The same shape all the way through: laser, water jet, 2D milling |

These rules cost some stiffness. The part gets a little heavier or bends a little more than with "Any way".

## Print it

**Create Body** makes a solid, with the original's own flat faces and round holes: good for fillets, drawings and STEP. For a printer,
**Create Mesh Body** (in the same menu) keeps the finest smooth surface. Export as 3MF or STL as always.

## What it does not do

- One body, one material. No threads, bolts, glue or moving parts.
- No Remote constraint, no heat loads, no point masses in this study: they are greyed or refused, with the reason.
- Solve Configurations does not take this study: switch to one configuration at a time and solve.
- With nothing but its own weight on it, a part loses whatever carries only itself, whole ends too. Keep what must stay with
  Preserve Region, or add the load it is there for.
- With nothing but its own weight on it, a part whose ribs are only two cubes thick can come out much softer than a simple V of two
  ribs. The study often says so ("This shape is poor"). Smaller cubes help; a thicker minimum rib does not.
- A load on a bare edge, without an area to keep there and with ribs of two cubes, may be called poor although it is decent. Put a
  Preserve Region where the load is, or use smaller cubes.
- It only knows the loads you typed. A part that is dropped, or pushed from another side, may break: add a load case for it.
- Check important parts yourself, and with a real test. The numbers are a guide, not a promise.

## With Claude connected

"Make this bracket as light as you can with a safety factor of 3, keep a ring round the four holes, print it standing up."
