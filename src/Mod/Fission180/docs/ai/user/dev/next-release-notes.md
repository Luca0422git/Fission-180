<!-- A copy of docs/fission180/dev/next-release-notes.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Draft of the next release's CHANGELOG section

(Everything up to 0.1.0-beta.7.0, 2026-12-24, is in `CHANGELOG.md`. What is merged after that goes here, in plain words;
at the release it moves to the top of `CHANGELOG.md`.)

### Fixed

- The first Ctrl+Z after opening a design, or after hiding or showing something in a component, is quick now. It built the
  whole design again before: about 10 seconds for a design of 39 bodies, now under 2.
