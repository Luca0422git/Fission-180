<!-- A copy of docs/fission180/dev/next-release-notes.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Draft of the next release's CHANGELOG section

(Everything up to 0.1.0-beta.6.0.2, 2026-12-24, is in `CHANGELOG.md`. What is merged after that goes here, one line
each, in plain words; at the release it moves to the top of `CHANGELOG.md`.)

### Fixed

- **"Damaged design" about a design that is fine.** It could appear while a new design was saved for the first time to a network
  drive (a NAS, for example), mostly when an AI app made and saved it in one go, or when you saved a design right after opening it
  in a folder that does not allow files to be renamed. The file was good, but the next Save could ask for a new name. A file that
  really is damaged is still said, and never saved over.
