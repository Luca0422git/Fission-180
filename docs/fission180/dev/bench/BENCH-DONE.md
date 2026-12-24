# The benchmark runner's last day, 2026-12-24: where things are

Final commit tested: `1a4966b6359` (next/gen-try). Headless parts of `shape_study_check.py` on it, checks / failed:
bracket 12/0, rims 31/0, stepped 8/0, gravity 14/0, whole 13/0, sharp 4/0, thin 8/0, light 4/0, creases 15/2.

- **creases**: both reds belong to the tests (the pass by 1.4 times against the new rule of 2.0; a fourth mesh that comes out the same).
  The part broke off there: about 16 of its checks did not run on this commit. Mended and run elsewhere.
- **Not run on this commit**: study, check, tools (0 failed on `3a8a6e40`), body, odd, review, corner, hidden, hold, the AI calls (0 failed on
  `157dc973c54`), limit, ways, cubes, frames (0 failed on `ec3e8e33b1a`), and the seven designs (`ec3e8e33b1a`).
- **Shared simulation** (`40b140fd8f8`): benchmarks, modes, heat and nonlinear pass. sim_quasi_check: one BAD (a lever thrown by a force), the
  same on develop `0b30531a94`. sim_quasi_check and sim_event_check did not finish in 15 minutes: the rest of their cases has no result.

| What | File |
|---|---|
| Final headless lists | headless-1a4966b6359.txt, headless-157dc973c54.txt, headless-ec3e8e33b1a.txt, merged-sim-and-shape.txt |
| The seven Shape Optimization designs | shape-designs-ec3e8e33b1a.txt (4 green, 2 yellow, 1 red) |
| free6's 43.35 g body (yellow) and its form (green, 2.59) | free6-43g*, free6-43g-judged.txt, judged-*.txt |
| A form that is too weak (test material for the form check) | free4-43g-form.brep.gz, form-too-weak-free4-43g.txt |
| Round notches and rods beside the round truth | proof-1f01e0e4a46.txt, proof-641468b380e.txt |
| The shape Gmsh hangs on | gmsh-hang-rod.brep, gmsh-hang-rod.geo |
| What kept FreeCAD's memory | memory-after-checks.txt ("light": 4.8 GB before the repair, 2.6 GB after) |
| Generative Design, round 4 | generative-4.md |
