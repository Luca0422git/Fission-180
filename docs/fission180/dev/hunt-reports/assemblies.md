# Bug hunt 2026-12-21: assemblies

Branch `hunt/assemblies`. Every fix below has a check in
`Fission180Tests/headless/assembly_hunt_check.py` (run by `unit/test_assembly_hunt_freecad.py`, about
7 seconds) that failed before the fix, unless it says otherwise.

## Fixed

The commits, in order: be2d9eba (1-5), 7f1419df (6-12), 22cab359 (13-16), dc7a118e (17-20),
d542c2da and the one after it (follow-ups).

1. **Rigid Group: its first component deleted, the others came loose.** Every hidden lock was tied to
   the first member. The locks are made again between those that remain, in the same undo step.
2. **Rigid Group and Contact Set: a component listed twice** was locked to itself. Each counts once; one
   component twice is refused.
3. **A false "could not remove Motion Link" warning** when a jointed part was deleted: the link had
   already gone with its joint.
4. **A deleted joint stayed in its Motion Study**, and the next new joint got its name and was driven by
   the old keys (a slider moved 60 mm). The joint leaves every study in the same undo step.
5. **A joint on a loose solid (no component, no body) landed in the wrong place** after the solid had
   moved: the snap points kept for a shape were those of the place it was first looked at.
6. **A hinge on a turned loose solid always read 0 degrees**, so a four-bar linkage of loose solids could
   not be driven. A loose solid's shape is read without its placement now (`joints.geometry`).
7. **Pin-Slot after Undo and Redo: the pin no longer slid the whole way** (asked for 7 mm, got 4.4). The
   joint origins were worked out half way through the Redo.
8. **A new part got the place of a deleted one.** FreeCAD gives the name again: the new part counted as
   "moved since the last capture", and Revert threw it where the deleted one had stood. The same for a
   joint's counted turns.
9. **A component's own body jointed with a component inside it**, the outer one picked first: the whole
   assembly was thrown about and the joint could not be driven. The inner one moves now.
10. **Two grounded components and a joint that wants to move one**: both were turned at random, further
    at every rebuild, though grounded. A solve that cannot hold leaves everything where it stood, and
    the message names the two grounded components and what to click.
11. **Rigid Group: the only body of its first component deleted**: the others came loose (as 1).
12. **A Motion Link refused for its values** (0, no number) left a half-made link when made by a tool.
13. **Break Link deleted the component's joints**, rigid group locks and everything made on its faces.
    They go over to the bodies copied in, exactly where they were.
14. **Get Latest did not bring a body made in the other design since, nor take away one deleted there**
    (the component said "not found" for ever). It does both, as one undo step. (On opening a design
    it is done without an undo step, as before.)
15. **A body dragged into another component and back out**: its joint, switched off meanwhile, stayed off.
16. **Interference: a body listed twice** was compared with itself (all of it "interferes").
17. **A part changed size: what was jointed to it turned, stayed behind or broke.** A plate made longer
    than wide turned its jointed part by 90 degrees (a Rigid joint could not hold any more); a part
    turned 30 degrees ended at 69; a part on a slider stayed at its old height, inside the plate. Every
    joint keeps its value now (`joints.follow_geometry`, `_keep_stand`), also after Undo and Redo and
    in old designs. This is probably what a person meets first.
18. **A primitive box made much larger lost the joint on it** ("its face is gone").
19. **After Finish Rebuild a joint could be upside down inside** and not hold: the rim of the rebuilt part ran
    the other way round. Found by `rebuild_qa_joints` once the solver stopped hiding it (10).
20. **A joint's Type changed after it was put in a Motion Study**: its 60 degrees became 60 mm.

## Found, not fixed

- **Driving a linkage past its reach can flip it over** (a rocker that reaches 57 degrees, asked for 90,
  ended at 233, a place that also closes the loop). Stopping at the last place it reaches needs several
  solves for each step of a drag; not tried on a large assembly.
- **A limit on a linked joint does not stop the joint that leads it**: the leader turns on while the
  follower stands at its limit. What Fusion does there is not proven.
- The message for several joints reads "Rigid 1, Rigid 2 fights the others" (grammar only).

## Not reproduced

- Joints of every type with offsets, Angle and Flip, Undo and Redo of each, every type changed into every
  other: right after 7. Limits the wrong way round, equal, huge; limits on a parameter.
- Save and open with links, limits, a study, a contact mode and counted turns: the same places and
  values. A copy's joint after its original was changed or deleted. Suppressed joints and groups.

## Tests run

RESULTS_HERE

## Change list

- Change the size of a part and whatever is jointed to it goes along, at the same angle and distance.
- Break Link keeps the component's joints, and the sketches made on its faces.
- Get Latest brings in bodies added to the other design, and takes away deleted ones.
- Deleting a component of a Rigid Group no longer frees the others.
- A deleted joint leaves its motion studies; a new joint no longer moves by the old one's keys.
- Revert Position no longer throws a new part to where a deleted one had been.
- Pin-Slot joints slide their whole way after Undo and Redo.
- Two grounded components are never moved by a joint, and the message says which to unground.
- A component's own body can be jointed to a component inside it, in either order.
