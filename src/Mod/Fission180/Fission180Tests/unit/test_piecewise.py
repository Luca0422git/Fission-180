# SPDX-License-Identifier: LGPL-2.1-or-later
"""piecewise.py: long work in pieces, or at once, with the same result."""

import pytest

from fission180 import piecewise


@piecewise.in_pieces
def inner(log, n):
    for i in range(n):
        log.append(i)
        yield
    if n == 3:
        raise ValueError("three")
    return n * 10


@piecewise.in_pieces
def outer(log, counts):
    """The words of outer."""
    total = 0
    for n in counts:
        try:
            total += yield from inner.pieces(log, n)
        except ValueError:
            total += 1
    return total


def test_at_once_and_in_pieces_do_the_same():
    whole, parts = [], []
    assert outer(whole, (2, 3, 1)) == 31
    pieces = outer.pieces(parts, (2, 3, 1))
    stops = 0
    while True:
        try:
            next(pieces)
            stops += 1
        except StopIteration as end:
            assert end.value == 31
            break
    assert (whole, stops) == (parts, 6)
    assert outer.__doc__ == "The words of outer."


def test_a_refusal_comes_out_of_both():
    with pytest.raises(ValueError):
        inner([], 3)
    with pytest.raises(ValueError):
        piecewise.finish(inner.pieces([], 3))


def test_what_is_begun_is_finished_not_done_again():
    log = []
    pieces = inner.pieces(log, 4)
    next(pieces)
    next(pieces)
    assert piecewise.finish(pieces) == 40
    assert log == [0, 1, 2, 3]


def test_a_turn_takes_as_many_pieces_as_fit():
    now = [0.0]
    log = []

    def work():
        for i in range(7):
            now[0] += 1.0
            log.append(i)
            yield
        return "done"

    turns = piecewise.in_turns(work(), turn=3.0, clock=lambda: now[0])
    next(turns)
    assert log == [0, 1, 2]
    next(turns)
    assert log == [0, 1, 2, 3, 4, 5]
    with pytest.raises(StopIteration) as end:
        next(turns)
    assert end.value.value == "done"


def test_short_work_is_done_in_the_first_turn():
    def stops(length):
        now = [0.0]

        def work():
            for _ in range(length):
                now[0] += 1.0
                yield

        return len(list(piecewise.in_turns(work(), turn=2.0, clock=lambda: now[0], first=5.0)))

    assert stops(4) == 0
    assert stops(5) == 1  # the first turn is full
    assert stops(9) == 3  # and those after it are short again: 5, 2, 2


def test_dropped_work_stops_where_it_was():
    log = []
    turns = piecewise.in_turns(inner.pieces(log, 5), turn=0.0)
    next(turns)
    turns.close()
    assert log == [0]


def test_the_window_of_a_long_job_is_looked_at_in_work_done_at_once():
    log, looked = [], []
    look = lambda: looked.append(len(log))  # noqa: E731
    piecewise.BETWEEN.append(look)
    try:
        assert inner(log, 4) == 40
        pieces = inner.pieces([], 2)  # (whoever goes from stop to stop looks itself)
        assert sum(1 for _stop in pieces) == 2
    finally:
        piecewise.BETWEEN.remove(look)
    assert looked == [1, 2, 3, 4]
    inner(log, 2)
    assert len(looked) == 4
