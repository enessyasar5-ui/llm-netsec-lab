# Who goes to the model next. With OLLAMA_NUM_PARALLEL=1 everyone waits for the request
# in front of them, so a short chat can end up behind a row of huge ones. If the gate
# holds the line itself, it can let the cheap ones go first.
#
# This is only the choosing part, no web code. app.py doesn't use it yet.
import time

# after this many seconds a request goes next no matter what it costs. Without it,
# someone summarizing a long text could wait forever while short chats keep passing.
MAX_WAIT = 60


class Line:
    def __init__(self, max_wait=MAX_WAIT, clock=time.monotonic):
        self.max_wait = max_wait
        self.clock = clock
        self.waiting = []  # (item, cost, arrived), in the order they came

    def add(self, item, cost):
        self.waiting.append((item, cost, self.clock()))

    def remove(self, item):
        # for someone who hung up while still waiting
        self.waiting = [w for w in self.waiting if w[0] != item]

    def pop(self):
        # the next one to run, or None if nobody is waiting
        if not self.waiting:
            return None
        oldest = self.waiting[0]
        if self.clock() - oldest[2] >= self.max_wait:
            chosen = oldest
        else:
            # min() keeps the first of equals, so same cost = first come first served
            chosen = min(self.waiting, key=lambda w: w[1])
        self.waiting.remove(chosen)
        return chosen[0]

    def __len__(self):
        return len(self.waiting)
