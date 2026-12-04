# Importing this package loads every attack module so they register themselves.
import importlib
import pkgutil


def load_all():
    for mod in pkgutil.iter_modules(__path__):
        if mod.name != "base":
            importlib.import_module(f"{__name__}.{mod.name}")
