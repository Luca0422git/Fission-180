<!-- A copy of docs/fission180/dev/next-release-notes.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Draft of the next release's CHANGELOG section

(Everything up to 0.1.0-beta.7.0, 2026-12-24, is in `CHANGELOG.md`. What is merged after that goes here, in plain words;
at the release it moves to the top of `CHANGELOG.md`.)

### Fixed

- **A design made by an AI app without the window:** a part put into My Library, or a recording, no longer hides its used sketches in the
  design that is open.
- **Import Partdown:** Cancel could be passed over while a part was being cut out of another one with a gap: the design came in
  with an unfinished part.
