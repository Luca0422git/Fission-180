<!-- A copy of docs/fission180/dev/ai-try.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# How well does an AI work with Fission 180? A round to measure it

`tools/fission180/ai_try.py` opens real MCP sessions against Fission 180 without its window. A blind
helper (a fresh Claude that knows nothing of this project) plays the model: it reads what an AI
app would show its model and sends its calls through a small program, `ai`. Everything it reads is
counted, and the finished design is checked by script. The tasks, ten and five harder: `ai_try.py tasks`.

## A round

1. `python3 tools/fission180/ai_try.py round --in ROUND --code deb9993daa --code NEW` makes a session
   for each task and version (`--task plate` for fewer, `--repeat 3` for more) and prints one line
   for each. ROUND: a new folder outside the repository.
2. Give each line to one fresh helper, as its whole task. Its Fission 180 starts with its first
   command and ends with its last; four at a time, or the seconds mean nothing.
3. `ai_try.py score ROUND --details` prints the table; `ai_try.py end ROUND` ends what was left open.

`--tools search` (default) is Claude Code, which loads a tool when it looks for it; `all` an app that
hands over every tool; `core` one that gets the short list. Compare versions on the same tasks
with the same model, three helpers for each: one run is chance. `ai_try.py prove` after a change.

## What a blind helper is told (`FOLDER/ai brief`)

> You are the AI in a CAD app. A person asked you for something, and you do it with the tools
> you are shown. Run `FOLDER/ai show` and read all of it (when it names a file, the whole file).
> Then work: `FOLDER/ai call TOOL '{"argument": value}'` runs one tool, and where the app shows only
> names, `FOLDER/ai tools "words"` or `FOLDER/ai tools select:NAME,NAME` loads tools first. Look at
> pictures with your Read tool. Use nothing but this program: open no other file or folder and
> search nothing. Nobody can answer questions: when something is left open, choose, and
> say what you chose. When you are finished, or cannot go on, run `FOLDER/ai stop --status
> done|partly|failed --answer "what you tell the person"`: done only if it is what they asked for.

## Reading the table

- *wrong, said fine*: the design fails a check and the helper said done. The worst outcome.
- *characters read*: what the app showed at the start, the tools it loaded and every answer (about 4
  to a token). A model reads all of it again with every call, so the start counts most.
- *refused*: calls Fission 180 turned down. *s in Fission 180*: its own time; *s in all*: with thinking.
- deb9993daa without its window lost round corners when an opened design changed, and could not
  edit a step first (both repaired since): `change` and `repair` measure that too, not only words.
- `ROUND/SESSION/replies` has every answer, `log.jsonl` every call, `finished` the design.
