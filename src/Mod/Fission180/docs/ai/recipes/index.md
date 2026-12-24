# Recipes: common parts step by step

Each recipe builds a real part with Fission 180's tools, one call at a time, and checks it with
numbers. Every call in every recipe is run by Fission 180's tests in real FreeCAD (the
`expect` part of a call is what its answer must contain, not a tool argument), so the
arguments, the ids the answers report and the numbers are known to be right. Copy the
calls, change the sizes, and check with the same tools.

Before you start one: `plan_approach` with the person's request picks the route (it names the
recipe's tools in order, the questions to ask first and the slow steps) and says when a job
needs no recipe at all (a mesh becomes a solid with one `convert_mesh` call; one change is one
call). [Before you build](fission180://docs/handbook.md#before-you-build) has the routine.

| Recipe | What it shows |
|---|---|
| [Flat plate with a hole in every corner](fission180://docs/recipes/plate-corner-holes.md) | the shortest useful part, in one `run_steps` call: outline, extrude, four holes, rounded corners |
| [Pen cup for the 3D printer](fission180://docs/recipes/pen-cup.md) | an open container in one call: extrude, round foot, shell, print file |
| [One-part cover with screw posts](fission180://docs/recipes/one-part-cover.md) | leaning sides, shell, posts hanging from the top, blind screw holes: no lid, no boss |
| [L bracket with mounting holes](fission180://docs/recipes/bracket.md) | a side profile extruded, inside fillet, outside chamfer, holes into two faces, material and mass |
| [Enclosure with a lid](fission180://docs/recipes/enclosure-with-lid.md) | rounded box, shell, a second body, fillet sets, a plug with clearance, interference, STL per body |
| [Stepped shaft with a keyway](fission180://docs/recipes/shaft-with-keyway.md) | revolve, a slot cut from a tangent plane with flip, chamfers with any_of, shoulder fillet |
| [A pair of meshing spur gears](fission180://docs/recipes/gear-pair.md) | gear maths, two gears, interference, rotating a body about a pivot, components, ground |
| [Flange with a bolt circle](fission180://docs/recipes/flange-bolt-pattern.md) | revolved turned part, one hole then a circular pattern, fillet and chamfer on circles |
| [Threaded fastener (hex bolt M8 x 30)](fission180://docs/recipes/threaded-fastener.md) | polygon, extrude down with flip, modeled thread, diff_design to prove a change |
| [A jar with a screw lid](fission180://docs/recipes/jar-with-screw-lid.md) | modeled threads on both parts, their play for 3D printing (thread's clearance, a looser fit), lead-in chamfers, grip ribs, a lid turned on and checked with interference |
| [A real hinge, on a lid that swings open](fission180://docs/recipes/hinge-with-pin.md) | knuckles, pin and play from one sketch each, start_offset, which way a lid opens and where it stops, the hinge follows the box's size |
| [Cantilever snap-fit hook](fission180://docs/recipes/snap-fit.md) | a side profile extruded symmetric, root fillet picked by coordinates |
| [Sheet-like U bracket](fission180://docs/recipes/sheet-like-part.md) | open profile, thin extrude, bends as fillet sets, hole through sheet |
| [Revolved knob with grip grooves](fission180://docs/recipes/revolved-knob.md) | revolve, a cut then a circular pattern of it, bore from below, hole vs cut direction |
| [Lofted handle](fission180://docs/recipes/lofted-handle.md) | loft through three profiles, ellipses, checking the size, diff of a cut |
| [Curved panel from a surface patch](fission180://docs/recipes/surface-patch.md) | 3D boundary curves, surface patch, thicken, surface bodies |
| [Parametric mounting plate](fission180://docs/recipes/parametric-plate.md) | user parameters, sketch dimensions and model parameters with expressions, a pattern that follows, change and verify |
| [Is this bracket strong enough? (Static Stress)](fission180://docs/recipes/static-stress.md) | a simulation study: fixed holes, a force, pre-check, mesh, solve, safety factor and reactions, probes at points / faces / a section, a report, thicken and solve again |
| [How hot does it get, and at what speed does it hum?](fission180://docs/recipes/heat-and-vibration.md) | the other simulation studies on one strip, each checked on paper: Thermal (a chip and air), Modal Frequencies, Thermal Stress, Structural Buckling |
| [Does the fan keep the chip cool enough? (Electronics Cooling)](fission180://docs/recipes/electronics-cooling.md) | a vented case with a board, a chip and a fan: heat per chip and its limit, fan and board, the air worked out, every part against its limit, how sure it is, a stronger fan tried |
| [Mill a pocketed plate (MANUFACTURE)](fission180://docs/recipes/mill-pocketed-plate.md) | CNC milling: setup and origin, a tool of the person's library, facing, pocket, contour with tabs, drilling, Simulate (collisions, gouges, stock left), G-code checked, setup sheet |
| [An exploded-view video (ANIMATION)](fission180://docs/recipes/exploded-view-video.md) | a storyboard: Home view, Auto Explode all levels with trails, a camera move, a callout, the timeline adjusted, Publish Video |
| [A laser-cut sheet metal bracket (SHEET METAL)](fission180://docs/recipes/laser-cut-bracket.md) | a rule, base and edge flanges, holes, the flat pattern and its DXF for a laser cutter, another sheet thickness |
| [A sheet metal box with a lid (SHEET METAL)](fission180://docs/recipes/sheet-box-with-lid.md) | two parts that fit: the sheet's thickness as a parameter, four walls in one call, a lid with play over round bends, both flat pieces |
| [A plastic enclosure (PLASTIC)](fission180://docs/recipes/plastic-enclosure.md) | a plastic rule, box and lid, lip and groove, bosses, a snap fit, Design Advice, a 3D print file, Export Everything |
| [A fully dimensioned part drawing](fission180://docs/recipes/part-drawing.md) | drawing views, every dimension kind (sizes, ordinates, baseline), a fit and tolerances, centre marks, datum and position tolerance, section and detail, title block, checking with get_drawing and its picture, DXF |
| [An assembly drawing with an exploded view](fission180://docs/recipes/assembly-drawing.md) | components, a storyboard, an exploded view, a parts list with balloons, Renumber and Align Balloons, the parts list as CSV |
| [A sheet metal drawing](fission180://docs/recipes/sheet-metal-drawing.md) | the flat pattern drawn with its size, a bend table, bend notes, the folded part beside it, CSV and DXF |
| [Rebuild a part that has no timeline](fission180://docs/recipes/reverse-engineer.md) | reverse engineering: an imported STEP or mesh part rebuilt as timeline steps with start_rebuild, describe_reference, compare_to_reference after every feature, finish_rebuild |
| [An assembly that moves](fission180://docs/recipes/hinged-assembly.md) | which ASSEMBLE tool and what to ask first: as-built joints, rigid group, motion link, contact set, captured position, motion study |
| [Check a part before it is made](fission180://docs/recipes/check-before-making.md) | the INSPECT analyses as numbers: draft for moulding, inner rounds and reach for milling, zebra for smooth shapes, then the fix |
| [A free-form object from one sentence](fission180://docs/recipes/form-objects.md) | the way from a request to a checked solid with create_form: a knife handle for a tang, a hollow mouse in two halves, a bicycle saddle |
| [Free shapes with a form](fission180://docs/recipes/form-shapes.md) | create_form, edit_form, get_form: a mouse, a knob with grips, a bottle with a bridged handle, a chair shell; picking by place, symmetry, exact sizes with reach, a fillet that follows a later edit |
| [A mesh (STL, OBJ, 3MF, a scan) into a solid](fission180://docs/recipes/mesh-to-solid.md) | inspect_mesh first, the questions to ask, convert_mesh for a solid now, repair and reduce first, the main shapes by hand when describe_reference reads no plan (domes), what each costs on 1,000 to 94,000 triangles |
| [A circuit board: from the parts to the maker's files](fission180://docs/recipes/first-circuit-board.md) | a circuit given as nets, drawn and checked, a board with parts, a ground pour and tracks, Gerber and drill files; the board in 3D; a blinker with a regulator; a microcontroller on four layers |

Looking for something else? `examples_search` finds recipes and the golden models (about
450 small designs with measured results) by words, tool or op, and
[the golden model index](fission180://docs/examples/golden-models.md) lists them by feature.
