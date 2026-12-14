import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gate"))

from line import Line, Turns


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


async def here():
    return False


async def hung_up():
    return True


def test_turns_lets_the_cheap_one_pass():
    async def run():
        turns = Turns(slots=1)
        order = []

        async def request(name, cost):
            assert await turns.wait(cost, here, check_every=0.01)
            order.append(name)
            await asyncio.sleep(0.01)
            turns.done()

        running = asyncio.create_task(request("running", 100))
        await asyncio.sleep(0)
        await asyncio.gather(running, request("summary", 2650), request("hi", 780))
        return order, turns.free

    assert asyncio.run(run()) == (["running", "hi", "summary"], 1)


def test_hanging_up_in_the_line_does_not_lose_the_slot():
    async def run():
        turns = Turns(slots=1)
        assert await turns.wait(100, here)
        assert not await turns.wait(100, hung_up, check_every=0.01)
        turns.done()
        return turns.free, len(turns.line)

    assert asyncio.run(run()) == (1, 0)
