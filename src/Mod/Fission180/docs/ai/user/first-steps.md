<!-- A copy of docs/fission180/first-steps.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# First steps in Fission 180

1. **Start Fission 180.** It opens on the **Home** tab: your recent designs, the places they live in, and a **New design** button.
2. **New design** (or `Ctrl+N`). You get an empty design. The **ribbon** at the top has the tabs SOLID, SURFACE, MESH, SHEET METAL, PLASTIC
   and UTILITIES, and SKETCH appears while you sketch. The **browser** is on the left and the **timeline** at the bottom: double-click a step
   to edit it, drag the marker to go back in time.
3. **Create Sketch**, click a plane, and draw with `L` (line), `R` (rectangle) and `C` (circle). `D` puts dimensions on it. Then **Finish
   Sketch**.
4. `E` for **Extrude**, `Q` for **Press Pull**, `F` for **Fillet**, `H` for **Hole**.
5. **Press `S`** to search every command by name. Enter runs the best match.
6. **Open an example:** [examples/pi5-case](examples/pi5-case/README.md) is a Raspberry Pi 5 case built in Fission 180. Download
   `pi5_case.FCStd` and open it from Home with **Open...**.

The [cheat sheet](cheat-sheet.md) lists the keys and mouse habits on one page.

## Next: pick what you want to do

- **Test a part before you make it.** Click **DESIGN ▾** at the top left, pick **Simulation**, then **New Simulation Study**. Say where the part
  is held (**Structural Constraints** > Fixed) and where it is pushed (**Structural Loads** > Force), press **Solve** and read the **Safety
  Factor**. The **Pre-check** light says what is still missing.
- **Draw a circuit board:** [electronics.md](electronics.md), step by step from the schematic to the files for the board maker.
- **Sculpt a shape like clay:** [sculpting.md](sculpting.md).
- **Let the computer find a lighter part:** [generative-design.md](generative-design.md) and [shape-optimization.md](shape-optimization.md).
- **Keep parts you use again and again:** [my-library.md](my-library.md).
- **Make a photo-like picture:** [render.md](render.md).
- **Put the headset on:** [vr-view.md](vr-view.md).
