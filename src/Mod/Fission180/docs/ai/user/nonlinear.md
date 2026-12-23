<!-- A copy of docs/fission180/nonlinear.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Nonlinear studies: parts that bend far, yield or are made of rubber

SIMULATION > New Simulation Study > **Nonlinear Static Stress** puts the load on bit by bit and follows the part as it
changes. Use it when the ordinary Static Stress study is not enough.

## Which study do I need?

**Static Stress** is quick and right as long as two things are true: the part moves only a little, and it springs back when
you let go. Take **Nonlinear Static Stress** when:

- the part moves more than about a tenth of its length, or a thin plate held round its edge moves more than half its
  thickness;
- Static Stress shows a safety factor below 1 and you want to know what then happens: does it stay a little bent, or does
  it give way?
- the part is rubber, silicone or another material that stretches a lot;
- parts open, close or slide a long way against each other.

Parts that start apart and are **pushed together** (a snap fit, a clip, a pin in a hole) have a study of their own:
[Snap fits and pressing parts together](#snap-fits-and-pressing-parts-together).

It takes longer: seconds to minutes in place of seconds. So start with Static Stress, and go on only when it tells you to.

Not for drops and impacts: this study is always slow and calm, nothing swings or bounces.

## Make one

1. New Simulation Study > **Nonlinear Static Stress** > Create Study.
2. **Study Materials**: choose the material, as always. **Advanced Properties** says what it does past small movements. *From
   the material* is a good start: a metal or plastic with a yield strength bends for good past it, rubber stretches like
   rubber.
3. **Constraints and loads**: as in a Static Stress study. Hold every body, so that nothing can slide or spin away.
4. **Settings** (MANAGE): **Number of Steps** is how many pictures of the movement you get, 10 at first. **Load Curve** is how the load comes on:
   - *Comes on evenly*: from nothing to the whole load;
   - *Comes on, then off again*: the same, and then let go. This shows what stays bent;
   - *Table*: your own, in rows of time (0 to 1) and share of the load.
5. **Solve**.

A load can have a Load Curve of its own, in its dialog: one load can push first and another after it. So can a Prescribed
Displacement, which moves a face by so many millimetres.

## Read the results

Drag the bar in the view to see the part at every step. It is drawn at its true size: what you see is how it really bends.

- **Displacement**: how far it moves.
- **Stress: Von Mises**: past the yield point this hardly rises any more, so a safety factor close to 1 says little here.
- **Strain: Equivalent Plastic**: what stays. 0 is springy; 0.2 % is about where a metal "yields" in a data sheet; a few
  percent is a bend you see. Compare it with the strain at break in the material's data sheet: well below it, it bends
  and holds; near it, it cracks.
- **Step Curve** (INSPECT): click a point to see how a result grows over the steps.

The sentence under the legend says the main thing: "Nothing yields", how much permanent strain there is, or how far the study came.

### "It could be followed only up to 80 % of the way"

The solver found no balance past that load. Often that is the answer itself: at 80 % of the load the part gives way. Look at the last
step. Where the permanent strain runs right through the part, it fails there. When nothing yields, it may have snapped over
or lost its hold: move it with a Prescribed Displacement instead of a force and it can be followed past that point.

## An example: does the clip stay bent?

A spring steel clip is pushed open by 20 N.

1. Static Stress says: safety factor 0.8. So somewhere it is stressed past its yield strength.
2. Make a Nonlinear Static Stress study with the same constraint and the same 20 N. Load Curve: *Comes on, then off again*.
3. Solve, and drag the bar to the end, **Load off**. "With the load off, 0.4 mm of the movement stays" means: the clip still
   works, but it sits 0.4 mm wider after the first use. (The numbers of this example are made up.)

## Good to know

- **Yielding needs data.** The material library knows where a metal yields. How much stronger it gets after that is worked out from its
  tensile strength where the library has the strain at break, else it stretches at the same stress: the part then looks
  softer than it is, never stronger. For a real decision type the yield strength and the Tangent Modulus, or the stress-strain table, of your
  own material in Advanced Properties.
- **Nothing tears.** The study does not know cracks. It says how far the material is stretched; you judge whether it holds.
- **Fission 180 or Fusion?** The rubber number D1 is the other way round here: 2 divided by the bulk modulus, so a small number is a rubber
  that hardly changes its volume.
- **A face with a Moment, a Remote Force or a Pin on it is stiff**: it moves and turns, but it does not change its own shape.
- **Not in this study**: 3D-printed bodies, lattices, Rigid Body Connectors and Bolt Connectors. Fission 180 says so before it solves.
- **More steps, better numbers for what stays bent.** Where a part is stretched for good by a few percent, too few steps make
  what stays come out a little small: 1.5 % with 4 steps, 0.4 % with 80, on a bar stretched by 2.5 %.
- **A finer mesh** matters where a part yields: solve again with a smaller element size there and compare what stays.

## Snap fits and pressing parts together

SIMULATION > New Simulation Study > **Quasi-Static Event Simulation** follows parts that move and meet, slowly: does the hook
break when the lid clicks on? How hard must I push? Does the pin stay in?

1. Put the parts where they are **just before they touch** (Move, or a joint), each a body of its own.
2. New Simulation Study > **Quasi-Static Event Simulation** > Create Study. Choose the materials.
3. Is one part much stiffer than the other, such as a steel pin in a plastic hole? Make it a **rigid body** (SETUP > Rigid Bodies): it moves but does not
   bend, and the study is faster.
4. **Fixed** on the part that stays where it is, at a place away from the snap.
5. **Prescribed Translation** on the part that moves: how many millimetres in X, Y and Z. 0 keeps it from moving that way; an
   empty direction is free. Every body needs a constraint, or it could float away.
6. In the same dialog, the curve says when: step 1 ends at time 1, step 2 at time 2. *0 at 0, 1 at 1* pushes it in; add *0 at 2* and it is pulled out again.
7. **Settings**: Friction between the parts. Dry plastic on plastic is about 0.2 to 0.4, oiled steel 0.1. Number of Result Intervals is how many
   pictures you get of each step.
8. **Solve**. This takes minutes, more than any other study here.

The parts find each other by themselves: nothing has to be set for contacts. In the Contact Manager you can give one pair a friction of its own, glue two
parts that already touch (Bonded), or let two parts pass through each other (No Contact).

**What to read:**

- **The largest force it takes**: the force of the Prescribed Translation, at its largest. That is how hard you must push. When it is pulled out
  again, the largest force of step 2 is how well it holds. Pulling out is harder to solve than pushing in: the results can stop
  before it is out, and then they say so. A finer mesh where the parts meet can help.
- **Strain: Equivalent Plastic** after the snap: 0 means it can be used again and again. A few percent: it stays bent. Near the material's strain at
  break: it cracks. Fission 180 does not know cracks, so you judge this.
- **Contact Pressure**: where the parts rub.

**When it stops early**, look at the last step. Often the hook is caught on an edge: give both parts a slope or a small radius where they meet, or a
finer mesh (Local Mesh Control) on the hook and on the edge it slides over.

Good to know: move a part by a distance, not by a force. Past its tightest point a snap fit lets go, and a force would throw the part. Two
rigid bodies pass through each other. Nothing swings in this study: a drop or a blow is not for it.

What it was checked against: [parity/simulation.md](parity/simulation.md), "Nonlinear studies". What Fission 180's studies leave
out: [known-issues.md](known-issues.md).
