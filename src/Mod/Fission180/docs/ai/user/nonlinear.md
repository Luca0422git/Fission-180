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

Not for drops and impacts: this study is always slow and calm, nothing swings or bounces. Those have their own:
[Drops and impacts](#drops-and-impacts).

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
  A body that yields never shows more than its own curve allows at that strain: the overshoot at the corners of the mesh is
  taken off.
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
- **A shaft that turns in a hole** (a Sliding contact on a round face): Fission 180 makes the elements there a fifth of the radius and that contact
  softer, so the shaft moves about 1 % more under its load. Once it has turned by more than about 5 degrees a small part of the stress at the hole is
  not real, 5 to 10 MPa in steel: the result says how much. With larger elements of your own there would be far more, so there is no result then,
  nor where the shaft sits in the hole over more than about 5 times its radius: that would take too many elements. Fission 180 says both before it solves.
  A shaft that sits as deep in the hole as it is thick takes about half an hour once it turns, a deeper one hours: the pre-check says roughly how long.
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
8. **Solve**. Parts that are pressed together take minutes. A snap fit takes long: the first one Fission 180 was tried on, 20 mm long,
   needed half an hour, a larger one an hour, and it can be more. The study says so beforehand.
   **Cancel** keeps the moments that are solved by then; press it a second time to drop them too.

The parts find each other by themselves: nothing has to be set for contacts. In the Contact Manager you can give one pair a friction of its own, glue two
parts that already touch (Bonded), or let two parts pass through each other (No Contact).

**What to read:**

- **The largest force it takes**: the force of the Prescribed Translation, at its largest. That is how hard you must push. When it is pulled out
  again, the largest force of step 2 is how well it holds.
- **Small forces are rough.** A force under about a fifth of the largest one can be far off at a single moment (a third is common, three quarters was seen): look at how
  it goes over several.
- **"The force jumps and comes back"**: the solver settled on something wrong at that moment. Do not use it or the moments right
  beside it. In the hook where this was seen the later ones were right again.
- **Strain: Equivalent Plastic** after the snap: 0 means it can be used again and again. A few percent: it stays bent. Near the material's strain at
  break: it cracks. Fission 180 does not know cracks, so you judge this.
- **Contact Pressure**: where the parts press on each other, and how hard, on both parts.

**When it stops early**, look at the last step. Often the hook is caught on an edge: give both parts a slope or a small radius where they meet, or a
finer mesh (Local Mesh Control) on the hook and on the edge it slides over.

**Sharp edges that slide under pressure** can catch on the other part for a moment, and the force jumps. A small rounding on such edges helps against that. Such a
jump is named when it is large (8 % of the largest force).

**A round shaft pressed into a hole too small for it** (a press fit): Fission 180 refuses to push it in, because the push came out wrong at some
moments in its own checks. It says by how many millimetres the shaft is too thick, also when that is only 0.001 mm in an imported part. Draw the
shaft where it ends up, move it by 0 mm and set Friction to 0 instead: the study then shows the Contact Pressure and the stress of both parts. The push to move it is
about the friction coefficient x that pressure x the area where the two touch. With the usual mesh the pressure came out 8 % too low in a ring
10 mm thick, with elements of a fifth of its wall (Settings > Average Element Size) 4 %. A cone in a cone, or a face that only looks round (some imported
parts), is not recognised: there you get a push, and the same doubt holds. A shaft that fits or has room, flat parts and snap hooks are not meant.

Good to know: move a part by a distance, not by a force. Past its tightest point a snap fit lets go, and a force would throw the part. Two
rigid bodies pass through each other. Nothing swings in this study: a drop or a blow is not for it, but for the next one.

## Drops and impacts

SIMULATION > New Simulation Study > **Event Simulation** follows a very short moment in which speed and weight matter: a phone that lands
on concrete, a hammer on a bracket, a ball against a guard. It shows how hard the hit is, where the part is stressed, whether it stays bent and how it
bounces away.

**Does it need this study?** Often Static Stress is enough, in seconds:

- The part is **stopped softly**, by foam or a rubber foot, over a way you know. Work out how hard it is braked: *g × height of the fall / stopping way*. A fall of 500 mm into
  25 mm of foam is 20 times gravity. Put that on with **Linear Global Load** in a Static Stress study.
- That holds while the braking comes on slowly for the part: over three or more swings of its lowest frequency (Modal Frequencies tells you that). A load that is there
  at once counts double.
- On a **hard floor** it does not hold: nobody knows the stopping way beforehand. Take Event Simulation.

### A drop, step by step

1. Turn the part the way it should land. A corner or an edge is stressed far more than a flat face, so try both.
2. New Simulation Study > **Event Simulation** > Create Study. Choose the materials.
3. LOADS > **Drop Test**: type the height. Fission 180 makes a stiff floor just under the part and gives the part the speed it has after the fall
   (4.4 m/s after 1 m). Only the hit is followed: the fall itself would take far longer to solve and shows nothing.
4. **Settings**: a coarse mesh first. **Total Event Duration** is how long the hit is followed, 0.001 s at first.
5. **Solve**. This can take many minutes.

For something else than a fall: LOADS > **Initial Linear Velocity** on the body that flies in, **Fixed** on what it hits. Place them almost touching.

### Keep it short

Fission 180 works out a great many tiny moments one after the other. To keep that short:

- **A coarse mesh.** Half the element size is about eight times the work or more. First coarse to see what happens, then finer only where it matters (Local Mesh Control).
- **A short event.** Twice the duration is about twice the work. Start with 0.001 s. If the result says that something is still pushed on when the event ends, double it; if the
  parts let go long before the end, make it shorter. Small, stiff parts let go soonest; a part that bends or is soft can touch for several milliseconds (an estimate, not measured here).
- **The hit itself is looked at more closely.** A thin sheet that lands flat is off the floor again in less than a thousandth of a
  millisecond. So Fission 180 works out beforehand when the first hit comes and writes many moments there; a few of them are added to
  the ones you asked for on the time slider. Where it cannot tell (the part turns on the way), it says before the solve which
  Total Event Duration would do.
- **Rubber takes longest.** It hardly gives in volume, which asks for very many small steps: a soft cube of 20 mm took 17 minutes for 0.001 s, and 0.01 s would take hours.
  It is also rough: a tenth of the energy got lost in that drop. Take the force as a guide only.
- **Leave out what does not matter**: SIMPLIFY takes away engraved text and small rounds; what is much stiffer than the rest can be a **Rigid Body**.

### What to read

- **"Nothing was hit"** (in amber): the parts never touched in the time that was followed, so there is no answer yet. The floor is not under the
  part, the speed points away, or the event ends before the part lands. Leave Floor on "A new plate under the parts" in Drop Test. Most of these are refused before the
  solve already.
- **The highest force, and when.** Step Curve shows the force over the whole hit. When something hard lands flat, the very first peak reads
  up to a third too high: go by the force that follows it.
- **Strain: Equivalent Plastic** at the last moment: the dent that stays.
- **Stress: Von Mises** at the moment of the highest force: past the strength of the material it breaks.
- **The energies**: movement turns into bending and back. When the result says that energy came from nowhere or got lost, do not trust it: use a finer mesh.
- **Parts that rub**: the solver counts only a part of the heat of friction, so energy can look lost that is not. The result says when this is so.
  To see what the arithmetic itself loses, solve once with friction 0.
- Go by the force, not by the **Acceleration** of one point: that jumps about in a hit.

### Good to know

- **It is no promise that a part survives.** Nothing tears or cracks in the study. Many plastics are more brittle when they are hit fast, and printed parts
  break between their layers. What comes near its strength here may break in real life: drop a real one too.
- **Strong friction comes out a little too weak** when parts slide in a hit. Blocks that slide until they stop, against the formula:

  | friction | the way until they stop | the force of friction |
  |---|---|---|
  | up to 0.3 | at most 1.3 % too long | at most 1.3 % too low |
  | 0.6 | up to about 3 % too long | up to about 4 % too low |
  | 1 (rubber) | 4 to 8 % too long | 4 to 10 % too low |

  From 0.5 on the result says so, above 0.6 the check before the solve too.
- **Not for parts that are squashed flat at high speed.** A copper bar shot at a wall with 227 m/s, a well-known test, came through only the first
  12 of 80 µs with the usual mesh. There a piece of the mesh was crushed too far; the study leaves out what comes after and says so.
- Two rigid bodies pass through each other. The air is not worked out.
- When you change the Total Event Duration of a drop, use Drop Test again: the gap to the floor goes by it.

What it was checked against: [parity/simulation.md](parity/simulation.md), "Nonlinear studies". What Fission 180's studies leave
out: [known-issues.md](known-issues.md).
