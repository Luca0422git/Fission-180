#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Started by language_pictures.sh (it sets the virtual screen and the fonts): the real program once per language, walked
by Fission180Tests/gui/language_walk.py; then the tables (<out>/<code>/texts.md, <out>/summary.md) and the contact
sheets (<out>/<code>/sheet-1.png ...). docs/fission180/dev/languages-pictures.md."""

import argparse
import concurrent.futures
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODULE = os.path.join(REPO, "src", "Mod", "Fission180")
CACHE = os.path.join(REPO, ".fission180-cache")
# the fonts a Windows PC has for these scripts, as near as Linux has them (fonts-noto-cjk, fonts-noto-core)
SCRIPT_FONTS = (
    "/usr/share/fonts/opentype/noto/NotoSansCJK-*.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-*.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-*.ttf",
)
THUMB, COLUMNS, ROWS = 460, 5, 5


def say(text):
    print("[Fission 180] language pictures: %s" % text, flush=True)


# -- the program -------------------------------------------------------------------------------------------------
def program(folder):
    """What starts FreeCAD's window, and whether Fission 180 has to be linked in (as run_tests.sh finds them)."""
    root = os.path.join(folder, "squashfs-root")
    if not os.path.exists(os.path.join(root, "AppRun")):
        found = [p for n in ("Fission180", "fission180", "FreeCAD", "freecad") for p in glob.glob(os.path.join(folder, "bin", n))]
        if not found:
            sys.exit("no FreeCAD in %s: tools/fission180/get_freecad.sh, or --freecad DIR" % folder)
        return [found[0]], False
    text = open(os.path.join(root, "AppRun"), encoding="utf-8").read()
    for name in ("FONTCONFIG_FILE", "FONTCONFIG_PATH"):  # (AppRun sets its own: ours have to win)
        text = text.replace("export %s=" % name, "[ -n \"${%s:-}\" ] || export %s=" % (name, name))
    own = os.path.join(root, "AppRun-fission180-languages")
    with open(own + ".%d" % os.getpid(), "w", encoding="utf-8") as out:
        out.write(text)
    os.chmod(out.name, 0o755)
    os.replace(out.name, own)
    built_in = os.path.exists(os.path.join(root, "usr", "bin", "fission180"))
    return [own, "fission180" if built_in else "freecad"], not os.path.isdir(os.path.join(root, "usr", "Mod", "Fission180"))


def fonts(folder, bare):
    """A fontconfig file: the tests' fonts (gui_env.sh) and, unless `bare`, those of the other scripts."""
    base = os.environ.get("FONTCONFIG_FILE", "/etc/fonts/fonts.conf")
    files = [] if bare else [p for pattern in SCRIPT_FONTS for p in glob.glob(pattern)]
    if not bare and len({os.path.basename(p)[:12] for p in files}) < 3:
        say("fonts missing here: apt-get install fonts-noto-cjk fonts-noto-core (else every such text counts as boxes)")
    place = os.path.join(folder, "script-fonts")
    os.makedirs(place, exist_ok=True)
    for path in files:
        link = os.path.join(place, os.path.basename(path))
        if not os.path.lexists(link):
            os.symlink(path, link)
    config = os.path.join(folder, "fonts.conf")
    with open(config, "w", encoding="utf-8") as out:
        out.write('<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n<fontconfig>\n')
        out.write("  <include>%s</include>\n%s</fontconfig>\n" % (base, "" if bare else "  <dir>%s</dir>\n" % place))
    return config


def walk(code, args, start, link, config):
    """One language: its folder with the pictures and result.json. The seconds it took."""
    out = os.path.join(args.out, code)
    os.makedirs(out, exist_ok=True)
    if not args.screens:
        for old in glob.glob(os.path.join(out, "*.png")):
            os.remove(old)
    if os.path.exists(os.path.join(out, "result.json")):
        os.remove(os.path.join(out, "result.json"))
    profile = tempfile.mkdtemp(prefix="fission180-language-")
    try:
        os.makedirs(os.path.join(profile, "Mod"))
        if link:
            os.symlink(MODULE, os.path.join(profile, "Mod", "Fission180"))
        for name in ("config", "Documents"):
            os.makedirs(os.path.join(profile, name))
        with open(os.path.join(profile, "config", "user-dirs.dirs"), "w") as dirs:
            dirs.write('XDG_DOCUMENTS_DIR="%s/Documents"\n' % profile)
        for own in args.po:  # (translations that are not in the module yet: DIR/<code>/*.po)
            if os.path.isdir(os.path.join(own, code)):
                shutil.copytree(os.path.join(own, code), os.path.join(profile, "languages", code), dirs_exist_ok=True)
        env = dict(
            os.environ,
            FREECAD_USER_HOME=profile,
            XDG_CONFIG_HOME=os.path.join(profile, "config"),
            FONTCONFIG_FILE=config,
            FISSION180_LANGUAGE=code,
            FISSION180_SCREENS=args.screens,
            FISSION180_WINDOW=args.window,
            FISSION180_LOOK=args.look,
            FISSION180_SMOKE_OUT=out,
            FISSION180_SCENARIO="language_walk",
            FISSION180_SCENARIO_FILE=os.path.join(MODULE, "Fission180Tests", "gui", "language_walk.py"),
            FISSION180_KICAD="",
            FISSION180_NO_INTERNET="1",
            FISSION180_AI_NAMES="off",
        )
        began = time.time()
        screen = os.environ.get("FISSION180_XVFB_ARGS", "-screen 0 1920x1200x24 -dpi 96 -nolisten tcp")
        with open(os.path.join(out, "log.txt"), "w") as log:
            command = ["xvfb-run", "-a", "-s", screen] + start + [os.path.join(MODULE, "Fission180Tests", "gui", "scenario_launcher.py")]
            subprocess.run(["timeout", str(args.limit)] + command, env=env, stdout=log, stderr=subprocess.STDOUT)
        return round(time.time() - began)
    finally:
        shutil.rmtree(profile, ignore_errors=True)


# -- what it says ------------------------------------------------------------------------------------------------
def read(out, code):
    try:
        with open(os.path.join(out, code, "result.json"), encoding="utf-8") as found:
            return json.load(found)
    except (OSError, ValueError):
        return None


def cell(text, limit=90):
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def tables(out, code, english):
    """texts.md of one language: (cut, hidden, boxes, not translated) counted."""
    result = read(out, code)
    if result is None:
        return None
    known = {(r["kind"], r["text"]) for r in (english or {}).get("rows", [])}
    cut = sorted(result["rows"], key=lambda r: (r["tip"], -r["missing"]))
    also = [r for r in cut if (r["kind"], r["english"] or r["text"]) in known]
    cut = [r for r in cut if r not in also]
    lines = ["# %s: texts and their room" % code, ""]
    if not result.get("whole"):
        lines += ["**The walk did not reach its end** (log.txt).", ""]
    for title, rows in (("Cut off", cut), ("Cut off in English too", also)):
        lines += ["## %s: %d" % (title, len(rows)), "", "| Screen | What | Text | English | Missing | Tooltip |", "|---|---|---|---|---|---|"]
        for r in rows:
            missing = "%d px %s" % (r["missing"], r["unit"])
            lines.append("| %s | %s: %s | %s | %s | %s | %s |" % (
                r["screen"], r["kind"], cell(r["widget"]), cell(r["text"]), cell(r["english"]), missing, "yes" if r["tip"] else ""))
        lines.append("")
    lines += ["## Characters no font has: %d" % len(result["tofu"]), "", "| Screen | Text | Characters |", "|---|---|---|"]
    lines += ["| %s | %s | %s |" % (r["screen"], cell(r["text"]), " ".join("U+%04X" % ord(c) for c in r["characters"][:12])) for r in result["tofu"]]
    lines += ["", "Fonts that drew the other letters: " + (", ".join("%s (%d)" % (k, len(v)) for k, v in sorted(result.get("families", {}).items())) or "none")]
    plain = result["plain"] if code != "en" else []
    lines += ["", "## Not translated (or a name): %d" % len(plain), "", "| Screen | What | Text |", "|---|---|---|"]
    lines += ["| %s | %s | %s |" % (r["screen"], cell(r["widget"]), cell(r["text"])) for r in plain]
    lines += ["", "## Screens not shown: %d" % len(result["failed"]), ""]
    lines += ["- %s: %s" % (r["screen"], cell(r["why"][-300:], 300)) for r in result["failed"]]
    with open(os.path.join(out, code, "texts.md"), "w", encoding="utf-8") as page:
        page.write("\n".join(lines) + "\n")
    return len(result["screens"]), len(cut), len(result["tofu"]), len(plain), len(result["failed"])


def sheets(out, code):
    """Contact sheets of a language's pictures, each with its name."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        say("no contact sheets: Python's Pillow is not here")
        return
    folder = os.path.join(out, code)
    for old in glob.glob(os.path.join(folder, "sheet-*.png")):
        os.remove(old)
    order = {name: i for i, name in enumerate((read(out, code) or {}).get("screens", []))}
    files = sorted(glob.glob(os.path.join(folder, "*.png")), key=lambda p: order.get(os.path.basename(p)[:-4], 999))
    files = [p for p in files if os.path.basename(p)[:-4] in order]
    high = THUMB * 3 // 4
    for page in range(0, len(files), COLUMNS * ROWS):
        part = files[page : page + COLUMNS * ROWS]
        rows = (len(part) + COLUMNS - 1) // COLUMNS
        sheet = Image.new("RGB", (COLUMNS * (THUMB + 8), rows * (high + 24)), (24, 24, 24))
        draw = ImageDraw.Draw(sheet)
        for i, path in enumerate(part):
            x, y = (i % COLUMNS) * (THUMB + 8), (i // COLUMNS) * (high + 24)
            image = Image.open(path).convert("RGB")
            image.thumbnail((THUMB, high))
            sheet.paste(image, (x, y + 18))
            draw.text((x + 2, y + 3), os.path.basename(path)[:-4], fill=(255, 255, 255))
        sheet.save(os.path.join(folder, "sheet-%d.png" % (page // (COLUMNS * ROWS) + 1)))


def main():
    sys.path.insert(0, MODULE)
    from fission180 import i18n

    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("codes", nargs="?", default="all", help="de,fr ... or xx (a made-up long language), xr (from right to left); all")
    ask.add_argument("--screens", default="", help="only the screens whose names have one of these words; all: every command's dialog too")
    ask.add_argument("--jobs", type=int, default=1, help="how many languages at once")
    ask.add_argument("--out", default=os.path.join(CACHE, "language-pictures"))
    ask.add_argument("--freecad", default=os.path.join(CACHE, "freecad"))
    ask.add_argument("--look", default="dark", choices=("dark", "light", "neon"))
    ask.add_argument("--window", default="1600x1000")
    ask.add_argument("--fonts", default="all", choices=("all", "bare"), help="bare: a Linux computer without fonts for other scripts")
    ask.add_argument("--po", action="append", default=[], help="DIR/<code>/*.po that win over the module's files")
    ask.add_argument("--limit", type=int, default=1200, help="seconds for one language")
    ask.add_argument("--tables", action="store_true", help="only the tables and sheets of the last run again")
    args = ask.parse_args()
    args.out = os.path.abspath(args.out)
    codes = list(i18n.LANGUAGES) if args.codes == "all" else [c.strip() for c in args.codes.split(",") if c.strip()]
    for code in codes:
        if code not in i18n.LANGUAGES and code not in (i18n.PSEUDO, i18n.PSEUDO_RTL):
            ask.error("no language %s; there are %s" % (code, ", ".join(list(i18n.LANGUAGES) + ["xx", "xr"])))
    os.makedirs(args.out, exist_ok=True)
    if not args.tables:
        start, link = program(os.path.abspath(args.freecad))
        place = tempfile.mkdtemp(prefix="fission180-fonts-")
        try:
            config = fonts(place, args.fonts == "bare")
            with concurrent.futures.ThreadPoolExecutor(max(1, args.jobs)) as pool:
                asked = {pool.submit(walk, code, args, start, link, config): code for code in codes}
                for done in concurrent.futures.as_completed(asked):
                    say("%s took %d s" % (asked[done], done.result()))
        finally:
            shutil.rmtree(place, ignore_errors=True)
    english, summary, bad = read(args.out, "en"), [], False
    for code in codes:
        counts = tables(args.out, code, english if code != "en" else None)
        if counts is None:
            say("%s: nothing came back, see %s" % (code, os.path.join(args.out, code, "log.txt")))
            bad = True
            continue
        sheets(args.out, code)
        summary.append((code,) + counts)
        say("%s: %d screens, %d texts cut off, %d with missing characters, %d not translated, %d screens not shown" % ((code,) + counts))
    with open(os.path.join(args.out, "summary.md"), "w", encoding="utf-8") as page:
        page.write("| Language | Screens | Cut off | Missing characters | Not translated | Not shown |\n|---|---|---|---|---|---|\n")
        page.writelines("| %s | %d | %d | %d | %d | %d |\n" % row for row in summary)
    say("in %s: <code>/texts.md, <code>/sheet-1.png, summary.md" % args.out)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
