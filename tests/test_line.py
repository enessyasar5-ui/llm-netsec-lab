import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gate"))

from line import Line


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_cheapest_goes_first():
    line = Line(clock=FakeClock())
    line.add("summary", 2650)
    line.add("hi", 780)
    line.add("question", 900)
    assert [line.pop(), line.pop(), line.pop()] == ["hi", "question", "summary"]


def test_same_cost_is_first_come_first_served():
    line = Line(clock=FakeClock())
    line.add("first", 800)
    line.add("second", 800)
    assert line.pop() == "first"


def test_nobody_waits_forever():
    clock = FakeClock()
    line = Line(max_wait=60, clock=clock)
    line.add("summary", 2650)
    clock.now += 59
    line.add("hi", 780)
    assert line.pop() == "hi"
    clock.now += 1
    line.add("hi again", 780)
    assert line.pop() == "summary"


def test_someone_who_hung_up_is_skipped():
    line = Line(clock=FakeClock())
    line.add("gone", 100)
    line.add("still here", 500)
    line.remove("gone")
    assert line.pop() == "still here"
    assert line.pop() is None
    assert len(line) == 0
