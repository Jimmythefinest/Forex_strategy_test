from __future__ import annotations

import importlib
import inspect
import sys
from pathlib import Path


BOT_DIR = Path(__file__).resolve().parent
SKIP_MODULES = {"__init__", "factory"}


def _module_names() -> list[str]:
    importlib.invalidate_caches()
    return sorted(
        path.stem
        for path in BOT_DIR.glob("*.py")
        if path.stem not in SKIP_MODULES and not path.stem.startswith("_")
    )


def _load_module(module_name: str):
    full_name = f"bots.{module_name}"
    module = importlib.import_module(full_name)
    return importlib.reload(module) if full_name in sys.modules else module


def _bot_class(module):
    class_name = getattr(module, "BOT_CLASS", None)
    if class_name:
        return getattr(module, class_name)

    classes = [
        value
        for _, value in inspect.getmembers(module, inspect.isclass)
        if value.__module__ == module.__name__ and value.__name__.endswith("Bot")
    ]
    if len(classes) != 1:
        raise ValueError(
            f"{module.__name__} must define BOT_CLASS or exactly one class ending in Bot"
        )
    return classes[0]


def available_bots() -> list[dict[str, str]]:
    bots = []
    for module_name in _module_names():
        module = _load_module(module_name)
        name = getattr(module, "BOT_NAME", module_name.replace("_", "-"))
        label = getattr(module, "BOT_LABEL", name.replace("-", " ").title())
        _bot_class(module)
        bots.append({"name": name, "label": label, "module": module_name})
    return sorted(bots, key=lambda bot: bot["label"])


def bot_choices() -> tuple[str, ...]:
    return tuple(bot["name"] for bot in available_bots())


def make_bot(name: str):
    for module_name in _module_names():
        module = _load_module(module_name)
        bot_name = getattr(module, "BOT_NAME", module_name.replace("_", "-"))
        if bot_name == name:
            return _bot_class(module)()
    raise ValueError(f"unknown bot {name!r}")
