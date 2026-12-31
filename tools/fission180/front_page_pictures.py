#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Turns the raw pictures of the front page into the files README.md shows (tools/fission180/screenshots.sh calls it).

    python3 tools/fission180/front_page_pictures.py RAW DEST

RAW/<name>.png        -> DEST/<name>.webp, at most 2000 pixels wide, as good as fits in 480 KB
RAW/build/NNN.png     -> DEST/build.webp, the moving picture: every step of the timeline, then the gears turning

Needs Pillow with WebP.
"""

import argparse
import glob
import io
import os
import sys

from PIL import Image, ImageChops

WIDE = 2000
BIGGEST = 480 * 1024
MOVING_WIDE = 1660  # (twice the width GitHub gives it)
MOVING_BIGGEST = 4600 * 1024
STEP_MS, TURN_MS, COVER_MS, FIRST_MS, LAST_MS = 170, 60, 1300, 500, 900
SAME = 6  # pixels that differ by less than this are the same (the software renderer's noise)


def smaller(image, wide):
    if image.width <= wide:
        return image
    return image.resize((wide, round(image.height * wide / image.width)), Image.LANCZOS)


def still(source, target):
    image = smaller(Image.open(source).convert("RGB"), WIDE)
    for quality in (92, 88, 84, 78, 70, 60):
        data = io.BytesIO()
        image.save(data, "WEBP", quality=quality, method=6)
        if data.tell() <= BIGGEST:
            break
    with open(target, "wb") as handle:
        handle.write(data.getvalue())
    print("[Fission 180] pictures: %s %dx%d, %d KB (quality %d)" % (
        os.path.basename(target), image.width, image.height, data.tell() // 1024, quality))


def same(one, two):
    low, high = zip(*ImageChops.difference(one, two).getextrema())
    del low
    return max(high) < SAME


def moving(folder, target):
    """The frames; those before the file "turning" says are the timeline's, the others the turning gears. The film opens
    with the finished design: who has moving pictures switched off, or gets a preview, sees its first frame only."""
    names = sorted(glob.glob(os.path.join(folder, "[0-9]*.png")))
    if not names:
        return
    turning = 10 ** 6
    mark = os.path.join(folder, "turning.txt")
    if os.path.isfile(mark):
        with open(mark, encoding="utf-8") as handle:
            turning = int(handle.read())
    frames, times, finished = [], [], None
    for number, name in enumerate(names, 1):
        image = smaller(Image.open(name).convert("RGB"), MOVING_WIDE)
        if number <= turning:
            finished = image
        if frames and same(frames[-1], image):
            continue  # (a step that shows nothing new)
        frames.append(image)
        times.append(STEP_MS if number <= turning else TURN_MS)
    times[0], times[-1] = FIRST_MS, LAST_MS
    frames.insert(0, finished)
    times.insert(0, COVER_MS)
    for quality in (80, 72, 64, 56, 48, 40):
        data = io.BytesIO()
        frames[0].save(data, "WEBP", save_all=True, append_images=frames[1:], duration=times, loop=0, quality=quality,
                       method=4, minimize_size=False, allow_mixed=True)
        if data.tell() <= MOVING_BIGGEST:
            break
    with open(target, "wb") as handle:
        handle.write(data.getvalue())
    print("[Fission 180] pictures: %s %d frames, %.1f s, %d KB (quality %d)" % (
        os.path.basename(target), len(frames), sum(times) / 1000.0, data.tell() // 1024, quality))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("raw")
    parser.add_argument("dest")
    args = parser.parse_args()
    os.makedirs(args.dest, exist_ok=True)
    found = sorted(glob.glob(os.path.join(args.raw, "*.png")))
    for source in found:
        still(source, os.path.join(args.dest, os.path.splitext(os.path.basename(source))[0] + ".webp"))
    moving(os.path.join(args.raw, "build"), os.path.join(args.dest, "build.webp"))
    if not found:
        sys.exit("no pictures in " + args.raw)


if __name__ == "__main__":
    main()
