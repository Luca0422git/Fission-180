# Where VR's controller model comes from

`left.glb` and `right.glb` are the **Meta Quest Touch Plus** controller models (the Quest 3's
controllers) from the WebXR Input Profiles project:

- Project: <https://github.com/immersive-web/webxr-input-profiles>
- Files: `packages/assets/profiles/meta-quest-touch-plus/left.glb` and `right.glb`
- Downloaded 2026-12-12 from the `main` branch. SHA-256:
  - `left.glb`  `41a35b80221398d37029cbfaa9e39084ccd43e0206be72a5e8460f52e7882cb4`
  - `right.glb` `5126d638fb1d03e05d16d8eec3b31b9588df88eaa8b42cc21b857fac3bd44916`
- Licence: MIT ([LICENSE.md](LICENSE.md), from `packages/assets/LICENSE.md`). The project's
  README adds: the licence does not grant use of the device makers' **trademarks**. So Fission
  180 ships no logo of Meta's: the Meta logo printed on the right controller's system button is
  replaced by the Fission 180 logo.

Why a ready-made model (Luca, 2026-12-12): "The whole point of having a Quest 3 style controller is
that you are able to look at it and know where the buttons are" and "if you can just use a
pre-existing model, that would be great. Something low poly count is fine." (4,470 triangles a
controller.)

`tools/fission180/import_vr_controller.py` turns these files into what Fission ships:
`src/Mod/Fission180/fission180/vr_assets/controller_left.json`, `controller_right.json` (the parts,
how they move, the neon outlines), `controller_left.png`, `controller_right.png` (the texture, the
Fission logo on the right one) and `controller-model-LICENSE.md` (this MIT licence, which must ship
with them).
