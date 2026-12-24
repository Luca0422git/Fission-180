<!-- A copy of docs/fission180/generative-design.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Generative Design: light parts between the places that matter

You say what the part must have, what it must stay clear of, what pushes on it and how you can make it. Fission 180 works
out several parts, checks each of them, and shows them side by side. You choose one and it becomes a body in your design.

## Before you start

In the DESIGN workspace, make a body for each place the part must have. A ring round each bolt hole is enough. Then
make a body for all that must stay free: another part, a cable, the room your screwdriver needs. Every one a body of its
own (Extrude > Operation > New Body).

## Make a study

Open the workspace menu (DESIGN, top left) > **Generative Design**.

1. **STUDY > New Study.**
2. **DESIGN SPACE > Keep**, and click the bodies the part must have. They turn green.
3. **Avoid**, and click the bodies it must stay clear of. They turn red.
4. **CONDITIONS > Structural Constraints**: click the bolt holes and choose Fixed. **Structural Loads**: click what is pushed
   or pulled and type how hard. Loads that do not come at the same time go into load cases of their own (**New Load Case**):
   the part has to stand each of them.
   Click the **inside** of a hole, not the round outside of the ring: material may grow over the outside, and what is covered cannot
   be held or pushed any more. Fission 180 refuses such a face and says which one it is.
5. **CRITERIA > Objective**: "A light part that is strong enough" with a safety factor of 2 is a good beginning
   (10 is the most: a Static Stress study shows nothing above 15). "The stiffest part" keeps the same safety factor. Without a
   target mass it fills 30 % of the space, and more where that is too weak. A target mass you type stays as you typed it: when it is
   too weak, the part says what mass may do.
6. **CRITERIA > Ways of Making**: tick what you have. Each way gives parts of its own.
7. **MATERIALS > Study Materials**: tick the ones you want to compare, or leave the bodies' own.
8. **DESIGN SPACE > Preview Space** shows in blue where material may be. Wrong size? **STUDY > Study Settings** has the room
   round the kept bodies.

**GENERATE > Pre-check** says what is missing.

## The ways of making

| Way | What it means for the shape |
|---|---|
| **Unrestricted** | Any shape. Often the lightest, and the hardest to make. |
| **3D print** | No overhang flatter than the angle you type (45° suits most printers), so what grows needs no supports. 20° to 70°. A body you keep may still need some; the part says so. Tick several build directions to compare them. A print much heavier than the unrestricted part says so: the extra often only holds up what would hang in the air, and another direction may save some of it. |
| **Milling** | The tool reaches every place from the sides you tick, and nothing is narrower than the tool. Inside corners are as round as the tool. |
| **Cutting** | The same outline all the way through, for a laser or a waterjet: walls of straight and round pieces that run into one another. Round a body to avoid the part keeps a little more room, so its inside corners there are round too. The sheet is as thick as what the kept bodies share along the cut, level with their faces. A kept body that stands out of the sheet cannot be cut in one go: Pre-check names it, and the part is not recommended. |

## Generate

**GENERATE > Generate** lists the parts to come, one for each way of making, objective and material. Click Generate. It takes
minutes, on your computer only; nothing is sent anywhere. The shape grows in the 3D view. You can go on working or close the window.
The cross beside a part cancels that one only.

At the end every part is checked with an **ordinary Static Stress study** of the finished body. The safety factor you read in
Explore is that study's answer, not the search's own guess. When the study says too weak, the ribs get thicker, or another shape
is searched. When the part holds, lighter ones are tried, as long as the numbers so far promise at least 5 % less weight. Six weights are
checked at most, and the lightest that holds stays.

- The part says how many weights were tried. It is the lightest **of those**: a finer Detail may find a lighter one. When it is still
  much stronger than you asked, it says why it got no lighter.
- One weight of a small part takes about three minutes when it holds with twice what you asked for. Under that the finer meshes add several
  minutes each, and a finer Detail takes longer. The window says before you start how long all of it may
  take.
- **The solids come first, the editable forms after them.** As soon as a part is in the list you can look at it in Explore and make a
  body of it. When every part is there, their editable forms are made one after the other. That takes a while: for one small part on a busy
  computer, a minute and a half to make the form and eight and a half to check it once. Close to the limit it is checked up to four times.
- **Cancel** while the forms are being made ends only the forms. Every part stays, and its text says when its form was not made or
  not checked. Before a part is in the list, Cancel throws it away.
- A part that passes with less than twice the safety factor you asked for is checked again, up to three more times, each time with a finer mesh. The lowest number counts, and you can
  read them all.
- **"Close to the limit"** means that the check has an answer, but not a settled one: "between 1.95 and 2.34" where you asked for 2, for
  example. The part may hold or not, so it is never recommended. A little more weight (a higher safety factor or target mass) helps, or
  another Detail.
- **"Not checked"** means that the check has no answer you can use: it was cancelled, or something was too small to measure. Such a part is
  never recommended either, but it is not a fail. What you can do depends on the reason in the part's text:

| The text says | Try |
|---|---|
| a small inside corner is measured too coarsely | a little more weight (a higher safety factor or target mass), or another Detail |
| nobody can judge the stress in an inside corner | another Detail: the shape comes out a little different |
| a mesh with small enough elements would be too big | a coarser Detail, or more weight |
| there was not enough free memory | close other programs and generate again |

  More reasons are explained in [Shape Optimization](shape-optimization.md), "What the amber sentences mean": both use the same check.
- When none passes, the part says so and is never recommended.
- A part that lost more than a quarter of a face that is held or loaded has no safety factor: the study would not have pressed on what
  you asked for.

## Explore

**EXPLORE > Explore** opens under the 3D view: pictures, a table, and a chart of weight against strength.

- The line at the top recommends one and says why. An unrestricted part has no printer or cutter to suit. When it still
  comes out heavier than a printed or milled one, the line says so: the search had less luck there, and the lighter part is the better one.
- An outcome has up to two bodies, a **solid** and an **editable form**, and each is checked by itself. Sometimes the study cannot settle
  a corner between two small flat faces of the solid, and the smooth form has no such corner. Then the list says both ("close to
  the limit", "form holds"), the line at the top says which of the two to take, and that button has a blue edge.
- **Only what meets the limits** hides the others. When none is left, the line says how many are hidden.
- Click a part to see it in the 3D view. Ctrl+click up to four to see them side by side.
- A part that did not reach what you asked stays in the list and says so. It is never recommended.
- "Strong enough, but cannot be milled like this" (or cut, or printed): it carries the load, but the way you ticked cannot make it.
  It is amber in the 3D view, and is not recommended either.
- **Makeable** is measured on the finished part. A milled part whose surface the cutter does not reach everywhere (more than
  1 %) says how much is left, and is not recommended. What only the bodies you keep are to blame for is named apart. Round holes in
  them are taken as drilled.
- **Every part is judged by today's limits.** Raise the safety factor from 2 to 4, and the parts made for 2 say "Below the limits" at
  once, without a new run; put it back, and they hold again. A part that comes near a limit it was not made for says "Close to the limit"
  until you generate again, because it was not checked finely enough for that limit. After you raise the safety factor that goes for
  every part with less than 1.5 times the new one: raise it from 2 to 2.5, and a part needs 3.75 to count without a new run.
- "Out of date" means that another part would come out today, so generate again. That is after a change of the space, the loads, the
  kept or avoided bodies or their material, and after a change of how it is made: print angle, build direction, cutter, sheet. It is
  never recommended. A part that is too weak as well says both. So is a part made for a target mass once you take the target away.
- A material without a known strength (concrete, or your own without a yield strength) gives no safety factor. Such a part is never
  recommended; Pre-check says it before. A material without a known stiffness, Poisson's ratio or density cannot be used at all, and
  Pre-check says that too.
- The **clearance** round an avoided body is exact for most bodies. Round one whose shape cannot be widened exactly (some smooth blends)
  the grid's cubes keep it, and it is measured on the finished part, and on its editable form: one that comes nearer says so and is not recommended.

## Into your design

- **Make a Body of It**: a solid. Its kept bodies are exactly the ones you drew, so your bolts fit. Add holes and fillets, make a
  drawing, export it. It is of the material the part was checked with. A body of a part that is too weak, out of date or not as you
  asked says so in its name, such as "Design from Outcome 1 (below its limits)".
- **Make an Editable Form of It** puts a form into the design that you push and pull (Edit Form). **Not every part can become one:** about
  half of the parts tried so far did, and parts with thin or crowded ribs mostly do not. The solid is always there. A second step in
  the timeline, "Cut to the Original", keeps the avoided bodies and the bolts' rooms free and the kept bodies exact, however you pull it. The form is a
  little off the body that was checked, so it gets a Static Stress study of its own; the outcome's text says what it found ("As an
  editable form: safety factor ..."). A form near the limit is checked on finer meshes as well, and one that is too weak says so in
  the outcome's text, in the message and in the body's name, even where the solid holds: take the solid then. After pulling it, run a
  study again. The button is grey, with the reason, where no form came out
  (thin or crowded places) or where the part is too weak.

Your own bodies are hidden, not changed. One Undo takes it all back.

After you changed the body, check it again: SIMULATION > New Study > Static Stress.

## Good to know

- Begin with **Detail: Draft** (Study Settings). It shows within a minute or two whether loads and space are right.
- More room gives lighter parts.
- Round holes of the bodies you keep stay open, with room at their ends for a bolt's head or a washer: the whole end face of a boss
  and a little beside it, or a ring twice as wide as the hole on a larger face. A milled part keeps the way in open too, up to the
  side the tool comes from. Any other part says so when new material stands in front of every end of a hole: draw a body where the
  bolt goes in, and choose it as one to avoid.
- What grows onto a body you keep goes a little over that body's edges, in a round: a sharp corner there is where a part breaks first.
  Nothing grows in front of a flat face that is held or pushed either: something is screwed on or pushes there.
- A body to avoid leaves its own sharp edges in a part of any shape, and in a 3D print, wherever the part lies against it. When the check
  names such an inside corner as the weak place, give that body a fillet and generate again. Milling and Cutting round these corners by
  themselves.
- A part that comes out as a solid block: the load is too much for the material and the room.
- A part with thin threads: type a thinnest wall in Study Settings. Then it is a limit. Without one a thin rib is only a note, and the
  check uses a finer mesh there when the rib has little to spare; a rib too thin for any mesh leaves the part "Not checked".
- The check is a linear one: it says when the material begins to bend for good. It does not know about impacts, wear or millions of
  load changes. For a part that people depend on, ask an engineer.

## With Claude connected

"Join these three bosses with the lightest bracket that holds 500 N, for my 3D printer, and stay clear of the red block."
Claude sets the study up, generates, and tells you which part it would take and why.
