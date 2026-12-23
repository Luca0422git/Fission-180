"""Draws what ecad/gerber_read.py reads into a picture of yes and no (numpy), for compare_gerbers.py."""

import struct
import sys
import zlib
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src/Mod/Fission180"))
from fission180.ecad import gerber_read  # noqa: E402

MM = 1_000_000
#: More picture points than this are not made: the points get bigger instead.
MOST = 15_000_000


class Frame:
    """Which part of the plane a picture shows: whole nanometres, `step` for a picture point."""

    def __init__(self, box, step=None, margin=200_000):
        x1, y1, x2, y2 = box
        self.x, self.y = x1 - margin, y1 - margin
        wide, high = x2 + margin - self.x, y2 + margin - self.y
        least = int((wide * high / MOST) ** 0.5) + 1
        self.step = max(step or 10_000, least)
        self.columns = wide // self.step + 1
        self.rows = high // self.step + 1

    def empty(self):
        return np.zeros((self.rows, self.columns), dtype=bool)

    @property
    def point(self):
        """The area of a picture point in mm2."""
        return (self.step / MM) ** 2

    def place(self, row, column):
        """The middle of a picture point in mm."""
        return (
            (self.x + (column + 0.5) * self.step) / MM,
            (self.y + (row + 0.5) * self.step) / MM,
        )


def fill(frame, polygons):
    """The points whose middle is inside: everything that the rings go round more often to the
    left than to the right. So overlapping polygons are one area, and holes count off."""
    image = frame.empty()
    rings = [ring for polygon in polygons for ring in polygon if len(ring) > 2]
    if not rings:
        return image
    points = np.array([p for ring in rings for p in ring], dtype=np.float64)
    lengths = np.array([len(ring) for ring in rings])
    ends = np.cumsum(lengths)
    follow = np.arange(1, len(points) + 1)
    follow[ends - 1] = ends - lengths
    x = (points[:, 0] - frame.x) / frame.step - 0.5
    y = (points[:, 1] - frame.y) / frame.step - 0.5
    x1, y1, x2, y2 = x, y, x[follow], y[follow]
    up = y2 > y1
    low, high = np.where(up, y1, y2), np.where(up, y2, y1)
    first = np.clip(np.ceil(low), 0, frame.rows).astype(np.int64)
    last = np.clip(np.ceil(high), 0, frame.rows).astype(np.int64)  # not with it
    count = last - first
    used = count > 0
    first, count, up = first[used], count[used], up[used]
    x1, y1, x2, y2 = x1[used], y1[used], x2[used], y2[used]
    if not len(count):
        return image
    slope = (x2 - x1) / (y2 - y1)
    # one entry for each row that an edge crosses
    edge = np.repeat(np.arange(len(count)), count)
    row = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count) + first[edge]
    cross = x1[edge] + (row - y1[edge]) * slope[edge]
    column = np.clip(np.ceil(cross), 0, frame.columns).astype(np.int64)
    turn = np.where(up[edge], -1, 1)
    # Going right along a row, `turn` adds up to how often the rings go round a point.
    here = row * (frame.columns + 1) + column
    order = np.argsort(here, kind="stable")
    here, total = here[order], np.cumsum(turn[order])
    inside = total > 0
    change = np.flatnonzero(np.diff(np.concatenate(([False], inside))))
    starts, stops = here[change[::2]], here[change[1::2]]
    marks = np.zeros(frame.rows * (frame.columns + 1) + 1, dtype=np.int8)
    np.add.at(marks, starts, 1)
    np.add.at(marks, stops, -1)
    filled = np.cumsum(marks[:-1], dtype=np.int8).reshape(frame.rows, frame.columns + 1) > 0
    return filled[:, :-1]


def draw(layer, frame, move=(0, 0)):
    """The picture of a gerber_read.Layer, moved by `move` nanometres."""
    image = frame.empty()
    waiting, dark = [], True

    def put():
        nonlocal image, waiting
        if waiting:
            made = fill(frame, gerber_read.poly.moved(waiting, *move) if any(move) else waiting)
            image = image | made if dark else image & ~made
            waiting = []

    for item in layer.items:
        if item.dark != dark:
            put()
            dark = item.dark
        waiting += item.polygons()
    put()
    return image


def grown(image, by):
    """Bigger by `by` points all around (square corners)."""
    for axis in (0, 1):
        for _ in range(by):
            more = image.copy()
            if axis == 0:
                more[1:] |= image[:-1]
                more[:-1] |= image[1:]
            else:
                more[:, 1:] |= image[:, :-1]
                more[:, :-1] |= image[:, 1:]
            image = more
    return image


def save_png(path, pixels):
    """An (rows, columns, 3) array of bytes as a picture, the first row at the top."""
    rows, columns, _ = pixels.shape
    raw = np.zeros((rows, columns * 3 + 1), dtype=np.uint8)
    raw[:, 1:] = pixels.reshape(rows, columns * 3)

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    head = struct.pack(">IIBBBBB", columns, rows, 8, 2, 0, 0, 0)
    data = zlib.compress(raw.tobytes(), 6)
    Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", data) + chunk(b"IEND", b"")
    )
