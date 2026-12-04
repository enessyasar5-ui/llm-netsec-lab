# The base class every attack builds on, plus the registry that keeps track of them.
# Adding a new attack = new file in this folder with @register on an Attack subclass.
# No central list to edit: attacks/__init__.py imports every module so each one
# registers itself when it's loaded.
import abc

from common import Logger

REGISTRY = {}


def register(cls):
    if not getattr(cls, "name", ""):
        raise ValueError(f"{cls.__name__} needs a name")
    if cls.name in REGISTRY:
        raise ValueError(f"two attacks named {cls.name!r}")
    REGISTRY[cls.name] = cls
    return cls


class Attack(abc.ABC):
    name = ""          # short id used on the command line and in the log
    description = ""    # one line, shown when the attack starts

    def __init__(self, base_url, host, port, stop, rng):
        self.base_url = base_url   # http://llm-server:11434
        self.host = host           # llm-server
        self.port = port           # 11434
        self.stop = stop           # set when docker asks us to shut down
        self.rng = rng             # seeded so a run can be repeated
        self.log = Logger(self.name)

    @abc.abstractmethod
    def run(self):
        ...
