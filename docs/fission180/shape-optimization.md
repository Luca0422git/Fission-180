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
5. **Solve**. You see the material go away on the part. Coarse takes a minute or a few, Medium and Fine a good deal longer.
   Cancel stops it at once.
6. The RESULTS tab shows the new shape inside the old one, and a table: the original, your target, the new part.
7. **Create Body** puts it into the design. The original is hidden, not changed; Undo takes it all back.

## Areas that must stay

Faces that are held or loaded stay by themselves. For everything else (the wall round a bolt hole, a face something sits on) use
**Preserve Region**:

- **Faces**: click them and type how deep the material under them stays.
- **Cylinder**, **Box**, **Sphere**: click a hole, an edge or a corner; the shape goes round it. Leave the fields empty and
  the size is taken from what you clicked.

The shape is built from small cubes, so an area thinner than a cube keeps one whole layer of them. The result says so.

## Green or red

- **Green**: the check says the new part reaches the safety factor you wanted (2 at first).
- **Amber, "This shape is poor"**: strong enough, but the same weight could do much more. The notes say how to do better, mostly
  more material or a finer Detail. Amber also stands for a result that is out of date.
- **"Right at the edge of what Fixed 1 holds ..."** in the notes: the study holds a bolt hole perfectly stiff, a real bolt gives a
  little. The calculated number just at that edge depends on the mesh, so it counts with at most a tenth more than the highest stress
  beside it, unless two meshes agree about it. With this note, the safety factor is a cautious estimate of the place right beside
  that edge. Check the bolt and what it presses on separately.
- **Amber, "Close to the limit ... could not be checked on a finer mesh"**: it passed once, narrowly, and nothing confirms it. Let a bit
  more material stay.
- **Amber, "The check is settled at safety factor 2.6 ..., but a small inside corner elsewhere is still measured too coarsely"**: the
  check looks at the part through a net of small elements. Beside a tiny face the net can be too coarse to see how hard that corner
  works, even after a last, finer look there. It may be strong enough, but nobody has seen it. A finer **Detail**, or a bit more material, mostly helps.
- **Amber, "nobody can judge the stress in one inside corner"**: a hair-thin face lies beside a very big one there. Solve again with
  another Detail or a slightly different weight.
- **Amber, "Close to the limit ... it still got worse with every finer mesh"**: some spot works harder the closer one looks, and what
  is left to your limit is less than what the last look took away. Let a bit more material stay.
- **"The highest stress is in a crease between two flat faces of the new skin"**: your part is rounder there than its flat faces, so the
  mean around that place counts, not one point. That is cautious: the real stress is up to a quarter lower.
- **Amber, "the safety factor is somewhere between ... and ..."**: the number comes from a spot nobody can judge exactly, for example a
  very sharp crease. Put a fillet there, or let a bit more material stay.
- **Amber, "this computer hasn't enough free memory for a finer look"**: a second look needs more memory than your computer has free now;
  the card says how much. Close other programs and solve again, or let a bit more material stay.
- **Where small faces of very different size meet** the check is stricter than it has to be: a good part can come out amber there.
- **Just enough** is checked two to four times, each time with a finer mesh, and the lowest number counts. So a part that seems to
  pass may still turn out red.
- **Too strong after too weak**: once both are known, the card offers the weight between them.
- **Red**: it does not. The card then offers a heavier part, for example "Try again with 45 % of the weight": one click.
- **Red, "the safety factor is between 0.9 and 1.7, wanted 2"**: the careful number and the plain one both miss it. The truth lies between.
- **Lightest: "This is the best of 5 tries"**: no try passed the check, and you get the strongest one. The card then says what most
  likely works: the stiffest part at a certain weight, or a higher safety factor in Shape Criteria. Each try has other small faces, so
  its number can jump, and a heavier try is not always the stronger one.
- **It moves too far**: only when you typed a length at **May move** in Shape Criteria. The part is strong enough, but bends more
  than that.
- If the part you started from is already too weak, taking material away cannot help. It says that too.
- **Do not rely on it yet**: the check and the estimate the shape was worked out by are far apart. Something is wrong with the
  body, often a rib that is nearly cut through. Try a finer Detail.
- **Too little for cubes of ... mm**: the shape is built from small cubes, and the thinnest rib needs two of them side by side.
  So little material cannot reach the loads. Let more stay, or choose a finer Detail.
- **The highest stress is at a sharp inside corner**: a corner without a rounding tears first, and no program can say exactly how hard
  it works. Put a **fillet** on it in the original and solve again: the part gets stronger and the number can be trusted. With less than
  1.5 times the safety factor you asked for, the card stays amber because of it, also when the highest stress is somewhere else. A green
  card can still miss such a corner when its own number is far from the limit on a coarse mesh: round every inside corner that carries load.
- **The new body has not been checked**: the check could not be done, and the card says why. One reason can be a mesher that
  got stuck: it is stopped after ten minutes, tried once more another way, and then given up. There is no strength number then, so
  do not use the part. Try another Detail or a slightly different weight.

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
